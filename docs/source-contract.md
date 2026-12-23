# WHO GHO WUENIC source contract

## Scope and API discovery

The pipeline uses the public WHO Global Health Observatory OData API at
[`https://ghoapi.azureedge.net/api/`](https://ghoapi.azureedge.net/api/).
The [WHO WUENIC documentation](https://www.who.int/teams/immunization-vaccines-and-biologicals/Immunization-data-and-decision-making/global-monitoring/immunization-coverage/who-unicef-estimates-of-national-immunization-coverage)
lists the vaccine antigen series below. The table compares every listed series
with the live GHO Indicator catalog and country records for Pakistan (`PAK`)
and Uganda (`UGA`). GHO catalog titles do not always include the WUENIC label;
the official WHO documentation establishes those series' WUENIC attribution.
The GHO `ROTAC` endpoint is included as RotaC (dose 2 or 3 by national
schedule), and `VACCINECOVERAGE_YFV` is included for Uganda and ranked as a
single-dose vaccine. RCV1 and HepBB are excluded because no corresponding
national vaccine-coverage endpoint was found in the GHO catalog; their absence
is not interpreted as zero coverage.

The country record ranges below are from a live API audit on 2026-12-23; they
are discovery evidence, not a promise that future API refreshes will have the
same coverage. The API also returns zero values in several series and years.
Because it exposes no introduction-status field, all zeros remain unverified
unless introduction is confirmed separately; they are never treated as 0%
coverage in the ranking.

| WHO antigen/dose | GHO indicator code | Decision and reason | Pakistan records | Uganda records |
|---|---|---|---:|---:|
| BCG | `WHS4_543` | Included; trend/detail only | 2000–2025 | 2000–2025 |
| DTP1 | `VACCINECOVERAGE_DTP1` | Included; first-dose trend only | 2000–2025 | 2000–2025 |
| DTP3 | `WHS4_100` | Included; final dose; pentavalent group counted once | 2000–2025 | 2000–2025 |
| IPV1 | `VACCINECOVERAGE_IPV1` | Included; first-dose trend only | 2015–2025 | 2015–2025 |
| IPVc | `WHS4_544` | Included; final dose, local schedule flag retained | 2021–2025 | 2021–2025 |
| MCV1 | `WHS8_110` | Included; first-dose trend only | 2000–2025 | 2000–2025 |
| MCV2 | `MCV2` | Included; final dose, local recommended-age flag retained | 2000–2025 | 2000–2025 |
| RCV1 | None found | Excluded; no corresponding GHO national coverage endpoint; not a zero | No endpoint | No endpoint |
| HepB3 | `WHS4_117` | Included; pentavalent component, not separately gap-ranked after introduction | 2000–2025 | 2000–2025 |
| HepBB | None found | Excluded; no corresponding GHO national coverage endpoint; not a zero | No endpoint | No endpoint |
| Hib3 | `WHS4_129` | Included; pentavalent component, not separately gap-ranked after introduction | 2000–2025 | 2000–2025 |
| PCVc | `PCV3` | Included; final dose, second/third-dose comparability flag retained | 2008–2025 | 2008–2025 |
| RotaC | `ROTAC` | Included; final dose, second/third-dose schedule flag retained | 2006–2025 | 2006–2025 |
| YFV | `VACCINECOVERAGE_YFV` | Included; single-dose ranking where usable; GHO has no introduction status | No records | 2000–2025 |
| MengA | `VACCINECOVERAGE_MENA_C` | Included; target group absent from API label; zeros unverified | No records | 2016–2025 |

GHO endpoint links: [`ROTAC`](https://ghoapi.azureedge.net/api/ROTAC),
[`VACCINECOVERAGE_YFV`](https://ghoapi.azureedge.net/api/VACCINECOVERAGE_YFV),
and [`Indicator`](https://ghoapi.azureedge.net/api/Indicator). YFV has 26
Uganda rows; values are 0 for 2000–2021, then 4%, 39%, 65%, and 69% for
2022–2025. The 22 zeros are unverified and carry no numeric coverage. Uganda
MengA rows are also zero and unverified. Pakistan has no YFV or MengA rows.

## Comparability and duplicate-dose flags

The common target group is children aged one year. Indicators with a different
or unspecified target group must not be directly compared with that group:

| Indicator(s) | Flag |
|---|---|
| `MCV2` | Uses locally recommended age, unlike `MCV1` among 1-year-olds. Same measles series, different dose and target age. |
| `PCV3` | “Second or third dose” and locally recommended age; dose and target age are not aligned to a fixed-dose, 1-year-old indicator. |
| `WHS4_544` (IPVc) | “Second or third dose” and locally recommended age; do not compare directly with `IPV1` among 1-year-olds. |
| `ROTAC` (RotaC) | WHO confirms it is WUENIC; the completed dose is dose 2 or 3 depending on national schedule, so it is not a fixed-dose comparison across countries. |
| `VACCINECOVERAGE_YFV` (YFV) | WHO lists YFV for at-risk countries where vaccination is recommended. It is a single-dose vaccine; the GHO API has no introduction-status field, so its Uganda zeros are unverified and excluded from numeric comparisons. Pakistan has no source rows. |
| `VACCINECOVERAGE_MENA_C` (MENGA) | Target group is not stated. Do not compare to the 1-year-old group. Its Uganda records are zero, but GHO provides no introduction-status field, so those zeros are unverified and must not be used as numeric coverage or gaps. |
| `VACCINECOVERAGE_DTP1` and `WHS4_100` (DTP3) | Different doses in the same DTP series. Both are 1-year-old estimates, but flag as related dose metrics rather than independent vaccines. |
| `WHS8_110` (MCV1) and `MCV2` | Different doses in the same measles series; MCV2 also has a different target age. |
| `VACCINECOVERAGE_IPV1` and `WHS4_544` (IPVc) | Different/ambiguous doses in the same polio series; IPVc also has a different target age. |

These are metadata flags, not adjustments to the official estimates. The
dashboard must keep target-group, related-dose, and unverified-zero flags
visible beside the affected indicators; do not hide them in a tooltip or
silently convert them to comparable values.

## Dashboard dose and combination rules

- Rank DTP3, MCV2, IPVc, PCVc (PCV3), and RotaC (ROTAC) as completed-series
  indicators, and rank YFV as a single-dose indicator where a usable estimate
  exists. PCV3's “second or third dose” and locally recommended-age
  comparability flag remains visible when ranked, as does IPVc's flag. RotaC is
  dose 2 or 3 depending on national schedule, as WHO's WUENIC documentation
  specifies. Missing and not-introduced values never rank as 0%; zero values
  without introduction evidence remain unverified and non-numeric. DTP1, MCV1,
  and IPV1 remain trend-only first-dose indicators so users can see dose
  drop-off.
- WHO describes the pentavalent vaccine as DTP-Hib-HepB and says it protects
  against diphtheria, tetanus, pertussis, Hib, and hepatitis B in one injection
  ([WHO, Tetanus](https://www.who.int/teams/immunization-vaccines-and-biologicals/diseases/tetanus)).
  Pakistan's schedule and introduction information are published by
  [WHO EMRO's Pakistan EPI page](https://www.emro.who.int/pak/programmes/expanded-programme-immunization.html)
  and the [Federal Directorate of Immunization](https://www.epi.gov.pk/immunization-schedule/);
  the FDI's [Hepatitis-B page](https://www.epi.gov.pk/vaccine-preventable-diseases/hepatitis-b/)
  describes the three-dose schedule and replacement of the previous DPT/HepB
  regimen. Uganda's [Ministry of Health routine schedule](https://health.go.ug/download/routine-immunization-schedule)
  and the Uganda Public Health Fellowship Program's
  [policy brief](https://uniph.go.ug/policy-brief-the-hepatitis-b-vaccine-birth-dose-should-be-part-of-ugandas-routine-immunization-schedule/)
  document pentavalent use; the brief states that HepB is given as part of the
  pentavalent vaccine and that Uganda introduced it in 2002.
- For Pakistan from 2009 and Uganda from 2002, treat DTP3, HepB3, and Hib3 as
  one pentavalent-dose group in the gap ranking, not three separate gaps. Use
  DTP3 as the group's single rank value and display the group as
  “Pentavalent (DTP3/HepB3/Hib3)”. Do not average or otherwise synthesize the
  three estimates; retain their individual source estimates for trend/detail
  views. Before each country's documented introduction year, do not apply this
  combination grouping.
- If the canonical DTP3 value is missing, not introduced, or an unverified
  zero, the pentavalent group has no numeric gap for that country-year; do not
  substitute another component or rank a zero. Keep the missing/status flags
  visible.

The country-specific year cutoffs are based on the Pakistan EPI sources above
(Hib introduction in 2009 and the replacement DPT/HepB regimen) and the Uganda
policy brief (pentavalent introduction in 2002). Reconfirm them if a later
official schedule establishes a different effective year.

## Normalized record

Each observation represents one country, calendar year, and indicator. Preserve
the original API payload separately from normalized values. The normalized
record carries:

- `country_code` (`PAK` or `UGA`)
- `year`
- `indicator_code`
- `coverage_pct` (0-100 numeric only when the value is usable)
- `status`: `available`, `missing`, `not_introduced`, `unverified_zero`, or
  `invalid`
- `reason` for invalid rows or zero values needing introduction evidence
- `source_url`
- `downloaded_at` as a timezone-aware timestamp for the local retrieval (not
  the API row's `Date`)

An absent/blank estimate is `missing`, never numeric zero. A zero is usable only
when vaccine introduction is independently confirmed; otherwise mark it
`unverified_zero` with no numeric coverage. A confirmed not-introduced vaccine
is `not_introduced` with no numeric coverage. Percentages outside 0-100,
non-finite values, nonnumeric values, and conflicts with a confirmed
not-introduced status are `invalid` and retain a quarantine reason.

For the later dashboard, the top-five gap view is constrained to one year per
country, defaulting independently to that country's latest year with eligible
estimates. Show the selected year next to each country. The 90% target remains
configurable; missing, not-introduced, and unverified-zero records cannot rank
as gaps.
