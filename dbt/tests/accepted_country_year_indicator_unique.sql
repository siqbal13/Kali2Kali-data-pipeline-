select
    country_code,
    year,
    indicator_code,
    count(*) as row_count
from {{ ref('accepted_estimates') }}
group by country_code, year, indicator_code
having count(*) > 1
