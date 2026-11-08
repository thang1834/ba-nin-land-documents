"""ui/core/image_viewer.py: danh sách trang GCN rồi GT và HTML khung xem ảnh tự chứa."""

import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import image_viewer, images  # noqa: E402
from conftest import pdf_gia  # noqa: E402


def _png(p, size=(60, 40)):
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', size, 'white').save(p)
    return p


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
    assert images.so_trang(hs / 'A 1-GCN.pdf') == 2 and images.so_trang(hs / 'khong.pdf') == 0
    assert images.jpeg_size(images.thumb_bytes(hs / 'A 1-GCN.pdf', max_side=180, page=2)) == (120, 180)
    assert images.jpeg_size(images.thumb_bytes((hs / 'A 1-GCN.pdf').read_bytes(), max_side=180, rotate=90, page=1)) == (180, 120)


def test_render_html(tmp_path):
    p = _png(tmp_path / 'a.png')
    jpeg = images.thumb_bytes(p, max_side=30)
    pages = [{'label': 'GCN 1/1', 'kind': 'gcn', 'k': 'a#1', 'jpeg': jpeg, 'text': 'Nội dung </script><b>x</b>', 'text_focus': 'Ngày 1/2/2003'},
             {'label': 'GT 1/1', 'kind': 'gt', 'k': 'b#1', 'jpeg': jpeg, 'text': '', 'text_focus': None}]
    html = image_viewer.render(pages, 'dot1/ra_soat.xlsx', 'A 1#1')
    assert html.count('data:image/jpeg;base64,') == 2 and '"w": 30, "h": 20' in html.replace('"w":30,"h":20', '"w": 30, "h": 20')
    assert '</script><b>' not in html.split('const PAGES=')[1]          # text OCR đã escape '<'
    assert '\\u003c/script>' in html and 'Ngày 1/2/2003' in html
    assert 'requestFullscreen' in html and 'sessionStorage' in html and '"gtdd_viewer:dot1/ra_soat.xlsx"' in html
    assert 'ROW="A 1#1"' in html and 'data-a="prev"' in html and 'data-a="fs"' in html
    assert 'id="kinds"' in html and 'GT (thẻ)' in html and '<img' not in html      # nút GCN/GT; ảnh nền, không dùng <img>
    assert 'Không có ảnh trang' in image_viewer.render([], 'k', 'r')


def test_render_vua_cua_so_va_lan_chuot(tmp_path):
    """03/11/2026: bien_cao → khung tự cao vừa cửa sổ, ghi chiều cao vào biến CSS của trang cha (kể cả khi không có ảnh trang),
    chạy trước JS chính để khôi phục zoom đúng cỡ khung; không truyền thì không có. Lăn chuột phóng theo độ lăn (bàn rê Mac gửi
    nhiều sự kiện nhỏ), không còn ×1.2 cố định mỗi sự kiện."""
    jpeg = images.thumb_bytes(_png(tmp_path / 'a.png'), max_side=30)
    pages = [{'label': 'GCN 1/1', 'kind': 'gcn', 'k': 'a#1', 'jpeg': jpeg, 'text': ''}]
    co = image_viewer.render(pages, 'd/b', 'A#1', bien_cao='--rs-cao')
    assert 'const BIEN_CAO="--rs-cao"' in co and co.index('BIEN_CAO') < co.index('const PAGES=')
    assert "fr.closest('[role=dialog]')" in co and "removeEventListener('resize',vua)" in co
    assert 'BIEN_CAO' not in image_viewer.render(pages, 'd/b', 'A#1')
    assert 'const BIEN_CAO="--rs-cao"' in image_viewer.render([], 'd/b', 'A#1', bien_cao='--rs-cao')
    assert 'e.deltaY<0?1.2:1/1.2' not in co and 'e.deltaMode' in co and 'e.ctrlKey' in co
    # ⤢ Mở rộng trong thanh công cụ (03/11/2026, thay nút '⛶ Mở rộng' + hộp thoại dưới khung): phím M, Esc thu; VUA_JS thôi tính khi mở rộng
    assert 'data-a="mr"' in co and "m:'mr',M:'mr'" in co and "e.key==='Escape'" in co and 'position:fixed;inset:0' in co
    assert 'fr.dataset.mr) return' in co and 'M mở rộng' in co


def test_jpeg_nho_va_tai_truoc(tmp_path):
    """07/11/2026: ảnh trang nhớ trong tiến trình (jpeg_nho, lru) theo (file, mtime, trang, góc, cạnh); tai_truoc dựng sẵn ở luồng nền
    vào cùng bộ nhớ (hồ sơ kế tiếp có ngay), lỗi từng ảnh bỏ qua. Cạnh nhúng SIDE = 1600, JPEG 80 (hạ từ 2200 / 85)."""
    pdf = pdf_gia(tmp_path / 'a.pdf', pages=2, size=(60, 90))
    images.jpeg_nho.cache_clear()
    t = images.tai_truoc([(str(pdf), 1.0, 1, 0, 90), (str(pdf), 1.0, 2, 90, 90), (str(tmp_path / 'khong.pdf'), 1.0, 1, 0, 90)])
    t.join(10)
    assert not t.is_alive() and images.jpeg_nho.cache_info().currsize == 2
    assert images.jpeg_size(images.jpeg_nho(str(pdf), 1.0, 1, 0, 90)) == (60, 90) and images.jpeg_nho.cache_info().hits == 1
    assert images.jpeg_size(images.jpeg_nho(str(pdf), 1.0, 2, 90, 90)) == (90, 60)
    assert images.jpeg_nho(str(pdf), 1.0, 1, 0, 90) is images.jpeg_nho(str(pdf), 1.0, 1, 0, 90)
    assert image_viewer.SIDE == 1600
    with pytest.raises(Exception):
        images.jpeg_nho(str(tmp_path / 'khong.pdf'), 1.0, 1, 0, 90)


def test_render_vi_tri_o(tmp_path):
    """08/11/2026: vi_tri (ra_soat.vi_tri_o) nhúng thành VI_TRI; trang cha gọi window.__gtddO(cột) → sang trang, phóng quanh dải y,
    tô dải #vet và <mark> dòng trong panel Văn bản; không truyền → VI_TRI={}."""
    jpeg = images.thumb_bytes(_png(tmp_path / 'a.png'), max_side=30)
    pages = [{'label': 'GCN 1/1', 'kind': 'gcn', 'k': 'a#1', 'jpeg': jpeg, 'text': 'Ông A </script>'}]
    co = image_viewer.render(pages, 'd/b', 'A#1', vi_tri={'H': {'k': 'a#1', 'y': 0.25, 'dong': 'Ông A </script>'}, 'O': {'k': 'a#1'}})
    assert ',VI_TRI={"H": {"k": "a#1", "y": 0.25, "dong": "Ông A \\u003c/script>"}, "O": {"k": "a#1"}};' in co
    assert 'window.__gtddO=function(c)' in co and '<div id="vet"></div>' in co and "'<mark>'" in co and '#txt mark{' in co
    assert "if((rot[p.k]||0)%180) return;" in co and 'stage.clientHeight/(.5*p.h)' in co and 'Array.isArray(v.bbox)' in co
    assert ',VI_TRI={};' in image_viewer.render(pages, 'd/b', 'A#1')
