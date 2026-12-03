"""Screenshots of the app in demo mode, for the README (batch C).

Needs Playwright (not a project dependency: `pip install playwright==1.65.2`) and an installed Chrome. Start
the app in demo mode first, then run this script:
    DEMO_MODE=1 streamlit run app/app.py --server.port 8599 --server.headless true --theme.base light \
        --client.toolbarMode viewer
    python scripts/take_screenshots.py --url http://localhost:8599
Writes PNG files to docs/images/.
"""

from __future__ import annotations

import argparse
import pathlib
import urllib.parse

REPO = pathlib.Path(__file__).resolve().parents[1]
OUT = REPO / "docs" / "images"
SQL_SHOWN = "SQL that Genie ran"
SHOTS = [  # (file, question through ?q= or typed (starts with >), text that shows the page is ready)
    ("demo_home.png", None, "Try one of these"),
    ("demo_trend_chart.png", "How many students did Virginia Beach have in each school year?", SQL_SHOWN),
    (
        "demo_elementary.png",
        "What percentage of Fairfax County elementary students were Asian in 2024-25?",
        SQL_SHOWN,
    ),
    (
        "demo_ranking.png",
        "Which five school divisions gained the most students from 2015-16 to 2024-25?",
        SQL_SHOWN,
    ),
    ("demo_clarify.png", "How many students are in Richmond?", "Richmond County"),
    (
        "demo_out_of_scope.png",
        ">What is the average class size in Virginia high schools?",
        "does not include",
    ),
]
LAST_BLOCK = (
    "() => Math.max(...[...document.querySelectorAll('[data-testid=\"stMainBlockContainer\"] > div')]"
    ".map(e => e.getBoundingClientRect().bottom))"
)


def settle(page, expect: str | None = None) -> None:
    """Wait until the expected text is on the page and Streamlit has finished running (no "Stop" button)."""
    page.wait_for_selector('[data-testid="stApp"]', timeout=30_000)
    if expect:
        page.get_by_text(expect, exact=False).first.wait_for(timeout=30_000)
    page.wait_for_function(
        "() => ![...document.querySelectorAll('button, [data-testid=\"stStatusWidget\"]')]"
        ".some(e => e.innerText.trim() === 'Stop')",
        timeout=30_000,
    )
    page.wait_for_timeout(3000)  # charts draw after the script finishes


def main(argv: list[str] | None = None) -> int:
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description="Screenshots of the demo app.")
    parser.add_argument("--url", default="http://localhost:8599")
    args = parser.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for name, question, ready in SHOTS:
            # tall enough that Streamlit never scrolls inside its own container
            page = browser.new_page(viewport={"width": 1000, "height": 2600}, device_scale_factor=1)
            typed = bool(question) and question.startswith(">")
            if question and not typed:
                page.goto(f"{args.url}/?q={urllib.parse.quote(question)}")
            else:
                page.goto(args.url)
            settle(page, None if typed else ready)
            if typed:
                page.get_by_role("textbox").fill(question[1:])
                page.keyboard.press("Enter")
                settle(page, ready)
            height = min(2600, page.evaluate(LAST_BLOCK) + 40)  # crop to the content
            page.screenshot(path=str(OUT / name), clip={"x": 0, "y": 0, "width": 1000, "height": height})
            print(f"wrote docs/images/{name}")
            page.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
