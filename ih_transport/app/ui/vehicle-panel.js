/* One renderer for every adapter implementing the IH vehicle contract. */
(() => {
  'use strict';
  let selected = '', root = null, lastCars = [], lastSignature = '', busy = false, chosen = false;
  // Per-device settings (no login needed): the tab order and "this is my car" (that tab opens first). Owner, 9 Dec 2026.
  const KEY_ORDER = 'iht.cars.order', KEY_MINE = 'iht.cars.mine';
  function loadPref(key, fallback) { try { const v = JSON.parse(localStorage.getItem(key)); return v == null ? fallback : v; } catch (_) { return fallback; } }
  function savePref(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* private mode: the setting just does not stick */ } }
  function orderedCars(cars) {
    const order = loadPref(KEY_ORDER, []); if (!Array.isArray(order)) return cars;
    const rank = (c) => { const i = order.indexOf(c.id); return i < 0 ? order.length + cars.indexOf(c) : i; };
    return cars.slice().sort((a, b) => rank(a) - rank(b));
  }
  function moveCar(id, delta, pool) {
    const ids = orderedCars(pool || lastCars).map(c => c.id), i = ids.indexOf(id), j = i + delta;
    if (i < 0 || j < 0 || j >= ids.length) return;
    ids.splice(j, 0, ids.splice(i, 1)[0]); savePref(KEY_ORDER, ids);
  }
  const histories = {};   // car id -> {at, points, limit, hours, busy}: the 48 h battery graph, loaded from api/cars/<id>/history (cached 10 minutes)
  const fuels = {};   // car id -> {at, data, busy}: the fuel log numbers of a petrol car, from api/cars/<id>/fuel (cached 10 minutes)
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
  const mi1=(n)=>fmt(n)+' mi';   // odometer: one decimal, like the old card (8069.1 mi)
  function odometer(metric){const n=num(metric);if(!Number.isFinite(n))return '—';return mi1((metric.unit||'').toLowerCase()==='km'?n*KM:n);}
  function milesValue(metric){const n=num(metric);if(!Number.isFinite(n))return NaN;return (metric.unit||'').toLowerCase()==='km'?n*KM:n;}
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
  // 'today' / 'yesterday' / 'N days ago' from the date (YYYY-MM-DD) of the last fill-up; '' when there is no usable date.
  function fuelAgo(day){
    const p=/^(\d{4})-(\d{2})-(\d{2})/.exec(String(day||''));if(!p)return '';
    const now=new Date(),n=Math.round((Date.UTC(now.getFullYear(),now.getMonth(),now.getDate())-Date.UTC(+p[1],+p[2]-1,+p[3]))/86400000);
    return n<=0?'today':n===1?'yesterday':n+' days ago';
  }
  // Status lines, in the old card's words: open / closed / locked.
  function statusLines(m,electric,fuelLast){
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
    const ago=fuelAgo(fuelLast&&fuelLast.date);
    if(ago)line('last fill',ago,false);
    else if(m.since_refuel&&known(m.since_refuel)){const d=distance(m.since_refuel);line('last fill',d==null?'—':d.toLocaleString('en-GB')+' mi ago',false);}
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
  // The 48 h battery graph (the old card's hcSpark): faint area, line (green where it rises), dashed charge-limit line, 0 / 50 / 100 grid.
  function spark(points,limit,hours,wide){
    // wide = the graph has the whole card: a wider viewBox keeps the text the same size and the graph from growing too tall
    const w=wide?400:200,h=wide?130:96,plotH=h-14,box=node('div',null,'vp-spark'),g=svg('svg',{viewBox:'0 0 '+w+' '+h,class:'vp-spark-svg',role:'img','aria-label':'Charge level over the last '+hours+' hours'});
    const now=Date.now(),span=hours*3600000,tMin=now-span,Y=(v)=>+(plotH-(Math.max(0,Math.min(100,v))/100)*plotH).toFixed(2);
    let pts=(points||[]).filter(p=>Array.isArray(p)&&p[0]>=tMin&&p[0]<=now&&Number.isFinite(p[1])).map(p=>({x:+(((p[0]-tMin)/span)*w).toFixed(2),v:p[1]}));
    if(pts.length)pts.push({x:w,v:pts[pts.length-1].v});
    if(pts.length<2){g.append(svg('text',{x:w/2,y:h/2,'text-anchor':'middle',class:'vp-spark-txt'},'no data'));box.append(g);return box;}
    for(const [v,label,dy] of [[100,'100',7],[50,'50',-2],[0,'0',-2]]){g.append(svg('line',{x1:0,y1:Y(v),x2:w,y2:Y(v),class:'vp-spark-grid'}),svg('text',{x:2,y:Y(v)+dy,class:'vp-spark-txt'},label));}
    if(Number.isFinite(limit))g.append(svg('line',{x1:0,y1:Y(limit),x2:w,y2:Y(limit),class:'vp-spark-limit'}));
    g.append(svg('path',{d:'M'+pts[0].x+','+plotH+' L'+pts.map(p=>p.x+','+Y(p.v)).join(' L')+' L'+pts[pts.length-1].x+','+plotH+' Z',class:'vp-spark-area'}));
    let kind=null,d='';const flush=()=>{if(d)g.append(svg('path',{d:d,class:'vp-spark-line'+(kind==='up'?' vp-up':'')}));};
    for(let i=0;i<pts.length-1;i++){const a=pts[i],b=pts[i+1],k=b.v>a.v?'up':'flat';if(k!==kind){flush();kind=k;d='M'+a.x+','+Y(a.v)+' L'+b.x+','+Y(b.v);}else d+=' L'+b.x+','+Y(b.v);}
    flush();
    g.append(svg('text',{x:0,y:h-2,class:'vp-spark-txt'},hours+'h ago'),svg('text',{x:w,y:h-2,'text-anchor':'end',class:'vp-spark-txt'},'now'));
    box.append(g);return box;
  }
  // Fuel cost graph (the old card's hcFuelGraph): bars = cost of each fill-up, line = price per litre.
  function fuelGraph(series){
    const W=200,H=96,P=8,n=series.length,bw=Math.max(6,Math.min(22,(W-P*2)/n-4)),mc=Math.max(...series.map(x=>x.cost),1),pl=series.map(x=>x.ppl),lo=Math.min(...pl),span=Math.max(Math.max(...pl)-lo,4);
    const X=(i)=>P+(n===1?(W-P*2)/2:i*(W-P*2-bw)/(n-1))+bw/2,Y=(v)=>H-6-(v/mc)*(H-22),YP=(v)=>10+(1-(v-lo)/span)*(H-40);
    const box=node('div',null,'vp-spark'),g=svg('svg',{viewBox:'0 0 '+W+' '+H,class:'vp-spark-svg vp-fuelgraph',role:'img','aria-label':'Fuel cost per fill-up and price per litre'});
    series.forEach((x,i)=>g.append(svg('rect',{x:(X(i)-bw/2).toFixed(1),y:Y(x.cost).toFixed(1),width:bw,height:(H-6-Y(x.cost)).toFixed(1),rx:2,class:'vp-bar'})));
    if(n>1)g.append(svg('polyline',{points:series.map((x,i)=>X(i).toFixed(1)+','+YP(x.ppl).toFixed(1)).join(' '),class:'vp-ppl'}));
    series.forEach((x,i)=>g.append(svg('circle',{cx:X(i).toFixed(1),cy:YP(x.ppl).toFixed(1),r:2.5,class:'vp-dot'})));
    box.append(g);return box;
  }
  // Information rows of a petrol car: only the ones the fuel log can fill.
  function fuelInfo(info,fu){
    if(!fu||!fu.n)return;
    if(fu.mpg!=null){const v=node('div',fmt(fu.mpg),'vp-val');v.append(' ',small('mpg'));info.append(pair('miles per gallon',v));}
    if(fu.ppm!=null){const v=node('div',fmt(fu.ppm),'vp-val');v.append(' ',small('p/mi'));info.append(pair('cost per mile',v));}
    info.append(pair('this month','£'+Number(fu.month_cost||0).toFixed(2)));
    if(Array.isArray(fu.series)&&fu.series.length)info.append(fuelGraph(fu.series));
  }
  function loadFuel(car){
    const rec=fuels[car.id]=fuels[car.id]||{at:0,data:null,busy:false};
    if(rec.busy||Date.now()-rec.at<600000)return;
    rec.busy=true;rec.at=Date.now();
    fetch('api/cars/'+encodeURIComponent(car.id)+'/fuel').then(r=>r.json()).then(data=>{
      rec.busy=false;if(!data||typeof data.n!=='number'||data.error)return;
      rec.data=data;if(root&&selected===car.id)draw();
    }).catch(()=>{rec.busy=false;});
  }
  function loadHistory(car){
    const rec=histories[car.id]=histories[car.id]||{at:0,points:[],limit:null,hours:48,busy:false};
    if(rec.busy||Date.now()-rec.at<600000)return;
    rec.busy=true;rec.at=Date.now();
    fetch('api/cars/'+encodeURIComponent(car.id)+'/history?hours=48').then(r=>r.json()).then(data=>{
      rec.busy=false;if(!data||!Array.isArray(data.points)||!data.points.length)return;
      rec.points=data.points;rec.limit=Number.isFinite(Number(data.limit))&&data.limit!=null?Number(data.limit):null;rec.hours=Number(data.hours)||48;
      if(root&&selected===car.id)draw();
    }).catch(()=>{rec.busy=false;});
  }
  // Lease mileage bar: driven against allowed to date. The odometer comes from the allowance sensor's attribute, else the car's odometer.
  function allowance(car,m){
    const a=m.allowed_mileage,allowed=num(a);if(!Number.isFinite(allowed))return null;
    const driven=Number.isFinite(Number(a.odometer))&&a.odometer!=null?Number(a.odometer):milesValue(m.odometer);if(!Number.isFinite(driven))return null;
    const margin=allowed-driven,over=margin<0,pct=Math.max(0,Math.min(100,driven/Math.max(allowed,1)*100)),L=(n)=>Math.round(n).toLocaleString('en-GB');
    const box=node('div',null,'vp-allow'),head=node('div',null,'vp-ah');head.append(node('span',car.name+' lease mileage'),node('strong',L(Math.abs(margin))+' mi '+(over?'over':'under'),over?'vp-over':''));
    const track=node('div',null,'vp-track'),bar=node('span',null,over?'vp-over':'');bar.setAttribute('style','width:'+pct.toFixed(1)+'%');track.setAttribute('role','img');track.setAttribute('aria-label',L(driven)+' miles driven against '+L(allowed)+' miles of lease allowance so far');track.append(bar);
    const an=node('div',null,'vp-an'),d1=node('span'),d2=node('span');d1.append(node('b',L(driven)),' mi driven');d2.append('lease allowance so far: ',node('b',L(allowed)),' mi');an.append(d1,d2);
    box.append(head,track,an);
    const pence=Number(a.excess_pence);
    if(over&&Number.isFinite(pence)&&pence>0)box.append(node('div',L(-margin)+' mi over = £'+(Math.round(-margin*pence)/100).toLocaleString('en-GB',{minimumFractionDigits:2,maximumFractionDigits:2}),'vp-af vp-over'));
    const annual=Number(a.annual_allowance),total=Number(a.lease_end_allowance),foot=[Number.isFinite(annual)&&annual>0?L(annual)+' miles a year':'',Number.isFinite(total)&&total>0?L(total)+' total lease allowance':''].filter(Boolean).join(' · ');
    if(foot)box.append(node('div',foot,'vp-af'));
    return box;
  }
  // Monthly totals of the charge sessions, newest month first. The sensor sends only the latest 50 sessions: when the list is full, the oldest month may be incomplete and says so.
  function monthlyTotals(rows){
    const months=new Map();
    for(const r of rows){
      const key=String(r.t||r.date||'').slice(0,7);if(!/^\d{4}-(0[1-9]|1[0-2])$/.test(key))continue;
      const sum=months.get(key)||{key,n:0,kwh:null,cost:null};months.set(key,sum);sum.n++;
      const add=(field,raw)=>{const v=typeof raw==='number'?raw:raw==null||raw===''?NaN:Number(String(raw).replace(/[£,\s]/g,''));if(Number.isFinite(v))sum[field]=(sum[field]||0)+v;};
      add('kwh',r.kwh);add('cost',r.cost!=null&&r.cost!==''?r.cost:r.cost_gbp);
    }
    return [...months.values()].sort((a,b)=>a.key<b.key?1:-1);
  }
  function monthTable(rows){
    const months=monthlyTotals(rows);if(!months.length)return null;
    const box=node('div',null,'vp-months'),table=node('table',null,'vp-table'),head=node('tr'),thead=node('thead'),body=node('tbody');
    head.append(node('th','Month'),node('th','Sessions','vp-num'),node('th','kWh','vp-num'),node('th','Cost','vp-num'));thead.append(head);
    const now=new Date(),current=now.getFullYear()+'-'+String(now.getMonth()+1).padStart(2,'0'),full=rows.length>=50;
    months.forEach((m,i)=>{
      const name=new Date(Number(m.key.slice(0,4)),Number(m.key.slice(5))-1,1).toLocaleDateString('en-GB',{month:'short',year:'numeric'});
      const note=full&&i===months.length-1?' (part)':m.key===current?' (so far)':'';
      const tr=node('tr');tr.append(node('td',name+note),node('td',m.n,'vp-num'),node('td',m.kwh==null?'—':fmt(Math.round(m.kwh*10)/10),'vp-num'),node('td',m.cost==null?'—':'£'+m.cost.toFixed(2),'vp-num'));body.append(tr);
    });
    table.append(thead,body);box.append(table);
    if(full)box.append(node('p','Only the latest 50 sessions are sent, so the oldest month may be incomplete.','muted vp-af'));
    return box;
  }
  // Charging / fuel history as a table: filter box, sortable date column, tap a row for the rest.
  function historyTable(rows,electric){
    const section=node('section',null,'vehicle-section'),filter=node('input',null,'vp-filter');filter.type='search';filter.placeholder=electric?'Filter charges…':'Filter fill-ups…';filter.setAttribute('aria-label',filter.placeholder);
    section.append(node('h4',electric?'Charging history':'Fuel history'));
    const totals=electric?monthTable(rows):null;if(totals)section.append(totals);
    section.append(filter);
    const table=node('table',null,'vp-table'),head=node('tr'),body=node('tbody');let desc=true;
    const dateOf=(r)=>String(r.t||r.date||''),amount=(r)=>r.kwh!=null?fmt(Number(r.kwh)):r.litres!=null?fmt(Number(r.litres)):'',cost=(r)=>r.cost||(r.cost_gbp!=null?'£'+Number(r.cost_gbp).toFixed(2):'');
    const dateHead=node('th','Date ▼');dateHead.setAttribute('role','button');dateHead.tabIndex=0;
    head.append(dateHead,node('th',electric?'Charge':'Fuel'),node('th',electric?'kWh':'Litres','vp-num'),node('th','Cost','vp-num'));
    const items=rows.map(r=>{
      const tr=node('tr',null,'vp-row'),detail=node('tr',null,'vp-detail');detail.hidden=true;
      const day=dateOf(r).slice(0,16).replace('T',' ');
      tr.append(node('td',day),node('td',r.p||r.label||(r.ppl!=null?r.ppl+'p/L':'')),node('td',amount(r),'vp-num'),node('td',cost(r),'vp-num'));
      const more=[r.off?r.off+' off-peak':'',r.dur?'took '+r.dur:'',r.odometer!=null?Number(r.odometer).toLocaleString('en-GB')+' mi':'',r.full===false?'part fill':''].filter(Boolean).join(' · ');
      const cell=node('td',more||'No more detail.','muted');cell.colSpan=4;detail.append(cell);
      tr.setAttribute('aria-expanded','false');tr.tabIndex=0;const toggle=()=>{detail.hidden=!detail.hidden;tr.setAttribute('aria-expanded',String(!detail.hidden));};tr.onclick=toggle;tr.onkeydown=(e)=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();toggle();}};
      return {tr,detail,key:dateOf(r),text:[day,tr.children[1].textContent,amount(r),cost(r),more].join(' ').toLowerCase()};
    });
    const paint=()=>{const q=(filter.value||'').trim().toLowerCase(),list=items.filter(i=>!q||i.text.includes(q)).sort((a,b)=>desc?(a.key<b.key?1:-1):(a.key<b.key?-1:1));body.replaceChildren();for(const i of list)body.append(i.tr,i.detail);if(!list.length){const tr=node('tr'),td=node('td','Nothing matches.','muted');td.colSpan=4;tr.append(td);body.append(tr);}};
    const flip=()=>{desc=!desc;dateHead.textContent=desc?'Date ▼':'Date ▲';paint();};dateHead.onclick=flip;dateHead.onkeydown=(e)=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();flip();}};filter.oninput=paint;
    const thead=node('thead');thead.append(head);table.append(thead,body);const wrap=node('div',null,'vp-tablewrap');wrap.append(table);section.append(wrap);paint();return section;
  }
  // Map beside the car picture when the car reports a location. The Pi fetches and caches the tiles (api/map/tile/z/x/y); 3 x 3 tiles at zoom 15, so
  // the area asked for is bigger than the part shown and a parked car reuses the same tiles.
  const TILE = 256, ZOOM = 15;
  function mapBox(car, lat, lon, picture) {
    const n = Math.pow(2, ZOOM), latr = lat * Math.PI / 180;
    const fx = (lon + 180) / 360 * n, fy = (1 - Math.log(Math.tan(latr) + 1 / Math.cos(latr)) / Math.PI) / 2 * n;
    const tx = Math.floor(fx), ty = Math.floor(fy);
    const box = node('div', null, 'vp-map'), grid = node('div', null, 'vp-map-grid');
    grid.style.left = 'calc(50% - ' + ((fx - (tx - 1)) * TILE).toFixed(1) + 'px)'; grid.style.top = 'calc(50% - ' + ((fy - (ty - 1)) * TILE).toFixed(1) + 'px)';
    let failed = 0;
    for (let dy = 0; dy < 3; dy++) for (let dx = 0; dx < 3; dx++) {
      const img = node('img'); img.alt = ''; img.width = TILE; img.height = TILE; img.style.left = dx * TILE + 'px'; img.style.top = dy * TILE + 'px';
      img.onerror = () => { img.remove(); if (++failed >= 9) box.classList.add('vp-map-fail'); };
      img.src = 'api/map/tile/' + ZOOM + '/' + (tx - 1 + dx) + '/' + (ty - 1 + dy); grid.append(img);
    }
    const link = node('a', 'Open in Apple Maps', 'vp-map-link'); link.href = 'https://maps.apple.com/?ll=' + lat.toFixed(5) + ',' + lon.toFixed(5) + '&q=' + encodeURIComponent(car.name); link.target = '_blank'; link.rel = 'noopener';
    const credit = node('a', '© OpenStreetMap', 'vp-map-credit'); credit.href = 'https://www.openstreetmap.org/copyright'; credit.target = '_blank'; credit.rel = 'noopener';
    let pin = node('div', null, 'vp-map-dot');
    if (picture) { pin = node('img', null, 'vp-map-car'); pin.alt = ''; pin.src = picture; pin.onerror = () => pin.replaceWith(node('div', null, 'vp-map-dot')); }
    box.append(grid, pin, node('div', 'Map unavailable', 'vp-map-msg'), link, credit);
    box.setAttribute('role', 'img'); box.setAttribute('aria-label', car.name + ' location on a map');
    return box;
  }
  function plate(text){const p=node('div',null,'vp-plate');p.append(node('i','UK'),node('b',text));return p;}
  function render(car){
    const card=node('article',null,'card vehicle-card');
    const stale=isStale(car);
    const m=car.metrics || {}, electric=car.fuel_type==='electric'||(car.fuel_type!=='petrol'&&car.fuel_type!=='diesel'&&!!m.battery);
    const top=node('div',null,'vp-top'), title=node('div',null,'vp-title');title.append(node('span',car.name));
    if(car.fixture)title.append(node('span','Sample data','badge'));if(stale)title.append(node('span','Unavailable','badge'));
    top.append(title);if(car.plate)top.append(plate(car.plate));
    const loc=m.location, hasMap=!!loc&&Number.isFinite(loc.latitude)&&Number.isFinite(loc.longitude);
    const media=node('div',null,'vp-media');
    if(hasMap)media.append(mapBox(car,loc.latitude,loc.longitude,m.image?.picture));
    if(!hasMap&&m.image?.picture){const image=node('img',null,'vehicle-image vp-pic');image.src=m.image.picture;image.alt=car.name;media.append(image);}
    if(media.children.length)top.append(media);
    card.append(top);
    const level=m.battery||m.fuel, showGauge=!!level&&level.unit==='%';
    const overview=node('div',null,'vehicle-overview vp-row3'), lines=node('div',null,'vp-lines');
    const fu=electric?null:(loadFuel(car),(fuels[car.id]||{}).data);
    for(const l of statusLines(m,electric,fu&&fu.last))lines.append(l);
    const mid=node('div',null,'vp-mid');
    if(m.range)mid.append(pair('range',miles(m.range)));
    if(m.odometer)mid.append(pair('odometer',odometer(m.odometer)));
    for(const key of [...(showGauge?[]:['battery','fuel']),'location',...(electric?[]:['charging'])])if(m[key]){
      mid.append(pair(labels[key],value(m[key])));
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
    }
    const v=twelveVolt(m.voltage_12v);if(v)info.append(pair('12V battery',v));
    const hasTyres=['fl','fr','rl','rr'].some(k=>m['tyre_'+k]);
    if(electric&&showGauge&&level.unit==='%'){loadHistory(car);const rec=histories[car.id]||{};info.append(spark(rec.points,rec.limit==null?num(m.charge_limit):rec.limit,Math.max(1,Math.min(rec.hours||48,rec.points&&rec.points.length?Math.ceil((Date.now()-rec.points[0][0])/3600000):48)),!hasTyres));}
    if(!electric)fuelInfo(info,fu);
        if(info.children.length||hasTyres){const section=node('section',null,'vehicle-section vp-infosec');section.append(node('div','information','vp-div'));const row=node('div',null,'vp-inforow'+(hasTyres?'':' vp-single'));if(info.children.length)row.append(info);if(hasTyres)row.append(tyres(m));section.append(row);card.append(section);}
    const rows=Array.isArray(m.history?.rows)?m.history.rows:[], latest=(fu&&fu.last)||m.history?.last||rows[0];
    if(latest)card.append(sessionLine(latest,electric));
    const allow=allowance(car,m);if(allow)card.append(allow);
    const maint=maintenance(m);if(maint)card.append(maint);
    if(rows.length)card.append(historyTable(rows.slice(0,50),electric));
    if(car.actions?.length && !stale){const section=node('section',null,'vehicle-section'), controls=node('div',null,'vehicle-actions'), message=node('p','','muted');section.append(node('h4','Controls'));for(const command of car.actions){const button=node('button',actionNames[command.id]||command.id,'btn btn-outline');button.type='button';button.onclick=()=>action(button,command,message);controls.append(button);}section.append(controls,message);card.append(section);}
    if(car.updated_at){const date=new Date(car.updated_at);if(!Number.isNaN(date.valueOf()))card.append(node('p','Adapter updated '+date.toLocaleString(),'muted vehicle-updated'));}
    return card;
  }
  function draw(){
    if(!root)return;root.replaceChildren();
    if(!lastCars.length){root.append(node('p','No vehicle add-ons are reporting a car yet. Open a vehicle add-on to set it up.','muted'));return;}
    const cars=orderedCars(lastCars);
    if(!chosen||!cars.some(car=>car.id===selected)){const mine=loadPref(KEY_MINE,'');selected=cars.some(car=>car.id===mine)?mine:cars[0].id;chosen=true;}
    const bar=node('div',null,'vehicle-tabbar'), tabs=node('div',null,'vehicle-tabs');tabs.setAttribute('role','tablist');
    cars.forEach((car,i)=>{
      const group=node('div',null,'vp-tabgroup');
      const button=node('button',car.name);button.type='button';button.setAttribute('role','tab');button.setAttribute('aria-selected',String(car.id===selected));button.onclick=()=>{selected=car.id;draw();};group.append(button);
      tabs.append(group);
    });
    bar.append(tabs);
    root.append(bar,render(cars.find(car=>car.id===selected)));
  }
  function redrawIfNeeded(){const signature=JSON.stringify([lastCars,lastCars.map(isStale),loadPref(KEY_ORDER,[])]);if(signature!==lastSignature||!root.children.length){lastSignature=signature;draw();}}
  async function refresh(target){
    root=target||root;if(!root)return false;
    try {const response=await fetch('api/cars');const data=await response.json();if(!response.ok||!Array.isArray(data.cars))throw new Error();lastCars=data.cars;redrawIfNeeded();return lastCars.length>0;}
    catch(_){if(lastCars.length)redrawIfNeeded();else root.replaceChildren(node('p','Vehicle information is temporarily unavailable.','muted'));return false;}
  }
  window.IHVehiclePanel={refresh, moveCar, orderedCars, getMine:()=>loadPref(KEY_MINE,''), setMine:(id)=>savePref(KEY_MINE,id||''), hasLiveCars:()=>lastCars.some(car=>!car.fixture && !isStale(car)), tick:()=>{if(root && lastCars.length)redrawIfNeeded();}};
})();
