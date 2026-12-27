"""Read spending summaries from the existing Groceries owner."""
import json
import urllib.request


class Groceries:
    def __init__(self, url, opener=urllib.request.urlopen, resolve=None):
        self.url, self.opener = url.rstrip('/'), opener
        self.resolve = resolve   # -> (url, token) to use for this request

    def _get(self,path):
        url = (self.resolve()[0] if self.resolve else self.url).rstrip('/')
        if not url: raise RuntimeError('Groceries is not configured')
        with self.opener(url+path,timeout=15) as result:
            return json.load(result)

    def stats(self):
        return {'weeks':self._get('/stats/weeks')['weeks'],
                'due':self._get('/stats/due')['due'],
                'changes':self._get('/stats/prices')['changes']}
