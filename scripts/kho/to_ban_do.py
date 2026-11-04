"""
Tờ bản đồ trên kho (ban_do/<bộ>/<tờ>.json do xuat_ban_do.py ghi): lúc đẩy lên (bộ chạy, kho_chuyen_len) gắn vài thuộc tính ngắn —
file .dgn nguồn và sha256 của nó lúc đọc, lúc đọc, số thửa, có lỗi — để trang Bản đồ chế độ kho dựng bảng file .dgn (đã đọc / cần đọc
lại / lỗi, tờ nào từ file nào) chỉ bằng một lượt liệt kê thư mục bộ, không tải mọi tờ về (một bộ ~100 tờ, ~20 MB). "Cần đọc lại" so
sha256 chứ không so giờ: Drive đổi modifiedTime của .dgn cả khi chỉ đề nghị / chuyển sở hữu (kiểm 27/10/2026).
Bảng đó (danh_sach_dgn; luật trạng thái xep_dgn dùng chung với bảng file trên máy) cũng cho xuat_ban_do_ngam.py chế độ kho biết file
nào cần đọc (CAN_DOC) — như nút "Đọc N file cần đọc".
"""

import json
from datetime import datetime
from pathlib import Path, PurePosixPath

from kho import dinh_danh as dd
from kho.drive_rest import sha256_tep

NGUON, SHA_NGUON, DOC_LUC, SO_THUA, LOI = 'bn', 'bs', 'bd', 'bt', 'bl'
CAN_DOC = ('Chưa đọc', 'Cần đọc lại', 'Lỗi')         # trạng thái file .dgn phải đọc (nút "Đọc N file cần đọc", xuat_ban_do_ngam.py)


def la_to(p):
    """Đường dẫn logic là tờ <địa bàn>/ban_do/<bộ>/<tờ>.json (không phải raw/, bo_ban_do.json)."""
    pp = PurePosixPath(p)
    return pp.suffix.lower() == '.json' and len(pp.parts) >= 3 and pp.parts[-3] == 'ban_do'


def _dgn_nguon(p, f, nguon):
    """File .dgn nguồn của tờ trên máy (cùng gốc với f): <địa bàn>/ban_do/<bộ>/<tờ>.json → <địa bàn>/dau_vao/ban_do/<bộ>/<nguồn>
    (như config.thu_muc_bo_ban_do); không có → None."""
    pp = PurePosixPath(p)
    goc = Path(f).parents[len(pp.parts) - 1]
    dgn = goc.joinpath(*pp.parts[:-3], 'dau_vao', 'ban_do', pp.parts[-2], nguon)
    return dgn if dgn.is_file() else None


def thuoc_tinh(p, f):
    """(đường dẫn logic, file trên máy) → thuộc tính thêm của tờ bản đồ; không phải tờ hoặc đọc không được → None."""
    if not la_to(p):
        return None
    try:
        tj = json.loads(Path(f).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    dgn = _dgn_nguon(p, f, tj['nguon']) if tj.get('nguon') else None
    d = {NGUON: tj.get('nguon') or '', SHA_NGUON: tj.get('sha_nguon') or (sha256_tep(dgn) if dgn else ''), DOC_LUC: tj.get('xuat_luc') or '',
         SO_THUA: str((tj.get('thong_ke') or {}).get('so_da_giac', 0)), LOI: '1' if tj.get('loi') else '0'}
    return {k: dd.cat_byte(v, dd.TOI_DA_THUOC_TINH - len(k)) for k, v in d.items() if v}


def danh_sach_dgn(dgn, to):
    """Bảng file .dgn của một bộ trên kho: dgn = [TepKho .dgn của bộ], to = {số tờ: TepKho tờ} → như xep_dgn. Nguồn, sha256 .dgn lúc
    đọc, lúc đọc, số thửa, lỗi lấy từ thuộc tính tờ — một lượt liệt kê, không tải tờ; tờ đưa lên trước khi có các thuộc tính đó coi
    như không rõ nguồn. "Cần đọc lại" so sha256 (giờ sửa trên Drive đổi cả khi chuyển sở hữu); tờ không ghi sha256 thì so giờ."""
    theo_nguon = {}
    for so, t in to.items():
        tt = t.thuoc_tinh or {}
        theo_nguon.setdefault(tt.get(NGUON) or '', []).append(
            {'to': str(so), 'xuat_luc': tt.get(DOC_LUC) or '', 'loi': 'lỗi khi đọc (mở tờ để xem)' if tt.get(LOI) == '1' else '',
             'so_thua': int(tt.get(SO_THUA) or 0), 'sha': tt.get(SHA_NGUON)})
    files = [(dd.ten(f.duong_dan), f.kich_thuoc or 0, _gio_may(f.sua_luc), f.sha256)
             for f in sorted(dgn, key=lambda f: dd.ten(f.duong_dan).lower())]
    return xep_dgn(files, theo_nguon)


def _gio_may(luc):
    """Giờ ISO của Drive (UTC, đuôi Z) → datetime giờ máy không múi giờ (so được với 'xuat_luc' của tờ); sai dạng → datetime.min."""
    try:
        return datetime.fromisoformat((luc or '').replace('Z', '+00:00')).astimezone().replace(tzinfo=None)
    except ValueError:
        return datetime.min


def xep_dgn(files, theo_nguon):
    """files: [(tên .dgn, kích thước, giờ sửa, sha256 | None)]; theo_nguon: {tên .dgn nguồn: [tờ]} → (danh sách file, tờ không rõ
    nguồn). trang_thai mỗi file: 'Đã đọc' hoặc một trong CAN_DOC. Cần đọc lại: tờ ghi sha256 .dgn lúc đọc khác sha256 bây giờ; không
    có sha256 thì .dgn sửa sau lần đọc mới nhất."""
    out = []
    for ten, kich_thuoc, sua_luc, sha in files:
        cac_to = sorted(theo_nguon.pop(ten, []), key=lambda t: (not t['to'].isdigit(), int(t['to']) if t['to'].isdigit() else t['to']))
        doc_luc = max((t['xuat_luc'] for t in cac_to), default='')
        loi = [f'tờ {t["to"]}: {t["loi"]}' for t in cac_to if t['loi']]
        sha_doc = {t['sha'].lower() for t in cac_to if t.get('sha')}
        if not cac_to:
            tt = 'Chưa đọc'
        elif loi and len(loi) == len(cac_to):
            tt = 'Lỗi'
        elif sha_doc and sha:
            tt = 'Cần đọc lại' if sha_doc != {sha.lower()} else 'Đã đọc'
        elif doc_luc and sua_luc > datetime.fromisoformat(doc_luc):
            tt = 'Cần đọc lại'
        else:
            tt = 'Đã đọc'
        out.append({'ten': ten, 'kich_thuoc': kich_thuoc, 'sua_luc': sua_luc,
                    'to': [t['to'] for t in cac_to], 'so_thua': sum(t['so_thua'] for t in cac_to), 'trang_thai': tt, 'doc_luc': doc_luc, 'loi': loi})
    khong_ro = sorted(({**t, 'nguon': ng} for ng, ds in theo_nguon.items() for t in ds),
                      key=lambda t: (not t['to'].isdigit(), int(t['to']) if t['to'].isdigit() else t['to']))
    return out, khong_ro
