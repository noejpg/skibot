#!/usr/bin/env bash
# skibot daily runner (cron entrypoint). Usage: run_daily.sh video|text
# Pause with: touch PAUSED   •   resume with: rm PAUSED
cd "$(dirname "$0")" || exit 1
export PATH="/usr/local/bin:/usr/bin:/bin:$PATH"
KIND="${1:-video}"
mkdir -p logs
exec /usr/bin/python3 publish_next.py --kind "$KIND" >> "logs/publish-$(date +%F)-$KIND.log" 2>&1
