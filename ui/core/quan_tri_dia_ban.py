"""Trang Quản trị địa bàn — phần thuần Python (12/11/2026; không vào gói phát hành — dong_goi.QUAN_TRI): số liệu từng địa bàn cho bảng Các địa
bàn, cất địa bàn không làm nữa, ghi chú về tờ bản đồ của bảng thôn, bản ghi riêng của tỉnh / thành phố (tinh.json — tỉnh chưa có xã), bảng
thôn của một xã bất kỳ trên máy (mục Thôn / TDP làm trên mọi xã). Lệnh HTTP ở ui/api/routers/quan_tri_dia_ban.py.
"""

import json
import os
import unicodedata
from datetime import datetime
from pathlib import Path

import config
import da_lam
from core import paths

THU_MUC_CAT = '_cu_'        # data/_cu_/<tỉnh>/<xã>_<ngày giờ>/ — thư mục cấp tỉnh bắt đầu bằng '_' nên config.liet_ke_dia_ban bỏ qua


def so_lieu(root, dia_ban):
    """Khai báo + khối lượng của một địa bàn TRÊN MÁY (bảng Các địa bàn): số thôn trong thon.json, số tờ bản đồ đã gán cho thôn, số hồ
    sơ quét (thư mục <Mã>/ trong dau_vao/ho_so_quet/<đơn vị>/), số phiên trong dot/, mã xã, file danh sách đã làm, đã có bảng quy đổi tờ /
    địa chỉ 2 cấp chưa, các xã cũ của địa chỉ 2 cấp (hộp Sửa xã).
    Địa bàn chưa có thư mục trên máy (chế độ kho) → các số bằng 0, 'tren_may' False."""
    dd = config.duong_dan(root, dia_ban)
    hs, dot = dd['INPUT_HO_SO'], dd['DOT_DIR']
    so_ho_so = sum(sum(1 for q in p.iterdir() if q.is_dir()) for p in hs.iterdir() if p.is_dir() and not p.name.startswith('_')) if hs.is_dir() else 0
    kb = da_lam.doc_khai_bao(dd['DIA_BAN_PATH'])
    dc = config.dia_chi_2_cap(dia_ban, dd['DIA_BAN_PATH']) or {}
    return {'so_thon': len(config.doc_thon(dd['THON_PATH'])), 'so_ho_so': so_ho_so,
            'so_to': len({t for ds in config.doc_to_thon(dd['THON_PATH']).values() for t in ds}),
            'so_phien': sum(1 for p in dot.iterdir() if p.is_dir()) if dot.is_dir() else 0,
            'ma_xa': config.doc_ma_xa(dd['DIA_BAN_PATH'], dia_ban), 'da_lam': (kb or {}).get('file') or '',
            'quy_doi_to': bool(config.quy_doi_to(dia_ban, dd['DIA_BAN_PATH'])),
            'dia_chi_2_cap': bool(dc), 'xa_cu': list(dc.get('xa_cu') or []), 'tren_may': dd['DIA_BAN_DIR'].is_dir()}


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
    tờ đó) và tờ đã đọc bản đồ (mục Bộ bản đồ) mà chưa gán cho thôn nào (thửa của tờ không về thôn nào). to_thon {thôn: [tờ]}, to_da_doc [tờ]."""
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
        out.append(f'{len(chua)} tờ đã đọc bản đồ chưa gán thôn nào (thửa của tờ không về thôn nào): {config.chuoi_day_to(chua)}')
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
    chưa đọc], 'tu' [nguon_to]}, xếp theo số tờ. Tờ = mọi tờ đã đọc bản đồ + mọi tờ đã gán cho thôn.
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
    như đang hiện), chữ cấp là chữ đầu 'tinh_moi' trong cấu hình địa chỉ 2 cấp của từng xã (config.cap_tinh). 'tinh_moi' (in trên báo cáo, đơn)
    ghi lại thành "<cấp> <tên>" (14/11/2026 — trước giữ phần tên riêng, sửa ở khối Địa chỉ 2 cấp nay đã bỏ); xã chưa có cấu hình địa chỉ 2
    cấp thì không có chỗ ghi cấp → bỏ qua.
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
        moi = f'{cap or cap_cu} {ten}'
        if cap_cu and ' '.join(config.nfc(c['tinh_moi']).split()) != moi:
            config.luu_dia_chi_2_cap({**{k: c[k] for k in ('xa_moi', 'xa_cu', 'thon_doi') if k in c}, 'tinh_moi': moi}, f)
            if cap and cap != cap_cu:
                out['doi_cap'].append(db)
    return out


# Bản ghi riêng của tỉnh (13/11/2026, người dùng: mục Tỉnh / thành phố "dùng để thêm tỉnh / thành phố", chọn "Thêm tỉnh, bỏ Thêm xã ở
# dòng"): tỉnh thêm trước khi có xã nào cần chỗ nhớ tên có dấu + chữ cấp → data/<mã tỉnh>/tinh.json {"ten", "cap"}, đi theo thư mục tỉnh
# như dia_ban.json đi theo thư mục xã. Tỉnh đã có xã: tên trong file này là tên chuẩn của tỉnh (xã nào ghi khác thì mục Tỉnh nhắc thống
# nhất), cấp trong file là cấp của tỉnh khi chưa xã nào khai Địa chỉ 2 cấp.
TINH_FILE = 'tinh.json'


def tinh_path(root, ma):
    return Path(root) / 'data' / ma / TINH_FILE


def doc_tinh(root, ma):
    """Bản ghi riêng của tỉnh `ma` → {'ten', 'cap'} (tên NFC gọn, cấp '' khi không phải Tỉnh / Thành phố); chưa có file, file hỏng hay
    sai dạng → {} (lệnh ghi đọc qua cau_hinh.doc_json để file hỏng ra 422)."""
    try:
        d = json.loads(tinh_path(root, ma).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict):
        return {}
    ten = config.ten_don_vi(d['ten']) if isinstance(d.get('ten'), str) else ''
    return {'ten': ten, 'cap': d.get('cap') if d.get('cap') in config.CAP_TINH else ''}


def ds_tinh_rieng(root):
    """Mã các tỉnh có bản ghi riêng (data/<mã>/tinh.json) — kể cả tỉnh chưa có xã nào — theo tên thư mục; bỏ thư mục hệ thống và thư
    mục bắt đầu bằng '_' (như config.liet_ke_dia_ban)."""
    data = Path(root) / 'data'
    if not data.is_dir():
        return []
    return [p.name for p in sorted(data.iterdir()) if p.is_dir() and not p.name.startswith('_')
            and p.name not in config._TEN_KHONG_DIA_BAN and (p / TINH_FILE).is_file()]


def luu_tinh(root, ma, ten, cap):
    """Ghi tinh.json của tỉnh `ma` (tạo thư mục data/<ma>/ nếu chưa có) qua file tạm rồi thay — không để lại file ghi dở."""
    f = tinh_path(root, ma)
    f.parent.mkdir(parents=True, exist_ok=True)
    tam = f.with_name(f'.{TINH_FILE}.tam')
    tam.write_text(json.dumps({'ten': ten, 'cap': cap}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    os.replace(tam, f)


def tao_tinh(root, ten, cap, da_co):
    """Thêm tỉnh / thành phố chưa có xã: mã thư mục = config.chuan_hoa_ten(tên) như lúc thêm địa bàn, ghi data/<mã>/tinh.json. → mã.
    Tên rỗng, cấp không phải Tỉnh / Thành phố, mã trùng thư mục hệ thống hay trùng tỉnh đã có (da_co — mã các tỉnh đang có) → ValueError,
    chưa ghi gì."""
    ten = config.ten_don_vi(ten)
    if not ten:
        raise ValueError('Gõ tên tỉnh / thành phố')
    if cap not in config.CAP_TINH:
        raise ValueError(f'Cấp phải là một trong: {", ".join(config.CAP_TINH)}')
    ma = config.chuan_hoa_ten(ten)
    if not ma:
        raise ValueError('Tên tỉnh / thành phố phải có chữ hoặc số')
    if ma in config._TEN_KHONG_DIA_BAN:
        raise ValueError(f'Tên tỉnh "{ten}" trùng thư mục hệ thống của chương trình — đặt tên khác')
    if ma in da_co:
        raise ValueError(f'Đã có tỉnh / thành phố "{ten}" trong danh sách')
    luu_tinh(root, ma, ten, cap)
    return ma


# ---------------------------------------------------------------- mục Thôn / TDP trên mọi xã (13/11/2026)
# Người dùng: trang quản trị chung cho mọi địa bàn → bảng thôn của MỌI xã, hộp Thêm thôn chọn xã. core.paths đọc theo địa bàn ĐANG LÀM
# (biến của cả tiến trình); ở đây là cùng phép tính cho địa bàn bất kỳ theo bộ đường dẫn dd = config.duong_dan(root, địa bàn), chỉ đọc
# file trên máy (chế độ kho: tờ đã đọc và phiên trên kho chỉ có cho địa bàn đang làm — router dùng core.paths cho địa bàn đó).
def so_ho_so_thon(dd, ten):
    """Số hồ sơ (thư mục <Mã>/) trong dau_vao/ho_so_quet/<thôn>/ của địa bàn dd — như paths.so_ho_so_thon; tên sai / chưa có → 0."""
    if config.loi_don_vi(ten):
        return 0
    d = config.thu_muc_nguon_ocr(ten, input_ho_so=dd['INPUT_HO_SO'])
    return sum(1 for p in d.iterdir() if p.is_dir()) if d.is_dir() else 0


def to_da_doc(dd):
    """Mọi số tờ đã đọc bản đồ (mọi bộ) của địa bàn dd, tăng dần theo số — như paths.list_to_dia_ban ở chế độ máy."""
    out = set()
    for m in config.doc_bo_ban_do(ban_do_dir=dd['BAN_DO_DIR'])['bo']:
        d = config.thu_muc_bo_ban_do(m, input_ban_do=dd['INPUT_BAN_DO'], ban_do_dir=dd['BAN_DO_DIR'])['JSON']
        if d.is_dir():
            out |= {p.stem for p in d.glob('*.json')}
    return paths.sap_xep_to(out)


def tdp_buoc_1(dd):
    """TDP của các phiên Bước 1 trên máy của địa bàn dd (dot/<phiên>/ đã có bảng phân loại), phiên chạy Bước 1 gần nhất trước, mỗi tên
    một lần (config.chuan_tdp) — như các khóa của paths.list_tdp."""
    d, ds = dd['DOT_DIR'], []
    for p in (d.iterdir() if d and d.is_dir() else []):
        if not p.is_dir():
            continue
        td = config.thu_muc_dot(p.name, d)
        f = td['PHAN_LOAI'] / config.PHAN_LOAI_FILE
        tdp = paths.tdp_cua_dot(td)[0] if f.exists() else ''
        if tdp:
            ds.append((f.stat().st_mtime, tdp))
    out, da = [], set()
    for _, t in sorted(ds, key=lambda x: x[0], reverse=True):
        if config.chuan_tdp(t) not in da:
            da.add(config.chuan_tdp(t))
            out.append(t)
    return out


def goi_y_thon(dd, dia_ban, ds_thon):
    """Tên gợi ý cho hộp thêm thôn của địa bàn dd — như paths.goi_y_thon: thư mục con của dau_vao/ho_so_quet/ đã chứa thư mục hồ sơ và TDP
    của các phiên Bước 1, bỏ tên đã có trong ds_thon, tên trùng thư mục xã (thư mục cả xã), thư mục bắt đầu bằng '_' và tên không dùng được
    làm đơn vị OCR."""
    base, xa = dd['INPUT_HO_SO'], dia_ban.split('/')[-1]
    ten = [p.name for p in sorted(base.iterdir()) if p.is_dir() and not p.name.startswith('_')
           and any(c.is_dir() for c in p.iterdir())] if base.is_dir() else []
    da, out = {config.chuan_tdp(t) for t in ds_thon}, []
    for t in ten + tdp_buoc_1(dd):
        t = config.ten_don_vi(t)
        if t and not config.loi_don_vi(t) and config.chuan_hoa_ten(t) != xa and config.chuan_tdp(t) not in da:
            da.add(config.chuan_tdp(t))
            out.append(t)
    return out


# ---------------------------------------------------------------- phần kiểm thuần dùng chung hai máy chủ (16/11/2026)
# Giao diện trên máy (ui/api/routers/quan_tri_dia_ban.py — file trên máy) và bản web (trung_tam/routers/quan_tri_dia_ban.py — CSDL máy
# chủ trung tâm) kiểm tên và bảng thôn bằng cùng các hàm dưới: cùng quy tắc, cùng câu báo.
KY_TU_TEN = ' .,-()'
CAU_TEN_SAI = 'Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )'


def ten_go(s):
    """Tên tỉnh / phường gõ → (tên NFC gọn dấu cách, hợp lệ?): chỉ chữ (có dấu), số và ' . , - ( )' (tên thành tên thư mục trên Drive
    và nằm trong yêu cầu gửi quản trị)."""
    s = ' '.join(unicodedata.normalize('NFC', s or '').split())
    return s, all(c.isalnum() or c in KY_TU_TEN for c in s)


def cap_doi(dc):
    """Các cặp (thôn cũ, thôn mới) của "thon_doi" trong Địa chỉ 2 cấp (thôn cũ tách về nhiều thôn mới → mỗi thôn mới một cặp)."""
    return [(k, m) for k, v in (dc.get('thon_doi') or {}).items() for m in ([v] if isinstance(v, str) else v)]


def thon_doi_moi(than, goc, dc):
    """"thon_doi" mới theo bảng thôn đang gửi (14/11/2026, người dùng: "phần thôn cũ cho vào thôn" — ô Tên thôn cũ trong địa chỉ của hộp
    Sửa thôn): mỗi dòng gửi 'ten_cu' thì các thôn cũ đó → thôn của dòng (đổi tên thôn thì đi theo tên mới, bỏ thôn thì bỏ theo); cặp trỏ
    vào thôn không có trong danh sách thôn đang có (goc — không hiện được trên bảng) giữ nguyên. → (thon_doi mới | None khi không dòng nào
    gửi 'ten_cu' hoặc không đổi gì, lỗi [câu]). Xã chưa khai Địa chỉ 2 cấp mà có tên cũ → lỗi (chưa có xã / tỉnh mới để ghi)."""
    if not any(d.ten_cu is not None for d in than.dong):
        return None, []
    co = {config.chuan_tdp(t) for t in goc}
    cap = [(k, m) for k, m in cap_doi(dc) if config.chuan_tdp(m) not in co]
    for d in than.dong:
        t = config.ten_don_vi(d.ten or '')
        if t:
            cap += [(config.ten_don_vi(k), t) for k in d.ten_cu or [] if config.ten_don_vi(k)]
    khoa = lambda ds: {(config.chuan_tdp(k), config.chuan_tdp(m)) for k, m in ds}      # noqa: E731
    if khoa(cap) == khoa(cap_doi(dc)):
        return None, []
    if not dc:
        return None, ['Tên thôn cũ trong địa chỉ: xã chưa khai Địa chỉ 2 cấp — chọn Cấp xã trong hộp Sửa ở mục Xã / phường trước.']
    doi = {}
    for k, m in cap:
        doi.setdefault(k, []).append(m)
    return doi, []


def kiem_thon(than, ds_thon, so_ho_so, chon_them):
    """→ (tên, {tên: [tờ]}, lỗi [câu], trùng [tên], cảnh báo [câu], thôn cũ {tên: {thôn cũ: [tờ]}} | None) theo đúng câu của ui/app.py
    _hop_sua_thon (01 mục 4.2). Thôn cũ None khi không dòng nào gửi 'thon_cu' (giữ phần đang có). ds_thon, so_ho_so: thôn đang có và hàm
    đếm hồ sơ của địa bàn của bảng — cảnh báo bỏ / đổi tên thôn đã có hồ sơ. chon_them(tên): tên trong `than.them` phải là một gợi ý của
    máy chủ → tên máy chủ giữ (lạ thì hàm đó tự báo lỗi). `than`: .dong [.ten, .to_ban_do, .thon_cu [.ten, .to] | None, .ten_cu], .them."""
    ten, to_moi, loi_to, cu_moi = [], {}, [], {}
    co_cu = any(d.thon_cu is not None for d in than.dong)
    for d in than.dong:
        if not (d.ten or '').strip():
            continue
        t = config.ten_don_vi(d.ten)
        ten.append(t)
        try:
            to_moi[t] = config.doc_day_to(list(d.to_ban_do))
        except ValueError as e:
            loi_to.append(f'"{t}" — Tờ bản đồ: {e}')
        for c in d.thon_cu or []:
            tc = config.ten_don_vi(c.ten)
            if not tc:
                if c.to:
                    loi_to.append(f'"{t}" — Thôn cũ: có tờ mà chưa có tên thôn cũ')
                continue
            try:
                cu_moi.setdefault(t, {})[tc] = config.doc_day_to(list(c.to))
            except ValueError as e:
                loi_to.append(f'"{t}" — Thôn cũ "{tc}": {e}')
    for x in than.them:
        ten.append(chon_them(x))
    loi = [f'"{t}": {e}' for t in ten if (e := config.loi_don_vi(t))] + loi_to
    con = {config.chuan_tdp(t) for t in ten}
    trung = list(dict.fromkeys([t for i, t in enumerate(ten) if config.chuan_tdp(t) in {config.chuan_tdp(x) for x in ten[:i]}]))
    canh_bao = (['Trùng tên (chỉ giữ một): ' + ', '.join(trung)] if trung else [])
    for t in ds_thon:
        n = so_ho_so(t)
        if config.chuan_tdp(t) not in con and n:
            canh_bao.append(f'Bỏ / đổi tên "{t}": {n} hồ sơ trong `dau_vao/ho_so_quet/{t}/` và phiên OCR của thôn vẫn giữ nguyên, chỉ không '
                            'còn trong ô Thôn / TDP.')
    return ten, to_moi, loi, trung, canh_bao, (cu_moi if co_cu else None)


def dia_chi_xa(c, ten, tinh, cap, xa_cu, cap_tinh_rieng, cap_tinh_khac):
    """Địa chỉ 2 cấp ghi kèm hộp Sửa xã (14/11/2026, người dùng: "phần xã cũ cho vào xã") → cấu hình để ghi, hoặc None khi xã chưa khai và
    hộp không chọn cấp (không có gì để ghi). c: cấu hình đang có ({} = chưa khai); ten / tinh: tên xã trong hộp, tên chuẩn của tỉnh; cap:
    cấp xã gõ ('' = giữ cấp đang khai); xa_cu: các xã cũ (None = giữ). Tên xã mới = tên kèm chữ cấp; tỉnh mới = tên tỉnh kèm cấp của tỉnh
    (bản ghi riêng của tỉnh > cấp đang khai của xã > cấp tỉnh theo xã khác cùng tỉnh); thôn cũ → thôn mới giữ nguyên (khai ở mục Thôn /
    TDP). Thiếu / sai cấp → ValueError (câu cho người dùng, ô cap_xa)."""
    cap = (cap or '').strip()
    if cap and cap not in config.CAP_XA:
        raise ValueError(f'Cấp xã phải là một trong: {", ".join(config.CAP_XA)}')
    cap = cap or config._cap_dau(c.get('xa_moi'), config.CAP_XA)
    xa_cu = (c.get('xa_cu') or []) if xa_cu is None else xa_cu
    if not cap:
        if xa_cu:
            raise ValueError('Chọn cấp xã (Xã / Phường / Đặc khu) trước khi khai các xã cũ.')
        return None
    cap_tinh = cap_tinh_rieng or config._cap_dau(c.get('tinh_moi'), config.CAP_TINH) or cap_tinh_khac
    if not cap_tinh:
        raise ValueError('Tỉnh / thành phố của xã chưa có cấp — chọn cấp ở mục Tỉnh / thành phố (nút Sửa) trước.')
    xa = ten if config._cap_dau(ten, config.CAP_XA) == cap else f'{cap} {ten}'      # tên gõ kèm chữ cấp ("Phường P") thì không lặp
    return {'xa_moi': xa, 'tinh_moi': f'{cap_tinh} {tinh}', 'xa_cu': xa_cu, 'thon_doi': c.get('thon_doi') or {}}
