"""Pure dashboard rules for the doctor-readable local Streamlit app."""

from __future__ import annotations

from typing import Any, Iterable

from .source_contract import (
    FINAL_DOSE_RANK_CODES,
    FIRST_DOSE_TREND_ONLY_CODES,
    INDICATOR_BY_CODE,
    PAKISTAN_CODE,
    PENTAVALENT_COMPONENT_CODES,
    PENTAVALENT_RANKING_CODE,
    PENTAVALENT_START_YEAR_BY_COUNTRY,
    WUENIC_INDICATORS,
)


TREND_SERIES = {
    "DTP first and final dose": ("VACCINECOVERAGE_DTP1", "WHS4_100"),
    "Measles first and second dose": ("WHS8_110", "MCV2"),
    "Polio first and later dose": ("VACCINECOVERAGE_IPV1", "WHS4_544"),
}
OTHER_TREND_CODES = (
    "PCV3",
    "WHS4_129",
    "WHS4_117",
    "WHS4_543",
    "VACCINECOVERAGE_MENA_C",
    "ROTAC",
    "VACCINECOVERAGE_YFV",
)


def _is_usable(record: dict[str, Any] | None) -> bool:
    return bool(
        record
        and record.get("disposition") == "accepted"
        and record.get("status") == "available"
        and record.get("coverage_pct") is not None
    )


def available_years(
    records: Iterable[dict[str, Any]],
    country_code: str,
) -> list[int]:
    return sorted(
        {
            int(record["year"])
            for record in records
            if record.get("country_code") == country_code
            and record.get("year") is not None
        },
        reverse=True,
    )


def eligible_years(
    records: Iterable[dict[str, Any]],
    country_code: str,
) -> list[int]:
    return sorted(
        {
            int(record["year"])
            for record in records
            if record.get("country_code") == country_code
            and record.get("indicator_code") in FINAL_DOSE_RANK_CODES
            and _is_usable(record)
            and record.get("year") is not None
        },
        reverse=True,
    )


def latest_eligible_year(
    records: Iterable[dict[str, Any]],
    country_code: str,
) -> int | None:
    years = eligible_years(records, country_code)
    return years[0] if years else None


def indicator_label(indicator_code: str, country_code: str, year: int) -> str:
    if (
        indicator_code == PENTAVALENT_RANKING_CODE
        and year >= PENTAVALENT_START_YEAR_BY_COUNTRY[country_code]
    ):
        return "Pentavalent (DTP3/HepB3/Hib3)"
    indicator = INDICATOR_BY_CODE[indicator_code]
    if indicator_code == "PCV3":
        return "PCVc — Pneumococcal conjugate (second or third dose)"
    if indicator_code == "WHS4_544":
        return "IPVc — Inactivated polio vaccine (second or third dose)"
    if indicator_code == "ROTAC":
        return "RotaC — Rotavirus vaccine (second or third dose)"
    return f"{indicator.dose} — {indicator.vaccine}"


def build_top_gaps(
    records: Iterable[dict[str, Any]],
    country_code: str,
    year: int,
    target_pct: float,
) -> list[dict[str, Any]]:
    lookup = {
        (record.get("indicator_code"), int(record["year"])): record
        for record in records
        if record.get("country_code") == country_code
        and record.get("year") is not None
    }
    gaps = []
    for indicator_code in FINAL_DOSE_RANK_CODES:
        record = lookup.get((indicator_code, year))
        if not _is_usable(record):
            continue
        coverage = float(record["coverage_pct"])
        if coverage >= target_pct:
            continue

        previous = lookup.get((indicator_code, year - 1))
        change = (
            coverage - float(previous["coverage_pct"])
            if _is_usable(previous)
            else None
        )
        previous_status = (
            previous.get("status", "unavailable")
            if previous
            else "no previous-year record"
        )
        indicator = INDICATOR_BY_CODE[indicator_code]
        note = indicator.comparability_note or "No additional target-group flag."
        if (
            indicator_code == PENTAVALENT_RANKING_CODE
            and year >= PENTAVALENT_START_YEAR_BY_COUNTRY[country_code]
        ):
            note = f"DTP3 is the single ranking value for the pentavalent group. {note}"
        gaps.append(
            {
                "indicator_code": indicator_code,
                "indicator": indicator_label(indicator_code, country_code, year),
                "coverage_pct": coverage,
                "gap_pct_points": float(target_pct) - coverage,
                "change_pct_points": change,
                "previous_year_status": previous_status,
                "comparability_note": note,
            }
        )
    gaps.sort(key=lambda gap: (-gap["gap_pct_points"], gap["indicator_code"]))
    return gaps[:5]


def _not_ranked_reason(indicator_code: str, country_code: str, year: int) -> str:
    if indicator_code in FIRST_DOSE_TREND_ONLY_CODES:
        return "First dose: shown in trends to illustrate dose drop-off; not gap-ranked."
    if (
        indicator_code in PENTAVALENT_COMPONENT_CODES
        and indicator_code != PENTAVALENT_RANKING_CODE
        and year >= PENTAVALENT_START_YEAR_BY_COUNTRY[country_code]
    ):
        return "Pentavalent component; counted once using DTP3 as the ranking value."
    return "Not one of the source contract's final-dose gap indicators."


def build_excluded_rows(
    records: Iterable[dict[str, Any]],
    country_code: str,
    year: int,
    target_pct: float,
) -> list[dict[str, Any]]:
    lookup = {
        record.get("indicator_code"): record
        for record in records
        if record.get("country_code") == country_code
        and record.get("year") is not None
        and int(record["year"]) == year
    }
    excluded = []
    for indicator in WUENIC_INDICATORS:
        record = lookup.get(indicator.code)
        coverage = None
        if record is None:
            status = "missing"
            category = "No source row"
            reason = "No GHO estimate for this country and year; this is not 0%."
        elif record.get("disposition") == "quarantined":
            status = "quarantined"
            category = "Quarantined"
            reason = (
                record.get("quarantine_reason")
                or record.get("reason")
                or "Source row failed a data-quality check."
            )
        elif record.get("disposition") == "other":
            status = str(record.get("status") or "unavailable")
            category = "Not numeric"
            reason = (
                record.get("reason")
                or "This status has no numeric coverage and cannot be ranked."
            )
        elif _is_usable(record):
            coverage = float(record["coverage_pct"])
            status = "available"
            if indicator.code in FINAL_DOSE_RANK_CODES:
                if coverage < target_pct:
                    continue
                category = "At or above target"
                reason = "Not counted as a gap because coverage meets the selected target."
            else:
                category = "Not gap-ranked"
                reason = _not_ranked_reason(indicator.code, country_code, year)
        else:
            status = str(record.get("status") or "unavailable")
            category = "Quarantined"
            reason = (
                record.get("quarantine_reason")
                or record.get("reason")
                or "Source row is not an accepted numeric estimate."
            )
        excluded.append(
            {
                "indicator_code": indicator.code,
                "indicator": indicator_label(indicator.code, country_code, year),
                "category": category,
                "status": status,
                "coverage_pct": coverage,
                "reason": reason,
                "comparability_note": indicator.comparability_note
                or "No additional target-group flag in the source metadata.",
            }
        )
    return excluded


def build_trend_rows(
    records: Iterable[dict[str, Any]],
    country_code: str,
    indicator_codes: Iterable[str],
) -> list[dict[str, Any]]:
    codes = tuple(indicator_codes)
    selected_records = [
        record
        for record in records
        if record.get("country_code") == country_code
        and record.get("indicator_code") in codes
        and record.get("year") is not None
    ]
    if not selected_records or not codes:
        return []
    first_year = min(int(record["year"]) for record in selected_records)
    last_year = max(int(record["year"]) for record in selected_records)
    lookup = {
        (record["indicator_code"], int(record["year"])): record
        for record in selected_records
    }
    return [
        {
            "year": year,
            "indicator_code": indicator_code,
            "coverage_pct": (
                float(record["coverage_pct"]) if _is_usable(record) else None
            ),
        }
        for year in range(first_year, last_year + 1)
        for indicator_code in codes
        for record in [lookup.get((indicator_code, year))]
    ]


def dtp_estimate_difference(
    records: Iterable[dict[str, Any]],
    country_code: str,
    year: int,
) -> float | None:
    lookup = {
        record.get("indicator_code"): record
        for record in records
        if record.get("country_code") == country_code
        and record.get("year") is not None
        and int(record["year"]) == year
    }
    first_dose = lookup.get("VACCINECOVERAGE_DTP1")
    final_dose = lookup.get(PENTAVALENT_RANKING_CODE)
    if not _is_usable(first_dose) or not _is_usable(final_dose):
        return None
    return float(first_dose["coverage_pct"]) - float(final_dose["coverage_pct"])
