"""Persona brain door (task #737 P2b). Synthetic notes only."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import persona_brain, mcp


class FakeBrain:
    def __init__(self): self.calls = []
    def t_brain_search(self, a):
        self.calls.append(a)
        return ("- people/family/pat/pat-private.md \u2014 Pat (private)\n    secret thing\n"
                "- house/boiler.md \u2014 Boiler\n    the [boiler] is in the loft\n"
                "- house/wifi.md \u2014 Wifi\n    router in the hall")
    def t_brain_read(self, a):
        return 'x' * 30000 if a.get('path') == 'house/big.md' else 'note text for ' + a.get('path', '')


class T(unittest.TestCase):
    def test_no_exclusion_passes_through_with_cap(self):
        b = FakeBrain(); pb = persona_brain.PersonaBrain(b)
        self.assertIn('Boiler', pb.t_brain_search({'query': 'boiler', 'limit': 99}))
        self.assertEqual(b.calls[0]['limit'], persona_brain.SEARCH_MAX)

    def test_excluded_prefix_is_hidden_from_search_and_read(self):
        b = FakeBrain(); pb = persona_brain.PersonaBrain(b, ['people/family/pat/', ''])
        out = pb.t_brain_search({'query': 'q'})
        self.assertNotIn('pat-private', out); self.assertIn('house/boiler.md', out); self.assertIn('    the [boiler]', out)
        self.assertTrue(pb.t_brain_read({'path': 'people/family/pat/pat-private.md'}).startswith('No such note'))
        self.assertEqual(pb.t_brain_read({'path': 'house/boiler.md'}), 'note text for house/boiler.md')

    def test_all_excluded_and_long_note_cut(self):
        pb = persona_brain.PersonaBrain(FakeBrain(), ['people/', 'house/'])
        self.assertTrue(pb.t_brain_search({'query': 'zzz'}).startswith("No notes match 'zzz'"))
        pb = persona_brain.PersonaBrain(FakeBrain())
        self.assertIn('truncated', pb.t_brain_read({'path': 'house/big.md'}))

    def test_rpc_lists_only_two_read_tools(self):
        resp = mcp.handle_rpc(persona_brain.PersonaBrain(FakeBrain()), {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}, '1', tools=mcp.PERSONA_TOOLS, server_name='x')
        self.assertEqual([t['name'] for t in resp['result']['tools']], ['brain_search', 'brain_read'])
        r = mcp.handle_rpc(persona_brain.PersonaBrain(FakeBrain()), {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'brain_append', 'arguments': {}}}, '1', tools=mcp.PERSONA_TOOLS, server_name='x')
        self.assertIn('error', r)                                       # no write tool on this door


if __name__ == '__main__':
    unittest.main()
