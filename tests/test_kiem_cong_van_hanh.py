"""Cổng vận hành #1072/#1074/#1075/#1076/#1077/#1078/#1081 (scripts/kiem_cong_van_hanh.py): chạy khô, chỉ đọc,
không bật hạn lưu/timer, không đặt khóa, không in bí mật. Dữ liệu giả trong tmp."""
import importlib.util
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "kiem_cong_van_hanh", ROOT / "scripts" / "kiem_cong_van_hanh.py")
K = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(K)
TODAY = date(2026, 12, 15)


def _fake_root(tmp_path, *, install_extra="", config_extra="", wf="uses: actions/checkout@v7\n",
             page_rs=None, frame_rs=None, can_xem_ts=None, llm_rs=None):
    """Kho giả tối thiểu đủ mọi mục ở trạng thái chờ người / chưa đạt thấy được."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "trung_tam" / "trien_khai").mkdir(parents=True)
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / "ui" / "web").mkdir(parents=True)
    (tmp_path / "docs/ke-hoach-cai-thien.md").write_text("PaddleOCR-VL-1.8 hoãn\n", encoding="utf-8")
    (tmp_path / "docs/quan-tri-may-chu.md").write_text(
        "pg_stat_statements CREATE EXTENSION so_do_tuyen\n", encoding="utf-8")
    (tmp_path / "docs/bao-mat-luu-tru.md").write_text("| *chưa ghi* |\n", encoding="utf-8")
    (tmp_path / "docs/so-tay-su-co.md").write_text("## Diễn tập mỗi quý\n| | |\n", encoding="utf-8")
    (tmp_path / "trung_tam/trien_khai/cai_van_hanh.sh").write_text(
        "SAO_LUU_VAN_TAY\nbanin-bao-cao-ngay\nbanin-so-theo-doi-sheet\nbanin-phan-loai-sheet\n"
        "kho-drive-tat banin-kho-drive.timer\n"
        "systemctl enable -q --now banin-sao-luu.timer banin-han-luu.timer\n" + install_extra,
        encoding="utf-8")
    (tmp_path / "scripts/config.py").write_text(
        "LLM_SEND_ALLOWED = ('gcn', 'gt', 'don', 'phieu_ke_thua')\n"
        "LLM_CACHE_PROMPT = False\nLLM_SMALL_MODEL = ''\nLLM_CROP_HANDWRITING_REGION = False\n"
        + config_extra, encoding="utf-8")
    (tmp_path / "scripts/ty_le_sua.py").write_text("# chỉ đọc\n", encoding="utf-8")
    (tmp_path / "trung_tam/kho_drive.py").write_text("# don-dau-chet\n", encoding="utf-8")
    (tmp_path / "trung_tam/anh_so.py").write_text("LOAI_SO = 'anh_trang'\n", encoding="utf-8")
    (tmp_path / ".github/workflows/kiem.yml").write_text(wf, encoding="utf-8")
    (tmp_path / "ui/web/package.json").write_text('{"allowScripts": {"esbuild@0.27.7": true}}',
                                                  encoding="utf-8")
    # Hằng hai bản (#1077): mặc định tắt / khớp Python ở trên; test truyền bản khác để xét bật sớm / lệch.
    step4_dir = tmp_path / "rust/crates/banin/src/buoc_4"
    step4_dir.mkdir(parents=True)
    (step4_dir / "trang.rs").write_text(page_rs if page_rs is not None else
        "pub const LLM_CACHE_PROMPT: bool = false;\n"
        'pub const LLM_SMALL_MODEL: &str = "";\n'
        "pub const LLM_CROP_HANDWRITING_REGION: bool = false;\n", encoding="utf-8")
    (step4_dir / "khung.rs").write_text(frame_rs if frame_rs is not None else
        "pub const DOI_CHIEU_TRUONG: bool = false;\n", encoding="utf-8")
    review_dir = tmp_path / "ui/web/src/components/ra_soat_ocr"
    review_dir.mkdir(parents=True)
    (review_dir / "can-xem.ts").write_text(can_xem_ts if can_xem_ts is not None else
        "export const TO_O_CAN_XEM = false\n", encoding="utf-8")
    llm_ocr_dir = tmp_path / "rust/crates/llm_ocr/src"
    llm_ocr_dir.mkdir(parents=True)
    (llm_ocr_dir / "lib.rs").write_text(llm_rs if llm_rs is not None else
        'pub const LLM_SEND_ALLOWED: &[&str] = &["gcn", "gt", "don", "phieu_ke_thua"];\n',
        encoding="utf-8")
    return tmp_path


def _by_code(results):
    return {row["ma"]: row for row in results}


def test_default_every_gate_needs_machine_owner_all_waiting_human_not_report_pass(tmp_path):
    results = _by_code(K.check_gates(_fake_root(tmp_path), {}, {}, TODAY))
    assert results["PC-1"]["trang_thai"] == "cho_nguoi"
    assert results["PC-2"]["trang_thai"] == "cho_nguoi"
    assert results["BM-13"]["trang_thai"] == "cho_nguoi"  # tat mặc định, chưa bật
    assert results["KT-5"]["trang_thai"] == "cho_nguoi"
    assert results["KT-5-LICH"]["trang_thai"] == "cho_nguoi"  # lịch Rust mặc định tắt
    assert results["CN-8"]["trang_thai"] == "cho_nguoi"
    assert results["BM-10"]["trang_thai"] == "cho_nguoi"
    assert results["PADDLEOCR"]["trang_thai"] == "hoan"
    for code in ("1072", "1072-D2", "1074", "1075", "1078"):
        assert results[code]["trang_thai"] == "cho_nguoi", code
    assert results["1081"]["trang_thai"] == "hoan"
    # Chốt 28/12/2026: gỡ Python không chờ 30 ngày, đủ gate là rút ngay.
    assert "không chờ 30 ngày" in results["1081"]["chi_tiet"]
    assert "sau 30 ngày Rust ổn" not in results["1081"]["chi_tiet"]


def test_bm3_action_pin_tag_and_npm_ci_report_not_yet_pass(tmp_path):
    root = _fake_root(tmp_path, wf="uses: actions/checkout@v7\n- run: npm ci\n")
    (root / "scripts/ci").mkdir()
    (root / "scripts/ci/cach_ly_may_chay.ps1").write_text("# giả\n", encoding="utf-8")
    bm3 = _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]
    assert bm3["trang_thai"] == "chua_dat"
    assert "actions/checkout@v7" in bm3["chi_tiet"]
    assert "allowScripts" in bm3["chi_tiet"]


def test_bm3_pin_sha_and_npm_block_script_then_only_left_manual_task(tmp_path):
    sha = "a" * 40
    root = _fake_root(tmp_path, wf=f"uses: actions/checkout@{sha}\n- run: npm ci --ignore-scripts\n")
    (root / "scripts/ci").mkdir()
    (root / "scripts/ci/cach_ly_may_chay.ps1").write_text("# giả\n", encoding="utf-8")
    assert _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]["trang_thai"] == "cho_nguoi"
    # Cài gói ghim đúng bản / qua constraints thì không hở; không ghim thì chưa đạt (#1076).
    (root / ".github/workflows/kiem.yml").write_text(
        f"uses: actions/checkout@{sha}\n- run: npm install -g npm@11.17.0\n"
        "- run: python -m pip install -q -r requirements.txt -c constraints.txt\n"
        "- run: python -m pip install pip-audit==2.10.1\n", encoding="utf-8")
    assert _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]["trang_thai"] == "cho_nguoi"
    (root / ".github/workflows/kiem.yml").write_text(
        f"uses: actions/checkout@{sha}\n- run: npm install -g npm\n"
        "- run: python -m pip install requests\n", encoding="utf-8")
    bm3 = _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]
    assert bm3["trang_thai"] == "chua_dat" and "chưa ghim bản" in bm3["chi_tiet"]
    # Tên viết tắt / trình cài khác là cùng một lỗ (31/12/2026 #1076): pip3,
    # npm i/add, cargo install, npx — ghim đúng bản thì qua, không ghim thì đỏ.
    (root / ".github/workflows/kiem.yml").write_text(
        f"uses: actions/checkout@{sha}\n- run: npm i -g npm@11.17.0\n"
        "- run: pip3 install pip-audit==2.10.1\n"
        "- run: cargo install cargo-deny --version 0.18.4 --locked\n"
        "- run: pipx install pip-audit==2.10.1\n"
        "- run: pipx run --spec pip-audit==2.10.1 pip-audit\n"
        "- run: npx -y prettier@3.4.2 --check .\n", encoding="utf-8")
    assert _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]["trang_thai"] == "cho_nguoi"
    (root / ".github/workflows/kiem.yml").write_text(
        f"uses: actions/checkout@{sha}\n- run: npm add -g npm\n"
        "- run: pip3 install requests\n"
        "- run: cargo install cargo-deny --locked\n"
        "- run: pipx install pip-audit\n"
        "- run: pipx run pip-audit\n"
        "- run: npx prettier --check .\n", encoding="utf-8")
    bm3 = _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]
    assert bm3["trang_thai"] == "chua_dat"
    for lenh in ("npm add -g npm", "pip3 install requests",
                 "cargo install cargo-deny", "pipx install pip-audit",
                 "pipx run pip-audit", "npx prettier"):
        assert lenh in bm3["chi_tiet"], lenh


def test_retention_trial_on_and_value_is(tmp_path):
    root = _fake_root(tmp_path)
    assert _by_code(K.check_gates(root, {"TRUNG_TAM_HAN_LUU": "thu"}, {}, TODAY))["BM-13"]["trang_thai"] == "cho_nguoi"
    # bat chưa khai kiểm lượt thu = bật sớm; đủ thu + máy quản trị mới đạt (#1076)
    assert _by_code(K.check_gates(root, {"TRUNG_TAM_HAN_LUU": "bat"}, {}, TODAY))["BM-13"]["trang_thai"] == "loi"
    trial_only = {"han_luu_thu_da_kiem": True}
    assert _by_code(K.check_gates(root, {"TRUNG_TAM_HAN_LUU": "bat"}, trial_only, TODAY))["BM-13"]["trang_thai"] == "cho_nguoi"
    full = {"han_luu_thu_da_kiem": True, "han_luu_may_quan_tri": "bat"}
    assert _by_code(K.check_gates(root, {"TRUNG_TAM_HAN_LUU": "bat"}, full, TODAY))["BM-13"]["trang_thai"] == "dat"
    assert _by_code(K.check_gates(root, {"TRUNG_TAM_HAN_LUU": "xoa-het"}, {}, TODAY))["BM-13"]["trang_thai"] == "loi"


def test_fingerprint_task_right_format_pass_invalid_format_error_and_not_print_value(tmp_path):
    root = _fake_root(tmp_path)
    # vân tay đúng dạng chưa đủ: còn bản sao khóa + thử khôi phục bản mã hóa (#1076)
    valid = _by_code(K.check_gates(root, {"SAO_LUU_VAN_TAY": "ab12-cd34-ef56-7890"}, {}, TODAY))["PC-2"]
    assert valid["trang_thai"] == "cho_nguoi" and "ab12" not in json.dumps(valid)
    declared = {"khoa_sao_luu_may_quan_tri": True, "sao_luu_ma_hoa_thu": True}
    full = _by_code(K.check_gates(root, {"SAO_LUU_VAN_TAY": "ab12-cd34-ef56-7890"}, declared, TODAY))["PC-2"]
    assert full["trang_thai"] == "dat" and "ab12" not in json.dumps(full)
    invalid = _by_code(K.check_gates(root, {"SAO_LUU_VAN_TAY": "khong-dung"}, {}, TODAY))["PC-2"]
    assert invalid["trang_thai"] == "loi" and "khong-dung" not in json.dumps(invalid)


def test_read_env_drop_secret_only_keep_switch(tmp_path):
    path = tmp_path / "x.env"
    path.write_text("TRUNG_TAM_DB_URL=postgresql://bi-mat\nTRUNG_TAM_HAN_LUU=thu\n"
                   "SAO_LUU_VAN_TAY=ab12-cd34-ef56-7890\n", encoding="utf-8")
    env = K.read_env([str(path)])
    assert "TRUNG_TAM_DB_URL" not in env
    assert env["TRUNG_TAM_HAN_LUU"] == "thu"


def test_kt5_deploy_self_on_timer_is_error(tmp_path):
    root = _fake_root(tmp_path, install_extra="systemctl enable banin-bao-cao-ngay.timer\n")
    assert _by_code(K.check_gates(root, {}, {}, TODAY))["KT-5"]["trang_thai"] == "loi"


def test_kt5_pass_when_declared_full_timer_and_queue_manual(tmp_path):
    declared = {"timer_bat": list(K.BACKGROUND_TIMERS)}
    results = _by_code(K.check_gates(_fake_root(tmp_path), {"TRUNG_TAM_NEN_HANG_VIEC": "1"}, declared, TODAY))
    assert results["KT-5"]["trang_thai"] == "dat"


def test_pc8_on_flag_before_measure_is_error(tmp_path):
    root = _fake_root(tmp_path, config_extra="LLM_CACHE_PROMPT = True\n")
    # dòng True sau dòng False: regex tìm thấy dòng bật (khai lại) — vẫn phải báo
    assert _by_code(K.check_gates(root, {}, {}, TODAY))["PC-8"]["trang_thai"] == "loi"


def test_vh9_drill_within_quarter_pass_over_quarter_not_yet_pass(tmp_path):
    root = _fake_root(tmp_path)
    within = _by_code(K.check_gates(root, {}, {"dien_tap_khoi_phuc": "2026-11-01"}, TODAY))["VH-9"]
    overdue = _by_code(K.check_gates(root, {}, {"dien_tap_khoi_phuc": "2026-01-01"}, TODAY))["VH-9"]
    assert within["trang_thai"] == "dat" and overdue["trang_thai"] == "chua_dat"


def test_cn8_and_bm10_pass_when_declared_full(tmp_path):
    root = _fake_root(tmp_path)
    (root / "docs/bao-mat-luu-tru.md").write_text("| đã ghi |\n", encoding="utf-8")
    declared = {"so_do_ty_le_sua": True, "nguong_cn8_chot": True, "van_ban_cho_phep_llm": True}
    results = _by_code(K.check_gates(root, {}, declared, TODAY))
    assert results["CN-8"]["trang_thai"] == "dat" and results["BM-10"]["trang_thai"] == "dat"


def test_pc8_queue_rust_on_early_is_error(tmp_path):
    # bật ở bản Rust (trang.rs) dù Python vẫn tắt vẫn là bật sớm
    for page_rs, flag_name in (
            ("pub const LLM_CACHE_PROMPT: bool = true;\n", "LLM_CACHE_PROMPT"),
            ("pub const LLM_CROP_HANDWRITING_REGION: bool = true;\n", "LLM_CROP_HANDWRITING_REGION"),
            ('pub const LLM_SMALL_MODEL: &str = "model-nho";\n', "LLM_SMALL_MODEL")):
        root = _fake_root(tmp_path / flag_name, page_rs=page_rs)
        pc8 = _by_code(K.check_gates(root, {}, {}, TODAY))["PC-8"]
        assert pc8["trang_thai"] == "loi" and flag_name in pc8["chi_tiet"], flag_name


def test_pc8_model_small_quote_double_and_declared_full_then_not_error(tmp_path):
    # LLM_SMALL_MODEL nháy kép ở Python cũng phải bắt (trước chỉ xét nháy đơn)
    root = _fake_root(tmp_path / "kep", config_extra='LLM_SMALL_MODEL = "model-nho"\n')
    assert _by_code(K.check_gates(root, {}, {}, TODAY))["PC-8"]["trang_thai"] == "loi"
    # khai đủ số đo thì (b)/(c) bật không còn lỗi; (a) vẫn lỗi kể cả khi khai đủ
    root2 = _fake_root(tmp_path / "du",
                    page_rs="pub const LLM_CACHE_PROMPT: bool = false;\n"
                             'pub const LLM_SMALL_MODEL: &str = "model-nho";\n'
                             "pub const LLM_CROP_HANDWRITING_REGION: bool = true;\n")
    declared = {"model_nho_9router": True, "dai_cat_lap_lai": True}
    assert _by_code(K.check_gates(root2, {}, declared, TODAY))["PC-8"]["trang_thai"] == "cho_nguoi"
    root3 = _fake_root(tmp_path / "a", page_rs="pub const LLM_CACHE_PROMPT: bool = true;\n")
    assert _by_code(K.check_gates(root3, {}, declared, TODAY))["PC-8"]["trang_thai"] == "loi"


def test_cn8_on_flag_early_is_error_on_after_declared_full_then_pass(tmp_path):
    for name, kw in (("rust", {"frame_rs": "pub const DOI_CHIEU_TRUONG: bool = true;\n"}),
                    ("ts", {"can_xem_ts": "export const TO_O_CAN_XEM = true\n"})):
        root = _fake_root(tmp_path / name, **kw)
        cn8 = _by_code(K.check_gates(root, {}, {}, TODAY))["CN-8"]
        assert cn8["trang_thai"] == "loi", name
        # khai một trong hai (số đo / ngưỡng) vẫn là bật sớm
        one_only = _by_code(K.check_gates(root, {}, {"so_do_ty_le_sua": True}, TODAY))["CN-8"]
        assert one_only["trang_thai"] == "loi", name
        complete = {"so_do_ty_le_sua": True, "nguong_cn8_chot": True}
        assert _by_code(K.check_gates(root, {}, complete, TODAY))["CN-8"]["trang_thai"] == "dat", name


def test_bm10_mismatch_two_side_is_error_missing_one_side_not_yet_pass(tmp_path):
    mismatched = _fake_root(tmp_path / "lech",
                    llm_rs='pub const LLM_SEND_ALLOWED: &[&str] = &["gcn", "gt", "don"];\n')
    bm10 = _by_code(K.check_gates(mismatched, {}, {"van_ban_cho_phep_llm": True}, TODAY))["BM-10"]
    assert bm10["trang_thai"] == "loi" and "phieu_ke_thua" in bm10["chi_tiet"]
    missing_rs = _fake_root(tmp_path / "thieu-rs", llm_rs="// chưa khai hằng\n")
    assert _by_code(K.check_gates(missing_rs, {}, {}, TODAY))["BM-10"]["trang_thai"] == "chua_dat"
    missing_py = _fake_root(tmp_path / "thieu-py")
    (missing_py / "scripts/config.py").write_text("LLM_CACHE_PROMPT = False\n", encoding="utf-8")
    assert _by_code(K.check_gates(missing_py, {}, {}, TODAY))["BM-10"]["trang_thai"] == "chua_dat"
    # khớp hai bản nhưng văn bản chưa ghi vẫn chờ người, chi tiết nói rõ khớp
    matching = _by_code(K.check_gates(_fake_root(tmp_path / "khop"), {}, {}, TODAY))["BM-10"]
    assert matching["trang_thai"] == "cho_nguoi" and "hai bản khớp" in matching["chi_tiet"]


def test_main_strict_and_only_filter_code(tmp_path, capsys):
    root = _fake_root(tmp_path)
    assert K.main(["--goc", str(root), "--chi", "PC-1,BM-13", "--ngat"]) == 1
    output = capsys.readouterr().out
    assert "PC-1" in output and "BM-10" not in output
    assert K.main(["--goc", str(root), "--chi", "PADDLEOCR", "--ngat", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["trang_thai"] == "hoan"


def test_bm3_pull_request_machine_github_not_report_open_fork(tmp_path):
    # (e) chỉ máy chạy tự quản mới hở máy chính; workflow ubuntu-latest có
    # pull_request (đồng bộ project, đóng issue...) không phải điểm hở BM-3.
    sha = "a" * 40
    wf = (f"on:\n  pull_request:\njobs:\n  x:\n    runs-on: ubuntu-latest\n"
          f"    steps:\n      - uses: actions/checkout@{sha}\n")
    root = _fake_root(tmp_path, wf=wf)
    (root / "scripts/ci").mkdir()
    (root / "scripts/ci/cach_ly_may_chay.ps1").write_text("# giả\n", encoding="utf-8")
    assert _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]["trang_thai"] == "cho_nguoi"


def test_bm3_machine_self_hosted_missing_block_fork_report_not_yet_pass(tmp_path):
    sha = "a" * 40
    wf = (f"on:\n  pull_request:\njobs:\n  x:\n    runs-on: [self-hosted, Windows]\n"
          f"    steps:\n      - uses: actions/checkout@{sha}\n")
    root = _fake_root(tmp_path, wf=wf)
    (root / "scripts/ci").mkdir()
    (root / "scripts/ci/cach_ly_may_chay.ps1").write_text("# giả\n", encoding="utf-8")
    bm3 = _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]
    assert bm3["trang_thai"] == "chua_dat" and "fork" in bm3["chi_tiet"]
    # thêm điều kiện chặn fork thì hết hở
    (root / ".github/workflows/kiem.yml").write_text(
        wf.replace("runs-on:", "if: github.event.pull_request.head.repo.full_name == github.repository\n    runs-on:"),
        encoding="utf-8")
    assert _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]["trang_thai"] == "cho_nguoi"


def test_1072_deploy_needs_check_full_right_commit_and_walter_approval(tmp_path):
    root = _fake_root(tmp_path)
    mismatched = {"commit_deploy": "cb05596", "kiem_tong_xanh_commit": "b122d3f",
            "walter_chot_deploy": True}
    assert _by_code(K.check_gates(root, {}, mismatched, TODAY))["1072"]["trang_thai"] == "loi"
    complete = {"commit_deploy": "cb0559605", "kiem_tong_xanh_commit": "cb05596",
          "walter_chot_deploy": True}
    assert _by_code(K.check_gates(root, {}, complete, TODAY))["1072"]["trang_thai"] == "dat"
    missing_approval = dict(complete, walter_chot_deploy=False)
    assert _by_code(K.check_gates(root, {}, missing_approval, TODAY))["1072"]["trang_thai"] == "cho_nguoi"
    # mã commit quá ngắn / không phải hex: tiền tố "e" khớp oan mọi commit bắt đầu bằng e → lỗi cổng, không đạt
    for bad in (dict(complete, kiem_tong_xanh_commit="e"), dict(complete, commit_deploy="cb0559"),
                 dict(complete, kiem_tong_xanh_commit="cb0559g"), dict(complete, commit_deploy="main")):
        assert _by_code(K.check_gates(root, {}, bad, TODAY))["1072"]["trang_thai"] == "loi", bad


def test_1072_d2_approve_diff_before_owner_trial_is_error(tmp_path):
    root = _fake_root(tmp_path)
    wrong_order = {"d2_diff_duyet": True}
    assert _by_code(K.check_gates(root, {}, wrong_order, TODAY))["1072-D2"]["trang_thai"] == "loi"
    complete = {"d2_chu_thu_duyet": True, "d2_diff_duyet": True}
    assert _by_code(K.check_gates(root, {}, complete, TODAY))["1072-D2"]["trang_thai"] == "dat"


def test_1074_1075_only_pass_when_declared_full(tmp_path):
    root = _fake_root(tmp_path)
    declared = {"gd5_hoan_tat": True,
          "may_that": {key: True for key, _ in K.REAL_MACHINE_TASKS}}
    results = _by_code(K.check_gates(root, {}, declared, TODAY))
    assert results["1074"]["trang_thai"] == "dat" and results["1075"]["trang_thai"] == "dat"
    missing = _by_code(K.check_gates(root, {}, {"may_that": {"cn6": True}}, TODAY))["1075"]
    assert missing["trang_thai"] == "cho_nguoi" and "MicroStation" in missing["viec_tay"]


def test_1074_gd5_detail_partial_and_contradiction(tmp_path):
    root = _fake_root(tmp_path)
    full = {key: True for key, _ in K.GD5_TASKS}
    assert _by_code(K.check_gates(root, {}, {"gd5": full}, TODAY))["1074"]["trang_thai"] == "dat"
    partial = _by_code(K.check_gates(root, {}, {"gd5": {"c2_anh_trang_that": True}}, TODAY))["1074"]
    assert partial["trang_thai"] == "cho_nguoi" and "1/7" in partial["chi_tiet"]
    assert "QR" in partial["viec_tay"] and "ARM" in partial["viec_tay"]
    clash = {"gd5_hoan_tat": True, "gd5": {"c2_anh_trang_that": True}}
    assert _by_code(K.check_gates(root, {}, clash, TODAY))["1074"]["trang_thai"] == "loi"
    for bad in ({"gd5": True}, {"gd5": {"c2_sai_ten": True}}, {"gd5": {"c2_anh_trang_that": "yes"}}):
        assert _by_code(K.check_gates(root, {}, bad, TODAY))["1074"]["trang_thai"] == "loi"


def test_1078_timer_on_early_is_error_off_right_approval_waiting_approve(tmp_path):
    root = _fake_root(tmp_path)
    early_on = _by_code(K.check_gates(root, {}, {"kho_timer": "enabled"}, TODAY))["1078"]
    assert early_on["trang_thai"] == "loi" and "tắt lại" in early_on["chi_tiet"]
    still_on = {"kho_timer": "enabled", "kho_dau_chet": 15764}
    assert _by_code(K.check_gates(root, {}, still_on, TODAY))["1078"]["trang_thai"] == "loi"
    disabled = _by_code(K.check_gates(root, {}, {"kho_timer": "disabled"}, TODAY))["1078"]
    assert disabled["trang_thai"] == "cho_nguoi" and "Walter duyệt" in disabled["viec_tay"]
    # masked/masked-runtime: cai_van_hanh.sh giữ nguyên qua deploy — cổng phải nhận là tắt đúng chốt
    # (không rơi vào "chưa khai"), việc tay bước cuối là unmask + chạy lại script, không enable thẳng.
    for trang_thai in ("masked", "masked-runtime"):
        masked = _by_code(K.check_gates(root, {}, {"kho_timer": trang_thai}, TODAY))["1078"]
        assert masked["trang_thai"] == "cho_nguoi" and trang_thai in masked["chi_tiet"]
        assert "systemctl unmask banin-kho-drive.timer" in masked["viec_tay"]
    clean = {"kho_timer": "enabled", "kho_dau_chet": 0}
    assert _by_code(K.check_gates(root, {}, clean, TODAY))["1078"]["trang_thai"] == "dat"


def test_1081_trigger_and_only_code_is(tmp_path, capsys):
    root = _fake_root(tmp_path)
    triggered_raw = _by_code(K.check_gates(root, {}, {"backlog_kich_hoat": ["pc-9"]}, TODAY))["1081"]
    assert triggered_raw["trang_thai"] == "cho_nguoi" and "PC-9" in triggered_raw["chi_tiet"]
    assert K.main(["--goc", str(root), "--chi", "1078,9999"]) == 2
    assert "9999" in capsys.readouterr().err
    assert K.main(["--goc", str(root), "--chi", "1081", "--ngat"]) == 0


def test_pc8_cn8_missing_queue_flag_not_yet_pass_not_report_format_off(tmp_path):
    # #1077: hằng cờ bị xóa/đổi tên thì cổng chưa xét được — không báo "đang tắt".
    missing_rs = _fake_root(tmp_path / "thieu-rs", page_rs="// chưa khai hằng\n")
    pc8 = _by_code(K.check_gates(missing_rs, {}, {}, TODAY))["PC-8"]
    assert pc8["trang_thai"] == "chua_dat" and "LLM_CACHE_PROMPT" in pc8["chi_tiet"]
    missing_py = _fake_root(tmp_path / "thieu-py")
    (missing_py / "scripts/config.py").write_text("LLM_SEND_ALLOWED = ('gcn',)\n", encoding="utf-8")
    assert _by_code(K.check_gates(missing_py, {}, {}, TODAY))["PC-8"]["trang_thai"] == "chua_dat"
    missing_cn8 = _fake_root(tmp_path / "thieu-cn8", frame_rs="// chưa khai hằng\n",
                         can_xem_ts="// chưa khai hằng\n")
    cn8 = _by_code(K.check_gates(missing_cn8, {}, {}, TODAY))["CN-8"]
    assert cn8["trang_thai"] == "chua_dat" and "DOI_CHIEU_TRUONG" in cn8["chi_tiet"]
    # cờ bật sớm vẫn là lỗi kể cả khi hằng còn lại thiếu
    enabled = _fake_root(tmp_path / "bat", page_rs="pub const LLM_CACHE_PROMPT: bool = true;\n")
    assert _by_code(K.check_gates(enabled, {}, {}, TODAY))["PC-8"]["trang_thai"] == "loi"


def test_pc1_on_without_check_top_query_not_yet_pass(tmp_path):
    root = _fake_root(tmp_path)
    on_only = _by_code(K.check_gates(root, {}, {"pg_stat_statements": True}, TODAY))["PC-1"]
    assert on_only["trang_thai"] == "cho_nguoi" and "so_do_tuyen" in on_only["chi_tiet"]
    full = {"pg_stat_statements": True, "pg_stat_kiem_tra": True}
    assert _by_code(K.check_gates(root, {}, full, TODAY))["PC-1"]["trang_thai"] == "dat"


def test_kt5_lich_rust_on_early_is_error_full_declared_pass(tmp_path):
    root = _fake_root(tmp_path)
    env = {"BANIN_LICH_RUST": "1"}
    assert _by_code(K.check_gates(root, env, {}, TODAY))["KT-5-LICH"]["trang_thai"] == "loi"
    timer_only = {"timer_bat": ["banin-bao-cao-ngay.timer"]}
    assert _by_code(K.check_gates(root, env, timer_only, TODAY))["KT-5-LICH"]["trang_thai"] == "loi"
    full = dict(timer_only, bao_cao_ngay_timer_mot_dem=True)
    assert _by_code(K.check_gates(root, env, full, TODAY))["KT-5-LICH"]["trang_thai"] == "dat"
    assert _by_code(K.check_gates(root, {"BANIN_LICH_RUST": "bat"}, full, TODAY))["KT-5-LICH"]["trang_thai"] == "loi"
    assert _by_code(K.check_gates(root, {"BANIN_LICH_RUST": "0"}, {}, TODAY))["KT-5-LICH"]["trang_thai"] == "cho_nguoi"


def test_vh9_latest_drill_row_future_and_invalid_date(tmp_path):
    root = _fake_root(tmp_path)
    # bảng ghi thêm dòng mỗi quý: dòng đầu cũ, dòng sau trong quý -> đạt
    (root / "docs/so-tay-su-co.md").write_text(
        "## Diễn tập mỗi quý\n| 2025-01-01 | a |\n| 2026-12-01 | b |\n", encoding="utf-8")
    assert _by_code(K.check_gates(root, {}, {}, TODAY))["VH-9"]["trang_thai"] == "dat"
    future = _by_code(K.check_gates(root, {}, {"dien_tap_khoi_phuc": "2027-01-01"}, TODAY))["VH-9"]
    assert future["trang_thai"] == "loi" and "tương lai" in future["chi_tiet"]
    invalid = _by_code(K.check_gates(root, {}, {"dien_tap_khoi_phuc": "01/12/2026"}, TODAY))["VH-9"]
    assert invalid["trang_thai"] == "loi"


def test_bm3_yaml_workflow_and_quoted_action_tag_reported(tmp_path):
    root = _fake_root(tmp_path)
    (root / "scripts/ci").mkdir()
    (root / "scripts/ci/cach_ly_may_chay.ps1").write_text("# giả\n", encoding="utf-8")
    (root / ".github/workflows/kiem.yml").write_text(
        "uses: actions/checkout@" + "a" * 40 + "\n", encoding="utf-8")
    (root / ".github/workflows/phu.yaml").write_text(
        'steps:\n  - uses: "actions/setup-node@v6"\n', encoding="utf-8")
    bm3 = _by_code(K.check_gates(root, {}, {}, TODAY))["BM-3"]
    assert bm3["trang_thai"] == "chua_dat" and "actions/setup-node@v6" in bm3["chi_tiet"]
