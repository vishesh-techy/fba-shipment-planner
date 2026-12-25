"""Load the CSV inputs."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import ROOT

CUFT_PER_CBM = 35.3147


@dataclass(frozen=True)
class Sku:
    sku: str
    name: str
    lane: str
    price: float
    unit_cost: float
    amazon_fees: float
    weight_kg: float
    length_cm: float
    width_cm: float
    height_cm: float
    carton_qty: int

    @property
    def cbm(self) -> float:
        return self.length_cm * self.width_cm * self.height_cm / 1e6

    @property
    def cuft(self) -> float:
        return self.cbm * CUFT_PER_CBM

    @property
    def margin_before_freight(self) -> float:
        return self.price - self.unit_cost - self.amazon_fees


@dataclass
class Data:
    skus: dict[str, Sku]
    sales: pd.DataFrame        # index = date, one column per SKU, units sold
    in_stock: pd.DataFrame     # same shape, True where the SKU was buyable all day
    lots: pd.DataFrame         # sku, received_date, units (what is on hand at FBA)
    inbound: pd.DataFrame      # shipment_id, sku, mode, units, ship_date, eta

    @property
    def as_of(self) -> pd.Timestamp:
        """Planning day: the first day after the sales history."""
        return self.sales.index[-1] + pd.Timedelta(days=1)


def load_data(data_dir: Path | str | None = None) -> Data:
    data_dir = Path(data_dir) if data_dir else ROOT / "data"

    sku_df = pd.read_csv(data_dir / "skus.csv")
    skus = {row.sku: Sku(**row._asdict()) for row in sku_df.itertuples(index=False)}

    history = pd.read_csv(data_dir / "sales_history.csv", parse_dates=["date"])
    if "in_stock" not in history:
        history["in_stock"] = 1
    order = list(skus)
    sales = history.pivot(index="date", columns="sku", values="units")[order]
    in_stock = history.pivot(index="date", columns="sku", values="in_stock")[order].astype(bool)
    full = pd.date_range(sales.index[0], sales.index[-1], freq="D")
    if len(full) != len(sales):
        raise ValueError("sales_history.csv must have one row per SKU for every day, with no gaps")

    lots = pd.read_csv(data_dir / "inventory_lots.csv", parse_dates=["received_date"])
    inbound = pd.read_csv(data_dir / "inbound_shipments.csv", parse_dates=["ship_date", "eta"])
    return Data(skus=skus, sales=sales, in_stock=in_stock, lots=lots, inbound=inbound)
