"""Cắt theo tờ giấy cho trang GCN chụp từ điện thoại (13/11/2026, mục 13 kế hoạch tiếp nhận giai đoạn 2 — TẮT mặc định,
config.MAY_CHU_CAT_GIAY): tìm tứ giác lớn nhất trên ảnh, kiểm đó đúng là mép tờ giấy, nắn phối cảnh, nới 1,5 % ra ngoài cho khỏi lẹm chữ.

Bỏ (giữ nguyên toàn ảnh, ghi lý do) khi không chắc — cắt sai mất chữ còn tệ hơn để thừa nền:
  - không thấy vật nào ≥ DIEN_TICH_MIN diện tích ảnh;
  - có từ hai vật cỡ tương đương (vật thứ hai ≥ TUONG_DUONG × vật lớn nhất) — không biết tờ nào;
  - vật lớn nhất không ra tứ giác, tứ giác không lồi;
  - tứ giác chạm mép khung ảnh (tờ giấy bị cắt sẵn hay đầy khung — không có gì để cắt);
  - mép không thật: so màu hai phía từng điểm trên bốn cạnh, dưới NGUONG_MEP số điểm chênh rõ (hình chữ nhật in bên trong tờ,
    bóng đổ, mặt bàn cùng màu giấy).

Tìm vật trên ảnh thu về CAT_PX bằng ba mặt nạ lần lượt (giấy sáng hơn nền — Otsu độ sáng; khác màu dải mép ảnh; cạnh Canny), mặt nạ
đầu tiên cho tứ giác qua mọi phép kiểm thì dùng. Hàm thu nhỏ / khác màu nền / cạnh / xếp góc dùng lại của cccd.py (cắt thẻ CCCD).
Chỉ cắt trang GCN — GT (thẻ nhỏ trên nền) để nguyên. Ảnh gốc giữ cạnh ảnh đã cắt (`GCN <n>.goc.jpg`, kho_tam.them_trang).

Máy chủ trung tâm tự dò 4 góc khi nhận trang (goc_tu_do) dùng cách khác — tim_gcn (20/11/2026), học từ cách tìm thẻ CCCD (cccd.tim_the):
sinh nhiều khung ứng viên (đường viền của vùng sáng / vùng sáng + đỏ bìa ở ba ngưỡng, có và không cắt chỗ dính hẹp; tứ giác ghép từ
đoạn thẳng LSD và bốn mép khung ảnh), chấm điểm từng khung theo mép thật (dọc mỗi cạnh: phía trong là giấy, phía ngoài không phải
giấy và chênh màu rõ), tỉ lệ cuốn sổ / trang ~ 1,41 sau khi khử phối cảnh, đủ lớn; trong các khung gần điểm cao nhất lấy khung lớn nhất
(cả cuốn mở đôi chứ không một trang, kể cả bìa đỏ). Ảnh thật 20/11/2026: cách cũ (tim_giay — một vật lớn nhất, hỏng một phép là bỏ)
chỉ 4/14 trang GCN ra góc; giấy viết tay cạnh cuốn sổ dính vào mặt nạ kéo một góc ra tận góc khung ảnh, sổ bìa đỏ chỉ bắt được nửa
trang trắng, sổ đặt trên bàn phím laptop."""

import sys

import config
from may_chu import cccd as THE
from may_chu import nan as NAN

CAT_PX = 1000                   # tìm khung trên ảnh thu về cạnh dài này
DIEN_TICH_MIN = 0.04            # vật nhỏ hơn 4 % diện tích ảnh: không phải tờ giấy
TUONG_DUONG = 0.5               # vật thứ hai ≥ 50 % vật lớn nhất: hai vật tương đương, không biết cắt tờ nào
SAT_MEP = 0.005                 # góc / đường viền cách mép khung dưới 0,5 % cạnh dài: chạm mép khung
DAC = 0.85                      # diện tích đường viền / diện tích tứ giác dưới mức này: vật không ra tứ giác
NGUONG_MEP = 0.6                # phần điểm trên bốn cạnh có màu hai phía chênh rõ, dưới mức này: mép không thật …
NGUONG_MEP_CANH = 0.4           # … hay một cạnh dưới mức này (khối chữ trên tờ giấy cùng màu nền: cạnh trên / dưới chạm dòng chữ thì
                                # chênh hết, hai cạnh bên chỉ ~1/3)
CHENH_MAU = 18.0                # chênh màu Lab (thang 0–255 của OpenCV) giữa hai phía cạnh để tính là chênh rõ
DIEM_MOI_CANH = 24
DAI_NGOAI = 0.03                # _con_ngoai bỏ dải 3 % cạnh dài quanh tứ giác (mép giấy, bóng đổ)
TI_NGOAI = 0.15                 # ngoài tứ giác còn nét cạnh ≥ 15 % mật độ bên trong …
NGUONG_NEN = 25                 # khác màu dải mép ảnh (Lab, cccd._kc_nen) quá mức này: không phải nền
VAT_NGOAI = 0.15                # ngoài tứ giác ≥ 15 % khác màu nền: còn vật / trang khác ngoài khung
MAT_DO_NGOAI = 0.005           # … và ≥ 0,5 % điểm ảnh: còn chữ / giấy ngoài khung (trang quét mở đôi đo 13/11/2026: 1 %)
NOI = 0.015                    # nới tứ giác 1,5 % ra ngoài trước khi nắn
TU_DO_TOI_DA = 0.9             # goc_tu_do: khung phủ ≥ 90 % ảnh — ảnh đã cắt sẵn (app cắt theo giấy), không đặt góc
LECH_TI_LE_THE = 0.04          # goc_tu_do: ảnh GT lệch tỉ lệ thẻ 85,6 : 54 dưới 4 % — app đã cắt thẻ, không dò lại
KIN_PX = 600                   # _the_kin_khung: đo lề trắng trên ảnh thu về cạnh dài này
LE_TRANG = 0.9                 # hàng / cột có ≥ 90 % điểm trắng là lề trắng (kể cả dòng chữ nhỏ "Được quét bằng CamScanner")
TRANG_V, TRANG_S = 215, 40     # điểm trắng: sáng (HSV V) ≥ 215 và ít màu (S) ≤ 40
THE_KIN = 0.9                  # phần trong lề trắng phủ ≥ 90 % cạnh dài ảnh (theo chiều thẻ nằm): ảnh đã cắt sẵn theo thẻ
LECH_THE_KIN = 0.25            # … và lệch tỉ lệ thẻ dưới 25 % — PDF CamScanner hay kéo giãn thẻ cho vừa trang (đo 21/11/2026: −13 … +22 %;
                               # hai mặt thẻ chồng nhau trên một trang −27 %)
KIN_TOI_DA = 0.985             # lề trắng dưới 1,5 % diện tích: không phải trang quét có lề (ảnh chụp trên nền tối) — dò thẻ như cũ

LY_DO = {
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


def _mat_na(nho, kc):
    """Các mặt nạ ứng viên (uint8 0/255) theo thứ tự thử; kc = khoảng cách màu tới nền (cccd._kc_nen)."""
    cv2, np = THE._cv()
    xam = cv2.GaussianBlur(cv2.cvtColor(nho, cv2.COLOR_BGR2GRAY), (7, 7), 0)
    _, sang = cv2.threshold(xam, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    sang = cv2.morphologyEx(sang, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    yield cv2.morphologyEx(sang, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    yield THE._mat_na_nguong(kc, NGUONG_NEN)
    yield THE._mat_na_canh(nho)


def _tu_giac(c):
    """Đường viền → (4 góc float64 đã xếp vòng, mã lý do '') hoặc (None, mã lý do)."""
    cv2, np = THE._cv()
    chu_vi = cv2.arcLength(c, True)
    for e in (0.01, 0.02, 0.03, 0.04, 0.05):
        g = cv2.approxPolyDP(c, e * chu_vi, True)
        if len(g) == 4:
            if not cv2.isContourConvex(g):
                return None, 'khong_loi'
            if cv2.contourArea(c) < DAC * cv2.contourArea(g):
                return None, 'khong_tu_giac'
            return THE._xep_vong(g.reshape(-1, 2)), ''
    return None, 'khong_tu_giac'


def _ti_le_chenh(lab, q):
    """Phần điểm trên từng cạnh của q (4 số 0–1) có màu (Lab đã làm mờ) phía trong và phía ngoài chênh ≥ CHENH_MAU. Điểm đo rơi ra
    ngoài ảnh tính là không chênh."""
    _, np = THE._cv()
    h, w = lab.shape[:2]
    tam = q.mean(0)
    dai_c = [float(np.linalg.norm(q[(i + 1) % 4] - q[i])) for i in range(4)]
    d = max(4.0, 0.02 * min(dai_c))
    t = np.linspace(0.1, 0.9, DIEM_MOI_CANH)
    ra = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        D = (b - a) / max(dai_c[i], 1e-9)
        N = np.array([-D[1], D[0]])
        if ((a + b) / 2 - tam) @ N < 0:
            N = -N
        P = a[None] + (b - a)[None] * t[:, None]
        trong, ngoai = np.rint(P - N * d).astype(int), np.rint(P + N * d).astype(int)
        hop_le = ((trong >= 0) & (ngoai >= 0)).all(1) & (trong[:, 0] < w) & (ngoai[:, 0] < w) & (trong[:, 1] < h) & (ngoai[:, 1] < h)
        trong, ngoai = trong[hop_le], ngoai[hop_le]
        kc = np.linalg.norm(lab[trong[:, 1], trong[:, 0]] - lab[ngoai[:, 1], ngoai[:, 0]], axis=1)
        ra.append(int((kc >= CHENH_MAU).sum()) / DIEM_MOI_CANH)
    return ra


def _con_ngoai(canh, kc, q):
    """Ngoài tứ giác (trừ dải DAI_NGOAI quanh nó) chưa phải chỉ có nền: còn nhiều nét cạnh — chữ, khung bảng của trang khác (mật độ
    cạnh Canny ngoài ≥ TI_NGOAI × mật độ trong và ≥ MAT_DO_NGOAI), hay một mảng khác màu nền (≥ VAT_NGOAI phần ngoài khác màu dải mép
    ảnh quá NGUONG_NEN). Bắt trang GCN mở đôi mà chỉ một trang tách được khỏi nền (bìa đỏ trên nền sáng, trang chữ trắng trên nền
    tối), hay khung bảng in bên trong tờ giấy."""
    cv2, np = THE._cv()
    h, w = canh.shape
    m = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(m, np.rint(q).astype(np.int32), 1)
    k = np.ones((2 * int(DAI_NGOAI * max(h, w)) + 1,) * 2, np.uint8)
    trong, ngoai = cv2.erode(m, k) > 0, cv2.dilate(m, k) == 0
    if ngoai.sum() < 0.05 * h * w or not trong.any():
        return False
    if float((kc[ngoai] > NGUONG_NEN).mean()) >= VAT_NGOAI:
        return True
    mat_ngoai, mat_trong = float(canh[ngoai].mean()), float(canh[trong].mean())
    return mat_ngoai >= MAT_DO_NGOAI and mat_ngoai >= TI_NGOAI * mat_trong


def _xet(mat_na, lab, canh, kc):
    """Một mặt nạ → (4 góc trên ảnh nhỏ, '') hoặc (None, mã lý do)."""
    cv2, np = THE._cv()
    h, w = mat_na.shape
    dien_tich = float(h * w)
    vien, _ = cv2.findContours(mat_na, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    vat = sorted((c for c in vien if cv2.contourArea(c) >= DIEN_TICH_MIN * dien_tich), key=cv2.contourArea, reverse=True)
    if not vat:
        return None, 'khong_thay'
    if len(vat) >= 2 and cv2.contourArea(vat[1]) >= TUONG_DUONG * cv2.contourArea(vat[0]):
        return None, 'hai_vat'
    le = SAT_MEP * max(h, w)
    x, y, bw, bh = cv2.boundingRect(vat[0])
    cham = sum((x <= le, y <= le, x + bw >= w - 1 - le, y + bh >= h - 1 - le))
    if cham:
        return None, 'cham_mep'
    q, ly_do = _tu_giac(vat[0])
    if q is None:
        return None, ly_do
    chenh = _ti_le_chenh(lab, q)
    if sum(chenh) / 4 < NGUONG_MEP or min(chenh) < NGUONG_MEP_CANH:
        return None, 'mep_mo'
    if _con_ngoai(canh, kc, q):
        return None, 'con_ngoai'
    return q, ''


def tim_giay(img):
    """Ảnh BGR → (4 góc tờ giấy trên ảnh gốc, float32, xếp vòng trên-trái → dưới-trái; '') hoặc (None, mã lý do — LY_DO). Lý do trả
    về là của mặt nạ đầu tiên thấy được vật (mặt nạ sau chỉ thấy cạnh vụn thì không che lý do có nghĩa hơn)."""
    cv2, np = THE._cv()
    h, w = img.shape[:2]
    k = min(1.0, CAT_PX / max(h, w))
    nho = cv2.resize(img, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    lab = cv2.cvtColor(cv2.GaussianBlur(nho, (0, 0), 2), cv2.COLOR_BGR2LAB).astype('float32')
    canh = cv2.Canny(cv2.GaussianBlur(cv2.cvtColor(nho, cv2.COLOR_BGR2GRAY), (5, 5), 0), 50, 150) > 0
    kc = THE._kc_nen(nho)
    ly_do = ''
    for m in _mat_na(nho, kc):
        q, ld = _xet(m, lab, canh, kc)
        if q is not None:
            return (q / k).astype('float32'), ''
        if not ly_do or ly_do == 'khong_thay':
            ly_do = ld
    return None, ly_do or 'khong_thay'


def _nan(img, q):
    """Nới q ra NOI quanh tâm (không quá khung ảnh), nắn phối cảnh về hình chữ nhật cỡ theo cạnh dài nhất mỗi chiều."""
    cv2, np = THE._cv()
    h, w = img.shape[:2]
    tl, tr, br, bl = q = _noi(q, w, h)
    W = int(round(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))))
    H = int(round(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))))
    M = cv2.getPerspectiveTransform(q.astype('float32'), np.array([[0, 0], [W - 1, 0], [W - 1, H - 1], [0, H - 1]], 'float32'))
    return cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def cat_giay(jpeg):
    """bytes JPEG trang đã chuẩn hóa → {'anh': bytes JPEG (đã cắt, hoặc chính jpeg khi bỏ), 'ok': bool, 'ly_do': câu ngắn ('' khi cắt
    được), 'rong', 'cao' (0 khi bỏ)}. Cùng ảnh vào → cùng byte ra."""
    cv2, np = THE._cv()
    if cv2 is None:
        return {'anh': jpeg, 'ok': False, 'ly_do': LY_DO['khong_cv'], 'rong': 0, 'cao': 0}
    img = THE._giai(jpeg)
    if img is None:
        return {'anh': jpeg, 'ok': False, 'ly_do': LY_DO['khong_doc'], 'rong': 0, 'cao': 0}
    q, ma = tim_giay(img)
    if q is None:
        return {'anh': jpeg, 'ok': False, 'ly_do': LY_DO[ma], 'rong': 0, 'cao': 0}
    ra = _nan(img, q)
    ok, buf = cv2.imencode('.jpg', ra, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        return {'anh': jpeg, 'ok': False, 'ly_do': LY_DO['khong_doc'], 'rong': 0, 'cao': 0}
    return {'anh': buf.tobytes(), 'ok': True, 'ly_do': '', 'rong': int(ra.shape[1]), 'cao': int(ra.shape[0])}


def _noi(q, w, h):
    """Nới tứ giác q ra NOI quanh tâm, không quá khung ảnh w × h."""
    _, np = THE._cv()
    q = np.asarray(q, 'float64')
    tam = q.mean(0)
    q = tam + (q - tam) * (1 + NOI)
    q[:, 0], q[:, 1] = np.clip(q[:, 0], 0, w - 1), np.clip(q[:, 1], 0, h - 1)
    return q


# ---------------------------------------------------------------- tim_gcn: khung cuốn GCN cho goc_tu_do (20/11/2026)
GCN_PX = 1000                  # dò trên ảnh thu về cạnh dài này
GCN_TY_LE = 1.41               # tỉ lệ cuốn mở đôi / một trang (~ A4 ngang / dọc; ảnh thật 1,38–1,47)
GCN_CHENH = 16.0               # chênh màu Lab hai phía cạnh để một điểm tính là mép thật
GCN_DIEM_MIN = 0.55            # khung tốt nhất dưới mức này: không chắc, không đặt góc (ảnh thật: khung đúng 0,62–0,97; ảnh màn hình
                               # laptop mờ 0,45)
GCN_GAN_TOT = 0.75             # khung có điểm ≥ 75 % điểm cao nhất: lấy khung lớn nhất trong số đó (cả cuốn chứ không một trang)
GCN_CANH_MIN = 0.45            # một cạnh có dưới 45 % điểm là mép thật: bỏ khung (lọc nhanh khung đoạn thẳng)
GCN_DIEN_TICH = 0.08           # khung nhỏ hơn 8 % ảnh: không phải cuốn sổ
GCN_BUOC = 2.0                 # bước lấy mẫu dọc cạnh (điểm ảnh, ảnh nhỏ)
GCN_BO_DAU = 0.06              # bỏ 6 % mỗi đầu cạnh khi đo (góc giấy quăn, sai số góc)
GCN_SANG = 0.7                 # giấy: độ sáng ≥ 70 % phân vị 95 độ sáng ảnh, sắc độ ≤ GCN_SAC …
GCN_SAC = 30.0
GCN_DO = 22.0                  # … hoặc đỏ bìa: a* ≥ 22, L ≥ 50 (thang Lab của OpenCV)
GCN_BONG_SANG = 0.4            # giấy trong bóng (điện thoại / người che đèn, 21/11/2026: L ~ 0,64 × phân vị 95, sắc độ ~ 28): sáng ≥ 40 %
GCN_BONG_SAC = 45.0            # phân vị 95, sắc độ ≤ 45 — chỉ tính là giấy ở phía TRONG một cạnh, khi sáng hơn cả hai điểm ngoài …
GCN_BONG_CHENH = 50.0          # … ít nhất GCN_BONG_CHENH (mặt bàn gỗ tối L ~ 10–50); phía ngoài vẫn xét theo _la_giay như cũ


def _la_giay(lab):
    """Mặt nạ điểm ảnh trông như giấy GCN: trắng / hồng nhạt đủ sáng so với chỗ sáng nhất ảnh, hoặc đỏ bìa. Mặt bàn gỗ, bàn phím laptop
    (L ~ 30–80 trên ~200 của giấy) không qua."""
    _, np = THE._cv()
    L, a, b = lab[..., 0], lab[..., 1] - 128, lab[..., 2] - 128
    return (((L >= GCN_SANG * np.percentile(L, 95)) & (np.hypot(a, b) <= GCN_SAC)) | ((a >= GCN_DO) & (L >= 50)))


def _bong_giay(lab):
    """Mặt nạ điểm ảnh có thể là giấy nằm trong bóng: tối hơn ngưỡng _la_giay nhưng còn sáng (≥ GCN_BONG_SANG phân vị 95), ít màu."""
    _, np = THE._cv()
    L, a, b = lab[..., 0], lab[..., 1] - 128, lab[..., 2] - 128
    return (L >= GCN_BONG_SANG * np.percentile(L, 95)) & (np.hypot(a, b) <= GCN_BONG_SAC)


class _DoMep:
    """Đo mép giấy dọc pháp tuyến: điểm trong cách cạnh d px là giấy (hoặc giấy trong bóng — _bong_giay — sáng hơn hẳn hai điểm
    ngoài), điểm ngoài không phải giấy, hai điểm chênh màu ≥ GCN_CHENH."""

    def __init__(self, lab, giay, bong=None):
        self.lab, self.giay = lab, giay
        self.trong_giay = giay if bong is None else (giay | bong)
        self.H, self.W = lab.shape[:2]
        self.d = max(5.0, 0.012 * min(self.H, self.W))

    def mau(self, P, N):
        """Điểm P (n × 2), pháp tuyến hướng vào giấy N → 4 mảng: mép thật, đo được (hai điểm trong ảnh), điểm ngoài trong ảnh, sát
        trong cạnh (2 px) là giấy."""
        _, np = THE._cv()
        H, W = self.H, self.W
        trong, ngoai = np.rint(P + N * self.d).astype(int), np.rint(P - N * self.d).astype(int)
        vt = (trong[:, 0] >= 0) & (trong[:, 1] >= 0) & (trong[:, 0] < W) & (trong[:, 1] < H)
        vn = (ngoai[:, 0] >= 0) & (ngoai[:, 1] >= 0) & (ngoai[:, 0] < W) & (ngoai[:, 1] < H)
        hl = vt & vn
        # điểm ngoài thứ hai xa gấp 3: nền thật còn kéo dài, dòng chữ / vạch kẻ đậm trong trang thì hết ngay (lại là giấy)
        xa = np.rint(P - N * 3 * self.d).astype(int)
        xa[:, 0], xa[:, 1] = np.clip(xa[:, 0], 0, W - 1), np.clip(xa[:, 1], 0, H - 1)
        ok = np.zeros(len(P), bool)
        ti, ni, xi = trong[hl], ngoai[hl], xa[hl]
        Lt, Ln, Lx = (self.lab[v[:, 1], v[:, 0], 0] for v in (ti, ni, xi))
        trong_la_giay = self.giay[ti[:, 1], ti[:, 0]] | (self.trong_giay[ti[:, 1], ti[:, 0]]
                                                          & (Lt - Ln >= GCN_BONG_CHENH) & (Lt - Lx >= GCN_BONG_CHENH))
        ok[hl] = ((np.linalg.norm(self.lab[ti[:, 1], ti[:, 0]] - self.lab[ni[:, 1], ni[:, 0]], axis=1) >= GCN_CHENH)
                  & trong_la_giay & ~self.giay[ni[:, 1], ni[:, 0]] & ~self.giay[xi[:, 1], xi[:, 0]])
        sat = np.rint(P + N * 2).astype(int)
        sat[:, 0], sat[:, 1] = np.clip(sat[:, 0], 0, W - 1), np.clip(sat[:, 1], 0, H - 1)
        return ok, hl, vn, self.giay[sat[:, 1], sat[:, 0]]


def _gia_tri_canh(so, ok, hl, vn, sat):
    """Điểm một cạnh (tổng `so` mẫu): phần mẫu là mép thật; cạnh nằm dọc mép khung ảnh (dưới nửa số điểm ngoài còn trong ảnh) → None
    khi sát trong là giấy (tờ giấy tràn khung thật — không đo được, không tính), 0 khi không."""
    if so < 3:
        return 0.0
    if vn < 0.5 * so:
        return None if sat >= 0.8 * so else 0.0
    return float(ok / max(hl, 1e-9))


class _DuongMep:
    """Một đường thẳng (điểm o, hướng u) và tổng dồn các phép đo _DoMep dọc nó mỗi GCN_BUOC px, cả hai phía — đo một lần, mọi khung
    dùng đường này lấy điểm cạnh bằng vài phép trừ (hàng nghìn khung ghép từ đoạn thẳng mỗi ảnh)."""

    def __init__(self, do, o, u):
        _, np = THE._cv()
        self.o, self.u = np.asarray(o, 'float64'), np.asarray(u, 'float64')
        self.n = np.array([-self.u[1], self.u[0]])
        t = np.arange(-np.hypot(do.W, do.H), np.hypot(do.W, do.H), GCN_BUOC)
        P = self.o[None] + self.u[None] * t[:, None]
        m = (P[:, 0] >= -1) & (P[:, 0] <= do.W) & (P[:, 1] >= -1) & (P[:, 1] <= do.H)
        self.t0 = float(t[m][0]) if m.any() else 0.0
        self.phia = {s: np.concatenate([np.zeros((1, 4)), np.cumsum(np.stack(do.mau(P[m], self.n * s), 1), 0)]) for s in (1, -1)}

    def canh(self, a, b, tam):
        """Điểm đoạn a → b của đường (giấy ở phía có điểm `tam`)."""
        _, np = THE._cv()
        ta, tb = sorted(((a - self.o) @ self.u, (b - self.o) @ self.u))
        L = tb - ta
        c = self.phia[1 if (tam - self.o) @ self.n > 0 else -1]
        i0 = int(np.clip(np.ceil((ta + GCN_BO_DAU * L - self.t0) / GCN_BUOC), 0, len(c) - 1))
        i1 = int(np.clip(np.floor((tb - GCN_BO_DAU * L - self.t0) / GCN_BUOC) + 1, i0, len(c) - 1))
        return _gia_tri_canh(i1 - i0, *(c[i1] - c[i0]))


def _canh_khung(do, q):
    """Điểm 4 cạnh của một tứ giác bất kỳ (khung theo vùng màu)."""
    _, np = THE._cv()
    tam = q.mean(0)
    ra = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        L = float(np.linalg.norm(b - a))
        if L < 1:
            ra.append(0.0)
            continue
        D = (b - a) / L
        N = np.array([-D[1], D[0]])
        if (tam - (a + b) / 2) @ N < 0:
            N = -N
        t = np.arange(GCN_BO_DAU * L, (1 - GCN_BO_DAU) * L, GCN_BUOC)
        ra.append(_gia_tri_canh(len(t), *(x.sum() for x in do.mau(a[None] + D[None] * t[:, None], N))))
    return ra


def _diem_khung(e, q, W, H):
    """Điểm 4 cạnh `e` của tứ giác q → (điểm 0–1, 4 góc xếp vòng) hoặc (0, None). Điểm = trung bình × √(cạnh kém nhất) của các cạnh
    đo được × đủ lớn × 0,92 mỗi cạnh dọc mép khung × gần tỉ lệ GCN_TY_LE (khử phối cảnh; tràn khung thì phần thấy được không giữ tỉ
    lệ — chỉ chặn tỉ lệ vô lý). Cần ít nhất hai cạnh đo được (ba / bốn cạnh dọc mép khung: không có gì để cắt)."""
    cv2, np = THE._cv()
    do_duoc = [x for x in e if x is not None]
    if len(do_duoc) < 2:
        return 0.0, None
    dt = cv2.contourArea(q.astype('float32'))
    if dt < GCN_DIEN_TICH * W * H:
        return 0.0, None
    s = np.mean(do_duoc) * min(do_duoc) ** 0.5 * min(1.0, dt / (0.2 * W * H)) * 0.92 ** (4 - len(do_duoc))
    if s < 0.25:
        return 0.0, None
    qv = THE._xep_vong(q)
    ty = THE._ty_le_that(qv, W, H)
    ty = max(ty, 1 / ty)
    if len(do_duoc) == 4:
        if not 1.12 < ty < 1.9:
            return 0.0, None
        s *= np.exp(-abs(np.log(ty / GCN_TY_LE)) * 2.5)
    elif not 1.0 <= ty < 2.6:
        return 0.0, None
    return float(s), qv


def _khung_vung(nho, lab):
    """Khung theo vùng màu: đường viền lớn của vùng sáng (ba ngưỡng quanh Otsu), có / không kèm vùng đỏ bìa, có / không mở hình thái
    nhân lớn (cắt chỗ dính hẹp với tờ giấy khác) → tứ giác approxPolyDP của đường viền, của bao lồi và hình chữ nhật nhỏ nhất bao quanh."""
    cv2, np = THE._cv()
    H, W = nho.shape[:2]
    xam = cv2.GaussianBlur(cv2.cvtColor(nho, cv2.COLOR_BGR2GRAY), (7, 7), 0)
    otsu, _ = cv2.threshold(xam, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    do = (lab[..., 1] - 128 > GCN_DO) & (lab[..., 0] > 60)
    lon = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(9, int(0.04 * max(H, W)) | 1),) * 2)
    for t in (0.8 * otsu, otsu, 1.15 * otsu):
        for m0 in (xam > t, (xam > t) | do):
            m = cv2.morphologyEx(m0.astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
            m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
            for mm in (m, cv2.morphologyEx(m, cv2.MORPH_OPEN, lon)):
                vien, _ = cv2.findContours(mm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for c in sorted(vien, key=cv2.contourArea, reverse=True)[:3]:
                    if cv2.contourArea(c) < GCN_DIEN_TICH * H * W:
                        break
                    chu_vi = cv2.arcLength(c, True)
                    for nguon in (c, cv2.convexHull(c)):
                        for e in (0.01, 0.02, 0.03, 0.05, 0.08):
                            g = cv2.approxPolyDP(nguon, e * chu_vi, True)
                            if len(g) == 4 and cv2.isContourConvex(g):
                                yield g.reshape(-1, 2).astype('float64')
                                break
                    yield cv2.boxPoints(cv2.minAreaRect(c)).astype('float64')


def _khung_duong(nho, do):
    """Khung ghép từ đường thẳng (đoạn LSD gom lại — cccd._gom_duong — và bốn mép khung ảnh): hai cặp đường gần song song (lệch ≤ 20°,
    cách nhau ≥ 25 % cạnh ngắn ảnh) cắt nhau ≥ 60° → (4 góc, điểm 4 cạnh); bỏ sớm khi một cạnh dưới GCN_CANH_MIN."""
    cv2, np = THE._cv()
    H, W = nho.shape[:2]
    d = THE._doan_thang(cv2.cvtColor(nho, cv2.COLOR_BGR2GRAY), 0.02 * max(H, W))
    ds = [_DuongMep(do, x[0], x[1]) for x in (THE._gom_duong(d, kc_tol=4.0, toi_da=30) if len(d) else []) if x[3] >= 0.08 * min(H, W)]
    ds += [_DuongMep(do, o, u) for o, u in (((0, 0), (1, 0)), ((0, H - 1), (1, 0)), ((0, 0), (0, 1)), ((W - 1, 0), (0, 1)))]
    huong = [np.arctan2(x.u[1], x.u[0]) % np.pi for x in ds]
    cap = []
    for i in range(len(ds)):
        for j in range(i + 1, len(ds)):
            dg = abs(huong[i] - huong[j])
            if min(dg, np.pi - dg) <= np.radians(20) and abs((ds[j].o - ds[i].o) @ ds[i].n) >= 0.25 * min(H, W):
                u = ds[i].u + ds[j].u * np.sign(ds[i].u @ ds[j].u)
                cap.append((i, j, np.arctan2(u[1], u[0]) % np.pi))
    lan = [(x.o, x.u) for x in ds]
    for x, (i, j, g1) in enumerate(cap):
        for p, q, g2 in cap[x + 1:]:
            dg = abs(g1 - g2)
            if len({i, j, p, q}) < 4 or min(dg, np.pi - dg) < np.radians(60):
                continue
            c = [THE._giao(lan[i], lan[p]), THE._giao(lan[p], lan[j]), THE._giao(lan[j], lan[q]), THE._giao(lan[q], lan[i])]
            if any(v is None for v in c):
                continue
            c = np.array(c)
            if (c < [-0.02 * W, -0.02 * H]).any() or (c > [1.02 * W, 1.02 * H]).any() or not cv2.isContourConvex(c.astype('float32')):
                continue
            tam, e = c.mean(0), []
            for k, l in enumerate((p, j, q, i)):
                v = ds[l].canh(c[k], c[(k + 1) % 4], tam)
                if v is not None and v < GCN_CANH_MIN:
                    break
                e.append(v)
            else:
                yield np.clip(c, 0, [W - 1, H - 1]), e


def tim_gcn(img):
    """Ảnh BGR → 4 góc cuốn GCN / tờ giấy trên ảnh gốc (float64, xếp vòng trên-trái → dưới-trái) hoặc None khi không chắc. Mọi khung
    ứng viên (_khung_vung, _khung_duong) chấm theo _diem_khung; trong các khung ≥ GCN_GAN_TOT điểm cao nhất lấy khung lớn nhất (cuốn mở
    đôi: cả hai trang / trang trắng + bìa đỏ, không lấy một trang); khung đó dưới GCN_DIEM_MIN thì không đặt góc."""
    cv2, np = THE._cv()
    h, w = img.shape[:2]
    k = min(1.0, GCN_PX / max(h, w))
    nho = cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else img
    H, W = nho.shape[:2]
    lab = cv2.cvtColor(cv2.GaussianBlur(nho, (0, 0), 2), cv2.COLOR_BGR2LAB).astype('float32')
    do = _DoMep(lab, _la_giay(lab), _bong_giay(lab))
    ung = [_diem_khung(_canh_khung(do, q), q, W, H) for q in _khung_vung(nho, lab)]
    ung += [_diem_khung(e, q, W, H) for q, e in _khung_duong(nho, do)]
    ung = [x for x in ung if x[0] > 0]
    if not ung:
        return None
    tot = max(s for s, _ in ung)
    s, q = max((x for x in ung if x[0] >= GCN_GAN_TOT * tot), key=lambda x: cv2.contourArea(x[1].astype('float32')))
    return q / k if s >= GCN_DIEM_MIN else None


def _the_kin_khung(img):
    """Ảnh GT đã cắt sẵn theo thẻ nhưng còn lề trắng (21/11/2026: PDF CamScanner nhập từ Drive — thẻ kín bề ngang trang, dưới có dải
    trắng "Được quét bằng CamScanner", thẻ thường bị kéo giãn cho vừa trang, nên ảnh không ra tỉ lệ thẻ): bỏ các hàng / cột lề trắng từ
    bốn mép vào; phần còn lại gần tỉ lệ thẻ (LECH_THE_KIN), phủ ≥ THE_KIN cạnh dài ảnh theo chiều của nó và có lề (dưới KIN_TOI_DA diện
    tích) → 4 góc phần đó (điểm ảnh, trên-trái theo chiều kim đồng hồ), không thì None. Ảnh như vậy mà đưa cccd.tim_the thì nó bắt nhầm
    khung trong lòng thẻ (quanh ảnh chân dung, khối chữ): 250 trang GT nhập từ Drive 18–20/11/2026 bị cắt mất nửa thẻ."""
    cv2, np = THE._cv()
    h, w = img.shape[:2]
    k = min(1.0, KIN_PX / max(h, w))
    nho = cv2.resize(img, (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    hsv = cv2.cvtColor(nho, cv2.COLOR_BGR2HSV)
    trang = (hsv[..., 2] >= TRANG_V) & (hsv[..., 1] <= TRANG_S)

    def _le(ti):
        """(đầu, cuối) của dãy tỉ lệ trắng `ti` sau khi bỏ các phần tử lề trắng hai đầu; None khi trắng hết."""
        con = np.flatnonzero(ti < LE_TRANG)
        return (int(con[0]), int(con[-1]) + 1) if con.size else None

    y = _le(trang.mean(1))
    x = None if y is None else _le(trang[y[0]:y[1]].mean(0))
    if x is None:
        return None
    H, W = trang.shape
    bw, bh = x[1] - x[0], y[1] - y[0]
    if abs(max(bw, bh) / min(bw, bh) / THE.TY_LE_THE - 1) >= LECH_THE_KIN or (bw < THE_KIN * W if bw >= bh else bh < THE_KIN * H) \
            or bw * bh >= KIN_TOI_DA * W * H:
        return None
    q = np.float32([[x[0], y[0]], [x[1], y[0]], [x[1], y[1]], [x[0], y[1]]]) / k
    return np.clip(q, 0, [w - 1, h - 1]).astype('float32')


def goc_tu_do(jpeg, loai):
    """Máy chủ trung tâm tự dò 4 góc khi nhận trang (19/11/2026, trung_tam/tiep_nhan.nhan_trang): bytes JPEG đã chuẩn hóa → góc
    [[x, y] × 4] 0–1 theo chính ảnh (khuôn của Chỉnh 4 góc — may_chu/nan.py: ảnh gốc giữ nguyên, nắn lúc xem / ghép PDF, "Lấy lại ảnh
    gốc" bỏ) hoặc None khi không chắc. GCN: cuốn sổ / tờ giấy (tim_gcn, nới NOI); GT: tấm thẻ (cccd.tim_the — cùng cách tìm thẻ CCCD
    của đơn). Tờ giấy chạm một / hai mép khung vẫn nhận (cuốn GCN mở đôi kín bề cao ảnh), ba / bốn mép thì không. Không đặt góc cho ảnh
    điện thoại đã cắt sẵn: khung phủ ≥ TU_DO_TOI_DA ảnh, ảnh GT đã đúng tỉ lệ thẻ. Ảnh GT đã cắt theo thẻ còn lề trắng (_the_kin_khung)
    thì góc là phần trong lề, không dò thẻ."""
    cv2, np = THE._cv()
    img = THE._giai(jpeg) if cv2 is not None else None
    if img is None:
        return None
    h, w = img.shape[:2]
    if loai == 'GT':
        if abs(max(w, h) / min(w, h) / THE.TY_LE_THE - 1) < LECH_TI_LE_THE:
            return None
        q = _the_kin_khung(img)
        toi_da = 1.0
        if q is None:
            q, _ = THE.tim_the(img)
            toi_da = TU_DO_TOI_DA
    else:
        q = tim_gcn(img)
        q = None if q is None else _noi(q, w, h)
        toi_da = TU_DO_TOI_DA
    if q is None:
        return None
    try:
        goc = NAN.kiem_goc([[float(x) / (w - 1), float(y) / (h - 1)] for x, y in q])
    except ValueError:
        return None
    return None if NAN.dien_tich(goc) >= toi_da else goc


def ten_goc(tep):
    """'GCN 1.jpg' → 'GCN 1.goc.jpg' (ảnh gốc trước khi cắt, cạnh ảnh đã cắt)."""
    return tep[:-4] + '.goc.jpg' if tep.lower().endswith('.jpg') else tep + '.goc.jpg'


def cat_trang(jpeg, loai, rong, cao):
    """Cho kho_tam.them_trang: config.MAY_CHU_CAT_GIAY bật và trang GCN → (jpeg đã cắt hoặc nguyên, rộng, cao, {'ok', 'ly_do'});
    tắt / trang GT → (jpeg, rong, cao, None). Lỗi bất ngờ không làm hỏng việc nhận trang: giữ ảnh nguyên, ghi nhật ký máy chủ."""
    if not getattr(config, 'MAY_CHU_CAT_GIAY', False) or str(loai).upper() != 'GCN':
        return jpeg, rong, cao, None
    try:
        kq = cat_giay(jpeg)
    except Exception as e:
        print(f'[tiếp nhận] không cắt được theo giấy: {e!r}', file=sys.stderr)
        return jpeg, rong, cao, {'ok': False, 'ly_do': 'lỗi khi cắt'}
    if not kq['ok']:
        return jpeg, rong, cao, {'ok': False, 'ly_do': kq['ly_do']}
    return kq['anh'], kq['rong'], kq['cao'], {'ok': True, 'ly_do': ''}
