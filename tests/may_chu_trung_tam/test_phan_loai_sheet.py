"""Nút Mở danh sách phân loại của trang Chạy bước Excel (bản web): Google Sheet cố định cho mỗi (địa bàn, phiên) mang bản
PHAN_LOAI_DAT.xlsx đang có trong cây tệp (trung_tam/phan_loai_sheet.py + POST /dia-ban/{id}/buoc-1/google-sheet). Drive giả trong bộ
nhớ (test_bao_cao_drive.GiaDrive). Dữ liệu giả, không PII."""

import pytest

from tests.may_chu_trung_tam.test_bao_cao_drive import CHU, GiaDrive
from trung_tam import bao_cao_drive as BCD
from trung_tam import mo_hinh as M
from trung_tam import phan_loai_sheet as PLS
from trung_tam import tep_dia_ban as TDB

from .test_buoc_2 import _dua_nguon, _thua, kho  # noqa: F401 — fixture dùng chung


@pytest.fixture
def db(phien):
    d = M.DiaBan(ma='tinh_t/xa_s', ten_tinh='Tỉnh T', ten_xa='Xã S', ma_xa='04323')
    phien.add(d)
    phien.commit()
    return d


@pytest.fixture
def drive(app_thu):
    PLS.quen()
    gia = GiaDrive()
    app_thu.state.drive_kho = lambda: gia
    yield gia
    PLS.quen()


def _mo(kh, h, db_id, dot):
    return kh.post(f'/api/v1/dia-ban/{db_id}/buoc-1/google-sheet', headers=h, json={'dot': dot})


def test_mo_danh_sach_phan_loai_tren_google_sheet(may_khach, vao, db, kho, drive, phien, tmp_path):
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    _dua_nguon(phien, kho, db, tmp_path, 'phien_a', {'Đất ở - Có chủ': [_thua('12_34', 'Chủ Giả')]})
    sha = TDB.mot(phien, db.id, PLS.duong('phien_a'))[1]
    r = _mo(may_khach, xem, db.id, ' phien_a ')
    assert r.status_code == 200, r.text
    (id_s, f), = drive.sheet()
    assert r.json() == {'url': BCD.url(id_s)}
    assert f['name'] == 'Danh sách phân loại — Xã S — phien_a' and f['properties'][PLS.khoa('phien_a')] == str(db.id)
    assert f['du_lieu'] == kho.mo(sha).read_bytes() and f['properties'][BCD.KHOA_SHA] == sha
    assert [p['emailAddress'] for p in f['quyen']] == [CHU, 'xem@gmail.com'] and drive.thu == []
    # bấm lại khi file không đổi: không tải lại
    n = drive.so_tai_len
    assert _mo(may_khach, xem, db.id, 'phien_a').status_code == 200 and drive.so_tai_len == n
    # chạy lại Bước 1 (file mới): thay nội dung CHÍNH Sheet đó, kể cả sau khi máy chủ khởi động lại
    _dua_nguon(phien, kho, db, tmp_path, 'phien_a', {'NN - Có chủ': [_thua('7_8', 'Chủ Giả Hai')]})
    PLS.quen()
    assert _mo(may_khach, xem, db.id, 'phien_a').json() == {'url': BCD.url(id_s)} and drive.so_tai_len == n + 1
    # phiên khác (mã có dấu) → Sheet riêng
    _dua_nguon(phien, kho, db, tmp_path, 'tâm_kiều', {})
    r = _mo(may_khach, xem, db.id, 'tâm_kiều')
    assert r.status_code == 200 and len(drive.sheet()) == 2 and r.json()['url'] != BCD.url(id_s)


def test_loi_chua_co_phan_loai_chua_noi_drive_va_quyen(may_khach, vao, db, kho, phien, tmp_path, app_thu):
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    _dua_nguon(phien, kho, db, tmp_path, 'phien_a', {})
    r = _mo(may_khach, xem, db.id, 'phien_a')
    assert r.status_code == 503 and r.json()['ma'] == 'chua_co_drive'
    gia = GiaDrive()
    app_thu.state.drive_kho = lambda: gia
    PLS.quen()
    r = _mo(may_khach, xem, db.id, 'phien_khac')
    assert r.status_code == 404 and r.json()['ma'] == 'chua_co_phan_loai' and 'phien_khac' in r.json()['loi']
    assert _mo(may_khach, vao('nguoi_ngoai@gmail.com'), db.id, 'phien_a').status_code == 403
    gia.hong = True
    r = _mo(may_khach, xem, db.id, 'phien_a')
    assert r.status_code == 502 and 'Google Drive' in r.json()['loi']
    PLS.quen()
