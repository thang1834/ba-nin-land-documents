"""Ba tuyến còn lại của trang Nhập đơn qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi: nhap_don_giay.rs `word_da_luu`, nhap_don_phien.rs,
nhap_don_phieu.rs): phiếu kê thửa trắng để in (POST /dia-ban/{id}/nhap-don/phieu-ke-thua → {html, ten_file}; Word / PDF của phiếu ở Python),
Xuất Word của một đơn đã lưu (GET /dia-ban/{id}/nhap-don/da-luu/{don}/word — dựng lại từ form.than + chữ ký / hai mặt thẻ đã lưu, nhật ký
`tai_ve` khi đơn của người khác) và lượt hỏi trạng thái phiên đơn (GET /dia-ban/{id}/nhap-don/phien?id= — bản Rust chỉ làm lượt không
phải xử lý ảnh: đọc phien.json của KhoDon).

Cùng cách so với test_cua_rust_nhap_don_giay.py: mỗi ca gieo lại CSDL + kho tệp + thư mục phiên đơn (dữ liệu của test_cua_rust_ghi_nhap_don,
thêm đơn có form và ảnh, đơn đang mở có phien.json), gọi thẳng Python rồi qua cửa, so mã, header, thân (Word: từng phần XML chuẩn hóa C14N
như tests/test_don_rust.py; JSON: từng byte) và ảnh chụp mọi bảng. Ca bản Rust nhường có mong = 'python'. Bỏ qua khi chưa dựng nhị phân
banin-may-chu."""

import hashlib
import io
import json
import os
import shutil
import time

import pytest
from PIL import Image

from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap_don import NGAY, S, TAO_LUC, _gieo_nd, may_nd  # noqa: F401 — fixture dùng chung
from .test_cua_rust_nhap_don_giay import DAT_O, NNN, _so_word

TUYEN = {('GET', '/api/v1/dia-ban/{id}/nhap-don/da-luu/{id}/word'), ('GET', '/api/v1/dia-ban/{id}/nhap-don/phien'),
         ('POST', '/api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua'), ('POST', '/api/v1/dia-ban/{id}/nhap-don/phien'),
         ('POST', '/api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/word')}


def _anh_byte(dang, co, mau):
    b = io.BytesIO()
    Image.new('RGBA' if dang == 'PNG' else 'RGB', co, mau).save(b, format=dang)
    return b.getvalue()


ANH = {'ky': _anh_byte('PNG', (120, 40), (0, 0, 0, 255)), 'truoc': _anh_byte('JPEG', (300, 190), (200, 30, 30)),
       'sau': _anh_byte('JPEG', (300, 190), (30, 30, 200))}
SA = {k: hashlib.sha256(v).hexdigest() for k, v in ANH.items()}


def _phien_json(m, id_, anh=None, cccd=None):
    """phien.json của KhoDon cho đơn đang mở `id_` (cùng dạng KhoDon._write_json)."""
    tm = m.kho.parent / 'don_web' / '_don' / f'{id_:016x}'
    tm.mkdir(parents=True, exist_ok=True)
    p = {'id': f'{id_:016x}', 'tao_luc': '2026-11-20T08:00:00', 'rev': 2, 'anh': anh or {}, 'cccd': cccd or {}}
    (tm / 'phien.json').write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding='utf-8')


def _goc(k):
    return {'tep_id': 1, 'sha256': SA[k], 'luc': '2026-11-20T08:00:00+07:00'}


def _kq(k, **kw):
    return {'sha256': SA[k], 'cat': k != 'ky', 'canh_bao': [], **kw}


def _gieo_wp(m):
    """_gieo_nd + ảnh chữ ký / hai mặt thẻ trong kho, đơn đã lưu có form.than (của nv: ảnh + ngày đơn; không ảnh; nhiều thửa; chung quyền;
    ngày đơn viết lạ; mẫu sai; ảnh không còn trên đĩa; đã hủy) và đơn đang mở có phien.json (xong, rỗng, cũ hơn, có lỗi, chưa xử lý, ảnh đã gỡ,
    chưa có phien.json, đã đóng)."""
    c = _gieo_nd(m)
    shutil.rmtree(m.kho.parent / 'don_web', ignore_errors=True)
    with sessionmaker_(m) as p:
        db0, nv, nv3 = c['db0'], c['id_nv'], p.query(M.User.id).filter(M.User.email == 'nv3@gmail.com').scalar()
        tep = {}
        for k, b in ANH.items():
            t = M.FileRecord(sha256=SA[k], co=len(b))
            p.add(t)
            p.flush()
            tep[k] = t.id
            (f := m.kho / SA[k][:2] / SA[k][2:4] / SA[k]).parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b)
        mat = p.query(M.FileRecord.id).filter(M.FileRecord.sha256 == S['mat']).scalar()

        def don(k, ma, than, **kw):
            d = M.RegistrationForm(**{'dia_ban_id': db0, 'ngay_luu': NGAY, 'nguoi_dung_id': nv, 'thon': 'Alpha', 'tao_luc': TAO_LUC, 'nguon': 'may_tinh',
                             'ma_khach': 'w-' + k, 'ma': ma, 'khoa_ma': ma.lower(), 'mau': than.get('mau', ''),
                             'form': {'than': than, 'o_nhap': {}, **kw.pop('form', {})}, **kw})
            p.add(d)
            p.flush()
            c['w_' + k] = d.id
        don('anh', 'WA 001', DAT_O, tep_chu_ky_id=tep['ky'], tep_truoc_id=tep['truoc'], tep_sau_id=tep['sau'], form={'ngay_don': '2026-11-21'})
        don('mot_mat', 'WA 002', {**DAT_O, 'du_lieu': {**DAT_O['du_lieu'], 'ho_ten': 'Một Mặt'}}, tep_truoc_id=tep['truoc'])
        don('khong_anh', 'WA 003', DAT_O)
        don('nnn', 'WA 004', NNN)
        don('chung', 'WA 005', {**DAT_O, 'du_lieu': {**DAT_O['du_lieu'], 'chung_quyen': {'nguoi': []}}})
        don('ngay_la', 'WA 006', DAT_O, form={'ngay_don': '20261121'})
        don('mau_sai', 'WA 007', {'mau': 'khong_co', 'du_lieu': {}})
        don('mau_so', 'WA 008', {'mau': 5, 'du_lieu': {}})
        don('anh_mat', 'WA 009', DAT_O, tep_chu_ky_id=mat)
        don('huy', 'WA 010', DAT_O, trang_thai='huy')
        don('may', 'WA 011', DAT_O, nguoi_dung_id=None, ma_khach='may_quan_tri:9')
        # đơn đang mở (của nv): mới nhất = xong
        mo = {}
        for k, kw in (('cu', {}), ('rong', {}), ('loi', {}), ('chua', {}), ('go', {}), ('go_ky', {}), ('khong_file', {}), ('dong', {'dong_luc': TAO_LUC}),
                      ('nv3', {'nguoi_dung_id': nv3}), ('anh_null', {}), ('thieu_id', {}), ('qua_han', {'sua_luc': text("now() - interval '2 days'")}), ('xong', {})):
            d = M.OpenForm(**{'dia_ban_id': db0, 'nguoi_dung_id': nv, **kw})
            p.add(d)
            p.flush()
            mo[k] = d
            c['mo_' + k] = d.id
        ba = {'truoc': _goc('truoc'), 'sau': _goc('sau'), 'chu_ky': _goc('ky')}
        ba_kq = {'truoc': _kq('truoc'), 'sau': _kq('sau', canh_bao=['Ảnh hơi mờ']), 'chu_ky': _kq('ky')}
        cccd = {'so': '001090000001', 'ho_ten': 'Nguyễn Văn A', 'ngay_sinh': '01/02/1990', 'gioi_tinh': 'Nam', 'dia_chi': 'X', 'nguon': 'qr'}
        mo['xong'].anh, mo['xong'].ket_qua = ba, {'anh': ba_kq, 'cccd': cccd}
        mo['cu'].anh, mo['cu'].ket_qua = {'chu_ky': _goc('ky')}, {'anh': {'chu_ky': _kq('ky')}}
        mo['nv3'].anh, mo['nv3'].ket_qua = {'truoc': _goc('truoc')}, {'anh': {'truoc': _kq('truoc')}}
        mo['loi'].anh = {'truoc': _goc('truoc'), 'sau': None}
        mo['loi'].ket_qua = {'anh': {'truoc': _kq('truoc', loi=True, cat=False, canh_bao=['Không thấy thẻ']), 'chu_ky': _kq('ky')}}
        mo['chua'].anh, mo['chua'].ket_qua = {'truoc': _goc('sau')}, {'anh': {'truoc': _kq('truoc')}}
        mo['go'].anh = {'truoc': _goc('truoc')}
        mo['go'].ket_qua = {'anh': {'truoc': _kq('truoc')}}
        mo['qua_han'].anh = {'truoc': _goc('sau')}
        mo['anh_null'].anh, mo['anh_null'].ket_qua = {'truoc': _goc('truoc')}, {'anh': {'truoc': _kq('truoc')}}
        p.commit()
    tep_p = {k: {'tep': f'{k}.jpg', 'rong': 1012, 'cao': 638, 'luc': '2026-11-20T08:00:01', 'cat': True} for k in ('truoc', 'sau')}
    tep_p['chu_ky'] = {'tep': 'chu_ky.png', 'rong': 120, 'cao': 40, 'luc': '2026-11-20T08:00:02', 'cat': False}
    _phien_json(m, c['mo_xong'], {**tep_p, 'sau': {**tep_p['sau'], 'canh_bao': ['Ảnh hơi mờ']}},
                {'so': '001090000001', 'ho_ten': 'Nguyễn Văn A', 'ngay_sinh': '01/02/1990', 'nguon': 'qr', 'gioi_tinh': 'Nam'})
    _phien_json(m, c['mo_rong'])
    _phien_json(m, c['mo_cu'], {'chu_ky': tep_p['chu_ky']})
    _phien_json(m, c['mo_nv3'], {'truoc': tep_p['truoc']}, {'so': '', 'ho_ten': '', 'nguon': 'ocr'})
    _phien_json(m, c['mo_loi'], {}, {'so': 12, 'ho_ten': None})
    _phien_json(m, c['mo_go_ky'], {'chu_ky': {**tep_p['chu_ky'], 'cat': None}})
    _phien_json(m, c['mo_chua'], {'truoc': tep_p['truoc']})
    _phien_json(m, c['mo_go'], {'truoc': tep_p['truoc'], 'sau': tep_p['sau']})
    _phien_json(m, c['mo_dong'])
    _phien_json(m, c['mo_qua_han'], {'truoc': tep_p['truoc']})
    _phien_json(m, c['mo_anh_null'], {'truoc': None})
    _phien_json(m, c['mo_thieu_id'])
    (m.kho.parent / 'don_web' / '_don' / f"{c['mo_thieu_id']:016x}" / 'phien.json').write_text(
        json.dumps({'rev': 0, 'anh': {}, 'cccd': {}}), encoding='utf-8')
    # phiên cũ hơn 24 giờ (clean_up của lượt mở đơn mới xóa) và một phiên mới (giữ)
    for ten, tuoi in (('00000000000abcde', 3 * 86400), ('00000000000abcdf', 60)):
        (cu := m.kho.parent / 'don_web' / '_don' / ten).mkdir(parents=True)
        (cu / 'truoc.jpg').write_bytes(b'x')
        os.utime(cu, (time.time() - tuoi, time.time() - tuoi))
    return c


def _thu_muc_phien(m):
    """{đường dẫn: nội dung} của thư mục phiên đơn trên đĩa (phien.json bỏ giờ tạo / giờ ghi ảnh — giờ máy lúc chạy)."""
    goc, ra = m.kho.parent / 'don_web', {}
    for f in sorted(goc.rglob('*')):
        if f.is_file():
            nd = f.read_bytes()
            if f.name == 'phien.json':
                j = json.loads(nd)
                j['tao_luc'] = 'GIỜ' if len(j.get('tao_luc', '')) == 19 else j.get('tao_luc')
                for v in (j.get('anh') or {}).values():      # ảnh bản Python vừa xử lý: giờ ghi theo đồng hồ lúc chạy
                    if not isinstance(v, dict):              # mục gieo hỏng (null) của ca p_anh_null
                        continue
                    v['luc'] = 'GIỜ' if len(v.get('luc', '')) == 19 else v.get('luc')
                nd = json.dumps(j, ensure_ascii=False, indent=1).encode()
            ra[f.relative_to(goc).as_posix()] = nd
    return ra


W = '/api/v1/dia-ban/{db0}/nhap-don/da-luu/{%s}/word'
P = '/api/v1/dia-ban/{db0}/nhap-don/phien?id={%s}'

CA = [
    # --- Word của đơn đã lưu
    ('w_anh', 'nv', W % 'w_anh', 200, 'rust'),
    ('w_anh_nguoi_khac', 'nv3', W % 'w_anh', 200, 'rust'),
    ('w_anh_xem', 'xem', W % 'w_anh', 200, 'rust'),
    ('w_mot_mat', 'nv', W % 'w_mot_mat', 200, 'rust'),
    ('w_khong_anh', 'admin', W % 'w_khong_anh', 200, 'rust'),
    ('w_may', 'nv', W % 'w_may', 200, 'rust'),
    ('w_dien_thoai', 'nv', W % 'don_dt', 422, 'rust'),
    ('w_mau_sai', 'nv', W % 'w_mau_sai', 422, 'rust'),
    ('w_mau_so', 'nv', W % 'w_mau_so', 422, 'rust'),
    ('w_huy', 'nv', W % 'w_huy', 404, 'rust'),
    ('w_khong_co', 'nv', '/api/v1/dia-ban/{db0}/nhap-don/da-luu/999999/word', 404, 'rust'),
    ('w_dia_ban_khac', 'nv', '/api/v1/dia-ban/{db1}/nhap-don/da-luu/{w_anh}/word', 404, 'rust'),
    ('w_khong_quyen', 'nv2', W % 'w_anh', 403, 'rust'),
    ('w_khong_db', 'admin', '/api/v1/dia-ban/999999/nhap-don/da-luu/{w_anh}/word', 404, 'rust'),
    ('w_dien_thoai_phien', 'dt', W % 'w_anh', 403, 'rust'),
    ('w_nnn', 'nv', W % 'w_nnn', 200, 'python'),
    ('w_chung_quyen', 'nv', W % 'w_chung', None, 'python'),
    ('w_ngay_la', 'nv', W % 'w_ngay_la', 200, 'python'),
    ('w_anh_mat', 'nv', W % 'w_anh_mat', 200, 'python'),
    # --- hỏi phiên đơn
    ('p_xong', 'nv', P % 'mo_xong', 200, 'rust'),
    ('p_xong_nguoi_khac', 'nv3', P % 'mo_xong', 200, 'rust'),
    ('p_rong', 'nv', P % 'mo_rong', 200, 'rust'),
    ('p_cu', 'nv', P % 'mo_cu', 200, 'rust'),
    ('p_nv3', 'nv', P % 'mo_nv3', 200, 'rust'),
    ('p_loi', 'admin', P % 'mo_loi', 200, 'rust'),
    ('p_chua_xu_ly', 'nv', P % 'mo_chua', 200, 'python'),
    ('p_anh_da_go', 'nv', P % 'mo_go', 200, 'python'),
    ('p_chu_ky_da_go', 'nv', P % 'mo_go_ky', 200, 'python'),
    ('p_chua_co_file', 'nv', P % 'mo_khong_file', 200, 'python'),
    ('p_anh_null', 'nv', P % 'mo_anh_null', 500, 'python'),
    ('p_thieu_id', 'nv', P % 'mo_thieu_id', 500, 'python'),
    ('p_da_dong', 'nv', P % 'mo_dong', 404, 'rust'),
    ('p_khong_co', 'nv', '/api/v1/dia-ban/{db0}/nhap-don/phien?id=999999', 404, 'rust'),
    ('p_thieu_id', 'nv', '/api/v1/dia-ban/{db0}/nhap-don/phien', 422, 'rust'),
    ('p_id_chu', 'nv', '/api/v1/dia-ban/{db0}/nhap-don/phien?id=abc', 422, 'rust'),
    ('p_id_dai', 'nv', '/api/v1/dia-ban/{db0}/nhap-don/phien?id=' + '1' * 41, 422, 'rust'),
    ('p_id_19', 'nv', '/api/v1/dia-ban/{db0}/nhap-don/phien?id=' + '1' * 19, 422, 'rust'),
    ('p_id_lap', 'nv', '/api/v1/dia-ban/{db0}/nhap-don/phien?id=abc&id={mo_xong}', 200, 'rust'),
    ('p_xem', 'xem', P % 'mo_xong', 403, 'rust'),
    ('p_dia_ban_khac', 'admin', '/api/v1/dia-ban/{db1}/nhap-don/phien?id={mo_xong}', 404, 'rust'),
    ('p_id_unicode', 'nv', '/api/v1/dia-ban/{db0}/nhap-don/phien?id=%D9%A1', None, 'python'),
]
PO = '/api/v1/dia-ban/{db0}/nhap-don/phien'
# mở phiên đơn: (tên, người gọi, thân — '{khóa}' thay bằng id của ngữ cảnh, mã mong, bên trả lời)
CA_PO = [
    ('po_moi', 'nv', {}, 200, 'rust'),
    ('po_id_rong', 'nv3', {'id': ''}, 200, 'rust'),
    ('po_mo_lai', 'nv', {'id': '{mo_xong}'}, 200, 'rust'),
    ('po_mo_lai_nguoi_khac', 'nv3', {'id': '{mo_rong}'}, 200, 'rust'),
    ('po_id_da_dong', 'nv', {'id': '{mo_dong}'}, 200, 'rust'),
    ('po_id_qua_han', 'nv', {'id': '{mo_qua_han}'}, 200, 'rust'),
    ('po_id_khong_co', 'nv', {'id': '999999'}, 200, 'rust'),
    ('po_mo_lai_chua_xu_ly', 'nv', {'id': '{mo_chua}'}, 200, 'python'),
    ('po_mo_lai_chua_co_file', 'nv', {'id': '{mo_khong_file}'}, 200, 'python'),
    ('po_id_chu', 'nv', {'id': 'abc'}, 422, 'rust'),
    ('po_id_so', 'nv', {'id': 5}, 422, 'rust'),
    ('po_id_dai', 'nv', {'id': '1' * 41}, 422, 'rust'),
    ('po_xem', 'xem', {}, 403, 'rust'),
]


@pytest.mark.parametrize('ten, ai, than, ma, ben', CA_PO, ids=[x[0] for x in CA_PO])
def test_mo_phien_nhu_python(may_nd, ten, ai, than, ma, ben):  # noqa: F811
    ra = []
    for kh in (may_nd.py, may_nd.rs):
        c = _gieo_wp(may_nd)
        j = {k: (v.format(**c) if isinstance(v, str) else v) for k, v in than.items()}
        r = kh.post(PO.format(**c), headers=c['h'][ai], json=j)
        ra.append((r, _anh(may_nd), _thu_muc_phien(may_nd)))
    (a, anh_a, tm_a), (b, anh_b, tm_b) = ra
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
    assert a.content == b.content, (a.text[:300], b.text[:300])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert tm_a == tm_b, (sorted(tm_a), sorted(tm_b))
    if ten == 'po_moi':
        assert '_don/00000000000abcde/truoc.jpg' not in tm_b and '_don/00000000000abcdf/truoc.jpg' in tm_b


PK = '/api/v1/dia-ban/{db0}/nhap-don/phieu-ke-thua'
# phiếu kê thửa: (tên, người gọi, đường dẫn, thân, mã mong, bên trả lời)
CA_PK = [
    ('pk_trong', 'nv', PK, {}, 200, 'rust'),
    ('pk_ten_mot_trang', 'nv', PK, {'ho_ten': '  nguyễn  văn a ', 'so_trang': 1}, 200, 'rust'),
    ('pk_ba_trang', 'xem', PK, {'ho_ten': 'Lê Thị "Ba"/C:đ', 'so_trang': 3}, 200, 'rust'),
    ('pk_muoi_trang', 'admin', PK, {'ho_ten': 'x' * 200, 'so_trang': 10}, 200, 'rust'),
    ('pk_so_trang_null', 'nv', PK, {'so_trang': None, 'ho_ten': 'ß ǆ'}, 200, 'rust'),
    ('pk_ten_dai', 'nv', PK, {'ho_ten': 'x' * 201}, 422, 'rust'),
    ('pk_khong_quyen', 'nv2', PK, {}, 403, 'rust'),
    ('pk_khong_db', 'admin', '/api/v1/dia-ban/999999/nhap-don/phieu-ke-thua', {}, 404, 'rust'),
    ('pk_so_trang_0', 'nv', PK, {'so_trang': 0}, 422, 'python'),
    ('pk_so_trang_chu', 'nv', PK, {'so_trang': '2'}, 200, 'python'),
    ('pk_word', 'nv', PK + '/word', {'so_trang': 1}, 200, 'rust'),
    ('pk_word_ten', 'xem', PK + '/word', {'ho_ten': ' Nguyễn  Văn A ', 'so_trang': 3}, 200, 'rust'),
    ('pk_word_trong', 'nv', PK + '/word', {}, 200, 'rust'),
    ('pk_word_so_trang_0', 'nv', PK + '/word', {'so_trang': 0}, 422, 'python'),
    ('pk_word_ky_tu', 'nv', PK + '/word', {'ho_ten': 'Lê & Bà <Ba> "Út" 😀' + chr(9) + 'An' + chr(10) + 'B', 'so_trang': 2}, 200, 'rust'),
    # ký tự điều khiển: python-docx từ chối khi ghi XML → 500; bản Rust nhường để bản Python báo đúng lỗi của nó
    ('pk_word_dieu_khien', 'nv', PK + '/word', {'ho_ten': 'Nguyễn' + chr(1) + 'Văn' + chr(127)}, 500, 'python'),
    ('pk_word_10_trang_ten_dai', 'admin', PK + '/word', {'ho_ten': 'Ă' * 200, 'so_trang': 10}, 200, 'rust'),
    ('pk_word_so_trang_chu', 'nv', PK + '/word', {'so_trang': '2'}, 200, 'python'),      # pydantic đổi "2" → 2; cửa nhường
]


@pytest.mark.parametrize('ten, ai, duong, than, ma, ben', CA_PK, ids=[x[0] for x in CA_PK])
def test_phieu_nhu_python(may_nd, ten, ai, duong, than, ma, ben):  # noqa: F811
    ra = []
    for kh in (may_nd.py, may_nd.rs):
        c = _gieo_nd(may_nd)
        ra.append(kh.post(duong.format(**c), headers=c['h'][ai], json=than))
    a, b = ra
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    if a.status_code == 500:                 # thân lỗi 500 mang mã lỗi riêng mỗi lần
        assert b.status_code == 500
        return
    if a.headers.get('content-type', '').startswith('application/vnd.openxmlformats'):
        assert not (kq := _so_word(a, b)), kq
    else:
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
        assert a.content == b.content, (a.text[:300], b.text[:300])


def _goi(m, kh, ai, duong):
    c = _gieo_wp(m)
    if ai == 'dt':
        from .test_cua_rust import _phien
        with sessionmaker_(m) as p:
            c['h']['dt'] = {'Authorization': 'Bearer ' + _phien(p, p.get(M.User, c['id_nv']), 'android', chi_dien_thoai=True)['chuoi']}
            p.commit()
    r = kh.get(duong.format(**c), headers=c['h'][ai])
    return r, _anh(m)


@pytest.mark.parametrize('ten, ai, duong, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nd, ten, ai, duong, ma, ben):  # noqa: F811
    (a, anh_a), (b, anh_b) = (_goi(may_nd, kh, ai, duong) for kh in (may_nd.py, may_nd.rs))
    assert b.headers.get('x-banin-cua', 'python') == ben and (ma is None or b.status_code == ma), (a.status_code, b.status_code, b.text[:300])
    if b.status_code == 500:
        assert a.status_code == 500
    elif a.headers.get('content-type', '').startswith('application/vnd.openxmlformats'):
        assert not (kq := _so_word(a, b)), kq
    else:
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
        assert a.content == b.content, (a.text[:300], b.text[:300])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_word_dat_lai_gio_sua_anh_cu(may_nd):  # noqa: F811
    """Word đơn đã lưu đọc ảnh qua FileStore.open_file như bản Python: ảnh cũ quá một giờ được đặt lại giờ sửa (thứ tự dọn bộ đệm kho tệp)."""
    m = may_nd
    c = _gieo_wp(m)
    f = m.kho / SA['ky'][:2] / SA['ky'][2:4] / SA['ky']
    cu = time.time() - 3 * 3600
    os.utime(f, (cu, cu))
    r = m.rs.get((W % 'w_anh').format(**c), headers=c['h']['nv'])
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text[:300]
    assert f.stat().st_mtime > time.time() - 600


def test_phien_tra_dung_trang_thai(may_nd):  # noqa: F811
    """Lượt hỏi qua cửa: đủ ba ảnh, đã đọc thẻ, đơn mới nhất của người mở; đơn cũ hơn không còn là đơn đang mở."""
    m = may_nd
    c = _gieo_wp(m)
    r = m.rs.get(P.replace('{%s}', '{mo_xong}').format(**c), headers=c['h']['nv'])
    assert r.headers.get('x-banin-cua') == 'rust' and r.headers['cache-control'] == 'private, no-store'
    j = r.json()
    assert (j['id'], j['du'], j['co_cccd'], j['chua_doc'], j['dang_mo']) == (str(c['mo_xong']), True, True, False, True)
    assert j['anh']['sau'] == {'cat': True, 'canh_bao': ['Ảnh hơi mờ']} and list(j['cccd']) == ['so', 'ho_ten', 'ngay_sinh', 'nguon']
    assert m.rs.get(P.replace('{%s}', '{mo_cu}').format(**c), headers=c['h']['nv']).json()['dang_mo'] is False


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Mỗi tuyến của file này có dòng trong BANG của cửa và ít nhất một ca bản Rust trả lời thành công."""
    import re
    from pathlib import Path
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {('GET', re.sub(r'\{[a-z_0-9]+\}|(?<=/)\d+(?=/|$)', '{id}', d.split('?')[0])) for _, _, d, ma, ben in CA if ben == 'rust' and ma and ma < 300}
    ca |= {('POST', d.replace('{db0}', '{id}')) for _, _, d, _, ma, ben in CA_PK if ben == 'rust' and ma < 300}
    ca |= {('POST', PO.replace('{db0}', '{id}')) for _, _, _, ma, ben in CA_PO if ben == 'rust' and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
