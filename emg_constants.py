"""
EMG Scanner — shared constants.
"""
import os

DB_FILE     = os.path.join(os.path.expanduser('~'), 'Downloads', 'emg_scanner.db')
CONFIG_FILE = os.path.join(os.path.expanduser('~'), '.emg_scanner_config.json')
PAGE_SIZE   = 50

# Defaults (overridden by config at runtime via app.cfg)
DEFAULT_DUPLICATE_GAP_SECS          = 120   # seconds
DEFAULT_CONSECUTIVE_FOREIGN_THRESH  = 3
DEFAULT_SYSTEM_PASSWORD             = 'cuongdeptrai'

COLORS = {
    'bg_dark':   '#1a2332', 'bg_mid':    '#243447', 'bg_light':  '#2d4060',
    'accent':    '#00d4ff', 'success':   '#00c87a', 'danger':    '#ff4d6d',
    'warning':   '#ffb347', 'text':      '#e8edf2', 'text_muted':'#8899aa',
    'white':     '#ffffff', 'row_even':  '#1e2d3e', 'row_odd':   '#22344a',
    'done_bg':   '#0a2018', 'part_bg':   '#1f1a00',
}
FONTS = {
    'h1':  ('Segoe UI', 18, 'bold'), 'h2': ('Segoe UI', 14, 'bold'),
    'h3':  ('Segoe UI', 11, 'bold'), 'body':('Segoe UI', 10),
    'mono':('Consolas', 12),         'big': ('Consolas', 24, 'bold'),
}
