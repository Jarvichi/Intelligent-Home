#!/bin/sh
# Options are in /data/options.json. SUPERVISOR_TOKEN is set by the Supervisor (homeassistant_api: true).
export IHPH_DATA=/data
export IHPH_PORT=8864
exec python3 /app/main.py
