"""
EMG Scanner — pure helper functions (no Tkinter, no DB).
"""
import re


def parse_serial_range(s):
    if not s:
        return None
    c = str(s).strip().replace(' ', '').replace('\u2013', '-').replace('\u2014', '-')
    m = re.match(r'^(\d+)-(\d+)$', c)
    if not m or len(m.group(1)) < 12:
        return None
    return (m.group(1)[:8], int(m.group(1)[8:]), int(m.group(2)))


def match_barcode(b, data):
    if not b.isdigit():
        return None, "Mã vạch phải là số"
    if len(b) < 12:
        b = b.zfill(12)
    if len(b) > 12:
        b = b[-12:]
    pfx, sn = b[:8], int(b[8:])
    for e in data:
        p = parse_serial_range(e.get('serial', ''))
        if p and p[0] == pfx and p[1] <= sn <= p[2]:
            return e, None
    return None, f"Không tìm thấy {b}"


def compress_missing(sns, prefix):
    """[1,2,3,5] → ['prefix0001-0003','prefix0005']"""
    if not sns:
        return []
    sns = sorted(sns)
    out, s, e = [], sns[0], sns[0]
    for n in sns[1:]:
        if n == e + 1:
            e = n
        else:
            out.append(f"{prefix}{s:04d}" if s == e else f"{prefix}{s:04d}-{e:04d}")
            s = e = n
    out.append(f"{prefix}{s:04d}" if s == e else f"{prefix}{s:04d}-{e:04d}")
    return out


def safe_int(v):
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return int(v)
    try:
        return int(re.sub(r'[^\d]', '', str(v).split('.')[0]) or '0')
    except Exception:
        return 0
