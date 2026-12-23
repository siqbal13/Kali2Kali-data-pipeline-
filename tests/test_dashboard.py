from k2kali.dashboard import (
    available_years,
    build_excluded_rows,
    build_top_gaps,
    build_trend_rows,
    dtp_estimate_difference,
    latest_eligible_year,
)


def estimate(
    indicator_code,
    year,
    coverage_pct,
    *,
    country_code="PAK",
    status="available",
    disposition="accepted",
    reason=None,
):
    return {
        "country_code": country_code,
        "year": year,
        "indicator_code": indicator_code,
        "coverage_pct": coverage_pct,
        "status": status,
        "disposition": disposition,
        "reason": reason,
        "quarantine_reason": None,
    }


def test_latest_year_defaults_to_latest_eligible_final_dose_year():
    rows = [
        estimate("WHS4_100", 2024, 80),
        estimate("PCV3", 2026, 79),
        estimate("VACCINECOVERAGE_DTP1", 2026, 90),
        estimate(
            "MCV2",
            2025,
            None,
            status="unverified_zero",
            disposition="other",
        ),
    ]

    assert latest_eligible_year(rows, "PAK") == 2026
    assert available_years(rows, "PAK") == [2026, 2025, 2024]


def test_gaps_rank_final_doses_once_and_show_previous_year_change():
    rows = [
        estimate("WHS4_100", 2024, 78),
        estimate("WHS4_100", 2025, 80),
        estimate("MCV2", 2025, 95),
        estimate("WHS4_544", 2024, None, status="unverified_zero", disposition="other"),
        estimate("WHS4_544", 2025, 88),
        estimate("PCV3", 2024, 82),
        estimate("PCV3", 2025, 87),
        estimate("ROTAC", 2025, 89),
        estimate("WHS4_117", 2025, 10),
        estimate("WHS4_129", 2025, 20),
        estimate("VACCINECOVERAGE_DTP1", 2025, 70),
    ]

    gaps = build_top_gaps(rows, "PAK", 2025, 90)

    assert [gap["indicator_code"] for gap in gaps] == [
        "WHS4_100",
        "PCV3",
        "WHS4_544",
        "ROTAC",
    ]
    assert gaps[0]["indicator"] == "Pentavalent (DTP3/HepB3/Hib3)"
    assert gaps[0]["gap_pct_points"] == 10
    assert gaps[0]["change_pct_points"] == 2
    assert gaps[1]["indicator"].startswith("PCVc —")
    assert gaps[1]["change_pct_points"] == 5
    assert "second or third" in gaps[1]["comparability_note"]
    assert gaps[2]["change_pct_points"] is None
    assert gaps[2]["previous_year_status"] == "unverified_zero"
    assert gaps[3]["coverage_pct"] == 89
    assert gaps[3]["change_pct_points"] is None
    assert gaps[3]["indicator"] == "RotaC — Rotavirus vaccine (second or third dose)"


def test_yfv_ranks_as_single_dose_but_unverified_zero_is_not_a_gap():
    rows = [
        estimate(
            "VACCINECOVERAGE_YFV",
            2024,
            None,
            country_code="UGA",
            status="unverified_zero",
            disposition="other",
        ),
        estimate("VACCINECOVERAGE_YFV", 2025, 69, country_code="UGA"),
    ]

    gaps = build_top_gaps(rows, "UGA", 2025, 90)

    assert [gap["indicator_code"] for gap in gaps] == ["VACCINECOVERAGE_YFV"]
    assert gaps[0]["indicator"] == "single dose (YFV) — Yellow fever vaccine"
    assert gaps[0]["coverage_pct"] == 69
    assert gaps[0]["gap_pct_points"] == 21
    assert gaps[0]["change_pct_points"] is None
    assert gaps[0]["previous_year_status"] == "unverified_zero"

    pakistan_excluded = build_excluded_rows([], "PAK", 2025, 90)
    missing_yfv = next(
        row
        for row in pakistan_excluded
        if row["indicator_code"] == "VACCINECOVERAGE_YFV"
    )
    assert missing_yfv["status"] == "missing"
    assert missing_yfv["coverage_pct"] is None
    assert "not 0%" in missing_yfv["reason"]


def test_unverified_zero_is_not_a_gap_or_trend_value():
    rows = [
        estimate(
            "WHS4_100",
            2025,
            None,
            status="unverified_zero",
            disposition="other",
            reason="introduction not confirmed",
        ),
        estimate(
            "VACCINECOVERAGE_DTP1",
            2025,
            None,
            status="unverified_zero",
            disposition="other",
            reason="introduction not confirmed",
        ),
    ]

    assert build_top_gaps(rows, "PAK", 2025, 90) == []
    trend = build_trend_rows(
        rows,
        "PAK",
        ("VACCINECOVERAGE_DTP1", "WHS4_100"),
    )
    assert all(point["coverage_pct"] is None for point in trend)


def test_excluded_list_marks_absent_records_missing_not_zero():
    rows = [
        estimate("VACCINECOVERAGE_DTP1", 2025, 85),
        estimate(
            "VACCINECOVERAGE_MENA_C",
            2025,
            None,
            status="unverified_zero",
            disposition="other",
            reason="introduction not confirmed",
            country_code="UGA",
        ),
    ]

    excluded = build_excluded_rows(rows, "PAK", 2025, 90)
    missing_menga = next(
        row for row in excluded if row["indicator_code"] == "VACCINECOVERAGE_MENA_C"
    )
    first_dose = next(
        row for row in excluded if row["indicator_code"] == "VACCINECOVERAGE_DTP1"
    )

    assert missing_menga["status"] == "missing"
    assert missing_menga["coverage_pct"] is None
    assert "not 0%" in missing_menga["reason"]
    assert first_dose["coverage_pct"] == 85
    assert "First dose" in first_dose["reason"]


def test_dtp_difference_requires_both_accepted_numeric_estimates():
    rows = [
        estimate("VACCINECOVERAGE_DTP1", 2025, 90),
        estimate("WHS4_100", 2025, 80),
    ]
    assert dtp_estimate_difference(rows, "PAK", 2025) == 10

    rows[1] = estimate(
        "WHS4_100",
        2025,
        None,
        status="unverified_zero",
        disposition="other",
    )
    assert dtp_estimate_difference(rows, "PAK", 2025) is None
