"""Load the three YAML config files into small typed objects."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Lane:
    code: str
    origin: str
    destination: str
    air_transit_days: int
    air_receive_days: int
    air_delay: tuple[int, int]
    air_cost_per_kg: float
    volumetric_divisor: float
    sea_legs: tuple[tuple[str, int], ...]
    sea_delay: tuple[int, int]
    sea_hold_chance: float
    sea_hold_days: tuple[int, int]
    lcl_cost_per_cbm: float
    containers: tuple[tuple[str, float, float], ...]   # (name, usable cbm, cost)
    compliance: tuple[str, ...]

    @property
    def air_days(self) -> int:
        """Nominal air lead time: pickup to sellable."""
        return self.air_transit_days + self.air_receive_days

    @property
    def sea_days(self) -> int:
        """Nominal sea lead time: sum of the legs."""
        return sum(days for _, days in self.sea_legs)

    @property
    def air_plan_days(self) -> int:
        """Lead time to plan with: nominal plus the average delay."""
        return self.air_days + round(sum(self.air_delay) / 2)

    @property
    def sea_plan_days(self) -> int:
        return self.sea_days + round(sum(self.sea_delay) / 2)

    @property
    def sea_delay_std(self) -> float:
        """Standard deviation of the sea delay in days: the ordinary spread plus the occasional hold."""
        lo, hi = self.sea_delay
        var = ((hi - lo + 1) ** 2 - 1) / 12
        p, (h_lo, h_hi) = self.sea_hold_chance, self.sea_hold_days
        h_mean = (h_lo + h_hi) / 2
        var += p * ((h_hi - h_lo + 1) ** 2 - 1) / 12 + p * (1 - p) * h_mean ** 2
        return var ** 0.5


@dataclass(frozen=True)
class Policy:
    name: str
    review_every_days: int
    sea_every_days: int
    forecast_method: str
    level_weeks: int
    safety_z: float
    min_cover_days: int
    max_cover_days: int
    min_sea_line_days: int
    air_trigger_cover_days: int
    air_bridge_days: int
    air_lot_cover_days: int
    air_margin_check: bool

    def with_changes(self, **changes) -> "Policy":
        return replace(self, **changes)


@dataclass(frozen=True)
class Config:
    lanes: dict[str, Lane]
    policies: dict[str, Policy]
    targets: dict
    rules: dict


def _lane(code: str, raw: dict) -> Lane:
    air, sea = raw["air"], raw["sea"]
    return Lane(
        code=code,
        origin=raw["origin"],
        destination=raw["destination"],
        air_transit_days=int(air["transit_days"]),
        air_receive_days=int(air["receive_days"]),
        air_delay=tuple(air.get("delay_days", [0, 0])),
        air_cost_per_kg=float(air["cost_per_chargeable_kg"]),
        volumetric_divisor=float(air.get("volumetric_divisor", 6000)),
        sea_legs=tuple((leg["name"], int(leg["days"])) for leg in sea["legs"]),
        sea_delay=tuple(sea.get("delay_days", [0, 0])),
        sea_hold_chance=float(sea.get("hold_chance", 0.0)),
        sea_hold_days=tuple(sea.get("hold_days", [0, 0])),
        lcl_cost_per_cbm=float(sea["lcl_cost_per_cbm"]),
        containers=tuple((c["name"], float(c["usable_cbm"]), float(c["cost"])) for c in sea.get("containers", [])),
        compliance=tuple(raw.get("compliance", [])),
    )


def _policy(name: str, raw: dict) -> Policy:
    air = raw.get("air", {})
    return Policy(
        name=name,
        review_every_days=int(raw["review_every_days"]),
        sea_every_days=int(raw["sea_every_days"]),
        forecast_method=raw["forecast"]["method"],
        level_weeks=int(raw["forecast"]["level_weeks"]),
        safety_z=float(raw["safety_z"]),
        min_cover_days=int(raw["min_cover_days"]),
        max_cover_days=int(raw["max_cover_days"]),
        min_sea_line_days=int(raw.get("min_sea_line_days", 0)),
        air_trigger_cover_days=int(air.get("trigger_cover_days", 14)),
        air_bridge_days=int(air.get("bridge_days", 21)),
        air_lot_cover_days=int(air.get("lot_cover_days", 0)),
        air_margin_check=bool(air.get("margin_check", False)),
    )


def load_config(config_dir: Path | str | None = None) -> Config:
    config_dir = Path(config_dir) if config_dir else ROOT / "config"
    lanes = yaml.safe_load((config_dir / "lanes.yaml").read_text())["lanes"]
    policy = yaml.safe_load((config_dir / "policy.yaml").read_text())
    rules = yaml.safe_load((config_dir / "fba_rules.yaml").read_text())
    return Config(
        lanes={code: _lane(code, raw) for code, raw in lanes.items()},
        policies={name: _policy(name, policy[name]) for name in ("planned", "baseline")},
        targets=policy.get("targets", {}),
        rules=rules,
    )
