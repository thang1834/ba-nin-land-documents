"""Chuẩn hóa ảnh chụp từ điện thoại trước khi lưu vùng chờ: xoay theo EXIF, về RGB, cạnh dài ≤ config.MAY_CHU_CANH_ANH, JPEG q90, bỏ
EXIF (vị trí GPS của điện thoại không vào hồ sơ). Chỉ nhận JPEG / PNG — HEIC của iPhone báo lỗi rõ (trang điện thoại chỉ accept
image/jpeg,image/png nên Safari tự chuyển sang JPEG; ảnh HEIC lọt qua Album thì người chụp đổi "Tương thích nhất")."""

import io

import config

LOAI_DUOC = {'JPEG', 'PNG'}


class AnhKhongHopLe(ValueError):
    """Định dạng không nhận (HEIC, PDF, …) — HTTP 415."""


class AnhHong(ValueError):
    """Dữ liệu ảnh hỏng / không đọc được — HTTP 422."""


def la_heic(du_lieu):
    """Ảnh HEIC/HEIF: hộp ftyp ở byte 4–8 với nhãn heic/heix/hevc/mif1/msf1."""
    return len(du_lieu) >= 12 and du_lieu[4:8] == b'ftyp' and du_lieu[8:12] in (b'heic', b'heix', b'hevc', b'hevx', b'mif1', b'msf1')


def chuan_hoa_anh(du_lieu, canh=None):
    """bytes ảnh → (bytes JPEG đã chuẩn hóa, rộng, cao). AnhKhongHopLe khi không phải JPEG/PNG; AnhHong khi không giải mã được."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if la_heic(du_lieu):
        raise AnhKhongHopLe('Ảnh HEIC của iPhone chưa đọc được — vào Cài đặt → Camera → Định dạng, chọn "Tương thích nhất" rồi chụp lại, '
                            'hoặc chụp bằng nút Chụp trong trang')
    try:
        im = Image.open(io.BytesIO(du_lieu))
        if im.format not in LOAI_DUOC:
            raise AnhKhongHopLe(f'Chỉ nhận ảnh JPEG hoặc PNG (ảnh gửi là {im.format or "không rõ định dạng"})')
        im = ImageOps.exif_transpose(im)
        im = im.convert('RGB')
        im.thumbnail((canh or config.MAY_CHU_CANH_ANH,) * 2)
    except AnhKhongHopLe:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as e:   # DecompressionBombError: ảnh khai quá nhiều điểm (11/11/2026)
        raise AnhHong(f'Ảnh hỏng, không đọc được: {e}') from None
    ra = io.BytesIO()
    im.save(ra, 'JPEG', quality=90, optimize=True)
    return ra.getvalue(), im.width, im.height


def kich_thuoc(du_lieu):
    """{'rong', 'cao'} của ảnh GỐC điện thoại gửi (trước khi thu về MAY_CHU_CANH_ANH; chưa xoay theo EXIF) — chế độ tripod báo cho máy
    tính biết máy ảnh thật sự cho bao nhiêu điểm ảnh. Không đọc được → 0, 0."""
    from PIL import Image
    try:
        rong, cao = Image.open(io.BytesIO(du_lieu)).size
    except Exception:
        rong, cao = 0, 0
    return {'rong': rong, 'cao': cao}


def thu_nho(jpeg, canh=320):
    """Ảnh nhỏ (JPEG q80, cạnh dài ≤ canh) cho lưới ảnh trên điện thoại và trang Tiếp nhận."""
    from PIL import Image
    im = Image.open(io.BytesIO(jpeg))
    im.thumbnail((canh, canh))
    ra = io.BytesIO()
    im.convert('RGB').save(ra, 'JPEG', quality=80)
    return ra.getvalue()
