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
   cookie phiên từ biến môi trường `BANIN_KT1_COOKIE` (không in ra, không ghi
   vào tệp). Mỗi yêu cầu gắn header `X-Banin-KT1: so-co-kiem-soat` để phân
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
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from collections import defaultdict
from dataclasses import dataclass, field

# Tuyến đọc được phép tạo lượt so có kiểm soát. suc-khoe không cần đăng nhập
# (nhưng lượt tạo ra phải ghi nhãn kiểm soát, không tính là lượt thật);
# cau-hinh VBDLIS cần phiên có quyền xem ở địa bàn. Tuyến A1 chưa xác định
# đường dẫn đích danh trong #1073 nên cố ý không đưa vào — bổ sung khi rõ.
TUYEN_CHO_PHEP = (
    "GET /api/v1/suc-khoe",
    "GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh",
)

SO_LAN_TOI_DA = 10          # mỗi lần chạy; KT-1 cần ≥20 lượt trải ≥3 ngày, không dồn một lần
CACH_NHAU_TOI_THIEU = 2.0   # giây giữa hai yêu cầu
DIEU_KIEN_NGAY = 3
DIEU_KIEN_LUOT = 20

_RE_LECH = re.compile(r"^(\d{4}-\d{2}-\d{2})T[^ ]* .*cửa: LỆCH ([A-Z]+ [^:]+): (.*)$")
_RE_NHUONG = re.compile(r"^(\d{4}-\d{2}-\d{2})T[^ ]* .*cửa: ([A-Z]+ [^ ]+) nhường Python: (.*)$")
_RE_CHAM = re.compile(r"^(\d{4}-\d{2}-\d{2})T[^ ]* .*cửa: yêu cầu chậm \d+ ms · ([A-Z]+ [^ ]+) → (\d{3})")
_RE_CONG_TAC = re.compile(r"^(\d{4}-\d{2}-\d{2})T[^ ]* .*cửa: công tắc: (\d+) tuyến Rust, (\d+) chạy kèm để so, (\d+) về Python")


@dataclass
class ThongKeTuyen:
    lech: int = 0
    nhuong: int = 0
    loi_5xx_ghi_log: int = 0
    ngay_lech: set = field(default_factory=set)
    mau_lech: list = field(default_factory=list)


@dataclass
class KetQuaDem:
    theo_tuyen: dict = field(default_factory=lambda: defaultdict(ThongKeTuyen))
    cong_tac_cuoi: str = ""
    dong_dau: str = ""
    dong_cuoi: str = ""


def dem_nhat_ky(dong_list) -> KetQuaDem:
    """Đếm lệch / nhường / 5xx (chỉ phần cửa ghi nhật ký) theo tuyến mẫu ({id})."""
    kq = KetQuaDem()
    for dong in dong_list:
        dong = dong.rstrip("\n")
        if not dong:
            continue
        if not kq.dong_dau:
            kq.dong_dau = dong[:25]
        kq.dong_cuoi = dong[:25]
        if m := _RE_LECH.match(dong):
            ngay, tuyen, chi_tiet = m.groups()
            tk = kq.theo_tuyen[tuyen.strip()]
            tk.lech += 1
            tk.ngay_lech.add(ngay)
            if len(tk.mau_lech) < 3:
                tk.mau_lech.append(f"{ngay} {chi_tiet[:160]}")
        elif m := _RE_NHUONG.match(dong):
            kq.theo_tuyen[m.group(2).strip()].nhuong += 1
        elif m := _RE_CHAM.match(dong):
            if int(m.group(3)) >= 500:
                kq.theo_tuyen[m.group(2).strip()].loi_5xx_ghi_log += 1
        elif m := _RE_CONG_TAC.match(dong):
            kq.cong_tac_cuoi = (
                f"{m.group(1)}: {m.group(2)} tuyến Rust, {m.group(3)} chạy kèm để so, {m.group(4)} về Python"
            )
    return kq


def ket_luan_kt1(tk: ThongKeTuyen, so_luot_so_khop) -> str:
    """Kết luận gate KT-1 cho một tuyến.

    `so_luot_so_khop` là số lượt so khớp 0 lệch đã chứng minh được, hoặc None
    khi chưa có số của bộ đếm kt1_so_ngay (--kt1-csv; kết luận đầy đủ ở
    ket_luan_kt1_csv). Không suy diễn từ số yêu cầu: health-check và yêu cầu
    nhường Python đều không phải lượt so khớp.
    """
    if tk.lech > 0:
        return f"KHÔNG ĐẠT — còn {tk.lech} lượt LỆCH trong nhật ký"
    if tk.loi_5xx_ghi_log > 0:
        return f"KHÔNG ĐẠT — còn {tk.loi_5xx_ghi_log} lỗi 5xx ghi trong nhật ký"
    if so_luot_so_khop is None:
        return (
            "CHƯA ĐỦ BẰNG CHỨNG — 0 lệch trong nhật ký nhưng chưa có số bộ đếm kt1_so_ngay (--kt1-csv), "
            f"chưa chứng minh được ≥{DIEU_KIEN_LUOT} lượt / ≥{DIEU_KIEN_NGAY} ngày"
        )
    if so_luot_so_khop < DIEU_KIEN_LUOT:
        return f"CHƯA ĐỦ — mới {so_luot_so_khop}/{DIEU_KIEN_LUOT} lượt so khớp"
    return "ĐẠT phần lượt so (vẫn cần Walter chốt trước khi thêm dòng rust)"


def in_bao_cao(kq: KetQuaDem, so_do: dict | None = None, kt1: dict | None = None) -> str:
    ra = io.StringIO()
    print(f"Nhật ký cửa: {kq.dong_dau} … {kq.dong_cuoi}", file=ra)
    if kq.cong_tac_cuoi:
        print(f"Công tắc gần nhất: {kq.cong_tac_cuoi}", file=ra)
    print("Lưu ý: nhật ký chỉ ghi LỆCH/nhường/yêu cầu chậm; lượt khớp lấy từ kt1_so_ngay (--kt1-csv).", file=ra)
    if kt1 is not None:
        print("Bộ đếm kt1_so_ngay (gate KT-1 theo chuỗi ngày sạch; suc-khoe chỉ tính nguồn kiem_soat):", file=ra)
        for tuyen in sorted(kt1):
            print(f"  {tuyen}: {ket_luan_kt1_csv(kt1[tuyen])}", file=ra)
        for tuyen in TUYEN_CHO_PHEP:
            if tuyen not in kt1:
                print(f"  {tuyen}: CHƯA ĐỦ — chưa có hàng nào trong kt1_so_ngay (0/{DIEU_KIEN_LUOT} lượt, 0/{DIEU_KIEN_NGAY} ngày)", file=ra)
    if so_do:
        print("Số yêu cầu so_do_tuyen (từ lần cửa khởi động gần nhất, KHÔNG phải số lượt so khớp):", file=ra)
        for tuyen in sorted(so_do):
            print(f"  {tuyen}: {so_do[tuyen]}", file=ra)
    print(f"{'Tuyến':55} {'Lệch':>5} {'Nhường':>7} {'5xx log':>8}  Kết luận KT-1", file=ra)
    for tuyen in sorted(kq.theo_tuyen, key=lambda t: -kq.theo_tuyen[t].lech):
        tk = kq.theo_tuyen[tuyen]
        ket_luan = ket_luan_kt1_csv(kt1[tuyen]) if kt1 and tuyen in kt1 else ket_luan_kt1(tk, None)
        print(f"{tuyen:55} {tk.lech:>5} {tk.nhuong:>7} {tk.loi_5xx_ghi_log:>8}  {ket_luan}", file=ra)
        for mau in tk.mau_lech:
            print(f"    mẫu lệch: {mau}", file=ra)
    return ra.getvalue()


def _so_khong_am(gia_tri, cot: str) -> int:
    try:
        so = int(gia_tri or 0)
    except (TypeError, ValueError):
        raise ValueError(f"Cột {cot} không phải số nguyên: {gia_tri!r}") from None
    if so < 0:
        raise ValueError(f"Cột {cot} âm ({so}) — CSV đếm hỏng, không kết luận gate từ số âm.")
    return so


def doc_so_do_csv(noi_dung: str) -> dict:
    """CSV xuất từ so_do_tuyen: cột tuyen,so_yeu_cau[,loi_5xx]."""
    so_do = {}
    for hang in csv.DictReader(io.StringIO(noi_dung)):
        tuyen = (hang.get("tuyen") or "").strip()
        if tuyen:
            so_do[tuyen] = _so_khong_am(hang.get("so_yeu_cau"), "so_yeu_cau")
    return so_do


# Tuyến mà hàng nguồn `that` không phải lượt thật (health-check của Caddy 5 giây/lần):
# gate chỉ tính hàng `kiem_soat` cho các tuyến này.
TUYEN_CHI_KIEM_SOAT = frozenset({"GET /api/v1/suc-khoe"})


def doc_kt1_csv(noi_dung: str) -> dict:
    """CSV xuất từ kt1_so_ngay: tuyen,ngay,nguon,so_khop,so_lech,so_5xx.

    Trả {tuyen: {ngay: (so_khop, so_lech, so_5xx)}} đã gộp nguồn tính vào gate
    (suc-khoe bỏ hàng `that` — health-check; tuyến khác gộp cả hai nguồn).
    """
    theo_tuyen: dict = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    for hang in csv.DictReader(io.StringIO(noi_dung)):
        tuyen = (hang.get("tuyen") or "").strip()
        ngay = (hang.get("ngay") or "").strip()
        nguon = (hang.get("nguon") or "").strip()
        if not tuyen or not ngay or nguon not in ("that", "kiem_soat"):
            continue
        try:
            date.fromisoformat(ngay)
        except ValueError:
            raise ValueError(f"Cột ngay không phải ngày ISO (YYYY-MM-DD): {ngay!r}") from None
        if tuyen in TUYEN_CHI_KIEM_SOAT and nguon != "kiem_soat":
            continue
        o = theo_tuyen[tuyen][ngay]
        o[0] += _so_khong_am(hang.get("so_khop"), "so_khop")
        o[1] += _so_khong_am(hang.get("so_lech"), "so_lech")
        o[2] += _so_khong_am(hang.get("so_5xx"), "so_5xx")
    return {t: {n: tuple(v) for n, v in sorted(ngay.items())} for t, ngay in theo_tuyen.items()}


def ket_luan_kt1_csv(theo_ngay: dict) -> str:
    """Kết luận gate KT-1 từ bộ đếm kt1_so_ngay của một tuyến ({ngay: (khop, lech, 5xx)}).

    Chỉ tính chuỗi ngày sạch SAU ngày lệch/5xx gần nhất: một ngày có lệch làm lại
    từ đầu, không kết tội vĩnh viễn; ngày sạch phải có ít nhất một lượt khớp.
    """
    ngay_sach = []
    for ngay in sorted(theo_ngay):
        khop, lech, loi_5xx = theo_ngay[ngay]
        if lech > 0 or loi_5xx > 0:
            ngay_sach = []
        elif khop > 0:
            ngay_sach.append((ngay, khop))
    tong_khop = sum(k for _, k in ngay_sach)
    if tong_khop >= DIEU_KIEN_LUOT and len(ngay_sach) >= DIEU_KIEN_NGAY:
        return (
            f"ĐẠT gate đếm — {tong_khop} lượt khớp / {len(ngay_sach)} ngày sạch "
            f"({ngay_sach[0][0]}…{ngay_sach[-1][0]}), 0 lệch, 0 5xx (vẫn cần Walter chốt trước khi thêm dòng rust)"
        )
    return (
        f"CHƯA ĐỦ — chuỗi sạch hiện tại {tong_khop}/{DIEU_KIEN_LUOT} lượt khớp, "
        f"{len(ngay_sach)}/{DIEU_KIEN_NGAY} ngày (kể từ sau ngày lệch/5xx gần nhất)"
    )


def ke_hoach_tao_luot(goc: str, dia_ban: int | None, so_lan: int) -> list:
    """Danh sách URL GET sẽ gọi; chặn cứng ngoài danh sách cho phép."""
    if not (goc.startswith("https://") or goc.startswith("http://127.0.0.1") or goc.startswith("http://localhost")):
        raise ValueError("Gốc phải là https:// hoặc localhost — không gọi HTTP thuần ra ngoài.")
    if so_lan < 1 or so_lan > SO_LAN_TOI_DA:
        raise ValueError(f"Số lần mỗi tuyến phải trong 1..{SO_LAN_TOI_DA} (KT-1 cần trải ≥{DIEU_KIEN_NGAY} ngày).")
    duong = ["/api/v1/suc-khoe"]
    if dia_ban is not None:
        duong.append(f"/api/v1/dia-ban/{dia_ban}/vbdlis/cau-hinh")
    # Trần là tổng số yêu cầu của một lần chạy (không phải mỗi tuyến): 2 tuyến x 10 = 20 là dồn quá mức đã hứa.
    if len(duong) * so_lan > SO_LAN_TOI_DA:
        raise ValueError(
            f"Tổng {len(duong)} tuyến x {so_lan} lần vượt trần {SO_LAN_TOI_DA} yêu cầu/lần chạy; giảm --so-lan."
        )
    for d in duong:
        mau = "GET " + re.sub(r"/dia-ban/\d+/", "/dia-ban/{id}/", d)
        if mau not in TUYEN_CHO_PHEP:
            raise ValueError(f"Tuyến ngoài danh sách cho phép: {mau}")
    return [goc.rstrip("/") + d for d in duong for _ in range(so_lan)]


def chay_tao_luot(url_list, cookie: str | None, mo_url=None, ngu=time.sleep) -> list:
    """Gọi lần lượt các GET trong kế hoạch; dừng ngay khi mã khác 200.

    Trả danh sách (url, mã). `mo_url` tiêm vào để test không gọi mạng thật.
    """
    if mo_url is None:
        def mo_url(yeu_cau):  # pragma: no cover - đường mạng thật, test dùng bản giả
            with urllib.request.urlopen(yeu_cau, timeout=15) as dap:
                return dap.status
    ket_qua = []
    for i, url in enumerate(url_list):
        if i:
            ngu(CACH_NHAU_TOI_THIEU)
        yeu_cau = urllib.request.Request(url, method="GET")
        yeu_cau.add_header("X-Banin-KT1", "so-co-kiem-soat")
        if cookie:
            yeu_cau.add_header("Cookie", cookie)
        try:
            ma = mo_url(yeu_cau)
        except urllib.error.HTTPError as loi:
            # urlopen thật ném HTTPError cho 4xx/5xx thay vì trả mã: vẫn ghi mã rồi dừng như mã khác 200.
            ma = loi.code
        except (urllib.error.URLError, TimeoutError, OSError):
            ma = 0  # không tới được máy chủ: dừng, không gọi tiếp các lượt còn lại
        ket_qua.append((url, ma))
        if ma != 200:
            break
    return ket_qua


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--nhat-ky", help="Tệp nhật ký cửa (mặc định đọc stdin)")
    p.add_argument("--so-do-csv", help="Tệp CSV xuất từ so_do_tuyen để đối chiếu")
    p.add_argument("--kt1-csv", help="Tệp CSV xuất từ kt1_so_ngay (tuyen,ngay,nguon,so_khop,so_lech,so_5xx) để kết luận gate")
    p.add_argument("--tao-luot", action="store_true", help="In kế hoạch tạo lượt so có kiểm soát (chỉ GET cho phép)")
    p.add_argument("--chay", action="store_true", help="Gọi thật (cần thêm BANIN_KT1_CHOT=1 — Walter đã chốt)")
    p.add_argument("--goc", default="https://banin.id.vn", help="Gốc máy chủ")
    p.add_argument("--dia-ban", type=int, help="ID địa bàn cho tuyến cau-hinh VBDLIS")
    p.add_argument("--so-lan", type=int, default=5, help=f"Số lần mỗi tuyến (1..{SO_LAN_TOI_DA})")
    a = p.parse_args(argv)

    if a.tao_luot:
        try:
            ke_hoach = ke_hoach_tao_luot(a.goc, a.dia_ban, a.so_lan)
        except ValueError as loi:
            print(f"Từ chối: {loi}", file=sys.stderr)
            return 2
        print(f"Kế hoạch {len(ke_hoach)} yêu cầu GET (cách nhau ≥{CACH_NHAU_TOI_THIEU:.0f}s, nhãn X-Banin-KT1):")
        for url in ke_hoach:
            print(f"  GET {url}")
        if not a.chay:
            print("Dry-run: chưa gọi mạng. Gọi thật cần --chay và BANIN_KT1_CHOT=1 (Walter chốt, #1073).")
            return 0
        if os.environ.get("BANIN_KT1_CHOT") != "1":
            print("Từ chối gọi thật: chưa có BANIN_KT1_CHOT=1 (quyết định traffic so có kiểm soát của Walter, #1073).",
                  file=sys.stderr)
            return 2
        ket_qua = chay_tao_luot(ke_hoach, os.environ.get("BANIN_KT1_COOKIE"))
        for url, ma in ket_qua:
            print(f"  {ma} GET {url}")
        return 0 if all(ma == 200 for _, ma in ket_qua) and len(ket_qua) == len(ke_hoach) else 1

    dong_list = open(a.nhat_ky, encoding="utf-8") if a.nhat_ky else sys.stdin
    kq = dem_nhat_ky(dong_list)
    try:
        so_do = doc_so_do_csv(open(a.so_do_csv, encoding="utf-8").read()) if a.so_do_csv else None
        kt1 = doc_kt1_csv(open(a.kt1_csv, encoding="utf-8").read()) if a.kt1_csv else None
    except ValueError as loi:
        print(f"Từ chối CSV: {loi}", file=sys.stderr)
        return 2
    print(in_bao_cao(kq, so_do, kt1), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
