"""Hộp Lưu lên máy chủ và Sửa đơn đã lưu của trang Nhập đơn qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/nhap_don_luu.rs):
POST /dia-ban/{id}/nhap-don/mo-da-luu (đơn đã lưu thành đơn đang mở mới, chép ảnh đã xử lý vào phiên KhoDon) và POST …/nhap-don/dung-don
khi `chi_kiem` (mã hồ sơ, thôn, câu nhắc ảnh, đơn đã có cùng mã — dựng PDF vẫn ở Python).

Cùng cách so với test_cua_rust_nhap_don_word_phien.py: mỗi ca gieo lại CSDL + kho tệp + thư mục phiên đơn, gọi thẳng Python rồi qua cửa, so
mã, header, thân từng byte, ảnh chụp mọi bảng và thư mục phiên đơn trên đĩa. Ca bản Rust nhường có mong = 'python'. Bỏ qua khi chưa dựng
nhị phân banin-may-chu."""

import base64
import json

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import tiep_nhan as TN

from .test_cua_rust_ghi import _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap_don import NGAY, S, TAO_LUC, may_nd  # noqa: F401 — fixture dùng chung
from .test_cua_rust_nhap_don_giay import DAT_O, NNN
from .test_cua_rust_nhap_don_word_phien import ANH, SA, _gieo_wp, _thu_muc_phien

TUYEN = {('POST', '/api/v1/dia-ban/{id}/nhap-don/mo-da-luu'), ('POST', '/api/v1/dia-ban/{id}/nhap-don/dung-don')}
O_NHAP = {'mau': 'dat_o', 'ho_ten': ' Nguyễn \t Văn  A ', 'cccd': ' 001090000001 ', 'to': '1', 'thua': '7', 'loai': {'dat_o': ['ONT']}}


def _khoa(ma):
    return TN.error()[0].dossier_code_key(ma)


def _gieo_luu(m):
    """_gieo_wp + đơn đã lưu có ô nhập (form.o_nhap) cho Sửa đơn đã lưu, đơn cùng mã / mã đã OCR cho hộp Lưu, địa chỉ thôn Beta."""
    c = _gieo_wp(m)
    with sessionmaker_(m) as p:
        db0, nv = c['db0'], c['id_nv']
        tep = {sha: t for t, sha in p.query(M.FileRecord.id, M.FileRecord.sha256)}
        ky, truoc, sau = (tep[SA[k]] for k in ('ky', 'truoc', 'sau'))
        mat = tep[S['mat']]
        gt = tep[S['s1']]

        def don(k, ma, form, **kw):
            d = M.RegistrationForm(**{'dia_ban_id': db0, 'ngay_luu': NGAY, 'nguoi_dung_id': nv, 'thon': 'Alpha', 'tao_luc': TAO_LUC, 'nguon': 'may_tinh',
                             'ma_khach': 'l-' + k, 'ma': ma, 'khoa_ma': _khoa(ma), 'mau': 'dat_o', 'form': form, **kw})
            p.add(d)
            p.flush()
            c['l_' + k] = d.id
        don('anh', 'LA 001', {'o_nhap': O_NHAP, 'ngay_don': '2026-11-21'}, tep_chu_ky_id=ky, tep_truoc_id=truoc, tep_sau_id=sau)
        don('chuyen', 'LA 002', {'o_nhap': {'ho_ten': 'B', 'cccd': 123}}, trang_thai='da_chuyen')
        don('mot_mat', 'LA 003', {'o_nhap': {**O_NHAP, 'cccd': None, 'ho_ten': ''}, 'ngay_don': ''}, tep_truoc_id=truoc, tep_cccd_id=gt)
        don('gt', 'LA 004', {'o_nhap': O_NHAP}, tep_cccd_id=gt, tep_chu_ky_id=ky)
        don('dt', 'LA 005', {'form': {'template': 'dat_o', 'fullName': 'App'}})
        don('rong', 'LA 006', {'o_nhap': {}})
        don('mat', 'LA 007', {'o_nhap': O_NHAP}, tep_chu_ky_id=mat)
        don('ngay_la', 'LA 008', {'o_nhap': O_NHAP, 'ngay_don': '20261121'})
        don('ho_ten_la', 'LA 009', {'o_nhap': {'ho_ten': {'x': 1}}})
        don('form_rong', 'LA 010', {})
        don('o_ds', 'LA 011', {'o_nhap': [1]})
        # hộp Lưu: đơn cùng mã thửa 8 (có GT), mã thửa 9 đã OCR ở phiên ocr_cu, đơn đã hủy cùng mã thửa 6
        don('trung', 'CHUACOGIAY_07519_1_8', {}, tep_cccd_id=gt, ho_ten='Trùng Mã')
        don('huy_trung', 'CHUACOGIAY_07519_1_6', {}, trang_thai='huy')
        po = p.query(M.OcrSession).filter(M.OcrSession.dia_ban_id == db0, M.OcrSession.ma == 'ocr_cu').one()
        p.add(M.Dossier(phien_ocr_id=po.id, ma='CHUACOGIAY_07519_1_9'))
        c['dc_beta'] = RS.hamlet_address(p, p.get(M.Locality, db0))[1]
        # đơn đang mở ở địa bàn khác; địa bàn db3 có mã xã và danh sách thôn có tên rỗng (zip địa chỉ / thôn của bản Python lệch theo đó)
        mo1 = M.OpenForm(dia_ban_id=c['db1'], nguoi_dung_id=nv)
        p.add(mo1)
        p.get(M.Locality, c['db3']).ma_xa = '07520'
        p.add_all([M.Hamlet(dia_ban_id=c['db3'], ten=t, thu_tu=i) for i, t in enumerate(('', 'Xa', 'Ya'))])
        p.flush()
        c['mo_db1'] = mo1.id
        c['dc3_ya'] = RS.hamlet_address(p, p.get(M.Locality, c['db3']))[-1]
        p.commit()
    return c


L = '/api/v1/dia-ban/{db0}/nhap-don/mo-da-luu'
# mở đơn đã lưu: (tên, người gọi, đường dẫn, thân — '{khóa}' thay bằng id của ngữ cảnh, mã mong, bên trả lời)
CA_L = [
    ('l_anh', 'nv', L, {'id': '{l_anh}'}, 200, 'rust'),
    ('l_anh_nguoi_khac', 'nv3', L, {'id': '{l_anh}'}, 200, 'rust'),
    ('l_anh_admin', 'admin', L, {'id': '{l_anh}'}, 200, 'rust'),
    ('l_chuyen', 'nv', L, {'id': '{l_chuyen}'}, 200, 'rust'),
    ('l_mot_mat_co_gt', 'nv', L, {'id': '{l_mot_mat}'}, 200, 'rust'),
    ('l_rong', 'nv', L, {'id': '{l_rong}'}, 422, 'rust'),
    ('l_form_rong', 'nv', L, {'id': '{l_form_rong}'}, 422, 'rust'),
    ('l_o_ds', 'nv', L, {'id': '{l_o_ds}'}, 422, 'rust'),
    ('l_huy', 'nv', L, {'id': '{w_huy}'}, 409, 'rust'),
    ('l_khong_co', 'nv', L, {'id': '999999'}, 404, 'rust'),
    ('l_dia_ban_khac', 'admin', '/api/v1/dia-ban/{db1}/nhap-don/mo-da-luu', {'id': '{l_anh}'}, 404, 'rust'),
    ('l_id_chu', 'nv', L, {'id': 'abc'}, 422, 'rust'),
    ('l_id_rong', 'nv', L, {'id': ''}, 422, 'rust'),
    ('l_id_dai', 'nv', L, {'id': '1' * 19}, 422, 'rust'),
    ('l_thieu_id', 'nv', L, {}, 422, 'rust'),
    ('l_xem', 'xem', L, {'id': '{l_anh}'}, 403, 'rust'),
    ('l_khong_quyen', 'nv2', L, {'id': '{l_anh}'}, 403, 'rust'),
    ('l_gt_tach', 'nv', L, {'id': '{l_gt}'}, 200, 'python'),
    ('l_dien_thoai', 'nv', L, {'id': '{l_dt}'}, None, 'python'),
    ('l_anh_mat', 'nv', L, {'id': '{l_mat}'}, 200, 'python'),
    ('l_ngay_la', 'nv', L, {'id': '{l_ngay_la}'}, 200, 'python'),
    ('l_ho_ten_la', 'nv', L, {'id': '{l_ho_ten_la}'}, 200, 'python'),
]

D = '/api/v1/dia-ban/{db0}/nhap-don/dung-don'


def _don(mau=DAT_O, **du_lieu):
    return {**mau, 'du_lieu': {**mau['du_lieu'], **du_lieu}}


# hộp Lưu lên máy chủ: (tên, người gọi, đường dẫn, thân, mã mong, bên trả lời)
CA_D = [
    ('d_co_ban', 'nv', D, {**DAT_O, 'chi_kiem': True}, 200, 'rust'),
    ('d_thon_chon', 'nv', D, {**DAT_O, 'chi_kiem': True, 'thon': 'beta'}, 200, 'rust'),
    ('d_thon_theo_dia_chi', 'nv', D, {**_don(dia_chi_thua='{dc_beta}'), 'chi_kiem': True}, 200, 'rust'),
    ('d_thon_sai', 'nv', D, {**DAT_O, 'chi_kiem': True, 'thon': 'Gamma'}, 422, 'rust'),
    ('d_nnn', 'nv', D, {**NNN, 'chi_kiem': True}, 200, 'rust'),
    ('d_thieu_to', 'nv', D, {**_don(to=' '), 'chi_kiem': True}, 422, 'rust'),
    ('d_nnn_trong', 'nv', D, {'mau': 'nnN', 'du_lieu': {'cac_thua': [{'dia_chi': 'x'}]}, 'chi_kiem': True}, 422, 'rust'),
    ('d_ma_sai', 'nv', D, {**_don(thua='123456'), 'chi_kiem': True}, 422, 'rust'),
    ('d_mau_sai', 'nv', D, {'mau': 'khong_co', 'du_lieu': {}, 'chi_kiem': True}, 422, 'rust'),
    ('d_da_co', 'nv', D, {**_don(thua='8'), 'chi_kiem': True}, 200, 'rust'),
    ('d_da_co_sua_don_khac', 'nv', D, {**_don(thua='8'), 'chi_kiem': True, 'sua_id': '{l_anh}'}, 200, 'rust'),
    ('d_sua_chinh_no', 'nv', D, {**_don(thua='8'), 'chi_kiem': True, 'sua_id': '{l_trung}'}, 200, 'rust'),
    ('d_da_ocr', 'nv', D, {**_don(thua='9'), 'chi_kiem': True}, 200, 'rust'),
    ('d_huy_cung_ma', 'nv', D, {**_don(thua='6'), 'chi_kiem': True}, 200, 'rust'),
    ('d_sua_co_gt', 'nv', D, {**DAT_O, 'chi_kiem': True, 'sua_id': '{l_gt}'}, 200, 'rust'),
    ('d_sua_id_sai', 'nv', D, {**DAT_O, 'chi_kiem': True, 'sua_id': 'abc'}, 422, 'rust'),
    ('d_don_xong', 'nv', D, {**DAT_O, 'chi_kiem': True, 'don_id': '{mo_xong}'}, 200, 'rust'),
    ('d_don_mot_anh', 'nv', D, {**DAT_O, 'chi_kiem': True, 'don_id': '{mo_cu}', 'sua_id': '{l_gt}'}, 200, 'rust'),
    ('d_don_da_dong', 'nv', D, {**DAT_O, 'chi_kiem': True, 'don_id': '{mo_dong}'}, 200, 'rust'),
    ('d_don_sai', 'nv', D, {**DAT_O, 'chi_kiem': True, 'don_id': 'x1'}, 422, 'rust'),
    ('d_don_dia_ban_khac', 'nv', D, {**DAT_O, 'chi_kiem': True, 'don_id': '{mo_db1}'}, 200, 'rust'),
    ('d_don_nguoi_khac', 'nv', D, {**DAT_O, 'chi_kiem': True, 'don_id': '{mo_nv3}'}, 200, 'rust'),
    ('d_khong_ma_xa_khong_thon', 'admin', '/api/v1/dia-ban/{db2}/nhap-don/dung-don', {**DAT_O, 'chi_kiem': True}, 422, 'rust'),
    ('d_thon_ten_rong', 'admin', '/api/v1/dia-ban/{db3}/nhap-don/dung-don', {**_don(dia_chi_thua='{dc3_ya}'), 'chi_kiem': True}, 200, 'rust'),
    ('d_thon_ten_rong_chon', 'admin', '/api/v1/dia-ban/{db3}/nhap-don/dung-don', {**DAT_O, 'chi_kiem': True, 'thon': 'ya'}, 200, 'rust'),
    ('d_xem', 'xem', D, {**DAT_O, 'chi_kiem': True}, 403, 'rust'),
    ('d_khong_db', 'admin', '/api/v1/dia-ban/999999/nhap-don/dung-don', {**DAT_O, 'chi_kiem': True}, 404, 'rust'),
    ('d_thieu_mau', 'nv', D, {'du_lieu': {}, 'chi_kiem': True}, 422, 'rust'),
    ('d_don_chua_xu_ly', 'nv', D, {**DAT_O, 'chi_kiem': True, 'don_id': '{mo_chua}'}, 200, 'python'),
    ('d_chu_ky', 'nv', D, {**DAT_O, 'chi_kiem': True, 'chu_ky': base64.b64encode(ANH['ky']).decode()}, None, 'python'),
    ('d_chi_kiem_chu', 'nv', D, {**DAT_O, 'chi_kiem': 'yes'}, None, 'python'),
    ('d_chi_kiem_1', 'nv', D, {**DAT_O, 'chi_kiem': 1}, None, 'python'),
    ('d_chi_kiem_true_chu', 'nv', D, {**DAT_O, 'chi_kiem': 'true'}, None, 'python'),
    ('d_dung_pdf', 'nv', D, {**DAT_O, 'thon': 'Alpha'}, 200, 'rust'),
]


def _thay(v, c):
    if isinstance(v, str):
        return v.format(**c) if '{' in v else v
    if isinstance(v, dict):
        return {k: _thay(x, c) for k, x in v.items()}
    if isinstance(v, list):
        return [_thay(x, c) for x in v]
    return v


@pytest.mark.parametrize('ten, ai, duong, than, ma, ben', CA_L + CA_D, ids=[x[0] for x in CA_L + CA_D])
def test_nhu_python(may_nd, ten, ai, duong, than, ma, ben):  # noqa: F811
    ra = []
    for kh in (may_nd.py, may_nd.rs):
        c = _gieo_luu(may_nd)
        r = kh.post(duong.format(**c), headers=c['h'][ai], json=_thay(than, c))
        ra.append((r, _anh(may_nd), _thu_muc_phien(may_nd)))
    (a, anh_a, tm_a), (b, anh_b, tm_b) = ra
    assert b.headers.get('x-banin-cua', 'python') == ben and (ma is None or b.status_code == ma), (a.status_code, b.status_code, b.text[:300])
    bo = ('tep',) if ten == 'd_dung_pdf' else ()        # PDF Chromium in: mỗi lần một khác (so cấu trúc ở test_cua_rust_nhap_don_pdf)
    assert not (kq := _so_tra_loi(a, b, bo)), (kq, a.text[:300], b.text[:300])
    assert bo or a.content == b.content, (a.text[:300], b.text[:300])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert tm_a == tm_b, (sorted(tm_a), sorted(tm_b))


def test_mo_da_luu_chep_anh_vao_phien(may_nd):  # noqa: F811
    """Qua cửa: đơn đang mở mới có đủ ba ảnh đã xử lý (chép thẳng, kích thước thật), kết quả đọc thẻ lấy từ ô đã lưu."""
    m = may_nd
    c = _gieo_luu(m)
    r = m.rs.post(L.format(**c), headers=c['h']['nv'], json={'id': str(c['l_anh'])})
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text[:300]
    j = r.json()
    assert (j['ngay_don'], j['co_chu_ky'], j['tu_dien_thoai'], j['canh_bao']) == ('21/11/2026', True, False, [])
    ph = j['phien']
    assert (ph['du'], ph['dang_mo'], ph['cccd']['so'], ph['cccd']['ho_ten'], ph['cccd']['nguon']) == (True, True, '001090000001', 'Nguyễn Văn A', 'da_luu')
    tm = m.kho.parent / 'don_web' / '_don' / f"{int(ph['id']):016x}"
    assert (tm / 'chu_ky.png').read_bytes() == ANH['ky'] and (tm / 'truoc.jpg').read_bytes() == ANH['truoc']
    p = json.loads((tm / 'phien.json').read_text('utf-8'))
    assert list(p['anh']) == ['truoc', 'sau', 'chu_ky'] and p['rev'] == 3
    assert (p['anh']['truoc']['rong'], p['anh']['chu_ky']['cao'], p['anh']['chu_ky']['cat']) == (300, 40, False)


def test_mo_da_luu_nhuong_sau_khi_ghi(may_nd):  # noqa: F811
    """Thư mục phiên sót lại đúng id đơn đang mở sắp cấp (còn ảnh): bản Rust đã ghi don_mo / su_kien / nhat_ky rồi mới thấy → nhường; giao
    dịch bỏ sạch (bản Python thêm đúng một đơn đang mở, một sự kiện, một dòng nhật ký — ở id kế tiếp), thư mục sót giữ nguyên."""
    m = may_nd
    c = _gieo_luu(m)

    def dem(kn):
        return [kn.execute(text(q)).scalar() for q in (
            'SELECT count(*) FROM don_mo', "SELECT count(*) FROM su_kien WHERE doi_tuong = 'don_mo'",
            "SELECT count(*) FROM nhat_ky WHERE doi_tuong = 'don_mo'")]
    with m.engine.connect() as kn:
        tiep = kn.execute(text("SELECT last_value + CASE WHEN is_called THEN 1 ELSE 0 END FROM don_mo_id_seq")).scalar()
        truoc = dem(kn)
    tm = m.kho.parent / 'don_web' / '_don' / f'{tiep:016x}'
    tm.mkdir(parents=True, exist_ok=True)
    (tm / 'truoc.jpg').write_bytes(ANH['truoc'])
    goc = {'id': f'{tiep:016x}', 'tao_luc': '2026-11-20T08:00:00', 'rev': 1, 'cccd': {},
           'anh': {'truoc': {'tep': 'truoc.jpg', 'rong': 300, 'cao': 190, 'luc': '2026-11-20T08:00:01', 'cat': True}}}
    (tm / 'phien.json').write_text(json.dumps(goc, ensure_ascii=False, indent=1), encoding='utf-8')
    r = m.rs.post(L.format(**c), headers=c['h']['nv'], json={'id': str(c['l_anh'])})
    assert r.status_code == 200 and r.headers.get('x-banin-cua', 'python') == 'python', r.text[:300]
    assert int(r.json()['phien']['id']) > tiep
    with m.engine.connect() as kn:
        assert dem(kn) == [x + 1 for x in truoc]
        assert kn.execute(text('SELECT count(*) FROM don_mo WHERE id = :i'), {'i': tiep}).scalar() == 0
    assert json.loads((tm / 'phien.json').read_text('utf-8')) == goc and sorted(f.name for f in tm.iterdir()) == ['phien.json', 'truoc.jpg']


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Mỗi tuyến của file này có dòng trong BANG của cửa và ít nhất một ca bản Rust trả lời thành công."""
    import re
    from pathlib import Path
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {('POST', d.replace('{db0}', '{id}')) for _, _, d, _, ma, ben in CA_L + CA_D if ben == 'rust' and ma and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
