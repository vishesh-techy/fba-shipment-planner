"""Backtest: replays the last 52 weeks of demand under a policy, one day at a time.

Same demand and same delays for every policy, so the only difference between two
runs is the policy. The planner only learns a shipment's real landing date about
ten days before the planned one.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .aged import monthly_storage_fee
from .config import Config, Policy
from .data import Data
from .forecast import make_forecast
from .freight import air_cost, chargeable_kg, sea_cost
from .planner import HORIZON, decide

MEASURE_WEEKS = 52     # weeks reported
WARMUP_WEEKS = 12      # weeks simulated first so both policies settle into their own rhythm
ETA_NOTICE_DAYS = 10   # the real landing date is only known this close to the planned one
SEED = 11


@dataclass
class Result:
    policy: str
    summary: dict
    shipments: pd.DataFrame     # one row per shipment line in the measured year
    weekly: pd.DataFrame        # week, sea units, air units
    by_sku: pd.DataFrame


def _delay(seed: int, sku_no: int, day: int, mode_no: int, lo: int, hi: int,
           hold_chance: float = 0.0, hold: tuple[int, int] = (0, 0)) -> int:
    """Random delay that depends only on what was shipped when, not on the policy."""
    rng = np.random.default_rng([seed, sku_no, day, mode_no])
    days = int(rng.integers(lo, hi + 1))
    if rng.random() < hold_chance:
        days += int(rng.integers(hold[0], hold[1] + 1))
    return days


def run_policy(data: Data, cfg: Config, pol: Policy, seed: int = SEED) -> Result:
    dates = data.sales.index
    n_days = (MEASURE_WEEKS + WARMUP_WEEKS) * 7
    first = len(dates) - n_days
    measure_from = len(dates) - MEASURE_WEEKS * 7
    if first < 365:
        raise ValueError("need at least a year of history before the simulated period")
    snapshot_day = cfg.rules["storage"]["snapshot_day"]
    low_days = cfg.rules["low_inventory_level"]["threshold_days"]
    starter = cfg.policies["planned"]

    ship_rows, sku_rows = [], []
    for sku_no, (code, sku) in enumerate(data.skus.items()):
        lane = cfg.lanes[sku.lane]
        demand = data.sales[code].to_numpy()
        seen = demand.astype(float).copy()                  # sales as the planner sees them
        seen_ok = data.in_stock[code].to_numpy().copy()

        # Same opening stock for every policy: one sea lead time plus the cover floor.
        fc0 = make_forecast(dates[:first], seen[:first], seen_ok[:first], HORIZON, "seasonal", starter.level_weeks)
        on_hand = int(round(fc0.daily[: lane.sea_plan_days + starter.min_cover_days].sum()))
        lots = deque([[first - 1, on_hand]])                # [day received, units], oldest first
        inbound: list[list] = []                            # [day sellable, units, day the plan expected]

        m = dict(demand=0, sold=0, lost=0, stockout_days=0, low_cover_days=0,
                 stock_days=0.0, transit_days=0.0, storage=0.0, aged_unit_months=0.0)

        for t in range(first, len(dates)):
            day_no = t - first
            measured = t >= measure_from

            for item in [x for x in inbound if x[0] <= t]:
                lots.append([t, item[1]])
                on_hand += item[1]
            inbound = [x for x in inbound if x[0] > t]

            if day_no % pol.review_every_days == 0:
                sea_today = day_no % pol.sea_every_days == 0
                wait = 0 if sea_today else pol.sea_every_days - day_no % pol.sea_every_days
                fc = make_forecast(dates[:t], seen[:t], seen_ok[:t], HORIZON, pol.forecast_method, pol.level_weeks,
                                   error_window=lane.sea_plan_days + pol.sea_every_days)
                # The planner works from the planned ETA until the real one firms up.
                view = [((x[0] if t >= x[2] - ETA_NOTICE_DAYS else x[2]) - t, x[1]) for x in inbound]
                dec = decide(on_hand, view, fc, sku, lane, pol, sea_today, wait)
                if dec.air_units:
                    lands = t + lane.air_days + _delay(seed, sku_no, t, 0, *lane.air_delay)
                    inbound.append([lands, dec.air_units, t + lane.air_plan_days])
                    ship_rows.append((t, code, sku.lane, "air", dec.air_units))
                if dec.sea_units:
                    lands = t + lane.sea_days + _delay(seed, sku_no, t, 1, *lane.sea_delay,
                                                       lane.sea_hold_chance, lane.sea_hold_days)
                    inbound.append([lands, dec.sea_units, t + lane.sea_plan_days])
                    ship_rows.append((t, code, sku.lane, "sea", dec.sea_units))

            opening = on_hand
            sold = min(int(demand[t]), on_hand)
            on_hand -= sold
            left = sold
            while left > 0:                                  # oldest stock sells first
                take = min(left, lots[0][1])
                lots[0][1] -= take
                left -= take
                if lots[0][1] == 0:
                    lots.popleft()
            seen[t] = sold
            seen_ok[t] = opening > 0 and sold == demand[t]

            if measured:
                m["demand"] += int(demand[t])
                m["sold"] += sold
                m["lost"] += int(demand[t]) - sold
                m["stockout_days"] += int(sold < demand[t] or on_hand == 0)
                # Amazon's test: days of supply under the threshold on both the 30-day and 90-day sales rate
                rate = min(seen[t - 29: t + 1].mean(), seen[t - 89: t + 1].mean())
                m["low_cover_days"] += int(on_hand < low_days * rate)
                m["stock_days"] += on_hand
                m["transit_days"] += sum(x[1] for x in inbound)
                if dates[t].day == snapshot_day:
                    for received, units in lots:
                        age = t - received
                        m["storage"] += monthly_storage_fee(units, sku, age, dates[t], cfg.rules)
                        if age >= 181:
                            m["aged_unit_months"] += units

        sku_rows.append(dict(sku=code, lane=sku.lane, unit_cost=sku.unit_cost,
                             margin=sku.margin_before_freight, **m))

    # ---- freight --------------------------------------------------------------------
    ships = pd.DataFrame(ship_rows, columns=["day", "sku", "lane", "mode", "units"])
    ships = ships[ships.day >= measure_from].reset_index(drop=True)
    ships["date"] = dates[ships.day.to_numpy()]
    ships["cbm"] = [u * data.skus[s].cbm for s, u in zip(ships.sku, ships.units)]
    ships["kg"] = [u * data.skus[s].weight_kg for s, u in zip(ships.sku, ships.units)]
    ships["cost"] = 0.0
    air = ships["mode"] == "air"
    ships.loc[air, "cost"] = [air_cost(data.skus[s], cfg.lanes[l], u)
                              for s, l, u in zip(ships.sku[air], ships.lane[air], ships.units[air])]
    ships.loc[air, "kg"] = [chargeable_kg(data.skus[s], cfg.lanes[l], u)
                            for s, l, u in zip(ships.sku[air], ships.lane[air], ships.units[air])]
    for (lane_code, _), part in ships[~air].groupby(["lane", "day"]):     # one sea booking per lane per day
        cost, _how = sea_cost(part.cbm.sum(), cfg.lanes[lane_code])
        ships.loc[part.index, "cost"] = part.cbm / part.cbm.sum() * cost

    by_sku = pd.DataFrame(sku_rows)
    for mode in ("sea", "air"):
        part = ships[ships["mode"] == mode].groupby("sku")
        by_sku[f"{mode}_units"] = by_sku.sku.map(part.units.sum()).fillna(0).astype(int)
        by_sku[f"{mode}_cost"] = by_sku.sku.map(part.cost.sum()).fillna(0.0)
    shipped = by_sku.sea_units + by_sku.air_units
    by_sku["sea_share"] = np.where(shipped > 0, by_sku.sea_units / shipped.where(shipped > 0, 1), np.nan)

    days = MEASURE_WEEKS * 7
    sea_units, air_units = int(by_sku.sea_units.sum()), int(by_sku.air_units.sum())
    sea_cost_total, air_cost_total = float(by_sku.sea_cost.sum()), float(by_sku.air_cost.sum())
    freight = sea_cost_total + air_cost_total
    lost_margin = float((by_sku.lost * by_sku.margin).sum())
    storage = float(by_sku.storage.sum())
    summary = {
        "sea_units": sea_units,
        "air_units": air_units,
        "sea_share": sea_units / max(sea_units + air_units, 1),
        "freight_cost": freight,
        "sea_cost": sea_cost_total,
        "air_cost": air_cost_total,
        "freight_per_unit": freight / max(sea_units + air_units, 1),
        "sea_cost_per_unit": sea_cost_total / max(sea_units, 1),
        "air_cost_per_unit": air_cost_total / max(air_units, 1),
        "fill_rate": by_sku.sold.sum() / max(by_sku.demand.sum(), 1),
        "lost_units": int(by_sku.lost.sum()),
        "lost_margin": lost_margin,
        "stockout_sku_days": int(by_sku.stockout_days.sum()),
        "low_cover_sku_days": int(by_sku.low_cover_days.sum()),
        "storage_cost": storage,
        "aged_unit_months": float(by_sku.aged_unit_months.sum()),
        "avg_stock_value": float((by_sku.stock_days * by_sku.unit_cost).sum() / days),
        "avg_transit_value": float((by_sku.transit_days * by_sku.unit_cost).sum() / days),
        "total_cost": freight + storage + lost_margin,
    }

    week = (ships.day - measure_from) // 7
    weekly = (ships.assign(week=week).pivot_table(index="week", columns="mode", values="units", aggfunc="sum")
              .reindex(index=range(MEASURE_WEEKS), columns=["sea", "air"]).fillna(0).astype(int))
    weekly.insert(0, "week_start", dates[measure_from + weekly.index.to_numpy() * 7].date)
    return Result(policy=pol.name, summary=summary, shipments=ships, weekly=weekly.reset_index(), by_sku=by_sku)


def backtest(data: Data, cfg: Config, seed: int = SEED) -> dict[str, Result]:
    """Run both policies on the same year."""
    return {name: run_policy(data, cfg, cfg.policies[name], seed) for name in ("baseline", "planned")}


SUMMARY_ROWS = [
    ("sea_share", "Sea share of units shipped", "{:.1%}"),
    ("sea_units", "Units shipped by sea", "{:,.0f}"),
    ("air_units", "Units shipped by air", "{:,.0f}"),
    ("freight_cost", "Freight cost", "${:,.0f}"),
    ("freight_per_unit", "Freight cost per unit shipped", "${:.2f}"),
    ("fill_rate", "Demand filled", "{:.1%}"),
    ("lost_units", "Units of demand lost to stockouts", "{:,.0f}"),
    ("lost_margin", "Margin lost to stockouts", "${:,.0f}"),
    ("stockout_sku_days", "SKU-days out of stock", "{:,.0f}"),
    ("low_cover_sku_days", "SKU-days under 28 days of supply", "{:,.0f}"),
    ("storage_cost", "FBA storage cost", "${:,.0f}"),
    ("aged_unit_months", "Unit-months of stock older than 180 days", "{:,.0f}"),
    ("avg_stock_value", "Average stock at FBA, at cost", "${:,.0f}"),
    ("avg_transit_value", "Average stock in transit, at cost", "${:,.0f}"),
    ("total_cost", "Freight + storage + lost margin", "${:,.0f}"),
]


def summary_table(results: dict[str, Result]) -> pd.DataFrame:
    """Side-by-side numbers, formatted for printing."""
    rows = []
    for key, label, fmt in SUMMARY_ROWS:
        row = {"measure": label}
        for name, res in results.items():
            row[name] = fmt.format(res.summary[key])
        rows.append(row)
    return pd.DataFrame(rows)
