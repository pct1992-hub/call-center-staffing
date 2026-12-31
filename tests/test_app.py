"""Runs the app without a browser and tries every input. Author: Peter Thompson"""
import io

import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from conftest import ROOT

FILE = str(ROOT / "app" / "streamlit_app.py")


def start():
    at = AppTest.from_file(FILE, default_timeout=60).run()
    assert not at.exception
    return at


def results(at):
    return [m.value for m in at.metric]


def update(at):
    next(b for b in at.button if b.label == "Update the Plan").click()
    at.run()
    assert not at.exception
    return results(at)


CHANGES = {"volume": 20, "missing": 25, "digital": 10, "minutes": 7.0, "target": 90, "seconds": 60, "patience": 5.0, "off": 35,
           "benefits": 40, "overtime": 2.0}


@pytest.mark.parametrize("key,value", CHANGES.items())
def test_each_slider_changes_the_results_and_reset_restores_them(key, value):
    at = start()
    first = results(at)
    at.slider(key=key).set_value(value)
    assert update(at) != first
    next(b for b in at.button if b.label.startswith("Reset")).click()
    at.run()
    assert results(at) == first


def test_pay_limit_and_part_time():
    at = start()
    first = results(at)
    at.number_input(key="pay").set_value(30.0)
    now = update(at)
    assert now[0] == first[0] and now[2] != first[2]
    at.number_input(key="limit").set_value(100)
    update(at)
    assert "No schedule meets this target" in at.error[0].value
    at.number_input(key="limit").set_value(0)
    at.selectbox(key="shifts").set_value("Eight Hours and Four Hours")
    update(at)
    assert "four-hour shifts" in " ".join(m.value for m in at.markdown)


def test_scenarios_change_service_but_not_the_schedule():
    at = start()
    first = results(at)
    for name in ("Cold Snap", "Holiday Week", "Vacant Positions"):
        at.selectbox(key="scenario").set_value(name)
        now = update(at)
        assert now[0] == first[0] and now[2] == first[2] and (now[1] != first[1] or name == "Holiday Week")


def test_extreme_inputs_do_not_break():
    at = start()
    for k, v in dict(volume=100, missing=100, minutes=12.0, target=95, seconds=10, patience=10.0, off=50).items():
        at.slider(key=k).set_value(v)
    update(at)
    for k, v in dict(volume=-50, missing=0, digital=50, minutes=2.0, target=50, seconds=120, patience=1.0, off=10).items():
        at.slider(key=k).set_value(v)
    update(at)


def test_excel_totals_are_formulas():
    import numpy as np
    import pandas as pd
    import json
    import excel_report
    import planner as p
    a = p.Assumptions()
    week = pd.read_csv(ROOT / "app" / "data" / "forecast_week.csv", index_col=0).values
    plan = {k: np.array(v) if isinstance(v, list) else v for k, v in json.load(open(ROOT / "app" / "data" / "default_schedule.json")).items()}
    calls = p.demand(week, a)
    _, need = p.people_needed(calls, a)
    months = [dict(month="January", days=31, week=week, actual_share=1.0)]
    year = p.budget(p.monthly_hours(months, a, 0.02), a)
    data = excel_report.build(a, plan, need, p.expected_service(calls, plan["on_site"], a), year, p.service_curve(months, a, 0.02), "Normal Week", "")
    wb = load_workbook(io.BytesIO(data))
    assert wb.properties.creator == "Peter Thompson"
    assert wb["Budget"]["G3"].value == "=SUM(G2:G2)" and wb["Budget"]["D2"].value.startswith("=B2*Assumptions!")
