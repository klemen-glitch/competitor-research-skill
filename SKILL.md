---
name: competitor-research-skill
description: "Competitor research for paid-social agencies using the OFFICIAL Meta Ad Library API (ads_archive, Graph API v25.0) — real ad extraction, not browser scraping. Use this when the user wants to research what competitors are running on Facebook or Instagram ads, pull a competitor's live and past ads for a country, download the actual ad creatives (images and videos), and turn the findings into a client-ready slide deck. Triggers on phrases like 'competitor research', 'what ads is BRAND running', 'pull BRAND Meta or Facebook ads', 'Ad Library', 'competitor ad analysis', or a client brand plus a list of competitors to study. Requires a Meta USER access token with ads_read from an identity-confirmed account (see references/setup_access.md)."
metadata:
  type: research
  version: "0.1.0"
---

# Competitor Research Skill — Meta Ad Library (official API)

Pulls competitor ads via Meta's **official Ad Library API** (`ads_archive`,
Graph API **v25.0**), downloads the real creatives, analyzes them, and hands the
result to the **`pptx` skill** for a client-ready deck. No browser scraping.

## When to use
The user gives a client and/or a list of competitors and wants to know what those
competitors are doing on Meta ads, with real ad examples, for a specific country.

---

## Prerequisites (one-time)
This API is gated. Before anything works you need a **user access token with
`ads_read` from an identity-confirmed Meta account**. An app token does NOT work.

1. Follow **[references/setup_access.md](references/setup_access.md)** (includes
   the multi-day `facebook.com/ID` identity confirmation — start it early).
2. Put credentials in a gitignored `.env`:
   ```dotenv
   META_APP_ID=...
   META_APP_SECRET=...
   META_ACCESS_TOKEN=...   # user token, ads_read
   ```
3. Python deps: `requests`, `beautifulsoup4`, and **`playwright`** (the creative
   download renders a JS page in headless Chromium):
   ```bash
   pip install requests beautifulsoup4 playwright
   playwright install chromium
   ```
4. Verify before running the full job:
   ```bash
   python scripts/get_token.py debug --env-file .env
   ```
   Expect `is_valid=true` and `ads_read` granted. If `/ads_archive` later returns
   `code 10`, decode it with the table in
   [references/meta_ads_api.md](references/meta_ads_api.md).

---

## Intake — the easy way (just give 3 things)
The user normally provides only a **client website URL**, a **call transcript**
(pasted or a file path), and **a few notes**. In that case, build the inputs
yourself before running the workflow — do NOT make the user hand-write JSON:

1. **Client profile** → fetch the website and read the transcript; fill
   `client_profile.json` (name, market(s), niche, brand voice, value prop, target
   audience, goals). Pull goals/pain points/target market from the transcript.
2. **Discover competitors** (auto) → web-search the client's niche + market to find
   competitors; group them **local / national / global** and write
   `competitors.json`. **Show the proposed competitor list to the user to confirm
   or edit before fetching ads** (they may add names or Facebook Page IDs).
3. **Apply the notes** → honor the user's instructions (focus areas, target country,
   must-include/exclude competitors, how many ads).

Then run the Workflow. Final output is a **PPTX deck via the `pptx` skill** (step 5).

> Prefer `facebook_page_ids` over `search_terms` for each discovered competitor
> when you can find the Page — keyword search (especially in small EU markets) is
> noisy and returns spam/scam ads.

## Inputs
These two JSON files drive the job. They are produced by **Intake** above, or can
be hand-written (copy and edit the examples):
- **client_profile.json** — the client brand, market, voice, goals.
  See [references/client_profile.example.json](references/client_profile.example.json).
- **competitors.json** — competitors to study + run options (countries, status,
  caps). See [references/competitors.example.json](references/competitors.example.json).

Prefer `facebook_page_ids` over `search_terms` when a competitor's name is generic
(more precise, fewer false positives).

---

## Workflow

### 1. Verify access
`python scripts/get_token.py debug --env-file .env`

### 2. Discover real Page IDs (do this BEFORE fetching by keyword)
Keyword search is noisy: in many markets `search_terms` results are dominated by
**spam** (drama-serial / novel / "continue reading" advertorial pages that merely
*contain* your words). The fix is to fetch by **Page ID** — but first find the IDs.
`discover_pages.py` searches your NICHE terms in the country, aggregates every
advertiser (page_id → name + ad count), drops spam, and **flags (★) the pages
whose name looks relevant** so you (or the user) can confirm the real competitors:
```bash
python scripts/discover_pages.py \
    --terms "bespoke suit" "tailor Dubai" "sherwani" "made to measure suit" \
    --countries AE \
    --relevance "tailor|bespoke|suit|sherwani|menswear|couture|atelier|fashion|garment|stitch" \
    --status ALL --limit 100 --pages 2 \
    --env-file .env --out out/discovered_pages.json
```
This both **verifies whether your named competitors actually advertise there** (if a
brand never appears, it likely runs no ads in that country — a real finding) and
**surfaces in-market competitors you didn't know about**. Confirm the ★ Page IDs.

### 3. Fetch each competitor's ads — by Page ID (preferred)
For every confirmed competitor, query the Ad Library by **Page ID** (precise, no
keyword spam). Use `--status ALL` to capture past + active ads:
```bash
python scripts/fetch_ads.py \
    --page-ids 384069878454112 --countries AE --status ALL --limit 40 \
    --env-file .env --out out/jatinmalik/ads.json
```
Only fall back to `--search-terms "Brand Name"` when you cannot resolve a Page ID
(then manually filter the results to the rows where `page_name` matches the brand).

### 4. Download the real creatives
Each ad's `ad_snapshot_url` points at Meta's `render_ad` page. VERIFIED: that page
is **JavaScript-rendered** — the creative lives on `scontent.*.fbcdn.net/v/…` and
is NOT in the static HTML. So `download_media.py` renders the page in headless
Chromium (Playwright), picks the **largest** creative image (to skip the 60x60
advertiser avatar) or the video, then downloads and magic-byte-validates it:
```bash
python scripts/download_media.py "<ad_snapshot_url>" \
    --out out/tom_tailor/media --name ad_0001
```
The token is already embedded in the `ad_snapshot_url`. A static regex/BeautifulSoup
pass runs only as a fallback (`--no-browser` forces it). Respect the
`max_media_downloads_per_competitor` cap from competitors.json.

### 5. Analyze
From the fetched JSON + downloaded media, synthesize per competitor:
- creative angles / hooks (from `ad_creative_bodies`, `ad_creative_link_titles`)
- formats (image vs video), platform mix (`publisher_platforms`)
- cadence / longevity (`ad_delivery_start_time` → `stop_time`)
- offers, seasonality, recurring themes; then cross-competitor patterns and gaps
  vs. the client's `value_proposition`.

### 6. Produce the deck — hand off to the `pptx` skill, in the FIXED Whole. design
**Do NOT build the .pptx here and do NOT add PowerPoint code to this skill.**
Invoke the separate **`pptx` skill** to generate the deck, and make every deck
look **identical** by applying the brand spec in
[references/brand_design.md](references/brand_design.md) (tokens:
[references/brand.json](references/brand.json)) **exactly**:

- **Same palette** — deep green `#124E45`, lime `#AEE57F`, ink `#0F172A`, body
  `#4B5563`, white bg. No other colors.
- **Same font** — Inter throughout (Bold headings, Regular body).
- **Same fixed slide sequence** — cover → agenda → client snapshot → competitive
  landscape → one slide per competitor (with the real downloaded ad creatives in
  rounded cards) → synthesis → recommendations → closing.
- **Same motifs** — pill buttons, rounded cards, lime tick bullets, "whole."
  wordmark on cover + closing.

Pass the `pptx` skill: the analysis from step 5, the downloaded media paths, the
client info, AND `brand_design.md`/`brand.json` as the mandatory style guide. Run
the consistency checklist at the bottom of brand_design.md before delivering. This
skill's job ends at producing the analysis + media; the `pptx` skill owns slide
generation but MUST follow this brand spec verbatim every time.

### 7. Build the client proposal + share deliverables (PDF · web zip · shareable HTML)
For a **media-plan proposal** (competitor intelligence + channel plan + funnel
economics), use `build_proposal.py` instead of / in addition to the deck. From one
spec JSON it emits the **same four outcomes every client gets**:

1. **`<Client>_Proposal.pdf`** — branded A4 PDF (same Whole. design).
2. **`web/` + `<Client>_web_bundle.zip`** — responsive web build where the real ad
   **videos play inline**; drag-drop the zip/folder to **vercel.com/new** for a link.
3. **`<Client>_Proposal_shareable.html`** — ONE self-contained file (videos embedded
   as base64, no host, no token) to send over email/WhatsApp/Drive as-is.

```bash
# a) scrub your token out of fetched ads FIRST (snapshot URLs carry it)
python - <<'PY'
import glob,re
for f in glob.glob("out/**/ads.json",recursive=True):
    s=open(f).read(); open(f,"w").write(re.sub(r'access_token=[^"&\\]+','access_token=REDACTED',s))
PY
# b) extract a poster frame from each downloaded video (for the cards)
ffmpeg -y -ss 1 -i out/<client>/media/<ad>.mp4 -frames:v 1 out/<client>/creatives/<ad>.jpg
# c) build all deliverables from the spec
python scripts/build_proposal.py \
    --spec references/proposal_spec.example.json \
    --assets-dir out/<client>/creatives \
    --out-dir out/<client>/deliverables
```
Copy `references/proposal_spec.example.json` and fill it for the client (full schema
in [references/proposal_builder.md](references/proposal_builder.md)). The funnel
**scenario table is auto-computed** from `cpl / answer / close / aov` per scenario.
Each evidence creative links to the **public** Meta Ad Library page
(`facebook.com/ads/library/?id=<ad_id>`) — the builder never embeds your token, and
prints a safety warning if one is ever found in a deliverable.

> Need to publish the web link yourself? The deploy is one step: `cd <out>/web &&
> vercel deploy --prod` (or drag the zip to vercel.com/new). Deploy from the `web/`
> folder — a name with spaces is rejected by Vercel.

---

## Scripts
| Script | Purpose |
|---|---|
| `scripts/discover_pages.py` | Find competitors' real Page IDs from niche terms; drops spam, flags (★) relevant pages. Run BEFORE fetching. |
| `scripts/fetch_ads.py` | Query `/ads_archive` by `--page-ids` (preferred) or `--search-terms`; saves JSON; prints first `ad_snapshot_url`. |
| `scripts/download_media.py` | Extract + download + validate the creative behind an `ad_snapshot_url`. |
| `scripts/get_token.py` | Token helper: `debug`, `long-lived` exchange, `app` token. |
| `scripts/build_proposal.py` | One spec JSON → branded **PDF** + **web zip** (inline-video, Vercel drag-drop) + self-contained **shareable HTML**. Auto-computes funnel scenarios; token-safe. |

## References
| File | Purpose |
|---|---|
| `references/meta_ads_api.md` | v25.0 endpoint: auth, params, fields, error decoder, rate limits. |
| `references/setup_access.md` | One-time access setup (identity confirmation + token). |
| `references/client_profile.example.json` | Example client input. |
| `references/competitors.example.json` | Example competitor list + run options. |
| `references/brand_design.md` | **Fixed Whole. deck design** (palette, Inter, slide sequence) — apply every time. |
| `references/brand.json` | Machine-readable brand tokens for the deck. |
| `references/proposal_builder.md` | Full spec schema + how-to for `build_proposal.py` (PDF/web/shareable). |
| `references/proposal_spec.example.json` | Runnable example proposal spec (copy &amp; fill per client). |
| `references/templates/brand_print.css` · `brand_web.css` | Whole. CSS the builder injects (print A4 + responsive web). |

## Notes & limits
- Commercial-ad fields like `spend`/`impressions`/`demographic_distribution` are
  only populated for political/issue ads — expect them empty for brands.
- Be polite with rate limits; paginate via `paging.next`; back off on `(#4)`/`(#17)`.
- Tokens expire — use `get_token.py long-lived` (~60 days) and refresh as needed.
