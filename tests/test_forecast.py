"""Checks that the forecasts use only what was known at the time. Author: Peter Thompson"""
import numpy as np
import pandas as pd
import pytest

import forecast_tools as ft


@pytest.fixture(scope="module")
def Y():
    if not (ft.DATA / "half_hours.csv").exists():
        pytest.skip("half_hours.csv is rebuilt by sql/19_export_model_data.sql")
    return ft.load_history()


def test_gaps_are_missing_not_zero(Y):
    assert np.isnan(Y.loc["2024-08-28"]).sum() > 30
    assert Y.isna().sum().sum() == 187


def test_holidays():
    assert ft.HOLIDAYS[pd.Timestamp("2027-01-18")] == "Martin Luther King Jr. Day"
    assert ft.HOLIDAYS[pd.Timestamp("2026-11-26")] == "Thanksgiving Day"
    assert ft.HOLIDAYS[pd.Timestamp("2022-12-26")] == "Christmas Day"
    assert pd.Timestamp("2026-07-03") not in ft.HOLIDAYS.index


def test_forecasts_ignore_everything_after_the_cutoff(Y):
    """Scramble the future. Every forecast must stay exactly the same."""
    last = pd.Timestamp("2026-03-02")
    changed = Y.copy()
    changed.loc[last + pd.Timedelta(days=1):] = 9999.0
    for f in (ft.simple_average, ft.pattern_method):
        np.testing.assert_allclose(f(Y, last), f(changed, last))
    a, b = ft.model_rows(Y, last, False), ft.model_rows(changed, last, False)
    pd.testing.assert_frame_equal(a, b)
    table = ft.training_table(Y, first="2026-01-05")
    assert table.loc[table["call_date"] <= last, "call_date"].max() <= last


def test_saved_forecast_is_complete():
    f = pd.read_csv(ft.ROOT / "forecasts" / "forecast_2027-01-11.csv")
    assert len(f) == 28 * 48 and f["Date"].min() == "2027-01-11" and f["Date"].max() == "2027-02-07"
    assert ((f["Lower Limit"] < f["Estimate"]) & (f["Estimate"] < f["Upper Limit"])).all()
    assert f["Saved On"].iloc[0] < f["Date"].min()
