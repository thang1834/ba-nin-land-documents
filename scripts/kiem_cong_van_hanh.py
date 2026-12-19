"""Kiểm cổng vận hành còn lại của #1072 / #1074 / #1075 / #1076 / #1077 / #1078 / #1081 — CHẠY KHÔ, chỉ đọc, không bật gì.

Gom các mục mã đã xong nhưng còn chờ máy chủ thật / số đo thật / người quản trị
(PC-1, PC-2, BM-3, BM-13, VH-9, KT-5, PC-8, CN-8, BM-10, PaddleOCR-VL-1.8 hoãn,
cộng cổng deploy/D2 #1072, GĐ5 máy thợ #1074, việc máy thật #1075, kho Drive
dấu chết/timer #1078 và điều kiện kích hoạt backlog #1081)
thành một báo cáo cổng (gate) trước khi đưa lên: mục nào đã đạt, mục nào chờ
người, mục nào chưa đạt. Script này KHÔNG chạm máy chủ thật, KHÔNG bật hạn lưu
hay timer, KHÔNG sinh / đặt khóa mã hóa, KHÔNG in giá trị bí mật — tệp env chỉ
đọc ba công tắc không bí mật (TRUNG_TAM_HAN_LUU, TRUNG_TAM_NEN_HANG_VIEC,
BANIN_LICH_RUST) và sự có mặt / dạng của SAO_LUU_VAN_TAY (không in vân tay).

Trạng thái máy chủ thật không suy đoán từ kho mã: người vận hành khai qua tệp
JSON --trang-thai (chỉ boolean / ngày / danh sách tên timer, không bí mật), ví dụ:
  {"pg_stat_statements": true, "timer_bat": ["banin-bao-cao-ngay.timer"],
   "dien_tap_khoi_phuc": "2026-12-20", "van_ban_cho_phep_llm": false,
   "so_do_ty_le_sua": false, "nguong_cn8_chot": false,
   "model_nho_9router": false, "dai_cat_lap_lai": false,
   "commit_deploy": "cb05596", "kiem_tong_xanh_commit": "cb05596",
   "walter_chot_deploy": false, "d2_chu_thu_duyet": false, "d2_diff_duyet": false,
   "gd5_hoan_tat": false, "may_that": {"cn6": false, "microstation": false,
   "cai_tu_chay": false, "vh8_khoa_ky": false, "tho_cap_nhat": false},
   "kho_timer": "disabled", "kho_dau_chet": null, "kho_xoa_da_duyet": false,
   "backlog_kich_hoat": []}
Commit trong tệp trạng thái chỉ là mã ngắn công khai của kho; script không tự
chạy Kiểm tổng, không deploy, không ghi Drive/sheet, không xóa dấu chết và
không bật timer kho Drive — các mục đó chỉ đối chiếu khai báo với cổng đã chốt.
Thiếu tệp đó thì các mục cần máy chủ thật báo "cho_nguoi" kèm việc tay còn lại,
không báo đạt. Cách dùng đầy đủ: docs/quan-tri-may-chu.md mục 9.
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

# Công tắc env được phép in giá trị (không bí mật); mọi khóa khác chỉ xét có/không.
CONG_TAC_IN_DUOC = ("TRUNG_TAM_HAN_LUU", "TRUNG_TAM_NEN_HANG_VIEC", "BANIN_LICH_RUST")
TIMER_LICH_NEN = ("banin-bao-cao-ngay.timer", "banin-so-theo-doi-sheet.timer",
                  "banin-phan-loai-sheet.timer")
MA_MUC = ("PC-1", "PC-2", "BM-3", "BM-13", "VH-9", "KT-5",
          "PC-8", "CN-8", "BM-10", "PADDLEOCR",
          "1072", "1072-D2", "1074", "1075", "1078", "1081")
# Việc máy thật #1075: khóa khai trong "may_that" -> nhãn việc tay còn lại.
MAY_THAT = (("cn6", "CN-6 nghiệm thu Chia/Gộp, chụp iPhone, phiếu viết tay, đổi tên GCN, cắt/làm rõ PDF"),
            ("microstation", "đọc bản đồ trên máy có MicroStation thật"),
            ("cai_tu_chay", "máy quản trị git pull + cai-tu-chay, KT-7 BitLocker/kéo sao lưu/lịch 01:30"),
            ("vh8_khoa_ky", "VH-8 sinh khóa ký máy thợ, cất khóa bí mật ngoại tuyến, phát bộ đầu có chữ ký"),
            ("tho_cap_nhat", "cập nhật các máy thợ + thử tự cập nhật nhị phân trên máy thợ thật"))
# Backlog #1081: chỉ làm khi điều kiện kích hoạt thật xuất hiện (khai trong
# "backlog_kich_hoat"); chưa kích hoạt thì "hoan", không coi là chưa đạt.
BACKLOG = ("KT-11", "PC-3", "PC-9", "PC-10", "GD6-GO-PYTHON")


def _doc(goc, duong):
    p = Path(goc) / duong
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


def doc_env(cac_tep):
    """{khóa: giá trị} từ các tệp env (dòng KEY=VAL, bỏ # và export). Chỉ giữ
    công tắc in được + SAO_LUU_VAN_TAY (xét dạng, không in); khóa khác bỏ hẳn
    để không lỡ tay in bí mật qua báo cáo."""
    out = {}
    for tep in cac_tep or []:
        for dong in Path(tep).read_text(encoding="utf-8", errors="replace").splitlines():
            dong = dong.strip()
            if not dong or dong.startswith("#") or "=" not in dong:
                continue
            khoa, _, gia = dong.removeprefix("export ").partition("=")
            khoa = khoa.strip()
            if khoa in CONG_TAC_IN_DUOC or khoa == "SAO_LUU_VAN_TAY":
                out[khoa] = gia.strip().strip("'\"")
    return out


def _muc(ma, trang_thai, chi_tiet, viec_tay=""):
    return {"ma": ma, "trang_thai": trang_thai, "chi_tiet": chi_tiet, "viec_tay": viec_tay}


def kiem(goc, env=None, trang_thai=None, hom_nay=None):
    """Báo cáo cổng: [{ma, trang_thai, chi_tiet, viec_tay}]. trang_thai thuộc
    dat / cho_nguoi / chua_dat / loi / hoan. Chỉ đọc tệp dưới goc."""
    env = env or {}
    tt = trang_thai or {}
    hom_nay = hom_nay or date.today()
    bang_viec = _doc(goc, "docs/bang-viec.md")
    quan_tri = _doc(goc, "docs/quan-tri-may-chu.md")
    bao_mat = _doc(goc, "docs/bao-mat-luu-tru.md")
    so_tay = _doc(goc, "docs/so-tay-su-co.md")
    cai = _doc(goc, "trung_tam/trien_khai/cai_van_hanh.sh")
    config = _doc(goc, "scripts/config.py")
    out = []

    # PC-1 pg_stat_statements: hướng dẫn phải có trong sổ quản trị; bật thật là việc máy chủ.
    co_huong_dan = "CREATE EXTENSION" in quan_tri and "pg_stat_statements" in quan_tri
    if not co_huong_dan:
        out.append(_muc("PC-1", "chua_dat", "thiếu hướng dẫn bật pg_stat_statements trong docs/quan-tri-may-chu.md"))
    elif tt.get("pg_stat_statements") is True:
        out.append(_muc("PC-1", "dat", "đã khai pg_stat_statements bật trên máy chủ thật; kiem-tra đọc top truy vấn + so_do_tuyen"))
    else:
        out.append(_muc("PC-1", "cho_nguoi", "hướng dẫn đã có, chưa khai đã bật trên máy chủ thật",
                        "lúc deploy: shared_preload_libraries + khởi động lại PostgreSQL vài giây + CREATE EXTENSION, rồi khai pg_stat_statements=true"))

    # PC-2 khóa mã hóa sao lưu: chỉ xét vân tay có mặt + đúng dạng, không in, không đặt khóa.
    van_tay = env.get("SAO_LUU_VAN_TAY", "")
    if van_tay and not re.fullmatch(r"[0-9A-Za-z]{4}(-[0-9A-Za-z]{4}){3}", van_tay):
        out.append(_muc("PC-2", "loi", "SAO_LUU_VAN_TAY có mặt nhưng sai dạng xxxx-xxxx-xxxx-xxxx (không in giá trị)"))
    elif van_tay and "SAO_LUU_VAN_TAY" in cai:
        out.append(_muc("PC-2", "dat", "SAO_LUU_VAN_TAY đã ghi đúng dạng (không in giá trị); còn kiểm sao-luu + khoi-phuc thử trên máy chủ"))
    else:
        out.append(_muc("PC-2", "cho_nguoi", "chưa thấy SAO_LUU_VAN_TAY trong tệp env được đưa vào kiểm",
                        "sinh khóa trên Oracle khi deploy, cất bản sao ở máy quản trị, ghi SAO_LUU_VAN_TAY, chạy sao-luu + khoi-phuc --thu với bản đã mã hóa"))

    # BM-3 cách ly CI: (a) script tài khoản riêng; (b) action ghim SHA hay thẻ;
    # (c) npm ci không chạy script cài đặt; (e) máy chạy tự quản không nhận PR từ
    # fork (workflow máy GitHub có pull_request thì không hở máy chính) và
    # pull_request_target không checkout mã của PR. (d) chặn đẩy bí mật là cài đặt
    # GitHub của kho, không thấy được từ kho — việc tay, ghi ở docs/bang-viec.md.
    wf = Path(goc) / ".github" / "workflows"
    tep_wf = {p.name: p.read_text(encoding="utf-8", errors="replace")
              for p in sorted(wf.glob("*.yml"))} if wf.is_dir() else {}
    noi_wf = "\n".join(tep_wf.values())
    ghim_the = sorted(set(re.findall(r"uses:\s*([\w./-]+@(?![0-9a-f]{40}\b)[\w.-]+)", noi_wf)))
    npm_ci = [d.strip() for d in noi_wf.splitlines()
              if "npm ci" in d and not d.strip().startswith("#")]
    npm_khong_chan = [d for d in npm_ci if "ignore-scripts" not in d]
    pkg = _doc(goc, "ui/web/package.json")
    co_allow = '"allowScripts"' in pkg
    co_cach_ly = (Path(goc) / "scripts/ci/cach_ly_may_chay.ps1").is_file()
    chan_fork = "github.event.pull_request.head.repo.full_name == github.repository"
    ho_fork = [ten for ten, noi in tep_wf.items()
               if re.search(r"^\s*pull_request\s*:", noi, re.M)
               and "self-hosted" in noi and chan_fork not in noi]
    ho_target = [ten for ten, noi in tep_wf.items()
                 if re.search(r"^\s*pull_request_target\s*:", noi, re.M)
                 and "actions/checkout" in noi]
    chi = []
    if ghim_the:
        chi.append("action còn ghim theo thẻ, chưa khóa SHA: " + ", ".join(ghim_the))
    if npm_khong_chan:
        chi.append("npm ci chưa kèm ignore-scripts" + (" (đã có allowScripts trong ui/web/package.json)" if co_allow else " và chưa có allowScripts"))
    if ho_fork:
        chi.append("workflow máy chạy tự quản nhận PR từ fork (thiếu điều kiện chặn fork): "
                   + ", ".join(ho_fork))
    if ho_target:
        chi.append("workflow pull_request_target có checkout mã PR: " + ", ".join(ho_target))
    if not co_cach_ly:
        chi.append("thiếu scripts/ci/cach_ly_may_chay.ps1")
    if chi:
        out.append(_muc("BM-3", "chua_dat", "; ".join(chi),
                        "Walter chạy cach_ly_may_chay.ps1 quyền quản trị (xem trước -WhatIf) + một lượt CI kiểm cách ly; điểm hở trên sửa trong workflow/test cấu hình"))
    else:
        out.append(_muc("BM-3", "cho_nguoi", "phần mã (b)(c)(e) không còn điểm hở thấy được từ kho",
                        "Walter chạy cach_ly_may_chay.ps1 quyền quản trị (xem trước -WhatIf) + một lượt CI kiểm cách ly; (d) chặn đẩy bí mật kiểm ở Settings của kho"))

    # BM-13 hạn lưu: mặc định tắt / thử là an toàn; bật thật phải qua lượt thử trước.
    han = (env.get("TRUNG_TAM_HAN_LUU") or "tat").lower()
    if han not in ("tat", "thu", "bat"):
        out.append(_muc("BM-13", "loi", f"TRUNG_TAM_HAN_LUU={han!r} không thuộc tat/thu/bat — tính như tắt"))
    elif han == "bat":
        out.append(_muc("BM-13", "dat", "TRUNG_TAM_HAN_LUU=bat (Drive giữ tất cả theo chốt); đối chiếu lượt thử trước khi bật trong nhật ký vận hành"))
    elif han == "thu":
        out.append(_muc("BM-13", "cho_nguoi", "TRUNG_TAM_HAN_LUU=thu — đang chạy thử, chưa xóa thật",
                        "xem kết quả lượt thử, rồi mới chuyển bat trên Oracle + máy quản trị"))
    else:
        out.append(_muc("BM-13", "cho_nguoi", "TRUNG_TAM_HAN_LUU=tat (mặc định an toàn, chưa bật)",
                        "chuyển thu, kiểm lượt chạy thử, rồi mới bat; Drive giữ tất cả"))

    # VH-9 diễn tập khôi phục mỗi quý: ngày khai trong --trang-thai hoặc dòng ngày trong sổ tay.
    ngay = tt.get("dien_tap_khoi_phuc") or ""
    m = re.search(r"\|\s*(\d{4}-\d{2}-\d{2})\s*\|", so_tay.split("Diễn tập mỗi quý")[-1]) if so_tay else None
    if not ngay and m:
        ngay = m.group(1)
    try:
        ngay_dt = date.fromisoformat(ngay) if ngay else None
    except ValueError:
        ngay_dt = None
    if ngay_dt and 0 <= (hom_nay - ngay_dt).days <= 92:
        out.append(_muc("VH-9", "dat", f"diễn tập khôi phục gần nhất {ngay_dt.isoformat()} (trong một quý)"))
    elif ngay_dt:
        out.append(_muc("VH-9", "chua_dat", f"diễn tập gần nhất {ngay_dt.isoformat()} đã quá một quý",
                        "diễn tập khôi phục lên máy mới, ghi kết quả vào sổ tay sự cố"))
    else:
        out.append(_muc("VH-9", "cho_nguoi", "chưa có ngày diễn tập khôi phục lên máy mới trong sổ tay / tệp trạng thái",
                        "diễn tập mỗi quý lên máy mới, ghi ngày + kết quả vào bảng Diễn tập mỗi quý"))

    # KT-5 timer nền: cai_van_hanh.sh chỉ sinh unit, không tự bật ba timer lịch nền.
    # hai timer Sheet sinh qua vòng lặp `for lv in so-theo-doi-sheet …` nên xét tên việc, không xét tên unit đầy đủ
    sinh_du = all(t.removeprefix("banin-").removesuffix(".timer") in cai for t in TIMER_LICH_NEN)
    dong_bat = [d for d in cai.splitlines() if "systemctl enable" in d]
    tu_bat = [t for t in TIMER_LICH_NEN if any(t in d for d in dong_bat)]
    timer_bat = set(tt.get("timer_bat") or [])
    nen = env.get("TRUNG_TAM_NEN_HANG_VIEC") or ""
    if tu_bat:
        out.append(_muc("KT-5", "loi", "cai_van_hanh.sh tự bật timer lịch nền: " + ", ".join(tu_bat) + " — phải để người vận hành bật"))
    elif not sinh_du:
        out.append(_muc("KT-5", "chua_dat", "cai_van_hanh.sh chưa sinh đủ ba timer lịch nền"))
    elif set(TIMER_LICH_NEN) <= timer_bat and nen == "1":
        out.append(_muc("KT-5", "dat", "ba timer lịch nền đã khai bật + TRUNG_TAM_NEN_HANG_VIEC=1"))
    else:
        thieu = [t for t in TIMER_LICH_NEN if t not in timer_bat]
        out.append(_muc("KT-5", "cho_nguoi",
                        "unit đã sinh, deploy không tự bật; chưa khai bật: " + (", ".join(thieu) or "đủ timer")
                        + f"; TRUNG_TAM_NEN_HANG_VIEC={nen or '(chưa đặt)'}",
                        "trên máy chủ thật: bật ba timer + TRUNG_TAM_NEN_HANG_VIEC=1; lịch 23:00 Rust bật riêng khi sẵn sàng (mặc định tắt)"))

    # PC-8: ba cờ bước hai phải tắt cho tới khi có số đo thật đạt ngưỡng chốt.
    # Xét cả hai bản: hằng Python (scripts/config.py) và hằng Rust cùng tên
    # (rust/crates/banin/src/buoc_4/trang.rs) — bật ở bản nào cũng là bật sớm.
    trang_rs = _doc(goc, "rust/crates/banin/src/buoc_4/trang.rs")

    def _bat_py(ten):
        return bool(re.search(rf"^{ten}\s*=\s*True\b", config, re.M))

    def _bat_rs(ten, noi):
        return bool(re.search(rf"\bconst\s+{ten}\s*:\s*bool\s*=\s*true\b", noi))

    def _model_nho_py():
        # nháy đơn hay nháy kép; khai lại dòng sau vẫn xét (bất kỳ dòng nào có tên)
        return any(v.strip() for v in re.findall(
            r"""^LLM_MODEL_NHO\s*=\s*(?:'([^']*)'|"([^"]*)")""", config, re.M)
            for v in v)

    def _model_nho_rs():
        return any(v.strip() for v in re.findall(
            r"""\bconst\s+LLM_MODEL_NHO\s*:\s*&str\s*=\s*"([^"]*)\"""", trang_rs))

    co_bat = []
    if _bat_py("LLM_NHO_DEM_PROMPT") or _bat_rs("LLM_NHO_DEM_PROMPT", trang_rs):
        co_bat.append("LLM_NHO_DEM_PROMPT (a) — đo thật không trúng nhớ đệm, không bật")
    if (_bat_py("LLM_CAT_VUNG_VIET_TAY") or _bat_rs("LLM_CAT_VUNG_VIET_TAY", trang_rs)) \
            and tt.get("dai_cat_lap_lai") is not True:
        co_bat.append("LLM_CAT_VUNG_VIET_TAY (c) bật trước lượt lặp lại trên hồ sơ thật")
    if (_model_nho_py() or _model_nho_rs()) and tt.get("model_nho_9router") is not True:
        co_bat.append("LLM_MODEL_NHO (b) đặt trước khi đo model nhỏ cùng nhà cung cấp trong 9router")
    # Thiếu hằng (file bị đổi tên / hằng bị xóa) không được báo "đang tắt":
    # không thấy cờ thì cổng chưa xét được, như BM-10 thiếu một bản (#1077).
    thieu_co = [ten for ten in ("LLM_NHO_DEM_PROMPT", "LLM_CAT_VUNG_VIET_TAY", "LLM_MODEL_NHO")
                if not re.search(rf"^{ten}\s*=", config, re.M)
                or not re.search(rf"\bconst\s+{ten}\s*:", trang_rs)]
    if co_bat:
        out.append(_muc("PC-8", "loi", "; ".join(co_bat) + " (xét cả hằng Python lẫn Rust trang.rs)"))
    elif thieu_co:
        out.append(_muc("PC-8", "chua_dat",
                        "không thấy hằng cờ ở một trong hai bản Python/Rust: " + ", ".join(thieu_co)
                        + " — chưa kết luận được cờ đang tắt",
                        "khai lại đủ ba hằng ở scripts/config.py và rust/crates/banin/src/buoc_4/trang.rs rồi kiểm lại"))
    else:
        out.append(_muc("PC-8", "cho_nguoi", "ba cờ bước hai đang tắt đúng chốt ở cả hai bản Python/Rust: (a) không bật, (b) chờ model nhỏ, (c) chờ lượt lặp lại",
                        "đo (b) khi 9router có model nhỏ cùng nhà cung cấp; lặp lại (c) trên hồ sơ thật rồi mới xét bật"))

    # CN-8: số đo thật + ngưỡng chốt trước khi bật DOI_CHIEU_TRUONG / TO_O_CAN_XEM.
    khung_rs = _doc(goc, "rust/crates/banin/src/buoc_4/khung.rs")
    can_xem_ts = _doc(goc, "ui/web/src/components/ra_soat_ocr/can-xem.ts")
    cn8_bat = []
    if _bat_rs("DOI_CHIEU_TRUONG", khung_rs):
        cn8_bat.append("DOI_CHIEU_TRUONG (buoc_4/khung.rs)")
    if re.search(r"\bconst\s+TO_O_CAN_XEM\s*=\s*true\b", can_xem_ts):
        cn8_bat.append("TO_O_CAN_XEM (ra_soat_ocr/can-xem.ts)")
    du_so_do = tt.get("so_do_ty_le_sua") is True and tt.get("nguong_cn8_chot") is True
    thieu_cn8 = [ten for ten, noi, mau in (
        ("DOI_CHIEU_TRUONG (buoc_4/khung.rs)", khung_rs, r"\bconst\s+DOI_CHIEU_TRUONG\s*:"),
        ("TO_O_CAN_XEM (ra_soat_ocr/can-xem.ts)", can_xem_ts, r"\bconst\s+TO_O_CAN_XEM\s*="))
        if not re.search(mau, noi)]
    if cn8_bat and not du_so_do:
        out.append(_muc("CN-8", "loi",
                        "bật sớm " + " + ".join(cn8_bat) + " trước khi khai đủ so_do_ty_le_sua + nguong_cn8_chot — tắt lại tới khi có số đo thật + ngưỡng chốt"))
    elif thieu_cn8:
        out.append(_muc("CN-8", "chua_dat",
                        "không thấy hằng cờ: " + ", ".join(thieu_cn8) + " — chưa kết luận được cờ đang tắt",
                        "khai lại hằng ở đúng file rồi kiểm lại; số đo + ngưỡng vẫn là cổng trước khi bật"))
    elif not (Path(goc) / "scripts/ty_le_sua.py").is_file():
        out.append(_muc("CN-8", "chua_dat", "thiếu scripts/ty_le_sua.py (số đo tỷ lệ người sửa, chỉ đọc)"))
    elif du_so_do:
        out.append(_muc("CN-8", "dat", "đã khai chạy số đo thật + chốt ngưỡng; bật DOI_CHIEU_TRUONG và TO_O_CAN_XEM theo ngưỡng đó"))
    else:
        out.append(_muc("CN-8", "cho_nguoi", "chưa khai đủ số đo thật + ngưỡng chốt; hai cờ giữ tắt",
                        "chạy scripts/ty_le_sua.py (chỉ đọc) trên bản sao CSDL thật, chốt ngưỡng với Walter, rồi mới bật hai cờ"))

    # BM-10: bảng văn bản cho phép mục 7 + danh sách loại ảnh được gửi.
    # Đối chiếu hai bản: config.LLM_DUOC_GUI (Python) với hằng Rust cùng tên
    # (rust/crates/llm_ocr/src/lib.rs) — lệch là lỗi cổng, thiếu một bản là chưa đạt.
    m_gui = re.search(r"^LLM_DUOC_GUI\s*=\s*[\(\[]([^\)\]]*)[\)\]]", config, re.M)
    gui_py = ([a or b for a, b in re.findall(r"'([^']*)'|\"([^\"]*)\"", m_gui.group(1))]
              if m_gui else None)
    llm_rs = _doc(goc, "rust/crates/llm_ocr/src/lib.rs")
    m_gui_rs = re.search(r"\bconst\s+LLM_DUOC_GUI\s*:\s*&\[&str\]\s*=\s*&\[([^\]]*)\]", llm_rs)
    gui_rs = (re.findall(r'"([^"]*)"', m_gui_rs.group(1)) if m_gui_rs else None)
    chua_ghi = bao_mat.count("*chưa ghi*")
    if gui_py is None or gui_rs is None:
        thieu = [ten for ten, v in (("config.LLM_DUOC_GUI (Python)", gui_py),
                                    ("LLM_DUOC_GUI trong rust/crates/llm_ocr/src/lib.rs", gui_rs))
                 if v is None]
        out.append(_muc("BM-10", "chua_dat",
                        "thiếu hằng danh sách loại ảnh được gửi: " + " + ".join(thieu),
                        "khai đủ hai bản cùng danh sách rồi mới xét văn bản cho phép"))
    elif set(gui_py) != set(gui_rs):
        out.append(_muc("BM-10", "loi",
                        f"LLM_DUOC_GUI lệch hai bản: Python ({', '.join(gui_py)}) vs Rust ({', '.join(gui_rs)}) — sửa cho khớp trước khi gửi",
                        "bớt loại ảnh văn bản không gồm khỏi cả config.LLM_DUOC_GUI lẫn hằng Rust llm_ocr cùng lúc"))
    elif tt.get("van_ban_cho_phep_llm") is True and chua_ghi == 0:
        out.append(_muc("BM-10", "dat", f"văn bản cho phép đã ghi; LLM_DUOC_GUI hai bản khớp ({', '.join(gui_py)})"))
    else:
        out.append(_muc("BM-10", "cho_nguoi",
                        f"bảng văn bản cho phép còn {chua_ghi} ô chưa ghi; LLM_DUOC_GUI hai bản khớp ({', '.join(gui_py)})",
                        "quản trị điền số/ngày văn bản ở bao-mat-luu-tru.md mục 7; bớt loại ảnh văn bản không gồm khỏi cả hai bản LLM_DUOC_GUI"))

    # 1072 deploy: Kiểm tổng phải xanh trên đúng commit deploy + Walter chốt.
    # Script không chạy Kiểm tổng/deploy; chỉ đối chiếu khai báo.
    commit_deploy = str(tt.get("commit_deploy") or "").strip().lower()
    kiem_xanh = str(tt.get("kiem_tong_xanh_commit") or "").strip().lower()
    # Mã commit khai phải là hex 7–40 ký tự: mã quá ngắn (vd "e") là tiền tố của vô số commit,
    # so tiền tố ở dưới sẽ "khớp" oan và cổng deploy qua mặt Kiểm tổng trên commit khác.
    sai_dang = [ten for ten, ma in (("commit_deploy", commit_deploy),
                                    ("kiem_tong_xanh_commit", kiem_xanh))
                if ma and not re.fullmatch(r"[0-9a-f]{7,40}", ma)]
    if sai_dang:
        out.append(_muc("1072", "loi",
                        "mã commit khai sai dạng (cần hex 7–40 ký tự, đọc trực tiếp head của lượt Kiểm tổng): "
                        + ", ".join(sai_dang) + " — không deploy"))
    elif commit_deploy and kiem_xanh and not (
            commit_deploy.startswith(kiem_xanh) or kiem_xanh.startswith(commit_deploy)):
        out.append(_muc("1072", "loi",
                        f"Kiểm tổng xanh trên {kiem_xanh} nhưng commit deploy khai {commit_deploy} — không khớp, không deploy"))
    elif commit_deploy and kiem_xanh and tt.get("walter_chot_deploy") is True:
        out.append(_muc("1072", "dat",
                        f"Kiểm tổng xanh đúng commit deploy {commit_deploy} + Walter đã chốt; sau deploy kiểm BAN/suc-khoe/gateway/timer kho Drive vẫn tắt"))
    else:
        thieu = []
        if not commit_deploy:
            thieu.append("commit_deploy")
        if not kiem_xanh:
            thieu.append("kiem_tong_xanh_commit (đọc trực tiếp head + conclusion của lượt Kiểm tổng)")
        if tt.get("walter_chot_deploy") is not True:
            thieu.append("walter_chot_deploy")
        out.append(_muc("1072", "cho_nguoi", "chưa đủ cổng deploy, thiếu: " + ", ".join(thieu),
                        "chạy Kiểm tổng trên đúng commit định deploy, Walter chốt deploy, artifact ARM64 đúng cây rust/ của commit đó; giữ bản cũ để lui"))

    # 1072-D2: thử ghi một chủ lên sheet — duyệt chủ thử trước, duyệt diff sau.
    if tt.get("d2_diff_duyet") is True and tt.get("d2_chu_thu_duyet") is not True:
        out.append(_muc("1072-D2", "loi", "khai đã duyệt diff D2 nhưng chưa duyệt TDP/chủ thử — thứ tự cổng sai"))
    elif tt.get("d2_chu_thu_duyet") is True and tt.get("d2_diff_duyet") is True:
        out.append(_muc("1072-D2", "dat",
                        "đã duyệt chủ thử + diff từng ô; ghi thật chỉ phạm vi chủ thử, sao lưu + checksum, đối chiếu sau ghi diff = 0"))
    else:
        out.append(_muc("1072-D2", "cho_nguoi",
                        "chưa duyệt đủ chủ thử/diff D2 (DB thắng khi xung đột, không ghi ô Chi tiết lookup, giữ autoFilter/filter views)",
                        "Walter duyệt TDP + chủ thử (3–10 thửa, không ghi chú Không biết, không đã thu hồi), dry-run ra diff từng ô, Walter duyệt diff rồi mới ghi"))

    # 1074 GĐ5 máy thợ: khung anh_trang đã có trong mã; phần còn là C2–F, cài/đo
    # GĐ G và đo thật (QR điện thoại, nhãn mờ/tối) — không bật tuyến khi chưa đo.
    co_anh_trang = "anh_trang" in _doc(goc, "trung_tam/anh_so.py") or "anh_trang" in bang_viec
    if not co_anh_trang:
        out.append(_muc("1074", "chua_dat", "không thấy khung việc anh_trang (GĐ5) trong mã/bảng việc"))
    elif tt.get("gd5_hoan_tat") is True:
        out.append(_muc("1074", "dat", "đã khai GĐ5 hoàn tất (C2–F + cài/đo GĐ G + đo thật đạt ngưỡng chốt)"))
    else:
        out.append(_muc("1074", "cho_nguoi",
                        "khung anh_trang/GĐ A–B đã có; còn GĐ C2–F, cài + đo GĐ G (banin-ocr trên ARM/bìa thật), đo QR điện thoại trước khi bật nhap-don/anh",
                        "làm theo docs/ke-hoach-rust.md GĐ5; không thêm dòng rust cho tuyến gửi trang/nhap-don/anh khi chưa đủ số đo chốt"))

    # 1075 việc máy thật: chỉ đạt khi khai đủ từng việc; thiếu khóa = chưa làm.
    may_that = tt.get("may_that") if isinstance(tt.get("may_that"), dict) else {}
    con_thieu = [nhan for khoa, nhan in MAY_THAT if may_that.get(khoa) is not True]
    if con_thieu:
        out.append(_muc("1075", "cho_nguoi",
                        f"còn {len(con_thieu)}/{len(MAY_THAT)} việc máy thật chưa khai xong",
                        "; ".join(con_thieu)))
    else:
        out.append(_muc("1075", "dat", "đã khai xong đủ việc máy thật #1075"))

    # 1078 kho Drive: timer phải giữ disabled tới khi dấu chết = 0 sau lượt xóa
    # đã duyệt + dong-bo sạch. Bật sớm là lỗi cổng, không phải việc tay.
    co_guard = "kho-drive-tat" in cai and "banin-kho-drive.timer" in cai
    co_don = "don-dau-chet" in _doc(goc, "trung_tam/kho_drive.py") or "don-dau-chet" in quan_tri
    kho_timer = str(tt.get("kho_timer") or "").strip().lower()
    dau_chet = tt.get("kho_dau_chet")
    dau_chet = dau_chet if isinstance(dau_chet, int) and not isinstance(dau_chet, bool) else None
    if not (co_guard and co_don):
        out.append(_muc("1078", "chua_dat",
                        "thiếu guard kho-drive-tat trong cai_van_hanh.sh hoặc lệnh don-dau-chet — deploy có thể bật lại timer"))
    elif kho_timer == "enabled" and dau_chet != 0:
        out.append(_muc("1078", "loi",
                        "timer kho Drive đang enabled khi dấu chết chưa khai bằng 0 — tắt lại ngay (kho-drive-tat + disable --now), chưa xóa dấu khi Walter chưa duyệt"))
    elif kho_timer == "enabled" and dau_chet == 0:
        out.append(_muc("1078", "dat", "dấu chết = 0 và timer kho Drive đã bật lại sau dong-bo sạch"))
    elif kho_timer in ("disabled", "masked"):
        buoc = ("liệt kê don-dau-chet, Walter duyệt số, xóa đúng câu xác nhận kèm sao lưu .drive/, "
                "liệt kê lại dau_chet=0, dong-bo tay sạch, mới rm kho-drive-tat + enable timer")
        if dau_chet is not None:
            buoc = f"dấu chết khai {dau_chet}; " + buoc
        if tt.get("kho_xoa_da_duyet") is True:
            buoc = "Walter đã duyệt lượt xóa; " + buoc
        out.append(_muc("1078", "cho_nguoi",
                        f"timer kho Drive {kho_timer} đúng chốt (deploy không tự bật lại nhờ guard kho-drive-tat)",
                        buoc))
    else:
        out.append(_muc("1078", "cho_nguoi",
                        "chưa khai trạng thái timer kho Drive — trước deploy phải kiểm systemctl is-enabled banin-kho-drive.timer là disabled",
                        "khai kho_timer/kho_dau_chet từ lượt kiểm thật; giữ timer tắt, không xóa dấu chết khi Walter chưa duyệt số liệu liệt kê"))

    # 1081 backlog: chưa có điều kiện kích hoạt thì hoãn có chủ đích.
    kich = tt.get("backlog_kich_hoat")
    kich = [str(x).upper() for x in kich] if isinstance(kich, list) else []
    dang_kich = [x for x in BACKLOG if x in kich]
    if dang_kich:
        out.append(_muc("1081", "cho_nguoi",
                        "backlog đã có điều kiện kích hoạt: " + ", ".join(dang_kich),
                        "xếp lịch riêng cho mục đã kích hoạt; mục chưa kích hoạt giữ nguyên, không làm sớm"))
    else:
        out.append(_muc("1081", "hoan",
                        "backlog chưa kích hoạt (KT-11 khi đụng file lớn/tuyến mới, PC-3 khi cần WAL+S3, PC-9 khi có xã thứ hai, PC-10 khi nâng Nuxt UI/bảng lớn chậm thật, gỡ Python sau 30 ngày Rust ổn + Walter chốt)"))


    # PaddleOCR-VL-1.8: hoãn theo chốt — chỉ nhắc, không coi là chưa đạt.
    if "PaddleOCR" in bang_viec or "PaddleOCR" in _doc(goc, "docs/ke-hoach-cai-thien.md"):
        out.append(_muc("PADDLEOCR", "hoan", "PaddleOCR-VL-1.8 hoãn sau backlog theo chốt; chỉ thử Bước 4 / phiếu viết tay khi Walter đưa lên"))
    else:
        out.append(_muc("PADDLEOCR", "hoan", "PaddleOCR-VL-1.8 hoãn sau backlog theo chốt (#1077)"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kiểm cổng vận hành #1072/#1074/#1075/#1076/#1077/#1078/#1081 — chạy khô, chỉ đọc, không bật gì.")
    ap.add_argument("--goc", default=str(Path(__file__).resolve().parent.parent),
                    help="gốc kho mã (mặc định: thư mục cha của scripts/)")
    ap.add_argument("--tep-env", action="append", default=[],
                    help="tệp env để xét công tắc + có SAO_LUU_VAN_TAY hay không (lặp lại được; không in bí mật)")
    ap.add_argument("--trang-thai", help="tệp JSON khai trạng thái máy chủ thật / số đo (chỉ boolean, ngày, tên timer)")
    ap.add_argument("--chi", help="chỉ kiểm các mã này, cách nhau dấu phẩy (vd PC-1,BM-13)")
    ap.add_argument("--json", action="store_true", help="in JSON thay vì bảng chữ")
    ap.add_argument("--ngat", action="store_true",
                    help="thoát mã 1 nếu còn mục chưa đạt / lỗi / chờ người (dùng làm cổng trước deploy)")
    a = ap.parse_args(argv)
    tt = {}
    if a.trang_thai:
        tt = json.loads(Path(a.trang_thai).read_text(encoding="utf-8"))
    ket = kiem(a.goc, doc_env(a.tep_env), tt)
    if a.chi:
        muon = {x.strip().upper() for x in a.chi.split(",") if x.strip()}
        la = sorted(muon - set(MA_MUC))
        if la:
            print(f"mã cổng không có: {', '.join(la)} (có: {', '.join(MA_MUC)})", file=sys.stderr)
            return 2
        ket = [k for k in ket if k["ma"] in muon]
    if a.json:
        print(json.dumps(ket, ensure_ascii=False, indent=1))
    else:
        for k in ket:
            print(f"[{k['trang_thai']}] {k['ma']}: {k['chi_tiet']}")
            if k["viec_tay"]:
                print(f"    việc tay: {k['viec_tay']}")
    if a.ngat and any(k["trang_thai"] not in ("dat", "hoan") for k in ket):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
