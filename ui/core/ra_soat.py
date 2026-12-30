"""
Logic thuần Python của trang Rà soát OCR (mức cảnh báo của dòng, so sánh thay đổi, bố cục form, ô ngày / diện tích / loại đất,
vị trí ô trên ảnh) — máy chủ giao diện (ui/api/routers/ra_soat_ocr.py) dùng; test bằng pytest.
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

# Bảng phím tắt của nút ? (Hướng dẫn và phím tắt). Cách làm (trước 13/11/2026 ở đây) đã sang Hỏi đáp, nhóm huong_dan.REVIEW_GROUP —
# bản chỉ Rà soát (không có trang Hỏi đáp) thì máy chủ ghép nhóm đó vào trước bảng này (ui/api/routers/ra_soat_ocr.py).
SHORTCUT_TABLE = '''| Phím (ngoài ảnh) | |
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


@loi_rust.choose('doc_ngay')
def parse_date(text, year_only=False):
    """Ô ngày (D, J) gõ / dán dạng chữ → date; trống → None. Nhận dd/mm/yyyy (dấu / - . hoặc khoảng trắng, ngày tháng một chữ số),
    ddmmyyyy, yyyy-mm-dd (kèm giờ "00:00:00" khi chép từ Excel), "ngày d tháng m năm yyyy"; mọi năm 1800–2100 (st.date_input cũ chỉ
    cho ±10 năm quanh giá trị). year_only=True (ô J): nhận cả năm sinh trơn "1965" → chuỗi năm (GCN chỉ ghi năm sinh, chốt 03/11/2026).
    Sai → ValueError có câu báo. Các cách viết này phải khớp hàm dán ngày ô J của SPA (ui/web/src/components/ra_soat_ocr/ra-soat.ts)."""
    text = unicodedata.normalize('NFC', str(text or '')).strip()
    if not text:
        return None
    if year_only and review.birth_year(text):
        return text
    if match := re.fullmatch(r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?', text):
        year, month, day = map(int, match.groups())
    elif match := (re.fullmatch(r'(\d{1,2})\s*[-/.\s]\s*(\d{1,2})\s*[-/.\s]\s*(\d{4})', text) or re.fullmatch(r'(\d{2})(\d{2})(\d{4})', text)
               or re.fullmatch(r'ng[àa]y\s*(\d{1,2})\s*th[áa]ng\s*(\d{1,2})\s*n[ăa]m\s*(\d{4})', text, re.IGNORECASE)):
        day, month, year = map(int, match.groups())
    elif year_only:
        raise ValueError(f'"{text}" không phải ngày đầy đủ dd/mm/yyyy hay năm sinh yyyy')
    else:
        raise ValueError(f'"{text}" không phải ngày đầy đủ dd/mm/yyyy')
    try:
        if not 1800 <= year <= 2100:
            raise ValueError
        return date(year, month, day)
    except ValueError:
        raise ValueError(f'"{text}" không phải ngày có thật (dd/mm/yyyy)') from None


DATE_MIN, DATE_MAX = date(1800, 1, 1), date(2100, 12, 31)      # ô lịch D: mọi năm như doc_ngay (mặc định date_input chỉ ±10 năm)

# Ô J · Ngày sinh: ô chữ gõ / dán tự do (10/11/2026, người dùng yêu cầu "cho phép ngày sinh nhập bất kỳ, cho phép dán — khi dán tự định
# dạng"; từ 03/11 đến 09/11/2026 là ô lịch như D: không gõ được năm trơn, không dán được ngày viết kiểu khác)
BIRTH_DATE_COLUMN = 'J'


def birth_date_from_input(text, original):
    """Ô J gõ / dán tự do → giá trị ghi bảng, không bao giờ báo lỗi: chữ như lúc hiện (gia_tri_widget) → original (không đổi); trống → None;
    ngày đủ ở mọi cách viết doc_ngay nhận → date (form hiện lại dd/mm/yyyy); năm trơn → 'yyyy'; chữ khác → giữ nguyên như gõ (NFC) —
    Bước 5 tính J chưa đủ ngày như năm trơn."""
    text = unicodedata.normalize('NFC', str(text or '')).strip()
    if text == widget_value(BIRTH_DATE_COLUMN, original):
        return original
    try:
        return parse_date(text, True)
    except ValueError:
        return text


def date_for_picker(value):
    """Giá trị ô D trong bảng → (date cho ô lịch | None, năm sinh trơn 'yyyy' | '', chữ cũ không đọc được thành ngày | ''). Ô lịch
    thay ô chữ dd/mm/yyyy từ 03/11/2026 (người dùng yêu cầu; ô J về ô chữ gõ tự do 10/11/2026 — ngay_sinh_tu_o); năm trơn và chữ OCR
    sai không hiện được trên lịch — giữ ở phần tử thứ hai / ba để Lưu không xóa âm thầm."""
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return (value, '', '') if DATE_MIN <= value <= DATE_MAX else (None, '', value.isoformat())
    if review.birth_year(value):
        return None, review.birth_year(value), ''
    text = unicodedata.normalize('NFC', str(value or '')).strip()
    if not text:
        return None, '', ''
    try:
        parsed = parse_date(text)
    except ValueError:
        return None, '', text
    return parsed, '', ''


def date_from_picker(picked_date, previous):
    """Giá trị ghi bảng của ô D từ ô lịch (`picked_date`: date | None); `previous` = ngay_cho_lich(giá trị cũ). Chọn ngày → ngày. Lịch trống: giá
    trị cũ là năm trơn / chữ không đọc được (lịch không hiện được) → giữ nguyên; giá trị cũ là ngày (người kiểm xóa) → None."""
    _, year_only, old_text = previous
    return picked_date if picked_date is not None else (year_only or old_text or None)


def area_text(value):
    """Giá trị ô diện tích (AA, AF) trong bảng → chữ trên ô: dấu chấm thập phân, không nhóm nghìn, bỏ số 0 thừa (95.0 → '95', 3.7606 →
    '3.7606'); chữ lạ (OCR) giữ nguyên. Ô chữ thay st.number_input từ 03/11/2026 — number_input hiện '3,8' theo ngôn ngữ trình duyệt."""
    if value in ('', None):
        return ''
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'{float(value):.10g}'
    return unicodedata.normalize('NFC', str(value)).strip()


def area_from_input(text, original):
    """Ô diện tích (AA / AF) → giá trị ghi bảng. Chữ như lúc hiện (chuoi_dien_tich(original)) → original (không đổi, kể cả chữ OCR lạ); trống →
    None. Dấu phẩy tự đổi (21/11/2026, người dùng: "tự động convert dấu , . thành dấu hợp lệ" — thay quy tắc 03/11 báo lỗi): một dấu
    phẩy, không có dấu chấm → dấu phẩy là phần thập phân ("609,7" → 609.7); có cả hai → dấu đứng sau cùng là phần thập phân, dấu kia nhóm
    nghìn ("1.234,5", "1,234.5" → 1234.5). Còn lại không phải số hay số âm → ValueError có câu báo."""
    text = unicodedata.normalize('NFC', str(text or '')).strip()
    if text == area_text(original):
        return original
    if not text:
        return None
    number_text = text.replace(' ', '')
    if ',' in number_text and '.' in number_text:
        decimal_pos = max(number_text.rfind(','), number_text.rfind('.'))
        number_text = number_text[:decimal_pos].replace(',', '').replace('.', '') + '.' + number_text[decimal_pos + 1:]
    elif number_text.count(',') == 1:
        number_text = number_text.replace(',', '.')
    try:
        amount = float(number_text)
    except ValueError:
        raise ValueError(f'"{text}" không phải số (ví dụ 12.5)') from None
    if not math.isfinite(amount) or amount < 0:
        raise ValueError(f'"{text}" không phải diện tích (số từ 0 trở lên)')
    return amount


def row_changes(row, values, status, note):
    """Dict thay đổi gửi review.update_review: chỉ cột khác giá trị đang có (None và '' coi như nhau; chuỗi so và ghi dạng NFC — dán
    chữ gõ dấu tổ hợp vào ô không thành "sửa"), kèm '_trang_thai' / '_ghi_chu' khi đổi."""
    def norm(value):
        return '' if value is None else unicodedata.normalize('NFC', value) if isinstance(value, str) else value
    changes = {column: norm(value) for column, value in values.items() if norm(value) != norm(row.get(column))}
    if status != row['_trang_thai']:
        changes['_trang_thai'] = status
    if norm(note) != norm(row['_ghi_chu_kiem']):
        changes['_ghi_chu'] = norm(note)
    return changes


def warning_row(row):
    """Adapter: dòng của read_review(full=True) có _issues là chuỗi ' | ' và không có _fields_src →
    dạng mà review.warning_level chấp nhận."""
    copy_row = dict(row)
    issues = copy_row.get('_issues') or []
    if isinstance(issues, str):
        issues = [issue for issue in issues.split(' | ') if issue]
    copy_row['_issues'] = issues
    copy_row.setdefault('_fields_src', {})
    return copy_row


@loi_rust.choose('muc_canh_bao')
def warning_level(row):
    return review.warning_level(warning_row(row))


def delete_block_reason(rows, row):
    """Vì sao nút 🗑 không xóa dòng `row` (None = xóa được). rows: mọi dòng của bảng (không lọc). Không xóa: dòng không có ID; dòng
    chờ '<Mã>#0' của hồ sơ lỗi khi OCR (Bước 4 tự đặt Loại bỏ khi OCR lại); dòng máy đọc '<Mã>#<n>' cuối cùng của hồ sơ — bảng không
    còn dòng máy đọc nào của hồ sơ thì lần OCR mới sau Bước 4 thêm lại mọi dòng từ JSON (4_ocr_processor can_them). Dòng thêm tay
    '<Mã>#tay<n>' xóa được."""
    row_id, record_code = row['_id'], row['_ma_ho_so']
    if not row_id:
        return 'Dòng không có ID dòng — xóa bằng Excel.'
    if re.fullmatch(r'.+#0', row_id):
        return f'{row_id} là dòng chờ của hồ sơ lỗi khi OCR — Bước 4 tự đặt Loại bỏ khi OCR lại; không cần thì đặt Loại bỏ.'
    machine_re = re.compile(r'.+#[1-9]\d*')
    if machine_re.fullmatch(row_id) and not any(machine_re.fullmatch(other['_id'] or '') for other in rows if other['_ma_ho_so'] == record_code and other['_id'] != row_id):
        return (f'{row_id} là dòng máy đọc cuối cùng của hồ sơ {record_code}: xóa thì lần OCR mới sau Bước 4 thêm lại cả hồ sơ — đặt Loại bỏ thay '
                'vì xóa.')
    return None


def copied_row(row, rows=()):
    """Dòng mới cho nút ➕ Thêm dòng chép (trong form): chép đủ mọi ô dữ liệu của dòng (trang truyền giá trị đang có trên form), cùng Mã
    hồ sơ, File GCN / File GT (ảnh của hồ sơ — file_anh), trạng thái Chưa kiểm (người kiểm sửa Họ tên / CCCD… của người kia rồi đặt
    Đã kiểm), ghi chú nói chép từ dòng nào. Dạng new_rows của update_review."""
    new_row = {column: row.get(column, '') for column, _ in review.DATA_COLUMNS}
    gcn_file, gt_file = image_files(row, rows)
    new_row.update({'_ma_ho_so': row['_ma_ho_so'], '_file_gcn': gcn_file, '_file_gt': gt_file, '_trang_thai': review.STATUS_PENDING,
                '_ghi_chu': f'Chép từ dòng {row["_id"]}'})
    return new_row


def image_files(row, rows):
    """(File GCN, File GT) để hiện ảnh của dòng: dòng tay thêm trước 02/11/2026 không ghi hai cột này → lấy của dòng đầu tiên cùng
    hồ sơ có ghi, để người / thửa thêm tay vẫn thấy ảnh hồ sơ."""
    if row.get('_file_gcn') or row.get('_file_gt'):
        return row.get('_file_gcn', ''), row.get('_file_gt', '')
    for other in rows:
        if other.get('_ma_ho_so') == row.get('_ma_ho_so') and (other.get('_file_gcn') or other.get('_file_gt')):
            return other.get('_file_gcn', ''), other.get('_file_gt', '')
    return '', ''


# Phần đất của form (03/11/2026): Địa chỉ thửa đất (dài) rộng 2/3 hàng cạnh Phân loại thửa đất, rồi Loại đất – Diện tích – Nguồn gốc
# của mỗi loại đất một hàng ba ô (trước hai ô một hàng: Z | AA, AB | AE…, loại đất và diện tích của nó lệch hàng)
# Lần hai (người dùng yêu cầu): loại đất (mã 3 chữ cái) và diện tích (5–6 chữ số) chỉ rộng vừa nội dung — px cố định, ô nguồn gốc giãn
# hết phần còn lại ('stretch'; hàng có 'stretch' vẽ bằng st.container ngang thay vì st.columns tỉ lệ)
LAND_ROWS = ((('X', 'AY'), (2, 1)), (('Z', 'AA', 'AB'), (100, 116, 'stretch')), (('AE', 'AF', 'AG'), (100, 116, 'stretch')),
            (('AJ', 'AK', 'AL'), (100, 116, 'stretch')))          # loại đất 3 (cachnhap 05/11/2026)


# Ô dữ liệu còn lại (03/11/2026, người dùng yêu cầu form đỡ phải cuộn — trước hai ô một hàng, 13 hàng cả form): ô ngắn ba ô một
# hàng, ô dài (họ tên, địa chỉ, tên người SD) 2/3 hàng cạnh một ô ngắn; số tờ / số thửa hai ô một hàng — T U · V W (04/11/2026, người
# dùng yêu cầu; trước bốn ô một hàng, nhãn dài chật) — cả form 11 hàng. Thứ tự hàng là thứ tự phím Tab.
# 05/11/2026 (cachnhap): thêm AZ (số CMND trên GCN) cạnh I / J; M về hàng L · M · N
PERSON_ROWS = ((('C', 'D', 'E'), (1, 1, 1)), (('H', 'K'), (2, 1)), (('I', 'J', 'AZ'), (1, 1, 1)), (('L', 'M', 'N'), (2, 1, 1)),
              (('O', 'P'), (2, 1)), (('Q', 'R'), (2, 1)), (('T', 'U'), (1, 1)), (('V', 'W'), (1, 1)))


FORM_PERSON_ROWS = ((('C', 'H'), (1, 2)), (('I', 'J', 'K'), (1, 1, 1)), (('L',), (1,)), (('T', 'U'), (1, 1)), (('V', 'W'), (1, 1)))


def form_layout(is_application_row=False):
    """Bố cục ô dữ liệu của form Rà soát: [(các cột, độ rộng)] — HANG_NGUOI rồi phần đất HANG_DAT; đủ mọi cột của
    review.DATA_COLUMNS trừ cột '_…' (không có trên form), mỗi cột một lần. Độ rộng: tỉ lệ st.columns, hoặc px / 'stretch' khi hàng
    có 'stretch' (ô vừa nội dung + ô giãn). is_application_row (dòng đơn ĐKĐĐ chưa có GCN, 05/11/2026): không có D / E (ngày cấp, số vào sổ), M / N
    (luôn Cá nhân), O–R (người SD hiện tại), AZ — HANG_NGUOI_DON; C tự tính từ mã xã + V + W, thiếu thì T + U (ô khóa)."""
    return list((FORM_PERSON_ROWS if is_application_row else PERSON_ROWS) + LAND_ROWS)


def is_form_row(row):
    """Dòng thuộc hồ sơ đơn ĐKĐĐ chưa có GCN (ocr/don_dkdd.is_ddk_row)."""
    from ocr import don_dkdd
    return don_dkdd.is_ddk_row(row)


def form_row_code(values, original, commune_code=None):
    """C của dòng đơn khi Lưu: mã xã của địa bàn + V + W đang có trên form, V / W thiếu thì T + U (don_dkdd.c_row, 19/11/2026) —
    thiếu mã xã hoặc cả hai cặp → ''. Người kiểm sửa tờ / thửa thì C (và tên file xuất ở Bước 5) đổi theo; trang tính sẵn cùng cách
    (ra-soat.ts cDongDon) để C đổi ngay khi gõ. commune_code=None: mã xã của địa bàn đang làm trên máy (config.read_commune_code);
    máy chủ trung tâm truyền mã xã của địa bàn trong CSDL (chuỗi, có thể '')."""
    from ocr import don_dkdd
    import config
    get_value = lambda column: values.get(column, original.get(column))                 # noqa: E731
    return don_dkdd.c_row(config.read_commune_code() if commune_code is None else commune_code, get_value('V'), get_value('W'), get_value('T'), get_value('U'))


# Ô Loại đất 1 / 2 / 3: ô chọn mã (phổ biến trước, người dùng chốt 02/11/2026), vẫn gõ được mã khác
LAND_TYPE_COLUMNS = ('Z', 'AE', 'AJ')
# Mã loại đất hay gặp (sau các mã đã dùng trong bảng — dem_loai_dat), rồi phần còn lại của danh sách ô Z trong mẫu báo cáo
COMMON_LAND_TYPES = ('ODT', 'ONT', 'LUK', 'LUC', 'RSX', 'CLN', 'NTS', 'BHK', 'DGT')


def land_type_counts(rows):
    """Số lần mỗi giá trị Loại đất (ô Z, AE, AJ — đã chuẩn chữ hoa) có trong bảng rà soát đang mở — mã hay chọn lên đầu danh sách chọn."""
    return Counter(value for item in rows for column in LAND_TYPE_COLUMNS if (value := normalize_land_type(item.get(column))))


def land_type_options(current='', other_codes=(), counts=None):
    """Danh sách chọn của ô Z / AE / AJ (Loại đất) trên form: '' (để trống); rồi giá trị hay dùng trong bảng (counts = dem_loai_dat(dòng): nhiều
    trước, bằng nhau theo thứ tự mã phổ biến rồi A–Z — 03/11/2026, người dùng yêu cầu mã hay chọn hiện lên trên); rồi mã phổ biến còn lại,
    mã khác của land-classification-codes.json (other_codes, A–Z). Giá trị đang có ngoài danh sách (mã gõ tay, ghép 'ONT+CLN'…) đứng ngay sau
    ô trống để form hiện đúng."""
    base_list = [*COMMON_LAND_TYPES, *sorted(set(other_codes) - set(COMMON_LAND_TYPES))]
    positions = {code: index for index, code in enumerate(base_list)}
    frequent = sorted((code for code, count in (counts or {}).items() if code and count > 0), key=lambda code: (-counts[code], positions.get(code, len(base_list)), code))
    options = ['', *dict.fromkeys([*frequent, *base_list])]
    return options if current in options else ['', current, *options[1:]]


# Ô chọn gõ được (07/11/2026, người dùng yêu cầu): R / M / N danh mục cố định; X (địa chỉ thửa) theo thôn của địa bàn + địa chỉ đang có
# trong bảng. Máy đọc có thể ghi chữ khác danh mục (R "Tặng cho", "Phân chia quyền sử dụng đất chung của hộ gia đình"): giá trị đang có
# ngoài danh sách đứng ngay sau ô trống như ô Loại đất, không bị đổi khi Lưu.
FIXED_OPTIONS = {'I': [validate.DEAD_I],                        # I: gõ số CCCD, hoặc chọn Chết (22/11/2026)
                    'R': ['Cho/ Tặng', 'Chuyển Nhượng', 'Thừa Kế'],
                    'M': ['Hộ gia đình', 'Vợ chồng', 'Đồng sử dụng', 'Cộng đồng dân cư', 'Tổ chức', 'Cá nhân'],
                    'N': ['Cá nhân', 'Chủ hộ', 'Chồng', 'Vợ', 'Người đại diện', 'Thành viên'],
                    # Nguồn gốc 1/2/3: sổ đỏ / sổ hồng × đất ở (có thu tiền) / loại khác (không thu tiền) — đúng chữ Bước 5 ghi
                    **{column: list(validate.SAMPLE_ORIGIN.values()) for column in ('AB', 'AG', 'AL')}}


def hamlet_addresses():
    """Địa chỉ 2 cấp của từng thôn trong thon.json của địa bàn: "Thôn <thôn>, <xã mới>, <tỉnh mới>" theo config.ADDRESS_2_LEVEL (Cẩm Lý:
    "Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh"); địa bàn không có cấu hình → tên có dấu của địa bàn (config.accented_name). Lỗi → []."""
    settings = paths.config
    try:
        hamlets = list(settings.read_villages())
        address_cfg = settings.two_level_address() or {}
        commune, province = (address_cfg.get('xa_moi'), address_cfg.get('tinh_moi')) if address_cfg else settings.accented_name(settings.LOCALITY)[::-1]
    except Exception:  # noqa: BLE001 — chưa chọn địa bàn, thiếu thon.json
        return []
    return addresses_for_hamlets(hamlets, commune, province)


def addresses_for_hamlets(hamlets, commune, province):
    """Danh sách thôn + xã mới + tỉnh mới → "Thôn <thôn>, <xã mới>, <tỉnh mới>" từng thôn (máy chủ trung tâm gọi với thôn trong CSDL).
    Xã mới là phường ("Phường …") thì đơn vị dưới là tổ dân phố: "TDP <tên>, Phường …" (28/11/2026, người dùng: phường Việt Yên có TDP
    Minh Đức chứ không phải thôn Minh Đức). Rust: loi::ui_core::ra_soat::dia_chi_cac_thon."""
    unit_word = 'TDP' if str(commune or '').startswith('Phường') else 'Thôn'
    return [f'{unit_word} {hamlet}, {commune}, {province}' for hamlet in hamlets if hamlet]


def hamlet_address(hamlet, addresses=None):
    """Địa chỉ 2 cấp của MỘT thôn — đúng phần tử tương ứng của dia_chi_thon() (addresses: danh sách đã tính sẵn, khỏi đọc lại). Trang Nhập đơn
    tự điền ô địa chỉ theo thôn đang chọn ở thanh bên (người dùng 11/11/2026: "địa bàn có chọn thôn rồi thì tự fill"). So tên bằng
    config.normalize_tdp; '' khi hamlet trống (cả xã), thôn không có trong thon.json (TDP của phiên Bước 1) hay địa bàn chưa có danh sách thôn."""
    settings = paths.config
    key = settings.normalize_tdp(hamlet or '')
    if not key:
        return ''
    try:
        hamlet_names = [hamlet for hamlet in settings.read_villages() if hamlet]
    except Exception:  # noqa: BLE001 — chưa chọn địa bàn, thiếu thon.json
        return ''
    addresses = hamlet_addresses() if addresses is None else addresses
    return next((address for hamlet, address in zip(hamlet_names, addresses) if settings.normalize_tdp(hamlet) == key), '') if len(hamlet_names) == len(addresses) else ''


def address_options(rows, hamlet_address_list=None):
    """Danh sách gợi ý ô X: chỉ địa chỉ 2 cấp của các thôn mới của xã (hamlet_address_list=None: hamlet_addresses() của địa bàn đang làm trên máy;
    máy chủ trung tâm truyền danh sách của địa bàn trong CSDL). 21/11/2026, người dùng: "chỉ có những thôn mới đang có của xã mới select
    được thôi" — trước đó danh sách còn kèm mọi chữ máy đọc đã có trong bảng ("An Đức, Cẩm Lý, Bắc Ninh", "11"…). Địa bàn chưa có danh
    sách thôn → địa chỉ đã có trong bảng (nhiều trước, bằng nhau A–Z), như cũ. Ô vẫn gõ tay được giá trị ngoài danh sách."""
    addresses = hamlet_addresses() if hamlet_address_list is None else hamlet_address_list
    if addresses:
        return list(dict.fromkeys(addresses))
    counts = Counter(str(item.get('X') or '').strip() for item in rows)
    return sorted((address for address, count in counts.items() if address), key=lambda address: (-counts[address], address))


def session_address(session_code, hamlets, addresses):
    """Địa chỉ 2 cấp của thôn mà phiên OCR thuộc về — mặc định ô X của form (21/11/2026, người dùng: "mặc định làm ở phiên nào thì sẽ
    chọn thôn đấy"): phiên ocr_<thôn> / ddk_<thôn> (config.ocr_session_of / dkdd_session_of) khớp thôn nào trong `hamlets` (tên thôn, cùng
    thứ tự `addresses` = dia_chi_cac_thon) thì lấy địa chỉ của thôn đó; phiên khác (phien_<ngày>, phiên chia…) hay danh sách lệch → ''."""
    settings = paths.config
    hamlet_names = [hamlet for hamlet in hamlets if hamlet]
    if len(hamlet_names) != len(addresses):
        return ''
    for hamlet, address in zip(hamlet_names, addresses):
        try:
            if session_code in (settings.ocr_session_of(hamlet), settings.dkdd_session_of(hamlet)):
                return address
        except ValueError:                                        # tên thôn không đặt được mã phiên
            continue
    return ''


def column_options(column, current='', address_suggestions=()):
    """Lựa chọn của ô chọn gõ được theo cột (X và các cột của LUA_CHON_CO_DINH): '' (để trống), giá trị đang có nếu ngoài danh sách, rồi danh sách của cột
    (X: address_suggestions = lua_chon_dia_chi(rows); I / R / M / N: LUA_CHON_CO_DINH)."""
    options = ['', *dict.fromkeys(address_suggestions if column == 'X' else FIXED_OPTIONS[column])]
    return options if current in options else ['', current, *options[1:]]


def template_land_type_codes():
    """Mọi mã loại đất (3 chữ) của data/templates/reference/land-classification-codes.json; file thiếu / hỏng → () (ô vẫn có mã
    phổ biến và gõ được mã khác)."""
    import json

    import config
    from ban_do import nhan
    try:
        return tuple(sorted(nhan.land_type_codes_from_json(json.loads(Path(config.LAND_CODES_JSON).read_text(encoding='utf-8')))))
    except (OSError, ValueError):
        return ()


# Ô K · Giới tính (03/11/2026, người dùng yêu cầu): radio Nam / Nữ thay ô chữ
GENDER_COLUMN = 'K'
GENDERS = ('Nam', 'Nữ')          # danh sách ô K của mẫu báo cáo (sheet TrangThaiXacThucSoGiayTo)


def gender_index(value):
    """Vị trí trong GIOI_TINH của giá trị đang có (nhận cả 'nam', ' NỮ ', 'Nu' gõ tay / máy đọc); trống hay giá trị khác → None: radio
    chưa chọn — trang giữ nguyên giá trị cũ khi người kiểm không chọn (không xóa giá trị lạ lúc Lưu)."""
    return {'nam': 0, 'nữ': 1, 'nu': 1}.get(unicodedata.normalize('NFC', str(value or '')).strip().lower())


@loi_rust.choose('chuan_loai_dat')
def normalize_land_type(value):
    """Giá trị ô chọn Loại đất → chuỗi ghi bảng: chưa chọn (None) → ''; mã gõ tay viết thường ('odt') → chữ hoa; chữ khác giữ nguyên."""
    text = str(value or '').strip()
    return text.upper() if re.fullmatch(r'[A-Za-z]{2,4}', text) else text


# ---------- dòng bảng ↔ form (dùng chung: máy chủ giao diện ui/api/routers/ra_soat_ocr.py và máy chủ trung tâm trung_tam/ra_soat.py) ----------
FORM_COLUMNS = [column for column, _ in review.DATA_COLUMNS if not column.startswith('_')]


class FormValueError(ValueError):
    """Giá trị form không ghi được: thuộc tính `truong` ('form', 'form.D', 'form.K') + câu cho người dùng — máy chủ đổi thành 422."""

    def __init__(self, field, message):
        super().__init__(message)
        self.field, self.message = field, message


def _nfc(value):
    return unicodedata.normalize('NFC', str(value if value is not None else '')).strip()


def date_cell_d(value):
    """(giá trị ô lịch 'yyyy-mm-dd' | '', tooltip) cho ô D. Ngày ngoài 1800–2100, năm trơn, chữ không đọc được → lịch trống + tooltip."""
    parsed, year_text, old_text = date_for_picker(value)
    if parsed is not None:
        return parsed.isoformat(), None
    old_value = year_text or old_text
    return '', (f'Giá trị cũ không đọc được thành ngày: "{old_value}" — chọn ngày đúng' if old_value else None)


@loi_rust.choose('dong_json')
def row_json(row, same_record_rows):
    """Một dòng bảng → JSON cho form (giá trị đã ở dạng ô hiển thị) + mức cảnh báo, loại dòng, lý do không xóa."""
    out_row = {'_id': row['_id'], '_ma_ho_so': row['_ma_ho_so'], '_trang_thai': row['_trang_thai'], '_ghi_chu_kiem': row.get('_ghi_chu_kiem') or '',
         '_phan_loai': row.get('_phan_loai') or '', '_issues': [issue for issue in str(row.get('_issues') or '').split(' | ') if issue],
         '_yellow': sorted(row.get('_yellow') or ()), 'muc': warning_level(row), 'la_dong_don': bool(is_form_row(row)),
         'ly_do_khong_xoa': delete_block_reason(same_record_rows, row) or ''}
    for column in FORM_COLUMNS:
        value = row.get(column, '')
        if column == 'D':
            out_row[column], hint = date_cell_d(value)
            if hint:
                out_row['_goi_y_D'] = hint
        else:
            out_row[column] = widget_value(column, value)
    return out_row


def date_value_d(text, original):
    """Ô lịch D: '' hoặc 'yyyy-mm-dd' (ô date của trình duyệt). Trống: giá trị cũ là năm trơn / chữ → giữ; là ngày trong 1800–2100 →
    xóa (người kiểm xóa); là ngày ngoài khoảng (lịch không hiện được) → giữ (A1 — bản Streamlit xóa ở mọi lần Lưu)."""
    text = _nfc(text)
    if not text:
        if isinstance(original, date) and not (DATE_MIN <= original <= DATE_MAX):
            return original
        return date_from_picker(None, date_for_picker(original))
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise FormValueError('form.D', f'"{text}" không phải ngày (yyyy-mm-dd)') from None
    if not (DATE_MIN <= parsed <= DATE_MAX):
        raise FormValueError('form.D', 'Ngày phải trong khoảng năm 1800–2100.')
    return parsed


def form_values(form, original_row, is_application_row, commune_code=None):
    """Giá trị thô của form → giá trị ghi bảng (05 mục 9 "Đổi giá trị form"). → (values, lỗi diện tích). Cột không thuộc form của loại
    dòng → FormSai (B1); dòng đơn: C do máy chủ tính (c_dong_don, commune_code như ở đó), bỏ C trình duyệt gửi."""
    form_columns = [column for row_cols, _ in form_layout(is_application_row) for column in row_cols]
    unknown = [column for column in form if column not in form_columns]
    if unknown:
        raise FormValueError('form', f'Cột không có trên form của dòng này: {", ".join(sorted(unknown))[:80]}')
    values, area_errors = {}, []
    for column, raw_value in form.items():
        original = original_row.get(column)
        if column == 'C' and is_application_row:
            continue
        if column == 'D':
            values[column] = date_value_d(raw_value, original)
        elif column == BIRTH_DATE_COLUMN:
            values[column] = birth_date_from_input(raw_value, original)
        elif column in review.NUM_COLS:
            try:
                values[column] = area_from_input(raw_value, original)
            except ValueError as error:
                area_errors.append(f'{column}: {error}')
        elif column == GENDER_COLUMN:
            value = _nfc(raw_value)
            if value == _nfc(original):                                 # giá trị đang có gửi lại nguyên (kể cả giá trị lạ) → không đổi
                value = ''
            if value and value not in GENDERS:
                raise FormValueError('form.K', 'Giới tính phải là Nam hoặc Nữ (để trống = giữ nguyên).')
            values[column] = value if value else original                         # chưa chọn → giữ nguyên giá trị cũ, kể cả giá trị lạ (D.14)
        elif column in LAND_TYPE_COLUMNS:
            values[column] = normalize_land_type(raw_value)
        else:
            values[column] = _nfc(raw_value)
    if is_application_row and not area_errors:
        values['C'] = form_row_code(values, original_row, commune_code)
    return values, sorted(area_errors)


# ---------- vị trí ô trên ảnh trang (08/11/2026) ----------
# OCR bằng LLM không trả tọa độ; ho_so/<mã>.json chỉ ghi file + trang đã đọc mỗi ô (_fields_src → images.record_field_sources). Vị trí dọc
# ƯỚC LƯỢNG theo thứ tự dòng trong văn bản OCR của trang (model chép từ trên xuống: dòng thứ i trong n dòng ≈ i/n chiều cao trang;
# trang GCN chỉnh theo bố cục — _y_uoc_luong) nên khung ảnh phóng vào một dải gần đúng, không phải ô chính xác. Dòng chọn = dòng có giá trị ô (điểm 2) + từ khóa của cột (điểm 1);
# trang ưu tiên: trang đã đọc ô (_fields_src), rồi GCN trước GT (K giới tính: GT trước — GCN không ghi).
CELL_ANCHORS = {'C': ('so phat hanh', 'seri'), 'D': ('ngay', 'thang'), 'E': ('so vao so',), 'H': ('ong ', 'ba ', 'ho va ten', 'nguoi su dung dat'),
         'I': ('cccd', 'cmnd', 'dinh danh', 'so / no', 'can cuoc'), 'J': ('ngay sinh', 'sinh nam', 'nam sinh'), 'K': ('gioi tinh',),
         'L': ('thuong tru', 'dia chi'), 'M': ('nguoi su dung dat',), 'N': ('nguoi su dung dat',),
         'O': ('bien dong', 'chuyen nhuong', 'thua ke', 'tang cho'), 'P': ('bien dong', 'cccd', 'cmnd'), 'Q': ('bien dong', 'dia chi'),
         'R': ('bien dong', 'chuyen nhuong', 'thua ke', 'tang cho'), 'T': ('to ban do',), 'V': ('to ban do',), 'U': ('thua dat so', 'thua so'),
         'W': ('thua dat so', 'thua so'), 'X': ('dia chi thua', 'dia chi'), 'Z': ('loai dat', 'muc dich'), 'AE': ('loai dat', 'muc dich'),
         'AJ': ('loai dat', 'muc dich'), 'AA': ('dien tich',), 'AF': ('dien tich',), 'AK': ('dien tich',), 'AB': ('nguon goc',),
         'AG': ('nguon goc',), 'AL': ('nguon goc',), 'AZ': ('cmnd', 'cccd')}
LAND_TYPE_NAMES = {'ONT': 'o tai nong thon', 'ODT': 'o tai do thi', 'CLN': 'cay lau nam', 'LUC': 'trong lua', 'LUK': 'trong lua',
                'BHK': 'hang nam', 'NTS': 'thuy san', 'RSX': 'rung san xuat', 'DGT': 'giao thong'}
GT_FIRST_COLUMNS = {'K'}


def _fold(value):
    """Bỏ dấu (đ → d), chữ thường, gọn khoảng trắng — để so giá trị ô với dòng văn bản OCR."""
    value = unicodedata.normalize('NFD', str(value or '')).replace('đ', 'd').replace('Đ', 'D')
    return re.sub(r'\s+', ' ', ''.join(char for char in value if not unicodedata.combining(char)).lower()).strip()


def _date_parts(value):
    """(ngày, tháng, năm) của ô ngày: date, 'yyyy-mm-dd', 'dd/mm/yyyy'; chỉ năm → (None, None, năm); khác → None."""
    if isinstance(value, date):
        return value.day, value.month, value.year
    text = str(value or '').strip()
    if match := re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})', text):
        return int(match[3]), int(match[2]), int(match[1])
    if match := re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', text):
        return int(match[1]), int(match[2]), int(match[3])
    return (None, None, int(text)) if re.fullmatch(r'(18|19|20)\d\d', text) else None


def value_matches_line(column, value, folded_line):
    """Dòng văn bản OCR đã _gon (`folded_line`) có chứa giá trị `value` của cột `column`? Ngày: đủ ngày + tháng + năm (chỉ năm: năm); diện tích: số với
    dấu , hoặc . ("400,0m²" khớp 400.0, không khớp 3573,2 với 3573); mã loại đất: mã hoặc tên ("Đất ở tại nông thôn"); mã / số giấy tờ:
    so chữ số bỏ khoảng cách ("0240 7000 0050" khớp 024070000050), số ngắn (tờ, thửa) phải là từ riêng; chữ: cả chuỗi hoặc ≥ 60 % từ."""
    if column in review.DATE_COLS:
        date_parts = _date_parts(value)
        if not date_parts or not re.search(rf'(?<!\d){date_parts[2]}(?!\d)', folded_line):
            return False
        return date_parts[0] is None or bool(re.search(rf'(?<!\d)0?{date_parts[0]}(?!\d)', folded_line) and re.search(rf'(?<!\d)0?{date_parts[1]}(?!\d)', folded_line))
    if column in review.NUM_COLS:
        try:
            amount = float(str(value).replace(',', '.'))
        except ValueError:
            return False
        if amount.is_integer():
            return bool(re.search(rf'(?<![\d.,]){int(amount)}(?:[.,]0+)?(?!\d|[.,]\d)', folded_line))
        whole, fraction = repr(amount).split('.')
        return bool(re.search(rf'(?<![\d.,]){whole}[.,]{fraction}0*(?!\d)', folded_line))
    folded_value = _fold(value)
    if not folded_value:
        return False
    if column in LAND_TYPE_COLUMNS:
        land_name = LAND_TYPE_NAMES.get(str(value).strip().upper())
        return bool(land_name and land_name in folded_line) or bool(re.search(rf'(?<![a-z]){re.escape(folded_value)}(?![a-z])', folded_line))
    if column in review.TEXT_COLS:
        compact = re.sub(r'\W+', '', folded_value)
        if not compact:
            return False
        if len(compact) < 4:
            return bool(re.search(rf'(?<!\w){re.escape(compact)}(?!\w)', folded_line))
        return compact in re.sub(r'\W+', '', folded_line)
    if folded_value in folded_line if len(folded_value) >= 3 else re.search(rf'(?<!\w){re.escape(folded_value)}(?!\w)', folded_line):     # chữ ngắn (1–2 ký tự) phải là từ riêng
        return True
    words = [word for word in folded_value.split() if len(word) >= 2]
    return len(words) >= 2 and sum(word in folded_line for word in words) >= max(2, math.ceil(0.6 * len(words)))


@loi_rust.choose('vi_tri_o')
def cell_positions(row, pages, source_pages=None, boxes=None):
    """Vị trí của mỗi ô dữ liệu trên ảnh trang. pages: [(k 'file#trang', kind 'gcn'|'gt', text OCR)] theo thứ tự khung ảnh;
    source_pages: {cột: k} trang đã đọc ô (images.record_field_sources của dòng); boxes: {cột: {'k', 'bbox'}} hộp thật 0–1 (images.record_field_boxes —
    RapidOCR, 08/11/2026). → {cột: {'k': k, 'y': 0–1 (tâm dải), 'dong': dòng văn bản}} ước lượng theo văn bản; ô có hộp thật thêm
    'bbox' (k, y theo hộp; 'dong' chỉ giữ khi cùng trang — khung ảnh vẽ khung đỏ thay dải vàng); không tìm được dòng mà biết trang →
    chỉ {'k'}; ô trống và không biết trang → bỏ."""
    source_pages, boxes = source_pages or {}, boxes or {}
    page_keys = {page_key for page_key, _, _ in pages}
    page_lines = [(page_key, kind, [(line, _fold(line)) for line in (text or '').split('\n') if line.strip()]) for page_key, kind, text in pages]
    out = {}
    for column, _ in review.DATA_COLUMNS:
        if column.startswith('_'):
            continue
        value, anchors, best = row.get(column), CELL_ANCHORS.get(column, ()), None
        if value not in ('', None):
            ordered_pages = sorted(page_lines, key=lambda page: (page[0] != source_pages.get(column), (page[1] == 'gt') != (column in GT_FIRST_COLUMNS)))
            for page_key, _, lines in ordered_pages:
                for line_index, (line, folded_line) in enumerate(lines):
                    score = (2 if value_matches_line(column, value, folded_line) else 0) + (1 if any(anchor in folded_line for anchor in anchors) else 0)
                    if score and (best is None or score > best[0]):
                        best = (score, page_key, _estimated_y(lines, line_index), line)
                if best and best[0] == 3:
                    break
        if best:
            out[column] = {'k': best[1], 'y': best[2], 'dong': best[3]}
        elif source_pages.get(column) in page_keys:
            out[column] = {'k': source_pages[column]}
        box_info = boxes.get(column)
        if box_info and box_info.get('k') in page_keys and value not in ('', None):
            bbox = [round(float(coord), 4) for coord in box_info['bbox']]
            entry = out.setdefault(column, {})
            if entry.get('k') != box_info['k']:
                entry.pop('dong', None)
            entry.update(k=box_info['k'], bbox=bbox, y=round((bbox[1] + bbox[3]) / 2, 3))
    return out


def _estimated_y(lines, line_index):
    """Tâm dải ước lượng (0–1) của dòng line_index trong các dòng `lines` (đã _gon) của trang: tỉ lệ dòng (line_index + 0,5) / n. Trang GCN (quốc hiệu đầu
    trang và có mục "1. …"): quốc hiệu + tiêu đề + quốc huy chiếm ~0,3 trang mà chỉ vài dòng, các mục 1–3 là chữ dày ngay sau đó
    (~0,025 trang mỗi dòng), phần dưới (sơ đồ, chữ ký, số seri) thưa → max(0,3 + 0,025·(line_index − dòng mục 1), tỉ lệ dòng): đo trên GCN thật
    08/11/2026 dòng tên chủ ~0,33 (tỉ lệ dòng cho 0,24), dòng thửa đất ~0,45, dòng ngày ký ~0,72 (tỉ lệ dòng đúng). Thẻ CCCD: tỉ lệ dòng."""
    y_ratio = (line_index + 0.5) / len(lines)
    if any('cong hoa xa hoi' in folded_line for _, folded_line in lines[:2]):
        section1_index = next((index for index, (_, folded_line) in enumerate(lines) if re.match(r'1\.\s', folded_line)), None)
        if section1_index is not None and line_index >= section1_index:
            y_ratio = max(y_ratio, 0.3 + 0.025 * (line_index - section1_index))
    return round(min(y_ratio, 0.97), 3)


def widget_value(column, value):
    """Giá trị khởi tạo cho widget theo loại cột (ngày → chuỗi 'dd/mm/yyyy', năm trơn → năm; J còn nhận chữ gõ tự do → nguyên chữ; diện
    tích → chữ dấu chấm thập phân, còn lại → str)."""
    if column in review.DATE_COLS:
        if isinstance(value, date):
            return f'{value.day:02d}/{value.month:02d}/{value.year:04d}'   # strftime %Y trên Linux không đệm năm < 1000 (parity Rust: 0999)
        return review.birth_year(value) or (str(value or '').strip() if column == BIRTH_DATE_COLUMN else '')
    if column in review.NUM_COLS:
        return area_text(value)
    return str(value or '')


def done_list_for_session(rows, source=None):
    """Hồ sơ của bảng rà soát có trong danh sách đã làm của địa bàn (da_lam.py — Biểu 1, 07/11/2026) → {'ten': tên file, 'canh_bao': câu
    khi khai mà không đọc được, 'ma': {mã hồ sơ: [dòng Biểu 1]} (khớp theo C sau rà soát rồi mã hồ sơ — Bước 5 không xuất, Bước 4 không
    OCR lại), 'sheet_parcel': [(ID, V_W, mã Biểu 1, dòng)] (dòng còn lại có tờ/thửa V/W trùng một dòng GCN của danh sách dưới mã khác — chỉ
    báo)}. Dòng Loại bỏ không xét; chưa khai danh sách → mọi mục trống. source=None: danh sách của địa bàn đang làm trên máy
    (da_lam.hay_none); máy chủ trung tâm truyền (DaLam dựng từ CSDL | None, câu cảnh báo)."""
    import da_lam
    done_list, warning = da_lam.hay_none() if source is None else source
    out = {'ten': done_list.name if done_list is not None else '', 'canh_bao': warning, 'ma': {}, 'to_thua': []}
    if done_list is None:
        return out
    for item in rows:
        if item.get('_trang_thai') == review.STATUS_REJECTED:
            continue
        done_rows = done_list.row_of_code(item.get('C')) or done_list.row_of_code(item.get('_ma_ho_so'))
        if done_rows:
            out['ma'].setdefault(item['_ma_ho_so'], [done_row['dong'] for done_row in done_rows])
            continue
        done_row = next(iter(done_list.by_sheet_parcel(item.get('V'), item.get('W'))), None)
        if done_row is not None and done_row['ma']:
            out['to_thua'].append((item.get('_id'), done_row['to_thua'], done_row['ma'], done_row['dong']))
    return out
