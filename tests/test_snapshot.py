import json
from datetime import date
from pathlib import Path

import pytest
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


def test_dashboard_defaults_to_snapshot_when_local_database_is_unavailable(monkeypatch):
    def missing_settings():
        raise FileNotFoundError("no local database credentials")

    def unexpected_connection(*args, **kwargs):
        raise AssertionError("snapshot mode must not connect to PostgreSQL")

    monkeypatch.setattr(docker_db, "read_settings", missing_settings)
    monkeypatch.setattr(storage, "connect", unexpected_connection)
    app_path = Path(__file__).resolve().parents[1] / "app.py"

    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert app.radio[0].value == "Public WHO snapshot"
    expected_date = load_snapshot().snapshot_date.isoformat()
    assert any(f"Snapshot date: {expected_date}" in item.value for item in app.caption)

    app.radio[0].set_value("Local PostgreSQL").run()

    assert not app.exception
    assert any(
        "Local database credentials are unavailable" in item.value
        for item in app.error
    )
