/* Run with node ih_transport/tests/test_vehicle_panel.js. */
const assert=require('assert'),fs=require('fs'),path=require('path'),vm=require('vm');
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.attributes={};this.textContent='';this.disabled=false;this.style={};}
  append(...values){this.children.push(...values);} replaceChildren(...values){this.children=[...values];}
  setAttribute(k,v){this.attributes[k]=v;}
}
const document={createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag)};
const calls=[];
const hass={callService:async(...args)=>calls.push(args)};
const window2={top:{document:{querySelector:()=>({hass})}}};
const window={top:{document:{querySelector:()=>({hass})}}};
let clock=Date.now(); class Clock extends Date {constructor(...args){super(...(args.length?args:[clock]));} static now(){return clock;}}
const now=new Clock().toISOString();
let data={cars:[{id:'a',name:'Electric car',fuel_type:'electric',updated_at:now,valid_for_seconds:120,fixture:true,metrics:{battery:{state:'65',unit:'%'},range:{state:'200',unit:'mi'}},actions:[{id:'lock',domain:'lock',service:'lock',entity:'lock.example'}]},{id:'b',name:'Petrol car',fuel_type:'petrol',updated_at:now,valid_for_seconds:120,metrics:{fuel:{state:'30',unit:'L'}},actions:[]}]};
let offline=false,historyBody={},fuelBody={n:0},fuelUrls=[];const fetch=async(url)=>{if(offline)throw new Error('offline');if(/\/fuel/.test(url))fuelUrls.push(url);return {ok:true,json:async()=>/history/.test(url)?historyBody:/\/fuel/.test(url)?fuelBody:data};};
const store={};const localStorage={getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=v;}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','app','ui','vehicle-panel.js'),'utf8'),{window,document,fetch,Date:Clock,Number,JSON,Math,String,localStorage,encodeURIComponent});
function walk(n,pred){if(pred(n))return n;for(const c of n.children||[]){const hit=walk(c,pred);if(hit)return hit;}return null;}
(async()=>{
 const root=new Element('root');assert.equal(await window.IHVehiclePanel.refresh(root),true);
 assert(walk(root,n=>n.textContent==='Sample data'));assert(walk(root,n=>n.textContent==='65%'));
 const lock=walk(root,n=>n.textContent==='Lock');await lock.onclick();assert.equal(calls[0][0],'lock');assert.equal(calls[0][1],'lock');
 clock+=121000;window.IHVehiclePanel.tick();assert(walk(root,n=>n.textContent==='Unavailable'));assert(!walk(root,n=>n.textContent==='Lock'));offline=true;await window.IHVehiclePanel.refresh(root);assert(!walk(root,n=>n.textContent==='Lock'));clock-=121000;offline=false;await window.IHVehiclePanel.refresh(root);
 const tabs=root.children[0].children[0];tabs.children[1].children[0].onclick();assert(walk(root,n=>n.textContent==='30 L'));assert(!walk(root,n=>n.tag==='svg'));
 data={cars:[{...data.cars[0],updated_at:'2020-01-01T00:00:00Z'}]};await window.IHVehiclePanel.refresh(root);
 assert(walk(root,n=>n.textContent==='Unavailable'));assert(!walk(root,n=>n.textContent==='Lock'));
 const text=(n)=>[n.textContent||'',...(n.children||[]).map(text)].join('|');
 data={cars:[{id:'e',name:'Mini',fuel_type:'electric',updated_at:now,valid_for_seconds:120,actions:[],metrics:{
   battery:{state:'60',unit:'%'},charge_limit:{state:'80',unit:'%'},range:{state:'100',unit:'km'},odometer:{state:'12345.6',unit:'km'},voltage_12v:{state:'12.2',unit:'V'},
   status:{state:'CHARGING',unit:''},time_to_full:{state:'135',unit:'min'},cable:{state:'CONNECTED',unit:''},
   doors:{state:'SECURED',unit:''},door_fl:{state:'off',unit:''},door_fr:{state:'on',unit:''},window_fl:{state:'off',unit:''},boot:{state:'off',unit:''},bonnet:{state:'on',unit:''},
   tyre_fl:{state:'250',unit:'kPa'},tyre_fr:{state:'200',unit:'kPa'},tyre_rl:{state:'250',unit:'kPa'},tyre_rr:{state:'220',unit:'kPa'},
   tyre_target_fl:{state:'250',unit:'kPa'},tyre_target_fr:{state:'250',unit:'kPa'},tyre_target_rl:{state:'250',unit:'kPa'},tyre_target_rr:{state:'250',unit:'kPa'},
   top_image:{state:'available',unit:'',picture:'/local/house-cards/img/mini_top.png'},
   history:{state:'3',unit:'',last:{t:'2026-12-01 09:00',kwh:12.5,cost:'£2.00',p:'7p'}}}}]};
 await window.IHVehiclePanel.refresh(root);let all=text(root);
 for(const want of ['range|62 mi','odometer|7671.2 mi','doors: open','windows: closed','boot: closed','bonnet: open','cable: in','60%','limit|80%','2h 15m','low','12.2 V','36','target 36 PSI','12.5 kWh · £2.00','last charge session'])assert(all.includes(want),'missing '+want+' in '+all);
 const classes=[];(function w(n){if(n.attributes&&n.attributes.class)classes.push([n.attributes.class,n.children.map(c=>c.textContent).join('')]);(n.children||[]).forEach(w);})(root);
 assert(classes.some(c=>/vp-tyre vp-bad/.test(c[0])&&c[1]==='29PSI'),'200 kPa (29 PSI) of 36 is red');assert(classes.some(c=>/vp-tyre vp-warn/.test(c[0])&&c[1]==='32PSI'),'220 kPa of 250 is amber');
 assert(walk(root,n=>n.attributes&&n.attributes.class==='vp-tick'),'limit tick');
 data={cars:[{id:'p',name:'T-Roc',fuel_type:'petrol',updated_at:now,valid_for_seconds:120,actions:[],metrics:{fuel:{state:'55',unit:'%'},since_refuel:{state:'160.9',unit:'km'},doors_secured:{state:'off',unit:''},service_in:{state:'90',unit:'d'},oil_change_in:{state:'20',unit:'d'},oil_level:{state:'80',unit:'%'}}}]};
 await window.IHVehiclePanel.refresh(root);all=text(root);
 for(const want of ['doors: unlocked','last fill: 100 mi ago','service in about 3 months (90 days)','oil change in 20 days','oil level 80%','55%','fuel'])assert(all.includes(want),'missing '+want+' in '+all);
 assert(!all.includes('12V battery')&&!all.includes('time to full')&&!all.includes('Tyre'));
 data={cars:[{id:'e2',name:'Mini',plate:'AB12 CDE',fuel_type:'electric',updated_at:now,valid_for_seconds:120,actions:[],metrics:{battery:{state:'60',unit:'%'},charge_limit:{state:'80',unit:'%'},odometer:{state:'8069.14',unit:'mi'},allowed_mileage:{state:'11770',unit:'mi',odometer:8069.1,lease_end_allowance:24000,annual_allowance:6000},history:{state:'2',unit:'',rows:[{t:'2026-12-01 09:00',p:'7p',kwh:12.5,cost:'£2.00',off:'100%'},{t:'2026-11-20 20:00',p:'28p',kwh:30,cost:'£8.40'}]}}}]};
 const hist=Date.now();historyBody={points:[[hist-40*3600000,50],[hist-20*3600000,40],[hist-2*3600000,70]],limit:80,hours:48};
 await window.IHVehiclePanel.refresh(root);await new Promise(r=>setTimeout(r,5));all=text(root);
 for(const want of ['AB12 CDE','UK','odometer|8069.1 mi','Mini lease mileage','3,701 mi under','8,069','6,000 miles a year · 24,000 total lease allowance','Charging history','40h ago','now'])assert(all.includes(want),'missing '+want+' in '+all);
 assert(walk(root,n=>n.attributes&&n.attributes.class==='vp-spark-limit'),'dashed limit line');assert(walk(root,n=>n.attributes&&/vp-spark-line vp-up/.test(n.attributes.class||'')),'rising segments are green');
 const months=walk(root,n=>n.className==='vp-months');assert(months,'monthly totals');
 const monthRows=walk(months,n=>n.tag==='tbody').children.map(tr=>tr.children.map(td=>td.textContent));
 assert.deepEqual(monthRows.map(r=>r.slice(1)),[['1','12.5','£2.00'],['1','30','£8.40']],JSON.stringify(monthRows));
 assert(/Dec 2026/.test(monthRows[0][0])&&/Nov 2026/.test(monthRows[1][0]));
 assert(walk(root,n=>n.className==='vp-inforow vp-single'),'no tyre sensors: graph has the whole row');assert(all.includes('11,770'));assert(!all.includes('allowed today'));assert(walk(root,n=>/lease allowance so far$/.test(n.attributes&&n.attributes['aria-label']||'')),'lease label');
 const table=walk(walk(root,n=>n.className==='vp-tablewrap'&&n.children[0]),n=>n.tag==='table'),filter=walk(root,n=>n.tag==='input'&&/Filter charges/.test(n.placeholder||''));assert(table&&filter);
 const bodyRows=()=>walk(table,n=>n.tag==='tbody').children.filter(r=>r.className==='vp-row');assert.equal(bodyRows().length,2);assert(text(bodyRows()[0]).includes('2026-12-01'),'newest first');
 filter.value='28p';filter.oninput();assert.equal(bodyRows().length,1);assert(text(bodyRows()[0]).includes('8.40')||text(bodyRows()[0]).includes('£8.40'));
 const row=bodyRows()[0];row.onclick();assert.equal(row.attributes['aria-expanded'],'true');

 const expire=async()=>{clock+=601000;for(const c of data.cars)c.updated_at=new Date(clock).toISOString();await window.IHVehiclePanel.refresh(root);};
 // petrol car with a fuel log: last fill by date, information rows, cost graph, last fill-up box (fake data)
 const day=(back)=>{const d=new Date(clock-back*86400000);return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');};
 fuelBody={n:3,month_cost:45.01,mpg:41.2,ppm:17.3,series:[{date:day(30),cost:40,ppl:140.5},{date:day(14),cost:52.3,ppl:146},{date:day(1),cost:45.01,ppl:150.9}],last:{date:day(1),litres:29.8,cost_gbp:45.01,ppl:150.9,odometer:18241,full:false}};
 data={cars:[{id:'f',name:'Petrol',fuel_type:'petrol',updated_at:now,valid_for_seconds:120,actions:[],metrics:{fuel:{state:'55',unit:'%'},since_refuel:{state:'160.9',unit:'km'},odometer:{state:'18265.8',unit:'mi'},range:{state:'300',unit:'mi'},tyre_fl:{state:'36',unit:'psi'}}}]};
 await window.IHVehiclePanel.refresh(root);await new Promise(r=>setTimeout(r,5));all=text(root);
 assert(fuelUrls.includes('api/cars/f/fuel'),'fetches the fuel log of a petrol car');
 for(const want of ['last fill: yesterday','miles per gallon','41.2','mpg','cost per mile','17.3','p/mi','this month','£45.01','last fill-up','29.8 L · £45.01','150.9p/L · 18,241 mi · part fill','odometer|18265.8 mi'])assert(all.includes(want),'missing '+want+' in '+all);
 assert(!all.includes('last fill: 100 mi ago'),'the date wins over the distance');
 const graph=walk(root,n=>n.attributes&&/vp-fuelgraph/.test(n.attributes.class||''));assert(graph,'fuel graph');
 const kinds=(n,tag)=>{let c=0;(function w(x){if(x.tag===tag)c++;(x.children||[]).forEach(w);})(n);return c;};assert.equal(kinds(graph,'rect'),3,'one bar per fill-up');assert.equal(kinds(graph,'polyline'),1,'price line');assert.equal(kinds(graph,'circle'),3);
 for(const [back,word] of [[0,'today'],[1,'yesterday'],[5,'5 days ago']]){fuelBody={...fuelBody,last:{...fuelBody.last,date:day(back)}};await expire();await new Promise(r=>setTimeout(r,5));assert(text(root).includes('last fill: '+word),'last fill '+word);}
 // no fuel log yet: no rows, no graph, no box, and the distance since refuel still shows
 fuelBody={n:0};await expire();await new Promise(r=>setTimeout(r,5));all=text(root);
 assert(!all.includes('miles per gallon')&&!all.includes('this month')&&!all.includes('last fill-up'));assert(!walk(root,n=>n.attributes&&/vp-fuelgraph/.test(n.attributes.class||'')));assert(all.includes('last fill: 100 mi ago'));
 // electric cars never ask for a fuel log
 fuelUrls.length=0;data={cars:[{id:'g',name:'Mini',fuel_type:'electric',updated_at:now,valid_for_seconds:120,actions:[],metrics:{battery:{state:'60',unit:'%'}}}]};await window.IHVehiclePanel.refresh(root);assert.equal(fuelUrls.length,0);
 // lease footer: only the total when the sensor has no annual allowance (the lease sensor gives its attributes as text, cars.py turns them into numbers)
 data={cars:[{id:'l',name:'Petrol',fuel_type:'petrol',updated_at:now,valid_for_seconds:120,actions:[],metrics:{fuel:{state:'55',unit:'%'},odometer:{state:'18265.8',unit:'mi'},allowed_mileage:{state:'20055',unit:'mi',lease_end_allowance:24000}}}]};
 await window.IHVehiclePanel.refresh(root);all=text(root);assert(all.includes('24,000 total lease allowance'));assert(!all.includes('miles a year'));
 // linked Money lease: over the allowance shows miles over and the cost; under it shows no cost
 data={cars:[{id:'l',name:'T-Roc',fuel_type:'petrol',updated_at:now,valid_for_seconds:120,actions:[],metrics:{odometer:{state:'1100',unit:'mi'},allowed_mileage:{state:'1000',unit:'mi',annual_allowance:3650,excess_pence:6.6}}}]};
 await window.IHVehiclePanel.refresh(root);all=text(root);assert(all.includes('100 mi over = £6.60'),all);
 data={cars:[{id:'l',name:'T-Roc',fuel_type:'petrol',updated_at:now,valid_for_seconds:120,actions:[],metrics:{odometer:{state:'1100',unit:'mi'},allowed_mileage:{state:'1000',unit:'mi',annual_allowance:3650}}}]};
 await window.IHVehiclePanel.refresh(root);all=text(root);assert(all.includes('100 mi over'));assert(!all.includes('= £'));

 // map, reorder and "my car" (task #615)
 const mk=(id,name,loc)=>({id,name,fuel_type:'petrol',updated_at:now,valid_for_seconds:120,actions:[],metrics:{odometer:{state:'10',unit:'mi'},...(loc?{location:{state:'not_home',latitude:50.87582,longitude:-2.96506}}:{})}});
 data={cars:[mk('a','Alpha',true),mk('b','Beta',false),mk('c','Gamma',false)]};
 for(const k of Object.keys(store))delete store[k];
 await window.IHVehiclePanel.refresh(root);
 const imgs=[];(function f(n){if(n.tag==='img'&&/api\/map\/tile\//.test(n.src||''))imgs.push(n.src);(n.children||[]).forEach(f);})(root);
 assert.equal(imgs.length,9,'9 map tiles for a car with a location');assert(imgs.every(u=>/^api\/map\/tile\/15\/\d+\/\d+$/.test(u)));
 assert(walk(root,n=>n.textContent==='Open in Apple Maps'&&/^https:\/\/maps\.apple\.com\//.test(n.href)));assert(walk(root,n=>n.textContent==='© OpenStreetMap'));
 // tabs: Beta has no location so there is no map
 let tabsEl=root.children[0].children[0];const names=()=>{const o=[];(function f(n){if(n.attributes&&n.attributes.role==='tab')o.push(n.textContent);(n.children||[]).forEach(f);})(root.children[0].children[0]);return o;};
 assert.deepEqual(names(),['Alpha','Beta','Gamma']);
 // reorder now lives in Settings > Cars: it calls moveCar, then the panel refreshes
 const pool=[{id:'a'},{id:'b'},{id:'c'}];
 window.IHVehiclePanel.moveCar('c',-1,pool);window.IHVehiclePanel.moveCar('c',-1,pool);await window.IHVehiclePanel.refresh(root);assert.deepEqual(names(),['Gamma','Alpha','Beta']);
 assert.equal(JSON.parse(store['iht.cars.order']).join(''),'cab');
 assert(!walk(root,n=>n.textContent==='Reorder'),'no Reorder button on the Cars page');
 // my car: Beta opens first after a fresh load
 walk(root,n=>n.attributes&&n.attributes.role==='tab'&&n.textContent==='Beta').onclick();
 assert(!walk(root,n=>/my car/i.test(n.textContent||'')),'no My car button on the Cars page');window.IHVehiclePanel.setMine('b');assert.equal(JSON.parse(store['iht.cars.mine']),'b');
 const root2=new Element('root2');
 // new panel instance state: reload the script
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','app','ui','vehicle-panel.js'),'utf8'),{window:window2,document,fetch,Date:Clock,Number,JSON,Math,String,localStorage,encodeURIComponent});
 await window2.IHVehiclePanel.refresh(root2);
 const sel=walk(root2,n=>n.attributes&&n.attributes['aria-selected']==='true'&&n.attributes.role==='tab');assert.equal(sel.textContent,'Beta','my car opens first');
 // phone layout: one three-column row, whatever the width (the stylesheet no longer stacks the gauge)
 const css=fs.readFileSync(path.join(__dirname,'..','app','ui','ui.css'),'utf8');assert(!/\.vp-gwrap\{grid-column:1\/-1\}/.test(css),'gauge is not moved to its own row');assert(/@media\(max-width:600px\)\{\.vehicle-overview\.vp-row3\{grid-template-columns:minmax\(0,1fr\) minmax\(0,\.8fr\) minmax\(0,\.9fr\)/.test(css),'three columns on a phone');
 console.log('Shared vehicle panel handles selection, actions, fixture and stale data.');
})().catch(e=>{console.error(e);process.exitCode=1;});
