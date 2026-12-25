"""Brain access for the personas' MCP toolbox (task #737 P2b, owner, 21 Dec 2026).

The assistants used to call the full house-brain MCP through a host script. This is their own door: POST /persona-mcp with its own token
(option persona_brain_token). Two read-only tools, brain_search and brain_read, over the WHOLE brain (parity with before) minus any path
prefix listed in the option persona_brain_exclude (for example another person's private note). Never writes: a persona leaves a note
through the assistant add-on's inbox_add route, which has its own limits."""

import posixpath

READ_MAX = 24000
SEARCH_MAX = 8


def _excluded(path, prefixes):
    p = posixpath.normpath(str(path or '').strip().lstrip('/'))   # the same spelling the brain itself reads
    return any(p.startswith(x) for x in prefixes if x)


class PersonaBrain:
    def __init__(self, brain, exclude=()):
        self.brain, self.exclude = brain, [str(x).strip().lstrip('/') for x in (exclude or []) if str(x).strip()]

    def t_brain_search(self, a):
        limit = max(1, min(int(a.get('limit') or SEARCH_MAX), SEARCH_MAX))
        if not self.exclude:
            return self.brain.t_brain_search(dict(a, limit=limit))
        raw = self.brain.t_brain_search(dict(a, limit=30))          # ask for more, then drop the excluded paths
        if not raw.startswith('- '):
            return raw
        entries, cur = [], None
        for line in raw.split('\n'):
            if line.startswith('- '):
                cur = [line]; entries.append(cur)
            elif cur is not None:
                cur.append(line)
        keep = [e for e in entries if not _excluded(e[0][2:].split(' \u2014 ')[0], self.exclude)][:limit]
        if not keep:
            return "No notes match '%s'." % str(a.get('query') or '')[:80]
        return '\n'.join('\n'.join(e) for e in keep)

    def t_brain_read(self, a):
        path = str(a.get('path') or '')
        if _excluded(path, self.exclude):
            return 'No such note. Use brain_search.'
        text = self.brain.t_brain_read(a)
        return text[:READ_MAX] + ('\n\n[Note truncated at 24,000 characters.]' if len(text) > READ_MAX else '')
