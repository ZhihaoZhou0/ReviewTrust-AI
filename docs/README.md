# Project documentation

| Area | Start here |
| --- | --- |
| Architecture | [System data flow](system-architecture.md) and [PostgreSQL ERD](airflow-incremental.md#database-erd) |
| Source data | [DataHive audit](data/data-audit.md), [field contract](data/data-contract.md) and [McAuley workflow](mcauley-workflow.md) |
| Local operations | [Database setup](operations/database-setup.md), [ETL internals](operations/etl-pipeline.md) and [dashboard guide](operations/dashboard-handoff.md) |
| Analytics | [Review reliability](analysis/b1-review-reliability.md), [Pros and cons extraction](analysis/b2-pros-cons.md) and [SQL data quality](sql-data-quality.md) |
| Verification | [Airflow runs](airflow-incremental.md#verification), [SQL exports and charts](evidence/data-quality/) and [ETL reference reports](evidence/etl/) |

The reports in `evidence/` record completed validations. New runs write
generated reports and analysis files to `data/processed/`. The reviewed
[DataHive manifest](data/data-audit.json) defines the source files and checksums
used by the loader and Airflow.
