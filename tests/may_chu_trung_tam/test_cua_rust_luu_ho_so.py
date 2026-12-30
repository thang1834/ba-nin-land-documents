"""Lưu vào hồ sơ đơn ĐKĐĐ qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/nhap_don_ho_so.rs): POST /dia-ban/{id}/nhap-don/luu-ho-so — đơn
đã lưu ghi thẳng vào phiên ddk_<thôn> (hồ sơ + hai PDF, dòng Biểu 01 "Đã kiểm" ở mọi bảng đang dùng, hồ sơ quét đơn ĐKĐĐ, manifest +
tổng kết, hẹn ghi sổ nền), đơn thành Đã chuyển.

Cùng cách so với test_cua_rust_nhap_don_luu.py: mỗi ca gieo lại CSDL + kho tệp (PDF thật dựng bằng pypdf) + thư mục phiên đơn, gọi thẳng
Python rồi qua cửa, so mã, header, thân từng byte, ảnh chụp mọi bảng (kể cả bộ đếm id, lịch sử, nhật ký, sự kiện, việc ghi sổ nền), thư
mục phiên đơn và kho tệp trên đĩa. Ca bản Rust nhường có mong = 'python'. Bỏ qua khi chưa dựng nhị phân banin-may-chu."""

import hashlib
import io
import json

import httpx
import pytest
from pypdf import PdfWriter

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

from . import so_cua
from .test_cua_rust import Cua
from .test_cua_rust_ghi import GIO, _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap_don import NGAY, S, TAO_LUC, may_nd  # noqa: F401 — fixture dùng chung
from .test_cua_rust_nhap_don_giay import DAT_O, NN1, NNN
from .test_cua_rust_nhap_don_word_phien import _gieo_wp, _thu_muc_phien

TUYEN = {('POST', '/api/v1/dia-ban/{id}/nhap-don/luu-ho-so')}
L = '/api/v1/dia-ban/{db0}/nhap-don/luu-ho-so'


def _pdf(*co):
    w = PdfWriter()
    for rong, cao in co:
        w.add_blank_page(rong, cao)
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def _count_sai():
    """PDF một trang mà /Count của gốc cây trang ghi 2 (cùng độ dài — bảng xref vẫn đúng)."""
    b = _pdf((595, 842))
    assert b.count(b'/Count 1') == 1
    return b.replace(b'/Count 1', b'/Count 2')


PDF = {'don': _pdf((595, 842)), 'gt': _pdf((300, 190), (300, 190)), 'nn1': _pdf((590, 840)), 'nnn': _pdf((600, 800), (600, 800)),
       'hong': b'%PDF-1.4\n hong', 'count': _count_sai()}
SP = {k: hashlib.sha256(v).hexdigest() for k, v in PDF.items()}


def _khoa(ma):
    return TN.error()[0].dossier_code_key(ma)


def _gieo_hs(m, sua=None):
    """_gieo_wp + PDF đơn / GT trong kho, đơn đã lưu có form.than (đất ở, NN một thửa, NN nhiều thửa…), sổ theo dõi có thửa của đơn (khớp
    chủ, lệch chủ, dòng Hồ sơ OCR), phiên / việc cho các ca 409 / 423. `sua(p, c)`: đổi thêm trước commit (phiên ddk đã có dòng…)."""
    c = _gieo_wp(m)
    with sessionmaker_(m) as p:
        db0, nv = c['db0'], c['id_nv']
        tep = {}
        for k, b in PDF.items():
            t = M.FileRecord(sha256=SP[k], co=len(b))
            p.add(t)
            p.flush()
            tep[k] = t.id
            (f := m.kho / SP[k][:2] / SP[k][2:4] / SP[k]).parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b)
        mat = p.query(M.FileRecord.id).filter(M.FileRecord.sha256 == S['mat']).scalar()

        def don(k, ma, than, thon='Alpha', pdf='don', gt='gt', **kw):
            d = M.RegistrationForm(**{'dia_ban_id': db0, 'ngay_luu': NGAY, 'nguoi_dung_id': nv, 'thon': thon, 'tao_luc': TAO_LUC, 'nguon': 'may_tinh',
                             'ma_khach': 'h-' + k, 'ma': ma, 'khoa_ma': _khoa(ma), 'mau': str(than.get('mau', '')),
                             'form': {'than': than, 'o_nhap': {'ho_ten': 'x'}, **kw.pop('form', {})},
                             'tep_don_id': tep[pdf] if pdf else None, 'tep_cccd_id': tep[gt] if gt else None, **kw})
            p.add(d)
            p.flush()
            c['h_' + k] = d.id
        don('dat_o', 'CHUACOGIAY_07519_1_7', DAT_O)
        don('nn1', 'CHUACOGIAY_07519_2_9', NN1, thon='Beta', pdf='nn1', gt=None)
        don('nnn', 'CHUACOGIAY_07519_1_1', NNN, pdf='nnn', form={'cccd': {'so': '9', 'ho_ten': 'Giữ'}})
        don('giu_the', 'CHUACOGIAY_07519_4_4', {**DAT_O, 'du_lieu': {**DAT_O['du_lieu'], 'to': '4', 'thua': '4'}},
            form={'cccd': {'so': '001090000001', 'ho_ten': 'Tên Giữ', 'ngay_sinh': '03/04/1985', 'gioi_tinh': 'Nữ', 'dia_chi': 'Xóm Giữ',
                           'nguon': 'qr'}})
        don('ocr', 'BB 009', DAT_O)
        don('quet', 'CHUACOGIAY_07519_5_5', DAT_O)
        don('dang_ocr', 'CHUACOGIAY_07519_6_6', DAT_O, thon='Gamma')
        don('ep', 'CHUACOGIAY_07519_6_7', DAT_O, thon='Delta')
        don('thon_sai', 'CHUACOGIAY_07519_6_8', DAT_O, thon='A/B')
        don('chua_tep', 'CHUACOGIAY_07519_6_9', DAT_O, pdf=None)
        don('khong_form', 'CHUACOGIAY_07519_7_1', {})
        don('mau_so', 'CHUACOGIAY_07519_7_2', {'mau': 5, 'du_lieu': {}})
        don('mau_sai', 'CHUACOGIAY_07519_7_3', {'mau': 'khong_co', 'du_lieu': {}})
        don('ngay_sai', 'CHUACOGIAY_07519_7_4', {**DAT_O, 'du_lieu': {**DAT_O['du_lieu'], 'thoi_diem_ngay': '2000-13-40'}})
        don('hong', 'CHUACOGIAY_07519_8_1', DAT_O, pdf='hong', gt=None)
        don('count', 'CHUACOGIAY_07519_8_2', DAT_O, pdf='count', gt=None)
        don('the_mat', 'CHUACOGIAY_07519_8_3', DAT_O, tep_truoc_id=mat)
        don('chung', 'CHUACOGIAY_07519_8_4', {**DAT_O, 'du_lieu': {**DAT_O['du_lieu'], 'chung_quyen': {'nguoi': []}}})
        # sổ theo dõi: thửa 1-7 khớp chủ (tờ viết '01' — khóa bỏ số 0 đầu), 2-9 lệch chủ (dòng sau cùng khóa không tính), 3-5a chỉ ở
        # sheet HỒ SƠ OCR (không đối chiếu), 1-1 ô chủ là mã lỗi
        p.add_all([M.ParcelTracking(dia_ban_id=db0, tab=tab, ma_to_thua=ma, thu_tu=10 + i, gia_tri=gt, khoa_tim='', da_nop_gcn=False,
                                 da_nop_don=False) for i, (tab, ma, gt) in enumerate((
                                     ('THEO DÕI', '1_7', {'Số tờ bản đồ': '01', 'Số thứ tự thửa đất': '7', 'Chủ sử dụng xác minh': ' NGUYỄN  VĂN A '}),
                                     ('THEO DÕI', '2_9', {'Số tờ bản đồ': '2', 'Số thứ tự thửa đất': '9', 'Chủ sử dụng xác minh': 'Người Khác'}),
                                     ('THEO DÕI', '2_9b', {'Số tờ bản đồ': '2', 'Số thứ tự thửa đất': '09', 'Chủ sử dụng xác minh': 'Trần Thị B'}),
                                     ('HỒ SƠ OCR', '3_5a', {'Số tờ bản đồ': '3', 'Số thứ tự thửa đất': '5a', 'Sheet nguồn': 'Hồ sơ OCR',
                                                           'Chủ sử dụng xác minh': 'Lê Văn C'}),
                                     ('THEO DÕI', '1_1b', {'Số tờ bản đồ': '1', 'Số thứ tự thửa đất': '1', 'Chủ sử dụng xác minh': '#N/A',
                                                         'Ghi chú': '=1+1'})))])
        # 409 trùng mã: hồ sơ quét đơn ĐKĐĐ cùng mã (khác hoa / thường) ở thôn khác; 409 dang_ocr: máy thợ đang OCR phiên ddk_gamma;
        # 423: phiên ddk_delta có việc Ép chạy lại còn chờ
        p.add(M.ScannedDossier(dia_ban_id=db0, loai='ddk', don_vi='Beta', duong='chuacogiay_07519_5_5/x.pdf', tep_id=tep['gt']))
        p.add(M.Job(dia_ban_id=db0, loai='ocr', khoa_trung='ocr:ddk_gamma', trang_thai='dang_lam', tham_so={}))
        p.add(M.OcrSession(dia_ban_id=db0, ma='ddk_delta'))
        p.add(M.Job(dia_ban_id=db0, loai='ocr', khoa_trung='ocr:ddk_delta', trang_thai='cho', tham_so={'ghi_de': True}))
        p.flush()
        if sua:
            sua(p, c)
        p.commit()
    return c


def _phien_co_san(p, c):
    """Phiên ddk_alpha đã có: dòng cũ cùng mã (ID #3, Loại bỏ) ở bảng chính, bảng phụ, bảng đã cất; manifest / tổng kết của lần trước
    (hồ sơ lỗi cùng mã, OCR lại, số đếm model)."""
    db0 = c['db0']
    mf = {'dot': 'ddk_alpha', 'dia_ban': 'bac_ninh/cam_ly', 'don_vi': 'Alpha', 'nguon': 'dau_vao/bieu_mau_da_ky/Alpha', 'thu_muc': 'x',
          'thoi_gian': '2026-11-01T08:00:00', 'moi_truong': {'may': 'A'},
          'files': [{'ten_file': 'CHUACOGIAY_07519_9_9 - GCN.pdf', 'duong_dan': 'CHUACOGIAY_07519_9_9/CHUACOGIAY_07519_9_9 - GCN.pdf',
                     'sha256': 'a' * 64, 'kich_thuoc': 10, 'ma_ho_so': 'CHUACOGIAY_07519_9_9', 'loai': 'GCN', 'ghi_chu_ten': '',
                     'so_trang': 1, 'trang_thai': 'ok', 'ly_do': '', 'canh_bao': []}],
          'lan_chay': [{'thoi_gian': '2026-11-01T08:00:00'}]}
    tk = {'dot': 'ddk_alpha', 'dong_sau_tach': 3, 'du_CDIJ': 1, 'can_bo_sung': 2, 'dong_co_van_de': 2, 'trang_ok': 4, 'ocr_tong_giay': 30,
          'ocr_bat_dau': '2026-11-01T08:00:00', 'ho_so_loi': {'CHUACOGIAY_07519_1_7': 'lỗi cũ', 'KHAC': 'x'},
          'ho_so_chua_xong': {'Y': 3}, 'ocr_lai': {'X': {'lan': 1}, 'Z': 2}, 'llm': {'goi': 2, 'giay': 1.5}, 'lan_chay': [{'a': 1}]}
    po = M.OcrSession(dia_ban_id=db0, ma='ddk_alpha', manifest=mf, tong_ket=tk)
    p.add(po)
    p.flush()
    for bang, ma_dong, ma, tt in (('ra_soat.xlsx', 'CHUACOGIAY_07519_1_7#3', 'CHUACOGIAY_07519_1_7', 'Loại bỏ'),
                                  ('ra_soat.xlsx', 'CHUACOGIAY_07519_9_9#1', 'CHUACOGIAY_07519_9_9', 'Chưa kiểm'),
                                  ('ra_soat_moi_20261120_080000.xlsx', 'chuacogiay_07519_1_7#2', 'chuacogiay_07519_1_7', 'Đã kiểm'),
                                  ('ra_soat_cu_20261101_000000.xlsx', 'CHUACOGIAY_07519_1_7#9', 'CHUACOGIAY_07519_1_7', 'Chưa kiểm')):
        p.add(M.ReviewRow(phien_ocr_id=po.id, bang=bang, ma_dong=ma_dong, ma_ho_so=ma, trang_thai=tt, ghi_chu='', gia_tri={'C': ma}, may={}))


def _hen_dang_cho(p, c):
    """_phien_co_san + việc ghi sổ nền của bảng chính còn chờ: lần lưu này dời giờ chạy (không thêm việc)."""
    _phien_co_san(p, c)
    po = p.query(M.OcrSession).filter(M.OcrSession.ma == 'ddk_alpha').one()
    p.add(M.Job(dia_ban_id=c['db0'], loai='cap_nhat_so', khoa_trung=f'so_nen:{po.id}:ra_soat.xlsx', trang_thai='cho', phien_ocr_id=po.id,
                 tham_so={'bang': 'ra_soat.xlsx'}))


def _khong_so(p, c):
    p.query(M.ParcelTracking).delete()


def _so_kieu_so(p, c):
    """Dòng sổ của thửa 1-7 ghi tờ là số (không phải chữ): lượt ghi / đọc xlsx của bản Python đổi kiểu — bản Rust nhường."""
    p.add(M.ParcelTracking(dia_ban_id=c['db0'], tab='THEO DÕI', ma_to_thua='1_7c', thu_tu=1, gia_tri={'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': '7'},
                        khoa_tim='', da_nop_gcn=False, da_nop_don=False))


B = {'id': '{h_dat_o}', 'phien_ban': 1}
# (tên, người gọi, đường dẫn, thân, đổi thêm khi gieo, mã mong, bên trả lời)
CA = [
    ('dat_o_the_qr', 'nv', L, {**B, 'don_id': '{mo_xong}'}, None, 200, 'rust'),
    ('dat_o_khong_the', 'nv', L, B, None, 200, 'rust'),
    ('dat_o_admin', 'admin', L, {**B, 'don_id': '{mo_xong}'}, None, 200, 'rust'),
    ('dat_o_khong_so', 'nv', L, {**B, 'don_id': '{mo_xong}'}, _khong_so, 200, 'rust'),
    ('dat_o_phien_co_san', 'nv3', L, {**B, 'don_id': '{mo_xong}'}, _phien_co_san, 200, 'rust'),
    ('dat_o_hen_so_dang_cho', 'nv', L, B, _hen_dang_cho, 200, 'rust'),
    ('nn1_lech_so', 'nv', L, {'id': '{h_nn1}', 'phien_ban': 1, 'don_id': '{mo_dong}'}, None, 200, 'rust'),
    ('nnn_hai_thua', 'nv', L, {'id': '{h_nnn}', 'phien_ban': 1, 'don_id': '{mo_nv3}'}, None, 200, 'rust'),
    ('giu_the_da_doc', 'nv', L, {'id': '{h_giu_the}', 'phien_ban': 1, 'don_id': '{mo_rong}'}, None, 200, 'rust'),
    ('khong_co', 'nv', L, {'id': '999999', 'phien_ban': 1}, None, 404, 'rust'),
    ('dia_ban_khac', 'admin', '/api/v1/dia-ban/{db1}/nhap-don/luu-ho-so', B, None, 404, 'rust'),
    ('khong_dia_ban', 'admin', '/api/v1/dia-ban/999999/nhap-don/luu-ho-so', B, None, 404, 'rust'),
    ('da_huy', 'nv', L, {'id': '{w_huy}', 'phien_ban': 1}, None, 409, 'rust'),
    ('da_chuyen', 'nv', L, {'id': '{don_ch}', 'phien_ban': 1}, None, 409, 'rust'),
    ('du_lieu_doi', 'nv', L, {**B, 'phien_ban': 4}, None, 409, 'rust'),
    ('trung_ma_da_ocr', 'nv', L, {'id': '{h_ocr}', 'phien_ban': 1}, None, 409, 'rust'),
    ('trung_ma_ho_so_quet', 'nv', L, {'id': '{h_quet}', 'phien_ban': 1}, None, 409, 'rust'),
    ('dang_ocr', 'nv', L, {'id': '{h_dang_ocr}', 'phien_ban': 1}, None, 409, 'rust'),
    ('ep_chay_lai', 'nv', L, {'id': '{h_ep}', 'phien_ban': 1}, None, 423, 'rust'),
    ('thon_sai', 'nv', L, {'id': '{h_thon_sai}', 'phien_ban': 1}, None, 422, 'rust'),
    ('chua_co_tep', 'nv', L, {'id': '{h_chua_tep}', 'phien_ban': 1}, None, 422, 'rust'),
    ('khong_co_form', 'nv', L, {'id': '{h_khong_form}', 'phien_ban': 1}, None, 422, 'rust'),
    ('form_mau_so', 'nv', L, {'id': '{h_mau_so}', 'phien_ban': 1}, None, 422, 'rust'),
    ('form_mau_sai', 'nv', L, {'id': '{h_mau_sai}', 'phien_ban': 1}, None, 422, 'rust'),
    ('form_ngay_sai', 'nv', L, {'id': '{h_ngay_sai}', 'phien_ban': 1}, None, 422, 'rust'),
    ('id_chu', 'nv', L, {'id': 'abc', 'phien_ban': 1}, None, 422, 'rust'),
    ('thieu_than', 'nv', L, {'id': '{h_dat_o}'}, None, 422, 'rust'),
    ('don_id_sai', 'nv', L, {**B, 'don_id': 'x1'}, None, 422, 'rust'),
    ('chi_xem', 'xem', L, B, None, 403, 'rust'),
    ('khong_quyen', 'nv2', L, B, None, 403, 'rust'),
    # nhường Python: PDF lopdf không đọc / đếm khác, đơn đang mở còn ảnh phải xử lý, thẻ phải đọc lại bằng OCR, đơn chung quyền
    ('pdf_hong', 'nv', L, {'id': '{h_hong}', 'phien_ban': 1}, None, None, 'python'),
    ('pdf_count_sai', 'nv', L, {'id': '{h_count}', 'phien_ban': 1}, None, None, 'python'),
    ('don_chua_xu_ly', 'nv', L, {**B, 'don_id': '{mo_chua}'}, None, 200, 'python'),
    ('the_phai_doc_lai', 'nv', L, {'id': '{h_the_mat}', 'phien_ban': 1}, None, 200, 'python'),
    ('chung_quyen', 'nv', L, {'id': '{h_chung}', 'phien_ban': 1}, None, None, 'python'),
    ('so_tho_la_so', 'nv', L, B, _so_kieu_so, 200, 'python'),
]


def _thay(v, c):
    if isinstance(v, str):
        return v.format(**c) if '{' in v else v
    if isinstance(v, dict):
        return {k: _thay(x, c) for k, x in v.items()}
    return v


def _kho(m):
    return {f.relative_to(m.kho).as_posix(): f.read_bytes() for f in sorted(m.kho.rglob('*')) if f.is_file()}


def _chay(m, kh, ai, duong, than, sua, headers=None, lan=1):
    c = _gieo_hs(m, sua)
    ra = [kh.post(duong.format(**c), headers={**c['h'][ai], **(headers or {})}, json=_thay(than, c)) for _ in range(lan)]
    return ra, _anh(m), _thu_muc_phien(m), _kho(m)


@pytest.mark.parametrize('ten, ai, duong, than, sua, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nd, ten, ai, duong, than, sua, ma, ben):  # noqa: F811
    (a,), anh_a, tm_a, kho_a = _chay(may_nd, may_nd.py, ai, duong, than, sua)
    (b,), anh_b, tm_b, kho_b = _chay(may_nd, may_nd.rs, ai, duong, than, sua)
    assert b.headers.get('x-banin-cua', 'python') == ben and (ma is None or b.status_code == ma), (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:600], b.text[:600])     # từng byte, trừ các giờ
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert tm_a == tm_b, (sorted(tm_a), sorted(tm_b))
    assert kho_a == kho_b, (sorted(set(kho_a) ^ set(kho_b)))


def test_gui_lai_cung_khoa(may_nd):  # noqa: F811
    """Idempotency-Key: lần gửi lại trả đúng phản hồi lần đầu (không ghi lần hai) — như bản Python."""
    h = {'Idempotency-Key': 'k-luu-ho-so'}
    (a1, a2), anh_a, tm_a, kho_a = _chay(may_nd, may_nd.py, 'nv', L, {**B, 'don_id': '{mo_xong}'}, None, h, lan=2)
    (b1, b2), anh_b, tm_b, kho_b = _chay(may_nd, may_nd.rs, 'nv', L, {**B, 'don_id': '{mo_xong}'}, None, h, lan=2)
    assert (b1.status_code, b1.headers.get('x-banin-cua')) == (200, 'rust'), b1.text[:300]
    assert b2.headers.get('idempotent-replayed') == 'true' and b2.headers.get('x-banin-cua') == 'rust'
    for a, b in ((a1, b1), (a2, b2)):
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert (tm_a, kho_a) == (tm_b, kho_b)


def test_ghi_dung_phien_ddk(may_nd):  # noqa: F811
    """Qua cửa: phiên ddk_alpha có hồ sơ (JSON nguồn nhap_don, hai PDF), dòng Đã kiểm ở bảng chính + bảng phụ (ID đánh tiếp sau số lớn
    nhất của mọi bảng — kể cả bảng đã cất: #10), hồ sơ quét của thôn, việc ghi sổ nền; đơn Đã chuyển."""
    from sqlalchemy import select
    m = may_nd
    c = _gieo_hs(m, _phien_co_san)
    r = m.rs.post(L.format(**c), headers=c['h']['nv'], json={**_thay(B, c), 'don_id': str(c['mo_xong'])})
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text[:300]
    j = r.json()
    assert (j['trang_thai'], j['phien'], j['chuyen']['nguon']) == ('da_chuyen', {'phien': 'ddk_alpha', 'so_dong': 1}, 'nhap_don')
    with sessionmaker_(m) as p:
        po = p.execute(select(M.OcrSession).where(M.OcrSession.ma == 'ddk_alpha')).scalar_one()
        hs = p.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == po.id)).scalar_one()
        assert sorted(t.ten for t in p.execute(select(M.DossierFile).where(M.DossierFile.ho_so_id == hs.id)).scalars()) == [
            'CHUACOGIAY_07519_1_7 - GCN.pdf', 'CHUACOGIAY_07519_1_7 - GT.pdf']
        assert hs.ket_qua['nguon'] == 'nhap_don' and hs.ket_qua['id_dau'] == 10 and hs.ket_qua['khop_so'] == 1
        assert 'khớp sổ theo dõi' in hs.ket_qua['rows'][0]['_rel']
        dong = sorted((d.bang, d.ma_dong, d.trang_thai) for d in p.execute(select(M.ReviewRow).where(
            M.ReviewRow.phien_ocr_id == po.id, M.ReviewRow.trang_thai == 'Đã kiểm')).scalars())
        assert dong == [('ra_soat.xlsx', 'CHUACOGIAY_07519_1_7#10', 'Đã kiểm'),
                        ('ra_soat_moi_20261120_080000.xlsx', 'CHUACOGIAY_07519_1_7#10', 'Đã kiểm'),
                        ('ra_soat_moi_20261120_080000.xlsx', 'chuacogiay_07519_1_7#2', 'Đã kiểm')]
        assert po.tong_ket['ocr_lai'] == {'X': {'lan': 1}} and len(po.manifest['files']) == 3
        assert p.execute(select(M.Job).where(M.Job.loai == 'cap_nhat_so', M.Job.phien_ocr_id == po.id)).scalar_one()


@pytest.mark.parametrize('kieu', ['bien', 'tep'])
def test_may_chu_chon_dia_ban_thi_nhuong(may_nd, tmp_path, kieu):  # noqa: F811
    """config.LOCALITY của tiến trình Python (ghi vào tong_ket.dia_ban) khác None khi biến GTDD_DIA_BAN hay data/cau_hinh.json dưới
    GTDD_DATA_ROOT chọn một địa bàn: bản Rust không tự tính giá trị đó → nhường Python trước lệnh ghi đầu tiên (lỗi chưa tới bước ghi vẫn
    do bản Rust trả lời). Cửa thứ hai chạy với môi trường đó, trước cùng máy chủ Python."""
    m = may_nd
    bien = {**m.bien, 'BANIN_CUA_TAT': 'rust ghi *'}
    if kieu == 'bien':
        bien['GTDD_DIA_BAN'] = ' bac_ninh/cam_ly '
    else:
        (tmp_path / 'du_lieu' / 'data').mkdir(parents=True)
        (tmp_path / 'du_lieu' / 'data' / 'cau_hinh.json').write_text(json.dumps({'dia_ban': 'bac_ninh/cam_ly'}), encoding='utf-8')
        bien['GTDD_DATA_ROOT'] = str(tmp_path / 'du_lieu')
    cua = Cua(m.cong_py, bien, tmp_path / 'cua.log')
    kh = httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    try:
        c = _gieo_hs(m)
        r = kh.post(L.format(**c), headers=c['h']['nv'], json=_thay(B, c))
        assert r.status_code == 200 and r.headers.get('x-banin-cua', 'python') == 'python', r.text[:300]
        r = kh.post(L.format(**c), headers=c['h']['nv'], json={'id': '999999', 'phien_ban': 1})
        assert r.status_code == 404 and r.headers.get('x-banin-cua') == 'rust', r.text[:300]
    finally:
        kh.close()
        cua.dong()


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Tuyến của file này có dòng trong BANG của cửa và ít nhất một ca bản Rust trả lời thành công."""
    import re
    from pathlib import Path
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {('POST', d.replace('{db0}', '{id}')) for _, _, d, _, _, ma, ben in CA if ben == 'rust' and ma and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
