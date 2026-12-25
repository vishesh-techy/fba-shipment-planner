from fba_planner.planner import build_plan
from fba_planner.simulate import backtest


def test_planned_policy_hits_the_sea_target_without_losing_sales(data, cfg):
    results = backtest(data, cfg)
    base, new = results["baseline"].summary, results["planned"].summary
    assert new["sea_share"] >= cfg.targets["sea_share"]
    assert new["sea_share"] > base["sea_share"]
    assert new["freight_cost"] < base["freight_cost"]
    assert new["fill_rate"] >= 0.99


def test_backtest_is_repeatable(data, cfg):
    a = backtest(data, cfg)["planned"].summary
    b = backtest(data, cfg)["planned"].summary
    assert a == b


def test_plan_has_one_row_per_sku_and_whole_cartons(data, cfg):
    plan, lanes = build_plan(data, cfg)
    assert len(plan) == len(data.skus)
    for row in plan.itertuples():
        carton = data.skus[row.sku].carton_qty
        assert row.sea_units % carton == 0 and row.air_units % carton == 0
    assert set(lanes.lane) == set(cfg.lanes)
