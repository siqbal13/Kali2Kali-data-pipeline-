import json
from datetime import date
from pathlib import Path

import pytest
import psycopg2
from streamlit.testing.v1 import AppTest

from k2kali import docker_db, storage
from k2kali.snapshot import SNAPSHOT_PATH, load_snapshot


def test_checked_in_snapshot_has_source_date_and_dashboard_records():
    snapshot = load_snapshot()

    assert snapshot.source == "WHO Global Health Observatory (GHO) API"
    assert snapshot.source_url == "https://ghoapi.azureedge.net/api/"
    assert isinstance(snapshot.snapshot_date, date)
    assert snapshot.records
    assert {"PAK", "UGA"} == {
        record["country_code"] for record in snapshot.records
    }
    assert all(
        {"country_code", "year", "indicator_code", "coverage_pct", "status",
         "reason", "quarantine_reason", "disposition"} <= record.keys()
        for record in snapshot.records
    )
    assert SNAPSHOT_PATH.is_file()


def test_snapshot_rejects_records_without_required_dashboard_fields(tmp_path):
    path = tmp_path / "snapshot.json"
    path.write_text(
        json.dumps(
            {
                "source": "WHO",
                "source_url": "https://example.org/data",
                "snapshot_date": "2026-12-23",
                "records": [{"country_code": "PAK"}],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="required estimate fields"):
        load_snapshot(path)


def test_dashboard_hides_local_mode_until_opted_in_and_sanitizes_errors(monkeypatch):
    settings_path = "/private/settings/.env"

    def missing_settings():
        raise FileNotFoundError(f"{settings_path} is missing")

    def unexpected_connection(*args, **kwargs):
        raise AssertionError("snapshot mode must not connect to PostgreSQL")

    monkeypatch.delenv("K2KALI_ENABLE_LOCAL_DATABASE", raising=False)
    monkeypatch.setattr(docker_db, "read_settings", missing_settings)
    monkeypatch.setattr(storage, "connect", unexpected_connection)
    app_path = Path(__file__).resolve().parents[1] / "app.py"

    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert len(app.radio) == 0
    expected_date = load_snapshot().snapshot_date.isoformat()
    assert any(f"Snapshot date: {expected_date}" in item.value for item in app.caption)

    monkeypatch.setenv("K2KALI_ENABLE_LOCAL_DATABASE", "1")
    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert len(app.radio) == 1
    assert app.radio[0].value == "Public WHO snapshot"

    app.radio[0].set_value("Local PostgreSQL").run()

    assert not app.exception
    assert any(
        item.value == "Local database settings are unavailable or invalid. "
        "Check the local database configuration."
        for item in app.error
    )
    assert all(settings_path not in item.value for item in app.error)

    def missing_analytics_table(*args, **kwargs):
        raise psycopg2.errors.UndefinedTable(
            f'relation "{settings_path}/analytics.estimate_reconciliation" does not exist'
        )

    def configured_settings():
        return {
            "K2KALI_DB_PORT": "5432",
            "POSTGRES_DB": "k2kali",
            "POSTGRES_USER": "k2kali",
            "POSTGRES_PASSWORD": "test",
        }

    monkeypatch.setattr(docker_db, "read_settings", configured_settings)
    monkeypatch.setattr(storage, "connect", missing_analytics_table)
    app.run()

    assert not app.exception
    assert any(
        item.value == "The local analytics models are not built yet. Build the dbt "
        "models from the repository root, then reload this page."
        for item in app.error
    )
    assert all(settings_path not in item.value for item in app.error)

    def database_error(*args, **kwargs):
        raise psycopg2.OperationalError(f"database failure at {settings_path}")

    monkeypatch.setattr(docker_db, "read_settings", configured_settings)
    monkeypatch.setattr(storage, "connect", database_error)
    app.run()

    assert not app.exception
    assert any(
        item.value == "Could not read national estimates from PostgreSQL. "
        "Check that the local database is running and accessible."
        for item in app.error
    )
    assert all(settings_path not in item.value for item in app.error)
