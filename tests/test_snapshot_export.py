import json
from datetime import date

import pytest

from k2kali.snapshot_export import EXPORT_SQL, export_snapshot


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows
        self.query = None
        self.params = None

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def execute(self, query, params):
        self.query = query
        self.params = params

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows):
        self.cursor_instance = FakeCursor(rows)

    def cursor(self, **kwargs):
        assert kwargs["cursor_factory"].__name__ == "RealDictCursor"
        return self.cursor_instance


def estimate(country_code, indicator_code):
    return {
        "country_code": country_code,
        "year": 2025,
        "indicator_code": indicator_code,
        "coverage_pct": 86,
        "status": "available",
        "reason": None,
        "quarantine_reason": None,
        "disposition": "accepted",
    }


def test_export_writes_reconciliation_rows_atomically_in_stable_snapshot_shape(tmp_path):
    output_path = tmp_path / "data" / "wuenic_snapshot.json"
    connection = FakeConnection(
        [estimate("PAK", "WHS4_100"), estimate("UGA", "WHS4_100")]
    )

    count = export_snapshot(
        connection,
        output_path,
        snapshot_date=date(2026, 12, 23),
    )

    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert count == 2
    assert "FROM analytics.estimate_reconciliation" in connection.cursor_instance.query
    assert connection.cursor_instance.query == EXPORT_SQL
    assert payload["snapshot_date"] == "2026-12-23"
    assert payload["records"] == [
        estimate("PAK", "WHS4_100"),
        estimate("UGA", "WHS4_100"),
    ]
    original = output_path.read_text(encoding="utf-8")
    assert export_snapshot(
        connection,
        output_path,
        snapshot_date=date(2026, 12, 23),
    ) == count
    assert output_path.read_text(encoding="utf-8") == original
    assert not list(output_path.parent.glob("*.tmp"))


def test_export_refuses_incomplete_country_data_without_replacing_snapshot(tmp_path):
    output_path = tmp_path / "wuenic_snapshot.json"
    original = '{"existing":"snapshot"}\n'
    output_path.write_text(original, encoding="utf-8")
    connection = FakeConnection([estimate("PAK", "WHS4_100")])

    with pytest.raises(ValueError, match="no snapshot rows for: UGA"):
        export_snapshot(connection, output_path)

    assert output_path.read_text(encoding="utf-8") == original
