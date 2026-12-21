"""Dấu cache thư viện CI (scripts/ci/dau_cache.py): khớp thì bỏ qua cài lại,
lệch thì rơi về đường đầy đủ. Dữ liệu giả trong tmp_path, lệnh npm giả."""
import importlib.util
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("dau_cache", GOC / "scripts" / "ci" / "dau_cache.py")
dau_cache = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dau_cache)

# Lệnh ci giả: tạo node_modules/gia.txt như npm ci tạo node_modules thật.
LENH_GIA = (
    f'"{sys.executable}" -c "import pathlib; '
    "p = pathlib.Path('node_modules'); p.mkdir(exist_ok=True); "
    "(p / 'gia.txt').write_text('x')\""
)


def test_bam_doi_theo_noi_dung(tmp_path):
    a = tmp_path / "a.txt"
    a.write_text("mot")
    h1 = dau_cache.bam_file([str(a)])
    a.write_text("hai")
    assert dau_cache.bam_file([str(a)]) != h1


def test_pip_kiem_ghi(tmp_path):
    req = tmp_path / "requirements.txt"
    req.write_text("pytest\n")
    dau = tmp_path / "dau.txt"
    assert dau_cache.main(["pip-kiem", "--dau", str(dau), str(req)]) == 1
    assert dau_cache.main(["pip-ghi", "--dau", str(dau), str(req)]) == 0
    assert dau_cache.main(["pip-kiem", "--dau", str(dau), str(req)]) == 0
    req.write_text("pytest\nruff\n")
    assert dau_cache.main(["pip-kiem", "--dau", str(dau), str(req)]) == 1


def test_npm_lech_thi_ci_va_ghi_kho(tmp_path):
    khoa = tmp_path / "package-lock.json"
    khoa.write_text("{}")
    kho, dich = tmp_path / "kho", tmp_path / "web" / "node_modules"
    dich.parent.mkdir()
    assert dau_cache.chay_npm(str(khoa), kho, dich, LENH_GIA) == 0
    assert (dich / "gia.txt").read_text() == "x"
    assert (kho / "node_modules" / "gia.txt").exists()
    assert (kho / "dau.txt").exists()


def test_npm_khop_thi_dung_lai_khong_ci(tmp_path):
    khoa = tmp_path / "package-lock.json"
    khoa.write_text("{}")
    kho, dich = tmp_path / "kho", tmp_path / "web" / "node_modules"
    dich.parent.mkdir()
    assert dau_cache.chay_npm(str(khoa), kho, dich, LENH_GIA) == 0
    # Lệnh ci hỏng mà vẫn qua = lượt hai không chạy ci, dùng lại kho.
    assert dau_cache.chay_npm(str(khoa), kho, dich, f'"{sys.executable}" -c "raise SystemExit(9)"') == 0
    assert (dich / "gia.txt").read_text() == "x"
    # Lock đổi thì phải ci lại: lệnh hỏng phải lộ mã thoát.
    khoa.write_text('{"khac": 1}')
    assert dau_cache.chay_npm(str(khoa), kho, dich, f'"{sys.executable}" -c "raise SystemExit(9)"') == 9
