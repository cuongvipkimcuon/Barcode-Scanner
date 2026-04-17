"""
EMG Scanner — Tab 1: Quản lý đơn (mixin).
Performance fix: uses _db_sessions_summary() (SQL aggregate) instead of _db_load_all().
"""
import tkinter as tk
from tkinter import ttk
from datetime import datetime as _dt, date as _date
from emg_constants import COLORS, FONTS, PAGE_SIZE


class TabMgmtMixin:

    def _tab_mgmt(self):
        frame = tk.Frame(self.nb, bg=COLORS['bg_dark'])
        self.nb.add(frame, text='📊  Quản lý đơn')

        fbar = tk.Frame(frame, bg=COLORS['bg_mid'], pady=8)
        fbar.pack(fill='x')
        self._mgmt_date_var = tk.StringVar(value=_date.today().strftime('%d/%m/%Y'))
        self._mgmt_case_var = tk.StringVar()
        self._btn(fbar, "🔍 Lọc đơn…", self._open_filter_dialog, '#1e5f8a').pack(side='left', padx=8)
        self._btn(fbar, "↺ Reset",      self._mgmt_reset_filter,  '#444'   ).pack(side='left', padx=2)
        self.lbl_filter_hint = tk.Label(fbar, text="(chưa lọc)", font=FONTS['body'],
                                         bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_filter_hint.pack(side='left', padx=8)

        self.lbl_mgmt_info = tk.Label(fbar, text="", font=FONTS['body'],
                                       bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_mgmt_info.pack(side='right', padx=12)

        tf = tk.Frame(frame, bg=COLORS['bg_dark'])
        tf.pack(fill='both', expand=True)
        cols   = ('date', 'case_no', 'prod_no', 'qty', 'scanned_in', 'scanned_out', 'scanned_fix', 'status')
        hdrs   = {'date': '📅 Ngày', 'case_no': '🗂 DG Case', 'prod_no': '🔧 Prod No.',
                  'qty': 'Qty', 'scanned_in': '📥 Đầu vào', 'scanned_out': '📤 Đầu ra',
                  'scanned_fix': '🔧 In lại', 'status': 'Trạng thái'}
        widths = {'date': 100, 'case_no': 120, 'prod_no': 150,
                  'qty': 60, 'scanned_in': 100, 'scanned_out': 100, 'scanned_fix': 100, 'status': 120}

        self.mgmt_tree = ttk.Treeview(tf, columns=cols, show='headings')
        for c in cols:
            self.mgmt_tree.heading(c, text=hdrs[c],
                                    command=lambda _c=c: self._mgmt_sort(_c),
                                    anchor='center')
            self.mgmt_tree.column(c, width=widths.get(c, 100), anchor='center')
        self.mgmt_tree.column('case_no', anchor='w')
        self.mgmt_tree.heading('case_no', text=hdrs['case_no'],
                                command=lambda: self._mgmt_sort('case_no'), anchor='w')
        self.mgmt_tree.column('prod_no', anchor='w')
        self.mgmt_tree.heading('prod_no', text=hdrs['prod_no'],
                                command=lambda: self._mgmt_sort('prod_no'), anchor='w')
        self.mgmt_tree.tag_configure('done',    background=COLORS['done_bg'], foreground=COLORS['success'])
        self.mgmt_tree.tag_configure('partial', background=COLORS['part_bg'], foreground=COLORS['warning'])
        self.mgmt_tree.tag_configure('legacy',  foreground=COLORS['text_muted'])
        vsb = ttk.Scrollbar(tf, orient='vertical', command=self.mgmt_tree.yview)
        vsb.pack(side='right', fill='y')
        self.mgmt_tree.pack(fill='both', expand=True)
        self.mgmt_tree.configure(yscrollcommand=vsb.set)
        self.mgmt_tree.bind('<Double-Button-1>', self._mgmt_dbl_click)

        pg = tk.Frame(frame, bg=COLORS['bg_dark'], pady=4)
        pg.pack(fill='x')
        self._btn(pg, "◀ Trước", self._mgmt_prev, '#2d4060').pack(side='left', padx=8)
        self.lbl_mgmt_page = tk.Label(pg, text="Trang 1", font=FONTS['body'],
                                       bg=COLORS['bg_dark'], fg=COLORS['text_muted'])
        self.lbl_mgmt_page.pack(side='left', padx=6)
        self._btn(pg, "Tiếp ▶", self._mgmt_next, '#2d4060').pack(side='left', padx=4)
        tk.Label(pg, text="💡 Double-click → xem lịch sử phiên",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(side='right', padx=12)

        self._mgmt_sort_col = None
        self._mgmt_sort_rev = False

    # ── Logic ─────────────────────────────────────────────────────────────────
    def _refresh_mgmt(self, event=None):
        """Build session list from DB using SQL aggregation (fast path)."""
        date_f = self._mgmt_date_var.get().strip()
        case_f = self._mgmt_case_var.get().strip().lower()

        _date_from = _date_to = None
        _date_substr = ''
        if '~' in date_f:
            parts = date_f.split('~', 1)
            def _try_parse(s):
                s = s.strip()
                for fmt in ('%d/%m/%Y', '%m/%Y'):
                    try:
                        return _dt.strptime(s, fmt)
                    except ValueError:
                        pass
                return None
            _date_from = _try_parse(parts[0])
            _date_to   = _try_parse(parts[1])
        elif date_f:
            _date_substr = date_f.lower()

        # Use SQL aggregate — no full table load
        sessions = self._db_sessions_summary()

        # Fill missing qty/prod_no from loaded Excel data
        case_qty  = {e['case_no']: e['qty']     for e in self.data if e.get('case_no') and e.get('qty')}
        case_prod = {e['case_no']: e['prod_no']  for e in self.data if e.get('case_no') and e.get('prod_no')}

        rows = []
        for s in sessions:
            if not s['case_no']:
                continue
            qty    = s['qty']    or case_qty.get(s['case_no'], 0)
            prod_no = s['prod_no'] or case_prod.get(s['case_no'], '')
            done   = qty > 0 and s['scanned'] >= qty
            rows.append({
                'date': s['date'], 'case_no': s['case_no'],
                'prod_no': prod_no, 'scanned': s['scanned'],
                'scanned_in': s.get('scanned_in', 0),
                'scanned_fix': s.get('scanned_fix', 0),
                'qty': qty, 'done': done, 'is_legacy': s['is_legacy'],
            })

        # Sort newest first
        rows.sort(key=lambda r: r['date'], reverse=True)

        # Apply filters
        if _date_from and _date_to:
            def _in_range(date_str):
                for fmt in ('%d/%m/%Y', '%m/%Y'):
                    try:
                        d = _dt.strptime(date_str.strip(), fmt)
                        return _date_from <= d <= _date_to
                    except ValueError:
                        pass
                return False
            rows = [r for r in rows if _in_range(r['date'])]
        elif _date_substr:
            rows = [r for r in rows if _date_substr in r['date'].lower()]
        if case_f:
            rows = [r for r in rows if case_f in r['case_no'].lower()
                    or case_f in r['prod_no'].lower()]

        self._mgmt_rows = rows
        self._mgmt_page = 0
        self._render_mgmt_page()
        self._update_filter_hint()

    def _render_mgmt_page(self):
        for i in self.mgmt_tree.get_children():
            self.mgmt_tree.delete(i)
        rows        = self._mgmt_rows
        total       = len(rows)
        total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        self._mgmt_page = max(0, min(self._mgmt_page, total_pages - 1))
        start = self._mgmt_page * PAGE_SIZE

        for r in rows[start:start + PAGE_SIZE]:
            rate = f"{r['scanned'] / r['qty'] * 100:.0f}%" if r['qty'] > 0 else "—"
            s_in  = r.get('scanned_in', 0)
            s_out = r['scanned']
            s_fix = r.get('scanned_fix', 0)
            in_str  = f"{s_in}/{r['qty']}" if r['qty'] > 0 else str(s_in)
            out_str = f"{s_out}/{r['qty']} ({rate})" if r['qty'] > 0 else str(s_out)
            fix_str = f"{s_fix}/{r['qty']}" if r['qty'] > 0 else str(s_fix)
            if r['is_legacy']:
                tag, status_str = 'legacy', '⬜ Legacy'
            elif r['done']:
                tag, status_str = 'done', f"✅ Xong"
            else:
                tag, status_str = 'partial', f"🟡 Đang làm"
            self.mgmt_tree.insert('', 'end',
                values=(r['date'], r['case_no'], r['prod_no'],
                        r['qty'], in_str, out_str, fix_str, status_str),
                tags=(tag,))

        self.lbl_mgmt_page.config(
            text=f"Trang {self._mgmt_page + 1}/{total_pages}  ({total} phiên)")
        self.lbl_mgmt_info.config(
            text=f"{total} phiên làm việc | trang {self._mgmt_page + 1}/{total_pages}")

    def _mgmt_prev(self):
        self._mgmt_page = max(0, self._mgmt_page - 1)
        self._render_mgmt_page()

    def _mgmt_next(self):
        total_pages = max(1, (len(self._mgmt_rows) + PAGE_SIZE - 1) // PAGE_SIZE)
        self._mgmt_page = min(total_pages - 1, self._mgmt_page + 1)
        self._render_mgmt_page()

    def _mgmt_sort(self, col):
        if self._mgmt_sort_col == col:
            self._mgmt_sort_rev = not self._mgmt_sort_rev
        else:
            self._mgmt_sort_col = col
            self._mgmt_sort_rev = False
        key_map = {'date': 'date', 'case_no': 'case_no', 'prod_no': 'prod_no',
                   'scanned': 'scanned', 'qty': 'qty'}
        k = key_map.get(col, 'date')
        self._mgmt_rows.sort(key=lambda r: r.get(k, ''), reverse=self._mgmt_sort_rev)
        self._mgmt_page = 0
        self._render_mgmt_page()

    def _mgmt_dbl_click(self, event=None):
        sel = self.mgmt_tree.selection()
        if not sel:
            return
        vals = self.mgmt_tree.item(sel[0], 'values')
        date_str, case_no = vals[0], vals[1]

        # Ask which type to view
        dlg = tk.Toplevel(self)
        dlg.title("Xem dữ liệu")
        dlg.resizable(False, False)
        dlg.grab_set()
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("380x160")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 380) // 2
        y = self.winfo_y() + (self.winfo_height() - 160) // 2
        dlg.geometry(f"380x160+{x}+{y}")

        tk.Label(dlg, text=f"🗂 {case_no}  |  📅 {date_str}",
                 font=FONTS['h3'], bg=COLORS['bg_mid'], fg=COLORS['accent']).pack(pady=(16,10))
        tk.Label(dlg, text="Xem loại quét nào?",
                 font=FONTS['body'], bg=COLORS['bg_mid'], fg=COLORS['text']).pack()
        btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        btn_row.pack(pady=12)
        def go(t):
            dlg.destroy()
            self._open_history_session(date_str, case_no, t)
        self._btn(btn_row, "📥 Đầu vào", lambda: go('IN'),  '#4a3a00').pack(side='left', padx=6)
        self._btn(btn_row, "📤 Đầu ra",  lambda: go('OUT'), '#0a3020').pack(side='left', padx=6)
        self._btn(btn_row, "🔧 In lại",  lambda: go('FIX'), '#1e5f8a').pack(side='left', padx=6)
        self._btn(btn_row, "📋 Tất cả",  lambda: go('ALL'), '#2d4060').pack(side='left', padx=6)

    def _open_history_session(self, date_str, case_no, scan_type='ALL'):
        """Load history tab for this (date, case_no, scan_type)."""""
        if scan_type == 'ALL':
            rows = self._db_scans_for_session(case_no, date_str)
        else:
            rows = self._db_scans_for_session_type(case_no, date_str, scan_type)
        self._hist_rows = rows
        self._hist_ctx  = ('session', date_str, case_no)
        self._hist_page = 0
        type_label = {'IN': '📥 Đầu vào', 'OUT': '📤 Đầu ra', 'FIX': '🔧 In lại', 'ALL': '📋 Tất cả'}.get(scan_type, '')
        self.lbl_hist_ctx.config(
            text=f"📅 {date_str}  |  🗂 {case_no}  [{type_label}]  ({len(rows)} lần quét)",
            fg=COLORS['accent'])
        self._render_hist_page()
        self.nb.select(3)

    # ── Filter dialog ─────────────────────────────────────────────────────────
    def _open_filter_dialog(self):
        today = _date.today()
        dlg = tk.Toplevel(self)
        dlg.title("🔍 Lọc đơn")
        dlg.resizable(False, False)
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("520x280")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 520) // 2
        y = self.winfo_y() + (self.winfo_height() - 280) // 2
        dlg.geometry(f"520x280+{x}+{y}")

        _sb_cfg = dict(bg='#0d1b2a', fg=COLORS['accent'],
                       buttonbackground=COLORS['bg_light'],
                       font=FONTS['body'], relief='flat',
                       highlightthickness=1,
                       highlightcolor=COLORS['accent'],
                       highlightbackground=COLORS['bg_light'],
                       justify='center')

        _cur   = self._mgmt_date_var.get().strip()
        _parts = _cur.split('~') if '~' in _cur else ['', '']

        def _parse_dmy(s):
            p = s.strip().split('/')
            if len(p) == 3:
                return p[0], p[1], p[2]
            return '00', '00', str(today.year)

        _fd, _fm, _fy = _parse_dmy(_parts[0])
        _td, _tm, _ty = _parse_dmy(_parts[1])

        def _make_date_group(parent, label, init_d, init_m, init_y):
            grp = tk.LabelFrame(parent, text=label, font=FONTS['h3'],
                                bg=COLORS['bg_mid'], fg=COLORS['accent'],
                                bd=1, relief='groove', padx=10, pady=8)
            inner = tk.Frame(grp, bg=COLORS['bg_mid'])
            inner.pack()

            def _col(lbl_text, from_, to_, init, w):
                col = tk.Frame(inner, bg=COLORS['bg_mid'])
                col.pack(side='left', padx=6)
                tk.Label(col, text=lbl_text, font=FONTS['body'],
                         bg=COLORS['bg_mid'], fg=COLORS['text_muted']).pack()
                var = tk.StringVar(value=init)
                tk.Spinbox(col, from_=from_, to=to_, textvariable=var,
                           width=w, **_sb_cfg).pack()
                return var

            d_var = _col("Ngày\n(0=bỏ)", 0, 31,                init_d, 4)
            m_var = _col("Tháng\n(0=bỏ)", 0, 12,               init_m, 4)
            y_var = _col("Năm", today.year - 3, today.year + 1, init_y, 6)
            return grp, d_var, m_var, y_var

        range_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        range_row.pack(fill='x', padx=16, pady=(14, 6))
        grp_from, fd_var, fm_var, fy_var = _make_date_group(
            range_row, "📅 Từ ngày", _fd, _fm, _fy)
        grp_from.pack(side='left', expand=True, fill='both', padx=(0, 8))
        tk.Label(range_row, text="→", font=FONTS['h2'],
                 bg=COLORS['bg_mid'], fg=COLORS['text_muted']).pack(side='left')
        grp_to, td_var, tm_var, ty_var = _make_date_group(
            range_row, "📅 Đến ngày", _td, _tm, _ty)
        grp_to.pack(side='left', expand=True, fill='both', padx=(8, 0))

        case_frame = tk.Frame(dlg, bg=COLORS['bg_mid'])
        case_frame.pack(fill='x', padx=16, pady=(4, 8))
        tk.Label(case_frame, text="🗂 DG Case / Prod No.:", font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['text']).pack(side='left', padx=(0, 8))
        case_var = tk.StringVar(value=self._mgmt_case_var.get())
        case_e = tk.Entry(case_frame, textvariable=case_var, font=FONTS['body'],
                          bg='#0d1b2a', fg=COLORS['accent'],
                          insertbackground=COLORS['accent'], relief='flat', bd=5)
        case_e.pack(side='left', fill='x', expand=True, padx=(0, 4))

        def _dmy_to_str(d, m, y):
            try:
                id_, im = int(d.get().strip() or 0), int(m.get().strip() or 0)
                iy = y.get().strip()
                if id_ > 0 and im > 0:
                    return f"{id_:02d}/{im:02d}/{iy}"
                if im > 0:
                    return f"{im:02d}/{iy}"
                return ""
            except Exception:
                return ""

        def apply(e=None):
            f_str = _dmy_to_str(fd_var, fm_var, fy_var)
            t_str = _dmy_to_str(td_var, tm_var, ty_var)
            if f_str and t_str:
                self._mgmt_date_var.set(f"{f_str}~{t_str}")
            elif f_str:
                self._mgmt_date_var.set(f_str)
            else:
                self._mgmt_date_var.set(t_str)
            self._mgmt_case_var.set(case_var.get().strip())
            self._refresh_mgmt()
            self._update_filter_hint()
            dlg.destroy()
            try:
                if self.nb.index(self.nb.select()) == 0:
                    self.entry.focus_set()
            except Exception:
                pass

        def reset_and_close():
            self._mgmt_date_var.set('')
            self._mgmt_case_var.set('')
            self._refresh_mgmt()
            self._update_filter_hint()
            dlg.destroy()

        case_e.bind('<Return>', apply)
        case_e.bind('<KP_Enter>', apply)
        btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        btn_row.pack(pady=(0, 12))
        self._btn(btn_row, "↺ Reset tất cả", reset_and_close, '#444'           ).pack(side='left', padx=6)
        self._btn(btn_row, "✔ Áp dụng",      apply,           COLORS['success']).pack(side='left', padx=6)
        case_e.focus_set()

    def _update_filter_hint(self):
        d = self._mgmt_date_var.get().strip()
        c = self._mgmt_case_var.get().strip()
        parts = []
        if d:
            if '~' in d:
                a, b = d.split('~', 1)
                parts.append(f"📅 {a.strip()} → {b.strip()}")
            else:
                parts.append(f"📅 {d}")
        if c:
            parts.append(f"🗂 {c}")
        if parts:
            self.lbl_filter_hint.config(text="  ".join(parts), fg=COLORS['accent'])
        else:
            self.lbl_filter_hint.config(text="(chưa lọc)", fg=COLORS['text_muted'])

    def _mgmt_reset_filter(self):
        self._mgmt_date_var.set('')
        self._mgmt_case_var.set('')
        self._refresh_mgmt()
        self._update_filter_hint()
