-- anomaly check on the source: money amounts and balances are never negative
select txn_id from {{ source('raw', 'paysim_raw') }}
where amount < 0 or oldbalanceorg < 0 or newbalanceorig < 0 or oldbalancedest < 0 or newbalancedest < 0
