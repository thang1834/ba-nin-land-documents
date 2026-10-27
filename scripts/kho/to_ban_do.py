"""
Tờ bản đồ trên kho (ban_do/<bộ>/<tờ>.json do xuat_ban_do.py ghi): lúc đẩy lên (bộ chạy, kho_chuyen_len) gắn vài thuộc tính ngắn —
file .dgn nguồn và sha256 của nó lúc đọc, lúc đọc, số thửa, có lỗi — để trang Bản đồ chế độ kho dựng bảng file .dgn (đã đọc / cần đọc
lại / lỗi, tờ nào từ file nào) chỉ bằng một lượt liệt kê thư mục bộ, không tải mọi tờ về (một bộ ~100 tờ, ~20 MB). "Cần đọc lại" so
sha256 chứ không so giờ: Drive đổi modifiedTime của .dgn cả khi chỉ đề nghị / chuyển sở hữu (kiểm 27/10/2026).
"""

import json
from pathlib import Path, PurePosixPath

from kho import dinh_danh as dd
from kho.drive_rest import sha256_tep

NGUON, SHA_NGUON, DOC_LUC, SO_THUA, LOI = 'bn', 'bs', 'bd', 'bt', 'bl'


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
    d = {NGUON: tj.get('nguon') or '', SHA_NGUON: sha256_tep(dgn) if dgn else '', DOC_LUC: tj.get('xuat_luc') or '',
         SO_THUA: str((tj.get('thong_ke') or {}).get('so_da_giac', 0)), LOI: '1' if tj.get('loi') else '0'}
    return {k: dd.cat_byte(v, dd.TOI_DA_THUOC_TINH - len(k)) for k, v in d.items() if v}
