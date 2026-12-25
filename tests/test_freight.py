from fba_planner.freight import air_cost, chargeable_kg, sea_cost, sea_cost_lcl


def test_air_bills_volume_when_the_product_is_light(cfg, sku):
    lane = cfg.lanes["IN-US"]
    volumetric = 20 * 15 * 8 / 6000          # 0.4 kg, same as the real weight here
    assert chargeable_kg(sku, lane) == max(sku.weight_kg, volumetric)
    bulky = type(sku)(**{**sku.__dict__, "length_cm": 60})
    assert chargeable_kg(bulky, lane) > bulky.weight_kg


def test_air_costs_a_multiple_of_sea(cfg, sku):
    lane = cfg.lanes["IN-US"]
    assert 2.5 < air_cost(sku, lane) / sea_cost_lcl(sku, lane) < 6


def test_small_volume_goes_lcl(cfg):
    lane = cfg.lanes["IN-US"]
    cost, how = sea_cost(5.0, lane)
    assert how.startswith("LCL")
    assert cost == 5.0 * lane.lcl_cost_per_cbm


def test_a_container_is_used_when_it_is_cheaper(cfg):
    lane = cfg.lanes["IN-US"]
    cost, how = sea_cost(60.0, lane)
    assert "40HQ" in how
    assert cost < 60.0 * lane.lcl_cost_per_cbm


def test_nothing_costs_nothing(cfg):
    assert sea_cost(0, cfg.lanes["IN-US"])[0] == 0
