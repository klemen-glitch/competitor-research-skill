# Proposal builder — `build_proposal.py`

Turns **one spec JSON** into the four client deliverables, every time, in the fixed
Whole. brand:

1. `<Client>_Proposal.pdf` — branded A4 PDF (headless-Chrome render).
2. `web/index.html` + `<Client>_web_bundle.zip` — responsive web build, ad **videos
   play inline**; drag-drop the zip/folder to **vercel.com/new** for a shareable link.
3. `<Client>_Proposal_shareable.html` — single self-contained file, videos embedded
   as base64 (no host, no token) — send over email/WhatsApp/Drive as-is.

```bash
python scripts/build_proposal.py \
    --spec   references/proposal_spec.example.json \
    --assets-dir out/<client>/creatives \
    --out-dir    out/<client>/deliverables \
    [--chrome "/path/to/Chrome"] [--no-pdf]
```

- `--assets-dir` holds the poster/video files named in the spec (`poster`, `video`).
  Posters are JPG frames; for videos, extract one with
  `ffmpeg -y -ss 1 -i ad.mp4 -frames:v 1 ad.jpg`.
- Chrome defaults to the macOS path; pass `--chrome` elsewhere, or `--no-pdf` to skip.
- The builder copies only the referenced assets, auto-numbers page footers, and
  **fails if a media file is missing** or **warns if an access token** is found in any
  output (scrub `out/**/ads.json` before building — the snapshot URLs carry the token).

## Design source
CSS lives in `references/templates/brand_print.css` (A4) and `brand_web.css`
(responsive + inline-video). Edit those to tweak the look for all clients at once.
Palette/fonts must stay within `brand_design.md` / `brand.json`.

## Spec schema (all sections optional except `client`)
Strings may contain inline HTML (`<b>`, `<br>`) and entities. Titles are escaped
idempotently; body/paragraph/list strings are inserted as HTML.

| Key | Shape | Notes |
|---|---|---|
| `client` | `{name, market, date}` | `name` drives filenames + footer. **Required.** |
| `agency` | `{name}` | defaults to `whole. marketing`. |
| `cover` | `{eyebrow, subtitle, blurb}` | green cover page. |
| `exec_summary` | `{kicker, headline, paragraph, callout, recommend[], recommend_title, stats[{num,lbl}], stats_title, note}` | |
| `snapshot` | `{kicker, headline, blocks[{t,d}], green_card{t,d}}` | client deep-dive; blocks auto-split into 2 columns. |
| `landscape` | `{kicker, headline, local{title,names[],note}, regional{...}, world{...}, callout}` | tiered pill tags. |
| `competitor_tiers` | `[{tag, kicker, heading, rows[{badge,name,spend,text}], takeaways[], takeaways_title}]` | one page per tier. |
| `evidence` | `[{tag, kicker, heading, intro, creatives[], insight{title,items[]}, callout, note}]` | one page per block; **real ad creatives**. |
| `evidence[].creatives[]` | `{type:"video"\|"image", ratio:"9/16"\|"3/4", brand, meta, caption, poster, video, ad_id}` | `video` only for type video; `ad_id` = the Ad Library archive id (the API `id` field) → public link. |
| `synthesis` | `{kicker, headline, gaps[{title,text,alt?}]}` | `alt:true` tints the card. |
| `channels` | `{kicker, headline, primary{title,items[]}, intent{title,items[]}, support{title,items[]}}` | primary renders on the green card. |
| `funnel` | `{kicker, ad_spend, split, intro, scenarios[{name,cpl,answer,close,aov}], stats[], callout, note}` | **scenario table auto-computed** (see below). |
| `assumptions` | `{kicker, headline, channel[], min_spend[], cpa[], aov[], note}` | the bullet plan page. |
| `recommendations` | `{kicker, headline, phases[{title,items[]}], callout}` | last phase tinted. |
| `closing` | `{headline, paragraph, tags[], footer_line}` | green closing page. |

### Funnel math (computed per scenario)
```
leads     = round(ad_spend / cpl)
answered  = round(leads * answer)        # answer, close are fractions (0.80 = 80%)
sales     = round(answered * close)
CPA       = ad_spend / sales
revenue   = sales * aov
ROAS      = revenue / ad_spend
```
`answer`/`close` are 0–1; the table prints them as %. Provide 2–4 scenarios
(e.g. Conservative / Base / Strong).

## Publishing the web link
The bundled Vercel CLI token may be **deploy-only** (can't create projects). If
`vercel deploy` returns *"don't have permission to create the project"*, create it
via the **dashboard**: vercel.com/new → upload `<Client>_web_bundle.zip` (or the
`web/` folder). Once the project exists: `cd <out>/web && vercel deploy --prod
[--scope <team>]`. Deploy from `web/` — a project name with spaces is rejected.
