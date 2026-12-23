select record_key
from {{ ref('accepted_estimates') }}
where coverage_pct is null
   or coverage_pct < 0
   or coverage_pct > 100
