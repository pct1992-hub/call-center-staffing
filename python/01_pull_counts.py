"""
Pull 311 Call Center Inquiry counts from NYC Open Data, one month at a time.

Author: Peter Thompson
Source: https://data.cityofnewyork.us/d/wewp-mm3p (Office of Technology and Innovation)

The city's server does the adding, so this never downloads the individual rows.
It saves two sets of counts in data/raw:

  half_hour_counts.csv    one line per date and half hour
  daily_topic_counts.csv  one line per date and topic
  topics.csv              each topic, its description, and its total

Every month is checked against a separate row count from the same source.
Finished months are kept in data/raw/months, so a stopped run picks up where it left off.

Usage: py python/01_pull_counts.py
"""
import csv
import datetime as dt
import pathlib
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

URL = "https://data.cityofnewyork.us/resource/wewp-mm3p.json"
START = dt.date(2022, 1, 1)
END = dt.date(2026, 12, 29)      # last date in the file on December 30, 2026, not included because it is partial
WORKERS = 4                      # keep this low, to be polite to a free public service
PAGE = 50000

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MONTHS = RAW / "months"

HALF_HOUR_FIELDS = ["call_date", "half_hour", "inquiries", "distinct_seconds",
                    "most_in_one_second", "in_seconds_with_10_plus"]
TOPIC_FIELDS = ["call_date", "topic", "inquiries"]


def ask(soql):
    for attempt in range(5):
        try:
            r = requests.get(URL, params={"$query": soql}, timeout=300)
            if r.status_code == 200:
                return r.json()
            problem = f"{r.status_code} {r.text[:300]}"
            if r.status_code == 400:
                break
        except requests.RequestException as e:
            problem = str(e)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Request failed: {problem}\n{soql}")


def month_starts():
    d = START
    while d < END:
        nxt = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        yield d, min(nxt, END)
        d = nxt


def where(a, b):
    return f"where date >= '{a}T00:00:00' and date < '{b}T00:00:00'"


def write(path, fields, rows):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields)
        w.writerows(rows)
    tmp.replace(path)


def pull_month(span):
    a, b = span
    hh_file = MONTHS / f"half_hour_{a:%Y_%m}.csv"
    tp_file = MONTHS / f"topic_{a:%Y_%m}.csv"
    if hh_file.exists() and tp_file.exists():
        return f"{a:%Y-%m} already done"

    expected = int(ask(f"select count(*) as c {where(a, b)}")[0]["c"])

    # First count the rows in each second, then add the seconds up to half hours.
    hh = ask(
        f"select date_time as ts, count(*) as k {where(a, b)} group by ts "
        "|> select date_trunc_ymd(ts) as d, date_extract_hh(ts) as h, date_extract_mm(ts) >= 30 as late, "
        "sum(k) as total, count(*) as secs, max(k) as mx, sum(case(k >= 10, k, true, 0)) as big "
        f"group by d, h, late order by d, h, late limit {PAGE}")
    hh_rows = [(r["d"][:10], f"{int(r['h']):02d}:{'30' if r['late'] else '00'}",
                int(r["total"]), int(r["secs"]), int(r["mx"]), int(r["big"])) for r in hh]

    tp = ask(f"select date as d, inquiry_name as t, count(*) as total {where(a, b)} "
             f"group by d, t order by d, t limit {PAGE}")
    tp_rows = [(r["d"][:10], r.get("t", ""), int(r["total"])) for r in tp]

    for name, rows, col in (("half hour", hh_rows, 2), ("topic", tp_rows, 2)):
        got = sum(r[col] for r in rows)
        if got != expected or len(rows) >= PAGE:
            raise RuntimeError(f"{a:%Y-%m} {name}: got {got:,}, expected {expected:,}, {len(rows):,} lines")

    write(hh_file, HALF_HOUR_FIELDS, hh_rows)
    write(tp_file, TOPIC_FIELDS, tp_rows)
    return f"{a:%Y-%m} {expected:>9,} inquiries, {len(hh_rows):,} half hours, {len(tp_rows):,} topic lines"


def combine(prefix, fields, out):
    lines = 0
    with open(out, "w", newline="", encoding="utf-8") as f:
        f.write(",".join(fields) + "\n")
        for p in sorted(MONTHS.glob(f"{prefix}_*.csv")):
            with open(p, encoding="utf-8") as g:
                next(g)
                for line in g:
                    f.write(line)
                    lines += 1
    print(f"{out.name}: {lines:,} lines")


def pull_topics():
    rows = ask(f"select inquiry_name as t, max(brief_description) as b, count(*) as total {where(START, END)} "
               f"group by t order by total desc limit {PAGE}")
    write(RAW / "topics.csv", ["topic", "description", "inquiries"],
          [(r.get("t", ""), r.get("b", ""), int(r["total"])) for r in rows])
    print(f"topics.csv: {len(rows):,} topics, {sum(int(r['total']) for r in rows):,} inquiries")


if __name__ == "__main__":
    MONTHS.mkdir(parents=True, exist_ok=True)
    began = time.time()
    failed = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        for job in [pool.submit(pull_month, s) for s in month_starts()]:
            try:
                print(job.result(), flush=True)
            except Exception as e:
                failed += 1
                print("FAILED", e, flush=True)
    if failed:
        sys.exit(f"{failed} months failed. Run the script again to retry them.")
    combine("half_hour", HALF_HOUR_FIELDS, RAW / "half_hour_counts.csv")
    combine("topic", TOPIC_FIELDS, RAW / "daily_topic_counts.csv")
    pull_topics()
    print(f"Finished in {time.time() - began:.0f} seconds")
