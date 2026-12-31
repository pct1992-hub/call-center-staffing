"""
Play out the schedule call by call, using forecast errors that really happened.

Author: Peter Thompson

Each run takes one week of the January 11 forecast, changes it by the errors from one past test
week, and creates random calls. Callers wait in line and hang up when their patience runs out.
Nothing here uses a queue formula, so it is also a check on the formulas.

Three schedules are compared:
  Plan      Erlang C at 80% in 30 seconds, which assumes nobody hangs up
  Leaner    the fewest people who reach 80% if callers hang up after three minutes on average
  Cautious  Erlang C at 90% in 30 seconds

Saves: outputs/stress_test.csv, stress_test_days.csv, stress_test_half_hours.csv
Usage: python python/08_stress_test.py
"""
import heapq
import json
import sys
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np
import pandas as pd

import forecast_tools as ft

sys.path.insert(0, str(ft.ROOT / "app"))
import planner as p

OUT = ft.ROOT / "outputs"
A = p.Assumptions()
BLOCK = 6                     # past errors are measured in three-hour blocks


def play_week(job):
    """Simulate one week. Returns calls, calls answered in time, and hang-ups by half hour."""
    calls, on_site, seed = job
    r = np.random.default_rng(seed)
    count = r.poisson(calls.ravel())
    arrive = np.sort(np.repeat(np.arange(336) * 1800.0, count) + r.uniform(0, 1800, count.sum()))
    talk = r.exponential(A.call_minutes * 60, len(arrive)).tolist()
    patience = r.exponential(A.patience_minutes * 60, len(arrive)).tolist()
    # Part of the staff is off the phone. Fractions are settled at random each half hour.
    phones = on_site.ravel() * (1 - A.off_phone)
    phones = np.floor(phones + r.uniform(0, 1, 336)).astype(int).tolist() + [10 ** 6]
    in_time, hung = np.zeros(336), np.zeros(336)
    busy, line = [], deque()          # finish times of calls in progress, and callers waiting
    times = arrive.tolist()
    slot = 0

    def serve(now):
        while line and len(busy) < phones[slot]:
            i = line.popleft()
            waited = now - times[i]
            if waited > patience[i]:
                hung[int(times[i] // 1800)] += 1
                continue
            if waited <= A.target_seconds:
                in_time[int(times[i] // 1800)] += 1
            heapq.heappush(busy, now + talk[i])

    def advance(until):
        nonlocal slot
        while True:
            change = (slot + 1) * 1800.0 if slot < 336 else float("inf")
            finish = busy[0] if busy else float("inf")
            now = min(change, finish)
            if now > until:
                return
            if finish <= change:
                heapq.heappop(busy)
            else:
                slot += 1
            serve(now)
    for i, t in enumerate(times):
        advance(t)
        line.append(i)
        serve(t)
    advance(337 * 1800.0)
    return count, in_time, hung


def error_weeks():
    """Actual divided by forecast, in three-hour blocks, for every week of the past tests."""
    d = pd.read_csv(ft.DATA / "backtest_half_hours.csv", parse_dates=["period", "call_date"])
    d["actual"] = d["actual"].fillna(d["forecast"])
    d["week"] = d["call_date"] - pd.to_timedelta(d["call_date"].dt.day_of_week, unit="D")
    actual = d.pivot(index="call_date", columns="half_hour", values="actual").values.reshape(-1, 48 // BLOCK, BLOCK).sum(2)
    guess = d.pivot(index="call_date", columns="half_hour", values="forecast").values.reshape(-1, 48 // BLOCK, BLOCK).sum(2)
    ratio = np.repeat(actual / guess, BLOCK, axis=1)
    # The weekly schedule is for ordinary weeks, so a past holiday borrows the error of the same weekday a week away.
    special = ft.special_days(pd.DatetimeIndex(sorted(d["call_date"].unique()))).values != ""
    for i in np.flatnonzero(special):
        j = next(k for k in (i - 7, i + 7, i - 14, i + 14) if 0 <= k < len(ratio) and not special[k])
        ratio[i] = ratio[j]
    return ratio.reshape(-1, 7, 48), sorted(d["week"].unique())


def solve(need):
    return p.Scheduler().solve(need, seconds=15)


def main():
    f = pd.read_csv(ft.ROOT / "forecasts" / "forecast_2027-01-11.csv")
    weeks = f.pivot(index="Date", columns="Half Hour", values="Estimate").values.reshape(4, 7, 48) / p.TOPICS_PER_CALL
    typical = p.demand(pd.read_csv(ft.ROOT / "app" / "data" / "forecast_week.csv", index_col=0).values, A)
    plan = np.array(json.load(open(ft.ROOT / "app" / "data" / "default_schedule.json"))["on_site"])
    fewer = p.staff_needed(typical, A.call_minutes, A.target_share, A.target_seconds)
    while True:
        ok = (p.erlang_a(typical, A.call_minutes, np.maximum(fewer - 1, 0), 30, A.patience_minutes)[0] >= A.target_share) & (fewer > 0)
        if not ok.any():
            break
        fewer = np.where(ok, fewer - 1, fewer)
    more = p.people_needed(typical, replace(A, target_share=0.90))[1]
    ratios, labels = error_weeks()
    with ProcessPoolExecutor(8) as ex:
        lean, cautious = ex.map(solve, [p.paid_need(fewer, A.off_phone), more])
        grids = {"Plan": plan, "Leaner": lean["on_site"], "Cautious": cautious["on_site"]}
        jobs, keys = [], []
        for name, grid in grids.items():
            for k, ratio in enumerate(ratios):
                jobs.append((weeks[k % 4] * ratio, grid, 1000 + k)); keys.append((name, k))
        steady = [(typical, plan, 5000 + k) for k in range(20)]      # no forecast error, to check the formula
        done = list(ex.map(play_week, jobs + steady, chunksize=4))
    days, half = [], []
    for (name, k), (n, ok, hung) in zip(keys, done):
        N, O, H = (x.reshape(7, 48) for x in (n, ok, hung))
        for d in range(7):
            days.append({"Schedule": name, "Error Week": pd.Timestamp(labels[k]).date(), "Forecast Week": k % 4 + 1, "Weekday": p.DAYS[d],
                         "Calls": N[d].sum(), "Answered in Time": O[d].sum(), "Hung Up": H[d].sum()})
        half.append(pd.DataFrame({"Schedule": name, "Weekday": np.repeat(p.DAYS, 48), "Half Hour": p.HALF_HOURS * 7, "Calls": n, "Answered in Time": ok, "Hung Up": hung}))
    days = pd.DataFrame(days)
    half = pd.concat(half).groupby(["Schedule", "Weekday", "Half Hour"], sort=False).sum().reset_index()
    half["Share Answered in Time"] = half["Answered in Time"] / half["Calls"]
    days["Share"] = days["Answered in Time"] / days["Calls"]
    week = days.groupby(["Schedule", "Error Week"])[["Calls", "Answered in Time", "Hung Up"]].sum()
    week["Share"] = week["Answered in Time"] / week["Calls"]
    rows = []
    for name, grid in grids.items():
        d, w = days[days["Schedule"] == name], week.loc[name]
        rows.append({"Schedule": name, "People": int(round(grid.sum() / 2 / 35)), "Weeks Simulated": len(w), "Calls Simulated": int(d["Calls"].sum()),
                     "Share Answered in Time": d["Answered in Time"].sum() / d["Calls"].sum(), "Share Who Hang Up": d["Hung Up"].sum() / d["Calls"].sum(),
                     "Weeks That Meet 80%": (w["Share"] >= 0.8).mean(), "Days That Meet 80%": (d["Share"] >= 0.8).mean(),
                     "Worst Week": w["Share"].min(), "Worst Day": d["Share"].min()})
    n, ok, hung = (sum(x[j] for x in done[len(jobs):]) for j in range(3))
    by_formula = p.expected_service(typical, plan, A)
    rows.append({"Schedule": "Plan, No Forecast Error (Simulation)", "People": rows[0]["People"], "Weeks Simulated": 20, "Calls Simulated": int(n.sum()),
                 "Share Answered in Time": ok.sum() / n.sum(), "Share Who Hang Up": hung.sum() / n.sum()})
    rows.append({"Schedule": "Plan, No Forecast Error (Erlang A)", "People": rows[0]["People"], "Share Answered in Time": by_formula["overall_share"],
                 "Share Who Hang Up": by_formula["overall_hang_up"]})
    pd.DataFrame(rows).to_csv(OUT / "stress_test.csv", index=False, lineterminator="\n", float_format="%.4f")
    json.dump({"share": round(rows[0]["Share Answered in Time"], 4), "weeks": len(ratios)}, open(ft.ROOT / "app" / "data" / "stress_test.json", "w", newline="\n"))
    days.to_csv(OUT / "stress_test_days.csv", index=False, lineterminator="\n", float_format="%.4f")
    half.to_csv(OUT / "stress_test_half_hours.csv", index=False, lineterminator="\n", float_format="%.4f")
    print(pd.DataFrame(rows).round(3).T.to_string())
    print(half[half.Schedule == "Plan"].nsmallest(12, "Share Answered in Time").round(3).to_string())
    print(days[days.Schedule == "Plan"].nsmallest(8, "Share").round(3).to_string())


if __name__ == "__main__":
    main()
