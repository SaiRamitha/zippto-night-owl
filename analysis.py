"""Zippto Night Owl: cleaning and the 12 business questions.
Run from the folder that holds the data files:  python analysis.py
"""
import duckdb

con = duckdb.connect()
def run(sql): con.execute(sql)
def show(title, sql):
    print(f"\n--- {title} ---")
    print(con.sql(sql).df().to_string(index=False))

for t in ["orders", "stores", "experiment_assignment", "cost_rider_by_hour"]:
    opts = ", types={'created_at':'VARCHAR'}" if t == "orders" else ""
    run(f"CREATE TABLE raw_{t} AS SELECT * FROM read_csv('{t}.csv', header=true{opts})")

# 1. Timestamps to IST (rows ending in Z are UTC), city spellings to 4 names
run("""CREATE TABLE std AS
SELECT * EXCLUDE (city, created_at),
  CASE lower(trim(city))
    WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
    WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai'
    WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
    WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad'
  END AS city,
  CASE WHEN created_at LIKE '%Z'
    THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL '330 minutes'
    ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S') END AS created_ist,
  regexp_replace(order_id, '-R$', '') AS base_order_id
FROM raw_orders""")

# 2. One row per order_id (keep the app copy when both exist)
run("""CREATE TABLE dedup AS SELECT * FROM std
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY source_system) = 1""")

# 3. Remove test orders
run("CREATE TABLE clean AS SELECT * FROM dedup WHERE NOT is_test")

# 4. Delivered orders, with their refunds attached (refunds follow the ORDER's time)
run("""CREATE TABLE o AS
WITH r AS (SELECT base_order_id, -sum(gmv) AS refund FROM clean WHERE status='REFUNDED' GROUP BY 1)
SELECT c.*, coalesce(r.refund,0) AS refund,
  hour(created_ist) AS hr,
  CASE WHEN hour(created_ist) < 4 THEN 'night' ELSE 'day' END AS period,
  created_ist >= TIMESTAMP '2026-09-28' AS since_launch,
  0.22*(gmv-discount) + delivery_fee AS net_rev,
  k.rider_cost_per_order AS rider
FROM clean c
LEFT JOIN r ON c.order_id = r.base_order_id
JOIN raw_cost_rider_by_hour k ON k.hour = hour(c.created_ist)
WHERE c.status='DELIVERED'""")

# Night store cost: every night-enabled store, every night since launch
run("""CREATE TABLE store_cost AS
SELECT s.city, count(*) * (SELECT date_diff('day', DATE '2026-09-28', max(created_ist)::DATE)+1 FROM o) * 2300.0 AS cost
FROM raw_stores s WHERE night_enabled GROUP BY 1""")

show("Data quality counts", """SELECT
 (SELECT count(*) FROM raw_orders) raw_rows,
 (SELECT count(*) FROM raw_orders)-(SELECT count(*) FROM dedup) duplicates,
 (SELECT count(*) FROM dedup WHERE is_test) test_rows,
 (SELECT count(*) FROM clean) rows_after_cleaning,
 (SELECT count(*) FROM raw_orders WHERE created_at LIKE '%Z') utc_rows,
 (SELECT count(*) FROM raw_orders WHERE city NOT IN ('Bengaluru','Mumbai','Gurugram','Hyderabad')) bad_city_rows,
 (SELECT count(*) FROM clean WHERE status='REFUNDED') refund_rows""")

show("Sanity checks", """SELECT
 (SELECT count(*) FROM std WHERE city IS NULL) unmapped_city,
 (SELECT count(*) FROM (SELECT order_id FROM std GROUP BY 1
   HAVING count(DISTINCT (customer_id, gmv, created_ist, city, status))>1)) conflicting_duplicates,
 (SELECT count(*) FROM clean WHERE status='REFUNDED' AND base_order_id NOT IN (SELECT order_id FROM o)) orphan_refunds,
 (SELECT count(*) FROM o JOIN raw_stores s USING (store_id) WHERE period='night' AND since_launch AND NOT night_enabled) night_orders_at_day_stores,
 (SELECT count(*) FROM o WHERE period='night' AND NOT since_launch) night_orders_before_launch,
 (SELECT max(created_ist) FROM o) last_order""")

show("Q1 delivered orders", "SELECT count(*) n FROM o")
show("Q2 net GMV by city", "SELECT city, round(sum(gmv-refund),2) net_gmv FROM o WHERE since_launch GROUP BY 1 ORDER BY 2 DESC")
show("Q3 night share %", "SELECT round(100.0*avg((period='night')::INT),2) pct FROM o WHERE since_launch")
show("Q4 AOV, Q5 on-time %, Q9 refund rate %", """SELECT period, count(*) orders,
 round(avg(gmv),2) aov,
 round(100*avg((delivered_minutes<=promised_minutes)::INT),2) on_time_pct,
 round(100*sum(refund)/sum(gmv),2) refund_pct
 FROM o WHERE since_launch GROUP BY 1 ORDER BY 1""")
show("Q6 contribution margin per order", """WITH a AS (
 SELECT period, count(*) n, sum(net_rev-rider-7) m, sum(refund) refunds FROM o WHERE since_launch GROUP BY 1),
 b AS (SELECT a.*, CASE WHEN period='night' THEN (SELECT sum(cost) FROM store_cost) ELSE 0 END sc FROM a)
 SELECT period, round((m-sc)/n,2) cm_per_order,
 round((m-sc-refunds)/n,2) cm_if_refunds_also_deducted FROM b ORDER BY 1""")
show("Q7 night margin by city", """SELECT city, count(*) night_orders,
 round((sum(net_rev-rider-7)-any_value(cost))/count(*),2) cm_per_order
 FROM o JOIN store_cost USING (city) WHERE since_launch AND period='night' GROUP BY 1 ORDER BY 3""")
show("Q8 night repeat rate %", """SELECT round(100.0*avg((n>=2)::INT),2) pct, count(*) night_customers FROM
 (SELECT customer_id, count(*) n FROM o WHERE since_launch AND period='night' GROUP BY 1)""")
show("Q10 duplicates removed", "SELECT (SELECT count(*) FROM raw_orders)-(SELECT count(*) FROM dedup) n")
show("Q11 UTC rows", "SELECT count(*) n FROM raw_orders WHERE created_at LIKE '%Z'")
show("Q12 experiment", """WITH u AS (
 SELECT e.customer_id, e.experiment_group g, count(o.order_id) n FROM raw_experiment_assignment e
 LEFT JOIN o ON o.customer_id=e.customer_id AND o.since_launch AND o.period='night' GROUP BY 1,2),
 a AS (SELECT g, count(*) users, sum(n) night_orders, avg(n) per_user FROM u GROUP BY 1)
 SELECT g, users, night_orders, round(per_user,4) per_user,
 round(100*(per_user/(SELECT per_user FROM a WHERE g='control')-1),2) lift_pct FROM a ORDER BY 1""")
