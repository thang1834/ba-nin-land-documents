"""Trang Quản trị địa bàn — phần thuần Python (12/11/2026; không vào gói phát hành — dong_goi.QUAN_TRI): số liệu từng địa bàn cho bảng Các địa
bàn, cất địa bàn không làm nữa, ghi chú về tờ bản đồ của bảng thôn. Lệnh HTTP ở ui/api/routers/quan_tri_dia_ban.py.
"""

import os
from datetime import datetime
from pathlib import Path

import config
import da_lam

THU_MUC_CAT = '_cu_'        # data/_cu_/<tỉnh>/<xã>_<ngày giờ>/ — thư mục cấp tỉnh bắt đầu bằng '_' nên config.liet_ke_dia_ban bỏ qua


def so_lieu(root, dia_ban):
    """Khai báo + khối lượng của một địa bàn TRÊN MÁY (bảng Các địa bàn): số thôn trong thon.json, số hồ sơ quét (thư mục <Mã>/ trong
    dau_vao/ho_so_quet/<đơn vị>/), số phiên trong dot/, mã xã, file danh sách đã làm, đã có bảng quy đổi tờ / địa chỉ 2 cấp chưa.
    Địa bàn chưa có thư mục trên máy (chế độ kho) → các số bằng 0, 'tren_may' False."""
    dd = config.duong_dan(root, dia_ban)
    hs, dot = dd['INPUT_HO_SO'], dd['DOT_DIR']
    so_ho_so = sum(sum(1 for q in p.iterdir() if q.is_dir()) for p in hs.iterdir() if p.is_dir() and not p.name.startswith('_')) if hs.is_dir() else 0
    kb = da_lam.doc_khai_bao(dd['DIA_BAN_PATH'])
    return {'so_thon': len(config.doc_thon(dd['THON_PATH'])), 'so_ho_so': so_ho_so,
            'so_phien': sum(1 for p in dot.iterdir() if p.is_dir()) if dot.is_dir() else 0,
            'ma_xa': config.doc_ma_xa(dd['DIA_BAN_PATH'], dia_ban), 'da_lam': (kb or {}).get('file') or '',
            'quy_doi_to': bool(config.quy_doi_to(dia_ban, dd['DIA_BAN_PATH'])),
            'dia_chi_2_cap': bool(config.dia_chi_2_cap(dia_ban, dd['DIA_BAN_PATH'])), 'tren_may': dd['DIA_BAN_DIR'].is_dir()}


def cat(root, dia_ban, luc=None):
    """Cất địa bàn không làm nữa: ĐỔI TÊN thư mục data/<tỉnh>/<xã> thành data/_cu_/<tỉnh>/<xã>_<YYYYMMDD_HHMMSS> — không xóa gì (quy ước
    29/10/2026), muốn dùng lại thì đổi tên về chỗ cũ. → đường dẫn mới. Chưa có thư mục → FileNotFoundError; thư mục / file đang mở ở
    chương trình khác (Windows) → OSError, chưa đổi gì."""
    tinh, xa = config._tach_dia_ban(dia_ban)
    nguon = Path(root) / 'data' / tinh / xa
    if not nguon.is_dir():
        raise FileNotFoundError(f'chưa có thư mục data/{tinh}/{xa}')
    dich = Path(root) / 'data' / THU_MUC_CAT / tinh / f'{xa}_{(luc or datetime.now()):%Y%m%d_%H%M%S}'
    dich.parent.mkdir(parents=True, exist_ok=True)
    os.rename(nguon, dich)
    return dich


def ghi_chu_to(to_thon, to_da_doc):
    """Ghi chú về tờ bản đồ của bảng thôn (không chặn Lưu): tờ gán cho từ hai thôn trở lên (tờ chung — thửa của tờ tính cho mọi thôn có
    tờ đó) và tờ đã đọc ở trang Bản đồ mà chưa gán cho thôn nào (thửa của tờ không về thôn nào). to_thon {thôn: [tờ]}, to_da_doc [tờ]."""
    cua = {}
    for thon, ds in to_thon.items():
        for t in ds:
            cua.setdefault(config.chuan_to(t), []).append(thon)
    chung = {t: ds for t, ds in cua.items() if len(ds) > 1}
    chua = [t for t in dict.fromkeys([config.chuan_to(x) for x in to_da_doc]) if t and t not in cua]
    out = []
    if chung:
        khoa = sorted(chung, key=lambda t: (not t.isdigit(), int(t) if t.isdigit() else 0, t))
        out.append(f'{len(chung)} tờ gán cho nhiều thôn (thửa của tờ tính cho mọi thôn có tờ đó): '
                   + '; '.join(f'{t} ({", ".join(chung[t])})' for t in khoa))
    if chua:
        out.append(f'{len(chua)} tờ đã đọc ở trang Bản đồ chưa gán thôn nào (thửa của tờ không về thôn nào): {config.chuoi_day_to(chua)}')
    return out
