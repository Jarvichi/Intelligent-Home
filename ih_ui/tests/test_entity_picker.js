/* Run with node ih_ui/tests/test_entity_picker.js. */
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');
class Element {
  constructor(tag) { this.tagName=tag; this.children=[]; this.handlers={}; this.attributes={}; this.dataset={}; this.value=''; this.hidden=false; this.textContent=''; this.classList={toggle(){}}; }
  setAttribute(k,v){this.attributes[k]=v;} removeAttribute(k){delete this.attributes[k];}
  addEventListener(k,fn){this.handlers[k]=fn;} append(...nodes){this.children.push(...nodes);}
  replaceChildren(){this.children=[];}
  insertAdjacentElement(_, node){this.next=node;}
  focus(){document.activeElement=this;}
}
const document={activeElement:null,createElement:tag=>new Element(tag)};
const window={};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','entity-picker.js'),'utf8'),{window,document,setTimeout,Promise,Array,String});
(async()=>{
  const input=new Element('input'); let calls=0;
  const control=window.IHEntityPicker.attach(input,async()=>{calls++;return [{id:'sensor.demo_battery',name:'Example battery',state:'80%'},{id:'sensor.demo_range',name:'Example range',state:'120 mi'}];},{hints:['battery']});
  input.focus(); await input.handlers.focus();
  const list=input.next; assert.equal(list.hidden,false); assert.equal(list.children.length,2);
  assert.equal(list.children[0].children[0].textContent,'Example battery');
  assert.equal(list.children[0].children[1].textContent,'sensor.demo_battery · 80%');
  input.handlers.keydown({key:'ArrowDown',preventDefault(){}});
  input.handlers.keydown({key:'Enter',preventDefault(){}});
  assert.equal(control.value(),'sensor.demo_battery'); assert.equal(input.value,'Example battery');
  input.value='range'; input.handlers.input(); assert.equal(list.children.length,1);
  list.children[0].handlers.click(); assert.equal(control.value(),'sensor.demo_range'); assert.equal(calls,1);
  input.value='sensor.manual'; input.handlers.input(); assert.equal(control.value(),'sensor.manual');
  const failed=new Element('input'); window.IHEntityPicker.attach(failed,async()=>{throw new Error('offline');});
  failed.focus(); await failed.handlers.focus(); assert.match(failed.next.next.textContent,/Unable to load entities/);
  console.log('Shared entity picker search, selection, fallback and error handling passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
