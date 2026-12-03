{{ config(post_hook="alter table {{ this }} add primary key (channel_key)") }}
select (row_number() over (order by channel_name))::int as channel_key, channel_name
from (select distinct channel_name from {{ ref('stg_channel_clean') }}) c
