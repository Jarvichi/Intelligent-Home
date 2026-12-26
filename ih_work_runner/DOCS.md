# Work Runner

Supervises the worker (`queue_worker.py`, see "Worker code") in a loop: one pass (claim a job from the Work add-on, run it with the Claude CLI, report on the task), then wait up to `idle_max_s`, waking early when a job is queued and nothing runs.

## Options
| Option | Meaning |
|---|---|
| `worker_code` | `host` (default): run the worker scripts in the mapped `work_queue` folder. `image`: run the copy in the add-on (see "Worker code"). |
| `merge_ack_message_id` | Only with `image`. Message id of your standing OK to answer "merge this pull request?" yes once it is merged. Empty: the worker only comments. |
| `mode` | `dry` (default, claims nothing) or `live`. Live also needs the file `work_queue/LIVE`. |
| `stop` | Pause without stopping the add-on. The file `work_queue/STOP` does the same. |
| `work_token` | API token of the Work add-on. |
| `claude_oauth_token` | Claude token. Optional if `/homeassistant/.claudecode/oauth_token` exists. |
| `mcp_config_file` | Path of a prepared Claude settings file with the House Brain and Home Assistant tools; copied into the add-on's private volume. |
| `work_url` | Only if the Work add-on is not reachable at its usual addresses. |
| `idle_max_s`, `idle_check_s` | Wait limits between passes. |
| `module_key` | Broker key for the module `ih_work_runner` (same value as in the orchestrator's `module_keys`). Read only by `app/addon_call.py`. |
| `ingest_token` | Orchestrator ingest token, used to push `app/manifest.json` so the broker knows which secret names this add-on declares. |
| `orchestrator_url` | Orchestrator address. Default `http://172.30.32.1:8790`. |

## Status page
Sidebar entry "IH · Work Runner" (read-only). It reads the Work add-on (`/workers`, `/runs`) with `work_token` and the worker log in the mapped `work_queue` folder. It shows task titles only, never tokens or task text. Runs are taken from `worker.log` (the worker writes one line per task start and end). Start/stop is not here: the STOP switch is on the Work page.

## Calling other IH add-on APIs (task #495)
Workers run `python3 /app/addon_call.py <ih_addon> <GET|POST|PUT|DELETE> </path> [json] [--port N] [--no-auth]`. It asks the orchestrator broker (not the Supervisor) for the secret `<ih_addon>_token` and the add-on's address, calls the API and prints `status reply`. It never prints the token or the key. Exit 3 means the broker refused or could not be reached.
Why the broker: `hassio_api` would let the runner control every add-on. The broker hands out only the tokens the owner lists, logs names only and rate-limits.
**Owner set-up (once):**
1. Orchestrator options: add `{module: ih_work_runner, key: <new key>}` to `module_keys`; turn on `enable_broker_api`.
2. Add one `broker_secrets` entry per add-on, `{name: ih_email_token, from: ih_email.api_token, allow: ih_work_runner}` (same for `ih_assistant_token`). Check the real option name of each add-on.
3. Work Runner options: set `module_key` (same key) and `ingest_token` (orchestrator's). Restart the runner. The manifest declares `ih_email_token` and `ih_assistant_token`; to allow another add-on, add `<addon>_token` to `declares_secrets` in `app/manifest.json`.
4. Check: `python3 /app/addon_call.py ih_email GET /health`.
With `worker_code: image` the worker's Bash allow-list points at `/app/addon_call.py`; with `host`, at whatever the host scripts name.

## Supervisor access
Since 0.5.0 the add-on has `hassio_api` with the `manager` role, so workers can read add-on info, options and logs (and set options when a task approved by the owner needs it). Secrets are never printed.

## Mapped folders
`/homeassistant` and `/share`, read-write. In both `worker_code` modes the state, log, lock, `LIVE` and `STOP` files are in `/homeassistant/claude_scripts/work_queue`.

## Worker code
`app/worker` holds the worker: `queue_worker`, `task_flow`, `tasks_api`, `work_queue`, `wait_for_work`, `done_check`, `worker_stage`, `model_tag`, `gate_rule`, `pr_merge_ack` and `rules.py` (the standing rules).
- **Switch:** set `worker_code: image` while no job is running, restart the add-on, check `worker_code` in `/healthz`, then watch one full task. Roll back with `host`.
- **Fixes:** with `image`, a worker fix needs a pull request, a merge and an add-on update. The runner no longer reads the host copies, but other tools on the host may still use them.
- **Optional extras**, used from `/homeassistant/claude_scripts` when present and skipped when not: outside-AI planner and answer review, the review page backend, assistant hand-off results, usage trace.
- **Still needed on the host:** the Claude token file (or the option), the `gh` login folder, the Tasks token folder, and `ih/ih_work.sh` for building add-on pull requests.
- Tests: `python3 -m unittest discover -s ih_work_runner/tests`.

## Only one runner may be live
The worker takes the lock `work_queue/.worker.lock`, so a second runner (for example the old host loop) is refused, but switch the old one off before going live here.

## Switch-over (owner, in order)
1. Install, leave `mode: dry`, check `/healthz` shows no problems.
2. Stop the host session `workq`, remove its line from the host tmux config, set `mode: live`, create `work_queue/LIVE`.
3. Watch one full task. Set boot auto, watchdog `http://[HOST]:[PORT:8847]/healthz`, auto update.
Rollback: stop this add-on, restore the tmux line, restart `workq`.

## Not proven yet
Claude login and tools inside a container, `gh` push from the container, a running job surviving an add-on restart (the Work lease runs out and the job returns to the line).

## PR guard
Every hour the add-on checks the IH clone and its worktrees under `/share/ih-work`. A branch with commits and no PR is pushed and gets a PR; an open PR that conflicts with main gets main merged in when the merge is clean (otherwise it is listed); uncommitted edits under an add-on folder are listed and never touched. It never pushes to main. Option `pr_guard`: `off`, `dry` (default: looks and reports only) or `live`. Option `github_token`: a GitHub token that can write to the IH repo; it is only passed in the environment of `git` and `gh`. Results show on the status page and under `pr_guard` in `/healthz`.
