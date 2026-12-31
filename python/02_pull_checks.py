"""
Pull the small extra tables used to check the 311 counts and to find representative pay.

Author: Peter Thompson
Sources: NYC Open Data, 311 Call Center Inquiry (wewp-mm3p) and Citywide Payroll Data (k397-673e)

Saves in data/raw:
  minute_counts.csv     inquiries by year and minute of the day
  busy_seconds.csv      every single second with 10 or more inquiries, with its most common topic
  hidden_topics.csv     monthly count of "Hidden service" rows, 2019 to 2022
  sample_inquiries.csv  every row from five sample days, to see how often one call becomes several rows
  payroll_titles.csv    pay totals for the two call center titles, by fiscal year. No names are requested.

Usage: py python/02_pull_checks.py
"""
import csv
import pathlib
import time
from concurrent.futures import ThreadPoolExecutor

import requests

BASE = "https://data.cityofnewyork.us/resource/"
CALLS, PAY = "wewp-mm3p", "k397-673e"
RAW = pathlib.Path(__file__).resolve().parents[1] / "data" / "raw"
YEARS = range(2022, 2027)
# The first Wednesday of November in each year: ordinary weekdays, away from holidays and Election Day.
SAMPLE_DAYS = ["2022-11-02", "2023-11-01", "2024-11-06", "2025-11-05", "2026-11-04"]
END = "2026-12-29"


def ask(dataset, soql):
    for attempt in range(5):
        r = requests.get(f"{BASE}{dataset}.json", params={"$query": soql}, timeout=300)
        if r.status_code == 200:
            return r.json()
        if r.status_code == 400:
            break
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"{r.status_code} {r.text[:300]}\n{soql}")


def span(y):
    return f"date >= '{y}-01-01T00:00:00' and date < '{min(f'{y + 1}-01-01', END)}T00:00:00'"


def minutes(y):
    return ask(CALLS, f"select {y} as year, date_extract_hh(date_time) as hour, date_extract_mm(date_time) as minute, "
                      f"count(*) as inquiries where {span(y)} group by hour, minute order by hour, minute limit 5000")


def busy(y):
    big = ask(CALLS, f"select date_time as ts, inquiry_name as topic, count(*) as k where {span(y)} group by ts, topic "
                     "|> select ts, sum(k) as inquiries, count(*) as topics, max(k) as top_topic_count group by ts "
                     "having sum(k) >= 10 order by ts limit 50000")
    return [{"call_time": r["ts"][:19].replace("T", " "), "inquiries": r["inquiries"], "topics": r["topics"],
             "top_topic_count": r["top_topic_count"]} for r in big]


def hidden(y):
    return ask(CALLS, "select date_trunc_ym(date) as month, inquiry_name as topic, count(*) as inquiries "
                      f"where {span(y)} and brief_description like 'Hidden service%' group by month, topic "
                      "order by month, topic limit 5000")


def sample(day):
    rows = ask(CALLS, "select unique_id, date_time, inquiry_name as topic "
                      f"where date = '{day}T00:00:00' order by unique_id limit 50000")
    return [{"unique_id": r["unique_id"], "call_time": r["date_time"][:19].replace("T", " "), "topic": r["topic"]}
            for r in rows]


def payroll(_):
    return ask(PAY, "select fiscal_year, payroll_number, title_description as title, leave_status_as_of_june_30 as status, "
                    "pay_basis, base_salary, count(*) as people, sum(regular_hours) as regular_hours, "
                    "sum(regular_gross_paid) as regular_paid, sum(ot_hours) as overtime_hours, "
                    "sum(total_ot_paid) as overtime_paid, sum(total_other_pay) as other_paid "
                    "where fiscal_year >= 2022 and title_description in "
                    "('CALL CENTER REPRESENTATIVE', 'ASSOCIATE CALL CENTER REPRESENTATIVE-NON-SPVR') "
                    "group by fiscal_year, payroll_number, title, status, pay_basis, base_salary "
                    "order by fiscal_year, title, status, base_salary limit 5000")


JOBS = {
    "minute_counts": (minutes, YEARS, ["year", "hour", "minute", "inquiries"]),
    "busy_seconds": (busy, YEARS, ["call_time", "inquiries", "topics", "top_topic_count"]),
    "hidden_topics": (hidden, range(2019, 2023), ["month", "topic", "inquiries"]),
    "sample_inquiries": (sample, SAMPLE_DAYS, ["unique_id", "call_time", "topic"]),
    "payroll_titles": (payroll, [0], ["fiscal_year", "payroll_number", "title", "status", "pay_basis", "base_salary",
                                      "people", "regular_hours", "regular_paid", "overtime_hours", "overtime_paid",
                                      "other_paid"]),
}

if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        waiting = {name: [pool.submit(f, a) for a in args] for name, (f, args, _) in JOBS.items()}
        for name, jobs in waiting.items():
            rows = [r for j in jobs for r in j.result()]
            with open(RAW / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, JOBS[name][2], lineterminator="\n")
                w.writeheader()
                w.writerows(rows)
            print(f"{name}.csv: {len(rows):,} lines", flush=True)
