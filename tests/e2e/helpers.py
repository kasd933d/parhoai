"""Shared helpers for the browser E2E suite (PRD §10.1, §11.4).

Both E2E modules drive the single server started by the ``app_server`` fixture
in ``conftest.py``. The form/waiting helpers encode the Streamlit timing
quirks discovered while building the persistent-login test — a startup rerun
can wipe freshly typed values, and component iframes need a full run to
execute (docs/DEVELOPMENT_PROGRESS.md bugs #17–#18).
"""

from __future__ import annotations

import os
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PORT = int(os.environ.get("E2E_PORT", "8613"))
BASE_URL = f"http://127.0.0.1:{PORT}"
PASSWORD = "Study2026"


def wait_ready(base_url: str = BASE_URL, timeout: float = 90.0) -> None:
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


def settle(page, ms: int = 2000) -> None:
    """Let Streamlit's startup rerun (cookie-component delivery) finish.

    Filling a form while that rerun is in flight loses the typed values: the
    frontend re-renders the widgets from the then-empty state and the submit
    arrives with blank fields ("Email is required").
    """
    page.wait_for_timeout(ms)


def submit_form(page, values: list[str], submit_label: str, tab: str | None = None) -> None:
    """Fill a landing-page form, verify the values stuck, then submit."""
    if tab is not None:
        page.get_by_role("tab", name=tab).click()
        settle(page, 800)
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
