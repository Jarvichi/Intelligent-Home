/* The week plan (day cards with a picker), the weekly staples switches and loading each tab's data. Writes stay off unless the add-on reports the plan as editable. */
'use strict';
(() => {
  const $=s=>document.querySelector(s), days=[['mon','Monday'],['tue','Tuesday'],['wed','Wednesday'],['thu','Thursday'],['fri','Friday'],['sat','Saturday'],['sun','Sunday']];
  const OTHERS=['Leftovers','Takeaway','Eating out','Freestyle'];
  let loaded=false,revision=null,usual=null,usualRevision=null,editable=false,recipes=[],week={},current='',pickDay='';
  const message=$('#plan-message'),daysBox=$('#plan-days'),save=$('#plan-save');
  const picker=$('#picker'),pickQ=$('#picker-q'),pickTiles=$('#picker-tiles');
  async function request(path,opts){const response=await fetch(path,opts);const body=await response.json();if(!response.ok)throw body;return body;}
  function titleOf(value){
    if(!value||value==='-')return '';
    const byId=recipes.find(r=>r.id===value);if(byId)return byId.title;
    return value;
  }
  function drawDays(){
    daysBox.replaceChildren();
    for(const [day,label] of days){
      const value=week[day]||'',name=titleOf(value),other=OTHERS.includes(value);
      const b=document.createElement('button');b.type='button';b.dataset.day=day;b.disabled=!editable;
      b.className='card ck-day'+(!name?' none':other?' other':'');
      const dn=document.createElement('span');dn.className='dn';dn.textContent=label;
      const mn=document.createElement('span');mn.className='mn';mn.textContent=name||'Not planned';
      const tag=document.createElement('span');tag.className='tag';
      tag.textContent=!name?(editable?'Tap to choose':''):other?'Not cooking':(editable?'Cooking · tap to change':'Cooking');
      b.append(dn,mn,tag);b.addEventListener('click',()=>openPicker(day,label));daysBox.append(b);
    }
  }
  function drawTiles(){
    const f=pickQ.value.toLowerCase();pickTiles.replaceChildren();
    for(const r of recipes){
      if(!r||typeof r.id!=='string'||typeof r.title!=='string'||!r.title.toLowerCase().includes(f))continue;
      const t=document.createElement('button');t.type='button';t.className='btn btn-outline ck-row';
      const b=document.createElement('b');b.textContent=r.title;const s=document.createElement('small');
      s.textContent=(r.minutes?r.minutes+' min':'')+(r.serves?(r.minutes?' · ':'')+'serves '+r.serves:'');
      t.append(b,s);t.addEventListener('click',()=>choose(r.id));pickTiles.append(t);
    }
    if(!pickTiles.children.length){const p=document.createElement('p');p.className='ih-metadata';p.textContent='No recipe found.';pickTiles.append(p);}
  }
  function openPicker(day,label){
    if(!editable)return;pickDay=day;$('#picker .ihc-dialog-title').textContent=label;pickQ.value='';drawTiles();picker.show();
  }
  function choose(value){week[pickDay]=value;picker.close('chosen');drawDays();const again=daysBox.querySelector('[data-day="'+pickDay+'"]');if(again)again.focus();message.textContent='Changed. Save the week to keep it.';}
  const chips=$('#picker-chips');
  for(const o of OTHERS.concat([''])){const c=document.createElement('button');c.type='button';c.className='btn btn-outline';c.textContent=o||'Clear day';c.addEventListener('click',()=>choose(o));chips.append(c);}
  pickQ.addEventListener('input',drawTiles);
  async function load(){
    message.textContent='Loading the week…';$('#plan-error').hidden=true;daysBox.replaceChildren();save.hidden=true;revision=null;
    try{
      const [view,list,preset]=await Promise.all([request('api/plan'),request('api/recipes'),request('api/usual-week')]);
      usual=preset.plan;usualRevision=preset.revision;
      if(!view||!view.plan||!Array.isArray(list))throw Error('invalid response');
      recipes=list;editable=view.editable===true;revision=view.revision;week={};
      for(const [day] of days)week[day]=String(view.plan[day]||'');
      drawDays();
      save.hidden=!editable;$('#plan-usual').hidden=!editable||!usual;tools();message.textContent=editable?'':'The current week is managed on the Lifestyle dashboard until the handover is complete.';loaded=true;
    }catch(e){message.textContent='';$('#plan-error').hidden=false;loaded=false;editable=false;tools();}
  }
  let staplesRevision=null;const staplesBox=$('#staples-box'),staplesMsg=$('#staples-message');
  async function loadStaples(){
    staplesMsg.textContent='';
    try{
      const view=await request('api/staples');if(!view||!view.groups)throw Error('invalid response');
      staplesRevision=view.revision;staplesBox.replaceChildren();
      if(!Object.keys(view.groups).length)staplesMsg.textContent='No staple groups yet.';
      for(const [id,g] of Object.entries(view.groups)){
        const row=document.createElement('button'),name=document.createElement('span'),knob=document.createElement('span');
        row.type='button';row.className='btn btn-outline ck-staple';row.dataset.group=id;row.setAttribute('role','switch');
        name.textContent=g.name+' ('+g.items+')';knob.className='switch';knob.setAttribute('aria-hidden','true');row.append(name,knob);
        const set=on=>{row.setAttribute('aria-checked',String(on));knob.setAttribute('aria-checked',String(on));};set(g.on===true);
        row.addEventListener('click',async()=>{const want=row.getAttribute('aria-checked')!=='true';set(want);row.disabled=true;try{const r=await request('api/staples/state',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({group:id,on:want,revision:staplesRevision})});staplesRevision=r.revision;set(r.groups[id].on===true);staplesMsg.textContent='Saved.';}catch(e){staplesMsg.textContent=(e&&Array.isArray(e.errors)?e.errors.join(' '):'Could not save the switch.');loadStaples();}finally{row.disabled=false;}});
        staplesBox.append(row);
      }
    }catch(e){staplesMsg.textContent='Could not load the staples. Open the Shopping tab again to retry.';}
  }
  $('#tab-plan').addEventListener('click',()=>{if(!loaded)load();});$('#tab-shop').addEventListener('click',loadStaples);
  $('#plan-next').addEventListener('click',()=>$('#tab-shop').click());
  $('#plan-error').addEventListener('retry',load);
  /* Page-level actions live in the tools menu; the plan ones only appear when they can work. */
  function tools(){
    const items=[{action:'reload',label:'Reload week'}];
    if(ADMIN)items.unshift({action:'status',label:'Check cooking status'});
    if(editable&&ADMIN)items.push({action:'set-usual',label:'Save as usual week'});
    $('#tools').items=items;
  }
  $('#tools').addEventListener('ih-action',async e=>{
    const action=e.detail.action;
    if(action==='status'){await session();IHToast.show(sessionText);return;}
    $('#tab-plan').click();
    if(action==='reload'){if(loaded)load();}else setUsual();
  });
  function currentWeek(){const plan={};for(const [day] of days)plan[day]=week[day]||'';return plan;}
  $('#plan-usual').addEventListener('click',()=>{if(!editable||!usual)return;for(const [day] of days)week[day]=usual[day]||'';drawDays();message.textContent='Usual week filled in. Save the week to apply it.';});
  async function setUsual(){if(!editable||!usualRevision)return;try{const result=await request('api/usual-week',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({plan:currentWeek(),revision:usualRevision})});usual=result.plan;usualRevision=result.revision;$('#plan-usual').hidden=false;message.textContent='Usual week saved. The current week has not been changed.';}catch(e){message.textContent=(e&&Array.isArray(e.errors)?e.errors.join(' '):'Could not save the usual week. Reload before trying again.');}}
  $('#plan-form').addEventListener('submit',async e=>{
    e.preventDefault();if(!editable||!revision)return;
    const plan=currentWeek();
    save.disabled=true;message.textContent='Saving the week…';
    try{const result=await request('api/plan',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({plan,revision})});revision=result.revision;message.textContent='Week saved.';}
    catch(e){message.textContent=(e&&Array.isArray(e.errors)?e.errors.join(' '):'Could not save the week. Reload before trying again.');}
    finally{save.disabled=false;}
  });
  tools();load();ready.then(tools);
})();
