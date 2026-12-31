"""
Pull two small sets of counts that reach outside 2022 onward.

Author: Peter Thompson
Source: NYC Open Data, 311 Call Center Inquiry (wewp-mm3p)

Saves in data/raw:
  year_totals.csv       inquiries by calendar year, 2010 to 2026
  clock_seconds.csv     November 2 to 29, 2026: inquiries by clock time, the busiest 200 seconds of the day

Usage: py python/03_pull_long_history.py
"""
import csv
import pathlib
from concurrent.futures import ThreadPoolExecutor

import requests

URL = "https://data.cityofnewyork.us/resource/wewp-mm3p.json"
RAW = pathlib.Path(__file__).resolve().parents[1] / "data" / "raw"


def ask(soql):
    r = requests.get(URL, params={"$query": soql}, timeout=300)
    r.raise_for_status()
    return r.json()


def year(y):
    stop = f"{y + 1}-01-01" if y < 2026 else "2026-12-29"
    row = ask(f"select count(*) as inquiries, count(distinct date) as days "
              f"where date >= '{y}-01-01T00:00:00' and date < '{stop}T00:00:00'")[0]
    return [y, row["inquiries"], row["days"]]


def clock(_):
    rows = ask("select time, count(*) as inquiries, count(distinct date) as days "
               "where date >= '2026-11-02T00:00:00' and date < '2026-11-30T00:00:00' "
               "group by time order by inquiries desc limit 200")
    return [[r["time"], r["inquiries"], r["days"]] for r in rows]


def save(name, fields, rows):
    with open(RAW / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields)
        w.writerows(rows)
    print(f"{name}: {len(rows)} lines")


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        clock_job = pool.submit(clock, 0)
        save("year_totals.csv", ["year", "inquiries", "days"], list(pool.map(year, range(2010, 2027))))
        save("clock_seconds.csv", ["clock_time", "inquiries", "days"], clock_job.result())
