"""Tiền xử lý ảnh điện thoại CÓ ĐIỀU KIỆN trước RapidOCR (CN-10 kế hoạch cải thiện, 28/11/2026).

Ảnh chụp bằng điện thoại (Tiếp nhận, CamScanner, Bá Nin Quét) hay nghiêng, tối, lóa, mờ hoặc nhỏ. Module này đo vài CHỈ SỐ RẺ trên ảnh
(image_metrics) → lý do "xấu" (quality_reasons), rồi chỉ khi có lý do mới áp các phép tương ứng (preprocess_image). Ảnh tốt không bị đụng tới. Số đo trên
bộ chuẩn ảnh thật: docs/cac-buoc.md mục *Tiền xử lý ảnh điện thoại trước RapidOCR*; script đo: scripts/cham_anh_dien_thoai.py.

- image_metrics(ảnh)          → {'sang', 'tuong_phan', 'loa', 'mo', 'nghieng', 'canh'} (ảnh PIL; cạnh dài thu về MEASURE_LONG_EDGE trước khi đo)
- quality_reasons(chỉ số)    → [lý do] trong REASONS theo ngưỡng THRESHOLDS; [] = ảnh tốt
- apply_operation(ảnh, phép)   → ảnh sau một phép trong OPERATIONS
- preprocess_image(ảnh, lý do) → ảnh sau các phép ứng với lý do (OPERATIONS_BY_REASON), theo thứ tự cố định; không lý do → chính ảnh đó

Thuần PIL + numpy (CLAHE dùng OpenCV — có sẵn vì RapidOCR cần; thiếu thì kéo giãn tương phản thay).
"""
import numpy as np

MEASURE_LONG_EDGE = 1000                     # cạnh dài ảnh dùng để đo chỉ số (đo nhanh, không phụ thuộc cỡ ảnh gốc)
# Ngưỡng "xấu" — đặt theo phân bố chỉ số trên bộ chuẩn ảnh điện thoại thật (docs/cac-buoc.md); ảnh quét / chụp tốt nằm ngoài các ngưỡng này
THRESHOLDS = {
    'toi': 110.0,                  # độ sáng trung bình (0–255) dưới mức này
    'tuong_phan': 120.0,           # khoảng sáng p99 − p1 dưới mức này
    'loa': 0.03,                   # tỉ lệ điểm ảnh cháy sáng (cả ba kênh ≥ 254) trên ảnh nền không trắng trên mức này
    'mo': 150.0,                   # phương sai Laplace (độ nét) dưới mức này
    'nghieng': 1.5,                # góc nghiêng dòng chữ (độ, trị tuyệt đối) trên mức này
    'nho': 1000,                   # cạnh dài ảnh gốc (px) dưới mức này
}
REASONS = ('toi', 'tuong_phan', 'loa', 'mo', 'nghieng', 'nho')
OPERATIONS = ('sang', 'keo_gian', 'clahe', 'khu_nhieu', 'lam_net', 'xoay_thang', 'phong_to')
OPERATIONS_BY_REASON = {'nghieng': ('xoay_thang',), 'toi': ('sang', 'keo_gian'), 'tuong_phan': ('clahe',), 'loa': ('clahe',),
                   'mo': ('lam_net',), 'nho': ('phong_to',)}
OPERATION_ORDER = ('xoay_thang', 'phong_to', 'khu_nhieu', 'sang', 'keo_gian', 'clahe', 'lam_net')
WHITE_BACKGROUND_MEDIAN = 215                    # trung vị xám từ mức này trở lên: nền giấy trắng — không đo lóa
SKEW_SHARPNESS_RATIO = 1.15                     # góc tìm được phải làm hàng chữ "nhọn" hơn góc 0 ít nhất 15 % mới tính là nghiêng
MAX_SKEW_SEARCH_DEGREES = 8.0                # dò nghiêng trong ±8° (ảnh xoay 90° / 180° do RapidOCR cls và biến thể xoay của code_suggestion lo)


def _gray_array(image, long_edge=MEASURE_LONG_EDGE):
    """Ảnh PIL → mảng xám float32, cạnh dài ≤ long_edge."""
    gray_image = image.convert('L')
    if max(gray_image.size) > long_edge:
        gray_image = gray_image.copy()
        gray_image.thumbnail((long_edge, long_edge))
    return np.asarray(gray_image, dtype=np.float32)


def _skew_angle(image):
    """Góc nghiêng (độ, dương = ngược chiều kim đồng hồ như PIL.rotate) của dòng chữ: xoay ảnh nhị phân nhỏ trong ±MAX_SKEW_SEARCH_DEGREES, lấy góc
    làm tổng điểm đen theo hàng "nhọn" nhất (phương sai lớn nhất) — dòng chữ nằm ngang thì hàng chữ và hàng trống xen kẽ rõ nhất. Không
    rõ (góc tốt nhất chạm biên dò, hay không nhọn hơn góc 0 quá SKEW_SHARPNESS_RATIO — ảnh ít chữ, nhiều hình) → 0: không xoay."""
    from PIL import Image
    gray_image = image.convert('L')
    gray_image = gray_image.copy()
    gray_image.thumbnail((600, 600))
    gray = np.asarray(gray_image, dtype=np.float32)
    threshold = gray.mean() - 0.5 * gray.std()
    binary = Image.fromarray(((gray < threshold) * 255).astype(np.uint8))
    cache = {}

    def score(angle):
        angle = round(float(angle), 2)
        if angle not in cache:
            rotated = np.asarray(binary.rotate(angle, resample=Image.NEAREST, fillcolor=0), dtype=np.float32)
            cache[angle] = float(np.var(rotated.sum(axis=1)))
        return cache[angle]
    coarse = max(np.arange(-MAX_SKEW_SEARCH_DEGREES, MAX_SKEW_SEARCH_DEGREES + 0.01, 1.0), key=score)
    fine = max(np.arange(coarse - 0.75, coarse + 0.76, 0.25), key=score)
    if abs(coarse) >= MAX_SKEW_SEARCH_DEGREES or score(fine) < SKEW_SHARPNESS_RATIO * score(0):
        return 0.0
    return round(-float(fine), 2) + 0.0          # góc xoay làm thẳng là −(góc nghiêng); + 0.0 bỏ −0.0


def image_metrics(image, long_edge=None):
    """Chỉ số rẻ của ảnh PIL: sang (trung bình xám), tuong_phan (p99 − p1: chữ đậm nhất so với nền sáng nhất — trang ít chữ vẫn đo
    đúng), loa (tỉ lệ điểm cháy sáng hẳn, cả ba kênh ≥ 254, trên ảnh nền không trắng), mo (phương sai Laplace — nhỏ là mờ), nghieng
    (độ), canh (cạnh dài ảnh GỐC, px — long_edge: cỡ ảnh nhúng trong PDF khi ảnh đưa vào đã được dựng lại; None = cỡ image)."""
    gray = _gray_array(image)
    p1, p99 = np.percentile(gray, (1, 99))
    laplacian = gray[1:-1, 1:-1] * 4 - gray[:-2, 1:-1] - gray[2:, 1:-1] - gray[1:-1, :-2] - gray[1:-1, 2:]
    rgb = image.convert('RGB')
    if max(rgb.size) > MEASURE_LONG_EDGE:
        rgb = rgb.copy()
        rgb.thumbnail((MEASURE_LONG_EDGE, MEASURE_LONG_EDGE))
    burned_ratio = float((np.asarray(rgb, dtype=np.uint8).min(axis=2) >= 254).mean())
    # Trang nền trắng (giấy quét, CamScanner tẩy nền) cháy sáng khắp nơi mà không phải lóa: chỉ tính khi nền ảnh không trắng (trung vị
    # xám < WHITE_BACKGROUND_MEDIAN — bìa đỏ / hồng, thẻ, ảnh chụp chưa tẩy nền), khi đó vệt cháy sáng là đèn / nắng phản chiếu.
    glare_ratio = burned_ratio if float(np.median(gray)) < WHITE_BACKGROUND_MEDIAN else 0.0
    return {'sang': round(float(gray.mean()), 1), 'tuong_phan': round(float(p99 - p1), 1), 'loa': round(glare_ratio, 4),
            'mo': round(float(laplacian.var()), 1), 'nghieng': _skew_angle(image), 'canh': int(long_edge or max(image.size))}


def quality_reasons(metrics, thresholds=None):
    """Chỉ số (image_metrics) → danh sách lý do ảnh xấu theo thứ tự REASONS; [] = ảnh tốt."""
    limits = {**THRESHOLDS, **(thresholds or {})}
    flags = {'toi': metrics['sang'] < limits['toi'], 'tuong_phan': metrics['tuong_phan'] < limits['tuong_phan'], 'loa': metrics['loa'] > limits['loa'],
          'mo': metrics['mo'] < limits['mo'], 'nghieng': abs(metrics['nghieng']) > limits['nghieng'], 'nho': metrics['canh'] < limits['nho']}
    return [reason for reason in REASONS if flags[reason]]


def _clahe(image):
    try:
        import cv2
    except ImportError:                            # không có OpenCV: kéo giãn tương phản thay
        return apply_operation(image, 'keo_gian')
    lab = cv2.cvtColor(np.asarray(image.convert('RGB')), cv2.COLOR_RGB2LAB)
    lab[:, :, 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[:, :, 0])
    from PIL import Image
    return Image.fromarray(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB))


def apply_operation(image, operation, *, angle=None):
    """Một phép tiền xử lý lên ảnh PIL RGB → ảnh mới. angle (xoay_thang): góc đã đo (image_metrics['nghieng']), None = đo lại."""
    from PIL import Image, ImageFilter, ImageOps
    image = image.convert('RGB')
    if operation == 'sang':                             # gamma 0,6: kéo vùng tối lên, giữ chữ đen
        lut = [round(255 * (level / 255) ** 0.6) for level in range(256)]
        return image.point(lut * 3)
    if operation == 'keo_gian':
        return ImageOps.autocontrast(image, cutoff=1)
    if operation == 'clahe':
        return _clahe(image)
    if operation == 'khu_nhieu':
        return image.filter(ImageFilter.MedianFilter(3))
    if operation == 'lam_net':
        return image.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=3))
    if operation == 'xoay_thang':
        skew = _skew_angle(image) if angle is None else angle
        return image.rotate(-skew, resample=Image.BICUBIC, expand=True, fillcolor=(255, 255, 255)) if abs(skew) >= 0.5 else image
    if operation == 'phong_to':                         # phóng tối đa gấp đôi, cạnh dài tới 3.000 px: các vùng cắt của code_suggestion (góc dưới phải…) to hơn
        scale = min(2.0, 3000 / max(image.size))
        return image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS) if scale > 1.05 else image
    raise ValueError(f'phép tiền xử lý lạ: {operation}')


def preprocess_image(image, reasons, metrics=None):
    """Áp các phép ứng với `reasons` (OPERATIONS_BY_REASON) theo OPERATION_ORDER; không lý do → trả chính ảnh. metrics: chỉ số đã đo (dùng lại góc)."""
    operations = {operation for reason in reasons for operation in OPERATIONS_BY_REASON.get(reason, ())}
    for operation in OPERATION_ORDER:
        if operation in operations:
            image = apply_operation(image, operation, angle=(metrics or {}).get('nghieng') if operation == 'xoay_thang' else None)
    return image
