"""Cắt theo tờ giấy cho trang GCN chụp từ điện thoại (13/11/2026, mục 13 kế hoạch tiếp nhận giai đoạn 2 — TẮT mặc định,
config.SERVER_PAPER_CUT): tìm tứ giác lớn nhất trên ảnh, kiểm đó đúng là mép tờ giấy, nắn phối cảnh, nới 1,5 % ra ngoài cho khỏi lẹm chữ.

Bỏ (giữ nguyên toàn ảnh, ghi lý do) khi không chắc — cắt sai mất chữ còn tệ hơn để thừa nền:
  - không thấy vật nào ≥ MIN_AREA diện tích ảnh;
  - có từ hai vật cỡ tương đương (vật thứ hai ≥ PEER_RATIO × vật lớn nhất) — không biết tờ nào;
  - vật lớn nhất không ra tứ giác, tứ giác không lồi;
  - tứ giác chạm mép khung ảnh (tờ giấy bị cắt sẵn hay đầy khung — không có gì để cắt);
  - mép không thật: so màu hai phía từng điểm trên bốn cạnh, dưới EDGE_RATIO số điểm chênh rõ (hình chữ nhật in bên trong tờ,
    bóng đổ, mặt bàn cùng màu giấy).

Tìm vật trên ảnh thu về CROP_PX bằng ba mặt nạ lần lượt (giấy sáng hơn nền — Otsu độ sáng; khác màu dải mép ảnh; cạnh Canny), mặt nạ
đầu tiên cho tứ giác qua mọi phép kiểm thì dùng. Hàm thu nhỏ / khác màu nền / cạnh / xếp góc dùng lại của cccd.py (cắt thẻ CCCD).
Chỉ cắt trang GCN — GT (thẻ nhỏ trên nền) để nguyên. Ảnh gốc giữ cạnh ảnh đã cắt (`GCN <n>.goc.jpg`, kho_tam.add_page).

Máy chủ trung tâm tự dò 4 góc khi nhận trang (goc_tu_do) dùng cách khác — find_gcn (20/11/2026), học từ cách tìm thẻ CCCD (cccd.find_card):
sinh nhiều khung ứng viên (đường viền của vùng sáng / vùng sáng + đỏ bìa ở ba ngưỡng, có và không cắt chỗ dính hẹp; tứ giác ghép từ
đoạn thẳng LSD và bốn mép khung ảnh), chấm điểm từng khung theo mép thật (dọc mỗi cạnh: phía trong là giấy, phía ngoài không phải
giấy và chênh màu rõ), tỉ lệ cuốn sổ / trang ~ 1,41 sau khi khử phối cảnh, đủ lớn; trong các khung gần điểm cao nhất lấy khung lớn nhất
(cả cuốn mở đôi chứ không một trang, kể cả bìa đỏ). Ảnh thật 20/11/2026: cách cũ (find_paper — một vật lớn nhất, hỏng một phép là bỏ)
chỉ 4/14 trang GCN ra góc; giấy viết tay cạnh cuốn sổ dính vào mặt nạ kéo một góc ra tận góc khung ảnh, sổ bìa đỏ chỉ bắt được nửa
trang trắng, sổ đặt trên bàn phím laptop."""

import sys

import config
from may_chu import cccd as CARD
from may_chu import nan as FLATTEN

CROP_PX = 1000                   # tìm khung trên ảnh thu về cạnh dài này
MIN_AREA = 0.04            # vật nhỏ hơn 4 % diện tích ảnh: không phải tờ giấy
PEER_RATIO = 0.5               # vật thứ hai ≥ 50 % vật lớn nhất: hai vật tương đương, không biết cắt tờ nào
EDGE_MARGIN = 0.005                 # góc / đường viền cách mép khung dưới 0,5 % cạnh dài: chạm mép khung
SOLIDITY = 0.85                      # diện tích đường viền / diện tích tứ giác dưới mức này: vật không ra tứ giác
EDGE_RATIO = 0.6                # phần điểm trên bốn cạnh có màu hai phía chênh rõ, dưới mức này: mép không thật …
EDGE_SIDE_RATIO = 0.4           # … hay một cạnh dưới mức này (khối chữ trên tờ giấy cùng màu nền: cạnh trên / dưới chạm dòng chữ thì
                                # chênh hết, hai cạnh bên chỉ ~1/3)
COLOR_DIFF = 18.0                # chênh màu Lab (thang 0–255 của OpenCV) giữa hai phía cạnh để tính là chênh rõ
POINTS_PER_SIDE = 24
OUTSIDE_BAND = 0.03                # _has_outside bỏ dải 3 % cạnh dài quanh tứ giác (mép giấy, bóng đổ)
OUTSIDE_EDGE_RATIO = 0.15                 # ngoài tứ giác còn nét cạnh ≥ 15 % mật độ bên trong …
BG_THRESHOLD = 25                 # khác màu dải mép ảnh (Lab, cccd._kc_background) quá mức này: không phải nền
OUTSIDE_OBJECT_RATIO = 0.15                # ngoài tứ giác ≥ 15 % khác màu nền: còn vật / trang khác ngoài khung
OUTSIDE_DENSITY = 0.005           # … và ≥ 0,5 % điểm ảnh: còn chữ / giấy ngoài khung (trang quét mở đôi đo 13/11/2026: 1 %)
EXPAND = 0.015                    # nới tứ giác 1,5 % ra ngoài trước khi nắn
AUTO_MAX_AREA = 0.9             # root_from_measure: khung phủ ≥ 90 % ảnh — ảnh đã cắt sẵn (app cắt theo giấy), không đặt góc
CARD_RATIO_TOL = 0.04          # root_from_measure: ảnh GT lệch tỉ lệ thẻ 85,6 : 54 dưới 4 % — app đã cắt thẻ, không dò lại
FILL_PX = 600                   # _card_kin_frame: đo lề trắng trên ảnh thu về cạnh dài này
WHITE_MARGIN_RATIO = 0.9                 # hàng / cột có ≥ 90 % điểm trắng là lề trắng (kể cả dòng chữ nhỏ "Được quét bằng CamScanner")
WHITE_V, WHITE_S = 215, 40     # điểm trắng: sáng (HSV V) ≥ 215 và ít màu (S) ≤ 40
CARD_FILL = 0.9                  # phần trong lề trắng phủ ≥ 90 % cạnh dài ảnh (theo chiều thẻ nằm): ảnh đã cắt sẵn theo thẻ
CARD_FILL_RATIO_TOL = 0.25            # … và lệch tỉ lệ thẻ dưới 25 % — PDF CamScanner hay kéo giãn thẻ cho vừa trang (đo 21/11/2026: −13 … +22 %;
                               # hai mặt thẻ chồng nhau trên một trang −27 %)
FILL_MAX_AREA = 0.985             # lề trắng dưới 1,5 % diện tích: không phải trang quét có lề (ảnh chụp trên nền tối) — dò thẻ như cũ

REASON = {
    'khong_cv': 'thiếu OpenCV',
    'khong_doc': 'không đọc được ảnh',
    'khong_thay': 'không thấy tờ giấy',
    'hai_vat': 'có hai vật cỡ tương đương',
    'khong_tu_giac': 'tờ giấy không ra tứ giác',
    'khong_loi': 'tứ giác không lồi',
    'cham_mep': 'tờ giấy chạm mép khung ảnh',
    'mep_mo': 'mép tờ giấy không rõ',
    'con_ngoai': 'ngoài khung còn chữ hoặc trang khác',
}


def _face_na(small, kc):
    """Các mặt nạ ứng viên (uint8 0/255) theo thứ tự thử; kc = khoảng cách màu tới nền (cccd._kc_background)."""
    cv2, np = CARD._cv()
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (7, 7), 0)
    _, bright = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    yield cv2.morphologyEx(bright, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    yield CARD._face_na_threshold(kc, BG_THRESHOLD)
    yield CARD._face_na_side(small)


def _quad(c):
    """Đường viền → (4 góc float64 đã xếp vòng, mã lý do '') hoặc (None, mã lý do)."""
    cv2, np = CARD._cv()
    perimeter = cv2.arcLength(c, True)
    for e in (0.01, 0.02, 0.03, 0.04, 0.05):
        approx = cv2.approxPolyDP(c, e * perimeter, True)
        if len(approx) == 4:
            if not cv2.isContourConvex(approx):
                return None, 'khong_loi'
            if cv2.contourArea(c) < SOLIDITY * cv2.contourArea(approx):
                return None, 'khong_tu_giac'
            return CARD._arrange_vong(approx.reshape(-1, 2)), ''
    return None, 'khong_tu_giac'


def _diff_ratios(lab, q):
    """Phần điểm trên từng cạnh của q (4 số 0–1) có màu (Lab đã làm mờ) phía trong và phía ngoài chênh ≥ COLOR_DIFF. Điểm đo rơi ra
    ngoài ảnh tính là không chênh."""
    _, np = CARD._cv()
    h, w = lab.shape[:2]
    center = q.mean(0)
    lengths = [float(np.linalg.norm(q[(i + 1) % 4] - q[i])) for i in range(4)]
    d = max(4.0, 0.02 * min(lengths))
    t = np.linspace(0.1, 0.9, POINTS_PER_SIDE)
    ratios = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        D = (b - a) / max(lengths[i], 1e-9)
        N = np.array([-D[1], D[0]])
        if ((a + b) / 2 - center) @ N < 0:
            N = -N
        P = a[None] + (b - a)[None] * t[:, None]
        inside, outside = np.rint(P - N * d).astype(int), np.rint(P + N * d).astype(int)
        valid = ((inside >= 0) & (outside >= 0)).all(1) & (inside[:, 0] < w) & (outside[:, 0] < w) & (inside[:, 1] < h) & (outside[:, 1] < h)
        inside, outside = inside[valid], outside[valid]
        diffs = np.linalg.norm(lab[inside[:, 1], inside[:, 0]] - lab[outside[:, 1], outside[:, 0]], axis=1)
        ratios.append(int((diffs >= COLOR_DIFF).sum()) / POINTS_PER_SIDE)
    return ratios


def _has_outside(edges, kc, q):
    """Ngoài tứ giác (trừ dải OUTSIDE_BAND quanh nó) chưa phải chỉ có nền: còn nhiều nét cạnh — chữ, khung bảng của trang khác (mật độ
    cạnh Canny ngoài ≥ OUTSIDE_EDGE_RATIO × mật độ trong và ≥ OUTSIDE_DENSITY), hay một mảng khác màu nền (≥ OUTSIDE_OBJECT_RATIO phần ngoài khác màu dải mép
    ảnh quá BG_THRESHOLD). Bắt trang GCN mở đôi mà chỉ một trang tách được khỏi nền (bìa đỏ trên nền sáng, trang chữ trắng trên nền
    tối), hay khung bảng in bên trong tờ giấy."""
    cv2, np = CARD._cv()
    h, w = edges.shape
    mask = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(mask, np.rint(q).astype(np.int32), 1)
    kernel = np.ones((2 * int(OUTSIDE_BAND * max(h, w)) + 1,) * 2, np.uint8)
    inside, outside = cv2.erode(mask, kernel) > 0, cv2.dilate(mask, kernel) == 0
    if outside.sum() < 0.05 * h * w or not inside.any():
        return False
    if float((kc[outside] > BG_THRESHOLD).mean()) >= OUTSIDE_OBJECT_RATIO:
        return True
    outside_density, inside_density = float(edges[outside].mean()), float(edges[inside].mean())
    return outside_density >= OUTSIDE_DENSITY and outside_density >= OUTSIDE_EDGE_RATIO * inside_density


def _review(mask, lab, edges, kc):
    """Một mặt nạ → (4 góc trên ảnh nhỏ, '') hoặc (None, mã lý do)."""
    cv2, np = CARD._cv()
    h, w = mask.shape
    area = float(h * w)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    objects = sorted((c for c in contours if cv2.contourArea(c) >= MIN_AREA * area), key=cv2.contourArea, reverse=True)
    if not objects:
        return None, 'khong_thay'
    if len(objects) >= 2 and cv2.contourArea(objects[1]) >= PEER_RATIO * cv2.contourArea(objects[0]):
        return None, 'hai_vat'
    margin = EDGE_MARGIN * max(h, w)
    x, y, bw, bh = cv2.boundingRect(objects[0])
    touching = sum((x <= margin, y <= margin, x + bw >= w - 1 - margin, y + bh >= h - 1 - margin))
    if touching:
        return None, 'cham_mep'
    q, reason = _quad(objects[0])
    if q is None:
        return None, reason
    ratios = _diff_ratios(lab, q)
    if sum(ratios) / 4 < EDGE_RATIO or min(ratios) < EDGE_SIDE_RATIO:
        return None, 'mep_mo'
    if _has_outside(edges, kc, q):
        return None, 'con_ngoai'
    return q, ''


def find_paper(img):
    """Ảnh BGR → (4 góc tờ giấy trên ảnh gốc, float32, xếp vòng trên-trái → dưới-trái; '') hoặc (None, mã lý do — REASON). Lý do trả
    về là của mặt nạ đầu tiên thấy được vật (mặt nạ sau chỉ thấy cạnh vụn thì không che lý do có nghĩa hơn)."""
    cv2, np = CARD._cv()
    h, w = img.shape[:2]
    k = min(1.0, CROP_PX / max(h, w))
    small = cv2.resize(img, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    lab = cv2.cvtColor(cv2.GaussianBlur(small, (0, 0), 2), cv2.COLOR_BGR2LAB).astype('float32')
    edges = cv2.Canny(cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0), 50, 150) > 0
    kc = CARD._kc_background(small)
    reason = ''
    for mask in _face_na(small, kc):
        q, code = _review(mask, lab, edges, kc)
        if q is not None:
            return (q / k).astype('float32'), ''
        if not reason or reason == 'khong_thay':
            reason = code
    return None, reason or 'khong_thay'


def _flatten_page(img, q):
    """Nới q ra NOI quanh tâm (không quá khung ảnh), nắn phối cảnh về hình chữ nhật cỡ theo cạnh dài nhất mỗi chiều."""
    cv2, np = CARD._cv()
    h, w = img.shape[:2]
    top_left, top_right, bottom_right, bottom_left = q = _expand_quad(q, w, h)
    W = int(round(max(np.linalg.norm(top_right - top_left), np.linalg.norm(bottom_right - bottom_left))))
    H = int(round(max(np.linalg.norm(bottom_left - top_left), np.linalg.norm(bottom_right - top_right))))
    M = cv2.getPerspectiveTransform(q.astype('float32'), np.array([[0, 0], [W - 1, 0], [W - 1, H - 1], [0, H - 1]], 'float32'))
    return cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def paper_cut(jpeg):
    """bytes JPEG trang đã chuẩn hóa → {'anh': bytes JPEG (đã cắt, hoặc chính jpeg khi bỏ), 'ok': bool, 'ly_do': câu ngắn ('' khi cắt
    được), 'rong', 'cao' (0 khi bỏ)}. Cùng ảnh vào → cùng byte ra."""
    cv2, np = CARD._cv()
    if cv2 is None:
        return {'anh': jpeg, 'ok': False, 'ly_do': REASON['khong_cv'], 'rong': 0, 'cao': 0}
    img = CARD._explain(jpeg)
    if img is None:
        return {'anh': jpeg, 'ok': False, 'ly_do': REASON['khong_doc'], 'rong': 0, 'cao': 0}
    q, code = find_paper(img)
    if q is None:
        return {'anh': jpeg, 'ok': False, 'ly_do': REASON[code], 'rong': 0, 'cao': 0}
    cropped = _flatten_page(img, q)
    ok, buf = cv2.imencode('.jpg', cropped, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        return {'anh': jpeg, 'ok': False, 'ly_do': REASON['khong_doc'], 'rong': 0, 'cao': 0}
    return {'anh': buf.tobytes(), 'ok': True, 'ly_do': '', 'rong': int(cropped.shape[1]), 'cao': int(cropped.shape[0])}


def _expand_quad(q, w, h):
    """Nới tứ giác q ra NOI quanh tâm, không quá khung ảnh w × h."""
    _, np = CARD._cv()
    q = np.asarray(q, 'float64')
    center = q.mean(0)
    q = center + (q - center) * (1 + EXPAND)
    q[:, 0], q[:, 1] = np.clip(q[:, 0], 0, w - 1), np.clip(q[:, 1], 0, h - 1)
    return q


# ---------------------------------------------------------------- find_gcn: khung cuốn GCN cho root_from_measure (20/11/2026)
GCN_PX = 1000                  # dò trên ảnh thu về cạnh dài này
GCN_RATIO = 1.41               # tỉ lệ cuốn mở đôi / một trang (~ A4 ngang / dọc; ảnh thật 1,38–1,47)
GCN_COLOR_DIFF = 16.0               # chênh màu Lab hai phía cạnh để một điểm tính là mép thật
GCN_MIN_SCORE = 0.55            # khung tốt nhất dưới mức này: không chắc, không đặt góc (ảnh thật: khung đúng 0,62–0,97; ảnh màn hình
                               # laptop mờ 0,45)
GCN_NEAR_BEST = 0.75             # khung có điểm ≥ 75 % điểm cao nhất: lấy khung lớn nhất trong số đó (cả cuốn chứ không một trang)
GCN_MIN_SIDE = 0.45            # một cạnh có dưới 45 % điểm là mép thật: bỏ khung (lọc nhanh khung đoạn thẳng)
GCN_MIN_AREA = 0.08           # khung nhỏ hơn 8 % ảnh: không phải cuốn sổ
GCN_STEP = 2.0                 # bước lấy mẫu dọc cạnh (điểm ảnh, ảnh nhỏ)
GCN_END_TRIM = 0.06              # bỏ 6 % mỗi đầu cạnh khi đo (góc giấy quăn, sai số góc)
GCN_BRIGHT = 0.7                 # giấy: độ sáng ≥ 70 % phân vị 95 độ sáng ảnh, sắc độ ≤ GCN_CHROMA …
GCN_CHROMA = 30.0
GCN_RED = 22.0                  # … hoặc đỏ bìa: a* ≥ 22, L ≥ 50 (thang Lab của OpenCV)
GCN_SHADOW_BRIGHT = 0.4            # giấy trong bóng (điện thoại / người che đèn, 21/11/2026: L ~ 0,64 × phân vị 95, sắc độ ~ 28): sáng ≥ 40 %
GCN_SHADOW_CHROMA = 45.0            # phân vị 95, sắc độ ≤ 45 — chỉ tính là giấy ở phía TRONG một cạnh, khi sáng hơn cả hai điểm ngoài …
GCN_SHADOW_DIFF = 50.0          # … ít nhất GCN_SHADOW_DIFF (mặt bàn gỗ tối L ~ 10–50); phía ngoài vẫn xét theo _is_paper như cũ


def _is_paper(lab):
    """Mặt nạ điểm ảnh trông như giấy GCN: trắng / hồng nhạt đủ sáng so với chỗ sáng nhất ảnh, hoặc đỏ bìa. Mặt bàn gỗ, bàn phím laptop
    (L ~ 30–80 trên ~200 của giấy) không qua."""
    _, np = CARD._cv()
    L, a, b = lab[..., 0], lab[..., 1] - 128, lab[..., 2] - 128
    return (((L >= GCN_BRIGHT * np.percentile(L, 95)) & (np.hypot(a, b) <= GCN_CHROMA)) | ((a >= GCN_RED) & (L >= 50)))


def _shadow_paper(lab):
    """Mặt nạ điểm ảnh có thể là giấy nằm trong bóng: tối hơn ngưỡng _is_paper nhưng còn sáng (≥ GCN_SHADOW_BRIGHT phân vị 95), ít màu."""
    _, np = CARD._cv()
    L, a, b = lab[..., 0], lab[..., 1] - 128, lab[..., 2] - 128
    return (L >= GCN_SHADOW_BRIGHT * np.percentile(L, 95)) & (np.hypot(a, b) <= GCN_SHADOW_CHROMA)


class _EdgeMeter:
    """Đo mép giấy dọc pháp tuyến: điểm trong cách cạnh d px là giấy (hoặc giấy trong bóng — _shadow_paper — sáng hơn hẳn hai điểm
    ngoài), điểm ngoài không phải giấy, hai điểm chênh màu ≥ GCN_COLOR_DIFF."""

    def __init__(self, lab, paper, shadow=None):
        self.lab, self.paper = lab, paper
        self.inside_paper = paper if shadow is None else (paper | shadow)
        self.H, self.W = lab.shape[:2]
        self.d = max(5.0, 0.012 * min(self.H, self.W))

    def measure(self, P, N):
        """Điểm P (n × 2), pháp tuyến hướng vào giấy N → 4 mảng: mép thật, đo được (hai điểm trong ảnh), điểm ngoài trong ảnh, sát
        trong cạnh (2 px) là giấy."""
        _, np = CARD._cv()
        H, W = self.H, self.W
        inside, outside = np.rint(P + N * self.d).astype(int), np.rint(P - N * self.d).astype(int)
        vt = (inside[:, 0] >= 0) & (inside[:, 1] >= 0) & (inside[:, 0] < W) & (inside[:, 1] < H)
        vn = (outside[:, 0] >= 0) & (outside[:, 1] >= 0) & (outside[:, 0] < W) & (outside[:, 1] < H)
        hl = vt & vn
        # điểm ngoài thứ hai xa gấp 3: nền thật còn kéo dài, dòng chữ / vạch kẻ đậm trong trang thì hết ngay (lại là giấy)
        commune = np.rint(P - N * 3 * self.d).astype(int)
        commune[:, 0], commune[:, 1] = np.clip(commune[:, 0], 0, W - 1), np.clip(commune[:, 1], 0, H - 1)
        ok = np.zeros(len(P), bool)
        ti, ni, xi = inside[hl], outside[hl], commune[hl]
        Lt, Ln, Lx = (self.lab[v[:, 1], v[:, 0], 0] for v in (ti, ni, xi))
        inside_invalid_paper = self.paper[ti[:, 1], ti[:, 0]] | (self.inside_paper[ti[:, 1], ti[:, 0]]
                                                          & (Lt - Ln >= GCN_SHADOW_DIFF) & (Lt - Lx >= GCN_SHADOW_DIFF))
        ok[hl] = ((np.linalg.norm(self.lab[ti[:, 1], ti[:, 0]] - self.lab[ni[:, 1], ni[:, 0]], axis=1) >= GCN_COLOR_DIFF)
                  & inside_invalid_paper & ~self.paper[ni[:, 1], ni[:, 0]] & ~self.paper[xi[:, 1], xi[:, 0]])
        close = np.rint(P + N * 2).astype(int)
        close[:, 0], close[:, 1] = np.clip(close[:, 0], 0, W - 1), np.clip(close[:, 1], 0, H - 1)
        return ok, hl, vn, self.paper[close[:, 1], close[:, 0]]


def _side_value(count, real, valid, outside_in, near_paper):
    """Điểm một cạnh (tổng `so` mẫu): phần mẫu là mép thật; cạnh nằm dọc mép khung ảnh (dưới nửa số điểm ngoài còn trong ảnh) → None
    khi sát trong là giấy (tờ giấy tràn khung thật — không đo được, không tính), 0 khi không."""
    if count < 3:
        return 0.0
    if outside_in < 0.5 * count:
        return None if near_paper >= 0.8 * count else 0.0
    return float(real / max(valid, 1e-9))


class _EdgeLine:
    """Một đường thẳng (điểm o, hướng u) và tổng dồn các phép đo _EdgeMeter dọc nó mỗi GCN_STEP px, cả hai phía — đo một lần, mọi khung
    dùng đường này lấy điểm cạnh bằng vài phép trừ (hàng nghìn khung ghép từ đoạn thẳng mỗi ảnh)."""

    def __init__(self, meter, origin, direction):
        _, np = CARD._cv()
        self.origin, self.direction = np.asarray(origin, 'float64'), np.asarray(direction, 'float64')
        self.normal = np.array([-self.direction[1], self.direction[0]])
        t = np.arange(-np.hypot(meter.W, meter.H), np.hypot(meter.W, meter.H), GCN_STEP)
        P = self.origin[None] + self.direction[None] * t[:, None]
        m = (P[:, 0] >= -1) & (P[:, 0] <= meter.W) & (P[:, 1] >= -1) & (P[:, 1] <= meter.H)
        self.t0 = float(t[m][0]) if m.any() else 0.0
        self.sides = {s: np.concatenate([np.zeros((1, 4)), np.cumsum(np.stack(meter.measure(P[m], self.normal * s), 1), 0)]) for s in (1, -1)}

    def side(self, a, b, temp):
        """Điểm đoạn a → b của đường (giấy ở phía có điểm `tam`)."""
        _, np = CARD._cv()
        describe, notice = sorted(((a - self.origin) @ self.direction, (b - self.origin) @ self.direction))
        L = notice - describe
        c = self.sides[1 if (temp - self.origin) @ self.normal > 0 else -1]
        i0 = int(np.clip(np.ceil((describe + GCN_END_TRIM * L - self.t0) / GCN_STEP), 0, len(c) - 1))
        i1 = int(np.clip(np.floor((notice - GCN_END_TRIM * L - self.t0) / GCN_STEP) + 1, i0, len(c) - 1))
        return _side_value(i1 - i0, *(c[i1] - c[i0]))


def _quad_sides(meter, q):
    """Điểm 4 cạnh của một tứ giác bất kỳ (khung theo vùng màu)."""
    _, np = CARD._cv()
    center = q.mean(0)
    values = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        L = float(np.linalg.norm(b - a))
        if L < 1:
            values.append(0.0)
            continue
        D = (b - a) / L
        N = np.array([-D[1], D[0]])
        if (center - (a + b) / 2) @ N < 0:
            N = -N
        t = np.arange(GCN_END_TRIM * L, (1 - GCN_END_TRIM) * L, GCN_STEP)
        values.append(_side_value(len(t), *(x.sum() for x in meter.measure(a[None] + D[None] * t[:, None], N))))
    return values


def _quad_score(sides, q, W, H):
    """Điểm 4 cạnh `e` của tứ giác q → (điểm 0–1, 4 góc xếp vòng) hoặc (0, None). Điểm = trung bình × √(cạnh kém nhất) của các cạnh
    đo được × đủ lớn × 0,92 mỗi cạnh dọc mép khung × gần tỉ lệ GCN_RATIO (khử phối cảnh; tràn khung thì phần thấy được không giữ tỉ
    lệ — chỉ chặn tỉ lệ vô lý). Cần ít nhất hai cạnh đo được (ba / bốn cạnh dọc mép khung: không có gì để cắt)."""
    cv2, np = CARD._cv()
    measured = [x for x in sides if x is not None]
    if len(measured) < 2:
        return 0.0, None
    area = cv2.contourArea(q.astype('float32'))
    if area < GCN_MIN_AREA * W * H:
        return 0.0, None
    score = np.mean(measured) * min(measured) ** 0.5 * min(1.0, area / (0.2 * W * H)) * 0.92 ** (4 - len(measured))
    if score < 0.25:
        return 0.0, None
    ordered = CARD._arrange_vong(q)
    ratio = CARD._ratio_that(ordered, W, H)
    ratio = max(ratio, 1 / ratio)
    if len(measured) == 4:
        if not 1.12 < ratio < 1.9:
            return 0.0, None
        score *= np.exp(-abs(np.log(ratio / GCN_RATIO)) * 2.5)
    elif not 1.0 <= ratio < 2.6:
        return 0.0, None
    return float(score), ordered


def _region_quads(small, lab):
    """Khung theo vùng màu: đường viền lớn của vùng sáng (ba ngưỡng quanh Otsu), có / không kèm vùng đỏ bìa, có / không mở hình thái
    nhân lớn (cắt chỗ dính hẹp với tờ giấy khác) → tứ giác approxPolyDP của đường viền, của bao lồi và hình chữ nhật nhỏ nhất bao quanh."""
    cv2, np = CARD._cv()
    H, W = small.shape[:2]
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (7, 7), 0)
    otsu, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    red = (lab[..., 1] - 128 > GCN_RED) & (lab[..., 0] > 60)
    big_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(9, int(0.04 * max(H, W)) | 1),) * 2)
    for t in (0.8 * otsu, otsu, 1.15 * otsu):
        for base in (gray > t, (gray > t) | red):
            mask = cv2.morphologyEx(base.astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
            for opened in (mask, cv2.morphologyEx(mask, cv2.MORPH_OPEN, big_kernel)):
                contours, _ = cv2.findContours(opened, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for c in sorted(contours, key=cv2.contourArea, reverse=True)[:3]:
                    if cv2.contourArea(c) < GCN_MIN_AREA * H * W:
                        break
                    perimeter = cv2.arcLength(c, True)
                    for source in (c, cv2.convexHull(c)):
                        for e in (0.01, 0.02, 0.03, 0.05, 0.08):
                            approx = cv2.approxPolyDP(source, e * perimeter, True)
                            if len(approx) == 4 and cv2.isContourConvex(approx):
                                yield approx.reshape(-1, 2).astype('float64')
                                break
                    yield cv2.boxPoints(cv2.minAreaRect(c)).astype('float64')


def _line_quads(small, do):
    """Khung ghép từ đường thẳng (đoạn LSD gom lại — cccd._gather_path — và bốn mép khung ảnh): hai cặp đường gần song song (lệch ≤ 20°,
    cách nhau ≥ 25 % cạnh ngắn ảnh) cắt nhau ≥ 60° → (4 góc, điểm 4 cạnh); bỏ sớm khi một cạnh dưới GCN_MIN_SIDE."""
    cv2, np = CARD._cv()
    H, W = small.shape[:2]
    d = CARD._segment_month(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), 0.02 * max(H, W))
    items = [_EdgeLine(do, x[0], x[1]) for x in (CARD._gather_path(d, kc_tol=4.0, maximum=30) if len(d) else []) if x[3] >= 0.08 * min(H, W)]
    items += [_EdgeLine(do, o, u) for o, u in (((0, 0), (1, 0)), ((0, H - 1), (1, 0)), ((0, 0), (0, 1)), ((W - 1, 0), (0, 1)))]
    direction = [np.arctan2(x.direction[1], x.direction[0]) % np.pi for x in items]
    level = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            dg = abs(direction[i] - direction[j])
            if min(dg, np.pi - dg) <= np.radians(20) and abs((items[j].origin - items[i].origin) @ items[i].normal) >= 0.25 * min(H, W):
                u = items[i].direction + items[j].direction * np.sign(items[i].direction @ items[j].direction)
                level.append((i, j, np.arctan2(u[1], u[0]) % np.pi))
    time = [(x.origin, x.direction) for x in items]
    for x, (i, j, g1) in enumerate(level):
        for p, q, g2 in level[x + 1:]:
            dg = abs(g1 - g2)
            if len({i, j, p, q}) < 4 or min(dg, np.pi - dg) < np.radians(60):
                continue
            c = [CARD._handover(time[i], time[p]), CARD._handover(time[p], time[j]), CARD._handover(time[j], time[q]), CARD._handover(time[q], time[i])]
            if any(v is None for v in c):
                continue
            c = np.array(c)
            if (c < [-0.02 * W, -0.02 * H]).any() or (c > [1.02 * W, 1.02 * H]).any() or not cv2.isContourConvex(c.astype('float32')):
                continue
            temp, e = c.mean(0), []
            for k, l in enumerate((p, j, q, i)):
                v = items[l].side(c[k], c[(k + 1) % 4], temp)
                if v is not None and v < GCN_MIN_SIDE:
                    break
                e.append(v)
            else:
                yield np.clip(c, 0, [W - 1, H - 1]), e


def find_gcn(img):
    """Ảnh BGR → 4 góc cuốn GCN / tờ giấy trên ảnh gốc (float64, xếp vòng trên-trái → dưới-trái) hoặc None khi không chắc. Mọi khung
    ứng viên (_region_quads, _line_quads) chấm theo _quad_score; trong các khung ≥ GCN_NEAR_BEST điểm cao nhất lấy khung lớn nhất (cuốn mở
    đôi: cả hai trang / trang trắng + bìa đỏ, không lấy một trang); khung đó dưới GCN_MIN_SCORE thì không đặt góc."""
    cv2, np = CARD._cv()
    h, w = img.shape[:2]
    k = min(1.0, GCN_PX / max(h, w))
    small = cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else img
    H, W = small.shape[:2]
    lab = cv2.cvtColor(cv2.GaussianBlur(small, (0, 0), 2), cv2.COLOR_BGR2LAB).astype('float32')
    meter = _EdgeMeter(lab, _is_paper(lab), _shadow_paper(lab))
    candidates = [_quad_score(_quad_sides(meter, q), q, W, H) for q in _region_quads(small, lab)]
    candidates += [_quad_score(e, q, W, H) for q, e in _line_quads(small, meter)]
    candidates = [x for x in candidates if x[0] > 0]
    if not candidates:
        return None
    best = max(score for score, _ in candidates)
    score, q = max((x for x in candidates if x[0] >= GCN_NEAR_BEST * best), key=lambda x: cv2.contourArea(x[1].astype('float32')))
    return q / k if score >= GCN_MIN_SCORE else None


def _card_kin_frame(img):
    """Ảnh GT đã cắt sẵn theo thẻ nhưng còn lề trắng (21/11/2026: PDF CamScanner nhập từ Drive — thẻ kín bề ngang trang, dưới có dải
    trắng "Được quét bằng CamScanner", thẻ thường bị kéo giãn cho vừa trang, nên ảnh không ra tỉ lệ thẻ): bỏ các hàng / cột lề trắng từ
    bốn mép vào; phần còn lại gần tỉ lệ thẻ (CARD_FILL_RATIO_TOL), phủ ≥ CARD_FILL cạnh dài ảnh theo chiều của nó và có lề (dưới FILL_MAX_AREA diện
    tích) → 4 góc phần đó (điểm ảnh, trên-trái theo chiều kim đồng hồ), không thì None. Ảnh như vậy mà đưa cccd.find_card thì nó bắt nhầm
    khung trong lòng thẻ (quanh ảnh chân dung, khối chữ): 250 trang GT nhập từ Drive 18–20/11/2026 bị cắt mất nửa thẻ."""
    cv2, np = CARD._cv()
    h, w = img.shape[:2]
    k = min(1.0, FILL_PX / max(h, w))
    small = cv2.resize(img, (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    white = (hsv[..., 2] >= WHITE_V) & (hsv[..., 1] <= WHITE_S)

    def _margin(ti):
        """(đầu, cuối) của dãy tỉ lệ trắng `ti` sau khi bỏ các phần tử lề trắng hai đầu; None khi trắng hết."""
        remaining = np.flatnonzero(ti < WHITE_MARGIN_RATIO)
        return (int(remaining[0]), int(remaining[-1]) + 1) if remaining.size else None

    rows = _margin(white.mean(1))
    cols = None if rows is None else _margin(white[rows[0]:rows[1]].mean(0))
    if cols is None:
        return None
    H, W = white.shape
    bw, bh = cols[1] - cols[0], rows[1] - rows[0]
    if abs(max(bw, bh) / min(bw, bh) / CARD.RATIO_CARD - 1) >= CARD_FILL_RATIO_TOL or (bw < CARD_FILL * W if bw >= bh else bh < CARD_FILL * H) \
            or bw * bh >= FILL_MAX_AREA * W * H:
        return None
    q = np.float32([[cols[0], rows[0]], [cols[1], rows[0]], [cols[1], rows[1]], [cols[0], rows[1]]]) / k
    return np.clip(q, 0, [w - 1, h - 1]).astype('float32')


def root_from_measure(jpeg, kind):
    """Máy chủ trung tâm tự dò 4 góc khi nhận trang (19/11/2026, trung_tam/tiep_nhan.nhan_trang): bytes JPEG đã chuẩn hóa → góc
    [[x, y] × 4] 0–1 theo chính ảnh (khuôn của Chỉnh 4 góc — may_chu/nan.py: ảnh gốc giữ nguyên, nắn lúc xem / ghép PDF, "Lấy lại ảnh
    gốc" bỏ) hoặc None khi không chắc. GCN: cuốn sổ / tờ giấy (find_gcn, nới NOI); GT: tấm thẻ (cccd.find_card — cùng cách tìm thẻ CCCD
    của đơn). Tờ giấy chạm một / hai mép khung vẫn nhận (cuốn GCN mở đôi kín bề cao ảnh), ba / bốn mép thì không. Không đặt góc cho ảnh
    điện thoại đã cắt sẵn: khung phủ ≥ AUTO_MAX_AREA ảnh, ảnh GT đã đúng tỉ lệ thẻ. Ảnh GT đã cắt theo thẻ còn lề trắng (_card_kin_frame)
    thì góc là phần trong lề, không dò thẻ."""
    cv2, np = CARD._cv()
    img = CARD._explain(jpeg) if cv2 is not None else None
    if img is None:
        return None
    h, w = img.shape[:2]
    if kind == 'GT':
        if abs(max(w, h) / min(w, h) / CARD.RATIO_CARD - 1) < CARD_RATIO_TOL:
            return None
        q = _card_kin_frame(img)
        max_area = 1.0
        if q is None:
            q, _ = CARD.find_card(img)
            max_area = AUTO_MAX_AREA
    else:
        q = find_gcn(img)
        q = None if q is None else _expand_quad(q, w, h)
        max_area = AUTO_MAX_AREA
    if q is None:
        return None
    try:
        corners = FLATTEN.check_root([[float(x) / (w - 1), float(y) / (h - 1)] for x, y in q])
    except ValueError:
        return None
    return None if FLATTEN.area(corners) >= max_area else corners


def name_root(name):
    """'GCN 1.jpg' → 'GCN 1.goc.jpg' (ảnh gốc trước khi cắt, cạnh ảnh đã cắt)."""
    return name[:-4] + '.goc.jpg' if name.lower().endswith('.jpg') else name + '.goc.jpg'


def cut_page(jpeg, kind, width, height):
    """Cho kho_tam.add_page: config.SERVER_PAPER_CUT bật và trang GCN → (jpeg đã cắt hoặc nguyên, rộng, cao, {'ok', 'ly_do'});
    tắt / trang GT → (jpeg, rong, cao, None). Lỗi bất ngờ không làm hỏng việc nhận trang: giữ ảnh nguyên, ghi nhật ký máy chủ."""
    if not getattr(config, 'SERVER_PAPER_CUT', False) or str(kind).upper() != 'GCN':
        return jpeg, width, height, None
    try:
        result = paper_cut(jpeg)
    except Exception as error:
        print(f'[tiếp nhận] không cắt được theo giấy: {error!r}', file=sys.stderr)
        return jpeg, width, height, {'ok': False, 'ly_do': 'lỗi khi cắt'}
    if not result['ok']:
        return jpeg, width, height, {'ok': False, 'ly_do': result['ly_do']}
    return result['anh'], result['rong'], result['cao'], {'ok': True, 'ly_do': ''}
