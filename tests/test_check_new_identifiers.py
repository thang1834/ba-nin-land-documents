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
