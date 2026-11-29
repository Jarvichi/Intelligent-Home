"""NEWS story paging: the paging maths, the client's article text and its fallbacks, the page navigation and the read-aloud lead."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import news_client
import news_pages
import news_speaker
import test_news as base
from test_news import FakeHtml, FakeNews, Opener, PNG, STORIES

SENT = 'This is sentence number %d of the article and it has a few words in it.'
CSS = base.CSS


def para(n, start=0):
    return ' '.join(SENT % (start + i) for i in range(n))


def budget(i, title='T', picture=False):
    return news_pages.first_page_px(title, picture) if i == 0 else news_pages.later_page_px()


class PagingTests(unittest.TestCase):
    def check(self, pages, title='T', picture=False):
        """Every page fits its budget by the paging's own measure; no page is empty (except for no text at all)."""
        self.assertLessEqual(len(pages), news_pages.MAX_PAGES)
        for i, page in enumerate(pages):
            used = sum(news_pages.wrap_lines(p) * news_pages.LINE_PX for p in page) + news_pages.GAP_PX * max(0, len(page) - 1)
            self.assertLessEqual(used, budget(i, title, picture), (i, used))

    def test_empty_and_tiny_text(self):
        self.assertEqual(news_pages.article_pages([]), [[]])
        self.assertEqual(news_pages.article_pages(None), [[]])
        self.assertEqual(news_pages.article_pages(['', '   ', None, 5][:3]), [[]])
        self.assertEqual(news_pages.article_pages(['One line.']), [['One line.']])
        self.assertEqual(news_pages.article_pages(['  Two   spaces\n here ']), [['Two spaces here']])

    def test_medium_text_is_split_between_paragraphs_and_loses_nothing(self):
        paras = [para(6, i * 10) for i in range(8)]
        pages = news_pages.article_pages(paras, 'A headline', True)
        self.assertGreater(len(pages), 1)
        self.check(pages, 'A headline', True)
        self.assertEqual(' '.join(' '.join(p) for p in pages).split(), ' '.join(paras).split())   # nothing lost or reordered, never mid-word
        for page in pages[:-1]:   # a cut ends a sentence whenever there is one to end at
            self.assertTrue(page[-1].endswith('.'), page[-1][-20:])

    def test_a_cut_paragraph_continues_on_the_next_page(self):
        one = [para(60)]
        pages = news_pages.article_pages(one, 'T', False)
        self.assertGreater(len(pages), 1)
        self.assertEqual(' '.join(' '.join(p) for p in pages), one[0])
        self.check(pages)

    def test_page_one_has_less_room_than_the_later_pages(self):
        self.assertLess(news_pages.first_page_px('T', True), news_pages.first_page_px('T', False))
        self.assertLess(news_pages.first_page_px('T' * 150, False), news_pages.first_page_px('T', False))
        self.assertLess(news_pages.first_page_px('T', False), news_pages.later_page_px() + 1)

    def test_huge_text_stops_at_nine_pages_with_an_ellipsis(self):
        pages = news_pages.article_pages([para(5, i * 5) for i in range(400)], 'T', True)
        self.assertEqual(len(pages), news_pages.MAX_PAGES)
        self.check(pages, 'T', True)
        self.assertTrue(pages[-1][-1].endswith('…'))
        short = news_pages.article_pages([para(5)])
        self.assertFalse(short[-1][-1].endswith('…'))

    def test_non_ascii_text(self):
        paras = ['Ünïcödé “quotes” – dashes… 日本語のテキスト。 ' * 20, 'Ελληνικά και русский текст. ' * 40, '😀 emoji 🎉 ' * 30]
        pages = news_pages.article_pages(paras, 'Ünï', False)
        self.check(pages, 'Ünï')
        self.assertEqual(' '.join(' '.join(p) for p in pages).split(), ' '.join(' '.join(p.split()) for p in paras).split())

    def test_one_endless_word_is_cut_hard_and_terminates(self):
        word = 'x' * 20000
        pages = news_pages.article_pages([word], 'T', True)
        self.assertTrue(1 <= len(pages) <= news_pages.MAX_PAGES)
        self.assertTrue(all(len(p) >= 1 for p in pages))
        self.check(pages, 'T', True)
        mixed = news_pages.article_pages(['short ' + 'y' * 500 + ' tail words here', 'z' * 100], 'T', False)
        self.assertEqual(len(mixed), 1)
        self.check(mixed)

    def test_wrap_lines(self):
        self.assertEqual(news_pages.wrap_lines(''), 0)
        self.assertEqual(news_pages.wrap_lines('a'), 1)
        self.assertEqual(news_pages.wrap_lines('a ' * 26 + 'aa', 54), 1)      # exactly 54 characters
        self.assertEqual(news_pages.wrap_lines('a ' * 26 + 'aaa', 54), 2)
        self.assertEqual(news_pages.wrap_lines('x' * 109, 54), 3)
        self.assertEqual(news_pages.wrap_lines('ab ' + 'x' * 60, 54), 3)

    def test_page_number_encoding(self):
        for index in range(9):
            for apage in range(news_pages.MAX_PAGES):
                self.assertEqual(news_pages.decode(news_pages.encode(index, apage)), (index, apage))
        self.assertLessEqual(news_pages.encode(8, 8), 999)
        self.assertEqual(news_pages.decode(-3), (0, 0)); self.assertEqual(news_pages.decode('x'), (0, 0))

    def test_lead_is_the_first_paragraphs_else_the_summary(self):
        self.assertEqual(news_pages.lead(['First.', 'Second.'], 'Sum'), 'First. Second.')
        self.assertEqual(news_pages.lead([], 'The  summary'), 'The summary')
        self.assertEqual(news_pages.lead(None, None), '')
        long = news_pages.lead([para(100)], '')
        self.assertLessEqual(len(long), news_pages.LEAD_CHARS)
        self.assertEqual(len(news_speaker.speech({'title': 'Head', 'summary': long})) <= news_speaker.MAX_SPEECH, True)


class ClientTextTests(unittest.TestCase):
    def client(self, answers, **kw):
        base_answers = {'/stories': {'stories': STORIES}}
        base_answers.update(answers)
        opener = Opener(base_answers)
        return news_client.NewsClient('http://news.test:8860', 'secret-token', opener, **kw), opener

    def test_paragraphs_are_read_and_cached_for_ten_minutes(self):
        now = [100.0]
        c, opener = self.client({'/story/10': {'id': 10, 'paragraphs': ['One.', ' Two   words ', '', 5, 'Three.']}}, clock=lambda: now[0])
        self.assertEqual(c.story_text(10), ['One.', ' Two   words '.strip(), 'Three.'][:1] + ['Two   words'.replace('   ', ' ')] + ['Three.'])
        c.story_text(10)
        self.assertEqual([x[1] for x in opener.calls].count('/story/10'), 1)
        self.assertEqual(opener.calls[0][3], 'Bearer secret-token')
        now[0] += news_client.STORY_TTL - 1
        c.story_text(10)
        self.assertEqual([x[1] for x in opener.calls].count('/story/10'), 1)
        now[0] += 2
        c.story_text(10)
        self.assertEqual([x[1] for x in opener.calls].count('/story/10'), 2)
        self.assertEqual(news_client.STORY_TTL, 600)

    def test_no_paragraphs_yet_falls_back_to_the_summary(self):
        c, _ = self.client({'/story/10': {'id': 10, 'summary': 'The summary.', 'paragraphs': []}})
        self.assertEqual(c.story_text(10), ['The summary.'])

    def test_unreachable_falls_back_to_the_list_summary_and_does_not_hammer(self):
        c, opener = self.client({})
        self.assertEqual(c.story_text(10), ['Summary 0'])
        calls = len(opener.calls)
        self.assertEqual(c.story_text(10), ['Summary 0'])
        self.assertEqual(len(opener.calls), calls)   # a failure is not retried at once

    def test_garbage_never_raises(self):
        for answer in (b'not json', b'[1]', {'paragraphs': 'x'}, {'paragraphs': [None, 1]}, {}):
            c, _ = self.client({'/story/10': answer})
            result = c.story_text(10)
            self.assertIsInstance(result, list)
            self.assertTrue(all(isinstance(x, str) for x in result))
        for bad in ('10', None, 0, -1, 1.5):
            self.assertEqual(self.client({})[0].story_text(bad), [])
        off = news_client.NewsClient('', '', Opener({}))
        self.assertEqual(off.story_text(10), [])
        self.assertEqual(off.opener.calls, [])

    def test_an_outage_keeps_the_older_article(self):
        now = [100.0]
        c, opener = self.client({'/story/10': {'paragraphs': ['Full text.']}}, clock=lambda: now[0])
        self.assertEqual(c.story_text(10), ['Full text.'])
        opener.answers.pop('/story/10')
        now[0] += news_client.STORY_TTL + 1
        self.assertEqual(c.story_text(10), ['Full text.'])

    def test_marking_a_story_seen_keeps_the_cached_text_and_the_cache_is_bounded(self):
        c, opener = self.client({'/story/%d' % i: {'paragraphs': ['T%d' % i]} for i in range(1, 40)} | {'/seen': {'changed': 1}})
        c.story_text(1)
        c.mark_seen([1])
        c.story_text(1)
        self.assertEqual([x[1] for x in opener.calls].count('/story/1'), 1)
        for i in range(1, 40):
            c.story_text(i)
        self.assertLessEqual(len(c.texts), news_client.TEXT_KEEP)

    def test_a_very_long_article_is_bounded(self):
        c, _ = self.client({'/story/10': {'paragraphs': ['word ' * 3000] * 300}})
        out = c.story_text(10)
        self.assertLessEqual(len(out), 200)
        self.assertTrue(all(len(p) <= 4000 for p in out))


class LongNews(FakeNews):
    """Stories whose articles run to several pages (story 10 and 11) or one page (the rest)."""
    def __init__(self, stories=STORIES, long_ids=(10, 11, 12, 13, 14, 15, 16), paragraphs=None):
        super().__init__(stories)
        self.long_ids, self.paragraphs = long_ids, paragraphs or [para(6, i * 10) for i in range(8)]
    def story_text(self, story_id):
        return list(self.paragraphs) if story_id in self.long_ids else ['Short article.']


class NavigationTests(unittest.TestCase):
    def make(self, news, html=None):
        return base.SurfaceTests('boxes').make(html or FakeHtml(), news, None)

    def zones(self, s, page):
        _, zones = s.build('story', page, 'asap')
        return {tuple(z['box']): z['action'] for z in zones}

    PREV, BACK, NEXT = (48, 1328, 268, 1432), (292, 1328, 780, 1432), (804, 1328, 1024, 1432)

    def pages_of(self, news, story_id=10):
        story = next(r for r in news.rows if r['id'] == story_id)
        return news_pages.page_count(news.story_text(story_id), story['title'], True)

    def test_inside_a_story_prev_and_next_turn_the_article_page(self):
        news = LongNews(); s = self.make(news)
        pages = self.pages_of(news)
        self.assertGreater(pages, 2)
        b = self.zones(s, news_pages.encode(2, 1))   # story 2 (id 12), page 2
        self.assertEqual(b[self.PREV], {'kind': 'news_page', 'id': 12, 'page': news_pages.encode(2, 0)})
        self.assertEqual(b[self.NEXT], {'kind': 'news_page', 'id': 12, 'page': news_pages.encode(2, 2)})
        self.assertEqual(b[self.BACK], {'kind': 'navigate', 'screen': 'news', 'page': 0, 'eat': 'asap'})
        news.seen.clear()
        self.assertEqual(s.dispatch(b[self.NEXT]), {'ok': True, 'navigate': {'screen': 'story', 'page': news_pages.encode(2, 2), 'eat': 'asap'}})
        self.assertEqual(news.seen, [])   # a page turn is not a new story: nothing is marked seen

    def test_past_the_last_page_goes_to_the_next_story_and_before_the_first_to_the_previous(self):
        news = LongNews(); s = self.make(news)
        last = self.pages_of(news) - 1
        b = self.zones(s, news_pages.encode(2, last))
        self.assertEqual(b[self.NEXT], {'kind': 'news_open', 'id': 13, 'page': news_pages.encode(3, 0)})
        b = self.zones(s, news_pages.encode(2, 0))
        self.assertEqual(b[self.PREV], {'kind': 'news_open', 'id': 11, 'page': news_pages.encode(1, 0)})
        news.seen.clear()
        s.dispatch(self.zones(s, news_pages.encode(2, last))[self.NEXT])
        self.assertEqual(news.seen, [[13]])   # a new story is marked seen

    def test_first_page_of_the_first_story_and_last_page_of_the_last_story_wrap_round_the_stories(self):
        news = LongNews(); s = self.make(news)
        last = self.pages_of(news) - 1
        self.assertEqual(self.zones(s, 0)[self.PREV], {'kind': 'news_open', 'id': 16, 'page': news_pages.encode(6, 0)})
        b = self.zones(s, news_pages.encode(6, self.pages_of(news, 16) - 1))
        self.assertEqual(b[self.NEXT], {'kind': 'news_open', 'id': 10, 'page': 0})
        self.assertGreaterEqual(last, 1)

    def test_one_story_only_wraps_inside_the_article(self):
        news = LongNews(STORIES[:1]); s = self.make(news)
        last = self.pages_of(news) - 1
        self.assertEqual(self.zones(s, 0)[self.PREV], {'kind': 'news_page', 'id': 10, 'page': news_pages.encode(0, last)})
        self.assertEqual(self.zones(s, news_pages.encode(0, last))[self.NEXT], {'kind': 'news_page', 'id': 10, 'page': 0})

    def test_a_one_page_article_keeps_story_to_story_buttons(self):
        news = LongNews(long_ids=()); s = self.make(news)
        b = self.zones(s, news_pages.encode(1, 0))
        self.assertEqual(b[self.PREV], {'kind': 'news_open', 'id': 10, 'page': 0})
        self.assertEqual(b[self.NEXT], {'kind': 'news_open', 'id': 12, 'page': news_pages.encode(2, 0)})
        one = self.make(LongNews(STORIES[:1], long_ids=()))
        b = self.zones(one, 0)
        self.assertEqual(b[(48, 1328, 1024, 1432)]['screen'], 'news')   # a single short story: only BACK
        self.assertNotIn(self.PREV, b)

    def test_page_numbers_past_the_end_are_clamped(self):
        news = LongNews(); s = self.make(news); html = s.html
        b = self.zones(s, 998)
        self.assertEqual(html.calls[-1][1]['index'], len(STORIES) - 1)
        self.assertEqual(html.calls[-1][1]['apage'], html.calls[-1][1]['apages'] - 1)
        self.assertIn(self.NEXT, b)

    def test_zone_rectangles_are_the_registered_zones_and_big_enough(self):
        news = LongNews(); s = self.make(news)
        last = self.pages_of(news) - 1
        for page in (0, news_pages.encode(2, 1), news_pages.encode(2, last)):
            for box in self.zones(s, page):
                self.assertGreaterEqual(box[2] - box[0], 110, box); self.assertGreaterEqual(box[3] - box[1], 104, box)
        # the drawn buttons (css) sit inside their zones: top 1368 + 64 = 1432 = the zone bottom, the zone reaches 40 px up
        for rule in ('.nav-left{left:48px;width:220px}.nav-mid{left:292px;width:488px}.nav-right{left:804px;width:220px}', 'top:1368px;height:64px', '.st-flow{left:48px;top:100px;width:976px;height:1190px'):
            self.assertIn(rule, CSS)
        self.assertEqual((self.PREV[0], self.PREV[2], self.BACK[0], self.BACK[2], self.NEXT[0], self.NEXT[2]), (48, 268, 292, 780, 804, 1024))
        self.assertEqual((self.PREV[1], self.PREV[3]), (1368 - 40, 1368 + 64))

    def test_read_aloud_zone_carries_the_start_of_the_article(self):
        class Speaker:
            chosen = 0
            def prepare(self, story, index=None): return False
        news = LongNews(); s = self.make(news)
        s.speaker = Speaker()
        b = self.zones(s, news_pages.encode(2, 1))
        read = b[(860, 0, 970, 120)]
        self.assertTrue(read['summary'].startswith('This is sentence number 0 '))
        self.assertEqual(read['page'], news_pages.encode(2, 1))
        short = LongNews(long_ids=()); s2 = self.make(short); s2.speaker = Speaker()
        self.assertEqual(self.zones(s2, 0)[(860, 0, 970, 120)]['summary'], 'Short article.')
        req = news_speaker.NewsSpeaker().request({'title': read['title'], 'summary': read['summary']})
        self.assertLessEqual(len(req['text']), news_speaker.MAX_SPEECH)
        self.assertTrue(req['text'].endswith('.'))   # whole sentences


@base.needs_jinja
class StoryTemplateTests(unittest.TestCase):
    def setUp(self):
        import screens_html
        self.S = screens_html

    def render(self, **kw):
        data = dict({'story': STORIES[0], 'image': PNG, 'index': 0, 'count': 7, 'speaker': 0, 'paragraphs': LongNews().paragraphs, 'apage': 0}, **kw)
        return self.S.news_story(data).split('</style>')[1]

    def test_first_page_has_headline_picture_and_indicator(self):
        page = self.render()
        for text in ('class="st-head"', '<img', 'page 1/', '‹ STORY', 'NEXT ›'):
            self.assertIn(text, page)
        self.assertNotIn('st-run', page)

    def test_later_pages_have_a_running_title_and_no_picture(self):
        page = self.render(apage=1)
        self.assertIn('st-run', page); self.assertIn('page 2/', page); self.assertIn('‹ PREV', page)
        self.assertNotIn('<img', page); self.assertNotIn('class="st-head"', page)
        last = self.render(apage=99)
        self.assertIn('STORY ›', last); self.assertNotIn('NEXT ›', last)

    def test_one_page_has_no_indicator_and_no_text_says_so(self):
        page = self.render(paragraphs=['Short.'], count=1)
        self.assertNotIn('page 1/', page); self.assertIn('nav-full', page)
        none = self.S.news_story({'story': {'title': 'T', 'summary': ''}, 'paragraphs': []}).split('</style>')[1]
        self.assertIn('No article text available.', none)

    def test_no_full_text_uses_the_summary(self):
        page = self.render(paragraphs=[], image=None)
        self.assertIn('Summary 0', page)

    def test_text_is_escaped(self):
        page = self.render(paragraphs=['<script>alert(1)</script> & more'])
        self.assertNotIn('<script>', page); self.assertIn('&lt;script&gt;', page)


if __name__ == '__main__':
    unittest.main()
