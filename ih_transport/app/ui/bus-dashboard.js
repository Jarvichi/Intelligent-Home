/* Present the existing Transport dashboard using the signed-in HA session. */
(() => {
  'use strict';
  let loading = null, mounted = false, updates = [], templates = [], lastTemplate = 0, pending = [];
  function home() { return window.top.document.querySelector('home-assistant'); }
  function text(tag, value, cls) { const el = document.createElement(tag); if (value != null) el.textContent = String(value); if (cls) el.className = cls; return el; }
  function visible(config, hass) {
    return (config.visibility || []).every(rule => {
      if (rule.condition !== 'state') return true;
      const state = hass.states?.[rule.entity]?.state;
      if ('state' in rule && state !== rule.state) return false;
      if ('state_not' in rule && state === rule.state_not) return false;
      return true;
    });
  }
  function moreInfo(id) {
    try { home()?.dispatchEvent(new window.top.CustomEvent('hass-more-info', {bubbles:true,composed:true,detail:{entityId:id}})); } catch (_) {}
  }
  function bindVisibility(element, config) { updates.push(hass => { element.hidden = !visible(config,hass); }); }
  function addMarkdown(element, value) {
    element.replaceChildren();
    String(value).split(/\*\*(.*?)\*\*/gs).forEach((part, i) => { if (i % 2) element.append(text('strong',part)); else element.append(document.createTextNode(part)); });
  }
  async function updateTemplates(hass, force = false) {
    if (!force && Date.now()-lastTemplate < 60000) return;
    lastTemplate = Date.now();
    await Promise.all(templates.map(async item => {
      try { addMarkdown(item.element, await hass.callApi('POST','template',{template:item.template})); }
      catch (_) { item.element.textContent = 'This information is temporarily unavailable.'; }
    }));
  }
  function tile(config) {
    const button = text('button',null,'card bus-tile'); button.type='button';
    const heading = text('span', config.name || 'Bus status','muted'), state=text('strong','—');
    button.append(heading,state); button.onclick=()=>moreInfo(config.entity); bindVisibility(button,config);
    updates.push(hass => { state.textContent = hass.states?.[config.entity]?.state || 'Unavailable'; });
    return button;
  }
  function entitiesCard(config) {
    const card = text('section',null,'card bus-entities');
    if (config.title) card.append(text('h4',config.title));
    bindVisibility(card,config);
    for (const item of config.entities || []) {
      const field = typeof item === 'string' ? {entity:item} : item;
      if (!field || !field.entity) continue;
      const row = text('div',null,'bus-entity-row');
      const name = text('span',field.name || field.entity,'bus-entity-label'); row.append(name);
      const domain = field.entity.split('.')[0];
      if (field.type === 'button' || domain === 'script') {
        const button=text('button',field.action_name || 'Run','btn btn-outline'); button.type='button';
        button.onclick=async()=>{ button.disabled=true; try { await Promise.all(pending); await home().hass.callService('script','turn_on',{entity_id:field.entity}); } catch (_) { note.textContent='Could not run this action.'; } finally { button.disabled=false; } };
        const note=text('span','','muted'); row.append(button,note);
      } else if (domain === 'input_select' && field.type !== 'attribute') {
        const select=document.createElement('select'); select.setAttribute('aria-label',field.name || field.entity);
        select.onchange=()=>{const request=Promise.resolve(home().hass.callService('input_select','select_option',{entity_id:field.entity,option:select.value})); pending.push(request); request.catch(()=>{note.textContent='Could not save this selection.';}).finally(()=>{pending=pending.filter(p=>p!==request);});};
        const note=text('span','','muted'); row.append(select,note);
        updates.push(hass=>{ const state=hass.states?.[field.entity], opts=state?.attributes?.options || []; const signature=JSON.stringify(opts); if(select.dataset.options!==signature){select.replaceChildren(); for(const value of opts){const option=text('option',value);option.value=value;select.append(option);}select.dataset.options=signature;} if(document.activeElement!==select && state) select.value=state.state; select.disabled=!state; });
      } else if (domain === 'input_text' && field.type !== 'attribute') {
        const input=document.createElement('input'); input.setAttribute('aria-label',field.name || field.entity);
        input.onchange=()=>{const request=Promise.resolve(home().hass.callService('input_text','set_value',{entity_id:field.entity,value:input.value})); pending.push(request); request.catch(()=>{note.textContent='Could not save this value.';}).finally(()=>{pending=pending.filter(p=>p!==request);});};
        const note=text('span','','muted'); row.append(input,note);
        updates.push(hass=>{const state=hass.states?.[field.entity];if(document.activeElement!==input && state) input.value=state.state;input.disabled=!state;});
      } else {
        const value=text('span','—','bus-entity-value'); row.append(value);
        updates.push(hass=>{const state=hass.states?.[field.entity];const v=field.type === 'attribute' ? state?.attributes?.[field.attribute] : state?.state;value.textContent=v == null || v === '' ? '—' : String(v);if (!field.name && state?.attributes?.friendly_name) name.textContent=state.attributes.friendly_name;});
      }
      card.append(row);
    }
    return card;
  }
  function markdown(config) {
    const element=text('div','Loading…','card bus-markdown'); bindVisibility(element,config);
    templates.push({element,template:config.content || ''}); return element;
  }
  function weekdaySortConfig(config) {
    if (!Array.isArray(config.rows) || !Array.isArray(config.columns)) return config;
    const days = {mon:1, monday:1, tue:2, tuesday:2, wed:3, wednesday:3, thu:4, thursday:4, fri:5, friday:5, sat:6, saturday:6, sun:7, sunday:7};
    const column = config.columns.find(c => c.key === 'day');
    if (!column || column.sort_by || !config.rows.some(row => days[String(row?.day || '').trim().toLowerCase()])) return config;
    const rows = config.rows.map(row => {
      if (!row || typeof row !== 'object') return row;
      const copy = {...row};
      Object.defineProperty(copy, '_ih_weekday_order', {value:days[String(row.day || '').trim().toLowerCase()] || 99, enumerable:false});
      return copy;
    });
    return {...config, rows, columns:config.columns.map(c => c === column ? {...c, sort_by:'_ih_weekday_order'} : c)};
  }
  async function table(config,hass) {
    await IHCarsDashboard.ensureCardContainer();
    await IHCarsDashboard.ensureResource({tag:'house-table-card',url:'/local/house-cards/house-table-card.js'});
    const card=document.createElement('house-table-card'); card.setConfig(weekdaySortConfig(config)); card.hass=hass;
    bindVisibility(card,config); updates.push(current=>{card.hass=current;}); return card;
  }
  async function renderView(view,hass) {
    const panel=text('div',null,'bus-view'); panel.setAttribute('role','tabpanel');
    for (const section of view.sections || [{cards:view.cards || []}]) {
      const group=text('section',null,'bus-section');
      if (section.heading) group.append(text('h3',section.heading));
      for (const config of section.cards || []) {
        if (config.type === 'tile') group.append(tile(config));
        else if (config.type === 'markdown') group.append(markdown(config));
        else if (config.type === 'entities') group.append(entitiesCard(config));
        else if (config.type === 'custom:house-table-card') group.append(await table(config,hass));
        else { const note=text('p','A dashboard card is not yet supported here. Open the Transport dashboard to view it.','muted'); group.append(note); }
      }
      updates.push(() => { group.hidden = !Array.from(group.children).some(child => child.tagName !== 'H3' && !child.hidden); });
      panel.append(group);
    }
    return panel;
  }
  async function start(root) {
    if (mounted) return;
    if (loading) return loading;
    loading=Promise.resolve().then(async()=>{
      root.textContent='Loading the Transport dashboard…';
      try {
        const hass=home()?.hass; if (!hass) throw new Error('Open Transport inside Home Assistant to display the bus dashboard.');
        const dashboards=await hass.callWS({type:'lovelace/dashboards/list'});
        const matches=(Array.isArray(dashboards)?dashboards:[]).filter(d=>String(d.title || '').toLowerCase()==='transport' && d.url_path);
        if(matches.length!==1) throw new Error('Could not find a unique Transport dashboard in Home Assistant.');
        const config=await hass.callWS({type:'lovelace/config',url_path:matches[0].url_path});
        if(!Array.isArray(config.views) || !config.views.length) throw new Error('The Transport dashboard has no views.');
        updates=[];templates=[];pending=[];
        const tabs=text('div',null,'bus-view-tabs'); tabs.setAttribute('role','tablist');
        const panels=[];
        for(const [index,view] of config.views.entries()) {
          const button=text('button',view.title || 'Bus '+(index+1)); button.type='button'; button.setAttribute('role','tab');
          const panel=await renderView(view,hass); panel.id='bus-view-'+index; button.id='bus-view-tab-'+index; button.setAttribute('aria-controls',panel.id); panel.setAttribute('aria-labelledby',button.id);
          button.onclick=()=>{panels.forEach((p,i)=>{p.panel.hidden=i!==index;p.button.setAttribute('aria-selected',String(i===index));});};
          tabs.append(button);panels.push({button,panel});
        }
        root.replaceChildren(tabs,...panels.map(p=>p.panel)); panels[0].button.click(); mounted=true;
        updates.forEach(update=>update(hass)); await updateTemplates(hass,true);
      } catch(error) {
        root.replaceChildren(text('p',error.message || 'The bus dashboard is unavailable.','muted'));
        const retry=text('button','Try again','btn btn-outline');retry.type='button';retry.onclick=()=>start(root);root.append(retry);
      } finally {loading=null;}
    });
    return loading;
  }
  function refresh() {
    if(!mounted)return;
    try {const hass=home()?.hass;if(!hass)return;updates.forEach(update=>update(hass));updateTemplates(hass);}catch(_){}
  }
  window.IHBusDashboard={start,refresh,visible,weekdaySortConfig};
})();
