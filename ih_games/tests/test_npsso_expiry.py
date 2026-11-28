import datetime, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import npsso_expiry as N
from ihlib import db

U = datetime.timezone.utc
EXP = "2027-01-22T10:30:00Z"
T = datetime.datetime(2027, 1, 22, 10, 30, tzinfo=U)


class Ctx:
    def __init__(self, dry=False):
        self.dry, self.lines = dry, []

    def log(self, m):
        self.lines.append(m)


class Check(unittest.TestCase):
    def test_windows(self):
        h = datetime.timedelta
        self.assertIsNone(N.check(EXP, T - h(hours=12, minutes=1)))
        self.assertEqual(N.check(EXP, T - h(hours=12)), "warn")
        self.assertEqual(N.check(EXP, T - h(minutes=1)), "warn")
        self.assertEqual(N.check(EXP, T), "expired")
        self.assertEqual(N.check(EXP, T + h(days=3)), "expired")

    def test_bad_and_empty(self):
        for v in ("", None, "soon", "2027-13-99"):
            self.assertIsNone(N.check(v, T))
            self.assertIsNone(N.hours_left(v, T))

    def test_hours_left(self):
        self.assertEqual(N.hours_left(EXP, T - datetime.timedelta(hours=5)), 5.0)


class Run(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.kv = db.KV(db.open_db(os.path.join(self.dir, "ih.db")), "npsso")
        self.sent, self.tasks = [], []

    def go(self, value, now, ctx=None):
        return N.run(value, ctx or Ctx(), self.kv, lambda t: self.sent.append(t) or True, lambda *a: self.tasks.append(a), now)

    def test_once_only(self):
        now = T - datetime.timedelta(hours=11)
        self.assertEqual(self.go(EXP, now), "warn")
        self.go(EXP, now + datetime.timedelta(minutes=15))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(len(self.tasks), 1)
        self.assertEqual(self.tasks[0][2], datetime.date(2027, 1, 22))

    def test_restart_does_not_repeat(self):
        self.go(EXP, T - datetime.timedelta(hours=1))
        self.kv = db.KV(db.open_db(os.path.join(self.dir, "ih.db")), "npsso")
        self.go(EXP, T - datetime.timedelta(minutes=30))
        self.assertEqual(len(self.sent), 1)

    def test_expired_is_second_message(self):
        self.go(EXP, T - datetime.timedelta(hours=1))
        self.go(EXP, T + datetime.timedelta(hours=1))
        self.assertEqual(len(self.sent), 2)

    def test_new_date_rearms(self):
        self.go(EXP, T - datetime.timedelta(hours=1))
        new = "2027-03-23T10:30:00Z"
        self.assertIsNone(self.go(new, T))
        self.go(new, datetime.datetime(2027, 3, 23, 1, tzinfo=U))
        self.assertEqual(len(self.sent), 2)

    def test_not_in_window_no_alert(self):
        self.assertIsNone(self.go(EXP, T - datetime.timedelta(days=5)))
        self.assertEqual(self.sent, [])

    def test_dry_only_logs(self):
        c = Ctx(dry=True)
        self.go(EXP, T - datetime.timedelta(hours=1), c)
        self.assertEqual((self.sent, self.tasks), ([], []))
        self.assertTrue(any("[DRY]" in l for l in c.lines))

    def test_failed_send_retries(self):
        n = []
        N.run(EXP, Ctx(), self.kv, lambda t: False, lambda *a: None, T - datetime.timedelta(hours=1))
        self.go(EXP, T - datetime.timedelta(hours=1))
        self.assertEqual(len(self.sent), 1)

    def test_bad_value_one_log_line(self):
        c = Ctx()
        self.go("garbage", T, c)
        self.go("garbage", T, c)
        self.assertEqual(len(c.lines), 1)
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
