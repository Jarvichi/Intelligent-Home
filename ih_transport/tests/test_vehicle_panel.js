/* Run with node ih_transport/tests/test_vehicle_panel.js. */
const assert=require('assert'),fs=require('fs'),path=require('path'),vm=require('vm');
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.attributes={};this.textContent='';this.disabled=false;}
  append(...values){this.children.push(...values);} replaceChildren(...values){this.children=[...values];}
  setAttribute(k,v){this.attributes[k]=v;}
}
const document={createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag)};
const calls=[];
const hass={callService:async(...args)=>calls.push(args)};
const window={top:{document:{querySelector:()=>({hass})}}};
let clock=Date.now(); class Clock extends Date {constructor(...args){super(...(args.length?args:[clock]));} static now(){return clock;}}
const now=new Clock().toISOString();
let data={cars:[{id:'a',name:'Electric car',fuel_type:'electric',updated_at:now,valid_for_seconds:120,fixture:true,metrics:{battery:{state:'65',unit:'%'},range:{state:'200',unit:'mi'}},actions:[{id:'lock',domain:'lock',service:'lock',entity:'lock.example'}]},{id:'b',name:'Petrol car',fuel_type:'petrol',updated_at:now,valid_for_seconds:120,metrics:{fuel:{state:'30',unit:'L'}},actions:[]}]};
let offline=false;const fetch=async()=>{if(offline)throw new Error('offline');return {ok:true,json:async()=>data};};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','app','ui','vehicle-panel.js'),'utf8'),{window,document,fetch,Date:Clock,Number,JSON,Math,String});
function walk(n,pred){if(pred(n))return n;for(const c of n.children||[]){const hit=walk(c,pred);if(hit)return hit;}return null;}
(async()=>{
 const root=new Element('root');assert.equal(await window.IHVehiclePanel.refresh(root),true);
 assert(walk(root,n=>n.textContent==='Sample data'));assert(walk(root,n=>n.textContent==='65%'));
 const lock=walk(root,n=>n.textContent==='Lock');await lock.onclick();assert.equal(calls[0][0],'lock');assert.equal(calls[0][1],'lock');
 clock+=121000;window.IHVehiclePanel.tick();assert(walk(root,n=>n.textContent==='Unavailable'));assert(!walk(root,n=>n.textContent==='Lock'));offline=true;await window.IHVehiclePanel.refresh(root);assert(!walk(root,n=>n.textContent==='Lock'));clock-=121000;offline=false;await window.IHVehiclePanel.refresh(root);
 const tabs=root.children[0];tabs.children[1].onclick();assert(walk(root,n=>n.textContent==='30 L'));assert(!walk(root,n=>n.tag==='svg'));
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
 for(const want of ['range|62 mi','odometer|7,671 mi','doors: open','windows: closed','boot: closed','bonnet: open','cable: in','60%','limit|80%','2h 15m','low','12.2 V','36','target 36 PSI','12.5 kWh · £2.00','last charge session'])assert(all.includes(want),'missing '+want+' in '+all);
 const classes=[];(function w(n){if(n.attributes&&n.attributes.class)classes.push([n.attributes.class,n.children.map(c=>c.textContent).join('')]);(n.children||[]).forEach(w);})(root);
 assert(classes.some(c=>/vp-tyre vp-bad/.test(c[0])&&c[1]==='29PSI'),'200 kPa (29 PSI) of 36 is red');assert(classes.some(c=>/vp-tyre vp-warn/.test(c[0])&&c[1]==='32PSI'),'220 kPa of 250 is amber');
 assert(walk(root,n=>n.attributes&&n.attributes.class==='vp-tick'),'limit tick');
 data={cars:[{id:'p',name:'T-Roc',fuel_type:'petrol',updated_at:now,valid_for_seconds:120,actions:[],metrics:{fuel:{state:'55',unit:'%'},since_refuel:{state:'160.9',unit:'km'},doors_secured:{state:'off',unit:''},service_in:{state:'90',unit:'d'},oil_change_in:{state:'20',unit:'d'},oil_level:{state:'80',unit:'%'}}}]};
 await window.IHVehiclePanel.refresh(root);all=text(root);
 for(const want of ['doors: unlocked','last fill: 100 mi ago','service in about 3 months (90 days)','oil change in 20 days','oil level 80%','55%','fuel'])assert(all.includes(want),'missing '+want+' in '+all);
 assert(!all.includes('12V battery')&&!all.includes('time to full')&&!all.includes('Tyre'));
 console.log('Shared vehicle panel handles selection, actions, fixture and stale data.');
})().catch(e=>{console.error(e);process.exitCode=1;});
