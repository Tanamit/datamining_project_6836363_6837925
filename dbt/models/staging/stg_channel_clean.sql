{{ config(post_hook="alter table {{ this }} add primary key (txn_id)") }}
-- union the two channel-log exports, drop exact duplicates (UNION), fix schema drift
-- (export B calls its columns txn_channel / branch_code), normalise case, impute missing channel
select txn_id,
       coalesce(nullif(upper(trim(channel)), ''), 'UNKNOWN') as channel_name,
       branch_id
from (
    select txn_id, channel, branch_id       from {{ source('raw', 'stg_channel_log_a') }}
    union
    select txn_id, txn_channel, branch_code from {{ source('raw', 'stg_channel_log_b') }}
) u
