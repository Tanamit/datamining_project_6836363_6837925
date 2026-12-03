{{ config(post_hook="alter table {{ this }} add primary key (time_key)") }}
-- one row per PaySim step (= one hour). ASSUMPTION: step 1 = 2025-12-01 00:00
select t.step as time_key,
       t.step,
       t.ts,
       t.ts::date as date,
       ((t.step - 1) / 24 + 1) as day_no,
       ((t.step - 1) % 24) as hour_of_day,
       case when ((t.step - 1) % 24) < 6  then 'night'
            when ((t.step - 1) % 24) < 12 then 'morning'
            when ((t.step - 1) % 24) < 18 then 'afternoon'
            else 'evening' end as period_of_day,
       date_trunc('week', t.ts)::date as week_start,
       coalesce(c.is_holiday, false) as is_holiday,
       c.holiday_name,
       coalesce(c.is_weekend, false) as is_weekend,
       coalesce(c.is_payday, false) as is_payday
from (select s as step, timestamp '2025-12-01' + (s - 1) * interval '1 hour' as ts
      from generate_series(1, (select max(step) from {{ source('raw', 'paysim_raw') }})) s) t
left join {{ source('raw', 'stg_holiday_calendar') }} c on c.date = t.ts::date
