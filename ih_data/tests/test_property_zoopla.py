"""ih_data property_search source=zoopla. No network."""
import io, json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import property_zoopla as Z
from ihlib import db as ihdb

TOK = 'client-token-0123456789'
AUTO = {'data': {'geoSuggestion': [{'geoIdentifier': 'schools/x', 'geoLabel': 'Anytown'}, {'geoIdentifier': 'anytown', 'geoLabel': 'Anytown, Shire'}]}}


def row(i, price='£300,000', beds=3, prefix=''):
    return {'listingId': i, 'title': '%d bed terraced house for sale' % beds, 'price': price, 'priceTitle': prefix, 'address': 'High Street, Anytown AA1',
            'image': {'src': 'https://lid.zoocdn.com/a.jpg'}, 'flag': None}


def page(rows, total=None, featured=()):
    return {'data': {'searchListings': {'pagination': {'totalResults': len(rows) if total is None else total}, 'listings': {'regular': rows, 'featured': list(featured)}}}}


class Resp(io.BytesIO):
    headers = {'X-RateLimit-Requests-Remaining': '490'}
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self): self.reqs, self.pages, self.fail = [], {1: page([row('11'), row('22', prefix='From')], featured=[row('99')])}, None
    def __call__(self, req, timeout=0):
        self.reqs.append(req)
        if self.fail: raise urllib.error.HTTPError(req.full_url, self.fail, 'x', {}, io.BytesIO(b'{}'))
        if '/auto-complete' in req.full_url: return Resp(json.dumps(AUTO).encode())
        return Resp(json.dumps(self.pages[int(req.full_url.split('pn=')[1].split('&')[0])]).encode())


class T(unittest.TestCase):
    def setUp(self):
        self.op, self.t = Opener(), [1_796_660_000.0]
        self.d = tempfile.mkdtemp()
        o = {'clients': ['t:' + TOK], 'rapidapi_key': 'rapid-secret'}
        self.h = H.Hub(ihdb.open(os.path.join(self.d, 'ih.db'), H.MIGRATIONS), None, o, clock=lambda: self.t[0], property_opener=self.op,
                       property_cache=os.path.join(self.d, 'property_search.json'))

    def ask(self, **p):
        self.h._cache.clear()
        return self.h.get('property_search', dict({'area': 'Anytown', 'max_price': '450000', 'source': 'zoopla'}, **p), 't')

    def test_search(self):
        st, b = self.ask()
        d = b['data']
        self.assertEqual((st, d['source'], d['count']), (200, 'zoopla', 2))
        x = d['listings'][0]
        self.assertEqual((x['id'], x['price'], x['price_text'], x['beds'], x['type'], x['url']),
                         ('22', 300000, 'From £300,000', 3, 'Terraced house', 'https://www.zoopla.co.uk/for-sale/details/22/'))
        self.assertIn('geo_identifier=anytown', self.op.reqs[1].full_url)
        self.assertEqual(self.op.reqs[1].get_header('X-rapidapi-host'), 'zoopla.p.rapidapi.com')
        self.assertNotIn('Anytown', json.dumps(d['search']))
        self.assertEqual(json.load(open(os.path.join(self.d, 'property_zoopla.json')))['used'], 2)
        self.assertEqual(self.h.property.usage(self.t[0])['used'], 0)          # Rightmove quota untouched

    def test_paging_identifier_failure_bad_source(self):
        self.op.pages = {1: page([row('11')], total=2), 2: page([row('22')], total=2)}
        self.assertEqual(self.ask()[1]['data']['count'], 2)
        st, b = self.ask(area='OUTCODE^12')
        self.assertFalse(b['data']['configured'])
        self.assertEqual(self.ask(source='other')[0], 400)
        self.op.fail, self.t[0] = 500, self.t[0] + 5 * 3600
        st, b = self.ask()
        self.assertEqual((st, b['data']['stale']), (200, True))
        self.assertEqual(self.ask(area='Elsewhere')[0], 503)
