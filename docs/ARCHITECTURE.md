# Intelligent Home architecture

Intelligent Home (IH) is a set of small Home Assistant add-ons. Each add-on does one job and runs on its own. The **Orchestrator** (`ih_orchestrator`) is the one add-on that knows about all the others.

## The pattern

Every IH add-on does two things with the Orchestrator:

1. **It registers.** The add-on pushes a manifest (name, version, health check, port, `declares_secrets`) and a status row to the Orchestrator's `POST /ingest`. The Orchestrator keeps the registry of what exists, and shows it on its status page.
2. **It asks the broker.** When the add-on needs a secret, a shared setting or the address of another add-on, it asks the Orchestrator's broker. It does not read another add-on's options and it does not keep a copy of another add-on's token.

```
 add-on A ──push manifest + status──▶ ┌──────────────────┐
                                       │   Orchestrator   │  registry + broker
 add-on A ◀──secret / setting / ───── │ (ih_orchestrator)│
             add-on lookup            └──────────────────┘
                                          ▲ reads one option
                                          │ when asked
                                      Home Assistant Supervisor
```

## Why a broker

- **An add-on cannot read another add-on's options.** The Supervisor does not allow it. Without a broker, the same token would be pasted into the options of every add-on that needs it.
- **One place to grant and revoke.** The Orchestrator options say which module may have which secret. To stop sharing a secret, remove one line.
- **Two locks, not one.** A secret is handed out only if the asking add-on declares it (`declares_secrets` in its manifest) AND the owner allows it (`allow` in `broker_secrets`). A missing lock gives the same refusal as an unknown name.
- **No values in logs.** Values are never written to a log, the audit log or the status page. These show names only.

## What the broker answers

| Ask | Gives |
|---|---|
| `GET /broker/secret/<name>` | A secret the owner allowed for this module. |
| `GET /broker/setting/<name>` | A shared, non-secret setting. |
| `GET /broker/addon/<name>` | Version, state, health, port and URL of an installed add-on. Never its options. |

The broker is off until the Orchestrator option `enable_broker_api` is true. Only local network addresses are served. Each module is limited to 30 requests a minute.

## Where to read more

- Add-on author guide: [ADDON_AUTHOR_GUIDE.md](ADDON_AUTHOR_GUIDE.md) (manifest spec, and how a new add-on gets its secrets).
- Orchestrator options and error codes: [ih_orchestrator/DOCS.md](../ih_orchestrator/DOCS.md), section "How an add-on gets secrets, settings and other add-ons (the IH pattern)".
- A worked example: [ih_work_runner/DOCS.md](../ih_work_runner/DOCS.md).
- The Python client: [ihlib/broker.py](../ihlib/broker.py).
