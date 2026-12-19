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
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','app','ui','bus-dashboard.js'),'utf8'),{window,document,Promise,Date,Array,String,Error,URLSearchParams,Object,isFinite});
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
assert.equal(B.weekRows(page.schedule,'Bus home: ',{q:'',journey:'To home',day:'all'}).length,1);
assert.equal(B.weekRows(page.schedule,'Bus home: ',{q:'',journey:'all',day:'Monday'})[0].journey,'To college');
assert.equal(B.weekRows(page.schedule,'Bus home: ',{q:'09',journey:'all',day:'all'}).length,1);
assert.equal(B.historyRows(page.promise,{q:'zzz',journey:'all',verdict:'all'}).length,0);
assert.equal(B.historyRows(page.promise,{q:'123',journey:'all',verdict:'all'}).length,1);
assert(B.narrative({entity:'e',state:'4 min',attributes:{eta_min:4,stop:'A',arrives:'07:30',usual:'07:29',deck:'double'}}).includes('about 4 min from A'));
assert(B.narrative({entity:'e',state:'No bus yet',attributes:{stop:'A'}}).includes('No bus on the road yet'));
assert(B.narrative({entity:'e',state:'Off',attributes:{note:'Weekend'}}).includes('Not watching'));
assert.equal(B.narrative({entity:'',state:null,attributes:{}}),'Not set up yet.');
const calls=[];
const watchState={watches:[{id:'a1b2c3d4a1b2c3d4',journey:'morning',journey_label:'To college',stop:'lh',stop_name:'Listers Hill',time:'07:29',name:'Usual',days:['mon','tue']}],stops:{morning:[{key:'lh',name:'Listers Hill',code:'X'}],return:[]},days:[]};
const api=async(p,o)=>{calls.push([p,o&&o.method||'GET']);if(p==='bus/page')return page;if(p==='bus/types'&&!o)return {unknown:[{code:'999'}]};if(p==='bus/watch')return watchState;if(p.startsWith('bus/lookup'))return {stops:[{key:'lh',name:'Listers Hill'}],next:[{when:'Today',time:'07:29',stop_name:'Listers Hill',journey_label:'To college',name:''}],live:null,live_note:'Live buses need the ih_data hub'};return {};};
const buttons=(root,label)=>root.all().filter(e=>e.tag==='button'&&e.textContent===label);
const click=(root,label,last)=>{const b=buttons(root,label);return b[last?b.length-1:0].onclick();};
const tick=()=>new Promise(r=>setTimeout(r,0));
(async()=>{
 const root=new Element('main');
 await B.start(root,{api,json:(m,b)=>({method:m,body:JSON.stringify(b)})});
 let t=root.text();
 assert(['College bus','Double-decker','Look up','Watches'].every(x=>t.includes(x)),'sub-tabs');
 assert(t.includes('On time')&&t.includes('Not set up')&&t.includes('Usual weekly buses'));
 assert(!t.includes('Journey history')&&!t.includes('Record a confirmed bus type'),'promise is not on the college page');
 assert(!t.includes('Transport dashboard'));
 click(root,'Double-decker'); await new Promise(r=>setTimeout(r,0));
 t=root.text(); assert(t.includes('Journey history')&&t.includes('999')&&t.includes('Promised journey')&&!t.includes('Usual weekly buses'));
 const select=root.all().find(e=>e.tag==='select'&&e.attributes['aria-label']==='Type of 999');
 select.value='double';await select.onchange();
 assert.deepStrictEqual(calls.find(c=>c[1]==='POST'),['bus/types','POST']);
 click(root,'Look up'); await tick();
 await click(root,'Look up',true); await tick();
 t=root.text(); assert(t.includes('Next usual buses')&&t.includes('Listers Hill')&&t.includes('ih_data hub'));
 assert(calls.some(c=>c[0].startsWith('bus/lookup?')&&c[0].includes('route=')));
 click(root,'Watches'); await tick();
 t=root.text(); assert(t.includes('Scheduled watches')&&t.includes('Usual')&&t.includes('Add a watch')&&t.includes('Mon, Tue'));
 const name=root.all().find(e=>e.attributes&&e.attributes['aria-label']==='Name'); name.value='Wed lesson';
 const wed=root.all().find(e=>e.attributes&&e.attributes['aria-label']==='Wednesday'); wed.checked=true;
 const stop=root.all().find(e=>e.tag==='select'&&e.attributes['aria-label']==='Stop'); stop.value='lh';
 await click(root,'Add watch');
 const post=calls.filter(c=>c[0]==='bus/watch'&&c[1]==='POST'); assert.equal(post.length,1);
 click(root,'Edit'); await tick(); assert(root.text().includes('Edit watch')&&root.text().includes('Save changes'));
 const rm=buttons(root,'Remove')[0]; await rm.onclick(); assert.equal(rm.textContent,'Confirm removal'); await rm.onclick();
 assert(calls.some(c=>c[0]==='bus/watch/a1b2c3d4a1b2c3d4'&&c[1]==='DELETE'));
 console.log('Native Buses tab: sub-tabs, status, timetable, double-decker record, look-up and watch form all render and call the API.');
})().catch(e=>{console.error(e);process.exitCode=1;});
assert.deepStrictEqual(Array.from(B.windowCells({stop:'',days:['mon','fri'],start:'07:00',end:'09:00',adj:''})),['All stops','Mon, Fri','07:00','09:00']);
assert.equal(B.windowCells({stop:'s1',days:['sat'],start:'07:45',end:'',adj:'+25'})[3],'usual time +25');
