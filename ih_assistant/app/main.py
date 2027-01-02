"""Intelligent Home - Assistant - Personas (ih_assistant): transport, schedule and profile for several personas (stdlib only).
The reply text is written elsewhere (the host); this add-on moves messages in and out, queues check-in events and keeps one
SEPARATE datastore per persona. Dry-run by default."""
import base64, binascii, datetime, hmac, json, logging, os, re, secrets, shutil, signal, sys, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.error, urllib.parse, urllib.request
from urllib.parse import urlparse, parse_qs
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store as storemod
import assistantdb
from store import PersonaStore, StoreError, valid_key
from discord_io import Discord, DiscordError
from ihlib import log as ihlog
from ihlib import ha as ihha
from ihlib import trace as ihtrace
import planner
import levels
import tuning
import persona_work
import voicechat
import mcp_toolbox
import persona_prompt
import caldav as caldavmod
import dates as datesmod
import seasons
import seasonal_avatars
import cures
import feelings
import camera
import party
import place_picture
import sky_picture
import scene_motion
import world
import parcelfiles
import parcels
import phones
import neighbours
import screen_card
import screen_face
import screen_moves
import screen_tour
import town
import avatar_art
import cutout
import character as charmod
import looks
import outfit
import reminders as remmod
import gateway as gatewaymod
import hearth as hearthmod
import inbox_events as inboxmod
import brokerlookup
import ownermsg as ownermsgmod
import diary as diarymod
import journal as journalmod
import jobs
import chatmemory
import chathistory
import inboxadd
import garden as gardenmod
import decor as decormod
import welcome as welcomemod
import facts as factsmod
import selfprompts as selfmod
import random

VERSION = "0.185.0"
SHOWER_SONG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'media', 'shower-song.wav')
PARTY_BELL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'media', 'doorbell.wav')
PARTY_RING_AFTER_S = 6
PARTY_HELLO = 'Oh, it is %s! Come in, come in. This way to the ballroom, and let me get you a drink.'
PARTY_IDLE = (('binary_sensor.clara_screen_muted', 'off'), ('switch.clara_screen_ghost_mode', 'off'), (screen_tour.SATELLITE, 'idle'),
              (screen_tour.VOICE_STATE, 'idle'), ('media_player.clara_screen_speaker', 'idle'))
SENT_KEEP_S, SENT_MAX, SENT_CHARS = 3600, 5, 200   # recently sent texts kept per persona (#735)
ATTACH_MAX_N = 10                 # files per message handed over (as the old dm_watch / host braininbox)
ATTACH_MAX_BYTES = 25 * 1024 * 1024
ATTACH_HOSTS = ('cdn.discordapp.com', 'media.discordapp.net')


def safe_name(v):
    """A Discord file name made safe for a local file: letters, digits, dot, dash, underscore; at most 80 characters."""
    n = re.sub(r'[^A-Za-z0-9._-]+', '_', str(v or 'file')).strip('._') or 'file'
    return n[-80:]


MAX_BODY = 2 * 1024 * 1024   # the identity call carries a base64 avatar (up to 1 MiB)
NAME_CHANGES_PER_HOUR = 2
NAME_WINDOW_S = 3600
AVATAR_MAX = 1024 * 1024
BAD_NAME = ('discord', '@', '#', ':', '```')
AVATAR_CHECK_S = 3600
AVATAR_PER_HOUR = 2          # Discord limits picture changes hard; never more than this from here
SEASON_PROMPT_ID = 'season_change'
OWN_EVENTS = ('message', 'button', 'reaction', 'still_waiting')      # things only the person's own private chat produces
PICTURE_ASK_RE = re.compile(r'\b(?:pictures?|pics?|photos?|avatars?|pfp|portraits?|images?|icon)\b', re.I)
PICTURE_ASK_S = 1800         # "yes, that one" still counts this long after the person mentioned the picture
PICTURE_EVENTS = ('message', 'voice')   # a picture may be asked for in the person's chat or out loud on the screen (task 859)
ASK_EVENTS = ('message', 'voice', 'button', 'reaction')   # the person doing or saying something themselves (lights, task 780)
AVATAR_FILE_RE = re.compile(r'^[A-Za-z0-9_.-]{1,80}\.(png|jpe?g)$', re.I)   # 0.25.0: a picture in the approved folder (IHP_AVATARS, default /data/avatars)
TEXT_MAX = 4000
TELL_MAX = 2000
TELL_PER_DAY = 20
EVENT_TYPES = ('game_session', 'game_reset', 'reminder_due')
SILENT_SOURCES = ('garden', 'decor', 'party')   # her own turns about herself: nothing is sent to anyone
EVENT_PER_DAY = 30
EVENT_FACTS_MAX, EVENT_FACT_LEN, EVENT_SOURCE_LEN, EVENT_TEXT_LEN = 20, 300, 40, 1000
CHECKIN_WINDOW_MIN = 30
DEFER_RETRY_S = 15 * 60        # a deferred check-in is re-checked at most this often
DEFER_MAX_MIN = 180            # ... for at most this long
DEFER_WAKE_END_MARGIN_MIN = 15 # ... and never later than this long before wake end
SOFT_SKIP = ('messaged recently', 'persona spoke recently', 'last message is unanswered',
             'too soon after the last check-in', 'not home', 'busy now')   # worth retrying; the rest are final
AGREED_MAX = 20
OFF_WORK_RECHECK_S = 300   # how often today's calendar is re-read for a new off-work event
PLAN_RETRY_S = 60   # a plan made while HA was down is rebuilt this often until HA answers
FACT_RE = re.compile(r'^[a-z0-9_.-]{1,64}/[a-z0-9_.-]{1,64}$')
FACT_TIMEOUT_S = 5
GIF_MAX_BYTES = 8 * 1024 * 1024
GIF_CACHE_MAX = 300   # pictures kept for reuse; the oldest go first
GIF_REUSE_CHANCE = 0.5
GIF_REUSE_CHANCE_GOOD = 0.7   # 0.50.0: when a GIF the person marked good fits
GIF_SENT_KEEP_S = 7 * 86400   # 0.50.0: message id -> GIF id is remembered this long (last GIF_SENT_MAX)
GIF_SENT_MAX = 50
GIF_WATCH_S = 86400           # 0.50.0: a sent GIF is checked for a thumbs reaction for 24 h (the newest 10)
GIF_REPLY_WINDOW_S = 1800     # 0.50.0: "never again" / "use again" counts for the last GIF only within 30 min
GIF_GOOD_EMOJI = ('\U0001F44D', '\u2764\ufe0f', '\u2764')
GIF_BAD_EMOJI = ('\U0001F44E', '\u274C')
GIF_REPLY_RE = re.compile(r'^\s*(never again|use again)\b', re.I)
GIF_STOP = {'the', 'and', 'for', 'with', 'you', 'that', 'this', 'gif', 'your'}
GIF_WORDS_MAX = 60
ENTITY_RE = re.compile(r'^[a-z_]+\.[a-z0-9_]{1,80}$')
PERSON_RE = re.compile(r'^[a-z][a-z0-9_]{0,23}$')   # 0.19.0: a person's short name in presence_entities
PRESENCE_PEOPLE_MAX = 8                              # 0.19.0: most people in presence_entities
HOME_NOBODY = 'nobody'                               # 0.19.0: home_now text when everyone known is away
POLL_S = 3   # 0.9.8: was 8; the reply starts about this much sooner
POLL_FALLBACK_S = 60   # 0.15.0: Discord is asked this often while the push connection (gateway) is ready; a push asks at once
WAKE_BURST_S = 10      # 0.15.0: after a push, ask every POLL_S for this long (covers a second message and a late REST answer)
TYPING_MAX_S = 300
ASK_KEEP_S = 86400
ASK_MAX = 10
WATCH_KEEP_S = 21600   # 0.13.1: plain persona messages are watched for reactions for 6 h
WATCH_MAX = 8
REACT_EVERY_S = 20
ASK_EMOJI = {'yes': '\u2705', 'no': '\u274c', 'unsure': '\u2753'}
ASK_LABEL = {'yes': 'Yes', 'no': 'No', 'unsure': 'Not sure'}   # 0.33.0: button labels
BUTTON_PREFIX = 'ih:'                                           # 0.33.0: custom_id = 'ih:<option>' (never chat text)
PLAN_DEFAULTS = {'checkin_target': '5-7', 'adaptive_mode': 'off', 'off_work_words': [], 'health_checkin': '', 'friday_pulse': '', 'checkin_plan': False, 'checkins_per_day': 2, 'wake_start': '09:00', 'wake_end': '21:30', 'min_gap_h': 3.0, 'calendars': [], 'calendar_read': [], 'dates': [], 'dates_leads': '7,3', 'dates_at': '18:00', 'dates_latest': '21:30', 'location_entities': [], 'calendar_write': [], 'busy_windows': [], 'free_windows': [],
                 'meal_plan_entity': '', 'meal_fact': '', 'presence_entity': '', 'presence_person': '', 'quiet_if_messaged_h': 2.0,
                 'checkin_days': [], 'closed_dates': [], 'checkin_texts': [], 'checkin_send': False, 'usage_text': '', 'usage_text_notime': '', 'usage_texts': [], 'usage_texts_notime': []}
HHMM = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
MARK_RE = re.compile(r'^\d{1,25}$')
DAYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}(\.\.\d{4}-\d{2}-\d{2})?$')
USAGE_SENSORS = {'session': 'sensor.claude_usage_andrew_pro_session_usage', 'week': 'sensor.claude_usage_andrew_pro_week_usage',  # privacy-scan: ignore LOCAL_TERM
                 'session_reset': 'sensor.claude_usage_andrew_pro_session_reset_time', 'week_reset': 'sensor.claude_usage_andrew_pro_weekly_reset_time',  # privacy-scan: ignore LOCAL_TERM
                 'extra_enabled': 'sensor.claude_usage_andrew_pro_extra_usage_enabled', 'extra_pct': 'sensor.claude_usage_andrew_pro_extra_usage'}   # defaults; options usage_sensor_* override  # privacy-scan: ignore LOCAL_TERM
USAGE_OUT_AT = 99.0       # percent: out of usage when the session or the week sensor is at or over this
USAGE_EXTRA_OUT_AT = 98.0  # percent of the extra-usage limit: at or over this the extra credits are used up too
USAGE_WAIT_S = 60         # a message must stay unanswered this long before the automatic reply
USAGE_MIN_GAP_S = 600     # one automatic reply per persona per 10 minutes
USAGE_PENDING_MAX_S = 3600  # an unanswered message older than this is forgotten (no late notice)
USAGE_FAR_H = 12          # reset further away than this shows a day name
USAGE_ANSWER_KINDS = ('reply', 'ask', 'checkin', 'usage_reply')   # anything the persona sent counts as an answer
USAGE_TEXT_DEFAULT = 'I cannot read your message right now: I am out of Claude usage until {t}. Your message is saved here. I answer when it resets.'
USAGE_TEXT_MAX = 400
USAGE_VARIANTS_MAX = 10      # 0.16.1: at most this many own-voice variants per list
USAGE_VARIANT_MAX_CHARS = 500
USAGE_OWN_KEY = 'usage_own'   # 0.17.0: persona state key holding the lists the persona wrote itself
USAGE_OWN_WRITES_PER_DAY = 20   # 0.17.0: accepted writes per persona per day
USAGE_TIME_FIELD = 'time'   # the only placeholder a variant may use
USAGE_PLACEHOLDER_RE = re.compile(r'\{([^{}]*)\}')
CHECKIN_TEXT_MAX = 600
AGREED_MAX = 20
OFF_WORK_RECHECK_S = 300   # how often today's calendar is re-read for a new off-work event
PLAN_RETRY_S = 60   # a plan made while HA was down is rebuilt this often until HA answers
FACT_RE = re.compile(r'^[a-z0-9_.-]{1,64}/[a-z0-9_.-]{1,64}$')
FACT_TIMEOUT_S = 5
WEATHER_TIMEOUT_S = 5
NEWS_TIMEOUT_S = 5
DATA_TIMEOUT_S = 5
DATA_TOPIC_RE = re.compile(r'[a-z0-9_-]{1,32}(/[A-Za-z0-9_.-]{1,32}){0,2}')


def parse_data_tokens(v):
    """data_tokens = list of 'persona:token' lines (0.45.0): each assistant's own client token in ih_data `clients`. Bad lines are skipped."""
    out = {}
    for line in (v if isinstance(v, list) else []):
        k, _, t = str(line).partition(':')
        k, t = k.strip().lower(), t.strip()
        if k and len(t) >= 16 and re.fullmatch(r'[a-z0-9_-]{1,32}', k):
            out[k] = t
    return out


PHONE_DEFAULT_URL = 'http://172.30.32.1:8864'   # ih_phone host port
PHONE_TIMEOUT_S = 5
PHONE_HEART = ('heart_rate', 'resting_heart_rate', 'walking_heart_rate', 'heart_pulse')   # the only health metrics this add-on ever passes on


def parse_phone_tokens(v):
    """phone_tokens = list of 'persona:person:token' lines (0.49.0): the ih_phone token of the one person this persona may read. Bad lines are skipped."""
    out = {}
    for line in (v if isinstance(v, list) else []):
        p = [x.strip() for x in str(line).split(':', 2)]
        if len(p) == 3 and re.fullmatch(r'[a-z0-9_-]{1,32}', p[0].lower()) and re.fullmatch(r'[a-z0-9_-]{1,32}', p[1].lower()) and len(p[2]) >= 16:
            out[p[0].lower()] = (p[1].lower(), p[2])
    return out


# What an assistant may ask the Data hub unless the owner lists topics for it in `data_topics` (default deny: anything not named here is refused
# in this add-on BEFORE the hub is called; the hub's own client_topics list is the second lock). House and private topics (car, fires, costs, games) are NOT here.
DEFAULT_DATA_TOPICS = ('weather', 'news', 'rail', 'bus', 'flights', 'flight_schedule', 'streaming', 'apple_music_search', 'apple_music_playlists', 'showtimes', 'places', 'route', 'lookup')
_DAY, _CODE, _NUM = r'\d{4}-\d{2}-\d{2}', r'[A-Za-z0-9]{2,8}', r'\d{1,2}'
# Per topic: allowed params -> value pattern, and the required ones. A topic with a spec accepts nothing else (no booking reference, no free fields).
# Topics without a spec (granted later by the owner) keep the generic check only. `how` is the one-line hint shown by the topic list.
DATA_SPECS = {
    'weather': ({'days': r'[1-7]'}, (), 'days=1..7'),
    'news': ({'topic': r'[a-z]{2,20}', 'source': r'bbc|guardian', 'limit': r'\d{1,2}'}, (), 'topic=uk|world|technology|business, limit=1..30'),
    'rail': ({'from': r'[A-Za-z]{3}', 'station': r'[A-Za-z]{3}', 'to': r'[A-Za-z]{3}', 'when': r'[0-9T:+-]{10,25}'}, (), 'from=<3-letter station code>, to=<code> optional'),
    'bus': ({'route': r'[A-Za-z0-9]{1,6}', 'stop': r'[A-Za-z0-9_-]{1,20}', 'direction': r'inbound|outbound', 'limit': r'\d{1,2}', 'all': r'1'}, ('route',), 'route=<line>, stop=<configured stop>'),
    'bus_times': ({'from': r"[\w .,'&()/-]{1,80}", 'to': r"[\w .,'&()/-]{1,80}", 'date': _DAY}, ('from', 'to'),
                  'from=<place or "stop name, town">, to=<same>, date=<YYYY-MM-DD>: scheduled direct buses. known=false means say you do not know, never "no buses"; pass on check_operator and data_fetched'),
    'flights': ({'callsign': _CODE, 'flight': _CODE}, (), 'callsign=<BAW123 or flight number BA123>: live position only'),
    'flight_schedule': ({'flight': _CODE, 'date': _DAY}, ('flight', 'date'), 'flight=<BA2037>, date=<YYYY-MM-DD>: times, terminal, gate, status'),
    'streaming': ({'title': r"[\w .,:'&!?-]{1,100}", 'country': r'[a-z]{2}'}, ('title',), 'title=<film or series>, country=gb'),
    'apple_music_search': ({'q': r"[\w .,'&!?+-]{1,80}"}, ('q',), 'q=<artist name>: top Apple Music match, genre, origin, latest albums'),
    'apple_music_playlists': ({'name': r"[\w .,'&!?+()-]{1,200}"}, (), 'name=<playlist> optional: without it the playlist list and top artists; with it up to 50 songs of that playlist'),
    'showtimes': ({'cinema': r"[\w .,'&-]{1,60}", 'film': r"[\w .,:'&!?-]{1,100}", 'date': _DAY}, (), 'cinema=<name>, film=<name>, date=<YYYY-MM-DD>'),
    'places': ({'q': r"[\w .,'&-]{1,80}"}, ('q',), 'q=<place or postcode>'),
    'route': ({'from': r"[\w .,'&:-]{1,60}", 'to': r"[\w .,'&:-]{1,60}"}, ('from', 'to'), 'from=<place>, to=<place>'),
}


def parse_data_topics(v):
    """data_topics = list of 'persona:topic,topic' lines: the EXACT topics that persona may ask (replaces the default list for it; no wildcard). Bad lines are skipped."""
    out = {}
    for line in (v if isinstance(v, list) else []):
        k, _, rest = str(line).partition(':')
        k = k.strip().lower()
        if k and re.fullmatch(r'[a-z0-9_-]{1,32}', k):
            out.setdefault(k, set()).update(t for t in (x.strip().lower() for x in rest.split(',')) if re.fullmatch(r'[a-z0-9_-]{1,32}', t))
    return out


def check_data_query(base, query):
    """-> (clean query dict, error text or None). A topic with a spec accepts only its params with valid values and must have the required ones."""
    query = {k: str(v) for k, v in (query or {}).items() if k != 'format'}
    spec = DATA_SPECS.get(base)
    if spec is None:
        return {k: v for k, v in query.items() if re.fullmatch(r'[a-z_]{1,24}', k) and len(v) <= 64}, None
    allowed, required, how = spec
    for k, v in query.items():
        if k not in allowed:
            return None, 'The %s lookup does not take "%s". It takes: %s.' % (base, k, how)
        if not re.fullmatch(allowed[k], v):
            return None, 'The value for "%s" is not valid. Use: %s.' % (k, how)
    miss = [k for k in required if k not in query]
    if miss:
        return None, 'The %s lookup needs %s. Use: %s.' % (base, ', '.join(miss), how)
    return query, None


WEATHER_DEFAULT_URL = 'http://172.30.32.1:8870'   # ih_data host port (the house's one data interface)
NEWS_DEFAULT_URL = 'http://172.30.32.1:8860'   # ih_news host port
WHERE_TIMEOUT_S = 5
WHERE_DEFAULT_URL = 'http://172.30.32.1:8862'   # ih_where host port
GIF_MAX_BYTES = 8 * 1024 * 1024
GIF_CACHE_MAX = 300   # pictures kept for reuse; the oldest go first
GIF_REUSE_CHANCE = 0.5
GIF_STOP = {'the', 'and', 'for', 'with', 'you', 'that', 'this', 'gif', 'your'}
GIF_WORDS_MAX = 60
ENTITY_RE = re.compile(r'^[a-z_]+\.[a-z0-9_]{1,80}$')
PERSON_RE = re.compile(r'^[a-z][a-z0-9_]{0,23}$')   # 0.19.0: a person's short name in presence_entities
PRESENCE_PEOPLE_MAX = 8                              # 0.19.0: most people in presence_entities
HOME_NOBODY = 'nobody'                               # 0.19.0: home_now text when everyone known is away
POLL_S = 3   # 0.9.8: was 8; the reply starts about this much sooner
POLL_FALLBACK_S = 60   # 0.15.0: Discord is asked this often while the push connection (gateway) is ready; a push asks at once
WAKE_BURST_S = 10      # 0.15.0: after a push, ask every POLL_S for this long (covers a second message and a late REST answer)
TYPING_MAX_S = 300
ASK_KEEP_S = 86400
ASK_MAX = 10
WATCH_KEEP_S = 21600   # 0.13.1: plain persona messages are watched for reactions for 6 h
WATCH_MAX = 8
REACT_EVERY_S = 20
ASK_EMOJI = {'yes': '\u2705', 'no': '\u274c', 'unsure': '\u2753'}
ASK_LABEL = {'yes': 'Yes', 'no': 'No', 'unsure': 'Not sure'}   # 0.33.0: button labels
BUTTON_PREFIX = 'ih:'                                           # 0.33.0: custom_id = 'ih:<option>' (never chat text)
PLAN_DEFAULTS = {'checkin_target': '5-7', 'adaptive_mode': 'off', 'off_work_words': [], 'health_checkin': '', 'friday_pulse': '', 'checkin_plan': False, 'checkins_per_day': 2, 'wake_start': '09:00', 'wake_end': '21:30', 'min_gap_h': 3.0, 'calendars': [], 'calendar_read': [], 'dates': [], 'dates_leads': '7,3', 'dates_at': '18:00', 'dates_latest': '21:30', 'location_entities': [], 'calendar_write': [], 'busy_windows': [], 'free_windows': [],
                 'meal_plan_entity': '', 'meal_fact': '', 'presence_entity': '', 'presence_person': '', 'quiet_if_messaged_h': 2.0,
                 'checkin_days': [], 'closed_dates': [], 'checkin_texts': [], 'checkin_send': False, 'usage_text': '', 'usage_text_notime': '', 'usage_texts': [], 'usage_texts_notime': []}
HHMM = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
MARK_RE = re.compile(r'^\d{1,25}$')
DAYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}(\.\.\d{4}-\d{2}-\d{2})?$')
USAGE_SENSORS = {'session': 'sensor.claude_usage_andrew_pro_session_usage', 'week': 'sensor.claude_usage_andrew_pro_week_usage',  # privacy-scan: ignore LOCAL_TERM
                 'session_reset': 'sensor.claude_usage_andrew_pro_session_reset_time', 'week_reset': 'sensor.claude_usage_andrew_pro_weekly_reset_time',  # privacy-scan: ignore LOCAL_TERM
                 'extra_enabled': 'sensor.claude_usage_andrew_pro_extra_usage_enabled', 'extra_pct': 'sensor.claude_usage_andrew_pro_extra_usage'}   # defaults; options usage_sensor_* override  # privacy-scan: ignore LOCAL_TERM
USAGE_OUT_AT = 99.0       # percent: out of usage when the session or the week sensor is at or over this
USAGE_EXTRA_OUT_AT = 98.0  # percent of the extra-usage limit: at or over this the extra credits are used up too
USAGE_WAIT_S = 60         # a message must stay unanswered this long before the automatic reply
USAGE_MIN_GAP_S = 600     # one automatic reply per persona per 10 minutes
USAGE_PENDING_MAX_S = 3600  # an unanswered message older than this is forgotten (no late notice)
USAGE_FAR_H = 12          # reset further away than this shows a day name
USAGE_ANSWER_KINDS = ('reply', 'ask', 'checkin', 'usage_reply')   # anything the persona sent counts as an answer
USAGE_TEXT_DEFAULT = 'I cannot read your message right now: I am out of Claude usage until {t}. Your message is saved here. I answer when it resets.'
USAGE_TEXT_MAX = 400
USAGE_VARIANTS_MAX = 10      # 0.16.1: at most this many own-voice variants per list
USAGE_VARIANT_MAX_CHARS = 500
USAGE_OWN_KEY = 'usage_own'   # 0.17.0: persona state key holding the lists the persona wrote itself
USAGE_OWN_WRITES_PER_DAY = 20   # 0.17.0: accepted writes per persona per day
USAGE_TIME_FIELD = 'time'   # the only placeholder a variant may use
USAGE_PLACEHOLDER_RE = re.compile(r'\{([^{}]*)\}')
CHECKIN_TEXT_MAX = 600


def hhmm(v, default):
    return v if isinstance(v, str) and HHMM.match(v) else default


def to_min(s):
    return int(s[:2]) * 60 + int(s[3:])


def parse_presence_entities(v):
    """0.19.0: option presence_entities -> {name: entity}. Accepts a list of 'name=entity' texts or an object {name: entity}.
    Bad names/entities are skipped; at most PRESENCE_PEOPLE_MAX people."""
    pairs = []
    if isinstance(v, dict):
        pairs = list(v.items())
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, str) and '=' in x:
                pairs.append(tuple(t.strip() for t in x.split('=', 1)))
    out = {}
    for n, e in pairs:
        n = n.strip().lower() if isinstance(n, str) else ''
        if PERSON_RE.match(n) and isinstance(e, str) and ENTITY_RE.match(e.strip()) and len(out) < PRESENCE_PEOPLE_MAX:
            out[n] = e.strip()
    return out


def load_options(path):
    """-> (opts, problems). Bad persona entries are skipped and listed in problems (no values quoted)."""
    problems = []
    try:
        o = json.load(open(path))
    except Exception:
        o = {}
    mode = 'live' if o.get('mode') == 'live' else 'dry'
    personas, seen = [], set()
    for i, p in enumerate(o.get('personas') or []):
        if not isinstance(p, dict) or not valid_key(p.get('key')):
            problems.append('persona #%d: bad key' % (i + 1)); continue
        if p['key'] in seen:
            problems.append('persona %s: duplicate key' % p['key']); continue
        seen.add(p['key'])
        try:
            mpd = int(p.get('max_per_day') if p.get('max_per_day') is not None else 4)
        except (TypeError, ValueError):
            mpd = 4
        def num(v, lo, hi, d):
            try:
                return min(hi, max(lo, float(v))) if v is not None else d
            except (TypeError, ValueError):
                return d
        ents = lambda v: [e for e in (v or []) if isinstance(e, str) and ENTITY_RE.match(e)] if isinstance(v, list) else []
        wins = lambda v: [w.strip().lower() for w in (v or []) if isinstance(w, str) and planner.parse_window(w)] if isinstance(v, list) else []
        ent1 = lambda v: v if isinstance(v, str) and ENTITY_RE.match(v) else ''
        fact1 = lambda v: v if isinstance(v, str) and FACT_RE.match(v) else ''
        days = lambda v: sorted({d.strip().lower()[:3] for d in v if isinstance(d, str) and d.strip().lower()[:3] in DAYS}, key=DAYS.index) if isinstance(v, list) else []
        texts = []
        for t in (p.get('checkin_texts') or []) if isinstance(p.get('checkin_texts'), list) else []:
            if isinstance(t, str) and '|' in t:
                d, _, tx = t.partition('|'); d = d.strip().lower()[:3] if d.strip() != '*' else '*'
                if (d == '*' or d in DAYS) and tx.strip() and len(tx) <= CHECKIN_TEXT_MAX:
                    texts.append('%s|%s' % (d, tx.strip()))
        utext = lambda v: v.strip() if isinstance(v, str) and 0 < len(v.strip()) <= USAGE_TEXT_MAX else ''
        utexts = lambda v: [x.strip() for x in v if isinstance(x, str) and 0 < len(x.strip()) <= USAGE_VARIANT_MAX_CHARS][:USAGE_VARIANTS_MAX] if isinstance(v, list) else []
        personas.append({
            'sender_label': p.get('sender_label') if isinstance(p.get('sender_label'), str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,47}', p['sender_label']) else 'unknown',
            'checkin_days': days(p.get('checkin_days')), 'closed_dates': [d.strip() for d in (p.get('closed_dates') or []) if isinstance(d, str) and DATE_RE.match(d.strip())] if isinstance(p.get('closed_dates'), list) else [],
            'checkin_texts': texts, 'checkin_send': p.get('checkin_send') is True,
            'avatar_normal': seasonal_avatars.parse_normal(p.get('avatar_normal')), 'avatar_seasons': seasonal_avatars.parse_seasons(p.get('avatar_seasons')),
            'usage_text': utext(p.get('usage_text')), 'usage_text_notime': utext(p.get('usage_text_notime')),
            'usage_texts': utexts(p.get('usage_texts')), 'usage_texts_notime': utexts(p.get('usage_texts_notime')),
            'checkin_target': planner.target_option(p.get('checkin_target')), 'adaptive_mode': p.get('adaptive_mode') if p.get('adaptive_mode') in ('shadow', 'live') else 'off',
            'health_checkin': ('%02d:%02d-%02d:%02d' % tuple(divmod(planner.parse_reason_window(p.get('health_checkin'))[0], 60) + divmod(planner.parse_reason_window(p.get('health_checkin'))[1], 60))) if planner.parse_reason_window(p.get('health_checkin')) else '',
            'friday_pulse': ('%02d:%02d-%02d:%02d' % tuple(divmod(planner.parse_reason_window(p.get('friday_pulse'))[0], 60) + divmod(planner.parse_reason_window(p.get('friday_pulse'))[1], 60))) if planner.parse_reason_window(p.get('friday_pulse')) else '',
            'checkin_plan': p.get('checkin_plan') is True, 'checkins_per_day': planner.perday_option(p.get('checkins_per_day')),
            'busy_windows': wins(p.get('busy_windows')), 'free_windows': wins(p.get('free_windows')),
            'wake_start': hhmm(p.get('wake_start'), '09:00'), 'wake_end': hhmm(p.get('wake_end'), '21:30'),
            'min_gap_h': num(p.get('min_gap_h'), 0, 12, 3.0), 'off_work_words': [w.strip().lower()[:40] for w in (p.get('off_work_words') or []) if isinstance(w, str) and w.strip()][:10] if isinstance(p.get('off_work_words'), list) else [], 'calendars': ents(p.get('calendars')), 'calendar_read': ents(p.get('calendar_read')), 'dates': [str(x)[:120] for x in (p.get('dates') or []) if isinstance(x, str)][:300] if isinstance(p.get('dates'), list) else [], 'dates_leads': str(p.get('dates_leads') or '7,3')[:20], 'dates_at': hhmm(p.get('dates_at'), '18:00'), 'dates_latest': hhmm(p.get('dates_latest'), '21:30'), 'location_entities': ents(p.get('location_entities')), 'calendar_write': ents(p.get('calendar_write')),
            'meal_plan_entity': ent1(p.get('meal_plan_entity')), 'meal_fact': fact1(p.get('meal_fact')), 'presence_entity': ent1(p.get('presence_entity')),
            'presence_person': p.get('presence_person').strip().lower() if isinstance(p.get('presence_person'), str) and PERSON_RE.match(p['presence_person'].strip().lower()) else '',
            'bedtime_nudge': p.get('bedtime_nudge') is True, 'bedtime_start': hhmm(p.get('bedtime_start'), '22:00'), 'bedtime_end': hhmm(p.get('bedtime_end'), '00:30'),
            'bedtime_every_min': int(num(p.get('bedtime_every_min'), 5, 240, 30)), 'bedtime_firm_after': hhmm(p.get('bedtime_firm_after'), '23:00'),
            'awake_entities': ents(p.get('awake_entities'))[:10], 'bedtime_texts': [x.strip()[:300] for x in (p.get('bedtime_texts') or []) if isinstance(x, str) and x.strip()][:10] if isinstance(p.get('bedtime_texts'), list) else [],
            'household': p.get('household') is True,   # 0.23.0: a shared household assistant (Hearth): no private chat, no bot needed
            'household_users': [u.strip().lower() for u in (p.get('household_users') or []) if isinstance(u, str) and PERSON_RE.match(u.strip().lower())][:10] if isinstance(p.get('household_users'), list) else [],
            'quiet_if_messaged_h': num(p.get('quiet_if_messaged_h'), 0, 24, 2.0),
            'autonomy_level': levels.clamp(p.get('autonomy_level'), selfmod.DEFAULT_LEVEL),   # 0.25.0: private maintenance prompts, 0 = off
            'journal_weekly': p['journal_weekly'] if isinstance(p.get('journal_weekly'), bool) else p['key'] == 'clara',   # task #761: the weekly journal prompt
            'levels': levels.resolve(p['key'], p), 'fixed_rule': (p.get('fixed_rule').strip()[:300] if isinstance(p.get('fixed_rule'), str) else ''),
            'key': p['key'], 'user_id': str(p.get('user_id') or ''), 'bot_token': str(p.get('bot_token') or ''),
            'quiet_start': hhmm(p.get('quiet_start'), '22:00'), 'quiet_end': hhmm(p.get('quiet_end'), '08:00'),
            'max_per_day': max(0, mpd),
            'checkins': sorted({c for c in (p.get('checkins') or []) if isinstance(c, str) and HHMM.match(c)}),
            'can_tell': [k for k in (p.get('can_tell') or []) if valid_key(k) and k != p['key']],
            'inbox_reactions': p.get('inbox_reactions') is True,   # 0.24.0: post this person's emoji reactions in the private chat to the orchestration inbox
            'live': p.get('live') is True})
    for uk, ak in (('usage_sensor_session', 'session'), ('usage_sensor_week', 'week'), ('usage_sensor_session_reset', 'session_reset'), ('usage_sensor_week_reset', 'week_reset'), ('usage_sensor_extra_enabled', 'extra_enabled'), ('usage_sensor_extra', 'extra_pct')):
        if isinstance(o.get(uk), str) and ENTITY_RE.match(o[uk].strip()):
            USAGE_SENSORS[ak] = o[uk].strip()
    cp = o.get('cutout_personas')
    cutout_personas = [k for k in cp if valid_key(k)] if isinstance(cp, list) else ['clara']   # task 783: absent = Clara only, [] = off
    return {'cutout_personas': cutout_personas, 'usage_autoreply': o.get('usage_autoreply') is not False, 'seasonal': o.get('seasonal') is not False, 'daily_outfit': o.get('daily_outfit') is not False, 'shopping_trip': o.get('shopping_trip') is not False, 'clara_world': o.get('clara_world') is not False, 'clara_habits': o.get('clara_habits') is not False, 'cooking_recipes': o.get('cooking_recipes') is True, 'cooking_url': str(o.get('cooking_url') or 'http://172.30.32.1:8809').strip().rstrip('/'), 'cooking_token': str(o.get('cooking_token') or '').strip(), **{n: [str(k) for k in o[n]] if isinstance(o.get(n), list) else list(town.DEFAULT) for n in ('town_residents', 'town_share')}, 'town_neighbours': o.get('town_neighbours') is not False, 'town_tell': [str(k) for k in o['town_tell']] if isinstance(o.get('town_tell'), list) else ['hearth_andrew', 'claire', 'rob'], 'seasonal_avatars': o.get('seasonal_avatars') is not False, 'seasonal_avatar_auto_swap': o.get('seasonal_avatar_auto_swap') is True, 'mode': mode, 'facts_url': str(o.get('facts_url') or '').strip().rstrip('/'), 'facts_key': str(o.get('facts_key') or '').strip(),
            'api_token': str(o.get('api_token') or ''), 'screen_token': str(o.get('screen_token') or '').strip(), 'timezone': str(o.get('timezone') or 'UTC'),
            'trace_url': str(o.get('trace_url') or o.get('facts_url') or 'http://172.30.32.1:8790').strip().rstrip('/'),
            'ingest_token': str(o.get('ingest_token') or '').strip(), 'giphy_api_key': str(o.get('giphy_api_key') or '').strip(), 'caldav_user': str(o.get('caldav_user') or '').strip(), 'caldav_password': str(o.get('caldav_password') or '').strip(), 'caldav_url': str(o.get('caldav_url') or 'https://caldav.icloud.com').strip(), 'gif_gap_minutes': o.get('gif_gap_minutes') if isinstance(o.get('gif_gap_minutes'), int) and 0 <= o.get('gif_gap_minutes') <= 1440 else 10,
            'discord_push': o.get('discord_push') is not False,
            'presence_entities': parse_presence_entities(o.get('presence_entities')),
            'weather_url': str(o.get('weather_url') or WEATHER_DEFAULT_URL).strip().rstrip('/'), 'weather_token': str(o.get('weather_token') or '').strip(),
            'assistants_channel_id': str(o.get('assistants_channel_id') or '').strip(), 'assistants_forum_id': str(o.get('assistants_forum_id') or '').strip(),
            'data_url': str(o.get('data_url') or o.get('weather_url') or WEATHER_DEFAULT_URL).strip().rstrip('/'), 'data_tokens': parse_data_tokens(o.get('data_tokens')), 'data_topics': parse_data_topics(o.get('data_topics')),
            'phone_url': str(o.get('phone_url') or PHONE_DEFAULT_URL).strip().rstrip('/'), 'phone_tokens': parse_phone_tokens(o.get('phone_tokens')),
            'news_url': str(o.get('news_url') or NEWS_DEFAULT_URL).strip().rstrip('/'), 'news_token': str(o.get('news_token') or '').strip(),
            'games_url': str(o.get('games_url') or 'http://172.30.32.1:8794').strip().rstrip('/'), 'games_token': str(o.get('games_token') or '').strip(),
            'brain_url': str(o.get('brain_url') or 'http://172.30.32.1:8820').strip().rstrip('/'), 'brain_token': str(o.get('brain_token') or '').strip(), 'inbox_add_token': str(o.get('inbox_add_token') or '').strip(), 'brain_persona_token': str(o.get('brain_persona_token') or '').strip(),
            'email_url': str(o.get('email_url') or 'http://172.30.32.1:8845').strip().rstrip('/'), 'email_token': str(o.get('email_token') or '').strip(),
            'email_enabled': [str(x).strip() for x in (o.get('email_enabled') or []) if isinstance(x, str) and str(x).strip()],
            'serper_key': str(o.get('serper_key') or '').strip(),
            'light_entities': [str(x).strip() for x in (o.get('light_entities') or []) if isinstance(x, str) and str(x).strip()],
            'jobs_url': str(o.get('jobs_url') or 'http://172.30.32.1:8792').strip().rstrip('/'), 'jobs_token': str(o.get('jobs_token') or '').strip(),
            'health_url': str(o.get('health_url') or 'http://172.30.32.1:8790').strip().rstrip('/'), 'health_token': str(o.get('health_token') or '').strip(),
            'diary_past_days': max(0, min(365, int(o.get('diary_past_days') if o.get('diary_past_days') is not None else diarymod.PAST))),
            'diary_ahead_days': max(0, min(365, int(o.get('diary_ahead_days') if o.get('diary_ahead_days') is not None else diarymod.AHEAD))),
            'where_url': str(o.get('where_url') or WHERE_DEFAULT_URL).strip().rstrip('/'), 'where_token': str(o.get('where_token') or '').strip(),
            'ai_layer_url': str(o.get('ai_layer_url') or '').strip().rstrip('/'), 'ai_layer_token': str(o.get('ai_layer_token') or '').strip(),
            'facts_token': str(o.get('ai_layer_facts_token') or '').strip(), 'facts_block_words': [w.strip() for w in str(o.get('fact_block_words') or '').split(',') if w.strip()],
            'facts_sources': [w.strip().lower() for w in str(o.get('fact_sources') or '').split(',') if w.strip()],
            'tasks_url': str(o.get('tasks_url') or 'http://32c8114c-ih-tasks:8818').strip().rstrip('/'), 'tasks_token': str(o.get('tasks_token') or '').strip(),
            'speaker_url': str(o.get('speaker_url') or '').strip().rstrip('/'), 'speaker_token': str(o.get('speaker_token') or '').strip(),
            'hearth': hearthmod.parse_options(o.get('hearth')),
            'inbox_live': o.get('inbox_events') == 'live', 'inbox_url': str(o.get('inbox_url') or 'http://172.30.32.1:8800').strip().rstrip('/'), 'inbox_token': str(o.get('inbox_token') or '').strip(),
            'broker_url': str(o.get('broker_url') or '').strip(), 'broker_key': str(o.get('broker_key') or '').strip(),
            'address_unset': [k for k in brokerlookup.ADDRESS_OPTIONS if not str(o.get(k) or '').strip()],
            'personas': personas}, problems


def in_quiet(now_min, start, end):
    s, e = to_min(start), to_min(end)
    if s == e:
        return False
    return (s <= now_min < e) if s < e else (now_min >= s or now_min < e)


class Assistant(looks.Looks, outfit.Wardrobe, feelings.Feelings, cures.Cures, world.World, parcels.Parcels, camera.Camera, phones.Phones, neighbours.Neighbours):
    def __init__(self, opts, data_dir='/data', log=print, opener=None, sleep=time.sleep, clock=time.time, tz=None, ha=None, facts_opener=None, rng=None, gif_opener=None, caldav_factory=None):
        self.opts, self.log, self.clock, self.sleep = opts, log, clock, sleep
        self.data_dir = data_dir
        place_picture.OWN_FOLDER = os.path.join(data_dir, 'nook_places')
        self._caldav = None
        self.caldav_factory = caldav_factory
        self.gif_opener = gif_opener   # urlopen-like for GIPHY (tests inject a fake)
        self.data_opener = None      # urlopen-like for the generic data lookup (tests inject a fake)
        self.image_opener = None      # urlopen-like for POST /image of the AI Layer (tests inject a fake)
        self.cutout_run = None        # subprocess.run-like for the background cut-out (tests inject a fake)
        self.character = charmod.Character(self)   # task 861: Clara's layered character (kept in the database)
        self.screen_outfit, self.outfit_at, self.outfit_seen = outfit.Screen(self.character, self.screen_dress, self.screen_uniform), {}, {}   # tasks 879/903
        self.facts_ai_opener = None   # urlopen-like for the AI Layer fact check (tests inject a fake)
        self.weather_opener = None   # urlopen-like for the weather lookup (tests inject a fake)
        self.news_opener = None      # urlopen-like for the news lookup (tests inject a fake)
        self.inbox_opener = None     # urlopen-like for the inbox write call to ih_brain (tests inject a fake)
        self.diary_opener = None     # urlopen-like for the shared diary call to ih_brain (tests inject a fake)
        self.phone_opener = None     # urlopen-like for the private heart-rate lookup (tests inject a fake)
        self.where_opener = None     # urlopen-like for the who-is-where lookup (tests inject a fake)
        self.facts_opener = facts_opener   # urlopen-like, for the orchestrator facts (tests inject a fake)
        self.ha = ha   # Home Assistant client (calendar_events, state); None = no HA
        self.tz = tz
        self.rng = rng or random.random
        self.progress_publish_at = {}
        self.adb = assistantdb.get(data_dir)
        class _TuningStore:
            doc_get = staticmethod(lambda name, a=self.adb: a.read_doc('tuning', name))
            doc_set = staticmethod(lambda name, doc, a=self.adb: a.write_doc('tuning', name, doc))
        self.tuning = tuning.Tuning(_TuningStore, self.clock, self.rng)
        self.work = persona_work.Work(self)
        self.voice = voicechat.VoiceChat(self)
        self.tour = screen_tour.Tour(self)
        self.party_lock = threading.Lock()
        self.town = town.Ticks(self)   # task 941: town ticks, out of the way of everything else
        self.cfg, self.stores, self.discord = {}, {}, {}
        for p in opts['personas']:
            k = p['key']
            for dk, dv in PLAN_DEFAULTS.items():
                p.setdefault(dk, list(dv) if isinstance(dv, list) else dv)
            p.setdefault('levels', levels.resolve(k, p))
            self.cfg[k] = p
            self.stores[k] = PersonaStore(data_dir, k, clock, self.adb)
            self.stores[k].ensure_reply_progress()
            if p['bot_token'] and p['user_id']:
                self.discord[k] = Discord(p['bot_token'], opener, sleep)
        self.avatar_at = {}
        self.picture_lock = threading.Lock()
        seasonal_avatars.apply_defaults(self.cfg, self.discord)
        self.init_push()
        self.hearth = self.make_hearth()
        self.import_chat_memory()
        self.inbox = None
        if any(c.get('inbox_reactions') for c in self.cfg.values()) and (opts.get('inbox_token') or not opts.get('inbox_live') or (opts.get('broker_url') and opts.get('broker_key'))):
            self.inbox = inboxmod.InboxEvents(opts.get('inbox_url'), opts.get('inbox_token'), opts.get('inbox_live'), data_dir, log, clock=clock)
            self.inbox_at = {}

    # ---- joined-up memory (task #759) ----
    def remember_chat(self, key, who, text, msg_id=None, utc_ts=None):
        """Keep one message of a private chat (memory personas only). Never raises and never logs the text: the chat must go on."""
        if key not in chatmemory.MEMORY_PERSONAS or not str(text or '').strip():
            return
        try:
            utc = utc_ts or time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(self.clock()))
            self.adb.chat_insert(key, chatmemory.local_stamp(utc, self.tz), who, chatmemory.keep_text(text), None if msg_id is None else str(msg_id))
        except Exception as e:
            ihlog.report(self.log, 'persona %s: chat memory not written' % key, e)

    def import_chat_memory(self):
        """Once per persona: copy the messages still in the inbox file into the memory, so it does not start empty."""
        for key in chatmemory.MEMORY_PERSONAS & set(self.stores):
            try:
                st = self.stores[key]
                if st.state().get('memory_imported') or self.adb.db is None:
                    continue
                for ev in st.read_inbox(0, 1000):
                    if ev.get('type') == 'message' and ev.get('msg_id') is not None:
                        self.remember_chat(key, 'them', ev.get('text') or '(attachment)', ev['msg_id'], ev.get('ts'))
                st.update_state(lambda s: s.__setitem__('memory_imported', True))
            except Exception as e:
                ihlog.report(self.log, 'persona %s: chat memory import failed' % key, e)

    def memory(self, key, op, args):
        """The persona's own memory tools. -> (text, is_error). No HTTP route on purpose: only its own toolbox gets here."""
        if key not in chatmemory.MEMORY_PERSONAS or key not in self.stores:
            return 'no chat memory for this persona', True
        today = self.now().strftime('%Y-%m-%d')
        try:
            if op == 'recall':
                return chatmemory.recall(self.adb, key, args)
            if op == 'promise_add':
                return chatmemory.promise_add(self.adb, key, args, today)
            if op == 'promise_done':
                return chatmemory.promise_done(self.adb, key, args, today)
            if op == 'forget':
                return chatmemory.forget(self.adb, key, args)
            return 'unknown memory operation', True
        except Exception as e:
            ihlog.report(self.log, 'persona %s: chat memory %s' % (key, op), e)
            return 'the chat memory is not available just now', True

    def chat_history(self, key, limit=None):
        """The last messages of this chat's OWN private Discord chat, read with its own bot. -> (text, is_error). The channel is worked out
        here from the chat's configured person, never taken from the caller. No HTTP route on purpose: only its own toolbox gets here."""
        if key not in self.discord:
            return 'you have no private chat to read', True
        try:
            limit = chathistory.LIMIT_DEFAULT if limit in (None, '') else max(1, min(chathistory.LIMIT_MAX, int(limit)))
        except (TypeError, ValueError):
            return 'limit is a number', True
        d, uid = self.discord[key], self.cfg[key]['user_id']
        try:
            # asked afresh, not the cached id: after a change of person the old person's chat must not be readable
            msgs = d.messages_after(d.open_dm(uid), None, limit)
            return chathistory.render(msgs, uid, self.tz), False
        except (DiscordError, KeyError, TypeError, ValueError) as e:
            ihlog.report(self.log, 'persona %s: chat history' % key, e)
            return 'the chat history could not be read just now', True

    def make_hearth(self):
        """0.23.0: Hearth, the shared household assistant, when its option is enabled and a household persona with its key exists."""
        h = self.opts.get('hearth') or {}
        if not h.get('enabled'):
            return None
        k = h['persona']
        if k not in self.cfg or not self.cfg[k].get('household'):
            self.log('hearth: enabled but no household persona %s: off' % k)
            return None
        if not (h['speaker'] and h['alarm_entity']):
            self.log('hearth: speaker or alarm_entity not set: bedtime message will not run')
        hz = hearthmod.Hearth(self.ha, h, hearthmod.make_speaker_client(self.opts.get('speaker_url'), self.opts.get('speaker_token')), self.now, self.sleep, self.log,
                                lambda: self.is_live(k), store=self.stores[k], rng=self.rng,
                                ai=welcomemod.make_ai_client(self.opts.get('ai_layer_url'), self.opts.get('ai_layer_token')))
        def where():
            code, body = self.whereis_view(k)
            return (body.get('where') or {}).get('people') if code == 200 and body.get('ok') else {}
        hz.where = where
        hz.news = hearthmod.make_news_client(self.opts.get('news_url'), self.opts.get('news_token'), self.news_opener, NEWS_TIMEOUT_S)
        return hz

    def apply_links(self):
        """Hand changed broker tokens and addresses to the clients that were built once at start (inbox events, Hearth)."""
        if self.inbox is not None:
            self.inbox.url, self.inbox.token = str(self.opts.get('inbox_url') or '').rstrip('/'), str(self.opts.get('inbox_token') or '')
        hz = self.hearth
        if hz is not None:
            hz.speak = hearthmod.make_speaker_client(self.opts.get('speaker_url'), self.opts.get('speaker_token'))
            hz.ai = welcomemod.make_ai_client(self.opts.get('ai_layer_url'), self.opts.get('ai_layer_token'))
            hz.news = hearthmod.make_news_client(self.opts.get('news_url'), self.opts.get('news_token'), self.news_opener, NEWS_TIMEOUT_S)

    def start_hearth(self):
        """Follow Home Assistant state changes for the alarm and the kitchen door. -> the thread, or None."""
        if self.hearth is None or self.ha is None:
            return None
        self.hearth_stop = threading.Event()
        t = threading.Thread(target=self.hearth.listen, args=(self.hearth_stop,), daemon=True)
        t.start()
        return t

    # ---- push from the Discord Gateway (0.15.0) ----
    def init_push(self):
        self.gateways, self.wake_events = {}, {k: threading.Event() for k in self.cfg}
        self.poll_at, self.burst_until, self.react_now = {}, {}, set()

    def start_gateways(self, connect=None):
        """One Gateway listener per persona bot (reading is not gated by dry-run, exactly like polling). Off with discord_push: false."""
        if not self.opts.get('discord_push', True):
            self.log('gateway: off (discord_push is false); polling every %d s' % POLL_S)
            return 0
        for k in self.discord:
            c = self.cfg[k]
            kw = {'connect': connect} if connect else {}
            self.gateways[k] = gatewaymod.GatewayClient(k, c['bot_token'], c['user_id'], lambda kind, k=k: self.push_wake(k, kind), self.log, on_click=lambda info, k=k: self.handle_click(k, info), **kw)
            self.gateways[k].start()
        return len(self.gateways)

    def stop_gateways(self):
        for g in self.gateways.values():
            g.stop()
        for g in self.gateways.values():
            g.join()

    def push_ok(self, key):
        g = getattr(self, 'gateways', {}).get(key)
        return bool(g and g.healthy())

    def push_wake(self, key, kind):
        """Called from the gateway thread: memory flags only (no store, no Discord call), then wake the persona's worker."""
        self.burst_until[key] = self.clock() + WAKE_BURST_S
        if kind == gatewaymod.WAKE_REACTION:
            self.react_now.add(key)
        self.wake_events[key].set()

    def poll_due(self, key):
        """Ask Discord for new messages now? Always while the push connection is not ready (so a dead socket loses nothing);
        with push ready: right after a push, and every POLL_FALLBACK_S as a safety net."""
        now = self.clock()
        if not self.push_ok(key) or now < self.burst_until.get(key, 0):
            return True
        return now - self.poll_at.get(key, 0) >= POLL_FALLBACK_S

    def react_every(self, key):
        """Seconds between reaction checks: at once after a reaction push, slow while push is ready, else as before."""
        if key in getattr(self, 'react_now', ()):
            self.react_now.discard(key)
            return 0
        return POLL_FALLBACK_S if self.push_ok(key) else REACT_EVERY_S

    def wait_tick(self, key, timeout=POLL_S):
        """The worker's pause between ticks: ends early when a push arrives."""
        ev = self.wake_events[key]
        woken = ev.wait(timeout)
        ev.clear()
        return woken

    # ---- helpers ----
    def now(self):
        return datetime.datetime.fromtimestamp(self.clock(), self.tz) if self.tz else datetime.datetime.fromtimestamp(self.clock(), datetime.timezone.utc)

    def is_live(self, key):
        return self.opts['mode'] == 'live' and self.cfg[key]['live']

    # ---- guests on Clara's screen (task 941, party.py) ----
    def party_folder(self):
        return os.path.join(self.data_dir, 'party')

    def party_name(self):
        """The party picture for her screen, or '': only while she is at home. A guest who is due arrives here, because the screen
        is asking for its picture just now, so the bell follows the door scene. Fails to ''."""
        try:
            folder = self.guests_folder()      # an owner's party, else the visit she arranged (phones.py)
            if outfit.KEY not in self.stores or not party.current(folder, self.clock()) or self.world_place():
                return ''
            with self.party_lock:
                guest = party.arrive(folder, self.clock(), self.party_free)
            if guest:
                self.log('party: %s is at the door' % guest['name'])
                threading.Thread(target=self.party_ring, args=(guest,), daemon=True).start()
            return party.answer(folder, self.clock(), self.stores[outfit.KEY].state().get('feelings') or {})
        except Exception as e:
            ihlog.report(self.log, 'party', e)
            return ''

    def party_free(self):
        """May a guest ring now? Only while she is up and her screen is doing nothing else, outside its night hours and not muted.
        A dark screen is fine (the greeting lights it). Anything unknown means no."""
        ha = self.ha
        try:
            for entity, want in PARTY_IDLE:
                if ha.state(entity) != want:
                    return False
            if ha.state('select.clara_screen_clara_place') in ('bed', 'bed reading', None):
                return False
            first, last = (int(float(ha.state('number.clara_screen_night_%s' % n))) for n in ('starts', 'ends'))
            hour = self.now().hour
            if first <= hour < last if first <= last else hour >= first or hour < last:
                return False
            routine_now = self.world_routine() if self.world_on() else None
            if routine_now and routine_now[1] == 'bed':
                return False
            voice, work, tour = (getattr(self, n, None) for n in ('voice', 'work', 'tour'))
            return not ((voice and voice.waiting(outfit.KEY)) or (work and work.screen_turn(outfit.KEY)) or (tour and tour.pending))
        except Exception as e:
            ihlog.report(self.log, 'party free', e)
            return False

    def party_ring(self, guest):
        """The doorbell and her greeting, on her screen's own speaker and nowhere else; then her room is the party room."""
        try:
            self.sleep(PARTY_RING_AFTER_S)             # the screen is fetching the door picture
            if not self.party_free():
                self.log('party: %s came in quietly (she was busy)' % guest['name'])
                return
            row = party.current(self.guests_folder(), self.clock())
            if not row:
                return
            hello = guest.get('hello') or PARTY_HELLO % guest['name']
            say = {'entity_id': screen_tour.SATELLITE, 'message': hello, 'preannounce': True}
            if row.get('bell'):                        # else Home Assistant's own short chime
                say['preannounce_media_id'] = row['bell']
            self.ha.post('services/assist_satellite/announce', say, 90)
            self.ha.call_service('select', 'select_option', {'entity_id': 'select.clara_screen_clara_place', 'option': row['room']})
        except Exception as e:
            ihlog.report(self.log, 'party bell', e)

    def tick_party(self, key):
        """Once, when a party runs out: a silent reminder_due event (source 'party'), so she can change, go to bed or stay up.
        Her clothes are not touched here and nothing is sent to anyone. Quiet hours do not hold it back. -> True if queued."""
        if key != outfit.KEY or key not in self.stores or not self.is_live(key):
            return False
        with self.party_lock:
            if not party.ended(self.party_folder(), self.clock()):
                return False
        facts = {'kind': 'party_over'}
        try:
            with self.character.lock:       # party clothes are not a choice for the new day: the morning outfit may follow
                doc = self.character.load(key)
                if doc.pop('worn_day', None):
                    self.character.save(key, doc)
            facts['wearing'] = charmod.current(self.character.load(key)).get('torso') or ''
            room = self.ha.state('select.clara_screen_clara_place') if self.ha else None
            if room not in (None, 'unavailable', 'unknown'):       # a screen that is off does not stop the turn
                facts['screen_room'] = room
        except Exception as e:
            ihlog.report(self.log, 'party over', e)
        self.stores[key].append_event({'type': 'reminder_due', 'source': 'party', 'facts': facts, 'suggested_text':
                                       'The party is over and everyone has gone home. What you do now is up to you.'})
        self.log('persona %s: party over, turn queued' % key)
        return True

    def party_png(self, filename):
        try:
            wear = None
            try:
                wear = self.screen_wear(filename)
            except Exception as e:          # without her clothes the loaded picture still shows
                ihlog.report(self.log, 'party clothes', e)
            return party.png(self.guests_folder(), self.clock(), filename, wear)
        except Exception as e:
            ihlog.report(self.log, 'party picture', e)
            return None

    def party_loop(self, filename):
        try:
            return party.loop(self.guests_folder(), self.clock(), filename)
        except Exception as e:
            ihlog.report(self.log, 'party moving parts', e)
            return None

    def party_set(self, body):
        def until(text):
            d = datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M')
            return d.replace(tzinfo=self.now().tzinfo).timestamp()
        try:
            got = party.change(self.party_folder(), self.clock(), body, until, feelings.PLACES)
        except party.PartyError as e:
            return 400, {'ok': False, 'why': str(e)}
        self.log('party: %s' % ('on' if got['on'] else 'off'))
        return 200, dict(got, ok=True)

    def authed(self, header):
        tok = self.opts['api_token']
        if not tok or not header or not header.startswith('Bearer '):
            return False
        return hmac.compare_digest(header[7:].strip().encode(), tok.encode())

    def _day(self):
        return self.now().strftime('%Y-%m-%d')

    def _channel(self, key):
        """DM channel id of this persona's person (cached in the persona's own state)."""
        st = self.stores[key].state()
        if st.get('dm_channel'):
            return st['dm_channel']
        ch = self.discord[key].open_dm(self.cfg[key]['user_id'])
        self.stores[key].update_state(lambda s: s.__setitem__('dm_channel', ch))
        return ch

    def trace_batch(self, trace_id, spans):
        """Best-effort metadata-only trace upload. Message text and Discord IDs never leave the add-on."""
        if not self.opts.get('trace_url') or not self.opts.get('ingest_token') or not spans:
            return
        req = urllib.request.Request(self.opts['trace_url'] + '/trace',
            data=json.dumps({'trace_id': trace_id, 'spans': spans}).encode(), method='POST',
            headers={'Authorization': 'Bearer ' + self.opts['ingest_token'], 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=3) as r:
                if not 200 <= r.status < 300:
                    self.log('trace upload failed (http_error)')
        except Exception as e:
            ihlog.report(self.log, 'trace upload', e)

    def sender_label(self, key):
        """Configured short label; never infer a person's identity from a persona key."""
        label = self.cfg.get(key, {}).get('sender_label', 'unknown')
        return label if isinstance(label, str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,47}', label) else 'unknown'

    def trace_message(self, key, ev):
        """Create a trace at the Discord-to-persona inbox boundary and retain local correlation metadata."""
        tid, root, queued = uuid.uuid4().hex, secrets.token_hex(8), secrets.token_hex(8)
        started = self.clock()
        ev['trace'] = {'id': tid, 'root': root, 'queued': queued, 'started': started}
        text = str(ev.get('text') or '')   # only sizes leave this function, never the text
        attrs = ihtrace.clean_attrs({'persona': str(key), 'sender': self.sender_label(key), 'kind': 'message',
                                   'in_bytes': len(text.encode('utf-8')), 'chars': len(text),
                                   'attachments': int(ev.get('attachments') or 0)})
        self.trace_batch(tid, [
            {'span_id': root, 'parent_span_id': None, 'component': 'discord', 'operation': 'direct_message',
             'status': 'ok', 'reason': '', 'started_at': started, 'duration_ms': 0, 'attrs': attrs},
            {'span_id': queued, 'parent_span_id': root, 'component': 'ih_assistant', 'operation': 'inbox_queue',
             'status': 'ok', 'reason': '', 'started_at': started, 'duration_ms': 0}
        ])

    def _count_out(self, key, kind):
        day = self._day()
        def f(s):
            o = s.setdefault('out', {})
            if o.get('day') != day:
                o.clear(); o['day'] = day
            o[kind] = int(o.get(kind, 0)) + 1
        self.stores[key].update_state(f)

    def out_today(self, key):
        o = self.stores[key].state().get('out', {})
        return (int(o.get('reply', 0)) + int(o.get('checkin', 0))) if o.get('day') == self._day() else 0

    def checkins_today(self, key):
        """0.12.1: check-ins started today. Replies to the person's own messages do NOT count against the check-in allowance
        (a chatty day used to block every check-in)."""
        o = self.stores[key].state().get('out', {})
        return int(o.get('checkin', 0)) if o.get('day') == self._day() else 0

    def tick_avatar(self, key):
        """Task 739 / 776: the picture and the season, checked at most once an hour. A persona that can be asked gets ONE private prompt per season
        change and decides itself; otherwise (or with `seasonal_avatar_auto_swap`) the picture is swapped here. The configured picture is also
        applied on first use and when the owner changes `avatar_normal`; a picture the persona chose itself is not overwritten by a restart."""
        if not self.opts.get('seasonal_avatars', True) or key not in self.discord or not self.is_live(key):
            return
        c, st, now = self.cfg[key], self.stores[key], self.clock()
        if now - self.avatar_at.get(key, 0) < AVATAR_CHECK_S:
            return
        self.avatar_at[key] = now
        normal, seasons_cfg = c.get('avatar_normal', ''), c.get('avatar_seasons') or {}
        if not normal and not seasons_cfg:
            return
        s = st.state()
        season, chosen = seasons.current(self.now().date()), s.get('avatar_chosen')
        seen, last = s.get('avatar_normal_seen'), s.get('avatar_season')
        repinned = seen is not None and seen != normal          # the owner changed the option: it wins over the persona's choice
        if repinned or (chosen and self.approved_avatar(chosen)[0] is None):
            chosen = None
            st.update_state(lambda x: x.pop('avatar_chosen', None))
        if seen != normal:
            st.update_state(lambda x: x.__setitem__('avatar_normal_seen', normal))
        ask = not self.opts.get('seasonal_avatar_auto_swap') and self.can_ask_picture(key)
        if ask and last is None:   # first run of this version: a season picture still on from before means that season has since ended
            last = next((n for n, f in seasons_cfg.items() if f == s.get('avatar_applied') and f != normal and n != season), None)
        if ask and not repinned and s.get('avatar_applied') is not None:
            if last is None:
                st.update_state(lambda x: x.__setitem__('avatar_season', season))   # nothing to tell
            elif last != season:
                self.ask_season_picture(key, last, season)
            return
        if last != season:
            st.update_state(lambda x: x.__setitem__('avatar_season', season))
        want = seasonal_avatars.wanted(chosen or normal, seasons_cfg, season)
        if not want or st.state().get('avatar_applied') == want:
            return
        if st.state().get('avatar_current') == want:           # already on the profile (the persona chose it): nothing to send
            st.update_state(lambda x: x.__setitem__('avatar_applied', want))
            return
        patch = {'avatar': None}
        if want != seasonal_avatars.CLEAR:
            raw, why = self.approved_avatar(want)
            if raw is None or len(raw) > AVATAR_MAX:
                self.log('persona %s: seasonal avatar %s not used (%s)' % (key, want, why or 'too big'))
                return
            mime = 'image/png' if raw[:8] == b'\x89PNG\r\n\x1a\n' else 'image/jpeg'
            patch['avatar'] = 'data:%s;base64,%s' % (mime, base64.b64encode(raw).decode())
        if self.avatar_limited(key):
            return
        try:
            self.discord[key].call('PATCH', '/users/@me', patch)
        except DiscordError as e:
            self.log('persona %s: seasonal avatar failed (%s), retry in an hour' % (key, e))
            return
        self.avatar_stamp(key)
        st.update_state(lambda x: x.update({'avatar_applied': want, 'avatar_current': want}))
        st.log_outbox({'kind': 'identity', 'mode': 'live', 'changed': ['avatar (season)'], 'private_prompt': False})
        self.log('persona %s: seasonal avatar set (%s)' % (key, want))

    def can_ask_picture(self, key):
        """Whether this persona gets private prompts and has the set_picture tool."""
        c = self.cfg[key]
        return not c.get('household') and c['autonomy_level'] > 0 and any(t['name'] == 'set_picture' for t in mcp_toolbox.tools_for(key))

    def picture_files(self, key):
        """Pictures this persona may use: the approved folder without the pictures other personas had made."""
        try:
            files = os.listdir(os.environ.get('IHP_AVATARS', '/data/avatars'))
        except OSError:
            return []
        return sorted(f for f in files if AVATAR_FILE_RE.match(f) and avatar_art.made_by(f) in ('', key))

    def ask_season_picture(self, key, before, season):
        """One private prompt for one season change. Waits (next hourly check) while it is quiet hours or another private prompt is open."""
        c, st, now = self.cfg[key], self.stores[key], self.now()
        if in_quiet(now.hour * 60 + now.minute, c['quiet_start'], c['quiet_end']) or self.self_open(key):
            return
        own = [f for f in self.picture_files(key) if f.startswith((key + '-', 'made-', 'character-'))]
        user = st.profile().get('person_name') or 'the person you chat with'
        text = seasonal_avatars.PROMPT.replace('{change}', seasonal_avatars.change_text(before, season)).replace('{user}', user).replace('{files}', ', '.join(own) or 'none')
        if c.get('fixed_rule'):
            text += ' Your fixed rule still applies: ' + c['fixed_rule']
        t = self.clock()

        def add(x):
            x['avatar_season'] = season                         # mark first: once per change
            lg = [e for e in (x.get('self_log') or []) if isinstance(e, dict)]
            lg.append({'at': t, 'prompt_id': SEASON_PROMPT_ID, 'status': 'asked'})
            x['self_log'] = lg[-selfmod.LOG_KEEP:]
            x['self_open'] = {'id': SEASON_PROMPT_ID, 'at': t}
        st.update_state(add)
        st.append_event({'type': 'self_prompt', 'silent': True, 'source': 'self', 'prompt_id': SEASON_PROMPT_ID, 'text': text[:2000], 'facts': {'group': 'identity'}})
        self.log('persona %s: season picture prompt queued' % key)

    # ---- who may change the picture right now ----
    PICTURE_ASK_RE = PICTURE_ASK_RE
    def picture_turn(self, key, evs, handoff_results):
        """Kept with each work claim: did the person's OWN private chat, or words spoken on the screen, ask about the picture in this
        turn? Anything from elsewhere in the same turn (hand-over results, other assistants, reminders, forwarded messages,
        attachments) means no. -> dict."""
        own = [e for e in evs if e.get('type') in PICTURE_EVENTS]
        clean = (bool(own) and not handoff_results and all(e.get('type') in OWN_EVENTS + PICTURE_EVENTS for e in evs)
                 and not any(e.get('forwarded') or e.get('attachments') for e in own))
        asked = False
        if clean:
            import calendar
            last, recent = max(e['id'] for e in own), []
            for e in self.stores[key].read_inbox(max(0, last - 20), 20):
                try:
                    if e.get('type') in PICTURE_EVENTS and not e.get('forwarded') and self.clock() - calendar.timegm(time.strptime(e['ts'], '%Y-%m-%dT%H:%M:%SZ')) < PICTURE_ASK_S:
                        recent.append(e)
                except (ValueError, KeyError, TypeError):
                    continue
            asked = any(PICTURE_ASK_RE.search(str(e.get('text') or '')) for e in own + recent)
        # lights (task 780): the person's own chat or spoken words, and nothing from anywhere else in the same turn
        own_ask = (not handoff_results and any(e.get('type') in ASK_EVENTS for e in evs) and all(e.get('type') in OWN_EVENTS + ASK_EVENTS for e in evs)
                   and not any(e.get('forwarded') or e.get('attachments') for e in evs))
        return {'asked': asked, 'private': any(e.get('type') == 'self_prompt' for e in evs), 'own_ask': own_ask}

    def asked_in_own_words(self, key):
        """True while the open turn came only from the person and has read no outside content. No open turn = False."""
        turn = self.work.state(key).get('inflight') or {}
        return bool(turn.get('own_ask') and not turn.get('outside') and self.clock() - turn.get('at', 0) < persona_work.CLAIM_TTL_S)

    def picture_source(self, key):
        """The ONE gate for changing the picture: 'chat' (the person asked in their own chat or out loud), 'private' (a private prompt is open) or '' (no)."""
        turn = self.work.state(key).get('inflight') or {}
        if turn and self.clock() - turn.get('at', 0) >= persona_work.CLAIM_TTL_S:
            turn = {}
        if turn.get('asked') and not turn.get('outside'):
            return 'chat'
        return 'private' if self.self_open(key) and (not turn or turn.get('private')) else ''

    def note_outside_content(self, key):
        """The persona read something from outside in this turn (web, mail, a file, a public thread): a chat request no longer counts."""
        st = self.work.state(key)
        if st.get('inflight'):
            st['inflight']['outside'] = True
            self.work.save(key, st)

    def avatar_limited(self, key):
        return len([t for t in self.stores[key].state().get('avatar_api') or [] if self.clock() - t < 3600]) >= AVATAR_PER_HOUR

    def avatar_stamp(self, key):
        now = self.clock()
        self.stores[key].update_state(lambda s: s.__setitem__('avatar_api', [t for t in s.get('avatar_api') or [] if now - t < 3600] + [now]))

    def avatar_capped(self, key):
        """Inside a private prompt: one picture change a month; a season prompt has its own one change. -> refusal text or ''."""
        s = self.stores[key].state()
        o, done = s.get('self_open') or {}, (s.get('identity_changes') or {}).get('avatar', [])
        if o.get('id') == SEASON_PROMPT_ID:
            return 'you have already changed your picture for this season change' if any(t >= o.get('at', 0) for t in done) else ''
        return 'a private prompt may change the avatar once a month' if any(self.clock() - t < selfmod.CHANGE_WINDOW_S for t in done) else ''

    def picture_chosen(self, key, name):
        """Remember what the persona chose (name = file, or None for its usual picture), so no restart or check puts the old one back."""
        c, st = self.cfg[key], self.stores[key]
        normal, seasons_cfg = c.get('avatar_normal', ''), c.get('avatar_seasons') or {}
        season = seasons.current(self.now().date())
        # a seasonal picture is for its season only: the automatic swap must still go back to the usual one
        keep = name if name and not (self.opts.get('seasonal_avatar_auto_swap') and name in seasons_cfg.values() and name != normal) else None

        def mark(s):
            if keep:
                s['avatar_chosen'] = keep
            else:
                s.pop('avatar_chosen', None)
            s['avatar_applied'] = seasonal_avatars.wanted(keep or normal, seasons_cfg, season)
            s['avatar_current'] = name or normal
            s['avatar_normal_seen'] = normal
            s.setdefault('avatar_season', season)
        st.update_state(mark)

    def avatar_current(self, key):
        """-> (bytes, content type) of the picture last set from here, or None (cleared, or never set)."""
        s = self.stores[key].state()
        name = s.get('avatar_current') or s.get('avatar_applied')
        raw = self.approved_avatar(name)[0] if name and name != seasonal_avatars.CLEAR else None
        if raw is None:
            return None
        return raw, 'image/png' if raw[:4] == b'\x89PNG' else 'image/jpeg'

    def make_picture(self, key, description):
        """Task 776: a new picture from the persona's own description (ih_ai_layer), set as its Discord picture. Only when picture_source allows it.
        -> (code, body). The description is never logged."""
        source = self.picture_source(key)
        if not source:
            return 403, {'ok': False, 'why': 'only when your person asks for it in your chat, or during a private prompt'}
        words = list(self.opts.get('facts_block_words') or [])
        for k, st in self.stores.items():
            if k != key:
                pr = st.profile()
                words += [k, str(pr.get('name') or ''), str(pr.get('person_name') or '')]
        words.append(str(self.stores[key].profile().get('person_name') or ''))
        desc = re.sub(r'\s+', ' ', str(description or '')).strip()[:avatar_art.MAX_DESC]
        why = factsmod.clean(desc, words)[1]      # the check only: clean() also cuts to a search query length
        if why or len(desc) < 3:
            return 400, {'ok': False, 'why': 'describe the picture in a few words, with no names of real people and nothing private: it goes to a public service'}
        why = source == 'private' and self.avatar_capped(key)
        if why:
            return 429, {'ok': False, 'why': why}
        if self.avatar_limited(key):
            return 429, {'ok': False, 'why': 'the picture was changed too often in the last hour'}
        if not self.is_live(key):
            return 200, {'ok': True, 'dry': True, 'changed': []}
        url, tok = self.opts.get('ai_layer_url'), self.opts.get('ai_layer_token')
        if not url or not tok or key not in self.discord:
            return 409, {'ok': False, 'why': 'the picture maker is not set up'}
        st, day = self.stores[key], self._day()
        with self.picture_lock:
            made = st.state().get('avatar_made') or {}
            n = made.get('n', 0) if made.get('day') == day else 0
            if n >= avatar_art.DAILY_MAX:
                return 429, {'ok': False, 'why': 'that is %d new pictures today: try another day' % n}
            st.update_state(lambda s: s.__setitem__('avatar_made', {'day': day, 'n': n + 1}))
        cut = key in (self.opts.get('cutout_personas') or [])
        framing = ', head and torso, plain background' if cut else ''      # a plain background gives a cleaner edge
        raw, why = avatar_art.fetch(url, tok, desc + framing + ', square profile picture', 'avatar-%s-%d' % (key, int(self.clock())), AVATAR_MAX, self.image_opener)
        if raw is None:
            if why in ('dry', 'busy', 'not_available'):          # nothing was made: not counted
                st.update_state(lambda s: s.__setitem__('avatar_made', {'day': day, 'n': n}))
            if why == 'dry':
                return 200, {'ok': True, 'dry': True, 'changed': [], 'note': 'the picture maker is in test mode'}
            return 502, {'ok': False, 'why': 'the picture maker refused that description as private' if why == 'guard' else avatar_art.WHY.get(why, 'no picture was made')}
        if cut:
            out, why = cutout.apply(raw, AVATAR_MAX, self.cutout_run)
            if out is None:
                self.log('persona %s: background not cut out (%s), the picture is kept as made' % (key, why))
            else:
                raw = out
        folder = os.environ.get('IHP_AVATARS', '/data/avatars')
        name = 'made-%s-%s.%s' % (key, time.strftime('%Y%m%d%H%M%S', time.gmtime(self.clock())), avatar_art.image_ext(raw))
        try:
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, name), 'wb') as f:
                f.write(raw)
        except OSError:
            return 500, {'ok': False, 'why': 'the picture could not be saved'}
        code, r = self.identity(key, {'avatar_file': name, 'picture_source': source})
        if code == 200:
            r = dict(r, file=name)
        keep = st.state().get('avatar_chosen')
        for old in [f for f in self.picture_files(key) if f.startswith('made-') and avatar_art.made_by(f) == key and f != keep][:-avatar_art.KEEP]:
            try:
                os.remove(os.path.join(folder, old))
            except OSError:
                pass
        return code, r

    def tick_dates(self, key):
        """0.13.0: hand the persona a reminder_due event for birthdays and other dates, once per day, between dates_at and dates_latest.
        The persona writes the message itself. -> True if an event was queued."""
        c, st, now = self.cfg[key], self.stores[key], self.now()
        if not c['dates']:
            return False
        nm = now.hour * 60 + now.minute
        if not (to_min(c['dates_at']) <= nm <= to_min(c['dates_latest'])) or in_quiet(nm, c['quiet_start'], c['quiet_end']):
            return False
        day = now.strftime('%Y-%m-%d')
        if st.state().get('dates_done') == day:
            return False
        st.update_state(lambda s: s.__setitem__('dates_done', day))   # mark first: never twice, even if the hand-over below fails
        r = datesmod.due(now.date(), datesmod.parse(c['dates']), datesmod.leads(c['dates_leads']))
        if not r:
            return False
        self.maybe_intro(key)
        st.append_event(self._stamp_home(key, {'type': 'reminder_due', 'source': 'dates', 'facts': r[1], 'suggested_text': r[0][:900]}))
        self.log('persona %s: dates reminder queued (%s)' % (key, r[1]['days_ahead']))
        return True

    # ---- 0.26.0: special days (the person's own birthday / anniversary) ----
    def special_today(self, key):
        """-> [(word, name, year)] for the persona's own person on today's date (from the same `dates` lines the reminders use). No new option."""
        c = self.cfg[key]
        if c.get('household') or not c['dates']:
            return []
        person = self.stores[key].profile().get('person_name')
        return datesmod.own(self.now().date(), datesmod.parse(c['dates']), person)

    def special_line(self, key):
        """The sentence added to GET /behaviour on the day itself ('' on any other day)."""
        items = self.special_today(key)
        if not items:
            return ''
        word = ' and '.join(sorted({w for w, n, y in items}))
        return "Today is the person's %s: be a little warmer and more personal than usual in every reply today (and send one personal greeting if you have not yet)." % word

    def tick_special(self, key):
        """0.26.0: three silent-to-the-user hand-overs per special day: 3 days ahead, on the day (the persona sends ONE personal greeting) and the day after.
        Only the persona's own person; never in quiet hours; each fires once per date (state special_done). -> list of prompt ids queued."""
        c, st, now = self.cfg[key], self.stores[key], self.now()
        if c.get('household') or not c['dates'] or not self.is_live(key):
            return []
        if in_quiet(now.hour * 60 + now.minute, c['quiet_start'], c['quiet_end']):
            return []
        people = datesmod.parse(c['dates'])
        person = st.profile().get('person_name')
        done = st.state().get('special_done') or {}
        queued = []
        for p in selfmod.load_special():
            target = now.date() + datetime.timedelta(days=p['when'])
            items = datesmod.own(target, people, person)
            if not items:
                continue
            mark = '%s:%s' % (p['id'], target.isoformat())
            if mark in done:
                continue
            st.update_state(lambda s, m=mark: s.__setitem__('special_done', dict(list((s.get('special_done') or {}).items())[-19:] + [(m, 1)])))   # mark first: once per date
            word = ' and '.join(sorted({w for w, n, y in items}))
            turning = ''.join(' (turning %d)' % (target.year - y) for w, n, y in items[:1] if y and w == 'birthday')
            user = person or 'the person you chat with'
            text = p['text'].replace('{user}', user).replace('{what}', word).replace('{turning}', turning).replace('{date}', target.strftime('%A %-d %B'))
            if c.get('fixed_rule'):
                text += ' Your fixed rule still applies: ' + c['fixed_rule']
            self.maybe_intro(key)
            st.append_event({'type': 'self_prompt', 'source': 'special_day', 'prompt_id': p['id'], 'text': text[:1200], 'facts': {'group': 'special_day', 'days_from': p['when']}})
            self.log('persona %s: special day prompt queued (%s)' % (key, p['id']))
            queued.append(p['id'])
        return queued

    # ---- 0.25.0: private maintenance prompts ----
    def self_open(self, key):
        """True while a private prompt is open (queued less than SELF_WINDOW_S ago and not yet closed by selfdone)."""
        o = self.stores[key].state().get('self_open')
        return bool(isinstance(o, dict) and self.clock() - float(o.get('at', 0)) < selfmod.SELF_WINDOW_S)

    def approved_avatar(self, name):
        """-> (bytes, '') for a picture inside the approved folder, or (None, why). No paths, no links, up to AVATAR_MAX."""
        if not isinstance(name, str) or not AVATAR_FILE_RE.match(name):
            return None, 'avatar_file: a plain file name ending .png, .jpg or .jpeg'
        base = os.path.realpath(os.environ.get('IHP_AVATARS', '/data/avatars'))
        p = os.path.join(base, name)
        if os.path.islink(p) or os.path.dirname(os.path.realpath(p)) != base or not os.path.isfile(p):
            return None, 'avatar_file: not in the approved folder'
        try:
            with open(p, 'rb') as f:
                return f.read(AVATAR_MAX + 1), ''
        except OSError:
            return None, 'avatar_file: cannot be read'

    def self_prompt_blocked(self, key):
        """Why a private prompt may not start now (None = it may). Fixed rules, not prompt text."""
        c, st, now = self.cfg[key], self.stores[key], self.now()
        if c.get('household') or not self.is_live(key):
            return 'not a live private persona'
        if c['autonomy_level'] <= 0:
            return 'autonomy off'
        nm = now.hour * 60 + now.minute
        if in_quiet(nm, c['quiet_start'], c['quiet_end']):
            return 'quiet hours'
        t = self.clock()
        last = st.last_outbox_ts(('checkin', 'reminder', 'remind'))
        if last is not None and t - last < selfmod.QUIET_AFTER_CONTACT_S:
            return 'recent check-in or reminder'
        s = st.state()
        import calendar
        for e in st.read_inbox(0, 500)[-30:]:   # a check-in or reminder handed to the persona in the last 2 h
            try:
                if e.get('source') not in SILENT_SOURCES and e.get('type') in ('checkin_due', 'reminder_due') and t - calendar.timegm(time.strptime(e['ts'], '%Y-%m-%dT%H:%M:%SZ')) < selfmod.QUIET_AFTER_CONTACT_S:
                    return 'recent check-in or reminder'
            except (ValueError, KeyError, TypeError):
                continue
        log = s.get('self_log') or []
        if selfmod.fired_in(log, t, selfmod.MIN_GAP_S):
            return 'too soon after the last prompt'
        if len(selfmod.fired_in(log, t, 7 * selfmod.DAY_S)) >= selfmod.week_cap(c['autonomy_level']):
            return 'weekly cap reached'
        return None

    def tick_self(self, key):
        """0.25.0: at most one private prompt a day, drawn from self_prompts.json. One roll per day (chance = weekly cap / 7), so a day
        that is missed (add-on off, quiet hours all day) is dropped, never fired late. Queues a silent self_prompt event; nothing goes to Discord.
        -> the prompt id queued, or None."""
        c, st = self.cfg[key], self.stores[key]
        if c['autonomy_level'] <= 0:
            return None
        day = self._day()
        s = st.state()
        if s.get('self_day') == day:
            return None
        if self.self_prompt_blocked(key):
            return None   # quiet hours, a recent check-in, too soon...: try again on a later tick today; the day is not used up
        st.update_state(lambda x: x.__setitem__('self_day', day))   # mark first: one roll a day, even if the hand-over below fails
        if self.rng() >= selfmod.daily_chance(c['autonomy_level']):
            return None
        rules, prompts = selfmod.load()
        t = self.clock()
        pool = [x for x in selfmod.eligible(prompts, c['autonomy_level'], s.get('self_log') or [], t)
                if selfmod.usable(x, s) and (x.get('group') != 'journal' or c.get('journal_weekly'))]
        if not pool:
            return None
        p = selfmod.pick(pool, s.get('self_log') or [])
        prof = st.profile()
        user, persona = prof.get('person_name') or 'the person you chat with', prof.get('name') or key
        text = selfmod.render(rules + ' ' + p['text'], user, persona)
        if '{tastes}' in text or '{asked}' in text or '{pending}' in text:
            text = text.replace('{tastes}', selfmod.summary_tastes(s.get('tastes') or {})).replace('{asked}', selfmod.summary_asked(s.get('asked') or [])).replace('{pending}', selfmod.summary_asked(selfmod.pending(s.get('asked') or [])))
        if c.get('fixed_rule'):
            text += ' Your fixed rule still applies: ' + c['fixed_rule']
        def add(x):
            lg = [e for e in (x.get('self_log') or []) if isinstance(e, dict)]
            lg.append({'at': t, 'prompt_id': p['id'], 'status': 'asked'})
            x['self_log'] = lg[-selfmod.LOG_KEEP:]
            x['self_open'] = {'id': p['id'], 'at': t}
        st.update_state(add)
        st.append_event({'type': 'self_prompt', 'silent': True, 'source': 'self', 'prompt_id': p['id'], 'text': text[:2000], 'facts': {'group': p.get('group', '')}})
        self.log('persona %s: private prompt queued (%s)' % (key, p['id']))
        return p['id']

    def selfdone(self, key, body):
        """The persona closes a private prompt: writes the audit line (time, prompt id, action kind, one short line). No private text is kept beyond that line."""
        pid, action = body.get('prompt_id'), body.get('action', 'none')
        if not isinstance(pid, str) or not re.fullmatch(r'[a-z0-9_]{1,40}', pid):
            return 400, {'ok': False, 'why': 'prompt_id: the id from the prompt'}
        if action not in selfmod.ACTIONS:
            return 400, {'ok': False, 'why': 'action is one of ' + ', '.join(selfmod.ACTIONS)}
        outcome, st = selfmod.clean_outcome(body.get('outcome')), self.stores[key]
        def done(x):
            lg = x.get('self_log') or []
            for e in reversed(lg):
                if isinstance(e, dict) and e.get('prompt_id') == pid and e.get('status') == 'asked':
                    e.update({'status': 'done', 'done_at': self.clock(), 'action': action, 'outcome': outcome})
                    break
            else:
                return False
            x['self_log'] = lg
            if (x.get('self_open') or {}).get('id') == pid:
                x.pop('self_open', None)
            return True
        if not st.update_state(done):
            return 404, {'ok': False, 'why': 'no open prompt with that id'}
        st.log_outbox({'kind': 'selfdone', 'prompt_id': pid, 'action': action})
        return 200, {'ok': True}

    # ---- 0.27.0: asked items and tastes (new releases, taste follow-up) ----
    def asked_add(self, key, body):
        """Record that a film, album or game was suggested (or answer an earlier one). The same kind+title is never added twice:
        a repeat returns duplicate:true and only changes the answer if one is given."""
        kind, title = body.get('kind'), ' '.join(str(body.get('title') or '').split())[:120]
        creator = ' '.join(str(body.get('creator') or '').split())[:120]
        answer = body.get('answer', None)
        date = str(body.get('date') or '')[:10]
        if kind not in selfmod.KINDS:
            return 400, {'ok': False, 'why': 'kind is one of ' + ', '.join(selfmod.KINDS)}
        if not title:
            return 400, {'ok': False, 'why': 'title required'}
        if answer is not None and answer not in selfmod.ANSWERS:
            return 400, {'ok': False, 'why': 'answer is one of yes, no, later, liked, disliked or empty'}
        if date and not re.fullmatch(r'\d{4}(-\d{2}(-\d{2})?)?', date):
            return 400, {'ok': False, 'why': 'date: YYYY, YYYY-MM or YYYY-MM-DD'}
        res = {}
        def add(x):
            lst = [e for e in (x.get('asked') or []) if isinstance(e, dict)]
            e = selfmod.asked_find(lst, kind, creator, title)
            if e:
                res['dup'] = True
                if answer is not None:
                    e['answer'] = answer
                    e['answered_at'] = time.strftime('%Y-%m-%d', time.gmtime(self.clock()))
            else:
                res['dup'] = False
                lst.append({'kind': kind, 'creator': creator, 'title': title, 'date': date or time.strftime('%Y-%m-%d', time.gmtime(self.clock())), 'answer': answer or ''})
            x['asked'] = lst[-selfmod.ASKED_KEEP:]
            return True
        self.stores[key].update_state(add)
        return 200, {'ok': True, 'duplicate': res.get('dup', False)}

    def asked_view(self, key):
        s = self.stores[key].state()
        return 200, {'ok': True, 'asked': (s.get('asked') or [])[-100:], 'tastes': s.get('tastes') or {}, 'discovery': not s.get('discovery_off')}

    def taste_set(self, key, body):
        """Save what the person likes or dislikes under a short key (for example film:sci-fi). verdict clear removes it."""
        k, v = str(body.get('key') or '').strip().lower(), body.get('verdict')
        if not re.fullmatch(r'[a-z0-9][a-z0-9 :_\-]{0,39}', k):
            return 400, {'ok': False, 'why': 'key: short text such as film:sci-fi'}
        if v not in selfmod.VERDICTS:
            return 400, {'ok': False, 'why': 'verdict is liked, disliked or clear'}
        def put(x):
            t = dict(x.get('tastes') or {})
            t.pop(k, None)
            if v != 'clear':
                t[k] = {'verdict': v, 'at': time.strftime('%Y-%m-%d', time.gmtime(self.clock()))}
            x['tastes'] = dict(list(t.items())[-selfmod.TASTES_KEEP:])
            return True
        self.stores[key].update_state(put)
        return 200, {'ok': True}

    def discovery_set(self, key, body):
        """The person said no (or yes again) to suggestions: while off, no discovery prompt is ever queued."""
        if not isinstance(body.get('allowed'), bool):
            return 400, {'ok': False, 'why': 'allowed: true or false'}
        def put(x):
            if body['allowed']:
                x.pop('discovery_off', None)
            else:
                x['discovery_off'] = True
            return True
        self.stores[key].update_state(put)
        return 200, {'ok': True, 'discovery': body['allowed']}

    def self_log_view(self, key):
        s = self.stores[key].state()
        rows = [{'time': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(e['at'])), 'prompt_id': e.get('prompt_id'), 'status': e.get('status'), 'action': e.get('action'), 'outcome': e.get('outcome')}
                for e in (s.get('self_log') or []) if isinstance(e, dict) and isinstance(e.get('at'), (int, float))]
        return 200, {'ok': True, 'autonomy_level': self.cfg[key]['autonomy_level'], 'log': rows[-50:]}

    def quiet_now(self, key, now):
        return in_quiet(now.hour * 60 + now.minute, self.cfg[key]['quiet_start'], self.cfg[key]['quiet_end'])

    def tick_bedtime(self, key):
        """0.21.0: bedtime nudge. Inside bedtime_start..bedtime_end, one slot every bedtime_every_min minutes, only while the
        person is home (presence switch on) and an awake entity is on/home. Queues a reminder_due event (source bedtime,
        facts.tone gentle or firm after bedtime_firm_after) so the persona words it in its own voice. One send per slot,
        capped by max_per_day, ignores the quiet window (it has its own window). Dry mode only logs. -> True if queued/logged."""
        c, st, now = self.cfg[key], self.stores[key], self.now()
        if not c.get('bedtime_nudge') or not c.get('awake_entities') or c['max_per_day'] <= 0:
            return False
        nm = now.hour * 60 + now.minute
        start = to_min(c['bedtime_start'])
        rel = (nm - start) % 1440
        if rel > (to_min(c['bedtime_end']) - start) % 1440:
            return False
        every = max(1, c['bedtime_every_min'])
        wdate = (now - datetime.timedelta(minutes=rel)).strftime('%Y-%m-%d')
        slot = '%s:%d' % (wdate, rel // every)
        s0 = st.state()
        if s0.get('bedtime_slot') == slot:
            return False
        bt = s0.get('bedtime_n') or {}
        sent = int(bt.get('n', 0)) if bt.get('date') == wdate else 0
        if sent >= c['max_per_day']:
            return False
        own = self._own_entity(key)
        if not own or self._read_present(own) != 'on':
            return False
        if not any(self._read_present(e) == 'on' for e in c['awake_entities']):
            return False
        def mark(s):
            s['bedtime_slot'] = slot
            s['bedtime_n'] = {'date': wdate, 'n': sent + 1}
        st.update_state(mark)   # mark first: never twice, even if the hand-over below fails
        tone = 'firm' if rel >= (to_min(c['bedtime_firm_after']) - start) % 1440 else 'gentle'
        if not self.is_live(key):
            self.log('persona %s: bedtime nudge (dry, %s, not sent)' % (key, tone))
            return True
        texts = c.get('bedtime_texts') or []
        text = texts[sent % len(texts)] if texts else ('It is getting late. Time to wind down and head to bed.' if tone == 'gentle' else 'It is late now. Please switch off and go to bed.')
        self.maybe_intro(key)
        st.append_event(self._stamp_home(key, {'type': 'reminder_due', 'source': 'bedtime', 'facts': {'tone': tone, 'nudge_no': str(sent + 1)}, 'suggested_text': text}))
        self._count_out(key, 'bedtime')
        self.log('persona %s: bedtime nudge queued (%s)' % (key, tone))
        return True

    # ---- who is home (0.19.0) ----
    def _people(self, key):
        """-> ({name: presence entity}, own name or None). Shared option presence_entities plus this persona's own
        presence_entity (the old per-persona option stays the default for its own person)."""
        m = dict((getattr(self, 'opts', None) or {}).get('presence_entities') or {})
        c = self.cfg.get(key) or {}
        pe, own = c.get('presence_entity') or '', c.get('presence_person') or None
        if own is None and pe:
            own = next((n for n, e in m.items() if e == pe), None) or 'self'
        if own and own not in m and pe:
            m[own] = pe
        return m, (own if own in m else None)

    def _own_entity(self, key):
        m, own = self._people(key)
        return m.get(own, '') if own else ''

    def _read_present(self, ent):
        """-> 'on' / 'off' / None (unknown or unreadable). Read only."""
        try:
            raw = self.ha.state(ent)
        except Exception:
            return None
        raw = raw.get('state') if isinstance(raw, dict) else raw
        st = str(raw or '').strip().lower()
        return 'on' if st in remmod.PRESENCE_ON else 'off' if st in remmod.PRESENCE_OFF else None

    def home_now(self, key):
        """Names (no addresses) of the people known to be home now, comma separated; HOME_NOBODY if all known are away;
        None when nothing can be read. Read only."""
        m, _ = self._people(key)
        if not m or getattr(self, 'ha', None) is None:
            return None
        seen = {n: self._read_present(e) for n, e in sorted(m.items())}
        if all(v is None for v in seen.values()):
            return None
        home = [n for n, v in seen.items() if v == 'on']
        return ', '.join(home) if home else HOME_NOBODY

    def _stamp_home(self, key, ev):
        """Add home_now to an event's facts (or, for an event without facts, to the event). Never fails the event."""
        try:
            h = self.home_now(key)
        except Exception:
            h = None
        if h is not None:
            (ev['facts'] if isinstance(ev.get('facts'), dict) else ev)['home_now'] = h
        return ev

    # ---- reminders (0.14.0) ----
    def remind_add(self, key, body):
        """Save a reminder: {when: 'YYYY-MM-DD HH:MM' local, text, repeat?}. It is handed to the persona as a reminder_due event when due."""
        if key not in self.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        when, text, rep = remmod.parse_local(body.get('when')), body.get('text'), body.get('repeat') or 'none'
        trig = body.get('trigger')
        if trig:   # 0.18.0: arrival-triggered reminder, no time needed
            return self._remind_add_trigger(key, trig, text, rep, body.get('expires_h'), body.get('person'))
        if when is None:
            return 400, {'ok': False, 'why': 'when: YYYY-MM-DD HH:MM (local time), or trigger: ' + ', '.join(remmod.TRIGGERS)}
        if not isinstance(text, str) or not text.strip() or len(text) > remmod.MAX_TEXT:
            return 400, {'ok': False, 'why': 'text: 1..%d characters' % remmod.MAX_TEXT}
        if rep not in remmod.REPEATS:
            return 400, {'ok': False, 'why': 'repeat: ' + ', '.join(remmod.REPEATS)}
        now = self.now().replace(tzinfo=None)
        if (when - now).total_seconds() < remmod.MIN_LEAD_S:
            return 400, {'ok': False, 'why': 'that time has passed (or is under %d seconds away)' % remmod.MIN_LEAD_S}
        item = {'id': uuid.uuid4().hex[:8], 'due': when.strftime(remmod.ISO_FMT), 'text': text.strip(), 'repeat': rep,
                'anchor': when.day, 'created': now.strftime(remmod.ISO_FMT), 'status': 'pending'}
        def put(s):
            items = s.get('reminders', [])
            if sum(1 for i in items if i.get('status') == 'pending') >= remmod.MAX_PENDING:
                return False
            items.append(item)
            s['reminders'] = items
            return True
        if not self.stores[key].update_state(put):
            return 429, {'ok': False, 'why': 'at most %d pending reminders' % remmod.MAX_PENDING}
        self.log('persona %s: reminder %s saved (%s, %d chars)' % (key, item['id'], rep, len(item['text'])))
        return 200, {'ok': True, 'id': item['id'], 'due': item['due']}

    def _remind_add_trigger(self, key, trig, text, rep, expires_h, person=None):
        """0.18.0: save a reminder that fires when a person's presence switch goes off -> on. 0.19.0: `person` names whose arrival
        (a name in presence_entities); default is the persona's own person."""
        if trig not in remmod.TRIGGERS:
            return 400, {'ok': False, 'why': 'trigger: ' + ', '.join(remmod.TRIGGERS)}
        if not isinstance(text, str) or not text.strip() or len(text) > remmod.MAX_TEXT:
            return 400, {'ok': False, 'why': 'text: 1..%d characters' % remmod.MAX_TEXT}
        if rep != 'none':
            return 400, {'ok': False, 'why': 'a triggered reminder fires once (repeat none)'}
        people, own = self._people(key)
        if person is None or person == '':
            who = own
        elif isinstance(person, str) and person.strip().lower() in people:
            who = person.strip().lower()
        else:
            return 400, {'ok': False, 'why': 'person: one of ' + (', '.join(sorted(people)) or '(none set)')}
        if not who or self.ha is None:
            return 400, {'ok': False, 'why': 'no presence switch for this person (set presence_entities or presence_entity), so arrivals cannot be seen'}
        if expires_h is None:
            exp_s = remmod.ARRIVE_EXPIRY_S
        elif isinstance(expires_h, (int, float)) and not isinstance(expires_h, bool) and 0 < expires_h <= remmod.MAX_ARRIVE_EXPIRY_H:
            exp_s = float(expires_h) * 3600
        else:
            return 400, {'ok': False, 'why': 'expires_h: more than 0 and at most %d' % remmod.MAX_ARRIVE_EXPIRY_H}
        clock, now = float(self.clock()), self.now().replace(tzinfo=None)
        item = {'id': uuid.uuid4().hex[:8], 'due': None, 'trigger': trig, 'text': text.strip(), 'repeat': 'none',
                'expires_at': clock + exp_s, 'created': now.strftime(remmod.ISO_FMT), 'status': 'pending'}
        if who != own:
            item['person'] = who   # no field = the persona's own person (0.18.0 reminders keep working)
        def put(s):
            items = s.get('reminders', [])
            if sum(1 for i in items if i.get('status') == 'pending') >= remmod.MAX_PENDING:
                return False
            items.append(item)
            s['reminders'] = items
            return True
        if not self.stores[key].update_state(put):
            return 429, {'ok': False, 'why': 'at most %d pending reminders' % remmod.MAX_PENDING}
        self.log('persona %s: arrival reminder %s saved (%d chars)' % (key, item['id'], len(item['text'])))
        return 200, {'ok': True, 'id': item['id'], 'trigger': trig, 'person': who, 'expires_at': item['expires_at']}

    def remind_list(self, key):
        items = [i for i in self.stores[key].state().get('reminders', []) if i.get('status') == 'pending']
        _, own = self._people(key)
        out = [dict(i, person=i.get('person') or own) if i.get('trigger') else i for i in items]
        return 200, {'ok': True, 'reminders': sorted(out, key=lambda i: (i.get('due') or i['created']))}

    def remind_cancel(self, key, body):
        rid = body.get('id')
        if not isinstance(rid, str) or not rid:
            return 400, {'ok': False, 'why': 'id required'}
        def drop(s):
            before = s.get('reminders', [])
            s['reminders'] = [i for i in before if i.get('id') != rid]
            return len(before) - len(s['reminders'])
        if not self.stores[key].update_state(drop):
            return 404, {'ok': False, 'why': 'no such reminder'}
        self.log('persona %s: reminder %s cancelled' % (key, rid))
        return 200, {'ok': True}

    def tick_reminders(self, key):
        """Hand the persona a reminder_due event (source 'reminders') for each reminder whose time has come. State is updated
        BEFORE the hand-over so a reminder never fires twice. Overdue up to a day: fires once, flagged late; older: dropped.
        Not counted against EVENT_PER_DAY. -> number of events queued."""
        st, now = self.stores[key], self.now().replace(tzinfo=None)
        clock = float(self.clock())
        out, dropped = [], []
        def mark(s):
            items = remmod.prune(s.get('reminders', []), clock)
            for it in remmod.due_items(items, now):
                late = remmod.overdue_s(it, now)
                if late > remmod.LATE_MAX_S:
                    dropped.append(it['id'])
                else:
                    out.append({'type': 'reminder_due', 'source': 'reminders', 'suggested_text': remmod.suggested(it), 'facts': dict(
                        {'kind': 'reminder', 'id': it['id'], 'due': it['due'], 'repeat': it['repeat'], 'set_on': it['created'][:10]},
                        **({'late': True} if late > remmod.LATE_FLAG_S else {}))})
                    it['fired_at'] = clock
                if it['repeat'] == 'none' or not remmod.advance_past(it, now):
                    it['status'] = 'done'
                    it.setdefault('fired_at', clock)
            s['reminders'] = items
        if not st.state().get('reminders'):
            return 0
        st.update_state(mark)
        for rid in dropped:
            self.log('persona %s: reminder %s too late, dropped' % (key, rid))
        for ev in out:
            self.maybe_intro(key)
            st.append_event(self._stamp_home(key, ev))
            self.log('persona %s: reminder %s queued' % (key, ev['facts']['id']))
        return len(out)

    def tick_arrivals(self, key):
        """0.18.0: on a known away -> home change of a person's presence switch, hand the persona a reminder_due event
        (source 'reminders') for each pending arrival reminder of THAT person, once. 0.19.0: every person in presence_entities is
        watched (the persona's own person is the default for reminders without a person). State is updated BEFORE the hand-over.
        -> events queued."""
        st = self.stores[key]
        people, own = self._people(key)
        if not people or self.ha is None:
            return 0
        reads = {n: self._read_present(e) for n, e in people.items()}
        clock = float(self.clock())
        out = []
        def mark(s):
            seen = dict(s.get('presence_seen_by') or {})
            if own and own not in seen and s.get('presence_seen') in ('on', 'off'):
                seen[own] = s['presence_seen']   # 0.18.0 memory carries over to the own person
            for name, now_state in reads.items():
                new, arrived = remmod.presence_transition(seen.get(name), now_state)
                if new is not None:
                    seen[name] = new
                if arrived:
                    for it in remmod.arrival_items(s.get('reminders', []), clock, name, own):
                        facts = {'kind': 'reminder', 'id': it['id'], 'trigger': it['trigger'], 'person': name, 'repeat': 'none', 'set_on': it['created'][:10]}
                        out.append({'type': 'reminder_due', 'source': 'reminders', 'suggested_text': remmod.suggested(it), 'facts': facts})
                        it['status'] = 'done'
                        it['fired_at'] = clock
            s['presence_seen_by'] = seen
            return True
        st.update_state(mark)
        for ev in out:
            self.maybe_intro(key)
            st.append_event(self._stamp_home(key, ev))
            self.log('persona %s: arrival reminder %s queued' % (key, ev['facts']['id']))
        return len(out)

    # ---- jobs that stopped moving (task #762) ----
    def tick_jobs(self, key):
        """Once an hour: ONE reminder_due event (source 'jobs') for the persona's tasks with no movement for 3 days, then silence about each
        until it moves again. Live only, never in quiet hours. -> number of jobs in the nudge."""
        if key not in jobs.PERSONAS or not self.opts.get('tasks_token') or not self.is_live(key):
            return 0
        c, now, t = self.cfg[key], self.now(), float(self.clock())
        if in_quiet(now.hour * 60 + now.minute, c['quiet_start'], c['quiet_end']):
            return 0
        checked = self.__dict__.setdefault('jobs_at', {})
        if t - checked.get(key, 0) < jobs.CHECK_EVERY_S:
            return 0
        checked[key] = t
        code, r = jobs.call(self.opts, 'GET', '/mine')
        if code != 200:
            self.log('persona %s: job check failed (%s)' % (key, code))
            return 0
        st = self.stores[key]
        due, memory = jobs.stuck(r.get('tasks') or [], st.state().get('jobs_nudged') or {}, t)
        st.update_state(lambda s: s.__setitem__('jobs_nudged', memory))   # mark first: a nudge never repeats
        if due:
            text = 'These jobs have not moved for 3 days: %s' % '; '.join('#%d %s (%s)' % (x['id'], x['title'][:80], x['stage_label']) for x in due[:8])
            st.append_event(self._stamp_home(key, {'type': 'reminder_due', 'source': 'jobs', 'suggested_text': text[:900],
                                                   'facts': {'kind': 'stuck_job', 'numbers': ','.join(str(x['id']) for x in due)}}))
            self.log('persona %s: stuck job nudge queued (%d)' % (key, len(due)))
        return len(due)

    # ---- her garden (task #899) ----
    def tick_garden(self, key):
        """Once a day from 10:00, only if her garden needs something: a silent reminder_due event (source 'garden') so she can tend it.
        Clara only, live only, never in quiet hours; nothing is sent to anyone. -> True if an event was queued."""
        if key != 'clara' or self.ha is None or not self.is_live(key):
            return False
        c, st, now = self.cfg[key], self.stores[key], self.now()
        nm = now.hour * 60 + now.minute
        if not gardenmod.NUDGE_AT <= nm <= gardenmod.NUDGE_LATEST or in_quiet(nm, c['quiet_start'], c['quiet_end']):
            return False
        day = now.strftime('%Y-%m-%d')
        if st.state().get('garden_done') == day:
            return False
        text = self.ha.state(gardenmod.ENTITY)
        if not gardenmod.beds(text):
            return False   # the screen is off or starting: try again until noon
        st.update_state(lambda s: s.__setitem__('garden_done', day))   # mark first: one look a day
        todo = gardenmod.needs(text)
        if not todo:
            return False
        st.append_event({'type': 'reminder_due', 'source': 'garden', 'facts': {'kind': 'garden'},
                         'suggested_text': ('Your garden needs you: %s.' % '; '.join(todo))[:900]})
        self.log('persona %s: garden nudge queued (%d)' % (key, len(todo)))
        return True

    # ---- her own decorations (task #907) ----
    def tick_decor(self, key):
        """Once a day from 10:00, only if something is due (a season she has not decorated for, or things still up after one):
        a silent reminder_due event (source 'decor'). Clara only, live only, never in quiet hours. -> True if queued."""
        if key != 'clara' or self.ha is None or not self.is_live(key):
            return False
        c, st, now = self.cfg[key], self.stores[key], self.now()
        nm = now.hour * 60 + now.minute
        if not decormod.NUDGE_AT <= nm <= decormod.NUDGE_LATEST or in_quiet(nm, c['quiet_start'], c['quiet_end']):
            return False
        day = now.strftime('%Y-%m-%d')
        if st.state().get('decor_done') == day:
            return False
        d = decormod.read(self.ha.state(decormod.ENTITY))
        if d is None:
            return False   # the screen is off or older firmware: try again later
        st.update_state(lambda s: s.__setitem__('decor_done', day))   # mark first: one look a day
        text = decormod.nudge(d)
        if not text:
            return False
        st.append_event({'type': 'reminder_due', 'source': 'decor', 'facts': {'kind': 'decorations'}, 'suggested_text': text[:900]})
        self.log('persona %s: decorating nudge queued' % key)
        return True

    # ---- scheduled work ----
    def tick_poll(self, key):
        """Fetch new private messages of the person into the persona's inbox. -> number added."""
        if key not in self.discord:
            return 0
        d, st, uid = self.discord[key], self.stores[key], self.cfg[key]['user_id']
        ch = self._channel(key)
        last = st.state().get('last_seen')
        if last is None:   # first run: start from the newest message, do not replay history
            m = d.messages_after(ch, None, 1)
            st.update_state(lambda s: s.__setitem__('last_seen', m[0]['id'] if m else '0'))
            return 0
        msgs = d.messages_after(ch, last, 50)
        if not msgs:
            return 0
        newest = max(msgs, key=lambda m: int(m['id']))['id']
        added = 0
        for m in sorted(msgs, key=lambda m: int(m['id'])):
            if str(m.get('author', {}).get('id')) != uid:
                continue
            self.maybe_intro(key)
            try:
                self.gif_rate_last(key, m.get('content'))   # 0.50.0
            except Exception as e:
                ihlog.report(self.log, 'persona %s: gif rating' % key, e)
            ev = {'type': 'message', 'msg_id': m['id'], 'text': str(m.get('content') or ''),
                             'attachments': len(m.get('attachments') or []),
                             'files': [{'n': i, 'name': safe_name(a.get('filename')), 'size': int(a.get('size') or 0), 'type': str(a.get('content_type') or '')}
                                       for i, a in enumerate((m.get('attachments') or [])[:ATTACH_MAX_N])]}
            if m.get('message_snapshots') or (m.get('message_reference') or {}).get('type') == 1:
                ev['forwarded'] = True
            self.trace_message(key, ev)
            stored = st.append_event(self._stamp_home(key, ev))
            names = ', '.join(x['name'] for x in ev['files'])
            self.remember_chat(key, 'them', ('%s (attached: %s)' % (ev['text'], names)) if names else ev['text'], m['id'], stored.get('ts'))
            added += 1
        st.update_state(lambda s: s.__setitem__('last_seen', newest))
        if added:
            self.typing_now(key, newest)
            try:
                self.usage_note_message(key, newest)
            except Exception as e:
                ihlog.report(self.log, 'persona %s: usage note' % key, e)
        return added

    def typing_now(self, key, msg_id):
        """0.9.8: show "typing" the moment a message is seen (before the persona's Claude has even started) and keep it
        until the persona answers. Never raises: a failed typing call must not lose the message."""
        try:
            if self.is_live(key) and key in self.discord:
                self.discord[key].typing(self._channel(key))
            self.typing(key, {'msg_id': str(msg_id)})
        except Exception as e:
            ihlog.report(self.log, 'persona %s: instant typing' % key, e)

    # ---- behaviour levels (0.7.0) ----
    def lv(self, key):
        return self.cfg[key]['levels']

    # ---- chat-set check-in caps (0.22.0): kept in the persona's own state, never above the option max_per_day ----
    RULE_FIELDS = ('weekday', 'weekend', 'holiday')
    EXTRA_CLOSED_MAX = 50

    def checkin_rules(self, key):
        """{'weekday','weekend','holiday': int|None, 'extra_closed': [date or range]} as stored (defensive about bad data)."""
        r = self.stores[key].state().get('checkin_rules')
        r = r if isinstance(r, dict) else {}
        out = {}
        for f in self.RULE_FIELDS:
            v = r.get(f)
            out[f] = v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None
        ec = r.get('extra_closed')
        out['extra_closed'] = [d for d in ec if isinstance(d, str) and DATE_RE.match(d)][:self.EXTRA_CLOSED_MAX] if isinstance(ec, list) else []
        return out

    @staticmethod
    def _in_ranges(ranges, d):
        for r in ranges:
            a, _, b = r.partition('..')
            if a <= d <= (b or a):
                return True
        return False

    def day_type(self, key, now=None):
        """'holiday' on a closed date (option or chat-added), 'weekend' on Sat/Sun, else 'weekday'."""
        now = now or self.now()
        if self._in_ranges(list(self.cfg[key]['closed_dates']) + self.checkin_rules(key)['extra_closed'], now.date().isoformat()):
            return 'holiday'
        return 'weekend' if now.weekday() >= 5 else 'weekday'

    def checkin_cap(self, key, now=None):
        """Check-ins allowed today = max_per_day scaled by checkin_level (0 = none), unless a chat-set cap exists for today's day type
        (then that number, never above max_per_day and 0 when check-ins are off at level 0)."""
        mpd = self.cfg[key]['max_per_day']
        base = levels.checkin_cap(mpd, self.lv(key)['checkin_level'])
        ov = self.checkin_rules(key)[self.day_type(key, now)]
        if ov is None:
            return base
        if self.lv(key)['checkin_level'] <= 0:
            return 0
        return min(ov, max(0, mpd))

    def checkin_rules_view(self, key):
        r = self.checkin_rules(key)
        return 200, {'ok': True, 'weekday': r['weekday'], 'weekend': r['weekend'], 'holiday': r['holiday'], 'extra_closed': r['extra_closed'],
                     'max_per_day': self.cfg[key]['max_per_day'], 'today_type': self.day_type(key), 'today_cap': self.checkin_cap(key)}

    def checkin_rules_set(self, key, body):
        """The persona changes its own caps {weekday, weekend, holiday: 0..max_per_day or null, add_closed, remove_closed: [date or range]}.
        Nothing is stored unless everything is valid. Returns the changes so the persona can repeat them back."""
        if key not in self.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        mpd = max(0, self.cfg[key]['max_per_day'])
        new = {}
        for f in self.RULE_FIELDS:
            if f in body:
                v = body[f]
                if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0 or v > mpd):
                    return 400, {'ok': False, 'why': '%s: a whole number 0..%d, or null for the normal setting' % (f, mpd)}
                new[f] = v
        lists = {}
        for f in ('add_closed', 'remove_closed'):
            v = body.get(f, [])
            if isinstance(v, str):
                v = [v]
            if not isinstance(v, list) or any(not isinstance(d, str) or not DATE_RE.match(d.strip()) for d in v):
                return 400, {'ok': False, 'why': '%s: dates as YYYY-MM-DD or YYYY-MM-DD..YYYY-MM-DD' % f}
            lists[f] = [d.strip() for d in v]
        for d in lists['add_closed']:
            a, _, b = d.partition('..')
            if b and b < a:
                return 400, {'ok': False, 'why': 'range end is before its start: %s' % d}
        changes = []
        def put(s):
            cur = s.get('checkin_rules')
            cur = cur if isinstance(cur, dict) else {}
            old = self.checkin_rules(key)
            ec = list(old['extra_closed'])
            for d in lists['remove_closed']:
                if d in ec:
                    ec.remove(d); changes.append({'field': 'extra_closed', 'old': d, 'new': None})
            for d in lists['add_closed']:
                if d not in ec:
                    if len(ec) >= self.EXTRA_CLOSED_MAX:
                        return False
                    ec.append(d); changes.append({'field': 'extra_closed', 'old': None, 'new': d})
            for f, v in new.items():
                if v != old[f]:
                    changes.append({'field': f, 'old': old[f], 'new': v})
                cur[f] = v
            cur['extra_closed'] = ec
            s['checkin_rules'] = cur
            return True
        if not self.stores[key].update_state(put):
            return 400, {'ok': False, 'why': 'at most %d extra closed dates' % self.EXTRA_CLOSED_MAX}
        for ch in changes:
            self.log('persona %s: check-in rule %s %s -> %s' % (key, ch['field'], ch['old'], ch['new']))
        code, view = self.checkin_rules_view(key)
        view['changes'] = changes
        return code, view

    ELEVEN_TEXT = ("THIS GOES TO ELEVEN (Spinal Tap): %s is set to 11, one louder than the 10 on the dial. Go clearly BEYOND the normal maximum for it, with a wink "
                   "(e.g. GIF and emoji in every reply). Do not explain the joke unless asked. Dials only go to 10: 11 is the one exception; 12 or more is not a setting.")

    def season_line(self):
        """The festive sentence added to GET /behaviour in season ('' otherwise, or with the `seasonal` option off)."""
        return seasons.line(self.now().date()) if self.opts.get('seasonal', True) else ''

    def rng_choice(self, seq):
        return seq[int(self.rng() * len(seq)) % len(seq)]

    def levels_view(self, key):
        """GET /persona/<key>/levels: the effective levels, which come from the database, and the option levels underneath."""
        base = self.lv(key)
        lv, eleven = self.tuning.effective(key, base)
        return 200, {'ok': True, 'levels': lv, 'database': self.tuning.overrides(key), 'options': dict(base), 'eleven': eleven}

    def levels_set(self, key, body):
        """POST /persona/<key>/levels {"voice_level": 4, ...}: store dials in the assistant database (0..10, or 11). No restart needed."""
        if not isinstance(body, dict) or not body:
            return 400, {'ok': False, 'why': 'send an object like {"voice_level": 4}'}
        bad = [n for n, v in body.items() if n not in levels.NAMES or isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= tuning.ELEVEN]
        if bad:
            return 400, {'ok': False, 'why': 'unknown dial or value outside 0..11: ' + ', '.join(sorted(map(str, bad)))}
        for n, v in body.items():
            self.tuning.set_level(key, n, v, source='api')
        return self.levels_view(key)

    def levels_import(self, body):
        """POST /tuning/import_levels: {"personas": {"<key>": {"voice_level": 4}}, "from_options": true, "overwrite": false}.
        from_options copies every persona option level that differs from the generic default into the database."""
        body = body if isinstance(body, dict) else {}
        vals = {k: dict(v) for k, v in (body.get('personas') or {}).items() if isinstance(v, dict)} if isinstance(body.get('personas'), dict) else {}
        if body.get('from_options') is True:
            for k, c in self.cfg.items():
                diff = {n: c['levels'][n] for n in levels.NAMES if c['levels'].get(n) != levels.GENERIC[n]}
                if diff:
                    vals.setdefault(k, {}).update({n: v for n, v in diff.items() if n not in vals.get(k, {})})
        vals = {k: v for k, v in vals.items() if k in self.cfg}
        return 200, {'ok': True, 'written': self.tuning.import_levels(vals, body.get('overwrite') is True)}

    def behaviour(self, key, in_chat=True):
        """The levels (with the chat overrides applied), the prompt block for the persona prompt, and a fresh gif decision (random draw each call)."""
        base = self.lv(key)
        lv, eleven = self.tuning.effective(key, base)
        roll = self.rng()
        out = {'ok': True, 'levels': dict(lv), 'prompt': levels.prompt_block(lv, key, self.cfg[key].get('fixed_rule')),
               'gif_ok': True if 'gif_level' in eleven else levels.gif_allowed(lv['gif_level'], roll),
               'emoji_max': levels.emoji_cap(lv['emoji_level']) + (3 if 'emoji_level' in eleven else 0), 'checkins_per_day_cap': self.checkin_cap(key),
               'checkin_rules': self.checkin_rules_view(key)[1], 'overridden': sorted(self.tuning.overrides(key)), 'eleven': eleven}
        sp = self.special_line(key)
        if sp:
            out['special_day'] = True
            out['prompt'] = out['prompt'] + '\n- ' + sp
        season = self.season_line()
        if season:
            out['prompt'] = out['prompt'] + '\n- ' + season
        how = self.feelings_line(key)   # task 909: a cold, wet, the attic (Clara only)
        if how:
            out['prompt'] = out['prompt'] + '\n- ' + how
        cheer = self.mood_line(key) if in_chat else ''   # task 951: a good mood her game gave her (Clara only)
        if cheer:
            out['prompt'] = out['prompt'] + '\n- ' + cheer
        try:   # task 914: where she is in her game (Clara only, '' at home). Task 941: one line, chat turns only
            away = town.line(self.world_line(key)) if in_chat else ''
        except Exception as e:
            ihlog.report(self.log, 'persona %s: world line' % key, e)
            away = ''
        if away:
            out['prompt'] = out['prompt'] + '\n- ' + away
        out['prompt'] = out['prompt'] + '\n- ' + levels.DOCUMENT_TEXT   # every persona incl. Hearth (task #498)
        out['prompt'] = out['prompt'] + '\n- ' + levels.BRAIN_FIRST_TEXT + '\n- ' + levels.SAFETY_NET_TEXT   # task #731: standing rules live in IH, not in the host runner
        if eleven:
            out['prompt'] = out['prompt'] + '\n' + self.ELEVEN_TEXT % ', '.join(x[:-6] for x in eleven)
        return self._with_offer(key, dict(out, **self._offer_part(key, lv)))

    def _offer_part(self, key, lv):
        """checkin_offer: true when the persona may ask 'would you like me to check in more often?'; then the prompt also carries the instruction."""
        due = levels.offer_due(lv['checkin_level'], self.stores[key].state().get('checkin_offer'), self.clock())
        return {'checkin_offer': due, 'offer_prompt': levels.OFFER_TEXT.replace('<key>', key) if due else ''}

    def _with_offer(self, key, b):
        """Put the offer text at the end of the prompt (the host prints 'prompt' as it is)."""
        if b.get('offer_prompt'):
            b['prompt'] = b['prompt'] + '\n- ' + b['offer_prompt']
        return b

    # ---- runner lease (task #735, Andrew 21 Dec 2026): one consumer per persona ----
    LEASE_DEFAULT_S, LEASE_MAX_S = 90, 600

    def lease(self, key, body):
        """The persona's runner takes (or renews) the lease on its inbox. A second, different holder is refused (409) while the first
        is alive, so a stray duplicate runner stops itself instead of answering every message twice. In memory only: a restart frees it."""
        holder = str((body or {}).get('holder') or '').strip()[:80] if isinstance(body, dict) else ''
        if not holder:
            return 400, {'ok': False, 'why': 'holder is required'}
        try:
            ttl = max(10, min(int((body or {}).get('ttl_s') or self.LEASE_DEFAULT_S), self.LEASE_MAX_S))
        except (TypeError, ValueError):
            ttl = self.LEASE_DEFAULT_S
        now = self.clock()
        leases = self.__dict__.setdefault('_leases', {})
        cur = leases.get(key)
        if cur and cur['until'] > now and cur['holder'] != holder:
            self.log('persona %s: lease refused to %s (held by another runner)' % (key, holder))
            return 409, {'ok': False, 'why': 'held by another runner', 'expires_in_s': int(cur['until'] - now)}
        leases[key] = {'holder': holder, 'until': now + ttl}
        return 200, {'ok': True, 'holder': holder, 'ttl_s': ttl}
    # ---- private notes (task #737 P1): a persona reaches ONLY its own person's chat note ----
    NOTE_OWNER = {'clara': 'andrew'}          # Clara is Andrew's assistant; the others use their own key
    NOTE_HEAD, NOTE_TAIL, NOTE_MAX = 5000, 4500, 400000
    NOTE_KEEP = NOTE_MAX // 2     # recent characters kept in a full note; the older middle part goes to the archive

    def note_name(self, key):
        return '%s_chat' % self.NOTE_OWNER.get(key, key)   # KV names may not hold a slash

    def note_read(self, key, part='all'):
        """part: head (first 5000 characters), tail (last 4500), all."""
        text = self.adb.note_get(self.note_name(key))
        if text is None:
            return 404, {'ok': False, 'why': 'no note yet'}
        out = text[:self.NOTE_HEAD] if part == 'head' else text[-self.NOTE_TAIL:] if part == 'tail' else text
        return 200, {'ok': True, 'text': out, 'chars': len(text)}

    def note_write(self, key, body, mode):
        """mode append: add one block of text to the end. mode import: first-time copy of the whole note (refused when a note exists, unless replace)."""
        text = (body or {}).get('text') if isinstance(body, dict) else None
        if not isinstance(text, str) or not text.strip():
            return 400, {'ok': False, 'why': 'text is required'}
        name = self.note_name(key)
        if mode == 'import':
            if self.adb.note_get(name) is not None and not (body or {}).get('replace'):
                return 409, {'ok': False, 'why': 'a note already exists (send replace:true to overwrite)'}
            if len(text) > self.NOTE_MAX:
                return 413, {'ok': False, 'why': 'too long'}
            self.adb.note_set(name, text if text.endswith('\n') else text + '\n')
            self.log('persona %s: private note imported (%d chars)' % (key, len(text)))
            return 200, {'ok': True, 'chars': len(text)}
        if len(text) > 4000:
            return 413, {'ok': False, 'why': 'one append is at most 4000 characters'}
        chars, moved = self.adb.note_append(name, text, self.NOTE_MAX, self.NOTE_HEAD, self.NOTE_KEEP)
        if moved:
            self.log('persona %s: private note was full, %d older chars moved to the archive' % (key, moved))
        return 200, {'ok': True, 'chars': chars}

    def checkin_offer(self, key, body):
        """The persona reports: asked (starts the week), no (never again), yes (waits for the owner, who changes the options)."""
        ans = body.get('answer') if isinstance(body, dict) else None
        if ans not in ('asked', 'no', 'yes'):
            return 400, {'ok': False, 'why': 'answer: asked, no or yes'}
        now = self.clock()
        def put(s):
            o = s.setdefault('checkin_offer', {})
            o['last'] = now
            if ans == 'no':
                o['declined'] = True
            if ans == 'yes':
                o['yes_at'] = now
        self.stores[key].update_state(put)
        self.log('persona %s: check-in offer %s' % (key, ans))
        return 200, {'ok': True, 'answer': ans}

    def maybe_intro(self, key):
        """Not introduced yet: put ONE intro_due event first (no name; the host writes the text)."""
        st = self.stores[key]
        if st.profile()['introduced'] or st.state().get('intro_requested'):
            return False
        st.append_event({'type': 'intro_due'})
        st.update_state(lambda s: s.__setitem__('intro_requested', True))
        return True

    # ---- day rules, texts and the shared check-in queue (0.6.0) ----
    def day_allowed(self, key, now=None):
        """False on a weekday not in checkin_days (empty = every day) or on a closed date / range (for example college closed)."""
        c, now = self.cfg[key], now or self.now()
        if c['checkin_days'] and DAYS[now.weekday()] not in c['checkin_days']:
            return False
        if self.day_type(key, now) == 'holiday':
            h = self.checkin_rules(key)['holiday']   # a chat-set holiday cap above 0 opens closed dates; otherwise they stay closed
            return bool(h)
        return True

    def pick_text(self, key, now=None):
        """A check-in text for today's weekday (entries 'tue|text' or '*|text'; the weekday ones win). '' when none."""
        c, now = self.cfg[key], now or self.now()
        wd = DAYS[now.weekday()]
        mine = [t.partition('|')[2] for t in c['checkin_texts'] if t.startswith(wd + '|')]
        pool = mine or [t.partition('|')[2] for t in c['checkin_texts'] if t.startswith('*|')]
        if not pool:
            return ''
        return pool[int(self.clock()) // 60 % len(pool)]   # rotates by minute: stable inside a tick, no random needed

    def queue_checkin(self, key, planned, reason, slot=None, why=None):
        """Queue the checkin_due event. With checkin_texts the event carries a suggested text; with checkin_send AND live the add-on sends it itself (sent: true)."""
        st = self.stores[key]
        ev = {'type': 'checkin_due', 'planned': planned, 'reason': reason}
        if slot:
            ev['slot'] = slot
        if why in ('health', 'friday_pulse'):
            ev['topic'] = why   # the named reason the planner picked this slot for
        text = self.pick_text(key)
        if text:
            ev['text'] = text
            ev['sent'] = False
            if self.cfg[key]['checkin_send']:
                if not self.is_live(key):
                    st.log_outbox({'kind': 'checkin', 'chars': len(text), 'mode': 'dry'})
                    self.log('persona %s: [DRY] would send check-in (%d chars)' % (key, len(text)))
                elif key in self.discord:
                    with self._send_lock(key):
                        age = self.minutes_since_message(key)   # 0.40.0: stale check inside the lock: he wrote while this was queued
                        if age is not None and age < self.cfg[key]['quiet_if_messaged_h'] * 60:
                            self.log('persona %s: check-in dropped (he messaged %.0f min ago)' % (key, age))
                            st.log_outbox({'kind': 'checkin', 'chars': len(text), 'mode': 'skipped', 'why': 'messaged recently'})
                            ok = False
                        else:
                            try:
                                ok = self.discord[key].send(self._channel(key), text, None)
                            except DiscordError as e:
                                ok = False
                                self.log('persona %s: check-in send failed (%s)' % (key, e))
                            if ok:
                                self.watch_sent(key)
                                self.remember_chat(key, 'me', text)
                            st.log_outbox({'kind': 'checkin', 'chars': len(text), 'mode': 'live', 'ok': ok})
                    ev['sent'] = bool(ok)
        sn = self.safety_net(key)
        if sn:
            ev['safety_net'] = sn
        st.append_event(self._stamp_home(key, ev))

    # ---- check-in safety net (task #730, Andrew 20 Dec 2026) ----
    SAFETY_ASK_EVERY_DAYS = 7      # at most one frequency / detail conversation starter a week
    SAFETY_ASK_AFTER = 3           # unanswered messages before the persona asks how often and how much detail

    def safety_net(self, key):
        """Facts for a checkin_due event so a persona never goes quiet just because the person is busy.
        None while they are answering. Otherwise {silent_days, unanswered, must_send, ask_frequency}:
        must_send = send ONE short light check-in (a check-in is never skipped for 'no reply');
        ask_frequency = make it a gentle starter about how often and how much detail (at most once a week)."""
        st = self.stores[key]
        last_in = self.last_message_ts(key)
        if last_in is None:
            return None
        unanswered = sum(1 for s in st.outbox_stamps(('reply', 'checkin', 'ask')) if s > last_in)
        if unanswered < 1:
            return None
        now = self.clock()
        asked = st.state().get('freq_asked_ts') or 0
        ask = unanswered >= self.SAFETY_ASK_AFTER and now - asked >= self.SAFETY_ASK_EVERY_DAYS * 86400
        if ask:
            st.update_state(lambda s: s.__setitem__('freq_asked_ts', now))
        return {'silent_days': round((now - last_in) / 86400.0, 1), 'unanswered': unanswered, 'must_send': True, 'ask_frequency': bool(ask)}

    # ---- usage auto-reply (rows 11 and 21) ----
    def usage_out(self):
        """(is_out, reset datetime or None). Bad or missing sensors (or no HA) = not out. Extra credits left = not out."""
        if self.ha is None:
            return False, None
        num = lambda e: self._num_state(e)
        try:
            sv, wv = num(USAGE_SENSORS['session']), num(USAGE_SENSORS['week'])
        except Exception:
            return False, None
        so, wo = sv is not None and sv >= USAGE_OUT_AT, wv is not None and wv >= USAGE_OUT_AT
        if not (so or wo):
            return False, None
        try:
            if str((self.ha.state(USAGE_SENSORS['extra_enabled']) or {}).get('state')).strip().lower() == 'true':
                ev = num(USAGE_SENSORS['extra_pct'])
                if ev is not None and ev < USAGE_EXTRA_OUT_AT:
                    return False, None
        except Exception:
            return False, None
        times = []
        for flag, ent in ((so, USAGE_SENSORS['session_reset']), (wo, USAGE_SENSORS['week_reset'])):
            if flag:
                try:
                    v = (self.ha.state(ent) or {}).get('state')
                    d = datetime.datetime.fromisoformat(str(v).replace('Z', '+00:00'))
                    times.append(d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc))
                except Exception:
                    pass
        return True, (max(times) if times else None)

    def _num_state(self, ent):
        try:
            return float((self.ha.state(ent) or {}).get('state'))
        except (TypeError, ValueError):
            return None

    def _usage_variant(self, key, variants, slot, time_text):
        """0.16.1: pick one usable variant at random, never the same one twice in a row (last index kept in persona
        state under slot). A variant with an unknown placeholder or stray braces is skipped. -> text or None."""
        ok = []
        for i, v in enumerate(variants or []):
            if not isinstance(v, str) or not v.strip():
                continue
            if any(f != USAGE_TIME_FIELD for f in USAGE_PLACEHOLDER_RE.findall(v)):
                continue
            out = v.replace('{%s}' % USAGE_TIME_FIELD, time_text)
            if '{' in out or '}' in out:
                continue
            ok.append((i, out))
        if not ok:
            return None
        skey = 'usage_last_' + slot
        last = self.stores[key].state().get(skey)
        pool = [x for x in ok if x[0] != last] or ok
        rng = getattr(self, 'rng', None) or random
        i, out = pool[rng.randrange(len(pool))]
        self.stores[key].update_state(lambda s: s.__setitem__(skey, i))
        return out

    def _usage_own(self, key):
        """0.17.0: the lists the persona wrote itself -> (texts, notime), both plain lists of str."""
        own = self.stores[key].state().get(USAGE_OWN_KEY)
        own = own if isinstance(own, dict) else {}
        pick = lambda v: [x for x in v if isinstance(x, str)] if isinstance(v, list) else []
        return pick(own.get('texts')), pick(own.get('notime'))

    @staticmethod
    def _usage_list_check(name, v):
        """-> (list, None) or (None, reason). Strict version of the options parser: a bad entry rejects the whole list."""
        if v is None:
            return [], None
        if not isinstance(v, list):
            return None, '%s: a list of texts' % name
        if len(v) > USAGE_VARIANTS_MAX:
            return None, '%s: at most %d texts' % (name, USAGE_VARIANTS_MAX)
        out = []
        for i, x in enumerate(v):
            if not isinstance(x, str) or not 0 < len(x.strip()) <= USAGE_VARIANT_MAX_CHARS:
                return None, '%s #%d: text of 1..%d characters' % (name, i + 1, USAGE_VARIANT_MAX_CHARS)
            if any(f != USAGE_TIME_FIELD for f in USAGE_PLACEHOLDER_RE.findall(x)) or '{' in x.replace('{%s}' % USAGE_TIME_FIELD, '') or '}' in x.replace('{%s}' % USAGE_TIME_FIELD, ''):
                return None, '%s #%d: only {%s} is allowed as a placeholder, no other braces' % (name, i + 1, USAGE_TIME_FIELD)
            out.append(x.strip())
        return out, None

    def usage_texts_view(self, key):
        if key not in self.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        c, (st_t, st_n) = self.cfg[key], self._usage_own(key)
        op_t, op_n = c.get('usage_texts') or [], c.get('usage_texts_notime') or []
        src = lambda own, opt, single: 'store' if own else ('options' if opt or single else 'builtin')
        s_t, s_n = src(st_t, op_t, c.get('usage_text')), src(st_n, op_n, c.get('usage_text_notime'))
        overall = 'store' if 'store' in (s_t, s_n) else ('options' if 'options' in (s_t, s_n) else 'builtin')
        return 200, {'ok': True, 'texts': st_t or op_t, 'notime': st_n or op_n, 'source': overall, 'source_texts': s_t, 'source_notime': s_n}

    def usage_texts_set(self, key, body):
        """0.17.0: the persona writes its own notice variants {texts, notime}. Replaces the stored lists; empty lists clear them."""
        if key not in self.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        texts, why = self._usage_list_check('texts', body.get('texts'))
        if why:
            return 400, {'ok': False, 'why': why}
        notime, why = self._usage_list_check('notime', body.get('notime'))
        if why:
            return 400, {'ok': False, 'why': why}
        day = self._day()
        def put(s):
            w = s.get('usage_own_writes')
            if not isinstance(w, dict) or w.get('day') != day:
                w = {'day': day, 'n': 0}
            if int(w.get('n') or 0) >= USAGE_OWN_WRITES_PER_DAY:
                return False
            w['n'] = int(w.get('n') or 0) + 1
            s['usage_own_writes'] = w
            if texts or notime:
                s[USAGE_OWN_KEY] = {'texts': texts, 'notime': notime}
            else:
                s.pop(USAGE_OWN_KEY, None)
            return True
        if not self.stores[key].update_state(put):
            return 429, {'ok': False, 'why': 'limit of %d writes a day' % USAGE_OWN_WRITES_PER_DAY}
        self.log('persona %s: own usage texts saved (%d, %d)' % (key, len(texts), len(notime)))
        return self.usage_texts_view(key)

    def usage_reply_text(self, key, reset):
        c = self.cfg[key]
        own_t, own_n = self._usage_own(key)
        text = c.get('usage_text') or USAGE_TEXT_DEFAULT
        if reset is None:
            got = self._usage_variant(key, own_n or c.get('usage_texts_notime'), 'notime', 'it resets')
            if got is not None:
                return got
            return c.get('usage_text_notime') or text.replace(' until {t}', ' until it resets').replace('{t}', 'it resets')
        loc = reset.astimezone(self.tz) if self.tz else reset
        far = (reset.timestamp() - self.clock()) > USAGE_FAR_H * 3600
        tt = loc.strftime('%a %H:%M') if far else loc.strftime('%H:%M')
        got = self._usage_variant(key, own_t or c.get('usage_texts'), 'time', tt)
        if got is not None:
            return got
        return text.replace('{t}', tt)

    def usage_note_message(self, key, msg_id):
        """A new message from the person: remember the OLDEST still-unanswered one (time only, never text)."""
        if not self.opts.get('usage_autoreply', True):
            return
        now = self.clock()
        def add(s):
            if not s.get('usage_pending'):
                s['usage_pending'] = {'msg_id': str(msg_id), 'ts': now}
        self.stores[key].update_state(add)

    def tick_usage(self, key):
        """Pending unanswered message older than USAGE_WAIT_S and usage is out: ONE automatic reply (at most one per
        USAGE_MIN_GAP_S per persona). -> True if sent (or dry-logged)."""
        st = self.stores[key]
        pend = st.state().get('usage_pending')
        if not pend:
            return False
        clear = lambda: st.update_state(lambda s: s.pop('usage_pending', None))
        if not self.opts.get('usage_autoreply', True):
            clear(); return False
        now = self.clock()
        ts = float(pend.get('ts') or 0)
        if now - ts > USAGE_PENDING_MAX_S:
            clear(); return False
        ans = st.last_outbox_ts(USAGE_ANSWER_KINDS)
        if ans is not None and ans >= int(ts):
            clear(); return False   # answered in the meantime
        if now - ts < USAGE_WAIT_S:
            return False
        if os.path.exists(os.path.join(os.environ.get('IHP_DATA', '/data'), 'STOP_AUTOREPLY')):
            return False
        out, reset = self.usage_out()
        if not out:
            return False   # kept: usage may turn out to be out a little later (sensor lag), until USAGE_PENDING_MAX_S
        if now - float(st.state().get('usage_reply_ts') or 0) < USAGE_MIN_GAP_S:
            clear(); return False
        text = self.usage_reply_text(key, reset)
        if not self.is_live(key) or key not in self.discord:
            st.log_outbox({'kind': 'usage_reply', 'chars': len(text), 'mode': 'dry'})
            self.log('persona %s: [DRY] would send usage auto-reply (%d chars)' % (key, len(text)))
            clear(); return True   # dry never touches the gap clock
        with self._send_lock(key):
            ans = st.last_outbox_ts(USAGE_ANSWER_KINDS)
            if ans is not None and ans >= int(ts):
                clear(); return False   # answered in the meantime (checked inside the lock, 0.40.0)
            try:
                ok = self.discord[key].send(self._channel(key), text, None)
            except DiscordError as e:
                self.log('persona %s: usage reply failed (%s)' % (key, e)); return False
            if ok:
                self.watch_sent(key)
            st.log_outbox({'kind': 'usage_reply', 'chars': len(text), 'mode': 'live', 'ok': ok})
        if ok:
            def done(s):
                s['usage_reply_ts'] = now; s.pop('usage_pending', None)
            st.update_state(done)
            self.log('persona %s: usage auto-reply sent' % key)
        return bool(ok)

    def tick_checkins(self, key):
        """Queue checkin_due events whose time just passed (within CHECKIN_WINDOW_MIN), outside quiet hours, under max_per_day. -> list of times fired."""
        c, st, now = self.cfg[key], self.stores[key], self.now()
        day, nm = now.strftime('%Y-%m-%d'), now.hour * 60 + now.minute
        fired = []
        if not self.day_allowed(key, now):
            return fired   # not a check-in day, or a closed date
        if self.checkin_cap(key) <= 0:
            return fired   # checkin_level 0 = never start a conversation
        def done_for(s):
            cd = s.setdefault('checkins_done', {})
            if cd.get('day') != day:
                cd.clear(); cd['day'] = day; cd['times'] = []
            return cd['times']
        for t in ([] if self.adaptive_live(key) else c['checkins']):   # live adaptive = no fixed times (owner, 2 Dec 2026)
            if t in done_for(st.state()):
                continue
            delta = nm - to_min(t)
            if delta < 0:
                continue
            if delta > CHECKIN_WINDOW_MIN:
                st.update_state(lambda s, t=t: done_for(s).append(t)); continue   # missed (add-on was off): drop, never fire late
            skip = in_quiet(nm, c['quiet_start'], c['quiet_end']) or self.checkins_today(key) >= self.checkin_cap(key)
            st.update_state(lambda s, t=t: done_for(s).append(t))
            if skip:
                continue
            self.maybe_intro(key)
            self.queue_checkin(key, t, 'fixed', slot=t)
            self._count_out(key, 'checkin')
            self._note_fired(key, t)
            fired.append(t)
        if c['checkin_plan']:
            fired += self.tick_plan(key)
        return fired

    # ---- planned check-ins (checkin_plan) ----
    def _note_fired(self, key, t):
        day = self._day()
        def f(s):
            fd = s.setdefault('fired_today', {})
            if fd.get('day') != day:
                fd.clear(); fd['day'] = day; fd['times'] = []
            fd['times'].append(t)
            s['last_checkin_ts'] = self.clock()   # 0.39.1: lets 'unanswered' tell a check-in from an ordinary reply
        self.stores[key].update_state(f)

    def _fired_times(self, key):
        fd = self.stores[key].state().get('fired_today', {})
        return fd.get('times', []) if fd.get('day') == self._day() else []

    def _event_span(self, ev, day, tz):
        """(start_min, end_min) of a timed calendar event on `day`, or None (all-day events never block)."""
        def one(v):
            if isinstance(v, dict):
                v = v.get('dateTime') or v.get('date')
            if not isinstance(v, str) or 'T' not in v:
                return None
            d = datetime.datetime.fromisoformat(v.replace('Z', '+00:00'))
            return d.astimezone(tz).replace(tzinfo=None) if d.tzinfo else d
        s, e = one(ev.get('start')), one(ev.get('end'))
        if s is None or e is None:
            return None
        a = 0 if s.date() < day else s.hour * 60 + s.minute
        b = 24 * 60 if e.date() > day else e.hour * 60 + e.minute
        return planner.event_window(a, b) if b > a else None

    @staticmethod
    def _off_work_event(ev, day, words):
        """True for an ALL-DAY calendar event covering `day` whose title contains one of `words` ('holiday', 'off work', ...)."""
        if not words:
            return False
        try:
            st, en = ev.get('start'), ev.get('end')
            sd = st.get('date') if isinstance(st, dict) else st
            ed = en.get('date') if isinstance(en, dict) else en
            if not (isinstance(sd, str) and isinstance(ed, str) and 'T' not in sd and 'T' not in ed):
                return False
            if not (datetime.date.fromisoformat(sd) <= day < datetime.date.fromisoformat(ed)):
                return False
        except (ValueError, AttributeError, TypeError):
            return False
        norm = lambda x: ' '.join(re.sub(r'[-_]+', ' ', str(x or '').lower()).split())
        t = ' ' + norm(ev.get('summary')) + ' '
        return any(w2 and re.search(r'(?<!\w)' + re.escape(w2) + r'(?!\w)', t) for w2 in (norm(w) for w in words))

    def off_work_on(self, key, day):
        """True/False from the persona's calendars for `day` (read now, not from memory); None when off_work_words is empty or no calendar could be read."""
        c = self.cfg[key]
        if not c.get('off_work_words') or not c.get('calendars') or self.ha is None:
            return None
        tz = self.tz or datetime.timezone.utc
        start = datetime.datetime.combine(day, datetime.time(0, 0), tz)
        hit, read = False, False
        for ent in c['calendars']:
            try:
                evs = self.ha.calendar_events(ent, start, start + datetime.timedelta(days=1)) or []
            except Exception:
                continue
            read = True
            hit = hit or any(self._off_work_event(ev, day, c['off_work_words']) for ev in evs)
        return hit if (read or not c['calendars']) else None

    def busy_for(self, key, day):
        """-> (busy spans [(a, b)], note). Calendar events + meal windows. HA errors: meals only, note names the error type."""
        c, out, note = self.cfg[key], [], ''
        tz = self.tz or datetime.timezone.utc
        eat = None
        off_work = False   # an all-day Holiday / off-work event on this day: the weekday work windows do not apply
        try:
            if c['calendars'] or c['meal_plan_entity']:
                if self.ha is None:
                    raise RuntimeError('no HA client')
            start = datetime.datetime.combine(day, datetime.time(0, 0), tz)
            end = start + datetime.timedelta(days=1)
            for ent in c['calendars']:
                for ev in self.ha.calendar_events(ent, start, end) or []:
                    off_work = off_work or self._off_work_event(ev, day, c.get('off_work_words'))
                    sp = self._event_span(ev, day, tz)
                    if sp:
                        out.append(sp)
        except Exception as e:
            note = 'calendar unreadable (%s)' % type(e).__name__
            self.log('persona %s: %s, planning without calendars' % (key, note))
        try:
            if c['meal_plan_entity'] and self.ha is not None:
                eat = self._eat_minute(self.ha.state(c['meal_plan_entity']), day)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: meal sensor read' % key, e)
            note = note or 'meal sensor unreadable (%s)' % type(e).__name__
        if c.get('meal_fact') and self.opts.get('facts_url') and self.opts.get('facts_key'):   # the orchestrator fact wins over the sensor when it has today's time
            try:
                got = self._read_fact(c['meal_fact'])
                if got is None:
                    self.log('persona %s: meal fact %s not set, default meal windows' % (key, c['meal_fact']))
                else:
                    e2 = self._fact_eat(got, day)
                    eat = e2 if e2 is not None else eat
            except Exception as e:
                ihlog.report(self.log, 'persona %s: meal fact read (using default meal windows)' % key, e)
                note = note or 'meal fact unreadable (%s)' % type(e).__name__
        # static layers: busy_windows + default meals, minus free_windows (free wins). The eat-time window and calendar events always block.
        wd = day.weekday()
        eatwin = (max(0, eat - 60), min(24 * 60, eat + 45)) if eat is not None else None
        static = ([] if off_work else planner.windows_for(c['busy_windows'], wd)) + [m for m in planner.meal_windows(eat) if m != eatwin]
        static = planner.subtract(static, planner.windows_for(c['free_windows'], wd))
        self._off_work_days = {k: v for k, v in getattr(self, '_off_work_days', {}).items() if k[1] >= day - datetime.timedelta(days=3)}
        self._off_work_days[(key, day)] = off_work
        return sorted(out + static + ([eatwin] if eatwin else [])), note

    def _read_fact(self, ref):
        """Value of orchestrator fact 'module/name' (GET facts_url/facts/<ref>, 5 s). None when it is not set (404 or expired). Other errors raise."""
        req = urllib.request.Request('%s/facts/%s' % (self.opts['facts_url'], ref), headers={'Authorization': 'Bearer ' + self.opts['facts_key']})
        try:
            with (self.facts_opener or urllib.request.urlopen)(req, timeout=FACT_TIMEOUT_S) as r:
                return json.loads(r.read())['value']
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def _fact_eat(self, value, day):
        """Eat minute of `day` from a fact value: 'HH:MM' (today only) or {'date': 'YYYY-MM-DD', 'eat': 'HH:MM'} (only when the date is `day`)."""
        if isinstance(value, dict):
            eat = value.get('eat')
            if value.get('date') != day.isoformat() or not isinstance(eat, str) or not HHMM.match(eat.strip()):
                return None
            return to_min(eat.strip())
        return self._eat_minute(value, day) if isinstance(value, str) and re.match(r'^\d{1,2}:\d{2}$', value.strip()) else None

    def _eat_minute(self, state, day):
        """Planned eating time of `day` from a sensor state: 'HH:MM' / 'HH:MM:SS' (only for today) or an ISO date-time on that day."""
        if not isinstance(state, str):
            return None
        m = re.match(r'^(\d{1,2}):(\d{2})(:\d{2})?$', state.strip())
        if m:
            return int(m.group(1)) * 60 + int(m.group(2)) if day == self.now().date() and int(m.group(1)) < 24 else None
        try:
            d = datetime.datetime.fromisoformat(state.strip().replace('Z', '+00:00'))
        except ValueError:
            return None
        if d.tzinfo and self.tz:
            d = d.astimezone(self.tz)
        return d.hour * 60 + d.minute if d.date() == day else None

    def cap_warning(self, key):
        """Text when the daily check-in cap (option max_per_day) is below the top of checkin_target, so the target can never be reached."""
        c = self.cfg[key]
        if c.get('adaptive_mode') not in ('shadow', 'live'):
            return ''
        hi = (planner.parse_target(c.get('checkin_target')) or (5, 7))[1]
        if c.get('max_per_day', hi) < hi:
            return 'persona %s: max_per_day %d is below checkin_target %s: at most %d check-ins a day (raise max_per_day on the Configuration page)' % (key, c['max_per_day'], c.get('checkin_target'), c['max_per_day'])
        return ''

    def adaptive_live(self, key):
        c = self.cfg[key]
        return c.get('adaptive_mode') == 'live' and c['checkin_plan']

    def _quiet_fn(self, key):
        c = self.cfg[key]
        return lambda t: in_quiet(t, c['quiet_start'], c['quiet_end'])

    def make_day_plan(self, key, day, rebuild=False):
        """Build and store the plan for `day` (once). Agreed times first, then random ones up to the day's target (a fixed number, or a
        number from a range such as 2-3 picked with a seed per date, so the plan is stable).
        rebuild=True (HA was down at plan time): replace only random slots still in the future; agreed and finished slots stay."""
        c, st = self.cfg[key], self.stores[key]
        dkey = day.isoformat()
        busy, note = self.busy_for(key, day)
        n = self.now()
        nm = n.hour * 60 + n.minute
        s0 = st.state()
        old = s0.get('plans', {}).get(dkey)
        if rebuild:
            if note:   # still down: try again later
                st.update_state(lambda s: s['plans'][dkey].__setitem__('tried', self.clock()))
                return False
            keep = [x for x in old['slots'] if x['kind'] == 'agreed' or x['status'] != 'pending' or to_min(x['time']) <= nm]
            target = old['target']
        else:
            keep, target = [], planner.pick_target(c['checkins_per_day'], '%s-%s-n' % (key, dkey))
        agreed = [a['time'] for a in s0.get('agreed', []) if a['date'] == dkey]
        floor = nm + 10 if day == n.date() else 0
        wake = (to_min(c['wake_start']), to_min(c['wake_end']))
        if self.adaptive_live(key):
            slots = self.live_adaptive_slots(key, day, busy, max(floor, wake[0]), wake, agreed, keep, rebuild)
            target = len(slots)
        else:
            slots = planner.make_plan('%s-%s%s' % (key, dkey, '-r' if rebuild else ''), wake, busy, agreed, target, int(c['min_gap_h'] * 60), max(floor, wake[0]), self._quiet_fn(key), keep)
        plan = {'target': target, 'slots': slots, 'note': note, 'tried': self.clock(), 'off_work': bool(getattr(self, '_off_work_days', {}).get((key, day)))}
        def put(s):
            ps = s.setdefault('plans', {})
            for k in [k for k in ps if k < (day - datetime.timedelta(days=3)).isoformat()]:
                del ps[k]
            if rebuild:
                ps[dkey] = plan
            else:
                ps.setdefault(dkey, plan)
        st.update_state(put)
        if not rebuild and c.get('adaptive_mode') == 'shadow':   # live mode makes the real plan above
            self.shadow_adaptive(key, day, busy, floor, wake, slots)
        self.log('persona %s: plan for the day %s: %d times%s' % (key, 'rebuilt' if rebuild else 'made', len(slots), ' (' + note + ')' if note else ''))
        return True

    SHADOW_KEEP_DAYS = 14

    def reply_scores(self, key):
        """Reply score per (weekday, hour), from timestamps only: the persona's own check-in times and the person's message times."""
        st = self.stores[key]
        recv = []
        for ev in st.read_inbox(0, 500):
            if ev.get('type') == 'message':
                try:
                    recv.append(datetime.datetime.strptime(ev['ts'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp())
                except (KeyError, ValueError, TypeError):
                    continue
        def loc(t):
            d = datetime.datetime.fromtimestamp(t, self.tz) if self.tz else datetime.datetime.fromtimestamp(t, datetime.timezone.utc)
            return d.weekday(), d.hour
        return planner.reply_scores(st.outbox_stamps(('checkin',)), recv, loc)

    def adaptive_gap_min(self, key):
        """Minimum minutes between adaptive slots: the persona's own min_gap_h (scaled by check-in level), the same gap the send-time
        check applies. Before 0.37.0 this was a fixed 2.0 h."""
        c = self.cfg[key]
        return max(30, int(c.get('min_gap_h', 2.0) * 60 * levels.checkin_gap_factor((c.get('levels') or {}).get('checkin_level', 10))))

    def live_adaptive_slots(self, key, day, busy, floor, wake, agreed, keep, rebuild):
        """adaptive_mode=live: the day's REAL slots. Agreed times and slots already done stay; the rest are drawn by the adaptive planner.
        Never more than the day's check-in cap (max_per_day scaled by checkin_level) counting what was already sent today.
        Send-time gates are unchanged (_skip_reason: quiet hours, cap, messaged recently, gap, presence, busy)."""
        c = self.cfg[key]
        away = False
        own_ent = self._own_entity(key)
        if own_ent and self.ha is not None and day == self.now().date():
            try:
                away = self.ha.state(own_ent) in ('not_home', 'off', 'away')
            except Exception:
                away = False
        cap = self.checkin_cap(key)
        target = min(planner.pick_adaptive_target(c['checkin_target'], '%s-%s-a' % (key, day.isoformat())), cap)
        slots = [dict(x) for x in keep]
        have = {x['time'] for x in slots}
        for t in agreed:
            if t not in have:
                slots.append({'time': t, 'kind': 'agreed', 'status': 'pending'}); have.add(t)
        done_adaptive = len([x for x in slots if x['kind'] == 'adaptive'])   # kept from an earlier plan today (sent, skipped or due now)
        pending_agreed = len([x for x in slots if x['kind'] == 'agreed' and x['status'] == 'pending'])
        left = max(0, min(target - done_adaptive, cap - self.checkins_today(key) - pending_agreed))
        new = planner.make_adaptive_plan('%s-%s-a%s' % (key, day.isoformat(), '-r' if rebuild else ''), wake, busy, left, self.adaptive_gap_min(key), floor,
                                         self.reply_scores(key), day.weekday(), self._quiet_fn(key), away, self.reason_list(c), taken=slots)
        slots += [{'time': x['time'], 'kind': 'adaptive', 'why': x['why'], 'status': 'pending'} for x in new]
        slots.sort(key=lambda x: x['time'])
        return slots

    def shadow_adaptive(self, key, day, busy, floor, wake, current):
        """adaptive_mode=shadow: work out the times the adaptive planner WOULD pick and store them next to the current plan.
        Sends nothing, queues nothing. Stores times, scores and reasons only (no message text). Never raises."""
        try:
            c, st = self.cfg[key], self.stores[key]
            dkey = day.isoformat()
            away = False
            own_ent = self._own_entity(key)
            if own_ent and self.ha is not None and day == self.now().date():
                try:
                    away = self.ha.state(own_ent) in ('not_home', 'off', 'away')
                except Exception:
                    away = False
            target = planner.pick_adaptive_target(c['checkin_target'], '%s-%s-a' % (key, dkey))
            if self.checkin_cap(key) <= 0:
                target = 0   # checkin_level 0 = no check-ins at all
            slots = planner.make_adaptive_plan('%s-%s-a' % (key, dkey), wake, busy, target, self.adaptive_gap_min(key), max(floor, wake[0]),
                                               self.reply_scores(key), day.weekday(), self._quiet_fn(key), away, self.reason_list(c))
            rec = {'target': target, 'away': away, 'adaptive': slots, 'current': [x['time'] for x in current],
                   'held': self.shadow_held(key, day, slots)}
            def put(s):
                sh = s.setdefault('shadow', {})
                sh[dkey] = rec
                for k in sorted(sh)[:-self.SHADOW_KEEP_DAYS]:
                    del sh[k]
            st.update_state(put)
            self.log('persona %s: [SHADOW] adaptive would pick %d times (current plan %d); nothing sent' % (key, len(slots), len(current)))
        except Exception as e:
            ihlog.report(self.log, 'persona %s: shadow plan' % key, e)

    @staticmethod
    def held_by_messages(slot_times, msg_mins, quiet_h):
        """Slot times ('HH:MM') that quiet_if_messaged_h would hold: a message on the same day at or before the slot, less than quiet_h hours earlier."""
        out = []
        for t in slot_times:
            m = to_min(t)
            if any(0 <= m - x < quiet_h * 60 for x in msg_mins):
                out.append(t)
        return out

    def shadow_held(self, key, day, slots):
        """Which adaptive slots the send-time 'messaged recently' rule would hold, from the person's messages on that day seen so far.
        Times only. A plan made at 00:00 has none to go on, so this is empty then. Never raises."""
        try:
            mins = []
            for ev in self.stores[key].read_inbox(0, 500):
                if ev.get('type') != 'message':
                    continue
                try:
                    t = datetime.datetime.strptime(ev['ts'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
                except (KeyError, ValueError, TypeError):
                    continue
                d = t.astimezone(self.tz) if self.tz else t
                if d.date() == day:
                    mins.append(d.hour * 60 + d.minute)
            return self.held_by_messages([x['time'] for x in slots], mins, self.cfg[key]['quiet_if_messaged_h'])
        except Exception:
            return []

    @staticmethod
    def reason_list(c):
        """Named planner reasons from the persona options: a daily early-evening 'health' check-in and a Friday-afternoon 'friday_pulse'
        (both off until a window like '17:30-19:30' is set). Same time-only logic as the rest of the adaptive plan."""
        out = []
        w = planner.parse_reason_window(c.get('friday_pulse'))
        if w: out.append(('friday_pulse', w, (4,)))
        w = planner.parse_reason_window(c.get('health_checkin'))
        if w: out.append(('health', w, None))
        return out

    def shadow_report(self, key):
        """Compare of the last days: current plan vs adaptive picks (times and reasons only)."""
        return dict(self.stores[key].state().get('shadow', {}))

    def last_message_ts(self, key):
        """Unix time of the person's last message, from the persona's own inbox timestamps (None = none seen)."""
        last = None
        for ev in self.stores[key].read_inbox(0, 500):
            if ev.get('type') == 'message':
                try:
                    t = datetime.datetime.strptime(ev['ts'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()
                except (KeyError, ValueError, TypeError):
                    continue
                last = t if last is None else max(last, t)
        return last

    def minutes_since_message(self, key):
        t = self.last_message_ts(key)
        return None if t is None else (self.clock() - t) / 60

    def minutes_since_sent(self, key):
        """Minutes since the persona last sent anything (reply or question), from its own outbox log."""
        t = self.stores[key].last_outbox_ts(('reply', 'ask'), skip_auto=True)
        return None if t is None else (self.clock() - t) / 60

    def _auto_reply(self, key, body):
        """True when a reply/ask answers an automated event: the caller said auto:true, or the newest message-like
        inbox event is a reminder_due (no person message since)."""
        if body.get('auto') is True:
            return True
        last = None
        for ev in self.stores[key].read_inbox(0, 500):
            if ev.get('type') in ('message', 'reminder_due') and ev.get('source') not in SILENT_SOURCES:   # the garden and decorating chores send nothing
                last = ev.get('type')
        return last == 'reminder_due'

    def _skip_reason(self, key, slot, nm):
        c = self.cfg[key]
        if in_quiet(nm, c['quiet_start'], c['quiet_end']):
            return 'quiet hours'
        if self.checkins_today(key) >= self.checkin_cap(key):
            return 'max per day'
        age = self.minutes_since_message(key)
        if age is not None and age < c['quiet_if_messaged_h'] * 60:
            return 'messaged recently'
        if not (to_min(c['wake_start']) <= nm <= to_min(c['wake_end'])):
            return 'outside waking hours'
        if slot['kind'] == 'agreed':
            return None   # an agreed time is exempt from the checks below (gap, spoke recently, unanswered, presence, busy)
        sent = self.minutes_since_sent(key)
        if sent is not None and sent < c['quiet_if_messaged_h'] * 60:
            return 'persona spoke recently'
        got = self.last_message_ts(key)
        # 0.39.1: only the persona's OWN proactive messages (check-ins, questions) can be 'unanswered'. A normal reply to
        # his message is the end of a chat, not a question waiting for an answer (it used to block every check-in for 6 h).
        stamps = [t for t in (self.stores[key].last_outbox_ts(('checkin', 'ask'), skip_auto=True),
                              self.stores[key].state().get('last_checkin_ts')) if t]
        out_ts = max(stamps) if stamps else None
        if out_ts is not None and (self.clock() - out_ts) / 60 < 360 and (got is None or out_ts > got):
            return 'last message is unanswered'
        gap = c['min_gap_h'] * 60 * levels.checkin_gap_factor(c['levels']['checkin_level'])
        if any(abs(nm - to_min(t)) < gap for t in self._fired_times(key)):
            return 'too soon after the last check-in'
        own_ent = self._own_entity(key)
        if own_ent and self.ha is not None:
            try:
                if self.ha.state(own_ent) in ('not_home', 'off', 'away'):
                    return 'not home'
            except Exception as e:
                ihlog.report(self.log, 'persona %s: presence read' % key, e)
        if slot['kind'] in ('random', 'adaptive'):
            busy, _ = self.busy_for(key, self.now().date())
            if any(x <= nm < y for x, y in busy):
                return 'busy now'
        return None

    def tick_plan(self, key):
        """Plan the day if needed, then fire due slots. -> list of times fired."""
        c, st, now = self.cfg[key], self.stores[key], self.now()
        day = now.date()
        dkey, nm = day.isoformat(), now.hour * 60 + now.minute
        pl0 = st.state().get('plans', {}).get(dkey)
        if pl0 is None:
            self.make_day_plan(key, day)
        elif pl0.get('note') and self.clock() - pl0.get('tried', 0) >= PLAN_RETRY_S and self.ha is not None:
            self.make_day_plan(key, day, rebuild=True)
        elif c.get('off_work_words') and c.get('calendars') and self.ha is not None and self.clock() - getattr(self, '_off_chk', {}).get(key, 0) >= OFF_WORK_RECHECK_S:
            # 0.39.2: an off-work event added (or removed) after today's plan was made: rebuild the future slots (works in any adaptive_mode)
            self._off_chk = getattr(self, '_off_chk', {}); self._off_chk[key] = self.clock()
            now_off = self.off_work_on(key, day)
            if now_off is not None and now_off != bool(pl0.get('off_work')):
                self.log('persona %s: non-work day changed to %s, rebuilding today' % (key, now_off))
                self.make_day_plan(key, day, rebuild=True)
        fired = []
        for i, sl in enumerate(st.state().get('plans', {}).get(dkey, {}).get('slots', [])):
            if sl['status'] not in ('pending', 'deferred'):
                continue
            t = to_min(sl['time'])
            if nm < t:
                continue
            deferred = sl['status'] == 'deferred'
            extra, why = {}, None
            if deferred and self.clock() > sl.get('until', 0):
                # 0.39.1 catch-up: an expired slot sends ONE late check-in unless a hard rule applies (quiet hours, daily cap,
                # waking hours) or he is chatting right now.
                why = self._skip_reason(key, sl, nm)
                if why is None or (why in SOFT_SKIP and why != 'messaged recently'):
                    status, extra = 'sent', {'sent_at': now.strftime('%H:%M'), 'catchup': True}
                    why = None
                else:
                    status = 'missed'
            elif deferred and self.clock() < sl.get('next', 0):
                continue
            elif not deferred and nm > t + CHECKIN_WINDOW_MIN:
                status = 'missed'
            else:
                why = self._skip_reason(key, sl, nm)
                if not why:
                    status = 'sent'
                    extra = {'sent_at': now.strftime('%H:%M')}
                elif why in SOFT_SKIP and sl['kind'] != 'agreed':
                    until_nm = min((sl['tried_nm'] if deferred else nm) + DEFER_MAX_MIN,
                                   to_min(c['wake_end']) - DEFER_WAKE_END_MARGIN_MIN)
                    if until_nm <= nm:
                        status = 'skipped'
                    else:
                        status = 'deferred'
                        extra = {'next': self.clock() + DEFER_RETRY_S, 'tried_nm': sl['tried_nm'] if deferred else nm,
                                 'until': self.clock() + (until_nm - nm) * 60, 'why': why}
                        if not deferred:
                            self.log('persona %s: check-in deferred (%s), retry until %02d:%02d' % (key, why, until_nm // 60, until_nm % 60))
                else:
                    status = 'skipped'
            def mark(s, i=i, status=status, extra=extra):
                sl2 = s['plans'][dkey]['slots'][i]
                sl2['status'] = status
                sl2.update(extra)
                if sl2.get('kind') == 'adaptive':   # outcome history for the weekly review (times and reasons only)
                    lg = s.setdefault('live_log', {}).setdefault(dkey, {})
                    lg[sl2['time']] = {'why': sl2.get('why'), 'status': status, 'held': extra.get('why') or (why if status == 'skipped' else None)}
                    for k in sorted(s['live_log'])[:-14]:
                        del s['live_log'][k]
            st.update_state(mark)
            if status == 'sent':
                self.maybe_intro(key)
                if sl['kind'] == 'adaptive':
                    self.queue_checkin(key, sl['time'], sl['kind'], why=sl.get('why'))
                else:
                    self.queue_checkin(key, sl['time'], sl['kind'])
                self._count_out(key, 'checkin')
                self._note_fired(key, sl['time'])
                fired.append(sl['time'])
            elif status == 'missed' and deferred:
                self.log('persona %s: deferred check-in missed (still %s)' % (key, sl.get('why')))
            elif why and status == 'skipped':
                self.log('persona %s: planned check-in skipped (%s)' % (key, why))
        return fired

    def parse_date(self, v):
        today = self.now().date()
        if v in (None, 'today'):
            return today
        if v == 'tomorrow':
            return today + datetime.timedelta(days=1)
        try:
            if isinstance(v, str) and re.match(r'^\d{4}-\d{2}-\d{2}$', v):
                return datetime.date.fromisoformat(v)
        except ValueError:
            pass
        return None

    def _agree_args(self, key, body):
        d, t = self.parse_date(body.get('date')), body.get('time')
        if d is None:
            return None, None, (400, {'ok': False, 'why': 'date: today, tomorrow or YYYY-MM-DD'})
        if not isinstance(t, str) or not HHMM.match(t):
            return None, None, (400, {'ok': False, 'why': 'time: HH:MM'})
        return d, t, None

    def agree(self, key, body):
        """Save a time the person and the persona agreed. It goes into that day's plan as an 'agreed' slot."""
        if not self.cfg[key]['checkin_plan']:
            return 409, {'ok': False, 'why': 'checkin_plan is off for this persona'}
        d, t, err = self._agree_args(key, body)
        if err:
            return err
        n = self.now()
        if d < n.date() or (d == n.date() and to_min(t) + CHECKIN_WINDOW_MIN < n.hour * 60 + n.minute):
            return 400, {'ok': False, 'why': 'that time has passed'}
        dkey = d.isoformat()
        def put(s):
            ag = [a for a in s.get('agreed', []) if a['date'] >= n.date().isoformat()]
            if not any(a['date'] == dkey and a['time'] == t for a in ag):
                if len(ag) >= AGREED_MAX:
                    return False
                ag.append({'date': dkey, 'time': t})
            s['agreed'] = ag
            pl = s.get('plans', {}).get(dkey)
            if pl and not any(x['time'] == t for x in pl['slots']):
                pl['slots'].append({'time': t, 'kind': 'agreed', 'status': 'pending'})
                pl['slots'].sort(key=lambda x: x['time'])
            return True
        if not self.stores[key].update_state(put):
            return 429, {'ok': False, 'why': 'at most %d agreed times' % AGREED_MAX}
        self.log('persona %s: agreed time saved' % key)
        return 200, {'ok': True, 'date': dkey, 'time': t}

    def unagree(self, key, body):
        d, t, err = self._agree_args(key, body)
        if err:
            return err
        dkey = d.isoformat()
        def rm(s):
            before = len(s.get('agreed', []))
            s['agreed'] = [a for a in s.get('agreed', []) if not (a['date'] == dkey and a['time'] == t)]
            pl = s.get('plans', {}).get(dkey)
            if pl:
                pl['slots'] = [x for x in pl['slots'] if not (x['time'] == t and x['kind'] == 'agreed' and x['status'] == 'pending')]
            return before - len(s['agreed'])
        n = self.stores[key].update_state(rm)
        return 200, {'ok': True, 'removed': n}

    def _list_call(self, fn):
        """Run a question/order database call -> (code, body). No file fallback: degraded mode answers 503."""
        try:
            return 200, fn()
        except assistantdb.DatabaseUnavailable:
            return 503, {'ok': False, 'why': 'database not available'}
        except ValueError as e:
            return 400, {'ok': False, 'why': str(e)}

    def questions_view(self, status=None):
        def f():
            return {'ok': True, 'questions': self.adb.questions_list(status or None)}
        return self._list_call(f)

    def questions_set(self, body):
        """Body: {import: [rows]} (one-time seed), {text, why} (add), or {number, status, date?, link?} (update)."""
        def f():
            if 'import' in body:
                if not isinstance(body['import'], list):
                    raise ValueError('import: a list of rows')
                return {'ok': True, 'imported': self.adb.questions_import(body['import'])}
            if 'number' not in body:
                return {'ok': True, 'number': self.adb.question_add(body.get('text'), body.get('why'))}
            if not isinstance(body['number'], int) or isinstance(body['number'], bool):
                raise ValueError('number: an integer')
            if not self.adb.question_update(body['number'], body.get('status'), body.get('date'), body.get('link')):
                return {'ok': False, 'why': 'no such question'}
            return {'ok': True}
        code, out = self._list_call(f)
        return (404 if code == 200 and not out.get('ok') else code), out

    def orders_view(self, open_only=False):
        return self._list_call(lambda: {'ok': True, 'orders': self.adb.orders_list(open_only)})

    def orders_set(self, body):
        """Body: {item, status?, eta?, next_step?} (add) or {id, status?, eta?, next_step?, delivered?} (update)."""
        def f():
            if 'id' not in body:
                return {'ok': True, 'id': self.adb.order_add(body)}
            if not isinstance(body['id'], int) or isinstance(body['id'], bool):
                raise ValueError('id: an integer')
            if not self.adb.order_update(body['id'], body):
                return {'ok': False, 'why': 'no such order'}
            return {'ok': True}
        code, out = self._list_call(f)
        return (404 if code == 200 and not out.get('ok') else code), out

    def plan_rebuild(self, key):
        """Rebuild TODAY's plan now (owner, 4 Dec 2026: live mode was switched on after today's plan was made). Only for personas in
        adaptive_mode live with checkin_plan on. Slots already sent or done, agreed times and anything due this minute stay; every
        other pending slot is replaced by adaptive slots from now on, within the day's cap."""
        if not self.adaptive_live(key):
            return 409, {'ok': False, 'why': 'only in adaptive_mode live with checkin_plan on'}
        day = self.now().date()
        if day.isoformat() not in self.stores[key].state().get('plans', {}):
            if not self.make_day_plan(key, day):
                return 503, {'ok': False, 'why': 'plan could not be made now'}
        elif not self.make_day_plan(key, day, rebuild=True):
            return 503, {'ok': False, 'why': 'calendars unreadable now, nothing changed'}
        return 200, self.plan_view(key)

    def _off_work_view(self, key):
        """Is today a non-work day? From today's calendar events; falls back to the last value seen when the calendar cannot be read."""
        day = self.now().date()
        got = self.off_work_on(key, day)
        if got is None:
            got = getattr(self, '_off_work_days', {}).get((key, day))
        return bool(got)

    def plan_view(self, key):
        """Times only: today's plan and the agreed times."""
        s, dkey = self.stores[key].state(), self._day()
        pl = s.get('plans', {}).get(dkey)
        return {'ok': True, 'enabled': self.cfg[key]['checkin_plan'], 'date': dkey,
                'mode': self.cfg[key].get('adaptive_mode'), 'off_work': self._off_work_view(key), 'cap': self.checkin_cap(key) if 'max_per_day' in self.cfg[key] else None, 'max_per_day': self.cfg[key].get('max_per_day'), 'target': self.cfg[key].get('checkin_target'), 'cap_warning': self.cap_warning(key) or None,
                'slots': [{'time': x['time'], 'kind': x['kind'], 'status': x['status']} | ({'why': x['why']} if x.get('why') else {}) for x in (pl or {}).get('slots', [])] if pl else None,
                'live_log': s.get('live_log', {}), 'shadow': s.get('shadow', {}),
                'agreed': [{'date': a['date'], 'time': a['time']} for a in sorted(s.get('agreed', []), key=lambda a: (a['date'], a['time']))]}

    def tick(self, key):
        n = f = 0
        try:
            if self.poll_due(key):
                self.poll_at[key] = self.clock()
                n = self.tick_poll(key)
        except DiscordError as e:
            self.log('persona %s: poll failed (%s)' % (key, e))
        for fn in (self.tick_reactions, self.tick_inbox, self.tick_typing):
            try:
                fn(key)
            except DiscordError as e:
                self.log('persona %s: %s failed (%s)' % (key, fn.__name__, e))
        try:
            self.tick_usage(key)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: usage auto-reply' % key, e)
        try:
            self.tick_dates(key)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: dates' % key, e)
        try:
            self.tick_bedtime(key)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: bedtime' % key, e)
        try:
            self.tick_tired(key, PARTY_IDLE)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: tired' % key, e)
        try:
            self.tick_special(key)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: special day' % key, e)
        try:
            self.tick_jobs(key)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: stuck jobs' % key, e)
        try:
            self.tick_self(key)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: self prompt' % key, e)
        try:
            self.tick_reminders(key)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: reminders' % key, e)
        try:
            self.tick_arrivals(key)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: arrivals' % key, e)
        try:
            f = len(self.tick_checkins(key))
        except StoreError as e:
            self.log('persona %s: checkin failed (%s)' % (key, e))
        try:
            self.publish_reply_progress(key)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: progress publish' % key, e)
        self.town.kick(key)   # last: nothing above ever waits for the town
        return n, f

    def publish_reply_progress(self, key, force=False):
        """Publish counts/timestamps only to the existing orchestrator facts store."""
        url, token = self.opts.get('facts_url'), self.opts.get('facts_key')
        if not (url and token):
            return False
        now = float(self.clock())
        if not force and now - self.progress_publish_at.get(key, 0) < 60:
            return False
        self.progress_publish_at[key] = now
        snap = self.stores[key].reply_progress_snapshot(now)
        if snap is None:
            return False
        snap['enabled'] = bool(self.is_live(key))
        req = urllib.request.Request('%s/facts/assistant/progress_%s' % (url.rstrip('/'), key),
                                     data=json.dumps({'value': snap, 'ttl_s': 300}).encode(),
                                     headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'},
                                     method='PUT')
        try:
            with (self.facts_opener or urllib.request.urlopen)(req, timeout=FACT_TIMEOUT_S) as r:
                return 200 <= getattr(r, 'status', 200) < 300
        except Exception as e:
            ihlog.report(self.log, 'persona %s: progress publish' % key, e)
            return False

    def complete_message(self, key, body):
        """Record a completed bridge command outcome; this endpoint never sends or replays."""
        event_id = body.get('event_id')
        if isinstance(event_id, bool) or not isinstance(event_id, int) or event_id < 1:
            return 400, {'ok': False, 'why': 'positive event_id required'}
        try:
            done = self.stores[key].complete_message(event_id=event_id)
        except Exception as e:
            ihlog.report(self.log, 'persona %s: completion receipt' % key, e)
            return 503, {'ok': False, 'why': 'completion receipt unavailable'}
        if not done:
            return 404, {'ok': False, 'why': 'tracked message not found'}
        self.publish_reply_progress(key, force=True)
        return 200, {'ok': True, 'completed': True}

    # ---- API actions (return (http code, body)) ----
    def _send_lock(self, key):
        """One re-entrant lock per chat: everything a persona sends (reply, ask, check-in, usage notice, GIF) goes out one at a time, so a stale check and its send cannot interleave. Re-entrant because /reply holds it while it sends the GIF."""
        with self.__dict__.setdefault('_send_locks_guard', threading.Lock()):
            return self.__dict__.setdefault('_send_locks', {}).setdefault(key, threading.RLock())

    def newer_messages(self, key, based_on):
        """Messages from the person that arrived after event `based_on` (the last event the persona was handed). Ids and times only."""
        return [{'id': e['id'], 'ts': e.get('ts')} for e in self.stores[key].read_inbox(based_on, 200) if e.get('type') == 'message']

    def reply(self, key, body):
        """One path out per chat (owner, 4 Dec 2026, after two conflicting replies): replies are serialised per persona, and when the
        caller says which event it drafted against (`based_on`), a newer message from the person makes the draft STALE: nothing is sent
        and the caller gets 409 {stale: true, newer: [...]} so it can redraft with the new message, or resend with `stale_ok: true`
        (an explicit correction). Replies to automated events (auto) and callers without `based_on` are never held."""
        bo = body.get('based_on')
        if bo is not None and (isinstance(bo, bool) or not isinstance(bo, int) or bo < 0):
            return 400, {'ok': False, 'why': 'based_on must be a number >= 0'}
        with self._send_lock(key):
            if bo is not None and body.get('stale_ok') is not True and not self._auto_reply(key, body):
                newer = self.newer_messages(key, bo)
                if newer:
                    self.log('persona %s: reply held as stale (%d newer message(s))' % (key, len(newer)))
                    return 409, {'ok': False, 'stale': True, 'newer': newer[:10],
                                 'why': 'a newer message arrived while you were drafting; nothing was sent. Read it, redraft, or resend with stale_ok for an explicit correction'}
            return self._reply_locked(key, body)

    def _reply_locked(self, key, body):
        text = body.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > TEXT_MAX:
            return 400, {'ok': False, 'why': 'text required (1..%d characters)' % TEXT_MAX}
        text = levels.strip_emoji(text, self.lv(key)['emoji_level']) or text   # hard cap on emoji per reply
        rt = body.get('reply_to')
        rt = str(rt) if rt is not None and MARK_RE.match(str(rt)) else None
        st = self.stores[key]
        auto = {'auto': True} if self._auto_reply(key, body) else {}
        if not self.is_live(key):
            st.log_outbox(dict({'kind': 'reply', 'chars': len(text), 'mode': 'dry'}, **auto))
            self._count_out(key, 'reply')
            st.update_state(lambda s: s.pop('keepers', None))
            self.log('persona %s: [DRY] would send %d chars' % (key, len(text)))
            return 200, {'ok': True, 'sent': False, 'dry': True, 'chars': len(text), 'gif': 'dry' if body.get('gif') else None}
        if key not in self.discord:
            return 409, {'ok': False, 'why': 'no bot configured'}
        try:
            ok = self.discord[key].send(self._channel(key), text, rt)
        except DiscordError as e:
            self.log('persona %s: send failed (%s)' % (key, e))
            return 502, {'ok': False, 'why': 'discord: %s' % e}
        if ok:
            self.watch_sent(key)
            self.remember_sent(key, text)
            self.remember_chat(key, 'me', text)
        st.log_outbox(dict({'kind': 'reply', 'chars': len(text), 'mode': 'live', 'ok': ok}, **auto))
        if ok:
            st.update_state(lambda s: s.pop('keepers', None))
            self._count_out(key, 'reply')
            completed = False
            if rt:
                try:
                    self.trace_reply(key, rt, len(text), len(text.encode('utf-8')))
                    completed = st.complete_message(msg_id=rt)
                    self.publish_reply_progress(key, force=True)
                except Exception as e:
                    ihlog.report(self.log, 'persona %s: completion receipt (reply was sent)' % key, e)
            if not st.profile()['introduced'] and st.state().get('intro_requested'):
                st.merge_profile({'introduced': True})
        self.log('persona %s: sent %d chars' % (key, len(text)))
        gif = self.send_gif(key, body.get('gif'), bool(body.get('gif_asked'))) if ok and body.get('gif') else None
        return 200, {'ok': ok, 'sent': ok, 'dry': False, 'chars': len(text), 'completion_recorded': bool(ok and rt and completed), 'gif': gif}

    # ---- GIFs (0.9.9 sends links; 0.9.10 attaches the picture and keeps a cache) ----
    def gif_tokens(self, words):
        return sorted({w for w in re.findall(r'[a-z0-9]+', str(words or '').lower()) if len(w) > 2 and w not in GIF_STOP})

    def gif_cache(self):
        try:
            with open(os.path.join(self.data_dir, 'gif_cache.json')) as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    def gif_cache_save(self, items):
        bad = [i for i in items if i.get('verdict') == 'bad']   # 0.50.0: a banned GIF stays listed for good (so GIPHY cannot bring it back)
        items = [i for i in items if i.get('verdict') != 'bad'][-GIF_CACHE_MAX:] + bad
        d = os.path.join(self.data_dir, 'gifs')
        keep = {i['file'] for i in items if i.get('verdict') != 'bad' and i.get('file')}   # the picture file of a bad one is deleted
        bak = os.path.join(self.data_dir, 'gif_cache.json.bak')
        cur = os.path.join(self.data_dir, 'gif_cache.json')
        if os.path.exists(cur) and not os.path.exists(bak):
            try:
                shutil.copyfile(cur, bak)   # 0.50.0: one backup before the first write by the version that has verdicts
            except OSError:
                pass
        try:
            for f in os.listdir(d):
                if f not in keep:
                    os.remove(os.path.join(d, f))
        except OSError:
            pass
        tmp = os.path.join(self.data_dir, 'gif_cache.json.tmp')
        with open(tmp, 'w') as f:
            json.dump(items, f)
        os.replace(tmp, os.path.join(self.data_dir, 'gif_cache.json'))

    def gif_fits(self, tokens, item):
        a, b = set(tokens), set(item.get('tokens') or [])
        return bool(a and b) and len(a & b) / float(len(a | b)) >= 0.5

    def send_gif(self, key, words, asked=False):
        with self._send_lock(key):   # 0.40.0: re-entrant, so /reply (which already holds it) can call this
            return self._send_gif_locked(key, words, asked)

    def _send_gif_locked(self, key, words, asked=False):
        """Send ONE GIF picture after a reply if the persona's gif level allows it (random draw) and none went out in the last
        gif_gap_minutes (default 10). 50% of the time a fitting GIF from the cache is reused (saves a GIPHY call, keeps it varied);
        otherwise GIPHY is searched (PG only), the picture downloaded (under 8 MB) and cached. Never raises. -> short status word."""
        try:
            words = re.sub(r'\s+', ' ', str(words or '')).strip()[:GIF_WORDS_MAX]
            tokens = self.gif_tokens(words)
            if not tokens:
                return 'no words'
            if not asked and not levels.gif_allowed(self.lv(key)['gif_level'], self.rng()):   # 0.9.11: the person asked for one -> no dice roll, no gap
                return 'skipped: level'
            st, now = self.stores[key], self.clock()
            gap = max(0, int(self.opts.get('gif_gap_minutes', 10))) * 60
            if not asked and now - float(st.state().get('last_gif') or 0) < gap:
                return 'skipped: too soon'
            cache = self.gif_cache()
            fitting = [i for i in cache if i.get('verdict') != 'bad' and i.get('file') and self.gif_fits(tokens, i) and os.path.exists(os.path.join(self.data_dir, 'gifs', i['file']))]
            weighted = [j for i in fitting for j in ([i, i] if i.get('verdict') == 'good' else [i])]   # 0.50.0: a good one counts double
            chance = GIF_REUSE_CHANCE_GOOD if any(i.get('verdict') == 'good' for i in fitting) else GIF_REUSE_CHANCE
            item, how = None, 'new'
            if fitting and self.rng() < chance:
                item, how = weighted[int(self.rng() * len(weighted)) % len(weighted)], 'reused'
            elif self.opts.get('giphy_api_key'):
                try:
                    item = self.gif_fetch(words, tokens, cache)
                except Exception as e:
                    ihlog.report(self.log, 'persona %s: GIPHY' % key, e)
            if item is None and fitting:
                item, how = fitting[0], 'reused'   # GIPHY unavailable: a cached one beats nothing
            if item is None:
                return 'none found' if self.opts.get('giphy_api_key') else 'no key'
            if not self.discord[key].send_file(self._channel(key), os.path.join(self.data_dir, 'gifs', item['file'])):
                return 'send failed'
            st.update_state(lambda s: s.__setitem__('last_gif', now))
            self.gif_remember_sent(key, item['id'], now)
            self.log('persona %s: gif sent (%s)' % (key, how))
            return 'sent (%s)' % how
        except Exception as e:
            ihlog.report(self.log, 'persona %s: gif' % key, e)
            return 'failed'

    def gif_remember_sent(self, key, gid, now):
        """0.50.0: remember which GIF a Discord message was (last GIF_SENT_MAX, GIF_SENT_KEEP_S) so a reaction or a reply can rate it;
        the message is also watched for reactions."""
        mid = getattr(self.discord.get(key), 'last_file_id', None)
        if not mid:
            return
        def add(s):
            g = [x for x in s.get('gif_sent', []) if now - x['ts'] < GIF_SENT_KEEP_S][-(GIF_SENT_MAX - 1):]
            g.append({'msg_id': str(mid), 'gif': gid, 'ts': now}); s['gif_sent'] = g
        self.stores[key].update_state(add)

    def gif_verdict_set(self, gid, verdict):
        """0.50.0: good / bad / clear for one GIF id. A bad id that is not cached yet is added as a stub so GIPHY cannot bring it back.
        -> (http code, body)."""
        if verdict not in ('good', 'bad', 'clear') or not re.fullmatch(r'[A-Za-z0-9]{3,40}', str(gid or '')):
            return 400, {'ok': False, 'why': 'gif id and verdict (good, bad or clear) needed'}
        with self.__dict__.setdefault('_gif_lock', threading.RLock()):
            cache = self.gif_cache()
            item = next((i for i in cache if i['id'] == gid), None)
            if item is None:
                if verdict != 'bad':
                    return 404, {'ok': False, 'why': 'GIF not in the cache'}
                item = {'id': gid, 'file': '', 'tokens': []}; cache.append(item)
            if verdict == 'clear':
                item.pop('verdict', None)
            else:
                item['verdict'] = verdict
            self.gif_cache_save(cache)
        return 200, {'ok': True, 'id': gid, 'verdict': None if verdict == 'clear' else verdict}

    def gif_ratings(self):
        c = self.gif_cache()
        return 200, {'ok': True, 'count': len(c), 'good': [{'id': i['id'], 'tokens': i.get('tokens', [])} for i in c if i.get('verdict') == 'good'],
                     'bad': [{'id': i['id'], 'tokens': i.get('tokens', [])} for i in c if i.get('verdict') == 'bad'],
                     'unrated': [{'id': i['id'], 'tokens': i.get('tokens', [])} for i in c if not i.get('verdict')]}

    def gif_rate_message(self, key, msg_id, verdict):
        """0.50.0: rate the GIF that was sent as Discord message msg_id. -> True if it was one of ours."""
        now = self.clock()
        for x in self.stores[key].state().get('gif_sent', []):
            if x['msg_id'] == str(msg_id) and now - x['ts'] < GIF_SENT_KEEP_S:
                self.gif_verdict_set(x['gif'], verdict)
                self.log('persona %s: gif rated %s' % (key, verdict))
                return True
        return False

    def gif_rate_last(self, key, text):
        """0.50.0: a reply 'never again' / 'use again' rates the last GIF sent, if that was within GIF_REPLY_WINDOW_S."""
        m = GIF_REPLY_RE.match(str(text or ''))
        if not m:
            return False
        sent = self.stores[key].state().get('gif_sent', [])
        if not sent or self.clock() - sent[-1]['ts'] > GIF_REPLY_WINDOW_S:
            return False
        return self.gif_rate_message(key, sent[-1]['msg_id'], 'bad' if m.group(1).lower() == 'never again' else 'good')

    def gif_fetch(self, words, tokens, cache):
        """Search GIPHY, download one picture into the cache. -> the cache item, or None."""
        opener = self.gif_opener or urllib.request.urlopen
        q = urllib.parse.urlencode({'api_key': self.opts['giphy_api_key'], 'q': words, 'limit': 10, 'rating': 'pg', 'lang': 'en'})
        with opener('https://api.giphy.com/v1/gifs/search?' + q, timeout=10) as r:
            data = json.load(r).get('data') or []
        cands = []
        banned = {i['id'] for i in cache if i.get('verdict') == 'bad'}
        for g in data[:5]:
            if str(g.get('id', '')) in banned:
                continue   # 0.50.0: marked bad, never again
            im = (g.get('images') or {})
            url = ((im.get('downsized') or im.get('original') or {}).get('url') or '')
            if re.fullmatch(r'[A-Za-z0-9]{3,40}', str(g.get('id', ''))) and re.match(r'https://[a-z0-9.\-]*giphy\.com/', url):
                cands.append((g['id'], url))
        if not cands:
            return None
        gid, url = cands[int(self.rng() * len(cands)) % len(cands)]
        for i in cache:
            if i['id'] == gid and os.path.exists(os.path.join(self.data_dir, 'gifs', i['file'])):
                i['tokens'] = sorted(set(i.get('tokens') or []) | set(tokens)); self.gif_cache_save(cache)
                return i
        with opener(url, timeout=20) as r:
            blob = r.read(GIF_MAX_BYTES + 1)
        if not blob or len(blob) > GIF_MAX_BYTES or not blob.startswith(b'GIF8'):
            return None
        os.makedirs(os.path.join(self.data_dir, 'gifs'), exist_ok=True)
        item = {'id': gid, 'file': gid + '.gif', 'tokens': tokens}
        with open(os.path.join(self.data_dir, 'gifs', item['file']), 'wb') as f:
            f.write(blob)
        self.gif_cache_save(cache + [item])
        return item

    # ---- calendars (0.10.0): the persona reads and adds events, only in the calendars set for that person ----
    CAL_MAX_DAYS, CAL_MAX_EVENTS = 90, 80

    def cal_readable(self, key):
        c = self.cfg[key]
        return list(dict.fromkeys(c.get('calendars', []) + c.get('calendar_read', []) + c.get('calendar_write', [])))

    def calendar_view(self, key, days=14, start=None):
        """Events from this persona's calendars, soonest first. -> (code, body). Read only."""
        if self.ha is None:
            return 503, {'ok': False, 'why': 'no Home Assistant access'}
        cals = self.cal_readable(key)
        if not cals:
            return 404, {'ok': False, 'why': 'no calendars are set for this persona'}
        try:
            days = max(1, min(self.CAL_MAX_DAYS, int(days)))
            now = self.now()
            t0 = datetime.datetime.combine(datetime.date.fromisoformat(start), datetime.time(0, 0), tzinfo=now.tzinfo) if start else now.replace(hour=0, minute=0, second=0, microsecond=0)
        except (ValueError, TypeError):
            return 400, {'ok': False, 'why': 'days is a number and start is YYYY-MM-DD'}
        t1, out, bad = t0 + datetime.timedelta(days=days), [], []
        for ent in cals:
            try:
                for ev in self.ha.calendar_events(ent, t0, t1) or []:
                    s, e = ev.get('start') or {}, ev.get('end') or {}
                    allday = 'date' in s and 'dateTime' not in s
                    out.append({'calendar': ent, 'summary': str(ev.get('summary') or '')[:200], 'all_day': allday,
                                'start': s.get('dateTime') or s.get('date') or '', 'end': e.get('dateTime') or e.get('date') or '',
                                'location': str(ev.get('location') or '')[:200], 'uid': str(ev.get('uid') or '')[:120],
                                'recurring': bool(ev.get('rrule') or ev.get('recurrence_id'))})
            except Exception as ex:
                bad.append(ent); self.log('persona %s: calendar %s unreadable (%s)' % (key, ent, type(ex).__name__))
        out.sort(key=lambda x: x['start'])
        return 200, {'ok': True, 'from': t0.date().isoformat(), 'days': days, 'events': out[:self.CAL_MAX_EVENTS], 'truncated': len(out) > self.CAL_MAX_EVENTS,
                     'unreadable': bad, 'writable': self.cfg[key].get('calendar_write', [])}

    def calendar_add(self, key, body):
        """Add ONE event to a calendar in this persona's calendar_write list. Add only: no edit, no delete. -> (code, body)."""
        cal, summ = str(body.get('calendar') or ''), re.sub(r'\s+', ' ', str(body.get('summary') or '')).strip()
        if cal not in self.cfg[key].get('calendar_write', []):
            return 403, {'ok': False, 'why': 'this persona may not add to %s' % (cal or 'that calendar'), 'writable': self.cfg[key].get('calendar_write', [])}
        if not summ or len(summ) > 200:
            return 400, {'ok': False, 'why': 'summary required (1..200 characters)'}
        start, end = str(body.get('start') or '').strip(), str(body.get('end') or '').strip()
        try:
            if re.fullmatch(r'\d{4}-\d\d-\d\d', start):   # all-day event
                d0 = datetime.date.fromisoformat(start)
                d1 = datetime.date.fromisoformat(end) if re.fullmatch(r'\d{4}-\d\d-\d\d', end) else d0 + datetime.timedelta(days=1)
                if d1 <= d0:
                    d1 = d0 + datetime.timedelta(days=1)
                data = {'start_date': d0.isoformat(), 'end_date': d1.isoformat()}
            else:
                t0 = datetime.datetime.strptime(start, '%Y-%m-%d %H:%M')
                t1 = datetime.datetime.strptime(end, '%Y-%m-%d %H:%M') if end else t0 + datetime.timedelta(minutes=60)
                if t1 <= t0:
                    t1 = t0 + datetime.timedelta(minutes=60)
                data = {'start_date_time': t0.strftime('%Y-%m-%d %H:%M:%S'), 'end_date_time': t1.strftime('%Y-%m-%d %H:%M:%S')}
        except ValueError:
            return 400, {'ok': False, 'why': 'start is YYYY-MM-DD (all day) or YYYY-MM-DD HH:MM (local time)'}
        data.update({'entity_id': cal, 'summary': summ})
        for f in ('location', 'description'):
            if body.get(f):
                data[f] = str(body[f])[:500]
        st = self.stores[key]
        if not self.is_live(key) or self.ha is None:
            st.log_outbox({'kind': 'calendar_add', 'calendar': cal, 'chars': len(summ), 'mode': 'dry'})
            self.log('persona %s: [DRY] would add an event to %s' % (key, cal))
            return 200, {'ok': True, 'added': False, 'dry': True}
        try:
            self.ha.call_service('calendar', 'create_event', data)
        except Exception as ex:
            self.log('persona %s: calendar add failed (%s)' % (key, type(ex).__name__))
            return 502, {'ok': False, 'why': 'Home Assistant refused (%s)' % type(ex).__name__}
        st.log_outbox({'kind': 'calendar_add', 'calendar': cal, 'chars': len(summ), 'mode': 'live', 'ok': True})
        self.log('persona %s: event added to %s' % (key, cal))
        return 200, {'ok': True, 'added': True, 'dry': False, 'calendar': cal, 'start': data.get('start_date_time') or data.get('start_date')}

    # ---- calendar edit and delete (0.11.0, CalDAV) ----
    def cal_server(self):
        if self._caldav is None:
            o = self.opts
            if not (o.get('caldav_user') and o.get('caldav_password')):
                return None
            self._caldav = (self.caldav_factory or caldavmod.CalDAV)(o['caldav_user'], o['caldav_password'], o.get('caldav_url') or 'https://caldav.icloud.com')
        return self._caldav

    def _cal_target(self, key, body):
        """Shared checks for edit and delete. -> (error tuple | None, server, href, etag, ics, summary)."""
        cal, uid = str(body.get('calendar') or ''), str(body.get('uid') or '').strip()
        if cal not in self.cfg[key].get('calendar_write', []):
            return (403, {'ok': False, 'why': 'this persona may not change %s' % (cal or 'that calendar')}), None, None, None, None, None
        if not re.fullmatch(r'[A-Za-z0-9@._\-]{4,120}', uid):
            return (400, {'ok': False, 'why': 'uid required (from the calendar listing)'}), None, None, None, None, None
        srv = self.cal_server()
        if srv is None:
            return (503, {'ok': False, 'why': 'no calendar login is set (caldav_user / caldav_password)'}), None, None, None, None, None
        try:
            href, etag, ics = srv.find(cal, uid)
        except caldavmod.CalDAVError as e:
            return (404, {'ok': False, 'why': str(e)}), None, None, None, None, None
        summ = caldavmod.ics_unescape(caldavmod.ics_prop(ics, 'SUMMARY'))
        want = re.sub(r'\s+', ' ', str(body.get('summary_was') or '')).strip().lower()
        if not want or want != re.sub(r'\s+', ' ', summ).strip().lower():
            return (409, {'ok': False, 'why': 'name the event exactly as it is now in summary_was', 'current': summ[:200]}), None, None, None, None, None
        return None, srv, href, etag, ics, summ

    def _local_to_utc(self, text):
        t = datetime.datetime.strptime(text, '%Y-%m-%d %H:%M')
        if self.tz:
            t = t.replace(tzinfo=self.tz)
        else:
            t = t.replace(tzinfo=datetime.timezone.utc)
        return t.astimezone(datetime.timezone.utc)

    def calendar_edit(self, key, body):
        """Change ONE non-recurring event. body: calendar, uid, summary_was (its current title, must match), and any of summary, start, end, location, description.
        start / end are 'YYYY-MM-DD' (all day) or 'YYYY-MM-DD HH:MM' local. -> (code, body)."""
        err, srv, href, etag, ics, was = self._cal_target(key, body)
        if err:
            return err
        ch = {}
        try:
            for f in ('summary', 'location', 'description'):
                if f in body:
                    ch[f] = str(body[f])[:500]
            for f, k in (('start', 'dtstart'), ('end', 'dtend')):
                v = str(body.get(f) or '').strip()
                if not v:
                    continue
                ch[k] = ('date', datetime.date.fromisoformat(v)) if re.fullmatch(r'\d{4}-\d\d-\d\d', v) else ('utc', self._local_to_utc(v))
            if not ch:
                return 400, {'ok': False, 'why': 'nothing to change'}
            if 'dtstart' in ch and 'dtend' not in ch:
                return 400, {'ok': False, 'why': 'give end together with start'}
            new = caldavmod.edit_ics(ics, ch, self.now())
        except (ValueError, caldavmod.CalDAVError) as e:
            return 400, {'ok': False, 'why': str(e) if isinstance(e, caldavmod.CalDAVError) else 'start and end are YYYY-MM-DD or YYYY-MM-DD HH:MM'}
        st = self.stores[key]
        if not self.is_live(key):
            st.log_outbox({'kind': 'calendar_edit', 'calendar': body['calendar'], 'mode': 'dry'})
            return 200, {'ok': True, 'changed': False, 'dry': True}
        try:
            srv.put(href, new, etag)
        except caldavmod.CalDAVError as e:
            self.log('persona %s: calendar edit failed (%s)' % (key, e))
            return 502, {'ok': False, 'why': 'calendar server refused (%s)' % e}
        st.log_outbox({'kind': 'calendar_edit', 'calendar': body['calendar'], 'fields': sorted(ch), 'mode': 'live', 'ok': True})
        self.log('persona %s: event changed in %s (%s)' % (key, body['calendar'], ','.join(sorted(ch))))
        return 200, {'ok': True, 'changed': True, 'dry': False, 'fields': sorted(ch)}

    def calendar_delete(self, key, body):
        """Delete ONE non-recurring event. summary_was must match its current title. Not undoable. -> (code, body)."""
        err, srv, href, etag, ics, was = self._cal_target(key, body)
        if err:
            return err
        if caldavmod.is_recurring(ics):
            return 400, {'ok': False, 'why': 'recurring event: delete it in the calendar app'}
        st = self.stores[key]
        if not self.is_live(key):
            st.log_outbox({'kind': 'calendar_delete', 'calendar': body['calendar'], 'mode': 'dry'})
            return 200, {'ok': True, 'deleted': False, 'dry': True}
        try:
            srv.delete(href, etag)
        except caldavmod.CalDAVError as e:
            self.log('persona %s: calendar delete failed (%s)' % (key, e))
            return 502, {'ok': False, 'why': 'calendar server refused (%s)' % e}
        st.log_outbox({'kind': 'calendar_delete', 'calendar': body['calendar'], 'chars': len(was), 'mode': 'live', 'ok': True})
        self.log('persona %s: event deleted from %s' % (key, body['calendar']))
        return 200, {'ok': True, 'deleted': True, 'dry': False}

    # ---- where is everyone (0.12.0) ----
    @staticmethod
    def _haversine_km(a, b):
        import math
        la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
        h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
        return 6371.0 * 2 * math.asin(math.sqrt(h))

    def _loc_signals(self, key, home_ll):
        """Signals for ONE person, best first: GPS (person / device_tracker with a position) before plain home/away switches."""
        c, out = self.cfg[key], []
        ents = list(c.get('location_entities') or []) + ([self._own_entity(key)] if self._own_entity(key) else [])
        for ent in dict.fromkeys(ents):
            try:
                s = self.ha.get('states/' + ent) or {}
            except Exception:
                continue
            st, a = s.get('state'), s.get('attributes') or {}
            if st in (None, 'unknown', 'unavailable'):
                continue
            gps = ent.split('.')[0] in ('person', 'device_tracker') and a.get('latitude') is not None and a.get('longitude') is not None
            sig = {'entity': ent, 'kind': 'gps' if gps else 'presence', 'home': st in ('home', 'on'), 'state': st, 'since': s.get('last_changed')}
            if gps:
                if st not in ('home', 'not_home'):
                    sig['place'] = st
                if home_ll:
                    sig['distance_km'] = round(self._haversine_km(home_ll, (float(a['latitude']), float(a['longitude']))), 1)
                if a.get('gps_accuracy') is not None:
                    sig['accuracy_m'] = int(float(a['gps_accuracy']))
            out.append(sig)
        out.sort(key=lambda x: x['kind'] != 'gps')   # GPS first, then home/away presence as the fallback
        return out

    def fact_check(self, key, question):
        """Public facts and news only (task 634): asks ih_ai_layer `current_facts` with the assistants-only token. The question is refused
        when it looks private (household names, emails, addresses, long numbers, ids). Off when `ai_layer_facts_token` is empty.
        Plain-sentence answers on every failure; the question text is never logged. -> (code, body)"""
        words = list(self.opts.get('facts_block_words') or [])
        for k, st in self.stores.items():
            words.append(k)
            try:
                pr = st.profile()
            except Exception:
                pr = {}
            words += [str(pr.get(f) or '') for f in ('name', 'person_name')]
        words += [str(w) for pr in self.opts.get('personas') or [] for w in (pr.get('key'),)]
        r = factsmod.check(question, self.opts.get('ai_layer_url'), self.opts.get('facts_token'), words, self.opts.get('facts_sources'), opener=self.facts_ai_opener)
        self.log('persona %s: fact check %s' % (key, 'ok' if r.get('ok') else r.get('reason')))
        return 200, r

    def weather_view(self, key, days='3'):
        """The weather from the Data hub (GET <weather_url>/data/weather?days=N, bearer weather_token = this client's token in ih_data `clients`; read only, short timeout).
        Plain-sentence answers when it is off or fails; the token is never logged. -> (code, body)"""
        token, url = self.opts.get('weather_token'), self.opts.get('weather_url')
        if not (token and url):
            return 200, {'ok': False, 'available': False, 'text': 'Weather lookup is not set up yet.'}
        try:
            n = max(1, min(7, int(days)))
        except (TypeError, ValueError):
            n = 3
        req = urllib.request.Request('%s/data/weather?days=%d' % (url, n), headers={'Authorization': 'Bearer ' + token})
        try:
            with (self.weather_opener or urllib.request.urlopen)(req, timeout=WEATHER_TIMEOUT_S) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            self.log('persona %s: weather lookup refused (HTTP %s)' % (key, e.code))
            return 200, {'ok': False, 'available': False, 'text': 'The weather service refused the lookup, so I cannot check the weather right now.'}
        except Exception as e:
            ihlog.report(self.log, 'persona %s: weather lookup' % key, e)
            return 200, {'ok': False, 'available': False, 'text': 'I could not reach the weather service just now.'}
        if not isinstance(data, dict) or not isinstance(data.get('data'), dict):
            return 200, {'ok': False, 'available': False, 'text': 'The weather service gave an answer I could not read.'}
        out = {'ok': True, 'available': True, 'summary': data['data']}
        if data.get('stale'):
            out['stale'] = True
        return 200, out

    def data_topics_for(self, key):
        """The topics this persona may ask: its own `data_topics` line, else DEFAULT_DATA_TOPICS. Nothing else, whatever the hub would allow."""
        own = (self.opts.get('data_topics') or {}).get(key)
        return set(own) if own is not None else set(DEFAULT_DATA_TOPICS)

    def data_view(self, key, topic, query=None, plain=False):
        """Generic read-only lookup in the Data hub: GET <data_url>/data/<topic>[?query], bearer = THIS persona's token from data_tokens
        (one token per assistant, so a leak is traceable and revocable alone). Default deny: only topics in this persona's list (data_topics_for) are
        asked, and the query is checked against DATA_SPECS first; the hub then applies its own per-client list (client_topics) as a second lock.
        plain=True asks the hub for its short plain-text answer (?format=text) and returns it as `text`. The token, the query values and the answers are never logged
        (topic name and HTTP status only). A topic the hub does not serve gives a plain 'not available yet'. -> (code, body)"""
        topic = (topic or '').strip('/')
        if not DATA_TOPIC_RE.fullmatch(topic) or '..' in topic:
            return 400, {'ok': False, 'available': False, 'text': 'That is not a valid data topic.'}
        base = topic.split('/')[0]
        if base not in self.data_topics_for(key):
            self.log('persona %s: data lookup %s not allowed for this persona' % (key, base))
            return 200, {'ok': False, 'available': False, 'text': 'You are not allowed to look that up. Say so; do not guess the answer.'}
        token, url = (self.opts.get('data_tokens') or {}).get(key), self.opts.get('data_url')
        if not (token and url):
            return 200, {'ok': False, 'available': False, 'text': 'Data lookup is not set up for you yet.'}
        clean, err = check_data_query(base, query)
        if err:
            return 400, {'ok': False, 'available': False, 'text': err}
        items = list(clean.items())[:8] + ([('format', 'text')] if plain else [])
        qs = urllib.parse.urlencode(items)
        req = urllib.request.Request('%s/data/%s%s' % (url, topic, '?' + qs if qs else ''), headers={'Authorization': 'Bearer ' + token})
        try:
            with (self.data_opener or urllib.request.urlopen)(req, timeout=DATA_TIMEOUT_S) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            self.log('persona %s: data lookup %s refused (HTTP %s)' % (key, base, e.code))
            if e.code == 404:
                return 200, {'ok': False, 'available': False, 'text': 'That information is not available yet.'}
            if e.code == 403:
                return 200, {'ok': False, 'available': False, 'text': 'You are not allowed to look that up. Say so; do not guess the answer.'}
            if e.code == 400:
                try:
                    why = str(json.loads(e.read()).get('error') or '')[:200]
                except Exception:
                    why = ''
                return 200, {'ok': False, 'available': False, 'text': 'The data service did not accept that question' + (': ' + why if why else '') + '.'}
            return 200, {'ok': False, 'available': False, 'text': 'The data service refused the lookup.'}
        except Exception as e:
            ihlog.report(self.log, 'persona %s: data lookup %s' % (key, base), e)
            return 200, {'ok': False, 'available': False, 'text': 'I could not reach the data service just now.'}
        if plain:
            try:
                txt = raw.decode('utf-8').strip()[:2000]
            except UnicodeDecodeError:
                txt = ''
            if not txt:
                return 200, {'ok': False, 'available': False, 'text': 'The data service gave an answer I could not read.'}
            return 200, {'ok': True, 'available': True, 'text': txt}
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return 200, {'ok': False, 'available': False, 'text': 'The data service gave an answer I could not read.'}
        out = {'ok': True, 'available': True, 'data': data.get('data', data)}
        if data.get('stale'):
            out['stale'] = True
        return 200, out

    def data_topics_view(self, key):
        """The topics this persona may ask right now: its own list intersected with what the hub lists for its token (GET <data_url>/data). Names, how to ask, one-line meaning. -> (code, body)"""
        mine = self.data_topics_for(key)
        token, url = (self.opts.get('data_tokens') or {}).get(key), self.opts.get('data_url')
        if not (token and url):
            return 200, {'ok': False, 'available': False, 'text': 'Data lookup is not set up for you yet.'}
        try:
            with (self.data_opener or urllib.request.urlopen)(urllib.request.Request(url + '/data', headers={'Authorization': 'Bearer ' + token}), timeout=DATA_TIMEOUT_S) as r:
                hub = json.loads(r.read())
            listed = {t['topic']: str(t.get('description') or '')[:200] for t in hub['topics'] if isinstance(t, dict) and isinstance(t.get('topic'), str)}
        except Exception as e:
            ihlog.report(self.log, 'persona %s: data topic list' % key, e)
            return 200, {'ok': False, 'available': False, 'text': 'I could not get the list of data topics just now.'}
        rows = [{'topic': t, 'how': (DATA_SPECS.get(t) or (0, 0, ''))[2], 'about': listed[t]} for t in sorted(mine & set(listed))]
        return 200, {'ok': True, 'available': True, 'topics': rows}

    def phone_heart_view(self, key):
        """Private heart rate of THIS persona's one person, from ih_phone (GET <phone_url>/phone/<person>/latest, bearer = this persona's own token from phone_tokens).
        Only a persona with a token and not a household persona (Hearth) gets anything; ih_phone applies its own per-person token and audit as the second lock.
        Only the four heart metrics are passed on. The numbers are never logged and never sent to ih_ai_layer: the caller shows them in the private chat only.
        Logs the persona and the HTTP status only. -> (code, body)"""
        mine = (self.opts.get('phone_tokens') or {}).get(key)
        persona = next((p for p in (self.opts.get('personas') or []) if p.get('key') == key), None)
        if not mine or (persona or {}).get('household'):
            return 200, {'ok': False, 'available': False, 'text': 'Heart rate is not available to you. Say so; do not guess.'}
        person, token = mine
        req = urllib.request.Request('%s/phone/%s/latest' % (self.opts.get('phone_url') or PHONE_DEFAULT_URL, person), headers={'Authorization': 'Bearer ' + token})
        try:
            with (self.phone_opener or urllib.request.urlopen)(req, timeout=PHONE_TIMEOUT_S) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            self.log('persona %s: phone lookup refused (HTTP %s)' % (key, e.code))
            return 200, {'ok': False, 'available': False, 'text': 'Heart rate is not available right now.'}
        except Exception as e:
            ihlog.report(self.log, 'persona %s: phone lookup' % key, e)
            return 200, {'ok': False, 'available': False, 'text': 'I could not reach the phone data just now.'}
        metrics = data.get('metrics') if isinstance(data, dict) else None
        if not isinstance(metrics, dict):
            return 200, {'ok': False, 'available': False, 'text': 'The phone data gave an answer I could not read.'}
        heart = {m: metrics[m] for m in PHONE_HEART if isinstance(metrics.get(m), dict)}
        if not heart:
            return 200, {'ok': False, 'available': False, 'text': 'No heart rate readings yet.'}
        return 200, {'ok': True, 'available': True, 'private': True, 'heart': heart,
                     'note': 'Private health numbers: say them in this private chat only. Do not repeat them anywhere else, do not save them to notes or the brain, and say how old each reading is (at = unix seconds).'}

    def news_view(self, key, limit='5', unseen='0'):
        """Headlines from the ih_news add-on (GET <news_url>/stories, bearer news_token, read only: never calls /seen, so the Kindle unseen count is unchanged).
        Plain-sentence answers when off or failing; the token is never logged. -> (code, body)"""
        try:
            n = max(1, min(20, int(limit)))
        except (TypeError, ValueError):
            n = 5
        res = hearthmod.make_news_client(self.opts.get('news_url'), self.opts.get('news_token'), self.news_opener, NEWS_TIMEOUT_S)(n, str(unseen) in ('1', 'true', 'yes'))
        if not res['ok'] and res['available'] is False and 'not set up' not in res['text']:
            self.log('persona %s: news lookup failed' % key)
        return 200, res

    def whereis_view(self, key, person=None):
        """Who is where, from the ih_where add-on (GET <where_url>/where[?person=], bearer where_token, read only, short timeout).
        Everyone may ask about everyone (owner, 28 Nov). Passes ih_where's answer through unchanged (home, room, confidence, evidence, age_s, text);
        the persona must repeat the confidence and never guess. Plain-sentence answers when off or failing; the token is never logged. -> (code, body)"""
        token, url = self.opts.get('where_token'), self.opts.get('where_url')
        if not (token and url):
            return 200, {'ok': False, 'available': False, 'text': 'Who-is-where lookup is not set up yet. Say you cannot tell.'}
        person = (person or '').strip().lower()
        if person and not re.fullmatch(r'[a-z0-9_-]{1,32}', person):
            return 400, {'ok': False, 'available': False, 'text': 'That is not a valid person name.'}
        req = urllib.request.Request(url + '/where' + ('?person=' + person if person else ''), headers={'Authorization': 'Bearer ' + token})
        try:
            with (self.where_opener or urllib.request.urlopen)(req, timeout=WHERE_TIMEOUT_S) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            self.log('persona %s: where lookup refused (HTTP %s)' % (key, e.code))
            if e.code == 404:
                return 200, {'ok': False, 'available': False, 'text': 'The location service does not know that person.'}
            return 200, {'ok': False, 'available': False, 'text': 'The location service refused the lookup, so I cannot tell where anyone is right now.'}
        except Exception as e:
            ihlog.report(self.log, 'persona %s: where lookup' % key, e)
            return 200, {'ok': False, 'available': False, 'text': 'I could not reach the location service just now, so I cannot tell where anyone is.'}
        if not isinstance(data, dict):
            return 200, {'ok': False, 'available': False, 'text': 'The location service gave an answer I could not read.'}
        return 200, {'ok': True, 'available': True, 'where': data,
                     'note': "Repeat the confidence honestly ('probably the kitchen', 'room unknown'). Never guess a room. Read only: do not notify anyone because of this."}

    def where_view(self, key):
        """Where this person is (GPS if available, else home/away), who else is home, and what their calendar says about now. Read only.
        Others' details are limited to home/away. -> (code, body)"""
        if self.ha is None:
            return 503, {'ok': False, 'why': 'no Home Assistant access'}
        home_ll = None
        try:
            z = self.ha.get('states/zone.home') or {}
            home_ll = (float(z['attributes']['latitude']), float(z['attributes']['longitude']))
        except Exception:
            pass
        mine = self._loc_signals(key, home_ll)
        you = {'known': bool(mine)}
        if mine:
            b = mine[0]
            you.update({'home': b['home'], 'source': b['kind'], 'place': b.get('place'), 'distance_km': b.get('distance_km'), 'since': b.get('since'), 'signals': mine})
            if len({s['home'] for s in mine}) > 1:
                you['conflict'] = 'signals disagree: trust GPS if its accuracy is good, otherwise ask'
        others = []
        for k in self.cfg:
            if k == key:
                continue
            sig = self._loc_signals(k, home_ll)
            others.append({'who': self.stores[k].profile().get('person_name') or k, 'home': sig[0]['home'] if sig else None})
        now_ev = []
        try:
            n = self.now()
            for ent in self.cal_readable(key):
                for ev in self.ha.calendar_events(ent, n - datetime.timedelta(minutes=30), n + datetime.timedelta(hours=3)) or []:
                    s = ev.get('start') or {}
                    if 'dateTime' in s:
                        now_ev.append({'summary': str(ev.get('summary') or '')[:120], 'location': str(ev.get('location') or '')[:160], 'start': s.get('dateTime')})
        except Exception as ex:
            self.log('persona %s: where: calendar unreadable (%s)' % (key, type(ex).__name__))
        now_ev.sort(key=lambda e: e['start'])
        return 200, {'ok': True, 'you': you, 'household': others, 'calendar_now': now_ev[:8],
                     'note': 'Compare the calendar location with where they are; a mismatch is a reason to ask, not to assume. Do not tell anyone else where they are beyond home/away.'}

    def trace_reply(self, key, msg_id, reply_chars=None, reply_bytes=None):
        """Close the external Claude bridge and Discord send spans for a replied-to DM."""
        try:
            ev = next((e for e in reversed(self.stores[key].read_inbox(0, 500))
                       if e.get('type') == 'message' and str(e.get('msg_id')) == str(msg_id)), None)
            info = (ev or {}).get('trace') or {}
            tid, root, queued, started = info.get('id'), info.get('root'), info.get('queued'), float(info.get('started'))
            if not tid or not root or not queued:
                return
            now = self.clock()
            elapsed = max(0, min(3600000, int((now - started) * 1000)))
            bridge, sent = secrets.token_hex(8), secrets.token_hex(8)
            a = ihtrace.clean_attrs({'out_bytes': reply_bytes, 'chars': reply_chars}) if reply_chars is not None else {}
            reply_attrs = {'attrs': a} if a else {}
            self.trace_batch(tid, [
                {'span_id': bridge, 'parent_span_id': queued, 'component': 'claude_bridge', 'operation': 'external_processing',
                 'status': 'ok', 'reason': 'reply_received', 'started_at': started, 'duration_ms': elapsed},
                dict({'span_id': sent, 'parent_span_id': bridge, 'component': 'discord', 'operation': 'reply_sent',
                      'status': 'ok', 'reason': '', 'started_at': now, 'duration_ms': 0}, **reply_attrs)
            ])
        except Exception as e:
            ihlog.report(self.log, 'trace correlation', e)

    def typing(self, key, body=None):
        mid = (body or {}).get('msg_id')
        if mid is not None:
            if not MARK_RE.match(str(mid)):
                return 400, {'ok': False, 'why': 'msg_id must be a message id'}
            mid, now = str(mid), self.clock()
            def add(s):
                ks = [k for k in s.get('keepers', []) if k['msg_id'] != mid][-4:]
                ks.append({'msg_id': mid, 'start': now}); s['keepers'] = ks
            self.stores[key].update_state(add)
            if not self.is_live(key):
                self.log('persona %s: [DRY] would keep typing up to %d s' % (key, TYPING_MAX_S))
            return 200, {'ok': True, 'keeping': True, 'dry': not self.is_live(key)}
        if not self.is_live(key) or key not in self.discord:
            self.log('persona %s: [DRY] would show typing' % key)
            return 200, {'ok': True, 'sent': False, 'dry': True}
        try:
            self.discord[key].typing(self._channel(key))
        except DiscordError as e:
            return 502, {'ok': False, 'why': 'discord: %s' % e}
        return 200, {'ok': True, 'sent': True, 'dry': False}

    def ask(self, key, body):
        """Post a question as the persona with reaction buttons (yes / no / unsure). The user's reactions come back as 'reaction' events."""
        text = body.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > TEXT_MAX:
            return 400, {'ok': False, 'why': 'text required (1..%d characters)' % TEXT_MAX}
        opts = body.get('options')
        if opts is None:
            opts = list(ASK_EMOJI)
        if not isinstance(opts, list) or not opts or any(o not in ASK_EMOJI for o in opts):
            return 400, {'ok': False, 'why': 'options: a list of yes, no, unsure'}
        st = self.stores[key]
        auto = {'auto': True} if self._auto_reply(key, body) else {}
        if not self.is_live(key):
            st.log_outbox(dict({'kind': 'ask', 'chars': len(text), 'mode': 'dry', 'options': len(opts)}, **auto))
            self._count_out(key, 'reply')
            self.log('persona %s: [DRY] would ask %d chars with %d reactions' % (key, len(text), len(opts)))
            return 200, {'ok': True, 'sent': False, 'dry': True, 'chars': len(text)}
        if key not in self.discord:
            return 409, {'ok': False, 'why': 'no bot configured'}
        d = self.discord[key]
        with self._send_lock(key):   # 0.40.0: one path per chat; no stale check, an ask is a question the persona chose to make
            try:
                ch = self._channel(key)
                mid = None
                if body.get('buttons') is True:
                    try:
                        mid = d.send_buttons(ch, text, [(ASK_LABEL[o], BUTTON_PREFIX + o) for o in opts])
                    except (DiscordError, KeyError, TypeError) as e:
                        ihlog.report(self.log, 'persona %s: buttons (using reactions)' % key, e)
                if mid is None:   # plain ask, or the emoji fallback
                    r = d.call('POST', '/channels/%s/messages' % ch, {'content': text[:1900]})
                    mid = str(r['id'])
                    for o in opts:
                        d.react(ch, mid, ASK_EMOJI[o])
            except (DiscordError, KeyError, TypeError) as e:
                ihlog.report(self.log, 'persona %s: ask' % key, e)
                return 502, {'ok': False, 'why': 'discord error'}
        self.remember_chat(key, 'me', text, mid)
        now = self.clock()
        def add(s):
            a = [x for x in s.get('asks', []) if now - x['ts'] < ASK_KEEP_S][-(ASK_MAX - 1):]
            a.append({'msg_id': mid, 'ts': now}); s['asks'] = a
            s.pop('keepers', None)
        st.update_state(add)
        st.log_outbox(dict({'kind': 'ask', 'chars': len(text), 'mode': 'live', 'options': len(opts)}, **auto))
        self._count_out(key, 'reply')
        self.log('persona %s: asked, %d chars' % (key, len(text)))
        return 200, {'ok': True, 'sent': True, 'dry': False, 'msg_id': mid}

    def _post_own_chat(self, key, kind, chars, payload, auto):
        """0.70.0: shared send for embed and poll. Own private chat only (self._channel), dry unless the persona is live."""
        st = self.stores[key]
        if not self.is_live(key):
            st.log_outbox(dict({'kind': kind, 'chars': chars, 'mode': 'dry'}, **auto))
            self._count_out(key, 'reply')
            self.log('persona %s: [DRY] would send %s' % (key, kind))
            return 200, {'ok': True, 'sent': False, 'dry': True}
        if key not in self.discord:
            return 409, {'ok': False, 'why': 'no bot configured'}
        with self._send_lock(key):
            try:
                r = self.discord[key].call('POST', '/channels/%s/messages' % self._channel(key), payload)
                mid = str(r['id'])
            except (DiscordError, KeyError, TypeError) as e:
                ihlog.report(self.log, 'persona %s: %s' % (key, kind), e)
                return 502, {'ok': False, 'why': 'discord error'}
        said = [e.get(f) for e in payload.get('embeds') or [] for f in ('title', 'description')]
        if payload.get('poll'):
            poll = payload['poll']
            said += [poll['question']['text']] + [a['poll_media']['text'] for a in poll['answers']]
        self.remember_chat(key, 'me', '(%s) %s' % (kind, ' | '.join(str(x) for x in said if x)), mid)
        st.log_outbox(dict({'kind': kind, 'chars': chars, 'mode': 'live'}, **auto))
        self._count_out(key, 'reply')
        self.log('persona %s: sent %s' % (key, kind))
        return 200, {'ok': True, 'sent': True, 'dry': False, 'msg_id': mid}

    def embed(self, key, body):
        """0.70.0 (task 741): a rich card in the persona's own private chat. title, text, colour (hex string or int), image (https URL)."""
        title, text = body.get('title'), body.get('text')
        if not isinstance(title, str) or not title.strip() or len(title) > 256:
            return 400, {'ok': False, 'why': 'title required (1..256 characters)'}
        if text is not None and (not isinstance(text, str) or len(text) > 4000):
            return 400, {'ok': False, 'why': 'text: up to 4000 characters'}
        e = {'title': title.strip()}
        if text:
            e['description'] = text
        col = body.get('colour', body.get('color'))
        if col is not None:
            try:
                e['color'] = (int(col.lstrip('#'), 16) if isinstance(col, str) else int(col)) & 0xFFFFFF
            except (ValueError, TypeError):
                return 400, {'ok': False, 'why': 'colour: hex like 3366ff'}
        img = body.get('image')
        if img is not None:
            if not isinstance(img, str) or not img.startswith('https://') or len(img) > 500:
                return 400, {'ok': False, 'why': 'image: an https URL'}
            e['image'] = {'url': img}
        auto = {'auto': True} if self._auto_reply(key, body) else {}
        return self._post_own_chat(key, 'embed', len(title) + len(text or ''), {'embeds': [e]}, auto)

    def poll(self, key, body):
        """0.70.0 (task 741): a Discord poll in the persona's own private chat. question, answers (2..10), hours (1..168), multi."""
        q, ans = body.get('question'), body.get('answers')
        if not isinstance(q, str) or not q.strip() or len(q) > 300:
            return 400, {'ok': False, 'why': 'question required (1..300 characters)'}
        if (not isinstance(ans, list) or not 2 <= len(ans) <= 10
                or any(not isinstance(a, str) or not a.strip() or len(a) > 55 for a in ans)):
            return 400, {'ok': False, 'why': 'answers: 2 to 10 texts, each up to 55 characters'}
        hours = body.get('hours', 24)
        if isinstance(hours, bool) or not isinstance(hours, int) or not 1 <= hours <= 168:
            return 400, {'ok': False, 'why': 'hours: whole number 1..168'}
        poll = {'question': {'text': q.strip()}, 'answers': [{'poll_media': {'text': a.strip()}} for a in ans],
                'duration': hours, 'allow_multiselect': body.get('multi') is True}
        auto = {'auto': True} if self._auto_reply(key, body) else {}
        return self._post_own_chat(key, 'poll', len(q) + sum(len(a) for a in ans), {'poll': poll}, auto)

    def _post_shared(self, key, kind, title, text, body):
        """0.71.0 (task 741 part 2): a thread in the one assistants channel, or a post in the one assistants forum.
        The target comes ONLY from the add-on options (assistants_channel_id / assistants_forum_id); the caller cannot name a channel.
        Anything else is refused. Dry unless the persona is live. Visible to the server members who may see those two channels."""
        opt = 'assistants_channel_id' if kind == 'thread' else 'assistants_forum_id'
        target = str(self.opts.get(opt) or '').strip()
        if not target.isdigit():
            return 409, {'ok': False, 'why': '%s is not set' % opt}
        for k in ('channel', 'channel_id', 'forum', 'forum_id', 'thread_id'):
            if k in body:
                return 400, {'ok': False, 'why': 'the channel cannot be chosen; only the configured one is used'}
        if not isinstance(title, str) or not title.strip() or len(title) > 100:
            return 400, {'ok': False, 'why': 'title required (1..100 characters)'}
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            return 400, {'ok': False, 'why': 'text required (1..2000 characters)'}
        auto = {'auto': True} if self._auto_reply(key, body) else {}
        st = self.stores[key]
        if not self.is_live(key):
            st.log_outbox(dict({'kind': kind, 'chars': len(title) + len(text), 'mode': 'dry'}, **auto))
            self._count_out(key, 'reply')
            self.log('persona %s: [DRY] would start %s' % (key, kind))
            return 200, {'ok': True, 'sent': False, 'dry': True}
        if key not in self.discord:
            return 409, {'ok': False, 'why': 'no bot configured'}
        d = self.discord[key]
        with self._send_lock(key):
            try:
                if kind == 'thread':
                    t = d.call('POST', '/channels/%s/threads' % target, {'name': title.strip(), 'type': 11, 'auto_archive_duration': 1440})
                    tid = str(t['id'])
                    d.call('POST', '/channels/%s/messages' % tid, {'content': text})
                else:
                    t = d.call('POST', '/channels/%s/threads' % target, {'name': title.strip(), 'auto_archive_duration': 1440, 'message': {'content': text}})
                    tid = str(t['id'])
            except (DiscordError, KeyError, TypeError) as e:
                ihlog.report(self.log, 'persona %s: %s' % (key, kind), e)
                return 502, {'ok': False, 'why': 'discord error'}
        st.log_outbox(dict({'kind': kind, 'chars': len(title) + len(text), 'mode': 'live'}, **auto))
        self._count_out(key, 'reply')
        self.log('persona %s: started %s' % (key, kind))
        return 200, {'ok': True, 'sent': True, 'dry': False, 'thread_id': tid}

    def thread(self, key, body):
        """POST /persona/<key>/thread {title, text}: a public thread in the assistants channel. Never put private chat content in it."""
        return self._post_shared(key, 'thread', body.get('title'), body.get('text'), body)

    def forum_post(self, key, body):
        """POST /persona/<key>/forum {title, text}: a post in the assistants forum. Never put private chat content in it."""
        return self._post_shared(key, 'forum', body.get('title'), body.get('text'), body)

    def _shared_parents(self):
        """The configured assistants channel and forum ids: the only places a shared thread may live (0.72.0)."""
        ids = (str(self.opts.get(o) or '').strip() for o in ('assistants_channel_id', 'assistants_forum_id'))
        return [i for i in ids if i.isdigit()]

    def _find_shared_thread(self, key, thread_id, title):
        """-> (thread, None) or (None, (status, answer)). Only public threads / forum posts whose parent_id is one of the two configured channels."""
        parents = self._shared_parents()
        if not parents:
            return None, (409, {'ok': False, 'why': 'assistants_channel_id and assistants_forum_id are not set'})
        tid, want = str(thread_id or '').strip(), title.strip().casefold() if isinstance(title, str) else ''
        if bool(tid) == bool(want):
            return None, (400, {'ok': False, 'why': 'give a title or a thread_id (one of the two)'})
        if tid and not (tid.isascii() and tid.isdigit() and len(tid) <= 25):
            return None, (400, {'ok': False, 'why': 'thread_id: digits only'})
        if key not in self.discord:
            return None, (409, {'ok': False, 'why': 'no bot configured'})
        d = self.discord[key]

        def shared(t):
            return str(t.get('parent_id')) in parents and t.get('type') == 11   # 11 = public thread; a forum post is one too

        try:
            if tid:
                t = d.call('GET', '/channels/%s' % tid)
                if not shared(t):
                    return None, (403, {'ok': False, 'why': 'not a thread or post in the shared assistants channel or forum'})
                return t, None
            found, guilds = {}, set()
            for parent in parents:
                gid = str(d.call('GET', '/channels/%s' % parent)['guild_id'])
                threads = []
                if gid not in guilds:   # one list of active threads per server
                    guilds.add(gid)
                    threads += d.call('GET', '/guilds/%s/threads/active' % gid)['threads']
                threads += d.call('GET', '/channels/%s/threads/archived/public?limit=100' % parent)['threads']
                found.update((str(t['id']), t) for t in threads if shared(t))
        except (DiscordError, KeyError, TypeError, AttributeError) as e:
            ihlog.report(self.log, 'persona %s: find thread' % key, e)
            return None, (502, {'ok': False, 'why': 'discord error'})
        hits = [t for t in found.values() if str(t.get('name', '')).strip().casefold() == want]
        hits = hits or [t for t in found.values() if want in str(t.get('name', '')).casefold()]
        if len(hits) == 1:
            return hits[0], None
        newest = sorted(hits or found.values(), key=lambda t: int(t['id']), reverse=True)[:15]
        listed = '; '.join('%s [thread_id %s]' % (t.get('name'), t['id']) for t in newest) or 'none'
        if hits:
            return None, (409, {'ok': False, 'why': 'more than one title matches, use thread_id: ' + listed})
        return None, (404, {'ok': False, 'why': 'no post or thread with that title. There are: ' + listed})

    def thread_reply(self, key, body):
        """POST /persona/<key>/thread_reply {title | thread_id, text}: reply inside an existing thread or forum post of the two shared channels.
        Never put private chat content in it. Dry unless the persona is live (a dry call makes no Discord request, so the target is not looked up)."""
        for k in ('channel', 'channel_id', 'forum', 'forum_id', 'parent_id'):
            if k in body:
                return 400, {'ok': False, 'why': 'the channel cannot be chosen; only the configured ones are used'}
        title, tid, text = body.get('title'), body.get('thread_id'), body.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            return 400, {'ok': False, 'why': 'text required (1..2000 characters)'}
        if title is not None and (not isinstance(title, str) or len(title) > 100):
            return 400, {'ok': False, 'why': 'title: up to 100 characters'}
        if not (str(title or '').strip() or str(tid or '').strip()):
            return 400, {'ok': False, 'why': 'give a title or a thread_id'}
        if not self._shared_parents():
            return 409, {'ok': False, 'why': 'assistants_channel_id and assistants_forum_id are not set'}
        auto = {'auto': True} if self._auto_reply(key, body) else {}
        st = self.stores[key]
        if not self.is_live(key):
            st.log_outbox(dict({'kind': 'thread_reply', 'chars': len(text), 'mode': 'dry'}, **auto))
            self._count_out(key, 'reply')
            self.log('persona %s: [DRY] would reply in a shared thread' % key)
            return 200, {'ok': True, 'sent': False, 'dry': True}
        with self._send_lock(key):
            t, refused = self._find_shared_thread(key, tid, title)
            if refused:
                return refused
            try:
                mid = str(self.discord[key].call('POST', '/channels/%s/messages' % t['id'], {'content': text})['id'])
            except (DiscordError, KeyError, TypeError) as e:
                ihlog.report(self.log, 'persona %s: thread_reply' % key, e)
                return 502, {'ok': False, 'why': 'discord error'}
        st.log_outbox(dict({'kind': 'thread_reply', 'chars': len(text), 'mode': 'live'}, **auto))
        self._count_out(key, 'reply')
        self.log('persona %s: replied in a shared thread' % key)
        return 200, {'ok': True, 'sent': True, 'dry': False, 'thread_id': str(t['id']), 'title': t.get('name'), 'msg_id': mid}

    def thread_read(self, key, title, thread_id):
        """GET /persona/<key>/thread_read?title= | ?thread_id=: the opening message and the last 20 replies, from the two shared channels only."""
        t, refused = self._find_shared_thread(key, thread_id, title)
        if refused:
            return refused
        try:
            d, path = self.discord[key], '/channels/%s/messages' % t['id']
            first = d.call('GET', path + '?after=0&limit=1') or []
            recent = d.call('GET', path + '?limit=20') or []   # newest first
        except (DiscordError, KeyError, TypeError) as e:
            ihlog.report(self.log, 'persona %s: thread_read' % key, e)
            return 502, {'ok': False, 'why': 'discord error'}

        def plain(m, limit):
            m = m.get('referenced_message') or m if m.get('type') == 21 else m   # 21: the first line of a thread made from a message
            parts = [m.get('content') or '']
            parts += [' '.join(x for x in (e.get('title'), e.get('description')) if x) for e in m.get('embeds') or []]
            poll = m.get('poll') or {}
            if poll:
                parts.append('Poll: %s (%s)' % ((poll.get('question') or {}).get('text'),
                                                ', '.join(str((a.get('poll_media') or {}).get('text')) for a in poll.get('answers') or [])))
            a = m.get('author') or {}
            return {'author': str(a.get('global_name') or a.get('username') or '?')[:40],
                    'text': '\n'.join(p for p in parts if p)[:limit] or '(no readable text)'}

        opening = first[0] if first else None
        replies = [plain(m, 300) for m in reversed(recent) if not opening or m.get('id') != opening.get('id')]
        return 200, {'ok': True, 'thread_id': str(t['id']), 'title': t.get('name'),
                     'opening': plain(opening, 1000) if opening else None, 'replies': replies}

    def handle_click(self, key, info):
        """0.33.0: a button click arrived on the Gateway (its own thread). Answer Discord within 3 s, then queue an event.
        Only the persona's own person counts; anyone else's click is acknowledged and ignored. Nothing is logged but counts."""
        d = self.discord.get(key)
        cid = info.get('custom_id', '')
        opt = cid[len(BUTTON_PREFIX):] if cid.startswith(BUTTON_PREFIX) else None
        if d is None or not info.get('mine') or opt not in ASK_EMOJI:
            if d is not None:
                try:
                    d.answer_click(info['id'], info['token'])
                except DiscordError:
                    pass
            return False
        text = (info.get('content') or '')
        try:
            d.answer_click(info['id'], info['token'], (text + '\n\n\u2714 ' + ASK_LABEL[opt])[:1900])
        except DiscordError as e:
            ihlog.report(self.log, 'persona %s: click answer' % key, e)
            return False
        self.stores[key].append_event({'type': 'button', 'msg_id': info.get('msg_id'), 'value': opt})
        self.remember_chat(key, 'them', '(answered with a button: %s)' % opt)
        self.wake_events[key].set()
        self.log('persona %s: button tapped' % key)
        return True

    def remember_sent(self, key, text):
        """#735: keep the last few texts this persona sent, so a retry after an interrupted turn can be told what already went out."""
        now = self.clock()
        def add(s):
            r = [x for x in s.get('recent_sent', []) if now - x['ts'] < SENT_KEEP_S][-(SENT_MAX - 1):]
            r.append({'ts': now, 'text': text[:SENT_CHARS]}); s['recent_sent'] = r
        self.stores[key].update_state(add)

    def recent_sent(self, key, since):
        return [x for x in self.stores[key].state().get('recent_sent', []) if x['ts'] >= since]

    def watch_sent(self, key):
        """0.13.1: remember the message the persona's bot just sent so the person's emoji reactions on it become 'reaction' events."""
        mid = getattr(self.discord.get(key), 'last_id', None)
        if not mid:
            return
        now = self.clock()
        def add(s):
            w = [x for x in s.get('watch', []) if now - x['ts'] < WATCH_KEEP_S][-(WATCH_MAX - 1):]
            w.append({'msg_id': str(mid), 'ts': now}); s['watch'] = w
        self.stores[key].update_state(add)

    def tick_reactions(self, key):
        """Look at the reactions of the person on recent asks; new ones (and re-added ones) become 'reaction' events. -> number added."""
        if key not in self.discord:
            return 0
        st, d, uid, now = self.stores[key], self.discord[key], self.cfg[key]['user_id'], self.clock()
        s0 = st.state()
        asks = [a for a in s0.get('asks', []) if now - a['ts'] < ASK_KEEP_S]
        asks += [a for a in s0.get('watch', []) if now - a['ts'] < WATCH_KEEP_S and a['msg_id'] not in {x['msg_id'] for x in asks}]
        gifs = {x['msg_id']: x for x in s0.get('gif_sent', []) if now - x['ts'] < GIF_WATCH_S}   # 0.50.0
        asks += [{'msg_id': m, 'ts': x['ts']} for m, x in list(gifs.items())[-10:] if m not in {a['msg_id'] for a in asks}]
        if not asks or now - s0.get('react_at', 0) < self.react_every(key):
            return 0
        st.update_state(lambda s: s.__setitem__('react_at', now))
        ch = self._channel(key)
        seen, cur, added = set(s0.get('react_seen', [])), set(), 0
        for a in asks:
            m = d.call('GET', '/channels/%s/messages/%s' % (ch, a['msg_id']))
            for r in (m or {}).get('reactions', []):
                if r.get('count', 1) - (1 if r.get('me') else 0) <= 0:
                    continue
                e = r['emoji']
                name = e['name'] + (':' + e['id'] if e.get('id') else '')
                users = d.call('GET', '/channels/%s/messages/%s/reactions/%s?limit=10' % (ch, a['msg_id'], urllib.parse.quote(name))) or []
                if any(str(u.get('id')) == uid for u in users):
                    k = '%s:%s' % (a['msg_id'], name)
                    cur.add(k)
                    if k not in seen:
                        if a['msg_id'] in gifs and (e['name'] in GIF_GOOD_EMOJI or e['name'] in GIF_BAD_EMOJI):
                            self.gif_rate_message(key, a['msg_id'], 'good' if e['name'] in GIF_GOOD_EMOJI else 'bad')   # 0.50.0: a rating, not a chat event
                            continue
                        st.append_event({'type': 'reaction', 'msg_id': a['msg_id'], 'emoji': e['name']}); added += 1
                        self.remember_chat(key, 'them', '(reacted %s to your question)' % e['name'])
        st.update_state(lambda s: s.__setitem__('react_seen', sorted(cur)[-100:]))
        return added

    def tick_inbox(self, key):
        """0.24.0: post the person's new emoji reactions on the persona bot's messages to the orchestration inbox (SHADOW = log only). -> number handled."""
        if self.inbox is None or not self.inbox.ready() or not self.cfg[key].get('inbox_reactions') or key not in self.discord:
            return 0
        now = self.clock()
        if now - self.inbox_at.get(key, 0) < REACT_EVERY_S:
            return 0
        self.inbox_at[key] = now
        d, uid = self.discord[key], self.cfg[key]['user_id']
        try:
            return self.inbox.step_reactions(key, lambda path: d.call('GET', path), self._channel(key), [uid], 'dm-' + key)
        except DiscordError:
            raise
        except Exception as e:
            ihlog.report(self.log, 'persona %s: inbox events' % key, e)
            return 0

    def tick_typing(self, key):
        """Typing keepers: show typing every tick until the persona has posted after msg_id, or TYPING_MAX_S passes (then a still_waiting event)."""
        st = self.stores[key]
        ks = st.state().get('keepers', [])
        if not ks:
            return 0
        now, live, keep, done = self.clock(), self.is_live(key) and key in self.discord, [], 0
        for k in ks:
            if live:
                ch = self._channel(key)
                if any(str(m.get('author', {}).get('id')) != self.cfg[key]['user_id'] for m in self.discord[key].messages_after(ch, k['msg_id'], 20)):
                    continue   # the persona (or its bot) has answered: stop
            if now - k['start'] >= TYPING_MAX_S:
                st.append_event({'type': 'still_waiting', 'msg_id': k['msg_id']}); done += 1
                continue
            if live:
                self.discord[key].typing(self._channel(key))
            keep.append(k)
        st.update_state(lambda s: s.__setitem__('keepers', [k for k in s.get('keepers', []) if k in keep]))
        return done

    def tell(self, frm, to, body):
        """Persona-to-persona message: the ONLY cross-persona write. It hands one event to the target's own store and reads nothing of it."""
        if frm not in self.stores or to not in self.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        if frm == to:
            return 400, {'ok': False, 'why': 'cannot tell yourself'}
        if to not in self.cfg[frm]['can_tell']:
            return 403, {'ok': False, 'why': 'not allowed (can_tell)'}
        text = body.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > TELL_MAX:
            return 400, {'ok': False, 'why': 'text required (1..%d characters)' % TELL_MAX}
        day = self._day()
        def take(s):
            t = s.setdefault('tells', {})
            if t.get('day') != day:
                t.clear(); t['day'] = day
            if int(t.get(to, 0)) >= TELL_PER_DAY:
                return False
            t[to] = int(t.get(to, 0)) + 1
            return True
        if not self.stores[frm].update_state(take):
            return 429, {'ok': False, 'why': 'limit of %d a day for this pair' % TELL_PER_DAY}
        ev = {'type': 'from_persona', 'from': frm, 'text': text}
        if isinstance(body.get('kind'), str) and re.match(r'^[a-z_]{1,20}$', body['kind']):
            ev['kind'] = body['kind']
        stored = self.stores[to].append_event(ev)
        self.stores[frm].log_outbox({'kind': 'tell', 'to': to, 'chars': len(text)})
        self.log('persona %s: tell to %s, %d chars' % (frm, to, len(text)))
        return 200, {'ok': True, 'id': stored['id']}

    def event(self, key, body):
        """An add-on (e.g. ih_games) hands this persona one event for its mind to act on. Lands ONLY in this persona's own inbox. Logs type and lengths only."""
        if key not in self.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        typ, src, facts, sug = body.get('type'), body.get('source'), body.get('facts'), body.get('suggested_text')
        if typ not in EVENT_TYPES:
            return 400, {'ok': False, 'why': 'type must be one of ' + ', '.join(EVENT_TYPES)}
        if not isinstance(src, str) or not src.strip() or len(src) > EVENT_SOURCE_LEN:
            return 400, {'ok': False, 'why': 'source: text 1..%d characters' % EVENT_SOURCE_LEN}
        if not isinstance(facts, dict) or len(facts) > EVENT_FACTS_MAX:
            return 400, {'ok': False, 'why': 'facts: object with up to %d keys' % EVENT_FACTS_MAX}
        for k, v in facts.items():
            if not isinstance(k, str) or not k or len(k) > 60 or not (v is None or isinstance(v, (str, int, float, bool))):
                return 400, {'ok': False, 'why': 'facts: flat, values text/number/true-false'}
            if isinstance(v, str) and len(v) > EVENT_FACT_LEN:
                return 400, {'ok': False, 'why': 'facts: each text up to %d characters' % EVENT_FACT_LEN}
        if sug is not None and (not isinstance(sug, str) or len(sug) > EVENT_TEXT_LEN):
            return 400, {'ok': False, 'why': 'suggested_text: up to %d characters' % EVENT_TEXT_LEN}
        day = self._day()
        def take(s):
            t = s.setdefault('events_in', {})
            if t.get('day') != day:
                t.clear(); t['day'] = day
            if int(t.get(src, 0)) >= EVENT_PER_DAY:
                return False
            t[src] = int(t.get(src, 0)) + 1
            return True
        if not self.stores[key].update_state(take):
            return 429, {'ok': False, 'why': 'limit of %d a day for this source' % EVENT_PER_DAY}
        stored = self.stores[key].append_event(self._stamp_home(key, {'type': typ, 'source': src, 'facts': dict(facts), 'suggested_text': sug}))
        self.log('persona %s: event %s from %s, %d facts, %d chars' % (key, typ, src[:EVENT_SOURCE_LEN], len(facts), len(sug or '')))
        return 200, {'ok': True, 'id': stored['id']}

    def owner_message(self, key, body):
        """0.35.0 (task #410/#448): the owner's own message to a persona. Long text is split into parts; each part is handed over through event() (source owner_message), as the host assistant_tell.py did.
        Dry-run: a persona that is not live hands nothing over; the attempt is only logged (lengths, never text)."""
        if key not in self.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        evs = ownermsgmod.events(body.get('text'))
        if not evs:
            return 400, {'ok': False, 'why': 'text: 1..%d characters' % ownermsgmod.TEXT_MAX}
        chars = sum(len(s) for s, _ in evs)
        if not self.is_live(key):
            self.stores[key].log_outbox({'kind': 'owner_message', 'chars': chars, 'parts': len(evs), 'mode': 'dry'})
            self.log('persona %s: owner message (dry, not handed over), %d chars' % (key, chars))
            return 200, {'ok': True, 'sent': False, 'dry': True, 'parts': len(evs), 'chars': chars}
        ids = []
        for sug, facts in evs:
            code, r = self.event(key, {'type': 'reminder_due', 'source': 'owner_message', 'facts': facts, 'suggested_text': sug})
            if code != 200:
                if ids:
                    self.stores[key].log_outbox({'kind': 'owner_message', 'chars': chars, 'parts': len(ids), 'mode': 'live', 'ok': False})
                return code, {'ok': False, 'why': r.get('why'), 'sent_parts': len(ids), 'parts': len(evs)}
            ids.append(r['id'])
        self.remember_chat(key, 'them', body.get('text'))
        self.stores[key].log_outbox({'kind': 'owner_message', 'chars': chars, 'parts': len(evs), 'mode': 'live', 'ok': True})
        return 200, {'ok': True, 'sent': True, 'dry': False, 'parts': len(evs), 'chars': chars, 'ids': ids}

    def diary(self, key, body):
        """Assistant diary (task #566). Shared entries go to ih_brain; private ones stay in this add-on's database. Text is never logged."""
        try:
            code, out = diarymod.handle(self.adb, self.opts, key, body, self.now(), self.diary_opener)
        except assistantdb.DatabaseUnavailable:
            return 503, {'ok': False, 'why': 'database not available'}
        if code != 200:
            self.log('persona %s: diary %s refused (HTTP %s)' % (key, body.get('op') or 'add', code))
        return code, out

    def journal(self, key, body, write):
        """A persona's own journal (task #761). Entry text is never logged and never leaves this add-on."""
        if key not in self.stores or self.cfg[key].get('household'):
            return 404, {'ok': False, 'why': 'no journal for this persona'}
        try:
            code, out = journalmod.add(self.adb, key, body, self.now()) if write else journalmod.read(self.adb, key, body)
        except assistantdb.DatabaseUnavailable:
            return 503, {'ok': False, 'why': 'database not available'}
        if code != 200:
            self.log('persona %s: journal %s refused (HTTP %s)' % (key, 'add' if write else 'read', code))
        return code, out

    def inbox_add(self, key, body):
        """Persona inbox write (task #619): a private note for the brain inbox sorter, sent to ih_brain with its own narrow token.
        Limit: inboxadd.DAILY_MAX per persona per local day (429). Dry: nothing is sent, only the length is logged. Text is never logged."""
        if key not in self.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        text, bad = inboxadd.check_text(body if isinstance(body, dict) else {})
        if bad:
            return bad
        st = self.stores[key]
        now = self.now()
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        if sum(1 for t in st.outbox_stamps(('inbox_add',)) if t >= midnight) >= inboxadd.DAILY_MAX:
            return 429, {'ok': False, 'why': 'daily limit reached (%d notes a day per persona)' % inboxadd.DAILY_MAX}
        if not self.is_live(key):
            st.log_outbox({'kind': 'inbox_add', 'chars': len(text), 'mode': 'dry'})
            self.log('persona %s: [DRY] would file an inbox note (%d chars)' % (key, len(text)))
            return 200, {'ok': True, 'filed': False, 'dry': True, 'chars': len(text)}
        code, out = inboxadd.forward(self.opts, key, text, self.inbox_opener)
        st.log_outbox({'kind': 'inbox_add', 'chars': len(text), 'mode': 'live', 'ok': code == 200})
        self.log('persona %s: inbox note %s (%d chars%s)' % (key, 'filed' if code == 200 else 'refused', len(text), '' if code == 200 else ', HTTP %s' % code))
        return code, out

    def owner_messages(self, key, limit=10):
        """The last owner messages sent to this persona: time, characters, parts, mode. Never the text."""
        if key not in self.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        rows = self.stores[key].outbox_recent(('owner_message',), max(1, min(int(limit), 30)))
        return 200, {'ok': True, 'live': self.is_live(key), 'messages': [
            {k: e.get(k) for k in ('ts', 'chars', 'parts', 'mode', 'ok')} for e in rows]}

    def identity(self, key, body):
        """Change the persona's own username / avatar / server nickname. A username change is limited to 2 an hour (Discord's rule), counted per persona."""
        un, av, nick, af = body.get('username'), body.get('avatar'), body.get('nickname'), body.get('avatar_file')
        usual, clear = body.get('avatar_usual') is True, False
        if usual and (av is not None or af is not None):
            return 400, {'ok': False, 'why': 'give avatar_usual alone, without avatar or avatar_file'}
        if usual:                                   # task 776: back to the configured everyday picture
            normal = self.cfg.get(key, {}).get('avatar_normal', '')
            if not normal:
                return 400, {'ok': False, 'why': 'no usual picture is configured'}
            if normal == seasonal_avatars.CLEAR:
                clear = True
            else:
                af = normal
        if un is None and av is None and nick is None and af is None and not clear:
            return 400, {'ok': False, 'why': 'give username, avatar, avatar_file or nickname'}
        if af is not None and avatar_art.made_by(af) not in ('', key):
            return 400, {'ok': False, 'why': 'avatar_file: that picture belongs to another persona'}
        if af is not None and av is not None:
            return 400, {'ok': False, 'why': 'give avatar or avatar_file, not both'}
        selfwin = self.self_open(key)   # 0.25.0: inside a private self prompt: approved folder only, one nickname and one picture change a month
        asked = body.get('picture_source') == 'chat'     # the person asked in chat: not counted against the monthly limit of private prompts
        if selfwin and av is not None:
            return 403, {'ok': False, 'why': 'during a private prompt the picture must come from the approved folder (avatar_file)'}
        if un is not None:
            un = un.strip() if isinstance(un, str) else None
            if not un or not 2 <= len(un) <= 32 or any(b in un.lower() for b in BAD_NAME):
                return 400, {'ok': False, 'why': "username: 2..32 characters, without 'discord', '@', '#', ':' or ```"}
        raw = None
        if af is not None:
            raw, why = self.approved_avatar(af)
            if raw is None:
                return 400, {'ok': False, 'why': why}
            av = True
        if av is not None:
            try:
                if raw is None:
                    if not isinstance(av, str):
                        raise ValueError
                    raw = base64.b64decode(av.split(',', 1)[1] if av.startswith('data:') else av, validate=True)
            except (ValueError, binascii.Error, IndexError):
                return 400, {'ok': False, 'why': 'avatar: base64 PNG or JPEG data'}
            if len(raw) > AVATAR_MAX:
                return 400, {'ok': False, 'why': 'avatar: up to 1 MiB'}
            if raw[:8] == b'\x89PNG\r\n\x1a\n':
                mime = 'image/png'
            elif raw[:3] == b'\xff\xd8\xff':
                mime = 'image/jpeg'
            else:
                return 400, {'ok': False, 'why': 'avatar: must be a PNG or JPEG'}
        if nick is not None:
            nick = nick.strip() if isinstance(nick, str) else None
            if nick is None or len(nick) > 32 or any(b in nick.lower() for b in BAD_NAME):
                return 400, {'ok': False, 'why': "nickname: up to 32 characters (empty clears it), without 'discord', '@', '#', ':' or ```"}
        st, now = self.stores[key], self.clock()
        recent = [t for t in st.state().get('name_changes', []) if now - t < NAME_WINDOW_S]
        if un is not None and len(recent) >= NAME_CHANGES_PER_HOUR:
            wait = int(NAME_WINDOW_S - (now - min(recent))) + 1
            return 429, {'ok': False, 'why': 'username changes are limited to %d an hour' % NAME_CHANGES_PER_HOUR, 'retry_after': wait}
        if selfwin:
            ch = st.state().get('identity_changes') or {}
            if nick is not None and any(now - t < selfmod.CHANGE_WINDOW_S for t in ch.get('nickname', [])):
                return 429, {'ok': False, 'why': 'a private prompt may change the nickname once a month'}
            if (raw is not None or clear) and not asked and self.avatar_capped(key):
                return 429, {'ok': False, 'why': self.avatar_capped(key)}
        if (raw is not None or clear) and self.is_live(key) and self.avatar_limited(key):
            return 429, {'ok': False, 'why': 'picture changes are limited to %d an hour' % AVATAR_PER_HOUR}
        if not self.is_live(key):
            st.log_outbox({'kind': 'identity', 'mode': 'dry', 'username': len(un) if un else 0, 'avatar': len(raw) if raw else 0, 'nickname': len(nick) if nick is not None else -1})
            self.log('persona %s: [DRY] would set username (%d chars) / avatar (%d bytes) / nickname (%d chars)' % (key, len(un or ''), len(raw or b''), len(nick or '')))
            return 200, {'ok': True, 'dry': True, 'changed': []}
        if key not in self.discord:
            return 409, {'ok': False, 'why': 'no bot configured'}
        d, changed = self.discord[key], []
        try:
            if un is not None or raw is not None or clear:
                patch = {}
                if un is not None:
                    patch['username'] = un
                if raw is not None:
                    patch['avatar'] = 'data:%s;base64,%s' % (mime, base64.b64encode(raw).decode())
                if clear:
                    patch['avatar'] = None
                if raw is not None or clear:
                    self.avatar_stamp(key)
                d.call('PATCH', '/users/@me', patch)
                if un is not None:
                    st.update_state(lambda s: s.__setitem__('name_changes', recent + [now]))
                    st.merge_profile({'name': un})
                    changed.append('username')
                if raw is not None or clear:
                    changed.append('avatar')
                    if key == outfit.KEY:
                        self.outfit_picture_chosen(key)
                    if selfwin or asked:
                        self.picture_chosen(key, None if usual else af)
                    else:
                        st.update_state(lambda s: s.__setitem__('avatar_current', af or ('none' if clear else '')))
            if nick is not None:
                n = 0
                for g in d.call('GET', '/users/@me/guilds') or []:
                    d.call('PATCH', '/guilds/%s/members/@me' % g['id'], {'nick': nick or None}); n += 1
                changed.append('nickname (%d servers)' % n)
        except (DiscordError, KeyError, TypeError) as e:
            ihlog.report(self.log, 'persona %s: identity' % key, e)
            return 502, {'ok': False, 'why': 'discord error', 'changed': changed}
        st.log_outbox({'kind': 'identity', 'mode': 'live', 'changed': changed, 'private_prompt': bool(selfwin)})
        if selfwin:
            def mark(s2):
                ch2 = s2.setdefault('identity_changes', {})
                for what, given in (('nickname', nick is not None), ('avatar', (raw is not None or clear) and not asked)):
                    if given:
                        ch2[what] = [t for t in ch2.get(what, []) if now - t < selfmod.CHANGE_WINDOW_S] + [now]
            st.update_state(mark)
        self.log('persona %s: identity changed (%s)' % (key, ', '.join(changed)))
        return 200, {'ok': True, 'dry': False, 'changed': changed}

    def attachment(self, key, msg_id, n):
        """Bytes of attachment n of the person's own private message msg_id, fetched fresh (Discord CDN links expire). -> (code, bytes|dict, content type)."""
        if key not in self.discord:
            return 409, {'ok': False, 'why': 'no bot configured'}, None
        if not (msg_id.isdigit() and n.isdigit()):
            return 400, {'ok': False, 'why': 'message id and file number are numbers'}, None
        d = self.discord[key]
        try:
            m = d.call('GET', '/channels/%s/messages/%s' % (self._channel(key), msg_id)) or {}
        except DiscordError as e:
            return 502, {'ok': False, 'why': 'discord error (%s)' % e}, None
        if str(m.get('author', {}).get('id')) != self.cfg[key]['user_id']:
            return 404, {'ok': False, 'why': 'not a message from the person'}, None
        att = (m.get('attachments') or [])
        if int(n) >= min(len(att), ATTACH_MAX_N):
            return 404, {'ok': False, 'why': 'no such file'}, None
        a = att[int(n)]
        url = str(a.get('url') or '')
        if urlparse(url).scheme != 'https' or urlparse(url).hostname not in ATTACH_HOSTS:
            return 502, {'ok': False, 'why': 'unexpected file host'}, None
        if int(a.get('size') or 0) > ATTACH_MAX_BYTES:
            return 413, {'ok': False, 'why': 'file too large'}, None
        try:
            with d.opener(urllib.request.Request(url, headers={'User-Agent': 'IntelligentHomeAssistant (local, 1.0)'}), timeout=30) as r:
                data = r.read(ATTACH_MAX_BYTES + 1)
        except (urllib.error.URLError, OSError) as e:
            return 502, {'ok': False, 'why': 'download failed (%s)' % type(e).__name__}, None
        if len(data) > ATTACH_MAX_BYTES:
            return 413, {'ok': False, 'why': 'file too large'}, None
        self.log('persona %s: attachment %s/%s fetched (%d bytes)' % (key, msg_id, n, len(data)))
        return 200, data, str(a.get('content_type') or 'application/octet-stream')

    def hearth_preview(self, event):
        """Read-only: what Hearth would say now for 'armed' or 'failed' (it plays nothing and says nothing to the speaker)."""
        if self.hearth is None:
            return 404, {'ok': False, 'why': 'hearth is off'}
        if event == 'welcome':   # the Picard welcome as it would be written right now (facts + model, or the lines); nothing is spoken
            line, source = welcomemod.welcome_text(self.hearth, self.hearth.cfg['picard']['person_name'], self.now().timestamp())
            return 200, {'ok': True, 'event': event, 'text': line, 'source': source, 'facts': welcomemod.gather_facts(self.hearth, self.hearth.cfg['picard']['person_name'])}
        if event not in ('armed', 'failed'):
            return 400, {'ok': False, 'why': 'event is armed, failed or welcome'}
        h = self.hearth
        return 200, {'ok': True, 'event': event, 'awake': h.awake(), 'would_speak': event == 'failed' or h.awake(), 'check_door_first': bool(h.suspect()) and event != 'failed', 'text': h.build(event, False)}

    def status(self):
        out = {}
        for k, c in self.cfg.items():
            s = self.stores[k]
            out[k] = {'live': self.is_live(k), 'household': c.get('household', False), 'bot': k in self.discord, 'inbox': s.inbox_count(), 'outbox': s.outbox_count(),
                      'out_today': self.out_today(k), 'checkins': len(c['checkins']), 'introduced': s.profile()['introduced'],
                      'can_tell': len(c['can_tell']), 'plan': c['checkin_plan'], 'levels': dict(c['levels']), 'autonomy_level': c.get('autonomy_level', 0), 'push': self.gateways[k].state if k in self.gateways else gatewaymod.STATE_OFF, 'checkin_rules': self.checkin_rules(k)}
        return {'ok': True, 'version': VERSION, 'mode': self.opts['mode'], 'token_set': bool(self.opts['api_token']), 'db': self.adb.health(), 'db_degraded': self.adb.degraded is not None, 'personas': out}


def make_handler(app):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ct='application/json'):
            b = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body).encode()
            self.send_response(code); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(b)))
            self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(b)

        def _route(self, method):
            u = urlparse(self.path)
            parts = [p for p in u.path.split('/') if p]
            if method == 'GET' and parts == ['healthz']:
                return self._send(200, 'ok', 'text/plain')
            if method == 'GET' and parts == ['screen', 'doorbell.wav']:      # task 941: the same for the party's ding-dong
                with open(PARTY_BELL, 'rb') as f:
                    return self._send(200, f.read(), 'audio/wav')
            if method == 'GET' and parts == ['screen', 'shower-song.wav']:   # task 939: the screen's player sends no token; a fixed hummed tune, nothing private
                with open(SHOWER_SONG, 'rb') as f:
                    return self._send(200, f.read(), 'audio/wav')
            # task #737 P2: the persona's MCP toolbox, its OWN token (not the api token); <key>_parcel is the small one of a parcel turn
            if len(parts) == 2 and parts[0] == 'mcp' and (parts[1] in app.stores or (parts[1].endswith(parcels.TOOL_KEY) and parts[1][:-len(parcels.TOOL_KEY)] in app.stores)):
                if not mcp_toolbox.token_ok(app.opts['api_token'], parts[1], self.headers.get('Authorization')):
                    return self._send(401, {'ok': False, 'why': 'bearer token required'})
                if os.path.exists(os.path.join(os.environ.get('IHP_DATA', '/data'), 'STOP')):
                    return self._send(503, {'ok': False, 'why': 'STOP file present'})
                if method != 'POST':
                    return self._send(405, {'ok': False, 'why': 'POST only'})
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    msg = json.loads(self.rfile.read(n) or b'{}') if n <= 65536 else None
                except ValueError:
                    msg = None
                code, ans = app.toolbox.handle(parts[1], msg)
                return self._send(code, ans if ans is not None else '', 'application/json')
            if method == 'GET' and parts[:2] == ['screen', 'card']:   # task 954: the pictures she keeps on the screen's TF card
                stok, h = app.opts.get('screen_token') or '', self.headers.get('Authorization') or ''
                if not stok or not h.startswith('Bearer ') or not hmac.compare_digest(h[7:].strip().encode(), stok.encode()):
                    return self._send(401, {'ok': False, 'why': 'bearer token required'})
                root = os.path.join(app.data_dir, 'screen_card')
                if parts[2:] == ['manifest.txt']:
                    text = screen_card.manifest(root)
                    return self._send(200, text, 'text/plain; charset=utf-8') if text else self._send(404, {'ok': False, 'why': 'no pictures yet'})
                if parts[2:] == ['moves.json']:
                    got = screen_card.moves(root)
                    return self._send(200, got, 'application/octet-stream') if got else self._send(404, {'ok': False, 'why': 'no movements'})
                if len(parts) == 4 and parts[2] == 'sounds' and parts[3].endswith('.wav'):   # task 961
                    got = screen_card.sound(root, parts[3][:-4])
                    return self._send(200, got, 'audio/wav') if got else self._send(404, {'ok': False, 'why': 'no such sound'})
                got = screen_card.read(root, '%s/%s' % (parts[2], parts[3][:-4])) if len(parts) == 4 and parts[3].endswith('.bin') else None
                return self._send(200, got, 'application/octet-stream') if got else self._send(404, {'ok': False, 'why': 'no such picture'})
            outfit_route = parts == ['screen', 'outfit'] or (parts[:2] == ['screen', 'outfit'] and len(parts) == 3 and parts[2] in [n + '.png' for n in outfit.LAYERS])
            if method == 'GET' and (outfit_route or (parts[:2] == ['screen', 'place'] and len(parts) == 3) or parts in (['screen', 'job'], ['screen', 'journal'], ['screen', 'face'], ['screen', 'face', 'info'], ['screen', 'moves'], ['screen', 'health'], ['screen', 'travel'])):   # tasks 760/776/877/879: Clara's screen; its own read-only token, her journal, current picture, saved outfit and movements only
                stok, h = app.opts.get('screen_token') or '', self.headers.get('Authorization') or ''
                if not stok or not h.startswith('Bearer ') or not hmac.compare_digest(h[7:].strip().encode(), stok.encode()):
                    return self._send(401, {'ok': False, 'why': 'bearer token required'})
                if parts[1] == 'outfit':
                    if outfit.KEY not in app.stores:
                        return self._send(404, {'ok': False, 'why': 'no outfit'})
                    got = app.screen_outfit.info() if len(parts) == 2 else app.screen_outfit.png(parts[2][:-4])
                    if not got:
                        return self._send(404, {'ok': False, 'why': 'no outfit'})
                    return self._send(200, got) if len(parts) == 2 else self._send(200, got, 'image/png')
                if parts[1] == 'place':   # task 915: a place picture that is not stored in the screen's flash
                    small = parse_qs(u.query).get('v') == ['2']
                    if parts[2] == 'now':   # task 920: which picture applies where she is now, and for a scene where her head goes ('' = her own room)
                        got = app.party_name() if small else ''   # task 941: guests in her room
                        if got:
                            return self._send(200, got, ct='text/plain; charset=utf-8')
                        return self._send(200, place_picture.answer(place_picture.under_sky(app.world_place(), *sky_picture.now(app.ha)),
                                                                   small), ct='text/plain; charset=utf-8')
                    if party.LOOP_RE.fullmatch(parts[2]):   # task 955: guests who move
                        got = app.party_loop(parts[2])
                        if not got:
                            return self._send(404, {'ok': False, 'why': 'it stays still'})
                        return self._send(200, got, ct='text/plain; charset=utf-8') if parts[2].endswith('.txt') else self._send(200, got, 'image/png')
                    if parts[2].endswith('-loop.txt'):   # where the moving parts of an imported picture are
                        text = place_picture.loop_text(parts[2])
                        return self._send(200, text, ct='text/plain; charset=utf-8') if text else self._send(404, {'ok': False, 'why': 'it stays still'})
                    if party.FILE_RE.fullmatch(parts[2]):
                        pic = app.party_png(parts[2])
                        return self._send(200, pic, 'image/png') if pic else self._send(404, {'ok': False, 'why': 'no such place'})
                    make = scene_motion.png if parts[2].endswith('-motion.png') else place_picture.png   # task 935: moving scenery
                    pic = make(parts[2], app.screen_wear(parts[2]))
                    return self._send(200, pic, 'image/png') if pic else self._send(404, {'ok': False, 'why': 'no such place'})
                if parts[1] == 'health':   # task 909: where she is -> cold, wet and what to wear
                    q = parse_qs(u.query)
                    got = app.feelings_look((q.get('place') or [''])[0], (q.get('asleep') or ['0'])[0] == '1')
                    return self._send(200, got) if got else self._send(404, {'ok': False, 'why': 'nothing to say'})
                if parts[1] == 'job':   # task 928: the shop she is on shift in ('' when not), for her job animations
                    return self._send(200, place_picture.world.slug(app.world_on_shift()), ct='text/plain; charset=utf-8')
                if parts[1] == 'travel':   # task 918: is she on the way somewhere, and how ('' when not)
                    return self._send(200, app.world_travel(), ct='text/plain; charset=utf-8')
                if parts[1] == 'moves':
                    return self._send(200, json.dumps(screen_moves.answer(app), separators=(',', ':')))   # compact: the screen's buffer is 8 KB
                if parts[1] == 'face':
                    if screen_face.KEY not in app.stores:
                        return self._send(404, {'ok': False, 'why': 'no picture'})
                    if len(parts) == 3:
                        return self._send(200, screen_face.info(app))
                    pic = screen_face.png(app, AVATAR_MAX)
                    return self._send(200, pic, 'image/png') if pic else self._send(404, {'ok': False, 'why': 'no picture'})
                try:
                    idx = max(0, min(50, int((parse_qs(u.query).get('n') or ['0'])[0])))
                except ValueError:
                    idx = 0
                return self._send(*voicechat.screen_journal(app, idx), ct='text/plain; charset=utf-8')
            if not app.authed(self.headers.get('Authorization')):
                return self._send(401, {'ok': False, 'why': 'bearer token required'})
            if os.path.exists(os.path.join(os.environ.get('IHP_DATA', '/data'), 'STOP')):
                return self._send(503, {'ok': False, 'why': 'STOP file present'})
            if method == 'POST' and parts == ['voice', 'ask']:   # task 760: spoken chat from a house screen; waits for the persona's voice_reply
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    vb = json.loads(self.rfile.read(n) or b'{}') if n <= 8192 else {}
                except ValueError:
                    vb = {}
                return self._send(*app.voice.ask(vb))
            if method == 'POST' and parts == ['persona', 'clara', 'feelings']:   # task 909: try a cold out
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    cb = json.loads(self.rfile.read(n) or b'{}') if 0 < n <= 1024 else None
                except ValueError:
                    cb = None
                return self._send(*app.feelings_set(cb if isinstance(cb, dict) else None))
            if method == 'POST' and parts in (['screen', 'moves'], ['screen', 'moves', 'delete']):   # task 877: save or remove a movement
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    mb = json.loads(self.rfile.read(n) or b'{}') if n <= 16384 else None
                except ValueError:
                    mb = None
                if not isinstance(mb, dict):
                    return self._send(400, {'ok': False, 'why': 'a JSON object of at most 16 KB is needed'})
                if len(parts) == 3:
                    return self._send(*screen_moves.delete(app, mb.get('name')))
                return self._send(*screen_moves.save(app, mb))
            if method == 'POST' and parts == ['screen', 'card']:   # task 954: the owner's build script loads the card pictures (api token)
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    cb = json.loads(self.rfile.read(n) or b'{}') if 0 < n <= MAX_BODY else None
                except ValueError:
                    cb = None
                return self._send(*screen_card.change(os.path.join(app.data_dir, 'screen_card'), cb))
            if method == 'GET' and parts == ['status']:
                return self._send(200, app.status())
            if method == 'GET' and parts == ['hearth', 'preview']:
                return self._send(*app.hearth_preview((parse_qs(u.query).get('event') or ['armed'])[0]))
            if method == 'GET' and parts == ['gif', 'ratings']:
                return self._send(*app.gif_ratings())
            if method == 'POST' and len(parts) == 3 and parts[0] == 'gif' and parts[2] == 'verdict':
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    gb = json.loads(self.rfile.read(n) or b'{}') if n <= 4096 else {}
                except ValueError:
                    gb = {}
                return self._send(*app.gif_verdict_set(parts[1], str((gb or {}).get('verdict', ''))))
            if method == 'POST' and parts == ['tuning', 'import_levels']:   # task #636: move option levels / host levels into the database
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    lb = json.loads(self.rfile.read(n) or b'{}') if n <= 20000 else {}
                except ValueError:
                    lb = {}
                return self._send(*app.levels_import(lb))
            if method == 'POST' and parts == ['tuning', 'import']:   # one-time copy of persona_levels.json and persona_calibration.json from the Pi
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    ib = json.loads(self.rfile.read(n) or b'{}') if n <= 200000 else {}
                except ValueError:
                    ib = {}
                app.tuning.import_files((ib or {}).get('overrides'), (ib or {}).get('calibration'))
                return self._send(200, {'ok': True})
            # task 941: <chat>_town is the town lane of that chat: its own executor, so a game turn never holds up a reply
            if len(parts) >= 3 and parts[0] == 'persona' and parts[1].endswith(town.LANE) and parts[1][:-len(town.LANE)] in app.stores:
                base = parts[1][:-len(town.LANE)]
                if method == 'GET' and parts[2:] == ['mcp_config']:
                    box = base + parcels.TOOL_KEY if (app.work.state(parts[1]).get('inflight') or {}).get('restrict') else base
                    return self._send(200, {'ok': True, 'path': '/mcp/%s' % box, 'token': mcp_toolbox.persona_token(app.opts['api_token'], box)})
                if method == 'POST' and len(parts) == 4 and parts[2] == 'work' and parts[3] in ('claim', 'result'):
                    try:
                        n = int(self.headers.get('Content-Length') or 0)
                        tb = json.loads(self.rfile.read(n) or b'{}') if n <= 20000 else {}
                    except ValueError:
                        tb = {}
                    return self._send(*{'claim': app.work.town_claim, 'result': app.work.town_result}[parts[3]](base, tb))
                return self._send(404, {'ok': False})
            if len(parts) < 3 or parts[0] != 'persona' or parts[1] not in app.stores:
                return self._send(404, {'ok': False})
            key, act = parts[1], parts[2]
            if method == 'GET' and act == 'inbox' and len(parts) == 3:
                q = parse_qs(u.query)
                try:
                    after = int(q.get('after', ['0'])[0]); limit = int(q.get('limit', ['100'])[0])
                except ValueError:
                    return self._send(400, {'ok': False, 'why': 'after and limit are numbers'})
                return self._send(200, {'ok': True, 'events': app.stores[key].read_inbox(after, limit)})
            if method == 'GET' and act == 'levels' and len(parts) == 3:
                return self._send(*app.levels_view(key))
            if method == 'GET' and act == 'plan' and len(parts) == 3:
                return self._send(200, app.plan_view(key))
            if method == 'GET' and act == 'owner_messages' and len(parts) == 3:
                return self._send(*app.owner_messages(key))
            if method == 'GET' and act == 'reminders' and len(parts) == 3:
                return self._send(*app.remind_list(key))
            if method == 'GET' and act == 'attachment' and len(parts) == 5:
                code, body, ct = app.attachment(key, parts[3], parts[4])
                if code != 200:
                    return self._send(code, body)
                self.send_response(200); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)
                return
            if method == 'GET' and act == 'calendar' and len(parts) == 3:
                q = parse_qs(u.query)
                return self._send(*app.calendar_view(key, (q.get('days') or ['14'])[0], (q.get('start') or [None])[0]))
            if method == 'POST' and act == 'fact_check' and len(parts) == 3:
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    fb = json.loads(self.rfile.read(n) or b'{}') if n <= 4096 else {}
                except ValueError:
                    fb = {}
                return self._send(*app.fact_check(key, (fb if isinstance(fb, dict) else {}).get('question')))
            if method == 'GET' and act == 'weather' and len(parts) == 3:
                return self._send(*app.weather_view(key, (parse_qs(u.query).get('days') or ['3'])[0]))
            if method == 'GET' and act == 'data' and len(parts) == 3:
                return self._send(*app.data_topics_view(key))
            if method == 'GET' and act == 'data' and len(parts) >= 4:
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                return self._send(*app.data_view(key, '/'.join(parts[3:]), q, plain=q.get('format') == 'text'))
            if method == 'GET' and act == 'phone' and len(parts) == 4 and parts[3] == 'heart':
                return self._send(*app.phone_heart_view(key))
            if method == 'GET' and act == 'news' and len(parts) == 3:
                q = parse_qs(u.query)
                return self._send(*app.news_view(key, (q.get('limit') or ['5'])[0], (q.get('unseen') or ['0'])[0]))
            if method == 'GET' and act == 'whereis' and len(parts) == 3:
                return self._send(*app.whereis_view(key, (parse_qs(u.query).get('person') or [''])[0]))
            if method == 'GET' and act == 'where' and len(parts) == 3:
                return self._send(*app.where_view(key))
            if method == 'GET' and act == 'thread_read' and len(parts) == 3:
                q = parse_qs(u.query)
                return self._send(*app.thread_read(key, (q.get('title') or [''])[0], (q.get('thread_id') or [''])[0]))
            if method == 'GET' and act == 'diary' and len(parts) == 3:
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                q['op'] = 'read'
                return self._send(*app.diary(key, q))
            if method == 'GET' and act == 'parcels' and len(parts) == 3 and key == 'clara':
                return self._send(*app.parcel_list())
            if method == 'GET' and act == 'world' and len(parts) == 3 and key == 'clara':   # task 922: the map on the add-on page
                return self._send(200, app.world_map())
            if method == 'GET' and act == 'journal' and len(parts) == 3:
                return self._send(*app.journal(key, {k: v[0] for k, v in parse_qs(u.query).items()}, False))
            if method == 'GET' and act == 'work' and len(parts) == 4 and parts[3] == 'state':   # for a rollback to the old runner: where the add-on got to
                st = app.work.state(key)
                return self._send(200, {'ok': True, 'cursor': st.get('cursor'), 'sid': st.get('sid'), 'context_tokens': st.get('context_tokens')})
            if method == 'GET' and act == 'mcp_config' and len(parts) == 3:   # for the host executor: where this persona's toolbox is and its token
                return self._send(200, {'ok': True, 'path': '/mcp/%s' % key, 'token': mcp_toolbox.persona_token(app.opts['api_token'], key)})
            if method == 'GET' and act == 'note' and len(parts) == 3:
                return self._send(*app.note_read(key, (parse_qs(u.query).get('part') or ['all'])[0]))
            if method == 'GET' and act == 'behaviour' and len(parts) == 3:
                return self._send(200, app.behaviour(key))
            if method == 'GET' and act == 'setup' and len(parts) == 3:   # task #732: the setup prompt lives here; the host passes only what it alone knows
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                return self._send(200, {'ok': True, 'text': persona_prompt.setup_text(key, q.get('owner') or key, q.get('bridge') or 'assistant_bridge.py',
                                                                                     q.get('mailnote', '')[:3000], q.get('voicenote', '')[:3000])})
            if method == 'GET' and act == 'avatar' and len(parts) == 3:   # task 776: the picture last set from here, as bytes
                pic = app.avatar_current(key)
                if not pic:
                    return self._send(404, {'ok': False, 'why': 'no picture'})
                return self._send(200, pic[0], pic[1])
            if method == 'GET' and act == 'selflog' and len(parts) == 3:
                return self._send(*app.self_log_view(key))
            if method == 'GET' and act in ('asked', 'tastes') and len(parts) == 3:
                return self._send(*app.asked_view(key))
            if method == 'GET' and act == 'profile' and len(parts) == 3:
                return self._send(200, {'ok': True, 'profile': app.stores[key].profile()})
            if method == 'GET' and act == 'usage_texts' and len(parts) == 3:
                return self._send(*app.usage_texts_view(key))
            if method == 'GET' and act == 'questions' and len(parts) == 3:
                return self._send(*app.questions_view((parse_qs(u.query).get('status') or [''])[0]))
            if method == 'GET' and act == 'orders' and len(parts) == 3:
                return self._send(*app.orders_view((parse_qs(u.query).get('open') or ['0'])[0] == '1'))
            if method == 'GET' and act == 'checkin_rules' and len(parts) == 3:
                return self._send(*app.checkin_rules_view(key))
            if method != 'POST':
                return self._send(404, {'ok': False})
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = -1
            if n < 0 or n > (parcelfiles.BODY_MAX if act == 'parcels' else MAX_BODY):
                return self._send(413, {'ok': False, 'why': 'body too large'})
            try:
                body = json.loads(self.rfile.read(n) or b'{}')
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self._send(400, {'ok': False, 'why': 'JSON object required'})
            if act == 'reply' and len(parts) == 3:
                return self._send(*app.reply(key, body))
            if act == 'complete' and len(parts) == 3:
                return self._send(*app.complete_message(key, body))
            if act == 'calendar' and len(parts) == 4 and parts[3] == 'add':
                return self._send(*app.calendar_add(key, body))
            if act == 'calendar' and len(parts) == 4 and parts[3] == 'edit':
                return self._send(*app.calendar_edit(key, body))
            if act == 'calendar' and len(parts) == 4 and parts[3] == 'delete':
                return self._send(*app.calendar_delete(key, body))
            if act == 'usage_texts' and len(parts) == 3:
                return self._send(*app.usage_texts_set(key, body))
            if act == 'checkin_rules' and len(parts) == 3:
                return self._send(*app.checkin_rules_set(key, body))
            if act == 'typing' and len(parts) == 3:
                return self._send(*app.typing(key, body))
            if act == 'ask' and len(parts) == 3:
                return self._send(*app.ask(key, body))
            if act == 'embed' and len(parts) == 3:
                return self._send(*app.embed(key, body))
            if act == 'poll' and len(parts) == 3:
                return self._send(*app.poll(key, body))
            if act == 'thread' and len(parts) == 3:
                return self._send(*app.thread(key, body))
            if act == 'forum' and len(parts) == 3:
                return self._send(*app.forum_post(key, body))
            if act == 'thread_reply' and len(parts) == 3:
                return self._send(*app.thread_reply(key, body))
            if act == 'selfdone' and len(parts) == 3:
                return self._send(*app.selfdone(key, body))
            if act == 'asked' and len(parts) == 3:
                return self._send(*app.asked_add(key, body))
            if act == 'taste' and len(parts) == 3:
                return self._send(*app.taste_set(key, body))
            if act == 'discovery' and len(parts) == 3:
                return self._send(*app.discovery_set(key, body))
            if act == 'identity' and len(parts) == 3:
                return self._send(*app.identity(key, body))
            if act == 'event' and len(parts) == 3:
                return self._send(*app.event(key, body))
            if act == 'owner_message' and len(parts) == 3:
                return self._send(*app.owner_message(key, body))
            if act == 'journal' and len(parts) == 3:
                return self._send(*app.journal(key, body, True))
            if act == 'diary' and len(parts) == 3:
                return self._send(*app.diary(key, body))
            if act == 'inbox_add' and len(parts) == 3:
                return self._send(*app.inbox_add(key, body))
            if act == 'remind' and len(parts) == 3:
                return self._send(*app.remind_add(key, body))
            if act == 'remind' and len(parts) == 4 and parts[3] == 'cancel':
                return self._send(*app.remind_cancel(key, body))
            if act == 'lease' and len(parts) == 3:
                return self._send(*app.lease(key, body))
            if act == 'work' and len(parts) == 4 and parts[3] in ('claim', 'result', 'compact'):
                return self._send(*{'claim': app.work.claim, 'result': app.work.result, 'compact': app.work.compact_result}[parts[3]](key, body))
            if act == 'parcels' and len(parts) == 3 and key == 'clara':
                return self._send(*app.parcel_send(body))
            if act == 'party' and len(parts) == 3 and key == 'clara':   # task 941: guests on her screen (api token)
                return self._send(*app.party_set(body))
            if act == 'world' and len(parts) == 3 and key == 'clara':   # the add-on page: the owner's places and links
                return self._send(*app.world_map_change(body))
            if act == 'handoff_result' and len(parts) == 3:
                return self._send(*app.work.results_add(key, body))
            if act == 'work' and len(parts) == 4 and parts[3] == 'cursor':
                try:
                    app.work.set_cursor(key, int((body or {}).get('cursor')), (body or {}).get('sid')); return self._send(200, {'ok': True})
                except (TypeError, ValueError):
                    return self._send(400, {'ok': False, 'why': 'cursor is a number'})
            if act == 'calibration_asked' and len(parts) == 3:
                ok = app.tuning.mark_asked(key, str((body or {}).get('setting') or '')) if isinstance(body, dict) else False
                return self._send(200 if ok else 400, {'ok': ok})
            if act == 'note' and len(parts) == 3:
                return self._send(*app.note_write(key, body, 'append'))
            if act == 'note' and len(parts) == 4 and parts[3] == 'import':
                return self._send(*app.note_write(key, body, 'import'))
            if act == 'levels' and len(parts) == 3:
                return self._send(*app.levels_set(key, body))
            if act == 'checkin_offer' and len(parts) == 3:
                return self._send(*app.checkin_offer(key, body))
            if act == 'plan' and len(parts) == 4 and parts[3] == 'rebuild':
                return self._send(*app.plan_rebuild(key))
            if act == 'questions' and len(parts) == 3:
                return self._send(*app.questions_set(body))
            if act == 'orders' and len(parts) == 3:
                return self._send(*app.orders_set(body))
            if act == 'agree' and len(parts) == 3:
                return self._send(*app.agree(key, body))
            if act == 'agree' and len(parts) == 4 and parts[3] == 'remove':
                return self._send(*app.unagree(key, body))
            if act == 'tell' and len(parts) == 4:
                return self._send(*app.tell(key, parts[3], body))
            if act == 'character' and len(parts) == 4 and parts[3] == 'import':   # task 861: the owner's one-off load of the art (api token)
                try:
                    return self._send(200, {'ok': True, 'parts': app.character.import_bundle(key, body)})
                except charmod.CharacterError as e:
                    return self._send(400, {'ok': False, 'why': str(e)})
            if act == 'character' and len(parts) == 4 and parts[3] == 'shop':   # task 879: send her shopping now (api token)
                return self._send(*app.shop_now(key))
            if act == 'profile' and len(parts) == 3:
                try:
                    prof, ign = app.stores[key].merge_profile(body)
                except StoreError as e:
                    return self._send(400, {'ok': False, 'why': str(e)})
                return self._send(200, {'ok': True, 'profile': prof, 'ignored': ign})
            self._send(404, {'ok': False})

        def do_GET(self):
            self._route('GET')

        def do_POST(self):
            self._route('POST')

        def log_message(self, *a):
            pass
    return H


def worker(app, key):
    while True:
        try:
            app.tick(key)
        except Exception as e:
            ihlog.report(app.log, 'persona %s: tick' % key, e)
        app.wait_tick(key)


def follow_broker(app, link, every=60, sleep=time.sleep):
    """Keep the broker answers current; the clients are rebuilt only when something changed."""
    last = {k: app.opts.get(k) for k in link.own}
    while True:
        sleep(every)
        try:
            link.refresh()
            now = {k: app.opts.get(k) for k in link.own}
            if now != last:
                app.apply_links()
                last = now
        except Exception as e:
            ihlog.report(app.log, 'broker refresh', e)


def main():
    opts, problems = load_options(os.environ.get('IHP_OPTIONS', '/data/options.json'))
    secrets = [opts['api_token'], opts.get('screen_token', ''), opts['speaker_token'], opts['weather_token'], *opts['data_tokens'].values(), *[t for _, t in opts['phone_tokens'].values()], opts['news_token'], opts['where_token'], opts['brain_token'], opts['inbox_add_token'], opts['brain_persona_token'], opts['email_token'], opts['serper_key'], opts['facts_token'], opts['jobs_token'], opts['health_token'], opts['games_token'], opts['facts_key'], opts.get('giphy_api_key', ''), opts.get('caldav_password', ''), opts['cooking_token']] + [p['bot_token'] for p in opts['personas']] + [p['user_id'] for p in opts['personas']]
    lg = logging.getLogger('ih_assistant'); lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__); sh.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S')); lg.addHandler(sh)
    log = ihlog.Logger(lg.info, [s for s in secrets + [opts['broker_key']] if len(s) >= 4])
    def scrub_too(value):
        if len(value) >= 4 and value not in log.secrets:
            log.secrets.append(value)
    link = brokerlookup.Lookup(opts, log, remember=scrub_too)
    link.refresh()      # updates opts in place before anything is built: broker first, own options as fallback
    tz = None
    try:
        import zoneinfo
        tz = zoneinfo.ZoneInfo(opts['timezone'])
    except Exception:
        log('timezone %s not available: using UTC' % opts['timezone'])
    for p in problems:
        log('option problem: ' + p)
    app = Assistant(opts, os.environ.get('IHP_DATA', '/data'), log, tz=tz, ha=ihha.HA())
    app.toolbox = mcp_toolbox.Toolbox(app, os.environ.get('IHP_PORT', '8830'))
    ihlog.startup(log, 'ih_assistant', VERSION, mode=opts['mode'], personas='%d (%s)' % (len(opts['personas']), ', '.join('%s=%s' % (k, 'live' if app.is_live(k) else 'dry') for k in app.cfg)),
                  api='token set' if opts['api_token'] else 'token NOT set (all requests refused)')
    for k in app.cfg:
        w = app.cap_warning(k)
        if w:
            log('option problem: ' + w)
        threading.Thread(target=worker, args=(app, k), daemon=True).start()
    app.adb.start_maintenance(opts['timezone'])   # nightly snapshot + restore check + trash purge
    app.start_gateways()
    app.start_hearth()
    if link.configured:
        threading.Thread(target=follow_broker, args=(app, link), daemon=True).start()
    def on_term(signum, frame):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, on_term)   # Supervisor stop: leave serve_forever so the gateways close cleanly
    try:
        ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('IHP_PORT', '8830'))), make_handler(app)).serve_forever()
    finally:
        app.stop_gateways()


if __name__ == '__main__':
    main()
