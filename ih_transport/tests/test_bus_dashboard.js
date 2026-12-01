/* Run with node ih_transport/tests/test_bus_dashboard.js. */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
class Element {
  constructor(tag){this.tag=tag;this.tagName=tag.toUpperCase();this.children=[];this.attributes={};this.dataset={};this.hidden=false;this.textContent='';}
  setAttribute(k,v){this.attributes[k]=v;} append(...children){this.children.push(...children);} replaceChildren(...children){this.children=[...children];}
  click(){if(this.onclick)this.onclick();} setConfig(config){this.config=config;}
}
const document={activeElement:null,createElement:tag=>new Element(tag),createTextNode:value=>({tag:'#text',textContent:value})};
const calls=[];
const config={views:[{title:'Outbound',sections:[{heading:'Journey',cards:[{type:'tile',entity:'sensor.bus',name:'Bus status',visibility:[{condition:'state',entity:'sensor.bus',state_not:'Off'}]},{type:'markdown',content:'template'},{type:'custom:house-table-card',title:'Schedule',rows:[{day:'Mon'}],columns:[{key:'day'}]}]},{heading:'Hidden section',cards:[{type:'tile',entity:'sensor.bus',visibility:[{condition:'state',entity:'sensor.bus',state_not:'Off'}]}]}]},{title:'History',sections:[{heading:'History',cards:[{type:'entities',entities:[{entity:'input_select.kind',name:'Type'},{type:'button',entity:'script.save',name:'Save',action_name:'Save'}]}]}]}]};
const hass={states:{'sensor.bus':{state:'5 min'},'input_select.kind':{state:'single',attributes:{options:['single','double']}}},callWS:async msg=>msg.type==='lovelace/dashboards/list'?[{title:'Transport',url_path:'dashboard-example'}]:config,callApi:async()=> '**Live** summary',callService:async(...args)=>{calls.push(args);}};
const host={hass,dispatchEvent(){}};
const window={top:{document:{querySelector:()=>host},CustomEvent:class{}}};
const IHCarsDashboard={ensureCardContainer:async()=>{},ensureResource:async()=>{}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','app','ui','bus-dashboard.js'),'utf8'),{window,document,IHCarsDashboard,Promise,Date,Array,String,Error});
(async()=>{
 const raw={rows:[{day:'Fri'},{day:'Mon'},{day:'Sun'},{day:'Wed'}],columns:[{key:'day',label:'Day'}],sort:{key:'day',dir:'asc'}};
 const sorted=window.IHBusDashboard.weekdaySortConfig(raw);
 assert.equal(sorted.columns[0].sort_by,'_ih_weekday_order');
 assert.deepEqual(Array.from(sorted.rows).sort((a,b)=>a._ih_weekday_order-b._ih_weekday_order).map(row=>row.day),['Mon','Wed','Fri','Sun']);
 assert.equal(raw.columns[0].sort_by,undefined); assert.equal(JSON.stringify(sorted.rows),JSON.stringify(raw.rows));
 const root=new Element('main');await window.IHBusDashboard.start(root);
 assert.equal(root.children.length,3); const tabs=root.children[0], first=root.children[1], second=root.children[2];
 assert.equal(tabs.children.length,2);assert.equal(first.hidden,false);assert.equal(second.hidden,true);
 const group=first.children[0];assert.equal(group.children[1].children[1].textContent,'5 min');
 assert.equal(group.children[2].children[1].textContent,'Live');assert.equal(group.children[3].config.title,'Schedule');
 hass.states['sensor.bus'].state='Off';window.IHBusDashboard.refresh();assert.equal(group.children[1].hidden,true);assert.equal(first.children[1].hidden,true);
 hass.states['sensor.bus'].state='5 min';window.IHBusDashboard.refresh();assert.equal(first.children[1].hidden,false);
 tabs.children[1].click();assert.equal(second.hidden,false);assert.equal(first.hidden,true);
 const card=second.children[0].children[1], select=card.children[0].children[1], save=card.children[1].children[1];
 select.value='double';select.onchange();await save.onclick();
 assert.equal(calls[0][0],'input_select');assert.equal(calls[0][2].option,'double');assert.equal(calls[1][0],'script');
 console.log('Bus dashboard renders views, visibility and bus-type actions.');
})().catch(error=>{console.error(error);process.exitCode=1;});
