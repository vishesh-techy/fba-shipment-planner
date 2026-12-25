import numpy as np

from fba_planner.forecast import Forecast
from fba_planner.planner import cover_days, decide, project


def flat(units_per_day, days=400, rel_error=0.1):
    return Forecast(daily=np.full(days, float(units_per_day)), level=units_per_day, growth=0.0,
                    rel_error=rel_error, index=np.ones(12))


def test_projection_never_goes_below_zero():
    out = project(100, [(5, 50)], np.full(20, 30.0))
    assert out.min() == 0
    assert out[5] == 20                      # empty by day 4, 50 land on day 5, 30 sell


def test_cover_days():
    assert cover_days(300, np.full(100, 30.0)) == 10


def test_healthy_pipeline_ships_by_sea_only(cfg, sku):
    lane, pol = cfg.lanes["IN-US"], cfg.policies["planned"]
    dec = decide(on_hand=6000, inbound=[(20, 3000)], fc=flat(100), sku=sku, lane=lane, pol=pol)
    assert dec.air_units == 0
    assert dec.sea_units > 0
    assert dec.sea_units % sku.carton_qty == 0
    assert dec.position + dec.sea_units >= dec.target_stock


def test_target_covers_lead_time_plus_floor(cfg, sku):
    lane, pol = cfg.lanes["IN-US"], cfg.policies["planned"]
    dec = decide(on_hand=0, inbound=[], fc=flat(100), sku=sku, lane=lane, pol=pol)
    least = 100 * (lane.sea_plan_days + pol.sea_every_days + pol.min_cover_days)
    assert dec.target_stock > least


def test_air_bridges_a_hole_and_no_more(cfg, sku):
    lane, pol = cfg.lanes["IN-US"], cfg.policies["planned"]
    dec = decide(on_hand=500, inbound=[(30, 4000)], fc=flat(100), sku=sku, lane=lane, pol=pol)
    assert dec.air_units > 0
    assert dec.air_units < dec.sea_units                           # the bulk still goes by sea
    stock = project(500, [(30, 4000), (lane.air_plan_days, dec.air_units)], flat(100).daily)
    assert stock[lane.air_plan_days:30].min() >= 100 * pol.air_trigger_cover_days - 100


def test_no_air_when_sea_already_on_the_way_lands_in_time(cfg, sku):
    lane, pol = cfg.lanes["IN-US"], cfg.policies["planned"]
    dec = decide(on_hand=2500, inbound=[(10, 4000)], fc=flat(100), sku=sku, lane=lane, pol=pol)
    assert dec.air_units == 0


def test_overstock_orders_nothing(cfg, sku):
    lane, pol = cfg.lanes["IN-US"], cfg.policies["planned"]
    dec = decide(on_hand=30000, inbound=[], fc=flat(100), sku=sku, lane=lane, pol=pol)
    assert (dec.air_units, dec.sea_units) == (0, 0)
    assert "ceiling" in dec.reason


def test_low_margin_product_is_not_flown(cfg, sku):
    lane, pol = cfg.lanes["IN-US"], cfg.policies["planned"]
    thin = type(sku)(**{**sku.__dict__, "price": 16.5})            # margin before freight: 1.50
    dec = decide(on_hand=500, inbound=[(30, 4000)], fc=flat(100), sku=thin, lane=lane, pol=pol)
    assert dec.air_units == 0
    assert dec.air_skipped_units > 0
    assert "not flown" in dec.reason


def test_baseline_policy_flies_a_fixed_lot(cfg, sku):
    lane, pol = cfg.lanes["IN-US"], cfg.policies["baseline"]
    dec = decide(on_hand=500, inbound=[(30, 4000)], fc=flat(100), sku=sku, lane=lane, pol=pol)
    assert dec.air_units == 100 * pol.air_lot_cover_days
