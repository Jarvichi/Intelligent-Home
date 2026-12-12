"""Floor plans behind the ALARM, DOORS and HEAT tiles: the ih_house client, the bottom bar, tap zones that match what is drawn, the fallback and the prefetch list."""
import datetime
import importlib.util
import io
import json
import pathlib
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import device_frames
import device_http
import device_surface
import house_floors

HAVE_PIL = importlib.util.find_spec('PIL') is not None
needs_pil = unittest.skipUnless(HAVE_PIL, 'Pillow is installed in the add-on image, not on every test machine')
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 5000
BAR = b'\x89PNG\r\n\x1a\n' + b'1' * 5000
PLAN = {'data': {'floor': {'plan': {'floors': [{'slug': 'ground', 'title': 'Ground floor'}, {'slug': 'first', 'title': 'First floor'}, {'slug': 'second', 'title': 'Second'}, {'slug': 'attic', 'title': 'Attic'}]}}}}
TOKEN = 'house-secret-token'


class Response(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self, answer): self.answer, self.calls = answer, []
    def open(self, request, timeout=0):
        self.calls.append((request.full_url, request.get_header('Authorization')))
        if self.answer is None: raise urllib.error.URLError('down')
        return Response(json.dumps(self.answer).encode())


class FakeShooter:
    def __init__(self, value=PNG): self.value, self.urls = value, []
    def shoot_url(self, url, size=None):
        self.urls.append(url)
        return self.value


def client(answer=PLAN, url='http://house.test:8882', token=TOKEN, clock=None, log=None):
    opener = Opener(answer)
    return house_floors.HouseFloors(url, token, opener, clock=clock or (lambda: 1000), log=log or (lambda text: None)), opener


class ClientTests(unittest.TestCase):
    def test_unconfigured_never_touches_the_network(self):
        for url, token in (('', TOKEN), ('http://house.test:8882', ''), ('not a url', TOKEN), (None, None)):
            c, opener = client(url=url, token=token)
            self.assertFalse(c.enabled())
            self.assertEqual((c.floors(), c.picture('heat', 'ground', FakeShooter())), ([], None))
            self.assertEqual(opener.calls, [])

    def test_floors_come_from_the_plan_at_most_three_and_are_cached(self):
        c, opener = client()
        self.assertEqual([s for s, _ in c.floors()], ['ground', 'first', 'second'])
        c.floors()
        self.assertEqual(opener.calls, [('http://house.test:8882/api/house', 'Bearer ' + TOKEN)])

    def test_bad_slugs_are_dropped(self):
        plan = {'data': {'floor': {'plan': {'floors': [{'slug': 'Up Stairs'}, {'slug': 'ground'}, {'slug': 'ground'}, {'slug': '../x'}, 7]}}}}
        self.assertEqual([s for s, _ in client(plan)[0].floors()], ['ground'])

    def test_failure_is_empty_logged_once_without_secrets_and_retried_after_a_wait(self):
        lines, now = [], [1000]
        c, opener = client(None, clock=lambda: now[0], log=lines.append)
        self.assertEqual((c.floors(), c.floors()), ([], []))
        self.assertEqual(len(opener.calls), 1)   # the second call waits
        now[0] += 61
        c.floors()
        self.assertEqual(len(opener.calls), 2)
        self.assertEqual(len(lines), 1)
        self.assertNotIn(TOKEN, lines[0])
        self.assertNotIn('house.test', lines[0])

    def test_plan_without_floors_is_a_failure(self):
        self.assertEqual(client({'data': {}})[0].floors(), [])

    def test_picture_url_carries_mode_floor_and_token_and_is_cached_55_seconds(self):
        now = [1000]
        c, _ = client(clock=lambda: now[0])
        shooter = FakeShooter()
        self.assertEqual(c.picture('doors', 'first', shooter), PNG)
        self.assertEqual(shooter.urls, ['http://house.test:8882/kindle?mode=doors&floor=first&t=' + TOKEN])
        c.picture('doors', 'first', shooter)
        self.assertEqual(len(shooter.urls), 1)
        now[0] += 56
        c.picture('doors', 'first', shooter)
        self.assertEqual(len(shooter.urls), 2)

    def test_failed_redraw_keeps_the_older_picture_and_a_first_failure_is_none(self):
        now = [1000]
        c, _ = client(clock=lambda: now[0])
        shooter = FakeShooter()
        self.assertEqual(c.picture('heat', 'ground', shooter), PNG)
        shooter.value = None
        now[0] += 120
        self.assertEqual(c.picture('heat', 'ground', shooter), PNG)
        self.assertIsNone(c.picture('heat', 'first', shooter))
        self.assertIsNone(c.picture('heat', 'ground', None))
        self.assertIsNone(c.picture('bogus', 'ground', shooter))

    def test_screen_ids(self):
        self.assertEqual(house_floors.screen_id('heat', 'ground'), 'floor_heat_ground')
        self.assertEqual(house_floors.parse('floor_alarm_second'), ('alarm', 'second'))
        for bad in ('floor_heat_', 'floor_x_ground', 'floor_heat_a_b', 'main', 'floor_heat_ground/../x', None, 5):
            self.assertIsNone(house_floors.parse(bad))


class FakeHtml:
    def screen(self, name, payload, alerts=None, now=None): return PNG
    def png(self, data, alerts=None, now=None): return PNG


class FakeActions:
    def describe(self, *a, **k): return None


class FakeHouse:
    def __init__(self, floors=(('ground', 'Ground floor'), ('first', 'First floor'), ('second', 'Second')), picture=PNG):
        self.f, self.p, self.asked = list(floors), picture, []
    def floors(self): return list(self.f)
    def picture(self, mode, slug, renderer):
        self.asked.append((mode, slug))
        return self.p


def surface(house, charging=True, hour=10, html=True):
    stamp = datetime.datetime(2026, 12, 12, hour, 0).astimezone().timestamp()
    data = {'device': {'charging': charging}, 'panels': [], 'tasks': [], 'cooking': {'running': False}}
    s = device_surface.DeviceSurface(lambda: data, lambda: {'configured': True, 'complete': True, 'alerts': []}, lambda page: None, None, FakeActions(), lambda v: PNG, None, lambda: {},
                                     clock=lambda: stamp, html=FakeHtml() if html else None, house=house)
    s.charging = lambda: charging
    return s


def by_box(zones): return {tuple(z['box']): z for z in zones}


class MainTileTests(unittest.TestCase):
    def test_three_tiles_open_the_first_floor_with_a_cached_preview(self):
        _, zones = surface(FakeHouse()).build('main', 0, 'asap')
        z = by_box(zones)
        for box, mode in (((15, 726, 263, 866), 'alarm'), ((545, 726, 792, 866), 'doors'), ((810, 726, 1057, 866), 'heat')):
            self.assertEqual(z[box]['action'], {'kind': 'navigate', 'screen': 'floor_%s_ground' % mode, 'page': 0, 'eat': 'asap'})
            self.assertEqual(z[box]['preview'], 'floor_%s_ground' % mode)

    def test_tile_zones_match_the_drawn_tiles(self):
        css = (pathlib.Path(__file__).resolve().parents[1] / 'app' / 'templates' / 'kindle.css').read_text()
        self.assertIn('.tile{left:calc(15px + var(--i) * 264.7px);top:726px;width:247.7px;height:140px}', css)
        for box, i in ((device_surface.TILE_ALARM, 0), (device_surface.TILE_DOORS, 2), (device_surface.TILE_HEAT, 3)):
            tile = (15 + i * 264.7, 726, 15 + i * 264.7 + 247.7, 866)
            for got, want in zip(box, tile):
                self.assertLessEqual(abs(got - want), 2)

    def test_unconfigured_or_failed_house_leaves_the_tiles_alone(self):
        for house in (None, FakeHouse(floors=())):
            _, zones = surface(house).build('main', 0, 'asap')
            self.assertFalse([z for z in zones if 'floor_' in str(z['action'])])
            self.assertNotIn((545, 726, 792, 866), by_box(zones))
        _, zones = surface(FakeHouse(), html=False).build('main', 0, 'asap')
        self.assertNotIn((545, 726, 792, 866), by_box(zones))

    def test_no_floor_zones_on_battery(self):
        _, zones = surface(FakeHouse(), charging=False).build('main', 0, 'asap')
        self.assertFalse([z for z in zones if 'floor_' in str(z['action'])])

    def test_dinner_button_keeps_the_alarm_tile_16_to_19(self):
        s = surface(FakeHouse(), hour=17)
        s.snapshot = lambda: {'device': {'charging': True}, 'panels': [], 'tasks': [], 'cooking': {'running': False}}
        _, zones = s.build('main', 0, 'asap')
        z = by_box(zones)
        self.assertEqual(z[(15, 726, 263, 866)]['action']['screen'], 'dinner')
        self.assertEqual(z[(545, 726, 792, 866)]['action']['screen'], 'floor_doors_ground')
        self.assertEqual(sum(1 for k in z if k == (15, 726, 263, 866)), 1)


class FloorScreenTests(unittest.TestCase):
    def build(self, screen, house=0, **kw):
        with mock.patch.object(house_floors, 'compose', lambda png, floors, mode, current: BAR):
            return surface(FakeHouse() if house == 0 else house, **kw).build(screen, 0, 'asap')

    def test_zones_are_the_bar_slots_and_the_current_floor_has_none(self):
        image, zones = self.build('floor_heat_first')
        self.assertEqual(image, BAR)
        z = by_box(zones)
        self.assertEqual(set(z), {tuple(house_floors.slot_box(i)) for i in (0, 2, 3)})
        self.assertEqual(z[tuple(house_floors.slot_box(0))]['action']['screen'], 'floor_heat_ground')
        self.assertEqual(z[tuple(house_floors.slot_box(0))]['preview'], 'floor_heat_ground')   # a cached, local switch
        self.assertEqual(z[tuple(house_floors.slot_box(2))]['action']['screen'], 'floor_heat_second')
        back = z[tuple(house_floors.slot_box(3))]
        self.assertEqual(back['action'], {'kind': 'navigate', 'screen': 'main', 'page': 0, 'eat': 'asap'})
        self.assertEqual(back['preview'], 'none')

    def test_slots_are_fixed_and_do_not_overlap(self):
        boxes = [house_floors.slot_box(i) for i in range(4)]
        self.assertEqual(boxes, [[48, 1328, 280, 1432], [296, 1328, 528, 1432], [544, 1328, 776, 1432], [792, 1328, 1024, 1432]])
        for a, b in zip(boxes, boxes[1:]):
            self.assertLess(a[2], b[0])

    def test_two_floor_plan_keeps_back_in_slot_four(self):
        _, zones = self.build('floor_alarm_ground', FakeHouse(floors=(('ground', 'G'), ('first', 'F'))))
        self.assertEqual(set(by_box(zones)), {tuple(house_floors.slot_box(1)), tuple(house_floors.slot_box(3))})

    def test_no_zones_on_battery(self):
        _, zones = self.build('floor_heat_ground', charging=False)
        self.assertEqual(zones, [])

    def test_failed_picture_or_unknown_floor_or_off_falls_back_to_main(self):
        for house, screen in ((FakeHouse(picture=None), 'floor_heat_ground'), (FakeHouse(), 'floor_heat_attic'), (None, 'floor_heat_ground'), (FakeHouse(floors=()), 'floor_heat_ground')):
            image, zones = self.build(screen, house)
            self.assertEqual(image, PNG)   # the main screen (here the fake HTML picture), not the bar
            self.assertNotIn(tuple(house_floors.slot_box(3)), by_box(zones))

    def test_renderer_that_cannot_draw_the_bar_falls_back_to_main(self):
        s = surface(FakeHouse())
        with mock.patch.object(house_floors, 'compose', lambda *a: None):
            image, _ = s.build('floor_heat_ground', 0, 'asap')
        self.assertEqual(image, PNG)

    def test_never_raises_from_house(self):
        self.assertEqual(surface(None).build('floor_heat_ground', 0, 'asap')[0], PNG)


class PrefetchAndTransportTests(unittest.TestCase):
    def test_prefetch_list_is_the_popups_then_every_mode_and_floor(self):
        got = surface(FakeHouse()).prefetch_screens()
        self.assertEqual(got[:3], ['dinner', 'home', 'birthdays'])
        self.assertEqual(len(got), 3 + 9)
        for mode in ('alarm', 'doors', 'heat'):
            for floor in ('ground', 'first', 'second'):
                self.assertIn('floor_%s_%s' % (mode, floor), got)
        self.assertEqual(surface(None).prefetch_screens(), ['dinner', 'home', 'birthdays'])
        self.assertEqual(surface(FakeHouse(floors=())).prefetch_screens(), ['dinner', 'home', 'birthdays'])

    def test_every_preview_in_a_frame_is_a_prefetched_screen(self):
        s = surface(FakeHouse())
        with mock.patch.object(house_floors, 'compose', lambda *a: BAR):
            wanted = set(s.prefetch_screens())
            for screen in ['main'] + sorted(wanted):
                _, zones = s.build(screen, 0, 'asap')
                for z in zones:
                    self.assertTrue(z['preview'] in ('none', 'batch') or z['preview'] in wanted, (screen, z['preview']))

    def test_frames_accept_floor_previews_only(self):
        frames = device_frames.DeviceFrames(lambda a: {'ok': True})
        frames.issue(PNG, [{'box': [48, 1328, 280, 1432], 'action': {'kind': 'navigate'}, 'preview': 'floor_heat_first'}])
        for bad in ('floor_heat_', 'floor_x_first', 'main'):
            with self.assertRaises(ValueError):
                frames.issue(PNG, [{'box': [48, 1328, 280, 1432], 'action': {'kind': 'navigate'}, 'preview': bad}])

    def test_http_accepts_floor_screens_and_serves_the_prefetch_list(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        token = 'x' * 40
        s = surface(FakeHouse())
        with mock.patch.object(house_floors, 'compose', lambda *a: BAR):
            frames = device_frames.DeviceFrames(s.dispatch)
            server = ThreadingHTTPServer(('127.0.0.1', 0), device_http.make_handler(frames, s.build, token, None, s.prefetch_screens))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                def get(path):
                    request = urllib.request.Request('http://127.0.0.1:%d%s' % (server.server_port, path), headers={'Authorization': 'Bearer ' + token})
                    with urllib.request.urlopen(request, timeout=5) as r:
                        return r.read().decode()
                self.assertIn('floor_heat_ground', get('/device/v1/prefetch').split('\n'))
                lines = get('/device/v1/frame?screen=floor_heat_first&page=0&eat=asap').split('\n')
                self.assertTrue(lines[0].startswith('frame '))
                zone_lines = [l.split() for l in lines if l.startswith('zone ')]
                self.assertEqual(sorted(z[7] for z in zone_lines), ['floor_heat_ground', 'floor_heat_second', 'none'])
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    get('/device/v1/frame?screen=floor_bogus_x&page=0&eat=asap')
                self.assertEqual(caught.exception.code, 400)
            finally:
                server.shutdown()


@needs_pil
class BarTests(unittest.TestCase):
    def picture(self):
        from PIL import Image
        out = io.BytesIO()
        Image.new('L', (1072, 1448), 200).save(out, 'PNG')
        return out.getvalue()

    def test_bar_is_drawn_where_the_zones_are(self):
        from PIL import Image
        floors = [('ground', 'Ground floor'), ('first', 'First'), ('second', 'Second')]
        image = Image.open(io.BytesIO(house_floors.compose(self.picture(), floors, 'heat', 'first')))
        self.assertEqual((image.mode, image.size), ('L', (1072, 1448)))
        self.assertEqual(image.getpixel((house_floors.slot_box(1)[0] + 20, 1380)), 0)   # the current floor is inverted
        self.assertEqual(image.getpixel((house_floors.slot_box(0)[0] + 20, 1380)), 255)
        self.assertEqual(image.getpixel((house_floors.slot_box(3)[0] + 20, 1380)), 255)
        self.assertEqual(image.getpixel((5, 1380)), 255)       # the strip behind the bar is cleared
        self.assertEqual(image.getpixel((500, 600)), 200)      # the page above is untouched

    def test_wrong_size_or_garbage_is_none(self):
        from PIL import Image
        out = io.BytesIO()
        Image.new('L', (800, 600), 1).save(out, 'PNG')
        self.assertIsNone(house_floors.compose(out.getvalue(), [('ground', 'G')], 'heat', 'ground'))
        self.assertIsNone(house_floors.compose(b'junk', [('ground', 'G')], 'heat', 'ground'))


if __name__ == '__main__':
    unittest.main()
