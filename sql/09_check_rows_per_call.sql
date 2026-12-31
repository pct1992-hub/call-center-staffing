-- Step 9. Trap 2: one call can leave several rows.
-- Author: Peter Thompson
-- If callers arrive independently, two rows should fall in the same second about as often as
-- they fall one, two, or sixty seconds apart. If one call leaves several rows with the same
-- time stamp, there will be extra pairs in the same second and nowhere else.

WITH per_second AS (
    SELECT call_time::date AS day, call_time, count(*) AS n
    FROM raw.sample_inquiries
    WHERE call_time::time >= '08:00' AND call_time::time < '17:00'
    GROUP BY call_time
), gaps (seconds_apart) AS (VALUES (0), (1), (2), (5), (10), (30), (60))
SELECT a.day,
       sum(a.n * (a.n - 1) / 2) FILTER (WHERE g.seconds_apart = 0)  AS same_second,
       round(sum(a.n * b.n) FILTER (WHERE g.seconds_apart = 1) / 2.0)  AS expected_from_1s,
       round(sum(a.n * b.n) FILTER (WHERE g.seconds_apart = 10) / 2.0) AS expected_from_10s,
       round(sum(a.n * b.n) FILTER (WHERE g.seconds_apart = 60) / 2.0) AS expected_from_60s
FROM per_second a CROSS JOIN gaps g
JOIN per_second b ON b.call_time = a.call_time + g.seconds_apart * interval '1 second' AND b.day = a.day
GROUP BY a.day ORDER BY a.day;

-- Estimate separate calls from the number of different seconds in use. With N calls spread
-- evenly over the 1,800 seconds of a half hour, the expected number of different seconds is
-- 1800 * (1 - exp(-N / 1800)). Solving for N gives the estimate below.
SELECT extract(year FROM call_date)::int AS year, sum(inquiries) AS inquiries,
       round(sum(-1800 * ln(1 - distinct_seconds / 1800.0))) AS estimated_separate_calls,
       round(sum(inquiries) / sum(-1800 * ln(1 - distinct_seconds / 1800.0)), 2) AS inquiries_per_call
FROM clean.half_hours GROUP BY 1 ORDER BY 1;

-- Does the ratio change through the day?
SELECT CASE WHEN half_hour < '07:00' THEN '1. Midnight to 7 a.m.' WHEN half_hour < '12:00' THEN '2. 7 a.m. to noon'
            WHEN half_hour < '17:00' THEN '3. Noon to 5 p.m.' ELSE '4. 5 p.m. to midnight' END AS part_of_day,
       round(sum(inquiries) / sum(-1800 * ln(1 - distinct_seconds / 1800.0)), 2) AS inquiries_per_call
FROM clean.half_hours WHERE call_date >= '2025-01-01' GROUP BY 1 ORDER BY 1;
