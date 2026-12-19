"""plan_writer: writes an UNREVIEWED outside-AI implementation plan for each IH task in stage To do that has none (15 Dec 2026: anything we keep lives in an IH
add-on). Port of the host scripts plan_todos.py + context_pack.py + the two-step test prompt.
Steps per task: (0) 'already built?' check: the public repo tree is searched for files whose names match the task words and the hits are put in the prompt
(the AIs ignored 'check it is not built', 0 of 5); (1) the AI writes a SHORT SPEC; (2) the AI writes the design from that spec plus the repo facts (the one-step
prompt invented entities: Groq 3 of 5 against 0 of 3). Both calls go to the ih_ai_layer add-on as capability general_qa; the layer picks the agent by score.
The plan is saved as a brain note projects/<slug>/plan.md in the format plan_check reads (so its per-AI matrix still works), and posted on the task as a comment
plus a note link. The task stays in To do. Only money, health and people items are skipped (setting skip). 3 empty answers in a row stop the run.
PRIVACY: the repo is public and holds NO names. The name-to-role list, the skip words and the house guide text are SETTINGS. Text is masked with the roles, then
checked for IPs, MACs, emails, phones, postcodes, long numbers; anything still private is refused and stays local. With an empty role list nothing is sent.
Settings (JSON in plugins[].settings; defaults in brackets):
  repo [Jarvichi/Intelligent-Home]  roles [] list of [regex, role]   skip ['']  regex of task text never sent   guide ['']  house guide text put first in the prompt
  context ['']  one-paragraph description of the house for the prompt   limit [3] plans per run   pause [8] seconds between tasks
  brain_folder [/share/brain/projects]  tasks_url [empty = option tasks_url]  at ['01:00']  daily start
Options: ai_layer_url, ai_layer_token, tasks_token (the Tasks add-on worker token).
Dry (default): reads the repo tree and the task list, builds each prompt and logs sizes and what was refused; no AI call, nothing written or posted.
Logs hold metadata only (task numbers, sizes, types of private data found): never prompts, answers or names."""
import json
import os
import re
import time
import urllib.error
import urllib.request

import plan_context as pc

NAME = 'plan_writer'
SCHEDULE = {'kind': 'daily', 'at': '01:00'}
DEFAULTS = {'repo': 'Jarvichi/Intelligent-Home', 'roles': [], 'skip': '', 'guide': '', 'context': '', 'limit': 3, 'pause': 8, 'at': '01:00',
            'brain_folder': '/share/brain/projects', 'tasks_url': ''}
DEFAULT_URL = 'http://172.30.32.1:8801'
DEFAULT_TASKS_URL = 'http://32c8114c-ih-tasks:8818'
UA = 'intelligent-home-jobs'
CACHE_HOURS = 12
COMMENT_CHUNK = 3800   # the Tasks add-on refuses a comment over 4000 characters
NOTES_MAX = 4000
MISS_LIMIT = 3
REPO_RE = re.compile(r'^[A-Za-z0-9._-]{1,100}/[A-Za-z0-9._-]{1,100}$')
HAS_PLAN_RE = re.compile(r'PLAN|AI job|BUILT')

LAYOUT = ("Write a concise implementation plan in Markdown in EXACTLY this layout: '# <Plan name>', '## Goal' (1-2 sentences), "
          "'## Where the change goes' (short bullets: file / add-on / entity; say what already exists, or NONE), "
          "'## The change' (one short sentence, then bullets: each step/feature and WHY, naming the HA integrations/APIs/services), "
          "'## Diagram' (optional small ASCII flow or UI sketch in a code block), '## Backup, test and rollback' (three bullets, include Effort S/M/L and risks/privacy), "
          "'## Final steps' (one closing paragraph + open questions). Short paragraphs, bullets for lists, plain words. Be concrete; if you are not sure an API or HA "
          "feature exists, say UNCONFIRMED. If the item is a simple check or a purchase idea, keep the plan very short. Max 400 words. "
          "A new feature is a new or extended IH add-on, per the house guide.")
SPEC_PROMPT = ("Step 1 of 2. Read the to-do item below and write a SHORT SPEC only (max 120 words, plain bullets): what the owner wants, what must NOT change, "
               "what inputs or data it needs, and what is still unclear. Do not design anything yet and do not name any entity, file or API that the item does not name.")


def _int(v, d, lo, hi):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return d


def _settings(s):
    repo = str(s.get('repo') or DEFAULTS['repo']).strip()
    return {'repo': repo if REPO_RE.match(repo) else DEFAULTS['repo'], 'roles': pc.compile_roles(s.get('roles') if isinstance(s.get('roles'), list) else []),
            'skip': str(s.get('skip') or ''), 'guide': str(s.get('guide') or ''), 'context': str(s.get('context') or ''),
            'limit': _int(s.get('limit'), 3, 1, 20), 'pause': _int(s.get('pause'), 8, 0, 300),
            'brain_folder': str(s.get('brain_folder') or DEFAULTS['brain_folder']).rstrip('/') or DEFAULTS['brain_folder'],
            'tasks_url': str(s.get('tasks_url') or '').strip()}


class ApiError(Exception):
    pass


class Client:
    """Tiny JSON client for the Tasks add-on and the AI layer. Tokens never go into a message."""
    def __init__(self, opener=None):
        self.opener = opener or urllib.request.urlopen

    def call(self, method, url, token='', body=None, timeout=20):
        h = {'Accept': 'application/json', 'User-Agent': UA}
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


def ask(client, url, token, text, rid):
    """-> (answer, agent). Empty answer = failed. A '[dry]' (shadow) answer counts as a failure."""
    try:
        d = client.call('POST', url.rstrip('/') + '/request', token, {'text': text, 'capability': 'general_qa', 'request_id': rid, 'caller': 'ih_jobs_plan_writer'}, timeout=170)
    except ApiError:
        return '', ''
    ans = d.get('answer') if isinstance(d, dict) else None
    if not (isinstance(d, dict) and d.get('ok') and isinstance(ans, str) and ans.strip() and not ans.lstrip().startswith('[dry]')):
        return '', ''
    return ans.strip(), re.sub(r'[^a-z]', '', re.sub(r'^ih_ai_layer_', '', str(d.get('agent') or 'unknown')).lower()) or 'unknown'


def repo_facts(ctx, repo, st):
    """-> (addons, docs). One tree call + one config.yaml per add-on + docstring lines of matched files; cached in the plugin state for 12 h. Public repo only."""
    c = st.get('repo_cache') or {}
    if c.get('repo') == repo and time.time() - float(c.get('ts') or 0) < CACHE_HOURS * 3600 and c.get('addons'):
        return c['addons'], c.setdefault('docs', {}), c
    hdr = {'User-Agent': UA, 'Accept': 'application/vnd.github+json'}
    tree = ctx.http.get_json('https://api.github.com/repos/%s/git/trees/main?recursive=1' % repo, headers=hdr, timeout=30, min_interval=0.5)
    addons = pc.addons_from_tree(tree.get('tree') or [])
    for k, v in addons.items():
        try:
            cfg = ctx.http.get_bytes('https://raw.githubusercontent.com/%s/main/%s/config.yaml' % (repo, k), headers={'User-Agent': UA}, timeout=20, min_interval=0.2)
            v['name'], v['desc'] = pc.read_config(cfg.decode('utf-8', 'replace'))
        except Exception:
            pass
        v['name'] = v['name'] or k
    c = {'repo': repo, 'ts': time.time(), 'addons': addons, 'docs': {}}
    st['repo_cache'] = c
    return addons, c['docs'], c


def fill_docs(ctx, repo, addons, docs, summary, notes):
    """Docstring lines for the files that match this task (fetched once, kept in the cache)."""
    for k, f in pc.candidates(addons, summary, notes):
        key = '%s/app/%s' % (k, f)
        if key not in docs:
            try:
                docs[key] = pc.doc_line(ctx.http.get_bytes('https://raw.githubusercontent.com/%s/main/%s' % (repo, key), headers={'User-Agent': UA}, timeout=20,
                                                            min_interval=0.2).decode('utf-8', 'replace'))
            except Exception:
                docs[key] = ''


def prompts(s, summary, notes, pack, spec=None):
    """-> step 1 text, or step 2 text when spec is given. Raw (unmasked); the caller runs the guard over the whole text."""
    head = (s['context'].strip() + '\n\n' if s['context'].strip() else '')
    item = 'To-do item: %s\nNotes: %s' % (summary, notes)
    if spec is None:
        return '%s%s\n\n%s' % (head, SPEC_PROMPT, item)
    return '%s%s\n\n%s\n\nStep 2 of 2. Here is the spec from step 1:\n%s\n\n%s\n\n%s' % (head, LAYOUT, pack, spec, 'Now write the design from the spec and the repo facts above only.', item)


def choose_tasks(client, base, token, skip_rx, plan_tasks):
    """-> (todo list of {id, title, description}, count of open items). Skips needs-input, has-plan, already planned and SKIP-word tasks."""
    items = client.call('GET', base + '/tasks?stage=todo', token).get('tasks') or []
    todo = []
    for s in items:
        if s.get('needs_input') or s.get('has_plan') or s.get('id') in plan_tasks.values():
            continue
        t = client.call('GET', '%s/tasks/%d' % (base, int(s['id'])), token)
        txt = (t.get('description') or '') + ' ' + ' '.join(str(h.get('text') or '') for h in (t.get('history') or []) if isinstance(h, dict))
        if HAS_PLAN_RE.search(txt) or (skip_rx and skip_rx.search((t.get('title') or '') + ' ' + txt)):
            continue
        todo.append({'id': int(s['id']), 'title': t.get('title') or s.get('title') or '', 'description': t.get('description') or ''})
    return todo, len(items)


def post_long(client, base, token, task, head, body):
    body = str(body).strip()
    room = COMMENT_CHUNK - len(head) - 40
    parts = []
    while len(body) > room:
        cut = max(body.rfind('\n\n', 0, room), body.rfind('\n', 0, room), body.rfind(' ', 0, room))
        cut = cut if cut > room // 2 else room
        parts.append(body[:cut].rstrip())
        body = body[cut:].lstrip()
    parts.append(body)
    for k, p in enumerate(parts, 1):
        label = head if len(parts) == 1 else '%s (part %d/%d)' % (head, k, len(parts))
        client.call('POST', '%s/tasks/%d/comment' % (base, task), token, {'text': label + '\n\n' + p})


def write_note(folder, slug, title, todo, agent, jid, prompt, output, today):
    """brain projects/<slug>/plan.md in the layout plan_check reads: an '**Agent:** x (... job `YYYYMMDD-HHMMSS`)' line and an "## x's output (unchanged)" section."""
    d = os.path.join(folder, slug)
    os.makedirs(d, exist_ok=True)
    text = ('---\ntitle: "%s"\ntype: note\nstatus: draft\nshare: false\ntags:\n  - projects\n  - home-automation\nupdated: %s\n---\n# %s\n\n'
            '**To-do item:** %s\n**Agent:** %s (via `ih_jobs plan_writer`, job `%s`), reviewed by Claude on %s.\n\n'
            "## Claude's review and the plan we will follow\n**NOT REVIEWED YET.** Saved unread; review when the task is actioned.\n\n"
            '## Prompt sent to %s\n```\n%s\n```\n\n## %s\'s output (unchanged)\n%s\n'
            % (title.replace('"', "'"), today, title, todo, agent, jid, today, agent, prompt, agent, output))
    with open(os.path.join(d, 'plan.md'), 'w', encoding='utf-8') as f:
        f.write(text)


def run(ctx):
    s = _settings(ctx.settings)
    token = ctx.option('ai_layer_token').strip()
    tasks_token = ctx.option('tasks_token').strip()
    if not ctx.dry and not (token and tasks_token):
        ctx.log('skipped: options ai_layer_token and tasks_token must both be set')
        return True
    if not ctx.dry and not s['roles']:
        ctx.log('skipped: setting roles is empty (names cannot be masked, so nothing is sent)')
        return True
    base = (s['tasks_url'] or ctx.option('tasks_url').strip() or DEFAULT_TASKS_URL).rstrip('/')
    ai_url = ctx.option('ai_layer_url').strip() or DEFAULT_URL
    client = Client(ctx.http.opener)
    st = ctx.state.load('state')
    try:
        addons, docs, cache = repo_facts(ctx, s['repo'], st)
    except Exception as e:
        ctx.log('error: could not read the repo tree (%s); stopping' % type(e).__name__)
        return False
    try:
        skip_rx = re.compile(s['skip'], re.I) if s['skip'] else None
    except re.error:
        ctx.log('error: setting skip is not a valid regex; stopping')
        return False
    plan_tasks = dict(st.get('plan_tasks') or {})   # {job id: task number}; plan_check/the review step find a plan's task here
    try:
        todo, total = choose_tasks(client, base, tasks_token, skip_rx, plan_tasks)
    except ApiError as e:
        ctx.log('error: could not list tasks (%s)' % e)
        return False
    ctx.log('%d of %d To do tasks have no plan (repo: %d add-ons)' % (len(todo), total, len(addons)))
    keep = ('github.com/' + s['repo'],)
    misses = planned = refused = 0
    for t in todo[:s['limit']]:
        notes = (t['description'] or '(none)')[:NOTES_MAX]
        fill_docs(ctx, s['repo'], addons, docs, t['title'], notes)
        pack = pc.build(addons, docs, t['title'], notes, s['repo'], s['guide'])
        try:
            p1, found = pc.guard(prompts(s, t['title'], notes, pack), s['roles'], keep)
            p2_probe, _ = pc.guard(prompts(s, t['title'], notes, pack, spec='(spec)'), s['roles'], keep)
        except pc.Refused as e:
            ctx.log('kept local (task %d): %s' % (t['id'], e))
            refused += 1
            continue
        if found:
            ctx.log('masked %s in task %d' % (', '.join(found), t['id']))
        if ctx.dry:
            ctx.log('[DRY] would ask 2 questions for task %d (step 1: %d chars, step 2: about %d chars); nothing sent' % (t['id'], len(p1), len(p2_probe)))
            continue
        jid = ctx.now.strftime('%Y%m%d-%H%M%S')
        spec, agent1 = ask(client, ai_url, token, p1, 'plan-%d-%s-s1' % (t['id'], jid))
        out, agent = ('', '')
        if spec:
            try:
                p2, _ = pc.guard(prompts(s, t['title'], notes, pack, spec=spec), s['roles'], keep)   # the AI's spec is checked again before it goes out
                out, agent = ask(client, ai_url, token, p2, 'plan-%d-%s-s2' % (t['id'], jid))
            except pc.Refused as e:
                ctx.log('kept local (task %d, step 2): %s' % (t['id'], e))
                refused += 1
                continue
        if not out:
            misses += 1
            ctx.log('no answer for task %d (%d in a row)' % (t['id'], misses))
            if misses >= MISS_LIMIT:
                ctx.log('%d misses in a row: free AI quota looks used up, stopping' % MISS_LIMIT)
                break
            continue
        misses = 0
        slug = pc.slug(t['title']) or 'task%d' % t['id']
        try:
            write_note(s['brain_folder'], slug, 'Plan: ' + t['title'][:70], t['title'], agent, jid, p2, out, ctx.now.strftime('%Y-%m-%d'))
        except OSError as e:
            ctx.log('could not write the brain note (%s)' % type(e).__name__)
        try:
            post_long(client, base, tasks_token, t['id'], 'PLAN (unreviewed, written by an outside AI): brain projects/%s/plan, AI job %s. Check it before use; it is NOT the plan for approval. [plan text job %s]' % (slug, jid, jid), out)
            client.call('POST', '%s/tasks/%d/link' % (base, t['id']), tasks_token, {'kind': 'note', 'text': 'Unreviewed outside-AI plan: brain projects/%s/plan (AI job %s)' % (slug, jid)})
            plan_tasks[jid] = t['id']
        except ApiError as e:
            ctx.log('plan saved in the brain but not noted on task %d (%s)' % (t['id'], e))
        planned += 1
        ctx.log('planned task %d (job %s, step 1 by %s)' % (t['id'], jid, agent1 or '?'))
        if s['pause']:
            time.sleep(s['pause'])
    if not ctx.dry:
        ctx.state.save('state', {'repo_cache': cache, 'plan_tasks': plan_tasks, 'runs': int(st.get('runs') or 0) + 1,
                                 'planned': int(st.get('planned') or 0) + planned, 'last_activity': ctx.now.isoformat(timespec='seconds')})
    ctx.log('done: %d planned, %d kept local, %d misses' % (planned, refused, misses))
    return True
