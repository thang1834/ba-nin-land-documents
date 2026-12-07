"""PUT /api/v1/dia-ban/{id}/ho-so-quet/zip qua cửa Rust đúng như bản Python (rust/crates/may_chu/src/tuyen_ghi/zip_ho_so_quet.rs):
giải nén ZIP hồ sơ quét vào kho tệp + hồ sơ quét của đơn vị, ghi tep_tai_len, nhật ký + sự kiện.

Mỗi ca gieo lại CSDL + kho tệp (test_cua_rust_ghi_nhap._gieo_nhap + test_cua_rust_tho_tep._gieo_tho), gọi một lần thẳng Python rồi một lần
qua cửa (`rust ghi *`), so mã, header, thân (từng byte khi bỏ giờ), ảnh chụp mọi bảng giữ id và cây kho tệp (đường dẫn + sha256). Ca bản
Rust phải nhường nằm trong bảng với bên mong = 'python'. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import hashlib
import io
import re
import stat
import zipfile
from pathlib import Path

import pytest

from .test_cua_rust_ghi import GIO, _anh, _so_anh, _so_tra_loi
from .test_cua_rust_ghi_nhap import TEP, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`
from .test_cua_rust_tho_tep import _gieo_tho

GOC = Path(__file__).resolve().parents[2]
TUYEN = {('PUT', '/api/v1/dia-ban/{id}/ho-so-quet/zip')}

LON = b'\0' * (61 * 1024 * 1024)     # 61 MB: quá CO_TEP_TRONG_ZIP (60 MB), đủ lớn để chạm kiểm tra tỉ lệ nén khi nén


def _zip(*muc):
    """muc: (tên, nội dung) | (tên, nội dung, external_attr) | (tên, nội dung, external_attr, kiểu nén)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for m in muc:
            info = zipfile.ZipInfo(m[0])
            if len(m) > 2 and m[2] is not None:
                info.external_attr = m[2]
            z.writestr(info, m[1], compress_type=m[3] if len(m) > 3 else zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def _anh_kho(m):
    return sorted((str(f.relative_to(m.kho)), hashlib.sha256(f.read_bytes()).hexdigest()) for f in m.kho.rglob('*') if f.is_file())


def _goi(m, kh, ai, pt, duong, than, dau):
    """Gieo, gọi một yêu cầu (thân bytes = nội dung ZIP / thân thô) → (trả lời, ảnh chụp bảng, ảnh chụp kho)."""
    c = _gieo_tho(m)
    kw = {'headers': {**c['h'][ai], **dau}}
    if isinstance(than, bytes):
        kw['content'] = than
    elif than is not None:
        kw['json'] = than
    r = kh.request(pt, duong.format(**c), **kw)
    return r, _anh(m), _anh_kho(m)


Z = '/api/v1/dia-ban/{db0}/ho-so-quet/zip'
SYMLINK = stat.S_IFLNK | 0o777

# (tên, người gọi, phương thức, đường dẫn, thân, header thêm, mã mong, bên mong)
CA = [
    ('zip_them_thay_giu', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('HS9/a.pdf', TEP['s2']), ('cu.pdf', TEP['s2']), ('HS1/a.pdf', TEP['s3'])), {}, 200, 'rust'),
    ('zip_chi_giu', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('HS9/a.pdf', TEP['s1'])), {}, 200, 'rust'),
    ('zip_thu_muc_goc', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('Alpha/HS1/a.pdf', TEP['s3']), ('Alpha/HS2/b.pdf', TEP['s2'])), {}, 200, 'rust'),
    ('zip_thu_muc_goc_khac', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('Khac/a.pdf', TEP['s3'])), {}, 200, 'rust'),
    ('zip_ddk', 'admin', 'PUT', Z + '?loai=ddk&don_vi=Beta', _zip(('HS1/a.pdf', TEP['s3'])), {}, 200, 'rust'),
    ('zip_bo_file', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('a.pdf', TEP['s3']), ('b.txt', TEP['s1']), ('c.zip', TEP['s2'])), {}, 200, 'rust'),
    ('zip_tep_qua_lon', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('a.pdf', TEP['s3']), ('lon.bin', LON, None, zipfile.ZIP_STORED)), {}, 200, 'rust'),
    ('zip_ty_le_nen', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('lon.bin', LON)), {}, 422, 'rust'),
    ('zip_file_an', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('.hidden/a.pdf', TEP['s3']), ('__MACOSX/a.pdf', TEP['s3']), ('HS1/a.pdf', TEP['s3'])), {}, 200, 'rust'),
    ('zip_duong_dan_sai', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('a:b.pdf', TEP['s3']), ('b.pdf', TEP['s3'])), {}, 200, 'rust'),
    ('zip_ten_co_dau', 'nv', 'PUT', Z + '?don_vi=++alpha+++moi+&ten=ket-qua.zip', _zip(('a.pdf', TEP['s3'])), {}, 200, 'rust'),
    ('zip_rong', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('b.txt', TEP['s1'])), {}, 422, 'rust'),
    ('zip_rong_khong_file', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(), {}, 422, 'rust'),
    ('zip_hong', 'nv', 'PUT', Z + '?don_vi=Alpha', b'khong phai zip', {}, 422, 'rust'),
    ('zip_duong_dan_tuyet_doi', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('/etc/a.pdf', TEP['s3'])), {}, 422, 'rust'),
    ('zip_path_traversal', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('../a.pdf', TEP['s3'])), {}, 422, 'rust'),
    ('zip_symlink', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('link.pdf', TEP['s3'], SYMLINK << 16)), {}, 422, 'rust'),
    ('zip_trung_ten', 'nv', 'PUT', Z + '?don_vi=Alpha', _zip(('A.pdf', TEP['s3']), ('a.pdf', TEP['s2'])), {}, 422, 'rust'),
    ('zip_loai_sai', 'nv', 'PUT', Z + '?loai=x&don_vi=Alpha', _zip(('a.pdf', TEP['s3'])), {}, 422, 'rust'),
    ('zip_don_vi_sai', 'nv', 'PUT', Z + '?don_vi=a/b', _zip(('a.pdf', TEP['s3'])), {}, 422, 'rust'),
    ('zip_don_vi_rong', 'nv', 'PUT', Z + '?don_vi=', _zip(('a.pdf', TEP['s3'])), {}, 422, 'rust'),
    ('zip_don_vi_dai', 'nv', 'PUT', Z + '?don_vi=' + 'x' * 201, _zip(('a.pdf', TEP['s3'])), {}, 200, 'rust'),
    ('zip_khong_don_vi', 'nv', 'PUT', Z + '?loai=gcn', _zip(('a.pdf', TEP['s3'])), {}, 422, 'python'),
    ('zip_dia_ban_khong_co', 'admin', 'PUT', '/api/v1/dia-ban/999999/ho-so-quet/zip?don_vi=Alpha', _zip(('a.pdf', TEP['s3'])), {}, 404, 'rust'),
    ('zip_chi_xem', 'xem', 'PUT', Z + '?don_vi=Alpha', _zip(('a.pdf', TEP['s3'])), {}, 403, 'rust'),
    ('zip_khong_quyen', 'nv2', 'PUT', Z + '?don_vi=Alpha', _zip(('a.pdf', TEP['s3'])), {}, 403, 'rust'),
    ('zip_chua_dang_nhap', None, 'PUT', Z + '?don_vi=Alpha', _zip(('a.pdf', TEP['s3'])), {}, 401, 'rust'),
    ('zip_khoa_tho', 'tho', 'PUT', Z + '?don_vi=Alpha', _zip(('a.pdf', TEP['s3'])), {}, 403, 'rust'),
    ('zip_dien_thoai', 'dt', 'PUT', Z + '?don_vi=Alpha', _zip(('a.pdf', TEP['s3'])), {}, 403, 'rust'),
    ('zip_rong_body', 'nv', 'PUT', Z + '?don_vi=Alpha', b'', {}, 422, 'rust'),
    ('zip_ten_dai', 'nv', 'PUT', Z + '?don_vi=Alpha&ten=' + 'x' * 300, _zip(('a.pdf', TEP['s3'])), {}, 200, 'rust'),
]


@pytest.mark.parametrize('ten, ai, pt, duong, than, dau, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, ai, pt, duong, than, dau, ma, ben):  # noqa: F811
    (a, anh_a, kho_a), (b, anh_b, kho_b) = (_goi(may_nhap, kh, ai, pt, duong, than, dau) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    if ma == 500:
        assert a.status_code == 500 and a.json()['ma'] == 'loi_chuong_trinh'
    else:
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
        assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:300], b.text[:300])     # từng byte, bỏ giờ
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert kho_a == kho_b, [x for x in kho_a if x not in kho_b][:5] + [x for x in kho_b if x not in kho_a][:5]


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Mỗi tuyến của file này có dòng trong bảng của cửa (tuyến ghi) và ít nhất một ca bản Rust trả lời thành công."""
    ghi = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    assert TUYEN <= ghi, TUYEN - ghi
    ca = {(pt, re.sub(r'\{(db0|viec\d)\}', '{id}', d.split('?')[0])) for _, _, pt, d, _, _, ma, ben in CA if ben == 'rust' and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
