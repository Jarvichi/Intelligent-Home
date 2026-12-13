'use strict';
(()=>{const box=document.querySelector('#wc-json'),msg=document.querySelector('#wc-status'),file=document.querySelector('#wc-file');
 const say=t=>{msg.textContent=t;};
 async function load(){try{const r=await fetch('api/wallcard/config');if(!r.ok)throw Error();const d=await r.json();box.value=d.configured?JSON.stringify(d.config,null,2):'';say(d.configured?'Wall card config loaded.':'No wall card config yet. Import a JSON file or paste one below.');if(d.configured)check();}catch(e){say('Wall card generator unavailable.');}}
 async function check(){try{const r=await fetch('api/wallcard/status');if(!r.ok)throw Error();const d=await r.json();say(`Config OK · ${d.rules} rules · ${d.people} people · card ${d.bytes} bytes`+(d.missing.length?` · missing rules: ${d.missing.join(', ')}`:' · no missing rules'));}catch(e){say('Could not build a preview from the saved config.');}}
 async function save(){let value;try{value=JSON.parse(box.value);}catch(e){say('That is not valid JSON.');return;}
  try{const r=await fetch('api/wallcard/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});if(!r.ok)throw Error();const d=await r.json();say('Saved.'+(d.missing.length?` Missing rules: ${d.missing.join(', ')}`:' No missing rules.'));}catch(e){say('Not saved: the config has the wrong shape or is too large.');}}
 document.querySelector('#wc-load').addEventListener('click',load);
 document.querySelector('#wc-save').addEventListener('click',save);
 document.querySelector('#wc-check').addEventListener('click',check);
 file.addEventListener('change',()=>{const f=file.files[0];if(!f)return;if(f.size>1048576){say('That file is too large.');return;}f.text().then(t=>{box.value=t;say('File loaded. Press Save to import it.');});});
 load();
})();
