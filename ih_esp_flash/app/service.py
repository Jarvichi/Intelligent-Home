"""ih_esp_flash service: the database and the one-flash-at-a-time job. stdlib only."""
import os
import threading

import flasher
from ihlib import db

MIGRATIONS = [
    (1, 'CREATE TABLE boards(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, chip TEXT NOT NULL, notes TEXT NOT NULL DEFAULT "")'),
    (2, 'CREATE TABLE firmware(id INTEGER PRIMARY KEY, filename TEXT NOT NULL UNIQUE, size INTEGER NOT NULL, sha256 TEXT NOT NULL, '
        'keeps_ble INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT "", uploaded_at TEXT NOT NULL)'),
    (3, 'CREATE TABLE flashes(id INTEGER PRIMARY KEY, board TEXT NOT NULL, firmware TEXT NOT NULL, port TEXT NOT NULL, '
        'offset TEXT NOT NULL, erase INTEGER NOT NULL, started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL, '
        'message TEXT NOT NULL DEFAULT "", backup TEXT NOT NULL DEFAULT "", log TEXT NOT NULL DEFAULT "")'),
]
START_BOARDS = ('bedroom', 'snug', 'guest bedroom', 'living room')   # chip stays 'unknown' until the owner sets it
BLE_NOTE = 'chip UNCONFIRMED: set C6 or S3 before the first flash'


def rows(cur):
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


class Service:
    def __init__(self, data_dir, enabled, runner=flasher.real_runner, port_lister=flasher.list_ports, backup_mb=4, clock=None):
        self.data = data_dir
        self.fw_dir = os.path.join(data_dir, 'firmware')
        self.bk_dir = os.path.join(data_dir, 'backups')
        for d in (self.fw_dir, self.bk_dir):
            os.makedirs(d, exist_ok=True)
        self.db = db.open_db(os.path.join(data_dir, 'ih.db'), MIGRATIONS, snapshot_dir=os.path.join(data_dir, 'db_snapshots'))
        self.enabled = enabled
        self.runner = runner
        self.port_lister = port_lister
        self.backup_bytes = int(backup_mb) * 1024 * 1024
        self.lock = threading.Lock()
        self.job = {'id': 0, 'running': False, 'lines': [], 'status': 'idle', 'message': ''}
        if not self.db.query('SELECT 1 FROM boards LIMIT 1'):
            for n in START_BOARDS:
                self.db.execute('INSERT INTO boards(name, chip, notes) VALUES(?,?,?)', (n, flasher.UNKNOWN, BLE_NOTE))

    # ---- reads
    def state(self):
        c = self.db.con
        return {
            'enabled': self.enabled,
            'ports': self.port_lister(),
            'boards': rows(c.execute('SELECT * FROM boards ORDER BY name')),
            'firmware': rows(c.execute('SELECT * FROM firmware ORDER BY uploaded_at DESC')),
            'flashes': rows(c.execute('SELECT id,board,firmware,port,offset,erase,started_at,finished_at,status,message,backup FROM flashes ORDER BY id DESC LIMIT 20')),
            'chips': list(flasher.CHIPS),
            'job': {k: self.job[k] for k in ('id', 'running', 'status', 'message')},
        }

    def flash_log(self, flash_id):
        r = self.db.query('SELECT log FROM flashes WHERE id=?', (flash_id,))
        return r[0][0] if r else None

    def job_lines(self, since=0):
        return self.job['lines'][since:]

    def _one(self, table, key, value):
        r = rows(self.db.con.execute('SELECT * FROM %s WHERE %s=?' % (table, key), (value,)))
        return r[0] if r else None

    # ---- boards and firmware
    def save_board(self, name, chip, notes=''):
        if not flasher.NAME_RE.match(name or ''):
            raise flasher.Refused('The board name must be 1 to 40 letters, digits, spaces, dot, dash or underscore.')
        if chip not in flasher.CHIPS and chip != flasher.UNKNOWN:
            raise flasher.Refused('The chip must be ESP32-C6, ESP32-S3 or unknown.')
        self.db.execute('INSERT INTO boards(name, chip, notes) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET chip=excluded.chip, notes=excluded.notes',
                        (name, chip, (notes or '')[:300]))

    def delete_board(self, board_id):
        self.db.execute('DELETE FROM boards WHERE id=?', (int(board_id),))

    def add_firmware(self, filename, data, keeps_ble, note=''):
        sha = flasher.check_firmware_bytes(filename, data)
        path = os.path.join(self.fw_dir, filename)
        tmp = path + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
        self.db.execute('INSERT INTO firmware(filename,size,sha256,keeps_ble,note,uploaded_at) VALUES(?,?,?,?,?,?) '
                        'ON CONFLICT(filename) DO UPDATE SET size=excluded.size, sha256=excluded.sha256, keeps_ble=excluded.keeps_ble, '
                        'note=excluded.note, uploaded_at=excluded.uploaded_at',
                        (filename, len(data), sha, 1 if keeps_ble else 0, (note or '')[:300], flasher.now_iso()))
        return sha

    def delete_firmware(self, fw_id):
        fw = self._one('firmware', 'id', int(fw_id))
        if fw:
            try:
                os.remove(os.path.join(self.fw_dir, fw['filename']))
            except OSError:
                pass
            self.db.execute('DELETE FROM firmware WHERE id=?', (fw['id'],))

    def set_ble(self, fw_id, keeps_ble):
        self.db.execute('UPDATE firmware SET keeps_ble=? WHERE id=?', (1 if keeps_ble else 0, int(fw_id)))

    # ---- USB actions
    def check_chip(self, board_id, port):
        """Read-only: run chip_id and compare with the board."""
        if not self.enabled:
            raise flasher.Refused('Flashing is switched off. It stays off until Andrew OKs USB access for this add-on.')
        if port not in self.port_lister():
            raise flasher.Refused('The add-on cannot see %s.' % port)
        board = self._one('boards', 'id', int(board_id))
        if not board:
            raise flasher.Refused('Pick a board.')
        lines = []
        chip = flasher.detect_chip(port, self.runner, lines.append)
        return {'chip': chip, 'matches': chip == board['chip'], 'board_chip': board['chip']}

    def start_flash(self, board_id, fw_id, port, offset=flasher.DEFAULT_OFFSET, erase=False, confirm='', ack_no_ble=False, skip_backup=False, background=True):
        board = self._one('boards', 'id', int(board_id)) if str(board_id).isdigit() else None
        fw = self._one('firmware', 'id', int(fw_id)) if str(fw_id).isdigit() else None
        flasher.preflight(self.enabled, self.port_lister(), port, board, fw, offset, confirm, ack_no_ble)
        fw_path = os.path.join(self.fw_dir, fw['filename'])
        if not os.path.isfile(fw_path):
            raise flasher.Refused('The firmware file is missing from the add-on folder. Upload it again.')
        with open(fw_path, 'rb') as f:
            if flasher.sha256_of(f.read()) != fw['sha256']:
                raise flasher.Refused('The stored firmware no longer matches its checksum. Upload it again.')
        if not self.lock.acquire(blocking=False):
            raise flasher.Refused('Another flash is already running.')
        started = flasher.now_iso()
        cur = self.db.execute('INSERT INTO flashes(board,firmware,port,offset,erase,started_at,status) VALUES(?,?,?,?,?,?,?)',
                              (board['name'], fw['filename'], port, offset, 1 if erase else 0, started, 'running'))
        flash_id = cur.lastrowid
        backup = '' if skip_backup else os.path.join(self.bk_dir, '%s-%s.bin' % (board['name'].replace(' ', '_'), started.replace(':', '')))
        self.job = {'id': flash_id, 'running': True, 'lines': [], 'status': 'running', 'message': ''}
        args = (flash_id, board, fw_path, port, offset, bool(erase), backup)
        if background:
            threading.Thread(target=self._work, args=args, daemon=True).start()
        else:
            self._work(*args)
        return flash_id

    def _work(self, flash_id, board, fw_path, port, offset, erase, backup):
        lines = self.job['lines']
        try:
            status, msg = flasher.run_flash(board, fw_path, port, offset, erase, backup, self.backup_bytes, self.runner, lines.append)
        except flasher.Refused as e:
            status, msg = 'refused', str(e)
        except Exception as e:
            status, msg = 'failed', '%s: %s' % (type(e).__name__, e)
        lines.append('=== %s: %s' % (status, msg))
        log = '\n'.join(lines)[-flasher.MAX_LOG_CHARS:]
        have_backup = backup if backup and os.path.isfile(backup) else ''
        try:
            self.db.execute('UPDATE flashes SET finished_at=?, status=?, message=?, backup=?, log=? WHERE id=?',
                            (flasher.now_iso(), status, msg, have_backup, log, flash_id))
        finally:
            self.job.update(running=False, status=status, message=msg)
            self.lock.release()
