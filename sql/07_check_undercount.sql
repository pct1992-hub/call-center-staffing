-- Step 7. Traps 1, 3, and 9: the undercount, the headline total, and the long-term decline.
-- Author: Peter Thompson

-- The file against the city's headline total, by fiscal year. The two measure different things.
SELECT c.fiscal_year, c.calls_to_311, sum(h.inquiries) AS inquiries_in_file,
       round(100.0 * sum(h.inquiries) / c.calls_to_311, 1) AS file_as_pct_of_calls,
       c.answered_in_30s_pct, c.personnel, count(DISTINCT h.call_date) AS days_loaded
FROM raw.city_results c JOIN clean.half_hours h USING (fiscal_year)
GROUP BY c.fiscal_year, c.calls_to_311, c.answered_in_30s_pct, c.personnel
ORDER BY c.fiscal_year;

-- The city says severe weather brought 161,000 more Tier 1 calls in January to March 2026
-- than a year before. Does the file show that?
SELECT to_char(call_date, 'Mon') AS month,
       sum(inquiries) FILTER (WHERE extract(year FROM call_date) = 2025) AS year_2025,
       sum(inquiries) FILTER (WHERE extract(year FROM call_date) = 2026) AS year_2026,
       sum(inquiries) FILTER (WHERE extract(year FROM call_date) = 2026)
     - sum(inquiries) FILTER (WHERE extract(year FROM call_date) = 2025) AS change
FROM clean.half_hours
WHERE extract(month FROM call_date) <= 3 AND extract(year FROM call_date) IN (2025, 2026)
GROUP BY GROUPING SETS ((extract(month FROM call_date), to_char(call_date, 'Mon')), ())
ORDER BY extract(month FROM call_date) NULLS LAST;

-- Inquiries by calendar year since 2010.
SELECT year, inquiries, days, round(inquiries::numeric / days) AS per_day,
       round(100.0 * (inquiries::numeric / days) / lag(inquiries::numeric / days) OVER (ORDER BY year) - 100, 1) AS change_pct
FROM raw.year_totals ORDER BY year;
