"""Test scripts/kt1_so.py (#1073 KT-1): đếm lệch từ nhật ký cửa + kế hoạch lượt so có kiểm soát.

Mẫu nhật ký lấy đúng định dạng thật của banin-may-chu (journalctl -o short-iso,
15/12/2026): cửa chỉ ghi LỆCH / nhường Python / yêu cầu chậm / công tắc.
"""

import importlib.util
import os
import sys

import pytest

_GOC = os.path.join(os.path.dirname(__file__), "..")
_spec = importlib.util.spec_from_file_location("kt1_so", os.path.join(_GOC, "scripts", "kt1_so.py"))
kt1 = importlib.util.module_from_spec(_spec)
sys.modules["kt1_so"] = kt1
_spec.loader.exec_module(kt1)

NHAT_KY_MAU = [
    "2026-12-12T13:56:37+00:00 may-chu-thu banin-may-chu[73786]: cửa: công tắc: 3 tuyến Rust, 97 chạy kèm để so, 189 về Python · mã c15e99b106bf7414",
    "2026-12-14T03:22:12+00:00 may-chu-thu banin-may-chu[138207]: cửa: LỆCH GET /api/v1/dia-ban/{id}/ban-do/to: $.xu_dong chỉ có ở một bên · mã 07b0e6e1d0f75110",
    "2026-12-15T13:58:27+00:00 may-chu-thu banin-may-chu[203411]: cửa: LỆCH GET /api/v1/suc-khoe: mã 502 / 200 · mã bef37bd0715d8cb3",
    "2026-12-15T07:18:01+00:00 may-chu-thu banin-may-chu[152508]: cửa: GET /api/v1/dia-ban nhường Python: tới lượt đổi chuỗi phiên web (Python đổi, gắn header chuỗi mới) · mã 72a78386c5ff8b87",
    "2026-12-12T01:58:28+00:00 may-chu-thu banin-may-chu[43898]: cửa: yêu cầu chậm 80272 ms · POST /api/v1/tiep-nhan/472/trang → 502 · mã db610dba60e82743",
    "2026-12-15T14:00:42+00:00 may-chu-thu banin-may-chu[203411]: cửa: yêu cầu chậm 610 ms · GET /api/v1/dia-ban/9/don → 200 · mã 0d700edc4a36e748",
    "",
]


def test_dem_lech_nhuong_5xx_theo_tuyen():
    kq = kt1.dem_nhat_ky(NHAT_KY_MAU)
    assert kq.theo_tuyen["GET /api/v1/suc-khoe"].lech == 1
    assert kq.theo_tuyen["GET /api/v1/dia-ban/{id}/ban-do/to"].lech == 1
    assert kq.theo_tuyen["GET /api/v1/dia-ban"].nhuong == 1
    assert kq.theo_tuyen["POST /api/v1/tiep-nhan/472/trang"].loi_5xx_ghi_log == 1
    # Yêu cầu chậm 200 không thành thống kê lệch/5xx.
    assert "GET /api/v1/dia-ban/9/don" not in kq.theo_tuyen
    assert "3 tuyến Rust, 97 chạy kèm để so" in kq.cong_tac_cuoi


def test_ket_luan_khong_dat_khi_con_lech():
    tk = kt1.ThongKeTuyen(lech=8)
    assert kt1.ket_luan_kt1(tk, 100).startswith("KHÔNG ĐẠT")


def test_ket_luan_chua_du_bang_chung_khi_khong_co_bo_dem():
    # 0 lệch trong nhật ký KHÔNG đủ kết luận đạt: cửa không đếm lượt so khớp.
    assert kt1.ket_luan_kt1(kt1.ThongKeTuyen(), None).startswith("CHƯA ĐỦ BẰNG CHỨNG")
    assert kt1.ket_luan_kt1(kt1.ThongKeTuyen(), 19).startswith("CHƯA ĐỦ —")
    assert kt1.ket_luan_kt1(kt1.ThongKeTuyen(), 20).startswith("ĐẠT phần lượt so")


def test_ke_hoach_chi_get_cho_phep_va_gioi_han_so_lan():
    ke_hoach = kt1.ke_hoach_tao_luot("https://banin.id.vn", 9, 5)
    assert ke_hoach.count("https://banin.id.vn/api/v1/suc-khoe") == 5
    assert ke_hoach.count("https://banin.id.vn/api/v1/dia-ban/9/vbdlis/cau-hinh") == 5
    with pytest.raises(ValueError):
        kt1.ke_hoach_tao_luot("https://banin.id.vn", 9, kt1.SO_LAN_TOI_DA + 1)
    with pytest.raises(ValueError):
        kt1.ke_hoach_tao_luot("http://banin.id.vn", 9, 5)


def test_chay_dung_ngay_khi_khac_200_va_gan_nhan():
    da_goi = []

    def mo_gia(yeu_cau):
        da_goi.append((yeu_cau.full_url, yeu_cau.get_method(), yeu_cau.get_header("X-banin-kt1")))
        return 200 if len(da_goi) < 2 else 503

    ket_qua = kt1.chay_tao_luot(["https://x/api/v1/suc-khoe"] * 5, None, mo_url=mo_gia, ngu=lambda _: None)
    assert len(ket_qua) == 2
    assert all(phuong_thuc == "GET" and nhan == "so-co-kiem-soat" for _, phuong_thuc, nhan in da_goi)


def test_main_dry_run_khong_can_chot_va_chay_that_bi_chan(monkeypatch, capsys):
    monkeypatch.delenv("BANIN_KT1_CHOT", raising=False)
    assert kt1.main(["--tao-luot", "--goc", "https://banin.id.vn", "--dia-ban", "9"]) == 0
    assert "Dry-run" in capsys.readouterr().out
    # Chưa có chốt của Walter thì --chay bị từ chối trước khi gọi mạng.
    assert kt1.main(["--tao-luot", "--chay", "--goc", "https://banin.id.vn"]) == 2


def test_doc_so_do_csv():
    assert kt1.doc_so_do_csv("tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,980,1\n") == {
        "GET /api/v1/suc-khoe": 980
    }


def test_doc_kt1_csv_suc_khoe_bo_hang_that_health_check():
    csv_kt1 = (
        "tuyen,ngay,nguon,so_khop,so_lech,so_5xx\n"
        "GET /api/v1/suc-khoe,2026-12-16,that,17280,0,0\n"  # health-check Caddy: không tính
        "GET /api/v1/suc-khoe,2026-12-16,kiem_soat,7,0,0\n"
        "GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh,2026-12-16,that,3,0,0\n"
        "GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh,2026-12-16,kiem_soat,7,0,0\n"
    )
    theo = kt1.doc_kt1_csv(csv_kt1)
    assert theo["GET /api/v1/suc-khoe"] == {"2026-12-16": (7, 0, 0)}
    assert theo["GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh"] == {"2026-12-16": (10, 0, 0)}


def test_gate_csv_chuoi_sach_reset_sau_ngay_lech():
    # Lệch ngày 14 làm lại chuỗi: chỉ 15+16+17 sạch, đủ 20 lượt / 3 ngày.
    theo_ngay = {
        "2026-12-13": (50, 0, 0),
        "2026-12-14": (9, 1, 0),
        "2026-12-15": (7, 0, 0),
        "2026-12-16": (7, 0, 0),
        "2026-12-17": (6, 0, 0),
    }
    assert kt1.ket_luan_kt1_csv(theo_ngay).startswith("ĐẠT gate đếm — 20 lượt khớp / 3 ngày sạch")
    # 5xx cũng reset chuỗi như lệch.
    theo_ngay["2026-12-16"] = (7, 0, 1)
    assert kt1.ket_luan_kt1_csv(theo_ngay).startswith("CHƯA ĐỦ — chuỗi sạch hiện tại 6/20")


def test_gate_csv_du_luot_nhung_thieu_ngay_chua_dat():
    theo_ngay = {"2026-12-16": (25, 0, 0), "2026-12-17": (25, 0, 0)}
    assert kt1.ket_luan_kt1_csv(theo_ngay).startswith("CHƯA ĐỦ — chuỗi sạch hiện tại 50/20 lượt khớp, 2/3 ngày")


def test_tran_10_la_tong_moi_lan_chay_khong_phai_moi_tuyen():
    # 2 tuyến x 6 = 12 yêu cầu: vượt trần 10/lần chạy đã hứa trong docstring.
    with pytest.raises(ValueError):
        kt1.ke_hoach_tao_luot("https://banin.id.vn", 9, 6)
    assert len(kt1.ke_hoach_tao_luot("https://banin.id.vn", 9, 5)) == 10
    assert len(kt1.ke_hoach_tao_luot("https://banin.id.vn", None, 10)) == 10


def test_chay_that_http_error_va_mat_mang_deu_dung():
    import urllib.error

    def mo_503(yeu_cau):
        raise urllib.error.HTTPError(yeu_cau.full_url, 503, "busy", None, None)

    assert kt1.chay_tao_luot(["https://x/api/v1/suc-khoe"] * 3, None, mo_url=mo_503, ngu=lambda _: None) == [
        ("https://x/api/v1/suc-khoe", 503)
    ]

    def mo_mat_mang(yeu_cau):
        raise urllib.error.URLError("khong toi duoc")

    assert kt1.chay_tao_luot(["https://x/api/v1/suc-khoe"] * 3, None, mo_url=mo_mat_mang, ngu=lambda _: None) == [
        ("https://x/api/v1/suc-khoe", 0)
    ]


def test_csv_hong_bi_tu_choi_thay_vi_ket_luan_sai():
    dau = "tuyen,ngay,nguon,so_khop,so_lech,so_5xx\n"
    with pytest.raises(ValueError):
        kt1.doc_kt1_csv(dau + "GET /api/v1/suc-khoe,17/12/2026,kiem_soat,7,0,0\n")
    with pytest.raises(ValueError):
        kt1.doc_kt1_csv(dau + "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,7,-1,0\n")
    with pytest.raises(ValueError):
        kt1.doc_kt1_csv(dau + "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,bay,0,0\n")


def test_bao_cao_kt1_csv_khong_con_ket_luan_mau_thuan_va_liet_ke_tuyen_thieu():
    kq = kt1.dem_nhat_ky(NHAT_KY_MAU)
    theo = kt1.doc_kt1_csv(
        "tuyen,ngay,nguon,so_khop,so_lech,so_5xx\n"
        "GET /api/v1/suc-khoe,2026-12-15,kiem_soat,7,0,0\n"
        "GET /api/v1/suc-khoe,2026-12-16,kiem_soat,7,0,0\n"
        "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,6,0,0\n"
    )
    bao_cao = kt1.in_bao_cao(kq, kt1=theo)
    # Bảng nhật ký dùng kết luận CSV cho suc-khoe, không còn "chưa có kt1-csv" mâu thuẫn với dòng ĐẠT ở trên.
    dong_suc_khoe = [d for d in bao_cao.splitlines() if d.startswith("GET /api/v1/suc-khoe")][0]
    assert "ĐẠT gate đếm" in dong_suc_khoe
    # Tuyến ứng viên chưa có hàng đếm vẫn hiện rõ 0/20 thay vì biến mất khỏi báo cáo.
    assert "GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh: CHƯA ĐỦ — chưa có hàng nào" in bao_cao
