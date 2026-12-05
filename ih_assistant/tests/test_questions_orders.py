import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import assistantdb


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.now = [1_800_000_000.0]
        self.adb = assistantdb.get(self.d, clock=lambda: self.now[0])
        self.adb.open()

    def tearDown(self):
        assistantdb.forget(self.d)
        self.tmp.cleanup()


class Questions(Base):
    ROWS = [{'number': 1, 'text': 'q one', 'why': 'w1', 'status': 'later', 'status_date': '2026-10-07'},
            {'number': 2, 'text': 'q two'}]

    def test_migration_2_applied(self):
        self.assertIsNone(self.adb.degraded)
        self.assertEqual(self.adb.health()['schema_version'], 2)
        self.assertIn('clara_questions', self.adb.health()['rows'])
        self.assertIn('clara_orders', self.adb.health()['rows'])

    def test_import_once_then_ignored(self):
        self.assertEqual(self.adb.questions_import(self.ROWS), 2)
        self.assertEqual(self.adb.questions_import(self.ROWS), 0)
        got = self.adb.questions_list()
        self.assertEqual([q['number'] for q in got], [1, 2])
        self.assertEqual(got[0]['status'], 'later')
        self.assertEqual(got[1]['status'], 'open')

    def test_import_rejects_bad_rows_and_changes_nothing(self):
        for bad in ([{'number': 1}], [{'number': 1, 'text': 'a', 'status': 'x'}], [{'number': 1, 'text': 'a'}, {'number': 1, 'text': 'b'}], ['x']):
            with self.assertRaises(ValueError):
                self.adb.questions_import(bad)
        self.assertEqual(self.adb.questions_list(), [])

    def test_add_update_filter(self):
        self.adb.questions_import(self.ROWS)
        self.assertEqual(self.adb.question_add('q three', 'why'), 3)
        self.assertTrue(self.adb.question_update(2, 'answered', '2026-12-05', 'notes/answer'))
        self.assertFalse(self.adb.question_update(99, 'open'))
        self.assertEqual([q['number'] for q in self.adb.questions_list('answered')], [2])
        self.assertEqual(self.adb.questions_list('answered')[0]['answer_link'], 'notes/answer')
        with self.assertRaises(ValueError):
            self.adb.question_update(1, 'done')
        with self.assertRaises(ValueError):
            self.adb.question_update(1, 'open', '5 Dec')

    def test_text_never_in_status(self):
        self.adb.questions_import([{'number': 1, 'text': 'zzsecretqtext'}])
        self.adb.order_add({'item': 'zzsecretitem'})
        self.assertNotIn('zzsecret', repr(self.adb.health()))


class Orders(Base):
    def test_add_update_open_filter(self):
        a = self.adb.order_add({'item': 'kettle', 'eta': '2026-12-09', 'next_step': 'check tracking'})
        b = self.adb.order_add({'item': 'lamp'})
        self.assertEqual(self.adb.orders_list()[0]['status'], 'ordered')
        self.assertTrue(self.adb.order_update(a, {'status': 'delivered'}))
        done = [o for o in self.adb.orders_list() if o['id'] == a][0]
        self.assertEqual(done['delivered'], '2027-01-15')
        self.assertEqual([o['id'] for o in self.adb.orders_list(open_only=True)], [b])
        self.assertFalse(self.adb.order_update(999, {'status': 'shipped'}))

    def test_validation(self):
        for bad in ({}, {'item': ' '}, {'item': 'x', 'status': 'lost'}, {'item': 'x', 'eta': 'soon'}):
            with self.assertRaises(ValueError):
                self.adb.order_add(bad)
        a = self.adb.order_add({'item': 'x'})
        with self.assertRaises(ValueError):
            self.adb.order_update(a, {})


class Degraded(unittest.TestCase):
    def test_degraded_raises_unavailable(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, assistantdb.DB_NAME), 'wb') as f:
                f.write(b'not a database at all' * 50)
            adb = assistantdb.get(d)
            adb.open()
            try:
                self.assertIsNotNone(adb.degraded)
                with self.assertRaises(assistantdb.DatabaseUnavailable):
                    adb.questions_list()
                with self.assertRaises(assistantdb.DatabaseUnavailable):
                    adb.order_add({'item': 'x'})
            finally:
                assistantdb.forget(d)


if __name__ == '__main__':
    unittest.main()
