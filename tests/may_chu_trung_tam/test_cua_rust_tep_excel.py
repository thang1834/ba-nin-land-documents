"""Trang Chạy bước Excel đưa file TDP lên cây tệp qua cửa Rust (`PUT /dia-ban/{id}/tep-excel?ten=` — rust/crates/may_chu/src/tuyen_ghi/
tep_excel.rs) đúng như bản Python (routers/tho.tai_len_excel): thân là nội dung file, băm sha256, ghi kho tệp + cây tệp `dau_vao/excel/<tên>`
(thêm / thay / giữ), nhật ký `tai_len`. Mỗi ca gieo lại CSDL + kho tệp (test_cua_rust_tho_tep._gieo_tho), gọi một lần thẳng Python rồi một
lần qua cửa (`rust ghi *`), so mã, header, thân, ảnh chụp mọi bảng giữ id và danh sách tệp trong kho. Bỏ qua khi chưa dựng nhị phân."""

import re
from pathlib import Path

import pytest

from .test_cua_rust_ghi import GIO, _anh, _so_anh, _so_tra_loi
from .test_cua_rust_ghi_nhap import TEP, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`
from .test_cua_rust_tho_tep import _gieo_tho

GOC = Path(__file__).resolve().parents[2]
TUYEN = {('PUT', '/api/v1/dia-ban/{id}/tep-excel')}
MOI = b'PK\x03\x04 tep excel moi' * 50


def _kho(m):
    return sorted((str(f.relative_to(m.kho)), f.read_bytes()) for f in m.kho.rglob('*') if f.is_file())


def _goi(m, kh, ai, q, than, duong='/api/v1/dia-ban/{db0}/tep-excel'):
    c = _gieo_tho(m)
    r = kh.put(duong.format(**c) + q, headers={**c['h'][ai], 'Content-Type': 'application/octet-stream'}, content=than)
    return r, _anh(m), _kho(m)


CA = [
    ('them', 'nv', '?ten=TDP%20A.xlsx', MOI, 200, 'rust'),
    ('ten_co_khoang_trang', 'nv', '?ten=%20%20TDP%20B.XLSM%20', MOI, 200, 'rust'),
    ('thay', 'nv', '?ten=a.xlsx', MOI, 200, 'rust'),
    ('giu', 'admin', '?ten=a.xlsx', TEP['s1'], 200, 'rust'),
    ('tep_da_co_trong_kho', 'nv', '?ten=c.xls', TEP['s2'], 200, 'rust'),
    ('ten_an', 'nv', '?ten=.a.xlsx', MOI, 422, 'rust'),
    ('ten_khong_phai_excel', 'nv', '?ten=a.csv', MOI, 422, 'rust'),
    ('ten_co_gach', 'nv', '?ten=a%2Fb.xlsx', MOI, 422, 'rust'),
    ('than_rong', 'nv', '?ten=a.xlsx', b'', 422, 'rust'),
    ('chi_xem', 'xem', '?ten=a.xlsx', MOI, 403, 'rust'),
    ('khong_quyen', 'nv2', '?ten=a.xlsx', MOI, 403, 'rust'),
    ('khoa_tho', 'tho', '?ten=a.xlsx', MOI, 403, 'rust'),
    ('dien_thoai', 'dt', '?ten=a.xlsx', MOI, 403, 'rust'),
    ('chua_dang_nhap', None, '?ten=a.xlsx', MOI, 401, 'python'),
    ('thieu_ten', 'nv', '', MOI, 422, 'python'),
    ('ten_lap', 'nv', '?ten=a.xlsx&ten=b.xlsx', MOI, 200, 'python'),
]


@pytest.mark.parametrize('ten, ai, q, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, ai, q, than, ma, ben):  # noqa: F811
    (a, anh_a, kho_a), (b, anh_b, kho_b) = (_goi(may_nhap, kh, ai, q, than) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text)
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert kho_a == kho_b


def test_khong_co_dia_ban(may_nhap):  # noqa: F811
    (a, anh_a, _), (b, anh_b, _) = (_goi(may_nhap, kh, 'admin', '?ten=a.xlsx', MOI, '/api/v1/dia-ban/999999/tep-excel')
                                    for kh in (may_nhap.py, may_nhap.rs))
    assert (a.status_code, b.status_code, b.headers.get('x-banin-cua')) == (404, 404, 'rust')
    assert not _so_tra_loi(a, b, ()) and not _so_anh(anh_a, anh_b)


def test_tuyen_co_trong_bang():
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    assert TUYEN <= bang
