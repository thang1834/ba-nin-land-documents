"""Chuẩn hóa ảnh chụp từ điện thoại trước khi lưu vùng chờ: xoay theo EXIF, về RGB, cạnh dài ≤ config.MAY_CHU_CANH_ANH, JPEG q90, bỏ
EXIF (vị trí GPS của điện thoại không vào hồ sơ). Chỉ nhận JPEG / PNG — HEIC của iPhone báo lỗi rõ (trang điện thoại chỉ accept
image/jpeg,image/png nên Safari tự chuyển sang JPEG; ảnh HEIC lọt qua Album thì người chụp đổi "Tương thích nhất").

Ảnh khai (rộng × cao trong phần đầu file) quá config.MAY_CHU_DIEM_ANH_TOI_DA điểm bị từ chối TRƯỚC khi giải mã (kiem_diem_anh,
12/11/2026): một file vài chục KB khai 30 000 × 30 000 điểm không còn bắt máy chủ cấp vài GB RAM để giải mã. Câu lỗi là câu cố định cho
người chụp; chữ của thư viện ảnh chỉ in ra nhật ký máy chủ."""

import io
import sys

import config

LOAI_DUOC = {'JPEG', 'PNG'}


class AnhKhongHopLe(ValueError):
    """Định dạng không nhận (HEIC, PDF, …) — HTTP 415."""


class AnhHong(ValueError):
    """Dữ liệu ảnh hỏng / không đọc được — HTTP 422."""


class AnhQuaLon(AnhHong):
    """Ảnh khai quá nhiều điểm ảnh — HTTP 413. Là một dạng AnhHong để nơi chưa biết tới nó vẫn từ chối ảnh."""


def _cau_qua_lon():
    return (f'Ảnh quá nhiều điểm ảnh (tối đa {config.MAY_CHU_DIEM_ANH_TOI_DA // 10 ** 6} triệu điểm) — chụp lại ở độ phân giải thấp hơn, '
            'hoặc chụp bằng nút Chụp trong trang')


def kiem_diem_anh(im):
    """Ảnh vừa Image.open (mới đọc phần đầu file, CHƯA giải mã): số điểm khai vượt config.MAY_CHU_DIEM_ANH_TOI_DA → AnhQuaLon."""
    rong, cao = im.size
    if rong * cao > config.MAY_CHU_DIEM_ANH_TOI_DA:
        raise AnhQuaLon(_cau_qua_lon())


def mo_anh(du_lieu):
    """Image.open + kiem_diem_anh. Pillow tự ném DecompressionBombError khi ảnh khai quá 2 lần trần riêng của nó → cũng là AnhQuaLon."""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(du_lieu))
    except Image.DecompressionBombError:
        raise AnhQuaLon(_cau_qua_lon()) from None
    kiem_diem_anh(im)
    return im


def la_heic(du_lieu):
    """Ảnh HEIC/HEIF: hộp ftyp ở byte 4–8 với nhãn heic/heix/hevc/mif1/msf1."""
    return len(du_lieu) >= 12 and du_lieu[4:8] == b'ftyp' and du_lieu[8:12] in (b'heic', b'heix', b'hevc', b'hevx', b'mif1', b'msf1')


def chuan_hoa_anh(du_lieu, canh=None):
    """bytes ảnh → (bytes JPEG đã chuẩn hóa, rộng, cao). AnhKhongHopLe khi không phải JPEG/PNG; AnhQuaLon khi ảnh khai quá nhiều
    điểm ảnh (chưa giải mã); AnhHong khi không giải mã được."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if la_heic(du_lieu):
        raise AnhKhongHopLe('Ảnh HEIC của iPhone chưa đọc được — vào Cài đặt → Camera → Định dạng, chọn "Tương thích nhất" rồi chụp lại, '
                            'hoặc chụp bằng nút Chụp trong trang')
    try:
        im = mo_anh(du_lieu)
        if im.format not in LOAI_DUOC:
            raise AnhKhongHopLe(f'Chỉ nhận ảnh JPEG hoặc PNG (ảnh gửi là {im.format or "không rõ định dạng"})')
        im = ImageOps.exif_transpose(im)
        im = im.convert('RGB')
        im.thumbnail((canh or config.MAY_CHU_CANH_ANH,) * 2)
    except (AnhKhongHopLe, AnhQuaLon):
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as e:
        print(f'[tiếp nhận] ảnh không đọc được: {e!r}', file=sys.stderr)      # chữ của thư viện ảnh: chỉ vào nhật ký máy chủ
        raise AnhHong('Ảnh hỏng, không đọc được — chụp lại rồi gửi') from None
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
