"""M2: contribution margin build-up by hour band and by city (orders since 28 Sep 2026).
Run from the data folder after analysis.py works:  python unit_economics.py

Margin per order = 22% of (GMV - discount) + delivery fee   (net revenue, from cost_sheet.json)
                   - rider cost (by hour) - Rs 7 packaging - night store cost
Night store cost = Rs 2,300 x 16 night stores x 56 nights, spread over night orders
(empty store-nights included). It applies to the 00-04 band only.
"""
import contextlib, io
import pandas as pd
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)

with contextlib.redirect_stdout(io.StringIO()):   # reuse the cleaned tables, hide their printouts
    import analysis
con = analysis.con

BAND = """CASE WHEN hr < 4 THEN '1. Night 00-04' WHEN hr < 8 THEN '2. Early 04-08'
  WHEN hr < 12 THEN '3. Morning 08-12' WHEN hr < 16 THEN '4. Afternoon 12-16'
  WHEN hr < 20 THEN '5. Evening 16-20' ELSE '6. Late 20-24' END"""

def waterfall(group_cols):
    """Per-order build-up, one row per group. Fixed store cost goes to night orders only."""
    keys = ", ".join(group_cols)
    city_key = "city" in group_cols
    store = "(SELECT sum(cost) FROM store_cost" + (" WHERE city = g.city)" if city_key else ")")
    return con.sql(f"""
    WITH x AS (SELECT *, {BAND} AS band FROM o WHERE since_launch),
    g AS (SELECT {keys}, any_value(hr < 4) is_night, count(*) n,
            sum(gmv) gmv, sum(discount) disc, sum(0.22*(gmv-discount)) goods,
            sum(delivery_fee) fees, sum(rider) rider, sum(refund) refunds
          FROM x GROUP BY {keys}),
    h AS (SELECT g.*, CASE WHEN is_night THEN {store} ELSE 0 END AS store FROM g)
    SELECT {keys}, n AS orders,
      round(gmv/n,1) gmv_per_order, round(disc/n,1) discount, round(goods/n,1) goods_margin,
      round(fees/n,1) delivery_fee, round((goods+fees)/n,1) net_revenue,
      round(rider/n,1) rider_cost, 7.0 AS packaging, round(store/n,1) store_cost,
      round((goods+fees-rider-7*n-store)/n,1) margin_per_order,
      round((goods+fees-rider-7*n-store-refunds)/n,1) margin_if_refunds_deducted,
      round(goods+fees-rider-7*n-store) total_margin
    FROM h ORDER BY {keys}""").df()

print("=== 1. By hour band ===")
print(waterfall(["band"]).to_string(index=False))

print("\n=== 2. Night vs day, by city ===")
print(con.sql("""
    WITH g AS (SELECT city, period, count(*) n, sum(gmv) gmv, sum(discount) disc,
        sum(0.22*(gmv-discount)) goods, sum(delivery_fee) fees, sum(rider) rider, sum(refund) refunds
      FROM o WHERE since_launch GROUP BY 1,2),
    h AS (SELECT g.*, CASE WHEN period='night' THEN cost ELSE 0 END AS store FROM g JOIN store_cost USING (city))
    SELECT city, period, n AS orders, round(gmv/n,1) gmv_per_order, round(disc/n,1) discount,
      round(goods/n,1) goods_margin, round(fees/n,1) delivery_fee, round((goods+fees)/n,1) net_revenue,
      round(rider/n,1) rider_cost, 7.0 AS packaging, round(store/n,1) store_cost,
      round((goods+fees-rider-7*n-store)/n,1) margin_per_order,
      round((goods+fees-rider-7*n-store-refunds)/n,1) margin_if_refunds_deducted,
      round(goods+fees-rider-7*n-store) total_margin
    FROM h ORDER BY period DESC, city""").df().to_string(index=False))

print("\n=== 3. Night orders: margin BEFORE the fixed store cost, by clock hour ===")
print(con.sql("""SELECT hr, count(*) orders, round(avg(net_rev-rider-7),1) margin_before_store_cost
  FROM o WHERE since_launch AND hr < 4 GROUP BY 1 ORDER BY 1""").df().to_string(index=False))

print("\n=== 4. Break-even: night orders needed to cover the fixed store cost ===")
print(con.sql("""
WITH v AS (SELECT city, count(*) n, avg(net_rev-rider-7) cm FROM o WHERE since_launch AND period='night' GROUP BY 1)
SELECT city, n AS actual_orders, round(cm,1) margin_before_store_cost, round(cost/cm) breakeven_orders,
  round(cost/cm/n,2) times_current_volume
FROM v JOIN store_cost USING (city) ORDER BY city""").df().to_string(index=False))

print("\n=== 5. Total margin since launch (Rs) ===")
print(con.sql("""
SELECT period, round(sum(net_rev-rider-7) - CASE WHEN period='night' THEN (SELECT sum(cost) FROM store_cost) ELSE 0 END) total_margin
FROM o WHERE since_launch GROUP BY period ORDER BY period""").df().to_string(index=False))
