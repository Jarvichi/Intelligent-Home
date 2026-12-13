"""Build the smb.conf text from the add-on options (stdlib only).

Usage: make_conf.py <options.json> <conf-out> [root]
Also prints, to stdout, the login names (one per line) so run.sh can create them.
"""
import json
import re
import sys

NAME_RE = re.compile(r'^[a-z][a-z0-9_]{0,30}$')
RESERVED = {'guest', 'family', 'brain', 'global', 'root'}

HEAD = """[global]
  workgroup = WORKGROUP
  server string = House files
  server min protocol = SMB2
  smb ports = 445
  disable netbios = yes
  map to guest = Never
  restrict anonymous = 2
  hosts allow = {hosts}
  hosts deny = 0.0.0.0/0
  follow symlinks = no
  wide links = no
  unix extensions = no
  load printers = no
  printing = bsd
  printcap name = /dev/null
  disable spoolss = yes
  logging = file
  log file = {root}/_samba_log/log.%m
  log level = 2
  max log size = 1000
  # Apple clients (iPhone Files, Mac) need these or show folders read-only
  vfs objects = catia fruit streams_xattr
  fruit:metadata = stream
  fruit:model = MacSamba
  fruit:posix_rename = yes
  fruit:nfs_aces = no
  ea support = yes
"""


def user_names(opts):
    names = []
    for u in opts.get('users') or []:
        n = (u or {}).get('name', '')
        if NAME_RE.match(n) and n not in RESERVED and n not in names:
            names.append(n)
    return names


def build(opts, root='/share/files'):
    names = user_names(opts)
    hosts = ' '.join(['127.0.0.1'] + list(opts.get('allow_hosts') or []))
    out = [HEAD.format(hosts=hosts, root=root)]
    for n in names:
        out.append("[%s]\n  path = %s/%s\n  valid users = %s\n  read only = no\n"
                   "  create mask = 0600\n  directory mask = 0700\n" % (n, root, n, n))
    everyone = ' '.join(names)
    out.append("[family]\n  path = %s/family\n  valid users = %s\n  force group = hf_family\n"
               "  read only = no\n  create mask = 0660\n  directory mask = 0770\n" % (root, everyone))
    out.append("[guest]\n  path = %s/guest\n  valid users = %s guest\n  force group = hf_guest\n"
               "  read only = no\n  create mask = 0660\n  directory mask = 0770\n" % (root, everyone))
    brain = opts.get('brain_user') or ''
    if brain in names:
        out.append("[brain]\n  comment = Owner only (Obsidian vault)\n  path = /share/brain\n"
                   "  valid users = %s\n  force user = root\n  read only = no\n" % brain)
    return '\n'.join(out), names


def main(argv):
    with open(argv[1]) as f:
        opts = json.load(f)
    text, names = build(opts, argv[3] if len(argv) > 3 else '/share/files')
    with open(argv[2], 'w') as f:
        f.write(text)
    print('\n'.join(names))


if __name__ == '__main__':
    main(sys.argv)
