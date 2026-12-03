# ReviewTrust AI

[![CI workflow status](https://github.com/ZhihaoZhou0/ReviewTrust-AI/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/ZhihaoZhou0/ReviewTrust-AI/actions/workflows/ci.yml?query=branch%3Amain)

**Trust the reviews before you trust the stars.**

*Can a 4.8-star product rating tell you what shoppers really experienced?*

ReviewTrust AI is a consumer-focused product discovery and review intelligence platform developed for a hackathon. It helps shoppers search historical Amazon product data, examine review-reliability signals, understand evidence-backed pros and cons, and compare products against their needs.

The application uses a **historical review snapshot**. Its trust signals are experimental, explainable indicators—not proof that any particular review is fraudulent.

[Run locally](#run-locally) · [System architecture](docs/system-architecture.md) · [SQL analysis](docs/sql-data-quality.md)

[![ReviewTrust AI dashboard with the AI Advisor, Compare, and Explore tabs](docs/assets/readme/dashboard-overview.png)](docs/assets/readme/dashboard-overview.png)

## Key Features

1. **Hybrid product search:** Search by product name, ASIN, or natural-language description. A custom BM25 retriever is combined with pretrained Sentence-BERT (`all-MiniLM-L6-v2`) embeddings using Weighted Reciprocal Rank Fusion (RRF).
2. **Review reliability:** Compare product-page ratings, sample-average ratings, and experimental trust-adjusted ratings; see how many review weights were adjusted.
3. **Evidence-backed pros and cons:** Extract recurring positive and negative product aspects using a lexicon-based NLP pipeline with clause segmentation and negation handling, supported by original review excerpts.
4. **Product comparison:** Compare two products by Amazon URL or product selection, with ratings, trust-adjusted ratings, recurring themes, and original review evidence side by side.
5. **AI Shopping Agent:** Compare up to five supported Amazon products using natural-language preferences, trust-adjusted ratings and review themes, and optional Thinking Machines Inkling preference extraction. When model inference is unavailable, the agent transparently falls back to local parsing.
6. **Three-view Streamlit dashboard:** Navigate between **AI Advisor**, **Compare**, and **Explore** to discover products, inspect evidence, and make comparisons.

### Example workflow

1. In **Explore**, search `something to keep my drinks cold` to find related products without using their exact names.
2. In **Compare**, inspect two products' sampled ratings, trust-adjusted ratings, and recurring pros and cons.
3. In **AI Advisor**, enter shopping priorities and up to five supported Amazon product links to request a review-backed recommendation.

[![Two products compared side by side by product-page rating, review sample mean, and trust-adjusted rating](docs/assets/readme/product-comparison.png)](docs/assets/readme/product-comparison.png)

The **Compare** view brings rating differences and reliability signals into the same view.

### AI Shopping Agent

> I’m choosing an insulated water bottle for my daily commute. Keeping drinks cold, ease of use, and leak resistance matter most.

Give the Advisor a shopping request and up to five Amazon product links.
It checks must-haves against the catalog, ranks eligible products against
your priorities, and shows the rating, review themes, and evidence behind
each match. This run uses the built-in local preference parser. An Inkling
API key enables model-based preference extraction.

[![AI Advisor results ranking two bottles with matched priorities, trust-adjusted ratings, review themes, and expandable evidence](docs/assets/readme/ai-advisor-shortlist.png)](docs/assets/readme/ai-advisor-shortlist.png)

### NLP review analysis

Open a product in **Explore** to see what drives its ratings. **Review reliability analysis** uses
TF-IDF similarity and duplicate detection to adjust how much individual
reviews contribute to the sample rating. **Pros and cons analysis** extracts recurring product
aspects and their sentiment. Expand a theme to see supporting excerpts.
The Explore view keeps the theme counts and their supporting excerpts together.

[![Explore view with trust-adjusted ratings and recurring review themes and supporting excerpts](docs/assets/readme/nlp-review-evidence.png)](docs/assets/readme/nlp-review-evidence.png)

## Architecture and Tech Stack

See the [system architecture diagram](docs/system-architecture.md) and
[database ERD](docs/airflow-incremental.md#database-erd) for the multi-source
data flow, runtime services and automated checks.

| Component | Implementation |
|---|---|
| Data sources | Pinned DataHive Amazon Reviews snapshot and McAuley Lab Amazon Reviews 2023 All_Beauty sample |
| Data engineering | Python, Polars, PostgreSQL, transactional loading and Apache Airflow |
| Review reliability | TF-IDF review similarity, duplicate detection, heuristic review weights, trust-adjusted sample ratings |
| Pros and cons extraction | Lexicon-based aspect extraction, sentence/clause segmentation, negation-aware sentiment rules, supporting excerpts |
| Keyword search | Custom BM25 over product titles and category information |
| Semantic search | Sentence Transformers `all-MiniLM-L6-v2`, 384-dimensional embeddings, cosine similarity |
| Hybrid ranking | Weighted RRF: 30% BM25, 70% Sentence-BERT |
| AI Shopping Agent | Preference extraction with Inkling or local fallback, plus rankings informed by trust-adjusted ratings and review themes |
| Application | Streamlit, Python data access layer, HTML/CSS |
| Validation | GitHub Actions, pytest with PostgreSQL integration tests, Ruff, Airflow smoke checks, NLP and retrieval evaluations |

The MVP uses a **Python data access layer**, not a separate FastAPI service. Product and review records are stored in PostgreSQL; precomputed review reliability and pros and cons files are read by the dashboard. The current local demo uses Docker-based PostgreSQL.

### Search behavior

- **Short queries (fewer than four whitespace-separated words):** BM25.
- **Longer natural-language queries:** BM25 + Sentence-BERT rankings fused with weighted RRF.
- **Exact ASINs:** Exact product lookup.

The routing threshold and fusion weights are implementation choices, not proven optimal settings. The Sentence-BERT model is used **pretrained**, without task-specific fine-tuning.

## Build Status

| Workstream | Scope | Status |
|---|---|---|
| A1 – Data Foundation | Source audit, cleaning, schema, PostgreSQL snapshot import | Integrated |
| A2 – Data Pipeline | Data quality, incremental loading, Airflow orchestration | Integrated |
| Review reliability | Review reliability signals and trust-adjusted ratings | Integrated |
| Pros and cons extraction | Aspect-based pros/cons extraction and evaluation | Integrated |
| Dashboard integration | PostgreSQL access and analysis result adapters | Integrated |
| D – Dashboard | AI Advisor, Compare, Explore, and review evidence | Integrated |
| Hybrid Product Search | BM25, Sentence-BERT, RRF, and search evaluation | Integrated |
| AI Shopping Agent | Requirements parsing, evidence-based ranking, optional Inkling and local fallback | Integrated |
| Regression Validation | Pytest, PostgreSQL integration, Ruff and Airflow smoke checks | [CI status](https://github.com/ZhihaoZhou0/ReviewTrust-AI/actions/workflows/ci.yml?query=branch%3Amain) |

## Team Contributions & Acknowledgments

### IDS 706 Data Engineering Team

This project was developed by three team members, extending the original ReviewTrust-AI application into a comprehensive data engineering system.

| Team Member | Primary Contributions |
|---|---|
| **Andy Zhou** | Identified both Amazon review datasets; developed the multi-source ETL pipeline using Polars, including data cleaning, schema normalization, PostgreSQL integration, and data integrity validation; integrated downstream analytics and optimized dashboard performance. Led backend integration and most NLP development in the original project. |
| **Haoye Xu** | Developed Apache Airflow orchestration, Docker configuration, incremental ETL, checkpoint management, retry and failure recovery, database ERD documentation, and the AI Shopping Agent (AI Advisor). |
| **Yihan Chen** | Developed SQL analytics, data quality validation, GitHub Actions CI, automated tests, and system architecture documentation. Led frontend development and UI design in the original project. |

All three members contributed to the integration, testing, and documentation of the final data engineering system.

### Special Acknowledgment

We would like to thank **Chen Liu** for her contributions to the original ReviewTrust-AI project during the Triangle AI Hackathon.

Although she is not a member of the IDS 706 Data Engineering team, her work helped establish the foundation for the system developed in this course.

## Data Foundation and Pipeline

The project uses the pinned [DataHive Amazon Reviews Dataset](https://huggingface.co/datasets/datahiveai/Amazon-Reviews-Dataset), revision `2531d9083bd3aab11261eab7e69d0d0f358a6d6f`.

The audited source contains:

- **2,727 products**.
- **255,966 review rows**.
- **3,832 additional rows with exactly repeated review content**, retained for analysis and traceability.

Most reviewed products have at most 100 sampled reviews. **Product-page ratings and sample-review means are separate measures** and refer to different evidence populations. The effect of review weighting is measured against the corresponding unweighted sample.

A1 verifies raw-file SHA-256 digests, cleans CSV data without collapsing repeated reviews, creates PostgreSQL tables and indexes, and imports the snapshot transactionally.

A2 checks cleaned data against the A1 contract and audited counts, uses transactional batch checkpoints, and orchestrates verification, cleaning, validation, loading, and monitoring with Airflow. Replayed batches are skipped by source position; repeated review content remains available for analysis.

Adding the McAuley All_Beauty sample brings the validated snapshot to **275,966
reviews across 15,608 catalog products**. The [SQL data-quality checks](docs/sql-data-quality.md)
record coverage, missing values, repeated records, and integrity for each source.

### Product-level rating evidence

Among **2,558 DataHive products with at least 50 distinct source records**,
105 (4.1%) have a sampled mean at least half a star away from their historical
product-page rating. Keeping one contribution per exact source hash changed
no product's sample mean by 0.10 stars or more in this cohort. Among **1,865 products listed at 4.5 stars or higher**, 185 (9.9%) had at least
5% one- or two-star records in the deduplicated sample. A separate comparison of
two adjacent 90-day windows was possible for 852 products. For 39 of those,
the sample mean moved by at least half a star in either direction. The
[SQL analysis](docs/sql-data-quality.md#product-level-rating-evidence) records
the cohort, thresholds, and limits. The results show why the app exposes the
rating breakdown, review dates, and excerpts alongside the average.

[![Distribution of product-level gaps between the sampled rating and the historical product-page rating](docs/evidence/data-quality/product-review-evidence.png)](docs/sql-data-quality.md#product-level-rating-evidence)

<details>
<summary>See the low-star, recency, and exact-repeat findings</summary>

![Two high-rating cohorts and the shares with at least five percent low-star records](docs/evidence/data-quality/product-low-star-evidence.png)

![Coverage of two 90-day windows and half-star changes among eligible products](docs/evidence/data-quality/product-recency-evidence.png)

![Prevalence of exact repeats and sensitivity of sample means after collapsing them](docs/evidence/data-quality/product-exact-repeat-evidence.png)

</details>

### Multi-Source ETL: McAuley All_Beauty

The pipeline integrates the McAuley Lab Amazon Reviews 2023 All_Beauty dataset alongside the existing DataHive snapshot.

Using Python and Polars, it validates review records, joins reviews with product metadata, normalizes source-specific fields into a shared schema, and prepares a deterministic sample of **20,000 reviews** using seed 706.

The processed data is loaded into PostgreSQL using idempotent database operations, with source identifiers preserved for traceability. Validation checks confirm record counts and referential integrity between products and reviews.

The resulting database contains **275,966 reviews and 15,608 products** across the two sources. The existing downstream analytics and dashboard can consume the integrated data without a separate application implementation.

The ETL can also run independently of Airflow:

```bash
python -m pipeline.mcauley_multisource prepare --limit 20000 --seed 706
python -m pipeline.mcauley_multisource load
python -m pipeline.mcauley_multisource verify
```

These commands require the source files and a configured PostgreSQL database. The Airflow DAG orchestrates the same pipeline as part of the end-to-end workflow.

See the [documentation index](docs/README.md) for source audits, contracts,
setup guides and run evidence.

## Run Locally

### Prerequisites

- Python **3.12**
- Docker Desktop, or Docker Engine with Compose
- Git
- PostgreSQL client tools for some snapshot import operations (or use the documented Docker-based alternative)

Clone the repository and run the commands from its root directory.

### 1. Set up Python dependencies

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements/pipeline.txt
python -m pip install -r requirements/analytics.txt
python -m pip install -r requirements/dashboard.txt
```

**Linux / macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements/pipeline.txt
python -m pip install -r requirements/analytics.txt
python -m pip install -r requirements/dashboard.txt
```

### 2. Prepare the historical dataset (first-time setup)

Download `products.csv` and `reviews.csv` from the **pinned DataHive dataset revision** into `data/raw/`. Raw data files are intentionally excluded from Git.

Follow the [Database Setup guide](docs/operations/database-setup.md) for source verification and initial database setup.

### 3. Start PostgreSQL

```bash
docker compose up -d --wait db
```

For a first-time database initialization, follow the A1 snapshot import procedure:

```bash
python pipeline/load_snapshot.py
```

The snapshot importer uses PostgreSQL client tools. On Windows, if `psql` is not installed, use the Docker-based alternative in [Database Setup](docs/operations/database-setup.md). **If the local database is already populated, do not reimport the snapshot just to launch the dashboard.**

### 4. Optional: configure the AI Shopping Agent API key

The dashboard can run **without** a Thinking Machines API key; the shopping agent then uses its local rule-based fallback. To enable model-based preference extraction, provide `TINKER_API_KEY` **as an environment variable in the same shell that starts Streamlit**.

You may store the key in a local project-root `.env` file (ignored by Git) with this format:

```dotenv
TINKER_API_KEY=YOUR_NEW_PRIVATE_KEY
```

**Important:** The current agent reads `TINKER_API_KEY` from the process environment; merely creating `.env` does **not** automatically load it.

**Windows PowerShell — load from local `.env` without printing the key**

```powershell
$env:TINKER_API_KEY = (Get-Content .env | Where-Object { $_ -match '^TINKER_API_KEY=' } | Select-Object -First 1) -replace '^TINKER_API_KEY=', ''
python -c "import os; print('TINKER_API_KEY configured:', bool(os.getenv('TINKER_API_KEY')))"
```

**Linux / macOS — set the environment variable securely for the current shell**

```bash
read -r -s -p 'TINKER_API_KEY: ' TINKER_API_KEY; echo
export TINKER_API_KEY
```

Never commit actual keys to GitHub, add them to a tracked file, or show them in screenshots or logs. If a key is exposed, revoke and rotate it. A configured key does not guarantee that the external API will be available; check the agent's fallback warning during a demo.

### 5. Launch the dashboard

With PostgreSQL running and the virtual environment active:

```bash
python -m streamlit run dashboard/app.py
```

Open the local address printed by Streamlit, typically `http://localhost:8501`.

The application reads product/review data from PostgreSQL and precomputed analysis files:

```text
data/processed/product_rating_comparison.csv
data/processed/product_pros_cons_cards.csv
```

These two precomputed analysis files are included in the repository.

**Windows troubleshooting (OpenBLAS memory/thread initialization):** If Python exits during numerical library import with an `OpenBLAS ... Memory allocation` error, set these variables **before starting Python**:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
```

### 6. Run automated tests

```bash
python -m pytest tests/ -q
```

See [Automated Testing](#automated-testing) for PostgreSQL integration checks and the GitHub workflow.

If third-party pytest plugin auto-loading interferes with local test execution, it can be disabled for that shell:

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest tests/ -q
```

The regression suite checks code behavior; it does not establish that the external Inkling API is reachable or that all UI interactions are covered automatically.

### 7. Stop local services

Stop Streamlit with `Ctrl+C` in its running terminal. To stop the project containers without deleting the database volume:

```bash
docker compose stop
```

## Airflow Pipeline (optional)

To run the Airflow services in addition to the database:

```bash
docker compose -f compose.yaml -f compose.airflow.yaml up -d --build --wait
```

Place the pinned DataHive CSVs in `data/raw/`, then open
`http://localhost:8080` and trigger `reviewtrust_etl`. The DAG can initialize
an empty PostgreSQL database, incrementally load DataHive, then load and
verify the McAuley All_Beauty sample before refreshing its dashboard analysis
outputs. Set `POSTGRES_PORT` or `AIRFLOW_PORT` to change the default host
ports of 5433 and 8080. Docker tasks connect to `db:5432`.

See [Airflow, incremental ETL and database ERD](docs/airflow-incremental.md)
for the DAG dependencies, source files and verification steps.

See [SQL Analytics and Data Quality](docs/sql-data-quality.md) for the six
PostgreSQL queries, exported results, charts, and interpretation.

## Automated Testing

The [CI workflow](.github/workflows/ci.yml) runs on every push and pull request.
It runs pytest and Ruff on Python 3.12 with a disposable PostgreSQL 16 service.
A separate job validates Docker Compose, builds the Airflow image and checks
both DAGs for import errors, dependency changes and retry settings.

To run the Python checks locally with Python 3.12:

```bash
python -m pip install -r requirements/ci.txt
python -m ruff check .
python -m pytest -ra --strict-markers
```

To include the PostgreSQL integration tests, put `psql` on your PATH and set
`REVIEWTRUST_TEST_DB_DSN` to a disposable PostgreSQL server with credentials
that can create databases. The tests create and remove an isolated database
for each test. With the variable unset, pytest reports those tests as skipped.
The tests use fixture data and require no dataset downloads or model credentials.

## Data Engineering Principles

| Principle | Airflow and PostgreSQL implementation |
|---|---|
| Scalability | DataHive reviews are validated in batches, and Polars uses typed columns for McAuley validation. |
| Modularity | Airflow schedules Python modules that can also run from the terminal. |
| Reusability | Both importers share the cleaned column contract. McAuley analytics reuse the reliability and pros and cons functions. |
| Observability | Airflow logs task outcomes and retries. PostgreSQL stores DataHive batch checkpoints. |
| Data Governance | Rows carry source labels and original row positions. Foreign keys enforce valid review-to-product links. |
| Reliability | Transactional loads and guarded upserts make retries safe. Analytics record an input checkpoint after writing both outputs. |
| Efficiency | PostgreSQL COPY stages incoming records, indexes support key lookups, and unchanged analytics inputs reuse prior results. |
| Security | Docker binds host-facing ports to loopback, reads database settings from environment variables and mounts pipeline code read-only. |

## Evaluation Notes

The search evaluation script is available at `scripts/analysis/evaluate_search.py`:

```bash
python -m scripts.analysis.evaluate_search
```

The preliminary retrieval experiment used **three queries and one labeled expected product per query**:

| Retrieval method | Hit@5 | MRR |
|---|---:|---:|
| BM25 | 0.667 | 0.673 |
| Sentence-BERT | 1.000 | 0.750 |
| Hybrid Search | 1.000 | 0.511 |

These numbers are a small reproducibility/smoke benchmark, **not a general accuracy estimate**. On this sample, Hybrid did not outperform standalone Sentence-BERT on MRR.

The pros and cons extraction pipeline also has labeled evaluation and human-review tooling; see the source code and project documentation for its specific evaluation protocol and results.

## Limitations

- Review data is historical, not a live Amazon feed; product availability and current ratings may differ.
- Product-page ratings and sample-derived scores use different underlying populations.
- Most products have limited sampled review coverage.
- Trust-adjusted ratings are experimental estimates, **not official Amazon ratings**; unusual text patterns do not prove fraud.
- Isolation Forest and review-level SBERT similarity were explored separately; they do not directly determine the current trust-adjusted rating.
- Extracted pros and cons represent extracted patterns in available text, not guaranteed product properties.
- Search fusion weights and query routing were not optimized on a large benchmark.
- The core dashboard requires a populated PostgreSQL database; AI preference extraction can fall back when Inkling is unavailable.
- Requirements that cannot be verified from available catalog and review evidence should be treated as uncertain rather than confirmed matches.

## Repository Layout

| Location | Responsibility |
| --- | --- |
| [`pipeline/`](pipeline/) and [`dags/`](dags/) | Source verification, cleaning, database loading, quality gates and Airflow orchestration |
| [`database/`](database/) | PostgreSQL schema, migrations, load SQL and quality queries |
| [`nlp/`](nlp/) and [`analytics/`](analytics/) | Review reliability, pros and cons extraction and evaluation logic |
| [`dashboard/`](dashboard/) and [`shopping_agent/`](shopping_agent/) | Streamlit views, product search, data access and AI Advisor |
| [`scripts/analysis/`](scripts/analysis/) and [`scripts/ci/`](scripts/ci/) | Standalone analysis commands, reporting and CI checks |
| [`tests/`](tests/) | Automated tests and fixtures |
| [`requirements/`](requirements/) and [`docker/`](docker/) | Python dependency manifests and Airflow image definition |
| [`experiments/`](experiments/) | Exploratory notebooks, benchmarks and diagnostics |
| [`docs/`](docs/README.md) | Architecture, focused guides, verification artifacts and README assets |
| [`data/processed/`](data/processed/) | Checked-in DataHive demo outputs used by the dashboard. Raw inputs and other generated data stay local. |

Run the standalone analysis tools with `python -m scripts.analysis.<module>` from the repository root. See
the [review reliability guide](docs/analysis/b1-review-reliability.md) and [pros and cons guide](docs/analysis/b2-pros-cons.md).
