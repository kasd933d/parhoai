# Screenshots

Captured **4 Dec 2026** from a local run (`streamlit run app/main.py`, port 8599)
with `scripts/capture_screenshots.py` — headless Chromium via Playwright, desktop
1280×800 @2x and mobile 390×844 @2x (PRD §21, §18.5).

| # | File | Screen | Status |
|---|---|---|---|
| 1 | `01-landing.png` | Landing page (hero + login) | ✅ |
| 2 | `02-dashboard.png` | Dashboard (metrics, quick actions, activity) | ✅ |
| 3 | `03-upload.png` | Upload / My Documents | ✅ |
| 4 | `04-chat.png` | Chat (with document selected) | ⚠️ offline — page captured; **live answers with citations need the API key** |
| 5 | `05-summaries.png` | Summaries | ⚠️ offline — empty state; **populated summary needs the API key** |
| 6 | `06-quizzes.png` | Quizzes | ⚠️ offline — setup tab; **quiz result needs the API key** |
| 7 | `07-study-mode.png` | Study Mode | ✅ |
| 8 | `08-settings.png` | Settings | ✅ |
| 9 | `09-mobile-dashboard.png` | Mobile viewport 390 px | ✅ |

**Still pending (need `GOOGLE_API_KEY`):** chat answer showing `Page N`
citations, a Roman Urdu answer, a populated summary, and a quiz result — the
four "AI content" shots required by PRD §21. Re-run after the live pass:

```powershell
.\.venv\Scripts\python.exe scripts\capture_screenshots.py
```

Credentials default to the offline-QA account (`QA_EMAIL`/`QA_PASSWORD` env vars
override). The account and data live only in the local git-ignored `parhoai.db`.
