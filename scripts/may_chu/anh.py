"""Chuẩn hóa ảnh chụp từ điện thoại trước khi lưu vùng chờ: xoay theo EXIF, về RGB, cạnh dài ≤ config.MAY_CHU_CANH_ANH, JPEG q90, bỏ
EXIF (vị trí GPS của điện thoại không vào hồ sơ). Chỉ nhận JPEG / PNG — HEIC của iPhone báo lỗi rõ (trang điện thoại chỉ accept
image/jpeg,image/png nên Safari tự chuyển sang JPEG; ảnh HEIC lọt qua Album thì người chụp đổi "Tương thích nhất").

Ảnh khai (rộng × cao trong phần đầu file) quá config.MAY_CHU_DIEM_ANH_TOI_DA điểm bị từ chối TRƯỚC khi giải mã (kiem_diem_anh,
12/11/2026): một file vài chục KB khai 30 000 × 30 000 điểm không còn bắt máy chủ cấp vài GB RAM để giải mã. Câu lỗi là câu cố định cho
người chụp; chữ của thư viện ảnh chỉ in ra nhật ký máy chủ.

cham_anh (13/11/2026): lời nhắc chụp lại cho trang GCN / GT vừa nhận — ít điểm ảnh, mờ, tối — ghi vào trang (kho_tam.them_trang) để
trang điện thoại hiện nhãn dưới ảnh nhỏ."""

import io
import sys

import config

ACCEPTED_FORMATS = {'JPEG', 'PNG'}
DIEM_ANH_IT = {'GCN': 2.0, 'GT': 0.5}   # trang đã lưu dưới ngần này triệu điểm ảnh: chữ nhỏ khó đọc (mức của Bá Nin Quét)
MEASURE_EDGE = 1200                          # do_anh đo trên ảnh xám cạnh dài ≤ 1200 px
NGUONG_NET = 40                         # 'net' dưới mức này: ảnh mờ. Đo 13/11/2026 trên 519 trang hồ sơ quét thật: thấp nhất 77 (GT), 257
                                        # (GCN); cùng trang làm mờ Gauss 4 px: trung vị 29, 3 px: 84 — ngưỡng thấp để không nhắc nhầm
NGUONG_TOI = 110                        # 'sang' dưới mức này: ảnh tối. 519 trang thật thấp nhất 186; ảnh tối đi một nửa còn ~110–127


class AnhKhongHopLe(ValueError):
    """Định dạng không nhận (HEIC, PDF, …) — HTTP 415."""


class AnhHong(ValueError):
    """Dữ liệu ảnh hỏng / không đọc được — HTTP 422."""


class AnhQuaLon(AnhHong):
    """Ảnh khai quá nhiều điểm ảnh — HTTP 413. Là một dạng AnhHong để nơi chưa biết tới nó vẫn từ chối ảnh."""


def _too_large_message():
    return (f'Ảnh quá nhiều điểm ảnh (tối đa {config.MAY_CHU_DIEM_ANH_TOI_DA // 10 ** 6} triệu điểm) — chụp lại ở độ phân giải thấp hơn, '
            'hoặc chụp bằng nút Chụp trong trang')


def kiem_diem_anh(image):
    """Ảnh vừa Image.open (mới đọc phần đầu file, CHƯA giải mã): số điểm khai vượt config.MAY_CHU_DIEM_ANH_TOI_DA → AnhQuaLon."""
    width, height = image.size
    if width * height > config.MAY_CHU_DIEM_ANH_TOI_DA:
        raise AnhQuaLon(_too_large_message())


def mo_anh(data):
    """Image.open + kiem_diem_anh. Pillow tự ném DecompressionBombError khi ảnh khai quá 2 lần trần riêng của nó → cũng là AnhQuaLon."""
    from PIL import Image
    try:
        image = Image.open(io.BytesIO(data))
    except Image.DecompressionBombError:
        raise AnhQuaLon(_too_large_message()) from None
    kiem_diem_anh(image)
    return image


def la_heic(data):
    """Ảnh HEIC/HEIF: hộp ftyp ở byte 4–8 với nhãn heic/heix/hevc/mif1/msf1."""
    return len(data) >= 12 and data[4:8] == b'ftyp' and data[8:12] in (b'heic', b'heix', b'hevc', b'hevx', b'mif1', b'msf1')


def chuan_hoa_anh(data, edge=None):
    """bytes ảnh → (bytes JPEG đã chuẩn hóa, rộng, cao). AnhKhongHopLe khi không phải JPEG/PNG; AnhQuaLon khi ảnh khai quá nhiều
    điểm ảnh (chưa giải mã); AnhHong khi không giải mã được."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if la_heic(data):
        raise AnhKhongHopLe('Ảnh HEIC của iPhone chưa đọc được — vào Cài đặt → Camera → Định dạng, chọn "Tương thích nhất" rồi chụp lại, '
                            'hoặc chụp bằng nút Chụp trong trang')
    try:
        image = mo_anh(data)
        if image.format not in ACCEPTED_FORMATS:
            raise AnhKhongHopLe(f'Chỉ nhận ảnh JPEG hoặc PNG (ảnh gửi là {image.format or "không rõ định dạng"})')
        image = ImageOps.exif_transpose(image)
        image = image.convert('RGB')
        image.thumbnail((edge or config.MAY_CHU_CANH_ANH,) * 2)
    except (AnhKhongHopLe, AnhQuaLon):
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        print(f'[tiếp nhận] ảnh không đọc được: {error!r}', file=sys.stderr)      # chữ của thư viện ảnh: chỉ vào nhật ký máy chủ
        raise AnhHong('Ảnh hỏng, không đọc được — chụp lại rồi gửi') from None
    output = io.BytesIO()
    image.save(output, 'JPEG', quality=90, optimize=True)
    return output.getvalue(), image.width, image.height


def kich_thuoc(data):
    """{'rong', 'cao'} của ảnh GỐC điện thoại gửi (trước khi thu về MAY_CHU_CANH_ANH; chưa xoay theo EXIF) — chế độ tripod báo cho máy
    tính biết máy ảnh thật sự cho bao nhiêu điểm ảnh. Không đọc được → 0, 0."""
    from PIL import Image
    try:
        width, height = Image.open(io.BytesIO(data)).size
    except Exception:
        width, height = 0, 0
    return {'rong': width, 'cao': height}


def do_anh(jpeg, edge=MEASURE_EDGE):
    """Hai số đo của một trang đã chuẩn hóa, trên ảnh xám đưa về cạnh dài ≤ canh (cùng thước cho ảnh to lẫn nhỏ): 'net' = phân vị 90
    của phương sai Laplacian theo ô 6 × 8 (ô nét nhất quyết định — trang giấy có vùng trống, mặt bàn vẫn không bị coi là mờ), 'sang' =
    phân vị 90 độ sáng (vùng sáng nhất của ảnh, tức tờ giấy, sáng tới đâu)."""
    import numpy as np
    from PIL import Image
    image = Image.open(io.BytesIO(jpeg)).convert('L')
    image.thumbnail((edge, edge))
    gray = np.asarray(image, dtype=np.float32)
    if gray.shape[0] < 30 or gray.shape[1] < 30:
        return {'net': 0.0, 'sang': float(gray.mean()) if gray.size else 0.0}
    laplacian = gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:] - 4 * gray[1:-1, 1:-1]
    height, width = laplacian.shape
    cells = [float(laplacian[r * height // 6:(r + 1) * height // 6, c * width // 8:(c + 1) * width // 8].var()) for r in range(6) for c in range(8)]
    return {'net': float(np.percentile(cells, 90)), 'sang': float(np.percentile(gray, 90))}


def cham_anh(jpeg, kind, width, height):
    """Lời nhắc chụp lại cho một trang GCN / GT vừa nhận (13/11/2026 — như nhãn xanh / cam của trang điện thoại Bá Nin Quét và
    cccd.danh_gia của ảnh thẻ) → danh sách lời ngắn, rỗng là đạt: 'ít điểm ảnh' (dưới DIEM_ANH_IT triệu điểm của loại giấy), 'ảnh mờ',
    'ảnh tối'. Chỉ là lời nhắc trên điện thoại — không chặn Hoàn tất hay chuyển. Ảnh không đo được (thiếu numpy, ảnh lạ) → không nhắc."""
    try:
        measures = do_anh(jpeg)
    except Exception as error:                    # lời nhắc là phần thêm: không để nó làm hỏng việc nhận trang
        print(f'[tiếp nhận] không chấm được ảnh: {error!r}', file=sys.stderr)
        measures = None
    return nhan_anh(measures, kind, width, height)


def nhan_anh(measures, kind, width, height):
    """Lời nhắc của cham_anh từ số đo `d` (do_anh; None = không đo được → chỉ xét điểm ảnh) và cỡ ảnh."""
    output = []
    if width * height < DIEM_ANH_IT.get(str(kind).upper(), 0) * 10 ** 6:
        output.append('ít điểm ảnh, đưa máy lại gần')
    if measures is None:
        return output
    if measures['net'] < NGUONG_NET:
        output.append('ảnh mờ')
    if measures['sang'] < NGUONG_TOI:
        output.append('ảnh tối')
    return output


def thu_nho(jpeg, edge=320):
    """Ảnh nhỏ (JPEG q80, cạnh dài ≤ canh) cho lưới ảnh trên điện thoại và trang Tiếp nhận."""
    from PIL import Image
    image = Image.open(io.BytesIO(jpeg))
    image.thumbnail((edge, edge))
    output = io.BytesIO()
    image.convert('RGB').save(output, 'JPEG', quality=80)
    return output.getvalue()
