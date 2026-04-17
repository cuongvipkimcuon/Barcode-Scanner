"""
EMG Scanner — Tab 5: Hệ thống (mixin).
Password-protected settings: thresholds, system password, alert sounds.
Sound paths are persisted in config and remembered until changed.
"""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os

from emg_constants import COLORS, FONTS, DEFAULT_SYSTEM_PASSWORD

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False


def _play_wav_async(path):
    """Play a WAV file in a background thread (non-blocking)."""
    if not HAS_WINSOUND:
        return
    try:
        winsound.PlaySound(
            path,
            winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        pass


def _beep_async(freq, duration_ms):
    """Simple system beep in a background thread."""
    if not HAS_WINSOUND:
        return
    def _do():
        try:
            winsound.Beep(freq, duration_ms)
        except Exception:
            pass
    threading.Thread(target=_do, daemon=True).start()


class TabSystemMixin:

    # ── Public: play alert (called from _search) ──────────────────────────────
    def _play_alert(self, level: str):
        """
        level: 'success', 'warning' or 'danger'
        Plays configured sound file or falls back to system beep.
        """
        if not self.cfg.get('sound_enabled', True):
            return
        path = self.cfg.get(f'sound_{level}_path', '')
        if path and os.path.isfile(path):
            threading.Thread(target=_play_wav_async, args=(path,), daemon=True).start()
        else:
            freq = {'success': 600, 'warning': 750, 'danger': 1000}.get(level, 750)
            dur  = {'success': 150, 'warning': 400, 'danger': 400}.get(level, 400)
            _beep_async(freq, dur)

    # ── Tab builder ───────────────────────────────────────────────────────────
    def _tab_system(self):
        frame = tk.Frame(self.nb, bg=COLORS['bg_dark'])
        self.nb.add(frame, text='⚙️  Hệ thống')
        self._sys_frame        = frame
        self._sys_unlocked     = False
        self._sys_content_frame = None
        self._build_sys_lock_screen()

    def _build_sys_lock_screen(self):
        """Show password entry. Cleared and rebuilt every time tab is locked."""
        # Remove any existing content
        for w in self._sys_frame.winfo_children():
            w.destroy()
        self._sys_unlocked = False

        lock_f = tk.Frame(self._sys_frame, bg=COLORS['bg_dark'])
        lock_f.place(relx=0.5, rely=0.35, anchor='center')

        tk.Label(lock_f, text="🔒  Khu vực hệ thống",
                 font=FONTS['h1'], bg=COLORS['bg_dark'],
                 fg=COLORS['accent']).pack(pady=(0, 8))
        tk.Label(lock_f, text="Nhập mật khẩu để truy cập cài đặt:",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(pady=(0, 12))

        pw_var = tk.StringVar()
        pw_e = tk.Entry(lock_f, textvariable=pw_var, show='●',
                        font=FONTS['big'], width=16,
                        bg='#0d1b2a', fg=COLORS['accent'],
                        insertbackground=COLORS['accent'],
                        relief='flat', bd=8)
        pw_e.pack(pady=(0, 10))
        pw_e.focus_set()

        err_lbl = tk.Label(lock_f, text="", font=FONTS['body'],
                           bg=COLORS['bg_dark'], fg=COLORS['danger'])
        err_lbl.pack()

        def try_unlock(e=None):
            if pw_var.get() == self.cfg.get('system_password', DEFAULT_SYSTEM_PASSWORD):
                self._sys_unlocked = True
                self._build_sys_settings()
            else:
                pw_var.set('')
                err_lbl.config(text="❌ Mật khẩu không đúng")
                self._sys_frame.after(1200, lambda: err_lbl.config(text=""))

        pw_e.bind('<Return>', try_unlock)
        pw_e.bind('<KP_Enter>', try_unlock)
        self._btn(lock_f, "🔓 Mở khoá", try_unlock, COLORS['accent']).pack(pady=8)

    def _build_sys_settings(self):
        """Build the settings panel after successful authentication."""
        for w in self._sys_frame.winfo_children():
            w.destroy()

        canvas = tk.Canvas(self._sys_frame, bg=COLORS['bg_dark'],
                           highlightthickness=0)
        vsb = ttk.Scrollbar(self._sys_frame, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)

        content = tk.Frame(canvas, bg=COLORS['bg_dark'])
        win_id  = canvas.create_window((0, 0), window=content, anchor='nw')

        def _on_resize(e):
            canvas.itemconfig(win_id, width=e.width)
        canvas.bind('<Configure>', _on_resize)

        def _on_frame_configure(e):
            canvas.configure(scrollregion=canvas.bbox('all'))
        content.bind('<Configure>', _on_frame_configure)

        # ── Header ────────────────────────────────────────────────────────────
        hdr = tk.Frame(content, bg=COLORS['bg_mid'], pady=12)
        hdr.pack(fill='x', padx=0, pady=(0, 8))
        tk.Label(hdr, text="⚙️  Cài đặt hệ thống",
                 font=FONTS['h1'], bg=COLORS['bg_mid'],
                 fg=COLORS['accent']).pack(side='left', padx=20)
        self._btn(hdr, "🔒 Khoá lại",
                  self._build_sys_lock_screen, '#555').pack(side='right', padx=16)

        pad = dict(padx=24, pady=6, fill='x')

        # ── Section: Ngưỡng báo lỗi ──────────────────────────────────────────
        self._sys_section(content, "🔢  Ngưỡng phát hiện lỗi")

        row1 = tk.Frame(content, bg=COLORS['bg_dark'])
        row1.pack(**pad)
        tk.Label(row1, text="⏱ Thời gian phát hiện tem trùng (giây):",
                 font=FONTS['h3'], bg=COLORS['bg_dark'],
                 fg=COLORS['text'], anchor='w', width=44).pack(side='left')
        self._sys_dup_var = tk.IntVar(
            value=self.cfg.get('duplicate_gap_secs', 120))
        tk.Spinbox(row1, from_=10, to=3600, textvariable=self._sys_dup_var,
                   width=8, font=FONTS['body'],
                   bg='#0d1b2a', fg=COLORS['accent'],
                   buttonbackground=COLORS['bg_light'],
                   relief='flat').pack(side='left', padx=8)
        tk.Label(row1, text="(mặc định: 120s = 2 phút)",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(side='left')

        row2 = tk.Frame(content, bg=COLORS['bg_dark'])
        row2.pack(**pad)
        tk.Label(row2, text="🔄 Số lần quét lô khác liên tiếp để công nhận đổi lô:",
                 font=FONTS['h3'], bg=COLORS['bg_dark'],
                 fg=COLORS['text'], anchor='w', width=44).pack(side='left')
        self._sys_foreign_var = tk.IntVar(
            value=self.cfg.get('consecutive_foreign_threshold', 3))
        tk.Spinbox(row2, from_=1, to=20, textvariable=self._sys_foreign_var,
                   width=8, font=FONTS['body'],
                   bg='#0d1b2a', fg=COLORS['accent'],
                   buttonbackground=COLORS['bg_light'],
                   relief='flat').pack(side='left', padx=8)
        tk.Label(row2, text="(mặc định: 3 lần)",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(side='left')

        # ── Section: Mật khẩu hệ thống ───────────────────────────────────────
        self._sys_section(content, "🔑  Mật khẩu hệ thống")

        pw_frame = tk.Frame(content, bg=COLORS['bg_dark'])
        pw_frame.pack(**pad)

        tk.Label(pw_frame, text="Mật khẩu mới:", font=FONTS['h3'],
                 bg=COLORS['bg_dark'], fg=COLORS['text'], width=18,
                 anchor='w').grid(row=0, column=0, sticky='w', pady=4)
        self._sys_pw1_var = tk.StringVar()
        tk.Entry(pw_frame, textvariable=self._sys_pw1_var, show='●',
                 font=FONTS['mono'], width=24,
                 bg='#0d1b2a', fg=COLORS['accent'],
                 insertbackground=COLORS['accent'],
                 relief='flat', bd=6).grid(row=0, column=1, sticky='w', padx=8)

        tk.Label(pw_frame, text="Xác nhận lại:", font=FONTS['h3'],
                 bg=COLORS['bg_dark'], fg=COLORS['text'], width=18,
                 anchor='w').grid(row=1, column=0, sticky='w', pady=4)
        self._sys_pw2_var = tk.StringVar()
        tk.Entry(pw_frame, textvariable=self._sys_pw2_var, show='●',
                 font=FONTS['mono'], width=24,
                 bg='#0d1b2a', fg=COLORS['accent'],
                 insertbackground=COLORS['accent'],
                 relief='flat', bd=6).grid(row=1, column=1, sticky='w', padx=8)
        pw_frame.columnconfigure(1, weight=1)

        self._sys_pw_status = tk.Label(pw_frame, text="", font=FONTS['body'],
                                        bg=COLORS['bg_dark'], fg=COLORS['warning'])
        self._sys_pw_status.grid(row=2, column=0, columnspan=3, sticky='w', pady=2)

        # ── Section: Âm thanh cảnh báo ────────────────────────────────────────
        self._sys_section(content, "🔔  Âm thanh cảnh báo")

        sound_note = tk.Frame(content, bg=COLORS['bg_dark'])
        sound_note.pack(fill='x', padx=24, pady=(0, 4))
        tk.Label(sound_note,
                 text="  Hỗ trợ file WAV. Đường dẫn được nhớ tự động cho đến khi thay đổi.",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted']).pack(side='left')

        self._sys_sound_enabled = tk.BooleanVar(
            value=self.cfg.get('sound_enabled', True))
        tk.Checkbutton(content, text="Bật âm thanh cảnh báo",
                       variable=self._sys_sound_enabled,
                       bg=COLORS['bg_dark'], fg=COLORS['text'],
                       selectcolor=COLORS['bg_mid'],
                       activebackground=COLORS['bg_dark'],
                       font=FONTS['h3']).pack(anchor='w', padx=24, pady=(0, 8))

        self._sys_warn_path  = tk.StringVar(
            value=self.cfg.get('sound_warning_path', ''))
        self._sys_danger_path = tk.StringVar(
            value=self.cfg.get('sound_danger_path', ''))

        self._sys_success_path = tk.StringVar(
            value=self.cfg.get('sound_success_path', ''))
        self._sound_row(content, "✅  Âm thanh xanh (success):",
                        self._sys_success_path, 'success')
        self._sound_row(content, "⚠️  Âm thanh warning:",
                        self._sys_warn_path,  'warning')
        self._sound_row(content, "🚨  Âm thanh đỏ (danger):",
                        self._sys_danger_path, 'danger')

        # ── Section: Chuyển scan OUT → IN ────────────────────────────────────
        self._sys_section(content, "🔧  Chuyển scan OUT → IN")

        note_f = tk.Frame(content, bg=COLORS['bg_dark'])
        note_f.pack(fill='x', padx=24, pady=(0,6))
        tk.Label(note_f,
                 text="Dùng khi quên chỉnh chế độ Đầu vào trước khi quét. Chỉ chuyển 1 chiều OUT→IN, có ghi log xác nhận.",
                 font=FONTS['body'], bg=COLORS['bg_dark'],
                 fg=COLORS['text_muted'], wraplength=600, justify='left').pack(anchor='w')

        transfer_row = tk.Frame(content, bg=COLORS['bg_dark'])
        transfer_row.pack(fill='x', padx=24, pady=(0,8))
        tk.Label(transfer_row, text="🗂 DG Case No.:", font=FONTS['h3'],
                 bg=COLORS['bg_dark'], fg=COLORS['text'],
                 width=16, anchor='w').pack(side='left')
        self._sys_transfer_case = tk.StringVar()
        tk.Entry(transfer_row, textvariable=self._sys_transfer_case,
                 font=FONTS['mono'], width=20,
                 bg='#0d1b2a', fg=COLORS['accent'],
                 insertbackground=COLORS['accent'],
                 relief='flat', bd=6).pack(side='left', padx=8)
        self._btn(transfer_row, "🔄 Chuyển OUT→IN",
                  self._sys_transfer_to_in, '#1a3a4a').pack(side='left', padx=4)
        self._lbl_transfer_status = tk.Label(transfer_row, text="",
                 font=FONTS['body'], bg=COLORS['bg_dark'], fg=COLORS['text_muted'])
        self._lbl_transfer_status.pack(side='left', padx=8)

        # ── Save button ───────────────────────────────────────────────────────
        sep = tk.Frame(content, bg=COLORS['bg_light'], height=1)
        sep.pack(fill='x', padx=24, pady=16)

        btn_row = tk.Frame(content, bg=COLORS['bg_dark'])
        btn_row.pack(pady=(0, 24))
        self._btn(btn_row, "💾  Lưu tất cả cài đặt",
                  self._sys_save, COLORS['success']).pack(side='left', padx=8)
        self._btn(btn_row, "↺  Đặt lại mặc định",
                  self._sys_reset_defaults, '#555').pack(side='left', padx=4)

    # ── Transfer OUT→IN ───────────────────────────────────────────────────────
    def _sys_transfer_to_in(self):
        if hasattr(self, '_can_write_db') and not self._can_write_db():
            return
        case_no = self._sys_transfer_case.get().strip()
        if not case_no:
            self._lbl_transfer_status.config(
                text="❌ Nhập DG Case No. trước", fg=COLORS['danger'])
            return

        # Count how many OUT records exist for this case
        cur = self._conn.execute(
            'SELECT COUNT(*) FROM scans WHERE case_no=? AND scan_type=?',
            (case_no, 'OUT'))
        count = cur.fetchone()[0]

        if count == 0:
            self._lbl_transfer_status.config(
                text=f"⚠️ Không có bản ghi OUT nào cho {case_no}",
                fg=COLORS['warning'])
            return

        # Confirm dialog
        from tkinter import messagebox
        if not messagebox.askyesno(
            "Xác nhận chuyển",
            f"Chuyển {count} bản ghi của {case_no} từ OUT → IN?\n\n"
            f"Hành động này sẽ được ghi log. Không thể hoàn tác."):
            return

        # Execute transfer
        self._conn.execute(
            'UPDATE scans SET scan_type=? WHERE case_no=? AND scan_type=?',
            ('IN', case_no, 'OUT'))

        # Log correction in scan_errors
        self._err_save(
            'CHỈNH_SỬA_DATA', '', case_no,
            f"Chuyển {count} bản ghi từ OUT→IN cho case {case_no}. "
            f"Lý do: quét không đúng chế độ Đầu vào.")

        self._conn.commit()

        # Auto-assign cert version nếu chưa có (IN mode logic)
        if hasattr(self, 'cert_data') and self.cert_data:
            # Find model from self.data
            model = ''
            for entry in getattr(self, 'data', []):
                if str(entry.get('case_no', '') or '').strip() == case_no:
                    from emg_helpers import parse_serial_range
                    prod_no = str(entry.get('prod_no', '') or '').strip()
                    model   = self._parse_model_from_prodno(prod_no)
                    break
            if model:
                existing = self._cert_map_get(case_no)
                versions = self.cert_data.get(model, {})
                if existing is None and len(versions) == 1:
                    ver   = list(versions.keys())[0]
                    entry = versions[ver]
                    self._cert_map_set(case_no, model, ver, entry)
                    if hasattr(self, '_cert_map_tree'):
                        self._cert_map_refresh()

        # Refresh UI
        self._refresh_errlog()
        self._refresh_mgmt()
        self._sys_transfer_case.set('')
        self._lbl_transfer_status.config(
            text=f"✅ Đã chuyển {count} bản ghi của {case_no} → IN",
            fg=COLORS['success'])

    # ── Widget helpers ─────────────────────────────────────────────────────────
    def _sys_section(self, parent, title):
        f = tk.Frame(parent, bg=COLORS['bg_mid'], pady=6)
        f.pack(fill='x', pady=(12, 4))
        tk.Label(f, text=title, font=FONTS['h2'],
                 bg=COLORS['bg_mid'], fg=COLORS['accent']).pack(side='left', padx=16)

    def _sound_row(self, parent, label, path_var, level):
        row = tk.Frame(parent, bg=COLORS['bg_dark'])
        row.pack(fill='x', padx=24, pady=4)
        tk.Label(row, text=label, font=FONTS['h3'],
                 bg=COLORS['bg_dark'], fg=COLORS['text'],
                 width=28, anchor='w').pack(side='left')
        tk.Entry(row, textvariable=path_var, font=FONTS['body'],
                 bg='#0d1b2a', fg=COLORS['accent'],
                 insertbackground=COLORS['accent'],
                 relief='flat', bd=5, width=40).pack(side='left', padx=6)
        self._btn(row, "📂 Chọn",
                  lambda l=level, v=path_var: self._sys_browse_sound(l, v),
                  '#1e5f8a', 8).pack(side='left', padx=2)
        self._btn(row, "▶ Thử",
                  lambda l=level, v=path_var: self._sys_preview_sound(l, v),
                  '#1a4a2e', 6).pack(side='left', padx=2)
        self._btn(row, "✖",
                  lambda v=path_var: v.set(''),
                  '#4a1a1a', 3).pack(side='left', padx=2)

    # ── Actions ───────────────────────────────────────────────────────────────
    def _sys_browse_sound(self, level, path_var):
        path = filedialog.askopenfilename(
            title=f"Chọn file âm thanh cho {level}",
            filetypes=[("WAV files", "*.wav"), ("All files", "*.*")])
        if path:
            path_var.set(path)

    def _sys_preview_sound(self, level, path_var):
        path = path_var.get().strip()
        if path and os.path.isfile(path):
            threading.Thread(target=_play_wav_async, args=(path,), daemon=True).start()
        else:
            freq = {'success': 600, 'warning': 750, 'danger': 1000}.get(level, 750)
            _beep_async(freq, 600)
            if not path:
                messagebox.showinfo(
                    "Thử âm thanh",
                    f"Chưa chọn file WAV.\nĐang phát beep mặc định ({freq} Hz).")

    def _sys_save(self):
        # Validate password change
        pw1 = self._sys_pw1_var.get()
        pw2 = self._sys_pw2_var.get()
        if pw1 or pw2:
            if pw1 != pw2:
                self._sys_pw_status.config(
                    text="❌ Mật khẩu xác nhận không khớp", fg=COLORS['danger'])
                return
            if len(pw1) < 4:
                self._sys_pw_status.config(
                    text="❌ Mật khẩu phải có ít nhất 4 ký tự", fg=COLORS['danger'])
                return
            self.cfg['system_password'] = pw1
            self._sys_pw1_var.set('')
            self._sys_pw2_var.set('')
            self._sys_pw_status.config(text="✅ Đã cập nhật mật khẩu", fg=COLORS['success'])
        else:
            self._sys_pw_status.config(text="")

        # Apply threshold settings at runtime
        dup_gap = self._sys_dup_var.get()
        foreign = self._sys_foreign_var.get()
        self.cfg['duplicate_gap_secs']         = dup_gap
        self.cfg['consecutive_foreign_threshold'] = foreign

        # Sound settings
        self.cfg['sound_enabled']       = self._sys_sound_enabled.get()
        self.cfg['sound_success_path']  = self._sys_success_path.get().strip()
        self.cfg['sound_warning_path']  = self._sys_warn_path.get().strip()
        self.cfg['sound_danger_path']   = self._sys_danger_path.get().strip()

        self._save_config_full()
        messagebox.showinfo("Đã lưu", "✅ Cài đặt hệ thống đã được lưu.")

    def _sys_reset_defaults(self):
        if not messagebox.askyesno("Đặt lại", "Đặt lại tất cả cài đặt về mặc định?"):
            return
        self._sys_dup_var.set(120)
        self._sys_foreign_var.set(3)
        self._sys_sound_enabled.set(True)
        self._sys_warn_path.set('')
        self._sys_danger_path.set('')