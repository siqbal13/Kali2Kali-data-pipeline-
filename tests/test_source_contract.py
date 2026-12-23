import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from k2kali.source_contract import (
    EstimateStatus,
    FINAL_DOSE_RANK_CODES,
    FIRST_DOSE_TREND_ONLY_CODES,
    IntroductionStatus,
    INDICATOR_BY_CODE,
    PENTAVALENT_COMPONENT_CODES,
    PENTAVALENT_RANKING_CODE,
    PENTAVALENT_START_YEAR_BY_COUNTRY,
    WUENIC_INDICATORS,
    normalize_observation,
)


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "gho" / "coverage_samples.json"
SAMPLE_ROWS = json.loads(FIXTURE_PATH.read_text())
DOWNLOADED_AT = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
SOURCE_URL = "https://ghoapi.azureedge.net/api/WHS4_100"


def normalize(row, introduction_status=IntroductionStatus.UNKNOWN):
    return normalize_observation(
        row,
        source_url=SOURCE_URL,
        downloaded_at=DOWNLOADED_AT,
        introduction_status=introduction_status,
    )


def test_catalog_contains_the_13_configured_wuenic_coverage_indicators():
    assert [indicator.code for indicator in WUENIC_INDICATORS] == [
        "MCV2",
        "PCV3",
        "WHS4_129",
        "WHS4_100",
        "WHS4_117",
        "WHS4_544",
        "WHS4_543",
        "WHS8_110",
        "VACCINECOVERAGE_IPV1",
        "VACCINECOVERAGE_MENA_C",
        "VACCINECOVERAGE_DTP1",
        "ROTAC",
        "VACCINECOVERAGE_YFV",
    ]


def test_rotac_is_documented_as_wuenic_with_schedule_dependent_dose():
    rotac = INDICATOR_BY_CODE["ROTAC"]

    assert "(WUENIC)" in rotac.name
    assert rotac.dose == "second or third dose (RotaC)"
    assert rotac.target_group == "children aged 1 year"
    assert "dose 2 or 3 depending on the national schedule" in rotac.comparability_note


def test_yfv_is_a_single_dose_wuenic_indicator():
    yfv = INDICATOR_BY_CODE["VACCINECOVERAGE_YFV"]

    assert "(WUENIC)" in yfv.name
    assert yfv.dose == "single dose (YFV)"
    assert yfv.target_group == "children aged 1 year"
    assert "zeros are unverified" in yfv.comparability_note


def test_catalog_marks_target_group_mismatches_and_related_doses():
    assert not INDICATOR_BY_CODE["MCV2"].comparable_to_one_year_old_indicators
    assert not INDICATOR_BY_CODE["PCV3"].comparable_to_one_year_old_indicators
    assert not INDICATOR_BY_CODE["WHS4_544"].comparable_to_one_year_old_indicators
    assert not INDICATOR_BY_CODE["VACCINECOVERAGE_MENA_C"].comparable_to_one_year_old_indicators
    assert INDICATOR_BY_CODE["VACCINECOVERAGE_DTP1"].dose_series == "dtp"
    assert INDICATOR_BY_CODE["WHS4_100"].dose_series == "dtp"
    assert INDICATOR_BY_CODE["WHS8_110"].dose_series == "measles"
    assert INDICATOR_BY_CODE["MCV2"].dose_series == "measles"
    assert INDICATOR_BY_CODE["VACCINECOVERAGE_IPV1"].dose_series == "ipv"
    assert INDICATOR_BY_CODE["WHS4_544"].dose_series == "ipv"


def test_dashboard_rank_and_trend_dose_contract():
    assert FINAL_DOSE_RANK_CODES == (
        "WHS4_100",
        "MCV2",
        "WHS4_544",
        "PCV3",
        "ROTAC",
        "VACCINECOVERAGE_YFV",
    )
    assert FIRST_DOSE_TREND_ONLY_CODES == (
        "VACCINECOVERAGE_DTP1",
        "WHS8_110",
        "VACCINECOVERAGE_IPV1",
    )
    assert not set(FIRST_DOSE_TREND_ONLY_CODES) & set(FINAL_DOSE_RANK_CODES)
    assert not INDICATOR_BY_CODE["PCV3"].comparable_to_one_year_old_indicators
    assert INDICATOR_BY_CODE["ROTAC"].comparable_to_one_year_old_indicators


def test_country_pentavalent_doses_rank_once_using_dtp3():
    assert PENTAVALENT_COMPONENT_CODES == ("WHS4_100", "WHS4_117", "WHS4_129")
    assert PENTAVALENT_RANKING_CODE == "WHS4_100"
    assert PENTAVALENT_START_YEAR_BY_COUNTRY == {"PAK": 2009, "UGA": 2002}


def test_positive_coverage_is_available_with_source_provenance():
    estimate = normalize(SAMPLE_ROWS[0])

    assert estimate.coverage_pct == 86
    assert estimate.status == EstimateStatus.AVAILABLE
    assert estimate.source_url == SOURCE_URL
    assert estimate.downloaded_at == DOWNLOADED_AT


def test_zero_with_unknown_introduction_status_is_not_numeric_coverage():
    estimate = normalize(SAMPLE_ROWS[1])

    assert estimate.coverage_pct is None
    assert estimate.status == EstimateStatus.UNVERIFIED_ZERO
    assert "not introduced" in estimate.reason


def test_zero_is_valid_only_when_introduction_is_confirmed():
    estimate = normalize(
        SAMPLE_ROWS[1],
        introduction_status=IntroductionStatus.INTRODUCED,
    )

    assert estimate.coverage_pct == 0
    assert estimate.status == EstimateStatus.AVAILABLE


def test_not_introduced_and_missing_values_never_become_zero():
    no_coverage = normalize(
        SAMPLE_ROWS[1],
        introduction_status=IntroductionStatus.NOT_INTRODUCED,
    )
    missing = normalize(SAMPLE_ROWS[2])

    assert no_coverage.coverage_pct is None
    assert no_coverage.status == EstimateStatus.NOT_INTRODUCED
    assert missing.coverage_pct is None
    assert missing.status == EstimateStatus.MISSING


@pytest.mark.parametrize(
    ("raw_value", "expected_reason"),
    [
        ("not-a-number", "coverage value is not numeric"),
        (100.1, "coverage must be a finite percentage from 0 to 100"),
        (-0.1, "coverage must be a finite percentage from 0 to 100"),
    ],
)
def test_invalid_values_are_flagged_with_a_reason(raw_value, expected_reason):
    row = {**SAMPLE_ROWS[0], "Value": raw_value, "NumericValue": raw_value}

    estimate = normalize(row)

    assert estimate.coverage_pct is None
    assert estimate.status == EstimateStatus.INVALID
    assert estimate.reason == expected_reason


def test_positive_value_conflicts_with_not_introduced_status():
    estimate = normalize(
        SAMPLE_ROWS[0],
        introduction_status=IntroductionStatus.NOT_INTRODUCED,
    )

    assert estimate.status == EstimateStatus.INVALID
    assert estimate.reason == "positive coverage conflicts with not-introduced status"


def test_ambiguous_pre_introduction_zero_fixture_stays_unverified():
    estimate = normalize(SAMPLE_ROWS[3])

    assert estimate.coverage_pct is None
    assert estimate.status == EstimateStatus.UNVERIFIED_ZERO
