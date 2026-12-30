"""Xếp việc Bước 4 qua cửa Rust (`POST /dia-ban/{id}/ocr` — rust/crates/may_chu/src/tuyen_ghi/tho_ocr.rs) đúng như bản Python
(routers/tho.xep_ocr + may_tho.xep_ocr): chỉ quản trị viên, máy thợ của chính người xếp (cùng tên máy / máy nào của họ), OCR lại hồ sơ
chọn, chỉ kéo nguồn của hồ sơ lần này OCR (`nhom`), chia lô cho nhiều máy thợ (một việc mỗi lô, phiên OCR tạo trước), Ép chạy lại, đơn
ĐKĐĐ, phiên đang có việc OCR, gửi lại cùng Idempotency-Key. Dữ liệu gieo như test_cua_rust_tho_ocr._gieo_ocr + một đơn vị chưa có phiên
OCR; so trả lời từng byte (bỏ giờ) và ảnh chụp mọi bảng giữ id. Bỏ qua khi chưa dựng nhị phân banin-may-chu."""

import re
from pathlib import Path

import pytest
from sqlalchemy import select

from trung_tam import mo_hinh as M

from .test_cua_rust import _phien
from .test_cua_rust_ghi import GIO, _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`
from .test_cua_rust_tho_ocr import _gieo_ocr

GOC = Path(__file__).resolve().parents[2]
TUYEN = {('POST', '/api/v1/dia-ban/{id}/ocr')}


def _gieo_x(m, trang_thai):
    c = _gieo_ocr(m, 'da_lam' if trang_thai == 'da_lam' else 'trong')
    db0 = c['db0']
    with sessionmaker_(m) as p:
        a = p.execute(select(M.Device).where(M.Device.loai == 'tho', M.Device.nguoi_dung_id == c['id_admin'])).scalar()
        a.thong_tin = {'ten_may': 'MAY-A'}
        tep = p.execute(select(M.FileRecord.id)).scalars().first()
        p.add_all([M.ScannedDossier(dia_ban_id=db0, loai='gcn', don_vi='Gamma', duong=d, tep_id=tep, nguoi_tao_id=c['id_nv'])
                   for d in ('G1/G1 - GCN.pdf', 'G2/G2 - GCN.pdf', 'G3 - GT.pdf', 'roi.pdf', 'HS1/HS1 - GCN.pdf')])
        dt = _phien(p, p.get(M.User, c['id_admin']), 'android', chi_dien_thoai=True)
        c['h']['dt_admin'] = {'Authorization': f'Bearer {dt["chuoi"]}'}
        if trang_thai == 'mo':
            p.add(M.Job(dia_ban_id=db0, loai='ocr', trang_thai='dang_lam', khoa_trung='ocr:ocr_alpha#2', tham_so={'lo': 2}))
        if trang_thai == 'khong_may':
            p.delete(a)
        p.commit()
    return c


def _goi(m, kh, trang_thai, ai, than, dau=None):
    c = _gieo_x(m, trang_thai)
    r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/ocr', headers={**c['h'][ai], **(dau or {})}, json=than)
    return r, _anh(m)


A = {'don_vi': 'Alpha'}
CA = [
    ('mot_may', 'trong', 'admin', A, 201, 'rust'),
    ('mot_may_da_lam', 'da_lam', 'admin', A, 201, 'rust'),
    ('mot_may_ke_ca_da_lam', 'da_lam', 'admin', {**A, 'ke_ca_da_lam': True, 'workers': 4, 'sap_xep': False}, 201, 'rust'),
    ('cung_ten_may', 'trong', 'admin', {**A, 'ten_may': ' may-a '}, 201, 'rust'),
    ('ep_chay_lai', 'trong', 'admin', {**A, 'ghi_de': True}, 201, 'rust'),
    ('ocr_lai', 'trong', 'admin', {**A, 'ocr_lai': ['hs1', 'HS1']}, 201, 'rust'),
    ('ocr_lai_chua_ocr', 'trong', 'admin', {**A, 'ocr_lai': ['HS3', 'x']}, 422, 'rust'),
    ('ep_va_ocr_lai', 'trong', 'admin', {**A, 'ghi_de': True, 'ocr_lai': ['HS1']}, 422, 'rust'),
    ('ocr_lai_ddk', 'trong', 'admin', {'don_vi': 'Beta', 'loai': 'ddk', 'ocr_lai': ['x']}, 422, 'rust'),
    ('nhieu_may_ep', 'trong', 'admin', {**A, 'so_may': 2, 'ghi_de': True}, 422, 'rust'),
    ('nhieu_lo', 'trong', 'admin', {**A, 'so_may': 3}, 201, 'rust'),
    ('nhieu_lo_tao_phien', 'trong', 'admin', {'don_vi': 'Gamma', 'so_may': 2, 'ten_may': 'MAY-A'}, 201, 'rust'),
    ('nhieu_may_mot_lo', 'trong', 'admin', {'don_vi': 'Beta', 'loai': 'ddk', 'so_may': 4}, 201, 'rust'),
    ('ddk', 'trong', 'admin', {'don_vi': 'Beta', 'loai': 'ddk'}, 201, 'rust'),
    ('chua_co_ho_so_quet', 'trong', 'admin', {'don_vi': 'Khong'}, 422, 'rust'),
    ('don_vi_sai', 'trong', 'admin', {'don_vi': 'a/b'}, 422, 'rust'),
    ('chua_co_may_tho', 'khong_may', 'admin', A, 409, 'rust'),
    ('may_khac_ten', 'trong', 'admin', {**A, 'ten_may': 'MAY-X'}, 409, 'rust'),
    ('lo_dang_mo', 'mo', 'admin', A, 409, 'rust'),
    ('nhan_vien', 'trong', 'nv', A, 403, 'rust'),
    ('khong_quyen', 'trong', 'nv2', A, 403, 'rust'),
    ('dien_thoai', 'trong', 'dt_admin', A, 403, 'rust'),
    ('khoa_tho', 'trong', 'tho', A, 403, 'rust'),
    ('than_sai', 'trong', 'admin', {'don_vi': '', 'so_may': 9, 'workers': 17}, 422, 'rust'),
    ('so_may_chu', 'trong', 'admin', {**A, 'so_may': '2'}, 201, 'python'),
]


@pytest.mark.parametrize('ten, trang_thai, ai, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, trang_thai, ai, than, ma, ben):  # noqa: F811
    (a, anh_a), (b, anh_b) = (_goi(may_nhap, kh, trang_thai, ai, than) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:400], b.text[:400])
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:400], b.text[:400])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_gui_lai_cung_khoa_nhu_python(may_nhap):  # noqa: F811
    ra = []
    for kh in (may_nhap.py, may_nhap.rs):
        c = _gieo_x(may_nhap, 'trong')
        h = {**c['h']['admin'], 'Idempotency-Key': 'k-ocr'}
        rs = [kh.post(f'/api/v1/dia-ban/{c["db0"]}/ocr', headers=h, json=t) for t in ({**A, 'so_may': 2}, {**A, 'so_may': 2}, A)]
        ra.append((rs, _anh(may_nhap)))
    (a, anh_a), (b, anh_b) = ra
    assert [r.status_code for r in b] == [201, 201, 422] and all(r.headers.get('x-banin-cua') == 'rust' for r in b)
    assert b[1].headers.get('idempotent-replayed') == 'true'
    for x, y in zip(a, b):
        assert not (kq := _so_tra_loi(x, y, ())), (kq, x.text[:300], y.text[:300])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_tuyen_co_trong_bang():
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    assert TUYEN <= bang
