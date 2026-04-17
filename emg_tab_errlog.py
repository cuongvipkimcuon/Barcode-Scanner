"""
EMG Scanner — Tab 4: Log lỗi (mixin).
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime as _dt, date as _date
from emg_constants import COLORS, FONTS, PAGE_SIZE

TYPE_LABELS = {
    'TEM_TRÙNG':        '🚨 Tem trùng vật lý',
    'TEM_LẪN_LÔ':       '🚨 Tem lẫn lô',
    'CẢNH_BÁO_LÔ':      '⚠️ Cảnh báo lô khác',
    'SESSION_CŨ':        '⚠️ Quét lại session cũ',
    'TEM_KHÔNG_HỢP_LỆ': '🚨 Tem không có số hợp lệ',
}


class TabErrlogMixin:

    def _tab_errlog(self):
        frame = tk.Frame(self.nb, bg=COLORS['bg_dark'])
        self.nb.add(frame, text='🚨  Log lỗi')

        fbar = tk.Frame(frame, bg=COLORS['bg_mid'], pady=8)
        fbar.pack(fill='x')
        self._err_date_var      = tk.StringVar()
        self._err_hide_confirmed = tk.BooleanVar(value=True)
        self._btn(fbar, "🔍 Lọc ngày…", self._open_errlog_filter,   '#1e5f8a').pack(side='left', padx=8)
        self._btn(fbar, "↺ Reset",      self._errlog_reset_filter,   '#444'   ).pack(side='left', padx=2)
        self.lbl_err_filter = tk.Label(fbar, text="(chưa lọc)", font=FONTS['body'],
                                        bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_err_filter.pack(side='left', padx=8)
        tk.Checkbutton(fbar, text="Ẩn lỗi đã xác nhận",
                       variable=self._err_hide_confirmed,
                       command=self._refresh_errlog,
                       bg=COLORS['bg_mid'], fg=COLORS['text'],
                       selectcolor=COLORS['bg_dark'],
                       activebackground=COLORS['bg_mid'],
                       font=FONTS['body']).pack(side='left', padx=10)
        self.lbl_err_count = tk.Label(fbar, text="", font=FONTS['body'],
                                       bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_err_count.pack(side='right', padx=12)

        tf = tk.Frame(frame, bg=COLORS['bg_dark'])
        tf.pack(fill='both', expand=True)
        cols   = ('detected_at', 'error_type', 'barcode', 'case_no', 'description', 'confirmed')
        hdrs   = {'detected_at': '⏰ Thời điểm', 'error_type': '⚠️ Loại lỗi',
                  'barcode': '📲 Barcode', 'case_no': '🗂 DG Case',
                  'description': '📝 Mô tả chi tiết', 'confirmed': '✔ Xác nhận'}
        widths = {'detected_at': 150, 'error_type': 120, 'barcode': 140,
                  'case_no': 120, 'description': 400, 'confirmed': 90}

        self.err_tree = ttk.Treeview(tf, columns=cols, show='headings')
        for c in cols:
            self.err_tree.heading(c, text=hdrs[c],
                                   anchor='w' if c == 'description' else 'center')
            self.err_tree.column(c, width=widths.get(c, 100),
                                  anchor='w' if c == 'description' else 'center')
        self.err_tree.tag_configure('danger',    foreground=COLORS['danger'])
        self.err_tree.tag_configure('warning',   foreground=COLORS['warning'])
        self.err_tree.tag_configure('confirmed', foreground=COLORS['text_muted'])
        vsb = ttk.Scrollbar(tf, orient='vertical', command=self.err_tree.yview)
        vsb.pack(side='right', fill='y')
        self.err_tree.pack(fill='both', expand=True)
        self.err_tree.configure(yscrollcommand=vsb.set)
        self.err_tree.bind('<Double-Button-1>', self._errlog_dbl_click)

        abar = tk.Frame(frame, bg=COLORS['bg_dark'], pady=4)
        abar.pack(fill='x')
        self._btn(abar, "◀ Trước",  self._err_prev, '#2d4060').pack(side='left', padx=8)
        self.lbl_err_page = tk.Label(abar, text="Trang 1", font=FONTS['body'],
                                      bg=COLORS['bg_dark'], fg=COLORS['text_muted'])
        self.lbl_err_page.pack(side='left', padx=6)
        self._btn(abar, "Tiếp ▶",   self._err_next, '#2d4060').pack(side='left', padx=4)
        self._btn(abar, "🔐 Xác nhận lỗi đã chọn",
                  self._confirm_selected_errors, '#1a4a2e').pack(side='right', padx=8)
        self._btn(abar, "🗑 Xoá lỗi đã chọn",
                  self._delete_selected_errors,  '#4a1a1a').pack(side='right', padx=4)
        tk.Label(abar, text="💡 Chọn 1 hoặc nhiều dòng rồi dùng nút bên phải",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(side='right', padx=12)

    # ── Logic ─────────────────────────────────────────────────────────────────
    def _refresh_errlog(self, event=None):
        all_rows = self._err_load()

        if self._err_hide_confirmed and self._err_hide_confirmed.get():
            all_rows = [r for r in all_rows if not r['confirmed']]

        date_f = self._err_date_var.get().strip() if self._err_date_var else ''
        if '~' in date_f:
            parts = date_f.split('~', 1)
            def _try_parse(s):
                for fmt in ('%d/%m/%Y', '%m/%Y'):
                    try:
                        return _dt.strptime(s.strip(), fmt)
                    except ValueError:
                        pass
                return None
            _df = _try_parse(parts[0])
            _dt2 = _try_parse(parts[1])
            if _df and _dt2:
                def _in_range(r):
                    try:
                        d = _dt.strptime(r['detected_at'][:10], '%d/%m/%Y')
                        return _df <= d <= _dt2
                    except Exception:
                        return False
                all_rows = [r for r in all_rows if _in_range(r)]
        elif date_f:
            all_rows = [r for r in all_rows if date_f.lower() in r['detected_at'].lower()]

        self._err_rows = all_rows
        self._err_page = 0
        self._render_errlog_page()

    def _render_errlog_page(self):
        for i in self.err_tree.get_children():
            self.err_tree.delete(i)
        rows        = self._err_rows
        total       = len(rows)
        total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        self._err_page = max(0, min(self._err_page, total_pages - 1))
        start = self._err_page * PAGE_SIZE

        for r in rows[start:start + PAGE_SIZE]:
            confirmed_str = f"✔ {r['confirmed_at'][:10]}" if r['confirmed'] else '—'
            if r['confirmed']:
                tag = 'confirmed'
            elif r['error_type'] in ('TEM_TRÙNG', 'TEM_LẪN_LÔ', 'TEM_KHÔNG_HỢP_LỆ'):
                tag = 'danger'
            else:
                tag = 'warning'
            self.err_tree.insert('', 'end', iid=str(r['id']),
                values=(r['detected_at'],
                        TYPE_LABELS.get(r['error_type'], r['error_type']),
                        r['barcode'], r['case_no'],
                        r['description'], confirmed_str),
                tags=(tag,))

        self.lbl_err_page.config(text=f"Trang {self._err_page + 1}/{total_pages}")
        unconfirmed = sum(1 for r in self._err_rows if not r['confirmed'])
        self.lbl_err_count.config(
            text=f"{total} lỗi  |  ⚠️ chưa xử lý: {unconfirmed}",
            fg=COLORS['danger'] if unconfirmed else COLORS['text_muted'])

    def _err_prev(self):
        self._err_page = max(0, self._err_page - 1)
        self._render_errlog_page()

    def _err_next(self):
        total_pages = max(1, (len(self._err_rows) + PAGE_SIZE - 1) // PAGE_SIZE)
        self._err_page = min(total_pages - 1, self._err_page + 1)
        self._render_errlog_page()

    def _ask_errlog_password(self):
        """Returns True if correct system password entered."""
        dlg = tk.Toplevel(self)
        dlg.title("🔐 Xác nhận")
        dlg.resizable(False, False)
        dlg.grab_set()
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("320x160")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 320) // 2
        y = self.winfo_y() + (self.winfo_height() - 160) // 2
        dlg.geometry(f"320x160+{x}+{y}")
        tk.Label(dlg, text="Nhập mật khẩu để xác nhận:",
                 font=FONTS['h3'], bg=COLORS['bg_mid'], fg=COLORS['text']).pack(pady=(20, 8))
        pw_var = tk.StringVar()
        pw_e = tk.Entry(dlg, textvariable=pw_var, show='●', font=FONTS['mono'],
                        width=20, bg='#0d1b2a', fg=COLORS['accent'],
                        insertbackground=COLORS['accent'], relief='flat', bd=6)
        pw_e.pack()
        pw_e.focus_set()
        result = {'ok': False}

        def ok(e=None):
            if pw_var.get() == self.cfg.get('system_password', 'cuongdeptrai'):
                result['ok'] = True
                dlg.destroy()
            else:
                pw_var.set('')
                pw_e.config(highlightthickness=2,
                            highlightbackground=COLORS['danger'])
                dlg.after(600, lambda: pw_e.config(highlightthickness=0))

        pw_e.bind('<Return>', ok)
        pw_e.bind('<KP_Enter>', ok)
        btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        btn_row.pack(pady=12)
        self._btn(btn_row, "Huỷ",  dlg.destroy, '#555'          ).pack(side='left', padx=6)
        self._btn(btn_row, "✔ OK", ok,           COLORS['success']).pack(side='left', padx=6)
        self.wait_window(dlg)
        return result['ok']

    def _confirm_selected_errors(self):
        sel = self.err_tree.selection()
        if not sel:
            messagebox.showinfo("Thông báo", "Chọn ít nhất 1 dòng lỗi.")
            return
        if not self._ask_errlog_password():
            return
        for iid in sel:
            self._err_confirm(int(iid))
        self._refresh_errlog()

    def _delete_selected_errors(self):
        sel = self.err_tree.selection()
        if not sel:
            messagebox.showinfo("Thông báo", "Chọn ít nhất 1 dòng lỗi.")
            return
        if not self._ask_errlog_password():
            return
        for iid in sel:
            self._err_delete(int(iid))
        self._refresh_errlog()

    def _open_errlog_filter(self):
        today = _date.today()
        dlg = tk.Toplevel(self)
        dlg.title("🔍 Lọc log lỗi")
        dlg.resizable(False, False)
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("520x220")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 520) // 2
        y = self.winfo_y() + (self.winfo_height() - 220) // 2
        dlg.geometry(f"520x220+{x}+{y}")

        _sb = dict(bg='#0d1b2a', fg=COLORS['accent'],
                   buttonbackground=COLORS['bg_light'],
                   font=FONTS['body'], relief='flat',
                   highlightthickness=1,
                   highlightcolor=COLORS['accent'],
                   highlightbackground=COLORS['bg_light'],
                   justify='center')

        _cur   = self._err_date_var.get().strip()
        _parts = _cur.split('~') if '~' in _cur else ['', '']

        def _parse_dmy(s):
            p = s.strip().split('/')
            if len(p) == 3:
                return p[0], p[1], p[2]
            return '00', '00', str(today.year)

        _fd, _fm, _fy = _parse_dmy(_parts[0])
        _td, _tm, _ty = _parse_dmy(_parts[1])

        def _grp(parent, label, id_, im, iy):
            grp = tk.LabelFrame(parent, text=label, font=FONTS['h3'],
                                bg=COLORS['bg_mid'], fg=COLORS['accent'],
                                bd=1, relief='groove', padx=10, pady=8)
            inner = tk.Frame(grp, bg=COLORS['bg_mid'])
            inner.pack()

            def _col(lbl, f, t, iv, w):
                c = tk.Frame(inner, bg=COLORS['bg_mid'])
                c.pack(side='left', padx=6)
                tk.Label(c, text=lbl, font=FONTS['body'],
                         bg=COLORS['bg_mid'], fg=COLORS['text_muted']).pack()
                v = tk.StringVar(value=iv)
                tk.Spinbox(c, from_=f, to=t, textvariable=v, width=w, **_sb).pack()
                return v

            dv = _col("Ngày\n(0=bỏ)",  0, 31,                id_, 4)
            mv = _col("Tháng\n(0=bỏ)", 0, 12,                im,  4)
            yv = _col("Năm", today.year - 3, today.year + 1,  iy,  6)
            return grp, dv, mv, yv

        rrow = tk.Frame(dlg, bg=COLORS['bg_mid'])
        rrow.pack(fill='x', padx=16, pady=(14, 6))
        gf, fdv, fmv, fyv = _grp(rrow, "📅 Từ ngày", _fd, _fm, _fy)
        gf.pack(side='left', expand=True, fill='both', padx=(0, 8))
        tk.Label(rrow, text="→", font=FONTS['h2'],
                 bg=COLORS['bg_mid'], fg=COLORS['text_muted']).pack(side='left')
        gt, tdv, tmv, tyv = _grp(rrow, "📅 Đến ngày", _td, _tm, _ty)
        gt.pack(side='left', expand=True, fill='both', padx=(8, 0))

        def _dmy(d, m, y):
            try:
                id2, im2 = int(d.get().strip() or 0), int(m.get().strip() or 0)
                iy2 = y.get().strip()
                if id2 > 0 and im2 > 0:
                    return f"{id2:02d}/{im2:02d}/{iy2}"
                if im2 > 0:
                    return f"{im2:02d}/{iy2}"
                return ""
            except Exception:
                return ""

        def apply(e=None):
            f = _dmy(fdv, fmv, fyv)
            t = _dmy(tdv, tmv, tyv)
            self._err_date_var.set(f"{f}~{t}" if f and t else f or t)
            self._refresh_errlog()
            self._update_errlog_hint()
            dlg.destroy()

        def reset():
            self._err_date_var.set('')
            self._refresh_errlog()
            self._update_errlog_hint()
            dlg.destroy()

        br = tk.Frame(dlg, bg=COLORS['bg_mid'])
        br.pack(pady=(0, 12))
        self._btn(br, "↺ Reset",    reset, '#444'           ).pack(side='left', padx=6)
        self._btn(br, "✔ Áp dụng", apply, COLORS['success']).pack(side='left', padx=6)

    def _update_errlog_hint(self):
        d = self._err_date_var.get().strip() if self._err_date_var else ''
        if d:
            if '~' in d:
                a, b = d.split('~', 1)
                self.lbl_err_filter.config(
                    text=f"📅 {a.strip()} → {b.strip()}", fg=COLORS['accent'])
            else:
                self.lbl_err_filter.config(text=f"📅 {d}", fg=COLORS['accent'])
        else:
            self.lbl_err_filter.config(text="(chưa lọc)", fg=COLORS['text_muted'])

    def _errlog_reset_filter(self):
        if self._err_date_var:
            self._err_date_var.set('')
        self._refresh_errlog()
        self._update_errlog_hint()

    def _errlog_dbl_click(self, event=None):
        sel = self.err_tree.selection()
        if not sel:
            return
        iid = sel[0]
        rec = next((r for r in self._err_rows if str(r['id']) == iid), None)
        if not rec:
            return

        dlg = tk.Toplevel(self)
        dlg.title("📋 Chi tiết lỗi")
        dlg.resizable(False, False)
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("560x340")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 560) // 2
        y = self.winfo_y() + (self.winfo_height() - 340) // 2
        dlg.geometry(f"560x340+{x}+{y}")

        is_danger = rec['error_type'] in ('TEM_TRÙNG', 'TEM_LẪN_LÔ', 'TEM_KHÔNG_HỢP_LỆ')
        hdr_color = COLORS['danger'] if is_danger else COLORS['warning']
        tk.Label(dlg,
                 text=TYPE_LABELS.get(rec['error_type'], rec['error_type']),
                 font=FONTS['h2'], bg=COLORS['bg_mid'], fg=hdr_color).pack(pady=(16, 8))

        g = tk.Frame(dlg, bg=COLORS['bg_mid'])
        g.pack(fill='x', padx=20)
        fields = [
            ("⏰ Thời điểm", rec['detected_at']),
            ("📲 Barcode",   rec['barcode']),
            ("🗂 DG Case",   rec['case_no'] or '—'),
            ("✔ Xác nhận",  f"✔ {rec['confirmed_at'][:10]}" if rec['confirmed'] else 'Chưa'),
        ]
        for i, (lbl, val) in enumerate(fields):
            tk.Label(g, text=lbl, font=FONTS['h3'],
                     bg=COLORS['bg_mid'], fg=COLORS['text_muted'],
                     anchor='w', width=16).grid(row=i, column=0, sticky='w', pady=3)
            tk.Label(g, text=val, font=FONTS['body'],
                     bg=COLORS['bg_light'], fg=COLORS['text'],
                     anchor='w', padx=8, pady=3, width=38).grid(
                row=i, column=1, sticky='ew', padx=(4, 0), pady=3)

        tk.Label(dlg, text="📝 Mô tả chi tiết:", font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['text_muted']).pack(anchor='w', padx=20, pady=(12, 4))
        txt = tk.Text(dlg, font=FONTS['body'], height=5, wrap='word',
                      bg='#0d1b2a', fg=COLORS['text'], relief='flat', padx=8, pady=6)
        txt.pack(fill='x', padx=20)
        txt.insert('1.0', rec['description'])
        txt.config(state='disabled')
        self._btn(dlg, "Đóng", dlg.destroy, '#444').pack(pady=12)

    def _open_errlog_for_case(self, case_no=None):
        if case_no is None:
            case_no = self.qual_case_var.get().strip()
        if not case_no:
            return
        all_errs = self._err_load()
        self._err_rows = [r for r in all_errs if r['case_no'] == case_no]
        self._err_page = 0
        if self._err_date_var:
            self._err_date_var.set('')
        self.lbl_err_filter.config(
            text=f"🗂 Lô: {case_no}  ({len(self._err_rows)} lỗi)",
            fg=COLORS['accent'])
        self._render_errlog_page()
        self.nb.select(4)
