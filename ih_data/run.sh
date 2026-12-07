#!/bin/sh
# No host folders are mapped. Options are in /data/options.json. SUPERVISOR_TOKEN is set by the Supervisor (homeassistant_api: true).
export IHDATA_DATA=/data
export IHDATA_PORT=8870
export IHDATA_UI_PORT=8871
cd /app
exec python3 /app/main.py
