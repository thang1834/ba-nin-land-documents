"""Chạy song song (pytest-xdist, PC-5 29/11/2026): CSDL thử riêng mỗi tiến trình — http_that.csdl_cua_tien_trinh / tao_csdl_neu_chua_co;
ghim múi giờ CSDL thử (issue #1036) — http_that.ghim_mui_gio_csdl_thu."""

import pytest

import bo_qua

from . import http_that


class _KetNoi:
    """Kết nối giả: trả lời hai câu hỏi (CSDL đã có chưa, tài khoản có CREATEDB không), ghi lại câu CREATE DATABASE."""

    def __init__(self, da_co, co_quyen):
        self.da_co, self.co_quyen, self.tao = da_co, co_quyen, []

    def execute(self, cau, tham_so=None):
        s = str(cau)
        if s.startswith('CREATE DATABASE'):
            self.tao.append(s)
            return self
        self._tra = self.da_co if 'pg_database' in s else self.co_quyen
        return self

    def scalar(self):
        return self._tra


@pytest.mark.parametrize('da_co, co_quyen, so_lan_tao', [(True, False, 0), (True, True, 0), (False, True, 1)])
def test_tao_csdl_rieng_khi_chua_co(da_co, co_quyen, so_lan_tao):
    kn = _KetNoi(da_co, co_quyen)
    http_that.tao_csdl_neu_chua_co(kn, 'banin_thu_gw1', 'gw1')
    assert len(kn.tao) == so_lan_tao and all('"banin_thu_gw1"' in c for c in kn.tao)


def test_thieu_quyen_createdb_bo_qua_ro_ly_do():
    """Tài khoản không có CREATEDB (tao_csdl_dev.ps1 cũ): không thử tạo; lý do bỏ qua được bảng ca bỏ qua tính là thiếu CSDL thử."""
    kn = _KetNoi(False, False)
    with pytest.raises(http_that.ThieuQuyenTaoCsdl) as e:
        http_that.tao_csdl_neu_chua_co(kn, 'banin_thu_gw0', 'gw0')
    assert kn.tao == [] and 'ALTER ROLE' in str(e.value) and '"banin_thu_gw0"' in str(e.value)
    assert bo_qua.phan_loai(str(e.value)) == bo_qua.CSDL


def test_ghim_mui_gio_csdl_thu():
    """Issue #1036: ghim timezone ở mức database về Asia/Ho_Chi_Minh — đúng một câu ALTER DATABASE, tên CSDL trích dẫn an toàn."""
    cau = []

    class _Kn:
        def execute(self, c, tham_so=None):
            cau.append(str(c))

    http_that.ghim_mui_gio_csdl_thu(_Kn(), 'banin_thu_gw1')
    assert cau == ['ALTER DATABASE "banin_thu_gw1" SET timezone = \'Asia/Ho_Chi_Minh\'']
    assert http_that.MUI_GIO_THU == 'Asia/Ho_Chi_Minh'


def test_khong_song_song_giu_nguyen(monkeypatch):
    monkeypatch.delenv('PYTEST_XDIST_WORKER', raising=False)
    url = 'postgresql+psycopg://u:p@127.0.0.1:5432/banin_thu'
    assert http_that.csdl_cua_tien_trinh(url) == url
