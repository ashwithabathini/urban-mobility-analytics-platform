# Data Quality Report

Generated: 2026-12-10T22:36:12.404876+00:00  
Result: **13/14 checks passed**

| Check | Status | Detail |
|---|---|---|
| bronze_row_count | PASS | 18,293,732 raw trips in bronze |
| freshness_range | PASS | trip start range 2024-08-31 00:01:54.626000 .. 2025-01-31 23:58:14.634000 |
| duplicate_ride_ids | PASS | 0 duplicated ride_id values |
| completeness_ride_id | PASS | 0 nulls (0.0% of rows) |
| completeness_started_at | PASS | 0 nulls (0.0% of rows) |
| completeness_ended_at | PASS | 0 nulls (0.0% of rows) |
| completeness_start_station_id | PASS | 13,027 nulls (0.071% of rows) |
| completeness_end_station_id | PASS | 53,482 nulls (0.292% of rows) |
| completeness_member_casual | PASS | 0 nulls (0.0% of rows) |
| schema_drift | PASS | all expected bronze columns present |
| negative_durations | FAIL | 319 trips end before they start |
| rider_type_domain | PASS | member_casual values: ['casual', 'member'] |
| fact_reconciliation | PASS | fact_trips 18,233,578 rows vs bronze 18,293,732 (99.67% retained after cleaning) |
| fact_station_fk | PASS | 0 fact rows with unmatched start station |
