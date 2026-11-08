"""
Tọa độ thật của từng ô dữ liệu trên ảnh trang (08/11/2026) — khung dòng của RapidOCR (model PP-OCR của Paddle chạy onnxruntime).

OCR bằng LLM (ocr/llm_ocr.py) không trả tọa độ: ho_so/<Mã>/<Mã>.json chỉ ghi file + trang đã đọc mỗi ô (rows[]._fields_src). RapidOCR
phát hiện khung từng dòng chữ rất tốt trên nền GCN / thẻ CCCD (đo 08/11/2026 trên 10 hồ sơ thật: 1,7–2,2 s/trang, CPU); chữ nhận dạng
mất dấu tiếng Việt nhưng số, mã đọc đúng (số CCCD, mã GCN 100 %, tờ/thửa 83 %), chữ viết tay (ngày cấp, số vào sổ) thường không đọc được
— đủ để KHỚP giá trị ô (đã có trong JSON) với dòng chữ rồi lấy khung; không khớp → None, trang Rà soát giữ dải ước lượng (ra_soat.vi_tri_o).

- khung_dong(anh)            → [[text, x0, y0, x1, y1, conf], …] chuẩn hóa 0–1 theo cỡ trang (ảnh PIL / đường dẫn / bytes, ĐÃ xoay như hiển thị)
- tim_khung(cot, gia_tri, khung) → [x0, y0, x1, y1] (0–1) của ô, thu hẹp theo vị trí chữ trong dòng; None khi không khớp
- gan_khung(ho_so, anh_cua)   → ghi documents[].pages[].khung và rows[]._fields_src[cột].bbox vào dict JSON hồ sơ (gọi từ Bước 4, --toa-do,
                               trang Rà soát tính lười); anh_cua(file, trang, góc) trả ảnh trang
- co_rapidocr()               → thư viện có hay không (phụ thuộc TÙY CHỌN: rapidocr + onnxruntime; thiếu thì mọi thứ vẫn chạy với ước lượng)

Model: bộ mặc định của gói rapidocr 3.10 (PP-OCRv6 det small + rec small + cls, nằm sẵn trong wheel ~32 MB — không tải gì lần đầu, nên
gói Nuitka dong_goi/ chạy ngoại tuyến). Bản latin PP-OCRv3 (Rec.lang_type=LATIN) nhanh hơn 20 % nhưng phải tải thêm 9 MB về thư mục gói
và bỏ hết dấu; bộ mặc định còn giữ một phần dấu và đọc được cả vài dòng viết tay (ngày ký) — so trên GCN thật 08/11/2026.
Import rapidocr MUỘN (trong hàm): module này thuần Python, test bằng RapidOCR giả (tests/test_toa_do.py).
"""
import io
import re
import threading
import unicodedata
from datetime import date
from pathlib import Path

# Cột theo loại (trùng ocr/review: DATE_COLS, NUM_COLS, TEXT_COLS — lặp ở đây để module không kéo review/pandas khi chạy nền)
COT_NGAY = {'D', 'J'}
COT_SO = {'AA', 'AF', 'AK'}
COT_MA = {'C', 'E', 'I', 'P', 'AZ'}                 # số giấy tờ / mã: so chữ số, bỏ khoảng cách
COT_TO_THUA = {'T', 'U', 'V', 'W'}                 # số ngắn: phải là từ riêng VÀ có từ khóa trong dòng
COT_CAN_TU_KHOA = COT_TO_THUA | {'K'}              # K "Nam" có trong "Lục Nam", "Việt Nam": chỉ nhận dòng có nhãn Giới tính
COT_LOAI_DAT = {'Z', 'AE', 'AJ'}
# Cột điền theo quy tắc, không chép từ giấy (mã xã, pháp nhân, vai trò, lý do, phân loại): không tìm trên ảnh
COT_KHONG_TIM = {'B', 'M', 'N', 'R', 'AY'}
# Từ khóa (regex trên chữ đã bỏ dấu) của cột — cộng điểm cho dòng có nhãn; tờ/thửa bắt buộc. Nhãn in OCR hay rơi nguyên âm ("tò bn dò s:
# 50" = tờ bản đồ số, "Thưra dt sô" = thửa đất số) nên mẫu tờ / thửa chỉ giữ phụ âm
TO_BAN_DO = (r'to\W*b\w*n\W*d\w*', r'to\W*so', r'b\w*n\W*do\W*so')
THUA_DAT = (r'th\w*a\W*d\w*t', r'thua\W*so') + TO_BAN_DO
TU_KHOA = {'C': ('so phat hanh', 'seri'), 'D': ('ngay', 'thang'), 'E': ('so vao so', 'vao so'), 'H': ('ong ', 'ba ', 'ho va ten', 'ho ten', 'full name'),
           'I': ('cccd', 'cmnd', 'dinh danh', 'so / no', 'so/no', 'can cuoc', 'no.'), 'J': ('ngay sinh', 'sinh nam', 'nam sinh', 'date of birth'),
           'K': ('gioi tinh', 'sex'), 'L': ('thuong tru', 'dia chi', 'residence'), 'O': ('bien dong', 'chuyen nhuong', 'thua ke', 'tang cho'),
           'P': ('bien dong', 'cccd', 'cmnd'), 'T': TO_BAN_DO, 'V': TO_BAN_DO, 'U': THUA_DAT, 'W': THUA_DAT, 'X': ('dia chi',),
           'Z': ('loai dat', 'muc dich'), 'AE': ('loai dat', 'muc dich'), 'AJ': ('loai dat', 'muc dich'), 'AA': ('dien tich',),
           'AF': ('dien tich',), 'AK': ('dien tich',), 'AB': ('nguon goc',), 'AG': ('nguon goc',), 'AL': ('nguon goc',), 'AZ': ('cmnd', 'cccd')}
TEN_LOAI_DAT = {'ONT': 'o tai nong thon', 'ODT': 'o tai do thi', 'CLN': 'cay lau nam', 'LUC': 'trong lua', 'LUK': 'trong lua',
                'BHK': 'hang nam', 'NTS': 'thuy san', 'RSX': 'rung san xuat', 'DGT': 'giao thong'}
DIEM_TOI_THIEU = 0.5                 # RapidOCR text_score: dòng dưới mức này bỏ

_engine = None
_khoa = threading.RLock()            # khung_dong giữ khóa rồi gọi _lay_engine (cùng luồng) → phải là RLock


def co_rapidocr():
    """rapidocr + onnxruntime cài được không (import muộn, không khởi tạo model)."""
    try:
        import onnxruntime  # noqa: F401
        import rapidocr  # noqa: F401
        return True
    except ImportError:
        return False


def _lay_engine(luong=None):
    """Một RapidOCR cho cả tiến trình (khởi tạo ~1 s, model ~32 MB nạp một lần); luong: số luồng onnxruntime (None = mặc định tự chọn;
    1 khi chạy nhiều hồ sơ song song để không tranh CPU)."""
    global _engine
    with _khoa:
        if _engine is None:
            from rapidocr import RapidOCR
            params = {'Global.log_level': 'error'}
            if luong:
                params['EngineConfig.onnxruntime.intra_op_num_threads'] = int(luong)
            _engine = RapidOCR(params=params)
        return _engine


def _anh(anh):
    from PIL import Image, ImageOps
    if isinstance(anh, (bytes, bytearray)):
        anh = io.BytesIO(bytes(anh))
    if isinstance(anh, (str, Path, io.BytesIO)):
        return ImageOps.exif_transpose(Image.open(anh)).convert('RGB')
    return anh.convert('RGB') if anh.mode != 'RGB' else anh


def khung_dong(anh, luong=None):
    """Khung từng dòng chữ RapidOCR phát hiện trên ảnh trang (ảnh PIL / đường dẫn / bytes — đã xoay đúng hướng hiển thị):
    [[text, x0, y0, x1, y1, conf], …] tọa độ 0–1 theo (rộng, cao) ảnh, làm tròn 4 chữ số, xếp từ trên xuống; không có chữ → []."""
    import numpy as np
    img = _anh(anh)
    w, h = img.size
    with _khoa:                                   # RapidOCR dùng trạng thái chung trong lúc chạy — một trang một lúc mỗi tiến trình
        kq = _lay_engine(luong)(np.array(img))
    out = []
    for hop, text, diem in zip(kq.boxes if kq.boxes is not None else [], kq.txts or [], kq.scores or []):
        if not str(text).strip() or float(diem) < DIEM_TOI_THIEU:
            continue
        xs, ys = [float(p[0]) for p in hop], [float(p[1]) for p in hop]
        out.append([str(text).strip(), round(max(0.0, min(xs) / w), 4), round(max(0.0, min(ys) / h), 4),
                    round(min(1.0, max(xs) / w), 4), round(min(1.0, max(ys) / h), 4), round(float(diem), 3)])
    out.sort(key=lambda d: (d[2], d[1]))
    return out


# ---------------------------------------------------------------- khớp giá trị ô với dòng chữ
def gon(s):
    """Bỏ dấu (đ → d), chữ thường, gọn khoảng trắng — chữ RapidOCR mất dấu / sai dấu so được với giá trị có dấu."""
    s = unicodedata.normalize('NFD', str(s or '')).replace('đ', 'd').replace('Đ', 'D')
    return re.sub(r'\s+', ' ', ''.join(ch for ch in s if not unicodedata.combining(ch)).lower()).strip()


def _ngay(v):
    """(ngày, tháng, năm) của giá trị ô ngày; chỉ năm → (None, None, năm); khác → None."""
    if isinstance(v, date):
        return v.day, v.month, v.year
    s = str(v or '').strip()
    if m := re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T].*)?', s):
        return int(m[3]), int(m[2]), int(m[1])
    if m := re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', s):
        return int(m[1]), int(m[2]), int(m[3])
    return (None, None, int(s)) if re.fullmatch(r'(18|19|20)\d\d', s) else None


def _khoang_cach(a, b):
    """Khoảng cách Levenshtein (chuỗi ngắn — dòng chữ)."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _tim_gan(mau, g, sai):
    """Vị trí (đầu, cuối) của đoạn trong `g` gần `mau` nhất, cho phép tối đa `sai` ký tự khác (thay / thiếu / thừa). Khớp đúng trước;
    không có thì quét cửa sổ dài bằng mẫu ±1 — chuỗi ngắn nên đủ nhanh. None khi không đạt."""
    if not mau:
        return None
    i = g.find(mau)
    if i >= 0:
        return i, i + len(mau)
    if not sai or len(g) < len(mau) - sai or len(mau) > 30:
        return None
    tu = mau.split()
    if len(tu) >= 2 and not any(t in g for t in tu if len(t) >= 3):  # lọc nhanh (chữ nhiều từ): không từ nào có trong dòng → không quét
        return None
    tot = None
    for n in sorted(range(len(mau) - sai, len(mau) + sai + 1), key=lambda n: abs(n - len(mau))):   # cửa sổ dài bằng mẫu trước, rồi ±sai (OCR rơi chữ)
        if n <= 0:
            continue
        for i in range(0, max(1, len(g) - n + 1)):
            d = _khoang_cach(mau, g[i:i + n])
            if d <= sai and (tot is None or d < tot[0]):
                tot = (d, i, i + n)
    return (tot[1], tot[2]) if tot else None


def _so_trong(g):
    """Vị trí ký tự số trong `g` → chuỗi số liền (bỏ khoảng cách, dấu chấm giữa nhóm số) + bảng ánh xạ ngược chỉ số."""
    so, vi = [], []
    for i, ch in enumerate(g):
        if ch.isdigit() or ch.isalpha():
            so.append(ch)
            vi.append(i)
    return ''.join(so), vi


def _khop_dong(cot, v, g):
    """Giá trị `v` của cột `cot` có trong dòng đã gon `g`? → (đầu, cuối) của đoạn khớp trong g, hoặc None. Cách so theo loại cột:
    ngày đủ ngày-tháng-năm (chỉ năm: năm); diện tích số với dấu , hoặc .; mã / số giấy tờ so chữ-số bỏ khoảng cách, sai ≤ 1 ký tự khi
    dài ≥ 10; tờ/thửa là từ riêng; mã loại đất theo mã hoặc tên; chữ (tên, địa chỉ) bỏ dấu, chịu sai 1–2 ký tự hoặc ≥ 60 % từ."""
    if cot in COT_NGAY:
        n = _ngay(v)
        if not n:
            return None
        m_nam = re.search(rf'(?<!\d){n[2]}(?!\d)', g)
        if not m_nam:
            return None
        if n[0] is None:
            return m_nam.span()
        m_ng = re.search(rf'(?<!\d)0?{n[0]}(?!\d)', g)
        m_th = re.search(rf'(?<!\d)0?{n[1]}(?!\d)', g)
        if not (m_ng and m_th):
            return None
        return min(m_ng.start(), m_th.start(), m_nam.start()), max(m_ng.end(), m_th.end(), m_nam.end())
    if cot in COT_SO:
        try:
            x = float(str(v).replace(',', '.'))
        except ValueError:
            return None
        if x.is_integer():
            m = re.search(rf'(?<![\d.,]){int(x)}(?:[.,]0+)?(?!\d|[.,]\d)', g)
        else:
            a, b = repr(x).split('.')
            m = re.search(rf'(?<![\d.,]){a}[.,]{b}0*(?!\d)', g)
        return m.span() if m else None
    gv = gon(v)
    if not gv:
        return None
    if cot in COT_TO_THUA:
        m = re.search(rf'(?<![\w.,]){re.escape(gv)}(?!\w)', g)
        return m.span() if m else None
    if cot in COT_MA:
        mau = re.sub(r'\W+', '', gv)
        if len(mau) < 4:
            m = re.search(rf'(?<!\w){re.escape(mau)}(?!\w)', g)
            return m.span() if m else None
        so, vi = _so_trong(g)
        kq = _tim_gan(mau, so, 1 if len(mau) >= 10 else 0)
        return (vi[kq[0]], vi[kq[1] - 1] + 1) if kq else None
    if cot in COT_LOAI_DAT:
        ten = TEN_LOAI_DAT.get(str(v).strip().upper())
        if ten and (i := g.find(ten)) >= 0:
            return i, i + len(ten)
        m = re.search(rf'(?<![a-z]){re.escape(gv)}(?![a-z])', g)
        return m.span() if m else None
    if cot == 'K':                                        # thẻ in "Giới tính / Sex: Nữ" — OCR hay rơi dấu thành "N": nhận chữ sau nhãn
        m = re.search(r'(?:gioi tinh|sex)[^:]*:\s*(n\w*)', g)
        return m.span(1) if m and (m[1] == gv or m[1] in ('n', 'nam', 'nu')) else None
    if len(gv) <= 2:                                      # chữ ngắn: từ riêng
        m = re.search(rf'(?<!\w){re.escape(gv)}(?!\w)', g)
        return m.span() if m else None
    kq = _tim_gan(gv, g, 2 if len(gv) >= 12 else 1 if len(gv) >= 6 else 0)
    if kq:
        return kq
    tu = [t for t in gv.split() if len(t) >= 2]
    co = [m for t in tu if (m := re.search(rf'(?<!\w){re.escape(t)}(?!\w)', g))]
    if len(tu) >= 2 and len(co) >= max(2, -(-6 * len(tu) // 10)):
        return min(m.start() for m in co), max(m.end() for m in co)
    return None


def _co_tu_khoa(tu_khoa, g):
    return any(re.search(t, g) for t in tu_khoa)


def _cung_dong(a, b):
    """Hai khung nằm cùng một dòng (y đè nhau ≥ 50 % khung thấp hơn)."""
    cao = min(a[4] - a[2], b[4] - b[2])
    return cao > 0 and min(a[4], b[4]) - max(a[2], b[2]) >= 0.5 * cao


def tim_khung(cot, gia_tri, khung):
    """Hộp [x0, y0, x1, y1] (0–1) của ô `cot` có giá trị `gia_tri` trong các khung dòng của trang (khung_dong). Điểm mỗi dòng khớp:
    +2 có từ khóa của cột trong dòng (TU_KHOA), +1 từ khóa ở khung kề trái cùng dòng (nhãn "Số / No." rồi số ở khung riêng trên thẻ);
    tờ / thửa bắt buộc có từ khóa (số ngắn xuất hiện khắp trang). Bề ngang thu về đoạn chữ khớp theo tỉ lệ ký tự trong dòng (± nửa ký
    tự), chiều cao lấy cả khung dòng. Nhiều dòng cùng điểm → dòng trên. Không khớp → None."""
    if gia_tri in ('', None) or not khung:
        return None
    tu_khoa = TU_KHOA.get(cot, ())
    tot = None
    for i, d in enumerate(khung):
        g = gon(d[0])
        kq = _khop_dong(cot, gia_tri, g)
        if not kq:
            continue
        diem = 2 if _co_tu_khoa(tu_khoa, g) else 0
        if not diem and tu_khoa:
            for k in khung:
                if k is not d and k[3] <= d[1] + 0.02 and _cung_dong(k, d) and _co_tu_khoa(tu_khoa, gon(k[0])):
                    diem = 1
                    break
        if cot in COT_CAN_TU_KHOA and not diem:
            continue
        if tot is None or diem > tot[0]:
            tot = (diem, i, kq, g)
    if tot is None:
        return None
    _, i, (dau, cuoi), g = tot
    text, x0, y0, x1, y1, _ = khung[i]
    n = max(len(g), 1)
    rong = (x1 - x0) / n
    return [round(max(x0, x0 + (dau - 0.5) * rong), 4), y0, round(min(x1, x0 + (cuoi + 0.5) * rong), 4), y1]


# ---------------------------------------------------------------- ghi vào JSON hồ sơ
KHONG_TIM_KHAC_TRANG = {'C', 'E'}       # mã GCN in nhiều chỗ (bìa, trang 2): chỉ tìm ở trang đã đọc; cột khác không có nguồn → tìm mọi trang


def _hop_le(b):
    return isinstance(b, (list, tuple)) and len(b) == 4 and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in b)


def gan_khung(ho_so, anh_cua, chi_thieu=True, luong=None, cot_bo=COT_KHONG_TIM):
    """Ghi khung dòng + hộp từng ô vào dict JSON hồ sơ (sửa tại chỗ): documents[].pages[].khung = khung_dong(ảnh trang đã xoay theo
    'rotation'); rows[]._fields_src[cột].bbox = tim_khung(...) trên trang đã đọc ô (0–1); cột có giá trị mà không có nguồn (I/J/K/L lấy từ
    thẻ qua merge_cards) → tìm ở mọi trang: GCN trước, GT trước với K / J / I / L; tìm được thì thêm _fields_src[cột] kèm 'tu_khung': True.
    anh_cua(tên file, số trang, góc xoay) → ảnh (PIL / bytes / đường dẫn); ném lỗi → trang đó không có khung (bỏ qua).
    chi_thieu: trang đã có 'khung' giữ nguyên (chạy lại không tính lại). → số trang vừa tính."""
    trang = {}
    tinh = 0
    for doc in ho_so.get('documents', []):
        for pg in doc.get('pages', []):
            if not chi_thieu or not isinstance(pg.get('khung'), list):
                try:
                    pg['khung'] = khung_dong(anh_cua(doc['file'], pg['page'], int(pg.get('rotation') or 0)), luong)
                    tinh += 1
                except Exception:  # noqa: BLE001 — ảnh hỏng / không dựng được: trang không có khung, ô của nó giữ ước lượng
                    continue
            if isinstance(pg.get('khung'), list):
                trang[(doc['file'], pg['page'])] = (doc.get('loai'), pg['khung'])
    gcn, gt = [k for k, (loai, _) in trang.items() if loai != 'GT'], [k for k, (loai, _) in trang.items() if loai == 'GT']
    thu_tu_gcn, thu_tu_gt = gcn + gt, gt + gcn
    for r in ho_so.get('rows', []):
        src = r.get('_fields_src')
        if not isinstance(src, dict):
            src = r['_fields_src'] = {}
        the = None                                    # trang thẻ có số CCCD của dòng → J / K / L tìm ở đó trước (hồ sơ nhiều người)
        for c, v in sorted(r.items(), key=lambda kv: kv[0] != 'I'):
            if c.startswith('_') or c in cot_bo or v in ('', None):
                continue
            s = src.get(c)
            if isinstance(s, dict) and s.get('file') and s.get('page') and not s.get('tu_khung'):
                k = (s['file'], s['page'])
                s['bbox'] = tim_khung(c, v, trang[k][1]) if k in trang else (s.get('bbox') if _hop_le(s.get('bbox')) else None)
                continue
            if c in KHONG_TIM_KHAC_TRANG:
                continue
            uu_tien = ([the] if the else []) + (thu_tu_gt if c in ('I', 'J', 'K', 'L') else thu_tu_gcn)
            for k in uu_tien:
                b = tim_khung(c, v, trang[k][1])
                if b:
                    src[c] = {'file': k[0], 'page': k[1], 'bbox': b, 'conf': None, 'tu_khung': True}
                    if c == 'I':
                        the = k
                    break
            else:
                if isinstance(s, dict) and s.get('tu_khung'):
                    src.pop(c, None)
    return tinh


def thieu_khung(ho_so):
    """JSON hồ sơ còn trang chưa có 'khung' (chưa tính tọa độ)? Trang không OCR được (status != ok) vẫn tính — chữ in vẫn phát hiện được."""
    return any(not isinstance(pg.get('khung'), list) for doc in ho_so.get('documents', []) for pg in doc.get('pages', []))


# ---------------------------------------------------------------- hồ sơ đã OCR: tính từ bản sao PDF cạnh JSON
CANH_ANH = 2000                      # cạnh dài ảnh trang đưa vào RapidOCR (max_side_len của model cũng 2000; khung chuẩn hóa 0–1 nên cỡ không ảnh hưởng)


def anh_trang_pdf(pdf, trang, goc=0, canh=CANH_ANH):
    """Ảnh PIL trang `trang` (1-based) của PDF, cạnh dài ≤ canh, xoay `goc` (PIL, ngược chiều kim đồng hồ — như khung ảnh hiển thị)."""
    import pypdfium2 as pdfium
    pg = pdfium.PdfDocument(str(pdf))[trang - 1]
    w, h = pg.get_size()
    img = pg.render(scale=canh / max(w, h, 1.0)).to_pil().convert('RGB')
    return img.rotate(goc, expand=True) if goc else img


def tinh_json(json_path, luong=None, chi_thieu=True):
    """Tính khung + hộp ô cho một JSON hồ sơ đã OCR (ho_so/<Mã>/<Mã>.json; PDF nằm cùng thư mục) rồi ghi lại qua <tên>.tmp + đổi tên
    (ngắt giữa chừng không để JSON cụt). → số trang vừa tính (0: đã đủ, không ghi). Lỗi đọc JSON → ném."""
    import json
    import os
    p = Path(json_path)
    with open(p, encoding='utf-8') as f:
        hs = json.load(f)
    if chi_thieu and not thieu_khung(hs):
        return 0
    n = gan_khung(hs, lambda f, tr, goc: anh_trang_pdf(p.parent / f, tr, goc), chi_thieu=chi_thieu, luong=luong)
    tmp = p.with_suffix('.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(hs, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)
    return n
