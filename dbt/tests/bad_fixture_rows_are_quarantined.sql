select
    fixtures.fixture_id
from {{ ref('bad_wuenic_rows') }} as fixtures
left join {{ ref('quarantined_fixture_rows') }} as quarantined
    on fixtures.fixture_id = quarantined.fixture_id
where quarantined.fixture_id is null
   or quarantined.quarantine_reason is null
   or btrim(quarantined.quarantine_reason) = ''
   or (
       fixtures.fixture_id = 'bad_percentage'
       and quarantined.quarantine_reason
           <> 'coverage must be a finite percentage from 0 to 100'
   )
   or (
       fixtures.fixture_id = 'invalid_without_numeric_value'
       and quarantined.quarantine_reason <> 'coverage value is not numeric'
   )
