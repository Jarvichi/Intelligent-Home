"""plan_context: the facts and safety checks for the plan writer (plugin plan_writer). Port of the host script context_pack.py.
Pure functions: nothing here reads the network or a file by itself, so it is easy to test. The caller passes in the repo tree.
- addons_from_tree(tree): {add-on folder: {name, desc, files}} from a GitHub git-tree listing (names only; descriptions are filled in by the caller).
- existing(addons, docs, summary, notes): the code-made 'POSSIBLY ALREADY BUILT' lines. Outside AIs ignored 'check it is not already built' (0 of 5),
  so the facts are put in front of them instead. Whole words or stems match: 'light' must not match 'flight'.
- build(...): repo list + facts + starting paths, as plain text for the prompt.
- mask(text, roles) / guard(text): names become roles; anything that still looks private (IP, MAC, email, phone, ...) makes the item stay local.
No person names live in this file: the name-to-role list is a plugin SETTING (the repo is public)."""
import re

STOPWORDS = {'with', 'that', 'this', 'from', 'have', 'into', 'when', 'what', 'will', 'should', 'would', 'about', 'there', 'their', 'after', 'another',
             'house', 'home', 'page', 'check', 'add-on', 'list', 'show', 'shows', 'make', 'only', 'then', 'them', 'than', 'each'}

# (type, regex, flags, mask, predicate): generic privacy patterns, most specific first. Types only are ever reported, never values.
RULES = [
    ('MAC address', r'\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b', re.I, '[MAC]', None),
    ('email address', r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+', 0, '[EMAIL]', None),
    ('IP address', r'\b\d{1,3}(?:\.\d{1,3}){3}\b', 0, '[IP]', None),
    ('Discord ID', r'(?<!\d)\d{17,20}(?!\d)', 0, '[ID]', None),
    ('phone number', r'(?<![\w.])(?:\+\d|00\d|0)[\d \-().]{8,}\d', 0, '[PHONE]', lambda m: sum(c.isdigit() for c in m) >= 10),
    ('postcode', r'\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b', 0, '[POSTCODE]', None),
    ('car registration', r'\b[A-Z]{2}\d{2}\s?[A-Z]{3}\b', 0, '[REG]', None),
    ('long digit run', r'(?<![\w.])\d{7,}(?!\w)', 0, '[NUMBER]', None),
    ('street address', r'\b\d+\s+[A-Z][a-z]+\s+(?:Road|Rd|Street|St|Lane|Close|Avenue|Drive|Way|Gardens)\b', 0, '[ADDRESS]', None),
]


class Refused(Exception):
    """The text still looks private after masking: it stays local."""


def words(text):
    return set(re.findall(r'[a-z]{4,}', text.lower())) - STOPWORDS


def addons_from_tree(tree):
    """tree = the 'tree' list of GET git/trees/main?recursive=1. -> {folder: {'name', 'desc', 'files'}}; files are paths under app/ (no tests, no ihlib)."""
    out = {}
    for e in tree:
        p = e.get('path', '')
        if e.get('type') == 'tree' and '/' not in p and p.startswith('ih_'):
            out[p] = {'name': p, 'desc': '', 'files': []}
    for e in tree:
        p = e.get('path', '')
        if e.get('type') != 'blob' or not p.endswith('.py') or '/app/' not in p or '/tests/' in p:
            continue
        k = p.split('/', 1)[0]
        rel = p[len(k) + 5:]
        if k in out and not p.endswith('__init__.py') and not rel.startswith('ihlib/'):
            out[k]['files'].append(rel)
    return out


def read_config(text):
    """name and description from an add-on config.yaml (two simple lines; no YAML library needed)."""
    n = re.search(r'^name:\s*"?(.+?)"?\s*$', text or '', re.M)
    d = re.search(r'^description:\s*"?(.+?)"?\s*$', text or '', re.M)
    return (n.group(1) if n else ''), ((d.group(1) if d else '')[:220])


def doc_line(source):
    """First docstring line of a Python file's text."""
    m = re.search(r'^\s*(?:"""|\'\'\')\s*(.+)', source or '', re.M)
    return (m.group(1) if m else '')[:200]


def _doc_freq(addons):
    allf = [(k, f) for k, v in addons.items() for f in v.get('files', [])]
    toks = {(k, f): set(re.findall(r'[a-z]{3,}', f.lower())) for k, f in allf}
    df = {}
    for ts in toks.values():
        for t in ts:
            df[t] = df.get(t, 0) + 1
    return toks, df


def candidates(addons, summary, notes, n=5, min_score=0.8):
    """[(add-on, file)] whose NAMES match the to-do words, best first. Rare words count more (1/document-frequency)."""
    w = words(summary + ' ' + notes)
    toks, df = _doc_freq(addons)

    def hit(t):
        return any(t == x or (len(t) >= 5 and len(x) >= 5 and (t.startswith(x) or x.startswith(t))) for x in w)   # whole words or stems
    sc = sorted(((sum(1.0 / df[t] for t in ts if hit(t)), k, f) for (k, f), ts in toks.items()), reverse=True)
    out = []
    for score, k, f in sc[:n]:
        if score < min_score:
            break
        out.append((k, f))
    return out


def existing(addons, docs, summary, notes, n=5, min_score=0.8):
    """The 'POSSIBLY ALREADY BUILT' lines. docs = {'<add-on>/app/<file>': docstring line} (missing = no text after the colon)."""
    w = words(summary + ' ' + notes)
    out = []
    for k, f in candidates(addons, summary, notes, n, min_score):
        d = docs.get('%s/app/%s' % (k, f), '')
        out.append('- %s/app/%s' % (k, f) + (': ' + d if d else ''))
    for k, v in sorted(addons.items()):   # add-ons whose one-line description shares two or more of the to-do words
        if len(w & words(v.get('name', '') + ' ' + v.get('desc', ''))) >= 2:
            out.append('- %s (%s): %s' % (k, v.get('name', ''), v.get('desc', '')[:140]))
    return out[:n + 3]


def build(addons, docs, summary, notes, repo, guide='', max_files=3):
    """Prompt context: the house guide (a setting), the add-ons that exist, the possibly-built lines and a few starting paths."""
    lines = ['- %s: %s - %s' % (k, v.get('name', k), v.get('desc', '')[:100]) for k, v in sorted(addons.items())]
    start = ['%s/app/%s' % kf for kf in candidates(addons, summary, notes, max_files, 0.01)]
    ex = existing(addons, docs, summary, notes)
    exs = ("\n\nPOSSIBLY ALREADY BUILT (found by a code search of the repo for this to-do; check these FIRST). If one of them already does the job, "
           "begin the plan with the line 'ALREADY BUILT: <name>' and then only say what is missing:\n" + '\n'.join(ex)) if ex else ''
    return ((guide.strip() + '\n\n' if guide.strip() else '') + 'REPO (public): https://github.com/%s - add-ons that exist today:\n' % repo + '\n'.join(lines) + exs
            + ('\n\nGood files to start with (paths in the repo): ' + ', '.join(start) if start else '')
            + "\n\nIf you need more information and can't read the GitHub repo, please ask for more details instead of guessing.")


def compile_roles(roles):
    """roles = [[regex, role], ...] from the settings -> [(compiled, role)]. Bad regexes are skipped."""
    out = []
    for r in roles or []:
        try:
            out.append((re.compile(r[0], re.I), str(r[1])))
        except (re.error, IndexError, TypeError):
            continue
    return out


def mask_roles(text, roles, keep=()):
    """Names become roles. Text in `keep` (the public repo link) is left readable."""
    marks = {}
    for i, k in enumerate(keep):
        marks['\x00K%d\x00' % i] = k
        text = text.replace(k, '\x00K%d\x00' % i)
    for rx, role in roles:
        text = rx.sub(role, text)
    for m, k in marks.items():
        text = text.replace(m, k)
    return text


def scrub(text, keep=()):
    """-> (masked text, [types found]). Types only, never values."""
    found = set()
    marks = {}
    for i, k in enumerate(keep):
        marks['\x00K%d\x00' % i] = k
        text = text.replace(k, '\x00K%d\x00' % i)
    for kind, pat, fl, rep, pred in RULES:
        def sub(m, kind=kind, rep=rep, pred=pred):
            if pred and not pred(m.group(0)):
                return m.group(0)
            found.add(kind)
            return rep
        text = re.sub(pat, sub, text, flags=fl)
    for m, k in marks.items():
        text = text.replace(m, k)
    return text, sorted(found)


def guard(text, roles, keep=()):
    """Mask names, then the generic patterns; refuse (Refused) when anything still checks as private or no role list is configured (fail closed).
    -> (clean text, [types masked])."""
    if not roles:
        raise Refused('no name-to-role list in the settings')
    clean, found = scrub(text, keep)   # patterns first: an email's name part must not be turned into a role first
    clean = mask_roles(clean, roles, keep)
    left = scrub(clean, keep)[1]
    if left:
        raise Refused('still private after masking: ' + ', '.join(left))
    return clean, found


def slug(t):
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', t.lower())).strip('-')[:50].rstrip('-')
