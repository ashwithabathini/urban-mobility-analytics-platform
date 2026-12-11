-- Singular test: no trip may have a non-positive duration.
select ride_id, duration_minutes
from {{ ref('fact_trips') }}
where duration_minutes <= 0
