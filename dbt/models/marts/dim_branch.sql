{{ config(post_hook=[
    "alter table {{ this }} add primary key (branch_key)",
    "create index on {{ this }} (branch_id, valid_from, valid_to)"]) }}
-- SCD Type 2: one row per version of a branch; branch_key is the surrogate key,
-- branch_key 0 is the UNKNOWN member that catches orphan branch ids
with versions as (
    select branch_id, branch_name,
           initcap(trim(region)) as region,
           tier,
           effective_date as valid_from,
           coalesce(lead(effective_date) over w - 1, date '9999-12-31') as valid_to,
           lead(effective_date) over w is null as is_current
    from {{ source('raw', 'stg_branch_master') }}
    window w as (partition by branch_id order by effective_date)
)
select 0 as branch_key, -1 as branch_id, 'UNKNOWN' as branch_name, 'Unknown' as region,
       'Unknown' as tier, date '1900-01-01' as valid_from, date '9999-12-31' as valid_to, true as is_current
union all
select (row_number() over (order by branch_id, valid_from))::int, branch_id, branch_name, region,
       tier, valid_from, valid_to, is_current
from versions
