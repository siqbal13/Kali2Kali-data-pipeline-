"""Idempotent persistence for normalized WHO GHO WUENIC records."""

from __future__ import annotations

import hashlib
import json
import os
from contextlib import closing
from typing import Any, Iterable

import psycopg2
from psycopg2.extras import Json, execute_values


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS gho_wuenic_observations (
    record_key text PRIMARY KEY,
    country_code text,
    year integer,
    indicator_code text,
    coverage_pct double precision,
    status text NOT NULL CHECK (
        status IN ('available', 'missing', 'not_introduced', 'unverified_zero', 'invalid')
    ),
    reason text,
    source_url text NOT NULL,
    downloaded_at timestamptz NOT NULL,
    raw_payload jsonb NOT NULL,
    raw_response_path text NOT NULL,
    CHECK (
        (status = 'available' AND coverage_pct BETWEEN 0 AND 100)
        OR (status <> 'available' AND coverage_pct IS NULL)
    ),
    CHECK (status <> 'invalid' OR reason IS NOT NULL)
)
"""

UPSERT_SQL = """
INSERT INTO gho_wuenic_observations (
    record_key, country_code, year, indicator_code, coverage_pct, status, reason,
    source_url, downloaded_at, raw_payload, raw_response_path
) VALUES %s
ON CONFLICT (record_key) DO UPDATE SET
    country_code = EXCLUDED.country_code,
    year = EXCLUDED.year,
    indicator_code = EXCLUDED.indicator_code,
    coverage_pct = EXCLUDED.coverage_pct,
    status = EXCLUDED.status,
    reason = EXCLUDED.reason,
    source_url = EXCLUDED.source_url,
    downloaded_at = EXCLUDED.downloaded_at,
    raw_payload = EXCLUDED.raw_payload,
    raw_response_path = EXCLUDED.raw_response_path
"""


def make_record_key(
    country_code: str | None,
    year: int | None,
    indicator_code: str | None,
    raw_payload: Any,
) -> str:
    if country_code and year is not None and indicator_code:
        identity = f"{country_code}\x1f{year}\x1f{indicator_code}"
    else:
        raw = json.dumps(raw_payload, sort_keys=True, separators=(",", ":"), default=str)
        identity = f"invalid\x1f{indicator_code or ''}\x1f{raw}"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def connect(settings: dict[str, str]):
    return psycopg2.connect(
        host=os.environ.get(
            "K2KALI_DB_HOST",
            settings.get("K2KALI_DB_HOST", "127.0.0.1"),
        ),
        port=int(settings["K2KALI_DB_PORT"]),
        dbname=settings["POSTGRES_DB"],
        user=settings["POSTGRES_USER"],
        password=settings["POSTGRES_PASSWORD"],
        connect_timeout=10,
    )


def connected(settings: dict[str, str]):
    return closing(connect(settings))


def upsert_observations(
    connection,
    records: Iterable[dict[str, Any]],
) -> int:
    rows = [
        (
            record["record_key"],
            record["country_code"],
            record["year"],
            record["indicator_code"],
            record["coverage_pct"],
            record["status"],
            record["reason"],
            record["source_url"],
            record["downloaded_at"],
            Json(record["raw_payload"]),
            record["raw_response_path"],
        )
        for record in records
    ]
    try:
        with connection.cursor() as cursor:
            cursor.execute(CREATE_TABLE_SQL)
            if rows:
                execute_values(cursor, UPSERT_SQL, rows, page_size=500)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return len(rows)


def observation_count(connection) -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM gho_wuenic_observations")
        return cursor.fetchone()[0]


def duplicate_key_count(connection) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM (
                SELECT record_key
                FROM gho_wuenic_observations
                GROUP BY record_key
                HAVING COUNT(*) > 1
            ) AS duplicate_keys
            """
        )
        return cursor.fetchone()[0]
