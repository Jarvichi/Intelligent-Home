#!/usr/bin/env python3
"""Auto-ack merged pull requests on IH tasks (task #700 part 2, the owner 18 Dec 2026).
For every open task that has a GitHub PR (pr field):
  1. If the PR is MERGED and the task has no 'PR merged' comment yet: add one comment saying so (Verifying tasks: the owner can check it).
  2. If the task has an open yes/no question that only asks the owner to merge/open that PR ('merge' and 'pull request'/'PR' in the text,
     one question, type yesno) and the PR is MERGED: answer it yes, with a note. Needs --answer; the standing OK is the owner's message id.
Default is a dry run. usage: pr_merge_ack.py [--live] [--answer MSG_ID]
Read-only on GitHub (gh pr view). Never merges, never approves, never moves a task."""
import json, re, subprocess, sys, os
from datetime import datetime, timedelta, timezone
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import tasks_api as T

PR_RE = re.compile(r'https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/(\d+)')
MARK = 'PR merged (auto)'


def pr_state(url):
    m = PR_RE.fullmatch(url.strip())
    if not m: return None
    p = subprocess.run(['gh', 'pr', 'view', m.group(2), '-R', m.group(1), '--json', 'state,mergedAt'], capture_output=True, text=True, timeout=30)
    if p.returncode: return None
    return json.loads(p.stdout)


def main(argv):
    live = '--live' in argv; msg = argv[argv.index('--answer') + 1] if '--answer' in argv else ''
    tasks = [t for t in T.tasks() if t.get('pr') and t['stage'] not in ('done', 'closed')]
    seen = {}
    out = []
    for t in tasks:
        url = t['pr']
        if url not in seen: seen[url] = pr_state(url)
        st = seen[url]
        if not st or st.get('state') != 'MERGED': continue
        full = T.get(t['id'])
        hist = ' '.join(str(h.get('text') or '') for h in full.get('history') or [])
        qs = ((full.get('question') or {}).get('questions') or [])
        did = []
        mt = datetime.fromisoformat((st.get('mergedAt') or '1970-01-01T00:00:00Z').replace('Z', '+00:00'))
        if MARK not in hist and mt > datetime.now(timezone.utc) - timedelta(days=3):   # only recent merges: no comment flood on old tasks
            did.append('comment')
            if live: T.post(t['id'], 'comment', text='%s: %s was merged on %s. Checks that need the new version running (add-on update) are still open.' % (MARK, url, (st.get('mergedAt') or '')[:10]))
        if len(qs) == 1 and qs[0].get('type') == 'yesno' and re.search(r'merge', qs[0]['text'], re.I) and re.search(r'pull request|\bPR\b', qs[0]['text'], re.I) and msg:
            did.append('answer yes')
            if live: T.post(t['id'], 'answer', answers={qs[0]['id']: True}, note='PR merged (auto-detected %s). Answered on the owner\'s standing instruction.' % url, instruction={'via': 'discord', 'message_id': msg})
        if did: out.append((t['id'], t['stage'], url.rsplit('/', 1)[-1], did))
    for o in out: print(('DONE ' if live else 'WOULD ') + '#%d %s PR %s: %s' % (o[0], o[1], o[2], ', '.join(o[3])))
    print('%d task(s)%s' % (len(out), '' if live else ' (dry run; --live to do it)'))
    return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
