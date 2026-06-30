#!/usr/bin/env python3
"""
build_proposal.py — turn one spec JSON into a full client deliverable set:

  1. <client>_Proposal.pdf            — branded A4 PDF (Whole. design)
  2. web/ + <client>_web_bundle.zip   — responsive web build, videos play INLINE
                                        (drag-drop the zip/folder to vercel.com/new)
  3. <client>_Proposal_shareable.html — ONE self-contained file, videos embedded
                                        as base64 (no host, no token) — send as-is

Same brand every time (deep green #124E45 / lime #AEE57F / Inter), driven by
references/templates/brand_print.css + brand_web.css. Competitor "evidence" pages
show REAL ad creatives downloaded by download_media.py; each card links to the
PUBLIC Meta Ad Library page for that ad (facebook.com/ads/library/?id=<ad_id>) —
never the token-bearing snapshot URL.

Usage:
    python build_proposal.py --spec proposal_spec.json \
        --assets-dir out/<client>/creatives --out-dir out/<client>/deliverables \
        [--chrome "/path/to/Chrome"] [--no-pdf]

The spec schema is documented in references/proposal_builder.md; a runnable
example is references/proposal_spec.example.json. Media filenames in the spec
(poster/video) are resolved against --assets-dir.

SECURITY: run scrub on your fetched ads first (the snapshot URLs carry your
token). build_proposal never embeds tokens; it only uses ad_id for public links.
"""

from __future__ import annotations

import argparse
import base64
import html as _html
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, "..", "references", "templates")
META_LIB = "https://www.facebook.com/ads/library/?id={}"

MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def esc(s):
    # idempotent: unescape first so pre-encoded entities (&amp;) aren't double-escaped.
    return _html.escape(_html.unescape(str(s)), quote=True) if s is not None else ""


def read_css(name):
    with open(os.path.join(TPL, name), encoding="utf-8") as fh:
        return fh.read()


# ---------------------------------------------------------------- components
def pill_row(items, cls="pill"):
    return "".join(f'<span class="{cls}">{esc(x)}</span>' for x in items)


def ticks(items):
    return "<ul class=\"ticks\">" + "".join(f"<li>{x}</li>" for x in items) + "</ul>"


def play_overlay():
    return ('<div style="position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);'
            'width:46px;height:46px;border-radius:9999px;background:rgba(18,78,69,.82);'
            'display:flex;align-items:center;justify-content:center;">'
            '<div style="width:0;height:0;border-left:15px solid #fff;border-top:9px solid transparent;'
            'border-bottom:9px solid transparent;margin-left:4px;"></div></div>')


def creative_card(c, mode):
    """mode: 'print' (poster img + link) or 'web' (inline <video>)."""
    is_video = c.get("type", "video") == "video"
    ratio = c.get("ratio", "9/16")
    url = META_LIB.format(c["ad_id"]) if c.get("ad_id") else None
    tag = ("▶ WATCH" if mode == "print" else "▶ VIDEO") if is_video else ("VIEW AD" if mode == "print" else "IMAGE")
    brand, meta, cap = esc(c.get("brand", "")), esc(c.get("meta", "")), c.get("caption", "")
    poster = "assets/" + c["poster"]
    label = ("↗ Click to watch on Meta Ad Library" if is_video else "↗ Open this ad on Meta Ad Library")

    if mode == "print":
        media = (f'<img src="{poster}" style="width:100%;height:100%;object-fit:cover;display:block;">')
        overlay = play_overlay() if is_video else ""
        inner = (f'<div style="position:relative;border-radius:14px;overflow:hidden;border:1px solid var(--hair);'
                 f'box-shadow:0 6px 18px rgba(15,23,42,.08);aspect-ratio:{ratio};">'
                 f'<img src="{poster}" style="width:100%;height:100%;object-fit:cover;display:block;">'
                 f'<span style="position:absolute;top:8px;left:8px;background:var(--green);color:#fff;font-size:9px;'
                 f'font-weight:700;padding:3px 9px;border-radius:9999px;">{tag}</span>{overlay}</div>')
        link = (f'<div style="font-size:8.5px;color:var(--green);font-weight:700;margin-top:4px;">{label}</div>'
                if url else "")
        wrap_open = f'<a href="{url}" target="_blank" style="text-decoration:none;color:inherit;">' if url else "<div>"
        wrap_close = "</a>" if url else "</div>"
        return (f'<div style="flex:1;">{wrap_open}{inner}'
                f'<div style="font-weight:700;color:var(--ink);font-size:11px;margin-top:7px;">{brand}</div>'
                f'<div style="font-size:8.5px;color:#94A3B8;font-weight:600;letter-spacing:.3px;'
                f'text-transform:uppercase;margin-top:1px;">{meta}</div>'
                f'<div style="font-size:9.5px;color:var(--body);line-height:1.35;margin-top:3px;">{cap}</div>'
                f'{link}{wrap_close}</div>')

    # web mode
    rcls = "v916" if ratio.replace(" ", "") in ("9/16", "9:16") else "v34"
    if is_video and c.get("video"):
        media = (f'<video controls preload="metadata" playsinline poster="{poster}">'
                 f'<source src="assets/{c["video"]}" type="video/mp4"></video>')
    else:
        media = f'<img src="{poster}" alt="{brand}">'
    link = f'<a class="meta-link" href="{url}" target="_blank" rel="noopener">{label}</a>' if url else ""
    return (f'<div><div class="cardvid {rcls}">'
            f'<span class="badge-tag">{tag}</span>{media}</div>'
            f'<div style="font-weight:700;color:var(--ink);font-size:12px;margin-top:8px;">{brand}</div>'
            f'<div style="font-size:9px;color:#94A3B8;font-weight:600;letter-spacing:.3px;'
            f'text-transform:uppercase;margin-top:1px;">{meta}</div>'
            f'<div style="font-size:10.5px;color:var(--body);line-height:1.4;margin-top:3px;">{cap}</div>{link}</div>')


def page(tag, inner):
    return (f'<section class="page"><div class="phead"><div class="wordmark">whole<span class="dot">.</span></div>'
            f'<div class="tag">{esc(tag)}</div></div>{inner}'
            f'<div class="pfoot"><small>{esc(FOOTER)}</small><small>00</small></div></section>')


def head(title, kicker, h2):
    return (f'<div class="kicker">{esc(kicker)}</div><h2>{h2}</h2><div class="section-rule"></div>')


# ---------------------------------------------------------------- scenarios
def compute_scenarios(funnel):
    spend = funnel["ad_spend"]
    rows = []
    for s in funnel["scenarios"]:
        leads = round(spend / s["cpl"])
        answered = round(leads * s["answer"])
        sales = round(answered * s["close"])
        cpa = spend / sales if sales else 0
        rev = sales * s["aov"]
        roas = rev / spend if spend else 0
        rows.append({**s, "leads": leads, "answered": answered, "sales": sales,
                     "cpa": cpa, "rev": rev, "roas": roas})
    return spend, rows


def money(x):
    return f"${x:,.0f}"


# ---------------------------------------------------------------- body build
FOOTER = ""


def build_body(spec, mode):
    global FOOTER
    c = spec["client"]
    FOOTER = spec.get("footer", f'whole. marketing — confidential proposal for {c["name"]}')
    out = []

    # COVER ----------------------------------------------------------------
    cov = spec.get("cover", {})
    out.append(f'''<section class="page" style="background:var(--green);padding:0;color:#fff;">
  <div style="padding:20mm 18mm;height:297mm;display:flex;flex-direction:column;">
    <div class="wordmark on-dark">whole<span class="dot">.</span></div>
    <div style="margin-top:auto;margin-bottom:auto;">
      <div style="font-weight:700;font-size:12px;letter-spacing:3px;text-transform:uppercase;color:var(--lime);margin-bottom:18px;">{esc(cov.get("eyebrow","Paid-Media Growth Proposal"))}</div>
      <h1 style="color:#fff;font-size:54px;line-height:1.05;">{esc(c["name"])}</h1>
      <h1 style="color:#fff;font-size:30px;line-height:1.15;font-weight:700;margin-top:10px;max-width:150mm;">{cov.get("subtitle","Competitor Intelligence &amp; Lead-Generation Blueprint")}</h1>
      <div style="height:6px;width:120px;background:var(--lime);border-radius:9999px;margin-top:22px;"></div>
      <p style="color:#D7EFE0;font-size:14px;margin-top:22px;max-width:140mm;line-height:1.6;">{cov.get("blurb","")}</p>
    </div>
    <div style="display:flex;justify-content:space-between;align-items:flex-end;border-top:1px solid rgba(255,255,255,.25);padding-top:14px;">
      <div><div style="font-size:11px;color:var(--lime);font-weight:700;letter-spacing:1px;">PREPARED BY</div>
        <div style="font-size:13px;color:#fff;font-weight:600;">{esc(spec.get("agency",{}).get("name","whole. marketing"))}</div></div>
      <div style="text-align:right;"><div style="font-size:11px;color:var(--lime);font-weight:700;letter-spacing:1px;">MARKET / DATE</div>
        <div style="font-size:13px;color:#fff;font-weight:600;">{esc(c.get("market",""))} · {esc(c.get("date",""))}</div></div>
    </div>
  </div>
</section>''')

    # EXEC SUMMARY ---------------------------------------------------------
    if spec.get("exec_summary"):
        e = spec["exec_summary"]
        stats = "".join(f'<div class="stat"><div class="num">{esc(s["num"])}</div><div class="lbl">{esc(s["lbl"])}</div></div>'
                        for s in e.get("stats", []))
        inner = head("x", e.get("kicker", "The Opportunity"), e["headline"])
        inner += f'<p class="lead">{e["paragraph"]}</p>'
        if e.get("callout"):
            inner += f'<div class="callout"><p>{e["callout"]}</p></div>'
        cols = ""
        if e.get("recommend"):
            cols += f'<div><h3>{esc(e.get("recommend_title","What we recommend"))}</h3>{ticks(e["recommend"])}</div>'
        if stats:
            cols += f'<div><h3>{esc(e.get("stats_title","The economics at a glance"))}</h3><div class="stats" style="flex-direction:column;gap:10px;">{stats}</div></div>'
        if cols:
            inner += f'<div class="two" style="margin-top:14px;">{cols}</div>'
        if e.get("note"):
            inner += f'<p class="note">{e["note"]}</p>'
        out.append(page("Executive Summary", inner))

    # CLIENT SNAPSHOT ------------------------------------------------------
    if spec.get("snapshot"):
        s = spec["snapshot"]
        cards = "".join(f'<div class="card{" alt" if i%2 else ""}"><h3>{esc(b["t"])}</h3><p>{b["d"]}</p></div>'
                        for i, b in enumerate(s["blocks"]))
        inner = head("x", s.get("kicker", "Who We're Growing"), s["headline"])
        half = (len(s["blocks"]) + 1) // 2
        left = "".join(f'<div class="card"><h3>{esc(b["t"])}</h3><p>{b["d"]}</p></div>' for b in s["blocks"][:half])
        right = "".join(f'<div class="card{" alt" if (j==len(s["blocks"][half:])-1) else ""}"><h3>{esc(b["t"])}</h3><p>{b["d"]}</p></div>' for j, b in enumerate(s["blocks"][half:]))
        inner += f'<div class="two"><div>{left}</div><div>{right}</div></div>'
        if s.get("green_card"):
            g = s["green_card"]
            inner += f'<div class="card green"><h3 style="color:var(--lime);">{esc(g["t"])}</h3><p>{g["d"]}</p></div>'
        out.append(page("Client Snapshot", inner))

    # LANDSCAPE ------------------------------------------------------------
    if spec.get("landscape"):
        L = spec["landscape"]
        inner = head("x", L.get("kicker", "The Field"), L["headline"])
        for grp, cls in [("local", "pill"), ("regional", "pill ghost"), ("world", "pill lime")]:
            g = L.get(grp)
            if g:
                inner += f'<div class="card"><h3>{esc(g["title"])}</h3><div>{pill_row(g["names"], cls)}</div>'
                if g.get("note"):
                    inner += f'<p class="note">{esc(g["note"])}</p>'
                inner += "</div>"
        if L.get("callout"):
            inner += f'<div class="callout"><p>{L["callout"]}</p></div>'
        out.append(page("Competitive Landscape", inner))

    # COMPETITOR TIERS -----------------------------------------------------
    for t in spec.get("competitor_tiers", []):
        inner = head("x", t.get("kicker", ""), t["heading"])
        for r in t.get("rows", []):
            spend_html = f' <span class="spend">{esc(r["spend"])}</span>' if r.get("spend") else ""
            inner += (f'<div class="cmp"><div class="badge">{esc(r.get("badge",""))}</div><div class="body">'
                      f'<h4>{esc(r["name"])}{spend_html}</h4>'
                      f'<p>{r["text"]}</p></div></div>')
        if t.get("takeaways"):
            inner += f'<div class="card alt"><h3>{esc(t.get("takeaways_title","What this means"))}</h3>{ticks(t["takeaways"])}</div>'
        out.append(page(t.get("tag", "Competitor Intelligence"), inner))

    # EVIDENCE (real creatives) -------------------------------------------
    for ev in spec.get("evidence", []):
        inner = head("x", ev.get("kicker", "Real Ads from the Meta Ad Library"), ev["heading"])
        inner += f'<p class="lead">{ev.get("intro","")}</p>'
        cards = "".join(creative_card(cr, mode) for cr in ev["creatives"])
        rowcls = "creative-row" if mode == "web" else ""
        style = "" if mode == "web" else ' style="display:flex;gap:12px;margin-top:14px;"'
        inner += f'<div class="{rowcls}"{style}>{cards}</div>'
        if ev.get("insight"):
            ins = ev["insight"]
            inner += f'<div class="card alt" style="margin-top:16px;"><h3>{esc(ins["title"])}</h3>{ticks(ins["items"])}</div>'
        if ev.get("callout"):
            inner += f'<div class="callout" style="margin-top:16px;"><p>{ev["callout"]}</p></div>'
        if ev.get("note"):
            inner += f'<p class="note">{ev["note"]}</p>'
        out.append(page(ev.get("tag", "Evidence · Real Ad Creatives"), inner))

    # SYNTHESIS ------------------------------------------------------------
    if spec.get("synthesis"):
        S = spec["synthesis"]
        inner = head("x", S.get("kicker", "From Research to Strategy"), S["headline"])
        for i, g in enumerate(S["gaps"]):
            cls = " alt" if g.get("alt") else ""
            inner += f'<div class="card{cls}"><h3>{esc(g["title"])}</h3><p>{g["text"]}</p></div>'
        out.append(page("Synthesis", inner))

    # CHANNELS -------------------------------------------------------------
    if spec.get("channels"):
        ch = spec["channels"]
        inner = head("x", ch.get("kicker", "Channel Selection"), ch["headline"])
        p = ch["primary"]
        inner += (f'<div class="card green"><h3 style="color:var(--lime);">{esc(p["title"])}</h3>'
                  f'<ul class="ticks" style="margin-top:6px;">'
                  + "".join(f'<li style="color:#fff;">{x}</li>' for x in p["items"]) + "</ul></div>")
        s = ch["intent"]
        inner += f'<div class="card"><h3>{esc(s["title"])}</h3>{ticks(s["items"])}</div>'
        if ch.get("support"):
            sp = ch["support"]
            inner += f'<div class="card alt"><h3>{esc(sp["title"])}</h3>{ticks(sp["items"])}</div>'
        out.append(page("The Plan · Channels", inner))

    # FUNNEL / SCENARIOS ---------------------------------------------------
    if spec.get("funnel"):
        spend, rows = compute_scenarios(spec["funnel"])
        f = spec["funnel"]
        inner = head("x", f.get("kicker", "Funnel Math & Scenarios"),
                     f.get("headline", f"What {money(spend)}/month can produce"))
        inner += f'<p class="lead">{f.get("intro","")}</p>'
        topstats = f.get("stats", [{"num": money(spend), "lbl": "starting monthly ad spend"},
                                    {"num": f.get("split", ""), "lbl": "channel split"},
                                    {"num": rows[1]["leads"] if len(rows) > 1 else rows[0]["leads"], "lbl": "leads/mo (base)"}])
        inner += '<div class="stats" style="margin-top:10px;">' + "".join(
            f'<div class="stat"><div class="num">{esc(s["num"])}</div><div class="lbl">{esc(s["lbl"])}</div></div>'
            for s in topstats) + "</div>"
        # table
        names = [r["name"] for r in rows]
        th = "".join(f"<th>{esc(n)}</th>" for n in names)
        def row(lbl, vals, bold=False):
            def cell(v):
                return f'<b class="hl">{v}</b>' if bold else str(v)
            tds = "".join("<td>" + cell(v) + "</td>" for v in vals)
            return f"<tr><td><b>{lbl}</b></td>{tds}</tr>" if bold else f"<tr><td>{lbl}</td>{tds}</tr>"
        body = ""
        body += row("<b>Ad spend</b>", [money(spend)] * len(rows))
        body += row("Cost per lead (CPL)", [money(r["cpl"]) for r in rows])
        body += row("Leads", [r["leads"] for r in rows])
        body += row("Answer / contact rate", [f'{int(r["answer"]*100)}%' for r in rows])
        body += row("Answered &amp; qualified", [r["answered"] for r in rows])
        body += row("Purchase conversion (of answered)", [f'{int(r["close"]*100)}%' for r in rows])
        body += row("Sales / orders", [r["sales"] for r in rows], bold=True)
        body += row("Cost per acquisition (CPA)", [money(r["cpa"]) for r in rows], bold=True)
        body += row("Assumed AOV", [money(r["aov"]) for r in rows])
        body += row("Revenue", [f'<b>{money(r["rev"])}</b>' for r in rows])
        body += row("Gross ROAS", [f'{r["roas"]:.1f}×' for r in rows], bold=True)
        inner += f'<table><thead><tr><th>Metric</th>{th}</tr></thead><tbody>{body}</tbody></table>'
        if f.get("callout"):
            inner += f'<div class="callout"><p>{f["callout"]}</p></div>'
        if f.get("note"):
            inner += f'<p class="note">{f["note"]}</p>'
        out.append(page("The Plan · Economics", inner))

    # ASSUMPTIONS ----------------------------------------------------------
    if spec.get("assumptions"):
        A = spec["assumptions"]
        inner = head("x", A.get("kicker", "Plan at a Glance"),
                     A.get("headline", "Channel selection · minimum spend · CPA · AOV"))
        if A.get("channel"):
            inner += f'<div class="card"><h3>Channel selection</h3>{ticks(A["channel"])}</div>'
        if A.get("min_spend"):
            inner += f'<div class="card"><h3>Minimum spend</h3>{ticks(A["min_spend"])}</div>'
        two = ""
        if A.get("cpa"):
            two += f'<div class="card alt"><h3>CPA expectations</h3>{ticks(A["cpa"])}</div>'
        if A.get("aov"):
            two += f'<div class="card alt"><h3>AOV expectations</h3>{ticks(A["aov"])}</div>'
        if two:
            inner += f'<div class="two">{two}</div>'
        if A.get("note"):
            inner += f'<p class="note">{A["note"]}</p>'
        out.append(page("The Plan · Key Assumptions", inner))

    # RECOMMENDATIONS ------------------------------------------------------
    if spec.get("recommendations"):
        R = spec["recommendations"]
        inner = head("x", R.get("kicker", "First 90 Days"), R.get("headline", "How we launch & prove it"))
        for i, st in enumerate(R["phases"]):
            cls = " alt" if i == len(R["phases"]) - 1 else ""
            inner += f'<div class="card{cls}"><h3>{esc(st["title"])}</h3>{ticks(st["items"])}</div>'
        if R.get("callout"):
            inner += f'<div class="callout"><p>{R["callout"]}</p></div>'
        out.append(page("Recommendations", inner))

    # CLOSING --------------------------------------------------------------
    cl = spec.get("closing", {})
    tags = pill_row(cl.get("tags", []), "pill lime")
    out.append(f'''<section class="page" style="background:var(--green);padding:0;color:#fff;">
  <div style="padding:20mm 18mm;height:297mm;display:flex;flex-direction:column;">
    <div class="wordmark on-dark">whole<span class="dot">.</span></div>
    <div style="margin-top:auto;margin-bottom:auto;">
      <div style="height:6px;width:120px;background:var(--lime);border-radius:9999px;margin-bottom:24px;"></div>
      <h1 style="color:#fff;font-size:40px;line-height:1.15;max-width:150mm;">{cl.get("headline","Let&#39;s grow.")}</h1>
      <p style="color:#D7EFE0;font-size:14px;margin-top:18px;max-width:135mm;line-height:1.65;">{cl.get("paragraph","")}</p>
      <div style="margin-top:26px;">{tags}</div>
    </div>
    <div style="border-top:1px solid rgba(255,255,255,.25);padding-top:14px;">
      <div style="font-size:13px;color:#fff;font-weight:600;">{esc(spec.get("agency",{}).get("name","whole. marketing"))}</div>
      <div style="font-size:11px;color:var(--lime);margin-top:2px;">{esc(cl.get("footer_line",""))}</div>
    </div>
  </div>
</section>''')

    body = "\n".join(out)
    # sequential footer numbering
    n = [0]
    body = re.sub(r'<small>00</small></div>',
                  lambda m: (n.__setitem__(0, n[0] + 1) or f'<small>{n[0]:02d}</small></div>'), body)
    return body


def wrap_html(body, css, web=False):
    extra = ('<meta name="viewport" content="width=device-width, initial-scale=1">\n<style>'
             + read_css("brand_web.css") + "</style>") if web else ""
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            f'<title>Proposal</title><style>{css}</style>{extra}</head><body>{body}</body></html>')


# ---------------------------------------------------------------- outputs
def render_pdf(html_path, pdf_path, chrome):
    url = "file://" + html_path.replace(" ", "%20")
    cmd = [chrome, "--headless", "--disable-gpu", "--no-pdf-header-footer",
           "--allow-file-access-from-files", f"--print-to-pdf={pdf_path}",
           "--virtual-time-budget=15000", url]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    ok = os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 1000
    return ok, (r.stderr or r.stdout)


def inline_assets(web_html, assets_dir):
    def repl(m):
        attr, fn = m.group(1), m.group(2)
        p = os.path.join(assets_dir, fn)
        mime = "video/mp4" if fn.endswith(".mp4") else "image/jpeg"
        data = base64.b64encode(open(p, "rb").read()).decode()
        return f'{attr}="data:{mime};base64,{data}"'
    return re.sub(r'(src|poster)="assets/([^"]+)"', repl, web_html)


def main():
    ap = argparse.ArgumentParser(description="Build PDF + web zip + shareable HTML from a proposal spec.")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--assets-dir", required=True, help="folder holding the poster/video files named in the spec")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--chrome", default=MAC_CHROME)
    ap.add_argument("--no-pdf", action="store_true", help="skip Chrome PDF render")
    args = ap.parse_args()

    spec = json.load(open(args.spec, encoding="utf-8"))
    client_slug = re.sub(r"[^A-Za-z0-9]+", "_", spec["client"]["name"]).strip("_")
    out = os.path.abspath(args.out_dir)
    web = os.path.join(out, "web")
    os.makedirs(os.path.join(out, "assets"), exist_ok=True)
    os.makedirs(os.path.join(web, "assets"), exist_ok=True)

    # collect referenced media
    refs = set()
    for ev in spec.get("evidence", []):
        for c in ev["creatives"]:
            if c.get("poster"):
                refs.add(c["poster"])
            if c.get("video"):
                refs.add(c["video"])
    missing = [f for f in refs if not os.path.exists(os.path.join(args.assets_dir, f))]
    if missing:
        sys.exit(f"ERROR: missing assets in {args.assets_dir}: {missing}")
    for f in refs:
        shutil.copy(os.path.join(args.assets_dir, f), os.path.join(out, "assets", f))
        shutil.copy(os.path.join(args.assets_dir, f), os.path.join(web, "assets", f))

    print_css = read_css("brand_print.css")

    # 1) PRINT html + PDF
    print_html = wrap_html(build_body(spec, "print"), print_css, web=False)
    php = os.path.join(out, "proposal_print.html")
    open(php, "w", encoding="utf-8").write(print_html)
    pdf_path = os.path.join(out, f"{client_slug}_Proposal.pdf")
    if not args.no_pdf:
        ok, log = render_pdf(php, pdf_path, args.chrome)
        print(f"[pdf] {'OK ' + pdf_path if ok else 'FAILED: ' + log[-300:]}")
    else:
        print("[pdf] skipped")

    # 2) WEB build + zip
    web_html = wrap_html(build_body(spec, "web"), print_css, web=True)
    open(os.path.join(web, "index.html"), "w", encoding="utf-8").write(web_html)
    open(os.path.join(web, "vercel.json"), "w").write(
        '{\n  "cleanUrls": true,\n  "headers": [{ "source": "/assets/(.*)", "headers": '
        '[{ "key": "Cache-Control", "value": "public, max-age=31536000, immutable" }] }]\n}\n')
    zip_path = os.path.join(out, f"{client_slug}_web_bundle.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(web):
            for fn in files:
                fp = os.path.join(root, fn)
                z.write(fp, os.path.relpath(fp, out))
    print(f"[web] {web}/index.html  +  {zip_path}")

    # 3) self-contained shareable HTML
    share = inline_assets(web_html, os.path.join(web, "assets"))
    shp = os.path.join(out, f"{client_slug}_Proposal_shareable.html")
    open(shp, "w", encoding="utf-8").write(share)
    print(f"[share] {shp}  ({os.path.getsize(shp)/1024/1024:.1f} MB, videos embedded)")

    # token safety net
    leaked = [p for p in (php, os.path.join(web, "index.html"), shp)
              if "access_token=EAA" in open(p, encoding="utf-8").read()]
    if leaked:
        print(f"!! WARNING: access token found in {leaked} — scrub before sharing!")
    else:
        print("[safe] no access tokens in any deliverable")
    print("\nDONE. Deliverables in", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
