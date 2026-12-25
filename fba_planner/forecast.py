"""Demand forecast: recent level x month-of-year index x yearly trend.

Kept simple on purpose, so every number can be checked by hand. Stockout days are
skipped: a day with nothing to sell has zero sales but not zero demand.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Forecast:
    daily: np.ndarray      # expected units per day; day 0 is the first day after the history
    level: float           # units per day today, with the season removed
    growth: float          # yearly trend, 0.10 = growing 10% a year
    rel_error: float       # how wrong this kind of forecast has been over the error window, as a share of demand
    index: np.ndarray      # the 12 month multipliers used


def yearly_growth(units: np.ndarray, in_stock: np.ndarray) -> float:
    """Last 26 weeks against the same 26 weeks a year earlier. 0 if history is too short."""
    span = 182
    if len(units) < 365 + span:
        return 0.0
    now, ok_now = units[-span:], in_stock[-span:]
    then, ok_then = units[-365 - span:-365], in_stock[-365 - span:-365]
    if ok_now.sum() < 60 or ok_then.sum() < 60 or then[ok_then].mean() <= 0:
        return 0.0
    return float(np.clip(now[ok_now].mean() / then[ok_then].mean() - 1, -0.5, 0.6))


def month_index(dates: pd.DatetimeIndex, units: np.ndarray, in_stock: np.ndarray) -> np.ndarray:
    """Twelve multipliers, January to December, averaging 1.0."""
    years = min(len(units) // 365, 3)
    if years < 1:
        return np.ones(12)
    ratios = np.full((years, 12), np.nan)
    for y in range(years):
        stop = len(units) - y * 365
        month = np.asarray(dates[stop - 365:stop].month) - 1
        u, ok = units[stop - 365:stop], in_stock[stop - 365:stop]
        overall = u[ok].mean() if ok.any() else 0.0
        if overall <= 0:
            continue
        for m in range(12):
            pick = (month == m) & ok
            if pick.sum() >= 14:
                ratios[y, m] = u[pick].mean() / overall
    idx = np.ones(12)
    known = ~np.isnan(ratios).all(axis=0)
    idx[known] = np.nanmedian(ratios[:, known], axis=0)
    idx = np.clip(idx, 0.4, 3.0)
    return idx / idx.mean()


def season_factor(dates: pd.DatetimeIndex, idx: np.ndarray) -> np.ndarray:
    """Month multipliers for each date, blended mid-month to mid-month so there are no steps."""
    pos = np.asarray((dates.month - 1) + (dates.day - 15) / 30.0, dtype=float)
    lo = np.floor(pos).astype(int)
    w = pos - lo
    return idx[lo % 12] * (1 - w) + idx[(lo + 1) % 12] * w


def lead_time_error(values: np.ndarray, ok: np.ndarray, level_days: int, window: int,
                    step: int = 14, samples: int = 26) -> float:
    """How far off a recent-level forecast has been over `window` days, as a share of demand.

    Replays the forecast at past dates: the level from the `level_days` before each
    date against what actually sold in the `window` days after it. Returns the
    root-mean-square miss.
    """
    total = np.concatenate([[0.0], np.cumsum(np.where(ok, values, 0.0))])
    count = np.concatenate([[0], np.cumsum(ok)])
    misses = []
    for origin in list(range(len(values) - window, level_days, -step))[:samples]:
        before = count[origin] - count[origin - level_days]
        after = count[origin + window] - count[origin]
        if before < 7 or after < window / 2:
            continue
        level = (total[origin] - total[origin - level_days]) / before
        actual = (total[origin + window] - total[origin]) / after
        if level > 0:
            misses.append(actual / level - 1)
    if len(misses) < 6:
        return 0.25
    return float(np.clip(np.sqrt(np.mean(np.square(misses))), 0.05, 0.60))


def make_forecast(
    dates: pd.DatetimeIndex,
    units: np.ndarray,
    in_stock: np.ndarray,
    horizon: int,
    method: str = "seasonal",
    level_weeks: int = 8,
    error_window: int = 60,
) -> Forecast:
    """Forecast `horizon` days following the last date in `dates`.

    method="seasonal": level x month index x trend, stockout days skipped.
    method="trailing": plain average of the last `level_weeks` weeks, flat.
    error_window: the number of days the forecast has to hold for (sea lead
    time plus the gap between bookings); forecast error is measured over it.
    """
    units = np.asarray(units, dtype=float)
    in_stock = np.asarray(in_stock, dtype=bool)
    future = pd.date_range(dates[-1] + pd.Timedelta(days=1), periods=horizon, freq="D")
    window = level_weeks * 7

    if method == "trailing":
        level = float(units[-window:].mean())
        everything = np.ones(len(units), dtype=bool)
        return Forecast(daily=np.full(horizon, level), level=level, growth=0.0,
                        rel_error=lead_time_error(units, everything, window, error_window),
                        index=np.ones(12))
    if method != "seasonal":
        raise ValueError(f"unknown forecast method: {method}")

    growth = yearly_growth(units, in_stock)
    days_back = np.arange(len(units) - 1, -1, -1)                    # 0 for the last day of history
    trend_past = (1 + growth) ** (-days_back / 365)
    idx = month_index(dates, units / trend_past, in_stock)
    past = season_factor(dates, idx) * trend_past                    # what each past day "should" be vs today

    ok = in_stock[-window:]
    if ok.sum() >= 7:
        level = units[-window:][ok].sum() / past[-window:][ok].sum()
    elif in_stock.any():                                             # mostly out of stock: use all history
        level = units[in_stock].sum() / past[in_stock].sum()
    else:
        level = 0.0
    trend_future = (1 + growth) ** (np.arange(1, horizon + 1) / 365)
    return Forecast(
        daily=level * season_factor(future, idx) * trend_future,
        level=float(level),
        growth=growth,
        rel_error=lead_time_error(units / past, in_stock, window, error_window),
        index=idx,
    )
