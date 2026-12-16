"""Cổng vận hành #1076/#1077 (scripts/kiem_cong_van_hanh.py): chạy khô, chỉ đọc,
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


def _goc_gia(tmp_path, *, cai_extra="", config_extra="", wf="uses: actions/checkout@v7\n"):
    """Kho giả tối thiểu đủ mọi mục ở trạng thái chờ người / chưa đạt thấy được."""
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
        "systemctl enable -q --now banin-sao-luu.timer banin-han-luu.timer\n" + cai_extra,
        encoding="utf-8")
    (tmp_path / "scripts/config.py").write_text(
        "LLM_DUOC_GUI = ('gcn', 'gt', 'don', 'phieu_ke_thua')\n"
        "LLM_NHO_DEM_PROMPT = False\nLLM_MODEL_NHO = ''\nLLM_CAT_VUNG_VIET_TAY = False\n"
        + config_extra, encoding="utf-8")
    (tmp_path / "scripts/ty_le_sua.py").write_text("# chỉ đọc\n", encoding="utf-8")
    (tmp_path / ".github/workflows/kiem.yml").write_text(wf, encoding="utf-8")
    (tmp_path / "ui/web/package.json").write_text('{"allowScripts": {"esbuild@0.27.7": true}}',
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
