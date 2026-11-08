"""
Ảnh trang của một đợt OCR cho màn rà soát: dựng thẳng từ bản sao PDF trong ho_so/<Mã>/ (pypdfium2, như Bước 4 dựng ảnh để OCR) thành
JPEG cạnh dài ≤ max_side, lấy văn bản OCR của trang từ ho_so/<mã>.json. Từ 07/11/2026 Bước 4 không lưu ảnh trang PNG nữa (PNG 300 dpi
~8 MB/trang chỉ là bản phóng to của ảnh JPEG đã nhúng trong PDF quét, 54 GB cho 4 phiên Cẩm Lý): ảnh dựng khi xem, 0,05 s/trang.
PDF và JSON nhận cả đường dẫn lẫn bytes (chế độ kho Drive: tải vào bộ nhớ, không ghi đĩa).
"""

import functools
import io
import json
import threading
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageOps

from core import paths


def _pdf(src):
    return pdfium.PdfDocument(bytes(src) if isinstance(src, (bytes, bytearray)) else str(src))


def so_trang(src):
    """Số trang của PDF (đường dẫn hoặc bytes); không mở được → 0."""
    try:
        return len(_pdf(src))
    except Exception:  # noqa: BLE001
        return 0


def page_images(dot_dir, file_name, ma_ho_so):
    """[(đường dẫn PDF, số trang)] của một file trong hồ sơ dot/<mã đợt>/ho_so/<Mã>/<file>, theo thứ tự trang; không có file → []."""
    from ocr import ingest
    pdf = ingest.thu_muc_ho_so_ket_qua(dot_dir, ma_ho_so) / file_name
    return [(pdf, n) for n in range(1, so_trang(pdf) + 1)] if pdf.is_file() else []


def _open(path, rotate):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(path) if isinstance(path, (bytes, bytearray)) else path)).convert('RGB')
    return img.rotate(rotate, expand=True) if rotate else img


def _jpeg(img, quality=80):                    # 07/11/2026: 85 → 80, bản quét đã là JPEG, mắt không phân biệt; nhẹ ~20 %
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=quality)
    return buf.getvalue()


@functools.lru_cache(maxsize=160)
def jpeg_nho(path_str, mtime, page, rotate, side):
    """thumb_bytes nhớ trong tiến trình theo (đường dẫn, mtime, trang, góc, cạnh) — trang Rà soát và lượt tải trước ở nền (tai_truoc)
    dùng chung một bộ nhớ, nên hồ sơ kế tiếp đã dựng sẵn khi người kiểm bấm sang. mtime chỉ là khóa (file đổi → dựng lại)."""
    return thumb_bytes(path_str, max_side=side, rotate=rotate, page=page)


def tai_truoc(spec):
    """Dựng sẵn ảnh ở luồng nền: spec = [(đường dẫn PDF, mtime, trang, góc, cạnh), …] (khóa của jpeg_nho). Lỗi từng ảnh bỏ qua
    (lượt xem thật sẽ báo). Trả về Thread (daemon) để test chờ."""
    def chay():
        for p, m, n, r, s in spec:
            try:
                jpeg_nho(p, m, n, r, s)
            except Exception:  # noqa: BLE001
                pass
    t = threading.Thread(target=chay, daemon=True, name='gtdd_tai_truoc_anh')
    t.start()
    return t


def thumb_bytes(src, max_side=1400, rotate=0, page=None):
    """JPEG cả trang, cạnh dài ≤ max_side. page=n: trang n của PDF src (đường dẫn hoặc bytes) dựng bằng pdfium ở đúng cỡ đó;
    page=None: src là file ảnh (ảnh chụp), thu nhỏ nếu lớn hơn."""
    if page is not None:
        pg = _pdf(src)[page - 1]
        w, h = pg.get_size()
        img = pg.render(scale=max_side / max(w, h, 1.0)).to_pil().convert('RGB')
        return _jpeg(img.rotate(rotate, expand=True) if rotate else img)
    img = _open(src, rotate)
    side = max(img.size)
    if side > max_side:
        r = max_side / side
        img = img.resize((int(img.width * r), int(img.height * r)), Image.LANCZOS)
    return _jpeg(img)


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


def _doc_json(json_path):
    """Nội dung ho_so/<mã>.json (đường dẫn hoặc bytes) đã giải mã; {} nếu file thiếu hoặc hỏng."""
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
    return d if isinstance(d, dict) else {}


def ho_so_nguon_o(json_path):
    """{ID dòng: {cột: 'tên file PDF#số trang'}} — trang đã đọc ra mỗi ô (rows[]._fields_src của ho_so/<mã>.json; OCR bằng LLM không có
    tọa độ, chỉ có file + trang). Trang Rà soát dùng để khung ảnh sang đúng trang khi bấm vào ô của form (08/11/2026). {} nếu thiếu."""
    out = {}
    for r in _doc_json(json_path).get('rows', []):
        if r.get('_id'):
            out[r['_id']] = {c: f'{s["file"]}#{s["page"]}' for c, s in (r.get('_fields_src') or {}).items()
                             if isinstance(s, dict) and s.get('file') and s.get('page')}
    return out


def ho_so_khung_o(json_path):
    """{ID dòng: {cột: {'k': 'tên file PDF#số trang', 'bbox': [x0, y0, x1, y1]}}} — hộp thật (0–1) của ô trên ảnh trang, do ocr/toa_do ghi
    vào rows[]._fields_src[cột].bbox (Bước 4 / --toa-do / tính lười ở trang Rà soát, 08/11/2026). Chỉ ô có hộp 0–1 hợp lệ (bbox điểm ảnh
    của Tesseract cũ bỏ). {} nếu thiếu."""
    out = {}
    for r in _doc_json(json_path).get('rows', []):
        if r.get('_id'):
            o = {}
            for c, s in (r.get('_fields_src') or {}).items():
                b = isinstance(s, dict) and s.get('bbox')
                if b and s.get('file') and s.get('page') and len(b) == 4 and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in b):
                    o[c] = {'k': f'{s["file"]}#{s["page"]}', 'bbox': [float(x) for x in b]}
            out[r['_id']] = o
    return out


def thieu_khung(json_path):
    """JSON hồ sơ còn trang chưa có khung dòng (chưa tính tọa độ ô)? JSON thiếu / hỏng → False (không có gì để tính)."""
    d = _doc_json(json_path)
    return bool(d) and any(not isinstance(pg.get('khung'), list) for doc in d.get('documents', []) for pg in doc.get('pages', []))


_toa_do_dang = set()
_toa_do_khoa = threading.Lock()


def tinh_toa_do_nen(json_path, mtime):
    """Tính tọa độ ô (toa_do.tinh_json: RapidOCR, ~2 s/trang) cho JSON hồ sơ đã OCR ở luồng nền rồi ghi lại JSON — lần mở sau trang Rà
    soát đọc được hộp thật (mtime đổi → cache _ho_so nạp lại). Mỗi (đường dẫn, mtime) chỉ chạy một lần trong tiến trình; không có
    rapidocr → None. Trả về Thread (daemon) khi có khởi chạy để test chờ."""
    from ocr import toa_do
    if not toa_do.co_rapidocr():
        return None
    with _toa_do_khoa:
        k = (str(json_path), mtime)
        if k in _toa_do_dang:
            return None
        _toa_do_dang.add(k)

    def chay():
        try:
            toa_do.tinh_json(json_path)
        except Exception:  # noqa: BLE001 — chỉ là tiện ích xem ảnh; lần mở sau thử lại khi mtime đổi
            pass
    t = threading.Thread(target=chay, daemon=True, name='gtdd_toa_do_o')
    t.start()
    return t


def ho_so_pages(json_path):
    """{(tên file PDF, số trang): {'rotation': int, 'text': str, 'text_focus': str}} đọc ho_so/<mã>.json MỘT lần
    (màn rà soát gọi cho mọi trang của dòng). {} nếu file thiếu hoặc hỏng. Nhận cả nội dung JSON dạng bytes."""
    d = _doc_json(json_path)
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
