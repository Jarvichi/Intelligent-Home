"""Keep the PSN npsso in step with Home Assistant's PlayStation Network integration (task #547).
HA holds the token (refreshed there only). The add-on reads HA's config entries file READ-ONLY and picks out only the
playstation_network entry. The token is never stored: the database keeps its fingerprint and expires = first seen + 60 days.
The token value is never logged or returned in a message: callers get only 'synced' / 'unchanged' / 'missing'."""
import datetime
import json
import os
import store

ENTRIES_PATH = "/homeassistant/.storage/core.config_entries"
DOMAIN = "playstation_network"
KV_NAME = "ha_sync"
LIFETIME_DAYS = 60
SYNC_EVERY_S = 3600


def read_ha_npsso(path):
    """The npsso of the playstation_network entry, or '' (file or entry missing, bad JSON). Reads nothing else."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            entries = (json.load(f).get("data") or {}).get("entries") or []
    except (OSError, ValueError, AttributeError):
        return ""
    for e in entries:
        if isinstance(e, dict) and e.get("domain") == DOMAIN:
            data = e.get("data")
            if isinstance(data, dict):
                return str(data.get("npsso") or "").strip()
    return ""


def stored(kv):
    """(fingerprint, expires_iso) saved by an earlier sync, '' when none."""
    s = kv.get(KV_NAME) or {}
    return str(s.get("fingerprint") or ""), str(s.get("expires") or "")


def sync(kv, data_dir, path=None, now=None):
    """One sync. Returns 'synced' | 'unchanged' | 'missing'. Never raises on a missing/bad file."""
    ha = read_ha_npsso(path or ENTRIES_PATH)
    if not ha:
        return "missing"
    old, _ = stored(kv)
    if store.fingerprint(ha) == old:
        return "unchanged"
    now = now or datetime.datetime.now(datetime.timezone.utc)
    expires = (now + datetime.timedelta(days=LIFETIME_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    kv.update(KV_NAME, fingerprint=store.fingerprint(ha), expires=expires, seen=now.strftime("%Y-%m-%dT%H:%M:%SZ"))
    return "synced"


def apply(opts, kv, path=None):
    """Put Home Assistant's token (read again, never stored) and its expiry into the live options.
    The option stays as the fallback when Home Assistant has none."""
    tok = read_ha_npsso(path or ENTRIES_PATH)
    if not tok:
        return False
    opts["psn_npsso"] = tok
    known, exp = stored(kv)
    if exp and known == store.fingerprint(tok):
        opts["psn_npsso_expires"] = exp
    return True
