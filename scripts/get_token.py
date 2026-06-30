#!/usr/bin/env python3
"""
get_token.py — Helper for Meta Ad Library access tokens.

Subcommands:
  debug        Validate a token: who it belongs to, granted scopes, expiry.
  long-lived   Exchange a short-lived USER token for a long-lived (~60-day) one.
  app          Print the App Access Token (app_id|app_secret).

IMPORTANT: /ads_archive needs a USER token with `ads_read` from an account that
completed identity confirmation at facebook.com/ID. The App Access Token printed
by `app` is rejected by /ads_archive (error code 10) — it exists here only for
completeness / debugging other endpoints.

Reads META_APP_ID, META_APP_SECRET, META_ACCESS_TOKEN from --env-file or the
environment.

Examples:
  python get_token.py debug       --env-file ../../.env
  python get_token.py long-lived  --env-file ../../.env   # prints the new token
  python get_token.py app         --env-file ../../.env
"""

from __future__ import annotations

import argparse
import os
import sys

import requests

API_VERSION = "v25.0"
GRAPH = f"https://graph.facebook.com/{API_VERSION}"


def load_env_file(path: str) -> dict:
    env = {}
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    # tolerate an inline comment ("VALUE  # note") — split on space-hash
                    env[k.strip()] = v.split(" #", 1)[0].strip().strip('"').strip("'")
    return env


def _get(name, args, env):
    return getattr(args, name.lower(), None) or os.environ.get(name) or env.get(name)


def cmd_debug(args, env):
    token = _get("META_ACCESS_TOKEN", args, env)
    if not token:
        sys.exit("ERROR: no META_ACCESS_TOKEN to debug.")
    me = requests.get(f"{GRAPH}/me", params={"access_token": token, "fields": "id,name"}, timeout=30)
    print("/me:", me.status_code, me.json())
    perms = requests.get(f"{GRAPH}/me/permissions", params={"access_token": token}, timeout=30)
    granted = [p["permission"] for p in perms.json().get("data", []) if p.get("status") == "granted"]
    print("granted scopes:", granted)
    if "ads_read" not in granted:
        print("WARNING: 'ads_read' is NOT granted — /ads_archive will fail.", file=sys.stderr)

    # debug_token needs an app token to inspect expiry/type.
    app_id = _get("META_APP_ID", args, env)
    app_secret = _get("META_APP_SECRET", args, env)
    if app_id and app_secret:
        dbg = requests.get(
            f"{GRAPH}/debug_token",
            params={"input_token": token, "access_token": f"{app_id}|{app_secret}"},
            timeout=30,
        )
        data = dbg.json().get("data", {})
        print("token type:", data.get("type"))
        exp = data.get("expires_at")
        print("expires_at:", exp, "(0 = never / long-lived)" if exp == 0 else "")
        print("is_valid:", data.get("is_valid"))


def cmd_long_lived(args, env):
    token = _get("META_ACCESS_TOKEN", args, env)
    app_id = _get("META_APP_ID", args, env)
    app_secret = _get("META_APP_SECRET", args, env)
    if not (token and app_id and app_secret):
        sys.exit("ERROR: need META_ACCESS_TOKEN, META_APP_ID and META_APP_SECRET.")
    r = requests.get(
        f"{GRAPH}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "fb_exchange_token": token,
        },
        timeout=30,
    )
    if r.status_code != 200:
        sys.exit(f"ERROR {r.status_code}: {r.text[:400]}")
    data = r.json()
    days = round(data.get("expires_in", 0) / 86400, 1) if data.get("expires_in") else "n/a"
    print(f"# long-lived token (expires in ~{days} days):", file=sys.stderr)
    print(data["access_token"])  # stdout: just the token, easy to capture


def cmd_app(args, env):
    app_id = _get("META_APP_ID", args, env)
    app_secret = _get("META_APP_SECRET", args, env)
    if not (app_id and app_secret):
        sys.exit("ERROR: need META_APP_ID and META_APP_SECRET.")
    print("# NOTE: this app token is REJECTED by /ads_archive (use a user token).", file=sys.stderr)
    print(f"{app_id}|{app_secret}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Meta Ad Library token helper.")
    ap.add_argument("command", choices=["debug", "long-lived", "app"])
    ap.add_argument("--env-file", default=None)
    ap.add_argument("--meta-access-token", dest="meta_access_token", default=None)
    ap.add_argument("--meta-app-id", dest="meta_app_id", default=None)
    ap.add_argument("--meta-app-secret", dest="meta_app_secret", default=None)
    args = ap.parse_args()
    env = load_env_file(args.env_file)
    {"debug": cmd_debug, "long-lived": cmd_long_lived, "app": cmd_app}[args.command](args, env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
