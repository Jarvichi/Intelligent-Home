"""Remember the last good answer of an external source, so a short outage serves old data instead of nothing."""
import datetime
from ihlib import db

DB_FILE='ih.db'
NAMESPACE='last_good'
MAX_AGE_DAYS=14
MIGRATIONS=[(1,'SELECT 1')]  # the kv table is created by ihlib.db itself

def open_cache(path):
    """Open the add-on's own database. Returns a LastGood, or None if it cannot be opened."""
    try:return LastGood(db.KV(db.open(path,MIGRATIONS),NAMESPACE))
    except Exception:return None

def usable(entry,now,max_age_days=MAX_AGE_DAYS):
    """Pure check. entry={'dates':[iso days],'seen_at':iso time}. Returns the dates still today or later, or []
    when the entry is malformed, older than max_age_days, or has no date left."""
    try:
        seen=datetime.datetime.fromisoformat(entry['seen_at'])
        if seen.tzinfo is None:seen=seen.replace(tzinfo=now.tzinfo)
        if now-seen>datetime.timedelta(days=max_age_days) or seen>now+datetime.timedelta(minutes=5):return []
        today=now.date().isoformat()
        if not isinstance(entry['dates'],list):return []
        out=[]
        for d in entry['dates']:
            if isinstance(d,str) and d>=today:out.append(datetime.date.fromisoformat(d).isoformat())
        return sorted(out)
    except (KeyError,TypeError,ValueError,AttributeError):return []

class LastGood:
    """Per-key last good list of ISO dates, stored in the add-on's ih.db. Any storage error counts as 'no cache'."""
    def __init__(self,kv):self.kv=kv
    def _release(self):
        """ihlib.db keeps one connection per thread. Feeds are read on short-lived pool/request threads, so every
        public call closes this thread's connection when it finishes (else each thread leaks ~3 fds plus its page cache)."""
        try:self.kv.db.release()
        except Exception:pass
    def remember(self,key,dates,now):
        if not dates:return
        try:self.kv.set(key,{'dates':sorted(set(dates)),'seen_at':now.isoformat()})
        except Exception:pass
        finally:self._release()
    def recall(self,key,now,max_age_days=MAX_AGE_DAYS):
        """-> (dates, seen_at) of a usable cached entry, or ([], None)."""
        try:entry=self.kv.get(key)
        except Exception:return [],None
        finally:self._release()
        dates=usable(entry,now,max_age_days) if isinstance(entry,dict) else []
        return (dates,entry['seen_at']) if dates else ([],None)
    def seed(self,entries,allowed,now):
        """One-off priming from the `collection_seed` option: for each {entity,dates,seen_at} whose entity is in
        allowed and has NO cache entry yet, store it with its own seen_at (same max age as real entries).
        Never overwrites an existing entry. Malformed or expired entries are ignored."""
        if not isinstance(entries,list):return
        try:self._seed(entries,allowed,now)
        finally:self._release()
    def _seed(self,entries,allowed,now):
        for e in entries:
            try:
                key=e['entity']
                if key not in allowed or self.kv.get(key) is not None:continue
                dates=usable(e,now)
                if not dates:continue
                self.remember(key,dates,datetime.datetime.fromisoformat(e['seen_at']))
            except Exception:continue
