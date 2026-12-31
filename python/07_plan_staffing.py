"""
Turn the forecast into staff, shifts, and an annual budget.

Author: Peter Thompson

Assumptions, not city figures: six minutes a call, 30% of paid time off the phone, callers who
wait three minutes on average, benefits at 50% of pay, overtime at 1.5 times pay.

Saves  data/processed  staffing.csv, schedule.csv, budget.csv, service_cost.csv
       outputs         plan_summary.json, simple_schedules.csv, city_check.csv, scenarios.csv
       app/data        the forecast week, the last 12 months, and the solved default schedule
Usage: python python/07_plan_staffing.py
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace

import numpy as np
import pandas as pd

import forecast_tools as ft

sys.path.insert(0, str(ft.ROOT / "app"))
import planner as p

OUT, APP = ft.ROOT / "outputs", ft.ROOT / "app" / "data"
APP.mkdir(exist_ok=True)
START = pd.Timestamp("2027-01-11")
A = p.Assumptions()
SHIFT_STARTS = {"Three Fixed Shifts": [14, 30, 46],        # 7 a.m., 3 p.m., and 11 p.m.
                "Shifts That Start on the Hour": list(range(0, 48, 2))}


def typical_week(table):
    """Average inquiries by weekday and half hour, without holidays or breaks in the file."""
    normal = table[ft.special_days(table.index).values == ""]
    return normal.groupby(normal.index.day_of_week).mean().values


def solve(job):
    need, options = job
    return p.Scheduler().solve(need, **options)


def save_csv(rows, folder, name, digits=4):
    pd.DataFrame(rows).to_csv(folder / name, index=False, lineterminator="\n", float_format=f"%.{digits}f")


def main():
    Y = ft.load_history()
    f = pd.read_csv(ft.ROOT / "forecasts" / f"forecast_{START:%Y-%m-%d}.csv", parse_dates=["Date"])
    dates = f.pivot(index="Date", columns="Half Hour", values="Estimate")[ft.HALF_HOURS]
    week = typical_week(dates)

    # The last 12 months stand in for the budget year.
    year = Y.loc["2026-01-01":"2026-12-28"]
    months = []
    for m, t in year.groupby(year.index.month):
        w = typical_week(t)
        days = pd.Period(f"2026-{m:02d}").days_in_month
        filled = t.fillna(pd.DataFrame(w[t.index.day_of_week], index=t.index, columns=t.columns))
        months.append(dict(month=pd.Period(f"2026-{m:02d}").strftime("%B"), days=days, week=w,
                           actual_share=float(filled.values.sum() / w[t.index.day_of_week].sum())))

    calls = p.demand(week, A)
    on_phone, need = p.people_needed(calls, A)
    jobs = [(need, dict(seconds=100, gap=0.001, spare=0.05)), (need, dict(seconds=100, gap=0.001, spare=0.02)),
            (need, dict(seconds=100, gap=0.001, spare=0.3)), (need, dict(seconds=20, spare=None, starts=SHIFT_STARTS["Three Fixed Shifts"])),
            (need, dict(seconds=60, gap=0.002, starts=SHIFT_STARTS["Shifts That Start on the Hour"]))]
    with ProcessPoolExecutor(5) as ex:
        *tries, fixed, hourly = list(ex.map(solve, jobs))
    best = min(tries, key=lambda r: r["paid_hours"])
    extra = best["paid_hours"] / (need.sum() / 2) - 1
    service = p.expected_service(calls, best["on_site"], A)

    # ---------- the schedule and expected service ----------
    schedule = [{"Shift Start": p.HALF_HOURS[s], "Shift Length (Hours)": 8, "First Workday": p.DAYS[d],
                 "Days Off": f"{p.DAYS[(d + 5) % 7]} and {p.DAYS[(d + 6) % 7]}", "People": int(best["full"][s, d])}
                for s in range(48) for d in range(7) if best["full"][s, d]]
    save_csv(schedule, ft.DATA, "schedule.csv")
    lines = []
    for day, row in dates.iterrows():
        c = p.demand(row.values, A)
        phone, paid = p.people_needed(c, A)
        have = best["on_site"][day.weekday()]
        got = p.expected_service(c, have, A)
        lines += [{"Date": day.date(), "Weekday": p.DAYS[day.weekday()], "Half Hour": h, "Calls": c[i], "Needed on the Phone": phone[i],
                   "Needed": paid[i], "Scheduled": have[i], "Expected Service": got["share"][i]} for i, h in enumerate(p.HALF_HOURS)]
    save_csv(lines, ft.DATA, "staffing.csv", 3)

    # ---------- simpler schedules ----------
    same = int(np.ceil(need.max() * 168 / 35))
    flat = np.full((7, 48), best["full_time"] * 35 / 168)
    on_hour = hourly["on_site"] * best["full_time"] / hourly["full_time"]
    three = fixed["on_site"] * best["full_time"] / fixed["full_time"]
    options = [("Lowest-Cost Shifts", best["full_time"], best["paid_hours"], best["on_site"]),
               ("Shifts That Start on the Hour", hourly["full_time"], hourly["paid_hours"], on_hour),
               ("Three Fixed Shifts", fixed["full_time"], fixed["paid_hours"], three), ("Same Staff at All Hours", same, same * 35.0, flat)]
    simple = []
    for name, people, hours, grid in options:
        g = p.expected_service(calls, grid, A)
        simple.append({"Schedule": name, "People to Meet the Need in Every Half Hour": people, "Paid Hours a Week": hours,
                       "Hours Needed a Week": need.sum() / 2, "Service with the Same Number of People": g["overall_share"],
                       "Callers Who Hang Up with the Same Number of People": g["overall_hang_up"]})
    save_csv(simple, OUT, "simple_schedules.csv")

    # ---------- the budget ----------
    rows = p.monthly_hours(months, A, extra)
    plan = p.budget(rows, A)
    peak = p.budget(rows, A, positions=int(np.ceil(max(r["hours"] / (35 * r["weeks"]) for r in rows))))
    item = {"base_pay": "Base Pay", "benefits": "Benefits", "overtime": "Overtime"}
    save_csv([{"Month": m["month"], "Item": item[k], "Amount": m[k]} for m in plan["months"] for k in item], ft.DATA, "budget.csv", 2)
    save_csv(plan["months"], OUT, "budget_by_month.csv", 2)
    curve = p.service_curve(months, A, extra)
    save_csv([{"Service Target": c["target"], "Headcount": c["positions"], "Annual Cost": c["total"], "Cost per Call": c["cost_per_call"]} for c in curve],
             ft.DATA, "service_cost.csv", 4)

    # ---------- scenarios ----------
    holiday = week.copy()
    holiday[3] *= 0.38          # Thanksgiving Day against a usual Thursday, 2022 to 2026
    holiday[4] *= 0.76          # the day after
    cases = {"Normal Week": (week, A), "Cold Snap: 15% More Calls": (week, replace(A, volume_change=0.15)),
             "Holiday Week (Thanksgiving)": (holiday, A), "10% of Positions Vacant": (week, replace(A, vacancy=0.10)),
             "10% of Calls Move to Digital": (week, replace(A, digital_share=0.10)), "Seven-Minute Calls": (week, replace(A, call_minutes=7.0)),
             "Five-Minute Calls": (week, replace(A, call_minutes=5.0)), "25% More Calls than the File Shows": (week, replace(A, missing_calls=0.25))}
    scenarios = []
    for name, (w, a) in cases.items():
        c = p.demand(w, a)
        _, n = p.people_needed(c, a)
        g = p.expected_service(c, best["on_site"], a)
        b = p.budget(p.monthly_hours(months, a, extra), a) if name.split(":")[0] not in ("Cold Snap", "Holiday Week (Thanksgiving)", "10% of Positions Vacant") else None
        scenarios.append({"Scenario": name, "Calls a Week": c.sum(), "People Needed": n.sum() / 2 * (1 + extra) / 35 / (1 - a.vacancy),
                          "Service with the Current Schedule": g["overall_share"], "Callers Who Hang Up": g["overall_hang_up"],
                          "Annual Cost if It Lasts All Year": b["total"] if b else np.nan})
    save_csv(scenarios, OUT, "scenarios.csv")

    # ---------- check against the city's results, July 2025 to June 2026 ----------
    fy = Y.loc["2025-07-01":"2026-06-30"]
    paid_hours = 393393          # payroll: representatives' regular and overtime hours
    check, load = [], fy.fillna(0).values / p.TOPICS_PER_CALL
    for share in (0.75, 0.80):
        for minutes in (4.0, 4.5, 5.0, 5.5, 6.0, 7.0):
            hours = p.staff_needed(load, minutes, share, 30).sum() / 2
            for off in (0.20, 0.30, 0.40):
                check.append({"Share Answered in 30 Seconds": share, "Minutes a Call": minutes, "Time off the Phone": off,
                              "Paid Hours Needed": hours / (1 - off), "Times Representatives' Paid Hours": hours / (1 - off) / paid_hours})
    save_csv(check, OUT, "city_check.csv")

    # ---------- what the app loads ----------
    pd.DataFrame(week, columns=p.HALF_HOURS, index=p.DAYS).round(3).to_csv(APP / "forecast_week.csv", index_label="Weekday", lineterminator="\n")
    long = pd.concat([pd.DataFrame(m["week"], columns=p.HALF_HOURS).assign(Month=m["month"], Days=m["days"], ActualShare=round(m["actual_share"], 5),
                                                                          Weekday=p.DAYS) for m in months])
    long[["Month", "Days", "ActualShare", "Weekday"] + p.HALF_HOURS].round(3).to_csv(APP / "last_12_months.csv", index=False, lineterminator="\n")
    json.dump(dict(full=best["full"].tolist(), part=best["part"].tolist(), meal=best["meal"].tolist(), on_site=best["on_site"].tolist(),
                   full_time=best["full_time"], part_time=0, paid_hours=best["paid_hours"], floor=best["floor"], above_floor=best["above_floor"]),
              open(APP / "default_schedule.json", "w", newline="\n"), separators=(",", ":"))

    calls_only = p.erlang_c(calls, 6, on_phone, 30)[0]
    fewer = on_phone.copy()
    while True:                  # how many fewer would do if callers hang up after three minutes on average
        g = p.erlang_a(calls, 6, np.maximum(fewer - 1, 0), 30, A.patience_minutes)[0]
        step = (g >= A.target_share) & (fewer > 0)
        if not step.any():
            break
        fewer = np.where(step, fewer - 1, fewer)
    hang = p.erlang_a(calls, 6, fewer, 30, A.patience_minutes)[1]
    summary = dict(assumptions=asdict(A), forecast_inquiries=float(dates.values.sum()), calls_a_week=float(calls.sum()),
                   peak_on_phone=int(on_phone.max()), peak_scheduled=int(need.max()), lowest_scheduled=int(need.min()),
                   busiest=[(p.DAYS[i // 48], p.HALF_HOURS[i % 48], int(need.flat[i])) for i in np.argsort(-need.ravel())[:6]],
                   hours_needed=float(need.sum() / 2), hours_scheduled=best["paid_hours"], people=best["full_time"], floor_people=best["floor"] / 35,
                   shift_starts=len(set(s["Shift Start"] for s in schedule)), extra=extra,
                   erlang_c_share=float((calls_only * calls).sum() / calls.sum()), expected_share=service["overall_share"],
                   expected_hang_up=service["overall_hang_up"], expected_wait=service["overall_wait"], lowest_half_hour_share=float(service["share"].min()),
                   erlang_a_hours_on_phone=float(fewer.sum() / 2), erlang_c_hours_on_phone=float(on_phone.sum() / 2),
                   erlang_a_hang_up=float((hang * calls).sum() / calls.sum()),
                   annual=dict(positions=plan["positions"], total=plan["total"], calls=plan["calls"], cost_per_call=plan["cost_per_call"],
                               overtime=sum(m["overtime"] for m in plan["months"]), base_pay=sum(m["base_pay"] for m in plan["months"]),
                               benefits=sum(m["benefits"] for m in plan["months"]), hire_for_busiest_month=dict(positions=peak["positions"], total=peak["total"])),
                   simple=simple, curve=curve)
    json.dump(summary, open(OUT / "plan_summary.json", "w", newline="\n"), indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("simple", "curve", "assumptions")}, indent=1))
    for name in ("simple_schedules", "budget_by_month", "scenarios"):
        print(pd.read_csv(OUT / f"{name}.csv").round(3).to_string())
    print(pd.read_csv(ft.DATA / "service_cost.csv").to_string())
    print(pd.read_csv(OUT / "city_check.csv").pivot_table(index=["Share Answered in 30 Seconds", "Minutes a Call"], columns="Time off the Phone",
                                                         values="Times Representatives' Paid Hours").round(2).to_string())


if __name__ == "__main__":
    main()
