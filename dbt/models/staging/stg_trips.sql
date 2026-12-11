-- Silver: clean + type the bronze landing table.
-- Cleaning rules (documented, testable):
--   * drop rows with missing ride_id / timestamps / stations
--   * drop non-positive or >24h durations (docking errors / lost bikes)
--   * normalise rider type casing
with source as (
    select * from bronze.raw_trips
),
cleaned as (
    select
        ride_id,
        lower(trim(rideable_type))            as rideable_type,
        started_at,
        ended_at,
        start_station_id,
        trim(start_station_name)              as start_station_name,
        end_station_id,
        trim(end_station_name)                as end_station_name,
        start_lat, start_lng, end_lat, end_lng,
        lower(trim(member_casual))            as rider_type,
        epoch(ended_at - started_at) / 60.0   as duration_minutes,
        cast(started_at as date)              as trip_date,
        extract(hour from started_at)         as start_hour
    from source
    where ride_id is not null
      and started_at is not null
      and ended_at is not null
      and start_station_id is not null
      and end_station_id is not null
      and ended_at > started_at
      and epoch(ended_at - started_at) <= 24 * 3600
)
select * from cleaned
