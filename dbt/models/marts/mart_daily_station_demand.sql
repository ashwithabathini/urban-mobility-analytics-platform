-- Mart: daily departures/arrivals per station (rebalancing + forecasting input).
with departures as (
    select trip_date, start_station_id as station_id, count(*) as departures
    from {{ ref('fact_trips') }} group by 1, 2
),
arrivals as (
    select trip_date, end_station_id as station_id, count(*) as arrivals
    from {{ ref('fact_trips') }} group by 1, 2
)
select
    coalesce(d.trip_date, a.trip_date)   as trip_date,
    coalesce(d.station_id, a.station_id) as station_id,
    coalesce(d.departures, 0)            as departures,
    coalesce(a.arrivals, 0)              as arrivals,
    coalesce(a.arrivals, 0) - coalesce(d.departures, 0) as net_flow
from departures d
full outer join arrivals a
  on d.trip_date = a.trip_date and d.station_id = a.station_id
