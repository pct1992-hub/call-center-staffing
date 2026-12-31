-- Step 15. The ten busiest days, with their five top topics.
-- Author: Peter Thompson

WITH days AS (
    SELECT call_date, weekday, sum(inquiries) AS inquiries, round(sum(usual_inquiries)) AS usual
    FROM clean.half_hours GROUP BY call_date, weekday ORDER BY inquiries DESC LIMIT 10
), ranked AS (
    SELECT d.call_date, t.topic, t.inquiries,
           row_number() OVER (PARTITION BY d.call_date ORDER BY t.inquiries DESC) AS place
    FROM days d JOIN raw.daily_topic_counts t USING (call_date)
)
SELECT d.call_date, d.weekday, d.inquiries, d.usual,
       string_agg(r.topic || ' (' || r.inquiries || ')', '; ' ORDER BY r.place) AS top_topics
FROM days d JOIN ranked r USING (call_date) WHERE r.place <= 5
GROUP BY d.call_date, d.weekday, d.inquiries, d.usual ORDER BY d.inquiries DESC;
