#!/usr/bin/env python3
"""Fetch snowy ski / mountain backgrounds from Unsplash into assets/backgrounds/
and add them to the rotation list (active.txt). Unsplash License: free to use,
no attribution required. Reads UNSPLASH_ACCESS_KEY from .env (stdlib only).

Usage: python fetch_photos.py [--query "ski snow alps"] [--count 12]
"""
import argparse
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
BG = ROOT / "assets" / "backgrounds"
ACTIVE = BG / "active.txt"
W, H = 1080, 1350
HEADER = [
    "# Backgrounds the bot rotates through, one filename per line (in assets/backgrounds/).",
    "# Add your own snowy ski photos here, or run fetch_photos.py to pull more from Unsplash.",
]


def load_dotenv(path=ROOT / ".env"):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def api_get(url, key):
    req = Request(url, headers={"Authorization": f"Client-ID {key}",
                                "Accept-Version": "v1", "User-Agent": "skibot"})
    with urlopen(req, timeout=30) as r:
        return json.load(r)


def read_active():
    names = []
    if ACTIVE.exists():
        for line in ACTIVE.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and s not in names:
                names.append(s)
    return names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", default="ski resort snow mountain alps winter")
    ap.add_argument("--count", type=int, default=12)
    a = ap.parse_args()
    load_dotenv()
    key = os.environ.get("UNSPLASH_ACCESS_KEY")
    if not key:
        print("[photos] missing UNSPLASH_ACCESS_KEY in .env", file=sys.stderr)
        return 2
    BG.mkdir(parents=True, exist_ok=True)

    names = read_active()
    q = urlencode({"query": a.query, "per_page": min(max(a.count * 2, 10), 30),
                   "orientation": "portrait", "content_filter": "high"})
    try:
        data = api_get(f"https://api.unsplash.com/search/photos?{q}", key)
    except HTTPError as e:
        print(f"[photos] Unsplash HTTP {e.code}: "
              f"{e.read().decode('utf-8', 'replace')[:200]}", file=sys.stderr)
        return 1
    except URLError as e:
        print(f"[photos] network error: {e}", file=sys.stderr)
        return 1

    added = []
    for p in data.get("results", []):
        if len(added) >= a.count:
            break
        fname = f"unsplash_{p['id']}.jpg"
        if fname in names:
            continue
        raw = p["urls"]["raw"]
        img_url = raw + ("&" if "?" in raw else "?") + \
            f"w={W}&h={H}&fit=crop&crop=entropy&q=80&fm=jpg"
        try:
            dl = p.get("links", {}).get("download_location")
            if dl:
                try:
                    api_get(dl, key)  # Unsplash guideline: trigger a download
                except Exception:  # noqa: BLE001
                    pass
            with urlopen(Request(img_url, headers={"User-Agent": "skibot"}),
                         timeout=60) as r:
                blob = r.read()
            if len(blob) < 10000:
                continue
            (BG / fname).write_bytes(blob)
            names.append(fname)
            added.append(fname)
            desc = (p.get("alt_description") or p.get("description") or "").strip()
            print(f"[photos] + {fname}  {desc[:60]}")
        except Exception as e:  # noqa: BLE001
            print(f"[photos] skip {p.get('id')}: {e}", file=sys.stderr)

    if added:
        ACTIVE.write_text("\n".join(HEADER + names) + "\n", encoding="utf-8")
    print(f"[photos] added {len(added)} photo(s); rotation now has {len(names)}.")
    return 0 if added else 1


if __name__ == "__main__":
    sys.exit(main())
