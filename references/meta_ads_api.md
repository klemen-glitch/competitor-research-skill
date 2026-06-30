# Meta Ad Library API — `ads_archive` reference (Graph API v25.0)

The official, ToS-compliant way to extract competitor ads. No browser scraping.

- **Endpoint:** `GET https://graph.facebook.com/v25.0/ads_archive`
- **Docs:** https://developers.facebook.com/docs/graph-api/reference/ads_archive/
- **Access setup:** https://www.facebook.com/ads/library/api/ — see also [setup_access.md](setup_access.md)

---

## Authentication (read this first — it's the #1 failure point)

`ads_archive` is **not** a normal commercial endpoint. It is gated behind Meta's
ad-transparency program:

1. The querying account must complete **identity + location confirmation** at
   **[facebook.com/ID](https://facebook.com/id)** (the same flow used to run
   social/political ads). Takes a few days.
2. The request must use a **User Access Token** (or System User token) carrying
   the **`ads_read`** permission. An **App Access Token (`app_id|app_secret`) is
   rejected.**
3. No App Review is required — access is granted by identity confirmation, not by
   the review process. `ads_read` in Standard Access (app admins/devs/testers) is
   enough once identity is confirmed.

### Error decoder (verified live 2026-06-24)

| What you sent | HTTP | code / subcode | Meaning / fix |
|---|---|---|---|
| App token (`app_id\|app_secret`) | 400 | 10 / **2332004** — "App role required" | Wrong token type. Use a **user** token. |
| User token, `ads_read`, identity NOT confirmed | 400 | 10 / **2332002** — "Authorisation and login needed" | Finish **facebook.com/ID** confirmation. |
| User token, `ads_read`, identity confirmed | 200 | — | ✅ returns ads |
| `(#190)` | 400 | 190 | Token expired/invalid → generate a fresh one. |
| `(#4)` / `(#17)` | 4xx | 4 / 17 | Rate limit → back off (see below). |

Quick token sanity check: `python scripts/get_token.py debug --env-file <.env>`

---

## Parameters

| Param | Required | Notes |
|---|---|---|
| `ad_reached_countries` | **Yes** | JSON array of ISO codes, e.g. `["SI"]`, or `["ALL"]`. |
| `search_terms` | No | Free text, **≤ 100 chars**. Omit to browse by page/country only. |
| `search_page_ids` | No | JSON array, **≤ 10** Facebook Page IDs. Best for a known competitor. |
| `ad_type` | No | `ALL` (default), `POLITICAL_AND_ISSUE_ADS`, `HOUSING_ADS`, `EMPLOYMENT_ADS`, `FINANCIAL_PRODUCTS_AND_SERVICES_ADS`. |
| `ad_active_status` | No | `ACTIVE` (default), `INACTIVE`, `ALL`. **Use `ALL`** to see a brand's full history, not just running ads. |
| `ad_delivery_date_min` / `_max` | No | `YYYY-MM-DD`. |
| `languages` | No | JSON array of language codes. |
| `media_type` | No | `ALL`, `IMAGE`, `MEME`, `VIDEO`, `NONE`. (Filter only — **not** a returned field.) |
| `publisher_platforms` | No | JSON array: `FACEBOOK`, `INSTAGRAM`, `AUDIENCE_NETWORK`, `MESSENGER`, `THREADS`, `OCULUS`. |
| `search_type` | No | `KEYWORD_UNORDERED` (default) or `KEYWORD_EXACT_PHRASE`. |
| `fields` | No | Comma-separated (see below). If omitted you get only `id`. |
| `limit` | No | Page size (e.g. 25–100). Use cursor paging (`paging.next`) for more. |

> Country/page-id/language/platform list params must be **JSON-encoded arrays**
> in the query string (`fetch_ads.py` does this with `json.dumps`).

## Fields (request explicitly via `fields=`)

Confirmed present on the `ArchivedAd` node (v25.0):

- `id`
- `ad_snapshot_url` — **the URL whose rendered page holds the creative media.**
- `page_id`, `page_name`
- `ad_creative_bodies` — list of body texts (one per ad card)
- `ad_creative_link_titles`, `ad_creative_link_captions`, `ad_creative_link_descriptions`
- `ad_delivery_start_time`, `ad_delivery_stop_time`
- `publisher_platforms`, `languages`

Other available fields (data only present for political/issue ads): `bylines`,
`currency`, `spend`, `impressions`, `demographic_distribution`,
`delivery_by_region`, `estimated_audience_size`. These are typically empty for
commercial ads.

> `media_type` is a **filter parameter**, not a returned field — don't request it
> in `fields=`.

---

## Response shape

```json
{
  "data": [
    {
      "id": "1234567890",
      "page_name": "Tom Tailor",
      "ad_snapshot_url": "https://www.facebook.com/ads/archive/render_ad/?id=...&access_token=...",
      "ad_creative_bodies": ["..."],
      "ad_delivery_start_time": "2026-05-01",
      "publisher_platforms": ["FACEBOOK", "INSTAGRAM"]
    }
  ],
  "paging": { "cursors": {"after": "..."}, "next": "https://graph.facebook.com/v25.0/ads_archive?..." }
}
```

### `ad_snapshot_url` → media (VERIFIED 2026-06-24)
The endpoint returns **no direct image/video URL**. `ad_snapshot_url` points at
Meta's `render_ad` page, which is **JavaScript-rendered**: the creative loads
client-side from `scontent.*.fbcdn.net/v/…`; the static HTML only contains app
resources on `static.xx.fbcdn.net` (no creative). Consequences:
- A plain `requests` fetch + regex/BeautifulSoup will **not** find the creative.
  `scripts/download_media.py` therefore renders the page in headless Chromium
  (Playwright) and reads the largest creative image / the video from the DOM.
- The advertiser's profile pic is also a `scontent/v` image (≈60×60) — pick the
  **largest by area** to get the real creative.
- ⚠️ Do **not** send a Chrome-style `User-Agent` to render_ad on a raw HTTP fetch:
  Meta returns a 400 page for it, but serves HTML to the default python-requests
  UA. (Moot for the Playwright path, but relevant for the static fallback.)
- The access token is already baked into the returned `ad_snapshot_url`.

---

## Rate limits & paging
- The Ad Library API is rate-limited per app/user. On `(#4)`/`(#17)` errors, sleep
  and retry with backoff; keep `limit` modest and paginate via `paging.next`.
- Be polite when downloading media (the scripts use a single sequential pass).

## Example calls

```bash
# By brand name, all ads ever, Slovenia:
python scripts/fetch_ads.py --search-terms "Tom Tailor" --countries SI \
    --status ALL --limit 50 --env-file ../../.env --out ads.json

# By a known competitor Page ID (more precise than free-text):
curl -G "https://graph.facebook.com/v25.0/ads_archive" \
  --data-urlencode 'search_page_ids=["123456789"]' \
  --data-urlencode 'ad_reached_countries=["SI"]' \
  --data-urlencode 'ad_active_status=ALL' \
  --data-urlencode 'fields=id,page_name,ad_snapshot_url,ad_creative_bodies' \
  --data-urlencode "access_token=$META_ACCESS_TOKEN"
```
