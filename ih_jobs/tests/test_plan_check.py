import os, sys, tempfile, unittest
from datetime import datetime, timezone
from types import SimpleNamespace
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from plugins import plan_check as pc
import ui_server

PLAN = """---
title: x
---
# Plan: x
**Agent:** gemini (via `claude_scripts/ai_mailbox`, job `20261115-010035`), reviewed by Claude on 2026-11-15.

## Claude's review and the plan we will follow
**NOT REVIEWED YET.** Saved unread.

## Prompt sent to gemini
```
mention light.prompt_only_ignored
```

## gemini's output (unchanged)
Use light.real_one and light.fake_one.
Create a new sensor.brand_new_thing.
input_boolean.helper_x is ignored.
UNCONFIRMED api.
"""
IDS = {'light.real_one', 'sensor.other', 'input_boolean.helper_x'}


class T(unittest.TestCase):
    def test_parse_and_check(self):
        agent, month, out, reviewed = pc.parse_plan(PLAN)
        self.assertEqual((agent, month, reviewed), ('gemini', '202611', False))
        self.assertNotIn('prompt_only_ignored', out)
        self.assertEqual(pc.check_output(out, IDS), (3, 2, 1, True))
        self.assertIsNone(pc.parse_plan('# no marker'))

    def test_run_and_matrix(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'brain', 'p1')); open(os.path.join(d, 'brain', 'p1', 'plan.md'), 'w').write(PLAN)
            ha = SimpleNamespace(get=lambda path: [{'entity_id': e} for e in IDS])
            ctx = SimpleNamespace(ha=ha, settings={'folder': os.path.join(d, 'brain')}, dry=True, now=datetime.now(timezone.utc),
                                  state=SimpleNamespace(folder=os.path.join(d, 'plan_check')), log=lambda m: None)
            self.assertTrue(pc.run(ctx)); self.assertFalse(ui_server.plan_check_payload(d)['available'])
            ctx.dry = False; self.assertTrue(pc.run(ctx))
            out = ui_server.plan_check_payload(d)
            self.assertEqual(out['rows'], [{'agent': 'gemini', 'month': '202611', 'plans': 1, 'with_miss': 1, 'claimed_miss': 1, 'unconfirmed': 1, 'reviewed': 0}])


if __name__ == '__main__':
    unittest.main()
