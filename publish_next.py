#!/usr/bin/env python3
"""Publish the next queued skibot post — deterministic, no network brain.

Two daily streams, each with its own queue and counter:
  --kind video  queue/       -> raw text over winter footage, posted as a Reel
  --kind text   queue_text/  -> text-only Facebook post

Items cycle in filename order. An item with "expires": "YYYY-MM-DD" is skipped
after that date (use it for topical posts). Honors the PAUSED kill switch.
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
READY = ROOT / "ready"
QUEUES = {"video": ROOT / "queue", "text": ROOT / "queue_text"}


def load_dotenv(path=ROOT / ".env"):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def paused():
    if (ROOT / "PAUSED").exists():
        return "PAUSED file present"
    if os.environ.get("SKIBOT_PAUSED", "0").lower() in ("1", "true", "yes", "on"):
        return "SKIBOT_PAUSED set"
    return None


def live_items(qdir):
    today = date.today().isoformat()
    items = []
    for p in sorted(qdir.glob("*.json")):
        if p.name == "state.json":
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("expires") and d["expires"] < today:
            continue
        items.append((p, d))
    return items


def clips():
    return sorted((ROOT / "assets" / "videos").glob("*.mp4"))


def render(data, clip, mp4):
    tj = mp4.with_suffix(".json")
    tj.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "render_video.py"),
                        "--data", str(tj), "--clip", str(clip), "--out", str(mp4)])
    tj.unlink(missing_ok=True)
    mp4.with_suffix(".overlay.png").unlink(missing_ok=True)
    return r


def read_counter(state_f):
    try:
        return int(json.loads(state_f.read_text(encoding="utf-8")).get("next", 0))
    except Exception:  # noqa: BLE001
        return 0


def prepare_ahead(n):
    """Pre-render the next n Reels into ready/ (same clip the cron would pick)."""
    items, cs = live_items(QUEUES["video"]), clips()
    counter = read_counter(QUEUES["video"] / "state.json")
    READY.mkdir(exist_ok=True)
    for c in range(counter, counter + n):
        path, data = items[c % len(items)]
        out = READY / f"{path.stem}.mp4"
        if not out.exists():
            render(data, cs[c % len(cs)], out)
        print(f"[prepare] #{c} {out.name} (clip {cs[c % len(cs)].name})")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=QUEUES, default="video")
    ap.add_argument("--dry-run", action="store_true", help="render, don't post")
    ap.add_argument("--draft", action="store_true",
                    help="upload unpublished (pipeline test), keep counter")
    ap.add_argument("--prepare", type=int, metavar="N", default=0,
                    help="pre-render the next N videos into ready/ and exit")
    a = ap.parse_args()
    load_dotenv()
    if a.prepare and a.kind == "video":
        return prepare_ahead(a.prepare)

    p = paused()
    if p:
        print(f"[publish] PAUSED ({p}) — nothing to do.")
        return 0

    qdir = QUEUES[a.kind]
    state_f = qdir / "state.json"
    items = live_items(qdir)
    if not items:
        print(f"[publish] {qdir.name}/ is empty — refill it.", file=sys.stderr)
        return 2
    state = {}
    if state_f.exists():
        try:
            state = json.loads(state_f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            state = {}
    counter = int(state.get("next", 0))
    path, data = items[counter % len(items)]
    print(f"[publish] {a.kind} #{counter} -> {path.name}")

    OUT.mkdir(exist_ok=True)
    cap = OUT / f"today_{a.kind}.txt"
    cmd = [sys.executable, str(ROOT / "post_facebook.py"), "--caption-file", str(cap)]

    if a.kind == "text":
        cap.write_text(data["message"].strip(), "utf-8")
        cmd.append("--text")
    else:
        cs = clips()
        if not cs:
            print("[publish] no clips in assets/videos — run fetch_videos.py",
                  file=sys.stderr)
            return 2
        clip = cs[counter % len(cs)]
        cap.write_text(data["caption"].strip(), "utf-8")
        mp4 = OUT / "today.mp4"
        ready = READY / f"{path.stem}.mp4"  # pre-rendered with --prepare
        if ready.exists():
            print(f"[publish] using pre-rendered {ready.name}")
            mp4 = ready
            r = subprocess.CompletedProcess([], 0)
        else:
            r = render(data, clip, mp4)
        if r.returncode != 0 or not mp4.exists() or mp4.stat().st_size < 200_000:
            print("[publish] render failed — not posting.", file=sys.stderr)
            return 1
        cmd += ["--video", str(mp4)]

    if a.dry_run:
        cmd.append("--dry-run")
    if a.draft:
        cmd.append("--draft")
    r = subprocess.run(cmd)
    if r.returncode == 0 and not a.dry_run and not a.draft:
        state["next"] = counter + 1
        state_f.write_text(json.dumps(state), "utf-8")
        if a.kind == "video" and mp4.parent.name == "ready":
            mp4.unlink(missing_ok=True)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
