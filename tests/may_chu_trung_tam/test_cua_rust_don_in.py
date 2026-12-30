"""In cả ngày của trang Nhập đơn qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/don_in.rs): GET /dia-ban/{id}/don/in?ngay=&nguoi= ghép
"<Mã> - GCN.pdf" + "<Mã> - GT.pdf" của mọi đơn đã lưu trong ngày thành một PDF in hai mặt (tệp lẻ trang thêm trang trắng cùng khổ) — bản
Python bằng pypdf, bản Rust bằng lopdf. Byte khác nhau nên PDF so theo cấu trúc: số trang, cỡ từng trang, chữ từng trang, số ảnh; phần
còn lại (mã, header, ảnh chụp mọi bảng — dòng nhật ký `tai_ve`) so như các file test_cua_rust_* khác. Bỏ qua khi chưa dựng nhị phân
banin-may-chu."""

import hashlib
import io
from datetime import date

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap_don import NGAY, TAO_LUC, _gieo_nd, may_nd  # noqa: F401 — fixture dùng chung

TUYEN = {('GET', '/api/v1/dia-ban/{id}/don/in')}
A4, THE = (595.28, 841.89), (243.0, 153.0)


def _pdf(trang):
    """PDF các trang (rộng, cao, chữ) — chữ Helvetica để pypdf đọc lại được."""
    w = PdfWriter()
    for rong, cao, chu in trang:
        p = w.add_blank_page(rong, cao)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'),
                                 NameObject('/BaseFont'): NameObject('/Helvetica')})
        p[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): w._add_object(font)})})
        s = DecodedStreamObject()
        s.set_data(f'BT /F1 12 Tf 20 20 Td ({chu}) Tj ET'.encode())
        p[NameObject('/Contents')] = w._add_object(s)
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def _luong(noi, dau=b''):
    """Đối tượng luồng (chưa nén) với từ điển thêm `dau`."""
    return b'<< /Length %d %s>>\nstream\n' % (len(noi), dau) + noi + b'\nendstream'


def _chu(chu):
    return _luong(b'BT /F1 12 Tf 20 20 Td (' + chu + b') Tj ET')


def _pdf_thua_ke():
    """PDF hai trang để MediaBox / Resources ở nút Pages (trang thừa kế) — ghép xong phải giữ đúng khổ."""
    return _pdf_tho([b'<< /Type /Catalog /Pages 2 0 R >>',
                     b'<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 /MediaBox [0 0 300 400] /Resources << /Font << /F1 5 0 R >> >> >>',
                     b'<< /Type /Page /Parent 2 0 R /Contents 6 0 R >>',
                     b'<< /Type /Page /Parent 2 0 R /Contents 7 0 R >>',
                     b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>', _chu(b'THUA KE 1'), _chu(b'THUA KE 2')])


def _pdf_long_nhau():
    """Cây trang hai tầng: MediaBox + Resources ở gốc, Rotate ở nút giữa, CropBox ở một trang."""
    return _pdf_tho([b'<< /Type /Catalog /Pages 2 0 R >>',
                     b'<< /Type /Pages /Kids [3 0 R] /Count 2 /MediaBox [0 0 300 400] /Resources << /Font << /F1 6 0 R >> >> >>',
                     b'<< /Type /Pages /Parent 2 0 R /Kids [4 0 R 5 0 R] /Count 2 /Rotate 90 >>',
                     b'<< /Type /Page /Parent 3 0 R /Contents 7 0 R /CropBox [10 10 290 390] >>',
                     b'<< /Type /Page /Parent 3 0 R /Contents 8 0 R >>',
                     b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>', _chu(b'LONG NHAU 1'), _chu(b'LONG NHAU 2')])


def _pdf_anh(chu, rong=595, cao=842):
    """Một trang có ảnh XObject (như GCN / GT quét) và một dòng chữ."""
    anh = _luong(bytes(range(12)), b'/Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceRGB /BitsPerComponent 8 ')
    noi = b'q 200 0 0 200 50 50 cm /Im1 Do Q BT /F1 12 Tf 20 20 Td (' + chu + b') Tj ET'
    return _pdf_tho([b'<< /Type /Catalog /Pages 2 0 R >>',
                     b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
                     b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents 4 0 R '
                     b'/Resources << /Font << /F1 5 0 R >> /XObject << /Im1 6 0 R >> >> >>' % (rong, cao),
                     _luong(noi), b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>', anh])


def _pdf_dem_lech():
    """/Count 3 mà cây trang chỉ có hai trang: pypdf đọc theo cây, lopdf cũng vậy — cửa nhường (số trang khác /Count)."""
    return _pdf_tho([b'<< /Type /Catalog /Pages 2 0 R >>',
                     b'<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 3 /MediaBox [0 0 300 400] /Resources << /Font << /F1 5 0 R >> >> >>',
                     b'<< /Type /Page /Parent 2 0 R /Contents 6 0 R >>',
                     b'<< /Type /Page /Parent 2 0 R /Contents 7 0 R >>',
                     b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>', _chu(b'DEM 1'), _chu(b'DEM 2')])


def _pdf_tho(obj):
    """PDF dựng tay từ danh sách đối tượng (đánh số 1…), bảng xref đúng vị trí."""
    b, vt = bytearray(b'%PDF-1.4\n'), []
    for i, o in enumerate(obj, 1):
        vt.append(len(b))
        b += b'%d 0 obj\n' % i + o + b'\nendobj\n'
    xref = len(b)
    b += b'xref\n0 %d\n0000000000 65535 f \n' % (len(obj) + 1) + b''.join(b'%010d 00000 n \n' % v for v in vt)
    b += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(obj) + 1, xref)
    return bytes(b)


TEP = {
    'don1': _pdf([(*A4, 'DON 1 GCN')]), 'gt1': _pdf([(*THE, 'DON 1 GT')]),
    'don2': _pdf([(*A4, 'DON 2 TRANG 1'), (*A4, 'DON 2 TRANG 2')]),
    'don3': _pdf([(500, 700, 'DON 3 A'), (500, 700, 'DON 3 B'), (420, 595, 'DON 3 C')]),
    'may': _pdf([(*A4, 'DON MAY')]), 'huy': _pdf([(*A4, 'DON HUY')]), 'ngay_khac': _pdf([(*A4, 'NGAY KHAC')]),
    'thua_ke': _pdf_thua_ke(), 'hong': b'%PDF-1.4\nkhong phai pdf', 'mat': _pdf([(*A4, 'MAT')]),
    'anh_gcn': _pdf_anh(b'GCN ANH'), 'anh_gt': _pdf_anh(b'GT ANH', 243, 153), 'long_nhau': _pdf_long_nhau(), 'dem_lech': _pdf_dem_lech(),
}
SHA = {k: hashlib.sha256(v).hexdigest() for k, v in TEP.items()}
N24, N25, N26, N27, N28, N29, N30 = (date(2026, 11, n) for n in (24, 25, 26, 27, 28, 29, 30))


def _gieo_in(m):
    """_gieo_nd + các đơn đã lưu có PDF thật trong kho tệp: ngày NGAY (của nv, nv3, máy quản trị, đã hủy, không có PDF đơn), ngày N25 tệp
    không còn trên đĩa, N26 PDF hỏng, N27 PDF thừa kế khổ trang, N28 chỉ có đơn đã hủy, N24 PDF có ảnh (GCN + GT), N29 cây trang lồng
    nhau có Rotate / CropBox, N30 /Count lệch số trang."""
    c = _gieo_nd(m)
    with sessionmaker_(m) as p:
        db0, nv = c['db0'], c['id_nv']
        nv3 = p.query(M.User.id).filter(M.User.email == 'nv3@gmail.com').scalar()
        tep = {}
        for k, b in TEP.items():
            t = M.FileRecord(sha256=SHA[k], co=len(b))
            p.add(t)
            p.flush()
            tep[k] = t.id
            if k != 'mat':
                (f := m.kho / SHA[k][:2] / SHA[k][2:4] / SHA[k]).parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(b)

        def don(k, ngay, **kw):
            d = M.RegistrationForm(**{'dia_ban_id': db0, 'ngay_luu': ngay, 'nguoi_dung_id': nv, 'thon': 'Alpha', 'tao_luc': TAO_LUC, 'nguon': 'may_tinh',
                             'ma_khach': 'i-' + k, 'ma': 'IN ' + k, 'khoa_ma': 'in ' + k, **kw})
            p.add(d)
            p.flush()
        don('1', NGAY, tep_don_id=tep['don1'], tep_cccd_id=tep['gt1'])
        don('2', NGAY, tep_don_id=tep['don2'])
        don('3', NGAY, tep_don_id=tep['don3'], nguoi_dung_id=nv3)
        don('may', NGAY, tep_don_id=tep['may'], nguoi_dung_id=None, ma_khach='may_quan_tri:5')
        don('huy', NGAY, tep_don_id=tep['huy'], trang_thai='huy')
        don('thieu', NGAY)
        don('khac', date(2026, 11, 21), tep_don_id=tep['ngay_khac'])
        don('mat', N25, tep_don_id=tep['mat'])
        don('hong', N26, tep_don_id=tep['hong'])
        don('thua_ke', N27, tep_don_id=tep['thua_ke'], tep_cccd_id=tep['gt1'])
        don('huy28', N28, tep_don_id=tep['huy'], trang_thai='huy')
        don('anh', N24, tep_don_id=tep['anh_gcn'], tep_cccd_id=tep['anh_gt'])
        don('anh2', N24, tep_don_id=tep['don2'], tep_cccd_id=tep['anh_gt'])
        don('long_nhau', N29, tep_don_id=tep['long_nhau'])
        don('dem_lech', N30, tep_don_id=tep['dem_lech'])
        c['id_nv3'] = nv3
        p.commit()
    return c


def _cau_truc(b):
    r = PdfReader(io.BytesIO(b))
    return [(round(float(t.mediabox.width), 1), round(float(t.mediabox.height), 1), t.extract_text(), len(t.images), t.rotation,
             [round(float(x), 1) for x in t.cropbox]) for t in r.pages]


I = '/api/v1/dia-ban/{db0}/don/in?ngay='
# (tên, người gọi, đường dẫn, mã mong, bên trả lời)
CA = [
    ('in_ca_ngay', 'nv', I + str(NGAY), 200, 'rust'),
    ('in_cua_nv', 'nv', I + str(NGAY) + '&nguoi={id_nv}', 200, 'rust'),
    ('in_cua_nv3', 'xem', I + str(NGAY) + '&nguoi={id_nv3}', 200, 'rust'),
    ('in_may_quan_tri', 'admin', I + str(NGAY) + '&nguoi=0', 200, 'rust'),
    ('in_nguoi_khong_co', 'nv', I + str(NGAY) + '&nguoi=999999', 404, 'rust'),
    ('in_ngay_lap', 'nv', I + '2026-01-01&ngay=' + str(NGAY), 200, 'rust'),
    ('in_thua_ke', 'nv', I + str(N27), 200, 'rust'),
    ('in_anh', 'nv', I + str(N24), 200, 'rust'),
    ('in_long_nhau', 'nv', I + str(N29), 200, 'rust'),
    ('in_dem_lech', 'nv', I + str(N30), 200, 'python'),
    ('in_ngay_khong_ton_tai', 'nv', I + '2026-02-30', 422, 'python'),
    ('in_chi_don_huy', 'nv', I + str(N28), 404, 'rust'),
    ('in_ngay_trong', 'nv', I + '2026-10-01', 404, 'rust'),
    ('in_khong_quyen', 'nv2', I + str(NGAY), 403, 'rust'),
    ('in_khong_db', 'admin', '/api/v1/dia-ban/999999/don/in?ngay=' + str(NGAY), 404, 'rust'),
    ('in_thieu_ngay', 'nv', '/api/v1/dia-ban/{db0}/don/in', 422, 'python'),
    ('in_ngay_la', 'nv', I + '20261120', None, 'python'),
    ('in_nguoi_chu', 'nv', I + str(NGAY) + '&nguoi=abc', 422, 'python'),
    ('in_tep_mat', 'nv', I + str(N25), 404, 'python'),
    ('in_pdf_hong', 'nv', I + str(N26), 500, 'python'),
]


@pytest.mark.parametrize('ten, ai, duong, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nd, ten, ai, duong, ma, ben):  # noqa: F811
    ra = []
    for kh in (may_nd.py, may_nd.rs):
        c = _gieo_in(may_nd)
        ra.append((kh.get(duong.format(**c), headers=c['h'][ai]), _anh(may_nd)))
    (a, anh_a), (b, anh_b) = ra
    assert b.headers.get('x-banin-cua', 'python') == ben and (ma is None or b.status_code == ma), (a.status_code, b.status_code, b.text[:300])
    if a.status_code == 500:
        assert b.status_code == 500
        return
    lech = [x for x in _so_tra_loi(a, b, ()) if x not in ('thân', 'header content-length')]
    assert not lech, (lech, a.text[:300], b.text[:300])
    if a.headers.get('content-type') == 'application/pdf':
        assert _cau_truc(a.content) == _cau_truc(b.content)
    else:
        assert a.content == b.content, (a.text[:300], b.text[:300])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_in_hai_mat_moi_tep_bat_dau_to_moi(may_nd):  # noqa: F811
    """Qua cửa: thứ tự mới trước, mỗi tệp lẻ trang thêm một trang trắng cùng khổ trang cuối; thiếu = đơn chưa có PDF đơn."""
    m = may_nd
    c = _gieo_in(m)
    r = m.rs.get((I + str(NGAY)).format(**c), headers=c['h']['nv'])
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text[:300]
    assert r.headers['x-banin-thieu'].isdigit() and r.headers['content-disposition'] == f"inline; filename=\"don_{NGAY}.pdf\"; filename*=UTF-8''don_{NGAY}.pdf"
    ct = _cau_truc(r.content)
    chu = [x[2] for x in ct]
    # mới trước: đơn máy, 3 (3 trang + 1 trắng), 2, 1 GCN + trắng, 1 GT + trắng
    assert chu == ['DON MAY', '', 'DON 3 A', 'DON 3 B', 'DON 3 C', '', 'DON 2 TRANG 1', 'DON 2 TRANG 2', 'DON 1 GCN', '', 'DON 1 GT', '']
    assert ct[5][:2] == (420.0, 595.0) and ct[11][:2] == (243.0, 153.0)


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Mỗi tuyến của file này có dòng trong BANG của cửa và ít nhất một ca bản Rust trả lời thành công."""
    import re
    from pathlib import Path
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {('GET', re.sub(r'\{[a-z_0-9]+\}|(?<=/)\d+(?=/|$)', '{id}', d.split('?')[0])) for _, _, d, ma, ben in CA if ben == 'rust' and ma and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
