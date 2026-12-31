"""Checks on the queue formulas, shifts, and budget. Author: Peter Thompson"""
import json
import math
from dataclasses import replace

import numpy as np
import pytest

import planner as p
from conftest import ROOT

A = p.Assumptions()


@pytest.fixture(scope="module")
def need():
    hours = np.arange(48)
    calls = 12 + 60 * np.exp(-((hours - 23) / 8) ** 2)
    return p.people_needed(np.vstack([calls * f for f in (1, 1, .97, .95, .9, .5, .45)]), A)[1]


@pytest.fixture(scope="module")
def plan(need):
    return p.Scheduler().solve(need, seconds=8)


def by_hand(load, n):
    """Erlang C written out from its textbook formula."""
    top = load ** n / math.factorial(n) * n / (n - load)
    return top / (sum(load ** k / math.factorial(k) for k in range(n)) + top)


@pytest.mark.parametrize("calls,n", [(10, 3), (50, 12), (100, 24), (250, 55)])
def test_erlang_c_matches_the_textbook(calls, n):
    load = calls * 6 / 30
    share, wait = p.erlang_c(calls, 6, n, 30)
    assert share == pytest.approx(1 - by_hand(load, n) * math.exp(-(n - load) * 30 / 360), abs=1e-9)
    assert wait == pytest.approx(by_hand(load, n) * 360 / (n - load), rel=1e-9)


def test_staff_needed_is_the_smallest_that_works():
    calls = np.array([1, 7, 40, 180, 430.0])
    n = p.staff_needed(calls, 6, 0.8, 30)
    assert (p.erlang_c(calls, 6, n, 30)[0] >= 0.8).all()
    assert (p.erlang_c(calls, 6, n - 1, 30)[0] < 0.8).all()


def test_erlang_a_agrees_with_erlang_c_when_callers_never_hang_up():
    assert p.erlang_a(100, 6, 24, 30, 5000)[0] == pytest.approx(p.erlang_c(100, 6, 24, 30)[0], abs=1e-3)


def test_erlang_a_balances_calls_in_and_out():
    """Calls that do not hang up must equal the work people finish, so nobody finishes more than they can."""
    calls, n = np.array([420.0, 420, 100, 3000]), np.array([80, 95, 15, 200])
    share, hang, wait = p.erlang_a(calls, 6, n, 30, 3)
    assert ((1 - hang) * calls * 6 / 30 <= n + 1e-6).all()
    assert (share <= 1 - hang + 1e-6).all() and np.isfinite(wait).all()


def test_paid_need_covers_time_off_the_phone():
    assert p.paid_need([7, 70, 98], 0.30).tolist() == [10, 100, 140]


def test_schedule_covers_every_half_hour(need, plan):
    assert (plan["on_site"] >= need).all()


def test_schedule_follows_the_shift_rules(need, plan):
    """Rebuild the head count from the shifts themselves, without the solver's own table."""
    here = np.zeros(336, int)
    for s in range(48):
        for d in range(7):
            for k in range(5):
                for h in range(16):
                    here[((d + k) % 7 * 48 + s + h) % 336] += plan["full"][s, d]
    for d in range(7):
        for s in range(48):
            assert plan["meal"][d, s].sum() == sum(plan["full"][s, (d - k) % 7] for k in range(5))
            for m, first in enumerate(p.FULL["meals"]):
                for h in (0, 1):
                    here[(d * 48 + s + first + h) % 336] -= plan["meal"][d, s, m]
    assert (here.reshape(7, 48) == plan["on_site"]).all()
    assert plan["paid_hours"] == 35 * plan["full_time"]
    assert plan["on_site"].sum() / 2 == plan["paid_hours"]
    assert 0 <= plan["above_floor"] < 0.10      # whole people cost more in a small center


def test_part_time_share_is_respected(need):
    r = p.Scheduler().solve(need, part_time_share=0.2, seconds=8)
    assert r["part_time"] <= 0.2 * (r["part_time"] + r["full_time"]) + 1e-9
    assert (r["on_site"] >= need).all()


def test_allowing_part_time_never_needs_more_hours(need, plan):
    r = p.Scheduler().solve(need, part_time_share=0.2, seconds=8, better_than=plan)
    assert r["paid_hours"] <= plan["paid_hours"]
    assert (r["on_site"] >= need).all()


def test_budget_adds_up_and_respects_the_overtime_limit():
    week = np.full((7, 48), 100.0)
    months = [dict(month=str(i), days=30, week=week * f, actual_share=1.0) for i, f in enumerate((1, 1.1, 0.9))]
    b = p.budget(p.monthly_hours(months, A, 0.02), A)
    assert b["total"] == pytest.approx(sum(m["base_pay"] + m["benefits"] + m["overtime"] for m in b["months"]))
    for m in b["months"]:
        assert m["regular_hours"] + m["overtime_hours"] >= m["hours_needed"] - 1e-6
        assert m["overtime_hours"] <= A.overtime_cap * m["regular_hours"] + 1e-6


def test_more_calls_or_longer_calls_never_need_fewer_people():
    calls = np.linspace(1, 400, 60)
    base = p.staff_needed(calls, 6, 0.8, 30)
    assert (p.staff_needed(calls * 1.1, 6, 0.8, 30) >= base).all()
    assert (p.staff_needed(calls, 7, 0.8, 30) >= base).all()
    assert (p.staff_needed(calls, 6, 0.9, 30) >= base).all()


def test_zero_calls_need_nobody():
    assert p.staff_needed(np.zeros((7, 48)), 6, 0.8, 30).sum() == 0
    assert p.erlang_a(0, 6, 0, 30, 3)[0] == 1


def test_saved_default_schedule_fits_the_saved_forecast():
    import pandas as pd
    week = pd.read_csv(ROOT / "app" / "data" / "forecast_week.csv", index_col=0).values
    saved = json.load(open(ROOT / "app" / "data" / "default_schedule.json"))
    _, need = p.people_needed(p.demand(week, A), A)
    assert (np.array(saved["on_site"]) >= need).all()
    assert sum(map(sum, saved["full"])) == saved["full_time"]
