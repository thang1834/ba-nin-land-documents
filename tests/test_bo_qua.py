"""Bảng ca bỏ qua cuối lượt pytest (tests/bo_qua.py, PC-4): phân loại lý do, đếm, trần BANIN_TRAN_BO_QUA."""

from types import SimpleNamespace

import pytest

import bo_qua as B


def _bao(ly_do, n=1):
    return [SimpleNamespace(longrepr=('t.py', 1, f'Skipped: {ly_do}'))] * n


@pytest.mark.parametrize('ly_do,loai', [
    ('chưa có CSDL thử TRUNG_TAM_DB_THU (chạy trung_tam/tao_csdl_dev.ps1 một lần)', B.CSDL),
    ('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)', B.NHI_PHAN),
    ('chưa dựng module banin_loi (cargo build --release -p banin_loi_py trong rust/)', B.NHI_PHAN),
    ('chưa có nhị phân banin-tho (BANIN_THO_RUST=<đường dẫn>, cargo build -p tho --release)', B.NHI_PHAN),
    ('chưa có banin-may-chu (BANIN_MAY_CHU_RUST=<đường dẫn>, cargo build -p may_chu --release)', B.NHI_PHAN),
    ('chưa có lệnh giả x/examples/lenh_gia.exe (cargo build -p van_hanh --release --examples)', B.NHI_PHAN),
    ('cần Windows + nhị phân (BANIN_THO_RUST=<banin-tho.exe>, cạnh nó banin-tho-nen.exe + banin-cai.exe)', B.NHI_PHAN),
    ('chưa có nhị phân Rust: đặt BANIN_LENH_RUST_TEP (và BANIN_SO_BUOC=1,2,… nếu mới xong vài bước)', B.NHI_PHAN),
    ('máy này không tạo được liên kết tượng trưng (Windows cần Developer Mode)', B.KHAC),
    ('chi_python: không gọi máy chủ: thử hàm, lệnh, script, ràng buộc CSDL', B.KHAC),
    ('ca dài: đặt SO_BUOC_DAI=1 (Python so Python mọi ca, có LibreOffice thật)', B.KHAC),
    ('máy không có LibreOffice', B.KHAC),
])
def test_phan_loai(ly_do, loai):
    assert B.phan_loai(ly_do) == loai


def test_dem_va_tran():
    bao = _bao('chưa có CSDL thử TRUNG_TAM_DB_THU', 3) + _bao('chưa dựng banin-may-chu') + _bao('máy không có LibreOffice', 2)
    dem, thieu, vuot = B.tong_hop(bao, None)
    assert thieu == 4 and not vuot and dem[B.KHAC, 'máy không có LibreOffice'] == 2
    assert B.tong_hop(bao, 4)[2] is False and B.tong_hop(bao, 3)[2] is True and B.tong_hop(bao, 0)[2] is True
    assert B.tong_hop(_bao('máy không có LibreOffice', 5), 0)[1:] == (0, False)      # ca bỏ qua có chủ đích không tính


def test_dong_bang():
    bao = _bao('chưa có CSDL thử TRUNG_TAM_DB_THU', 3) + _bao('máy không có LibreOffice')
    dem, thieu, vuot = B.tong_hop(bao, 0)
    dong = B.dong_bang(dem, thieu, 0, vuot)
    assert dong[0].split()[:4] == ['3', 'thiếu', 'CSDL', 'thử'] and 'LibreOffice' in dong[1]
    assert 'ĐỎ' in dong[-1] and 'thiếu CSDL thử 3' in dong[-1]
    assert 'chỉ cảnh báo' in B.dong_bang(*B.tong_hop(bao, None)[:2], None, False)[-1]
    assert B.dong_bang(*B.tong_hop([], 0)[:2], 0, False) == []


def test_ly_do_gon_mot_dong():
    r = B.ly_do(SimpleNamespace(longrepr=('t.py', 1, 'Skipped: máy này không cho đăng ký tác vụ:\n' + 'x ' * 200)))
    assert '\n' not in r and len(r) <= 160 and r.startswith('máy này')


def test_tran_doc_bien(monkeypatch):
    monkeypatch.delenv(B.BIEN_TRAN, raising=False)
    assert B.tran() is None
    monkeypatch.setenv(B.BIEN_TRAN, '')
    assert B.tran() is None
    monkeypatch.setenv(B.BIEN_TRAN, '0')
    assert B.tran() == 0
