# Deploying ParhoAI to Render + Neon

Single **Streamlit** app (no separate backend). This guide covers Render (app) +
Neon (PostgreSQL). Nothing here has been deployed yet — follow the steps when ready.

> **Rule:** never commit or paste secrets into the repo. All secret values are set
> in the Render dashboard (or your local `.env` for local runs). This file and
> `render.yaml` contain **variable names only**.

---

## 0. Prerequisites

- GitHub repo with this project (public — keep `.env` out of it; it is git-ignored).
- [Render account](https://render.com) (free tier works).
- [Neon project](https://neon.tech) with a branch (e.g. `production`) — already
  wired locally via `neon init` / `neon deploy`.
- Local quality gates green before you push:
  `pytest -m "not live" --cov=app --cov-fail-under=70`, `ruff check`,
  `ruff format --check`, `mypy app --ignore-missing-imports`.

---

## 1. Neon setup (already done locally — verify only)

1. `neon me` → logged in.
2. `neon init` / `neon deploy` pulled these variables into `.env`:
   - `DATABASE_URL` — **pooled** (host contains `-pooler`) → app runtime
   - `DATABASE_URL_UNPOOLED` — **direct** → Alembic migrations
   - `NEON_BRANCH`, `NEON_BRANCH_ID`, `NEON_FUNCTION_HOST_SUFFIX` (CLI metadata)
3. Both DB URLs must contain `sslmode=require` (enforced by the app; do not remove it).
4. Migrations already run against this branch: `alembic upgrade head`
   → `0001_initial` + `0002_sessions` (17 tables).

No pgvector needed — embeddings are stored as `LargeBinary` and scored with NumPy.

---

## 2. Render — create the service

**Option A (blueprint, recommended):**

1. Render Dashboard → **New** → **Blueprint** → connect the GitHub repo.
2. Render reads `render.yaml` (Python web service, pinned `pythonVersion: 3.13.7`,
   build `pip install -r requirements.txt`, health check `/_stcore/health`).
3. On first deploy Render prompts for every env var marked `sync: false` (below).

**Option B (dashboard, if not using the blueprint):**

| Setting | Value |
|---|---|
| Type | Web Service (Python) |
| Runtime | Python |
| Python version | 3.13.x (matches local 3.13.7) |
| Build command | `pip install -r requirements.txt` |
| Start command | `streamlit run app/main.py --server.address=0.0.0.0 --server.port=$PORT --server.headless=true` |
| Health check path | `/_stcore/health` (Streamlit built-in) |

The app **must** bind `0.0.0.0` and use `$PORT` — the start command above does both
(Render assigns `$PORT`; binding to `localhost` fails the health check).

### Environment variables (names only)

**Required:**

| Name | Notes |
|---|---|
| `APP_ENV` | set to `production` (turns on the fail-fast config gate) |
| `DATABASE_URL` | **pooled** Neon connection string, `sslmode=require` |
| `DATABASE_URL_UNPOOLED` | **direct** Neon connection string (migrations only) |
| `LLM_PROVIDER` | `gemini` \| `groq` \| `grok` |
| `LLM_MODEL` | generation model ID (config, not code) |
| `EMBEDDING_PROVIDER` | `gemini` \| `local` |
| `EMBEDDING_MODEL` | embedding model ID (e.g. `gemini-embedding-001`) |
| `GOOGLE_API_KEY` | required for Gemini embeddings (and Gemini LLM) |
| `XAI_API_KEY` | required when `LLM_PROVIDER=grok` |

**Conditional / optional:**

| Name | Notes |
|---|---|
| `GROQ_API_KEY` | only when `LLM_PROVIDER=groq` |
| `MAX_UPLOAD_MB`, `MAX_PAGES`, `MAX_DOCS_PER_USER` | limits; code defaults 10 / 150 / 5 |
| `AI_REQUESTS_PER_10_MIN`, `AI_REQUESTS_PER_DAY` | rate limits; defaults 20 / 100 |
| `SESSION_TTL_DAYS` | persistent-login lifetime; default 7 |
| `SECRET_KEY` | **not used** by the app (opaque session token, no signing) |

Copy the secret values from your local `.env` into Render's env var fields — never
into the repo.

---

## 3. One-time migration against Neon

Schema changes are applied with Alembic **once** per release (and after any new
migration). Use the **direct/unpooled** URL and a direct connection:

**Render Shell (Dashboard → your service → Shell):**

```bash
DATABASE_URL="$DATABASE_URL_UNPOOLED" alembic upgrade head
```

**Or locally (same thing we ran for this setup):**

```powershell
# PowerShell — override DATABASE_URL with the unpooled value for this one command
$env:DATABASE_URL = <value of DATABASE_URL_UNPOOLED from .env>
alembic upgrade head
```

`migrations/env.py` reads `DATABASE_URL` from settings, so the override is all that
is needed; the `postgres://` → `postgresql+psycopg://` scheme mapping and
`sslmode=require` are handled in `app/core/config.py`. Expected output ends with
`Running upgrade 0001_initial -> 0002_sessions` (fresh DB) or
`No such upgrade or downgrade`-style no-op when already at head.

> Run this **before** the first smoke test on a brand-new Neon branch. It is safe
> to re-run (Alembic tracks `alembic_version`).

---

## 4. Post-deploy smoke checklist

- [ ] Service shows **Live** on Render; health check `GET /_stcore/health` returns `ok`.
- [ ] Opening the app URL renders the ParhoAI landing page over **HTTPS** (no setup-error page —
      that means `APP_ENV`/LLM key config is correct).
- [ ] **Register** a throwaway user (e.g. `deploy.smoke@example.com`).
- [ ] **Upload a small PDF** (a few KB) → status reaches **Ready** (embedding call succeeded →
      `GOOGLE_API_KEY` + `DATABASE_URL` work).
- [ ] **Ask 1 question** in Chat → grounded answer with a `[p.N]` citation (LLM key works:
      `XAI_API_KEY`/`GROQ_API_KEY`/`GOOGLE_API_KEY` per provider).
- [ ] **Neon check:** rows exist for that user — `users`, `documents`, `chunks`,
      `chat_sessions`, `messages`, `usage_log`, `sessions`, `user_settings`.
- [ ] **Delete the throwaway user** (Settings → ❌ Delete account → type `DELETE`).
- [ ] **Orphan check in Neon:** `users` no longer contains the email and every child table
      has 0 dangling rows (`documents→users`, `chunks→documents`, `messages→chat_sessions`,
      `sessions→users`, …). `usage_log.user_id` becomes `NULL` by design (`ON DELETE SET NULL`
      analytics retention) — that is not an orphan.
- [ ] Confirm Render logs show no tracebacks; no secret values appear in logs.

---

## 5. What not to do

- Do **not** commit `.env`, `.env.local`, `.streamlit/secrets.toml`, or `.neon/`
  (all git-ignored; this repo is public).
- Do **not** run `npm run build` — `package.json`/`neon.ts` exist only because of the
  Neon CLI; this is not a Node project.
- Do **not** drop `sslmode=require` from either DB URL.
- Do **not** enable pgvector — not needed (binary embeddings + NumPy cosine).
