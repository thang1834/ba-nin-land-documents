"""KT-1 (#1073): đếm lượt so/lệch của cửa Rust từ nhật ký + tạo lượt so có kiểm soát (chỉ đọc).

Bối cảnh: cửa Rust ở chế độ `so` chạy kèm bản Rust rồi chỉ ghi nhật ký khi LỆCH
(`cửa: LỆCH <METHOD> <tuyến>: ...`). Từ migration sqlx `0010` (#1073) mỗi lần so
có kết luận còn được cộng vào bảng `kt1_so_ngay` theo (tuyến, ngày giờ Việt Nam,
nguồn `that`/`kiem_soat`) — không reset khi cửa khởi động lại, khác `so_do_tuyen`
(đếm yêu cầu, reset mỗi lần khởi động; tuyến suc-khoe chủ yếu là health-check của
Caddy nên hàng `that` của nó không tính là lượt thật). Kịch bản này báo đúng phần
chứng minh được: nhật ký cho lệch / nhường Python / 5xx, còn `--kt1-csv` (xuất từ
`kt1_so_ngay`) cho số lượt khớp/lệch/5xx theo ngày để kết luận điều kiện KT-1
(≥ 20 lượt so trải ≥ 3 ngày, 0 lệch, 0 lỗi 5xx) trên chuỗi ngày sạch kể từ ngày
lệch/5xx gần nhất. Chưa có CSV thì vẫn kết luận "chưa đủ bằng chứng" thay vì suy
diễn số lượt khớp từ số yêu cầu.

Hai việc, tách hẳn nhau:

1. Đếm (mặc định, chỉ đọc): đọc nhật ký cửa (tệp hoặc stdin, định dạng
   `journalctl -u banin-cua -o short-iso`) và in bảng theo tuyến. Có thể kèm
   `--so-do-csv` (xuất từ bảng `so_do_tuyen`: tuyen,so_yeu_cau,loi_5xx) để đối
   chiếu số yêu cầu từ lần cửa khởi động gần nhất — ghi rõ đó không phải số
   lượt so khớp; và `--kt1-csv` (xuất từ `kt1_so_ngay`:
   tuyen,ngay,nguon,so_khop,so_lech,so_5xx) để kết luận gate theo bộ đếm bền.

2. Tạo lượt so có kiểm soát (`--tao-luot`): CHỈ khi Walter đã chốt (issue #1073
   còn để ngỏ quyết định này). Mặc định chỉ in kế hoạch (dry-run); muốn gọi
   thật phải có cả `--chay` và biến môi trường `BANIN_KT1_CHOT=1`. Chỉ gọi GET
   trong danh sách cho phép dưới đây, tối đa 10 lượt mỗi lần chạy, cách nhau
   ít nhất 2 giây, dừng ngay khi gặp mã khác 200. Tuyến cần đăng nhập lấy
   cookie phiên quản trị viên từ biến môi trường `BANIN_KT1_COOKIE` (không in
   ra, không ghi vào tệp; so-do/truy-van-cham chỉ quản trị viên mới qua).
   Mỗi yêu cầu gắn header `X-Banin-KT1: so-co-kiem-soat` để phân
   biệt với lượt thật khi đếm về sau. KHÔNG bật tuyến Rust sản xuất: kịch bản
   không sửa `cua_tuyen.txt`, không gọi tuyến ghi.

Ví dụ đếm trên máy chủ (chỉ đọc):
    sudo journalctl -u banin-cua --no-pager -o short-iso | python3 scripts/kt1_so.py
Ví dụ xem kế hoạch tạo lượt (không gọi mạng):
    python3 scripts/kt1_so.py --tao-luot --goc https://banin.id.vn --dia-ban 9
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from collections import defaultdict
from dataclasses import dataclass, field

# Tuyến đọc được phép tạo lượt so có kiểm soát. suc-khoe không cần đăng nhập
# (nhưng lượt tạo ra phải ghi nhãn kiểm soát, không tính là lượt thật);
# so-do/truy-van-cham cần phiên quản trị viên, su-kien cần phiên đăng nhập,
# cau-hinh VBDLIS cần phiên có quyền xem ở địa bàn — cookie ở BANIN_KT1_COOKIE
# phải là phiên quản trị viên thì cả kế hoạch mới qua được. Bốn tuyến còn giữ
# `so` của KT-1 (#1073) đều có mặt để tạo bằng chứng khớp trước khi Walter
# chốt mở từng tuyến; kịch bản vẫn không sửa cua_tuyen.txt. Tuyến A1 chưa xác
# định đường dẫn đích danh trong #1073 nên cố ý không đưa vào — bổ sung khi rõ.
ALLOWED_ROUTES = (
    "GET /api/v1/suc-khoe",
    "GET /api/v1/quan-tri/so-do",
    "GET /api/v1/quan-tri/truy-van-cham",
    "GET /api/v1/su-kien",
    "GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh",
)

MAX_REQUESTS_PER_RUN = 10          # mỗi lần chạy; KT-1 cần ≥20 lượt trải ≥3 ngày, không dồn một lần
MIN_INTERVAL_SECONDS = 2.0   # giây giữa hai yêu cầu
REQUIRED_DAYS = 3
REQUIRED_RUNS = 20

_RE_MISMATCH = re.compile(r"^(\d{4}-\d{2}-\d{2})T[^ ]* .*cửa: LỆCH ([A-Z]+ [^:]+): (.*)$")
_RE_YIELD = re.compile(r"^(\d{4}-\d{2}-\d{2})T[^ ]* .*cửa: ([A-Z]+ [^ ]+) nhường Python: (.*)$")
_RE_SLOW = re.compile(r"^(\d{4}-\d{2}-\d{2})T[^ ]* .*cửa: yêu cầu chậm \d+ ms · ([A-Z]+ [^ ]+) → (\d{3})")
_RE_SWITCH = re.compile(r"^(\d{4}-\d{2}-\d{2})T[^ ]* .*cửa: công tắc: (\d+) tuyến Rust, (\d+) chạy kèm để so, (\d+) về Python")


@dataclass
class RouteStats:
    mismatches: int = 0
    yields: int = 0
    logged_5xx: int = 0
    mismatch_days: set = field(default_factory=set)
    mismatch_samples: list = field(default_factory=list)


@dataclass
class LogCounts:
    by_route: dict = field(default_factory=lambda: defaultdict(RouteStats))
    last_switch: str = ""
    first_line: str = ""
    last_line: str = ""


def count_log(lines) -> LogCounts:
    """Đếm lệch / nhường / 5xx (chỉ phần cửa ghi nhật ký) theo tuyến mẫu ({id})."""
    counts = LogCounts()
    for line in lines:
        line = line.rstrip("\n")
        if not line:
            continue
        if not counts.first_line:
            counts.first_line = line[:25]
        counts.last_line = line[:25]
        if m := _RE_MISMATCH.match(line):
            day, route, detail = m.groups()
            stats = counts.by_route[route.strip()]
            stats.mismatches += 1
            stats.mismatch_days.add(day)
            if len(stats.mismatch_samples) < 3:
                stats.mismatch_samples.append(f"{day} {detail[:160]}")
        elif m := _RE_YIELD.match(line):
            counts.by_route[m.group(2).strip()].yields += 1
        elif m := _RE_SLOW.match(line):
            if int(m.group(3)) >= 500:
                counts.by_route[m.group(2).strip()].logged_5xx += 1
        elif m := _RE_SWITCH.match(line):
            counts.last_switch = (
                f"{m.group(1)}: {m.group(2)} tuyến Rust, {m.group(3)} chạy kèm để so, {m.group(4)} về Python"
            )
    return counts


def kt1_verdict(stats: RouteStats, matched_runs) -> str:
    """Kết luận gate KT-1 cho một tuyến.

    `so_luot_so_khop` là số lượt so khớp 0 lệch đã chứng minh được, hoặc None
    khi chưa có số của bộ đếm kt1_so_ngay (--kt1-csv; kết luận đầy đủ ở
    kt1_csv_verdict). Không suy diễn từ số yêu cầu: health-check và yêu cầu
    nhường Python đều không phải lượt so khớp.
    """
    if stats.mismatches > 0:
        return f"KHÔNG ĐẠT — còn {stats.mismatches} lượt LỆCH trong nhật ký"
    if stats.logged_5xx > 0:
        return f"KHÔNG ĐẠT — còn {stats.logged_5xx} lỗi 5xx ghi trong nhật ký"
    if matched_runs is None:
        return (
            "CHƯA ĐỦ BẰNG CHỨNG — 0 lệch trong nhật ký nhưng chưa có số bộ đếm kt1_so_ngay (--kt1-csv), "
            f"chưa chứng minh được ≥{REQUIRED_RUNS} lượt / ≥{REQUIRED_DAYS} ngày"
        )
    if matched_runs < REQUIRED_RUNS:
        return f"CHƯA ĐỦ — mới {matched_runs}/{REQUIRED_RUNS} lượt so khớp"
    return "ĐẠT phần lượt so (vẫn cần Walter chốt trước khi thêm dòng rust)"


def render_report(counts: LogCounts, request_counts: dict | None = None, kt1: dict | None = None) -> str:
    out = io.StringIO()
    print(f"Nhật ký cửa: {counts.first_line} … {counts.last_line}", file=out)
    if counts.last_switch:
        print(f"Công tắc gần nhất: {counts.last_switch}", file=out)
    print("Lưu ý: nhật ký chỉ ghi LỆCH/nhường/yêu cầu chậm; lượt khớp lấy từ kt1_so_ngay (--kt1-csv).", file=out)
    if kt1 is not None:
        print("Bộ đếm kt1_so_ngay (gate KT-1 theo chuỗi ngày sạch; suc-khoe chỉ tính nguồn kiem_soat):", file=out)
        for route in sorted(kt1):
            print(f"  {route}: {kt1_csv_verdict(kt1[route])}", file=out)
        for route in ALLOWED_ROUTES:
            if route not in kt1:
                print(f"  {route}: CHƯA ĐỦ — chưa có hàng nào trong kt1_so_ngay (0/{REQUIRED_RUNS} lượt, 0/{REQUIRED_DAYS} ngày)", file=out)
    if request_counts:
        print("Số yêu cầu so_do_tuyen (từ lần cửa khởi động gần nhất, KHÔNG phải số lượt so khớp):", file=out)
        for route in sorted(request_counts):
            print(f"  {route}: {request_counts[route]}", file=out)
    print(f"{'Tuyến':55} {'Lệch':>5} {'Nhường':>7} {'5xx log':>8}  Kết luận KT-1", file=out)
    for route in sorted(counts.by_route, key=lambda t: -counts.by_route[t].mismatches):
        stats = counts.by_route[route]
        verdict = kt1_csv_verdict(kt1[route]) if kt1 and route in kt1 else kt1_verdict(stats, None)
        print(f"{route:55} {stats.mismatches:>5} {stats.yields:>7} {stats.logged_5xx:>8}  {verdict}", file=out)
        for sample in stats.mismatch_samples:
            print(f"    mẫu lệch: {sample}", file=out)
    return out.getvalue()


# Mọi cột đếm của hai bảng nguồn đều là bigint Postgres (kt1_so_ngay
# migration 0010, so_do_tuyen migration 0007): bản xuất thật không thể
# chứa số lớn hơn trần này.
_MAX_BIGINT = 9223372036854775807


def _non_negative_int(value, column: str) -> int:
    # Ô trống/thiếu cột KHÔNG phải 0: hàng xuất cụt cột so_lech/so_5xx mà tính
    # 0 thì gate trông sạch giả (#1073). Chỉ nhận chữ số thập phân thuần —
    # int() của Python còn nhận cả "1_0"/"+7", không phải dạng bộ đếm xuất ra.
    text = "" if value is None else str(value).strip()
    if not text.isascii() or not text.isdigit():
        raise ValueError(f"Cột {column} không phải số nguyên không âm: {value!r} — CSV đếm hỏng/thiếu cột, không kết luận gate.")
    # Số vượt trần bigint cũng là hàng bất khả như so_5xx vượt
    # so_khop + so_lech: nhận lặng lẽ thì một ô so_khop 999… (gộp sai
    # nguồn/dán nhầm) đủ một mình thổi gate ĐẠT, còn chuỗi chữ số rất
    # dài làm int() ném ValueError trần của Python (giới hạn 4300 chữ
    # số) thay vì thông báo CSV hỏng. So theo độ dài sau khi bỏ số 0
    # đầu trước khi đổi số để không chạm giới hạn đó.
    significant = text.lstrip("0") or "0"
    if len(significant) > len(str(_MAX_BIGINT)) or int(significant) > _MAX_BIGINT:
        raise ValueError(
            f"Cột {column} vượt trần bigint của Postgres ({_MAX_BIGINT}): {value!r} — "
            "CSV đếm hỏng/gộp sai nguồn, không kết luận gate."
        )
    return int(significant)


def _csv_dict_reader(content: str) -> tuple[list, list]:
    """(tên cột, các hàng) đã kiểm hình dạng hàng tiêu đề.

    Cột trùng tên (kể cả khác nhau chỉ ở khoảng trắng quanh tên) bị từ
    chối: DictReader giữ giá trị cột sau cùng, nên tiêu đề
    `...,so_lech,so_5xx,so_lech` với hàng `...,7,5,0,0` sẽ giấu 5 lượt
    lệch thành 0 và gate ĐẠT giả; cột `so_khop` trùng cũng thổi số lượt
    khớp theo cách đó. Cột không tên (dấu phẩy thừa ở tiêu đề) cũng vậy:
    giá trị dưới nó bị bỏ lặng lẽ. Một lần xuất đúng từ Postgres không
    bao giờ có hai cột cùng tên hay cột không tên.

    Hàng được đọc hết ngay tại đây: lỗi cấu trúc CSV của thư viện
    (`csv.Error` — trường dài quá giới hạn 128 KiB ở tiêu đề hay hàng
    đếm) phải thành ValueError như mọi CSV hỏng khác để main trả mã
    thoát 2, không thoát ra thành traceback giữa chừng khi đang kết
    luận gate.
    """
    reader = csv.DictReader(io.StringIO(content))
    try:
        names = [name.strip() for name in reader.fieldnames or []]
        # Chuẩn hóa tên cột đã cắt khoảng trắng để tra cứu hàng khớp với
        # kiểm trùng ở dưới (tiêu đề " tuyen " là cột tuyen, không phải
        # cột lạ) trước khi đọc hàng.
        reader.fieldnames = names
        rows = list(reader)
    except csv.Error as error:
        raise ValueError(
            f"CSV đếm hỏng cấu trúc ({error}) — không kết luận gate."
        ) from None
    if "" in names:
        raise ValueError(
            "Hàng tiêu đề CSV có cột không tên — CSV đếm hỏng/thừa dấu phẩy, không kết luận gate."
        )
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise ValueError(
            f"Hàng tiêu đề CSV trùng cột: {duplicates!r} — cột sau ghi đè cột trước, "
            "CSV đếm hỏng, không kết luận gate."
        )
    return names, rows


def _reject_extra_fields(row: dict) -> None:
    # Hàng dài hơn tiêu đề: DictReader gom phần thừa vào khóa None và phần
    # đó bị bỏ lặng lẽ nếu không kiểm — hàng xuất lệch cột là CSV hỏng,
    # không kết luận gate từ phần còn lại.
    if row.get(None):
        raise ValueError(
            f"Hàng CSV thừa cột so với tiêu đề: {row[None]!r} — CSV đếm hỏng/lệch cột, không kết luận gate."
        )


def _reject_unknown_columns(fieldnames: list, allowed: tuple, source_table: str, tail: str) -> None:
    # Cột lạ có tên ngoài khuôn xuất cũng bị bỏ lặng lẽ như cột không tên
    # ở _csv_dict_reader: CSV gate thêm cột `so_lech_that` chứa 5 lượt
    # lệch/ngày mà `so_lech` bằng 0 thì gate ĐẠT giả từ phần còn lại,
    # CSV đối chiếu thêm `loi_4xx` cũng biến mất không dấu vết. Một lần
    # xuất đúng chỉ có đúng các cột của khuôn (thứ tự tự do, cột tùy
    # chọn có thể vắng) nên cột lạ là CSV hỏng/gộp sai nguồn.
    unknown = [name for name in fieldnames if name not in allowed]
    if unknown:
        raise ValueError(
            f"Hàng tiêu đề CSV {source_table} có cột lạ ngoài khuôn xuất: {unknown!r} — "
            f"CSV đếm hỏng, {tail}."
        )


# Tên tuyến chuẩn của cửa: `<PHƯƠNG THỨC> <mẫu đường dẫn>` đúng một dấu
# cách, mẫu là `/` hoặc các khúc ngăn bằng `/` (không `//`, không `/` ở
# cuối, không truy vấn/fragment). Mỗi khúc hoặc tĩnh — chữ thường/số nối
# bằng gạch nối đơn (`suc-khoe`, `buoc-1`, `v1`) — hoặc một tham số
# chiếm trọn khúc (`{id}` của Rust, `{id_}`/`{sha256}` của quan_sat,
# `{duong:path}`), riêng khúc cuối còn có thể là `{*}` của tuyến tệp
# web (`GET /lam-viec/{*}`, tep/mod.rs). Kiểm theo khúc chứ không theo
# tập ký tự: biến thể gần-chuẩn `so-do.`/`so-do-`/`so_do`/`}{`/`{ID}`
# lọt qua kiểm ký tự và tách hàng lệch khỏi tên chuẩn như thừa dấu
# cách, còn `{*}` thật lại bị kiểm ký tự từ chối làm cả CSV đối chiếu
# không dùng được. Cửa chỉ ghi tên dạng này (`tuyen::BANG` ở Rust,
# `quan_sat` ở Python: phương thức lạ gom thành `KHAC`, yêu cầu không
# khớp tuyến nào gom mẫu `?`, cửa Rust không lấy được tên thì ghi `?`).
_ROUTE_SEGMENT = r"(?:[a-z0-9]+(?:-[a-z0-9]+)*|\{[a-z][a-z0-9_]*(?::path)?\})"
_ROUTE_PATH = rf"(?:/|(?:/{_ROUTE_SEGMENT})+(?:/\{{\*\}})?|/\{{\*\}})"
_RE_ROUTE = re.compile(
    rf"^(?:GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS) {_ROUTE_PATH}$"
)
_RE_ROUTE_SO_DO = re.compile(
    rf"^(?:GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS|KHAC) "
    rf"(?:\?|{_ROUTE_PATH})$"
)


def _reject_noncanonical_route(route: str, source_table: str, tail: str) -> None:
    # Tên tuyến viết khác dạng chuẩn thành tuyến riêng lặng lẽ: hàng
    # `that` của `get /api/v1/suc-khoe` không khớp CONTROLLED_ONLY_ROUTES
    # nên health-check Caddy tính vào gate (7+7+6 lượt/3 ngày là ĐẠT
    # giả), hàng lệch dưới `GET  /api/v1/quan-tri/so-do` (hai dấu cách)
    # hay biến thể gần-chuẩn `GET /api/v1/quan-tri/so-do.` tách khỏi
    # chuỗi sạch của tên chuẩn nên gate vẫn ĐẠT, và CSV đối chiếu né
    # kiểm trùng tuyến bằng cách viết khác. Một lần xuất đúng chỉ có
    # tên chuẩn nên tên lạ là CSV hỏng/gộp sai nguồn — từ chối cả CSV
    # như cột lạ, không tự chuẩn hóa để đoán ý người xuất.
    pattern = _RE_ROUTE_SO_DO if source_table == "so_do_tuyen" else _RE_ROUTE
    if source_table == "so_do_tuyen" and route == "?":
        return  # cửa Rust không lấy được tên tuyến thì ghi `?` (so_do.rs)
    if not pattern.match(route):
        raise ValueError(
            f"Cột tuyen không phải tên tuyến chuẩn của cửa: {route!r} — "
            f"CSV {source_table} đếm hỏng, {tail}."
        )


def read_request_counts_csv(content: str) -> dict:
    """CSV xuất từ so_do_tuyen: cột tuyen,so_yeu_cau[,loi_5xx].

    Hàng trùng tuyến, hàng có số đếm mà trống `tuyen` và tiêu đề thiếu
    cột bắt buộc đều bị từ chối như CSV gate hỏng (ValueError, mã thoát
    2 ở main): `so_do_tuyen` khóa theo tuyến nên một lần xuất đúng không
    thể có hai hàng cùng tuyến — hàng sau ghi đè lặng lẽ số yêu cầu của
    hàng trước (dù nhỏ hơn hay lớn hơn) làm số đối chiếu sai mà không
    ai biết; hàng có số không tuyến bị bỏ lặng lẽ cũng vậy, còn thiếu
    hẳn cột bắt buộc mà trả dict rỗng thì trông như "chưa có yêu cầu
    nào". Cột `loi_5xx` tùy chọn nhưng đã có trong tiêu đề thì ô của nó
    cũng phải là số nguyên không âm không vượt `so_yeu_cau` (lỗi 5xx là
    tập con của yêu cầu cửa đếm): báo cáo chỉ in số yêu cầu nên ô
    `loi_5xx` hỏng (`bay`, `-1`, trống/cụt cột) hay lớn hơn tổng yêu cầu
    mà bị nuốt lặng lẽ thì CSV đã hỏng vẫn đối chiếu như lành. Cột lạ có
    tên ngoài khuôn `tuyen,so_yeu_cau[,loi_5xx]` cũng bị từ chối: giá
    trị dưới nó bị bỏ lặng lẽ như cột không tên (thứ tự cột vẫn tự do).
    Tên tuyến không phải dạng chuẩn của cửa (`get …`, thừa dấu cách,
    kèm truy vấn, biến thể gần-chuẩn `so-do.`/`so_do`) cũng bị từ chối:
    nó thành tuyến riêng và né kiểm trùng tuyến ở trên; `KHAC <mẫu>`,
    `<PHƯƠNG THỨC> ?`, `?` và khúc wildcard cuối `{*}` của tuyến tệp
    web là tên thật của cửa nên vẫn nhận. Ô đếm vượt trần bigint của
    cột `so_yeu_cau`/`loi_5xx` và lỗi cấu trúc CSV (trường quá giới
    hạn của bộ đọc) cũng bị từ chối: bản xuất thật không thể chứa
    chúng. Hàng trống thật cuối tệp vẫn bỏ qua.
    """
    fieldnames, rows = _csv_dict_reader(content)
    missing = [name for name in ("tuyen", "so_yeu_cau") if name not in fieldnames]
    if missing:
        raise ValueError(
            f"Hàng tiêu đề CSV so_do_tuyen thiếu cột bắt buộc: {missing!r} — "
            "CSV đếm hỏng, không đối chiếu từ dict rỗng."
        )
    _reject_unknown_columns(
        fieldnames, ("tuyen", "so_yeu_cau", "loi_5xx"), "so_do_tuyen",
        "không đối chiếu từ phần còn lại",
    )
    request_counts = {}
    for row in rows:
        _reject_extra_fields(row)
        route = (row.get("tuyen") or "").strip()
        if not route:
            if any(str(value).strip() for value in row.values() if value is not None):
                raise ValueError(
                    f"Hàng CSV so_do_tuyen có số đếm mà trống tuyen: {row!r} — "
                    "CSV đếm hỏng, không bỏ lặng lẽ để đối chiếu."
                )
            continue  # dòng trống cuối tệp xuất, không phải hàng đếm
        _reject_noncanonical_route(
            route, "so_do_tuyen", "không đối chiếu từ phần còn lại"
        )
        if route in request_counts:
            raise ValueError(
                f"Hàng CSV so_do_tuyen trùng tuyến: {route!r} — "
                "CSV xuất/gộp chồng nhau, không ghi đè số yêu cầu để đối chiếu."
            )
        requests = _non_negative_int(row.get("so_yeu_cau"), "so_yeu_cau")
        if "loi_5xx" in fieldnames:
            errors_5xx = _non_negative_int(row.get("loi_5xx"), "loi_5xx")
            if errors_5xx > requests:
                raise ValueError(
                    f"Cột loi_5xx ({errors_5xx}) lớn hơn so_yeu_cau ({requests}) ở tuyến {route!r} — "
                    "CSV đếm hỏng, không đối chiếu từ phần còn lại."
                )
        request_counts[route] = requests
    return request_counts


# Tuyến mà hàng nguồn `that` không phải lượt thật (health-check của Caddy 5 giây/lần):
# gate chỉ tính hàng `kiem_soat` cho các tuyến này.
CONTROLLED_ONLY_ROUTES = frozenset({"GET /api/v1/suc-khoe"})


def read_kt1_csv(content: str, today: date | None = None) -> dict:
    """CSV xuất từ kt1_so_ngay: tuyen,ngay,nguon,so_khop,so_lech,so_5xx.

    Trả {tuyen: {ngay: (so_khop, so_lech, so_5xx)}} đã gộp nguồn tính vào gate
    (suc-khoe bỏ hàng `that` — health-check; tuyến khác gộp cả hai nguồn).
    `today` tiêm được cho test; mặc định là hôm nay theo giờ Việt Nam.
    Ngày ở tương lai, tiêu đề trùng cột/thiếu cột bắt buộc/có cột lạ
    ngoài sáu cột khuôn xuất, hàng thừa cột, hàng có số đếm mà trống cả
    ba khóa, tên tuyến không phải dạng chuẩn của cửa (`get …` làm hàng
    `that` của suc-khoe né được nhánh bỏ health-check, `GET  …` và biến
    thể gần-chuẩn `so-do.` tách hàng lệch khỏi chuỗi sạch của tên
    chuẩn), ô đếm hỏng và hàng đếm
    bất khả (`so_5xx` vượt `so_khop + so_lech`, hay cả ba ô bằng 0 —
    bộ đếm chỉ tạo hàng khi có lượt so kết luận, ô đếm vượt trần
    bigint của cột đếm) và lỗi cấu trúc CSV (trường quá giới hạn của
    bộ đọc) kể cả ở hàng `that` của suc-khoe bị bỏ khỏi gate, đều bị
    từ chối như CSV hỏng khác (ValueError); chỉ hàng trống thật (mọi
    ô trống) mới bỏ qua.
    """
    if today is None:
        today = datetime.now(timezone(timedelta(hours=7))).date()
    fieldnames, rows = _csv_dict_reader(content)
    # Thiếu cột bắt buộc (kể cả tệp rỗng/tiêu đề sai hẳn) mà trả dict rỗng
    # thì trông như "chưa có lượt nào" thay vì CSV hỏng. Thiếu cả ba cột
    # khóa còn lọt qua khe hàng trống khóa dưới đây: hàng `20,5,0` dưới
    # tiêu đề chỉ có ba cột đếm bị nuốt mất 5 lượt lệch, gate ĐẠT giả từ
    # các hàng còn lại — đúng kiểu #1914 vừa chặn ở CSV đối chiếu.
    missing = [
        name
        for name in ("tuyen", "ngay", "nguon", "so_khop", "so_lech", "so_5xx")
        if name not in fieldnames
    ]
    if missing:
        raise ValueError(
            f"Hàng tiêu đề CSV kt1_so_ngay thiếu cột bắt buộc: {missing!r} — "
            "CSV đếm hỏng, không kết luận gate từ dict rỗng."
        )
    _reject_unknown_columns(
        fieldnames,
        ("tuyen", "ngay", "nguon", "so_khop", "so_lech", "so_5xx"),
        "kt1_so_ngay",
        "không kết luận gate từ phần còn lại",
    )
    by_route: dict = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    seen_keys = set()
    for row in rows:
        _reject_extra_fields(row)
        route = (row.get("tuyen") or "").strip()
        day = (row.get("ngay") or "").strip()
        source = (row.get("nguon") or "").strip()
        if not route and not day and not source:
            # Chỉ hàng trống thật mới là dòng trống cuối tệp xuất. Hàng
            # trống cả ba khóa mà ô đếm có số (`,,,20,5,0`) là hàng đếm
            # mất khóa: bỏ lặng lẽ sẽ nuốt 5 lượt lệch và gate có thể
            # ĐẠT giả từ các hàng còn lại.
            if any(
                str(row.get(name) or "").strip()
                for name in ("so_khop", "so_lech", "so_5xx")
            ):
                raise ValueError(
                    f"Hàng kt1_so_ngay có số đếm mà trống tuyen/ngay/nguon: {row!r} — "
                    "CSV đếm hỏng, không bỏ lặng lẽ để kết luận gate."
                )
            continue  # dòng trống cuối tệp xuất, không phải hàng đếm
        # Hàng hỏng/thiếu cột hoặc nguồn lạ phải từ chối cả CSV: bỏ lặng lẽ
        # một hàng lệch/5xx sẽ làm gate trông sạch hơn thực tế (#1073).
        if not route or not day:
            raise ValueError(f"Hàng kt1_so_ngay thiếu tuyen/ngay: {row!r}")
        _reject_noncanonical_route(
            route, "kt1_so_ngay", "không kết luận gate từ phần còn lại"
        )
        if source not in ("that", "kiem_soat"):
            raise ValueError(f"Cột nguon không phải that/kiem_soat: {source!r}")
        try:
            parsed_day = date.fromisoformat(day)
        except ValueError:
            raise ValueError(f"Cột ngay không phải ngày ISO (YYYY-MM-DD): {day!r}") from None
        # fromisoformat còn nhận dạng rút gọn/tuần ISO (20261217, 2026-W51-4):
        # cùng một ngày thật viết ba dạng thành ba khóa khác nhau, né kiểm
        # trùng khóa dưới đây và đếm một ngày thành ba ngày sạch (7+7+6 lượt
        # một ngày là gate ĐẠT giả). Postgres xuất cột date đúng YYYY-MM-DD
        # nên chỉ nhận dạng chuẩn đó, như ô đếm chỉ nhận chữ số thuần.
        if parsed_day.isoformat() != day:
            raise ValueError(f"Cột ngay không phải ngày ISO (YYYY-MM-DD): {day!r}")
        # Ngày tương lai không thể là lượt so đã xảy ra: ba hàng
        # 2099-01-01/02/03 với 7+7+6 lượt khớp sẽ thành ba ngày sạch và
        # gate ĐẠT giả mà chưa có lượt thật nào. Bộ đếm ghi ngày giờ Việt
        # Nam nên mốc so là hôm nay giờ Việt Nam, không theo múi giờ máy
        # chạy kịch bản. Kiểm trước cả hàng `that` của suc-khoe bị bỏ
        # khỏi gate: CSV đã hỏng thì không kết luận từ phần còn lại.
        if parsed_day > today:
            raise ValueError(
                f"Cột ngay ở tương lai: {day!r} > hôm nay {today.isoformat()} (giờ Việt Nam) — "
                "CSV đếm hỏng, không kết luận gate."
            )
        # Khóa chính của kt1_so_ngay là (tuyen, ngay, nguon) (migration 0010):
        # một CSV xuất đúng không thể có hai hàng cùng khóa. Hàng trùng là
        # xuất/gộp hai lượt chồng nhau — cộng dồn sẽ thổi phồng so_khop
        # (12 lượt xuất trùng thành 24, gate ĐẠT giả) nên từ chối cả CSV.
        # Hai nguồn that + kiem_soat cùng ngày vẫn là hai khóa khác nhau.
        key = (route, day, source)
        if key in seen_keys:
            raise ValueError(
                f"Hàng kt1_so_ngay trùng khóa (tuyen, ngay, nguon): {key!r} — "
                "CSV xuất/gộp chồng nhau, không cộng dồn để kết luận gate."
            )
        seen_keys.add(key)
        # Kiểm ô đếm trước khi bỏ hàng `that` của suc-khoe khỏi gate, như
        # kiểm trùng khóa/ngày tương lai/thừa cột ở trên: hàng health-check
        # có ô đếm hỏng (`bay`, `-1`, trống/cụt cột, `1_0`) mà bị nuốt
        # lặng lẽ thì CSV đã hỏng vẫn kết luận gate từ phần còn lại —
        # các hàng kiem_soat sạch đủ 20 lượt / 3 ngày là ĐẠT giả.
        counts = tuple(
            _non_negative_int(row.get(name), name)
            for name in ("so_khop", "so_lech", "so_5xx")
        )
        # Hàng đếm bất khả cũng là CSV hỏng, như loi_5xx vượt so_yeu_cau ở
        # CSV đối chiếu: mỗi lượt so có kết luận cộng đúng 1 vào so_khop
        # hoặc so_lech và tối đa 1 vào so_5xx (tinh_dem ở cửa Rust), hàng
        # chỉ được tạo bởi lượt kết luận đầu tiên — nên so_5xx không thể
        # vượt so_khop + so_lech và không hàng thật nào cả ba ô bằng 0.
        # Nhận lặng lẽ hàng `0,0,5` thì một ngày 5xx không thuộc lượt so
        # nào reset chuỗi sạch, hàng toàn 0 thì biến mất không dấu vết:
        # cả hai đều là dấu hiệu xuất/gộp sai nguồn mà gate vẫn kết luận
        # từ phần còn lại. Kiểm trước nhánh bỏ hàng `that` của suc-khoe
        # như ô đếm hỏng ở trên.
        if counts[2] > counts[0] + counts[1]:
            raise ValueError(
                f"Cột so_5xx ({counts[2]}) lớn hơn so_khop + so_lech "
                f"({counts[0]} + {counts[1]}) ở tuyến {route!r} ngày {day!r} — "
                "CSV đếm hỏng, không kết luận gate."
            )
        if counts[0] + counts[1] == 0:
            raise ValueError(
                f"Hàng kt1_so_ngay không có lượt so kết luận nào (so_khop = so_lech = 0) "
                f"ở tuyến {route!r} ngày {day!r} — CSV đếm hỏng, không kết luận gate."
            )
        if route in CONTROLLED_ONLY_ROUTES and source != "kiem_soat":
            continue
        cell = by_route[route][day]
        cell[0] += counts[0]
        cell[1] += counts[1]
        cell[2] += counts[2]
    return {t: {n: tuple(v) for n, v in sorted(day.items())} for t, day in by_route.items()}


def clean_streak(by_day: dict) -> list:
    """Chuỗi ngày sạch sau ngày lệch/5xx gần nhất: [(ngay, so_khop)].

    Một ngày có lệch làm lại từ đầu, không kết tội vĩnh viễn; ngày sạch
    phải có ít nhất một lượt khớp.
    """
    clean_days = []
    for day in sorted(by_day):
        matched, mismatches, errors_5xx = by_day[day]
        if mismatches > 0 or errors_5xx > 0:
            clean_days = []
        elif matched > 0:
            clean_days.append((day, matched))
    return clean_days


def gate_summary(kt1: dict | None) -> list:
    """Gate KT-1 dạng cấu trúc cho checking đọc máy (--json), không parse chữ.

    Mọi tuyến ứng viên (ALLOWED_ROUTES) đều có mặt kể cả khi chưa có hàng
    đếm (0 lượt); tuyến ngoài danh sách ứng viên có trong CSV xếp sau.
    Đạt gate đếm chưa phải lệnh bật rust — vẫn cần Walter chốt (#1073).
    """
    kt1 = kt1 or {}
    routes = list(ALLOWED_ROUTES) + sorted(r for r in kt1 if r not in ALLOWED_ROUTES)
    summary = []
    for route in routes:
        streak = clean_streak(kt1.get(route, {}))
        matched = sum(k for _, k in streak)
        summary.append({
            "route": route,
            "matched": matched,
            "clean_days": len(streak),
            "clean_from": streak[0][0] if streak else None,
            "clean_to": streak[-1][0] if streak else None,
            "required_runs": REQUIRED_RUNS,
            "required_days": REQUIRED_DAYS,
            "verdict": "dat" if matched >= REQUIRED_RUNS and len(streak) >= REQUIRED_DAYS else "chua_du",
        })
    return summary


def kt1_csv_verdict(by_day: dict) -> str:
    """Kết luận gate KT-1 từ bộ đếm kt1_so_ngay của một tuyến ({ngay: (khop, lech, 5xx)})."""
    clean_days = clean_streak(by_day)
    total_matched = sum(k for _, k in clean_days)
    if total_matched >= REQUIRED_RUNS and len(clean_days) >= REQUIRED_DAYS:
        return (
            f"ĐẠT gate đếm — {total_matched} lượt khớp / {len(clean_days)} ngày sạch "
            f"({clean_days[0][0]}…{clean_days[-1][0]}), 0 lệch, 0 5xx (vẫn cần Walter chốt trước khi thêm dòng rust)"
        )
    return (
        f"CHƯA ĐỦ — chuỗi sạch hiện tại {total_matched}/{REQUIRED_RUNS} lượt khớp, "
        f"{len(clean_days)}/{REQUIRED_DAYS} ngày (kể từ sau ngày lệch/5xx gần nhất)"
    )


def plan_controlled_runs(base_url: str, locality_id: int | None, runs_per_route: int) -> list:
    """Danh sách URL GET sẽ gọi; chặn cứng ngoài danh sách cho phép."""
    if not (base_url.startswith("https://") or base_url.startswith("http://127.0.0.1") or base_url.startswith("http://localhost")):
        raise ValueError("Gốc phải là https:// hoặc localhost — không gọi HTTP thuần ra ngoài.")
    if locality_id is not None and locality_id < 1:
        raise ValueError(f"ID địa bàn phải ≥ 1, không phải {locality_id} — tuyến cau-hinh sẽ gọi nhầm địa bàn.")
    if runs_per_route < 1 or runs_per_route > MAX_REQUESTS_PER_RUN:
        raise ValueError(f"Số lần mỗi tuyến phải trong 1..{MAX_REQUESTS_PER_RUN} (KT-1 cần trải ≥{REQUIRED_DAYS} ngày).")
    # Bốn tuyến KT-1 còn giữ `so` (#1073): su-kien lấy con trỏ xa trong tương lai + mot_lan để luồng đóng
    # ngay với thân rỗng ổn định (nội dung sự kiện thật đã so từng byte ở test cửa Rust); truy-van-cham
    # giới hạn 3 dòng cho nhẹ. Cả bốn đều chỉ đọc, Python vẫn trả lời ở chế độ `so`.
    paths = [
        "/api/v1/suc-khoe",
        "/api/v1/quan-tri/so-do",
        "/api/v1/quan-tri/truy-van-cham?gioi_han=3",
        "/api/v1/su-kien?tu=999999999&mot_lan=1",
    ]
    if locality_id is not None:
        paths.append(f"/api/v1/dia-ban/{locality_id}/vbdlis/cau-hinh")
    # Trần là tổng số yêu cầu của một lần chạy (không phải mỗi tuyến): dồn quá mức đã hứa thì từ chối.
    if len(paths) * runs_per_route > MAX_REQUESTS_PER_RUN:
        raise ValueError(
            f"Tổng {len(paths)} tuyến x {runs_per_route} lần vượt trần {MAX_REQUESTS_PER_RUN} yêu cầu/lần chạy; giảm --so-lan."
        )
    for d in paths:
        sample = "GET " + re.sub(r"/dia-ban/\d+/", "/dia-ban/{id}/", d.partition("?")[0])
        if sample not in ALLOWED_ROUTES:
            raise ValueError(f"Tuyến ngoài danh sách cho phép: {sample}")
    return [base_url.rstrip("/") + d for d in paths for _ in range(runs_per_route)]


def run_controlled(urls, cookie: str | None, opener=None, sleep=time.sleep) -> list:
    """Gọi lần lượt các GET trong kế hoạch; dừng ngay khi mã khác 200.

    Trả danh sách (url, mã). `opener` tiêm vào để test không gọi mạng thật.
    """
    if opener is None:
        def opener(request):  # pragma: no cover - đường mạng thật, test dùng bản giả
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.status
    results = []
    for i, url in enumerate(urls):
        if i:
            sleep(MIN_INTERVAL_SECONDS)
        request = urllib.request.Request(url, method="GET")
        request.add_header("X-Banin-KT1", "so-co-kiem-soat")
        if cookie:
            request.add_header("Cookie", cookie)
        try:
            status = opener(request)
        except urllib.error.HTTPError as error:
            # urlopen thật ném HTTPError cho 4xx/5xx thay vì trả mã: vẫn ghi mã rồi dừng như mã khác 200.
            status = error.code
        except (urllib.error.URLError, TimeoutError, OSError):
            status = 0  # không tới được máy chủ: dừng, không gọi tiếp các lượt còn lại
        results.append((url, status))
        if status != 200:
            break
    return results


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--nhat-ky", dest="log_path", metavar="NHAT_KY", help="Tệp nhật ký cửa (mặc định đọc stdin)")
    parser.add_argument("--so-do-csv", dest="request_counts_csv", metavar="SO_DO_CSV", help="Tệp CSV xuất từ so_do_tuyen để đối chiếu")
    parser.add_argument("--kt1-csv", dest="kt1_csv", metavar="KT1_CSV", help="Tệp CSV xuất từ kt1_so_ngay (tuyen,ngay,nguon,so_khop,so_lech,so_5xx) để kết luận gate")
    parser.add_argument("--json", dest="as_json", action="store_true", help="In gate KT-1 dạng JSON cho checking đọc máy (thay báo cáo chữ; vẫn cần --kt1-csv mới có số)")
    parser.add_argument("--tao-luot", dest="create_runs", action="store_true", help="In kế hoạch tạo lượt so có kiểm soát (chỉ GET cho phép)")
    parser.add_argument("--chay", dest="run", action="store_true", help="Gọi thật (cần thêm BANIN_KT1_CHOT=1 — Walter đã chốt)")
    parser.add_argument("--goc", dest="base_url", metavar="GOC", default="https://banin.id.vn", help="Gốc máy chủ")
    parser.add_argument("--dia-ban", dest="locality_id", metavar="LOCALITY", type=int, help="ID địa bàn cho tuyến cau-hinh VBDLIS")
    parser.add_argument("--so-lan", dest="runs_per_route", metavar="SO_LAN", type=int, default=2, help=f"Số lần mỗi tuyến (1..{MAX_REQUESTS_PER_RUN}; mặc định 2 để 5 tuyến vừa trần {MAX_REQUESTS_PER_RUN}/lần chạy)")
    args = parser.parse_args(argv)

    if args.create_runs:
        try:
            plan = plan_controlled_runs(args.base_url, args.locality_id, args.runs_per_route)
        except ValueError as error:
            print(f"Từ chối: {error}", file=sys.stderr)
            return 2
        print(f"Kế hoạch {len(plan)} yêu cầu GET (cách nhau ≥{MIN_INTERVAL_SECONDS:.0f}s, nhãn X-Banin-KT1):")
        for url in plan:
            print(f"  GET {url}")
        if not args.run:
            print("Dry-run: chưa gọi mạng. Gọi thật cần --chay và BANIN_KT1_CHOT=1 (Walter chốt, #1073).")
            return 0
        if os.environ.get("BANIN_KT1_CHOT") != "1":
            print("Từ chối gọi thật: chưa có BANIN_KT1_CHOT=1 (quyết định traffic so có kiểm soát của Walter, #1073).",
                  file=sys.stderr)
            return 2
        results = run_controlled(plan, os.environ.get("BANIN_KT1_COOKIE"))
        for url, status in results:
            print(f"  {status} GET {url}")
        return 0 if all(status == 200 for _, status in results) and len(results) == len(plan) else 1

    # --json chỉ cần CSV gate: không đọc nhật ký/stdin (checking chạy máy,
    # không phải chèn < /dev/null để khỏi treo chờ stdin).
    counts = None
    try:
        if not args.as_json:
            if args.log_path:
                with open(args.log_path, encoding="utf-8") as log_file:
                    counts = count_log(log_file)
            else:
                counts = count_log(sys.stdin)
        request_counts = None
        if args.request_counts_csv:
            with open(args.request_counts_csv, encoding="utf-8") as csv_file:
                request_counts = read_request_counts_csv(csv_file.read())
        kt1_counts = None
        if args.kt1_csv:
            with open(args.kt1_csv, encoding="utf-8") as csv_file:
                kt1_counts = read_kt1_csv(csv_file.read())
    except OSError as error:
        print(f"Không đọc được tệp đầu vào: {error} — kiểm tra đường dẫn rồi chạy lại, chưa kết luận gate.", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"Từ chối CSV: {error}", file=sys.stderr)
        return 2
    if args.as_json:
        print(json.dumps(gate_summary(kt1_counts), ensure_ascii=False, indent=2))
        return 0
    print(render_report(counts, request_counts, kt1_counts), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
