"""Các tuyến "ảnh" của trang Tiếp nhận qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/tiep_nhan_anh.rs, tep/tiep_nhan.rs) ghi CSDL, kho tệp
và trả lời đúng như máy chủ Python: Chỉnh 4 góc (`…/trang/{id}/nan`), Thu hồi (`…/thu-hoi`), Dọn ảnh cũ (`…/tiep-nhan/don-anh`), xem ảnh
trang (`GET …/trang/{id}/anh` — chỉ ảnh bản Python trả nguyên byte: ảnh gốc, khung Chỉnh 4 góc, bản làm rõ GT đã có sẵn; lượt xem ghi
nhật ký `xem_giay_to` gộp theo giờ — BM-7, so trong ảnh chụp bảng nhat_ky).

Cách so như test_cua_rust_tiep_nhan.py: cùng dữ liệu gieo (ảnh JPEG thật trong kho tệp, bản làm rõ dựng sẵn), cùng chuỗi yêu cầu chạy lần
lượt — lần một gọi thẳng Python, lần hai qua cửa (`rust ghi *`) — rồi so từng trả lời (mã, header, thân từng byte), ảnh chụp mọi bảng và
các tệp trong kho. Bước bản Rust phải nhường Python (ảnh phải nắn / xoay / thu nhỏ / làm rõ, bìa đổi → đọc mã bìa, thu hồi phải gỡ kết quả
OCR / hồ sơ quét, thân dạng lạ) nằm trong chuỗi với mong = 'python'. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay chế độ HTTP thật."""

import hashlib
import io
import re
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from PIL import Image
from sqlalchemy import func

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN
from trung_tam.cau_hinh import Config
from trung_tam.kho_tep import FileStore

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import B, _anh, _bo_dem, _dien, _gieo, _so_anh, _so_tra_loi, _tra_bo_dem, sessionmaker_


def _jpeg(w, h, mau):
    b = io.BytesIO()
    Image.new('RGB', (w, h), mau).save(b, 'JPEG', quality=90)
    return b.getvalue()


ANH = [_jpeg(120 + i, 90 + i, (20 * i, 200 - 15 * i, 60)) for i in range(12)]      # nắn theo GOC còn cạnh ≥ 32 (nan.SIDE_TO_MISSING)
LAM_RO = [_jpeg(50, 32, (1, 2, 3)), _jpeg(52, 33, (9, 8, 7)), _jpeg(30, 20, (5, 5, 5))]
MAT = hashlib.sha256(b'tep khong con trong kho').hexdigest()
GOC = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi, cùng CSDL thử và cùng thư mục kho tệp."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_tiep_nhan_anh')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten, m.kho = tm, engine_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.kho.mkdir()
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    m.ds_cua = []
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        m.cua = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        m.ds_cua.append(m.cua)
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        yield m
        m.py.close()
        m.rs.close()
    finally:
        for c in m.ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


# ------------------------------------------------------------------------------------------------------------ dữ liệu gieo
def _ghi_kho(m, sha, du_lieu):
    p = m.kho / sha[:2] / sha[2:4] / sha
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(du_lieu)


def _gieo_anh(m):
    """_gieo của test_cua_rust_ghi + hồ sơ tiếp nhận có ảnh thật trong kho, bản làm rõ, việc OCR, phiên OCR, hồ sơ quét."""
    for p in sorted(m.kho.rglob('*'), reverse=True):
        p.unlink() if p.is_file() else p.rmdir()
    c = _gieo(m)
    kho = FileStore(m.kho)
    hom_nay = TN.today()
    cu = func.now() - timedelta(hours=1)
    with sessionmaker_(m) as p:
        tep = []
        for du_lieu in ANH:
            sha = hashlib.sha256(du_lieu).hexdigest()
            _ghi_kho(m, sha, du_lieu)
            t = M.FileRecord(sha256=sha, co=len(du_lieu))
            p.add(t)
            p.flush()
            tep.append(t)
        mat = M.FileRecord(sha256=MAT, co=9)
        p.add(mat)
        p.flush()
        nv, ad, db = c['id_nv'], c['id_admin'], c['db0']

        def lam_ro(i, goc, du_lieu):
            d = TN._sharpen_path(kho, tep[i].sha256, goc)
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_bytes(du_lieu)
        lam_ro(3, None, LAM_RO[0])                           # GT ra hình thẻ, không góc
        lam_ro(4, GOC, LAM_RO[1])                            # GT có góc
        lam_ro(7, None, LAM_RO[2])                           # bị dọn cùng ảnh gốc
        lam_ro(7, GOC, LAM_RO[2])

        def hs(ten, trang_thai='dang_chup', nguoi=nv, ngay=hom_nay, trang=(), thon='Alpha', **kw):
            h = M.IntakeDossier(dia_ban_id=db, ngay=ngay, thon=thon, trang_thai=trang_thai, nguoi_dung_id=nguoi, ten_thiet_bi='Máy', tao_luc=cu,
                         sua_luc=cu, **kw)
            p.add(h)
            p.flush()
            c[ten] = h.id
            for j, (loai, stt, t, kw_t) in enumerate(trang):
                tr = M.IntakePage(ho_so_id=h.id, loai=loai, stt=stt, tep_id=(mat if t is None else tep[t]).id, rong=kw_t.get('rong', 100),
                               cao=kw_t.get('cao', 150), xoay=kw_t.get('xoay', 0), goc=kw_t.get('goc'), canh_bao=[], tao_luc=cu)
                p.add(tr)
                p.flush()
                c[f'{ten}_t{j}'] = tr.id
            return h

        the = {'rong': 856, 'cao': 540}
        # xem ảnh / Chỉnh 4 góc
        hs('a1', ma='AA 100001', khoa_ma='AA100001', ma_nguon='dien_thoai', trang=(
            ('GCN', 1, 0, {}), ('GCN', 2, 1, {'xoay': 90}), ('GCN', 3, 2, {'goc': GOC}), ('GT', 1, 3, the), ('GT', 2, 4, {'goc': GOC}),
            ('GT', 3, 5, the), ('GT', 4, 3, {**the, 'xoay': 180}), ('GCN', 4, None, {}),
            ('GCN', 5, 0, {'goc': [[0, 0], [1, 0], [1, 1], [0, 1]]})))                     # góc số nguyên trong JSONB
        hs('a2', trang=(('GCN', 1, None, {}),))                                          # bìa máy chủ đọc mã → đổi góc bìa là nhường
        hs('a3', 'cho_chuyen', ma='AA 100003', khoa_ma='AA100003', ma_nguon='rapidocr', trang=(('GCN', 1, 0, {}), ('GCN', 2, 1, {})))
        # thu hồi
        ho_so_viec = lambda *ten: [{'id': c[t], 'ma': t.upper(), 'tep': [{'ten': 'x.pdf', 'sha256': 'c' * 64}]} for t in ten]
        chuyen = lambda viec=None, **kw: {'luc': '2026-11-20T10:00:00+07:00', 'ly_do': '', 'tep': [{'ten': 'a.pdf', 'sha256': 'c' * 64,
                                                                                                    'so_trang': 1}],
                                          **({'viec_id': viec} if viec else {}), **kw}
        for i, thon in ((1, 'Alpha'), (2, 'Alpha'), (3, 'Beta'), (4, 'Alpha'), (5, 'Delta'), (6, 'Gamma'), (7, 'Beta'), (10, 'Epsilon')):
            hs(f'r{i}', 'da_chuyen', thon=thon, ma=f'AB 20000{i}', khoa_ma=f'AB20000{i}')
        hs('r8', 'da_chuyen', nguoi=ad, thon='Beta', ma='AB 200008', khoa_ma='AB200008', chuyen=chuyen())
        hs('r9', 'cho_chuyen', ma='AB 200009', khoa_ma='AB200009')

        def viec(trang_thai, khoa, ts=None):
            v = M.Job(dia_ban_id=db, loai='ocr', trang_thai=trang_thai, khoa_trung=khoa, tham_so=ts or {})
            p.add(v)
            p.flush()
            return v.id
        v1 = viec('cho', 'ocr:ocr_alpha', {'nguon': 'tiep_nhan', 'loai_ho_so': 'gcn', 'thon': 'Alpha', 'ho_so': ho_so_viec('r1', 'r2')})
        v2 = viec('xong', 'ocr:ocr_beta')
        viec('dang_lam', 'ocr:ocr_gamma#1')
        v4 = viec('cho', 'ocr:ocr_epsilon', {'don_vi': 'Epsilon', 'ho_so': ho_so_viec('r10')})
        for ten, ch in (('r1', chuyen(v1)), ('r2', chuyen(v1)), ('r3', chuyen(v2)), ('r4', chuyen()), ('r5', chuyen()), ('r6', chuyen()),
                        ('r7', chuyen(don_anh='2026-11-21T08:00:00+07:00')), ('r10', chuyen(v4))):
            p.get(M.IntakeDossier, c[ten]).chuyen = ch
        p.add(M.OcrSession(dia_ban_id=db, ma='ocr_alpha'))
        p.add(M.ScannedDossier(dia_ban_id=db, loai='gcn', don_vi='Delta', duong='AB 200005/AB 200005 - GCN.pdf', tep_id=tep[0].id))
        # dọn ảnh cũ
        xa, gan = hom_nay - timedelta(days=40), hom_nay - timedelta(days=10)
        hs('d1', 'da_chuyen', ngay=xa, ma='AC 1', chuyen=chuyen(), trang=(('GCN', 1, 6, {}), ('GT', 1, 7, {})))
        hs('d3', 'da_chuyen', nguoi=ad, ngay=xa, ma='AC 3', trang=(('GCN', 1, 9, {}),))
        hs('d4', 'da_chuyen', ngay=xa, ma='AC 4', chuyen=chuyen())
        hs('d5', 'da_chuyen', ngay=xa, ma='AC 5', chuyen={}, trang=(('GCN', 1, 10, {}), ('GCN', 2, 11, {})))
        # câu chọn hồ sơ của don_anh không ORDER BY (thứ tự sự kiện theo kế hoạch của PostgreSQL — chỉ mục (dia_ban_id, ngay) hay quét
        # tuần tự): gieo theo thứ tự ngày để hai kế hoạch ra cùng một thứ tự
        hs('d2', 'huy', ngay=hom_nay - timedelta(days=35), trang=(('GCN', 1, 8, {}),))
        hs('d6', 'dang_chup', trang=(('GCN', 1, 10, {}),))                                # còn dùng tệp 10: tệp giữ lại
        hs('d7', 'cho_chuyen', ngay=xa, ma='AC 7', trang=(('GCN', 1, 11, {}),))
        hs('d8', 'da_chuyen', ngay=gan, ma='AC 8', trang=(('GCN', 1, 9, {}),))
        p.commit()
    c['truoc_5'] = (hom_nay - timedelta(days=5)).isoformat()
    return c


# ------------------------------------------------------------------------------------------------------------ chuỗi yêu cầu
HS = '/api/v1/tiep-nhan'
A1 = HS + '/{a1}/trang/'
GIO_HS = ('gio', 'dang_nhan')
G_BIA = [[0.05, 0.05], [0.95, 0.04], [0.96, 0.95], [0.04, 0.96]]
G_XOAY = [[0.1, 0.2], [0.9, 0.1], [0.8, 0.9], [0.2, 0.8]]

BUOC = [
    # --- xem ảnh trang (trước mọi lệnh ghi: chưa đổi góc, chưa dọn ảnh)
    B('anh_goc', 'nv', 'GET', A1 + '{a1_t0}/anh'),
    B('anh_xoay', 'nv', 'GET', A1 + '{a1_t1}/anh', 'python'),
    B('anh_nan', 'nv', 'GET', A1 + '{a1_t2}/anh', 'python'),
    B('anh_khung', 'nv', 'GET', A1 + '{a1_t2}/anh?nan=false'),
    B('anh_khung_0', 'nv', 'GET', A1 + '{a1_t2}/anh?nan=0&x=1'),
    B('anh_nan_yes', 'nv', 'GET', A1 + '{a1_t2}/anh?nan=yes', 'python'),
    B('anh_nan_lap', 'nv', 'GET', A1 + '{a1_t0}/anh?nan=1&nan=0', 'python'),
    B('anh_canh', 'nv', 'GET', A1 + '{a1_t0}/anh?canh=200', 'python'),
    B('anh_canh_sai', 'nv', 'GET', A1 + '{a1_t0}/anh?canh=5', 'python'),
    B('anh_gt_lam_ro', 'nv', 'GET', A1 + '{a1_t3}/anh'),
    B('anh_gt_goc_lam_ro', 'nv', 'GET', A1 + '{a1_t4}/anh'),
    B('anh_gt_khung', 'nv', 'GET', A1 + '{a1_t4}/anh?nan=false'),
    B('anh_gt_chua_lam_ro', 'nv', 'GET', A1 + '{a1_t5}/anh', 'python'),
    B('anh_gt_xoay', 'nv', 'GET', A1 + '{a1_t6}/anh', 'python'),
    B('anh_mat_tep', 'nv', 'GET', A1 + '{a1_t7}/anh', 'python'),
    B('anh_trang_khac', 'nv', 'GET', A1 + '{a2_t0}/anh'),
    B('anh_khong_co', 'nv', 'GET', HS + '/999999/trang/{a1_t0}/anh'),
    B('anh_khong_quyen', 'nv2', 'GET', A1 + '{a1_t0}/anh'),
    B('anh_chua_dang_nhap', None, 'GET', A1 + '{a1_t0}/anh'),
    B('anh_chi_xem', 'xem', 'GET', A1 + '{a1_t3}/anh'),
    B('anh_admin', 'admin', 'GET', A1 + '{a1_t0}/anh'),
    # --- Chỉnh 4 góc
    B('nan_bia', 'nv', 'POST', A1 + '{a1_t0}/nan', khoa='k-nan', json={'goc': G_BIA}),
    B('nan_bia_lai', 'nv', 'POST', A1 + '{a1_t0}/nan', khoa='k-nan', json={'goc': G_BIA}),
    B('nan_xoay', 'nv', 'POST', A1 + '{a1_t1}/nan', json={'goc': G_XOAY, 'rev': 2}),
    B('nan_xoay_cung_goc', 'nv', 'POST', A1 + '{a1_t1}/nan', json={'goc': G_XOAY}),
    B('nan_so_nguyen', 'nv', 'POST', A1 + '{a1_t4}/nan', json={'goc': [[0, 0], [1, 0], [1, 1], [0, 1]]}),
    B('nan_bo', 'nv', 'POST', A1 + '{a1_t2}/nan', json={'goc': None}),
    B('nan_bo_lai', 'nv', 'POST', A1 + '{a1_t2}/nan', json={}),
    B('nan_bo_chua_co', 'nv', 'POST', A1 + '{a1_t5}/nan', json={'rev': None}),
    # gửi lại đúng góc số nguyên đang có (bằng nhau nên không ghi) / góc mới có -0.0: bản Python trả góc đọc lại từ JSONB (số nguyên giữ,
    # -0.0 thành 0.0) — không phải danh sách số thực vừa gán
    B('nan_so_nguyen_cu', 'nv', 'POST', A1 + '{a1_t8}/nan', json={'goc': [[0, 0], [1, 0], [1, 1], [0, 1]]}),
    B('nan_am_khong', 'nv', 'POST', A1 + '{a1_t8}/nan', json={'goc': [[-0.0, 0.0], [0.9, 0.0], [1, 1], [0, 1]]}),
    B('nan_thieu_diem', 'nv', 'POST', A1 + '{a1_t2}/nan', json={'goc': [[0, 0], [1, 0], [1, 1]]}),
    B('nan_rong', 'nv', 'POST', A1 + '{a1_t2}/nan', json={'goc': []}),
    B('nan_diem_le', 'nv', 'POST', A1 + '{a1_t2}/nan', json={'goc': [[0], [1, 0], [1, 1], [0, 1]]}),
    B('nan_ngoai_anh', 'nv', 'POST', A1 + '{a1_t2}/nan', json={'goc': [[0, 0], [1.2, 0], [1, 1], [0, 1]]}),
    B('nan_thu_tu', 'nv', 'POST', A1 + '{a1_t2}/nan', json={'goc': [[0, 0], [0, 1], [1, 1], [1, 0]]}),
    B('nan_nho', 'nv', 'POST', A1 + '{a1_t2}/nan', json={'goc': [[0, 0], [0.2, 0], [0.2, 0.2], [0, 0.2]]}),
    B('nan_xoay_vuong', 'nv', 'POST', A1 + '{a1_t1}/nan', json={'goc': GOC}),
    B('nan_dai', 'nv', 'POST', A1 + '{a1_t2}/nan', json={'goc': [[0, 0]] * 5}),
    B('nan_chu', 'nv', 'POST', A1 + '{a1_t2}/nan', 'python', json={'goc': [['0.1', 0.1], [1, 0], [1, 1], [0, 1]]}),
    B('nan_khong_mang', 'nv', 'POST', A1 + '{a1_t2}/nan', 'python', json={'goc': 'abc'}),
    B('nan_rev_cu', 'nv', 'POST', A1 + '{a1_t2}/nan', json={'goc': None, 'rev': 1}),
    B('nan_trang_khac', 'nv', 'POST', A1 + '{a2_t0}/nan', json={}),
    B('nan_da_chuyen', 'nv', 'POST', HS + '/{r3}/trang/{a1_t0}/nan', json={}),
    B('nan_doc_bia', 'nv', 'POST', HS + '/{a2}/trang/{a2_t0}/nan', 'python', json={'goc': G_BIA}),
    B('nan_bia_rapidocr_khong_doi', 'nv', 'POST', HS + '/{a3}/trang/{a3_t1}/nan', json={'goc': G_BIA}),
    B('nan_khong_quyen', 'nv2', 'POST', A1 + '{a1_t2}/nan', json={}),
    B('nan_chi_xem', 'xem', 'POST', A1 + '{a1_t2}/nan', json={}),
    B('nan_khong_co', 'nv', 'POST', HS + '/999999/trang/{a1_t2}/nan', json={}),
    B('nan_chua_dang_nhap', None, 'POST', A1 + '{a1_t2}/nan', json={}),
    # --- Thu hồi
    B('th_bo_khoi_viec', 'nv', 'POST', HS + '/{r1}/thu-hoi', khoa='k-th', bo=GIO_HS, json={}),
    B('th_bo_khoi_viec_lai', 'nv', 'POST', HS + '/{r1}/thu-hoi', khoa='k-th', bo=GIO_HS, json={}),
    B('th_huy_viec', 'nv', 'POST', HS + '/{r2}/thu-hoi', bo=GIO_HS, json={'rev': 1}),
    B('th_rev_cu', 'nv', 'POST', HS + '/{r3}/thu-hoi', bo=GIO_HS, json={'rev': 7}),
    B('th_khong_con_gi', 'nv', 'POST', HS + '/{r3}/thu-hoi', bo=GIO_HS, json={}),
    B('th_go_phien', 'nv', 'POST', HS + '/{r4}/thu-hoi', 'python', bo=GIO_HS, json={}),
    B('th_go_ho_so_quet', 'nv', 'POST', HS + '/{r5}/thu-hoi', 'python', bo=GIO_HS, json={}),
    B('th_dang_ocr', 'nv', 'POST', HS + '/{r6}/thu-hoi', json={}),
    B('th_da_don_anh', 'nv', 'POST', HS + '/{r7}/thu-hoi', json={}),
    B('th_nguoi_khac', 'nv', 'POST', HS + '/{r8}/thu-hoi', json={}),
    B('th_admin', 'admin', 'POST', HS + '/{r8}/thu-hoi', bo=GIO_HS, json={}),
    B('th_chua_chuyen', 'nv', 'POST', HS + '/{r9}/thu-hoi', json={}),
    B('th_viec_don_vi', 'nv', 'POST', HS + '/{r10}/thu-hoi', bo=GIO_HS, json={}),
    B('th_lai_da_thu_hoi', 'nv', 'POST', HS + '/{r1}/thu-hoi', json={}),
    B('th_khong_quyen', 'nv2', 'POST', HS + '/{r3}/thu-hoi', json={}),
    B('th_rev_chu', 'nv', 'POST', HS + '/{r3}/thu-hoi', 'python', json={'rev': '1'}),
    B('th_khong_than', 'nv', 'POST', HS + '/{r3}/thu-hoi', 'python'),
    # --- Dọn ảnh cũ
    B('don_mac_dinh', 'nv', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan/don-anh', khoa='k-don', json={}),
    B('don_mac_dinh_lai', 'nv', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan/don-anh', khoa='k-don', json={}),
    B('don_lan_hai', 'nv', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan/don-anh', json={'truoc_ngay': None}),
    B('don_tuong_lai', 'nv', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan/don-anh', json={'truoc_ngay': '2099-01-01'}),
    B('don_ngay_sai', 'nv', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan/don-anh', 'python', json={'truoc_ngay': 'x'}),
    B('don_ngay_so', 'nv', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan/don-anh', 'python', json={'truoc_ngay': 20261101}),
    B('don_chi_xem', 'xem', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan/don-anh', json={}),
    B('don_khong_dia_ban', 'nv', 'POST', '/api/v1/dia-ban/999999/tiep-nhan/don-anh', json={}),
    B('don_admin', 'admin', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan/don-anh', json={'truoc_ngay': '{truoc_5}'}),
    B('don_xong_xem_anh', 'admin', 'GET', HS + '/{d6}/trang/{d6_t0}/anh'),
]
TUYEN = {('GET', '/api/v1/tiep-nhan/{id}/trang/{id}/anh')}


def _kho(m):
    return {str(p.relative_to(m.kho)).replace('\\', '/'): hashlib.sha256(p.read_bytes()).hexdigest() for p in m.kho.rglob('*') if p.is_file()}


def _chay(m, kh):
    c = _gieo_anh(m)
    ra = []
    for b in BUOC:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw))
    return ra, _anh(m), _kho(m)


def _tuyen_cua_file():
    chu = (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')
    return {(pt, d) for pt, d in re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)",\s*tiep_nhan_anh::', chu)}


def test_chuoi_yeu_cau_trung_ban_python(may):
    ra_py, anh_py, kho_py = _chay(may, may.py)
    ra_rs, anh_rs, kho_rs = _chay(may, may.rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        if a.headers.get('content-type') == 'image/jpeg' and a.content != r.content:
            lech.append(f'{b["ten"]}: ảnh khác byte')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    # lượt xem ảnh trang (BM-7): mỗi người + hồ sơ + GCN / GT một dòng, bản Rust ghi đúng như Python (so ở _so_anh trên)
    xem = sorted((d['email'], d['doi_tuong_id'], d['sau']) for d in anh_rs['nhat_ky'] if d['hanh_dong'] == 'xem_giay_to')
    assert len(xem) == len(set(xem)) and {s for _, _, s in xem} >= {'{"ma": "AA 100001", "giay": "Ảnh trang GCN"}', '{"ma": "AA 100001", "giay": "Ảnh trang GT"}'}, xem
    assert kho_py == kho_rs, (sorted(set(kho_py.items()) ^ set(kho_rs.items())))
    # dọn ảnh: ảnh gốc + bản làm rõ của tệp không còn ai dùng đã xóa khỏi kho; tệp còn dùng (d6) giữ lại
    sha = [hashlib.sha256(x).hexdigest() for x in ANH]
    con = {k.rsplit('/', 1)[-1] for k in kho_rs if not k.startswith('.')}
    assert not {sha[i] for i in (6, 7, 8, 9)} & con and {sha[i] for i in (3, 4, 10, 11)} <= con
    assert not any(sha[7] in k for k in kho_rs) and sum(k.startswith('.lam_ro_gt/') for k in kho_rs) == 2
    tra = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    # so JSON coi -0.0 == 0.0: so thêm chữ của góc trang vừa sửa
    goc_chu = lambda r: re.findall(r'"goc":(\[\[[^"]*?\]\]),"goc_hien":(\[\[[^"]*?\]\])', r.text.replace(' ', ''))
    for ten in ('nan_so_nguyen_cu', 'nan_am_khong', 'nan_xoay'):
        a = next(r for b, r in zip(BUOC, ra_py) if b['ten'] == ten)
        assert goc_chu(a) == goc_chu(tra[ten]), ten
    assert '[[0.0,0.0],[0.9,0.0],[1.0,1.0],[0.0,1.0]]' in tra['nan_am_khong'].text.replace(' ', '')
    assert '"goc":[[0,0],[1,0],[1,1],[0,1]]' in tra['nan_so_nguyen_cu'].text.replace(' ', '')
    assert tra['anh_gt_lam_ro'].content == LAM_RO[0] and tra['anh_gt_goc_lam_ro'].content == LAM_RO[1]
    assert tra['anh_goc'].content == ANH[0] and tra['anh_khung'].content == ANH[2]
    assert tra['anh_goc'].headers['cache-control'] == 'private, max-age=86400'
    assert tra['don_mac_dinh'].json() == {'truoc_ngay': (TN.today() - timedelta(days=30)).isoformat(), 'ho_so': 3, 'trang': 5,
                                          'tep_xoa': 3}
    assert tra['don_admin'].json()['ho_so'] == 2
    assert tra['th_bo_khoi_viec'].json()['chuyen']['thu_hoi']['bo_khoi_viec'] is True
    assert list(tra['th_bo_khoi_viec'].json()['chuyen']) == ['ly_do', 'thu_hoi', 'truoc']
    ma = {r.status_code for r in ra_rs}
    assert {200, 401, 403, 404, 409, 422} <= ma, ma
    phat_lai = [b['ten'] for b, r in zip(BUOC, ra_rs) if r.headers.get('idempotent-replayed') == 'true']
    assert phat_lai == ['nan_bia_lai', 'th_bo_khoi_viec_lai', 'don_mac_dinh_lai'], phat_lai
    # mọi tuyến của file trong bảng của cửa đều được bản Rust làm thành công ít nhất một lần
    da_lam = {(b['pt'], re.sub(r'\{\w+\}|(?<=/)\d+(?=/|$)', '{id}', b['duong'].split('?')[0]).replace('/{db0}', '/{id}'))
              for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    thieu = (_tuyen_cua_file() | TUYEN) - da_lam
    assert not thieu, thieu


def test_bang_tuyen_khai_du():
    """Ba tuyến ghi + tuyến xem ảnh nằm trong bảng của cửa; các tuyến còn ở Python không lọt vào."""
    assert _tuyen_cua_file() == {('POST', '/api/v1/tiep-nhan/{id}/trang/{id}/nan'), ('POST', '/api/v1/tiep-nhan/{id}/thu-hoi'),
                                 ('POST', '/api/v1/dia-ban/{id}/tiep-nhan/don-anh')}
    goc = Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src'
    tep = (goc / 'tep/mod.rs').read_text('utf-8')
    assert 'tuyen_tep!("/api/v1/tiep-nhan/{id}/trang/{id}/anh", tiep_nhan::anh_trang, ghi)' in tep      # ghi nhật ký xem (BM-7)
    # /tripod/lenh/{ten}/anh sang Rust ở #934; doc-vung: tiep_nhan_doc_vung.rs; gửi trang: tiep_nhan_trang.rs (test_cua_rust_gui_trang.py)
    # /tiep-nhan/chuyen sang Rust ở #1002 (tuyen_ghi/tiep_nhan_chuyen.rs) — không còn cấm ở đây nữa.


def test_hang_so_khop_ban_python():
    goc = Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src'
    chu = (goc / 'tuyen_ghi/tiep_nhan_anh.rs').read_text('utf-8') + (goc / 'tep/tiep_nhan.rs').read_text('utf-8')
    assert f'THU_MUC_LAM_RO: &str = "{TN.FOLDER_SHARPEN}"' in chu
    assert f'NGAY_GIU_ANH: i32 = {TN.IMAGE_KEEP_DAYS};' in chu
    assert f'LECH_THE: f64 = {TN.CARD_MISMATCH};' in chu
    nan = TN.mod('nan')
    for cau in (nan.SENTENCE_ORDER, 'Cần đủ 4 góc, mỗi góc hai số', 'Góc nằm ngoài ảnh — chấm lại trong ảnh',
                'Vùng chọn quá nhỏ — chấm đúng 4 góc tờ giấy'):
        assert f'"{cau}"' in chu, cau
    assert nan.AREA_TO_MISSING == 0.05 and '< 0.05' in chu


def test_don_anh_nhuong_khi_viec_nen_qua_hang(may):
    """Kiểm chéo #931: TRUNG_TAM_NEN_HANG_VIEC=1 (bản Python xếp việc delete_image thay vì xóa tệp sau commit) → tuyến Dọn ảnh cũ của cửa
    nhường Python trước lần ghi đầu; không đặt thì cửa tự trả lời."""
    c = _gieo_anh(may)
    cua2 = Cua(may.cong_py, {**may.bien, 'BANIN_CUA_TAT': 'rust ghi *', 'TRUNG_TAM_NEN_HANG_VIEC': '1'}, may.tm / 'cua_nen.log')
    may.ds_cua.append(cua2)
    with httpx.Client(base_url=cua2.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
        r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/tiep-nhan/don-anh', headers=c['h']['nv'], json={'truoc_ngay': '2000-01-01'})
    assert r.status_code == 200, r.text
    assert r.headers.get('x-banin-cua', 'python') == 'python'
    r = may.rs.post(f'/api/v1/dia-ban/{c["db0"]}/tiep-nhan/don-anh', headers=c['h']['nv'], json={'truoc_ngay': '2000-01-01'})
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', (r.status_code, dict(r.headers))


def test_don_anh_xoa_tep_duoi_khoa_theo_sha(may):
    """Kiểm chéo #931 (khe TOCTOU): sau commit, cửa xóa từng tệp trong một giao dịch giữ khóa `tep:<sha256>` (tiep_nhan.khoa_tep) — lượt
    gửi ảnh cùng nội dung đang giữ khóa thì cửa chờ; lượt đó commit dòng `tep` thì cửa giữ tệp, các tệp khác vẫn xóa."""
    import threading

    from sqlalchemy import text

    from trung_tam import khoa_chung
    c = _gieo_anh(may)
    tat_ca = [hashlib.sha256(a).hexdigest() for a in ANH]
    kn = may.engine.connect()
    try:
        gd = kn.begin()
        for s in tat_ca:                                   # như nhan_trang đang dở cho mọi nội dung
            TN.file_lock(kn, s)
        kq = []
        x = threading.Thread(target=lambda: kq.append(may.rs.post(f'/api/v1/dia-ban/{c["db0"]}/tiep-nhan/don-anh', headers=c['h']['nv'],
                                                                   json={})))
        x.start()
        cho = None
        with may.engine.connect() as xem:
            for _ in range(1200):   # trần 60 s như _cho_khoa_tep: máy tải nặng (Kiểm #729) luồng tới khóa chậm hơn 10 s cũ
                # Lọc đúng CSDL này + khóa một số (objsubid = 1, pg_advisory_xact_lock(bigint)): pg_locks là của cả cụm, tiến trình
                # song song (-n) ở CSDL _gw* khác chờ cùng khóa tep:<sha> (nội dung ảnh cố định) cũng lọt vào nếu không lọc — tưởng
                # cửa đã chờ mà chưa (mẫu CHO_KHOA_SU_KIEN). Ghép classid/objid (hai nửa 32-bit không dấu, kiểu oid) ở Python:
                # ghép trong SQL bằng (classid::bigint << 32) | objid cho bigint CÓ DẤU (âm khi bit cao của classid = 1, tức
                # khoa_chung.so âm — khoảng nửa số sha), so với so() & (2**64 - 1) không dấu thì không bao giờ khớp: subset #734
                # pg_stat_activity thấy rõ luồng cửa active/Lock/advisory chờ pg_advisory_xact_lock mà test không nhận diện waiter.
                hang = {(c << 32) | o for c, o in xem.execute(text(
                    "SELECT classid::bigint, objid::bigint FROM pg_locks "
                    "WHERE locktype = 'advisory' AND NOT granted AND objsubid = 1 "
                    "AND database = (SELECT oid FROM pg_database WHERE datname = current_database())")).all()}
                cho = next((s for s in tat_ca if khoa_chung.lock_number('tep', s) & (2**64 - 1) in hang), None)
                if cho or not x.is_alive():
                    break
                x.join(0.05)
        # cửa đã commit, đang chờ khóa của một tệp; đỏ thì in kq + mọi khóa advisory đang chờ để biết
        # luồng chết sớm (kq có trả lời/lỗi) hay chờ khóa khác/không thấy waiter (Kiểm #730 assert False trần)
        if not (cho and x.is_alive()):
            with may.engine.connect() as xem:
                hoat_dong = xem.execute(text(
                    "SELECT pid, state, wait_event_type, wait_event, left(query, 120) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND pid <> pg_backend_pid()")).all()
            assert cho and x.is_alive(), (kq, [getattr(r, 'status_code', r) for r in kq],
                                          getattr(kq[0], 'text', '')[:500] if kq else '', hang, hoat_dong)
        kn.execute(text('INSERT INTO tep (sha256, co) VALUES (:s, 1)'), {'s': cho})       # lượt gửi lại cùng nội dung commit
        gd.commit()
    finally:
        kn.close()
    x.join(60)
    assert not x.is_alive() and kq, kq
    r = kq[0]
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text
    assert r.json()['tep_xoa'] >= 2
    kho = FileStore(may.kho)
    assert kho.path_of(cho).is_file()
    # việc xóa tệp chạy sau commit; máy tải nặng có thể chậm hơn trả lời — chờ tối đa 30 giây,
    # đỏ thì in trạng thái từng sha (còn dòng tep / còn tệp) + thân trả lời để biết kẹt ở đâu
    import time
    han = time.monotonic() + 30
    while True:
        with may.engine.connect() as xem:
            con = set(xem.execute(text('SELECT sha256 FROM tep')).scalars())
        trang_thai = {s[:8]: (s in con, kho.path_of(s).is_file()) for s in tat_ca}
        if any(s not in con and not kho.path_of(s).is_file() for s in tat_ca):          # tệp khác vẫn xóa
            break
        assert time.monotonic() < han, (r.json(), cho[:8], trang_thai)
        time.sleep(0.5)
