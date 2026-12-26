# Zippto Night Owl: are late-night orders making or losing money?

India AI Open 2026, Round 2, Data Analyst (Gen AI) track.

## Deliverables
- **Live dashboard:** https://sairamitha-zippto-night-owl-app-vagapb.streamlit.app/
- **Report with CFO memo (PDF):** [Zippto_Night_Owl_Report.pdf](Zippto_Night_Owl_Report.pdf)
- **Code:** https://github.com/SaiRamitha/zippto-night-owl

## Findings in brief
- Night orders lose **Rs 21.5 per order**; day orders earn **Rs 97.2** (since 28 Sep 2026). Night lost about Rs 6.3 lakh in 8 weeks.
- Each order earns about Rs 48.7 before the fixed Rs 2,300 per store per night. The loss is low volume per night store, especially in Gurugram and Hyderabad.
- Free night delivery raised night orders per user by **14.9%**, but did not add new night users and lost margin (-Rs 12.5 per assigned user). The lift fades from +36.6% in week 1 to about 0% by week 8.

## Files
| File | What it does |
|---|---|
| `analysis.py` | Cleans the data and answers the 12 business questions |
| `unit_economics.py` | Margin build-up by hour band and city, and break-even volumes |
| `experiment.py` | Free delivery vs control: randomisation check, effects, confidence intervals, novelty check |
| `forecast.py` | Bonus: 4-week forecast of night orders (base, low and high scenarios) and what it means for margin |
| `export_dashboard_data.py` | Creates `dashboard_data.parquet` (one row per cleaned delivered order, anonymised customers) |
| `app.py`, `requirements.txt` | The Streamlit dashboard |
| `dashboard_data.parquet` | Cleaned data used by the dashboard |

## How to run
The raw dataset is not included. Download it from the contest page and put its files in the same folder as the scripts.

```
pip install duckdb pandas scipy numpy matplotlib streamlit plotly pyarrow
python analysis.py
python unit_economics.py
python experiment.py
python forecast.py
python export_dashboard_data.py
streamlit run app.py
```

## Method notes
- Timestamps ending in `Z` are UTC and were converted to IST (+5:30) before deciding what counts as night.
- Duplicates were removed after the time zone fix, keeping one row per `order_id`.
- Net revenue follows the cost sheet: 22% of (GMV minus discount) plus delivery fee. Refunds are not deducted from margin by default; the report also shows the result with refunds deducted.
