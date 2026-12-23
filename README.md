# Kali2Kali vaccine data pipeline

The pipeline uses WHO GHO WUENIC national vaccine coverage estimates for
Pakistan and Uganda, including RotaC and Uganda's YFV series. The indicator
audit, comparability notes, and normalized-value rules are documented in
[docs/source-contract.md](docs/source-contract.md).

## Milestone 2: download and load

Install the local Python dependencies:

```sh
python3 -m pip install -r requirements.txt
```

Start the project's own PostgreSQL container and volume. The launcher binds to
localhost on port 5432 when available, otherwise it selects the next free port.
It uses the names `k2kali-postgres` and `k2kali-postgres-data` and does not
modify other containers or volumes. It writes credentials to the ignored,
owner-readable `.env` file.

```sh
PYTHONPATH=src python3 -m k2kali.ingestion start-db
```

Download the original WHO API responses for the contract's indicators and
countries, then load the saved run:

```sh
PYTHONPATH=src python3 -m k2kali.ingestion download
PYTHONPATH=src python3 -m k2kali.ingestion load data/raw/<run-id>
```

The download command prints the actual run directory. Each run stores raw JSON
pages and a provenance manifest under ignored `data/raw/`. Records carry the
source URL and local download timestamp. Unknown-introduction zeros remain
`unverified_zero` with no numeric coverage; invalid rows are stored with an
`invalid` status and reason.

### Verify an idempotent load

Run the same load command twice with the same run directory, then check status:

```sh
PYTHONPATH=src python3 -m k2kali.ingestion load data/raw/<run-id>
PYTHONPATH=src python3 -m k2kali.ingestion load data/raw/<run-id>
PYTHONPATH=src python3 -m k2kali.ingestion status
```

Both load outputs should report the same database row count and `duplicate
keys: 0`. The table's primary key is the country/year/indicator identity, so
reloading updates existing records instead of adding duplicates.

Run the tests from the repository root with:

```sh
PYTHONPATH=src python3 -m pytest -q
```

The test fixtures are small, synthetic WHO GHO-shaped examples and are kept in
`tests/fixtures/`; they are not downloaded source data.

## Milestone 4: local dashboard

Install the dashboard packages into the same ignored project virtual
environment:

```sh
.venv/bin/python -m pip install -r requirements-dashboard.txt
```

With the project's PostgreSQL container running and dbt models built, open the
dashboard locally:

```sh
PYTHONPATH=src .venv/bin/streamlit run app.py --server.address 127.0.0.1
```

Streamlit prints a local URL (normally `http://localhost:8501`) and opens it in
your browser. The app shows national-estimate gaps first, followed by dose
trends and a separate list of excluded, missing, or unverified estimates.
Missing and unverified values are never displayed as 0%.

## Milestone 3: dbt models and quality checks

Install dbt into this project's ignored virtual environment, not into the
system Python:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dbt.txt
```

The dbt wrapper reads the local, ignored `.env` file and uses the existing
`k2kali-postgres` database. It does not expose credentials in tracked profile
configuration:

```sh
python3 scripts/dbt.py debug
python3 scripts/dbt.py build
python3 scripts/dbt.py test
```

`build` loads the synthetic bad-row seed into a dedicated test schema, builds
the models, and runs tests. `test` reruns the tests after a successful build.
The source table and real estimates are not modified by the seed. See
[docs/dbt-models.md](docs/dbt-models.md) for what each model does and how to
inspect the quarantine results.

`compose.yaml` describes the project-owned PostgreSQL service and external
project volume. The current database container was started by milestone 2, so
this milestone validates the Compose configuration but does not run
`docker compose up` or replace the running container.

## Milestone 5: local Airflow orchestration

Airflow runs in its own container, named volume, and network. It reuses the
existing ingestion and dbt scripts in this order: ingest, load, dbt build, and
quality checks. It connects to the existing PostgreSQL service through
`host.docker.internal`; it does not attach to or change that database container.
The Airflow container mounts `.env` read-only and writes downloaded responses
to the existing ignored `data/raw/` directory.

Start Airflow from the repository root. Passing your local user ID lets the
container write downloaded files to the project directory:

```sh
AIRFLOW_UID="$(id -u)" docker compose -f compose.airflow.yaml -p k2kali-airflow up -d --build
```

Open [http://localhost:8080](http://localhost:8080). Airflow's generated local
admin password is printed in its startup logs:

```sh
docker compose -f compose.airflow.yaml -p k2kali-airflow logs airflow
```

Trigger the `k2kali_wuenic_pipeline` DAG from the Airflow UI, or from the
terminal:

```sh
docker exec k2kali-airflow-local airflow dags trigger k2kali_wuenic_pipeline
```

To verify safe failure handling, trigger a run with
`test_fail_before_ingest` set to `true`. It fails before requesting data or
writing files/database rows; the downstream tasks must not run:

```sh
docker exec k2kali-airflow-local airflow dags trigger \
  --conf '{"test_fail_before_ingest": true}' \
  k2kali_wuenic_pipeline
```

Each task has zero retries, and downstream tasks require all upstream tasks to
succeed. Re-running a successful DAG run is safe: loading upserts by the
existing record key, and the DAG checks that the database has no duplicate
keys.

Stop only this project's Airflow service without removing its container,
volume, network, or the PostgreSQL resources:

```sh
docker compose -f compose.airflow.yaml -p k2kali-airflow stop
```