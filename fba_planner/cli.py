"""Command line entry point: python -m fba_planner <command>"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .aged import aged_report
from .config import load_config
from .data import load_data
from .planner import build_plan
from .simulate import backtest, summary_table


def _show(df: pd.DataFrame) -> None:
    with pd.option_context("display.width", 250, "display.max_columns", 40, "display.max_colwidth", 110):
        print(df.to_string(index=False))


def cmd_plan(data, cfg, out: Path) -> None:
    plan, lanes = build_plan(data, cfg)
    plan.to_csv(out / "shipment_plan.csv", index=False)
    lanes.to_csv(out / "lane_summary.csv", index=False)
    print(f"Shipment plan for {data.as_of.date()}\n")
    _show(plan[["sku", "lane", "forecast_per_day", "on_hand", "inbound", "cover_days",
                "sea_units", "air_units", "reason"]])
    print("\nBookings by lane\n")
    _show(lanes)
    sea, air = int(plan.sea_units.sum()), int(plan.air_units.sum())
    target = cfg.targets.get("sea_share", 0.9)
    print(f"\nThis plan: {sea:,} units by sea, {air:,} by air "
          f"({sea / max(sea + air, 1):.0%} sea, target {target:.0%}).")
    print(f"Saved {out / 'shipment_plan.csv'} and {out / 'lane_summary.csv'}")


def cmd_aged(data, cfg, out: Path) -> None:
    aged = aged_report(data, cfg)
    aged.to_csv(out / "aged_inventory.csv", index=False)
    print(f"Aged inventory as of {data.as_of.date()}\n")
    _show(aged.drop(columns=["name", "units_0_90", "units_91_180"]))
    print(f"\nSaved {out / 'aged_inventory.csv'}")


def cmd_backtest(data, cfg, out: Path) -> None:
    results = backtest(data, cfg)
    summary = summary_table(results)
    summary.to_csv(out / "backtest_summary.csv", index=False)
    pd.concat([r.weekly.assign(policy=name) for name, r in results.items()]).to_csv(
        out / "backtest_weekly.csv", index=False)
    print("Last 52 weeks replayed under each policy\n")
    _show(summary)
    print("\nSea share by SKU, planned policy\n")
    by_sku = results["planned"].by_sku[["sku", "lane", "sea_units", "air_units", "sea_share", "lost"]].copy()
    by_sku["sea_share"] = (by_sku.sea_share * 100).round(1)
    _show(by_sku.rename(columns={"sea_share": "sea_share_%", "lost": "lost_units"}))
    print(f"\nSaved {out / 'backtest_summary.csv'} and {out / 'backtest_weekly.csv'}")


def cmd_lanes(data, cfg, out: Path) -> None:
    for code, lane in cfg.lanes.items():
        print(f"{code}: {lane.origin} -> {lane.destination}")
        print(f"  Air: {lane.air_days} days nominal, {lane.air_plan_days} planned, "
              f"${lane.air_cost_per_kg:.2f} per chargeable kg")
        print(f"  Sea: {lane.sea_days} days nominal, {lane.sea_plan_days} planned, "
              f"LCL ${lane.lcl_cost_per_cbm:.0f} per CBM")
        for name, days in lane.sea_legs:
            print(f"    {days:>3} days  {name}")
        for name, cbm, cost in lane.containers:
            print(f"    {name}: {cbm:.0f} CBM usable, ${cost:,.0f} (${cost / cbm:.0f} per CBM when full)")
        print("  Before you ship:")
        for item in lane.compliance:
            print(f"    [ ] {item}")
        print()


def cmd_report(data, cfg, out: Path) -> None:
    from .report import write_report        # imported here so the other commands do not need matplotlib
    path = write_report(data, cfg, out)
    print(f"Wrote {path} with charts in {out / 'charts'}")


COMMANDS = {
    "plan": (cmd_plan, "this week's shipment plan: what goes by sea, what goes by air, and why"),
    "aged": (cmd_aged, "stock that is old or about to turn 181 days, with a suggested action"),
    "backtest": (cmd_backtest, "replay the last 52 weeks under the baseline and the planned policy"),
    "lanes": (cmd_lanes, "print each lane: lead times, sea legs, rates and the pre-shipment checklist"),
    "report": (cmd_report, "run everything and write output/report.html with charts"),
}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="fba_planner", description="Sea-first FBA shipment planner (demo).")
    parser.add_argument("--data", default=None, help="folder with the CSV inputs (default: data/)")
    parser.add_argument("--config", default=None, help="folder with the YAML config (default: config/)")
    parser.add_argument("--out", default="output", help="folder for results (default: output/)")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, (_, text) in COMMANDS.items():
        sub.add_parser(name, help=text)
    args = parser.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    COMMANDS[args.command][0](load_data(args.data), load_config(args.config), out)


if __name__ == "__main__":
    main()
