"""sensor.ih_status published by the orchestrator itself from its own /status data (port of the host script ih_status_fetch.py, which fetched
http://<host>:8790/status once a minute for a command_line sensor).
State = '<n> OK, <n> FAIL[, <n> unknown]'; attributes rows (one per service: name, state, kind, description, checks, version, port, restore),
stale, age_s, total. Same shape as the old sensor, so the table on /intelligent-home/status reads it unchanged.
Options: status_sensor off (default) | dry (log only) | live; status_entity (twin sensor.ih_status_ih during the parallel run; the real id at the swap);
status_sensor_seconds (60). Needs homeassistant_api (SUPERVISOR_TOKEN, REST). Never raises into the caller."""
import json
import os
import time
import urllib.request
import logfail

REST = "http://supervisor/core/api/"


def summary(counts):
    c = counts or {}
    return "%s OK, %s FAIL" % (c.get("OK", 0), c.get("FAIL", 0)) + (", %s unknown" % c["UNKNOWN"] if c.get("UNKNOWN") else "")


def build(snap):
    """-> (state, attributes) from a snapshot() dict."""
    rows = []
    for x in snap.get("services", []):
        rows.append(dict(name=x["name"], state=x.get("state"), kind=x.get("kind"), description=x.get("description"),
                         checks="; ".join("%s: %s%s" % (k.get("type"), k.get("detail"), "" if k.get("ok") else " (FAIL)") for k in x.get("checks", [])),
                         version=x.get("version"), port=x.get("port") or "", restore=None if x.get("kind") == "addon" else x.get("restore")))
    return summary(snap.get("counts")), dict(rows=rows, stale=bool(snap.get("stale")), age_s=snap.get("age_s"), total=snap.get("total"),
                                            icon="mdi:home-heart", friendly_name="IH status")


def post_state(entity, state, attrs, token=None, opener=None, timeout=15):
    token = token if token is not None else os.environ.get("SUPERVISOR_TOKEN", "")
    if not token:
        raise RuntimeError("no SUPERVISOR_TOKEN")
    req = urllib.request.Request(REST + "states/" + entity, method="POST", data=json.dumps({"state": state, "attributes": attrs}).encode(),
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        return getattr(r, "status", 200)


def once(snapshot, mode, entity, log, poster=post_state):
    """One pass. -> True when something was published."""
    if mode == "off" or not entity:
        return False
    state, attrs = build(snapshot())
    if mode != "live":
        log("ih_status (dry): %s, %d rows; nothing published" % (state, len(attrs["rows"])))
        return False
    poster(entity, state, attrs)
    return True


def loop(snapshot, mode, entity, seconds, log, poster=post_state, sleep=time.sleep, stop=lambda: False):
    failed = False
    while not stop():
        try:
            once(snapshot, mode, entity, log, poster)
            failed = False
        except Exception as e:
            if not failed:   # log the first failure of a run only
                logfail.report(log, 'ih_status publish', e)
            failed = True
        sleep(max(10, int(seconds)))
