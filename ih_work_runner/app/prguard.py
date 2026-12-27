#!/usr/bin/env python3
"""PR guard: every commit on an IH branch gets a pull request (owner decision 9 Dec 2026, after three finished games branches sat unpushed overnight).
Once an hour (and on demand) it looks at the IH clone and its worktrees under /share/ih-work:
  * a local branch with commits that are not on origin/main and no open or merged PR  -> push it and open a PR (live mode only);
    unless its content is already in main (cherry shows all applied, no diff on its files, or same-title merged PR): then report 'already merged: delete branch';
  * an open PR that GitHub says conflicts with main                                    -> merge origin/main into it when that is clean, else report;
  * uncommitted edits under an add-on folder in any worktree                           -> report (never touched).
Modes: off (does nothing), dry (looks and reports, changes nothing), live (pushes, opens PRs, merges main when clean).
The GitHub token comes only from the add-on option github_token, is passed in the environment and is never written to a file or log. Never pushes to main."""
import json, os, re, subprocess, tempfile

ROOT = os.environ.get("IHWR_PRGUARD_ROOT", "/share/ih-work")
REPO = "Jarvichi/Intelligent-Home"
MAIN_CLONE = "ih"          # folder under ROOT that holds the clone
ADDON_RE = re.compile(r"^ih_[a-z0-9_]+/")
COAUTHOR = "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
PR_FOOT = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"
CRED = "!f() { echo username=x-access-token; echo password=$GH_TOKEN; }; f"


def _run(args, cwd, token="", timeout=120):
    env = dict(os.environ)
    if token: env["GH_TOKEN"] = token
    env["GIT_TERMINAL_PROMPT"] = "0"
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def git(cwd, *a, token=""):
    return _run(["git", "-c", "safe.directory=*", "-c", "credential.helper=" + CRED, "-c", "user.name=Home Assistant Claude",
                 "-c", "user.email=noreply@anthropic.com", *a], cwd, token)


def gh_json(cwd, args, token):
    rc, out, err = _run(["gh", *args], cwd, token)
    if rc != 0: raise RuntimeError("gh failed: " + scrub(err))
    return json.loads(out or "null")


def scrub(text, token=""):
    s = str(text)
    if token: s = s.replace(token, "[hidden]")
    return re.sub(r"(gh[pousr]_\w+|github_pat_\w+|x-access-token:[^@\s]+)", "[hidden]", s)[:200]


def worktrees(clone):
    rc, out, _ = git(clone, "worktree", "list", "--porcelain")
    paths = [l[9:] for l in out.splitlines() if l.startswith("worktree ")] if rc == 0 else []
    return [p for p in paths if os.path.isdir(p)]


def dirty_addon_files(path):
    rc, out, _ = git(path, "status", "--porcelain")
    files = [l.split(None, 1)[1].split(" -> ")[-1].strip('"') for l in out.splitlines() if len(l.split(None, 1)) == 2] if rc == 0 else []
    return [f for f in files if ADDON_RE.match(f)]


def local_branches(clone):
    rc, out, _ = git(clone, "for-each-ref", "--format=%(refname:short)", "refs/heads")
    return [b for b in out.splitlines() if b and b != "main"] if rc == 0 else []


def ahead_of_main(clone, b):
    rc, out, _ = git(clone, "rev-list", "--count", "origin/main.." + b)
    return int(out) if rc == 0 and out.isdigit() else 0


def unpushed(clone, b):
    if git(clone, "rev-parse", "--verify", "-q", "origin/" + b)[0] != 0: return True
    rc, out, _ = git(clone, "rev-list", "--count", "origin/%s..%s" % (b, b))
    return rc == 0 and out.isdigit() and int(out) > 0


def new_commits(clone, b, fallback):
    """Commits of b that origin/main does not have as an equal patch (git cherry '+'); falls back to the plain count."""
    rc, out, _ = git(clone, "cherry", "origin/main", b)
    if rc != 0: return fallback
    return sum(1 for l in out.splitlines() if l.startswith("+"))


def tip(clone, b): return git(clone, "rev-parse", b)[1]


def subject(clone, b): return git(clone, "log", "-1", "--format=%s", b)[1] or b


def already_merged(clone, b, prs):
    """Why branch b needs no PR because its content is already in origin/main, else ''.
    Three checks: every commit applied upstream (git cherry '-'), no remaining difference on the files it touches
    (covers squash merges and re-created commits), or a merged PR with the same title."""
    rc, out, _ = git(clone, "cherry", "origin/main", b)
    lines = [l for l in out.splitlines() if l.strip()] if rc == 0 else []
    if lines and all(l.startswith("-") for l in lines): return "every commit is already in main"
    rc, out, _ = git(clone, "diff", "--name-only", "origin/main..." + b)
    files = [f for f in out.splitlines() if f] if rc == 0 else []
    # changelog / version text differs when main got the same change under another version (PRs 604, 605): compare the other files
    code = [f for f in files if not f.endswith(("CHANGELOG.md", "config.yaml", "manifest.json"))]
    if files and code and git(clone, "diff", "--quiet", "origin/main", b, "--", *code)[0] == 0:
        return "no difference from main on the files it touches" + (" (changelog/version text aside)" if code != files else "")
    title = subject(clone, b)
    if any(p.get("state") == "MERGED" and p.get("title") == title for p in prs): return "a PR with the same title is already merged"
    return ""


def merge_main_clean(clone, b, token, live):
    """Merge origin/main into branch b in a throwaway worktree. Returns 'merged', 'conflict' or 'error: ...'. Dry: only tests with --no-commit and aborts."""
    tmp = tempfile.mkdtemp(prefix="guard-", dir=ROOT)
    wt = os.path.join(tmp, "wt")
    try:
        rc, _, err = git(clone, "worktree", "add", "--detach", wt, b)
        if rc != 0: return "error: " + scrub(err, token)
        rc, _, _ = git(wt, "merge", "--no-commit", "--no-ff", "origin/main")
        if rc != 0:
            git(wt, "merge", "--abort"); return "conflict"
        if not live:
            git(wt, "merge", "--abort"); return "clean"
        if git(wt, "commit", "-q", "-m", "Merge main\n\n" + COAUTHOR)[0] != 0: return "error: commit failed"
        rc, _, err = git(wt, "push", "origin", "HEAD:refs/heads/" + b, token=token)
        if rc != 0: return "error: " + scrub(err, token)
        git(clone, "fetch", "-q", "origin", b, token=token)
        git(clone, "branch", "-f", b, "origin/" + b) if b not in checked_out(clone) else None
        return "merged"
    finally:
        git(clone, "worktree", "remove", "--force", wt)
        try: os.rmdir(tmp)
        except OSError: pass


def checked_out(clone):
    rc, out, _ = git(clone, "worktree", "list", "--porcelain")
    return {l[len("branch refs/heads/"):] for l in out.splitlines() if l.startswith("branch refs/heads/")}


def scan(mode, token, root=None, gh=None):
    """One pass. Returns {'mode','checked','actions':[...],'attention':[...],'error':''}. Never raises."""
    root = root or ROOT; gh = gh or gh_json
    res = {"mode": mode, "checked": 0, "actions": [], "attention": [], "error": ""}
    if mode == "off": return res
    clone = os.path.join(root, MAIN_CLONE)
    if not os.path.isdir(clone): res["error"] = "no clone at " + clone; return res
    live = mode == "live" and bool(token)
    if mode == "live" and not token: res["attention"].append("github_token is empty: running as dry")
    try:
        if git(clone, "fetch", "-q", "origin", token=token)[0] != 0: res["error"] = "git fetch failed"; return res
        prs = gh(clone, ["pr", "list", "-R", REPO, "--state", "all", "--limit", "200", "--json", "number,state,title,headRefName,headRefOid,mergeable"], token) or []
        by_head = {}
        for p in prs: by_head.setdefault(p["headRefName"], []).append(p)
        merged_tips = {p.get("headRefOid") for p in prs if p["state"] == "MERGED"}  # a tip merged under any branch name counts
        for b in local_branches(clone):
            ahead = ahead_of_main(clone, b)
            if ahead == 0: continue
            res["checked"] += 1
            mine = by_head.get(b, [])
            opened = [p for p in mine if p["state"] == "OPEN"]
            if tip(clone, b) in merged_tips: continue
            if not opened and any(p["state"] == "CLOSED" and p.get("headRefOid") == tip(clone, b) for p in mine):
                res["attention"].append("%s: its PR was closed by a person: not reopened (Next: delete the branch, or add a commit to raise a new PR)" % b); continue
            if not opened:
                why = already_merged(clone, b, prs)
                if why: res["attention"].append("%s: already merged: delete branch (%s). Next: git branch -D %s" % (b, why, b)); continue
                if not live: res["attention"].append("%s: %d new commit(s), no PR (dry: not opened). Next: run the guard in live mode or open a PR" % (b, new_commits(clone, b, ahead))); continue
                if unpushed(clone, b) and git(clone, "push", "origin", "%s:refs/heads/%s" % (b, b), token=token)[0] != 0:
                    res["attention"].append("%s: push failed. Next: push it by hand from its worktree" % b); continue
                rc, out, err = _run(["gh", "pr", "create", "-R", REPO, "--base", "main", "--head", b, "--title", subject(clone, b)[:120],
                                     "--body", "Opened by the PR guard: this branch had commits and no pull request. Check the add-on version bump and CHANGELOG.\n\n" + PR_FOOT], clone, token)
                res["actions"].append("%s: PR opened" % b if rc == 0 else "%s: PR failed (%s)" % (b, scrub(err, token)))
                continue
            pr = opened[0]
            if unpushed(clone, b):
                if live and git(clone, "push", "origin", "%s:refs/heads/%s" % (b, b), token=token)[0] == 0: res["actions"].append("%s: pushed new commits to PR #%s" % (b, pr["number"]))
                else: res["attention"].append("%s: unpushed commits on PR #%s. Next: push it (or run the guard in live mode)" % (b, pr["number"]))
            if pr.get("mergeable") == "CONFLICTING":
                r = merge_main_clean(clone, b, token, live)
                if r == "merged": res["actions"].append("%s: merged main into PR #%s" % (b, pr["number"]))
                else: res["attention"].append("PR #%s (%s) conflicts with main: %s" % (pr["number"], b, "needs a person. Next: merge main by hand in the %s worktree" % b if r == "conflict" else r))
        for w in worktrees(clone):
            files = dirty_addon_files(w)
            if files: res["attention"].append("uncommitted add-on edits in %s: %d file(s), e.g. %s. Next: commit or discard in %s" % (os.path.basename(w), len(files), files[0], os.path.basename(w)))
    except Exception as e:
        res["error"] = "%s: %s" % (type(e).__name__, scrub(e, token))
    return res
