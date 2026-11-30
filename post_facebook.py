#!/usr/bin/env python3
"""Publish a skibot post to a Facebook Page via the Graph API (stdlib only).

  --video FILE  -> Reel (Reels API), falls back to a normal page video
  --text        -> text-only feed post
Credentials from .env: FB_PAGE_ID, FB_PAGE_TOKEN, FB_API_VERSION.
Kill switch: a PAUSED file or SKIBOT_PAUSED=1 refuses to publish.

Usage:
  python post_facebook.py --video out/today.mp4 --caption-file cap.txt [--draft|--dry-run]
  python post_facebook.py --text --caption "Hello"
"""
import argparse
import mimetypes
import os
import sys
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent


def load_dotenv(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def is_paused():
    if (ROOT / "PAUSED").exists():
        return "PAUSED file present"
    if os.environ.get("SKIBOT_PAUSED", "0").lower() in ("1", "true", "yes", "on"):
        return "SKIBOT_PAUSED is set"
    return None


def encode_multipart(fields, file_path):
    boundary = "----skibot" + uuid.uuid4().hex
    nl = b"\r\n"
    buf = bytearray()
    for name, value in fields.items():
        buf += b"--" + boundary.encode() + nl
        buf += f'Content-Disposition: form-data; name="{name}"'.encode() + nl + nl
        buf += str(value).encode("utf-8") + nl
    fname = Path(file_path).name
    ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
    buf += b"--" + boundary.encode() + nl
    buf += (f'Content-Disposition: form-data; name="source"; '
            f'filename="{fname}"').encode() + nl
    buf += f"Content-Type: {ctype}".encode() + nl + nl
    buf += Path(file_path).read_bytes() + nl
    buf += b"--" + boundary.encode() + b"--" + nl
    return bytes(buf), boundary


def graph(url, fields=None, data=None, headers=None, timeout=60):
    """POST to the Graph API; returns parsed JSON or raises HTTPError."""
    import json
    from urllib.parse import urlencode
    body = data if data is not None else urlencode(fields or {}).encode()
    req = Request(url, data=body, method="POST", headers=headers or {})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def post_reel(base, page_id, token, video, caption, draft):
    """Facebook Reels: start -> binary upload to rupload -> finish."""
    start = graph(f"{base}/{page_id}/video_reels",
                  {"upload_phase": "start", "access_token": token})
    vid = start["video_id"]
    blob = Path(video).read_bytes()
    up = graph(start["upload_url"], data=blob, timeout=300, headers={
        "Authorization": f"OAuth {token}", "offset": "0",
        "file_size": str(len(blob)), "Content-Type": "application/octet-stream"})
    if not up.get("success"):
        raise RuntimeError(f"reel upload failed: {up}")
    fin = graph(f"{base}/{page_id}/video_reels", {
        "upload_phase": "finish", "video_id": vid, "access_token": token,
        "video_state": "DRAFT" if draft else "PUBLISHED", "description": caption})
    return {"reel_video_id": vid, **fin}


def post_video(base, page_id, token, video, caption, draft):
    body, boundary = encode_multipart(
        {"description": caption, "access_token": token,
         "published": "false" if draft else "true"}, video)
    return graph(f"{base}/{page_id}/videos", data=body, timeout=300, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}"})


def main():
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    kind = ap.add_mutually_exclusive_group(required=True)
    kind.add_argument("--video", help="video post (published as a Reel)")
    kind.add_argument("--text", action="store_true", help="text-only post")
    ap.add_argument("--caption")
    ap.add_argument("--caption-file")
    ap.add_argument("--page-id", default=os.environ.get("FB_PAGE_ID"))
    ap.add_argument("--token", default=os.environ.get("FB_PAGE_TOKEN"))
    ap.add_argument("--api-version",
                    default=os.environ.get("FB_API_VERSION", "v21.0"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--draft", action="store_true",
                    help="upload but do not publish (test the pipeline)")
    a = ap.parse_args()

    caption = a.caption
    if a.caption_file:
        caption = Path(a.caption_file).read_text(encoding="utf-8").strip()
    caption = (caption or "").strip()
    if not caption:
        print("[post] empty caption/message, refusing to publish", file=sys.stderr)
        return 2
    media = a.video
    if media and (not Path(media).exists() or Path(media).stat().st_size < 20000):
        print(f"[post] media missing or too small: {media}", file=sys.stderr)
        return 2

    paused = is_paused()
    if paused:
        print(f"[post] PAUSED ({paused}) — not publishing.")
        return 3

    what = "video" if a.video else "text"
    if a.dry_run:
        print(f"[post] DRY-RUN -> page {a.page_id}, {what} {media or ''}, "
              f"{len(caption)} chars")
        print("----- caption -----")
        print(caption)
        return 0

    if not a.page_id or not a.token:
        print("[post] missing FB_PAGE_ID / FB_PAGE_TOKEN (set them in .env)",
              file=sys.stderr)
        return 2

    base = f"https://graph.facebook.com/{a.api_version}"
    try:
        if a.text:
            out = graph(f"{base}/{a.page_id}/feed", {
                "message": caption, "access_token": a.token,
                "published": "false" if a.draft else "true"})
        else:
            try:
                out = post_reel(base, a.page_id, a.token, a.video, caption, a.draft)
            except (HTTPError, RuntimeError, KeyError) as e:
                msg = e.read().decode("utf-8", "replace") if isinstance(e, HTTPError) else e
                print(f"[post] reel failed ({msg}); falling back to /videos",
                      file=sys.stderr)
                out = post_video(base, a.page_id, a.token, a.video, caption, a.draft)
        print(f"[post] OK ({what}{', draft' if a.draft else ''}) -> {out}")
        return 0
    except HTTPError as e:
        print(f"[post] HTTP {e.code}: {e.read().decode('utf-8', 'replace')}",
              file=sys.stderr)
        return 1
    except URLError as e:
        print(f"[post] network error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
