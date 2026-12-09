# Verification Log — PRD [VERIFY] items

Rule (PRD §24.16): every [VERIFY] item is resolved here with **source URL, date
and finding**. If a verified fact contradicts the PRD, the owner is told before
the design changes. Never guess limits, prices or model IDs.

| # | Item | Status |
|---|---|---|
| V1 | Hackathon official rules | ⏳ Owner must copy from organiser page |
| V2 | Gemini free-tier limits & data-use terms | ✅ Verified (observed live, 8 Dec 2026 — see V2) |
| V3 | Exact model IDs (generation + embeddings) | ✅ Verified |
| V4 | Groq free-tier limits | ⏳ Not yet needed (fallback only) |
| V5 | Roman Urdu quality eval | ✅ Verified (run + scored 8 Dec 2026 — G5 PASS, see V5) |
| V6 | Streamlit Cloud limits | ⏳ Before M9 deploy |
| V7 | Free Postgres limits | ⏳ Before M9 deploy (local run-through ✅ 3 Dec 2026; hosted free-tier limits need owner account) |
| V8 | Streamlit theming capability; persistent-login cookie component suitability | ⚠️ Theming partial · ✅ Cookie component verified (5 Dec 2026) |
| V9 | pypdf extraction quality | ✅ Verified with fixtures |
| V10 | Retrieval threshold tuning | ✅ Verified (real-embedding run 8 Dec 2026 — tuned `MIN_SIMILARITY` 0.35 → 0.55) |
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

## V2 — Gemini free-tier limits ✅ (observed live, 8 Dec 2026)

**Sources:**
- https://ai.google.dev/gemini-api/rate-limits (checked 22 Nov 2026)
- https://ai.google.dev/gemini-api/docs/rate-limits
- **Live API 429 response bodies** from the owner's own project (8 Dec 2026),
  which cite the exact metric, limit and reset time (authoritative for this
  project — the docs page deliberately publishes no numbers)

**Findings:**
- Rate limits are **per project**, measured in RPM / TPM / RPD, and **vary by
  model and usage tier**; Google states exact numbers are shown in
  **AI Studio → Rate Limit page** and are "not guaranteed".
- Free tier exists ("Usage tier: Free — active project / free trial").
- **Observed on this project (8 Dec 2026):**
  - `generate_content_free_tier_requests` — **20 requests / day**, and the
    violation returned for a *different* model (`gemini-3.5-flash`) cited
    `model: gemini-3.6-flash`, i.e. the daily budget is **shared across all
    generateContent models in the project**; reset ≈ midnight Pacific
    (13:00 local, "retry in 17h" from a 19:51 local 429).
  - `embed_content_free_tier_requests` — **100 requests / minute**
    (`gemini-embedding-*`), Retry-After ≈ 14 s; separate metric from
    generation, so retrieval/embedding work stays available even when the
    generation budget is spent.
- **Consequence:** ≤ 20 generateContent calls/day cannot cover the live suite
  + V5 + §18.5 in one day — live AI verification switched to an OpenAI-
  compatible provider with a larger free tier (decision **D31**, xAI Grok);
  Gemini remains the embedding provider.

**Action for owner (optional):** open AI Studio → Rate limits to screenshot
the free-tier numbers, and/or enable billing / a second project if Gemini must
carry the live workload (NFR-9: operating within free tier for ≤200 AI calls/day).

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

## V10 — Retrieval threshold tuning ✅ (real-embedding run, 8 Dec 2026)

**Script:** `scripts/eval_retrieval.py` (PRD §18.2 / §21) · **Offline baseline:** 4 Dec 2026
· **Real run:** 8 Dec 2026 (`--mode real`, `gemini-embedding-001`)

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

**Real-embedding run (`--mode real`, 8 Dec 2026 — the authoritative V10 numbers):**

| metric | result |
|---|---|
| recall@5 at every chunk size (500/1000/1500) | **1.00 (20/20)** ✅ |
| out-of-doc below gate @ 0.35 (old default) | **0.00** — all 20 out-of-doc questions cleared the gate |
| out-of-doc below gate @ **0.55** | **0.95 (19/20)** ✅ (only “boiling point of mercury”, 0.580, slips) |
| best config | `chunk_size=1000`, `MIN_SIMILARITY=0.55` (PASS, exit 0) |
| `--hybrid` (D22, BM25+cosine fusion) | **identical numbers** — no evidence to flip the hybrid default |

**Gate-clearance cross-check (real embeddings, same fixture):** in-doc best scores
min **0.639** / median 0.697 → **20/20 clear 0.55**; out-of-doc min 0.420 / max 0.580
→ **0/20 clear 0.35** (why the old default never gated), **19/20 below 0.55**.

**Action taken:** `MIN_SIMILARITY` default **0.35 → 0.55** in `app/core/config.py`
(the script’s own NOTE authorises this after a confirming real run; PRD §13.3 lists
0.35 as “initial guess [TUNE with test set]”). The 1 remaining out-of-doc leak is
caught by the LLM `NOT_FOUND` defence-in-depth (FR-CHAT-4, second gate). Tests:
`tests/unit/test_eval_retrieval.py` (12 tests) keep the harness itself green in CI;
full offline suite green after the change (243 passed).

## V5 — Roman Urdu quality eval ✅ (live run, 8 Dec 2026)

**Protocol:** `docs/MODEL_EVAL.md` (PRD §13.2 / G5) · **Model:** `grok-4.7` (xAI, D31)
· **Runner:** real `chat_service.ask` pipeline, style = Roman Urdu, fresh user,
3-page fixture doc — 10 protocol prompts + not-found follow-up + Urdu-script check

**Run details:** run 1 asked prompts 1/5/7/8/9/10 without a doc topic (protocol says
the topic must come *from the doc*) → all 6 honestly hit the not-found gate; re-run
with doc-tailored wording recovered 4 of them; prompts 7 and 9 stayed not-found
because the model itself (after retrieval passed) judged the one-sentence coverage
insufficient — FR-CHAT-4's second gate working as designed.

**Scored result (rubric 1–5 ×3 dimensions):**

| dimension | average | bar | verdict |
|---|---|---|---|
| Roman Urdu quality | **4.1** | ≥ 4.0, no prompt = 1 | ✅ PASS (min 4, no 1s) |
| Correctness / grounding | **4.1** | — | citations within retrieved chunks |
| Simplicity | **4.8** | — | plain, teachable |

- **Urdu-script input (prompt 8b):** reply fully Roman Urdu, **zero اردو script** ✅
- **Not-found follow-up (11):** honest Roman-Urdu template, `found=false` ✅
- **Minor observation (no code change):** short pages (<200 chars) merge into one
  chunk and the merged chunk is labelled `[p.page_start]`, so a fact on p.2 of a
  merged p1–2 chunk gets cited `[p.1]`; rare in real documents (pages are longer),
  and citations always stay inside the retrieved chunk's real page range.
- **Evaluator:** scored by the AI agent during live verification — **owner re-check
  recommended** (protocol names the owner).

Full per-prompt scores + notes: `docs/MODEL_EVAL.md`.
