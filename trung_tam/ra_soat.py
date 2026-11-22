"""Bảng rà soát OCR trong CSDL (GĐ3) — phần không dính FastAPI: đổi qua lại giữa bản ghi `ra_soat_dong` và "dòng bảng" của lõi, đọc
bảng, đặt ID dòng thêm tay, đưa bảng xlsx của một phiên vào CSDL.

Quy tắc nghiệp vụ KHÔNG viết lại ở đây: mức cảnh báo, đổi giá trị form (ngày, diện tích, giới tính, loại đất, C của dòng đơn), so
thay đổi, lý do không xóa, dòng chép đều gọi lõi dùng chung với giao diện trên máy — ui/core/ra_soat.py và scripts/ocr/review.py
(`loi()` thêm ui/ và scripts/ vào sys.path khi dùng tới). "Dòng bảng" là dict như review.read_review(full=True) trả:
{'_id', '_ma_ho_so', '_trang_thai', '_ghi_chu_kiem', <cột C…AZ>, '_phan_loai', '_rel', '_issues', '_file_gcn', '_file_gt', '_so_trang',
'_yellow'} — ô ngày là date, diện tích là số, ô trống là ''."""

import re
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import func, select

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M

GOC_DU_AN = Path(__file__).resolve().parent.parent
COT_MAY = ('_phan_loai', '_rel', '_issues', '_file_gcn', '_file_gt', '_so_trang')     # phần máy ghi (chữ) trong cột `may`
KHONG_COT = '_khong_cot'                                                               # cột dữ liệu bảng không có (may_tu_dong)
REL_THEM_TAY = 'Dòng người kiểm thêm tay'                                              # như review._ghi_review ghi cho dòng tay


def loi():
    """→ (core.ra_soat, ocr.review) của mã dùng chung với giao diện trên máy."""
    for thu_muc in ('scripts', 'ui'):
        duong = str(GOC_DU_AN / thu_muc)
        if duong not in sys.path:
            sys.path.insert(0, duong)
    from core import ra_soat
    from ocr import review
    return ra_soat, review


# ------------------------------------------------------------------------------------------------------------ dòng bảng ↔ bản ghi
def ma_hoa(v):
    """Giá trị ô của dòng bảng → giá trị trong JSONB (None = ô trống, không lưu)."""
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return {'ngay': v.isoformat()}
    if v in ('', None):
        return None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


def giai_ma(v):
    if isinstance(v, dict):
        return date.fromisoformat(v['ngay'])
    return '' if v is None else v


def dong_ra_json(dong):
    """Dòng bảng (review.read_review(full=True)) → dict gửi được qua JSON, đọc lại bằng dong_tu_json ra đúng dòng cũ: ngày thành
    {"ngay": …}, tập ô vàng thành danh sách; cột bảng không có vẫn KHÔNG có khóa (may_tu_dong dựa vào đó)."""
    return {k: (sorted(v) if isinstance(v, (set, frozenset)) else ma_hoa(v) if isinstance(v, (date, datetime)) else v)
            for k, v in dong.items() if k != '_row'}


def dong_tu_json(d):
    return {k: (set(v) if k == '_yellow' else giai_ma(v) if isinstance(v, dict) else v) for k, v in d.items()}


def gia_tri_tu_dong(dong):
    _, review = loi()
    return {c: m for c, _ in review.DATA_COLUMNS if (m := ma_hoa(dong.get(c))) is not None}


def may_tu_dong(dong):
    """Phần máy ghi của một dòng bảng. '_khong_cot': cột dữ liệu mà BẢNG không có (bảng tạo trước 05/11/2026 thiếu AJ / AK / AL / AZ —
    dòng đọc từ bảng đó không mang khóa của cột). Cột vắng khác ô trống: Bước 5 giữ giá trị máy đọc của cột vắng, còn ô trống là
    người kiểm đã xóa."""
    _, review = loi()
    may = {k: str(dong[k]) for k in COT_MAY if dong.get(k)}
    if dong.get('_yellow'):
        may['_yellow'] = sorted(dong['_yellow'])
    vang = [c for c, _ in review.DATA_COLUMNS if c not in dong]
    if vang:
        may[KHONG_COT] = vang
    return may


def dong_tu_ban_ghi(bg):
    _, review = loi()
    dong = {'_id': bg.ma_dong, '_ma_ho_so': bg.ma_ho_so, '_trang_thai': bg.trang_thai, '_ghi_chu_kiem': bg.ghi_chu}
    vang = bg.may.get(KHONG_COT, ())
    for c, _ in review.DATA_COLUMNS:
        if c not in vang:                       # cột bảng không có: dòng không mang khóa, như review.read_review
            dong[c] = giai_ma(bg.gia_tri.get(c))
    for k in COT_MAY:
        dong[k] = bg.may.get(k, '')
    dong['_yellow'] = set(bg.may.get('_yellow', ()))
    return dong


def ra_dong(bg, cung_ho_so):
    """Bản ghi → JSON gửi app: đúng dạng dòng của giao diện trên máy (ra_soat.dong_json) + `id`, `phien_ban` của bản ghi.
    cung_ho_so: mọi bản ghi cùng hồ sơ trong bảng (để tính lý do không xóa)."""
    ra_soat, _ = loi()
    return {**ra_soat.dong_json(dong_tu_ban_ghi(bg), [dong_tu_ban_ghi(x) for x in cung_ho_so]), 'id': bg.id, 'phien_ban': bg.phien_ban}


def anh(bg):
    """Ảnh đủ một dòng cho nhật ký (dòng bị xóa, dòng mới thêm)."""
    return {'ma_dong': bg.ma_dong, 'ma_ho_so': bg.ma_ho_so, 'trang_thai': bg.trang_thai, 'ghi_chu': bg.ghi_chu,
            'gia_tri': bg.gia_tri, 'may': bg.may}


# ------------------------------------------------------------------------------------------------------------ đọc
def _thu_tu(bg):
    """Theo mã hồ sơ, dòng máy đọc #n trước, dòng thêm tay #tay<n> sau."""
    m = re.fullmatch(r'.*#(tay)?(\d+)', bg.ma_dong)
    return bg.ma_ho_so, (1 if m[1] else 0, int(m[2])) if m else (2, 0), bg.ma_dong


def doc_bang(phien, phien_ocr_id, bang):
    ds = phien.execute(select(M.RaSoatDong).where(M.RaSoatDong.phien_ocr_id == phien_ocr_id, M.RaSoatDong.bang == bang)).scalars().all()
    return sorted(ds, key=_thu_tu)


def cung_ho_so(phien, bg, khoa=False):
    """Mọi dòng cùng hồ sơ trong bảng của `bg` (có cả bg nếu còn). khoa=True: giữ khóa các dòng đó tới hết giao dịch — thêm chép / xóa
    của hai người trên cùng hồ sơ đi lần lượt (ID #tay<n> không trùng, không xóa mất dòng máy đọc cuối cùng) — rồi ĐỌC LẠI: câu lệnh
    khóa chờ người trước commit nhưng không thấy dòng họ vừa thêm; câu đọc sau khi có khóa mới thấy (READ COMMITTED)."""
    cau = select(M.RaSoatDong).where(M.RaSoatDong.phien_ocr_id == bg.phien_ocr_id, M.RaSoatDong.bang == bg.bang,
                                     M.RaSoatDong.ma_ho_so == bg.ma_ho_so).execution_options(populate_existing=True)
    if khoa:
        phien.execute(cau.with_for_update()).all()
    return sorted(phien.execute(cau).scalars().all(), key=_thu_tu)


def ma_dong_tay(ma_ho_so, cac_ma_dong):
    """ID dòng thêm tay kế tiếp của hồ sơ: số lớn nhất + 1 (đếm số dòng thì xóa #tay1 xong thêm mới trùng #tay2 còn lại)."""
    n = max((int(m[1]) for k in cac_ma_dong if (m := re.fullmatch(re.escape(ma_ho_so) + r'#tay(\d+)', k))), default=0) + 1
    return f'{ma_ho_so}#tay{n}'


def cac_bang(phien, phien_ocr_ids):
    """{id phiên: [{ten, tong, da, loai, chua}]} — bảng ra_soat.xlsx trước, còn lại theo tên."""
    if not phien_ocr_ids:
        return {}
    dem = {}
    cau = (select(M.RaSoatDong.phien_ocr_id, M.RaSoatDong.bang, M.RaSoatDong.trang_thai, func.count())
           .where(M.RaSoatDong.phien_ocr_id.in_(phien_ocr_ids)).group_by(M.RaSoatDong.phien_ocr_id, M.RaSoatDong.bang, M.RaSoatDong.trang_thai))
    for pid, bang, tt, n in phien.execute(cau):
        dem.setdefault(pid, {}).setdefault(bang, {})[tt] = n
    chua, da, loai = M.TRANG_THAI_RA_SOAT
    return {pid: [{'ten': b, 'tong': sum(d.values()), 'da': d.get(da, 0), 'loai': d.get(loai, 0), 'chua': d.get(chua, 0)}
                  for b, d in sorted(theo.items(), key=lambda x: (x[0] != 'ra_soat.xlsx', x[0]))]
            for pid, theo in dem.items()}


# ------------------------------------------------------------------------------------------------------------ nhập bảng xlsx
def dia_chi_thon(phien, dia_ban):
    """Địa chỉ 2 cấp của từng thôn của địa bàn trong CSDL — gợi ý ô Địa chỉ của form rà soát, đúng như ra_soat.dia_chi_thon() của giao
    diện trên máy: xã / tỉnh mới theo "dia_chi_2_cap" của dia_ban.json (cột cau_hinh) → config.DIA_CHI_2_CAP → tên có dấu của địa bàn."""
    ra_soat, _ = loi()
    c = (dia_ban.cau_hinh or {}).get('dia_chi_2_cap')
    if not isinstance(c, dict):
        c = ra_soat.paths.config.DIA_CHI_2_CAP.get(dia_ban.ma)
    xa, tinh = (c.get('xa_moi'), c.get('tinh_moi')) if c else (dia_ban.ten_xa, dia_ban.ten_tinh)
    thon = phien.execute(select(M.Thon.ten).where(M.Thon.dia_ban_id == dia_ban.id).order_by(M.Thon.thu_tu, M.Thon.id)).scalars().all()
    return ra_soat.dia_chi_cac_thon(thon, xa, tinh)


def nhap_bang(phien, dia_ban, ma_phien, ten_bang, dong, ghi_de=False):
    """Đưa các dòng (dạng read_review(full=True)) của một bảng vào CSDL → số dòng. Bảng đã có dòng trong CSDL: ghi_de=False → SystemExit
    (không đè việc người kiểm đã làm trên máy chủ); ghi_de=True → bảng thành đúng các dòng gửi vào: dòng cùng ID sửa khi khác (giữ id,
    tăng phien_ban), dòng mới thêm, dòng không còn xóa — lịch sử từng ô chỉ có phần thật sự đổi. Dòng không có ID (thêm bằng Excel) được
    đặt <mã hồ sơ>#tay<n>. Một dòng nhật ký (kèm số thêm / sửa / xóa) + một sự kiện cho cả bảng."""
    _, review = loi()
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban.id, M.PhienOcr.ma == ma_phien)).scalar()
    if po is None:
        po = M.PhienOcr(dia_ban_id=dia_ban.id, ma=ma_phien)
        phien.add(po)
        phien.flush()
    cua_bang = (M.RaSoatDong.phien_ocr_id == po.id, M.RaSoatDong.bang == ten_bang)
    cu = phien.execute(select(func.count()).select_from(M.RaSoatDong).where(*cua_bang)).scalar_one()
    if cu and not ghi_de:
        raise SystemExit(f'Bảng {ten_bang} của phiên {ma_phien} đã có {cu} dòng trong CSDL — không nhập đè. Muốn bỏ hết dòng trên máy '
                         'chủ (kể cả phần đã kiểm ở đó) và nhập lại từ file: thêm --ghi-de.')
    co, luc = {}, None
    if cu:
        co = {b.ma_dong: b for b in phien.execute(select(M.RaSoatDong).where(*cua_bang).order_by(M.RaSoatDong.id).with_for_update()
                                                  .execution_options(populate_existing=True)).scalars()}
        luc = phien.execute(select(func.now())).scalar_one()         # giá trị thay func.now(): các UPDATE gộp được thành lô
    so = {'them': 0, 'sua': 0, 'xoa': 0}
    da_co = {d['_id'] for d in dong if d['_id']}
    trung = sorted(i for i, n in Counter(d['_id'] for d in dong if d['_id']).items() if n > 1)
    if trung:
        raise SystemExit(f'Bảng {ten_bang}: ID dòng trùng nhau ({", ".join(trung[:5])}{"…" if len(trung) > 5 else ""}) — sửa trong '
                         'Excel rồi nhập lại.')
    for d in dong:
        ma = str(d.get('_ma_ho_so') or '').strip()
        if not ma:
            raise SystemExit(f'Bảng {ten_bang}: có dòng không có Mã hồ sơ (ID "{d["_id"]}") — điền trong Excel rồi nhập lại.')
        if d.get('_trang_thai') not in review.STATUSES:
            raise SystemExit(f'Bảng {ten_bang}: dòng {d["_id"] or ma} có trạng thái "{d.get("_trang_thai")}" — phải là một trong '
                             f'{", ".join(review.STATUSES)}.')
        ma_dong = d['_id']
        if not ma_dong:
            ma_dong = ma_dong_tay(ma, da_co)
            da_co.add(ma_dong)
        gia_tri = {'ma_ho_so': ma, 'trang_thai': d['_trang_thai'], 'ghi_chu': d.get('_ghi_chu_kiem') or '', 'gia_tri': gia_tri_tu_dong(d),
                   'may': may_tu_dong(d)}
        bg = co.pop(ma_dong, None)
        if bg is None:
            phien.add(M.RaSoatDong(phien_ocr_id=po.id, bang=ten_bang, ma_dong=ma_dong, **gia_tri))
            so['them'] += 1
        elif any(getattr(bg, c) != v for c, v in gia_tri.items()):
            for c, v in gia_tri.items():
                setattr(bg, c, v)
            bg.phien_ban, bg.sua_luc = bg.phien_ban + 1, luc
            so['sua'] += 1
    for bg in co.values():
        phien.delete(bg)
        so['xoa'] += 1
    phien.flush()
    tom_tat = {'phien_ocr_id': po.id, 'phien': ma_phien, 'bang': ten_bang, 'so_dong': len(dong), 'ghi_de': bool(cu)}
    nhat_ky.ghi(phien, None, 'nhap', 'ra_soat_bang', po.id, truoc={'so_dong': cu} if cu else None, sau={**tom_tat, **so}, dia_ban_id=dia_ban.id)
    dong_bo.phat(phien, 'nhap', 'ra_soat_bang', po.id, dia_ban.id, tom_tat)
    return len(dong)
