#!/bin/sh
# Options are in /data/options.json. No host folders are mapped.
export IHESP_DATA=/data
export IHESP_PORT=8890
export IHESP_UI_PORT=8891
cd /app
exec python3 /app/main.py
