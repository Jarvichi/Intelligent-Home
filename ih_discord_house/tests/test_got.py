"""`got ...` in the house channel ticks the OPEN item, not an already-ticked one of the same name."""
import datetime, pathlib, sys, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
from features import house as H


class HA:
    """Like Home Assistant: update_item takes a uid or a name; a name matches the first item, ticked or not."""
    def __init__(self):
        self.list = [{'uid': 'old', 'summary': 'milk', 'status': 'completed'}, {'uid': 'new', 'summary': 'milk', 'status': 'needs_action'}]

    def get_items(self, entity, status='needs_action'):
        return [dict(i) for i in self.list if i['status'] == status]

    def call(self, domain, service, data):
        hit = next(i for i in self.list if data['item'] in (i['uid'], i['summary']))
        hit['status'] = data['status']


class Ctx:
    def __init__(self):
        self.ha = HA()

    def now(self):
        return 1e9


class Got(unittest.TestCase):
    def test_got_ticks_the_open_item(self):
        ctx = Ctx()
        reply, _ = H.Feature(ctx).reply_for('got milk', datetime.datetime.now(datetime.timezone.utc))
        self.assertIn('Ticked: milk', reply)
        self.assertEqual([i['status'] for i in ctx.ha.list], ['completed', 'completed'])


if __name__ == '__main__':
    unittest.main()
