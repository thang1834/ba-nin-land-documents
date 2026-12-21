"""Kiểm trùng xuyên trang (28/11/2026 — docs/ke-hoach-cai-thien.md CN-5): POST /api/v1/dia-ban/{id}/kiem-trung (thân JSON; GET ?ma=&to_thua= không nhận cccd — routers/kiem_trung.py).
Một mã GCN / một tờ–thửa / một số CCCD → những nơi CÙNG địa bàn đã có đúng khóa đó ở trang khác, kèm khóa để mở bản kia. Năm nhóm, mã nhóm là mã
trang của giao diện: Tiếp nhận hồ sơ (`tiep_nhan`, chỉ theo mã), Nhập đơn đăng ký (`nhap_don`: mã, tờ–thửa, CCCD), Rà soát OCR (`ra_soat_ocr`: mã hồ sơ /
ô C, tờ–thửa V/W hoặc T/U, ô I), Sổ theo dõi (`so_theo_doi`: mã hồ sơ GCN/GT / mã đơn, tờ–thửa; sổ không giữ số CCCD), danh sách đã làm / Biểu 1
(`da_lam`: mã, tờ–thửa). Chỉ đọc; dựa trên cách của trung_tam/tim.py (tìm toàn cục) nhưng KHỚP ĐỦ khóa, không khớp một phần.

- `ma`: chuẩn hóa như config.khoa_ma_ho_so, so bỏ khoảng trắng. `to_thua`: "12/45", "12-45", "tờ 12 thửa 45"… như tim.doan_kieu.
- `cccd`: chỉ khớp ĐỦ số (9 số CMND hoặc 12 số CCCD, bỏ khoảng trắng / dấu chấm / gạch), không khớp một phần. Mỗi lượt hỏi theo CCCD ghi MỘT dòng nhật ký
  (`tim_cccd`) — số chỉ ghi bốn số cuối, không lưu cả số vào nhật ký.
- Hồ sơ / đơn đã hủy không tính. Mỗi nhóm tối đa SO_MOI_NHOM kết quả + cờ `con_nua`. `bo_qua_don` / `bo_qua_tn`: id đơn / hồ sơ tiếp nhận đang mở (khỏi
  tự báo trùng với chính nó)."""

import re

from sqlalchemy import Text, any_, cast, func, literal, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, JSONPATH
from sqlalchemy.exc import OperationalError

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam import tim as TIM
from trung_tam.loi import qua_tai

NHOM = ('tiep_nhan', 'nhap_don', 'ra_soat_ocr', 'so_theo_doi', 'da_lam')
SO_MOI_NHOM = TIM.SO_MOI_NHOM
HAN_TRUY_VAN = '3s'  # statement_timeout của giao dịch tuyến (jsonb_path_exists / ô JSON của rà soát không có chỉ mục): quá hạn → 503 qua_tai
_CCCD = re.compile(r'\d{9}|\d{12}')
# số CCCD trên đơn: đơn làm ở trang Nhập đơn (form.than.du_lieu.cccd; đơn nhiều người: cac_nguoi[*]) / điện thoại (form.form.idNumber) / kết quả đọc thẻ (form.cccd.so)
_KHOA_CCCD = ('cccd', 'idNumber')                 # khóa JSON chứa số CCCD ở bất kỳ tầng nào của form


class KhoaSai(ValueError):
    """Khóa gửi lên không dùng được (tờ–thửa không đọc ra, CCCD không đủ số) — tuyến trả 422 kèm tên tham số."""

    def __init__(self, truong, thong_bao):
        super().__init__(thong_bao)
        self.truong, self.thong_bao = truong, thong_bao


def chuan_khoa(ma, to_thua, cccd):
    """(ma, to_thua, cccd) chuỗi gửi lên (trống = không hỏi) → {'ma': khóa bỏ khoảng trắng, 'to_thua': (tờ, thửa), 'cccd': đủ số}; không hỏi gì → KhoaSai."""
    khoa = {}
    ma = ' '.join((ma or '').split())
    if ma:
        k = TIM._cfg().khoa_ma_ho_so(ma).replace(' ', '')
        if not k:
            raise KhoaSai('ma', 'Mã hồ sơ không đọc được.')
        khoa['ma'] = k
    tt = ' '.join((to_thua or '').split())
    if tt:
        m = TIM._TO_THUA.fullmatch(' '.join(TIM._cfg().khong_dau(tt).split()))
        if not m:
            raise KhoaSai('to_thua', 'Tờ–thửa gõ dạng 12/45.')
        khoa['to_thua'] = (m.group(1), m.group(2))
    so = re.sub(r'[\s.\-]', '', cccd or '')
    if so:
        if not _CCCD.fullmatch(so):
            raise KhoaSai('cccd', 'Số CCCD phải đủ 12 số (CMND 9 số).')
        khoa['cccd'] = so
    if not khoa:
        raise KhoaSai('ma', 'Cho ít nhất một trong mã hồ sơ, tờ–thửa, số CCCD.')
    return khoa


def che_cccd(so):
    return '*' * (len(so) - 4) + so[-4:]


def _gop(kq):
    """{kiểu: [(khóa dòng, dict)]} → ([{…, 'khop': [kiểu…]}] tối đa SO_MOI_NHOM theo thứ tự gặp, còn nữa)."""
    gop = {}
    for kieu, ds in kq.items():
        for k, d in ds:
            gop.setdefault(k, {**d, 'khop': []})['khop'].append(kieu)
    ds = list(gop.values())
    return ds[:SO_MOI_NHOM], len(ds) > SO_MOI_NHOM


def _tiep_nhan(phien, db_id, khoa, bo_qua):
    if 'ma' not in khoa:
        return {}
    T = M.TnHoSo
    dk = [T.dia_ban_id == db_id, T.trang_thai != 'huy', TIM._gon(T.khoa_ma) == khoa['ma']]
    if bo_qua.get('tn'):
        dk.append(T.id != bo_qua['tn'])
    hang = phien.execute(select(T.id, T.ngay, T.ma, T.thon, T.trang_thai).where(*dk).order_by(T.ngay.desc(), T.id.desc()).limit(SO_MOI_NHOM + 1)).all()
    return {'ma': [(h.id, {'id': h.id, 'ngay': h.ngay.isoformat(), 'nhan': h.ma or '',
                           'phu': TIM._noi(TIM._ngay(h.ngay), h.thon, TIM.TT_TIEP_NHAN.get(h.trang_thai))}) for h in hang]}


def _nhap_don(phien, db_id, khoa, bo_qua):
    D = M.DonDkdd
    co = {}
    if 'ma' in khoa:
        co['ma'] = TIM._gon(D.khoa_ma) == khoa['ma']
    if 'to_thua' in khoa:
        to, thua = khoa['to_thua']
        bien = {'t': to, 'n': thua, 'tn': int(to) if to.isdigit() else to, 'nn': int(thua) if thua.isdigit() else thua}
        co['to_thua'] = func.jsonb_path_exists(D.form, TIM._DUONG_THUA, literal(bien, JSONB))
    if 'cccd' in khoa:
        # số lưu có thể có khoảng trắng / chấm / gạch giữa các chữ số: so bằng like_regex dựng từ chính các chữ số (đã kiểm \d{9}|\d{12})
        mau = '^\\\\s*' + '[\\\\s.-]*'.join(khoa['cccd']) + '\\\\s*$'
        co['cccd'] = or_(*(func.jsonb_path_exists(D.form, cast(literal(f'$.**.{k} ? (@ like_regex "{mau}")'), JSONPATH)) for k in _KHOA_CCCD),
                         func.jsonb_path_exists(D.form, cast(literal(f'$.cccd.so ? (@ like_regex "{mau}")'), JSONPATH)))
    kq = {}
    for kieu, dk in co.items():
        w = [D.dia_ban_id == db_id, D.trang_thai != 'huy', dk]
        if bo_qua.get('don'):
            w.append(D.id != bo_qua['don'])
        hang = phien.execute(select(D.id, D.ma, D.ho_ten, D.thon, D.ngay_luu, D.trang_thai).where(*w)
                             .order_by(D.ngay_luu.desc(), D.id.desc()).limit(SO_MOI_NHOM + 1)).all()
        kq[kieu] = [(d.id, {'id': d.id, 'nhan': d.ho_ten or d.ma, 'phu': TIM._noi(d.ma if d.ho_ten else '', d.thon, TIM._ngay(d.ngay_luu),
                                                                              TIM.TT_DON.get(d.trang_thai))}) for d in hang]
    return kq


def _ra_soat(phien, db_id, khoa, bo_qua):
    R, P = M.RaSoatDong, M.PhienOcr
    o = lambda c: R.gia_tri[c].astext                                 # noqa: E731
    co = {}
    if 'ma' in khoa:
        co['ma'] = or_(TIM._gon(func.lower(R.ma_ho_so)) == khoa['ma'], TIM._gon(func.lower(o('C'))) == khoa['ma'])
    if 'to_thua' in khoa:
        to, thua = TIM._so(khoa['to_thua'][0]), TIM._so(khoa['to_thua'][1])
        co['to_thua'] = or_(*((TIM._so_sql(o(a)) == to) & (TIM._so_sql(o(b)) == thua) for a, b in (('V', 'W'), ('T', 'U'))))
    if 'cccd' in khoa:
        # ô I một số (có thể ngăn bằng khoảng trắng / chấm / gạch) hoặc nhiều số cách nhau bằng dấu không phải số: cả ô bỏ chữ không phải số == số, hoặc số đứng riêng một dãy chữ số
        co['cccd'] = or_((func.length(o('I')) <= 30) & (func.regexp_replace(o('I'), '[^0-9]', '', 'g') == khoa['cccd']),
                         o('I').op('~')(f'(^|[^0-9]){khoa["cccd"]}([^0-9]|$)'))
    cfg, kq = TIM._cfg(), {}
    for kieu, dk in co.items():
        hang = phien.execute(select(R.ma_dong, R.bang, R.ma_ho_so, R.trang_thai, o('H').label('h'), o('O').label('o'), P.ma.label('phien'),
                                    P.manifest['don_vi'].astext.label('don_vi'))
                             .join(P, P.id == R.phien_ocr_id).where(P.dia_ban_id == db_id, R.trang_thai != 'Loại bỏ', dk).order_by(P.id.desc(), R.id).limit(SO_MOI_NHOM + 1)).all()
        kq[kieu] = [((r.phien, r.bang, r.ma_dong), {'phien': r.phien, 'bang': r.bang, 'dong': r.ma_dong, 'nhan': r.h or r.o or r.ma_ho_so,
                                                    'phu': TIM._noi(r.ma_ho_so, cfg.ten_phien(r.phien, r.don_vi), r.trang_thai)}) for r in hang]
    return kq


def _so_theo_doi(phien, db_id, khoa, bo_qua):
    T = M.TheoDoiThua
    tio, _ = TD.loi()
    co = {}
    if 'ma' in khoa:
        # ô có thể ghi nhiều mã (ngăn bằng dấu phẩy / chấm phẩy / xuống dòng): tách từng mã, bỏ khoảng trắng, so đủ ngay trong SQL; lọc thô khoa_tim trước cho rẻ
        def ma_trong(cot):
            gon = func.regexp_replace(func.regexp_replace(func.lower(T.gia_tri[cot].astext), '[\\n\\r;]+', ',', 'g'), '[ \\t]', '', 'g')
            return literal(khoa['ma']) == any_(func.regexp_split_to_array(gon, ',', type_=ARRAY(Text)))
        co['ma'] = (TIM._gon(T.khoa_tim).contains(khoa['ma'], autoescape=True)) & or_(ma_trong('Hồ sơ GCN/GT'), ma_trong('Đơn ĐKĐĐ'))
    if 'to_thua' in khoa:
        k = BDT.loi()[0].ma_to_thua(*khoa['to_thua'])
        if k:
            co['to_thua'] = T.ma_to_thua == k
    kq = {}
    for kieu, dk in co.items():
        hang = phien.execute(select(T.tab, T.ma_to_thua, T.gia_tri['Số tờ bản đồ'].astext.label('to'), T.gia_tri['Số thứ tự thửa đất'].astext.label('thua'),
                                    T.gia_tri['Chủ sử dụng xác minh'].astext.label('xm'), T.gia_tri['Thông tin chủ'].astext.label('chu'))
                             .where(T.dia_ban_id == db_id, dk).order_by(T.tab.desc(), T.thu_tu, T.id).limit(SO_MOI_NHOM + 1)).all()
        kq[kieu] = [((r.tab, r.ma_to_thua), {'tab': r.tab, 'ma_to_thua': r.ma_to_thua, 'nhan': f'Tờ {r.to} thửa {r.thua}' if r.to and r.thua else r.ma_to_thua,
                                             'phu': TIM._noi(r.xm or r.chu, tio.TEN_SHEET.get(r.tab, r.tab))}) for r in hang]
    return kq


def _da_lam(phien, db_id, khoa, bo_qua):
    L = M.DaLamDong
    co = {}
    if 'ma' in khoa:
        co['ma'] = TIM._gon(L.khoa_ma) == khoa['ma']
    if 'to_thua' in khoa:
        k = SS.loi()[2].khoa_to_thua(*khoa['to_thua'])
        if k:
            co['to_thua'] = L.to_thua == k
    kq = {}
    for kieu, dk in co.items():
        hang = phien.execute(select(L.dong, L.ma, L.to_thua, L.chu).where(L.dia_ban_id == db_id, dk).order_by(L.dong).limit(SO_MOI_NHOM + 1)).all()
        kq[kieu] = [(h.dong, {'dong': h.dong, 'nhan': h.ma or h.to_thua or '', 'phu': TIM._noi(h.chu, f'dòng {h.dong}')}) for h in hang]
    return kq


_HAM = {'tiep_nhan': _tiep_nhan, 'nhap_don': _nhap_don, 'ra_soat_ocr': _ra_soat, 'so_theo_doi': _so_theo_doi, 'da_lam': _da_lam}


def kiem_trung(phien, ai, db_id, khoa, bo_qua=None):
    """→ {'khoa': {…, 'cccd': đã che}, 'nhom': [{'ma', 'ds', 'con_nua'}] theo NHOM}. Hỏi theo CCCD → ghi một dòng nhật ký `tim_cccd` (cùng giao dịch)."""
    nhom = []
    phien.execute(text("SELECT set_config('statement_timeout', :v, true)"), {'v': HAN_TRUY_VAN})     # hết giao dịch của tuyến là hết hiệu lực
    try:
        for ma in NHOM:
            ds, con = _gop(_HAM[ma](phien, db_id, khoa, bo_qua or {}))
            nhom.append({'ma': ma, 'ds': ds, 'con_nua': con})
    except OperationalError as e:
        if getattr(e.orig, 'sqlstate', None) != '57014':        # query_canceled: quá HAN_TRUY_VAN
            raise
        raise qua_tai() from None
    hien = {k: v for k, v in khoa.items() if k != 'cccd'}
    if 'cccd' in khoa:
        hien['cccd'] = che_cccd(khoa['cccd'])
        nhat_ky.ghi(phien, ai, 'tim_cccd', 'kiem_trung', hien['cccd'], sau={'so_cccd': hien['cccd'], 'so_ket_qua': sum(len(n['ds']) for n in nhom)}, dia_ban_id=db_id)
    if 'to_thua' in hien:
        hien['to_thua'] = list(hien['to_thua'])
    return {'khoa': hien, 'nhom': nhom}
