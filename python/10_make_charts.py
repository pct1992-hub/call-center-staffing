"""
Draw the charts for the report, the one-page summary, and the README.

Author: Peter Thompson

Saves  outputs/chart_*.png and outputs/what_matters.csv
Usage: python python/10_make_charts.py
"""
import json
import sys
from dataclasses import replace

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import FuncFormatter

import forecast_tools as ft

sys.path.insert(0, str(ft.ROOT / "app"))
import planner as p

OUT, APP = ft.ROOT / "outputs", ft.ROOT / "app" / "data"
INK, MUTED, GRID, GRAY = "#191919", "#666666", "#e4e6ea", "#c9ccd1"
BLUE, LIGHT, ORANGE, AQUA = "#257de0", "#9dc8f7", "#f47230", "#00b894"
RAMP = LinearSegmentedColormap.from_list("blue", ["#f3f8fe", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"])
CALLS = "Source: 311 Call Center Inquiry, NYC Open Data. "
ASSUMED = "Assumes six-minute calls and 30% of paid time off the phone. "
plt.rcParams.update({"font.family": ["Segoe UI", "Arial", "DejaVu Sans"], "font.size": 11, "axes.labelcolor": INK, "text.color": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED})
A = p.Assumptions()
HOURS = [0, 6, 12, 18, 24, 30, 36, 42]
clock = lambda n: f"{(n - 1) % 12 + 1} {'a.m.' if n < 12 else 'p.m.'}"
millions = FuncFormatter(lambda x, _: f"${x / 1e6:,.0f}M" if x % 1e6 == 0 and x else "$0" if x == 0 else f"${x / 1e6:,.1f}M")


def start(title, note, size=(10, 5.2), grid="y"):
    fig, ax = plt.subplots(figsize=size)
    fig.text(0.012, 0.965, title, ha="left", va="top", fontsize=15, fontweight="bold")
    fig.text(0.012, 0.018, note, fontsize=8.5, color=MUTED, va="bottom")
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRAY)
    ax.tick_params(length=0)
    if grid:
        ax.grid(axis=grid, color=GRID, linewidth=0.8)
    return fig, ax


def save(fig, name, **edges):
    fig.subplots_adjust(**{"left": 0.08, "right": 0.975, "top": 0.86, "bottom": 0.17, **edges})
    fig.savefig(OUT / name, dpi=180, metadata={"Software": None, "Author": "Peter Thompson"})
    plt.close(fig)


def half_hour_axis(ax):
    ax.set_xticks(HOURS, [clock(h // 2) for h in HOURS])
    ax.tick_params(axis="x", pad=7)
    ax.set_xlabel("Start of the Half Hour")


def heatmap(need):
    fig, ax = start("Weekday Mornings Need the Most People", CALLS + "Average forecast week, January 11 to February 7, 2027, without the holiday.\n" + ASSUMED
                    + "Needed means needed to answer 80% of calls in 30 seconds.", (10, 4.9), None)
    im = ax.pcolormesh(np.arange(49), np.arange(8), need, cmap=RAMP, vmin=0, edgecolor="white", linewidth=1.2)
    ax.set(ylim=(7, 0), yticks=np.arange(7) + 0.5, yticklabels=p.DAYS)
    ax.spines["bottom"].set_visible(False)
    half_hour_axis(ax)
    bar = fig.colorbar(im, ax=ax, pad=0.015, aspect=22)
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=0)
    bar.set_label("People Needed at Work")
    save(fig, "chart_heatmap.png", left=0.105, right=1.0, bottom=0.245)


def surges():
    t = pd.read_csv(ft.DATA / "tableau" / "surges.csv").iloc[::-1]
    fig, ax = start("Half of the Ten Biggest Surges Came with Snow or Severe Cold", CALLS + "Weather: NOAA. Ten largest increases over the usual level, January 2022 to December 2026.\nUsual is the middle value for the "
                    "same weekday in the four weeks before and after. The topic is the one that grew the most. Severe cold is a low of 15°F or less.", (10, 5.6), None)
    bars = ax.barh([f"{d}\n{m}" for d, m in zip(t["Day"], t["Main Topic"])], t["Change from Usual"], color=BLUE, height=0.55)
    ax.bar_label(bars, [f"+{v:.0%}" for v in t["Change from Usual"]], padding=4, fontsize=10)
    ax.set(xticks=[], xlabel="Inquiries above the Usual Level", xlim=(0, t["Change from Usual"].max() * 1.08))
    ax.tick_params(axis="y", labelsize=8.8, labelcolor=INK)
    save(fig, "chart_surges.png", left=0.21, bottom=0.16)


def errors():
    t = pd.read_csv(ft.DATA / "backtest.csv")
    t = t[t["period"] >= "2026-01-01"].groupby(["method", "measure"])["value"].mean().unstack()
    order = ["Simple Average (4 Weeks)", "Simple Average (6 Weeks)", "Weekly Pattern", "LightGBM", "Blend"]
    fig, ax = start("Averaging Two Methods Gave the Smallest Error", CALLS + "Average of 12 four-week periods in 2026. Each forecast was made 14 days before its period.\n"
                    "The blend is the average of Weekly Pattern and LightGBM. It was chosen on 2025 results only.", (10, 4.7), None)
    y = np.arange(5)
    for shift, col, color in ((0.19, "Error by Half Hour", BLUE), (-0.19, "Error by Day", ORANGE)):
        bars = ax.barh(y + shift, t.loc[order, col], 0.34, color=color, label=col)
        ax.bar_label(bars, fmt=lambda v: f"{v:.1%}", padding=4, fontsize=10)
    ax.set(yticks=y, yticklabels=order, xticks=[], xlabel="Average Error as a Share of Inquiries", xlim=(0, 0.17))
    ax.tick_params(axis="y", labelcolor=INK)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(-0.01, 0.99), ncols=2)
    save(fig, "chart_errors.png", left=0.215, bottom=0.2, top=0.81)


def test_day():
    """The 2026 weekday whose error was the middle one, so the example is neither the best nor the worst."""
    t = pd.read_csv(ft.DATA / "forecast.csv", parse_dates=["Date"]).dropna(subset=["Actual", "Lower Limit"])
    t = t[(t["Date"] >= "2026-01-01") & (t["Date"].dt.day_of_week < 5)]
    t = t[ft.special_days(pd.DatetimeIndex(t["Date"])).to_numpy() == ""]
    g = t.assign(gap=(t["Actual"] - t["Estimate"]).abs()).groupby("Date")[["gap", "Actual"]].sum()
    e = (g["gap"] / g["Actual"])[t.groupby("Date").size() == 48].sort_values()
    day = e.index[len(e) // 2]
    d = t[t["Date"] == day]
    x = np.arange(48)
    fig, ax = start("A Typical Test Day: The Forecast Follows the Shape of the Day", CALLS + f"{day:%A, %B} {day.day}, {day.year}, the weekday in the 2026 tests with the middle error ({e[day]:.0%} by half hour).\n"
                    "The band is the range meant to hold 80% of half hours.")
    ax.fill_between(x, d["Lower Limit"], d["Upper Limit"], color="#cce3fd", linewidth=0, label="80% Range")
    ax.plot(x, d["Estimate"], color=BLUE, linewidth=2, label="Forecast")
    ax.plot(x, d["Actual"], color=INK, linewidth=1.6, label="Actual")
    ax.set(ylim=(0, None), xlim=(0, 47), ylabel="Inquiries per Half Hour")
    half_hour_axis(ax)
    ax.legend(frameon=False, loc="upper right")
    save(fig, "chart_test_day.png")
    return day, float(e[day])


def coverage(need, plan):
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.6), sharex=True, gridspec_kw=dict(height_ratios=[1.45, 1]))
    fig.text(0.012, 0.972, "The Lowest-Cost Shifts Follow the Need Closely", ha="left", va="top", fontsize=15, fontweight="bold")
    fig.text(0.012, 0.014, CALLS + "Average forecast week. " + ASSUMED, fontsize=8.5, color=MUTED, va="bottom")
    x = np.arange(49)
    for ax, d in zip(axes, (0, 5)):
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(GRAY)
        ax.tick_params(length=0)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.bar(x[:-1] + 0.5, need[d], width=0.86, color=LIGHT, label="Needed")
        ax.step(x, np.r_[plan[d], plan[d][-1]], where="post", color=INK, linewidth=1.8, label="Scheduled")
        ax.set(xlim=(0, 48), ylabel="People at Work")
        ax.set_title(p.DAYS[d], loc="left", fontsize=11.5, fontweight="bold")
    half_hour_axis(axes[1])
    axes[0].legend(frameon=False, loc="upper right")
    save(fig, "chart_coverage.png", top=0.885, bottom=0.12)


def risk():
    t = pd.read_csv(OUT / "stress_test_half_hours.csv")
    t = t[t["Schedule"] == "Plan"].assign(Hour=lambda d: d["Half Hour"].str[:2].astype(int))
    g = t.groupby("Hour")[["Calls", "Answered in Time"]].sum()
    s = g["Answered in Time"] / g["Calls"]
    fig, ax = start("Late Afternoon and Early Evening Are the Weakest Hours", CALLS + "The 262-person schedule simulated against 100 weeks of past forecast errors.\n" + ASSUMED + "Callers wait three minutes on average before hanging up.")
    colors = [ORANGE if h in (16, 17, 18, 19) else BLUE for h in s.index]
    bars = ax.bar(s.index, s, color=colors, width=0.72)
    ax.bar_label(bars, [f"{v * 100:.0f}" for v in s], padding=2, fontsize=9)
    ax.axhline(0.8, color=INK, linestyle=(0, (4, 3)), linewidth=1.3)
    ax.text(23.75, 0.79, "Target:\n80%", ha="left", va="top", fontsize=10)
    ax.set(ylim=(0, 1), xlim=(-0.6, 25.3), ylabel="Calls Answered in 30 Seconds", xlabel="Hour of the Day", xticks=range(0, 24, 3), xticklabels=[clock(h) for h in range(0, 24, 3)])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0%}"))
    save(fig, "chart_risk.png")


def cost_curve():
    t = pd.read_csv(ft.DATA / "service_cost.csv")
    fig, ax = start("Each Step Up in Service Costs More Than the Last", CALLS + "Budget year follows the 2026 call pattern. " + ASSUMED + "\nBenefits at 50% of pay and overtime at 1.5 times pay are assumptions too. The cost axis starts at $18 million.")
    ax.plot(t["Service Target"], t["Annual Cost"], color=BLUE, linewidth=2, marker="o", markersize=8, markeredgecolor="white", markeredgewidth=1.5)
    for x, y, n in zip(t["Service Target"], t["Annual Cost"], t["Headcount"]):
        chosen = round(x, 2) == 0.8
        ax.annotate(f"${y / 1e6:.1f}M\n{n:.0f} people", (x, y), xytext=(-26 if x > 0.88 else -14 if x > 0.82 else 0, 12), textcoords="offset points", ha="center", fontsize=9.5, fontweight="bold" if chosen else None)
        if chosen:
            ax.plot([x], [y], marker="o", markersize=12, color=INK, markeredgecolor="white", markeredgewidth=1.5)
    ax.set(xticks=t["Service Target"], xlim=(0.575, 0.975), ylim=(18e6, 22.2e6), xlabel="Share of Calls to Answer in 30 Seconds", ylabel="Annual Cost")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0%}"))
    ax.yaxis.set_major_formatter(millions)
    save(fig, "chart_cost_curve.png")


def budget_months():
    t = pd.read_csv(OUT / "budget_by_month.csv")
    fig, ax = start("Overtime Covers the Busier Months", CALLS + "272 positions all year. Budget year follows the 2026 call pattern. " + ASSUMED + "\nBenefits at 50% of pay and overtime at 1.5 times pay are assumptions too.")
    base = np.zeros(12)
    for col, name, color in (("base_pay", "Base Pay", BLUE), ("benefits", "Benefits", ORANGE), ("overtime", "Overtime", AQUA)):
        ax.bar(range(12), t[col], 0.62, bottom=base, color=color, label=name, edgecolor="white", linewidth=1.2)
        base += t[col].values
    for i, v in enumerate(base):
        ax.text(i, v + 2.5e4, f"${v / 1e6:.2f}M", ha="center", fontsize=9)
    ax.set(xticks=range(12), xticklabels=[m[:3] for m in t["month"]], ylabel="Cost", xlabel="Month", ylim=(0, 2.15e6), yticks=np.arange(0, 2.1e6, 5e5))
    ax.yaxis.set_major_formatter(millions)
    ax.legend(frameon=False, ncols=3, loc="upper right")
    save(fig, "chart_budget.png")


def what_matters(months, extra):
    cost = lambda a: p.budget(p.monthly_hours(months, a, extra), a)["total"]
    tests = [("Call Length", "Five to seven minutes", dict(call_minutes=5.0), dict(call_minutes=7.0)), ("Call Volume", "10% fewer to 10% more", dict(volume_change=-0.1), dict(volume_change=0.1)),
             ("Time off the Phone", "25% to 35%", dict(off_phone=0.25), dict(off_phone=0.35)), ("Service Target", "70% to 90%", dict(target_share=0.7), dict(target_share=0.9)),
             ("Hourly Pay", "5% less to 5% more", dict(hourly_pay=A.hourly_pay * 0.95), dict(hourly_pay=A.hourly_pay * 1.05)), ("Benefits", "40% to 60% of pay", dict(benefits=0.4), dict(benefits=0.6))]
    base = cost(A)
    t = pd.DataFrame([{"Assumption": n, "Range Tested": r, "Lower": cost(replace(A, **lo)) - base, "Higher": cost(replace(A, **hi)) - base} for n, r, lo, hi in tests])
    t = t.assign(size=t["Higher"] - t["Lower"]).sort_values("size").drop(columns="size")
    t.iloc[::-1].round(0).to_csv(OUT / "what_matters.csv", index=False, lineterminator="\n")
    fig, ax = start("Call Length Moves the Budget the Most", CALLS + f"Change from the ${base / 1e6:.1f} million base budget when one assumption moves and the rest stay the same.", (10, 4.8), None)
    y = np.arange(len(t))
    for col, color, name in (("Lower", AQUA, "Lower End of the Range"), ("Higher", BLUE, "Higher End of the Range")):
        bars = ax.barh(y, t[col], 0.55, color=color, label=name)
        ax.bar_label(bars, [f"{'+' if v > 0 else '-'}${abs(v) / 1e6:.1f}M" for v in t[col]], padding=4, fontsize=10)
    ax.axvline(0, color=MUTED, linewidth=1)
    ax.set(yticks=y, yticklabels=[f"{n}\n{r}" for n, r in zip(t["Assumption"], t["Range Tested"])], xticks=[], xlabel="Change in Annual Cost", xlim=(-4.2e6, 4.2e6))
    ax.tick_params(axis="y", labelcolor=INK, labelsize=9.5)
    ax.legend(frameon=False, loc="lower right", fontsize=9.5)
    save(fig, "chart_what_matters.png", left=0.17, bottom=0.15)
    print(t.iloc[::-1].to_string())


def main():
    week = pd.read_csv(APP / "forecast_week.csv", index_col=0).values
    _, need = p.people_needed(p.demand(week, A), A)
    plan = json.load(open(APP / "default_schedule.json"))
    m = pd.read_csv(APP / "last_12_months.csv")
    months = [dict(month=k, days=int(g["Days"].iloc[0]), actual_share=float(g["ActualShare"].iloc[0]), week=g[p.HALF_HOURS].values) for k, g in m.groupby("Month", sort=False)]
    heatmap(need)
    surges()
    errors()
    print(test_day())
    coverage(need, np.array(plan["on_site"]))
    risk()
    cost_curve()
    budget_months()
    what_matters(months, plan["paid_hours"] / (need.sum() / 2) - 1)


if __name__ == "__main__":
    main()
