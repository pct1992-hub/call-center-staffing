-- Step 18. Does a six-minute call fit the hours the city paid for?
-- Author: Peter Thompson
-- This is arithmetic, not a staffing model. It takes the published average of six minutes per
-- call and the example of 30% of paid time off the phone, and compares the hours needed for
-- the calls in the file with the hours call center representatives were paid for.
-- Over 100% means the representatives in the payroll data could not have handled every call in
-- the file on their own under these assumptions.

WITH calls AS (
    SELECT fiscal_year, sum(inquiries) AS inquiries,
           sum(-1800 * ln(1 - distinct_seconds / 1800.0)) AS separate_calls
    FROM clean.half_hours WHERE fiscal_year BETWEEN 2023 AND 2026 GROUP BY fiscal_year
), paid AS (
    SELECT fiscal_year, sum(regular_hours + overtime_hours) AS paid_hours
    FROM raw.payroll_titles WHERE title = 'CALL CENTER REPRESENTATIVE' AND payroll_number = 858
    GROUP BY fiscal_year
)
SELECT fiscal_year, inquiries, round(separate_calls) AS estimated_calls,
       round(separate_calls * 6 / 60) AS call_hours_at_6_min, round(paid_hours) AS paid_hours,
       round(paid_hours * 0.70) AS phone_hours_at_30_pct_off,
       round(100 * (separate_calls * 6 / 60) / (paid_hours * 0.70)) AS pct_of_phone_hours_used
FROM calls JOIN paid USING (fiscal_year) ORDER BY fiscal_year;
