"""Checker tên mới tiếng Anh (issue #1045 giai đoạn 1): chỉ báo, không đổi tên hàng loạt."""
import importlib.util
from pathlib import Path

_DUONG = Path(__file__).resolve().parents[1] / "scripts" / "check_new_identifiers.py"
_spec = importlib.util.spec_from_file_location("check_new_identifiers", _DUONG)
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


def test_ten_tieng_anh_khong_bi_bao():
    nguon = (
        "def export_parcel_list(owner_name, sheet_number):\n"
        "    total_area = 0\n"
        "    return total_area\n"
    )
    assert check.check_source(nguon) == []


def test_token_tieng_viet_bi_bao():
    nguon = "def xuat_danh_sach_thua(ten_chu):\n    return ten_chu\n"
    ten_bi_bao = {ten for ten, _ in check.check_source(nguon)}
    assert "xuat_danh_sach_thua" in ten_bi_bao


def test_cum_tu_va_ten_co_dau_bi_bao():
    assert check.flag_reason("ban_do") is not None
    assert check.flag_reason("ho_so") is not None
    assert check.flag_reason("BanDo") is not None
    assert check.flag_reason("thửa_đất") is not None
    # Từ ngắn trùng tiếng Anh đứng một mình thì không báo.
    assert check.flag_reason("ban") is None
    assert check.flag_reason("do_export") is None


def test_chuoi_hien_thi_tieng_viet_khong_bi_bao():
    nguon = 'label = "Danh sách thửa đất"\nmessage = "Không biết chủ"\n'
    assert check.check_source(nguon) == []


def test_chi_bao_ten_moi_so_voi_ban_cu():
    cu = "def xuat_thua():\n    pass\n"
    moi = "def xuat_thua():\n    pass\n\ndef export_parcels():\n    pass\n"
    assert check.check_new_identifiers(cu, moi) == []
    moi_them_ten_viet = moi + "\ndef nhap_ho_so():\n    pass\n"
    ten_bi_bao = {ten for ten, _ in check.check_new_identifiers(cu, moi_them_ten_viet)}
    assert ten_bi_bao == {"nhap_ho_so"}


def test_allow_bo_qua_ten_da_ghim():
    nguon = "def tai_csv_vbdlis(dot_id):\n    return dot_id\n"
    assert check.check_source(nguon) != []
    assert check.check_source(nguon, allow=frozenset({"tai_csv_vbdlis"})) == []


def test_rust_ten_viet_bi_bao_chuoi_va_comment_khong():
    nguon = (
        "// xuat danh sach thua\n"
        "pub fn xuat_danh_sach_thua() { let label = \"Danh sách thửa\"; }\n"
        "pub struct ParcelRow { pub area: f64 }\n"
        "fn export_parcels<'a>(owner: &'a str) -> &'a str { owner }\n"
    )
    ten_bi_bao = {ten for ten, _ in check.check_source(nguon, suffix=".rs")}
    assert ten_bi_bao == {"xuat_danh_sach_thua"}


def test_vue_ts_ten_viet_bi_bao_template_va_chuoi_khong():
    nguon = (
        "<script setup lang=\"ts\">\n"
        "const danhSachThua = ref([])\n"
        "const label = 'Danh sách thửa'\n"
        "function exportParcels() { return danhSachThua }\n"
        "</script>\n<template><div>Danh sách thửa đất</div></template>\n"
    )
    ten_bi_bao = {ten for ten, _ in check.check_source(nguon, suffix=".vue")}
    assert ten_bi_bao == {"danhSachThua"}
    ts = "export interface HoSo { id: string }\nexport const totalArea = 0\n"
    assert {t for t, _ in check.check_source(ts, suffix=".ts")} == {"HoSo"}


def test_rust_vue_chi_bao_ten_moi_so_voi_ban_cu():
    cu = "fn xuat_thua() {}\n"
    moi = cu + "fn nhap_ho_so() {}\n"
    ten = {t for t, _ in check.check_new_identifiers(cu, moi, suffix=".rs")}
    assert ten == {"nhap_ho_so"}
