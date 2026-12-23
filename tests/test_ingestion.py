import hashlib
import json
from datetime import datetime
from pathlib import Path

from k2kali.ingestion import (
    _normalize_source_row,
    download_wuenic_data,
)
from k2kali.storage import make_record_key


class FakeResponse:
    def __init__(self, url, payload):
        self.url = url
        self.content = json.dumps(payload, separators=(",", ":")).encode()

    def raise_for_status(self):
        return None

    def json(self):
        return json.loads(self.content)


class FakeSession:
    def __init__(self):
        self.calls = []
        self.closed = False

    def get(self, url, *, params, timeout):
        self.calls.append((url, params, timeout))
        if url.endswith("/WHS4_100"):
            return FakeResponse(
                url,
                {
                    "value": [
                        {
                            "SpatialDim": "PAK",
                            "TimeDim": 2025,
                            "IndicatorCode": "WHS4_100",
                            "NumericValue": 86,
                        }
                    ],
                    "@odata.nextLink": (
                        "https://ghoapi.azureedge.net/api/WHS4_100?$skip=1"
                    ),
                },
            )
        if "$skip=1" in url:
            return FakeResponse(url, {"value": []})
        indicator_code = url.rsplit("/", 1)[-1]
        return FakeResponse(
            url,
            {
                "value": [
                    {
                        "SpatialDim": "UGA",
                        "TimeDim": 2025,
                        "IndicatorCode": indicator_code,
                        "NumericValue": 80,
                    }
                ]
            },
        )

    def close(self):
        self.closed = True


def test_download_persists_raw_pages_and_provenance(tmp_path: Path):
    session = FakeSession()

    run_dir = download_wuenic_data(tmp_path, session=session)

    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["status"] == "completed"
    assert manifest["record_count"] == 13
    assert len(manifest["responses"]) == 14
    assert manifest["indicator_codes"][-1] == "VACCINECOVERAGE_YFV"
    assert session.calls[0][1] == {
        "$filter": "SpatialDim eq 'PAK' or SpatialDim eq 'UGA'"
    }
    assert session.closed is False
    for response in manifest["responses"]:
        body = (run_dir / response["path"]).read_bytes()
        assert hashlib.sha256(body).hexdigest() == response["sha256"]
        assert json.loads(body)["value"] is not None
    assert (run_dir / "WHS4_100_page-002.json").is_file()


def test_zero_from_unknown_introduction_status_stays_unverified(tmp_path: Path):
    record = _normalize_source_row(
        {
            "SpatialDim": "UGA",
            "TimeDim": 2025,
            "IndicatorCode": "VACCINECOVERAGE_MENA_C",
            "NumericValue": 0,
        },
        indicator_code="VACCINECOVERAGE_MENA_C",
        source_url="https://ghoapi.azureedge.net/api/VACCINECOVERAGE_MENA_C",
        downloaded_at=datetime.fromisoformat("2026-12-23T00:00:00+00:00"),
        response_path="run/VACCINECOVERAGE_MENA_C_page-001.json",
    )

    assert record["coverage_pct"] is None
    assert record["status"] == "unverified_zero"
    assert "not introduced" in record["reason"]


def test_yfv_zero_from_unknown_introduction_status_stays_unverified():
    record = _normalize_source_row(
        {
            "SpatialDim": "UGA",
            "TimeDim": 2021,
            "IndicatorCode": "VACCINECOVERAGE_YFV",
            "NumericValue": 0,
        },
        indicator_code="VACCINECOVERAGE_YFV",
        source_url="https://ghoapi.azureedge.net/api/VACCINECOVERAGE_YFV",
        downloaded_at=datetime.fromisoformat("2026-12-23T00:00:00+00:00"),
        response_path="run/VACCINECOVERAGE_YFV_page-001.json",
    )

    assert record["coverage_pct"] is None
    assert record["status"] == "unverified_zero"
    assert "not introduced" in record["reason"]


def test_invalid_values_are_retained_with_quarantine_reason():
    record = _normalize_source_row(
        {
            "SpatialDim": "PAK",
            "TimeDim": 2025,
            "IndicatorCode": "WHS4_100",
            "NumericValue": 101,
        },
        indicator_code="WHS4_100",
        source_url="https://ghoapi.azureedge.net/api/WHS4_100",
        downloaded_at=datetime.fromisoformat("2026-12-23T00:00:00+00:00"),
        response_path="run/WHS4_100_page-001.json",
    )

    assert record["coverage_pct"] is None
    assert record["status"] == "invalid"
    assert record["reason"] == "coverage must be a finite percentage from 0 to 100"


def test_natural_key_is_stable_across_downloads():
    first = make_record_key("PAK", 2025, "WHS4_100", {"NumericValue": 86})
    later = make_record_key("PAK", 2025, "WHS4_100", {"NumericValue": 87})

    assert first == later
