-- Station dimension: one row per station, latest known name/coords.
with stations as (
    select start_station_id as station_id, start_station_name as station_name,
           start_lat as lat, start_lng as lng, started_at as seen_at
    from {{ ref('stg_trips') }}
    union all
    select end_station_id, end_station_name, end_lat, end_lng, ended_at
    from {{ ref('stg_trips') }}
),
ranked as (
    select *,
           row_number() over (partition by station_id order by seen_at desc) as rn
    from stations
    where station_id is not null
)
select station_id, station_name, lat, lng
from ranked where rn = 1
