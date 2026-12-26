#!/usr/bin/env python3
"""How the worker moves tasks through the IH Tasks add-on (15 Nov 2026, hard cutover from [tags]; brain projects/ih-tasks/design, process/work-queue).
No claude call and no clock in here: queue_worker.py runs Claude and hands the structured result to apply_result().

Modes (what the worker does with a task, by its stage):
  plan     To do, no open question            -> read-only run: write the plan (To do -> Planning) or ask (question flag)
  replan   Planning, flagged 'revise'         -> read-only run: the owner answered or rejected; rewrite the plan (stays in Planning, waits for Approve)
  build    Approved, or Implementing (resume) -> full run of the approved plan: Implementing -> Verifying -> Done (check result) or the owner's tick (verify_by owner)
Everything else waits for the owner (Approve, an answer, his tick) and is never picked.
The worker never approves (the add-on refuses it) and never writes [needs-ok]/[approved]/[needs-you]/[queue] tags."""
import json, os, re
from datetime import datetime, timedelta, timezone

D = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get('TASK_FLOW_STATE') or os.path.join(os.environ.get('WQ_DIR') or D, 'tasks_state.json')   # D = this code; WQ_DIR = the mapped folder
BACKOFF_H = {'plan': 7 * 24, 'replan': 7 * 24, 'build': 20}   # hours before the SAME untouched task is run again (a change by the owner makes it eligible at once)
MAX_FAILS = 3
READY = 'RESULT READY (nothing more is run after approval): '   # first line of a plan whose work is already finished read-only
AFTER_PLAN = 'Your answers go back to the worker on this same task. It then writes or updates the plan; Approve comes last.'
AFTER_BUILD = 'Your answers go back to the worker on this same task, and it carries on with the approved work.'
AFTER_ANSWER = 'Your answer goes back to the worker on this same task, and it carries on.'
AFTER_YOU = 'Yes: the worker carries on with this task. No: it stays parked; add a comment if something changed.'

SCHEMA_EXTRA = {
    'plan': {'type': 'string', 'description': 'plan / replan mode: the COMPLETE plan the owner approves, in Markdown with the headings: # Plan name, ## Goal, ## Where the change goes, ## The change, ## Diagram (optional), ## Backup, test and rollback, ## Final steps. Short paragraphs and bullets; plain words, max 2500 characters; name the brain note that has the detail). build mode with needs_ok: the UPDATED plan.'},
    'verify_by': {'enum': ['check', 'owner'], 'description': "who confirms the finished work: 'check' = you can prove it with a concrete check; 'owner' = the owner must look (physical, visual, his account)"},
    'check_result': {'type': 'string', 'description': 'build mode, outcome done: what you checked afterwards and what it showed (command, entity state, test output). Empty = the owner has to verify it.'},
    'duplicate_of': {'type': 'integer', 'description': 'outcome duplicate only: the number of the OPEN task this one repeats'},
    'remaining': {'type': 'string', 'description': 'build mode, outcome progress: what is still to do (unpushed branches, further PRs, steps). Empty = everything is delivered, and a task with a pull request moves to Verifying.'},
    'children': {'type': 'array', 'description': 'build mode: split the approved work into child tasks, one per pull request (or per add-on). Each item {title, description}. The runner creates them already Approved (they inherit the approval) and the parent waits until all are Done. Use it when the plan needs several PRs; do not do the pieces yourself in this run.', 'items': {'type': 'object', 'required': ['title'], 'properties': {'title': {'type': 'string'}, 'description': {'type': 'string'}}}},
    'pr_url': {'type': 'string', 'description': 'the pull request URL, if one was raised'}}

TASK_RULES = """
TASK WORKFLOW (the owner, 15 Nov 2026). THIS REPLACES every rule above about [needs-ok], [approved #N], [needs-you], [declined] or other [tags], "reply ok N" and "a later night".
- The item is ONE task in the IH Tasks list (stages To do, Planning, Approved, Implementing, Verifying, Done; Closed with a reason). Only the owner approves; you never can.
- NEVER write tags, and never add, edit or tick items of the Home Assistant "Claude to-do" list: it is only a read-only copy now. The runner stores your structured result on the task.
- You may READ other tasks: `python3 {TASKS_API} list` and `... tasks_api.py show <number>`. If a follow-up is a separate piece of work, name it in `note` (the runner does not create tasks for you).
- WAITING FOR ANOTHER TASK (the owner 6 Dec 2026): if you can only go on after another task is Done, link it with `tasks_api.py relate <this> blocked_by <other>` (or the runner does it for you when your needs_you text says "waits for #N") and return outcome "progress". Never ask the owner "Is it done?" about another task.
- Old text in the description (tags, "PLAN (unreviewed)", "[replan]", "(comment ...)") is history from the old system: use it as background only.
- If you create or propose a task, fill every field: `tasks_api.py add "title" --desc ... --due YYYY-MM-DD --priority high|normal|low --labels a,b --model haiku|sonnet --blocked-by N --depends-on N --relates-to N`. Labels must come from the existing set (run `tasks_api.py list --json` and reuse labels already there; the add-on drops unknown ones); model is haiku or sonnet (opus/fable only if the owner asked); every task needs a due date; raised_by defaults to claude (use --raised-by for a persona); link earlier tasks it depends on.
- If this task repeats another OPEN task: outcome "duplicate" with `duplicate_of` = that task's number. If it is already fully done: "already_done" with `evidence`.
""".replace('{TASKS_API}', os.path.join(D, 'tasks_api.py'))
PLAN_TEMPLATE = (
    "Write the plan in EXACTLY this Markdown layout (short paragraphs, bullets for lists, no walls of text, plain words):\n"
    "# <Plan name>\n## Goal (1-2 sentences)\n## Where the change goes (short bullets: file / add-on / entity)\n"
    "## The change (one short sentence, then bullets: each step/feature and WHY)\n"
    "## Diagram (optional: small ASCII flow or UI sketch in a code block, only when it helps)\n"
    "## Backup, test and rollback (three bullets)\n## Final steps (one closing paragraph + the exact change to approve)")
MODE_RULES = {
    'plan': """MODE: PLAN (task is in To do; you are read-only).
- Need answers first? outcome "needs_ok" with `questions` (the form). the owner answers on this same task and you get it back. Ask only what you cannot decide; give your recommendation in the question text.
- Otherwise write the plan: outcome "needs_ok" with `plan` (complete, see the field), `question` = one line naming the exact change he approves, and `verify_by`. The task moves to Planning and waits for his Approve. Nothing is changed before that.
- PLAN LAYOUT: {PLAN_TEMPLATE}
- If the task needs NO live change and you finished it completely now (research, a check, a brain note; IH build: the pull request exists): outcome "done" with `plan` = what you did and where the result is (`pr_url` for a PR). It goes to Planning so the owner accepts the result with Approve; no further run happens.
- Only the owner can do or decide it: "needs_you" with `what`. If you need INFORMATION or a CHOICE from him (a number, a name, a date, which option), also put it in `questions` (type text, choice or multi), not only in `what`: the form then asks it properly. Leave `questions` out only for a physical step he must do and confirm (then he gets a yes/no "Is it done?").
""",
    'replan': """MODE: REPLAN (task is in Planning; the owner answered your questions or sent the plan back with a comment, shown below; you are read-only).
- Read his answers / comment and the current plan. Write the corrected plan: outcome "needs_ok" with `plan`, `question` (one line: the exact change to approve) and `verify_by`. It waits for his Approve.
- Still need answers? outcome "needs_ok" with `questions` only.
- If his comment says do not do it / already exists: verify, then "already_done" (with `evidence`) or "cannot" with the reason in `summary`.
""",
    'build': """MODE: BUILD (the owner APPROVED the plan below; the task is in Implementing).
- Do exactly the approved plan and nothing more (CLAUDE.md section 3: back up first, `ha core check`, reload instead of restart, safe_deploy.py for dashboards).
- Finished: outcome "done" with `check_result` = what you checked afterwards and what it showed. Leave it empty or set `verify_by` "owner" when the owner must look himself; then he ticks it on the Agents page.
- Riskier or different from the plan: do NOT do it. outcome "needs_ok" with the updated `plan` and `question` (back to Planning for a new approval), or `questions`.
- A step only the owner can do: "needs_you" with `what` (the task waits in Implementing and you get it back after his answer). If you need information or a choice from him, also give `questions` (text/choice/multi) so he is not forced into yes/no.
- The approved plan needs SEVERAL pull requests (one per add-on, say): do not push them all from this task. Return outcome "progress" with `children` = one {title, description} per piece (up to 12). The runner creates each as a child task already Approved (it inherits the approval; description = exactly what that PR must contain), and this task waits until every child is Done, then comes back to you to wrap up and go to Verifying. A task that is itself a child (its plan starts "Part of task #N") does only its own piece and ends with its own PR; it never makes children.
- Part done, more to do in a later run (for example more branches or pull requests still to push): "progress" with what is left in `note` AND in `remaining`. Fill `remaining` whenever anything is still unpushed or undone: a task with a pull request moves to Verifying ONLY when `remaining` is empty, so one PR of several must not leave it empty.
"""}
for _m in ('plan', 'replan'): MODE_RULES[_m] = (MODE_RULES[_m].replace('{PLAN_TEMPLATE}', PLAN_TEMPLATE) if '{PLAN_TEMPLATE}' in MODE_RULES[_m] else MODE_RULES[_m] + '- PLAN LAYOUT: ' + PLAN_TEMPLATE + '\n')


def now_utc(): return datetime.now(timezone.utc)
def _parse(s):
    try: return datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except ValueError: return None


def load_state(path=None):
    try: return json.load(open(path or STATE))
    except (OSError, ValueError): return {}


def save_state(st, path=None):
    p = path or STATE; json.dump(st, open(p + '.tmp', 'w'), indent=1); os.replace(p + '.tmp', p)


def mode_of(t):
    """plan | replan | build | None (waits for the owner or a check, or finished)."""
    if t.get('needs_input'): return None
    if t.get('waiting_on') == 'children': return None   # a parent waits for its child tasks; the children are run instead
    s = t.get('stage')
    if s in ('approved', 'implementing'): return 'build'
    if s == 'planning': return 'replan' if t.get('revise') else None
    if s == 'todo': return 'plan'
    return None


def eligible(t, st, now):
    """(mode, '') if the worker should run this task now, else (None, why)."""
    m = mode_of(t)
    if not m: return None, 'waits for ' + (t.get('waiting_on') or 'nobody')
    if t.get('blocked'):   # 26 Nov 2026 (task #224): an open blocked_by/depends_on link; the API clears the flag when the other task is Done/Closed
        by = t.get('blocked_by') or []
        if not isinstance(by, (list, tuple)): by = [by] if isinstance(by, dict) or (by and not isinstance(by, int)) else []   # 2 Dec 2026: the API may return a count, not a list
        return None, 'waiting on ' + (', '.join('#%s' % (b.get('id') if isinstance(b, dict) else b) for b in by) if by else 'a blocking task')
    e = st.get(str(t['id']))
    hold = _parse((e or {}).get('hold_until'))   # 20 Nov 2026: parked until a date or event (set in tasks_state.json); the worker leaves it alone until then
    if hold and now < hold: return None, 'parked until ' + e['hold_until'][:16]
    if not e or e.get('after') != t.get('updated_at'): return m, ''   # never run, or someone changed it since our last run
    if e.get('fails', 0) >= MAX_FAILS: return None, 'failed %d times; waits for a change' % e['fails']
    last = _parse(e.get('last'))
    if last and now - last < timedelta(hours=BACKOFF_H[m]): return None, 'run %s, nothing changed since' % e.get('last', '')[:16]
    return m, ''


def pick(tasks, st, now):
    """-> (task summary, mode) or (None, None). Priority first (high, normal, low; the owner 17 Nov), then approved work, then plans the owner sent back, then new plans; earliest due first."""
    best = None
    for t in tasks:
        m, _ = eligible(t, st, now)
        if not m: continue
        key = (0 if t.get('run_now') else 1, {'high': 0, 'normal': 1, 'low': 2}.get(t.get('priority') or 'normal', 1), {'build': 0, 'replan': 1, 'plan': 2}[m], 0 if t.get('stage') == 'implementing' else 1, t.get('due') or '9999-99-99', t['id'])
        if best is None or key < best[0]: best = (key, t, m)
    return (best[1], best[2]) if best else (None, None)


def remember(st, t, failed=False, now=None):
    e = st.setdefault(str(t['id']), {})
    e['last'] = (now or now_utc()).isoformat(timespec='seconds'); e['after'] = t.get('updated_at'); e['runs'] = e.get('runs', 0) + 1
    e['fails'] = e.get('fails', 0) + 1 if failed else 0
    return e


# ---------- prompt ----------
def _fmt_answers(ps):
    out = []
    for p in ps:
        if p.get('status') != 'answered': continue
        for q in p.get('questions') or []:
            a = (p.get('answers') or {}).get(q['id'])
            a = 'yes' if a is True else 'no' if a is False else ', '.join(a) if isinstance(a, list) else str(a)
            out.append('- Q: %s\n  A: %s' % (q['text'][:400], a[:800]))
        if p.get('note'): out.append('  the owner added: ' + p['note'][:800])
    return out


def task_block(t, mode):
    """The task as prompt text: title, stage, description, plan, the owner's answers, comments and rejections (newest last)."""
    L = ['TASK #%d (stage %s, mode %s%s)' % (t['id'], t.get('stage_label') or t.get('stage'), mode.upper(), ', due ' + t['due'] if t.get('due') else ''), 'Title: ' + t['title']]
    L.append('Description:\n' + ((t.get('description') or '(none)')[-4000:]))
    if t.get('plan'): L.append(('APPROVED PLAN' if mode == 'build' else 'CURRENT PLAN') + ':\n' + t['plan'][:6000])
    ans = _fmt_answers(t.get('past_questions') or [])
    if ans: L.append("THE OWNER'S ANSWERS (oldest first):\n" + '\n'.join(ans[-24:]))
    notes = [h for h in (t.get('history') or []) if h.get('kind') in ('comment', 'rejected') or (h.get('kind') == 'moved' and h.get('to') == 'planning' and h.get('text'))]
    if notes:
        L.append('COMMENTS AND REJECTIONS (oldest first; "owner" is the owner):\n' + '\n'.join(
            '- %s %s%s: %s' % (h['at'][:16], h['actor'], ' REJECTED THE PLAN' if h['kind'] == 'rejected' else '', (h.get('text') or '')[:700]) for h in notes[-12:]))
    links = [l for l in (t.get('links') or []) if l.get('url') or l.get('text')]
    if links: L.append('LINKS:\n' + '\n'.join('- %s %s %s' % (l['kind'], l.get('url') or '', (l.get('text') or '')[:200]) for l in links[-8:]))
    return '\n'.join(L) + '\n'


def is_ready_result(t):
    return str(t.get('plan') or '').startswith(READY)


# ---------- storing a run's result ----------
def clean_questions(qs):
    """The worker's questions in the shape the add-on accepts: [{id, text, type, options?}] (choice/multi need 2..12 distinct options, else text)."""
    out, seen = [], set()
    for i, q in enumerate(qs if isinstance(qs, list) else []):
        if not isinstance(q, dict) or not str(q.get('text', '')).strip(): continue
        t = q.get('type') if q.get('type') in ('choice', 'multi', 'yesno', 'text') else 'text'
        o = []
        for x in (q.get('options') or []) if t in ('choice', 'multi') else []:
            x = str(x).strip()[:300]
            if x and x not in o: o.append(x)
        o = o[:12]
        if t in ('choice', 'multi') and len(o) < 2: t, o = 'text', []
        qid = re.sub(r'[^A-Za-z0-9_-]', '', str(q.get('id') or ''))[:24]
        if not qid or qid in seen: qid = 'q%d' % (i + 1)
        while qid in seen: qid += 'x'
        seen.add(qid)
        d = {'id': qid, 'text': str(q['text']).strip()[:1000], 'type': t}
        if o: d['options'] = o
        out.append(d)
    return out[:12]


PR_RE = re.compile(r'https://github\.com/[\w.-]+/[\w.-]+/pull/\d+')


def _plan_text(res, old=''):
    p = str(res.get('plan') or '').strip() or (str(res.get('summary') or '').strip() + ('\n' + str(res.get('note')).strip() if res.get('note') else ''))
    q = str(res.get('question') or '').strip()
    if q and q not in p: p += '\n\nChange to approve: ' + q
    return (p or old or 'No plan text was returned.')[:19000]


def _vb(res, t=None):
    v = res.get('verify_by')
    return v if v in ('check', 'owner') else None


def apply_result(t, mode, res, T, log=lambda s: None):
    """Store one run's structured result on task t (full task dict, as fetched before the run; for build the task is already in Implementing).
    T = the tasks_api module (or a fake). -> (kind, text): kind done | waiting | progress for the queue/log line. Raises T.TasksError if the add-on refuses."""
    n = t['id']; oc = res.get('outcome'); summ = str(res.get('summary') or '').strip(); note = str(res.get('note') or '').strip()
    urls = list(dict.fromkeys(PR_RE.findall(' '.join(str(res.get(k) or '') for k in ('pr_url', 'note', 'summary', 'plan', 'check_result')))))
    for u in urls:
        if not any(l.get('url') == u for l in t.get('links') or []): T.post(n, 'link', kind='pr', url=u, text='Pull request raised by the worker')
    if urls and not t.get('pr'):   # 3 Dec 2026: the Verifying gate reads the task's pr field, not a 'pr' link, so 16 runs failed with 'task has no pull request'
        try: T.post(n, 'edit', pr=urls[0]); t['pr'] = urls[0]
        except Exception: pass
    qs = clean_questions(res.get('questions'))

    def comment(text):
        text = str(text).strip()
        if text: T.post(n, 'comment', text=text[:3900])

    def ask(questions, after):
        try: T.post(n, 'ask', questions=questions, after=after)
        except T.TasksError as e:
            if getattr(e, 'code', 0) != 409: raise
            T.post(n, 'withdraw', reason='Replaced by a newer question from the worker.'); T.post(n, 'ask', questions=questions, after=after)

    if oc == 'duplicate' and isinstance(res.get('duplicate_of'), int) and res['duplicate_of'] != n:
        T.post(n, 'close', reason='duplicate', duplicate_of=res['duplicate_of'], detail=(summ or note)[:1900]); return 'done', 'closed as a duplicate of #%d' % res['duplicate_of']
    if oc == 'already_done':
        ev = str(res.get('evidence') or '').strip(); rem = str(res.get('remaining') or '').strip()
        if ev and not rem:
            T.post(n, 'close', reason='already_done', detail=('Evidence: ' + ev + (' | ' + summ if summ else ''))[:1900]); return 'done', 'closed as already done'
        comment(('Partly done already: %s | Remaining: %s' % (ev, rem)) if ev else 'The worker said "already done" but gave no evidence, so the task stays open. ' + note)
        oc = 'needs_ok' if (qs or res.get('question') or res.get('plan')) else 'progress'
    if oc == 'needs_you':
        settled = settled_by_facts(t, res, T, log)   # 18 Dec 2026 (task #700 part 1): check the facts before asking the owner
        if settled:
            comment('Not asked: ' + settled + ' | ' + ' | '.join(x for x in (summ, note) if x)); return 'progress', 'settled by facts: ' + settled
        what = re.sub(r'\s+', ' ', str(res.get('what') or summ or 'Needs the owner').strip() + (' Question: ' + str(res['question']).strip() if res.get('question') else ''))[:900]
        if note: comment(note)
        wm = re.search(r'wait(?:s|ing)?\s+(?:for|on)\s+(?:task\s+)?#(\d+)', what + ' ' + summ + ' ' + note, re.I)
        if not qs and (t.get('blocked') or wm):   # 6 Dec 2026 (task #564): parked behind another task is not a question for the owner
            if not t.get('blocked') and wm and int(wm.group(1)) != n:
                try: T.post(n, 'relate', kind='blocked_by', task=int(wm.group(1)))
                except Exception as e: log('could not link #%s as blocker (%s)' % (n, type(e).__name__)); wm = None
            if t.get('blocked') or wm: return 'waiting', 'waits for another task; the owner not asked'
        if qs: ask(qs, AFTER_ANSWER)   # the worker asked for information or a choice: use its own question types (text, choice, multi, yesno)
        else: ask([{'id': 'q1', 'text': 'Only you can do or decide this: %s Is it done?' % what, 'type': 'yesno'}], AFTER_YOU)
        return 'waiting', 'asked the owner (only he can do it)'

    if mode in ('plan', 'replan'):
        if oc == 'needs_ok' and qs:
            comment(' | '.join(x for x in (summ, note) if x))
            ask(qs, AFTER_PLAN); return 'waiting', 'asked the owner %d question(s)' % len(qs)
        if oc in ('needs_ok', 'done'):
            plan = (READY if oc == 'done' else '') + _plan_text(res, t.get('plan') or '')
            if '## ' not in plan: log('plan for #%s has no "## " headings (template not followed)' % n)
            if t['stage'] == 'todo': T.post(n, 'move', to='planning', plan=plan, verify_by=_vb(res))
            else: T.post(n, 'plan', plan=plan, verify_by=_vb(res))
            if note and note not in plan: comment(note)
            return 'waiting', 'plan written; waits for Approve' if oc == 'needs_ok' else 'finished read-only; waits for the owner to accept the result'
        comment(('Could not plan this: ' if oc == 'cannot' else 'Progress: ') + ' | '.join(x for x in (summ, note) if x))
        return 'progress', oc or 'progress'

    # build
    kids = [k for k in (res.get('children') or []) if isinstance(k, dict) and str(k.get('title') or '').strip()][:12]
    if kids and oc in (None, 'progress', 'needs_ok', 'done'):
        made, failed = [], []
        for k in kids:
            try: made.append(T.child(n, str(k['title']).strip()[:200], str(k.get('description') or '').strip()[:4000])['id'])
            except T.TasksError as e: failed.append(str(e)[:120])
        comment('Split into child tasks %s.%s | %s' % (', '.join('#%d' % i for i in made) or '(none made)', (' Could not create: ' + '; '.join(failed)) if failed else '', summ))
        if made: return 'progress', 'split into %d child task(s); waits for them' % len(made)
    if oc == 'done':
        chk = str(res.get('check_result') or '').strip(); vb = _vb(res) or t.get('verify_by') or 'check'
        if not chk: vb = 'owner'   # no check result = nothing proves it: the owner ticks it
        if urls: vb = 'owner'   # an open pull request is not verified until the owner merges and checks it
        if note: T.post(n, 'link', kind='result', text=note[:1900])
        try: T.post(n, 'move', to='verifying', verify_by=vb)
        except T.TasksError as e:   # 7 Dec 2026 (tasks #494, #539 failed 'task has no pull request'): work with no code change (set an option, restart an add-on) can never reach Verifying
            if 'no pull request' not in str(e) or urls: raise
            if chk:
                T.post(n, 'close', reason='already_done', detail=('Done with no code change (no PR to check). Result: ' + chk + (' | ' + summ if summ else ''))[:1900]); return 'done', 'done, no code change: closed with the check result'
            comment('Finished with no code change, so there is no PR to check. ' + ' | '.join(x for x in (summ, note) if x) + ' Close the task when you are happy.')
            return 'waiting', 'done with no code change; waits for the owner to close it'
        if vb == 'check':
            T.post(n, 'move', to='done', actor='check', result=(chk + (' | ' + summ if summ else ''))[:19000]); return 'done', 'done (check result stored)'
        comment('Ready for you to check: ' + ' | '.join(x for x in (summ, chk) if x)); return 'waiting', 'in Verifying; waits for the owner to check it'
    if oc == 'needs_ok':
        old = t.get('plan') or ''
        plan = _plan_text(res, old) if res.get('plan') else (old + '\n\nUPDATE from the worker after approval: ' + ' '.join(x for x in (summ, str(res.get('question') or '')) if x))[:19000]
        T.post(n, 'move', to='planning', reason=(summ or 'The approved plan needs a change')[:1900], plan=plan, verify_by=_vb(res))
        if note: comment(note)
        if qs: ask(qs, AFTER_PLAN)
        return 'waiting', 'back to Planning for a new approval'
    if oc == 'cannot':
        T.post(n, 'move', to='planning', reason=('Could not be done: ' + summ)[:1900], plan=((t.get('plan') or '') + '\n\nBLOCKED: ' + ' | '.join(x for x in (summ, note) if x))[:19000])
        return 'waiting', 'blocked; back to Planning'
    comment('Progress: ' + ' | '.join(x for x in (summ, note) if x))
    if urls and t.get('stage') == 'implementing' and not str(res.get('remaining') or '').strip():   # 20 Nov 2026 (the owner): once a pull request exists the task moves to Verifying
        T.post(n, 'move', to='verifying', verify_by='owner'); return 'waiting', 'pull request raised; in Verifying for the owner'
    return 'progress', 'progress noted; stays in Implementing'


def _pr_merged(url):
    """True only when GitHub says the PR is MERGED (read-only gh call); any problem -> False."""
    import subprocess
    m = re.fullmatch(r'https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/(\d+)', url)
    if not m: return False
    try:
        p = subprocess.run(['gh', 'pr', 'view', m.group(2), '-R', m.group(1), '--json', 'state', '-q', '.state'], capture_output=True, text=True, timeout=30)
        return p.returncode == 0 and p.stdout.strip() == 'MERGED'
    except Exception: return False


def settled_by_facts(t, res, T, log=lambda s: None, pr_merged=None):
    """Task #700 part 1 (the owner 18 Dec 2026): before the worker asks the owner 'Is it done?', check the facts it can read itself.
    -> a short reason when the facts settle it (do not ask), else ''. Two checks, both read-only:
    (a) every pull request named in the question/task is MERGED and the question is only about merging/opening a PR;
    (b) the question waits on other tasks (#N) that are all Done or Closed."""
    pr_merged = pr_merged or _pr_merged
    txt = ' '.join(str(res.get(k) or '') for k in ('what', 'question', 'summary', 'note'))
    ask_only = re.search(r'merg|pull request|\bPR\b', txt, re.I)
    urls = list(dict.fromkeys(PR_RE.findall(txt) + ([t['pr']] if t.get('pr') else [])))
    if ask_only and urls and all(pr_merged(u) for u in urls):
        return 'the pull request(s) %s already merged' % ', '.join(u.rsplit('/', 1)[-1] for u in urls)
    m = re.search(r'(?:wait(?:s|ing)?\s+(?:for|on)|until|blocked by|after)\s+(?:tasks?\s+)?((?:#\d+(?:\s*(?:,|and|&)\s*)?)+)', txt, re.I)
    if m:
        ids = [int(x) for x in re.findall(r'#(\d+)', m.group(1)) if int(x) != t['id']]
        try: stages = [T.get(i)['stage'] for i in ids]
        except Exception: stages = []
        if ids and len(stages) == len(ids) and all(x in ('done', 'closed') for x in stages):
            return 'the tasks it waits for (%s) are already finished' % ', '.join('#%d' % i for i in ids)
    return ''


def accept_ready(t, T):
    """An Approved task whose plan was a finished read-only result: nothing to run. Approved -> Implementing -> Verifying -> Done with the result as the check text."""
    n = t['id']
    if t['stage'] == 'approved': T.post(n, 'move', to='implementing')
    body = str(t.get('plan') or '')[len(READY):]
    try: T.post(n, 'move', to='verifying', verify_by='check')
    except T.TasksError as e:   # 18 Dec 2026 (the owner, task #700 part 3): a read-only / no-change result has no PR, so the Verifying gate refused it and the run failed over and over (#297, #635, #665)
        if 'no pull request' not in str(e): raise
        T.post(n, 'close', reason='already_done', detail=('the owner accepted the result; no code change, so no PR to check. ' + body)[:1900])
        return 'done', 'result accepted by the owner; no code change, closed (already done)'
    T.post(n, 'move', to='done', actor='check', result=('the owner accepted the result; nothing more to run. ' + body)[:19000])
    return 'done', 'result accepted by the owner; closed as Done'


def record_failure(t, mode, err, fails, T):
    """A run crashed. Leave a comment; after MAX_FAILS build failures send it back to Planning so the owner sees it."""
    n = t['id']
    try:
        T.post(n, 'comment', text=('Worker run failed (%d): %s' % (fails, err))[:1500])
        if mode == 'build' and fails >= MAX_FAILS:
            T.post(n, 'move', to='planning', reason=('The worker failed %d times: %s' % (fails, err))[:1900], plan=((t.get('plan') or '') + '\n\nFAILED %d runs. Last error: %s' % (fails, err))[:19000])
    except Exception: pass


# ---------- finding the task behind an old work-queue item ----------
def resolve(item, T, todo_items=None):
    """The task behind an ih_work queue item, or None. ref 'task-12' (new), else the old ids: queue id, OK number, to-do uid (prefix)."""
    ref = str(item.get('ref') or '')
    m = re.fullmatch(r'(?:task|runnow)-(\d+)', ref)   # 'runnow-N' (29 Nov 2026, task #379): the owner pressed Work this now
    if m:
        try: return T.get(int(m.group(1)))
        except T.TasksError: return None
    t = T.by_legacy('queue_id', item.get('id')) if item.get('id') else None
    if not t and item.get('kind') == 'approved_request' and ref.isdigit(): t = T.by_legacy('ok_number', ref)
    if not t and re.fullmatch(r'[0-9a-fA-F-]{6,40}', ref):
        for i in (todo_items() if callable(todo_items) else todo_items or []):
            if str(i.get('uid', '')).startswith(ref[:8]):
                t = T.by_legacy('todo_uid', i['uid'])
                if not t:
                    mm = re.match(r'Task #(\d+)', i.get('description') or '')
                    if mm:
                        try: t = T.get(int(mm.group(1)))
                        except T.TasksError: t = None
                break
    return T.get(t['id']) if t else None


# ---------- intake: open items someone added straight to the old to-do list become tasks ----------
def intake(todo_items, T, known, log=lambda s: None):
    """todo_items: open HA items [{uid, summary, description, due}]. known: set of uids already handled (kept by the caller).
    An item with no task (no old-id match, no 'Task #N' status line) is created as a task carrying its uid, so the mirror updates that same item. -> number created."""
    made = 0
    for i in todo_items:
        uid = i.get('uid')
        if not uid or uid in known or not str(i.get('summary') or '').strip(): continue
        if re.match(r'Task #\d+', i.get('description') or '') or T.by_legacy('todo_uid', uid):
            known.add(uid); continue
        r = T.create(i['summary'], i.get('description') or '', str(i.get('due') or '')[:10], 'todo-list', [{'kind': 'todo_uid', 'value': uid}])
        known.add(uid); made += 1
        log('intake: to-do item became task #%d%s' % (r['task']['id'], ' (closed as a duplicate of #%d)' % r['duplicate_of'] if r.get('duplicate_of') else ''))
    return made
