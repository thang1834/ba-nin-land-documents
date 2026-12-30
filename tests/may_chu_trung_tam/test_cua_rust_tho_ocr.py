"""Bước 4 của một đơn vị trên máy chủ qua cửa Rust (`GET /dia-ban/{id}/ocr/tinh-trang` — rust/crates/may_chu/src/tuyen/ocr.rs) trả lời
trùng từng byte bản Python (may_tho.tinh_trang_ocr + config.tinh_trang_*_tu_tep + commands.tom_tat_*): hồ sơ quét có PDF, ảnh chờ ghép,
file sai / ZIP, hồ sơ đã OCR ở phiên của đơn vị và phiên khác, chưa OCR xong (tong_ket), PDF mới, danh sách đã làm (Biểu 1), OCR lại hồ
sơ chọn, Ép chạy lại; đơn ĐKĐĐ (mã đơn, mã tạm, file rời, thư mục trống / ẩn). Dữ liệu gieo của test_cua_rust_ghi_nhap._gieo_nhap thêm
các phần đó; bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import unicodedata

import pytest
from sqlalchemy import select

from trung_tam import mo_hinh as M

from .test_cua_rust import _phien
from .test_cua_rust_ghi import GIO, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`


def _gieo_ocr(m, trang_thai):
    c = _gieo_nhap(m)
    db0 = c['db0']
    with sessionmaker_(m) as p:
        tep = p.execute(select(M.FileRecord.id)).scalars().all()
        nv = c['id_nv']
        hsq = [('gcn', 'Alpha', d) for d in ('HS1/HS1 - GCN.pdf', 'HS1/HS1 - GT.pdf', 'HS2/HS2 - GCN.pdf', 'HS3/HS3 - GCN.pdf', 'hs5 - GCN.pdf',
                                              'HS4/HS4 - GCN 1.jpg', 'HS4/HS4 - GCN 2.jpg', 'AA 123/AA 123 - GCN.pdf', 'ghi chu.txt', 'x.zip',
                                              '_bo_qua/HS6 - GCN.pdf', 'HS7/_anh_da_ghep/HS7 - GCN 1.jpg', 'anh_roi.jpg')]
        hsq += [('ddk', 'Beta', d) for d in ('CHUACOGIAY_07519_1_1/don.pdf', 'CHUACOGIAY_07519_1_1/cccd.jpg', 'DDK_CHUA_RO_an/x.pdf',
                                              'Khac/x.pdf', 'Trong/.an', '_an/x.pdf', 'roi.pdf', '~$tam.pdf', 'Goc/_goc/x.pdf')]
        if trang_thai == 'bien':
            nfd = unicodedata.normalize('NFD', 'HỒ1')
            hsq += [('gcn', 'Alpha', d) for d in ('HS8/HS8 - gcn.PDF', f'{nfd}/{nfd} - GCN.pdf')]
            hsq += [('gcn', 'Đông', d) for d in ('D1/D1 - GCN.pdf',)] + [('gcn', 'Rong', 'R1/R1 - GCN.pdf')]
            hsq += [('ddk', 'Beta', 'chuacogiay_07519_1_2/don.pdf')]
        p.query(M.ScannedDossier).delete()
        p.add_all([M.ScannedDossier(dia_ban_id=db0, loai=l, don_vi=dv, duong=d, tep_id=tep[i % len(tep)], nguoi_tao_id=nv) for i, (l, dv, d) in enumerate(hsq)])
        tong_ket = {'ho_so_chua_xong': {'hs2': 3}} if trang_thai != 'tk_la' else {'ho_so_chua_xong': [1]}
        for ma, mf, tk, hs in (('ocr_alpha', {'don_vi': 'Alpha'}, tong_ket, (('HS1', ('HS1 - GCN.pdf',)), ('HS2', ('HS2 - GCN.pdf',)))),
                               ('ocr_khac', {}, None, (('hs3', ()),)), ('ddk_beta', {}, None, (('CHUACOGIAY_07519_1_1', ('don.pdf',)),)),
                               ('ocr_trong', {}, {'ho_so': 0}, ()),
                               *((('ocr_rong', {}, None, ()), ('ocr_dong', {}, None, (('D1', ('D1 - GCN.pdf',)),)),
                                  ('ocr_alpha_2', {}, None, (('HS8', ('HS8 - GCN.pdf',)), ('HỒ1', (unicodedata.normalize('NFD', 'HỒ1 - GCN.pdf'),)))),
                                  ('ddk_beta_2', {}, None, (('CHUACOGIAY_07519_1_2', ('don.pdf',)),)))
                                 if trang_thai == 'bien' else ())):
            po = M.OcrSession(dia_ban_id=db0, ma=ma, manifest=mf, tong_ket=tk)
            p.add(po)
            p.flush()
            for hm, pdfs in hs:
                h = M.Dossier(phien_ocr_id=po.id, ma=hm, ket_qua={})
                p.add(h)
                p.flush()
                p.add_all([M.DossierFile(ho_so_id=h.id, ten=t, tep_id=tep[0]) for t in (*pdfs, f'{hm}.json')])
        if trang_thai in ('da_lam', 'bien'):
            p.add(M.DoneSource(dia_ban_id=db0, ten='bieu1.xlsx', sheet='S', so_dong=2))
            p.add_all([M.DoneRow(dia_ban_id=db0, dong=2, ma='AA 123', khoa_ma='aa 123', to_thua='1_1'),
                       M.DoneRow(dia_ban_id=db0, dong=3, ma='HS3', khoa_ma='hs3'),
                       *([M.DoneRow(dia_ban_id=db0, dong=4, ma='HS2', khoa_ma='hs2')] if trang_thai == 'bien' else [])])
        dt = _phien(p, p.get(M.User, nv), 'android', chi_dien_thoai=True)
        c['h']['dt'] = {'Authorization': f'Bearer {dt["chuoi"]}'}
        p.commit()
    return c


TT = '/api/v1/dia-ban/{db0}/ocr/tinh-trang'
CA = [
    ('gcn', 'trong', 'nv', '?don_vi=Alpha', 200, 'rust'),
    ('gcn_ten_don_vi_chuan', 'trong', 'xem', '?don_vi=%20alpha%20', 200, 'rust'),
    ('gcn_ep', 'trong', 'nv', '?don_vi=Alpha&ghi_de=true', 200, 'rust'),
    ('gcn_ocr_lai', 'trong', 'nv', '?don_vi=Alpha&ocr_lai=hs1,%20HS2%20,,x', 200, 'rust'),
    ('gcn_da_lam', 'da_lam', 'nv', '?don_vi=Alpha', 200, 'rust'),
    ('gcn_da_lam_ke_ca', 'da_lam', 'nv', '?don_vi=Alpha&ke_ca_da_lam=1', 200, 'rust'),
    ('gcn_da_lam_ep', 'da_lam', 'nv', '?don_vi=Alpha&ghi_de=1&ocr_lai=HS1', 200, 'rust'),
    ('gcn_chua_co_ho_so', 'trong', 'nv', '?don_vi=Khong', 200, 'rust'),
    ('gcn_phien_trong', 'trong', 'nv', '?don_vi=Trong', 200, 'rust'),
    ('ddk', 'trong', 'nv', '?don_vi=Beta&loai=ddk', 200, 'rust'),
    ('ddk_ep', 'trong', 'nv', '?don_vi=Beta&loai=ddk&ghi_de=true', 200, 'rust'),
    ('ddk_chua_co', 'trong', 'nv', '?don_vi=Khong&loai=ddk', 200, 'rust'),
    ('bien_gcn', 'bien', 'nv', '?don_vi=Alpha&ocr_lai=hs8,h%E1%BB%921', 200, 'rust'),
    ('bien_gcn_ep', 'bien', 'nv', '?don_vi=Alpha&ghi_de=1', 200, 'rust'),
    ('bien_don_vi_nfd', 'bien', 'nv', '?don_vi=' + unicodedata.normalize('NFD', 'Đông').encode().hex('%').upper().join(['%', '']), 200, 'rust'),
    ('bien_phien_khong_ket_qua', 'bien', 'nv', '?don_vi=Rong&ghi_de=true', 200, 'rust'),
    ('bien_ddk', 'bien', 'nv', '?don_vi=Beta&loai=ddk', 200, 'rust'),
    ('loai_sai', 'trong', 'nv', '?don_vi=Alpha&loai=x', 422, 'rust'),
    ('don_vi_sai', 'trong', 'nv', '?don_vi=a/b', 422, 'rust'),
    ('khong_quyen', 'trong', 'nv2', '?don_vi=Alpha', 403, 'rust'),
    ('dien_thoai', 'trong', 'dt', '?don_vi=Alpha', 403, 'rust'),
    ('khoa_tho', 'trong', 'tho', '?don_vi=Alpha', 403, 'rust'),
    ('chua_dang_nhap', 'trong', None, '?don_vi=Alpha', 401, 'rust'),
    ('thieu_don_vi', 'trong', 'nv', '', 422, 'python'),
    ('bool_la', 'trong', 'nv', '?don_vi=Alpha&ghi_de=yes', 200, 'python'),
    ('tong_ket_la', 'tk_la', 'nv', '?don_vi=Alpha', 500, 'python'),
]


@pytest.mark.parametrize('ten, trang_thai, ai, q, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, trang_thai, ai, q, ma, ben):  # noqa: F811
    ra = []
    for kh in (may_nhap.py, may_nhap.rs):
        c = _gieo_ocr(may_nhap, trang_thai)
        ra.append(kh.get(TT.format(**c) + q, headers=c['h'][ai]))
    a, b = ra
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    if ma == 500:
        assert a.status_code == 500
        return
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:400], b.text[:400])
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:400], b.text[:400])


def test_khong_co_dia_ban(may_nhap):  # noqa: F811
    ra = []
    for kh in (may_nhap.py, may_nhap.rs):
        c = _gieo_ocr(may_nhap, 'trong')
        ra.append(kh.get('/api/v1/dia-ban/999999/ocr/tinh-trang?don_vi=Alpha', headers=c['h']['admin']))
    assert [r.status_code for r in ra] == [404, 404] and ra[1].headers.get('x-banin-cua') == 'rust'
    assert not _so_tra_loi(*ra, ())
