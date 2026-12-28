# Changelog

## [0.8.0] - 2026-12-28
- Removed the Today tab (day plan view). The add-on no longer reads `sensor.claude_day_plan`; the IH Tasks page replaces it (task #872). Usage, Events and Weekly are unchanged.

## [0.7.3] - 2026-12-26
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.7.2] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.7.1] - 2026-12-11
- Fixed: the "Week used vs even pace" chart did not draw. The 0.7.0 rewrite removed the elements `week-reset` and `session-reset`, but the reset-time code still wrote to them, which stopped the page script before it drew the chart. The shared filter-panel reset button (fixed width) is refreshed. The reset time now shows under Week used and Session used. A test checks that every element id the page script looks up exists in the page.

## [0.7.0] - 2026-12-11
- Usage page rebuilt on the shared IH page components (task #648, after Andrew's UI review). Today's plan is now a sortable table (Time, Task, Status, For, Type) with the shared filter panel (search, Status, For, Type, "Reset filters") and a count in the list header ("12 items", or "Showing 4 of 12 items"). On a phone each row becomes a card, so nothing is clipped or wider than the screen; tap a row to read the full task. Status shows a Done / Upcoming / Attention / Skipped chip.
- The "Live" badge is gone. A chip appears only when something is not normal: "Events not stored" (test mode, tap for the reason) or "Could not load".
- Events tab: the filter is the shared panel (search, Source, Period; Reset filters returns to Last 24 hours). Events and Unattributed jumps are sortable tables that become cards on a phone. Weekly tab: the four breakdowns are sortable tables in cards.
- Usage tab: the Usage / Today / Events / Weekly switch, the gauge cards and the headings use shared components. Gauges and the charts stay page-local. Refreshed `ih-ui.js` and `ih-ui.css` and added `ih-elements.js` and `ih-elements.css` (copies from `ih_ui/`; the older ih-ui.js defined plain ih-card, ih-metric and ih-button elements that would block the real ones). No data or server change.

## [0.6.1] - 2026-12-10
- Changelog headings now use the `## [version]` form so the top entry matches the version. No code change.

## [0.6.0]
- Usage and events chart: pan and zoom (task #546). Drag to pan, pinch or mouse wheel to zoom around the finger or cursor, and +, -, Reset buttons. Smallest span 10 minutes; the window stays inside the loaded data.
- New Period presets "Last hour" and "Last 6 hours" so short worker runs are visible. The page still loads at least 24 hours of data so you can pan back from them.
- Time labels show the clock time (with seconds when zoomed in far) when the span is under 3 days. The Events and Unattributed jumps tables follow the visible window.
- Page code only (new `zoomlib.js` with the window maths, tested with node). No server change. Usage is still sampled about every 5 minutes.

## [0.5.1]
- Big card numbers are a little smaller (32 to 26 px, the countdown 24 px) so "Time until under pace" no longer wraps on a phone, e.g. "1h 49m 30s".
- "Time until under pace" gauge scale (Andrew 9 Dec 2026): 0 to 6 h by default, 0 to 24 h when more than 6 h is left, 0 to 1 h when under 1 h. The end labels show "h".

## [0.5.0]
- Refreshed the shared copies `ih-ui.js` and `ih-ui.css` from `ih_ui/`.
- Weekly usage report (task #551): by kind, model, day and component, same field names as the old usage_weekly/latest.json. Stored in the add-on database (new table, schema 5), shown in a new "Weekly" tab, served by `GET /weekly`.
- A Sunday 06:00 job scans the Claude session files when this add-on can see them (`IHU_TRANSCRIPTS`, default /root/.claude/projects). If it cannot, it only logs, and the old collector posts its finished report to `POST /weekly`. `POST /weekly/run` scans on demand.

## [0.4.4]
- Docs only: removed leftover mentions of the Message Clara view (it was removed in 0.4.2).

## [0.4.3]
- Under-pace clock: "Under pace" in a smaller size, and a short "Assuming no further usage" caption under its gauge. Weekly pace shows "pts" so it stays on one line.

## [0.4.2]
- Removed the "Message Clara" tab (use the IH Assistant page, Message a person).

## [0.4.1]
- The ticking "Time until under pace" clock now sits inside the "Hours until under pace" gauge card, and the gauge needle follows the clock every second. The separate clock panel is removed.

## [0.4.0]
- Shared tab bar (Tasks, Work, Runner, Jobs, Usage) under the top bar: each tab links to that add-on's own page, so one IH Tasks experience across five add-ons (task #456). Data, logins and old endpoints are unchanged.

## [0.3.2] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.3.1]
- Restore usage gauges and discover a single matching account when default sensor names are unavailable.

## [0.3.0]
- Bring the Agents usage, daily plan and assistant message views into Usage Trace.

## [0.2.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.2.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.2.1]
- Update the shared Intelligent Home visual theme and components.

## [0.2.0]
- Live countdown tile at the top of the page: "time until under pace" in days, hours, minutes and seconds, ticking every second in the browser from an absolute target time (no polling per second; it re-syncs from the server every minute). States: counting down, "Under pace now", "No data" (newest sample older than 15 minutes, or no pace number).
- `GET /countdown` (API and page): `state`, `pace`, `hours_until_under`, `target_ts`/`target_iso`, `sample_ts`/`sample_iso`, `age_s`, `server_ts`. Same maths as the Home Assistant sensor `sensor.claude_hours_until_under_pace`: hours = max(pace, 0) / (100 / 168).

## [0.1.0]
- First version. Reads the Claude session and week usage sensors (and the week pace) every 5 minutes into its own database. `POST /events` (token) stores labelled events (source, label, start, optional end and ref; never message text); `GET /events` and `GET /series` read them back. Retention (default 60 days). `mode`: `shadow` (default) records the series but only logs "would store" for events; `live` stores them.
- Page: line chart of session % and week %, an event lane per source with hover labels, source and period filters (search, selects, Clear), a table of events, and an "unattributed jump" flag for any rise of `jump_threshold` points or more (default 2) in one sample step with no overlapping event.
