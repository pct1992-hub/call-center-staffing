-- Step 2. Create the tables for the counts, as pulled from NYC Open Data.
-- Author: Peter Thompson
-- Run inside call_staffing.
-- There is no DROP here on purpose. If the tables exist, this stops with an error.

CREATE SCHEMA raw;
CREATE SCHEMA clean;

-- One line per date and half hour. distinct_seconds is how many different seconds
-- had at least one inquiry, which helps separate calls from inquiries.
CREATE TABLE raw.half_hour_counts (
    call_date               date    NOT NULL,
    half_hour               time    NOT NULL,
    inquiries               integer NOT NULL CHECK (inquiries > 0),
    distinct_seconds        integer NOT NULL,
    most_in_one_second      integer NOT NULL,
    in_seconds_with_10_plus integer NOT NULL,
    PRIMARY KEY (call_date, half_hour)
);

CREATE TABLE raw.daily_topic_counts (
    call_date date    NOT NULL,
    topic     text    NOT NULL,
    inquiries integer NOT NULL CHECK (inquiries > 0),
    PRIMARY KEY (call_date, topic)
);

CREATE TABLE raw.minute_counts (
    year      integer NOT NULL,
    hour      integer NOT NULL,
    minute    integer NOT NULL,
    inquiries integer NOT NULL,
    PRIMARY KEY (year, hour, minute)
);

-- Every single second since 2022 with 10 or more inquiries.
CREATE TABLE raw.busy_seconds (
    call_time       timestamp PRIMARY KEY,
    inquiries       integer NOT NULL,
    topics          integer NOT NULL,
    top_topic_count integer NOT NULL
);

-- Internal "Hidden service" rows by month, from 2019 on.
CREATE TABLE raw.hidden_topics (
    month     timestamp NOT NULL,
    topic     text      NOT NULL,
    inquiries integer   NOT NULL,
    PRIMARY KEY (month, topic)
);

-- Every row from five ordinary Wednesdays, used only to test how rows relate to calls.
CREATE TABLE raw.sample_inquiries (
    unique_id bigint PRIMARY KEY,
    call_time timestamp NOT NULL,
    topic     text      NOT NULL
);

CREATE TABLE raw.year_totals (
    year      integer PRIMARY KEY,
    inquiries bigint  NOT NULL,
    days      integer NOT NULL
);

-- Pay totals for the two call center titles. No names were requested or stored.
CREATE TABLE raw.payroll_titles (
    fiscal_year    integer NOT NULL,
    payroll_number integer NOT NULL,
    title          text    NOT NULL,
    status         text    NOT NULL,
    pay_basis      text    NOT NULL,
    base_salary    numeric NOT NULL,
    people         integer NOT NULL,
    regular_hours  numeric NOT NULL,
    regular_paid   numeric NOT NULL,
    overtime_hours numeric NOT NULL,
    overtime_paid  numeric NOT NULL,
    other_paid     numeric NOT NULL
);

-- Published results, typed in from the Mayor's Management Report, 311 chapter.
-- Fiscal years run from July to June.
CREATE TABLE raw.city_results (
    fiscal_year         integer PRIMARY KEY,
    calls_to_311        integer NOT NULL,
    answered_in_30s_pct integer NOT NULL,
    average_wait        interval NOT NULL,
    personnel           integer NOT NULL,
    spending_millions   numeric NOT NULL
);
INSERT INTO raw.city_results VALUES
    (2022, 18231000, 83, '29 seconds', 352, 71.3),
    (2023, 17886000, 85, '17 seconds', 342, 65.3),
    (2024, 17458000, 74, '31 seconds', 376, 61.7),
    (2025, 17377000, 80, '25 seconds', 342, 62.2),
    (2026, 16609000, 75, '43 seconds', 309, 64.2);
