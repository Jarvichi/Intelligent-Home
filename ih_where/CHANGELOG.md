# Changelog

## [0.2.0] - 2026-11-30
- Separate anonymous motion from person locations, show a 24-hour movement timeline and add conservative route previews. Avoid stale and overconfident answers.

## [0.1.0] - 2026-11-30
- First version (task #356, part of #124 "Where am I?"). Read-only room finder: home or away per person from `switch.andrew_home`, `claire_home`, `rob_home`; room from motion in the last 10 minutes (kitchen, living room, hall, utility room, upstairs hallway, top floor hallway); room from a Wi-Fi node when one is configured.
- `GET /where` and `GET /where?person=andrew|claire|rob` on port 8862 (bearer `api_token`). JSON per person: person, home, room, confidence (certain, likely, weak, none), evidence, age_s, text.
- Own `/data/ih.db` (last motion per room; answer changes kept 14 days). Ingress page (admin only, port 8863).
- Answers only: no notifications, no automations, no service calls.
