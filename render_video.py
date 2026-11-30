#!/usr/bin/env python3
"""Render a raw "story style" ski video: chill winter footage in the back,
plain white text (title + long list) in front. No motion design.

1. HTML -> transparent 1080x1920 PNG with headless Chromium (text overlay)
2. ffmpeg: background clip + overlay -> H.264 mp4 with a silent audio track

Data JSON: {"title": "...", "lines": ["🇫🇷 Courchevel — 4 December", ...],
            "note": "optional small line under the list"}

Usage: python render_video.py --data post.json --clip assets/videos/x.mp4 --out out.mp4
"""
import argparse
import base64
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
W, H = 1080, 1920
DUR = 15

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{font-family:'Mont';src:url(data:font/ttf;base64,__FONT__) format('truetype');font-weight:100 900}
html,body{margin:0;padding:0;background:transparent;width:1080px;height:1920px;overflow:hidden}
#box{position:absolute;left:50px;right:50px;top:250px;height:1380px;display:flex;flex-direction:column;
 justify-content:center;align-items:center;text-align:center;color:#fff;
 font-family:'Mont','Noto Color Emoji',sans-serif;font-weight:700;
 text-shadow:0 0 3px rgba(0,0,0,.85),0 2px 10px rgba(0,0,0,.55),0 0 1px #000}
h1{margin:0 0 1.1em;font-weight:800;font-size:1.32em;line-height:1.22;letter-spacing:.005em}
.l{white-space:nowrap;line-height:1.38}
.n{margin-top:1.1em;font-size:.78em;font-weight:600;opacity:.95}
</style></head><body><div id="box">__BODY__</div>
<script>
const b=document.getElementById('box');let s=50;b.style.fontSize=s+'px';
const fits=()=>b.scrollHeight<=1380&&[...b.querySelectorAll('.l,h1')].every(e=>e.scrollWidth<=980);
while(!fits()&&s>40){s-=1;b.style.fontSize=s+'px';}
if(!fits()){ /* a long line is the limit: let lines wrap instead of shrinking everything */
 document.querySelectorAll('.l').forEach(e=>e.style.whiteSpace='normal');
 s=50;b.style.fontSize=s+'px';while(!fits()&&s>22){s-=1;b.style.fontSize=s+'px';}}
</script></body></html>"""


def chromium():
    for c in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        p = shutil.which(c)
        if p:
            return p
    return None


def build_html(data):
    font = base64.b64encode((ROOT / "fonts" / "Montserrat.ttf").read_bytes()).decode()
    parts = [f"<h1>{html.escape(data['title'])}</h1>"]
    parts += [f'<div class="l">{html.escape(x)}</div>' for x in data["lines"]]
    if data.get("note"):
        parts.append(f'<div class="n">{html.escape(data["note"])}</div>')
    return PAGE.replace("__FONT__", font).replace("__BODY__", "\n".join(parts))


def render_overlay(data, png):
    binary = chromium()
    if not binary:
        raise SystemExit("[video] chromium not found")
    with tempfile.TemporaryDirectory() as td:
        page = Path(td) / "overlay.html"
        page.write_text(build_html(data), encoding="utf-8")
        cmd = [binary, "--headless=new", "--no-sandbox", "--disable-gpu",
               "--hide-scrollbars", "--force-device-scale-factor=1",
               "--default-background-color=00000000",
               "--virtual-time-budget=3000", f"--user-data-dir={td}/prof",
               f"--window-size={W},{H}", f"--screenshot={png}", page.as_uri()]
        subprocess.run(cmd, capture_output=True, timeout=120)
    if not Path(png).exists():
        raise SystemExit("[video] overlay screenshot failed")


def render(data, clip, out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    png = out.with_suffix(".overlay.png")
    render_overlay(data, png)
    fc = ("[0:v]scale=1080:1920,eq=brightness=-0.05:saturation=1.05[bg];"
          "[1:v]format=rgba,fade=in:st=0:d=0.5:alpha=1[tx];"
          "[bg][tx]overlay=0:0:format=auto,format=yuv420p[v]")
    cmd = ["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", str(clip),
           "-loop", "1", "-i", str(png),
           "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
           "-filter_complex", fc, "-map", "[v]", "-map", "2:a",
           "-t", str(DUR), "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-profile:v", "high", "-c:a", "aac", "-b:a", "96k",
           "-movflags", "+faststart", "-shortest", str(out)]
    r = subprocess.run(cmd)
    if r.returncode != 0 or not out.exists():
        raise SystemExit("[video] ffmpeg failed")
    print(f"[video] wrote {out} ({out.stat().st_size // 1024} KB)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--clip", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--overlay-only", action="store_true")
    a = ap.parse_args()
    data = json.loads(Path(a.data).read_text(encoding="utf-8"))
    if a.overlay_only:
        render_overlay(data, a.out)
        return 0
    render(data, a.clip, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
