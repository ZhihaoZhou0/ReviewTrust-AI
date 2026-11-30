# McAuley downstream analysis — IDS 706

## Files

- `pipeline/analyze_mcauley.py` — **new** read-only DB analysis script
- `dashboard/analysis_access.py` — **replace** existing file: load existing B1/B2 outputs and optional separate McAuley outputs
- `tests/test_mcauley_analytics.py` — **new** offline tests

## Run from the project root (PowerShell)

```powershell
python -m pytest tests/test_mcauley_analytics.py -q
python -m pipeline.analyze_mcauley --min-reviews 10
```

**This script reads PostgreSQL but does not modify database rows.** It reuses
existing TF-IDF + review weighting and ABSA implementations; does not retrain
a model and does not recompute old DataHive outputs.

After the script finishes, find:

- `data/processed/mcauley_product_rating_comparison.csv`
- `data/processed/mcauley_product_pros_cons_cards.csv`
- `docs/mcauley-analysis-report.json`

Keep the Dashboard running, then use its top-right **Clear cache** action or
restart Streamlit to refresh its `@st.cache_data(ttl=120)` analysis functions.

For verification, use an ASIN from `mcauley_product_rating_comparison.csv` in
Explore -> Inspect reviews. Both B1 and B2 sections should display, although
B2 may have empty pros/cons if too few repeated themes are found.

## Data integrity decisions

- Products with **at least 10 McAuley review records** are selected.
- ASINs also having non-McAuley review rows are excluded: product-level
  ratings must not be computed from a partial cross-source sample.
- The original `product_rating_comparison.csv` and
  `product_pros_cons_cards.csv` stay unchanged.
- On duplicate ASINs, the Dashboard retains DataHive's earlier result.
- The derived CSVs are **generated local outputs**: commit the script,
  loader, tests, and documentation; do not assume teammates can see the
  generated files without running this command on their own database.
- This sampled McAuley subset is not representative of the full 701k-record
  All_Beauty dataset; a >=10 threshold is a demonstration choice, not a
  guarantee of statistical reliability.
