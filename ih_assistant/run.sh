#!/bin/sh
# No host folders are mapped. Options are in /data/options.json; every persona keeps its own folder under /data/personas/<key>/.
export IHP_DATA=/data
export IHP_PORT=8830
# Bundled profile pictures go to the approved folder (newer files only); seasonal pictures are read from there.
mkdir -p /data/avatars && cp -u /app/avatars/* /data/avatars/ 2>/dev/null
python3 /app/ui_server.py >/dev/null 2>&1 &
exec python3 /app/main.py
