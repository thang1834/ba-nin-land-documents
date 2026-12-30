"""Ảnh CCCD và chữ ký chụp / ký trên điện thoại cho trang Nhập đơn đăng ký (10/11/2026, người dùng: "bước đầu của nhập đơn đăng ký sẽ
phải chụp CCCD 2 mặt sau đó đến fill đơn sẽ tự lấy tên và số cccd trên ảnh như scan … lúc in thì in cả đơn, cả 2 mặt cccd").

  - quet_the(jpeg) → {anh, cat, canh_bao} / cat_the(jpeg) → (anh, cat): tìm tấm thẻ trên ảnh chụp như ứng dụng quét (học CamScanner / Bá Nin Quét, 11/11/2026 — tim_the): khung theo màu
    (cạnh Canny, vùng khác màu nền ở nhiều ngưỡng, GrabCut) làm mốc; khung dựng từ đoạn thẳng LSD chấm theo phần cạnh có đoạn thẳng
    phủ, tỉ lệ thật 85,6 : 54 sau khi khử phối cảnh, mép thẻ → nền xác nhận theo màu; bám từng cạnh vào đoạn thẳng ở độ phân giải cao
    (sai số góc ~0,1 mm); khung lệch tỉ lệ thì kéo cạnh lọt trong thẻ ra cho đủ (_bu_ti_le). Rồi nắn phẳng về đúng cỡ thẻ ở 300 dpi —
    in ra đúng cỡ thật như bản photo —, xoay đúng chiều (MRZ ở đáy mặt sau, QR ở góc phải trên mặt trước), làm rõ (color2 của
    Bá Nin Quét + cân trắng nhẹ), tô trắng ngoài bốn góc bo; danh_gia → lời hướng dẫn chụp lại (mờ, lóa đèn, thẻ nhỏ, chạm mép ảnh,
    tối). Không tìm được (thẻ sát mép ảnh, nền cùng màu thẻ) → giữ nguyên ảnh, báo cat=False.
  - doc_cccd(truoc, sau): họ tên + số CCCD. Mã QR trên thẻ gắn chip / thẻ căn cước trước (chuỗi "số|CMND cũ|họ tên|ngày sinh|giới tính|
    nơi thường trú|ngày cấp…" — chính xác tuyệt đối); không đọc được QR (thẻ cũ, ảnh mờ, lóa) thì RapidOCR chữ in của mặt trước, kèm
    vùng MRZ mặt sau (số CCCD, tên không dấu để chọn đúng dòng họ tên — 14/11/2026, học từ CamScan_v2); số bị OCR tách được ghép lại,
    họ "NGUYEN / NGUYÊN" thành "NGUYỄN".
  - chuan_chu_ky(png): ảnh chữ ký vẽ trên màn hình → PNG nền trong suốt, nét đen, cắt sát nét.

Chạy hoàn toàn trên máy (OpenCV đi kèm rapidocr, RapidOCR offline) — ảnh CCCD không gửi ra ngoài. Thiếu OpenCV / RapidOCR: ảnh giữ
nguyên, không tự điền (người nhập gõ tay).
"""

import io
import math
import re

THE_PX = (1012, 638)            # 85,6 × 54 mm ở 300 dpi
EDGE_TRIM_PX = 6                      # cắt lẹm vào mỗi cạnh (~0,5 mm) khi chưa bám được mép (khung theo màu) — không in viền nền quanh thẻ
ID_NUMBER_RE = re.compile(r'(?<!\d)(0\d{11})(?!\d)')
NAME_LABEL_RE = re.compile(r'ho\s*(va|,?\s*chu\s*dem\s*va)?\s*ten|full\s*name')


def _cv():
    try:
        import cv2
        import numpy as np
        return cv2, np
    except ImportError:
        return None, None


def _giai(jpeg):
    cv2, np = _cv()
    if cv2 is None:
        return None
    return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)


TY_LE_THE = 85.6 / 54
CONFIDENT_SCORE = 0.75                # ứng viên nhanh (cạnh / khác màu nền) đạt mức này thì khỏi chạy GrabCut (~1–1,5 s)
BACKGROUND_THRESHOLDS = (10, 15, 20, 28, 38, 50)    # các ngưỡng khác màu nền (đơn vị Lab) quét thử
MIN_SCORE = 0.3            # dưới mức này coi như không thấy thẻ: giữ nguyên ảnh
RATIO_FIX_RANGE = (0.045, 0.20)         # tỉ lệ thật lệch 85,6 : 54 trong khoảng này thì bù cạnh hụt (_bu_ti_le); dưới 4,5 % là sai số ước
                                # lượng tỉ lệ thật (±2–3 %, ảnh thật 11/11/2026: 2,5 % kéo nhầm cạnh ra vải); trên 20 %: không tin


def _quad(c):
    """Đường viền → (4 góc float32, minAreaRect): tứ giác lồi của approxPolyDP (thẻ chụp nghiêng phối cảnh) hoặc hình chữ nhật nhỏ nhất
    bao quanh (góc thẻ bo tròn, viền lượn)."""
    cv2, np = _cv()
    hcn = cv2.minAreaRect(c)
    chu_vi = cv2.arcLength(c, True)
    for e in (0.01, 0.02, 0.03, 0.04, 0.05):
        g = cv2.approxPolyDP(c, e * chu_vi, True)
        if len(g) == 4 and cv2.isContourConvex(g):
            return g.reshape(-1, 2).astype('float32'), hcn
    return cv2.boxPoints(hcn).astype('float32'), hcn


def _contour_score(c, dien_tich):
    """Điểm 0–1 của một đường viền là tấm thẻ: độ vuông (diện tích / hình chữ nhật bao) × độ gần tỉ lệ 85,6 : 54 × đủ lớn → (điểm, 4 góc)."""
    cv2, np = _cv()
    a = cv2.contourArea(c)
    if a < 0.04 * dien_tich or a > 0.97 * dien_tich:
        return 0.0, None
    goc, hcn = _quad(c)
    cw, ch = hcn[1]
    if not cw or not ch:
        return 0.0, None
    ty = max(cw, ch) / min(cw, ch)
    return float(a / (cw * ch) * np.exp(-abs(np.log(ty / TY_LE_THE)) * 4) * min(1.0, a / (0.15 * dien_tich))), goc


def _best_contour(mat_na, dien_tich):
    cv2, _ = _cv()
    vien, _ = cv2.findContours(mat_na, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return max((_contour_score(c, dien_tich) for c in vien), key=lambda x: x[0], default=(0.0, None))


def _mat_na_canh(nho):
    """Cạnh Canny làm dày — tốt khi thẻ nằm trên nền tối, trơn."""
    cv2, np = _cv()
    xam = cv2.GaussianBlur(cv2.cvtColor(nho, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    return cv2.dilate(cv2.Canny(xam, 30, 100), np.ones((3, 3), np.uint8), iterations=2)


def _kc_nen(nho):
    """Khoảng cách màu (Lab) của từng điểm tới màu nền = trung vị dải mép ảnh. Làm mờ mạnh (σ 4 px trên ảnh 900 px) cho vân vải, đường
    may tan vào màu nền."""
    cv2, np = _cv()
    lab = cv2.cvtColor(cv2.GaussianBlur(nho, (0, 0), 4), cv2.COLOR_BGR2LAB).astype('float32')
    b = 12
    vien = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3), lab[:, :b].reshape(-1, 3), lab[:, -b:].reshape(-1, 3)])
    return np.linalg.norm(lab - np.median(vien, axis=0), axis=2)


def _mat_na_nguong(kc, nguong):
    """Điểm khác màu nền quá `nguong` (đơn vị Lab), vá lỗ / bỏ hạt."""
    cv2, np = _cv()
    m = (kc > nguong).astype('uint8') * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))


def _otsu_mask(nho):
    """Khác màu nền, ngưỡng Otsu (không thấp hơn 1,2 × phân vị 90 độ lệch của dải mép), làm mờ nhẹ — trên ảnh CCCD thật trên vải sáng
    cho mặt nạ gợi ý GrabCut tốt nhất (giữ được dải sáng đầu mặt sau thẻ mà ngưỡng cố định coi là nền)."""
    cv2, np = _cv()
    lab = cv2.cvtColor(cv2.GaussianBlur(nho, (7, 7), 0), cv2.COLOR_BGR2LAB).astype('float32')
    b = 12
    vien = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3), lab[:, :b].reshape(-1, 3), lab[:, -b:].reshape(-1, 3)])
    nen = np.median(vien, axis=0)
    kc = np.linalg.norm(lab - nen, axis=2)
    lon = max(float(kc.max()), 1.0)
    kc8 = np.clip(kc / lon * 255, 0, 255).astype('uint8')
    otsu, _ = cv2.threshold(kc8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    nguong = max(otsu, float(np.percentile(np.linalg.norm(vien - nen, axis=1), 90)) / lon * 255 * 1.2)
    m = (kc8 > nguong).astype('uint8') * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))


GRABCUT_PX = 750                # GrabCut chạy trên ảnh thu về cạnh dài này (900 px: ~1,1 s mỗi lượt): khung theo màu chỉ làm mốc, mép bám
                                # lại sau. Bộ đo ảnh tổng hợp 11/11/2026: 600 px nhanh gấp đôi nhưng hụt vài ca, 750 px ngang 900 px


def _grabcut_mask(nho, goi_y):
    """GrabCut (mô hình màu tiền cảnh / nền): mép ảnh chắc là nền, vùng khác màu nền (goi_y) có lẽ là thẻ, lõi của nó chắc là thẻ.
    Chạy trên ảnh thu về GRABCUT_PX rồi phóng mặt nạ về cỡ `nho`."""
    cv2, np = _cv()
    H0, W0 = nho.shape[:2]
    k = min(1.0, GRABCUT_PX / max(H0, W0))
    if k < 1:
        co = (int(round(W0 * k)), int(round(H0 * k)))
        nho, goi_y = cv2.resize(nho, co, interpolation=cv2.INTER_AREA), cv2.resize(goi_y, co, interpolation=cv2.INTER_NEAREST)
    m = np.full(nho.shape[:2], cv2.GC_PR_BGD, np.uint8)
    b = max(4, int(round(8 * k)))
    m[:b], m[-b:], m[:, :b], m[:, -b:] = cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD
    m[goi_y > 0] = cv2.GC_PR_FGD
    lo = max(9, int(round(25 * k)) | 1)
    m[cv2.erode(goi_y, np.ones((lo, lo), np.uint8)) > 0] = cv2.GC_FGD
    if not (m == cv2.GC_FGD).any() and not (m == cv2.GC_PR_FGD).any():
        return np.zeros((H0, W0), np.uint8)
    cv2.setRNGSeed(20261111)                       # GrabCut khởi tạo k-means ngẫu nhiên: cố định để cùng ảnh luôn ra cùng khung
    try:
        cv2.grabCut(nho, m, None, np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64), 4, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return np.zeros((H0, W0), np.uint8)
    ra = np.where((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD), 255, 0).astype('uint8')
    if k < 1:
        ra = cv2.resize(ra, (W0, H0), interpolation=cv2.INTER_NEAREST)
    return cv2.morphologyEx(ra, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))


def _card_corners(img):
    """Bốn góc thẻ (float32, toạ độ ảnh gốc) hoặc None. Như máy quét tài liệu, trên ảnh thu về 900 px: cạnh Canny (thẻ trên nền tối,
    trơn) + vùng khác màu nền theo ngưỡng Otsu (_otsu_mask) và ở nhiều ngưỡng BACKGROUND_THRESHOLDS (thẻ trên vải / giấy sáng có hoa văn —
    người dùng thử thẻ thật 10/11/2026, cách cũ chỉ dò cạnh không thấy viền; một ngưỡng cố định không hợp mọi ảnh: mép ảnh thật có bóng
    đổ, vật khác lọt vào); chưa chắc (< CONFIDENT_SCORE) thì GrabCut gợi ý bằng mặt nạ Otsu và mặt nạ tốt nhất của lượt quét ngưỡng; lấy
    ứng viên điểm cao nhất (_contour_score)."""
    cv2, np = _cv()
    h, w = img.shape[:2]
    k = min(1.0, 900 / max(h, w))
    nho = cv2.resize(img, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else img
    dien_tich = nho.shape[0] * nho.shape[1]
    otsu = _otsu_mask(nho)
    ung_vien = [_best_contour(_mat_na_canh(nho), dien_tich), _best_contour(otsu, dien_tich)]
    kc = _kc_nen(nho)
    goi_y, diem_goi_y = None, -1.0
    for nguong in BACKGROUND_THRESHOLDS:
        m = _mat_na_nguong(kc, nguong)
        uv = _best_contour(m, dien_tich)
        ung_vien.append(uv)
        if uv[0] > diem_goi_y:
            goi_y, diem_goi_y = m, uv[0]
    if max(d for d, _ in ung_vien) < CONFIDENT_SCORE:
        for m in (otsu, goi_y):
            if m is not None and m.any():
                ung_vien.append(_best_contour(_grabcut_mask(nho, m), dien_tich))
    diem, goc = max(ung_vien, key=lambda x: x[0])
    return goc / k if goc is not None and diem >= MIN_SCORE else None


def _detail_inside(img, q, rong, cao, day):
    """Mức chi tiết mịn (trung bình |Laplacian|) của dải rộng `day` px NẰM TRONG mỗi cạnh của tứ giác q (đã xếp, đã nắn) → {'tren',
    'duoi', 'trai', 'phai'}. Thẻ thật chừa lề trống quanh nội dung in: cạnh thật có dải trong ít chi tiết; cạnh bị hụt (lọt trong thẻ)
    có chữ / hoa văn chạm sát. Đo ở dải ngoài hay độ sắc của chính cạnh không phân biệt được: mép thẻ sáng gần như hòa vào vải sáng."""
    cv2, np = _cv()
    W, H, L = int(rong), int(cao), 4
    M = cv2.getPerspectiveTransform(q, np.array([[L, L], [W + L, L], [W + L, H + L], [L, H + L]], dtype='float32'))
    xam = cv2.cvtColor(cv2.warpPerspective(img, M, (W + 2 * L, H + 2 * L)), cv2.COLOR_BGR2GRAY).astype('float32')
    lap = np.abs(cv2.Laplacian(xam, cv2.CV_32F, ksize=1))
    d, x0, x1, y0, y1 = int(day), L + W // 10, L + W * 9 // 10, L + H // 10, L + H * 9 // 10
    tb = lambda a: float(a.mean()) if a.size else 0.0
    return {'tren': tb(lap[L + 3:L + d, x0:x1]), 'duoi': tb(lap[H + L - d:H + L - 3, x0:x1]),
            'trai': tb(lap[y0:y1, L + 3:L + d]), 'phai': tb(lap[y0:y1, W + L - d:W + L - 3])}


def _mrz_inside(img, q, rong, cao):
    """Vị trí trung bình (0 = cạnh trên, 1 = cạnh dưới của tứ giác q đã xếp) các dòng MRZ thấy trong tứ giác, hoặc None."""
    cv2, np = _cv()
    W, H = max(int(rong), 16), max(int(cao), 16)
    M = cv2.getPerspectiveTransform(np.asarray(q, 'float32'), np.float32([[0, 0], [W, 0], [W, H], [0, H]]))
    dong = _mrz_line(cv2.cvtColor(cv2.warpPerspective(img, M, (W, H)), cv2.COLOR_BGR2GRAY))
    return float(np.mean(dong)) if len(dong) >= 2 else None


def _bu_ti_le(img, goc):
    """Khung tìm được lệch tỉ lệ thẻ 85,6 : 54 quá RATIO_FIX_RANGE (4,5 % … 20 %) — một cạnh nằm lọt trong thẻ (dải sáng đầu mặt sau gần màu nền
    nên mọi cách tách theo màu coi là nền) → kéo cạnh có nội dung in CHẠM SÁT (dải trong nhiều chi tiết hơn cạnh đối diện — _detail_inside)
    ra cho đủ tỉ lệ; cạnh thật (có lề trống) giữ nguyên. Thấy ba dòng MRZ (mặt sau) thì kéo cạnh xa MRZ — dải sáng ở đầu mặt sau,
    MRZ ở đáy (_mrz_inside; chữ chạm sát đoán nhầm khi MRZ sát mép dưới). Tỉ lệ đo sau khi khử phối cảnh (_ty_le_that, 11/11/2026: thẻ chụp nghiêng
    có tỉ lệ trên ảnh 1,71 mà thật là 1,55 — đo trên ảnh thì kéo nhầm), và tỉ lệ trên ảnh cũng phải lệch quá ngưỡng cùng chiều (ước
    lượng tỉ lệ thật có khi trượt); thẻ nằm dọc trong ảnh cũng bù. → 4 góc xếp vòng."""
    _, np = _cv()
    q = _xep_vong(goc).astype('float32')
    h, w = img.shape[:2]
    doc = (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) < (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1]))
    if doc:                                        # thẻ nằm dọc: xoay vòng góc cho cạnh "trên" là cạnh dài
        q = np.roll(q, -1, axis=0)
    tl, tr, br, bl = q
    rong = (np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2
    cao = (np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2
    lech = _ty_le_that(q, w, h) / TY_LE_THE if rong and cao else 1.0
    bk = (rong / cao) / TY_LE_THE if rong and cao else 1.0
    # ước lượng tỉ lệ thật có khi trượt (tứ giác lạ, ống kính lệch tâm): chỉ bù khi tỉ lệ trên ảnh cũng lệch quá ngưỡng cùng chiều
    if abs(lech - 1) < RATIO_FIX_RANGE[0] or abs(lech - 1) > RATIO_FIX_RANGE[1] or abs(bk - 1) < RATIO_FIX_RANGE[0] or (lech > 1) != (bk > 1):
        return np.roll(q, 1, axis=0) if doc else q
    ct = _detail_inside(img, q, rong, cao, max(12.0, min(abs(rong / TY_LE_THE - cao), abs(cao * TY_LE_THE - rong), 0.08 * cao)))
    if lech > 1:                                   # thấp quá: thiếu cạnh trên hoặc dưới
        k = lech
        mrz = _mrz_inside(img, q, rong, cao)
        # mặt sau: dải sáng bị coi là nền nằm ở đầu thẻ, đối diện ba dòng MRZ — kéo cạnh xa MRZ; không thấy MRZ thì theo chữ chạm sát
        if (mrz > 0.5) if mrz is not None else ct['tren'] >= ct['duoi']:
            tl, tr = bl + (tl - bl) * k, br + (tr - br) * k
        else:
            bl, br = tl + (bl - tl) * k, tr + (br - tr) * k
    else:                                          # hẹp quá: thiếu cạnh trái hoặc phải
        k = 1 / lech
        if ct['trai'] >= ct['phai']:
            tl, bl = tr + (tl - tr) * k, br + (bl - br) * k
        else:
            tr, br = tl + (tr - tl) * k, bl + (br - bl) * k
    moi = np.array([tl, tr, br, bl], dtype='float32')
    if (moi < -0.02 * max(h, w)).any() or (moi[:, 0] > w * 1.02).any() or (moi[:, 1] > h * 1.02).any():
        moi = q                                    # kéo ra ngoài ảnh (thẻ sát mép ảnh): giữ khung cũ
    moi = np.clip(moi, 0, [w - 1, h - 1]).astype('float32')
    return np.roll(moi, 1, axis=0) if doc else moi


# ---------------------------------------------------------------- tìm khung theo đoạn thẳng, bám mép, làm rõ (11/11/2026)
# Người dùng 11/11/2026: "cắt từ cái ảnh gốc tôi vừa chụp bao giờ ra output đẹp như camscanner thì là ok". Học từ engine quét của
# CamScanner (pageScan.node: tách vùng → getEdge → đoạn thẳng EDLines / Hough → formQuadrangles → refineQuad; cardCut; direction_net)
# và từ Bá Nin Quét (EdgeRefiner, ImageEnhancer color2 — mã của chính dự án, nay ở ba-nin-quet/). Không chép mô hình hay mã
# của CamScanner: chỉ làm lại ý tưởng bằng thuật toán công khai (LSD của OpenCV, Zhang & He 2007).
#   - _line_frame: đoạn thẳng LSD → gom thành đường → ghép hai cặp gần song song thành tứ giác → chấm điểm: phần cạnh có đoạn thẳng
#     phủ, tỉ lệ thật 85,6 : 54 sau khi khử phối cảnh (_ty_le_that), mép thẻ → nền xác nhận theo màu (_confirm_edges), độ trùng với khung
#     tìm theo màu (_card_corners) để không bắt nhầm hình chữ nhật bên trong thẻ (ô ảnh, ô vân tay) hay đường may trên vải.
#   - _snap_to_segments: mỗi cạnh lấy các đoạn LSD cùng hướng sát cạnh ở độ phân giải cao, gom theo khoảng cách, khớp đường → góc dưới 1 px.
#     Thẻ tối hơn vải sáng thì cách dò theo màu của Bá Nin Quét bắt vào mép bóng đổ; đoạn thẳng nằm đúng mép thẻ (ảnh thật 11/11/2026).
#   - _xoay_dung: thẻ lộn ngược → xoay 180° (ba dòng MRZ ở đáy mặt sau; mã QR ở góc phải trên mặt trước).
#   - lam_ro_the: công thức color2 của Bá Nin Quét (nâng sáng, bù bóng theo vùng, đường cong tông, làm nét nhẹ) + cân trắng nhẹ.
#   - _bo_goc: tô trắng phần ngoài bốn góc bo 3,18 mm như bản quét (cardCut).
CORNER_RADIUS_RATIO = 3.18 / 85.6      # bán kính góc bo thẻ ID-1 (ISO/IEC 7810) theo bề rộng thẻ
FIND_PX = 1000                   # cạnh dài ảnh khi dò đoạn thẳng tìm khung
SNAP_PX = 1600                   # cạnh dài vùng quanh thẻ khi bám mép theo đoạn thẳng
COLOR_PX = 1600                   # cạnh dài bản đồ màu khi xác nhận mép thẻ → nền
RATIO_TOLERANCE = 0.2                # tỉ lệ thật lệch 85,6 : 54 quá mức này (log) thì không phải thẻ
WHITE_BALANCE_STRENGTH = 0.6                 # mức cân trắng (0 = giữ màu chụp, 1 = trung tính hẳn)


def _doan_thang(xam, dai_toi_thieu):
    """Đoạn thẳng LSD (x1, y1, x2, y2) dài ít nhất `dai_toi_thieu` px; bản OpenCV không có LSD → mảng rỗng."""
    cv2, np = _cv()
    try:
        d = cv2.createLineSegmentDetector().detect(xam)[0]
    except (cv2.error, AttributeError):
        return np.zeros((0, 4))
    if d is None:
        return np.zeros((0, 4))
    d = d.reshape(-1, 4).astype('float64')
    return d[np.hypot(d[:, 2] - d[:, 0], d[:, 3] - d[:, 1]) >= dai_toi_thieu]


def _gom_duong(d, goc_tol=2.5, kc_tol=3.0, toi_da=36):
    """Đoạn thẳng → đường (điểm giữa, hướng đơn vị, pháp tuyến, tổng dài): đoạn dài trước, đoạn sau cùng hướng (±goc_tol°) và hai đầu
    cách đường đại diện ≤ kc_tol px thì vào chung; hướng mỗi đường khớp lại theo mọi đầu đoạn (trọng số độ dài)."""
    _, np = _cv()
    L = np.hypot(d[:, 2] - d[:, 0], d[:, 3] - d[:, 1])
    sin_tol = np.sin(np.radians(goc_tol))
    cum, dai_dien = [], []
    for i in np.argsort(-L):
        a, b = d[i, :2], d[i, 2:]
        u = (b - a) / L[i]
        for c, (o, n) in enumerate(dai_dien):
            if abs(u @ n) <= sin_tol and abs((a - o) @ n) <= kc_tol and abs((b - o) @ n) <= kc_tol:
                cum[c].append(i)
                break
        else:
            cum.append([i])
            dai_dien.append((a, np.array([-u[1], u[0]])))
    ra = []
    for c in cum:
        P = np.concatenate([d[c, :2], d[c, 2:]])
        W = np.concatenate([L[c], L[c]])
        m = (P * W[:, None]).sum(0) / W.sum()
        Q = P - m
        u = np.linalg.eigh((Q * W[:, None]).T @ Q)[1][:, 1]
        ra.append((m, u, np.array([-u[1], u[0]]), float(L[c].sum())))
    ra.sort(key=lambda x: -x[3])
    return ra[:toi_da]


def _giao(l1, l2):
    """Giao điểm hai đường (điểm, hướng) hoặc None khi song song."""
    o1, d1, o2, d2 = l1[0], l1[1], l2[0], l2[1]
    cross = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(cross) < 1e-6:
        return None
    t = ((o2[0] - o1[0]) * d2[1] - (o2[1] - o1[1]) * d2[0]) / cross
    return o1 + d1 * t


def _xep_vong(g):
    """4 góc → thứ tự vòng (trên-trái, trên-phải, dưới-phải, dưới-trái) theo góc quanh tâm — đúng cả khi thẻ xoay ~45°."""
    _, np = _cv()
    g = np.asarray(g, 'float64')
    c = g.mean(0)
    g = g[np.argsort(np.arctan2(g[:, 1] - c[1], g[:, 0] - c[0]))]
    return np.roll(g, -int(np.argmin(g.sum(1))), axis=0)


def _segment_angle(d):
    """Hướng đơn vị của từng đoạn thẳng (x1, y1, x2, y2) — _covers dùng; tính một lần cho cả loạt khung."""
    _, np = _cv()
    sd = d[:, 2:] - d[:, :2]
    return sd / np.linalg.norm(sd, axis=1)[:, None]


def _covers(d, a, b, goc_tol=5.0, huong=None):
    """Phần cạnh a→b (bỏ 6 % mỗi đầu vì góc bo) có đoạn thẳng cùng hướng nằm sát cạnh phủ lên, 0–1. huong: _segment_angle(d) tính sẵn."""
    _, np = _cv()
    v = b - a
    L = float(np.linalg.norm(v))
    if L < 1 or not len(d):
        return 0.0
    u = v / L
    n = np.array([-u[1], u[0]])
    p1, p2 = d[:, :2] - a, d[:, 2:] - a
    cung = np.abs((_segment_angle(d) if huong is None else huong) @ n) <= np.sin(np.radians(goc_tol))
    ok = cung & (np.maximum(np.abs(p1 @ n), np.abs(p2 @ n)) <= max(3.0, 0.012 * L))
    if not ok.any():
        return 0.0
    t1, t2 = p1[ok] @ u, p2[ok] @ u
    lo = np.clip(np.minimum(t1, t2), 0.06 * L, 0.94 * L)
    hi = np.clip(np.maximum(t1, t2), 0.06 * L, 0.94 * L)
    tong, cuoi = 0.0, 0.06 * L
    for i in np.argsort(lo):
        if hi[i] > cuoi:
            tong += hi[i] - max(lo[i], cuoi)
            cuoi = hi[i]
    return tong / (0.88 * L)


def _ty_le_that(c, W, H, tra_uoc=False):
    """Tỉ lệ rộng (cạnh trên-trái → trên-phải) / cao THẬT của hình chữ nhật chụp phối cảnh, khử phối cảnh theo Zhang & He (2007,
    "Whiteboard scanning and image enhancement"), tâm quang học ở giữa ảnh W × H. Không ước được tiêu cự hợp lý (chụp gần như thẳng,
    tứ giác lạ) → tỉ lệ cạnh trung bình trên ảnh. Ảnh thật 11/11/2026: thẻ chụp nghiêng có tỉ lệ trên ảnh 1,71 mà tỉ lệ thật 1,55.
    tra_uoc=True → (tỉ lệ, True nếu ước được tiêu cự hợp lý). Tính bằng số thực của Python (không numpy): _line_frame gọi hàng chục
    nghìn lần trên vectơ 3 phần tử, numpy chậm hơn ~10 lần vì phí gọi hàm (20/11/2026)."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = [(float(p[0]), float(p[1])) for p in c]      # tl, tr, br, bl
    bieu_kien = ((math.hypot(x1 - x0, y1 - y0) + math.hypot(x2 - x3, y2 - y3)) /
                 max(math.hypot(x3 - x0, y3 - y0) + math.hypot(x2 - x1, y2 - y1), 1e-9))
    ra = (lambda r, uoc=False: (r, uoc)) if tra_uoc else (lambda r, uoc=False: r)

    def cheo(a, b):                                # tích có hướng của hai điểm đồng nhất (x, y, 1)
        return (a[1] - b[1], b[0] - a[0], a[0] * b[1] - a[1] * b[0])

    def nhan(a, b):
        return a[0] * b[0] + a[1] * b[1] + a[2]    # b là điểm (x, y, 1)

    def chia(t, m):                                # như numpy: chia 0 → inf / nan
        if m != 0:
            return t / m
        return math.nan if t == 0 else math.copysign(math.inf, t) * math.copysign(1.0, m)

    tl, tr, br, bl = (x0, y0, 1.0), (x1, y1, 1.0), (x2, y2, 1.0), (x3, y3, 1.0)
    k2 = chia(nhan(cheo(tl, br), bl), nhan(cheo(tr, br), bl))
    k3 = chia(nhan(cheo(tl, br), tr), nhan(cheo(bl, br), tr))
    n2 = (k2 * x1 - x0, k2 * y1 - y0, k2 - 1.0)
    n3 = (k3 * x3 - x0, k3 * y3 - y0, k3 - 1.0)
    u0, v0 = W / 2, H / 2
    if not all(map(math.isfinite, n2 + n3)) or abs(n2[2] * n3[2]) < 1e-9:
        return ra(bieu_kien)
    f2 = -((n2[0] * n3[0] - (n2[0] * n3[2] + n2[2] * n3[0]) * u0 + n2[2] * n3[2] * u0 * u0) +
           (n2[1] * n3[1] - (n2[1] * n3[2] + n2[2] * n3[1]) * v0 + n2[2] * n3[2] * v0 * v0)) / (n2[2] * n3[2])
    if not math.isfinite(f2) or f2 <= 0 or not (0.5 * max(W, H) <= math.sqrt(f2) <= 3 * max(W, H)):
        return ra(bieu_kien)                       # tiêu cự ngoài khoảng điện thoại: ước lượng không ổn định
    f = math.sqrt(f2)

    def do_dai2(n):                                # n·B·n với B = A⁻ᵀA⁻¹, A = [[f, 0, u0], [0, f, v0], [0, 0, 1]]
        return ((n[0] - u0 * n[2]) / f) ** 2 + ((n[1] - v0 * n[2]) / f) ** 2 + n[2] ** 2

    r2 = chia(do_dai2(n2), do_dai2(n3))
    return ra(math.sqrt(r2), True) if math.isfinite(r2) and r2 > 0 else ra(bieu_kien)


def _iou(a, b):
    """Độ trùng (giao / hợp) của hai tứ giác lồi."""
    cv2, np = _cv()
    a, b = np.asarray(a, 'float32'), np.asarray(b, 'float32')
    try:
        giao = cv2.intersectConvexConvex(a, b)[0]
    except cv2.error:
        return 0.0
    hop = cv2.contourArea(a) + cv2.contourArea(b) - giao
    return float(giao / hop) if hop > 0 else 0.0


def _color_map(img):
    """Ảnh RGB 0–1 (float32) cạnh dài ≤ COLOR_PX để đo màu dọc pháp tuyến cạnh, cùng hệ số thu nhỏ."""
    cv2, _ = _cv()
    h, w = img.shape[:2]
    k = min(1.0, COLOR_PX / max(h, w))
    nho = cv2.resize(img, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    return cv2.cvtColor(nho, cv2.COLOR_BGR2RGB).astype('float32') / 255, k


def _color_edge(m, P, N, dai, cua_so=3):
    """Vị trí mép thẻ → nền dọc pháp tuyến N (ra ngoài) tại các điểm P, trong dải ±dai px (NaN khi không thấy) — EdgeRefiner.edgeOffset
    của Bá Nin Quét: chỗ đổi màu (Chebyshev ≥ 0,05) đúng chiều từ thẻ sang nền xa, sau nó chỉ còn nền (≥ 85 % dải giống nền xa trong 0,1
    hoặc là bóng đổ cùng sắc), lấy chỗ trong cùng, nội suy dưới 1 px."""
    cv2, np = _cv()
    reach, w = int(np.ceil(dai)), cua_so
    s = np.arange(-reach - w, reach + w + 1, dtype='float32')
    X = (P[:, 0:1] + N[0] * s[None]).astype('float32')
    Y = (P[:, 1:2] + N[1] * s[None]).astype('float32')
    h, ww = m.shape[:2]
    hop_le = ((X >= 0) & (X <= ww - 1) & (Y >= 0) & (Y <= h - 1)).all(axis=1)
    C = cv2.remap(m, X, Y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    S, n = X.shape
    luma = lambda c: 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]
    cheb = lambda a, b: np.abs(a - b).max(axis=-1)
    cs = np.concatenate([np.zeros((S, 1, 3), 'float32'), np.cumsum(C, axis=1)], axis=1)
    sau, xa = cs[:, w] / w, (cs[:, n] - cs[:, n - w]) / w
    sang_trong = luma(sau) >= luma(xa)
    idx = np.arange(w, 2 * reach + w + 1)
    trong, ngoai = (cs[:, idx] - cs[:, idx - w]) / w, (cs[:, idx + w + 1] - cs[:, idx + 1]) / w
    manh = np.where((luma(trong) > luma(ngoai)) == sang_trong[:, None], cheb(trong, ngoai), 0.0)
    lc, lx = luma(C), luma(xa)[:, None]
    ti = np.where(lc > 0.02, lx / np.maximum(lc, 1e-6), 0)
    bong = sang_trong[:, None] & (lc < lx) & (lc > 0.02) & (cheb(C * ti[..., None], xa[:, None]) <= 0.15)
    cd = np.concatenate([np.zeros((S, 1)), np.cumsum((cheb(C, xa[:, None]) <= 0.1) | bong, axis=1)], axis=1)
    ra = np.full(S, np.nan)
    for i in np.nonzero(hop_le & (manh.max(axis=1) >= 0.05))[0]:
        san = max(0.05, 0.25 * manh[i].max())
        for j in np.nonzero(manh[i] >= san)[0]:
            dau = idx[j] + w + 1
            con = n - dau
            if con < 2 * w:
                break
            if cd[i, dau + 2 * w] - cd[i, dau] < 2 * w or cd[i, n] - cd[i, dau] < 0.85 * con:
                continue
            f = 0.0
            if 0 < j < len(idx) - 1:
                a, b, c = manh[i, j - 1], manh[i, j], manh[i, j + 1]
                if a - 2 * b + c < 0:
                    f = max(min(0.5 * (a - c) / (a - 2 * b + c), 0.5), -0.5)
            ra[i] = j - reach + f
            break
    return ra


def _confirm_edges(m, q, ti_le=0.035, so=24):
    """Phần điểm trên từng cạnh của tứ giác q (toạ độ bản đồ màu m) thấy mép thẻ → nền thật trong dải hẹp — 4 số 0–1. Hình chữ nhật
    bên trong thẻ (ô ảnh, khung QR) hay đường may trên vải không qua được ở ít nhất một cạnh (Bá Nin Quét edgesAreClear). Cạnh nằm ngoài
    ảnh (thẻ chạm mép ảnh) không đo được: NaN (khi chấm điểm một cạnh như vậy tính 0,6 — trung lập; hai cạnh trở lên tính 0)."""
    _, np = _cv()
    q = np.asarray(q, 'float64')
    tam = q.mean(0)
    dai_c = [float(np.linalg.norm(q[(i + 1) % 4] - q[i])) for i in range(4)]
    dai = max(3.0, ti_le * min(dai_c))
    ra = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        D = (b - a) / max(dai_c[i], 1e-9)
        N = np.array([-D[1], D[0]])
        if ((a + b) / 2 - tam) @ N < 0:
            N = -N
        t = dai_c[i] * (0.1 + 0.8 * np.arange(so) / (so - 1))
        P = a[None] + D[None] * t[:, None]
        ngoai = P + N * (dai + 4)                  # điểm đo phải nằm trong ảnh: thẻ chạm mép ảnh thì cạnh đó không đo được
        trong = (ngoai >= 0).all(axis=1) & (ngoai[:, 0] <= m.shape[1] - 1) & (ngoai[:, 1] <= m.shape[0] - 1)
        if trong.sum() < 0.3 * so:
            ra.append(float('nan'))                # không đo được
            continue
        ra.append(float((~np.isnan(_color_edge(m, P[trong], N, dai))).mean()))
    return ra


def _line_frame(img, goi_y=None, them=(), so_xet=12):
    """Tứ giác thẻ dựng từ đoạn thẳng (toạ độ ảnh gốc, đã xếp vòng) → (q, nguon) với nguon 'duong' (khung đoạn thẳng), 'them' (một
    khung trong `them` — khung theo màu đã bám mép) hay 'goi_y', hoặc (None, None). goi_y: khung tìm theo màu
    (_card_corners) — vừa là một ứng viên, vừa làm mốc: ứng viên trùng ít với nó bị hạ điểm (hình chữ nhật bên trong thẻ khớp tỉ lệ
    tình cờ: trùng dưới 80 % thì loại, còn lại điểm × độ trùng²) — chỉ khi chính các cạnh của nó là mép thẻ → nền. Điểm sơ bộ = phần cạnh có đoạn thẳng phủ × độ gần tỉ lệ thật 85,6 : 54 × đủ lớn; `so_xet` ứng viên
    cao nhất được xác nhận mép theo màu (_confirm_edges): điểm × (0,1 + 0,9 × trung bình) × (0,15 + 0,85 × cạnh kém nhất). Khung đoạn thẳng
    thắng mà xác nhận trung bình dưới 55 % thì nhường khung theo màu (như cách cũ: thà giữ khung màu hơn bắt nhầm); khung thắng nằm
    trọn trong khung theo màu đã bám mép lớn hơn ≥ 15 % có điểm ≥ 35 % thì lấy khung bao ngoài."""
    cv2, np = _cv()
    h, w = img.shape[:2]
    k = min(1.0, FIND_PX / max(h, w))
    nho = cv2.resize(img, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    H, W = nho.shape[:2]
    dien_tich = H * W
    d = _doan_thang(cv2.cvtColor(nho, cv2.COLOR_BGR2GRAY), 0.015 * max(H, W))
    ds = [x for x in _gom_duong(d[np.hypot(d[:, 2] - d[:, 0], d[:, 3] - d[:, 1]) >= 0.02 * max(H, W)]) if x[3] >= 0.04 * min(H, W)]
    huong = [np.arctan2(x[1][1], x[1][0]) % np.pi for x in ds]
    cap = []                                       # cặp đường gần song song (lệch ≤ 25°: thẻ nghiêng 30° thì hai cạnh hội tụ ~15°),
    for i in range(len(ds)):                       # cách nhau đủ xa
        for j in range(i + 1, len(ds)):
            dg = abs(huong[i] - huong[j])
            if min(dg, np.pi - dg) > np.radians(25):
                continue
            tach = abs((ds[j][0] - ds[i][0]) @ ds[i][2])
            if tach >= 0.08 * min(H, W):
                u = ds[i][1] + ds[j][1] * np.sign(ds[i][1] @ ds[j][1])
                cap.append((i, j, tach, np.arctan2(u[1], u[0]) % np.pi, min(dg, np.pi - dg)))
    ung = []
    for x in range(len(cap)):
        i, j, t1, g1, h1 = cap[x]
        for p, q, t2, g2, h2 in cap[x + 1:]:
            dg = abs(g1 - g2)
            if len({i, j, p, q}) < 4 or min(dg, np.pi - dg) < np.radians(60) or not 1.25 < max(t1, t2) / min(t1, t2) < 2.0:
                continue
            c = [_giao(ds[i], ds[p]), _giao(ds[p], ds[j]), _giao(ds[j], ds[q]), _giao(ds[q], ds[i])]
            if any(v is None for v in c):
                continue
            c = np.array(c)
            if (c < [-0.02 * W, -0.02 * H]).any() or (c > [1.02 * W, 1.02 * H]).any():
                continue
            c = _xep_vong(c)
            dt = cv2.contourArea(c.astype('float32'))
            if dt < 0.03 * dien_tich or not cv2.isContourConvex(c.astype('float32')):
                continue
            bk = ((np.linalg.norm(c[1] - c[0]) + np.linalg.norm(c[2] - c[3])) /
                  max(np.linalg.norm(c[3] - c[0]) + np.linalg.norm(c[2] - c[1]), 1e-9))
            if not 1.05 < max(bk, 1 / bk) < 2.6:          # lọc nhanh: phối cảnh điện thoại không kéo tỉ lệ 1,585 ra ngoài khoảng này
                continue
            ty, uoc = _ty_le_that(c, W, H, tra_uoc=True)
            if max(h1, h2) > np.radians(12) and not uoc:
                continue                           # cạnh hội tụ mạnh mà không ra phối cảnh máy ảnh hợp lý: tứ giác ngẫu nhiên (đường may)
            ty = max(ty, 1 / ty)
            if abs(np.log(ty / TY_LE_THE)) <= RATIO_TOLERANCE:
                ung.append((c, ty, dt))

    huong_d = _segment_angle(d) if len(d) else None

    def tran(ty, dt):                              # phần của điểm sơ bộ không phụ thuộc đoạn thẳng phủ
        return np.exp(-abs(np.log(ty / TY_LE_THE)) * 6) * min(1.0, dt / (0.08 * dien_tich))

    def so_bo(c, ty, dt, la_gy=False):
        ph = [_covers(d, c[e], c[(e + 1) % 4], huong=huong_d) for e in range(4)]
        # khung theo màu rộng hơn thẻ vài px nên đoạn thẳng ít khi nằm đúng cạnh của nó: cộng sẵn 0,15 và không xét độ đều 4 cạnh
        phu = 0.15 + np.mean(ph) if la_gy else np.mean(ph) * (0.6 + 0.4 * min(ph) / max(max(ph), 1e-6))
        return phu * tran(ty, dt)

    # so_xet khung điểm sơ bộ cao nhất (như sắp hết rồi lấy đầu, cùng thứ tự khi bằng điểm): phần phủ ≤ 1 nên điểm ≤ tran(); xét khung
    # theo tran giảm dần, dừng khi tran đã dưới điểm thứ so_xet — bỏ được phần lớn hàng chục nghìn khung (20/11/2026: tim_the 3–7 s/ảnh)
    tr_ung = [tran(ty, dt) for _, ty, dt in ung]
    tot_nhat = []                                  # (−điểm, chỉ số) đã sắp, giữ so_xet cái
    for i in sorted(range(len(ung)), key=lambda i: -tr_ung[i]):
        if len(tot_nhat) >= so_xet and tr_ung[i] * (1 + 1e-9) < -tot_nhat[-1][0]:
            break
        tot_nhat.append((-so_bo(*ung[i]), i))
        tot_nhat.sort()
        del tot_nhat[so_xet:]
    xep = [(-am, ung[i][0], 'duong') for am, i in tot_nhat]
    m, km = _color_map(img)
    for c in them:                                 # khung theo màu đã bám mép: chấm như khung đoạn thẳng
        c = _xep_vong(np.asarray(c, 'float64') * k)
        ty = _ty_le_that(c, W, H)
        xep.append((so_bo(c, max(ty, 1 / ty), cv2.contourArea(c.astype('float32'))), c, 'them'))
    gy, tin_gy = None, False
    if goi_y is not None:
        gy = _xep_vong(np.asarray(goi_y, 'float64') * k)
        ty = _ty_le_that(gy, W, H)
        xep.append((so_bo(gy, max(ty, 1 / ty), cv2.contourArea(gy.astype('float32')), la_gy=True), gy, 'goi_y'))
        # khung theo màu chỉ làm mốc khi chính các cạnh của nó là mép thẻ → nền (dải rộng 7 % vì nó rộng hơn thẻ vài px); khung sai
        # (vùng màu lan ra cả nền) mà vẫn làm mốc thì giết luôn khung đúng
        xn = np.array(_confirm_edges(m, gy / k * km, ti_le=0.07))
        do_duoc = xn[~np.isnan(xn)]                # phải đo được ≥ 3 cạnh: khung tràn ra ngoài ảnh không làm mốc
        tin_gy = len(do_duoc) >= 3 and do_duoc.min() >= 0.25 and do_duoc.mean() >= 0.5
    if not xep:
        return None, None
    tot, mau_tot, cham = (None, 0.0, None, 0.0), (None, 0.0, None), []
    for diem, c, nguon in xep:
        trung = 1.0 if nguon == 'goi_y' else _iou(c, gy) if gy is not None else 0.0
        if tin_gy and trung < 0.8:                 # hình chữ nhật bên trong thẻ (ô ảnh, ô vân tay) hay vật khác
            continue
        xn = np.array(_confirm_edges(m, c / k * km))
        # một cạnh ngoài ảnh (thẻ chạm mép ảnh): trung lập; từ hai cạnh trở lên là khung tràn ra ngoài — không có mép nào để tin
        xn = np.nan_to_num(xn, nan=0.6 if np.isnan(xn).sum() == 1 else 0.0)
        diem *= (0.1 + 0.9 * np.mean(xn)) * (0.15 + 0.85 * min(xn))
        if tin_gy:
            diem *= trung ** 2
        cham.append((c, diem, nguon, float(np.mean(xn))))
        if diem > tot[1]:
            tot = (c, diem, nguon, float(np.mean(xn)))
        if nguon != 'duong' and diem > mau_tot[1]:
            mau_tot = (c, diem, nguon)
    if tot[0] is not None:
        # ngoài cùng (Bá Nin Quét outermost): khung thắng nằm trọn trong khung theo màu ĐÃ BÁM MÉP (vùng màu của chính tấm thẻ, cạnh xác
        # nhận ≥ 60 %) lớn hơn hẳn mà điểm không quá kém → hình chữ nhật con bên trong thẻ (ô ảnh, ô vân tay — mặt thẻ đồng màu quanh nó
        # cũng qua được bước xác nhận) → lấy khung bao ngoài. Không lấy khung màu thô (thường lấn ra nền: ảnh thật 11/11/2026) hay tứ
        # giác đường thẳng bao ngoài (vân gỗ, nếp vải)
        dt = cv2.contourArea(tot[0].astype('float32'))
        bao = [x for x in cham if x[2] == 'them' and x[3] >= 0.6 and x[1] >= 0.35 * tot[1]
               and cv2.contourArea(x[0].astype('float32')) >= 1.15 * dt
               and cv2.intersectConvexConvex(x[0].astype('float32'), tot[0].astype('float32'))[0] >= 0.92 * dt]
        if bao:
            tot = max(bao, key=lambda x: x[1])
    if tot[2] == 'duong' and tot[3] < 0.55 and mau_tot[0] is not None:
        tot = (*mau_tot, 1.0)
    return (None, None) if tot[0] is None else ((tot[0] / k).astype('float32'), tot[2])


def _snap_to_segments(img, q, ti_le=0.025):
    """Bám 4 cạnh tứ giác q (toạ độ ảnh gốc) vào mép thẻ bằng đoạn thẳng LSD trên vùng quanh thẻ ở độ phân giải cao (SNAP_PX): mỗi
    cạnh lấy các đoạn cùng hướng (±4°) nằm trong dải ±max(ti_le × cạnh ngắn, 6 px), gom theo khoảng cách tới cạnh (cách nhau ≤ 1,5 px
    là một nhóm), lấy nhóm trong cùng trong số các nhóm phủ ≥ 60 % nhóm phủ dài nhất (mép bóng đổ nằm ngoài; dải rộng hơn 3 % thì
    lấy nhóm phủ dài nhất; phủ < 8 % cạnh thì giữ cạnh cũ), khớp đường bình phương tối thiểu theo độ dài đoạn; giao 4
    đường thành góc mới. Góc đi xa quá 2 dải hay diện tích đổi quá 15 % → None (giữ khung cũ: thà còn dải nền hơn cắt lẹm)."""
    cv2, np = _cv()
    q = np.asarray(q, 'float64')
    h, w = img.shape[:2]
    x0, y0 = np.floor(q.min(0)).astype(int)
    x1, y1 = np.ceil(q.max(0)).astype(int)
    le = int(0.06 * max(x1 - x0, y1 - y0))
    x0, y0, x1, y1 = max(0, x0 - le), max(0, y0 - le), min(w, x1 + le), min(h, y1 + le)
    if x1 - x0 < 16 or y1 - y0 < 16:
        return None
    cat = img[y0:y1, x0:x1]
    k = min(1.0, SNAP_PX / max(cat.shape[:2]))
    nho = cv2.resize(cat, (int(round(cat.shape[1] * k)), int(round(cat.shape[0] * k))), interpolation=cv2.INTER_AREA) if k < 1 else cat
    d = _doan_thang(cv2.cvtColor(nho, cv2.COLOR_BGR2GRAY), 4.0)
    if not len(d):
        return None
    d = d / k + np.array([x0, y0, x0, y0])
    Ls = np.hypot(d[:, 2] - d[:, 0], d[:, 3] - d[:, 1])
    tam = q.mean(0)
    dai_c = [float(np.linalg.norm(q[(i + 1) % 4] - q[i])) for i in range(4)]
    dai, gop = max(6 / k, ti_le * min(dai_c)), 1.5 / k
    duong = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        L = dai_c[i]
        u = (b - a) / L
        n = np.array([-u[1], u[0]])
        if ((a + b) / 2 - tam) @ n < 0:
            n = -n
        p1, p2 = d[:, :2] - a, d[:, 2:] - a
        s1, s2, t1, t2 = p1 @ n, p2 @ n, p1 @ u, p2 @ u
        cung = np.abs(((d[:, 2:] - d[:, :2]) / Ls[:, None]) @ n) <= np.sin(np.radians(4))
        chon = np.nonzero(cung & (np.abs(s1) <= dai) & (np.abs(s2) <= dai) & (np.maximum(t1, t2) > 0.03 * L)
                          & (np.minimum(t1, t2) < 0.97 * L))[0]
        if not len(chon):
            duong.append((a, u))                   # cạnh không có đoạn thẳng nào: giữ đường cũ
            continue
        sm = (s1 + s2) / 2
        chon = chon[np.argsort(sm[chon])]
        nhom = [[chon[0]]]
        for j in chon[1:]:
            if sm[j] - sm[nhom[-1][-1]] <= gop:
                nhom[-1].append(j)
            else:
                nhom.append([j])
        phu = [float((np.clip(np.maximum(t1[g], t2[g]), 0, L) - np.clip(np.minimum(t1[g], t2[g]), 0, L)).sum()) for g in nhom]
        if max(phu) < 0.08 * L:
            duong.append((a, u))
            continue
        # dải hẹp: mép bóng đổ chạy song song ngay ngoài mép thẻ, có khi phủ dài hơn — trong các nhóm phủ ≥ 60 % nhóm mạnh nhất lấy nhóm
        # trong cùng; dải rộng (khung còn xa mép) dễ gặp đường in bên trong thẻ — lấy nhóm phủ dài nhất
        g = nhom[min(j for j, x in enumerate(phu) if x >= 0.6 * max(phu)) if ti_le <= 0.03 else int(np.argmax(phu))]
        T, Sv, Wt = np.concatenate([t1[g], t2[g]]), np.concatenate([s1[g], s2[g]]), np.sqrt(np.concatenate([Ls[g], Ls[g]]))
        c0, c1 = np.linalg.lstsq(np.stack([np.ones_like(T), T], 1) * Wt[:, None], Sv * Wt, rcond=None)[0]
        huong = u + n * c1
        duong.append((a + n * c0, huong / np.linalg.norm(huong)))
    moi = []
    for i in range(4):
        p = _giao(duong[(i + 3) % 4], duong[i])
        if p is None or np.linalg.norm(p - q[i]) > 2 * dai:
            return None
        moi.append(p)
    moi = np.array(moi)
    dt = lambda g: 0.5 * abs(np.dot(g[:, 0], np.roll(g[:, 1], -1)) - np.dot(g[:, 1], np.roll(g[:, 0], -1)))
    return moi.astype('float32') if 0.85 * dt(q) <= dt(moi) <= 1.18 * dt(q) else None


def tim_the(img):
    """Ảnh chụp (BGR) → (4 góc thẻ float32 trên-trái, trên-phải, dưới-phải, dưới-trái; bam) hoặc (None, False). bam=True: các cạnh
    đã bám vào mép thẻ theo đoạn thẳng (khỏi lẹm vào). Thứ tự: khung theo màu (_card_corners) bám mép hai lượt (dải 6 % rồi 2,5 %) →
    thi cùng các khung đoạn thẳng (_line_frame; khung màu thô làm mốc) → khung đoạn thẳng thắng thì bám mép dải 2,5 % → bù cạnh hụt
    (_bu_ti_le) rồi bám lại dải 4 % (mép mờ của dải sáng đầu mặt sau thường vẫn có đoạn thẳng ngắn)."""
    _, np = _cv()
    g = _card_corners(img)
    gy = _xep_vong(g).astype('float32') if g is not None else None
    gy_bam = gy
    for ti in ((0.06, 0.025) if gy is not None else ()):
        q2 = _snap_to_segments(img, gy_bam, ti)
        if q2 is not None:
            gy_bam = q2
    da_bam = gy_bam is not gy
    q, nguon = _line_frame(img, gy, them=(gy_bam,) if da_bam else ())
    if (q is None or nguon == 'goi_y') and da_bam:  # khung màu thô thắng: dùng bản đã bám mép của chính nó
        q, nguon = gy_bam, 'them'
    if q is None:
        q, nguon = gy, 'goi_y'
    if q is None:
        return None, False
    bam = nguon == 'them'
    if nguon == 'duong':
        q2 = _snap_to_segments(img, q, 0.025)
        if q2 is not None:
            q, bam = q2, True
    bu = _bu_ti_le(img, q)
    if np.abs(bu - _xep_vong(q)).max() > 1:        # vừa kéo cạnh hụt theo tỉ lệ (ước lượng): bám lại vào mép mờ nếu có đoạn thẳng
        q2 = _snap_to_segments(img, bu, 0.04)
        return (q2, True) if q2 is not None else (bu, False)
    return bu, bam


_MRZ_LINE = (0.6, 0.015, 0.09)     # dòng MRZ: dài ≥ 60 % bề rộng thẻ, cao 1,5–9 % bề cao


def _mrz_line(xam):
    """Tâm (0–1 theo bề cao) các dòng chữ dài kiểu MRZ trên ảnh thẻ xám."""
    cv2, np = _cv()
    H, W = xam.shape
    bw = cv2.adaptiveThreshold(xam, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    bw = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (max(3, int(W * 0.03)), 3)))
    n, _, st, _ = cv2.connectedComponentsWithStats(bw)
    dai, thap, cao = _MRZ_LINE
    return [(st[i, 1] + st[i, 3] / 2) / H for i in range(1, n) if st[i, 2] >= dai * W and thap * H <= st[i, 3] <= cao * H]


def _qr_position(xam):
    """Tâm mã QR (x, y theo 0–1) trên ảnh thẻ xám — chỉ cần thấy, không cần giải mã (zxing-cpp return_errors; không có thì bộ dò QR
    của OpenCV) — hoặc None."""
    cv2, np = _cv()
    lon = cv2.resize(xam, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    H, W = lon.shape
    try:
        import zxingcpp
        for r in zxingcpp.read_barcodes(lon, formats=zxingcpp.BarcodeFormat.QRCode, return_errors=True):
            p = r.position
            return ((p.top_left.x + p.bottom_right.x) / 2 / W, (p.top_left.y + p.bottom_right.y) / 2 / H)
    except ImportError:
        pass
    except Exception:  # noqa: BLE001 — bản zxing cũ không có return_errors: thử OpenCV
        pass
    try:
        ok, pts = cv2.QRCodeDetector().detect(lon)
    except cv2.error:
        return None
    if ok and pts is not None:
        c = pts.reshape(-1, 2).mean(0)
        return (float(c[0] / W), float(c[1] / H))
    return None


def _upside_down(the):
    """Ảnh thẻ nằm ngang đang lộn ngược? (học direction_net của CamScanner, bằng dấu hiệu của chính CCCD): mặt sau có ba dòng MRZ ở
    phần dưới; mặt trước (thẻ gắn chip, thẻ căn cước) có mã QR ở góc phải trên. Không thấy dấu hiệu nào → False."""
    cv2, _ = _cv()
    xam = cv2.cvtColor(the, cv2.COLOR_BGR2GRAY)
    dong = _mrz_line(xam)
    duoi, tren = sum(y > 0.55 for y in dong), sum(y < 0.45 for y in dong)
    if duoi >= 2 and not tren:
        return False
    if tren >= 2 and not duoi:
        return True
    qr = _qr_position(xam)
    return bool(qr and qr[0] < 0.45 and qr[1] > 0.55)


def _xoay_dung(the):
    """Ảnh thẻ nằm ngang → xoay 180° nếu đang lộn ngược (_upside_down)."""
    cv2, _ = _cv()
    return cv2.rotate(the, cv2.ROTATE_180) if _upside_down(the) else the


def xoay_the(the):
    """Ảnh thẻ đã cắt (BGR) → số độ xoay theo chiều kim đồng hồ (0 / 90 / 180 / 270) cho thẻ nằm ngang, đúng chiều — như quet_the làm
    với CCCD của đơn: thẻ dọc thì quay ngang ngược chiều kim đồng hồ, rồi lộn ngược thì thêm 180° (_upside_down). Trang GT của hồ sơ tiếp
    nhận (trung_tam/tiep_nhan.nhan_trang, 19/11/2026) ghi số này vào tn_trang.xoay — ảnh gốc không đổi."""
    cv2, _ = _cv()
    k = max(THE_PX) / max(the.shape[:2])
    if k < 0.75:                                    # 21/11/2026: trang PDF CamScanner ~2500 px — dòng MRZ ở cỡ đó vỡ thành mảnh khi tách
        the = cv2.resize(the, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)   # nét (_mrz_line ô 31 px), thẻ dọc bị lật ngược
    do = 0
    if the.shape[0] > the.shape[1]:
        the, do = cv2.rotate(the, cv2.ROTATE_90_COUNTERCLOCKWISE), 270
    return (do + 180) % 360 if _upside_down(the) else do


# ---- làm rõ (Bá Nin Quét ImageEnhancer color2, port numpy)
def _luma(rgb):
    _, np = _cv()
    return np.minimum((54 * rgb[..., 0] + 183 * rgb[..., 1] + 19 * rgb[..., 2] + 128) // 256, 255)


def _percentile(hist, f):
    _, np = _cv()
    return int(np.searchsorted(np.cumsum(hist), hist.sum() * f, side='right'))


def _paper_background(luma):
    """Mức nền theo ô thô (cạnh dài / 32): điểm sáng thứ 90 % mỗi ô, chỉ được giảm 3 mức mỗi ô theo khoảng cách (khối in đậm, ảnh
    chân dung lấp từ nền quanh; bóng đổ thật giữ), làm mượt hai lượt."""
    cv2, np = _cv()
    H, W = luma.shape
    o = max(max(H, W) // 32, 4)
    R, C = max(H // o, 1), max(W // o, 1)
    g = np.zeros((R, C), 'int32')
    for r in range(R):
        for c in range(C):
            g[r, c] = int(np.percentile(luma[r * o:(H if r == R - 1 else (r + 1) * o), c * o:(W if c == C - 1 else (c + 1) * o)], 90))
    for r in range(R):
        for c in range(C):
            if c:
                g[r, c] = max(g[r, c], g[r, c - 1] - 3)
            if r:
                g[r, c] = max(g[r, c], g[r - 1, c] - 3)
    for r in range(R - 1, -1, -1):
        for c in range(C - 1, -1, -1):
            if c < C - 1:
                g[r, c] = max(g[r, c], g[r, c + 1] - 3)
            if r < R - 1:
                g[r, c] = max(g[r, c], g[r + 1, c] - 3)
    g = g.astype('float32')
    for _ in range(2):
        g = cv2.blur(g, (3, 3), borderType=cv2.BORDER_REPLICATE)
    return g


def _can_trang(bgr, manh=WHITE_BALANCE_STRENGTH):
    """Cân trắng nhẹ: màu trung bình của các điểm sáng ít sắc (10 % sáng nhất trong 40 % điểm ít sắc nhất) kéo về trung tính, mỗi kênh
    đổi tối đa −15 % … +20 %, áp `manh` phần — đèn vàng trong nhà làm thẻ ngả vàng."""
    _, np = _cv()
    f = bgr.astype('float32')
    sac = f.max(axis=2) - f.min(axis=2)
    trung = sac < np.percentile(sac, 40)
    if trung.sum() < 500:
        return bgr
    y = f.mean(axis=2)
    tb = f[trung & (y >= np.percentile(y[trung], 90))].mean(axis=0)
    he = 1 + (np.clip(tb.mean() / np.maximum(tb, 1), 0.85, 1.2) - 1) * manh
    return np.clip(f * he, 0, 255).astype('uint8')


def lam_ro_the(bgr):
    """Ảnh thẻ (BGR) → ảnh làm rõ kiểu bản quét: cân trắng nhẹ rồi công thức color2 của Bá Nin Quét — nâng sáng toàn ảnh (2 % sáng nhất
    lên 250, tối đa 1,45 ×, giữ tỉ lệ ba kênh), bù bóng theo vùng (tối đa 1,3 ×, chỉ làm sáng), đường cong tông lấy nền ở điểm 60 %
    (nét tối đậm lên, nền giữ), giữ màu mực đậm, làm nét nhẹ, độ bão hòa 1,1 ×. Không san phẳng nền: hoa văn in nhạt của thẻ giữ
    nguyên (Bá Nin Quét: san phẳng kiểu color3 làm thẻ loang lổ)."""
    cv2, np = _cv()
    rgb = _can_trang(bgr)[..., ::-1].astype('int32')
    luma = _luma(rgb)
    hist = np.bincount(luma.ravel(), minlength=256)
    sang = 255 - int(np.searchsorted(np.cumsum(hist[::-1]), luma.size // 50))
    if 110 <= sang < 242:
        k = min(250.0 / sang, 371 / 256)
        dinh = rgb.max(axis=2)
        rgb = np.floor(rgb * np.minimum(k, 255 / np.maximum(dinh, 1))[..., None]).astype('int32')
        luma = _luma(rgb)
    g = _paper_background(luma)
    ref = np.sort(g.ravel())[g.size * 3 // 4]
    loi = cv2.resize(np.clip((ref - g) / np.maximum(g, 1), 0, 77 / 256), (luma.shape[1], luma.shape[0]), interpolation=cv2.INTER_LINEAR)
    muc = np.minimum(np.floor(luma * (1 + loi)), 255).astype('int32')
    hist = np.bincount(muc.ravel(), minlength=256)
    toi, sang = _percentile(hist, 0.005), _percentile(hist, 0.995)
    v = np.arange(256, dtype='float64')
    if sang - toi < 40:
        bang, tran = v, 255
    else:
        low, high = min(toi, 96), max(sang, 176)
        giay = min(max(_percentile(hist, 0.6), low + 30), high)
        out_high = min(246, high + 6)
        rng = min(giay - min(low, 10), (giay - low) * 1.7)
        tren = giay + (np.minimum((v - giay) / (high - giay), 1) if high > giay else 1) * (max(out_high, giay) - giay)
        duoi = giay - rng + np.maximum((v - low) / max(giay - low, 1), 0) ** 1.35 * rng
        bang, tran = np.round(np.where(v >= giay, tren, duoi)), max(out_high, giay)
    gia_tri = bang[muc]
    sac = np.abs(rgb - luma[..., None]).max(axis=2)
    giu = muc * 7 // 8
    gia_tri = np.where((sac > 20) & (giu > gia_tri), gia_tri + (giu - gia_tri) * np.minimum(sac - 20, 50) / 50, gia_tri)
    mo = cv2.blur(gia_tri.astype('float32'), (3, 3), borderType=cv2.BORDER_REPLICATE)
    lech = gia_tri - mo
    net = np.minimum(np.maximum(gia_tri + np.floor(lech * 115 / 256), 0), np.maximum(gia_tri, tran))
    dich = np.where(np.abs(lech) >= 3, net, gia_tri)
    c = (rgb - luma[..., None]) * ((1 + loi) * 1.10)[..., None]
    dinh, day = c.max(axis=2), c.min(axis=2)
    s = np.ones_like(dich)
    s = np.where((dich + dinh > 255) & (dinh > 0), np.minimum(s, (255 - dich) / np.maximum(dinh, 1e-6)), s)
    s = np.where((dich + day < 0) & (day < 0), np.minimum(s, dich / np.maximum(-day, 1e-6)), s)
    return np.clip(dich[..., None] + c * s[..., None], 0, 255).astype('uint8')[..., ::-1].copy()


def _bo_goc(the):
    """Tô trắng phần ngoài bốn góc bo (bán kính 3,18 mm theo ISO/IEC 7810) — như thẻ đặt trên mặt kính máy quét, không còn tam giác
    nền ở góc (cardCut). Vẽ ở 4 × rồi thu nhỏ cho mép cong mịn."""
    cv2, np = _cv()
    H, W = the.shape[:2]
    r = int(round(CORNER_RADIUS_RATIO * max(W, H) * 4))
    m = np.zeros((H * 4, W * 4), 'uint8')
    cv2.rectangle(m, (r, 0), (W * 4 - 1 - r, H * 4 - 1), 255, -1)
    cv2.rectangle(m, (0, r), (W * 4 - 1, H * 4 - 1 - r), 255, -1)
    for c in ((r, r), (W * 4 - 1 - r, r), (W * 4 - 1 - r, H * 4 - 1 - r), (r, H * 4 - 1 - r)):
        cv2.circle(m, c, r, 255, -1)
    a = cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA).astype('float32')[..., None] / 255
    return (the * a + 255 * (1 - a)).astype('uint8')


SHARPNESS_THRESHOLD = 25                 # độ nét (phân vị 90 phương sai Laplacian theo ô) dưới mức này: ảnh mờ — đo trên ảnh thật 11/11/2026: rõ 140–1300,
                                # mờ σ 3–4 px ảnh gốc 15–40
GLARE_THRESHOLD = 0.012             # phần mặt thẻ cháy sáng thành mảng (cả ba kênh ≥ 252 ở ≥ 90 % ô 15 × 15 quanh điểm — lề trắng của thẻ
                                # chỉ ~240, ô trắng mã QR xen ô đen) quá mức này: lóa đèn che chữ
SMALL_CARD_PX = 800                # cạnh dài thẻ trên ảnh chụp dưới mức này: ít điểm ảnh, chữ và mã QR khó đọc
DARK_THRESHOLD = 70                 # độ sáng trung bình mặt thẻ dưới mức này: ảnh tối


def danh_gia(img, q, the):
    """Hướng dẫn chụp lại như Scanbot / Adobe Scan (học từ khảo sát app quét, 11/11/2026) → danh sách lời ngắn (rỗng: đạt). img: ảnh
    chụp, q: 4 góc thẻ trên ảnh, the: thẻ đã nắn (BGR, chưa làm rõ)."""
    cv2, np = _cv()
    h, w = img.shape[:2]
    q = np.asarray(q, 'float64')
    xam = cv2.cvtColor(the, cv2.COLOR_BGR2GRAY)
    H, W = xam.shape
    lap = cv2.Laplacian(xam, cv2.CV_32F)
    o = [lap[r * H // 6:(r + 1) * H // 6, c * W // 8:(c + 1) * W // 8].var() for r in range(1, 5) for c in range(1, 7)]
    ra = []
    if float(np.percentile(o, 90)) < SHARPNESS_THRESHOLD:
        ra.append('ảnh mờ')
    chay = cv2.blur((the.min(axis=2) >= 252).astype('float32'), (15, 15)) >= 0.9
    if float(chay.mean()) > GLARE_THRESHOLD:
        ra.append('lóa đèn trên thẻ')
    if max(np.linalg.norm(q[(i + 1) % 4] - q[i]) for i in range(4)) < SMALL_CARD_PX:
        ra.append('thẻ nhỏ quá, đưa máy lại gần')
    # góc nhọn ảo (giao hai cạnh) nằm ngoài góc bo ~0,41 bán kính: ra ngoài ảnh quá 0,45 bán kính thì thân thẻ đã bị cắt
    le = 0.45 * CORNER_RADIUS_RATIO * max(np.linalg.norm(q[(i + 1) % 4] - q[i]) for i in range(4))
    if (q < -le).any() or (q[:, 0] > w - 1 + le).any() or (q[:, 1] > h - 1 + le).any():
        ra.append('thẻ chạm mép ảnh, chụp lùi ra')
    if float(xam.mean()) < DARK_THRESHOLD:
        ra.append('ảnh tối')
    return ra


def quet_the(jpeg, lam_ro=True):
    """bytes JPEG ảnh chụp → {'anh': bytes JPEG thẻ 1012 × 638 như bản quét (hoặc ảnh gốc khi không thấy thẻ), 'cat': bool,
    'canh_bao': [lời ngắn — danh_gia]}: tìm khung và bám mép (tim_the), nắn phẳng (nội suy bậc ba), lẹm EDGE_TRIM_PX khi chưa bám được mép,
    xoay ngang, xoay 180° nếu lộn ngược (_xoay_dung), đánh giá chất lượng, làm rõ (lam_ro_the; lam_ro=False giữ màu chụp), tô trắng
    ngoài bốn góc bo (_bo_goc)."""
    cv2, np = _cv()
    khong = {'anh': jpeg, 'cat': False, 'canh_bao': []}
    img = _giai(jpeg) if cv2 is not None else None
    if img is None:
        return khong
    q, bam = tim_the(img)
    if q is None:
        return khong
    tl, tr, br, bl = q
    rong = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
    cao = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
    W, H = THE_PX if rong >= cao else THE_PX[::-1]
    M = cv2.getPerspectiveTransform(np.array([tl, tr, br, bl], dtype='float32'),
                                    np.array([[0, 0], [W, 0], [W, H], [0, H]], dtype='float32'))
    ra = cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    if not bam:                                   # khung theo màu (viền làm dày) rộng hơn thẻ vài px: lẹm vào, giữ đúng cỡ
        k = EDGE_TRIM_PX
        ra = cv2.resize(ra[k:H - k, k:W - k], (W, H), interpolation=cv2.INTER_AREA)
    if H > W:                                     # thẻ nằm dọc trong ảnh → xoay ngang (lộn ngược thì _xoay_dung sửa)
        ra = cv2.rotate(ra, cv2.ROTATE_90_COUNTERCLOCKWISE)
    ra = _xoay_dung(ra)
    canh_bao = danh_gia(img, q, ra)
    if lam_ro:
        ra = lam_ro_the(ra)
    ok, buf = cv2.imencode('.jpg', _bo_goc(ra), [cv2.IMWRITE_JPEG_QUALITY, 92])
    return {'anh': buf.tobytes(), 'cat': True, 'canh_bao': canh_bao} if ok else khong


def la_the_cat_san(jpeg):
    """Ảnh đúng cỡ thẻ ra THE_PX (ngang) — trình duyệt đã cắt sẵn (cat_anh/cat_trang.ts, 02/12/2026)."""
    from PIL import Image
    try:
        return Image.open(io.BytesIO(jpeg)).size == THE_PX
    except (OSError, ValueError):
        return False


def the_cat_san(jpeg, lam_ro=True):
    """Thẻ trình duyệt đã cắt (la_the_cat_san) → như quet_the nhưng không tìm khung lại: xoay 180° nếu lộn ngược, đánh giá (cả khung ảnh
    là thẻ — không có lời "thẻ nhỏ" / "chạm mép"), làm rõ, tô trắng ngoài góc bo."""
    cv2, np = _cv()
    img = _giai(jpeg) if cv2 is not None else None
    if img is None:
        return {'anh': jpeg, 'cat': True, 'canh_bao': []}
    h, w = img.shape[:2]
    ra = _xoay_dung(img)
    canh_bao = danh_gia(img, [[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], ra)
    if lam_ro:
        ra = lam_ro_the(ra)
    ok, buf = cv2.imencode('.jpg', _bo_goc(ra), [cv2.IMWRITE_JPEG_QUALITY, 92])
    return {'anh': buf.tobytes() if ok else jpeg, 'cat': True, 'canh_bao': canh_bao}


def cat_the(jpeg, lam_ro=True):
    """bytes JPEG ảnh chụp → (bytes JPEG thẻ 1012 × 638 như bản quét, True) hoặc (ảnh gốc, False) khi không tìm được thẻ (quet_the)."""
    kq = quet_the(jpeg, lam_ro)
    return kq['anh'], kq['cat']


# ---------------------------------------------------------------- đọc họ tên + số
def tach_qr(chuoi):
    """Chuỗi mã QR của CCCD → {'so', 'ho_ten', 'ngay_sinh', 'gioi_tinh', 'dia_chi', 'nguon': 'qr'} hoặc None (không phải QR CCCD)."""
    p = [x.strip() for x in str(chuoi or '').split('|')]
    if len(p) < 3 or not re.fullmatch(r'\d{12}', p[0]) or not p[2]:
        return None
    ns = p[3] if len(p) > 3 else ''
    if re.fullmatch(r'\d{8}', ns):
        ns = f'{ns[:2]}/{ns[2:4]}/{ns[4:]}'
    return {'so': p[0], 'ho_ten': ' '.join(p[2].split()), 'ngay_sinh': ns, 'gioi_tinh': p[4] if len(p) > 4 else '',
            'dia_chi': p[5] if len(p) > 5 else '', 'nguon': 'qr'}


def _decode_qr(bien, may):
    """Một ảnh (mảng numpy) → các chuỗi QR giải được: zxing-cpp nếu có (đọc được mã QR dày của CCCD chụp bằng điện thoại — OpenCV thường
    không), rồi bộ đọc QR của OpenCV."""
    ra = []
    try:
        import zxingcpp
        ra += [r.text for r in zxingcpp.read_barcodes(bien, formats=zxingcpp.BarcodeFormat.QRCode)]
    except ImportError:
        pass
    except Exception:  # noqa: BLE001 — ảnh lạ: thử bộ đọc khác
        pass
    cv2, _ = _cv()
    for m in may:
        try:
            ra.append(m.detectAndDecode(bien)[0])
        except cv2.error:
            pass
    return ra


def _qr_variants(img):
    """Các biến thể thử giải mã, rẻ trước: xám; vùng góc phải trên (chỗ in mã QR của thẻ gắn chip) phóng 2×, 3×; cả ảnh phóng 2× khi
    nhỏ; nhị phân hóa thích nghi. Mã QR của CCCD dày (~57 ô): ảnh chụp mỗi ô chỉ 3–5 px thì phải phóng mới đọc được."""
    cv2, _ = _cv()
    xam = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = xam.shape
    yield xam
    goc = xam[: int(h * 0.55), int(w * 0.55):]
    for fx in (2, 3):
        yield cv2.resize(goc, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
    if max(h, w) <= 2000:
        yield cv2.resize(xam, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    yield cv2.adaptiveThreshold(xam, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 5)


def doc_qr(*anh):
    """Thử giải mã QR trên từng ảnh (bytes JPEG) qua các biến thể (_qr_variants) → dict tach_qr hoặc None."""
    cv2, np = _cv()
    if cv2 is None:
        return None
    may = [cv2.QRCodeDetectorAruco()] if hasattr(cv2, 'QRCodeDetectorAruco') else []
    may.append(cv2.QRCodeDetector())
    for jpeg in anh:
        img = _giai(jpeg) if jpeg else None
        if img is None:
            continue
        for bien in _qr_variants(img):
            for chuoi in _decode_qr(bien, may):
                kq = tach_qr(chuoi)
                if kq:
                    return kq
    return None


def _is_name(s):
    """Dòng chữ trông như họ tên in trên thẻ: chỉ chữ cái + khoảng trắng, ≥ 2 từ, phần lớn chữ hoa."""
    s = ' '.join(str(s).split())
    chu = [c for c in s if c.isalpha()]
    return (len(s.split()) >= 2 and all(c.isalpha() or c == ' ' for c in s) and len(chu) >= 4
            and sum(c.isupper() for c in chu) >= 0.8 * len(chu))


_BETWEEN_DIGITS_RE = re.compile(r'(?<=\d)[\s.,\-]+(?=\d)')        # "001.234 567-890": số CCCD bị OCR tách bằng dấu cách / chấm / gạch
_DATE_RE = re.compile(r'\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4}')
MRZ_ID_RE = re.compile(r'IDVNM\d{10}(\d{12})')                # dòng 1 MRZ mặt sau: IDVNM + số thẻ 9 + số kiểm + số CCCD 12 chữ số
MRZ_DATE_RE = re.compile(r'(\d{6})\d[MF<X]\d{7}VNM')           # dòng 2 MRZ: ngày sinh YYMMDD + số kiểm + giới tính + hết hạn + số kiểm
BIRTH_DATE_LABEL_RE = re.compile(r'ngay\s*sinh|date\s*of\s*birth')
_MRZ_DIGIT_FIXES = str.maketrans({'O': '0', 'Q': '0', 'D': '0', 'I': '1', 'L': '1', 'B': '8', 'S': '5', 'Z': '2'})


def _number_in(d):
    """Số CCCD 12 chữ số (bắt đầu bằng 0) trong một dòng chữ OCR, kể cả khi bị tách bằng dấu cách / chấm / gạch; dòng MRZ (có '<')
    bỏ qua — số trong MRZ đọc riêng (tach_mrz)."""
    d = str(d)
    if '<' in d:
        return ''
    m = ID_NUMBER_RE.search(_BETWEEN_DIGITS_RE.sub('', d))
    return m.group(1) if m else ''


def _fix_surname(ten):
    """"NGUYEN / NGUYÊN …" ở vị trí họ → "NGUYỄN" (dấu ngã trên Ê hay bị OCR làm mất — học từ CamScan_v2); tên khác giữ nguyên."""
    from ocr.extract import fold
    tu = ten.split()
    if tu and fold(tu[0]).upper() == 'NGUYEN' and tu[0] != 'NGUYỄN' and tu[0].isupper():
        tu[0] = 'NGUYỄN'
    return ' '.join(tu)


def _compact_name(s):
    from ocr.extract import fold
    return re.sub(r'[^A-Z]', '', fold(str(s)).upper())


def _mrz_birth_date(yymmdd):
    """'900101' (YYMMDD của MRZ) → '01/01/1990'; năm hai chữ số lớn hơn năm nay thì thuộc thế kỷ trước. Ngày / tháng vô lý → ''."""
    from datetime import date, datetime, timedelta, timezone
    yy, mm, dd = int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6])
    nam = 2000 + yy if 2000 + yy <= datetime.now(timezone(timedelta(hours=7))).year else 1900 + yy
    try:
        date(nam, mm, dd)
    except ValueError:
        return ''
    return f'{dd:02d}/{mm:02d}/{nam}'


def tach_mrz(dong):
    """Các dòng chữ OCR của mặt sau → {'so', 'ten', 'ngay_sinh'} từ vùng MRZ ('ten' không dấu, liền — chỉ để so với dòng họ tên mặt
    trước; 'ngay_sinh' dd/mm/yyyy) hoặc None. Dòng 1: IDVNM…<số CCCD 12 chữ số>; dòng 2: YYMMDD ngày sinh + số kiểm + giới tính +
    YYMMDD hết hạn + VNM; dòng 3: HO<<CHU<DEM<TEN<<<… (chữ cái + '<', có '<<', không chữ số)."""
    so, ten, ngay = '', '', ''
    for d in dong:
        t = re.sub(r'\s+', '', str(d)).upper().replace('«', '<<').replace('‹', '<')
        if not so and 'IDVNM' in t:
            m = MRZ_ID_RE.search(t[:5] + t[5:].translate(_MRZ_DIGIT_FIXES))
            if m and m.group(1).startswith('0'):
                so = m.group(1)
        elif not ten and '<<' in t and not re.search(r'\d', t) and re.fullmatch(r'[A-Z<]{10,}', t):
            ten = t.replace('<', '')
        elif not ngay and 'IDVNM' not in t:
            m = MRZ_DATE_RE.match(t[:15].translate(_MRZ_DIGIT_FIXES) + t[15:])
            if m:
                ngay = _mrz_birth_date(m.group(1))
    return {'so': so, 'ten': ten, 'ngay_sinh': ngay} if so or ten or ngay else None


def _birth_date_in_text(dong):
    """Ngày sinh dd/mm/yyyy trên các dòng chữ mặt trước: ngày cùng dòng hay ngay dòng sau nhãn "Ngày sinh / Date of birth" (20/11/2026,
    người dùng: đơn có cột năm sinh — quét thẻ không đọc được mã QR thì ô Năm sinh trống) → '' khi không thấy."""
    from ocr.extract import fold
    for i, d in enumerate(dong):
        if BIRTH_DATE_LABEL_RE.search(fold(d)):
            for u in dong[i:i + 2]:
                m = _DATE_RE.search(u)
                if m:
                    ng, th, nam = (int(x) for x in re.split(r'\s*/\s*', m.group(0)))
                    return f'{ng:02d}/{th:02d}/{nam}' if 1 <= ng <= 31 and 1 <= th <= 12 and 1900 <= nam <= 2100 else ''
    return ''


def tach_chu(dong, ten_mrz=''):
    """Các dòng chữ OCR của mặt trước → {'so', 'ho_ten', 'ngay_sinh', 'nguon': 'ocr'} (thiếu thì chuỗi rỗng) hoặc None khi không thấy
    số lẫn họ tên.
    Họ tên: dòng có chữ giống hệt tên MRZ mặt sau (ten_mrz, không dấu) trước, rồi dòng sau nhãn "Họ và tên / Full name", rồi dòng
    giống họ tên nằm giữa dòng số và dòng ngày sinh đầu tiên (nhãn bị OCR đọc hỏng) — học từ CamScan_v2."""
    from ocr.extract import fold
    dong = [str(d) for d in dong]
    so, i_so = '', -1
    for i, d in enumerate(dong):
        so = _number_in(d)
        if so:
            i_so = i
            break
    ten = ''
    if ten_mrz:
        for d in dong:
            u = d.split(':', 1)[1] if ':' in d else d
            if _is_name(u) and _compact_name(u) == ten_mrz:
                ten = ' '.join(u.split())
                break
    if not ten:
        for i, d in enumerate(dong):
            if NAME_LABEL_RE.search(fold(d)):
                sau = d.split(':', 1)[1] if ':' in d else ''
                for u in [sau, *dong[i + 1:i + 3]]:
                    if _is_name(u):
                        ten = ' '.join(u.split())
                        break
                break
    if not ten and i_so >= 0:
        for d in dong[i_so + 1:]:
            if _DATE_RE.search(d):
                break
            if _is_name(d) and not re.search(r'CĂN CƯỚC|CÔNG DÂN|VIỆT NAM|CỘNG HÒA|IDENTITY', d.upper()):
                ten = ' '.join(d.split())
                break
    ten = _fix_surname(ten) if ten else ''
    return {'so': so, 'ho_ten': ten, 'ngay_sinh': _birth_date_in_text(dong), 'nguon': 'ocr'} if so or ten else None


def _ocr_lines(jpeg):
    """RapidOCR các dòng chữ của một mặt thẻ → [chuỗi] hoặc None (thiếu RapidOCR / ảnh rỗng / OCR hỏng)."""
    from ocr import toa_do
    if not jpeg or not toa_do.has_rapidocr():
        return None
    try:
        return [d[0] for d in toa_do.row_frames(jpeg)]
    except Exception:  # noqa: BLE001 — đọc chữ chỉ để gợi ý, hỏng thì người nhập gõ tay
        return None


def doc_chu(jpeg, ten_mrz=''):
    """RapidOCR chữ in của mặt trước → tach_chu hoặc None (thiếu RapidOCR / không thấy gì)."""
    dong = _ocr_lines(jpeg)
    return tach_chu(dong, ten_mrz) if dong else None


def doc_mrz(jpeg):
    """RapidOCR vùng MRZ của mặt sau → tach_mrz hoặc None."""
    dong = _ocr_lines(jpeg)
    return tach_mrz(dong) if dong else None


def doc_cccd(truoc=None, sau=None, anh_goc=()):
    """Họ tên + số CCCD + ngày sinh từ ảnh hai mặt (bytes JPEG, mặt nào chưa có thì None): QR trước (anh_goc — ảnh chụp gốc độ phân giải
    cao của mặt vừa gửi — rồi hai mặt đã cắt — chính xác tuyệt đối, nguon 'qr'); không có QR thì chữ in: MRZ mặt sau (số CCCD, ngày
    sinh + tên không dấu để chọn đúng dòng họ tên) và chữ in mặt trước, nguon 'ocr' — số, ngày sinh lấy ở mặt trước, mặt trước không
    có thì lấy ở MRZ."""
    qr = doc_qr(*(a for a in (*anh_goc, truoc, sau) if a))
    if qr:
        return qr
    mrz = doc_mrz(sau) if sau else None
    chu = doc_chu(truoc, (mrz or {}).get('ten', '')) if truoc else None
    so = (chu or {}).get('so') or (mrz or {}).get('so', '')
    ten = (chu or {}).get('ho_ten', '')
    ngay = (chu or {}).get('ngay_sinh') or (mrz or {}).get('ngay_sinh', '')
    return {'so': so, 'ho_ten': ten, 'ngay_sinh': ngay, 'nguon': 'ocr'} if so or ten or ngay else None


# ---------------------------------------------------------------- chữ ký
class ChuaKy(ValueError):
    """Ảnh chữ ký không có nét nào."""


def chuan_chu_ky(du_lieu, rong_toi_da=1200):
    """bytes PNG (canvas trên điện thoại, nền trong suốt hoặc trắng) → bytes PNG RGBA nét đen, cắt sát nét (+ lề 8 px)."""
    from PIL import Image, UnidentifiedImageError
    from may_chu import anh as ANH
    try:
        im = ANH.mo_anh(du_lieu)                 # ảnh khai quá nhiều điểm: từ chối trước khi giải mã (12/11/2026)
        im.load()
    except ANH.AnhQuaLon:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ValueError('Ảnh chữ ký hỏng — ký lại rồi gửi') from None
    im = im.convert('RGBA')
    alpha = im.getchannel('A')
    if alpha.getextrema()[0] == 255:              # ảnh không có nền trong suốt: nét = điểm tối
        alpha = im.convert('L').point(lambda v: 255 if v < 160 else 0)
    hop = alpha.getbbox()
    if not hop:
        raise ChuaKy('Chưa có nét ký — ký vào khung rồi gửi lại')
    den = Image.new('RGBA', im.size, (0, 0, 0, 255))
    den.putalpha(alpha)
    x0, y0, x1, y1 = hop
    den = den.crop((max(0, x0 - 8), max(0, y0 - 8), min(im.width, x1 + 8), min(im.height, y1 + 8)))
    if den.width > rong_toi_da:
        den.thumbnail((rong_toi_da, rong_toi_da))
    ra = io.BytesIO()
    den.save(ra, 'PNG', optimize=True)
    return ra.getvalue()
