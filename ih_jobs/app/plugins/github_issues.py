"""github_issues: every 15 minutes, turn each NEW open issue of a public GitHub repository into an IH Task, then mark the issue ("Tracked as IH Task #N" + label ih-task).
Built for the review feedback that Muse (Meta AI) raises as issues on the public Intelligent-Home repo.
Rules:
  - The repo is PUBLIC: the comment on GitHub holds only the task number. Task text (title, issue URL, issue body) goes to the Tasks add-on only.
  - Pull requests are skipped. Closed issues are never listed, so they are never touched.
  - Only issues from listed authors are imported (allowed_authors); others are not touched, only counted in the log.
  - An open issue is skipped when it has the label ih-task, a comment containing 'IH Task #N', or a row in the plugin's own table (dedupe by issue number).
  - The row issue -> task is written BEFORE the comment and label. If one of those fails, the next run retries only that part.
  - Dry (the default): reads GitHub (public, read-only), logs what it would do, writes nothing to GitHub, the Tasks add-on or the table (except the one seed row).
  - Seed: issue 439 -> task 500 (already tracked by hand). On the first live run it gets its comment and label.
Settings (JSON in plugins[].settings); defaults in brackets:
  repo [Jarvichi/Intelligent-Home], allowed_authors [empty = the owner part of repo], label [ih-task], due_days [7], max_new [5] (new tasks per run), minutes [15], seed [{"439": 500}],
  github_api [https://api.github.com], tasks_url [empty = the option tasks_url, else the Tasks add-on on the add-on network]
Options: github_token (needs issues write on the repo; REPLACE_ME until set), tasks_token (the Tasks add-on worker token).
Table: /data/github_issues/ih.db, table issue_links(issue, task, title, created_at, commented, labeled). No secrets in it."""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from ihlib import db as ihdb

NAME = 'github_issues'
SCHEDULE = {'kind': 'every', 'minutes': 15}
DEFAULTS = {'repo': 'Jarvichi/Intelligent-Home', 'allowed_authors': '', 'label': 'ih-task', 'due_days': 7, 'max_new': 5, 'minutes': 15, 'seed': {'439': 500},
            'github_api': 'https://api.github.com', 'tasks_url': ''}
DEFAULT_TASKS_URL = 'http://32c8114c-ih-tasks:8818'
PLACEHOLDER = 'REPLACE_ME'
LABEL_COLOR = '0e8a16'
TRACKED_RE = re.compile(r'IH Task #(\d+)')
ADDON_RE = re.compile(r'\b(ih_[a-z0-9_]+)\b')
MAX_PAGES = 5
MAX_BODY = 15000

MIGRATIONS = [(1, 'CREATE TABLE issue_links(issue INTEGER PRIMARY KEY, task INTEGER NOT NULL, title TEXT NOT NULL DEFAULT "", '
                  'created_at TEXT NOT NULL, commented INTEGER NOT NULL DEFAULT 0, labeled INTEGER NOT NULL DEFAULT 0)')]


class ApiError(Exception):
    pass


def db_path(folder):
    return os.path.join(folder, 'ih.db')


def open_db(folder, now_iso, seed=None):
    os.makedirs(folder, exist_ok=True)
    d = ihdb.open(db_path(folder), MIGRATIONS)
    with d.tx() as con:
        for issue, task in (seed or {}).items():
            con.execute('INSERT OR IGNORE INTO issue_links(issue, task, title, created_at) VALUES (?,?,?,?)', (int(issue), int(task), 'seeded', now_iso))
    return d


def read_links(folder):
    """Rows for the page, newest issue first. Read-only; [] when there is no table yet."""
    import sqlite3
    try:
        con = sqlite3.connect('file:%s?mode=ro' % db_path(folder), uri=True)
        try:
            rows = con.execute('SELECT issue, task, commented, labeled FROM issue_links ORDER BY issue DESC LIMIT 200').fetchall()
        finally:
            con.close()
    except Exception:
        return []
    return [{'issue': r[0], 'task': r[1], 'commented': bool(r[2]), 'labeled': bool(r[3])} for r in rows]


def guess_addon(text):
    """First ih_<name> word in the issue text, without the ih_ prefix; '' if none."""
    m = ADDON_RE.search(text or '')
    return m.group(1)[3:] if m else ''


def allowed_authors(settings):
    """Lower-case logins from allowed_authors (list, or text split on commas/spaces); empty = the repo owner."""
    v = settings.get('allowed_authors') or ''
    if isinstance(v, str):
        v = re.split(r'[,\s]+', v)
    names = {str(x).strip().lower() for x in v if str(x).strip()}
    return names or {str(settings['repo']).split('/')[0].lower()}


def make_title(issue):
    addon = guess_addon((issue.get('title') or '') + ' ' + (issue.get('body') or ''))
    t = ('IH %s: ' % addon if addon else 'IH: ') + str(issue.get('title') or '').strip()
    return '%s (GH #%d)' % (t[:170], issue['number'])


class Client:
    """Tiny JSON client. The token never goes into a message."""
    def __init__(self, opener=None):
        self.opener = opener or urllib.request.urlopen

    def call(self, method, url, token='', body=None, timeout=20):
        h = {'Accept': 'application/json', 'User-Agent': 'ih-jobs/1.0'}
        if token:
            h['Authorization'] = 'Bearer ' + token
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h['Content-Type'] = 'application/json'
        try:
            with self.opener(urllib.request.Request(url, data=data, headers=h, method=method), timeout=timeout) as r:
                raw = r.read(4 * 1024 * 1024)
            return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raise ApiError('HTTP %d' % e.code)
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise ApiError(type(e).__name__)


class GitHub:
    def __init__(self, api, repo, token, client):
        self.base, self.token, self.c = '%s/repos/%s' % (api.rstrip('/'), repo), token, client

    def open_issues(self):
        out = []
        for page in range(1, MAX_PAGES + 1):
            part = self.c.call('GET', '%s/issues?state=open&per_page=100&page=%d' % (self.base, page), self.token)
            if not isinstance(part, list):
                raise ApiError('bad list')
            out += [i for i in part if isinstance(i, dict) and 'pull_request' not in i]
            if len(part) < 100:
                break
        return out

    def has_tracking_comment(self, number):
        for page in range(1, MAX_PAGES + 1):
            part = self.c.call('GET', '%s/issues/%d/comments?per_page=100&page=%d' % (self.base, number, page), self.token)
            if not isinstance(part, list):
                raise ApiError('bad comments')
            for cm in part:
                m = TRACKED_RE.search(str((cm or {}).get('body') or ''))
                if m:
                    return int(m.group(1))
            if len(part) < 100:
                break
        return 0

    def comment(self, number, task):
        self.c.call('POST', '%s/issues/%d/comments' % (self.base, number), self.token, {'body': 'Tracked as IH Task #%d' % task})

    def ensure_label(self, label):
        try:
            self.c.call('GET', '%s/labels/%s' % (self.base, urllib.parse.quote(label)), self.token)
        except ApiError as e:
            if str(e) != 'HTTP 404':
                raise
            self.c.call('POST', self.base + '/labels', self.token, {'name': label, 'color': LABEL_COLOR, 'description': 'Tracked as an IH Task'})

    def add_label(self, number, label):
        self.c.call('POST', '%s/issues/%d/labels' % (self.base, number), self.token, {'labels': [label]})


def create_task(client, url, token, issue, due_days, now):
    import datetime
    due = (now + datetime.timedelta(days=int(due_days))).strftime('%Y-%m-%d')
    desc = 'Proposed AI model: sonnet\n\n%s\n\n%s' % (issue.get('html_url') or '', str(issue.get('body') or '')[:MAX_BODY])
    r = client.call('POST', url.rstrip('/') + '/tasks', token, {'title': make_title(issue), 'description': desc, 'due': due, 'priority': 'high',
                                                                  'raised_by': 'github', 'source': 'github'})
    t = (r or {}).get('task') or {}
    n = t.get('id') if isinstance(t, dict) else None
    if not isinstance(n, int) or isinstance(n, bool):
        raise ApiError('no task id')
    return n


def run(ctx, client=None):
    s = ctx.settings
    client = client or Client(ctx.http.opener)
    token = ctx.option('github_token').strip()
    has_token = bool(token) and token != PLACEHOLDER
    if not has_token:
        token = ''
        if not ctx.dry:
            ctx.log('skipped: option github_token is not set (replace REPLACE_ME with a token that has issues write)')
            return False
    tasks_token = ctx.option('tasks_token').strip()
    if not ctx.dry and not tasks_token:
        ctx.log('skipped: option tasks_token is empty')
        return False
    gh = GitHub(s['github_api'], s['repo'], token, client)
    folder = ctx.state.folder
    try:
        issues = gh.open_issues()
    except ApiError as e:
        ctx.log('could not list issues (%s)' % e)
        return False
    d = open_db(folder, ctx.now.isoformat(timespec='seconds'), s.get('seed'))
    try:
        return _process(ctx, s, gh, client, d, issues, token, tasks_token)
    finally:
        d.close()


def _process(ctx, s, gh, client, d, issues, token, tasks_token):
    label, made, failed, new_seen = s['label'], 0, 0, 0
    known = {r[0]: r for r in d.query('SELECT issue, task, commented, labeled FROM issue_links')}
    label_ready = False
    allowed = allowed_authors(s)
    listed = [i for i in issues if str((i.get('user') or {}).get('login') or '').lower() in allowed]
    if len(listed) < len(issues):
        ctx.log('skipped %d issue(s) from authors not listed in allowed_authors' % (len(issues) - len(listed)))
    for issue in listed:
        n = issue['number']
        if issue.get('state') not in (None, 'open'):
            continue
        has_label = any((lb.get('name') if isinstance(lb, dict) else lb) == label for lb in issue.get('labels') or [])
        row = known.get(n)
        if row is None:
            if has_label:
                continue
            if new_seen >= int(s['max_new']):
                continue
            try:
                existing = gh.has_tracking_comment(n)
            except ApiError as e:
                ctx.log('issue #%d: could not read comments (%s)' % (n, e))
                failed += 1
                continue
            if existing:
                continue
            new_seen += 1
            if ctx.dry:
                ctx.log('[DRY] issue #%d would become a task "%s", then get the comment and label %s' % (n, make_title(issue), label))
                continue
            try:
                task = create_task(client, s['tasks_url'] or ctx.option('tasks_url').strip() or DEFAULT_TASKS_URL, tasks_token, issue, s['due_days'], ctx.now)
            except ApiError as e:
                ctx.log('issue #%d: could not create the task (%s)' % (n, e))
                failed += 1
                continue
            with d.tx() as con:
                con.execute('INSERT OR IGNORE INTO issue_links(issue, task, title, created_at) VALUES (?,?,?,?)',
                            (n, task, str(issue.get('title') or '')[:120], ctx.now.isoformat(timespec='seconds')))
            row = (n, task, 0, 0)
            made += 1
            ctx.log('issue #%d -> task #%d' % (n, task))
        commented, labeled = bool(row[2]), bool(row[3]) or has_label
        if commented and labeled:
            continue
        if ctx.dry:
            ctx.log('[DRY] issue #%d (task #%d) would get %s' % (n, row[1], ' and '.join(x for x, ok in (('the comment', commented), ('label ' + label, labeled)) if not ok)))
            continue
        try:
            if not commented:
                gh.comment(n, row[1])
                d.execute('UPDATE issue_links SET commented=1 WHERE issue=?', (n,))
            if not labeled:
                if not label_ready:
                    gh.ensure_label(label)
                    label_ready = True
                gh.add_label(n, label)
            d.execute('UPDATE issue_links SET labeled=1 WHERE issue=?', (n,))
        except ApiError as e:
            ctx.log('issue #%d: back-link failed (%s), will retry next run' % (n, e))
            failed += 1
    ctx.log('checked %d open issues: %d new task(s), %d problem(s)%s' % (len(issues), made, failed, ' [DRY]' if ctx.dry else ''))
    ctx.state.save('last_run', {'at': ctx.now.isoformat(timespec='seconds'), 'dry': bool(ctx.dry), 'open': len(issues), 'created': made, 'problems': failed})
    return failed == 0
