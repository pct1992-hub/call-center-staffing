-- Step 8. Trap 4: rows that are not customer calls.
-- Author: Peter Thompson

-- Internal "Hidden service for activity coding" rows, by month from January 2019 on.
SELECT to_char(month, 'YYYY-MM') AS month, sum(inquiries) AS hidden_rows,
       sum(inquiries) FILTER (WHERE topic = 'Division Transfer') AS division_transfers
FROM raw.hidden_topics GROUP BY month ORDER BY month;

-- Topics since 2022 whose names look like tests, transfers, or internal codes.
SELECT topic, sum(inquiries) AS inquiries,
       CASE WHEN topic ~ '^[A-Z]{3,5} Test$' OR topic = 'Bagel' THEN 'Looks like a test entry'
            ELSE 'Real customer topic' END AS reading
FROM raw.daily_topic_counts
WHERE topic ~* '\mtests?\M|transfer|hidden|division|jurisdiction|bagel|dropped|hang.?up|wrong number|disconnect'
GROUP BY topic ORDER BY reading, inquiries DESC;
