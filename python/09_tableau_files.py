"""
Write the files the Tableau dashboard reads.

Author: Peter Thompson

  calls.csv      inquiries by date, half hour, and topic group, with zeros kept and file breaks left out
  daily.csv      inquiries each day, the usual level, and the weather
  surges.csv     the ten busiest days compared with usual, with the topic that grew the most
  weather.csv    average change in inquiries on cold, snowy, hot, and ordinary days

The usual level is the middle value of the same weekday and half hour in the four weeks before and after.
Usage: python python/09_tableau_files.py
"""
import numpy as np
import pandas as pd

import forecast_tools as ft

RAW, OUT = ft.ROOT / "data" / "raw", ft.DATA


def save(d, name):
    d.to_csv(OUT / name, index=False, lineterminator="\n", date_format="%Y-%m-%d")
    print(f"{name}: {len(d):,} lines")


hh = pd.read_csv(OUT / "half_hours.csv", parse_dates=["call_date"])
gap = hh[hh["in_gap"] == "t"]
t = pd.read_csv(RAW / "topic_group_half_hours.csv", parse_dates=["call_date"])
grid = t.pivot_table(index=["call_date", "half_hour"], columns="topic_group", values="inquiries", aggfunc="sum", fill_value=0)
grid = grid.reindex(pd.MultiIndex.from_frame(hh[["call_date", "half_hour"]]), fill_value=0)
assert grid.values.sum() == hh["inquiries"].sum()
grid = grid.drop(pd.MultiIndex.from_frame(gap[["call_date", "half_hour"]]))
calls = grid.stack().rename("Inquiries").reset_index()
calls.columns = ["Date", "Half Hour", "Topic Group", "Inquiries"]
save(calls, "calls.csv")

day = hh.groupby("call_date").agg(Inquiries=("inquiries", "sum"), Usual=("usual_inquiries", "sum"), Gap=("in_gap", lambda s: (s == "t").sum()))
w = pd.read_csv(RAW / "weather.csv", parse_dates=["call_date"]).set_index("call_date")
day = day.join(w)
clock_change = day.index.month.isin([3]) & (day.index.day_of_week == 6) & (day["Gap"] == 2)
day = day[(day["Gap"] == 0) | clock_change]
day["Change from Usual"] = day["Inquiries"] / day["Usual"] - 1
day["Holiday"] = ft.special_days(day.index)
out = day.reset_index().rename(columns={"call_date": "Date", "Usual": "Usual Inquiries", "rain_inches": "Rain (Inches)", "snow_inches": "Snow (Inches)",
                                        "high_f": "High (°F)", "low_f": "Low (°F)"}).drop(columns="Gap")
save(out.round({"Change from Usual": 4}), "daily.csv")

top = day.nlargest(10, "Change from Usual")
topics = pd.read_csv(RAW / "daily_topic_counts.csv", parse_dates=["call_date"])
rows = []
for d, r in top.iterrows():
    near = [d + pd.Timedelta(days=7 * k) for k in (-4, -3, -2, -1, 1, 2, 3, 4)]
    near = [n for n in near if n in day.index]
    now = topics[topics["call_date"] == d].set_index("topic")["inquiries"]
    usual = topics[topics["call_date"].isin(near)].pivot_table(index="topic", columns="call_date", values="inquiries", aggfunc="sum", fill_value=0).median(axis=1)
    more = now.sub(usual, fill_value=0).nlargest(1)
    rows.append({"Date": d, "Weekday": d.day_name(), "Inquiries": int(r["Inquiries"]), "Usual Inquiries": r["Usual"], "Change from Usual": round(r["Change from Usual"], 4),
                 "Topic That Grew Most": more.index[0], "Extra Inquiries on That Topic": round(more.iloc[0]), "Snow (Inches)": r["snow_inches"], "Low (°F)": r["low_f"], "High (°F)": r["high_f"]})
save(pd.DataFrame(rows), "surges.csv")

plain = day[(day["Holiday"] == "") & day["low_f"].notna()]
kinds = {"Low of 15°F or Less": plain["low_f"] <= 15, "Four Inches of Snow or More": plain["snow_inches"] >= 4, "High of 93°F or More": plain["high_f"] >= 93,
         "Rain of 1.5 Inches or More": plain["rain_inches"] >= 1.5}
other = ~np.logical_or.reduce(list(kinds.values()))
kinds["All Other Days"] = other
save(pd.DataFrame([{"Kind of Day": k, "Days": int(m.sum()), "Average Change from Usual": round(plain.loc[m, "Change from Usual"].mean(), 4)} for k, m in kinds.items()]), "weather.csv")
print(pd.DataFrame(rows).to_string())
print(pd.read_csv(OUT / "weather.csv").to_string())

# ---------- long versions that Tableau can draw as lines ----------
TAB = OUT / "tableau"
TAB.mkdir(exist_ok=True)
hour = lambda s: s.str[:2].astype(int) + s.str[3:].astype(int) / 60

c = calls.assign(Hour=hour(calls["Half Hour"]))
c.to_csv(TAB / "calls.csv", index=False, lineterminator="\n", date_format="%Y-%m-%d", float_format="%.1f")
out[["Date", "Inquiries", "Usual Inquiries", "Change from Usual"]].to_csv(TAB / "daily.csv", index=False, lineterminator="\n", date_format="%Y-%m-%d", float_format="%.4f")

s = pd.DataFrame(rows)
s["Day"] = s["Date"].dt.strftime("%b ") + s["Date"].dt.day.astype(str) + s["Date"].dt.strftime(", %Y (%a)")
short = {"Heat or Hot Water Complaint in a Residential Building": "Heat or Hot Water", "Parking Ticket or Camera Violation Status": "Parking Ticket Status",
         "Trash, Recycling, and Compost Collection": "Trash Collection", "Trash, Recycling, and Compost Bins": "Trash and Compost Bins",
         "Street, Highway, Bridge, and Tunnel Closures": "Street Closures", "Fire Hydrant Complaint": "Fire Hydrants"}
s["Main Topic"] = s["Topic That Grew Most"].replace(short)
s["Rank"] = range(1, len(s) + 1)
s[["Rank", "Day", "Main Topic", "Inquiries", "Change from Usual"]].to_csv(TAB / "surges.csv", index=False, lineterminator="\n")
pd.read_csv(OUT / "weather.csv").to_csv(TAB / "weather.csv", index=False, lineterminator="\n")

f = pd.read_csv(OUT / "forecast.csv")
both = f[f["Actual"].notna() | (f["Date"] >= "2027-01-01")].assign(Week=lambda d: pd.to_datetime(d["Date"]).dt.to_period("W-SUN").dt.start_time)
w = both.groupby("Week").agg(Forecast=("Estimate", "sum"), Actual=("Actual", "sum"), n=("Estimate", "size"))
w = w[["Forecast", "Actual"]].div(w["n"] / 48, axis=0).reset_index()
saved = w["Week"] >= "2027-01-01"          # not started yet, so there is nothing to compare it with
w = pd.concat([w[~saved].melt("Week", var_name="Series", value_name="Inquiries per Day"),
               w[saved].drop(columns="Actual").rename(columns={"Forecast": "Saved Forecast"}).melt("Week", var_name="Series", value_name="Inquiries per Day")])
w.to_csv(TAB / "weekly.csv", index=False, lineterminator="\n", date_format="%Y-%m-%d", float_format="%.1f")
f = f.melt(["Date", "Half Hour"], ["Estimate", "Lower Limit", "Upper Limit", "Actual"], "Series", "Inquiries").dropna()
f["Series"] = f["Series"].replace({"Estimate": "Forecast"}).mask((f["Series"] == "Estimate") & (f["Date"] >= "2027-01-01"), "Saved Forecast")
f.assign(Hour=hour(f["Half Hour"]))[["Date", "Half Hour", "Hour", "Series", "Inquiries"]].to_csv(TAB / "forecast.csv", index=False, lineterminator="\n", float_format="%.1f")

b = pd.read_csv(OUT / "backtest.csv")
b = b[(b["period"] >= "2026-01-01") & b["measure"].isin(["Error by Half Hour", "Error by Day"])]
b = b.groupby(["method", "measure"])["value"].mean().reset_index()
b.columns = ["Method", "Measure", "Average Error"]
b.to_csv(TAB / "backtest.csv", index=False, lineterminator="\n", float_format="%.4f")

g = pd.read_csv(OUT / "staffing.csv")
g["Hour"] = hour(g["Half Hour"])
g.melt(["Date", "Weekday", "Half Hour", "Hour"], ["Needed", "Scheduled"], "Series", "People").to_csv(TAB / "coverage.csv", index=False, lineterminator="\n", float_format="%.1f")
m = pd.read_csv(OUT / "service_cost.csv")
m.assign(**{"Annual Cost": m["Annual Cost"] / 1e6}).to_csv(TAB / "service_cost.csv", index=False, lineterminator="\n")          # costs in millions
m = pd.read_csv(OUT / "budget.csv")
m.assign(Month=m["Month"].str[:3], Amount=m["Amount"] / 1e6).to_csv(TAB / "budget.csv", index=False, lineterminator="\n")
