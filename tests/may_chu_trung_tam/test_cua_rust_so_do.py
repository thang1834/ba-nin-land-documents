"""GET /api/v1/quan-tri/so-do qua cửa Rust (rust/crates/may_chu/src/tuyen/so_do.rs): tuyến đọc ảnh đếm trong bộ nhớ
của cửa (#1052, không ghi xuống rồi đọc lại trong đường yêu cầu); bảng so_do_tuyen / so_do_meta chỉ còn ghi định kỳ
60 giây / lúc tắt êm cho kiem-tra, không theo tiến trình Python nữa (PC-1).

Test qua cửa dùng fixture `may` của test_cua_rust.py (máy chủ Python + cửa Rust, cùng CSDL thử, dữ liệu giả đã commit). Số đo theo tiến trình
nên hai bản không so trực tiếp được: chỉ kiểm hình dạng + số việc (từ CSDL chung) và số đếm tăng sau yêu cầu qua cửa. Bỏ qua khi chưa dựng
nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật. Riêng test hồi quy so_cua.so ở cuối file là test đơn vị thuần (trả lời httpx dựng
tay, không máy chủ / CSDL / nhị phân) nên vẫn chạy trong các ca đó."""

import httpx
import pytest

from . import so_cua
from .test_cua_rust import GOC, _h, may  # noqa: F401 — fixture máy chủ Python + cửa Rust

DUONG = '/api/v1/quan-tri/so-do'


def _goi_rs(m, ai, duong=DUONG):
    return m.rs.get(duong, headers=_h(m.nguoi[ai]))


def test_so_do_rust_hinh_dang_va_so_viec(may):
    """Trả lời qua cửa: mã 200, x-banin-cua rust, đủ 6 khóa, số việc đúng dữ liệu giả (3 chờ, 4 đang làm, 1 quá hạn thuê)."""
    r = _goi_rs(may, 'admin')
    assert r.status_code == 200, r.text[:300]
    assert r.headers.get('x-banin-cua') == 'rust'
    b = r.json()
    assert set(b) == {'tien_trinh', 'yeu_cau', 'tuyen', 'be_ket_noi', 'cong', 'viec'}
    assert set(b['tien_trinh']) == {'tu_luc', 'giay_chay'} and isinstance(b['tien_trinh']['tu_luc'], str)
    assert b['tien_trinh']['giay_chay'] >= 0
    assert set(b['yeu_cau']) == {'tong', 'loi_5xx', 'cham', 'nguong_cham_ms'} and b['yeu_cau']['nguong_cham_ms'] == 500
    assert isinstance(b['tuyen'], list) and all(set(d) == {'tuyen', 'so', 'loi_5xx', 'cham', 'tb_ms', 'lon_nhat_ms'} for d in b['tuyen'])
    assert set(b['be_ket_noi']) == {'so_ket_noi', 'dang_muon', 'ranh', 'vuot'}
    assert set(b['cong']) == {'so_cho', 'dang_giu', 'dang_cho', 'tu_choi'}
    # Dữ liệu giả _du_lieu/_du_lieu_doc (test_cua_rust.py): chờ = 1 (ds_viec) + 1 (xa_khac, db[1]) + 1 (nhật ký việc);
    # đang làm = 2 (ds_viec, 1 quá hạn thuê 2026-01-02) + 2 (nhật ký việc, han_thue NULL nên không quá hạn).
    assert b['viec'] == {'cho': 3, 'cho_lau_nhat_phut': pytest.approx(0, abs=2), 'dang_lam': 4, 'qua_han_thue': 1}


def test_so_do_dem_duoc_yeu_cau_qua_cua(may):
    """Gọi 3 lần GET /api/v1/toi qua cửa rồi đọc so-do lần nữa: dòng 'GET /api/v1/toi' có số >= 3, tổng số >= số lần gọi."""
    dau = _h(may.nguoi['admin'])
    for _ in range(3):
        assert may.rs.get('/api/v1/toi', headers=dau).status_code == 200
    b1 = _goi_rs(may, 'admin').json()
    b2 = _goi_rs(may, 'admin').json()
    hang = {d['tuyen']: d for d in b2['tuyen']}
    assert hang['GET /api/v1/toi']['so'] >= 3
    assert hang['GET /api/v1/quan-tri/so-do']['so'] >= 1
    assert b2['yeu_cau']['tong'] >= b1['yeu_cau']['tong'] >= 1
    assert b2['yeu_cau']['tong'] == sum(d['so'] for d in b2['tuyen'])


def test_so_do_chi_quan_tri(may):
    """Không phải quản trị viên → 403 qua cửa; chưa đăng nhập → 401."""
    r = _goi_rs(may, 'nv')
    assert (r.status_code, r.headers.get('x-banin-cua')) == (403, 'rust'), r.text[:200]
    r = may.rs.get(DUONG)
    assert (r.status_code, r.headers.get('x-banin-cua')) == (401, 'rust'), r.text[:200]


def test_so_do_goi_lien_tiep_khong_nhuong_python(may):
    """#1052: đọc so-do lấy ảnh đếm trong bộ nhớ, không ghi xuống CSDL rồi đọc lại trong đường yêu cầu.
    Gọi liên tiếp nhiều lần phải luôn do Rust trả lời (không nhường Python vì chậm/khóa ghi) và tổng số yêu
    cầu không giảm. Không khẳng định thời gian (tránh flake mới) — ngưỡng timeout giữ nguyên, phần sửa là
    bỏ hẳn ghi đồng bộ khỏi tuyến đọc (ghi định kỳ 60 giây / lúc tắt êm vẫn giữ bảng cho kiem-tra)."""
    tong_truoc = -1
    for _ in range(20):
        r = _goi_rs(may, 'admin')
        assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:200]
        tong = r.json()['yeu_cau']['tong']
        assert tong >= tong_truoc
        tong_truoc = tong


def test_so_do_doc_khong_ghi_xuong_csdl_trong_duong_yeu_cau():
    """Hồi quy #1052 (timeout 5000 ms trên Kiểm nhanh): tuyến đọc so-do không được ghi số đo xuống CSDL rồi
    đọc lại trong đường yêu cầu — mỗi lần đọc trước đây chờ khoa_ghi, mượn thêm kết nối bể (hạn chờ 2 giây)
    và commit DELETE + INSERT + meta, nên máy CI đang tải đủ chậm để chạm timeout của khách test. Tuyến
    đọc thẳng ảnh trong bộ nhớ (SoDo::anh); ghi_xuong chỉ còn ở vòng định kỳ 60 giây và lúc tắt êm
    (may.rs). Test đọc mã nguồn thuần, không cần máy chủ / CSDL / nhị phân."""
    tuyen = (GOC / 'rust/crates/may_chu/src/tuyen/so_do.rs').read_text('utf-8')
    may_rs = (GOC / 'rust/crates/may_chu/src/may.rs').read_text('utf-8')
    assert 'ghi_xuong' not in tuyen and 'so_do::doc' not in tuyen
    assert 'app.so_do.anh()' in tuyen
    assert may_rs.count('ghi_xuong') == 2          # vòng 60 giây + ghi lần cuối khi tắt êm


def _tra_loi_so_do(viec, ma_yeu_cau, duong=DUONG, tong=10):
    """Trả lời 200 của so-do dựng tay cho so_cua.so: đủ 6 khóa, số đo tiến trình cố định trừ `tong`/`viec` truyền vào."""
    than = {'tien_trinh': {'tu_luc': '2026-12-14T00:00:00+07:00', 'giay_chay': 60},
            'yeu_cau': {'tong': tong, 'loi_5xx': 0, 'cham': 0, 'nguong_cham_ms': 500},
            'tuyen': [{'tuyen': 'GET ' + DUONG, 'so': tong, 'loi_5xx': 0, 'cham': 0, 'tb_ms': 1.0, 'lon_nhat_ms': 2.0}],
            'be_ket_noi': {'so_ket_noi': 5, 'dang_muon': 1, 'ranh': 4, 'vuot': 0},
            'cong': {'so_cho': 10, 'dang_giu': 1, 'dang_cho': 0, 'tu_choi': 0},
            'viec': viec}
    return httpx.Response(200, json=than, headers={'x-request-id': ma_yeu_cau},
                          request=httpx.Request('GET', 'http://so-cua.test' + duong))


def test_so_do_so_cua_so_viec_lech_nhau_van_qua_hinh_dang():
    """Hồi quy #1052 (flake dau_vao_la[admin], Kiểm #679): `viec` là số sống từ CSDL chung — luồng nền của hai máy chủ thử
    (xử lý việc, hết hạn thuê) đổi trạng thái việc giữa lần gọi Python và lần gọi Rust nên hai bộ đếm lệch nhau là bình thường.
    so_cua.so chỉ kiểm hình dạng {cho, cho_lau_nhat_phut, dang_lam, qua_han_thue} (số nguyên không âm), không so giá trị:
    lệch cả bốn số (kể cả 0 so với số lớn) vẫn không phải chỗ lệch, đổi chiều py/rs cũng vậy."""
    cap = [({'cho': 3, 'cho_lau_nhat_phut': 0, 'dang_lam': 4, 'qua_han_thue': 1},
            {'cho': 2, 'cho_lau_nhat_phut': 17, 'dang_lam': 5, 'qua_han_thue': 0}),
           ({'cho': 0, 'cho_lau_nhat_phut': 0, 'dang_lam': 0, 'qua_han_thue': 0},
            {'cho': 99, 'cho_lau_nhat_phut': 1440, 'dang_lam': 12, 'qua_han_thue': 3})]
    for viec_py, viec_rs in cap:
        for a, b in ((viec_py, viec_rs), (viec_rs, viec_py)):
            assert so_cua.so(_tra_loi_so_do(a, 'ma-py', tong=10), _tra_loi_so_do(b, 'ma-rs', tong=13)) == []


@pytest.mark.parametrize('viec', [
    {'cho': 1, 'cho_lau_nhat_phut': 0, 'dang_lam': 0},                                                     # thiếu khóa
    {'cho': 1, 'cho_lau_nhat_phut': 0, 'dang_lam': 0, 'qua_han_thue': 0, 'them': 0},                        # thừa khóa
    {'cho': -1, 'cho_lau_nhat_phut': 0, 'dang_lam': 0, 'qua_han_thue': 0},                                 # số âm
    {'cho': True, 'cho_lau_nhat_phut': 0, 'dang_lam': 0, 'qua_han_thue': 0},                               # bool không phải số đếm
    {'cho': 1.0, 'cho_lau_nhat_phut': 0, 'dang_lam': 0, 'qua_han_thue': 0},                                # số thực
    {'cho': '1', 'cho_lau_nhat_phut': 0, 'dang_lam': 0, 'qua_han_thue': 0},                                # chuỗi
    {'cho': None, 'cho_lau_nhat_phut': 0, 'dang_lam': 0, 'qua_han_thue': 0},                               # null
    None, [], 3,                                                                                          # viec không phải dict
], ids=['thieu-khoa', 'thua-khoa', 'am', 'bool', 'thuc', 'chuoi', 'null', 'null-viec', 'list', 'so'])
def test_so_do_so_cua_viec_sai_dang_van_bi_bat(viec):
    """Mặt còn lại của #1052: nới so giá trị không được nới luôn hình dạng — viec sai dạng ở một trong hai bản vẫn là chỗ lệch."""
    dung = {'cho': 1, 'cho_lau_nhat_phut': 0, 'dang_lam': 0, 'qua_han_thue': 0}
    assert so_cua.so(_tra_loi_so_do(dung, 'ma-py'), _tra_loi_so_do(viec, 'ma-rs')) == ['so-do: viec sai dạng']
    assert so_cua.so(_tra_loi_so_do(viec, 'ma-py'), _tra_loi_so_do(dung, 'ma-rs')) == ['so-do: viec sai dạng']


def test_so_do_so_cua_nen_long_chi_o_tuyen_so_do():
    """Nới lỏng #1052 chỉ dành cho /quan-tri/so-do: cùng thân, số việc lệch ở tuyến khác vẫn so đủ nội dung như thường."""
    a = _tra_loi_so_do({'cho': 3, 'cho_lau_nhat_phut': 0, 'dang_lam': 4, 'qua_han_thue': 1}, 'ma-py', duong='/api/v1/dia-ban/1/viec-ton')
    b = _tra_loi_so_do({'cho': 2, 'cho_lau_nhat_phut': 0, 'dang_lam': 4, 'qua_han_thue': 1}, 'ma-rs', duong='/api/v1/dia-ban/1/viec-ton')
    assert so_cua.so(a, b) == ['$.viec.cho (int / int)']
