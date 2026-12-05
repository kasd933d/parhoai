#!/usr/bin/env python
"""Capture ``docs/screenshots/`` from a running ParhoAI instance (PRD §21).

Uses **headless Chromium via Playwright**, so it works without a visible
desktop session (the normal screenshot path needs one). The app must already
be running:

    .\\.venv\\Scripts\\python.exe -m streamlit run app/main.py --server.port 8599
    .\\.venv\\Scripts\\python.exe scripts/capture_screenshots.py

First run downloads the browser once (``python -m playwright install chromium``).

Screens that need the live AI provider (chat with citations, Roman Urdu answer,
populated summary, quiz result) cannot be captured honestly without a key —
those stay marked pending in ``docs/screenshots/README.md``.

Credentials come from ``QA_EMAIL`` / ``QA_PASSWORD`` (defaults: the offline-QA
account created for §18.5 manual QA — local throwaway database only).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DESKTOP = {"width": 1280, "height": 800}
MOBILE = {"width": 390, "height": 844}

#: (filename, sidebar link name, expected page subtitle) — desktop captures.
DESKTOP_SHOTS = [
    ("02-dashboard.png", "Dashboard", "Your Personal AI Study Assistant"),
    ("03-upload.png", "My Documents", "My Documents"),
    ("04-chat.png", "Chat", "Chat with your document"),
    ("05-summaries.png", "Summaries", "Smart Summarizer"),
    ("06-quizzes.png", "Quizzes", "Quiz Generator"),
    ("07-study-mode.png", "Study Mode", "Study Mode"),
    ("08-settings.png", "Settings", "Settings"),
]


def _fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def _login(page, email: str, password: str) -> None:
    """Fill the landing-page login form and wait for the authenticated shell."""
    form = page.locator("[data-testid='stForm']").filter(has_text="Log in").first
    form.wait_for(timeout=30_000)
    inputs = form.locator("input")
    inputs.nth(0).fill(email)
    inputs.nth(1).fill(password)
    form.get_by_role("button", name="Log in").click()
    # Authenticated shell = sidebar with the Logout button.
    page.get_by_role("button", name="Logout").wait_for(timeout=30_000)


def _goto(page, link_name: str, subtitle: str) -> None:
    """Click a sidebar nav link and wait for that page's brand subtitle."""
    page.get_by_role("link", name=link_name, exact=True).click()
    page.locator("div.ph-subtitle", has_text=subtitle).first.wait_for(timeout=30_000)
    # Let any post-navigation widgets (charts, lists) settle.
    page.wait_for_timeout(700)


def _shoot(page, out_dir: Path, name: str) -> None:
    path = out_dir / name
    page.screenshot(path=str(path))
    print(f"  captured {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture docs/screenshots/ (PRD §21)")
    parser.add_argument("--base-url", default="http://localhost:8599")
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "docs" / "screenshots")
    args = parser.parse_args(argv)

    email = os.environ.get("QA_EMAIL", "qa.manual@example.com")
    password = os.environ.get("QA_PASSWORD", "Study2026")
    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        _fail(
            "playwright is not installed. Run: "
            ".\\.venv\\Scripts\\python.exe -m pip install playwright && "
            ".\\.venv\\Scripts\\python.exe -m playwright install chromium"
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # ---- Desktop pass ------------------------------------------------
        ctx = browser.new_context(viewport=DESKTOP, device_scale_factor=2)
        page = ctx.new_page()
        page.set_default_timeout(30_000)

        try:
            page.goto(args.base_url, wait_until="domcontentloaded")
        except Exception as exc:  # noqa: BLE001 - surface as actionable message
            _fail(f"could not reach {args.base_url} — is Streamlit running? ({exc})")

        # 01 landing (logged out): hero + auth card.
        page.locator("div.ph-hero").wait_for(timeout=60_000)
        page.wait_for_timeout(500)  # fonts/hero animation
        _shoot(page, out_dir, "01-landing.png")

        _login(page, email, password)

        for name, link, subtitle in DESKTOP_SHOTS:
            _goto(page, link, subtitle)
            _shoot(page, out_dir, name)

        ctx.close()

        # ---- Mobile pass (390 px, PRD §18.5 / §21) ------------------------
        ctx = browser.new_context(
            viewport=MOBILE, device_scale_factor=2, is_mobile=True, has_touch=True
        )
        page = ctx.new_page()
        page.set_default_timeout(30_000)
        page.goto(args.base_url, wait_until="domcontentloaded")
        page.locator("div.ph-hero").wait_for(timeout=60_000)
        _login(page, email, password)
        page.locator("div.ph-subtitle", has_text="Your Personal AI Study Assistant").wait_for(
            timeout=30_000
        )
        page.wait_for_timeout(700)
        _shoot(page, out_dir, "09-mobile-dashboard.png")

        ctx.close()
        browser.close()

    print("done — update docs/screenshots/README.md statuses.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
