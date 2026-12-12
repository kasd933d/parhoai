# Photo credits

All photography on the ParhoAI landing page comes from **[Pexels](https://www.pexels.com/)**
and is used under the **[Pexels License](https://www.pexels.com/license/)** — free for
commercial and non-commercial use, no permission or attribution required (attribution
provided here as good practice). Images were downloaded once, cropped and optimised to
WebP, and are served from this repository (`app/static/`) — nothing is hotlinked.

| File (in `app/static/`) | Photographer | Source | Licence | Used where | Alt text |
|---|---|---|---|---|---|
| `hero-bionic-hand.webp` (800×800, 40 KB) | Yaroslav Shuraev | [Pexels photo 7688592](https://www.pexels.com/photo/a-close-up-shot-of-a-person-s-bionic-hand-waving-7688592/) | Pexels License | Hero — circular photo inside the thin lime ring, top right | "A close-up of a bionic prosthetic hand waving in front of a blue-lit screen." |
| `feat-01-grounds.webp` (240×240, 5 KB) | Lum3n | [Pexels photo 327882](https://www.pexels.com/photo/close-up-of-photo-of-books-327882/) | Pexels License | Feature card 01 — Grounded answers (decorative thumbnail) | `alt=""` (decorative) |
| `feat-02-language.webp` (240×240, 6 KB) | Katerina Holmes | [Pexels photo 5905466](https://www.pexels.com/photo/crop-unrecognizable-diverse-pupils-sitting-at-desk-in-classroom-5905466/) | Pexels License | Feature card 02 — Roman Urdu + Simple English (decorative thumbnail) | `alt=""` (decorative) |
| `feat-03-summaries.webp` (240×240, 7 KB) | Karolina Grabowska (KABOOMPICS) | [Pexels photo 7320379](https://www.pexels.com/photo/a-woman-reading-books-7320379/) | Pexels License | Feature card 03 — Summaries (decorative thumbnail) | `alt=""` (decorative) |
| `feat-04-quiz.webp` (240×240, 5 KB) | Karolina Grabowska (KABOOMPICS) | [Pexels photo 6958538](https://www.pexels.com/photo/young-man-in-beige-hoodie-reading-and-studying-at-home-6958538/) | Pexels License | Feature card 04 — Quiz + Study Mode (decorative thumbnail) | `alt=""` (decorative) |
| `cta-reading.webp` (1200×480, 48 KB) | Sam Lion | [Pexels photo 6001451](https://www.pexels.com/photo/female-reading-book-while-drinking-coffee-with-whipped-cream-6001451/) | Pexels License | Closing "Upload your first PDF" CTA — background photo under a dark scrim | `alt=""` (decorative) |

**Total added image weight: ~110 KB** (all six files). Feature and CTA images use
`loading="lazy"`; every `<img>` has explicit `width`/`height` to prevent layout shift.

## Cropping notes

Photos that showed identifiable faces were cropped to object/hands-only regions before
export: the feature thumbnails use the notebook, book, glasses and hands areas of their
source photos, and no face appears in any shipped file. The hero photo contains no face.

## Verification

Text over the CTA photo sits on a `rgba(0,0,0,.90 → .84)` gradient scrim; measured
against the **brightest real pixel behind each text block** (12 Dec 2026, headless
Chromium): HUD label **6.90:1**, heading **14.86:1**, sub-paragraph **6.47:1**
(WCAG AA needs 4.5:1 normal / 3:1 large). The hero circle has no text over it
(glyph-level overlap check: none at 1280 px and at 375 px).
