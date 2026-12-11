-- Singular test: durations are capped at 24h by staging rules.
select ride_id, duration_minutes
from {{ ref('fact_trips') }}
where duration_minutes > 24 * 60
