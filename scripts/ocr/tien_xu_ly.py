"""Tiền xử lý ảnh điện thoại CÓ ĐIỀU KIỆN trước RapidOCR (CN-10 kế hoạch cải thiện, 28/11/2026).

Ảnh chụp bằng điện thoại (Tiếp nhận, CamScanner, Bá Nin Quét) hay nghiêng, tối, lóa, mờ hoặc nhỏ. Module này đo vài CHỈ SỐ RẺ trên ảnh
(chi_so) → lý do "xấu" (ly_do_xau), rồi chỉ khi có lý do mới áp các phép tương ứng (tien_xu_ly). Ảnh tốt không bị đụng tới. Số đo trên
bộ chuẩn ảnh thật: docs/cac-buoc.md mục *Tiền xử lý ảnh điện thoại trước RapidOCR*; script đo: scripts/cham_anh_dien_thoai.py.

- chi_so(ảnh)          → {'sang', 'tuong_phan', 'loa', 'mo', 'nghieng', 'canh'} (ảnh PIL; cạnh dài thu về CANH_DO trước khi đo)
- ly_do_xau(chỉ số)    → [lý do] trong LY_DO theo ngưỡng NGUONG; [] = ảnh tốt
- ap_dung(ảnh, phép)   → ảnh sau một phép trong PHEP
- tien_xu_ly(ảnh, lý do) → ảnh sau các phép ứng với lý do (PHEP_THEO_LY_DO), theo thứ tự cố định; không lý do → chính ảnh đó

Thuần PIL + numpy (CLAHE dùng OpenCV — có sẵn vì RapidOCR cần; thiếu thì kéo giãn tương phản thay).
"""
import numpy as np

CANH_DO = 1000                     # cạnh dài ảnh dùng để đo chỉ số (đo nhanh, không phụ thuộc cỡ ảnh gốc)
# Ngưỡng "xấu" — đặt theo phân bố chỉ số trên bộ chuẩn ảnh điện thoại thật (docs/cac-buoc.md); ảnh quét / chụp tốt nằm ngoài các ngưỡng này
NGUONG = {
    'toi': 110.0,                  # độ sáng trung bình (0–255) dưới mức này
    'tuong_phan': 120.0,           # khoảng sáng p99 − p1 dưới mức này
    'loa': 0.03,                   # tỉ lệ điểm ảnh cháy sáng (cả ba kênh ≥ 254) trên ảnh nền không trắng trên mức này
    'mo': 150.0,                   # phương sai Laplace (độ nét) dưới mức này
    'nghieng': 1.5,                # góc nghiêng dòng chữ (độ, trị tuyệt đối) trên mức này
    'nho': 1000,                   # cạnh dài ảnh gốc (px) dưới mức này
}
LY_DO = ('toi', 'tuong_phan', 'loa', 'mo', 'nghieng', 'nho')
PHEP = ('sang', 'keo_gian', 'clahe', 'khu_nhieu', 'lam_net', 'xoay_thang', 'phong_to')
PHEP_THEO_LY_DO = {'nghieng': ('xoay_thang',), 'toi': ('sang', 'keo_gian'), 'tuong_phan': ('clahe',), 'loa': ('clahe',),
                   'mo': ('lam_net',), 'nho': ('phong_to',)}
THU_TU_PHEP = ('xoay_thang', 'phong_to', 'khu_nhieu', 'sang', 'keo_gian', 'clahe', 'lam_net')
NEN_TRANG = 215                    # trung vị xám từ mức này trở lên: nền giấy trắng — không đo lóa
DO_NHON = 1.15                     # góc tìm được phải làm hàng chữ "nhọn" hơn góc 0 ít nhất 15 % mới tính là nghiêng
GOC_DO_TOI_DA = 8.0                # dò nghiêng trong ±8° (ảnh xoay 90° / 180° do RapidOCR cls và biến thể xoay của goi_y_ma lo)


def _xam(img, canh=CANH_DO):
    """Ảnh PIL → mảng xám float32, cạnh dài ≤ canh."""
    g = img.convert('L')
    if max(g.size) > canh:
        g = g.copy()
        g.thumbnail((canh, canh))
    return np.asarray(g, dtype=np.float32)


def _goc_nghieng(img):
    """Góc nghiêng (độ, dương = ngược chiều kim đồng hồ như PIL.rotate) của dòng chữ: xoay ảnh nhị phân nhỏ trong ±GOC_DO_TOI_DA, lấy góc
    làm tổng điểm đen theo hàng "nhọn" nhất (phương sai lớn nhất) — dòng chữ nằm ngang thì hàng chữ và hàng trống xen kẽ rõ nhất. Không
    rõ (góc tốt nhất chạm biên dò, hay không nhọn hơn góc 0 quá DO_NHON — ảnh ít chữ, nhiều hình) → 0: không xoay."""
    from PIL import Image
    g = img.convert('L')
    g = g.copy()
    g.thumbnail((600, 600))
    a = np.asarray(g, dtype=np.float32)
    nguong = a.mean() - 0.5 * a.std()
    den = Image.fromarray(((a < nguong) * 255).astype(np.uint8))
    nho = {}

    def diem(goc):
        goc = round(float(goc), 2)
        if goc not in nho:
            r = np.asarray(den.rotate(goc, resample=Image.NEAREST, fillcolor=0), dtype=np.float32)
            nho[goc] = float(np.var(r.sum(axis=1)))
        return nho[goc]
    tho = max(np.arange(-GOC_DO_TOI_DA, GOC_DO_TOI_DA + 0.01, 1.0), key=diem)
    min_ = max(np.arange(tho - 0.75, tho + 0.76, 0.25), key=diem)
    if abs(tho) >= GOC_DO_TOI_DA or diem(min_) < DO_NHON * diem(0):
        return 0.0
    return round(-float(min_), 2) + 0.0          # góc xoay làm thẳng là −(góc nghiêng); + 0.0 bỏ −0.0


def chi_so(img, canh=None):
    """Chỉ số rẻ của ảnh PIL: sang (trung bình xám), tuong_phan (p99 − p1: chữ đậm nhất so với nền sáng nhất — trang ít chữ vẫn đo
    đúng), loa (tỉ lệ điểm cháy sáng hẳn, cả ba kênh ≥ 254, trên ảnh nền không trắng), mo (phương sai Laplace — nhỏ là mờ), nghieng
    (độ), canh (cạnh dài ảnh GỐC, px — canh: cỡ ảnh nhúng trong PDF khi ảnh đưa vào đã được dựng lại; None = cỡ img)."""
    x = _xam(img)
    p1, p99 = np.percentile(x, (1, 99))
    lap = x[1:-1, 1:-1] * 4 - x[:-2, 1:-1] - x[2:, 1:-1] - x[1:-1, :-2] - x[1:-1, 2:]
    rgb = img.convert('RGB')
    if max(rgb.size) > CANH_DO:
        rgb = rgb.copy()
        rgb.thumbnail((CANH_DO, CANH_DO))
    chay = float((np.asarray(rgb, dtype=np.uint8).min(axis=2) >= 254).mean())
    # Trang nền trắng (giấy quét, CamScanner tẩy nền) cháy sáng khắp nơi mà không phải lóa: chỉ tính khi nền ảnh không trắng (trung vị
    # xám < NEN_TRANG — bìa đỏ / hồng, thẻ, ảnh chụp chưa tẩy nền), khi đó vệt cháy sáng là đèn / nắng phản chiếu.
    loa = chay if float(np.median(x)) < NEN_TRANG else 0.0
    return {'sang': round(float(x.mean()), 1), 'tuong_phan': round(float(p99 - p1), 1), 'loa': round(loa, 4),
            'mo': round(float(lap.var()), 1), 'nghieng': _goc_nghieng(img), 'canh': int(canh or max(img.size))}


def ly_do_xau(cs, nguong=None):
    """Chỉ số (chi_so) → danh sách lý do ảnh xấu theo thứ tự LY_DO; [] = ảnh tốt."""
    n = {**NGUONG, **(nguong or {})}
    co = {'toi': cs['sang'] < n['toi'], 'tuong_phan': cs['tuong_phan'] < n['tuong_phan'], 'loa': cs['loa'] > n['loa'],
          'mo': cs['mo'] < n['mo'], 'nghieng': abs(cs['nghieng']) > n['nghieng'], 'nho': cs['canh'] < n['nho']}
    return [k for k in LY_DO if co[k]]


def _clahe(img):
    try:
        import cv2
    except ImportError:                            # không có OpenCV: kéo giãn tương phản thay
        return ap_dung(img, 'keo_gian')
    lab = cv2.cvtColor(np.asarray(img.convert('RGB')), cv2.COLOR_RGB2LAB)
    lab[:, :, 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[:, :, 0])
    from PIL import Image
    return Image.fromarray(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB))


def ap_dung(img, phep, *, goc=None):
    """Một phép tiền xử lý lên ảnh PIL RGB → ảnh mới. goc (xoay_thang): góc đã đo (chi_so['nghieng']), None = đo lại."""
    from PIL import Image, ImageFilter, ImageOps
    img = img.convert('RGB')
    if phep == 'sang':                             # gamma 0,6: kéo vùng tối lên, giữ chữ đen
        bang = [round(255 * (i / 255) ** 0.6) for i in range(256)]
        return img.point(bang * 3)
    if phep == 'keo_gian':
        return ImageOps.autocontrast(img, cutoff=1)
    if phep == 'clahe':
        return _clahe(img)
    if phep == 'khu_nhieu':
        return img.filter(ImageFilter.MedianFilter(3))
    if phep == 'lam_net':
        return img.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=3))
    if phep == 'xoay_thang':
        g = _goc_nghieng(img) if goc is None else goc
        return img.rotate(-g, resample=Image.BICUBIC, expand=True, fillcolor=(255, 255, 255)) if abs(g) >= 0.5 else img
    if phep == 'phong_to':                         # phóng tối đa gấp đôi, cạnh dài tới 3.000 px: các vùng cắt của goi_y_ma (góc dưới phải…) to hơn
        k = min(2.0, 3000 / max(img.size))
        return img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS) if k > 1.05 else img
    raise ValueError(f'phép tiền xử lý lạ: {phep}')


def tien_xu_ly(img, ly_do, cs=None):
    """Áp các phép ứng với `ly_do` (PHEP_THEO_LY_DO) theo THU_TU_PHEP; không lý do → trả chính ảnh. cs: chỉ số đã đo (dùng lại góc)."""
    phep = {p for k in ly_do for p in PHEP_THEO_LY_DO.get(k, ())}
    for p in THU_TU_PHEP:
        if p in phep:
            img = ap_dung(img, p, goc=(cs or {}).get('nghieng') if p == 'xoay_thang' else None)
    return img
