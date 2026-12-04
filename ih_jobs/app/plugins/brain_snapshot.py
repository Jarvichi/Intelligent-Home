"""brain_snapshot: every day at 04:00 make a LOCAL git commit of the brain folder ("Daily snapshot <date>"), like the host brain_snapshot.sh.
Never commits if the repo has a remote (private notes must not leave the house). The project move (brain_projects_done.py --apply) stays on the host.
Settings (JSON): folder (/share/brain).
git runs with -c safe.directory=<that one folder> only (the share is owned by another user inside the add-on).
Dry: logs "would commit N files" and commits nothing (safe next to the host job). Never run live and the host job together."""
import os
import subprocess

NAME = 'brain_snapshot'
SCHEDULE = {'kind': 'daily', 'at': '04:00'}
DEFAULTS = {'folder': '/share/brain'}


def _git(folder, *args):
    return subprocess.run(['git', '-c', 'safe.directory=' + folder, '-C', folder] + list(args),
                          capture_output=True, text=True, timeout=120)


def run(ctx):
    folder = ctx.settings['folder']
    try:
        if not os.path.isdir(os.path.join(folder, '.git')):
            ctx.log('no git repo in the brain folder, skipped')
            return False
        if not os.access(folder, os.W_OK):
            ctx.log('brain folder not writable, skipped')
            return False
        r = _git(folder, 'remote')
        if r.returncode != 0:
            ctx.log('git remote failed: %s' % r.stderr.strip()[:120])
            return False
        if r.stdout.strip():
            ctx.log('brain repo has a remote: refusing')
            return False
        if ctx.dry:
            r = _git(folder, 'status', '--porcelain')
            n = len([l for l in r.stdout.splitlines() if l.strip()])
            ctx.log('[DRY] would commit %d files (nothing committed)' % n)
            return True
        if _git(folder, 'add', '-A').returncode != 0:
            ctx.log('git add failed')
            return False
        if _git(folder, 'diff', '--cached', '--quiet').returncode == 0:
            ctx.log('brain snapshot: no changes')
            return True
        msg = 'Daily snapshot %s' % ctx.now.strftime('%F')
        r = _git(folder, '-c', 'user.name=IH Jobs', '-c', 'user.email=ih@localhost', 'commit', '-qm', msg)
        ctx.log('brain snapshot committed' if r.returncode == 0 else 'git commit failed: %s' % r.stderr.strip()[:120])
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError) as e:
        ctx.log('brain snapshot error: %s' % e)
        return False
