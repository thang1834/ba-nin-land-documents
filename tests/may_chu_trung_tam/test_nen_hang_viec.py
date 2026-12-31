"""KT-5 phần 2 (viec.nen_qua_hang, TRUNG_TAM_NEN_HANG_VIEC=1): ba việc nền còn chạy bằng BackgroundTasks của tiến trình API ra khỏi nó —
dò thẻ trang GT (việc `do_gt`) và đưa file Báo cáo ngày lên Google Sheet (việc `sheet_bcn`) là việc trong hàng việc do máy làm việc của
máy chủ làm (trung_tam/lam_viec.py, làn ngắn), báo máy tính tripod ghi ngay trong giao dịch của yêu cầu nhận ảnh. Công tắc tắt (mặc định)
thì như cũ. Ảnh, mã đều là dữ liệu giả; Drive giả (dong_bo_nen thay bằng hàm ghi lại)."""

import threading

import pytest
from sqlalchemy import select

from tests.may_chu_trung_tam.test_tiep_nhan import _jpeg, _tao, _trang, dia_ban, kho, nv  # noqa: F401 (fixture)
from tests.may_chu_trung_tam.test_tien_do_bao_cao_ngay import db, tren_may  # noqa: F401 (fixture)
from trung_tam import lam_viec
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN
from trung_tam import tripod as KT
from trung_tam import viec as V
from trung_tam.routers import tien_do_bao_cao_ngay as R

pytestmark = pytest.mark.chi_python('đổi biến môi trường và tự điều khiển máy làm việc trong tiến trình test')

GOC = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]


@pytest.fixture(params=[False, True], ids=['tat', 'bat'])
def bat(request, monkeypatch):
    if request.param:
        monkeypatch.setenv(V.JOB_QUEUE_BACKGROUND, '1')
    else:
        monkeypatch.delenv(V.JOB_QUEUE_BACKGROUND, raising=False)
    return request.param


def _viec(phien, loai):
    phien.expire_all()
    return phien.execute(select(M.Job).where(M.Job.loai == loai).order_by(M.Job.id)).scalars().all()


def _hs(kh, h, id_):
    return kh.get(f'/api/v1/tiep-nhan/{id_}', headers=h).json()


# ------------------------------------------------------------------------------------------------------------ dò thẻ GT
def test_do_the_gt(may_khach, nv, dia_ban, kho, app_thu, phien, monkeypatch, khoi_dong_lai, bat):  # noqa: F811
    """Tắt: dò thẻ chạy nền ngay sau khi trả lời, không có việc. Bật: trả lời xong trang chưa có góc, một việc do_gt chờ; API khởi động
    lại vẫn còn việc; máy làm việc làm → cùng góc, cùng nhật ký tu_do_gt như đường cũ, việc xóa khỏi bảng."""
    monkeypatch.setattr(TN, '_quadrant', lambda jpeg, loai: GOC)
    monkeypatch.setattr(TN, '_gt_label', lambda kho_, sha, jpeg, goc: 0)
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GT', op='op-gt-0001').json()['trang']
    vs = _viec(phien, TN.JOB_KIND_GT)
    if bat:
        assert _hs(may_khach, nv, hs['id'])['trang'][0]['goc'] is None
        assert [(v.trang_thai, v.tham_so, v.khoa_trung, v.nguoi_tao_id) for v in vs] == [
            ('cho', {'ho_so_id': hs['id'], 'trang_id': t['id']}, f'do_gt:{t["id"]}', None)]
        khoi_dong_lai()
        assert lam_viec.run_one_job(app_thu.state.session_factory, app_thu.state.file_store, all_kind=lam_viec.SHORT_LANE) == 'xong'
        assert _viec(phien, TN.JOB_KIND_GT) == []
    else:
        assert vs == []
    assert _hs(may_khach, nv, hs['id'])['trang'][0]['goc'] == GOC
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tu_do_gt')).scalars().all()
    assert [(x.sau, x.nguoi_dung_id) for x in nk] == [({'trang': t['id'], 'goc_tu_do': GOC}, None)]


def test_do_the_gt_trang_da_chinh_va_loi(may_khach, nv, dia_ban, kho, app_thu, phien, monkeypatch):  # noqa: F811
    """Bật: trang được chỉnh góc tay trước khi máy làm việc tới → bỏ kết quả, việc vẫn xóa; dò hỏng bất ngờ → việc về hàng thử lại."""
    monkeypatch.setenv(V.JOB_QUEUE_BACKGROUND, '1')
    monkeypatch.setattr(TN, '_quadrant', lambda jpeg, loai: GOC)
    monkeypatch.setattr(TN, '_gt_label', lambda kho_, sha, jpeg, goc: 0)
    nm = app_thu.state.session_factory
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GT', op='op-gt-0002').json()['trang']
    tay = [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]]
    assert may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}/nan', headers=nv, json={'goc': tay}).status_code == 200
    assert lam_viec.run_one_job(nm, app_thu.state.file_store, all_kind=lam_viec.SHORT_LANE) == 'xong'
    assert _hs(may_khach, nv, hs['id'])['trang'][0]['goc'] == tay and _viec(phien, TN.JOB_KIND_GT) == []
    _trang(may_khach, nv, hs['id'], 'GT', op='op-gt-0003')

    def hong(*a):
        raise RuntimeError('lỗi lạ')
    monkeypatch.setattr(TN, 'process_gt_background', hong)
    assert lam_viec.run_one_job(nm, app_thu.state.file_store, all_kind=lam_viec.SHORT_LANE) == 'loi'
    assert [(v.trang_thai, v.so_lan_nhan) for v in _viec(phien, TN.JOB_KIND_GT)] == [('cho', 1)]


# ------------------------------------------------------------------------------------------------------------ tripod
@pytest.mark.nhieu_ket_noi
def test_tripod_bao_may_tinh(may_khach, vao, nv, dia_ban, app_thu, phien, monkeypatch, bat):  # noqa: F811
    """Bật: báo xong lệnh nằm trong chính giao dịch nhận ảnh (KT.xong — giao dịch riêng sau commit — không gọi); trang GT của tripod
    thành việc do_gt. Tắt: KT.xong sau commit như cũ. Hai đường máy tính đều nhận được trang."""
    monkeypatch.setattr(TN, '_quadrant', lambda jpeg, loai: None)
    monkeypatch.setattr(TN, '_gt_label', lambda kho_, sha, jpeg, goc: 0)
    goi_xong = []
    xong_cu = KT.done
    monkeypatch.setattr(KT, 'done', lambda *a, **k: (goi_xong.append(a[1]), xong_cu(*a, **k))[1])
    import sys
    import types
    monkeypatch.setenv(TN.NUMBER_IMAGE_BOUNDARY, 'nhan')                       # so nhãn (GĐ C hướng A) cả ở ảnh tripod của hồ sơ
    monkeypatch.setitem(sys.modules, 'banin_loi', types.SimpleNamespace(anh_do_anh_tep=lambda b: (300.0, 200.0, 4000, 3000),
                                                                        KhongChac=ValueError))
    dt = vao('nv@gmail.com', thiet_bi={'ten': 'Điện thoại giá', 'loai': 'android'})
    hs = _tao(may_khach, nv, dia_ban.id)
    duong = f'/api/v1/dia-ban/{dia_ban.id}/tripod'
    assert may_khach.post(f'{duong}/bat', headers=dt, json={'rong': 4000, 'cao': 3000}).status_code == 200
    kq = {}
    th = threading.Thread(target=lambda: kq.setdefault('r', may_khach.post(f'{duong}/chup', headers=nv, json={'ho_so_id': hs['id'],
                                                                                                          'loai': 'GT'})))
    th.start()
    from tests.may_chu_trung_tam.test_tiep_nhan_sua import _cho_lenh
    _cho_lenh(may_khach, duong, nv)
    l = may_khach.get(f'{duong}/lenh', headers=dt).json()['lenh']
    r = may_khach.post(f'/api/v1/tripod/lenh/{l["id"]}/anh', headers=dt, files={'anh': ('a.jpg', _jpeg(), 'image/jpeg')})
    th.join(10)
    assert r.status_code == 200 and kq['r'].status_code == 200 and kq['r'].json()['trang']['loai'] == 'GT'
    assert goi_xong == ([] if bat else [l['id']])
    assert len(_viec(phien, TN.JOB_KIND_GT)) == (1 if bat else 0)
    (so,) = _viec(phien, TN.JOB_KIND_IMAGE)
    assert so.tham_so['muc'] == 'nhan' and so.tham_so['trang_id'] == kq['r'].json()['trang']['id'] and so.ket_qua['rust']['rong'] == 4000


# ------------------------------------------------------------------------------------------------------------ Google Sheet Báo cáo ngày
def test_sheet_bao_cao_ngay(tren_may, db, phien, may_khach, vao, app_thu, monkeypatch, bat):  # noqa: F811
    """Máy chủ nối Drive (giả). Tắt: mỗi lần file đổi, dong_bo_nen chạy nền sau khi trả lời. Bật: một việc sheet_bcn mỗi địa bàn (lần đổi
    sau khi việc còn chờ không xếp trùng); máy làm việc đưa lên một lần rồi xóa việc; file đổi đúng lúc đang đưa → tự xếp thêm một lượt."""
    dua = []
    monkeypatch.setattr(R, '_has_drive', lambda app: True)
    monkeypatch.setattr(R, '_worker_drive', lambda: object())
    monkeypatch.setattr(R, 'dong_bo_nen', lambda app, id_: dua.append(id_))
    u = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay'
    h = vao('sua@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.post(f'{u}/tao-file', headers=h).status_code == 200
    assert may_khach.put(f'{u}/ky-theo-doi', headers=h, json={'ky': 'tháng 11'}).status_code == 200
    vs = _viec(phien, R.SHEET_JOB_KIND)
    if not bat:
        assert dua == [db.id, db.id] and vs == []
        return
    assert dua == [] and [(v.trang_thai, v.dia_ban_id, v.khoa_trung, v.nguoi_tao_id) for v in vs] == [
        ('cho', db.id, f'sheet_bcn:{db.id}', None)]
    nm = app_thu.state.session_factory
    assert lam_viec.run_one_job(nm, app_thu.state.file_store, all_kind=lam_viec.SHORT_LANE) == 'xong'
    assert dua == [db.id] and _viec(phien, R.SHEET_JOB_KIND) == []

    def dua_va_sua(app, id_):                      # người dùng lưu kỳ đúng lúc máy làm việc đang đưa bản cũ lên
        dua.append(id_)
        assert may_khach.put(f'{u}/ky-theo-doi', headers=h, json={'ky': 'tháng 12'}).status_code == 200
        assert [v.trang_thai for v in _viec(phien, R.SHEET_JOB_KIND)] == ['dang_lam']     # đang làm: không xếp trùng
    may_khach.put(f'{u}/ky-theo-doi', headers=h, json={'ky': 'tháng 11 bis'})
    monkeypatch.setattr(R, 'dong_bo_nen', dua_va_sua)
    assert lam_viec.run_one_job(nm, app_thu.state.file_store, all_kind=lam_viec.SHORT_LANE) == 'xong'
    assert [v.trang_thai for v in _viec(phien, R.SHEET_JOB_KIND)] == ['cho']              # file đổi trong lúc đưa → thêm một lượt
    monkeypatch.setattr(R, 'dong_bo_nen', lambda app, id_: dua.append(id_))
    assert lam_viec.run_one_job(nm, app_thu.state.file_store, all_kind=lam_viec.SHORT_LANE) == 'xong'
    assert dua == [db.id] * 3 and _viec(phien, R.SHEET_JOB_KIND) == []
    assert lam_viec.run_one_job(nm, app_thu.state.file_store, all_kind=lam_viec.SHORT_LANE) is None


def test_sheet_khong_noi_drive_khong_xep_viec(tren_may, db, phien, may_khach, vao, monkeypatch, bat):  # noqa: F811
    """Máy chủ chưa nối Drive: không đưa lên, không xếp việc — như trước."""
    u = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay'
    h = vao('sua@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.post(f'{u}/tao-file', headers=h).status_code == 200
    assert _viec(phien, R.SHEET_JOB_KIND) == []


def test_cac_loai_moi_o_lan_ngan_va_ban_rust():
    """Hai loại mới chỉ máy làm việc của máy chủ làm (làn ngắn); vòng nhận việc bản Rust cùng danh sách (viec_nen/lam_viec.rs)."""
    import re
    from pathlib import Path
    assert {TN.JOB_KIND_GT, R.SHEET_JOB_KIND} <= set(lam_viec.SHORT_LANE)
    rs = (Path(__file__).resolve().parents[2] / 'rust' / 'crates' / 'may_chu' / 'src' / 'viec_nen' / 'lam_viec.rs').read_text(encoding='utf-8')
    for ten, py in (('CAC_LOAI', lam_viec.ALL_KIND), ('LAN_DAI', lam_viec.LONG_LANE), ('LAN_NGAN', lam_viec.SHORT_LANE)):
        ds = re.search(rf'const {ten}: \[&str; \d+\] = \[([^\]]*)\]', rs).group(1)
        assert re.findall(r'"([a-z0-9_]+)"', ds) == list(py), ten


@pytest.mark.nhieu_ket_noi
def test_sheet_yeu_cau_dang_ghi_luc_lam_xong_khong_mat_luot(tren_may, db, phien, may_khach, vao, app_thu, monkeypatch):  # noqa: F811
    """Kiểm chéo #921: yêu cầu B đang ghi file (giữ khóa file của địa bàn, thấy việc còn mở nên không xếp) đúng lúc máy làm việc xong
    lượt cũ — giao dịch cuối của máy làm việc chờ B commit rồi mới đọc lại sha256, thấy bản của B → xếp thêm một lượt."""
    from trung_tam import tep_dia_ban as TDB
    monkeypatch.setenv(V.JOB_QUEUE_BACKGROUND, '1')
    monkeypatch.setattr(R, '_has_drive', lambda app: True)
    monkeypatch.setattr(R, '_worker_drive', lambda: object())
    u = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay'
    h = vao('sua@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.post(f'{u}/tao-file', headers=h).status_code == 200
    nm = app_thu.state.session_factory
    duong = 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx'
    b, xong_b = nm(), threading.Event()

    def b_dang_ghi(app, id_):
        R._lock_report(b, id_)                        # như _edit_report_file / tep_dia_ban: khóa file rồi ghi bản mới (chưa commit)
        t = M.FileRecord(sha256='f' * 64, co=1)
        b.add(t)
        b.flush()
        TDB.write(b, id_, [(duong, t.sha256, 1)])
        R.hen_dong_bo(b, id_)                  # việc cũ đang làm → không xếp trùng
        threading.Timer(1.0, lambda: (b.commit(), xong_b.set())).start()
    monkeypatch.setattr(R, 'dong_bo_nen', b_dang_ghi)
    assert lam_viec.run_one_job(nm, app_thu.state.file_store, all_kind=lam_viec.SHORT_LANE) == 'xong'
    assert xong_b.is_set()                     # máy làm việc đã chờ B
    b.close()
    assert [v.trang_thai for v in _viec(phien, R.SHEET_JOB_KIND)] == ['cho']


def test_sheet_loi_bat_ngo_ve_hang(tren_may, db, phien, may_khach, vao, app_thu, monkeypatch):  # noqa: F811
    """Lỗi không lường lúc chuẩn bị đưa (cấu hình / CSDL…): việc về hàng thử lại, làn ngắn không chết, không kẹt "đang làm"."""
    monkeypatch.setenv(V.JOB_QUEUE_BACKGROUND, '1')
    monkeypatch.setattr(R, '_has_drive', lambda app: True)
    u = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay'
    h = vao('sua@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.post(f'{u}/tao-file', headers=h).status_code == 200

    def hong():
        raise RuntimeError('lỗi lạ')
    monkeypatch.setattr(R, '_worker_drive', hong)
    assert lam_viec.run_one_job(app_thu.state.session_factory, app_thu.state.file_store, all_kind=lam_viec.SHORT_LANE) == 'loi'
    assert [(v.trang_thai, v.so_lan_nhan) for v in _viec(phien, R.SHEET_JOB_KIND)] == [('cho', 1)]


# ------------------------------------------------------------------------------------------------------------ Dọn ảnh cũ
def test_don_anh_xoa_tep(may_khach, nv, dia_ban, kho, app_thu, phien, bat):  # noqa: F811
    """Dọn ảnh cũ xóa dòng `tep` trong yêu cầu; tệp trên đĩa: tắt — xóa ngay sau khi trả lời (BackgroundTasks); bật — việc delete_image, máy
    làm việc xóa, trừ tệp đã có lại dòng `tep` (ảnh cùng nội dung gửi lại sau lúc dọn) — tệp đó giữ."""
    from datetime import timedelta

    from sqlalchemy import update
    cu = TN.today() - timedelta(days=40)
    anh = [_jpeg((7, 8, 9)), _jpeg((9, 8, 7))]
    sha = []
    for i, a in enumerate(anh):
        hs = _tao(may_khach, nv, dia_ban.id)
        t = _trang(may_khach, nv, hs['id'], 'GCN', op=f'op-d-{i:04d}', anh=a).json()['trang']
        sha.append(phien.get(M.FileRecord, phien.get(M.IntakePage, t['id']).tep_id).sha256)
        may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv)              # đã hủy nhận: dọn được
        phien.execute(update(M.IntakeDossier).where(M.IntakeDossier.id == hs['id']).values(ngay=cu))
    phien.commit()
    assert all(kho.has_file(s) for s in sha)
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/don-anh', headers=nv, json={})
    assert r.status_code == 200 and r.json()['tep_xoa'] == 2, r.text
    vs = _viec(phien, TN.JOB_KIND_DELETE_IMAGE)
    if not bat:
        assert vs == [] and not any(kho.has_file(s) for s in sha)
        return
    assert [(v.trang_thai, sorted(v.tham_so['sha256']), v.nguoi_tao_id) for v in vs] == [('cho', sorted(sha), None)]
    assert all(kho.has_file(s) for s in sha)                                              # trả lời không chờ xóa tệp
    hs = _tao(may_khach, nv, dia_ban.id)                                           # ảnh thứ hai gửi lại trước khi máy làm việc tới
    _trang(may_khach, nv, hs['id'], 'GCN', op='op-d-0009', anh=anh[1])
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, all_kind=lam_viec.SHORT_LANE) == 'xong'
    assert not kho.has_file(sha[0]) and kho.has_file(sha[1]) and _viec(phien, TN.JOB_KIND_DELETE_IMAGE) == []
    assert may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{_hs(may_khach, nv, hs["id"])["trang"][0]["id"]}/anh',
                         headers=nv).status_code == 200


def test_don_anh_tep_xoa_hong_ve_hang(may_khach, nv, dia_ban, kho, app_thu, phien, monkeypatch):  # noqa: F811
    """Kiểm chéo #931: một tệp xóa hỏng (PermissionError) không chặn tệp sau; việc về hàng thử lại, lần sau xóa nốt tệp còn lại; dòng
    `tep` có lại ngay trước lúc xóa (xét từng tệp, không một lần cho cả việc) thì giữ tệp."""
    from datetime import timedelta

    from sqlalchemy import update
    monkeypatch.setenv(V.JOB_QUEUE_BACKGROUND, '1')
    cu = TN.today() - timedelta(days=40)
    anh = [_jpeg((11, 12, 13)), _jpeg((13, 12, 11)), _jpeg((5, 5, 5))]
    sha = []
    for i, a in enumerate(anh):
        hs = _tao(may_khach, nv, dia_ban.id)
        t = _trang(may_khach, nv, hs['id'], 'GCN', op=f'op-h-{i:04d}', anh=a).json()['trang']
        sha.append(phien.get(M.FileRecord, phien.get(M.IntakePage, t['id']).tep_id).sha256)
        may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv)
        phien.execute(update(M.IntakeDossier).where(M.IntakeDossier.id == hs['id']).values(ngay=cu))
    phien.commit()
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/don-anh', headers=nv, json={}).json()['tep_xoa'] == 3
    [v] = _viec(phien, TN.JOB_KIND_DELETE_IMAGE)
    thu_tu = v.tham_so['sha256']
    xoa_that, da_goi = TN.delete_image_file, []

    def xoa(kho_, s):
        da_goi.append(s)
        if s == thu_tu[0] and da_goi.count(s) == 1:
            raise PermissionError('không có quyền')
        if s == thu_tu[1]:                         # đúng lúc này ảnh của tệp thứ ba được gửi lại (dòng `tep` có lại)
            hs = _tao(may_khach, nv, dia_ban.id)
            _trang(may_khach, nv, hs['id'], 'GCN', op='op-h-0009', anh=anh[sha.index(thu_tu[2])])
        xoa_that(kho_, s)
    monkeypatch.setattr(TN, 'delete_image_file', xoa)
    nm = app_thu.state.session_factory
    assert lam_viec.run_one_job(nm, kho, all_kind=lam_viec.SHORT_LANE) == 'loi'
    assert da_goi == thu_tu[:2]                                                     # tệp thứ ba có lại dòng `tep`: không xóa
    assert kho.has_file(thu_tu[0]) and not kho.has_file(thu_tu[1]) and kho.has_file(thu_tu[2])
    [v] = _viec(phien, TN.JOB_KIND_DELETE_IMAGE)
    assert (v.trang_thai, v.so_lan_nhan) == ('cho', 1) and 'không xóa được 1 tệp' in v.thong_bao
    assert lam_viec.run_one_job(nm, kho, all_kind=lam_viec.SHORT_LANE) == 'xong'
    assert not kho.has_file(thu_tu[0]) and kho.has_file(thu_tu[2]) and _viec(phien, TN.JOB_KIND_DELETE_IMAGE) == []


def _don_mot(may_khach, nv, dia_ban, phien, anh, op):  # noqa: F811
    """Một hồ sơ đã hủy 40 ngày trước có một trang ảnh `anh` → Dọn ảnh cũ (TRUNG_TAM_NEN_HANG_VIEC=1): dòng `tep` đã xóa, tệp còn trên
    đĩa chờ việc delete_image → sha256 của tệp."""
    from datetime import timedelta

    from sqlalchemy import update
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GCN', op=op, anh=anh).json()['trang']
    sha = phien.get(M.FileRecord, phien.get(M.IntakePage, t['id']).tep_id).sha256
    may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv)
    phien.execute(update(M.IntakeDossier).where(M.IntakeDossier.id == hs['id']).values(ngay=TN.today() - timedelta(days=40)))
    phien.commit()
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/don-anh', headers=nv, json={}).json()['tep_xoa'] == 1
    assert [v.tham_so['sha256'] for v in _viec(phien, TN.JOB_KIND_DELETE_IMAGE)] == [[sha]]
    phien.commit()
    return sha


def _luong(fn, kq):
    """Chạy fn trong luồng, lỗi cũng vào kq (Kiểm #721 test_gui_anh_cho_viec_xoa đỏ mà log
    không có traceback của luồng — assert sau chỉ thấy kq rỗng/sai, không biết luồng chết vì gì)."""
    def chay():
        try:
            kq.append(fn())
        except BaseException as e:  # noqa: BLE001 — đưa nguyên lỗi ra assert của test
            kq.append(e)
    return threading.Thread(target=chay)


def _cho_khoa_tep(nm, sha, x, kq=()):
    """Chờ tới khi có một kết nối đang CHỜ (chưa được cấp) khóa advisory `tep:<sha>` — tức luồng `x` đã tới đúng chỗ lấy khóa và bị
    chặn ở đó, không chỉ chạy chậm. Soi pg_locks bằng kết nối riêng: khóa advisory bigint = (classid << 32) | objid."""
    from sqlalchemy import text

    from trung_tam import khoa_chung
    so = khoa_chung.lock_number('tep', sha) & (2**64 - 1)          # classid/objid là hai nửa 32-bit không dấu của so(); so() có dấu
    with nm() as xem:
        for _ in range(1200):   # trần 60 s: máy tải nặng (Kiểm #729) luồng tới khóa chậm hơn 30 s cũ
            # Lọc đúng CSDL này + khóa một số (objsubid = 1): pg_locks là của cả cụm, tiến trình song song (-n) ở CSDL _gw* khác
            # chờ cùng khóa tep:<sha> cũng lọt vào nếu không lọc (mẫu CHO_KHOA_SU_KIEN của test_cua_rust_ghi). So từng nửa
            # classid/objid thay vì ghép (classid::bigint << 32) | objid trong SQL: phép ghép đó cho bigint có dấu (âm khi
            # so() âm) nên không bao giờ bằng :so không dấu — subset #734, test_don_anh_xoa_tep_duoi_khoa_theo_sha cùng mẫu.
            if xem.execute(text("SELECT EXISTS (SELECT 1 FROM pg_locks WHERE locktype = 'advisory' AND NOT granted AND objsubid = 1 "
                                "AND classid::bigint = :cao AND objid::bigint = :thap "
                                "AND database = (SELECT oid FROM pg_database WHERE datname = current_database()))"),
                           {'cao': so >> 32, 'thap': so & 0xFFFFFFFF}).scalar():
                return
            assert x.is_alive(), f'luồng đã xong mà không chờ khóa tep: {kq!r}'
            x.join(0.05)
        cho = [((c << 32) | o, pid) for c, o, pid in xem.execute(text(
            "SELECT classid::bigint, objid::bigint, pid FROM pg_locks "
            "WHERE locktype = 'advisory' AND NOT granted AND objsubid = 1 "
            "AND database = (SELECT oid FROM pg_database WHERE datname = current_database())")).all()]
    raise AssertionError(f'không thấy ai chờ khóa tep {sha} (số {so}) sau 60 giây; kq={kq!r}; advisory đang chờ={cho}')


@pytest.mark.nhieu_ket_noi                   # khóa advisory tái nhập trong cùng kết nối: cần kết nối riêng, commit thật
def test_xoa_anh_cho_luot_gui_cung_noi_dung(may_khach, nv, dia_ban, kho, app_thu, phien, monkeypatch):  # noqa: F811
    """Kiểm chéo #931, khe TOCTOU phía xóa: lượt gửi ảnh cùng nội dung đang dở (giữ khoa_tep như nhan_trang, tệp đã có trên đĩa nên không
    ghi lại, dòng `tep` chưa commit) → việc delete_image chờ khóa, rồi thấy dòng `tep` → giữ tệp. Trước đây việc xét "không còn dòng `tep`"
    ngay rồi xóa tệp mà lượt gửi vừa dùng."""
    monkeypatch.setenv(V.JOB_QUEUE_BACKGROUND, '1')
    nm, anh = app_thu.state.session_factory, _jpeg((31, 32, 33))
    sha = _don_mot(may_khach, nv, dia_ban, phien, anh, 'op-k-0001')
    kq = []
    with nm() as gui, gui.begin():
        TN.file_lock(gui, sha)
        assert kho.receive_file(sha, [kho.path_of(sha).read_bytes()])[1] is False             # đã có trên đĩa: không ghi lại
        TN.file_id(gui, sha, kho.path_of(sha).stat().st_size)
        x = _luong(lambda: lam_viec.run_one_job(nm, kho, all_kind=lam_viec.SHORT_LANE), kq)
        x.start()
        _cho_khoa_tep(nm, sha, x, kq)                                                # việc xóa đang chờ khóa
        assert kho.has_file(sha)
    x.join(60)
    assert not x.is_alive(), kq
    assert kq == ['xong'] and kho.has_file(sha) and _viec(phien, TN.JOB_KIND_DELETE_IMAGE) == []


@pytest.mark.nhieu_ket_noi                   # khóa advisory tái nhập trong cùng kết nối: cần kết nối riêng, commit thật
def test_gui_anh_cho_viec_xoa_cung_noi_dung(may_khach, nv, dia_ban, kho, app_thu, phien, monkeypatch):  # noqa: F811
    """Kiểm chéo #931, khe TOCTOU phía ghi: việc xóa đang giữ khoa_tep (đã xét không còn dòng `tep`, chưa xóa tệp) → lượt gửi lại ảnh cùng
    nội dung chờ khóa; việc xóa xong tệp thì lượt gửi ghi lại tệp — ảnh của hồ sơ mới mở được. Trước đây lượt gửi thấy tệp còn trên
    đĩa nên không ghi, rồi việc xóa mất."""
    monkeypatch.setenv(V.JOB_QUEUE_BACKGROUND, '1')
    nm, anh = app_thu.state.session_factory, _jpeg((41, 42, 43))
    sha = _don_mot(may_khach, nv, dia_ban, phien, anh, 'op-k-0002')
    hs = _tao(may_khach, nv, dia_ban.id)
    kq = []
    with nm() as xoa, xoa.begin():
        TN.file_lock(xoa, sha)
        assert xoa.execute(select(M.FileRecord.id).where(M.FileRecord.sha256 == sha)).first() is None
        x = _luong(lambda: _trang(may_khach, nv, hs['id'], 'GCN', op='op-k-0003', anh=anh), kq)
        x.start()
        _cho_khoa_tep(nm, sha, x, kq)                                                # lượt gửi đang chờ khóa
        TN.delete_image_file(kho, sha)
    x.join(60)
    assert not x.is_alive(), kq
    assert kq and not isinstance(kq[0], BaseException), kq
    assert kq[0].status_code == 200, kq[0].text
    assert kho.has_file(sha)                                                               # ghi lại sau khi việc xóa nhả khóa
    tid = kq[0].json()['trang']['id']
    assert may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{tid}/anh', headers=nv).status_code == 200
    assert lam_viec.run_one_job(nm, kho, all_kind=lam_viec.SHORT_LANE) == 'xong'      # việc thật tới sau: có dòng `tep` → giữ
    assert kho.has_file(sha)
