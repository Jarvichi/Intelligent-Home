# Changelog

## [0.2.2] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. It replaces the "Refresh" button. No other change.

## [0.2.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.2.0] - 2026-12-14
- Smoothness (update frequency) slider 1-10 for fade and rainbow: more, smaller steps and a shorter frame delay, same overall duration. Capped at 240 frames and 20 ms per frame (the page shows when). Existing effects get 5 (new database column, default 5). New /api/plan for the live hint. Chase and twinkle ignore it.

## [0.1.0] - 2026-12-10
- First version (task #569). Effect builder (twinkle, chase, rainbow, fade; 1-3 colours; speed 1-10), saved effects with Apply, Edit and Delete, Preview for one minute that goes back to what the tree was doing. Talks to the tree over its local API only. Never writes the tree's timer.
