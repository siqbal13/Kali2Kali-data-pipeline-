# Kali2Kali vaccine data pipeline

Milestone 1 defines the WHO GHO WUENIC source contract for national vaccine
coverage in Pakistan and Uganda. The indicator catalog, live discovery results,
comparability notes, and normalized-value rules are documented in
[docs/source-contract.md](docs/source-contract.md).

Run the milestone 1 tests from the repository root:

```sh
PYTHONPATH=src python3 -m pytest -q
```

The test fixtures are small, synthetic WHO GHO-shaped examples and are kept in
`tests/fixtures/`; they are not downloaded source data.