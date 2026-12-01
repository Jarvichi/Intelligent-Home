/* Reuse the signed-in user's Overview / Cars cards and configuration. */
(() => {
  'use strict';
  const resources = {
    'custom:house-cars-card': {tag:'house-cars-card', url:'/local/house-cards/house-car-card.js'},
    'custom:house-table-card': {tag:'house-table-card', url:'/local/house-cards/house-table-card.js'}
  };
  let mounted = false, loading = null, cards = [], templates = [], lastTemplate = 0;
  function findView(config) {
    return (config?.views || []).find(v => v.path === 'cars' || String(v.title || '').toLowerCase() === 'cars');
  }
  function cardConfigs(view) {
    return view.sections ? view.sections.flatMap(section => section.cards || []) : (view.cards || []);
  }
  function home() { return window.top.document.querySelector('home-assistant'); }
  async function ensureResource(resource) {
    const top = window.top;
    if (top.customElements.get(resource.tag)) return;
    await new Promise((resolve, reject) => {
      const script = top.document.createElement('script'); script.type = 'module'; script.src = resource.url;
      script.onload = resolve; script.onerror = () => reject(new Error('The existing car dashboard component could not be loaded.'));
      top.document.head.append(script);
    });
    if (!top.customElements.get(resource.tag)) throw new Error('The existing car dashboard component could not be loaded.');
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
        const configs = cardConfigs(view);
        if (!configs.some(card => card.type === 'custom:house-cars-card')) throw new Error('The Cars dashboard card was not found in Overview.');
        const used = [...new Set(configs.map(card => card.type).filter(type => resources[type]))];
        for (const type of used) await ensureResource(resources[type]);
        const fragment = document.createDocumentFragment(), created = [], nextTemplates = [];
        for (const config of configs) {
          if (resources[config.type]) {
            const card = window.top.document.createElement(resources[config.type].tag);
            card.setConfig(config); card.hass = hass; created.push(card); fragment.append(card);
          } else if (config.type === 'heading') {
            const heading = document.createElement('h3'); heading.className = 'cars-heading'; heading.textContent = config.heading || ''; fragment.append(heading);
          } else if (config.type === 'markdown' && typeof config.content === 'string') {
            const text = document.createElement('p'); text.className = 'cars-summary'; text.textContent = 'Loading charging summary…';
            nextTemplates.push({element:text, template:config.content}); fragment.append(text);
          } else {
            const notice = document.createElement('p'); notice.className = 'muted'; notice.textContent = 'A Cars dashboard card is not yet supported here. Open Overview / Cars to view it.'; fragment.append(notice);
          }
        }
        root.replaceChildren(fragment); cards = created; templates = nextTemplates; mounted = true;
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
    try { const hass = home()?.hass; if (!hass) return; cards.forEach(card => { card.hass = hass; }); updateTemplates(hass); } catch (_) {}
  }
  document.addEventListener('hass-more-info', event => {
    try { home()?.dispatchEvent(new window.top.CustomEvent('hass-more-info', {bubbles:true, composed:true, detail:event.detail})); } catch (_) {}
  });
  window.IHCarsDashboard = {start, refresh, findView, cardConfigs};
})();
