# WHO GHO WUENIC source contract

## Scope and API discovery

The pipeline uses the public WHO Global Health Observatory OData API at
`https://ghoapi.azureedge.net/api/`. Indicator discovery is restricted to
catalog entries whose names explicitly identify them as WUENIC vaccine
coverage. The live catalog query found the 11 indicators below. The country
record ranges are from a live API audit on 2026-12-23; they are discovery
evidence, not a promise that future API refreshes will have the same coverage.
The API also returns zero values in several series and years (including all
observed Uganda MENGA years); since it exposes no introduction-status field,
the contract treats every zero as unverified unless introduction is confirmed
separately.

| Code | Indicator | Pakistan records | Uganda records |
|---|---|---:|---:|
| `MCV2` | Measles-containing-vaccine second-dose (MCV2), locally recommended age | 2000-2025 | 2000-2025 |
| `PCV3` | Pneumococcal conjugate second or third-dose (PCVc), locally recommended age | 2008-2025 | 2008-2025 |
| `WHS4_129` | Hib3 among 1-year-olds | 2000-2025 | 2000-2025 |
| `WHS4_100` | DTP3 among 1-year-olds | 2000-2025 | 2000-2025 |
| `WHS4_117` | HepB3 among 1-year-olds | 2000-2025 | 2000-2025 |
| `WHS4_544` | Inactivated polio second or third-dose (IPVc), locally recommended age | 2021-2025 | 2021-2025 |
| `WHS4_543` | BCG among 1-year-olds | 2000-2025 | 2000-2025 |
| `WHS8_110` | MCV1 among 1-year-olds | 2000-2025 | 2000-2025 |
| `VACCINECOVERAGE_IPV1` | IPV1 among 1-year-olds | 2015-2025 | 2015-2025 |
| `VACCINECOVERAGE_MENA_C` | Meningococcal A conjugate (MENGA); target group absent from label | No records found | 2016-2025 |
| `VACCINECOVERAGE_DTP1` | DTP1 among 1-year-olds | 2000-2025 | 2000-2025 |

The audit used GHO country codes `PAK` and `UGA`. “No records found” for
Pakistan MENGA means the indicator exists in the global catalog but returned
no country rows in this audit; it is not a zero-coverage estimate. Other GHO
immunization indicators without a WUENIC label are not included, to avoid
mixing potentially different estimate series.

## Comparability and duplicate-dose flags

The common target group is children aged one year. Indicators with a different
or unspecified target group must not be directly compared with that group:

| Indicator(s) | Flag |
|---|---|
| `MCV2` | Uses locally recommended age, unlike `MCV1` among 1-year-olds. Same measles series, different dose and target age. |
| `PCV3` | “Second or third dose” and locally recommended age; dose and target age are not aligned to a fixed-dose, 1-year-old indicator. |
| `WHS4_544` (IPVc) | “Second or third dose” and locally recommended age; do not compare directly with `IPV1` among 1-year-olds. |
| `VACCINECOVERAGE_MENA_C` (MENGA) | Target group is not stated. Do not compare to the 1-year-old group. Its Uganda records are zero, but GHO provides no introduction-status field, so those zeros are unverified and must not be used as numeric coverage or gaps. |
| `VACCINECOVERAGE_DTP1` and `WHS4_100` (DTP3) | Different doses in the same DTP series. Both are 1-year-old estimates, but flag as related dose metrics rather than independent vaccines. |
| `WHS8_110` (MCV1) and `MCV2` | Different doses in the same measles series; MCV2 also has a different target age. |
| `VACCINECOVERAGE_IPV1` and `WHS4_544` (IPVc) | Different/ambiguous doses in the same polio series; IPVc also has a different target age. |

These are metadata flags, not adjustments to the official estimates. The
dashboard must keep target-group, related-dose, and unverified-zero flags
visible beside the affected indicators; do not hide them in a tooltip or
silently convert them to comparable values.

## Dashboard dose and combination rules

- Rank only final-dose indicators: DTP3, MCV2, and IPVc. DTP1, MCV1, and IPV1
  are trend-only first-dose indicators so users can see dose drop-off. Do not
  rank PCV3 as a final dose because the GHO label does not resolve whether it is
  dose 2 or 3. Preserve the comparability flags above even for ranked measures.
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
