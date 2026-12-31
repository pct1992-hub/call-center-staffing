"""
Pull two more sets of public counts for the Tableau dashboard.

Author: Peter Thompson
Sources: NYC Open Data, 311 Call Center Inquiry (wewp-mm3p), Office of Technology and Innovation
         NOAA National Centers for Environmental Information, daily summaries, Central Park

  data/raw/topic_group_half_hours.csv   inquiries by date, half hour, and topic group
  data/raw/weather.csv                  daily rain, snow, and high and low temperature

The city's server does the grouping and adding, so no individual rows are downloaded.
The groups come from words in the topic name. The first group that matches wins.

Usage: python python/06_pull_topics_and_weather.py
"""
import importlib
import io
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

pull = importlib.import_module("01_pull_counts")
RAW = pull.RAW
MONTHS = pull.MONTHS

GROUPS = [
    ("Snow and Ice", ["snow", " ice "]),
    ("Heat and Hot Water", ["heat or hot water", "heating"]),
    ("Noise", ["noise"]),
    ("Request Status and General Information", ["request status", "feedback", "directory assistance", "nyc311", " mayor ", "elected officials", "date and time"]),
    ("Parking, Traffic, and Transit", ["parking", "vehicle", "driveway", "traffic", "taxi", "driver", "motor", "camera violation",
                                       "buses", "subway", "congestion", "e-zpass", "pedestrian signal"]),
    ("Trash and Recycling", ["trash", "recycl", "compost", "disposal", "dumping", "freon", "bin reimb", "street cleaning", "litter"]),
    ("Property and Business Taxes", ["tax", "homeowners", "property deed", "department of finance", "lien sale"]),
    ("Housing and Buildings", ["apartment", "housing", "tenant", "building", "elevator", "eviction", "rent ", "nycha", "hpd", "mold", "construction", "electrical"]),
    ("Police, Courts, and Jails", ["police", "precinct", "jail", "arrest", "incarcerat", "summons", "stolen", "harassment", "trespass",
                                   "identity theft", "wellness check", "dangerous location"]),
    ("Water, Streets, and Trees", ["water", "hydrant", "sewer", "catch basin", "flood", "street", "pothole", "sidewalk", "tree", "park ", "power outage", "pole or wire"]),
    ("Benefits and Social Services", ["homeless", "shelter", "snap", "assistance", "welfare", "medicaid", "fair fares", "social security", "heap ",
                                      "health", "senior", "child", "idnyc", "legal", "food", "one shot deal", "immigration", "hospital"]),
    ("Records and Certificates", ["certificate", "license", "record", "permit"]),
    ("Animals and Pests", ["animal", " rat ", "mouse", "pest", " dog "]),
]


def group_rule():
    """The same rule the server uses, written as one SoQL case()."""
    parts = []
    for name, words in GROUPS:
        test = " OR ".join(f"t like '%{w}%'" for w in words)
        parts.append(f"({test}), '{name}'")
    return "case(" + ", ".join(parts) + ", true, 'Everything Else')"


def pull_month(span):
    a, b = span
    path = MONTHS / f"groups_{a:%Y_%m}.csv"
    if path.exists():
        return pd.read_csv(path)
    soql = (f"select date_time as ts, lower(' ' || inquiry_name || ' ') as t, count(*) as k {pull.where(a, b)} group by ts, t "
            f"|> select date_trunc_ymd(ts) as d, date_extract_hh(ts) as h, date_extract_mm(ts) >= 30 as late, "
            f"{group_rule()} as topic_group, sum(k) as total "
            f"group by d, h, late, topic_group order by d, h, late, topic_group limit {pull.PAGE}")
    rows = pull.ask(soql)
    if len(rows) >= pull.PAGE:
        raise RuntimeError(f"{a:%Y-%m}: too many lines")
    d = pd.DataFrame({"call_date": [r["d"][:10] for r in rows],
                      "half_hour": [f"{int(r['h']):02d}:{'30' if r['late'] else '00'}" for r in rows],
                      "topic_group": [r["topic_group"] for r in rows], "inquiries": [int(r["total"]) for r in rows]})
    d.to_csv(path, index=False, lineterminator="\n")
    return d


def main():
    with ThreadPoolExecutor(pull.WORKERS) as ex:
        table = pd.concat(ex.map(pull_month, list(pull.month_starts())), ignore_index=True)
    check = pd.read_csv(RAW / "half_hour_counts.csv")["inquiries"].sum()
    print(f"{len(table):,} lines, {table.inquiries.sum():,} inquiries. The half-hour file has {check:,}.")
    if table.inquiries.sum() != check:
        raise SystemExit("Totals do not match. Nothing was saved.")
    table.to_csv(RAW / "topic_group_half_hours.csv", index=False, lineterminator="\n")
    print((table.groupby("topic_group").inquiries.sum() / check).sort_values(ascending=False).round(3).to_string())

    r = requests.get("https://www.ncei.noaa.gov/access/services/data/v1", timeout=120, params=dict(
        dataset="daily-summaries", stations="USW00094728", startDate="2022-01-01", endDate="2026-12-28",
        dataTypes="TMAX,TMIN,PRCP,SNOW", units="standard", format="csv"))
    r.raise_for_status()
    w = pd.read_csv(io.StringIO(r.text)).rename(columns={"DATE": "call_date", "PRCP": "rain_inches", "SNOW": "snow_inches",
                                                         "TMAX": "high_f", "TMIN": "low_f"})
    w = w[["call_date", "rain_inches", "snow_inches", "high_f", "low_f"]]
    w.to_csv(RAW / "weather.csv", index=False, lineterminator="\n")
    print(f"Weather: {len(w):,} days, {w.call_date.min()} to {w.call_date.max()}, missing values: {w.isna().sum().to_dict()}")


if __name__ == "__main__":
    main()
