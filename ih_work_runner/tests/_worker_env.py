"""Imported FIRST by every worker test: tests never reach a real add-on, token, Home Assistant or state file, and need no folder on the host."""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "..", "app", "worker")
for _p in (HERE, CODE):
    if _p not in sys.path: sys.path.insert(0, _p)
_d = tempfile.mkdtemp(prefix="wqtest-")
os.environ["WQ_DIR"] = _d
os.environ["WQ_SECRETS"] = os.path.join(_d, "no_such_secrets.yaml")
os.environ["WORK_URL"] = "http://127.0.0.1:9"            # nothing listens here
os.environ["IH_TASKS_URL"] = "http://127.0.0.1:9"
os.environ["IH_TASKS_TOKEN_DIR"] = os.path.join(_d, "no_tokens")
os.environ["TASK_FLOW_STATE"] = os.path.join(_d, "tasks_state.json")
os.environ["IH_WORKER_EXTRAS"] = os.path.join(_d, "extras")   # empty: the host extras are absent
os.environ.pop("SUPERVISOR_TOKEN", None)
