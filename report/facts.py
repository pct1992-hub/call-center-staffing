"""Numbers used in the report and the one-page summary, read from the saved results. Author: Peter Thompson"""
import json
from pathlib import Path

import pandas as pd
from IPython.display import Markdown

ROOT = Path(__file__).resolve().parents[1]
O, D = ROOT / "outputs", ROOT / "data" / "processed"
Z = json.load(open(O / "plan_summary.json"))
Y = Z["annual"]
LINKS = json.load(open(ROOT / "app" / "data" / "links.json"))

simple = pd.read_csv(O / "simple_schedules.csv").set_index("Schedule")
stress = pd.read_csv(O / "stress_test.csv").set_index("Schedule")
scen = pd.read_csv(O / "scenarios.csv").set_index("Scenario")
curve = pd.read_csv(D / "service_cost.csv").set_index("Service Target")
matters = pd.read_csv(O / "what_matters.csv").set_index("Assumption")
months = pd.read_csv(O / "budget_by_month.csv").set_index("month")
city = pd.read_csv(O / "city_check.csv").set_index(["Share Answered in 30 Seconds", "Minutes a Call", "Time off the Phone"])["Times Representatives' Paid Hours"]
weather = pd.read_csv(D / "weather.csv").set_index("Kind of Day")
surges = pd.read_csv(D / "surges.csv").set_index("Date")
half = pd.read_csv(D / "half_hours.csv", parse_dates=["call_date"])
forecast = pd.read_csv(ROOT / "forecasts" / "forecast_2027-01-11.csv", parse_dates=["Date"])
daily = forecast.groupby("Date")["Estimate"].sum()
ranges = pd.read_csv(D / "range_check.csv").query("part_of_day == 'All'").set_index("year")["share_inside"]
back = pd.read_csv(D / "backtest.csv")
back = back.assign(year=back["period"].str[:4].astype(int)).groupby(["year", "method", "measure"])["value"].mean()

blocks = pd.read_csv(O / "stress_test_half_hours.csv").query("Schedule == 'Plan'")
blocks = blocks.assign(Hour=blocks["Half Hour"].str[:2].astype(int)).groupby("Hour")[["Calls", "Answered in Time"]].sum()


def served(first, last):
    """Share answered in time from the first hour up to, but not including, the last."""
    b = blocks.loc[first:last - 1].sum()
    return b["Answered in Time"] / b["Calls"]


def mil(x, digits=1):
    return f"${x / 1e6:,.{digits}f} million"


def pct(x, digits=0):
    return f"{x:.{digits}%}"


def link(name, words, missing):
    return Markdown(f"[{words}]({LINKS[name]})." if LINKS[name] else missing)


def status(more=""):
    """The work in progress note. It disappears when the status in links.json is empty."""
    return Markdown(f"**{LINKS['status']}** {more}".strip() if LINKS["status"] else "")


plan_weeks = stress.loc["Plan", "Weeks That Meet 80%"]
