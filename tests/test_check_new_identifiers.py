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
    # Viết tắt miền đất đai giữ nguyên theo quy ước #1045 (gcn_number,
    # vbdlis_batch_id): checker strict không báo oan, token Việt đi kèm vẫn báo.
    for ten in ("gcn_number", "read_cccd", "dkdd_form", "vbdlis_batch_id",
                "GCN_RED", "is_cccd", "find_gcn"):
        assert check.flag_reason(ten) is None, ten
    assert check.flag_reason("danh_sach_gcn") is not None
    assert check.flag_reason("cccd_cua_nguoi") is not None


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
    # Tên khóa JSON đã ghim (cac_thua của FormData) qua bằng --allow tường minh.
    nguon = "def receive_form(cac_thua):\n    return cac_thua\n"
    assert check.check_source(nguon) != []
    assert check.check_source(nguon, allow=frozenset({"cac_thua"})) == []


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


def test_rust_vue_chi_bao_ten_moi_so_voi_ban_cu(tmp_path, capsys):
    cu = "fn xuat_thua() {}\n"
    moi = cu + "fn nhap_ho_so() {}\n"
    ten = {t for t, _ in check.check_new_identifiers(cu, moi, suffix=".rs")}
    assert ten == {"nhap_ho_so"}
    # Tệp thiếu / đuôi lạ / lỗi cú pháp Python: mã thoát 2 + câu rõ, không traceback,
    # và tệp tốt trong cùng lượt vẫn được kiểm + báo (#1045).
    good = tmp_path / "good.py"
    good.write_text("def xuat_danh_sach():\n    pass\n", encoding="utf-8")
    broken = tmp_path / "broken.py"
    broken.write_text("def broken(:\n", encoding="utf-8")
    notes = tmp_path / "notes.md"
    notes.write_text("# ghi chú\n", encoding="utf-8")
    missing = tmp_path / "missing.py"
    assert check.main([str(missing), str(notes), str(broken), str(good)]) == 2
    captured = capsys.readouterr()
    assert "xuat_danh_sach" in captured.out
    assert "cannot read file" in captured.err
    assert "unsupported file type" in captured.err
    assert "syntax error" in captured.err
    assert check.main([str(good)]) == 0          # advisory: có báo vẫn 0 khi không --strict
    assert check.main(["--strict", str(good)]) == 1
