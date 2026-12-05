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
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.environ.get("RUN_E2E") != "1",
        reason="browser E2E — set RUN_E2E=1 (Playwright + Chromium required)",
    ),
]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PORT = int(os.environ.get("E2E_PORT", "8613"))
BASE_URL = f"http://127.0.0.1:{PORT}"
PASSWORD = "Study2026"


def _wait_ready(base_url: str, timeout: float = 90.0) -> None:
    """Block until Streamlit's health endpoint answers."""
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/_stcore/health", timeout=2) as response:
                if response.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001 - server still starting
            last_error = exc
        time.sleep(0.5)
    raise RuntimeError(f"streamlit did not become ready at {base_url}: {last_error}")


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


@pytest.fixture(scope="module")
def app_server(tmp_path_factory: pytest.TempPathFactory):
    """Start Streamlit against a fresh database; yields (base_url, db_path, log)."""
    try:
        import playwright  # noqa: F401
    except ImportError:  # pragma: no cover - environment guard
        pytest.skip("playwright is not installed")

    db_path = tmp_path_factory.mktemp("e2e") / "e2e.db"
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{db_path}",
        "APP_ENV": "development",
        "LLM_PROVIDER": "gemini",
        "EMBEDDING_PROVIDER": "gemini",
    }
    # Create the schema in the throwaway database (PRD §20.2 local run).
    created = subprocess.run(
        [sys.executable, "scripts/init_db.py"],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if created.returncode != 0:  # pragma: no cover - environment guard
        pytest.fail(f"init_db failed:\n{created.stdout}\n{created.stderr}")

    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app/main.py",
            "--server.port",
            str(PORT),
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    # Drain the server log on a thread so nothing blocks on a full pipe and
    # failures can print it (the reader must outlive the Popen buffer).
    log_lines: list[str] = []

    def _drain() -> None:
        for line in server.stdout or []:
            log_lines.append(line.rstrip())

    reader = threading.Thread(target=_drain, daemon=True)
    reader.start()
    try:
        _wait_ready(BASE_URL)
        yield BASE_URL, db_path, log_lines
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:  # pragma: no cover - defensive
            server.kill()
        reader.join(timeout=5)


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


def _settle(page, ms: int = 2000) -> None:
    """Let Streamlit's startup rerun (cookie-component delivery) finish.

    Filling a form while that rerun is in flight loses the typed values: the
    frontend re-renders the widgets from the then-empty state and the submit
    arrives with blank fields ("Email is required").
    """
    page.wait_for_timeout(ms)


def _submit_form(page, values: list[str], submit_label: str, tab: str | None = None) -> None:
    """Fill a landing-page form, verify the values stuck, then submit."""
    if tab is not None:
        page.get_by_role("tab", name=tab).click()
        _settle(page, 800)
    form = page.locator("[data-testid='stForm']").filter(has_text=submit_label).first
    form.wait_for()
    for attempt in range(3):
        for index, value in enumerate(values):
            form.locator("input").nth(index).fill(value)
        if all(
            form.locator("input").nth(index).input_value() == value
            for index, value in enumerate(values)
        ):
            break
        page.wait_for_timeout(700)  # a rerun raced the fill — try again
        assert attempt < 2, f"could not keep values in the {submit_label!r} form"
    form.get_by_role("button", name=submit_label).click()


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
    _settle(page)  # cookie component delivers its value → startup rerun
    email = f"e2e{uuid.uuid4().hex[:8]}@test.com"
    _submit_form(page, [email, PASSWORD, PASSWORD], "Create account", tab="Register")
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
    _settle(page)
    _wait_for_cookie(context, present=False)
    assert _session_rows(db_path) == 0, "logout must revoke the server-side session"

    # ---- Reload again: stays logged out ------------------------------------
    page.reload(wait_until="domcontentloaded")
    page.locator("div.ph-hero").wait_for()
    assert page.get_by_role("button", name="Logout").count() == 0

    # ---- Login form still works, and persists again ------------------------
    _settle(page)
    _submit_form(page, [email, PASSWORD], "Log in")
    page.get_by_role("button", name="Logout").wait_for()
    _wait_for_cookie(context, present=True)
    page.reload(wait_until="domcontentloaded")
    page.get_by_role("button", name="Logout").wait_for()
    assert page.locator("div.ph-hero").count() == 0
