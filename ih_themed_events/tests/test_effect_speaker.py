"""Built effects follow the event's effect speaker pick. Synthetic entities only."""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import effect_test, generator as G, model as M

SPEAKERS = ['media_player.kitchen_2', 'media_player.dining_room', 'media_player.snug']


def event(speakers=SPEAKERS, **effect):
    e = dict({'id': 'boo', 'name': 'Boo', 'sound': 'media-source://media_source/local/x/boo.mp3', 'steps': [{'type': 'sound'}]}, **effect)
    return M.clean_event({'slug': 'party', 'name': 'Party', 'speakers': list(speakers), 'effects': [e]})


def sound_step(ev):
    return G.built_effect_script(ev, ev['effects'][0])['sequence']


class T(unittest.TestCase):
    def test_sound_step_follows_the_pick(self):
        ev = event()
        text = json.dumps(sound_step(ev))
        self.assertIn('input_select.party_effect_speaker', text)
        step = sound_step(ev)[-2]['repeat']['sequence'][0]
        self.assertIn("'Off'", step['if'][0]['value_template'])
        target = step['then'][0]['target']['entity_id']
        self.assertIn("'Dining Room': 'media_player.dining_room'", target)
        self.assertIn("['media_player.dining_room','media_player.snug'] | random", target)   # Random leaves the kitchen out
        self.assertNotIn('kitchen_2', target)

    def test_no_pick_helper_keeps_the_speaker_list(self):
        ev = event(at='20:00')
        self.assertNotIn('input_select', G.helpers(ev))
        step = sound_step(ev)[-2]['repeat']['sequence'][0]
        self.assertEqual(step['target']['entity_id'], SPEAKERS)

    def test_kitchen_only_event_still_has_a_speaker(self):
        step = sound_step(event(['media_player.kitchen_2']))[-2]['repeat']['sequence'][0]
        self.assertIn("['media_player.kitchen_2'] | random", step['then'][0]['target']['entity_id'])

    def test_effect_test_still_targets_real_entities(self):
        _, actions, _ = effect_test.prepare(event())
        self.assertEqual(actions[0]['repeat']['sequence'][0]['target']['entity_id'], SPEAKERS)


if __name__ == '__main__':
    unittest.main()
