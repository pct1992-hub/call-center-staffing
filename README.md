# How Many People Should Answer the Phone?

**Call Center Staffing and Labor Budget**

By Peter Thompson

> **Work in progress: final results due after February 7, 2027.** The forecast was saved on December 30, 2026. Once its four weeks end, it will be compared with the actual counts.

**[Open the Staffing and Budget Planner](https://pct1992-call-center-staffing.streamlit.app)** to change the assumptions and see the new schedule and cost. If you see a sleep message, click the button to wake the app and wait about a minute.

This project uses New York City's public 311 call data to forecast calls by the half hour, work out how many people are needed to answer 80% of them within 30 seconds, build the lowest-cost shifts, and turn the result into a yearly budget.

![People Needed at Work by Half Hour and Weekday](outputs/chart_heatmap.png)

## Main Findings

- **A call center with this call pattern would need 262 people on the schedule for January 11 to February 7, 2027, and 272 positions over a full year.** The year would cost about $19.7 million, or $6.76 a call.
- **When people work matters as much as how many there are.** With the same 262 people, three fixed shifts would answer 63% of calls in time instead of 95%.
- **The schedule holds up in most weeks.** Tested against 100 weeks of past forecast errors, it met the target in 93. The worst weeks came with or just after winter storms, and in early September.
- **Better service costs more with each step.** Going from 80% to 90% adds about $0.87 million a year.
- **Call length matters most.** One more minute per call adds about $3.1 million a year.

These results assume six-minute calls, 30% of paid time off the phone, benefits at 50% of pay, and overtime at 1.5 times pay. Six minutes is a published city average. The rest are examples, not city figures. This is an independent project. NYC 311 did not review it, and the results do not show how 311 is staffed or how well it is run.

## See the Results

- **App:** [Staffing and Budget Planner](https://pct1992-call-center-staffing.streamlit.app). Change the call volume, call length, service target, or pay, and download the plan in Excel.
- **Dashboard:** [Call Demand Watch](https://public.tableau.com/app/profile/peter.thompson3425/viz/CallDemandWatch/WhenPeopleCall) on Tableau Public shows when people call, what drives surges, and how the forecast compares with actual counts. The file is `dashboard/call_demand_watch.twbx`.
- **Report:** [PDF](report/report.pdf) or HTML (`report/report.html`, download it to open it).
- **One-page summary:** [PDF](report/summary.pdf).

## What Is in Each Folder

| Folder | What It Holds |
| --- | --- |
| sql | PostgreSQL steps, numbered in order: load, check, clean, and find patterns |
| python | Python steps, numbered in order: get the counts, forecast, staff, budget, and test |
| app | The Streamlit app, its calculations, and the saved forecast it loads |
| forecasts | The dated forecast, saved before the period starts and never edited |
| data/processed | Results by half hour, and the dashboard's files |
| outputs | Result tables and charts |
| report | The Quarto report and one-page summary, in HTML and PDF |
| dashboard | The Tableau workbook |
| tests | Tests for the forecast, the staffing formulas, the shifts, the budget, and the app |

## How It Works

1. **Forecast.** Two methods are averaged: Holt-Winters daily totals with holiday effects, and LightGBM, a machine learning model. On 12 four-week periods in 2026, the average error was 11.9% by half hour and 7.6% by day.
2. **Calls.** Inquiries are divided by 1.25, because one call can cover more than one topic.
3. **People.** Erlang C, a standard formula for waiting lines, gives the people needed on the phone. That number is divided by 70% to allow for time off the phone.
4. **Shifts.** A solver finds the fewest paid hours that cover every half hour with eight-hour shifts and two days off in a row.
5. **Budget.** Each month of 2026 is staffed the same way, and overtime covers the busier months.
6. **Stress test.** The schedule is simulated call by call against 100 weeks of past forecast errors.

## How to Run It

**The app only.** You need Python 3.12 or later.

```
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

**The whole project.** You also need PostgreSQL and Quarto.

```
pip install -r requirements-analysis.txt
python python/01_pull_counts.py
python python/02_pull_checks.py
python python/03_pull_long_history.py
python python/06_pull_topics_and_weather.py
```

Next, run the SQL files in order. Run step 01 while connected to the `postgres` database and the rest while connected to `call_staffing`. Then run the Python steps and tests:

```
python python/run_all.py
python python/10_make_charts.py
pytest
quarto render
```

The counts come from the city's data service in small date ranges. The city can revise its data, so a new download may not match these results exactly.

## Data Sources

- [311 Call Center Inquiry](https://data.cityofnewyork.us/d/wewp-mm3p) and [Citywide Payroll Data](https://data.cityofnewyork.us/d/k397-673e), NYC Open Data.
- [Mayor's Management Report, Fiscal 2026](https://www.nyc.gov/assets/operations/downloads/pdf/mmr2026/311.pdf), for the city's service results.
- [amNY, December 28, 2026](https://www.amny.com/news/nyc-311-non-emergency-hotline-service-request/), for the six-minute average call.
- Menne and others (2012), Global Historical Climatology Network Daily, Version 3, NOAA, [doi:10.7289/V5D21VHZ](https://doi.org/10.7289/V5D21VHZ), for Central Park weather.

## Limitations

- The public file misses some calls. The size of the gap is unknown, so real volume and staffing would be higher.
- The file has no call lengths, wait times, or hang-ups.
- Every representative is treated the same, and work rules are simplified.
- Storms and news can't be forecast weeks ahead.
- The budget covers representatives only. It leaves out supervisors, hiring, training, phones, and space.
- Late-night inquiries have risen since late 2023 for reasons the data doesn't explain, so night staffing is less certain.
