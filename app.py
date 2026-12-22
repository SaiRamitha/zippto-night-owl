"""Zippto Night Owl dashboard (Streamlit). Reads dashboard_data.parquet (cleaned delivered orders)."""
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")

BANDS = ["Night 00-04", "Early 04-08", "Morning 08-12", "Afternoon 12-16", "Evening 16-20", "Late 20-24"]

@st.cache_data
def load():
    d = pd.read_parquet("dashboard_data.parquet")
    d["band"] = pd.cut(d.hr, [-1, 3, 7, 11, 15, 19, 23], labels=BANDS).astype(str)
    d["packaging"] = 7.0
    d["margin"] = d.net_rev - d.rider - d.packaging - d.store_cost
    d["margin_after_refunds"] = d.margin - d.refund
    d["week_start"] = pd.Timestamp("2026-08-03") + pd.to_timedelta((d.week - 1) * 7, unit="D")
    return d

df = load()

st.title("Zippto Night Owl: are late-night orders making or losing money?")
st.caption("Cleaned delivered orders, IST. Night = 00:00 to 04:00. Night delivery launched 28 Sep 2026 (week 9). "
           "Margin = 22% of (GMV - discount) + delivery fee - rider - Rs 7 packaging - night store cost.")

# ---------- filters ----------
with st.sidebar:
    st.header("Filters")
    cities = st.multiselect("City", sorted(df.city.unique()), default=sorted(df.city.unique()))
    bands = st.multiselect("Hour band", BANDS, default=BANDS)
    w1, w2 = st.slider("Week (1 = 3 Aug; night launch = week 9)", 1, 16, (1, 16))
    group = st.radio("Experiment group", ["All", "free_delivery", "control"], horizontal=True)
    refunds = st.checkbox("Deduct refunds from margin", value=False)
    st.caption("Experiment groups only differ for night orders from week 9. Pick weeks 9 to 16 to compare them fairly.")

f = df[df.city.isin(cities) & df.band.isin(bands) & df.week.between(w1, w2)]
if group != "All":
    f = f[f.exp_group == group]
mcol = "margin_after_refunds" if refunds else "margin"

if f.empty:
    st.warning("No orders match these filters.")
    st.stop()

def kpis(x):
    cust = x.groupby("cust").size()
    return dict(orders=len(x), gmv=x.gmv.sum(), aov=x.gmv.mean(), margin_per_order=x[mcol].mean(),
                total_margin=x[mcol].sum(), repeat=100 * (cust >= 2).mean(), on_time=100 * x.on_time.mean(),
                refund_rate=100 * x.refund.sum() / x.gmv.sum())

k = kpis(f)
c = st.columns(6)
c[0].metric("Orders", f"{k['orders']:,}")
c[1].metric("GMV", f"Rs {k['gmv']/1e7:.2f} cr")
c[2].metric("AOV", f"Rs {k['aov']:.0f}")
c[3].metric("Margin per order", f"Rs {k['margin_per_order']:.1f}")
c[4].metric("Repeat rate", f"{k['repeat']:.1f}%", help="Customers with 2+ orders within the selected filters, as a share of customers with 1+")
c[5].metric("On-time", f"{k['on_time']:.1f}%")

tab1, tab2, tab3 = st.tabs(["Trend by week", "Drill-down", "Margin build-up"])

with tab1:
    wk = f.groupby(["week", "period"]).agg(orders=("gmv", "size"), margin_per_order=(mcol, "mean"),
                                           on_time=("on_time", "mean"), aov=("gmv", "mean")).reset_index()
    wk["on_time"] *= 100
    a, b = st.columns(2)
    a.plotly_chart(px.line(wk, x="week", y="orders", color="period", markers=True, title="Orders per week"), width="stretch")
    b.plotly_chart(px.line(wk, x="week", y="margin_per_order", color="period", markers=True,
                           title="Margin per order (Rs)"), width="stretch")
    a, b = st.columns(2)
    a.plotly_chart(px.line(wk, x="week", y="aov", color="period", markers=True, title="AOV (Rs)"), width="stretch")
    b.plotly_chart(px.line(wk, x="week", y="on_time", color="period", markers=True, title="On-time %"), width="stretch")

with tab2:
    dim = st.selectbox("Break down by", ["city", "band", "week", "exp_group", "period"])
    rows = []
    for key, x in f.groupby(dim):
        rows.append({dim: key, **kpis(x)})
    t = pd.DataFrame(rows).round(1)
    st.dataframe(t, width="stretch", hide_index=True)
    st.plotly_chart(px.bar(t, x=dim, y="margin_per_order", title=f"Margin per order by {dim} (Rs)",
                           color="margin_per_order", color_continuous_scale="RdYlGn"), width="stretch")
    pick = st.selectbox(f"Drill into one {dim}", sorted(t[dim].astype(str)))
    sub = f[f[dim].astype(str) == pick]
    st.markdown(f"**{dim} = {pick}**, by clock hour")
    hh = sub.groupby("hr").agg(orders=("gmv", "size"), aov=("gmv", "mean"), margin_per_order=(mcol, "mean"),
                               on_time=("on_time", "mean")).round(2).reset_index()
    hh["on_time"] = (hh.on_time * 100).round(1)
    st.dataframe(hh, width="stretch", hide_index=True)

with tab3:
    n = len(f)
    steps = pd.DataFrame({"step": ["Goods margin (22% after discount)", "Delivery fee", "Rider cost", "Packaging", "Night store cost"],
                          "Rs per order": [0.22 * (f.gmv - f.discount).sum() / n, f.delivery_fee.sum() / n,
                                           -f.rider.sum() / n, -f.packaging.sum() / n, -f.store_cost.sum() / n]})
    if refunds:
        steps.loc[len(steps)] = ["Refunds", -f.refund.sum() / n]
    steps["Rs per order"] = steps["Rs per order"].round(1)
    st.plotly_chart(px.bar(steps, x="step", y="Rs per order", text="Rs per order", title="From revenue to margin per order (selected orders)"),
                    width="stretch")
    st.write(f"**Margin per order: Rs {steps['Rs per order'].sum():.1f}** over {n:,} orders.")
    st.caption("Night store cost is Rs 2,300 per night-enabled store per night since launch, spread over that city-week's night orders, "
               "so store-nights with no orders are still counted.")
