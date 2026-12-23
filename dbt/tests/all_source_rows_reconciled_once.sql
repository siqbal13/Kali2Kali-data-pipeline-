with source_rows as (
    select record_key
    from {{ ref('stg_wuenic_observations') }}
),
grouped_rows as (
    select record_key from {{ ref('accepted_estimates') }}
    union all
    select record_key from {{ ref('quarantined_estimates') }}
    union all
    select record_key from {{ ref('other_estimates') }}
),
issues as (
    select
        'group row count differs from source row count' as issue,
        null::text as record_key
    where (select count(*) from grouped_rows)
       <> (select count(*) from source_rows)

    union all

    select
        'source row is missing from groups' as issue,
        source_rows.record_key
    from source_rows
    left join grouped_rows using (record_key)
    where grouped_rows.record_key is null

    union all

    select
        'group row does not exist in source' as issue,
        grouped_rows.record_key
    from grouped_rows
    left join source_rows using (record_key)
    where source_rows.record_key is null

    union all

    select
        'record appears in multiple groups' as issue,
        record_key
    from grouped_rows
    group by record_key
    having count(*) > 1

    union all

    select
        'source record key is duplicated' as issue,
        record_key
    from source_rows
    group by record_key
    having count(*) > 1
)

select issue, record_key
from issues
