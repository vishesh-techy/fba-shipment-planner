"""Three charts and one plain HTML page that pulls everything together."""
from __future__ import annotations

from html import escape
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .aged import aged_report  # noqa: E402
from .config import Config  # noqa: E402
from .data import Data  # noqa: E402
from .forecast import make_forecast  # noqa: E402
from .planner import HORIZON, build_plan, project  # noqa: E402
from .simulate import Result, backtest, summary_table  # noqa: E402

SEA, AIR = "#257de0", "#f47230"
INK, MUTED, GRID, AXIS, QUIET = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#9c9c9c"
AGE_RAMP = ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]          # young to old
POLICY_LABEL = {"baseline": "Baseline (reactive)", "planned": "Planned (sea first)"}

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Inter", "Helvetica Neue", "Arial", "DejaVu Sans"],
    "font.size": 9.5,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "figure.dpi": 160,
    "savefig.bbox": "tight",
    "savefig.facecolor": "white",
})


def _style(ax, grid: str = "y") -> None:
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom" if grid == "y" else "left"].set_visible(True)
    ax.spines["bottom" if grid == "y" else "left"].set_color(AXIS)
    ax.grid(axis=grid, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED, length=0)
    ax.title.set_color(INK)


def _compact(value: float, _pos=None) -> str:
    return f"{value / 1000:.0f}K" if abs(value) >= 1000 else f"{value:.0f}"


def chart_mode_split(results: dict[str, Result], path: Path) -> None:
    """Units shipped per four-week period, sea and air, one panel per policy."""
    fig, axes = plt.subplots(2, 1, figsize=(8.6, 5.0), sharex=True, sharey=True)
    for ax, (name, res) in zip(axes, results.items()):
        weekly = res.weekly
        period = weekly.week // 4
        sea = weekly.groupby(period).sea.sum()
        air = weekly.groupby(period).air.sum()
        starts = pd.to_datetime(weekly.groupby(period).week_start.first())
        x = np.arange(len(sea))
        ax.bar(x, sea, width=0.5, color=SEA, edgecolor="white", linewidth=1.5, label="Sea")
        ax.bar(x, air, width=0.5, bottom=sea, color=AIR, edgecolor="white", linewidth=1.5, label="Air")
        ax.set_title(f"{POLICY_LABEL[name]}: {res.summary['sea_share']:.0%} of units by sea")
        ax.set_xticks(x, [d.strftime("%d %b") for d in starts])
        ax.yaxis.set_major_formatter(FuncFormatter(_compact))
        _style(ax)
    axes[0].legend(loc="upper right", bbox_to_anchor=(1.0, 1.22), ncol=2, frameon=False, labelcolor=MUTED,
                   handlelength=1.0, handleheight=1.0)
    axes[1].set_xlabel("Four-week period starting", color=MUTED)
    fig.supylabel("Units shipped", color=MUTED, fontsize=9.5)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def chart_projection(data: Data, cfg: Config, plan: pd.DataFrame, path: Path, days: int = 75) -> str:
    """Stock projection for the SKU with the largest air line: with and without this plan."""
    row = plan.sort_values(["air_units", "sea_units"], ascending=False).iloc[0]
    sku = data.skus[row.sku]
    lane = cfg.lanes[sku.lane]
    pol = cfg.policies["planned"]
    fc = make_forecast(data.sales.index, data.sales[row.sku].to_numpy(), data.in_stock[row.sku].to_numpy(),
                       HORIZON, pol.forecast_method, pol.level_weeks)
    mine = data.inbound[data.inbound.sku == row.sku]
    inbound = [((eta - data.as_of).days, units) for eta, units in zip(mine.eta, mine.units)]
    new = [(lane.air_plan_days, row.air_units), (lane.sea_plan_days, row.sea_units)]
    without = project(row.on_hand, inbound, fc.daily)[:days]
    with_plan = project(row.on_hand, inbound + [n for n in new if n[1] > 0], fc.daily)[:days]
    x = np.arange(days)                                        # day 0 = planning day

    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    ax.plot(x, without, color=QUIET, linewidth=2, solid_capstyle="round")
    ax.plot(x, with_plan, color=SEA, linewidth=2, solid_capstyle="round")
    trigger = pol.air_trigger_cover_days * fc.daily[:days].mean()
    ax.axhline(trigger, color=MUTED, linewidth=1.5, linestyle=(0, (4, 3)))
    ax.annotate(f"{pol.air_trigger_cover_days} days of cover, about {round(trigger, -2):,.0f} units",
                (days - 1, trigger), xytext=(0, 5), textcoords="offset points", ha="right", color=MUTED,
                fontsize=8.5)

    events = [(d, "Sea already on the way lands") for d, _ in inbound if 0 < d < days]
    if row.air_units:
        events.append((lane.air_plan_days, "Air lands"))
    if row.sea_units and lane.sea_plan_days < days:
        events.append((lane.sea_plan_days, "New sea order lands"))
    top = max(with_plan.max(), without.max())
    for day, label in events:
        level = with_plan[day]                                 # stock at the end of the landing day
        ax.plot([day], [level], marker="o", markersize=7, color=SEA, markeredgecolor="white", markeredgewidth=2)
        ax.annotate(label, (day, level), xytext=(0, 9), textcoords="offset points", ha="center",
                    color=MUTED, fontsize=8.5)
    ax.annotate("With this plan", (days - 1, with_plan[-1]), xytext=(6, 0), textcoords="offset points",
                va="center", color=INK, fontsize=9)
    ax.annotate("No new orders", (days - 1, without[-1]), xytext=(6, 0), textcoords="offset points",
                va="center", color=INK, fontsize=9)
    ax.set_ylim(0, top * 1.18)
    ax.set_xlim(0, days - 1)
    ax.set_xlabel(f"Days from {data.as_of.date()}", color=MUTED)
    ax.set_ylabel("Units sellable at FBA", color=MUTED)
    ax.yaxis.set_major_formatter(FuncFormatter(_compact))
    ax.set_title(f"{row.sku}: projected stock")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return row.sku


def chart_aged(aged: pd.DataFrame, path: Path) -> None:
    """Units on hand by age band, one bar per SKU."""
    bands = [("units_0_90", "0-90 days"), ("units_91_180", "91-180"), ("units_181_270", "181-270"),
             ("units_271_plus", "271+")]
    df = aged.iloc[::-1]
    y = np.arange(len(df))
    fig, ax = plt.subplots(figsize=(8.6, 4.2))
    left = np.zeros(len(df))
    for (col, label), color in zip(bands, AGE_RAMP):
        ax.barh(y, df[col], left=left, height=0.5, color=color, edgecolor="white", linewidth=1.5, label=label)
        left += df[col].to_numpy()
    ax.set_yticks(y, df.sku)
    ax.set_xlim(0, left.max() * 1.04)
    ax.xaxis.set_major_formatter(FuncFormatter(_compact))
    ax.set_xlabel("Units on hand at FBA", color=MUTED)
    ax.set_title("Stock on hand by age")
    ax.legend(title="Age of stock", loc="lower right", frameon=False, labelcolor=MUTED,
              handlelength=1.0, handleheight=1.0)
    ax.get_legend().get_title().set_color(MUTED)
    _style(ax, grid="x")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ---------------------------------------------------------------------------------------

CSS = """
body { font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; color: #191919; background: #f9f9f9; margin: 0; }
main { max-width: 1080px; margin: 0 auto; padding: 28px 24px 56px; }
h1 { font-size: 24px; margin: 0 0 4px; }
h2 { font-size: 17px; margin: 0 0 4px; }
p { margin: 0 0 12px; }
.note { color: #666666; }
section { background: #ffffff; border: 1px solid #e7e7e7; border-radius: 8px; padding: 20px 22px; margin-top: 18px; }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 14px 0 4px; }
.tile { background: #ffffff; border: 1px solid #e7e7e7; border-radius: 8px; padding: 12px 14px; }
.tile .label { color: #666666; font-size: 12.5px; }
.tile .value { font-size: 26px; font-weight: 600; margin: 2px 0; }
.tile .sub { color: #666666; font-size: 12.5px; }
table { border-collapse: collapse; width: 100%; font-size: 13px; margin: 8px 0 4px; }
th { text-align: left; color: #666666; font-weight: 500; border-bottom: 1px solid #c2c2c2; padding: 6px 8px; vertical-align: bottom; }
td { border-bottom: 1px solid #e7e7e7; padding: 6px 8px; vertical-align: top; white-space: nowrap; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
td.wrap { white-space: normal; min-width: 240px; }
img { max-width: 100%; height: auto; display: block; margin: 10px 0 0; }
.scroll { overflow-x: auto; }
"""


def _table(df: pd.DataFrame, headers: dict[str, str], formats: dict[str, str] | None = None,
           wrap: tuple[str, ...] = (), right: tuple[str, ...] = ()) -> str:
    """HTML table with the chosen columns. Numbers are right-aligned and a zero shows as a dash."""
    formats = formats or {}
    numeric = {c for c in headers if pd.api.types.is_numeric_dtype(df[c])}
    out = ["<div class='scroll'><table><thead><tr>"]
    out += [f"<th class='{'num' if c in numeric or c in right else ''}'>{escape(h)}</th>" for c, h in headers.items()]
    out.append("</tr></thead><tbody>")
    for _, row in df.iterrows():
        out.append("<tr>")
        for c in headers:
            value = row[c]
            if c in numeric:
                text = formats.get(c, "{:,.0f}").format(value) if value != 0 else "-"
                out.append(f"<td class='num'>{text}</td>")
            else:
                css = "num" if c in right else "wrap" if c in wrap else ""
                out.append(f"<td class='{css}'>{escape(str(value))}</td>")
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def _tile(label: str, value: str, sub: str) -> str:
    return (f"<div class='tile'><div class='label'>{escape(label)}</div>"
            f"<div class='value'>{escape(value)}</div><div class='sub'>{escape(sub)}</div></div>")


def write_report(data: Data, cfg: Config, out_dir: Path) -> Path:
    """Run everything, write the CSVs, the charts and report.html. Returns the report path."""
    charts = out_dir / "charts"
    charts.mkdir(parents=True, exist_ok=True)

    plan, lanes = build_plan(data, cfg)
    aged = aged_report(data, cfg)
    results = backtest(data, cfg)
    summary = summary_table(results)

    plan.to_csv(out_dir / "shipment_plan.csv", index=False)
    lanes.to_csv(out_dir / "lane_summary.csv", index=False)
    aged.to_csv(out_dir / "aged_inventory.csv", index=False)
    summary.to_csv(out_dir / "backtest_summary.csv", index=False)
    pd.concat([r.weekly.assign(policy=name) for name, r in results.items()]).to_csv(
        out_dir / "backtest_weekly.csv", index=False)

    chart_mode_split(results, charts / "mode_split.png")
    focus = chart_projection(data, cfg, plan, charts / "stock_projection.png")
    chart_aged(aged, charts / "aged_inventory.png")

    base, new = results["baseline"].summary, results["planned"].summary
    sea_units, air_units = int(plan.sea_units.sum()), int(plan.air_units.sum())
    week_share = sea_units / max(sea_units + air_units, 1)
    target = cfg.targets.get("sea_share", 0.9)
    tiles = "".join([
        _tile("Sea share, last 52 weeks replayed", f"{new['sea_share']:.1%}", f"Baseline {base['sea_share']:.1%}"),
        _tile("Freight per unit shipped", f"${new['freight_per_unit']:.2f}", f"Baseline ${base['freight_per_unit']:.2f}"),
        _tile("Demand filled", f"{new['fill_rate']:.1%}", f"Baseline {base['fill_rate']:.1%}"),
        _tile("This week's plan by sea", f"{week_share:.0%}", f"{sea_units:,} sea, {air_units:,} air units. Target {target:.0%}"),
    ])

    summary_html = _table(summary, {"measure": "Measure", "baseline": POLICY_LABEL["baseline"],
                                    "planned": POLICY_LABEL["planned"]}, right=("baseline", "planned"))
    plan_html = _table(plan, {
        "sku": "SKU", "lane": "Lane", "forecast_per_day": "Forecast / day", "on_hand": "On hand",
        "inbound": "On the way", "cover_days": "Cover, days", "sea_units": "Ship by sea",
        "air_units": "Ship by air", "reason": "Why"}, {"forecast_per_day": "{:,.0f}"}, wrap=("reason",))
    lanes_html = _table(lanes, {
        "lane": "Lane", "sea_units": "Sea units", "sea_cbm": "Sea CBM", "sea_booking": "Sea booking",
        "sea_cost": "Sea cost", "sea_lead_days": "Sea lead, days", "air_units": "Air units",
        "air_chargeable_kg": "Air chargeable kg", "air_cost": "Air cost", "air_lead_days": "Air lead, days"},
        {"sea_cbm": "{:,.1f}", "sea_cost": "${:,.0f}", "air_cost": "${:,.0f}"})
    aged_html = _table(aged, {
        "sku": "SKU", "on_hand": "On hand", "cover_days": "Cover, days", "oldest_days": "Oldest lot, days",
        "units_181_270": "181-270 days", "units_271_plus": "271+ days",
        "crossing_181_in_90d": "Turning 181 within 90 days", "extra_storage_6m": "Extra storage, 6 months",
        "action": "Action"}, {"extra_storage_6m": "${:,.0f}"}, wrap=("action",))
    legs = pd.DataFrame([{"lane": code, "leg": name, "days": days}
                         for code, lane in cfg.lanes.items() for name, days in lane.sea_legs])
    lead = "; ".join(f"{code}: sea {lane.sea_days} days nominal, {lane.sea_plan_days} planned; "
                     f"air {lane.air_days} nominal, {lane.air_plan_days} planned" for code, lane in cfg.lanes.items())

    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>FBA shipment plan, {data.as_of.date()}</title><style>{CSS}</style></head><body><main>
<header id="overview">
<h1>FBA shipment plan</h1>
<p class="note">Planning day {data.as_of.date()}. Demo data: every SKU, sale, rate and transit time here is invented.</p>
<div class="tiles">{tiles}</div>
</header>

<section id="backtest"><h2>Does the policy work? Last 52 weeks replayed</h2>
<p class="note">Same demand and same transit delays for both policies. Only the planning rules differ.</p>
{summary_html}
<img src="charts/mode_split.png" alt="Units shipped per four-week period by sea and by air, baseline against planned policy">
</section>

<section id="plan"><h2>This week: what to ship</h2>
<p class="note">Sea first. Air only where stock would run short before a sea shipment can land.</p>
{plan_html}
<h2 style="margin-top:18px">Bookings by lane</h2>
{lanes_html}
<img src="charts/stock_projection.png" alt="Projected stock for {escape(focus)} with and without this plan">
</section>

<section id="aged"><h2>Aged inventory: what to clear</h2>
<p class="note">Storage gets more expensive from day 181. Stock sells first in, first out, so each lot is
checked against the forecast.</p>
{aged_html}
<img src="charts/aged_inventory.png" alt="Units on hand by age band for each SKU">
</section>

<section id="lanes"><h2>Sea route, leg by leg</h2>
<p class="note">{escape(lead)}.</p>
{_table(legs, {"lane": "Lane", "leg": "Leg", "days": "Days"})}
</section>
</main></body></html>
"""
    path = out_dir / "report.html"
    path.write_text(html)
    return path
