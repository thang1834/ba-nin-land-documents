"""Đọc mã hồ sơ (số phát hành GCN, ví dụ "AA 00305474", "CV 300012") từ ảnh trang GCN đầu bằng RapidOCR (ocr/toa_do.py — offline,
không gửi ảnh ra ngoài). Người dùng chốt 09/11/2026: máy tự đặt mã, người chụp không phải xác nhận, sai thì sửa trên trang Tiếp nhận;
can_kiem=True khi không chắc (trang Tiếp nhận xếp lên đầu, chặn chuyển).

Đợt A (tối 09/11/2026, theo chính sách của Bá Nin Quét — 192 GCN thật: 52 % tự đặt, 0 sai): OCR nhiều BIẾN THỂ của ảnh bìa (toàn
trang, nửa dưới, góc dưới phải, kênh đỏ, chân trái bìa dọc; xoay ±90° chỉ khi các biến thể đứng không ra gì), mỗi biến thể góp tối đa
MỘT phiếu cho một mã. Mã chỉ được coi là CHẮC (can_kiem=False) khi đủ: đúng một mã khác nhau trong mọi biến thể, ≥ 2 phiếu, điểm tốt nhất
≥ DIEM_CHAC, ít nhất một lần đọc sạch (không phải nhờ sửa chữ → số như O→0), không biến thể nào lỗi. Trang GCN đầu là trang nội dung
(≥ SO_TU_KHOA_NOI_DUNG từ khóa thửa đất / tờ bản đồ / diện tích… sau khi bỏ dấu — người chụp chụp mặt trong trước) → không có mã, cần
kiểm, lý do 'trang_noi_dung'. Luôn chạy đủ biến thể đứng, không dừng sớm: ứng viên thứ hai chính là tín hiệu chặn tự đặt."""

import re
from collections import Counter

import config
from ocr import toa_do

# 1–2 chữ cái + 6 hoặc 8 chữ số, có thể cách một khoảng trắng; không dính vào chữ/số khác ("CCCD 012345678901" không khớp). GCN cũ
# (trước 2009) tiền tố một chữ ("Q 616685", "U 947134") — nhận nhưng không bao giờ chắc (Bá Nin Quét: mọi ca đọc sai đều ở nhóm này).
MA_GCN_RE = re.compile(r'(?<![A-Z0-9])([A-Z]{1,2})\s?(\d{6}|\d{8})(?![0-9])')
_NHAN_SO_RE = re.compile(r'(?<![A-Z0-9])S[OÔỐỔỒỖỘ0]\s*:?\s*(?=[A-Z]{1,2}\s?\d{6})')     # nhãn "Số" dính vào mã: "SOU 947134" → "U 947134"
_SUA_CHU = str.maketrans({'0': 'O', '1': 'I', '8': 'B', '5': 'S', '2': 'Z', '6': 'G'})   # số nhận nhầm chữ trong tiền tố ("B0 540157")
DIEM_CHAC = 0.9                     # điểm RapidOCR tốt nhất của mã phải ≥ mức này mới chắc (Vision của Bá Nin Quét dùng 0,99; RapidOCR hiếm khi tới)
PHIEU_CHAC = 2                      # mã chắc cần ≥ 2 biến thể cùng đọc ra
SO_TU_KHOA_NOI_DUNG = 3             # ≥ 3 từ khóa mục "Thửa đất" → trang nội dung, không phải bìa (Bá Nin Quét dùng 2; bìa cũ có "số vào sổ")
TU_KHOA_NOI_DUNG = ('thua dat so', 'to ban do so', 'dien tich', 'hinh thuc su dung', 'muc dich su dung', 'thoi han su dung',
                    'nguon goc su dung')
_SUA_SO = str.maketrans({'O': '0', 'Ô': '0', 'Q': '0', 'D': '0', 'I': '1', 'L': '1', 'B': '8', 'S': '5', 'Z': '2'})
TEN_LY_DO = {'': '', 'trang_noi_dung': 'Trang GCN đầu là trang nội dung — chụp lại bìa trước',
             'khong_doc_duoc': 'Không đọc được mã trên ảnh bìa', 'nhieu_ung_vien': 'Đọc ra nhiều mã khác nhau',
             'mot_phieu': 'Chỉ một lần đọc ra mã', 'diem_thap': 'Chữ mờ, máy đọc không chắc',
             'sua_chu_so': 'Mã có chữ bị đoán thành số (O→0…)', 'tien_to_1_chu': 'Mã chỉ có một chữ cái đầu — kiểm lại',
             'bien_the_loi': 'Một phần ảnh không đọc được',
             'trung_ngay': 'Trùng mã với hồ sơ khác trong ngày', 'khong_rapidocr': 'Máy chủ không có RapidOCR',
             'bia_doi': 'Trang bìa GCN vừa được thay — mã đọc từ bìa cũ'}


def _ung_vien_trong_dong(text):
    """Các mã trong một dòng chữ OCR → [(mã, sửa)] — sửa=True khi phần số có chữ phải đoán thành số (O→0, I→1, B→8…)."""
    t = _NHAN_SO_RE.sub('', text.upper())
    out = {}
    for m in MA_GCN_RE.finditer(t):                                   # đọc sạch trước
        if set(m[2]) != {'0'}:
            out[f'{m[1]} {m[2]}'] = False
    for m in re.finditer(r'(?<![A-Z0-9])([A-Z0-9]{1,2})\s?([A-Z0-9]{6}|[A-Z0-9]{8})(?![A-Z0-9])', t):
        chu, so = m[1].translate(_SUA_CHU), m[2].translate(_SUA_SO)
        if sum(c.isdigit() for c in m[1]) > 1 or len(m[1]) == 1 and m[1].isdigit():    # tiền tố đoán tối đa một ký tự, không đoán cả
            continue
        ma = f'{chu} {so}'
        if chu.isalpha() and so.isdigit() and set(so) != {'0'} and ma not in out:
            out[ma] = True
    return list(out.items())


def _phieu_cua_bien_the(dong):
    """Dòng khung_dong của một biến thể → {mã: (điểm tốt nhất, sửa)} — mỗi biến thể một phiếu cho mỗi mã."""
    ra = {}
    for text, x0, y0, x1, y1, conf in dong:
        if re.fullmatch(r'\D*\d{12}\D*', text.strip()):              # số CCCD 12 chữ số: không phải mã GCN
            continue
        if 'vao so' in config.khong_dau(text):                          # "Số vào sổ cấp GCN: CH 012345" trên bìa cũ không phải số phát hành
            continue
        for ma, sua in _ung_vien_trong_dong(text):
            d = float(conf)
            cu = ra.get(ma)
            if cu is None or d > cu[0] or (d == cu[0] and not sua):
                ra[ma] = (d, sua if cu is None else (cu[1] and sua))
    return ra


def _la_trang_noi_dung(cac_dong):
    chu = config.khong_dau(' '.join(str(t[0]) for dong in cac_dong for t in dong))
    chu = ' '.join(chu.split())
    return sum(1 for k in TU_KHOA_NOI_DUNG if k in chu) >= SO_TU_KHOA_NOI_DUNG


# Vùng (x0, y0, x1, y1 — 0–1 theo ảnh gốc) của từng biến thể đứng: _bien_the cắt theo đây, _khung_cua_ma đổi khung dòng về ảnh gốc
_VUNG = {'toan': (0, 0, 1, 1), 'duoi': (0, 0.55, 1, 1), 'goc_phai': (0.5, 0.55, 1, 1), 'do': (0, 0, 1, 1), 'chan_trai': (0, 0.6, 0.55, 1)}


def _bien_the(img):
    """[(tên, ảnh PIL)] các biến thể đứng của ảnh bìa (toàn trang, nửa dưới, góc dưới phải, kênh đỏ, chân trái)."""
    w, h = img.size
    do = img.getchannel('R').convert('RGB')                            # chữ tối trên bìa đỏ / hồng: kênh đỏ tương phản hơn
    cat = lambda ten: img.crop(tuple(int(c * v) for c, v in zip((w, h, w, h), _VUNG[ten])))
    return [('toan', img), ('duoi', cat('duoi')), ('goc_phai', cat('goc_phai')), ('do', do), ('chan_trai', cat('chan_trai'))]


def _khung_cua_ma(ma, dong_cua):
    """Khung [x0, y0, x1, y1] (0–1 theo ảnh gốc) của dòng điểm cao nhất đọc ra `ma` trong các biến thể đứng ({tên: dòng khung_dong});
    chỉ ra mã ở biến thể xoay → None. Trang Đổi tên theo mã GCN cắt ảnh quanh khung này cho người so bằng mắt."""
    tot = None
    for ten, (vx0, vy0, vx1, vy1) in _VUNG.items():
        for text, x0, y0, x1, y1, conf in dong_cua.get(ten, ()):
            if (tot is None or conf > tot[0]) and any(m == ma for m, _ in _ung_vien_trong_dong(text)):
                rx, ry = vx1 - vx0, vy1 - vy0
                tot = (conf, [round(vx0 + x0 * rx, 4), round(vy0 + y0 * ry, 4), round(vx0 + x1 * rx, 4), round(vy0 + y1 * ry, 4)])
    return tot and tot[1]


def _bien_the_xoay(img):
    return [('xoay_trai', img.transpose(2)), ('xoay_phai', img.transpose(4))]         # ROTATE_90, ROTATE_270


def _quyet_dinh(phieu, loi, cac_dong):
    """phieu: {tên biến thể: {mã: (điểm, sửa)}} → dict kết quả."""
    if cac_dong and _la_trang_noi_dung(cac_dong):
        return {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'trang_noi_dung', 'phieu': {}}
    so_phieu, diem, sach = Counter(), {}, {}
    for bt, cac in phieu.items():
        for ma, (d, sua) in cac.items():
            so_phieu[ma] += 1
            diem[ma] = max(diem.get(ma, 0.0), d)
            sach[ma] = sach.get(ma, False) or not sua
    if not so_phieu:
        return {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'bien_the_loi' if loi else 'khong_doc_duoc', 'phieu': {}}
    xep = sorted(so_phieu, key=lambda m: (so_phieu[m], diem[m]), reverse=True)
    ma = xep[0]
    if len(xep) > 1:
        ly_do = 'nhieu_ung_vien'
    elif so_phieu[ma] < PHIEU_CHAC:
        ly_do = 'mot_phieu'
    elif diem[ma] < DIEM_CHAC:
        ly_do = 'diem_thap'
    elif not sach[ma]:
        ly_do = 'sua_chu_so'
    elif len(ma.split()[0]) < 2:
        ly_do = 'tien_to_1_chu'
    elif loi:
        ly_do = 'bien_the_loi'
    else:
        ly_do = ''
    return {'ma': ma, 'can_kiem': bool(ly_do), 'ung_vien': xep[:3], 'ly_do': ly_do,
            'phieu': {m: {'phieu': so_phieu[m], 'diem': round(diem[m], 3), 'sach': sach[m]} for m in xep[:3]}}


def _doc_ma_mot_luot(anh, luong=2, *, dong=None):
    """Một lượt đọc mã trên một ảnh (các biến thể đứng, rồi xoay) — doc_ma gọi một lần, hoặc hai lần khi tiền xử lý (CN-10)."""
    if dong is not None:
        cac = dong if isinstance(dong, dict) else {'toan': dong}
        return _quyet_dinh({bt: _phieu_cua_bien_the(d) for bt, d in cac.items()}, False, list(cac.values()))
    if not toa_do.co_rapidocr():
        return {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'khong_rapidocr', 'phieu': {}}
    try:
        img = toa_do._anh(anh)
    except Exception:
        return {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'bien_the_loi', 'phieu': {}}
    phieu, dong_cua, loi = {}, {}, False
    for nhom in (_bien_the(img), _bien_the_xoay(img)):
        for ten, im in nhom:
            try:
                d = toa_do.khung_dong(im, luong)
            except Exception:                      # model lỗi / ảnh lạ: không chặn tải lên, chỉ không chắc
                loi = True
                continue
            dong_cua[ten] = d
            phieu[ten] = _phieu_cua_bien_the(d)
        if any(phieu.values()):                    # biến thể đứng đã ra mã → không cần xoay
            break
    kq = _quyet_dinh(phieu, loi, list(dong_cua.values()))
    kq['khung'] = _khung_cua_ma(kq['ma'], dong_cua) if kq['ma'] else None
    return kq


# Tiền xử lý có điều kiện (CN-10, 28/11/2026 — ocr/tien_xu_ly.py, số đo docs/cac-buoc.md mục Tiền xử lý ảnh điện thoại trước RapidOCR):
# chỉ khi lượt thường CHƯA CHẮC (lý do dưới đây) mới đọc thêm một lượt trên ảnh đã tiền xử lý; lấy lượt đó khi nó chắc, hoặc khi lượt
# thường không ra mã nào. config.TIEN_XU_LY_ANH_MA: '' = tắt (mặc định); 'theo_chi_so' = chỉ khi ảnh xấu theo chỉ số rẻ, áp phép ứng với
# lý do xấu; tên một phép của tien_xu_ly.PHEP (vd 'khu_nhieu' — tốt nhất trên bộ chuẩn) = áp phép đó mỗi lần lượt thường chưa chắc.
LY_DO_THU_TIEN_XU_LY = {'khong_doc_duoc', 'mot_phieu', 'diem_thap', 'sua_chu_so', 'nhieu_ung_vien', 'bien_the_loi'}


def _doc_lai_tien_xu_ly(anh, kq, luong, che_do):
    from ocr import tien_xu_ly
    try:
        img = toa_do._anh(anh)
        if che_do == 'theo_chi_so':
            cs = tien_xu_ly.chi_so(img)
            ly_do = tien_xu_ly.ly_do_xau(cs)
            if not ly_do:
                return kq
            sua = tien_xu_ly.tien_xu_ly(img, ly_do, cs)
        elif che_do in tien_xu_ly.PHEP:
            ly_do = [che_do]
            sua = tien_xu_ly.ap_dung(img, che_do)
        else:                                      # giá trị lạ trong config: như tắt
            return kq
    except Exception:                              # ảnh lạ: giữ lượt thường
        return kq
    kq2 = _doc_ma_mot_luot(sua, luong)
    if kq2['can_kiem'] and (kq['ma'] or not kq2['ma']):
        return kq
    if sua.size != img.size or 'nghieng' in ly_do:    # ảnh đã xoay / phóng: khung theo ảnh mới — trang Đổi tên lấy cả trang
        kq2['khung'] = None
    kq2['tien_xu_ly'] = ly_do
    return kq2


def doc_ma(anh, luong=2, *, dong=None):
    """→ {'ma', 'can_kiem', 'ung_vien', 'ly_do', 'phieu'} (+ 'khung': vị trí mã trên ảnh, xem _khung_cua_ma — chỉ khi đọc ảnh thật;
    + 'tien_xu_ly': [lý do ảnh xấu | tên phép] khi kết quả lấy từ lượt đọc trên ảnh đã tiền xử lý). anh: bytes JPEG / ảnh PIL trang
    GCN đầu. dong (test): kết quả khung_dong sẵn — một danh sách dòng (coi là một biến thể) hoặc {tên biến thể: dòng}."""
    kq = _doc_ma_mot_luot(anh, luong, dong=dong)
    che_do = getattr(config, 'TIEN_XU_LY_ANH_MA', '')
    if dong is None and che_do and kq['can_kiem'] and kq['ly_do'] in LY_DO_THU_TIEN_XU_LY:
        return _doc_lai_tien_xu_ly(anh, kq, luong, che_do)
    return kq


# Khoanh vùng đọc mã (14/11/2026, học "Chọn vùng OCR" của CamScan): người kiểm khoanh quanh số phát hành trên ảnh bìa ở trang Tiếp nhận
# khi máy đọc sai / không ra. Vùng khoanh thường sát chữ: đọc trong cửa sổ cỡ góc bìa (tối thiểu VUNG_TOI_THIEU của ảnh, giữa là vùng
# khoanh) để RapidOCR thấy và cắt dòng như lượt tự động, nhưng chỉ nhận dòng có tâm nằm trong vùng khoanh.
VUNG_TOI_THIEU = (0.45, 0.26)


def cua_so_vung(vung):
    """vung [x0, y0, x1, y1] (0–1 theo ảnh) → (cửa sổ đọc [x0, y0, x1, y1] 0–1 theo ảnh, vùng khoanh 0–1 theo cửa sổ)."""
    x0, x1 = sorted(min(max(float(v), 0.0), 1.0) for v in (vung[0], vung[2]))
    y0, y1 = sorted(min(max(float(v), 0.0), 1.0) for v in (vung[1], vung[3]))
    rong, cao = max(x1 - x0, VUNG_TOI_THIEU[0]), max(y1 - y0, VUNG_TOI_THIEU[1])
    cx0 = min(max((x0 + x1 - rong) / 2, 0.0), 1.0 - rong)
    cy0 = min(max((y0 + y1 - cao) / 2, 0.0), 1.0 - cao)
    return [cx0, cy0, cx0 + rong, cy0 + cao], [(x0 - cx0) / rong, (y0 - cy0) / cao, (x1 - cx0) / rong, (y1 - cy0) / cao]


def _trong_vung(dong, vung):
    x0, y0, x1, y1 = vung
    return [d for d in dong if x0 <= (d[1] + d[3]) / 2 <= x1 and y0 <= (d[2] + d[4]) / 2 <= y1]


def doc_ma_vung(anh, vung, luong=2, *, dong=None):
    """Đọc mã chỉ trong vùng người khoanh → {'ma': mã nhiều phiếu / điểm cao nhất | None, 'ung_vien': [≤ 3 mã]}. Hai biến thể của cửa
    sổ (ảnh thường, kênh đỏ). Kết quả là gợi ý để người kiểm bấm Xác nhận — không tự đặt chắc. anh: bytes JPEG / ảnh PIL đã như trang
    hiện ra (nắn + xoay); dong (test): {tên biến thể: dòng khung_dong theo cửa sổ} hoặc một danh sách dòng."""
    cua_so, khoanh = cua_so_vung(vung)
    if dong is not None:
        cac = dong if isinstance(dong, dict) else {'toan': dong}
    else:
        if not toa_do.co_rapidocr():
            raise RuntimeError('Máy này chưa cài RapidOCR — không đọc mã trong vùng được; gõ mã theo ảnh bìa')
        img = toa_do._anh(anh)
        w, h = img.size
        cat = img.crop(tuple(int(round(c * v)) for c, v in zip((w, h, w, h), cua_so)))
        cac = {}
        for ten, im in (('toan', cat), ('do', cat.getchannel('R').convert('RGB'))):
            try:
                cac[ten] = toa_do.khung_dong(im, luong)
            except Exception:                      # model lỗi ở một biến thể: đọc tiếp biến thể kia
                continue
    so_phieu, diem = Counter(), {}
    for d in cac.values():
        for ma, (dd, _) in _phieu_cua_bien_the(_trong_vung(d, khoanh)).items():
            so_phieu[ma] += 1
            diem[ma] = max(diem.get(ma, 0.0), dd)
    xep = sorted(so_phieu, key=lambda m: (so_phieu[m], diem[m]), reverse=True)
    return {'ma': xep[0] if xep else None, 'ung_vien': xep[:3]}


def goi_y_ma(anh, luong=2, *, dong=None):
    """→ (mã | None, can_kiem, [ứng viên theo phiếu / điểm giảm]) — dạng gọn của doc_ma."""
    kq = doc_ma(anh, luong, dong=dong)
    return kq['ma'], kq['can_kiem'], kq['ung_vien']


try:                                              # BANIN_MA_RUST=1 / so: đọc mã bìa cả đường bằng Rust (scripts/ocr_rust.py); tắt (mặc định) thì nguyên hàm
    import ocr_rust as _ocr_rust
    _doc_ma_mot_luot = _ocr_rust.chon_doc_ma(_doc_ma_mot_luot, namespace=vars(toa_do))   # cả lượt tiền xử lý (ảnh đã sửa) đi cùng đường
    doc_ma_vung = _ocr_rust.chon_doc_ma_vung(doc_ma_vung, namespace=vars(toa_do))
except ImportError:
    pass
