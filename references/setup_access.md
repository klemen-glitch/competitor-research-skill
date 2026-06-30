# Getting Meta Ad Library API access (one-time setup)

You only do this once. Budget a few days because of identity confirmation.

## 1. Have a Meta developer app
- Go to https://developers.facebook.com/apps/ and create an app (type "Other" /
  "Business" is fine), or reuse one. Note the **App ID** and **App Secret**
  (Settings → Basic).
- You don't need to make the app Live or submit for App Review for Ad Library
  reads — being an admin/developer/tester on the app is enough.

## 2. Confirm your identity + location (the mandatory gate)
Two distinct things live at **[facebook.com/ID](https://facebook.com/id)** —
general identity confirmation is NOT enough on its own:
1. **Confirm identity** (upload a government ID). May already show "confirmed".
2. **Complete the "Running ads about social issues, elections or politics"
   confirmation** — this is the part that actually unlocks the API:
   `facebook.com/id` → card "Confirm your identity → Get started" → choose
   **"Running ads about social issues, elections or politics"** → select your
   **country** → confirm. The breadcrumb should then read
   *"Running ads … — [country] · Confirmed"*. (Even though political ads are banned
   in the EU, Meta still requires this confirmation to use the Ad Library API.)
- In some countries location confirmation needs a mailed letter with a code
  (multi-day). If identity + 2FA are already set it may confirm instantly.
- ⏳ Until step 2 is **Confirmed**, `/ads_archive` returns `code 10 / subcode
  2332002` ("Authorisation and login needed") even with a valid `ads_read` token.
- The confirmation is tied to the **personal account** that completes it. A
  system-user token (see below) is a *different* identity and is NOT covered.

## 3. Generate a USER access token with `ads_read`
- Open the **[Graph API Explorer](https://developers.facebook.com/tools/explorer/)**.
- **Meta App** → select your app.
- **User or Page** → **Get User Access Token**.
- **Permissions** → add **`ads_read`**.
- **Generate Access Token** → authorize in the popup → copy the token.
- ⚠️ This Explorer token is short-lived (~1–2 h).

## 4. (Recommended) Exchange for a long-lived token (~60 days)
```bash
python scripts/get_token.py long-lived --env-file ../../.env
```
Copy the printed token back into `.env` as `META_ACCESS_TOKEN`.

## 5. Store credentials in a gitignored `.env`
```dotenv
META_APP_ID=your_app_id
META_APP_SECRET=your_app_secret      # keep secret; rotate if ever exposed
META_ACCESS_TOKEN=EAA...             # the user token from step 3/4
```

## 6. Verify
```bash
python scripts/get_token.py debug --env-file ../../.env
# Expect: /me returns your name, granted scopes include ads_read, token is_valid=true
python scripts/fetch_ads.py --search-terms "Nike" --countries SI --status ALL \
    --limit 5 --env-file ../../.env --out /tmp/ads.json
# Expect: "Returned N ad(s)" and at least one ad_snapshot_url
```

## Token types — what works
| Token | Works for `ads_archive`? |
|---|---|
| App token (`app_id\|app_secret`) | ❌ No — `code 10 / 2332004` |
| User token **without** the "Running ads…" confirmation | ❌ No — `code 10 / 2332002` |
| Personal user token + `ads_read` + confirmed (step 2) | ✅ Yes — the reliable path |
| System User token (never-expires) | ⚠️ Only if that system user's own identity is confirmed — a personal account's confirmation does NOT cover it (verified: returns `2332002`). |

> **Tip vs. longevity trade-off:** the never-expiring System User token is great
> for automation but its identity usually isn't confirmable, so in practice use a
> **personal** user token, exchanged to long-lived (~60 days) via
> `get_token.py long-lived`, and refresh it before expiry.
