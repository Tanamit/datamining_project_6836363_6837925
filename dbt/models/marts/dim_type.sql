{{ config(post_hook="alter table {{ this }} add primary key (type_key)") }}
select (row_number() over (order by type))::int as type_key, type as type_name
from (select distinct type from {{ source('raw', 'paysim_raw') }}) t
