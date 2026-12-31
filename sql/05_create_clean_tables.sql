-- Step 5. Build one clean line for every half hour on the calendar, and flag gaps in the file.
-- Author: Peter Thompson
-- The raw counts have no line when nothing was recorded, so a missing line could be a quiet
-- half hour or a break in the data. This table puts every half hour in place and compares
-- each one with its usual level: the median of the same weekday and half hour in the four
-- weeks before and the four weeks after.

DROP TABLE IF EXISTS clean.half_hours;
CREATE TABLE clean.half_hours AS
WITH grid AS (
    SELECT d::date AS call_date, (time '00:00' + n * interval '30 minutes')::time AS half_hour
    FROM generate_series(date '2022-01-01', date '2026-12-28', interval '1 day') AS d
    CROSS JOIN generate_series(0, 47) AS n
), filled AS (
    SELECT g.call_date, g.half_hour, coalesce(r.inquiries, 0) AS inquiries,
           coalesce(r.distinct_seconds, 0) AS distinct_seconds, r.inquiries IS NULL AS no_rows
    FROM grid g LEFT JOIN raw.half_hour_counts r USING (call_date, half_hour)
), usual AS (
    SELECT f.call_date, f.half_hour,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY o.inquiries) AS usual_inquiries
    FROM filled f
    JOIN filled o ON o.half_hour = f.half_hour AND o.call_date <> f.call_date
                 AND o.call_date IN (f.call_date - 28, f.call_date - 21, f.call_date - 14, f.call_date - 7,
                                     f.call_date + 7, f.call_date + 14, f.call_date + 21, f.call_date + 28)
    GROUP BY f.call_date, f.half_hour
)
SELECT f.call_date, f.half_hour, f.call_date + f.half_hour AS starts_at,
       extract(isodow FROM f.call_date)::int AS weekday_number,
       to_char(f.call_date, 'FMDay') AS weekday,
       CASE WHEN extract(month FROM f.call_date) >= 7 THEN extract(year FROM f.call_date) + 1
            ELSE extract(year FROM f.call_date) END::int AS fiscal_year,
       f.inquiries, f.distinct_seconds, u.usual_inquiries,
       -- The hour that does not exist when clocks go forward (second Sunday of March).
       (extract(month FROM f.call_date) = 3 AND extract(isodow FROM f.call_date) = 7
            AND extract(day FROM f.call_date) BETWEEN 8 AND 14 AND extract(hour FROM f.half_hour) = 2) AS clock_change,
       f.no_rows
FROM filled f JOIN usual u USING (call_date, half_hour);

ALTER TABLE clean.half_hours ADD PRIMARY KEY (call_date, half_hour);

SELECT count(*) AS half_hours, count(*) FILTER (WHERE no_rows) AS with_no_rows,
       count(*) FILTER (WHERE clock_change) AS clock_change_half_hours, sum(inquiries) AS inquiries
FROM clean.half_hours;
