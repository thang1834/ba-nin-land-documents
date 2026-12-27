"""
Ảnh trang của một đợt OCR cho màn rà soát: dựng thẳng từ bản sao PDF trong ho_so/<Mã>/ (pypdfium2, như Bước 4 dựng ảnh để OCR) thành
JPEG cạnh dài ≤ max_side, lấy văn bản OCR của trang từ ho_so/<mã>.json. Từ 07/11/2026 Bước 4 không lưu ảnh trang PNG nữa (PNG 300 dpi
~8 MB/trang chỉ là bản phóng to của ảnh JPEG đã nhúng trong PDF quét, 54 GB cho 4 phiên Cẩm Lý): ảnh dựng khi xem, 0,05 s/trang.
PDF và JSON nhận cả đường dẫn lẫn bytes (máy chủ trung tâm: nội dung từ kho tệp, không ghi đĩa).
"""

import functools
import io
import json
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageOps

from core import paths

import config  # noqa: E402 — paths đã đưa scripts/ vào sys.path


def _pdf(src):
    return pdfium.PdfDocument(bytes(src) if isinstance(src, (bytes, bytearray)) else str(src))


def so_trang(src):
    """Số trang của PDF (đường dẫn hoặc bytes); không mở được → 0."""
    try:
        with config.KHOA_PDFIUM:
            return len(_pdf(src))
    except Exception:  # noqa: BLE001
        return 0


def page_images(dot_dir, file_name, ma_ho_so):
    """[(đường dẫn PDF, số trang)] của một file trong hồ sơ dot/<mã đợt>/ho_so/<Mã>/<file>, theo thứ tự trang; không có file → []."""
    from ocr import ingest
    pdf_path = ingest.thu_muc_ho_so_ket_qua(dot_dir, ma_ho_so) / file_name
    return [(pdf_path, n) for n in range(1, so_trang(pdf_path) + 1)] if pdf_path.is_file() else []


def _open(path, rotate):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(path) if isinstance(path, (bytes, bytearray)) else path)).convert('RGB')
    return img.rotate(rotate, expand=True) if rotate else img


def _jpeg(img, quality=80):                    # 07/11/2026: 85 → 80, bản quét đã là JPEG, mắt không phân biệt; nhẹ ~20 %
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=quality)
    return buf.getvalue()


@functools.lru_cache(maxsize=160)
def jpeg_nho(path_str, mtime, page, rotate, side):
    """thumb_bytes nhớ trong tiến trình theo (đường dẫn, mtime, trang, góc, cạnh) — ảnh trang của trang Rà soát (ui/api/anh_ho_so.py)
    dùng chung một bộ nhớ. mtime chỉ là khóa (file đổi → dựng lại)."""
    return thumb_bytes(path_str, max_side=side, rotate=rotate, page=page)


def thumb_bytes(src, max_side=1400, rotate=0, page=None):
    """JPEG cả trang, cạnh dài ≤ max_side. page=n: trang n của PDF src (đường dẫn hoặc bytes) dựng bằng pdfium ở đúng cỡ đó;
    page=None: src là file ảnh (ảnh chụp), thu nhỏ nếu lớn hơn."""
    if page is not None:
        with config.KHOA_PDFIUM:                  # pypdfium2 không an toàn đa luồng: nhiều yêu cầu ảnh + luồng tọa độ ô cùng lúc (11/11/2026)
            page_obj = _pdf(src)[page - 1]
            w, h = page_obj.get_size()
            img = page_obj.render(scale=max_side / max(w, h, 1.0)).to_pil().convert('RGB')
        return _jpeg(img.rotate(rotate, expand=True) if rotate else img)
    img = _open(src, rotate)
    long_side = max(img.size)
    if long_side > max_side:
        ratio = max_side / long_side
        img = img.resize((int(img.width * ratio), int(img.height * ratio)), Image.LANCZOS)
    return _jpeg(img)


def jpeg_size(data):
    """(rộng, cao) của ảnh JPEG/PNG dạng bytes — chỉ đọc header, không giải mã."""
    with Image.open(io.BytesIO(data)) as im:
        return im.size


def ho_so_json(dot_dir, ma_ho_so):
    """Đường dẫn JSON của hồ sơ trong đợt: ho_so/<Mã>/<safe_stem>.json (cấu trúc mới); đợt cũ: ho_so/<safe_stem>.json."""
    from ocr import ingest
    new_path = ingest.thu_muc_ho_so_ket_qua(dot_dir, ma_ho_so) / f'{ingest.safe_stem(ma_ho_so)}.json'
    old_path = Path(dot_dir) / 'ho_so' / f'{ingest.safe_stem(ma_ho_so)}.json'
    return new_path if new_path.exists() or not old_path.exists() else old_path


def _read_json(json_path):
    """Nội dung ho_so/<mã>.json (đường dẫn, bytes, hoặc dict đã giải mã sẵn — máy chủ trung tâm giữ JSON hồ sơ trong CSDL); {} nếu file
    thiếu hoặc hỏng."""
    if isinstance(json_path, dict):
        return json_path
    if isinstance(json_path, (bytes, bytearray)):
        content = bytes(json_path).decode('utf-8', errors='replace')
    else:
        path_obj = Path(json_path)
        if not path_obj.exists():
            return {}
        content = path_obj.read_text(encoding='utf-8')
    try:
        data = json.loads(content)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def ho_so_nguon_o(json_path):
    """{ID dòng: {cột: 'tên file PDF#số trang'}} — trang đã đọc ra mỗi ô (rows[]._fields_src của ho_so/<mã>.json; OCR bằng LLM không có
    tọa độ, chỉ có file + trang). Trang Rà soát dùng để khung ảnh sang đúng trang khi bấm vào ô của form (08/11/2026). {} nếu thiếu."""
    out = {}
    for row in _read_json(json_path).get('rows', []):
        if row.get('_id'):
            out[row['_id']] = {column: f'{source["file"]}#{source["page"]}' for column, source in (row.get('_fields_src') or {}).items()
                             if isinstance(source, dict) and source.get('file') and source.get('page')}
    return out


def ho_so_khung_o(json_path):
    """{ID dòng: {cột: {'k': 'tên file PDF#số trang', 'bbox': [x0, y0, x1, y1]}}} — hộp thật (0–1) của ô trên ảnh trang, do ocr/toa_do ghi
    vào rows[]._fields_src[cột].bbox (Bước 4 / --toa-do / tính lười ở trang Rà soát, 08/11/2026). Chỉ ô có hộp 0–1 hợp lệ (bbox điểm ảnh
    của Tesseract cũ bỏ). {} nếu thiếu."""
    out = {}
    for row in _read_json(json_path).get('rows', []):
        if row.get('_id'):
            cells = {}
            for column, source in (row.get('_fields_src') or {}).items():
                box = isinstance(source, dict) and source.get('bbox')
                if box and source.get('file') and source.get('page') and len(box) == 4 and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in box):
                    cells[column] = {'k': f'{source["file"]}#{source["page"]}', 'bbox': [float(x) for x in box]}
            out[row['_id']] = cells
    return out


def thieu_khung(json_path):
    """JSON hồ sơ còn trang chưa có khung dòng (chưa tính tọa độ ô)? JSON thiếu / hỏng → False (không có gì để tính)."""
    data = _read_json(json_path)
    return bool(data) and any(not isinstance(page_obj.get('khung'), list) for doc in data.get('documents', []) for page_obj in doc.get('pages', []))


def ho_so_pages(json_path):
    """{(tên file PDF, số trang): {'rotation': int, 'text': str, 'text_focus': str}} đọc ho_so/<mã>.json MỘT lần
    (màn rà soát gọi cho mọi trang của dòng). {} nếu file thiếu hoặc hỏng. Nhận cả nội dung JSON dạng bytes."""
    data = _read_json(json_path)
    out = {}
    for doc in data.get('documents', []):
        for page_obj in doc.get('pages', []):
            out[(doc.get('file'), page_obj.get('page'))] = {'rotation': int(page_obj.get('rotation') or 0) % 360,
                                                      'text': page_obj.get('text') or '', 'text_focus': page_obj.get('text_focus') or ''}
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
