#!/usr/bin/env python3
"""
download_media.py — Download the creative (image or video) behind a Meta Ad
Library `ad_snapshot_url`.

The `ad_snapshot_url` returned by /ads_archive points at a Meta-hosted page
(…/ads/archive/render_ad/?id=…&access_token=…). VERIFIED 2026-06-24: that page is
**JavaScript-rendered** — the creative is loaded client-side from
`scontent.*.fbcdn.net/v/…`, so a plain HTTP fetch of the HTML does NOT contain
the media (only app resources on static.xx.fbcdn.net). Therefore the primary
extractor renders the page in headless Chromium (Playwright) and reads the
largest creative image (or the video) from the DOM. A static regex/BeautifulSoup
pass is kept only as a best-effort fallback.

Notes:
- Do NOT send a browser-like User-Agent to render_ad on a raw HTTP fetch: Meta
  returns a 400 page for Chrome-style UAs but serves HTML to the default UA.
- The advertiser's 60x60 profile picture is also a scontent/v image — we pick the
  largest image by rendered area to skip it.

Usage:
    python download_media.py "<ad_snapshot_url>" [--out DIR] [--name NAME]
                             [--no-browser]            # static-only (rarely works)
                             [--debug-html PATH] [--dump-html-always]

Exit codes: 0 = media downloaded & looks valid, 2 = no media URL found,
3 = download/validation failed, 4 = fetch/render error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

import requests

try:
    from bs4 import BeautifulSoup
    _HAS_BS4 = True
except ImportError:
    _HAS_BS4 = False

# JS that runs inside the rendered render_ad page. Returns [[kind, url], ...] with
# videos first, then creative images largest-first (skips the tiny profile pic).
_PAGE_EXTRACT_JS = """
() => {
  const out = [];
  document.querySelectorAll('video, video source').forEach(v => {
    if (v.src && v.src.startsWith('http')) out.push(['video', v.src]);
  });
  const imgs = [...document.querySelectorAll('img')]
    .filter(i => i.src && i.src.includes('scontent') && i.src.includes('/v/'));
  imgs.sort((a, b) => (b.naturalWidth*b.naturalHeight) - (a.naturalWidth*a.naturalHeight));
  imgs.forEach(i => out.push(['image', i.src]));
  return out;
}
"""

_SIGNATURES = [
    (b"\xFF\xD8\xFF", "image", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", "image", ".png"),
    (b"GIF87a", "image", ".gif"),
    (b"GIF89a", "image", ".gif"),
]


# ----------------------------- browser extractor -----------------------------

def extract_via_browser(url: str, debug_html: str | None = None) -> list[tuple[str, str]]:
    """Render the snapshot page in headless Chromium and return [(kind, url), …]."""
    from playwright.sync_api import sync_playwright  # imported lazily

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=60000)
            # Wait until a real creative image (not the 60x60 avatar) has loaded.
            try:
                page.wait_for_function(
                    "() => [...document.querySelectorAll('img')]"
                    ".some(i => i.src.includes('scontent') && i.src.includes('/v/')"
                    " && i.naturalWidth > 200)",
                    timeout=15000,
                )
            except Exception:
                pass  # video-only ads, or slow — still try to read what's there
            if debug_html:
                with open(debug_html, "w", encoding="utf-8") as fh:
                    fh.write(page.content())
            found = page.evaluate(_PAGE_EXTRACT_JS)
        finally:
            browser.close()

    seen, result = set(), []
    for kind, u in found:
        if u and u not in seen:
            seen.add(u)
            result.append((f"browser:{kind}", u))
    return result


# ------------------------------ static fallback ------------------------------

MEDIA_KEYS = [
    "video_hd_url", "watermarked_video_hd_url", "video_sd_url",
    "watermarked_video_sd_url", "original_image_url", "resized_image_url",
    "image_url", "video_preview_image_url",
]
_KEY_RE = re.compile(r'"(' + "|".join(MEDIA_KEYS) + r')"\s*:\s*"((?:[^"\\]|\\.)*)"')


def fetch_html(url: str) -> str:
    resp = requests.get(url, timeout=60)  # no custom UA — render_ad rejects Chrome UA
    resp.raise_for_status()
    return resp.text


def _looks_like_media(u: str) -> bool:
    if not u or not u.startswith("http"):
        return False
    if "rsrc.php" in u or "static." in u:  # app resources, not creative
        return False
    if "scontent" in u or "fbcdn.net" in u:
        return True
    return bool(re.search(r"\.(jpg|jpeg|png|gif|webp|mp4|mov|webm)(\?|$)", u, re.I))


def extract_static(html: str) -> list[tuple[str, str]]:
    found, seen = [], set()

    def add(src, raw):
        try:
            u = json.loads('"' + raw + '"')
        except json.JSONDecodeError:
            u = raw.replace("\\/", "/")
        if _looks_like_media(u) and u not in seen:
            seen.add(u)
            found.append((src, u))

    by_key: dict[str, list[str]] = {}
    for m in _KEY_RE.finditer(html):
        by_key.setdefault(m.group(1), []).append(m.group(2))
    for key in MEDIA_KEYS:
        for raw in by_key.get(key, []):
            add(key, raw)

    if _HAS_BS4:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup.find_all(["video", "source"]):
            add("dom:<%s>" % tag.name, tag.get("src", ""))
        for img in soup.find_all("img"):
            add("dom:<img>", img.get("src", ""))
    return found


# --------------------------------- download ----------------------------------

def _sniff(path: str) -> tuple[str, str | None]:
    with open(path, "rb") as fh:
        head = fh.read(32)
    for sig, kind, ext in _SIGNATURES:
        if head.startswith(sig):
            return kind, ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image", ".webp"
    if head[4:8] == b"ftyp":
        return "video", ".mp4"
    if head[:4] == b"\x1aE\xdf\xa3":
        return "video", ".webm"
    return "unknown", None


def download_file(url: str, out_dir: str, basename: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    tmp = os.path.join(out_dir, basename + ".part")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(tmp, "wb") as fh:
            for chunk in r.iter_content(chunk_size=65536):
                fh.write(chunk)
    kind, ext = _sniff(tmp)
    final = os.path.join(out_dir, basename + (ext or ".bin"))
    os.replace(tmp, final)
    return final


def main() -> int:
    ap = argparse.ArgumentParser(description="Download media behind a Meta ad_snapshot_url.")
    ap.add_argument("snapshot_url")
    ap.add_argument("--out", default="media")
    ap.add_argument("--name", default="ad_creative")
    ap.add_argument("--no-browser", action="store_true", help="static-only (no Playwright)")
    ap.add_argument("--debug-html", help="write the (rendered) HTML here")
    ap.add_argument("--dump-html-always", action="store_true")
    args = ap.parse_args()

    candidates: list[tuple[str, str]] = []
    if not args.no_browser:
        try:
            candidates = extract_via_browser(args.snapshot_url, args.debug_html)
        except ImportError:
            print("WARNING: Playwright not installed; falling back to static parse. "
                  "Install with: pip install playwright && playwright install chromium",
                  file=sys.stderr)
        except Exception as e:
            print(f"WARNING: browser render failed ({e}); trying static parse.", file=sys.stderr)

    if not candidates:  # static fallback (rarely yields creative on current Meta HTML)
        try:
            html = fetch_html(args.snapshot_url)
        except requests.RequestException as e:
            print(f"ERROR: failed to fetch snapshot page: {e}", file=sys.stderr)
            return 4
        if args.dump_html_always and args.debug_html:
            with open(args.debug_html, "w", encoding="utf-8") as fh:
                fh.write(html)
        candidates = extract_static(html)
        if not candidates:
            dbg = args.debug_html or os.path.join(args.out, args.name + ".debug.html")
            os.makedirs(os.path.dirname(dbg) or ".", exist_ok=True)
            with open(dbg, "w", encoding="utf-8") as fh:
                fh.write(html)
            print("ERROR: no media URL found (static). The page is JS-rendered — run "
                  f"with Playwright. Raw HTML saved to {dbg}.", file=sys.stderr)
            return 2

    print(f"Found {len(candidates)} media candidate(s):")
    for src, u in candidates[:8]:
        print(f"  [{src}] {u.split('?')[0][:110]}")

    src, best = candidates[0]
    print(f"\nDownloading best candidate via [{src}] …")
    try:
        path = download_file(best, args.out, args.name)
    except requests.RequestException as e:
        print(f"ERROR: download failed: {e}", file=sys.stderr)
        return 3

    kind, _ = _sniff(path)
    size = os.path.getsize(path)
    print(f"Saved: {path}\n  kind={kind}  size={size} bytes")
    if kind == "unknown" or size < 1024:
        print("ERROR: file does not look like a valid image/video.", file=sys.stderr)
        return 3
    print("OK: file looks like a valid", kind)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
