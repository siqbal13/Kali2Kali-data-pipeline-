"""Read the checked-in public WHO estimates snapshot."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


SNAPSHOT_PATH = Path(__file__).resolve().parents[2] / "data" / "wuenic_snapshot.json"
SNAPSHOT_SOURCE = "WHO Global Health Observatory (GHO) API"
SNAPSHOT_SOURCE_URL = "https://ghoapi.azureedge.net/api/"


@dataclass(frozen=True)
class EstimateSnapshot:
    source: str
    source_url: str
    snapshot_date: date
    records: list[dict[str, Any]]


def load_snapshot(path: Path = SNAPSHOT_PATH) -> EstimateSnapshot:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("snapshot must contain a JSON object")

    source = payload.get("source")
    source_url = payload.get("source_url")
    snapshot_date = payload.get("snapshot_date")
    records = payload.get("records")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("snapshot source is required")
    if not isinstance(source_url, str):
        raise ValueError("snapshot source_url is required")
    parsed_url = urlparse(source_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        raise ValueError("snapshot source_url must be an HTTPS URL")
    if not isinstance(snapshot_date, str):
        raise ValueError("snapshot_date must be an ISO date")
    try:
        parsed_date = date.fromisoformat(snapshot_date)
    except ValueError as exc:
        raise ValueError("snapshot_date must be an ISO date") from exc
    if not isinstance(records, list):
        raise ValueError("snapshot records must be a list")
    required_fields = {
        "country_code",
        "year",
        "indicator_code",
        "coverage_pct",
        "status",
        "reason",
        "quarantine_reason",
        "disposition",
    }
    if any(
        not isinstance(record, dict) or not required_fields.issubset(record)
        for record in records
    ):
        raise ValueError("snapshot record is missing required estimate fields")
    return EstimateSnapshot(source, source_url, parsed_date, records)
