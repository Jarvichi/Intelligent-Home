/* Read-only view of one assistant's journal. Uses the shared ih- elements; every value is rendered with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const filter = $('journal-filter'), list = $('journal-list'), count = $('journal-count'), more = $('journal-more');
  const loading = $('journal-loading'), empty = $('journal-empty'), error = $('journal-error');
  if (!list) return;
  const KINDS = { noticing: 'Noticing', poem: 'Poem', 'changed my mind': 'Changed my mind', other: 'Other' };
  const PAGE = 20;
  let all = [], shown = PAGE, query = { search: '', kind: '' };
  filter.fields = [{ key: 'kind', label: 'Kind', options: Object.entries(KINDS).map(([value, label]) => ({ value, label })) }];

  function day(iso) {
    const d = new Date(iso + 'T12:00:00');
    return isNaN(d) ? iso : d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
  }

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function render() {
    const needle = query.search.trim().toLowerCase();
    const hits = all.filter((e) => (!query.kind || e.kind === query.kind) && (!needle || e.text.toLowerCase().includes(needle)));
    list.replaceChildren(...hits.slice(0, shown).map((e) => {
      const row = el('article', 'journal-entry');
      row.appendChild(el('h3', 'ih-metadata', `${day(e.day)}, ${e.time} · ${KINDS[e.kind] || e.kind}`));
      row.appendChild(el('p', 'journal-text', e.text));
      return row;
    }));
    const noun = all.length === 1 ? 'entry' : 'entries';
    count.textContent = hits.length === all.length ? `${all.length} ${noun}` : `Showing ${hits.length} of ${all.length} ${noun}`;
    count.hidden = !all.length;
    filter.hidden = !all.length;
    empty.hidden = all.length > 0;
    more.hidden = hits.length <= shown;
  }

  async function load() {
    loading.hidden = false;
    error.hidden = empty.hidden = true;
    try {
      const rows = [];
      let before = null;
      do {
        const r = await fetch(base + 'api/journal' + (before ? '?before=' + encodeURIComponent(before) : ''), { cache: 'no-store' });
        const j = await r.json();
        if (!r.ok || !Array.isArray(j.entries)) throw new Error('journal');
        rows.push(...j.entries);
        before = j.next_before;
      } while (before);
      all = rows;
      render();
    } catch (e) {
      error.hidden = false;
      filter.hidden = count.hidden = more.hidden = true;
      list.replaceChildren();
    }
    loading.hidden = true;
  }

  filter.addEventListener('ih-filter', (ev) => {
    query = { search: ev.detail.search || '', kind: KINDS[ev.detail.kind] ? ev.detail.kind : '' };
    shown = PAGE;
    render();
  });
  more.addEventListener('click', () => { shown += PAGE; render(); });
  error.addEventListener('retry', load);
  load();
})();
