"""Download public WUENIC source responses and load them idempotently."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import uuid
from urllib.parse import urlparse

import requests

from .docker_db import PROJECT_ROOT, read_settings, start_postgres
from .source_contract import (
    COUNTRY_CODES,
    IntroductionStatus,
    WUENIC_INDICATORS,
    normalize_observation,
)
from .storage import (
    connected,
    duplicate_key_count,
    make_record_key,
    observation_count,
    upsert_observations,
)


API_ROOT = "https://ghoapi.azureedge.net/api/"
REQUEST_TIMEOUT_SECONDS = 30
DEFAULT_RAW_DIR = PROJECT_ROOT / "data" / "raw"
RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9T_-]+$")


def _write_json(path: Path, value: object) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(path)


def _validate_api_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "ghoapi.azureedge.net":
        raise ValueError(f"refusing unexpected WHO API pagination URL: {url}")
    if not parsed.path.startswith("/api/"):
        raise ValueError(f"refusing unexpected WHO API pagination path: {url}")


def download_wuenic_data(
    data_dir: Path = DEFAULT_RAW_DIR,
    *,
    session: requests.Session | None = None,
) -> Path:
    """Persist the configured WHO/UNICEF national coverage responses."""
    downloaded_at = datetime.now(timezone.utc)
    run_id = downloaded_at.strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:8]
    run_dir = data_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    client = session or requests.Session()
    manifest: dict = {
        "run_id": run_id,
        "status": "in_progress",
        "downloaded_at": downloaded_at.isoformat(),
        "api_root": API_ROOT,
        "country_codes": list(COUNTRY_CODES),
        "indicator_codes": [
            indicator.code for indicator in WUENIC_INDICATORS
        ],
        "responses": [],
        "record_count": 0,
    }
    manifest_path = run_dir / "manifest.json"
    _write_json(manifest_path, manifest)

    try:
        for indicator in WUENIC_INDICATORS:
            url = f"{API_ROOT}{indicator.code}"
            params = {
                "$filter": " or ".join(
                    f"SpatialDim eq '{country_code}'" for country_code in COUNTRY_CODES
                )
            }
            page_number = 1
            while url:
                _validate_api_url(url)
                response = client.get(
                    url,
                    params=params,
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
                response.raise_for_status()
                response_path = (
                    run_dir / f"{indicator.code}_page-{page_number:03d}.json"
                )
                response_path.write_bytes(response.content)
                entry = {
                    "indicator_code": indicator.code,
                    "page": page_number,
                    "path": response_path.name,
                    "url": response.url,
                    "sha256": hashlib.sha256(response.content).hexdigest(),
                    "row_count": None,
                }
                manifest["responses"].append(entry)
                _write_json(manifest_path, manifest)

                payload = response.json()
                values = payload.get("value") if isinstance(payload, dict) else None
                if not isinstance(values, list):
                    raise ValueError(f"WHO API response for {indicator.code} has no row list")
                if not all(isinstance(row, dict) for row in values):
                    raise ValueError(f"WHO API response for {indicator.code} contains a non-object row")
                entry["row_count"] = len(values)
                manifest["record_count"] += len(values)
                _write_json(manifest_path, manifest)

                next_url = payload.get("@odata.nextLink")
                if next_url is not None and not isinstance(next_url, str):
                    raise ValueError("WHO API pagination link is not a URL string")
                url = next_url or ""
                params = None
                page_number += 1

        manifest["status"] = "completed"
        manifest["completed_at"] = datetime.now(timezone.utc).isoformat()
        _write_json(manifest_path, manifest)
    except Exception as exc:
        manifest["status"] = "failed"
        manifest["error"] = f"{type(exc).__name__}: {exc}"
        manifest["failed_at"] = datetime.now(timezone.utc).isoformat()
        _write_json(manifest_path, manifest)
        raise
    finally:
        if session is None:
            client.close()
    return run_dir


def _parse_year(raw: Mapping) -> int | None:
    value = raw.get("TimeDim")
    try:
        year = int(value)
    except (TypeError, ValueError):
        return None
    if isinstance(value, bool) or str(year) != str(value).strip() or year < 1900:
        return None
    return year


def _normalize_source_row(
    raw: object,
    *,
    indicator_code: str,
    source_url: str,
    downloaded_at: datetime,
    response_path: str,
) -> dict:
    if not isinstance(raw, Mapping):
        country_code = None
        year = None
        row_indicator_code = indicator_code
        status = "invalid"
        coverage_pct = None
        reason = "source row is not an object"
    else:
        try:
            estimate = normalize_observation(
                raw,
                source_url=source_url,
                downloaded_at=downloaded_at,
                introduction_status=IntroductionStatus.UNKNOWN,
            )
        except ValueError as exc:
            country_code = raw.get("SpatialDim")
            year = _parse_year(raw)
            row_indicator_code = raw.get("IndicatorCode") or indicator_code
            status = "invalid"
            coverage_pct = None
            reason = str(exc)
        else:
            country_code = estimate.country_code
            year = estimate.year
            row_indicator_code = estimate.indicator_code
            status = estimate.status.value
            coverage_pct = estimate.coverage_pct
            reason = estimate.reason
    return {
        "record_key": "",
        "country_code": country_code if isinstance(country_code, str) else None,
        "year": year,
        "indicator_code": (
            row_indicator_code if isinstance(row_indicator_code, str) else None
        ),
        "coverage_pct": coverage_pct,
        "status": status,
        "reason": reason,
        "source_url": source_url,
        "downloaded_at": downloaded_at,
        "raw_payload": raw,
        "raw_response_path": response_path,
    }


def load_run(run_dir: Path, *, env_file: Path = PROJECT_ROOT / ".env") -> dict[str, int]:
    """Load a completed local download run; reruns upsert the same source keys."""
    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "completed":
        raise ValueError(f"download run is not complete: {manifest.get('status')!r}")
    run_id = manifest.get("run_id")
    if not isinstance(run_id, str) or not RUN_ID_PATTERN.fullmatch(run_id):
        raise ValueError("manifest has an invalid run id")
    downloaded_at = datetime.fromisoformat(manifest["downloaded_at"])
    if downloaded_at.tzinfo is None or downloaded_at.utcoffset() is None:
        raise ValueError("manifest download timestamp must include a timezone")
    resolved_run_dir = run_dir.resolve()
    records: list[dict] = []

    for response_info in manifest.get("responses", []):
        relative_path = Path(response_info["path"])
        response_path = (resolved_run_dir / relative_path).resolve()
        if not response_path.is_relative_to(resolved_run_dir):
            raise ValueError("manifest response path escapes the download run directory")
        body = response_path.read_bytes()
        if hashlib.sha256(body).hexdigest() != response_info["sha256"]:
            raise ValueError(f"raw response checksum mismatch: {relative_path}")
        payload = json.loads(body)
        values = payload.get("value") if isinstance(payload, dict) else None
        if not isinstance(values, list):
            raise ValueError(f"raw response has no row list: {relative_path}")
        source_url = response_info["url"]
        response_reference = f"{run_id}/{relative_path.as_posix()}"
        for raw in values:
            record = _normalize_source_row(
                raw,
                indicator_code=response_info["indicator_code"],
                source_url=source_url,
                downloaded_at=downloaded_at,
                response_path=response_reference,
            )
            record["record_key"] = make_record_key(
                record["country_code"],
                record["year"],
                record["indicator_code"],
                raw,
            )
            records.append(record)

    settings = read_settings(env_file)
    with connected(settings) as connection, connection:
        input_count = upsert_observations(connection, records)
        total_count = observation_count(connection)
        duplicates = duplicate_key_count(connection)
    return {
        "loaded_rows": input_count,
        "database_rows": total_count,
        "duplicate_keys": duplicates,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    download = subparsers.add_parser("download", help="save raw WHO API responses")
    download.add_argument("--data-dir", type=Path, default=DEFAULT_RAW_DIR)

    load = subparsers.add_parser("load", help="load a saved run into PostgreSQL")
    load.add_argument("run_dir", type=Path)
    load.add_argument("--env-file", type=Path, default=PROJECT_ROOT / ".env")

    subparsers.add_parser("start-db", help="start this project's isolated PostgreSQL")

    status = subparsers.add_parser("status", help="show project database row counts")
    status.add_argument("--env-file", type=Path, default=PROJECT_ROOT / ".env")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "download":
        run_dir = download_wuenic_data(args.data_dir)
        print(f"Downloaded {run_dir}")
        return 0
    if args.command == "start-db":
        port, action = start_postgres()
        print(f"{action}: {PROJECT_ROOT / '.env'} (localhost:{port})")
        return 0
    settings = read_settings(args.env_file)
    if args.command == "load":
        result = load_run(args.run_dir, env_file=args.env_file)
        print(
            f"Upserted {result['loaded_rows']} rows; "
            f"database has {result['database_rows']} rows; "
            f"duplicate keys: {result['duplicate_keys']}"
        )
    else:
        with connected(settings) as connection, connection:
            print(
                f"database rows: {observation_count(connection)}; "
                f"duplicate keys: {duplicate_key_count(connection)}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
