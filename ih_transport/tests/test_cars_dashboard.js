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
const hass={states:{'sensor.example':{attributes:{n:2,rows:[{t:'2026-12-01 09:00',cost:'£2.00'},{t:'2026-11-30 09:00',cost:'£3.00'}]}}},callWS:async query=>{assert.equal(query.type,'lovelace/config'); return {views:[{path:'cars',sections:[{cards:[{type:'custom:house-cars-card',plates:{example:'PRIVATE'}},{type:'heading',heading:'Charging history'},{type:'markdown',content:'template'},{type:'custom:house-table-card',entity:'sensor.example'},{type:'heading',heading:'Polestar 2'},{type:'custom:house-table-card',entity:'sensor.example_summary',attribute:'rows'}]}]}]};},callApi:async()=> '**£10** this month'};
const host={hass,dispatchEvent:event=>seen.push(event)};
const top={document:{querySelector:()=>host,createElement:tag=>new Node(tag)},customElements:{get:()=>true},CustomEvent:class{constructor(type,init){this.type=type;this.detail=init.detail;}}};
const window={top,customElements:{get:()=>true}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','app','ui','cars-dashboard.js'),'utf8'),{window,document,Date,Promise,Set,String,Error,Intl,Number});
(async()=>{
 const root=new Node('div'); await window.IHCarsDashboard.start(root);
 assert.deepEqual(root.children.map(n=>n.tag),['house-cars-card','h3','p','div','house-table-card']);
 assert.equal(root.children[0].config.plates.example,'PRIVATE'); assert.equal(root.children[0].hass,hass);
 assert.equal(root.children[2].children[1].textContent,'£10');
 assert.equal(root.children[4].config.entity,'sensor.example');
 assert.equal(root.children.some(node=>node.config?.entity==='sensor.example_summary'),false);
 const totals=window.IHCarsDashboard.chargeTotals(hass.states['sensor.example'],new Date('2026-12-15T12:00:00'));
 assert.equal(totals.month,2); assert.equal(totals.previous,3); assert.equal(totals.year,5); assert.equal(totals.all,5);
 assert.equal(window.IHCarsDashboard.chargeTotals({attributes:{n:3,rows:hass.states['sensor.example'].attributes.rows}}),null);
 window.IHCarsDashboard.refresh(); assert.equal(root.children[4].hass,hass);
 handlers['hass-more-info']({detail:{entityId:'sensor.example'}}); assert.equal(seen[0].detail.entityId,'sensor.example');
 console.log('Cars dashboard reuses the live view and keeps cards connected to Home Assistant.');
})().catch(e=>{console.error(e);process.exitCode=1;});
