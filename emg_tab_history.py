"""
EMG Scanner — Tab 3: Lịch sử quét (mixin).
"""
import tkinter as tk
from tkinter import ttk
from emg_constants import COLORS, FONTS, PAGE_SIZE


class TabHistoryMixin:

    def _tab_history(self):
        frame = tk.Frame(self.nb, bg=COLORS['bg_dark'])
        self.nb.add(frame, text='🕐  Lịch sử quét')

        top_f = tk.Frame(frame, bg=COLORS['bg_mid'], pady=8)
        top_f.pack(fill='x')
        self._btn(top_f, "◀ Quản lý đơn",
                  lambda: self.nb.select(1), '#2d4060').pack(side='left', padx=8)
        self.lbl_hist_ctx = tk.Label(
            top_f, text="← Chọn từ Quản lý đơn để xem",
            font=FONTS['h3'], bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_hist_ctx.pack(side='left', padx=10)
        self.lbl_hist_count = tk.Label(top_f, text="", font=FONTS['body'],
                                        bg=COLORS['bg_mid'], fg=COLORS['text_muted'])
        self.lbl_hist_count.pack(side='right', padx=12)

        tf = tk.Frame(frame, bg=COLORS['bg_dark'])
        tf.pack(fill='both', expand=True)
        cols   = ('time', 'barcode', 'sn', 'case_no', 'status')
        hdrs   = {'time': '⏰ Thời gian', 'barcode': '📲 Barcode', 'sn': 'S/N',
                  'case_no': '🗂 DG Case', 'status': 'KQ'}
        widths = {'time': 160, 'barcode': 155, 'sn': 70, 'case_no': 140, 'status': 80}

        self.hist_tree = ttk.Treeview(tf, columns=cols, show='headings')
        for c in cols:
            self.hist_tree.heading(c, text=hdrs[c], anchor='center')
            self.hist_tree.column(c, width=widths.get(c, 100), anchor='center')
        self.hist_tree.column('time', anchor='w')
        self.hist_tree.heading('time', text=hdrs['time'], anchor='w')
        self.hist_tree.tag_configure('found',    foreground=COLORS['success'])
        self.hist_tree.tag_configure('notfound', foreground=COLORS['danger'])
        self.hist_tree.tag_configure('legacy',   foreground=COLORS['text_muted'])
        vsb = ttk.Scrollbar(tf, orient='vertical', command=self.hist_tree.yview)
        vsb.pack(side='right', fill='y')
        self.hist_tree.pack(fill='both', expand=True)
        self.hist_tree.configure(yscrollcommand=vsb.set)
        self.hist_tree.bind('<Double-Button-1>', self._hist_dbl_click)

        pg = tk.Frame(frame, bg=COLORS['bg_dark'], pady=4)
        pg.pack(fill='x')
        self._btn(pg, "◀ Trước", self._hist_prev, '#2d4060').pack(side='left', padx=8)
        self.lbl_hist_page = tk.Label(pg, text="Trang 1", font=FONTS['body'],
                                       bg=COLORS['bg_dark'], fg=COLORS['text_muted'])
        self.lbl_hist_page.pack(side='left', padx=6)
        self._btn(pg, "Tiếp ▶", self._hist_next, '#2d4060').pack(side='left', padx=4)
        tk.Label(pg, text="💡 Double-click → xem chất lượng tem cả lô",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(side='right', padx=12)

    # ── Logic ─────────────────────────────────────────────────────────────────
    def _hist_dbl_click(self, event=None):
        sel = self.hist_tree.selection()
        if not sel:
            return
        vals    = self.hist_tree.item(sel[0], 'values')
        case_no = vals[3] if len(vals) > 3 else ''
        if case_no:
            self.open_quality_tab(case_no)

    def _render_hist_page(self):
        for i in self.hist_tree.get_children():
            self.hist_tree.delete(i)
        rows        = self._hist_rows
        total       = len(rows)
        total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        self._hist_page = max(0, min(self._hist_page, total_pages - 1))
        start = self._hist_page * PAGE_SIZE
        page_rows = list(reversed(rows))[start:start + PAGE_SIZE]

        for r in page_rows:
            b  = r['barcode']
            sn = int(b[8:]) if len(b) >= 12 and b.isdigit() else 0
            if r.get('is_legacy'):
                tag = 'legacy'
            elif r['status'] == '✅':
                tag = 'found'
            else:
                tag = 'notfound'
            stype = r.get('scan_type', 'OUT')
            stype_label = {'IN': '📥', 'FIX': '🔧'}.get(stype, '📤')
            self.hist_tree.insert('', 'end',
                values=(r['time'], b, f"{sn:04d}", r['case_no'], f"{stype_label} {r['status']}"),
                tags=(tag,))

        self.lbl_hist_page.config(
            text=f"Trang {self._hist_page + 1}/{total_pages}")
        self.lbl_hist_count.config(
            text=(f"{total} bản ghi  |  "
                  f"✅ {sum(1 for r in rows if r['status'] == '✅')}  "
                  f"❌ {sum(1 for r in rows if r['status'] != '✅')}"))

    def _hist_prev(self):
        self._hist_page = max(0, self._hist_page - 1)
        self._render_hist_page()

    def _hist_next(self):
        total_pages = max(1, (len(self._hist_rows) + PAGE_SIZE - 1) // PAGE_SIZE)
        self._hist_page = min(total_pages - 1, self._hist_page + 1)
        self._render_hist_page()
