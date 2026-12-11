-- Mart: member vs casual behaviour by day.
select
    trip_date,
    rider_type,
    count(*)                                   as trips,
    round(avg(duration_minutes), 2)            as avg_duration_min,
    round(median(duration_minutes), 2)         as median_duration_min,
    round(100.0 * avg(case when is_round_trip then 1 else 0 end), 2) as round_trip_pct
from {{ ref('fact_trips') }}
group by 1, 2
