## [0.2.1] - 2026-12-25
- The companion app's `..._walking_heart_rate_average` sensor is now stored (as `walking_heart_rate`). Before, it was ignored.
- Heart readings carry the sensor's own update time, not the collection time, so an old reading no longer looks current.

## [0.2.0] - 2026-12-16
- New allow-listed metric `heart_pulse` (Withings pulse sensor, for example `sensor.withings_heart_pulse`). Add its prefix (`sensor.withings_`) to the owner row of the person it belongs to. Still per-person, audited, nothing else from that prefix is stored unless it is on the allow-list.

## [0.1.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

# Changelog
## 0.1.0
- First version (task 458). Allow-listed sensors, zone name only (no coordinates), 15-minute samples, 90 days kept.
- One token per person; a token reads only its own person; people not in `enabled_people` get 403. Every read is logged in the `audit` table.
