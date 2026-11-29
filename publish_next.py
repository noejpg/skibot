#!/usr/bin/env python3
"""Publish the next queued skibot post — deterministic, no network brain.

Picks the next item from queue/, stamps today's date, renders it (render.py)
and publishes it (post_facebook.py). Posts cycle through the queue in order.
Run daily via cron / run_daily.sh. Honors the PAUSED kill switch.
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / "queue"
OUT = ROOT / "out"
STATE = QUEUE / "state.json"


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


def queue_items():
    return sorted(p for p in QUEUE.glob("*.json") if p.name != "state.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="render the next post but do not publish")
    a = ap.parse_args()
    load_dotenv()

    p = paused()
    if p:
        print(f"[publish] PAUSED ({p}) — nothing to do.")
        return 0

    items = queue_items()
    if not items:
        print("[publish] queue/ is empty — refill it (nothing posted).",
              file=sys.stderr)
        return 2

    state = {}
    if STATE.exists():
        try:
            state = json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            state = {}
    counter = int(state.get("next", 0))
    idx = counter % len(items)
    item = items[idx]

    data = json.loads(item.read_text(encoding="utf-8"))
    caption = (data.pop("caption", "") or "").strip()
    data["date_label"] = date.today().strftime("%a %d %b")

    active = ROOT / "assets" / "backgrounds" / "active.txt"
    if active.exists():
        names = [n.strip() for n in active.read_text(encoding="utf-8").splitlines()
                 if n.strip() and not n.startswith("#")]
        if names:
            data["background"] = f"assets/backgrounds/{names[counter % len(names)]}"

    if not caption or not data.get("rows"):
        print(f"[publish] queue item {item.name} incomplete — skipping.",
              file=sys.stderr)
        return 2

    OUT.mkdir(exist_ok=True)
    tj = OUT / "today.json"
    tj.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    tc = OUT / "today_caption.txt"
    tc.write_text(caption, "utf-8")
    png = OUT / "today.png"

    print(f"[publish] #{counter} ({idx + 1}/{len(items)}) -> {item.name}")
    r = subprocess.run([sys.executable, str(ROOT / "render.py"),
                        "--data", str(tj), "--out", str(png)])
    if r.returncode != 0 or not png.exists() or png.stat().st_size < 100_000:
        print("[publish] render failed — not posting.", file=sys.stderr)
        return 1

    cmd = [sys.executable, str(ROOT / "post_facebook.py"),
           "--image", str(png), "--caption-file", str(tc)]
    if a.dry_run:
        cmd.append("--dry-run")
    r = subprocess.run(cmd)
    if r.returncode == 0 and not a.dry_run:
        state["next"] = counter + 1
        STATE.write_text(json.dumps(state), "utf-8")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
