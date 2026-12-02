# McAuley All_Beauty ingestion and analytics

The McAuley Lab Amazon Reviews 2023 All_Beauty sample uses the same cleaned
field contract and PostgreSQL tables as DataHive. The [Airflow DAG](airflow-incremental.md)
prepares, loads and verifies the sample, then refreshes the dashboard's B1 and
B2 analysis files. The commands below run the same steps independently.

## Prepare, load and verify

Run from the repository root in the Python environment described in the
[setup guide](../README.md#run-locally). Start PostgreSQL and initialize the
[DataHive snapshot](operations/database-setup.md) before running the standalone loader.
Set `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER` and `PGPASSWORD` if your
connection settings differ from the local defaults.

```bash
python -m pipeline.mcauley_multisource prepare --limit 20000 --seed 706 --report data/processed/mcauley-ingestion-report.json
python -m pipeline.mcauley_multisource load
python -m pipeline.mcauley_multisource verify --expected-sample-size 20000
```

Preparation reuses local `All_Beauty.jsonl` and `meta_All_Beauty.jsonl` files
in `data/raw/mcauley/` when available. Otherwise, it downloads the source
files. It filters invalid reviews, matches eligible product metadata and
writes two cleaned CSVs in `data/processed/`. The report records the
selection and exclusions. If too few eligible rows match, inspect the
source files and consider increasing `--candidate-limit`. Raw files and
the generated McAuley CSVs stay local.

The loader adds provenance in the same transaction as the import. Reviews
carry the source label `mcauley_all_beauty_2023` and can reference a product
whose catalog metadata came from DataHive. Identical replays preserve the
stored rows. Conflicting content at a previously loaded source position
fails the default load. Verification checks for orphan reviews and matches
the expected sample by source position and content hash.

## Refresh dashboard analysis

```bash
python -m pipeline.analyze_mcauley --min-reviews 10 --if-changed --report data/processed/mcauley-analysis-report.json
```

The analysis reads PostgreSQL in read-only mode. It includes ASINs with at
least 10 McAuley reviews by default and excludes ASINs with reviews from
multiple sources because the analysis uses McAuley reviews only. It
writes `mcauley_product_rating_comparison.csv` and
`mcauley_product_pros_cons_cards.csv` to `data/processed/`. The dashboard
reads these alongside the existing DataHive files and uses the DataHive
result if an ASIN is present in both sets of files.

To inspect the refresh, find an ASIN in the new comparison CSV and look it
up in **Explore** after the dashboard cache refreshes. B2 can show an empty
theme list when the evidence falls below its thresholds. The sample and the
review-count cutoff describe the local demo's coverage.

See the [SQL data quality results](sql-data-quality.md) for cross-source
comparisons and the [Airflow run evidence](airflow-incremental.md#verification)
for full import and replay checks. Run the
[automated test suite](../README.md#automated-testing) for fixture and
PostgreSQL integration coverage.
