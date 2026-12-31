-- Step 4. Check the load against the figures in the project brief.
-- Author: Peter Thompson
-- Every row should say t (true) in the "matches" column.

WITH nov AS (
    SELECT * FROM raw.half_hour_counts WHERE call_date BETWEEN '2026-11-02' AND '2026-11-29'
), checks (sort, check_name, brief, loaded) AS (
    SELECT 1, 'Calendar 2023', 4335455, (SELECT sum(inquiries) FROM raw.half_hour_counts WHERE extract(year FROM call_date) = 2023)
    UNION ALL SELECT 2, 'Calendar 2024', 4252834, (SELECT sum(inquiries) FROM raw.half_hour_counts WHERE extract(year FROM call_date) = 2024)
    UNION ALL SELECT 3, 'Calendar 2025', 3809689, (SELECT sum(inquiries) FROM raw.half_hour_counts WHERE extract(year FROM call_date) = 2025)
    UNION ALL SELECT 4, 'November 2 to 29, 2026', 254777, (SELECT sum(inquiries) FROM nov)
    UNION ALL SELECT 5, 'The four Mondays', 50757, (SELECT sum(inquiries) FROM nov WHERE extract(isodow FROM call_date) = 1)
    UNION ALL SELECT 6, 'The four Sundays', 19092, (SELECT sum(inquiries) FROM nov WHERE extract(isodow FROM call_date) = 7)
    UNION ALL SELECT 7, '10:00 to 10:59 a.m.', 22766, (SELECT sum(inquiries) FROM nov WHERE extract(hour FROM half_hour) = 10)
    UNION ALL SELECT 8, '3:00 to 3:59 a.m.', 2319, (SELECT sum(inquiries) FROM nov WHERE extract(hour FROM half_hour) = 3)
)
SELECT check_name, brief, loaded, brief = loaded AS matches FROM checks
UNION ALL
SELECT 'Half-hour total equals topic total', (SELECT sum(inquiries) FROM raw.half_hour_counts),
       (SELECT sum(inquiries) FROM raw.daily_topic_counts),
       (SELECT sum(inquiries) FROM raw.half_hour_counts) = (SELECT sum(inquiries) FROM raw.daily_topic_counts);

-- What was loaded.
SELECT min(call_date) AS first_day, max(call_date) AS last_day, count(DISTINCT call_date) AS days,
       count(*) AS half_hours, sum(inquiries) AS inquiries
FROM raw.half_hour_counts;
