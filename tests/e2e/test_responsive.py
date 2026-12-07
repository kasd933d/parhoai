"""E2E: responsive layout at the PRD §11.4 reference viewports.

§11.4: "Test at 360×800, 768×1024, 1440×900" and NFR-6 ("usable from 360 px
width up to 1440 px"). For every viewport the test loads the landing page,
authenticates, then walks **all seven app pages** asserting:

- no horizontal overflow (``scrollWidth`` fits the viewport — the failure mode
  of a layout that only works on wide screens), and
- a page marker rendered, so a navigation click that silently did nothing
  cannot pass as a fit.

Shares the session-scoped server from ``conftest.py`` with the persistent-login
test. Skipped unless ``RUN_E2E=1``:

    RUN_E2E=1 .\\.venv\\Scripts\\python.exe -m pytest tests/e2e -q
"""

from __future__ import annotations

import os
import time
import uuid

import pytest

from tests.e2e.helpers import PASSWORD, settle, submit_form

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.environ.get("RUN_E2E") != "1",
        reason="browser E2E — set RUN_E2E=1 (Playwright + Chromium required)",
    ),
]

#: PRD §11.4 reference viewports.
VIEWPORTS = [(360, 800), (768, 1024), (1440, 900)]

#: Sidebar nav label → text that proves the page actually rendered.
#: Dashboard has no fixed title (time-based greeting), so None asserts the
#: greeting heading exists instead.
PAGES: list[tuple[str, str | None]] = [
    ("Dashboard", None),
    ("My Documents", "My Documents"),
    ("Chat", "Chat with your document"),
    ("Summaries", "Summaries"),
    ("Quizzes", "Quizzes"),
    ("Study Mode", "Study Mode"),
    ("Settings", "Settings"),
]

#: 1 px tolerance for scrollbar rounding.
OVERFLOW_TOLERANCE = 1


def _overflow(page) -> int:
    """Horizontal overflow in px (0 = everything fits the viewport)."""
    return int(
        page.evaluate(
            """Math.max(
                document.documentElement.scrollWidth - document.documentElement.clientWidth,
                document.body.scrollWidth - document.body.clientWidth
            )"""
        )
    )


def _assert_fits(page, width: int, where: str) -> None:
    overflow = _overflow(page)
    assert overflow <= OVERFLOW_TOLERANCE, (
        f"{where} overflows at {width}px by {overflow}px (scrollWidth > clientWidth — NFR-6/§11.4)"
    )


def _goto_page(page, label: str) -> None:
    """Open the sidebar if needed (mobile hides it) and click a nav item."""
    sidebar = page.locator('[data-testid="stSidebar"]')
    if not sidebar.is_visible():
        page.locator('button[aria-label*="sidebar" i]').first.click()
        page.wait_for_timeout(800)
    sidebar.get_by_text(label, exact=True).first.click()
    page.wait_for_timeout(1800)  # trigger the rerun and let the page render
    # Below 640px the open sidebar is an overlay; close it so the check below
    # measures the page itself (the overlay fits by construction).
    if page.viewport_size and page.viewport_size["width"] < 768 and sidebar.is_visible():
        page.locator('button[aria-label*="sidebar" i]').first.click()
        page.wait_for_timeout(600)


def _main_text(page) -> str:
    """Text of the main content region (sidebar excluded)."""
    for selector in ('[data-testid="stMain"]', "main"):
        region = page.locator(selector)
        if region.count():
            return region.first.inner_text()
    return page.locator("body").inner_text()  # pragma: no cover - Streamlit DOM changed


def _assert_marker(page, marker: str | None, timeout: float = 20.0) -> None:
    """Wait for the page marker (Streamlit renders over its WebSocket, not on
    navigation — a fixed sleep races slower pages like Chat)."""
    deadline = time.monotonic() + timeout
    seen = ""
    while True:
        if marker is None:
            if page.locator("h1.ph-page-title").count() >= 1:
                return
        else:
            seen = _main_text(page)
            if marker in seen:
                return
        if time.monotonic() >= deadline:
            break
        page.wait_for_timeout(400)
    raise AssertionError(
        f"{marker!r} did not render in the main region within {timeout}s "
        f"(main text: {seen[:300]!r})"
    )


def test_pages_fit_reference_viewports(app_server) -> None:
    """Every page fits 360×800, 768×1024 and 1440×900 (PRD §11.4, NFR-6)."""
    from playwright.sync_api import sync_playwright

    base_url, _db_path, server_log = app_server
    email = f"resp{uuid.uuid4().hex[:8]}@test.com"

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for index, (width, height) in enumerate(VIEWPORTS):
                context = browser.new_context(viewport={"width": width, "height": height})
                page = context.new_page()
                page.set_default_timeout(90_000)
                try:
                    _drive_viewport(page, base_url, email, index, width, height, server_log)
                finally:
                    context.close()
        finally:
            browser.close()


def _drive_viewport(
    page, base_url: str, email: str, index: int, width: int, height: int, server_log: list[str]
) -> None:
    """Landing fit → authenticate → every app page fits → marker rendered."""
    console: list[str] = []
    page.on("console", lambda m: console.append(f"[{m.type}] {m.text}"))
    page.on("pageerror", lambda e: console.append(f"[pageerror] {e}"))
    try:
        _walk_pages(page, base_url, email, index, width)
    except Exception:
        # Browser state explains most E2E failures (a server traceback lands
        # in server_log).
        print(f"\n--- E2E diagnostics at {width}x{height} ---")
        try:
            body = page.locator("body").inner_text()[:1000].replace("\n", " | ")
            print("BODY:", body)
        except Exception as exc:  # noqa: BLE001 - page may be gone
            print("BODY unavailable:", exc)
        print("CONSOLE:", [c for c in console if "error" in c.lower()][:8])
        print("SERVER LOG TAIL:", server_log[-20:])
        raise


def _walk_pages(page, base_url: str, email: str, index: int, width: int) -> None:
    # ---- Landing page fits ----------------------------------------------
    page.goto(base_url, wait_until="domcontentloaded")
    page.locator("div.ph-hero").wait_for()
    settle(page)
    _assert_fits(page, width, "landing page")

    # ---- Authenticate (register once, then log in) ------------------------
    if index == 0:
        submit_form(page, [email, PASSWORD, PASSWORD], "Create account", tab="Register")
    else:
        submit_form(page, [email, PASSWORD], "Log in")
    page.get_by_role("button", name="Logout").wait_for()
    settle(page)
    _assert_fits(page, width, "dashboard")

    # ---- Every app page ---------------------------------------------------
    for nav_label, marker in PAGES:
        _goto_page(page, nav_label)
        _assert_marker(page, marker)
        _assert_fits(page, width, f"page {nav_label!r} ({width}px)")
