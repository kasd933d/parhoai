# ParhoAI — AI Study Assistant

> **A Streamlit study workspace that turns your PDFs into summaries, quizzes, and citations-backed tutoring.**

## Problem it solves

Students collect PDFs — lecture notes, past papers, textbook chapters — but struggle to
understand them quickly. Reading is slow, summarising is tedious, and practising is hard
without questions. ParhoAI converts a PDF into structured study material — summaries, a
30-question quiz, topic breakdowns — and answers questions about the document with
**citations to the exact page**, so you can verify every answer in the original file.

## Who it is for

Students preparing for exams who have piles of PDFs and limited time: self-learners,
university students, and anyone studying from notes they did not write themselves.

## MVP features

- **Documents** — upload PDFs; page-by-page text extraction with progress and clear errors
  for scanned or corrupted files; page count and processing status.
- **RAG chat** — ask questions about an uploaded document; answers cite `Page N` from the
  source PDF; chat history persisted per document; "understand this page" prompts.
- **Summary** — structured summary (overview, key concepts, formulas, examples,
  important facts) with a "simple language" toggle and save-to-history.
- **Quiz** — up to 30 MCQs (4 options each) generated from the document, with difficulty
  levels; every question must cite a page it came from; scoring, explanations, and a
  review screen showing what you got wrong.
- **Study mode** — topic-by-topic breakdown, one concept explained at a time, mastery
  levels computed from quiz performance.
- **Dashboard** — stats (documents, quizzes, best score, weak topics), weak-topic
  suggestions, recommended actions, recent activity, streak.
- **Settings** — profile, appearance, change password, delete account (with confirmation).

## Setup instructions

**Requirements:** Python 3.11+ (built with 3.13.7), ~1 GB disk for dependencies.

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt   # tests + linter

# 3. Configure your API key (no key is committed anywhere)
Copy-Item .env.example .env
notepad .env                          # set GOOGLE_API_KEY=... (get one at https://aistudio.google.com/apikey)

# 4. Create the database (SQLite file at ./parhoai.db — git-ignored)
python scripts/init_db.py

# 5. Run the app
streamlit run app/main.py
```

Then open http://localhost:8501, register, and upload a PDF.

**Configuration** lives in `.env` (see `.env.example`). The model names
(`gemini-3.6-flash` for the LLM, `gemini-embedding-001` for embeddings) are settings, not
code — override them there if Google retires a model.

## Tech stack

| Layer | Choice |
|---|---|
| UI | Streamlit 1.67 (custom sidebar navigation) |
| LLM | Google Gemini (`google-genai`) — model configured via env |
| Embeddings | Gemini `gemini-embedding-001` (768-dim), configurable |
| Database | SQLite via SQLAlchemy 2.1 (Postgres-ready engine config) |
| Migrations | Alembic (single migration generated from the models) |
| PDF parsing | pypdf (pure Python, no system deps) |
| Tests | pytest + pytest-cov + Streamlit AppTest (integration tests run the real services with fake providers; live AI tests are gated) |
| Lint | ruff |
| CI | GitHub Actions (`.github/workflows/ci.yml`): ruff, pytest ≥70 % coverage, pip-audit, gitleaks |

## Architecture decisions

- **Layering:** `pages/` → `services/` → (`ai/` + `db/`). Pages never touch the database;
  services never touch Streamlit; only `ai/providers/*` import third-party AI SDKs.
- **Model IDs are never hard-coded** — they come from `core.config` (environment only),
  so models can be swapped without touching business logic.
- **No secrets anywhere** — `.env` is git-ignored; `.env.example` carries placeholders;
  Streamlit `secrets.toml` has an example file only.
- **Citations are first-class** — the RAG pipeline retrieves by cosine similarity over
  stored embeddings, and every answer carries `page` + `quote` so it can be verified.
- **Auth is session-scoped** — every repository query is `user_id`-scoped; passwords are
  bcrypt-hashed; session state is per browser session.
- **Providers are interchangeable** — a `LocalEmbedder` (optional, sentence-transformers for
  fully offline dev) and a `FakeLLM`/`FakeEmbedder` exist for offline tests; production wiring
  picks the real Gemini provider from config.

## Security considerations

- Passwords hashed with bcrypt (cost factor 12); no plaintext credentials stored.
- Every SQL query filters by `user_id` (enforced in repositories).
- API keys only via environment variables; nothing secret is committed.
- Account deletion is two-step: a typed `DELETE` confirmation (button stays disabled until the
  exact word is entered) and everything the user owns is removed (FK cascade, verified by test).
- PDF uploads are size-limited (10 MB, checked before the file is read) and rejected if they are
  not valid PDFs (magic bytes, not just the extension).
- AI usage is rate-limited per user (20 calls / 10 min and 100 / day, PRD §13.10).

## Testing status

**All tests passing: `173 passed, 4 deselected (live)` (3 Dec 2026) · `ruff` clean · 76.30% coverage.**

- **Unit tests** (10 files): config validation, DB models, security, auth service (incl. account
  cascade), PDF extraction/cleaning (incl. the exact-10 MB boundary), chunker, citations,
  retriever, quiz validation, mastery math.
- **Integration tests** (4 files): full upload → chunk → embed → retrieve → cite flow, quiz
  generation → validation → scoring, summaries/topics (cache, force-regenerate, map-reduce), and
  the PRD §17 fault-injection suite (`test_error_paths.py`, 15 cases asserting every verbatim
  error message) — all running the real services against an in-memory database with fake
  providers.
- **UI tests** (`tests/ui/`, Streamlit AppTest, 25 cases): the auth gate, register/login and
  their validation errors, all 7 pages with and without an active document, the sidebar
  document selector, saving preferences, and the failed-ask error bubble — running the real
  `app/main.py`.
- **Live AI tests** (`tests/live/`, 4 cases): grounded citations ⊆ document pages, the
  not-found gate with real embeddings, Roman Urdu with no Urdu-script characters, and quiz
  JSON validity ≥ 90 % over 10 generations. Skipped unless `RUN_LIVE=1` **and** a key is
  configured; CI always deselects them:
  ```powershell
  $env:RUN_LIVE="1"; .\.venv\Scripts\python.exe -m pytest tests/live -q
  ```
- **Run:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/ -q -m "not live" --cov=app --cov-fail-under=70
                                                       # 173 passed, 4 deselected, 76.30%
  .\.venv\Scripts\python.exe -m ruff check app tests scripts migrations   # All checks passed
  .\.venv\Scripts\python.exe -m pip_audit                            # No known vulnerabilities
  ```
- **Manual QA** (PRD §18.5): browser smoke test (29 Nov 2026) + full offline subset
  (3 Dec 2026) — 150-page upload, size caps, delete document/account, all error paths,
  settings save, mobile viewport (390 px). Details in `docs/DEVELOPMENT_PROGRESS.md` §4.
- **PostgreSQL run-through** (PRD §20): `scripts/pg_smoke.py` runs `alembic upgrade head`
  plus a 46-check round-trip of every table against a real PostgreSQL instance — schema,
  `user_id` scoping, JSON columns, composite PKs, cosine retrieval and the delete-account
  cascade. **46/46 passed on PostgreSQL 17.12** (3 Dec 2026). It only ever touches the
  database you point `DATABASE_URL` at:
  ```powershell
  $env:DATABASE_URL = "postgresql+psycopg://user:pass@localhost:5433/dbname"
  .\.venv\Scripts\python.exe scripts/pg_smoke.py
  ```

## Continuous integration

`.github/workflows/ci.yml` (PRD §18.6) runs on every push/PR:

1. **quality** — Python 3.13 → `ruff check` → `pytest -m "not live" --cov=app --cov-fail-under=70`
   → `pip-audit` (dependency vulnerability audit).
2. **secret-scan** — `gitleaks` over the full history (SEC-1: nothing secret is ever committed).

Live AI tests are excluded from CI by design — they need an API key and cost quota; run them
locally with `RUN_LIVE=1`.

## Known limitations

- **No API key yet** — the live Gemini smoke test needs a `GOOGLE_API_KEY` from the
  owner (see `docs/VERIFICATION_LOG.md`, item V1-V3). All offline paths are tested.
- **Embeddings are re-computed on every upload** (no embedding cache/persistence).
- **SQLite by default** — Postgres is fully verified (`scripts/pg_smoke.py` runs 46 checks
  against a real PostgreSQL 17 instance) but no hosted Postgres is provisioned yet; set
  `DATABASE_URL` to switch.
- **Rate limits** — Google AI Studio keys are limited; heavy use may need a billing plan.

## Hackathon requirements

See `docs/VERIFICATION_LOG.md` for the verification log and `docs/DECISIONS.md` for
the decision log required by the PRD. Submission checklist lives in
`docs/DEVELOPMENT_CHECKLIST.md`.

## License

MIT (hackathon default). See `LICENSE` if added by the organisers.
