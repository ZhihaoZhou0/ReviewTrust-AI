# ReviewTrust AI system architecture

ReviewTrust AI loads two historical Amazon review datasets into a shared
PostgreSQL database. The Streamlit dashboard combines catalog and review
queries with precomputed reliability and pros and cons results.

## System architecture diagram

Solid arrows show data movement. Dashed arrows show orchestration and validation.

```mermaid
---
config:
  flowchart:
    nodeSpacing: 24
    rankSpacing: 28
    wrappingWidth: 200
---
flowchart TB
    DATAHIVE["DataHive Amazon Reviews<br/>Pinned CSV snapshot"]
    MCAULEY["McAuley All_Beauty<br/>Metadata and review JSONL"]
    CI["GitHub Actions CI<br/>Push and pull request<br/>Pytest, Ruff and Docker smoke checks"]

    subgraph RUNTIME["Docker Compose · Airflow and PostgreSQL services"]
        AIRFLOW["Apache Airflow<br/>Manual ETL orchestration"]
        DH_ETL["DataHive ETL<br/>Clean, validate and load batches"]
        MC_ETL["McAuley ETL<br/>Sample with Polars, load and verify"]
        PG[("PostgreSQL 16<br/>Products, reviews and checkpoints")]
        MC_NLP["McAuley B1/B2 refresh"]

        AIRFLOW -.-> DH_ETL
        AIRFLOW -.-> MC_ETL
        AIRFLOW -.-> MC_NLP
        DH_ETL --> PG
        MC_ETL --> PG
        PG -->|"Eligible McAuley reviews"| MC_NLP
    end

    DATAHIVE --> DH_ETL
    MCAULEY --> MC_ETL
    CI -.->|"Validates Compose and DAGs"| AIRFLOW
    DH_ETL -->|"Cleaned DataHive reviews"| DH_NLP["DataHive B1/B2 scripts"]
    DH_NLP --> RESULTS[("B1/B2 CSVs<br/>Shared data/processed directory")]
    MC_NLP --> RESULTS
    PG -->|"Read-only queries"| QUALITY["SQL analytics and data quality<br/>CSV exports and charts"]
    PG -->|"Catalog and review evidence"| DASHBOARD["Streamlit Dashboard<br/>Explore, Compare and AI Advisor"]
    RESULTS -->|"Results by ASIN"| DASHBOARD
```

## Data and runtime boundaries

- **Ingestion.** Airflow can prepare McAuley while DataHive is processing.
  McAuley loads after DataHive's database count checks, then verifies the
  prepared sample before the McAuley B1/B2 refresh.
- **Analysis and presentation.** B1 computes review reliability signals and
  adjusted ratings. B2 produces evidence-backed pros and cons. DataHive scripts
  use cleaned review files. The McAuley task reads eligible reviews from
  PostgreSQL. Streamlit reads both sets of CSVs and queries PostgreSQL for
  products and review evidence. Search ranking and the AI Advisor run in the
  dashboard application. The SQL quality reports are standalone outputs.
- **Docker and CI/CD.** Compose runs Airflow and PostgreSQL in containers.
  Airflow shares the host's data directory with the local Streamlit process.
  GitHub Actions runs the test suite against a disposable PostgreSQL service
  and validates the Airflow image and DAGs. The workflow ends after verification.
  The documented run commands start the local demo.

## Database ERD

The [Mermaid ERD](airflow-incremental.md#database-erd) shows the three PostgreSQL
tables and their keys. Reviews from both sources can reference the same product
ASIN. The review's `source_dataset` tracks where the review came from, while the
product's `source_dataset` tracks the origin of its catalog metadata.

See the [Airflow task and database guide](airflow-incremental.md), the
[SQL analytics report](sql-data-quality.md), and the
[CI workflow](../.github/workflows/ci.yml) for implementation details.
