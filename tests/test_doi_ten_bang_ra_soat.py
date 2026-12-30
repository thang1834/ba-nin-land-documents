"""Unit tests for scripts/doi_ten_bang_ra_soat.py (English identifiers batch 13, #1045).

The Rust parity test (test_doi_ten_bang_ra_soat_rust.py) covers the CLI
contract against the binary; these cover rename_jobs()/main() directly so
Kiểm nhanh has evidence even without the banin binary. Vietnamese output
strings and file names are the external contract and stay unchanged.
"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
_spec = importlib.util.spec_from_file_location(
    'doi_ten_bang_ra_soat', ROOT / 'scripts' / 'doi_ten_bang_ra_soat.py')
rename_sheet = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rename_sheet)


def _session(batch_dir, code, unit=None, sheet=True):
    session_dir = batch_dir / code
    session_dir.mkdir(parents=True)
    (session_dir / 'manifest.json').write_text(
        json.dumps({'don_vi': unit} if unit else {}, ensure_ascii=False), encoding='utf-8')
    if sheet:
        (session_dir / 'ra_soat.xlsx').write_bytes(b'x')
    return session_dir


def _tree(tmp_path):
    batch_dir = tmp_path / 'data' / 'bac_ninh' / 'cam_ly' / 'dot'
    _session(batch_dir, 'ocr_an_duc', 'An Đức')
    _session(batch_dir, 'ddk_vu_xa', 'Vũ Xá')
    _session(batch_dir, 'phien_cu')                                   # no unit: kept
    (_session(batch_dir, 'ocr_cho_sa', 'Chợ Sa') / 'Rà soát Chợ Sa.xlsx').write_bytes(b'y')
    (_session(batch_dir, 'ocr_tam_kieu', 'Tam Kiều') / '~$ra_soat.xlsx').write_bytes(b'')
    _session(batch_dir, 'ocr_khong_bang', 'Đông', sheet=False)        # no sheet: ignored
    return batch_dir


def test_rename_jobs_plans_and_skips(tmp_path):
    jobs = rename_sheet.rename_jobs(_tree(tmp_path))
    planned = {old.parent.name: (new.name if new else None) for old, new, _ in jobs}
    assert planned == {
        'ocr_an_duc': 'Rà soát An Đức.xlsx',
        'ddk_vu_xa': 'Đơn ĐKĐĐ Vũ Xá.xlsx',
        'phien_cu': None,
        'ocr_cho_sa': None,
        'ocr_tam_kieu': None,
    }
    reasons = {old.parent.name: reason for old, new, reason in jobs if new is None}
    assert 'không theo thôn' in reasons['phien_cu']
    assert reasons['ocr_cho_sa'] == 'đã có "Rà soát Chợ Sa.xlsx"'
    assert 'đang mở trong Excel' in reasons['ocr_tam_kieu']
    assert rename_sheet.rename_jobs(tmp_path / 'khong_co') == []


def test_main_dry_run_only_prints(tmp_path, capsys, monkeypatch):
    import lenh_rust
    monkeypatch.setattr(lenh_rust, 'run_command', lambda *a, **k: None)
    batch_dir = _tree(tmp_path)
    assert rename_sheet.main(['--data-root', str(tmp_path / 'data')]) == 0
    out = capsys.readouterr().out
    assert 'Sẽ đổi 2 bảng, giữ 3.' in out
    assert 'Thêm --chay để đổi thật.' in out
    assert (batch_dir / 'ocr_an_duc' / 'ra_soat.xlsx').is_file()
    assert not (batch_dir / 'ocr_an_duc' / 'Rà soát An Đức.xlsx').exists()


def test_main_run_renames_one_locality(tmp_path, capsys, monkeypatch):
    import lenh_rust
    monkeypatch.setattr(lenh_rust, 'run_command', lambda *a, **k: None)
    batch_dir = _tree(tmp_path)
    argv = ['--data-root', str(tmp_path / 'data'), '--dia-ban', 'bac_ninh/cam_ly', '--chay']
    assert rename_sheet.main(argv) == 0
    out = capsys.readouterr().out
    assert 'Đã đổi 2 bảng, giữ 3.' in out
    assert (batch_dir / 'ocr_an_duc' / 'Rà soát An Đức.xlsx').is_file()
    assert (batch_dir / 'ddk_vu_xa' / 'Đơn ĐKĐĐ Vũ Xá.xlsx').is_file()
    assert (batch_dir / 'phien_cu' / 'ra_soat.xlsx').is_file()
