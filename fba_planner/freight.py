"""Freight cost for one shipment."""
from __future__ import annotations

from .config import Lane
from .data import Sku


def chargeable_kg(sku: Sku, lane: Lane, units: float = 1) -> float:
    """Air is billed on the larger of real weight and volumetric weight."""
    volumetric = sku.cbm * 1e6 / lane.volumetric_divisor
    return max(sku.weight_kg, volumetric) * units


def air_cost(sku: Sku, lane: Lane, units: float = 1) -> float:
    return chargeable_kg(sku, lane, units) * lane.air_cost_per_kg


def sea_cost_lcl(sku: Sku, lane: Lane, units: float = 1) -> float:
    """Per-unit sea cost at the LCL rate; used for quick air-versus-sea comparisons."""
    return sku.cbm * units * lane.lcl_cost_per_cbm


def sea_cost(cbm: float, lane: Lane) -> tuple[float, str]:
    """Cheapest way to move `cbm` by sea: full containers, LCL, or a mix.

    Returns (cost, description).
    """
    if cbm <= 0:
        return 0.0, "nothing by sea"
    best_cost, best_mix = cbm * lane.lcl_cost_per_cbm, {}
    boxes = sorted(lane.containers, key=lambda c: -c[1])          # largest first

    def search(i: int, left: float, cost: float, mix: dict) -> None:
        nonlocal best_cost, best_mix
        rest = max(left, 0.0) * lane.lcl_cost_per_cbm             # whatever is left goes LCL
        if cost + rest < best_cost - 1e-9:
            best_cost, best_mix = cost + rest, dict(mix)
        if i == len(boxes) or left <= 0:
            return
        name, size, price = boxes[i]
        for n in range(int(left // size) + 2):
            if n:
                mix[name] = n
            search(i + 1, left - n * size, cost + n * price, mix)
            mix.pop(name, None)

    search(0, cbm, 0.0, {})

    if not best_mix:
        return best_cost, f"LCL {cbm:.1f} CBM"
    capacity = sum(best_mix.get(name, 0) * size for name, size, _ in boxes)
    parts = [f"{n} x {name}" for name, n in best_mix.items()]
    if cbm > capacity:
        return best_cost, " + ".join(parts) + f" + LCL {cbm - capacity:.1f} CBM"
    return best_cost, " + ".join(parts) + f" ({cbm / capacity:.0%} full)"
