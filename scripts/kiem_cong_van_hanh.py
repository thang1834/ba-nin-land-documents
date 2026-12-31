"""Kiểm cổng vận hành còn lại của #1072 / #1074 / #1075 / #1076 / #1077 / #1078 / #1081 — CHẠY KHÔ, chỉ đọc, không bật gì.

Gom các mục mã đã xong nhưng còn chờ máy chủ thật / số đo thật / người quản trị
(PC-1, PC-2, BM-3, BM-13, VH-9, KT-5 + lịch 23:00 Rust KT-5-LICH, PC-8, CN-8, BM-10, PaddleOCR-VL-1.8 hoãn,
cộng cổng deploy/D2 #1072, GĐ5 máy thợ #1074, việc máy thật #1075, kho Drive
dấu chết/timer #1078 và điều kiện kích hoạt backlog #1081)
thành một báo cáo cổng (gate) trước khi đưa lên: mục nào đã đạt, mục nào chờ
người, mục nào chưa đạt. Script này KHÔNG chạm máy chủ thật, KHÔNG bật hạn lưu
hay timer, KHÔNG sinh / đặt khóa mã hóa, KHÔNG in giá trị bí mật — tệp env chỉ
đọc ba công tắc không bí mật (TRUNG_TAM_HAN_LUU, TRUNG_TAM_NEN_HANG_VIEC,
BANIN_LICH_RUST) và sự có mặt / dạng của SAO_LUU_VAN_TAY (không in vân tay).

Trạng thái máy chủ thật không suy đoán từ kho mã: người vận hành khai qua tệp
JSON --trang-thai (chỉ boolean / ngày / danh sách tên timer, không bí mật), ví dụ:
  {"pg_stat_statements": true, "pg_stat_kiem_tra": true,
   "khoa_sao_luu_may_quan_tri": true, "sao_luu_ma_hoa_thu": true,
   "han_luu_thu_da_kiem": true, "han_luu_may_quan_tri": "bat",
   "timer_bat": ["banin-bao-cao-ngay.timer"], "bao_cao_ngay_timer_mot_dem": true,
   "dien_tap_khoi_phuc": "2026-12-20", "van_ban_cho_phep_llm": false,
   "so_do_ty_le_sua": false, "nguong_cn8_chot": false,
   "model_nho_9router": false, "dai_cat_lap_lai": false,
   "commit_deploy": "cb05596", "kiem_tong_xanh_commit": "cb05596",
   "walter_chot_deploy": false, "d2_chu_thu_duyet": false, "d2_diff_duyet": false,
   "gd5": {"c2_anh_trang_that": false, "c3_nhan_that": false,
   "c4_anh_chuan": false, "d_ghep_pdf_50": false, "e_dung_bu": false,
   "f_qr_dien_thoai": false, "g_arm_that": false}, "may_that": {"cn6": false, "microstation": false,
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
PRINTABLE_SWITCHES = ("TRUNG_TAM_HAN_LUU", "TRUNG_TAM_NEN_HANG_VIEC", "BANIN_LICH_RUST")
BACKGROUND_TIMERS = ("banin-bao-cao-ngay.timer", "banin-so-theo-doi-sheet.timer",
                  "banin-phan-loai-sheet.timer")
GATE_CODES = ("PC-1", "PC-2", "BM-3", "BM-13", "VH-9", "KT-5", "KT-5-LICH",
          "PC-8", "CN-8", "BM-10", "PADDLEOCR",
          "1072", "1072-D2", "1074", "1075", "1078", "1081")
# Việc máy thật #1075: khóa khai trong "may_that" -> nhãn việc tay còn lại.
REAL_MACHINE_TASKS = (("cn6", "CN-6 nghiệm thu Chia/Gộp, chụp iPhone, phiếu viết tay, đổi tên GCN, cắt/làm rõ PDF"),
            ("microstation", "đọc bản đồ trên máy có MicroStation thật"),
            ("cai_tu_chay", "máy quản trị git pull + cai-tu-chay, KT-7 BitLocker/kéo sao lưu/lịch 01:30"),
            ("vh8_khoa_ky", "VH-8 sinh khóa ký máy thợ, cất khóa bí mật ngoại tuyến, phát bộ đầu có chữ ký"),
            ("tho_cap_nhat", "cập nhật các máy thợ + thử tự cập nhật nhị phân trên máy thợ thật"))
# GĐ5 #1074: khai chi tiết từng phần còn chờ máy/số đo thật; thiếu khóa = chưa đạt.
# "gd5_hoan_tat": true (khai cũ) chỉ còn được nhận khi không khai "gd5" chi tiết,
# khai cả hai mà chi tiết còn thiếu là mâu thuẫn -> loi, không báo đạt.
GD5_TASKS = (("c2_anh_trang_that", "C2 máy thợ làm anh_trang thật trên hồ sơ thật"),
            ("c3_nhan_that", "C3 so nhãn mờ/tối lượt thật >=20 trang trên >=3 ngày, không lệch ngoài nhóm sát ngưỡng"),
            ("c4_anh_chuan", "C4 bộ ảnh chuẩn có nhãn trùng nhãn mờ/tối"),
            ("d_ghep_pdf_50", "D máy thợ ghép PDF so cấu trúc trên >=50 hồ sơ thật, Bước 4 cùng bảng rà soát"),
            ("e_dung_bu", "E dựng bù anh_ra_soat chạy thật"),
            ("f_qr_dien_thoai", "F đo QR nhap-don/anh trên điện thoại thật không kém bản Python"),
            ("g_arm_that", "G banin-ocr ARM64 cài máy chủ, so bìa thật + đo thời gian trên ARM"))
# Backlog #1081: chỉ làm khi điều kiện kích hoạt thật xuất hiện (khai trong
# "backlog_kich_hoat"); chưa kích hoạt thì "hoan", không coi là chưa đạt.
BACKLOG = ("KT-11", "PC-3", "PC-9", "PC-10", "GD6-GO-PYTHON")


def _read(root, relative_path):
    p = Path(root) / relative_path
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


def read_env(env_files):
    """{khóa: giá trị} từ các tệp env (dòng KEY=VAL, bỏ # và export). Chỉ giữ
    công tắc in được + SAO_LUU_VAN_TAY (xét dạng, không in); khóa khác bỏ hẳn
    để không lỡ tay in bí mật qua báo cáo."""
    out = {}
    for path in env_files or []:
        for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.removeprefix("export ").partition("=")
            key = key.strip()
            if key in PRINTABLE_SWITCHES or key == "SAO_LUU_VAN_TAY":
                out[key] = value.strip().strip("'\"")
    return out


def _gate(code, state, detail, manual=""):
    return {"ma": code, "trang_thai": state, "chi_tiet": detail, "viec_tay": manual}


def check_gates(root, env=None, state=None, today=None):
    """Báo cáo cổng: [{ma, trang_thai, chi_tiet, viec_tay}]. trang_thai thuộc
    dat / cho_nguoi / chua_dat / loi / hoan. Chỉ đọc tệp dưới goc."""
    env = env or {}
    declared = state or {}
    today = today or date.today()
    admin_read = _read(root, "docs/quan-tri-may-chu.md")
    privacy_read = _read(root, "docs/bao-mat-luu-tru.md")
    runbook = _read(root, "docs/so-tay-su-co.md")
    install_script = _read(root, "trung_tam/trien_khai/cai_van_hanh.sh")
    config = _read(root, "scripts/config.py")
    out = []

    # PC-1 pg_stat_statements: hướng dẫn phải có trong sổ quản trị; bật thật là việc máy chủ.
    # Bật extension chưa đủ đạt (#1076): còn kiểm kiem-tra/truy-van-cham đọc top truy vấn + so_do_tuyen.
    has_guide = ("CREATE EXTENSION" in admin_read and "pg_stat_statements" in admin_read
                 and "so_do_tuyen" in admin_read)
    if not has_guide:
        out.append(_gate("PC-1", "chua_dat", "thiếu hướng dẫn bật pg_stat_statements / so_do_tuyen trong docs/quan-tri-may-chu.md"))
    elif declared.get("pg_stat_statements") is True and declared.get("pg_stat_kiem_tra") is True:
        out.append(_gate("PC-1", "dat", "đã khai pg_stat_statements bật trên máy chủ thật + kiem-tra đọc top truy vấn và so_do_tuyen"))
    elif declared.get("pg_stat_statements") is True:
        out.append(_gate("PC-1", "cho_nguoi", "đã khai pg_stat_statements bật, chưa khai kiểm kiem-tra đọc top truy vấn + so_do_tuyen",
                        "chạy kiem-tra / truy-van-cham trên máy chủ thật, thấy top truy vấn + so_do_tuyen rồi khai pg_stat_kiem_tra=true"))
    else:
        out.append(_gate("PC-1", "cho_nguoi", "hướng dẫn đã có, chưa khai đã bật trên máy chủ thật",
                        "lúc deploy: shared_preload_libraries + khởi động lại PostgreSQL vài giây + CREATE EXTENSION, kiểm kiem-tra đọc top truy vấn + so_do_tuyen, rồi khai pg_stat_statements=true + pg_stat_kiem_tra=true"))

    # PC-2 khóa mã hóa sao lưu: chỉ xét vân tay có mặt + đúng dạng, không in, không đặt khóa.
    fingerprint = env.get("SAO_LUU_VAN_TAY", "")
    if fingerprint and not re.fullmatch(r"[0-9A-Za-z]{4}(-[0-9A-Za-z]{4}){3}", fingerprint):
        out.append(_gate("PC-2", "loi", "SAO_LUU_VAN_TAY có mặt nhưng sai dạng xxxx-xxxx-xxxx-xxxx (không in giá trị)"))
    elif fingerprint and "SAO_LUU_VAN_TAY" in install_script:
        # Vân tay đúng dạng chưa đủ đạt (#1076): còn bản sao khóa ở máy quản trị
        # và sao-luu + khoi-phuc --thu đạt với bản đã mã hóa trên máy thật.
        missing_pc2 = [label for key, label in (
            ("khoa_sao_luu_may_quan_tri", "bản sao khóa cất ở máy quản trị"),
            ("sao_luu_ma_hoa_thu", "sao-luu + khoi-phuc --thu đạt với bản đã mã hóa"))
            if declared.get(key) is not True]
        if missing_pc2:
            out.append(_gate("PC-2", "cho_nguoi",
                             "SAO_LUU_VAN_TAY đã ghi đúng dạng (không in giá trị); chưa khai: " + "; ".join(missing_pc2),
                             "cất bản sao khóa ở máy quản trị, chạy sao-luu + khoi-phuc --thu với bản đã mã hóa, rồi khai khoa_sao_luu_may_quan_tri=true + sao_luu_ma_hoa_thu=true"))
        else:
            out.append(_gate("PC-2", "dat", "SAO_LUU_VAN_TAY đúng dạng (không in giá trị) + bản sao khóa ở máy quản trị + sao-luu/khoi-phuc --thu bản mã hóa đã khai đạt"))
    else:
        out.append(_gate("PC-2", "cho_nguoi", "chưa thấy SAO_LUU_VAN_TAY trong tệp env được đưa vào kiểm",
                        "sinh khóa trên Oracle khi deploy, cất bản sao ở máy quản trị, ghi SAO_LUU_VAN_TAY, chạy sao-luu + khoi-phuc --thu với bản đã mã hóa"))

    # BM-3 cách ly CI: (a) script tài khoản riêng; (b) action ghim SHA hay thẻ;
    # (c) npm ci không chạy script cài đặt + mọi lệnh cài gói trong workflow
    # (npm install/i/add -g, pip/pip3 install, pipx install/run, cargo install, npx) ghim đúng
    # bản hoặc qua constraints;
    # (e) máy chạy tự quản không nhận PR từ
    # fork (workflow máy GitHub có pull_request thì không hở máy chính) và
    # pull_request_target không checkout mã của PR. (d) chặn đẩy bí mật là cài đặt
    # GitHub của kho, không thấy được từ kho — việc tay, ghi ở issue/Project #8.
    wf = Path(root) / ".github" / "workflows"
    workflow_files = {p.name: p.read_text(encoding="utf-8", errors="replace")
              for p in sorted(wf.glob("*.yml"))} if wf.is_dir() else {}
    if wf.is_dir():
        workflow_files.update({p.name: p.read_text(encoding="utf-8", errors="replace")
                               for p in sorted(wf.glob("*.yaml"))})
    workflows_text = "\n".join(workflow_files.values())
    tag_pinned = sorted(set(re.findall(r"uses:\s*['\"]?([\w./-]+@(?![0-9a-f]{40}\b)[\w.-]+)", workflows_text)))
    npm_ci = [d.strip() for d in workflows_text.splitlines()
              if "npm ci" in d and not d.strip().startswith("#")]
    npm_unblocked = [d for d in npm_ci if "ignore-scripts" not in d]
    # Cài gói không ghim bản = mã ngoài chạy trên máy CI theo bản mới nhất hôm đó
    # (31/12/2026 #1076): npm install/i/add -g phải có @x.y.z đúng bản; pip/pip3
    # install phải ghim == từng gói hoặc đi qua -r + -c constraints; pipx
    # install/run phải ghim == (kể cả qua --spec, pipx run tải + chạy ngay như
    # npx); cargo install phải có --version x.y.z (--locked một mình vẫn lấy
    # bản mới nhất); npx gói phải có @x.y.z. Tên viết tắt (npm i, pip3) là
    # cùng một lỗ như tên đầy đủ.
    # Dòng comment bỏ qua.
    unpinned_installs = []
    for line in workflows_text.splitlines():
        text = line.strip()
        if text.startswith("#"):
            continue
        if m := re.search(r"\bnpm (install|i|add)\b(.*)$", text):
            rest = m.group(2).strip().strip('\"')
            pinned_global = re.fullmatch(r"-g\s+[\w@/.-]+@\d+\.\d+\.\d+[\w.-]*", rest)
            if not pinned_global:
                unpinned_installs.append(f"npm {m.group(1)} " + rest)
        if m := re.search(r"\b(pip3?) install\b(.*)$", text):
            rest = m.group(2)
            via_constraints = "-r " in rest and "-c " in rest
            packages = [t.strip('\"\')') for t in rest.split()
                        if not t.startswith("-") and t not in ("&&", "||")]
            # Bỏ giá trị của cờ -r/-c (đường dẫn tệp) khỏi danh sách gói.
            packages = [t for t in packages if not t.endswith((".txt", ".in"))]
            if not via_constraints and not (packages and all("==" in t for t in packages)):
                unpinned_installs.append(f"{m.group(1)} install " + rest.strip())
        if m := re.search(r"\bpipx (install|run)\b(.*)$", text):
            rest = m.group(2)
            spec = re.search(r"--spec[= ](\S+)", rest)
            tokens = [t.strip('\"\')') for t in rest.split()
                      if not t.startswith("-") and t not in ("&&", "||")]
            package = spec.group(1).strip('\"\')') if spec else (tokens[0] if tokens else "")
            if "==" not in package:
                unpinned_installs.append(f"pipx {m.group(1)} " + rest.strip())
        if m := re.search(r"\bcargo install\b(.*)$", text):
            rest = m.group(1)
            if not re.search(r"--version[= ]\d+\.\d+\.\d+", rest):
                unpinned_installs.append("cargo install " + rest.strip())
        if m := re.search(r"\bnpx\b(.*)$", text):
            tokens = [t.strip('\"\')') for t in m.group(1).split()
                      if not t.startswith("-") and t not in ("&&", "||")]
            if tokens and not re.search(r"@\d+\.\d+\.\d+", tokens[0]):
                unpinned_installs.append("npx " + m.group(1).strip())
    pkg = _read(root, "ui/web/package.json")
    has_allow = '"allowScripts"' in pkg
    has_isolation = (Path(root) / "scripts/ci/cach_ly_may_chay.ps1").is_file()
    fork_guard = "github.event.pull_request.head.repo.full_name == github.repository"
    fork_open = [name for name, text in workflow_files.items()
               if re.search(r"^\s*pull_request\s*:", text, re.M)
               and "self-hosted" in text and fork_guard not in text]
    target_open = [name for name, text in workflow_files.items()
                 if re.search(r"^\s*pull_request_target\s*:", text, re.M)
                 and "actions/checkout" in text]
    issues = []
    if tag_pinned:
        issues.append("action còn ghim theo thẻ, chưa khóa SHA: " + ", ".join(tag_pinned))
    if npm_unblocked:
        issues.append("npm ci chưa kèm ignore-scripts" + (" (đã có allowScripts trong ui/web/package.json)" if has_allow else " và chưa có allowScripts"))
    if unpinned_installs:
        issues.append("lệnh cài gói trong workflow chưa ghim bản/constraints: " + "; ".join(sorted(set(unpinned_installs))))
    if fork_open:
        issues.append("workflow máy chạy tự quản nhận PR từ fork (thiếu điều kiện chặn fork): "
                   + ", ".join(fork_open))
    if target_open:
        issues.append("workflow pull_request_target có checkout mã PR: " + ", ".join(target_open))
    if not has_isolation:
        issues.append("thiếu scripts/ci/cach_ly_may_chay.ps1")
    if issues:
        out.append(_gate("BM-3", "chua_dat", "; ".join(issues),
                        "Walter chạy cach_ly_may_chay.ps1 quyền quản trị (xem trước -WhatIf) + một lượt CI kiểm cách ly; điểm hở trên sửa trong workflow/test cấu hình"))
    else:
        out.append(_gate("BM-3", "cho_nguoi", "phần mã (b)(c)(e) không còn điểm hở thấy được từ kho",
                        "Walter chạy cach_ly_may_chay.ps1 quyền quản trị (xem trước -WhatIf) + một lượt CI kiểm cách ly; (d) chặn đẩy bí mật kiểm ở Settings của kho"))

    # BM-13 hạn lưu: mặc định tắt / thử là an toàn; bật thật phải qua lượt thử trước.
    retention = (env.get("TRUNG_TAM_HAN_LUU") or "tat").lower()
    if retention not in ("tat", "thu", "bat"):
        out.append(_gate("BM-13", "loi", f"TRUNG_TAM_HAN_LUU={retention!r} không thuộc tat/thu/bat — tính như tắt"))
    elif retention == "bat" and declared.get("han_luu_thu_da_kiem") is not True:
        # Bật thật trước khi khai đã kiểm lượt thu là bật sớm (#1076), như CN-8/PC-8.
        out.append(_gate("BM-13", "loi", "TRUNG_TAM_HAN_LUU=bat nhưng chưa khai han_luu_thu_da_kiem — bật trước khi kiểm lượt chạy thử",
                        "đối chiếu nhật ký lượt thu trước khi bật; chưa kiểm thì lùi về thu, kiểm xong mới bat và khai han_luu_thu_da_kiem=true"))
    elif retention == "bat" and str(declared.get("han_luu_may_quan_tri") or "").lower() != "bat":
        out.append(_gate("BM-13", "cho_nguoi", "máy chủ TRUNG_TAM_HAN_LUU=bat + lượt thu đã kiểm; máy quản trị chưa khai han_luu_may_quan_tri=bat",
                        "bật hạn lưu bản cũ trên máy quản trị (don_cu tu_dong=bat) sau lượt thu của nó; Drive giữ tất cả"))
    elif retention == "bat":
        out.append(_gate("BM-13", "dat", "TRUNG_TAM_HAN_LUU=bat + lượt thu đã kiểm + máy quản trị đã bật (Drive giữ tất cả theo chốt)"))
    elif retention == "thu":
        out.append(_gate("BM-13", "cho_nguoi", "TRUNG_TAM_HAN_LUU=thu — đang chạy thử, chưa xóa thật",
                        "xem kết quả lượt thử, rồi mới chuyển bat trên Oracle + máy quản trị"))
    else:
        out.append(_gate("BM-13", "cho_nguoi", "TRUNG_TAM_HAN_LUU=tat (mặc định an toàn, chưa bật)",
                        "chuyển thu, kiểm lượt chạy thử, rồi mới bat; Drive giữ tất cả"))

    # VH-9 diễn tập khôi phục mỗi quý: ngày khai trong --trang-thai hoặc bảng sổ tay.
    # Bảng ghi thêm dòng mỗi quý nên lấy ngày MỚI NHẤT, không lấy dòng đầu.
    drill_date = declared.get("dien_tap_khoi_phuc") or ""
    drill_invalid = False
    if not drill_date and runbook:
        rows = re.findall(r"\|\s*(\d{4}-\d{2}-\d{2})\s*\|", runbook.split("Diễn tập mỗi quý")[-1])
        drill_date = max(rows) if rows else ""
    try:
        drill_day = date.fromisoformat(drill_date) if drill_date else None
    except ValueError:
        drill_day = None
        drill_invalid = bool(drill_date)
    if drill_invalid:
        out.append(_gate("VH-9", "loi", f"ngày diễn tập khai sai dạng {drill_date!r} (cần YYYY-MM-DD)",
                        "sửa ngày diễn tập trong sổ tay / tệp trạng thái rồi kiểm lại"))
    elif drill_day and drill_day > today:
        out.append(_gate("VH-9", "loi", f"ngày diễn tập {drill_day.isoformat()} ở tương lai — chưa diễn tập thì không tính đạt",
                        "diễn tập khôi phục lên máy mới rồi ghi ngày thật vào sổ tay sự cố"))
    elif drill_day and 0 <= (today - drill_day).days <= 92:
        out.append(_gate("VH-9", "dat", f"diễn tập khôi phục gần nhất {drill_day.isoformat()} (trong một quý)"))
    elif drill_day:
        out.append(_gate("VH-9", "chua_dat", f"diễn tập gần nhất {drill_day.isoformat()} đã quá một quý",
                        "diễn tập khôi phục lên máy mới, ghi kết quả vào sổ tay sự cố"))
    else:
        out.append(_gate("VH-9", "cho_nguoi", "chưa có ngày diễn tập khôi phục lên máy mới trong sổ tay / tệp trạng thái",
                        "diễn tập mỗi quý lên máy mới, ghi ngày + kết quả vào bảng Diễn tập mỗi quý"))

    # KT-5 timer nền: cai_van_hanh.sh chỉ sinh unit, không tự bật ba timer lịch nền.
    # hai timer Sheet sinh qua vòng lặp `for lv in so-theo-doi-sheet …` nên xét tên việc, không xét tên unit đầy đủ
    generates_all = all(t.removeprefix("banin-").removesuffix(".timer") in install_script for t in BACKGROUND_TIMERS)
    enable_lines = [d for d in install_script.splitlines() if "systemctl enable" in d]
    auto_enabled = [t for t in BACKGROUND_TIMERS if any(t in d for d in enable_lines)]
    enabled_timers = set(declared.get("timer_bat") or [])
    background = env.get("TRUNG_TAM_NEN_HANG_VIEC") or ""
    if auto_enabled:
        out.append(_gate("KT-5", "loi", "cai_van_hanh.sh tự bật timer lịch nền: " + ", ".join(auto_enabled) + " — phải để người vận hành bật"))
    elif not generates_all:
        out.append(_gate("KT-5", "chua_dat", "cai_van_hanh.sh chưa sinh đủ ba timer lịch nền"))
    elif set(BACKGROUND_TIMERS) <= enabled_timers and background == "1":
        out.append(_gate("KT-5", "dat", "ba timer lịch nền đã khai bật + TRUNG_TAM_NEN_HANG_VIEC=1"))
    else:
        missing = [t for t in BACKGROUND_TIMERS if t not in enabled_timers]
        out.append(_gate("KT-5", "cho_nguoi",
                        "unit đã sinh, deploy không tự bật; chưa khai bật: " + (", ".join(missing) or "đủ timer")
                        + f"; TRUNG_TAM_NEN_HANG_VIEC={background or '(chưa đặt)'}",
                        "trên máy chủ thật: bật ba timer + TRUNG_TAM_NEN_HANG_VIEC=1; lịch 23:00 Rust bật riêng khi sẵn sàng (mặc định tắt)"))

    # KT-5-LICH lịch 23:00 Rust: mục riêng của #1076, mặc định tắt. Chỉ bật
    # (BANIN_LICH_RUST=1) sau khi banin-bao-cao-ngay.timer đã bật và chạy ổn
    # một đêm bằng bản Python (quan-tri-may-chu.md mục 7 bước 8 / mục 8).
    lich_rust = (env.get("BANIN_LICH_RUST") or "").strip()
    if lich_rust not in ("", "0", "1"):
        out.append(_gate("KT-5-LICH", "loi", f"BANIN_LICH_RUST={lich_rust!r} không thuộc rỗng/0/1 — vỏ banin-lich-nen chỉ nhận 1 là bật"))
    elif lich_rust == "1" and "banin-bao-cao-ngay.timer" not in enabled_timers:
        out.append(_gate("KT-5-LICH", "loi", "BANIN_LICH_RUST=1 nhưng chưa khai banin-bao-cao-ngay.timer đã bật — lịch Rust không có timer để chạy",
                        "bật timer Báo cáo ngày, chạy ổn một đêm bản Python, rồi mới banin-van-hanh rust bat lich"))
    elif lich_rust == "1" and declared.get("bao_cao_ngay_timer_mot_dem") is not True:
        out.append(_gate("KT-5-LICH", "loi", "BANIN_LICH_RUST=1 nhưng chưa khai bao_cao_ngay_timer_mot_dem — bật Rust trước một đêm timer bản Python chạy ổn",
                        "để timer chạy một đêm bản Python, kiểm journalctl xong x/y địa bàn, rồi khai bao_cao_ngay_timer_mot_dem=true"))
    elif lich_rust == "1":
        out.append(_gate("KT-5-LICH", "dat", "BANIN_LICH_RUST=1 + timer Báo cáo ngày đã bật và đã chạy ổn một đêm bản Python"))
    else:
        out.append(_gate("KT-5-LICH", "cho_nguoi", "lịch 23:00 Rust đang tắt (mặc định đúng chốt)",
                        "khi sẵn sàng: timer Báo cáo ngày chạy ổn một đêm bản Python rồi sudo banin-van-hanh rust bat lich, sáng sau kiểm journalctl -u banin-bao-cao-ngay"))

    # PC-8: ba cờ bước hai phải tắt cho tới khi có số đo thật đạt ngưỡng chốt.
    # Xét cả hai bản: hằng Python (scripts/config.py) và hằng Rust cùng tên
    # (rust/crates/banin/src/buoc_4/trang.rs) — bật ở bản nào cũng là bật sớm.
    page_rs = _read(root, "rust/crates/banin/src/buoc_4/trang.rs")

    def _py_on(name):
        return bool(re.search(rf"^{name}\s*=\s*True\b", config, re.M))

    def _rs_on(name, text):
        return bool(re.search(rf"\bconst\s+{name}\s*:\s*bool\s*=\s*true\b", text))

    def _py_small_model():
        # nháy đơn hay nháy kép; khai lại dòng sau vẫn xét (bất kỳ dòng nào có tên)
        return any(v.strip() for v in re.findall(
            r"""^LLM_SMALL_MODEL\s*=\s*(?:'([^']*)'|"([^"]*)")""", config, re.M)
            for v in v)

    def _rs_small_model():
        return any(v.strip() for v in re.findall(
            r"""\bconst\s+LLM_SMALL_MODEL\s*:\s*&str\s*=\s*"([^"]*)\"""", page_rs))

    enabled_early = []
    if _py_on("LLM_CACHE_PROMPT") or _rs_on("LLM_CACHE_PROMPT", page_rs):
        enabled_early.append("LLM_CACHE_PROMPT (a) — đo thật không trúng nhớ đệm, không bật")
    if (_py_on("LLM_CROP_HANDWRITING_REGION") or _rs_on("LLM_CROP_HANDWRITING_REGION", page_rs))\
            and declared.get("dai_cat_lap_lai") is not True:
        enabled_early.append("LLM_CROP_HANDWRITING_REGION (c) bật trước lượt lặp lại trên hồ sơ thật")
    if (_py_small_model() or _rs_small_model()) and declared.get("model_nho_9router") is not True:
        enabled_early.append("LLM_SMALL_MODEL (b) đặt trước khi đo model nhỏ cùng nhà cung cấp trong 9router")
    # Thiếu hằng (file bị đổi tên / hằng bị xóa) không được báo "đang tắt":
    # không thấy cờ thì cổng chưa xét được, như BM-10 thiếu một bản (#1077).
    missing_flags = [name for name in ("LLM_CACHE_PROMPT", "LLM_CROP_HANDWRITING_REGION", "LLM_SMALL_MODEL")
                if not re.search(rf"^{name}\s*=", config, re.M)
                or not re.search(rf"\bconst\s+{name}\s*:", page_rs)]
    if enabled_early:
        out.append(_gate("PC-8", "loi", "; ".join(enabled_early) + " (xét cả hằng Python lẫn Rust trang.rs)"))
    elif missing_flags:
        out.append(_gate("PC-8", "chua_dat",
                        "không thấy hằng cờ ở một trong hai bản Python/Rust: " + ", ".join(missing_flags)
                        + " — chưa kết luận được cờ đang tắt",
                        "khai lại đủ ba hằng ở scripts/config.py và rust/crates/banin/src/buoc_4/trang.rs rồi kiểm lại"))
    else:
        out.append(_gate("PC-8", "cho_nguoi", "ba cờ bước hai đang tắt đúng chốt ở cả hai bản Python/Rust: (a) không bật, (b) chờ model nhỏ, (c) chờ lượt lặp lại",
                        "đo (b) khi 9router có model nhỏ cùng nhà cung cấp; lặp lại (c) trên hồ sơ thật rồi mới xét bật"))

    # CN-8: số đo thật + ngưỡng chốt trước khi bật DOI_CHIEU_TRUONG / TO_O_CAN_XEM.
    frame_rs = _read(root, "rust/crates/banin/src/buoc_4/khung.rs")
    need_view_ts = _read(root, "ui/web/src/components/ra_soat_ocr/can-xem.ts")
    cn8_on = []
    if _rs_on("DOI_CHIEU_TRUONG", frame_rs):
        cn8_on.append("DOI_CHIEU_TRUONG (buoc_4/khung.rs)")
    if re.search(r"\bconst\s+TO_O_CAN_XEM\s*=\s*true\b", need_view_ts):
        cn8_on.append("TO_O_CAN_XEM (ra_soat_ocr/can-xem.ts)")
    measured_and_threshold = declared.get("so_do_ty_le_sua") is True and declared.get("nguong_cn8_chot") is True
    missing_cn8 = [name for name, text, template in (
        ("DOI_CHIEU_TRUONG (buoc_4/khung.rs)", frame_rs, r"\bconst\s+DOI_CHIEU_TRUONG\s*:"),
        ("TO_O_CAN_XEM (ra_soat_ocr/can-xem.ts)", need_view_ts, r"\bconst\s+TO_O_CAN_XEM\s*="))
        if not re.search(template, text)]
    if cn8_on and not measured_and_threshold:
        out.append(_gate("CN-8", "loi",
                        "bật sớm " + " + ".join(cn8_on) + " trước khi khai đủ so_do_ty_le_sua + nguong_cn8_chot — tắt lại tới khi có số đo thật + ngưỡng chốt"))
    elif missing_cn8:
        out.append(_gate("CN-8", "chua_dat",
                        "không thấy hằng cờ: " + ", ".join(missing_cn8) + " — chưa kết luận được cờ đang tắt",
                        "khai lại hằng ở đúng file rồi kiểm lại; số đo + ngưỡng vẫn là cổng trước khi bật"))
    elif not (Path(root) / "scripts/ty_le_sua.py").is_file():
        out.append(_gate("CN-8", "chua_dat", "thiếu scripts/ty_le_sua.py (số đo tỷ lệ người sửa, chỉ đọc)"))
    elif measured_and_threshold:
        out.append(_gate("CN-8", "dat", "đã khai chạy số đo thật + chốt ngưỡng; bật DOI_CHIEU_TRUONG và TO_O_CAN_XEM theo ngưỡng đó"))
    else:
        out.append(_gate("CN-8", "cho_nguoi", "chưa khai đủ số đo thật + ngưỡng chốt; hai cờ giữ tắt",
                        "chạy scripts/ty_le_sua.py (chỉ đọc) trên bản sao CSDL thật, chốt ngưỡng với Walter, rồi mới bật hai cờ"))

    # BM-10: bảng văn bản cho phép mục 7 + danh sách loại ảnh được gửi.
    # Đối chiếu hai bản: config.LLM_SEND_ALLOWED (Python) với hằng Rust cùng tên
    # (rust/crates/llm_ocr/src/lib.rs) — lệch là lỗi cổng, thiếu một bản là chưa đạt.
    send_match = re.search(r"^LLM_SEND_ALLOWED\s*=\s*[\(\[]([^\)\]]*)[\)\]]", config, re.M)
    send_py = ([args or b for args, b in re.findall(r"'([^']*)'|\"([^\"]*)\"", send_match.group(1))]
              if send_match else None)
    llm_rs = _read(root, "rust/crates/llm_ocr/src/lib.rs")
    send_rs_match = re.search(r"\bconst\s+LLM_SEND_ALLOWED\s*:\s*&\[&str\]\s*=\s*&\[([^\]]*)\]", llm_rs)
    send_rs = (re.findall(r'"([^"]*)"', send_rs_match.group(1)) if send_rs_match else None)
    unwritten = privacy_read.count("*chưa ghi*")
    if send_py is None or send_rs is None:
        missing = [name for name, v in (("config.LLM_SEND_ALLOWED (Python)", send_py),
                                    ("LLM_SEND_ALLOWED trong rust/crates/llm_ocr/src/lib.rs", send_rs))
                 if v is None]
        out.append(_gate("BM-10", "chua_dat",
                        "thiếu hằng danh sách loại ảnh được gửi: " + " + ".join(missing),
                        "khai đủ hai bản cùng danh sách rồi mới xét văn bản cho phép"))
    elif set(send_py) != set(send_rs):
        out.append(_gate("BM-10", "loi",
                        f"LLM_SEND_ALLOWED lệch hai bản: Python ({', '.join(send_py)}) vs Rust ({', '.join(send_rs)}) — sửa cho khớp trước khi gửi",
                        "bớt loại ảnh văn bản không gồm khỏi cả config.LLM_SEND_ALLOWED lẫn hằng Rust llm_ocr cùng lúc"))
    elif declared.get("van_ban_cho_phep_llm") is True and unwritten == 0:
        out.append(_gate("BM-10", "dat", f"văn bản cho phép đã ghi; LLM_SEND_ALLOWED hai bản khớp ({', '.join(send_py)})"))
    else:
        out.append(_gate("BM-10", "cho_nguoi",
                        f"bảng văn bản cho phép còn {unwritten} ô chưa ghi; LLM_SEND_ALLOWED hai bản khớp ({', '.join(send_py)})",
                        "quản trị điền số/ngày văn bản ở bao-mat-luu-tru.md mục 7; bớt loại ảnh văn bản không gồm khỏi cả hai bản LLM_SEND_ALLOWED"))

    # 1072 deploy: Kiểm tổng phải xanh trên đúng commit deploy + Walter chốt.
    # Script không chạy Kiểm tổng/deploy; chỉ đối chiếu khai báo.
    commit_deploy = str(declared.get("commit_deploy") or "").strip().lower()
    green_commit = str(declared.get("kiem_tong_xanh_commit") or "").strip().lower()
    # Mã commit khai phải là hex 7–40 ký tự: mã quá ngắn (vd "e") là tiền tố của vô số commit,
    # so tiền tố ở dưới sẽ "khớp" oan và cổng deploy qua mặt Kiểm tổng trên commit khác.
    bad_format = [name for name, code in (("commit_deploy", commit_deploy),
                                    ("kiem_tong_xanh_commit", green_commit))
                if code and not re.fullmatch(r"[0-9a-f]{7,40}", code)]
    if bad_format:
        out.append(_gate("1072", "loi",
                        "mã commit khai sai dạng (cần hex 7–40 ký tự, đọc trực tiếp head của lượt Kiểm tổng): "
                        + ", ".join(bad_format) + " — không deploy"))
    elif commit_deploy and green_commit and not (
            commit_deploy.startswith(green_commit) or green_commit.startswith(commit_deploy)):
        out.append(_gate("1072", "loi",
                        f"Kiểm tổng xanh trên {green_commit} nhưng commit deploy khai {commit_deploy} — không khớp, không deploy"))
    elif commit_deploy and green_commit and declared.get("walter_chot_deploy") is True:
        out.append(_gate("1072", "dat",
                        f"Kiểm tổng xanh đúng commit deploy {commit_deploy} + Walter đã chốt; sau deploy kiểm BAN/suc-khoe/gateway/timer kho Drive vẫn tắt"))
    else:
        missing = []
        if not commit_deploy:
            missing.append("commit_deploy")
        if not green_commit:
            missing.append("kiem_tong_xanh_commit (đọc trực tiếp head + conclusion của lượt Kiểm tổng)")
        if declared.get("walter_chot_deploy") is not True:
            missing.append("walter_chot_deploy")
        out.append(_gate("1072", "cho_nguoi", "chưa đủ cổng deploy, thiếu: " + ", ".join(missing),
                        "chạy Kiểm tổng trên đúng commit định deploy, Walter chốt deploy, artifact ARM64 đúng cây rust/ của commit đó; giữ bản cũ để lui"))

    # 1072-D2: thử ghi một chủ lên sheet — duyệt chủ thử trước, duyệt diff sau.
    if declared.get("d2_diff_duyet") is True and declared.get("d2_chu_thu_duyet") is not True:
        out.append(_gate("1072-D2", "loi", "khai đã duyệt diff D2 nhưng chưa duyệt TDP/chủ thử — thứ tự cổng sai"))
    elif declared.get("d2_chu_thu_duyet") is True and declared.get("d2_diff_duyet") is True:
        out.append(_gate("1072-D2", "dat",
                        "đã duyệt chủ thử + diff từng ô; ghi thật chỉ phạm vi chủ thử, sao lưu + checksum, đối chiếu sau ghi diff = 0"))
    else:
        out.append(_gate("1072-D2", "cho_nguoi",
                        "chưa duyệt đủ chủ thử/diff D2 (DB thắng khi xung đột, không ghi ô Chi tiết lookup, giữ autoFilter/filter views)",
                        "Walter duyệt TDP + chủ thử (3–10 thửa, không ghi chú Không biết, không đã thu hồi), dry-run ra diff từng ô, Walter duyệt diff rồi mới ghi"))

    # 1074 GĐ5 máy thợ: khung image_page đã có trong mã; phần còn là C2–F, cài/đo
    # GĐ G và đo thật (QR điện thoại, nhãn mờ/tối) — không bật tuyến khi chưa đo.
    has_page_image = "anh_trang" in _read(root, "trung_tam/anh_so.py")
    gd5_raw = declared.get("gd5")
    gd5 = gd5_raw if isinstance(gd5_raw, dict) else None
    gd5_keys = {key for key, _ in GD5_TASKS}
    gd5_bad = []
    if gd5_raw is not None and gd5 is None:
        gd5_bad.append("gd5 phải là object khai từng phần, không phải giá trị đơn")
    elif gd5 is not None:
        gd5_bad += [f"khóa lạ gd5.{key}" for key in sorted(gd5) if key not in gd5_keys]
        gd5_bad += [f"gd5.{key} phải là true/false" for key in sorted(gd5)
                    if key in gd5_keys and not isinstance(gd5[key], bool)]
    gd5_missing = [label for key, label in GD5_TASKS if not gd5 or gd5.get(key) is not True]
    if gd5_bad:
        out.append(_gate("1074", "loi",
                        "khai gd5 sai dạng: " + "; ".join(gd5_bad) + " — sửa khai rồi kiểm lại, không báo đạt",
                        "khai đúng 7 khóa " + ", ".join(sorted(gd5_keys))))
    elif not has_page_image:
        out.append(_gate("1074", "chua_dat", "không thấy khung việc anh_trang (GĐ5) trong mã"))
    elif gd5 is not None and not gd5_missing:
        out.append(_gate("1074", "dat", "đã khai đủ 7/7 phần GĐ5 (C2/C3/C4/D/E/F/G) đạt số đo chốt"))
    elif gd5 is not None and declared.get("gd5_hoan_tat") is True:
        out.append(_gate("1074", "loi",
                        f"khai gd5_hoan_tat=true nhưng chi tiết gd5 còn thiếu {len(gd5_missing)}/{len(GD5_TASKS)} phần — khai mâu thuẫn, không báo đạt",
                        "; ".join(gd5_missing)))
    elif gd5 is None and declared.get("gd5_hoan_tat") is True:
        out.append(_gate("1074", "dat", "đã khai GĐ5 hoàn tất (khai cũ gd5_hoan_tat; nên chuyển sang khai chi tiết gd5.*)"))
    else:
        done = len(GD5_TASKS) - len(gd5_missing) if gd5 is not None else 0
        out.append(_gate("1074", "cho_nguoi",
                        f"khung anh_trang/GĐ A–B đã có; GĐ5 khai đạt {done}/{len(GD5_TASKS)} phần, còn {len(gd5_missing)} phần chờ máy/số đo thật",
                        "; ".join(gd5_missing) + "; không thêm dòng rust cho tuyến gửi trang/nhap-don/anh khi chưa đủ số đo chốt"))

    # 1075 việc máy thật: chỉ đạt khi khai đủ từng việc; thiếu khóa = chưa làm.
    real_machine = declared.get("may_that") if isinstance(declared.get("may_that"), dict) else {}
    remaining = [label for key, label in REAL_MACHINE_TASKS if real_machine.get(key) is not True]
    if remaining:
        out.append(_gate("1075", "cho_nguoi",
                        f"còn {len(remaining)}/{len(REAL_MACHINE_TASKS)} việc máy thật chưa khai xong",
                        "; ".join(remaining)))
    else:
        out.append(_gate("1075", "dat", "đã khai xong đủ việc máy thật #1075"))

    # 1078 kho Drive: timer phải giữ disabled tới khi dấu chết = 0 sau lượt xóa
    # đã duyệt + dong-bo sạch. Bật sớm là lỗi cổng, không phải việc tay.
    has_guard = "kho-drive-tat" in install_script and "banin-kho-drive.timer" in install_script
    has_cleanup = "don-dau-chet" in _read(root, "trung_tam/kho_drive.py") or "don-dau-chet" in admin_read
    store_timer = str(declared.get("kho_timer") or "").strip().lower()
    dead_markers = declared.get("kho_dau_chet")
    dead_markers = dead_markers if isinstance(dead_markers, int) and not isinstance(dead_markers, bool) else None
    if not (has_guard and has_cleanup):
        out.append(_gate("1078", "chua_dat",
                        "thiếu guard kho-drive-tat trong cai_van_hanh.sh hoặc lệnh don-dau-chet — deploy có thể bật lại timer"))
    elif store_timer == "enabled" and dead_markers != 0:
        out.append(_gate("1078", "loi",
                        "timer kho Drive đang enabled khi dấu chết chưa khai bằng 0 — tắt lại ngay (kho-drive-tat + disable --now), chưa xóa dấu khi Walter chưa duyệt"))
    elif store_timer == "enabled" and dead_markers == 0:
        out.append(_gate("1078", "dat", "dấu chết = 0 và timer kho Drive đã bật lại sau dong-bo sạch"))
    elif store_timer in ("disabled", "masked", "masked-runtime"):
        # masked/masked-runtime (cai_van_hanh.sh giữ nguyên qua deploy, lát 25/12): enable thẳng bị
        # systemctl từ chối — bước cuối phải unmask rồi chạy lại cai_van_hanh.sh để unit được ghi và bật.
        start_again = ("systemctl unmask banin-kho-drive.timer + chạy lại cai_van_hanh.sh"
                   if store_timer.startswith("masked") else "rm kho-drive-tat + enable timer")
        step = ("liệt kê don-dau-chet, Walter duyệt số, xóa đúng câu xác nhận kèm sao lưu .drive/, "
                f"liệt kê lại dau_chet=0, dong-bo tay sạch, mới {start_again}")
        if dead_markers is not None:
            step = f"dấu chết khai {dead_markers}; " + step
        if declared.get("kho_xoa_da_duyet") is True:
            step = "Walter đã duyệt lượt xóa; " + step
        out.append(_gate("1078", "cho_nguoi",
                        f"timer kho Drive {store_timer} đúng chốt (deploy không tự bật lại nhờ guard kho-drive-tat)",
                        step))
    else:
        out.append(_gate("1078", "cho_nguoi",
                        "chưa khai trạng thái timer kho Drive — trước deploy phải kiểm systemctl is-enabled banin-kho-drive.timer là disabled/masked/masked-runtime",
                        "khai kho_timer/kho_dau_chet từ lượt kiểm thật; giữ timer tắt, không xóa dấu chết khi Walter chưa duyệt số liệu liệt kê"))

    # 1081 backlog: chưa có điều kiện kích hoạt thì hoãn có chủ đích.
    triggered_raw = declared.get("backlog_kich_hoat")
    triggered_raw = [str(x).upper() for x in triggered_raw] if isinstance(triggered_raw, list) else []
    triggered = [x for x in BACKLOG if x in triggered_raw]
    if triggered:
        out.append(_gate("1081", "cho_nguoi",
                        "backlog đã có điều kiện kích hoạt: " + ", ".join(triggered),
                        "xếp lịch riêng cho mục đã kích hoạt; mục chưa kích hoạt giữ nguyên, không làm sớm"))
    else:
        out.append(_gate("1081", "hoan",
                        "backlog chưa kích hoạt (KT-11 khi đụng file lớn/tuyến mới, PC-3 khi cần WAL+S3, PC-9 khi có xã thứ hai, PC-10 khi nâng Nuxt UI/bảng lớn chậm thật; gỡ Python không chờ 30 ngày — đủ gate parity ≥20 lượt so khớp/≥3 ngày/0 lệch/0 lỗi 5xx + cover kỹ scenario là rút fallback ngay theo chốt 28/12/2026)"))


    # PaddleOCR-VL-1.8: hoãn theo chốt — chỉ nhắc, không coi là chưa đạt.
    if "PaddleOCR" in _read(root, "docs/ke-hoach-cai-thien.md"):
        out.append(_gate("PADDLEOCR", "hoan", "PaddleOCR-VL-1.8 hoãn sau backlog theo chốt; chỉ thử Bước 4 / phiếu viết tay khi Walter đưa lên"))
    else:
        out.append(_gate("PADDLEOCR", "hoan", "PaddleOCR-VL-1.8 hoãn sau backlog theo chốt (#1077)"))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Kiểm cổng vận hành #1072/#1074/#1075/#1076/#1077/#1078/#1081 — chạy khô, chỉ đọc, không bật gì.")
    parser.add_argument("--goc", dest="root", metavar="GOC", default=str(Path(__file__).resolve().parent.parent),
                    help="gốc kho mã (mặc định: thư mục cha của scripts/)")
    parser.add_argument("--tep-env", dest="env_file", metavar="TEP_ENV", action="append", default=[],
                    help="tệp env để xét công tắc + có SAO_LUU_VAN_TAY hay không (lặp lại được; không in bí mật)")
    parser.add_argument("--trang-thai", dest="state", metavar="STATUS", help="tệp JSON khai trạng thái máy chủ thật / số đo (chỉ boolean, ngày, tên timer)")
    parser.add_argument("--chi", dest="only", metavar="CHI", help="chỉ kiểm các mã này, cách nhau dấu phẩy (vd PC-1,BM-13)")
    parser.add_argument("--json", action="store_true", help="in JSON thay vì bảng chữ")
    parser.add_argument("--ngat", dest="strict", action="store_true",
                    help="thoát mã 1 nếu còn mục chưa đạt / lỗi / chờ người (dùng làm cổng trước deploy)")
    args = parser.parse_args(argv)
    declared = {}
    if args.state:
        declared = json.loads(Path(args.state).read_text(encoding="utf-8"))
    results = check_gates(args.root, read_env(args.env_file), declared)
    if args.only:
        wanted = {x.strip().upper() for x in args.only.split(",") if x.strip()}
        unknown = sorted(wanted - set(GATE_CODES))
        if unknown:
            print(f"mã cổng không có: {', '.join(unknown)} (có: {', '.join(GATE_CODES)})", file=sys.stderr)
            return 2
        results = [row for row in results if row["ma"] in wanted]
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for row in results:
            print(f"[{row['trang_thai']}] {row['ma']}: {row['chi_tiet']}")
            if row["viec_tay"]:
                print(f"    việc tay: {row['viec_tay']}")
    if args.strict and any(row["trang_thai"] not in ("dat", "hoan") for row in results):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
