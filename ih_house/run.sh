#!/bin/sh
# Options are in /data/options.json. SUPERVISOR_TOKEN is set by the Supervisor (homeassistant_api: true).
export IHH_PORT=8880
export IHH_UI_PORT=8881
export IHH_KINDLE_PORT=8882
export IHH_DATA=/data
exec python3 /app/main.py
