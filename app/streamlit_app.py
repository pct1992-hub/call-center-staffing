"""Staffing and Budget Planner. Author: Peter Thompson

Run it with: streamlit run app/streamlit_app.py
It reads the saved forecast in app/data and never calls the city's data service.
"""
import json
import sys
from dataclasses import replace
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import excel_report
import planner as p

LINKS = json.load(open(HERE / "data" / "links.json"))
APP_LINK, STATUS = LINKS["app"], LINKS["status"]          # leave status empty once the results are final
BLUE, ORANGE, AQUA, INK, MUTED, GRID = "#257de0", "#f47230", "#00b894", "#191919", "#666666", "#e4e6ea"
RAMP = ["#f3f8fe", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
NORMAL, COLD, HOLIDAY, VACANT = "Normal Week", "Cold Snap", "Holiday Week", "Vacant Positions"
SCENARIOS = {
    NORMAL: "An ordinary week.",
    COLD: "15% more calls all week. That was the average increase on the 27 days since 2022 when the low was 15°F or less.",
    HOLIDAY: "Thanksgiving week. Calls fall by about 62% on Thursday and 24% on Friday, the average since 2022.",
    VACANT: "One in 10 positions is empty, spread evenly over the shifts.",
}
START = dict(volume=0, missing=0, digital=0, minutes=6.0, target=80, seconds=30, patience=3.0, off=30, shifts="Eight Hours Only",
             part=20, limit=0, pay=25.76, benefits=50, overtime=1.5, scenario=NORMAL)
D = p.Assumptions()

st.set_page_config(page_title="Staffing and Budget Planner", page_icon="☎️", layout="wide")
st.markdown("<style>.block-container{padding-top:2.2rem;max-width:1200px} h1{font-size:2.1rem} [data-testid='stHeading'] h2{font-size:1.55rem} [data-testid='stHeading'] h3{font-size:1.15rem}"
            "[data-testid='stMetricValue']{font-size:1.9rem} [data-testid='stMetricLabel'],[data-testid='stMetricLabel'] *{white-space:normal;overflow:visible}</style>", unsafe_allow_html=True)


# ---------- saved data and calculations ----------
@st.cache_data
def load():
    week = pd.read_csv(HERE / "data" / "forecast_week.csv", index_col=0).values
    t = pd.read_csv(HERE / "data" / "last_12_months.csv")
    months = [dict(month=m, days=int(g["Days"].iloc[0]), actual_share=float(g["ActualShare"].iloc[0]), week=g[p.HALF_HOURS].values)
              for m, g in t.groupby("Month", sort=False)]
    plan = json.load(open(HERE / "data" / "default_schedule.json"))
    for k in ("full", "part", "meal", "on_site"):
        plan[k] = np.array(plan[k])
    return week, months, plan


@st.cache_data
def tested():
    return json.load(open(HERE / "data" / "stress_test.json"))


@st.cache_resource
def scheduler():
    return p.Scheduler()


@st.cache_data(max_entries=40, show_spinner=False)
def solve(need, share, first_need):
    """With four-hour shifts, start from the best plan without them, so the extra choice never costs more."""
    start = None if share == 0 else load()[2] if need == first_need else solve(need, 0.0, first_need)
    return scheduler().solve(np.array(need), part_time_share=share, seconds=10, gap=0.012, better_than=start)


@st.cache_data(max_entries=100, show_spinner=False)
def money(a, extra):
    _, months, _ = load()
    return p.budget(p.monthly_hours(months, a, extra), a), p.service_curve(months, a, extra)


@st.cache_data(max_entries=100, show_spinner=False)
def what_matters(a, extra):
    _, months, _ = load()
    cost = lambda b: p.budget(p.monthly_hours(months, b, extra), b)["total"]
    pct = lambda x: f"{x:.0%}"
    low_t, high_t = max(a.target_share - 0.10, 0.50), min(a.target_share + 0.10, 0.95)
    tests = [("Call Length", f"{max(a.call_minutes - 1, 1):.1f} to {a.call_minutes + 1:.1f} minutes", replace(a, call_minutes=max(a.call_minutes - 1, 1)), replace(a, call_minutes=a.call_minutes + 1)),
             ("Call Volume", "10% fewer to 10% more calls", replace(a, volume_change=(1 + a.volume_change) * 0.9 - 1), replace(a, volume_change=(1 + a.volume_change) * 1.1 - 1)),
             ("Time off the Phone", f"{pct(max(a.off_phone - .05, 0))} to {pct(a.off_phone + .05)}", replace(a, off_phone=max(a.off_phone - 0.05, 0)), replace(a, off_phone=a.off_phone + 0.05)),
             ("Service Target", f"{pct(low_t)} to {pct(high_t)}", replace(a, target_share=low_t), replace(a, target_share=high_t)),
             ("Hourly Pay", "5% less to 5% more", replace(a, hourly_pay=a.hourly_pay * 0.95), replace(a, hourly_pay=a.hourly_pay * 1.05)),
             ("Benefits", f"{pct(max(a.benefits - .1, 0))} to {pct(a.benefits + .1)} of pay", replace(a, benefits=max(a.benefits - 0.1, 0)), replace(a, benefits=a.benefits + 0.1))]
    base = cost(a)
    t = pd.DataFrame([{"Assumption": n, "Change Tested": w, "Lower": cost(x) - base, "Higher": cost(y) - base} for n, w, x, y in tests])
    t["Swing"] = t["Higher"] - t["Lower"]
    return t.sort_values("Swing", ascending=False)


def clock(h):
    n, m = int(h[:2]), h[3:]
    return f"{(n - 1) % 12 + 1}:{m} {'a.m.' if n < 12 else 'p.m.'}"


def dollars(x, mark="$"):
    return f"{mark}{x / 1e6:,.1f} million" if abs(x) >= 1e6 else f"{mark}{round(x, -3):,.0f}"


def said(x):
    """Dollars inside a sentence. The backslash stops Streamlit from reading two dollar signs as math."""
    return dollars(x, "\\$")


MILLIONS = "format(datum.value / 1e6, '$.1f') + 'M'"


def style(c):
    return (c.configure_view(stroke=None).configure_axis(gridColor=GRID, domainColor=GRID, tickColor=GRID, labelColor=MUTED, titleColor=MUTED,
                                                         titleFontWeight="normal", labelFontSize=12, titleFontSize=12)
            .configure_legend(labelColor=INK, titleColor=MUTED, labelFontSize=12, orient="top", title=None))


HOURS = alt.Axis(title="Time of Day", labelAngle=0, values=[f"{h:02d}:00" for h in range(0, 24, 3)],
                 labelExpr="(toNumber(slice(datum.value,0,2)) % 12 == 0 ? 12 : toNumber(slice(datum.value,0,2)) % 12) + (toNumber(slice(datum.value,0,2)) < 12 ? ' AM' : ' PM')")


def heatmap(grid, name, fmt, colors, domain=None):
    t = pd.DataFrame([{"Weekday": p.DAYS[d], "Half Hour": h, "Time": clock(h), name: float(grid[d][i])} for d in range(7) for i, h in enumerate(p.HALF_HOURS)])
    scale = alt.Scale(range=colors, domain=domain, clamp=True) if domain else alt.Scale(range=colors)
    return style(alt.Chart(t).mark_rect(stroke="#ffffff", strokeWidth=1).encode(
        x=alt.X("Half Hour:O", axis=HOURS), y=alt.Y("Weekday:O", sort=p.DAYS, title=None, axis=alt.Axis(labelOverlap=False)),
        color=alt.Color(f"{name}:Q", scale=scale, legend=alt.Legend(format=fmt, gradientLength=180, title=None)),
        tooltip=["Weekday", "Time", alt.Tooltip(f"{name}:Q", format=fmt)]).properties(height=330))


# ---------- inputs ----------
def reset():
    for k, v in START.items():
        st.session_state[k] = v


for k, v in START.items():
    st.session_state.setdefault(k, v)

with st.sidebar:
    st.header("Your Assumptions")
    st.caption("Change anything below, then press Update the Plan. New shifts take up to 15 seconds, or 30 with four-hour shifts.")
    st.button("Reset to the Starting Values", on_click=reset, width="stretch")
    with st.form("inputs", border=False):
        go = st.form_submit_button("Update the Plan", type="primary", width="stretch")
        st.selectbox("Scenario", list(SCENARIOS), key="scenario", help="Tests the same schedule in a harder or easier week.")
        st.subheader("Calls")
        st.slider("Change in Call Volume (%)", -50, 100, step=5, key="volume", help="Raises or lowers every half hour of the forecast.")
        st.slider("Calls Missing from the Public File (%)", 0, 100, step=5, key="missing", help="The public file misses some calls. This adds that share to the forecast. 25% is a round example, not an estimate.")
        st.slider("Share Moved to Digital (%)", 0, 50, step=5, key="digital", help="Calls that move to the website, app, or text and no longer need a person on the phone.")
        st.slider("Average Call Length (Minutes)", 2.0, 12.0, step=0.5, format="%.1f", key="minutes", help="Includes the work after the call. The starting value is a published city average of about six minutes. The article doesn't say if it includes that work.")
        st.subheader("Service")
        st.slider("Service Target (% of Calls)", 50, 95, step=5, key="target", help="The share of calls to answer in time. The city's target is 80%.")
        st.slider("Answered Within (Seconds)", 10, 120, step=10, key="seconds", help="What counts as in time. The city measures 30 seconds.")
        st.slider("Average Patience (Minutes)", 1.0, 10.0, step=0.5, format="%.1f", key="patience", help="How long callers wait, on average, before hanging up. An example, not a city figure. It changes the expected service, not the number of people needed.")
        st.subheader("Shifts")
        st.slider("Time off the Phone (%)", 10, 50, step=5, key="off", help="Paid time for breaks, training, meetings, and absence. An example, not a city figure.")
        st.selectbox("Shift Lengths", ["Eight Hours Only", "Eight Hours and Four Hours"], key="shifts", help="Eight-hour shifts include a one-hour unpaid meal. Everyone works five days with two days off in a row.")
        st.slider("Largest Part-Time Share (%)", 0, 50, step=5, key="part", help="The most people who can work four-hour shifts. Used only when four-hour shifts are allowed.")
        st.number_input("Most People You Can Schedule (0 for No Limit)", 0, 5000, step=10, key="limit", help="The planner tells you if the target can't be met with this many people.")
        st.subheader("Pay")
        st.number_input("Hourly Pay ($)", 10.0, 100.0, step=0.5, key="pay", help="The starting value is the median representative's salary in city payroll data divided by 1,820 hours.")
        st.slider("Benefits (% of Pay)", 0, 100, step=5, key="benefits", help="Health insurance, pension, and payroll taxes. An example based on national figures for government office workers.")
        st.slider("Overtime Pay (Times Hourly Pay)", 1.0, 2.5, step=0.1, format="%.1f", key="overtime", help="Overtime pay as a multiple of hourly pay. An example, not a city figure.")

s = st.session_state
part_share = s.part / 100 if s.shifts != "Eight Hours Only" else 0.0
a = p.Assumptions(volume_change=s.volume / 100, missing_calls=s.missing / 100, digital_share=s.digital / 100, call_minutes=float(s.minutes),
                  target_share=s.target / 100, target_seconds=float(s.seconds), patience_minutes=float(s.patience), off_phone=s.off / 100,
                  part_time_share=part_share, hourly_pay=float(s.pay), benefits=s.benefits / 100, overtime_rate=float(s.overtime))

# ---------- the plan ----------
week, months, saved = load()
calls = p.demand(week, a)
on_phone, need = p.people_needed(calls, a)
_, first_need = p.people_needed(p.demand(week, D), D)
if part_share == 0 and np.array_equal(need, first_need):
    plan = saved
else:
    with st.spinner("Building the lowest-cost shifts. This can take 15 seconds, or 30 with four-hour shifts."):
        plan = solve(tuple(map(tuple, need.tolist())), part_share, tuple(map(tuple, first_need.tolist())))

st.title("Staffing and Budget Planner")
if STATUS:
    st.warning(f"**{STATUS}** The forecast will then be compared with the actual counts.")
st.write("How many people does a call center like NYC 311 need, when should they work, and what does it cost? The forecast covers January 11 to February 7, 2027, and comes from public counts of 311 inquiries.")
st.caption("On a phone, open the menu at the top left to change the assumptions. This is an independent project by Peter Thompson. NYC 311 did not review it.")

if plan is None:
    st.error("No schedule was found for these choices in the time allowed. Try fewer calls, a lower service target, or a smaller part-time share.")
    st.stop()

people = plan["full_time"] + plan["part_time"]
if s.limit and people > s.limit:
    least = int(np.ceil(plan["floor"] / 35)) if part_share == 0 else people
    if least > s.limit:
        st.error(f"No schedule meets this target with {s.limit:,} people. It takes about {people:,}. You could raise the limit, lower the service target, "
                 "shorten calls, or move more calls to digital channels. The results below show the plan without the limit.")
    else:
        st.warning(f"The best schedule found needs {people:,} people, and your limit is {s.limit:,}. The results below show the plan without the limit.")

test_calls, test_a = calls.copy(), a
if s.scenario == COLD:
    test_calls = calls * 1.15
elif s.scenario == HOLIDAY:
    test_calls[3] *= 0.38
    test_calls[4] *= 0.76
elif s.scenario == VACANT:
    test_a = replace(a, vacancy=0.10)
extra = plan["paid_hours"] / (need.sum() / 2) - 1
normal = p.expected_service(calls, plan["on_site"], a)
service = p.expected_service(test_calls, plan["on_site"], test_a)
year, curve = money(a, extra)

changed = a != D or s.scenario != NORMAL
st.info(("**These results use your assumptions.** " if changed else "**These are the starting assumptions.** ") +
        "The starting call length is a published city average. Time off the phone, patience, benefits, and overtime pay are examples, not city figures.")
c1, c2, c3, c4 = st.columns(4)
c1.metric("People to Schedule", f"{people:,}", help="People on the schedule for the four forecast weeks. Everyone works five days a week.")
c2.metric(f"Answered in {s.seconds} Seconds", f"{service['overall_share']:.0%}", None if s.scenario == NORMAL else f"{(service['overall_share'] - normal['overall_share']) * 100:+.0f} points vs. a normal week",
          help="Expected for the week, if calls arrive as forecast and some callers hang up. Real weeks vary more.")
c3.metric("Annual Cost", f"${year['total'] / 1e6:,.1f}M", help="Base pay, benefits, and overtime for one year.")
c4.metric("Cost per Call", f"${year['cost_per_call']:,.2f}", help="Annual cost divided by calls in the year.")
st.caption(f"The {a.target_share:.0%} target applies to every half hour and assumes nobody hangs up, so the expected result for a whole week is higher. Real weeks bring forecast errors."
           + (f" When the starting schedule was tested against {tested()['weeks']} weeks of past errors, it answered about {tested()['share']:.0%} of calls in time." if plan is saved and a == D else ""))
if s.scenario != NORMAL:
    _, more = p.people_needed(test_calls, test_a)
    wanted = int(np.ceil(more.sum() / 2 * (1 + extra) / 35 / (1 - test_a.vacancy)))
    label = "positions" if s.scenario == VACANT else "people"
    st.write(f"**{s.scenario}:** {SCENARIOS[s.scenario]} The schedule stays the same. Meeting the target in every half hour of a week like this would take about {wanted:,} full-time {label}.")

tab1, tab2, tab3, tab4, tab5 = st.tabs(["Staff and Shifts", "Expected Service", "Budget", "What Matters Most", "Method and Limits"])

with tab1:
    d, i = np.unravel_index(need.argmax(), need.shape)
    st.header("People Needed by Half Hour and Weekday")
    st.write(f"The busiest half hour starts at {clock(p.HALF_HOURS[i])} on {p.DAYS[d]}. It takes {on_phone.max():,} people on the phone, so {need.max():,} are scheduled to allow for time off the phone.")
    st.altair_chart(heatmap(need, "People Needed", ",.0f", RAMP), width="stretch")
    st.header("Recommended Schedule")
    kinds = f"{plan['full_time']:,} people on eight-hour shifts" + (f" and {plan['part_time']:,} on four-hour shifts" if plan["part_time"] else "")
    st.write(f"{kinds}. The schedule uses {plan['paid_hours']:,.0f} paid hours a week to cover {need.sum() / 2:,.0f} hours of need. "
             f"That is within {max(plan['above_floor'], 0):.1%} of the lowest number possible under these shift rules.")
    day = st.selectbox("Day", p.DAYS, key="day")
    k = p.DAYS.index(day)
    t = pd.DataFrame({"Half Hour": p.HALF_HOURS * 2, "Time": [clock(h) for h in p.HALF_HOURS] * 2, "People": np.r_[need[k], plan["on_site"][k]], "Line": ["Needed"] * 48 + ["Scheduled"] * 48})
    base = alt.Chart(t).encode(x=alt.X("Half Hour:O", axis=HOURS), y=alt.Y("People:Q", title="People at Work"), tooltip=["Time", "Line", alt.Tooltip("People:Q", format=",.0f")],
                               color=alt.Color("Line:N", scale=alt.Scale(domain=["Needed", "Scheduled"], range=["#9dc8f7", INK]), legend=alt.Legend(symbolType="square", symbolOpacity=1)))
    st.altair_chart(style((base.transform_filter("datum.Line == 'Needed'").mark_bar() + base.transform_filter("datum.Line == 'Scheduled'").mark_line(interpolate="step", strokeWidth=2))
                          .properties(height=300, title=alt.TitleParams(f"Scheduled and Needed, {day}", anchor="start", color=INK))), width="stretch")
    st.caption(f"On {day}, the schedule has {(plan['on_site'][k] - need[k]).sum() / 2:,.0f} more hours than the need, out of {plan['on_site'][k].sum() / 2:,.0f}.")
    starts = pd.DataFrame(plan["full"] + plan["part"], columns=[f"Off {p.DAYS[(x + 5) % 7][:3]} and {p.DAYS[(x + 6) % 7][:3]}" for x in range(7)])
    starts.insert(0, "Shift Start", [clock(h) for h in p.HALF_HOURS])
    starts["Total"] = starts.iloc[:, 1:].sum(axis=1)
    st.subheader("People Starting at Each Time, by Days Off")
    st.dataframe(starts[starts["Total"] > 0], hide_index=True, width="stretch")

with tab2:
    st.header("Share of Calls Answered in Time")
    st.write(f"In {'a normal week' if s.scenario == NORMAL else 'this scenario'}, this schedule should answer {service['overall_share']:.0%} of calls within {s.seconds} seconds. "
             f"The average wait is about {service['overall_wait']:.0f} seconds, and {service['overall_hang_up']:.1%} of callers hang up.")
    st.altair_chart(heatmap(service["share"], "Answered in Time", ".0%", RAMP, [0.5, 1]), width="stretch")
    st.caption("This is higher than the target in most half hours because the plan assumes nobody hangs up, rounds up to whole people, and has a few extra people where shifts overlap. Forecast errors use up part of that margin.")
    worst = pd.DataFrame({"Weekday": np.repeat(p.DAYS, 48), "Time": [clock(h) for h in p.HALF_HOURS] * 7, "Calls": test_calls.ravel(), "On the Phone": service["on_phone"].ravel(),
                          "Answered in Time": service["share"].ravel() * 100, "Average Wait (Seconds)": service["wait"].ravel()}).nsmallest(10, "Answered in Time")
    st.subheader("Ten Weakest Half Hours")
    st.dataframe(worst, hide_index=True, width="stretch", column_config={"Calls": st.column_config.NumberColumn(format="%.0f"), "On the Phone": st.column_config.NumberColumn(format="%.0f"),
                 "Answered in Time": st.column_config.NumberColumn(format="%.0f%%"), "Average Wait (Seconds)": st.column_config.NumberColumn(format="%.0f")})

with tab3:
    st.header("Annual Budget by Month")
    overtime = sum(m["overtime"] for m in year["months"])
    st.write(f"{year['positions']:,} full-time positions and {said(overtime)} of overtime cost {said(year['total'])} a year. The year follows the call pattern of 2026.")
    t = pd.DataFrame(year["months"])
    long = t.melt("month", ["base_pay", "benefits", "overtime"], "Item", "Cost").replace({"base_pay": "Base Pay", "benefits": "Benefits", "overtime": "Overtime"})
    long["Order"] = long["Item"].map({"Base Pay": 0, "Benefits": 1, "Overtime": 2})
    st.altair_chart(style(alt.Chart(long.rename(columns={"month": "Month"})).mark_bar(size=22, stroke="#ffffff", strokeWidth=1).encode(
        x=alt.X("Month:O", sort=t["month"].tolist(), title=None, axis=alt.Axis(labelAngle=0, labelExpr="slice(datum.value,0,3)")),
        y=alt.Y("Cost:Q", title="Cost", axis=alt.Axis(labelExpr=MILLIONS)), order="Order:Q",
        color=alt.Color("Item:N", scale=alt.Scale(domain=["Base Pay", "Benefits", "Overtime"], range=[BLUE, ORANGE, AQUA])),
        tooltip=["Month", "Item", alt.Tooltip("Cost:Q", format="$,.0f")]).properties(height=300)), width="stretch")
    show = t[["month", "people_needed", "base_pay", "benefits", "overtime", "total", "calls"]].copy()
    show["each"] = show["total"] / show["calls"].clip(lower=1)
    show.columns = ["Month", "People Needed", "Base Pay", "Benefits", "Overtime", "Total Cost", "Calls", "Cost per Call"]
    fmt = {c: "${:,.0f}" for c in ("Base Pay", "Benefits", "Overtime", "Total Cost")}
    st.dataframe(show.style.format({**fmt, "People Needed": "{:,.0f}", "Calls": "{:,.0f}", "Cost per Call": "${:.2f}"}), hide_index=True, width="stretch", height=458)
    st.header("Cost of Better Service")
    t = pd.DataFrame(curve).rename(columns={"target": "Service Target", "total": "Annual Cost", "positions": "Full-Time Positions"})
    across = alt.X("Service Target:Q", axis=alt.Axis(format=".0%", values=t["Service Target"].tolist(), grid=False), scale=alt.Scale(domain=[min(0.58, a.target_share - 0.02), 0.97]),
                   title=f"Share of Calls Answered in {s.seconds} Seconds")
    line = alt.Chart(t).encode(x=across, y=alt.Y("Annual Cost:Q", scale=alt.Scale(zero=False, nice=True), axis=alt.Axis(labelExpr=MILLIONS, tickCount=6)),
                               tooltip=[alt.Tooltip("Service Target:Q", format=".0%"), alt.Tooltip("Annual Cost:Q", format="$,.0f"), "Full-Time Positions"])
    mark = alt.Chart(pd.DataFrame({"Service Target": [a.target_share], "Label": [f"Your target: {a.target_share:.0%}"]})).encode(x=across)
    st.altair_chart(style(mark.mark_rule(color=MUTED, strokeDash=[6, 4], strokeWidth=1.5).encode() + mark.mark_text(align="left", dx=6, color=MUTED, fontSize=12).encode(y=alt.value(10), text="Label:N")
                          + line.mark_line(color=BLUE, strokeWidth=2) + line.mark_point(color=BLUE, filled=True, size=70, opacity=1)).properties(height=300), width="stretch")
    st.caption("The cost axis does not start at zero, so the slope looks steeper than it is. Each point has its own staffing need and budget.")

with tab4:
    st.header("What Matters Most to Cost")
    t = what_matters(a, extra)
    top = t.iloc[0]
    st.write(f"{top['Assumption']} matters most. Moving it across the range tested ({top['Change Tested']}) changes the annual cost from {said(year['total'] + top['Lower'])} to {said(year['total'] + top['Higher'])}.")
    long = t.melt(["Assumption", "Change Tested", "Swing"], ["Lower", "Higher"], "Direction", "Change in Annual Cost")
    st.altair_chart(style(alt.Chart(long).mark_bar(size=20).encode(
        x=alt.X("Change in Annual Cost:Q", axis=alt.Axis(labelExpr=MILLIONS, tickCount=7)), y=alt.Y("Assumption:N", sort=t["Assumption"].tolist(), title=None, axis=alt.Axis(labelLimit=220)),
        color=alt.Color("Direction:N", scale=alt.Scale(domain=["Lower", "Higher"], range=[AQUA, BLUE])),
        tooltip=["Assumption", "Change Tested", "Direction", alt.Tooltip("Change in Annual Cost:Q", format="$,.0f")]).properties(height=290)), width="stretch")
    show = t[["Assumption", "Change Tested", "Lower", "Higher"]].rename(columns={"Lower": "Cost Change at the Lower End", "Higher": "Cost Change at the Higher End"})
    plus = lambda v: f"{'+' if v > 0 else '-' if v < 0 else ''}${abs(round(v, -3)):,.0f}"
    st.dataframe(show.style.format({c: plus for c in show.columns[2:]}), hide_index=True, width="stretch")
    st.caption("Each bar changes one assumption and keeps the rest.")

with tab5:
    st.header("Method")
    st.markdown("""
- **Forecast:** two methods averaged together, a weekly pattern with holiday effects and a machine learning model. They use public counts through December 28, 2026. The planner uses the average week, without Martin Luther King Jr. Day.
- **Calls:** inquiries divided by 1.25, because one call can cover more than one topic.
- **People on the phone:** Erlang C, a standard formula for waiting lines. It finds the fewest people who meet the target in each half hour if nobody hangs up.
- **People to schedule:** people on the phone, divided by the share of paid time spent on the phone.
- **Shifts:** a solver finds the fewest paid hours that cover every half hour. Eight-hour shifts have a one-hour unpaid meal, five workdays, and two days off in a row. It stops after 10 seconds, so the answer can be slightly above the lowest possible.
- **Expected service:** Erlang A, a version of the formula that lets callers hang up.
- **Budget:** each month of 2026 is staffed the same way. The planner picks the number of positions with the lowest cost, with overtime of no more than 10% of regular hours in any month.""")
    st.header("Limits")
    st.markdown("""
- The public file misses some calls, so real volume is higher. The size of the gap is not known.
- Call length, time off the phone, patience, benefits, and overtime pay are assumptions. "Needed" means needed to meet the chosen target under those assumptions.
- The budget covers representatives only. It leaves out supervisors, hiring, training, phones, and space.
- Night results are less certain because the file shows an unexplained rise in late-night inquiries since late 2023.
- These results are for a call center like NYC 311. They don't show how 311 is staffed or how well it is run.""")
    st.caption("Data: 311 Call Center Inquiry and Citywide Payroll Data, NYC Open Data. Weather: NOAA National Centers for Environmental Information.")

st.divider()
st.download_button("Download the Plan in Excel", excel_report.build(a, plan, need, service, year, curve, s.scenario, APP_LINK, STATUS), "Staffing and Budget Plan.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
