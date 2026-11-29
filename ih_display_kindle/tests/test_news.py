"""NEWS screens: the ih_news client, reading aloud through ih_speaker, the three templates, tap zones and tap actions."""
import datetime
import importlib.util
import io
import json
import pathlib
import sys
import unittest
import urllib.error

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import device_surface
import news_client
import news_speaker

HAVE_JINJA = importlib.util.find_spec('jinja2') is not None
needs_jinja = unittest.skipUnless(HAVE_JINJA, 'jinja2 is installed in the add-on image, not on every test machine')
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 5000
CSS = (pathlib.Path(__file__).resolve().parents[1] / 'app' / 'templates' / 'kindle.css').read_text()
STORIES = [{'id': 10 + i, 'title': 'Headline %d <b>' % i, 'summary': 'Summary %d' % i, 'source': 'Source', 'has_image': i % 2 == 0, 'seen': i > 0, 'link': 'x'} for i in range(7)]


class Response(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data)
        self.status = status
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    """Answers by path; records (method, path, body, auth)."""
    def __init__(self, answers): self.answers, self.calls = answers, []
    def open(self, request, timeout=0):
        path = request.full_url.split('8860', 1)[-1]
        self.calls.append((request.get_method(), path, request.data, request.get_header('Authorization')))
        value = self.answers.get(path.split('?')[0] if not path.startswith('/image') else path)
        if value is None: raise urllib.error.URLError('down')
        return Response(value if isinstance(value, bytes) else json.dumps(value).encode())


def client(answers=None, **kw):
    opener = Opener(answers if answers is not None else {'/stories': {'stories': STORIES, 'unseen': 1}, '/unseen_count': {'unseen': 1}, '/seen': {'changed': 1}, '/image/10.png': PNG})
    return news_client.NewsClient('http://news.test:8860', 'secret-token', opener, **kw), opener


class ClientTests(unittest.TestCase):
    def test_off_without_url_or_token_and_never_touches_the_network(self):
        for url, token in (('', 'x'), ('http://news.test:8860', ''), ('not a url', 'x'), (None, None)):
            c = news_client.NewsClient(url, token, Opener({}))
            self.assertFalse(c.enabled())
            self.assertEqual((c.stories(), c.unseen(), c.image(1), c.mark_seen([1])), ([], None, None, False))
            self.assertEqual(c.opener.calls, [])

    def test_stories_are_read_with_the_bearer_token_and_cached(self):
        c, opener = client()
        rows = c.stories()
        self.assertEqual([r['id'] for r in rows], [10 + i for i in range(7)])
        self.assertEqual(set(rows[0]), {'id', 'title', 'summary', 'source', 'has_image', 'seen'})   # the link is not kept
        self.assertEqual(c.stories(), rows)
        self.assertEqual(len(opener.calls), 1)
        self.assertEqual(opener.calls[0][:2], ('GET', '/stories?limit=9'))
        self.assertEqual(opener.calls[0][3], 'Bearer secret-token')

    def test_cache_expires_and_the_last_good_answer_survives_an_outage(self):
        now = [1000.0]
        c, opener = client(clock=lambda: now[0])
        good = c.stories()
        opener.answers.clear()
        now[0] += 10
        self.assertEqual(c.stories(), good)             # still cached
        now[0] += news_client.STORIES_TTL
        self.assertEqual(c.stories(), good)             # expired and unreachable: the old list, no exception
        calls = len(opener.calls)
        c.stories()
        self.assertEqual(len(opener.calls), calls)       # a failure is not retried at once

    def test_failures_never_raise(self):
        for answers in ({}, {'/stories': b'not json', '/unseen_count': b'[1]', '/image/10.png': b'<html>'}, {'/stories': {'stories': 'x'}, '/unseen_count': {'unseen': 'x'}}):
            c, _ = client(answers)
            self.assertEqual(c.stories(), [])
            self.assertIsNone(c.unseen())
            self.assertIsNone(c.image(10))
            self.assertFalse(c.mark_seen([10]))

    def test_bad_rows_are_dropped_and_text_is_clipped(self):
        c, _ = client({'/stories': {'stories': [{'id': 'x', 'title': 'a'}, {'id': 3}, 5, {'id': 4, 'title': 'T ' * 200, 'summary': 'S ' * 500}]}})
        rows = c.stories()
        self.assertEqual([r['id'] for r in rows], [4])
        self.assertLessEqual(len(rows[0]['title']), 140)
        self.assertLessEqual(len(rows[0]['summary']), 2500)

    def test_unseen_count_image_and_mark_seen(self):
        c, opener = client()
        self.assertEqual(c.unseen(), 1)
        self.assertEqual(c.image(10), PNG)
        self.assertEqual(c.image(10), PNG)
        self.assertEqual([x[1] for x in opener.calls].count('/image/10.png'), 1)
        self.assertIsNone(c.image('10'))
        self.assertIsNone(c.image(11))
        self.assertTrue(c.mark_seen([10, 'x', -1]))
        self.assertEqual(opener.calls[-1][:3], ('POST', '/seen', b'{"ids": [10]}'))
        self.assertFalse(c.mark_seen([]))
        self.assertFalse(c.mark_seen('10'))
        c.unseen()
        self.assertEqual([x[1] for x in opener.calls].count('/unseen_count'), 2)   # the cache was dropped by the tap

    def test_the_only_write_is_post_seen(self):
        c, opener = client()
        c.stories(); c.unseen(); c.image(10); c.mark_seen([10])
        self.assertEqual({x[1] for x in opener.calls if x[0] == 'POST'}, {'/seen'})


class TextTests(unittest.TestCase):
    """ih_speaker refuses text over 600 characters: what we send is cut at sentences or words and is never over 550."""
    def check(self, story):
        text = news_speaker.speech(story)
        self.assertLessEqual(len(text), news_speaker.MAX_SPEECH)
        self.assertLess(news_speaker.MAX_SPEECH, 600)
        return text

    def test_short_story_is_spoken_whole(self):
        self.assertEqual(self.check({'title': 'Head.', 'summary': 'One. Two.'}), 'Head. One. Two.')

    def test_empty_summary_speaks_the_headline_only(self):
        self.assertEqual(self.check({'title': 'Head', 'summary': ''}), 'Head')
        self.assertEqual(self.check({'title': 'Head'}), 'Head')
        self.assertEqual(self.check({'title': '', 'summary': ''}), '')

    def test_very_long_summary_drops_the_tail_sentences(self):
        summary = ' '.join('This is sentence number %d of the story.' % i for i in range(200))
        text = self.check({'title': 'A headline', 'summary': summary})
        self.assertTrue(text.startswith('A headline. This is sentence number 0 of the story.'))
        self.assertTrue(text.endswith('of the story.'))   # a whole sentence, not cut inside one
        self.assertNotIn('number 199', text)
        self.assertGreater(len(text), 400)

    def test_no_punctuation_is_cut_at_a_word(self):
        summary = ' '.join('word%d' % i for i in range(2000))
        text = self.check({'title': 'Head', 'summary': summary})
        self.assertTrue(text.startswith('Head. word0 word1'))
        self.assertTrue(text.split()[-1].startswith('word') and text.split()[-1] in summary.split())   # no half word at the end

    def test_one_endless_word_is_still_limited(self):
        self.check({'title': 'Head', 'summary': 'x' * 5000})
        self.check({'title': 'y' * 5000, 'summary': 'Short.'})

    def test_non_ascii_text(self):
        summary = ' '.join('Ça coûte 5 € — naïve café « été » 日本語のニュース %d.' % i for i in range(100))
        text = self.check({'title': 'Çà et là — ünïcode…', 'summary': summary})
        self.assertTrue(text.startswith('Çà et là — ünïcode…. Ça coûte'))
        self.assertTrue(text.endswith('.'))
        self.assertEqual(len(news_speaker.speech({'title': '日本' * 400, 'summary': '本' * 900})) <= 550, True)

    def test_display_cuts_at_a_sentence_with_an_ellipsis(self):
        long = ' '.join('Sentence %d here.' % i for i in range(300))
        shown = news_speaker.display(long, 200)
        self.assertLessEqual(len(shown), 200)
        self.assertTrue(shown.endswith('here…'))
        self.assertEqual(news_speaker.display('Short one.', 200), 'Short one.')
        self.assertEqual(news_speaker.display('', 200), '')
        self.assertLessEqual(len(news_speaker.display('word ' * 500, 100)), 100)
        self.assertLessEqual(len(news_speaker.display('x' * 500, 100)), 100)

    def test_the_request_text_never_goes_over_the_speaker_limit(self):
        s = news_speaker.NewsSpeaker('http://speaker.test', 'tok')
        for story in ({'title': 'T' * 900, 'summary': 'S. ' * 900}, {'title': 'T', 'summary': 'é' * 4000}):
            self.assertLess(len(s.request(story)['text']), 600)


class SpeakerTests(unittest.TestCase):
    def at(self, hour, minute=0):
        return datetime.datetime(2026, 12, 1, hour, minute).astimezone().timestamp()

    def test_quiet_hours_are_23_to_06(self):
        for hour, minute, expected in ((22, 59, False), (23, 0, True), (0, 30, True), (5, 59, True), (6, 0, False), (12, 0, False)):
            self.assertEqual(news_speaker.quiet(self.at(hour, minute)), expected, (hour, minute))

    def test_default_is_kitchen_and_chips_choose(self):
        s = news_speaker.NewsSpeaker()
        self.assertEqual(news_speaker.HOMEPODS, ('Kitchen', 'Dining', 'Snug', 'Bedroom'))
        self.assertEqual(s.chosen, 0)
        self.assertEqual(s.choose(2), 2)
        self.assertEqual(s.choose(9), 2)
        self.assertEqual(s.choose('1'), 2)

    def test_empty_options_means_dry_and_nothing_is_sent(self):
        sent = []
        s = news_speaker.NewsSpeaker('', '', opener=lambda *a, **k: sent.append(a), clock=lambda: self.at(12), background=False, log=lambda t: None)
        self.assertTrue(s.dry())
        self.assertEqual(s.read({'title': 'Head', 'summary': 'Sum'}), {'ok': True})
        self.assertEqual(sent, [])
        self.assertEqual(s.send({}), {'status': 'dry', 'reason': 'speaker_url or speaker_token not set'})

    def test_request_shape_for_ih_speaker(self):
        seen = []
        def opener(request, timeout=0):
            seen.append((request.full_url, request.get_method(), json.loads(request.data), request.get_header('Authorization')))
            return Response(b'{"status": "spoken"}')
        logs = []
        s = news_speaker.NewsSpeaker('http://speaker.test:8831/', 'tok', opener=opener, clock=lambda: self.at(12), background=False, log=logs.append)
        s.choose(3)
        self.assertEqual(s.read({'title': 'Head.', 'summary': 'The summary.'}), {'ok': True})
        url, method, body, auth = seen[0]
        self.assertEqual((url, method, auth), ('http://speaker.test:8831/speak', 'POST', 'Bearer tok'))
        self.assertEqual(body, {'text': 'Head. The summary.', 'persona': 'hearth', 'speaker': 'bedroom', 'voice': 'en_gb-jarvis-high', 'urgency': 'normal', 'skip_if_playing': True, 'filler': 'one moment', 'dry_run': False})
        self.assertEqual(logs, ['news read aloud: spoken on bedroom'])
        self.assertNotIn('Head', logs[0])   # the log never carries the story text

    def run_read(self, opener):
        logs = []
        s = news_speaker.NewsSpeaker('http://speaker.test', 'sekret-tok', opener=opener, clock=lambda: self.at(12), background=False, log=logs.append)
        s.read({'title': 'Head', 'summary': 'Sum'})
        return logs

    def test_failures_are_logged_with_the_reason_and_never_the_token(self):
        def timeout(request, timeout=0): raise TimeoutError('slow')
        self.assertEqual(self.run_read(timeout), ['news read aloud: error on kitchen (speaker call failed: TimeoutError)'])
        def refused(request, timeout=0):
            raise urllib.error.HTTPError(request.full_url, 403, 'Forbidden', {}, io.BytesIO(b'{"why": "bearer token required"}' + b'x' * 300))
        line = self.run_read(refused)[0]
        self.assertIn('error on kitchen (speaker call failed: HTTP 403) body={"why": "bearer token required"}', line)
        self.assertLessEqual(len(line.split('body=')[1]), 120)
        self.assertNotIn('sekret-tok', line)
        blocked = self.run_read(lambda r, timeout=0: Response(b'{"status": "blocked", "allowed": false, "reason": "unknown speaker", "text": "story text"}'))
        self.assertEqual(blocked, ['news read aloud: blocked on kitchen (unknown speaker)'])

    def test_an_answer_without_a_status_is_judged_by_allowed_and_error(self):
        ok = self.run_read(lambda r, timeout=0: Response(b'{"allowed": true}'))
        self.assertEqual(ok, ['news read aloud: spoken on kitchen'])
        bad = self.run_read(lambda r, timeout=0: Response(b'{"allowed": false, "reason": "quiet hours"}'))
        self.assertEqual(bad, ['news read aloud: error on kitchen (quiet hours)'])
        self.assertEqual(self.run_read(lambda r, timeout=0: Response(b'[1]')), ['news read aloud: error on kitchen (bad answer)'])

    def test_quiet_hours_stay_silent(self):
        sent = []
        s = news_speaker.NewsSpeaker('http://speaker.test', 'tok', opener=lambda *a, **k: sent.append(a), clock=lambda: self.at(23, 30), background=False)
        self.assertEqual(s.read({'title': 'Head', 'summary': 'Sum'}), {'ok': False, 'why': 'quiet hours'})
        self.assertEqual(sent, [])

    def test_empty_story_and_failures(self):
        s = news_speaker.NewsSpeaker('http://speaker.test', 'tok', opener=lambda *a, **k: (_ for _ in ()).throw(OSError('x')), clock=lambda: self.at(12), background=False, log=lambda t: None)
        self.assertEqual(s.read({'title': '', 'summary': ''}), {'ok': False, 'why': 'nothing to read'})
        self.assertEqual(s.read(None), {'ok': False, 'why': 'nothing to read'})
        self.assertEqual(s.read({'title': 'Head'}), {'ok': True})   # the failure is only logged
        self.assertEqual(s.send({})['status'], 'error')


@needs_jinja
class TemplateTests(unittest.TestCase):
    def setUp(self):
        import screens_html
        self.S = screens_html

    def body(self, page): return page.split('</style>')[1]

    def test_list_page_shows_five_stories_with_unseen_dot_and_paging(self):
        page = self.body(self.S.news_list({'stories': STORIES, 'page': 0}))
        for text in ('News', 'Headline 0 &lt;b&gt;', 'Headline 4', '1/2', '‹ PREV', 'NEXT ›', 'BACK'):
            self.assertIn(text, page)
        self.assertNotIn('Headline 5', page)
        self.assertEqual(page.count('news-dot2'), 1)   # only story 0 is unseen
        self.assertIn('Headline 6', self.body(self.S.news_list({'stories': STORIES, 'page': 1})))
        self.assertIn('Headline 6', self.body(self.S.news_list({'stories': STORIES, 'page': 99})))   # clamped
        one = self.body(self.S.news_list({'stories': STORIES[:2]}))
        self.assertIn('nav-full', one); self.assertNotIn('NEXT', one)

    def test_page_count_maths(self):
        self.assertEqual(news_speaker.NEWS_PER_PAGE, 5)
        self.assertEqual([news_speaker.news_pages(n) for n in (0, 1, 2, 5, 6, 10, 11, 12)], [1, 1, 1, 1, 2, 2, 3, 3])
        many = [dict(STORIES[0], id=i, title='H%d' % i) for i in range(12)]
        for n, pages in ((1, 1), (2, 1), (5, 1), (6, 2), (12, 3)):
            top = self.body(self.S.news_list({'stories': many[:n], 'page': 0}))
            self.assertEqual(top.count('class="a news-row'), min(n, 5))
            self.assertEqual('NEXT' in top, pages > 1)
        last = self.body(self.S.news_list({'stories': many, 'page': 2}))
        self.assertEqual(last.count('class="a news-row'), 2)
        self.assertIn('No news yet', self.body(self.S.news_list({'stories': []})))
        self.assertIn('News unavailable', self.body(self.S.news_list(None)))

    def test_story_page_has_picture_small_glyph_and_speaker_name(self):
        page = self.body(self.S.news_story({'story': STORIES[0], 'image': PNG, 'index': 0, 'count': 7, 'speaker': 2}))
        for text in ('Headline 0 &lt;b&gt;', 'Summary 0', 'Snug', '1/7', 'data:image/png;base64,', 'st-glyph', '‹ PREV', 'NEXT ›'):
            self.assertIn(text, page)
        for gone in ('READ ALOUD', 'chip', 'Kitchen', 'Bedroom'):
            self.assertNotIn(gone, page)
        plain = self.body(self.S.news_story({'story': STORIES[1], 'image': None, 'index': 0, 'count': 1, 'speaker': 0}))
        self.assertNotIn('<img', plain); self.assertIn('nav-full', plain); self.assertIn('Kitchen', plain)
        self.assertNotIn('<img', self.body(self.S.news_story({'story': STORIES[0], 'image': b'not a png'})))
        self.assertIn('Story unavailable', self.body(self.S.news_story(None)))

    def test_a_long_summary_is_paged_not_cut(self):
        long = ' '.join('Sentence number %d is here.' % i for i in range(120))
        first = self.body(self.S.news_story({'story': {'title': 'T', 'summary': long, 'id': 1}, 'image': PNG}))
        self.assertIn('Sentence number 0 is here.', first)
        self.assertIn('page 1/', first)
        self.assertNotIn('Sentence number 119', first)
        last = self.body(self.S.news_story({'story': {'title': 'T', 'summary': long, 'id': 1}, 'image': PNG, 'apage': 99}))   # clamped to the last page
        self.assertIn('Sentence number 119 is here.', last)

    def test_menu_gets_a_news_row_only_when_asked(self):
        self.assertNotIn('NEWS', self.body(self.S.menu(None)))
        menu = self.body(self.S.menu({'news': True}))
        self.assertLess(menu.index('BIRTHDAYS'), menu.index('NEWS')); self.assertLess(menu.index('NEWS'), menu.index('BACK'))
        self.assertEqual(menu.count('class="a menu-row"'), 8)

    def test_main_screen_pill_and_dot(self):
        import kindle_html
        base = {'device': {'charging': True, 'fresh': True, 'battery': 80}, 'panels': [], 'tasks': [], 'cooking': {'running': False}, 'weather': None}
        for news, pill, dot in (({'unseen': 2}, True, True), ({'unseen': 0}, True, False), (None, False, False)):
            page = self.body(kindle_html.page(dict(base, news=news), None, now=12 * 3600))
            self.assertEqual(('btn-news' in page, 'news-dot' in page), (pill, dot), news)
        battery = dict(base, news={'unseen': 2}, device={'charging': False})
        self.assertNotIn('btn-news', self.body(kindle_html.page(battery, None, now=12 * 3600)))   # no controls on battery

    def test_css_positions_match_the_touch_zones(self):
        for rule in ('.news-row{left:48px;width:976px;height:236px;top:calc(124px + var(--i) * 236px)', '.nav{border:3px solid #000;border-radius:32px;background:#fff;font-size:28px;font-weight:700;text-align:center;line-height:58px;top:1368px;height:64px', '.nav-left{left:48px;width:220px}.nav-mid{left:292px;width:488px}.nav-right{left:804px;width:220px}', '.st-glyph{left:890px;top:36px}',
                     '.st-flow{left:48px;top:100px;width:976px;height:1190px', '.btn-news{left:560px;top:884px;width:149.5px}'):
            self.assertIn(rule, CSS)


class FakeHtml:
    def __init__(self, value=PNG): self.value, self.calls = value, []
    def screen(self, name, payload, alerts=None, now=None):
        self.calls.append((name, payload))
        return self.value
    def png(self, data, alerts=None, now=None):
        self.calls.append(('main', None))
        return self.value


class FakeActions:
    def describe(self, *a, **k): return None


class FakeNews:
    def __init__(self, stories=STORIES, unseen=1):
        self.rows, self.seen = list(stories), []
    def enabled(self): return True
    def stories(self): return self.rows
    def image(self, story_id): return PNG
    def story_text(self, story_id): return [r['summary'] for r in self.rows if r['id'] == story_id]
    def mark_seen(self, ids): self.seen.append(ids); return True


class SurfaceTests(unittest.TestCase):
    def make(self, html=None, news=None, speaker=None, charging=True, data=None):
        self.data = data if data is not None else {'device': {'charging': charging}, 'panels': [], 'tasks': [], 'cooking': {'running': False}, 'news': {'unseen': 1}}
        s = device_surface.DeviceSurface(lambda: self.data, lambda: {'configured': True, 'complete': True, 'alerts': []}, lambda page: None, None, FakeActions(), lambda v: PNG, None, lambda: {},
                                         clock=lambda: 1000, html=html if html is not None else FakeHtml(), news=news, speaker=speaker)
        s.charging = lambda: charging
        return s

    def boxes(self, zones): return {tuple(z['box']): z['action'] for z in zones}

    def test_main_screen_news_pill_zone(self):
        _, zones = self.make(news=FakeNews()).build('main', 0, 'asap')
        self.assertEqual(self.boxes(zones)[(560, 884, 710, 924)], {'kind': 'navigate', 'screen': 'news', 'page': 0, 'eat': 'asap'})
        for kwargs in ({'news': None}, {'charging': False}, {'html': False}):
            if kwargs.get('html') is False:
                s = self.make(news=FakeNews()); s.html = None
            else:
                s = self.make(**dict({'news': FakeNews()}, **kwargs))
            self.assertNotIn((560, 884, 710, 924), self.boxes(s.build('main', 0, 'asap')[1]), kwargs)
        s = self.make(news=FakeNews(), data={'device': {'charging': True}, 'panels': [], 'tasks': [], 'cooking': {'running': False}})   # the add-on gave no count: no pill
        self.assertNotIn((560, 884, 710, 924), self.boxes(s.build('main', 0, 'asap')[1]))

    def test_menu_news_row_moves_back_down_only_when_drawn(self):
        html = FakeHtml()
        _, zones = self.make(html, FakeNews()).build('menu', 0, 'asap')
        b = self.boxes(zones)
        self.assertEqual(b[(140, 1140, 932, 1256)]['screen'], 'news')
        self.assertEqual(b[(140, 1280, 932, 1396)]['screen'], 'main')
        self.assertEqual(html.calls[0], ('menu', {'news': True}))
        _, zones = self.make(None, None).build('menu', 0, 'asap')   # no news client: the old menu
        self.assertEqual(self.boxes(zones)[(140, 1140, 932, 1256)]['screen'], 'main')
        self.assertNotIn((140, 1280, 932, 1396), self.boxes(zones))
        s = self.make(FakeHtml(None), FakeNews())   # Chromium failed: the SVG menu has no NEWS row, so BACK stays where it was
        _, zones = s.build('menu', 0, 'asap')
        self.assertEqual(self.boxes(zones)[(140, 1140, 932, 1256)]['screen'], 'main')

    def test_list_zones_pick_open_page_and_back(self):
        news = FakeNews()
        s = self.make(news=news)
        _, zones = s.build('news', 0, 'asap')
        b = self.boxes(zones)
        self.assertEqual([b[(48, 124 + i * 236, 1024, 360 + i * 236)] for i in range(5)], [{'kind': 'news_open', 'id': 10 + i, 'page': i * 10} for i in range(5)])
        self.assertEqual(b[(804, 1328, 1024, 1432)], {'kind': 'navigate', 'screen': 'news', 'page': 1, 'eat': 'asap'})
        self.assertEqual(b[(48, 1328, 268, 1432)]['page'], 1)   # PREV wraps to the last page
        self.assertEqual(b[(292, 1328, 780, 1432)]['screen'], 'main')
        _, zones = s.build('news', 1, 'asap')
        self.assertEqual(self.boxes(zones)[(48, 124, 1024, 360)], {'kind': 'news_open', 'id': 15, 'page': 50})
        _, zones = self.make(news=FakeNews(STORIES[:2])).build('news', 0, 'asap')
        self.assertEqual(self.boxes(zones)[(48, 1328, 1024, 1432)]['screen'], 'main')
        _, zones = self.make(news=news, charging=False).build('news', 0, 'asap')
        self.assertEqual(zones, [])   # nothing to tap on battery

    def test_pick_marks_the_story_seen_and_opens_it(self):
        news = FakeNews(); s = self.make(news=news)
        _, zones = s.build('news', 0, 'asap')
        pick = self.boxes(zones)[(48, 360, 1024, 596)]
        self.assertEqual(s.dispatch(pick), {'ok': True, 'navigate': {'screen': 'story', 'page': 10, 'eat': 'asap'}})
        self.assertEqual(news.seen, [[11]])
        s.charging = lambda: False
        self.assertEqual(s.dispatch(pick), {'ok': False})
        self.assertEqual(news.seen, [[11]])

    def test_story_zones_and_actions(self):
        news = FakeNews(); speaker = news_speaker.NewsSpeaker('http://speaker.test', 'tok', clock=lambda: datetime.datetime(2026, 12, 1, 12).timestamp(), background=False, log=lambda t: None, opener=lambda *a, **k: Response(b'{"status":"spoken"}'))
        s = self.make(news=news, speaker=speaker)
        _, zones = s.build('story', 10, 'asap')
        b = self.boxes(zones)
        read = b[(860, 0, 970, 120)]
        self.assertEqual((read['kind'], read['title'], read['speaker']), ('news_read', 'Headline 1 <b>', 0))
        self.assertEqual(b[(650, 0, 860, 120)], {'kind': 'news_cycle', 'page': 10})
        for box in b:   # every zone is big enough to hit on e-ink
            self.assertGreaterEqual(box[2] - box[0], 110); self.assertGreaterEqual(box[3] - box[1], 104)
        self.assertEqual(b[(48, 1328, 268, 1432)], {'kind': 'news_open', 'id': 10, 'page': 0})
        self.assertEqual(b[(804, 1328, 1024, 1432)], {'kind': 'news_open', 'id': 12, 'page': 20})
        self.assertEqual(b[(292, 1328, 780, 1432)], {'kind': 'navigate', 'screen': 'news', 'page': 0, 'eat': 'asap'})
        _, zones = s.build('story', 50, 'asap')
        self.assertEqual(self.boxes(zones)[(292, 1328, 780, 1432)]['page'], 1)   # BACK returns to the list page that holds the story
        _, zones = s.build('story', 60, 'asap')
        self.assertEqual(self.boxes(zones)[(804, 1328, 1024, 1432)]['page'], 0)   # NEXT wraps
        # the name label cycles Kitchen > Dining > Snug > Bedroom > Kitchen and redraws the same story
        names = []
        for _ in range(5):
            self.assertEqual(s.dispatch(b[(650, 0, 860, 120)]), {'ok': True, 'navigate': {'screen': 'story', 'page': 10, 'eat': 'asap'}})
            names.append(news_speaker.HOMEPODS[speaker.chosen])
        self.assertEqual(names, ['Dining', 'Snug', 'Bedroom', 'Kitchen', 'Dining'])
        html = s.html; s.build('story', 10, 'asap')
        self.assertEqual(html.calls[-1][1]['speaker'], 1)
        self.assertEqual(html.calls[-1][1]['count'], 7)
        self.assertTrue(s.dispatch(b[(804, 1328, 1024, 1432)])['ok']); self.assertEqual(news.seen, [[12]])

    def test_read_aloud_speaks_only_on_a_tap(self):
        sent = []
        def opener(request, timeout=0):
            if request.full_url.endswith('/speak'): sent.append(json.loads(request.data))   # (/prepare is silent and has its own tests)
            return Response(b'{"status":"spoken"}')
        speaker = news_speaker.NewsSpeaker('http://speaker.test', 'tok', clock=lambda: datetime.datetime(2026, 12, 1, 12).timestamp(), background=False, log=lambda t: None, opener=opener)
        s = self.make(news=FakeNews(), speaker=speaker)
        _, zones = s.build('story', 0, 'asap')
        s.build('news', 0, 'asap'); s.build('main', 0, 'asap'); s.build('menu', 0, 'asap')
        self.assertEqual(sent, [])   # drawing a screen never speaks
        read = self.boxes(zones)[(860, 0, 970, 120)]
        self.assertEqual(s.dispatch(read)['navigate'], {'screen': 'story', 'page': 0, 'eat': 'asap'})   # the same story is redrawn, never the main screen
        self.assertEqual((len(sent), sent[0]['speaker'], sent[0]['text'], sent[0]['dry_run']), (1, 'kitchen', 'Headline 0 <b>. Summary 0', False))
        speaker.clock = lambda: datetime.datetime(2026, 12, 1, 23, 15).timestamp()
        quiet = s.dispatch(read)
        self.assertEqual((quiet['ok'], quiet['navigate']['screen'], quiet['read']), (True, 'story', {'ok': False, 'why': 'quiet hours'}))
        self.assertEqual(len(sent), 1)
        s.charging = lambda: False
        self.assertEqual(s.dispatch(read), {'ok': False})

    def test_fall_back_to_the_main_screen_when_there_is_nothing_to_show(self):
        for kwargs in ({'news': FakeNews([])}, {'news': None}, {'news': FakeNews(), 'html': FakeHtml(None)}):
            image, zones = self.make(**kwargs).build('story', 0, 'asap')
            self.assertEqual(image, PNG)
            self.assertFalse(any(a.get('kind', '').startswith('news') for a in self.boxes(zones).values()), kwargs)

    def test_story_without_a_speaker_has_no_read_or_chip_zones(self):
        _, zones = self.make(news=FakeNews(), speaker=None).build('story', 0, 'asap')
        self.assertFalse(any(a.get('kind') in ('news_read', 'news_cycle') for a in self.boxes(zones).values()))

    def test_device_transport_accepts_the_new_screens(self):
        import device_http
        src = pathlib.Path(device_http.__file__).read_text()
        self.assertIn("'news', 'story'", src)
        script = (pathlib.Path(__file__).resolve().parents[1] / 'device' / 'ih-device.sh').read_text()
        self.assertEqual(script.count('news|story'), 2)


if __name__ == '__main__': unittest.main()
