# Changelog

## [0.3.0] - 2026-12-03
- Shared tab bar (Tasks, Work, Runner, Jobs, Usage) under the top bar: each tab links to that add-on's own page, so one IH Tasks experience across five add-ons (task #456). Data, logins and old endpoints are unchanged.

## [0.2.4] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.2.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.2.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

## [0.2.0] - 2026-11-25

### Added
- Read-only status page in the sidebar (ingress, port 8099, threaded server, gateway only): mode, pause reasons, the job running now (title only, from the Work add-on), the last 20 runs from the worker log (task, mode, result, duration), the pace gate line, the worker lock age, problems and failures. Shows "Work add-on not reachable" instead of failing. No buttons that start or stop anything; a link to the Work page (STOP switch). Task #136.
- `app/ui/ui.json` for the IH UI standard. Port 8847 (/healthz, /status) unchanged. Options and install flags unchanged.

## [0.1.0] - 2026-11-19

### Added
- First version (task #87, stage 1: built, not installed). Supervises the existing worker loop inside an add-on: options to environment, STOP and LIVE switches, one worker at a time (the worker's own lock file), early wake when a job waits, health page on 8847.
- Image: Node, Claude Code CLI, git, GitHub CLI, Python. NOT build-tested.
- Worker scripts are read from the mapped work_queue folder, not copied into the image.
