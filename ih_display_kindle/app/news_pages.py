"""Paging of a NEWS article for the Kindle story page.

The text area has a fixed height, so the article is cut into pages by a simple measure instead of by asking the browser: every paragraph is
wrapped with a characters-per-line budget (TEXT_CPL) and costs LINE_PX pixels per line plus GAP_PX between paragraphs. Page 1 has less room (the
headline and the picture), later pages have a one-line running title instead. A cut falls between paragraphs, else after a sentence, else
between words; only a single word longer than a whole line is ever cut inside the word. At most MAX_PAGES pages are made (the rest is dropped
with an ellipsis). A story page number on the device is index * 10 + article page (story 0..9, article page 0..8).
"""
import math
import re
import news_speaker

AREA_PX = 1182          # height of the text flow area on the story page (top 100 to 1290, less a small safety margin)
LINE_PX = 48            # text line height (34 px type)
GAP_PX = 12             # space between paragraphs
TEXT_CPL = 54           # characters per line the paging assumes (34 px Roboto over 976 px fits 55 to 65; a little on the safe side)
HEAD_CPL = 34           # same for the 44 px bold headline
HEAD_LINE_PX = 52
HEAD_MAX_LINES = 3
HEAD_PAD_PX = 16
PICTURE_PX = 260        # the smaller story picture (360 x 240) and the space under it
RUNNING_PX = 52         # the one-line running title on pages 2 and later
MAX_PAGES = 9
MAX_CHARS = 30000
MAX_PARAGRAPHS = 200
LEAD_CHARS = 1200       # how much of the article's start is handed to read aloud (which then keeps whole sentences up to 550)
SENTENCE_END = re.compile(r'[.!?…]["”’)]*$')


def encode(index, apage=0):
    return max(0, index) * 10 + max(0, apage)


def decode(page):
    page = page if type(page) is int and page >= 0 else 0
    return page // 10, page % 10


def clean(paragraphs):
    """-> list of non-empty single-spaced paragraph strings (bounded). Anything that is not text is dropped."""
    out, total = [], 0
    for item in paragraphs if isinstance(paragraphs, (list, tuple)) else []:
        text = ' '.join(str(item or '').split())
        if not text:
            continue
        text = text[:MAX_CHARS - total]
        out.append(text)
        total += len(text)
        if total >= MAX_CHARS or len(out) >= MAX_PARAGRAPHS:
            break
    return out


def wrap_lines(text, cpl=TEXT_CPL):
    """Lines `text` takes when wrapped at `cpl` characters (greedy; a word longer than a line breaks over several)."""
    lines, cur = 0, 0
    for word in text.split():
        n = len(word)
        if n > cpl:
            if cur or not lines:
                lines += 1
            lines += math.ceil(n / cpl) - 1
            cur = n - (math.ceil(n / cpl) - 1) * cpl
            continue
        if not lines:
            lines, cur = 1, n
        elif cur + 1 + n <= cpl:
            cur += 1 + n
        else:
            lines, cur = lines + 1, n
    return lines


def head_lines(title):
    return max(1, min(HEAD_MAX_LINES, wrap_lines(news_speaker.display(title or 'Story unavailable', 220), HEAD_CPL)))


def first_page_px(title, picture):
    return AREA_PX - (head_lines(title) * HEAD_LINE_PX + HEAD_PAD_PX) - (PICTURE_PX if picture else 0)


def later_page_px():
    return AREA_PX - RUNNING_PX


def fit_words(words, room_lines):
    """How many leading words fit in `room_lines` lines (0 when not even the first)."""
    lines, cur, count = 0, 0, 0
    for word in words:
        n = len(word)
        if n > TEXT_CPL:
            add = (1 if cur or not lines else 0) + math.ceil(n / TEXT_CPL) - 1
            if lines + add > room_lines:
                break
            lines += add
            cur = n - (math.ceil(n / TEXT_CPL) - 1) * TEXT_CPL
        elif not lines:
            if room_lines < 1:
                break
            lines, cur = 1, n
        elif cur + 1 + n <= TEXT_CPL:
            cur += 1 + n
        else:
            if lines + 1 > room_lines:
                break
            lines, cur = lines + 1, n
        count += 1
    return count


def split_paragraph(text, room_lines, allow_word_cut=True):
    """-> (head, tail) of a paragraph that does not fit: the head fits in `room_lines` and ends at a sentence. Only when no sentence end fits
    and `allow_word_cut` (the page is empty, so waiting would not help) does it end at a word. ('', text) = start the next page with it."""
    words = text.split()
    k = fit_words(words, room_lines)
    if k == 0:
        return '', text
    if k >= len(words):
        return text, ''
    cut = next((j for j in range(k, 0, -1) if SENTENCE_END.search(words[j - 1])), 0)
    if not cut and not allow_word_cut:
        return '', text
    cut = cut or k
    return ' '.join(words[:cut]), ' '.join(words[cut:])


def hard_cut(word, room_lines):
    size = max(1, room_lines) * TEXT_CPL
    return word[:size], word[size:]


def article_pages(paragraphs, title='', picture=False):
    """-> list of pages (at most MAX_PAGES), each a list of paragraph strings. Always at least one page (empty when there is no text)."""
    todo = clean(paragraphs)
    pages, page, used = [], [], 0.0
    budget = first_page_px(title, picture)

    def room_lines(extra_gap):
        return int((budget - used - extra_gap) // LINE_PX)

    while todo:
        text = todo.pop(0)
        gap = GAP_PX if page else 0
        need = wrap_lines(text) * LINE_PX + gap
        if used + need <= budget:
            page.append(text)
            used += need
            continue
        room = room_lines(gap)
        head, tail = split_paragraph(text, room, not page) if room >= 2 or not page else ('', text)   # no orphan line at the bottom
        if page and not head:   # nothing sensible fits here: the whole paragraph starts the next page
            todo.insert(0, text)
        else:
            if not head:   # the first word is longer than the room (one endless word): cut it
                words = text.split()
                head, rest = hard_cut(words[0], max(room, 1))
                tail = ' '.join(([rest] if rest else []) + words[1:])
            page.append(head)
            if tail:
                todo.insert(0, tail)
        pages.append(page)
        if len(pages) == MAX_PAGES:
            if todo:   # the article is longer than we show: say so at the end of the last page
                last = pages[-1][-1].rstrip('.!?… ,;:')
                pages[-1][-1] = (last if wrap_lines(last + '…') <= wrap_lines(last) else last[:-1]) + '…'   # the ellipsis must not add a line
            return pages
        page, used, budget = [], 0.0, later_page_px()
    if page or not pages:
        pages.append(page)
    return pages


def page_count(paragraphs, title='', picture=False):
    return len(article_pages(paragraphs, title, picture))


def lead(paragraphs, summary=''):
    """The start of the article for read aloud: the first paragraphs joined (cut at a word), else the summary."""
    text = ' '.join(clean(paragraphs)) or ' '.join(str(summary or '').split())
    return news_speaker.cut_words(text, LEAD_CHARS)


def story_payload(news, stories, page, speaker=0):
    """Everything the story page and its touch zones need for story-page number `page`. `news` may be None (sample data: the summary is the text)."""
    index, apage = decode(page)
    index = min(index, len(stories) - 1)
    story = stories[index]
    paragraphs = news.story_text(story['id']) if news else []
    paragraphs = clean(paragraphs) or clean([story.get('summary')])
    picture = news.image(story['id']) if news and story.get('has_image') else None
    has_picture = isinstance(picture, bytes) and picture.startswith(b'\x89PNG')
    pages = article_pages(paragraphs, story.get('title'), has_picture)
    return {'story': story, 'image': picture, 'index': index, 'count': len(stories), 'speaker': speaker, 'paragraphs': paragraphs,
            'apage': min(apage, len(pages) - 1), 'apages': len(pages)}
