"""
EMG Scanner — Tab: Cert Version Map (mixin).
Xem tự do, chỉnh sửa cần password.
Mỗi DG Case 1 dòng, lọc theo version, phân trang 50.
"""
import tkinter as tk
from tkinter import ttk
from emg_constants import COLORS, FONTS

PAGE_SIZE_CERT = 50


class TabCertMapMixin:

    def _tab_certmap(self):
        frame = tk.Frame(self.nb, bg=COLORS['bg_dark'])
        self.nb.add(frame, text='📋  Cert Version')
        self._certmap_rows   = []
        self._certmap_filtered = []
        self._certmap_page   = 0

        # Top bar
        top = tk.Frame(frame, bg=COLORS['bg_mid'], pady=8)
        top.pack(fill='x')
        tk.Label(top, text="📋 Cert Version Map",
                 font=FONTS['h3'], bg=COLORS['bg_mid'],
                 fg=COLORS['accent']).pack(side='left', padx=12)
        tk.Label(top, text="Xem tự do  ·  Chỉnh sửa cần mật khẩu",
                 font=FONTS['body'], bg=COLORS['bg_mid'],
                 fg=COLORS['text_muted']).pack(side='left', padx=6)
        self._btn(top, "🔄 Refresh", self._cert_map_refresh, '#2d4060').pack(side='left', padx=8)
        self._btn(top, "📋 Assign version…",
                  lambda: self._ask_system_password("🔒 Xác nhận assign", self._certmap_open_assign_dialog),
                  '#1e5f8a').pack(side='left', padx=4)
        self._btn(top, "✏️ Sửa dòng chọn",
                  lambda: self._ask_system_password("🔒 Xác nhận sửa", self._certmap_reassign_selected),
                  '#1a3a4a').pack(side='right', padx=4)
        self._btn(top, "🗑 Xoá dòng chọn",
                  lambda: self._ask_system_password("🔒 Xác nhận xoá", self._cert_map_delete_selected),
                  '#4a1a1a').pack(side='right', padx=4)
        self._btn(top, "🗑 Xoá tất cả",
                  lambda: self._ask_system_password("🔒 Xác nhận xoá tất cả", self._cert_map_clear_all),
                  '#4a1a1a').pack(side='right', padx=4)

        # Filter bar
        fbar = tk.Frame(frame, bg=COLORS['bg_dark'], pady=4)
        fbar.pack(fill='x', padx=12)
        tk.Label(fbar, text="Lọc:", font=FONTS['body'],
                 bg=COLORS['bg_dark'], fg=COLORS['text_muted']).pack(side='left')
        self._certmap_filter_var = tk.StringVar(value='ALL')
        for val, label in [('ALL','📋 Tất cả'), ('Standard','✅ Standard'),
                           ('USA','🌐 USA'), ('Other','🔵 Khác')]:
            tk.Radiobutton(fbar, text=label, variable=self._certmap_filter_var,
                           value=val, command=self._certmap_apply_filter,
                           bg=COLORS['bg_dark'], fg=COLORS['text'],
                           selectcolor=COLORS['bg_light'],
                           activebackground=COLORS['bg_dark'],
                           font=FONTS['body'], relief='flat',
                           cursor='hand2').pack(side='left', padx=6)
        # Search
        tk.Label(fbar, text="│", bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(side='left', padx=4)
        self._certmap_search_var = tk.StringVar()
        self._btn(fbar, "🔍 Tìm mã…", self._certmap_open_search, '#1e5f8a').pack(side='left', padx=2)
        self._btn(fbar, "✖", self._certmap_clear_search, '#555', 2).pack(side='left', padx=2)
        self._lbl_certmap_kw = tk.Label(fbar, text="", font=FONTS['body'],
                                         bg=COLORS['bg_dark'], fg=COLORS['accent'])
        self._lbl_certmap_kw.pack(side='left', padx=4)

        self._lbl_certmap_count = tk.Label(fbar, text="", font=FONTS['body'],
                                            bg=COLORS['bg_dark'], fg=COLORS['text_muted'])
        self._lbl_certmap_count.pack(side='right', padx=8)

        # Info
        tk.Label(frame,
                 text="💡 Khi quét Đầu vào gặp model có nhiều version, app sẽ hỏi chọn — kết quả lưu vào đây tự động.",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(anchor='w', padx=12, pady=(2,4))

        # Tree
        tf = tk.Frame(frame, bg=COLORS['bg_dark'])
        tf.pack(fill='both', expand=True, padx=12, pady=(0,4))
        cols = ('case_no', 'model', 'cert_version', 'assigned_at', 'note')
        self._cert_map_tree = ttk.Treeview(tf, columns=cols, show='headings')
        self._cert_map_tree.heading('case_no',      text='🗂 DG Case',       anchor='w')
        self._cert_map_tree.heading('model',        text='Model',            anchor='center')
        self._cert_map_tree.heading('cert_version', text='Version đã chọn', anchor='center')
        self._cert_map_tree.heading('assigned_at',  text='⏰ Assign lúc',   anchor='center')
        self._cert_map_tree.heading('note',         text='Thông số',         anchor='w')
        self._cert_map_tree.column('case_no',      width=150, anchor='w')
        self._cert_map_tree.column('model',        width=80,  anchor='center')
        self._cert_map_tree.column('cert_version', width=110, anchor='center')
        self._cert_map_tree.column('assigned_at',  width=140, anchor='center')
        self._cert_map_tree.column('note',         width=280, anchor='w')
        self._cert_map_tree.tag_configure('standard', foreground=COLORS['success'])
        self._cert_map_tree.tag_configure('usa',      foreground=COLORS['warning'])
        self._cert_map_tree.tag_configure('other',    foreground=COLORS['accent'])
        vsb = ttk.Scrollbar(tf, orient='vertical', command=self._cert_map_tree.yview)
        vsb.pack(side='right', fill='y')
        self._cert_map_tree.pack(fill='both', expand=True)
        self._cert_map_tree.configure(yscrollcommand=vsb.set)
        self._cert_map_tree.bind('<Double-Button-1>', self._certmap_dbl_click)

        # Pagination
        pg = tk.Frame(frame, bg=COLORS['bg_dark'], pady=4)
        pg.pack(fill='x', padx=12)
        self._btn(pg, "◀ Trước", self._certmap_prev, '#2d4060').pack(side='left', padx=4)
        self._lbl_certmap_page = tk.Label(pg, text="Trang 1", font=FONTS['body'],
                                           bg=COLORS['bg_dark'], fg=COLORS['text_muted'])
        self._lbl_certmap_page.pack(side='left', padx=6)
        self._btn(pg, "Tiếp ▶", self._certmap_next, '#2d4060').pack(side='left', padx=4)

    # ── Logic ─────────────────────────────────────────────────────────────────
    def _cert_map_refresh(self):
        if not hasattr(self, '_cert_map_tree'):
            return
        if not hasattr(self, '_certmap_rows'):
            self._certmap_rows    = []
            self._certmap_filtered = []
            self._certmap_page    = 0

        # Chỉ hiện những case đã explicitly assign trong DB
        assigned = self._cert_map_all()  # [{case_no, model, cert_version}]

        rows = []
        for r in assigned:
            case_no = r['case_no']
            model   = r['model']
            ver     = r['cert_version'] or ''
            note    = ''
            model_keys = self._get_cert_models_for_lookup(model) if hasattr(self, '_get_cert_models_for_lookup') else [model]
            versions = {}
            for mk in model_keys:
                versions = getattr(self, 'cert_data', {}).get(mk, {})
                if versions:
                    break
            if ver in versions:
                e   = versions[ver]
                std = str(e.get('Standard', '') or '')
                wll = str(e.get('WLL', '') or '')
                note = f"{std}  |  WLL: {wll}" if std or wll else ''
            rows.append({
                'case_no': case_no, 'model': model,
                'cert_version': ver or 'Standard',
                'note': note,
                'assigned_at': r.get('assigned_at', ''),
                'ver_type': ver.upper() if ver else 'STANDARD',
            })

        rows.sort(key=lambda r: r['case_no'])
        self._certmap_rows = rows
        self._certmap_page = 0
        self._certmap_apply_filter()

    def _certmap_open_search(self):
        dlg = tk.Toplevel(self)
        dlg.title("🔍 Tìm mã")
        dlg.resizable(False, False)
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("300x130")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 300) // 2
        y = self.winfo_y() + (self.winfo_height() - 130) // 2
        dlg.geometry(f"300x130+{x}+{y}")
        tk.Label(dlg, text="Nhập DG Case hoặc Model:", font=FONTS['body'],
                 bg=COLORS['bg_mid'], fg=COLORS['text']).pack(anchor='w', padx=16, pady=(14,4))
        kw_var = tk.StringVar(value=self._certmap_search_var.get())
        e = tk.Entry(dlg, textvariable=kw_var, font=FONTS['mono'], width=24,
                     bg='#0d1b2a', fg=COLORS['accent'],
                     insertbackground=COLORS['accent'], relief='flat', bd=6)
        e.pack(padx=16, fill='x')
        e.focus_set(); e.select_range(0, tk.END)
        def apply(ev=None):
            self._certmap_search_var.set(kw_var.get().strip())
            self._certmap_apply_filter()
            dlg.destroy()
        e.bind('<Return>', apply); e.bind('<KP_Enter>', apply)
        btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        btn_row.pack(pady=8)
        self._btn(btn_row, "🔍 Tìm", apply, COLORS['accent']).pack(side='left', padx=6)
        self._btn(btn_row, "Huỷ", dlg.destroy, '#555').pack(side='left', padx=6)

    def _certmap_clear_search(self):
        self._certmap_search_var.set('')
        self._certmap_apply_filter()

    def _certmap_apply_filter(self):
        f  = self._certmap_filter_var.get() if hasattr(self, '_certmap_filter_var') else 'ALL'
        kw = self._certmap_search_var.get().strip().lower() if hasattr(self, '_certmap_search_var') else ''
        if f == 'ALL':
            rows = self._certmap_rows
        elif f == 'Standard':
            rows = [r for r in self._certmap_rows if r['ver_type'] in ('', 'STANDARD')]
        elif f == 'USA':
            rows = [r for r in self._certmap_rows if r['ver_type'] == 'USA']
        else:
            rows = [r for r in self._certmap_rows if r['ver_type'] not in ('', 'STANDARD', 'USA')]
        if kw:
            rows = [r for r in rows if kw in r['case_no'].lower() or kw in r['model'].lower()]
        self._certmap_filtered = rows
        self._certmap_page = 0
        if hasattr(self, '_lbl_certmap_kw'):
            self._lbl_certmap_kw.config(text=f"🔍 '{kw}'" if kw else "")
        self._certmap_render()

    def _certmap_render(self):
        for i in self._cert_map_tree.get_children():
            self._cert_map_tree.delete(i)
        rows  = self._certmap_filtered
        total = len(rows)
        pages = max(1, (total + PAGE_SIZE_CERT - 1) // PAGE_SIZE_CERT)
        self._certmap_page = max(0, min(self._certmap_page, pages - 1))
        start = self._certmap_page * PAGE_SIZE_CERT
        for r in rows[start:start + PAGE_SIZE_CERT]:
            vt = r['ver_type']
            tag = 'usa' if vt == 'USA' else ('standard' if vt in ('', 'STANDARD') else 'other')
            self._cert_map_tree.insert('', 'end',
                values=(r['case_no'], r['model'], r['cert_version'],
                        r.get('assigned_at', ''), r['note']),
                tags=(tag,))
        self._lbl_certmap_page.config(text=f"Trang {self._certmap_page+1}/{pages}")
        self._lbl_certmap_count.config(
            text=f"{total} dòng  |  tổng {len(self._certmap_rows)}")

    def _certmap_prev(self):
        self._certmap_page = max(0, self._certmap_page - 1)
        self._certmap_render()

    def _certmap_next(self):
        pages = max(1, (len(self._certmap_filtered) + PAGE_SIZE_CERT - 1) // PAGE_SIZE_CERT)
        self._certmap_page = min(pages - 1, self._certmap_page + 1)
        self._certmap_render()

    def _certmap_open_assign_dialog(self):
        """Dialog để assign cert version cho 1 case_no cụ thể."""
        dlg = tk.Toplevel(self)
        dlg.title("📋 Assign Cert Version")
        dlg.resizable(False, False)
        dlg.grab_set()
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("400x220")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 400) // 2
        y = self.winfo_y() + (self.winfo_height() - 220) // 2
        dlg.geometry(f"400x220+{x}+{y}")

        tk.Label(dlg, text="🗂 Nhập DG Case No.:", font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['text']).pack(anchor='w', padx=20, pady=(16,4))
        case_var = tk.StringVar()
        case_e = tk.Entry(dlg, textvariable=case_var, font=FONTS['mono'], width=26,
                          bg='#0d1b2a', fg=COLORS['accent'],
                          insertbackground=COLORS['accent'], relief='flat', bd=6)
        case_e.pack(padx=20, fill='x')
        case_e.focus_set()

        status_lbl = tk.Label(dlg, text="", font=FONTS['body'],
                               bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        status_lbl.pack(pady=(6,0))

        ver_frame = tk.Frame(dlg, bg=COLORS['bg_mid'])
        ver_frame.pack(pady=6)

        def lookup(e=None):
            # Clear old buttons
            for w in ver_frame.winfo_children():
                w.destroy()
            case_no = case_var.get().strip()
            if not case_no:
                return
            # Find model from self.data
            model = ''
            for entry in getattr(self, 'data', []):
                if str(entry.get('case_no', '') or '').strip() == case_no:
                    model = self._parse_model_from_prodno(
                        str(entry.get('prod_no', '') or '').strip())
                    break
            if not model:
                status_lbl.config(text=f"❌ Không tìm thấy case '{case_no}' trong file note",
                                   fg=COLORS['danger'])
                return
            model_keys = self._get_cert_models_for_lookup(model) if hasattr(self, '_get_cert_models_for_lookup') else [model]
            versions = {}
            for mk in model_keys:
                versions = getattr(self, 'cert_data', {}).get(mk, {})
                if versions:
                    model = mk
                    break
            if not versions:
                status_lbl.config(text=f"❌ Model {model} không có trong file Data",
                                   fg=COLORS['danger'])
                return
            if len(versions) == 1:
                ver   = list(versions.keys())[0]
                entry = versions[ver]
                self._cert_map_set(case_no, model, ver, entry)  # save snapshot
                self._cert_map_refresh()
                status_lbl.config(
                    text=f"✅ {case_no} → {ver or 'Standard'} (tự động, chỉ có 1 version)",
                    fg=COLORS['success'])
                return
            status_lbl.config(
                text=f"Model {model} — chọn version:", fg=COLORS['accent'])
            for ver, entry in versions.items():
                label = ver or 'Standard'
                std   = str(entry.get('Standard', '') or '')[:25]
                def pick(v=ver, c=case_no, m=model, e=entry):
                    self._cert_map_set(c, m, v, e)  # save snapshot
                    self._cert_map_refresh()
                    status_lbl.config(
                        text=f"✅ {c} → {v or 'Standard'}", fg=COLORS['success'])
                    for w in ver_frame.winfo_children():
                        w.destroy()
                self._btn(ver_frame, f"{label}\n{std}",
                          pick, '#1e5f8a').pack(side='left', padx=6)

        case_e.bind('<Return>',   lookup)
        case_e.bind('<KP_Enter>', lookup)

        btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        btn_row.pack(pady=(4,0))
        self._btn(btn_row, "🔍 Tìm", lookup,      COLORS['accent']).pack(side='left', padx=6)
        self._btn(btn_row, "Đóng",   dlg.destroy, '#555'          ).pack(side='left', padx=6)

    def _certmap_dbl_click(self, event=None):
        sel = self._cert_map_tree.selection()
        if not sel:
            return
        vals    = self._cert_map_tree.item(sel[0], 'values')
        case_no = vals[0]
        model   = vals[1]
        ver     = vals[2]

        # Get snapshot from DB
        ver_db, snap, assigned_at = self._cert_map_get_full(case_no)

        dlg = tk.Toplevel(self)
        dlg.title(f"📋 Chi tiết cert — {case_no}")
        dlg.resizable(False, False)
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("560x600")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 540) // 2
        y = self.winfo_y() + (self.winfo_height() - 520) // 2
        dlg.geometry(f"540x520+{x}+{y}")

        # Header
        hdr = tk.Frame(dlg, bg=COLORS['bg_light'], pady=10)
        hdr.pack(fill='x')
        tk.Label(hdr, text=f"🗂 {case_no}",
                 font=FONTS['h2'], bg=COLORS['bg_light'],
                 fg=COLORS['accent']).pack(side='left', padx=16)
        tk.Label(hdr, text=f"Model: {model}  |  Version: {ver}",
                 font=FONTS['h3'], bg=COLORS['bg_light'],
                 fg=COLORS['text_muted']).pack(side='left', padx=8)

        # Source indicator + assigned_at
        src_frame = tk.Frame(dlg, bg=COLORS['bg_mid'], pady=4)
        src_frame.pack(fill='x')
        if snap:
            src_text = "📌 Dữ liệu từ snapshot (revision-safe)"
            src_color = COLORS['success']
        else:
            src_text = "⚠️ Chưa có snapshot — đang đọc từ file Data"
            src_color = COLORS['warning']
        tk.Label(src_frame, text=src_text, font=FONTS['body'],
                 bg=COLORS['bg_mid'], fg=src_color).pack(side='left', padx=16)
        if assigned_at:
            tk.Label(src_frame, text=f"⏰ Assign lúc: {assigned_at}",
                     font=FONTS['body'], bg=COLORS['bg_mid'],
                     fg=COLORS['text_muted']).pack(side='right', padx=16)

        # Data fields
        data = snap if snap else {}
        if not snap:
            # Try live cert_data
            model_keys = self._get_cert_models_for_lookup(model) if hasattr(self, '_get_cert_models_for_lookup') else [model]
            versions = {}
            for mk in model_keys:
                versions = getattr(self, 'cert_data', {}).get(mk, {})
                if versions:
                    break
            data = versions.get(ver_db or '', versions.get('', {}))

        fields = [
            ('Standard',          '📐 Standard'),
            ('CE-mark',           '🏷 CE-mark'),
            ('Safety factor',     '🔒 Safety factor'),
            ('WLL',               '⚖️ WLL'),
            ('Min. Breaking Load','💥 Min. Breaking Load'),
            ('Weight of bag',     '🎒 Weight of bag'),
            ('Webbing Material',  '🧵 Webbing Material'),
            ('Sling length',      '📏 Sling length'),
            ('Test standard',     '🧪 Test standard'),
            ('Safety factor2',    '🔒 Safety factor 2'),
            ('Test cert. No.',    '📋 Test cert. No.'),
            ('Test cert. Date',   '📅 Test cert. Date'),
            ('Test house',        '🏢 Test house'),
            ('FIBC Class',        '🏭 FIBC Class'),
        ]

        body = tk.Frame(dlg, bg=COLORS['bg_dark'])
        body.pack(fill='both', expand=True, padx=14, pady=(4,4))

        for key, label in fields:
            row = tk.Frame(body, bg=COLORS['bg_dark'])
            row.pack(fill='x', pady=2)
            tk.Label(row, text=label, font=FONTS['h3'],
                     bg=COLORS['bg_dark'], fg=COLORS['text_muted'],
                     anchor='w', width=22).pack(side='left')
            val = str(data.get(key, '') or '') if data else ''
            tk.Label(row, text=val if val else '—',
                     font=FONTS['body'], bg=COLORS['bg_light'],
                     fg=COLORS['text'], anchor='w',
                     padx=10, pady=3, relief='flat').pack(side='left', fill='x', expand=True)

        self._btn(dlg, "Đóng", dlg.destroy, '#555').pack(pady=8)

    def _certmap_reassign_selected(self):
        """Xóa assignment cũ và mở dialog assign lại cho case đó."""
        sel = self._cert_map_tree.selection()
        if not sel:
            return
        vals    = self._cert_map_tree.item(sel[0], 'values')
        case_no = vals[0]
        # Delete old assignment
        self._cert_map_delete(case_no)
        self._cert_map_refresh()
        # Open assign dialog for this case
        self._certmap_open_assign_dialog_for(case_no)

    def _certmap_open_assign_dialog_for(self, case_no):
        """Open assign dialog pre-filled with a specific case_no."""
        # Find model from self.data
        model = ''
        for entry in getattr(self, 'data', []):
            if str(entry.get('case_no', '') or '').strip() == case_no:
                model = self._parse_model_from_prodno(
                    str(entry.get('prod_no', '') or '').strip())
                break
        if not model:
            from tkinter import messagebox
            messagebox.showerror("Lỗi", f"Không tìm thấy case '{case_no}' trong file note.")
            return
        model_keys = self._get_cert_models_for_lookup(model) if hasattr(self, '_get_cert_models_for_lookup') else [model]
        versions = {}
        for mk in model_keys:
            versions = getattr(self, 'cert_data', {}).get(mk, {})
            if versions:
                model = mk
                break
        if not versions:
            from tkinter import messagebox
            messagebox.showerror("Lỗi", f"Model {model} không có trong file Data.")
            return

        dlg = tk.Toplevel(self)
        dlg.title(f"✏️ Assign lại — {case_no}")
        dlg.resizable(False, False)
        dlg.grab_set()
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("420x200")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 420) // 2
        y = self.winfo_y() + (self.winfo_height() - 200) // 2
        dlg.geometry(f"420x200+{x}+{y}")

        tk.Label(dlg, text=f"🗂 {case_no}  |  Model {model}",
                 font=FONTS['h3'], bg=COLORS['bg_mid'],
                 fg=COLORS['accent']).pack(pady=(14,4))
        tk.Label(dlg, text="⚠️ Assignment cũ đã xóa — chọn version mới:",
                 font=FONTS['body'], bg=COLORS['bg_mid'],
                 fg=COLORS['warning']).pack()

        status_lbl = tk.Label(dlg, text="", font=FONTS['body'],
                               bg=COLORS['bg_mid'], fg=COLORS['success'])
        status_lbl.pack(pady=(4,0))

        btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        btn_row.pack(pady=12)
        for ver, entry in versions.items():
            label = ver or 'Standard'
            std   = str(entry.get('Standard', '') or '')[:25]
            def pick(v=ver, e=entry):
                self._cert_map_set(case_no, model, v, e)
                self._cert_map_refresh()
                status_lbl.config(text=f"✅ Đã assign: {v or 'Standard'}")
                for w in btn_row.winfo_children():
                    w.destroy()
            btn_text = f"{label}\n{std}"
            self._btn(btn_row, btn_text, pick, '#1e5f8a').pack(side='left', padx=6)
        self._btn(btn_row, "Huỷ", dlg.destroy, '#555').pack(side='left', padx=6)

    def _cert_map_delete_selected(self):
        sel = self._cert_map_tree.selection()
        if not sel:
            return
        case_no = self._cert_map_tree.item(sel[0], 'values')[0]
        self._cert_map_delete(case_no)
        self._cert_map_refresh()

    def _cert_map_clear_all(self):
        for row in self._cert_map_all():
            self._cert_map_delete(row['model'])
        self._cert_map_refresh()
