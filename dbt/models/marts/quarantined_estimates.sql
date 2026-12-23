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
    raw_payload
from {{ ref('estimate_reconciliation') }}
where disposition = 'quarantined'
