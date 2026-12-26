/* Recipes (list, view, editor, cook start), the cooking status, the tools menu and the tabs. */
'use strict';
const RK='ro'+'b_';
const $=s=>document.querySelector(s);let ALL=[],CUR=null,STEP_DRAFT=[],ADMIN=false;
const esc=t=>String(t==null?'':t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function api(p,o){const r=await fetch(p,o);const j=await r.json();if(!r.ok)throw j;return j}

/* Tap again to confirm (no native dialogs: they can crash the Home Assistant app). The second tap must come after
   400 ms (so a double tap does not confirm) and within 5 s. */
function tapAgain(button,armedText,action){
  const label=button.textContent;let armed=0,timer=0;
  const reset=()=>{armed=0;clearTimeout(timer);button.textContent=label};
  button.addEventListener('click',async()=>{
    if(!armed){armed=Date.now();button.textContent=armedText();timer=setTimeout(reset,5000);return}
    if(Date.now()-armed<400)return;
    reset();button.disabled=true;try{await action()}finally{button.disabled=false}
  });
  return reset;
}

/* Tabs */
IHUI.ihTabs($('#tabs'),[$('#plan-panel'),$('#recipes-panel'),$('#shop-panel')]);
$('#tabs').addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key))document.activeElement.click()});
function trail(){
  const inRecipe=!$('#view').hidden&&!$('#recipes-panel').hidden&&CUR;
  IHNav.setTrail(inRecipe?[{label:'Recipes',onClick:()=>{$('#view').hidden=true;$('#list').hidden=false;trail()}}]:[],inRecipe?(CUR.title||CUR.name):'Cooking');
}
$('#tabs').addEventListener('click',trail);

/* Cooking status: shown only while something cooks; the mode chip only when control is not live. */
let sessionText='Checking cooking status…';
async function session(){
  try{
    const j=await api('api/cook');
    const checked=' · checked '+new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
    sessionText=(j.running?(j.title||'Cooking')+' · serving '+(j.eat||'time unavailable')+' · '+j.done+' of '+j.steps+' steps complete':'No cooking session running')+checked;
    $('#session').textContent=sessionText;$('#session-card').hidden=!j.running;$('#session-error').hidden=true;
    const chip=$('#mode-chip'),mode=j.live?'live':j.mode==='off'?'off':'dry';
    chip.setAttribute('explain',mode==='off'?'Cook control is switched off in the Cooking add-on options.':j.mode==='live'?'Cook control is set to live but a safety check is blocking it, so nothing is spoken or switched on. Check the Cooking add-on options.':'Cooking steps are only logged: nothing is spoken or switched on. Change this in the Cooking add-on options.');
    chip.setAttribute('mode',mode);
  }catch(e){sessionText='Cooking status unavailable. Try checking again.';$('#session-card').hidden=true;$('#session-error').hidden=false}
}
$('#session-error').addEventListener('retry',session);

/* Recipe list */
function meta(r){return [r.minutes?r.minutes+' min':'',r.serves?'serves '+r.serves:'',r.oven?r.oven+'C':''].filter(Boolean).join(' · ')}
function draw(){
  const f=$('#recipe-filter').values(),q=f.search.trim().toLowerCase(),by=$('#recipe-sort').value;
  const matches=ALL.filter(r=>r.title.toLowerCase().includes(q)
      &&(!f.time||(f.time==='long'?r.minutes>60:r.minutes<=Number(f.time)))
      &&(!f.oven||(f.oven==='yes')===!!r.oven))
    .sort((a,b)=>(by==='minutes'?a.minutes-b.minutes:0)||a.title.localeCompare(b.title));
  const active=!!(q||f.time||f.oven);
  $('#list-loading').hidden=true;$('#list-head').hidden=!ALL.length;
  $('#recipe-count').textContent=active?'Showing '+matches.length+' of '+ALL.length+' recipes':ALL.length+' recipes';
  const empty=$('#list-empty');empty.hidden=matches.length>0;
  empty.setAttribute('message',ALL.length?'No recipes match. Reset the filters to see all recipes.':'No recipes yet. Create your first recipe.');
  $('#items').innerHTML=matches.map(r=>`<button type="button" class="btn btn-outline ck-row" data-id="${esc(r.id)}"><span>${esc(r.title)}</span><small>${esc(meta(r))}</small></button>`).join('');
}
async function init(){
  $('#list-error').hidden=true;$('#list-loading').hidden=false;
  try{ALL=await api('api/recipes');draw()}catch(e){$('#list-loading').hidden=true;$('#list-error').setAttribute('message',e.error||'Could not load recipes.');$('#list-error').hidden=false}
}
$('#list-error').addEventListener('retry',init);
$('#recipe-filter').addEventListener('ih-filter',()=>{if($('#list-loading').hidden&&$('#list-error').hidden)draw()});
$('#recipe-sort').addEventListener('change',draw);
$('#new').onclick=()=>{CUR={title:'',oven:null,serves:'',steps:[],prep:[],shopping:[],_new:true};edit()};
$('#items').onclick=e=>{const i=e.target.closest('[data-id]');if(i)openRecipe(i.dataset.id)};

/* One recipe */
function feedback(text){$('#feedback').textContent=text;$('#feedback').hidden=!text}
async function openRecipe(id){try{feedback('');CUR=await api('api/recipes/'+encodeURIComponent(id));CUR._id=id;show();$('#view h2').focus()}catch(e){feedback(e.error||'Could not open this recipe.')}}
const bullets=a=>(a||[]).length?'<ul class="ck-items">'+a.map(p=>'<li>'+esc(p)+'</li>').join('')+'</ul>':'<p class="ih-metadata">none</p>';
function show(){
  const r=CUR,st=[...(r.steps||[])].sort((a,b)=>b.before-a.before);
  $('#list').hidden=true;$('#view').hidden=false;
  $('#view').innerHTML=`<div class="card"><h2 tabindex="-1">${esc(r.title||r.name)}</h2><p class="ih-metadata">${r.oven?'Oven '+esc(r.oven)+'C · ':''}${r.serves?'Serves '+esc(r.serves)+' · ':''}Food reminder ${esc(r[RK+'minutes']??15)} min before</p>
    <h3>Step timeline · before serving</h3><div>${st.map(s=>`<div class="ck-step"><b>${esc(s.before)} min</b><span>${esc(s.text)}</span></div>`).join('')}</div>
    <h3>Equipment</h3>${bullets(r.equipment)}
    <h3>Food reminder note</h3><p>${esc(r[RK+'note']||'Standard message')}</p>
    <h3>Prep</h3>${bullets(r.prep)}
    <h3>Shopping</h3>${bullets(r.shopping)}
    ${ADMIN?'<div class="ck-bar"><button id="ed" class="btn btn-outline" type="button" aria-haspopup="dialog">Edit</button><button id="cook" class="btn" type="button">Cook this now</button></div>':''}<div id="msg" class="ck-msg" role="status" aria-live="polite"></div></div>`;
  if(ADMIN){$('#ed').onclick=edit;$('#cook').onclick=cook}trail();
}

/* Editor (modal). Only Cancel closes it: a stray tap outside must not lose typed text. */
const editor=$('#editor');
editor.addEventListener('click',e=>{if(e.target===editor)e.stopImmediatePropagation()},true);
editor.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation()}},true);
const lines=a=>(a||[]).join('\n'),unl=t=>t.split('\n').map(x=>x.trim()).filter(Boolean);
const field=(id,label,control)=>`<ih-field><label for="${id}">${label}</label>${control}</ih-field>`;
function edit(){
  const r=CUR;STEP_DRAFT=(r.steps||[]).map((s,i)=>({...s,...(r._new?{}:{_original_index:i,_original_text:s.text})}));
  if(!STEP_DRAFT.length)STEP_DRAFT=[{before:0,text:'',short:''}];
  $('#editor .ihc-dialog-title').textContent=r._new?'New recipe':'Edit: '+(r.title||r.name);
  $('#editor-body').innerHTML=field('e_title','Title',`<input id="e_title" maxlength="120" value="${esc(r.title||r.name)}">`)
    +'<div class="ck-fields">'+field('e_oven','Oven (C)',`<input id="e_oven" type="number" value="${esc(r.oven||'')}">`)+field('e_serves','Serves',`<input id="e_serves" value="${esc(r.serves||'')}">`)+field('e_kid','Food reminder (min before)',`<input id="e_kid" type="number" value="${esc(r[RK+'minutes']??15)}">`)+'</div>'
    +field('e_note','Food reminder note',`<textarea id="e_note" maxlength="1000">${esc(r[RK+'note']||'')}</textarea>`)
    +'<p class="ih-metadata">Included with the food reminder. Leave blank for the standard message.</p><h3>Step timeline</h3><p class="ih-metadata">Set minutes before serving, the full instruction and an optional short display label. Existing step settings are kept when you edit the wording.</p><div id="step-fields" class="ck-list"></div><button id="add-step" class="btn btn-outline" type="button">Add step</button>'
    +field('e_equipment','Equipment (one item per line)',`<textarea id="e_equipment">${esc(lines(r.equipment))}</textarea>`)
    +field('e_prep','Prep (one per line)',`<textarea id="e_prep">${esc(lines(r.prep))}</textarea>`)
    +field('e_shop','Shopping (one per line)',`<textarea id="e_shop">${esc(lines(r.shopping))}</textarea>`)
    +'<p id="e_msg" class="ck-msg err" role="alert"></p>';
  drawStepFields();
  $('#add-step').onclick=()=>{captureSteps();STEP_DRAFT.push({before:0,text:'',short:''});drawStepFields();$('#step-fields').lastElementChild.querySelector('textarea').focus()};
  editor.show();
}
$('#cx').onclick=()=>editor.close('cancel');
function captureSteps(){document.querySelectorAll('.ck-step-editor').forEach((row,i)=>{const time=row.querySelector('[data-step-time]').value.trim();Object.assign(STEP_DRAFT[i],{before:time===''?NaN:Number(time),text:row.querySelector('[data-step-text]').value.trim(),short:row.querySelector('[data-step-short]').value.trim()})})}
function drawStepFields(){
  $('#step-fields').innerHTML=STEP_DRAFT.map((step,i)=>`<fieldset class="card ck-step-editor"><legend>Step ${i+1}</legend><div class="ck-fields">${field('step-time-'+i,'Minutes before serving',`<input id="step-time-${i}" data-step-time type="number" min="0" max="600" step="1" value="${Number.isFinite(step.before)?step.before:''}">`)}${field('step-short-'+i,'Short display label',`<input id="step-short-${i}" data-step-short maxlength="34" value="${esc(step.short||'')}">`)}</div><p class="ih-metadata">Label: up to 34 characters. Blank uses the beginning of the instruction.</p>${field('step-text-'+i,'Instruction',`<textarea id="step-text-${i}" data-step-text maxlength="600">${esc(step.text)}</textarea>`)}<button type="button" class="btn btn-outline" data-remove-step="${i}" ${STEP_DRAFT.length===1?'disabled':''}>Remove step ${i+1}</button></fieldset>`).join('');
  $('#step-fields').onclick=e=>{const b=e.target.closest('[data-remove-step]');if(!b)return;captureSteps();STEP_DRAFT.splice(Number(b.dataset.removeStep),1);drawStepFields()};
}
async function save(){
  const num=v=>v===''?null:Number(v),fail=t=>{$('#e_msg').textContent=t};
  fail('');
  if(!$('#e_title').value.trim())return fail('Enter a recipe title.');
  captureSteps();const steps=STEP_DRAFT.map(step=>{const out={before:step.before,text:step.text,short:step.short||''};if(Number.isInteger(step._original_index)){out._original_index=step._original_index;out._original_text=step._original_text}else out._new_step=true;return out});
  if(!steps.length||steps.some(s=>!Number.isInteger(s.before)||s.before<0||s.before>600||!s.text))return fail('Each step needs an instruction and whole minutes from 0 to 600.');
  const d={title:$('#e_title').value.trim(),oven:num($('#e_oven').value),serves:(v=>/^\d+$/.test(v)?Number(v):v)($('#e_serves').value.trim()),[RK+'minutes']:num($('#e_kid').value)??15,steps,equipment:unl($('#e_equipment').value),[RK+'note']:$('#e_note').value.trim(),prep:unl($('#e_prep').value),shopping:unl($('#e_shop').value)};
  if(!CUR._new&&CUR._revision)d._revision=CUR._revision;
  const saveButton=$('#sv');saveButton.disabled=true;saveButton.textContent='Saving…';
  try{
    const isNew=!!CUR._new;let id=CUR._id;
    if(isNew){id=(await api('api/recipes',{method:'POST',body:JSON.stringify(d)})).created}
    else await api('api/recipes/'+id,{method:'PUT',body:JSON.stringify(d)});
    CUR=await api('api/recipes/'+id);CUR._id=id;ALL=await api('api/recipes');draw();editor.close('saved');show();
    msg(isNew?'Created':'Saved (backup kept)','good');publication();
  }
  catch(e){fail((e.errors||[e.error||'failed']).join('; '))}
  finally{saveButton.disabled=false;saveButton.textContent='Save'}
}
$('#sv').onclick=save;
function msg(t,c){const m=$('#msg');if(m){m.textContent=t;m.className='ck-msg '+(c||'')}}

/* Cooking mode */
function cook(){
  const id=CUR._id,title=CUR.title||CUR.name;
  $('#msg').innerHTML=`<div class="ck-bar"><ih-field><label for="eat">Eat time</label><input id="eat" type="time" value="18:30"></ih-field><button id="go" class="btn" type="button">Start cooking mode</button></div><p class="ih-metadata">Starts spoken steps on the kitchen HomePod and the wall display cooking screen.</p>`;
  const reset=tapAgain($('#go'),()=>'Tap again to start for '+$('#eat').value,async()=>{
    const eat=$('#eat').value;
    try{
      const j=await api('api/cook',{method:'POST',body:JSON.stringify({name:id,eat})});
      // The add-on returns [time, text] pairs.
      const sl=(j.steps||[]).map(x=>Array.isArray(x)?x:[x.at||x.time,x.text||x.short]).map(([at,text])=>'<div class="ck-step"><b>'+esc(at)+'</b><span>'+esc(text)+'</span></div>').join('');
      $('#msg').className='ck-msg';
      $('#msg').innerHTML='<p class="good">'+esc(j.dry_run?'Test mode: nothing is sent. Would cook '+title+' to eat at '+eat+'.':'Cooking started: '+title+', to eat at '+eat+'.')+'</p><div>'+sl+'</div><div class="ck-bar"><button id="stat" class="btn btn-outline" type="button">Cook status</button><button id="stop" class="btn btn-destructive" type="button">Stop cooking</button></div><p id="cs" class="ih-metadata"></p>';
      $('#stat').onclick=async()=>{$('#cs').textContent='Refreshing session status…';await session();$('#cs').textContent=sessionText};
      tapAgain($('#stop'),()=>'Tap again to stop cooking',async()=>{try{await api('api/cook/stop',{method:'POST',body:'{}'});$('#cs').textContent='Stop requested';await session();setTimeout(session,4000)}catch(e){msg('Stop failed. Try again.','err')}});
      session();
    }catch(e){msg((e.errors||['Could not start cooking.']).join('; '),'err')}
  });
  $('#eat').addEventListener('input',reset);
}

/* Recipe notes (published copies of the recipes) */
async function publication(){
  const words={paused:'automatic publishing is paused in the Cooking add-on options.',setup:'publishing needs setup in the Cooking add-on options.',review:'manual changes need review.',error:'sync was not completed.',ok:'up to date.'};
  try{const state=await api('api/publication');$('#notes-status').textContent='Recipe notes: '+(words[state.state]||'publishing is ready.')}
  catch(e){$('#notes-status').textContent='Recipe notes: status unavailable.'}
}
/* Family get the week, the recipes and the shopping list; the add-on refuses the rest, so the page does not offer it. */
const ready=api('api/me').then(j=>{ADMIN=j.admin===true}).catch(()=>{}).then(()=>{
  if(!ADMIN){document.querySelector('ih-nav').removeAttribute('data-home-href');return}
  $('#new').hidden=false;$('#notes-status').hidden=false;session();publication();
  if(CUR&&!$('#view').hidden)show();
});
init();
