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
Chỉ cắt trang GCN — GT (thẻ nhỏ trên nền) để nguyên. Ảnh gốc giữ cạnh ảnh đã cắt (`GCN <n>.goc.jpg`, kho_tam.them_trang)."""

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
GIONG_GIAY = 20.0              # goc_tu_do: ΔE Lab tới màu giấy trong khung dưới mức này: giống giấy (_con_ngoai có lab)
DO_BIA = 30.0                  # goc_tu_do: a* (Lab của OpenCV, trừ 128) trên mức này: đỏ bìa GCN
GOC_TRONG = 0.06               # goc_tu_do: ô đo màu góc cách góc 6 % đường về tâm tứ giác (_goc_la_giay)
GOC_GIAY = 40.0                # goc_tu_do: ô góc lệch màu giấy từ mức này (ΔE Lab): góc nằm trên nền, không phải giấy
GAN_KHUNG = 0.01               # goc_tu_do: cạnh tứ giác cách mép khung dưới 1 % cạnh dài — cạnh do khung cắt (_tren_khung)
LECH_TI_LE_THE = 0.04          # goc_tu_do: ảnh GT lệch tỉ lệ thẻ 85,6 : 54 dưới 4 % — app đã cắt thẻ, không dò lại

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
    'goc_nen': 'góc khung nằm trên nền',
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


def _con_ngoai(canh, kc, q, lab=None):
    """Ngoài tứ giác (trừ dải DAI_NGOAI quanh nó) chưa phải chỉ có nền: còn nhiều nét cạnh — chữ, khung bảng của trang khác (mật độ
    cạnh Canny ngoài ≥ TI_NGOAI × mật độ trong và ≥ MAT_DO_NGOAI), hay một mảng khác màu nền (≥ VAT_NGOAI phần ngoài khác màu dải mép
    ảnh quá NGUONG_NEN). Bắt trang GCN mở đôi mà chỉ một trang tách được khỏi nền (bìa đỏ trên nền sáng, trang chữ trắng trên nền
    tối), hay khung bảng in bên trong tờ giấy.
    Có `lab` (goc_tu_do, cho_cham): hai phép trên bắt nhầm vân gỗ / chỗ sáng của mặt bàn, chuột cạnh tờ giấy (ảnh thật 19/11/2026: phần
    ngoài khác màu nền 10–66 % ở ảnh khung đúng) — thay bằng: ngoài khung còn ≥ VAT_NGOAI giống màu giấy bên trong (ΔE Lab dưới
    GIONG_GIAY — trang kia của cuốn mở đôi) hoặc đỏ đậm (a* trên DO_BIA — bìa đỏ GCN). Ảnh thật: khung đúng ≤ 3 % / 0 %, khung chỉ một
    trang cạnh bìa đỏ 47 % đỏ. Bên trong khung đỏ (chỉ bắt được bìa, trang trắng lẫn vào nền sáng) cũng tính là còn ngoài."""
    cv2, np = THE._cv()
    h, w = canh.shape
    m = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(m, np.rint(q).astype(np.int32), 1)
    k = np.ones((2 * int(DAI_NGOAI * max(h, w)) + 1,) * 2, np.uint8)
    trong, ngoai = cv2.erode(m, k) > 0, cv2.dilate(m, k) == 0
    if ngoai.sum() < 0.05 * h * w or not trong.any():
        return False
    if lab is not None:
        mau = np.median(lab[trong], 0)
        if mau[1] - 128 > DO_BIA:                 # khung chỉ là bìa đỏ (trang trắng lẫn vào nền sáng)
            return True
        giay = np.linalg.norm(lab[ngoai] - mau, axis=1) < GIONG_GIAY
        do = lab[ngoai][:, 1] - 128 > DO_BIA
        return float(giay.mean()) >= VAT_NGOAI or float(do.mean()) >= VAT_NGOAI
    if float((kc[ngoai] > NGUONG_NEN).mean()) >= VAT_NGOAI:
        return True
    mat_ngoai, mat_trong = float(canh[ngoai].mean()), float(canh[trong].mean())
    return mat_ngoai >= MAT_DO_NGOAI and mat_ngoai >= TI_NGOAI * mat_trong


def _goc_la_giay(lab, q):
    """Ngay bên trong mỗi góc của q (GOC_TRONG đường về tâm, ô 9 × 9 điểm) màu gần màu giấy (trung vị trong tứ giác) dưới GOC_GIAY ΔE —
    bắt góc bị kéo ra mặt bàn khi dải nền sáng dính vào mặt nạ giấy (ảnh thật 19/11/2026: một góc nằm trên mặt gỗ)."""
    cv2, np = THE._cv()
    h, w = lab.shape[:2]
    m = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(m, np.rint(q).astype(np.int32), 1)
    mau = np.median(lab[m > 0], 0)
    tam = q.mean(0)
    for c in q:
        x, y = np.rint(c + (tam - c) * GOC_TRONG).astype(int)
        o = lab[max(y - 4, 0):y + 5, max(x - 4, 0):x + 5].reshape(-1, 3)
        if not len(o) or np.linalg.norm(np.median(o, 0) - mau) >= GOC_GIAY:
            return False
    return True


def _tren_khung(a, b, w, h):
    """Cạnh a→b nằm dọc một mép khung ảnh (cả hai đầu cách mép đó dưới GAN_KHUNG cạnh dài) — cạnh do khung cắt, không phải mép giấy."""
    e = GAN_KHUNG * max(h, w)
    return ((a[0] <= e and b[0] <= e) or (a[1] <= e and b[1] <= e) or (a[0] >= w - 1 - e and b[0] >= w - 1 - e)
            or (a[1] >= h - 1 - e and b[1] >= h - 1 - e))


def _xet(mat_na, lab, canh, kc, cho_cham=False):
    """Một mặt nạ → (4 góc trên ảnh nhỏ, '') hoặc (None, mã lý do). cho_cham (goc_tu_do): tờ giấy chạm tối đa hai mép khung vẫn nhận
    (cuốn GCN mở đôi kín bề cao ảnh, hai bên còn nền; dây cáp / dải gỗ sáng dính vào mép giấy) — cạnh nằm dọc mép khung bỏ khỏi phép so
    màu hai phía, cần ít nhất hai cạnh thật; góc khung phải nằm trên giấy (_goc_la_giay); ngoài khung chỉ xét mảng giống màu giấy / đỏ
    bìa (_con_ngoai có lab)."""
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
    if cham and (not cho_cham or cham > 2):
        return None, 'cham_mep'
    q, ly_do = _tu_giac(vat[0])
    if q is None:
        return None, ly_do
    if cho_cham and not _goc_la_giay(lab, q):
        return None, 'goc_nen'
    tren = [cham and _tren_khung(q[i], q[(i + 1) % 4], w, h) for i in range(4)]
    chenh = [c for c, t in zip(_ti_le_chenh(lab, q), tren) if not t]
    if len(chenh) < 2 or sum(chenh) / len(chenh) < NGUONG_MEP or min(chenh) < NGUONG_MEP_CANH:
        return None, 'mep_mo'
    if _con_ngoai(canh, kc, q, lab if cho_cham else None):
        return None, 'con_ngoai'
    return q, ''


def tim_giay(img, cho_cham=False):
    """Ảnh BGR → (4 góc tờ giấy trên ảnh gốc, float32, xếp vòng trên-trái → dưới-trái; '') hoặc (None, mã lý do — LY_DO). Lý do trả
    về là của mặt nạ đầu tiên thấy được vật (mặt nạ sau chỉ thấy cạnh vụn thì không che lý do có nghĩa hơn). cho_cham: _xet."""
    cv2, np = THE._cv()
    h, w = img.shape[:2]
    k = min(1.0, CAT_PX / max(h, w))
    nho = cv2.resize(img, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else img
    lab = cv2.cvtColor(cv2.GaussianBlur(nho, (0, 0), 2), cv2.COLOR_BGR2LAB).astype('float32')
    canh = cv2.Canny(cv2.GaussianBlur(cv2.cvtColor(nho, cv2.COLOR_BGR2GRAY), (5, 5), 0), 50, 150) > 0
    kc = THE._kc_nen(nho)
    ly_do = ''
    for m in _mat_na(nho, kc):
        q, ld = _xet(m, lab, canh, kc, cho_cham)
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


def goc_tu_do(jpeg, loai):
    """Máy chủ trung tâm tự dò 4 góc khi nhận trang (19/11/2026, trung_tam/tiep_nhan.nhan_trang): bytes JPEG đã chuẩn hóa → góc
    [[x, y] × 4] 0–1 theo chính ảnh (khuôn của Chỉnh 4 góc — may_chu/nan.py: ảnh gốc giữ nguyên, nắn lúc xem / ghép PDF, "Lấy lại ảnh
    gốc" bỏ) hoặc None khi không chắc. GCN: tờ giấy (tim_giay, nới NOI); GT: tấm thẻ (cccd.tim_the — cùng cách tìm thẻ CCCD của đơn).
    Tờ giấy chạm một / hai mép khung vẫn nhận (cuốn GCN mở đôi kín bề cao ảnh — ảnh thật 19/11/2026), ba / bốn mép thì không. Không
    đặt góc cho ảnh điện thoại đã cắt sẵn: khung phủ ≥ TU_DO_TOI_DA ảnh, ảnh GT đã đúng tỉ lệ thẻ."""
    cv2, np = THE._cv()
    img = THE._giai(jpeg) if cv2 is not None else None
    if img is None:
        return None
    h, w = img.shape[:2]
    if loai == 'GT':
        if abs(max(w, h) / min(w, h) / THE.TY_LE_THE - 1) < LECH_TI_LE_THE:
            return None
        q, _ = THE.tim_the(img)
    else:
        q, _ = tim_giay(img, cho_cham=True)
        q = None if q is None else _noi(q, w, h)
    if q is None:
        return None
    try:
        goc = NAN.kiem_goc([[float(x) / (w - 1), float(y) / (h - 1)] for x, y in q])
    except ValueError:
        return None
    return None if NAN.dien_tich(goc) >= TU_DO_TOI_DA else goc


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
