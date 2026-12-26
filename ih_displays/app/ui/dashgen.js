'use strict';
(()=>{const box=document.querySelector('#dg-json'),msg=document.querySelector('#dg-status'),file=document.querySelector('#dg-file'),sel=document.querySelector('#dg-name'),out=document.querySelector('#dg-out');
 const say=t=>{msg.textContent=t;};
 const NAMES=['assets','family','spend','share','static_view','recipes','meal_plan','games','heating_tabs','sections_view','zigbee_panel','heat_panel','energy_panel'];
 function names(){sel.replaceChildren(...NAMES.map(n=>{const o=document.createElement('option');o.value=n;o.textContent=n;return o;}));}
 async function check(){try{const r=await fetch('api/dashgen/status');if(!r.ok)throw Error();const d=await r.json();say('Config OK. Views: '+Object.entries(d.views).map(([k,v])=>k+' → '+v).join(', '));}catch(e){say('Could not build from the saved config.');}}
 async function load(){try{const r=await fetch('api/dashgen/config');if(!r.ok)throw Error();const d=await r.json();box.value=d.configured?JSON.stringify(d.config,null,2):'';say(d.configured?'Config loaded.':'No config yet. Import a JSON file or paste one above.');if(d.configured)check();}catch(e){say('Dashboard generators unavailable.');}}
 async function save(){let value;try{value=JSON.parse(box.value);}catch(e){say('That is not valid JSON.');return;}
  try{const r=await fetch('api/dashgen/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});if(!r.ok)throw Error();say('Saved.');}catch(e){say('Not saved: the config has the wrong shape or is too large.');}}
 async function preview(){try{const r=await fetch('api/dashgen/preview?name='+encodeURIComponent(sel.value));if(!r.ok)throw Error();out.textContent=JSON.stringify(await r.json(),null,1);}catch(e){out.textContent='';say('No preview: that generator is not in the saved config.');}}
 document.querySelector('#dg-load').addEventListener('click',load);
 document.querySelector('#dg-save').addEventListener('click',save);
 document.querySelector('#dg-check').addEventListener('click',check);
 document.querySelector('#dg-preview').addEventListener('click',preview);
 file.addEventListener('change',()=>{const f=file.files[0];if(!f)return;if(f.size>4194304){say('That file is too large.');return;}f.text().then(t=>{box.value=t;say('File loaded. Press Save to import it.');});});
 names();load();
})();
