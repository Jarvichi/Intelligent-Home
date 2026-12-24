import io, json, os, sys, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import facts


class R:
    def __init__(s, o): s.o = o
    def __enter__(s): return s
    def __exit__(s, *a): return False
    def read(s, n=-1): return json.dumps(s.o).encode()


def ok_opener(seen=None):
    def op(req, timeout=None):
        if seen is not None: seen.append(req)
        return R({'ok': True, 'answer': 'It costs 70 pounds.\nSource: https://news.example.com/a\nSource: https://odd.test/x'})
    return op


class Guard(unittest.TestCase):
    def test_public_question_passes_and_is_cut(self):
        q, why = facts.clean('  What is the latest news on the   Mars rocket launch? ' + 'x' * 200)
        self.assertEqual(why, ''); self.assertLessEqual(len(q), 120); self.assertNotIn('  ', q)

    def test_private_things_refused(self):
        for t in ('mail me at a.b@example.com', 'ip 192.168.1.20 down', 'device aa:bb:cc:dd:ee:ff', 'is light.kitchen_main on', 'call 07700 900123 now',
                  'weather at SW1A 1AA', 'cafes near 12 High Street', 'see http://x.test'):
            self.assertEqual(facts.clean(t)[1], 'private', t)

    def test_household_words_refused_whole_word_only(self):
        self.assertEqual(facts.clean('what did Zed say about it', ['zed'])[1], 'private')
        self.assertEqual(facts.clean('zedland news', ['zed'])[1], '')

    def test_empty(self):
        self.assertEqual(facts.clean('   ')[1], 'empty')


class Check(unittest.TestCase):
    def test_sends_only_current_facts(self):
        seen = []
        r = facts.check('GTA 6 price', 'http://ai:8801', 'tok', opener=ok_opener(seen))
        self.assertTrue(r['ok'])
        body = json.loads(seen[0].data)
        self.assertEqual(body, {'capability': 'current_facts', 'text': 'GTA 6 price'})
        self.assertEqual(seen[0].get_header('Authorization'), 'Bearer tok')

    def test_private_never_sent(self):
        seen = []
        r = facts.check('who is 192.168.1.5', 'http://ai:8801', 'tok', opener=ok_opener(seen))
        self.assertFalse(r['ok']); self.assertEqual(seen, [])

    def test_off_without_token_or_url(self):
        self.assertEqual(facts.check('news', 'http://ai', '')['reason'], 'off')
        self.assertEqual(facts.check('news', '', 'tok')['reason'], 'off')

    def test_failure_and_cap_fallbacks(self):
        def boom(req, timeout=None): raise OSError('down')
        self.assertEqual(facts.check('news', 'http://ai', 't', opener=boom)['reason'], 'fail')
        def h429(req, timeout=None): raise urllib.error.HTTPError('u', 429, 'x', {}, io.BytesIO(b''))
        r = facts.check('news', 'http://ai', 't', opener=h429)
        self.assertEqual(r['reason'], 'cap'); self.assertIn('Do not present', r['text'])
        def bad(req, timeout=None): return R({'ok': False, 'error': 'daily cap reached'})
        self.assertEqual(facts.check('news', 'http://ai', 't', opener=bad)['reason'], 'cap')
        def h403(req, timeout=None): raise urllib.error.HTTPError('u', 403, 'x', {}, io.BytesIO(b''))
        self.assertEqual(facts.check('news', 'http://ai', 't', opener=h403)['reason'], 'fail')

    def test_allowlist_drops_other_domains(self):
        r = facts.check('news', 'http://ai', 't', allow=['example.com'], opener=ok_opener())
        self.assertIn('news.example.com', r['text']); self.assertNotIn('odd.test', r['text']); self.assertTrue(r['filtered'])
        r = facts.check('news', 'http://ai', 't', opener=ok_opener())
        self.assertIn('odd.test', r['text'])


if __name__ == '__main__':
    unittest.main()
