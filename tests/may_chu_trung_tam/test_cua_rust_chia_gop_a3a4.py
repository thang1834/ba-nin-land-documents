"""A3 tải ZIP + A4 cấp vé tải của nhóm A chia/gộp qua cửa Rust
(rust/crates/may_chu/src/tep/chia.rs::tai_zip + goi_chia, tuyen_ghi/chia_gop.rs::cap_ve_tai)
đúng như bản Python (trung_tam/routers/ra_soat_chia_gop.py::tai_zip / cap_ve_tai).

Mỗi ca gieo lại CSDL + kho tệp (test_cua_rust_ghi_nhap._gieo_nhap + _gieo_chia dưới đây: phiên
ocr_chia có bảng 4 dòng của 3 hồ sơ; HS1 và HS2 có PDF riêng trong kho, HS3 chưa có hồ sơ trên máy
chủ — dữ liệu làm hai bản khác nhau được, bài học #989: họ tên / diện tích / PDF của HS1 khác HS2,
manifest / tổng kết khác nhau), gọi một lần thẳng Python rồi một lần qua cửa (`rust ghi *`).

Parity ZIP so theo CẤU TRÚC sau khi giải nén (quyết định đã chốt, rủi ro R2): danh sách file, nội
dung JSON / PDF từng byte, bảng lọc (dòng + tab _CHIA) — KHÔNG đòi trùng sha256 cả gói (xlsx nhúng
giờ tạo nên byte khác mỗi lần dựng). Riêng đường vé-tai: gói đã giữ trong vé phải phát lại đúng
từng byte (hai lần tải bằng cùng một vé ra cùng byte). Bỏ qua khi chưa dựng nhị phân banin-may-chu
hay đang chạy ở chế độ HTTP thật (fixture may_nhap)."""

import io
import json
import os
import re
import tempfile
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from trung_tam import chia_gop as CG
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import tep_dia_ban as TDB
from trung_tam.kho_tep import FileStore

from .test_cua_rust_ghi import _so_tra_loi, sessionmaker_  # noqa: F401 — _so_tra_loi dùng ở các ca lỗi
from .test_cua_rust_ghi_nhap import S, TEP, _gieo_nhap, may_nhap  # noqa: F401 — may_nhap: fixture

GOC = Path(__file__).resolve().parents[2]
PHIEN_MAY = 'ocr_chia'
BANG = 'ra_soat.xlsx'
GOC_ZIP = 'data/bac_ninh/cam_ly/dot/ocr_chia'
TUYEN = {('POST', '/api/v1/phien-ocr/{id}/chia-gop/{ten}/ve-tai')}      # test_cua_rust_ghi.py: tuyến này phủ ở file này (A4 gọi qua
        # cửa và khẳng định x-banin-cua == 'rust'); GET .../chia-gop/{chu}/zip phủ ở đây (A3) cho test_cua_rust_bao_cao.py


def _dong(_id, ma, **kw):
    _, review = RS.error()
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': _id, '_ma_ho_so': ma, '_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '',
              '_rel': 'Chủ trên GCN', '_issues': '', '_yellow': set()})
    r.update(kw)
    return r


def _gieo_chia(m):
    """_gieo_nhap + phiên ocr_chia đã chia 2 phần (Phần 1: HS1; Phần 2: HS2 + HS3 chưa có hồ sơ)."""
    c = _gieo_nhap(m)
    kho = FileStore(m.kho)
    with sessionmaker_(m) as p:
        db = p.get(M.Locality, c['db0'])
        RS.import_table(p, db, PHIEN_MAY, BANG, [
            _dong('HS1#1', 'HS1', C='AB 400400', D=date(2003, 10, 6), H='NGUYỄN VĂN A', I='012345678901', J=date(1974, 11, 2), AA=86.3),
            _dong('HS1#2', 'HS1', H='TRẦN THỊ B', J='1980'),
            _dong('HS2#1', 'HS2', C='AB 500500', H='LÊ VĂN C', AA=120.0),
            _dong('HS3#1', 'HS3', C='AB 600600', H='PHẠM THỊ D', _trang_thai='Đã kiểm')])
        po = p.execute(select(M.OcrSession).where(M.OcrSession.ma == PHIEN_MAY)).scalar_one()
        po.manifest, po.tong_ket = {'don_vi': 'Thôn A', 'batch_id': PHIEN_MAY, 'files': []}, {'ho_so': 3}
        for ma, k in (('HS1', 's1'), ('HS2', 's2')):
            hs = M.Dossier(phien_ocr_id=po.id, ma=ma, ket_qua={'ma_ho_so': ma, 'rows': [{'_id': f'{ma}#1', '_ma_ho_so': ma}]})
            p.add(hs)
            p.flush()
            tep = p.execute(select(M.FileRecord).where(M.FileRecord.sha256 == S[k])).scalar_one()
            p.add(M.DossierFile(ho_so_id=hs.id, ten=f'{ma}-GCN.pdf', tep_id=tep.id, so_trang=1))
        p.commit()
        lan = CG.split(p, kho, SimpleNamespace(nguoi=SimpleNamespace(id=c['id_nv'])), po, BANG,
                      [('Phần 1', ['HS1']), ('Phần 2', ['HS2', 'HS3'])])
        p.commit()
    c.update({'po_chia': po.id, 'lan': lan})
    return c


def _goi(m, kh, ben, lam):
    """Gieo lại rồi chạy `lam(c, kh, ben)` một lần → kết quả của nó."""
    c = _gieo_chia(m)
    return lam(c, kh, ben)


def _doi(m, lam):
    """Chạy `lam` một lần thẳng Python rồi một lần qua cửa → (kết quả Python, kết quả cửa)."""
    return _goi(m, m.py, 'python', lam), _goi(m, m.rs, 'rust', lam)


def _duong_zip(c):
    return f"/api/v1/phien-ocr/{c['po_chia']}/chia-gop/{c['lan']['id']}/zip"


def _duong_ve(c):
    return f"/api/v1/phien-ocr/{c['po_chia']}/chia-gop/{c['lan']['id']}/ve-tai"


def _la_rust(r, ben):
    """Ca mong bản Rust thì trả lời phải có dấu cửa Rust (không phải nhường Python)."""
    if ben == 'rust':
        assert r.headers.get('x-banin-cua') == 'rust', r.headers


def _bang_xlsx(b):
    """Bảng lọc trong ZIP → (dòng (id, mã, H), diện tích AA theo id (trống → ''), đầu tab _CHIA)."""
    _, review = RS.error()
    cg, _, _ = CG.error()
    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
        f.write(b)
        ten = f.name
    try:
        ds = review.read_review(Path(ten))
        dong = [(r['_id'], r['_ma_ho_so'], r.get('H')) for r in ds]
        aa = {r['_id']: ('' if r.get('AA') is None else r.get('AA')) for r in ds}
        dau = cg.read_split_header(Path(ten))
        dau = (dau['id'], dau['phien'], dau['nguoi'], dau['ma'], dau['bang']) if dau else None
        return dong, aa, dau
    finally:
        os.unlink(ten)


def _bo_ma(t):
    """(dòng, AA, đầu _CHIA) → bỏ mã lần chia ở đầu: mã là giờ chia theo giây nên hai lượt gieo khác nhau là đúng."""
    dong, aa, dau = t
    return dong, aa, (None, *dau[1:]) if dau else None


def _so_zip(a, b):
    """So hai gói ZIP theo cấu trúc (quyết định đã chốt — không so sha256 cả gói): danh sách file,
    nội dung JSON / PDF từng byte, bảng lọc (dòng + tab _CHIA)."""
    za, zb = zipfile.ZipFile(io.BytesIO(a)), zipfile.ZipFile(io.BytesIO(b))
    assert za.testzip() is None and zb.testzip() is None
    assert sorted(za.namelist()) == sorted(zb.namelist())
    lech = []
    for ten in za.namelist():
        x, y = za.read(ten), zb.read(ten)
        if ten.endswith('.xlsx'):
            if _bo_ma(_bang_xlsx(x)) != _bo_ma(_bang_xlsx(y)):
                lech.append(f'{ten}: bảng lọc khác')
        elif x != y:
            lech.append(f'{ten}: nội dung khác')
    return lech


def _nhat_ky_tai(m):
    """Các dòng nhật ký tai_zip theo id → [sau bỏ ip (ip chỉ khẳng định có)] — so được giữa hai lượt gieo."""
    with sessionmaker_(m) as p:
        ds = p.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tai_zip').order_by(M.AuditLog.id)).scalars().all()
    ra = []
    for r in ds:
        assert r.sau.get('ip')
        ra.append({k: v for k, v in r.sau.items() if k != 'ip'})
    return ra


def _bo_ten_zip(m, c):
    """Bỏ khóa 'zip' khỏi mục Phần 1 của chia.json trong kho (tên file tải về phải về mặc định `<mã phiên>.zip`)."""
    kho = FileStore(m.kho)
    with sessionmaker_(m) as p:
        tep = TDB.read(p, c['db0'], f'dot/{PHIEN_MAY}/chia/')
        duong = next(d for d in tep if d.endswith('/chia.json') and f"/{c['lan']['id']}/" in d)
        noi = json.loads(kho.open_file(tep[duong]['sha256']).read_text(encoding='utf-8'))
        next(n for n in noi['nguoi'] if n['ten'] == 'Phần 1').pop('zip', None)
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(noi, f, ensure_ascii=False, indent=1)
            ten = f.name
        try:
            sha, co, _ = kho.import_file(Path(ten))
        finally:
            os.unlink(ten)
        TDB.write(p, c['db0'], [(duong, sha, co)], None)
        p.commit()


def _tep_kho(m, sha):
    return m.kho / sha[:2] / sha[2:4] / sha


# ------------------------------------------------------------------------------------------------------------ A3 tải ZIP
def test_a3_zip_du_file_va_bang_loc(may_nhap):
    def lam(c, kh, ben):
        sua = c['h']['nv']
        r = kh.get(_duong_zip(c), headers=sua, params={'phan': 'Phần 1'})
        assert r.status_code == 200, r.text
        _la_rust(r, ben)
        assert r.headers['content-type'] == 'application/zip'
        assert 'attachment' in r.headers['content-disposition'] and 'ocr_chia__Ph' in r.headers['content-disposition']
        z = zipfile.ZipFile(io.BytesIO(r.content))
        assert sorted(z.namelist()) == sorted([f'{GOC_ZIP}/{BANG}', f'{GOC_ZIP}/manifest.json', f'{GOC_ZIP}/tong_ket.json',
                                               f'{GOC_ZIP}/ho_so/HS1/HS1.json', f'{GOC_ZIP}/ho_so/HS1/HS1-GCN.pdf'])
        assert z.read(f'{GOC_ZIP}/ho_so/HS1/HS1-GCN.pdf') == TEP['s1']
        assert json.loads(z.read(f'{GOC_ZIP}/manifest.json'))['don_vi'] == 'Thôn A'
        assert json.loads(z.read(f'{GOC_ZIP}/tong_ket.json')) == {'ho_so': 3}
        assert json.loads(z.read(f'{GOC_ZIP}/ho_so/HS1/HS1.json'))['ma_ho_so'] == 'HS1'
        dong, aa, dau = _bang_xlsx(z.read(f'{GOC_ZIP}/{BANG}'))
        assert dong == [('HS1#1', 'HS1', 'NGUYỄN VĂN A'), ('HS1#2', 'HS1', 'TRẦN THỊ B')]
        assert aa == {'HS1#1': 86.3, 'HS1#2': ''}
        assert dau == (c['lan']['id'], PHIEN_MAY, 'Phần 1', ['HS1'], BANG)
        # tên file mặc định khi phần không đặt tên zip
        _bo_ten_zip(may_nhap, c)
        r2 = kh.get(_duong_zip(c), headers=sua, params={'phan': 'Phần 1'})
        assert r2.status_code == 200, r2.text
        _la_rust(r2, ben)
        assert 'ocr_chia.zip' in r2.headers['content-disposition']
        return r.content

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip(a, b)), kq


def test_a3_phan_khong_con_va_khong_quyen(may_nhap):
    def lam(c, kh, ben):
        sua, xem = c['h']['nv'], c['h']['xem']
        duong = _duong_zip(c)
        ra = [kh.get(duong, headers=sua, params={'phan': 'Phần 9'}),
              kh.get(f"/api/v1/phien-ocr/{c['po_chia']}/chia-gop/khong_co/zip", headers=sua, params={'phan': 'Phần 1'}),
              kh.get(duong, headers=xem, params={'phan': 'Phần 1'}),
              kh.get(duong, params={'phan': 'Phần 1'})]
        if ben == 'rust':
            for r in ra:
                assert r.headers.get('x-banin-cua') == 'rust', r.headers
        return ra

    a, b = _doi(may_nhap, lam)
    assert [r.status_code for r in a] == [404, 404, 403, 401]
    for x, y in zip(a, b):
        assert not (kq := _so_tra_loi(x, y, ())), kq


def test_a3_khong_nhan_range_tra_du_than(may_nhap):
    def lam(c, kh, ben):
        sua = c['h']['nv']
        r = kh.get(_duong_zip(c), headers=sua, params={'phan': 'Phần 1'})
        assert r.status_code == 200, r.text
        _la_rust(r, ben)
        t = kh.get(_duong_zip(c), headers={**sua, 'Range': 'bytes=10-'}, params={'phan': 'Phần 1'})
        assert t.status_code == 200, t.text                      # dựng lại mỗi lần: không nhận Range, luôn đủ thân
        _la_rust(t, ben)
        assert 'content-range' not in t.headers and t.headers['accept-ranges'] == 'none'
        return r.content, t.content

    (a1, a2), (b1, b2) = _doi(may_nhap, lam)
    assert not (kq := _so_zip(a1, a2)), kq
    assert not (kq := _so_zip(b1, b2)), kq
    assert not (kq := _so_zip(a1, b1)), kq


def test_a3_mot_dong_nhat_ky_moi_luot_tai(may_nhap):
    def lam(c, kh, ben):
        sua = c['h']['nv']
        for _ in range(2):
            r = kh.get(_duong_zip(c), headers=sua, params={'phan': 'Phần 1'})
            assert r.status_code == 200, r.text
            _la_rust(r, ben)
        nk = _nhat_ky_tai(may_nhap)
        assert len(nk) == 2
        assert all(s == {'phien': PHIEN_MAY, 'lan_chia': c['lan']['id'], 'phan': 'Phần 1',
                        'so_tep': 1, 'thieu_tep': [], 'tu_byte': 0} for s in nk)
        return nk

    a, b = _doi(may_nhap, lam)
    # `lan_chia` là mã theo giờ chia nên hai lượt gieo (Python rồi cửa) khác nhau là đúng — chuẩn hóa trước khi so.
    assert [{**s, 'lan_chia': 'LAN_CHIA'} for s in a] == [{**s, 'lan_chia': 'LAN_CHIA'} for s in b]


def test_a3_tep_thieu_trong_kho_bo_qua_va_ghi_nhat_ky(may_nhap):
    def lam(c, kh, ben):
        _tep_kho(may_nhap, S['s1']).unlink()                    # PDF HS1 mất khỏi kho (không dấu .drive)
        sua = c['h']['nv']
        r = kh.get(_duong_zip(c), headers=sua, params={'phan': 'Phần 1'})
        assert r.status_code == 200, r.text
        _la_rust(r, ben)
        z = zipfile.ZipFile(io.BytesIO(r.content))
        assert f'{GOC_ZIP}/ho_so/HS1/HS1-GCN.pdf' not in z.namelist() and f'{GOC_ZIP}/{BANG}' in z.namelist()
        nk = _nhat_ky_tai(may_nhap)
        assert len(nk) == 1 and nk[0]['thieu_tep'] == ['HS1/HS1-GCN.pdf'] and nk[0]['so_tep'] == 0
        return r.content

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip(a, b)), kq


def test_a3_tep_chi_con_tren_drive_nhuong_python(may_nhap):
    def lam(c, kh, ben):
        _tep_kho(may_nhap, S['s1']).unlink()
        dau = may_nhap.kho / '.drive' / S['s1'][:2] / S['s1'][2:4] / S['s1']
        dau.parent.mkdir(parents=True, exist_ok=True)
        dau.write_bytes(b'')                                    # dấu .drive: tệp chỉ còn trên Drive
        sua = c['h']['nv']
        r = kh.get(_duong_zip(c), headers=sua, params={'phan': 'Phần 1'})
        assert r.status_code == 200, r.text
        if ben == 'rust':
            assert r.headers.get('x-banin-cua', 'python') == 'python'     # bản Rust nhường, Python trả lời
        nk = _nhat_ky_tai(may_nhap)
        assert len(nk) == 1 and nk[0]['thieu_tep'] == ['HS1/HS1-GCN.pdf']
        return r.content

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip(a, b)), kq


# ------------------------------------------------------------------------------------------------------------ A4 cấp vé tải
def test_a4_cap_ve_200(may_nhap):
    def lam(c, kh, ben):
        sua = c['h']['nv']
        r = kh.post(_duong_ve(c), headers=sua, json={'phan': 'Phần 2'})
        assert r.status_code == 200, r.text
        _la_rust(r, ben)
        ve = r.json()
        assert set(ve) == {'duong', 'ten', 'co', 'het_han_giay'}
        assert ve['duong'].startswith('/api/v1/tai-zip-chia/') and ve['ten'] == f'{PHIEN_MAY}__Phần 2.zip'
        assert ve['het_han_giay'] == 43200
        t = kh.get(ve['duong'])                                  # không gửi Authorization: vé là quyền
        assert t.status_code == 200 and len(t.content) == ve['co'] == int(t.headers['content-length'])
        z = zipfile.ZipFile(io.BytesIO(t.content))
        assert sorted(z.namelist()) == sorted([f'{GOC_ZIP}/{BANG}', f'{GOC_ZIP}/manifest.json', f'{GOC_ZIP}/tong_ket.json',
                                               f'{GOC_ZIP}/ho_so/HS2/HS2.json', f'{GOC_ZIP}/ho_so/HS2/HS2-GCN.pdf'])
        assert not [n for n in z.namelist() if '/HS3/' in n]    # HS3 chưa có hồ sơ trên máy chủ
        assert z.read(f'{GOC_ZIP}/ho_so/HS2/HS2-GCN.pdf') == TEP['s2']
        dong, aa, dau = _bang_xlsx(z.read(f'{GOC_ZIP}/{BANG}'))
        # Phần 2 giao cả HS2 và HS3 (dau[3]) nên bảng lọc có cả hai hồ sơ, không chỉ HS2
        assert dong == [('HS2#1', 'HS2', 'LÊ VĂN C'), ('HS3#1', 'HS3', 'PHẠM THỊ D')] and aa == {'HS2#1': 120.0, 'HS3#1': ''} \
            and dau[3] == ['HS2', 'HS3']
        with sessionmaker_(may_nhap) as p:
            vt = p.execute(select(M.DownloadTicket).where(M.DownloadTicket.loai == 'zip_chia')).scalar_one()
            assert (vt.du_lieu['ma_chia'], vt.du_lieu['phan']) == (c['lan']['id'], 'Phần 2')
            assert sorted(m[0] for m in vt.du_lieu['goi']['muc']) == sorted(z.namelist())
        return t.content

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip(a, b)), kq


def test_a4_phan_khong_con_va_khong_quyen(may_nhap):
    def lam(c, kh, ben):
        sua, xem = c['h']['nv'], c['h']['xem']
        duong = _duong_ve(c)
        ra = [kh.post(duong, headers=sua, json={'phan': 'Phần 9'}),
              kh.post(f"/api/v1/phien-ocr/{c['po_chia']}/chia-gop/khong_co/ve-tai", headers=sua, json={'phan': 'Phần 1'}),
              kh.post(duong, headers=xem, json={'phan': 'Phần 1'}),
              kh.post(duong, json={'phan': 'Phần 1'}),
              kh.post(duong, headers=sua, json={}),
              kh.post(duong, headers=sua, json={'phan': ''}),
              kh.post(duong, headers=sua, json={'phan': 'x' * 201})]
        if ben == 'rust':
            for r in ra:
                assert r.headers.get('x-banin-cua') == 'rust', r.headers
        return ra

    a, b = _doi(may_nhap, lam)
    assert [r.status_code for r in a] == [404, 404, 403, 401, 422, 422, 422]
    for x, y in zip(a, b):
        assert not (kq := _so_tra_loi(x, y, ())), kq


def test_a4_tai_bang_ve_dung_byte_da_cap(may_nhap):
    def lam(c, kh, ben):
        sua = c['h']['nv']
        r = kh.post(_duong_ve(c), headers=sua, json={'phan': 'Phần 1'})
        assert r.status_code == 200, r.text
        _la_rust(r, ben)
        ve = r.json()
        assert ve['het_han_giay'] == 43200
        r1 = kh.get(ve['duong'])
        r2 = kh.get(ve['duong'])
        assert r1.status_code == r2.status_code == 200
        assert r1.content == r2.content and len(r1.content) == ve['co']    # gói giữ trong vé: đúng từng byte
        assert r1.headers['accept-ranges'] == 'bytes' and r1.headers.get('etag')
        t = kh.get(ve['duong'], headers={'Range': 'bytes=1-', 'If-Range': r1.headers['etag']})
        assert t.status_code == 206 and r1.content[:1] + t.content == r1.content
        nk = _nhat_ky_tai(may_nhap)
        assert len(nk) == 2 and all(s['phan'] == 'Phần 1' and s['tu_byte'] == 0 for s in nk)  # tải trọn gói 2 lần: 2 dòng
        return r1.content

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_zip(a, b)), kq


def test_a4_ve_het_han_404(may_nhap):
    def lam(c, kh, ben):
        sua = c['h']['nv']
        r = kh.post(_duong_ve(c), headers=sua, json={'phan': 'Phần 2'})
        assert r.status_code == 200, r.text
        _la_rust(r, ben)
        ve = r.json()
        with sessionmaker_(may_nhap) as p:
            p.execute(M.DownloadTicket.__table__.update().values(het_han_luc=datetime(2026, 11, 1, tzinfo=timezone.utc)))
            p.commit()
        t = kh.get(ve['duong'])
        assert t.status_code == 404 and 'hết hạn' in t.json()['loi'], t.text
        return t

    a, b = _doi(may_nhap, lam)
    assert not (kq := _so_tra_loi(a, b, ())), kq


def test_a4_ve_cua_nguoi_bi_thu_quyen_hoac_bi_khoa(may_nhap):
    def lam_thu_quyen(c, kh, ben):
        sua = c['h']['nv']
        r = kh.post(_duong_ve(c), headers=sua, json={'phan': 'Phần 1'})
        assert r.status_code == 200, r.text
        _la_rust(r, ben)
        ve = r.json()
        with sessionmaker_(may_nhap) as p:
            p.execute(M.LocalityPermission.__table__.update().where(M.LocalityPermission.dia_ban_id == c['db0']).values(vai='xem'))
            p.commit()
        t = kh.get(ve['duong'])
        assert t.status_code == 404 and 'Tải ZIP' in t.json()['loi'], t.text
        return t

    def lam_khoa(c, kh, ben):
        sua = c['h']['nv']
        r = kh.post(_duong_ve(c), headers=sua, json={'phan': 'Phần 1'})
        assert r.status_code == 200, r.text
        _la_rust(r, ben)
        ve = r.json()
        with sessionmaker_(may_nhap) as p:
            p.execute(M.User.__table__.update().where(M.User.id == c['id_nv']).values(khoa=True))
            p.commit()
        t = kh.get(ve['duong'])
        assert t.status_code == 404 and 'Tải ZIP' in t.json()['loi'], t.text
        return t

    for lam in (lam_thu_quyen, lam_khoa):
        a, b = _doi(may_nhap, lam)
        assert not (kq := _so_tra_loi(a, b, ())), kq


# ------------------------------------------------------------------------------------------------------------ bảng của cửa
def test_moi_tuyen_co_trong_bang():
    """Mỗi tuyến của file này có dòng trong bảng của cửa (tep / tuyến ghi) — người gộp thêm theo GHI-CHU.md."""
    tep = (GOC / 'rust/crates/may_chu/src/tep/mod.rs').read_text(encoding='utf-8')
    ghi = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text(encoding='utf-8')
    assert '"/api/v1/phien-ocr/{id}/chia-gop/{chu}/zip", chia::tai_zip, ghi' in tep
    assert '"/api/v1/phien-ocr/{id}/chia-gop/{ten}/ve-tai", chia_gop::cap_ve_tai' in ghi
    assert re.search(r'^mod chia_gop;$', ghi, re.M)
