# Whole. — fixed brand design for every deck

The PPTX **must always look the same** and match whole.marketing. Apply this spec
exactly via the `pptx` skill — same palette, fonts, and slide templates every time.
Machine-readable tokens live in [brand.json](brand.json).

## Color palette (exact)
| Role | Hex | Use |
|------|-----|-----|
| Primary / deep green | `#124E45` | title bars, section dividers, headings on light, logo |
| Accent / lime | `#AEE57F` | highlights, underlines, key numbers, pill buttons, bullet ticks |
| Ink | `#0F172A` | main headings on light backgrounds |
| Body text | `#4B5563` | paragraphs, captions |
| Background (primary) | `#FFFFFF` | default slide background |
| Background (alt) | `#F6F4E9` | optional warm section background |
| Hairline / grid | `#E5E7EB` | dividers, subtle grid, card borders |

Rules: never introduce other hues. On deep-green backgrounds, text is `#FFFFFF`
and the accent stays `#AEE57F`. Lime is an accent only — never body text.

## Typography
- **Font family: Inter** everywhere (fallback: Helvetica/Arial). Do not mix fonts.
- Headings: Inter **Bold (700)**, color `#0F172A` (or white on green).
- Subheads: Inter SemiBold (600), `#124E45`.
- Body: Inter Regular (400), `#4B5563`, ~16–18pt.
- Numbers/stats: Inter Bold, may use accent `#AEE57F` on dark or `#124E45` on light.

## Logo & motifs
- Logo is the wordmark **"whole."** set in Inter Bold; the period may be lime
  `#AEE57F`. White on deep-green bars, deep-green on light backgrounds.
- Recurring motifs: fully **rounded pill** shapes (buttons/tags), **rounded cards**
  with soft shadow, **green check** bullets (●/✓ in lime), a hand-drawn-style
  underline under one keyword on the cover. Generous white space.

## Fixed slide sequence (always this structure)
1. **Cover** — deep-green `#124E45` full background; white title (client name +
   "Competitor Ad Intelligence"), lime underline accent; "whole." logo top-left;
   date + market bottom.
2. **Agenda / scope** — white bg; deep-green heading; lime tick bullets.
3. **Client snapshot** — white bg; brand, market, positioning, goals (from intake).
4. **Competitive landscape** — one row/tier per group (local / national / global)
   with competitor names as rounded tags.
5. **Per-competitor profile** (1 slide each) — header bar deep-green with
   competitor name (white); left: angles/offers/cadence/platforms; right: **real
   ad creatives** from `download_media.py` in rounded cards.
6. **Cross-competitor synthesis** — patterns, gaps vs. client value prop; lime
   callouts for key insights.
7. **Recommendations** — 3–5 actionable hooks/angles for the client; numbered.
8. **Closing** — deep-green bg; "whole." logo; contact line.

## Consistency checklist (verify before delivering)
- [ ] Only the 7 palette colors used. [ ] Inter throughout. [ ] Pill buttons fully
  rounded. [ ] Lime used as accent only. [ ] Slide sequence and master identical to
  this spec. [ ] "whole." logo on cover + closing. [ ] Real ad images embedded in
  competitor slides.
