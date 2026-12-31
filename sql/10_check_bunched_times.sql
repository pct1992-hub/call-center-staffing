-- Step 10. Trap 5: bunched times.
-- Author: Peter Thompson

-- Single seconds with 10 or more rows, by year. top_topic_count of 1 means every row in that
-- second has a different topic, which fits one contact logged under many topics.
SELECT extract(year FROM call_time)::int AS year, count(*) AS busy_seconds, sum(inquiries) AS rows_in_them,
       max(inquiries) AS most_in_one_second, max(top_topic_count) AS most_with_same_topic,
       round(100.0 * sum(inquiries) / (SELECT sum(h.inquiries) FROM clean.half_hours h
             WHERE extract(year FROM h.call_date) = extract(year FROM b.call_time)), 3) AS pct_of_year
FROM raw.busy_seconds b GROUP BY extract(year FROM call_time) ORDER BY 1;

-- Minutes of the day that stand out from the 15 minutes on each side.
WITH m AS (
    SELECT year, hour, minute, inquiries,
           (sum(inquiries) OVER w - inquiries) / (count(*) OVER w - 1.0) AS neighbors
    FROM raw.minute_counts
    WINDOW w AS (PARTITION BY year ORDER BY hour * 60 + minute ROWS BETWEEN 15 PRECEDING AND 15 FOLLOWING)
)
SELECT lpad(hour::text, 2, '0') || ':' || lpad(minute::text, 2, '0') AS clock_minute,
       round(sum(inquiries) FILTER (WHERE year = 2022) / sum(neighbors) FILTER (WHERE year = 2022), 2) AS y2022,
       round(sum(inquiries) FILTER (WHERE year = 2023) / sum(neighbors) FILTER (WHERE year = 2023), 2) AS y2023,
       round(sum(inquiries) FILTER (WHERE year = 2024) / sum(neighbors) FILTER (WHERE year = 2024), 2) AS y2024,
       round(sum(inquiries) FILTER (WHERE year = 2025) / sum(neighbors) FILTER (WHERE year = 2025), 2) AS y2025,
       round(sum(inquiries) FILTER (WHERE year = 2026) / sum(neighbors) FILTER (WHERE year = 2026), 2) AS y2026,
       round(sum(inquiries - neighbors)) AS extra_rows_all_years
FROM m
WHERE (hour, minute) IN ((7, 0), (8, 59), (9, 0), (9, 1), (11, 15), (11, 17), (13, 15), (23, 0))
GROUP BY hour, minute ORDER BY hour, minute;
