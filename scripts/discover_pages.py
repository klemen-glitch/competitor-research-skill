#!/usr/bin/env python3
"""
discover_pages.py — Find competitors' real Facebook Page IDs from the Ad Library.

WHY THIS EXISTS: querying /ads_archive by `search_terms` is noisy — in many
markets the keyword results are dominated by spam (drama-serial / novel / movie
"continue reading" ads that merely *contain* your words). The reliable path is
to fetch by `search_page_ids`, but first you need the real numeric Page IDs.

This script searches a list of NICHE terms in a country, aggregates every
advertiser that shows up (page_id -> page_name + ad count), drops obvious spam,
flags the pages whose NAME looks relevant to the niche, and prints a ranked
table plus a JSON map you can feed straight into:

    fetch_ads.py --page-ids <id1> <id2> ...   (clean, no keyword spam)

It does NOT decide for you — it surfaces candidates so a human (or the calling
agent) can confirm which Page IDs are the real competitors, exactly like the
skill's "confirm the competitor list" step.

Requires a USER access token with `ads_read` (same as fetch_ads.py).

Usage:
    python discover_pages.py \
        --terms "bespoke suit" "tailor Dubai" "sherwani" "made to measure suit" \
        --countries AE \
        --relevance "tailor|bespoke|suit|sherwani|menswear|couture|atelier|fashion|garment|stitch" \
        --status ALL --limit 100 --pages 2 \
        --env-file ../.env --out out/discovered_pages.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict

import requests

API_VERSION = "v25.0"
ADS_ARCHIVE_URL = f"https://graph.facebook.com/{API_VERSION}/ads_archive"

FIELDS = [
    "id", "page_id", "page_name", "ad_creative_bodies",
    "publisher_platforms", "ad_delivery_start_time",
]

# Default spam signature: drama-serial / novel / streaming "advertorial" pages
# that flood keyword searches. Tune with --spam.
DEFAULT_SPAM = (
    r"drama|novel|movie|series|chapter|romance|stream|\bread\b|flareflow|"
    r"episode|webtoon|\bshort\b|fiction|story|stories|\btv\b|binge|saga|"
    r"netshort|reelshort|books?\b"
)


def load_env_file(path):
    """Minimal .env parser (mirrors fetch_ads.py — keep scripts standalone)."""
    env = {}
    if not path or not os.path.exists(path):
        return env
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            env[key.strip()] = val.split(" #", 1)[0].strip().strip('"').strip("'")
    return env


def resolve_token(args, env):
    token = (args.access_token or os.environ.get("META_ACCESS_TOKEN")
             or env.get("META_ACCESS_TOKEN"))
    if not token:
        sys.exit("ERROR: no token. Set META_ACCESS_TOKEN (user token with ads_read).")
    return token


def search(token, term, countries, status, limit, max_pages):
    """Search one term; follow paging up to max_pages. Returns list of ads."""
    params = {
        "access_token": token,
        "ad_reached_countries": json.dumps(countries),
        "ad_type": "ALL",
        "ad_active_status": status,
        "search_terms": term,
        "fields": ",".join(FIELDS),
        "limit": limit,
    }
    url = ADS_ARCHIVE_URL
    out = []
    for _ in range(max(1, max_pages)):
        resp = requests.get(url, params=params, timeout=60)
        params = None  # paging "next" is a full URL; don't re-send params
        if resp.status_code != 200:
            try:
                err = resp.json().get("error", {})
            except ValueError:
                err = {"message": resp.text[:300]}
            print(f"  ! term={term!r} HTTP {resp.status_code}: {err.get('message')}",
                  file=sys.stderr)
            break
        body = resp.json()
        out += body.get("data", [])
        url = body.get("paging", {}).get("next")
        if not url:
            break
    return out


def main():
    ap = argparse.ArgumentParser(description="Discover competitor Page IDs from the Meta Ad Library.")
    ap.add_argument("--terms", nargs="+", required=True,
                    help="niche search terms, e.g. 'bespoke suit' 'tailor Dubai' 'sherwani'")
    ap.add_argument("--countries", nargs="+", default=["AE"])
    ap.add_argument("--status", default="ALL", choices=["ALL", "ACTIVE", "INACTIVE"])
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--pages", type=int, default=2, help="paging depth per term")
    ap.add_argument("--relevance", default="",
                    help="regex of words a real competitor's PAGE NAME likely contains "
                         "(matches are flagged with a star and ranked first)")
    ap.add_argument("--spam", default=DEFAULT_SPAM,
                    help="regex of page-name spam signatures to drop")
    ap.add_argument("--min-ads", type=int, default=1,
                    help="drop pages with fewer than this many matching ads")
    ap.add_argument("--access-token", default=None)
    ap.add_argument("--env-file", default=None)
    ap.add_argument("--out", default="discovered_pages.json")
    args = ap.parse_args()

    env = load_env_file(args.env_file)
    token = resolve_token(args, env)

    spam_re = re.compile(args.spam, re.I) if args.spam else None
    rel_re = re.compile(args.relevance, re.I) if args.relevance else None

    pages = defaultdict(lambda: {"name": "", "count": 0, "terms": set(), "sample": ""})
    for term in args.terms:
        ads = search(token, term, args.countries, args.status, args.limit, args.pages)
        print(f"  term {term!r}: {len(ads)} ad(s)")
        for a in ads:
            pid, pn = a.get("page_id"), a.get("page_name", "")
            if not pid:
                continue
            if spam_re and spam_re.search(pn):
                continue
            rec = pages[pid]
            rec["name"] = pn
            rec["count"] += 1
            rec["terms"].add(term)
            if not rec["sample"]:
                body = (a.get("ad_creative_bodies") or [""])[0].replace("\n", " ")
                rec["sample"] = body[:90]

    # rank: relevant-name pages first, then by ad count
    items = [(pid, r) for pid, r in pages.items() if r["count"] >= args.min_ads]
    items.sort(key=lambda kv: (rel_re.search(kv[1]["name"]) is None if rel_re else False,
                               -kv[1]["count"]))

    print(f"\n=== {len(items)} candidate advertiser page(s) "
          f"[{','.join(args.countries)}] ===")
    print(f"{'':2} {'PAGE_ID':18} | {'PAGE NAME':36} | ads | terms")
    relevant = {}
    for pid, r in items:
        star = "★" if (rel_re and rel_re.search(r["name"])) else " "
        if star == "★":
            relevant[pid] = r["name"]
        print(f" {star} {pid:18} | {r['name'][:36]:36} | {r['count']:3} | "
              f"{sorted(r['terms'])[:2]}")

    out = {pid: {"name": r["name"], "count": r["count"],
                 "terms": sorted(r["terms"]), "sample": r["sample"],
                 "relevant": bool(rel_re and rel_re.search(r["name"]))}
           for pid, r in items}
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    print(f"\nSaved {len(out)} candidates -> {args.out}")
    if relevant:
        print("★ name-relevant Page IDs (most likely real competitors):")
        print("  " + " ".join(relevant))
        print("\nNext: confirm these, then fetch each cleanly:")
        print(f"  python fetch_ads.py --page-ids {' '.join(list(relevant)[:5])} "
              f"--countries {' '.join(args.countries)} --status ALL --limit 40 "
              f"--env-file <env> --out out/<competitor>/ads.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
