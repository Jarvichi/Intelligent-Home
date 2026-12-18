# Intelligent Home - Octopus free hours

## What it does

Every few minutes it reads the Octoplus weekend happy-hour token balance and the free-hour slots on offer (the `available_events` of the Octopus Energy integration's power-up event entity). When tokens allow and nothing is booked yet, it picks the best back-to-back pair of slots and books it. While tokens remain it picks another pair.

**Scoring.** A free hour saves the most when the house uses the most power in it. Each slot is scored by the average kWh used in that weekday and hour over the last 8 weeks (Home Assistant long-term statistics of the Octopus electricity usage). With no history yet the score is flat and the earliest cheapest pair wins. A pair that costs fewer tokens wins a near tie.

**Dry by default.** In dry mode it makes no booking call. It writes "would book ..." to the page and to the status text helper (it never overwrites a "booked ..." line). Turn dry off only after the answers look right for about a week.

**Live mode.** Turn `dry` off. It refuses to book while the old automation (`old_automation` option) is on, otherwise both would book. After a live attempt it waits 6 hours before trying again. The status text keeps the old wording: "booked <codes>" or "failed <time>" (the Kindle shows the failure).

## Requires

- The Octopus Energy integration (BottlecapDave) with Octoplus: the token sensor `..._octoplus_weekend_happy_hour_tokens` and the event entity `..._octoplus_power_up_events`. Both are found by name; set `token_entity` or `event_entity` to force one.
- The pause switch `input_boolean.auto_book_free_electricity` and the text helper `input_text.free_electricity_auto_book_status` (both exist already for the old automation).

## Options

| Option | What it is |
|---|---|
| `dry` | Default `true`: book nothing. |
| `poll_seconds` | How often to decide (60 to 3600). |
| `history_weeks` | Weeks of usage used for scores (2 to 26). |
| `max_pairs` | Most pairs it books in one go (1 to 5). Default 2. |
| `token_entity`, `event_entity` | Leave empty to find them by name. |
| `usage_statistic` | Statistic id of the hourly usage. Empty: the first Octopus electricity `previous_accumulative_consumption`. |
| `pause_entity` | Switch that pauses booking when it is off. |
| `status_entity` | Text helper for the status line. |
| `old_automation` | The old automation; live mode refuses while it is on. Empty = no check. |

## Troubleshooting

- Page says "Needs a look": the token sensor or event entity was not found, or the usage history could not be read. The page shows the problem.
- Scores flat: the statistic has no hours in the last weeks. Check `usage_statistic`.
