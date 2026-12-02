# SQL analytics and data quality

The [PostgreSQL query suite](../database/data_quality.sql) reads one consistent snapshot in a read-only, repeatable-read transaction. The [results folder](evidence/data-quality/) contains six aggregate CSVs and two charts.

| Query | Output | Measurement |
| --- | --- | --- |
| 1. Source coverage | [CSV](evidence/data-quality/01_source_coverage.csv) | Catalog ownership, ASINs with reviews, shared reviewed ASINs, review counts and reviews per reviewed product |
| 2. Rating distribution | [CSV](evidence/data-quality/02_rating_distribution.csv) | Counts and within-source shares for all five star buckets |
| 3. Missingness | [CSV](evidence/data-quality/03_missingness.csv) | Null or whitespace-only review text fields and null boolean or numeric fields |
| 4. Duplicate checks | [CSV](evidence/data-quality/04_duplicate_checks.csv) | Repeated source row positions, source review IDs and content hashes, measured separately |
| 5. Integrity checks | [CSV](evidence/data-quality/05_integrity_checks.csv) | Missing or out-of-range ratings, missing or future dates, orphan reviews and observed date bounds |
| 6. Monthly trends | [CSV](evidence/data-quality/06_monthly_trends.csv) | Publication-month counts, mean ratings and year-over-year volume change across a dense calendar per source |

## Reproduce the exports

Run the queries after both sources are available in PostgreSQL. Set the standard PostgreSQL client connection variables for your environment. The local Docker defaults are documented in [database setup](operations/database-setup.md).

```bash
psql -X -w -v ON_ERROR_STOP=1 -f database/data_quality.sql
sql_file="$PWD/database/data_quality.sql"
export_dir="$(mktemp -d)"
(cd "$export_dir" && psql -X -w -q -v ON_ERROR_STOP=1 -v export_csv=true -f "$sql_file")
python -m scripts.analysis.plot_data_quality "$export_dir"
```

Chart generation requires Matplotlib. CSV exports require only the PostgreSQL client and database.

## December 1, 2026 snapshot findings

The results come from PostgreSQL 16 after a fresh Airflow run of the pinned DataHive snapshot and the McAuley All_Beauty sample of 20,000 reviews prepared with seed 706 and a candidate limit of 80,000. Source inputs and validation logs are recorded in the [Airflow verification notes](airflow-incremental.md#december-1-2026-validation).

| Source | Catalog products | Reviewed ASINs | Reviews | Reviews per reviewed ASIN |
| --- | ---: | ---: | ---: | ---: |
| DataHive | 2,727 | 2,689 | 255,966 | 95.19 |
| McAuley All_Beauty | 12,881 | 12,882 | 20,000 | 1.55 |

The database contains **275,966 reviews and 15,608 products**. One ASIN has reviews in both datasets, with catalog metadata owned by DataHive. That shared ASIN explains why McAuley's reviewed ASIN count exceeds its catalog count by one.

### Rating distribution

DataHive has 75.467% five-star reviews and 1.197% one-star reviews. McAuley has 60.085% five-star reviews and 14.785% one-star reviews. These are row-weighted shares. DataHive has substantially more reviews per ASIN and retains repeated source observations. The McAuley sample is filtered for valid review text and matching product metadata. Differences in product coverage, date bounds and selection limit population-level comparisons.

![Horizontal bars comparing review shares at each star rating, labelled with percentages and source sample sizes](evidence/data-quality/rating-distribution-by-source.png)

### Missingness, repeated records and integrity

- DataHive has 211 blank or null bodies (0.082%), 1,333 missing titles (0.521%), 1,333 missing user IDs (0.521%), and 2,423 unknown verified-purchase flags (0.947%). The SQL treats an explicit false flag as observed.
- McAuley leaves review URL and variation unpopulated by design. The sample has text in every review body. The helpful-vote field has full stored coverage, and ETL may replace a missing source value with zero.
- DataHive has 3,832 excess rows across 3,825 repeated content hashes and 8,270 excess rows across 6,577 repeated source review IDs. These measures overlap. DataHive preserves distinct source positions so analyses can choose their own deduplication rule. McAuley filters repeated raw content hashes before sampling and generates review IDs from source positions. Its zero excess rows reflect those rules. The checks evaluate within-source keys.
- Both sources have zero missing or out-of-range review and catalog ratings, missing or future review dates, orphan reviews, and repeated source positions. These are quality checks on loaded rows. PostgreSQL enforces valid ratings and product references, and the upstream [McAuley ingestion report](evidence/etl/mcauley-ingestion-report.json) records 720 rows rejected for missing or invalid required fields.

### Publication trends

DataHive spans July 1999 to July 2025 and peaks in June 2025 at 68,882 reviews. About 76.6% of its rows were published in 2025. McAuley spans October 2002 to September 2023 and peaks in March 2021 at 421 reviews. The chart uses separate y-axis scales because the two datasets have different observation volumes. These are counts in the imported snapshots and can reflect source collection and sample coverage. Use the year-over-year column when both months are interior to the observed window and the prior-year count is positive. The boundary flag identifies the first and last observed month for each source.

![Two time-series panels showing monthly review counts for DataHive and McAuley with independent vertical scales](evidence/data-quality/monthly_review_trends.png)
