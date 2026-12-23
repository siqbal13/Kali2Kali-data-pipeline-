"""Export the built analytics model to the checked-in dashboard snapshot."""

from __future__ import annotations

from contextlib import closing
from datetime import date
import json
import os
from pathlib import Path
import tempfile

from psycopg2.extras import RealDictCursor

from .docker_db import read_settings
from .snapshot import SNAPSHOT_PATH, SNAPSHOT_SOURCE, SNAPSHOT_SOURCE_URL
from .source_contract import COUNTRY_CODES, INDICATOR_BY_CODE
from .storage import connect


EXPORT_SQL = """
SELECT
    country_code,
    year,
    indicator_code,
    coverage_pct,
    status,
    reason,
    quarantine_reason,
    disposition
FROM analytics.estimate_reconciliation
WHERE country_code = ANY(%s)
  AND indicator_code = ANY(%s)
ORDER BY country_code, year NULLS FIRST, indicator_code
"""

_STATUSES = {"available", "missing", "not_introduced", "unverified_zero", "invalid"}
_DISPOSITIONS = {"accepted", "quarantined", "other"}


def _dashboard_records(connection) -> list[dict]:
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            EXPORT_SQL,
            (list(COUNTRY_CODES), list(INDICATOR_BY_CODE)),
        )
        source_rows = cursor.fetchall()

    records = []
    for row in source_rows:
        coverage = row["coverage_pct"]
        record = {
            "country_code": row["country_code"],
            "year": int(row["year"]) if row["year"] is not None else None,
            "indicator_code": row["indicator_code"],
            "coverage_pct": float(coverage) if coverage is not None else None,
            "status": row["status"],
            "reason": row["reason"],
            "quarantine_reason": row["quarantine_reason"],
            "disposition": row["disposition"],
        }
        if record["status"] not in _STATUSES:
            raise ValueError(f"unrecognized estimate status: {record['status']!r}")
        if record["disposition"] not in _DISPOSITIONS:
            raise ValueError(
                f"unrecognized estimate disposition: {record['disposition']!r}"
            )
        records.append(record)

    if not records:
        raise ValueError("analytics.estimate_reconciliation has no snapshot rows")
    available_countries = {record["country_code"] for record in records}
    missing_countries = set(COUNTRY_CODES) - available_countries
    if missing_countries:
        raise ValueError(
            "analytics.estimate_reconciliation has no snapshot rows for: "
            + ", ".join(sorted(missing_countries))
        )
    return records


def _serialize_snapshot(records: list[dict], snapshot_date: date) -> str:
    record_lines = [
        "    "
        + json.dumps(
            record,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        for record in records
    ]
    return "\n".join(
        [
            "{",
            f'  "source": {json.dumps(SNAPSHOT_SOURCE)},',
            f'  "source_url": {json.dumps(SNAPSHOT_SOURCE_URL)},',
            f'  "snapshot_date": {json.dumps(snapshot_date.isoformat())},',
            '  "records": [',
            ",\n".join(record_lines),
            "  ]",
            "}",
            "",
        ]
    )


def export_snapshot(
    connection,
    output_path: Path = SNAPSHOT_PATH,
    *,
    snapshot_date: date | None = None,
) -> int:
    records = _dashboard_records(connection)
    serialized = _serialize_snapshot(records, snapshot_date or date.today())
    output_path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(serialized)
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
    return len(records)


def main() -> None:
    settings = read_settings()
    with closing(connect(settings)) as connection:
        record_count = export_snapshot(connection)
    print(f"Exported {record_count} estimates to {SNAPSHOT_PATH}")


if __name__ == "__main__":
    main()
