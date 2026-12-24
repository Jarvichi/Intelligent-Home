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


def node_code(stmts, expr):
    code = "const I=require(%s);console.log(JSON.stringify((()=>{%s;return %s})()))" % (json.dumps(os.path.abspath(JS)), stmts, expr)
    r = subprocess.run(['node', '-e', code], capture_output=True, text=True, timeout=30)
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
        self.assertEqual(node('I.levelZ(1,%d)' % gap), 49 + gap)
        self.assertEqual(node('I.explodedGap([])'), 0)

    def test_bad_points_are_dropped(self):
        self.assertEqual(node('I.parsePoints("1,2 x,y 3,4,5 5,6")'), [[1, 2], [5, 6]])

    def test_door_edge(self):
        edges = 'I.edgesOf([[0,0],[200,0],[200,230],[0,230]])'
        self.assertIsNotNone(node('I.edgeFor([[215,230],[255,230]],%s.concat(I.edgesOf([[200,0],[270,0],[270,230],[200,230]])),4)' % edges))
        self.assertIsNone(node('I.edgeFor([[50,100],[90,100]],%s,4)' % edges))


    def test_yaw_projection(self):
        import math
        x, y = node('I.project(10,0,0,%r)' % (math.pi / 2))        # a quarter turn: +x becomes +y
        ex, ey = node('I.project(0,10,0)')
        self.assertAlmostEqual(x, ex, 5); self.assertAlmostEqual(y, ey, 5)
        self.assertEqual(node('I.project(7,3,5,0)'), node('I.project(7,3,5)'))
        c = node('I.project(100,50,0,%r,100,50)' % 1.234)           # the centre stays put at any yaw
        self.assertAlmostEqual(c[0], node('I.project(100,50,0)')[0], 5)
        v = node('I.viewDir(0)'); self.assertEqual([round(q, 6) for q in v], [1, 1])
        v = node('I.viewDir(%r)' % (math.pi / 2)); self.assertEqual([round(q, 6) for q in v], [1, -1])

    def test_front_walls_follow_yaw(self):
        import math
        sq = '[[0,0],[10,0],[10,10],[0,10]]'
        seen = set()
        for k in range(4):
            fr = node('I.edgesOf(%s,%r).filter(e=>e.front).map(e=>[Math.round(e.nx),Math.round(e.ny)])' % (sq, k * math.pi / 2))
            self.assertEqual(len(fr), 2)
            seen.add(tuple(sorted(map(tuple, fr))))
        self.assertEqual(len(seen), 4)                              # a different pair of walls faces you at each quarter turn

    def test_order_correct_at_every_yaw(self):
        import math
        with open(PLAN) as fh:
            plan = json.load(fh)
        import re
        for fl in plan['floors']:
            polys = [[[float(n) for n in q.split(',')] for q in m.split()] for m in re.findall(r'<polygon[^>]*data-room[^>]*points="([^"]+)"', fl['svg'])]
            if len(polys) < 2:
                continue
            for deg in range(0, 360, 15):
                yaw = deg * math.pi / 180
                code = ("const P=%s,Y=%r;const R=P.map((pts,i)=>Object.assign({i,pts,edges:I.edgesOf(pts,Y)},I.boundsOf(pts)));"
                        "const o=I.orderRoomsYaw(R,Y).map(r=>r.i);const bad=[];"
                        "for(let a=0;a<R.length;a++)for(let b=0;b<R.length;b++){if(a!==b&&I.precedes(R[a],R[b],Y)===1&&o.indexOf(a)>o.indexOf(b))bad.push([a,b]);}"
                        "") % (json.dumps(polys), yaw)
                n, bad, uniq = node_code(code, "[o.length,bad.length,new Set(o).size]")
                self.assertEqual((n, uniq), (len(polys), len(polys)))
                self.assertEqual(bad, 0, 'yaw %d' % deg)

    def test_two_squares_swap_when_turned(self):
        import math
        a = [[0, 0], [10, 0], [10, 10], [0, 10]]; b = [[10, 0], [20, 0], [20, 10], [10, 10]]
        for deg, first in ((0, 0), (90, 0), (180, 1), (270, 1)):
            yaw = deg * math.pi / 180
            code = ("const P=%s,Y=%r;const R=P.map((pts,i)=>Object.assign({i,pts,edges:I.edgesOf(pts,Y)},I.boundsOf(pts)));") % (json.dumps([a, b]), yaw)
            got = node_code(code, "I.orderRoomsYaw(R,Y).map(r=>r.i)")
            self.assertEqual(got[0], first, 'yaw %d' % deg)

    def test_wall_order_concave_room(self):
        # An L-shaped room: its inner wall (x=10..20 at y=10) stands in front of the far wall at y=0 for a viewer at +x,+y.
        # Whole-room sorting cannot get both right; per-wall sorting must put every wall after the walls it hides.
        segs = '[{a:[0,0],b:[20,0]},{a:[10,10],b:[20,10]},{a:[0,20],b:[10,20]},{a:[10,10],b:[10,20]}]'
        order = node_code('', 'I.orderWalls(%s,0).map(w=>w.a.join("_")+"-"+w.b.join("_"))' % segs)
        self.assertLess(order.index('0_0-20_0'), order.index('10_10-20_10'))     # far wall before the wall in front of it
        self.assertLess(order.index('10_10-20_10'), order.index('0_20-10_20'))
        self.assertEqual(node_code('', 'I.wallPrecedes({a:[0,0],b:[20,0]},{a:[10,10],b:[20,10]},0)'), 1)
        self.assertEqual(node_code('', 'I.wallPrecedes({a:[10,10],b:[20,10]},{a:[0,0],b:[20,0]},0)'), -1)
        self.assertEqual(node_code('', 'I.orderWalls([],0).length'), 0)

    def test_wall_order_any_yaw_is_a_permutation(self):
        out = node_code('const s=[[0,0,9,0],[9,0,9,9],[9,9,0,9],[0,9,0,0],[3,3,6,3]].map(q=>({a:[q[0],q[1]],b:[q[2],q[3]]}));',
                        '[0,0.5,1.7,3.1,4.4].map(y=>I.orderWalls(s,y).length)')
        self.assertEqual(out, [5] * 5)


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class Details(unittest.TestCase):
    def test_shapes(self):
        r = node('I.detailShapes([{kind:"furniture",x:0,y:0,w:10,h:5},{kind:"furniture",points:[[0,0],[1,0]]},{kind:"light",x:3,y:4,room:"k"},{kind:"door",x1:0,y1:0,x2:10,y2:0,swing:1},{kind:"door",x1:1,y1:1,x2:1,y2:1},{kind:"x"},null])')
        self.assertEqual([s['kind'] for s in r], ['furniture', 'light', 'door'])
        self.assertEqual(len(r[0]['pts']), 4)
        d = r[2]
        self.assertAlmostEqual(d['leaf'][0], 0, 5); self.assertAlmostEqual(d['leaf'][1], 10, 5)   # quarter turn from the closed position

    def test_not_a_list(self):
        self.assertEqual(node('I.detailShapes("x")'), [])

    def test_default_plan_details_clean(self):
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
        import house
        plan = json.load(open(PLAN))
        items = plan['floors'][0]['details']
        self.assertEqual(len(house.clean_details(items)), len(items))
        self.assertEqual(house.clean_details([{'kind': 'light', 'x': 'a', 'y': 1}, 5, {'kind': 'furniture', 'x': 1, 'y': 1, 'w': 0, 'h': 2}]), [])
        self.assertEqual(house.clean_details('bad'), [])


if __name__ == '__main__':
    unittest.main()


class SpriteTest(unittest.TestCase):
    """Task #668: the 3D rooms draw pixel-art figures for the household."""
    def test_sprites_shipped_and_served(self):
        import json, pathlib
        ui = pathlib.Path(__file__).resolve().parent.parent / 'app' / 'ui'
        js = (ui / 'house-sprites.js').read_text()
        import re
        keys = re.findall(r'"([a-z]+)": "data:image/png;base64,', js)
        self.assertGreaterEqual(len(keys), 1)
        self.assertIn('house-sprites.js', (ui / 'index.html').read_text())
        self.assertIn("'/house-sprites.js'", (ui.parent / 'ui_server.py').read_text())
        self.assertIn('IH_SPRITES', (ui / 'house-iso.js').read_text())
