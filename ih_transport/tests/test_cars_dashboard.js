/* Run with node ih_transport/tests/test_cars_dashboard.js */
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');
class Node {
  constructor(tag) { this.tag=tag; this.children=[]; this.textContent=''; }
  append(...items) { for (const item of items) item.tag === '#fragment' ? this.children.push(...item.children) : this.children.push(item); }
  replaceChildren(...items) { this.children=[]; this.append(...items); }
  setConfig(config) { this.config=config; }
}
const handlers = {};
const document={createElement:tag=>new Node(tag),createDocumentFragment:()=>new Node('#fragment'),createTextNode:text=>({tag:'#text',textContent:text}),addEventListener:(type,cb)=>{handlers[type]=cb;}};
const seen=[];
const hass={callWS:async query=>{assert.equal(query.type,'lovelace/config'); return {views:[{path:'cars',sections:[{cards:[{type:'custom:house-cars-card',plates:{example:'PRIVATE'}},{type:'heading',heading:'Charging history'},{type:'markdown',content:'template'},{type:'custom:house-table-card',entity:'sensor.example'}]}]}]};},callApi:async()=> '**£10** this month'};
const host={hass,dispatchEvent:event=>seen.push(event)};
const top={document:{querySelector:()=>host,createElement:tag=>new Node(tag)},customElements:{get:()=>true},CustomEvent:class{constructor(type,init){this.type=type;this.detail=init.detail;}}};
const window={top};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','app','ui','cars-dashboard.js'),'utf8'),{window,document,Date,Promise,Set,String,Error});
(async()=>{
 const root=new Node('div'); await window.IHCarsDashboard.start(root);
 assert.deepEqual(root.children.map(n=>n.tag),['house-cars-card','h3','p','house-table-card']);
 assert.equal(root.children[0].config.plates.example,'PRIVATE'); assert.equal(root.children[0].hass,hass);
 assert.equal(root.children[2].children[1].textContent,'£10');
 assert.equal(root.children[3].config.entity,'sensor.example');
 window.IHCarsDashboard.refresh(); assert.equal(root.children[3].hass,hass);
 handlers['hass-more-info']({detail:{entityId:'sensor.example'}}); assert.equal(seen[0].detail.entityId,'sensor.example');
 console.log('Cars dashboard reuses the live view and keeps cards connected to Home Assistant.');
})().catch(e=>{console.error(e);process.exitCode=1;});
