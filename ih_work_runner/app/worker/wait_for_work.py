#!/usr/bin/env python3
"""Sleep up to MAX_S seconds between worker passes, but return early (checks every CHECK_S) when the queue has a waiting job and nothing is running,
so a Run now or a freshly fed to-do starts within seconds instead of up to 5 minutes (the owner 13 Nov 2026). Any error: just keeps sleeping."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
MAX_S, CHECK_S = 300, 15

def waiting():
    try:
        import work_queue as W
        c = (W.status_summary() or {}).get("counts", {})
        return c.get("queued", 0) > 0 and c.get("running", 0) == 0
    except Exception:
        return False

if __name__ == "__main__":
    end = time.time() + MAX_S
    while time.time() < end:
        time.sleep(CHECK_S)
        if waiting(): break
