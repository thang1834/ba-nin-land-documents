"""Tìm toàn cục của bảng lệnh Ctrl K (28/11/2026 — docs/ke-hoach-cai-thien.md CN-2): GET /api/v1/dia-ban/{id}/tim?q= (routers/tim.py).
Một chuỗi gõ → bốn nhóm kết quả của MỘT địa bàn, theo thứ tự trang của luồng hồ sơ: Tiếp nhận hồ sơ (`tiep_nhan`), Nhập đơn đăng ký
(`nhap_don`), Rà soát OCR (`ra_soat_ocr`), Sổ theo dõi (`so_theo_doi`) — mã nhóm là mã trang của giao diện. Mỗi nhóm tối đa SO_MOI_NHOM
kết quả + cờ `con_nua`; mỗi kết quả có nhãn chính / nhãn phụ ngắn và đủ khóa để giao diện mở đúng mục. Chỉ đọc; không bảng, không chỉ
mục mới — mỗi nhóm một câu SQL có LIMIT, lọc theo địa bàn trước (chỉ mục sẵn có có cột dia_ban_id / phien_ocr_id).

Kiểu truy vấn (doan_kieu), xét lần lượt:
- `to_thua`: "12/45", "12-45", "12_45", "tờ 12 thửa 45" (có dấu hay không) → Nhập đơn (tờ / thửa trên đơn), Rà soát (V/W — tờ / thửa
  BĐĐC, hoặc T/U — ghi trên GCN), Sổ theo dõi (Mã tờ-thửa đúng khóa của Bước 1); Tiếp nhận không có tờ / thửa → nhóm rỗng.
- `ma`: chuỗi có chữ số → mã hồ sơ (số phát hành GCN, mã đơn) chuẩn hóa bằng config.khoa_ma_ho_so, so bỏ khoảng trắng, khớp một phần
  ("300012" ra "CS 300012"); mã trùng hẳn đứng trước. Sổ theo dõi so trên khóa tìm của ô Tìm (tracker_io.khoa_tim — mã hồ sơ GCN/GT, mã đơn).
- `ten`: còn lại → tên chủ, mọi từ đã gõ đều phải có (như tìm theo tên của trang Bản đồ), không phân biệt hoa thường / dấu: Nhập đơn
  (họ tên người kê khai), Rà soát (H họ tên, O người sử dụng hiện tại), Sổ theo dõi (khóa tìm: Thông tin chủ, chủ xác minh); Tiếp nhận
  không có tên → nhóm rỗng.
So tên không dấu trong SQL bằng biểu thức chính quy: mỗi chữ của từ đã gõ thành lớp mọi chữ có dấu / hoa của nó (dựng từ chính
config.khong_dau — bang_bo_dau), sau mỗi chữ cho phép dấu tổ hợp rời (tên lưu dạng NFD) — không cần tiện ích unaccent của PostgreSQL,
không biến đổi cột từng dòng (đo 28/11/2026 trên 24.000 dòng rà soát: translate() với bảng ~600 chữ ~2,4 giây; biểu thức chính quy
40–75 ms).
KHÔNG tìm theo số CCCD (cần nhật ký lượt tìm trước — việc sau). Hồ sơ / đơn đã hủy không ra."""

import re
from functools import lru_cache

from sqlalchemy import func, literal, literal_column, or_, select
from sqlalchemy.dialects.postgresql import JSONB

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam import theo_doi as TD
from trung_tam import tiep_nhan as TN

SO_MOI_NHOM = 8
NHOM = ('tiep_nhan', 'nhap_don', 'ra_soat_ocr', 'so_theo_doi')
TT_TIEP_NHAN = {'dang_chup': 'Đang chụp', 'cho_chuyen': 'Chờ chuyển', 'trung': 'Trùng mã', 'loi_chuyen': 'Lỗi chuyển', 'da_chuyen': 'Đã chuyển'}
TT_DON = {'da_luu': 'Đã lưu', 'da_chuyen': 'Đã chuyển OCR'}
_TO_THUA = re.compile(r'(?:to\s*)?(\d{1,5}[a-z]?)\s*,?\s*(?:[/_-]|thua)\s*(\d{1,5}[a-z]?)')
# Đường JSON của tờ / thửa trên đơn: đơn làm ở trang Nhập đơn (form.than.du_lieu, mẫu nhiều thửa: …cac_thua[*]) và đơn điện thoại
# (form.form.parcel / parcels[*] — sheet, number) như chu_don.thua_cua
_DUONG_THUA = literal_column("'$.** ? ((@.to == $t || @.to == $tn || @.sheet == $t || @.sheet == $tn) && "
                             "(@.thua == $n || @.thua == $nn || @.number == $n || @.number == $nn))'::jsonpath")


def _cfg():
    return TN.loi()[0]


@lru_cache(maxsize=1)
def bang_bo_dau():
    """{chữ thường không dấu: mọi chữ Latin có dấu / hoa đổi ra nó} đúng như config.khong_dau ('a' → 'AÀÁ…àá…', 'd' → 'DĐđ')."""
    kd = _cfg().khong_dau
    lop = {c: c.upper() for c in 'abcdefghijklmnopqrstuvwxyz'}
    for cp in [*range(0xC0, 0x250), *range(0x1E00, 0x1F00)]:
        c = chr(cp)
        k = kd(c)
        if c != k and len(k) == 1 and k in lop:
            lop[k] += c
    return lop


_DAU_ROI = r'[\u0300-\u036f]*'                 # dấu tổ hợp rời sau một chữ (tên lưu NFD) — cú pháp ARE của PostgreSQL


def mau_tu(tu):
    """Một từ không dấu (chữ thường) → biểu thức chính quy ARE khớp mọi cách viết có dấu / hoa / NFD của từ đó."""
    lop = bang_bo_dau()
    return ''.join(f'[{c}{lop[c]}]{_DAU_ROI}' if c in lop else c if c.isalnum() else '\\' + c for c in tu)


def _khop_ten(cot, tu):
    """Điều kiện SQL: cột chữ chứa mọi từ trong `tu` (không dấu), không phân biệt hoa thường / dấu."""
    return [cot.op('~')(mau_tu(t)) for t in tu]


def _gon(cot):
    return func.replace(cot, ' ', '')


def doan_kieu(q):
    """Chuỗi gõ (đã gộp khoảng trắng, ≥ 2 ký tự) → (kiểu, tham số): ('to_thua', (tờ, thửa)) | ('ma', (khóa mã bỏ khoảng trắng, mã không
    dấu bỏ khoảng trắng)) | ('ten', [từ không dấu])."""
    cfg = _cfg()
    kd = ' '.join(cfg.khong_dau(q).split())
    m = _TO_THUA.fullmatch(kd)
    if m:
        return 'to_thua', (m.group(1), m.group(2))
    if any(c.isdigit() for c in q):
        return 'ma', (cfg.khoa_ma_ho_so(q).replace(' ', ''), kd.replace(' ', ''))
    return 'ten', kd.split()


def _cat(hang):
    return hang[:SO_MOI_NHOM], len(hang) > SO_MOI_NHOM


def _ngay(d):
    return d.strftime('%d/%m/%Y') if d else ''


def _noi(*phan):
    return ' · '.join(str(p) for p in phan if p)


def _so(v):
    """Số tờ / thửa để so: chữ thường, bỏ số 0 đầu ("012" ≡ "12")."""
    return (str(v).strip().lower().lstrip('0')) or '0'


def _so_sql(cot):
    return func.lower(func.ltrim(func.btrim(cot), '0'))


# ------------------------------------------------------------------------------------------------------------ từng nhóm
def _tiep_nhan(phien, db_id, kieu, ts):
    if kieu != 'ma':
        return [], False
    T = M.TnHoSo
    khoa = ts[0]
    hang = phien.execute(select(T.id, T.ngay, T.ma, T.thon, T.trang_thai)
                         .where(T.dia_ban_id == db_id, T.trang_thai != 'huy', _gon(T.khoa_ma).contains(khoa, autoescape=True))
                         .order_by((_gon(T.khoa_ma) == khoa).desc(), T.ngay.desc(), T.id.desc()).limit(SO_MOI_NHOM + 1)).all()
    ds, con = _cat(hang)
    return [{'id': h.id, 'ngay': h.ngay.isoformat(), 'nhan': h.ma or '', 'phu': _noi(_ngay(h.ngay), h.thon, TT_TIEP_NHAN.get(h.trang_thai))}
            for h in ds], con


def _nhap_don(phien, db_id, kieu, ts):
    D = M.DonDkdd
    dk = [D.dia_ban_id == db_id, D.trang_thai != 'huy']
    if kieu == 'ma':
        dk.append(_gon(D.khoa_ma).contains(ts[0], autoescape=True))
        thu_tu = [(_gon(D.khoa_ma) == ts[0]).desc()]
    elif kieu == 'ten':
        dk.extend(_khop_ten(D.ho_ten, ts))
        thu_tu = []
    else:
        to, thua = ts
        bien = {'t': to, 'n': thua, 'tn': int(to) if to.isdigit() else to, 'nn': int(thua) if thua.isdigit() else thua}   # đơn điện thoại: số
        dk.append(func.jsonb_path_exists(D.form, _DUONG_THUA, literal(bien, JSONB)))
        thu_tu = []
    hang = phien.execute(select(D.id, D.ma, D.ho_ten, D.thon, D.ngay_luu, D.trang_thai).where(*dk)
                         .order_by(*thu_tu, D.ngay_luu.desc(), D.id.desc()).limit(SO_MOI_NHOM + 1)).all()
    ds, con = _cat(hang)
    return [{'id': d.id, 'nhan': d.ho_ten or d.ma, 'phu': _noi(d.ma if d.ho_ten else '', d.thon, _ngay(d.ngay_luu), TT_DON.get(d.trang_thai))}
            for d in ds], con


def _ra_soat(phien, db_id, kieu, ts):
    R, P = M.RaSoatDong, M.PhienOcr
    o = lambda c: R.gia_tri[c].astext                                 # noqa: E731 — ô của dòng (chữ cột báo cáo)
    dk = [P.dia_ban_id == db_id]
    thu_tu = []
    if kieu == 'ma':
        dk.append(or_(_gon(func.lower(R.ma_ho_so)).contains(ts[0], autoescape=True), _gon(func.lower(o('C'))).contains(ts[0], autoescape=True)))
        thu_tu = [(_gon(func.lower(R.ma_ho_so)) == ts[0]).desc()]
    elif kieu == 'ten':
        dk.extend(_khop_ten(func.concat(o('H'), ' ', o('O')), ts))
    else:
        to, thua = _so(ts[0]), _so(ts[1])
        dk.append(or_(*((_so_sql(o(a)) == to) & (_so_sql(o(b)) == thua) for a, b in (('V', 'W'), ('T', 'U')))))
    hang = phien.execute(select(R.ma_dong, R.bang, R.ma_ho_so, R.trang_thai, o('H').label('h'), o('O').label('o'), P.ma.label('phien'),
                                P.manifest['don_vi'].astext.label('don_vi'))
                         .join(P, P.id == R.phien_ocr_id).where(*dk)
                         .order_by(*thu_tu, P.id.desc(), R.id).limit(SO_MOI_NHOM + 1)).all()
    ds, con = _cat(hang)
    cfg = _cfg()
    return [{'phien': r.phien, 'bang': r.bang, 'dong': r.ma_dong, 'nhan': r.h or r.o or r.ma_ho_so,
             'phu': _noi(r.ma_ho_so, cfg.ten_phien(r.phien, r.don_vi), r.trang_thai)} for r in ds], con


def _so_theo_doi(phien, db_id, kieu, ts):
    T = M.TheoDoiThua
    tio, _ = TD.loi()
    dk = [T.dia_ban_id == db_id]
    if kieu == 'to_thua':
        khoa = BDT.loi()[0].ma_to_thua(*ts)
        if not khoa:
            return [], False
        dk.append(T.ma_to_thua == khoa)
    elif kieu == 'ma':
        dk.append(_gon(T.khoa_tim).contains(ts[1], autoescape=True))
    else:
        dk.extend(T.khoa_tim.contains(t, autoescape=True) for t in ts)
    hang = phien.execute(select(T.tab, T.ma_to_thua, T.gia_tri['Số tờ bản đồ'].astext.label('to'), T.gia_tri['Số thứ tự thửa đất'].astext.label('thua'),
                                T.gia_tri['Chủ sử dụng xác minh'].astext.label('xm'), T.gia_tri['Thông tin chủ'].astext.label('chu'))
                         .where(*dk).order_by(T.tab.desc(), T.thu_tu, T.id).limit(SO_MOI_NHOM + 1)).all()
    ds, con = _cat(hang)
    nhan = lambda r: f'Tờ {r.to} thửa {r.thua}' if r.to and r.thua else r.ma_to_thua   # noqa: E731
    return [{'tab': r.tab, 'ma_to_thua': r.ma_to_thua, 'nhan': nhan(r), 'phu': _noi(r.xm or r.chu, tio.TEN_SHEET.get(r.tab, r.tab))}
            for r in ds], con


_HAM = {'tiep_nhan': _tiep_nhan, 'nhap_don': _nhap_don, 'ra_soat_ocr': _ra_soat, 'so_theo_doi': _so_theo_doi}


def tim(phien, db_id, q):
    """→ {'kieu', 'nhom': [{'ma', 'ds', 'con_nua'}] theo NHOM} — q đã gộp khoảng trắng, ≥ 2 ký tự (tuyến kiểm)."""
    kieu, ts = doan_kieu(q)
    nhom = []
    for ma in NHOM:
        # kiểu tên mà không còn từ nào (chỉ gõ dấu tổ hợp): không có gì để khớp — không trả mọi dòng của địa bàn
        ds, con = _HAM[ma](phien, db_id, kieu, ts) if kieu != 'ten' or ts else ([], False)
        nhom.append({'ma': ma, 'ds': ds, 'con_nua': con})
    return {'kieu': kieu, 'nhom': nhom}
