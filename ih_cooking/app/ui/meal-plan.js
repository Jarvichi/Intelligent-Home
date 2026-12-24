/* Cooking tabs (Plan / Recipes / Shopping) and the week plan: day cards with a picker. Writes stay off unless the add-on reports the plan as editable. */
'use strict';
(() => {
  const $=s=>document.querySelector(s), days=[['mon','Monday'],['tue','Tuesday'],['wed','Wednesday'],['thu','Thursday'],['fri','Friday'],['sat','Saturday'],['sun','Sunday']];
  const OTHERS=['Leftovers','Takeaway','Eating out','Freestyle'];
  let loaded=false,revision=null,usual=null,usualRevision=null,editable=false,recipes=[],week={},current='',pickDay='';
  let recipeListHidden=false,recipeViewHidden=true;
  const panel=$('#plan-panel'),shopPanel=$('#shop-panel'),message=$('#plan-message'),daysBox=$('#plan-days'),save=$('#plan-save');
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
      b.className='day'+(!name?' none':other?' other':'');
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
      const t=document.createElement('button');t.type='button';t.className='tile';
      const b=document.createElement('b');b.textContent=r.title;const s=document.createElement('small');
      s.textContent=(r.minutes?r.minutes+' min':'')+(r.serves?(r.minutes?' · ':'')+'serves '+r.serves:'');
      t.append(b,s);t.addEventListener('click',()=>choose(r.id));pickTiles.append(t);
    }
    if(!pickTiles.children.length){const p=document.createElement('p');p.className='m';p.textContent='No recipe found.';pickTiles.append(p);}
  }
  function openPicker(day,label){
    if(!editable)return;pickDay=day;$('#picker-title').textContent=label;pickQ.value='';drawTiles();
    if(typeof picker.showModal==='function')picker.showModal();else picker.setAttribute('open','');
  }
  function closePicker(){if(typeof picker.close==='function')picker.close();else picker.removeAttribute('open');}
  function choose(value){week[pickDay]=value;closePicker();drawDays();message.textContent='Changed. Save the week to keep it.';}
  const chips=$('#picker-chips');
  for(const o of OTHERS.concat([''])){const c=document.createElement('button');c.type='button';c.textContent=o||'Clear day';c.addEventListener('click',()=>choose(o));chips.append(c);}
  pickQ.addEventListener('input',drawTiles);$('#picker-close').addEventListener('click',closePicker);
  async function load(){
    message.textContent='Loading the week…';daysBox.replaceChildren();save.hidden=true;revision=null;
    try{
      const [view,list,preset]=await Promise.all([request('api/plan'),request('api/recipes'),request('api/usual-week')]);
      usual=preset.plan;usualRevision=preset.revision;
      if(!view||!view.plan||!Array.isArray(list))throw Error('invalid response');
      recipes=list;editable=view.editable===true;revision=view.revision;week={};
      for(const [day] of days)week[day]=String(view.plan[day]||'');
      drawDays();
      save.hidden=!editable;$('#plan-usual').hidden=!editable||!usual;$('#plan-set-usual').hidden=!editable;message.textContent=editable?'':'The current week is managed on the Lifestyle dashboard until the handover is complete.';loaded=true;
    }catch(e){message.textContent='Could not load the meal plan. Try again.';loaded=false;}
  }
  let staplesRevision=null;const staplesBox=$('#staples-box'),staplesMsg=$('#staples-message');
  async function loadStaples(){
    staplesMsg.textContent='';
    try{
      const view=await request('api/staples');if(!view||!view.groups)throw Error('invalid response');
      staplesRevision=view.revision;staplesBox.replaceChildren();
      for(const [id,g] of Object.entries(view.groups)){
        const label=document.createElement('label'),box=document.createElement('input');box.type='checkbox';box.checked=g.on===true;box.dataset.group=id;box.setAttribute('role','switch');
        box.addEventListener('change',async()=>{box.disabled=true;try{const r=await request('api/staples/state',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({group:id,on:box.checked,revision:staplesRevision})});staplesRevision=r.revision;box.checked=r.groups[id].on===true;staplesMsg.textContent='Saved.';}catch(e){staplesMsg.textContent=(e&&Array.isArray(e.errors)?e.errors.join(' '):'Could not save the switch.');loadStaples();}finally{box.disabled=false;}});
        label.append(box,document.createTextNode(g.name+' ('+g.items+')'));staplesBox.append(label);
      }
    }catch(e){staplesMsg.textContent='Could not load the staples. Try again.';}
  }
  function showTab(name){
    if(current==='recipes'){recipeListHidden=$('#list').hidden;recipeViewHidden=$('#view').hidden;}
    current=name;
    panel.hidden=name!=='plan';shopPanel.hidden=name!=='shop';
    const rec=name==='recipes';
    $('#list').hidden=!rec||recipeListHidden;$('#view').hidden=!rec||recipeViewHidden;$('#feedback').hidden=!rec;$('#notes-status').hidden=!rec;
    for(const [id,t] of [['plan','plan'],['recipes','recipes'],['shop','shop']]){const b=$('#tab-'+id);b.setAttribute('aria-pressed',String(t===name));b.setAttribute('aria-selected',String(t===name));}
    if(name==='plan'&&!loaded)load();
    if(name==='shop')loadStaples();
  }
  $('#tab-plan').addEventListener('click',()=>showTab('plan'));$('#tab-recipes').addEventListener('click',()=>showTab('recipes'));$('#tab-shop').addEventListener('click',()=>showTab('shop'));
  $('#plan-next').addEventListener('click',e=>{e.preventDefault();showTab('shop');});
  $('#plan-reload').addEventListener('click',load);
  function currentWeek(){const plan={};for(const [day] of days)plan[day]=week[day]||'';return plan;}
  $('#plan-usual').addEventListener('click',()=>{if(!editable||!usual)return;for(const [day] of days)week[day]=usual[day]||'';drawDays();message.textContent='Usual week filled in. Save the week to apply it.';});
  $('#plan-set-usual').addEventListener('click',async()=>{if(!editable||!usualRevision)return;const btn=$('#plan-set-usual');btn.disabled=true;try{const result=await request('api/usual-week',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({plan:currentWeek(),revision:usualRevision})});usual=result.plan;usualRevision=result.revision;$('#plan-usual').hidden=false;message.textContent='Usual week saved. The current week has not been changed.';}catch(e){message.textContent=(e&&Array.isArray(e.errors)?e.errors.join(' '):'Could not save the usual week. Reload before trying again.');}finally{btn.disabled=false;}});
  $('#plan-form').addEventListener('submit',async e=>{
    e.preventDefault();if(!editable||!revision)return;
    const plan=currentWeek();
    save.disabled=true;message.textContent='Saving the week…';
    try{const result=await request('api/plan',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({plan,revision})});revision=result.revision;message.textContent='Week saved.';}
    catch(e){message.textContent=(e&&Array.isArray(e.errors)?e.errors.join(' '):'Could not save the week. Reload before trying again.');}
    finally{save.disabled=false;}
  });
  showTab('plan');
})();
