"""Keep the PSN npsso in step with Home Assistant's PlayStation Network integration (task #547).
HA holds the token (refreshed there only). The add-on reads HA's config entries file READ-ONLY and picks out only the
playstation_network entry. A changed token is stored in ih_games' own database (ihlib KV) with expires = seen + 60 days.
The token value is never logged or returned in a message: callers get only 'synced' / 'unchanged' / 'missing'."""
import datetime
import json
import os
import shutil

ENTRIES_PATH = "/homeassistant/.storage/core.config_entries"
DOMAIN = "playstation_network"
KV_NAME = "ha_sync"
LIFETIME_DAYS = 60
SYNC_EVERY_S = 3600


def read_ha_npsso(path=ENTRIES_PATH):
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
    """(token, expires_iso) saved by an earlier sync, '' when none."""
    s = kv.get(KV_NAME) or {}
    return str(s.get("npsso") or ""), str(s.get("expires") or "")


def backup_db(data_dir, kv):
    """Once, before the first sync writes: copy ih.db next to itself."""
    if (kv.get(KV_NAME) or {}).get("backed_up"):
        return
    src = os.path.join(data_dir, "ih.db")
    if os.path.exists(src):
        shutil.copy2(src, os.path.join(data_dir, "ih.db.before-npsso-sync"))


def sync(kv, data_dir, path=ENTRIES_PATH, now=None):
    """One sync. Returns 'synced' | 'unchanged' | 'missing'. Never raises on a missing/bad file."""
    ha = read_ha_npsso(path)
    if not ha:
        return "missing"
    old, _ = stored(kv)
    if ha == old:
        return "unchanged"
    now = now or datetime.datetime.now(datetime.timezone.utc)
    try:
        backup_db(data_dir, kv)
    except OSError:
        pass
    expires = (now + datetime.timedelta(days=LIFETIME_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    kv.update(KV_NAME, npsso=ha, expires=expires, seen=now.strftime("%Y-%m-%dT%H:%M:%SZ"), backed_up=True)
    return "synced"


def apply(opts, kv):
    """Put the stored token and expiry into the live options (database first; the option stays as fallback)."""
    tok, exp = stored(kv)
    if tok:
        opts["psn_npsso"] = tok
        if exp:
            opts["psn_npsso_expires"] = exp
    return bool(tok)
