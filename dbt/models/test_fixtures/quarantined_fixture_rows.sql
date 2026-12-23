with assessed as (
    select
        fixtures.*,
        {{ wuenic_quarantine_reason() }} as quarantine_reason
    from {{ ref('bad_wuenic_rows') }} as fixtures
)

select
    fixture_id,
    country_code,
    year,
    indicator_code,
    coverage_pct,
    status,
    reason,
    quarantine_reason
from assessed
where quarantine_reason is not null
