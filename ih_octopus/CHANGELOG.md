# Changelog

## [0.1.0] - 2026-12-18
- First version. Replaces the Home Assistant automation "Octopus - auto-book free electricity hours" (that automation stays on until it is retired by hand).
- Books only when the token balance covers the pair's token cost and no free hour is already booked.
- Scores each slot from the last 8 weeks of real hourly kWh per weekday and hour (Home Assistant long-term statistics), not fixed weights. Falls back to a flat score when there is no history.
- Picks the best back-to-back pair that fits the tokens, then more pairs while tokens remain (`max_pairs`). A lower token cost wins a tie.
- DRY by default: writes "would book ..." to the page and the status text and makes no booking call. Live mode refuses to book while the old automation is on, and never tries twice within 6 hours.
- Ingress page: mode, tokens, last decision, slots with cost and expected kWh, log.
