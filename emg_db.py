"""
EMG Scanner — database mixin.
All DB access is here.  Targeted queries replace full-table loads.
"""
import sqlite3
import time
from datetime import datetime
from emg_constants import DB_FILE


class DBMixin:

    # ── Init ──────────────────────────────────────────────────────────────────
    def _db_init(self, db_path=None):
        self._db_path = db_path or DB_FILE
        self._conn = sqlite3.connect(self._db_path, timeout=10)
        self._conn.execute('''CREATE TABLE IF NOT EXISTS scans(
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            scanned_at TEXT NOT NULL,
            barcode    TEXT NOT NULL,
            status     TEXT NOT NULL,
            order_no   TEXT DEFAULT '',
            case_no    TEXT DEFAULT '',
            customer   TEXT DEFAULT '',
            product    TEXT DEFAULT '',
            qty        INTEGER DEFAULT 0,
            serial     TEXT DEFAULT '',
            year_month TEXT DEFAULT '',
            supplier   TEXT DEFAULT '',
            prod_no    TEXT DEFAULT '',
            is_legacy  INTEGER DEFAULT 0,
            scan_type  TEXT DEFAULT 'OUT',
            is_converted INTEGER DEFAULT 0
        )''')
        self._conn.execute('''CREATE TABLE IF NOT EXISTS scan_errors(
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            detected_at  TEXT NOT NULL,
            error_type   TEXT NOT NULL,
            barcode      TEXT DEFAULT '',
            case_no      TEXT DEFAULT '',
            description  TEXT DEFAULT '',
            confirmed    INTEGER DEFAULT 0,
            confirmed_at TEXT DEFAULT ''
        )''')
        # Shared writer lock (single row id=1)
        self._conn.execute('''CREATE TABLE IF NOT EXISTS writer_lock(
            id            INTEGER PRIMARY KEY CHECK(id=1),
            owner_id      TEXT DEFAULT '',
            owner_name    TEXT DEFAULT '',
            heartbeat_at  REAL DEFAULT 0,
            request_from  TEXT DEFAULT '',
            request_name  TEXT DEFAULT '',
            request_at    REAL DEFAULT 0,
            status        TEXT DEFAULT 'idle'
        )''')
        self._conn.execute(
            "INSERT OR IGNORE INTO writer_lock(id,status) VALUES(1,'idle')")
        # Performance indexes
        self._conn.execute(
            'CREATE INDEX IF NOT EXISTS idx_scan_barcode ON scans(barcode)')
        self._conn.execute(
            'CREATE INDEX IF NOT EXISTS idx_scan_case ON scans(case_no)')
        self._conn.execute(
            'CREATE INDEX IF NOT EXISTS idx_scan_status ON scans(status)')
        # Migration: add scan_type column if missing (before index creation)
        try:
            self._conn.execute('ALTER TABLE scans ADD COLUMN scan_type TEXT DEFAULT "OUT"')
            self._conn.commit()
        except Exception:
            pass
        try:
            self._conn.execute('ALTER TABLE scans ADD COLUMN is_converted INTEGER DEFAULT 0')
            self._conn.commit()
        except Exception:
            pass
        self._conn.execute(
            'CREATE INDEX IF NOT EXISTS idx_scan_type ON scans(scan_type)')
        self._conn.commit()
        self._cert_map_init()

    # ── Shared writer lock (NAS mode) ────────────────────────────────────────
    def _db_get_writer_lock(self):
        cur = self._conn.execute(
            'SELECT owner_id,owner_name,heartbeat_at,request_from,request_name,request_at,status '
            'FROM writer_lock WHERE id=1')
        r = cur.fetchone()
        if not r:
            return {'owner_id': '', 'owner_name': '', 'heartbeat_at': 0,
                    'request_from': '', 'request_name': '', 'request_at': 0, 'status': 'idle'}
        return {'owner_id': r[0] or '', 'owner_name': r[1] or '',
                'heartbeat_at': r[2] or 0, 'request_from': r[3] or '',
                'request_name': r[4] or '', 'request_at': r[5] or 0, 'status': r[6] or 'idle'}

    def _db_claim_writer(self, owner_id, owner_name):
        now = time.time()
        lock = self._db_get_writer_lock()
        stale = (now - float(lock.get('heartbeat_at') or 0)) > 15
        can_take = (not lock.get('owner_id')) or stale or lock.get('owner_id') == owner_id
        if not can_take:
            return False
        self._conn.execute(
            'UPDATE writer_lock SET owner_id=?, owner_name=?, heartbeat_at=?, '
            'request_from="", request_name="", request_at=0, status="locked" WHERE id=1',
            (owner_id, owner_name, now))
        self._conn.commit()
        return True

    def _db_release_writer(self, owner_id):
        lock = self._db_get_writer_lock()
        if lock.get('owner_id') != owner_id:
            return False
        self._conn.execute(
            'UPDATE writer_lock SET owner_id="", owner_name="", heartbeat_at=0, '
            'request_from="", request_name="", request_at=0, status="idle" WHERE id=1')
        self._conn.commit()
        return True

    def _db_writer_heartbeat(self, owner_id):
        self._conn.execute(
            'UPDATE writer_lock SET heartbeat_at=?, status="locked" WHERE id=1 AND owner_id=?',
            (time.time(), owner_id))
        self._conn.commit()

    def _db_request_writer(self, request_from, request_name):
        self._conn.execute(
            'UPDATE writer_lock SET request_from=?, request_name=?, request_at=?, status="requested" WHERE id=1',
            (request_from, request_name, time.time()))
        self._conn.commit()

    def _db_clear_writer_request(self, owner_id):
        lock = self._db_get_writer_lock()
        if lock.get('owner_id') != owner_id:
            return False
        self._conn.execute(
            'UPDATE writer_lock SET request_from="", request_name="", request_at=?, status="locked" WHERE id=1',
            (time.time(),))
        self._conn.commit()
        return True

    # ── Scan writes ───────────────────────────────────────────────────────────
    def _db_save(self, r):
        self._conn.execute(
            'INSERT INTO scans(scanned_at,barcode,status,order_no,case_no,'
            'customer,product,qty,serial,year_month,supplier,prod_no,is_legacy,scan_type,is_converted)'
            ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (r['scanned_at'], r['barcode'], r['status'],
             r.get('order_no', ''), r.get('case_no', ''), r.get('customer', ''),
             r.get('product', ''), r.get('qty', 0), r.get('serial', ''),
             r.get('year_month', ''), r.get('supplier', ''), r.get('prod_no', ''),
             r.get('is_legacy', 0), r.get('scan_type', 'OUT'),
             r.get('is_converted', 0)))
        self._conn.commit()

    # ── Scan reads (targeted — avoid loading all rows) ─────────────────────
    def _db_load_all(self):
        """Load all scans — only for export/import. Avoid in hot paths."""
        cur = self._conn.execute(
            'SELECT scanned_at,barcode,status,order_no,case_no,customer,'
            'product,qty,serial,year_month,supplier,prod_no,is_legacy,scan_type,is_converted '
            'FROM scans ORDER BY id ASC')
        return [{'time': r[0], 'barcode': r[1], 'status': r[2], 'order_no': r[3],
                 'case_no': r[4], 'customer': r[5], 'product': r[6], 'qty': r[7],
                 'serial': r[8], 'year_month': r[9], 'supplier': r[10],
                 'prod_no': r[11], 'is_legacy': r[12], 'scan_type': r[13] or 'OUT',
                 'is_converted': r[14] or 0} for r in cur.fetchall()]

    def _db_scans_for_case(self, case_no):
        """Targeted: all scans for a specific case_no."""
        cur = self._conn.execute(
            'SELECT scanned_at,barcode,status,order_no,case_no,customer,'
            'product,qty,serial,year_month,supplier,prod_no,is_legacy,scan_type '
            'FROM scans WHERE case_no=? ORDER BY id ASC', (case_no,))
        return [{'time': r[0], 'barcode': r[1], 'status': r[2], 'order_no': r[3],
                 'case_no': r[4], 'customer': r[5], 'product': r[6], 'qty': r[7],
                 'serial': r[8], 'year_month': r[9], 'supplier': r[10],
                 'prod_no': r[11], 'is_legacy': r[12], 'scan_type': r[13] or 'OUT'} for r in cur.fetchall()]

    def _db_scans_for_session(self, case_no, date_str):
        """Targeted: scans for a (date, case_no) session."""
        cur = self._conn.execute(
            'SELECT scanned_at,barcode,status,order_no,case_no,customer,'
            'product,qty,serial,year_month,supplier,prod_no,is_legacy,scan_type '
            'FROM scans WHERE case_no=? AND substr(scanned_at,1,10)=? ORDER BY id ASC',
            (case_no, date_str))
        return [{'time': r[0], 'barcode': r[1], 'status': r[2], 'order_no': r[3],
                 'case_no': r[4], 'customer': r[5], 'product': r[6], 'qty': r[7],
                 'serial': r[8], 'year_month': r[9], 'supplier': r[10],
                 'prod_no': r[11], 'is_legacy': r[12], 'scan_type': r[13] or 'OUT'} for r in cur.fetchall()]

    def _db_scans_for_session_type(self, case_no, date_str, scan_type):
        """Targeted: scans for a (date, case_no, scan_type) session."""
        cur = self._conn.execute(
            'SELECT scanned_at,barcode,status,order_no,case_no,customer,'
            'product,qty,serial,year_month,supplier,prod_no,is_legacy,scan_type '
            'FROM scans WHERE case_no=? AND substr(scanned_at,1,10)=? AND scan_type=? ORDER BY id ASC',
            (case_no, date_str, scan_type))
        return [{'time': r[0], 'barcode': r[1], 'status': r[2], 'order_no': r[3],
                 'case_no': r[4], 'customer': r[5], 'product': r[6], 'qty': r[7],
                 'serial': r[8], 'year_month': r[9], 'supplier': r[10],
                 'prod_no': r[11], 'is_legacy': r[12], 'scan_type': r[13] or scan_type} for r in cur.fetchall()]

    def _db_scans_for_barcode(self, barcode):
        """Targeted: all scans for a specific barcode."""
        cur = self._conn.execute(
            'SELECT scanned_at,barcode,status,order_no,case_no,customer,'
            'product,qty,serial,year_month,supplier,prod_no,is_legacy,scan_type '
            'FROM scans WHERE barcode=? ORDER BY id ASC', (barcode,))
        return [{'time': r[0], 'barcode': r[1], 'status': r[2], 'order_no': r[3],
                 'case_no': r[4], 'customer': r[5], 'product': r[6], 'qty': r[7],
                 'serial': r[8], 'year_month': r[9], 'supplier': r[10],
                 'prod_no': r[11], 'is_legacy': r[12], 'scan_type': r[13] or 'OUT'} for r in cur.fetchall()]

    def _db_recent_scans_for_barcode(self, barcode, scan_type='OUT', limit=5):
        """Duplicate check — fast indexed lookup, filtered by scan_type."""
        cur = self._conn.execute(
            'SELECT scanned_at, case_no FROM scans '
            'WHERE barcode=? AND scan_type=? ORDER BY id DESC LIMIT ?', (barcode, scan_type, limit))
        return [(r[0], r[1]) for r in cur.fetchall()]

    def _db_sessions_summary(self):
        """
        Aggregate session list without loading every row into Python.
        Returns list of dicts with keys: date, case_no, prod_no, qty,
        is_legacy, scanned (unique OK barcodes).
        """
        # Session meta
        cur = self._conn.execute('''
            SELECT substr(scanned_at,1,10) AS date_str,
                   case_no,
                   MAX(prod_no) AS prod_no,
                   MAX(qty)     AS qty,
                   MAX(is_legacy) AS is_legacy
            FROM scans
            WHERE case_no != ''
            GROUP BY date_str, case_no
        ''')
        sessions = {}
        for r in cur.fetchall():
            sessions[(r[0], r[1])] = {
                'date': r[0], 'case_no': r[1],
                'prod_no': r[2] or '', 'qty': r[3] or 0,
                'is_legacy': r[4] or 0, 'scanned': 0, 'scanned_in': 0, 'scanned_fix': 0,
            }

        # Unique OK barcodes per session — OUT
        cur2 = self._conn.execute('''
            SELECT substr(scanned_at,1,10) AS date_str,
                   case_no,
                   COUNT(DISTINCT barcode) AS unique_ok
            FROM scans
            WHERE case_no != '' AND status='✅' AND scan_type='OUT'
            GROUP BY date_str, case_no
        ''')
        for r in cur2.fetchall():
            key = (r[0], r[1])
            if key in sessions:
                sessions[key]['scanned'] = r[2]

        # Unique OK barcodes per session — IN
        cur3 = self._conn.execute('''
            SELECT substr(scanned_at,1,10) AS date_str,
                   case_no,
                   COUNT(DISTINCT barcode) AS unique_ok
            FROM scans
            WHERE case_no != '' AND status='✅' AND scan_type='IN'
            GROUP BY date_str, case_no
        ''')
        for r in cur3.fetchall():
            key = (r[0], r[1])
            if key in sessions:
                sessions[key]['scanned_in'] = r[2]

        # Unique OK barcodes per session — FIX
        cur4 = self._conn.execute('''
            SELECT substr(scanned_at,1,10) AS date_str,
                   case_no,
                   COUNT(DISTINCT barcode) AS unique_ok
            FROM scans
            WHERE case_no != '' AND status='✅' AND scan_type='FIX'
            GROUP BY date_str, case_no
        ''')
        for r in cur4.fetchall():
            key = (r[0], r[1])
            if key in sessions:
                sessions[key]['scanned_fix'] = r[2]

        return list(sessions.values())

    def _db_scans_for_case_type(self, case_no, scan_type):
        """Targeted: all scans for a specific case_no and mode + FIX."""
        cur = self._conn.execute(
            'SELECT scanned_at,barcode,status,order_no,case_no,customer,'
            'product,qty,serial,year_month,supplier,prod_no,is_legacy,scan_type,is_converted '
            'FROM scans WHERE case_no=? AND scan_type IN (?, "FIX") ORDER BY id ASC',
            (case_no, scan_type))
        return [{'time': r[0], 'barcode': r[1], 'status': r[2], 'order_no': r[3],
                 'case_no': r[4], 'customer': r[5], 'product': r[6], 'qty': r[7],
                 'serial': r[8], 'year_month': r[9], 'supplier': r[10],
                 'prod_no': r[11], 'is_legacy': r[12], 'scan_type': r[13] or scan_type,
                 'is_converted': r[14] or 0}
                for r in cur.fetchall()]

    def _db_exists(self, barcode, scanned_at):
        cur = self._conn.execute(
            'SELECT 1 FROM scans WHERE barcode=? AND scanned_at=? LIMIT 1',
            (barcode, scanned_at))
        return cur.fetchone() is not None

    def _db_legacy_exists(self, barcode):
        cur = self._conn.execute(
            'SELECT 1 FROM scans WHERE barcode=? AND is_legacy=1 LIMIT 1',
            (barcode,))
        return cur.fetchone() is not None

    # ── Cert version map ─────────────────────────────────────────────────────
    def _cert_map_init(self):
        # Migration: drop old table if it has wrong schema (model PK instead of case_no PK)
        try:
            cur = self._conn.execute("PRAGMA table_info(cert_version_map)")
            cols = [r[1] for r in cur.fetchall()]
            if cols and 'case_no' not in cols:
                # Old schema — drop and recreate
                self._conn.execute('DROP TABLE IF EXISTS cert_version_map')
                self._conn.commit()
        except Exception:
            pass

        self._conn.execute('''CREATE TABLE IF NOT EXISTS cert_version_map(
            case_no       TEXT PRIMARY KEY,
            model         TEXT DEFAULT '',
            cert_version  TEXT DEFAULT '',
            cert_snapshot TEXT DEFAULT '',
            assigned_at   TEXT DEFAULT ''
        )''')
        self._conn.commit()
        # Migration: add cert_snapshot and assigned_at if missing
        for col in ['cert_snapshot', 'assigned_at']:
            try:
                self._conn.execute(f"ALTER TABLE cert_version_map ADD COLUMN {col} TEXT DEFAULT ''")
                self._conn.commit()
            except Exception:
                pass

    def _cert_map_get(self, case_no):
        """Get assigned cert_version + snapshot for a specific case_no."""
        cur = self._conn.execute(
            'SELECT cert_version, cert_snapshot FROM cert_version_map WHERE case_no=?', (case_no,))
        r = cur.fetchone()
        if not r:
            return None
        return r[0]  # version string only — use _cert_map_get_full for snapshot

    def _cert_map_get_full(self, case_no):
        """Get full record including snapshot and assigned_at."""
        import json as _json
        cur = self._conn.execute(
            'SELECT cert_version, cert_snapshot, assigned_at FROM cert_version_map WHERE case_no=?',
            (case_no,))
        r = cur.fetchone()
        if not r:
            return None, None, None
        ver  = r[0]
        snap = _json.loads(r[1]) if r[1] else None
        return ver, snap, r[2] or ''

    def _cert_map_set(self, case_no, model, cert_version, cert_snapshot=None):
        import json as _json
        from datetime import datetime as _dt
        snap = _json.dumps(cert_snapshot, ensure_ascii=False, default=str) if cert_snapshot else ''
        now  = _dt.now().strftime('%d/%m/%Y %H:%M:%S')
        self._conn.execute(
            'INSERT OR REPLACE INTO cert_version_map'
            '(case_no, model, cert_version, cert_snapshot, assigned_at)'            ' VALUES(?,?,?,?,?)',
            (case_no, model, cert_version, snap, now))
        self._conn.commit()

    def _cert_map_delete(self, case_no):
        self._conn.execute('DELETE FROM cert_version_map WHERE case_no=?', (case_no,))
        self._conn.commit()

    def _cert_map_all(self):
        import json as _json
        cur = self._conn.execute(
            'SELECT case_no, model, cert_version, cert_snapshot, assigned_at'
            ' FROM cert_version_map ORDER BY case_no')
        rows = []
        for r in cur.fetchall():
            snap = _json.loads(r[3]) if r[3] else None
            rows.append({'case_no': r[0], 'model': r[1],
                         'cert_version': r[2], 'cert_snapshot': snap,
                         'assigned_at': r[4] or ''})
        return rows

    # ── Error table ───────────────────────────────────────────────────────────
    def _err_save(self, error_type, barcode, case_no, description):
        self._conn.execute(
            'INSERT INTO scan_errors(detected_at,error_type,barcode,case_no,description)'
            ' VALUES(?,?,?,?,?)',
            (datetime.now().strftime('%d/%m/%Y %H:%M:%S'),
             error_type, barcode, case_no, description))
        self._conn.commit()

    def _err_load(self):
        cur = self._conn.execute(
            'SELECT id,detected_at,error_type,barcode,case_no,description,'
            'confirmed,confirmed_at FROM scan_errors ORDER BY id DESC')
        return [{'id': r[0], 'detected_at': r[1], 'error_type': r[2],
                 'barcode': r[3], 'case_no': r[4], 'description': r[5],
                 'confirmed': r[6], 'confirmed_at': r[7]} for r in cur.fetchall()]

    def _err_confirm(self, err_id):
        self._conn.execute(
            'UPDATE scan_errors SET confirmed=1, confirmed_at=? WHERE id=?',
            (datetime.now().strftime('%d/%m/%Y %H:%M:%S'), err_id))
        self._conn.commit()

    def _err_delete(self, err_id):
        self._conn.execute('DELETE FROM scan_errors WHERE id=?', (err_id,))
        self._conn.commit()
