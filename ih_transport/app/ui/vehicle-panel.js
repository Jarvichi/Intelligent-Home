/* One renderer for every adapter implementing the IH vehicle contract. */
(() => {
  'use strict';
  let selected = '', root = null, lastCars = [], lastSignature = '', busy = false;
  const labels={battery:'Battery',fuel:'Fuel',range:'Range',odometer:'Odometer',location:'Location',charging:'Charging',lock_state:'Lock status',doors:'Doors',windows:'Windows',boot:'Boot',bonnet:'Bonnet',cable:'Cable',charge_limit:'Charge limit',time_to_full:'Time to full',voltage_12v:'12V battery',service_due:'Service due',oil_level:'Oil level',tyre_fl:'Front left',tyre_fr:'Front right',tyre_rl:'Rear left',tyre_rr:'Rear right'};
  const actionNames={lock:'Lock',unlock:'Unlock',preheat:'Preheat',cool:'Cool'};
  function node(tag,value,cls){const n=document.createElement(tag);if(value!=null)n.textContent=String(value);if(cls)n.className=cls;return n;}
  function value(metric){return metric ? [metric.state,metric.unit].filter(Boolean).join(' ') : '—';}
  async function action(button, action, message) {
    if(busy)return; busy=true;button.disabled=true;message.textContent='Sending…';
    try {
      const hass=window.top.document.querySelector('home-assistant')?.hass;
      if(!hass)throw new Error('Home Assistant is unavailable.');
      await hass.callService(action.domain,action.service,{entity_id:action.entity});
      message.textContent='Command sent.';
    } catch (_) { message.textContent='Could not send the command.'; }
    finally {busy=false;button.disabled=false;}
  }
  function gauge(metric, fuelType){
    const box=node('div',null,'vehicle-gauge');const raw=metric ? Number(metric.state) : NaN;
    const circle=document.createElementNS('http://www.w3.org/2000/svg','svg');circle.setAttribute('viewBox','0 0 120 70');circle.setAttribute('role','img');circle.setAttribute('aria-label',(fuelType==='electric'?'Battery':'Fuel')+' '+value(metric));
    const arc=(cls)=>{const path=document.createElementNS('http://www.w3.org/2000/svg','path');path.setAttribute('d','M 10 60 A 50 50 0 0 1 110 60');path.setAttribute('class',cls);return path;};
    circle.append(arc('vehicle-gauge-track'));
    if(Number.isFinite(raw)){const fill=arc('vehicle-gauge-fill');fill.setAttribute('pathLength','100');fill.setAttribute('stroke-dasharray',Math.max(0,Math.min(100,raw))+' 100');circle.append(fill);}
    box.append(circle,node('strong',Number.isFinite(raw)?Math.round(raw)+'%':'—'),node('span',fuelType==='electric'?'Battery':'Fuel','muted'));return box;
  }
  function isStale(car){const timestamp=Date.parse(car.updated_at);return !Number.isFinite(timestamp)||Date.now()-timestamp>car.valid_for_seconds*1000;}
  function render(car){
    const card=node('article',null,'card vehicle-card'), header=node('div',null,'vehicle-header');
    const stale=isStale(car);
    header.append(node('h3',car.name)); if(car.plate)header.append(node('span',car.plate,'vehicle-plate')); const badges=node('div',null,'vehicle-badges'); if(car.fixture)badges.append(node('span','Sample data','badge')); if(stale)badges.append(node('span','Unavailable','badge')); header.append(badges); card.append(header);
    const m=car.metrics || {};
    if(m.image?.picture){const image=node('img');image.className='vehicle-image';image.src=m.image.picture;image.alt=car.name;card.append(image);}
    const overview=node('div',null,'vehicle-overview'), stats=node('div',null,'vehicle-stats');
    const level=m.battery||m.fuel; const showGauge=level && level.unit === '%';
    for(const key of [...(showGauge?[]:['battery','fuel']),'range','odometer','location','charging','lock_state','doors','windows','boot','bonnet','cable','charge_limit','time_to_full','voltage_12v','service_due','oil_level'])if(m[key]){const entry=node('div',null,'vehicle-stat');entry.append(node('span',labels[key],'muted'),node('strong',value(m[key])));if(m[key].updated && Date.now()-Date.parse(m[key].updated)>86400000) {const last=new Date(m[key].updated);if(!Number.isNaN(last.valueOf()))entry.append(node('span','As of '+last.toLocaleString(),'muted'));}if(key==='location' && Number.isFinite(m[key].latitude) && Number.isFinite(m[key].longitude))entry.append(node('span',m[key].latitude.toFixed(5)+', '+m[key].longitude.toFixed(5),'muted'));stats.append(entry);}
    if(!stats.children.length && !showGauge)stats.append(node('p','No vehicle readings available yet.','muted'));
    overview.append(stats);if(showGauge)overview.append(gauge(level,m.battery?'electric':car.fuel_type));card.append(overview);
    const tyres=['tyre_fl','tyre_fr','tyre_rl','tyre_rr'];if(tyres.some(key=>m[key]) || m.top_image?.picture){const section=node('section',null,'vehicle-section');section.append(node('h4','Tyres'));const wrap=node('div',null,'vehicle-tyres');if(m.top_image?.picture){const img=node('img');img.src=m.top_image.picture;img.alt='';wrap.append(img);}const grid=node('div',null,'vehicle-tyre-grid');for(const key of tyres){const cell=node('div');cell.append(node('span',labels[key],'muted'),node('strong',value(m[key])));grid.append(cell);}wrap.append(grid);section.append(wrap);card.append(section);}
    if(Array.isArray(m.history?.rows) && m.history.rows.length){
      const section=node('section',null,'vehicle-section'); section.append(node('h4','Recent charging or fuel history'));
      const list=node('div',null,'vehicle-history');
      for(const item of m.history.rows.slice(0,20)){
        const row=node('div',null,'vehicle-history-row');
        const summary=[item.t||item.date,item.p||item.label,item.kwh!=null?item.kwh+' kWh':item.litres!=null?item.litres+' L':''].filter(Boolean).join(' · ');
        const cost=item.cost || (item.cost_gbp!=null ? '£'+Number(item.cost_gbp).toFixed(2) : '');
        row.append(node('span',summary||'Session'),node('strong',cost));list.append(row);
      }
      section.append(list);card.append(section);
    }
    if(car.actions?.length && !stale){const section=node('section',null,'vehicle-section'), controls=node('div',null,'vehicle-actions'), message=node('p','','muted');section.append(node('h4','Controls'));for(const command of car.actions){const button=node('button',actionNames[command.id]||command.id,'btn btn-outline');button.type='button';button.onclick=()=>action(button,command,message);controls.append(button);}section.append(controls,message);card.append(section);}
    if(car.updated_at){const date=new Date(car.updated_at);if(!Number.isNaN(date.valueOf()))card.append(node('p','Adapter updated '+date.toLocaleString(),'muted vehicle-updated'));}
    return card;
  }
  function draw(){
    if(!root)return;root.replaceChildren();
    if(!lastCars.length){root.append(node('p','No vehicle add-ons are reporting a car yet. Open a vehicle add-on to set it up.','muted'));return;}
    if(!lastCars.some(car=>car.id===selected))selected=lastCars[0].id;
    const tabs=node('div',null,'vehicle-tabs');tabs.setAttribute('role','tablist');
    for(const car of lastCars){const button=node('button',car.name);button.type='button';button.setAttribute('role','tab');button.setAttribute('aria-selected',String(car.id===selected));button.onclick=()=>{selected=car.id;draw();};tabs.append(button);}
    root.append(tabs,render(lastCars.find(car=>car.id===selected)));
  }
  function redrawIfNeeded(){const signature=JSON.stringify([lastCars,lastCars.map(isStale)]);if(signature!==lastSignature||!root.children.length){lastSignature=signature;draw();}}
  async function refresh(target){
    root=target||root;if(!root)return false;
    try {const response=await fetch('api/cars');const data=await response.json();if(!response.ok||!Array.isArray(data.cars))throw new Error();lastCars=data.cars;redrawIfNeeded();return lastCars.length>0;}
    catch(_){if(lastCars.length)redrawIfNeeded();else root.replaceChildren(node('p','Vehicle information is temporarily unavailable.','muted'));return false;}
  }
  window.IHVehiclePanel={refresh, hasLiveCars:()=>lastCars.some(car=>!car.fixture && !isStale(car)), tick:()=>{if(root && lastCars.length)redrawIfNeeded();}};
})();
