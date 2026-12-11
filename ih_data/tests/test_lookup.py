"""ih_data lookup topic: barcode and book, fake upstream replies, caching, stale, cap, bad input. No network."""
import io, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from ihlib import db as ihdb

NOW = 1_796_660_000.0
TOK = 'client-token-0123456789'
OL = {'ISBN:9780140328721': {'title': 'Fantastic Mr Fox', 'subtitle': 'a tale', 'authors': [{'name': 'Roald Dahl'}], 'publish_date': '1988'}}
UPC = {'items': [{'title': 'Some Game', 'brand': 'Acme'}]}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self): self.urls, self.down = [], False
    def __call__(self, req, timeout=0):
        self.urls.append(req.full_url)
        if self.down: raise OSError('down')
        if 'openlibrary' in req.full_url: return Resp(json.dumps(OL if '9780140328721' in req.full_url else {}).encode())
        return Resp(json.dumps(UPC if '5030' in req.full_url else {'items': []}).encode())


def mk(op, opts=None, clock=None):
    o = {'clients': ['t:' + TOK]}
    o.update(opts or {})
    d = tempfile.mkdtemp()
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, o, clock=clock or (lambda: NOW), lookup_opener=op, lookup_cache=os.path.join(d, 'lookup.json'))


class T(unittest.TestCase):
    def test_book(self):
        op = Opener()
        st, b = mk(op).get('lookup/book/978-0-14-032872-1', {}, 't')
        self.assertEqual(st, 200)
        d = b['data']
        self.assertTrue(d['found'])
        self.assertEqual(d['value']['name'], 'Fantastic Mr Fox: a tale')
        self.assertEqual(d['value']['authors'], ['Roald Dahl'])
        self.assertEqual((d['source'], d['age_s'], d['stale'], b['stale']), ('openlibrary', 0, False, False))
        self.assertEqual(len(op.urls), 1)

    def test_barcode_isbn_goes_to_open_library_first(self):
        op = Opener()
        st, b = mk(op).get('lookup/barcode/9780140328721', {}, 't')
        self.assertEqual(b['data']['source'], 'openlibrary')
        self.assertNotIn('upcitemdb', ' '.join(op.urls))

    def test_barcode_upc(self):
        op = Opener()
        st, b = mk(op).get('lookup/barcode/5030', {}, 't')
        self.assertEqual((st, b['data']['value']['name'], b['data']['source']), (200, 'Some Game', 'upcitemdb'))
        self.assertIn('upc=5030', op.urls[0])

    def test_not_found_is_kept_and_not_a_failure(self):
        op = Opener()
        h = mk(op)
        st, b = h.get('lookup/barcode/1234', {}, 't')
        self.assertEqual((st, b['data']['found'], b['data']['value']), (200, False, None))
        n = len(op.urls)
        t = [NOW]
        h.clock = lambda: NOW + 100
        h.lookup.clock = h.clock
        h._cache.clear()
        st, b = h.get('lookup/barcode/1234', {}, 't')
        self.assertEqual(len(op.urls), n)       # kept: no second call
        self.assertEqual(b['data']['age_s'], 100)

    def test_found_kept_30_days_then_refetched(self):
        op = Opener()
        h = mk(op)
        h.get('lookup/barcode/5030', {}, 't')
        h.clock = lambda: NOW + 10 * 86400
        h._cache.clear()
        h.get('lookup/barcode/5030', {}, 't')
        self.assertEqual(len(op.urls), 1)
        h.clock = lambda: NOW + 31 * 86400
        h.lookup.clock = h.clock
        h._cache.clear()
        h.get('lookup/barcode/5030', {}, 't')
        self.assertEqual(len(op.urls), 2)

    def test_upstream_down_serves_kept_answer_stale(self):
        op = Opener()
        h = mk(op)
        h.get('lookup/barcode/5030', {}, 't')
        op.down = True
        h.clock = lambda: NOW + 40 * 86400
        h._cache.clear()
        st, b = h.get('lookup/barcode/5030', {}, 't')
        self.assertEqual(st, 200)
        self.assertTrue(b['stale'])
        self.assertTrue(b['data']['stale'])
        self.assertEqual(b['data']['value']['name'], 'Some Game')

    def test_upstream_down_nothing_kept_is_503(self):
        op = Opener()
        op.down = True
        st, b = mk(op).get('lookup/barcode/5030', {}, 't')
        self.assertEqual((st, b['ok']), (503, False))

    def test_daily_cap_protects_free_tier(self):
        op = Opener()
        h = mk(op, {'lookup_upc_daily_cap': 2})
        h.get('lookup/barcode/1111', {}, 't')
        h.get('lookup/barcode/2222', {}, 't')
        st, b = h.get('lookup/barcode/3333', {}, 't')
        self.assertEqual(st, 503)
        self.assertEqual(len(op.urls), 2)

    def test_bad_input(self):
        h = mk(Opener())
        for path in ('lookup', 'lookup/shoe/123', 'lookup/barcode/abc', 'lookup/barcode/', 'lookup/barcode/' + '1' * 30):
            st, b = h.get(path, {}, 't')
            self.assertEqual(st, 400, path)
        self.assertEqual(h.get('weather/x', {}, 't')[0], 404)

    def test_listed_and_text(self):
        h = mk(Opener())
        self.assertIn('lookup', [t['topic'] for t in h.topics()])
        st, b = h.get('lookup/barcode/5030', {}, 't')
        self.assertIn('Some Game', h.text('lookup/barcode/5030', b))
        self.assertTrue(any(s['topic'] == 'lookup' for s in h.sources()))


if __name__ == '__main__':
    unittest.main()
