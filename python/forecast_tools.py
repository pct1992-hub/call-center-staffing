"""Shared forecasting functions: the simple average, the pattern method, and LightGBM.
Author: Peter Thompson

Every method sees only what is known when the schedule is made. The last known day is 14 days
before the first day of the forecast, so each forecast looks 14 to 41 days ahead.
"""
import warnings
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
LEAD = 14           # days from the last known day to the first forecast day
WEEKS = 4           # length of the forecast
HALF_HOURS = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]
SEED = 311


# ---------- data and calendar ----------
def load_history():
    """Return a table of days by half hours. Breaks in the file are missing, not zero."""
    d = pd.read_csv(DATA / "half_hours.csv", parse_dates=["call_date"])
    d["inquiries"] = d["inquiries"].astype(float).where(d["in_gap"] == "f")
    return d.pivot(index="call_date", columns="half_hour", values="inquiries")[HALF_HOURS]


def nth_weekday(year, month, weekday, n):
    days = pd.date_range(f"{year}-{month:02d}-01", periods=31)
    days = days[(days.month == month) & (days.day_of_week == weekday)]
    return days[n - 1] if n > 0 else days[n]


def holidays(first=2021, last=2028):
    """City holidays. When one falls on a Sunday, the Monday after counts too.

    A Friday before a Saturday holiday is not included. The counts on those Fridays
    (November 10, 2023 and July 3, 2026) were as high as on any other Friday.
    """
    found = {}
    for y in range(first, last + 1):
        fixed = {"New Year's Day": (1, 1), "Juneteenth": (6, 19), "Independence Day": (7, 4),
                 "Veterans Day": (11, 11), "Christmas Day": (12, 25)}
        for name, (m, d) in fixed.items():
            day = pd.Timestamp(y, m, d)
            found[day] = name
            if day.weekday() == 6:
                found[day + pd.Timedelta(days=1)] = name
        found[nth_weekday(y, 1, 0, 3)] = "Martin Luther King Jr. Day"
        found[nth_weekday(y, 2, 0, 3)] = "Presidents' Day"
        found[nth_weekday(y, 5, 0, -1)] = "Memorial Day"
        found[nth_weekday(y, 9, 0, 1)] = "Labor Day"
        found[nth_weekday(y, 10, 0, 2)] = "Columbus and Indigenous Peoples' Day"
        found[nth_weekday(y, 11, 0, 1) + pd.Timedelta(days=1)] = "Election Day"
        found[nth_weekday(y, 11, 3, 4)] = "Thanksgiving Day"
    return pd.Series(found).sort_index()


HOLIDAYS = holidays()
NEAR = {}           # days beside the big holidays that also run lower than usual
for _day, _name in HOLIDAYS.items():
    if _name == "Thanksgiving Day":
        NEAR[_day + pd.Timedelta(days=1)] = "Day after Thanksgiving"
    if _name == "Christmas Day" and _day.day == 25:
        NEAR[_day - pd.Timedelta(days=1)] = "Christmas Eve"
        NEAR[_day + pd.Timedelta(days=6)] = "New Year's Eve"


def special_days(index):
    names = pd.Series(index.map(lambda d: HOLIDAYS.get(d) or NEAR.get(d) or ""), index=index)
    return names


# ---------- pieces used by more than one method ----------
def recent_mean(Y, last_known, days, weeks, skip=None):
    """Average of the same weekday and half hour over the last few weeks."""
    out = np.empty((len(days), 48))
    values, start = Y.values, Y.index[0]
    end = (last_known - start).days
    for wd in range(7):
        rows = [r for r in range(end, end - 7 * (weeks + 6), -1)
                if r >= 0 and (start + pd.Timedelta(days=r)).weekday() == wd]
        if skip is not None:
            rows = [r for r in rows if not skip[r]] or rows
        rows = rows[:weeks]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            avg = np.nanmean(values[rows], axis=0)
        out[days.day_of_week == wd] = np.nan_to_num(avg, nan=np.nanmean(avg))
    return out


def smooth(a):
    """Blend each half hour with its neighbors to calm random noise."""
    left, right = np.roll(a, 1, axis=1), np.roll(a, -1, axis=1)
    return 0.25 * left + 0.5 * a + 0.25 * right


def forecast_days(last_known):
    return pd.date_range(last_known + pd.Timedelta(days=LEAD), periods=7 * WEEKS)


# ---------- method 1: the simple average ----------
def simple_average(Y, last_known, weeks=4):
    return recent_mean(Y, last_known, forecast_days(last_known), weeks)


# ---------- method 2: daily and weekly pattern (Holt-Winters) ----------
def holiday_effects(Y, last_known):
    """How each holiday compares with the same weekday in the weeks around it, from past years."""
    total = Y.mean(axis=1) * 48
    names = special_days(Y.index)
    known = Y.index <= last_known
    ratios = {}
    for day in Y.index[known & (names != "").values]:
        near = [day + pd.Timedelta(days=7 * k) for k in (-3, -2, -1, 1, 2, 3)]
        near = [n for n in near if n in total.index and n <= last_known and names[n] == ""]
        if len(near) >= 2 and total[day] > 0:
            ratios.setdefault(names[day], []).append(total[day] / total[near].median())
    return {k: float(np.median(v)) for k, v in ratios.items()}


def pattern_method(Y, last_known, history=365):
    """Holt-Winters for the daily total, then the usual share of each half hour."""
    days = forecast_days(last_known)
    past = Y.loc[last_known - pd.Timedelta(days=history - 1):last_known]
    total = past.mean(axis=1) * 48
    odd = (special_days(past.index) != "").values | past.isna().any(axis=1).values
    typical = total.mask(odd).groupby(past.index.day_of_week).transform(lambda s: s.rolling(9, center=True, min_periods=1).median())
    clean = total.mask(odd, typical).ffill().bfill()
    clean.index.freq = "D"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(clean, trend=None, seasonal="mul", seasonal_periods=7,
                                   initialization_method="estimated").fit()
    ahead = np.asarray(fit.forecast(LEAD - 1 + 7 * WEEKS))[LEAD - 1:]
    effects = holiday_effects(Y, last_known)
    names = special_days(days)
    ahead = ahead * np.array([effects.get(n, 1.0) for n in names])
    skip = (special_days(Y.index) != "").values
    shares = smooth(recent_mean(Y, last_known, days, 8, skip))
    return ahead[:, None] * shares / shares.sum(axis=1, keepdims=True)


# ---------- method 3: LightGBM ----------
FEATURES = ["half_hour", "weekday", "day_of_year", "days_ahead", "holiday", "after_holiday", "before_holiday",
            "level", "level_change", "year_ago_change", "slot_change", "tax_due"]
SETTINGS = dict(objective="poisson", learning_rate=0.05, num_leaves=31, min_data_in_leaf=300, feature_fraction=0.8,
                bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0, max_cat_to_onehot=20, verbosity=-1, seed=SEED,
                deterministic=True, force_col_wise=True, num_threads=4)
HOLIDAY_CODES = {n: i + 1 for i, n in enumerate(sorted(set(HOLIDAYS) | set(NEAR.values())))}


def model_rows(Y, last_known, with_target=True):
    """One line per half hour for the forecast made on last_known, using nothing later."""
    days = forecast_days(last_known)
    if with_target:
        days = days[days <= Y.index[-1]]
    if len(days) == 0:
        return None
    names_all = special_days(Y.index)
    skip = (names_all != "").values
    base = smooth(recent_mean(Y, last_known, days, 6, skip))
    recent = smooth(recent_mean(Y, last_known, days, 2, skip))
    total = (Y.mean(axis=1) * 48).mask(skip)
    level = total.loc[last_known - pd.Timedelta(days=27):last_known].mean()
    before = total.loc[last_known - pd.Timedelta(days=83):last_known - pd.Timedelta(days=28)].mean()
    year = pd.Timedelta(days=364)
    old_level = total.loc[last_known - year - pd.Timedelta(days=41):last_known - year].mean()
    rows = []
    for i, day in enumerate(days):
        old = total.loc[day - year - pd.Timedelta(days=10):day - year + pd.Timedelta(days=10)].mean()
        name = HOLIDAYS.get(day) or NEAR.get(day) or ""
        r = pd.DataFrame({
            "half_hour": np.arange(48), "weekday": day.weekday(), "day_of_year": day.day_of_year,
            "days_ahead": (day - last_known).days, "holiday": HOLIDAY_CODES.get(name, 0),
            "after_holiday": int((day - pd.Timedelta(days=1)) in HOLIDAYS.index),
            "before_holiday": int((day + pd.Timedelta(days=1)) in HOLIDAYS.index),
            "level": level, "level_change": level / before, "year_ago_change": old / old_level,
            "slot_change": (recent[i] + 3) / (base[i] + 3),
            "tax_due": int(day.month in (1, 4, 7, 10) and day.day <= 5),
            "base": np.maximum(base[i], 0.5), "call_date": day, "last_known": last_known})
        if with_target:
            r["inquiries"] = Y.loc[day].values
        rows.append(r)
    return pd.concat(rows, ignore_index=True)


def training_table(Y, first="2023-01-02"):
    """Forecast lines for a new forecast made every week since 2023."""
    dates = pd.date_range(first, Y.index[-1] - pd.Timedelta(days=LEAD), freq="7D")
    table = pd.concat([model_rows(Y, d) for d in dates], ignore_index=True)
    return table.dropna(subset=["inquiries"])


def fit_lightgbm(table, last_known, rounds=500, half_life=365, **changes):
    t = table[table["call_date"] <= last_known]
    age = (last_known - t["call_date"]).dt.days.values
    data = lgb.Dataset(t[FEATURES], t["inquiries"], init_score=np.log(t["base"].values),
                       weight=0.5 ** (age / half_life), categorical_feature=["holiday"], free_raw_data=False)
    return lgb.train({**SETTINGS, **changes}, data, num_boost_round=rounds)


def lightgbm_method(Y, last_known, table, rounds=500, half_life=365, **changes):
    model = fit_lightgbm(table, last_known, rounds, half_life, **changes)
    rows = model_rows(Y, last_known, with_target=False)
    out = np.exp(model.predict(rows[FEATURES], raw_score=True)) * rows["base"].values
    return out.reshape(-1, 48)


# ---------- scoring ----------
def scores(actual, forecast):
    """Error as a share of all inquiries, for half hours and days, and the bias."""
    ok = ~np.isnan(actual)
    a, f = np.where(ok, actual, 0), np.where(ok, forecast, 0)
    whole = ok.all(axis=1)
    cut = np.quantile(f[ok], 0.90)
    busy = ok & (forecast >= cut)
    return {"Error by Half Hour": np.abs(a - f).sum() / a.sum(),
            "Error by Day": np.abs(a.sum(1) - f.sum(1))[whole].sum() / a[whole].sum(),
            "Bias": (f.sum() - a.sum()) / a.sum(),
            "Error in Busiest Half Hours": np.abs(a - f)[busy].sum() / a[busy].sum(),
            "Bias in Busiest Half Hours": (f - a)[busy].sum() / a[busy].sum()}


# ---------- a range around each forecast ----------
PARTS = {"Night": range(0, 14), "Morning": range(14, 24), "Afternoon": range(24, 36), "Evening": range(36, 48)}


def part_of_day(half_hour):
    slot = pd.Series(half_hour).map({h: i for i, h in enumerate(HALF_HOURS)})
    name = {i: p for p, r in PARTS.items() for i in r}
    return slot.map(name).values


def day_type(dates):
    d = pd.DatetimeIndex(dates)
    special = np.array([(x in HOLIDAYS.index) or (x in NEAR) for x in d])
    return np.where(special, "Holiday", np.where(d.day_of_week >= 5, "Weekend", "Weekday"))


def range_table(past, low=0.10, high=0.90):
    """How far actual counts fell from past forecasts, as a ratio, by part of day and type of day."""
    p = past.dropna(subset=["actual"])
    ratio = p["actual"] / p["forecast"]
    keys = [part_of_day(p["half_hour"]), day_type(p["call_date"])]
    t = ratio.groupby(keys).quantile([low, high]).unstack()
    t.columns = ["low", "high"]
    everyday = ratio.groupby(keys[0]).quantile([low, high]).unstack()
    return t, everyday


def add_range(rows, tables):
    t, everyday = tables
    keys = list(zip(part_of_day(rows["half_hour"]), day_type(rows["call_date"])))
    pick = [t.loc[k] if k in t.index else pd.Series(everyday.loc[k[0]].values, index=["low", "high"]) for k in dict.fromkeys(keys)]
    look = dict(zip(dict.fromkeys(keys), pick))
    low = np.array([look[k]["low"] for k in keys]) * rows["forecast"].values
    high = np.array([look[k]["high"] for k in keys]) * rows["forecast"].values
    return low, high
