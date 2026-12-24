"""Reminders for a renewed contract. Synthetic data only."""
import datetime as dt, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import delivery, store

PERSONAS = {'sam': 'p1', 'alex': 'p2'}


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.db = store.open_store(self.t.name + '/m.db'); self.addCleanup(self.db.close)
        self.sent = []

    def save(self, end, who=('sam',)):
        store.save_contract(self.db, {'id': 'net', 'name': 'Broadband', 'kind': 'broadband', 'end': end, 'who': list(who), 'remind_months': [1]})

    def run_on(self, day, sender=None):
        delivery.run(self.db, dt.date.fromisoformat(day), PERSONAS, sender or (lambda p, t: self.sent.append(p) or True))

    def test_renewed_contract_is_reminded_again(self):
        self.save('2027-03-01'); self.run_on('2027-02-02'); self.run_on('2027-02-03')
        self.assertEqual(self.sent, ['p1'])
        self.save('2028-03-01'); self.run_on('2027-03-01')
        self.assertEqual(self.sent, ['p1'])
        self.run_on('2028-02-02'); self.run_on('2028-02-03')
        self.assertEqual(self.sent, ['p1', 'p1'])

    def test_monthly_renewal_and_small_date_correction(self):
        self.save('2027-03-01'); self.run_on('2027-02-01')
        self.save('2027-03-05'); self.run_on('2027-02-06')          # a corrected date is not a new term
        self.assertEqual(self.sent, ['p1'])
        self.save('2027-04-01'); self.run_on('2027-03-02')          # rolled on a month
        self.assertEqual(self.sent, ['p1', 'p1'])

    def test_history_imported_before_the_upgrade_still_counts(self):
        store.import_once(self.db, [{'id': 'net', 'name': 'Broadband', 'kind': 'broadband', 'end': '2027-03-01', 'who': ['sam'], 'remind_months': [1]}], {'net:1': '2027-02-01'})
        self.run_on('2027-02-10')
        self.assertEqual(self.sent, [])

    def test_uncertain_stays_for_its_term_but_not_the_next(self):
        self.save('2027-03-01', ('sam', 'alex'))
        def one_fails(p, t):
            if p == 'p2': raise TimeoutError()
            self.sent.append(p); return True
        self.run_on('2027-02-02', one_fails); self.run_on('2027-02-03')
        self.assertEqual(self.sent, ['p1'])
        self.save('2028-03-01', ('sam', 'alex')); self.run_on('2028-02-02')
        self.assertEqual(self.sent, ['p1', 'p1', 'p2'])

    def test_uncertain_row_from_before_the_upgrade_is_not_resent(self):
        self.save('2027-03-01')
        with self.db:                                               # the table as 0.8.2 made it
            self.db.execute('DROP TABLE deliveries')
            self.db.execute('CREATE TABLE deliveries (key TEXT NOT NULL, recipient TEXT NOT NULL, status TEXT NOT NULL, PRIMARY KEY (key, recipient))')
            self.db.execute("INSERT INTO deliveries VALUES ('net:1', 'sam', 'uncertain')")
        store.open_store(self.t.name + '/m.db').close()
        self.run_on('2027-02-02')
        self.assertEqual(self.sent, [])
        self.save('2028-03-01'); self.run_on('2028-02-02')
        self.assertEqual(self.sent, ['p1'])


if __name__ == '__main__':
    unittest.main()
