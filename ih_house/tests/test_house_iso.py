"""Isometric floor plan helpers (app/ui/house-iso.js): projection, wall facing, painter's order, floor gap. Runs the pure helpers under node; skipped if node is missing."""
import json
import os
import shutil
import subprocess
import unittest

JS = os.path.join(os.path.dirname(__file__), '..', 'app', 'ui', 'house-iso.js')
PLAN = os.path.join(os.path.dirname(__file__), '..', 'app', 'floorplan.default.json')


def node(expr):
    code = "const I=require(%s);console.log(JSON.stringify(%s))" % (json.dumps(os.path.abspath(JS)), expr)
    r = subprocess.run(['node', '-e', code], capture_output=True, text=True, timeout=20)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class Iso(unittest.TestCase):
    def test_projection(self):
        self.assertEqual(node('I.project(0,0,0)'), [0, 0])
        x, y = node('I.project(10,0,0)')
        self.assertAlmostEqual(x, 8.660254, 4); self.assertAlmostEqual(y, 5)
        self.assertAlmostEqual(node('I.project(10,10,0)')[0], 0)       # same x and y: straight down the screen
        self.assertEqual(node('I.project(0,0,7)')[1], -7)              # height goes up the screen

    def test_wall_facing_either_winding(self):
        sq = '[[0,0],[10,0],[10,10],[0,10]]'
        for pts in (sq, '[[0,10],[10,10],[10,0],[0,0]]'):
            fronts = node('I.edgesOf(%s).filter(e=>e.front).map(e=>[Math.round(e.nx),Math.round(e.ny)])' % pts)
            self.assertCountEqual(fronts, [[1, 0], [0, 1]])

    def test_order_back_to_front(self):
        # default plan, ground floor: kitchen is behind living room (smaller y), both are behind the hallway (larger x)
        with open(PLAN) as fh:
            plan = json.load(fh)
        self.assertIn('data-room', plan['floors'][0]['svg'])
        rooms = [{'k': 'hall', 'minX': 200, 'maxX': 270, 'minY': 0, 'maxY': 230}, {'k': 'living', 'minX': 0, 'maxX': 200, 'minY': 110, 'maxY': 230}, {'k': 'kitchen', 'minX': 0, 'maxX': 200, 'minY': 0, 'maxY': 110}]
        got = [r['k'] for r in node('I.orderRooms(%s)' % json.dumps(rooms))]
        self.assertLess(got.index('kitchen'), got.index('living'))
        self.assertLess(got.index('living'), got.index('hall'))
        self.assertLess(got.index('kitchen'), got.index('hall'))

    def test_order_survives_a_loop(self):
        a = {'k': 'a', 'minX': 0, 'maxX': 10, 'minY': 0, 'maxY': 10}
        self.assertEqual(len(node('I.orderRooms(%s)' % json.dumps([a, dict(a, k='b'), dict(a, k='c')]))), 3)

    def test_floor_gap_and_levels(self):
        pts = node('I.parsePoints("0,0 270,0 270,230 0,230")')
        self.assertEqual(len(pts), 4)
        gap = node('I.explodedGap(%s)' % json.dumps(pts))
        self.assertGreater(gap, 50)
        self.assertEqual(node('I.levelZ(0,%d)' % gap), 0)
        self.assertEqual(node('I.levelZ(1,%d)' % gap), 27 + gap)
        self.assertEqual(node('I.explodedGap([])'), 0)

    def test_bad_points_are_dropped(self):
        self.assertEqual(node('I.parsePoints("1,2 x,y 3,4,5 5,6")'), [[1, 2], [5, 6]])

    def test_door_edge(self):
        edges = 'I.edgesOf([[0,0],[200,0],[200,230],[0,230]])'
        self.assertIsNotNone(node('I.edgeFor([[215,230],[255,230]],%s.concat(I.edgesOf([[200,0],[270,0],[270,230],[200,230]])),4)' % edges))
        self.assertIsNone(node('I.edgeFor([[50,100],[90,100]],%s,4)' % edges))


if __name__ == '__main__':
    unittest.main()
