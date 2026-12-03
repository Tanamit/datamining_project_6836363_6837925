-- SCD2: two versions of the same branch must never be valid on the same day
select a.branch_id, a.branch_key, b.branch_key as other_key
from {{ ref('dim_branch') }} a
join {{ ref('dim_branch') }} b
  on a.branch_id = b.branch_id and a.branch_key < b.branch_key
 and a.valid_from <= b.valid_to and b.valid_from <= a.valid_to
where a.branch_id > 0
