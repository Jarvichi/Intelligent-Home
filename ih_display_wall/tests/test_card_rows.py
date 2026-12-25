"""Run the generated card's row and warning code in Node with a minimal fake page."""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'app'))
import wall_card

HARNESS = """
const calls = [];
function el(id) {
  return { id, textContent: '', className: '', innerHTML: '', style: {}, children: [], dataset: {}, handlers: {},
    classList: { add() {}, toggle() {}, remove() {} },
    appendChild(c) { this.children.push(c); },
    addEventListener(n, f) { this.handlers[n] = f; },
    querySelector() { return el(''); } };
}
const byId = {};
let Card;
global.window = { AbortController };
global.location = { search: '', protocol: 'https:' };
global.document = { cookie: '', createElement: () => el(''), addEventListener() {} };
global.customElements = { get: () => null, define: (n, c) => { Card = c; } };
global.HTMLElement = class {
  attachShadow() {
    this.shadowRoot = { set innerHTML(v) {}, getElementById: (id) => {
      if (!byId[id]) { byId[id] = el(id); Object.defineProperty(byId[id], 'textContent', { get() { return this._t || ''; }, set(v) { this._t = v; this.children = []; } }); }
      return byId[id]; } };
    return this.shadowRoot;
  }
};
global.setInterval = () => 0;
const replies = REPLIES;
const fetched = [];
global.fetch = (url) => { fetched.push(url); const r = replies.length > 1 ? replies.shift() : replies[0];
  return Promise.resolve({ status: r.status, ok: r.status === 200, json: () => Promise.resolve(r.body) }); };
console.error = () => {};
require(process.argv[2]);
const card = new Card();
card.setConfig({});
card.hass = {
  states: {},
  callWS: (m) => Promise.resolve(m.endpoint.indexOf('/info') > 0 ? { ingress_url: '/api/hassio_ingress/abc' } : { session: 'sess' }),
  callService: (d, s, data) => { calls.push([d, s, data]); return Promise.resolve(); }
};
setTimeout(() => {
  const rows = byId.rows.children.map((r) => {
    const tx = r.children[0], button = r.children[1];
    if (button) button.handlers.click({ stopPropagation() {} });
    return { cls: r.className, text: tx ? tx.children.map((c) => c.textContent) : [r.textContent], button: button ? button.textContent : null };
  });
  const alerts = byId.alerts.children.map((a) => a.children[0].textContent);
  process.stdout.write(JSON.stringify({ rows, alerts, calls, fetched, label: byId.tdlab.textContent, cookie: document.cookie }));
  process.exit(0);
}, 100);
"""

CONFIG={'rules_text':{},'rules_class':{},'people':[],'rooms':[],
        'actions':{'warning_dismissed':'input_text.example_warning','msg_prefix':'input_text.example_msg_','dishwasher':'input_boolean.example_dish','wheel':'input_text.example_wheel'}}

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class Tests(unittest.TestCase):
    def run_card(self,replies):
        with tempfile.TemporaryDirectory() as d:
            card=pathlib.Path(d)/'card.js';card.write_text(wall_card.build(CONFIG,'t','abc_ih_display_wall'))
            harness=pathlib.Path(d)/'harness.js';harness.write_text(HARNESS.replace('REPLIES',json.dumps(replies)))
            out=subprocess.run(['node',str(harness),str(card)],capture_output=True,text=True,timeout=30,check=True)
            return json.loads(out.stdout)

    def test_rows_warnings_and_taps(self):
        def row(title,**extra):return dict({'title':title,'detail':'','priority':'normal'},**extra)
        tasks={'configured':True,'complete':True,'items':[
            row('Note',priority='high',action_kind='message',action_source='input_text.example_msg_2'),
            row('Other note',priority='high',action_kind='message',action_source='input_text.somewhere_else'),
            row('Dishwasher ready',action_kind='dishwasher',action_source='input_boolean.other'),
            row('Wheel',action_kind='wheel',action_source='input_text.other'),
            row('Battery low',urgent=True)]}
        alerts={'configured':True,'complete':True,'alerts':[{'kind':'smoke','title':'SMOKE ALARM'}]}
        out=self.run_card([{'status':200,'body':{'tasks':tasks,'alerts':alerts}}])
        self.assertEqual(out['fetched'],['/api/hassio_ingress/abc/api/rows'])
        self.assertIn('ingress_session=sess',out['cookie'])
        self.assertEqual([r['text'][0] for r in out['rows']],['\u2709\ufe0f Note','\u2709\ufe0f Other note','Dishwasher ready','Wheel','Battery low'])
        self.assertEqual([r['button'] for r in out['rows']],['Clear',None,'Unloaded','Clear',None])
        self.assertEqual(out['rows'][0]['text'][1],'tap to clear')
        self.assertNotIn('urg',out['rows'][0]['cls']);self.assertIn('urg',out['rows'][4]['cls'])
        self.assertEqual(out['alerts'],['SMOKE ALARM'])
        # taps only reach the entities named in the card config
        self.assertEqual([c[2]['entity_id'] for c in out['calls']],['input_text.example_msg_2','input_boolean.example_dish','input_text.example_wheel'])

    def test_failure_is_shown_not_hidden(self):
        out=self.run_card([{'status':503,'body':{}}])
        self.assertEqual(out['alerts'],['Warnings unavailable'])
        self.assertEqual(out['rows'][0]['text'],['To-do list unavailable'])

    def test_expired_session_is_renewed_once(self):
        out=self.run_card([{'status':401,'body':{}},{'status':200,'body':{'tasks':None,'alerts':{'configured':True,'complete':False,'alerts':[]}}}])
        self.assertEqual(len(out['fetched']),2)
        self.assertEqual(out['alerts'],['Some warnings could not be checked'])
        self.assertEqual(out['rows'][0]['text'],['To-do list unavailable'])

if __name__=='__main__':unittest.main()
