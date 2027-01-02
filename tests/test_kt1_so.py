"""Test scripts/kt1_so.py (#1073 KT-1): đếm lệch từ nhật ký cửa + kế hoạch lượt so có kiểm soát.

Mẫu nhật ký lấy đúng định dạng thật của banin-may-chu (journalctl -o short-iso,
15/12/2026): cửa chỉ ghi LỆCH / nhường Python / yêu cầu chậm / công tắc.
"""

import importlib.util
import os
import sys
from datetime import date

import pytest

_ROOT = os.path.join(os.path.dirname(__file__), "..")
_spec = importlib.util.spec_from_file_location("kt1_so", os.path.join(_ROOT, "scripts", "kt1_so.py"))
kt1 = importlib.util.module_from_spec(_spec)
sys.modules["kt1_so"] = kt1
_spec.loader.exec_module(kt1)

SAMPLE_LOG = [
    "2026-12-12T13:56:37+00:00 may-chu-thu banin-may-chu[73786]: cửa: công tắc: 3 tuyến Rust, 97 chạy kèm để so, 189 về Python · mã c15e99b106bf7414",
    "2026-12-14T03:22:12+00:00 may-chu-thu banin-may-chu[138207]: cửa: LỆCH GET /api/v1/dia-ban/{id}/ban-do/to: $.xu_dong chỉ có ở một bên · mã 07b0e6e1d0f75110",
    "2026-12-15T13:58:27+00:00 may-chu-thu banin-may-chu[203411]: cửa: LỆCH GET /api/v1/suc-khoe: mã 502 / 200 · mã bef37bd0715d8cb3",
    "2026-12-15T07:18:01+00:00 may-chu-thu banin-may-chu[152508]: cửa: GET /api/v1/dia-ban nhường Python: tới lượt đổi chuỗi phiên web (Python đổi, gắn header chuỗi mới) · mã 72a78386c5ff8b87",
    "2026-12-12T01:58:28+00:00 may-chu-thu banin-may-chu[43898]: cửa: yêu cầu chậm 80272 ms · POST /api/v1/tiep-nhan/472/trang → 502 · mã db610dba60e82743",
    "2026-12-15T14:00:42+00:00 may-chu-thu banin-may-chu[203411]: cửa: yêu cầu chậm 610 ms · GET /api/v1/dia-ban/9/don → 200 · mã 0d700edc4a36e748",
    "",
]


def test_counts_mismatches_yields_5xx_by_route():
    counts = kt1.count_log(SAMPLE_LOG)
    assert counts.by_route["GET /api/v1/suc-khoe"].mismatches == 1
    assert counts.by_route["GET /api/v1/dia-ban/{id}/ban-do/to"].mismatches == 1
    assert counts.by_route["GET /api/v1/dia-ban"].yields == 1
    assert counts.by_route["POST /api/v1/tiep-nhan/472/trang"].logged_5xx == 1
    # Yêu cầu chậm 200 không thành thống kê lệch/5xx.
    assert "GET /api/v1/dia-ban/9/don" not in counts.by_route
    assert "3 tuyến Rust, 97 chạy kèm để so" in counts.last_switch


def test_verdict_fails_while_mismatches_remain():
    stats = kt1.RouteStats(mismatches=8)
    assert kt1.kt1_verdict(stats, 100).startswith("KHÔNG ĐẠT")


def test_verdict_insufficient_evidence_without_counter():
    # 0 lệch trong nhật ký KHÔNG đủ kết luận đạt: cửa không đếm lượt so khớp.
    assert kt1.kt1_verdict(kt1.RouteStats(), None).startswith("CHƯA ĐỦ BẰNG CHỨNG")
    assert kt1.kt1_verdict(kt1.RouteStats(), 19).startswith("CHƯA ĐỦ —")
    assert kt1.kt1_verdict(kt1.RouteStats(), 20).startswith("ĐẠT phần lượt so")


def test_plan_only_allowed_gets_and_run_limit():
    # Bốn tuyến KT-1 còn giữ `so` (#1073) + cau-hinh VBDLIS: 5 tuyến x 2 lần vừa trần 10/lần chạy.
    plan = kt1.plan_controlled_runs("https://banin.id.vn", 9, 2)
    assert plan.count("https://banin.id.vn/api/v1/suc-khoe") == 2
    assert plan.count("https://banin.id.vn/api/v1/quan-tri/so-do") == 2
    assert plan.count("https://banin.id.vn/api/v1/quan-tri/truy-van-cham?gioi_han=3") == 2
    # su-kien chỉ gọi dạng mot_lan đóng ngay (con trỏ xa: thân rỗng ổn định), không mở luồng thật.
    assert plan.count("https://banin.id.vn/api/v1/su-kien?tu=999999999&mot_lan=1") == 2
    assert plan.count("https://banin.id.vn/api/v1/dia-ban/9/vbdlis/cau-hinh") == 2
    assert len(plan) == 10
    with pytest.raises(ValueError):
        kt1.plan_controlled_runs("https://banin.id.vn", 9, kt1.MAX_REQUESTS_PER_RUN + 1)
    with pytest.raises(ValueError):
        kt1.plan_controlled_runs("http://banin.id.vn", 9, 2)


def test_run_stops_on_non_200_and_labels_requests():
    calls = []

    def fake_opener(request):
        calls.append((request.full_url, request.get_method(), request.get_header("X-banin-kt1")))
        return 200 if len(calls) < 2 else 503

    results = kt1.run_controlled(["https://x/api/v1/suc-khoe"] * 5, None, opener=fake_opener, sleep=lambda _: None)
    assert len(results) == 2
    assert all(method == "GET" and label == "so-co-kiem-soat" for _, method, label in calls)


def test_main_dry_run_needs_no_approval_and_real_run_is_blocked(monkeypatch, capsys):
    monkeypatch.delenv("BANIN_KT1_CHOT", raising=False)
    assert kt1.main(["--tao-luot", "--goc", "https://banin.id.vn", "--dia-ban", "9"]) == 0
    assert "Dry-run" in capsys.readouterr().out
    # Chưa có chốt của Walter thì --chay bị từ chối trước khi gọi mạng.
    assert kt1.main(["--tao-luot", "--chay", "--goc", "https://banin.id.vn"]) == 2
    # --json không đọc nhật ký/stdin: checking chạy máy không treo chờ stdin.
    class _StdinCam:
        def __iter__(self):
            raise AssertionError("--json không được đọc stdin")

    monkeypatch.setattr(kt1.sys, "stdin", _StdinCam())
    assert kt1.main(["--json"]) == 0
    assert '"verdict": "chua_du"' in capsys.readouterr().out


def test_read_request_counts_csv():
    assert kt1.read_request_counts_csv("tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,980,1\n") == {
        "GET /api/v1/suc-khoe": 980
    }
    # Hàng trống thật cuối tệp (dòng trống, hàng toàn ô trống) vẫn bỏ qua.
    assert kt1.read_request_counts_csv(
        "tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,980,1\n\n,,\n"
    ) == {"GET /api/v1/suc-khoe": 980}
    # loi_5xx bằng đúng so_yeu_cau (mọi yêu cầu đều 5xx) vẫn hợp lệ;
    # không có cột loi_5xx thì vẫn đọc như cũ (cột tùy chọn).
    assert kt1.read_request_counts_csv(
        "tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,10,10\n"
    ) == {"GET /api/v1/suc-khoe": 10}
    assert kt1.read_request_counts_csv(
        "tuyen,so_yeu_cau\nGET /api/v1/suc-khoe,980\n"
    ) == {"GET /api/v1/suc-khoe": 980}
    # Tên thật của cửa cho phương thức lạ / yêu cầu không khớp tuyến
    # (quan_sat: KHAC, mẫu `?`; cửa Rust không lấy được tên: `?`) và
    # mẫu có {tham_số:path} vẫn nhận như cũ. Tên thật khác của cửa cũng
    # vậy: khúc wildcard cuối `{*}` của tuyến tệp web (tep/mod.rs:
    # `GET /lam-viec/{*}` — cửa đếm mọi yêu cầu vào so_do_tuyen nên một
    # lần xuất đúng có hàng này), mẫu Python chuyển tiếp `{duong:path}`,
    # tham số `{id_}`/`{sha256}` của quan_sat.
    assert kt1.read_request_counts_csv(
        "tuyen,so_yeu_cau,loi_5xx\n"
        "KHAC /api/v1/suc-khoe,3,0\n"
        "GET ?,5,1\n"
        "?,2,0\n"
        "GET /api/v1/dia-ban/{id}/quyen/{duong:path},4,0\n"
        "GET /,9,0\n"
        "GET /lam-viec/{*},11,0\n"
        "GET /lam-viec/{duong:path},12,0\n"
        "PUT /api/v1/quan-tri/nguoi-dung/{id_}/quyen/{dia_ban:path},13,0\n"
        "GET /api/v1/dia-ban/{id_}/tep/{sha256},14,0\n"
    ) == {
        "KHAC /api/v1/suc-khoe": 3,
        "GET ?": 5,
        "?": 2,
        "GET /api/v1/dia-ban/{id}/quyen/{duong:path}": 4,
        "GET /": 9,
        "GET /lam-viec/{*}": 11,
        "GET /lam-viec/{duong:path}": 12,
        "PUT /api/v1/quan-tri/nguoi-dung/{id_}/quyen/{dia_ban:path}": 13,
        "GET /api/v1/dia-ban/{id_}/tep/{sha256}": 14,
    }


def test_read_kt1_csv_health_drops_real_health_check_rows():
    kt1_csv_text = (
        "tuyen,ngay,nguon,so_khop,so_lech,so_5xx\n"
        "GET /api/v1/suc-khoe,2026-12-16,that,17280,0,0\n"  # health-check Caddy: không tính
        "GET /api/v1/suc-khoe,2026-12-16,kiem_soat,7,0,0\n"
        "GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh,2026-12-16,that,3,0,0\n"
        "GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh,2026-12-16,kiem_soat,7,0,0\n"
    )
    by_route = kt1.read_kt1_csv(kt1_csv_text)
    assert by_route["GET /api/v1/suc-khoe"] == {"2026-12-16": (7, 0, 0)}
    assert by_route["GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh"] == {"2026-12-16": (10, 0, 0)}


def test_gate_csv_clean_streak_resets_after_mismatch_day():
    # Lệch ngày 14 làm lại chuỗi: chỉ 15+16+17 sạch, đủ 20 lượt / 3 ngày.
    by_day = {
        "2026-12-13": (50, 0, 0),
        "2026-12-14": (9, 1, 0),
        "2026-12-15": (7, 0, 0),
        "2026-12-16": (7, 0, 0),
        "2026-12-17": (6, 0, 0),
    }
    assert kt1.kt1_csv_verdict(by_day).startswith("ĐẠT gate đếm — 20 lượt khớp / 3 ngày sạch")
    # 5xx cũng reset chuỗi như lệch.
    by_day["2026-12-16"] = (7, 0, 1)
    assert kt1.kt1_csv_verdict(by_day).startswith("CHƯA ĐỦ — chuỗi sạch hiện tại 6/20")


def test_gate_csv_enough_runs_but_too_few_days_fails():
    by_day = {"2026-12-16": (25, 0, 0), "2026-12-17": (25, 0, 0)}
    assert kt1.kt1_csv_verdict(by_day).startswith("CHƯA ĐỦ — chuỗi sạch hiện tại 50/20 lượt khớp, 2/3 ngày")


def test_cap_10_is_total_per_run_not_per_route():
    # Trần là tổng mỗi lần chạy, không phải mỗi tuyến: 5 tuyến x 3 = 15 và 4 tuyến x 3 = 12 đều vượt.
    with pytest.raises(ValueError):
        kt1.plan_controlled_runs("https://banin.id.vn", 9, 3)
    with pytest.raises(ValueError):
        kt1.plan_controlled_runs("https://banin.id.vn", None, 3)
    assert len(kt1.plan_controlled_runs("https://banin.id.vn", 9, 2)) == 10
    assert len(kt1.plan_controlled_runs("https://banin.id.vn", None, 2)) == 8
    for bad_locality in (0, -1):
        with pytest.raises(ValueError):
            kt1.plan_controlled_runs("https://banin.id.vn", bad_locality, 1)


def test_run_http_error_and_network_loss_both_stop():
    import urllib.error

    def opener_503(request):
        raise urllib.error.HTTPError(request.full_url, 503, "busy", None, None)

    assert kt1.run_controlled(["https://x/api/v1/suc-khoe"] * 3, None, opener=opener_503, sleep=lambda _: None) == [
        ("https://x/api/v1/suc-khoe", 503)
    ]

    def opener_offline(request):
        raise urllib.error.URLError("khong toi duoc")

    assert kt1.run_controlled(["https://x/api/v1/suc-khoe"] * 3, None, opener=opener_offline, sleep=lambda _: None) == [
        ("https://x/api/v1/suc-khoe", 0)
    ]


def test_broken_csv_rejected_instead_of_wrong_verdict():
    header = "tuyen,ngay,nguon,so_khop,so_lech,so_5xx\n"
    with pytest.raises(ValueError):
        kt1.read_kt1_csv(header + "GET /api/v1/suc-khoe,17/12/2026,kiem_soat,7,0,0\n")
    # Cùng một ngày 2026-12-17 viết dạng rút gọn/tuần ISO mà fromisoformat
    # vẫn nhận: ba dạng thành ba khóa/ngày sạch khác nhau, 7+7+6 lượt của
    # một ngày là gate ĐẠT giả. Chỉ nhận YYYY-MM-DD đúng dạng Postgres xuất.
    for odd_day in ("20261217", "2026-W51-4"):
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            kt1.read_kt1_csv(header + f"GET /api/v1/suc-khoe,{odd_day},kiem_soat,7,0,0\n")
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        kt1.read_kt1_csv(
            header
            + "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,7,0,0\n"
            + "GET /api/v1/suc-khoe,20261217,kiem_soat,7,0,0\n"
            + "GET /api/v1/suc-khoe,2026-W51-4,kiem_soat,6,0,0\n"
        )
    with pytest.raises(ValueError):
        kt1.read_kt1_csv(header + "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,7,-1,0\n")
    with pytest.raises(ValueError):
        kt1.read_kt1_csv(header + "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,bay,0,0\n")
    # Nguồn lạ / thiếu tuyến không bị bỏ lặng lẽ: hàng lệch bị bỏ sẽ làm
    # gate trông sạch hơn thực tế. Dòng trống cuối tệp thì vẫn bỏ qua.
    with pytest.raises(ValueError):
        kt1.read_kt1_csv(header + "GET /api/v1/suc-khoe,2026-12-17,la,7,1,0\n")
    with pytest.raises(ValueError):
        kt1.read_kt1_csv(header + ",2026-12-17,kiem_soat,7,1,0\n")
    assert kt1.read_kt1_csv(header + "\n") == {}
    # Ô đếm trống/cụt cột không phải 0 (gate sạch giả), "1_0" không phải dạng bộ đếm xuất.
    for broken in ("GET /api/v1/suc-khoe,2026-12-17,kiem_soat,7,,0\n",
                   "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,7\n",
                   "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,1_0,0,0\n"):
        with pytest.raises(ValueError):
            kt1.read_kt1_csv(header + broken)
    with pytest.raises(ValueError):
        kt1.read_request_counts_csv("tuyen,so_yeu_cau\nGET /api/v1/suc-khoe,\n")
    # Hàng trùng khóa chính (tuyen, ngay, nguon) của kt1_so_ngay (migration
    # 0010) không thể từ một lần xuất: xuất/gộp chồng nhau mà cộng dồn thì
    # 12 lượt khớp thành 24 và gate ĐẠT giả — từ chối cả CSV. Hai nguồn
    # that + kiem_soat cùng ngày là hai khóa khác nhau, vẫn gộp (test trên).
    rows = "".join(
        f"GET /api/v1/suc-khoe,2026-12-{day},kiem_soat,4,0,0\n" for day in (15, 16, 17)
    )
    assert kt1.kt1_csv_verdict(kt1.read_kt1_csv(header + rows)["GET /api/v1/suc-khoe"]).startswith(
        "CHƯA ĐỦ — chuỗi sạch hiện tại 12/20"
    )
    with pytest.raises(ValueError, match="trùng khóa"):
        kt1.read_kt1_csv(header + rows + rows)
    # Trùng khóa ở hàng that của suc-khoe (hàng bị bỏ khỏi gate) cũng từ chối:
    # CSV đã hỏng thì không kết luận gate từ phần còn lại.
    with pytest.raises(ValueError, match="trùng khóa"):
        kt1.read_kt1_csv(
            header
            + "GET /api/v1/suc-khoe,2026-12-17,that,17280,0,0\n"
            + "GET /api/v1/suc-khoe,2026-12-17,that,17280,0,0\n"
        )
    # Ngày tương lai không phải lượt so đã xảy ra: 7+7+6 lượt khớp ở
    # 2099-01-01/02/03 thành ba ngày sạch và gate ĐẠT giả. Mốc so tiêm
    # qua `today` (mặc định hôm nay giờ Việt Nam) để test không phụ
    # thuộc ngày chạy; ngày đúng hôm nay vẫn nhận.
    today = date(2026, 12, 17)
    future_rows = (
        "GET /api/v1/suc-khoe,2099-01-01,kiem_soat,7,0,0\n"
        "GET /api/v1/suc-khoe,2099-01-02,kiem_soat,7,0,0\n"
        "GET /api/v1/suc-khoe,2099-01-03,kiem_soat,6,0,0\n"
    )
    with pytest.raises(ValueError, match="tương lai"):
        kt1.read_kt1_csv(header + future_rows, today=today)
    # Mặc định (không tiêm today) cũng từ chối ngày xa tương lai.
    with pytest.raises(ValueError, match="tương lai"):
        kt1.read_kt1_csv(header + future_rows)
    # Chỉ một ngày sau hôm nay đã là tương lai; đúng hôm nay thì qua.
    with pytest.raises(ValueError, match="tương lai"):
        kt1.read_kt1_csv(header + "GET /api/v1/suc-khoe,2026-12-18,kiem_soat,7,0,0\n", today=today)
    assert kt1.read_kt1_csv(
        header + "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,7,0,0\n", today=today
    ) == {"GET /api/v1/suc-khoe": {"2026-12-17": (7, 0, 0)}}
    # Hàng tương lai ở nguồn `that` của suc-khoe (hàng bị bỏ khỏi gate)
    # cũng từ chối cả CSV, như hàng trùng khóa ở trên.
    with pytest.raises(ValueError, match="tương lai"):
        kt1.read_kt1_csv(header + "GET /api/v1/suc-khoe,2026-12-18,that,17280,0,0\n", today=today)
    # Tiêu đề trùng cột: DictReader giữ giá trị cột sau cùng, nên cột
    # so_lech thứ hai bằng 0 giấu 5 lượt lệch của cột đầu — 7+7+6 lượt
    # khớp thành ba ngày sạch và gate ĐẠT giả; cột so_khop trùng cũng
    # thổi 1 lượt thật thành 7. Khác nhau chỉ ở khoảng trắng quanh tên
    # cột vẫn là trùng; cột không tên (phẩy thừa ở tiêu đề) cũng từ chối.
    dup_lech = "tuyen,ngay,nguon,so_khop,so_lech,so_5xx,so_lech\n" + "".join(
        f"GET /api/v1/suc-khoe,2026-12-{day},kiem_soat,{khop},5,0,0\n"
        for day, khop in ((15, 7), (16, 7), (17, 6))
    )
    with pytest.raises(ValueError, match="trùng cột"):
        kt1.read_kt1_csv(dup_lech)
    dup_khop = "tuyen,ngay,nguon,so_khop,so_lech,so_5xx,so_khop\n" + "".join(
        f"GET /api/v1/suc-khoe,2026-12-{day},kiem_soat,1,0,0,{khop}\n"
        for day, khop in ((15, 7), (16, 7), (17, 6))
    )
    with pytest.raises(ValueError, match="trùng cột"):
        kt1.read_kt1_csv(dup_khop)
    with pytest.raises(ValueError, match="trùng cột"):
        kt1.read_kt1_csv(
            "tuyen,ngay,nguon,so_khop,so_lech ,so_5xx,so_lech\n"
            "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,7,5,0,0\n"
        )
    with pytest.raises(ValueError, match="không tên"):
        kt1.read_kt1_csv(header.rstrip("\n") + ",\nGET /api/v1/suc-khoe,2026-12-17,kiem_soat,7,0,0,5\n")
    # Hàng thừa cột so với tiêu đề bị bỏ lặng lẽ ở khóa None của
    # DictReader: hàng lệch cột là CSV hỏng, kể cả ở nguồn `that` của
    # suc-khoe (hàng bị bỏ khỏi gate) như các trường hợp trên.
    with pytest.raises(ValueError, match="thừa cột"):
        kt1.read_kt1_csv(header + "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,7,0,0,999\n")
    with pytest.raises(ValueError, match="thừa cột"):
        kt1.read_kt1_csv(header + "GET /api/v1/suc-khoe,2026-12-17,that,17280,0,0,1\n")
    # CSV so_do_tuyen đối chiếu cũng cùng kiểm hình dạng: cột so_yeu_cau
    # trùng ghi đè số yêu cầu, hàng thừa cột bị bỏ lặng lẽ.
    with pytest.raises(ValueError, match="trùng cột"):
        kt1.read_request_counts_csv("tuyen,so_yeu_cau,so_yeu_cau\nGET /api/v1/suc-khoe,1,980\n")
    with pytest.raises(ValueError, match="thừa cột"):
        kt1.read_request_counts_csv("tuyen,so_yeu_cau\nGET /api/v1/suc-khoe,980,1\n")
    # Hàng trùng tuyến trong CSV so_do_tuyen: so_do_tuyen khóa theo tuyến
    # nên trùng là xuất/gộp chồng nhau — hàng sau ghi đè lặng lẽ số yêu
    # cầu của hàng trước dù số sau nhỏ hơn (980 -> 1) hay lớn hơn
    # (1 -> 980), số đối chiếu sai mà không ai biết. Từ chối cả CSV như
    # trùng khóa của CSV gate.
    for first, second in ((980, 1), (1, 980)):
        with pytest.raises(ValueError, match="trùng tuyến"):
            kt1.read_request_counts_csv(
                "tuyen,so_yeu_cau,loi_5xx\n"
                f"GET /api/v1/suc-khoe,{first},0\n"
                f"GET /api/v1/suc-khoe,{second},0\n"
            )
    # Hàng có số đếm mà trống tuyen bị bỏ lặng lẽ trước đây: số yêu cầu
    # không thuộc tuyến nào thì không đối chiếu được, CSV đã hỏng.
    for broken in (",980,1\n", " ,980,1\n", ",,1\n"):
        with pytest.raises(ValueError, match="trống tuyen"):
            kt1.read_request_counts_csv("tuyen,so_yeu_cau,loi_5xx\n" + broken)
    # Tiêu đề thiếu cột bắt buộc tuyen/so_yeu_cau (kể cả tệp rỗng) trước
    # đây trả dict rỗng trông như chưa có yêu cầu nào — từ chối cả CSV.
    for broken in ("so_yeu_cau,loi_5xx\n980,1\n", "tuyen,loi_5xx\nGET /api/v1/suc-khoe,1\n", ""):
        with pytest.raises(ValueError, match="thiếu cột bắt buộc"):
            kt1.read_request_counts_csv(broken)
    # Cột loi_5xx có trong tiêu đề mà ô hỏng thì bị nuốt lặng lẽ trước
    # đây (báo cáo chỉ in so_yeu_cau, không ai đọc loi_5xx): CSV đã hỏng
    # vẫn đối chiếu như lành. Kể cả loi_5xx lớn hơn so_yeu_cau — lỗi 5xx
    # là tập con của yêu cầu cửa đếm nên không thể vượt tổng.
    for broken in ("bay", "-1", "", "1_0", "+7"):
        with pytest.raises(ValueError, match="không phải số nguyên không âm"):
            kt1.read_request_counts_csv(
                f"tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,980,{broken}\n"
            )
    with pytest.raises(ValueError, match="không phải số nguyên không âm"):
        kt1.read_request_counts_csv(
            "tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,980\n"  # cụt cột loi_5xx
        )
    with pytest.raises(ValueError, match="lớn hơn so_yeu_cau"):
        kt1.read_request_counts_csv(
            "tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,10,999\n"
        )
    # Cột lạ có tên ngoài khuôn xuất bị bỏ lặng lẽ trước đây như cột
    # không tên: CSV gate thêm cột so_lech_that chứa 5 lượt lệch/ngày
    # mà so_lech bằng 0 vẫn ĐẠT gate 20 lượt / 3 ngày từ phần còn lại;
    # CSV đối chiếu thêm loi_4xx=999 cũng biến mất không dấu vết. Khuôn
    # gate đúng sáu cột, khuôn đối chiếu tuyen,so_yeu_cau[,loi_5xx] —
    # kể cả tiêu đề chưa có hàng nào cũng là hình dạng sai.
    with pytest.raises(ValueError, match="cột lạ"):
        kt1.read_kt1_csv(
            header.rstrip("\n") + ",so_lech_that\n"
            + "".join(
                f"GET /api/v1/suc-khoe,2026-12-{day},kiem_soat,{khop},0,0,5\n"
                for day, khop in ((15, 7), (16, 7), (17, 6))
            )
        )
    with pytest.raises(ValueError, match="cột lạ"):
        kt1.read_kt1_csv(header.rstrip("\n") + ",ghi_chu\n")
    for broken in (
        "tuyen,so_yeu_cau,loi_5xx,loi_4xx\nGET /api/v1/suc-khoe,980,1,999\n",
        "tuyen,so_yeu_cau,loi_4xx\nGET /api/v1/suc-khoe,980,999\n",
    ):
        with pytest.raises(ValueError, match="cột lạ"):
            kt1.read_request_counts_csv(broken)
    # Thứ tự cột khác khuôn xuất vẫn đọc theo tên cột như cũ.
    assert kt1.read_kt1_csv(
        "so_5xx,so_lech,so_khop,nguon,ngay,tuyen\n"
        "0,0,7,kiem_soat,2026-12-17,GET /api/v1/suc-khoe\n"
    ) == {"GET /api/v1/suc-khoe": {"2026-12-17": (7, 0, 0)}}
    assert kt1.read_request_counts_csv(
        "loi_5xx,so_yeu_cau,tuyen\n1,980,GET /api/v1/suc-khoe\n"
    ) == {"GET /api/v1/suc-khoe": 980}
    # CSV gate chính cũng vậy: thiếu từng cột khóa riêng lẻ, thiếu cả
    # ba cột khóa (hàng số lệch 5 dưới tiêu đề chỉ có cột đếm), thiếu
    # cột đếm, tệp rỗng và tiêu đề sai hẳn trước đây trả dict rỗng
    # trông như "chưa có lượt nào" thay vì CSV hỏng.
    for broken in (
        "ngay,nguon,so_khop,so_lech,so_5xx\n2026-12-17,kiem_soat,7,0,0\n",
        "tuyen,nguon,so_khop,so_lech,so_5xx\nGET /api/v1/suc-khoe,kiem_soat,7,0,0\n",
        "tuyen,ngay,so_khop,so_lech,so_5xx\nGET /api/v1/suc-khoe,2026-12-17,7,0,0\n",
        "so_khop,so_lech,so_5xx\n20,5,0\n",
        "so_khop,so_lech,so_5xx\n",
        "tuyen,ngay,nguon,so_khop,so_5xx\nGET /api/v1/suc-khoe,2026-12-17,kiem_soat,7,0\n",
        "",
        "a,b,c\n1,2,3\n",
    ):
        with pytest.raises(ValueError, match="thiếu cột bắt buộc"):
            kt1.read_kt1_csv(broken)
    # Hàng trống cả ba khóa mà ô đếm có số bị bỏ lặng lẽ trước đây:
    # `,,,20,5,0` nuốt mất 5 lượt lệch, các hàng sạch còn lại đủ
    # 20 lượt / 3 ngày là gate ĐẠT giả. Kể cả khi chỉ một ô đếm có số
    # hoặc khóa chỉ toàn khoảng trắng.
    clean_rows = "".join(
        f"GET /api/v1/suc-khoe,2026-12-{day},kiem_soat,{khop},0,0\n"
        for day, khop in ((15, 7), (16, 7), (17, 6))
    )
    for keyless in (",,,20,5,0\n", " , , ,20,5,0\n", ",,,,5,\n", ",,,,,1\n"):
        with pytest.raises(ValueError, match="trống tuyen/ngay/nguon"):
            kt1.read_kt1_csv(header + clean_rows + keyless)
    # Ô đếm hỏng ở hàng `that` của suc-khoe (hàng bị bỏ khỏi gate) trước
    # đây bị nuốt lặng lẽ vì kiểm ô đếm nằm sau nhánh bỏ hàng: CSV đã
    # hỏng mà các hàng kiem_soat sạch còn lại đủ 20 lượt / 3 ngày là
    # gate ĐẠT giả. Kiểm ô đếm trước khi bỏ, như trùng khóa/ngày tương
    # lai/thừa cột ở trên; hàng `that` hợp lệ vẫn bị bỏ như cũ.
    for broken in (
        "GET /api/v1/suc-khoe,2026-12-17,that,bay,0,0\n",
        "GET /api/v1/suc-khoe,2026-12-17,that,17280,-1,0\n",
        "GET /api/v1/suc-khoe,2026-12-17,that,17280,,0\n",
        "GET /api/v1/suc-khoe,2026-12-17,that,17280\n",
        "GET /api/v1/suc-khoe,2026-12-17,that,1_0,0,0\n",
        "GET /api/v1/suc-khoe,2026-12-17,that,+7,0,0\n",
    ):
        with pytest.raises(ValueError, match="không phải số nguyên không âm"):
            kt1.read_kt1_csv(header + clean_rows + broken)
    assert kt1.read_kt1_csv(
        header + clean_rows + "GET /api/v1/suc-khoe,2026-12-17,that,17280,0,0\n"
    ) == kt1.read_kt1_csv(header + clean_rows)
    # Tên tuyến viết khác dạng chuẩn của cửa thành tuyến riêng lặng lẽ
    # trước đây: hàng `that` của `get /api/v1/suc-khoe` không khớp
    # CONTROLLED_ONLY_ROUTES nên health-check Caddy tính vào gate
    # (7+7+6 lượt/3 ngày là ĐẠT giả), hàng lệch dưới tên thừa dấu cách
    # tách khỏi chuỗi sạch của tên chuẩn nên gate vẫn ĐẠT, và CSV đối
    # chiếu né kiểm trùng tuyến bằng cách viết khác. Tên lạ bị từ chối
    # cả CSV, không tự chuẩn hóa để đoán ý người xuất.
    with pytest.raises(ValueError, match="tên tuyến chuẩn"):
        kt1.read_kt1_csv(
            header
            + "".join(
                f"get /api/v1/suc-khoe,2026-12-{day},that,{khop},0,0\n"
                for day, khop in ((15, 7), (16, 7), (17, 6))
            )
        )
    with pytest.raises(ValueError, match="tên tuyến chuẩn"):
        kt1.read_kt1_csv(
            header + clean_rows.replace("suc-khoe", "quan-tri/so-do")
            + "GET  /api/v1/quan-tri/so-do,2026-12-17,kiem_soat,0,5,0\n"
        )
    for broken_route in (
        "GET /API/V1/SUC-KHOE",
        "GET /api/v1/suc-khoe?x=1",
        "GET /api//v1/suc-khoe",
        "GET /api/v1/suc-khoe/",
        "GET suc-khoe",
        "/api/v1/suc-khoe",
    ):
        with pytest.raises(ValueError, match="tên tuyến chuẩn"):
            kt1.read_kt1_csv(
                header + f"{broken_route},2026-12-17,kiem_soat,7,0,0\n"
            )
        with pytest.raises(ValueError, match="tên tuyến chuẩn"):
            kt1.read_request_counts_csv(
                f"tuyen,so_yeu_cau,loi_5xx\n{broken_route},980,1\n"
            )
    # `KHAC …`/`?` là tên thật ở so_do_tuyen nhưng kt1_so_ngay chỉ có
    # tuyến so của cửa nên ở CSV gate vẫn là tên lạ.
    for broken_route in ("KHAC /api/v1/suc-khoe", "?", "GET ?"):
        with pytest.raises(ValueError, match="tên tuyến chuẩn"):
            kt1.read_kt1_csv(
                header + f"{broken_route},2026-12-17,kiem_soat,7,0,0\n"
            )
    # CSV đối chiếu: hai cách viết của cùng một tuyến không còn thành
    # hai hàng riêng né kiểm trùng tuyến.
    with pytest.raises(ValueError, match="tên tuyến chuẩn"):
        kt1.read_request_counts_csv(
            "tuyen,so_yeu_cau,loi_5xx\n"
            "GET /api/v1/suc-khoe,980,1\n"
            "get /api/v1/suc-khoe,5,0\n"
        )
    # Biến thể gần-chuẩn lọt qua kiểm ký tự trước đây: khúc tĩnh của cửa
    # chỉ là chữ thường/số nối bằng gạch nối (`suc-khoe`, `buoc-1`) và
    # tham số chiếm trọn một khúc (`{id}`, `{id_}`, `{sha256}`,
    # `{duong:path}`, `{*}` ở cuối) — nên `so-do.`/`so-do-`/`so_do`
    # tách hàng lệch khỏi chuỗi sạch của `so-do` như thừa dấu cách ở
    # trên, còn `}{`/`{}`/`{ID}`/`{id}x` không phải mẫu tuyến nào của
    # cửa. Ngữ pháp khúc từ chối cả CSV ở cả hai khuôn.
    with pytest.raises(ValueError, match="tên tuyến chuẩn"):
        kt1.read_kt1_csv(
            header + clean_rows.replace("suc-khoe", "quan-tri/so-do")
            + "GET /api/v1/quan-tri/so-do.,2026-12-17,kiem_soat,0,5,0\n"
        )
    for broken_route in (
        "GET /api/v1/quan-tri/so-do.",
        "GET /api/v1/quan-tri/so-do-",
        "GET /api/v1/quan-tri/so_do",
        "GET /api/v1/quan-tri/-so-do",
        "GET /api/v1/quan-tri/so--do",
        "GET /api/v1/dia-ban/{}/viec",
        "GET /api/v1/dia-ban/{ID}/viec",
        "GET /api/v1/dia-ban/{123}/viec",
        "GET /api/v1/dia-ban/{id:int}/viec",
        "GET /api/v1/dia-ban/{id}x/viec",
        "GET /api/v1/dia-ban/x{id}/viec",
        "GET /api/}{",
        "GET /api/{*}/viec",
        "GET /api/v1/{**}",
    ):
        with pytest.raises(ValueError, match="tên tuyến chuẩn"):
            kt1.read_kt1_csv(
                header + f"{broken_route},2026-12-17,kiem_soat,7,0,0\n"
            )
        with pytest.raises(ValueError, match="tên tuyến chuẩn"):
            kt1.read_request_counts_csv(
                f"tuyen,so_yeu_cau,loi_5xx\n{broken_route},980,1\n"
            )
    # Hàng đếm bất khả bị nhận lặng lẽ trước đây: mỗi lượt so có kết
    # luận cộng đúng 1 vào so_khop hoặc so_lech và tối đa 1 vào so_5xx
    # (tinh_dem ở cửa Rust), hàng chỉ sinh ra từ lượt kết luận đầu
    # tiên — nên so_5xx vượt so_khop + so_lech (kể cả 0,0,5: ngày 5xx
    # không thuộc lượt so nào reset chuỗi sạch) và hàng cả ba ô bằng 0
    # (biến mất không dấu vết) đều không thể từ một lần xuất đúng, như
    # loi_5xx vượt so_yeu_cau ở CSV đối chiếu. Kể cả ở hàng `that` của
    # suc-khoe bị bỏ khỏi gate.
    for broken in (
        "GET /api/v1/quan-tri/so-do,2026-12-17,kiem_soat,0,0,5\n",
        "GET /api/v1/quan-tri/so-do,2026-12-17,kiem_soat,7,0,8\n",
        "GET /api/v1/quan-tri/so-do,2026-12-17,kiem_soat,0,5,6\n",
        "GET /api/v1/suc-khoe,2026-12-17,that,0,0,1\n",
    ):
        with pytest.raises(ValueError, match=r"lớn hơn so_khop \+ so_lech"):
            kt1.read_kt1_csv(header + clean_rows + broken)
    for broken in (
        "GET /api/v1/quan-tri/so-do,2026-12-17,kiem_soat,0,0,0\n",
        "GET /api/v1/suc-khoe,2026-12-17,that,0,0,0\n",
    ):
        with pytest.raises(ValueError, match="không có lượt so kết luận"):
            kt1.read_kt1_csv(header + clean_rows + broken)
    # Biên hợp lệ giữ nguyên: mọi lượt đều 5xx (so_5xx bằng đúng
    # so_khop + so_lech, khớp cả hai phía cùng 502 vẫn là khớp + 5xx)
    # và một lượt khớp duy nhất vẫn đọc như cũ.
    assert kt1.read_kt1_csv(
        header + "GET /api/v1/quan-tri/so-do,2026-12-17,kiem_soat,7,0,7\n"
    ) == {"GET /api/v1/quan-tri/so-do": {"2026-12-17": (7, 0, 7)}}
    assert kt1.read_kt1_csv(
        header + "GET /api/v1/quan-tri/so-do,2026-12-17,kiem_soat,0,5,5\n"
    ) == {"GET /api/v1/quan-tri/so-do": {"2026-12-17": (0, 5, 5)}}
    assert kt1.read_kt1_csv(
        header + "GET /api/v1/quan-tri/so-do,2026-12-17,kiem_soat,1,0,0\n"
    ) == {"GET /api/v1/quan-tri/so-do": {"2026-12-17": (1, 0, 0)}}
    # Ô đếm vượt trần bigint bị nhận lặng lẽ trước đây: mọi cột đếm của
    # kt1_so_ngay (migration 0010) và so_do_tuyen (migration 0007) đều
    # là bigint Postgres nên bản xuất thật không thể chứa số lớn hơn
    # 9223372036854775807 — một ô so_khop như vậy đủ thổi gate ĐẠT từ
    # CSV gộp sai nguồn, còn chuỗi chữ số rất dài làm int() ném
    # ValueError trần của Python. Kể cả ở hàng `that` của suc-khoe và
    # ở CSV đối chiếu; đúng trần bigint vẫn là số hợp lệ về hình dạng.
    over_bigint = "9223372036854775808"
    for broken in (
        f"GET /api/v1/suc-khoe,2026-12-14,kiem_soat,{over_bigint},0,0\n",
        f"GET /api/v1/suc-khoe,2026-12-17,that,{over_bigint},0,0\n",
        "GET /api/v1/suc-khoe,2026-12-14,kiem_soat," + "9" * 5000 + ",0,0\n",
        f"GET /api/v1/suc-khoe,2026-12-14,kiem_soat,7,{over_bigint},0\n",
    ):
        with pytest.raises(ValueError, match="vượt trần bigint"):
            kt1.read_kt1_csv(header + clean_rows + broken)
    for broken in (
        f"tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,{over_bigint},0\n",
        f"tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,980,{over_bigint}\n",
    ):
        with pytest.raises(ValueError, match="vượt trần bigint"):
            kt1.read_request_counts_csv(broken)
    assert kt1.read_request_counts_csv(
        "tuyen,so_yeu_cau,loi_5xx\nGET /api/v1/suc-khoe,9223372036854775807,0\n"
    ) == {"GET /api/v1/suc-khoe": 9223372036854775807}
    # Lỗi cấu trúc CSV của thư viện (trường dài quá giới hạn 128 KiB ở
    # hàng đếm hay hàng tiêu đề) trước đây thoát ra thành csv.Error —
    # traceback và mã thoát khác 2 thay vì từ chối CSV hỏng như mọi
    # trường hợp trên, ở cả hai khuôn.
    huge_field = "9" * 200_000
    with pytest.raises(ValueError, match="hỏng cấu trúc"):
        kt1.read_kt1_csv(
            header + f"GET /api/v1/suc-khoe,2026-12-17,kiem_soat,{huge_field},0,0\n"
        )
    with pytest.raises(ValueError, match="hỏng cấu trúc"):
        kt1.read_request_counts_csv(f"tuyen,so_yeu_cau\nGET /api/v1/suc-khoe,{huge_field}\n")
    with pytest.raises(ValueError, match="hỏng cấu trúc"):
        kt1.read_kt1_csv(huge_field + ",ngay,nguon,so_khop,so_lech,so_5xx\n")
    # Ca hợp lệ cũ giữ nguyên: tiêu đề đủ cột mà chưa có hàng nào là
    # dict rỗng thật, dòng trống/hàng toàn ô trống cuối tệp vẫn bỏ qua.
    assert kt1.read_kt1_csv(header) == {}
    assert kt1.read_kt1_csv(header + clean_rows + "\n,,,,,\n,,, , , \n") == {
        "GET /api/v1/suc-khoe": {
            "2026-12-15": (7, 0, 0),
            "2026-12-16": (7, 0, 0),
            "2026-12-17": (6, 0, 0),
        }
    }


def test_report_kt1_csv_no_contradictory_verdict_and_lists_missing_route():
    counts = kt1.count_log(SAMPLE_LOG)
    by_route = kt1.read_kt1_csv(
        "tuyen,ngay,nguon,so_khop,so_lech,so_5xx\n"
        "GET /api/v1/suc-khoe,2026-12-15,kiem_soat,7,0,0\n"
        "GET /api/v1/suc-khoe,2026-12-16,kiem_soat,7,0,0\n"
        "GET /api/v1/suc-khoe,2026-12-17,kiem_soat,6,0,0\n"
    )
    report = kt1.render_report(counts, kt1=by_route)
    # Bảng nhật ký dùng kết luận CSV cho suc-khoe, không còn "chưa có kt1-csv" mâu thuẫn với dòng ĐẠT ở trên.
    health_line = [d for d in report.splitlines() if d.startswith("GET /api/v1/suc-khoe")][0]
    assert "ĐẠT gate đếm" in health_line
    # Tuyến ứng viên chưa có hàng đếm vẫn hiện rõ 0/20 thay vì biến mất khỏi báo cáo.
    assert "GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh: CHƯA ĐỦ — chưa có hàng nào" in report
    # --json: gate dạng cấu trúc cho checking, đủ 5 tuyến ứng viên kể cả tuyến chưa có hàng đếm.
    summary = {row["route"]: row for row in kt1.gate_summary(by_route)}
    assert len(summary) == 5
    assert summary["GET /api/v1/suc-khoe"]["verdict"] == "dat"
    assert summary["GET /api/v1/suc-khoe"]["matched"] == 20
    assert summary["GET /api/v1/suc-khoe"]["clean_days"] == 3
    missing = summary["GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh"]
    assert (missing["verdict"], missing["matched"], missing["clean_days"]) == ("chua_du", 0, 0)
    assert all(row["verdict"] == "chua_du" for row in kt1.gate_summary(None))
