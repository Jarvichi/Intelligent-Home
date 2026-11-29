/* Shopping list action on the meal planner: preview, then apply. One attempt; an unclear result is never retried. */
'use strict';
(() => {
  const $=s=>document.querySelector(s),msg=$('#shop-message'),list=$('#shop-list'),pv=$('#shop-preview'),ap=$('#shop-apply');
  if(!pv||!ap)return;
  let revision=null;
  async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});let j={};try{j=await r.json()}catch(e){}if(!r.ok)throw j;return j;}
  const text=e=>e&&Array.isArray(e.errors)&&e.errors.length?e.errors.join(' '):'Could not reach the shopping list. Try again.';
  function clear(){revision=null;ap.hidden=true;list.replaceChildren();}
  pv.addEventListener('click',async()=>{
    pv.disabled=true;clear();msg.textContent='Checking the shopping list…';
    try{
      const r=await post('api/shopping/preview');revision=r.revision;
      for(const name of r.add){const li=document.createElement('li');li.textContent=name;list.append(li);}
      const skipped=(r.skipped||[]).length;
      if(!r.add.length){msg.textContent='Nothing to add'+(skipped?': '+skipped+' items are already on the list.':'.');revision=null;return;}
      msg.textContent=r.add.length+' to add'+(skipped?', '+skipped+' already on the list':'')+'.'+(r.live?'':' Dry run: nothing will be added.')+(r.frozen?' '+r.frozen_reason:'');
      ap.hidden=!!r.frozen;ap.textContent=r.live?'Add to shopping list':'Dry run: add to shopping list';
    }catch(e){clear();msg.textContent=text(e);}
    finally{pv.disabled=false;}
  });
  ap.addEventListener('click',async()=>{
    if(!revision)return;ap.disabled=true;pv.disabled=true;msg.textContent='Adding to the shopping list…';
    const rev=revision;revision=null;
    try{
      const r=await post('api/shopping/apply',{revision:rev});ap.hidden=true;list.replaceChildren();
      msg.textContent=r.dry_run?r.message:'Added '+r.added+' items.'+(r.notice_sent?' Discord message sent.':' The Discord message was not sent.');
    }catch(e){ap.hidden=true;msg.textContent=text(e)+(e&&e.uncertain?'':' Preview again before adding.');}
    finally{ap.disabled=false;pv.disabled=false;}
  });
})();
