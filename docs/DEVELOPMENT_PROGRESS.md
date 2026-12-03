# Development Progress — ParhoAI

**Last updated:** 2 Dec 2026 · **Current phase:** Phase 9 (M9 hardening) — 155 tests green, coverage 74%, CI workflow added

## 1. Milestones

Numbering follows PRD §22 exactly.

| # | Milestone | Status | Evidence |
|---|---|---|---|
| M0 | Project foundation (skeleton, config, DB, migrations) | ✅ Done | `app/core/*`, `app/db/*`, `migrations/`, `scripts/init_db.py`, config+DB tests pass; `streamlit run` works |
| M1 | Authentication | ✅ Built | `services/auth_service.py`, `core/security.py`, `ui/auth_view.py`; register/login/logout verified in UI (29 Nov) + AppTest (2 Dec) |
| M2 | PDF ingestion | ✅ Built | `app/pdf/*`, `services/document_service.py`, `pages/2_Documents.py`; fixture extraction tests + real upload verified in UI |
| M3 | AI layer + embeddings | ✅ Built (live smoke pending key) | `app/ai/*`, `services/rate_limit_service.py`; unit tests pass — **real Gemini call needs `GOOGLE_API_KEY`** |
| M4 | Grounded chat (RAG + citations) | ✅ Built (AC-CHAT live pending key) | `services/chat_service.py`, `ai/prompts/chat.py`, `ai/rag/citations.py`, `pages/3_Chat.py`, `tests/integration/test_rag_flow.py` |
| M5 | Summarizer (5 modes + cache) | ✅ Built (live pending key) | `services/summary_service.py`, `pages/4_Summaries.py`, `tests/integration/test_summary_flow.py` |
| M6 | Quiz generator | ✅ Built | `services/quiz_service.py`, `pages/5_Quizzes.py`, `tests/integration/test_quiz_flow.py`, `tests/unit/test_quiz_validation.py` |
| M7 | Explanation mode + Study Mode | ✅ Built | `services/study_service.py`, `services/explain_service.py`, `pages/6_Study_Mode.py`, `tests/unit/test_mastery.py` |
| M8 | Dashboard, Settings, UI polish | ✅ Done | 24 AppTest cases (`tests/ui/test_pages.py`) cover the auth gate, all 7 pages, sidebar and validation paths; manual browser sweep passed 29 Nov; **screenshots still pending** (needs live UI pass) |
| M9 | Hardening & deployment | 🔄 In progress | CI workflow (`.github/workflows/ci.yml`: ruff + pytest `-m "not live"` + `--cov-fail-under=70` + `pip-audit` + gitleaks) ✅; `pip-audit` → no known vulnerabilities ✅; coverage **74 %** ✅; live-test suite `tests/live/` ✅ (gated); manual secret scan clean ✅. **Still to do:** live AI runs (needs key), Postgres check, deploy, demo assets |
| M10 | [Stretch] BM25/MMR/persistent login/streaming | ⬜ Not started | Only if time remains (PRD §22) |

## 2. Decisions

See [DECISIONS.md](DECISIONS.md) for the full log (D1–D14). Summary:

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

### Verification without the venv (system Python)
- `python -m compileall app tests scripts migrations` → exit 0.
- `ruff check app tests scripts migrations` → All checks passed.
- Real chunker code executed with stubbed settings → all 9 PRD chunker assertions pass.
- Citation regex executed standalone → all 5 cases pass.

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

Coverage by layer (2 Dec 2026, total **74 %** — CI gate 70 %):

- `core/` 87–100 %, `db/` 88–100 %, `pdf/` 84–100 %, `services/`: summary 95 %, auth 96 %,
  rate_limit 91 %, quiz 81 %, document 83 %, chat 75 %, study 61 %.
- `pages/` via AppTest: Dashboard 93 %, Settings 73 %, Summaries 60 %, Documents 51 %,
  Chat 47 %, Study 42 %, Quizzes 29 %; `main.py` 86 %, `ui/` 59–96 %.
- Lower-scoring paths are button-driven AI flows (quiz attempt, explain, revision Q&A) that are
  covered by integration tests with fake providers instead of UI clicks.

Test inventory: config, db, security, auth, pdf (extract/validate/clean), chunker, citations,
retriever, quiz validation, mastery, rate limiting + integration RAG flow, quiz flow,
summary/topics flow, **24 AppTest UI cases** (auth gate, register/login/validation, all 7 pages
± ready document, sidebar, settings save), **4 gated live AI tests** (`tests/live/`).
Fakes: `FakeLLM`, `FakeEmbedder` in `tests/conftest.py`; in-memory SQLite per test.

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

## 5. Security notes

- bcrypt password hashing; no plaintext secrets; `.env` git-ignored.
- Every repository query is `user_id`-scoped.
- API keys only via environment variables; model IDs only via config.

## 6. Next steps

1. ~~Finish dependency install → run `pytest` → fix failures → reach green.~~ ✅ 155 passed.
2. ~~Run `ruff check` → fix lint.~~ ✅ All checks passed.
3. ~~`streamlit run app/main.py` smoke test.~~ ✅ All steps in §4 (29 Nov 2026).
4. ~~AppTest suite + root-cause its failures.~~ ✅ 24 UI cases green (2 Dec 2026, bug #12).
5. ~~M9 CI hardening: workflow, coverage ≥70 %, pip-audit, live-test gating, secret scan.~~
   ✅ Done 2 Dec 2026 — coverage 74 %, `pip-audit` clean, gitleaks job in CI.
6. **Owner:** provide `GOOGLE_API_KEY` → run `RUN_LIVE=1 pytest tests/live`, the live M3 smoke
   test, AC-CHAT live test and the Roman-Urdu eval (PRD §12) → update `VERIFICATION_LOG.md`
   (V5, V10).
7. Remaining M9 items: Postgres check (PRD §20), deploy + demo assets (needs hosting account),
   screenshots (needs a live UI pass), then git commits of M0–M9.
8. Final review: V1 hackathon rules + V12 licence choice (owner), README pass.

## 7. PRD compliance review

- ✅ Layering respected: pages → services → (ai + db); only providers import SDKs.
- ✅ No hard-coded model IDs or API keys.
- ✅ Full test pass: 155 passed / 4 gated-live skipped, ruff clean, coverage 74 % ≥ 70 % CI gate.
- ✅ CI per PRD §18.6 (`.github/workflows/ci.yml`): ruff, `pytest -m "not live"` with
  `--cov-fail-under=70`, `pip-audit`, gitleaks secret scan.
- ⏳ Live AI verification pending owner key (`RUN_LIVE=1 pytest tests/live`).
