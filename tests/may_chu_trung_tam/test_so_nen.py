"""Ghi sổ theo dõi nền trên máy chủ trung tâm (trung_tam/so_nen.py): lưu ở Rà soát với trạng thái Đã kiểm / Loại bỏ → việc hẹn giờ
`update_number` (gom các lần lưu, lưu trong lúc đang ghi thì ghi thêm một lượt) → máy làm việc ghi sổ → ô đã đổi của sổ vào CSDL; câu
trạng thái cho trang Rà soát; gợi ý địa chỉ theo thôn của bảng. Các test truyền `chay` giả đi đường cũ qua file; test cuối đi đường
thật (thẳng trên CSDL). So hai đường: test_so_nen_thang.py."""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select

from trung_tam import lam_viec, so_nen
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam import viec as V
from trung_tam.kho_tep import FileStore

PHIEN_MAY = 'ocr_thon_a'
BANG = 'ra_soat.xlsx'
CAU_CHO = 'Sổ theo dõi: ghi sau 60 giây kể từ lần lưu cuối'


def _dong(_id, ma, **kw):
    _, review = RS.error()
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': _id, '_ma_ho_so': ma, '_trang_thai': 'Chưa kiểm', '_ghi_chu_kiem': '', '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '',
              '_rel': 'Chủ trên GCN', '_issues': '', '_yellow': set()})
    r.update(kw)
    return r


def _dong_so(khoa, chu=''):
    _, T = TD.error()
    to, thua = khoa.split('_')
    return {'Mã tờ-thửa': khoa, 'Xã 2 cấp': 'Xã P', 'Xã 3 cấp': 'Xã Cũ', 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': thua, 'Loại đất': 'Đất ở',
            'Mã loại đất': 'ONT', 'Diện tích': '86.3', 'Thông tin chủ': chu, 'Sheet nguồn': 'Đất ở - Có chủ', **T.DEFAULTS}


@pytest.fixture
def du_lieu(phien):
    """Địa bàn có 2 thôn + địa chỉ 2 cấp, sổ theo dõi 2 thửa, phiên có tổng kết Bước 4 và bảng rà soát 3 dòng (2 hồ sơ)."""
    _, T = TD.error()
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234',
                  cau_hinh={'ma_xa': '01234', 'dia_chi_2_cap': {'xa_moi': 'Xã P Mới', 'tinh_moi': 'Tỉnh T Mới'}})
    phien.add(db)
    phien.flush()
    phien.add_all([M.Hamlet(dia_ban_id=db.id, ten='A', thu_tu=0), M.Hamlet(dia_ban_id=db.id, ten='B', thu_tu=1)])
    TD.import_ledger(phien, db, {T.TRACKER_SHEET: [_dong_so('12_34', 'Nguyễn Văn Giả'), _dong_so('47_5', 'Trần Thị Giả')]})
    RS.import_table(phien, db, PHIEN_MAY, BANG, [
        _dong('HS1#1', 'HS1', C='AB 400400', D=date(2003, 10, 6), H='NGUYỄN VĂN GIẢ', I='012345678901', J=date(1974, 11, 2), V='12', W='34',
              T='12', U='34', AA=86.3, X='Thôn A, Xã P Mới, Tỉnh T Mới'),
        _dong('HS1#2', 'HS1', H='TRẦN THỊ GIẢ', J='1980', X='Xóm Riêng'),
        _dong('HS2#1', 'HS2', C='XX 1', V='47', W='5', X='Xóm Riêng')])
    po = phien.execute(select(M.OcrSession)).scalar_one()
    po.manifest, po.tong_ket = {'don_vi': 'Thôn A', 'batch_id': PHIEN_MAY, 'files': []}, {'ho_so': 2, 'pdf_hop_le': 2}
    # JSON hồ sơ như Bước 4 ghi: mỗi dòng máy đọc mang _id + _ma_ho_so (script Bước 5 thật ghép bảng rà soát theo _id)
    phien.add_all([
        M.Dossier(phien_ocr_id=po.id, ma='HS1', ket_qua={'ma_ho_so': 'HS1', 'rows': [
            {'_id': 'HS1#1', '_ma_ho_so': 'HS1', '_file_gcn': 'HS1-GCN.pdf', 'C': 'AB 400400', 'D': '2003-10-06', 'H': 'NGUYỄN VĂN GIẢ',
             'I': '012345678901', 'J': '1974-11-02', 'V': '12', 'W': '34', 'T': '12', 'U': '34', 'AA': 86.3},
            {'_id': 'HS1#2', '_ma_ho_so': 'HS1', '_file_gcn': 'HS1-GCN.pdf', 'H': 'TRẦN THỊ GIẢ', 'J': '1980'}]}),
        M.Dossier(phien_ocr_id=po.id, ma='HS2', ket_qua={'ma_ho_so': 'HS2', 'rows': [
            {'_id': 'HS2#1', '_ma_ho_so': 'HS2', '_file_gcn': 'HS2-GCN.pdf', 'C': 'XX 1', 'V': '47', 'W': '5'}]})])
    phien.commit()
    return db, po


@pytest.fixture
def kho(goc_may_chu, app_thu):
    k = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = k
    return k


def _bang(kh, h, po):
    r = kh.get(f'/api/v1/phien-ocr/{po.id}/ra-soat', headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _luu(kh, h, d, trang_thai, form=None, chep=False):
    than = {'phien_ban': d['phien_ban'], 'form': form or {}, 'trang_thai': trang_thai, 'ghi_chu': ''}
    r = kh.post(f'/api/v1/ra-soat-dong/{d["id"]}/chep', headers=h, json=than) if chep else kh.patch(f'/api/v1/ra-soat-dong/{d["id"]}', headers=h, json=than)
    assert r.status_code in (200, 201), r.text
    return r.json()


def _viec(phien):
    phien.expire_all()
    return phien.execute(select(M.Job).where(M.Job.loai == so_nen.JOB_KIND).order_by(M.Job.id)).scalars().all()


def _den_gio(phien):
    """Trong test mọi thứ chạy trong MỘT giao dịch nên now() của CSDL đứng yên: kéo giờ hẹn của việc đang chờ về quá khứ."""
    for v in _viec(phien):
        if v.trang_thai == 'cho':
            v.khong_truoc = datetime(2000, 1, 1, tzinfo=timezone.utc)
    phien.commit()


def _chay_gia(tom_tat=None, ma_thoat=0, log='BƯỚC 5 …\n✓ Tóm tắt', truoc_khi_xong=None):
    """Bản giả của so_nen.chay_cap_nhat_so: đánh dấu thửa 12_34 lên file sổ của vùng tạm như Bước 5 làm, ghi file tóm tắt."""
    goi = []

    def chay(goc, ma_dia_ban, ma_phien, bang):
        cfg, _, _ = SS.error()
        _, T = TD.error()
        goi.append((ma_dia_ban, ma_phien, bang))
        dd = cfg.paths(goc, ma_dia_ban)
        td = cfg.batch_folder(ma_phien, batch_dir=dd['BATCH_DIR'])
        assert dd['TRACKING_PATH'].is_file() and (td['BATCH'] / bang).is_file() and td['SUMMARY'].is_file()
        if truoc_khi_xong:
            truoc_khi_xong()
        if ma_thoat == 0:
            T.mark_collected(dd['TRACKING_PATH'], {'12_34': ('HS1', ma_phien)}, dd['TRACKING_BACKUP'],
                              parcel={'12_34': {'V': '12', 'W': '34', 'T': '12', 'U': '34', 'xa_cu': 'Xã Cũ', 'chu': ['Nguyễn Văn Giả'],
                                              'dien_tich': 86.3, 'ma_loai': 'ONT', 'dia_chi': 'Thôn A'}})
            td['LOG'].mkdir(parents=True, exist_ok=True)
            (td['LOG'] / so_nen.SUMMARY).write_text(json.dumps(tom_tat or {
                'batch_id': ma_phien, 'thoi_gian': '2026-11-16T01:02:03', 'dong': 1, 'ho_so': ['HS1'], 'ho_so_cho': ['HS2'],
                'cap_nhat_so': {'danh_dau': 1, 'da_co': 0, 'them': 0}}), encoding='utf-8')
        return ma_thoat, log
    chay.goi = goi
    return chay


# ------------------------------------------------------------------------------------------------------------ việc hẹn giờ
def test_viec_hen_gio_chua_toi_gio_thi_chua_giao(phien, du_lieu):
    db, _ = du_lieu
    v = V.create(phien, None, db.id, 'thu', no_before=func.now() + timedelta(seconds=60))
    phien.commit()
    assert V.job_out(v)['khong_truoc'] and V.receive(phien, None, ['thu']) is None                # chưa tới giờ
    v.khong_truoc = func.now() - timedelta(seconds=1)
    phien.commit()
    nhan = V.receive(phien, None, ['thu'])
    assert nhan.id == v.id and nhan.trang_thai == 'dang_lam'
    thuong = V.create(phien, None, db.id, 'thu')                                                  # việc không hẹn giờ: giao ngay như trước
    phien.commit()
    assert V.job_out(thuong)['khong_truoc'] is None and V.receive(phien, None, ['thu']).id == thuong.id


# ------------------------------------------------------------------------------------------------------------ hẹn khi lưu
def test_luu_da_kiem_thi_hen_ghi_so_cac_lan_luu_gom_mot_viec(phien, may_khach, app_thu, vao, du_lieu, kho):
    db, po = du_lieu
    _, T = TD.error()
    h = vao('a@gmail.com', quyen={db.id: 'sua'})
    b = _bang(may_khach, h, po)
    assert b['so_nen'] is None                                                                 # chưa có lần ghi nào
    d1, d2, d3 = b['dong']
    kq = _luu(may_khach, h, d1, 'Chưa kiểm', {'H': 'NGUYỄN VĂN GIẢ A'})                         # chưa kiểm: không hẹn
    assert kq['da_hen_so_nen'] is False and kq['so_nen'] is None and _viec(phien) == []
    kq = _luu(may_khach, h, kq['dong'], 'Đã kiểm')
    assert kq['da_hen_so_nen'] is True and kq['so_nen'] == CAU_CHO
    (v,) = _viec(phien)
    assert v.trang_thai == 'cho' and v.phien_ocr_id == po.id and v.tham_so == {'bang': BANG} and v.khoa_trung == so_nen.lock_key(po.id, BANG)
    assert v.khong_truoc is not None and v.khong_truoc > v.tao_luc
    # lần lưu sau (kể cả thêm dòng chép, kể cả người khác): vẫn một việc, chỉ dời giờ
    nguoi_b = vao('b@gmail.com', quyen={db.id: 'sua'})
    assert _luu(may_khach, nguoi_b, d2, 'Loại bỏ')['da_hen_so_nen'] is True
    assert _luu(may_khach, h, d3, 'Đã kiểm', chep=True)['so_nen'] == CAU_CHO
    assert len(_viec(phien)) == 1 and _bang(may_khach, h, po)['so_nen'] == CAU_CHO
    assert may_khach.get(f'/api/v1/phien-ocr/{po.id}/so-nen', headers=h, params={'bang': BANG}).json() == {'cau': CAU_CHO}
    # chưa tới giờ: máy làm việc chưa nhận
    chay = _chay_gia()
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) is None and chay.goi == []
    _den_gio(phien)
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong' and chay.goi == [(db.ma, PHIEN_MAY, BANG)]
    (v,) = _viec(phien)
    assert v.trang_thai == 'xong' and v.ket_qua['so_theo_doi'] == {'sua': 1, 'them': 0, 'giu_cua_nguoi_khac': 0}
    assert v.ket_qua['tom_tat']['cap_nhat_so'] == {'danh_dau': 1, 'da_co': 0, 'them': 0} and 'goc' not in v.ket_qua['nhat_ky']
    bg = phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.ma_to_thua == '12_34')).scalar_one()
    assert bg.gia_tri[T.COLLECTED_GCN] == T.COLLECTED_GCN and bg.gia_tri[T.DOSSIER_GCN] == 'HS1' and bg.phien_ban == 2
    # câu kết quả: giờ Việt Nam lúc ghi (không phải giờ script ghi trong tóm tắt), cùng chữ với bản trên máy
    cau = _bang(may_khach, h, po)['so_nen']
    gio = datetime.fromisoformat(v.ket_qua['tom_tat']['thoi_gian'])
    assert cau == f'Sổ theo dõi {gio:%H:%M}: 1 thửa đánh dấu · 1 hồ sơ chờ kiểm hết dòng'
    assert abs((datetime.now(SS.VN_TIME).replace(tzinfo=None) - gio).total_seconds()) < 120
    # nhật ký + sự kiện đổi sổ (trang Sổ theo dõi đang mở tự đọc lại)
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'theo_doi', M.AuditLog.hanh_dong == 'cap_nhat')).scalar_one()
    assert nk.sau == {'sua': 1, 'them': 0, 'giu_cua_nguoi_khac': 0, 'ra_soat': PHIEN_MAY}
    sk = [json.loads(x.split('data: ', 1)[1].splitlines()[0]) for x in may_khach.get('/api/v1/su-kien?tu=0&mot_lan=1', headers=h).text.split('\n\n')
          if 'data: ' in x]
    assert [x['du_lieu']['ra_soat'] for x in sk if x['doi_tuong'] == 'theo_doi' and 'ra_soat' in x['du_lieu']] == [PHIEN_MAY]
    assert {x['du_lieu']['trang_thai'] for x in sk if x['doi_tuong'] == 'viec' and x['du_lieu']['loai'] == so_nen.JOB_KIND} == {'cho', 'dang_lam', 'xong'}
    # lần lưu sau khi việc đã xong: việc mới
    assert _luu(may_khach, h, _bang(may_khach, h, po)['dong'][2], 'Loại bỏ')['so_nen'] == CAU_CHO
    assert [x.trang_thai for x in _viec(phien)] == ['xong', 'cho']


def test_luu_trong_luc_dang_ghi_thi_ghi_them_mot_luot(phien, may_khach, app_thu, vao, du_lieu, kho):
    db, po = du_lieu
    h = vao('a@gmail.com', quyen={db.id: 'sua'})
    d1, d2, _ = _bang(may_khach, h, po)['dong']
    _luu(may_khach, h, d1, 'Đã kiểm')
    _den_gio(phien)
    trong_luc = []

    def luu_giua_chung():                           # lượt đang chạy đã đọc bảng: lần lưu này chưa có trong vùng tạm của nó
        kq = _luu(may_khach, h, d2, 'Loại bỏ')
        trong_luc.append((kq['da_hen_so_nen'], kq['so_nen']))
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia(truoc_khi_xong=luu_giua_chung)) == 'xong'
    assert trong_luc == [(True, 'Sổ theo dõi: đang ghi…')]
    cu, moi = _viec(phien)
    assert (cu.trang_thai, cu.tham_so) == ('xong', {'bang': BANG, 'lai': True})
    assert (moi.trang_thai, moi.tham_so, moi.khoa_trung) == ('cho', {'bang': BANG}, cu.khoa_trung) and moi.khong_truoc is not None
    _den_gio(phien)
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia()) == 'xong'
    assert [x.trang_thai for x in _viec(phien)] == ['xong', 'xong']                              # không còn lần lưu nào: không hẹn nữa


def test_khong_ghi_so_nen_khi_chua_co_so_hoac_chua_co_tong_ket(phien, may_khach, vao, du_lieu):
    db, po = du_lieu
    h = vao('a@gmail.com', quyen={db.id: 'sua'})
    d1, d2, _ = _bang(may_khach, h, po)['dong']
    po.tong_ket = None                                                                           # phiên chưa có tổng kết Bước 4
    phien.commit()
    kq = _luu(may_khach, h, d1, 'Đã kiểm')
    assert kq['da_hen_so_nen'] is False and kq['so_nen'] is None and _viec(phien) == []
    po.tong_ket = {}
    phien.execute(M.ParcelTracking.__table__.delete())                                              # địa bàn chưa có sổ theo dõi
    phien.commit()
    kq = _luu(may_khach, h, d2, 'Đã kiểm')
    assert kq['da_hen_so_nen'] is False and kq['so_nen'] is None and _viec(phien) == []
    assert may_khach.get(f'/api/v1/phien-ocr/{po.id}/so-nen', headers=h).json() == {'cau': None}
    assert may_khach.get(f'/api/v1/phien-ocr/{po.id}/so-nen', headers=vao('la@gmail.com')).status_code == 403


def test_script_loi_thi_viec_loi_va_cau_bao_quan_tri(phien, may_khach, app_thu, vao, du_lieu, kho):
    db, po = du_lieu
    h = vao('a@gmail.com', quyen={db.id: 'sua'})
    _luu(may_khach, h, _bang(may_khach, h, po)['dong'][0], 'Đã kiểm')
    _den_gio(phien)
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, _chay_gia(ma_thoat=1, log='Traceback …\n✗ Bảng rà soát hỏng')) == 'loi'
    (v,) = _viec(phien)
    assert v.trang_thai == 'loi' and v.loi == 'Bảng rà soát hỏng' and 'Traceback' in v.ket_qua['nhat_ky']
    assert _bang(may_khach, h, po)['so_nen'] == so_nen.ERROR_MESSAGE
    assert phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.ma_to_thua == '12_34')).scalar_one().phien_ban == 1


# ------------------------------------------------------------------------------------------------------------ gợi ý địa chỉ theo thôn
def test_goi_y_dia_chi_co_dia_chi_2_cap_cua_tung_thon(phien, may_khach, vao, du_lieu):
    db, po = du_lieu
    h = vao('xem@gmail.com', quyen={db.id: 'xem'})
    # 21/11/2026: chỉ địa chỉ các thôn mới của xã (chữ đã có trong bảng — "Xóm Riêng" — không còn là mục chọn), như trang trên máy
    g = _bang(may_khach, h, po)['goi_y']
    assert g['dia_chi'] == ['Thôn A, Xã P Mới, Tỉnh T Mới', 'Thôn B, Xã P Mới, Tỉnh T Mới'] and g['dia_chi_phien'] == ''   # ocr_thon_a ≠ thôn A
    po.ma = 'ddk_b'                                                                               # phiên đơn của thôn B: mặc định ô X
    phien.commit()
    assert _bang(may_khach, h, po)['goi_y']['dia_chi_phien'] == 'Thôn B, Xã P Mới, Tỉnh T Mới'
    db.cau_hinh = {'ma_xa': '01234'}                                                              # địa bàn không khai địa chỉ 2 cấp: tên địa bàn
    phien.commit()
    g = _bang(may_khach, h, po)['goi_y']
    assert g['dia_chi'] == ['Thôn A, Xã P, Tỉnh T', 'Thôn B, Xã P, Tỉnh T'] and g['dia_chi_phien'] == 'Thôn B, Xã P, Tỉnh T'


# ------------------------------------------------------------------------------------------------------------ quy tắc Bước 5 thật
def test_ca_vong_voi_quy_tac_buoc_5_that(phien, may_khach, app_thu, vao, du_lieu, kho):
    """Không giả gì: quy tắc --chi-cap-nhat-so của Bước 5 đánh dấu thửa của hồ sơ đã kiểm hết dòng."""
    db, po = du_lieu
    _, T = TD.error()
    h = vao('a@gmail.com', quyen={db.id: 'sua'})
    d1, d2, d3 = _bang(may_khach, h, po)['dong']
    _luu(may_khach, h, d1, 'Đã kiểm')
    _luu(may_khach, h, d2, 'Loại bỏ')                                                             # HS1 kiểm hết dòng; HS2 còn dòng chưa kiểm
    _den_gio(phien)
    kq = lam_viec.run_one_job(app_thu.state.session_factory, kho)
    (v,) = _viec(phien)
    assert kq == 'xong' and v.trang_thai == 'xong', (v.loi, v.ket_qua)
    tt = v.ket_qua['tom_tat']
    assert tt['ho_so'] == ['HS1'] and tt['ho_so_cho'] == ['HS2'] and tt['cap_nhat_so']['danh_dau'] == 1, v.ket_qua
    assert v.ket_qua['so_theo_doi'] == {'sua': 1, 'them': 0, 'giu_cua_nguoi_khac': 0}
    bg = phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.ma_to_thua == '12_34')).scalar_one()
    assert bg.gia_tri[T.COLLECTED_GCN] == T.COLLECTED_GCN and bg.gia_tri[T.DOSSIER_GCN] == 'HS1' and bg.gia_tri[T.SESSION_GCN] == PHIEN_MAY
    ls = phien.execute(select(M.History).where(M.History.bang == 'theo_doi_thua')).scalars().all()
    assert [(x.viec, x.ma, x.nguon, x.email, x.thiet_bi_id) for x in ls] == [('sua', '12_34', 'tu_dong', 'a@gmail.com', None)]   # người đã lưu
    khac = phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.ma_to_thua == '47_5')).scalar_one()
    assert khac.phien_ban == 1 and T.DOSSIER_GCN not in khac.gia_tri                                # hồ sơ chưa kiểm hết dòng: chưa ghi
    assert _bang(may_khach, h, po)['so_nen'].endswith(': 1 thửa đánh dấu · 1 hồ sơ chờ kiểm hết dòng')


def test_chay_cap_nhat_so_qua_lenh_rust(monkeypatch, tmp_path):
    """Đường cũ (TRUNG_TAM_SO_NEN_CU=1) chạy Bước 5 --chi-cap-nhat-so qua scripts/lenh_rust.py như bo_chay.chay_buoc_5: tắt công tắc →
    dòng lệnh Python y như trước; BANIN_LENH_RUST có buoc-5 → lớp bọc, lệnh Rust làm; Rust nhường (mã 75) → script Python. Nhị phân giả
    là chính Python: `python buoc-5 …` chạy file `buoc-5` trong thư mục làm việc (gốc dự án giả)."""
    import sys

    import lenh_rust
    from trung_tam import bo_chay
    SS.error()
    monkeypatch.setattr(bo_chay, 'PROJECT_ROOT', tmp_path)
    script = tmp_path / 'scripts' / '5_export_ocr_report.py'
    script.parent.mkdir()
    script.write_text('import sys; print("py", *sys.argv[1:])', encoding='utf-8')
    rust = tmp_path / 'buoc-5'
    doi_so = ['--dot', PHIEN_MAY, '--chi-cap-nhat-so']
    da_chay = []
    that = so_nen.subprocess.run
    monkeypatch.setattr(so_nen.subprocess, 'run', lambda lenh, **kw: da_chay.append(lenh) or that(lenh, **kw))

    monkeypatch.delenv(lenh_rust.ENV_NAME, raising=False)
    monkeypatch.setenv(lenh_rust.ENV_FILE, sys.executable)
    assert so_nen.run_ledger_update(tmp_path / 'goc', 'tinh_t/xa_p', PHIEN_MAY, BANG) == (0, 'py ' + ' '.join(doi_so) + '\n')
    assert da_chay[-1] == [sys.executable, '-X', 'utf8', str(script), *doi_so]           # tắt: như trước

    monkeypatch.setenv(lenh_rust.ENV_NAME, 'buoc-1, buoc-5')
    rust.write_text('import sys; print("rust", *sys.argv[1:])', encoding='utf-8')
    assert so_nen.run_ledger_update(tmp_path / 'goc', 'tinh_t/xa_p', PHIEN_MAY, BANG) == (0, 'rust ' + ' '.join(doi_so) + '\n')
    assert da_chay[-1] == [sys.executable, '-X', 'utf8', str(Path(lenh_rust.__file__).resolve()), sys.executable, 'buoc-5', str(script),
                           *doi_so]

    rust.write_text(f'import sys; sys.exit({lenh_rust.CODE_YIELD})', encoding='utf-8')     # nhường → script Python cùng tham số
    assert so_nen.run_ledger_update(tmp_path / 'goc', 'tinh_t/xa_p', PHIEN_MAY, BANG) == (0, 'py ' + ' '.join(doi_so) + '\n')

    rust.write_text('import sys; print("rust loi"); sys.exit(3)', encoding='utf-8')       # lỗi khác 75: không chạy Python, giữ mã
    assert so_nen.run_ledger_update(tmp_path / 'goc', 'tinh_t/xa_p', PHIEN_MAY, BANG) == (3, 'rust loi\n')

    rust.write_text(f'import sys; print("rust", *sys.argv[1:]); sys.exit({lenh_rust.CODE_YIELD})', encoding='utf-8')
    ma, ra = so_nen.run_ledger_update(tmp_path / 'goc', 'tinh_t/xa_p', PHIEN_MAY, 'ra_soat_2.xlsx')   # bảng khác: --ra-soat tới cả hai bản
    assert da_chay[-1][-2] == '--ra-soat' and da_chay[-1][-1].endswith('ra_soat_2.xlsx') and ma == 0
    assert ra.splitlines() == [' '.join(['rust', *doi_so, *da_chay[-1][-2:]]), ' '.join(['py', *doi_so, *da_chay[-1][-2:]])]
