-- Singular test: mart departures must reconcile exactly to fact row count.
with mart as (select sum(departures) as n from {{ ref('mart_daily_station_demand') }}),
     fact as (select count(*) as n from {{ ref('fact_trips') }})
select * from mart, fact where mart.n <> fact.n
