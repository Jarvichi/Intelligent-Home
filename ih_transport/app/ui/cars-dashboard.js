/* Reuse the signed-in user's Overview / Cars cards and configuration. */
(() => {
  'use strict';
  const resources = {
    'custom:house-cars-card': {tag:'house-cars-card', url:'/local/house-cards/house-car-card.js'},
    'custom:house-table-card': {tag:'house-table-card', url:'/local/house-cards/house-table-card.js'}
  };
  let mounted = false, loading = null, cards = [], templates = [], lastTemplate = 0, charging = null;
  function findView(config) {
    return (config?.views || []).find(v => v.path === 'cars' || String(v.title || '').toLowerCase() === 'cars');
  }
  function cardConfigs(view) {
    return view.sections ? view.sections.flatMap(section => section.cards || []) : (view.cards || []);
  }
  function home() { return window.top.document.querySelector('home-assistant'); }
  async function ensureResource(resource) {
    // Cards need to be registered in the ingress document: their shadow DOM
    // creates nested custom elements using that document's registry.
    if (window.customElements.get(resource.tag)) return;
    await new Promise((resolve, reject) => {
      const script = document.createElement('script'); script.type = 'module'; script.src = resource.url;
      script.onload = resolve; script.onerror = () => reject(new Error('The existing car dashboard component could not be loaded.'));
      document.head.append(script);
    });
    if (!window.customElements.get(resource.tag)) throw new Error('The existing car dashboard component could not be loaded.');
  }
  function ensureCardContainer() {
    if (window.customElements.get('ha-card')) return;
    window.customElements.define('ha-card', class extends HTMLElement {
      constructor() {
        super();
        const shadow = this.attachShadow({mode:'open'});
        const style = document.createElement('style'); style.textContent = ':host{display:block;box-sizing:border-box}';
        shadow.append(style, document.createElement('slot'));
      }
    });
  }
  function chargeTotals(state, now = new Date()) {
    const attrs = state?.attributes;
    if (!attrs || !Array.isArray(attrs.rows) || attrs.n == null || attrs.n === '' || !Number.isInteger(Number(attrs.n)) || Number(attrs.n) !== attrs.rows.length) return null;
    const month = now.getFullYear() * 12 + now.getMonth(), totals = {month:0, previous:0, year:0, all:0};
    for (const row of attrs.rows) {
      const date = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(row.t || ''));
      const cost = typeof row.cost === 'number' ? row.cost : Number(String(row.cost || '').replace(/[£,\s]/g,''));
      if (!date || !Number.isFinite(cost) || row.cost == null || row.cost === '') return null;
      const year = Number(date[1]), m = Number(date[2]);
      if (m < 1 || m > 12) return null;
      const index = year * 12 + m - 1;
      totals.all += cost;
      if (year === now.getFullYear()) totals.year += cost;
      if (index === month) totals.month += cost;
      if (index === month - 1) totals.previous += cost;
    }
    return totals;
  }
  function renderCharging(hass) {
    if (!charging) return;
    const values = chargeTotals(hass.states?.[charging.entity]);
    charging.element.replaceChildren();
    if (!values) {
      const note = document.createElement('p'); note.className = 'muted';
      note.textContent = 'Complete charging totals are unavailable: the source only provides the latest sessions.';
      charging.element.append(note); return;
    }
    const grid = document.createElement('div'); grid.className = 'charging-totals';
    for (const [label, key] of [['This month','month'],['Last month','previous'],['This year','year'],['All time','all']]) {
      const item = document.createElement('div'); item.className = 'charging-total';
      const heading = document.createElement('span'); heading.textContent = label;
      const value = document.createElement('strong'); value.textContent = new Intl.NumberFormat('en-GB', {style:'currency', currency:'GBP'}).format(values[key]);
      item.append(heading, value); grid.append(item);
    }
    const note = document.createElement('p'); note.className = 'muted'; note.textContent = 'Totals use the recorded charging sessions.';
    charging.element.append(grid, note);
  }
  function addText(element, text) {
    const parts = String(text).split(/\*\*(.*?)\*\*/g);
    parts.forEach((part, i) => { if (i % 2) { const strong = document.createElement('strong'); strong.textContent = part; element.append(strong); } else element.append(document.createTextNode(part)); });
  }
  async function updateTemplates(hass, force = false) {
    if (!force && Date.now() - lastTemplate < 60000) return;
    lastTemplate = Date.now();
    await Promise.all(templates.map(async ({element, template}) => {
      try { const value = await hass.callApi('POST', 'template', {template}); element.replaceChildren(); addText(element, value); }
      catch (_) { element.textContent = 'Charging summary is temporarily unavailable.'; }
    }));
  }
  function dashboardCards(view) {
    // The Polestar vehicle is already in the main cars card. The old
    // standalone table uses a separate data source and would duplicate it.
    const result = [];
    for (const section of view.sections || [{cards:view.cards || []}]) {
      let skip = false;
      for (const card of section.cards || []) {
        if (card.type === 'heading') skip = /^polestar(?:\s+2)?$/i.test(String(card.heading || '').trim());
        if (!skip) result.push(card);
      }
    }
    return result;
  }
  async function start(root) {
    if (mounted) return;
    if (loading) return loading;
    loading = Promise.resolve().then(async () => {
      root.textContent = 'Loading your Cars dashboard…';
      try {
        const hass = home()?.hass;
        if (!hass) throw new Error('Open Transport inside Home Assistant to display your Cars dashboard.');
        const config = await hass.callWS({type:'lovelace/config'});
        const view = findView(config);
        if (!view) throw new Error('The Cars view was not found in Overview.');
        const configs = dashboardCards(view);
        if (!configs.some(card => card.type === 'custom:house-cars-card')) throw new Error('The Cars dashboard card was not found in Overview.');
        const used = [...new Set(configs.map(card => card.type).filter(type => resources[type]))];
        ensureCardContainer();
        for (const type of used) await ensureResource(resources[type]);
        const fragment = document.createDocumentFragment(), created = [], nextTemplates = [];
        let isCharging = false, nextCharging = null;
        for (const config of configs) {
          if (resources[config.type]) {
            if (isCharging && config.type === 'custom:house-table-card' && config.entity && !nextCharging) {
              const summary = document.createElement('div'); fragment.append(summary); nextCharging = {element:summary, entity:config.entity};
            }
            const card = document.createElement(resources[config.type].tag);
            card.setConfig(config); card.hass = hass; created.push(card); fragment.append(card);
          } else if (config.type === 'heading') {
            isCharging = /charging history/i.test(config.heading || '');
            const heading = document.createElement('h3'); heading.className = 'cars-heading'; heading.textContent = config.heading || ''; fragment.append(heading);
          } else if (config.type === 'markdown' && typeof config.content === 'string') {
            const text = document.createElement('p'); text.className = 'cars-summary'; text.textContent = 'Loading charging summary…';
            nextTemplates.push({element:text, template:config.content}); fragment.append(text);
          } else {
            const notice = document.createElement('p'); notice.className = 'muted'; notice.textContent = 'A Cars dashboard card is not yet supported here. Open Overview / Cars to view it.'; fragment.append(notice);
          }
        }
        root.replaceChildren(fragment); cards = created; templates = nextTemplates; charging = nextCharging; mounted = true;
        renderCharging(hass);
        await updateTemplates(hass, true);
      } catch (error) {
        root.replaceChildren(); const message = document.createElement('p'); message.className='muted'; message.textContent = error.message || 'The Cars dashboard is unavailable.';
        const retry = document.createElement('button'); retry.type='button'; retry.className='btn btn-outline'; retry.textContent='Try again'; retry.onclick=() => start(root);
        root.append(message,retry);
      } finally { loading = null; }
    });
    return loading;
  }
  function refresh() {
    if (!mounted) return;
    try { const hass = home()?.hass; if (!hass) return; cards.forEach(card => { card.hass = hass; }); renderCharging(hass); updateTemplates(hass); } catch (_) {}
  }
  document.addEventListener('hass-more-info', event => {
    try { home()?.dispatchEvent(new window.top.CustomEvent('hass-more-info', {bubbles:true, composed:true, detail:event.detail})); } catch (_) {}
  });
  window.IHCarsDashboard = {start, refresh, findView, cardConfigs, chargeTotals, ensureResource, ensureCardContainer, dashboardCards};
})();
