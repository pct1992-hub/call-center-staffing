-- Step 3. Load the counts, exactly as pulled.
-- Author: Peter Thompson
-- Run in pgAdmin's PSQL Tool, connected to call_staffing, from the project folder.
-- (\copy is a psql command, so it does not run in the Query Tool.)
-- HEADER match makes PostgreSQL stop if a file's columns differ from the table's.
-- All files load together or not at all. The primary keys stop a second load.

\set ON_ERROR_STOP on
BEGIN;
\copy raw.half_hour_counts FROM 'data/raw/half_hour_counts.csv' WITH (FORMAT csv, HEADER match, ENCODING 'UTF8')
\copy raw.daily_topic_counts FROM 'data/raw/daily_topic_counts.csv' WITH (FORMAT csv, HEADER match, ENCODING 'UTF8')
\copy raw.minute_counts FROM 'data/raw/minute_counts.csv' WITH (FORMAT csv, HEADER match, ENCODING 'UTF8')
\copy raw.busy_seconds FROM 'data/raw/busy_seconds.csv' WITH (FORMAT csv, HEADER match, ENCODING 'UTF8')
\copy raw.hidden_topics FROM 'data/raw/hidden_topics.csv' WITH (FORMAT csv, HEADER match, ENCODING 'UTF8')
\copy raw.sample_inquiries FROM 'data/raw/sample_inquiries.csv' WITH (FORMAT csv, HEADER match, ENCODING 'UTF8')
\copy raw.year_totals FROM 'data/raw/year_totals.csv' WITH (FORMAT csv, HEADER match, ENCODING 'UTF8')
\copy raw.payroll_titles FROM 'data/raw/payroll_titles.csv' WITH (FORMAT csv, HEADER match, ENCODING 'UTF8')
COMMIT;
