# dbt models and data-quality checks

The project reads only the local `public.gho_wuenic_observations` table loaded
by milestone 2. dbt writes its models to the project's `analytics` schema.
The test seed and its demonstration quarantine model use the separate
`analytics_test_fixtures` schema; they never enter the real source table or
the production quarantine model.

## Models in plain language

- `stg_wuenic_observations` is a typed view of every loaded source row. It
  keeps provenance, raw payloads, and statuses such as `missing`,
  `not_introduced`, and `unverified_zero`; these statuses are not converted to
  numeric zero.
- `accepted_estimates` contains only `available` numeric estimates with a
  supported country and WUENIC indicator, valid 0-100 coverage, and source
  provenance. It does not rank or aggregate indicators.
- `estimate_reconciliation` assigns every source row to exactly one
  disposition: accepted, quarantined, or other.
- `quarantined_estimates` contains source rows that fail identity, status,
  numeric, or provenance checks. Each row has a `quarantine_reason`; source
  invalid-row reasons are retained.
- `other_estimates` keeps expected but nonnumeric statuses such as `missing`,
  `not_introduced`, and `unverified_zero` visible without treating them as
  accepted coverage or as data-quality failures.
- `quarantined_fixture_rows` applies the same quarantine-reason macro to the
  deliberately bad synthetic seed rows. It is isolated in the test-fixture
  schema and is not mixed into real estimates.

Dose comparability and duplicate-dose rules remain those in the
[source contract](source-contract.md). dbt keeps the individual estimates; it
does not combine DTP3, HepB3, or Hib3 or treat unavailable values as gaps.

## Deliberately bad fixture rows

`dbt/seeds/bad_wuenic_rows.csv` contains two synthetic examples: one available
estimate above 100%, and one invalid nonnumeric estimate. The quarantine model
must produce a reason for each. The fixture data is tracked as a small test
fixture; it is not downloaded WHO data and is never loaded into the real
`gho_wuenic_observations` table.

After running `python3 scripts/dbt.py build`, inspect the result with:

```sh
docker exec k2kali-postgres psql -U k2kali -d k2kali \
  -c 'SELECT fixture_id, coverage_pct, status, quarantine_reason FROM analytics_test_fixtures.quarantined_fixture_rows ORDER BY fixture_id;'
```

The expected reasons are:

- `bad_percentage`: `coverage must be a finite percentage from 0 to 100`
- `invalid_without_numeric_value`: `coverage value is not numeric`

## Tests

The dbt tests cover non-null and unique keys, accepted estimate bounds and
status, uniqueness by country/year/indicator, exclusion of nonnumeric statuses,
and nonempty quarantine reasons. The reconciliation test compares the union
of accepted, quarantined, and other rows with the source: counts must match,
every source key must occur, no extra key is allowed, and no key may appear
more than once. A dedicated fixture test verifies both synthetic bad rows
reach quarantine with the expected reason.

To see the real data reconciliation by disposition, status, country, and
reason:

```sh
docker exec k2kali-postgres psql -U k2kali -d k2kali \
  -c "SELECT disposition, status, country_code, COALESCE(quarantine_reason, NULLIF(BTRIM(reason), ''), '(none)') AS reason, COUNT(*) AS rows FROM analytics.estimate_reconciliation GROUP BY disposition, status, country_code, COALESCE(quarantine_reason, NULLIF(BTRIM(reason), ''), '(none)') ORDER BY disposition, status, country_code, reason;"
```

Run all dbt tests after building the seed and models:

```sh
python3 scripts/dbt.py test
```

For a one-command setup and run, `python3 scripts/dbt.py build` runs seeds,
models, and their tests in dependency order.
