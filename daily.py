#!/usr/bin/env python3
"""skibot daily orchestrator — Claude (brain) -> render -> publish.

Each run: Claude picks/writes today's post (hook title + concise data + caption)
from content/topics.json + data/resorts.json, then render.py makes the PNG and
post_facebook.py publishes it. Credentials come from .env (never committed):
  ANTHROPIC_API_KEY, ANTHROPIC_MODEL (optional), FB_PAGE_ID, FB_PAGE_TOKEN.
Honors the PAUSED kill switch. Run daily via run_daily.sh / cron.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"

SYSTEM = """You write the daily post for the Facebook page "The french skier" — \
English, confident, skier-to-skier. Each post is a punchy HOOK headline over a \
clean data table on a mountain photo. Rules:
- The title is a short, exciting HOOK, not a dry description \
(e.g. "THE SNOW IS ALREADY HERE!", "DON'T LOOK DOWN", "SKI THE SKY"). Keep it short.
- Keep the on-image info to the essential: at most 5 rows, each = a name + ONE key stat.
- Accuracy matters (public brand). Use the provided dataset for stable facts, and \
pick/rank the best entries for today's format. You do NOT have live/real-time data — \
never state current snowfall, prices or "today" numbers as if real-time; keep any \
'now' framing general and true.
- The caption is the Facebook description: a hook line, the ranked list, a short \
question, a one-line "follow for a daily ski report" CTA, and 6-9 relevant hashtags.
Return ONLY a JSON object, no prose, no markdown fences."""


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


def pick_format():
    topics = json.loads((ROOT / "content/topics.json").read_text("utf-8"))
    wd = date.today().strftime("%w")  # 0=Sunday .. 6=Saturday
    fmt_id = topics["weekly"].get(wd) or next(iter(topics["formats"]))
    return fmt_id, topics["formats"][fmt_id]


def build_prompt(fmt_id, fmt, resorts):
    bgs = sorted(p.name for p in (ROOT / "assets/backgrounds").glob("*.jpg"))
    schema = {
        "tag": "2-3 word kicker, e.g. 'Highest resorts'",
        "col_left": "'Resort' or 'Run'",
        "col_right": "label for the stat column, e.g. 'Top lift'",
        "title": "the HOOK headline (short; it is rendered in big uppercase)",
        "subtitle": "one concise line of context",
        "rows": [{"name": "resort or run", "stat": "number / short value",
                  "unit": "m | km | % | '' "}],
        "background": "one filename from the list",
        "caption": "the full Facebook caption text",
    }
    return (
        f"Today's format: {fmt_id} — {fmt.get('desc', '')}\n"
        f"Hook vibe (inspiration, vary it): {fmt.get('title_hook', '')}\n"
        f"Stat column label: {fmt.get('col_right', '')}  unit: {fmt.get('unit', '')}\n\n"
        "Dataset (use these stable facts; pick and rank the best ~5 for this format):\n"
        f"{json.dumps(resorts, ensure_ascii=False)}\n\n"
        f"Background photos to choose from (pick the most fitting): {bgs}\n\n"
        "Return a JSON object with exactly these keys:\n"
        f"{json.dumps(schema, ensure_ascii=False)}"
    )


def call_claude(system, prompt, model):
    import anthropic
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=model,
        max_tokens=4000,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in resp.content
                   if getattr(b, "type", None) == "text")


def extract_json(text):
    m = re.search(r"\{.*\}", text.strip(), re.S)
    if not m:
        raise ValueError("no JSON object in model output")
    return json.loads(m.group(0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="generate + render, but do not publish")
    a = ap.parse_args()

    load_dotenv()
    model = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")

    p = paused()
    if p:
        print(f"[daily] PAUSED ({p}) — nothing to do.")
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("[daily] missing ANTHROPIC_API_KEY in .env", file=sys.stderr)
        return 2

    fmt_id, fmt = pick_format()
    resorts = json.loads((ROOT / "data/resorts.json").read_text("utf-8"))
    print(f"[daily] {date.today()} format={fmt_id} model={model}")

    text = call_claude(SYSTEM, build_prompt(fmt_id, fmt, resorts), model)
    post = extract_json(text)

    bg = str(post.get("background", "p1036.jpg"))
    if not bg.startswith("assets/"):
        bg = f"assets/backgrounds/{bg}"
    data = {
        "layout": "ranking",
        "background": bg,
        "tag": post.get("tag", fmt.get("tag", "Ski report")),
        "date_label": date.today().strftime("%a %d %b"),
        "title": post.get("title", ""),
        "subtitle": post.get("subtitle", ""),
        "col_left": post.get("col_left", "Resort"),
        "col_right": post.get("col_right", fmt.get("col_right", "")),
        "rows": post.get("rows", [])[:5],
        "footer_left": "The french skier",
        "footer_right": "",
    }
    caption = (post.get("caption", "") or "").strip()
    if not data["title"] or not data["rows"] or not caption:
        print("[daily] model output incomplete — not posting", file=sys.stderr)
        return 2

    OUT.mkdir(exist_ok=True)
    (OUT / "today.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    (OUT / "today_caption.txt").write_text(caption, "utf-8")

    png = OUT / "today.png"
    r = subprocess.run([sys.executable, str(ROOT / "render.py"),
                        "--data", str(OUT / "today.json"), "--out", str(png)])
    if r.returncode != 0 or not png.exists() or png.stat().st_size < 100_000:
        print("[daily] render failed or image too small — not posting", file=sys.stderr)
        return 1

    cmd = [sys.executable, str(ROOT / "post_facebook.py"),
           "--image", str(png), "--caption-file", str(OUT / "today_caption.txt")]
    if a.dry_run:
        cmd.append("--dry-run")
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    sys.exit(main())
