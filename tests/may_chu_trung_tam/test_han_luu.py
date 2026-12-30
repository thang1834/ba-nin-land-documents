"""Tự dọn theo hạn lưu trên máy chủ (BM-13 — trung_tam/han_luu.py, migration 2c4f374671d6): ảnh Tiếp nhận của hồ sơ đã chuyển / đã hủy
30 ngày, tn_lich_su 90 ngày (kể cả dòng mồ côi), nhat_ky 24 tháng qua đường xóa duy nhất trigger chấp nhận; mặc định tắt, chạy thử chỉ
liệt kê, không gọi Drive."""

import dataclasses
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from trung_tam import cau_hinh as CH
from trung_tam import han_luu as HL
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN
from trung_tam.kho_tep import FileStore

BAY_GIO = datetime.now(timezone.utc)


class DriveCam:
    """Drive giả: gọi bất cứ gì là ghi lại — tự dọn không được đụng Drive."""
    def __init__(self):
        self.goi = []

    def __getattr__(self, ten):
        self.goi.append(ten)
        raise AssertionError(f'tự dọn theo hạn lưu gọi Drive: {ten}')


@pytest.fixture
def drive_cam():
    return DriveCam()


@pytest.fixture
def kho(app_thu, goc_may_chu, drive_cam):
    k = FileStore(goc_may_chu / 'kho_tep', drive=lambda: drive_cam)
    app_thu.state.file_store, app_thu.state.drive_store = k, drive_cam
    return k


def _che_do(app, gia_tri):
    app.state.config = dataclasses.replace(app.state.config, retention=gia_tri)


def _tep(phien, kho, goc, noi_dung):
    f = goc / 'nguon.bin'
    f.write_bytes(noi_dung)
    sha, co, _ = kho.import_file(f)
    t = M.FileRecord(sha256=sha, co=co)
    phien.add(t)
    phien.flush()
    return t


@pytest.fixture
def du_lieu(phien, kho, goc_may_chu):
    """Địa bàn có hồ sơ quá / chưa quá hạn, dòng tn_lich_su và nhat_ky cũ / mới. → dict tên → id / sha."""
    db = M.Locality(ma='tinh_t/xa_h', ten_tinh='Tỉnh T', ten_xa='Xã H')
    phien.add(db)
    phien.flush()
    hom_nay = TN.today()
    out = {'db': db.id, 'sha': {}}
    # (tên, trạng thái, tuổi theo ngày nhận, số trang, tuổi lần chuyển / sửa cuối, có dấu lên Drive)
    # e: quá hạn nhưng ảnh chưa lên Drive (token chết) → giữ; f: nhận 40 ngày trước, hôm qua mới chuyển → chưa tới hạn
    for ten, trang_thai, tuoi, so_trang, tuoi_chuyen, len_drive in (
            ('a', 'da_chuyen', 40, 2, 35, True), ('b', 'huy', 31, 1, 31, True), ('c', 'da_chuyen', 10, 1, 10, True),
            ('d', 'cho_chuyen', 60, 1, 60, True), ('e', 'da_chuyen', 40, 1, 35, False), ('f', 'da_chuyen', 40, 1, 1, True)):
        luc = BAY_GIO - timedelta(days=tuoi_chuyen)
        h = M.IntakeDossier(dia_ban_id=db.id, ngay=hom_nay - timedelta(days=tuoi), thon='Thôn Một', ma=f'AB 1000000{ten}', trang_thai=trang_thai,
                     chuyen={'luc': luc.isoformat()} if trang_thai == 'da_chuyen' else None)
        phien.add(h)
        phien.flush()
        out[ten] = h.id
        for i in range(so_trang):
            t = _tep(phien, kho, goc_may_chu, f'anh {ten} {i}'.encode())
            out['sha'].setdefault(ten, []).append(t.sha256)
            if len_drive:
                kho.write_stamp(t.sha256, f'id-{ten}-{i}')
            phien.add(M.IntakePage(ho_so_id=h.id, loai='GCN', stt=i + 1, tep_id=t.id, rong=10, cao=10))
        phien.flush()
        phien.execute(update(M.IntakeDossier).where(M.IntakeDossier.id == h.id).values(sua_luc=luc))
    cu = BAY_GIO - timedelta(days=100)
    phien.add_all([M.IntakeHistory(luc=cu, luot='l1', ho_so_id=out['c'], bang='tn_ho_so', viec='sua', ban_ghi_id=out['c'], truoc={}, sau={}),
                   M.IntakeHistory(luc=cu, luot='l2', ho_so_id=987654321, bang='tn_trang', viec='xoa', ban_ghi_id=1, truoc={}),   # mồ côi
                   M.IntakeHistory(luc=BAY_GIO - timedelta(days=80), luot='l3', ho_so_id=987654321, bang='tn_trang', viec='xoa',
                              ban_ghi_id=2, truoc={})])
    phien.add_all([M.AuditLog(luc=BAY_GIO - timedelta(days=760), hanh_dong='xem_giay_to', doi_tuong='don_dkdd', doi_tuong_id='1',
                            sau={'giay': 'PDF đơn'}),
                   M.AuditLog(luc=BAY_GIO - timedelta(days=740), hanh_dong='sua', doi_tuong='ra_soat_dong', doi_tuong_id='2'),
                   M.AuditLog(luc=BAY_GIO - timedelta(days=700), hanh_dong='sua', doi_tuong='ra_soat_dong', doi_tuong_id='3')])
    phien.flush()
    return out


def _dem(phien):
    phien.expire_all()
    return {'trang': phien.execute(select(func.count()).select_from(M.IntakePage)).scalar(),
            'tn_lich_su_cu': phien.execute(select(func.count()).select_from(M.IntakeHistory).where(M.IntakeHistory.luot.in_(('l1', 'l2', 'l3')))).scalar(),
            'nhat_ky_cu': phien.execute(select(func.count()).select_from(M.AuditLog).where(M.AuditLog.luc < BAY_GIO - timedelta(days=600))).scalar()}


def test_mac_dinh_tat_khong_lam_gi(app_thu, phien, du_lieu, kho, drive_cam):
    assert app_thu.state.config.retention == 'tat'
    truoc = _dem(phien)
    assert HL.run_pass(app_thu) == {'che_do': 'tat'}
    assert _dem(phien) == truoc and all(kho.path_of(s).is_file() for ds in du_lieu['sha'].values() for s in ds)
    _che_do(app_thu, 'la')                                  # giá trị lạ (cau_hinh đã báo ĐÁNG NGỜ) tính như tắt
    assert HL.run_pass(app_thu) == {'che_do': 'tat'} and _dem(phien) == truoc and drive_cam.goi == []


@pytest.mark.parametrize('cach', ['bien_thu', 'co_thu'])
def test_chay_thu_chi_liet_ke(app_thu, phien, du_lieu, kho, drive_cam, cach):
    _che_do(app_thu, 'thu' if cach == 'bien_thu' else 'bat')
    truoc = _dem(phien)
    tom = HL.run_pass(app_thu, thu=cach == 'co_thu')
    assert tom['che_do'] == 'thu'
    assert (tom['anh_tiep_nhan']['ho_so'], tom['anh_tiep_nhan']['trang']) == (2, 3)            # a (2 trang) + b (1); c mới, d chưa chuyển
    assert tom['anh_tiep_nhan']['ma'] == ['tinh_t/xa_h: AB 1000000a', 'tinh_t/xa_h: AB 1000000b']
    assert (tom['tn_lich_su'], tom['nhat_ky']) == (2, 2)
    assert _dem(phien) == truoc and all(kho.path_of(s).is_file() for ds in du_lieu['sha'].values() for s in ds)
    assert not phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'han_luu')).first() and drive_cam.goi == []


def test_bat_xoa_dung_phan_qua_han(app_thu, phien, du_lieu, kho, drive_cam):
    _che_do(app_thu, 'bat')
    tom = HL.run_pass(app_thu)
    assert tom['che_do'] == 'bat' and (tom['anh_tiep_nhan']['ho_so'], tom['anh_tiep_nhan']['trang'], tom['anh_tiep_nhan']['tep_xoa']) == (2, 3, 3)
    assert (tom['tn_lich_su'], tom['nhat_ky']) == (2, 2)
    phien.expire_all()
    con = {h: phien.execute(select(func.count()).select_from(M.IntakePage).where(M.IntakePage.ho_so_id == du_lieu[h])).scalar() for h in 'abcdef'}
    assert con == {'a': 0, 'b': 0, 'c': 1, 'd': 1, 'e': 1, 'f': 1}       # e chưa lên Drive, f mới chuyển hôm qua: giữ
    assert [kho.path_of(s).is_file() for h in 'abcdef' for s in du_lieu['sha'][h]] == [False, False, False, True, True, True, True]
    assert phien.get(M.IntakeDossier, du_lieu['a']).chuyen['don_anh']                                  # hồ sơ giữ, đánh dấu đã dọn ảnh
    assert [x.luot for x in phien.execute(select(M.IntakeHistory).where(M.IntakeHistory.luot.in_(('l1', 'l2', 'l3')))).scalars()] == ['l3']
    assert [x.doi_tuong_id for x in phien.execute(select(M.AuditLog).where(M.AuditLog.luc < BAY_GIO - timedelta(days=600))).scalars()] == ['3']
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'han_luu')).scalar_one()
    assert nk.nguoi_dung_id is None and nk.sau == {'anh_ho_so': 2, 'anh_trang': 3, 'tn_lich_su': 2, 'nhat_ky': 2,
                                                 'ma': ['tinh_t/xa_h: AB 1000000a', 'tinh_t/xa_h: AB 1000000b']}
    assert len(phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'don_anh')).all()) == 1          # một dòng mỗi địa bàn
    assert drive_cam.goi == []
    json.dumps(tom, ensure_ascii=False)                                                           # một dòng JSON in ra được
    # lượt sau: không còn gì quá hạn, không ghi thêm dòng han_luu
    assert HL.run_pass(app_thu)['nhat_ky'] == 0
    assert len(phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'han_luu')).all()) == 1


def test_bat_tep_giu_lai_khong_dem_vao_tep_xoa(app_thu, phien, du_lieu, kho, drive_cam, monkeypatch):
    """tep_xoa đếm tệp đã xóa thật: tệp xoa_tep_neu_bo giữ lại (có lại dòng `tep` — ảnh cùng nội dung vừa gửi lại) không tính."""
    goc, giu = TN.delete_file_if_removed, []

    def xoa(nha_may, kho_, sha):
        if not giu:
            giu.append(sha)
            return False
        return goc(nha_may, kho_, sha)
    monkeypatch.setattr(TN, 'delete_file_if_removed', xoa)
    _che_do(app_thu, 'bat')
    tom = HL.run_pass(app_thu)
    assert (tom['anh_tiep_nhan']['trang'], tom['anh_tiep_nhan']['tep_xoa']) == (3, 2) and kho.path_of(giu[0]).is_file()


@pytest.mark.parametrize('cau', ['DELETE FROM nhat_ky', "UPDATE nhat_ky SET hanh_dong = 'x'", 'TRUNCATE nhat_ky', 'DELETE FROM lich_su',
                                 'DELETE FROM nhat_ky WHERE luc < now() - interval \'1 day\''])
def test_trigger_van_chan_xoa_tuy_y_ca_khi_co_bat(phien, du_lieu, cau):
    """Cờ của hàm xóa bật tay vẫn không mở đường: dòng chưa quá 24 tháng, UPDATE, TRUNCATE, bảng lich_su đều bị chặn."""
    phien.execute(text("SELECT set_config('banin.don_nhat_ky', '', true), set_config('banin.han_luu_nhat_ky', 'on', true)"))
    phien.add(M.History(luc=BAY_GIO - timedelta(days=900), bang='ra_soat_dong', viec='sua', nguon='tay', luot='x'))
    phien.flush()
    with pytest.raises(DBAPIError) as e, phien.begin_nested():
        phien.execute(text(cau))
    assert 'chỉ thêm' in str(e.value)
    phien.execute(text("SELECT set_config('banin.han_luu_nhat_ky', '', true)"))


def test_khong_co_thi_dong_qua_han_cung_khong_xoa_duoc(phien, du_lieu):
    phien.execute(text("SELECT set_config('banin.don_nhat_ky', '', true)"))
    with pytest.raises(DBAPIError) as e, phien.begin_nested():
        phien.execute(text("DELETE FROM nhat_ky WHERE luc < now() - interval '24 months'"))
    assert 'chỉ thêm' in str(e.value)
    assert phien.execute(text('SELECT nhat_ky_xoa_qua_han(true)')).scalar() == 2
    assert phien.execute(text('SELECT nhat_ky_xoa_qua_han(false)')).scalar() == 2
    assert phien.execute(text("SELECT current_setting('banin.han_luu_nhat_ky', true)")).scalar() == ''        # hàm tự bỏ cờ


def test_bien_cau_hinh_kiem_luc_khoi_dong(monkeypatch):
    for ten in [k for k in __import__('os').environ if k.startswith('TRUNG_TAM_')]:
        monkeypatch.delenv(ten)
    monkeypatch.setattr(CH, 'read_env', lambda tep=None: {})
    monkeypatch.setenv('TRUNG_TAM_DB_URL', 'postgresql+psycopg://a:b@127.0.0.1:1/c')
    assert CH.read_table()[0]['retention'] == 'tat'
    for gt in ('tat', 'thu', 'bat'):
        monkeypatch.setenv('TRUNG_TAM_HAN_LUU', gt)
        gia_tri, _, loi, dang_ngo, _ = CH.read_table()
        assert gia_tri['retention'] == gt and not loi and not dang_ngo
    monkeypatch.setenv('TRUNG_TAM_HAN_LUU', 'on')
    gia_tri, _, loi, dang_ngo, _ = CH.read_table()
    assert not loi and [(b.name, vi_sao) for b, _, vi_sao in dang_ngo] == [
        ('TRUNG_TAM_HAN_LUU', 'phải là một trong `tat`, `thu`, `bat` — máy chủ vẫn chạy nhưng tự dọn theo hạn lưu không chạy (tính như `tat`)')]
    assert HL.mode(CH.Config(**gia_tri)) == 'tat'


def test_khong_co_drive_thi_khong_xoa_anh(app_thu, phien, du_lieu, kho, goc_may_chu):
    """Máy chủ không có Drive giữ bản gốc kho tệp: ảnh trên đĩa là bản duy nhất — luật ảnh không xóa gì, ghi lý do; luật khác vẫn chạy."""
    app_thu.state.file_store = FileStore(kho.root)                             # cùng thư mục, không Drive
    _che_do(app_thu, 'bat')
    tom = HL.run_pass(app_thu)
    assert tom['anh_tiep_nhan']['ho_so'] == 0 and 'không có Drive' in tom['anh_tiep_nhan']['bo_qua']
    assert all(kho.path_of(s).is_file() for ds in du_lieu['sha'].values() for s in ds)
    phien.expire_all()
    assert phien.execute(select(func.count()).select_from(M.IntakePage)).scalar() == 7
    assert (tom['tn_lich_su'], tom['nhat_ky']) == (2, 2)
