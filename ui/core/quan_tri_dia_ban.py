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
    """Khai báo + khối lượng của một địa bàn TRÊN MÁY (bảng Các địa bàn): số thôn trong thon.json, số tờ bản đồ đã gán cho thôn, số hồ
    sơ quét (thư mục <Mã>/ trong dau_vao/ho_so_quet/<đơn vị>/), số phiên trong dot/, mã xã, file danh sách đã làm, đã có bảng quy đổi tờ /
    địa chỉ 2 cấp chưa.
    Địa bàn chưa có thư mục trên máy (chế độ kho) → các số bằng 0, 'tren_may' False."""
    dd = config.duong_dan(root, dia_ban)
    hs, dot = dd['INPUT_HO_SO'], dd['DOT_DIR']
    so_ho_so = sum(sum(1 for q in p.iterdir() if q.is_dir()) for p in hs.iterdir() if p.is_dir() and not p.name.startswith('_')) if hs.is_dir() else 0
    kb = da_lam.doc_khai_bao(dd['DIA_BAN_PATH'])
    return {'so_thon': len(config.doc_thon(dd['THON_PATH'])), 'so_ho_so': so_ho_so,
            'so_to': len({t for ds in config.doc_to_thon(dd['THON_PATH']).values() for t in ds}),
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


# ---------------------------------------------------------------- mục Tờ bản đồ (13/11/2026): bảng nhìn từ phía TỜ, ngược với bảng thôn
def _khoa_to(t):
    return (not str(t).isdigit(), int(t) if str(t).isdigit() else 0, str(t))


def nguon_to(bang, to):
    """Tờ BĐĐC `to` là tờ nào ghi trên GCN cũ theo bảng quy đổi tờ của địa bàn (chiều ngược của validate.to_thua_bddc) → ['Vũ Xá 1'] (bảng
    theo xã cũ: tên xã cũ + số tờ cũ) hoặc ['1'] (một bảng chung). Chỉ tính khoảng có số cộng khác 0 — khoảng giữ nguyên số không phải
    là quy đổi. Không có bảng / tờ không phải số / ngoài mọi khoảng → []."""
    if not bang or not str(to).isdigit():
        return []
    so, out = int(to), []
    for m in bang.get('xa_cu') or bang.get('mac_dinh') or []:
        cong = int(m.get('cong') or 0)
        if cong and int(m['to_tu']) <= so - cong <= int(m['to_den']):
            out.append(f'{m["ten"]} {so - cong}' if m.get('ten') else str(so - cong))
    return out


def bang_to(to_thon, to_theo_bo, bang_quy_doi):
    """Bảng tờ bản đồ của địa bàn: mỗi tờ một dòng {'to', 'thon' [thôn có tờ — theo thứ tự thôn], 'bo' [tên bộ bản đồ đã đọc tờ — rỗng =
    chưa đọc], 'tu' [nguon_to]}, xếp theo số tờ. Tờ = mọi tờ đã đọc ở trang Bản đồ + mọi tờ đã gán cho thôn.
    to_thon {thôn: [tờ]} (config.doc_to_thon), to_theo_bo {tên bộ: [tờ]}."""
    cua, bo = {}, {}
    for thon, ds in to_thon.items():
        for t in ds:
            cua.setdefault(config.chuan_to(t), []).append(thon)
    for ten, ds in to_theo_bo.items():
        for t in ds:
            bo.setdefault(config.chuan_to(t), []).append(ten)
    return [{'to': t, 'thon': cua.get(t, []), 'bo': bo.get(t, []), 'tu': nguon_to(bang_quy_doi, t)}
            for t in sorted({*cua, *bo} - {''}, key=_khoa_to)]


def to_thon_tu_bang(dong, ds_thon):
    """Bảng tờ người sửa [(tờ hoặc dãy "234-236", [thôn])] → ({thôn: [tờ xếp theo số]} để ghi thon.json "to_ban_do", [câu lỗi]). Thôn phải
    có trong ds_thon (so theo config.chuan_tdp); một tờ khai ở hai dòng thì gộp thôn của cả hai. Có lỗi → dict rỗng."""
    theo, loi, cua = {config.chuan_tdp(t): t for t in ds_thon}, [], {}
    for to, thon in dong:
        try:
            ds_to = config.doc_day_to([to])
        except ValueError as e:
            loi.append(f'Tờ "{to}": {e}')
            continue
        for x in thon:
            ten = theo.get(config.chuan_tdp(config.ten_don_vi(str(x))))
            if ten is None:
                loi.append(f'Tờ {to}: không có thôn "{x}" trong danh sách thôn')
                continue
            for t in ds_to:
                cua.setdefault(ten, set()).add(t)
    return ({} if loi else {t: sorted(cua[t], key=_khoa_to) for t in ds_thon if t in cua}), loi


# ---------------------------------------------------------------- mục Tỉnh / thành phố (13/11/2026)
def doi_tinh(root, ds_dia_ban, ten, cap):
    """Đặt tên có dấu `ten` và chữ cấp `cap` ('Tỉnh' / 'Thành phố'; '' = không đụng tới) của một tỉnh cho MỌI xã của tỉnh đó trong
    ds_dia_ban ['bac_ninh/cam_ly', …] — tỉnh không có file riêng: tên nằm ở dia_ban.json "ten"[0] của từng xã (config.luu_ten, tên xã giữ
    như đang hiện), chữ cấp là chữ đầu 'tinh_moi' trong cấu hình địa chỉ 2 cấp của từng xã (config.cap_tinh). Đổi cấp chỉ thay chữ cấp,
    phần tên trong 'tinh_moi' (in trên báo cáo, đơn) giữ nguyên; xã chưa có cấu hình địa chỉ 2 cấp thì không có chỗ ghi cấp → bỏ qua.
    Chỉ ghi file của xã có đổi. → {'doi_ten': [địa bàn], 'doi_cap': [địa bàn]}. Tên rỗng / cấp lạ → ValueError, chưa ghi gì."""
    ten = config.ten_don_vi(ten)
    if not ten:
        raise ValueError('Tên tỉnh / thành phố không được để trống')
    if cap and cap not in config.CAP_TINH:
        raise ValueError(f'Cấp phải là một trong: {", ".join(config.CAP_TINH)}')
    out = {'doi_ten': [], 'doi_cap': []}
    for db in ds_dia_ban:
        f = config.duong_dan(root, db)['DIA_BAN_PATH']
        tinh_cu, xa = config.ten_co_dau(db, root=root)
        if tinh_cu != ten:
            config.luu_ten(ten, xa, f)
            out['doi_ten'].append(db)
        c = config.dia_chi_2_cap(db, f) or {}
        cap_cu = config._cap_dau(c.get('tinh_moi'), config.CAP_TINH)
        if cap and cap_cu and cap != cap_cu:
            con = ' '.join(config.nfc(c['tinh_moi']).split())[len(cap_cu) + 1:]
            config.luu_dia_chi_2_cap({**{k: c[k] for k in ('xa_moi', 'xa_cu', 'thon_doi') if k in c}, 'tinh_moi': f'{cap} {con}'}, f)
            out['doi_cap'].append(db)
    return out
