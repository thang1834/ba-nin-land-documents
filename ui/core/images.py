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


def _pdf(source):
    return pdfium.PdfDocument(bytes(source) if isinstance(source, (bytes, bytearray)) else str(source))


def page_count(source):
    """Số trang của PDF (đường dẫn hoặc bytes); không mở được → 0."""
    try:
        with config.PDFIUM_LOCK:
            return len(_pdf(source))
    except Exception:  # noqa: BLE001
        return 0


def page_images(batch_path, file_name, record_code):
    """[(đường dẫn PDF, số trang)] của một file trong hồ sơ dot/<mã đợt>/ho_so/<Mã>/<file>, theo thứ tự trang; không có file → []."""
    from ocr import ingest
    pdf_path = ingest.thu_muc_ho_so_ket_qua(batch_path, record_code) / file_name
    return [(pdf_path, page_number) for page_number in range(1, page_count(pdf_path) + 1)] if pdf_path.is_file() else []


def _open(path, rotate):
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(path) if isinstance(path, (bytes, bytearray)) else path)).convert('RGB')
    return image.rotate(rotate, expand=True) if rotate else image


def _jpeg(image, quality=80):                    # 07/11/2026: 85 → 80, bản quét đã là JPEG, mắt không phân biệt; nhẹ ~20 %
    buffer = io.BytesIO()
    image.save(buffer, format='JPEG', quality=quality)
    return buffer.getvalue()


@functools.lru_cache(maxsize=160)
def cached_jpeg(path_str, mtime, page, rotate, side):
    """thumb_bytes nhớ trong tiến trình theo (đường dẫn, mtime, trang, góc, cạnh) — ảnh trang của trang Rà soát (ui/api/anh_ho_so.py)
    dùng chung một bộ nhớ. mtime chỉ là khóa (file đổi → dựng lại)."""
    return thumb_bytes(path_str, max_side=side, rotate=rotate, page=page)


def thumb_bytes(source, max_side=1400, rotate=0, page=None):
    """JPEG cả trang, cạnh dài ≤ max_side. page=n: trang n của PDF source (đường dẫn hoặc bytes) dựng bằng pdfium ở đúng cỡ đó;
    page=None: source là file ảnh (ảnh chụp), thu nhỏ nếu lớn hơn."""
    if page is not None:
        with config.PDFIUM_LOCK:                  # pypdfium2 không an toàn đa luồng: nhiều yêu cầu ảnh + luồng tọa độ ô cùng lúc (11/11/2026)
            page_obj = _pdf(source)[page - 1]
            width, height = page_obj.get_size()
            image = page_obj.render(scale=max_side / max(width, height, 1.0)).to_pil().convert('RGB')
        return _jpeg(image.rotate(rotate, expand=True) if rotate else image)
    image = _open(source, rotate)
    long_side = max(image.size)
    if long_side > max_side:
        ratio = max_side / long_side
        image = image.resize((int(image.width * ratio), int(image.height * ratio)), Image.LANCZOS)
    return _jpeg(image)


def jpeg_size(data):
    """(rộng, cao) của ảnh JPEG/PNG dạng bytes — chỉ đọc header, không giải mã."""
    with Image.open(io.BytesIO(data)) as image:
        return image.size


def record_json(batch_path, record_code):
    """Đường dẫn JSON của hồ sơ trong đợt: ho_so/<Mã>/<safe_stem>.json (cấu trúc mới); đợt cũ: ho_so/<safe_stem>.json."""
    from ocr import ingest
    new_path = ingest.thu_muc_ho_so_ket_qua(batch_path, record_code) / f'{ingest.safe_stem(record_code)}.json'
    old_path = Path(batch_path) / 'ho_so' / f'{ingest.safe_stem(record_code)}.json'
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


def record_field_sources(json_path):
    """{ID dòng: {cột: 'tên file PDF#số trang'}} — trang đã đọc ra mỗi ô (rows[]._fields_src của ho_so/<mã>.json; OCR bằng LLM không có
    tọa độ, chỉ có file + trang). Trang Rà soát dùng để khung ảnh sang đúng trang khi bấm vào ô của form (08/11/2026). {} nếu thiếu."""
    results = {}
    for row in _read_json(json_path).get('rows', []):
        if row.get('_id'):
            results[row['_id']] = {column: f'{source["file"]}#{source["page"]}' for column, source in (row.get('_fields_src') or {}).items()
                             if isinstance(source, dict) and source.get('file') and source.get('page')}
    return results


def record_field_boxes(json_path):
    """{ID dòng: {cột: {'k': 'tên file PDF#số trang', 'bbox': [x0, y0, x1, y1]}}} — hộp thật (0–1) của ô trên ảnh trang, do ocr/toa_do ghi
    vào rows[]._fields_src[cột].bbox (Bước 4 / --toa-do / tính lười ở trang Rà soát, 08/11/2026). Chỉ ô có hộp 0–1 hợp lệ (bbox điểm ảnh
    của Tesseract cũ bỏ). {} nếu thiếu."""
    results = {}
    for row in _read_json(json_path).get('rows', []):
        if row.get('_id'):
            cells = {}
            for column, source in (row.get('_fields_src') or {}).items():
                box = isinstance(source, dict) and source.get('bbox')
                if box and source.get('file') and source.get('page') and len(box) == 4 and all(isinstance(coordinate, (int, float)) and 0 <= coordinate <= 1 for coordinate in box):
                    cells[column] = {'k': f'{source["file"]}#{source["page"]}', 'bbox': [float(coordinate) for coordinate in box]}
            results[row['_id']] = cells
    return results


def missing_boxes(json_path):
    """JSON hồ sơ còn trang chưa có khung dòng (chưa tính tọa độ ô)? JSON thiếu / hỏng → False (không có gì để tính)."""
    data = _read_json(json_path)
    return bool(data) and any(not isinstance(page_obj.get('khung'), list) for document in data.get('documents', []) for page_obj in document.get('pages', []))


def record_pages(json_path):
    """{(tên file PDF, số trang): {'rotation': int, 'text': str, 'text_focus': str}} đọc ho_so/<mã>.json MỘT lần
    (màn rà soát gọi cho mọi trang của dòng). {} nếu file thiếu hoặc hỏng. Nhận cả nội dung JSON dạng bytes."""
    data = _read_json(json_path)
    results = {}
    for document in data.get('documents', []):
        for page_obj in document.get('pages', []):
            results[(document.get('file'), page_obj.get('page'))] = {'rotation': int(page_obj.get('rotation') or 0) % 360,
                                                      'text': page_obj.get('text') or '', 'text_focus': page_obj.get('text_focus') or ''}
    return results


def page_text(batch_path, record_code, file_name, page_no):
    """Văn bản OCR của một trang từ ho_so/<mã>.json ('' nếu không có)."""
    return record_pages(record_json(batch_path, record_code)).get((file_name, page_no), {}).get('text', '')


def page_rotation(batch_path, record_code, file_name, page_no):
    """Góc đã xoay khi OCR trang (extract.detect_rotation) từ ho_so/<mã>.json; 0 nếu không có → màn rà soát mở ảnh đúng chiều."""
    return record_pages(record_json(batch_path, record_code)).get((file_name, page_no), {}).get('rotation', 0)


def batch_dir(batch_code):
    """Thư mục của một đợt (dot/<mã đợt>/) ở địa bàn đang chọn."""
    return paths.config.batch_folder(batch_code)['BATCH']
