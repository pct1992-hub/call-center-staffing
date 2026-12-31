"""
Test three ways to forecast on 25 past four-week periods, choose one, and check its range.

Author: Peter Thompson

  Simple Average   the same weekday and half hour, averaged over the last four or six weeks
  Weekly Pattern   Holt-Winters daily totals with holiday effects, split by the usual share of each half hour
  LightGBM         a machine learning model that uses the calendar and recent volume
  Blend            the plain average of the Weekly Pattern and LightGBM

Each forecast stops 14 days before its period starts, so it uses only what would have been known.
Settings and the method were chosen on the 13 periods that start in 2025. The 12 periods that
start in 2026 check the choice.

Saves: data/processed/backtest.csv, backtest_half_hours.csv, range_check.csv
Usage: python python/04_test_forecasts.py
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import forecast_tools as ft

STARTS = pd.date_range("2025-01-06", periods=25, freq="28D")
CHOSEN = "Blend"


def init():
    global Y, TABLE
    Y = ft.load_history()
    TABLE = ft.training_table(Y)


def test_period(start):
    last_known = start - pd.Timedelta(days=ft.LEAD)
    days = ft.forecast_days(last_known)
    actual = Y.loc[days].values
    f = {"Simple Average (4 Weeks)": ft.simple_average(Y, last_known, 4),
         "Simple Average (6 Weeks)": ft.simple_average(Y, last_known, 6),
         "Weekly Pattern": ft.pattern_method(Y, last_known),
         "LightGBM": ft.lightgbm_method(Y, last_known, TABLE)}
    f["Blend"] = (f["Weekly Pattern"] + f["LightGBM"]) / 2
    score = [{"method": m, "period": start.date(), "measure": k, "value": v}
             for m, p in f.items() for k, v in ft.scores(actual, p).items()]
    lines = pd.DataFrame({"period": start, "call_date": np.repeat(days, 48), "half_hour": ft.HALF_HOURS * len(days),
                          "forecast": f[CHOSEN].ravel(), "simple_average": f["Simple Average (4 Weeks)"].ravel(),
                          "actual": actual.ravel()})
    return score, lines


if __name__ == "__main__":
    with ProcessPoolExecutor(4, initializer=init) as ex:
        done = list(ex.map(test_period, STARTS))
    score = pd.DataFrame([s for d, _ in done for s in d])
    lines = pd.concat([x for _, x in done], ignore_index=True)

    # Give each past forecast a range built only from the periods before it.
    checks = []
    for start in STARTS[6:]:
        past = lines[lines["period"] < start]
        now = lines[lines["period"] == start].copy()
        low, high = ft.add_range(now, ft.range_table(past))
        lines.loc[now.index, "lower"], lines.loc[now.index, "upper"] = low, high
    ranged = lines.dropna(subset=["lower", "actual"]).copy()
    ranged["inside"] = ranged["actual"].between(ranged["lower"], ranged["upper"])
    ranged["part_of_day"] = ft.part_of_day(ranged["half_hour"])
    ranged["year"] = pd.DatetimeIndex(ranged["period"]).year
    for year, g in ranged.groupby("year"):
        checks.append({"year": year, "part_of_day": "All", "half_hours": len(g), "share_inside": g["inside"].mean()})
        for part, h in g.groupby("part_of_day"):
            checks.append({"year": year, "part_of_day": part, "half_hours": len(h), "share_inside": h["inside"].mean()})
    checks = pd.DataFrame(checks)

    score.to_csv(ft.DATA / "backtest.csv", index=False, lineterminator="\n", float_format="%.5f")
    lines["period"] = lines["period"].dt.date
    lines.to_csv(ft.DATA / "backtest_half_hours.csv", index=False, lineterminator="\n", float_format="%.2f", date_format="%Y-%m-%d")
    checks.to_csv(ft.DATA / "range_check.csv", index=False, lineterminator="\n", float_format="%.4f")

    score["year"] = pd.to_datetime(score["period"]).dt.year
    print(score.pivot_table(index=["year", "method"], columns="measure", values="value").round(4).to_string())
    print(checks.round(3).to_string())
