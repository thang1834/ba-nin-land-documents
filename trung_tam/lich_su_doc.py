"""Đọc lịch sử từng ô (bảng lich_su — trigger của CSDL ghi, xem lich_su.py) cho nút Lịch sử: gộp theo lượt (mỗi yêu cầu ghi một lượt), đổi
giá trị thô thành chữ như trên form, tên cột người đọc được; phần chọn dòng / ô để khôi phục. Không dính FastAPI (routers/lich_su.py).

Lịch sử của một bảng rà soát: dòng còn trong bảng thì theo id của nó (bảng đổi tên — Ép chạy lại cất bảng cũ — vẫn theo được); dòng không còn
thì theo tên bảng lúc ghi (`nhom`). Lần sửa trước 23/11/2026 không biết của phiên nào (phien_ocr_id trống) chỉ hiện khi xem theo hồ sơ / dòng."""

import re
from datetime import date, datetime

from sqlalchemy import and_, func, literal, or_, select, text
from sqlalchemy.orm import aliased

from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.so_sach import GIO_VN

SO_DONG_TRANG = 100                     # số dòng lich_su mỗi trang (lượt dài hơn thì trang sau nối tiếp cùng mã lượt)
CHU_TOI_DA = 300                        # số chữ hiện của một ô
DONG_DA_XOA_TOI_DA = 500
BANG_CUA = {'theo_doi': 'theo_doi_thua', 'quy_chu': 'quy_chu_sua', 'don': 'don_dkdd'}
TEN_RA_SOAT = {'trang_thai': 'Trạng thái', 'ghi_chu': 'Ghi chú người kiểm'}
# ô không hiện: khóa của dòng, phần phụ; của đơn: bản sao ô nhập / bản ghi gốc điện thoại (nội dung đã có ở form.than), dấu nội bộ
AN = {'ra_soat_dong': {'bang', 'ma_dong', 'ma_ho_so', 'phien_ocr_id'}, 'theo_doi_thua': {'tab', 'ma_to_thua'},
      'quy_chu_sua': {'ma_to_thua', 'luc', 'TDP', 'Phiên', 'Sheet'}, 'don_dkdd': {'form.o_nhap', 'form.dien_thoai', 'form.may_quan_tri'}}
TEN_DON = {'ma': 'Mã hồ sơ', 'thon': 'Thôn', 'ho_ten': 'Họ và tên', 'mau': 'Mẫu đơn', 'so_thua': 'Số thửa', 'ngay_luu': 'Ngày lưu',
           'ky_bu_luc': 'Ký bù lúc', 'trang_thai': 'Trạng thái', 'nguon': 'Nơi làm', 'tep_don_id': 'File đơn', 'tep_cccd_id': 'File CCCD',
           'tep_chu_ky_id': 'Chữ ký', 'tep_truoc_id': 'Ảnh mặt trước thẻ', 'tep_sau_id': 'Ảnh mặt sau thẻ'}
CHU_DON = {'trang_thai': {'da_luu': 'Đã lưu', 'da_chuyen': 'Đã chuyển vào OCR', 'huy': 'Đã hủy'},
           'nguon': {'may_tinh': 'Máy tính', 'dien_thoai': 'Điện thoại'},
           'mau': {'dat_o': 'Đất ở', 'nn1': 'Nông nghiệp 1 thửa', 'nnN': 'Nông nghiệp nhiều thửa'}}
# khóa con của form đơn: form.than.du_lieu (trang Nhập đơn), form.form (app điện thoại), form.cccd (kết quả đọc thẻ)
TEN_KHOA_DON = {'ho_ten': 'Họ và tên', 'nam_sinh': 'Năm sinh', 'cccd': 'CCCD', 'dia_chi': 'Địa chỉ', 'dien_thoai': 'Điện thoại', 'email': 'Email',
                'giay_to': 'Giấy tờ nộp kèm', 'thua': 'Thửa', 'to': 'Tờ', 'dia_chi_thua': 'Địa chỉ thửa', 'dien_tich': 'Diện tích',
                'dt_chung': 'Diện tích chung', 'loai_dat': 'Loại đất', 'thoi_diem': 'Thời điểm sử dụng',
                'thoi_diem_ngay': 'Thời điểm sử dụng (ngày)', 'thoi_han': 'Thời hạn', 'nguon_goc': 'Nguồn gốc', 'cac_thua': 'Dòng thửa',
                'so': 'Số định danh', 'ngay_sinh': 'Ngày sinh', 'gioi_tinh': 'Giới tính', 'nguon': 'Đọc từ', 'mau': 'Mẫu đơn',
                'ngay_don': 'Ngày trên đơn', 'fullName': 'Họ và tên', 'idNumber': 'CCCD', 'address': 'Địa chỉ', 'phone': 'Điện thoại',
                'attachments': 'Giấy tờ nộp kèm', 'parcel': '', 'parcels': 'Dòng thửa', 'number': 'Thửa', 'sheet': 'Tờ', 'area': 'Diện tích',
                'landUse': 'Loại đất', 'term': 'Thời hạn', 'origin': 'Nguồn gốc', 'since': 'Thời điểm sử dụng', 'template': 'Mẫu đơn',
                'year': 'Năm', 'month': 'Tháng', 'day': 'Ngày'}
FORM_HIEN = {'form.than': ('mau', 'du_lieu'), 'form.form': None, 'form.cccd': None, 'form.ngay_don': None}      # nhánh của form được hiện
NGAY_RE = re.compile(r'(\d{4})-(\d\d)-(\d\d)')
GIO_RE = re.compile(r'\d{4}-\d\d-\d\d[T ]\d\d:\d\d.*')


# ------------------------------------------------------------------------------------------------------------ giá trị, tên cột
def cot_ra_soat():
    """{cột: tên} của ô rà soát người sửa được — cột dữ liệu của bảng (trừ cột '_…' của máy), Trạng thái, Ghi chú người kiểm."""
    _, review = RS.loi()
    return {**{c: t for c, t in review.DATA_COLUMNS if not c.startswith('_')}, **TEN_RA_SOAT}


def _chu(v):
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'Có' if v else 'Không'
    if isinstance(v, (int, float)):
        return f'{v:.10g}'
    if isinstance(v, dict) and set(v) == {'ngay'}:
        return date.fromisoformat(v['ngay']).strftime('%d/%m/%Y')
    if isinstance(v, (dict, list)):
        v = ', '.join(s for x in (v.values() if isinstance(v, dict) else v) if (s := _chu(x)))
    return v if len(v) <= CHU_TOI_DA else v[:CHU_TOI_DA] + '…'


def hien_o(cot, v):
    """Giá trị thô của một ô rà soát (dạng JSONB) → chữ như trên form."""
    ra_soat, _ = RS.loi()
    return v if isinstance(v, str) else _chu(v) if cot in TEN_RA_SOAT or v is None else ra_soat.gia_tri_widget(cot, RS.giai_ma(v)) or _chu(v)


def _chu_don(cot, v):
    if v is None:
        return ''
    if cot.startswith('tep_'):
        return 'Có'                                         # không đưa khóa tệp ra ngoài
    if cot in CHU_DON and isinstance(v, str):
        return CHU_DON[cot].get(v, v)
    s = _chu(v)
    if GIO_RE.fullmatch(s):
        try:
            return datetime.fromisoformat(s).astimezone(GIO_VN).strftime('%d/%m/%Y %H:%M')
        except ValueError:
            return s
    m = NGAY_RE.fullmatch(s)
    return f'{m[3]}/{m[2]}/{m[1]}' if m else s


def _la(v, duong=()):
    """Cây JSON → {đường dẫn: giá trị lá}; danh sách chữ là một lá; lá trống bỏ."""
    if isinstance(v, dict):
        cap = v.items()
    elif isinstance(v, list) and any(isinstance(x, (dict, list)) for x in v):
        cap = enumerate(v, 1)
    else:
        return {duong: v} if _chu(v) else {}
    return {k: x for a, b in cap for k, x in _la(b, (*duong, a)).items()}


def _ten_don(duong):
    """Đường dẫn trong form → tên ngắn: ('du_lieu', 'cac_thua', 2, 'dien_tich') → 'Dòng thửa 2 · Diện tích'."""
    phan = []
    for p in duong:
        if isinstance(p, int):
            phan[-1:] = [f'{phan[-1] if phan else "Mục"} {p}']
        elif p != 'du_lieu' and (t := TEN_KHOA_DON.get(p, p)):
            phan.append(t)
    return ' · '.join(phan)


def _la_don(gt):
    """truoc / sau phẳng của một đơn → {(khóa gốc, …đường dẫn): (tên, chữ)}."""
    ra = {}
    for k, v in (gt or {}).items():
        if k in TEN_DON:
            ra[(k,)] = (TEN_DON[k], _chu_don(k, v))
        elif k in FORM_HIEN:
            if FORM_HIEN[k] is not None and isinstance(v, dict):
                v = {a: b for a, b in v.items() if a in FORM_HIEN[k]}
            goc = k.partition('.')[2]
            for d, x in _la(v).items():
                ten = _ten_don(d or (goc,))
                ra[(k, *d)] = (f'Thẻ CCCD · {ten}' if goc == 'cccd' else ten, _chu_don(d[-1] if d and isinstance(d[-1], str) else goc, x))
    return ra


def _o_don(truoc, sau):
    cu, moi = _la_don(truoc), _la_don(sau)
    ra = []
    for k in {**cu, **moi}:
        a, b = cu.get(k, ('', ''))[1], moi.get(k, ('', ''))[1]
        thay = a == b and a and k[0].startswith('tep_')      # cùng là 'Có': file khác
        if a != b or thay:
            ra.append({'cot': '.'.join(str(x) for x in k), 'ten': (cu.get(k) or moi[k])[0], 'cu': a, 'moi': 'Đã thay' if thay else b})
    return ra


def cac_o(bang, truoc, sau):
    """[{cot, ten, cu, moi}] của một dòng lich_su — chỉ ô người xem cần."""
    truoc, sau = truoc or {}, sau or {}
    if bang == 'don_dkdd':
        return _o_don(truoc, sau)
    if bang == 'ra_soat_dong':
        cot, hien = cot_ra_soat(), hien_o
    else:
        cot, hien = {c: c for c in {**truoc, **sau} if c not in AN[bang] and not c.startswith('_')}, lambda _c, v: _chu(v)
    cap = [(c, t, hien(c, truoc.get(c)), hien(c, sau.get(c))) for c, t in cot.items() if c in truoc or c in sau]
    return [{'cot': c, 'ten': t, 'cu': a, 'moi': b} for c, t, a, b in cap if a != b]


# ------------------------------------------------------------------------------------------------------------ lượt
def _ten_nguoi(ho_ten, email):
    return (ho_ten or '').strip() or (email or '').partition('@')[0]


def _luc(luc):
    return luc.astimezone(GIO_VN).replace(tzinfo=None).isoformat(timespec='seconds')


# lần sửa có ít nhất một ô hiện được — bỏ các lần chỉ phần máy đổi (OCR cập nhật cảnh báo cả bảng)
CO_O_HIEN = ("(lich_su.viec <> 'sua' OR EXISTS (SELECT 1 FROM jsonb_object_keys(coalesce(lich_su.truoc, '{}') || coalesce(lich_su.sau, '{}')) AS k(cot) "
             "WHERE left(k.cot, 1) <> '_' AND k.cot <> ALL (:an)))")


def cac_luot(phien, dieu_kien, truoc_id=None, gioi_han=SO_DONG_TRANG):
    """→ {luot: [mới nhất trước], truoc_id: con trỏ trang sau (None: hết)}. dieu_kien: danh sách điều kiện trên LichSu (người gọi đã giới
    hạn theo địa bàn / phiên được xem)."""
    cau = (select(M.LichSu, M.NguoiDung.ho_ten, M.ThietBi.ten).outerjoin(M.NguoiDung, M.NguoiDung.id == M.LichSu.nguoi_dung_id)
           .outerjoin(M.ThietBi, M.ThietBi.id == M.LichSu.thiet_bi_id)
           .where(*dieu_kien, text(CO_O_HIEN).bindparams(an=sorted(set().union(*AN.values())))))
    if truoc_id is not None:
        cau = cau.where(M.LichSu.id < truoc_id)
    ds = phien.execute(cau.order_by(M.LichSu.id.desc()).limit(gioi_han + 1)).all()
    con, ds = len(ds) > gioi_han, ds[:gioi_han]
    luot = {}
    for ls, ho_ten, may in ds:
        o = cac_o(ls.bang, ls.truoc, ls.sau)
        if ls.viec == 'sua' and not o:
            continue
        x = luot.setdefault(ls.luot, {'luot': ls.luot, 'luc': _luc(ls.luc), 'email': ls.email or '', 'ten': _ten_nguoi(ho_ten, ls.email),
                                      'nguon': ls.nguon, 'thiet_bi': may or '', 'cac_dong': []})
        x['cac_dong'].append({'lich_su_id': ls.id, 'viec': ls.viec, 'ma_dong': ls.ma or '', 'ma_ho_so': ls.ma_ho_so or '',
                              'ban_ghi_id': ls.ban_ghi_id, 'nhom': ls.nhom or '', 'phien_ocr_id': ls.phien_ocr_id, 'o': o})
    return {'luot': list(luot.values()), 'truoc_id': ds[-1][0].id if con else None}


# ------------------------------------------------------------------------------------------------------------ rà soát
def dieu_kien_ra_soat(po, bang='', ma_ho_so='', ma_dong=''):
    """Điều kiện trên LichSu của một phiên OCR (bảng / hồ sơ / dòng), gồm cả dòng đã xóa."""
    L = M.LichSu
    trong = L.phien_ocr_id == po.id
    if bang:
        x = aliased(M.RaSoatDong)
        trong = and_(trong, func.coalesce(select(x.bang).where(x.id == L.ban_ghi_id).scalar_subquery(), L.nhom) == bang)
    if ma_ho_so or ma_dong:                                     # lần sửa cũ không rõ phiên: cùng địa bàn, cùng hồ sơ / dòng
        trong = or_(trong, and_(L.phien_ocr_id.is_(None), L.dia_ban_id == po.dia_ban_id))
    return [L.bang == 'ra_soat_dong', trong, *([L.ma_ho_so == ma_ho_so] if ma_ho_so else []), *([L.ma == ma_dong] if ma_dong else [])]


O_DA_SUA = text("""
SELECT DISTINCT ON (d.ma_dong, k.cot) d.ma_dong, k.cot, l.luc, l.nguon, l.email, n.ho_ten, l.truoc -> k.cot AS cu
FROM lich_su l JOIN ra_soat_dong d ON d.phien_ocr_id = l.phien_ocr_id AND d.ma_dong = l.ma
LEFT JOIN ra_soat_dong x ON x.id = l.ban_ghi_id
LEFT JOIN nguoi_dung n ON n.id = l.nguoi_dung_id
CROSS JOIN LATERAL jsonb_object_keys(coalesce(l.truoc, '{}') || coalesce(l.sau, '{}')) AS k(cot)
WHERE l.phien_ocr_id = :po AND l.bang = 'ra_soat_dong' AND l.viec = 'sua' AND l.nguon <> 'ocr' AND d.phien_ocr_id = :po AND d.bang = :bang
  AND (x.id = d.id OR (x.id IS NULL AND l.nhom = d.bang)) AND k.cot = ANY (:cot)
ORDER BY d.ma_dong, k.cot, l.id DESC""")


def o_da_sua(phien, po, bang):
    """{mã dòng: {cột: {luc, ai, nguon, cu}}} — lần sửa cuối (không phải máy đọc) của từng ô các dòng đang có trong bảng."""
    ra = {}
    for r in phien.execute(O_DA_SUA, {'po': po.id, 'bang': bang, 'cot': list(cot_ra_soat())}):
        ra.setdefault(r.ma_dong, {})[r.cot] = {'luc': _luc(r.luc), 'ai': _ten_nguoi(r.ho_ten, r.email), 'nguon': r.nguon, 'cu': hien_o(r.cot, r.cu)}
    return ra


def dong_da_xoa(phien, po, bang):
    """Dòng đã xóa khỏi bảng mà mã dòng đó nay không có trong bảng — mỗi mã lần xóa cuối, mới xóa trước."""
    L, D = M.LichSu, M.RaSoatDong
    con = select(literal(1)).where(D.phien_ocr_id == po.id, D.bang == bang, D.ma_dong == L.ma).exists()
    cuoi = select(func.max(L.id)).where(L.phien_ocr_id == po.id, L.bang == 'ra_soat_dong', L.viec == 'xoa', L.nhom == bang, ~con).group_by(L.ma)
    ds = phien.execute(select(L, M.NguoiDung.ho_ten).outerjoin(M.NguoiDung, M.NguoiDung.id == L.nguoi_dung_id).where(L.id.in_(cuoi))
                       .order_by(L.id.desc()).limit(DONG_DA_XOA_TOI_DA)).all()
    return [{'lich_su_id': ls.id, 'luc': _luc(ls.luc), 'email': ls.email or '', 'ten': _ten_nguoi(ho_ten, ls.email), 'nguon': ls.nguon,
             'ma_dong': ls.ma or '', 'ma_ho_so': ls.ma_ho_so or '', 'ho_ten': _chu((ls.truoc or {}).get('H')),
             'o': cac_o(ls.bang, ls.truoc, None)} for ls, ho_ten in ds]


# ------------------------------------------------------------------------------------------------------------ khôi phục
def gia_tri_tho(bg):
    """Ô người sửa được của một dòng rà soát, dạng như truoc / sau của lich_su."""
    return {**bg.gia_tri, 'trang_thai': bg.trang_thai, 'ghi_chu': bg.ghi_chu}


def bang_nhau(a, b):
    return a == b or (a in (None, '') and b in (None, ''))


def o_cua_lan(ls):
    """Cột người sửa được mà lần sửa `ls` đã đổi."""
    return [c for c in cot_ra_soat() if c in (ls.truoc or {}) or c in (ls.sau or {})]


def phan_dong(ls):
    """truoc của lần xóa → các cột của dòng để thêm lại đúng như lúc xóa (gia_tri, may, trang_thai, ghi_chu)."""
    _, review = RS.loi()
    cot, t = {c for c, _ in review.DATA_COLUMNS}, dict(ls.truoc or {})
    trang_thai, ghi_chu = t.pop('trang_thai', None) or review.STATUS_CHUA, t.pop('ghi_chu', None) or ''
    o = {k: v for k, v in t.items() if k not in AN['ra_soat_dong']}
    return {'gia_tri': {k: v for k, v in o.items() if k in cot}, 'may': {k: v for k, v in o.items() if k not in cot},
            'trang_thai': trang_thai, 'ghi_chu': ghi_chu}
