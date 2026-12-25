"""The sea vs air decision for one SKU, and the weekly plan built from it.

decide() is the whole rule set. The weekly plan and the backtest both call it,
so what gets tested is what would get shipped.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import Config, Lane, Policy
from .data import Data, Sku
from .forecast import Forecast, make_forecast
from .freight import air_cost, chargeable_kg, sea_cost, sea_cost_lcl

HORIZON = 400      # days of forecast the planner looks at


@dataclass
class Decision:
    air_units: int = 0
    sea_units: int = 0
    air_skipped_units: int = 0      # wanted to fly, margin check said no
    cover_days: float = 0.0         # on-hand stock as days of forecast demand
    target_stock: float = 0.0       # where the sea order tops the pipeline up to
    position: float = 0.0           # on hand + on the way, before this decision
    low_day: int = -1               # day the air trigger fired for, counted from today
    reason: str = ""


def project(on_hand: float, inbound: list[tuple[int, float]], daily: np.ndarray) -> np.ndarray:
    """Stock at the end of each day if nothing new is ordered. Never below zero."""
    arrivals = np.zeros(len(daily))
    for day, qty in inbound:
        if day < len(daily):
            arrivals[max(int(day), 0)] += qty
    out = np.empty(len(daily))
    stock = float(on_hand)
    for t in range(len(daily)):
        stock = max(0.0, stock + arrivals[t] - daily[t])
        out[t] = stock
    return out


def cover_days(on_hand: float, daily: np.ndarray) -> float:
    """How many days the stock on hand lasts against the forecast."""
    total = np.cumsum(daily)
    if on_hand >= total[-1]:
        return float(len(daily))
    day = int(np.searchsorted(total, on_hand, side="right"))
    before = total[day - 1] if day else 0.0
    return day + (on_hand - before) / max(daily[day], 1e-9)


def _cartons(units: float, carton: int, up: bool = True) -> int:
    if units <= 0:
        return 0
    n = math.ceil(units / carton - 1e-9) if up else math.floor(units / carton + 1e-9)
    return int(n * carton)


def decide(
    on_hand: float,
    inbound: list[tuple[int, float]],
    fc: Forecast,
    sku: Sku,
    lane: Lane,
    pol: Policy,
    sea_today: bool = True,
    days_to_next_sea: int = 0,
) -> Decision:
    """Air and sea quantities for one SKU today.

    inbound: (days until sellable, units) for every shipment already on the way.
    """
    f = fc.daily
    horizon = len(f)
    total = np.concatenate([[0.0], np.cumsum(f)])            # total[n] = demand over the first n days
    dec = Decision(cover_days=float(cover_days(on_hand, f)),
                   position=float(on_hand + sum(q for _, q in inbound)))

    # ---- air: last resort, decided at the last moment it can still help -------------
    la = lane.air_plan_days
    sea_lands = days_to_next_sea + lane.sea_plan_days        # first day a new sea order could be sellable
    arrivals = np.zeros(horizon)
    for day, qty in inbound:
        if day < horizon:
            arrivals[max(int(day), 0)] += qty
    proj = project(on_hand, inbound, f)
    start = proj[la - 1] if la > 0 else float(on_hand)
    days = np.arange(la, horizon)
    stock = start + np.cumsum(arrivals[la:] - f[la:])        # stock from the day a plane sent today lands
    wanted = (total[np.minimum(days + 1 + pol.air_trigger_cover_days, horizon)]
              - total[np.minimum(days + 1, horizon)])        # trigger_cover_days of demand still in hand
    gap = wanted - stock                                     # above zero = short

    # Only the next review period matters: later holes can still be fixed next week.
    urgent_until = min(la + pol.review_every_days, sea_lands)
    urgent = gap[: max(urgent_until - la, 0)]
    air_wanted = 0.0
    if urgent.size and urgent.max() > 0:
        dec.low_day = la + int(np.argmax(urgent > 0))
        if pol.air_lot_cover_days > 0:
            air_wanted = total[min(la + pol.air_lot_cover_days, horizon)] - total[la]
        else:
            bridge_until = min(la + pol.air_bridge_days, sea_lands)
            air_wanted = float(gap[: max(bridge_until - la, 1)].max())

    if air_wanted > 0 and pol.air_margin_check:
        premium = air_cost(sku, lane) - sea_cost_lcl(sku, lane)
        margin = sku.margin_before_freight - sea_cost_lcl(sku, lane)
        if premium >= margin:
            dec.air_skipped_units = _cartons(air_wanted, sku.carton_qty)
            air_wanted = 0.0
    dec.air_units = _cartons(air_wanted, sku.carton_qty)

    # ---- sea: top the pipeline up to the target ------------------------------------
    if sea_today:
        window = lane.sea_plan_days + pol.sea_every_days     # days this order has to cover
        demand = total[min(window, horizon)]
        floor = total[min(window + pol.min_cover_days, horizon)] - demand   # stock that must never be sold into
        sigma_demand = fc.rel_error * demand                 # measured forecast miss over this window
        sigma_transit = lane.sea_delay_std * f[lane.sea_plan_days:window].mean()
        safety = pol.safety_z * math.hypot(sigma_demand, sigma_transit)     # protects the floor from swings
        target = demand + floor + safety
        cap = total[min(pol.max_cover_days, horizon)]        # never hold more than max_cover_days of demand
        dec.target_stock = float(min(target, cap))
        short = dec.target_stock - dec.position - dec.air_units
        if short >= total[min(pol.min_sea_line_days, horizon)]:     # tiny top-ups wait for the next booking
            units = _cartons(short, sku.carton_qty)
            if dec.position + dec.air_units + units > cap:   # rounding up would break the ceiling
                units = _cartons(short, sku.carton_qty, up=False)
            dec.sea_units = units

    dec.reason = _reason(dec, pol, sea_today)
    return dec


def _reason(dec: Decision, pol: Policy, sea_today: bool) -> str:
    parts = []
    if dec.air_units:
        parts.append(f"Air bridge: cover falls under {pol.air_trigger_cover_days} days in {dec.low_day} days, "
                     f"before sea can land")
    if dec.air_skipped_units:
        parts.append(f"Stockout risk in {dec.low_day} days, not flown: air premium is more than the unit margin")
    if dec.sea_units:
        parts.append("Sea: top up to target stock")
    elif sea_today and not dec.air_units:
        if dec.cover_days > pol.max_cover_days:
            parts.append(f"No sea order: {dec.cover_days:.0f} days on hand, over the {pol.max_cover_days}-day ceiling")
        else:
            parts.append("No sea order: stock on hand and on the way already covers the target")
    return ". ".join(parts)


def build_plan(data: Data, cfg: Config, policy: str = "planned") -> tuple[pd.DataFrame, pd.DataFrame]:
    """This week's shipment plan from the current stock files.

    Returns (one row per SKU, one row per lane).
    """
    pol = cfg.policies[policy]
    as_of = data.as_of
    dates = data.sales.index
    rows = []
    for code, sku in data.skus.items():
        lane = cfg.lanes[sku.lane]
        fc = make_forecast(dates, data.sales[code].to_numpy(), data.in_stock[code].to_numpy(),
                           HORIZON, pol.forecast_method, pol.level_weeks,
                           error_window=lane.sea_plan_days + pol.sea_every_days)
        on_hand = int(data.lots.loc[data.lots.sku == code, "units"].sum())
        mine = data.inbound[data.inbound.sku == code]
        inbound = [((eta - as_of).days, units) for eta, units in zip(mine.eta, mine.units)]
        dec = decide(on_hand, inbound, fc, sku, lane, pol)
        rows.append({
            "sku": code,
            "name": sku.name,
            "lane": sku.lane,
            "forecast_per_day": round(float(fc.daily[:30].mean()), 1),
            "on_hand": on_hand,
            "inbound": int(sum(q for _, q in inbound)),
            "cover_days": round(dec.cover_days),
            "target_stock": int(round(dec.target_stock)),
            "sea_units": dec.sea_units,
            "air_units": dec.air_units,
            "air_not_flown": dec.air_skipped_units,
            "sea_eta": (as_of + pd.Timedelta(days=lane.sea_plan_days)).date() if dec.sea_units else "",
            "air_eta": (as_of + pd.Timedelta(days=lane.air_plan_days)).date() if dec.air_units else "",
            "sea_cbm": round(dec.sea_units * sku.cbm, 2),
            "air_kg": round(chargeable_kg(sku, lane, dec.air_units), 1),
            "air_cost": round(air_cost(sku, lane, dec.air_units), 2),
            "reason": dec.reason,
        })
    plan = pd.DataFrame(rows)

    lane_rows = []
    plan["sea_cost"] = 0.0
    for code, lane in cfg.lanes.items():
        part = plan[plan.lane == code]
        cbm = float(part.sea_cbm.sum())
        cost, how = sea_cost(cbm, lane)
        if cbm > 0:
            plan.loc[part.index, "sea_cost"] = (part.sea_cbm / cbm * cost).round(2)
        lane_rows.append({
            "lane": code,
            "sea_units": int(part.sea_units.sum()),
            "sea_cbm": round(cbm, 1),
            "sea_booking": how,
            "sea_cost": round(cost, 2),
            "sea_lead_days": lane.sea_plan_days,
            "air_units": int(part.air_units.sum()),
            "air_chargeable_kg": round(float(part.air_kg.sum()), 1),
            "air_cost": round(float(part.air_cost.sum()), 2),
            "air_lead_days": lane.air_plan_days,
        })
    cols = ["sku", "name", "lane", "forecast_per_day", "on_hand", "inbound", "cover_days", "target_stock",
            "sea_units", "air_units", "air_not_flown", "sea_eta", "air_eta", "sea_cbm", "air_kg",
            "sea_cost", "air_cost", "reason"]
    return plan[cols], pd.DataFrame(lane_rows)
