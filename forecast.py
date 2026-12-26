"""Bonus: 4-week forecast of night orders (weeks 17-20 = 23 Nov to 20 Dec 2026).
Run from the data folder after analysis.py works:  python forecast.py
Needs:  pip install matplotlib numpy

Only 8 weeks of night history exist (weeks 9-16), so the forecast is deliberately simple:
  Base  = average of the last 3 weeks (demand has been roughly flat since week 12)
  Low   = straight-line trend over all 8 weeks continued (assumes the early decline keeps going)
  High  = average of all 8 weeks (assumes demand recovers to its overall level)
The range around the base uses the typical miss of this method in a backtest.
"""
import contextlib, io
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

with contextlib.redirect_stdout(io.StringIO()):
    import analysis
con = analysis.con

weekly = con.sql("""
SELECT (date_diff('day', DATE '2026-08-03', created_ist::DATE)//7)+1 AS week, city,
       count(*) AS orders, avg(net_rev-rider-7) AS margin_before_store
FROM o WHERE since_launch AND period='night' GROUP BY 1,2 ORDER BY 1,2""").df()
tot = weekly.groupby("week").agg(orders=("orders", "sum")).orders
y = tot.values.astype(float); weeks = tot.index.values          # weeks 9..16
H = 4; future = np.arange(weeks[-1] + 1, weeks[-1] + 1 + H)       # weeks 17..20

def base(tr): return tr[-3:].mean()
def low(tr, h):                                                    # linear trend, h weeks ahead
    b = np.polyfit(np.arange(len(tr)), tr, 1); return np.polyval(b, len(tr) - 1 + h)
def high(tr): return tr.mean()

print("=== 1. Backtest: forecast each week from the weeks before it (1 week ahead) ===")
rows = []
for k in range(4, len(y)):
    rows.append((int(weeks[k]), y[k], base(y[:k]), y[:k][-4:].mean(), low(y[:k], 1), y[k-1]))
bt = pd.DataFrame(rows, columns=["week", "actual", "avg_last3", "avg_last4", "trend", "last_week"]).round(0)
print(bt.to_string(index=False))
for c in ["avg_last3", "avg_last4", "trend", "last_week"]:
    e = bt.actual - bt[c]
    print(f"{c:10s} average miss {abs(e).mean():6.1f} orders/week   RMSE {np.sqrt((e**2).mean()):6.1f}")
rmse = np.sqrt(((bt.actual - bt.avg_last3) ** 2).mean())
print(f"\nThe 'average of last 3 weeks' method is used as the base. Its typical miss is about {rmse:.0f} orders a week,")
print("so the range below is base +/- 1.96 x that. With only 4 backtest points this range is rough.")

print("\n=== 2. Forecast of total night orders per week ===")
b = base(y)
fc = pd.DataFrame({"week": future,
                   "dates": [f"{(pd.Timestamp('2026-08-03') + pd.Timedelta(days=7*(w-1))):%d %b} - "
                             f"{(pd.Timestamp('2026-08-03') + pd.Timedelta(days=7*(w-1)+6)):%d %b}" for w in future],
                   "base": b, "range_low": b - 1.96 * rmse, "range_high": b + 1.96 * rmse,
                   "scenario_low_trend": [low(y, h) for h in range(1, H + 1)], "scenario_high": high(y)}).round(0)
print(fc.to_string(index=False))
print(f"4-week total (base): {4*b:,.0f} night orders; scenarios {fc.scenario_low_trend.sum():,.0f} to {4*high(y):,.0f}")

print("\n=== 3. Base forecast by city (average of last 3 weeks) ===")
pc = weekly.pivot(index="week", columns="city", values="orders")
city = pd.DataFrame({"last_3wk_avg": pc.iloc[-3:].mean().round(0), "week16_actual": pc.iloc[-1], "week9_actual": pc.iloc[0]})
city["change_wk9_to_wk16_%"] = (100 * (city.week16_actual / city.week9_actual - 1)).round(1)
print(city.to_string())

print("\n=== 4. What the forecast means for money (base case, per week) ===")
m = weekly[weekly.week >= weekly.week.max() - 2]
mpo = np.average(m.margin_before_store, weights=m.orders)
store_week = 16 * 7 * 2300.0                                        # 16 night stores x 7 nights x Rs 2,300
contrib = b * mpo
print(f"Margin before store cost: Rs {mpo:.1f} per order (last 3 weeks)  x {b:,.0f} orders = Rs {contrib:,.0f} per week")
print(f"Fixed night store cost:   16 stores x 7 nights x Rs 2,300 = Rs {store_week:,.0f} per week")
print(f"Forecast night margin:    Rs {contrib - store_week:,.0f} per week  (about Rs {4*(contrib-store_week)/1e5:.1f} lakh over 4 weeks)")
print(f"Orders needed per week to break even: {store_week/mpo:,.0f}  (forecast is {100*b/(store_week/mpo):.0f}% of that)")
print("With 2 night stores in Gurugram and Hyderabad instead of 4 each, fixed cost falls by Rs "
      f"{4*7*2300:,.0f} per week, if their orders hold.")

# chart
fig, ax = plt.subplots(figsize=(7.4, 3.2), dpi=150)
ax.plot(weeks, y, marker="o", color="#1f4e79", label="Actual night orders")
ax.plot(future, fc.base, marker="o", color="#c0392b", label="Base forecast")
ax.fill_between(future, fc.range_low, fc.range_high, color="#c0392b", alpha=0.15, label="Range (about 95%)")
ax.plot(future, fc.scenario_low_trend, "--", color="#7f8c8d", label="Low: trend continues")
ax.plot(future, fc.scenario_high, "--", color="#27ae60", label="High: 8-week average")
ax.set_xlabel("Week (1 = 3 Aug 2026; night launch = week 9)"); ax.set_ylabel("Night orders per week")
ax.set_xticks(list(weeks) + list(future)); ax.grid(alpha=0.25); ax.legend(fontsize=7, loc="upper right")
ax.set_ylim(3000, 4200); fig.tight_layout(); fig.savefig("forecast_chart.png"); print("\nSaved forecast_chart.png")
