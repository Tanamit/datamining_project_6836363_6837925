-- SCD2: every real branch has exactly one current version
select branch_id, count(*) filter (where is_current) as current_versions
from {{ ref('dim_branch') }}
where branch_id > 0
group by branch_id
having count(*) filter (where is_current) <> 1
