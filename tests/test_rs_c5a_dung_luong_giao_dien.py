"""Rà soát C5a (T3-106 phần giao diện = T7-203 của hunter T7b): kho ≥ 95 % → khung 'Sẵn sàng?' của trang Chạy bước có dòng ❌ về dung
lượng kho (quyết định người dùng 29/10: chặn thật — bộ chạy không đẩy, Sẵn sàng? đỏ). Drive giả + Sheets giả, AppTest."""

import pytest

from conftest import ROOT
from kho import dung_luong
from test_giao_dien_kho import KHO, kg  # noqa: F401 — fixture kg
from core import commands, kho_ui  # noqa: E402 — test_giao_dien_kho đã thêm ui/ vào sys.path

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest


def test_t7_202_kho_96_phan_tram_san_sang_khong_bao_va_nut_chay_van_mo(kg):
    """T3-106 / T7-203 (bản hunter): kho 96 % (bản ghi máy quản trị còn mới) → thanh bên báo đỏ; ĐÚNG mong đợi: khung 'Sẵn sàng?' của
    trang Chạy bước Excel có dòng ❌ về dung lượng kho (hoặc nút ▶ Chạy tắt)."""
    kho_ui.tai_len_excel([('TDP A.xlsx', b'x')])
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=96, trong_drive=96, thung_rac=0))
    kho_ui.lam_moi()
    assert dung_luong.danh_gia_kho(kho_ui.tom_tat()['kho'])[0] == dung_luong.ERR          # thanh bên: 'Kho gần đầy (96%) …'
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    san_sang = [m.value for m in at.markdown if m.value.startswith(('✅', '❌'))]
    chay = [x for x in at.button if x.label == '▶ Chạy']
    assert chay and san_sang
    assert any(v.startswith('❌') and 'Kho' in v and '%' in v for v in san_sang) or chay[0].disabled, (
        f'kho 96 %: Sẵn sàng? = {san_sang}; ▶ Chạy disabled = {chay[0].disabled}')


def test_t3_106_san_sang_khong_them_dong_khi_kho_con_cho(kg):
    """T3-106: kho dưới 95 % (hoặc chưa có bản ghi) → 'Sẵn sàng?' không thêm dòng dung lượng; bản ghi cũ (việc nền dừng) cũng không
    chặn — thanh bên đã báo."""
    kho_ui.lam_moi()
    assert not any('Kho gần đầy' in m for _, m in commands.readiness(1))
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=85, trong_drive=85, thung_rac=0))
    kho_ui.lam_moi()
    assert not any(not ok and 'Kho' in m and '%' in m for ok, m in commands.readiness(1))
