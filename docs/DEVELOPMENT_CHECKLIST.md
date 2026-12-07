# Development Checklist — ParhoAI

> Generated from PRD §20. Updated as work progresses (22 Nov 2026; last touch 7 Dec 2026).

## Milestones

Numbering follows PRD §22.

- [x] M0 — Project foundation (skeleton, config, logging, errors, DB engine + models + migrations)
- [x] M1 — Authentication (register/login/logout, bcrypt, throttling, session gate)
- [x] M2 — PDF ingestion (uploader, validators, extractor, cleaner, documents list/delete, status)
- [x] M3 — AI layer + embeddings (provider abstraction, retry, rate limit, chunker, retriever) — *live API call pending key*
- [x] M4 — Grounded chat (RAG Q&A with citations, history, clear, style selector, not-found gate) — *AC-CHAT live tests pending key*
- [x] M5 — Summarizer (5 modes, map-reduce, cache, download) — *live pending key*
- [x] M6 — Quiz generator (JSON validation, shuffle, attempts, history)
- [x] M7 — Explanation mode + Study Mode (topics, mastery, revision Q&A, next-topic, explain panel)
- [x] M8 — Dashboard, Settings, UI polish (24 AppTest UI cases + manual browser sweep; screenshots pending live UI pass)
- [ ] M9 — Hardening & deployment
  - [x] Full test suite green: **186 passed** (ruff + format + mypy clean, 4 Dec 2026)
  - [x] Coverage ≥ 70 %: **77 %** with `--cov-fail-under=70` (CI gate)
  - [x] CI workflow per PRD §18.6 (`.github/workflows/ci.yml`: ruff, `ruff format --check`, pytest `-m "not live"`, pip-audit, gitleaks)
  - [x] Formatter adopted (PRD §18.1): `ruff format` applied repo-wide 4 Dec 2026 + CI format gate
  - [x] `mypy --ignore-missing-imports` (basic, PRD §18.1): **0 errors in 63 files** (4 Dec 2026) — fixed for real, no ignores added; found + fixed a genuine `None < 0` TypeError bug in `quiz_service.submit` (regression test added)
  - [x] Layering audit vs PRD §12.3 (4 Dec 2026): `pages/` no longer import `app.db.*` (Dashboard/Quizzes/Study/Settings refactored onto `quiz_service.stats`/`history_rows`, `study_service.get_topic`, `document_service.count_documents`/`delete_all_documents`, `auth_service.get_preferences`/`save_preferences`); `ui/sidebar.py` + `ui/state.get_default_style` also off the DB; services import no Streamlit; AI SDKs only in `ai/providers/*`; `core/` imports nothing above it
  - [x] `tests/security/` folder (PRD §19): `test_security.py` moved there (16 tests)
  - [x] `pip-audit` run: no known vulnerabilities
  - [x] Secret scan: manual pattern scan clean (no `AIza`/`sk-`/`ghp_`/`AKIA` anywhere); gitleaks job in CI (no local binary)
  - [x] Live AI test suite (`tests/live/`, gated by `RUN_LIVE=1` + key, deselected in CI) — 6 tests incl. **§18.4.4 prompt-injection** (2 added 4 Dec 2026) — *executes once key provided*
  - [x] §16/§17 error-path audit: fault-injection suite `tests/integration/test_error_paths.py` (15 tests, verbatim §17 messages) + retry/DB-failure fixes (bugs #13/#14)
  - [x] Manual QA per PRD §18.5 — **offline subset** (3 Dec 2026): register, 150-page upload, size caps, delete document, chat/summaries/quiz/study error paths, settings save, delete account (+ cascade test), mobile viewport (390 px, 6 pages), API-key-removed rows
  - [ ] Manual QA per PRD §18.5 — **live AI rows** (EN/Simple EN/Roman Urdu chat, not-found, summaries all modes, quiz difficulties + results, study explanations, internet-disabled timing) — *needs `GOOGLE_API_KEY`*
  - [x] Postgres run-through (PRD §20) — ✅ 3 Dec 2026, PostgreSQL 17.12: `alembic upgrade head` → all 15 tables; `scripts/pg_smoke.py` → **46/46 checks pass** (auth, settings, user scoping, cosine retrieval, chat, quiz/attempts/JSON, summary cache, progress, usage counters, delete-account cascade, cleanup); idempotent re-run also green
  - [x] Retrieval eval harness (V10, PRD §18.2) — `scripts/eval_retrieval.py`: 20 Q/A recall@5 + out-of-doc gate sweep over `CHUNK_SIZE`×`MIN_SIMILARITY`; offline baseline **recall@5 = 1.00**, best offline config 1000/0.45; 12 tests in `tests/unit/test_eval_retrieval.py` — *real-embedding run pending key*
  - [x] README complete per PRD §21 — tagline, demo/screenshots placeholders, features, architecture diagram, tech stack, "How the AI works" (RAG pipeline), setup, env-var table, tests, limitations, roadmap, AI-assisted-development disclosure; *personal-contribution + owner-review text left for the owner*
  - [ ] Public deploy + demo assets — *needs hosting account*
- [x] M10 — [Stretch] BM25/MMR/persistent login/streaming (5 Dec 2026)
  - [x] Full suite green after M10: **233 passed, 1 skipped (E2E), 6 deselected (live)**, coverage **78.17 %**, ruff + format + mypy (67 files) + pip-audit clean
  - [x] MMR re-ranking + BM25 hybrid fusion (PRD §13.4): `app/ai/rag/ranking.py`, λ=0.7 / hybrid off by default / pool 30; `eval_retrieval.py --hybrid`; 15 unit tests
  - [x] Streamed chat answers (FR-CHAT-9): `StreamingLLMProvider`, Gemini/Groq `stream()`, `chat_service.ask_stream()`, `st.write_stream` in `3_Chat.py`; persistence only on complete citation-valid answers (FR-CHAT-8); 13 integration + 2 UI tests
  - [x] Persistent login (PRD §10.1 item 5): `sessions` table + migration `0002_sessions`, `session_service` (opaque token, SHA-256 at rest, 7-day TTL), cookie transport `app/ui/cookies.py` (`extra-streamlit-components==0.1.81`, suitability recorded in VERIFICATION_LOG V8b), §16 "session expired" notice; 12 unit + 5 UI tests
  - [x] Real-browser E2E (`tests/e2e/test_persistent_login.py`, Playwright, `RUN_E2E=1`): register → cookie + row → reload stays logged in → logout clears both → reload logged out → login persists — 1 passed (96 s)
- [x] Final PRD compliance-gap audit (7 Dec 2026)
  - [x] NFR-4 AI-processing disclosure in-product (landing + upload captions, README) + 2 tests
  - [x] §11.4 mobile card list for Quizzes history (CSS media query ≤639 px, HTML-escaped) + test
  - [x] NFR-7 module sizes: every `app/` module ≤ ~300 lines (largest 298) — `chat_session`, `chat_generation`, `quiz_validation`, `quiz_attempts`, `models_base`, `models_content` split out; public APIs re-exported via `__all__`, monkeypatch seams untouched, **zero test changes**
  - [x] Responsive E2E (`tests/e2e/test_responsive.py`): 360/768/1440 px × 7 pages, no horizontal overflow; both E2E files share one session-scoped server with polled markers
  - [x] Full suite after audit: **236 passed, 2 skipped (E2E), 6 deselected (live)**, coverage **78.63 %**, ruff + format + mypy (73 files) clean; E2E **2 passed (251 s)**

## Core features

- [x] Register / login / logout
- [x] Upload PDF
- [x] Extract text page by page
- [x] Chunk + embed + retrieve
- [x] Generate summary
- [x] RAG chat with page citations
- [x] Generate quiz (MCQ, 4 options)
- [x] Score quiz + show explanation
- [x] Topic-by-topic breakdown
- [x] Weak-topic dashboard
- [x] Study mode
- [x] Settings (profile, appearance, change password, delete account)

## Non-functional

- [x] Clear error messages (auth, upload, PDF processing, AI failure)
- [x] Input validation (email, password, file size, file type)
- [x] Loading indicators for long AI operations
- [x] Graceful failure when API key missing (explained error, not crash)
- [x] PDFs processed page by page with progress
- [x] Reasonable response times (streaming-ready structure; provider calls bounded)

## Testing

- [x] Unit tests for core logic (10 files)
- [x] Integration tests for main workflows (RAG flow, quiz flow, summary/topics flow, §17 error paths)
- [x] Test database isolated from development DB (in-memory SQLite per test)
- [x] Streamlit AppTest UI tests (auth gate, register/login validation, all 7 pages ± ready document, sidebar, settings save, failed-ask error bubble) — `tests/ui/test_pages.py`
- [x] Automated test run — **`pytest tests/ -q -m "not live" --cov=app --cov-fail-under=70` → 236 passed, 2 skipped (E2E), 6 deselected, coverage 78.63 %** (7 Dec 2026)
- [x] `ruff check app tests scripts migrations` clean — **All checks passed**
- [x] Coverage measured and above CI gate — **78.63 %** (gate 70 %)
- [x] Live AI tests written and gated (`tests/live/`, `RUN_LIVE=1`, `-m "not live"` in CI)
- [x] `pip-audit` — no known vulnerabilities
- [x] Browser smoke test (register → login → nav → upload → all 7 pages → settings → logout)
- [x] §18.5 manual QA, offline subset incl. mobile viewport + delete account (3 Dec 2026, `docs/DEVELOPMENT_PROGRESS.md` §4)

## Documentation

- [x] README with setup instructions, API key guide, architecture
- [x] PRD link
- [x] Tech stack listed
- [x] Setup steps clear
- [x] API key instructions (`.env.example` + README)
- [x] Common errors / troubleshooting
- [x] Development progress log (`docs/DEVELOPMENT_PROGRESS.md`)
- [x] Decision log (`docs/DECISIONS.md`)
- [x] Verification log (`docs/VERIFICATION_LOG.md`)
- [x] Screenshots — **9 captured 4 Dec 2026** via `scripts/capture_screenshots.py` (headless Chromium/Playwright; desktop 1280×800 + mobile 390 px) in `docs/screenshots/`: landing, dashboard, upload, chat, summaries, quizzes, study, settings, mobile. **4 AI-content shots (cited answer, Roman Urdu, populated summary, quiz result) pending the live-API pass** — see `docs/screenshots/README.md`

## Deployment

- [x] Streamlit Cloud configuration prepared (`.streamlit/config.toml`, secrets example)
- [x] Requirements file (`requirements.txt` with pinned versions)
- [x] Environment variables documented (`.env.example`)
- [x] Database migration strategy (Alembic `0001_initial` + `scripts/init_db.py`)
- [x] `.gitignore` excludes `.env`, `.venv`, `uploads`, `*.db`, `__pycache__`
- [x] CI workflow (`.github/workflows/ci.yml`, PRD §18.6)
- [x] Git repo committed in milestone layers (23 thematic commits `e59da6a..HEAD` on `main`: M0–M10, M9 hardening, + 3 PRD-audit commits 7 Dec 2026)
- [ ] Final deployment verification (needs API key + hosting account)

## Security

- [x] API keys excluded from git
- [x] Database credentials excluded from git
- [x] `.env.example` contains no real values
- [x] User isolation enforced (`user_id` in every repository query)

## Hackathon submission

- [x] `docs/SUBMISSION.md` drafted — all §21 text blocks ready to paste (title, ≤280-char
  description, problem/solution, AI explanation, demo-video script); ⏳ items flagged for owner
- [x] `docs/MODEL_EVAL.md` — V5 Roman-Urdu 10-prompt protocol + rubric ready; scores pending key
- [ ] Repository link (after `git init` + remote)
- [ ] Demo video (3–5 min)
- [ ] README reviewed
- [ ] Submission form completed (deadline: TBC — owner to confirm rules, VERIFICATION_LOG V1)
