"""In PDF của trang Nhập đơn qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/pdf_in.rs — gọi cùng Chromium, cùng cờ như
core/don_dang_ky.pdf_from_html): POST /dia-ban/{id}/nhap-don/pdf, …/nhap-don/phieu-ke-thua/pdf, …/nhap-don/dung-don (lượt dựng, không
chi_kiem — tách trang CCCD bằng lopdf); và xem trước / Word / PDF có chữ ký + hai mặt thẻ đã xử lý của phiên đơn (đọc từ thư mục phiên
KhoDon khi không còn ảnh phải xử lý).

Byte PDF mỗi lần in một khác (giờ tạo, mã tài liệu — cả hai lượt Python cũng khác nhau), nên PDF so theo cấu trúc: số trang, cỡ từng
trang, chữ từng trang (pypdf), số ảnh từng trang. Phần còn lại so như các file test_cua_rust_* khác: mã, header, thân (JSON — trừ PDF),
ảnh chụp mọi bảng. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay máy không có Edge / Chrome."""

import base64
import io

import pytest
from pypdf import PdfReader

from trung_tam.routers import nhap_don as ND

from .test_cua_rust_ghi import _anh, _so_anh, _so_tra_loi
from .test_cua_rust_ghi_nhap_don import may_nd  # noqa: F401 — fixture dùng chung
from .test_cua_rust_nhap_don_giay import DAT_O, NNN, TB, _so_word
from .test_cua_rust_nhap_don_luu import _gieo_luu
from .test_cua_rust_nhap_don_word_phien import ANH

TUYEN = {('POST', '/api/v1/dia-ban/{id}/nhap-don/pdf'), ('POST', '/api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/pdf')}

pytestmark = pytest.mark.skipif(not ND.error()[0].find_browser(), reason='máy không có Edge / Chrome để in PDF')


def _gieo_pdf(m):
    """_gieo_luu + tệp ảnh đã xử lý trong thư mục phiên của đơn đang mở mo_xong (phien.json đã có đủ ba ảnh)."""
    c = _gieo_luu(m)
    tm = m.kho.parent / 'don_web' / '_don' / f"{c['mo_xong']:016x}"
    for ten, k in (('truoc.jpg', 'truoc'), ('sau.jpg', 'sau'), ('chu_ky.png', 'ky')):
        (tm / ten).write_bytes(ANH[k])
    return c


def _cau_truc(b):
    """[(rộng, cao, chữ, số ảnh)] từng trang của một PDF."""
    r = PdfReader(io.BytesIO(b))
    return [(round(float(t.mediabox.width), 1), round(float(t.mediabox.height), 1), t.extract_text(), len(t.images)) for t in r.pages]


def _so_pdf(a, b):
    """Lệch giữa hai trả lời PDF: mã, header (trừ cỡ), cấu trúc."""
    lech = [x for x in _so_tra_loi(a, b, ()) if x not in ('thân', 'header content-length')]
    if a.status_code == 200 and a.headers.get('content-type') == 'application/pdf':
        x, y = _cau_truc(a.content), _cau_truc(b.content)
        lech += [] if x == y else [f'cấu trúc PDF: {x!r:.600} / {y!r:.600}']
    return lech


DB = '/api/v1/dia-ban/{db0}/nhap-don'
P, PK, D = DB + '/pdf', DB + '/phieu-ke-thua/pdf', DB + '/dung-don'
# (tên, người gọi, đường dẫn, thân — '{khóa}' thay bằng id của ngữ cảnh, mã mong, bên trả lời)
CA = [
    # --- PDF đơn / thông báo
    ('p_dat_o', 'nv', P, DAT_O, 200, 'rust'),
    ('p_tb', 'nv', P, TB, 200, 'rust'),
    ('p_anh', 'nv', P, {**DAT_O, 'don_id': '{mo_xong}'}, 200, 'rust'),
    ('p_mot_anh', 'nv', P, {**DAT_O, 'don_id': '{mo_cu}'}, 200, 'rust'),      # đơn đang mở khác: chỉ có chữ ký
    ('p_tb_anh', 'nv', P, {**TB, 'don_id': '{mo_xong}'}, 200, 'rust'),
    ('p_xem', 'xem', P, DAT_O, 200, 'rust'),
    ('p_khong_quyen', 'nv2', P, DAT_O, 403, 'rust'),
    ('p_mau_sai', 'nv', P, {'mau': 'khong_co', 'du_lieu': {}}, 422, 'rust'),
    ('p_nnn', 'nv', P, NNN, 200, 'python'),
    ('p_don_chua_xu_ly', 'nv', P, {**DAT_O, 'don_id': '{mo_chua}'}, 200, 'python'),
    # --- PDF phiếu kê thửa
    ('pk_trong', 'nv', PK, {}, 200, 'rust'),
    ('pk_ten', 'xem', PK, {'ho_ten': ' Nguyễn  Văn A ', 'so_trang': 3}, 200, 'rust'),
    ('pk_khong_db', 'admin', '/api/v1/dia-ban/999999/nhap-don/phieu-ke-thua/pdf', {}, 404, 'rust'),
    ('pk_so_trang_0', 'nv', PK, {'so_trang': 0}, 422, 'python'),
    # --- dựng đơn để lưu
    ('d_dung', 'nv', D, {**DAT_O, 'thon': 'Alpha'}, 200, 'rust'),
    ('d_dung_anh', 'nv', D, {**DAT_O, 'thon': 'alpha', 'don_id': '{mo_xong}'}, 200, 'rust'),
    ('d_dung_mot_anh', 'nv', D, {**DAT_O, 'thon': 'Beta', 'don_id': '{mo_cu}', 'sua_id': '{l_gt}'}, 200, 'rust'),
    ('d_dung_ngay', 'nv', D, {**DAT_O, 'thon': 'Alpha', 'ngay': '2026-11-02'}, 200, 'rust'),
    ('d_dung_thieu_thon', 'nv', D, DAT_O, 422, 'rust'),
    ('d_dung_thon_sai', 'nv', D, {**DAT_O, 'thon': 'Gamma'}, 422, 'rust'),
    ('d_dung_xem', 'xem', D, {**DAT_O, 'thon': 'Alpha'}, 403, 'rust'),
    ('d_dung_ngay_la', 'nv', D, {**DAT_O, 'thon': 'Alpha', 'ngay': 'abc'}, 422, 'python'),
    ('d_dung_nnn', 'nv', D, {**NNN, 'thon': 'Alpha'}, 200, 'python'),
    ('d_dung_chu_ky', 'nv', D, {**DAT_O, 'thon': 'Alpha', 'chu_ky': base64.b64encode(ANH['ky']).decode()}, None, 'python'),
    # --- xem trước / Word có ảnh của phiên (trước đây nhường khi có đơn đang mở)
    ('xt_anh', 'nv', DB + '/xem-truoc', {**DAT_O, 'don_id': '{mo_xong}'}, 200, 'rust'),
    ('xt_mot_anh', 'nv', DB + '/xem-truoc', {**DAT_O, 'don_id': '{mo_cu}'}, 200, 'rust'),
    ('w_anh', 'nv', DB + '/word', {**DAT_O, 'don_id': '{mo_xong}'}, 200, 'rust'),
]


def _thay(v, c):
    if isinstance(v, str):
        return v.format(**c) if '{' in v else v
    if isinstance(v, dict):
        return {k: _thay(x, c) for k, x in v.items()}
    return v


@pytest.mark.parametrize('ten, ai, duong, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nd, ten, ai, duong, than, ma, ben):  # noqa: F811
    ra = []
    for kh in (may_nd.py, may_nd.rs):
        c = _gieo_pdf(may_nd)
        r = kh.post(duong.format(**c), headers=c['h'][ai], json=_thay(than, c))
        ra.append((r, _anh(may_nd)))
    (a, anh_a), (b, anh_b) = ra
    assert b.headers.get('x-banin-cua', 'python') == ben and (ma is None or b.status_code == ma), (a.status_code, b.status_code, b.text[:300])
    kieu = a.headers.get('content-type', '')
    if kieu == 'application/pdf':
        assert not (kq := _so_pdf(a, b)), kq
    elif kieu.startswith('application/vnd.openxmlformats'):
        assert not (kq := _so_word(a, b)), kq
    elif a.status_code == 200 and 'tep' in a.json():
        # dựng đơn: PDF đơn / CCCD so theo cấu trúc, ảnh và các khóa khác từng byte
        assert not (kq := _so_tra_loi(a, b, ('don', 'cccd'))), kq
        ta, tb = a.json()['tep'], b.json()['tep']
        for k in ('don', 'cccd'):
            assert (ta[k] is None) == (tb[k] is None), k
            if ta[k]:
                assert _cau_truc(base64.b64decode(ta[k])) == _cau_truc(base64.b64decode(tb[k])), k
    else:
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
        assert a.content == b.content, (a.text[:300], b.text[:300])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_dung_don_tach_trang_cccd(may_nd):  # noqa: F811
    """Qua cửa: phiên có thẻ → "<Mã> - GCN.pdf" là các trang đơn, "<Mã> - GT.pdf" đúng một trang (trang CCCD, có ảnh hai mặt thẻ)."""
    m = may_nd
    c = _gieo_pdf(m)
    r = m.rs.post(D.format(**c), headers=c['h']['nv'], json={**DAT_O, 'thon': 'Alpha', 'don_id': str(c['mo_xong'])})
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text[:300]
    t = r.json()['tep']
    don, gt = _cau_truc(base64.b64decode(t['don'])), _cau_truc(base64.b64decode(t['cccd']))
    assert len(don) >= 1 and len(gt) == 1 and gt[0][3] == 2
    assert base64.b64decode(t['chu_ky']) == ANH['ky'] and base64.b64decode(t['truoc']) == ANH['truoc']


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Mỗi tuyến của file này có dòng trong BANG của cửa và ít nhất một ca bản Rust trả lời thành công."""
    import re
    from pathlib import Path
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {('POST', d.replace('{db0}', '{id}')) for _, _, d, _, ma, ben in CA if ben == 'rust' and ma and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
