#!/usr/bin/env python3
"""
fetch_ads.py — Query the Meta Ad Library (/ads_archive, Graph API v25.0).

Requires a USER access token with the `ads_read` permission, from a Meta
account that has completed identity + location confirmation at facebook.com/ID.
An App Access Token (app-id|app-secret) is NOT accepted by this endpoint.

The token is read from --access-token, the META_ACCESS_TOKEN env var, or an
.env file (--env-file). Results are printed and saved as JSON.

Usage:
    python fetch_ads.py --search-terms "Tom Tailor" --countries SI \
                        --status ALL --limit 25 --env-file "../../.env"
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import requests

API_VERSION = "v25.0"
ADS_ARCHIVE_URL = f"https://graph.facebook.com/{API_VERSION}/ads_archive"

DEFAULT_FIELDS = [
    "id",
    "ad_snapshot_url",
    "page_id",
    "page_name",
    "ad_creative_bodies",
    "ad_creative_link_titles",
    "ad_creative_link_captions",
    "ad_creative_link_descriptions",
    "ad_delivery_start_time",
    "ad_delivery_stop_time",
    "publisher_platforms",
    "languages",
]


def load_env_file(path: str) -> dict:
    """Minimal .env parser (no python-dotenv dependency)."""
    env = {}
    if not path or not os.path.exists(path):
        return env
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            # tolerate an inline comment ("VALUE  # note") — split on space-hash
            env[key.strip()] = val.split(" #", 1)[0].strip().strip('"').strip("'")
    return env


def resolve_token(args, env: dict) -> str:
    token = args.access_token or os.environ.get("META_ACCESS_TOKEN") or env.get("META_ACCESS_TOKEN")
    if token:
        return token
    app_id = env.get("META_APP_ID") or os.environ.get("META_APP_ID")
    app_secret = env.get("META_APP_SECRET") or os.environ.get("META_APP_SECRET")
    if app_id and app_secret:
        if args.allow_app_token:
            # An App Access Token is literally "{app_id}|{app_secret}". Meta's
            # docs say /ads_archive rejects it; --allow-app-token lets us prove
            # that empirically rather than assume it.
            print("WARNING: using an APP access token. /ads_archive normally "
                  "requires a USER token with ads_read from an identity-confirmed "
                  "account; this will likely return an auth error.", file=sys.stderr)
            return f"{app_id}|{app_secret}"
        sys.exit(
            "ERROR: Only META_APP_ID/META_APP_SECRET found. The /ads_archive "
            "endpoint rejects App Access Tokens — it needs a USER token with "
            "ads_read from an identity-confirmed account. Add META_ACCESS_TOKEN, "
            "or pass --allow-app-token to test the app token anyway."
        )
    sys.exit("ERROR: no token. Set META_ACCESS_TOKEN (user token with ads_read).")


def search_ads(token, search_terms, countries, status, limit, fields, page_ids=None):
    params = {
        "access_token": token,
        "ad_reached_countries": json.dumps(countries),   # API wants a JSON array
        "ad_type": "ALL",
        "ad_active_status": status,
        "fields": ",".join(fields),
        "limit": limit,
    }
    # Prefer page IDs — precise, no keyword spam. Use discover_pages.py to find them.
    if page_ids:
        params["search_page_ids"] = json.dumps(page_ids)   # API wants a JSON array
    if search_terms:
        params["search_terms"] = search_terms
    resp = requests.get(ADS_ARCHIVE_URL, params=params, timeout=60)
    if resp.status_code != 200:
        # Surface Meta's error body — it explains auth/permission failures clearly.
        try:
            err = resp.json().get("error", {})
        except ValueError:
            err = {"message": resp.text[:500]}
        sys.exit(f"ERROR {resp.status_code}: {err.get('message')}\n  full: {err}")
    return resp.json()


def main() -> int:
    ap = argparse.ArgumentParser(description="Query the Meta Ad Library.")
    ap.add_argument("--search-terms", default="")
    ap.add_argument("--page-ids", nargs="+", default=None,
                    help="fetch by Facebook Page ID(s) — precise, avoids keyword spam. "
                         "Find them with discover_pages.py. Preferred over --search-terms.")
    ap.add_argument("--countries", nargs="+", default=["SI"])
    ap.add_argument("--status", default="ALL", choices=["ALL", "ACTIVE", "INACTIVE"])
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--access-token", default=None)
    ap.add_argument("--allow-app-token", action="store_true",
                    help="fall back to an app token built from META_APP_ID|META_APP_SECRET")
    ap.add_argument("--env-file", default=None)
    ap.add_argument("--out", default="ads.json")
    args = ap.parse_args()

    if not args.search_terms and not args.page_ids:
        sys.exit("ERROR: pass --page-ids (preferred) or --search-terms.")

    env = load_env_file(args.env_file)
    token = resolve_token(args, env)

    data = search_ads(token, args.search_terms, args.countries, args.status,
                      args.limit, DEFAULT_FIELDS, page_ids=args.page_ids)
    ads = data.get("data", [])
    selector = (f"page_ids={args.page_ids}" if args.page_ids
                else f"search_terms={args.search_terms!r}")
    print(f"Returned {len(ads)} ad(s) for {selector} "
          f"countries={args.countries} status={args.status}")

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    print(f"Saved full response -> {args.out}")

    for i, ad in enumerate(ads[:3]):
        print(f"\n--- ad #{i} ---")
        print("  page_name:", ad.get("page_name"))
        print("  id:", ad.get("id"))
        bodies = ad.get("ad_creative_bodies") or []
        if bodies:
            print("  body:", (bodies[0][:120] + "…") if len(bodies[0]) > 120 else bodies[0])
        print("  snapshot:", ad.get("ad_snapshot_url"))

    if ads:
        print("\nFIRST_SNAPSHOT_URL=" + (ads[0].get("ad_snapshot_url") or ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
