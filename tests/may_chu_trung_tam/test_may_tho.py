"""Máy thợ (GĐ5 — trung_tam/may_tho.py, routers/tho.py, tho.py): khóa thợ chỉ mở các tuyến của máy thợ và thu hồi được; hồ sơ quét chờ
OCR đẩy lên / đọc lại; xếp việc OCR; một lượt máy thợ làm việc OCR (Bước 4 thay bằng hàm giả ghi đúng thứ Bước 4 ghi) đưa hồ sơ, dòng
mới, ô đổi và thay đổi thư mục nguồn lên máy chủ — ô người rà soát vừa sửa trong lúc OCR chạy được giữ; mất việc thì dừng, không ghi gì;
Bước 4 lỗi mà không ra gì thì việc lỗi kèm câu của Bước 4."""

import json
import shutil
from datetime import date

import pytest
from sqlalchemy import select

from trung_tam import day_len, tho
from trung_tam import ho_so_quet as HQ
from trung_tam import may_tho as MT
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import viec as V

from .test_day_len import MA_DB, PHIEN_MAY, _gui, goc, kho  # noqa: F401 — fixture dùng chung
from .test_ho_so import _pdf


@pytest.fixture
def tho_khach(may_khach, khach_moi, vao):
    """→ (header admin, máy khách mang khóa thợ, id thiết bị thợ)."""
    admin = vao('admin@gmail.com', 'admin')
    r = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ thử'}, headers=admin)
    assert r.status_code == 200, r.text
    return admin, khach_moi({'Authorization': f'Bearer {r.json()["khoa"]}'}), r.json()['thiet_bi']['id']


def test_khoa_tho_chi_mo_tuyen_may_tho_va_thu_hoi_duoc(may_khach, vao, tho_khach):
    admin, kh, tb_id = tho_khach
    assert kh.get('/api/v1/toi').json()['thiet_bi']['loai'] == 'tho'
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json() == {'viec': None}
    for method, duong in (('GET', '/api/v1/dia-ban'), ('GET', '/api/v1/quan-tri/nguoi-dung'), ('POST', '/api/v1/quan-tri/may-tho'),
                          ('POST', '/api/v1/viec/1/huy'), ('PUT', '/api/v1/nhap/phien-ocr/1/bang/ra_soat.xlsx'),
                          ('PUT', '/api/v1/nhap/dia-ban/1/ho-so-quet'), ('PUT', '/api/v1/nhap/dia-ban/1/so-theo-doi')):
        r = kh.request(method, duong, json={'ten': 'x'})
        assert (r.status_code, r.json()['ma']) == (403, 'khong_du_quyen'), duong
    ds = may_khach.get('/api/v1/quan-tri/may-tho', headers=admin).json()
    assert [(m['id'], m['ten']) for m in ds] == [(tb_id, 'Máy thợ thử')]
    nv = vao('nv@gmail.com')
    assert may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'x'}, headers=nv).status_code == 403
    assert may_khach.post(f'/api/v1/quan-tri/thiet-bi/{tb_id}/thu-hoi', headers=admin).status_code == 200
    assert kh.get('/api/v1/toi').status_code == 401
    assert may_khach.get('/api/v1/quan-tri/may-tho', headers=admin).json() == []


def _day_nguon(may_khach, admin, goc, kho, tep):
    """Địa bàn + phiên PHIEN_MAY (HS1, ra_soat.xlsx 2 dòng) lên máy chủ, rồi thư mục nguồn của Thôn A: tep {đường dẫn: (số trang, màu)}."""
    gui = _gui(may_khach, admin)
    assert day_len.push(gui, goc, MA_DB, [PHIEN_MAY], in_ra=lambda *_: None) == []
    nguon = goc / 'data' / 'tinh_t' / 'xa_p' / 'dau_vao' / 'ho_so_quet' / 'Thôn A'
    for d, (n, mau) in tep.items():
        _pdf(nguon / d, n, mau=mau)
    db_id = next(d['id'] for d in may_khach.get('/api/v1/dia-ban', headers=admin).json() if d['ma'] == MA_DB)
    assert day_len.push_scanned_dossier(gui, db_id, goc, MA_DB, ['Thôn A'], in_ra=lambda *_: None) == []
    return db_id


def test_ho_so_quet_day_len_doc_lai_va_xep_viec_ocr(phien, may_khach, vao, goc, kho):
    admin = vao('admin@gmail.com', 'admin')
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (2, 'white'), 'HS2-GCN.pdf': (1, 'red')})
    assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', headers=admin).json() == [
        {'loai': 'gcn', 'don_vi': 'Thôn A', 'so_tep': 2, 'so_ho_so': 1}]
    tep = may_khach.get(f'/api/v1/dia-ban/{db_id}/ho-so-quet', params={'don_vi': 'Thôn A'}, headers=admin).json()
    assert [t['duong'] for t in tep] == ['HS1/HS1-GCN.pdf', 'HS2-GCN.pdf']
    # tệp chưa có trong kho → 409; đường dẫn lạ → 422
    r = may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ho-so-quet', headers=admin,
                      json={'don_vi': 'Thôn A', 'tep': [{'duong': 'x.pdf', 'sha256': '0' * 64}]})
    assert (r.status_code, r.json()['ma']) == (409, 'thieu_tep')
    r = may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ho-so-quet', headers=admin,
                      json={'don_vi': 'Thôn A', 'tep': [{'duong': '../x.pdf', 'sha256': tep[0]['sha256']}]})
    assert r.status_code == 422
    # xếp OCR (gọi 9router) chỉ quản trị viên — nhân viên có quyền sửa: 403; quản trị viên chưa có máy thợ đang chạy: 409
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=nv)
    assert (r.status_code, r.json()['ma']) == (403, 'chi_quan_tri_llm')
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin)
    assert (r.status_code, r.json()['ma']) == (409, 'chua_co_may_tho') and 'cai-tu-chay' in r.json()['loi']
    assert may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ MAY-A'}, headers=admin).status_code == 200
    # đơn vị không có hồ sơ → 422; có → 201 (nhắm máy thợ của người xếp); lần hai → 409 da_co
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn B'}, headers=admin)
    assert (r.status_code, r.json()['ma']) == (422, 'chua_co_ho_so_quet')
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'ten_may': 'may-khac'}, headers=admin)
    assert (r.status_code, r.json()['ma']) == (409, 'chua_co_may_tho') and 'Máy này (may-khac) chưa chạy máy thợ' in r.json()['loi']
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'workers': 6, 'sap_xep': False}, headers=admin)
    assert r.status_code == 201, r.text
    v = r.json()
    assert (v['loai'], v['tham_so']['ma_phien'], v['khoa_trung'], v['phien_ocr_id'] is not None) == ('ocr', PHIEN_MAY, f'ocr:{PHIEN_MAY}', True)
    nd_admin = phien.execute(select(M.User).where(M.User.email == 'admin@gmail.com')).scalar_one()
    assert (v['tham_so']['may_tho_cua'], v['tham_so']['workers'], v['tham_so']['sap_xep'], 'may_tho' in v['tham_so']) == (nd_admin.id, 6, False, False)
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin).status_code == 409
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'workers': 99}, headers=admin).status_code == 422
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'ghi_de': True}, headers=xem).status_code == 403
    # việc chung (POST /viec) cũng không lách được: Bước 4 thật do nhân viên xếp → 403
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/viec', json={'loai': 'ocr', 'tham_so': {'don_vi': 'Thôn A'}}, headers=nv)
    assert (r.status_code, r.json()['ma']) == (403, 'chi_quan_tri_llm')


def test_ap_bang_ba_chieu_giu_o_nguoi_khac_vua_sua(phien):
    _, review = RS.error()
    db = M.Locality(ma='t/x', ten_tinh='T', ten_xa='X')
    phien.add(db)
    phien.flush()
    goc_dong = {c: '' for c, _ in review.DATA_COLUMNS}
    d1 = {**goc_dong, '_id': 'A#1', '_ma_ho_so': 'A', '_trang_thai': review.STATUS_PENDING, '_ghi_chu_kiem': '', 'H': 'NGUYỄN A', 'D': date(2001, 2, 3)}
    RS.import_table(phien, db, 'ocr_x', 'ra_soat.xlsx', [d1])
    po = phien.execute(select(M.OcrSession)).scalar_one()
    bg = phien.execute(select(M.ReviewRow)).scalar_one()
    bg.gia_tri = {**bg.gia_tri, 'H': 'NGUYỄN VĂN A'}                    # người rà soát sửa H trong lúc OCR chạy
    phien.flush()
    sau = {**d1, '_trang_thai': review.STATUS_REJECTED, '_ghi_chu_kiem': 'Đã OCR lại', 'H': 'NGUYEN A'}
    moi = {**goc_dong, '_id': 'A#2', '_ma_ho_so': 'A', '_trang_thai': review.STATUS_PENDING, 'H': 'NGUYỄN A'}
    kq = MT.apply_table(phien, po, 'ra_soat.xlsx', [moi, {**moi}], [(d1, sau)])
    assert kq == {'them': 1, 'sua': 1, 'giu_cua_nguoi_khac': 1}
    phien.refresh(bg)
    assert (bg.trang_thai, bg.ghi_chu, bg.gia_tri['H'], bg.gia_tri['D'], bg.phien_ban) == (
        review.STATUS_REJECTED, 'Đã OCR lại', 'NGUYỄN VĂN A', {'ngay': '2001-02-03'}, 2)
    assert [b.ma_dong for b in RS.read_table(phien, po.id, 'ra_soat.xlsx')] == ['A#1', 'A#2']
    assert MT.cut_old_table(phien, po) and [b['ten'][:14] for b in RS.tables(phien, [po.id])[po.id]] == ['ra_soat_cu_202']


def _buoc_4_gia(phien_test=None, huy=None):
    """Hàm thay Bước 4: ghi đúng những thứ Bước 4 ghi — sắp HS2-GCN.pdf vào HS2/, JSON + PDF hồ sơ HS2, nối dòng HS2#1, đặt HS1#2 Loại
    bỏ, tổng kết mới. huy: hủy việc giữa chừng rồi gia hạn (máy chủ trả mất việc)."""
    def chay(goc, tho_, ts, giu, workers):
        from trung_tam import so_sach as SS
        cfg, _, _ = SS.error()
        _, review = RS.error()
        assert ts['don_vi'] == 'Thôn A' and workers == 2
        nguon = goc / tho_['thu_muc_nguon']
        # OCR hồ sơ mới: gói chỉ có nguồn của hồ sơ chưa OCR (HS2) — HS1 đã OCR không kéo, kể cả PDF đã OCR của nó; JSON vẫn có
        assert sorted(p.relative_to(nguon).as_posix() for p in nguon.rglob('*.pdf')) == ['HS2-GCN.pdf']
        if huy:
            huy()
            giu.extend_lease_now()
        dot = cfg.batch_folder(tho_['ma_phien'], batch_dir=cfg.paths(goc, tho_['ma_dia_ban'])['BATCH_DIR'])['BATCH']
        assert (dot / 'ho_so' / 'HS1' / 'HS1.json').is_file() and not (dot / 'ho_so' / 'HS1' / 'HS1-GCN.pdf').exists()
        (nguon / 'HS2').mkdir()
        shutil.move(nguon / 'HS2-GCN.pdf', nguon / 'HS2' / 'HS2-GCN.pdf')
        (dot / 'ho_so' / 'HS2').mkdir()
        shutil.copyfile(nguon / 'HS2' / 'HS2-GCN.pdf', dot / 'ho_so' / 'HS2' / 'HS2-GCN.pdf')
        (dot / 'ho_so' / 'HS2' / 'HS2.json').write_text(json.dumps({'ma_ho_so': 'HS2', 'documents': [], 'rows': [{'_id': 'HS2#1'}]}),
                                                         encoding='utf-8')
        moi = {c: '' for c, _ in review.DATA_COLUMNS}
        moi.update({'_id': 'HS2#1', '_ma_ho_so': 'HS2', 'H': 'LÊ VĂN GIẢ', '_file_gcn': 'HS2-GCN.pdf', '_phan_loai': 'Thiếu', '_issues': [],
                    '_fields_src': {}})
        review.append_review(dot / 'ra_soat.xlsx', [moi], [], {'HS2': (1, 0)})
        review.update_review(dot / 'ra_soat.xlsx', {'HS1#2': {'_trang_thai': review.STATUS_REJECTED, '_ghi_chu': 'Đã OCR lại lúc 20:00'}})
        (dot / 'tong_ket.json').write_text(json.dumps({'ho_so': 2}), encoding='utf-8')
        print('   • [1/1] HS2: 1 trang')
        return 0, f'   • [1/1] HS2 xong ({goc})\n✅ HOÀN THÀNH'
    return chay


def _nhan(kh):
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec']
    assert v is not None
    return v


def test_may_tho_lam_viec_ocr_dua_ket_qua_len_may_chu(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    _, review = RS.error()
    admin, kh, tb_id = tho_khach
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (2, 'white'), 'HS2-GCN.pdf': (1, 'red')})
    # Ép chạy lại: cả thư mục (không 'nhom'); OCR hồ sơ mới: chỉ hồ sơ của ô Chờ OCR
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'ghi_de': True}, headers=admin)
    assert r.status_code == 201 and 'nhom' not in r.json()['tham_so']
    assert may_khach.post(f'/api/v1/viec/{r.json()["id"]}/huy', headers=admin).status_code == 200
    viec = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin).json()
    assert viec['tham_so']['nhom'] == [MT.group_lock('HS2-GCN.pdf')] and 'lo' not in viec['tham_so']
    v = _nhan(kh)
    assert v['id'] == viec['id']
    # người rà soát sửa ghi chú HS1#2 trong lúc máy thợ chạy (sau khi gói đã dựng — chay giả chạy sau tai_ve)
    po_id = viec['phien_ocr_id']
    hs1_2 = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == 'HS1#2')).scalar_one()

    def chay(goc_, tho_, ts, giu, workers):
        hs1_2.ghi_chu = 'người kiểm ghi'
        phien.commit()
        return _buoc_4_gia()(goc_, tho_, ts, giu, workers)
    mc = tho.Server(kh)
    kq = tho.run_one_job(mc, v, tho.CountStore(tmp_path / 'dem'), workers=2, work=lambda *a, **kw: tho.run_ocr(*a, **kw, run=chay),
                          pause_extend_lease=3600)
    assert kq == 'xong'
    v = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=admin).json()
    assert v['trang_thai'] == 'xong' and v['ket_qua']['bang'] == {'ra_soat.xlsx': {'them': 1, 'sua': 1, 'giu_cua_nguoi_khac': 1}}
    assert v['ket_qua']['ho_so'] == {'them': 1, 'sua': 0, 'khong_doi': 0, 'tai': 0, 'byte': 0}       # PDF HS2 trùng tệp nguồn: không tải lại
    assert v['ket_qua']['nguon'] == {'bo': 1, 'them': 1, 'giu_cua_nguoi_khac': 0} and str(tmp_path) not in v['ket_qua']['nhat_ky']
    phien.expire_all()
    dong = {b.ma_dong: b for b in RS.read_table(phien, po_id, 'ra_soat.xlsx')}
    assert list(dong) == ['HS1#1', 'HS1#2', 'HS2#1']
    assert (dong['HS1#2'].trang_thai, dong['HS1#2'].ghi_chu) == (review.STATUS_REJECTED, 'người kiểm ghi')     # trạng thái của Bước 4, ghi chú của người
    assert dong['HS2#1'].gia_tri['H'] == 'LÊ VĂN GIẢ' and dong['HS1#1'].phien_ban == 1                      # dòng Bước 4 không đụng: không đổi
    ls = phien.execute(select(M.History).where(M.History.phien_ocr_id == po_id, M.History.nguon == 'ocr')).scalars().all()
    assert {(x.viec, x.ma) for x in ls} == {('sua', 'HS1#2'), ('them', 'HS2#1')} and {x.thiet_bi_id for x in ls} == {tb_id}
    po = phien.get(M.OcrSession, po_id)
    assert po.tong_ket == {'ho_so': 2}
    hs2 = phien.execute(select(M.Dossier).where(M.Dossier.ma == 'HS2')).scalar_one()
    assert [t.ten for t in phien.execute(select(M.DossierFile).where(M.DossierFile.ho_so_id == hs2.id)).scalars()] == ['HS2-GCN.pdf']
    assert list(HQ.read(phien, db_id, 'gcn', 'Thôn A')) == ['HS1/HS1-GCN.pdf', 'HS2/HS2-GCN.pdf']
    # lần hai: tệp đã nằm trong bộ đệm, không tải lại
    assert sorted(p.name for p in (tmp_path / 'dem').rglob('*') if p.is_file())


def test_mat_viec_giua_chung_thi_dung_khong_ghi_gi(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    admin, kh, _ = tho_khach
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (2, 'white'), 'HS2-GCN.pdf': (1, 'red')})
    may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin)
    v = _nhan(kh)
    da_dung = []

    def huy():
        assert may_khach.post(f'/api/v1/viec/{v["id"]}/huy', headers=admin).status_code == 200

    def lam(mc, v_, giu, kho_dem, **kw):
        giu.on_lost.append(lambda: da_dung.append(True))
        return tho.run_ocr(mc, v_, giu, kho_dem, **kw, run=_buoc_4_gia(huy=huy))
    assert tho.run_one_job(tho.Server(kh), v, tho.CountStore(tmp_path / 'dem'), workers=2, work=lam, pause_extend_lease=3600) == 'mat_viec'
    assert da_dung == [True]
    phien.expire_all()
    assert [b.ma_dong for b in phien.execute(select(M.ReviewRow)).scalars()] == ['HS1#1', 'HS1#2']
    assert phien.execute(select(M.Dossier.ma)).scalars().all() == ['HS1']
    assert phien.get(M.Job, v['id']).trang_thai == 'huy'


def test_buoc_4_loi_khong_ra_gi_thi_viec_loi_kem_cau(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    admin, kh, _ = tho_khach
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS2-GCN.pdf': (1, 'red')})
    may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin)
    v = _nhan(kh)

    def chay(goc_, *_):
        return 1, f'   • kiểm {goc_}\n✗ Máy này không gọi được model OCR (9router) — OCR chỉ chạy ở máy có 9router\n'
    kq = tho.run_one_job(tho.Server(kh), v, tho.CountStore(tmp_path / 'dem'), workers=2,
                          work=lambda *a, **kw: tho.run_ocr(*a, **kw, run=chay), pause_extend_lease=3600)
    assert kq == 'loi'
    v = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=admin).json()
    assert v['trang_thai'] == 'loi' and v['loi'].startswith('Máy này không gọi được model OCR')
    assert v['ket_qua']['ma_thoat'] == 1 and str(tmp_path) not in v['ket_qua']['nhat_ky']


def test_lenh_buoc_4_theo_tham_so():
    assert tho.step4_command({'don_vi': 'An Đức', 'loai': 'ddk', 'ghi_de': True}, 3)[1:] == ['--don-vi', 'An Đức', '--workers', '3', '--loai', 'ddk',
                                                                                          '--ghi-de']
    assert tho.step4_command({'don_vi': 'X', 'ocr_lai': ['A 1', 'B 2'], 'ke_ca_da_lam': True}, 4)[-4:] == ['--ocr-lai', 'A 1', 'B 2', '--ke-ca-da-lam']
    assert tho.step4_command({'don_vi': 'X', 'ma_phien': 'ocr_x', 'chi_tao_ra_soat': True}, 4)[1:] == ['--dot', 'ocr_x', '--chi-tao-ra-soat']
    # "Hồ sơ xử lý song song" + bỏ tích "Tự xếp hồ sơ vào thư mục riêng" của trang đi theo việc (kẹp 1…16)
    assert tho.step4_command({'don_vi': 'X', 'workers': 6, 'sap_xep': False}, 4)[1:] == ['--don-vi', 'X', '--workers', '6', '--khong-sap-xep']
    assert tho.step4_command({'don_vi': 'X', 'workers': 99}, 4)[4] == '16' and tho.step4_command({'don_vi': 'X', 'workers': 'x'}, 4)[4] == '4'


def test_ocr_chi_quan_tri_vien_va_chi_may_tho_cua_ho(phien, khach_moi, may_khach, vao, goc, kho, tho_khach, monkeypatch):
    """OCR gọi 9router (18/11/2026): máy thợ báo tên máy + 9router khi hỏi việc, trang của quản trị viên đọc lại (GET /may-tho/cua-toi);
    việc của quản trị viên xếp từ app trên máy có máy thợ → chỉ máy thợ đó nhận (tham_so.may_tho), không gửi tên máy → máy thợ nào của
    họ cũng được (may_tho_cua) — máy thợ của quản trị viên khác và máy làm việc của máy chủ không nhận; máy thợ lâu không hỏi việc → 409."""
    from sqlalchemy import text
    admin, kh, tb_id = tho_khach
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (1, 'white')})
    monkeypatch.setattr(tho, 'machine_name', lambda: {'ten_may': 'May-A.lan', 'ten_may_nb': 'MAY-A'})
    monkeypatch.setattr(tho, 'check_9router', lambda: {'ok': False, 'ly_do': 'không kết nối được 127.0.0.1:20128'})
    assert tho.Server(kh).receive(['ocr'], machine=tho.machine_status(['ocr'])) is None
    d = may_khach.get('/api/v1/may-tho/cua-toi', params={'ten_may': 'may-a'}, headers=admin).json()
    assert (d['quan_tri'], d['dich']['id'], d['dich']['may_nay'], d['dich']['ten_may'], d['dich']['hoat_dong']) == (True, tb_id, True, 'May-A.lan', True)
    assert d['dich']['llm'] == {'ok': False, 'ly_do': 'không kết nối được 127.0.0.1:20128'} and [m['id'] for m in d['may']] == [tb_id]
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    assert may_khach.get('/api/v1/may-tho/cua-toi', headers=nv).json() == {'quan_tri': False, 'may': [], 'dich': None, 'cau': ''}
    # thông tin thư mục máy thợ báo sau đó không xóa tên máy / 9router
    assert kh.put('/api/v1/tho/thong-tin', json={'loai': ['ocr'], 'thu_muc_doi_ten': []}).status_code == 200
    assert phien.get(M.Device, tb_id).thong_tin['ten_may_nb'] == 'MAY-A'
    admin2 = vao('admin2@gmail.com', 'admin')
    r2 = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ MAY-B'}, headers=admin2)
    d2 = may_khach.get('/api/v1/may-tho/cua-toi', params={'ten_may': 'MAY-A'}, headers=admin2).json()
    assert d2['dich'] is None and 'Máy thợ trên máy này (MAY-A) đăng ký bằng Gmail khác' in d2['cau'] and 'dang-ky' in d2['cau']
    # 19/11/2026: trang OCR (cung_may) — máy thợ trên máy đó của quản trị viên khác cũng được (máy chính chạy máy thợ bằng Gmail khác)
    d3 = may_khach.get('/api/v1/may-tho/cua-toi', params={'ten_may': 'MAY-A', 'cung_may': 'true'}, headers=admin2).json()
    assert (d3['dich']['id'], d3['dich']['may_nay'], d3['cau']) == (tb_id, True, '') and tb_id not in [m['id'] for m in d3['may']]
    kh2 = khach_moi({'Authorization': f'Bearer {r2.json()["khoa"]}'})
    # có tên máy: nhắm đúng máy thợ đó
    v = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'ten_may': 'MAY-A'}, headers=admin).json()
    assert v['tham_so']['may_tho'] == tb_id and 'may_tho_cua' not in v['tham_so']
    assert kh2.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec'] is None
    assert V.receive(phien, None, ['ocr']) is None
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec']['id'] == v['id']
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/huy', headers=admin).status_code == 200
    # không tên máy (trình duyệt thường / app 0.7.0): máy thợ nào của người xếp
    v = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin).json()
    assert v['tham_so']['may_tho_cua'] == phien.get(M.Device, tb_id).nguoi_dung_id
    assert kh2.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec'] is None
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec']['id'] == v['id']
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/huy', headers=admin).status_code == 200
    # quản trị viên khác mở app trên MAY-A (máy thợ MAY-B của họ chưa chạy): Bước 4 nhắm máy thợ trên MAY-A
    v = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'ten_may': 'MAY-A'}, headers=admin2).json()
    assert v['tham_so']['may_tho'] == tb_id
    assert kh2.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec'] is None
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec']['id'] == v['id']
    assert may_khach.post(f'/api/v1/viec/{v["id"]}/huy', headers=admin2).status_code == 200
    # máy thợ không hỏi việc quá 10 phút: coi như chưa chạy
    phien.execute(text("UPDATE thiet_bi SET dung_cuoi_luc = now() - interval '11 minutes' WHERE id = :i"), {'i': tb_id})
    phien.commit()
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'ten_may': 'MAY-A'}, headers=admin)
    assert (r.status_code, r.json()['ma']) == (409, 'chua_co_may_tho') and 'không hỏi việc hơn 10 phút' in r.json()['loi']


def test_chuan_duong_tu_choi_duong_dan_ra_ngoai():
    assert HQ.normalize_path('a\\b//c.pdf') == 'a/b/c.pdf'
    for xau in ('../x.pdf', 'C:/x.pdf', '', '/'):
        with pytest.raises(ValueError):
            HQ.normalize_path(xau)


def test_tac_vu_tu_chay_khong_gioi_han_thoi_gian_va_chay_ca_khi_dung_pin():
    import xml.dom.minidom
    x = tho.task_xml(r'C:\Py\pythonw.exe', '-X utf8 -m trung_tam.tho giu-chay --may-chu https://a', r'C:\Bá Nin & Co')
    d = xml.dom.minidom.parseString(x.replace('UTF-16', 'UTF-8').encode('utf-8'))
    lay = lambda ten: d.getElementsByTagName(ten)[0].firstChild.nodeValue          # noqa: E731
    assert (lay('ExecutionTimeLimit'), lay('DisallowStartIfOnBatteries'), lay('StopIfGoingOnBatteries')) == ('PT0S', 'false', 'false')
    assert (lay('Command'), lay('WorkingDirectory')) == (r'C:\Py\pythonw.exe', r'C:\Bá Nin & Co')
    assert d.getElementsByTagName('LogonTrigger') and lay('LogonType') == 'InteractiveToken'


def test_viec_ocr_cua_tiep_nhan_tep_kem_viec_vao_ho_so_quet_cua_thon(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    """Phần Tiếp nhận (GĐ6) xếp việc `ocr` kèm tệp trong tham số ({nguon, loai_ho_so, thon, ho_so: [{id, ma, tep}]}): máy thợ lấy gói thì
    tệp vào hồ sơ quét của thôn ở <Mã>/<tên>, tham số về dạng xep_ocr, Bước 4 thấy hồ sơ trong thư mục nguồn."""
    import hashlib
    admin, kh, _ = tho_khach
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (2, 'white')})
    pdf = _pdf(tmp_path / 'tn' / 'x.pdf', 1, mau='blue').read_bytes()
    sha = hashlib.sha256(pdf).hexdigest()
    assert may_khach.put(f'/api/v1/nhap/tep/{sha}', content=pdf, headers=admin).status_code == 200
    nd = phien.execute(select(M.User)).scalars().first()
    V.create(phien, nd.id, db_id, 'ocr', {'nguon': 'tiep_nhan', 'loai_ho_so': 'gcn', 'thon': 'Thôn A',
                                       'ho_so': [{'id': 7, 'ma': 'HS9', 'tep': [{'ten': 'HS9 - GCN.pdf', 'sha256': sha}]}]})
    phien.commit()
    v = _nhan(kh)
    thay = []

    def chay(goc_, tho_, ts, giu, workers):
        nguon = goc_ / tho_['thu_muc_nguon']
        thay.append((ts['don_vi'], ts['ma_phien'], sorted(p.relative_to(nguon).as_posix() for p in nguon.rglob('*.pdf'))))
        return 0, 'không có hồ sơ mới'
    assert tho.run_one_job(tho.Server(kh), v, tho.CountStore(tmp_path / 'dem'), workers=2,
                            work=lambda *a, **kw: tho.run_ocr(*a, **kw, run=chay), pause_extend_lease=3600) == 'xong'
    assert thay == [('Thôn A', PHIEN_MAY, ['HS1/HS1-GCN.pdf', 'HS9/HS9 - GCN.pdf'])]
    phien.expire_all()
    assert list(HQ.read(phien, db_id, 'gcn', 'Thôn A')) == ['HS1/HS1-GCN.pdf', 'HS9/HS9 - GCN.pdf']
    vv = phien.get(M.Job, v['id'])
    assert (vv.trang_thai, vv.tham_so['don_vi'], vv.tham_so['nguon'], vv.phien_ocr_id is not None) == ('xong', 'Thôn A', 'tiep_nhan', True)


def test_tinh_trang_ocr_o_so_ocr_lai_va_xep_ocr_lai(phien, may_khach, vao, goc, kho):
    """Trang Chạy bước OCR của bản web như trên máy: ô số + câu "lần này OCR …", hồ sơ OCR lại được / có PDF mới tính trên hồ sơ quét và
    hồ sơ đã OCR của máy chủ (cùng lõi config.unit_status_from_file, commands.unit_summary); xếp OCR lại chỉ nhận hồ sơ đó."""
    admin = vao('admin@gmail.com', 'admin')
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (2, 'white'), 'HS1/HS1 - GT.pdf': (1, 'blue'), 'HS2-GCN.pdf': (1, 'red')})
    url = f'/api/v1/dia-ban/{db_id}/ocr/tinh-trang'
    d = may_khach.get(url, params={'don_vi': 'Thôn A'}, headers=admin).json()
    assert (d['don_vi'], d['phien'], d['co_ho_so'], d['co_the_ep'], d['ma_ocr_lai'], d['ma_pdf_moi']) == ('Thôn A', PHIEN_MAY, True, True, ['HS1'], ['HS1'])
    assert [(o['nhan'], o['gia_tri']) for o in d['o_so']] == [('Hồ sơ', 2), ('Đã OCR', 1), ('Có PDF mới', 1), ('Chờ OCR', 1)]
    assert d['cau'] == 'Đơn vị có 2 hồ sơ, 1 đã OCR — lần này OCR 1 hồ sơ chưa OCR.'
    d = may_khach.get(url, params={'don_vi': 'Thôn A', 'ocr_lai': 'hs1,HS9'}, headers=admin).json()
    assert d['o_so'][-1] == {'nhan': 'Chờ OCR', 'gia_tri': 2} and d['cau'].endswith('OCR 1 hồ sơ chưa OCR + 1 hồ sơ chọn OCR lại.')
    d = may_khach.get(url, params={'don_vi': 'Thôn A', 'ghi_de': True}, headers=admin).json()
    assert d['cau'].startswith('Đơn vị có 2 hồ sơ — Ép chạy lại: OCR lại tất cả 2 hồ sơ')
    d = may_khach.get(url, params={'don_vi': 'Thôn B'}, headers=admin).json()
    assert (d['co_ho_so'], d['co_the_ep'], 'o_so' in d) == (False, False, False)
    assert may_khach.get(url, params={'don_vi': 'Thôn A'}).status_code == 401
    # xếp OCR lại: hồ sơ chưa OCR → 422; hồ sơ OCR lại được → tên đúng như trong nguồn
    assert may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ X'}, headers=admin).status_code == 200
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'ocr_lai': ['HS2']}, headers=admin)
    assert (r.status_code, r.json()['truong']) == (422, 'ocr_lai')
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A', 'ocr_lai': ['hs1', 'HS1']}, headers=admin)
    assert r.status_code == 201 and r.json()['tham_so']['ocr_lai'] == ['HS1']


def test_tinh_trang_ocr_don_dkdd_ma_xa_va_file_nam_roi(phien, may_khach, vao, goc, kho):
    admin = vao('admin@gmail.com', 'admin')
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS2-GCN.pdf': (1, 'red')})
    sha, co = next(iter(HQ.read(phien, db_id, 'gcn', 'Thôn A').values()))
    HQ.write(phien, db_id, 'ddk', 'Thôn A', [('Don 1/a.pdf', sha, co), ('Don 1/b.jpg', sha, co), ('Don 2/ghi chu.txt', sha, co),
                                           ('roi.pdf', sha, co), ('_bo/c.pdf', sha, co)])
    phien.commit()
    d = may_khach.get(f'/api/v1/dia-ban/{db_id}/ocr/tinh-trang', params={'don_vi': 'Thôn A', 'loai': 'ddk'}, headers=admin).json()
    assert (d['phien'], d['ma_xa'], d['so_roi'], d['roi'], d['co_ho_so'], d['co_the_ep']) == ('ddk_thon_a', '01234', 1, ['roi.pdf'], True, False)
    assert [(o['nhan'], o['gia_tri']) for o in d['o_so']] == [('Hồ sơ', 1), ('Đã OCR', 0), ('Chờ OCR', 1)]
    assert d['cau'] == 'Thôn có 1 hồ sơ đơn, 0 đã OCR — lần này OCR 1 hồ sơ.'
    assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ocr/tinh-trang', params={'don_vi': 'Thôn A', 'loai': 'x'}, headers=admin).status_code == 422


def test_chi_tao_lai_bang_ra_soat_o_may_tho(phien, may_khach, vao, goc, kho, tho_khach, tmp_path):
    """Chế độ Chỉ tạo lại bảng rà soát: việc `ocr` chạy Bước 4 --chi-tao-ra-soat ở máy thợ (gói không kéo hồ sơ quét), bảng mới nối vào
    phiên, bảng cũ để nguyên."""
    _, review = RS.error()
    admin, kh, _ = tho_khach
    db_id = _day_nguon(may_khach, admin, goc, kho, {'HS1/HS1-GCN.pdf': (2, 'white')})
    url = f'/api/v1/dia-ban/{db_id}/ocr/tao-lai'
    r = may_khach.post(url, json={'phien': 'ocr_khong_co'}, headers=admin)
    assert (r.status_code, r.json()['truong']) == (422, 'phien')
    nv = vao('nv@gmail.com', quyen={db_id: 'xem'})
    assert may_khach.post(url, json={'phien': PHIEN_MAY}, headers=nv).status_code == 403
    r = may_khach.post(url, json={'phien': PHIEN_MAY}, headers=admin)
    assert r.status_code == 201, r.text
    assert (r.json()['tham_so']['chi_tao_ra_soat'], r.json()['tham_so']['don_vi'], r.json()['khoa_trung']) == (True, 'Thôn A', f'ocr:{PHIEN_MAY}')
    assert may_khach.post(url, json={'phien': PHIEN_MAY}, headers=admin).status_code == 409
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin).status_code == 409
    v = _nhan(kh)
    thay = []

    def chay(goc_, tho_, ts, giu, workers):
        from trung_tam import so_sach as SS
        cfg, _, _ = SS.error()
        thay.append((tho.step4_command(ts, workers)[1:], [t['duong'] for t in tho_['tep'] if 'ho_so_quet' in t['duong']]))
        dot = cfg.batch_folder(tho_['ma_phien'], batch_dir=cfg.paths(goc_, tho_['ma_dia_ban'])['BATCH_DIR'])['BATCH']
        dong = review.read_review(dot / 'ra_soat.xlsx', full=True)
        review.write_review(dot / 'ra_soat_moi_20261117_100000.xlsx', [{**d, '_trang_thai': review.STATUS_PENDING} for d in dong], [], {'HS1': (1, 1)})
        return 0, '✅ Đã tạo lại bảng rà soát 2 dòng'
    assert tho.run_one_job(tho.Server(kh), v, tho.CountStore(tmp_path / 'dem'), workers=2,
                            work=lambda *a, **kw: tho.run_ocr(*a, **kw, run=chay), pause_extend_lease=3600) == 'xong'
    assert thay == [(['--dot', PHIEN_MAY, '--chi-tao-ra-soat'], [])]
    v = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=admin).json()
    assert v['trang_thai'] == 'xong' and v['ket_qua']['bang'] == {'ra_soat_moi_20261117_100000.xlsx': {'them': 2, 'sua': 0, 'giu_cua_nguoi_khac': 0}}
    phien.expire_all()
    po = phien.execute(select(M.OcrSession).where(M.OcrSession.ma == PHIEN_MAY)).scalar_one()
    assert [b['ten'] for b in RS.tables(phien, [po.id])[po.id]] == ['ra_soat.xlsx', 'ra_soat_moi_20261117_100000.xlsx']
