"""Creates dashboard_data.parquet: one row per cleaned delivered order (small enough for GitHub).
Run from the data folder after analysis.py works:  python export_dashboard_data.py
Customer ids are replaced with anonymous numbers.
"""
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    import analysis
con = analysis.con
# Night store cost (Rs 2,300 per night-enabled store per night) spread over that city-week's night orders
con.sql("""
CREATE TABLE sc AS
SELECT s.city, w.week, count(*) * 7 * 2300.0 AS cost
FROM read_csv('stores.csv') s CROSS JOIN (SELECT unnest(range(9, 17)) AS week) w
WHERE s.night_enabled GROUP BY 1, 2""")
con.sql("""
COPY (
  SELECT dense_rank() OVER (ORDER BY o.customer_id) AS cust,
    o.created_ist::DATE AS date,
    (date_diff('day', DATE '2026-08-03', o.created_ist::DATE) // 7) + 1 AS week,
    o.hr, o.period, o.since_launch, o.city,
    coalesce(e.experiment_group, 'unassigned') AS exp_group,
    o.gmv, o.discount, o.delivery_fee, o.refund,
    CASE WHEN o.period='night' AND o.since_launch THEN sc.cost / count(*) FILTER (WHERE o.period='night' AND o.since_launch) OVER (PARTITION BY o.city, sc.week) ELSE 0 END AS store_cost,
    round(0.22*(o.gmv-o.discount) + o.delivery_fee, 2) AS net_rev,
    o.rider, (o.delivered_minutes <= o.promised_minutes) AS on_time
  FROM o LEFT JOIN raw_experiment_assignment e USING (customer_id)
  LEFT JOIN sc ON sc.city = o.city AND sc.week = (date_diff('day', DATE '2026-08-03', o.created_ist::DATE) // 7) + 1
) TO 'dashboard_data.parquet' (FORMAT parquet, COMPRESSION zstd)""")
n = con.sql("SELECT count(*) FROM read_parquet('dashboard_data.parquet')").fetchall()[0][0]
print("Wrote dashboard_data.parquet with", n, "rows")
