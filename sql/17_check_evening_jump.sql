-- Step 17. New finding: recorded inquiries jump at 11 p.m.
-- Author: Peter Thompson
-- Calls normally fade through the evening. This compares 11:00 to 11:59 p.m. with 10:00 to
-- 10:59 p.m., and 5:00 to 5:59 p.m. with 4:00 to 4:59 p.m., by quarter. A ratio above 1 at
-- 11 p.m. means more was recorded after 11 than before it.

SELECT to_char(call_date, 'YYYY "Q"Q') AS quarter,
       round(sum(inquiries) FILTER (WHERE extract(hour FROM half_hour) = 23)::numeric
           / sum(inquiries) FILTER (WHERE extract(hour FROM half_hour) = 22), 2) AS eleven_vs_ten_pm,
       round(sum(inquiries) FILTER (WHERE extract(hour FROM half_hour) = 17)::numeric
           / sum(inquiries) FILTER (WHERE extract(hour FROM half_hour) = 16), 2) AS five_vs_four_pm,
       round(100.0 * sum(inquiries) FILTER (WHERE half_hour >= '23:00' OR half_hour < '07:00') / sum(inquiries), 1)
           AS overnight_pct
FROM clean.half_hours GROUP BY 1 ORDER BY 1;
