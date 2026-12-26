import datetime
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import layouts
import list_bridge
import receipts
import service
import ticklog


class FakeHA:
    """Fake to-do list: items keep their uid and status; update_item changes status."""
    def __init__(self, items):
        self.items, self.calls = items, []
    def get_items(self, entity, status):
        return [dict(i) for i in self.items if i['status'] == status]
    def call(self, domain, svc, data):
        self.calls.append((svc, data))
        for i in self.items:
            if i['uid'] == data.get('item'):
                i['status'] = data['status']


class FakeLedger:
    def __init__(self, fail=False): self.bodies, self.fail = [], fail
    def post(self, body):
        if self.fail: raise OSError('down')
        self.bodies.append(body); return 'posted'


def item(uid, name, status='needs_action'):
    return {'uid': uid, 'summary': name, 'status': status}


RES = {'shop': 'Shop', 'date': '2026-12-05', 'total': 12.5, 'lines': 3, 'savings': 1,
       'tick': ['Milk', 'Chips', 'Not there', 'Milk', 'Milk'], 'groups': {'Dairy and eggs': 3.0, 'Drinks': 9.5},
       'ledger': [{'raw_name': 'MILK', 'qty': 1, 'unit_price': 1, 'line_total': 1}], 'notes': ['a']}


class ApplyTests(unittest.TestCase):
    def make(self, items, ledger=None, log=''):
        self.ha = FakeHA(items)
        return receipts.Receipts(list_bridge.ShoppingList(self.ha, 'todo.fixture'), ledger or FakeLedger(), log)

    def test_duplicate_names_and_completed_twin(self):
        r = self.make([item('done-1', 'Milk', 'completed'), item('open-1', 'Milk'), item('open-2', 'Chips'), item('open-3', 'Milk')])
        out = r.apply(RES)
        self.assertEqual(out['ticked'], ['Milk', 'Chips', 'Milk'])
        self.assertEqual([d['item'] for _, d in self.ha.calls], ['open-1', 'open-2', 'open-3'])
        self.assertEqual(out['left'], [])
        self.assertIn('The shopping list is now empty.', out['summary'])

    def test_completed_twin_alone_is_not_ticked(self):
        r = self.make([item('done-1', 'Milk', 'completed')])
        out = r.apply(RES)
        self.assertEqual(out['ticked'], [])
        self.assertEqual(self.ha.calls, [])
        self.assertIn('Nothing on the list matched', out['summary'])

    def test_one_open_item_ticked_once(self):
        r = self.make([item('a', 'Milk'), item('b', 'Eggs')])
        out = r.apply(RES)
        self.assertEqual(out['ticked'], ['Milk'])
        self.assertEqual(out['left'], ['Eggs'])

    def test_dry_changes_nothing(self):
        r = self.make([item('a', 'Milk')])
        out = r.apply(RES, dry=True)
        self.assertEqual(out['ticked'], ['Milk'])
        self.assertEqual(self.ha.calls, [])
        self.assertEqual(r.ledger.bodies, [])

    def test_ledger_posted_and_failure_reported(self):
        r = self.make([item('a', 'Milk')])
        self.assertEqual(r.apply(RES)['ledger'], 'posted')
        self.assertEqual(r.ledger.bodies[0]['source'], 'photo')
        r = self.make([item('a', 'Milk')], FakeLedger(fail=True))
        self.assertEqual(r.apply(RES)['ledger'], 'failed: OSError')
        self.assertEqual(self.make([]).apply(dict(RES, ledger=[]))['ledger'], 'skipped')

    def test_ledger_without_url_or_token_is_skipped(self):
        self.assertEqual(receipts.Ledger('', 't').post({}), 'skipped')
        self.assertEqual(receipts.Ledger('http://x', '').post({}), 'skipped')

    def test_shop_log_written_once(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'log.md')
            open(p, 'w').write('# Log\n\n## Earlier\nold\n')
            r = self.make([], log=p)
            self.assertEqual(r.apply(RES)['shop_log'], 'written')
            text = open(p).read()
            self.assertIn('## Sat 5 Dec 2026: total 12.50, 3 items (Shop)', text)
            self.assertLess(text.index('- Drinks 9.50'), text.index('- Dairy and eggs 3.00'))
            self.assertLess(text.index('Dairy and eggs'), text.index('## Earlier'))
            self.assertEqual(r.apply(RES)['shop_log'], 'skipped')

    def test_bad_result_rejected(self):
        with self.assertRaises(receipts.ReceiptError):
            self.make([]).apply({'tick': 'Milk'})


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.ha = FakeHA([item('a', 'Milk')])
        shopping = list_bridge.ShoppingList(self.ha, 'todo.fixture')
        self.app = service.App(layouts.connect(':memory:'), shopping, False, receipt=receipts.Receipts(shopping, FakeLedger()))

    def test_live_apply_is_gated_dry_is_not(self):
        self.assertEqual(self.app.route('POST', '/receipts/apply', {'result': RES})[0], 403)
        self.assertEqual(self.ha.calls, [])
        status, out = self.app.route('POST', '/receipts/apply', {'result': RES, 'dry': True})
        self.assertEqual((status, out['ticked']), (200, ['Milk']))
        self.app.list_writes_enabled = True
        self.assertEqual(self.app.route('POST', '/receipts/apply', {'result': RES})[0], 200)
        self.assertEqual(len(self.ha.calls), 1)

    def test_bad_requests(self):
        self.app.list_writes_enabled = True
        self.assertEqual(self.app.route('POST', '/receipts/apply', {'result': 'x'})[0], 400)
        self.assertEqual(self.app.route('POST', '/receipts/apply', {'result': {'tick': 'x'}})[0], 400)


class TripTests(unittest.TestCase):
    RULES = [['Dairy', 'milk'], ['Drinks', 'cola']]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.items = [item('1', 'Milk'), item('2', 'Cola', 'completed')]
        self.now = datetime.datetime(2026, 1, 1, 10, 0)
        self.shopping = list_bridge.ShoppingList(FakeHA(self.items), 'x')
        self.db = layouts.connect(':memory:')
        self.log = ticklog.TickLog(self.shopping, os.path.join(self.tmp.name, 'log'), self.db, clock=lambda: self.now)
        self.app = service.App(self.db, self.shopping, True, receipt=receipts.Receipts(self.shopping, FakeLedger()), ticklog=self.log)

    def tick(self):
        self.items[0]['status'] = 'completed'

    def test_nothing_logged_without_a_trip(self):
        self.log.poll()
        self.tick()
        self.assertEqual(self.log.poll(), [])

    def test_trip_logs_new_ticks_until_time_limit(self):
        self.assertEqual(self.app.route('POST', '/ticklog/start', {'minutes': 30})[0], 200)
        self.assertTrue(self.app.route('GET', '/ticklog')[1]['active'])
        self.tick()
        self.assertEqual(self.log.poll(), ['Milk'])
        self.now += datetime.timedelta(minutes=31)
        self.items[0]['status'] = 'needs_action'
        self.assertEqual(self.log.poll(), [])
        self.assertFalse(self.app.route('GET', '/ticklog')[1]['active'])

    def test_real_receipt_ends_trip_and_is_not_logged(self):
        self.log.start()
        self.app.route('POST', '/receipts/apply', {'result': {'tick': ['Milk']}, 'dry': True})
        self.assertIsNotNone(self.log.until())
        self.app.route('POST', '/receipts/apply', {'result': {'tick': ['Milk']}})
        self.assertIsNone(self.log.until())
        self.assertEqual(self.log.poll(), [])
        self.assertFalse([f for f in os.listdir(self.log.dir) if f.endswith('.tsv')])

    def test_short_history_keeps_saved_ranks_and_import_adds_to_them(self):
        ap = os.path.join(self.tmp.name, 'aisles.json')
        with open(ap, 'w') as f:
            json.dump({'match': self.RULES, 'order': ['Dairy'], 'rank': {'bread': 0.5}}, f)
        self.log.aisles_path = ap
        self.assertEqual(self.app.route('POST', '/ticklog/import', {'date': '2025-12-01', 'text': '10:00:00\tMilk\n'})[1]['imported'], True)
        with open(ap) as f:
            self.assertEqual(json.load(f)['rank'], {'bread': 0.5})
        trip = '10:00:00\tCola\n10:01:00\tMilk\n10:02:00\tEggs\n'
        self.app.route('POST', '/ticklog/import', {'date': '2025-12-08', 'text': trip})
        with open(ap) as f:
            self.assertEqual(json.load(f)['rank'], {'bread': 0.5, 'cola': 0.0, 'eggs': 1.0, 'milk': 0.5})
        self.assertFalse(self.app.route('POST', '/ticklog/import', {'date': '2025-12-08', 'text': trip})[1]['imported'])

    def test_bad_trip_requests(self):
        self.assertEqual(self.app.route('POST', '/ticklog/start', {'minutes': 0})[0], 400)
        self.assertEqual(self.app.route('POST', '/ticklog/import', {'date': '../x', 'text': ''})[0], 400)
        self.assertEqual(service.App(self.db, self.shopping).route('POST', '/ticklog/start', {})[0], 503)
        self.assertEqual(self.app.route('GET', '/aisles')[0], 404)


class TickLogTests(unittest.TestCase):
    MATCH = [['Dairy', 'milk|eggs'], ['Drinks', 'juice']]

    def test_poll_logs_new_ticks_by_uid(self):
        with tempfile.TemporaryDirectory() as d:
            ha = FakeHA([item('1', 'Milk', 'completed'), item('2', 'Milk'), item('3', 'Juice')])
            t = ticklog.TickLog(list_bridge.ShoppingList(ha, 'x'), d, layouts.connect(':memory:'))
            t.start()   # the existing completed twin is not logged
            ha.items[1]['status'] = 'completed'
            self.assertEqual(t.poll(), ['Milk'])
            self.assertEqual(t.poll(), [])
            lines = open(os.path.join(d, next(f for f in os.listdir(d) if f.endswith('.tsv')))).read().splitlines()
            self.assertEqual([l.split('\t')[1] for l in lines], ['Milk'])

    def test_learn_order_and_rank(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, '2026-12-01.tsv')
            open(f, 'w').write('10:00:00\tJuice\n10:01:00\tMilk x2\n10:02:00\tEggs\n')
            order, rank = ticklog.learn([f], self.MATCH, ['Dairy', 'Drinks', 'Other'])
            self.assertEqual(order, ['Drinks', 'Dairy', 'Other'])
            self.assertEqual(rank, {'eggs': 1.0, 'juice': 0.0, 'milk': 0.5})

    def test_short_trip_ignored_and_default_order_kept(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'a.tsv'); open(f, 'w').write('10:00:00\tMilk\n')
            self.assertEqual(ticklog.learn([f], self.MATCH, ['Dairy', 'Drinks', 'Other']), (['Dairy', 'Drinks', 'Other'], {}))

    def test_relearn_updates_layouts_and_aisles_file(self):
        with tempfile.TemporaryDirectory() as d:
            db = layouts.connect(':memory:')
            doc = {'stores': {'default': 'a', 'stores': [{'id': 'a', 'name': 'S', 'order': ['Other']}]},
                   'aisles': {'match': self.MATCH, 'order': ['Dairy', 'Drinks', 'Other'], 'rank': {}}}
            layouts.save(db, doc)
            ap = os.path.join(d, 'aisles.json'); json.dump({'match': self.MATCH, 'order': [], 'rank': {}, 'keep': 1}, open(ap, 'w'))
            open(os.path.join(d, '2026-12-01.tsv'), 'w').write('1\tJuice\n'.replace('1', '10:00:00') + '10:01:00\tMilk\n10:02:00\tEggs\n')
            t = ticklog.TickLog(list_bridge.ShoppingList(FakeHA([]), 'x'), d, db, ap)
            self.assertTrue(t.relearn())
            self.assertEqual(layouts.read(db)[0]['aisles']['order'], ['Drinks', 'Dairy', 'Other'])
            cfg = json.load(open(ap))
            self.assertEqual((cfg['keep'], cfg['order'][0], cfg['rank']['juice']), (1, 'Drinks', 0.0))


if __name__ == '__main__':
    unittest.main()
