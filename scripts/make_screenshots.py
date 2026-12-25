#!/usr/bin/env python3
"""Take the README screenshots from output/report.html.

Optional: only needed when you want to refresh docs/screenshots/.

    pip install playwright
    python -m fba_planner report
    python scripts/make_screenshots.py

Uses the Chrome already installed on the machine. If you have none, run
`playwright install chromium` and remove channel="chrome" below.
"""
from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "output" / "report.html"
SHOTS = ROOT / "docs" / "screenshots"

SECTIONS = {
    "overview": "#overview",
    "backtest": "#backtest",
    "plan": "#plan",
    "aged": "#aged",
}


def main() -> None:
    if not REPORT.exists():
        raise SystemExit("output/report.html not found. Run `python -m fba_planner report` first.")
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1180, "height": 900}, device_scale_factor=2)
        page.goto(REPORT.as_uri())
        page.wait_for_load_state("networkidle")
        for name, selector in SECTIONS.items():
            page.locator(selector).screenshot(path=str(SHOTS / f"{name}.png"))
            print(f"saved docs/screenshots/{name}.png")
        browser.close()


if __name__ == "__main__":
    main()
