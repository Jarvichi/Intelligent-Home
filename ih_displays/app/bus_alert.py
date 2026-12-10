"""Bus line for the urgent-alert feed: reads the IH Data `bus` topic (no Home Assistant sensor)."""
import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request

MAX_STOPS=6
MAX_SIZE=200000
MAX_ETA=90

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None

def parse_stops(lines):
    """Lines `<stop code>:<inbound|outbound>[:<label>]` -> [(code,direction,label)]; bad lines ignored."""
    out=[]
    for line in lines[:MAX_STOPS] if isinstance(lines,list) else []:
        parts=str(line).split(':',2)
        if len(parts)<2 or not re.fullmatch(r'[A-Za-z0-9]{3,20}',parts[0].strip()) or parts[1].strip() not in ('inbound','outbound'):continue
        label=(parts[2].strip() if len(parts)>2 else '')[:40]
        if label and not re.fullmatch(r"[A-Za-z0-9 .,'()&-]{1,40}",label):label=''
        out.append((parts[0].strip(),parts[1].strip(),label))
    return out

class Bus:
    def __init__(self,url,token,route,stops,opener=None):
        self.url=url.rstrip('/') if isinstance(url,str) else '';self.token=token if isinstance(token,str) else ''
        self.route=route if isinstance(route,str) and re.fullmatch(r'[A-Za-z0-9]{1,6}',route) else ''
        self.stops=parse_stops(stops);self.opener=opener or urllib.request.build_opener(NoRedirect())
    def _get(self,code,direction):
        query=urllib.parse.urlencode({'route':self.route,'stop':code,'direction':direction,'limit':3})
        req=urllib.request.Request(self.url+'/data/bus?'+query,headers={'Authorization':'Bearer '+self.token,'Accept':'application/json'})
        try:
            with self.opener.open(req,timeout=6) as response:
                raw=response.read(MAX_SIZE+1)
                if response.status!=200 or len(raw)>MAX_SIZE:return None
            value=json.loads(raw)
        except (OSError,ValueError,urllib.error.URLError,http.client.HTTPException):return None
        data=value.get('data') if isinstance(value,dict) else None
        return data if isinstance(data,dict) else None
    def read(self):
        """The alert dict for the soonest live bus, or None (nothing configured, outside the window, no bus, IH Data down)."""
        if not (self.url.startswith('http://') or self.url.startswith('https://')) or not self.token or not self.route or not self.stops:return None
        best=None
        for code,direction,label in self.stops:
            data=self._get(code,direction)
            if not data or data.get('window_open') is not True or data.get('live') is not True:continue
            for bus in data.get('buses') if isinstance(data.get('buses'),list) else []:
                eta=bus.get('eta_min') if isinstance(bus,dict) else None
                if isinstance(eta,bool) or not isinstance(eta,(int,float)) or eta<0 or eta>MAX_ETA or bus.get('stale') is True:continue
                if best is None or eta<best[0]:best=(int(round(eta)),label,bus.get('deck') if bus.get('deck') in ('single','double') else '')
        if best is None:return None
        minutes,label,deck=best
        if minutes<=0:title='Today’s bus is due now';short='Bus: due'+(', '+deck+' deck' if deck else '')
        else:title='Today’s bus is '+('a '+deck+' deck and is ' if deck else '')+str(minutes)+(' minute' if minutes==1 else ' minutes')+' away';short='Bus: '+(deck+' deck, ' if deck else '')+str(minutes)+' min'
        if label:title+=(' from ' if minutes>0 else ' at ')+label+('' if re.search('bus stop',label,re.I) else ' bus stop')
        return {'kind':'bus','title':title,'short':short,'dismissible':False}
