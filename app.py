"""Streamlit dashboard for national WHO/UNICEF vaccine coverage estimates."""

import os
import sys
from contextlib import closing
from pathlib import Path

SOURCE_ROOT = str(Path(__file__).resolve().parent / "src")
if SOURCE_ROOT not in sys.path:
    sys.path.insert(0, SOURCE_ROOT)

import altair as alt
import pandas as pd
import psycopg2
import streamlit as st
from psycopg2.extras import RealDictCursor

from k2kali.dashboard import (
    OTHER_TREND_CODES,
    TREND_SERIES,
    available_years,
    build_excluded_rows,
    build_top_gaps,
    build_trend_rows,
    dtp_estimate_difference,
    eligible_years,
    latest_eligible_year,
)
from k2kali.docker_db import read_settings
from k2kali.source_contract import (
    COUNTRY_CODES,
    INDICATOR_BY_CODE,
)
from k2kali.snapshot import load_snapshot
from k2kali.storage import connect


st.set_page_config(
    page_title="Kali2Kali | National vaccine coverage",
    page_icon="💉",
    layout="wide",
)

st.markdown(
    """
    <style>
    :root {
        --cream: #FBF7ED;
        --cream-card: #FFFDF7;
        --baby-blue: #E4F2FB;
        --baby-blue-strong: #C9E5F5;
        --lavender: #EEE8F8;
        --lavender-strong: #D7C9ED;
        --ink: #3B3B3B;
        --muted: #4A4A4A;
        --border: #D8D2E3;
        --chart-blue: #4F87A6;
        --chart-lavender: #76608C;
    }
    html, body, [data-testid="stAppViewContainer"] {
        background: var(--cream);
        color: var(--ink);
        font-family: "Times New Roman", Times, serif !important;
    }
    [data-testid="stAppViewContainer"] h1,
    [data-testid="stAppViewContainer"] h2,
    [data-testid="stAppViewContainer"] h3,
    [data-testid="stAppViewContainer"] p,
    [data-testid="stAppViewContainer"] li,
    [data-testid="stAppViewContainer"] label,
    [data-testid="stAppViewContainer"] button,
    [data-testid="stAppViewContainer"] input,
    [data-testid="stAppViewContainer"] textarea,
    [data-testid="stAppViewContainer"] select,
    [data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"],
    [data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"],
    [data-testid="stAppViewContainer"] table,
    [data-testid="stAppViewContainer"] th,
    [data-testid="stAppViewContainer"] td {
        font-family: "Times New Roman", Times, serif !important;
    }
    [data-testid="stHeader"] {
        background: rgba(251, 247, 237, 0.96);
    }
    [data-testid="stAppViewContainer"] .main .block-container {
        max-width: 1280px;
        padding-top: 2rem;
        padding-bottom: 3rem;
    }
    [data-testid="stHeading"] h1,
    [data-testid="stHeading"] h2,
    [data-testid="stHeading"] h3 {
        color: var(--ink);
        letter-spacing: -0.02em;
    }
    [data-testid="stHeading"] h2 {
        border-left: 5px solid var(--lavender-strong);
        padding-left: 0.7rem;
    }
    [data-testid="stVerticalBlockBorderWrapper"] {
        background: var(--cream-card);
        border-color: var(--border);
        border-radius: 14px;
        box-shadow: 0 2px 8px rgba(38, 52, 74, 0.04);
    }
    [data-testid="stSelectbox"] [data-baseweb="select"] > div {
        background: var(--baby-blue);
        border-color: var(--baby-blue-strong);
    }
    [data-testid="stSlider"] [data-baseweb="slider"] {
        accent-color: #8F78B9;
    }
    [data-testid="stMetric"] {
        background: var(--lavender);
        border: 1px solid var(--lavender-strong);
        border-radius: 12px;
        padding: 0.8rem 1rem;
    }
    [data-testid="stAlert"] {
        background: var(--baby-blue);
        border-left-color: #83B9D8;
        color: var(--ink);
    }
    [data-testid="stAlert"] [data-testid="stMarkdownContainer"] {
        color: var(--ink);
    }
    [data-testid="stCaptionContainer"] {
        color: var(--muted);
    }
    </style>
    """,
    unsafe_allow_html=True,
)


COUNTRY_NAMES = {"PAK": "Pakistan", "UGA": "Uganda"}
TREND_LABELS = {
    "VACCINECOVERAGE_DTP1": "DTP1 (first dose)",
    "WHS4_100": "DTP3 (final dose)",
    "WHS8_110": "MCV1 (first dose)",
    "MCV2": "MCV2 (locally recommended age)",
    "VACCINECOVERAGE_IPV1": "IPV1 (first dose)",
    "WHS4_544": "IPVc (second or third dose)",
    "PCV3": "PCVc (second or third dose)",
    "ROTAC": "RotaC (second or third dose)",
    "VACCINECOVERAGE_YFV": "YFV (single dose)",
}


def load_country_records(country_code: str) -> list[dict]:
    settings = read_settings()
    with closing(connect(settings)) as connection:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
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
                WHERE country_code = %s
                ORDER BY year, indicator_code
                """,
                (country_code,),
            )
            return [dict(row) for row in cursor.fetchall()]


def _format_change(row: dict) -> str:
    change = row["change_pct_points"]
    if change is not None:
        return f"{change:+.1f} pp"
    if row["previous_year_status"] == "no previous-year record":
        return "Unavailable (no prior-year record)"
    return f"Unavailable ({row['previous_year_status']})"


def _format_coverage(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}%"


def _show_readable_table(frame: pd.DataFrame) -> None:
    wrapped = frame.style.set_table_styles(
        [
            {
                "selector": "table",
                "props": [
                    ("width", "100%"),
                    ("table-layout", "fixed"),
                    ("border-collapse", "collapse"),
                    ("background-color", "#FFFDF7"),
                ],
            },
            {
                "selector": "th",
                "props": [
                    ("white-space", "normal"),
                    ("text-align", "left"),
                    ("vertical-align", "top"),
                    ("background-color", "#EEE8F8"),
                    ("color", "#3B3B3B"),
                    ("padding", "0.7rem"),
                ],
            },
            {
                "selector": "td",
                "props": [
                    ("white-space", "normal"),
                    ("overflow-wrap", "anywhere"),
                    ("vertical-align", "top"),
                    ("background-color", "#FFFDF7"),
                    ("border-bottom", "1px solid #E6E0ED"),
                    ("padding", "0.7rem"),
                ],
            },
        ]
    )
    st.table(wrapped)


def _trend_note(series_name: str, codes: tuple[str, ...]) -> str:
    if series_name == "DTP first and final dose":
        return (
            "DTP1 and DTP3 are both estimates for children aged one year. "
            "Their difference is an estimate-level dose drop-off, not tracking "
            "individual children."
        )
    if series_name == "Measles first and second dose":
        return INDICATOR_BY_CODE["MCV2"].comparability_note
    if series_name == "Polio first and later dose":
        return INDICATOR_BY_CODE["WHS4_544"].comparability_note
    indicator = INDICATOR_BY_CODE[codes[0]]
    note = indicator.comparability_note or ""
    target_group = indicator.target_group
    return f"Target group: {target_group}. {note}".strip()


def _show_trend(
    records: list[dict],
    country_code: str,
    series_name: str,
    indicator_codes: tuple[str, ...],
) -> None:
    trend_rows = build_trend_rows(records, country_code, indicator_codes)
    if not trend_rows or not any(
        row["coverage_pct"] is not None for row in trend_rows
    ):
        st.info(
            "No verified numeric estimates are available for this trend. "
            "Missing, not-introduced, and unverified values are not plotted as 0%."
        )
        return

    frame = pd.DataFrame(trend_rows)
    frame["series"] = frame["indicator_code"].map(
        lambda code: TREND_LABELS.get(code, f"{INDICATOR_BY_CODE[code].dose} — "
        f"{INDICATOR_BY_CODE[code].vaccine}")
    )
    chart = (
        alt.Chart(frame)
        .mark_line(point=True)
        .encode(
            x=alt.X("year:O", title="Year", sort="ascending"),
            y=alt.Y(
                "coverage_pct:Q",
                title="Coverage (%)",
                scale=alt.Scale(domain=[0, 100]),
            ),
            color=alt.Color(
                "series:N",
                title="Dose / estimate",
                scale=alt.Scale(range=["#4F87A6", "#76608C"]),
            ),
            tooltip=[
                alt.Tooltip("year:O", title="Year"),
                alt.Tooltip("series:N", title="Estimate"),
                alt.Tooltip("coverage_pct:Q", title="Coverage (%)", format=".1f"),
            ],
        )
        .configure(background="#FFFDF7")
        .configure_axis(
            labelColor="#4A4A4A",
            titleColor="#3B3B3B",
            gridColor="#EEE8F8",
        )
        .configure_legend(labelColor="#4A4A4A", titleColor="#3B3B3B")
        .properties(height=340)
    )
    st.altair_chart(chart)
    st.caption(
        "Breaks in a line mean no usable numeric estimate for that year; they "
        "are not zero values."
    )
    st.caption(_trend_note(series_name, indicator_codes))


st.title("National vaccine coverage estimates")
st.info("National estimates, not patient records or clinical advice.")
if os.environ.get("K2KALI_ENABLE_LOCAL_DATABASE") == "1":
    data_source = st.radio(
        "Data source",
        ("Public WHO snapshot", "Local PostgreSQL"),
        horizontal=True,
    )
else:
    data_source = "Public WHO snapshot"

snapshot = None
if data_source == "Public WHO snapshot":
    snapshot = load_snapshot()
    st.caption(
        f"Source: [{snapshot.source}]({snapshot.source_url}) · "
        f"Snapshot date: {snapshot.snapshot_date.isoformat()}"
    )
else:
    st.caption("Source: WHO GHO estimates stored in the local PostgreSQL database.")

with st.expander("About the data", expanded=False):
    st.markdown(
        """
        **Source:** WHO Global Health Observatory (GHO) national coverage
        estimates for Pakistan and Uganda. The snapshot source and date appear
        above; local database records also retain source URLs and download dates.

        **WUENIC and RotaC:** [WHO's WUENIC documentation](https://www.who.int/teams/immunization-vaccines-and-biologicals/Immunization-data-and-decision-making/global-monitoring/immunization-coverage/who-unicef-estimates-of-national-immunization-coverage)
        lists rotavirus completed-dose estimates (RotaC), defined as dose 2 or
        3 depending on the national schedule. The GHO `ROTAC` catalog label
        omits “WUENIC,” but the WHO documentation confirms it is part of
        WUENIC; its variable dose remains a comparability flag.

        **Yellow fever:** WHO's WUENIC documentation lists YFV for countries at
        risk where vaccination is recommended. It is included and gap-ranked
        as a single-dose vaccine when a usable estimate exists. The GHO API has
        Uganda records for 2000–2025 and no Pakistan rows; zero values remain
        unverified because GHO provides no introduction-status field.
        """
    )

country_names = [COUNTRY_NAMES[code] for code in COUNTRY_CODES]
with st.container(border=True):
    country_col, year_col, target_col = st.columns([1.2, 1, 1.2])
    with country_col:
        selected_country_name = st.selectbox("Country", country_names)
    selected_country = {
        name: code for code, name in COUNTRY_NAMES.items()
    }[selected_country_name]

    if snapshot is not None:
        country_records = [
            record
            for record in snapshot.records
            if record["country_code"] == selected_country
        ]
    else:
        try:
            country_records = load_country_records(selected_country)
        except (OSError, ValueError):
            st.error(
                "Local database settings are unavailable or invalid. "
                "Check the local database configuration."
            )
            st.stop()
        except psycopg2.errors.UndefinedTable:
            st.error(
                "The dbt models are not built yet. Run `python3 scripts/dbt.py build` "
                "from the repository root, then reload this page."
            )
            st.stop()
        except psycopg2.Error:
            st.error(
                "Could not read national estimates from PostgreSQL. "
                "Check that the local database is running and accessible."
            )
            st.stop()

    years = available_years(country_records, selected_country)
    default_year = latest_eligible_year(country_records, selected_country)
    if not years:
        st.warning(f"No source rows are available for {selected_country_name}.")
        st.stop()

    with year_col:
        default_index = years.index(default_year) if default_year in years else 0
        selected_year = st.selectbox(
            "Year",
            years,
            index=default_index,
            format_func=lambda year: (
                f"{year} (latest eligible)" if year == default_year else str(year)
            ),
        )
    with target_col:
        target_pct = st.slider(
            "Coverage target (%)",
            min_value=0,
            max_value=100,
            value=90,
            step=1,
            help="Used to calculate gaps. Only usable final-dose estimates can rank.",
        )

with st.container(border=True):
    st.header("Largest gaps below target (up to 5)")
    st.caption(
        f"For {selected_country_name}, {selected_year}. Gap = {target_pct}% target "
        "minus coverage, in percentage points. "
        "Change is this year's estimate minus the same indicator's previous-year "
        "estimate. DTP3, MCV2, IPVc, PCVc, RotaC, and YFV (single dose) can rank."
    )
    gap_rows = build_top_gaps(
        country_records,
        selected_country,
        selected_year,
        target_pct,
    )
    if gap_rows:
        gap_frame = pd.DataFrame(
            [
                {
                    "Vaccine / dose": row["indicator"],
                    "Coverage": _format_coverage(row["coverage_pct"]),
                    "Gap to target": f"{row['gap_pct_points']:.1f} pp",
                    "Change vs previous year": _format_change(row),
                    "Comparability flag": row["comparability_note"],
                }
                for row in gap_rows
            ]
        )
        _show_readable_table(gap_frame)
    else:
        st.info(
            "No eligible final-dose estimate is below the selected target for this "
            "country and year. Missing or unverified values are not counted as gaps."
        )

with st.container(border=True):
    st.header("Trends, including first-dose patterns")
    trend_choice = st.selectbox(
        "Trend series", list(TREND_SERIES) + ["Other indicator"]
    )
    if trend_choice == "Other indicator":
        other_options = [
            code
            for code in OTHER_TREND_CODES
            if code in INDICATOR_BY_CODE
        ]
        code = st.selectbox(
            "Indicator",
            other_options,
            format_func=lambda item: (
                f"{INDICATOR_BY_CODE[item].dose} — "
                f"{INDICATOR_BY_CODE[item].vaccine}"
            ),
        )
        selected_codes = (code,)
    else:
        selected_codes = TREND_SERIES[trend_choice]

    if trend_choice == "DTP first and final dose":
        dtp_difference = dtp_estimate_difference(
            country_records,
            selected_country,
            selected_year,
        )
        metric_col, note_col = st.columns([1, 3])
        with metric_col:
            st.metric(
                "DTP1 − DTP3 estimate difference",
                (
                    f"{dtp_difference:+.1f} pp"
                    if dtp_difference is not None
                    else "Unavailable"
                ),
                help="A difference between national estimates, not patient-level attrition.",
            )
        with note_col:
            st.caption(
                f"For {selected_country_name}, {selected_year}. Both indicators target "
                "children aged one year; this is still a difference between national "
                "estimates, not a count of individual children dropping out."
            )

    _show_trend(
        country_records,
        selected_country,
        trend_choice,
        selected_codes,
    )

with st.container(border=True):
    st.header("Excluded, unverified, or not gap-ranked")
    st.caption(
        "This separate list explains why estimates do not appear in the gap ranking. "
        "A dash means no usable numeric value; it never means 0%."
    )
    excluded_rows = build_excluded_rows(
        country_records,
        selected_country,
        selected_year,
        target_pct,
    )
    excluded_frame = pd.DataFrame(
        [
            {
                "Indicator": row["indicator"],
                "Category": row["category"],
                "Status": row["status"],
                "Coverage": _format_coverage(row["coverage_pct"]),
                "Reason / ranking rule": row["reason"],
                "Comparability flag": row["comparability_note"],
            }
            for row in excluded_rows
        ]
    )
    _show_readable_table(excluded_frame)
