with assessed as (
    select
        observations.*,
        {{ wuenic_quarantine_reason() }} as quarantine_reason
    from {{ ref('stg_wuenic_observations') }} as observations
)

select
    record_key,
    country_code,
    year,
    indicator_code,
    coverage_pct,
    status,
    reason,
    quarantine_reason,
    source_url,
    downloaded_at,
    raw_response_path,
    raw_payload,
    case
        when quarantine_reason is not null then 'quarantined'
        when status = 'available' then 'accepted'
        else 'other'
    end as disposition
from assessed
