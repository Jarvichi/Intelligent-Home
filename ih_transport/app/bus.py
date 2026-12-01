"""Native bus runner, with a read-only bridge for a staged IH Jobs migration."""
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from ihlib import ha as ha_lib, http as http_lib, state as state_lib
from plugins import bus_watch

FILES = ('config.json','route_stops.json','route_stops_outbound.json','vehicle_types.json','promise_log.jsonl','shadow.jsonl','sessions.json')
MAX_FILE = 16 * 1024 * 1024
# URL settings are deliberately excluded from the imported settings. Credentials
# and webhook destinations stay in add-on options and are not silently copied.
IMPORT_FIELDS = frozenset(bus_watch.DEFAULTS) - {'feed_url','vehicle_page_url','fleet_list_url','promise_webhook_url','bods_key_option'}

class BusError(Exception): pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None

class Context:
    def __init__(self, root, settings, options, dry, ha, http):
        self.settings, self.dry = settings, dry
        self.now = datetime.now(ZoneInfo(str(options.get('timezone') or 'Europe/London')))
        self.state = state_lib.Store(str(Path(root) / 'bus_watch'))
        self.data, self.ha, self.http, self.opts = str(root), ha, http, options
        self.log = lambda _msg: None  # bus logs can contain household-specific route or vehicle data
    def option(self, name): return str(self.opts.get(name) or '')
    def publish(self, entity, state, attributes=None, timeout=30):
        if self.dry: return False
        self.ha.post('states/' + entity, {'state':state,'attributes':attributes or {}}, timeout=timeout)
        return True

class Bus:
    def __init__(self, root, options, ha=None, opener=None):
        self.root, self.options = Path(root), options
        self.folder = self.root / 'bus_watch'
        self.ha = ha or ha_lib.HA()
        self.opener = opener or urllib.request.build_opener(NoRedirect())
        self.http = http_lib.Http()
        self.lock = threading.Lock()
        self.last = {'state':'disabled'}
    def _base(self):
        url = str(self.options.get('jobs_url') or '').rstrip('/')
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ('http','https') or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            raise BusError('Configure the IH Jobs URL in add-on settings.')
        return url
    def _get(self, path, auth=False, max_bytes=MAX_FILE):
        url = self._base() + path
        headers = {'Accept':'application/json'}
        if auth:
            token = self.options.get('jobs_token') or ''
            if not token: raise BusError('Configure the IH Jobs files token in add-on settings.')
            headers['Authorization'] = 'Bearer ' + token
        try:
            with self.opener.open(urllib.request.Request(url,headers=headers),timeout=15) as response:
                data = response.read(max_bytes+1)
                if response.status != 200 or len(data)>max_bytes: raise BusError('IH Jobs returned an invalid response.')
                return data
        except (OSError, urllib.error.URLError): raise BusError('IH Jobs is unavailable.') from None
    def set_job_override(self, value):
        if not isinstance(value,dict) or set(value) != {'code','deck'} or not re.fullmatch(r'(?:[A-Za-z]+-)?\d{1,8}',str(value.get('code') or '')) or value.get('deck') not in ('single','double','unknown'):
            raise BusError('Choose a bus and a valid type.')
        token = self.options.get('jobs_token') or ''
        if not token: raise BusError('Configure the IH Jobs files token in add-on settings.')
        request = urllib.request.Request(self._base() + '/plugin/bus_watch/overrides', data=json.dumps(value).encode(), headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'}, method='POST')
        try:
            with self.opener.open(request,timeout=15) as response:
                data=response.read(65537)
                if response.status != 200 or len(data)>65536: raise BusError('Could not save the bus type.')
                return json.loads(data)
        except (OSError,ValueError): raise BusError('Could not save the bus type in IH Jobs.') from None

    def jobs_status(self):
        try:
            result=json.loads(self._get('/status',max_bytes=1024*1024))
            state=(result.get('plugins') or {}).get('bus_watch')
            return state.get('mode') if isinstance(state,dict) and state.get('mode') in ('off','dry','live') else 'unknown'
        except (BusError,ValueError,AttributeError): return 'unknown'
    def settings(self):
        try:
            value = state_lib.Store(str(self.folder)).load('transport_settings',{})
            if not isinstance(value,dict): raise ValueError()
            # Accept only known bus settings; credentials are add-on options, not persisted here.
            result = dict(bus_watch.DEFAULTS)
            result.update({k:v for k,v in value.items() if k in bus_watch.DEFAULTS})
            return result
        except ValueError: raise BusError('Bus settings are invalid.') from None
    def migrate(self, settings):
        if not isinstance(settings,dict) or set(settings)-IMPORT_FIELDS: raise BusError('Check the imported bus settings.')
        if self.options.get('bus_mode','disabled') != 'disabled': raise BusError('Disable the Transport bus runner before importing.')
        with self.lock:
            if self.jobs_status() not in ('off','dry'):
                raise BusError('Turn off the IH Jobs bus job before taking the final snapshot.')
            if self.folder.exists() and any(self.folder.iterdir()): raise BusError('Bus data already exists in Transport; import would overwrite it.')
            try:
                manifest=json.loads(self._get('/plugin/bus_watch/files',True,max_bytes=65536))
                listed=manifest.get('files') if isinstance(manifest,dict) else None
                if not isinstance(listed,dict): raise ValueError()
                payload={name:self._get('/plugin/bus_watch/file/'+name,True) for name in FILES if name in listed}
                overrides=json.loads(self._get('/plugin/bus_watch/overrides',True,max_bytes=1024*1024))
                answers=overrides.get('overrides') if isinstance(overrides,dict) else None
                if not isinstance(answers,dict): raise ValueError()
            except (ValueError,TypeError): raise BusError('IH Jobs returned an invalid migration snapshot.') from None
            # Build the complete snapshot separately; never overwrite existing data.
            target_db = self.root / 'ih.db'
            if target_db.exists(): raise BusError('Transport already has bus type data; import would overwrite it.')
            self.root.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.bus-import-',dir=str(self.root)) as temp:
                stage=Path(temp); folder=stage/'bus_watch'; folder.mkdir()
                try:
                    for name,data in payload.items():
                        path=folder/name
                        with open(path,'xb') as f: f.write(data)
                        os.chmod(path,0o600)
                    if any(not re.fullmatch(r'\d{1,8}', str(code)) or deck not in ('single','double') for code,deck in answers.items()):
                        raise BusError('IH Jobs returned invalid bus type answers.')
                    path=folder/'transport_settings.json'
                    with open(path,'x',encoding='utf-8') as f: json.dump(settings,f,allow_nan=False)
                    os.chmod(path,0o600)
                    path=folder/'deck_overrides.json'
                    with open(path,'x',encoding='utf-8') as f: json.dump(answers,f)
                    os.chmod(path,0o600)
                    # Reject concurrent target creation rather than replacing it.
                    if self.folder.exists() and any(self.folder.iterdir()): raise BusError('Bus data already exists.')
                    if target_db.exists(): raise BusError('Bus type data already exists.')
                    if self.folder.exists(): self.folder.rmdir()
                    os.rename(folder,self.folder)
                except OSError:
                    raise BusError('Could not import bus data.') from None
            return {'imported_files':len(payload),'imported_bus_types':len(answers),'source_mode':self.jobs_status()}
    def run_once(self):
        mode = self.options.get('bus_mode','disabled')
        if mode not in ('preview','live'):
            self.last={'state':'disabled'}; return self.last
        # Never knowingly run a second live publisher. Require a readable Jobs
        # status for every live pass; jobs must stay running with bus_watch off.
        if mode=='live' and self.jobs_status() not in ('off','dry'):
            self.last={'state':'blocked','reason':'IH Jobs bus status is live or unavailable.'}; return self.last
        if not self.lock.acquire(blocking=False): return self.last
        try:
            settings=self.settings()
            ctx=Context(self.root,settings,self.options,mode!='live',self.ha,self.http)
            merged=bus_watch.load_cfg(ctx)
            if any(not merged.get(k) for k in ('operator_ref','line_ref','stops','sweep_stop','route_polyline')):
                self.last={'state':'not_configured','reason':'Bus route settings are missing.'}; return self.last
            bus_watch.run(ctx)
            self.last={'state':mode,'at':time.time()}
        except Exception:
            self.last={'state':'error','reason':'Bus update failed; check the route configuration and source.'}
        finally: self.lock.release()
        return self.last
    def loop(self, stop=lambda:False, sleep=time.sleep):
        while not stop():
            self.run_once(); sleep(30)
