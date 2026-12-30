"""Cấu hình VBDLIS theo địa bàn (GĐ C, Giai đoạn 1, 07/12/2026): cột `dia_ban.cau_hinh_vbdlis`, GET đọc + PUT sửa (chỉ quản trị
viên, có nhật ký). Tuyến Python trước, chưa có bản Rust — chạy được cả hai chế độ (trong tiến trình / HTTP thật)."""

import pytest

from trung_tam import mo_hinh as M
from trung_tam.vbdlis_cau_hinh import CAM_LY_TEMPLATE, NGHIA_PHUONG_TEMPLATE, VIET_YEN_TEMPLATE, VbdlisConfig

URL = '/api/v1/quan-tri-dia-ban'
URL_DB = '/api/v1/dia-ban'


@pytest.fixture
def qt(vao):
    return vao('qt@gmail.com', vai='admin')


def _tao_xa(kh, h, tinh='Thử Nghiệm', cap='Tỉnh', xa='Quế Thử', ma_xa='07519'):
    r = kh.post(f'{URL}/tinh', headers=h, json={'ten': tinh, 'cap': cap})
    assert r.status_code == 200, r.text
    ma_tinh = r.json()['ma']
    r = kh.post(f'{URL}/tao', headers=h, json={'tinh_ma': ma_tinh, 'phuong': xa, 'ma_xa': ma_xa})
    assert r.status_code == 200, r.text
    return r.json()['dia_ban']


def test_chi_quan_tri_vien_sua(may_khach, vao):
    nv = vao('nv@gmail.com')
    than = {'dia_ban': 'thu_nghiem/que_thu', 'cau_hinh': dict(CAM_LY_TEMPLATE)}
    assert may_khach.put(f'{URL}/vbdlis/cau-hinh', json=than).status_code == 401
    assert may_khach.put(f'{URL}/vbdlis/cau-hinh', headers=nv, json=than).status_code == 403


def test_doc_cau_hinh_quyen_xem(may_khach, qt, vao, phien):
    ma = _tao_xa(may_khach, qt)
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    duong = f'{URL_DB}/{db.id}/vbdlis/cau-hinh'
    assert may_khach.get(duong).status_code == 401
    nv = vao('nv@gmail.com')
    assert may_khach.get(duong, headers=nv).status_code == 403
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    r = may_khach.get(duong, headers=xem)
    assert r.status_code == 200 and r.json() == {'dia_ban_id': db.id, 'ma': ma, 'ma_xa': '07519', 'cau_hinh': {}}
    r = may_khach.get(duong, headers=qt)
    assert r.status_code == 200 and r.json()['cau_hinh'] == {}


def test_sua_cau_hinh_ghi_nhat_ky_va_tang_phien_ban(may_khach, qt, phien):
    ma = _tao_xa(may_khach, qt)
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    r = may_khach.put(f'{URL}/vbdlis/cau-hinh', headers=qt, json={'dia_ban': ma, 'cau_hinh': dict(CAM_LY_TEMPLATE)})
    assert r.status_code == 200, r.text
    assert r.json() == {'ok': True, 'dia_ban': ma, 'phien_ban_cau_hinh': 1}
    phien.expire_all()
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    assert db.cau_hinh_vbdlis == CAM_LY_TEMPLATE and db.phien_ban == 2
    nk = phien.query(M.AuditLog).filter_by(doi_tuong='dia_ban', hanh_dong='sua', dia_ban_id=db.id).one()
    assert nk.nguoi_dung_id is not None and nk.truoc == {'cau_hinh_vbdlis': {}} and nk.sau == {'cau_hinh_vbdlis': db.cau_hinh_vbdlis}
    # đọc lại qua tuyến GET thấy đúng cấu hình vừa lưu
    r = may_khach.get(f'{URL_DB}/{db.id}/vbdlis/cau-hinh', headers=qt)
    assert r.json()['cau_hinh'] == db.cau_hinh_vbdlis


def test_sua_cau_hinh_sai_khuon_422(may_khach, qt, phien):
    ma = _tao_xa(may_khach, qt)
    sua = lambda ch: may_khach.put(f'{URL}/vbdlis/cau-hinh', headers=qt, json={'dia_ban': ma, 'cau_hinh': ch})   # noqa: E731
    assert sua({**CAM_LY_TEMPLATE, 'so_bien_nhan': {'mau': 'KH2959.{ma_dvhc}.{to}.{thua}', 'che_do': 'ca_thua'}}).json()['truong'] == 'cau_hinh'
    assert sua({**CAM_LY_TEMPLATE, 'ma_dvhc': '7519'}).json()['truong'] == 'cau_hinh'          # mã ĐVHC phải 5 chữ số
    assert sua({**CAM_LY_TEMPLATE, 'ma_dvhc': '07777'}).json()['truong'] == 'cau_hinh'         # khác mã xã của địa bàn
    assert sua({**CAM_LY_TEMPLATE, 'ngay_kiem_lai': '2026-13-40'}).json()['truong'] == 'cau_hinh'
    assert sua({**CAM_LY_TEMPLATE, 'khoa_la': 1}).json()['truong'] == 'cau_hinh'               # khóa lạ bị chặn
    phien.expire_all()
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    assert db.cau_hinh_vbdlis == {} and db.phien_ban == 1      # sai thì không ghi gì


def test_doi_cau_hinh_doc_duoc_gia_tri_moi(may_khach, qt, phien):
    """Tiêu chí xong Giai đoạn 1: đổi cấu hình trên web → bên đọc (exporter Giai đoạn 2) thấy giá trị mới mà không sửa code —
    đường đọc là cột CSDL, không phải mặc định hard-code."""
    ma = _tao_xa(may_khach, qt)
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    moi = {**CAM_LY_TEMPLATE, 'thoi_han': {'dat_nn': 'năm 2080', 'dat_o': 'Lâu dài'}}
    r = may_khach.put(f'{URL}/vbdlis/cau-hinh', headers=qt, json={'dia_ban': ma, 'cau_hinh': moi})
    assert r.status_code == 200 and r.json()['phien_ban_cau_hinh'] == 1
    r = may_khach.get(f'{URL_DB}/{db.id}/vbdlis/cau-hinh', headers=qt)
    assert r.json()['cau_hinh']['thoi_han'] == {'dat_nn': 'năm 2080', 'dat_o': 'Lâu dài'}
    phien.expire_all()
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    assert db.cau_hinh_vbdlis['thoi_han']['dat_nn'] == 'năm 2080'


def test_mau_cam_ly_viet_yen_dung_khuon():
    assert VbdlisConfig.model_validate(CAM_LY_TEMPLATE).ma_dvhc == '07519'
    assert VbdlisConfig.model_validate(VIET_YEN_TEMPLATE).ma_dvhc == '07777'
    assert VbdlisConfig.model_validate(NGHIA_PHUONG_TEMPLATE).ma_dvhc is None      # chưa xác minh: để trống, không bịa


def test_dia_ban_khong_co_404(may_khach, qt):
    assert may_khach.get(f'{URL_DB}/999999/vbdlis/cau-hinh', headers=qt).status_code == 404
    assert may_khach.put(f'{URL}/vbdlis/cau-hinh', headers=qt,
                          json={'dia_ban': 'x/khong_co', 'cau_hinh': dict(CAM_LY_TEMPLATE)}).status_code == 404
