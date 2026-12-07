"""Shared fixtures for the browser E2E suite (PRD §18.6, §10.1, §11.4).

One Streamlit server on a throwaway SQLite database is booted for the whole
``RUN_E2E=1`` session and shared by every E2E module. Nothing here runs in the
default suite: each test module carries its own ``skipif(RUN_E2E != "1")``
marker, so the fixture is never requested.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading

import pytest

from tests.e2e.helpers import BASE_URL, PORT, PROJECT_ROOT, wait_ready


@pytest.fixture(scope="session")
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
        wait_ready(BASE_URL)
        yield BASE_URL, db_path, log_lines
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:  # pragma: no cover - defensive
            server.kill()
        reader.join(timeout=5)
