"""ui/core/image_viewer.py: danh sách trang GCN rồi GT; ảnh trang nhớ trong tiến trình (images.cached_jpeg)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import image_viewer, images  # noqa: E402
from conftest import pdf_gia  # noqa: E402


def test_danh_sach_trang_thu_tu_gcn_roi_gt(tmp_path):
    """Trang lấy theo số trang của bản sao PDF trong ho_so/<Mã>/ (07/11/2026, không còn ảnh PNG <stem>_p<n>.png); ảnh trang dựng
    từ PDF ở đúng cỡ xin, xoay theo góc Bước 4."""
    hs = tmp_path / 'ho_so' / 'A 1'
    pdf_gia(hs / 'A 1-GCN.pdf', pages=2, size=(60, 90))
    pdf_gia(hs / 'A 1-GT.pdf')
    pdf_gia(hs / 'A 1-GCN thửa 2.pdf')
    row = {'_ma_ho_so': 'A 1', '_file_gcn': 'A 1-GCN.pdf, A 1-GCN thửa 2.pdf', '_file_gt': 'A 1-GT.pdf'}
    pages = image_viewer.danh_sach_trang(tmp_path, row)
    assert [p['label'] for p in pages] == ['GCN 1/3', 'GCN 2/3', 'GCN 3/3', 'GT 1/1']
    assert [p['kind'] for p in pages] == ['gcn', 'gcn', 'gcn', 'gt']
    assert pages[0]['k'] == 'A 1-GCN.pdf#1' and pages[1]['page'] == 2 and pages[2]['file'] == 'A 1-GCN thửa 2.pdf' and pages[3]['page'] == 1
    assert pages[0]['path'] == hs / 'A 1-GCN.pdf' and pages[3]['path'] == hs / 'A 1-GT.pdf'
    assert image_viewer.danh_sach_trang(tmp_path, {'_ma_ho_so': 'A 1', '_file_gcn': '', '_file_gt': ''}) == []
    assert image_viewer.danh_sach_trang(tmp_path, {'_ma_ho_so': 'KHONG', '_file_gcn': 'x.pdf', '_file_gt': ''}) == []
    assert images.page_count(hs / 'A 1-GCN.pdf') == 2 and images.page_count(hs / 'khong.pdf') == 0
    assert images.jpeg_size(images.thumb_bytes(hs / 'A 1-GCN.pdf', max_side=180, page=2)) == (120, 180)
    assert images.jpeg_size(images.thumb_bytes((hs / 'A 1-GCN.pdf').read_bytes(), max_side=180, rotate=90, page=1)) == (180, 120)


def test_cached_jpeg(tmp_path):
    """07/11/2026: ảnh trang nhớ trong tiến trình (cached_jpeg, lru) theo (file, mtime, trang, góc, cạnh). Cạnh nhúng SIDE = 1600, JPEG 80
    (hạ từ 2200 / 85)."""
    pdf = pdf_gia(tmp_path / 'a.pdf', pages=2, size=(60, 90))
    images.cached_jpeg.cache_clear()
    assert images.jpeg_size(images.cached_jpeg(str(pdf), 1.0, 1, 0, 90)) == (60, 90) and images.cached_jpeg.cache_info().currsize == 1
    assert images.cached_jpeg(str(pdf), 1.0, 1, 0, 90) and images.cached_jpeg.cache_info().hits == 1
    assert images.jpeg_size(images.cached_jpeg(str(pdf), 1.0, 2, 90, 90)) == (90, 60)
    assert images.cached_jpeg(str(pdf), 1.0, 1, 0, 90) is images.cached_jpeg(str(pdf), 1.0, 1, 0, 90)
    assert image_viewer.SIDE == 1600
    with pytest.raises(Exception):
        images.cached_jpeg(str(tmp_path / 'khong.pdf'), 1.0, 1, 0, 90)
