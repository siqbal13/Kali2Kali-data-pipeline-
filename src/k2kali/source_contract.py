"""WHO GHO coverage indicator metadata and normalized source-record contract."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import math
from typing import Any, Mapping
from urllib.parse import urlparse


PAKISTAN_CODE = "PAK"
UGANDA_CODE = "UGA"
COUNTRY_CODES = (PAKISTAN_CODE, UGANDA_CODE)


@dataclass(frozen=True)
class IndicatorSpec:
    code: str
    name: str
    vaccine: str
    dose: str
    target_group: str
    dose_series: str | None = None
    comparability_note: str | None = None

    @property
    def comparable_to_one_year_old_indicators(self) -> bool:
        return self.target_group == "children aged 1 year"


WUENIC_INDICATORS = (
    IndicatorSpec(
        "MCV2",
        "Measles-containing-vaccine second-dose (MCV2) immunization coverage by the locally recommended age (%) (WUENIC)",
        "Measles-containing vaccine",
        "MCV2",
        "locally recommended age",
        "measles",
        "Different target age from MCV1; do not compare directly with one-year-old estimates.",
    ),
    IndicatorSpec(
        "PCV3",
        "Pneumococcal conjugate second or third-dose vaccines (PCVc) immunization coverage by the locally recommended age (%) (WUENIC)",
        "Pneumococcal conjugate",
        "second or third dose (PCVc)",
        "locally recommended age",
        "pneumococcal",
        "Dose is reported as second or third and target age is locally recommended; not directly comparable to fixed-dose, one-year-old indicators.",
    ),
    IndicatorSpec(
        "WHS4_129",
        "Hib (Hib3) immunization coverage among 1-year-olds (%) (WUENIC)",
        "Haemophilus influenzae type b",
        "Hib3",
        "children aged 1 year",
    ),
    IndicatorSpec(
        "WHS4_100",
        "Diphtheria tetanus toxoid and pertussis third-dose (DTP3) immunization coverage among 1-year-olds (%) (WUENIC)",
        "Diphtheria, tetanus, and pertussis",
        "DTP3",
        "children aged 1 year",
        "dtp",
        "DTP1 and DTP3 are different doses in the same series; do not treat them as independent vaccines.",
    ),
    IndicatorSpec(
        "WHS4_117",
        "Hepatitis B (HepB3) immunization coverage among 1-year-olds (%) (WUENIC)",
        "Hepatitis B",
        "HepB3",
        "children aged 1 year",
    ),
    IndicatorSpec(
        "WHS4_544",
        "Polio vaccine: inactivated second or third-dose polio vaccine (IPVc) immunization coverage by the locally recommended age (%) (WUENIC)",
        "Inactivated polio vaccine",
        "second or third dose (IPVc)",
        "locally recommended age",
        "ipv",
        "IPV1 is a different dose in the same series; IPVc dose and target age vary by local schedule.",
    ),
    IndicatorSpec(
        "WHS4_543",
        "BCG immunization coverage among 1-year-olds (%) (WUENIC)",
        "Bacille Calmette-Guerin",
        "BCG",
        "children aged 1 year",
    ),
    IndicatorSpec(
        "WHS8_110",
        "Measles-containing-vaccine first-dose (MCV1) immunization coverage among 1-year-olds (%) (WUENIC)",
        "Measles-containing vaccine",
        "MCV1",
        "children aged 1 year",
        "measles",
        "MCV1 and MCV2 are different doses; MCV2 uses the locally recommended age.",
    ),
    IndicatorSpec(
        "VACCINECOVERAGE_IPV1",
        "Inactivated first-dose polio vaccine (IPV1) immunization coverage among 1-year-olds (%) (WUENIC)",
        "Inactivated polio vaccine",
        "IPV1",
        "children aged 1 year",
        "ipv",
        "IPV1 and IPVc are different doses in the same series; IPVc uses the locally recommended age.",
    ),
    IndicatorSpec(
        "VACCINECOVERAGE_MENA_C",
        "Meningococcal A conjugate (MENGA) vaccine immunization coverage (%) (WUENIC)",
        "Meningococcal A conjugate",
        "MENGA",
        "not specified in indicator label",
        comparability_note="Target group is not stated, and the API has no vaccine-introduction status; do not compare or interpret a zero as coverage without additional evidence.",
    ),
    IndicatorSpec(
        "VACCINECOVERAGE_DTP1",
        "Diphtheria tetanus toxoid and pertussis first-dose (DTP1) immunization coverage among 1-year-olds (%) (WUENIC)",
        "Diphtheria, tetanus, and pertussis",
        "DTP1",
        "children aged 1 year",
        "dtp",
        "DTP1 and DTP3 are different doses in the same series; do not treat them as independent vaccines.",
    ),
    IndicatorSpec(
        "ROTAC",
        "Rotavirus vaccines completed dose (RotaC) immunization coverage among 1-year-olds (%) (WUENIC)",
        "Rotavirus vaccine",
        "second or third dose (RotaC)",
        "children aged 1 year",
        "rotavirus",
        "WHO's WUENIC definition identifies RotaC as dose 2 or 3 depending on the national schedule.",
    ),
    IndicatorSpec(
        "VACCINECOVERAGE_YFV",
        "Yellow fever vaccine (YFV) immunization coverage among 1-year-olds (%) (WUENIC)",
        "Yellow fever vaccine",
        "single dose (YFV)",
        "children aged 1 year",
        "yellow_fever",
        "WHO lists YFV for countries at risk where vaccination is recommended; GHO has no introduction-status field, so zeros are unverified.",
    ),
)

INDICATOR_BY_CODE = {
    indicator.code: indicator for indicator in WUENIC_INDICATORS
}

# Rank final-dose indicators and completed-dose series. DTP3 represents
# pentavalent components once; PCV3 and IPVc retain their comparability flags.
# YFV is a single-dose antigen and ranks only where a usable estimate exists.
FINAL_DOSE_RANK_CODES = (
    "WHS4_100",
    "MCV2",
    "WHS4_544",
    "PCV3",
    "ROTAC",
    "VACCINECOVERAGE_YFV",
)
FIRST_DOSE_TREND_ONLY_CODES = (
    "VACCINECOVERAGE_DTP1",
    "WHS8_110",
    "VACCINECOVERAGE_IPV1",
)
PENTAVALENT_COMPONENT_CODES = ("WHS4_100", "WHS4_117", "WHS4_129")
PENTAVALENT_RANKING_CODE = "WHS4_100"
PENTAVALENT_START_YEAR_BY_COUNTRY = {"PAK": 2009, "UGA": 2002}


class IntroductionStatus(StrEnum):
    INTRODUCED = "introduced"
    NOT_INTRODUCED = "not_introduced"
    UNKNOWN = "unknown"


class EstimateStatus(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"
    NOT_INTRODUCED = "not_introduced"
    UNVERIFIED_ZERO = "unverified_zero"
    INVALID = "invalid"


@dataclass(frozen=True)
class NationalEstimate:
    country_code: str
    year: int
    indicator_code: str
    coverage_pct: float | None
    status: EstimateStatus
    source_url: str
    downloaded_at: datetime
    reason: str | None = None


def normalize_observation(
    raw: Mapping[str, Any],
    *,
    source_url: str,
    downloaded_at: datetime,
    introduction_status: IntroductionStatus = IntroductionStatus.UNKNOWN,
) -> NationalEstimate:
    """Normalize one GHO row without turning unknown or absent coverage into zero."""
    if not isinstance(introduction_status, IntroductionStatus):
        raise ValueError(f"invalid introduction status: {introduction_status!r}")
    country_code = raw.get("SpatialDim")
    indicator_code = raw.get("IndicatorCode")
    year_value = raw.get("TimeDim")
    if country_code not in COUNTRY_CODES:
        raise ValueError(f"unsupported country code: {country_code!r}")
    if indicator_code not in INDICATOR_BY_CODE:
        raise ValueError(f"unsupported WUENIC indicator code: {indicator_code!r}")
    try:
        year = int(year_value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid estimate year: {year_value!r}") from exc
    if isinstance(year_value, bool) or str(year) != str(year_value).strip() or year < 1900:
        raise ValueError(f"invalid estimate year: {year_value!r}")

    parsed_url = urlparse(source_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ValueError("source_url must be an HTTP(S) URL")
    if downloaded_at.tzinfo is None or downloaded_at.utcoffset() is None:
        raise ValueError("downloaded_at must include a timezone")

    raw_value = raw.get("NumericValue")
    if raw_value is None:
        raw_value = raw.get("Value")

    base = {
        "country_code": country_code,
        "year": year,
        "indicator_code": indicator_code,
        "source_url": source_url,
        "downloaded_at": downloaded_at,
    }
    if raw_value is None or (
        isinstance(raw_value, str)
        and raw_value.strip().casefold() in {"", "..", "na", "n/a", "no data", "not available"}
    ):
        status = (
            EstimateStatus.NOT_INTRODUCED
            if introduction_status == IntroductionStatus.NOT_INTRODUCED
            else EstimateStatus.MISSING
        )
        return NationalEstimate(**base, coverage_pct=None, status=status)

    if isinstance(raw_value, bool):
        return NationalEstimate(
            **base,
            coverage_pct=None,
            status=EstimateStatus.INVALID,
            reason="coverage value is not numeric",
        )
    try:
        coverage_pct = float(raw_value)
    except (TypeError, ValueError):
        return NationalEstimate(
            **base,
            coverage_pct=None,
            status=EstimateStatus.INVALID,
            reason="coverage value is not numeric",
        )
    if not math.isfinite(coverage_pct) or not 0 <= coverage_pct <= 100:
        return NationalEstimate(
            **base,
            coverage_pct=None,
            status=EstimateStatus.INVALID,
            reason="coverage must be a finite percentage from 0 to 100",
        )
    if introduction_status == IntroductionStatus.NOT_INTRODUCED:
        if coverage_pct == 0:
            return NationalEstimate(
                **base,
                coverage_pct=None,
                status=EstimateStatus.NOT_INTRODUCED,
            )
        return NationalEstimate(
            **base,
            coverage_pct=None,
            status=EstimateStatus.INVALID,
            reason="positive coverage conflicts with not-introduced status",
        )
    if coverage_pct == 0 and introduction_status == IntroductionStatus.UNKNOWN:
        return NationalEstimate(
            **base,
            coverage_pct=None,
            status=EstimateStatus.UNVERIFIED_ZERO,
            reason="zero cannot be distinguished from not introduced without introduction-status evidence",
        )
    return NationalEstimate(
        **base,
        coverage_pct=coverage_pct,
        status=EstimateStatus.AVAILABLE,
    )
