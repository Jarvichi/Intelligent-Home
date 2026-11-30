#!/bin/sh
# No host folders are mapped. Options are in /data/options.json. SUPERVISOR_TOKEN is set by the Supervisor (homeassistant_api: true).
export IHWH_DATA=/data
export IHWH_PORT=8862
export IHWH_UI_PORT=8863
exec python3 /app/main.py
