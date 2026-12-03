{{ config(
    pre_hook=["set work_mem = '256MB'", "set jit = off"],
    post_hook=[
      "alter table {{ this }} add primary key (txn_id)",
      "alter table {{ this }} add foreign key (time_key) references {{ ref('dim_time') }} (time_key),
                              add foreign key (type_key) references {{ ref('dim_type') }} (type_key),
                              add foreign key (channel_key) references {{ ref('dim_channel') }} (channel_key),
                              add foreign key (branch_key) references {{ ref('dim_branch') }} (branch_key)",
      "analyze {{ this }}"]) }}
-- grain: one row per PaySim transaction; txn_id is a degenerate dimension
select p.txn_id,
       t.time_key,
       dt.type_key,
       dc.channel_key,
       coalesce(b.branch_key, 0) as branch_key,          -- branch version valid on the transaction date
       p.nameorig,
       p.namedest,
       case left(p.namedest, 1) when 'M' then 'MERCHANT' else 'CUSTOMER' end as dest_role,
       p.amount,
       p.oldbalanceorg, p.newbalanceorig, p.oldbalancedest, p.newbalancedest,
       (p.newbalanceorig - p.oldbalanceorg) as orig_delta,
       (p.newbalancedest - p.oldbalancedest) as dest_delta,
       (p.oldbalanceorg > 0 and p.newbalanceorig = 0) as emptied,
       (p.oldbalancedest = 0 and p.newbalancedest = 0) as dest_both_zero,
       (abs(p.oldbalanceorg + case when p.type = 'CASH_IN' then p.amount else -p.amount end
            - p.newbalanceorig) <= 0.01) as balance_consistent,
       p.isflaggedfraud::smallint as is_flagged_fraud,
       p.isfraud::smallint as is_fraud
from {{ source('raw', 'paysim_raw') }} p
join {{ ref('dim_time') }} t on t.time_key = p.step
join {{ ref('dim_type') }} dt on dt.type_name = p.type
left join {{ ref('stg_channel_clean') }} c on c.txn_id = p.txn_id
left join {{ ref('dim_channel') }} dc on dc.channel_name = coalesce(c.channel_name, 'UNKNOWN')
left join {{ ref('dim_branch') }} b on b.branch_id = c.branch_id
                                  and t.date between b.valid_from and b.valid_to
