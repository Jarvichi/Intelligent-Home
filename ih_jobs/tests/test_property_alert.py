import os, sys, tempfile, unittest
from datetime import datetime, timezone
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from plugins import property_alert as pa

U = 'https://www.rightmove.co.uk/properties/'


def L(i, price=300000, beds=3, added='2026-12-10', update='new', addr='High Street, Anytown'):
    return {'id': str(i), 'price': price, 'price_text': '£{:,}'.format(price), 'beds': beds, 'type': 'Terraced', 'address': addr, 'url': U + str(i), 'added': added, 'update': update}


class Http:
    def __init__(self, listings, sid='abc', ok=True, configured=True, stale=False, ident=None):
        self.doc = {'ok': ok, 'data': {'configured': configured, 'listings': listings, 'search': dict({'search_id': sid}, **({'identifier': ident} if ident else {})), 'stale': stale, 'notice': 'n'}}
        self.calls, self.err = [], None
    def get_json(self, url, headers=None, timeout=0):
        self.calls.append((url, headers))
        if self.err: raise self.err
        return self.doc


class Discord:
    def __init__(self, dry=False): self.dry, self.sent, self.logged, self.fail = dry, [], [], False
    def dm(self, user_id, text, token_option='discord_token', embeds=None, file=None):
        if self.dry:
            self.logged.append(text); return False
        if self.fail: raise OSError('boom')
        self.sent.append((user_id, text)); return True


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.logs = []
        pa.save_search(self.d, self.SEARCH)

    def ctx(self, http, dry=False, discord=None, **s):
        self.dc = discord or Discord(dry)
        opts = {'data_url': 'http://hub:8870', 'data_token': 'tok-secret'}
        return SimpleNamespace(settings={**pa.DEFAULTS, 'user_id': '42', **s}, dry=dry, now=datetime(2026, 12, 14, 8, tzinfo=timezone.utc), http=http, discord=self.dc,
                               state=SimpleNamespace(folder=self.d), log=self.logs.append, option=lambda n: opts.get(n, ''))

    def states(self):
        return dict(pa._db(self.d).con.execute('SELECT id, state FROM seen').fetchall())

    def test_first_run_records_baseline_without_dm(self):
        self.assertTrue(pa.run(self.ctx(Http([L(1), L(2)]))))
        self.assertEqual(self.dc.sent, [])
        self.assertEqual(self.states(), {'1': 'baseline', '2': 'baseline'})

    def test_paused_sends_nothing_records_seen_and_resume_does_not_flood(self):
        pa.run(self.ctx(Http([L(1)])))
        pa.set_paused(self.d, True)
        self.assertTrue(pa.run(self.ctx(Http([L(1), L(2), L(3)]))))
        self.assertEqual(self.dc.sent, [])
        self.assertEqual(self.states(), {'1': 'baseline', '2': 'baseline', '3': 'baseline'})
        pa.set_paused(self.d, False)
        self.assertTrue(pa.run(self.ctx(Http([L(1), L(2), L(3)]))))                    # resumed: the same listings are not new
        self.assertEqual(self.dc.sent, [])
        pa.run(self.ctx(Http([L(1), L(2), L(3), L(4)])))
        self.assertEqual(len(self.dc.sent), 1)                                          # only the genuinely new one

    def test_paused_covers_pending_retries_and_dry_writes_nothing(self):
        pa.run(self.ctx(Http([L(1)])))
        d = Discord(); d.fail = True
        pa.run(self.ctx(Http([L(1), L(2)]), discord=d))
        self.assertEqual(self.states()['2'], 'pending')
        pa.set_paused(self.d, True)
        h = Http([L(1), L(2)])
        pa.run(self.ctx(h, dry=True))
        self.assertEqual(self.states()['2'], 'pending')
        pa.run(self.ctx(h))
        self.assertEqual((self.states()['2'], self.dc.sent), ('baseline', []))

    def test_search_change_while_paused_still_baselines_quietly(self):
        pa.run(self.ctx(Http([L(1)])))
        pa.set_paused(self.d, True)
        pa.save_search(self.d, dict(self.SEARCH, max_price=500000))
        pa.run(self.ctx(Http([L(8), L(9)])))
        self.assertEqual(self.states(), {'8': 'baseline', '9': 'baseline'})

    def test_new_listing_alerted_once_only(self):
        pa.run(self.ctx(Http([L(1)])))
        h = Http([L(1), L(2, price=375000, beds=4, addr='Silver Street')])
        self.assertTrue(pa.run(self.ctx(h)))
        self.assertEqual(len(self.dc.sent), 1)
        user, text = self.dc.sent[0]
        self.assertEqual(user, '42')
        self.assertEqual(text, '\U0001f3e0 New: £375,000, 4 bed terraced\nSilver Street\n' + U + '2')
        self.assertEqual(sum(1 for c in text if ord(c) > 0x2000), 1)           # one emoji
        pa.run(self.ctx(h)); self.assertEqual(self.dc.sent, [])                  # second run: nothing again
        self.assertTrue(h.calls[0][0].startswith('http://hub:8870/data/property_search?'))
        self.assertEqual(h.calls[0][1], {'Authorization': 'Bearer tok-secret'})

    def test_gone_then_back_not_alerted_again(self):
        pa.run(self.ctx(Http([L(1)])))
        pa.run(self.ctx(Http([L(1), L(2)])))
        pa.run(self.ctx(Http([L(1)])))
        pa.run(self.ctx(Http([L(1), L(2)]))); self.assertEqual(self.dc.sent, [])

    def test_price_cut_wording(self):
        pa.run(self.ctx(Http([L(1)])))
        pa.run(self.ctx(Http([L(1), L(3, update='price_reduced')])))
        self.assertIn('Price cut', self.dc.sent[0][1])

    def test_search_change_rebaselines_silently(self):
        pa.run(self.ctx(Http([L(1)])))
        pa.save_search(self.d, dict(self.SEARCH, min_beds=3))
        pa.run(self.ctx(Http([L(1), L(2), L(3)])))
        self.assertEqual(self.dc.sent, [])
        self.assertEqual(self.states(), {'1': 'baseline', '2': 'baseline', '3': 'baseline'})
        pa.run(self.ctx(Http([L(1), L(2), L(3), L(4)]))); self.assertEqual(len(self.dc.sent), 1)

    def test_flood_cap_sends_newest_and_summary(self):
        pa.run(self.ctx(Http([L(1)])))
        rows = [L(1)] + [L(i, added='2026-12-%02d' % (i + 3)) for i in range(2, 9)]    # 7 new
        pa.run(self.ctx(Http(rows), max_per_run=3))
        texts = [t for _, t in self.dc.sent]
        self.assertEqual(len(texts), 4)
        self.assertTrue(all(U + str(i) in texts[k] for k, i in enumerate((6, 7, 8))))
        self.assertIn('and 4 more', texts[3])
        pa.run(self.ctx(Http(rows), max_per_run=3)); self.assertEqual(self.dc.sent, [])

    def test_failed_dm_is_retried_not_lost_nor_repeated(self):
        pa.run(self.ctx(Http([L(1)])))
        bad = Discord(); bad.fail = True
        self.assertFalse(pa.run(self.ctx(Http([L(1), L(2)]), discord=bad)))
        self.assertEqual(self.states()['2'], 'pending')
        self.assertTrue(pa.run(self.ctx(Http([L(1), L(2)]))))
        self.assertEqual(len(self.dc.sent), 1); self.assertEqual(self.states()['2'], 'sent')
        pa.run(self.ctx(Http([L(1), L(2)]))); self.assertEqual(self.dc.sent, [])

    def test_several_recipients_each_get_each_alert_and_summary(self):
        pa.run(self.ctx(Http([L(1)]), user_id='42, 43 44,x'))
        rows = [L(1)] + [L(i, added='2026-12-1%d' % (i % 5)) for i in range(2, 9)]
        pa.run(self.ctx(Http(rows), user_id='42, 43', max_per_run=2))
        self.assertEqual(sorted(u for u, _ in self.dc.sent), ['42'] * 3 + ['43'] * 3)
        self.assertEqual(sum('and 5 more' in t for _, t in self.dc.sent), 2)
        self.assertEqual(pa.recipients('42 43,44;42 x'), ['42', '43', '44'])
        self.assertEqual(pa.recipients(42), ['42']); self.assertEqual(pa.recipients(['1', 2]), ['1', '2'])

    def test_partial_send_stays_sent_all_fail_goes_pending(self):
        pa.run(self.ctx(Http([L(1)])))
        class Half(Discord):
            def dm(self, user_id, text, **k):
                if user_id == '43': raise OSError('boom')
                return super().dm(user_id, text, **k)
        self.assertTrue(pa.run(self.ctx(Http([L(1), L(2)]), discord=Half(), user_id='42,43')))
        self.assertEqual(self.states()['2'], 'sent')
        self.assertEqual(len(self.dc.sent), 1)
        pa.run(self.ctx(Http([L(1), L(2)]), user_id='42,43')); self.assertEqual(self.dc.sent, [])
        bad = Discord(); bad.fail = True
        self.assertFalse(pa.run(self.ctx(Http([L(1), L(2), L(3)]), discord=bad, user_id='42,43')))
        self.assertEqual(self.states()['3'], 'pending')
        self.assertFalse(any('42' in l or '43' in l for l in self.logs))

    def test_channel_post_mentions_everyone_once_and_pending_on_failure(self):
        class Ch(Discord):
            def __init__(s): super().__init__(); s.posts = []
            def post(s, chan, text, token_option='x'):
                if s.fail: raise OSError('boom')
                s.posts.append((chan, text))
        pa.run(self.ctx(Http([L(1)])))
        c = Ch()
        self.assertTrue(pa.run(self.ctx(Http([L(1), L(2)]), discord=c, user_id='42, 43', channel_id='900')))
        self.assertEqual(len(c.posts), 1); self.assertEqual(c.sent, [])
        self.assertTrue(c.posts[0][0] == '900' and c.posts[0][1].startswith('<@42> <@43>\n'))
        pa.run(self.ctx(Http([L(1), L(2)]), discord=c, user_id='42, 43', channel_id='900')); self.assertEqual(len(c.posts), 1)
        c.fail = True
        self.assertFalse(pa.run(self.ctx(Http([L(1), L(2), L(3)]), discord=c, user_id='42', channel_id='900')))
        self.assertEqual(self.states()['3'], 'pending')
        self.assertFalse(any('42' in l or '900' in l for l in self.logs))

    def test_dry_writes_nothing_and_shows_sample(self):
        self.assertTrue(pa.run(self.ctx(Http([L(1), L(2, added='2026-12-12')]), dry=True)))
        self.assertEqual((self.states(), pa.read_snapshot(self.d)['rows']), ({}, []))      # dry recorded nothing
        self.assertEqual(self.dc.sent, [])
        self.assertEqual(len(self.dc.logged), 1); self.assertIn(U + '2', self.dc.logged[0])        # sample = the newest
        self.assertTrue(any('DRY' in x and 'record 2' in x for x in self.logs))

    def test_dry_after_baseline_lists_what_it_would_send_and_saves_nothing(self):
        pa.run(self.ctx(Http([L(1)])))
        pa.run(self.ctx(Http([L(1), L(2)]), dry=True))
        self.assertEqual(len(self.dc.logged), 1); self.assertEqual(self.states(), {'1': 'baseline'})

    def test_hub_problems_are_failures_and_never_baseline(self):
        for h in (Http([], ok=False), Http([], configured=False)):
            self.assertFalse(pa.run(self.ctx(h)))
        h = Http([L(1)]); h.err = OSError('down')
        self.assertFalse(pa.run(self.ctx(h)))
        self.assertEqual((self.states(), pa.read_snapshot(self.d)['rows']), ({}, []))      # nothing recorded
        self.assertFalse(any('tok-secret' in x for x in self.logs))

    def test_bad_rows_ignored_and_link_must_be_rightmove(self):
        pa.run(self.ctx(Http([L(1)])))
        evil = dict(L(5), url='https://evil.example/x')
        pa.run(self.ctx(Http([L(1), evil, {'id': 'x/..', 'url': U + 'x'}, 'junk', L(1)]))); self.assertEqual(self.dc.sent, [])

    def test_no_user_or_options(self):
        self.assertFalse(pa.run(self.ctx(Http([]), user_id='')))
        c = self.ctx(Http([])); c.option = lambda n: ''
        self.assertFalse(pa.run(c))

    SEARCH = {'area': 'Testville', 'min_price': 0, 'max_price': 400000, 'min_beds': 2, 'radius': 3.0, 'added_days': 7}

    def test_search_id_vector(self):
        import hashlib, json
        want = hashlib.sha1(json.dumps(['testville', 0, 400000, 2, 3.0, 7], sort_keys=True).encode()).hexdigest()[:10]
        self.assertEqual(pa.search_id(self.SEARCH), want)
        self.assertEqual(want, pa.search_id(self.SEARCH, None))
        self.assertNotEqual(pa.search_id(self.SEARCH, 'REGION^1'), want)             # the hub's identifier wins over the area text
        self.assertEqual(pa.search_id(self.SEARCH, 'REGION^1'), hashlib.sha1(json.dumps(['REGION^1', 0, 400000, 2, 3.0, 7], sort_keys=True).encode()).hexdigest()[:10])

    def test_clean_override_rules(self):
        self.assertEqual(pa.clean_override({'area': ' Testville '})['radius'], 3.0)
        for bad in ({}, {'area': 'x', 'radius': 2}, {'area': 'x', 'added_days': 5}, {'area': 'x', 'min_beds': 99}, {'area': 'x', 'max_price': True}):
            with self.assertRaises(ValueError):
                pa.clean_override(bad, strict=True)
            self.assertEqual(pa.clean_override(bad), {})

    def test_saved_search_is_sent_as_query_params(self):
        h = Http([L(1)])
        pa.run(self.ctx(h))
        url = h.calls[0][0]
        self.assertTrue(url.startswith('http://hub:8870/data/property_search?'))
        for part in ('area=Testville', 'max_price=400000', 'min_beds=2', 'radius=3.0', 'added_days=7', 'min_price=0'):
            self.assertIn(part, url)

    def test_no_saved_search_is_not_set_up_and_does_nothing(self):
        import shutil
        shutil.rmtree(self.d); os.makedirs(self.d); pa._DBS.clear()
        h = Http([L(1)])
        self.assertTrue(pa.run(self.ctx(h)))
        self.assertEqual((h.calls, self.dc.sent), ([], []))
        self.assertFalse(os.path.exists(os.path.join(self.d, pa.DB_NAME)))
        self.assertTrue(any('not set up' in x for x in self.logs))
        self.assertEqual(pa.refresh(self.ctx(h)), (False, 0))
        self.assertEqual(h.calls, [])
        self.assertIs(pa.read_snapshot(self.d)['paused'], False)

    def test_own_search_id_used_and_change_rebaselines_silently(self):
        pa.run(self.ctx(Http([L(1)], sid='whatever', ident='REGION^1')))
        self.assertEqual(pa._db(self.d).con.execute("SELECT value FROM meta WHERE key='search_id'").fetchone()[0], pa.search_id(self.SEARCH, 'REGION^1'))
        pa.run(self.ctx(Http([L(1), L(2)], ident='REGION^1')))
        self.assertEqual(len(self.dc.sent), 1)                                          # same search: 2 is new
        pa.save_search(self.d, dict(self.SEARCH, max_price=500000))
        pa.run(self.ctx(Http([L(5), L(6)], ident='REGION^1')))
        self.assertEqual(len(self.dc.sent), 0)                                          # search changed: quiet baseline
        self.assertEqual(self.states(), {'5': 'baseline', '6': 'baseline'})

    def test_pause_is_the_local_switch_only_and_defaults_to_not_paused(self):
        pa.run(self.ctx(Http([L(1)])))
        h = Http([L(1), L(2)]); h.doc['data']['paused'] = True          # a hub flag is ignored now
        pa.run(self.ctx(h))
        self.assertEqual(len(self.dc.sent), 1)
        pa.set_paused(self.d, True)
        pa.run(self.ctx(Http([L(1), L(2), L(3), L(4)])))
        self.assertEqual(len(self.dc.sent), 0)
        self.assertEqual(self.states()['4'], 'baseline')

    def test_snapshot_is_written_with_statuses(self):
        pa.run(self.ctx(Http([L(1)])))
        pa.run(self.ctx(Http([L(1), L(2), L(3, update='price_reduced')])))
        snap = pa.read_snapshot(self.d)
        self.assertEqual({r['id']: r['state'] for r in snap['rows']}, {'1': 'listed', '2': 'alerted', '3': 'alerted'})
        self.assertIsNotNone(snap['fetched_at'])

    def test_refresh_sends_nothing_and_rebaselines_only_on_change(self):
        ok, n = pa.refresh(self.ctx(Http([L(1)])))
        self.assertEqual((ok, n, self.dc.sent), (True, 1, []))
        self.assertEqual(self.states(), {'1': 'baseline'})
        ok, n = pa.refresh(self.ctx(Http([L(1), L(2)])))
        self.assertEqual((self.dc.sent, self.states()), ([], {'1': 'baseline'}))         # unchanged search: no re-baseline, no DM
        self.assertEqual(len(pa.read_snapshot(self.d)['rows']), 2)
        self.assertFalse(pa.refresh(self.ctx(Http([], ok=False)))[0])

    def test_dry_writes_no_snapshot(self):
        pa.run(self.ctx(Http([L(1)])))
        pa.run(self.ctx(Http([L(1), L(2)]), dry=True))
        self.assertEqual([r['id'] for r in pa.read_snapshot(self.d)['rows']], ['1'])

    def test_old_database_gets_the_new_table(self):
        import sqlite3
        c = sqlite3.connect(os.path.join(self.d, pa.DB_NAME)); c.close()
        pa._DBS.clear()
        pa.run(self.ctx(Http([L(1)])))
        self.assertEqual(pa.read_snapshot(self.d)['rows'][0]['id'], '1')

    def test_logs_never_hold_addresses(self):
        pa.run(self.ctx(Http([L(1)]))); pa.run(self.ctx(Http([L(1), L(2, addr='Secret Lane')])))
        self.assertFalse(any('Secret Lane' in x for x in self.logs))


ZU = 'https://www.zoopla.co.uk/for-sale/details/'


def Z(i, price=300000, beds=3, addr='High Street, Anytown AA1'):
    return {'id': str(i), 'price': price, 'price_text': '£{:,}'.format(price), 'beds': beds, 'type': 'Terraced house', 'address': addr, 'url': ZU + str(i) + '/', 'added': None, 'update': None}


class Both:
    def __init__(self, right, zoopla): self.right, self.zoopla = right, zoopla
    def get_json(self, url, headers=None, timeout=0):
        z = 'source=zoopla' in url
        rows = self.zoopla if z else self.right
        if rows is None: raise OSError('down')
        return {'ok': True, 'data': dict({'configured': True, 'listings': rows, 'search': {}}, **({'source': 'zoopla'} if z else {}))}


class TwoSources(unittest.TestCase):
    SEARCH = {'area': 'Testville', 'max_price': 450000}
    setUp, ctx, states = T.setUp, T.ctx, T.states

    def run_(self, right, zoopla, **kw):
        self.assertTrue(pa.run(self.ctx(Both(right, zoopla), **kw)))
        return [t for _, t in self.dc.sent]

    def test_switching_zoopla_on_sends_nothing(self):
        self.run_([L(1)], None)
        self.assertEqual(self.run_([L(1)], [Z(5, addr='Oak Road'), Z(6, addr='Elm Road')]), [])
        self.assertEqual(self.states(), {'1': 'baseline', 'z5': 'baseline', 'z6': 'baseline'})

    def test_same_home_alerted_once(self):
        self.run_([L(1)], [])
        sent = self.run_([L(1), L(2, price=350000, addr='Silver St, Anytown')], [Z(7, price=350000, addr='Silver Street, Anytown AA1')])
        self.assertEqual(len(sent), 1)
        self.assertIn('rightmove', sent[0])
        self.assertEqual(self.run_([L(1), L(2, price=350000, addr='Silver St, Anytown')], [Z(7, price=350000, addr='Silver Street')]), [])

    def test_later_arrival_on_other_site_is_silent_but_one_to_one(self):
        self.run_([L(1)], [])
        sent = self.run_([L(1)], [Z(8), Z(9)])          # one pairs with listing 1, the other is a different home
        self.assertEqual(len(sent), 1)

    def test_one_source_down(self):
        self.run_([L(1)], [Z(5, addr='Oak Road')])
        sent = self.run_(None, [Z(5, addr='Oak Road'), Z(6, price=400000, addr='Elm Road')])
        self.assertEqual(len(sent), 1)
        self.assertIn('zoopla', sent[0])
        self.assertIn('1', {r['id'] for r in pa.read_snapshot(self.d)['rows']})
        self.assertEqual(self.run_([L(1)], None), [])
        self.assertFalse(pa.run(self.ctx(Both(None, None))))

    def test_search_change_rebaselines_both(self):
        self.run_([L(1)], [Z(5)])
        pa.save_search(self.d, dict(self.SEARCH, max_price=500000))
        self.assertEqual(self.run_([L(3)], [Z(4, addr='Oak Road')]), [])
        self.assertEqual(set(self.states()), {'3', 'z4'})


if __name__ == '__main__':
    unittest.main()
