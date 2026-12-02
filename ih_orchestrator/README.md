# Intelligent Home

Status page, scheduler and settings hub for all Intelligent Home add-ons.

- **Family:** Orchestrator (parent of all Intelligent Home add-ons). Parent of every other Intelligent Home add-on.
- **Needs:** nothing else
- **Starts safe:** read-only status and settings
- Set-up, options and troubleshooting: [DOCS.md](DOCS.md)
- Version history: [CHANGELOG.md](CHANGELOG.md)

## How an add-on gets secrets, settings and other add-ons (the IH pattern)

An add-on cannot read another add-on's options from the Supervisor. Ask the orchestrator instead. It is off until `enable_broker_api` is true, and it answers only what you allowed.

**Set-up (once, in the orchestrator options):**
1. Give the asking add-on a key: add `{module, key}` to `module_keys` (the same entry the scheduler uses). The key itself is never sent: the add-on sends `HMAC-SHA256(key, "ih-broker|<module>")`.
2. For a secret, add `{name, from, allow}` to `broker_secrets`. `from` is `<add-on slug>.<option>` (for example `ih_usage_trace.api_token`; the orchestrator reads that one option from the Supervisor when asked and keeps it in memory for 30 seconds). `allow` is a comma-separated list of modules that may have it.
3. For a plain shared setting, add `{name, value}` to `broker_settings`. Never put a secret there: every add-on with a key can read it.
4. The asking add-on lists the secret name under `declares_secrets` in the manifest it pushes to `/ingest`. A secret needs the declaration AND your `allow` entry. Either one missing gives the same refusal.

**Asking (header `X-IH-Module: <module>` and `Authorization: Bearer <token>`):**
- `GET /broker/secret/<name>` gives `{name, value}`.
- `GET /broker/setting/<name>` gives `{name, value}`.
- `GET /broker/addon/<name>` gives `{name, slug, version, state, up, health, port, url}` for an installed add-on of this repository. It never returns options.

Refusals: 401 (bad key), 403 (not allowed; unknown, undeclared and not-granted look the same), 404 (off, or no such setting or add-on), 429 (rate limit: 30 requests a minute per module; 10 bad keys a minute per address), 503 (source unreadable or empty). Only local network addresses are served.

**In Python:** copy `ihlib/broker.py` (standard library only) and call it. It never raises, caches for 60 seconds, remembers the last good value if the orchestrator is briefly down, and waits 30 seconds after a failure before asking again.

```python
from ihlib import broker
b = broker.Broker("http://<orchestrator host>:8790", module="ih_work_runner", key=MODULE_KEY)
token = b.get_secret("usage_trace_api_token")   # str or None
row = b.find_addon("ih_usage_trace")             # dict or None: row["up"], row["url"]
```

Values are never written to a log, the audit log or the status page. The audit log (`/data/broker_audit.log`, read with the ingest token at `GET /broker/audit`) holds time, module, kind, name and result only. The status page and `/status` list names (who may ask for what), never values. The older register/approve broker (`enable_broker`) stays parked and is unrelated.
