"""VH-6: chọn test theo phần thay đổi cho lượt kiểm nhanh mỗi PR.

Đọc danh sách file đổi (mỗi dòng một đường dẫn, hoặc --tu-git <base>..<head>),
in JSON: pytest (danh sách đường dẫn/glob), vitest (bool: ui/web),
vitest_vo (bool: trang vỏ vo_app), cargo (crate),
node_test (bool: test node của extension VBDLIS), phu_thuoc (bool),
can_kiem_tong (bool + lý do), can_chay_may_chinh (bool: có phần nào phải
chạy trên máy chạy riêng không — #1347 lát 3, job chọn test trên hosted
runner đọc khóa này; selector rỗng thì cổng Kiểm nhanh xanh hosted,
không xếp hàng chờ may-chinh). Không chắc thì can_kiem_tong
thay vì đoán thiếu. Kiểm tổng kiem.yml vẫn chạy tay trước deploy/gộp đợt.
"""
import argparse, json, re, subprocess, sys

# trung_tam/(routers/)<ten>.py -> từ khóa tìm test trong tests/may_chu_trung_tam/
# (ve_tai: glob test_*ve_tai*.py không khớp file nào — vé tải kiểm qua gói ZIP/
# hai tiến trình/báo cáo, đợt 39 #1045; khoa_chung: glob test_*khoa_chung*.py
# cũng không khớp — khóa chung kiểm qua hai tiến trình/báo cáo Drive, đợt 41;
# dang_lam: glob test_*dang_lam*.py không khớp — ai-đang-làm kiểm qua rà soát, đợt 42;
# tep_dia_ban: glob test_*tep_dia_ban*.py không khớp — cây tệp kiểm qua Bước 1/chia-gộp, đợt 43;
# cap_dia_ban: glob test_*cap_dia_ban*.py không khớp — chữ thôn/TDP kiểm qua báo cáo/quản trị địa bàn, đợt 45;
# dau_tep: glob test_*dau_tep*.py không khớp — header tên file kiểm ở test_dau_tai_ve, đợt 49;
# so_xlsx: glob test_*so_xlsx*.py không khớp — phép so xlsx kiểm qua test phủ Rust, đợt 51;
# ung_dung: glob test_*ung_dung*.py không khớp — dựng app kiểm qua test bảo mật/cấu hình, đợt 58;
# ra_soat_anh: glob chỉ khớp test cửa Rust — ảnh trang bản Python kiểm qua test hồ sơ, đợt 91)
# doi_chieu_chu: glob test_*doi_chieu_chu*.py không khớp — bảng đối chiếu chủ kiểm qua test chu_don, đợt 76)
# trang_dau: glob test_*trang_dau*.py không khớp — trang đầu kiểm ở test bản app, đợt 70)
# csdl: glob test_*csdl*.py không khớp — cổng phiên/thoát LIKE kiểm qua test chặn cạn bể/thoát LIKE, đợt 69)
KEYWORD = {
    "ban_do": ["ban_do", "trang_thai_don"], "viec": ["viec", "cua_rust"],
    "tho": ["tho", "cua_rust"], "tiep_nhan": ["tiep_nhan"],
    "nhap_don": ["nhap_don"], "dia_ban": ["dia_ban", "vbdlis"],
    "quan_tri": ["quan_tri", "vbdlis"],
    # viec_tam không có test riêng: lượt dọn/đường dẫn tạm kiểm ở test
    # doc_phieu (viec_tam.don) + lam_viec_rust (parity lượt quét)
    "viec_tam": ["doc_phieu", "lam_viec_rust"],
    "ve_tai": ["goi_zip", "hai_tien_trinh", "bao_cao"],
    "khoa_chung": ["hai_tien_trinh", "bao_cao_drive"],
    "dang_lam": ["ra_soat"],
    "tep_dia_ban": ["buoc_1", "chia_gop"],
    "cap_dia_ban": ["bao_cao", "quan_tri_dia_ban", "so_theo_doi_thon"],
    "loi": ["bao_mat", "ban_sao_may_quan_tri"],
    "so_xlsx": ["phu_rust"],
    "dau_tep": ["dau_tai_ve"],
    "phan_loai_phu": ["phan_loai_sheet", "phu_rust"],
    "ung_dung": ["bao_mat", "cau_hinh"],
    "ra_soat_anh": ["ra_soat_anh", "ho_so"],
    # quan_tri_xoa: glob test_*quan_tri_xoa*.py chỉ khớp test cửa Rust —
    # tuyến Hạn lưu kiểm thêm qua test xoa_ho_so (đợt 88 #1045)
    "quan_tri_xoa": ["quan_tri_xoa", "xoa_ho_so"],
    "doi_chieu_chu": ["chu_don"],
    "su_kien": ["dong_bo", "cua_rust_su_kien"],
    "trang_dau": ["ban_app"],
    "csdl": ["chan_can_be", "thoat_like"],
    # dong_bo_tdp: glob test_*dong_bo_tdp*.py không khớp — đồng bộ TDP kiểm
    # qua test_dong_bo + trạng thái đơn (đợt 52)
    "dong_bo_tdp": ["dong_bo", "trang_thai_don"],
    # lich_bao_cao_ngay: glob chỉ khớp test parity Rust, lịch 23:00 còn kiểm ở
    # test tiến độ báo cáo ngày + lịch nền (đợt 75 #1045)
    "lich_bao_cao_ngay": ["lich_bao_cao_ngay", "tien_do_bao_cao_ngay", "lich_nen", "hai_tien_trinh"],
    # goi_ma (routers): tuyến bộ Rust máy thợ kiểm ở test ban_tho (đợt 95)
    "goi_ma": ["goi_ma", "ban_tho"],
    # tripod: glob test_*tripod*.py chỉ khớp test cửa Rust, trạng thái tripod
    # trong CSDL kiểm qua hai tiến trình (đợt 61)
    "tripod": ["tripod", "hai_tien_trinh"],
    # theo_doi_thon/so_theo_doi_sheet: glob test_*theo_doi_thon*.py và
    # test_*so_theo_doi_sheet*.py không khớp file nào — sổ theo thôn/Sheet
    # kiểm ở test_so_theo_doi_thon + test_theo_doi + cửa Rust (Kiểm tổng #745:
    # đổi tên _ma->_modules, _cfg->_config sót chỗ gọi mà Kiểm nhanh không bắt)
    "theo_doi_thon": ["so_theo_doi_thon", "theo_doi", "cua_rust"],
    "so_theo_doi_sheet": ["so_theo_doi_thon", "muc_luc_drive", "drive_sheet_rust"],
    # quan_tri_nguoi: glob test_*quan_tri_nguoi*.py không khớp file nào — quản trị
    # người dùng/quyền/thiết bị kiểm ở test danh tính + ma trận phân quyền +
    # phiên điện thoại (đợt 100 #1045)
    "quan_tri_nguoi": ["danh_tinh", "ma_tran_phan_quyen", "phien_dien_thoai"],
    # tim: glob test_*tim*.py khớp test tìm + cửa Rust, nhưng check_center
    # gọi helper nội bộ của tim nên kiểm thêm test kiểm trùng (đợt 106 #1045)
    "tim": ["tim", "kiem_trung"],
    # lich_su_doc: glob test_*lich_su_doc*.py không khớp file nào — đọc lịch sử
    # từng ô kiểm ở test lịch sử API (đợt 107 #1045)
    "lich_su_doc": ["lich_su_api"],
    # kho_tep: glob test_*kho_tep*.py không khớp file nào — kho tệp kiểm ở
    # test kho Drive (nhập/mở/tải về/dấu) + gói ZIP (CRC32 lưu đệm, đợt 108 #1045)
    "kho_tep": ["kho_drive", "goi_zip"],
    # __main__: glob test_*__main__*.py không khớp file nào — điểm vào
    # python -m trung_tam kiểm ở test nền (hạn dừng/ba luồng nền) +
    # test quan sát (nhật ký truy cập, đợt 113 #1045)
    "__main__": ["nen", "quan_sat"],
    # thu_rust: glob test_*thu_rust*.py không khớp file nào — chạy thử nhị
    # phân phủ phân loại kiểm ở test phủ Rust (đợt 114 #1045)
    "thu_rust": ["phu_rust"],
    # don_phien: glob test_*don_phien*.py không khớp file nào — ghi đơn vào
    # phiên ddk kiểm ở test nhập đơn web (đợt 119 #1045)
    "don_phien": ["nhap_don"],
}

# Workflow phụ (tự động hoá PR/issue, quét bảo mật lịch tuần) + cấu hình .github
# không phải cổng kiểm/dựng: Kiểm tổng không kiểm được YAML của chúng nên ánh xạ
# tới test kiểm cấu hình .github. Workflow cổng/dựng (kiem, kiem-nhanh riêng ở
# dưới, rust) và workflow lạ vẫn can_kiem_tong. dung-dist ánh xạ
# test cấu hình .github từ 21/12/2026: test khóa nó không đẩy thẳng main (Protect main).
# arm64 ánh xạ cùng test từ 25/12/2026 (#1454 Dependabot actions/cache 4.3.0 ->
# 6.1.0 đỏ Kiểm nhanh chỉ vì can_kiem_tong): Kiểm tổng không chạy arm64.yml
# (chỉ workflow_dispatch / push main đổi rust/** trên ubuntu-24.04-arm), phần
# kiểm được là YAML hợp lệ + ghim SHA đầy đủ + permissions, đúng test cấu hình
# .github — như vbdlis.yml từ 16/12/2026.
CONFIG_GITHUB = {
    ".github/dependabot.yml", ".github/labeler.yml", ".gitleaksignore",
    ".github/workflows/gan-nhan-pr.yml", ".github/workflows/quet-bao-mat.yml",
    ".github/workflows/tu-mo-pr.yml", ".github/workflows/tu-gop-pr.yml",
    ".github/workflows/cap-nhat-branch.yml", ".github/workflows/bao-ci-pr.yml",
    # dong-bo-project/dong-issue đã gộp vào gan-nhan-pr (#1347 lát 2),
    # bao-ci-pr/tao-issue-flake đã gộp vào tu-gop-pr (#1347 lát sau CI)
    # và bị xoá: giữ ánh xạ ở đây, nếu bỏ thì chính diff xoá các file
    # này rơi vào nhánh "đổi workflow khác" và bị bắt Kiểm tổng oan.
    ".github/workflows/dong-bo-project.yml", ".github/workflows/dong-issue.yml",
    ".github/workflows/tao-issue-flake.yml", ".github/workflows/vbdlis.yml",
    ".github/workflows/dung-dist.yml", ".github/workflows/arm64.yml",
    # deslop-please tuần (#1672): workflow lịch tuần không chặn PR như
    # quet-bao-mat/codeql, Kiểm tổng không chạy nó — test cấu hình .github
    # khoá lịch tuần + ghim version/sha256 + baseline là đủ.
    ".github/workflows/deslop.yml",
    # CodeQL tuần (#1347): workflow lịch tuần + tay, Kiểm tổng không chạy nó —
    # test cấu hình .github khoá lịch tuần/config paths-ignore là đủ (PR #1708
    # đỏ Kiểm nhanh chỉ vì can_kiem_tong khi thêm config-file).
    ".github/workflows/codeql.yml", ".github/codeql/codeql-config.yml",
    # Issue template (#1674 bỏ docs trùng sửa contact link/trường kế hoạch):
    # Kiểm tổng không kiểm được YAML template, test cấu hình .github là đủ —
    # không ánh xạ thì PR chỉ sửa template đỏ Kiểm nhanh vì can_kiem_tong.
    ".github/ISSUE_TEMPLATE/config.yml", ".github/ISSUE_TEMPLATE/tinh-nang.yml",
}

# Thư mục crate khác tên package cargo: crates/py là package banin_loi_py
# (lib test=false, cầu PyO3 kiểm bằng tests/test_loi_rust.py). Đưa thẳng tên
# thư mục vào cargo -p làm Kiểm nhanh #212 (PR #1128) đỏ "package ID
# specification `py` did not match any packages", glob tests/test_*py*.py
# cũng không khớp file nào.
SPECIAL_CRATES = {"py": ("banin_loi_py", ["tests/test_loi_rust.py"])}

# 02/01/2027 (#1934/#1935/#1936 Dependabot nâng actions/setup-node,
# actions/cache, actions/setup-python): diff kiem.yml/rust.yml chỉ đổi dòng
# ghim `uses: <action>@<SHA 40>` của CÙNG action thì không bắt Kiểm tổng —
# bắt Kiểm tổng cho chính workflow Kiểm tổng là vòng tròn, còn phần kiểm
# được (YAML, ghim SHA đầy đủ + chú thích bản, permissions) đã có
# test_cau_hinh_github + test_luot_nhanh + test_chay_subset_ci ở Kiểm nhanh,
# và Kiểm tổng chạy tay trên main trước deploy vẫn chạy bản action mới.
# Đổi bất kỳ dòng nào khác (run/with/trigger/job...), đổi sang action khác,
# hay workflow lạ: vẫn can_kiem_tong như cũ. Chỉ xét khi có diff thật
# (--tu-git); choose() nhận danh sách file trần thì giữ nguyên hành vi cũ.
PIN_ONLY_WORKFLOWS = {".github/workflows/kiem.yml", ".github/workflows/rust.yml"}
_PIN_LINE = re.compile(r"^\s*-?\s*uses:\s*([\w./-]+)@[0-9a-f]{40}\s*(#.*)?$")

def action_pin_only_files(diff_text):
    """File trong PIN_ONLY_WORKFLOWS mà mọi dòng +/- của diff đều là dòng
    ghim uses: của cùng một tập action (bỏ/thêm khớp nhau)."""
    removed, added, bad = {}, {}, set()
    current = None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:].strip()
            continue
        if current not in PIN_ONLY_WORKFLOWS or line.startswith(("---", "+++")):
            continue
        if line[:1] not in ("+", "-"):
            continue
        m = _PIN_LINE.match(line[1:])
        if not m:
            bad.add(current); continue
        (removed if line[0] == "-" else added).setdefault(current, []).append(m.group(1))
    return {f for f in PIN_ONLY_WORKFLOWS
            if f not in bad and removed.get(f)
            and sorted(removed[f]) == sorted(added.get(f, []))}

def choose(files, pin_only_workflows=()):
    pytest, cargo, reason = set(), set(), []
    vitest = vitest_shell = dependencies = needs_full = node_test = False
    for f in files:
        f = f.replace("\\", "/").strip()
        if not f:
            continue
        if f == "scripts/ci/dau_cache.py":
            pytest.add("tests/test_dau_cache_ci.py"); continue
        if f == "scripts/ci/chay_subset.py":
            pytest.add("tests/test_chay_subset_ci.py"); continue
        if f.startswith("scripts/ci/") or f in (".github/workflows/kiem-nhanh.yml", "docs/ci/kiem-nhanh.yml"):
            # khoá docs/workflow không chạy ở Kiểm tổng nữa (#1671): Kiểm nhanh phải bắt đủ họ CI
            pytest.update({"tests/test_chon_test_nhanh.py", "tests/test_luot_nhanh.py",
                           "tests/test_chay_subset_ci.py", "tests/test_cau_hinh_github.py"})
            continue
        if f == "scripts/check_new_identifiers.py":
            pytest.add("tests/test_check_new_identifiers.py"); continue
        if f == "scripts/dem_tuyen.py":
            pytest.update({"tests/test_dem_tuyen.py", "tests/test_tai_lieu_khop_ma.py"}); continue
        if f.startswith("ci/deslop/"):
            # baseline deslop-please (#1672): test cấu hình .github khoá
            # đủ 3 file baseline khớp matrix workflow
            pytest.add("tests/test_cau_hinh_github.py"); continue
        if f in CONFIG_GITHUB or f == "LICENSE":
            # LICENSE: test cấu hình GitHub khóa giấy phép ApacheNC-1.0 +
            # metadata package.json khớp, không tự chặn Kiểm tổng
            pytest.add("tests/test_cau_hinh_github.py"); continue
        if f.startswith(".github/workflows/"):
            pytest.update({"tests/test_cau_hinh_github.py", "tests/test_luot_nhanh.py",
                           "tests/test_chay_subset_ci.py"})
            if f not in pin_only_workflows:
                needs_full = True; reason.append(f"đổi workflow khác: {f}")
            continue
        if f in (".gitignore", ".editorconfig") or f.endswith(("/.gitignore", "/.editorconfig")):
            # chỉ quy tắc bỏ qua file của git / định dạng editor, không mã chạy: như docs, không chạy test
            # (PR #1062 thêm mẫu bí mật vào .gitignore bị chặn CẦN KIỂM TỔNG; PR #1126 thêm .editorconfig
            # cũng bị chặn như vậy ở Kiểm nhanh #215); Kiểm tổng trước deploy vẫn bắt nếu lỡ bỏ qua file cần thiết
            continue
        if f.startswith(("data/templates/vbdlis/", "mau/")):
            # ví dụ VBDLIS Cẩm Lý (PR #1174 gộp mau/ vào data/templates/vbdlis/):
            # không code nạp trực tiếp, test xuất dữ liệu kiểm hình dạng
            pytest.add("tests/may_chu_trung_tam/test_vbdlis_xuat_du_lieu.py"); continue
        if f.startswith("ba-nin-quet/"):
            # app Quét riêng (Swift/Kotlin/C#), workflow Kiểm nhanh paths-ignore thư mục này;
            # PR trộn file app + file khác vẫn kiểm phần khác, không tự chặn Kiểm tổng
            continue
        if f.startswith("docs/") or f.endswith(".md"):
            # khoá docs không chạy ở Kiểm tổng (#1671): README + docs/*.md (đúng phạm vi
            # test_tai_lieu_khop_ma đọc) phải qua test khớp mã ở Kiểm nhanh; docs con (docs/changelog/, docs/ci/) thì nhẹ
            if f == "README.md" or (f.startswith("docs/") and "/" not in f[5:] and f.endswith(".md")):
                pytest.add("tests/test_tai_lieu_khop_ma.py")
            continue
        if f.startswith("ui/web/"):
            vitest = True
            # nhãn Vue/i18n/token khoá ở test tài liệu khớp mã (không còn ở Kiểm tổng, #1671)
            if f in ("ui/web/src/ngon-ngu.ts", "ui/web/src/assets/main.css",
                     "ui/web/src/components/chung/ban-do/ban-do-leaflet.ts",
                     "ui/web/src/components/quan_tri_ban_do/MucBoBanDo.vue",
                     "ui/web/src/pages/ban_do.vue"):
                pytest.add("tests/test_tai_lieu_khop_ma.py")
            continue
        if f.startswith("vo_app/") and not f.startswith("vo_app/src-tauri/"):
            # trang vỏ desktop (Vue/Vite riêng, không dùng chung ui/web):
            # Kiểm tổng không dựng vo_app nên Kiểm nhanh phải tự chạy
            # build + Vitest của vỏ (#1047/#1710); src-tauri (Rust Tauri)
            # chưa CI nào dựng nên vẫn rơi xuống can_kiem_tong ở cuối
            vitest_shell = True
            continue
        if f.startswith("tools/vbdlis-dien-nhanh/"):
            # extension MV3 (JS thuần, không build): test bằng node --test ở
            # tools/vbdlis-dien-nhanh/tests/*.test.js (chay_test_nhanh chạy);
            # .md của extension đã qua nhánh docs/.md ở trên
            node_test = True
            continue
        if f.startswith("rust/thu-nghiem/"):
            # crate thử nghiệm rời (không thuộc workspace rust/, không vào bản dựng):
            # đổi phụ thuộc ở đây ánh xạ kiểm phụ thuộc, không tự chặn Kiểm tổng
            dependencies = True; continue
        if f.startswith("rust/crates/"):
            crate = f.split("/")[2]
            package, pytest_crate = SPECIAL_CRATES.get(crate, (crate, [
                f"tests/test_*{crate}*.py",
                f"tests/may_chu_trung_tam/test_*{crate}_rust*.py",
            ]))
            cargo.add(package)
            # chỉ test gốc + parity *_rust ở máy chủ: glob đệ quy kéo cả test máy chủ
            # thường trùng tên crate (crate cau_hinh -> test_vbdlis_cau_hinh.py,
            # 6 lỗi fixture may_khach ở Kiểm nhanh PR #1116; cùng kiểu Kiểm nhanh #55);
            # parity cửa đã có dòng test_cua_rust* riêng ở dưới
            pytest.update(pytest_crate)
            pytest.add("tests/may_chu_trung_tam/test_cua_rust*.py")
            continue
        if f in ("rust/Cargo.toml", "rust/Cargo.lock"):
            # Dependabot crates: dựng/test crate chính + parity cửa thay vì tự chặn;
            # Kiểm tổng trước deploy vẫn là cổng cuối cho nâng phụ thuộc
            dependencies = True; cargo.add("may_chu")
            pytest.add("tests/may_chu_trung_tam/test_cua_rust*.py"); continue
        if f == "rust/so_gd5.py":
            # script đo tay so phần ảnh/OCR Python/Rust trên ảnh thật, không
            # thuộc workspace/bản dựng, Kiểm tổng không chạy nó: phần ảnh
            # kiểm bằng test anh_rust
            pytest.add("tests/test_anh_rust.py"); continue
        if f == "rust/so_ban_do.py":
            # script đo tay so bản đồ Python/Rust, không thuộc workspace/bản dựng,
            # Kiểm tổng không chạy nó: phần bản đồ kiểm bằng test ban_do_rust
            pytest.update({"tests/test_ban_do_rust.py", "tests/test_ban_do.py"}); continue
        if f == "rust/so_buoc4.py":
            # script đo tay so Bước 4 Python/Rust, không thuộc workspace/bản dựng,
            # Kiểm tổng không chạy nó: chấm điểm bộ chuẩn kiểm bằng test OCR
            pytest.add("tests/test_ocr_modules.py"); continue
        if f in ("rust/so_ban_do.py", "rust/so_dxf_long.py"):
            # script đo tay so bản đồ/DXF Python/Rust, không thuộc bản dựng,
            # Kiểm tổng không chạy chúng: phần bản đồ kiểm bằng test ban_do
            pytest.add("tests/test_ban_do.py"); continue
        if f == "rust/so_buoc4_lenh.py":
            # script đo tay lệnh Bước 4 Python/Rust, như so_buoc4.py ở trên
            pytest.add("tests/test_ocr_modules.py"); continue
        if f.startswith("rust/"):
            needs_full = True; reason.append(f"đổi nền Rust: {f}"); continue
        if f.startswith("tests/"):
            if "/test_" in f or f.split("/")[-1].startswith("test_"):
                pytest.add(f)
            elif f == "tests/quet_nhan_vue.py":
                # bộ quét nhãn Vue dùng chung của test tài liệu khớp mã
                pytest.add("tests/test_tai_lieu_khop_ma.py")
            elif f == "tests/conftest.py":
                # fixture/watchdog dùng chung: test chó canh treo (#1155) khóa phần
                # hẹn giờ; Kiểm tổng trước deploy vẫn là cổng cuối cho fixture còn lại
                pytest.add("tests/test_cho_canh_treo.py")
            elif f == "tests/may_chu_trung_tam/http_that.py":
                # hạ tầng HTTP thật dùng chung của bộ test máy chủ: nhóm parity cửa
                # chạy qua nó nhiều nhất + test khóa retry/cổng flake socket;
                # Kiểm tổng trước deploy vẫn là cổng cuối
                pytest.add("tests/may_chu_trung_tam/test_cua_rust*.py")
                pytest.add("tests/test_gioi_han_keepalive.py")
            elif f.startswith("tests/may_chu_trung_tam/do_") and f.endswith(".py"):
                # script đo tay so hai bản, không test nào import, Kiểm tổng cũng
                # không chạy chúng: không ánh xạ test (sửa keep-alive Kiểm #723)
                pass
            elif f == "tests/llm_gia.py":
                # máy chủ LLM giả dùng chung: test đếm token chạm đường ghi
                # số đếm của llm_ocr qua nó; Kiểm tổng trước deploy là cổng cuối
                pytest.add("tests/test_llm_so_token.py")
            elif f == "tests/may_chu_trung_tam/may_chu_thu.py":
                # máy chủ thử thật dùng chung của nhóm parity cửa Rust (đổi tên
                # định danh #1045 chạm dòng vá toa_do.has_rapidocr): chạy nhóm
                # test_cua_rust qua nó thay vì tự chặn Kiểm tổng, như http_that
                pytest.add("tests/may_chu_trung_tam/test_cua_rust*.py")
            elif f == "tests/may_chu_trung_tam/so_cua.py":
                # bộ so parity dùng chung của các test_cua_rust_* — chạy nhóm đó thay vì tự chặn
                pytest.add("tests/may_chu_trung_tam/test_cua_rust*.py")
            elif f.startswith("tests/so_buoc/") and f.endswith(".py"):
                # helper/ca của bộ so hai lệnh, chỉ test_so_buoc chạy chúng
                pytest.add("tests/so_buoc/test_so_buoc.py")
            else:
                needs_full = True; reason.append(f"đổi hạ tầng test: {f}")
            continue
        if f in ("requirements.txt", "requirements-cpu.txt", "requirements-e2e.txt", "constraints.txt",
                 "trung_tam/requirements.txt", "ui/web/package.json",
                 "ui/web/package-lock.json", "vo_app/package.json",
                 "vo_app/package-lock.json", "vo_app/src-tauri/Cargo.toml",
                 "vo_app/src-tauri/Cargo.lock"):
            dependencies = True
            vitest = vitest or f.startswith("ui/")
            vitest_shell = vitest_shell or f.startswith("vo_app/")
            continue
        if "migrations" in f or f.endswith(".sql"):
            pytest.add("tests/may_chu_trung_tam/test_nen*.py")
            pytest.add("tests/may_chu_trung_tam/test_*trang_thai_don*.py")
            continue
        if f in ("trung_tam/kiem_tra_sheet_tdp.py", "trung_tam/doi_chieu_lech_tdp.py"):
            # kiểm khô/đối chiếu sheet TDP: test ở gốc tests/, nhánh trung_tam
            # generic chỉ tìm tests/may_chu_trung_tam nên không khớp file nào
            pytest.add("tests/test_kiem_tra_sheet_tdp.py")
            pytest.add("tests/test_doi_chieu_lech_tdp.py"); continue
        if f == "trung_tam/sheet_tdp.py":
            # ánh xạ TDP -> sheet Drive: test ở gốc tests/ (kiểm tra sheet +
            # đồng bộ trạng thái đơn), glob may_chu_trung_tam không khớp (đợt 52)
            pytest.add("tests/test_kiem_tra_sheet_tdp.py")
            pytest.add("tests/test_dong_bo_trang_thai_don.py"); continue
        if f == "trung_tam/tai_len.py":
            # nhận thân tải tệp: test than_tam ở gốc tests/, glob
            # test_*tai_len*.py không khớp file nào (đợt 53)
            pytest.add("tests/test_bao_mat_1029_1033_1034.py")
            pytest.add("tests/may_chu_trung_tam/test_*bao_mat*.py"); continue
        if f == "trung_tam/ho_so_quet.py":
            # giải nén ZIP hồ sơ quét: test trần byte thực ở gốc tests/ + test cửa Rust ZIP
            pytest.add("tests/test_bao_mat_1029_1033_1034.py")
            pytest.add("tests/may_chu_trung_tam/test_cua_rust_zip_ho_so_quet.py"); continue
        if f == "trung_tam/giai_ma.py":
            # giải mã PDF tiến trình con: test riêng ở gốc tests/ + test tải lên
            # trước quyền ở may_chu_trung_tam, glob generic không khớp (đợt 101 #1045)
            pytest.add("tests/test_giai_ma.py")
            pytest.add("tests/may_chu_trung_tam/test_tai_len_truoc_quyen.py"); continue
        if f == "trung_tam/trien_khai/dang_nhap_drive.py":
            # cấp token Drive cho sao lưu: parity Rust ở gốc tests/ (glob
            # generic chỉ tìm may_chu_trung_tam nên không khớp), lệnh ghi
            # token kiểm ở test_van_hanh, so Gmail kho ở test_kho_drive_rest
            # (đợt 115 #1045)
            pytest.add("tests/test_dang_nhap_drive_rust.py")
            pytest.add("tests/may_chu_trung_tam/test_van_hanh.py")
            pytest.add("tests/test_kho_drive_rest.py"); continue
        if f == "trung_tam/trien_khai/phat_hanh_android.py":
            # phát hành APK Android: test ban.json/hỏi lại máy chủ ở
            # test_ban_app, parity Rust ở test_trien_khai_lenh_rust — glob
            # generic test_*phat_hanh_android*.py không khớp file nào
            # (đợt 116 #1045)
            pytest.add("tests/may_chu_trung_tam/test_ban_app.py")
            pytest.add("tests/may_chu_trung_tam/test_trien_khai_lenh_rust.py"); continue
        if f == "trung_tam/trien_khai/phat_hanh_goi.py":
            # phát hành gói mã: glob generic chỉ khớp parity Rust
            # test_phat_hanh_goi_rust, sót test_goi_ma (tao_goi_json/
            # phan_cua) (đợt 117 #1045)
            pytest.add("tests/may_chu_trung_tam/test_goi_ma.py")
            pytest.add("tests/may_chu_trung_tam/test_phat_hanh_goi_rust.py"); continue
        if f == "trung_tam/kiem_office.py":
            # kiểm zip-bomb Office: test ở gốc tests/, nhánh trung_tam generic
            # chỉ tìm tests/may_chu_trung_tam nên không khớp file nào (đợt 46)
            pytest.add("tests/test_kiem_office.py"); continue
        if f == "trung_tam/routers/suc_khoe.py":
            # sức khỏe: test cửa Rust ở may_chu_trung_tam + test bảo mật
            # _is_internal ở gốc tests/ (đợt 80)
            pytest.add("tests/may_chu_trung_tam/test_*suc_khoe*.py")
            pytest.add("tests/test_bao_mat_1029_1033_1034.py"); continue
        if f in ("trung_tam/tho.py", "trung_tam/day_len.py"):
            # trần thân trả lời JSON máy thợ / đẩy lên (#1029): test ở gốc
            # tests/, glob generic chỉ tìm may_chu_trung_tam nên sót
            pytest.add("tests/test_bao_mat_1029_1033_1034.py")
            stem = f.split("/")[-1].removesuffix(".py")
            for kw in KEYWORD.get(stem, [stem]):
                pytest.add(f"tests/may_chu_trung_tam/test_*{kw}*.py")
            continue
        if f.startswith("trung_tam/"):
            stem = f.split("/")[-1].removesuffix(".py")
            for kw in KEYWORD.get(stem, [stem]):
                pytest.add(f"tests/may_chu_trung_tam/test_*{kw}*.py")
            continue
        if f == "ui/core/ky_bu.py":
            # ky_bu: glob test_*ky_bu*.py không khớp file nào — ngày in trên
            # đơn (form_date) kiểm qua đẩy sổ đơn ở test_day_len_so_don
            # (đợt 198 #1045)
            pytest.add("tests/may_chu_trung_tam/test_day_len_so_don.py"); continue
        if f == "ui/core/tien_do_hien.py":
            # tien_do_hien: glob test_*tien_do_hien*.py không khớp file nào —
            # khuôn Tiến độ kiểm ở test_tien_do + test_bao_cao_ngay (đợt 177 #1045)
            pytest.add("tests/test_tien_do.py")
            pytest.add("tests/test_bao_cao_ngay.py"); continue
        if f == "ui/core/logview.py":
            # logview: glob test_*logview*.py không khớp file nào — gom dòng
            # log theo hồ sơ kiểm ở test_ui_core, nút tải log + mã dòng ở
            # test_log_buoc4_gon (đợt 199 #1045)
            pytest.add("tests/test_ui_core.py")
            pytest.add("tests/test_log_buoc4_gon.py"); continue
        if f == "ui/core/tien_trinh.py":
            # tien_trinh: glob test_*tien_trinh*.py chỉ khớp test riêng, sót
            # caller câu kết quả OCR theo đơn vị (test_ocr_lai_chua_xong +
            # test_ocr_theo_don_vi) và giờ máy (test_rs_cac_buoc) (đợt 200 #1045)
            pytest.add("tests/test_tien_trinh.py")
            pytest.add("tests/test_ocr_lai_chua_xong.py")
            pytest.add("tests/test_ocr_theo_don_vi.py")
            pytest.add("tests/test_rs_cac_buoc.py"); continue
        if f == "ui/core/so_nen.py":
            # so_nen (lõi): glob test_*so_nen*.py ở gốc tests/ chỉ khớp test
            # riêng, sót test máy chủ trung_tam/so_nen.cau dùng
            # status_message/LOG_FILE của lõi (đợt 201 #1045)
            pytest.add("tests/test_so_nen.py")
            pytest.add("tests/may_chu_trung_tam/test_so_nen.py"); continue
        if f.endswith(".py"):
            stem = f.split("/")[-1].removesuffix(".py")
            # chỉ test ở gốc tests/: glob đệ quy kéo cả test máy chủ trùng tên (ui/core/ban_do.py
            # -> tests/may_chu_trung_tam/test_ban_do.py, lỗi fixture phien ở Kiểm nhanh #55);
            # mã máy chủ đã có nhánh trung_tam/ ở trên ánh xạ riêng
            pytest.add(f"tests/test_*{stem}*.py")
            continue
        needs_full = True; reason.append(f"không ánh xạ được: {f}")
    result = {"pytest": sorted(pytest), "vitest": vitest, "vitest_vo": vitest_shell,
               "cargo": sorted(cargo),
               "node_test": node_test,
               "phu_thuoc": dependencies, "can_kiem_tong": needs_full, "ly_do": reason}
    result["can_chay_may_chinh"] = need_run_machine_main(result)
    return result

def need_run_machine_main(result):
    # #1347 lát 3: chỉ khi selector hoàn toàn rỗng (docs/.md trừ README,
    # .gitignore/.editorconfig, ba-nin-quet trộn PR, script đo tay do_*.py)
    # mới được bỏ qua máy chạy riêng. can_kiem_tong/phu_thuoc vẫn phải qua
    # máy chính để đỏ kèm lý do / giữ nguyên hành vi cũ, không nới tiêu chí.
    return bool(result["pytest"] or result["vitest"] or result.get("vitest_vo")
                or result["cargo"]
                or result["node_test"] or result["phu_thuoc"]
                or result["can_kiem_tong"])

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tu-git", help="khoảng commit, vd origin/main...HEAD")
    parser.add_argument("files", nargs="*")
    a = parser.parse_args()
    files = a.files
    pin_only = ()
    if a.tu_git:
        files = subprocess.check_output(
            ["git", "diff", "--name-only", a.tu_git], text=True).splitlines()
        pin_only = action_pin_only_files(subprocess.check_output(
            ["git", "diff", "--unified=0", a.tu_git, "--",
             *sorted(PIN_ONLY_WORKFLOWS)], text=True))
    if not files:
        files = sys.stdin.read().splitlines()
    print(json.dumps(choose(files, pin_only), ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
