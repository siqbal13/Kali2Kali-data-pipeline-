select observations.record_key
from {{ ref('stg_wuenic_observations') }} as observations
inner join {{ ref('accepted_estimates') }} as accepted
    on observations.record_key = accepted.record_key
where observations.status in ('missing', 'not_introduced', 'unverified_zero')
