"""Dashboard view generators driven by an admin-imported config.

The generic code ships with the add-on. Everything house specific (entity ids, titles, view paths, images)
lives in one JSON config stored in the add-on's private data folder, imported and edited from the admin page.
This module only builds dashboard JSON (Lovelace views). It never deploys and never talks to Home Assistant.

Config shape: {"generators": {"<name>": {...params...}}}. Names: assets, family, spend, share, static_view, recipes, meal_plan, games, heating_tabs, sections_view, zigbee_panel, heat_panel, energy_panel (games and heating_tabs build several views: {'views': [...]}).
"""
import base64
import binascii
import json
import os
import re
import tempfile
import threading
from pathlib import Path

import panels_gen

ENTITY = re.compile(r'^[a-z][a-z0-9_]*\.[a-z0-9_]+$')
PATH = re.compile(r'^[a-z][a-z0-9_-]{0,63}$')
ICON = re.compile(r'^mdi:[a-z0-9-]{1,64}$')
MAX_BYTES = 4 * 1024 * 1024
MAX_IMAGE = 512 * 1024
MAX_VIEW = 1024 * 1024
PNG = b'\x89PNG\r\n\x1a\n'


def _text(value, limit=120, empty=False):
    return isinstance(value, str) and len(value) <= limit and (empty or bool(value.strip()))


def _entity(value):
    return isinstance(value, str) and len(value) <= 255 and bool(ENTITY.fullmatch(value))


def _keys(params, required, optional=()):
    return isinstance(params, dict) and set(required) <= set(params) <= set(required) | set(optional)


def _common(params):
    """title / path / icon, shared by every generator."""
    return _text(params.get('title')) and bool(PATH.fullmatch(str(params.get('path', '')))) and bool(ICON.fullmatch(str(params.get('icon', ''))))


def _image(value):
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError, TypeError):
        return False
    return 0 < len(raw) <= MAX_IMAGE and raw.startswith(PNG)


def _head(title, icon):
    return {'type': 'heading', 'heading': title, 'heading_style': 'title', 'icon': icon}


# ---------------------------------------------------------------- assets
ASSETS_REQ = ('title', 'path', 'icon', 'low_entity', 'high_entity')
ASSETS_OPT = ('days', 'footnote')


def assets_valid(p):
    if not _keys(p, ASSETS_REQ, ASSETS_OPT) or not _common(p):
        return False
    days = p.get('days', 90)
    return _entity(p['low_entity']) and _entity(p['high_entity']) and isinstance(days, int) and not isinstance(days, bool) and 1 <= days <= 3650 and _text(p.get('footnote', ''), 300, True)


def assets_build(p):
    lo, hi = p['low_entity'], p['high_entity']
    col = lambda key, label, **k: dict(key=key, label=label, **k)
    table = {'type': 'custom:house-table-card', 'title': 'Item by item', 'entity': lo, 'attribute': 'rows', 'row_key': 'id', 'search_placeholder': 'Filter items...',
             'chips': ['group', 'status'], 'filter_selects': True, 'empty': 'No items match', 'sort': {'key': 'high_t', 'dir': 'desc'}, 'narrow_width': 720, 'narrow_max_cols': 4, 'expand': True,
             'columns': [col('name', 'Item', grow=True), col('group', 'Group', narrow='hide'), col('qty', 'Qty', type='number', align='right'),
                         col('low', 'Low each', type='number', align='right', format='£{low}', narrow='hide'), col('high', 'High each', type='number', align='right', format='£{high}', narrow='hide'),
                         col('low_t', 'Low total', type='number', align='right', format='£{low_t}'), col('high_t', 'High total', type='number', align='right', format='£{high_t}'),
                         col('status', 'Price', type='badge', colors={'priced': 'success', 'not priced': 'warning'}, narrow='hide'),
                         col('platform', 'Platform', hidden=True), col('checked', 'Checked', hidden=True), col('source', 'Source', hidden=True)]}
    note = "{{ state_attr('%s','count') }} items, {{ state_attr('%s','unpriced') }} without a price yet.\n\n<small>Low = quick-sale, high = complete/eBay-ish.%s</small>" % (lo, lo, (' ' + p['footnote']) if p.get('footnote') else '')
    cards = [_head('What I own is worth', p['icon']),
             {'type': 'tile', 'entity': lo, 'name': 'Quick-sale value', 'vertical': False},
             {'type': 'tile', 'entity': hi, 'name': 'Full value', 'vertical': False},
             {'type': 'statistics-graph', 'title': 'Value over time (GBP)', 'entities': [lo, hi], 'chart_type': 'bar', 'period': 'day', 'days_to_show': p.get('days', 90), 'stat_types': ['mean'], 'hide_legend': False},
             table, {'type': 'markdown', 'content': note}]
    return {'title': p['title'], 'path': p['path'], 'icon': p['icon'], 'type': 'sections', 'max_columns': 2, 'cards': [], 'sections': [{'type': 'grid', 'cards': cards}]}


# ---------------------------------------------------------------- family photos
FAMILY_REQ = ('title', 'path', 'icon', 'root')
FAMILY_OPT = ('card_title', 'empty_text')


def family_valid(p):
    return (_keys(p, FAMILY_REQ, FAMILY_OPT) and _common(p) and isinstance(p['root'], str) and bool(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_./-]{0,120}', p['root'])) and '..' not in p['root']
            and _text(p.get('card_title', 'Family photos')) and _text(p.get('empty_text', 'No family albums shared yet')))


def family_build(p):
    card = {'type': 'custom:house-photo-gallery-card', 'title': p.get('card_title', 'Family photos'), 'root': p['root'], 'empty_text': p.get('empty_text', 'No family albums shared yet')}
    return {'title': p['title'], 'path': p['path'], 'icon': p['icon'], 'type': 'sections', 'max_columns': 1, 'sections': [{'type': 'grid', 'cards': [card]}]}


# ---------------------------------------------------------------- spend
SPEND_REQ = ('title', 'path', 'icon', 'spend_entity', 'due_entity', 'price_entity')
SPEND_TEMPLATES = {
    'weekly': """{% set s = state_attr('@SPEND@', 'weeks') or [] %}
{% if s | length == 0 %}**No receipts in the database yet.**{% else %}
{% set mx = s | map(attribute='total') | max %}
**Groceries each week (clothing left out)**

| Week from | | Spent | Saved |
|---|---|---|---|
{% for w in s -%}
| {{ as_timestamp(w.week) | timestamp_custom('%d %b') }} | {{ '█' * ((w.total / mx * 14) | round(0) | int) }} | £{{ '%.0f' | format(w.total) }} | £{{ '%.0f' | format(w.savings) }} |
{% endfor %}
{% if s | length >= 4 %}Average per week with a receipt: **£{{ '%.0f' | format((s | map(attribute='total') | sum) / (s | length)) }}**.{% else %}Only {{ s | length }} week{{ 's' if s | length != 1 }} with a receipt so far, so no trend yet.{% endif %}
Weeks without a receipt are not shown, because a missing receipt is not a week without spending.
{% endif %}""",
    'cats': """{% set s = state_attr('@SPEND@', 'weeks') or [] %}
{% if s | length == 0 %}**No category split yet.**{% else %}
{% set w = s | last %}{% set cats = w.categories %}{% set tot = cats.values() | sum %}{% set mx = cats.values() | max %}
**Where the money went: week from {{ as_timestamp(w.week) | timestamp_custom('%d %b') }}** (£{{ '%.0f' | format(tot) }} sorted into groups)

| Group | | £ (share) |
|---|---|---|
{% for k, v in cats.items() -%}
| {{ k }} | {{ '█' * ((v / mx * 8) | round(0) | int) }} | £{{ '%.0f' | format(v) }} ({{ (v / tot * 100) | round(0) | int }}%) |
{% endfor %}
{% endif %}""",
    'next': """{% set s = state_attr('@SPEND@', 'weeks') or [] %}
{% set t = s | map(attribute='total') | list | sort %}
{% if t | length >= 3 %}**Next shop: about £{{ '%.0f' | format(t[(t | length) // 2]) }}** (the middle of the last {{ t | length }} shops).
{% else %}**Next shop: not enough shops yet** ({{ t | length }} of 3 needed).
{% endif %}
Low confidence while there are few shops. One-offs are included, so a heavy shop pulls this up.

{{ state_attr('@SPEND@', 'receipts') or 0 }} receipts and {{ state_attr('@SPEND@', 'lines') or 0 }} lines in the database.""",
    'due': """{% set items = state_attr('@DUE@', 'items') or [] %}
{% if items | length == 0 %}**Nothing is due within a week** (a product needs 3 purchases before it is tracked).
{% else %}**Due again within a week**

| Product | Usually every | Due | |
|---|---|---|---|
{% for i in items -%}
| {{ i.name }} | {{ i.every_days | round(0) | int }} days | {{ as_timestamp(i.due) | timestamp_custom('%a %d %b') }}{{ ' (overdue)' if i.in_days < 0 }} | {{ 'unsure' if i.confidence == 'low' }} |
{% endfor %}
{% endif %}
Suggestions only: nothing is added to the list for you.""",
    'prices': """{% set ch = state_attr('@PRICE@', 'changes') or [] %}
{% if ch | length == 0 %}**No shelf price has moved 5% or more** in the last 90 days.
{% else %}**Shelf price changes (90 days)**

| Product | Was | Now | Change |
|---|---|---|---|
{% for c in ch -%}
| {{ c.name }} | £{{ '%.2f' | format(c.first) }} | £{{ '%.2f' | format(c.last) }} | {{ '%+.0f' | format(c.pct) }}% |
{% endfor %}
{% endif %}
Shelf price, before offers.""",
}


def spend_valid(p):
    return _keys(p, SPEND_REQ) and _common(p) and all(_entity(p[k]) for k in ('spend_entity', 'due_entity', 'price_entity'))


def spend_build(p):
    fill = lambda t: t.replace('@SPEND@', p['spend_entity']).replace('@DUE@', p['due_entity']).replace('@PRICE@', p['price_entity'])
    md = lambda key: {'type': 'markdown', 'content': fill(SPEND_TEMPLATES[key])}
    return {'title': p['title'], 'path': p['path'], 'icon': p['icon'], 'type': 'sections', 'max_columns': 2, 'cards': [], 'sections': [
        {'type': 'grid', 'cards': [_head('Weekly spend', p['icon']), md('weekly'), _head('Next shop', 'mdi:crystal-ball'), md('next')]},
        {'type': 'grid', 'cards': [_head('Category split', 'mdi:chart-donut'), md('cats'), _head('Due again', 'mdi:calendar-refresh'), md('due'), _head('Price changes', 'mdi:trending-up'), md('prices')]}]}


# ---------------------------------------------------------------- share (QR codes)
SHARE_REQ = ('title', 'path', 'icon')
SHARE_OPT = ('wifi_png_base64', 'wifi_name', 'family_png_base64')


def share_valid(p):
    if not _keys(p, SHARE_REQ, SHARE_OPT) or not _common(p) or not _text(p.get('wifi_name', ''), 64, True):
        return False
    if '*' in p.get('wifi_name', '') or '\n' in p.get('wifi_name', ''):
        return False
    return all(_image(p[k]) for k in ('wifi_png_base64', 'family_png_base64') if k in p)


def share_build(p):
    img = lambda b64: '![QR code](data:image/png;base64,' + b64 + ')'
    sections = []
    if p.get('wifi_png_base64'):
        name = p.get('wifi_name', '')
        text = img(p['wifi_png_base64']) + '\n\nPoint a phone camera at this to join' + (' **' + name + '**' if name else '') + '.'
        sections.append({'type': 'grid', 'cards': [_head('Wi-Fi', 'mdi:wifi'), {'type': 'markdown', 'text_only': True, 'content': text}]})
    if p.get('family_png_base64'):
        sections.append({'type': 'grid', 'cards': [_head('Family page', 'mdi:home-heart'), {'type': 'markdown', 'text_only': True, 'content': img(p['family_png_base64']) + '\n\nScan to open the house page (home Wi-Fi only).'}]})
    return {'title': p['title'], 'path': p['path'], 'icon': p['icon'], 'type': 'sections', 'max_columns': 2, 'sections': sections, 'cards': []}


# ---------------------------------------------------------------- static view (hand-made views, e.g. the guide)
def static_valid(p):
    if not _keys(p, ('view',)) or not isinstance(p['view'], dict):
        return False
    v = p['view']
    return _text(v.get('title')) and bool(PATH.fullmatch(str(v.get('path', '')))) and len(json.dumps(v).encode()) <= MAX_VIEW


def static_build(p):
    return json.loads(json.dumps(p['view']))


# ---------------------------------------------------------------- recipes (cook view) and meal plan
URL = re.compile(r'^/local/[A-Za-z0-9_./-]{1,120}$')
_R = "{% set r = state_attr('@RECIPE@', 'recipe') or {} %}"
RECIPE_TEMPLATES = {
    'timeline': _R + """{% set eat = states('@EAT@')[:5] %}
{%- if r.get('steps') -%}
**{{ r.get('title', '') }}** · oven {{ r.get('oven', '?') }}° · eat at **{{ eat }}**

| Time | Step |
|---|---|
{% for s in r.get('steps') | sort(attribute='before', reverse=true) -%}
{%- set t = (today_at(eat) - timedelta(minutes=s.get('before', 0))).strftime('%H:%M') -%}
| {{ t }} | {{ s.get('short') or s.get('text') }} |
{% endfor %}
{%- else -%}
Pick a recipe above.
{%- endif %}""",
    'lists': _R + """{% if r.get('prep') %}**Prep**
{% for p in r.get('prep') %}- {{ p }}
{% endfor %}{% endif %}
{% if r.get('shopping') %}**Shopping**
{% for p in r.get('shopping') %}- {{ p }}
{% endfor %}{% endif %}""",
    'status': """{% set c = states('@PLAN@') %}{% if c == 'on' %}Cooking now: **{{ state_attr('@PLAN@', 'title') }}**, eating at {{ state_attr('@PLAN@', 'eat') }}.{% else %}Not cooking. Pick a recipe, set the time, press **Cook this now**.{% endif %}""",
}
RECIPES_REQ = ('title', 'path', 'icon', 'recipe_entity', 'eat_entity', 'plan_entity', 'select_entity', 'start_script', 'stop_script')
RECIPES_OPT = ('refresh_script', 'manager_url', 'builder_url', 'start_confirm')


def recipes_valid(p):
    if not _keys(p, RECIPES_REQ, RECIPES_OPT) or not _common(p):
        return False
    if not all(_entity(p[k]) for k in RECIPES_REQ[3:]) or not (p.get('refresh_script') is None or _entity(p['refresh_script'])):
        return False
    return all(p.get(k) is None or (isinstance(p[k], str) and bool(URL.fullmatch(p[k])) and '..' not in p[k]) for k in ('manager_url', 'builder_url')) and _text(p.get('start_confirm', ''), 200, True)


def _tabs(cards_by_tab, columns):
    tabs = [{'title': t, 'cards': c} for t, c in cards_by_tab]
    return [{'type': 'grid', 'column_span': columns, 'cards': [{'type': 'custom:house-section-tabs', 'tabs': tabs}]}]


def _button(name, icon, label, entity, confirm=None, data=None):
    tap = {'action': 'perform-action', 'perform_action': entity}
    if data:
        tap['data'] = data
    if confirm:
        tap['confirmation'] = {'text': confirm}
    return {'type': 'button', 'name': name, 'icon': icon, 'action_name': label, 'tap_action': tap}


def recipes_build(p):
    fill = lambda t: t.replace('@RECIPE@', p['recipe_entity']).replace('@EAT@', p['eat_entity']).replace('@PLAN@', p['plan_entity'])
    md = lambda key: {'type': 'markdown', 'content': fill(RECIPE_TEMPLATES[key])}
    ents = [p['select_entity'], p['eat_entity'],
            _button('Cook this now', 'mdi:play-circle', 'Start', p['start_script'], p.get('start_confirm', 'Start cooking mode?')),
            _button('Stop cooking mode', 'mdi:stop-circle', 'Stop', p['stop_script'], 'Stop cooking mode?')]
    if p.get('builder_url'):
        ents.append({'type': 'button', 'name': 'Recipe builder (add or edit recipes)', 'icon': 'mdi:pencil', 'action_name': 'Open', 'tap_action': {'action': 'url', 'url_path': p['builder_url']}})
    if p.get('refresh_script'):
        ents.append(_button('Refresh the recipe list', 'mdi:refresh', 'Refresh', p['refresh_script']))
    listing = [_head('Recipe list', 'mdi:book-open-variant')]
    if p.get('manager_url'):
        listing.append({'type': 'iframe', 'url': p['manager_url'], 'aspect_ratio': '100%', 'grid_options': {'rows': 10, 'columns': 'full'}})
    cook = [_head('Cook', 'mdi:chef-hat'), md('status'), {'type': 'entities', 'entities': ents},
            _head('Timeline', 'mdi:timeline-clock'), md('timeline'), _head('Prep and shopping', 'mdi:format-list-checks'), md('lists')]
    return {'title': p['title'], 'path': p['path'], 'icon': p['icon'], 'type': 'sections', 'max_columns': 3, 'cards': [],
            'sections': _tabs([('Recipe list', listing), ('Cook and timeline', cook)], 3)}


MEAL_REQ = ('title', 'path', 'icon', 'day_entities', 'shopping_script')
MEAL_OPT = ('usual_week_script', 'refresh_script', 'skip_values', 'staples')
MEAL_SKIP = ['-', 'Freestyle', 'Eating out', 'Takeaway', 'Leftovers', 'unknown']


def meal_plan_valid(p):
    if not _keys(p, MEAL_REQ, MEAL_OPT) or not _common(p) or not _entity(p['shopping_script']):
        return False
    days = p['day_entities']
    if not isinstance(days, list) or len(days) != 7 or not all(_entity(d) for d in days):
        return False
    if not all(p.get(k) is None or _entity(p[k]) for k in ('usual_week_script', 'refresh_script')):
        return False
    skip = p.get('skip_values', MEAL_SKIP)
    if not isinstance(skip, list) or len(skip) > 20 or not all(_text(v, 60, True) for v in skip):
        return False
    st = p.get('staples', [])
    if not isinstance(st, list) or len(st) > 40:
        return False
    return all(isinstance(g, dict) and set(g) == {'name', 'entity', 'items'} and _text(g['name']) and _entity(g['entity'])
               and isinstance(g['items'], list) and len(g['items']) <= 100 and all(_text(i, 100) for i in g['items']) for g in st)


def meal_plan_build(p):
    skip = p.get('skip_values', MEAL_SKIP)
    days = p['day_entities']
    count = "{% set ns = namespace(n=0) %}" + ''.join("{%% set v = states('%s') %%}{%% if v not in %s %%}{%% set ns.n = ns.n + 1 %%}{%% endif %%}" % (d, json.dumps(skip)) for d in days)
    week = count + "{{ ns.n }} home-cooked meal{{ '' if ns.n == 1 else 's' }} planned this week. **Shopping list** merges their ingredients and adds them to the shopping list."
    ents = list(days)
    if p.get('usual_week_script'):
        ents.append(_button('Fill in our usual week', 'mdi:calendar-refresh', 'Fill', p['usual_week_script']))
    ents.append(_button('Shopping list for the week', 'mdi:cart', 'Send', p['shopping_script']))
    if p.get('refresh_script'):
        ents.append(_button('Refresh the recipe list', 'mdi:refresh', 'Refresh', p['refresh_script']))
    tabs = [('This week', [_head('This week', 'mdi:calendar-week'), {'type': 'entities', 'entities': ents}, {'type': 'markdown', 'content': week}])]
    st = p.get('staples', [])
    if st:
        table = {'type': 'custom:house-table-card', 'title': 'What is in each group', 'row_key': 'id', 'search': False, 'expand': True,
                 'expand_fields': [{'key': 'items', 'label': 'Items'}],
                 'rows': [{'id': i, 'name': g['name'], 'n': len(g['items']), 'items': '\n'.join('- ' + x for x in g['items'])} for i, g in enumerate(st)],
                 'columns': [{'key': 'name', 'label': 'Group', 'grow': True}, {'key': 'n', 'label': 'Items', 'type': 'number', 'align': 'right'}]}
        tabs.append(('Staples', [_head('Staples', 'mdi:basket'), {'type': 'entities', 'entities': [{'entity': g['entity'], 'name': g['name']} for g in st]},
                                 {'type': 'markdown', 'content': 'Switched-on groups are added to the week\'s list as **Staples: ...**. Tap a group below to see what is in it.'}, table]))
    return {'title': p['title'], 'path': p['path'], 'icon': p['icon'], 'type': 'sections', 'max_columns': 2, 'cards': [], 'sections': _tabs(tabs, 2)}



# ---------------------------------------------------------------- games launch views
APP_SLUG = re.compile(r'^[a-z0-9_]{1,64}$')
SUB = re.compile(r'^[a-z][a-z0-9_-]{0,63}$')
GAMES_REQ = ('app_slug', 'players')
GAMES_OPT = ('research', 'research_title', 'research_icon', 'card_type')


def games_valid(p):
    if not _keys(p, GAMES_REQ, GAMES_OPT) or not isinstance(p['app_slug'], str) or not APP_SLUG.fullmatch(p['app_slug']):
        return False
    pl = p['players']
    if not isinstance(pl, list) or not 1 <= len(pl) <= 12:
        return False
    keys = []
    for x in pl:
        if not isinstance(x, dict) or set(x) != {'key', 'name'} or not isinstance(x['key'], str) or not SUB.fullmatch(x['key']) or not _text(x['name'], 60):
            return False
        keys.append(x['key'])
    return (len(set(keys)) == len(keys) and 'research' not in keys and isinstance(p.get('research', True), bool) and _text(p.get('research_title', 'Research'), 60)
            and bool(ICON.fullmatch(p.get('research_icon', 'mdi:flask-outline'))) and bool(re.fullmatch(r'custom:[a-z0-9-]{1,64}', p.get('card_type', 'custom:house-games-card'))))


def games_build(p):
    """One redirect view per player (old /<path>/<player> urls keep working) plus an optional research view, all pointing into the Games add-on."""
    card_type = p.get('card_type', 'custom:house-games-card')

    def view(title, path, icon=None):
        card = {'type': card_type, 'mode': 'redirect', 'target': '/app/%s/%s' % (p['app_slug'], path), 'grid_options': {'columns': 'full'}}
        v = {'title': title, 'path': path}
        if icon:
            v['icon'] = icon
        v.update({'type': 'sections', 'max_columns': 4, 'sections': [{'type': 'grid', 'column_span': 4, 'cards': [card]}], 'cards': []})
        return v
    views = [view(x['name'], x['key']) for x in p['players']]
    if p.get('research', True):
        views.append(view(p.get('research_title', 'Research'), 'research', p.get('research_icon', 'mdi:flask-outline')))
    return {'views': views}


# ---------------------------------------------------------------- heating sub-tabs (segmented tab row drawn as SVG)
HT_CSS = """svg { max-width: 560px; width: 100% !important; height: auto; display: block; margin: 0 auto; font-family: -apple-system, "SF Pro Text", Inter, Roboto, system-ui, sans-serif; }
.track { fill: color-mix(in srgb, var(--primary-text-color, #1f2328) 7%, transparent); }
.seg { cursor: pointer; } .seg rect { fill: transparent; } .seg text { font-size: 13px; font-weight: 600; fill: var(--secondary-text-color, #6b7280); }
.seg.on rect { fill: var(--card-background-color, #fff); filter: drop-shadow(0 1px 1.5px rgba(0,0,0,.18)); } .seg.on text { fill: var(--primary-text-color, #1f2328); font-weight: 800; }
.seg:not(.on):hover rect { fill: color-mix(in srgb, var(--primary-text-color, #1f2328) 5%, transparent); }"""
HT_REQ = ('tabs', 'nav_base', 'asset_base')
HT_OPT = ('version', 'file_prefix', 'css_name')
ASSET_BASE = re.compile(r'^/local/[A-Za-z0-9_./-]{1,100}$')
NAV_BASE = re.compile(r'^/[a-z][a-z0-9_-]{0,63}$')
FILE = re.compile(r'^[A-Za-z0-9_-]{1,40}$')


def heating_tabs_valid(p):
    if not _keys(p, HT_REQ, HT_OPT) or not isinstance(p['tabs'], list) or not 2 <= len(p['tabs']) <= 8:
        return False
    paths = []
    for t in p['tabs']:
        if not isinstance(t, dict) or not set(('path', 'title', 'icon')) <= set(t) <= set(('path', 'title', 'icon', 'visible', 'sections', 'view_title')):
            return False
        if not (isinstance(t['path'], str) and PATH.fullmatch(t['path']) and _text(t['title'], 30) and isinstance(t['icon'], str) and ICON.fullmatch(t['icon'])):
            return False
        if not isinstance(t.get('visible', True), bool) or not _text(t.get('view_title', 'x'), 60):
            return False
        sections = t.get('sections', [])
        if not isinstance(sections, list) or len(sections) > 10 or len(json.dumps(sections).encode()) > MAX_VIEW:
            return False
        paths.append(t['path'])
    version = p.get('version', 1)
    return (len(set(paths)) == len(paths) and isinstance(p['nav_base'], str) and bool(NAV_BASE.fullmatch(p['nav_base'])) and isinstance(p['asset_base'], str) and bool(ASSET_BASE.fullmatch(p['asset_base'])) and '..' not in p['asset_base']
            and isinstance(version, int) and not isinstance(version, bool) and 0 <= version <= 100000 and all(isinstance(p.get(k, 'x'), str) and FILE.fullmatch(p.get(k, 'x')) for k in ('file_prefix', 'css_name')))


def _ht_names(p, active=None):
    prefix, css = p.get('file_prefix', 'heattabs'), p.get('css_name', 'heattabs')
    return prefix, css, ('%s-%s.svg' % (prefix, active) if active else None)


def heating_tabs_assets(p):
    """{file name: text} to be placed under asset_base: the shared stylesheet and one tab-row SVG per active tab."""
    tw, th, pad = 420, 40, 3
    prefix, css, _ = _ht_names(p)
    out = {css + '.css': HT_CSS}
    tabs = p['tabs']
    sw = (tw - 2 * pad) / len(tabs)
    for active in tabs:
        o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d"><rect class="track" x="0" y="0" width="%d" height="%d" rx="%s"/>' % (tw, th, tw, th, th / 2)]
        for k, t in enumerate(tabs):
            x = pad + k * sw
            o.append('<g id="tab_%s" class="seg%s"><rect x="%.1f" y="%d" width="%.1f" height="%d" rx="%s"/><text x="%.1f" y="%s" text-anchor="middle">%s</text></g>' % (
                t['path'].replace('-', '_'), ' on' if t is active else '', x, pad, sw, th - 2 * pad, (th - 2 * pad) / 2, x + sw / 2, th / 2 + 4.5, t['title'].replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')))
        o.append('</svg>')
        out['%s-%s.svg' % (prefix, active['path'])] = ''.join(o)
    return out


def heating_tabs_build(p):
    version = p.get('version', 1)
    prefix, css, _ = _ht_names(p)
    views = []
    for i, t in enumerate(p['tabs']):
        rules = [{'element': 'tab_' + x['path'].replace('-', '_'), 'tap_action': {'action': 'navigate', 'navigation_path': '%s/%s' % (p['nav_base'], x['path'])}} for x in p['tabs']]
        card = {'type': 'custom:floorplan-card', 'full_height': False, 'grid_options': {'columns': 'full'},
                'config': {'image': {'location': '%s/%s-%s.svg?v=%d' % (p['asset_base'], prefix, t['path'], version), 'cache': False},
                           'stylesheet': {'location': '%s/%s.css?v=%d' % (p['asset_base'], css, version), 'cache': False}, 'rules': rules}}
        v = {'title': t['title'] if i == 0 else t.get('view_title', t['title']), 'path': t['path'], 'icon': t['icon'], 'type': 'sections', 'max_columns': 4,
             'sections': [{'type': 'grid', 'column_span': 4, 'cards': [card]}] + json.loads(json.dumps(t.get('sections', []))), 'cards': []}
        if not t.get('visible', i == 0):
            v['visible'] = False
        views.append(v)
    return {'views': views}


# ---------------------------------------------------------------- sections view (tile / gauge / table sections, e.g. an admin health page)
KINDS = ('tile', 'gauge', 'markdown', 'history', 'table', 'raw')
SV_REQ = ('title', 'path', 'icon', 'sections')


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and -1e9 < v < 1e9


def _card_valid(c):
    if not isinstance(c, dict) or c.get('kind') not in KINDS:
        return False
    k = c['kind']
    if k == 'tile':
        return set(c) <= {'kind', 'entity', 'name', 'icon'} and _entity(c.get('entity')) and _text(c.get('name', 'x'), 80) and (c.get('icon') is None or bool(ICON.fullmatch(str(c['icon']))))
    if k == 'gauge':
        sev = c.get('severity')
        return (set(c) <= {'kind', 'entity', 'name', 'min', 'max', 'severity', 'attribute', 'unit'} and _entity(c.get('entity')) and _text(c.get('name', 'x'), 80)
                and _num(c.get('min', 0)) and _num(c.get('max', 100)) and c.get('min', 0) < c.get('max', 100) and _text(c.get('attribute', 'x'), 60) and _text(c.get('unit', '%'), 12)
                and (sev is None or (isinstance(sev, dict) and set(sev) <= {'green', 'yellow', 'red'} and all(_num(v) for v in sev.values()))))
    if k == 'markdown':
        return set(c) <= {'kind', 'content'} and _text(c.get('content'), 20000)
    if k == 'history':
        e = c.get('entities')
        return (set(c) <= {'kind', 'title', 'hours', 'entities'} and _text(c.get('title', 'x'), 80) and isinstance(c.get('hours', 24), int) and not isinstance(c.get('hours', 24), bool)
                and 1 <= c.get('hours', 24) <= 720 and isinstance(e, list) and 1 <= len(e) <= 12 and all(_entity(x) for x in e))
    cfg = c.get('config')
    if k == 'table':
        return set(c) == {'kind', 'config'} and isinstance(cfg, dict) and _entity(cfg.get('entity')) and 'type' not in cfg and len(json.dumps(cfg).encode()) <= 64 * 1024
    return set(c) == {'kind', 'config'} and isinstance(cfg, dict) and isinstance(cfg.get('type'), str) and bool(re.fullmatch(r'[a-z][a-z0-9:_-]{0,60}', cfg['type'])) and len(json.dumps(cfg).encode()) <= 64 * 1024


def sections_view_valid(p):
    if not _keys(p, SV_REQ, ('max_columns',)) or not _common(p) or not isinstance(p['sections'], list) or not 1 <= len(p['sections']) <= 20:
        return False
    if not isinstance(p.get('max_columns', 4), int) or isinstance(p.get('max_columns', 4), bool) or not 1 <= p.get('max_columns', 4) <= 4:
        return False
    for s in p['sections']:
        if not isinstance(s, dict) or not {'heading', 'icon', 'cards'} <= set(s) <= {'heading', 'icon', 'cards', 'column_span'}:
            return False
        span = s.get('column_span', 1)
        if not (_text(s['heading'], 80) and ICON.fullmatch(str(s['icon'])) and isinstance(span, int) and not isinstance(span, bool) and 1 <= span <= 4):
            return False
        if not isinstance(s['cards'], list) or not 1 <= len(s['cards']) <= 30 or not all(_card_valid(c) for c in s['cards']):
            return False
    return len(json.dumps(p).encode()) <= MAX_VIEW


def _sv_card(c):
    k = c['kind']
    if k == 'tile':
        out = {'type': 'tile', 'entity': c['entity']}
        for key in ('name', 'icon'):
            if key in c:
                out[key] = c[key]
        return out
    if k == 'gauge':
        out = {'type': 'gauge', 'entity': c['entity'], 'name': c.get('name', c['entity']), 'min': c.get('min', 0), 'max': c.get('max', 100), 'needle': False}
        for key in ('attribute', 'unit', 'severity'):
            if key in c:
                out[key] = c[key]
        return out
    if k == 'markdown':
        return {'type': 'markdown', 'content': c['content']}
    if k == 'history':
        return {'type': 'history-graph', 'title': c.get('title', ''), 'hours_to_show': c.get('hours', 24), 'entities': list(c['entities'])}
    if k == 'table':
        return {'type': 'custom:house-table-card', **c['config']}
    return json.loads(json.dumps(c['config']))


def sections_view_build(p):
    sections = []
    for s in p['sections']:
        sec = {'type': 'grid', 'cards': [_head(s['heading'], s['icon'])] + [_sv_card(c) for c in s['cards']]}
        if s.get('column_span', 1) > 1:
            sec['column_span'] = s['column_span']
        sections.append(sec)
    return {'title': p['title'], 'path': p['path'], 'icon': p['icon'], 'type': 'sections', 'max_columns': p.get('max_columns', 4), 'sections': sections, 'cards': []}


# ---------------------------------------------------------------- zigbee panel (network summary drawn as a floorplan-card SVG)
ZP_REQ = ('title', 'path', 'icon', 'asset_base', 'devices')
ZP_OPT = ('version', 'file_name', 'mapped_on', 'dongle_note', 'base_css', 'footnote')
ZP_LQ = ('lq-good', 'lq-ok', 'lq-weak', 'lq-poor', 'lq-none')
ZP_LABEL = {'lq-good': 'strong', 'lq-ok': 'good', 'lq-weak': 'weak', 'lq-poor': 'poor', 'lq-none': 'none'}


def zigbee_panel_valid(p):
    if not _keys(p, ZP_REQ, ZP_OPT) or not _common(p) or not isinstance(p['devices'], list) or not 1 <= len(p['devices']) <= 300:
        return False
    for d in p['devices']:
        if not isinstance(d, dict) or not set(('name', 'lq')) <= set(d) <= set(('name', 'lq', 'entity', 'relay', 'lqi')):
            return False
        lqi = d.get('lqi')
        if not (_text(d['name'], 80) and d['lq'] in ZP_LQ and isinstance(d.get('relay', False), bool)
                and (d.get('entity') is None or _entity(d['entity']))
                and (lqi is None or (isinstance(lqi, int) and not isinstance(lqi, bool) and 0 <= lqi <= 255))):
            return False
    version = p.get('version', 1)
    return (isinstance(p['asset_base'], str) and bool(ASSET_BASE.fullmatch(p['asset_base'])) and '..' not in p['asset_base']
            and isinstance(version, int) and not isinstance(version, bool) and 0 <= version <= 100000
            and bool(FILE.fullmatch(p.get('file_name', 'zigpanel')))
            and _text(p.get('mapped_on', 'x'), 20) and _text(p.get('dongle_note', 'x'), 80) and _text(p.get('footnote', 'x'), 100)
            and _text(p.get('base_css', ''), 20000, empty=True))


def _esc(v):
    return str(v).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _zp_offline_js(devices):
    pairs = [[d['name'], d['entity']] for d in devices if d.get('entity')]
    return ('var L=' + json.dumps(pairs) + "; var OFF=L.filter(function(x){var s=hass.states[x[1]]; return !s||s.state==='unavailable';})"
            ".map(function(x){return x[0].replace(/\\s+(sensor|motion|occupancy)$/i,'');});"), sorted({x[1] for x in pairs})


def zigbee_panel_assets(p):
    """{file name: text}: the panel SVG and its stylesheet, to be placed under asset_base."""
    W, M = 400, 14
    devs = p['devices']
    n = len(devs)
    relays = sum(1 for d in devs if d.get('relay'))
    cnt = {k: sum(1 for d in devs if d['lq'] == k) for k in ZP_LQ}
    weak = sorted([d for d in devs if d.get('lqi') is not None and d['lq'] != 'lq-none'], key=lambda d: d['lqi'])[:5]
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d 420">' % W,
         '<rect class="card" x="%d" y="8" width="%d" height="404" rx="18"/>' % (M, W - 2 * M),
         '<text class="label" x="%d" y="32">ZIGBEE NETWORK</text>' % (M + 16),
         '<text class="big" x="%d" y="66">%d devices</text>' % (M + 16, n + 1),
         '<text class="sub" x="%d" y="86">%d relays \u25a0 \u00b7 %d battery \u25cf \u00b7 %s</text>' % (M + 16, relays, n - relays, _esc(p.get('dongle_note', 'dongle \u25c6'))),
         '<g id="zp_pill" class="pill ok"><rect x="%d" y="44" width="104" height="26" rx="13"/><text id="zp_pill_t" x="%d" y="61" text-anchor="middle"></text></g>' % (W - M - 120, W - M - 68),
         '<text class="label" x="%d" y="118">SIGNAL WHEN MAPPED</text><text class="sub" x="%d" y="118" text-anchor="end">%s</text>' % (M + 16, W - M - 16, _esc(p.get('mapped_on', '')))]
    x, bw, lx = M + 16, W - 2 * M - 32, M + 16
    for k in ZP_LQ:
        if cnt[k]:
            w = bw * cnt[k] / n
            o.append('<rect class="seg %s" x="%.1f" y="128" width="%.1f" height="18" rx="5"/>' % (k, x, max(w - 2, 1), ))
            x += w
    for k in ZP_LQ:
        if cnt[k]:
            o.append('<circle class="dot %s" cx="%d" cy="160" r="4"/><text class="leg" x="%d" y="164">%d %s</text>' % (k, lx + 4, lx + 12, cnt[k], ZP_LABEL[k]))
            lx += 70
    o.append('<text class="label" x="%d" y="196">OFFLINE NOW</text>' % (M + 16))
    o.append('<text id="zp_off" class="offl" x="%d" y="216"></text><text id="zp_off2" class="offl" x="%d" y="232"></text>' % (M + 16, M + 16))
    o.append('<text class="label" x="%d" y="266">WEAKEST LINKS</text>' % (M + 16))
    for i, d in enumerate(weak):
        y = 290 + i * 20
        nm = d['name'] if len(d['name']) <= 26 else d['name'][:25] + '\u2026'
        f = max(0.03, d['lqi'] / 255)
        o.append('<text class="wn" x="%d" y="%d">%s</text><rect class="wtrack" x="%d" y="%d" width="130" height="10" rx="5"/>'
                 '<rect class="wbar %s" x="%d" y="%d" width="%.1f" height="10" rx="5"/><text class="wv" x="%d" y="%d" text-anchor="end">%d</text>' % (
                     M + 16, y, _esc(nm), M + 200, y - 9, d['lq'], M + 200, y - 9, 130 * f, W - M - 16, y, d['lqi']))
    o.append('<text class="sub" x="%d" y="%d">%s</text>' % (M + 16, 290 + 5 * 20 + 8, _esc(p.get('footnote', 'Re-map for fresh signal readings.'))))
    o.append('</svg>')
    css = (p.get('base_css', '') + ZP_CSS)
    return {p.get('file_name', 'zigpanel') + '.svg': '\n'.join(o), p.get('file_name', 'zigpanel') + '.css': css}


ZP_CSS = """
rect.card { fill: var(--cardbg); stroke: var(--line); stroke-width: 1; }
.label { font-size: 11px; font-weight: 800; letter-spacing: 1.6px; fill: var(--muted); }
.big { font-size: 30px; font-weight: 800; letter-spacing: -.8px; }
.sub { font-size: 11px; fill: var(--muted); }
.pill rect { fill: var(--house-ok,var(--success-color,#30a46c)); } .pill.bad rect { fill: var(--house-bad,var(--error-color,#e5484d)); } .pill text { font-size: 12px; font-weight: 800; fill: #fff; }
.seg.lq-good, .dot.lq-good, .wbar.lq-good { fill: var(--house-ok,var(--success-color,#30a46c)); } .seg.lq-ok, .dot.lq-ok, .wbar.lq-ok { fill: var(--house-warn,var(--warning-color,#a3b818)); }
.seg.lq-weak, .dot.lq-weak, .wbar.lq-weak { fill: var(--house-warn,var(--warning-color,#f08c2e)); } .seg.lq-poor, .dot.lq-poor, .wbar.lq-poor { fill: var(--house-bad,var(--error-color,#e5484d)); }
.seg.lq-none, .dot.lq-none { fill: var(--house-muted,var(--secondary-text-color,#9e9e9e)); }
.leg { font-size: 11px; font-weight: 600; }
.offl { font-size: 12.5px; font-weight: 700; fill: var(--house-bad,var(--error-color,#d9443a)); } .offl.okc { fill: var(--house-ok,var(--success-color,#30a46c)); }
.wn { font-size: 12px; font-weight: 600; }
.wtrack { fill: var(--soft); }
.wv { font-size: 12px; font-weight: 800; }
"""


def zigbee_panel_rules(p):
    off, ents = _zp_offline_js(p['devices'])

    def rule(el, svc, body):
        return {'element': el, 'tap_action': False, 'entities': ents, 'state_action': {'action': 'call-service', 'service': svc, 'service_data': '>\n' + off + ' ' + body}}
    return [rule('zp_pill', 'floorplan.class_set', "return OFF.length?'pill bad':'pill ok';"),
            rule('zp_pill_t', 'floorplan.text_set', "return OFF.length?OFF.length+' offline':'all online';"),
            rule('zp_off', 'floorplan.text_set', "var t=OFF.slice(0,3).join(' \\u00b7 '); return OFF.length?t:'\\u2713 Everything is connected';"),
            rule('zp_off2', 'floorplan.text_set', "return OFF.length>3?OFF.slice(3,6).join(' \\u00b7 ')+(OFF.length>6?' \\u2026':''):'';"),
            rule('zp_off', 'floorplan.class_set', "return OFF.length?'offl':'offl okc';")]


def zigbee_panel_build(p):
    name, version = p.get('file_name', 'zigpanel'), p.get('version', 1)
    card = {'type': 'custom:floorplan-card', 'full_height': False, 'grid_options': {'columns': 'full'},
            'config': {'image': {'location': '%s/%s.svg?v=%d' % (p['asset_base'], name, version), 'cache': False},
                       'stylesheet': {'location': '%s/%s.css?v=%d' % (p['asset_base'], name, version), 'cache': False}, 'rules': zigbee_panel_rules(p)}}
    return {'title': p['title'], 'path': p['path'], 'icon': p['icon'], 'type': 'sections', 'max_columns': 4,
            'sections': [{'type': 'grid', 'column_span': 4, 'cards': [card]}], 'cards': []}


GENERATORS = {'assets': (assets_valid, assets_build), 'family': (family_valid, family_build), 'spend': (spend_valid, spend_build),
              'share': (share_valid, share_build), 'static_view': (static_valid, static_build),
              'recipes': (recipes_valid, recipes_build), 'meal_plan': (meal_plan_valid, meal_plan_build),
              'games': (games_valid, games_build), 'heating_tabs': (heating_tabs_valid, heating_tabs_build),
              'sections_view': (sections_view_valid, sections_view_build),
              'zigbee_panel': (zigbee_panel_valid, zigbee_panel_build),
              'heat_panel': (panels_gen.heat_valid, panels_gen.heat_build),
              'energy_panel': (panels_gen.energy_valid, panels_gen.energy_build)}

# generators whose view needs SVG/CSS files placed under asset_base
ASSET_BUILDERS = {'zigbee_panel': zigbee_panel_assets, 'heat_panel': panels_gen.heat_assets, 'energy_panel': panels_gen.energy_assets}


def validate(value):
    """True only for a config in the documented shape. Every generator present must be valid."""
    if not isinstance(value, dict) or set(value) != {'generators'} or not isinstance(value['generators'], dict) or not value['generators']:
        return False
    for name, params in value['generators'].items():
        if name not in GENERATORS or not GENERATORS[name][0](params):
            return False
    return len(json.dumps(value, ensure_ascii=False).encode('utf-8')) <= MAX_BYTES


def build(value, name):
    """Return the view dict for one generator. Raises ValueError on an invalid config or unknown name."""
    if not validate(value) or name not in value['generators']:
        raise ValueError('Invalid dashboard config')
    return GENERATORS[name][1](value['generators'][name])


def assets(value, name):
    """{file name: text} for one panel generator. Raises ValueError when it has no files or the config is invalid."""
    if name not in ASSET_BUILDERS or not validate(value) or name not in value['generators']:
        raise ValueError('No files for that generator')
    return ASSET_BUILDERS[name](value['generators'][name])


def paths(value):
    """view path per generator, for the status line."""
    out = {}
    for n in value['generators']:
        v = build(value, n)
        out[n] = v['path'] if 'path' in v else ','.join(x['path'] for x in v['views'])
    return out


class DashboardConfig:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()

    def read(self):
        try:
            if self.path.stat().st_size > MAX_BYTES:
                return None
            value = json.loads(self.path.read_text(encoding='utf-8'))
            return value if validate(value) else None
        except (OSError, ValueError, TypeError):
            return None

    def save(self, value):
        if not validate(value):
            raise ValueError('Invalid dashboard config')
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix='.dashgen-', dir=self.path.parent)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump(value, f, ensure_ascii=False)
                os.replace(tmp, self.path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
