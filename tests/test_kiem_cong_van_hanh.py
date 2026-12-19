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
HOM_NAY = date(2026, 12, 15)


def _goc_gia(tmp_path, *, cai_extra="", config_extra="", wf="uses: actions/checkout@v7\n",
             trang_rs=None, khung_rs=None, can_xem_ts=None, llm_rs=None):
    """Kho giả tối thiểu đủ mọi mục ở trạng thái chờ người / chưa đạt thấy được."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "trung_tam" / "trien_khai").mkdir(parents=True)
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / "ui" / "web").mkdir(parents=True)
    (tmp_path / "docs/bang-viec.md").write_text("PaddleOCR-VL-1.8 hoãn\n", encoding="utf-8")
    (tmp_path / "docs/quan-tri-may-chu.md").write_text(
        "pg_stat_statements CREATE EXTENSION\n", encoding="utf-8")
    (tmp_path / "docs/bao-mat-luu-tru.md").write_text("| *chưa ghi* |\n", encoding="utf-8")
    (tmp_path / "docs/so-tay-su-co.md").write_text("## Diễn tập mỗi quý\n| | |\n", encoding="utf-8")
    (tmp_path / "trung_tam/trien_khai/cai_van_hanh.sh").write_text(
        "SAO_LUU_VAN_TAY\nbanin-bao-cao-ngay\nbanin-so-theo-doi-sheet\nbanin-phan-loai-sheet\n"
        "kho-drive-tat banin-kho-drive.timer\n"
        "systemctl enable -q --now banin-sao-luu.timer banin-han-luu.timer\n" + cai_extra,
        encoding="utf-8")
    (tmp_path / "scripts/config.py").write_text(
        "LLM_DUOC_GUI = ('gcn', 'gt', 'don', 'phieu_ke_thua')\n"
        "LLM_NHO_DEM_PROMPT = False\nLLM_MODEL_NHO = ''\nLLM_CAT_VUNG_VIET_TAY = False\n"
        + config_extra, encoding="utf-8")
    (tmp_path / "scripts/ty_le_sua.py").write_text("# chỉ đọc\n", encoding="utf-8")
    (tmp_path / "trung_tam/kho_drive.py").write_text("# don-dau-chet\n", encoding="utf-8")
    (tmp_path / "trung_tam/anh_so.py").write_text("LOAI_SO = 'anh_trang'\n", encoding="utf-8")
    (tmp_path / ".github/workflows/kiem.yml").write_text(wf, encoding="utf-8")
    (tmp_path / "ui/web/package.json").write_text('{"allowScripts": {"esbuild@0.27.7": true}}',
                                                  encoding="utf-8")
    # Hằng hai bản (#1077): mặc định tắt / khớp Python ở trên; test truyền bản khác để xét bật sớm / lệch.
    buoc4 = tmp_path / "rust/crates/banin/src/buoc_4"
    buoc4.mkdir(parents=True)
    (buoc4 / "trang.rs").write_text(trang_rs if trang_rs is not None else
        "pub const LLM_NHO_DEM_PROMPT: bool = false;\n"
        'pub const LLM_MODEL_NHO: &str = "";\n'
        "pub const LLM_CAT_VUNG_VIET_TAY: bool = false;\n", encoding="utf-8")
    (buoc4 / "khung.rs").write_text(khung_rs if khung_rs is not None else
        "pub const DOI_CHIEU_TRUONG: bool = false;\n", encoding="utf-8")
    ra_soat = tmp_path / "ui/web/src/components/ra_soat_ocr"
    ra_soat.mkdir(parents=True)
    (ra_soat / "can-xem.ts").write_text(can_xem_ts if can_xem_ts is not None else
        "export const TO_O_CAN_XEM = false\n", encoding="utf-8")
    llm_ocr = tmp_path / "rust/crates/llm_ocr/src"
    llm_ocr.mkdir(parents=True)
    (llm_ocr / "lib.rs").write_text(llm_rs if llm_rs is not None else
        'pub const LLM_DUOC_GUI: &[&str] = &["gcn", "gt", "don", "phieu_ke_thua"];\n',
        encoding="utf-8")
    return tmp_path


def _theo_ma(ket):
    return {k["ma"]: k for k in ket}


def test_mac_dinh_moi_muc_can_may_chu_deu_cho_nguoi_khong_bao_dat(tmp_path):
    ket = _theo_ma(K.kiem(_goc_gia(tmp_path), {}, {}, HOM_NAY))
    assert ket["PC-1"]["trang_thai"] == "cho_nguoi"
    assert ket["PC-2"]["trang_thai"] == "cho_nguoi"
    assert ket["BM-13"]["trang_thai"] == "cho_nguoi"  # tat mặc định, chưa bật
    assert ket["KT-5"]["trang_thai"] == "cho_nguoi"
    assert ket["CN-8"]["trang_thai"] == "cho_nguoi"
    assert ket["BM-10"]["trang_thai"] == "cho_nguoi"
    assert ket["PADDLEOCR"]["trang_thai"] == "hoan"
    for ma in ("1072", "1072-D2", "1074", "1075", "1078"):
        assert ket[ma]["trang_thai"] == "cho_nguoi", ma
    assert ket["1081"]["trang_thai"] == "hoan"


def test_bm3_action_ghim_the_va_npm_ci_bao_chua_dat(tmp_path):
    goc = _goc_gia(tmp_path, wf="uses: actions/checkout@v7\n- run: npm ci\n")
    (goc / "scripts/ci").mkdir()
    (goc / "scripts/ci/cach_ly_may_chay.ps1").write_text("# giả\n", encoding="utf-8")
    bm3 = _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["BM-3"]
    assert bm3["trang_thai"] == "chua_dat"
    assert "actions/checkout@v7" in bm3["chi_tiet"]
    assert "allowScripts" in bm3["chi_tiet"]


def test_bm3_ghim_sha_va_npm_chan_script_thi_chi_con_viec_tay(tmp_path):
    sha = "a" * 40
    goc = _goc_gia(tmp_path, wf=f"uses: actions/checkout@{sha}\n- run: npm ci --ignore-scripts\n")
    (goc / "scripts/ci").mkdir()
    (goc / "scripts/ci/cach_ly_may_chay.ps1").write_text("# giả\n", encoding="utf-8")
    assert _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["BM-3"]["trang_thai"] == "cho_nguoi"


def test_han_luu_thu_bat_va_gia_tri_la(tmp_path):
    goc = _goc_gia(tmp_path)
    assert _theo_ma(K.kiem(goc, {"TRUNG_TAM_HAN_LUU": "thu"}, {}, HOM_NAY))["BM-13"]["trang_thai"] == "cho_nguoi"
    assert _theo_ma(K.kiem(goc, {"TRUNG_TAM_HAN_LUU": "bat"}, {}, HOM_NAY))["BM-13"]["trang_thai"] == "dat"
    assert _theo_ma(K.kiem(goc, {"TRUNG_TAM_HAN_LUU": "xoa-het"}, {}, HOM_NAY))["BM-13"]["trang_thai"] == "loi"


def test_van_tay_dung_dang_dat_sai_dang_loi_va_khong_in_gia_tri(tmp_path):
    goc = _goc_gia(tmp_path)
    dung = _theo_ma(K.kiem(goc, {"SAO_LUU_VAN_TAY": "ab12-cd34-ef56-7890"}, {}, HOM_NAY))["PC-2"]
    assert dung["trang_thai"] == "dat" and "ab12" not in json.dumps(dung)
    sai = _theo_ma(K.kiem(goc, {"SAO_LUU_VAN_TAY": "khong-dung"}, {}, HOM_NAY))["PC-2"]
    assert sai["trang_thai"] == "loi" and "khong-dung" not in json.dumps(sai)


def test_doc_env_bo_bi_mat_chi_giu_cong_tac(tmp_path):
    tep = tmp_path / "x.env"
    tep.write_text("TRUNG_TAM_DB_URL=postgresql://bi-mat\nTRUNG_TAM_HAN_LUU=thu\n"
                   "SAO_LUU_VAN_TAY=ab12-cd34-ef56-7890\n", encoding="utf-8")
    env = K.doc_env([str(tep)])
    assert "TRUNG_TAM_DB_URL" not in env
    assert env["TRUNG_TAM_HAN_LUU"] == "thu"


def test_kt5_deploy_tu_bat_timer_la_loi(tmp_path):
    goc = _goc_gia(tmp_path, cai_extra="systemctl enable banin-bao-cao-ngay.timer\n")
    assert _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["KT-5"]["trang_thai"] == "loi"


def test_kt5_dat_khi_khai_du_timer_va_hang_viec(tmp_path):
    tt = {"timer_bat": list(K.TIMER_LICH_NEN)}
    ket = _theo_ma(K.kiem(_goc_gia(tmp_path), {"TRUNG_TAM_NEN_HANG_VIEC": "1"}, tt, HOM_NAY))
    assert ket["KT-5"]["trang_thai"] == "dat"


def test_pc8_bat_co_truoc_so_do_la_loi(tmp_path):
    goc = _goc_gia(tmp_path, config_extra="LLM_NHO_DEM_PROMPT = True\n")
    # dòng True sau dòng False: regex tìm thấy dòng bật (khai lại) — vẫn phải báo
    assert _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["PC-8"]["trang_thai"] == "loi"


def test_vh9_dien_tap_trong_quy_dat_qua_quy_chua_dat(tmp_path):
    goc = _goc_gia(tmp_path)
    trong = _theo_ma(K.kiem(goc, {}, {"dien_tap_khoi_phuc": "2026-11-01"}, HOM_NAY))["VH-9"]
    qua = _theo_ma(K.kiem(goc, {}, {"dien_tap_khoi_phuc": "2026-01-01"}, HOM_NAY))["VH-9"]
    assert trong["trang_thai"] == "dat" and qua["trang_thai"] == "chua_dat"


def test_cn8_va_bm10_dat_khi_khai_du(tmp_path):
    goc = _goc_gia(tmp_path)
    (goc / "docs/bao-mat-luu-tru.md").write_text("| đã ghi |\n", encoding="utf-8")
    tt = {"so_do_ty_le_sua": True, "nguong_cn8_chot": True, "van_ban_cho_phep_llm": True}
    ket = _theo_ma(K.kiem(goc, {}, tt, HOM_NAY))
    assert ket["CN-8"]["trang_thai"] == "dat" and ket["BM-10"]["trang_thai"] == "dat"


def test_pc8_hang_rust_bat_som_la_loi(tmp_path):
    # bật ở bản Rust (trang.rs) dù Python vẫn tắt vẫn là bật sớm
    for trang_rs, ma_co in (
            ("pub const LLM_NHO_DEM_PROMPT: bool = true;\n", "LLM_NHO_DEM_PROMPT"),
            ("pub const LLM_CAT_VUNG_VIET_TAY: bool = true;\n", "LLM_CAT_VUNG_VIET_TAY"),
            ('pub const LLM_MODEL_NHO: &str = "model-nho";\n', "LLM_MODEL_NHO")):
        goc = _goc_gia(tmp_path / ma_co, trang_rs=trang_rs)
        pc8 = _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["PC-8"]
        assert pc8["trang_thai"] == "loi" and ma_co in pc8["chi_tiet"], ma_co


def test_pc8_model_nho_nhay_kep_va_khai_du_thi_khong_loi(tmp_path):
    # LLM_MODEL_NHO nháy kép ở Python cũng phải bắt (trước chỉ xét nháy đơn)
    goc = _goc_gia(tmp_path / "kep", config_extra='LLM_MODEL_NHO = "model-nho"\n')
    assert _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["PC-8"]["trang_thai"] == "loi"
    # khai đủ số đo thì (b)/(c) bật không còn lỗi; (a) vẫn lỗi kể cả khi khai đủ
    goc2 = _goc_gia(tmp_path / "du",
                    trang_rs="pub const LLM_NHO_DEM_PROMPT: bool = false;\n"
                             'pub const LLM_MODEL_NHO: &str = "model-nho";\n'
                             "pub const LLM_CAT_VUNG_VIET_TAY: bool = true;\n")
    tt = {"model_nho_9router": True, "dai_cat_lap_lai": True}
    assert _theo_ma(K.kiem(goc2, {}, tt, HOM_NAY))["PC-8"]["trang_thai"] == "cho_nguoi"
    goc3 = _goc_gia(tmp_path / "a", trang_rs="pub const LLM_NHO_DEM_PROMPT: bool = true;\n")
    assert _theo_ma(K.kiem(goc3, {}, tt, HOM_NAY))["PC-8"]["trang_thai"] == "loi"


def test_cn8_bat_co_som_la_loi_bat_sau_khai_du_thi_dat(tmp_path):
    for ten, kw in (("rust", {"khung_rs": "pub const DOI_CHIEU_TRUONG: bool = true;\n"}),
                    ("ts", {"can_xem_ts": "export const TO_O_CAN_XEM = true\n"})):
        goc = _goc_gia(tmp_path / ten, **kw)
        cn8 = _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["CN-8"]
        assert cn8["trang_thai"] == "loi", ten
        # khai một trong hai (số đo / ngưỡng) vẫn là bật sớm
        mot = _theo_ma(K.kiem(goc, {}, {"so_do_ty_le_sua": True}, HOM_NAY))["CN-8"]
        assert mot["trang_thai"] == "loi", ten
        du = {"so_do_ty_le_sua": True, "nguong_cn8_chot": True}
        assert _theo_ma(K.kiem(goc, {}, du, HOM_NAY))["CN-8"]["trang_thai"] == "dat", ten


def test_bm10_lech_hai_ban_la_loi_thieu_mot_ban_chua_dat(tmp_path):
    lech = _goc_gia(tmp_path / "lech",
                    llm_rs='pub const LLM_DUOC_GUI: &[&str] = &["gcn", "gt", "don"];\n')
    bm10 = _theo_ma(K.kiem(lech, {}, {"van_ban_cho_phep_llm": True}, HOM_NAY))["BM-10"]
    assert bm10["trang_thai"] == "loi" and "phieu_ke_thua" in bm10["chi_tiet"]
    thieu_rs = _goc_gia(tmp_path / "thieu-rs", llm_rs="// chưa khai hằng\n")
    assert _theo_ma(K.kiem(thieu_rs, {}, {}, HOM_NAY))["BM-10"]["trang_thai"] == "chua_dat"
    thieu_py = _goc_gia(tmp_path / "thieu-py")
    (thieu_py / "scripts/config.py").write_text("LLM_NHO_DEM_PROMPT = False\n", encoding="utf-8")
    assert _theo_ma(K.kiem(thieu_py, {}, {}, HOM_NAY))["BM-10"]["trang_thai"] == "chua_dat"
    # khớp hai bản nhưng văn bản chưa ghi vẫn chờ người, chi tiết nói rõ khớp
    khop = _theo_ma(K.kiem(_goc_gia(tmp_path / "khop"), {}, {}, HOM_NAY))["BM-10"]
    assert khop["trang_thai"] == "cho_nguoi" and "hai bản khớp" in khop["chi_tiet"]


def test_main_ngat_va_chi_loc_ma(tmp_path, capsys):
    goc = _goc_gia(tmp_path)
    assert K.main(["--goc", str(goc), "--chi", "PC-1,BM-13", "--ngat"]) == 1
    ra = capsys.readouterr().out
    assert "PC-1" in ra and "BM-10" not in ra
    assert K.main(["--goc", str(goc), "--chi", "PADDLEOCR", "--ngat", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["trang_thai"] == "hoan"


def test_bm3_pull_request_may_github_khong_bao_ho_fork(tmp_path):
    # (e) chỉ máy chạy tự quản mới hở máy chính; workflow ubuntu-latest có
    # pull_request (đồng bộ project, đóng issue...) không phải điểm hở BM-3.
    sha = "a" * 40
    wf = (f"on:\n  pull_request:\njobs:\n  x:\n    runs-on: ubuntu-latest\n"
          f"    steps:\n      - uses: actions/checkout@{sha}\n")
    goc = _goc_gia(tmp_path, wf=wf)
    (goc / "scripts/ci").mkdir()
    (goc / "scripts/ci/cach_ly_may_chay.ps1").write_text("# giả\n", encoding="utf-8")
    assert _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["BM-3"]["trang_thai"] == "cho_nguoi"


def test_bm3_may_tu_quan_thieu_chan_fork_bao_chua_dat(tmp_path):
    sha = "a" * 40
    wf = (f"on:\n  pull_request:\njobs:\n  x:\n    runs-on: [self-hosted, Windows]\n"
          f"    steps:\n      - uses: actions/checkout@{sha}\n")
    goc = _goc_gia(tmp_path, wf=wf)
    (goc / "scripts/ci").mkdir()
    (goc / "scripts/ci/cach_ly_may_chay.ps1").write_text("# giả\n", encoding="utf-8")
    bm3 = _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["BM-3"]
    assert bm3["trang_thai"] == "chua_dat" and "fork" in bm3["chi_tiet"]
    # thêm điều kiện chặn fork thì hết hở
    (goc / ".github/workflows/kiem.yml").write_text(
        wf.replace("runs-on:", "if: github.event.pull_request.head.repo.full_name == github.repository\n    runs-on:"),
        encoding="utf-8")
    assert _theo_ma(K.kiem(goc, {}, {}, HOM_NAY))["BM-3"]["trang_thai"] == "cho_nguoi"


def test_1072_deploy_can_kiem_tong_dung_commit_va_walter_chot(tmp_path):
    goc = _goc_gia(tmp_path)
    lech = {"commit_deploy": "cb05596", "kiem_tong_xanh_commit": "b122d3f",
            "walter_chot_deploy": True}
    assert _theo_ma(K.kiem(goc, {}, lech, HOM_NAY))["1072"]["trang_thai"] == "loi"
    du = {"commit_deploy": "cb0559605", "kiem_tong_xanh_commit": "cb05596",
          "walter_chot_deploy": True}
    assert _theo_ma(K.kiem(goc, {}, du, HOM_NAY))["1072"]["trang_thai"] == "dat"
    thieu_chot = dict(du, walter_chot_deploy=False)
    assert _theo_ma(K.kiem(goc, {}, thieu_chot, HOM_NAY))["1072"]["trang_thai"] == "cho_nguoi"
    # mã commit quá ngắn / không phải hex: tiền tố "e" khớp oan mọi commit bắt đầu bằng e → lỗi cổng, không đạt
    for hong in (dict(du, kiem_tong_xanh_commit="e"), dict(du, commit_deploy="cb0559"),
                 dict(du, kiem_tong_xanh_commit="cb0559g"), dict(du, commit_deploy="main")):
        assert _theo_ma(K.kiem(goc, {}, hong, HOM_NAY))["1072"]["trang_thai"] == "loi", hong


def test_1072_d2_duyet_diff_truoc_chu_thu_la_loi(tmp_path):
    goc = _goc_gia(tmp_path)
    sai_thu_tu = {"d2_diff_duyet": True}
    assert _theo_ma(K.kiem(goc, {}, sai_thu_tu, HOM_NAY))["1072-D2"]["trang_thai"] == "loi"
    du = {"d2_chu_thu_duyet": True, "d2_diff_duyet": True}
    assert _theo_ma(K.kiem(goc, {}, du, HOM_NAY))["1072-D2"]["trang_thai"] == "dat"


def test_1074_1075_chi_dat_khi_khai_du(tmp_path):
    goc = _goc_gia(tmp_path)
    tt = {"gd5_hoan_tat": True,
          "may_that": {khoa: True for khoa, _ in K.MAY_THAT}}
    ket = _theo_ma(K.kiem(goc, {}, tt, HOM_NAY))
    assert ket["1074"]["trang_thai"] == "dat" and ket["1075"]["trang_thai"] == "dat"
    thieu = _theo_ma(K.kiem(goc, {}, {"may_that": {"cn6": True}}, HOM_NAY))["1075"]
    assert thieu["trang_thai"] == "cho_nguoi" and "MicroStation" in thieu["viec_tay"]


def test_1078_timer_bat_som_la_loi_tat_dung_chot_cho_duyet(tmp_path):
    goc = _goc_gia(tmp_path)
    bat_som = _theo_ma(K.kiem(goc, {}, {"kho_timer": "enabled"}, HOM_NAY))["1078"]
    assert bat_som["trang_thai"] == "loi" and "tắt lại" in bat_som["chi_tiet"]
    bat_con_dau = {"kho_timer": "enabled", "kho_dau_chet": 15764}
    assert _theo_ma(K.kiem(goc, {}, bat_con_dau, HOM_NAY))["1078"]["trang_thai"] == "loi"
    tat = _theo_ma(K.kiem(goc, {}, {"kho_timer": "disabled"}, HOM_NAY))["1078"]
    assert tat["trang_thai"] == "cho_nguoi" and "Walter duyệt" in tat["viec_tay"]
    sach = {"kho_timer": "enabled", "kho_dau_chet": 0}
    assert _theo_ma(K.kiem(goc, {}, sach, HOM_NAY))["1078"]["trang_thai"] == "dat"


def test_1081_kich_hoat_va_chi_ma_la(tmp_path, capsys):
    goc = _goc_gia(tmp_path)
    kich = _theo_ma(K.kiem(goc, {}, {"backlog_kich_hoat": ["pc-9"]}, HOM_NAY))["1081"]
    assert kich["trang_thai"] == "cho_nguoi" and "PC-9" in kich["chi_tiet"]
    assert K.main(["--goc", str(goc), "--chi", "1078,9999"]) == 2
    assert "9999" in capsys.readouterr().err
    assert K.main(["--goc", str(goc), "--chi", "1081", "--ngat"]) == 0


def test_pc8_cn8_thieu_hang_co_chua_dat_khong_bao_dang_tat(tmp_path):
    # #1077: hằng cờ bị xóa/đổi tên thì cổng chưa xét được — không báo "đang tắt".
    thieu_rs = _goc_gia(tmp_path / "thieu-rs", trang_rs="// chưa khai hằng\n")
    pc8 = _theo_ma(K.kiem(thieu_rs, {}, {}, HOM_NAY))["PC-8"]
    assert pc8["trang_thai"] == "chua_dat" and "LLM_NHO_DEM_PROMPT" in pc8["chi_tiet"]
    thieu_py = _goc_gia(tmp_path / "thieu-py")
    (thieu_py / "scripts/config.py").write_text("LLM_DUOC_GUI = ('gcn',)\n", encoding="utf-8")
    assert _theo_ma(K.kiem(thieu_py, {}, {}, HOM_NAY))["PC-8"]["trang_thai"] == "chua_dat"
    thieu_cn8 = _goc_gia(tmp_path / "thieu-cn8", khung_rs="// chưa khai hằng\n",
                         can_xem_ts="// chưa khai hằng\n")
    cn8 = _theo_ma(K.kiem(thieu_cn8, {}, {}, HOM_NAY))["CN-8"]
    assert cn8["trang_thai"] == "chua_dat" and "DOI_CHIEU_TRUONG" in cn8["chi_tiet"]
    # cờ bật sớm vẫn là lỗi kể cả khi hằng còn lại thiếu
    bat = _goc_gia(tmp_path / "bat", trang_rs="pub const LLM_NHO_DEM_PROMPT: bool = true;\n")
    assert _theo_ma(K.kiem(bat, {}, {}, HOM_NAY))["PC-8"]["trang_thai"] == "loi"
