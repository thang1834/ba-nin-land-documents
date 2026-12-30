"""scripts/don_anh_trang.py: delete old OCR page PNGs only when rebuildable from the same-name PDF."""

import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

from conftest import pdf_gia  # noqa: E402

import don_anh_trang as cleanup  # noqa: E402


def _png(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (20, 10), 'white').save(path)
    return path


def _batch(cfg, batch_id):
    """Batch with HS1 valid, HS2 extra/missing PDF, and HS3 corrupt PDF cases."""
    records = cfg.batch_folder(batch_id)['DOSSIER']
    pdf_gia(records / 'HS1' / 'HS1-GCN.pdf', pages=2)
    valid = [_png(records / 'HS1' / f'HS1-GCN_p{n}.png') for n in (1, 2)]
    pdf_gia(records / 'HS2' / 'HS2-GT.pdf', pages=2)
    extra = _png(records / 'HS2' / 'HS2-GT_p3.png')
    missing_pdf = _png(records / 'HS2' / 'HS2-GCN_p1.png')
    (records / 'HS3').mkdir()
    (records / 'HS3' / 'HS3-GCN.pdf').write_bytes(b'khong phai pdf')
    corrupt = _png(records / 'HS3' / 'HS3-GCN_p1.png')
    (records / 'HS1' / 'HS1.json').write_text('{}', encoding='utf-8')
    (records / 'HS1' / 'anh_khac.png').write_bytes(b'x')          # does not match _p<n>, so it must stay untouched
    return valid, [extra, missing_pdf, corrupt]


def test_scan_only_selects_rebuildable_images(dia_ban_tam):
    valid, kept = _batch(dia_ban_tam, 'p1')
    deletable, remaining = cleanup.scan(dia_ban_tam.batch_folder('p1')['BATCH'])
    assert sorted(path for path, _ in deletable) == sorted(valid) and all(size > 0 for _, size in deletable)
    assert sorted(path for path, _ in remaining) == sorted(kept)
    reasons = dict(remaining)
    assert 'ít trang' in reasons[kept[0]] and reasons[kept[1]] == 'không có PDF cùng tên' and reasons[kept[2]] == 'PDF không mở được'
    assert cleanup.scan(dia_ban_tam.batch_folder('khong_co')['BATCH']) == ([], [])


def test_dry_run_then_delete(dia_ban_tam, capsys):
    valid, kept = _batch(dia_ban_tam, 'p1')
    assert cleanup.main(['--dot', 'p1', '--thu']) == 0
    output = capsys.readouterr().out
    assert all(path.exists() for path in valid + kept) and '[thử] p1: 2 ảnh xóa được' in output and 'Sẽ xóa 2 ảnh trang' in output and 'không --thu' in output
    assert cleanup.main(['--dot', 'p1']) == 0
    output = capsys.readouterr().out
    assert not any(path.exists() for path in valid) and all(path.exists() for path in kept)
    assert '✅ Đã xóa 2 ảnh trang' in output and output.count('⚠ giữ') == 3 and 'HS2/HS2-GCN_p1.png: không có PDF cùng tên' in output.replace('\\', '/')
    records = dia_ban_tam.batch_folder('p1')['DOSSIER']
    assert (records / 'HS1' / 'HS1-GCN.pdf').is_file() and (records / 'HS1' / 'HS1.json').is_file() and (records / 'HS1' / 'anh_khac.png').is_file()


def test_all_batches_skips_underscore_directories(dia_ban_tam, capsys):
    first, _ = _batch(dia_ban_tam, 'p1')
    second, _ = _batch(dia_ban_tam, 'ocr_x')
    skipped, _ = _batch(dia_ban_tam, '_tam')
    assert cleanup.main(['--tat-ca']) == 0
    assert not any(path.exists() for path in first + second) and all(path.exists() for path in skipped)
    assert 'Đã xóa 4 ảnh trang' in capsys.readouterr().out


def test_requires_exactly_one_batch_selector(dia_ban_tam):
    with pytest.raises(SystemExit):
        cleanup.main([])
    with pytest.raises(SystemExit):
        cleanup.main(['--dot', 'p1', '--tat-ca'])
    with pytest.raises(SystemExit, match='Không có phiên'):
        cleanup.main(['--dot', 'khong_co'])
