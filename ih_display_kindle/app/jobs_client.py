"""Read the birthdays from the ih_jobs data source (GET /plugin/birthdays_feed). Read-only; any failure gives None."""
import http.client
import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import frames

LIMIT=65536
PATH='/plugin/birthdays_feed'
class JobsClient:
    def __init__(self,url,token,opener=None):
        self.url=url.rstrip('/') if isinstance(url,str) else '';self.token=token if isinstance(token,str) else ''
        self.opener=opener or urllib.request.build_opener(frames.NoRedirect())
    def enabled(self):return frames.valid_url(self.url) and not urlsplit(self.url).query and bool(self.token)
    def birthdays(self):
        """The data dict {'items': [...], ...} or None."""
        if not self.enabled():return None
        try:
            req=urllib.request.Request(self.url+PATH,headers={'Authorization':'Bearer '+self.token,'Accept':'application/json'})
            with self.opener.open(req,timeout=5) as response:
                data=response.read(LIMIT+1)
                if response.status!=200 or len(data)>LIMIT:raise ValueError()
            value=json.loads(data)
            return value if isinstance(value,dict) else None
        except (OSError,ValueError,TypeError,urllib.error.URLError,http.client.HTTPException):return None
