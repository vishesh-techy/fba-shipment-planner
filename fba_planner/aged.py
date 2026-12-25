"""Storage fees by age, and which lots on hand are about to turn 181 days old."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config
from .data import Data, Sku
from .forecast import make_forecast
from .planner import cover_days

AGE_STEP = 181          # first day storage gets more expensive
LOOKAHEAD_DAYS = 90     # how far ahead the report warns
SNAPSHOTS = 6           # months of storage cost to estimate


def pick_schedule(rules: dict, date: pd.Timestamp) -> dict:
    """The storage fee schedule in force on `date`."""
    schedules = sorted(rules["storage"]["schedules"], key=lambda s: str(s["effective_from"]))
    current = schedules[0]
    for s in schedules:
        if pd.Timestamp(str(s["effective_from"])) <= date:
            current = s
    return current


def monthly_storage_fee(units: float, sku: Sku, age_days: int, date: pd.Timestamp, rules: dict) -> float:
    """One month of storage for `units` of one age."""
    if units <= 0:
        return 0.0
    sched = pick_schedule(rules, date)
    peak = sched.get("peak_add_per_cuft", 0.0) if date.month in sched.get("peak_months", []) else 0.0
    bands = sched["bands"]
    band = next(b for b in bands if b["min_age"] <= age_days and (b["max_age"] is None or age_days <= b["max_age"]))
    cuft = units * sku.cuft
    fee = cuft * (band["per_cuft"] + peak)
    if band.get("per_unit_alt"):                      # oldest stock: per-unit amount if that is higher
        fee = max(fee, cuft * (bands[0]["per_cuft"] + peak) + units * band["per_unit_alt"])
    return fee


def snapshot_dates(as_of: pd.Timestamp, day: int, count: int) -> list[pd.Timestamp]:
    """The next `count` monthly snapshot dates on or after `as_of`."""
    out, month = [], as_of.to_period("M")
    while len(out) < count:
        d = month.to_timestamp() + pd.Timedelta(days=day - 1)
        if d >= as_of:
            out.append(d)
        month += 1
    return out


def aged_report(data: Data, cfg: Config, policy: str = "planned") -> pd.DataFrame:
    """One row per SKU: how old the stock is, what will cross 181 days, and what to do."""
    pol = cfg.policies[policy]
    as_of = data.as_of
    dates = data.sales.index
    snaps = snapshot_dates(as_of, cfg.rules["storage"]["snapshot_day"], SNAPSHOTS)
    rows = []
    for code, sku in data.skus.items():
        fc = make_forecast(dates, data.sales[code].to_numpy(), data.in_stock[code].to_numpy(),
                           400, pol.forecast_method, pol.level_weeks)
        sold = np.concatenate([[0.0], np.cumsum(fc.daily)])        # sold[k] = units sold before day k
        lots = data.lots[data.lots.sku == code].sort_values("received_date")
        ages = [(as_of - d).days for d in lots.received_date]
        qtys = lots.units.to_numpy(dtype=float)
        ahead = np.concatenate([[0.0], np.cumsum(qtys)[:-1]])      # older units that sell first

        def left(i: int, k: int) -> float:
            """Units of lot i still unsold at the start of day k."""
            return float(np.clip(ahead[i] + qtys[i] - sold[min(max(k, 0), 400)], 0, qtys[i]))

        on_hand = int(qtys.sum())
        aged_now = sum(q for a, q in zip(ages, qtys) if a >= AGE_STEP)
        crossing, first_cross = 0.0, None
        for i, age in enumerate(ages):
            k = AGE_STEP - age                                     # day this lot turns 181
            if 0 < k <= LOOKAHEAD_DAYS and left(i, k) > 0:
                crossing += left(i, k)
                day = as_of + pd.Timedelta(days=k)
                first_cross = day if first_cross is None else min(first_cross, day)

        extra = 0.0                                                # storage paid above the youngest band
        for snap in snaps:
            k = (snap - as_of).days
            for i, age in enumerate(ages):
                units = left(i, k)
                extra += (monthly_storage_fee(units, sku, age + k, snap, cfg.rules)
                          - monthly_storage_fee(units, sku, 0, snap, cfg.rules))

        cover = cover_days(on_hand, fc.daily)
        if aged_now:
            action = f"Clear {int(aged_now):,} aged units now: markdown, outlet deal or removal"
        elif crossing:
            action = f"Sell down {int(round(crossing)):,} units before {first_cross.date()}: promo or price cut"
        elif cover > pol.max_cover_days:
            action = "Overstocked: hold replenishment"
        else:
            action = "OK"
        rows.append({
            "sku": code,
            "name": sku.name,
            "on_hand": on_hand,
            "cover_days": round(cover),
            "oldest_days": max(ages) if ages else 0,
            "units_0_90": int(sum(q for a, q in zip(ages, qtys) if a <= 90)),
            "units_91_180": int(sum(q for a, q in zip(ages, qtys) if 90 < a < AGE_STEP)),
            "units_181_270": int(sum(q for a, q in zip(ages, qtys) if AGE_STEP <= a <= 270)),
            "units_271_plus": int(sum(q for a, q in zip(ages, qtys) if a > 270)),
            "crossing_181_in_90d": int(round(crossing)),
            "first_crossing": first_cross.date() if first_cross is not None else "",
            "extra_storage_6m": round(extra, 2),
            "action": action,
        })
    return pd.DataFrame(rows)
