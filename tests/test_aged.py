import pandas as pd

from fba_planner.aged import aged_report, monthly_storage_fee, pick_schedule, snapshot_dates


def test_schedule_switches_on_1_feb_2027(cfg):
    assert pick_schedule(cfg.rules, pd.Timestamp("2027-01-15"))["name"].startswith("2026")
    assert pick_schedule(cfg.rules, pd.Timestamp("2027-02-01"))["name"].startswith("2027")


def test_storage_steps_up_at_181_days(cfg, sku):
    day = pd.Timestamp("2027-03-15")
    young = monthly_storage_fee(1000, sku, 180, day, cfg.rules)
    old = monthly_storage_fee(1000, sku, 181, day, cfg.rules)
    assert round(old / young, 2) == round(2.78 / 0.78, 2)


def test_peak_months_cost_more(cfg, sku):
    off = monthly_storage_fee(1000, sku, 30, pd.Timestamp("2027-09-15"), cfg.rules)
    peak = monthly_storage_fee(1000, sku, 30, pd.Timestamp("2027-10-15"), cfg.rules)
    assert peak > off


def test_oldest_stock_pays_the_per_unit_amount_when_higher(cfg, sku):
    fee = monthly_storage_fee(1000, sku, 400, pd.Timestamp("2027-03-15"), cfg.rules)
    assert fee >= 1000 * 0.30


def test_snapshot_dates_are_monthly():
    dates = snapshot_dates(pd.Timestamp("2026-12-21"), 15, 3)
    assert [str(d.date()) for d in dates] == ["2027-01-15", "2027-02-15", "2027-03-15"]


def test_demo_report_flags_the_slow_sellers(data, cfg):
    report = aged_report(data, cfg).set_index("sku")
    assert report.loc["WC-CLOCK-12", "units_181_270"] > 0
    assert report.loc["WC-CLOCK-12", "action"].startswith("Clear")
    assert report.loc["JT-TOTE-L", "crossing_181_in_90d"] > 0
    assert report.loc["KT-TOWEL-6", "action"] == "OK"
