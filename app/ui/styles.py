"""ParhoAI design system — the single shared stylesheet (PRD §11.1).

Dark "digital agency" identity: pure-black canvas, huge uppercase display
headlines, small monospace HUD labels and an acid-lime accent. Only the
structure and mood of the reference site are borrowed — every word, number
and colour below is ParhoAI's own.

Contrast (WCAG AA: 4.5:1 normal text, 3:1 large text & UI borders), measured
against each surface it appears on:

  token / value        on #000000   on #0A0A0A   on #111111
  -------------------  -----------  -----------  ----------
  --ph-text    #F5F5F5    19.26:1      18.16:1      17.32:1
  --ph-text-muted #A3A3A3  8.32:1       7.85:1       7.48:1
  --ph-lime    #C6FF3D    17.77:1      16.76:1      15.98:1   (black on lime: 17.77:1)
  --ph-border-strong #6B6B6B 3.94:1     3.72:1       3.54:1   (interactive borders)
  status ink on its dark tint: success 9.87:1, warning 10.19:1,
  danger 6.47:1, info 9.69:1 (all >= 4.5:1)

  --ph-border #2A2A2A is 1.46:1: decorative outlines only — card identity
  never depends on it (text and fill always carry the meaning).

Motion policy: every animation/transition lives inside
``@media (prefers-reduced-motion: no-preference)``; a kill switch under
``prefers-reduced-motion: reduce`` — plus the in-app Motion setting, see
``motion_css`` — makes everything static.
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

# In-app Motion setting (Settings page) -> kill switch for animations.
MOTION_CHOICES: tuple[str, ...] = ("Full motion", "Reduced motion")


def text_size_css(selected: str | None = None) -> str:
    """Return the tiny override that scales root font size ("" = Normal)."""
    scale = TEXT_SIZE_SCALES.get(selected or "", "1")
    if scale == "1":
        return ""
    return f":root {{ --ph-text-scale: {scale}; }}"


def motion_css(selected: str | None = None) -> str:
    """Return the in-app reduced-motion kill switch ("" = full motion).

    Appended after ``STYLES_CSS`` so it wins the cascade: when a user picks
    "Reduced motion" in Settings every animation and transition is switched
    off for the session, mirroring ``prefers-reduced-motion: reduce``.
    """
    if (selected or "Full motion") == "Reduced motion":
        return "*,*::before,*::after{animation:none!important;transition:none!important;}"
    return ""


STYLES_CSS = """/* ==========================================================================
   ParhoAI design system (PRD §11.1) — single shared stylesheet.
   Sections: 1 tokens · 2 base/type · 3 brand · 4 landing · 5 cards ·
   6 status · 7 controls · 8 navigation · 9 data · 10 feedback ·
   11 responsive · 12 motion · 13 accessibility.
   ========================================================================== */

/* ==========================================================================
   1. DESIGN TOKENS — colour, type, spacing, shape, motion, focus
   ========================================================================== */
:root {
  /* Canvas + surfaces */
  --ph-bg: #000000;               /* page: pure black */
  --ph-bg-2: #0A0A0A;             /* sidebar, chips, secondary panels */
  --ph-surface: #111111;          /* cards, panels, forms */
  --ph-surface-soft: #171717;     /* hover fills, table headers */

  /* Text — AA on every surface (see module docstring for measurements) */
  --ph-text: #F5F5F5;
  --ph-text-muted: #A3A3A3;

  /* Lines */
  --ph-border: #2A2A2A;           /* decorative card outlines (1.46:1) */
  --ph-border-strong: #6B6B6B;    /* interactive controls: >= 3:1 everywhere */

  /* Accent — acid lime: fills, display numbers, borders, focus rings */
  --ph-lime: #C6FF3D;             /* 17.77:1 on black */
  --ph-lime-ink: #000000;         /* text on lime fills (17.77:1) */
  --ph-lime-hot: #D6FF63;         /* primary button hover */
  --ph-primary: #C6FF3D;          /* alias: theme primaryColor + legacy var() uses */
  --ph-primary-soft: #16210A;     /* soft lime tint (rare, never behind text) */

  /* Status ink on dark tints — text/icon always present, never colour alone */
  --ph-success-ink: #4ADE80;  --ph-success-bg: #0B1F14;   /*  9.87:1 */
  --ph-warning-ink: #FBBF24;  --ph-warning-bg: #241B06;   /* 10.19:1 */
  --ph-danger-ink: #F87171;   --ph-danger-bg: #2A0F0F;    /*  6.47:1 */
  --ph-info-ink: #93C5FD;     --ph-info-bg: #0E1A2B;      /*  9.69:1 */

  /* Shape */
  --ph-radius: 18px;
  --ph-radius-sm: 12px;
  --ph-radius-pill: 999px;

  /* Spacing scale (4px base) */
  --sp-1: 4px;
  --sp-2: 8px;
  --sp-3: 12px;
  --sp-4: 16px;
  --sp-5: 24px;
  --sp-6: 32px;

  /* Elevation — deep lift on a black canvas (hover only) */
  --ph-shadow: 0 10px 30px rgba(0, 0, 0, .45);
  --ph-shadow-hover: 0 16px 40px rgba(0, 0, 0, .65);

  /* Type — system stacks only: no web fonts, no CDN, no new requests */
  --ph-font: "Source Sans", system-ui, -apple-system, "Segoe UI", Roboto,
    "Helvetica Neue", Arial, sans-serif;
  --ph-display: "Arial Black", "Avenir Next", "Segoe UI", system-ui, sans-serif;
  --ph-mono: ui-monospace, "SF Mono", "Cascadia Mono", Menlo, Consolas,
    "Liberation Mono", monospace;
  --ph-text-scale: 1;             /* Text size setting: 1 | 1.125 | 1.25 */

  /* Motion (applied only under prefers-reduced-motion: no-preference) */
  --ph-dur: 200ms;
  --ph-ease: cubic-bezier(.2, .7, .3, 1);

  /* Focus — 3px lime ring: 17.77:1 on every surface (>= 3:1 required) */
  --ph-focus: #C6FF3D;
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

/* Headings: uppercase display type, one h1 per page (see pages/ markup).
   The [data-testid] half of each selector out-specifies Streamlit's own
   heading styles; the body-level <style> tag wins any specificity tie. */
h1, [data-testid="stMarkdownContainer"] h1 {
  font-family: var(--ph-display);
  font-size: clamp(1.75rem, 3vw, 2.5rem);
  font-weight: 900;
  line-height: 1.08;
  letter-spacing: -.02em;
  text-transform: uppercase;
  color: var(--ph-text);
  margin: 0 0 var(--sp-3);
}
h2, [data-testid="stMarkdownContainer"] h2 {
  font-family: var(--ph-display);
  font-size: clamp(1.25rem, 2vw, 1.6rem);
  font-weight: 900;
  line-height: 1.16;
  letter-spacing: -.01em;
  text-transform: uppercase;
  color: var(--ph-text);
  margin: var(--sp-5) 0 var(--sp-3);
}
h3, [data-testid="stMarkdownContainer"] h3 {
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
a { color: var(--ph-lime); text-underline-offset: 3px; }
hr { border: 0; border-top: 1px solid var(--ph-border); margin: var(--sp-5) 0; }
code, pre { font-family: var(--ph-mono); }
::selection { background: var(--ph-lime); color: var(--ph-lime-ink); }

/* Streamlit captions: pinned to the AA muted token (never alpha-faded).
   Streamlit dims its caption wrapper with opacity: .6, which would drag
   #A3A3A3 down to ~4.6:1 — force full opacity (measured via axe). */
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p {
  color: var(--ph-text-muted) !important;
  opacity: 1 !important;
}

/* Inline SVG line-icon set (components.icon) — aria-hidden in the markup. */
.ph-icon {
  display: inline-block;
  vertical-align: -.15em;
  flex-shrink: 0;
}

/* ==========================================================================
   3. BRAND WORDMARK — ParhoAI (styled once; sidebar holds the only copy)
   ========================================================================== */
.ph-brand {
  font-family: var(--ph-display);
  font-size: 1.3rem;
  font-weight: 900;
  letter-spacing: -.01em;
  text-transform: uppercase;
  line-height: 1.15;
  color: var(--ph-text);          /* 19.26:1 on black */
  margin: 0;
}
.ph-brand span { color: var(--ph-lime); }   /* "AI": 17.77:1 on black */
.ph-subtitle {
  color: var(--ph-text-muted);
  font-size: .9375rem;
  margin-top: .15rem;
}
/* Mono eyebrow above each page title (page headers carry no second wordmark) */
.ph-eyebrow {
  font-family: var(--ph-mono);
  font-size: .72rem;
  font-weight: 500;
  letter-spacing: .18em;
  text-transform: uppercase;
  color: var(--ph-text-muted);    /* 8.32:1 */
  margin: 0 0 var(--sp-2);
}

/* ==========================================================================
   4. LANDING — hero, numbers, features, marquee, CTA, footer
   ========================================================================== */
.ph-hero {
  position: relative;
  padding: clamp(1.25rem, 4vw, 3rem) 0 clamp(1.5rem, 3vw, 2.5rem);
  border-bottom: 1px solid var(--ph-border);
}
.ph-hero > *:not(.ph-blob) { position: relative; z-index: 1; }
.ph-hero h1 {
  font-size: clamp(2.5rem, 8vw, 7rem);
  line-height: .96;
  letter-spacing: -.03em;
  margin: .5rem 0 var(--sp-4);
}
.ph-hero-sub {
  font-size: clamp(1rem, 1.4vw, 1.25rem);
  line-height: 1.6;
  color: var(--ph-text-muted);    /* 8.32:1 on black */
  max-width: 62ch;
  margin: 0 0 var(--sp-4);
}

/* Small monospace "HUD" labels */
.ph-hud {
  font-family: var(--ph-mono);
  font-size: .75rem;
  font-weight: 500;
  letter-spacing: .16em;
  text-transform: uppercase;
  color: var(--ph-text-muted);
  margin: 0;
}
.ph-hud--lime { color: var(--ph-lime); }   /* 17.77:1 */

/* A few decorative lime shapes (float under no-preference only) */
.ph-blob {
  position: absolute;
  border-radius: 50%;
  border: 1px solid var(--ph-lime);
  opacity: .55;
  pointer-events: none;
  z-index: 0;
}
.ph-blob-1 {
  width: clamp(70px, 9vw, 130px);
  height: clamp(70px, 9vw, 130px);
  top: clamp(1rem, 5vw, 3.5rem);
  right: clamp(.5rem, 3vw, 3rem);
  /* Photo circle: clip the image to the ring, full strength (the ring keeps
     its pre-photo 55% weight via border-color instead of opacity). */
  box-sizing: border-box;
  overflow: hidden;
  opacity: 1;
  border-color: rgba(198, 255, 61, .55);
}
/* Specificity: beat Streamlit's `.st-emotion-cache-* img { object-fit:
   scale-down }` (0,1,1) — these need (0,2,0) or the photos letterbox. */
.ph-hero .ph-hero-photo {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;      /* fills the circle, no distortion, no layout shift */
  border-radius: 50%;
}
.ph-blob-2 {
  width: 14px;
  height: 14px;
  background: var(--ph-lime);
  border: 0;
  opacity: .9;
  top: 58%;
  right: clamp(2rem, 12vw, 9rem);
}
.ph-blob-3 {
  width: 34px;
  height: 34px;
  border-color: var(--ph-text-muted);
  opacity: .45;
  top: auto;
  bottom: 14%;
  right: clamp(6rem, 22vw, 20rem);
}

/* Editorial section rhythm (sections are separate st.markdown blocks) */
.ph-section {
  padding: clamp(2.25rem, 5vw, 4.5rem) 0;
  border-bottom: 1px solid var(--ph-border);
}
.ph-section-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: var(--sp-4);
  flex-wrap: wrap;
  margin-bottom: clamp(1.25rem, 3vw, 2.25rem);
}
.ph-section-head h2 { margin: 0; }
.ph-section-index {
  font-family: var(--ph-mono);
  font-size: .72rem;
  font-weight: 700;
  letter-spacing: .16em;
  text-transform: uppercase;
  color: var(--ph-lime);          /* 17.77:1 */
  white-space: nowrap;
}

/* PARHOAI IN NUMBERS — large lime figures (values verified in code) */
.ph-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr));
  gap: clamp(.75rem, 2vw, 1.25rem);
}
.ph-stat {
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius);
  padding: clamp(1.1rem, 2.5vw, 1.75rem);
}
.ph-stat-value {
  font-family: var(--ph-display);
  font-weight: 900;
  font-size: clamp(2.75rem, 6vw, 4.5rem);
  line-height: 1;
  letter-spacing: -.03em;
  color: var(--ph-lime);          /* 15.98:1 on the card */
  font-variant-numeric: tabular-nums;
}
.ph-stat-label {
  font-family: var(--ph-mono);
  font-size: .72rem;
  font-weight: 700;
  letter-spacing: .16em;
  text-transform: uppercase;
  color: var(--ph-text);          /* 17.32:1 on the card */
  margin-top: .8rem;
}
.ph-stat-note {
  font-size: .875rem;
  line-height: 1.5;
  color: var(--ph-text-muted);    /* 7.48:1 on the card */
  margin: .45rem 0 0;
}

/* HOW IT HELPS — numbered feature blocks */
.ph-features {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr));
  gap: clamp(.75rem, 2vw, 1.25rem);
}
.ph-feature {
  display: flex;
  flex-direction: column;
  gap: .5rem;
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius);
  padding: clamp(1.1rem, 2.5vw, 1.75rem);
}
.ph-feature-num {
  font-family: var(--ph-mono);
  font-size: .75rem;
  font-weight: 700;
  letter-spacing: .18em;
  color: var(--ph-lime);
}
.ph-feature .ph-feature-title {
  font-family: var(--ph-display);
  font-weight: 900;
  text-transform: uppercase;
  font-size: clamp(1.05rem, 1.6vw, 1.3rem);
  line-height: 1.15;
  letter-spacing: -.01em;
  color: var(--ph-text);
  margin: 0;
}
.ph-feature p {
  margin: 0;
  font-size: .9375rem;
  line-height: 1.55;
  color: var(--ph-text-muted);
}
/* Decorative photo thumbnail (Pexels, docs/CREDITS.md) — 64px circle above
   the number; alt="" so screen readers skip it. Fixed size = no layout shift. */
.ph-feature .ph-feature-thumb {
  display: block;
  box-sizing: border-box;
  width: 64px;
  height: 64px;
  border-radius: 50%;
  object-fit: cover;
  border: 1px solid var(--ph-border);
}

/* Keyword marquee — pause on hover/focus, static duplicate under reduce */
.ph-marquee-window {
  position: relative;
  overflow: hidden;
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius);
  padding: clamp(.9rem, 2vw, 1.4rem) 0;
}
.ph-marquee-track {
  display: flex;
  width: max-content;
}
.ph-marquee-group {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}
.ph-marquee-item {
  display: inline-flex;
  align-items: center;
  font-family: var(--ph-display);
  font-weight: 900;
  text-transform: uppercase;
  font-size: clamp(1.05rem, 2.6vw, 1.9rem);
  letter-spacing: -.01em;
  color: var(--ph-text);
  white-space: nowrap;
}
.ph-marquee-item::after {
  content: "/";
  color: var(--ph-lime);
  font-family: var(--ph-mono);
  font-size: .75em;
  font-weight: 700;
  margin: 0 clamp(.9rem, 2.5vw, 1.8rem);
}
/* The same words also exist once as normal text: nothing depends on motion */
.ph-keywords-static {
  font-family: var(--ph-mono);
  font-size: .8125rem;
  letter-spacing: .1em;
  text-transform: uppercase;
  line-height: 1.8;
  color: var(--ph-text-muted);
  margin: var(--sp-4) 0 0;
}

/* Real-feature list beside the login/register form */
.ph-auth-points {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: .7rem;
}
.ph-auth-points li {
  position: relative;
  padding-left: 1.5rem;
  font-size: 1rem;
  line-height: 1.55;
  color: var(--ph-text);
}
.ph-auth-points li::before {
  content: "";
  position: absolute;
  left: 0;
  top: .5em;
  width: .55rem;
  height: .55rem;
  border-radius: 50%;
  background: var(--ph-lime);     /* decorative bullet; text carries meaning */
}

/* Closing CTA — wide photo band under a measured dark scrim (docs/CREDITS.md) */
.ph-cta {
  text-align: center;
  position: relative;
  overflow: hidden;
}
.ph-cta .ph-cta-bg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  z-index: 0;
  pointer-events: none;
}
/* Dark overlay so HUD / h2 / sub stay >= 4.5:1 over the brightest pixel
   (worst case = white photo at 10% showing: 5.8:1 muted, 16:1 white). */
.ph-cta::after {
  content: "";
  position: absolute;
  inset: 0;
  z-index: 1;
  pointer-events: none;
  background: linear-gradient(180deg, rgba(0, 0, 0, .90), rgba(0, 0, 0, .84));
}
.ph-cta > *:not(.ph-cta-bg) {
  position: relative;
  z-index: 2;
}
.ph-cta h2 {
  font-size: clamp(1.9rem, 5vw, 3.75rem);
  line-height: 1.02;
  margin: var(--sp-3) 0;
}
.ph-cta-sub {
  color: var(--ph-text-muted);
  font-size: 1.0625rem;
  max-width: 52ch;
  margin: 0 auto var(--sp-5);
}

/* Footer */
.ph-footer {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: baseline;
  gap: var(--sp-3) var(--sp-5);
  padding: clamp(1.5rem, 4vw, 2.5rem) 0 var(--sp-6);
  color: var(--ph-text-muted);
  font-size: .875rem;
}
.ph-footer strong { color: var(--ph-text); }
.ph-footer a { color: var(--ph-lime); font-weight: 600; }
.ph-footer-note {
  flex-basis: 100%;
  font-family: var(--ph-mono);
  font-size: .72rem;
  letter-spacing: .1em;
  text-transform: uppercase;
  color: var(--ph-text-muted);
  margin: 0;
}

/* ==========================================================================
   5. CARDS — surfaces, metrics, quick actions (whole-card control)
   ========================================================================== */
.ph-card {
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius);
  padding: clamp(1rem, 2vw, 1.5rem);
}
.ph-card h2, .ph-card h3, .ph-card h4 { margin-top: 0; }

/* Dashboard stat cards (values come from real queries only) */
.ph-metric {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  justify-content: space-between;
  min-height: 104px;
}
.ph-metric-label {
  display: flex;
  align-items: center;
  gap: .45rem;
  font-family: var(--ph-mono);
  font-size: .72rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: .14em;
  color: var(--ph-text-muted);    /* 7.48:1 on the card */
}
.ph-metric-label .ph-icon { color: var(--ph-lime); }
.ph-metric-value {
  font-family: var(--ph-display);
  font-size: clamp(1.9rem, 3vw, 2.5rem);
  font-weight: 900;
  line-height: 1.05;
  letter-spacing: -.02em;
  color: var(--ph-lime);          /* 15.98:1 on the card */
  font-variant-numeric: tabular-nums;
}

/* Quick-action tiles: number + title + description + arrow.
   The real Streamlit button is stretched over the whole card by the rules
   at the end of this section — one keyboard-focusable control, no duplicate. */
.ph-action-card {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 138px;
  height: 100%;
  padding: clamp(1rem, 2vw, 1.35rem);
}
.ph-action-num {
  font-family: var(--ph-mono);
  font-size: .75rem;
  font-weight: 700;
  letter-spacing: .18em;
  color: var(--ph-lime);
}
.ph-action-title {
  font-family: var(--ph-display);
  font-weight: 900;
  text-transform: uppercase;
  font-size: 1.0625rem;
  line-height: 1.2;
  letter-spacing: -.01em;
  color: var(--ph-text);
  margin-top: .45rem;
}
.ph-action-sub {
  font-size: .875rem;
  line-height: 1.5;
  color: var(--ph-text-muted);
}
.ph-action-arrow {
  margin-top: auto;
  align-self: flex-end;
  font-size: 1.2rem;
  line-height: 1;
  color: var(--ph-lime);
  padding-top: .6rem;
}

/* Two-column utility grids (responsive, never overflow at 375px) */
.ph-grid-2 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
  gap: var(--sp-4);
}
.ph-grid-3 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr));
  gap: var(--sp-4);
}

/* Page titles (h1 in pages/ markup) */
.ph-page-title {
  font-family: var(--ph-display);
  font-size: clamp(1.75rem, 3vw, 2.5rem);
  font-weight: 900;
  line-height: 1.08;
  letter-spacing: -.02em;
  text-transform: uppercase;
  color: var(--ph-text);
  margin: 0 0 var(--sp-2);
}

/* ==========================================================================
   6. STATUS — badges, chips, citations (text + colour, never colour alone)
   ========================================================================== */
.ph-badge {
  display: inline-flex;
  align-items: center;
  gap: .35rem;
  padding: 3px 10px;
  border-radius: var(--ph-radius-pill);
  font-family: var(--ph-mono);
  font-size: .7rem;
  font-weight: 700;
  letter-spacing: .1em;
  text-transform: uppercase;
  border: 1px solid currentColor;
  white-space: nowrap;
}
.ph-badge-success { background: var(--ph-success-bg); color: var(--ph-success-ink); }
.ph-badge-warning { background: var(--ph-warning-bg); color: var(--ph-warning-ink); }
.ph-badge-danger  { background: var(--ph-danger-bg);  color: var(--ph-danger-ink); }
.ph-badge-info    { background: var(--ph-info-bg);    color: var(--ph-info-ink); }
.ph-badge-muted {
  background: var(--ph-bg-2);
  color: var(--ph-text-muted);    /* 7.85:1 */
  border-color: var(--ph-border-strong);
}

.ph-chip {
  display: inline-flex;
  align-items: center;
  gap: .45rem;
  background: var(--ph-bg-2);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius-pill);
  padding: 4px 12px;
  font-size: .8125rem;
  color: var(--ph-text);
  max-width: 100%;
}
.ph-chip .ph-icon { color: var(--ph-lime); }

/* Source citation chips under chat answers */
.ph-source-chip {
  display: inline-block;
  background: var(--ph-info-bg);
  color: var(--ph-info-ink);      /* 9.69:1 */
  border: 1px solid currentColor;
  border-radius: var(--ph-radius-pill);
  padding: 2px 10px;
  margin: 2px 4px 2px 0;
  font-family: var(--ph-mono);
  font-size: .72rem;
  font-weight: 700;
}

/* ==========================================================================
   7. CONTROLS — buttons, inputs, labels, tabs (>= 44px, clear hover/focus)
   ========================================================================== */
button {
  font-family: inherit;
  font-size: .8125rem;
  font-weight: 700;
  letter-spacing: .06em;
  text-transform: uppercase;
  min-height: 44px !important;    /* 44px touch target (NFR-5) */
  border-radius: var(--ph-radius-sm);
}
/* Primary = lime fill, BLACK text (black on lime: 17.77:1).
   kind^="primary" also matches Streamlit's "primaryFormSubmit". */
button[kind^="primary"] {
  background: var(--ph-lime) !important;
  border: 1px solid var(--ph-lime) !important;
  color: var(--ph-lime-ink) !important;
  font-weight: 800;
}
button[kind^="primary"]:hover:not(:disabled) {
  background: var(--ph-lime-hot) !important;
  border-color: var(--ph-lime-hot) !important;
}
button[kind^="secondary"],
button[kind="secondary"] {
  background: transparent;
  border: 1px solid var(--ph-border-strong);   /* 3.94:1 on black */
  color: var(--ph-text);
}
button[kind="secondary"]:hover:not(:disabled) {
  background: var(--ph-surface);
  border-color: var(--ph-text-muted);
}
button:disabled {
  opacity: .55;
  cursor: not-allowed;
  transform: none !important;
}

/* Text inputs / textareas — real 3:1+ control borders */
[data-testid="stTextInputRootElement"],
[data-testid="stTextAreaRootElement"] {
  border-color: var(--ph-border-strong) !important;
  border-radius: var(--ph-radius-sm);
  background: var(--ph-surface);
}
/* Streamlit 1.67 selects are react-aria ComboBox groups; the theme border
   (1.46:1) fails, so the trigger gets a real 3.94:1 outline here. */
[data-testid="stSelectbox"] [role="group"]:has([role="combobox"]) {
  border: 1px solid var(--ph-border-strong) !important;
  border-radius: var(--ph-radius-sm);
  background: var(--ph-surface);
}
input, textarea, select {
  font-family: inherit;
  font-size: 1rem;                /* >= 16px: AA size, no iOS zoom */
  color: var(--ph-text);
}
[data-testid="stTextInputField"], textarea { min-height: 44px; }
[data-testid="stWidgetLabel"] {
  font-weight: 700;
  font-size: .9375rem;
  color: var(--ph-text);
}

/* Radio circles (react-aria in 1.67): unchecked needs a >= 3:1 border */
[data-testid="stRadioOption"]:not([data-selected="true"]) > div > div {
  border-color: var(--ph-border-strong) !important;
}

/* Segmented controls (chat language, study mode): unselected chips need a
   >= 3:1 border; wrap instead of clipping when the row is narrow. */
[data-testid="stButtonGroup"] [role="radiogroup"] {
  flex-wrap: wrap !important;
}
[data-testid="stButtonGroup"] [role="radiogroup"]
  button:not([aria-checked="true"]):not([data-selected="true"]) {
  border-color: var(--ph-border-strong) !important;
}

/* Toggles: the off-state track is translucent (1.6:1) — outline it, and flip
   the thumb to black when on so it reads against the lime track (14.6:1). */
[data-testid="stCheckbox"] > label > div:first-of-type {
  box-sizing: border-box !important;
}
[data-testid="stCheckbox"] > label:not(:has(input:checked)) > div:first-of-type {
  border: 1px solid var(--ph-border-strong) !important;
}
[data-testid="stCheckbox"] > label:has(input:checked) > div:first-of-type > div {
  background: var(--ph-lime-ink) !important;
}

/* Tabs: selected = lime text + underline + weight (never colour alone) */
[role="tab"] {
  min-height: 44px;
  font-size: .875rem;
  font-weight: 700;
  letter-spacing: .06em;
  text-transform: uppercase;
  color: var(--ph-text-muted);
}
[role="tab"][aria-selected="true"] {
  color: var(--ph-lime);
  font-weight: 900;
  box-shadow: inset 0 -3px 0 0 var(--ph-lime);
}
[role="tab"] p {
  color: inherit;
  font-size: inherit;
  font-weight: inherit;
  letter-spacing: inherit;
  text-transform: inherit;
  margin: 0;
}

/* File uploader dropzone (Documents page) */
[data-testid="stFileUploaderDropzone"] {
  border: 2px dashed var(--ph-border-strong);
  border-radius: var(--ph-radius);
  background: var(--ph-surface);
  min-height: 120px;
}
[data-testid="stFileUploaderDropzone"]:hover {
  border-color: var(--ph-lime);
  background: var(--ph-primary-soft);
}

/* Chat input */
[data-testid="stChatInput"] {
  background: var(--ph-surface);
  border: 1px solid var(--ph-border-strong);
  border-radius: 16px;
}

/* ==========================================================================
   8. NAVIGATION — sidebar (solid near-black, text labels, lime active pill)
   ========================================================================== */
section[data-testid="stSidebar"] {
  position: relative;
  background: var(--ph-bg-2);
  border-right: 1px solid var(--ph-border);
}
/* Wordmark pinned once at the top (page headers show no second copy) */
.ph-brand.ph-side-brand {
  position: absolute;
  top: 24px;
  left: 20px;
  right: 20px;
  z-index: 3;
  margin: 0;
}
/* Streamlit wraps each sidebar widget in a position:relative container, which
   would make the wordmark drift with it; pin it to the sidebar itself
   (section[data-testid="stSidebar"] is position:relative) instead. */
[data-testid="stSidebarContent"] [data-testid="stElementContainer"]:has(
    .ph-side-brand
  ) {
  position: static !important;
}
[data-testid="stSidebarNav"] [data-testid="stSidebarNavLink"] {
  display: flex;
  align-items: center;
  gap: .55rem;
  min-height: 44px;
  padding: .55rem .9rem;
  border-radius: var(--ph-radius-pill);
  color: var(--ph-text);          /* 18.16:1 on the sidebar */
  font-size: .8125rem;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
  text-decoration: none;
  border: 1px solid transparent;
}
[data-testid="stSidebarNav"] [data-testid="stSidebarNavLink"] p {
  color: inherit;
  margin: 0;
  font-size: inherit;
  font-weight: inherit;
  letter-spacing: inherit;
  text-transform: inherit;
}
/* Active page: filled lime pill + black text + 3px bar + weight —
   four signals, so the state never depends on colour alone. */
[data-testid="stSidebarNav"] [data-testid="stSidebarNavLink"][aria-current="page"] {
  background: var(--ph-lime) !important;
  color: var(--ph-lime-ink) !important;
  font-weight: 900 !important;
  border-color: var(--ph-lime) !important;
  box-shadow: inset 3px 0 0 0 var(--ph-lime-ink) !important;
}
[data-testid="stSidebarNav"] [data-testid="stSidebarNavLink"][aria-current="page"] p {
  /* Explicit, not inherit: the label sits in stMarkdownContainer, which
     carries its own theme color (white) — inherit would ignore the link. */
  color: var(--ph-lime-ink) !important;
}

/* Signed-in line (sidebar footer) */
.ph-side-user {
  display: flex;
  align-items: center;
  gap: .5rem;
  font-family: var(--ph-mono);
  font-size: .75rem;
  color: var(--ph-text-muted);
  margin: 0;
  word-break: break-all;
}
.ph-side-user .ph-icon { color: var(--ph-lime); }

/* ==========================================================================
   9. DATA — dataframe/table header contrast + rhythm, st.metric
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
  color: var(--ph-text) !important;  /* 17.3:1 on the header tint */
  font-weight: 700;
}
[data-testid="stDataFrameRow"] *,
[data-testid="stDataFrameCell"] * {
  color: var(--ph-text);
}
[data-testid="stMetricValue"] {
  font-family: var(--ph-display);
  font-weight: 900;
  font-variant-numeric: tabular-nums;
  color: var(--ph-lime);            /* 15.98:1 on black */
}
[data-testid="stMetricLabel"] {
  font-family: var(--ph-mono);
  font-size: .72rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: .12em;
  color: var(--ph-text-muted);      /* 8.32:1 */
}

/* ==========================================================================
   10. FEEDBACK — empty states, notices, progress, chat, expanders, forms
   ========================================================================== */
.ph-empty {
  text-align: center;
  padding: clamp(1.75rem, 4vw, 2.75rem) var(--sp-4);
  border: 1px dashed var(--ph-border-strong);   /* visible 3.94:1 outline */
  border-radius: var(--ph-radius);
  background: var(--ph-surface);
}
.ph-empty .ph-empty-icon {
  display: inline-flex;
  color: var(--ph-lime);
}
.ph-empty h2 { margin: var(--sp-3) 0 var(--sp-2); }
.ph-empty p {
  color: var(--ph-text-muted);
  max-width: 48ch;
  margin: 0 auto var(--sp-4);
  font-size: 1rem;
}

.ph-progress-track {
  background: var(--ph-border);
  border-radius: var(--ph-radius-pill);
  height: 8px;
  overflow: hidden;
}
.ph-progress-fill {
  background: linear-gradient(90deg, var(--ph-lime), #9BE000);
  height: 100%;
  border-radius: var(--ph-radius-pill);
}

/* Notices keep Streamlit's icon + tint (text is never the only signal) */
[data-testid="stAlert"] { border-radius: var(--ph-radius-sm); }

/* Inline form-field errors: danger icon + danger ink (never colour alone) */
.ph-field-error {
  display: flex;
  align-items: flex-start;
  gap: .45rem;
  color: var(--ph-danger-ink);    /* 6.47:1 on the form surface */
  font-size: .9375rem;
  line-height: 1.45;
  margin: .35rem 0 0;
}
.ph-field-error .ph-icon {
  color: var(--ph-danger-ink);
  margin-top: .15em;
}
.ph-field-error span { color: inherit; }

/* Expanders, forms, chat: uniform dark panels */
[data-testid="stExpander"] {
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius-sm);
}
[data-testid="stForm"] {
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: 20px;
  padding: clamp(1rem, 2.5vw, 1.75rem);
}
[data-testid="stChatMessage"] {
  background: var(--ph-surface);
  border: 1px solid var(--ph-border);
  border-radius: var(--ph-radius);
  padding: .85rem 1.1rem;
  margin-bottom: .85rem;
}
/* Role labels replace Streamlit's default emoji avatars (one line-icon set,
   no emoji in chrome): "You" / "ParhoAI" — text, not colour, carries meaning. */
[data-testid="stChatMessageAvatarUser"],
[data-testid="stChatMessageAvatarAssistant"] { display: none; }
[data-testid="stChatMessageContent"]::before {
  display: block;
  font-family: var(--ph-mono);
  font-size: .68rem;
  font-weight: 700;
  letter-spacing: .16em;
  text-transform: uppercase;
  margin-bottom: .4rem;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"])
  [data-testid="stChatMessageContent"]::before {
  content: "You";
  color: var(--ph-lime);
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"])
  [data-testid="stChatMessageContent"]::before {
  content: "ParhoAI";
  color: var(--ph-text-muted);
}
[data-testid="stChatMessageContent"] > *:first-child { margin-top: 0; }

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
}
.ph-hist-when {
  color: var(--ph-text-muted);
  font-family: var(--ph-mono);
  font-size: .72rem;
  letter-spacing: .06em;
}
.ph-hist-doc { font-weight: 700; color: var(--ph-text); }
.ph-hist-score { color: var(--ph-lime); font-weight: 800; }

@media (max-width: 700px) {
  /* Decorative shapes would collide with HUD labels on small screens.
     The hero photo circle stays: it drops into normal flow, shrunk to 88px,
     right-aligned below the headline — never overlapping text or the form. */
  .ph-blob-2, .ph-blob-3 { display: none; }
  .ph-blob-1 {
    position: static;
    display: block;
    box-sizing: border-box;
    width: 88px;
    height: 88px;
    margin: 0 0 var(--sp-3) auto;
    opacity: 1;
  }
  .ph-section-head { flex-direction: column; align-items: flex-start; gap: .35rem; }
}
@media (max-width: 640px) {
  .ph-footer { flex-direction: column; align-items: flex-start; }
}

/* ==========================================================================
   12. MOTION — entrance, hover lift, marquee, float.
   EVERY rule in this section is guarded: no-preference only. Under
   prefers-reduced-motion (or the kill switch in §13) everything is static.
   ========================================================================== */
@media (prefers-reduced-motion: no-preference) {
  @keyframes ph-fade-up {
    from { opacity: 0; transform: translateY(14px); }
    to { opacity: 1; transform: translateY(0); }
  }
  @keyframes ph-marquee {
    from { transform: translateX(0); }
    to { transform: translateX(-50%); }
  }
  @keyframes ph-float {
    0%, 100% { transform: translateY(0); }
    50% { transform: translateY(-14px); }
  }

  /* Staggered fade/slide-up on landing sections and dashboard cards.
     fill-mode: backwards — once the entrance finishes the element returns
     to its normal styles, so hover transforms keep working. */
  .ph-reveal {
    animation: ph-fade-up 560ms var(--ph-ease) backwards;
  }
  .ph-reveal[data-stagger="1"] { animation-delay: 70ms; }
  .ph-reveal[data-stagger="2"] { animation-delay: 140ms; }
  .ph-reveal[data-stagger="3"] { animation-delay: 210ms; }
  .ph-reveal[data-stagger="4"] { animation-delay: 280ms; }
  .ph-reveal[data-stagger="5"] { animation-delay: 350ms; }
  .ph-reveal[data-stagger="6"] { animation-delay: 420ms; }

  /* Slow keyword marquee; pauses on hover AND keyboard focus */
  .ph-marquee-track {
    animation: ph-marquee 45s linear infinite;
  }
  .ph-marquee-window:hover .ph-marquee-track,
  .ph-marquee-window:focus-within .ph-marquee-track {
    animation-play-state: paused;
  }

  /* Slow float on the decorative lime shapes */
  .ph-blob-1 { animation: ph-float 10s ease-in-out infinite; }
  .ph-blob-2 { animation: ph-float 7.5s ease-in-out -2s infinite; }
  .ph-blob-3 { animation: ph-float 12.5s ease-in-out -4s infinite; }

  /* State transitions only — never applied to chat answers, document text
     or inputs, and nothing animates while the user types. */
  button,
  [data-testid="stSidebarNavLink"] {
    transition:
      transform var(--ph-dur) var(--ph-ease),
      background-color 160ms ease,
      border-color 160ms ease,
      color 160ms ease,
      box-shadow 160ms ease;
  }
  .ph-stat, .ph-feature, .ph-hist-card {
    transition:
      transform var(--ph-dur) var(--ph-ease),
      box-shadow var(--ph-dur) var(--ph-ease),
      border-color 160ms ease;
  }
  button:hover:not(:disabled) { transform: translateY(-1px); }
  .ph-stat:hover,
  .ph-feature:hover,
  .ph-hist-card:hover {
    transform: translateY(-3px);
    box-shadow: var(--ph-shadow-hover);
    border-color: var(--ph-border-strong);
  }
  /* Whole-card control: the block (card + stretched button) lifts together */
  [data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(.ph-action-card):hover {
    transform: translateY(-3px);
  }
  [data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(.ph-action-card):hover
    .ph-action-card {
    box-shadow: var(--ph-shadow-hover);
    border-color: var(--ph-lime);
  }
  [data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(.ph-action-card):focus-within
    .ph-action-card {
    border-color: var(--ph-lime);
  }
  /* The stretched button must not shift a pixel away from its card */
  [data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(.ph-action-card)
    [data-testid="stButton"] button:hover {
    transform: none !important;
  }
  [data-testid="stSidebarNavLink"]:not([aria-current="page"]):hover {
    background: var(--ph-surface-soft);
    transform: translateX(2px);
  }
}

/* Whole-card quick action: one real button stretched over the card.
   Scoped to [data-testid="stColumn"] > stVerticalBlock so the rules can
   never touch an outer content block that merely contains a card.
   The card markup is aria-hidden; the button keeps the accessible name,
   the focus ring and Enter/Space activation. */
[data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(.ph-action-card) {
  position: relative;
  gap: 0 !important;   /* the collapsed button container must not add a gap */
}
/* The button's element container leaves the flow (its in-flow height is 0)
   and covers the card instead; the wrapper then stretches its button. */
[data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(.ph-action-card)
  > [data-testid="stElementContainer"]:not(:has(.ph-action-card)) {
  position: static !important;
  height: 0 !important;
  min-height: 0 !important;
  margin: 0 !important;
  overflow: visible !important;
}
[data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(.ph-action-card)
  [data-testid="stButton"] {
  position: absolute !important;
  inset: 0 !important;
  z-index: 2;
}
[data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(.ph-action-card)
  [data-testid="stButton"] button {
  width: 100%;
  height: 100%;
  min-height: 100% !important;
  background: transparent !important;
  border: 0 !important;
  box-shadow: none !important;
  color: transparent !important;   /* label stays in the a11y tree */
  padding: 0 !important;
}

/* ==========================================================================
   13. ACCESSIBILITY — focus rings, skip link, reduced motion, helpers
   ========================================================================== */
/* 3px lime focus outline (17.77:1 vs every surface; >= 3:1 required) on
   every interactive element: buttons, links, inputs, tabs, sidebar items. */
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

/* Streamlit's built-in skip link: make it a visible lime pill on focus. */
[data-testid="stSkipToContent"] {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 999;
  padding: .65rem 1.1rem;
  background: var(--ph-lime);
  color: var(--ph-lime-ink);
  font-size: .8125rem;
  font-weight: 800;
  letter-spacing: .06em;
  text-transform: uppercase;
  text-decoration: none;
  border-radius: var(--ph-radius-sm);
  transform: translateY(-160%);
}
[data-testid="stSkipToContent"]:focus,
[data-testid="stSkipToContent"]:focus-visible {
  transform: translateY(0);
  outline: 3px solid var(--ph-focus);
  outline-offset: 2px;
}

/* No emoji anywhere in the app chrome (the icon set is inline SVG) */
[data-testid="stIconEmoji"] { display: none; }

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
