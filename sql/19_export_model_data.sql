-- Step 19. Save one clean line per half hour for the forecast.
-- Author: Peter Thompson
-- Run in pgAdmin's PSQL Tool, connected to call_staffing, from the project folder.
-- in_gap marks the breaks found in step 6 and the hour skipped when clocks go forward. The
-- forecast treats those half hours as missing, never as zero.

CREATE OR REPLACE VIEW clean.model_data AS
SELECT call_date, to_char(half_hour, 'HH24:MI') AS half_hour, weekday_number, inquiries,
       round(usual_inquiries::numeric, 1) AS usual_inquiries,
       (clock_change OR (usual_inquiries >= 20 AND inquiries < 0.10 * usual_inquiries)) AS in_gap
FROM clean.half_hours;

\copy (SELECT * FROM clean.model_data ORDER BY call_date, half_hour) TO 'data/processed/half_hours.csv' WITH (FORMAT csv, HEADER)

SELECT count(*) AS half_hours, count(*) FILTER (WHERE in_gap) AS in_gap, sum(inquiries) AS inquiries FROM clean.model_data;
