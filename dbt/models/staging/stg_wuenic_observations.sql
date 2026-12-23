select
    record_key,
    country_code,
    year,
    indicator_code,
    coverage_pct::numeric as coverage_pct,
    status,
    nullif(btrim(reason), '') as reason,
    source_url,
    downloaded_at,
    raw_payload,
    raw_response_path
from {{ source('k2kali_raw', 'gho_wuenic_observations') }}
