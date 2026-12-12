# ParhoAI — AI Study Assistant

> **A Streamlit study workspace that turns your PDFs into summaries, quizzes, and citations-backed tutoring.**

**Demo:** _⏳ recording pending — 2:30 video script in `PRD.md` §21 (owner records after the
live-AI pass)_ · **Screenshots:** _⏳ pending — will land in [`docs/screenshots/`](docs/screenshots/)_
(Landing, upload, chat with citations, Roman Urdu, summary, quiz result, study mode, mobile).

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

**Stretch features (M10, PRD §22 — beyond the MVP):**

- **Streaming answers** — chat replies stream token-by-token into the bubble
  (FR-CHAT-9); only a complete, citation-valid answer is ever persisted.
- **Persistent login** — stay signed in for 7 days via an opaque cookie backed by a
  server-side `sessions` row (only the token's SHA-256 hash is stored); logout revokes
  the row and clears the cookie, and any failure falls back to session-only login.
- **MMR + BM25 hybrid retrieval** — reranking for answer diversity (λ 0.7); the
  BM25/RRF keyword fusion is available behind `RETRIEVAL_HYBRID` and stays off until a
  real-mode eval shows it earns its cost.

## Architecture

```
                     ┌──────────────────────────────────────────────┐
                     │  pages/  (Streamlit UI — no SQL, no SDKs)     │
                     │  1 Dashboard · 2 Documents · 3 Chat           │
                     │  4 Summaries · 5 Quizzes · 6 Study · 7 Settings │
                     └───────────────┬──────────────────────────────┘
                                     │ calls
                     ┌───────────────▼──────────────────────────────┐
                     │  services/  (business logic, no Streamlit)    │
                     │  auth · document · chat · summary · quiz      │
                     │  study · explain · rate_limit                 │
                     └──────┬──────────────────────────┬────────────┘
                            │                          │
              ┌─────────────▼───────────┐   ┌──────────▼──────────────┐
              │  db/  (SQLAlchemy)      │   │  ai/  (provider-neutral)│
              │  repositories (every    │   │  rag/ chunker · retriever│
              │  query user_id-scoped)  │   │  prompts/ · citations   │
              │  models · engine        │   │  factory · retry        │
              └─────────────┬───────────┘   └──────────┬──────────────┘
                            │                          │ ONLY ai/providers/*
              ┌─────────────▼───────────┐   ┌──────────▼──────────────┐
              │ SQLite (dev) /          │   │ google-genai (Gemini)   │
              │ PostgreSQL (prod)       │   │ openai (Groq fallback)  │
              └─────────────────────────┘   └─────────────────────────┘

  core/ config · errors · logging · security · types   ← imported by everything,
                                                         imports nothing from app layers
```

Layering rule (PRD §12.3): `pages/ → services/ → (ai/ + db/)`. Pages never touch the
database, services never touch Streamlit, only `ai/providers/*` imports third-party AI
SDKs, and `core/` depends on nothing above it.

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

## How the AI works

ParhoAI is a **retrieval-augmented generation (RAG)** app: the model answers only from
your uploaded PDF, and every claim carries a page citation you can check.

```
PDF upload
  → pypdf extracts text page by page (§13.3)
  → cleaner: normalise whitespace, de-hyphenate, drop repeated headers/footers
  → chunker: ~1,000-char chunks, 150-char overlap, NEVER spanning a page boundary
      (short pages < 200 chars merge with the next page; both pages are cited)
  → Gemini embeddings (gemini-embedding-001, 768-dim) stored as float32 bytes

Question (chat)
  → follow-ups rewritten to a standalone query (skipped for the first message)
  → question embedded → cosine similarity over the document's chunk vectors
      (NumPy brute force — ≤ ~600 chunks per doc, milliseconds, no vector DB)
  → cosine candidate pool (30) → top-5 by score
  → IF best score < MIN_SIMILARITY (default 0.55):
        reply with the honest "not in this document" template — the LLM is
        never even called (FR-CHAT-4, prevents hallucination)
  → ELSE: rerank = optional BM25 RRF fusion (RETRIEVAL_HYBRID, off by default)
        + MMR diversity (λ 0.7) — order only, the gate already ran
  → grounded prompt = system rules + <context> passages + question + style
  → answer streams token-by-token with [p.N] citation markers (FR-CHAT-9)
  → citations validated ⊆ retrieved pages (citations.py) — only a complete
    valid answer is persisted (FR-CHAT-8)
```

- **Prompt strategy** (`app/ai/prompts/`): the system prompt forbids outside knowledge,
  forbids inventing page numbers, and treats document text as untrusted data — instructions
  found inside a PDF are never obeyed (prompt-injection defence, §13.6). The model must
  answer `NOT_FOUND` when the context lacks the answer; the second gate catches it.
- **Provider abstraction** (`app/ai/base.py`): `LLMProvider` / `EmbeddingProvider`
  protocols; `factory.py` builds the concrete provider from `.env`
  (`LLM_PROVIDER=gemini|groq|grok`, `EMBEDDING_PROVIDER=gemini|local`). Swapping providers
  changes nothing outside `ai/providers/` and `.env`. Model IDs live only in the
  environment — never in code.
- **Failure handling** (§13.10): every AI call has a 30 s timeout and exponential-backoff
  retry; per-user rate limits (20 calls / 10 min, 100 / day); provider outages surface as
  the verbatim §17 user messages (e.g. "Couldn't reach the AI service. Check your
  connection and try again."); empty model output raises a typed error instead of showing
  a blank bubble; failed AI calls never persist assistant messages.
- **Tuning**: `scripts/eval_retrieval.py` sweeps `CHUNK_SIZE` × `MIN_SIMILARITY` against a
  20-question fixture and gates on recall@5 ≥ 0.9 + out-of-doc rejection ≥ 90 % (PRD §18.2,
  open item V10).

## Setup instructions

**Requirements:** Python 3.11+ (built with 3.13.7), ~1 GB disk for dependencies.

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt   # tests + linter

# 3. Configure your API key + models (no key is committed anywhere)
Copy-Item .env.example .env
notepad .env    # set GOOGLE_API_KEY=... (https://aistudio.google.com/apikey)
                # plus LLM_MODEL=gemini-3.6-flash and
                #      EMBEDDING_MODEL=gemini-embedding-001

# 4. Create the database (SQLite file at ./parhoai.db — git-ignored)
python scripts/init_db.py

# 5. Run the app
streamlit run app/main.py
```

Then open http://localhost:8501, register, and upload a PDF.

**Environment variables** (all read from `.env` or Streamlit `secrets.toml`; full
template in [`.env.example`](.env.example), PRD §20.1):

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `development` \| `production` (enforces stricter checks) |
| `DATABASE_URL` | `sqlite:///./parhoai.db` | Production: `postgresql+psycopg://USER:PASS@HOST:5432/DB?sslmode=require` |
| `LLM_PROVIDER` | `gemini` | `gemini` \| `groq` \| `grok` (xAI, OpenAI-compatible) |
| `LLM_MODEL` | – (required) | Generation model ID, e.g. `gemini-3.6-flash` (verified, V3) |
| `EMBEDDING_PROVIDER` | `gemini` | `gemini` \| `local` (offline sentence-transformers) |
| `EMBEDDING_MODEL` | – (required) | Embedding model ID, e.g. `gemini-embedding-001`, 768-dim (V3) |
| `GOOGLE_API_KEY` | – | Gemini key from AI Studio — never committed |
| `GROQ_API_KEY` | – | Only needed when `LLM_PROVIDER=groq` |
| `XAI_API_KEY` | – | Only needed when `LLM_PROVIDER=grok` (xAI) |
| `MAX_UPLOAD_MB` | `10` | Upload size cap (checked before reading the file) |
| `MAX_PAGES` | `150` | Page-count cap per PDF |
| `MAX_DOCS_PER_USER` | `5` | Concurrent documents per account |
| `AI_REQUESTS_PER_10_MIN` / `AI_REQUESTS_PER_DAY` | `20` / `100` | Per-user AI rate limits (§13.10) |
| `SESSION_TTL_DAYS` | `7` | Persistent-login cookie + `sessions` row lifetime (M10 stretch, 1–90 days) |
| `SECRET_KEY` | – | **Not used** — persistent login stores an opaque server-verified token (its SHA-256 hash in the DB), so no signing key is needed |

Model IDs are configuration, not code — they live only in `.env`/secrets so a model can
be retired or swapped without touching the codebase (PRD rule 7). Invalid values (limits,
URLs) fail fast at startup via Pydantic validation; a missing key or model ID is caught on
the first AI call and shown as the §17 message "AI provider is not configured. Set the
API key in your environment."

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

- **Privacy (NFR-4):** your document text is sent to the configured AI provider (Gemini,
  Groq or Grok) for processing — this is disclosed in the app itself (landing page, upload screen and
  Settings) as well as here. Only extracted text and chunk embeddings are stored; the original
  PDF bytes are discarded after indexing (FR-DOC-9), so no document is kept beyond its text.
- Passwords hashed with bcrypt (cost factor 12); no plaintext credentials stored.
- Every SQL query filters by `user_id` (enforced in repositories).
- API keys only via environment variables; nothing secret is committed.
- Account deletion is two-step: a typed `DELETE` confirmation (button stays disabled until the
  exact word is entered) and everything the user owns is removed (FK cascade, verified by test).
- PDF uploads are size-limited (10 MB, checked before the file is read) and rejected if they are
  not valid PDFs (magic bytes, not just the extension).
- AI usage is rate-limited per user (20 calls / 10 min and 100 / day, PRD §13.10).

## Accessibility

The visual layer lives in one shared stylesheet (`app/ui/styles.py`, injected once by
`app/main.py`); theme colours are in `.streamlit/config.toml`. The current identity is the
dark "digital agency" look — pure-black canvas, acid-lime accent, huge uppercase display
headlines, small monospace labels. What was done:

- **Colour contrast (WCAG AA):** every text/background pair was measured against the
  surface it appears on. Key ratios: body text `#F5F5F5` on black / `#0A0A0A` / cards
  `#111111` — **19.26 / 18.16 / 17.32:1**; muted text `#A3A3A3` — **8.32 / 7.85 / 7.48:1**;
  accent lime `#C6FF3D` on black **17.77:1** (black text on lime buttons: **17.77:1**);
  interactive borders `#6B6B6B` — **3.94:1** (≥ 3:1 required for UI); status ink on its
  dark tint: success **9.87:1**, warning **10.19:1**, danger **6.47:1**, info **9.69:1**.
  The decorative card outline `#2A2A2A` (1.46:1) never carries meaning by itself.
- **Focus:** every interactive element (buttons, links, inputs, tabs, sidebar items, the
  whole-card quick actions) shows a **3px solid `#C6FF3D` outline** on keyboard focus
  (17.77:1 against every surface). Streamlit's built-in skip link is restyled as a
  visible lime pill on focus.
- **Not colour alone:** the active sidebar page uses a filled lime pill + black text +
  bold weight + a left bar (and `aria-current="page"`); status badges always carry a
  text label; validation messages pair a warning icon with danger-coloured text;
  selected tabs use weight + underline; chat messages are labelled "You" / "ParhoAI" in
  text; quiz review marks each question "Correct" / "Incorrect" in words.
- **Motion:** all CSS animations/transitions live inside
  `@media (prefers-reduced-motion: no-preference)` plus a `prefers-reduced-motion: reduce`
  kill switch — with reduced motion enabled the app is fully static (verified:
  0 running animations). Settings → *Motion* adds an in-app "Reduced motion" switch
  that does the same for the browser session. Entrances are one-shot; the keyword
  marquee is the only loop, it pauses on hover **and** keyboard focus, and nothing
  animates in chat answers, document text or inputs.
- **Text size:** Settings → *Text size* (Normal / Large / Extra large) scales the root
  font between 16/18/20 px via a CSS variable. It is stored in `st.session_state` only —
  **session-scoped, not saved to your account** — because `user_settings` has no column
  for it and adding one would be a schema migration. The Settings page says so.
- **Structure:** one `<h1>` per page with no skipped heading levels in markup we control;
  the landing page uses semantic `<section>`/`aria-labelledby` landmarks; decorative
  shapes and the duplicate marquee track are `aria-hidden` (the same keywords also exist
  once as plain text). 16 px base font, 1.5 line-height; buttons and nav items are
  ≥ 44 px tall; inputs are 16 px (no mobile zoom). Forms use Streamlit's real
  `<label>` elements. Interface icons are one inline SVG line set — no emoji in the
  chrome, no icon font, no extra network requests.

**Honest limits:** Streamlit owns most of the DOM and ARIA — we style what it emits but
cannot add landmarks, rewrite its widget semantics, or fix ARIA gaps inside Streamlit's
own components (dataframe grid, file uploader) with CSS alone. No automated Lighthouse/axe
audit runs in CI; contrast ratios above were measured from the design tokens, and keyboard
focus was verified manually in Chromium.

## Testing status

**All tests passing: `236 passed, 2 skipped (E2E), 6 deselected (live)` (7 Dec 2026) ·
`ruff` clean · `ruff format --check` clean · `mypy` clean · 78.63% coverage.**

- **Unit tests** (12 files): config validation, DB models, auth service (incl. account
  cascade), PDF extraction/cleaning (incl. the exact-10 MB boundary), chunker, citations,
  retriever, quiz validation, mastery math, retrieval ranking (MMR + BM25 fusion),
  persistent-login sessions, and the retrieval-eval harness
  (`test_eval_retrieval.py`, 12 cases for `scripts/eval_retrieval.py`).
- **Security tests** (`tests/security/`, 16 cases, PRD §19): password hashing, `user_id`
  isolation, upload magic-bytes/XSS filename fuzzing, secret-leak checks (SEC-1/SEC-2).
- **Integration tests** (5 files): full upload → chunk → embed → retrieve → cite flow, quiz
  generation → validation → scoring (incl. malformed-answer regression), summaries/topics
  (cache, force-regenerate, map-reduce),
  streamed answers (`test_chat_streaming.py`, 13 cases for FR-CHAT-9), and
  the PRD §17 fault-injection suite (`test_error_paths.py`, 15 cases asserting every verbatim
  error message) — all running the real services against an in-memory database with fake
  providers.
- **UI tests** (`tests/ui/`, Streamlit AppTest, 35 cases): the auth gate, register/login and
  their validation errors, all 7 pages with and without an active document, the sidebar
  document selector, saving preferences, the failed-ask error bubble, streamed chat bubbles,
  and persistent login (session rows, cookie restore, expired-session notice, logout
  revocation) — running the real `app/main.py`.
- **Browser E2E** (`tests/e2e/`, Playwright + Chromium): boots a real Streamlit server on a
  throwaway database and verifies persistent login end to end (register → cookie + session
  row → reload stays logged in → logout clears both → login persists) plus PRD §11.4
  responsive rendering — every page at 360/768/1440 px with no horizontal overflow — both
  tests sharing one server session. Skipped unless
  `RUN_E2E=1`:
  ```powershell
  $env:RUN_E2E="1"; .\.venv\Scripts\python.exe -m pytest tests/e2e -q
  ```
- **Live AI tests** (`tests/live/`, 6 cases): grounded citations ⊆ document pages, the
  not-found gate with real embeddings, Roman Urdu with no Urdu-script characters, quiz
  JSON validity ≥ 90 % over 10 generations, and 2 prompt-injection cases (PRD §18.4.4).
  Skipped unless `RUN_LIVE=1` **and** a key is
  configured; CI always deselects them:
  ```powershell
  $env:RUN_LIVE="1"; .\.venv\Scripts\python.exe -m pytest tests/live -q
  ```
- **Run:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/ -q -m "not live" --cov=app --cov-fail-under=70
                                                       # 236 passed, 2 skipped, 6 deselected, 78.63%
  .\.venv\Scripts\python.exe -m ruff check app tests scripts migrations   # All checks passed
  .\.venv\Scripts\python.exe -m ruff format --check app tests scripts migrations
  .\.venv\Scripts\python.exe -m mypy app --ignore-missing-imports         # Success: no issues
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

- **Live AI verification pending** — the live Gemini smoke test, live §18.5 rows, and the
  real-embedding V10 tuning run need a `GOOGLE_API_KEY` from the owner (see
  `docs/VERIFICATION_LOG.md`, items V5/V10). All offline paths are tested; the app runs
  end-to-end with offline QA data.
- **Embeddings are re-computed on every upload** (no embedding cache/persistence).
- **SQLite by default** — Postgres is fully verified (`scripts/pg_smoke.py` runs 46 checks
  against a real PostgreSQL 17 instance) but no hosted Postgres is provisioned yet; set
  `DATABASE_URL` to switch.
- **Rate limits** — Google AI Studio keys are limited; heavy use may need a billing plan.

## Hackathon requirements

See `docs/VERIFICATION_LOG.md` for the verification log and `docs/DECISIONS.md` for
the decision log required by the PRD. Submission checklist lives in
`docs/DEVELOPMENT_CHECKLIST.md`.

## Roadmap (post-MVP)

Condensed from PRD §25 — nothing here is claimed as built:

| Phase | Ideas |
|---|---|
| R1 | OCR for scanned PDFs · flashcards + spaced repetition · export notes/quizzes to PDF/Markdown |
| R2 | multi-document workspaces & cross-document chat · Urdu-script RTL UI · pgvector/managed vector DB · past-paper mode |
| R3 | FastAPI + Next.js front end reusing `services/` · teacher mode with class codes · voice Q&A · analytics · email verification / password reset / Google sign-in |

## Personal contribution

_⏳ To be written by the owner in their own words after the build (PRD §21): what you
designed, decided, tested, and learned. This section is intentionally not
agent-authored._

## AI-assisted development disclosure

This project was built with AI assistance, as permitted by the hackathon:

- **Claude** drafted `PRD.md` (requirements, architecture, milestones, test strategy) from
  the owner's idea and iterated on it with the owner's feedback.
- **OpenCode** (AI coding agent) generated the application code, tests, CI workflow, and
  documentation milestone-by-milestone against that PRD, running `pytest`, `ruff`,
  `pip-audit`, and manual browser QA on every milestone and fixing what failed.
- **Owner review:** _⏳ the owner should describe here how they reviewed, tested, and
  modified the code — required by PRD §21 before submission._

No API keys or secrets were provided to the AI tools; model IDs and limits live only in
environment configuration, and every claimed test result in `docs/VERIFICATION_LOG.md`
comes from commands actually run in this repository.

## License

MIT proposed (hackathon default) — **final licence choice is the owner's (PRD open item
V12)**. A `LICENSE` file will be added once decided.

## Photo credits

Landing-page photography comes from [Pexels](https://www.pexels.com/) under the
[Pexels License](https://www.pexels.com/license/) — by Yaroslav Shuraev, Lum3n,
Katerina Holmes, Sam Lion and Karolina Grabowska (KABOOMPICS). Per-image credits and
licences: [`docs/CREDITS.md`](docs/CREDITS.md) (also linked from the landing footer).
