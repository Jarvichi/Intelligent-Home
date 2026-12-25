"""ih.db: legacy import, restart, degraded behaviour, token removal, no repeat messages."""
import datetime, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import store, orchestrator, npsso_sync, main
from ihlib import db
from jobs import common

NOW = datetime.datetime(2026, 12, 25, 12, 0, tzinfo=datetime.timezone.utc)
FAKE = "FAKE-TOKEN-FOR-TEST-" + "q" * 40
OPTS = {"players": [{"key": "p", "speaker": "bot"}], "timezone": "UTC"}


def put(d, name, value):
    path = os.path.join(d, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        if name.endswith(".jsonl"):
            f.write("".join(json.dumps(x) + "\n" for x in value))
        else:
            json.dump(value, f)


def restart():
    """Forget the open databases, as a new process would."""
    for handle in store._handles.values():
        handle["db"].close()
    store._handles.clear()


def event(at):
    return {"time": at.isoformat(), "kind": "trophy", "game": "G", "text": "a trophy", "big": False}


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(restart)

    def p(self, name):
        return os.path.join(self.d, name)

    def orchestrate(self):
        sent = []
        ctx = common.Ctx(dry=False, log=lambda m: None, data_dir=self.d, opts=OPTS)
        ctx.ha = lambda path, data=None: sent.append(path)
        orchestrator.run(ctx, now=NOW)
        return sent

    def seed(self):
        put(self.d, "library.json", {"entries": {"p": {"g": {"id": "g", "title": "G"}}}})
        put(self.d, "trophy_history_p.jsonl", [{"id": "1", "name": "First"}, {"id": "2", "name": "Second"}])
        put(self.d, "messages.jsonl", [{"player": "p", "sent": True, "time": "2026-12-24T09:00:00+00:00",
                                        "event_time": (NOW - datetime.timedelta(hours=1)).isoformat()}])
        put(self.d, "outbox.jsonl", [{"id": "a"}, {"id": "b"}])
        put(self.d, "outbox_acked.json", ["a"])
        put(self.d, "feeds/psn_p.json", {"events": [event(NOW - datetime.timedelta(hours=1))]})
        put(self.d, "gta_vi/state_p.json", {"counts": {"x": 1}})
        put(self.d, "options.json", {"admin_token": "stays a file"})
        put(self.d, "cache/destiny_p.json", {"c": 1})

    def test_import_once_keeps_data_and_survives_a_restart(self):
        self.seed()
        for _ in range(2):
            self.assertEqual(store.load(self.p("library.json"))["entries"]["p"]["g"]["title"], "G")
            self.assertEqual([r["name"] for r in store.rows(self.p("trophy_history_p.jsonl"))], ["First", "Second"])
            self.assertEqual(store.load(self.p("gta_vi/state_p.json")), {"counts": {"x": 1}})
            self.assertEqual(store.names(self.d, "feeds"), ["psn_p.json"])
            mod = main.Module({"players": [], "providers_enabled": []}, data=self.d, log=lambda m: None)
            self.assertEqual([m["id"] for m in mod.outbox_pending()], ["b"])
            restart()
        self.assertEqual(sorted(os.listdir(self.p("trash"))), ["library.json", "messages.jsonl", "outbox.jsonl", "outbox_acked.json",
                                                             "psn_p.json", "state_p.json", "trophy_history_p.jsonl"])
        self.assertTrue(os.path.exists(self.p("options.json")))
        self.assertTrue(os.path.exists(self.p("cache/destiny_p.json")))
        status = store.status(self.d)
        self.assertEqual((status["degraded"], status["schema_version"], status["import_errors"]), (False, 2, {}))

    def test_a_handled_event_is_not_sent_again_after_the_upgrade(self):
        self.seed()
        self.assertEqual(self.orchestrate(), [])

    def test_a_new_event_is_sent_once(self):
        put(self.d, "feeds/psn_p.json", {"events": [event(NOW - datetime.timedelta(hours=1))]})
        self.assertEqual(self.orchestrate(), ["events/ih_games_message"])
        restart()
        self.assertEqual(self.orchestrate(), [])

    def test_unreadable_message_log_stops_sending(self):
        self.seed()
        os.remove(self.p("messages.jsonl"))
        with open(self.p("messages.jsonl"), "wb") as f:
            f.write(b"\xff\xfe\x00 not text")
        with self.assertRaises(store.StoreError):
            self.orchestrate()
        self.assertTrue(os.path.exists(self.p("messages.jsonl")))
        self.assertIn("messages.jsonl", store.status(self.d)["import_errors"])

    def test_damaged_database_is_reported_not_replaced(self):
        with open(self.p("ih.db"), "wb") as f:
            f.write(b"not a database" * 100)
        for _ in range(2):
            self.assertTrue(store.status(self.d)["degraded"])
            with self.assertRaises(db.DBError):
                self.orchestrate()

    def test_stored_token_is_removed_and_its_date_kept(self):
        old = db.open_db(self.p("ih.db"))
        db.KV(old, "npsso").save("ha_sync", {"npsso": FAKE, "expires": "2027-02-05T12:00:00Z", "backed_up": True})
        old.close()
        kv = store.kv(self.d, "npsso")
        self.assertEqual(npsso_sync.stored(kv), (store.fingerprint(FAKE), "2027-02-05T12:00:00Z"))
        store.maintain(self.d, NOW)
        files = [self.p(n) for n in os.listdir(self.d) if n.startswith("ih.db")]
        files += [os.path.join(self.p("backup"), n) for n in os.listdir(self.p("backup"))]
        for path in files:
            with open(path, "rb") as f:
                self.assertNotIn(FAKE.encode(), f.read(), path)

    def test_daily_snapshot_is_checked_once_a_day(self):
        self.seed()
        self.assertTrue(store.maintain(self.d, NOW))
        self.assertFalse(store.maintain(self.d, NOW))
        self.assertTrue(store.maintain(self.d, NOW + datetime.timedelta(days=1)))
        self.assertEqual(store.status(self.d)["restore_check"], "ok")

    def test_unchanged_value_is_not_written_again_and_ui_can_read(self):
        store.save(self.p("library.json"), {"entries": {}})
        before = store.kv(self.d, "x").db.con.total_changes
        store.save(self.p("library.json"), {"entries": {}})
        self.assertEqual(store.kv(self.d, "x").db.con.total_changes, before)
        self.assertEqual(store.peek(self.p("library.json")), {"entries": {}})


if __name__ == "__main__":
    unittest.main()
