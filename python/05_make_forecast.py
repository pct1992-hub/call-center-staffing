"""
Forecast January 11 to February 7, 2027, and save it before the period starts.

Author: Peter Thompson

Uses counts through December 28, 2026. The dated copy in the forecasts folder is never edited.
When the period is over, compare it with the actual counts.

Saves: forecasts/forecast_2027-01-11.csv   the dated copy (skipped if it already exists)
       data/processed/forecast.csv         the past tests and the new forecast together
Usage: python python/05_make_forecast.py
"""
import numpy as np
import pandas as pd

import forecast_tools as ft

START = pd.Timestamp("2027-01-11")
SAVED = "2026-12-30"

Y = ft.load_history()
last_known = START - pd.Timedelta(days=ft.LEAD)
if Y.index[-1] < last_known:
    raise SystemExit("The history does not reach the last day the forecast needs.")
Y = Y.loc[:last_known]
days = ft.forecast_days(last_known)
blend = (ft.pattern_method(Y, last_known) + ft.lightgbm_method(Y, last_known, ft.training_table(Y))) / 2

past = pd.read_csv(ft.DATA / "backtest_half_hours.csv", parse_dates=["period", "call_date"])
new = pd.DataFrame({"period": START, "call_date": np.repeat(days, 48), "half_hour": ft.HALF_HOURS * len(days),
                    "forecast": blend.ravel()})
new["lower"], new["upper"] = ft.add_range(new, ft.range_table(past))

names = {"period": "Forecast Period Start", "call_date": "Date", "half_hour": "Half Hour", "forecast": "Estimate",
         "lower": "Lower Limit", "upper": "Upper Limit", "actual": "Actual"}
path = ft.ROOT / "forecasts" / f"forecast_{START:%Y-%m-%d}.csv"
path.parent.mkdir(exist_ok=True)
if path.exists():
    print(f"{path.name} already exists and was not changed.")
else:
    dated = new.rename(columns=names)
    dated["Saved On"], dated["Data Through"] = SAVED, last_known.date()
    dated.to_csv(path, index=False, lineterminator="\n", float_format="%.1f", date_format="%Y-%m-%d")

both = pd.concat([past.drop(columns="simple_average"), new], ignore_index=True)[list(names)].rename(columns=names)
both.to_csv(ft.DATA / "forecast.csv", index=False, lineterminator="\n", float_format="%.1f", date_format="%Y-%m-%d")

daily = new.groupby("call_date").forecast.sum()
print(daily.round(0).to_string())
print(f"Total {daily.sum():,.0f} inquiries, {daily.mean():,.0f} a day")
print(new.groupby("half_hour").forecast.mean().nlargest(5).round(0).to_string())
