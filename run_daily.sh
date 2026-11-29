#!/usr/bin/env bash
# skibot daily runner (cron entrypoint). Publishes the next queued post.
# Pause with: touch PAUSED   •   resume with: rm PAUSED
cd "$(dirname "$0")" || exit 1
mkdir -p logs
exec /usr/bin/python3 publish_next.py >> "logs/publish-$(date +%F).log" 2>&1
