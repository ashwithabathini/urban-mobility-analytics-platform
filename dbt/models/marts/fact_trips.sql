-- Fact: one row per trip, FKs to dim_station / dim_date / dim_rider_type.
select
    ride_id,
    trip_date,
    start_hour,
    start_station_id,
    end_station_id,
    rider_type,
    rideable_type,
    duration_minutes,
    case when start_station_id = end_station_id then true else false end as is_round_trip
from {{ ref('stg_trips') }}
