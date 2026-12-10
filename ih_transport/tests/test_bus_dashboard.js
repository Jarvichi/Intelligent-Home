/* Run with node ih_transport/tests/test_bus_dashboard.js. */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.attributes={};this.textContent='';this.className='';}
  setAttribute(k,v){this.attributes[k]=v;} append(...c){this.children.push(...c);} replaceChildren(...c){this.children=[...c];}
  contains(){return false;}
  all(){return [this,...this.children.flatMap(c=>c.all?c.all():[])];}
  text(){return this.all().map(e=>e.textContent).join('|');}
}
const document={activeElement:null,createElement:tag=>new Element(tag)};
const window={};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','app','ui','bus-dashboard.js'),'utf8'),{window,document,Promise,Date,Array,String,Error});
const B=window.IHBusDashboard;
const page={
 morning:{entity:'sensor.bus',state:'On time',attributes:{stop:'High St',eta_min:4,deck:'double',late_min:0}},
 home:{entity:'',state:null,attributes:{}},
 promise:{entity:'sensor.p',state:'3',attributes:{summary:'Promised journey, 3 day(s).',rows:[
  {date:'2026-12-01',journey:'morning',scheduled:'07:40',stop:'A (x)',verdict:'kept',label:'Kept',bus:'123'},
  {date:'2026-12-02',journey:'return',scheduled:'16:10',stop:'B',verdict:'broken',label:'Broken',bus:'-'},
  {date:'2026-12-02',journey:'morning',scheduled:'07:40',stop:'A',verdict:'unknown',label:'Unknown',bus:'-'}]}},
 schedule:{entity:'sensor.s',state:'2',attributes:{rows:{sun:[['S','09:00']],mon:[['A','07:40']],fri:[['A','07:40'],['Bus home: B','16:10']]},closed:[['2026-12-20','2027-01-03','Holiday']]}}};
assert.deepStrictEqual(Array.from(B.weeklyRows(page.schedule)).map(r=>r.day),['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']);
assert.equal(B.weeklyRows(page.schedule)[4].times.length,2);assert.equal(B.weeklyRows(page.schedule)[1].times.length,0);
assert.equal(B.weeklyRows(null).length,7);
assert.equal(B.closedRows(page.schedule).length,1);
assert.deepStrictEqual(Array.from(B.statusFields(page.morning)).map(f=>f[0]),['Stop','Minutes away','Minutes late','Deck']);
assert.equal(B.historyRows(page.promise,{journey:'all',verdict:'all'}).length,3);
assert.equal(B.historyRows(page.promise,{journey:'return',verdict:'all'}).length,1);
assert.equal(B.historyRows(page.promise,{journey:'morning',verdict:'kept'})[0].bus,'123');
assert.equal(B.historyRows(page.promise,{journey:'all',verdict:'all'})[0].scheduled,'16:10');
assert.equal(B.historyRows(page.promise,{journey:'all',verdict:'all'})[0].date,'2026-12-02');
assert.equal(B.historyRows(null).length,0);
const calls=[];
const api=async(p,o)=>{calls.push([p,o&&o.method||'GET']);if(p==='bus/page')return page;if(p==='bus/types'&&!o)return {unknown:[{code:'999'}]};return {};};
(async()=>{
 const root=new Element('main');
 await B.start(root,{api,json:(m,b)=>({method:m,body:JSON.stringify(b)})});
 const t=root.text();
 assert(t.includes('On time')&&t.includes('Not set up')&&t.includes('Weekly timetable')&&t.includes('Journey history'));
 assert(!t.includes('Transport dashboard'));
 assert(t.includes('999'));
 const select=root.all().find(e=>e.tag==='select'&&e.attributes['aria-label']==='Type of 999');
 select.onchange.call(null);
 select.value='double';await select.onchange();
 assert.deepStrictEqual(calls.find(c=>c[1]==='POST'),['bus/types','POST']);
 console.log('Native Buses tab renders status, timetable, history and bus types.');
})().catch(e=>{console.error(e);process.exitCode=1;});
