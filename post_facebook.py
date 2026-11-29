#!/usr/bin/env python3
"""Publish a skibot post (image + caption) to a Facebook Page via the Graph API.

Standard library only (no third-party deps). Credentials come from the
environment or a local .env file (never commit .env):
  FB_PAGE_ID, FB_PAGE_TOKEN, FB_API_VERSION (default v21.0)

Kill switch: publishing is refused if a file named PAUSED exists in the repo
root, or if SKIBOT_PAUSED is set to 1/true/yes. Rendering is unaffected, so you
can keep generating previews while posting is paused.

Usage:
  python post_facebook.py --image samples/sample_openings.png \
      --caption-file samples/sample_openings_caption.txt
  python post_facebook.py --image out.png --caption "Hello" --dry-run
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


def encode_multipart(fields, image_path):
    boundary = "----skibot" + uuid.uuid4().hex
    nl = b"\r\n"
    buf = bytearray()
    for name, value in fields.items():
        buf += b"--" + boundary.encode() + nl
        buf += f'Content-Disposition: form-data; name="{name}"'.encode() + nl + nl
        buf += str(value).encode("utf-8") + nl
    fname = Path(image_path).name
    ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
    buf += b"--" + boundary.encode() + nl
    buf += (f'Content-Disposition: form-data; name="source"; '
            f'filename="{fname}"').encode() + nl
    buf += f"Content-Type: {ctype}".encode() + nl + nl
    buf += Path(image_path).read_bytes() + nl
    buf += b"--" + boundary.encode() + b"--" + nl
    return bytes(buf), boundary


def main():
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--caption")
    ap.add_argument("--caption-file")
    ap.add_argument("--page-id", default=os.environ.get("FB_PAGE_ID"))
    ap.add_argument("--token", default=os.environ.get("FB_PAGE_TOKEN"))
    ap.add_argument("--api-version",
                    default=os.environ.get("FB_API_VERSION", "v21.0"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    caption = a.caption
    if a.caption_file:
        caption = Path(a.caption_file).read_text(encoding="utf-8").strip()
    caption = (caption or "").strip()

    img = Path(a.image)
    if not img.exists() or img.stat().st_size < 20000:
        print(f"[post] image missing or too small: {a.image}", file=sys.stderr)
        return 2
    if not caption:
        print("[post] empty caption, refusing to publish", file=sys.stderr)
        return 2

    paused = is_paused()
    if paused:
        print(f"[post] PAUSED ({paused}) — not publishing. Image kept: {img}")
        return 3

    if a.dry_run:
        print(f"[post] DRY-RUN -> page {a.page_id}, image {img} "
              f"({img.stat().st_size} bytes), caption {len(caption)} chars")
        print("----- caption -----")
        print(caption)
        return 0

    if not a.page_id or not a.token:
        print("[post] missing FB_PAGE_ID / FB_PAGE_TOKEN (set them in .env)",
              file=sys.stderr)
        return 2

    url = f"https://graph.facebook.com/{a.api_version}/{a.page_id}/photos"
    body, boundary = encode_multipart(
        {"message": caption, "access_token": a.token, "published": "true"}, img)
    req = Request(url, data=body, method="POST",
                  headers={"Content-Type":
                           f"multipart/form-data; boundary={boundary}"})
    try:
        with urlopen(req, timeout=60) as resp:
            out = resp.read().decode("utf-8", "replace")
        print(f"[post] OK -> {out}")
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
