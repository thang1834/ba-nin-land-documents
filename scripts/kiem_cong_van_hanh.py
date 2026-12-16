"""Kiểm cổng vận hành còn lại của #1076 / #1077 — CHẠY KHÔ, chỉ đọc, không bật gì.

Gom các mục mã đã xong nhưng còn chờ máy chủ thật / số đo thật / người quản trị
(PC-1, PC-2, BM-3, BM-13, VH-9, KT-5, PC-8, CN-8, BM-10, PaddleOCR-VL-1.8 hoãn)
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
   "model_nho_9router": false, "dai_cat_lap_lai": false}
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
          "PC-8", "CN-8", "BM-10", "PADDLEOCR")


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
    co_bat = []
    if re.search(r"^LLM_NHO_DEM_PROMPT\s*=\s*True", config, re.M):
        co_bat.append("LLM_NHO_DEM_PROMPT (a) — đo thật không trúng nhớ đệm, không bật")
    if re.search(r"^LLM_CAT_VUNG_VIET_TAY\s*=\s*True", config, re.M) and tt.get("dai_cat_lap_lai") is not True:
        co_bat.append("LLM_CAT_VUNG_VIET_TAY (c) bật trước lượt lặp lại trên hồ sơ thật")
    m_nho = re.search(r"^LLM_MODEL_NHO\s*=\s*'([^']*)'", config, re.M)
    if m_nho and m_nho.group(1) and tt.get("model_nho_9router") is not True:
        co_bat.append("LLM_MODEL_NHO (b) đặt trước khi đo model nhỏ cùng nhà cung cấp trong 9router")
    if co_bat:
        out.append(_muc("PC-8", "loi", "; ".join(co_bat)))
    else:
        out.append(_muc("PC-8", "cho_nguoi", "ba cờ bước hai đang tắt đúng chốt: (a) không bật, (b) chờ model nhỏ, (c) chờ lượt lặp lại",
                        "đo (b) khi 9router có model nhỏ cùng nhà cung cấp; lặp lại (c) trên hồ sơ thật rồi mới xét bật"))

    # CN-8: số đo thật + ngưỡng chốt trước khi bật DOI_CHIEU_TRUONG / TO_O_CAN_XEM.
    if not (Path(goc) / "scripts/ty_le_sua.py").is_file():
        out.append(_muc("CN-8", "chua_dat", "thiếu scripts/ty_le_sua.py (số đo tỷ lệ người sửa, chỉ đọc)"))
    elif tt.get("so_do_ty_le_sua") is True and tt.get("nguong_cn8_chot") is True:
        out.append(_muc("CN-8", "dat", "đã khai chạy số đo thật + chốt ngưỡng; bật DOI_CHIEU_TRUONG và TO_O_CAN_XEM theo ngưỡng đó"))
    else:
        out.append(_muc("CN-8", "cho_nguoi", "chưa khai đủ số đo thật + ngưỡng chốt; hai cờ giữ tắt",
                        "chạy scripts/ty_le_sua.py (chỉ đọc) trên bản sao CSDL thật, chốt ngưỡng với Walter, rồi mới bật hai cờ"))

    # BM-10: bảng văn bản cho phép mục 7 + danh sách loại ảnh được gửi.
    m_gui = re.search(r"^LLM_DUOC_GUI\s*=\s*\(([^)]*)\)", config, re.M)
    loai_gui = m_gui.group(1).strip() if m_gui else "(không thấy LLM_DUOC_GUI)"
    chua_ghi = bao_mat.count("*chưa ghi*")
    if tt.get("van_ban_cho_phep_llm") is True and chua_ghi == 0:
        out.append(_muc("BM-10", "dat", f"văn bản cho phép đã ghi; LLM_DUOC_GUI = ({loai_gui})"))
    else:
        out.append(_muc("BM-10", "cho_nguoi",
                        f"bảng văn bản cho phép còn {chua_ghi} ô chưa ghi; LLM_DUOC_GUI = ({loai_gui})",
                        "quản trị điền số/ngày văn bản ở bao-mat-luu-tru.md mục 7; bớt loại ảnh văn bản không gồm khỏi config.LLM_DUOC_GUI (và hằng Rust cùng tên)"))

    # PaddleOCR-VL-1.8: hoãn theo chốt — chỉ nhắc, không coi là chưa đạt.
    if "PaddleOCR" in bang_viec or "PaddleOCR" in _doc(goc, "docs/ke-hoach-cai-thien.md"):
        out.append(_muc("PADDLEOCR", "hoan", "PaddleOCR-VL-1.8 hoãn sau backlog theo chốt; chỉ thử Bước 4 / phiếu viết tay khi Walter đưa lên"))
    else:
        out.append(_muc("PADDLEOCR", "hoan", "PaddleOCR-VL-1.8 hoãn sau backlog theo chốt (#1077)"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kiểm cổng vận hành #1076/#1077 — chạy khô, chỉ đọc, không bật gì.")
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
