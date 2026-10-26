"""
Ảnh trang của một đợt OCR cho màn rà soát: tìm file ảnh theo tên PDF, thu nhỏ/cắt vùng thành JPEG (không bao giờ
đưa PNG gốc ~2500x3500 lên trình duyệt), lấy văn bản OCR của trang từ ho_so/<mã>.json. Ảnh và JSON nhận cả đường dẫn lẫn bytes
(chế độ kho Drive: tải vào bộ nhớ, không ghi đĩa).
"""

import io
import json
import re
from pathlib import Path

from PIL import Image, ImageOps

from core import paths

_PAGE_RE = re.compile(r'_p(\d+)\.png$')


def page_images(dot_dir, file_name, ma_ho_so=None):
    """Ảnh các trang của một PDF trong đợt, theo thứ tự trang (quy ước <stem>_p<n>.png của extract.render_pdf).
    Cấu trúc mới: dot/<mã đợt>/ho_so/<Mã>/ (cần ma_ho_so); đợt cũ: pages/ phẳng — thử lần lượt."""
    from ocr import ingest
    stem = Path(file_name).stem
    dirs = []
    if ma_ho_so:
        dirs.append(ingest.thu_muc_ho_so_ket_qua(dot_dir, ma_ho_so))
    dirs.append(Path(dot_dir) / 'pages')
    for d in dirs:
        if d.exists():
            out = [p for p in d.glob(f'{stem}_p*.png') if p.name.startswith(stem + '_p')]
            if out:
                return sorted(out, key=lambda p: int(_PAGE_RE.search(p.name).group(1)))
    return []


def _open(path, rotate):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(path) if isinstance(path, (bytes, bytearray)) else path)).convert('RGB')
    return img.rotate(rotate, expand=True) if rotate else img


def _jpeg(img, quality=85):
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=quality)
    return buf.getvalue()


def thumb_bytes(path, max_side=1400, rotate=0):
    """JPEG thu nhỏ cả trang (cạnh dài ≤ max_side)."""
    img = _open(path, rotate)
    side = max(img.size)
    if side > max_side:
        r = max_side / side
        img = img.resize((int(img.width * r), int(img.height * r)), Image.LANCZOS)
    return _jpeg(img)


def crop_bytes(path, box_frac, rotate=0, max_side=1400):
    """JPEG vùng cắt theo tỷ lệ (x0, y0, x1, y1 trong [0, 1]) của ảnh đã xoay, phóng tới max_side."""
    img = _open(path, rotate)
    x0, y0, x1, y1 = box_frac
    box = (int(img.width * x0), int(img.height * y0), max(int(img.width * x1), int(img.width * x0) + 1),
           max(int(img.height * y1), int(img.height * y0) + 1))
    img = img.crop(box)
    side = max(img.size)
    if side != max_side:
        r = max_side / side
        img = img.resize((max(1, int(img.width * r)), max(1, int(img.height * r))), Image.LANCZOS)
    return _jpeg(img, quality=90)


def zoom_box(level, cell):
    """Vùng cắt cho mức phóng `level` (1 = toàn trang) và ô lưới 3x3 `cell` (0..8): trả (x0, y0, x1, y1) tỷ lệ."""
    if level <= 1:
        return (0.0, 0.0, 1.0, 1.0)
    w = 1.0 / level
    cx = (cell % 3) / 2.0
    cy = (cell // 3) / 2.0
    x0 = min(max(cx - w / 2, 0.0), 1.0 - w)
    y0 = min(max(cy - w / 2, 0.0), 1.0 - w)
    return (x0, y0, x0 + w, y0 + w)


def jpeg_size(data):
    """(rộng, cao) của ảnh JPEG/PNG dạng bytes — chỉ đọc header, không giải mã."""
    with Image.open(io.BytesIO(data)) as im:
        return im.size


def ho_so_json(dot_dir, ma_ho_so):
    """Đường dẫn JSON của hồ sơ trong đợt: ho_so/<Mã>/<safe_stem>.json (cấu trúc mới); đợt cũ: ho_so/<safe_stem>.json."""
    from ocr import ingest
    moi = ingest.thu_muc_ho_so_ket_qua(dot_dir, ma_ho_so) / f'{ingest.safe_stem(ma_ho_so)}.json'
    cu = Path(dot_dir) / 'ho_so' / f'{ingest.safe_stem(ma_ho_so)}.json'
    return moi if moi.exists() or not cu.exists() else cu


def ho_so_pages(json_path):
    """{(tên file PDF, số trang): {'rotation': int, 'text': str, 'text_focus': str}} đọc ho_so/<mã>.json MỘT lần
    (màn rà soát gọi cho mọi trang của dòng). {} nếu file thiếu hoặc hỏng. Nhận cả nội dung JSON dạng bytes."""
    if isinstance(json_path, (bytes, bytearray)):
        noi_dung = bytes(json_path).decode('utf-8', errors='replace')
    else:
        f = Path(json_path)
        if not f.exists():
            return {}
        noi_dung = f.read_text(encoding='utf-8')
    try:
        d = json.loads(noi_dung)
    except ValueError:
        return {}
    out = {}
    for doc in d.get('documents', []):
        for pg in doc.get('pages', []):
            out[(doc.get('file'), pg.get('page'))] = {'rotation': int(pg.get('rotation') or 0) % 360,
                                                      'text': pg.get('text') or '', 'text_focus': pg.get('text_focus') or ''}
    return out


def page_text(batch_dir, ma_ho_so, file_name, page_no):
    """Văn bản OCR của một trang từ ho_so/<mã>.json ('' nếu không có)."""
    return ho_so_pages(ho_so_json(batch_dir, ma_ho_so)).get((file_name, page_no), {}).get('text', '')


def page_rotation(batch_dir, ma_ho_so, file_name, page_no):
    """Góc đã xoay khi OCR trang (extract.detect_rotation) từ ho_so/<mã>.json; 0 nếu không có → màn rà soát mở ảnh đúng chiều."""
    return ho_so_pages(ho_so_json(batch_dir, ma_ho_so)).get((file_name, page_no), {}).get('rotation', 0)


def batch_dir(ma_dot):
    """Thư mục của một đợt (dot/<mã đợt>/) ở địa bàn đang chọn."""
    return paths.config.thu_muc_dot(ma_dot)['DOT']
