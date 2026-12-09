# Development Progress — ParhoAI

**Last updated:** 9 Dec 2026 · **Current phase:** Phase 11 (owner-gated live verification) — 246 offline tests green, coverage 78.96%, ruff + format + mypy (74 files) clean; **live suite 6/6** with real AI (Grok `grok-4.7` generation + Gemini embeddings, D31); V10 real-embedding run done (`MIN_SIMILARITY` tuned 0.35 → 0.55, D32); **V5 Roman-Urdu eval done (G5 PASS)**; **§18.5 live sweep done** (browser: auth/upload/chat/summaries/quiz ×3/study/settings/delete-account cascade; edge cases incl. 150-page ingest + 151-page and 10 MB rejections — bugs #30 and #31 found and fixed live); remaining owner-gated: deploy, screenshots/video, hosted Postgres

## 1. Milestones

Numbering follows PRD §22 exactly.

| # | Milestone | Status | Evidence |
|---|---|---|---|
| M0 | Project foundation (skeleton, config, DB, migrations) | ✅ Done | `app/core/*`, `app/db/*`, `migrations/`, `scripts/init_db.py`, config+DB tests pass; `streamlit run` works |
| M1 | Authentication | ✅ Built | `services/auth_service.py`, `core/security.py`, `ui/auth_view.py`; register/login/logout verified in UI (29 Nov) + AppTest (2 Dec) |
| M2 | PDF ingestion | ✅ Built | `app/pdf/*`, `services/document_service.py`, `pages/2_Documents.py`; fixture extraction tests + real upload verified in UI |
| M3 | AI layer + embeddings | ✅ Done (live-verified) | `app/ai/*`, `services/rate_limit_service.py`; live suite 6/6 with real Gemini embeddings + Grok `grok-4.7` (D31) |
| M4 | Grounded chat (RAG + citations) | ✅ Done (live-verified) | `services/chat_service.py`, `ai/prompts/chat.py`, `ai/rag/citations.py`, `pages/3_Chat.py`, `tests/integration/test_rag_flow.py` — grounded + follow-up + not-found §17 row swept live 8 Dec |
| M5 | Summarizer (5 modes + cache) | ✅ Done (live-verified) | `services/summary_service.py`, `pages/4_Summaries.py`, `tests/integration/test_summary_flow.py` — all 5 modes produced live (§18.5, 8 Dec) |
| M6 | Quiz generator | ✅ Built | `services/quiz_service.py`, `pages/5_Quizzes.py`, `tests/integration/test_quiz_flow.py`, `tests/unit/test_quiz_validation.py` |
| M7 | Explanation mode + Study Mode | ✅ Built | `services/study_service.py`, `services/explain_service.py`, `pages/6_Study_Mode.py`, `tests/unit/test_mastery.py` |
| M8 | Dashboard, Settings, UI polish | ✅ Done | 24 AppTest cases (`tests/ui/test_pages.py`) cover the auth gate, all 7 pages, sidebar and validation paths; manual browser sweep passed 29 Nov; **9 screenshots captured 4 Dec 2026** (offline set; 4 AI-content shots pending key) |
| M9 | Hardening & deployment | 🔄 In progress | CI workflow (`.github/workflows/ci.yml`: ruff + `ruff format --check` + mypy + pytest `-m "not live"` + `--cov-fail-under=70` + `pip-audit` + gitleaks) ✅; `pip-audit` → no known vulnerabilities ✅; coverage **77 %** ✅; live-test suite `tests/live/` ✅ (6 gated tests incl. §18.4.4 prompt-injection); manual secret scan clean ✅; **§16/§17 error-path audit + 15-test fault-injection suite ✅; §18.5 manual QA — offline subset ✅ (3 Dec 2026, see §4); Postgres run-through ✅ (3 Dec 2026, PostgreSQL 17.12, 46/46 checks — see §4); V10 retrieval-eval harness ✅ (`scripts/eval_retrieval.py`, offline baseline recall@5 = 1.00, see §4); `ruff format` repo-wide + `mypy` (basic) clean — 0 errors/63 files ✅ (4 Dec 2026); §12.3 layering audit — pages/ui no longer import `app.db` ✅ (4 Dec 2026); `tests/security/` folder (§19) ✅; 9 screenshots captured ✅ (4 Dec 2026); **V10 real-embedding run ✅ (8 Dec, D32); §18.5 live AI rows ✅ (8–9 Dec 2026, browser sweep — see §4); live suite 6/6 ✅**. **Still to do:** 4 AI-content screenshots (browser tool needs a visible desktop window — text evidence recorded instead), deploy, demo video** |
| M10 | [Stretch] BM25/MMR/persistent login/streaming | ✅ Built (5 Dec 2026) | Part 1 `app/ai/rag/ranking.py` (MMR + BM25 RRF fusion) + `tests/unit/test_ranking.py` (15) · Part 2 `StreamingLLMProvider` + `chat_service.ask_stream()` + `st.write_stream` + `tests/integration/test_chat_streaming.py` (13) · Part 3 persistent login (`sessions` table, `session_service`, `app/ui/cookies.py`, migration `0002_sessions`) + `tests/unit/test_session_service.py` (12) + 5 UI tests + **real-browser E2E** `tests/e2e/test_persistent_login.py` (RUN_E2E=1, Playwright) |

## 2. Decisions

See [DECISIONS.md](DECISIONS.md) for the full log (D1–D32). Summary:

- D1: Project root = `E:\AI Study Assistant` (no nesting).
- D2: Python 3.13.7 (satisfies PRD's 3.11+).
- D3: Dropped `tenacity` pin (google-genai 3.6.1 requires `<9.2.0`); retry lives in `app/ai/retry.py`.
- D4: Models = `gemini-3.6-flash` + `gemini-embedding-001` (768), configured via env only.
- D5: DB bootstrap = `scripts/init_db.py` + Alembic `0001_initial` wrapping model metadata.
- D6: Sidebar = `st.navigation(position="sidebar")` for the PRD §11.2 page links, plus custom
  footer content (brand, active-document selector, user email, logout) from `app/ui/sidebar.py`.
  The nav object is built before the auth gate (not run) so the landing page shows no app menu.
- D7: API keys are `SecretStr` (SEC-2); only providers call `.get_secret_value()`.
- D8: Scanned-vs-empty = image XObject count in the extractor + threshold logic in
  `validate_text_presence`.
- D9: Dev DB = `./parhoai.db` at the project root (PRD §20), git-ignored.
- D10: `reset_provider_cache()` captures the original `lru_cache` wrappers at import time.
- D11: `sqlite:///:memory:` engines get `StaticPool` (AppTest runs scripts on new threads).
- D12: `tests/conftest.py` forces Streamlit's v2 navigation for AppTest (see bug #12).
- D13: Milestone numbering follows PRD §22 exactly.
- D14: Live AI tests = `tests/live/` + `live` marker + `RUN_LIVE=1`; CI runs `-m "not live"`.
- D15: Postgres verified with checksum-verified EDB portable binaries (temp dir, torn down).
- D16: Eval harness = `--mode real` (authoritative) + offline hashed-BOW mode for CI; offline
  scores are not comparable to embeddings.
- D17: Eval test imports the script via `importlib` (standalone `scripts/` file stays canonical).
- D18: `ruff format` repo-wide + CI format gate (PRD §18.1 formatter).
- D19: Screenshots via headless Chromium/Playwright (desktop window never visible for the
  built-in capture).
- D20: `mypy` (basic) in CI, errors fixed for real — found and fixed a `None < 0` TypeError
  in `quiz_service.submit`.
- D21: BM25 hybrid = `rank_bm25==0.2.2` + RRF (k=60), lazy import with cosine fallback.
- D22: retrieval defaults — MMR on (λ=0.7), hybrid **off** (offline recall@5 = 1.00 with and
  without it; flip after the real-mode eval), candidate pool 30.
- D23: min-score gate runs **before** fusion/MMR (FR-CHAT-4 preserved); fusion reorders only.
- D24: streaming via a separate `StreamingLLMProvider` protocol; eager prep in `ask_stream()`,
  persistence only after a complete citation-valid answer (FR-CHAT-8).
- D25: cookie component = `extra-streamlit-components==0.1.81` (maintained, verified in a real
  browser — VERIFICATION_LOG V8b); fallback = session-only login.
- D26: UI tests assert post-rerun state (AppTest `st.chat_input` is one-shot; `st.write_stream`
  propagates exceptions).
- D27: one `CookieManager` per run + **deferred** cookie set/delete (a component iframe cannot
  race an immediate `st.rerun()` — it unmounts before its JS runs).
- D28: `sessions` table with opaque `secrets.token_urlsafe(32)` token, SHA-256 hash at rest,
  7-day `session_ttl_days`; migration `0002_sessions` idempotent via `create_all`.
- D29: NFR-7 module splits (7 Dec 2026) — `chat_service`/`quiz_service`/`db/models` broken into
  `chat_session` + `chat_generation`, `quiz_validation` + `quiz_attempts`, `models_base` +
  `models_content`; public names re-exported via `__all__`, monkeypatch seams untouched.
- D30: audit fixes (7 Dec 2026) — NFR-4 disclosure copy + tests, §11.4 mobile card list
  (CSS media query), E2E shared session-scoped server with polled markers + responsive
  viewport test matrix.

## 3. Bug fixes

### During initial build (Phases 4–6)
- `chat_service`: `.text` → `.content` (2×), removed stale `SourceCitationAdapter` import.
- `quiz_service`: removed placeholder `attempt_id` hack; removed duplicated `topic_breakdown`.
- `Dashboard`: removed overlay CSS hack and `__import__` for UUID.
- `Documents`: `__import__("uuid")` → module-level `import uuid`.
- `Quizzes`/`Study_Mode`: `datetime.utcnow()` → `datetime.now(timezone.utc)`; document
  lookup by id in history tab; difficulty `__import__` hack → config constant.
- `retriever`: fixed broken `InMemoryVectorStore`/`_vec_for` helpers.

### Static review pass (pre-test, 24–26 Nov 2026) — found by reading tests vs code
1. **Lint**: 64 ruff errors → 0 (unused imports/vars, import order, blind `Exception` assert).
2. **Quiz isolation test bug**: `test_foreign_attempt_detail_not_found` generated a quiz on
   another user's document → `other` now owns its own document in the test.
3. **Scanned vs empty PDF**: image-only PDFs raised `EmptyPdfError`, but PRD §17 requires
   `ScannedPdfError` → extractor now counts image XObjects per page; `validate_text_presence`
   distinguishes "no text at all + images = scanned" from "no text, no images = empty".
4. **Auth throttle never persisted**: `session_scope` rolls back on exception, so
   `record_failure` was lost before `InvalidCredentialsError` was raised → commit before raise.
5. **Chunker oversize**: overlap prepended after packing to full size → chunks exceeded
   `CHUNK_SIZE`; now packs to `size - overlap - 1` so every chunk ≤ 1000 chars.
6. **Overlap not a true substring**: `.strip()` on the merged chunk broke the overlap
   contract → concatenate without stripping.
7. **Citation regex**: could not parse `[p.9, p.11]` lists → extended pattern + `p.N`
   prefix stripping (verified with a standalone script: all 5 PRD cases pass).
8. **Secrets in repr**: API keys were plain `str` → visible in `repr()`/`model_dump()`
   (SEC-2 test) → `SecretStr` + `.get_secret_value()` unwrap in providers.
9. **`normalize_whitespace`**: kept `\n` between wrapped lines → joins visual line-wraps
   into spaces, preserves blank-line paragraph breaks.
10. **README**: DB path corrected to `./parhoai.db` (PRD §20 example).

### Smoke-test pass (29 Nov 2026) — found by running the app
11. **No navigation for logged-in users**: `st.navigation(position="hidden")` hid Streamlit's menu
    while the custom sidebar only rendered the footer (brand/doc selector/email/logout), so after
    login there was no way to reach any page. PRD §11.2 requires Dashboard · My Documents · Chat ·
    Summaries · Quizzes · Study Mode · Settings in the sidebar. Fix: `position="sidebar"` so the
    nav links render alongside the custom sidebar content, and build `st.navigation` *before* the
    auth gate (without running it) so Streamlit's auto page menu is replaced on the landing page
    too; the landing then hides the sidebar with CSS so logged-out visitors see no app chrome.

### AppTest run 2+ executed the wrong script (2 Dec 2026) — root cause found by source-reading Streamlit

12. **AppTest bypassed `app/main.py` from its second run on**: every `at.run()` after the first
    executed `app/pages/1_Dashboard.py` directly, so the auth gate fired (`Please log in to
    continue.`) and the register form never processed — while the real browser worked fine.
    *Diagnosis* (file-trace + reading `.venv/.../streamlit`): `PagesManager.__init__` sees the
    legacy `app/pages/` folder next to the main script and sets `uses_pages_directory=True`;
    `ScriptRunner` then runs `_mpa_v1()` **instead of** `main.py`. `st.navigation()` disables that
    detection permanently for a live session (`commands/navigation.py` line 399 — why the browser
    self-heals after its first run), but `AppTest.run()` resets the flag to `None` **before every
    run** (`testing/v1/app_test.py` line 666), re-detecting `app/pages/` each time and resolving
    the page hash `st.navigation()` had set (Dashboard) → executed the page file directly.
    *Side-finding:* `time.strftime('%f')` is invalid (only `datetime.strftime` supports `%f`) —
    the first trace version silently failed, which is why the trace file looked empty.
    *Fix (D12):* `tests/conftest.py` wraps `PagesManager.__init__` to force
    `uses_pages_directory = False`, i.e. exactly the state the real server settles in. Renaming
    `app/pages/` was rejected — PRD §19 mandates that path.

### M9 error-path audit (2–3 Dec 2026) — found by writing the §16/§17 fault-injection tests

13. **Retry wrapper re-wrapped already-mapped errors, and the §17 "DB failure" row had no
    exception behind it**: `call_with_retry` caught and retried `ParhoError`s that were already
    user-facing (e.g. `ProviderNotConfiguredError` would burn 3 attempts before surfacing), and
    `EmptyAIResponseError` never got PRD §13.10's "auto-retry once". Meanwhile `session_scope`
    let raw `SQLAlchemyError` escape, so a DB failure surfaced as the §17 catch-all
    "Unexpected error (ref: …)" instead of the required
    **"Something went wrong saving your data. Please try again."** Fixes: `app/ai/retry.py`
    (ParhoError passthrough + one empty-response retry), `app/core/errors.py`
    (`DatabaseError(ParhoError)` with the verbatim message), `app/db/engine.py`
    (convert `SQLAlchemyError` → `DatabaseError`, rollback + `log.error(..., exc_info=True)`).
    Covered by the new `tests/integration/test_error_paths.py` (15 tests).
14. **Empty assistant bubble on a failed chat ask** (found by §18.5 browser QA on 3 Dec 2026):
    `3_Chat.py` opened the `st.chat_message("assistant")` container *before* calling `ask()`,
    so any AI failure (no key, timeout, quota) left an empty assistant bubble above the error
    alert. Fix: the bubble opens only after a successful `ask()`; failures `return` after
    `st.error`. Regression test: `tests/ui/test_pages.py::test_chat_failed_ask_shows_error_without_empty_bubble`
    — verified **failing** on the old code (stash check) and passing with the fix.

### M9 mypy (basic) + §12.3 layering pass (4 Dec 2026)

15. **`quiz_service.submit` crashed on a non-numeric answer value** (found by mypy, D20):
    when `int(raw)` raised, `selected` became `None` and the bounds check then evaluated
    `None < 0` → `TypeError`, failing the whole submission instead of scoring the question as
    unanswered. Fix: parse into a separate variable and guard `parsed is not None` first.
    Regression test: `test_submit_tolerates_malformed_answer_values` (string + out-of-range
    answers → scored 0, persisted as unanswered).
16. **Layering violations (PRD §12.3 rule 1)**: `1_Dashboard`, `5_Quizzes`, `6_Study_Mode` and
    `7_Settings` opened `session_scope()` and called repositories directly, and
    `ui/sidebar.py` / `state.get_default_style` did the same. Fixes: new service functions
    (`quiz_service.stats`/`history_rows`, `study_service.get_topic`,
    `document_service.count_documents`/`delete_all_documents`,
    `auth_service.get_preferences`/`save_preferences`) and all pages/ui now go through
    services only. Verified: `grep 'from app.db' app/pages app/ui` → no matches; services
    import no Streamlit; AI SDKs only in `ai/providers/*`; `core/` imports nothing above it.

### M10 stretch build (5 Dec 2026) — found by running the real browser E2E

17. **Form values vanished on submit (E2E)**: Playwright filled the register form and the
    submit arrived with blank fields → §17 "Email is required." Root cause: the cookie
    component's value delivery triggers a startup rerun while the fill is in flight, and
    Streamlit re-renders widgets from the then-empty state. Fix: `_settle()` waits for that
    rerun and `_submit_form()` verifies the values stuck (retry ×3) before clicking.
18. **Cookie never appeared after login (E2E)**: `manager.set(...)` followed by the login
    page's immediate `st.rerun()` unmounts the component iframe before its JS executes —
    observed zero `parhoai_session` in Playwright with the server log showing
    "persistent session created". Fix: deferred writes — login/logout *queue* the
    set/delete in `session_state`, `cookies.apply_pending()` (first line of `main()`) runs
    it on the next, race-free run (decision D27).
19. **`StreamlitDuplicateElementKey`**: two `CookieManager(key=...)` constructions in one
    script run crash the page. Fix: module-level manager reset by `cookies.begin_run()`
    first in `main()` (the entry script re-executes on every rerun). `ScriptRunContext`
    identity was rejected as a per-run token — verified in Streamlit's source that it is
    created once per script thread, not per run.
20. **Post-logout "session expired" notice**: after logout the cookie component's cached
    read can still report the deleted token on the next run, which would show the PRD §16
    notice right after a deliberate logout. Fix: `cookies.cleared_this_run()` suppresses it
    and `REJECTED_COOKIE_KEY` shows it at most once per dead token.
21. **mypy `rowcount`**: `sessions.delete_expired` used `int(result.rowcount or 0)` on a
    `Result` — same fix as `chat.clear_messages`: `cast("CursorResult[Any]", …)` (D20
    pattern, no suppression).
22. **Naive vs aware timestamps in SQLite**: `expires_at > now` compares naive-UTC stored
    values against `datetime.now(UTC)`; kept the SQL-side comparison (same as
    `users.count_recent_failures`) so SQLite and Postgres behave identically — asserted by
    the unit tests.

### Verification without the venv (system Python)
- `python -m compileall app tests scripts migrations` → exit 0.
- `ruff check app tests scripts migrations` → All checks passed.
- Real chunker code executed with stubbed settings → all 9 PRD chunker assertions pass.
- Citation regex executed standalone → all 5 cases pass.

### Final PRD compliance-gap audit (7 Dec 2026) — found by re-reading PRD §10/§11/NFRs vs code

23. **NFR-4 disclosure missing in-product**: the README now disclosed AI processing, but the
    PRD wants users told where AI is used. Fix: disclosure caption on the landing page and the
    upload screen + `test_landing_discloses_ai_processing` / `test_upload_screen_discloses_ai_processing`.
24. **§11.4 tables on mobile**: Quizzes history rendered a `st.dataframe` table, which §11.4
    says to replace with a card list on mobile. Fix: `.ph-mobile-cards` HTML list (escaped,
    SEC-8) shown ≤639 px via CSS media query that hides the table + `test_quiz_history_renders_mobile_card_list`.
25. **NFR-7 module sizes exceeded ~300 lines**: `chat_service` 467, `quiz_service` 457,
    `db/models` 346. Fix (D29): split into `chat_session`/`chat_generation`,
    `quiz_validation`/`quiz_attempts`, `models_base`/`models_content` — public names
    re-exported so every `chat_service.*`/`quiz_service.*` caller and the only direct
    from-import (`test_quiz_validation`) keep working, and the `get_llm`/`get_embedder`/
    `retrieve` monkeypatch seams stayed in the original modules (zero test changes).
    Largest app module afterwards: 298 lines.
26. **E2E marker assertions raced the first paint**: Streamlit renders over WebSocket, so a
    fresh-page assertion could run before the marker existed. Fix: `_assert_marker` polls up
    to 20 s; both E2E files now share one session-scoped server (`tests/e2e/conftest.py` +
    `helpers.py`).
27. **PowerShell file rewrite corrupted UTF-8**: `Get-Content -Raw` + `-replace` +
    `Set-Content` wrote a BOM and turned `→` into mojibake in `test_persistent_login.py`.
    Fix: restored with `git checkout --`, redone with the edit tool only — **never rewrite
    source files through PowerShell text cmdlets** (lesson recorded for all later edits).

### Live-verification pass (8–9 Dec 2026) — found by running the live suite + §18.5 sweep against real providers

28. **Not-found template persisted as a *found* answer (FR-CHAT-4 contract break)**: when
    retrieval passed the gate but the LLM answered `NOT_FOUND`, `_generate_grounded` returned
    the template while `ask()` still saved the turn with `found=True` **and attached sources**
    (the streaming path already handled this case). Caught by
    `test_out_of_document_question_hits_not_found_gate` with real embeddings. Fix:
    `chat_service.ask()` now detects the template, persists `found=False` with no sources and
    returns `ChatAnswer(found=False)` — regression test
    `test_llm_not_found_token_marks_answer_not_found`.
29. **Test conftest force-pinned `LLM_PROVIDER=gemini` over `.env`**: `os.environ.setdefault`
    in `tests/conftest.py` set the provider in the *process* environment, which outranks the
    `.env` file in pydantic-settings — so live tests called Google's endpoint with
    `grok-4.7` (404) after the provider switch (D31). Fix: removed the pin; config's own
    `gemini` default still covers CI-without-`.env`, and a real `.env` now flows through.
30. **Quiz attempt view crashed before any answer was selected (§18.5 sweep, 8 Dec)**:
    `st.radio(..., index=-1)` (the "no selection yet" idiom) raises
    `StreamlitValueOutOfRangeError` on Streamlit 1.67 — the attempt view rendered an error
    screen the moment a quiz opened. Missed by tests because the quiz UI tests only asserted
    the Generate button label, never the attempt view. Fix: `index=None` (1.67's clearable
    radio) in `app/pages/5_Quizzes.py` — regression test
    `test_quiz_attempt_view_renders_with_no_answers_selected` (attempt view with an empty
    answers dict must come up clean).
31. **Multi-batch document ingest failed on the embedding rate limit (§18.5, 9 Dec)**:
    Google's free tier allows **100 embed-content requests/minute counted per text**, so a
    150-page doc (3×40-text batches) deterministically hit 429 at batch 3. Google states the
    wait window in the error **body** ("Please retry in 47.87s"), not a `Retry-After`
    header; `retry._classify` only read the header, so `call_with_retry` surfaced
    "AI service is busy" instead of waiting — every large upload failed. Fix:
    parse `retry in Ns` from the body as `retry_after`, honour it up to
    `MAX_RETRY_AFTER_SECONDS` (60 s; the old 8 s backoff cap would retry inside the same
    exhausted window), and classify any body-supplied short delay as a rate limit rather
    than a daily quota — regression tests
    `test_429_body_retry_delay_is_honoured_then_succeeds` +
    `test_429_body_retry_delay_is_capped_at_provider_max`.

## 4. Test summary

**Commands actually run (2 Dec 2026, Python 3.13.7, `.venv`):**

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest tests/ -q` | **155 passed, 4 skipped** (live) in 64.60s |
| `.\.venv\Scripts\python.exe -m pytest -m "not live" -q` | **155 passed, 4 deselected** — the exact CI command |
| `.\.venv\Scripts\python.exe -m pytest -m "not live" --cov=app --cov-fail-under=70` | **155 passed**, total coverage **74.40 %** (CI gate 70 %, exit 0) |
| `.\.venv\Scripts\python.exe -m ruff check app tests scripts migrations` | **All checks passed** (exit 0) |
| `.\.venv\Scripts\python.exe -m pip_audit` | **No known vulnerabilities found** (exit 0) |
| `RUN_LIVE=1 pytest tests/live` (no key) | 1 module skip: `RUN_LIVE=1 but no AI key configured` — gating verified |
| `pytest tests/live` (default) | 4 skips: `live AI test — set RUN_LIVE=1 to enable` |
| `.\.venv\Scripts\python.exe scripts/init_db.py` | `OK: database tables created.` (exit 0) |
| `.\.venv\Scripts\python.exe -m compileall app tests scripts migrations` | exit 0 |

**M9 hardening run (3 Dec 2026, after error-path audit + §18.5 QA fixes):**

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest tests/ -q -m "not live" --cov=app --cov-fail-under=70` | **173 passed, 4 deselected**, total coverage **76.30 %** (CI gate 70 %, exit 0) |
| `.\.venv\Scripts\python.exe -m ruff check app tests scripts migrations` | **All checks passed** (exit 0) |
| `.\.venv\Scripts\python.exe -m pytest tests/unit/test_auth_service.py -q` | **12 passed** (incl. new account-cascade test) |
| `DATABASE_URL=postgresql+psycopg://… .\.venv\Scripts\python.exe scripts/pg_smoke.py` | **46/46 checks passed** (PostgreSQL 17.12: `0001_initial` + full round-trip + cascade), exit 0 — idempotent re-run also 46/46 |
| `.\.venv\Scripts\python.exe -m ruff check scripts/pg_smoke.py` | **All checks passed** (exit 0) |

**V10 retrieval-eval run (4 Dec 2026, offline mode):**

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe scripts/eval_retrieval.py --mode offline` | **PASS, exit 0** — recall@5 **1.00** at chunk sizes 500/1000/1500; out-of-doc below gate 0.95 at 0.45; best offline config 1000/0.45 (real-embedding run pending key) |
| `.\.venv\Scripts\python.exe scripts/eval_retrieval.py --mode auto --json …` | auto-fallback to offline (no key), valid JSON written, exit 0 |
| `.\.venv\Scripts\python.exe -m pytest tests/unit/test_eval_retrieval.py -q` | **12 passed** |
| `.\.venv\Scripts\python.exe -m pytest tests/ -q -m "not live" --cov=app --cov-fail-under=70` | **185 passed, 4 skipped (live)**, total coverage **77 %** (CI gate 70 %, exit 0) |
| `.\.venv\Scripts\python.exe -m ruff check app tests scripts migrations` | **All checks passed** (exit 0) |

**M9 layering + static-analysis hardening run (4 Dec 2026):**

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest tests/ -q -m "not live" --cov=app --cov-fail-under=70` | **186 passed, 6 deselected (live)**, total coverage **76.81 %** (CI gate 70 %, exit 0) |
| `.\.venv\Scripts\python.exe -m mypy app --ignore-missing-imports` | **Success: no issues found in 63 source files** (baseline was 49 errors in 13 files) |
| `.\.venv\Scripts\python.exe -m ruff check app tests scripts migrations` | **All checks passed** (exit 0) |
| `.\.venv\Scripts\python.exe -m ruff format --check app tests scripts migrations` | **95 files already formatted** (exit 0; `ruff format` had reformatted 46) |
| `.\.venv\Scripts\python.exe scripts/capture_screenshots.py` | **9 PNGs captured** (exit 0) — headless Chromium against `localhost:8599` |
| `grep "from app.db" app/pages app/ui` (layering audit, PRD §12.3) | **no matches** (pages/UI import services only) |

*Note:* one full-suite run on 4 Dec reported a single flaky `ERROR` in
`tests/ui/test_pages.py::test_page_renders_when_logged_in[5_Quizzes.py]` (fixture-level,
not an assertion); it passed in isolation, in the UI-only run, and in the next full run
(186/186). Full pytest output is now captured to a log file so a recurrence can be
diagnosed immediately.

**M10 stretch run (5 Dec 2026 — all three parts: retrieval, streaming, persistent login):**

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest tests/ -q -m "not live" --cov=app --cov-fail-under=70` | **233 passed, 1 skipped (E2E), 6 deselected (live)**, total coverage **78.17 %** (CI gate 70 %, exit 0) |
| `RUN_E2E=1 .\.venv\Scripts\python.exe -m pytest tests/e2e -q` | **1 passed in 96.45 s** — real Chromium: register → cookie + `sessions` row → reload stays logged in → logout clears both → reload logged out → login persists again |
| `.\.venv\Scripts\python.exe -m pytest tests/unit/test_session_service.py -q` | **12 passed** (token entropy, hash-only storage, tamper/expiry/revocation, cascade) |
| `.\.venv\Scripts\python.exe -m pytest tests/ui/test_pages.py -q -k "persistent or cookie or logout or restore or register_form or login_form"` | **8 passed** (session rows, cookie restore, §16 expired notice, logout revocation) |
| `.\.venv\Scripts\python.exe -m mypy app --ignore-missing-imports` | **Success: no issues found in 67 source files** |
| `.\.venv\Scripts\python.exe -m ruff check app tests scripts` + `ruff format` | **All checks passed** (2 files reformatted) |
| `.\.venv\Scripts\python.exe -m pip_audit -r requirements.txt` | **No known vulnerabilities found** (incl. `extra-streamlit-components`) |
| `.\.venv\Scripts\python.exe -m alembic upgrade head` | `0001_initial → 0002_sessions` applied to `./parhoai.db`; `sessions` table + `alembic_version=0002_sessions` verified via PRAGMA |
| `.\.venv\Scripts\python.exe scripts/eval_retrieval.py --mode offline` (+ `--hybrid`) | recall@5 **1.00 both ways** — basis for keeping `RETRIEVAL_HYBRID=false` by default (D22) |

**Final PRD compliance audit run (7 Dec 2026 — after NFR-4/§11.4 fixes and NFR-7 splits):**

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest tests/ -q -m "not live" --cov=app --cov-fail-under=70` | **236 passed, 2 skipped (E2E), 6 deselected (live)**, total coverage **78.63 %** (CI gate 70 %, exit 0) |
| `RUN_E2E=1 .\.venv\Scripts\python.exe -m pytest tests/e2e -q` | **2 passed in 250.92 s** — persistent login + §11.4 responsive matrix (360/768/1440 px × 7 pages), one shared server |
| `.\.venv\Scripts\python.exe -m mypy app --ignore-missing-imports` | **Success: no issues found in 73 source files** (67 pre-split + 6 new modules) |
| `.\.venv\Scripts\python.exe -m ruff check app tests scripts` + `ruff format` | **All checks passed** (112 files formatted, 0 remaining) |
| module line-count sweep (`ReadAllLines` over `app/**.py`) | every module ≤ ~300 lines (NFR-7): largest = `document_service.py` **298**, then `5_Quizzes.py` 296, `summary_service.py` 276, `chat_service.py` 276 |
| import smoke (`chat_service.__all__`, `quiz_service.__all__`, `Base.metadata`) | re-exports intact; **16 tables** registered; `from app.services.quiz_service import QuestionIn, shuffle_question, validate_quiz_json` works |

**Live-verification run (8 Dec 2026 — owner key in `.env`, Grok generation + Gemini embeddings, D31):**

| Command | Result |
|---|---|
| masked preflight (`get_llm().generate`) | **PASS** — `provider: grok`, `model: grok-4.7`, reply `OK` (xAI base `https://api.x.ai/v1` verified via `GET /v1/models`, 12 models listed) |
| `RUN_LIVE=1 pytest tests/live -q -m live` | **6 passed in 362.81 s** — grounded citations, not-found gate (real embeddings @ 0.55), Roman Urdu script check, quiz JSON validity ≥90 % over 10 generations, both §18.4.4 injection tests |
| `scripts/eval_retrieval.py --mode real --json …` | **PASS, exit 0** — recall@5 **1.00** at all chunk sizes; out-of-doc below gate **0.95** at 0.55 (0.00 at old 0.35); best config `1000/0.55` |
| `scripts/eval_retrieval.py --mode real --hybrid --json …` | **PASS, exit 0** — identical numbers (D22 hybrid default unchanged) |
| gate-clearance probe (real embeddings) | in-doc 20/20 ≥ 0.55 (min 0.639); out-of-doc 0/20 < 0.35, 19/20 < 0.55 |
| `pytest -m "not live" --cov=app` | **243 passed, 2 skipped (E2E), 6 deselected (live)**, total coverage **78.29 %** (CI gate 70 %) |
| `mypy app --ignore-missing-imports` | **Success: no issues found in 74 source files** |
| `ruff check` + `ruff format --check` (app/tests/scripts) | **All checks passed / 114 files already formatted** |

**Final gates (9 Dec 2026 — after bug #30/#31 fixes + V5/§18.5 docs):**

| Command | Result |
|---|---|
| `pytest -m "not live" --cov=app --cov-fail-under=70` | **246 passed, 2 skipped (E2E), 6 deselected (live)** in 332.52 s, coverage **78.96 %** (exit 0) |
| `ruff check app tests scripts` + `ruff format --check` | **All checks passed / 114 files already formatted** |
| `mypy app --ignore-missing-imports` | **Success: no issues found in 74 source files** |
| `RUN_E2E=1 pytest tests/e2e -q` | **2 passed in 181.68 s** (exit 0) — persistent login + §11.4 responsive matrix, re-run after bug #30/#31 changes |

Coverage by layer (2 Dec 2026, total **74 %** — CI gate 70 %):

- `core/` 87–100 %, `db/` 88–100 %, `pdf/` 84–100 %, `services/`: summary 95 %, auth 96 %,
  rate_limit 91 %, quiz 81 %, document 83 %, chat 75 %, study 61 %.
- `pages/` via AppTest: Dashboard 93 %, Settings 73 %, Summaries 60 %, Documents 51 %,
  Chat 47 %, Study 42 %, Quizzes 29 %; `main.py` 86 %, `ui/` 59–96 %.
- Lower-scoring paths are button-driven AI flows (quiz attempt, explain, revision Q&A) that are
  covered by integration tests with fake providers instead of UI clicks.

Test inventory: config, db, security, auth, pdf (extract/validate/clean — incl. the exact-10 MB
boundary), chunker, citations, retriever, ranking (MMR/BM25/RRF), session service, quiz
validation, mastery, rate limiting + integration
RAG flow, quiz flow, summary/topics flow, **streamed-chat suite (13 tests,
`tests/integration/test_chat_streaming.py`)**, **§17 fault-injection suite (15 tests,
`tests/integration/test_error_paths.py`)**, **32 AppTest UI cases** (auth gate,
register/login/validation, all 7 pages ± ready document, sidebar, settings save, failed-chat-ask
bubble, streamed bubble, persistent login), **real-browser E2E (1 test,
`tests/e2e/test_persistent_login.py`, `RUN_E2E=1`)**, **account-cascade test** (delete account
removes documents/chats/messages), **6 gated live AI tests** (`tests/live/`).
Fakes: `FakeLLM`, `FakeEmbedder`, `FakeStreamingLLM` in `tests/conftest.py`; in-memory SQLite per
test.

### First-run failures (all fixed)

1. `reset_provider_cache()` crashed with `AttributeError: 'function' object has no attribute
   'cache_clear'` — test fixtures monkeypatch `get_llm`/`get_embedder` with plain lambdas, and the
   helper resolved those names through the module global. Fix: capture the original `lru_cache`
   wrappers at import time in `app/ai/factory.py`.
2. `test_quiz_flow` patched `quiz_service.get_embedder`, which does not exist (imported lazily
   inside `_topic_context`). Fix: patch `app.ai.factory.get_embedder` instead.
3. `test_delete_document_cascades` called `chunks_repo.count_chunks`, but that function lives in
   `documents.py`. Fix: use `docs_repo.count_chunks`.
4. Two fixtures built 199-char PDFs — one short of `MIN_TOTAL_CHARS=200` after stripping, so
   `validate_text_presence` raised `EmptyPdfError`. Fix: lengthen fixture text.
5. `test_topic_breakdown` requested `n=6`, but PRD §10.5 allows only 5/10/15. Fix: `n=5`.

### Manual browser smoke test (29 Nov 2026, `streamlit run app/main.py`, port 8599)

| Step | Result |
|---|---|
| Landing page (logged out) | ✅ hero + Log in/Register tabs; **sidebar hidden** (width 0), no app nav leaks |
| Register `smoke.test@example.com` | ✅ account created, lands on Dashboard |
| Log in (fresh session) | ✅ bcrypt verify succeeds, Dashboard renders |
| Sidebar nav (PRD §11.2) | ✅ all 7 links + brand + active-doc selector + email + Logout |
| My Documents | ✅ constraints shown (10 MB / 150 pages / text-based), empty state |
| Upload `notes.pdf` → Process | ✅ stage progress: validating → extracting → validating → indexing → *Embedding 2 chunks…* |
| No API key configured | ✅ fails gracefully: **"AI provider is not configured. Set the API key in your environment."** (PRD §17 verbatim, no secret names), document recorded as `Failed` |
| Chat / Summaries / Quizzes / Study Mode | ✅ each renders its "No document selected" empty state |
| Settings → Save preferences | ✅ "✅ Preferences saved."; quota shows `0/20` (10 min) and `0/100` (day); About leaks no secrets |
| Logout | ✅ returns to landing, sidebar hidden again |
| Server log | ✅ no Tracebacks/Exceptions during the whole sweep |

### PRD §18.5 manual QA — offline subset (3 Dec 2026, `streamlit run` port 8599, real browser)

Account `qa.manual@example.com`; no API key set (exercises every "API key removed" row).
Evidence = accessibility snapshots (session desktop not visible → screenshots unavailable).

| # | §18.5 step | Result |
|---|---|---|
| 1 | Fresh account → register → Dashboard | ✅ sidebar nav present |
| 2 | **150-page PDF** upload (412 KB → 501 chunks) | ✅ full pipeline; fails at embedding with verbatim §17 "AI provider is not configured. Set the API key in your environment."; card shows `Failed`, Open disabled, Delete available |
| 3 | Size cap: server restarted with `MAX_UPLOAD_MB=1`, uploaded 2 MB | ✅ verbatim "This file is larger than 1 MB. Please upload a smaller PDF or split it."; **no document row created** (rejected pre-read, SEC-3) |
| 4 | Exact 10 MB boundary | ✅ unit-tested (`test_oversize_boundary`: exactly 10 MB accepted, +1 byte rejected) — browser upload tool caps at 5 MiB so the boundary is covered by test, not click |
| 5 | Delete document | ✅ confirmation dialog → "Yes, delete" → empty state |
| 6 | Chat page renders (active doc card, EN/Simple EN/Roman Urdu, switches, static suggestions) | ✅ |
| 7 | Chat failed ask | ✅ verbatim §17 message; **found bug #14 (empty assistant bubble) → fixed + regression test**; re-verified in browser: only user bubble + alert remain |
| 8 | Summaries → Generate | ✅ verbatim §17 message; Mode/Length/Language controls render |
| 9 | Quizzes → 🎲 Generate quiz | ✅ verbatim §17 message; Take-a-quiz/History tabs + Questions/Difficulty/Language/Focus render |
| 10 | Study Mode | ✅ renders; missing-key surfaces as verbatim §17 message (topics need AI, §8.7 caches on first generation) |
| 11 | Settings → Theme = Dark → Save | ✅ toast + DB verified (`user_settings.theme = dark`) |
| 12 | Delete account (throwaway `qa.delete@example.com`) | ✅ typed-"DELETE" confirmation (button disabled until exact match) → account deleted → back to login; DB: user row gone, old credentials rejected; server log shows `account deleted`. Related-data cleanup proven by new `test_delete_account_removes_owned_data` (documents/chat sessions/messages cascade — also guards `PRAGMA foreign_keys=ON`) |
| 13 | **Mobile viewport** (PRD §11 line 386 breakpoints) | ✅ no device-emulation tool available → tested via same-origin 390 px iframe: Dashboard/Chat/Quizzes/Summaries/Study Mode/Settings all `scrollWidth == 390`, **0 overflowing elements**, login form usable; grid classes measured at 390/700/1024 px → 1 col (stacked) / 2–3 cols / 3–4 cols per PRD |
| 14 | Internet disabled | ⚠️ not performed by killing the NIC (would sever the agent's own model connection); connection-failure behaviour is covered by fault-injection tests — timeout → 3 retries → verbatim "Couldn't reach the AI service. Check your connection and try again." |
| 15 | API key removed | ✅ every AI entry point (upload indexing, chat, summaries, quizzes, topics) shows the verbatim §17 missing-key message, never a crash or secret name |

**Live rows — DONE (8–9 Dec 2026, real browser + real providers, Grok `grok-4.7` +
Gemini embeddings):** account `sweep.dec8@example.com` (registered live, persistent
cookie survived a server restart).

| §18.5 live row | Result |
|---|---|
| Chat: grounded EN | ✅ answer cites `[p.1]` on the short fixture page (merged `page_start` citation) |
| Chat: follow-up question | ✅ grounded in the same session |
| Chat: question outside the document | ✅ verbatim §17 not-found message, `found=False`, no sources (bug #28 regression held live) |
| Chat: Simple English + Roman Urdu styles | ✅ Roman Urdu replies in Latin script (no Urdu script), plain words |
| Summaries | ✅ all 5 modes generated live |
| Quiz: Easy | ✅ 1/5 correct, submitted, results rendered — ⏱ 290 s round |
| Quiz: Medium | ✅ 2/5, ⏱ 242 s |
| Quiz: Hard | ✅ 1/5, ⏱ 244 s |
| Quiz history | ✅ grid shows all attempts |
| Study Mode | ✅ readiness → topics → **Explain grounded `[p.1]`** |
| Settings save | ✅ toast + DB verified (`user_settings.default_language = roman_urdu`) |
| 150-page upload (live embeddings) | ✅ **Ready** — 150 pages, 379,812 chars, ~4 min including rate-limit waits; found + fixed **bug #31** (embedding 429 retry window in the body) |
| 151-page rejection | ✅ verbatim: "This PDF has 151 pages; the limit is 150. Please upload a shorter part." |
| 10 MB rejection | ✅ verbatim: "This file is larger than 10 MB. Please upload a smaller PDF or split it." (service-level; browser upload tool caps at 5 MiB so the UI click is covered by `test_oversize_boundary`) |
| Delete document | ✅ confirm flow ("Yes, delete") |
| Delete account + cascade (PRD §8.8) | ✅ typed-DELETE flow → logged out; DB: user **GONE**, all **14 orphan checks = 0** (sessions, documents, chunks, topics, summaries, chats, messages, quizzes, questions, attempts, answers, usage, settings, progress) — found + fixed **bug #30** earlier in this sweep (quiz attempt view crash) |
| Screenshots | ⚠️ blocked: `browser.screenshot` requires a visible desktop window; accessibility snapshots recorded as evidence instead |

Also live: **V5 Roman-Urdu eval (G5 PASS, avg 4.1)** and **V10 `--mode real` +
`--hybrid` PASS** — see `MODEL_EVAL.md` / `VERIFICATION_LOG.md`.

QA artifacts: `scripts/qa_seed.py` (offline seeding of a Ready document for manual QA —
deterministic local embedder, test data only); generated `uploads_qa/*.pdf` removed after the run.

### PRD §20 Postgres run-through (3 Dec 2026) — PostgreSQL 17.12

Docker/WSL unavailable on this machine (no distro installed, needs admin + reboot) and no
Postgres was installed, so the run used the **official EDB portable binaries** (zip,
checksum-verified against EDB's published SHA-256, extracted to a temp dir, `initdb` on
port 5433 — no system service, torn down afterwards).

| Step | Result |
|---|---|
| `alembic upgrade head` with `DATABASE_URL=postgresql+psycopg://…` | ✅ `Context impl PostgresqlImpl`, `0001_initial` applied, **all 15 tables created** |
| `scripts/pg_smoke.py` (new, committed) | ✅ **46/46 checks passed** — see breakdown below |
| Idempotent re-run | ✅ second run also 46/46 (purge + cleanup leave no residue) |
| Full pytest + ruff after the change | ✅ 173 passed, 4 deselected, coverage **76.30 %**, ruff clean |

`scripts/pg_smoke.py` covers every table through the real services/repos:

- **Auth** — register, login, duplicate-email rejection, wrong-password rejection.
- **Settings** — `theme`/`default_language`/`default_difficulty` round-trip.
- **Documents + scoping** — owner reads own row; **another user gets `None`** (PRD §17
  data-ownership rule); list is scoped.
- **Chunks + retrieval** — `vector_to_bytes` → `SqlNumpyVectorStore.search` cosine ranking
  returns the right chunk first with score ≈ 1.0; unknown document → `[]`.
- **Chat** — session + both roles persist, assistant `sources` JSON round-trips,
  cross-user session read → `None`.
- **Quiz** — topics, quiz, questions with **JSON `options`/`pages`**, attempt +
  composite-PK answers, `average_score` = 50 %, cross-user attempt read → `None`.
- **Summary cache** — hit on the exact key, miss on a different mode.
- **Progress** — `upsert` + `for_document`; other user sees `{}`.
- **Usage** — `record` ×2 → `count_in_windows` (10-min + today) and `usage_stats`.
- **Delete account** — all 14 owned rows gone by concrete ID (incl. both composite-PK
  tables); `usage_log` correctly survives with `user_id NULL` (`ON DELETE SET NULL`);
  old credentials rejected.
- **Cleanup** — no smoke users / orphaned messages / orphaned attempts left behind.

The temp PostgreSQL install was stopped (`pg_ctl stop -m fast`) and deleted afterwards;
nothing was left running or on disk.

## 5. Security notes

- bcrypt password hashing; no plaintext secrets; `.env` git-ignored.
- Every repository query is `user_id`-scoped.
- API keys only via environment variables; model IDs only via config.

## 6. Next steps

1. ~~Finish dependency install → run `pytest` → fix failures → reach green.~~ ✅ 173 passed (3 Dec 2026).
2. ~~Run `ruff check` → fix lint.~~ ✅ All checks passed.
3. ~~`streamlit run app/main.py` smoke test.~~ ✅ All steps in §4 (29 Nov 2026).
4. ~~AppTest suite + root-cause its failures.~~ ✅ 25 UI cases green (2 Dec, bug #12; 3 Dec, bug #14).
5. ~~M9 CI hardening: workflow, coverage ≥70 %, pip-audit, live-test gating, secret scan.~~
   ✅ Done 2 Dec 2026 — coverage 76.30 %, `pip-audit` clean, gitleaks job in CI.
6. ~~§16/§17 error-path audit + §18.5 manual QA (offline subset).~~ ✅ 3 Dec 2026 — see §4
   (bugs #13/#14 found and fixed; 15-test fault-injection suite added).
7. ~~M10 stretch: BM25/MMR retrieval, streamed answers, persistent login.~~ ✅ 5 Dec 2026 —
   3 commits (`ccca099`, `3cc1074`, `a27205f`); suite 233 passed / 78.17 %; real-browser
   E2E green; bugs #17–#22 in §4.
8. ~~Final PRD compliance-gap audit (NFR-4 disclosure, §11.4 responsive cards, NFR-7
   module sizes).~~ ✅ 7 Dec 2026 — bugs #23–#27 in §3, D29/D30; suite 236 passed /
   78.63 %, both E2E green, every app module ≤ ~300 lines.
9. ~~provide key → live suite + V5 + V10 + §18.5 live rows~~ ✅ 8–9 Dec 2026 — live
   suite 6/6, V5 Roman-Urdu eval (G5 PASS), V10 `--mode real` + `--hybrid`, full §18.5
   live browser sweep (table in §4); bugs #28–#31 found and fixed along the way.
10. Remaining M9 items: deploy + demo assets (needs hosting account), 4 AI-content
    screenshots (cited answer, Roman Urdu, summary, quiz result — now blocked only by the
    browser tool needing a visible desktop window, not by keys; a11y snapshots recorded as
    evidence, offline set of 9 captured 4 Dec 2026), hosted Postgres (owner account,
    PRD §20.3 — local run-through already ✅).
11. Final review: V1 hackathon rules + V12 licence choice (owner); README completed
    4 Dec 2026 (§21 sections incl. architecture diagram, "How the AI works", env vars,
    roadmap, AI disclosure — owner still writes personal contribution + review text).
    M10 additions (stretch features, E2E, test counts) folded into the README 5 Dec 2026;
    audit updates (236 tests, §11.4/NFR-4 notes) 7 Dec 2026.

## 7. PRD compliance review

- ✅ Layering respected: pages → services → (ai + db); only providers import SDKs.
- ✅ No hard-coded model IDs or API keys.
- ✅ Full test pass: **236 passed / 2 E2E skips / 6 gated-live deselected**, ruff +
  `ruff format` + mypy (73 files) clean, coverage **78.63 %** ≥ 70 % CI gate (7 Dec 2026).
- ✅ Final PRD compliance audit (7 Dec 2026): NFR-4 disclosure in-product + tests; §11.4
  mobile card list + responsive E2E at 360/768/1440 px; **NFR-7 — every `app/` module ≤ ~300
  lines** (largest 298) via the D29 splits with re-exported public APIs.
- ✅ M10 stretch complete (5 Dec 2026): BM25/MMR reranking (§13.4), streamed answers
  (FR-CHAT-9), persistent login via vetted cookie component + `sessions` table
  (§10.1 item 5, library suitability recorded in VERIFICATION_LOG V8b).
- ✅ CI per PRD §18.6 (`.github/workflows/ci.yml`): ruff, `ruff format --check`, mypy,
  `pytest -m "not live"` with `--cov-fail-under=70`, `pip-audit`, gitleaks secret scan.
- ✅ §17 error matrix: every row either implemented with the verbatim message or fault-injection
  tested (`tests/integration/test_error_paths.py`).
- ✅ §18.5 manual QA — offline subset (3 Dec 2026, 15 rows in §4) **+ live rows (8–9 Dec
  2026, real browser + real providers, 18-row table in §4)**.
- ✅ Live AI verification (8–9 Dec 2026): `RUN_LIVE=1 pytest tests/live` → **6/6 passed**,
  preflight PASS (`grok` / `grok-4.7`), V5 eval G5 PASS, V10 real-embedding run PASS —
  details in `VERIFICATION_LOG.md` / `MODEL_EVAL.md`.
- ✅ Postgres run-through (PRD §20, 3 Dec 2026): `alembic upgrade head` + `scripts/pg_smoke.py`
  → 46/46 checks on PostgreSQL 17.12 (schema, scoping, JSON columns, composite PKs, cascade).
