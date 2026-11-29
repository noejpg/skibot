#!/usr/bin/env bash
# skibot daily runner (for cron). Logs to logs/daily-YYYY-MM-DD.log
cd "$(dirname "$0")" || exit 1
mkdir -p logs
exec ./.venv/bin/python daily.py >> "logs/daily-$(date +%F).log" 2>&1
