/* One renderer for every adapter implementing the IH vehicle contract. */
(() => {
  'use strict';
  let selected = '', root = null, lastCars = [], lastSignature = '', busy = false;
  const labels={door_fl:'Door',status:'Status',since_refuel:'Since refuel',oil_change_in:'Oil change in',service_in:'Service in',battery:'Battery',fuel:'Fuel',range:'Range',odometer:'Odometer',location:'Location',charging:'Charging',lock_state:'Lock status',doors:'Doors',windows:'Windows',boot:'Boot',bonnet:'Bonnet',cable:'Cable',charge_limit:'Charge limit',time_to_full:'Time to full',voltage_12v:'12V battery',service_due:'Service due',oil_level:'Oil level',tyre_fl:'Front left',tyre_fr:'Front right',tyre_rl:'Rear left',tyre_rr:'Rear right'};
  const actionNames={lock:'Lock',unlock:'Unlock',preheat:'Preheat',cool:'Cool'};
  function node(tag,value,cls){const n=document.createElement(tag);if(value!=null)n.textContent=String(value);if(cls)n.className=cls;return n;}
  function value(metric){return metric ? [metric.state,metric.unit].filter(Boolean).join(metric.unit==='%'?'':' ') : '—';}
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
  const SVG='http://www.w3.org/2000/svg';
  function svg(tag,attrs,text){const n=document.createElementNS(SVG,tag);for(const k of Object.keys(attrs||{}))n.setAttribute(k,String(attrs[k]));if(text!=null)n.textContent=String(text);return n;}
  const num=(metric)=>{if(!metric||metric.state==null||String(metric.state).trim()==='')return NaN;return Number(metric.state);};
  const fmt=(n)=>String(Math.round(n*10)/10);
  const KM=0.621371, PSI_PER_KPA=0.1450377, PSI_PER_BAR=14.50377;
  // Distances are shown in miles (the old house card did the same): km readings are converted, anything else is left as it is.
  function distance(metric){const n=num(metric);if(!Number.isFinite(n))return null;return (metric.unit||'').toLowerCase()==='km'?Math.round(n*KM):Math.round(n);}
  function miles(metric){const d=distance(metric);return d==null?'—':d.toLocaleString('en-GB')+' mi';}
  function psi(metric){const n=num(metric);if(!Number.isFinite(n))return NaN;const u=(metric.unit||'kPa').toLowerCase();return u==='psi'?n:u==='bar'?n*PSI_PER_BAR:n*PSI_PER_KPA;}
  const isOn=(metric)=>!!metric&&String(metric.state).toLowerCase()==='on';
  const known=(metric)=>!!metric&&metric.state!=null;
  function pair(label,content,metric,warn){const p=node('div',null,'vp-pair'+(warn?' vp-warn':''));if(typeof content==='string'){p.append(node('div',label,'muted vp-lab'),node('div',content,'vp-val'));}else{p.append(node('div',label,'muted vp-lab'),content);}return p;}
  function small(text){return node('small',text,'muted');}
  function gauge(level,limit){
    const box=node('div',null,'vehicle-gauge'), raw=num(level), cx=100, cy=98, r=80;
    const pt=(p,rad)=>{const a=Math.PI*(1-p/100);return [cx+rad*Math.cos(a),cy-rad*Math.sin(a)];};
    const seg=(from,to,cls)=>{const [x1,y1]=pt(from,r),[x2,y2]=pt(to,r);return svg('path',{d:'M'+x1.toFixed(1)+' '+y1.toFixed(1)+' A'+r+' '+r+' 0 0 1 '+x2.toFixed(1)+' '+y2.toFixed(1),class:'vp-seg '+cls});};
    const g=svg('svg',{viewBox:'0 0 200 108',role:'img','aria-label':(level&&level.label||'Level')+' '+(Number.isFinite(raw)?Math.round(raw)+'%':'unknown')});
    g.append(seg(0,30,'vp-red'),seg(30,60,'vp-amber'),seg(60,100,'vp-green'));
    const lim=num(limit);
    if(Number.isFinite(lim)&&lim>=0&&lim<=100){const [x1,y1]=pt(lim,r-11),[x2,y2]=pt(lim,r+11);g.append(svg('line',{x1:x1.toFixed(1),y1:y1.toFixed(1),x2:x2.toFixed(1),y2:y2.toFixed(1),class:'vp-tick'}));}
    if(Number.isFinite(raw)){const v=Math.max(0,Math.min(100,raw)),[nx,ny]=pt(v,r-14);g.append(svg('line',{x1:cx,y1:cy,x2:nx.toFixed(1),y2:ny.toFixed(1),class:'vp-needle'}),svg('circle',{cx:cx,cy:cy,r:6,class:'vp-hub'}));}
    box.append(g,node('div',Number.isFinite(raw)?Math.round(raw)+'%':'—','vp-pct'));return box;
  }
  function isStale(car){const timestamp=Date.parse(car.updated_at);return !Number.isFinite(timestamp)||Date.now()-timestamp>car.valid_for_seconds*1000;}
  // Status lines, in the old card's words: open / closed / locked.
  function statusLines(m,electric){
    const out=[], line=(label,text,warn)=>{const l=node('div',label+': '+text,'vp-line'+(warn?' vp-warn':''));out.push(l);};
    const doorKeys=['door_fl','door_fr','door_rl','door_rr'], windowKeys=['window_fl','window_fr','window_rl','window_rr'];
    const doorOpen=doorKeys.some(k=>isOn(m[k]))||(m.doors&&String(m.doors.state).toLowerCase()==='on');
    let lock='';
    const raw=(m.doors&&String(m.doors.state).toUpperCase())||'';
    if(raw==='LOCKED'||raw==='SECURED')lock='locked';
    else if(m.doors_secured&&known(m.doors_secured))lock=isOn(m.doors_secured)?'locked':'unlocked';
    else if(m.lock_state&&known(m.lock_state)){const t=String(m.lock_state.state).toLowerCase();lock=t==='locked'||t==='secured'||t==='on'?'locked':t==='unlocked'||t==='off'?'unlocked':t.replace(/_/g,' ');}
    else if(raw&&raw!=='ON'&&raw!=='OFF')lock=String(m.doors.state).toLowerCase().replace(/_/g,' ');
    if(doorOpen||lock||doorKeys.some(k=>m[k])||m.doors)line('doors',doorOpen?'open':(lock||'closed'),doorOpen||(!!lock&&lock!=='locked'));
    const wOpen=windowKeys.some(k=>isOn(m[k]))||isOn(m.windows);
    if(wOpen||m.windows||windowKeys.some(k=>m[k]))line('windows',wOpen?'open':'closed',wOpen);
    for(const [key,label] of [['boot','boot'],['bonnet','bonnet']])if(m[key])line(label,isOn(m[key])?'open':'closed',isOn(m[key]));
    if(m.since_refuel&&known(m.since_refuel)){const d=distance(m.since_refuel);line('last fill',d==null?'—':d.toLocaleString('en-GB')+' mi ago',false);}
    else if(m.cable&&electric){const t=String(m.cable.state).toUpperCase();line('cable',t==='CONNECTED'||t==='CHARGING_CABLE_LOCKED'||t==='ON'||t==='PLUGGED'||t==='PLUGGED_IN'?'in':'out',false);}
    return out;
  }
  function minutes(m){const n=Math.round(num(m));if(!(n>0))return '';const h=Math.floor(n/60),r=n%60;return h?h+'h '+(r<10?'0':'')+r+'m':r+'m';}
  function timeToFull(m){
    const t=String((m.status&&m.status.state)||(m.charging&&m.charging.state)||'').toLowerCase(), mins=minutes(m.time_to_full), word=(w)=>{const v=node('div',null,'vp-val');v.append(small(w));return v;};
    if(/finished|complete/.test(t))return word('charged');
    if(/paused/.test(t))return word('paused');
    if(/wait/.test(t))return word('waiting');
    if(mins&&!/not charging/.test(t))return node('div',mins,'vp-val');
    if(/starting/.test(t))return word('starting');
    return word('not charging');
  }
  function twelveVolt(metric){
    const v=num(metric);if(!Number.isFinite(v))return null;
    const word=v>=12.4?'good':v>=12.0?'low':'very low', box=node('div',null,'vp-val'+(v>=12.4?'':v>=12.0?' vp-warn':' vp-bad'));
    box.append(node('span',word),' ',small(fmt(v)+' V'));return box;
  }
  function tyres(m){
    const keys=['fl','fr','rl','rr'];
    const section=node('div',null,'vp-tyres-wrap'), wrap=node('div',null,'vp-tyres');
    const photo=m.top_image&&m.top_image.picture;
    const g=svg('svg',{viewBox:'0 0 200 190',class:photo?'vp-tyre-svg vp-over':'vp-tyre-svg',role:'img','aria-label':'Tyre pressures in PSI'});
    if(photo){const img=node('img',null,'vp-tyre-photo');img.src=photo;img.alt='';wrap.append(img);}
    else{for(const [x,y] of [[51,38],[140,38],[51,122],[140,122]])g.append(svg('rect',{x:x,y:y,width:9,height:30,rx:4,class:'vp-wheel'}));g.append(svg('rect',{x:60,y:14,width:80,height:162,rx:24,class:'vp-body'}),svg('path',{d:'M76 66 L124 66 L132 94 L68 94 Z',class:'vp-body'}),svg('rect',{x:72,y:98,width:56,height:38,rx:9,class:'vp-body'}));}
    const pos={fl:[14,22],fr:[186,22],rl:[14,150],rr:[186,150]};let target=NaN;
    for(const k of keys){
      const cur=psi(m['tyre_'+k]), tg=psi(m['tyre_target_'+k]);if(Number.isFinite(tg)&&!Number.isFinite(target))target=tg;
      const ratio=Number.isFinite(cur)&&Number.isFinite(tg)&&tg>0?cur/tg:1, cls=ratio<0.8?'vp-bad':ratio<0.9?'vp-warn':'';
      const [x,y]=pos[k], anchor=k==='fl'||k==='rl'?'start':'end';
      const label=svg('g',{class:'vp-tyre '+cls,'text-anchor':anchor});
      label.append(svg('text',{x:x,y:y,class:'vp-psi'},Number.isFinite(cur)?Math.round(cur):'—'),svg('text',{x:x,y:y+14,class:'vp-psi-unit'},'PSI'));g.append(label);
    }
    wrap.append(g);section.append(wrap);if(Number.isFinite(target))section.append(node('div','target '+Math.round(target)+' PSI','vp-target'));return section;
  }
  const days=(n)=>n>=60?'in about '+Math.round(n/30)+' months ('+Math.round(n)+' days)':'in '+Math.round(n)+' days';
  function maintenance(m){
    const service=m.service_in||m.service_due, sv=num(service), oc=num(m.oil_change_in), ol=num(m.oil_level);
    const serviceText=service&&known(service)&&!Number.isFinite(sv);
    if(!Number.isFinite(sv)&&!Number.isFinite(oc)&&!Number.isFinite(ol)&&!serviceText)return null;
    const box=node('div',null,'vp-box');box.append(node('div','maintenance','muted vp-t'));
    if(Number.isFinite(sv))box.append(node('div','service '+days(sv),'vp-l1'));else if(serviceText)box.append(node('div','service '+value(service),'vp-l1'));
    if(Number.isFinite(oc))box.append(node('div','oil change '+days(oc),'vp-l2'));
    if(Number.isFinite(ol))box.append(node('div','oil level '+Math.round(ol)+'%','vp-l3'));
    return box;
  }
  function sessionLine(item,electric){
    const box=node('div',null,'vp-box');box.append(node('div',electric?'last charge session':'last fill-up','muted vp-t'));
    const cost=item.cost||(item.cost_gbp!=null?'£'+Number(item.cost_gbp).toFixed(2):'');
    const amount=item.kwh!=null?fmt(Number(item.kwh))+' kWh':item.litres!=null?fmt(Number(item.litres))+' L':'';
    box.append(node('div',[amount,cost].filter(Boolean).join(' · ')||item.label||'Session','vp-l1'));
    const second=[item.p||(item.ppl!=null?item.ppl+'p/L':''),item.off?item.off+' off-peak':'',item.odometer!=null?Number(item.odometer).toLocaleString('en-GB')+' mi':'',item.full===false?'part fill':''].filter(Boolean).join(' · ');
    if(second)box.append(node('div',second,'vp-l2'));
    if(item.t||item.date)box.append(node('div',item.t||item.date,'vp-l3'));
    return box;
  }
  function render(car){
    const card=node('article',null,'card vehicle-card'), header=node('div',null,'vehicle-header');
    const stale=isStale(car);
    header.append(node('h3',car.name)); if(car.plate)header.append(node('span',car.plate,'vehicle-plate')); const badges=node('div',null,'vehicle-badges'); if(car.fixture)badges.append(node('span','Sample data','badge')); if(stale)badges.append(node('span','Unavailable','badge')); header.append(badges); card.append(header);
    const m=car.metrics || {}, electric=car.fuel_type==='electric'||(car.fuel_type!=='petrol'&&car.fuel_type!=='diesel'&&!!m.battery);
    if(m.image?.picture){const image=node('img');image.className='vehicle-image';image.src=m.image.picture;image.alt=car.name;card.append(image);}
    const level=m.battery||m.fuel, showGauge=!!level&&level.unit==='%';
    const overview=node('div',null,'vehicle-overview vp-row3'), lines=node('div',null,'vp-lines');
    for(const l of statusLines(m,electric))lines.append(l);
    const mid=node('div',null,'vp-mid');
    if(m.range)mid.append(pair('range',miles(m.range)));
    if(m.odometer)mid.append(pair('odometer',miles(m.odometer)));
    for(const key of [...(showGauge?[]:['battery','fuel']),'location',...(electric?[]:['charging'])])if(m[key]){
      const p=pair(labels[key],value(m[key]));if(key==='location'&&Number.isFinite(m[key].latitude)&&Number.isFinite(m[key].longitude))p.append(node('span',m[key].latitude.toFixed(5)+', '+m[key].longitude.toFixed(5),'muted'));mid.append(p);
    }
    if(lines.children.length)overview.append(lines);
    if(mid.children.length)overview.append(mid);
    if(showGauge){const wrap=node('div',null,'vp-gwrap');wrap.append(gauge(level,m.charge_limit),node('div',m.battery?'battery':'fuel','muted vp-gl'));overview.append(wrap);}
    if(!overview.children.length)overview.append(node('p','No vehicle readings available yet.','muted'));
    card.append(overview);
    const info=node('div',null,'vp-info');
    if(electric){
      if(m.time_to_full||m.status||m.charging)info.append(pair('time to full',timeToFull(m)));
      if(m.charge_limit)info.append(pair('limit',value(m.charge_limit)));
      const v=twelveVolt(m.voltage_12v);if(v)info.append(pair('12V battery',v));
    }else if(m.voltage_12v){const v=twelveVolt(m.voltage_12v);if(v)info.append(pair('12V battery',v));}
    const hasTyres=['fl','fr','rl','rr'].some(k=>m['tyre_'+k])||m.top_image?.picture;
    if(info.children.length||hasTyres){const section=node('section',null,'vehicle-section vp-infosec');section.append(node('h4','Information'));const row=node('div',null,'vp-inforow');if(info.children.length)row.append(info);if(hasTyres)row.append(tyres(m));section.append(row);card.append(section);}
    const maint=maintenance(m);if(maint)card.append(maint);
    const rows=Array.isArray(m.history?.rows)?m.history.rows:[], latest=m.history?.last||rows[0];
    if(latest)card.append(sessionLine(latest,electric));
    const earlier=(m.history?.last?rows:rows.slice(1)).slice(0,19);
    if(earlier.length){
      const section=node('section',null,'vehicle-section'); section.append(node('h4','Earlier charging or fuel history'));
      const list=node('div',null,'vehicle-history');
      for(const item of earlier){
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
