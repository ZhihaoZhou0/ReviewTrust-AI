# IDS 706 — McAuley All_Beauty multi-source extension

These files are designed to be added to the existing ReviewTrust-AI repository (commit `c03357d`). They do **not** replace the original DataHive ETL, B1/B2 code or Streamlit dashboard.

## Setup (PowerShell at repository root, with `.venv` active)

```powershell
python -m pip install -r requirements-pipeline.txt
python -m pytest tests/test_mcauley_multisource.py -q
python -m pipeline.mcauley_multisource prepare --limit 20000 --seed 706
```

`prepare` downloads the McAuley review JSONL **and** metadata JSONL unless already present under `data/raw/mcauley/`. Downloads may be large. A deterministic candidate sample is filtered for valid review fields and matching valid product metadata. If fewer than 20,000 matched records are available, increase `--candidate-limit` (e.g. `120000`) and rerun.

**Do not commit downloaded `.jsonl` or the generated CSV files.** They can be recreated using the instructions above.

Review the generated report at `docs/mcauley-ingestion-report.json` and prepared output in `data/processed/mcauley_*.csv` before loading.

### Critical: database preservation

**Before the database load, back up your Docker PostgreSQL volume/database.** Do not run `docker compose down -v` or rebuild your original database.

After PostgreSQL is running with existing DataHive data:

```powershell
python -m pipeline.mcauley_multisource load
python -m pipeline.mcauley_multisource verify
```

The loader reads `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` using the existing repository conventions. It applies the safe additive `database/migrate_multisource.sql` in the same transaction. DataHive records and their source positions remain unchanged.

If an ASIN already exists, the loader retains the original DataHive product metadata and links incoming McAuley reviews to the existing product. No product overwrite occurs. McAuley rows have separate source provenance. Unexpected changes to existing McAuley metadata or conflicting review positions fail safely.

**Rerun note:** both `prepare` and `load` are idempotent for the same inputs. Identical source positions are skipped; changed content at an existing position fails safely. If sampling settings change, the source-specific original line number keeps record identity stable.

### Intended output

- Shared `reviewtrust.products` and `reviewtrust.reviews` tables.
- Source provenance: `source_dataset` = `datahive` or `mcauley_all_beauty_2023`.
- Same cleaned CSV columns as `pipeline/clean_dataset.py`.
- Sample size 20,000 reviews (change via `--limit`).
- Separate original source files and transparent quality report.

### Airflow handoff

Haoye can orchestrate `prepare` and `load` after the local run has been verified. Do not put API secrets into the DAG.

### Important model / dashboard scope

This change safely integrates both sources into PostgreSQL and enables cross-source SQL analysis. Existing precomputed B1/B2 CSVs and the dashboard's precomputed result files are **not automatically regenerated** by this module. This is intentional to preserve the working Hackathon demo. Andy's final system integration step should choose which derived tables and display views to refresh after validating the new data.

### Source-aware SQL example

```sql
SELECT source_dataset, count(*) AS reviews, round(avg(stars), 2) AS avg_stars
FROM reviewtrust.reviews
GROUP BY source_dataset
ORDER BY source_dataset;
```

### Test scope

Offline fixture tests cover schema mapping, rating/time validation, metadata integrity and deterministic selection. A live 20k-row download and PostgreSQL Docker load must be verified on the user's machine because those external services are not available in the file-build environment.
