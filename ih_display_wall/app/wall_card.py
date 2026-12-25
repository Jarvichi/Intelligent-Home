"""Wall card generator: turns an admin-imported wall-card config into the card's JavaScript module.

The generic template ships with the add-on. Everything house specific (entity ids, rule bodies, people, tap actions)
lives in one JSON config stored in the add-on's private data folder, imported and edited from the admin page.
This module only builds text. It never deploys anything and never talks to Home Assistant.
"""
import json
import os
import re
import socket
import tempfile
import threading
from pathlib import Path

TEMPLATE=Path(__file__).with_name('wall_card_template.js')
ENTITY=re.compile(r'^[a-z][a-z0-9_]*\.[a-z0-9_]+$')
RULE_ID=re.compile(r'^[a-z][a-z0-9_]{0,63}$')
MAX_BYTES=1024*1024
MAX_BODY=40000
ACTION_KEYS=('warning_dismissed','msg_prefix','dishwasher','wheel')
CONFIG_KEYS={'rules_text','rules_class','people','actions','rooms'}
# Accepted from configs saved by 0.16 and ignored: the card now reads its rows from the add-on.
OLD_KEYS={'todo_js','urgent_js'}
SLUG=re.compile(r'^[a-z0-9_]{1,80}$')
# Rule ids the template looks up. Missing ones are reported, not fatal: the card hides what it cannot fill.
TEXT_IDS=['k_day','k_date','k_sun','k_fest','k_fest2','k_wx_icon','k_wx_temp','k_wx_cond','k_wx_range','k_rn_w','k_rn_h','k_rn_u','k_rn_ul',
          'k_d1_name','k_d1_icon','k_d1_val','k_d2_name','k_d2_icon','k_d2_val','k_alarm_v','k_alarm_s','k_doors_v','k_doors_s','k_heat_v','k_heat_s','k_nest',
          'k_elec','k_cost','k_np_title','k_np_artist','k_ps_t1','k_ps_t2','k_ps_t3','k_ck_title','k_ck_eat','k_ck_oven','k_intr_sub']
TEXT_IDS+=['k_h%d_%s'%(i,s) for i in range(6) for s in 'tivr']+['k_lt%d'%i for i in range(4)]+['k_rt%d'%i for i in range(10)]+['k_intr_e%d'%i for i in range(6)]
CLASS_IDS=['k_head','k_np','k_ps','k_ck','k_intr']

def _entity(value,nullable=False):
    return (value is None and nullable) or (isinstance(value,str) and len(value)<=255 and bool(ENTITY.fullmatch(value)))

def _rules(value):
    if not isinstance(value,dict) or len(value)>300:return False
    for key,row in value.items():
        if not isinstance(key,str) or not RULE_ID.fullmatch(key) or not isinstance(row,dict) or set(row)!={'e','b'}:return False
        if not _entity(row['e'],True) or not isinstance(row['b'],str) or len(row['b'])>MAX_BODY:return False
    return True

def validate(value):
    """True only for a complete config in the documented shape."""
    if not isinstance(value,dict) or set(value)-OLD_KEYS!=CONFIG_KEYS:return False
    if not _rules(value['rules_text']) or not _rules(value['rules_class']):return False
    people=value['people']
    if not isinstance(people,list) or len(people)>10:return False
    for row in people:
        if not isinstance(row,dict) or set(row)!={'name','entity'} or not isinstance(row['name'],str) or not 0<len(row['name'].strip())<=40 or not _entity(row['entity']):return False
    rooms=value['rooms']
    if not isinstance(rooms,list) or len(rooms)>10 or any(not isinstance(r,str) or not 0<len(r.strip())<=40 for r in rooms):return False
    actions=value['actions']
    if not isinstance(actions,dict) or set(actions)!=set(ACTION_KEYS):return False
    if not all(_entity(actions[k]) for k in ('warning_dismissed','dishwasher','wheel')):return False
    # msg_prefix is a partial id such as input_text.some_prefix_, completed in the card with a suffix.
    if not isinstance(actions['msg_prefix'],str) or not re.fullmatch(r'[a-z][a-z0-9_]*\.[a-z0-9_]+',actions['msg_prefix']):return False
    return len(json.dumps(value,ensure_ascii=False).encode('utf-8'))<=MAX_BYTES

def missing(value):
    """Rule ids the template expects that the config does not define."""
    return [i for i in TEXT_IDS if i not in value['rules_text']]+[i for i in CLASS_IDS if i not in value['rules_class']]

def addon_slug():
    """This add-on's slug: Home Assistant names the container after it, with '-' for '_'."""
    name=socket.gethostname().replace('-','_')
    return name if SLUG.fullmatch(name) else 'self'

def build(value,version,slug=None):
    """Return the card JavaScript for a valid config. Raises ValueError on an invalid config."""
    if not validate(value):raise ValueError('Invalid wall card config')
    version=re.sub(r'[^A-Za-z0-9_.-]','',str(version))[:40] or '0'
    people=[[p['name'],p['entity']] for p in value['people']]
    # json.dumps output is substituted for the markers; escape '</' so the text can never close a script tag.
    def j(x):return json.dumps(x,ensure_ascii=True).replace('</','<\\/')
    src=TEMPLATE.read_text(encoding='utf-8')
    for marker,data in (('__RULES__',j(value['rules_text'])),('__CLASSES__',j(value['rules_class'])),('__SLUG__',j(slug or addon_slug())),
                        ('__PEOPLE__',j(people)),('__ACTIONS__',j(value['actions'])),('__ROOMS__',j(value['rooms']))):
        src=src.replace(marker,data)
    return src.replace('__BUILD__',version)

class WallCardConfig:
    def __init__(self,path):self.path=Path(path);self.lock=threading.Lock()
    def read(self):
        try:
            if self.path.stat().st_size>MAX_BYTES:return None
            value=json.loads(self.path.read_text(encoding='utf-8'))
            return value if validate(value) else None
        except (OSError,ValueError,TypeError):return None
    def save(self,value):
        if not validate(value):raise ValueError('Invalid wall card config')
        with self.lock:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            fd,tmp=tempfile.mkstemp(prefix='.wall-card-',dir=self.path.parent)
            try:
                with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False)
                os.replace(tmp,self.path)
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
