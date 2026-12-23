select
    record_key,
    country_code,
    year,
    indicator_code,
    coverage_pct,
    status,
    reason,
    source_url,
    downloaded_at,
    raw_response_path
from {{ ref('estimate_reconciliation') }}
where disposition = 'other'
