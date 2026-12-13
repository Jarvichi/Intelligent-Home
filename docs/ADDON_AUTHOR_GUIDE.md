# Add-on author guide

How to make a new Intelligent Home add-on fit the pattern. Background: [ARCHITECTURE.md](ARCHITECTURE.md).

## The rule

An IH add-on registers with the Orchestrator and gets secrets, settings and add-on lookups from the Orchestrator's broker. It does not read other add-ons' options and it does not ask the owner to paste another add-on's token into its own options.

## The manifest

The add-on pushes a manifest to the Orchestrator (`POST /ingest`, header `Authorization: Bearer <ingest_token>`). The file usually lives at `<addon>/app/manifest.json`.

| Field | Needed? | What it is |
|---|---|---|
| `name` | Yes | The add-on slug, for example `ih_example`. |
| `version` | Yes | Same as `version` in `config.yaml`. |
| `kind` | Yes | `addon` for an add-on. |
| `description` | Yes | One plain sentence. |
| `owner`, `start`, `restore` | Yes | Who runs it, how it starts, how to undo it. |
| `health` | Yes | List of checks, for example `{"type": "http", "url": "http://<host>:<port>/healthz", "timeout": 3, "ok_status": [200]}`. |
| `port` | If it listens | The port it listens on. |
| `declares_secrets` | If it asks for secrets | List of secret names this add-on may ask the broker for. Names only, never values. |

`declares_secrets` is the first lock. The second lock is the owner's `allow` entry in the Orchestrator options. Both are needed.

Rules for any change under an add-on folder: bump `version` in `config.yaml` and `app/manifest.json`, and add a `CHANGELOG.md` entry. CI fails without them.

## How a new add-on gets its secrets (5 steps)

Example: the new add-on `ih_example` needs the API token of `ih_email`.

1. **Declare it.** In `ih_example/app/manifest.json` add `"declares_secrets": ["ih_email_token"]`. Push the manifest to `/ingest`.
2. **Give the add-on a key.** In the Orchestrator options turn on `enable_broker_api` and add `{module: ih_example, key: <long random text>}` to `module_keys`.
3. **Allow the secret.** In the Orchestrator options add `{name: ih_email_token, from: ih_email.api_token, allow: ih_example}` to `broker_secrets`. `from` is `<add-on slug>.<option name>`. Check the real option name in the other add-on.
4. **Give the add-on its key.** Put the same key in an option of `ih_example` (for example `module_key`) and the Orchestrator address in another. Mark it as a secret in the add-on docs.
5. **Ask for it in code.** Copy `ihlib/broker.py` (standard library only):

```python
from ihlib import broker

b = broker.Broker("http://<orchestrator host>:8790", module="ih_example", key=MODULE_KEY)

token = b.get_secret("ih_email_token")      # str, or None if refused or down
mode = b.get_setting("house_mode")          # shared non-secret setting, or None
mail = b.find_addon("ih_email")             # dict or None: mail["up"], mail["url"]

if token is None:
    pass  # stay quiet, retry later; never log the value
```

The client never raises. It caches for 60 seconds, keeps the last good value if the Orchestrator is briefly down, and waits 30 seconds after a failure before asking again.

## Logging (standard for every add-on)
- Log failures with `ihlib.log.report(log, 'what', exc)`: one line with the error **type and message** (`usage count failed: OperationalError: database is locked`), secrets scrubbed, at most once a minute per kind with a `(+N more)` count. Never log only `type(e).__name__`: a blank page on 13 Dec 2026 could not be diagnosed from `OperationalError` alone.
- First line at start-up: `ihlib.log.startup(log, 'ih_xxx', VERSION, data=..., db=...)`. Never put a secret-named value in it (they are dropped automatically).
- ih_data 0.14.4 is the reference. Every other add-on moves to this when it next changes (task on the IH Tasks list).

## If it does not work

| Answer | Meaning |
|---|---|
| 401 | The key is wrong. |
| 403 | Not allowed. A missing declaration, a missing `allow` entry and an unknown name all look the same. |
| 404 | The broker is off, or there is no such setting or add-on. |
| 429 | Too many requests. |
| 503 | The source add-on's option is unreadable or empty. |

Full error list and the audit log: [ih_orchestrator/DOCS.md](../ih_orchestrator/DOCS.md). A worked example: [ih_work_runner/DOCS.md](../ih_work_runner/DOCS.md).

## Do not

- Do not put a secret in `broker_settings`. Every add-on with a key can read settings.
- Do not log, print or store a value the broker gave you.
- Do not put real tokens, addresses or names in docs or tests. Use placeholders such as `<token>` and `<orchestrator host>`.
