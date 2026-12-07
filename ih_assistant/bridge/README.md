# Assistant bridge (the assistants' command-line client)

`assistant_bridge.py` is the command the assistants' Claude sessions (Clara, Rob, Claire, Hearth) run: `python3 /homeassistant/claude_scripts/house_bot/assistant_bridge.py <command> <key> ...`. It is a thin HTTP client for this add-on's `/persona/<key>/...` API. Since task #576 (7 Dec 2026) its source lives HERE, so it changes with the add-on, through a pull request.

## How it reaches the host
The assistants' Claude sessions run on the host (tmux `personas*`), so the client still runs there. `host_loader.py` is installed on the host as `claude_scripts/house_bot/assistant_bridge.py` (a copy of this loader). On each run it:
1. makes sure `assistant_bridge_synced.py` next to it is a copy of `origin/main:ih_assistant/bridge/assistant_bridge.py` (refreshed at most once an hour, atomic, must compile and contain `def main`);
2. runs that copy in its own namespace, so `import assistant_bridge` (persona_runner, persona_dates, assistant_event, assistant_tell) and the state files next to it (cursors, `assistant_files/`, `persona_sessions/`, `persona_actions.log`, `persona_handoff.txt`) behave as before.

If the repo or network is unreachable it keeps the last synced copy; with none it runs `assistant_bridge_local.py` (the last pre-move host version). A sync problem never breaks a command.

## Not moved yet (next steps of #576)
The client still calls host modules for levels (`persona_levels.py`), handoffs (`handoff_results.py`, `claude_inbox`) and the host-side logs. Those become add-on endpoints next; `persona_runner.py` stays on the host unless Andrew decides otherwise.

## Tests
`python3 -m unittest discover -s ih_assistant/tests -p "test_bridge_*.py"` (the client's parsers and commands with a fake add-on, and the loader's sync and run behaviour).
