# Kali2Kali vaccine data pipeline

Kali2Kali is a data pipeline and dashboard for exploring WHO/UNICEF WUENIC
national immunization coverage estimates for Pakistan and Uganda. The local
pipeline turns public API responses into traceable, quality-checked
country/year/vaccine records; the dashboard highlights coverage gaps and trends
from either the public snapshot or local PostgreSQL.

**Live demo:** [Kali2Kali dashboard](https://kali2kalivaccinepipelines.streamlit.app/) —
shows a dated WHO data snapshot, not live data.

> **National estimates, not patient records or clinical advice.**

Built with GitHub Copilot. I defined the requirements, reviewed each milestone
and verified the results.

## Screenshots

![Kali2Kali dashboard showing Uganda's 2025 national estimates and largest gaps](docs/images/dashboard.png)

*Dashboard: Uganda, 2025, with coverage gaps and comparability flags.*

![Airflow DAG details showing two successful runs and a deliberate pre-ingest failure](docs/images/airflow.png)

*Airflow: two successful end-to-end runs and one safe failure test.*

## Architecture

```mermaid
flowchart LR
    WHO[WHO GHO WUENIC API] --> ING[Python ingestion]
    ING --> RAW[(Raw JSON and provenance manifest)]
    RAW --> LOAD[Python load and upsert]
    LOAD --> PG[(Local PostgreSQL)]
    PG --> DBT[dbt models and tests]
    DBT --> DASH[Local Streamlit dashboard]
    SNAP[(Public WHO snapshot)] --> DASH

    AF[Local Airflow DAG] -. orchestrates .-> ING
    AF -. orchestrates .-> LOAD
    AF -. orchestrates .-> DBT
    AF -. runs .-> TEST[Quality checks]
    PG --> TEST
```

The Airflow DAG runs the existing pipeline steps in order: ingest, load, dbt
build, and quality checks. It is manually triggered; the pipeline can also be
run step by step without Airflow.

## Technology

| Component | Technology |
|---|---|
| Source | WHO Global Health Observatory OData API, WUENIC coverage indicators |
| Ingestion and tests | Python, `requests`, `psycopg2`, `pytest` |
| Storage | PostgreSQL 14.11 in a project-owned Docker container |
| Modeling and quality | dbt Core 1.11.17, dbt-postgres 1.11.0 |
| Dashboard | Streamlit 1.69, pandas, Altair; checked-in WHO snapshot or local PostgreSQL |
| Orchestration | Apache Airflow 2.10.5 in a separate local Docker container |
| Local infrastructure | Docker Compose |

## Data and engineering decisions

- **Traceable source data:** each download saves the original API responses
  under `data/raw/` with a provenance manifest. Normalized records retain the
  source URL and local download timestamp.
- **Hosted dashboard snapshot:** `data/wuenic_snapshot.json` is the only
  checked-in production data export. Raw API downloads and credentials remain
  ignored by Git.
- **Duplicate-free reruns:** records use a stable key and PostgreSQL upserts.
  Loading the same raw run again updates existing records instead of adding
  duplicate observations.
- **One disposition per source row:** dbt reconciles every source row into
  exactly one of `accepted`, `quarantined`, or `other`. Tests check that those
  groups account for the source count and that keys do not appear more than
  once. Invalid rows have a quarantine reason. Small synthetic bad-row fixtures
  are kept separate from real downloads. `other` means a source row has no
  quarantine reason but is not `available`; under the current status contract,
  this includes `missing`, `not_introduced`, and `unverified_zero` rows. They
  remain visible without numeric coverage.
- **Missing is not zero:** blank, missing, and not-introduced values are
  nonnumeric. A source zero without independent evidence of introduction is
  marked `unverified_zero`, has no numeric coverage, and cannot rank as a gap.
  The GHO API does not provide an introduction-status field for these records.
- **Dose comparability stays visible:** the dashboard ranks completed-series
  indicators (DTP3, MCV2, IPVc, PCVc/PCV3, and RotaC/ROTAC) and Uganda's
  single-dose YFV where a usable estimate exists. First-dose DTP1, MCV1, and
  IPV1 remain in trends to show drop-off. DTP3, HepB3, and Hib3 are treated as
  one pentavalent group after the documented introduction year; DTP3 is the
  single ranking value, while individual source estimates remain available.
  Target-group and dose comparability flags are retained. See the
  [source contract](docs/source-contract.md) for indicator coverage, notes,
  and citations.
- **Airflow and dbt dependencies are isolated:** Airflow 2.10.5's constraints
  pin `click` to 8.1.8, while dbt Core 1.11.17 requires `click>=8.3.0`. Installing
  both in one Python environment conflicts. The Airflow image installs its
  runtime dependencies in the Airflow environment and installs the pinned dbt
  packages from `requirements-dbt.txt` in a project-local `.venv` inside the
  container. The tracked dbt wrapper prefers that `.venv` and can fall back to
  a `dbt` executable on `PATH`.

## Setup and run locally

Requirements: Python 3, Docker with Docker Compose, and access to the public
WHO GHO API. Run commands below from the repository root.

### 1. Install Python dependencies

The virtual environment stays inside the project and is ignored by Git:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install -r requirements-dbt.txt
```

### 2. Start the project database and load data

The database launcher uses project-specific Docker names, chooses an available
local PostgreSQL port, and writes credentials to the ignored `.env` file.
Do not commit `.env` or raw downloaded data.

```sh
PYTHONPATH=src .venv/bin/python -m k2kali.ingestion start-db
PYTHONPATH=src .venv/bin/python -m k2kali.ingestion download
```

The download command prints the run directory. Pass that path to the loader:

```sh
PYTHONPATH=src .venv/bin/python -m k2kali.ingestion load data/raw/<run-id>
```

To confirm idempotence, load the same run a second time and check the status:

```sh
PYTHONPATH=src .venv/bin/python -m k2kali.ingestion load data/raw/<run-id>
PYTHONPATH=src .venv/bin/python -m k2kali.ingestion status
```

The database row count should stay the same and the duplicate-key count should
be zero.

### 3. Build and test the dbt models

```sh
.venv/bin/python scripts/dbt.py debug
.venv/bin/python scripts/dbt.py build
.venv/bin/python scripts/dbt.py test
```

`build` loads the synthetic fixture seed into its separate test schema, builds
the analytics models, and runs their tests. The real source table is not
replaced by the fixture. The models and reconciliation are described in
[docs/dbt-models.md](docs/dbt-models.md).

### Refresh the hosted snapshot

After completing the download and load steps in section 2, rebuild the dbt
models above, then export the hosted dashboard data from
`analytics.estimate_reconciliation`:

```sh
PYTHONPATH=src .venv/bin/python -m k2kali.snapshot_export
```

The command replaces only `data/wuenic_snapshot.json`, writes it atomically,
and refuses to replace it if the built model has no estimates for either
configured country. Review the snapshot diff before committing it; raw
downloads under `data/raw/` remain ignored.

### 4. Open the dashboard

The dashboard defaults to the public snapshot and hides the data-source
selector. To expose **Local PostgreSQL** mode for a local run, set
`K2KALI_ENABLE_LOCAL_DATABASE=1`:

```sh
PYTHONPATH=src .venv/bin/streamlit run app.py --server.address 127.0.0.1
```

```sh
K2KALI_ENABLE_LOCAL_DATABASE=1 PYTHONPATH=src .venv/bin/streamlit run app.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit (normally
`http://localhost:8501`). The dashboard presents a country and year view,
gaps below a configurable target, trends, and excluded or unverified records.
When enabled, the local PostgreSQL option requires the database to be running
and dbt models to be built.

### Streamlit Community Cloud

Deploy `app.py` from this repository in Streamlit Community Cloud. The app
defaults to the checked-in `data/wuenic_snapshot.json`, a compact export of
public WHO GHO national estimates for Pakistan and Uganda. The page displays
the source and snapshot date. The hosted app needs no database, credentials,
or Streamlit secrets, and the data-source selector is hidden by default.
`K2KALI_ENABLE_LOCAL_DATABASE=1` is an opt-in intended only for local runs.
`requirements.txt` includes the dashboard dependencies used by the hosted app.

### 5. Run the pipeline with Airflow (optional)

Airflow uses its own container, network, and named volume. It connects to the
project database through `host.docker.internal`; it does not attach to or
replace the PostgreSQL container. The image mounts `.env` read-only and writes
downloads to the ignored `data/raw/` directory.

```sh
AIRFLOW_UID="$(id -u)" docker compose -f compose.airflow.yaml -p k2kali-airflow up -d --build
```

Open [http://localhost:8080](http://localhost:8080), then trigger
`k2kali_wuenic_pipeline` in the UI or from the terminal:

```sh
docker exec k2kali-airflow-local airflow dags trigger k2kali_wuenic_pipeline
```

Airflow creates a local admin login during startup; keep its generated
credentials private and out of Git. To exercise the safe failure path, trigger
a run that fails before requesting or writing data:

```sh
docker exec k2kali-airflow-local airflow dags trigger \
  --conf '{"test_fail_before_ingest": true}' \
  k2kali_wuenic_pipeline
```

The expected result is a failed `ingest` task with downstream tasks not run.
Stop only Airflow while preserving its resources and the database:

```sh
docker compose -f compose.airflow.yaml -p k2kali-airflow stop
```

## Tests and verification

Run the Python tests from the repository root:

```sh
PYTHONPATH=src .venv/bin/python -m pytest -q
```

The documented dependency install steps were checked in a fresh temporary
clone with a new virtual environment; the Python test suite passed **30 tests**.
No Docker or database commands were run in that clone. Tests use small
synthetic fixtures and do not require live patient data.

The current dbt test run completed with **32 passed, 0 warnings, 0 errors, and
0 skipped**.

In the verified local Airflow run, two complete DAG runs succeeded through
ingest, load, dbt build, and quality checks. The database remained at 508 rows
with zero duplicate keys after the rerun. A deliberate pre-ingest failure was
recorded as failed in Airflow; downstream tasks did not execute, and database
and raw-run counts were unchanged.

## Limitations

- These are public, national-level estimates; they do not represent individual
  vaccination histories, patient records, or clinical recommendations.
- The source API does not establish vaccine introduction status for every
  zero. Such values remain unverified and are excluded from numeric ranking.
- Dose schedules, target groups, and indicator availability differ. The
  dashboard preserves documented comparability flags rather than making all
  indicators directly comparable.
- API coverage and values can change. Indicator and country coverage findings
  are documented in the source contract and should be rechecked when refreshing
  data.
- Airflow is configured for local, manual orchestration, not production
  scheduling or deployment. The dashboard and database are also local services.
- The project is a data-engineering and visualization example, not a clinical
  decision-support system.
