"""
Staffing, scheduling, and budget math shared by the analysis and the Streamlit app.

Author: Peter Thompson

Words used here
  calls          inquiries divided by 1.25, because one call can cover more than one topic
  on the phone   people answering or waiting for a call
  scheduled      people paid to be there. Some are on a break, in training, or away.
"""
from dataclasses import asdict, dataclass, replace

import highspy
import numpy as np
from scipy import sparse

SLOTS = 48
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
HALF_HOURS = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]
TOPICS_PER_CALL = 1.25
WEEKS_PER_YEAR = 365 / 7


@dataclass(frozen=True)
class Assumptions:
    volume_change: float = 0.0        # change in calls
    missing_calls: float = 0.0        # calls added for those missing from the public file
    digital_share: float = 0.0        # share of calls moved to digital channels
    call_minutes: float = 6.0         # average call, including the work after it
    target_share: float = 0.80        # share of calls answered in time
    target_seconds: float = 30.0      # what "in time" means
    patience_minutes: float = 3.0     # average time a caller waits before hanging up
    off_phone: float = 0.30           # share of paid time not on the phone
    part_time_share: float = 0.0      # largest share of people on four-hour shifts
    vacancy: float = 0.0              # share of positions that are empty
    hourly_pay: float = 25.76         # median base salary divided by 1,820 hours
    benefits: float = 0.50            # benefits as a share of base pay
    overtime_rate: float = 1.5        # overtime pay as a multiple of base pay
    overtime_cap: float = 0.10        # most overtime in a month, as a share of regular hours

    def volume_factor(self):
        return (1 + self.volume_change) * (1 + self.missing_calls) * (1 - self.digital_share)


# ---------- queues ----------
def erlang_c(calls, minutes, staff, seconds):
    """Erlang C: nobody hangs up. Returns the share answered in time and the average wait in seconds.

    calls is the number in one half hour. staff can be an array that matches calls.
    """
    calls, staff = np.broadcast_arrays(np.asarray(calls, float), np.asarray(staff, int))
    load = calls * minutes / 30
    blocked = np.ones(load.shape)                      # Erlang B, one person at a time
    result = np.where(staff == 0, 1.0, np.nan)
    for n in range(1, int(staff.max(initial=0)) + 1):
        blocked = load * blocked / (n + load * blocked)
        result = np.where(staff == n, blocked, result)
    with np.errstate(divide="ignore", invalid="ignore"):
        wait = staff * result / (staff - load * (1 - result))
        rate = (staff - load) / (minutes * 60)
        share = 1 - wait * np.exp(-rate * seconds)
        average = wait / rate
    short = staff <= load
    share, average = np.where(short, 0.0, share), np.where(short, np.inf, average)
    none = calls <= 0
    return np.where(none, 1.0, share), np.where(none, 0.0, average)


def staff_needed(calls, minutes, share, seconds):
    """Fewest people on the phone who meet the target in each half hour, by Erlang C."""
    calls = np.asarray(calls, float)
    flat = calls.ravel()
    load = flat * minutes / 30
    need = np.where(flat > 0, 0, 0)
    blocked = np.ones(flat.shape)
    open_ = flat > 0
    n = 0
    while open_.any():
        n += 1
        blocked = load * blocked / (n + load * blocked)
        ok = n > load
        with np.errstate(divide="ignore", invalid="ignore"):
            wait = n * blocked / (n - load * (1 - blocked))
            met = ok & (1 - wait * np.exp(-(n - load) * seconds / (minutes * 60)) >= share)
        need = np.where(open_ & met, n, need)
        open_ = open_ & ~met
        if n > 5000:
            raise ValueError("The call volume is too large to staff.")
    return need.reshape(calls.shape)


def erlang_a(calls, minutes, staff, seconds, patience_minutes, points=200):
    """Erlang A: callers hang up after waiting, on average, patience_minutes.

    Returns the share of all calls answered in time, the share who hang up, and the average
    wait in seconds. It works even when there are too few people to keep up.
    """
    calls, staff = np.broadcast_arrays(np.asarray(calls, float), np.asarray(staff, int))
    shape = calls.shape
    lam = np.maximum(calls.ravel(), 1e-9) / 1800       # calls per second
    n = staff.ravel().astype(float)
    mu, theta = 1 / (minutes * 60), 1 / (patience_minutes * 60)
    load = lam / mu
    blocked = np.ones(lam.shape)                       # Erlang B with one person fewer
    result = np.where(n <= 1, 1.0, np.nan)
    for k in range(1, int(n.max(initial=0))):
        blocked = load * blocked / (k + load * blocked)
        result = np.where(n == k + 1, blocked, result)
    result = np.maximum(result, 1e-290)

    # Integrate over the wait a very patient caller would face, out to where it is negligible.
    ends = (lam / theta + 40) / np.maximum(n * mu, 1e-12)
    spare = n * mu - lam
    ends = np.where(spare > 0, np.minimum(ends, 40 / np.where(spare > 0, spare, 1)), ends)
    ends = np.maximum(ends, 1.0)
    split = np.minimum(seconds, ends)[:, None]
    u = np.linspace(0, 1, points)
    early = split * u
    late = split + (ends[:, None] - split) * u ** 2
    power = lambda x: lam[:, None] * (1 - np.exp(-theta * x)) / theta - n[:, None] * mu * x
    top = np.maximum(np.maximum(power(early).max(1), power(late).max(1)), 0)      # keeps the numbers in range

    def area(x, extra):
        density = np.exp(power(x) - extra * theta * x - top[:, None])
        return ((density[:, 1:] + density[:, :-1]) / 2 * np.diff(x, axis=1)).sum(1)
    scale = np.exp(-top)
    e = scale / result
    all_waits = area(early, 0) + area(late, 0)
    bottom = e + lam * all_waits
    share = (e + lam * area(early, 1)) / bottom
    hang_up = np.clip((scale + (lam - n * mu) * all_waits) / bottom, 0, 1)
    share, hang_up = np.where(n == 0, 0.0, share), np.where(n == 0, 1.0, hang_up)
    none = calls.ravel() <= 0
    share, hang_up = np.where(none, 1.0, np.clip(share, 0, 1)), np.where(none, 0.0, hang_up)
    return share.reshape(shape), hang_up.reshape(shape), (hang_up / theta).reshape(shape)


def paid_need(on_phone, off_phone):
    """People to schedule so that enough are on the phone after breaks, training, and absence."""
    return np.ceil(np.asarray(on_phone) / (1 - off_phone) - 1e-9).astype(int)


# ---------- shifts ----------
FULL = dict(length=16, meals=(6, 7, 8, 9), hours=35.0)     # eight hours on site, one-hour unpaid meal
PART = dict(length=8, meals=(None,), hours=20.0)           # four hours, no meal
WORKDAYS = [[(first + k) % 7 for k in range(5)] for first in range(7)]   # five days, then two off in a row


class Scheduler:
    """Find the fewest paid hours that cover the need in every half hour of a repeating week."""

    def __init__(self):
        self.full = [(s, p) for s in range(SLOTS) for p in range(7)]
        self.meal = [(d, s, m) for d in range(7) for s in range(SLOTS) for m in range(len(FULL["meals"]))]
        nf, nm = len(self.full), len(self.meal)
        self.nf, self.nm, self.np = nf, nm, nf
        rows, cols, vals = [], [], []

        def add(row, col, val):
            rows.append(row % 336); cols.append(col); vals.append(val)
        for j, (s, p) in enumerate(self.full):
            for d in WORKDAYS[p]:
                for k in range(FULL["length"]):
                    add(d * SLOTS + s + k, j, 1.0)
                for k in range(PART["length"]):
                    add(d * SLOTS + s + k, nf + nm + j, 1.0)
        for j, (d, s, m) in enumerate(self.meal):
            for k in (0, 1):
                add(d * SLOTS + s + FULL["meals"][m] + k, nf + j, -1.0)
        self.cover = sparse.csr_matrix((vals, (rows, cols)), shape=(336, nf + nm + nf))
        rows, cols, vals = [], [], []
        for j, (s, p) in enumerate(self.full):
            for d in WORKDAYS[p]:
                rows.append(d * SLOTS + s); cols.append(j); vals.append(1.0)
        for j, (d, s, m) in enumerate(self.meal):
            rows.append(d * SLOTS + s); cols.append(nf + j); vals.append(-1.0)
        self.meals_match = sparse.csr_matrix((vals, (rows, cols)), shape=(336, nf + nm + nf))
        self.hours = np.concatenate([np.full(nf, FULL["hours"]), np.zeros(nm), np.full(nf, PART["hours"])])

    def _run(self, need, share, top, seconds, gap, whole, start=None):
        limit = sparse.csr_matrix(np.concatenate([np.full(self.nf, -share), np.zeros(self.nm), np.full(self.np, 1 - share)]))
        a = sparse.vstack([self.cover, self.meals_match, limit]).tocsr()
        lp = highspy.HighsLp()
        lp.num_col_, lp.num_row_ = a.shape[1], a.shape[0]
        lp.col_cost_, lp.col_lower_, lp.col_upper_ = self.hours, np.zeros(a.shape[1]), top
        lp.row_lower_ = np.concatenate([need, np.zeros(336), [-np.inf]])
        lp.row_upper_ = np.concatenate([np.full(336, np.inf), np.zeros(336), [0.0]])
        lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise
        lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = a.indptr, a.indices, a.data
        if whole:
            lp.integrality_ = [highspy.HighsVarType.kInteger] * a.shape[1]
        h = highspy.Highs()
        for name, value in dict(output_flag=False, time_limit=float(seconds), mip_rel_gap=gap, threads=2, random_seed=311).items():
            h.setOptionValue(name, value)
        h.passModel(lp)
        if start is not None:
            guess = highspy.HighsSolution()
            guess.col_value = list(start)
            h.setSolution(guess)
        h.run()
        return h if h.getInfo().primal_solution_status == 2 else None

    def fewest_hours(self, need, part_time_share=0.0):
        """The lowest paid hours possible if people could be split. No whole schedule can beat it."""
        need = np.asarray(need, float).reshape(336)
        h = self._run(need, part_time_share, self._top(need, part_time_share), 20, 0, False)
        return None if h is None else float(h.getInfo().objective_function_value)

    def _top(self, need, share):
        top = np.full(self.nf + self.nm + self.np, max(need.max() * 2, 1.0))
        if share <= 0:
            top[self.nf + self.nm:] = 0
        return top

    def solve(self, need, part_time_share=0.0, seconds=10, gap=0.004, spare=0.05, starts=None, better_than=None):
        """need is a 7 by 48 table of people to have on site. Returns None if no schedule fits.

        First allow fractions of people, which solves at once and gives a floor. Then keep the
        shifts that cost little or nothing extra there, and find whole people among those.
        starts limits the shift start times, as a list of half hours from 0 to 47.
        better_than is a schedule that already fits. The search starts there, so the result never needs more hours.
        """
        need = np.asarray(need, float).reshape(336)
        top = self._top(need, part_time_share)
        if starts is not None:
            allowed = np.isin([s for s, _ in self.full], list(starts))
            top = top * np.concatenate([allowed, np.ones(self.nm), allowed])
        first = self._run(need, part_time_share, top, 20, 0, False)
        if first is None:
            return None
        floor = first.getInfo().objective_function_value
        if spare is not None:
            extra = np.array(first.getSolution().col_dual)
            drop = extra > spare
            drop[self.nf:self.nf + self.nm] = False
            top = np.where(drop, 0, top)
        guess = None
        if better_than is not None:
            guess = np.concatenate([np.ravel(better_than[k]) for k in ("full", "meal", "part")]).astype(float)
            top = np.maximum(top, guess)
        h = self._run(need, part_time_share, top, seconds, gap, True, guess)
        if h is None:
            return None
        x = np.rint(h.getSolution().col_value)
        full, meal, part = x[:self.nf], x[self.nf:self.nf + self.nm], x[self.nf + self.nm:]
        hours = float(self.hours @ x)
        return dict(full=full.reshape(SLOTS, 7).astype(int), part=part.reshape(SLOTS, 7).astype(int),
                    meal=meal.reshape(7, SLOTS, -1).astype(int), on_site=(self.cover @ x).reshape(7, SLOTS).round().astype(int),
                    full_time=int(full.sum()), part_time=int(part.sum()), paid_hours=hours, floor=float(floor),
                    above_floor=hours / floor - 1, seconds=float(h.getRunTime()))


# ---------- a whole plan ----------
def demand(week, a):
    """Calls in each half hour of the week: inquiries divided by 1.25, then changed as asked."""
    return np.asarray(week, float) / TOPICS_PER_CALL * a.volume_factor()


def people_needed(calls, a):
    on_phone = staff_needed(calls, a.call_minutes, a.target_share, a.target_seconds)
    return on_phone, paid_need(on_phone, a.off_phone)


def expected_service(calls, on_site, a):
    """Expected results for a schedule, by Erlang A. Vacant positions thin every shift equally."""
    phones = np.asarray(on_site, float) * (1 - a.vacancy) * (1 - a.off_phone)
    low = np.floor(phones + 1e-9)
    part = phones - low
    one = erlang_a(calls, a.call_minutes, low, a.target_seconds, a.patience_minutes)
    two = erlang_a(calls, a.call_minutes, low + 1, a.target_seconds, a.patience_minutes)
    share, hang_up, wait = [x * (1 - part) + y * part for x, y in zip(one, two)]
    total = max(np.sum(calls), 1e-9)
    return dict(share=share, hang_up=hang_up, wait=wait, on_phone=phones,
                overall_share=float(np.sum(share * calls) / total), overall_hang_up=float(np.sum(hang_up * calls) / total),
                overall_wait=float(np.sum(wait * calls) / total))


def monthly_hours(months, a, extra):
    """Paid hours needed in each month. extra is how far the best schedule runs above the need."""
    rows = []
    for m in months:
        calls = demand(m["week"], a)
        _, need = people_needed(calls, a)
        weeks = m["days"] / 7
        rows.append(dict(month=m["month"], weeks=weeks, calls=float(calls.sum() * weeks * m["actual_share"]), hours=float(need.sum() / 2 * (1 + extra) * weeks)))
    return rows


def budget(rows, a, positions=None):
    """Cost by month. Without a number of positions, find the one with the lowest cost.

    Regular staff are paid all year. Overtime covers busier months, up to the monthly limit.
    """
    def cost(people):
        out, total, fits = [], 0.0, True
        for r in rows:
            regular = people * 35 * r["weeks"]
            extra = max(r["hours"] - regular, 0.0)
            fits &= extra <= a.overtime_cap * regular + 1e-6
            line = dict(month=r["month"], calls=r["calls"], hours_needed=r["hours"], people_needed=r["hours"] / (35 * r["weeks"]),
                        regular_hours=regular, overtime_hours=extra, base_pay=regular * a.hourly_pay,
                        benefits=regular * a.hourly_pay * a.benefits, overtime=extra * a.hourly_pay * a.overtime_rate)
            line["total"] = line["base_pay"] + line["benefits"] + line["overtime"]
            total += line["total"]
            out.append(line)
        return out, total, fits
    if positions is None:
        most = int(np.ceil(max(r["hours"] / (35 * r["weeks"]) for r in rows)))
        least = max(int(min(r["hours"] / (35 * r["weeks"]) for r in rows) / (1 + a.overtime_cap)), 0)
        options = [(cost(n), n) for n in range(least, most + 1)]
        options = [((lines, total), n) for (lines, total, fits), n in options if fits]
        (lines, total), positions = min(options, key=lambda o: (round(o[0][1], 2), -o[1]))
    else:
        lines, total, _ = cost(positions)
    calls = sum(r["calls"] for r in rows)
    return dict(positions=int(positions), months=lines, total=total, calls=calls, cost_per_call=total / calls if calls else 0.0)


def service_curve(months, a, extra, targets=(0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95)):
    """Annual positions and cost for a range of service targets."""
    out = []
    for t in targets:
        b = budget(monthly_hours(months, replace(a, target_share=t), extra), a)
        out.append(dict(target=t, positions=b["positions"], total=b["total"], cost_per_call=b["cost_per_call"]))
    return out
