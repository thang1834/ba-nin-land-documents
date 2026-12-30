"""Ảnh CCCD và chữ ký chụp / ký trên điện thoại cho trang Nhập đơn đăng ký (10/11/2026, người dùng: "bước đầu của nhập đơn đăng ký sẽ
phải chụp CCCD 2 mặt sau đó đến fill đơn sẽ tự lấy tên và số cccd trên ảnh như scan … lúc in thì in cả đơn, cả 2 mặt cccd").

  - scan_card(jpeg) → {anh, cat, canh_bao} / cut_card(jpeg) → (anh, cat): tìm tấm thẻ trên ảnh chụp như ứng dụng quét (học CamScanner / Bá Nin Quét, 11/11/2026 — find_card): khung theo màu
    (cạnh Canny, vùng khác màu nền ở nhiều ngưỡng, GrabCut) làm mốc; khung dựng từ đoạn thẳng LSD chấm theo phần cạnh có đoạn thẳng
    phủ, tỉ lệ thật 85,6 : 54 sau khi khử phối cảnh, mép thẻ → nền xác nhận theo màu; bám từng cạnh vào đoạn thẳng ở độ phân giải cao
    (sai số góc ~0,1 mm); khung lệch tỉ lệ thì kéo cạnh lọt trong thẻ ra cho đủ (_fill_ti_margin). Rồi nắn phẳng về đúng cỡ thẻ ở 300 dpi —
    in ra đúng cỡ thật như bản photo —, xoay đúng chiều (MRZ ở đáy mặt sau, QR ở góc phải trên mặt trước), làm rõ (color2 của
    Bá Nin Quét + cân trắng nhẹ), tô trắng ngoài bốn góc bo; evaluate → lời hướng dẫn chụp lại (mờ, lóa đèn, thẻ nhỏ, chạm mép ảnh,
    tối). Không tìm được (thẻ sát mép ảnh, nền cùng màu thẻ) → giữ nguyên ảnh, báo cat=False.
  - read_cccd(truoc, sau): họ tên + số CCCD. Mã QR trên thẻ gắn chip / thẻ căn cước trước (chuỗi "số|CMND cũ|họ tên|ngày sinh|giới tính|
    nơi thường trú|ngày cấp…" — chính xác tuyệt đối); không đọc được QR (thẻ cũ, ảnh mờ, lóa) thì RapidOCR chữ in của mặt trước, kèm
    vùng MRZ mặt sau (số CCCD, tên không dấu để chọn đúng dòng họ tên — 14/11/2026, học từ CamScan_v2); số bị OCR tách được ghép lại,
    họ "NGUYEN / NGUYÊN" thành "NGUYỄN".
  - normalize_signature(png): ảnh chữ ký vẽ trên màn hình → PNG nền trong suốt, nét đen, cắt sát nét.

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


def _explain(jpeg):
    cv2, np = _cv()
    if cv2 is None:
        return None
    return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)


RATIO_CARD = 85.6 / 54
CONFIDENT_SCORE = 0.75                # ứng viên nhanh (cạnh / khác màu nền) đạt mức này thì khỏi chạy GrabCut (~1–1,5 s)
BACKGROUND_THRESHOLDS = (10, 15, 20, 28, 38, 50)    # các ngưỡng khác màu nền (đơn vị Lab) quét thử
MIN_SCORE = 0.3            # dưới mức này coi như không thấy thẻ: giữ nguyên ảnh
RATIO_FIX_RANGE = (0.045, 0.20)         # tỉ lệ thật lệch 85,6 : 54 trong khoảng này thì bù cạnh hụt (_fill_ti_margin); dưới 4,5 % là sai số ước
                                # lượng tỉ lệ thật (±2–3 %, ảnh thật 11/11/2026: 2,5 % kéo nhầm cạnh ra vải); trên 20 %: không tin


def _quad(c):
    """Đường viền → (4 góc float32, minAreaRect): tứ giác lồi của approxPolyDP (thẻ chụp nghiêng phối cảnh) hoặc hình chữ nhật nhỏ nhất
    bao quanh (góc thẻ bo tròn, viền lượn)."""
    cv2, np = _cv()
    hcn = cv2.minAreaRect(c)
    perimeter = cv2.arcLength(c, True)
    for e in (0.01, 0.02, 0.03, 0.04, 0.05):
        g = cv2.approxPolyDP(c, e * perimeter, True)
        if len(g) == 4 and cv2.isContourConvex(g):
            return g.reshape(-1, 2).astype('float32'), hcn
    return cv2.boxPoints(hcn).astype('float32'), hcn


def _contour_score(c, area):
    """Điểm 0–1 của một đường viền là tấm thẻ: độ vuông (diện tích / hình chữ nhật bao) × độ gần tỉ lệ 85,6 : 54 × đủ lớn → (điểm, 4 góc)."""
    cv2, np = _cv()
    a = cv2.contourArea(c)
    if a < 0.04 * area or a > 0.97 * area:
        return 0.0, None
    root, hcn = _quad(c)
    cw, ch = hcn[1]
    if not cw or not ch:
        return 0.0, None
    ratio = max(cw, ch) / min(cw, ch)
    return float(a / (cw * ch) * np.exp(-abs(np.log(ratio / RATIO_CARD)) * 4) * min(1.0, a / (0.15 * area))), root


def _best_contour(face_na, area):
    cv2, _ = _cv()
    staff, _ = cv2.findContours(face_na, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return max((_contour_score(c, area) for c in staff), key=lambda x: x[0], default=(0.0, None))


def _face_na_side(small):
    """Cạnh Canny làm dày — tốt khi thẻ nằm trên nền tối, trơn."""
    cv2, np = _cv()
    xam = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    return cv2.dilate(cv2.Canny(xam, 30, 100), np.ones((3, 3), np.uint8), iterations=2)


def _kc_background(small):
    """Khoảng cách màu (Lab) của từng điểm tới màu nền = trung vị dải mép ảnh. Làm mờ mạnh (σ 4 px trên ảnh 900 px) cho vân vải, đường
    may tan vào màu nền."""
    cv2, np = _cv()
    lab = cv2.cvtColor(cv2.GaussianBlur(small, (0, 0), 4), cv2.COLOR_BGR2LAB).astype('float32')
    b = 12
    staff = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3), lab[:, :b].reshape(-1, 3), lab[:, -b:].reshape(-1, 3)])
    return np.linalg.norm(lab - np.median(staff, axis=0), axis=2)


def _face_na_threshold(kc, threshold):
    """Điểm khác màu nền quá `nguong` (đơn vị Lab), vá lỗ / bỏ hạt."""
    cv2, np = _cv()
    m = (kc > threshold).astype('uint8') * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))


def _otsu_mask(small):
    """Khác màu nền, ngưỡng Otsu (không thấp hơn 1,2 × phân vị 90 độ lệch của dải mép), làm mờ nhẹ — trên ảnh CCCD thật trên vải sáng
    cho mặt nạ gợi ý GrabCut tốt nhất (giữ được dải sáng đầu mặt sau thẻ mà ngưỡng cố định coi là nền)."""
    cv2, np = _cv()
    lab = cv2.cvtColor(cv2.GaussianBlur(small, (7, 7), 0), cv2.COLOR_BGR2LAB).astype('float32')
    b = 12
    staff = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3), lab[:, :b].reshape(-1, 3), lab[:, -b:].reshape(-1, 3)])
    background = np.median(staff, axis=0)
    kc = np.linalg.norm(lab - background, axis=2)
    large = max(float(kc.max()), 1.0)
    kc8 = np.clip(kc / large * 255, 0, 255).astype('uint8')
    otsu, _ = cv2.threshold(kc8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    threshold = max(otsu, float(np.percentile(np.linalg.norm(staff - background, axis=1), 90)) / large * 255 * 1.2)
    m = (kc8 > threshold).astype('uint8') * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))


GRABCUT_PX = 750                # GrabCut chạy trên ảnh thu về cạnh dài này (900 px: ~1,1 s mỗi lượt): khung theo màu chỉ làm mốc, mép bám
                                # lại sau. Bộ đo ảnh tổng hợp 11/11/2026: 600 px nhanh gấp đôi nhưng hụt vài ca, 750 px ngang 900 px


def _grabcut_mask(small, suggestion):
    """GrabCut (mô hình màu tiền cảnh / nền): mép ảnh chắc là nền, vùng khác màu nền (goi_y) có lẽ là thẻ, lõi của nó chắc là thẻ.
    Chạy trên ảnh thu về GRABCUT_PX rồi phóng mặt nạ về cỡ `nho`."""
    cv2, np = _cv()
    H0, W0 = small.shape[:2]
    k = min(1.0, GRABCUT_PX / max(H0, W0))
    if k < 1:
        has = (int(round(W0 * k)), int(round(H0 * k)))
        small, suggestion = cv2.resize(small, has, interpolation=cv2.INTER_AREA), cv2.resize(suggestion, has, interpolation=cv2.INTER_NEAREST)
    m = np.full(small.shape[:2], cv2.GC_PR_BGD, np.uint8)
    b = max(4, int(round(8 * k)))
    m[:b], m[-b:], m[:, :b], m[:, -b:] = cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD
    m[suggestion > 0] = cv2.GC_PR_FGD
    batch = max(9, int(round(25 * k)) | 1)
    m[cv2.erode(suggestion, np.ones((batch, batch), np.uint8)) > 0] = cv2.GC_FGD
    if not (m == cv2.GC_FGD).any() and not (m == cv2.GC_PR_FGD).any():
        return np.zeros((H0, W0), np.uint8)
    cv2.setRNGSeed(20261111)                       # GrabCut khởi tạo k-means ngẫu nhiên: cố định để cùng ảnh luôn ra cùng khung
    try:
        cv2.grabCut(small, m, None, np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64), 4, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return np.zeros((H0, W0), np.uint8)
    out = np.where((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD), 255, 0).astype('uint8')
    if k < 1:
        out = cv2.resize(out, (W0, H0), interpolation=cv2.INTER_NEAREST)
    return cv2.morphologyEx(out, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))


def _card_corners(img):
    """Bốn góc thẻ (float32, toạ độ ảnh gốc) hoặc None. Như máy quét tài liệu, trên ảnh thu về 900 px: cạnh Canny (thẻ trên nền tối,
    trơn) + vùng khác màu nền theo ngưỡng Otsu (_otsu_mask) và ở nhiều ngưỡng BACKGROUND_THRESHOLDS (thẻ trên vải / giấy sáng có hoa văn —
    người dùng thử thẻ thật 10/11/2026, cách cũ chỉ dò cạnh không thấy viền; một ngưỡng cố định không hợp mọi ảnh: mép ảnh thật có bóng
    đổ, vật khác lọt vào); chưa chắc (< CONFIDENT_SCORE) thì GrabCut gợi ý bằng mặt nạ Otsu và mặt nạ tốt nhất của lượt quét ngưỡng; lấy
    ứng viên điểm cao nhất (_contour_score)."""
    cv2, np = _cv()
    h, w = img.shape[:2]
    k = min(1.0, 900 / max(h, w))
    small = cv2.resize(img, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else img
    area = small.shape[0] * small.shape[1]
    otsu = _otsu_mask(small)
    response_staff = [_best_contour(_face_na_side(small), area), _best_contour(otsu, area)]
    kc = _kc_background(small)
    suggestion, point_suggestion = None, -1.0
    for threshold in BACKGROUND_THRESHOLDS:
        m = _face_na_threshold(kc, threshold)
        uv = _best_contour(m, area)
        response_staff.append(uv)
        if uv[0] > point_suggestion:
            suggestion, point_suggestion = m, uv[0]
    if max(d for d, _ in response_staff) < CONFIDENT_SCORE:
        for m in (otsu, suggestion):
            if m is not None and m.any():
                response_staff.append(_best_contour(_grabcut_mask(small, m), area))
    point, root = max(response_staff, key=lambda x: x[0])
    return root / k if root is not None and point >= MIN_SCORE else None


def _detail_inside(img, q, width, height, day):
    """Mức chi tiết mịn (trung bình |Laplacian|) của dải rộng `day` px NẰM TRONG mỗi cạnh của tứ giác q (đã xếp, đã nắn) → {'tren',
    'duoi', 'trai', 'phai'}. Thẻ thật chừa lề trống quanh nội dung in: cạnh thật có dải trong ít chi tiết; cạnh bị hụt (lọt trong thẻ)
    có chữ / hoa văn chạm sát. Đo ở dải ngoài hay độ sắc của chính cạnh không phân biệt được: mép thẻ sáng gần như hòa vào vải sáng."""
    cv2, np = _cv()
    W, H, L = int(width), int(height), 4
    M = cv2.getPerspectiveTransform(q, np.array([[L, L], [W + L, L], [W + L, H + L], [L, H + L]], dtype='float32'))
    xam = cv2.cvtColor(cv2.warpPerspective(img, M, (W + 2 * L, H + 2 * L)), cv2.COLOR_BGR2GRAY).astype('float32')
    install = np.abs(cv2.Laplacian(xam, cv2.CV_32F, ksize=1))
    d, x0, x1, y0, y1 = int(day), L + W // 10, L + W * 9 // 10, L + H // 10, L + H * 9 // 10
    notice = lambda a: float(a.mean()) if a.size else 0.0
    return {'tren': notice(install[L + 3:L + d, x0:x1]), 'duoi': notice(install[H + L - d:H + L - 3, x0:x1]),
            'trai': notice(install[y0:y1, L + 3:L + d]), 'phai': notice(install[y0:y1, W + L - d:W + L - 3])}


def _mrz_inside(img, q, width, height):
    """Vị trí trung bình (0 = cạnh trên, 1 = cạnh dưới của tứ giác q đã xếp) các dòng MRZ thấy trong tứ giác, hoặc None."""
    cv2, np = _cv()
    W, H = max(int(width), 16), max(int(height), 16)
    M = cv2.getPerspectiveTransform(np.asarray(q, 'float32'), np.float32([[0, 0], [W, 0], [W, H], [0, H]]))
    row = _mrz_line(cv2.cvtColor(cv2.warpPerspective(img, M, (W, H)), cv2.COLOR_BGR2GRAY))
    return float(np.mean(row)) if len(row) >= 2 else None


def _fill_ti_margin(img, root):
    """Khung tìm được lệch tỉ lệ thẻ 85,6 : 54 quá RATIO_FIX_RANGE (4,5 % … 20 %) — một cạnh nằm lọt trong thẻ (dải sáng đầu mặt sau gần màu nền
    nên mọi cách tách theo màu coi là nền) → kéo cạnh có nội dung in CHẠM SÁT (dải trong nhiều chi tiết hơn cạnh đối diện — _detail_inside)
    ra cho đủ tỉ lệ; cạnh thật (có lề trống) giữ nguyên. Thấy ba dòng MRZ (mặt sau) thì kéo cạnh xa MRZ — dải sáng ở đầu mặt sau,
    MRZ ở đáy (_mrz_inside; chữ chạm sát đoán nhầm khi MRZ sát mép dưới). Tỉ lệ đo sau khi khử phối cảnh (_ratio_that, 11/11/2026: thẻ chụp nghiêng
    có tỉ lệ trên ảnh 1,71 mà thật là 1,55 — đo trên ảnh thì kéo nhầm), và tỉ lệ trên ảnh cũng phải lệch quá ngưỡng cùng chiều (ước
    lượng tỉ lệ thật có khi trượt); thẻ nằm dọc trong ảnh cũng bù. → 4 góc xếp vòng."""
    _, np = _cv()
    q = _arrange_vong(root).astype('float32')
    h, w = img.shape[:2]
    read = (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) < (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1]))
    if read:                                        # thẻ nằm dọc: xoay vòng góc cho cạnh "trên" là cạnh dài
        q = np.roll(q, -1, axis=0)
    tl, tr, br, bl = q
    width = (np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2
    height = (np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2
    deviation = _ratio_that(q, w, h) / RATIO_CARD if width and height else 1.0
    backup = (width / height) / RATIO_CARD if width and height else 1.0
    # ước lượng tỉ lệ thật có khi trượt (tứ giác lạ, ống kính lệch tâm): chỉ bù khi tỉ lệ trên ảnh cũng lệch quá ngưỡng cùng chiều
    if abs(deviation - 1) < RATIO_FIX_RANGE[0] or abs(deviation - 1) > RATIO_FIX_RANGE[1] or abs(backup - 1) < RATIO_FIX_RANGE[0] or (deviation > 1) != (backup > 1):
        return np.roll(q, 1, axis=0) if read else q
    ct = _detail_inside(img, q, width, height, max(12.0, min(abs(width / RATIO_CARD - height), abs(height * RATIO_CARD - width), 0.08 * height)))
    if deviation > 1:                                   # thấp quá: thiếu cạnh trên hoặc dưới
        k = deviation
        mrz = _mrz_inside(img, q, width, height)
        # mặt sau: dải sáng bị coi là nền nằm ở đầu thẻ, đối diện ba dòng MRZ — kéo cạnh xa MRZ; không thấy MRZ thì theo chữ chạm sát
        if (mrz > 0.5) if mrz is not None else ct['tren'] >= ct['duoi']:
            tl, tr = bl + (tl - bl) * k, br + (tr - br) * k
        else:
            bl, br = tl + (bl - tl) * k, tr + (br - tr) * k
    else:                                          # hẹp quá: thiếu cạnh trái hoặc phải
        k = 1 / deviation
        if ct['trai'] >= ct['phai']:
            tl, bl = tr + (tl - tr) * k, br + (bl - br) * k
        else:
            tr, br = tl + (tr - tl) * k, bl + (br - bl) * k
    new = np.array([tl, tr, br, bl], dtype='float32')
    if (new < -0.02 * max(h, w)).any() or (new[:, 0] > w * 1.02).any() or (new[:, 1] > h * 1.02).any():
        new = q                                    # kéo ra ngoài ảnh (thẻ sát mép ảnh): giữ khung cũ
    new = np.clip(new, 0, [w - 1, h - 1]).astype('float32')
    return np.roll(new, 1, axis=0) if read else new


# ---------------------------------------------------------------- tìm khung theo đoạn thẳng, bám mép, làm rõ (11/11/2026)
# Người dùng 11/11/2026: "cắt từ cái ảnh gốc tôi vừa chụp bao giờ ra output đẹp như camscanner thì là ok". Học từ engine quét của
# CamScanner (pageScan.node: tách vùng → getEdge → đoạn thẳng EDLines / Hough → formQuadrangles → refineQuad; cardCut; direction_net)
# và từ Bá Nin Quét (EdgeRefiner, ImageEnhancer color2 — mã của chính dự án, nay ở ba-nin-quet/). Không chép mô hình hay mã
# của CamScanner: chỉ làm lại ý tưởng bằng thuật toán công khai (LSD của OpenCV, Zhang & He 2007).
#   - _line_frame: đoạn thẳng LSD → gom thành đường → ghép hai cặp gần song song thành tứ giác → chấm điểm: phần cạnh có đoạn thẳng
#     phủ, tỉ lệ thật 85,6 : 54 sau khi khử phối cảnh (_ratio_that), mép thẻ → nền xác nhận theo màu (_confirm_edges), độ trùng với khung
#     tìm theo màu (_card_corners) để không bắt nhầm hình chữ nhật bên trong thẻ (ô ảnh, ô vân tay) hay đường may trên vải.
#   - _snap_to_segments: mỗi cạnh lấy các đoạn LSD cùng hướng sát cạnh ở độ phân giải cao, gom theo khoảng cách, khớp đường → góc dưới 1 px.
#     Thẻ tối hơn vải sáng thì cách dò theo màu của Bá Nin Quét bắt vào mép bóng đổ; đoạn thẳng nằm đúng mép thẻ (ảnh thật 11/11/2026).
#   - _rotate_use: thẻ lộn ngược → xoay 180° (ba dòng MRZ ở đáy mặt sau; mã QR ở góc phải trên mặt trước).
#   - clarify_card: công thức color2 của Bá Nin Quét (nâng sáng, bù bóng theo vùng, đường cong tông, làm nét nhẹ) + cân trắng nhẹ.
#   - _set_root: tô trắng phần ngoài bốn góc bo 3,18 mm như bản quét (cardCut).
CORNER_RADIUS_RATIO = 3.18 / 85.6      # bán kính góc bo thẻ ID-1 (ISO/IEC 7810) theo bề rộng thẻ
FIND_PX = 1000                   # cạnh dài ảnh khi dò đoạn thẳng tìm khung
SNAP_PX = 1600                   # cạnh dài vùng quanh thẻ khi bám mép theo đoạn thẳng
COLOR_PX = 1600                   # cạnh dài bản đồ màu khi xác nhận mép thẻ → nền
RATIO_TOLERANCE = 0.2                # tỉ lệ thật lệch 85,6 : 54 quá mức này (log) thì không phải thẻ
WHITE_BALANCE_STRENGTH = 0.6                 # mức cân trắng (0 = giữ màu chụp, 1 = trung tính hẳn)


def _segment_month(xam, length_to_missing):
    """Đoạn thẳng LSD (x1, y1, x2, y2) dài ít nhất `dai_toi_thieu` px; bản OpenCV không có LSD → mảng rỗng."""
    cv2, np = _cv()
    try:
        d = cv2.createLineSegmentDetector().detect(xam)[0]
    except (cv2.error, AttributeError):
        return np.zeros((0, 4))
    if d is None:
        return np.zeros((0, 4))
    d = d.reshape(-1, 4).astype('float64')
    return d[np.hypot(d[:, 2] - d[:, 0], d[:, 3] - d[:, 1]) >= length_to_missing]


def _gather_path(d, root_tol=2.5, kc_tol=3.0, maximum=36):
    """Đoạn thẳng → đường (điểm giữa, hướng đơn vị, pháp tuyến, tổng dài): đoạn dài trước, đoạn sau cùng hướng (±goc_tol°) và hai đầu
    cách đường đại diện ≤ kc_tol px thì vào chung; hướng mỗi đường khớp lại theo mọi đầu đoạn (trọng số độ dài)."""
    _, np = _cv()
    L = np.hypot(d[:, 2] - d[:, 0], d[:, 3] - d[:, 1])
    sin_tol = np.sin(np.radians(root_tol))
    cum, length_fill = [], []
    for i in np.argsort(-L):
        a, b = d[i, :2], d[i, 2:]
        u = (b - a) / L[i]
        for c, (o, n) in enumerate(length_fill):
            if abs(u @ n) <= sin_tol and abs((a - o) @ n) <= kc_tol and abs((b - o) @ n) <= kc_tol:
                cum[c].append(i)
                break
        else:
            cum.append([i])
            length_fill.append((a, np.array([-u[1], u[0]])))
    out = []
    for c in cum:
        P = np.concatenate([d[c, :2], d[c, 2:]])
        W = np.concatenate([L[c], L[c]])
        m = (P * W[:, None]).sum(0) / W.sum()
        Q = P - m
        u = np.linalg.eigh((Q * W[:, None]).T @ Q)[1][:, 1]
        out.append((m, u, np.array([-u[1], u[0]]), float(L[c].sum())))
    out.sort(key=lambda x: -x[3])
    return out[:maximum]


def _handover(l1, l2):
    """Giao điểm hai đường (điểm, hướng) hoặc None khi song song."""
    o1, d1, o2, d2 = l1[0], l1[1], l2[0], l2[1]
    cross = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(cross) < 1e-6:
        return None
    t = ((o2[0] - o1[0]) * d2[1] - (o2[1] - o1[1]) * d2[0]) / cross
    return o1 + d1 * t


def _arrange_vong(g):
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


def _covers(d, a, b, root_tol=5.0, direction=None):
    """Phần cạnh a→b (bỏ 6 % mỗi đầu vì góc bo) có đoạn thẳng cùng hướng nằm sát cạnh phủ lên, 0–1. huong: _segment_angle(d) tính sẵn."""
    _, np = _cv()
    v = b - a
    L = float(np.linalg.norm(v))
    if L < 1 or not len(d):
        return 0.0
    u = v / L
    n = np.array([-u[1], u[0]])
    p1, p2 = d[:, :2] - a, d[:, 2:] - a
    hardware = np.abs((_segment_angle(d) if direction is None else direction) @ n) <= np.sin(np.radians(root_tol))
    ok = hardware & (np.maximum(np.abs(p1 @ n), np.abs(p2 @ n)) <= max(3.0, 0.012 * L))
    if not ok.any():
        return 0.0
    t1, t2 = p1[ok] @ u, p2[ok] @ u
    batch = np.clip(np.minimum(t1, t2), 0.06 * L, 0.94 * L)
    hi = np.clip(np.maximum(t1, t2), 0.06 * L, 0.94 * L)
    total, last = 0.0, 0.06 * L
    for i in np.argsort(batch):
        if hi[i] > last:
            total += hi[i] - max(batch[i], last)
            last = hi[i]
    return total / (0.88 * L)


def _ratio_that(c, W, H, check_convention=False):
    """Tỉ lệ rộng (cạnh trên-trái → trên-phải) / cao THẬT của hình chữ nhật chụp phối cảnh, khử phối cảnh theo Zhang & He (2007,
    "Whiteboard scanning and image enhancement"), tâm quang học ở giữa ảnh W × H. Không ước được tiêu cự hợp lý (chụp gần như thẳng,
    tứ giác lạ) → tỉ lệ cạnh trung bình trên ảnh. Ảnh thật 11/11/2026: thẻ chụp nghiêng có tỉ lệ trên ảnh 1,71 mà tỉ lệ thật 1,55.
    tra_uoc=True → (tỉ lệ, True nếu ước được tiêu cự hợp lý). Tính bằng số thực của Python (không numpy): _line_frame gọi hàng chục
    nghìn lần trên vectơ 3 phần tử, numpy chậm hơn ~10 lần vì phí gọi hàm (20/11/2026)."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = [(float(p[0]), float(p[1])) for p in c]      # tl, tr, br, bl
    form_opinion = ((math.hypot(x1 - x0, y1 - y0) + math.hypot(x2 - x3, y2 - y3)) /
                 max(math.hypot(x3 - x0, y3 - y0) + math.hypot(x2 - x1, y2 - y1), 1e-9))
    out = (lambda r, convention=False: (r, convention)) if check_convention else (lambda r, convention=False: r)

    def diagonal(a, b):                                # tích có hướng của hai điểm đồng nhất (x, y, 1)
        return (a[1] - b[1], b[0] - a[0], a[0] * b[1] - a[1] * b[0])

    def receive(a, b):
        return a[0] * b[0] + a[1] * b[1] + a[2]    # b là điểm (x, y, 1)

    def split(t, m):                                # như numpy: chia 0 → inf / nan
        if m != 0:
            return t / m
        return math.nan if t == 0 else math.copysign(math.inf, t) * math.copysign(1.0, m)

    tl, tr, br, bl = (x0, y0, 1.0), (x1, y1, 1.0), (x2, y2, 1.0), (x3, y3, 1.0)
    k2 = split(receive(diagonal(tl, br), bl), receive(diagonal(tr, br), bl))
    k3 = split(receive(diagonal(tl, br), tr), receive(diagonal(bl, br), tr))
    n2 = (k2 * x1 - x0, k2 * y1 - y0, k2 - 1.0)
    n3 = (k3 * x3 - x0, k3 * y3 - y0, k3 - 1.0)
    u0, v0 = W / 2, H / 2
    if not all(map(math.isfinite, n2 + n3)) or abs(n2[2] * n3[2]) < 1e-9:
        return out(form_opinion)
    f2 = -((n2[0] * n3[0] - (n2[0] * n3[2] + n2[2] * n3[0]) * u0 + n2[2] * n3[2] * u0 * u0) +
           (n2[1] * n3[1] - (n2[1] * n3[2] + n2[2] * n3[1]) * v0 + n2[2] * n3[2] * v0 * v0)) / (n2[2] * n3[2])
    if not math.isfinite(f2) or f2 <= 0 or not (0.5 * max(W, H) <= math.sqrt(f2) <= 3 * max(W, H)):
        return out(form_opinion)                       # tiêu cự ngoài khoảng điện thoại: ước lượng không ổn định
    f = math.sqrt(f2)

    def do_dai2(n):                                # n·B·n với B = A⁻ᵀA⁻¹, A = [[f, 0, u0], [0, f, v0], [0, 0, 1]]
        return ((n[0] - u0 * n[2]) / f) ** 2 + ((n[1] - v0 * n[2]) / f) ** 2 + n[2] ** 2

    r2 = split(do_dai2(n2), do_dai2(n3))
    return out(math.sqrt(r2), True) if math.isfinite(r2) and r2 > 0 else out(form_opinion)


def _iou(a, b):
    """Độ trùng (giao / hợp) của hai tứ giác lồi."""
    cv2, np = _cv()
    a, b = np.asarray(a, 'float32'), np.asarray(b, 'float32')
    try:
        handover = cv2.intersectConvexConvex(a, b)[0]
    except cv2.error:
        return 0.0
    box = cv2.contourArea(a) + cv2.contourArea(b) - handover
    return float(handover / box) if box > 0 else 0.0


def _color_map(img):
    """Ảnh RGB 0–1 (float32) cạnh dài ≤ COLOR_PX để đo màu dọc pháp tuyến cạnh, cùng hệ số thu nhỏ."""
    cv2, _ = _cv()
    h, w = img.shape[:2]
    k = min(1.0, COLOR_PX / max(h, w))
    small = cv2.resize(img, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    return cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype('float32') / 255, k


def _color_edge(m, P, N, length, of_number=3):
    """Vị trí mép thẻ → nền dọc pháp tuyến N (ra ngoài) tại các điểm P, trong dải ±dai px (NaN khi không thấy) — EdgeRefiner.edgeOffset
    của Bá Nin Quét: chỗ đổi màu (Chebyshev ≥ 0,05) đúng chiều từ thẻ sang nền xa, sau nó chỉ còn nền (≥ 85 % dải giống nền xa trong 0,1
    hoặc là bóng đổ cùng sắc), lấy chỗ trong cùng, nội suy dưới 1 px."""
    cv2, np = _cv()
    reach, w = int(np.ceil(length)), of_number
    s = np.arange(-reach - w, reach + w + 1, dtype='float32')
    X = (P[:, 0:1] + N[0] * s[None]).astype('float32')
    Y = (P[:, 1:2] + N[1] * s[None]).astype('float32')
    h, ww = m.shape[:2]
    valid = ((X >= 0) & (X <= ww - 1) & (Y >= 0) & (Y <= h - 1)).all(axis=1)
    C = cv2.remap(m, X, Y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    S, n = X.shape
    luma = lambda c: 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]
    cheb = lambda a, b: np.abs(a - b).max(axis=-1)
    base = np.concatenate([np.zeros((S, 1, 3), 'float32'), np.cumsum(C, axis=1)], axis=1)
    after, commune = base[:, w] / w, (base[:, n] - base[:, n - w]) / w
    bright_inside = luma(after) >= luma(commune)
    idx = np.arange(w, 2 * reach + w + 1)
    inside, outside = (base[:, idx] - base[:, idx - w]) / w, (base[:, idx + w + 1] - base[:, idx + 1]) / w
    manh = np.where((luma(inside) > luma(outside)) == bright_inside[:, None], cheb(inside, outside), 0.0)
    lc, lx = luma(C), luma(commune)[:, None]
    ti = np.where(lc > 0.02, lx / np.maximum(lc, 1e-6), 0)
    bong = bright_inside[:, None] & (lc < lx) & (lc > 0.02) & (cheb(C * ti[..., None], commune[:, None]) <= 0.15)
    cd = np.concatenate([np.zeros((S, 1)), np.cumsum((cheb(C, commune[:, None]) <= 0.1) | bong, axis=1)], axis=1)
    out = np.full(S, np.nan)
    for i in np.nonzero(valid & (manh.max(axis=1) >= 0.05))[0]:
        ready = max(0.05, 0.25 * manh[i].max())
        for j in np.nonzero(manh[i] >= ready)[0]:
            first = idx[j] + w + 1
            remaining = n - first
            if remaining < 2 * w:
                break
            if cd[i, first + 2 * w] - cd[i, first] < 2 * w or cd[i, n] - cd[i, first] < 0.85 * remaining:
                continue
            f = 0.0
            if 0 < j < len(idx) - 1:
                a, b, c = manh[i, j - 1], manh[i, j], manh[i, j + 1]
                if a - 2 * b + c < 0:
                    f = max(min(0.5 * (a - c) / (a - 2 * b + c), 0.5), -0.5)
            out[i] = j - reach + f
            break
    return out


def _confirm_edges(m, q, ti_margin=0.035, number=24):
    """Phần điểm trên từng cạnh của tứ giác q (toạ độ bản đồ màu m) thấy mép thẻ → nền thật trong dải hẹp — 4 số 0–1. Hình chữ nhật
    bên trong thẻ (ô ảnh, khung QR) hay đường may trên vải không qua được ở ít nhất một cạnh (Bá Nin Quét edgesAreClear). Cạnh nằm ngoài
    ảnh (thẻ chạm mép ảnh) không đo được: NaN (khi chấm điểm một cạnh như vậy tính 0,6 — trung lập; hai cạnh trở lên tính 0)."""
    _, np = _cv()
    q = np.asarray(q, 'float64')
    temp = q.mean(0)
    length_c = [float(np.linalg.norm(q[(i + 1) % 4] - q[i])) for i in range(4)]
    length = max(3.0, ti_margin * min(length_c))
    out = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        D = (b - a) / max(length_c[i], 1e-9)
        N = np.array([-D[1], D[0]])
        if ((a + b) / 2 - temp) @ N < 0:
            N = -N
        t = length_c[i] * (0.1 + 0.8 * np.arange(number) / (number - 1))
        P = a[None] + D[None] * t[:, None]
        outside = P + N * (length + 4)                  # điểm đo phải nằm trong ảnh: thẻ chạm mép ảnh thì cạnh đó không đo được
        inside = (outside >= 0).all(axis=1) & (outside[:, 0] <= m.shape[1] - 1) & (outside[:, 1] <= m.shape[0] - 1)
        if inside.sum() < 0.3 * number:
            out.append(float('nan'))                # không đo được
            continue
        out.append(float((~np.isnan(_color_edge(m, P[inside], N, length))).mean()))
    return out


def _line_frame(img, suggestion=None, add=(), number_review=12):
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
    small = cv2.resize(img, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    H, W = small.shape[:2]
    area = H * W
    d = _segment_month(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), 0.015 * max(H, W))
    items = [x for x in _gather_path(d[np.hypot(d[:, 2] - d[:, 0], d[:, 3] - d[:, 1]) >= 0.02 * max(H, W)]) if x[3] >= 0.04 * min(H, W)]
    direction = [np.arctan2(x[1][1], x[1][0]) % np.pi for x in items]
    level = []                                       # cặp đường gần song song (lệch ≤ 25°: thẻ nghiêng 30° thì hai cạnh hội tụ ~15°),
    for i in range(len(items)):                       # cách nhau đủ xa
        for j in range(i + 1, len(items)):
            dg = abs(direction[i] - direction[j])
            if min(dg, np.pi - dg) > np.radians(25):
                continue
            split = abs((items[j][0] - items[i][0]) @ items[i][2])
            if split >= 0.08 * min(H, W):
                u = items[i][1] + items[j][1] * np.sign(items[i][1] @ items[j][1])
                level.append((i, j, split, np.arctan2(u[1], u[0]) % np.pi, min(dg, np.pi - dg)))
    response = []
    for x in range(len(level)):
        i, j, t1, g1, h1 = level[x]
        for p, q, t2, g2, h2 in level[x + 1:]:
            dg = abs(g1 - g2)
            if len({i, j, p, q}) < 4 or min(dg, np.pi - dg) < np.radians(60) or not 1.25 < max(t1, t2) / min(t1, t2) < 2.0:
                continue
            c = [_handover(items[i], items[p]), _handover(items[p], items[j]), _handover(items[j], items[q]), _handover(items[q], items[i])]
            if any(v is None for v in c):
                continue
            c = np.array(c)
            if (c < [-0.02 * W, -0.02 * H]).any() or (c > [1.02 * W, 1.02 * H]).any():
                continue
            c = _arrange_vong(c)
            dt = cv2.contourArea(c.astype('float32'))
            if dt < 0.03 * area or not cv2.isContourConvex(c.astype('float32')):
                continue
            backup = ((np.linalg.norm(c[1] - c[0]) + np.linalg.norm(c[2] - c[3])) /
                  max(np.linalg.norm(c[3] - c[0]) + np.linalg.norm(c[2] - c[1]), 1e-9))
            if not 1.05 < max(backup, 1 / backup) < 2.6:          # lọc nhanh: phối cảnh điện thoại không kéo tỉ lệ 1,585 ra ngoài khoảng này
                continue
            ratio, convention = _ratio_that(c, W, H, check_convention=True)
            if max(h1, h2) > np.radians(12) and not convention:
                continue                           # cạnh hội tụ mạnh mà không ra phối cảnh máy ảnh hợp lý: tứ giác ngẫu nhiên (đường may)
            ratio = max(ratio, 1 / ratio)
            if abs(np.log(ratio / RATIO_CARD)) <= RATIO_TOLERANCE:
                response.append((c, ratio, dt))

    direction_d = _segment_angle(d) if len(d) else None

    def ceiling(ratio, dt):                              # phần của điểm sơ bộ không phụ thuộc đoạn thẳng phủ
        return np.exp(-abs(np.log(ratio / RATIO_CARD)) * 6) * min(1.0, dt / (0.08 * area))

    def number_set(c, ratio, dt, invalid_gy=False):
        ph = [_covers(d, c[e], c[(e + 1) % 4], direction=direction_d) for e in range(4)]
        # khung theo màu rộng hơn thẻ vài px nên đoạn thẳng ít khi nằm đúng cạnh của nó: cộng sẵn 0,15 và không xét độ đều 4 cạnh
        aux = 0.15 + np.mean(ph) if invalid_gy else np.mean(ph) * (0.6 + 0.4 * min(ph) / max(max(ph), 1e-6))
        return aux * ceiling(ratio, dt)

    # so_xet khung điểm sơ bộ cao nhất (như sắp hết rồi lấy đầu, cùng thứ tự khi bằng điểm): phần phủ ≤ 1 nên điểm ≤ tran(); xét khung
    # theo tran giảm dần, dừng khi tran đã dưới điểm thứ so_xet — bỏ được phần lớn hàng chục nghìn khung (20/11/2026: find_card 3–7 s/ảnh)
    tr_response = [ceiling(ratio, dt) for _, ratio, dt in response]
    best = []                                  # (−điểm, chỉ số) đã sắp, giữ so_xet cái
    for i in sorted(range(len(response)), key=lambda i: -tr_response[i]):
        if len(best) >= number_review and tr_response[i] * (1 + 1e-9) < -best[-1][0]:
            break
        best.append((-number_set(*response[i]), i))
        best.sort()
        del best[number_review:]
    arrange = [(-sound, response[i][0], 'duong') for sound, i in best]
    m, km = _color_map(img)
    for c in add:                                 # khung theo màu đã bám mép: chấm như khung đoạn thẳng
        c = _arrange_vong(np.asarray(c, 'float64') * k)
        ratio = _ratio_that(c, W, H)
        arrange.append((number_set(c, max(ratio, 1 / ratio), cv2.contourArea(c.astype('float32'))), c, 'them'))
    gy, info_gy = None, False
    if suggestion is not None:
        gy = _arrange_vong(np.asarray(suggestion, 'float64') * k)
        ratio = _ratio_that(gy, W, H)
        arrange.append((number_set(gy, max(ratio, 1 / ratio), cv2.contourArea(gy.astype('float32')), invalid_gy=True), gy, 'goi_y'))
        # khung theo màu chỉ làm mốc khi chính các cạnh của nó là mép thẻ → nền (dải rộng 7 % vì nó rộng hơn thẻ vài px); khung sai
        # (vùng màu lan ra cả nền) mà vẫn làm mốc thì giết luôn khung đúng
        xn = np.array(_confirm_edges(m, gy / k * km, ti_margin=0.07))
        measure_can = xn[~np.isnan(xn)]                # phải đo được ≥ 3 cạnh: khung tràn ra ngoài ảnh không làm mốc
        info_gy = len(measure_can) >= 3 and measure_can.min() >= 0.25 and measure_can.mean() >= 0.5
    if not arrange:
        return None, None
    good, template_good, score = (None, 0.0, None, 0.0), (None, 0.0, None), []
    for point, c, source in arrange:
        center = 1.0 if source == 'goi_y' else _iou(c, gy) if gy is not None else 0.0
        if info_gy and center < 0.8:                 # hình chữ nhật bên trong thẻ (ô ảnh, ô vân tay) hay vật khác
            continue
        xn = np.array(_confirm_edges(m, c / k * km))
        # một cạnh ngoài ảnh (thẻ chạm mép ảnh): trung lập; từ hai cạnh trở lên là khung tràn ra ngoài — không có mép nào để tin
        xn = np.nan_to_num(xn, nan=0.6 if np.isnan(xn).sum() == 1 else 0.0)
        point *= (0.1 + 0.9 * np.mean(xn)) * (0.15 + 0.85 * min(xn))
        if info_gy:
            point *= center ** 2
        score.append((c, point, source, float(np.mean(xn))))
        if point > good[1]:
            good = (c, point, source, float(np.mean(xn)))
        if source != 'duong' and point > template_good[1]:
            template_good = (c, point, source)
    if good[0] is not None:
        # ngoài cùng (Bá Nin Quét outermost): khung thắng nằm trọn trong khung theo màu ĐÃ BÁM MÉP (vùng màu của chính tấm thẻ, cạnh xác
        # nhận ≥ 60 %) lớn hơn hẳn mà điểm không quá kém → hình chữ nhật con bên trong thẻ (ô ảnh, ô vân tay — mặt thẻ đồng màu quanh nó
        # cũng qua được bước xác nhận) → lấy khung bao ngoài. Không lấy khung màu thô (thường lấn ra nền: ảnh thật 11/11/2026) hay tứ
        # giác đường thẳng bao ngoài (vân gỗ, nếp vải)
        dt = cv2.contourArea(good[0].astype('float32'))
        report = [x for x in score if x[2] == 'them' and x[3] >= 0.6 and x[1] >= 0.35 * good[1]
               and cv2.contourArea(x[0].astype('float32')) >= 1.15 * dt
               and cv2.intersectConvexConvex(x[0].astype('float32'), good[0].astype('float32'))[0] >= 0.92 * dt]
        if report:
            good = max(report, key=lambda x: x[1])
    if good[2] == 'duong' and good[3] < 0.55 and template_good[0] is not None:
        good = (*template_good, 1.0)
    return (None, None) if good[0] is None else ((good[0] / k).astype('float32'), good[2])


def _snap_to_segments(img, q, ti_margin=0.025):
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
    margin = int(0.06 * max(x1 - x0, y1 - y0))
    x0, y0, x1, y1 = max(0, x0 - margin), max(0, y0 - margin), min(w, x1 + margin), min(h, y1 + margin)
    if x1 - x0 < 16 or y1 - y0 < 16:
        return None
    cut = img[y0:y1, x0:x1]
    k = min(1.0, SNAP_PX / max(cut.shape[:2]))
    small = cv2.resize(cut, (int(round(cut.shape[1] * k)), int(round(cut.shape[0] * k))), interpolation=cv2.INTER_AREA) if k < 1 else cut
    d = _segment_month(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), 4.0)
    if not len(d):
        return None
    d = d / k + np.array([x0, y0, x0, y0])
    Ls = np.hypot(d[:, 2] - d[:, 0], d[:, 3] - d[:, 1])
    temp = q.mean(0)
    length_c = [float(np.linalg.norm(q[(i + 1) % 4] - q[i])) for i in range(4)]
    length, merge = max(6 / k, ti_margin * min(length_c)), 1.5 / k
    path = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        L = length_c[i]
        u = (b - a) / L
        n = np.array([-u[1], u[0]])
        if ((a + b) / 2 - temp) @ n < 0:
            n = -n
        p1, p2 = d[:, :2] - a, d[:, 2:] - a
        s1, s2, t1, t2 = p1 @ n, p2 @ n, p1 @ u, p2 @ u
        hardware = np.abs(((d[:, 2:] - d[:, :2]) / Ls[:, None]) @ n) <= np.sin(np.radians(4))
        choose = np.nonzero(hardware & (np.abs(s1) <= length) & (np.abs(s2) <= length) & (np.maximum(t1, t2) > 0.03 * L)
                          & (np.minimum(t1, t2) < 0.97 * L))[0]
        if not len(choose):
            path.append((a, u))                   # cạnh không có đoạn thẳng nào: giữ đường cũ
            continue
        sm = (s1 + s2) / 2
        choose = choose[np.argsort(sm[choose])]
        group = [[choose[0]]]
        for j in choose[1:]:
            if sm[j] - sm[group[-1][-1]] <= merge:
                group[-1].append(j)
            else:
                group.append([j])
        aux = [float((np.clip(np.maximum(t1[g], t2[g]), 0, L) - np.clip(np.minimum(t1[g], t2[g]), 0, L)).sum()) for g in group]
        if max(aux) < 0.08 * L:
            path.append((a, u))
            continue
        # dải hẹp: mép bóng đổ chạy song song ngay ngoài mép thẻ, có khi phủ dài hơn — trong các nhóm phủ ≥ 60 % nhóm mạnh nhất lấy nhóm
        # trong cùng; dải rộng (khung còn xa mép) dễ gặp đường in bên trong thẻ — lấy nhóm phủ dài nhất
        g = group[min(j for j, x in enumerate(aux) if x >= 0.6 * max(aux)) if ti_margin <= 0.03 else int(np.argmax(aux))]
        T, Sv, Wt = np.concatenate([t1[g], t2[g]]), np.concatenate([s1[g], s2[g]]), np.sqrt(np.concatenate([Ls[g], Ls[g]]))
        c0, c1 = np.linalg.lstsq(np.stack([np.ones_like(T), T], 1) * Wt[:, None], Sv * Wt, rcond=None)[0]
        direction = u + n * c1
        path.append((a + n * c0, direction / np.linalg.norm(direction)))
    new = []
    for i in range(4):
        p = _handover(path[(i + 3) % 4], path[i])
        if p is None or np.linalg.norm(p - q[i]) > 2 * length:
            return None
        new.append(p)
    new = np.array(new)
    dt = lambda g: 0.5 * abs(np.dot(g[:, 0], np.roll(g[:, 1], -1)) - np.dot(g[:, 1], np.roll(g[:, 0], -1)))
    return new.astype('float32') if 0.85 * dt(q) <= dt(new) <= 1.18 * dt(q) else None


def find_card(img):
    """Ảnh chụp (BGR) → (4 góc thẻ float32 trên-trái, trên-phải, dưới-phải, dưới-trái; bam) hoặc (None, False). bam=True: các cạnh
    đã bám vào mép thẻ theo đoạn thẳng (khỏi lẹm vào). Thứ tự: khung theo màu (_card_corners) bám mép hai lượt (dải 6 % rồi 2,5 %) →
    thi cùng các khung đoạn thẳng (_line_frame; khung màu thô làm mốc) → khung đoạn thẳng thắng thì bám mép dải 2,5 % → bù cạnh hụt
    (_fill_ti_margin) rồi bám lại dải 4 % (mép mờ của dải sáng đầu mặt sau thường vẫn có đoạn thẳng ngắn)."""
    _, np = _cv()
    g = _card_corners(img)
    gy = _arrange_vong(g).astype('float32') if g is not None else None
    gy_press = gy
    for ti in ((0.06, 0.025) if gy is not None else ()):
        q2 = _snap_to_segments(img, gy_press, ti)
        if q2 is not None:
            gy_press = q2
    done_press = gy_press is not gy
    q, source = _line_frame(img, gy, add=(gy_press,) if done_press else ())
    if (q is None or source == 'goi_y') and done_press:  # khung màu thô thắng: dùng bản đã bám mép của chính nó
        q, source = gy_press, 'them'
    if q is None:
        q, source = gy, 'goi_y'
    if q is None:
        return None, False
    press = source == 'them'
    if source == 'duong':
        q2 = _snap_to_segments(img, q, 0.025)
        if q2 is not None:
            q, press = q2, True
    fill = _fill_ti_margin(img, q)
    if np.abs(fill - _arrange_vong(q)).max() > 1:        # vừa kéo cạnh hụt theo tỉ lệ (ước lượng): bám lại vào mép mờ nếu có đoạn thẳng
        q2 = _snap_to_segments(img, fill, 0.04)
        return (q2, True) if q2 is not None else (fill, False)
    return fill, press


_MRZ_LINE = (0.6, 0.015, 0.09)     # dòng MRZ: dài ≥ 60 % bề rộng thẻ, cao 1,5–9 % bề cao


def _mrz_line(xam):
    """Tâm (0–1 theo bề cao) các dòng chữ dài kiểu MRZ trên ảnh thẻ xám."""
    cv2, np = _cv()
    H, W = xam.shape
    bw = cv2.adaptiveThreshold(xam, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    bw = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (max(3, int(W * 0.03)), 3)))
    n, _, st, _ = cv2.connectedComponentsWithStats(bw)
    length, thap, height = _MRZ_LINE
    return [(st[i, 1] + st[i, 3] / 2) / H for i in range(1, n) if st[i, 2] >= length * W and thap * H <= st[i, 3] <= height * H]


def _qr_position(xam):
    """Tâm mã QR (x, y theo 0–1) trên ảnh thẻ xám — chỉ cần thấy, không cần giải mã (zxing-cpp return_errors; không có thì bộ dò QR
    của OpenCV) — hoặc None."""
    cv2, np = _cv()
    large = cv2.resize(xam, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    H, W = large.shape
    try:
        import zxingcpp
        for r in zxingcpp.read_barcodes(large, formats=zxingcpp.BarcodeFormat.QRCode, return_errors=True):
            p = r.position
            return ((p.top_left.x + p.bottom_right.x) / 2 / W, (p.top_left.y + p.bottom_right.y) / 2 / H)
    except ImportError:
        pass
    except Exception:  # noqa: BLE001 — bản zxing cũ không có return_errors: thử OpenCV
        pass
    try:
        ok, pts = cv2.QRCodeDetector().detect(large)
    except cv2.error:
        return None
    if ok and pts is not None:
        c = pts.reshape(-1, 2).mean(0)
        return (float(c[0] / W), float(c[1] / H))
    return None


def _upside_down(card):
    """Ảnh thẻ nằm ngang đang lộn ngược? (học direction_net của CamScanner, bằng dấu hiệu của chính CCCD): mặt sau có ba dòng MRZ ở
    phần dưới; mặt trước (thẻ gắn chip, thẻ căn cước) có mã QR ở góc phải trên. Không thấy dấu hiệu nào → False."""
    cv2, _ = _cv()
    xam = cv2.cvtColor(card, cv2.COLOR_BGR2GRAY)
    row = _mrz_line(xam)
    below, above = sum(y > 0.55 for y in row), sum(y < 0.45 for y in row)
    if below >= 2 and not above:
        return False
    if above >= 2 and not below:
        return True
    qr = _qr_position(xam)
    return bool(qr and qr[0] < 0.45 and qr[1] > 0.55)


def _rotate_use(card):
    """Ảnh thẻ nằm ngang → xoay 180° nếu đang lộn ngược (_upside_down)."""
    cv2, _ = _cv()
    return cv2.rotate(card, cv2.ROTATE_180) if _upside_down(card) else card


def rotate_card(card):
    """Ảnh thẻ đã cắt (BGR) → số độ xoay theo chiều kim đồng hồ (0 / 90 / 180 / 270) cho thẻ nằm ngang, đúng chiều — như scan_card làm
    với CCCD của đơn: thẻ dọc thì quay ngang ngược chiều kim đồng hồ, rồi lộn ngược thì thêm 180° (_upside_down). Trang GT của hồ sơ tiếp
    nhận (trung_tam/tiep_nhan.nhan_trang, 19/11/2026) ghi số này vào tn_trang.xoay — ảnh gốc không đổi."""
    cv2, _ = _cv()
    k = max(THE_PX) / max(card.shape[:2])
    if k < 0.75:                                    # 21/11/2026: trang PDF CamScanner ~2500 px — dòng MRZ ở cỡ đó vỡ thành mảnh khi tách
        card = cv2.resize(card, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)   # nét (_mrz_line ô 31 px), thẻ dọc bị lật ngược
    do = 0
    if card.shape[0] > card.shape[1]:
        card, do = cv2.rotate(card, cv2.ROTATE_90_COUNTERCLOCKWISE), 270
    return (do + 180) % 360 if _upside_down(card) else do


# ---- làm rõ (Bá Nin Quét ImageEnhancer color2, port numpy)
def _luma(rgb):
    _, np = _cv()
    return np.minimum((54 * rgb[..., 0] + 183 * rgb[..., 1] + 19 * rgb[..., 2] + 128) // 256, 255)


def _percentile(history, f):
    _, np = _cv()
    return int(np.searchsorted(np.cumsum(history), history.sum() * f, side='right'))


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


def _need_page(bgr, manh=WHITE_BALANCE_STRENGTH):
    """Cân trắng nhẹ: màu trung bình của các điểm sáng ít sắc (10 % sáng nhất trong 40 % điểm ít sắc nhất) kéo về trung tính, mỗi kênh
    đổi tối đa −15 % … +20 %, áp `manh` phần — đèn vàng trong nhà làm thẻ ngả vàng."""
    _, np = _cv()
    f = bgr.astype('float32')
    sac = f.max(axis=2) - f.min(axis=2)
    center = sac < np.percentile(sac, 40)
    if center.sum() < 500:
        return bgr
    y = f.mean(axis=2)
    notice = f[center & (y >= np.percentile(y[center], 90))].mean(axis=0)
    system = 1 + (np.clip(notice.mean() / np.maximum(notice, 1), 0.85, 1.2) - 1) * manh
    return np.clip(f * system, 0, 255).astype('uint8')


def clarify_card(bgr):
    """Ảnh thẻ (BGR) → ảnh làm rõ kiểu bản quét: cân trắng nhẹ rồi công thức color2 của Bá Nin Quét — nâng sáng toàn ảnh (2 % sáng nhất
    lên 250, tối đa 1,45 ×, giữ tỉ lệ ba kênh), bù bóng theo vùng (tối đa 1,3 ×, chỉ làm sáng), đường cong tông lấy nền ở điểm 60 %
    (nét tối đậm lên, nền giữ), giữ màu mực đậm, làm nét nhẹ, độ bão hòa 1,1 ×. Không san phẳng nền: hoa văn in nhạt của thẻ giữ
    nguyên (Bá Nin Quét: san phẳng kiểu color3 làm thẻ loang lổ)."""
    cv2, np = _cv()
    rgb = _need_page(bgr)[..., ::-1].astype('int32')
    luma = _luma(rgb)
    history = np.bincount(luma.ravel(), minlength=256)
    bright = 255 - int(np.searchsorted(np.cumsum(history[::-1]), luma.size // 50))
    if 110 <= bright < 242:
        k = min(250.0 / bright, 371 / 256)
        fixed = rgb.max(axis=2)
        rgb = np.floor(rgb * np.minimum(k, 255 / np.maximum(fixed, 1))[..., None]).astype('int32')
        luma = _luma(rgb)
    g = _paper_background(luma)
    ref = np.sort(g.ravel())[g.size * 3 // 4]
    error = cv2.resize(np.clip((ref - g) / np.maximum(g, 1), 0, 77 / 256), (luma.shape[1], luma.shape[0]), interpolation=cv2.INTER_LINEAR)
    item = np.minimum(np.floor(luma * (1 + error)), 255).astype('int32')
    history = np.bincount(item.ravel(), minlength=256)
    to, bright = _percentile(history, 0.005), _percentile(history, 0.995)
    v = np.arange(256, dtype='float64')
    if bright - to < 40:
        table, ceiling = v, 255
    else:
        low, high = min(to, 96), max(bright, 176)
        paper = min(max(_percentile(history, 0.6), low + 30), high)
        out_high = min(246, high + 6)
        rng = min(paper - min(low, 10), (paper - low) * 1.7)
        above = paper + (np.minimum((v - paper) / (high - paper), 1) if high > paper else 1) * (max(out_high, paper) - paper)
        below = paper - rng + np.maximum((v - low) / max(paper - low, 1), 0) ** 1.35 * rng
        table, ceiling = np.round(np.where(v >= paper, above, below)), max(out_high, paper)
    value = table[item]
    sac = np.abs(rgb - luma[..., None]).max(axis=2)
    keep = item * 7 // 8
    value = np.where((sac > 20) & (keep > value), value + (keep - value) * np.minimum(sac - 20, 50) / 50, value)
    open = cv2.blur(value.astype('float32'), (3, 3), borderType=cv2.BORDER_REPLICATE)
    deviation = value - open
    net = np.minimum(np.maximum(value + np.floor(deviation * 115 / 256), 0), np.maximum(value, ceiling))
    target = np.where(np.abs(deviation) >= 3, net, value)
    c = (rgb - luma[..., None]) * ((1 + error) * 1.10)[..., None]
    fixed, day = c.max(axis=2), c.min(axis=2)
    s = np.ones_like(target)
    s = np.where((target + fixed > 255) & (fixed > 0), np.minimum(s, (255 - target) / np.maximum(fixed, 1e-6)), s)
    s = np.where((target + day < 0) & (day < 0), np.minimum(s, target / np.maximum(-day, 1e-6)), s)
    return np.clip(target[..., None] + c * s[..., None], 0, 255).astype('uint8')[..., ::-1].copy()


def _set_root(card):
    """Tô trắng phần ngoài bốn góc bo (bán kính 3,18 mm theo ISO/IEC 7810) — như thẻ đặt trên mặt kính máy quét, không còn tam giác
    nền ở góc (cardCut). Vẽ ở 4 × rồi thu nhỏ cho mép cong mịn."""
    cv2, np = _cv()
    H, W = card.shape[:2]
    r = int(round(CORNER_RADIUS_RATIO * max(W, H) * 4))
    m = np.zeros((H * 4, W * 4), 'uint8')
    cv2.rectangle(m, (r, 0), (W * 4 - 1 - r, H * 4 - 1), 255, -1)
    cv2.rectangle(m, (0, r), (W * 4 - 1, H * 4 - 1 - r), 255, -1)
    for c in ((r, r), (W * 4 - 1 - r, r), (W * 4 - 1 - r, H * 4 - 1 - r), (r, H * 4 - 1 - r)):
        cv2.circle(m, c, r, 255, -1)
    a = cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA).astype('float32')[..., None] / 255
    return (card * a + 255 * (1 - a)).astype('uint8')


SHARPNESS_THRESHOLD = 25                 # độ nét (phân vị 90 phương sai Laplacian theo ô) dưới mức này: ảnh mờ — đo trên ảnh thật 11/11/2026: rõ 140–1300,
                                # mờ σ 3–4 px ảnh gốc 15–40
GLARE_THRESHOLD = 0.012             # phần mặt thẻ cháy sáng thành mảng (cả ba kênh ≥ 252 ở ≥ 90 % ô 15 × 15 quanh điểm — lề trắng của thẻ
                                # chỉ ~240, ô trắng mã QR xen ô đen) quá mức này: lóa đèn che chữ
SMALL_CARD_PX = 800                # cạnh dài thẻ trên ảnh chụp dưới mức này: ít điểm ảnh, chữ và mã QR khó đọc
DARK_THRESHOLD = 70                 # độ sáng trung bình mặt thẻ dưới mức này: ảnh tối


def evaluate(img, q, card):
    """Hướng dẫn chụp lại như Scanbot / Adobe Scan (học từ khảo sát app quét, 11/11/2026) → danh sách lời ngắn (rỗng: đạt). img: ảnh
    chụp, q: 4 góc thẻ trên ảnh, the: thẻ đã nắn (BGR, chưa làm rõ)."""
    cv2, np = _cv()
    h, w = img.shape[:2]
    q = np.asarray(q, 'float64')
    xam = cv2.cvtColor(card, cv2.COLOR_BGR2GRAY)
    H, W = xam.shape
    install = cv2.Laplacian(xam, cv2.CV_32F)
    o = [install[r * H // 6:(r + 1) * H // 6, c * W // 8:(c + 1) * W // 8].var() for r in range(1, 5) for c in range(1, 7)]
    out = []
    if float(np.percentile(o, 90)) < SHARPNESS_THRESHOLD:
        out.append('ảnh mờ')
    run = cv2.blur((card.min(axis=2) >= 252).astype('float32'), (15, 15)) >= 0.9
    if float(run.mean()) > GLARE_THRESHOLD:
        out.append('lóa đèn trên thẻ')
    if max(np.linalg.norm(q[(i + 1) % 4] - q[i]) for i in range(4)) < SMALL_CARD_PX:
        out.append('thẻ nhỏ quá, đưa máy lại gần')
    # góc nhọn ảo (giao hai cạnh) nằm ngoài góc bo ~0,41 bán kính: ra ngoài ảnh quá 0,45 bán kính thì thân thẻ đã bị cắt
    margin = 0.45 * CORNER_RADIUS_RATIO * max(np.linalg.norm(q[(i + 1) % 4] - q[i]) for i in range(4))
    if (q < -margin).any() or (q[:, 0] > w - 1 + margin).any() or (q[:, 1] > h - 1 + margin).any():
        out.append('thẻ chạm mép ảnh, chụp lùi ra')
    if float(xam.mean()) < DARK_THRESHOLD:
        out.append('ảnh tối')
    return out


def scan_card(jpeg, clarify=True):
    """bytes JPEG ảnh chụp → {'anh': bytes JPEG thẻ 1012 × 638 như bản quét (hoặc ảnh gốc khi không thấy thẻ), 'cat': bool,
    'canh_bao': [lời ngắn — evaluate]}: tìm khung và bám mép (find_card), nắn phẳng (nội suy bậc ba), lẹm EDGE_TRIM_PX khi chưa bám được mép,
    xoay ngang, xoay 180° nếu lộn ngược (_rotate_use), đánh giá chất lượng, làm rõ (clarify_card; lam_ro=False giữ màu chụp), tô trắng
    ngoài bốn góc bo (_set_root)."""
    cv2, np = _cv()
    no = {'anh': jpeg, 'cat': False, 'canh_bao': []}
    img = _explain(jpeg) if cv2 is not None else None
    if img is None:
        return no
    q, press = find_card(img)
    if q is None:
        return no
    tl, tr, br, bl = q
    width = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
    height = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
    W, H = THE_PX if width >= height else THE_PX[::-1]
    M = cv2.getPerspectiveTransform(np.array([tl, tr, br, bl], dtype='float32'),
                                    np.array([[0, 0], [W, 0], [W, H], [0, H]], dtype='float32'))
    out = cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    if not press:                                   # khung theo màu (viền làm dày) rộng hơn thẻ vài px: lẹm vào, giữ đúng cỡ
        k = EDGE_TRIM_PX
        out = cv2.resize(out[k:H - k, k:W - k], (W, H), interpolation=cv2.INTER_AREA)
    if H > W:                                     # thẻ nằm dọc trong ảnh → xoay ngang (lộn ngược thì _rotate_use sửa)
        out = cv2.rotate(out, cv2.ROTATE_90_COUNTERCLOCKWISE)
    out = _rotate_use(out)
    side_report = evaluate(img, q, out)
    if clarify:
        out = clarify_card(out)
    ok, buf = cv2.imencode('.jpg', _set_root(out), [cv2.IMWRITE_JPEG_QUALITY, 92])
    return {'anh': buf.tobytes(), 'cat': True, 'canh_bao': side_report} if ok else no


def invalid_card_cut_ready(jpeg):
    """Ảnh đúng cỡ thẻ ra THE_PX (ngang) — trình duyệt đã cắt sẵn (cat_anh/cut_page.ts, 02/12/2026)."""
    from PIL import Image
    try:
        return Image.open(io.BytesIO(jpeg)).size == THE_PX
    except (OSError, ValueError):
        return False


def card_cut_ready(jpeg, clarify=True):
    """Thẻ trình duyệt đã cắt (invalid_card_cut_ready) → như scan_card nhưng không tìm khung lại: xoay 180° nếu lộn ngược, đánh giá (cả khung ảnh
    là thẻ — không có lời "thẻ nhỏ" / "chạm mép"), làm rõ, tô trắng ngoài góc bo."""
    cv2, np = _cv()
    img = _explain(jpeg) if cv2 is not None else None
    if img is None:
        return {'anh': jpeg, 'cat': True, 'canh_bao': []}
    h, w = img.shape[:2]
    out = _rotate_use(img)
    side_report = evaluate(img, [[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], out)
    if clarify:
        out = clarify_card(out)
    ok, buf = cv2.imencode('.jpg', _set_root(out), [cv2.IMWRITE_JPEG_QUALITY, 92])
    return {'anh': buf.tobytes() if ok else jpeg, 'cat': True, 'canh_bao': side_report}


def cut_card(jpeg, clarify=True):
    """bytes JPEG ảnh chụp → (bytes JPEG thẻ 1012 × 638 như bản quét, True) hoặc (ảnh gốc, False) khi không tìm được thẻ (scan_card)."""
    result = scan_card(jpeg, clarify)
    return result['anh'], result['cat']


# ---------------------------------------------------------------- đọc họ tên + số
def parse_qr(string):
    """Chuỗi mã QR của CCCD → {'so', 'ho_ten', 'ngay_sinh', 'gioi_tinh', 'dia_chi', 'nguon': 'qr'} hoặc None (không phải QR CCCD)."""
    p = [x.strip() for x in str(string or '').split('|')]
    if len(p) < 3 or not re.fullmatch(r'\d{12}', p[0]) or not p[2]:
        return None
    ns = p[3] if len(p) > 3 else ''
    if re.fullmatch(r'\d{8}', ns):
        ns = f'{ns[:2]}/{ns[2:4]}/{ns[4:]}'
    return {'so': p[0], 'ho_ten': ' '.join(p[2].split()), 'ngay_sinh': ns, 'gioi_tinh': p[4] if len(p) > 4 else '',
            'dia_chi': p[5] if len(p) > 5 else '', 'nguon': 'qr'}


def _decode_qr(variable, machine):
    """Một ảnh (mảng numpy) → các chuỗi QR giải được: zxing-cpp nếu có (đọc được mã QR dày của CCCD chụp bằng điện thoại — OpenCV thường
    không), rồi bộ đọc QR của OpenCV."""
    out = []
    try:
        import zxingcpp
        out += [r.text for r in zxingcpp.read_barcodes(variable, formats=zxingcpp.BarcodeFormat.QRCode)]
    except ImportError:
        pass
    except Exception:  # noqa: BLE001 — ảnh lạ: thử bộ đọc khác
        pass
    cv2, _ = _cv()
    for m in machine:
        try:
            out.append(m.detectAndDecode(variable)[0])
        except cv2.error:
            pass
    return out


def _qr_variants(img):
    """Các biến thể thử giải mã, rẻ trước: xám; vùng góc phải trên (chỗ in mã QR của thẻ gắn chip) phóng 2×, 3×; cả ảnh phóng 2× khi
    nhỏ; nhị phân hóa thích nghi. Mã QR của CCCD dày (~57 ô): ảnh chụp mỗi ô chỉ 3–5 px thì phải phóng mới đọc được."""
    cv2, _ = _cv()
    xam = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = xam.shape
    yield xam
    root = xam[: int(h * 0.55), int(w * 0.55):]
    for fx in (2, 3):
        yield cv2.resize(root, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
    if max(h, w) <= 2000:
        yield cv2.resize(xam, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    yield cv2.adaptiveThreshold(xam, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 5)


def read_qr(*image):
    """Thử giải mã QR trên từng ảnh (bytes JPEG) qua các biến thể (_qr_variants) → dict parse_qr hoặc None."""
    cv2, np = _cv()
    if cv2 is None:
        return None
    machine = [cv2.QRCodeDetectorAruco()] if hasattr(cv2, 'QRCodeDetectorAruco') else []
    machine.append(cv2.QRCodeDetector())
    for jpeg in image:
        img = _explain(jpeg) if jpeg else None
        if img is None:
            continue
        for variable in _qr_variants(img):
            for string in _decode_qr(variable, machine):
                result = parse_qr(string)
                if result:
                    return result
    return None


def _is_name(s):
    """Dòng chữ trông như họ tên in trên thẻ: chỉ chữ cái + khoảng trắng, ≥ 2 từ, phần lớn chữ hoa."""
    s = ' '.join(str(s).split())
    owner = [c for c in s if c.isalpha()]
    return (len(s.split()) >= 2 and all(c.isalpha() or c == ' ' for c in s) and len(owner) >= 4
            and sum(c.isupper() for c in owner) >= 0.8 * len(owner))


_BETWEEN_DIGITS_RE = re.compile(r'(?<=\d)[\s.,\-]+(?=\d)')        # "001.234 567-890": số CCCD bị OCR tách bằng dấu cách / chấm / gạch
_DATE_RE = re.compile(r'\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4}')
MRZ_ID_RE = re.compile(r'IDVNM\d{10}(\d{12})')                # dòng 1 MRZ mặt sau: IDVNM + số thẻ 9 + số kiểm + số CCCD 12 chữ số
MRZ_DATE_RE = re.compile(r'(\d{6})\d[MF<X]\d{7}VNM')           # dòng 2 MRZ: ngày sinh YYMMDD + số kiểm + giới tính + hết hạn + số kiểm
BIRTH_DATE_LABEL_RE = re.compile(r'ngay\s*sinh|date\s*of\s*birth')
_MRZ_DIGIT_FIXES = str.maketrans({'O': '0', 'Q': '0', 'D': '0', 'I': '1', 'L': '1', 'B': '8', 'S': '5', 'Z': '2'})


def _number_in(d):
    """Số CCCD 12 chữ số (bắt đầu bằng 0) trong một dòng chữ OCR, kể cả khi bị tách bằng dấu cách / chấm / gạch; dòng MRZ (có '<')
    bỏ qua — số trong MRZ đọc riêng (parse_mrz)."""
    d = str(d)
    if '<' in d:
        return ''
    m = ID_NUMBER_RE.search(_BETWEEN_DIGITS_RE.sub('', d))
    return m.group(1) if m else ''


def _fix_surname(name):
    """"NGUYEN / NGUYÊN …" ở vị trí họ → "NGUYỄN" (dấu ngã trên Ê hay bị OCR làm mất — học từ CamScan_v2); tên khác giữ nguyên."""
    from ocr.extract import fold
    from_value = name.split()
    if from_value and fold(from_value[0]).upper() == 'NGUYEN' and from_value[0] != 'NGUYỄN' and from_value[0].isupper():
        from_value[0] = 'NGUYỄN'
    return ' '.join(from_value)


def _compact_name(s):
    from ocr.extract import fold
    return re.sub(r'[^A-Z]', '', fold(str(s)).upper())


def _mrz_birth_date(yymmdd):
    """'900101' (YYMMDD của MRZ) → '01/01/1990'; năm hai chữ số lớn hơn năm nay thì thuộc thế kỷ trước. Ngày / tháng vô lý → ''."""
    from datetime import date, datetime, timedelta, timezone
    yy, mm, dd = int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6])
    year = 2000 + yy if 2000 + yy <= datetime.now(timezone(timedelta(hours=7))).year else 1900 + yy
    try:
        date(year, mm, dd)
    except ValueError:
        return ''
    return f'{dd:02d}/{mm:02d}/{year}'


def parse_mrz(row):
    """Các dòng chữ OCR của mặt sau → {'so', 'ten', 'ngay_sinh'} từ vùng MRZ ('ten' không dấu, liền — chỉ để so với dòng họ tên mặt
    trước; 'ngay_sinh' dd/mm/yyyy) hoặc None. Dòng 1: IDVNM…<số CCCD 12 chữ số>; dòng 2: YYMMDD ngày sinh + số kiểm + giới tính +
    YYMMDD hết hạn + VNM; dòng 3: HO<<CHU<DEM<TEN<<<… (chữ cái + '<', có '<<', không chữ số)."""
    number, name, date = '', '', ''
    for d in row:
        t = re.sub(r'\s+', '', str(d)).upper().replace('«', '<<').replace('‹', '<')
        if not number and 'IDVNM' in t:
            m = MRZ_ID_RE.search(t[:5] + t[5:].translate(_MRZ_DIGIT_FIXES))
            if m and m.group(1).startswith('0'):
                number = m.group(1)
        elif not name and '<<' in t and not re.search(r'\d', t) and re.fullmatch(r'[A-Z<]{10,}', t):
            name = t.replace('<', '')
        elif not date and 'IDVNM' not in t:
            m = MRZ_DATE_RE.match(t[:15].translate(_MRZ_DIGIT_FIXES) + t[15:])
            if m:
                date = _mrz_birth_date(m.group(1))
    return {'so': number, 'ten': name, 'ngay_sinh': date} if number or name or date else None


def _birth_date_in_text(row):
    """Ngày sinh dd/mm/yyyy trên các dòng chữ mặt trước: ngày cùng dòng hay ngay dòng sau nhãn "Ngày sinh / Date of birth" (20/11/2026,
    người dùng: đơn có cột năm sinh — quét thẻ không đọc được mã QR thì ô Năm sinh trống) → '' khi không thấy."""
    from ocr.extract import fold
    for i, d in enumerate(row):
        if BIRTH_DATE_LABEL_RE.search(fold(d)):
            for u in row[i:i + 2]:
                m = _DATE_RE.search(u)
                if m:
                    day, month, year = (int(x) for x in re.split(r'\s*/\s*', m.group(0)))
                    return f'{day:02d}/{month:02d}/{year}' if 1 <= day <= 31 and 1 <= month <= 12 and 1900 <= year <= 2100 else ''
    return ''


def parse_front_text(row, name_mrz=''):
    """Các dòng chữ OCR của mặt trước → {'so', 'ho_ten', 'ngay_sinh', 'nguon': 'ocr'} (thiếu thì chuỗi rỗng) hoặc None khi không thấy
    số lẫn họ tên.
    Họ tên: dòng có chữ giống hệt tên MRZ mặt sau (ten_mrz, không dấu) trước, rồi dòng sau nhãn "Họ và tên / Full name", rồi dòng
    giống họ tên nằm giữa dòng số và dòng ngày sinh đầu tiên (nhãn bị OCR đọc hỏng) — học từ CamScan_v2."""
    from ocr.extract import fold
    row = [str(d) for d in row]
    number, i_number = '', -1
    for i, d in enumerate(row):
        number = _number_in(d)
        if number:
            i_number = i
            break
    name = ''
    if name_mrz:
        for d in row:
            u = d.split(':', 1)[1] if ':' in d else d
            if _is_name(u) and _compact_name(u) == name_mrz:
                name = ' '.join(u.split())
                break
    if not name:
        for i, d in enumerate(row):
            if NAME_LABEL_RE.search(fold(d)):
                after = d.split(':', 1)[1] if ':' in d else ''
                for u in [after, *row[i + 1:i + 3]]:
                    if _is_name(u):
                        name = ' '.join(u.split())
                        break
                break
    if not name and i_number >= 0:
        for d in row[i_number + 1:]:
            if _DATE_RE.search(d):
                break
            if _is_name(d) and not re.search(r'CĂN CƯỚC|CÔNG DÂN|VIỆT NAM|CỘNG HÒA|IDENTITY', d.upper()):
                name = ' '.join(d.split())
                break
    name = _fix_surname(name) if name else ''
    return {'so': number, 'ho_ten': name, 'ngay_sinh': _birth_date_in_text(row), 'nguon': 'ocr'} if number or name else None


def _ocr_lines(jpeg):
    """RapidOCR các dòng chữ của một mặt thẻ → [chuỗi] hoặc None (thiếu RapidOCR / ảnh rỗng / OCR hỏng)."""
    from ocr import toa_do
    if not jpeg or not toa_do.has_rapidocr():
        return None
    try:
        return [d[0] for d in toa_do.row_frames(jpeg)]
    except Exception:  # noqa: BLE001 — đọc chữ chỉ để gợi ý, hỏng thì người nhập gõ tay
        return None


def read_front_text(jpeg, name_mrz=''):
    """RapidOCR chữ in của mặt trước → parse_front_text hoặc None (thiếu RapidOCR / không thấy gì)."""
    row = _ocr_lines(jpeg)
    return parse_front_text(row, name_mrz) if row else None


def read_mrz(jpeg):
    """RapidOCR vùng MRZ của mặt sau → parse_mrz hoặc None."""
    row = _ocr_lines(jpeg)
    return parse_mrz(row) if row else None


def read_cccd(front=None, back=None, original_images=()):
    """Họ tên + số CCCD + ngày sinh từ ảnh hai mặt (bytes JPEG, mặt nào chưa có thì None): QR trước (anh_goc — ảnh chụp gốc độ phân giải
    cao của mặt vừa gửi — rồi hai mặt đã cắt — chính xác tuyệt đối, nguon 'qr'); không có QR thì chữ in: MRZ mặt sau (số CCCD, ngày
    sinh + tên không dấu để chọn đúng dòng họ tên) và chữ in mặt trước, nguon 'ocr' — số, ngày sinh lấy ở mặt trước, mặt trước không
    có thì lấy ở MRZ."""
    qr = read_qr(*(a for a in (*original_images, front, back) if a))
    if qr:
        return qr
    mrz = read_mrz(back) if back else None
    front_text = read_front_text(front, (mrz or {}).get('ten', '')) if front else None
    number = (front_text or {}).get('so') or (mrz or {}).get('so', '')
    name = (front_text or {}).get('ho_ten', '')
    birth_date = (front_text or {}).get('ngay_sinh') or (mrz or {}).get('ngay_sinh', '')
    return {'so': number, 'ho_ten': name, 'ngay_sinh': birth_date, 'nguon': 'ocr'} if number or name or birth_date else None


# ---------------------------------------------------------------- chữ ký
class Unsigned(ValueError):
    """Ảnh chữ ký không có nét nào."""


def normalize_signature(data, width_maximum=1200):
    """bytes PNG (canvas trên điện thoại, nền trong suốt hoặc trắng) → bytes PNG RGBA nét đen, cắt sát nét (+ lề 8 px)."""
    from PIL import Image, UnidentifiedImageError
    from may_chu import anh as IMAGE
    try:
        image = IMAGE.open_image(data)                 # ảnh khai quá nhiều điểm: từ chối trước khi giải mã (12/11/2026)
        image.load()
    except IMAGE.ImageTooLarge:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ValueError('Ảnh chữ ký hỏng — ký lại rồi gửi') from None
    image = image.convert('RGBA')
    alpha = image.getchannel('A')
    if alpha.getextrema()[0] == 255:              # ảnh không có nền trong suốt: nét = điểm tối
        alpha = image.convert('L').point(lambda v: 255 if v < 160 else 0)
    box = alpha.getbbox()
    if not box:
        raise Unsigned('Chưa có nét ký — ký vào khung rồi gửi lại')
    out_image = Image.new('RGBA', image.size, (0, 0, 0, 255))
    out_image.putalpha(alpha)
    x0, y0, x1, y1 = box
    out_image = out_image.crop((max(0, x0 - 8), max(0, y0 - 8), min(image.width, x1 + 8), min(image.height, y1 + 8)))
    if out_image.width > width_maximum:
        out_image.thumbnail((width_maximum, width_maximum))
    out = io.BytesIO()
    out_image.save(out, 'PNG', optimize=True)
    return out.getvalue()
