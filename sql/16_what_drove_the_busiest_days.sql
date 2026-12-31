-- Step 16. Which topics rose the most on the ten busiest days?
-- Author: Peter Thompson
-- The largest topics are large every day, so this compares each topic with its average on the
-- same weekday in the four weeks before and the four weeks after.

WITH days AS (
    SELECT call_date, sum(inquiries) AS inquiries FROM clean.half_hours GROUP BY call_date
    ORDER BY inquiries DESC LIMIT 10
), topic_change AS (
    SELECT d.call_date, d.inquiries AS day_total, t.topic, t.inquiries,
           (SELECT coalesce(sum(o.inquiries), 0) / 8.0 FROM raw.daily_topic_counts o
            WHERE o.topic = t.topic AND o.call_date <> d.call_date
              AND o.call_date IN (d.call_date - 28, d.call_date - 21, d.call_date - 14, d.call_date - 7,
                                  d.call_date + 7, d.call_date + 14, d.call_date + 21, d.call_date + 28)) AS usual
    FROM days d JOIN raw.daily_topic_counts t USING (call_date) WHERE t.inquiries >= 40
), ranked AS (
    SELECT *, row_number() OVER (PARTITION BY call_date ORDER BY inquiries - usual DESC) AS place FROM topic_change
)
SELECT call_date, day_total,
       string_agg(topic || ' (' || inquiries || ' vs ' || round(usual) || ')', '; ' ORDER BY place) AS largest_increases
FROM ranked WHERE place <= 5 GROUP BY call_date, day_total ORDER BY day_total DESC;

-- The days furthest above their usual level, which may differ from the ten busiest.
SELECT call_date, weekday, sum(inquiries) AS inquiries, round(sum(usual_inquiries)) AS usual,
       round(100 * sum(inquiries) / sum(usual_inquiries)::numeric - 100) AS pct_above_usual,
       (SELECT string_agg(topic || ' (' || n || ')', '; ' ORDER BY n DESC) FROM (
            SELECT topic, inquiries AS n FROM raw.daily_topic_counts t WHERE t.call_date = h.call_date
            ORDER BY inquiries DESC LIMIT 3) x) AS top_topics
FROM clean.half_hours h GROUP BY call_date, weekday
ORDER BY sum(inquiries) / sum(usual_inquiries) DESC LIMIT 12;
