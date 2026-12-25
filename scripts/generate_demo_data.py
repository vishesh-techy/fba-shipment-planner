#!/usr/bin/env python3
"""Build the synthetic demo data set in data/.

Nothing here is real. The SKUs, sales, stock and shipments are invented so
the planner has something to run on. Running it again with the same SEED
writes the same files.

    python scripts/generate_demo_data.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 7
START = pd.Timestamp("2022-12-26")          # a Monday
DAYS = 208 * 7                              # four years of daily sales
AS_OF = START + pd.Timedelta(days=DAYS)     # planning day = first day after the history
OUT = Path(__file__).resolve().parent.parent / "data"

# Month-of-year demand shape, January to December.
PROFILES = {
    "steady":   [1.00, 0.97, 0.97, 0.98, 1.00, 1.00, 1.00, 1.00, 1.00, 1.02, 1.08, 1.12],
    "q4":       [0.80, 0.75, 0.80, 0.85, 0.90, 0.90, 0.95, 1.00, 1.05, 1.25, 1.60, 1.75],
    "q4_heavy": [0.70, 0.72, 0.70, 0.70, 0.74, 0.72, 0.75, 0.80, 0.95, 1.40, 2.10, 2.30],
    "new_year": [1.85, 1.40, 1.10, 0.95, 0.90, 0.85, 0.80, 0.80, 0.85, 0.85, 0.95, 1.20],
    "summer":   [0.70, 0.75, 0.90, 1.10, 1.30, 1.50, 1.50, 1.30, 1.00, 0.80, 0.75, 0.90],
    "school":   [0.90, 0.85, 0.85, 0.90, 0.90, 0.95, 1.20, 1.65, 1.45, 1.00, 1.00, 1.10],
}

# sku, name, lane, units/day at the start, growth per year, profile,
# price, unit cost at origin, Amazon fees per unit, kg, L, W, H (cm), units per carton
SKUS = [
    ("KT-TOWEL-6",   "Cotton kitchen towels, 6-pack",   "IN-US", 110,  0.08, "steady",   18.99,  4.10,  7.60, 0.48, 26, 18,  7,  40),
    ("YG-MAT-CORK",  "Cork yoga mat",                   "IN-US",  40,  0.10, "new_year", 54.00, 14.50, 17.90, 2.40, 62, 14, 14,   8),
    ("CP-BOTTLE-1L", "Copper water bottle, 1 L",        "IN-US",  45,  0.30, "steady",   27.99,  6.80,  9.90, 0.34, 27,  8,  8,  36),
    ("SP-BOX-7",     "Stainless spice box, 7 bowls",    "IN-US",  50,  0.05, "q4",       32.99,  8.20, 11.40, 0.95, 24, 24,  9,  16),
    ("JT-TOTE-L",    "Jute tote bag, large",            "IN-US",  65,  0.05, "summer",   16.99,  3.40,  7.10, 0.32, 40, 35,  2,  50),
    ("IN-STICK-120", "Incense sticks, 120 count",       "IN-US", 240,  0.06, "steady",   11.99,  1.90,  5.60, 0.21, 26,  8,  6, 100),
    ("BP-RUNNER-72", "Block-print table runner",        "IN-US",  35,  0.04, "q4",       29.99,  6.50, 10.30, 0.38, 34, 24,  3,  30),
    ("CD-SET-3",     "Scented candle set of 3",         "CN-US",  85,  0.05, "q4_heavy", 24.99,  5.60,  9.20, 0.85, 28, 12, 11,  24),
    ("PH-STAND-AL",  "Aluminium phone stand",           "CN-US", 150,  0.12, "steady",   14.99,  2.70,  6.30, 0.19, 14, 10,  8,  80),
    ("LD-LAMP-USB",  "LED desk lamp, USB",              "CN-US",  45,  0.06, "school",   34.99,  9.80, 12.10, 0.90, 38, 16,  9,  12),
    ("DR-ORG-8",     "Drawer organiser, set of 8",      "CN-US",  55,  0.03, "steady",   21.99,  5.90, 12.40, 1.10, 36, 28,  8,  10),
    ("WC-CLOCK-12",  "Wall clock, 12 inch",             "CN-US", 110, -0.40, "steady",   22.99,  5.20, 10.60, 0.75, 32, 32,  5,  12),
]

# One-off demand spikes nobody could have forecast: (sku, first day, days, peak multiplier)
SPIKES = [
    ("IN-STICK-120", "2023-05-08", 10, 1.8),
    ("LD-LAMP-USB",  "2023-10-09", 12, 1.7),
    ("SP-BOX-7",     "2024-03-11", 10, 1.8),
    ("KT-TOWEL-6",   "2024-09-09", 10, 1.9),
    ("PH-STAND-AL",  "2025-02-17", 14, 2.2),
    ("CP-BOTTLE-1L", "2025-05-05", 12, 2.0),
    ("KT-TOWEL-6",   "2026-03-09", 10, 2.0),
    ("PH-STAND-AL",  "2026-04-06", 20, 3.0),
    ("IN-STICK-120", "2026-06-15",  9, 1.9),
    ("LD-LAMP-USB",  "2026-08-03", 12, 1.8),
    ("CP-BOTTLE-1L", "2026-09-14", 14, 2.4),
    ("SP-BOX-7",     "2026-10-19", 14, 2.0),
    ("PH-STAND-AL",  "2026-12-05", 40, 2.6),   # still running on the planning day
]

# Stock position on the planning day, chosen so the demo shows every case.
# cover_days: on-hand as days of recent sales.
# lots: (age in days, share of on-hand).  inbound: (mode, lands in N days, days of sales)
STATE = {
    "KT-TOWEL-6":   dict(cover=44,  lots=[(52, 0.4), (24, 0.6)],                inbound=[("sea", 12, 21), ("sea", 40, 14)]),
    "YG-MAT-CORK":  dict(cover=30,  lots=[(48, 0.5), (20, 0.5)],                inbound=[("sea", 12, 35)]),
    "CP-BOTTLE-1L": dict(cover=58,  lots=[(60, 0.3), (33, 0.7)],                inbound=[("sea", 26, 21)]),
    "SP-BOX-7":     dict(cover=70,  lots=[(95, 0.5), (66, 0.5)],                inbound=[]),
    "JT-TOTE-L":    dict(cover=175, lots=[(166, 0.45), (152, 0.35), (80, 0.2)], inbound=[]),
    "IN-STICK-120": dict(cover=40,  lots=[(45, 0.5), (17, 0.5)],                inbound=[("sea", 9, 14), ("sea", 30, 14)]),
    "BP-RUNNER-72": dict(cover=52,  lots=[(70, 0.6), (38, 0.4)],                inbound=[("sea", 33, 14)]),
    "CD-SET-3":     dict(cover=34,  lots=[(61, 0.3), (40, 0.7)],                inbound=[("sea", 14, 10)]),
    "PH-STAND-AL":  dict(cover=9,   lots=[(30, 1.0)],                           inbound=[("sea", 27, 21)]),
    "LD-LAMP-USB":  dict(cover=38,  lots=[(55, 0.5), (27, 0.5)],                inbound=[("sea", 15, 21)]),
    "DR-ORG-8":     dict(cover=11,  lots=[(41, 1.0)],                           inbound=[("sea", 29, 28)]),
    "WC-CLOCK-12":  dict(cover=260, lots=[(252, 0.3), (196, 0.4), (118, 0.3)],  inbound=[]),
}


def season(dates: pd.DatetimeIndex, profile: str) -> np.ndarray:
    """Month multipliers, blended from mid-month to mid-month so there are no steps."""
    idx = np.array(PROFILES[profile])
    pos = (dates.month - 1) + (dates.day - 15) / 30.0
    lo = np.floor(pos).astype(int)
    w = np.asarray(pos - lo)
    return idx[lo % 12] * (1 - w) + idx[(lo + 1) % 12] * w


def thanksgiving(year: int) -> pd.Timestamp:
    nov = pd.date_range(f"{year}-11-01", f"{year}-11-30")
    return nov[nov.dayofweek == 3][3]


def events(dates: pd.DatetimeIndex, profile: str) -> np.ndarray:
    """Black Friday week and a four-day summer deal event, every year."""
    mult = np.ones(len(dates))
    for year in sorted(set(dates.year)):
        bf = thanksgiving(year)
        lift = 2.2 if profile in ("q4", "q4_heavy") else 1.5
        mult[(dates >= bf) & (dates <= bf + pd.Timedelta(days=4))] *= lift
        july = pd.date_range(f"{year}-07-01", f"{year}-07-31")
        deal = july[july.dayofweek == 1][1]            # second Tuesday of July
        mult[(dates >= deal) & (dates <= deal + pd.Timedelta(days=3))] *= 1.7
    return mult


def spikes(dates: pd.DatetimeIndex, sku: str) -> np.ndarray:
    mult = np.ones(len(dates))
    for s, first, days, peak in SPIKES:
        if s != sku:
            continue
        t = np.asarray((dates - pd.Timestamp(first)).days)
        on = (t >= 0) & (t < days)
        shape = np.where(t < 0.4 * days, 1.0, 1.0 - (t - 0.4 * days) / (0.6 * days))
        mult[on] *= 1 + (peak - 1) * shape[on]
    return mult


def main() -> None:
    rng = np.random.default_rng(SEED)
    dates = pd.date_range(START, periods=DAYS, freq="D")
    years = np.arange(DAYS) / 365.0
    dow = np.array([0.97, 0.95, 0.95, 0.97, 1.00, 1.08, 1.08])[dates.dayofweek]

    cols = ["sku", "name", "lane", "price", "unit_cost", "amazon_fees",
            "weight_kg", "length_cm", "width_cm", "height_cm", "carton_qty"]
    sku_rows, sales_rows, lot_rows, inbound_rows = [], [], [], []
    ship_no = 1

    for (sku, name, lane, base, growth, profile, price, cost, fees, kg, l, w, h, carton) in SKUS:
        sku_rows.append((sku, name, lane, price, cost, fees, kg, l, w, h, carton))

        # slow week-to-week drift the forecast cannot see coming
        drift = np.zeros(DAYS // 7)
        for i in range(1, len(drift)):
            drift[i] = 0.6 * drift[i - 1] + rng.normal(0, 0.10)
        mean = (base * (1 + growth) ** years * season(dates, profile) * dow
                * events(dates, profile) * spikes(dates, sku) * np.exp(np.repeat(drift, 7)))
        k = 12.0                                       # negative binomial spread
        units = rng.negative_binomial(k, k / (k + mean))
        sales_rows.append(pd.DataFrame({"date": dates.date, "sku": sku, "units": units, "in_stock": 1}))

        state = STATE[sku]
        rate = units[-14:].mean()
        on_hand = int(round(state["cover"] * rate / carton)) * carton
        left = on_hand
        for j, (age, share) in enumerate(state["lots"]):
            qty = left if j == len(state["lots"]) - 1 else int(round(on_hand * share / carton)) * carton
            left -= qty
            lot_rows.append((sku, (AS_OF - pd.Timedelta(days=age)).date(), qty))
        for mode, lands_in, days_of_sales in state["inbound"]:
            qty = int(np.ceil(days_of_sales * rate / carton)) * carton
            transit = 45 if mode == "sea" else 8
            inbound_rows.append((f"FBA-DEMO-{ship_no:03d}", sku, mode, qty,
                                 (AS_OF + pd.Timedelta(days=lands_in - transit)).date(),
                                 (AS_OF + pd.Timedelta(days=lands_in)).date()))
            ship_no += 1

    OUT.mkdir(exist_ok=True)
    pd.DataFrame(sku_rows, columns=cols).to_csv(OUT / "skus.csv", index=False)
    pd.concat(sales_rows).to_csv(OUT / "sales_history.csv", index=False)
    pd.DataFrame(lot_rows, columns=["sku", "received_date", "units"]).to_csv(OUT / "inventory_lots.csv", index=False)
    pd.DataFrame(inbound_rows, columns=["shipment_id", "sku", "mode", "units", "ship_date", "eta"]).to_csv(
        OUT / "inbound_shipments.csv", index=False)
    print(f"Wrote demo data to {OUT} (sales {dates[0].date()} to {dates[-1].date()}, planning day {AS_OF.date()})")


if __name__ == "__main__":
    main()
