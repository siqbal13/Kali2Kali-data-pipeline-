{% macro wuenic_quarantine_reason() %}
case
    when country_code is null or btrim(country_code) = ''
        then 'country_code is required'
    when country_code not in ('PAK', 'UGA')
        then 'country_code is not in the configured country set'
    when year is null or year < 1900
        then 'year is missing or invalid'
    when indicator_code is null or btrim(indicator_code) = ''
        then 'indicator_code is required'
    when indicator_code not in (
        'MCV2',
        'PCV3',
        'WHS4_129',
        'WHS4_100',
        'WHS4_117',
        'WHS4_544',
        'WHS4_543',
        'WHS8_110',
        'VACCINECOVERAGE_IPV1',
        'VACCINECOVERAGE_MENA_C',
        'VACCINECOVERAGE_DTP1',
        'ROTAC',
        'VACCINECOVERAGE_YFV'
    )
        then 'indicator_code is not in the configured source catalog'
    when status not in (
        'available',
        'missing',
        'not_introduced',
        'unverified_zero',
        'invalid'
    )
        then 'status is not recognized'
    when status = 'invalid'
        then coalesce(
            nullif(btrim(reason), ''),
            'source row was marked invalid without a reason'
        )
    when status = 'available' and coverage_pct is null
        then 'available estimate has no numeric coverage'
    when status = 'available' and (
        coverage_pct < 0 or coverage_pct > 100
    )
        then 'coverage must be a finite percentage from 0 to 100'
    when status <> 'available' and coverage_pct is not null
        then 'non-available status must not carry numeric coverage'
    when source_url is null or btrim(source_url) = ''
        then 'source_url is required'
    when downloaded_at is null
        then 'downloaded_at is required'
    else null
end
{% endmacro %}
