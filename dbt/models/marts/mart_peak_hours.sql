-- Mart: demand shape by hour of day and weekend flag.
select
    d.is_weekend,
    f.start_hour,
    count(*) as trips,
    round(avg(f.duration_minutes), 2) as avg_duration_min
from {{ ref('fact_trips') }} f
join {{ ref('dim_date') }} d on f.trip_date = d.date_day
group by 1, 2
