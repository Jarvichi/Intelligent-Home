# Intelligent Home - Phone

Read-only: reads HA states, never calls a service. Health data never leaves the house: do not forward it to outside AI services, mail or notes.

## Options
- `owners`: `person|device_tracker.x|sensor.prefix1_,sensor.prefix2_` (explicit map: entity names do not match trackers).
- `tokens`: `person|token` (16+ characters, one per assistant, each tied to one person).
- `enabled_people`: people whose data may be served. Others are collected but refused (403) until they say yes.

## API (bearer token)
- `GET /phone/<person>/latest`
- `GET /phone/<person>/history?metric=steps&days=7` (days 1 to 90)
- `/healthz` is open.

## Stored
Only allow-listed metrics (battery, steps, activity, health set, sleep, heart rate, Withings pulse as `heart_pulse`) plus `zone` (zone name). Never SSID, address or coordinates.

## Restore
Stop the add-on, copy the newest `/data/backup` file over `/data/ih.db`, delete `ih.db-wal` and `ih.db-shm`, start.
