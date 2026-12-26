"""0.73.2: the tools a persona needs to act on a private prompt. No network."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import mcp_toolbox
import selfprompts

NAMES = {'selfdone', 'suggestion_save', 'taste_save', 'style_read', 'style_step', 'set_nickname', 'set_picture'}


class App:
    open = True

    def self_open(self, key):
        return self.open

    def picture_source(self, key):
        return 'private' if self.open else ''


def box(open_=True, levels=None):
    b = mcp_toolbox.Toolbox.__new__(mcp_toolbox.Toolbox)
    b.app, b.calls = App(), []
    b.app.open = open_

    def api(method, path, body=None, timeout=60):
        b.calls.append((method, path, body))
        return 200, {'ok': True, 'levels': levels or {'humour_level': 5, 'checkin_level': 5}}
    b.api = api
    return b


class SelfToolTests(unittest.TestCase):
    def test_assistants_get_the_tools_and_the_house_persona_does_not(self):
        self.assertTrue(NAMES <= {t['name'] for t in mcp_toolbox.tools_for('clara')})
        self.assertFalse(NAMES & {t['name'] for t in mcp_toolbox.tools_for('hearth_rob')})

    def test_selfdone_reaches_the_route(self):
        b = box()
        self.assertFalse(b.t_selfdone('clara', {'prompt_id': 'memory_tidy', 'action': 'none', 'outcome': 'nothing needed'})[1])
        self.assertEqual(b.calls, [('POST', '/persona/clara/selfdone', {'prompt_id': 'memory_tidy', 'action': 'none', 'outcome': 'nothing needed'})])

    def test_actions_match_the_audit_actions(self):
        schema = {n: s for n, d, s in mcp_toolbox.TOOLS}['selfdone']
        self.assertEqual(tuple(schema['properties']['action']['enum']), selfprompts.ACTIONS)

    def test_style_step_moves_one_step(self):
        b = box()
        self.assertEqual(b.t_style_step('clara', {'setting': 'humour_level', 'direction': 'up'}), ('humour_level is now 6', False))
        self.assertEqual(b.calls[-1], ('POST', '/persona/clara/levels', {'humour_level': 6}))

    def test_style_step_refuses_check_ins(self):
        b = box()
        self.assertTrue(b.t_style_step('clara', {'setting': 'checkin_level', 'direction': 'up'})[1])
        self.assertEqual(b.calls, [])

    def test_changes_need_an_open_prompt(self):
        b = box(open_=False)
        self.assertTrue(b.t_style_step('clara', {'setting': 'humour_level', 'direction': 'up'})[1])
        self.assertTrue(b.t_set_nickname('clara', {'nickname': 'Cee'})[1])
        self.assertTrue(b.t_set_picture('clara', {'file': 'a.png'})[1])
        self.assertEqual(b.calls, [])

    def test_picture_list(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, 'a.png'), 'w').close()
            old = os.environ.get('IHP_AVATARS')
            os.environ['IHP_AVATARS'] = d
            try:
                out = box().t_set_picture('clara', {})
                self.assertEqual((out[0].split('. ')[0], out[1]), ('saved pictures: a.png', False))
                self.assertIn('describe', out[0])
            finally:
                os.environ.pop('IHP_AVATARS') if old is None else os.environ.__setitem__('IHP_AVATARS', old)

    def test_prompts_name_tools_not_routes(self):
        rules, prompts = selfprompts.load()
        self.assertNotIn('POST ', ' '.join([rules] + [p['text'] for p in prompts]))


if __name__ == '__main__':
    unittest.main()
