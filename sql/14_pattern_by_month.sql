-- Step 14. Average inquiries per day by month, without gap days.
-- Author: Peter Thompson
-- Daily averages are used because months differ in length. December 2026 covers 28 days.

WITH gap_days AS (
    SELECT DISTINCT call_date FROM clean.half_hours
    WHERE usual_inquiries >= 20 AND inquiries < 0.10 * usual_inquiries AND NOT clock_change
), days AS (
    SELECT call_date, sum(inquiries) AS inquiries FROM clean.half_hours
    WHERE call_date NOT IN (SELECT call_date FROM gap_days) GROUP BY call_date
)
SELECT to_char(min(call_date), 'Mon') AS month,
       round(avg(inquiries) FILTER (WHERE extract(year FROM call_date) = 2022)) AS y2022,
       round(avg(inquiries) FILTER (WHERE extract(year FROM call_date) = 2023)) AS y2023,
       round(avg(inquiries) FILTER (WHERE extract(year FROM call_date) = 2024)) AS y2024,
       round(avg(inquiries) FILTER (WHERE extract(year FROM call_date) = 2025)) AS y2025,
       round(avg(inquiries) FILTER (WHERE extract(year FROM call_date) = 2026)) AS y2026
FROM days GROUP BY extract(month FROM call_date) ORDER BY extract(month FROM call_date);
