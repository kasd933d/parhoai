# Verification Log — PRD [VERIFY] items

Rule (PRD §24.16): every [VERIFY] item is resolved here with **source URL, date
and finding**. If a verified fact contradicts the PRD, the owner is told before
the design changes. Never guess limits, prices or model IDs.

| # | Item | Status |
|---|---|---|
| V1 | Hackathon official rules | ⏳ Owner must copy from organiser page |
| V2 | Gemini free-tier limits & data-use terms | ⚠️ Partially verified |
| V3 | Exact model IDs (generation + embeddings) | ✅ Verified |
| V4 | Groq free-tier limits | ⏳ Not yet needed (fallback only) |
| V5 | Roman Urdu quality eval | ⏳ Manual test after M4 |
| V6 | Streamlit Cloud limits | ⏳ Before M9 deploy |
| V7 | Free Postgres limits | ⏳ Before M9 deploy (local run-through ✅ 3 Dec 2026; hosted free-tier limits need owner account) |
| V8 | Streamlit theming capability; persistent-login cookie component suitability | ⚠️ Theming partial · ✅ Cookie component verified (5 Dec 2026) |
| V9 | pypdf extraction quality | ✅ Verified with fixtures |
| V10 | Retrieval threshold tuning | ⚠️ Harness built + offline baseline run 4 Dec 2026; real-embedding numbers pending key |
| V11 | Library versions to pin | ✅ Verified (PyPI, 22 Nov 2026) |
| V12 | Licence choice | ⏳ Owner decision (MIT proposed) |

---

## V3 — Exact current model IDs ✅

**Source:** https://ai.google.dev/gemini-api/docs/models and
https://ai.google.dev/gemini-api/docs/models/gemini-embedding-001
**Date checked:** 22 Nov 2026

**Findings:**

- **Deprecated (must NOT use):** `gemini-2.5-flash` and `gemini-2.5-pro` are
  deprecated; effective **1 Dec 2026** requests to `gemini-2.5-flash` auto-route
  to `gemini-3.5-flash-lite`. `gemini-2.0-flash` is shut down.
- **Current stable generation models (Nov 2026):**
  - `gemini-3.8-flash` — stable flagship flash (1M context)
  - `gemini-3.6-flash` — stable workhorse flash (1M context)
  - `gemini-3.5-flash-lite` — fastest/cheapest stable (1M context)
  - `gemini-4-hydrogen` / `gemini-4-argon` — newest Gemini 4 family
- **Embeddings:**
  - `gemini-embedding-001` — text embeddings; **input token limit 2,048**;
    **output dimensions flexible 128–3072, recommended 768 / 1536 / 3072**;
    stable version id `gemini-embedding-001`.
  - `gemini-embedding-2` — newer multimodal (text/image/video/audio/PDF).
- **SDK:** `google-genai` 3.6.1 (installed). Docs show the **Interactions API**
  as the default interface since June 2026, with `generateContent` still
  supported (legacy). ParhoAI uses `client.models.generate_content` (stable in
  the SDK) — to be confirmed with a live smoke test at M3.

**Decision (recorded in DECISIONS.md):**
- `LLM_MODEL` default recommendation: `gemini-3.6-flash` (stable, flash-class,
  good multilingual quality; PRD §13.2 asks for a flash-class model).
- `EMBEDDING_MODEL` recommendation: `gemini-embedding-001` with
  `output_dimensionality=768` (recommended value; smaller = faster/cheaper and
  sufficient for ≤600 chunks per document).
- Model IDs live **only** in `.env` / secrets — never in code (PRD rule 7).

## V2 — Gemini free-tier limits ⚠️ partial

**Sources:**
- https://ai.google.dev/gemini-api/rate-limits (checked 22 Nov 2026)
- https://ai.google.dev/gemini-api/docs/rate-limits

**Findings:**
- Rate limits are **per project**, measured in RPM / TPM / RPD, and **vary by
  model and usage tier**; Google states exact numbers are shown in
  **AI Studio → Rate Limit page** and are "not guaranteed".
- Free tier exists ("Usage tier: Free — active project / free trial").
- The public docs page does **not** publish per-model free-tier RPM/TPM/RPD
  numbers for the current model line — they must be read from the owner's own
  AI Studio account (https://aistudio.google.com/rate-limit).

**Action for owner:** open AI Studio → Rate limits, screenshot/copy the free-tier
numbers for `gemini-3.6-flash` and `gemini-embedding-001`, and paste them here
before M9 (NFR-9 requires operating within free tier for ≤200 AI calls/day).

**Mitigation already built:** app-level per-user limits (20 AI calls / 10 min,
100 / day, PRD §13.10) sit well below any plausible free-tier RPM.

## V11 — Library versions pinned ✅

**Source:** PyPI JSON API / `pip index versions` — **22 Nov 2026**

streamlit 1.67.0 · sqlalchemy 2.1.9 · alembic 1.20.1 · pydantic 2.14.4 ·
pydantic-settings 2.16.3 · python-dotenv 1.2.4 · bcrypt 5.0.0 · pypdf 7.1.1 ·
numpy 2.5.5 · google-genai 3.6.1 · openai 3.57.0 · psycopg 3.3.9 ·
pytest 9.2.0 · pytest-cov 7.1.0 · pytest-mock 3.17.0 · ruff 0.17.6

**Conflict found & resolved:** `google-genai 3.6.1` requires
`tenacity>=8.2.3,<9.2.0`; PRD listed tenacity 9.2.1 → dropped the explicit pin
(retry implemented in `app/ai/retry.py` per PRD §19 anyway).

## V8 — Streamlit theming ⚠️ partial

**Finding:** `.streamlit/config.toml` sets a static light theme; runtime
light/dark switching inside a session is limited (Streamlit theme follows the
config/browser, `st.switch_theme` availability must be confirmed at M8).
Plan per PRD fallback: CSS variables react to `prefers-color-scheme`, Settings
toggle stored in `user_settings` and applied via CSS class where possible.

### V8b — Persistent-login cookie component ✅ (5 Dec 2026, PRD §10.1 item 5)

**Item:** "persistent login via a signed, HttpOnly-style cookie using a vetted
Streamlit cookie component **[VERIFY library suitability]**".

**Sources checked:**
- `extra-streamlit-components` — GitHub Mohamed-512/Extra-Streamlit-Components,
  PyPI release **0.1.81 uploaded 17 Aug 2025**, licence **MIT** (PyPI classifier
  `License :: OSI Approved :: MIT License`; free-text `license` field is empty),
  requires `streamlit>=1.40.1` (we pin 1.67.0). CookieManager is built on
  `universal-cookie` with a `getAll`/`set`/`delete` API.
- `streamlit-cookies` — PyPI **v0.0.1 (2022)**, no releases in 4 years → rejected
  as not maintained.
- Homemade signed cookie (itsdangerous/HMAC) → **rejected**: PRD §10.1 explicitly
  says "Do not implement homemade crypto".

**Finding / suitability verdict:** `extra-streamlit-components==0.1.81` is
**suitable** and pinned in `requirements.txt`. Verified end-to-end in a real
browser (`tests/e2e/test_persistent_login.py`, Playwright/Chromium, 5 Dec 2026):
register → `parhoai_session` cookie set + `sessions` row → reload stays logged
in → logout clears both → reload logged out → login persists again. 1 passed
(96 s).

**Known limits (documented, not blockers):**
1. JavaScript-set cookies **cannot be HttpOnly** — the PRD's wording is
   "HttpOnly-style": the cookie carries only an opaque 256-bit random token;
   the database stores its SHA-256 hash, so the cookie value alone is useless
   without the server row (no homemade crypto involved).
2. Component iframes execute their JS only while mounted, so cookie writes must
   not race an immediate `st.rerun()` — solved by deferring set/delete to the
   next run (`app/ui/cookies.py`, decision D27).
3. In AppTest (no browser) the component returns no value; the code degrades to
   session-only login, which is exactly the pre-M10 behaviour.

## V1 — Hackathon rules ⏳ (owner)

Not verifiable from public sources by the agent. Owner must paste official
requirements here before M9 (PRD §21).

## V9 — pypdf extraction quality ✅ (29 Nov 2026)

**Finding:** `pypdf==7.1.1` extracts text from generated fixture PDFs reliably and
preserves page numbering. Verified by `tests/unit/test_pdf.py` (page numbers, multi-page
counts, encrypted/corrupt/oversize rejection) and by a real end-to-end upload through the
Streamlit UI: a 3-page fixture PDF ran validating → extracting → validating → indexing →
*Embedding 2 chunks…* and only failed at the embedding step because no API key is set.

**Limits found:** pypdf returns no text for image-only pages, so scanned detection is
done by counting image XObjects (`app/pdf/extractor.py`) rather than trusting text
extraction — see `validate_text_presence`. Line-wrapped text arrives with hard newlines,
handled by `normalize_whitespace`.

---

## §18.5 manual QA status (3 Dec 2026)

**Offline subset: ✅ passed** — full row-by-row log with evidence in
[`DEVELOPMENT_PROGRESS.md` §4](DEVELOPMENT_PROGRESS.md) ("PRD §18.5 manual QA").
Covered: fresh register, 150-page PDF, size caps (1 MB cap + exact-10 MB boundary),
delete document, chat/summaries/quiz/study error paths with verbatim §17 messages,
settings save (DB-verified), delete account (+ cascade test), mobile viewport
(390 px × 6 pages, no overflow), API-key-removed rows. Two bugs found and fixed
(#13 retry/DB-failure, #14 empty assistant bubble).

**Live rows: ⏳ pending `GOOGLE_API_KEY`** — chat EN/Simple EN/Roman Urdu, follow-up and
not-found questions, summaries in all modes, quiz difficulties + results, study-mode
explanations, internet-disabled timing. This blocks **V5** (Roman Urdu quality eval) and
the **real-embedding half of V10** (retrieval threshold tuning), which need real model
output.

## V10 — Retrieval threshold tuning (harness) ⚠️ offline baseline done

**Script:** `scripts/eval_retrieval.py` (PRD §18.2 / §21) · **Date:** 4 Dec 2026

The eval runs the real `chunk_document` → embed → `retrieve` pipeline over a fixture
document (8 pages, known facts) with **20 Q/A pairs** (recall@5 ≥ 0.9) and **20
out-of-doc questions** (≥ 90% must fall below `MIN_SIMILARITY`, i.e. FR-CHAT-4's gate).
It sweeps `CHUNK_SIZE` ∈ {500, 1000, 1500} × `MIN_SIMILARITY` ∈ {0.15 … 0.55} and exits
non-zero unless some config meets both targets.

**Offline baseline (deterministic hashed bag-of-words embedder, no key — D16):**

| metric | result |
|---|---|
| recall@5 at every swept chunk size | **1.00 (20/20)** ✅ target ≥ 0.90 |
| out-of-doc below gate @ 0.35 | 0.70 — offline lexical scores are not embedding scores |
| out-of-doc below gate @ **0.45** | **0.95 (19/20)** ✅ target ≥ 0.90 |
| best offline config | `chunk_size=1000`, `MIN_SIMILARITY=0.45` (PASS, exit 0) |

**What this proves:** the harness itself (chunker, store, gate, metrics, CLI) works end
to end and gold facts survive chunking at all three sizes. **What it does not prove:**
the production default `MIN_SIMILARITY=0.35` — offline bag-of-words scores are lexical
overlap, not Gemini cosine similarity, so 0.45 offline ≠ 0.45 recommended.

**Remaining for V10 (needs `GOOGLE_API_KEY`):**
`python scripts/eval_retrieval.py --mode real` (or `--mode auto`), confirm both targets
at the defaults, and record the tuned `MIN_SIMILARITY` / `CHUNK_SIZE` here. Tests:
`tests/unit/test_eval_retrieval.py` (12 tests) keep the harness itself green in CI.
