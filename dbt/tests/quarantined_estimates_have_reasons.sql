select record_key
from {{ ref('quarantined_estimates') }}
where quarantine_reason is null
   or btrim(quarantine_reason) = ''
