"""
EMG Scanner — Tab 0: Kết quả quét (mixin).
"""
import tkinter as tk
from tkinter import ttk
from emg_constants import COLORS, FONTS


class TabResultMixin:

    def _tab_result(self):
        frame = tk.Frame(self.nb, bg=COLORS['bg_dark'])
        self.nb.add(frame, text='📋  Kết quả quét')

        left = tk.Frame(frame, bg=COLORS['bg_mid'], padx=24, pady=20)
        left.pack(side='left', fill='both', expand=True, padx=8, pady=8)

        self.lbl_result_title = tk.Label(
            left, text="─── Chưa có kết quả ───",
            font=FONTS['h1'], bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_result_title.pack(pady=(0, 16))

        fields = [
            ("📅 Ngày đặt", 'date'),     ("📦 Order No.", 'order_no'),
            ("🗂 DG Case",  'case_no'),   ("👤 Khách hàng", 'customer'),
            ("🏷 Sản phẩm", 'product'),   ("🔢 Số lượng",   'qty'),
            ("🔧 Prod No.", 'prod_no'),   ("🎨 Màu sắc",    'color'),
            ("🏭 Nhà cung cấp", 'supplier'), ("🚢 Ship date", 'ship_date'),
            ("🔖 Dải serial",   'serial'), ("📆 Năm/Tháng", 'year_month'),
        ]
        self._result_labels = {}
        grid = tk.Frame(left, bg=COLORS['bg_mid'])
        grid.pack(fill='x')
        for i, (label, key) in enumerate(fields):
            row, col_off = divmod(i, 2)
            col = col_off * 2
            tk.Label(grid, text=label, font=FONTS['h3'], bg=COLORS['bg_mid'],
                     fg=COLORS['text_muted'], anchor='w', width=20).grid(
                row=row, column=col, sticky='w', padx=(0, 6), pady=4)
            lbl = tk.Label(grid, text="—", font=FONTS['body'],
                           bg=COLORS['bg_light'], fg=COLORS['text'],
                           anchor='w', width=32, padx=8, pady=3, relief='flat')
            lbl.grid(row=row, column=col + 1, sticky='ew', padx=(0, 20), pady=3)
            self._result_labels[key] = lbl

        # Cert/label extra data section
        cert_sep = tk.Frame(left, bg=COLORS['bg_dark'], height=1)
        cert_sep.pack(fill='x', pady=(12, 0))
        cert_hdr = tk.Frame(left, bg=COLORS['bg_mid'])
        cert_hdr.pack(fill='x', pady=(4, 2))
        tk.Label(cert_hdr, text="📄 Thông số kỹ thuật", font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['accent']).pack(side='left')
        self.lbl_cert_source = tk.Label(cert_hdr, text="(chưa load file data)",
                 font=FONTS['body'], bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_cert_source.pack(side='left', padx=10)

        cert_fields = [
            ('Standard',         '📐 Standard'),
            ('CE-mark',          '🏷 CE-mark'),
            ('Safety factor',    '🔒 Safety factor'),
            ('WLL',              '⚖️ WLL'),
            ('Min. Breaking Load','💥 Min. Breaking Load'),
            ('Weight of bag',    '🎒 Weight of bag'),
            ('Webbing Material', '🧵 Webbing Material'),
            ('Sling length',     '📏 Sling length'),
            ('Test standard',    '🧪 Test standard'),
            ('Safety factor2',   '🔒 Safety factor 2'),
            ('Test cert. No.',   '📋 Test cert. No.'),
            ('Test cert. Date',  '📅 Test cert. Date'),
            ('Test house',       '🏢 Test house'),
            ('FIBC Class',       '🏭 FIBC Class'),
        ]
        self._cert_labels = {}
        cert_grid = tk.Frame(left, bg=COLORS['bg_mid'])
        cert_grid.pack(fill='x')
        for i, (key, label) in enumerate(cert_fields):
            r, co = divmod(i, 2)
            c = co * 2
            tk.Label(cert_grid, text=label, font=FONTS['h3'], bg=COLORS['bg_mid'],
                     fg=COLORS['text_muted'], anchor='w', width=20).grid(
                row=r, column=c, sticky='w', padx=(0, 6), pady=3)
            lbl = tk.Label(cert_grid, text="—", font=FONTS['body'],
                           bg=COLORS['bg_light'], fg=COLORS['text'],
                           anchor='w', width=32, padx=8, pady=3, relief='flat')
            lbl.grid(row=r, column=c+1, sticky='ew', padx=(0, 20), pady=3)
            self._cert_labels[key] = lbl

        right = tk.Frame(frame, bg=COLORS['bg_mid'], padx=12, pady=12, width=300)
        right.pack(side='right', fill='y', padx=(0, 8), pady=8)
        right.pack_propagate(False)
        tk.Label(right, text="Quét gần đây", font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['accent']).pack(anchor='w', pady=(0, 6))
        self.mini_tree = ttk.Treeview(
            right, columns=('time', 'barcode', 'status'), show='headings', height=20)
        for c, w, h in [('time', 75, 'Giờ'), ('barcode', 125, 'Barcode'), ('status', 70, 'KQ')]:
            self.mini_tree.heading(c, text=h)
            self.mini_tree.column(c, width=w, anchor='center')
        self.mini_tree.pack(fill='both', expand=True)

    # ── Display helpers ───────────────────────────────────────────────────────
    def _display_result(self, e, barcode, alert_level='success'):
        b = barcode
        title_color = {
            'success': COLORS['success'],
            'warning': COLORS['warning'],
            'danger':  COLORS['danger'],
        }.get(alert_level, COLORS['success'])
        self.lbl_result_title.config(
            text=f"🔖 {b}  [S/N: {int(b[8:]):04d}]", fg=title_color)

        def _fd(v):
            if hasattr(v, 'strftime'):
                return v.strftime('%d/%m/%Y')
            return str(v) if v else '—'

        updates = {
            'date':      _fd(e.get('date')),
            'order_no':  e.get('order_no', '—') or '—',
            'case_no':   e.get('case_no',  '—') or '—',
            'customer':  e.get('customer', '—') or '—',
            'product':   (e.get('product', '') or '—')[:70],
            'qty':       str(e.get('qty') or '—'),
            'prod_no':   e.get('prod_no',  '—') or '—',
            'color':     f"{e.get('color','—')} | {e.get('logo','—')}",
            'supplier':  e.get('supplier', '—') or '—',
            'ship_date': _fd(e.get('ship_date')),
            'serial':    e.get('serial',   '—') or '—',
            'year_month': str(e.get('year_month') or '—'),
        }
        for k, v in updates.items():
            if k in self._result_labels:
                self._result_labels[k].config(text=v)
        self._display_cert(e)
        self.nb.select(0)

    def _clear_result_labels(self):
        self.lbl_result_title.config(text="❌ Không tìm thấy", fg=COLORS['danger'])
        for lbl in self._result_labels.values():
            lbl.config(text='—')
        for lbl in self._cert_labels.values():
            lbl.config(text='—')

    def _display_cert(self, e):
        """Resolve cert entry via _resolve_cert and populate fields."""
        prod_no = str(e.get('prod_no', '') or '').strip()
        case_no = str(e.get('case_no', '') or '').strip()
        entry, version, ambiguous = self._resolve_cert(prod_no, case_no)

        if ambiguous and getattr(self, '_scan_type', 'OUT') == 'IN':
            def on_select(ent, ver):
                for key, lbl in self._cert_labels.items():
                    v = ent.get(key, '')
                    lbl.config(text=str(v) if v not in (None, '') else '—')
                if hasattr(self, 'lbl_cert_source'):
                    self.lbl_cert_source.config(
                        text=f"📌 {case_no} → {ver or 'Standard'}", fg=COLORS['warning'])
            self._show_cert_version_dialog(prod_no, case_no, on_select)
            for lbl in self._cert_labels.values():
                lbl.config(text='⚠️ Chọn version…')
            return

        if not entry:
            for lbl in self._cert_labels.values():
                lbl.config(text='—')
            if hasattr(self, 'lbl_cert_source') and ambiguous:
                self.lbl_cert_source.config(
                    text=f"⚠️ {case_no}: nhiều version — vào Đầu vào để chọn",
                    fg=COLORS['warning'])
            return

        for key, lbl in self._cert_labels.items():
            v = entry.get(key, '')
            lbl.config(text=str(v) if v not in (None, '') else '—')
        if hasattr(self, 'lbl_cert_source'):
            self.lbl_cert_source.config(
                text=f"📌 {case_no} → {version or 'Standard'}", fg=COLORS['accent'])

    def _update_mini_history(self):
        for i in self.mini_tree.get_children():
            self.mini_tree.delete(i)
        for h in self.scan_history[:20]:
            al = h.get('alert_level', 'success' if h['status'] == '✅' else 'danger')
            self.mini_tree.insert('', 'end',
                values=(h['time'][-8:] if len(h['time']) > 8 else h['time'],
                        h['barcode'], h['status']),
                tags=(al,))
        self.mini_tree.tag_configure('success', foreground=COLORS['success'])
        self.mini_tree.tag_configure('warning', foreground=COLORS['warning'])
        self.mini_tree.tag_configure('danger',  foreground=COLORS['danger'])

    def _flash(self, widget, color):
        widget.config(bg=color)
        self.after(300, lambda: widget.config(bg=COLORS['bg_light']))
