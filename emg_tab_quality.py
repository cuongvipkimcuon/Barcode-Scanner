"""
EMG Scanner — Tab 2: Chất lượng tem (mixin).
Performance fix: uses _db_scans_for_case() instead of _db_load_all().
"""
import tkinter as tk
from tkinter import ttk, messagebox
from emg_constants import COLORS, FONTS
from emg_helpers import parse_serial_range, compress_missing


class TabQualityMixin:

    def _tab_quality(self):
        frame = tk.Frame(self.nb, bg=COLORS['bg_dark'])
        self.nb.add(frame, text='🔬  Chất lượng tem')

        ibar = tk.Frame(frame, bg=COLORS['bg_mid'], pady=10)
        ibar.pack(fill='x')
        self._btn(ibar, "🔎 Tra cứu case…", self._open_quality_dialog,
                  '#1e5f8a').pack(side='left', padx=(14, 6))
        self._btn(ibar, "✖ Xoá",
                  lambda: (self.qual_case_var.set(''), self._clear_quality()),
                  '#555', 4).pack(side='left', padx=2)
        tk.Label(ibar, text="│", bg=COLORS['bg_mid'], fg=COLORS['text_muted']).pack(side='left', padx=6)
        self._qual_type_var = tk.StringVar(value='OUT')
        for val, label in [('OUT', '📤 Đầu ra'), ('IN', '📥 Đầu vào')]:
            tk.Radiobutton(ibar, text=label, variable=self._qual_type_var,
                           value=val, command=self._show_quality,
                           bg=COLORS['bg_mid'], fg=COLORS['text'],
                           selectcolor=COLORS['bg_light'],
                           activebackground=COLORS['bg_mid'],
                           font=FONTS['body'], relief='flat',
                           cursor='hand2').pack(side='left', padx=4)
        self.qual_case_var = tk.StringVar()
        self.lbl_qual_current = tk.Label(
            ibar, text="← Chọn từ Quản lý đơn hoặc Lịch sử",
            font=FONTS['h3'], bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_qual_current.pack(side='left', padx=14)

        icard = tk.Frame(frame, bg=COLORS['bg_mid'], pady=8, padx=14)
        icard.pack(fill='x')
        info_fields = [
            ('order_no', '📦 Order No.'), ('case_no', '🗂 DG Case'),
            ('customer', '👤 Khách hàng'), ('product', '🏷 Sản phẩm'),
            ('qty', '🔢 Qty'),            ('serial', '🔖 Serial Range'),
            ('supplier', '🏭 Nhà cung cấp'), ('ship_date', '🚢 Ship Date'),
        ]
        self._qual_info = {}
        g = tk.Frame(icard, bg=COLORS['bg_mid'])
        g.pack(fill='x')
        for i, (key, label) in enumerate(info_fields):
            r, co = divmod(i, 2)
            c = co * 2
            tk.Label(g, text=label, font=FONTS['h3'], bg=COLORS['bg_mid'],
                     fg=COLORS['text_muted'], anchor='w', width=18).grid(
                row=r, column=c, sticky='w', padx=(0, 6), pady=3)
            lbl = tk.Label(g, text="—", font=FONTS['body'], bg=COLORS['bg_light'],
                           fg=COLORS['text'], anchor='w', width=28, padx=8, pady=3,
                           relief='flat')
            lbl.grid(row=r, column=c + 1, sticky='ew', padx=(0, 18), pady=3)
            self._qual_info[key] = lbl

        sbar2 = tk.Frame(frame, bg=COLORS['bg_dark'], pady=4)
        sbar2.pack(fill='x', padx=8)
        self._q_lbl_ok   = self._stat_lbl(sbar2, "Mã đã quét",      "0")
        self._q_lbl_miss = self._stat_lbl(sbar2, "Còn thiếu",        "0")
        self._q_lbl_rate = self._stat_lbl(sbar2, "% hoàn thành",     "—")
        self._q_lbl_hard = self._stat_lbl(sbar2, "🔴 Khó (≥2 lần)", "0")
        self._q_lbl_hrate = self._stat_lbl(sbar2, "Tỉ lệ khó",       "—")
        self._q_lbl_fix  = self._stat_lbl(sbar2, "🔧 Tem in lại",    "0")
        self._q_lbl_fix_rate = self._stat_lbl(sbar2, "Tỉ lệ in lại", "—")
        self._q_lbl_conv = self._stat_lbl(sbar2, "🔁 Quy đổi",       "0 / —")
        self._q_lbl_err  = self._stat_lbl(sbar2, "🚨 Lỗi phát hiện", "0")
        self._q_lbl_err.master.bind('<Double-Button-1>',
                                     lambda e: self._open_errlog_for_case())

        paned = tk.PanedWindow(frame, orient='horizontal',
                               bg=COLORS['bg_dark'], sashwidth=6)
        paned.pack(fill='both', expand=True, padx=6, pady=(4, 6))

        # Left: scanned barcodes
        lf = tk.Frame(paned, bg=COLORS['bg_dark'])
        paned.add(lf, minsize=320)
        lh = tk.Frame(lf, bg=COLORS['bg_dark'])
        lh.pack(fill='x', padx=4, pady=(4, 2))
        tk.Label(lh, text="📲 Barcodes đã quét:", font=FONTS['h3'],
                 bg=COLORS['bg_dark'], fg=COLORS['accent']).pack(side='left')
        tk.Label(lh, text="  🟡 Vàng = khó quét (≥2 lần)", font=FONTS['body'],
                 bg=COLORS['bg_dark'], fg=COLORS['warning']).pack(side='left', padx=6)
        tk.Label(lh, text="  💡 Double-click → xem lịch sử mã đó", font=FONTS['body'],
                 bg=COLORS['bg_dark'], fg=COLORS['text_muted']).pack(side='left', padx=4)

        # Search button
        sf = tk.Frame(lf, bg=COLORS['bg_dark'])
        sf.pack(fill='x', padx=4, pady=(0, 2))
        self._qual_search_var = tk.StringVar()
        self._btn(sf, "🔍 Tìm barcode…", self._open_qual_search_dialog, '#1e5f8a', 6).pack(side='left', padx=2)
        self._btn(sf, "✖ Xoá lọc", lambda: (self._qual_search_var.set(''), self._qual_filter_tree()), '#555', 4).pack(side='left', padx=2)
        self.lbl_qual_search = tk.Label(sf, text="", font=FONTS['body'],
                                         bg=COLORS['bg_dark'], fg=COLORS['accent'])
        self.lbl_qual_search.pack(side='left', padx=8)

        dc = ('barcode', 'sn', 'count', 'last_time', 'status')
        dh = {'barcode': '📲 Barcode', 'sn': 'S/N', 'count': 'Số lần',
              'last_time': 'Lần cuối', 'status': 'KQ'}
        dw = {'barcode': 155, 'sn': 65, 'count': 80, 'last_time': 150, 'status': 65}
        dl = tk.Frame(lf, bg=COLORS['bg_dark'])
        dl.pack(fill='both', expand=True)
        self.qual_detail_tree = ttk.Treeview(dl, columns=dc, show='headings')
        for c in dc:
            self.qual_detail_tree.heading(c, text=dh[c], anchor='center')
            self.qual_detail_tree.column(c, width=dw.get(c, 80), anchor='center')
        self.qual_detail_tree.column('barcode', anchor='w')
        self.qual_detail_tree.heading('barcode', text=dh['barcode'], anchor='w')
        self.qual_detail_tree.tag_configure('ok',   foreground=COLORS['success'])
        self.qual_detail_tree.tag_configure('hard', foreground=COLORS['warning'],
                                             background='#1f1a00')
        self.qual_detail_tree.tag_configure('err',  foreground=COLORS['danger'])
        vsbl = ttk.Scrollbar(dl, orient='vertical', command=self.qual_detail_tree.yview)
        vsbl.pack(side='right', fill='y')
        self.qual_detail_tree.pack(fill='both', expand=True)
        self.qual_detail_tree.configure(yscrollcommand=vsbl.set)
        self.qual_detail_tree.bind('<Double-Button-1>', self._qual_barcode_dbl)

        # Right: missing
        rf = tk.Frame(paned, bg=COLORS['bg_dark'])
        paned.add(rf, minsize=220)
        rh = tk.Frame(rf, bg=COLORS['bg_dark'])
        rh.pack(fill='x', padx=4, pady=(4, 2))
        tk.Label(rh, text="⚠️ SN chưa quét", font=FONTS['h3'],
                 bg=COLORS['bg_dark'], fg=COLORS['danger']).pack(side='left')
        tk.Label(rh, text=" / ", font=FONTS['h3'],
                 bg=COLORS['bg_dark'], fg=COLORS['text_muted']).pack(side='left')
        tk.Label(rh, text="SN in lại", font=FONTS['h3'],
                 bg=COLORS['bg_dark'], fg=COLORS['success']).pack(side='left')
        self._btn(rh, "📋 Copy", self._copy_missing, '#243447').pack(side='right', padx=4)
        dr = tk.Frame(rf, bg=COLORS['bg_dark'])
        dr.pack(fill='both', expand=True)
        self.qual_miss_tree = ttk.Treeview(dr, columns=('range_str',), show='headings')
        self.qual_miss_tree.heading('range_str', text='Barcode / Dải thiếu / SN in lại')
        self.qual_miss_tree.column('range_str', width=220, anchor='w')
        self.qual_miss_tree.tag_configure('miss', foreground=COLORS['danger'])
        vsbr = ttk.Scrollbar(dr, orient='vertical', command=self.qual_miss_tree.yview)
        vsbr.pack(side='right', fill='y')
        self.qual_miss_tree.pack(fill='both', expand=True)
        self.qual_miss_tree.configure(yscrollcommand=vsbr.set)

    # ── Logic ─────────────────────────────────────────────────────────────────
    def _show_quality(self, event=None):
        ono = self.qual_case_var.get().strip()
        if not ono:
            return

        # Lấy TẤT CẢ entries cùng case_no (có thể có nhiều dòng khác range/tháng)
        entries = [d for d in self.data if d.get('case_no', '').strip() == ono]
        entry   = entries[0] if entries else None

        def _fd(v):
            if hasattr(v, 'strftime'):
                return v.strftime('%d/%m/%Y')
            return str(v) if v else '—'

        if entries:
            # Qty: cộng tất cả các dòng
            total_qty = sum(int(e.get('qty') or 0) for e in entries)
            # Serial: hiện tất cả ranges
            all_serials = '  |  '.join(
                e.get('serial', '') for e in entries if e.get('serial', ''))
            self._qual_info['order_no'].config(text=entry.get('order_no', '—'))
            self._qual_info['case_no'].config(text=entry.get('case_no', '—'))
            self._qual_info['customer'].config(text=entry.get('customer', '—'))
            self._qual_info['product'].config(text=(entry.get('product', '') or '—')[:60])
            self._qual_info['qty'].config(
                text=f"{total_qty}" + (f" ({len(entries)} dải)" if len(entries) > 1 else ""))
            self._qual_info['serial'].config(text=all_serials or '—')
            self._qual_info['supplier'].config(text=entry.get('supplier', '—'))
            self._qual_info['ship_date'].config(text=_fd(entry.get('ship_date')))
        else:
            for lbl in self._qual_info.values():
                lbl.config(text='— không tìm thấy —')

        # Targeted query — filter by scan_type
        scan_type = getattr(self, '_qual_type_var', None)
        scan_type = scan_type.get() if scan_type else 'OUT'
        case_scans = self._db_scans_for_case_type(ono, scan_type)
        mode_label = '📥 Đầu vào' if scan_type == 'IN' else '📤 Đầu ra'
        self.lbl_qual_current.config(text=f"🗂  {ono}  [{mode_label}]", fg=COLORS['accent'])

        scan_map = {}
        for r in case_scans:
            b = r['barcode']
            if b not in scan_map:
                scan_map[b] = {'count': 0, 'fix_count': 0, 'ok': False, 'times': [], 'fixed': False}
            if r.get('scan_type') == 'FIX':
                scan_map[b]['fixed'] = True
                scan_map[b]['fix_count'] += 1
            else:
                scan_map[b]['count'] += 1
            scan_map[b]['times'].append(r['time'])
            if r['status'] == '✅':
                scan_map[b]['ok'] = True

        self._qual_search_var.set('')
        self._qual_detail_cache = sorted(scan_map.items(),
                               key=lambda x: x[1]['times'][-1], reverse=True)
        for i in self.qual_detail_tree.get_children():
            self.qual_detail_tree.delete(i)
        for b, info in sorted(scan_map.items(),
                               key=lambda x: x[1]['times'][-1], reverse=True):
            sn = int(b[8:]) if len(b) >= 12 and b.isdigit() else 0
            cnt = info['count']
            cnt_str = f"{cnt}x ⚠️" if cnt >= 2 else "1x"
            last_t = info['times'][-1]
            status = '✅' if info['ok'] else '❌'
            if info.get('fixed'):
                tag = 'ok'
                fix_cnt = info.get('fix_count', 0)
                shown_cnt = fix_cnt if cnt == 0 else cnt
                cnt_str = f"{shown_cnt}x 🔧"
            else:
                tag = 'hard' if cnt >= 2 else ('ok' if info['ok'] else 'err')
            self.qual_detail_tree.insert('', 'end',
                values=(b, f"{sn:04d}", cnt_str, last_t, status), tags=(tag,))

        qty       = sum(int(e.get('qty') or 0) for e in entries) if entries else 0
        # FIX barcodes are excluded from quality totals.
        unique_ok = sum(1 for i in scan_map.values() if i['ok'] and not i.get('fixed'))
        hard      = sum(1 for i in scan_map.values() if i['count'] >= 2 and i['ok'] and not i.get('fixed'))
        fixed     = sum(1 for i in scan_map.values() if i.get('fixed'))
        effective_qty = max(0, qty - fixed)
        missing   = max(0, effective_qty - unique_ok)
        rate      = f"{unique_ok / effective_qty * 100:.0f}%" if effective_qty > 0 else "—"
        hrate     = f"{hard / unique_ok * 100:.0f}%" if unique_ok > 0 else "—"
        frate     = f"{fixed / unique_ok * 100:.0f}%" if unique_ok > 0 else "—"
        self._q_lbl_ok.config(text=str(unique_ok))
        self._q_lbl_miss.config(text=str(missing))
        self._q_lbl_rate.config(text=rate)
        self._q_lbl_hard.config(text=str(hard),
            fg=COLORS['warning'] if hard > 0 else COLORS['accent'])
        self._q_lbl_hrate.config(text=hrate,
            fg=COLORS['warning'] if hard > 0 else COLORS['accent'])
        self._q_lbl_fix.config(text=str(fixed),
            fg=COLORS['success'] if fixed > 0 else COLORS['accent'])
        self._q_lbl_fix_rate.config(text=frate,
            fg=COLORS['success'] if fixed > 0 else COLORS['accent'])
        converted_count = sum(1 for r in case_scans if int(r.get('is_converted') or 0) == 1)
        total_scans = len(case_scans)
        conv_rate = f"{converted_count / total_scans * 100:.0f}%" if total_scans > 0 else "—"
        self._q_lbl_conv.config(
            text=f"{converted_count} / {conv_rate}",
            fg=COLORS['warning'] if converted_count > 0 else COLORS['accent'])

        DANGER_TYPES = ('TEM_TRÙNG', 'TEM_LẪN_LÔ', 'TEM_KHÔNG_HỢP_LỆ')
        err_rows  = self._err_load()
        err_count = sum(1 for r in err_rows
                        if r['case_no'] == ono and r['error_type'] in DANGER_TYPES
                        and not r['confirmed'])
        self._q_lbl_err.config(
            text=str(err_count),
            fg=COLORS['danger'] if err_count > 0 else COLORS['accent'])

        for i in self.qual_miss_tree.get_children():
            self.qual_miss_tree.delete(i)
        if entries:
            # Gom tất cả scanned SNs từ OUT/IN (không tính FIX)
            all_scanned = {
                int(b[8:]) for b, info in scan_map.items()
                if info['ok'] and not info.get('fixed') and len(b) >= 12 and b.isdigit()
            }
            fixed_barcodes = sorted(
                [b for b, info in scan_map.items() if info.get('fixed') and len(b) >= 12 and b.isdigit()]
            )
            for e in entries:
                p = parse_serial_range(e.get('serial', ''))
                if not p:
                    continue
                prefix, from_s, to_s = p
                scanned_sns = {
                    sn for sn in all_scanned if from_s <= sn <= to_s
                }
                missing_sns = [sn for sn in range(from_s, to_s + 1)
                               if sn not in scanned_sns]
                if missing_sns:
                    self.qual_miss_tree.insert('', 'end',
                        values=(f"❗ Thiếu ({prefix}{from_s:04d}-{to_s:04d})",), tags=('miss',))
                    for rng in compress_missing(missing_sns, prefix):
                        self.qual_miss_tree.insert('', 'end', values=(f"  • {rng}",), tags=('miss',))
                fixed_in_range = [b for b in fixed_barcodes if b[:8] == prefix and from_s <= int(b[8:]) <= to_s]
                if fixed_in_range:
                    self.qual_miss_tree.insert('', 'end',
                        values=(f"🔧 In lại ({prefix}{from_s:04d}-{to_s:04d})",), tags=('ok',))
                    for b in fixed_in_range:
                        self.qual_miss_tree.insert('', 'end', values=(f"  • {b}",), tags=('ok',))

    def _open_qual_search_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("🔍 Tìm barcode")
        dlg.resizable(False, False)
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("320x140")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 320) // 2
        y = self.winfo_y() + (self.winfo_height() - 140) // 2
        dlg.geometry(f"320x140+{x}+{y}")

        tk.Label(dlg, text="Nhập barcode hoặc S/N cần tìm:", font=FONTS['body'],
                 bg=COLORS['bg_mid'], fg=COLORS['text']).pack(anchor='w', padx=16, pady=(16, 4))
        kw_var = tk.StringVar(value=self._qual_search_var.get())
        e = tk.Entry(dlg, textvariable=kw_var, font=FONTS['mono'], width=24,
                     bg='#0d1b2a', fg=COLORS['accent'],
                     insertbackground=COLORS['accent'], relief='flat', bd=6)
        e.pack(padx=16, fill='x')
        e.focus_set()
        e.select_range(0, tk.END)

        def apply(ev=None):
            self._qual_search_var.set(kw_var.get().strip())
            self._qual_filter_tree()
            dlg.destroy()

        e.bind('<Return>',   apply)
        e.bind('<KP_Enter>', apply)
        btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        btn_row.pack(pady=10)
        self._btn(btn_row, "🔍 Tìm", apply, COLORS['accent']).pack(side='left', padx=6)
        self._btn(btn_row, "Huỷ",    dlg.destroy, '#555').pack(side='left', padx=6)

    def _qual_filter_tree(self):
        kw = self._qual_search_var.get().strip().lower()
        self.lbl_qual_search.config(text=f"🔍 '{self._qual_search_var.get()}'" if kw else "")
        kw = self._qual_search_var.get().strip().lower()
        for i in self.qual_detail_tree.get_children():
            self.qual_detail_tree.delete(i)
        rows = getattr(self, '_qual_detail_cache', [])
        for b, info in rows:
            if kw and kw not in b.lower():
                continue
            sn = int(b[8:]) if len(b) >= 12 and b.isdigit() else 0
            cnt = info['count']
            cnt_str = f"{cnt}x ⚠️" if cnt >= 2 else "1x"
            last_t = info['times'][-1]
            status = '✅' if info['ok'] else '❌'
            if info.get('fixed'):
                tag = 'ok'
                fix_cnt = info.get('fix_count', 0)
                shown_cnt = fix_cnt if cnt == 0 else cnt
                cnt_str = f"{shown_cnt}x 🔧"
            else:
                tag = 'hard' if cnt >= 2 else ('ok' if info['ok'] else 'err')
            self.qual_detail_tree.insert('', 'end',
                values=(b, f"{sn:04d}", cnt_str, last_t, status), tags=(tag,))

    def _clear_quality(self):
        self.lbl_qual_current.config(
            text="← Chọn từ Quản lý đơn hoặc Lịch sử", fg=COLORS['text_muted'])
        for lbl in self._qual_info.values():
            lbl.config(text='—')
        for i in self.qual_detail_tree.get_children():
            self.qual_detail_tree.delete(i)
        for i in self.qual_miss_tree.get_children():
            self.qual_miss_tree.delete(i)
        for lbl in [self._q_lbl_ok, self._q_lbl_miss, self._q_lbl_rate,
                    self._q_lbl_hard, self._q_lbl_hrate,
                    self._q_lbl_fix, self._q_lbl_fix_rate, self._q_lbl_conv, self._q_lbl_err]:
            lbl.config(text='0' if lbl in [self._q_lbl_ok, self._q_lbl_miss,
                                            self._q_lbl_hard, self._q_lbl_fix,
                                            self._q_lbl_err] else ('0 / —' if lbl is self._q_lbl_conv else '—'),
                       fg=COLORS['accent'])

    def _qual_barcode_dbl(self, event=None):
        sel = self.qual_detail_tree.selection()
        if not sel:
            return
        barcode = self.qual_detail_tree.item(sel[0], 'values')[0]
        self._open_history_barcode(barcode)

    def _open_history_barcode(self, barcode):
        """Load history tab for a specific barcode using targeted DB query."""
        rows = self._db_scans_for_barcode(barcode)
        self._hist_rows = rows
        self._hist_ctx  = ('barcode', barcode)
        self._hist_page = 0
        self.lbl_hist_ctx.config(
            text=f"📲 Barcode: {barcode}  ({len(rows)} lần quét)",
            fg=COLORS['accent'])
        self._render_hist_page()
        self.nb.select(3)

    def _copy_missing(self):
        items = self.qual_miss_tree.get_children()
        if not items:
            messagebox.showinfo("Thông báo", "Không có mã thiếu!")
            return
        text = '\n'.join(self.qual_miss_tree.item(i, 'values')[0] for i in items)
        self.clipboard_clear()
        self.clipboard_append(text)
        messagebox.showinfo("Đã copy", f"Đã copy {len(items)} dòng vào clipboard.")

    def open_quality_tab(self, case_no):
        self.qual_case_var.set(case_no)
        self.lbl_qual_current.config(text=f"🗂  {case_no}", fg=COLORS['accent'])
        self.nb.select(2)
        self._show_quality()

    def _open_quality_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("🔎 Tra cứu chất lượng tem")
        dlg.resizable(False, False)
        dlg.configure(bg=COLORS['bg_mid'])
        dlg.geometry("360x160")
        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  - 360) // 2
        y = self.winfo_y() + (self.winfo_height() - 160) // 2
        dlg.geometry(f"360x160+{x}+{y}")

        tk.Label(dlg, text="🗂 DG Case No.:", font=FONTS['h3'],
                 bg=COLORS['bg_mid'], fg=COLORS['text']).pack(anchor='w', padx=20, pady=(20, 6))
        case_var = tk.StringVar(value=self.qual_case_var.get())
        case_e = tk.Entry(dlg, textvariable=case_var, font=FONTS['mono'],
                          width=24, bg='#0d1b2a', fg=COLORS['accent'],
                          insertbackground=COLORS['accent'], relief='flat', bd=6)
        case_e.pack(padx=20, fill='x')

        def apply(e=None):
            v = case_var.get().strip()
            if not v:
                return
            dlg.destroy()
            self.open_quality_tab(v)

        case_e.bind('<Return>', apply)
        case_e.bind('<KP_Enter>', apply)
        btn_row = tk.Frame(dlg, bg=COLORS['bg_mid'])
        btn_row.pack(pady=14)
        self._btn(btn_row, "✔ Xem", apply, COLORS['success']).pack(side='left', padx=6)
        self._btn(btn_row, "Huỷ",   dlg.destroy, '#555').pack(side='left', padx=6)
        case_e.focus_set()
