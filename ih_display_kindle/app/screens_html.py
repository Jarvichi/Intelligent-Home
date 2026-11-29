"""The Kindle's other screens (dinner menu, who's home, birthdays, the Kindle menu, cooking): values prepared here, layout in templates/<screen>.html
and templates/kindle.css (same fixed positions as popup_render.py / device_menu.py / cooking_render.py, so the touch zones in device_surface.py line up)."""
import datetime
from kindle_html import ART, Safe, render

EATS = ('ASAP', '12:30', '13:30', '18:30')
CAPTIONS = ('As soon as ready', '12:30 lunch', '13:30 lunch', '18:30 dinner')
MENU_ROWS = ('COOK DINNER', 'WHO IS HOME', 'ALL LIGHTS OFF', 'REFRESH', 'WI-FI', 'BIRTHDAYS', 'BACK')
COOKING_BUTTONS = ((596, 92, 'DONE'), (696, 92, 'DID IT'), (796, 84, 'ON IT'), (888, 60, '−5'), (956, 60, '+5'))


def dinner(data, now=None):
    selected = data.get('selected_eat', 'ASAP') if isinstance(data, dict) else 'ASAP'
    selected = selected if selected in EATS else 'ASAP'
    items = data.get('items') if isinstance(data, dict) and isinstance(data.get('items'), list) else []
    pages = data.get('pages', 1) if isinstance(data, dict) else 1
    page = data.get('page', 0) if isinstance(data, dict) else 0
    rows = []
    for item in items[:8]:
        if isinstance(item, dict):
            tonight = item.get('tonight') is True
            rows.append({'title': str(item.get('title') or ''), 'tonight': tonight,
                         'sub': ('TONIGHT’S PLAN · ' if tonight else '') + 'ready from ' + str(item.get('eat') or '—') + ' · ' + str(item.get('lead') or 0) + ' min'})
    return render('dinner.html', chips=[{'label': c, 'on': EATS[i] == selected} for i, c in enumerate(CAPTIONS)], items=rows,
                  pages=pages if type(pages) is int else 1, page=int(page) if isinstance(page, (int, float)) else 0,
                  message='Cooking menu unavailable' if not isinstance(data, dict) else 'No recipes available' if not items else '')


def home(panel, now=None):
    now = now or datetime.datetime.now().astimezone()
    members = panel.get('members') if isinstance(panel, dict) and isinstance(panel.get('members'), list) else []
    members = sorted(members, key=lambda x: 0 if isinstance(x, dict) and x.get('home') is True else 1)
    rows = []
    for member in members[:3]:
        if not isinstance(member, dict):
            continue
        art = member.get('art')
        status = 'Home' if member.get('home') is True else 'Out' if member.get('home') is False else 'Unavailable'
        try:
            when = datetime.datetime.fromisoformat(str(member.get('transition') or '').replace('Z', '+00:00')).astimezone()
            if when.date() == now.date():
                shown = 'today ' + when.strftime('%H:%M')
            elif (now - when).total_seconds() < 6 * 86400:
                shown = when.strftime('%a %H:%M')
            else:
                shown = when.strftime('%a %d %b %H:%M')
            status += ' · ' + ('arrived ' if member.get('home') is True else 'left ') + shown
        except (ValueError, TypeError, OverflowError, OSError):
            pass
        rows.append({'art': art if isinstance(art, str) and ART.fullmatch(art) else None, 'initial': str(member.get('name') or '?')[:1],
                     'name': member.get('name') or 'Unknown', 'out': member.get('home') is False, 'status': status})
    return render('home.html', members=rows, message='' if members else 'Presence unavailable')


def birthdays(data, now=None):
    items = data.get('items') if isinstance(data, dict) and isinstance(data.get('items'), list) else []
    rows = [{'name': it.get('name') or '', 'date': it.get('date') or '', 'countdown': it.get('countdown') or '', 'today': it.get('today') is True}
            for it in items[:8] if isinstance(it, dict)]
    return render('birthdays.html', items=rows, message='Birthdays unavailable' if not isinstance(data, dict) else 'No upcoming birthdays' if not items else '')


MENU_ICONS = {
    'COOK DINNER': '<path d="M6 14h20v8a6 6 0 0 1-6 6h-8a6 6 0 0 1-6-6zM4 14h24M12 4v6M20 4v6"/>',
    'WHO IS HOME': '<path d="M4 16 16 5l12 11M8 14v13h16V14"/>',
    'ALL LIGHTS OFF': '<path d="M11 22a9 9 0 1 1 10 0v3H11zM12 29h8"/>',
    'REFRESH': '<path d="M26 14a10 10 0 1 0 1 6M26 5v9h-9"/>',
    'WI-FI': '<path d="M3 12a18 18 0 0 1 26 0M8 17a11 11 0 0 1 16 0M12 22a5 5 0 0 1 8 0M16 27h.1"/>',
    'BIRTHDAYS': '<path d="M5 28h22M7 28V17h18v11M7 22c3 3 5-3 9 0s6-3 9 0M16 17v-6M16 4c-2 3 0 5 0 5s2-2 0-5"/>',
    'NEWS': '<path d="M5 6h18v20H7a2 2 0 0 1-2-2zM23 12h5v12a2 2 0 0 1-2 2M9 11h10M9 16h10M9 21h6"/>',
    'BACK': '<path d="M20 5 9 16l11 11"/>',
}


def menu(data=None, now=None):
    """data={'news': True} adds the NEWS row above BACK (BACK moves down one row; the touch zones follow in device_surface)."""
    labels = MENU_ROWS[:-1] + (('NEWS',) if isinstance(data, dict) and data.get('news') is True else ()) + MENU_ROWS[-1:]
    return render('menu.html', rows=[{'label': label, 'icon': Safe(MENU_ICONS[label])} for label in labels])


from news_speaker import NEWS_PER_PAGE, news_pages


def news_list(data, now=None):
    """data={'stories': [...], 'page': 0}: five stories a page, newest first; unseen ones get a filled dot. None = the add-on cannot be reached."""
    stories = [x for x in data.get('stories', []) if isinstance(x, dict)] if isinstance(data, dict) and isinstance(data.get('stories'), list) else []
    pages = news_pages(len(stories))
    page = data.get('page') if isinstance(data, dict) and type(data.get('page')) is int else 0
    page = min(max(page, 0), pages - 1)
    rows = [{'title': str(x.get('title') or ''), 'summary': str(x.get('summary') or ''), 'source': str(x.get('source') or ''), 'new': x.get('seen') is not True}
            for x in stories[page * NEWS_PER_PAGE:(page + 1) * NEWS_PER_PAGE]]
    return render('news.html', items=rows, pages=pages, page=page,
                  message='News unavailable' if not isinstance(data, dict) else 'No news yet' if not stories else '')


def news_story(data, now=None):
    """data={'story': {...}, 'image': PNG bytes or None, 'index': 0, 'count': 9, 'speaker': 0, 'paragraphs': [...], 'apage': 0}: one page of one story.
    Page 1 (apage 0) has the headline, a small picture and the start of the article; later pages have a one-line running title and more text.
    The article is paged by news_pages (the touch zones in device_surface use the same function). No paragraphs: the story's summary is the text."""
    import base64
    import news_pages
    from news_speaker import HOMEPODS, display
    story = data.get('story') if isinstance(data, dict) and isinstance(data.get('story'), dict) else {}
    image = data.get('image') if isinstance(data, dict) else None
    picture = 'data:image/png;base64,' + base64.b64encode(image).decode() if isinstance(image, bytes) and image.startswith(b'\x89PNG') else None
    chosen = data.get('speaker') if isinstance(data, dict) and type(data.get('speaker')) is int and 0 <= data['speaker'] < len(HOMEPODS) else 0
    count = data.get('count') if isinstance(data, dict) and type(data.get('count')) is int else 1
    index = data.get('index') if isinstance(data, dict) and type(data.get('index')) is int else 0
    paragraphs = news_pages.clean(data.get('paragraphs') if isinstance(data, dict) else None) or news_pages.clean([story.get('summary')])
    pages = news_pages.article_pages(paragraphs, story.get('title'), bool(picture))
    apage = data.get('apage') if isinstance(data, dict) and type(data.get('apage')) is int else 0
    apage = min(max(apage, 0), len(pages) - 1)
    several = len(pages) > 1
    prev_label = '‹ STORY' if several and apage == 0 and count > 1 else '‹ PREV'
    next_label = 'STORY ›' if several and apage == len(pages) - 1 and count > 1 else 'NEXT ›'
    title = display(story.get('title') or 'Story unavailable', 220)
    return render('story.html', title=title, running=display(story.get('title') or 'Story unavailable', 60), paragraphs=pages[apage], first=apage == 0,
                  picture=picture if apage == 0 else None, source=str(story.get('source') or ''), speaker=HOMEPODS[chosen], count=count, number=index + 1,
                  apage=apage + 1, apages=len(pages), buttons=count > 1 or several, prev_label=prev_label, next_label=next_label,
                  head_lines=news_pages.head_lines(story.get('title')), nothing=not paragraphs)


def cooking(cook, alerts=None):
    target = cook.get('oven_target')
    next_rows = cook.get('next') if isinstance(cook.get('next'), list) else []
    shown = [r for r in next_rows[:3] if isinstance(r, dict)]
    count = min(3, len(next_rows))
    next_h = max(150, 150 + max(0, count - 1) * 60)
    line_y = max(392, 206 + next_h + 36)
    steps = []
    for i, row in enumerate((cook.get('steps') if isinstance(cook.get('steps'), list) else [])[:9]):
        if isinstance(row, dict) and line_y + 28 + i * 54 + 20 < 990:
            steps.append({'at': row.get('at', ''), 'text': ('✓ ' if row.get('done') else '') + str(row.get('text') or '')})
    life = [str(x.get('title') or '') for x in (alerts.get('alerts') or []) if isinstance(x, dict) and x.get('kind') in ('smoke', 'co')] if isinstance(alerts, dict) else []
    status = 'Alert sources not configured' if isinstance(alerts, dict) and alerts.get('configured') is False else (('Offline: '+', '.join(alerts['offline'][:2])) if isinstance(alerts,dict) and alerts.get('offline') else 'Alert sources unavailable') if alerts is None or (isinstance(alerts, dict) and not alerts.get('complete')) else ''
    return render('cooking.html', title=cook.get('title') or 'Cooking', eat=str(cook.get('eat') or '—'),
                  oven=(str(target) + '° target') if isinstance(target, (float, int)) and not isinstance(target, bool) else 'Unavailable',
                  next_h=next_h, next_rows=[str(r.get('at') or '') + ' ' + str(r.get('text') or '') for r in shown],
                  buttons=[{'x': x, 'w': w, 'label': label} for x, w, label in COOKING_BUTTONS], line_y=line_y, steps=steps,
                  prep=[str(r.get('text', '')) for r in (cook.get('prep') if isinstance(cook.get('prep'), list) else [])[:5] if isinstance(r, dict)],
                  warnings=life[:2] + ([status] if status else []))


TYRES_SIZE = (600, 760)
TYRES = ('fl', 'fr', 'rl', 'rr')
TYRE_NAMES = {'fl': 'FRONT LEFT', 'fr': 'FRONT RIGHT', 'rl': 'REAR LEFT', 'rr': 'REAR RIGHT'}


def tyres(values):
    """values: {'fl': 26, 'tfl': 32, ...} pressure now and target in PSI for each tyre. A tyre under 90% of its target is low."""
    rows = []
    for k in TYRES:
        now, target = values.get(k), values.get('t' + k)
        ok = all(type(x) in (int, float) and 0 < x < 200 for x in (now, target))
        rows.append({'k': k, 'name': TYRE_NAMES[k], 'now': round(now) if ok else '–', 'target': round(target) if ok else '–', 'low': ok and now < 0.9 * target})
    return render('tyres.html', tyres=rows, any_low=any(r['low'] for r in rows))


def loading():
    """Shown on the main screen for the minute or so between picking a meal and the cooking screen being ready."""
    return render('loading.html')
