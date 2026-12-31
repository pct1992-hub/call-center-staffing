-- Step 12. Average inquiries by half hour and weekday, last 12 full months.
-- Author: Peter Thompson
-- December 1, 2025 to November 30, 2026. Days with a gap from step 6 are left out.

WITH gap_days AS (
    SELECT DISTINCT call_date FROM clean.half_hours
    WHERE usual_inquiries >= 20 AND inquiries < 0.10 * usual_inquiries AND NOT clock_change
)
SELECT to_char(half_hour, 'HH24:MI') AS half_hour,
       round(avg(inquiries) FILTER (WHERE weekday_number = 1), 1) AS mon,
       round(avg(inquiries) FILTER (WHERE weekday_number = 2), 1) AS tue,
       round(avg(inquiries) FILTER (WHERE weekday_number = 3), 1) AS wed,
       round(avg(inquiries) FILTER (WHERE weekday_number = 4), 1) AS thu,
       round(avg(inquiries) FILTER (WHERE weekday_number = 5), 1) AS fri,
       round(avg(inquiries) FILTER (WHERE weekday_number = 6), 1) AS sat,
       round(avg(inquiries) FILTER (WHERE weekday_number = 7), 1) AS sun,
       round(avg(inquiries), 1) AS all_days
FROM clean.half_hours
WHERE call_date BETWEEN '2025-12-01' AND '2026-11-30' AND NOT clock_change
  AND call_date NOT IN (SELECT call_date FROM gap_days)
GROUP BY half_hour ORDER BY half_hour;
