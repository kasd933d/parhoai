"""E2E: persistent login in a real browser (PRD §10.1 item 5, milestone M10).

Boots a headless Streamlit server on a throwaway SQLite database and drives
it with Playwright/Chromium — the only honest way to verify the browser half
of the feature (AppTest has no browser, so the cookie component returns no
value there). Skipped unless ``RUN_E2E=1``:

    RUN_E2E=1 .\\.venv\\Scripts\\python.exe -m pytest tests/e2e -q

Covered: register/login sets the ``parhoai_session`` cookie **and** a server
row → reload stays logged in → logout clears both → reload stays logged out →
the login form still works afterwards.
"""

from __future__ import annotations

import os
import sqlite3
import time
import uuid
from pathlib import Path

import pytest

from tests.e2e.helpers import PASSWORD, settle, submit_form

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.environ.get("RUN_E2E") != "1",
        reason="browser E2E — set RUN_E2E=1 (Playwright + Chromium required)",
    ),
]


def _session_rows(db_path: Path) -> int:
    """Rows in the server's ``sessions`` table (read-only, retried)."""
    for attempt in range(10):
        try:
            con = sqlite3.connect(str(db_path), timeout=5)
            try:
                count = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            finally:
                con.close()
            return int(count)
        except sqlite3.OperationalError:  # writer holds the lock — retry
            if attempt == 9:
                raise
            time.sleep(0.3)
    raise AssertionError("unreachable")


def test_login_persists_across_reload_and_logout(app_server) -> None:
    """The full M10 persistent-login loop in a real browser."""
    from playwright.sync_api import sync_playwright

    base_url, db_path, server_log = app_server

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.set_default_timeout(90_000)
        console: list[str] = []
        page.on("console", lambda m: console.append(f"[{m.type}] {m.text}"))
        page.on("pageerror", lambda e: console.append(f"[pageerror] {e}"))

        try:
            _drive_browser(page, context, base_url, db_path)
        except Exception:
            # Diagnostics first: the Streamlit page state explains most E2E
            # failures (a server traceback lands in server_log).
            print("\n--- E2E failure diagnostics ---")
            try:
                print("BODY:", page.locator("body").inner_text()[:1200].replace("\n", " | "))
            except Exception as exc:  # noqa: BLE001 - page may be gone
                print("BODY unavailable:", exc)
            print("CONSOLE:", [c for c in console if "error" in c.lower()][:10])
            print("SERVER LOG TAIL:", server_log[-25:])
            raise
        finally:
            browser.close()


def _wait_for_cookie(context, present: bool, timeout: float = 15.0) -> None:
    """Wait until the login cookie appears (or disappears) in the browser.

    Component iframes execute their JS asynchronously at the end of a run, so
    the cookie state settles shortly after the UI reflects the action.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = any(c["name"] == "parhoai_session" for c in context.cookies())
        if found == present:
            return
        time.sleep(0.25)
    raise AssertionError(f"cookie present={present} did not settle within {timeout}s")


def _drive_browser(page, context, base_url: str, db_path: Path) -> None:
    """Register → reload → logout → reload → login → reload, with assertions."""
    # ---- Register: mints the cookie + the server-side session row ----------
    page.goto(base_url, wait_until="domcontentloaded")
    page.locator("div.ph-hero").wait_for()
    settle(page)  # cookie component delivers its value → startup rerun
    email = f"e2e{uuid.uuid4().hex[:8]}@test.com"
    submit_form(page, [email, PASSWORD, PASSWORD], "Create account", tab="Register")
    page.get_by_role("button", name="Logout").wait_for()
    _wait_for_cookie(context, present=True)
    assert _session_rows(db_path) == 1, "login must store a server-side session row"

    # ---- Reload: the actual stretch feature --------------------------------
    page.reload(wait_until="domcontentloaded")
    page.get_by_role("button", name="Logout").wait_for()
    assert page.locator("div.ph-hero").count() == 0, "reload must not show the landing page"
    assert _session_rows(db_path) == 1

    # ---- Logout: cookie and server row both go -----------------------------
    page.get_by_role("button", name="Logout").click()
    page.locator("div.ph-hero").wait_for()
    settle(page)
    _wait_for_cookie(context, present=False)
    assert _session_rows(db_path) == 0, "logout must revoke the server-side session"

    # ---- Reload again: stays logged out ------------------------------------
    page.reload(wait_until="domcontentloaded")
    page.locator("div.ph-hero").wait_for()
    assert page.get_by_role("button", name="Logout").count() == 0

    # ---- Login form still works, and persists again ------------------------
    settle(page)
    submit_form(page, [email, PASSWORD], "Log in")
    page.get_by_role("button", name="Logout").wait_for()
    _wait_for_cookie(context, present=True)
    page.reload(wait_until="domcontentloaded")
    page.get_by_role("button", name="Logout").wait_for()
    assert page.locator("div.ph-hero").count() == 0
