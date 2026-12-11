"""ParhoAI design system — the single shared stylesheet (PRD §11.1).

Everything visual lives here: colour/type/spacing/motion tokens plus every
custom component class (``ph-*``). ``app/main.py`` injects ``STYLES_CSS``
once per run via ``st.markdown``; no page defines its own CSS (SEC-8: static
CSS only — never combined with dynamic HTML).

Contrast: every text/background pair below was measured against WCAG AA
(4.5:1 normal text, 3:1 large text and UI borders) — see README §Accessibility.
Key pairs (light surface #FFFFFF / app background #F6F7FB):
  --ph-text        #0F172A  17.85:1 / 16.68:1
  --ph-text-muted  #475569   7.58:1 /  7.08:1
  white on primary #4F46E5    6.29:1
  hero gradient    #4338CA -> #0F766E, white >= 5.47:1 at every stop
  focus ring       #0F172A   16.68:1 (>= 3:1 required)

Motion policy: all animation/transition rules live inside
``@media (prefers-reduced-motion: no-preference)`` and a kill switch under
``prefers-reduced-motion: reduce`` makes everything static.
"""

from __future__ import annotations

# Text size setting (Settings page) -> value for --ph-text-scale.
# Stored in st.session_state only: user_settings has no column for it, and
# adding one would be a schema migration (see README §Accessibility).
TEXT_SIZE_SCALES: dict[str, str] = {
    "Normal": "1",
    "Large": "1.125",
    "Extra large": "1.25",
}


def text_size_css(selected: str | None = None) -> str:
    """Return the tiny override that scales root font size ("" = Normal)."""
    scale = TEXT_SIZE_SCALES.get(selected or "", "1")
    if scale == "1":
        return ""
    return f":root {{ --ph-text-scale: {scale}; }}"


STYLES_CSS = """/* ==========================================================================
   ParhoAI design system (PRD §11.1) — single shared stylesheet.
   Sections: 1 tokens · 2 base/type · 3 brand · 4 hero · 5 cards/metrics ·
   6 status · 7 controls · 8 navigation · 9 data · 10 feedback ·
   11 responsive · 12 motion · 13 accessibility.
   ========================================================================== */

/* ==========================================================================
   1. DESIGN TOKENS — colour, type, spacing, shape, motion, focus
   ========================================================================== */
:root {
  /* Brand — indigo → teal (unchanged identity) */
  --ph-primary: #4F46E5;          /* white on it: 6.29:1 */
  --ph-primary-strong: #4338CA;   /* white on it: 7.90:1 */
  --ph-primary-ink: #3730A3;      /* active nav text on soft bg: 8.88:1 */
  --ph-primary-soft: #EEF2FF;     /* active nav / soft fills */
  --ph-accent: #0F766E;           /* teal-700: 5.47:1 on white */
  --ph-accent-bright: #14B8A6;    /* decorative only, never behind text */

  /* Surfaces */
  --ph-bg: #F6F7FB;               /* soft light-grey app canvas */
  --ph-surface: #FFFFFF;          /* cards, panels */
  --ph-surface-soft: #F8FAFC;     /* hover fills, table headers */

  /* Text — all AA on both surfaces (17.85 / 7.58:1) */
  --ph-brand-ink: #0F172A;        /* wordmark: fixed dark ink, see §3 */
  --ph-text: #0F172A;
  --ph-text-muted: #475569;

  /* Lines */
  --ph-border: #E2E8F0;           /* decorative card/divider borders */
  --ph-border-strong: #64748B;    /* interactive controls: 4.76:1 on white */

  /* Status tints — ink on tint ≥ 8:1 each (§6) */
  --ph-success-bg: #DCFCE7;  --ph-success-ink: #14532D;  --ph-success-line: #86EFAC;
  --ph-warning-bg: #FEF3C7;  --ph-warning-ink: #78350F;  --ph-warning-line: #FCD34D;
  --ph-danger-bg: #FEE2E2;   --ph-danger-ink: #7F1D1D;   --ph-danger-line: #FCA5A5;
  --ph-info-bg: #E0E7FF;     --ph-info-ink: #312E81;     --ph-info-line: #A5B4FC;

  /* Shape */
  --ph-radius: 14px;          /* cards: within the 12–16px range */
  --ph-radius-sm: 10px;
  --ph-radius-pill: 999px;

  /* Spacing scale (4px base) */
  --sp-1: 4px;
  --sp-2: 8px;
  --sp-3: 12px;
  --sp-4: 16px;
  --sp-5: 24px;
  --sp-6: 32px;

  /* Elevation — soft layered depth */
  --ph-shadow: 0 1px 2px rgba(15, 23, 42, .06), 0 1px 3px rgba(15, 23, 42, .05);
  --ph-shadow-hover: 0 8px 20px rgba(15, 23, 42, .10);

  /* Type — one clean system stack (no web fonts, no CDN) */
  --ph-font: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue",
    Arial, sans-serif;
  --ph-mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  --ph-text-scale: 1;          /* Text size setting: 1 | 1.125 | 1.25 */

  /* Motion (applied only under prefers-reduced-motion: no-preference) */
  --ph-dur: 200ms;
  --ph-ease: cubic-bezier(.2, .7, .3, 1);

  /* Focus — 16.68:1 on the app background (≥ 3:1 required) */
  --ph-focus: #0F172A;
}

/* ==========================================================================
   2. BASE — page shell, typography scale, heading hierarchy
   ========================================================================== */
html {
  /* Base 16px; the Text size setting scales everything sized in rem */
  font-size: calc(16px * var(--ph-text-scale));
}
html, body {
  font-family: var(--ph-font);
  line-height: 1.5;
}
body {
  font-size: 1rem;
  color: var(--ph-text);
  background: var(--ph-bg);
  -webkit-font-smoothing: antialiased;
}

/* Headings: strong hierarchy, one h1 per page (see pages/ markup) */
h1 {
  font-size: 1.75rem;
  font-weight: 800;
  line-height: 1.25;
  letter-spacing: -.015em;
  color: var(--ph-text);
  margin: 0 0 var(--sp-3);
}
h2 {
  font-size: 1.25rem;
  font-weight: 700;
  line-height: 1.3;
  color: var(--ph-text);
  margin: var(--sp-5) 0 var(--sp-3);
}
h3 {
  font-size: 1.0625rem;
  font-weight: 700;
  line-height: 1.35;
  color: var(--ph-text);
  margin: var(--sp-4) 0 var(--sp-2);
}
h4, h5, h6 {
  font-size: 1rem;
  font-weight: 700;
  color: var(--ph-text);
  margin: var(--sp-4) 0 var(--sp-2);
}
p { margin: 0 0 var(--sp-3); }
strong { font-weight: 700; }

/* Streamlit captions: pinned to the AA muted token (never alpha-faded).
   Streamlit dims its caption wrapper with opacity: .6, which would drag
   #475569 down to 2.79:1 — force full opacity (measured via axe). */
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p {
  color: var(--ph-text-muted) !important;
  opacity: 1 !important;
}

/* ==========================================================================
   3. BRAND WORDMARK — ParhoAI
   "Parho" uses a FIXED dark ink token so it can never be lightened by an
   OS colour-scheme override (login-page bug: 1.23:1 -> 17.85:1 on white).
   ========================================================================== */
.ph-brand {
  font-size: 1.5rem;
  font-weight: 800;
  letter-spacing: -.02em;
  line-height: 1.2;
  color: var(--ph-brand-ink);
}
.ph-brand span { color: var(--ph-primary); }   /* "AI": 6.29:1 on white */
.ph-subtitle {
  color: var(--ph-text-muted);
  font-size: .9375rem;
  margin-top: .15rem;
}

/* ==========================================================================
   4. HERO — landing gradient (white text AA on every stop, see §1)
   ========================================================================== */
.ph-hero {
  background-image: linear-gradient(135deg, #4338CA 0%, #0F766E 100%);
  background-size: 180% 180%;
  background-position: 0% 0%;
  border-radius: var(--ph-radius);
  padding: clamp(1.5rem, 4vw, 2.75rem);
  color: #FFFFFF;
  margin-bottom: var(--sp-5);
  box-shadow: 0 12px 28px rgba(67, 56, 202, .22);
}
.ph-hero h1 {
  color: #FFFFFF;
  font-size: clamp(1.75rem, 4vw, 2.5rem);
  font-weight: 800;
  line-height: 1.18;
  letter-spacing: -.015em;
  margin: 0 0 var(--sp-4);
}
.ph-hero p {
  color: rgba(255, 255, 255, .96);
  font-size: 1.0625rem;
  line-height: 1.6;
  margin: 0;
}
.ph-hero ul { margin: var(--sp-4) 0 0; padding-left: 1.15rem; }
.ph-hero li {
  color: rgba(255, 255, 255, .96);
  line-height: 1.55;
  font-size: 1rem;
  margin-bottom: var(--sp-2);
}
.ph-hero strong { color: #FFFFFF; }

/* ==========================================================================
   5. CARDS — surfaces, metrics (stat row), quick actions
   ========================================================================== */
.ph-card {
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius);
  box-shadow: var(--ph-shadow);
  padding: var(--sp-5);
}
.ph-card h2, .ph-card h3, .ph-card h4 { margin-top: 0; }

/* Dashboard stat cards (values come from real queries only — no placeholders) */
.ph-metric {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  justify-content: space-between;
  min-height: 104px;
}
.ph-metric .ph-metric-label {
  font-size: .8125rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: .05em;
  color: var(--ph-text-muted);        /* 7.58:1 on white */
}
.ph-metric .ph-metric-value {
  font-size: 2rem;
  font-weight: 800;
  line-height: 1.1;
  color: var(--ph-primary-strong);    /* 7.90:1 on white */
  font-variant-numeric: tabular-nums;
}

/* Quick-action tiles */
.ph-action {
  display: block;
  width: 100%;
  text-align: left;
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius);
  box-shadow: var(--ph-shadow);
  padding: var(--sp-4);
  cursor: pointer;
  text-decoration: none;
  color: var(--ph-text);
  min-height: 44px;                    /* NFR-5 tap target */
}
.ph-action .ph-action-icon { font-size: 1.5rem; }
.ph-action .ph-action-title { font-weight: 700; margin-top: var(--sp-2); }
.ph-action .ph-action-sub {
  font-size: .875rem;
  color: var(--ph-text-muted);         /* 7.08:1 on bg */
}

/* Two-column utility grids (responsive) */
.ph-grid-2 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: var(--sp-4);
}
.ph-grid-3 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: var(--sp-4);
}

/* Page titles (h1 in pages/ markup) */
.ph-page-title {
  font-weight: 800;
  letter-spacing: -.015em;
  color: var(--ph-text);
  margin: 0 0 var(--sp-2);
}

/* ==========================================================================
   6. STATUS — badges, chips, citations (text + colour, never colour alone)
   ========================================================================== */
.ph-badge {
  display: inline-block;
  padding: 2px 10px;
  border-radius: var(--ph-radius-pill);
  font-size: .78rem;
  font-weight: 700;
  border: 1px solid transparent;
  white-space: nowrap;
}
.ph-badge-success {
  background: var(--ph-success-bg);
  color: var(--ph-success-ink);        /* 8.30:1 */
  border-color: var(--ph-success-line);
}
.ph-badge-warning {
  background: var(--ph-warning-bg);
  color: var(--ph-warning-ink);        /* 8.15:1 */
  border-color: var(--ph-warning-line);
}
.ph-badge-danger {
  background: var(--ph-danger-bg);
  color: var(--ph-danger-ink);         /* 8.20:1 */
  border-color: var(--ph-danger-line);
}
.ph-badge-info {
  background: var(--ph-info-bg);
  color: var(--ph-info-ink);           /* 9.27:1 */
  border-color: var(--ph-info-line);
}
.ph-badge-muted {
  background: var(--ph-bg);
  color: var(--ph-text-muted);         /* 7.08:1 */
  border-color: var(--ph-border);
}

.ph-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: var(--ph-bg);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius-pill);
  padding: 3px 12px;
  font-size: .82rem;
  color: var(--ph-text-muted);
}

/* Source citation chips under chat answers */
.ph-source-chip {
  display: inline-block;
  background: var(--ph-info-bg);
  color: #3730A3;                      /* 8.06:1 */
  border: 1px solid var(--ph-info-line);
  border-radius: var(--ph-radius-pill);
  padding: 2px 10px;
  margin: 2px 4px 2px 0;
  font-size: .78rem;
  font-weight: 700;
  cursor: pointer;
}

/* ==========================================================================
   7. CONTROLS — buttons, inputs, labels, tabs (≥44px, clear hover/focus)
   ========================================================================== */
button,
[data-testid^="stBaseButton"] {
  font-family: inherit;
  font-size: .9375rem;
  font-weight: 600;
  min-height: 44px !important;         /* 44px touch target (NFR-5); beats Streamlit's 40px */
  border-radius: var(--ph-radius-sm);
}
button[kind^="primary"] {
  background: var(--ph-primary);
  border: 1px solid var(--ph-primary);
  color: #FFFFFF;                      /* 6.29:1 */
}
button[kind^="secondary"] {
  background: var(--ph-surface);
  border: 1px solid var(--ph-border-strong);  /* 4.76:1 control border */
  color: var(--ph-text);               /* 17.85:1 */
}
button:disabled {
  opacity: .6;
  cursor: not-allowed;
}

/* Text inputs / textareas / selects — real 3:1+ control borders */
[data-testid="stTextInputRootElement"],
[data-testid="stTextAreaRootElement"],
[data-baseweb="select"],
[data-baseweb="input"],
[data-baseweb="textarea"] {
  border-color: var(--ph-border-strong) !important;
  border-radius: var(--ph-radius-sm);
  background: var(--ph-surface);
}
input, textarea, select {
  font-family: inherit;
  font-size: 1rem;                      /* ≥16px: AA size, no iOS zoom */
  color: var(--ph-text);
}
[data-testid="stTextInputField"],
textarea {
  min-height: 44px;                     /* touch target */
}
[data-testid="stWidgetLabel"] {
  font-weight: 600;
  font-size: .9375rem;
  color: var(--ph-text);
}

/* Tabs: selected = weight + colour + underline indicator (never colour alone) */
[role="tab"] {
  min-height: 44px;
  font-size: .9375rem;
  font-weight: 600;
  color: var(--ph-text-muted);
}
[role="tab"][aria-selected="true"] {
  color: var(--ph-primary-strong);
  font-weight: 800;
}

/* File uploader dropzone (Documents page) */
[data-testid="stFileUploaderDropzone"] {
  border: 2px dashed var(--ph-border-strong);
  border-radius: var(--ph-radius);
  background: var(--ph-surface);
  min-height: 120px;
}
[data-testid="stFileUploaderDropzone"]:hover {
  border-color: var(--ph-primary);
  background: var(--ph-primary-soft);
}

/* Chat input */
[data-testid="stChatInput"] {
  background: var(--ph-surface);
  border: 1px solid var(--ph-border-strong);
  border-radius: 16px;
}

/* ==========================================================================
   8. NAVIGATION — sidebar (text labels; active = bar + weight + tint)
   ========================================================================== */
[data-testid="stSidebarNav"] [data-testid="stSidebarNavLink"] {
  display: flex;
  align-items: center;
  gap: .5rem;
  min-height: 44px;
  padding: .5rem .75rem;
  border-radius: var(--ph-radius-sm);
  color: var(--ph-text);                /* 17.85:1 on white */
  font-size: .9375rem;
  font-weight: 500;
  text-decoration: none;
}
[data-testid="stSidebarNav"] [data-testid="stSidebarNavLink"] p {
  color: inherit;
  margin: 0;
}
[data-testid="stSidebarNav"] [data-testid="stSidebarNavLink"][aria-current="page"] {
  background: var(--ph-primary-soft);
  color: var(--ph-primary-ink);         /* 8.88:1 on the soft tint */
  font-weight: 800;                     /* weight + bar + tint: not colour alone */
  box-shadow: inset 3px 0 0 0 var(--ph-primary);
}

/* ==========================================================================
   9. DATA — dataframe/table header contrast + rhythm
   ========================================================================== */
[data-testid="stDataFrame"] {
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius-sm);
  background: var(--ph-surface);
  overflow: hidden;
}
[data-testid="stDataFrameHeader"] {
  background: var(--ph-surface-soft) !important;
}
[data-testid="stDataFrameHeader"],
[data-testid="stDataFrameHeader"] * {
  color: var(--ph-text) !important;      /* 16.3:1 on the header tint */
  font-weight: 700;
}
[data-testid="stDataFrameRow"] *,
[data-testid="stDataFrameCell"] * {
  color: var(--ph-text);
}

/* Streamlit st.metric (Settings usage counts) */
[data-testid="stMetricValue"] {
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  color: var(--ph-primary-strong);       /* 7.90:1 on white */
}
[data-testid="stMetricLabel"] {
  font-size: .8125rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: .05em;
  color: var(--ph-text-muted);           /* 7.58:1 */
}

/* ==========================================================================
   10. FEEDBACK — empty states, notices, progress, chat
   ========================================================================== */
.ph-empty {
  text-align: center;
  padding: var(--sp-6) var(--sp-4);
  border: 1px dashed var(--ph-border-strong);   /* visible 4.76:1 outline */
  border-radius: var(--ph-radius);
  background: var(--ph-surface);
}
.ph-empty .ph-empty-icon { font-size: 2.5rem; }
.ph-empty h2 { margin: var(--sp-3) 0 var(--sp-2); }
.ph-empty p {
  color: var(--ph-text-muted);
  max-width: 48ch;
  margin: 0 auto var(--sp-4);
}

.ph-progress-track {
  background: var(--ph-border);
  border-radius: var(--ph-radius-pill);
  height: 8px;
  overflow: hidden;
}
.ph-progress-fill {
  background: linear-gradient(90deg, var(--ph-primary), var(--ph-accent));
  height: 100%;
  border-radius: var(--ph-radius-pill);
}
.ph-ring-value { font-weight: 700; fill: var(--ph-text); }

.ph-chat-answer p { margin-bottom: .6rem; }
.ph-chat-sources { margin-top: var(--sp-2); }
.ph-not-found {
  background: var(--ph-warning-bg);
  border: 1px solid var(--ph-warning-line);
  border-radius: var(--ph-radius);
  padding: var(--sp-3) var(--sp-4);
  color: var(--ph-warning-ink);          /* 8.15:1 */
}

/* ==========================================================================
   11. RESPONSIVE — PRD §11.4: tables become card lists below 640px
   (tests/ui/test_pages.py asserts these class names — do not rename)
   ========================================================================== */
.ph-mobile-cards { display: none; }
@media (max-width: 639px) {
  [data-testid="stDataFrame"] { display: none !important; }
  .ph-mobile-cards {
    display: flex;
    flex-direction: column;
    gap: var(--sp-2);
  }
}
.ph-hist-card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius);
  padding: var(--sp-3) var(--sp-4);
  box-shadow: var(--ph-shadow);
}
.ph-hist-when { color: var(--ph-text-muted); font-size: .8rem; }
.ph-hist-doc { font-weight: 600; color: var(--ph-text); }
.ph-hist-score { color: var(--ph-primary-strong); font-weight: 700; }

/* ==========================================================================
   12. MOTION — entrance + hover lift, 150–400ms.
   EVERY rule in this section is guarded: no-preference only. Under
   prefers-reduced-motion (or the kill switch in §13) everything is static.
   ========================================================================== */
@media (prefers-reduced-motion: no-preference) {
  @keyframes ph-fade-up {
    from { opacity: 0; transform: translateY(12px); }
    to { opacity: 1; transform: translateY(0); }
  }
  @keyframes ph-sweep {                 /* one-shot gradient shimmer */
    from { background-position: 100% 100%; }
    to { background-position: 0% 0%; }
  }

  /* Gentle scroll-in-style reveal on page load (300–380ms) */
  .ph-hero {
    animation:
      ph-fade-up 380ms var(--ph-ease) both,
      ph-sweep 1100ms ease-out 250ms 1 backwards;
  }
  .ph-card, .ph-hist-card, .ph-empty {
    animation: ph-fade-up 300ms var(--ph-ease) both;
  }

  /* Transitions + hover lift (cards, buttons, nav) */
  .ph-card, .ph-action, .ph-hist-card, button,
  [data-testid="stSidebarNavLink"] {
    transition:
      transform var(--ph-dur) var(--ph-ease),
      box-shadow var(--ph-dur) var(--ph-ease),
      background-color 160ms ease,
      border-color 160ms ease,
      color 160ms ease;
  }
  .ph-card:hover, .ph-action:hover {
    transform: translateY(-3px);
    box-shadow: var(--ph-shadow-hover);
  }
  button:hover:not(:disabled) {
    transform: translateY(-1px);
  }
  [data-testid="stSidebarNavLink"]:hover {
    background: var(--ph-surface-soft);
    transform: translateX(2px);
  }
}

/* ==========================================================================
   13. ACCESSIBILITY — focus rings, reduced motion, screen-reader helper
   ========================================================================== */
/* 3px focus outline (16.68:1 vs page surfaces; ≥3:1 required) on every
   interactive element: buttons, links, inputs, tabs, sidebar items. */
button:focus-visible,
a:focus-visible,
input:focus-visible,
select:focus-visible,
textarea:focus-visible,
[role="tab"]:focus-visible,
[role="button"]:focus-visible,
[role="radio"]:focus-visible,
[role="checkbox"]:focus-visible,
[role="menuitem"]:focus-visible,
[tabindex]:focus-visible {
  outline: 3px solid var(--ph-focus) !important;
  outline-offset: 2px;
}
/* Inputs: ring the whole field, not just the raw <input> */
[data-testid="stTextInputRootElement"]:focus-within,
[data-testid="stTextAreaRootElement"]:focus-within {
  outline: 3px solid var(--ph-focus);
  outline-offset: 2px;
}

/* Kill switch: reduced motion = fully static, no exceptions. */
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation: none !important;
    transition: none !important;
  }
}

/* Screen-reader-only text (already emitted by components) */
.ph-visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
"""
