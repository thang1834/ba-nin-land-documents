"""Chạy song song ảnh trên máy thợ (GĐ B của *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*): tiep_nhan.hen_gt / hen_doc_bia xếp thêm việc
`anh_trang` chế độ so khi TRUNG_TAM_ANH_SO=1 (không bật thì không), và trung_tam.anh_so so kết quả máy thợ (ket_qua.may_tho) với máy
chủ (nhật ký tu_do_gt / ma_goi_y): đạt, lệch (góc quá 0,5 % cạnh, khác xoay, khác mã), chờ máy chủ, bìa đã đổi. CSDL thử."""

from datetime import date

from sqlalchemy import select

from trung_tam import anh_so
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

GOC = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]


def _ho_so(phien, ma='HS1'):
    db = phien.execute(select(M.Locality).where(M.Locality.ma == 'tinh_t/xa_anh_so')).scalar()
    if db is None:
        db = M.Locality(ma='tinh_t/xa_anh_so', ten_tinh='T', ten_xa='X')
        phien.add(db)
        phien.flush()
    tep = M.FileRecord(sha256=f'{len(ma):02d}{ma.lower():<62}'.replace(' ', 'a')[:64], co=10)
    h = M.IntakeDossier(dia_ban_id=db.id, ngay=date(2026, 12, 1), thon='A', ma=ma)
    phien.add_all([tep, h])
    phien.flush()
    gt = M.IntakePage(ho_so_id=h.id, loai='GT', stt=1, tep_id=tep.id, rong=800, cao=600)
    gcn = M.IntakePage(ho_so_id=h.id, loai='GCN', stt=1, tep_id=tep.id, rong=800, cao=600, goc=GOC, xoay=90)
    phien.add_all([gt, gcn])
    phien.flush()
    return db, h, gt, gcn, tep


def _viec_so(phien):
    return phien.execute(select(M.Job).where(M.Job.loai == 'anh_trang').order_by(M.Job.id)).scalars().all()


def test_hen_gt_va_doc_bia_xep_viec_so_khi_bat(phien, monkeypatch):
    db, h, gt, gcn, tep = _ho_so(phien)
    monkeypatch.delenv(TN.NUMBER_IMAGE_BOUNDARY, raising=False)
    TN.schedule_gt(phien, h, gt)
    TN.schedule_read_cover(phien, h)
    assert _viec_so(phien) == []                           # không bật: chỉ việc nền của máy chủ
    assert {v.loai for v in phien.execute(select(M.Job)).scalars()} == {TN.JOB_KIND_GT, TN.JOB_KIND_COVER}
    monkeypatch.setenv(TN.NUMBER_IMAGE_BOUNDARY, '1')                      # `1` = chỉ mục gt (bìa phải đặt tên): bìa không xếp
    _, hg, gtg, _, _ = _ho_so(phien, 'HSG')
    TN.schedule_gt(phien, hg, gtg)
    TN.schedule_read_cover(phien, hg)
    assert [v.tham_so['muc'] for v in _viec_so(phien)] == ['gt']
    for v in _viec_so(phien):
        phien.delete(v)
    phien.flush()
    monkeypatch.setenv(TN.NUMBER_IMAGE_BOUNDARY, ' gt , bia ')
    _, h2, gt2, gcn2, tep2 = _ho_so(phien, 'HS2')
    TN.schedule_gt(phien, h2, gt2)
    TN.schedule_read_cover(phien, h2)
    TN.schedule_gt(phien, h2, gt2)                               # gọi lại: không xếp trùng
    so = _viec_so(phien)
    assert [(v.tham_so['muc'], v.khoa_trung) for v in so] == [('gt', f'anh_so:gt:{gt2.id}'), ('bia', f'anh_so:bia:{gcn2.id}:{h2.bia_rev}')]
    assert so[0].tham_so == {'so': True, 'muc': 'gt', 'ho_so_id': h2.id, 'trang_id': gt2.id, 'tep': [tep2.sha256]}
    assert so[1].tham_so == {'so': True, 'muc': 'bia', 'ho_so_id': h2.id, 'trang_id': gcn2.id, 'tep': [tep2.sha256], 'bia_rev': h2.bia_rev,
                             'loai_trang': 'GCN', 'goc': GOC, 'xoay': 90}


def test_don_viec_so_da_ket_thuc(phien):
    from datetime import datetime, timedelta, timezone
    db, h, gt, _, _ = _ho_so(phien)
    cu, moi = datetime.now(timezone.utc) - timedelta(days=10), datetime.now(timezone.utc)
    ds = [M.Job(dia_ban_id=db.id, loai='anh_trang', trang_thai=tt, tham_so=ts, xong_luc=luc) for tt, ts, luc in (
        ('xong', {'so': True}, cu), ('loi', {'so': True}, cu), ('xong', {'so': True}, moi), ('cho', {'so': True}, None),
        ('xong', {'tep': []}, cu))]                       # việc ảnh thường (không so) không đụng
    phien.add_all(ds)
    phien.flush()
    assert anh_so.clean(phien, 7) == 2
    assert anh_so.clean(phien, 0) == 1
    assert sorted(v.trang_thai for v in _viec_so(phien)) == ['cho', 'xong']


def _xong(phien, db, ts, may_tho):
    v = M.Job(dia_ban_id=db.id, loai='anh_trang', trang_thai='xong', tham_so={'so': True, **ts}, ket_qua={'muc': ts['muc'], 'may_tho': may_tho})
    phien.add(v)
    phien.flush()
    return v


def test_so_ket_qua_may_tho_voi_may_chu(phien):
    db, h, gt, gcn, _ = _ho_so(phien)
    lech = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.906]]
    # máy chủ: dò ra góc GOC, xoay 90 cho trang gt; mã bìa 'AB 123456' ở bia_rev hiện tại
    phien.add(M.AuditLog(hanh_dong='tu_do_gt', doi_tuong='tn_ho_so', doi_tuong_id=str(h.id), sau={'trang': gt.id, 'goc_tu_do': GOC, 'xoay_tu_do': 90}))
    h.ma_goi_y = 'AB 123456'
    phien.flush()
    gt_ts = {'muc': 'gt', 'ho_so_id': h.id, 'trang_id': gt.id}
    bia_ts = {'muc': 'bia', 'ho_so_id': h.id, 'trang_id': gcn.id, 'bia_rev': h.bia_rev}
    _xong(phien, db, gt_ts, {'goc': [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.904]], 'xoay': 90})   # lệch 0,4 % → đạt
    v_lech = _xong(phien, db, gt_ts, {'goc': lech, 'xoay': 90})                                           # lệch 0,6 % → lệch
    _xong(phien, db, gt_ts, {'goc': GOC, 'xoay': 0})                                                      # khác xoay → lệch
    _xong(phien, db, gt_ts, {'goc': None, 'xoay': 90})                                                    # một bên không ra góc → lệch
    _xong(phien, db, gt_ts, {'goc': GOC, 'xoay': None})                                                   # góc đạt, không chắc chiều
    _xong(phien, db, gt_ts, {'goc': lech, 'xoay': None})                                                  # góc lệch → lệch
    _xong(phien, db, bia_ts, {'ma': 'AB 123456'})
    _xong(phien, db, bia_ts, {'ma': 'AB 123457'})
    _xong(phien, db, {**bia_ts, 'bia_rev': h.bia_rev + 1}, {'ma': 'X'})                                 # bìa đã đổi
    _xong(phien, db, bia_ts, {'ma': None, 'khong_chac': True})                                            # máy thợ không chắc
    _, h3, gt3, _, _ = _ho_so(phien, 'HS3')
    phien.add(M.Job(dia_ban_id=db.id, loai=TN.JOB_KIND_GT, trang_thai='cho', khoa_trung=f'do_gt:{gt3.id}'))
    _xong(phien, db, {'muc': 'gt', 'ho_so_id': h3.id, 'trang_id': gt3.id}, {'goc': GOC, 'xoay': 0})       # máy chủ chưa làm → chờ
    _, h4, gt4, _, tep4 = _ho_so(phien, 'HS4')
    _xong(phien, db, {'muc': 'gt', 'ho_so_id': h4.id, 'trang_id': gt4.id, 'tep': [tep4.sha256]}, {'goc': None, 'xoay': 0})   # cả hai không ra thẻ → đạt
    # máy chủ BỎ QUA trang (không nhật ký) mà máy thợ dò ra góc: không tính lệch — 'bo_qua'
    _, h5, gt5, _, tep5 = _ho_so(phien, 'HS5')
    gt5.goc = GOC                                                                                         # người kiểm đã chỉnh góc
    _xong(phien, db, {'muc': 'gt', 'ho_so_id': h5.id, 'trang_id': gt5.id, 'tep': [tep5.sha256]}, {'goc': GOC, 'xoay': 0})
    _, h6, gt6, _, tep6 = _ho_so(phien, 'HS6')
    gt6.xoay = 90                                                                                         # người kiểm đã xoay
    _xong(phien, db, {'muc': 'gt', 'ho_so_id': h6.id, 'trang_id': gt6.id, 'tep': [tep6.sha256]}, {'goc': GOC, 'xoay': 0})
    _, h7, gt7, _, tep7 = _ho_so(phien, 'HS7')
    h7.trang_thai = 'da_chuyen'                                                                           # hồ sơ đã chuyển
    _xong(phien, db, {'muc': 'gt', 'ho_so_id': h7.id, 'trang_id': gt7.id, 'tep': [tep7.sha256]}, {'goc': GOC, 'xoay': 0})
    _, h8, gt8, _, _ = _ho_so(phien, 'HS8')
    _xong(phien, db, {'muc': 'gt', 'ho_so_id': h8.id, 'trang_id': gt8.id, 'tep': ['f' * 64]}, {'goc': GOC, 'xoay': 0})   # ảnh đã bị thay
    _xong(phien, db, {'muc': 'gt', 'ho_so_id': h8.id, 'trang_id': 999999, 'tep': ['f' * 64]}, {'goc': GOC, 'xoay': 0})    # trang đã xóa
    phien.flush()
    kq = anh_so.compare_number(phien)
    assert kq['gt'] == {'dat': 2, 'lech': 4, 'khong_chac': 1, 'cho': 1, 'bia_doi': 0, 'bo_qua': 5}
    assert kq['bia'] == {'dat': 1, 'lech': 1, 'khong_chac': 1, 'cho': 0, 'bia_doi': 1, 'bo_qua': 0}
    ca = {c['viec_id']: c for c in kq['ca_lech']}
    assert abs(ca[v_lech.id]['lech_goc'] - 0.006) < 1e-9
    assert anh_so.angle_mismatch(GOC, None) is None and anh_so.angle_mismatch(GOC, GOC) == 0


def _nhan(phien, db, py, rust, ngay=None):
    from datetime import datetime, timezone
    v = M.Job(dia_ban_id=db.id, loai='anh_trang', trang_thai='xong', xong_luc=ngay or datetime.now(timezone.utc),
               tham_so={'so': True, 'muc': 'nhan', 'trang_id': 1}, ket_qua={'muc': 'nhan', 'may_chu': py, 'rust': rust})
    phien.add(v)
    phien.flush()
    return v


def test_so_nhan_mo_toi_va_sat_nguong(phien):
    import sys
    from datetime import datetime, timezone

    from trung_tam.tiep_nhan import PROJECT_ROOT
    sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
    from may_chu import anh
    assert (anh_so.THRESHOLD_NET, anh_so.DARK_THRESHOLD) == (anh.THRESHOLD_NET, anh.THRESHOLD_TO)
    db, *_ = _ho_so(phien)
    ro = {'net': 300.0, 'sang': 200.0, 'nhan': []}
    _nhan(phien, db, ro, {**ro, 'net': 310.0}, datetime(2026, 11, 28, tzinfo=timezone.utc))             # trùng
    _nhan(phien, db, ro, ro, datetime(2026, 11, 27, 18, tzinfo=timezone.utc))                         # 01:00 ngày 28/11 giờ VN: cùng ngày
    _nhan(phien, db, {'net': 20.0, 'sang': 200.0, 'nhan': ['ảnh mờ']}, {'net': 22.0, 'sang': 200.0, 'nhan': ['ảnh mờ']},
          datetime(2026, 11, 29, tzinfo=timezone.utc))                                                     # trùng (mờ hẳn)
    v_lech = _nhan(phien, db, ro, {'net': 300.0, 'sang': 60.0, 'nhan': ['ảnh tối']})                     # lệch hẳn
    v_sat = _nhan(phien, db, {'net': 41.0, 'sang': 200.0, 'nhan': []}, {'net': 39.0, 'sang': 200.0, 'nhan': ['ảnh mờ']})  # lật quanh ngưỡng
    _nhan(phien, db, {'net': 300.0, 'sang': 115.0, 'nhan': []}, {'net': 300.0, 'sang': 118.0, 'nhan': []})    # trùng, sát ngưỡng tối
    v_none = _nhan(phien, db, ro, None)                                                                  # Rust không giải được → lệch
    kq = anh_so.compare_number(phien)
    assert kq['nhan'] == {'dat': 4, 'lech': 3, 'sat': 2, 'ngay': 3}                                     # theo UTC sẽ là 4 ngày
    assert sorted(c['viec_id'] for c in kq['ca_lech']) == [v_lech.id, v_none.id]                         # lệch sát ngưỡng kê riêng
    assert [c['viec_id'] for c in kq['ca_sat']][0] == v_sat.id and all(c['sat_nguong'] for c in kq['ca_sat'])
    assert anh_so.near_threshold({'net': 50, 'sang': 200}) and not anh_so.near_threshold({'net': 51, 'sang': 121})
    assert not anh_so.near_threshold({})
