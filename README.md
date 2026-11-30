# skibot — daily ski posts for *The french skier*

Runs on the Raspberry Pi, no AI call and no paid API at runtime: content is
pre-written in two queues, cron renders and publishes it with the Facebook
Graph API (non-expiring Page token in `.env`).

| When (cron) | Command | Queue | What |
|---|---|---|---|
| 08:00 | `run_daily.sh video` | `queue/*.json` | Reel: chill winter footage + raw white text list |
| 19:00 | `run_daily.sh text` | `queue_text/*.json` | Text-only post, hook on the first line |

## Files

- `publish_next.py` — picks the next item of a queue, renders, posts, advances the counter (`state.json`).
- `render_video.py` — text overlay (headless Chromium, transparent PNG) over a clip (ffmpeg) → 15 s 1080×1920 mp4.
- `post_facebook.py` — Reels upload (fallback `/videos`) and text posts.
- `fetch_videos.py` — downloads and prepares background clips (Mixkit free licence) into `assets/videos/` (git-ignored).
- `fonts/Montserrat.ttf` — overlay font. Flags need `fonts-noto-color-emoji` (apt).

Queue items cycle in filename order. Add `"expires": "YYYY-MM-DD"` to a topical item
and it's skipped after that date.

## Setup

```bash
cp config.example.env .env   # fill FB_PAGE_TOKEN
sudo apt install ffmpeg chromium fonts-noto-color-emoji
python3 fetch_videos.py
```

## Test / run manually

```bash
python3 publish_next.py --kind video --dry-run   # render only (out/today.mp4)
python3 publish_next.py --kind video --draft     # upload unpublished
python3 publish_next.py --kind text              # publish now
```

## Stop / restart

```bash
touch PAUSED   # stop both streams
rm PAUSED      # restart
```

Logs: `logs/publish-<date>-<kind>.log`.
