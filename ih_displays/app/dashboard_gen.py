"""Dashboard view generators driven by an admin-imported config.

The generic code ships with the add-on. Everything house specific (entity ids, titles, view paths, images)
lives in one JSON config stored in the add-on's private data folder, imported and edited from the admin page.
This module only builds dashboard JSON (Lovelace views). It never deploys and never talks to Home Assistant.

Config shape: {"generators": {"<name>": {...params...}}}. Names: assets, family, spend, share, static_view.
"""
import base64
import binascii
import json
import os
import re
import tempfile
import threading
from pathlib import Path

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


GENERATORS = {'assets': (assets_valid, assets_build), 'family': (family_valid, family_build), 'spend': (spend_valid, spend_build),
              'share': (share_valid, share_build), 'static_view': (static_valid, static_build)}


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


def paths(value):
    """view path per generator, for the status line."""
    return {n: build(value, n)['path'] for n in value['generators']}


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
