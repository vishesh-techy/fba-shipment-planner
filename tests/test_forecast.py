import numpy as np
import pandas as pd

from fba_planner.forecast import make_forecast, month_index, yearly_growth


def history(days=3 * 365, end="2026-12-20"):
    return pd.date_range(end=end, periods=days, freq="D")


def test_flat_sales_give_a_flat_forecast():
    dates = history()
    units = np.full(len(dates), 50.0)
    fc = make_forecast(dates, units, np.ones(len(dates), bool), horizon=90)
    assert np.allclose(fc.daily, 50, rtol=0.02)
    assert abs(fc.growth) < 0.01


def test_stockout_days_do_not_drag_the_level_down():
    dates = history()
    units = np.full(len(dates), 100.0)
    in_stock = np.ones(len(dates), bool)
    units[-21:] = 0                      # three weeks with nothing to sell
    in_stock[-21:] = False
    honest = make_forecast(dates, units, in_stock, horizon=30)
    naive = make_forecast(dates, units, np.ones(len(dates), bool), horizon=30)
    assert honest.level > 95
    assert naive.level < 70


def test_month_index_finds_a_december_peak():
    dates = history()
    units = np.where(dates.month == 12, 200.0, 100.0)
    idx = month_index(dates, units, np.ones(len(dates), bool))
    assert idx[11] > 1.7 * idx[5]
    assert abs(idx.mean() - 1) < 1e-9


def test_one_off_spike_is_not_treated_as_season():
    dates = history()
    units = np.full(len(dates), 100.0)
    units[(dates.year == 2026) & (dates.month == 4)] = 300     # one April, one year only
    idx = month_index(dates, units, np.ones(len(dates), bool))
    assert idx[3] < 1.1


def test_growth_is_picked_up_and_carried_forward():
    dates = history()
    units = 100 * 1.25 ** (np.arange(len(dates)) / 365)
    ok = np.ones(len(dates), bool)
    assert abs(yearly_growth(units, ok) - 0.25) < 0.02
    fc = make_forecast(dates, units, ok, horizon=120)
    assert fc.daily[-1] > fc.daily[0]


def test_trailing_method_is_a_plain_average():
    dates = history()
    units = np.where(dates.month == 12, 200.0, 100.0)
    fc = make_forecast(dates, units, np.ones(len(dates), bool), horizon=60, method="trailing", level_weeks=2)
    assert np.allclose(fc.daily, 200)        # ends in December and assumes December goes on for ever
