-- Step 6. Find days when the file stops for hours. These are breaks in the data, not quiet days.
-- Author: Peter Thompson
-- A half hour counts as a gap when it has under 10% of its usual inquiries and the usual level
-- is at least 20. City holidays do not fall that low, so they are not caught by this rule.

SELECT call_date, weekday, count(*) AS gap_half_hours, min(half_hour) AS first_gap, max(half_hour) AS last_gap,
       sum(inquiries) AS recorded_in_gap, round(sum(usual_inquiries)) AS usual_in_gap
FROM clean.half_hours
WHERE usual_inquiries >= 20 AND inquiries < 0.10 * usual_inquiries AND NOT clock_change
GROUP BY call_date, weekday
ORDER BY call_date;
