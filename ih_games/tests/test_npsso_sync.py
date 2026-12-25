import datetime, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import npsso_sync as S
import store
from ihlib import db

U = datetime.timezone.utc
T = datetime.datetime(2026, 12, 7, 12, 0, tzinfo=U)
FAKE1, FAKE2 = "FAKE-TOKEN-ONE-xyz", "FAKE-TOKEN-TWO-abc"


class Sync(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.kv = db.KV(db.open_db(os.path.join(self.dir, "ih.db")), "npsso")
        self.path = os.path.join(self.dir, "entries.json")

    def entries(self, token, other=True):
        es = [{"domain": "other", "data": {"npsso": "OTHER-SECRET"}}] if other else []
        if token is not None:
            es.append({"domain": "playstation_network", "data": {"npsso": token}})
        with open(self.path, "w") as f:
            json.dump({"data": {"entries": es}}, f)

    def test_changed_then_unchanged_then_changed(self):
        self.entries(FAKE1)
        self.assertEqual(S.sync(self.kv, self.dir, self.path, T), "synced")
        self.assertEqual(S.stored(self.kv), (store.fingerprint(FAKE1), "2027-02-05T12:00:00Z"))
        self.assertNotIn(FAKE1, json.dumps(self.kv.get(S.KV_NAME)))
        self.assertEqual(S.sync(self.kv, self.dir, self.path, T + datetime.timedelta(days=3)), "unchanged")
        self.assertEqual(S.stored(self.kv)[1], "2027-02-05T12:00:00Z")
        self.entries(FAKE2)
        self.assertEqual(S.sync(self.kv, self.dir, self.path, T + datetime.timedelta(days=4)), "synced")
        self.assertEqual(S.stored(self.kv)[0], store.fingerprint(FAKE2))

    def test_missing_entry_file_and_bad_json(self):
        self.entries(None)
        self.assertEqual(S.sync(self.kv, self.dir, self.path, T), "missing")
        self.assertEqual(S.sync(self.kv, self.dir, os.path.join(self.dir, "nope"), T), "missing")
        open(self.path, "w").write("{not json")
        self.assertEqual(S.sync(self.kv, self.dir, self.path, T), "missing")
        self.assertEqual(S.stored(self.kv), ("", ""))

    def test_only_playstation_entry_is_read(self):
        self.entries(FAKE1)
        self.assertEqual(S.read_ha_npsso(self.path), FAKE1)
        self.assertNotIn("OTHER-SECRET", json.dumps(self.kv.get(S.KV_NAME)))

    def test_apply_ha_first_option_fallback(self):
        opts = {"psn_npsso": "option-token", "psn_npsso_expires": "2027-01-22T10:30:00Z"}
        self.assertFalse(S.apply(opts, self.kv, self.path))
        self.assertEqual(opts["psn_npsso"], "option-token")
        self.entries(FAKE1)
        S.sync(self.kv, self.dir, self.path, T)
        self.assertTrue(S.apply(opts, self.kv, self.path))
        self.assertEqual((opts["psn_npsso"], opts["psn_npsso_expires"]), (FAKE1, "2027-02-05T12:00:00Z"))


class NoLeak(unittest.TestCase):
    def test_module_log_never_has_token(self):
        import main
        d = tempfile.mkdtemp()
        lines = []
        entries = os.path.join(d, "e.json")
        json.dump({"data": {"entries": [{"domain": "playstation_network", "data": {"npsso": FAKE1}}]}}, open(entries, "w"))
        orig = S.ENTRIES_PATH
        S.ENTRIES_PATH = entries
        try:
            m = main.Module({"players": [], "providers_enabled": []}, data=d, log=lines.append)
            self.assertEqual(m.npsso_sync(), "synced")
            self.assertEqual(m.opts["psn_npsso"], FAKE1)
            self.assertEqual(m.npsso_sync(), "unchanged")
        finally:
            S.ENTRIES_PATH = orig
        self.assertEqual(lines, ["npsso synced from HA", "npsso unchanged"])
        self.assertFalse(any(FAKE1 in l for l in lines))


if __name__ == "__main__":
    unittest.main()
