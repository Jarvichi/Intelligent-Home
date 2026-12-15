"""ih_data property_search topic: saved search, area lookup once, normalising, cache, monthly cap, stale, paging. No network."""
import io, json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import property_search as P
from ihlib import db as ihdb

NOW = 1_796_660_000.0
TOK = 'client-token-0123456789'
AUTO = {'data': [{'type': 'OUTCODE', 'displayName': 'XX10', 'locationIdentifier': 'OUTCODE^1'}, {'type': 'OUTCODE', 'displayName': 'XX19', 'locationIdentifier': 'OUTCODE^2600'}, {'displayName': 'bad', 'locationIdentifier': 'x/../y'}]}


def row(i, price=300000, beds=3, feat=False, when='2026-12-10T10:00:00Z', **kw):
    d = {'id': i, 'price': {'amount': price, 'displayPrices': [{'displayPrice': '£{:,}'.format(price or 0)}]}, 'bedrooms': beds, 'bathrooms': 1, 'propertySubType': 'Terraced',
         'propertyTypeFullDescription': '%d bedroom terraced house for sale' % beds, 'displayAddress': 'High Street,\n Anytown', 'featuredProperty': feat, 'firstVisibleDate': when,
         'listingUpdate': {'listingUpdateReason': 'new'}, 'propertyImages': {'mainImageSrc': 'https://media.rightmove.co.uk:443/dir/x_max_476x317.jpeg', 'images': []}}
    d.update(kw)
    return d


def page(rows, per=25):
    return {'status': True, 'data': rows, 'resultsPerPage': per, 'totalResultCount': len(rows)}


class Resp(io.BytesIO):
    headers = {'X-RateLimit-Requests-Remaining': '280'}
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self): self.reqs, self.pages, self.fail = [], {1: page([row('111'), row('222', when='2026-12-12T09:00:00Z')])}, {}
    def __call__(self, req, timeout=0):
        self.reqs.append(req)
        path = req.full_url.split('rapidapi.com')[1].split('?')[0]
        f = self.fail.get(path)
        if isinstance(f, int): raise urllib.error.HTTPError(req.full_url, f, 'x', {}, io.BytesIO(b'{}'))
        if path == '/auto-complete': return Resp(json.dumps(AUTO).encode())
        n = int(dict(p.split('=') for p in req.full_url.split('?')[1].split('&'))['page'])
        pg = self.pages.get(n)
        if isinstance(pg, int): raise urllib.error.HTTPError(req.full_url, pg, 'x', {}, io.BytesIO(b'{}'))
        return Resp(json.dumps(pg or page([])).encode())


class T(unittest.TestCase):
    def make(self, opts=None, cache=True):
        self.t, self.op = [NOW], Opener()
        d = tempfile.mkdtemp()
        self.path = os.path.join(d, 'property_search.json')
        o = dict({'clients': ['t:' + TOK], 'rapidapi_key': 'rapid-secret', 'property_area': 'XX19', 'property_max_price': 450000, 'property_min_beds': 3}, **(opts or {}))
        return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, o, clock=lambda: self.t[0], property_opener=self.op, property_cache=self.path)

    def ask(self, h):
        h._cache.clear()
        return h.get('property_search', {'q': 'ignored', 'x': 'y'}, 't')

    def test_not_configured(self):
        for o in ({'rapidapi_key': ''}, {'property_area': ''}):
            st, b = self.ask(self.make(o))
            self.assertEqual((st, b['data']['configured'], b['data']['listings']), (200, False, []))
        self.assertEqual(self.op.reqs, [])

    def test_area_lookup_once_then_search_and_normalise(self):
        h = self.make()
        st, b = self.ask(h)
        d = b['data']
        self.assertEqual((st, d['configured'], d['stale'], d['cached'], d['count'], d['remaining_requests'], d['notice']), (200, True, False, False, 2, 280, ''))
        self.assertEqual([x['id'] for x in d['listings']], ['222', '111'])          # newest first
        x = d['listings'][1]
        self.assertEqual((x['price'], x['price_text'], x['beds'], x['type'], x['address'], x['url'], x['added'], x['update']),
                         (300000, '£300,000', 3, 'Terraced', 'High Street, Anytown', 'https://www.rightmove.co.uk/properties/111', '2026-12-10', 'new'))
        self.assertTrue(x['image'].startswith('https://media.rightmove.co.uk'))
        paths = [r.full_url.split('rapidapi.com')[1] for r in self.op.reqs]
        self.assertEqual(paths[0], '/auto-complete?location=XX19')
        self.assertEqual(paths[1], '/buy/property-for-sale?identifier=OUTCODE%5E2600&search_radius=3.0&sort_by=NewestListed&added_to_site=7&page=1&max_price=450000&min_bedroom=3')
        self.assertEqual((self.op.reqs[0].get_header('X-rapidapi-key'), self.op.reqs[0].get_header('X-rapidapi-host')), ('rapid-secret', 'uk-real-estate-rightmove.p.rapidapi.com'))
        self.assertNotIn('rapid-secret', json.dumps(b)); self.assertNotIn('rapid-secret', open(self.path).read())
        self.assertNotIn('XX19', json.dumps(b))       # the area is not echoed
        self.assertEqual(len(d['search']['search_id']), 10)
        self.assertEqual(json.load(open(self.path))['used'], 2)
        self.t[0] += 5 * 3600; self.ask(h)             # cache expired: search again, no second area lookup
        self.assertEqual([r.full_url.split('rapidapi.com')[1].split('?')[0] for r in self.op.reqs], ['/auto-complete', '/buy/property-for-sale', '/buy/property-for-sale'])

    def test_identifier_option_skips_lookup_and_bad_one_ignored(self):
        h = self.make({'property_identifier': 'outcode^77', 'property_area': ''})
        self.ask(h); self.assertIn('identifier=OUTCODE%5E77', self.op.reqs[0].full_url); self.assertEqual(len(self.op.reqs), 1)
        h = self.make({'property_identifier': 'x/../y', 'property_area': ''})
        self.assertFalse(self.ask(h)[1]['data']['configured'])

    def test_featured_duplicate_merged_and_filters(self):
        h = self.make()
        self.op.pages[1] = page([row('111', feat=True), row('111'), row('333', price=500000), row('444', beds=2), row('bad/id'), 'junk', row('555', price=None)])
        d = self.ask(h)[1]['data']
        self.assertEqual(sorted(x['id'] for x in d['listings']), ['111', '555'])
        self.assertFalse([x for x in d['listings'] if x['id'] == '111'][0]['featured'])

    def test_cache_and_restart(self):
        h = self.make()
        self.ask(h); n = len(self.op.reqs)
        self.t[0] += 3 * 3600; self.assertTrue(self.ask(h)[1]['data']['cached']); self.assertEqual(len(self.op.reqs), n)
        h2 = H.Hub(h.db, None, {'clients': ['t:' + TOK], 'rapidapi_key': 'k', 'property_area': 'XX19', 'property_max_price': 450000, 'property_min_beds': 3},
                   clock=lambda: self.t[0], property_opener=self.op, property_cache=self.path)
        self.assertTrue(self.ask(h2)[1]['data']['cached']); self.assertEqual(len(self.op.reqs), n)
        h3 = H.Hub(h.db, None, {'clients': ['t:' + TOK], 'rapidapi_key': 'k', 'property_area': 'XX19', 'property_max_price': 300000},
                   clock=lambda: self.t[0], property_opener=self.op, property_cache=self.path)
        self.assertFalse(self.ask(h3)[1]['data']['cached'])          # a changed search is a new search

    def test_second_page_only_when_first_is_full(self):
        h = self.make({'property_max_pages': 2})
        self.op.pages = {1: page([row(str(100 + i)) for i in range(3)], per=3), 2: page([row('900')], per=3)}
        d = self.ask(h)[1]['data']
        self.assertEqual(d['count'], 4); self.assertEqual(d['notice'], '')
        self.assertEqual(len(self.op.reqs), 3)                      # lookup + 2 pages
        h = self.make({'property_max_pages': 1})
        self.op.pages = {1: page([row(str(100 + i)) for i in range(3)], per=3)}
        d = self.ask(h)[1]['data']
        self.assertTrue(d['notice']); self.assertEqual(len(self.op.reqs), 2)

    def test_second_page_failure_gives_partial_not_cached(self):
        h = self.make()
        self.op.pages = {1: page([row(str(100 + i)) for i in range(3)], per=3), 2: 500}
        d = self.ask(h)[1]['data']
        self.assertEqual(d['count'], 3); self.assertTrue(d['notice'])
        n = len(self.op.reqs); self.ask(h); self.assertGreater(len(self.op.reqs), n)

    def test_monthly_cap_counts_every_call_and_serves_stale(self):
        h = self.make({'property_monthly_cap': 3})
        self.ask(h)                                                 # 2 calls
        self.t[0] += 5 * 3600; st, b = self.ask(h)                  # 3rd call
        self.assertEqual(b['data']['notice'], '')
        self.t[0] += 5 * 3600; st, b = self.ask(h)                  # cap reached: stale answer
        self.assertEqual((st, b['data']['stale'], b['stale']), (200, True, True)); self.assertIn('limit', b['data']['notice']); self.assertEqual(len(self.op.reqs), 3)
        self.t[0] += 32 * 86400; st, b = self.ask(h)                # new month
        self.assertFalse(b['data']['stale']); self.assertEqual(len(self.op.reqs), 4)

    def test_cap_without_kept_answer_is_503(self):
        h = self.make({'property_monthly_cap': 1})
        self.assertEqual(self.ask(h)[0], 503)

    def test_http_429_blocks_then_stale(self):
        h = self.make()
        self.ask(h)
        self.op.fail['/buy/property-for-sale'] = 429
        self.t[0] += 5 * 3600
        st, b = self.ask(h); self.assertTrue(b['data']['stale']); n = len(self.op.reqs)
        self.t[0] += 600; st, b = self.ask(h); self.assertTrue(b['data']['stale']); self.assertEqual(len(self.op.reqs), n)    # blocked for an hour: no call

    def test_text(self):
        d = self.ask(self.make())[1]['data']
        t = P.text(d)
        self.assertIn('https://www.rightmove.co.uk/properties/222', t)
        self.assertEqual(P.text({'configured': False, 'notice': 'n'}), 'n')

    def test_radius_and_days_snap(self):
        o = P.PropertySearch({'rapidapi_key': 'k', 'property_area': 'x', 'property_radius': 2.2, 'property_added_days': 5, 'property_max_pages': 9})
        self.assertEqual((o.radius, o.added, o.pages), (3.0, 7, 3))

    # ---- Property tab: saved search override, pause flag, page endpoints (fake values only) ----
    def make_s(self, opts=None):
        h = self.make(opts)
        d = os.path.dirname(self.path)
        self.sp = os.path.join(d, 'property_settings.json')
        return H.Hub(h.db, None, dict({'clients': ['t:' + TOK], 'rapidapi_key': 'rapid-secret', 'property_area': 'XX19', 'property_max_price': 450000, 'property_min_beds': 3}, **(opts or {})),
                     clock=lambda: self.t[0], property_opener=self.op, property_cache=self.path, property_settings=self.sp)

    FORM = {'area': 'ZZ9', 'max_price': 275000, 'min_beds': 2, 'radius': 5, 'added_days': 3}

    def test_save_overrides_options_and_changes_search_id(self):
        h = self.make_s()
        a = self.ask(h)[1]['data']
        self.assertEqual(h.property.get_settings()['source'], 'options')
        h.property.save_search(self.FORM)
        h.property_changed()
        b = self.ask(h)[1]['data']
        self.assertNotEqual(a['search']['search_id'], b['search']['search_id'])                 # the alert plugin re-baselines on this
        self.assertEqual((b['search']['max_price'], b['search']['min_beds'], b['search']['radius_miles'], b['search']['added_days']), (275000, 2, 5.0, 3))
        self.assertEqual(h.property.get_settings()['source'], 'page')
        urls = [r.full_url for r in self.op.reqs]
        self.assertTrue(any('location=ZZ9' in u for u in urls))                                 # the new area, looked up once
        self.assertTrue(any('max_price=275000' in u and 'search_radius=5.0' in u for u in urls))
        self.assertNotIn('ZZ9', json.dumps(b))                                                   # the area is never in the topic answer

    def test_override_survives_restart_and_reset_restores_options(self):
        h = self.make_s()
        sid0 = self.ask(h)[1]['data']['search']['search_id']
        h.property.save_search(dict(self.FORM, area='outcode^77'))
        h2 = H.Hub(h.db, None, {'clients': ['t:' + TOK], 'rapidapi_key': 'k', 'property_area': 'XX19', 'property_max_price': 450000, 'property_min_beds': 3},
                   clock=lambda: self.t[0], property_opener=self.op, property_cache=self.path, property_settings=self.sp)
        self.assertEqual((h2.property.ident, h2.property.area, h2.property.max_price), ('OUTCODE^77', '', 275000))     # an identifier needs no lookup
        h2.property.reset_search()
        self.assertFalse(os.path.exists(self.sp) and json.load(open(self.sp))['search'])
        self.assertEqual(self.ask(h2)[1]['data']['search']['search_id'], sid0)                      # same as the options search: same id, cache reused

    def test_save_validates(self):
        ps = self.make_s().property
        for bad in ({}, dict(self.FORM, area='  '), dict(self.FORM, radius=2), dict(self.FORM, added_days=5), dict(self.FORM, max_price=-1), dict(self.FORM, min_beds=99),
                    dict(self.FORM, max_price='abc'), dict(self.FORM, min_beds=True), 'x'):
            with self.assertRaises(ValueError):
                ps.save_search(bad)
        self.assertEqual(ps.get_settings()['source'], 'options')
        self.assertFalse(os.path.exists(self.sp))
        ps.save_search(dict(self.FORM, area='Fake\x00 Town\n'))
        self.assertEqual(ps.area, 'Fake Town')

    def test_pause_flag_in_answer_survives_restart_and_keeps_search_id(self):
        h = self.make_s()
        d = self.ask(h)[1]['data']
        self.assertIs(d['paused'], False)
        h.property.set_paused(True); h.property_changed()
        e = self.ask(h)[1]['data']
        self.assertIs(e['paused'], True)
        self.assertEqual(d['search']['search_id'], e['search']['search_id'])                       # pausing is not a new search
        self.assertEqual(e['count'], d['count'])
        h2 = H.Hub(h.db, None, {'clients': ['t:' + TOK], 'rapidapi_key': 'k', 'property_area': 'XX19'}, clock=lambda: self.t[0], property_opener=self.op, property_cache=self.path, property_settings=self.sp)
        self.assertTrue(h2.property.paused)
        self.assertTrue(self.make(opts={'property_area': ''}) and self.ask(self.make({'property_area': ''}))[1]['data']['paused'] is False)    # not-configured answers carry it too

    def test_pause_not_taken_from_an_old_kept_answer(self):
        h = self.make_s()
        self.ask(h)
        h.property.set_paused(True); h.property_changed()
        self.t[0] += 5 * 3600
        self.op.fail = {'/buy/property-for-sale': 500}
        h.property.cache.clear()                                                               # force the provider to fail, so the hub serves its last good answer
        st, b = self.ask(h)
        self.assertEqual((st, b['stale']), (200, True))
        self.assertIs(b['data']['paused'], True)

    def test_view_never_calls_upstream_and_shows_usage(self):
        h = self.make_s()
        v = h.property.view(self.t[0])
        self.assertEqual((v['listings'], v['updated_at'], v['configured']), ([], None, True))
        self.assertEqual(self.op.reqs, [])
        self.ask(h); n = len(self.op.reqs)
        self.t[0] += 3 * 86400                                                                   # older than the cache time: still shown, still no call
        v = h.property.view(self.t[0])
        self.assertEqual((len(v['listings']), len(self.op.reqs)), (2, n))
        self.assertEqual((v['usage']['used'], v['usage']['cap']), (n, 150))
        self.assertEqual(h.property.usage(self.t[0] + 40 * 86400)['used'], 0)                     # a new month counts from zero

    def test_ui_endpoints(self):
        import threading, ui_server, urllib.request
        h = self.make_s()
        srv = ui_server.make_server(h, 'x', 0)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def call(path, body=None, ctype='application/json', method=None):
                data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
                req = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path), data=data, headers={'Content-Type': ctype}, method=method)
                try:
                    with urllib.request.urlopen(req) as r:
                        return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e:
                    return e.code, None
            # the test client is 127.0.0.1, not the ingress peer: everything is refused, nothing is written
            self.assertEqual(call('/api/property')[0], 403)
            self.assertEqual(call('/api/property/search', self.FORM)[0], 403)
            self.assertFalse(os.path.exists(self.sp))
            ui_server.PEER = '127.0.0.1'
            st, v = call('/api/property')
            self.assertEqual((st, v['settings']['source'], v['usage']['cap']), (200, 'options', 150))
            self.assertEqual(call('/api/property/search', self.FORM)[0], 200)
            self.assertEqual(call('/api/property/search', dict(self.FORM, radius=2))[0], 400)
            self.assertEqual(call('/api/property/search', b'not json')[0], 400)
            self.assertEqual(call('/api/property/search', self.FORM, ctype='text/plain')[0], 415)
            self.assertEqual(call('/api/property/search', b'{"area":"' + b'x' * 5000 + b'"}')[0], 413)
            self.assertEqual(call('/api/property/pause', {'paused': 'yes'})[0], 400)
            self.assertEqual(call('/api/property/pause', {'paused': True})[0], 200)
            self.assertIs(call('/api/property')[1]['settings']['paused'], True)
            self.assertIs(self.ask(h)[1]['data']['paused'], True)                              # the hub's short cache was cleared
            self.assertEqual(call('/api/property/refresh', {})[0], 200)
            self.assertEqual(call('/api/property/reset', {})[0], 200)
            self.assertEqual(call('/api/property/nope', {})[0], 404)
        finally:
            ui_server.PEER = '172.30.32.2'
            srv.shutdown()

    # ---- request parameters (0.22.0) ----
    def ask_p(self, h, params):
        h._cache.clear()
        return h.get('property_search', params, 't')

    def test_params_whitelisted_in_hub(self):
        for k in ('area', 'min_price', 'max_price', 'min_beds', 'radius', 'added_days'):
            self.assertIn(k, H.PARAMS)

    def test_search_id_fixed_vector_and_no_params_unchanged(self):
        import hashlib
        h = self.make()
        st, b = self.ask(h)
        want = hashlib.sha1(json.dumps(['xx19', 0, 450000, 3, 3.0, 7], sort_keys=True).encode()).hexdigest()[:10]
        self.assertEqual(b['data']['search']['search_id'], want)
        # the same search sent as parameters gives the same id
        st2, b2 = self.ask_p(h, {'area': 'XX19', 'max_price': '450000', 'min_beds': '3', 'radius': '3', 'added_days': '7'})
        self.assertEqual(st2, 200)
        self.assertEqual(b2['data']['search']['search_id'], want)
        # an identifier uses the identifier, not the text
        _, b3 = self.ask_p(h, {'area': 'outcode^2600'})
        self.assertEqual(b3['data']['search']['search_id'], hashlib.sha1(json.dumps(['OUTCODE^2600', 0, 0, 0, 3.0, 7], sort_keys=True).encode()).hexdigest()[:10])

    def test_bad_values_are_400(self):
        h = self.make()
        for bad in ({'area': 'XX19', 'min_price': 'abc'}, {'area': 'XX19', 'max_price': '-5'}, {'area': 'XX19', 'min_beds': '99'}, {'area': 'XX19', 'radius': 'far'},
                    {'area': 'XX19', 'radius': '99'}, {'area': 'XX19', 'added_days': '0'}, {'area': 'XX19', 'added_days': '30'}):
            st, b = self.ask_p(h, bad)
            self.assertEqual((st, b['ok']), (400, False), bad)
        self.assertEqual(self.op.reqs, [])

    def test_radius_and_days_snap(self):
        h = self.make()
        _, b = self.ask_p(h, {'area': 'XX19', 'radius': '4.2', 'added_days': '5'})
        self.assertEqual((b['data']['search']['radius_miles'], b['data']['search']['added_days']), (5.0, 7))

    def test_two_parameter_sets_cache_separately(self):
        h = self.make()
        _, a = self.ask_p(h, {'area': 'XX19', 'max_price': '300000'})
        self.op.pages = {1: page([row('999', price=100000)])}
        _, b = self.ask_p(h, {'area': 'XX19', 'max_price': '200000'})
        self.assertNotEqual(a['data']['search']['search_id'], b['data']['search']['search_id'])
        self.assertEqual([r['id'] for r in b['data']['listings']], ['999'])
        self.assertEqual({r['id'] for r in a['data']['listings']}, {'111', '222'})
        n = len(self.op.reqs)
        _, a2 = self.ask_p(h, {'area': 'XX19', 'max_price': '300000'})      # provider cache hit, no new call
        self.assertEqual(len(self.op.reqs), n)
        self.assertEqual({r['id'] for r in a2['data']['listings']}, {'111', '222'})
        # upstream query carries the request values
        q = [r.full_url for r in self.op.reqs if 'property-for-sale' in r.full_url]
        self.assertIn('max_price=200000', q[-1])
        self.assertNotIn('min_bedroom', q[-1])

    def test_last_good_never_crosses_parameter_sets(self):
        h = self.make()
        self.ask_p(h, {'area': 'XX19', 'max_price': '300000'})
        self.t[0] += 10 * 3600
        self.op.fail['/buy/property-for-sale'] = 500
        st, b = self.ask_p(h, {'area': 'XX19', 'max_price': '200000'})
        self.assertEqual(st, 503)
        st, b = self.ask_p(h, {'area': 'XX19', 'max_price': '300000'})
        self.assertEqual((st, b['stale']), (200, True))

    def test_params_without_area_use_saved_area_or_not_configured(self):
        h = self.make()
        _, b = self.ask_p(h, {'max_price': '123456'})
        self.assertTrue(b['data']['configured'])
        self.assertEqual(b['data']['search']['max_price'], 123456)
        h2 = self.make({'property_area': ''})
        _, b2 = self.ask_p(h2, {'max_price': '123456'})
        self.assertEqual((b2['data']['configured'], b2['data']['listings']), (False, []))
        _, b3 = self.ask_p(h2, {'area': 'XX19'})
        self.assertTrue(b3['data']['configured'])

    def test_params_share_global_quota(self):
        h = self.make({'property_monthly_cap': 2})
        self.ask_p(h, {'area': 'XX19'})           # auto-complete + page 1 = 2 calls
        st, b = self.ask_p(h, {'area': 'XX19', 'min_beds': '2'})
        self.assertEqual(st, 503)


if __name__ == '__main__':
    unittest.main()


class MinPriceTest(unittest.TestCase):
    def test_min_price_drops_cheaper_listings(self):
        from providers import property_search as ps
        doc = {'data': [{'id': 1, 'price': 100000}, {'id': 2, 'price': 300000}]}
        norm = lambda o: {'id': o['id'], 'price': o['price'], 'beds': 2, 'added': 1}
        orig = ps.normalise_listing
        ps.normalise_listing = norm
        try:
            rows, _ = ps.normalise_listings(doc, None, None, 200000)
        finally:
            ps.normalise_listing = orig
        self.assertEqual([r['id'] for r in rows], [2])
