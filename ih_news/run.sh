#!/bin/sh
# No host folders are mapped. Options are in /data/options.json; the database is /data/ih.db (snapshots in /data/backup).
export IHN_DATA=/data
export IHN_PORT=8860
export IHN_UI_PORT=8861
exec python3 /app/main.py
