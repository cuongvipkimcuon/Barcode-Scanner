"""
EMG Barcode Scanner v2.4
========================
SQLite-backed scanner with 5 tabs + System settings tab.
pip install openpyxl msoffcrypto-tool

File layout:
  emg_constants.py   — COLORS, FONTS, paths, default values
  emg_helpers.py     — pure functions (parse_serial_range, match_barcode, …)
  emg_db.py          — DBMixin  (all SQL, indexed queries)
  emg_tab_result.py  — TabResultMixin
  emg_tab_mgmt.py    — TabMgmtMixin
  emg_tab_quality.py — TabQualityMixin
  emg_tab_history.py — TabHistoryMixin
  emg_tab_errlog.py  — TabErrlogMixin
  emg_tab_system.py  — TabSystemMixin  (NEW — password, thresholds, sounds)
  barcode_scanner_v2_3.py — BarcodeApp (this file)
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import openpyxl, re, os, json, sqlite3
from datetime import datetime
from collections import deque
import socket
import getpass
import time

try:
    import msoffcrypto, io as _io
    HAS_CRYPT = True
except ImportError:
    HAS_CRYPT = False

# ── Local modules ─────────────────────────────────────────────────────────────
from emg_constants import (
    DB_FILE, CONFIG_FILE, PAGE_SIZE,
    DEFAULT_DUPLICATE_GAP_SECS, DEFAULT_CONSECUTIVE_FOREIGN_THRESH,
    DEFAULT_SYSTEM_PASSWORD, COLORS, FONTS,
)
from emg_helpers import parse_serial_range, match_barcode, compress_missing
from emg_db          import DBMixin
from emg_tab_result  import TabResultMixin
from emg_tab_mgmt    import TabMgmtMixin
from emg_tab_quality import TabQualityMixin
from emg_tab_history import TabHistoryMixin
from emg_tab_errlog  import TabErrlogMixin
from emg_tab_system  import TabSystemMixin
from emg_tab_certmap import TabCertMapMixin


# ─── Main App ─────────────────────────────────────────────────────────────────
class BarcodeApp(
    DBMixin,
    TabCertMapMixin,
    TabResultMixin,
    TabMgmtMixin,
    TabQualityMixin,
    TabHistoryMixin,
    TabErrlogMixin,
    TabSystemMixin,
    tk.Tk,
):
    def __init__(self):
        tk.Tk.__init__(self)
        self.title("EMG Barcode Scanner v2.4")
        self.geometry("1340x860")
        self.configure(bg=COLORS['bg_dark'])
        self.minsize(960, 640)

        self._scan_type = 'OUT'  # default
        self.cert_data  = {}           # (model, version) → cert dict
        # ── Config loaded first (thresholds, passwords, sound paths) ──────────
        self.cfg = self._load_config_full()
        self._db_mode = self.cfg.get('db_mode', 'personal')
        self._shared_db_path = self.cfg.get('shared_db_path', '')
        self._writer_heartbeat_job = None
        self._writer_poll_job = None
        self._writer_request_popup_ts = 0
        self._machine_id = f"{socket.gethostname()}::{getpass.getuser()}"
        self._machine_name = f"{socket.gethostname()} ({getpass.getuser()})"
        self._is_writer = False

        # ── State ─────────────────────────────────────────────────────────────
        self.data         = []   # Excel rows
        self.scan_history = []   # recent 20 in-memory (for mini tree)
        self.current_file = None
        self._auto_job    = None
        self._mgmt_refresh_job = None   # debounced refresh
        self._on_top      = tk.BooleanVar(value=False)
        self._known_prefixes = set()    # cached from Excel
        self._prefixes_dirty = True

        # pagination state
        self._mgmt_rows = []; self._mgmt_page = 0
        self._hist_rows = []; self._hist_page = 0
        self._hist_ctx  = None
        self._err_rows  = []; self._err_page  = 0
        self._err_date_var = None   # set during _build_ui

        # Session inference — sliding window
        self._scan_window         = deque(maxlen=10)
        self._consecutive_foreign = 0

        self._db_init(self._get_configured_db_path())
        self._build_ui()
        self._apply_tv_style()
        self.after(100, self._autoload_default_file)
        self.after(500, self._refresh_mgmt)
        self.after(800, self._writer_start_watchdog)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        try:
            self._writer_stop_watchdog()
            if self._db_mode == 'shared':
                self._db_release_writer(self._machine_id)
            self._conn.close()
        except Exception:
            pass
        self.destroy()

    def _get_configured_db_path(self):
        if self._db_mode == 'shared' and self._shared_db_path:
            return self._shared_db_path
        return DB_FILE

    # ── Config persistence ────────────────────────────────────────────────────
    def _load_config_full(self):
        """Load all config (Excel path + system settings) from JSON file."""
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_config_full(self):
        """Persist the full cfg dict."""
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _save_config(self, fp):
        """Save only the default_excel path (called after file load)."""
        self.cfg['default_excel'] = fp
        self._save_config_full()

    def _save_cert_config(self, fp):
        """Save cert file path to config."""
        self.cfg['default_cert'] = fp
        self._save_config_full()

    def _clear_default_file(self):
        self.cfg.pop('default_excel', None)
        self._save_config_full()
        self.lbl_file.config(text="Đã xoá mặc định", fg=COLORS['warning'])

    def _autoload_default_file(self):
        p = self.cfg.get('default_excel', '')
        if p and os.path.exists(p):
            self._load_file(p)
        cp = self.cfg.get('default_cert', '')
        if cp and os.path.exists(cp):
            self._load_cert_file(cp)
            if hasattr(self, 'lbl_cert_file'):
                self.lbl_cert_file.config(
                    text=f"📋 {os.path.basename(cp)}", fg=COLORS['accent'])
        # Load recent 20 into memory for mini history
        self.scan_history = self._db_load_recent(20)
        self._update_mini_history()
        self.after(200, self._refresh_errlog)

    # ── UI shell ──────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Top bar
        top = tk.Frame(self, bg=COLORS['bg_mid'], pady=10)
        top.pack(fill='x')
        tk.Label(top, text="📦  EMG Barcode Scanner",
                 font=FONTS['h2'], bg=COLORS['bg_mid'],
                 fg=COLORS['accent']).pack(side='left', padx=16)
        self.lbl_file = tk.Label(top, text="Excel: chưa mở file", font=FONTS['body'],
                                  bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_file.pack(side='left', padx=10)
        self.lbl_cert_file = tk.Label(top, text="Data: chưa load", font=FONTS['body'],
                                       bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_cert_file.pack(side='left', padx=8)
        self.lbl_db_mode = tk.Label(top, text="DB: Personal | 🟢 GHI", font=FONTS['body'],
                                    bg=COLORS['bg_mid'], fg=COLORS['accent'])
        self.lbl_db_mode.pack(side='left', padx=8)
        self.btn_ontop = tk.Button(top, text="📌 Ghim", font=FONTS['body'],
                                    bg=COLORS['bg_mid'], fg=COLORS['text_muted'],
                                    relief='flat', bd=0, padx=10, pady=6,
                                    cursor='hand2', command=self._toggle_on_top)
        self.btn_ontop.pack(side='right', padx=4)
        self.lbl_count = tk.Label(top, text="0 bản ghi", font=FONTS['body'],
                                   bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_count.pack(side='right', padx=16)

        # Scan bar
        sbar = tk.Frame(self, bg=COLORS['bg_light'], pady=12)
        sbar.pack(fill='x')
        tk.Label(sbar, text="🔍 Quét:", font=FONTS['h3'],
                 bg=COLORS['bg_light'], fg=COLORS['text']).pack(side='left', padx=16)
        self.barcode_var = tk.StringVar()
        self.barcode_var.trace_add('write', self._on_barcode_change)
        self.entry = tk.Entry(sbar, textvariable=self.barcode_var,
                              font=FONTS['big'], width=18, bg='#0d1b2a',
                              fg=COLORS['accent'], insertbackground=COLORS['accent'],
                              relief='flat', bd=8)
        self.entry.pack(side='left', padx=6)
        self.entry.bind('<Return>', self._search)
        self.entry.bind('<KP_Enter>', self._search)
        self._btn(sbar, "Tìm", self._search, COLORS['success'], 6).pack(side='left', padx=4)
        self._btn(sbar, "Xoá", lambda: self.barcode_var.set(''), '#555', 4).pack(side='left', padx=2)
        self.lbl_status = tk.Label(sbar, text="Sẵn sàng...", font=FONTS['h3'],
                                    bg=COLORS['bg_light'], fg=COLORS['text_muted'])
        self.lbl_status.pack(side='left', padx=24)

        # Scan type toggle
        self.btn_scan_in  = tk.Button(sbar, text="📥 Đầu vào", font=FONTS['body'],
                                       bg=COLORS['bg_light'], fg=COLORS['text_muted'],
                                       relief='flat', bd=0, padx=10, pady=6,
                                       cursor='hand2', command=self._switch_to_in)
        self.btn_scan_in.pack(side='right', padx=2)
        self.btn_scan_out = tk.Button(sbar, text="📤 Đầu ra", font=FONTS['body'],
                                       bg=COLORS['success'], fg=COLORS['white'],
                                       relief='flat', bd=0, padx=10, pady=6,
                                       cursor='hand2', command=self._switch_to_out)
        self.btn_scan_out.pack(side='right', padx=2)
        self.btn_scan_fix = tk.Button(sbar, text="🔧 In lại", font=FONTS['body'],
                                       bg=COLORS['bg_light'], fg=COLORS['text_muted'],
                                       relief='flat', bd=0, padx=10, pady=6,
                                       cursor='hand2', command=self._switch_to_fix)
        self.btn_scan_fix.pack(side='right', padx=2)
        tk.Label(sbar, text="Chế độ:", font=FONTS['body'],
                 bg=COLORS['bg_light'], fg=COLORS['text_muted']).pack(side='right', padx=(16,2))

        # Notebook
        s = ttk.Style()
        s.theme_use('default')
        s.configure('D.TNotebook', background=COLORS['bg_dark'])
        s.configure('D.TNotebook.Tab', background=COLORS['bg_mid'],
                    foreground=COLORS['text'], padding=[14, 8], font=FONTS['body'])
        s.map('D.TNotebook.Tab',
              background=[('selected', COLORS['bg_light'])],
              foreground=[('selected', COLORS['accent'])])
        self.nb = ttk.Notebook(self, style='D.TNotebook')
        self.nb.pack(fill='both', expand=True, padx=6, pady=6)

        self._tab_result()
        self._tab_mgmt()
        self._tab_quality()
        self._tab_history()
        self._tab_errlog()
        self._tab_data()
        self._tab_system()
        self._tab_certmap()
        self._update_db_mode_badge()

        self.entry.focus()
        self.bind_all('<Button-1>', self._refocus_entry)
        self.bind('<FocusIn>', self._on_app_focus)
        self.nb.bind('<<NotebookTabChanged>>', self._on_tab_changed)
        self.bind_all('<Key>', self._global_key_intercept)

    # ── Widget factories ──────────────────────────────────────────────────────
    def _btn(self, parent, text, cmd, bg=None, width=None):
        b = tk.Button(parent, text=text, command=cmd,
                      bg=bg or COLORS['bg_light'], fg=COLORS['white'],
                      font=FONTS['body'], relief='flat', bd=0,
                      padx=12, pady=6, cursor='hand2',
                      activebackground=COLORS['accent'], activeforeground='black')
        if width:
            b.config(width=width)
        return b

    def _stat_lbl(self, parent, title, value):
        f = tk.Frame(parent, bg=COLORS['bg_light'], padx=16, pady=6)
        f.pack(side='left', padx=6)
        tk.Label(f, text=title, font=FONTS['body'],
                 bg=COLORS['bg_light'], fg=COLORS['text_muted']).pack()
        lbl = tk.Label(f, text=value, font=FONTS['h2'],
                       bg=COLORS['bg_light'], fg=COLORS['accent'])
        lbl.pack()
        return lbl

    # ── Style ─────────────────────────────────────────────────────────────────
    def _apply_tv_style(self):
        s = ttk.Style()
        s.configure('Treeview',
                    background=COLORS['row_even'], foreground=COLORS['text'],
                    fieldbackground=COLORS['row_even'], rowheight=28, font=FONTS['body'])
        s.configure('Treeview.Heading',
                    background=COLORS['bg_light'], foreground=COLORS['accent'],
                    font=FONTS['h3'], relief='flat')
        s.map('Treeview',
              background=[('selected', COLORS['bg_light'])],
              foreground=[('selected', COLORS['accent'])])

    # ── Focus / keyboard helpers ──────────────────────────────────────────────
    def _global_key_intercept(self, event):
        w = event.widget
        if isinstance(w, (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox, tk.Spinbox)):
            return
        if not event.char or not event.char.isprintable():
            return
        self.entry.focus_set()
        self.entry.insert(tk.END, event.char)
        return 'break'

    def _on_tab_changed(self, event=None):
        try:
            tab_id = self.nb.select()
            tab_text = self.nb.tab(tab_id, 'text')
            if 'Kết quả quét' in tab_text:
                self.after(100, self.entry.focus_set)
            elif 'Dữ liệu' in tab_text:
                if not getattr(self, '_data_unlocked', False):
                    self._build_data_lock_screen()
            elif 'Hệ thống' in tab_text:
                if not self._sys_unlocked:
                    self._build_sys_lock_screen()
            elif 'Cert Version' in tab_text:
                # Cert Version tab — refresh on every visit
                self.after(50, self._cert_map_refresh)
        except Exception:
            pass

    def _tab_data(self):
        frame = tk.Frame(self.nb, bg=COLORS['bg_dark'])
        self.nb.add(frame, text='🗄️  Dữ liệu')
        self._data_frame = frame
        self._data_unlocked = False
        self._build_data_lock_screen()

    def _build_data_lock_screen(self):
        for w in self._data_frame.winfo_children():
            w.destroy()
        self._data_unlocked = False
        lock_f = tk.Frame(self._data_frame, bg=COLORS['bg_dark'])
        lock_f.place(relx=0.5, rely=0.35, anchor='center')
        tk.Label(lock_f, text="🔒 Khu vực dữ liệu", font=FONTS['h1'],
                 bg=COLORS['bg_dark'], fg=COLORS['accent']).pack(pady=(0, 8))
        tk.Label(lock_f, text="Nhập mật khẩu 1 lần để dùng các thao tác dữ liệu:",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(pady=(0, 12))
        pw_var = tk.StringVar()
        pw_e = tk.Entry(lock_f, textvariable=pw_var, show='●',
                        font=FONTS['big'], width=16, bg='#0d1b2a',
                        fg=COLORS['accent'], insertbackground=COLORS['accent'],
                        relief='flat', bd=8)
        pw_e.pack(pady=(0, 10))
        pw_e.focus_set()
        err_lbl = tk.Label(lock_f, text="", font=FONTS['body'],
                           bg=COLORS['bg_dark'], fg=COLORS['danger'])
        err_lbl.pack()

        def try_unlock(e=None):
            if pw_var.get() == self.cfg.get('system_password', DEFAULT_SYSTEM_PASSWORD):
                self._data_unlocked = True
                self._build_data_panel()
            else:
                pw_var.set('')
                err_lbl.config(text="❌ Mật khẩu không đúng")
                self._data_frame.after(1200, lambda: err_lbl.config(text=""))

        pw_e.bind('<Return>', try_unlock)
        pw_e.bind('<KP_Enter>', try_unlock)
        self._btn(lock_f, "🔓 Mở khoá", try_unlock, COLORS['accent']).pack(pady=8)

    def _build_data_panel(self):
        for w in self._data_frame.winfo_children():
            w.destroy()
        card = tk.Frame(self._data_frame, bg=COLORS['bg_mid'], padx=16, pady=14)
        card.pack(fill='x', padx=12, pady=12)
        tk.Label(card, text="🗄️ Quản lý dữ liệu", font=FONTS['h2'],
                 bg=COLORS['bg_mid'], fg=COLORS['accent']).pack(anchor='w')
        tk.Label(card, text="Mở khoá 1 lần cho phiên hiện tại.",
                 font=FONTS['body'], bg=COLORS['bg_mid'],
                 fg=COLORS['text_muted']).pack(anchor='w', pady=(2, 10))

        db_row = tk.Frame(card, bg=COLORS['bg_mid'])
        db_row.pack(fill='x', pady=(0, 8))
        tk.Label(db_row, text="DB mode:", font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['text']).pack(side='left')
        self._db_mode_var = tk.StringVar(value=self._db_mode)
        tk.Radiobutton(db_row, text='Cá nhân', variable=self._db_mode_var,
                       value='personal', command=self._data_apply_db_mode,
                       bg=COLORS['bg_mid'], fg=COLORS['text'],
                       selectcolor=COLORS['bg_light']).pack(side='left', padx=8)
        tk.Radiobutton(db_row, text='Dùng chung (NAS)', variable=self._db_mode_var,
                       value='shared', command=self._data_apply_db_mode,
                       bg=COLORS['bg_mid'], fg=COLORS['text'],
                       selectcolor=COLORS['bg_light']).pack(side='left', padx=8)

        path_row = tk.Frame(card, bg=COLORS['bg_mid'])
        path_row.pack(fill='x', pady=(0, 8))
        tk.Label(path_row, text="Link DB dùng chung:", font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['text']).pack(side='left')
        self._shared_db_var = tk.StringVar(value=self._shared_db_path)
        tk.Entry(path_row, textvariable=self._shared_db_var, font=FONTS['body'],
                 bg='#0d1b2a', fg=COLORS['accent'], insertbackground=COLORS['accent'],
                 relief='flat', bd=5, width=50).pack(side='left', padx=8)
        self._btn(path_row, "📂", self._data_browse_shared_db, '#1e5f8a', 3).pack(side='left', padx=2)
        self._btn(path_row, "🔌 Kết nối", self._data_connect_shared_db, '#1a3a4a').pack(side='left', padx=4)

        wr = tk.Frame(card, bg=COLORS['bg_mid'])
        wr.pack(fill='x', pady=(0, 8))
        self._lbl_writer_state = tk.Label(wr, text="", font=FONTS['h3'],
                                          bg=COLORS['bg_mid'], fg=COLORS['accent'])
        self._lbl_writer_state.pack(side='left')
        self._btn(wr, "✋ Xin quyền ghi", self._data_request_writer, '#2d4060').pack(side='left', padx=6)
        self._btn(wr, "✅ Nhận quyền ghi", self._data_claim_writer, '#1a4a2e').pack(side='left', padx=4)
        self._btn(wr, "↩ Nhả quyền ghi", self._data_release_writer, '#4a1a1a').pack(side='left', padx=4)

        btns = tk.Frame(card, bg=COLORS['bg_mid'])
        btns.pack(anchor='w')
        self._btn(btns, "📂 Mở Excel", self._load_file, '#1e5f8a').pack(side='left', padx=4)
        self._btn(btns, "📋 Mở Data", self._load_cert_file, '#1a3a4a').pack(side='left', padx=4)
        self._btn(btns, "📤 Xuất DB", self._export_db, '#2a3a1a').pack(side='left', padx=4)
        self._btn(btns, "📥 Import DB", self._import_data, '#1a2a3a').pack(side='left', padx=4)
        self._btn(btns, "🗑 Xoá DB", self._clear_db, '#4a1a1a').pack(side='left', padx=4)
        self._btn(btns, "🔒 Khoá lại", self._build_data_lock_screen, '#555').pack(side='left', padx=8)
        self._writer_refresh_state()

    def _data_browse_shared_db(self):
        p = filedialog.askopenfilename(
            title="Chọn file DB dùng chung",
            filetypes=[("SQLite DB", "*.db *.sqlite *.sqlite3"), ("All", "*.*")])
        if p:
            self._shared_db_var.set(p)

    def _data_connect_shared_db(self):
        p = self._shared_db_var.get().strip()
        if not p:
            messagebox.showwarning("Thiếu đường dẫn", "Hãy chọn link DB dùng chung.")
            return
        self._shared_db_path = p
        self._db_mode = 'shared'
        self.cfg['shared_db_path'] = p
        self.cfg['db_mode'] = 'shared'
        self._save_config_full()
        self._reconnect_db()
        self._writer_refresh_state()

    def _data_apply_db_mode(self):
        mode = self._db_mode_var.get()
        if mode == 'shared' and hasattr(self, '_shared_db_var') and not self._shared_db_var.get().strip():
            messagebox.showwarning("Thiếu link DB", "Hãy chọn link DB dùng chung trước khi bật chế độ NAS.")
            self._db_mode_var.set(self._db_mode)
            return
        self._db_mode = mode
        self.cfg['db_mode'] = mode
        if hasattr(self, '_shared_db_var'):
            self._shared_db_path = self._shared_db_var.get().strip()
            self.cfg['shared_db_path'] = self._shared_db_path
        self._save_config_full()
        self._reconnect_db()
        self._writer_refresh_state()

    def _reconnect_db(self):
        try:
            self._writer_stop_watchdog()
            try:
                self._conn.close()
            except Exception:
                pass
            self._db_init(self._get_configured_db_path())
            self.scan_history = self._db_load_recent(20)
            self._update_mini_history()
            self._refresh_mgmt()
            self._refresh_errlog()
            self._writer_start_watchdog()
            self.lbl_status.config(text=f"✅ Đang dùng DB: {self._get_configured_db_path()}",
                                   fg=COLORS['success'])
        except Exception as e:
            messagebox.showerror("Lỗi kết nối DB", str(e))

    def _writer_start_watchdog(self):
        self._writer_stop_watchdog()
        self._writer_poll_job = self.after(2500, self._writer_poll_tick)
        self._writer_heartbeat_job = self.after(3000, self._writer_heartbeat_tick)

    def _writer_stop_watchdog(self):
        if self._writer_poll_job:
            self.after_cancel(self._writer_poll_job)
            self._writer_poll_job = None
        if self._writer_heartbeat_job:
            self.after_cancel(self._writer_heartbeat_job)
            self._writer_heartbeat_job = None

    def _writer_poll_tick(self):
        try:
            self._writer_refresh_state()
        except Exception:
            pass
        self._writer_poll_job = self.after(2500, self._writer_poll_tick)

    def _writer_heartbeat_tick(self):
        try:
            if self._db_mode == 'shared' and self._is_writer:
                self._db_writer_heartbeat(self._machine_id)
        except Exception:
            pass
        self._writer_heartbeat_job = self.after(3000, self._writer_heartbeat_tick)

    def _writer_refresh_state(self):
        if self._db_mode != 'shared':
            self._is_writer = True
            if hasattr(self, '_lbl_writer_state'):
                self._lbl_writer_state.config(text="🟢 DB cá nhân: có quyền ghi", fg=COLORS['success'])
            self._update_db_mode_badge()
            return
        lock = self._db_get_writer_lock()
        now = time.time()
        stale = (now - float(lock.get('heartbeat_at') or 0)) > 15
        owner_id = lock.get('owner_id', '')
        owner_name = lock.get('owner_name', '') or owner_id
        if stale:
            owner_id = ''
        self._is_writer = (owner_id == self._machine_id)
        if hasattr(self, '_lbl_writer_state'):
            if self._is_writer:
                self._lbl_writer_state.config(text=f"🟢 GHI: {self._machine_name}", fg=COLORS['success'])
            elif owner_id:
                self._lbl_writer_state.config(text=f"🔵 XEM: máy ghi là {owner_name}", fg=COLORS['warning'])
            else:
                self._lbl_writer_state.config(text="⚪ Chưa có máy ghi", fg=COLORS['accent'])
        self._update_db_mode_badge(owner_name=owner_name if owner_id else '')
        req_from = lock.get('request_from', '')
        req_name = lock.get('request_name', '') or req_from
        if self._is_writer and req_from and req_from != self._machine_id:
            if (now - self._writer_request_popup_ts) > 20:
                self._writer_request_popup_ts = now
                if messagebox.askyesno("Xin quyền ghi",
                                       f"{req_name} đang xin quyền ghi.\nChấp nhận chuyển quyền?"):
                    self._db_claim_writer(req_from, req_name)
                else:
                    self._db_clear_writer_request(self._machine_id)
                self._writer_refresh_state()

    def _can_write_db(self):
        if self._db_mode != 'shared':
            return True
        self._writer_refresh_state()
        if self._is_writer:
            return True
        messagebox.showwarning("Chỉ xem", "Máy này đang ở chế độ XEM. Hãy xin quyền ghi trong tab Dữ liệu.")
        return False

    def _update_db_mode_badge(self, owner_name=''):
        if not hasattr(self, 'lbl_db_mode'):
            return
        if self._db_mode == 'shared':
            if self._is_writer:
                txt = "DB: Shared | 🟢 GHI"
                fg = COLORS['success']
            else:
                who = f" ({owner_name})" if owner_name else ""
                txt = f"DB: Shared | 🔵 XEM{who}"
                fg = COLORS['warning']
        else:
            txt = "DB: Personal | 🟢 GHI"
            fg = COLORS['accent']
        self.lbl_db_mode.config(text=txt, fg=fg)

    def _data_claim_writer(self):
        if self._db_mode != 'shared':
            return
        ok = self._db_claim_writer(self._machine_id, self._machine_name)
        if not ok:
            messagebox.showwarning("Không nhận được quyền", "Đang có máy khác giữ quyền ghi.")
        self._writer_refresh_state()

    def _data_release_writer(self):
        if self._db_mode != 'shared':
            return
        self._db_release_writer(self._machine_id)
        self._writer_refresh_state()

    def _data_request_writer(self):
        if self._db_mode != 'shared':
            messagebox.showinfo("DB cá nhân", "Bạn đang ở DB cá nhân, luôn có quyền ghi.")
            return
        self._db_request_writer(self._machine_id, self._machine_name)
        messagebox.showinfo("Đã gửi yêu cầu", "Đã gửi yêu cầu quyền ghi tới máy đang giữ quyền.")
        self._writer_refresh_state()

    def _on_app_focus(self, event=None):
        if event and event.widget is not self:
            return
        self.barcode_var.set('')
        self.entry.focus_set()

    def _refocus_entry(self, event=None):
        w = getattr(event, 'widget', None)
        if isinstance(w, (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox)):
            return
        try:
            if self.nb.index(self.nb.select()) != 0:
                return
        except Exception:
            pass
        self.after(50, self.entry.focus_set)

    def _switch_to_fix(self):
        def do_fix():
            self._scan_type = 'FIX'
            self._scan_window.clear()
            self._consecutive_foreign = 0
            self.btn_scan_fix.config(bg='#2d6a2d', fg=COLORS['white'])
            self.btn_scan_out.config(bg=COLORS['bg_light'], fg=COLORS['text_muted'])
            self.btn_scan_in.config(bg=COLORS['bg_light'], fg=COLORS['text_muted'])
            self.lbl_status.config(text="🔧 Chế độ: Tem in lại", fg=COLORS['success'])
        self._ask_system_password("🔒 Xác nhận chế độ Tem in lại", do_fix)

    def _switch_to_out(self):
        self._scan_type = 'OUT'
        self._scan_window.clear()
        self._consecutive_foreign = 0
        self.btn_scan_out.config(bg=COLORS['success'], fg=COLORS['white'])
        self.btn_scan_in.config(bg=COLORS['bg_light'], fg=COLORS['text_muted'])
        self.btn_scan_fix.config(bg=COLORS['bg_light'], fg=COLORS['text_muted'])
        self.lbl_status.config(text="📤 Chế độ: Đầu ra", fg=COLORS['success'])

    def _switch_to_in(self):
        def do_switch():
            self._scan_type = 'IN'
            self._scan_window.clear()
            self._consecutive_foreign = 0
            self.btn_scan_in.config(bg=COLORS['warning'], fg=COLORS['white'])
            self.btn_scan_out.config(bg=COLORS['bg_light'], fg=COLORS['text_muted'])
            self.btn_scan_fix.config(bg=COLORS['bg_light'], fg=COLORS['text_muted'])
            self.lbl_status.config(text="📥 Chế độ: Đầu vào", fg=COLORS['warning'])
        self._ask_system_password("🔒 Xác nhận chuyển sang Đầu vào", do_switch)

    def _toggle_on_top(self):
        v = not self._on_top.get()
        self._on_top.set(v)
        self.wm_attributes('-topmost', v)
        self.btn_ontop.config(
            text="📌 Đang ghim" if v else "📌 Ghim",
            bg='#1a5276' if v else COLORS['bg_mid'],
            fg=COLORS['accent'] if v else COLORS['text_muted'])

    # ── DB supplementary ─────────────────────────────────────────────────────
    def _db_load_recent(self, n=20):
        """Load only the N most recent scans for the mini history panel."""
        cur = self._conn.execute(
            'SELECT scanned_at,barcode,status,order_no,case_no,customer,'
            'product,qty,serial,year_month,supplier,prod_no,is_legacy,scan_type '
            'FROM scans ORDER BY id DESC LIMIT ?', (n,))
        return [{'time': r[0], 'barcode': r[1], 'status': r[2], 'order_no': r[3],
                 'case_no': r[4], 'customer': r[5], 'product': r[6], 'qty': r[7],
                 'serial': r[8], 'year_month': r[9], 'supplier': r[10],
                 'prod_no': r[11], 'is_legacy': r[12], 'scan_type': r[13] or 'OUT'} for r in cur.fetchall()]

    # ── Excel loading ─────────────────────────────────────────────────────────
    def _ask_password(self, filepath):
        dlg = tk.Toplevel(self)
        dlg.title("🔐 File có mật khẩu")
        dlg.resizable(False, False)
        dlg.grab_set()
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("400x200")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 400) // 2
        y = self.winfo_y() + (self.winfo_height() - 200) // 2
        dlg.geometry(f"400x200+{x}+{y}")
        tk.Label(dlg, text="🔐 Nhập mật khẩu", font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['accent']).pack(pady=(20, 4))
        tk.Label(dlg, text=os.path.basename(filepath), font=FONTS['body'],
                 bg=COLORS['bg_mid'], fg=COLORS['text_muted']).pack(pady=(0, 10))
        pw_var = tk.StringVar()
        pw_e = tk.Entry(dlg, textvariable=pw_var, show='●', font=FONTS['mono'],
                        width=22, bg='#0d1b2a', fg=COLORS['accent'],
                        insertbackground=COLORS['accent'], relief='flat', bd=8)
        pw_e.pack()
        pw_e.focus()
        result = {'pw': None, 'ok': False}

        def ok(e=None):
            result.update({'pw': pw_var.get(), 'ok': True})
            dlg.destroy()

        br = tk.Frame(dlg, bg=COLORS['bg_mid'])
        br.pack(pady=12)
        self._btn(br, "Xác nhận", ok,          COLORS['success']).pack(side='left', padx=6)
        self._btn(br, "Huỷ",      dlg.destroy, '#555'           ).pack(side='left', padx=6)
        pw_e.bind('<Return>', ok)
        pw_e.bind('<KP_Enter>', ok)
        self.wait_window(dlg)
        return result['pw'] if result['ok'] else None

    def _open_workbook(self, fp, password=None):
        if password is None:
            try:
                return openpyxl.load_workbook(fp, read_only=True, data_only=True), None
            except Exception as e:
                err = str(e).lower()
                if any(k in err for k in ('encrypted', 'password', 'decrypt', 'zip', 'magic')):
                    return None, 'ENCRYPTED'
                return None, str(e)
        if not HAS_CRYPT:
            return None, "Cài msoffcrypto-tool để mở file có mật khẩu"
        try:
            with open(fp, 'rb') as f:
                of = msoffcrypto.OfficeFile(f)
                of.load_key(password=password)
                buf = _io.BytesIO()
                of.decrypt(buf)
            buf.seek(0)
            return openpyxl.load_workbook(buf, read_only=True, data_only=True), None
        except Exception as e:
            err = str(e).lower()
            if any(k in err for k in ('password', 'key', 'decrypt')):
                return None, 'WRONG_PASSWORD'
            return None, str(e)

    def _load_file(self, filepath=None):
        if filepath is None:
            filepath = filedialog.askopenfilename(
                title="Chọn file Excel",
                filetypes=[("Excel", "*.xlsx *.xlsm *.xls"), ("All", "*.*")])
        if not filepath:
            return

        self.lbl_file.config(text="⏳ Đang tải...", fg=COLORS['warning'])
        self.update()

        wb, err = self._open_workbook(filepath)
        if err == 'ENCRYPTED':
            pw = self._ask_password(filepath)
            if pw is None:
                self.lbl_file.config(text="Huỷ", fg=COLORS['text_muted'])
                return
            wb, err = self._open_workbook(filepath, pw)
            if err == 'WRONG_PASSWORD':
                messagebox.showerror("Sai mật khẩu", "Mật khẩu không đúng.")
                self.lbl_file.config(text="❌ Sai mật khẩu", fg=COLORS['danger'])
                return
        if err:
            messagebox.showerror("Lỗi", f"Không tải được:\n{err}")
            self.lbl_file.config(text="❌ Lỗi", fg=COLORS['danger'])
            return

        try:
            self.data = []
            for sname in wb.sheetnames:
                ws   = wb[sname]
                rows = list(ws.iter_rows(values_only=True))
                hrow = None
                for i, row in enumerate(rows[:10]):
                    if any(str(v or '').strip().lower().startswith('order') for v in row):
                        hrow = i
                        break
                if hrow is None:
                    continue

                for row in rows[hrow + 2:]:
                    if not any(row[:3]):
                        continue

                    def _g(idx, d=''):
                        v = row[idx] if len(row) > idx else None
                        return v if v is not None else d

                    def _si(v):
                        if v is None: return 0
                        if isinstance(v, (int, float)): return int(v)
                        try: return int(re.sub(r'[^\d]', '', str(v).split('.')[0]) or '0')
                        except: return 0

                    serial   = str(_g(16, '')).strip()
                    order_no = str(_g(1,  '')).strip()
                    if not serial and not order_no:
                        continue
                    ym = _g(18)
                    if isinstance(ym, (int, float)):
                        ym = str(int(ym))
                    elif ym:
                        ym = str(ym).strip()
                    else:
                        ym = ''
                    self.data.append({
                        'date': _g(0), 'order_no': order_no,
                        'case_no':  str(_g(2,  '')).strip(),
                        'customer': str(_g(5,  '')).strip(),
                        'qty':      _si(_g(6, 0)),
                        'prod_no':  str(_g(7,  '')).strip(),
                        'product':  str(_g(8,  '')).strip(),
                        'logo':     str(_g(9,  '')).strip(),
                        'color':    str(_g(10, '')).strip(),
                        'supplier': str(_g(11, '')).strip(),
                        'ship_date': _g(12),
                        'serial':    serial,
                        'year_month': ym, 'sheet': sname,
                    })
            wb.close()
            self._prefixes_dirty = True   # invalidate prefix cache
            self.current_file = filepath
            self.lbl_file.config(text=f"✅ {os.path.basename(filepath)}", fg=COLORS['success'])
            self.lbl_count.config(text=f"{len(self.data)} bản ghi", fg=COLORS['text'])
            self._save_config(filepath)
            self.entry.focus()
        except Exception as e:
            messagebox.showerror("Lỗi khi đọc", str(e))
            self.lbl_file.config(text="❌ Lỗi", fg=COLORS['danger'])

    # ── Barcode validation (with cached prefix set) ───────────────────────────
    def _load_cert_file(self, filepath=None):
        """Load label/cert data Excel. Key: (model_str, version)."""
        if filepath is None:
            filepath = filedialog.askopenfilename(
                title="Chọn file Data (Label/Cert)",
                filetypes=[("Excel", "*.xlsx *.xlsm *.xls"), ("All", "*.*")])
        if not filepath:
            return
        try:
            wb, err = self._open_workbook(filepath)
            if err:
                messagebox.showerror("Lỗi", f"Không tải được:\n{err}")
                return
            ws = wb.worksheets[0]
            rows = list(ws.iter_rows(values_only=True))
            hrow = None
            for i, row in enumerate(rows[:10]):
                vals = [str(v or '').strip() for v in row]
                if 'Model' in vals and 'Standard' in vals:
                    hrow = i; break
            if hrow is None:
                messagebox.showerror("Lỗi", "Không tìm thấy header 'Model' và 'Standard'.")
                return
            headers = [str(v or '').strip() for v in rows[hrow]]
            cert_keys = ['Standard','CE-mark','Safety factor','WLL','Min. Breaking Load',
                         'Weight of bag','Webbing Material','Sling length','Test standard',
                         'Safety factor2','Test cert. No.','Test cert. Date','Test house','FIBC Class']
            # cert_data: { normalized_model: { version_str: {fields} } }
            self.cert_data = {}
            self._cert_model_aliases = {}
            loaded = 0
            for row in rows[hrow+1:]:
                if not any(row[:3]): continue
                def _g(col):
                    idx = headers.index(col) if col in headers else -1
                    return row[idx] if 0 <= idx < len(row) else ''
                model_raw = str(_g('Model') or '').strip()
                model   = self._normalize_model_code(model_raw)
                version = str(_g('Version') or '').strip()
                if not model: continue
                entry = {k: _g(k) for k in cert_keys}
                if model not in self.cert_data:
                    self.cert_data[model] = {}
                self.cert_data[model][version] = entry
                self._register_cert_model_aliases(model)
                loaded += 1
            self._save_cert_config(filepath)
            fname = os.path.basename(filepath)
            if hasattr(self, 'lbl_cert_source'):
                self.lbl_cert_source.config(
                    text=f"✅ {fname} ({loaded} dòng)", fg=COLORS['success'])
            self.lbl_status.config(
                text=f"✅ Đã load Data: {fname} ({loaded} dòng)", fg=COLORS['success'])
            if hasattr(self, 'lbl_cert_file'):
                self.lbl_cert_file.config(text=f"📋 {fname}", fg=COLORS['accent'])
        except Exception as e:
            messagebox.showerror("Lỗi load Data", str(e))

    def _parse_model_from_prodno(self, prod_no):
        """Extract model number from prod_no like 'C-176-4467-004' → '4467'."""
        if not prod_no:
            return ''
        parts = str(prod_no).strip().split('-')
        # Format: C-176-MODEL-... → index 2
        if len(parts) >= 3:
            return self._normalize_model_code(parts[2])
        return self._normalize_model_code(str(prod_no).strip())

    def _normalize_model_code(self, model):
        """Normalize model code from Excel/prod_no into uppercase alnum token."""
        if not model:
            return ''
        return re.sub(r'[^A-Za-z0-9]', '', str(model).upper())

    def _register_cert_model_aliases(self, model):
        """Register lookup aliases (4-char and 5-char letter variants)."""
        aliases = {model}
        if re.match(r'^\d{4}[A-Z]$', model):
            aliases.add(model[:4])
        for a in aliases:
            if a not in self._cert_model_aliases:
                self._cert_model_aliases[a] = set()
            self._cert_model_aliases[a].add(model)

    def _get_cert_models_for_lookup(self, model):
        """
        Resolve candidate model keys for lookup.
        For 4-5 char model with letter, try both full and 4-digit form.
        Priority:
        - input 5 chars (e.g. 3585A): prefer base 4 chars first (3585), then exact.
        - input 4 chars (e.g. 3585): try exact first, then 3585A/3585B.
        """
        m = self._normalize_model_code(model)
        if not m:
            return []
        keys = []
        if re.match(r'^\d{4}[A-Z]$', m):
            keys.extend([m[:4], m])
        elif re.match(r'^\d{4}$', m):
            keys.extend([m, f"{m}A", f"{m}B"])
        else:
            keys.append(m)

        out = []
        seen = set()
        for k in keys:
            if k in self.cert_data and k not in seen:
                seen.add(k)
                out.append(k)
            for mapped in sorted(self._cert_model_aliases.get(k, set())):
                if mapped in self.cert_data and mapped not in seen:
                    seen.add(mapped)
                    out.append(mapped)
        return out

    def _resolve_cert(self, prod_no, case_no=''):
        """
        Resolve cert entry for a (prod_no, case_no).
        Priority: DB snapshot → live cert_data lookup → ambiguous.
        Returns (entry_dict, version_str, is_ambiguous).
        """
        model = self._parse_model_from_prodno(prod_no)

        # Priority 1: DB snapshot (immutable, revision-safe)
        if case_no:
            ver, snap, assigned_at = self._cert_map_get_full(case_no)
            if snap:
                return snap, ver or '', False

        if not self.cert_data:
            return None, '', False
        model_keys = self._get_cert_models_for_lookup(model)
        if not model_keys:
            return None, '', False
        model_key = model_keys[0]
        versions = self.cert_data.get(model_key, {})
        if not versions:
            return None, '', False

        # Priority 2: single version in cert file
        if len(versions) == 1:
            ver = list(versions.keys())[0]
            entry = versions[ver]
            # Auto-save snapshot CHỈ khi đang ở chế độ Đầu vào
            if case_no and getattr(self, '_scan_type', 'OUT') == 'IN':
                self._cert_map_set(case_no, model_key, ver, entry)
                if hasattr(self, '_cert_map_tree'):
                    self._cert_map_refresh()
            return entry, ver, False

        # Priority 3: assigned version in DB (no snapshot yet) — upgrade to snapshot
        # Chỉ upgrade snapshot khi đang ở Đầu vào
        if case_no:
            assigned = self._cert_map_get(case_no)
            if assigned is not None and assigned in versions:
                entry = versions[assigned]
                if getattr(self, '_scan_type', 'OUT') == 'IN':
                    self._cert_map_set(case_no, model_key, assigned, entry)  # upgrade with new timestamp
                return entry, assigned, False

        # Ambiguous
        return None, '', True

    def _show_cert_version_dialog(self, prod_no, case_no, on_select):
        """Password-protected dialog to select cert version for a case_no."""
        def do_show():
            model    = self._parse_model_from_prodno(prod_no)
            model_keys = self._get_cert_models_for_lookup(model)
            if not model_keys:
                return
            model_key = model_keys[0]
            versions = self.cert_data.get(model_key, {})
            if not versions:
                return
            dlg = tk.Toplevel(self)
            dlg.title(f"📋 Chọn version cho {case_no} (model {model_key})")
            dlg.resizable(False, False)
            dlg.grab_set()
            dlg.configure(bg=COLORS['bg_mid'])
            dlg.geometry("420x210")
            dlg.update_idletasks()
            x = self.winfo_x() + (self.winfo_width()  - 420) // 2
            y = self.winfo_y() + (self.winfo_height() - 210) // 2
            dlg.geometry(f"420x210+{x}+{y}")

            tk.Label(dlg, text=f"🗂 {case_no}  |  Model {model_key}",
                     font=FONTS['h3'], bg=COLORS['bg_mid'],
                     fg=COLORS['accent']).pack(pady=(14,4))
            tk.Label(dlg, text="Chọn version cert cho DG Case này:",
                     font=FONTS['body'], bg=COLORS['bg_mid'],
                     fg=COLORS['text']).pack()
            btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
            btn_row.pack(pady=14)

            def pick(ver):
                entry = self.cert_data[model_key].get(ver)
                self._cert_map_set(case_no, model_key, ver, entry)  # save snapshot
                dlg.destroy()
                if entry:
                    on_select(entry, ver)
                if hasattr(self, '_cert_map_tree'):
                    self._cert_map_refresh()

            for ver, entry in versions.items():
                label = "Standard" if not ver else ver
                std = str(entry.get('Standard','') or '')
                self._btn(btn_row, f"{label}\n{std[:28]}",
                          lambda v=ver: pick(v), '#1e5f8a').pack(side='left', padx=6)
            self._btn(btn_row, "Huỷ", dlg.destroy, '#555').pack(side='left', padx=6)
        self._ask_system_password("🔒 Xác nhận chọn version cert", do_show)

    def _normalize_barcode_for_scan(self, b):
        """
        Normalize equivalent barcode forms to one canonical 12-digit code.
        - 99-format: 99 + AAAA + BBB + CCC  -> AAAA2BBB0CCC
        - legacy form with optional auxiliary prefix at 9th digit:
          AAAA2BBB[0|5]CCC -> AAAA2BBB0CCC
        Returns (canonical, converted_flag).
        """
        if len(b) != 12 or not b.isdigit():
            return b, False
        # New 99 format → canonical internal format used by note data.
        if b.startswith('99'):
            return f"{b[2:6]}2{b[6:9]}0{b[9:12]}", True
        # Legacy equivalent form with optional 5-prefix in the last block.
        if b[4] == '2' and b[8] in ('0', '5'):
            normalized = f"{b[:8]}0{b[9:12]}"
            return normalized, (normalized != b)
        return b, False

    def _validate_barcode(self, raw):
        b = raw.strip()
        if b.upper().startswith('VT'):
            return None, False
        if not b.isdigit():
            return None, False
        if len(b) < 12:
            b = b.zfill(12)
        if len(b) > 12:
            b = b[-12:]
        b, converted = self._normalize_barcode_for_scan(b)
        if self.data:
            if self._prefixes_dirty:
                self._known_prefixes = {
                    parse_serial_range(e.get('serial', ''))[0][:4]
                    for e in self.data
                    if parse_serial_range(e.get('serial', ''))
                }
                self._prefixes_dirty = False
            if b[:4] not in self._known_prefixes:
                return None, False  # Prefix lạ - barcode không thuộc bất kỳ lô nào trong file note
        return b, converted

    # ── Auto-search ───────────────────────────────────────────────────────────
    def _on_barcode_change(self, *args):
        val = self.barcode_var.get().strip()
        if self._auto_job:
            self.after_cancel(self._auto_job)
            self._auto_job = None
        if val.upper().startswith('VT'):
            self.barcode_var.set('')
            return
        if val.isdigit() and len(val) >= 2 and val.startswith('99'):
            self.barcode_var.set('')
            return
        if val.isdigit() and len(val) == 12:
            self._auto_job = self.after(80, self._search)
        elif val:
            self._auto_job = self.after(1500, lambda: self.barcode_var.set(''))

    # ── Search / scan ─────────────────────────────────────────────────────────
    def _search(self, event=None):
        if self._auto_job:
            self.after_cancel(self._auto_job)
            self._auto_job = None
        raw = self.barcode_var.get().strip()
        if not raw:
            return
        if not self._can_write_db():
            self.barcode_var.set('')
            self.entry.focus()
            return

        b, converted = self._validate_barcode(raw)
        if b is None:
            self.barcode_var.set('')
            self.entry.focus()
            # Thông báo nhẹ nếu barcode có đủ 12 số nhưng bị reject prefix
            if raw and raw.isdigit() and len(raw) >= 12:
                self.lbl_status.config(
                    text=f"⚪ Bỏ qua: {raw[-12:]} (không thuộc lô nào trong file note)",
                    fg=COLORS['text_muted'])
            return

        if not self.data:
            messagebox.showwarning("Chú ý", "Hãy mở file Excel trước!")
            return

        result, msg = match_barcode(b, self.data)
        now = datetime.now()
        ts  = now.strftime('%d/%m/%Y %H:%M:%S')
        case_no_this = result.get('case_no', '') if result else ''

        dup_gap = self.cfg.get('duplicate_gap_secs', DEFAULT_DUPLICATE_GAP_SECS)

        # ── FIX mode — skip all error checks ─────────────────────────────────
        if self._scan_type == 'FIX':
            result, msg = match_barcode(b, self.data)
            status = '✅' if result else '❌'
            if result:
                self._display_result(result, b, 'success')
                msg = f"🔧 Tem in lại: {b} → {result.get('case_no','')}"
                if converted:
                    msg += "  (đã quy đổi)"
                self.lbl_status.config(text=msg, fg=COLORS['success'])
                self._flash(self.lbl_status, COLORS['success'])
                self._play_alert('success')
            else:
                self._clear_result_labels()
                self.lbl_status.config(
                    text=f"❌ Không tìm thấy: {b}", fg=COLORS['danger'])
                self._play_alert('danger')
            row = {
                'scanned_at': ts, 'barcode': b, 'status': status,
                'order_no':   result.get('order_no', '')   if result else '',
                'case_no':    result.get('case_no', '')    if result else '',
                'customer':   result.get('customer', '')   if result else '',
                'product':    (result.get('product', '') or '')[:80] if result else '',
                'qty':        result.get('qty', 0)         if result else 0,
                'serial':     result.get('serial', '')     if result else '',
                'year_month': result.get('year_month', '') if result else '',
                'supplier':   result.get('supplier', '')   if result else '',
                'prod_no':    result.get('prod_no', '')    if result else '',
                'is_legacy':  0, 'scan_type': 'FIX', 'is_converted': 1 if converted else 0,
            }
            self._db_save(row)
            mem_row = dict(row); mem_row['time'] = ts; mem_row['alert_level'] = 'success'
            self.scan_history.insert(0, mem_row)
            self.scan_history = self.scan_history[:20]
            self._update_mini_history()
            if self._mgmt_refresh_job:
                self.after_cancel(self._mgmt_refresh_job)
            self._mgmt_refresh_job = self.after(1000, self._refresh_mgmt)
            self.barcode_var.set('')
            self.entry.focus()
            return

        # ── Duplicate detection ───────────────────────────────────────────────
        dup_error = dup_level = None
        prev_records = self._db_recent_scans_for_barcode(b, self._scan_type, 5)
        for pt, r_case in prev_records:
            try:
                prev_dt = datetime.strptime(pt, '%d/%m/%Y %H:%M:%S')
                gap = (now - prev_dt).total_seconds()
                if gap > dup_gap:
                    mins = int(gap // 60)
                    if r_case == case_no_this:
                        dup_level = 'danger'
                        dup_error = (
                            f"Barcode {b} đã quét lúc {pt} ({mins} phút trước) "
                            f"cùng lô {case_no_this}. "
                            f"Khả năng có 2 tem vật lý trùng số.")
                    else:
                        dup_level = 'warning'
                        dup_error = (
                            f"Barcode {b} đã quét lúc {pt} ({mins} phút trước) "
                            f"thuộc lô {r_case or '(chưa xác định)'}. "
                            f"Khả năng quét lại từ session cũ hoặc chuyển lô.")
                    break
            except Exception:
                pass

        # ── Batch mix detection ───────────────────────────────────────────────
        mix_error = mix_level = None
        foreign_thresh = self.cfg.get(
            'consecutive_foreign_threshold', DEFAULT_CONSECUTIVE_FOREIGN_THRESH)
        if case_no_this:
            from collections import Counter
            active_case = (Counter(self._scan_window).most_common(1)[0][0]
                           if self._scan_window else case_no_this)
            if case_no_this != active_case and active_case:
                self._consecutive_foreign += 1
                if self._consecutive_foreign >= foreign_thresh:
                    self._scan_window.clear()
                    for _ in range(foreign_thresh):
                        self._scan_window.append(case_no_this)
                    self._consecutive_foreign = 0
                else:
                    mix_level = 'warning'
                    mix_error = (
                        f"Barcode {b} thuộc lô {case_no_this}, "
                        f"khác lô đang quét ({active_case}). "
                        f"Lần {self._consecutive_foreign}/{foreign_thresh} — "
                        f"có thể quét nhầm hoặc tem bị lẫn.")
            else:
                self._consecutive_foreign = 0
            self._scan_window.append(case_no_this)

        # ── Alert level ───────────────────────────────────────────────────────
        if (dup_error and dup_level == 'danger') or not result:
            alert_level = 'danger'
        elif (dup_error and dup_level == 'warning') or (mix_error and mix_level == 'warning'):
            alert_level = 'warning'
        else:
            alert_level = 'success'

        # ── Display ───────────────────────────────────────────────────────────
        if result:
            status = '✅'
            self._display_result(result, b, alert_level)
        else:
            status = '❌'
            self._clear_result_labels()

        if dup_error and dup_level == 'danger':
            self.lbl_status.config(text=f"🚨 Khả năng tem bị trùng: {b}", fg=COLORS['danger'])
            self._flash(self.lbl_status, COLORS['danger'])
            self._err_save('TEM_TRÙNG', b, case_no_this, dup_error)
            self._play_alert('danger')
            self._refresh_errlog()
        elif dup_error and dup_level == 'warning':
            self.lbl_status.config(text=f"⚠️ Quét lại từ session cũ: {b}", fg=COLORS['warning'])
            self._flash(self.lbl_status, COLORS['warning'])
            self._err_save('SESSION_CŨ', b, case_no_this, dup_error)
            self._play_alert('warning')
            self._refresh_errlog()
        elif mix_error and mix_level == 'warning':
            self.lbl_status.config(text=f"⚠️ Cảnh báo lô khác: {b} → {case_no_this}", fg=COLORS['warning'])
            self._flash(self.lbl_status, COLORS['warning'])
            self._err_save('CẢNH_BÁO_LÔ', b, case_no_this, mix_error)
            self._play_alert('warning')
            self._refresh_errlog()
        elif not result:
            self.lbl_status.config(text=f"🚨 Tem không có số hợp lệ: {b}", fg=COLORS['danger'])
            self._flash(self.lbl_status, COLORS['danger'])
            self._err_save('TEM_KHÔNG_HỢP_LỆ', b, '',
                           f"Barcode {b} vượt qua kiểm tra format nhưng "
                           f"không tìm thấy trong dữ liệu Excel. "
                           f"Serial nằm ngoài range hoặc tem không thuộc lô nào.")
            self._play_alert('danger')
            self._refresh_errlog()
        else:
            msg = f"✅ Tìm thấy: {b} → {case_no_this}"
            if converted:
                msg += "  (đã quy đổi)"
            self.lbl_status.config(text=msg, fg=COLORS['success'])
            self._flash(self.lbl_status, COLORS['success'])
            self._play_alert('success')

        # ── Persist ───────────────────────────────────────────────────────────
        row = {
            'scanned_at': ts, 'barcode': b, 'status': status,
            'order_no':   result.get('order_no', '')   if result else '',
            'case_no':    case_no_this,
            'customer':   result.get('customer', '')   if result else '',
            'product':    (result.get('product', '') or '')[:80] if result else '',
            'qty':        result.get('qty', 0)         if result else 0,
            'serial':     result.get('serial', '')     if result else '',
            'year_month': result.get('year_month', '') if result else '',
            'supplier':   result.get('supplier', '')   if result else '',
            'prod_no':    result.get('prod_no', '')    if result else '',
            'is_legacy':  0,
            'scan_type':  self._scan_type,
            'is_converted': 1 if converted else 0,
        }
        self._db_save(row)

        # Update in-memory mini-history (keep 20)
        mem_row = dict(row)
        mem_row['time'] = ts
        mem_row['alert_level'] = alert_level
        self.scan_history.insert(0, mem_row)
        self.scan_history = self.scan_history[:20]
        self._update_mini_history()

        # Debounced mgmt refresh — max once per second during rapid scanning
        if self._mgmt_refresh_job:
            self.after_cancel(self._mgmt_refresh_job)
        self._mgmt_refresh_job = self.after(1000, self._refresh_mgmt)

        self.barcode_var.set('')
        self.entry.focus()

    # ── DB Export / Import / Clear ────────────────────────────────────────────
    # ── Password helper (reusable) ────────────────────────────────────────────
    def _ask_system_password(self, title="🔒 Xác nhận mật khẩu", callback=None):
        """Show a modal password dialog. Calls callback() on success."""
        dlg = tk.Toplevel(self)
        dlg.title(title)
        dlg.resizable(False, False)
        dlg.grab_set()
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("340x180")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 340) // 2
        y = self.winfo_y() + (self.winfo_height() - 180) // 2
        dlg.geometry(f"340x180+{x}+{y}")

        tk.Label(dlg, text=title, font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['text']).pack(pady=(20, 8))
        pw_var = tk.StringVar()
        pw_e = tk.Entry(dlg, textvariable=pw_var, show='●',
                        font=FONTS['mono'], width=22,
                        bg='#0d1b2a', fg=COLORS['accent'],
                        insertbackground=COLORS['accent'], relief='flat', bd=8)
        pw_e.pack(padx=20)
        pw_e.focus_set()
        err_lbl = tk.Label(dlg, text="", font=FONTS['body'],
                           bg=COLORS['bg_mid'], fg=COLORS['danger'])
        err_lbl.pack(pady=(4, 0))

        def try_ok(e=None):
            if pw_var.get() == self.cfg.get('system_password', DEFAULT_SYSTEM_PASSWORD):
                dlg.destroy()
                if callback:
                    callback()
            else:
                pw_var.set('')
                err_lbl.config(text="❌ Sai mật khẩu")
                pw_e.config(highlightthickness=2, highlightbackground=COLORS['danger'])
                dlg.after(600, lambda: pw_e.config(highlightthickness=0))

        pw_e.bind('<Return>', try_ok)
        pw_e.bind('<KP_Enter>', try_ok)
        btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        btn_row.pack(pady=10)
        self._btn(btn_row, "✔ Xác nhận", try_ok,      COLORS['accent']).pack(side='left', padx=6)
        self._btn(btn_row, "Huỷ",        dlg.destroy,  '#555'         ).pack(side='left', padx=6)

    def _export_db(self):
        path = filedialog.asksaveasfilename(
            title="Xuất dữ liệu quét",
            defaultextension=".json",
            filetypes=[("JSON", "*.json"), ("All", "*.*")],
            initialfile="emg_scanner_export.json")
        if not path:
            return
        try:
            scans    = self._db_load_all()
            errors   = self._err_load()
            cert_map = self._cert_map_all()
            payload  = {'scans': scans, 'errors': errors, 'cert_map': cert_map}
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
            messagebox.showinfo("Xuất thành công",
                f"✅ Đã xuất {len(scans)} bản ghi quét\n"
                f"🚨 Đã xuất {len(errors)} log lỗi\n"
                f"📋 Đã xuất {len(cert_map)} cert map\n→ {os.path.basename(path)}")
        except Exception as e:
            messagebox.showerror("Lỗi xuất", str(e))

    def _import_data(self):
        if not self._can_write_db():
            return
        path = filedialog.askopenfilename(
            title="Chọn file để import",
            filetypes=[("JSON / TXT", "*.json *.txt"), ("All", "*.*")])
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == '.json':
                self._import_from_json(path)
            else:
                self._import_from_txt(path)
        except Exception as e:
            messagebox.showerror("Lỗi import", str(e))

    def _import_from_json(self, path):
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # Support ca format moi {scans:[], errors:[]} lan format cu [...]
        if isinstance(data, list):
            scan_rows  = data
            error_rows = []
            cert_rows  = []
        elif isinstance(data, dict):
            scan_rows  = data.get('scans', [])
            error_rows = data.get('errors', [])
            cert_rows  = data.get('cert_map', [])
        else:
            messagebox.showerror("Lỗi", "File không đúng định dạng.")
            return

        # Import scans
        added = skipped = 0
        for r in scan_rows:
            b_raw = str(r.get('barcode', '') or '').strip()
            ts = r.get('time', '') or r.get('scanned_at', '')
            b, converted_auto = self._normalize_barcode_for_scan(b_raw)
            if not b:
                continue
            is_leg = int(r.get('is_legacy', 0))
            if is_leg:
                if self._db_legacy_exists(b):
                    skipped += 1; continue
            else:
                if self._db_exists(b, ts):
                    skipped += 1; continue
            self._conn.execute(
                'INSERT INTO scans(scanned_at,barcode,status,order_no,case_no,'
                'customer,product,qty,serial,year_month,supplier,prod_no,is_legacy,scan_type,is_converted)'
                ' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (ts, b, r.get('status', '❓'), r.get('order_no', ''),
                 r.get('case_no', ''), r.get('customer', ''), r.get('product', ''),
                 r.get('qty', 0), r.get('serial', ''), r.get('year_month', ''),
                 r.get('supplier', ''), r.get('prod_no', ''), is_leg,
                 r.get('scan_type', 'OUT'),
                 int(r.get('is_converted', 0) or (1 if converted_auto else 0))))
            added += 1

        # Import errors - dedup bang (detected_at, error_type, barcode)
        err_added = err_skipped = 0
        for e in error_rows:
            det   = e.get('detected_at', '')
            etype = e.get('error_type', '')
            bc    = e.get('barcode', '')
            cur   = self._conn.execute(
                'SELECT 1 FROM scan_errors WHERE detected_at=? AND error_type=? AND barcode=? LIMIT 1',
                (det, etype, bc))
            if cur.fetchone():
                err_skipped += 1; continue
            self._conn.execute(
                'INSERT INTO scan_errors(detected_at,error_type,barcode,case_no,description,confirmed,confirmed_at)'
                ' VALUES(?,?,?,?,?,?,?)',
                (det, etype, bc, e.get('case_no', ''), e.get('description', ''),
                 e.get('confirmed', 0), e.get('confirmed_at', '')))
            err_added += 1

        # Import cert_map
        cmap_added = cmap_skipped = 0
        for c in cert_rows:
            case_no = c.get('case_no', '')
            model   = c.get('model', '')
            ver     = c.get('cert_version', '')
            if not case_no:
                continue
            if self._cert_map_get(case_no) is not None:
                cmap_skipped += 1; continue
            snap = c.get('cert_snapshot')
            orig_at = c.get('assigned_at', '')
            self._cert_map_set(case_no, model, ver, snap)
            # Restore original assigned_at if present
            if orig_at:
                self._conn.execute(
                    'UPDATE cert_version_map SET assigned_at=? WHERE case_no=?',
                    (orig_at, case_no))
            cmap_added += 1

        self._conn.commit()
        self._post_import_refresh()
        if hasattr(self, '_cert_map_tree'):
            self._cert_map_refresh()
        messagebox.showinfo("Import JSON hoàn tất",
            f"✅ Scans: thêm {added}, bỏ qua {skipped}\n"
            f"🚨 Lỗi: thêm {err_added}, bỏ qua {err_skipped}\n"
            f"📋 Cert map: thêm {cmap_added}, bỏ qua {cmap_skipped}")

    def _import_from_txt(self, path):
        with open(path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        added = skipped = 0
        for line in lines:
            line = line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.split('|')]

            # Dạng 1: barcode thuần 12 số (legacy)
            if len(parts) == 1 and parts[0].isdigit() and len(parts[0]) == 12:
                b = parts[0]
                if self._db_legacy_exists(b):
                    skipped += 1; continue
                result, _ = match_barcode(b, self.data) if self.data else (None, None)
                row = {
                    'scanned_at': 'LEGACY', 'barcode': b,
                    'status':     '✅' if result else '❓',
                    'order_no':   result.get('order_no', '')   if result else '',
                    'case_no':    result.get('case_no', '')    if result else '',
                    'customer':   result.get('customer', '')   if result else '',
                    'product':    result.get('product', '')    if result else '',
                    'qty':        result.get('qty', 0)         if result else 0,
                    'serial':     result.get('serial', '')     if result else '',
                    'year_month': result.get('year_month', '') if result else '',
                    'supplier':   result.get('supplier', '')   if result else '',
                    'prod_no':    result.get('prod_no', '')    if result else '',
                    'is_legacy':  1,
                }
                self._db_save(row)
                added += 1
                continue

            # Dạng 2: pipe-delimited từ app cũ
            if len(parts) < 2:
                continue
            barcode_raw = parts[1]
            barcode, _ = self._normalize_barcode_for_scan(barcode_raw)
            if not barcode.isdigit() or len(barcode) != 12:
                continue
            dt_part  = parts[0]
            stat_raw = parts[2].upper() if len(parts) > 2 else ''
            order_no = parts[3]         if len(parts) > 3 else ''
            case_no  = parts[4]         if len(parts) > 4 else ''
            product  = parts[6]         if len(parts) > 6 else ''
            serial   = parts[8]         if len(parts) > 8 else ''
            status   = '✅' if 'TIM THAY' in stat_raw else '❌'
            if self._db_exists(barcode, dt_part):
                skipped += 1; continue
            row = {
                'scanned_at': dt_part, 'barcode': barcode, 'status': status,
                'order_no': order_no, 'case_no': case_no, 'customer': '',
                'product': product[:80], 'qty': 0, 'serial': serial,
                'year_month': '', 'supplier': '', 'prod_no': '', 'is_legacy': 0,
            }
            self._db_save(row)
            added += 1
        self._post_import_refresh()
        messagebox.showinfo("Import TXT hoàn tất",
            f"✅ Đã thêm: {added} bản ghi\n⏭ Bỏ qua trùng: {skipped}")

    def _post_import_refresh(self):
        self.scan_history = self._db_load_recent(20)
        self._update_mini_history()
        self._refresh_mgmt()
        self._refresh_errlog()

    def _clear_db(self):
        if not self._can_write_db():
            return
        if not messagebox.askyesno(
            "Xác nhận xoá DB",
            "⚠️ Xoá toàn bộ dữ liệu quét, lỗi và cert map?\nHành động này không thể hoàn tác."):
            return
        self._conn.execute('DELETE FROM scans')
        self._conn.execute('DELETE FROM scan_errors')
        self._conn.execute('DELETE FROM cert_version_map')
        self._conn.commit()
        self.scan_history = []
        self._update_mini_history()
        self._refresh_mgmt()
        self._clear_quality()
        self._refresh_errlog()
        if hasattr(self, '_cert_map_tree'):
            self._cert_map_refresh()
        self.lbl_status.config(text="🗑 Đã xoá toàn bộ DB", fg=COLORS['warning'])


# ─── Entry point ──────────────────────────────────────────────────────────────
if __name__ == '__main__':
    app = BarcodeApp()
    app.mainloop()
