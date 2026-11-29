#!/usr/bin/env python3
"""Render a skibot daily post: data JSON + brand -> 1080x1350 PNG.

Style: editorial "raw stats" look. Secondary photo band on top, then a large
information block (headline + dense ranked table) that dominates the frame.
Fonts (Anton / Oswald) and the background photo are embedded as base64 data
URIs so the render is identical on the Pi and in the cloud routine.

Render backends, tried in order:
  1. System Chromium / Chrome (headless screenshot) -- used on the Pi.
  2. Playwright Chromium -- used in the cloud routine (pip install playwright).

Usage:
  python render.py --data samples/sample_openings.json --out samples/sample_openings.png
"""
import argparse
import base64
import json
import mimetypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

W, H = 1080, 1350
ROOT = Path(__file__).resolve().parent
FONTS = ROOT / "fonts"

CSS = """
*{margin:0;padding:0;box-sizing:border-box;}
html,body{margin:0;padding:0;background:#070d16;}
body{font-family:'Oswald','Liberation Sans',sans-serif;color:#fff;-webkit-font-smoothing:antialiased;}
#poster{position:relative;width:1080px;height:1350px;overflow:hidden;background:#070d16;}
.photo{position:absolute;top:0;left:0;right:0;height:430px;background-size:cover;background-position:center 42%;filter:grayscale(.22) contrast(1.08) brightness(.72) saturate(.9);__BGRULE__}
.pfade{position:absolute;top:0;left:0;right:0;height:430px;background:linear-gradient(180deg,rgba(7,13,22,.5) 0%,rgba(7,13,22,0) 26%,rgba(7,13,22,.18) 62%,rgba(7,13,22,1) 100%);}
.tag{position:absolute;top:52px;left:72px;display:flex;align-items:center;gap:14px;}
.tag .stamp{font-family:'Oswald';font-weight:700;font-size:19px;letter-spacing:3px;text-transform:uppercase;color:#07131f;background:__ACCENT__;padding:7px 14px;}
.tag .date{font-family:'Oswald';font-weight:500;font-size:19px;letter-spacing:2px;text-transform:uppercase;color:#fff;text-shadow:0 2px 8px rgba(0,0,0,.6);}
.content{position:absolute;top:446px;left:72px;right:72px;}
.headline{font-family:'Anton','Liberation Sans',sans-serif;font-weight:400;font-size:86px;line-height:.97;letter-spacing:.5px;text-transform:uppercase;color:#fff;}
.subtitle{font-family:'Oswald';font-weight:300;font-size:26px;line-height:1.34;color:rgba(255,255,255,.78);margin-top:18px;max-width:946px;}
.colhead{display:flex;justify-content:space-between;align-items:flex-end;margin-top:32px;padding-bottom:12px;border-bottom:2px solid rgba(255,255,255,.22);}
.colhead span{font-family:'Oswald';font-weight:600;font-size:16px;letter-spacing:2.5px;text-transform:uppercase;color:rgba(255,255,255,.5);}
.row{display:flex;align-items:center;padding:21px 0;border-bottom:1px solid rgba(255,255,255,.12);}
.rank{font-family:'Anton','Liberation Sans',sans-serif;font-weight:400;font-size:50px;color:__ACCENT__;width:84px;flex:none;}
.rname{flex:1;display:flex;align-items:baseline;gap:16px;min-width:0;}
.rname .n{font-family:'Oswald';font-weight:600;font-size:50px;line-height:1;color:#fff;white-space:nowrap;}
.rname .c{font-family:'Oswald';font-weight:400;font-size:19px;letter-spacing:1.5px;text-transform:uppercase;color:rgba(255,255,255,.5);white-space:nowrap;}
.stat{font-family:'Anton','Liberation Sans',sans-serif;font-weight:400;font-size:46px;color:__ACCENT__;white-space:nowrap;flex:none;}
.stat .u{font-family:'Oswald';font-weight:400;font-size:22px;color:rgba(255,255,255,.6);margin-left:6px;}
.foot{position:absolute;left:72px;right:72px;bottom:40px;display:flex;justify-content:space-between;align-items:center;}
.foot .h{font-family:'Oswald';font-weight:600;font-size:18px;letter-spacing:1px;color:rgba(255,255,255,.5);}
.foot .s{font-family:'Oswald';font-weight:400;font-size:15px;letter-spacing:2px;text-transform:uppercase;color:rgba(255,255,255,.3);}
"""


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def data_uri(path, mime=None):
    p = Path(path)
    if not p.exists():
        return None
    if mime is None:
        mime = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def _crop_to_size(path):
    try:
        from PIL import Image
    except ImportError:
        return
    try:
        im = Image.open(path)
        if im.size != (W, H):
            im.crop((0, 0, W, H)).save(path)
    except Exception:  # noqa: BLE001
        pass


def font_face_css():
    faces = []
    anton = data_uri(FONTS / "Anton.ttf", "font/ttf")
    oswald = data_uri(FONTS / "Oswald.ttf", "font/ttf")
    if anton:
        faces.append("@font-face{font-family:'Anton';src:url(" + anton +
                     ") format('truetype');font-weight:400;font-style:normal;}")
    if oswald:
        faces.append("@font-face{font-family:'Oswald';src:url(" + oswald +
                     ") format('truetype');font-weight:200 700;font-style:normal;}")
    return "".join(faces)


def build_html(data, brand):
    c = brand.get("colors", {})
    accent = data.get("accent", c.get("accent", "#7FD4FF"))

    bg = data.get("background")
    bg_data = data_uri(ROOT / bg) if bg and not os.path.isabs(bg) else data_uri(bg) if bg else None
    if bg_data:
        bgrule = f"background-image:url({bg_data});"
    else:
        bgrule = (f"background:linear-gradient(180deg,{c.get('bg_top', '#0A1A2E')} 0%,"
                  f"{c.get('bg_bottom', '#143A5C')} 100%);")

    css = (font_face_css() + CSS).replace("__ACCENT__", accent).replace("__BGRULE__", bgrule)

    rows_html = []
    for i, r in enumerate(data.get("rows", []), 1):
        country = r.get("country", r.get("detail", ""))
        c_html = f'<span class="c">{esc(country)}</span>' if country else ""
        stat = r.get("stat", "")
        unit = r.get("unit", "")
        u_html = f'<span class="u">{esc(unit)}</span>' if unit else ""
        stat_html = f'<div class="stat">{esc(stat)}{u_html}</div>' if stat != "" else ""
        rows_html.append(
            '<div class="row">'
            f'<div class="rank">{i}</div>'
            f'<div class="rname"><span class="n">{esc(r.get("name", ""))}</span>{c_html}</div>'
            f'{stat_html}'
            '</div>'
        )
    rows_block = "".join(rows_html)

    tag = esc(data.get("tag", "SKI REPORT"))
    date_label = esc(data.get("date_label", ""))
    title = esc(data.get("title", ""))
    subtitle = esc(data.get("subtitle", ""))
    col_left = esc(data.get("col_left", "RESORT"))
    col_right = esc(data.get("col_right", ""))
    handle = esc(data.get("footer_left", brand.get("name", "")))
    foot_right = esc(data.get("footer_right", ""))

    body = (
        '<div id="poster">'
        '<div class="photo"></div><div class="pfade"></div>'
        f'<div class="tag"><span class="stamp">{tag}</span>'
        f'<span class="date">{date_label}</span></div>'
        '<div class="content">'
        f'<div class="headline">{title}</div>'
        f'<div class="subtitle">{subtitle}</div>'
        f'<div class="colhead"><span>{col_left}</span><span>{col_right}</span></div>'
        f'{rows_block}'
        '</div>'
        f'<div class="foot"><span class="h">{handle}</span>'
        f'<span class="s">{foot_right}</span></div>'
        '</div>'
    )

    return (f'<!doctype html><html><head><meta charset="utf-8">'
            f'<style>{css}</style></head><body>{body}</body></html>')


def find_chromium():
    env = os.environ.get("SKIBOT_CHROMIUM")
    if env and shutil.which(env):
        return shutil.which(env)
    for b in ("chromium", "chromium-browser", "google-chrome",
              "google-chrome-stable", "chrome"):
        p = shutil.which(b)
        if p:
            return p
    return None


def _have_pil():
    try:
        from PIL import Image  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def render_chromium(binary, html_path, out_path):
    url = Path(html_path).resolve().as_uri()
    pil = _have_pil()
    win_h = H + 140 if pil else H
    args = [
        "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
        "--force-device-scale-factor=1", f"--window-size={W},{win_h}",
        "--virtual-time-budget=6000", "--run-all-compositor-stages-before-draw",
        f"--screenshot={out_path}", url,
    ]
    last = ""
    for mode in ("--headless=new", "--headless"):
        try:
            if os.path.exists(out_path):
                os.remove(out_path)
        except OSError:
            pass
        try:
            r = subprocess.run([binary, mode, *args],
                               capture_output=True, text=True, timeout=120)
            last = (r.stderr or "")[-600:]
        except Exception as e:  # noqa: BLE001
            last = str(e)
            continue
        if os.path.exists(out_path) and os.path.getsize(out_path) > 1000:
            if pil:
                _crop_to_size(out_path)
            return True, mode, last
    return False, None, last


def render_playwright(html, out_path):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False, "playwright not installed"
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(args=["--no-sandbox"])
            pg = b.new_page(viewport={"width": W, "height": H},
                            device_scale_factor=1)
            pg.set_content(html, wait_until="networkidle")
            pg.screenshot(path=out_path,
                          clip={"x": 0, "y": 0, "width": W, "height": H})
            b.close()
        return True, "playwright"
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--brand", default=str(ROOT / "brand.json"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    data = load_json(a.data)
    brand = load_json(a.brand)
    html = build_html(data, brand)

    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    html_path = out.with_suffix(".html")
    html_path.write_text(html, encoding="utf-8")

    binary = find_chromium()
    if binary:
        ok, mode, err = render_chromium(binary, html_path, str(out))
        if ok:
            print(f"[render] OK via {binary} {mode} -> {out} "
                  f"({os.path.getsize(out)} bytes)")
            return 0
        print(f"[render] chromium failed: {err}", file=sys.stderr)

    ok, info = render_playwright(html, str(out))
    if ok:
        print(f"[render] OK via playwright -> {out} ({os.path.getsize(out)} bytes)")
        return 0

    print("[render] FAILED. Install a browser: system chromium, or "
          "`pip install playwright && playwright install chromium`. "
          f"Detail: {info}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
