# skibot — daily ski post bot for *The french skier*

Generates one English, high-value ski post per day (a hook headline + a clean data
table over a mountain photo) and publishes it to the Facebook Page **The french skier**
(Graph API). Runs the whole pipeline with the Python standard library + a headless
browser.

## Pipeline
`pick topic → gather/verify data → compose (hook + concise data + caption) → render PNG → post`

- `render.py` — data JSON + `brand.json` → 1080×1350 PNG (system Chromium, or Playwright in the cloud). Fonts + photo are embedded so the render is identical everywhere.
- `post_facebook.py` — posts an image + caption to the Page via the Graph API (stdlib only, kill switch built in).
- `playbook.md` — the daily "brain" (rules the generator follows).
- `content/topics.json` — weekly topic rotation + an "actu override".
- `data/resorts.json` — seed dataset of stable facts.
- `brand.json` — colours + handle. `fonts/` — Anton + Oswald. `assets/backgrounds/` — mountain photos.

## Setup
```bash
cp config.example.env .env     # then fill FB_PAGE_ID + FB_PAGE_TOKEN
chmod 600 .env
```
`.env` holds a **non-expiring Page token** and is never committed.

## Generate + post manually
```bash
python3 render.py --data samples/sample_openings.json --out out.png
python3 post_facebook.py --image out.png --caption-file samples/sample_openings_caption.txt
# add --dry-run to preview without publishing
```

## Stop / restart
- **Pause now (no posting):** `touch PAUSED`   •   **Resume:** `rm PAUSED`
  (equivalently `SKIBOT_PAUSED=1` in `.env`). Rendering still works while paused.
- The daily schedule is paused/resumed by disabling/enabling the scheduled job.

## Status
- First post published 2026-11-29. Daily automation: in setup.

## v2 — video + text (current)

Two posts a day, both from pre-written queues, no AI call at runtime:

| When (cron) | Stream | Queue | What |
|---|---|---|---|
| 08:00 | `run_daily.sh video` | `queue/*.json` | Reel: chill winter footage + raw white text list (`render_video.py`) |
| 19:00 | `run_daily.sh text` | `queue_text/*.json` | Text-only post with a hook first line |

- Background clips: `python3 fetch_videos.py` (Mixkit free licence) → `assets/videos/` (git-ignored).
- Topical items can carry `"expires": "YYYY-MM-DD"`; they're skipped after that date.
- Test without publishing: `python3 publish_next.py --kind video --draft` (uploads unpublished).
- Pause: `touch PAUSED` · Resume: `rm PAUSED`.
