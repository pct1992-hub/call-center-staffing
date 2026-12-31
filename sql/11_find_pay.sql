-- Step 11. Pay for the call center titles in the Citywide Payroll Data.
-- Author: Peter Thompson
-- Salaries are for people still active on June 30, the last day of the fiscal year.

SELECT fiscal_year, title, sum(people) AS active_people, min(base_salary) AS lowest,
       (SELECT percentile_disc(0.5) WITHIN GROUP (ORDER BY q.base_salary)
        FROM raw.payroll_titles q CROSS JOIN generate_series(1, q.people)
        WHERE q.status = 'ACTIVE' AND q.fiscal_year = p.fiscal_year AND q.title = p.title) AS median_salary,
       round(sum(base_salary * people) / sum(people)) AS average_salary, max(base_salary) AS highest
FROM raw.payroll_titles p WHERE status = 'ACTIVE' AND payroll_number = 858
GROUP BY fiscal_year, title ORDER BY title DESC, fiscal_year;

-- Hourly rates and paid hours for everyone in the main title, whatever their status.
SELECT fiscal_year, sum(people) AS people_paid, round(sum(regular_hours)) AS regular_hours,
       round(sum(regular_paid) / sum(regular_hours), 2) AS regular_pay_per_hour,
       round(sum(overtime_hours)) AS overtime_hours,
       round(sum(overtime_paid) / nullif(sum(overtime_hours), 0), 2) AS overtime_pay_per_hour,
       round(sum(other_paid) / sum(regular_hours), 2) AS other_pay_per_hour,
       round(sum(regular_hours) / 1820) AS full_time_equivalent
FROM raw.payroll_titles
WHERE title = 'CALL CENTER REPRESENTATIVE' AND payroll_number = 858
GROUP BY fiscal_year ORDER BY fiscal_year;

-- Turnover: how many people in the main title had left by June 30.
SELECT fiscal_year, status, sum(people) AS people
FROM raw.payroll_titles WHERE title = 'CALL CENTER REPRESENTATIVE' AND payroll_number = 858
GROUP BY fiscal_year, status ORDER BY fiscal_year, people DESC;
