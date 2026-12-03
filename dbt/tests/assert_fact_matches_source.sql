-- reconciliation: every PaySim row must land in the fact exactly once (returns a row = failure)
select s.n as source_rows, f.n as fact_rows
from (select count(*) n from {{ source('raw', 'paysim_raw') }}) s,
     (select count(*) n from {{ ref('fact_transaction') }}) f
where s.n <> f.n or s.n = 0
