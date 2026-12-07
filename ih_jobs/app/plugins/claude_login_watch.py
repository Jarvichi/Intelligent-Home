"""claude_login_watch: Discord DM when the Claude login on the Home Assistant terminal is lost or about to expire.
An add-on cannot run `claude` or read the terminal's login, so a tiny host script (claude_scripts/login_watch/login_watch.py, tmux `loginwatch`) runs
`claude auth status` every 5 minutes (it reads the stored login, no model call, no tokens) and writes the answer to a file on /share. This plugin reads that file.
Settings (JSON in plugins[].settings); defaults in brackets:
  user_id, token_option        Discord user id to DM; add-on option holding the bot token [discord_token]
  status_file                  [/share/claude_login/status.json]  {"loggedIn": bool, "expiresAt": ISO or null, "checked": epoch seconds}
  warn_days [3]                DM once a day while the login expires within this many days
  repeat_h [3]                 repeat the 'logged out' DM every N hours while it stays lost
  stale_min [20]               DM once if the file has not been updated for this long (the host check stopped)
  minutes [5]                  how often this job runs
DMs: logged out (and again every repeat_h), back again (once), expiring soon (once a day), host check stopped (once, and 'running again' when it recovers).
State 'state' = {bad_since, last_alert, warned_day, stale_since, stale_sent}. Dry: logs what it would DM, saves nothing."""
import datetime as dt
import json

NAME = 'claude_login_watch'
SCHEDULE = {'kind': 'every', 'minutes': 5}
DEFAULTS = {'user_id': '', 'token_option': 'discord_token', 'status_file': '/share/claude_login/status.json', 'warn_days': 3, 'repeat_h': 3, 'stale_min': 20, 'minutes': 5}
FIX = 'In the HA terminal run `claude auth login`.'


def _read(path):
    try:
        with open(path) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def run(ctx):
    s = ctx.settings
    if not s.get('user_id'):
        ctx.log('not configured (needs user_id in settings)')
        return True
    now = ctx.now.timestamp()
    st = ctx.state.load('state') or {}
    msgs = []

    def dm(text):
        ctx.log('DM: ' + text)
        if ctx.dry:
            return True
        return bool(ctx.discord.dm(s['user_id'], text, token_option=s['token_option']))

    d = _read(s['status_file'])
    checked = d.get('checked') if d else None
    stale = not isinstance(checked, (int, float)) or now - checked > s['stale_min'] * 60
    if stale:
        if st.get('stale_since') is None:
            st['stale_since'] = now
        if not st.get('stale_sent') and now - st['stale_since'] >= 0:
            if dm('⚠️ The Claude login check on the HA terminal has stopped (no new result for %d min). I cannot tell if the login is fine. Check the `loginwatch` tmux session.' % s['stale_min']):
                st['stale_sent'] = True
    else:
        if st.get('stale_sent'):
            dm('The Claude login check is running again.')
        st['stale_since'] = None
        st['stale_sent'] = False
        if not d.get('loggedIn'):
            if st.get('bad_since') is None:
                st['bad_since'], st['last_alert'] = now, None
            if st.get('last_alert') is None or now - st['last_alert'] >= s['repeat_h'] * 3600:
                if dm('Claude is **logged out** on the HA terminal login. ' + FIX):
                    st['last_alert'] = now
        else:
            if st.get('bad_since') is not None:
                dm('Claude login is **back** (it was out for about %d min).' % ((now - st['bad_since']) / 60))
                st['bad_since'] = None
            left = None
            try:
                exp = d.get('expiresAt')
                if exp:
                    left = (dt.datetime.fromisoformat(str(exp).replace('Z', '+00:00')) - ctx.now).total_seconds() / 86400
            except ValueError:
                left = None
            today = ctx.now.strftime('%Y-%m-%d')
            if left is not None and left < s['warn_days'] and st.get('warned_day') != today:
                if dm('Claude login expires in about %.1f days (%s). Renew it soon: `claude auth login` in the HA terminal.' % (max(left, 0), str(d.get('expiresAt'))[:10])):
                    st['warned_day'] = today
    if not ctx.dry:
        ctx.state.save('state', st)
    return True
