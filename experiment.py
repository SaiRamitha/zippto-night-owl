"""Experiment readout: free night delivery (free_delivery) vs control.
Run after analysis.py works, from the same folder:  python experiment.py
Needs:  pip install scipy numpy
"""
import contextlib, io
import numpy as np
import pandas as pd
from scipy import stats

with contextlib.redirect_stdout(io.StringIO()):   # reuse the cleaned tables, hide the printouts
    import analysis
con = analysis.con
rng = np.random.default_rng(42)

# ---- one row per ASSIGNED user (users with no orders count as zero) ----
users = con.sql("""
WITH n AS (
  SELECT customer_id,
    count(*) FILTER (WHERE since_launch AND period='night') night_orders,
    sum(gmv) FILTER (WHERE since_launch AND period='night') night_gmv,
    sum(net_rev-rider-7) FILTER (WHERE since_launch AND period='night') night_margin,
    count(*) FILTER (WHERE since_launch AND period='day') day_orders,
    count(*) FILTER (WHERE NOT since_launch) pre_orders,
    sum(gmv) FILTER (WHERE NOT since_launch) pre_gmv
  FROM o GROUP BY 1)
SELECT e.customer_id, e.experiment_group g, c.city, c.signup_date::DATE signup,
  coalesce(night_orders,0) night_orders, coalesce(night_gmv,0) night_gmv,
  coalesce(night_margin,0) night_margin, coalesce(day_orders,0) day_orders,
  coalesce(pre_orders,0) pre_orders, coalesce(pre_gmv,0) pre_gmv
FROM raw_experiment_assignment e
JOIN read_csv('customers.csv') c USING (customer_id)
LEFT JOIN n USING (customer_id)""").df()
users["t"] = (users.g == "free_delivery").astype(int)
T, C = users[users.t == 1], users[users.t == 0]

def diff_ci(a, b):
    """difference in means (a-b), 95% CI and p-value (Welch)"""
    d = a.mean() - b.mean()
    se = np.sqrt(a.var(ddof=1)/len(a) + b.var(ddof=1)/len(b))
    return d, d-1.96*se, d+1.96*se, stats.ttest_ind(a, b, equal_var=False).pvalue

def lift_ci(a, b, reps=2000):
    """% lift of a over b with a bootstrap 95% CI (resample users)"""
    est = a.mean()/b.mean() - 1
    boots = [rng.choice(a, len(a)).mean()/rng.choice(b, len(b)).mean() - 1 for _ in range(reps)]
    return 100*est, *100*np.percentile(boots, [2.5, 97.5])

print("=== 1. RANDOMISATION CHECKS ===")
n_t, n_c = len(T), len(C)
print(f"Group sizes: free={n_t}, control={n_c}; split test p={stats.binomtest(n_t, n_t+n_c, 0.5).pvalue:.3f}")
chi = stats.chi2_contingency(pd.crosstab(users.city, users.g))
print(f"City mix by group: chi-square p={chi.pvalue:.3f}")
for label, col in [("Signup date (days)", (users.signup - pd.Timestamp("2026-01-01")).dt.days),
                   ("Pre-launch orders per user", users.pre_orders), ("Pre-launch GMV per user", users.pre_gmv)]:
    a, b = col[users.t == 1], col[users.t == 0]
    print(f"{label}: free={a.mean():.3f} control={b.mean():.3f}  p={stats.ttest_ind(a, b, equal_var=False).pvalue:.3f}")
print("(p-values above 0.05 mean no sign that the groups started out different)")

print("\n=== 2. EFFECT ON NIGHT BEHAVIOUR (since launch) ===")
conv_t, conv_c = (T.night_orders > 0).mean(), (C.night_orders > 0).mean()
p_pool = ((T.night_orders > 0).sum() + (C.night_orders > 0).sum())/(n_t+n_c)
z = (conv_t-conv_c)/np.sqrt(p_pool*(1-p_pool)*(1/n_t+1/n_c))
se = np.sqrt(conv_t*(1-conv_t)/n_t + conv_c*(1-conv_c)/n_c)
print(f"Conversion (% users with a night order): free={100*conv_t:.2f}% control={100*conv_c:.2f}% "
      f"diff={100*(conv_t-conv_c):.2f} pts (95% CI {100*(conv_t-conv_c-1.96*se):.2f} to {100*(conv_t-conv_c+1.96*se):.2f}), "
      f"p={2*(1-stats.norm.cdf(abs(z))):.4f}")
d, lo, hi, p = diff_ci(T.night_orders, C.night_orders)
l, ll, lh = lift_ci(T.night_orders.values, C.night_orders.values)
print(f"Frequency (night orders per assigned user): free={T.night_orders.mean():.4f} control={C.night_orders.mean():.4f} "
      f"diff={d:.4f} (CI {lo:.4f} to {hi:.4f}), p={p:.4f}; lift {l:.1f}% (CI {ll:.1f}% to {lh:.1f}%)")

ords = con.sql("""SELECT e.experiment_group g, o.gmv, o.net_rev-o.rider-7 AS margin
  FROM o JOIN raw_experiment_assignment e USING (customer_id) WHERE since_launch AND period='night'""").df()
a, b = ords[ords.g == "free_delivery"], ords[ords.g == "control"]
d, lo, hi, p = diff_ci(a.gmv, b.gmv)
print(f"AOV of night orders: free={a.gmv.mean():.2f} control={b.gmv.mean():.2f} diff={d:.2f} (CI {lo:.2f} to {hi:.2f}), p={p:.4f}")
d, lo, hi, p = diff_ci(a.margin, b.margin)
print(f"Margin per night order before fixed store cost: free={a.margin.mean():.2f} control={b.margin.mean():.2f} diff={d:.2f} (CI {lo:.2f} to {hi:.2f}), p={p:.4f}")
d, lo, hi, p = diff_ci(T.night_margin, C.night_margin)
print(f"Margin per ASSIGNED user before fixed store cost: free={T.night_margin.mean():.2f} control={C.night_margin.mean():.2f} "
      f"diff={d:.2f} (CI {lo:.2f} to {hi:.2f}), p={p:.4f}")
tot = d * n_t
print(f"  => extra night margin from free delivery across the {n_t} users in that group: about Rs {tot:,.0f} "
      f"(CI {lo*n_t:,.0f} to {hi*n_t:,.0f}). Fixed night store cost is the same in both groups.")

print("\n=== 3. SPILLOVER: do free-delivery users order more in the DAY too? ===")
d, lo, hi, p = diff_ci(T.day_orders, C.day_orders)
print(f"Day orders per user: free={T.day_orders.mean():.3f} control={C.day_orders.mean():.3f} diff={d:.3f} (CI {lo:.3f} to {hi:.3f}), p={p:.3f}")

print("\n=== 4. NOVELTY CHECK: lift by week since launch ===")
wk = con.sql("""SELECT e.customer_id, e.experiment_group g,
   (date_diff('day', DATE '2026-09-28', created_ist::DATE)//7)+1 AS wk
   FROM o JOIN raw_experiment_assignment e USING (customer_id) WHERE since_launch AND period='night'""").df()
cnt = wk.groupby(["wk", "g"]).size().unstack()
rows = []
for w in cnt.index:
    ft, fc = cnt.loc[w, "free_delivery"]/n_t, cnt.loc[w, "control"]/n_c
    rows.append((int(w), round(ft, 4), round(fc, 4), round(100*(ft/fc-1), 1)))
print(pd.DataFrame(rows, columns=["week", "free_per_user", "control_per_user", "lift_%"]).to_string(index=False))
early, late = cnt.index <= 4, cnt.index >= 5
def lift_of(mask):
    return (cnt.loc[mask, "free_delivery"].sum()/n_t)/(cnt.loc[mask, "control"].sum()/n_c) - 1
print(f"Weeks 1-4 lift: {100*lift_of(early):.1f}%   Weeks 5-8 lift: {100*lift_of(late):.1f}%")
# bootstrap the difference between early and late lift, resampling users
per = wk.assign(early=wk.wk <= 4).groupby(["customer_id", "early"]).size().unstack(fill_value=0)
per = users[["customer_id", "t"]].merge(per, left_on="customer_id", right_index=True, how="left").fillna(0)
E_, L_, tt = per[True].values, per[False].values, per.t.values
diffs = []
for _ in range(1000):
    idx = rng.integers(0, len(per), len(per)); t_, e_, l_ = tt[idx], E_[idx], L_[idx]
    le = e_[t_ == 1].mean()/e_[t_ == 0].mean(); ll_ = l_[t_ == 1].mean()/l_[t_ == 0].mean()
    diffs.append(100*(ll_ - le))
lo, hi = np.percentile(diffs, [2.5, 97.5])
print(f"Late minus early lift: {100*(lift_of(late)-lift_of(early)):.1f} pts (95% CI {lo:.1f} to {hi:.1f}). "
      f"If the CI includes 0, there is no clear fading (novelty) effect.")
