-- Date dimension generated from the observed trip range.
with bounds as (
    select min(trip_date) as d0, max(trip_date) as d1 from {{ ref('stg_trips') }}
),
days as (
    select cast(d as date) as date_day
    from bounds, generate_series(d0, d1, interval 1 day) as t(d)
)
select
    date_day,
    extract(year  from date_day) as year,
    extract(month from date_day) as month,
    extract(day   from date_day) as day_of_month,
    extract(dow   from date_day) as day_of_week,   -- 0=Sunday
    case when extract(dow from date_day) in (0, 6) then true else false end as is_weekend
from days
