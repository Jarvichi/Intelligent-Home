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
 console.log('Shared vehicle panel handles selection, actions, fixture and stale data.');
})().catch(e=>{console.error(e);process.exitCode=1;});
