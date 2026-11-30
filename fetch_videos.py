#!/usr/bin/env python3
"""Download chill winter / ski clips from Mixkit (free licence: commercial and
social use allowed, no attribution required) and prepare them as vertical
1080x1920 background loops in assets/videos/.

Each clip is center-cropped to 9:16, stretched (slow-mo) to at least DUR
seconds, stripped of audio and re-encoded once, so the daily render only has
to overlay text. Idempotent: clips already prepared are skipped.

Usage: python fetch_videos.py [--ids 3333 3362 ...]
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "assets" / "videos"
DUR = 15.0  # seconds of usable footage per clip
# Hand-picked: calm snowy landscapes, skiers in powder, lifts, sunsets.
DEFAULT_IDS = [15925, 3333, 3338, 3339, 3351, 3356, 3362, 3368, 3371,
               3378, 3381, 3475, 4018, 48485]


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True)
    j = json.loads(r.stdout)
    s = j["streams"][0]
    return s["width"], s["height"], float(j["format"]["duration"])


def download(vid, dest):
    for q in ("1080", "720"):
        url = f"https://assets.mixkit.co/videos/{vid}/{vid}-{q}.mp4"
        try:
            with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}),
                         timeout=120) as r:
                dest.write_bytes(r.read())
            if dest.stat().st_size > 100_000:
                return True
        except Exception as e:  # noqa: BLE001
            print(f"[videos] {vid}-{q}: {e}", file=sys.stderr)
    return False


def prepare(src, dst):
    w, h, d = probe(src)
    speed = max(1.0, DUR / d)  # slow down short clips instead of looping
    vf = (f"setpts={speed:.4f}*PTS,scale=-2:1920:flags=lanczos,"
          f"crop=1080:1920,fps=30,format=yuv420p")
    if w < h:  # already vertical
        vf = (f"setpts={speed:.4f}*PTS,scale=1080:-2:flags=lanczos,"
              f"crop=1080:1920,fps=30,format=yuv420p")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-t", str(DUR),
           "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "21", "-movflags", "+faststart", str(dst)]
    return subprocess.run(cmd).returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", nargs="*", type=int, default=DEFAULT_IDS)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    ok = 0
    with tempfile.TemporaryDirectory() as td:
        for vid in a.ids:
            dst = OUT / f"mixkit_{vid}.mp4"
            if dst.exists():
                ok += 1
                continue
            raw = Path(td) / f"{vid}.mp4"
            if download(vid, raw) and prepare(raw, dst):
                ok += 1
                print(f"[videos] + {dst.name}")
            else:
                print(f"[videos] failed {vid}", file=sys.stderr)
    print(f"[videos] {ok} clip(s) ready in {OUT}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
