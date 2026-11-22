"""
Logic thuần Python của trang Rà soát OCR (mức cảnh báo của dòng, so sánh thay đổi, bố cục form, ô ngày / diện tích / loại đất,
vị trí ô trên ảnh, bảng trên kho) — máy chủ giao diện (ui/api/routers/ra_soat_ocr.py) dùng; test bằng pytest.
"""

import math
import re
from collections import Counter
import unicodedata
from datetime import date, datetime
from pathlib import Path

from core import paths  # noqa: F401  (đưa scripts/ vào sys.path)
import loi_rust
from ocr import review, validate

# Bảng phím tắt của nút ? (Hướng dẫn và phím tắt). Cách làm (trước 13/11/2026 ở đây) đã sang Hỏi đáp, nhóm huong_dan.NHOM_RA_SOAT —
# bản chỉ Rà soát (không có trang Hỏi đáp) thì máy chủ ghép nhóm đó vào trước bảng này (ui/api/routers/ra_soat_ocr.py).
HUONG_DAN_NGAN = '''| Phím (ngoài ảnh) | |
|---|---|
| `Ctrl+Enter` | Lưu |
| `Ctrl+Shift+Enter` | Lưu và sang dòng kế |

| Phím (bấm vào ảnh trước) | |
|---|---|
| `←` `→` / `PageUp` `PageDown` | Trang trước / sau |
| lăn chuột · `+` `−` | Phóng quanh con trỏ |
| kéo chuột | Di ảnh |
| `Space` (hoặc `0`) / `1` | Vừa khung / kích thước thật |
| `R` | Xoay 90° |
| `T` | Văn bản máy đọc của trang |
| `M` | Mở rộng khung phủ kín cửa sổ (bấm lại / `Esc` để thu) |
| `F` / `Esc` | Toàn màn hình / thoát |'''


@loi_rust.chon('doc_ngay')
def doc_ngay(s, nam=False):
    """Ô ngày (D, J) gõ / dán dạng chữ → date; trống → None. Nhận dd/mm/yyyy (dấu / - . hoặc khoảng trắng, ngày tháng một chữ số),
    ddmmyyyy, yyyy-mm-dd (kèm giờ "00:00:00" khi chép từ Excel), "ngày d tháng m năm yyyy"; mọi năm 1800–2100 (st.date_input cũ chỉ
    cho ±10 năm quanh giá trị). nam=True (ô J): nhận cả năm sinh trơn "1965" → chuỗi năm (GCN chỉ ghi năm sinh, chốt 03/11/2026).
    Sai → ValueError có câu báo. Các cách viết này phải khớp hàm dán ngày ô J của SPA (ui/web/src/components/ra_soat_ocr/ra-soat.ts)."""
    s = unicodedata.normalize('NFC', str(s or '')).strip()
    if not s:
        return None
    if nam and review.nam_sinh(s):
        return s
    if m := re.fullmatch(r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?', s):
        y, mo, d = map(int, m.groups())
    elif m := (re.fullmatch(r'(\d{1,2})\s*[-/.\s]\s*(\d{1,2})\s*[-/.\s]\s*(\d{4})', s) or re.fullmatch(r'(\d{2})(\d{2})(\d{4})', s)
               or re.fullmatch(r'ng[àa]y\s*(\d{1,2})\s*th[áa]ng\s*(\d{1,2})\s*n[ăa]m\s*(\d{4})', s, re.IGNORECASE)):
        d, mo, y = map(int, m.groups())
    elif nam:
        raise ValueError(f'"{s}" không phải ngày đầy đủ dd/mm/yyyy hay năm sinh yyyy')
    else:
        raise ValueError(f'"{s}" không phải ngày đầy đủ dd/mm/yyyy')
    try:
        if not 1800 <= y <= 2100:
            raise ValueError
        return date(y, mo, d)
    except ValueError:
        raise ValueError(f'"{s}" không phải ngày có thật (dd/mm/yyyy)') from None


NGAY_MIN, NGAY_MAX = date(1800, 1, 1), date(2100, 12, 31)      # ô lịch D: mọi năm như doc_ngay (mặc định date_input chỉ ±10 năm)

# Ô J · Ngày sinh: ô chữ gõ / dán tự do (10/11/2026, người dùng yêu cầu "cho phép ngày sinh nhập bất kỳ, cho phép dán — khi dán tự định
# dạng"; từ 03/11 đến 09/11/2026 là ô lịch như D: không gõ được năm trơn, không dán được ngày viết kiểu khác)
COT_NGAY_SINH = 'J'


def ngay_sinh_tu_o(s, goc):
    """Ô J gõ / dán tự do → giá trị ghi bảng, không bao giờ báo lỗi: chữ như lúc hiện (gia_tri_widget) → goc (không đổi); trống → None;
    ngày đủ ở mọi cách viết doc_ngay nhận → date (form hiện lại dd/mm/yyyy); năm trơn → 'yyyy'; chữ khác → giữ nguyên như gõ (NFC) —
    Bước 5 tính J chưa đủ ngày như năm trơn."""
    s = unicodedata.normalize('NFC', str(s or '')).strip()
    if s == gia_tri_widget(COT_NGAY_SINH, goc):
        return goc
    try:
        return doc_ngay(s, nam=True)
    except ValueError:
        return s


def ngay_cho_lich(v):
    """Giá trị ô D trong bảng → (date cho ô lịch | None, năm sinh trơn 'yyyy' | '', chữ cũ không đọc được thành ngày | ''). Ô lịch
    thay ô chữ dd/mm/yyyy từ 03/11/2026 (người dùng yêu cầu; ô J về ô chữ gõ tự do 10/11/2026 — ngay_sinh_tu_o); năm trơn và chữ OCR
    sai không hiện được trên lịch — giữ ở phần tử thứ hai / ba để Lưu không xóa âm thầm."""
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return (v, '', '') if NGAY_MIN <= v <= NGAY_MAX else (None, '', v.isoformat())
    if review.nam_sinh(v):
        return None, review.nam_sinh(v), ''
    s = unicodedata.normalize('NFC', str(v or '')).strip()
    if not s:
        return None, '', ''
    try:
        d = doc_ngay(s)
    except ValueError:
        return None, '', s
    return d, '', ''


def ngay_tu_lich(ngay, dau):
    """Giá trị ghi bảng của ô D từ ô lịch (`ngay`: date | None); `dau` = ngay_cho_lich(giá trị cũ). Chọn ngày → ngày. Lịch trống: giá
    trị cũ là năm trơn / chữ không đọc được (lịch không hiện được) → giữ nguyên; giá trị cũ là ngày (người kiểm xóa) → None."""
    _, nam_dau, chu_cu = dau
    return ngay if ngay is not None else (nam_dau or chu_cu or None)


def chuoi_dien_tich(v):
    """Giá trị ô diện tích (AA, AF) trong bảng → chữ trên ô: dấu chấm thập phân, không nhóm nghìn, bỏ số 0 thừa (95.0 → '95', 3.7606 →
    '3.7606'); chữ lạ (OCR) giữ nguyên. Ô chữ thay st.number_input từ 03/11/2026 — number_input hiện '3,8' theo ngôn ngữ trình duyệt."""
    if v in ('', None):
        return ''
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f'{float(v):.10g}'
    return unicodedata.normalize('NFC', str(v)).strip()


def dien_tich_tu_o(s, goc):
    """Ô diện tích (AA / AF) → giá trị ghi bảng. Chữ như lúc hiện (chuoi_dien_tich(goc)) → goc (không đổi, kể cả chữ OCR lạ); trống →
    None. Dấu phẩy tự đổi (21/11/2026, người dùng: "tự động convert dấu , . thành dấu hợp lệ" — thay quy tắc 03/11 báo lỗi): một dấu
    phẩy, không có dấu chấm → dấu phẩy là phần thập phân ("609,7" → 609.7); có cả hai → dấu đứng sau cùng là phần thập phân, dấu kia nhóm
    nghìn ("1.234,5", "1,234.5" → 1234.5). Còn lại không phải số hay số âm → ValueError có câu báo."""
    s = unicodedata.normalize('NFC', str(s or '')).strip()
    if s == chuoi_dien_tich(goc):
        return goc
    if not s:
        return None
    so = s.replace(' ', '')
    if ',' in so and '.' in so:
        tp = max(so.rfind(','), so.rfind('.'))
        so = so[:tp].replace(',', '').replace('.', '') + '.' + so[tp + 1:]
    elif so.count(',') == 1:
        so = so.replace(',', '.')
    try:
        x = float(so)
    except ValueError:
        raise ValueError(f'"{s}" không phải số (ví dụ 12.5)') from None
    if not math.isfinite(x) or x < 0:
        raise ValueError(f'"{s}" không phải diện tích (số từ 0 trở lên)')
    return x


def tinh_thay_doi(row, vals, status, note):
    """Dict thay đổi gửi review.update_review: chỉ cột khác giá trị đang có (None và '' coi như nhau; chuỗi so và ghi dạng NFC — dán
    chữ gõ dấu tổ hợp vào ô không thành "sửa"), kèm '_trang_thai' / '_ghi_chu' khi đổi."""
    def norm(v):
        return '' if v is None else unicodedata.normalize('NFC', v) if isinstance(v, str) else v
    changes = {c: norm(v) for c, v in vals.items() if norm(v) != norm(row.get(c))}
    if status != row['_trang_thai']:
        changes['_trang_thai'] = status
    if norm(note) != norm(row['_ghi_chu_kiem']):
        changes['_ghi_chu'] = norm(note)
    return changes


def hang_cho_canh_bao(row):
    """Adapter: dòng của read_review(full=True) có _issues là chuỗi ' | ' và không có _fields_src →
    dạng mà review.muc_canh_bao chấp nhận."""
    r = dict(row)
    iss = r.get('_issues') or []
    if isinstance(iss, str):
        iss = [s for s in iss.split(' | ') if s]
    r['_issues'] = iss
    r.setdefault('_fields_src', {})
    return r


def muc_canh_bao(row):
    return review.muc_canh_bao(hang_cho_canh_bao(row))


def ly_do_khong_xoa(rows, row):
    """Vì sao nút 🗑 không xóa dòng `row` (None = xóa được). rows: mọi dòng của bảng (không lọc). Không xóa: dòng không có ID; dòng
    chờ '<Mã>#0' của hồ sơ lỗi khi OCR (Bước 4 tự đặt Loại bỏ khi OCR lại); dòng máy đọc '<Mã>#<n>' cuối cùng của hồ sơ — bảng không
    còn dòng máy đọc nào của hồ sơ thì lần OCR mới sau Bước 4 thêm lại mọi dòng từ JSON (4_ocr_processor can_them). Dòng thêm tay
    '<Mã>#tay<n>' xóa được."""
    _id, ma = row['_id'], row['_ma_ho_so']
    if not _id:
        return 'Dòng không có ID dòng — xóa bằng Excel.'
    if re.fullmatch(r'.+#0', _id):
        return f'{_id} là dòng chờ của hồ sơ lỗi khi OCR — Bước 4 tự đặt Loại bỏ khi OCR lại; không cần thì đặt Loại bỏ.'
    may = re.compile(r'.+#[1-9]\d*')
    if may.fullmatch(_id) and not any(may.fullmatch(r['_id'] or '') for r in rows if r['_ma_ho_so'] == ma and r['_id'] != _id):
        return (f'{_id} là dòng máy đọc cuối cùng của hồ sơ {ma}: xóa thì lần OCR mới sau Bước 4 thêm lại cả hồ sơ — đặt Loại bỏ thay '
                'vì xóa.')
    return None


def dong_chep(row, rows=()):
    """Dòng mới cho nút ➕ Thêm dòng chép (trong form): chép đủ mọi ô dữ liệu của dòng (trang truyền giá trị đang có trên form), cùng Mã
    hồ sơ, File GCN / File GT (ảnh của hồ sơ — file_anh), trạng thái Chưa kiểm (người kiểm sửa Họ tên / CCCD… của người kia rồi đặt
    Đã kiểm), ghi chú nói chép từ dòng nào. Dạng new_rows của update_review / sua_ra_soat_sheets."""
    moi = {c: row.get(c, '') for c, _ in review.DATA_COLUMNS}
    f_gcn, f_gt = file_anh(row, rows)
    moi.update({'_ma_ho_so': row['_ma_ho_so'], '_file_gcn': f_gcn, '_file_gt': f_gt, '_trang_thai': review.STATUS_CHUA,
                '_ghi_chu': f'Chép từ dòng {row["_id"]}'})
    return moi


def file_anh(row, rows):
    """(File GCN, File GT) để hiện ảnh của dòng: dòng tay thêm trước 02/11/2026 không ghi hai cột này → lấy của dòng đầu tiên cùng
    hồ sơ có ghi, để người / thửa thêm tay vẫn thấy ảnh hồ sơ."""
    if row.get('_file_gcn') or row.get('_file_gt'):
        return row.get('_file_gcn', ''), row.get('_file_gt', '')
    for r in rows:
        if r.get('_ma_ho_so') == row.get('_ma_ho_so') and (r.get('_file_gcn') or r.get('_file_gt')):
            return r.get('_file_gcn', ''), r.get('_file_gt', '')
    return '', ''


# Phần đất của form (03/11/2026): Địa chỉ thửa đất (dài) rộng 2/3 hàng cạnh Phân loại thửa đất, rồi Loại đất – Diện tích – Nguồn gốc
# của mỗi loại đất một hàng ba ô (trước hai ô một hàng: Z | AA, AB | AE…, loại đất và diện tích của nó lệch hàng)
# Lần hai (người dùng yêu cầu): loại đất (mã 3 chữ cái) và diện tích (5–6 chữ số) chỉ rộng vừa nội dung — px cố định, ô nguồn gốc giãn
# hết phần còn lại ('stretch'; hàng có 'stretch' vẽ bằng st.container ngang thay vì st.columns tỉ lệ)
HANG_DAT = ((('X', 'AY'), (2, 1)), (('Z', 'AA', 'AB'), (100, 116, 'stretch')), (('AE', 'AF', 'AG'), (100, 116, 'stretch')),
            (('AJ', 'AK', 'AL'), (100, 116, 'stretch')))          # loại đất 3 (cachnhap 05/11/2026)


# Ô dữ liệu còn lại (03/11/2026, người dùng yêu cầu form đỡ phải cuộn — trước hai ô một hàng, 13 hàng cả form): ô ngắn ba ô một
# hàng, ô dài (họ tên, địa chỉ, tên người SD) 2/3 hàng cạnh một ô ngắn; số tờ / số thửa hai ô một hàng — T U · V W (04/11/2026, người
# dùng yêu cầu; trước bốn ô một hàng, nhãn dài chật) — cả form 11 hàng. Thứ tự hàng là thứ tự phím Tab.
# 05/11/2026 (cachnhap): thêm AZ (số CMND trên GCN) cạnh I / J; M về hàng L · M · N
HANG_NGUOI = ((('C', 'D', 'E'), (1, 1, 1)), (('H', 'K'), (2, 1)), (('I', 'J', 'AZ'), (1, 1, 1)), (('L', 'M', 'N'), (2, 1, 1)),
              (('O', 'P'), (2, 1)), (('Q', 'R'), (2, 1)), (('T', 'U'), (1, 1)), (('V', 'W'), (1, 1)))


HANG_NGUOI_DON = ((('C', 'H'), (1, 2)), (('I', 'J', 'K'), (1, 1, 1)), (('L',), (1,)), (('T', 'U'), (1, 1)), (('V', 'W'), (1, 1)))


def hang_form(ddk=False):
    """Bố cục ô dữ liệu của form Rà soát: [(các cột, độ rộng)] — HANG_NGUOI rồi phần đất HANG_DAT; đủ mọi cột của
    review.DATA_COLUMNS trừ cột '_…' (không có trên form), mỗi cột một lần. Độ rộng: tỉ lệ st.columns, hoặc px / 'stretch' khi hàng
    có 'stretch' (ô vừa nội dung + ô giãn). ddk (dòng đơn ĐKĐĐ chưa có GCN, 05/11/2026): không có D / E (ngày cấp, số vào sổ), M / N
    (luôn Cá nhân), O–R (người SD hiện tại), AZ — HANG_NGUOI_DON; C tự tính từ mã xã + V + W, thiếu thì T + U (ô khóa)."""
    return list((HANG_NGUOI_DON if ddk else HANG_NGUOI) + HANG_DAT)


def la_dong_don(row):
    """Dòng thuộc hồ sơ đơn ĐKĐĐ chưa có GCN (ocr/don_dkdd.la_dong_ddk)."""
    from ocr import don_dkdd
    return don_dkdd.la_dong_ddk(row)


def c_dong_don(vals, goc, ma_xa=None):
    """C của dòng đơn khi Lưu: mã xã của địa bàn + V + W đang có trên form, V / W thiếu thì T + U (don_dkdd.c_dong, 19/11/2026) —
    thiếu mã xã hoặc cả hai cặp → ''. Người kiểm sửa tờ / thửa thì C (và tên file xuất ở Bước 5) đổi theo; trang tính sẵn cùng cách
    (ra-soat.ts cDongDon) để C đổi ngay khi gõ. ma_xa=None: mã xã của địa bàn đang làm trên máy (config.doc_ma_xa);
    máy chủ trung tâm truyền mã xã của địa bàn trong CSDL (chuỗi, có thể '')."""
    from ocr import don_dkdd
    import config
    lay = lambda c: vals.get(c, goc.get(c))                 # noqa: E731
    return don_dkdd.c_dong(config.doc_ma_xa() if ma_xa is None else ma_xa, lay('V'), lay('W'), lay('T'), lay('U'))


# Ô Loại đất 1 / 2 / 3: ô chọn mã (phổ biến trước, người dùng chốt 02/11/2026), vẫn gõ được mã khác
COT_LOAI_DAT = ('Z', 'AE', 'AJ')
# Mã loại đất hay gặp (sau các mã đã dùng trong bảng — dem_loai_dat), rồi phần còn lại của danh sách ô Z trong mẫu báo cáo
LOAI_DAT_PHO_BIEN = ('ODT', 'ONT', 'LUK', 'LUC', 'RSX', 'CLN', 'NTS', 'BHK', 'DGT')


def dem_loai_dat(rows):
    """Số lần mỗi giá trị Loại đất (ô Z, AE, AJ — đã chuẩn chữ hoa) có trong bảng rà soát đang mở — mã hay chọn lên đầu danh sách chọn."""
    return Counter(v for r in rows for c in COT_LOAI_DAT if (v := chuan_loai_dat(r.get(c))))


def lua_chon_loai_dat(hien='', ma_khac=(), dem=None):
    """Danh sách chọn của ô Z / AE / AJ (Loại đất) trên form: '' (để trống); rồi giá trị hay dùng trong bảng (dem = dem_loai_dat(dòng): nhiều
    trước, bằng nhau theo thứ tự mã phổ biến rồi A–Z — 03/11/2026, người dùng yêu cầu mã hay chọn hiện lên trên); rồi mã phổ biến còn lại,
    mã khác của land-classification-codes.json (ma_khac, A–Z). Giá trị đang có ngoài danh sách (mã gõ tay, ghép 'ONT+CLN'…) đứng ngay sau
    ô trống để form hiện đúng."""
    goc = [*LOAI_DAT_PHO_BIEN, *sorted(set(ma_khac) - set(LOAI_DAT_PHO_BIEN))]
    vt = {m: i for i, m in enumerate(goc)}
    hay = sorted((m for m, n in (dem or {}).items() if m and n > 0), key=lambda m: (-dem[m], vt.get(m, len(goc)), m))
    ds = ['', *dict.fromkeys([*hay, *goc])]
    return ds if hien in ds else ['', hien, *ds[1:]]


# Ô chọn gõ được (07/11/2026, người dùng yêu cầu): R / M / N danh mục cố định; X (địa chỉ thửa) theo thôn của địa bàn + địa chỉ đang có
# trong bảng. Máy đọc có thể ghi chữ khác danh mục (R "Tặng cho", "Phân chia quyền sử dụng đất chung của hộ gia đình"): giá trị đang có
# ngoài danh sách đứng ngay sau ô trống như ô Loại đất, không bị đổi khi Lưu.
LUA_CHON_CO_DINH = {'I': [validate.I_CHET],                        # I: gõ số CCCD, hoặc chọn Chết (22/11/2026)
                    'R': ['Cho/ Tặng', 'Chuyển Nhượng', 'Thừa Kế'],
                    'M': ['Hộ gia đình', 'Vợ chồng', 'Đồng sử dụng', 'Cộng đồng dân cư', 'Tổ chức', 'Cá nhân'],
                    'N': ['Cá nhân', 'Chủ hộ', 'Chồng', 'Vợ', 'Người đại diện', 'Thành viên'],
                    # Nguồn gốc 1/2/3: sổ đỏ / sổ hồng × đất ở (có thu tiền) / loại khác (không thu tiền) — đúng chữ Bước 5 ghi
                    **{c: list(validate.NGUON_GOC_MAU.values()) for c in ('AB', 'AG', 'AL')}}


def dia_chi_thon():
    """Địa chỉ 2 cấp của từng thôn trong thon.json của địa bàn: "Thôn <thôn>, <xã mới>, <tỉnh mới>" theo config.DIA_CHI_2_CAP (Cẩm Lý:
    "Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh"); địa bàn không có cấu hình → tên có dấu của địa bàn (config.ten_co_dau). Lỗi → []."""
    cfg = paths.config
    try:
        thon = list(cfg.doc_thon())
        c = cfg.dia_chi_2_cap() or {}
        xa, tinh = (c.get('xa_moi'), c.get('tinh_moi')) if c else cfg.ten_co_dau(cfg.DIA_BAN)[::-1]
    except Exception:  # noqa: BLE001 — chưa chọn địa bàn, thiếu thon.json
        return []
    return dia_chi_cac_thon(thon, xa, tinh)


def dia_chi_cac_thon(thon, xa, tinh):
    """Danh sách thôn + xã mới + tỉnh mới → "Thôn <thôn>, <xã mới>, <tỉnh mới>" từng thôn (máy chủ trung tâm gọi với thôn trong CSDL)."""
    return [f'Thôn {t}, {xa}, {tinh}' for t in thon if t]


def dia_chi_cua_thon(thon, ds=None):
    """Địa chỉ 2 cấp của MỘT thôn — đúng phần tử tương ứng của dia_chi_thon() (ds: danh sách đã tính sẵn, khỏi đọc lại). Trang Nhập đơn
    tự điền ô địa chỉ theo thôn đang chọn ở thanh bên (người dùng 11/11/2026: "địa bàn có chọn thôn rồi thì tự fill"). So tên bằng
    config.chuan_tdp; '' khi thon trống (cả xã), thôn không có trong thon.json (TDP của phiên Bước 1) hay địa bàn chưa có danh sách thôn."""
    cfg = paths.config
    khoa = cfg.chuan_tdp(thon or '')
    if not khoa:
        return ''
    try:
        ten = [t for t in cfg.doc_thon() if t]
    except Exception:  # noqa: BLE001 — chưa chọn địa bàn, thiếu thon.json
        return ''
    ds = dia_chi_thon() if ds is None else ds
    return next((dc for t, dc in zip(ten, ds) if cfg.chuan_tdp(t) == khoa), '') if len(ten) == len(ds) else ''


def lua_chon_dia_chi(rows, theo_thon=None):
    """Danh sách gợi ý ô X: chỉ địa chỉ 2 cấp của các thôn mới của xã (theo_thon=None: dia_chi_thon() của địa bàn đang làm trên máy;
    máy chủ trung tâm truyền danh sách của địa bàn trong CSDL). 21/11/2026, người dùng: "chỉ có những thôn mới đang có của xã mới select
    được thôi" — trước đó danh sách còn kèm mọi chữ máy đọc đã có trong bảng ("An Đức, Cẩm Lý, Bắc Ninh", "11"…). Địa bàn chưa có danh
    sách thôn → địa chỉ đã có trong bảng (nhiều trước, bằng nhau A–Z), như cũ. Ô vẫn gõ tay được giá trị ngoài danh sách."""
    thon = dia_chi_thon() if theo_thon is None else theo_thon
    if thon:
        return list(dict.fromkeys(thon))
    dem = Counter(str(r.get('X') or '').strip() for r in rows)
    return sorted((x for x, n in dem.items() if x), key=lambda x: (-dem[x], x))


def dia_chi_cua_phien(ma_phien, thon, ds):
    """Địa chỉ 2 cấp của thôn mà phiên OCR thuộc về — mặc định ô X của form (21/11/2026, người dùng: "mặc định làm ở phiên nào thì sẽ
    chọn thôn đấy"): phiên ocr_<thôn> / ddk_<thôn> (config.phien_ocr_cua / phien_ddk_cua) khớp thôn nào trong `thon` (tên thôn, cùng
    thứ tự `ds` = dia_chi_cac_thon) thì lấy địa chỉ của thôn đó; phiên khác (phien_<ngày>, phiên chia…) hay danh sách lệch → ''."""
    cfg = paths.config
    ten = [t for t in thon if t]
    if len(ten) != len(ds):
        return ''
    for t, dc in zip(ten, ds):
        try:
            if ma_phien in (cfg.phien_ocr_cua(t), cfg.phien_ddk_cua(t)):
                return dc
        except ValueError:                                        # tên thôn không đặt được mã phiên
            continue
    return ''


def lua_chon(cot, hien='', goi_y_x=()):
    """Lựa chọn của ô chọn gõ được theo cột (X và các cột của LUA_CHON_CO_DINH): '' (để trống), giá trị đang có nếu ngoài danh sách, rồi danh sách của cột
    (X: goi_y_x = lua_chon_dia_chi(rows); I / R / M / N: LUA_CHON_CO_DINH)."""
    ds = ['', *dict.fromkeys(goi_y_x if cot == 'X' else LUA_CHON_CO_DINH[cot])]
    return ds if hien in ds else ['', hien, *ds[1:]]


def ma_loai_dat_mau():
    """Mọi mã loại đất (3 chữ) của data/templates/reference/land-classification-codes.json; file thiếu / hỏng → () (ô vẫn có mã
    phổ biến và gõ được mã khác)."""
    import json

    import config
    from ban_do import nhan
    try:
        return tuple(sorted(nhan.ma_loai_dat_tu_json(json.loads(Path(config.LAND_CODES_JSON).read_text(encoding='utf-8')))))
    except (OSError, ValueError):
        return ()


# Ô K · Giới tính (03/11/2026, người dùng yêu cầu): radio Nam / Nữ thay ô chữ
COT_GIOI_TINH = 'K'
GIOI_TINH = ('Nam', 'Nữ')          # danh sách ô K của mẫu báo cáo (sheet TrangThaiXacThucSoGiayTo)


def vi_tri_gioi_tinh(v):
    """Vị trí trong GIOI_TINH của giá trị đang có (nhận cả 'nam', ' NỮ ', 'Nu' gõ tay / máy đọc); trống hay giá trị khác → None: radio
    chưa chọn — trang giữ nguyên giá trị cũ khi người kiểm không chọn (không xóa giá trị lạ lúc Lưu)."""
    return {'nam': 0, 'nữ': 1, 'nu': 1}.get(unicodedata.normalize('NFC', str(v or '')).strip().lower())


@loi_rust.chon('chuan_loai_dat')
def chuan_loai_dat(v):
    """Giá trị ô chọn Loại đất → chuỗi ghi bảng: chưa chọn (None) → ''; mã gõ tay viết thường ('odt') → chữ hoa; chữ khác giữ nguyên."""
    s = str(v or '').strip()
    return s.upper() if re.fullmatch(r'[A-Za-z]{2,4}', s) else s


# ---------- dòng bảng ↔ form (dùng chung: máy chủ giao diện ui/api/routers/ra_soat_ocr.py và máy chủ trung tâm trung_tam/ra_soat.py) ----------
COT_FORM = [c for c, _ in review.DATA_COLUMNS if not c.startswith('_')]


class FormSai(ValueError):
    """Giá trị form không ghi được: `truong` ('form', 'form.D', 'form.K') + câu cho người dùng — máy chủ đổi thành 422."""

    def __init__(self, truong, cau):
        super().__init__(cau)
        self.truong, self.cau = truong, cau


def _nfc(s):
    return unicodedata.normalize('NFC', str(s if s is not None else '')).strip()


def o_ngay_D(v):
    """(giá trị ô lịch 'yyyy-mm-dd' | '', tooltip) cho ô D. Ngày ngoài 1800–2100, năm trơn, chữ không đọc được → lịch trống + tooltip."""
    ngay, nam, chu = ngay_cho_lich(v)
    if ngay is not None:
        return ngay.isoformat(), None
    cu = nam or chu
    return '', (f'Giá trị cũ không đọc được thành ngày: "{cu}" — chọn ngày đúng' if cu else None)


def dong_json(r, cung_ho_so):
    """Một dòng bảng → JSON cho form (giá trị đã ở dạng ô hiển thị) + mức cảnh báo, loại dòng, lý do không xóa."""
    o = {'_id': r['_id'], '_ma_ho_so': r['_ma_ho_so'], '_trang_thai': r['_trang_thai'], '_ghi_chu_kiem': r.get('_ghi_chu_kiem') or '',
         '_phan_loai': r.get('_phan_loai') or '', '_issues': [x for x in str(r.get('_issues') or '').split(' | ') if x],
         '_yellow': sorted(r.get('_yellow') or ()), 'muc': muc_canh_bao(r), 'la_dong_don': bool(la_dong_don(r)),
         'ly_do_khong_xoa': ly_do_khong_xoa(cung_ho_so, r) or ''}
    for c in COT_FORM:
        v = r.get(c, '')
        if c == 'D':
            o[c], goi_y = o_ngay_D(v)
            if goi_y:
                o['_goi_y_D'] = goi_y
        else:
            o[c] = gia_tri_widget(c, v)
    return o


def gia_tri_D(s, goc):
    """Ô lịch D: '' hoặc 'yyyy-mm-dd' (ô date của trình duyệt). Trống: giá trị cũ là năm trơn / chữ → giữ; là ngày trong 1800–2100 →
    xóa (người kiểm xóa); là ngày ngoài khoảng (lịch không hiện được) → giữ (A1 — bản Streamlit xóa ở mọi lần Lưu)."""
    s = _nfc(s)
    if not s:
        if isinstance(goc, date) and not (NGAY_MIN <= goc <= NGAY_MAX):
            return goc
        return ngay_tu_lich(None, ngay_cho_lich(goc))
    try:
        d = date.fromisoformat(s)
    except ValueError:
        raise FormSai('form.D', f'"{s}" không phải ngày (yyyy-mm-dd)') from None
    if not (NGAY_MIN <= d <= NGAY_MAX):
        raise FormSai('form.D', 'Ngày phải trong khoảng năm 1800–2100.')
    return d


def gia_tri_form(form, goc, la_don, ma_xa=None):
    """Giá trị thô của form → giá trị ghi bảng (05 mục 9 "Đổi giá trị form"). → (vals, lỗi diện tích). Cột không thuộc form của loại
    dòng → FormSai (B1); dòng đơn: C do máy chủ tính (c_dong_don, ma_xa như ở đó), bỏ C trình duyệt gửi."""
    cot_form = [c for hang, _ in hang_form(la_don) for c in hang]
    la = [c for c in form if c not in cot_form]
    if la:
        raise FormSai('form', f'Cột không có trên form của dòng này: {", ".join(sorted(la))[:80]}')
    vals, loi_so = {}, []
    for c, s in form.items():
        g = goc.get(c)
        if c == 'C' and la_don:
            continue
        if c == 'D':
            vals[c] = gia_tri_D(s, g)
        elif c == COT_NGAY_SINH:
            vals[c] = ngay_sinh_tu_o(s, g)
        elif c in review.NUM_COLS:
            try:
                vals[c] = dien_tich_tu_o(s, g)
            except ValueError as e:
                loi_so.append(f'{c}: {e}')
        elif c == COT_GIOI_TINH:
            v = _nfc(s)
            if v == _nfc(g):                                 # giá trị đang có gửi lại nguyên (kể cả giá trị lạ) → không đổi
                v = ''
            if v and v not in GIOI_TINH:
                raise FormSai('form.K', 'Giới tính phải là Nam hoặc Nữ (để trống = giữ nguyên).')
            vals[c] = v if v else g                         # chưa chọn → giữ nguyên giá trị cũ, kể cả giá trị lạ (D.14)
        elif c in COT_LOAI_DAT:
            vals[c] = chuan_loai_dat(s)
        else:
            vals[c] = _nfc(s)
    if la_don and not loi_so:
        vals['C'] = c_dong_don(vals, goc, ma_xa)
    return vals, sorted(loi_so)


# ---------- vị trí ô trên ảnh trang (08/11/2026) ----------
# OCR bằng LLM không trả tọa độ; ho_so/<mã>.json chỉ ghi file + trang đã đọc mỗi ô (_fields_src → images.ho_so_nguon_o). Vị trí dọc
# ƯỚC LƯỢNG theo thứ tự dòng trong văn bản OCR của trang (model chép từ trên xuống: dòng thứ i trong n dòng ≈ i/n chiều cao trang;
# trang GCN chỉnh theo bố cục — _y_uoc_luong) nên khung ảnh phóng vào một dải gần đúng, không phải ô chính xác. Dòng chọn = dòng có giá trị ô (điểm 2) + từ khóa của cột (điểm 1);
# trang ưu tiên: trang đã đọc ô (_fields_src), rồi GCN trước GT (K giới tính: GT trước — GCN không ghi).
NEO_O = {'C': ('so phat hanh', 'seri'), 'D': ('ngay', 'thang'), 'E': ('so vao so',), 'H': ('ong ', 'ba ', 'ho va ten', 'nguoi su dung dat'),
         'I': ('cccd', 'cmnd', 'dinh danh', 'so / no', 'can cuoc'), 'J': ('ngay sinh', 'sinh nam', 'nam sinh'), 'K': ('gioi tinh',),
         'L': ('thuong tru', 'dia chi'), 'M': ('nguoi su dung dat',), 'N': ('nguoi su dung dat',),
         'O': ('bien dong', 'chuyen nhuong', 'thua ke', 'tang cho'), 'P': ('bien dong', 'cccd', 'cmnd'), 'Q': ('bien dong', 'dia chi'),
         'R': ('bien dong', 'chuyen nhuong', 'thua ke', 'tang cho'), 'T': ('to ban do',), 'V': ('to ban do',), 'U': ('thua dat so', 'thua so'),
         'W': ('thua dat so', 'thua so'), 'X': ('dia chi thua', 'dia chi'), 'Z': ('loai dat', 'muc dich'), 'AE': ('loai dat', 'muc dich'),
         'AJ': ('loai dat', 'muc dich'), 'AA': ('dien tich',), 'AF': ('dien tich',), 'AK': ('dien tich',), 'AB': ('nguon goc',),
         'AG': ('nguon goc',), 'AL': ('nguon goc',), 'AZ': ('cmnd', 'cccd')}
TEN_LOAI_DAT = {'ONT': 'o tai nong thon', 'ODT': 'o tai do thi', 'CLN': 'cay lau nam', 'LUC': 'trong lua', 'LUK': 'trong lua',
                'BHK': 'hang nam', 'NTS': 'thuy san', 'RSX': 'rung san xuat', 'DGT': 'giao thong'}
UU_TIEN_GT = {'K'}


def _gon(s):
    """Bỏ dấu (đ → d), chữ thường, gọn khoảng trắng — để so giá trị ô với dòng văn bản OCR."""
    s = unicodedata.normalize('NFD', str(s or '')).replace('đ', 'd').replace('Đ', 'D')
    return re.sub(r'\s+', ' ', ''.join(ch for ch in s if not unicodedata.combining(ch)).lower()).strip()


def _ngay_o(v):
    """(ngày, tháng, năm) của ô ngày: date, 'yyyy-mm-dd', 'dd/mm/yyyy'; chỉ năm → (None, None, năm); khác → None."""
    if isinstance(v, date):
        return v.day, v.month, v.year
    s = str(v or '').strip()
    if m := re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})', s):
        return int(m[3]), int(m[2]), int(m[1])
    if m := re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', s):
        return int(m[1]), int(m[2]), int(m[3])
    return (None, None, int(s)) if re.fullmatch(r'(18|19|20)\d\d', s) else None


def khop_gia_tri(c, v, g):
    """Dòng văn bản OCR đã _gon (`g`) có chứa giá trị `v` của cột `c`? Ngày: đủ ngày + tháng + năm (chỉ năm: năm); diện tích: số với
    dấu , hoặc . ("400,0m²" khớp 400.0, không khớp 3573,2 với 3573); mã loại đất: mã hoặc tên ("Đất ở tại nông thôn"); mã / số giấy tờ:
    so chữ số bỏ khoảng cách ("0240 7000 0050" khớp 024070000050), số ngắn (tờ, thửa) phải là từ riêng; chữ: cả chuỗi hoặc ≥ 60 % từ."""
    if c in review.DATE_COLS:
        n = _ngay_o(v)
        if not n or not re.search(rf'(?<!\d){n[2]}(?!\d)', g):
            return False
        return n[0] is None or bool(re.search(rf'(?<!\d)0?{n[0]}(?!\d)', g) and re.search(rf'(?<!\d)0?{n[1]}(?!\d)', g))
    if c in review.NUM_COLS:
        try:
            x = float(str(v).replace(',', '.'))
        except ValueError:
            return False
        if x.is_integer():
            return bool(re.search(rf'(?<![\d.,]){int(x)}(?:[.,]0+)?(?!\d|[.,]\d)', g))
        a, b = repr(x).split('.')
        return bool(re.search(rf'(?<![\d.,]){a}[.,]{b}0*(?!\d)', g))
    gv = _gon(v)
    if not gv:
        return False
    if c in COT_LOAI_DAT:
        ten = TEN_LOAI_DAT.get(str(v).strip().upper())
        return bool(ten and ten in g) or bool(re.search(rf'(?<![a-z]){re.escape(gv)}(?![a-z])', g))
    if c in review.TEXT_COLS:
        so = re.sub(r'\W+', '', gv)
        if not so:
            return False
        if len(so) < 4:
            return bool(re.search(rf'(?<!\w){re.escape(so)}(?!\w)', g))
        return so in re.sub(r'\W+', '', g)
    if gv in g if len(gv) >= 3 else re.search(rf'(?<!\w){re.escape(gv)}(?!\w)', g):     # chữ ngắn (1–2 ký tự) phải là từ riêng
        return True
    tu = [t for t in gv.split() if len(t) >= 2]
    return len(tu) >= 2 and sum(t in g for t in tu) >= max(2, math.ceil(0.6 * len(tu)))


def vi_tri_o(row, trang, nguon=None, khung=None):
    """Vị trí của mỗi ô dữ liệu trên ảnh trang. trang: [(k 'file#trang', kind 'gcn'|'gt', text OCR)] theo thứ tự khung ảnh;
    nguon: {cột: k} trang đã đọc ô (images.ho_so_nguon_o của dòng); khung: {cột: {'k', 'bbox'}} hộp thật 0–1 (images.ho_so_khung_o —
    RapidOCR, 08/11/2026). → {cột: {'k': k, 'y': 0–1 (tâm dải), 'dong': dòng văn bản}} ước lượng theo văn bản; ô có hộp thật thêm
    'bbox' (k, y theo hộp; 'dong' chỉ giữ khi cùng trang — khung ảnh vẽ khung đỏ thay dải vàng); không tìm được dòng mà biết trang →
    chỉ {'k'}; ô trống và không biết trang → bỏ."""
    nguon, khung = nguon or {}, khung or {}
    ks = {k for k, _, _ in trang}
    dong_trang = [(k, kind, [(d, _gon(d)) for d in (text or '').split('\n') if d.strip()]) for k, kind, text in trang]
    out = {}
    for c, _ in review.DATA_COLUMNS:
        if c.startswith('_'):
            continue
        v, neo, tot = row.get(c), NEO_O.get(c, ()), None
        if v not in ('', None):
            thu_tu = sorted(dong_trang, key=lambda t: (t[0] != nguon.get(c), (t[1] == 'gt') != (c in UU_TIEN_GT)))
            for k, _, ds in thu_tu:
                for i, (d, g) in enumerate(ds):
                    diem = (2 if khop_gia_tri(c, v, g) else 0) + (1 if any(n in g for n in neo) else 0)
                    if diem and (tot is None or diem > tot[0]):
                        tot = (diem, k, _y_uoc_luong(ds, i), d)
                if tot and tot[0] == 3:
                    break
        if tot:
            out[c] = {'k': tot[1], 'y': tot[2], 'dong': tot[3]}
        elif nguon.get(c) in ks:
            out[c] = {'k': nguon[c]}
        h = khung.get(c)
        if h and h.get('k') in ks and v not in ('', None):
            b = [round(float(x), 4) for x in h['bbox']]
            o = out.setdefault(c, {})
            if o.get('k') != h['k']:
                o.pop('dong', None)
            o.update(k=h['k'], bbox=b, y=round((b[1] + b[3]) / 2, 3))
    return out


def _y_uoc_luong(ds, i):
    """Tâm dải ước lượng (0–1) của dòng i trong các dòng `ds` (đã _gon) của trang: tỉ lệ dòng (i + 0,5) / n. Trang GCN (quốc hiệu đầu
    trang và có mục "1. …"): quốc hiệu + tiêu đề + quốc huy chiếm ~0,3 trang mà chỉ vài dòng, các mục 1–3 là chữ dày ngay sau đó
    (~0,025 trang mỗi dòng), phần dưới (sơ đồ, chữ ký, số seri) thưa → max(0,3 + 0,025·(i − dòng mục 1), tỉ lệ dòng): đo trên GCN thật
    08/11/2026 dòng tên chủ ~0,33 (tỉ lệ dòng cho 0,24), dòng thửa đất ~0,45, dòng ngày ký ~0,72 (tỉ lệ dòng đúng). Thẻ CCCD: tỉ lệ dòng."""
    y = (i + 0.5) / len(ds)
    if any('cong hoa xa hoi' in g for _, g in ds[:2]):
        muc1 = next((j for j, (_, g) in enumerate(ds) if re.match(r'1\.\s', g)), None)
        if muc1 is not None and i >= muc1:
            y = max(y, 0.3 + 0.025 * (i - muc1))
    return round(min(y, 0.97), 3)


def gia_tri_widget(col, v):
    """Giá trị khởi tạo cho widget theo loại cột (ngày → chuỗi 'dd/mm/yyyy', năm trơn → năm; J còn nhận chữ gõ tự do → nguyên chữ; diện
    tích → chữ dấu chấm thập phân, còn lại → str)."""
    if col in review.DATE_COLS:
        if isinstance(v, date):
            return v.strftime('%d/%m/%Y')
        return review.nam_sinh(v) or (str(v or '').strip() if col == COT_NGAY_SINH else '')
    if col in review.NUM_COLS:
        return chuoi_dien_tich(v)
    return str(v or '')


# ---------- chế độ kho Drive (KHO_BACKEND=drive): bảng là Google Sheet, ảnh trang đọc từ kho vào bộ nhớ ----------


def ket_noi_kho():
    """(Kho, Bang) bằng Gmail đang đăng nhập máy này; việc 'ra_soat' ghi vào tab _NHAT_KY của bảng."""
    import kho
    return kho.mo_kho_bang('nguoi', 'ra_soat')


def xep_dong(rows):
    """Dòng bảng trên kho theo (Mã hồ sơ, n) như bảng một máy: phiên nhiều máy thêm dòng lên Sheet theo thứ tự hồ sơ xong
    (kho/dieu_phoi) và app không sắp xếp lại Sheet đang có người sửa. Dòng thêm tay (<Mã>#tay<n>) sau dòng máy của cùng hồ sơ."""
    def khoa(r):
        m = re.fullmatch(r'.*#(tay)?(\d+)', str(r.get('_id') or ''))
        return r.get('_ma_ho_so') or '', (1 if m[1] else 0, int(m[2])) if m else (2, 0)
    return sorted(rows, key=khoa)


def ten_bang(h):
    """Tên hiển thị của bảng rà soát: file xlsx (Path) hoặc Google Sheet trên kho (TepKho, tên logic có .xlsx)."""
    from kho import dinh_danh as dd
    return h.name if hasattr(h, 'name') else dd.ten(h.duong_dan)


def phien_kho(k, dia_ban):
    """[(mã phiên, [TepKho bảng rà soát mới sửa trước])] của địa bàn trên kho — chỉ phiên đã có bảng, phiên mới sửa trước."""
    from kho import dinh_danh as dd
    goc = f'{dia_ban}/dot'
    if k.thong_tin(goc) is None:
        return []
    out = []
    for d in k.liet_ke(goc):
        if d.kieu != dd.THU_MUC:
            continue
        bang = sorted((x for x in k.liet_ke(d.duong_dan) if x.kieu == dd.SHEET and dd.ten(x.duong_dan).startswith('ra_soat')),
                      key=lambda x: x.sua_luc, reverse=True)
        if bang:
            out.append((dd.ten(d.duong_dan), bang))
    return sorted(out, key=lambda x: x[1][0].sua_luc, reverse=True)


def trang_kho(k, dia_ban, ma_phien, ma_ho_so, file_gcn, file_gt):
    """Như image_viewer.danh_sach_trang nhưng trên kho (một lượt liệt kê thư mục hồ sơ; số trang đọc từ bản sao PDF tải về bộ nhớ):
    → ([{'kind', 'file', 'tep': TepKho PDF, 'page', 'label', 'k'}], TepKho JSON hồ sơ hoặc None)."""
    from kho import dinh_danh as dd
    from ocr import ingest

    from core import image_viewer, images
    thu_muc = f'{dia_ban}/dot/{ma_phien}/ho_so/{ingest.ten_thu_muc_ho_so(ma_ho_so)}'
    ds = {dd.ten(x.duong_dan): x for x in k.liet_ke(thu_muc)} if k.thong_tin(thu_muc) else {}
    out = []
    for kind, gia_tri in (('gcn', file_gcn), ('gt', file_gt)):
        pgs = []
        for f in image_viewer.tach_file(gia_tri):
            t = ds.get(f)
            if t is not None:
                pgs += [(f, n, t) for n in range(1, images.so_trang(k.doc_bytes(t.duong_dan)) + 1)]
        for i, (f, page, t) in enumerate(pgs, 1):
            out.append({'kind': kind, 'file': f, 'tep': t, 'page': page, 'label': f'{kind.upper()} {i}/{len(pgs)}', 'k': f'{f}#{page}'})
    return out, ds.get(f'{ingest.safe_stem(ma_ho_so)}.json')


def da_lam_cua_phien(rows, nguon=None):
    """Hồ sơ của bảng rà soát có trong danh sách đã làm của địa bàn (da_lam.py — Biểu 1, 07/11/2026) → {'ten': tên file, 'canh_bao': câu
    khi khai mà không đọc được, 'ma': {mã hồ sơ: [dòng Biểu 1]} (khớp theo C sau rà soát rồi mã hồ sơ — Bước 5 không xuất, Bước 4 không
    OCR lại), 'to_thua': [(ID, V_W, mã Biểu 1, dòng)] (dòng còn lại có tờ/thửa V/W trùng một dòng GCN của danh sách dưới mã khác — chỉ
    báo)}. Dòng Loại bỏ không xét; chưa khai danh sách → mọi mục trống. nguon=None: danh sách của địa bàn đang làm trên máy
    (da_lam.hay_none); máy chủ trung tâm truyền (DaLam dựng từ CSDL | None, câu cảnh báo)."""
    import da_lam
    dl, canh = da_lam.hay_none() if nguon is None else nguon
    out = {'ten': dl.ten if dl is not None else '', 'canh_bao': canh, 'ma': {}, 'to_thua': []}
    if dl is None:
        return out
    for r in rows:
        if r.get('_trang_thai') == review.STATUS_LOAI:
            continue
        ds = dl.dong_cua_ma(r.get('C')) or dl.dong_cua_ma(r.get('_ma_ho_so'))
        if ds:
            out['ma'].setdefault(r['_ma_ho_so'], [d['dong'] for d in ds])
            continue
        d = next(iter(dl.theo_to_thua(r.get('V'), r.get('W'))), None)
        if d is not None and d['ma']:
            out['to_thua'].append((r.get('_id'), d['to_thua'], d['ma'], d['dong']))
    return out
