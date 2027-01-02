"""Kiểm tra khô (dry-run) file sheet TDP Việt Yên trước import / trước ánh xạ Drive (#1079, 20/12/2026).

Chỉ ĐỌC file .xlsx tại máy: không ghi DB, không ghi sheet, không gọi Drive. Mục đích là bắt lỗi khuôn
trước khi import thật hoặc trước khi đưa TDP vào ánh xạ `DEFAULT_TDP_FILES` (trung_tam/sheet_tdp.py) —
lỗi thật đã thấy ở file TDP Thiết Sơn chuẩn hoá 15/12/2026 (227 thửa tờ 328–331): Chi tiết thiếu 1 thửa
so với Đất NN, 7 thửa lệch Thông tin chủ Chi tiết ↔ Đất NN, Danh mục thiếu 'đất đấu thầu', autoFilter
kéo thừa xa quá dòng dữ liệu cuối. Báo cáo chỉ chứa mã tờ-thửa + tên cột + số đếm, không chứa tên chủ
hay dữ liệu cá nhân nào khác, nên dán vào issue/PR được.

Khuôn kỳ vọng (như 5 TDP đã import): sheet Tổng hợp / Chi tiết / Đất ở / Đất NN / Danh mục (Đất khác
tùy chọn), tiêu đề ở dòng 2, dữ liệu từ dòng 3 (dòng ngăn mục "TDP CŨ: …" không có tờ/thửa thì bỏ qua),
cột dò theo tiêu đề dòng 2 chứ không ghim chữ cái — riêng 'Số tờ bản đồ'/'Số thứ tự thửa đất' xuất hiện
hai lần: cặp đầu là 2 cấp (mã tờ-thửa), cặp sau là 3 cấp; tiêu đề trùng quá số lần đó (cột thường lần 2,
cặp tờ/thửa lần 3) là lỗi chặn `cot_trung` vì cột thừa bị bỏ lặng lẽ khi dò cột. Chi tiết là lookup từ sheet tách: cột
Trạng thái / Ghi chú / In lại (và Tờ thửa) phải là công thức lookup thật, ô gõ trực tiếp hay công thức
chỉ gồm hằng số (`="đã thu đơn"`, `=""`, kể cả bọc hàm không trỏ ô/sheet nào như `=IF(TRUE,"đã thu đơn","")`
— gõ trực tiếp trá hình, lỗi chặn `lookup_hang_so`) là lỗi (trừ ngoại lệ đã
chốt riêng từng TDP như Mỏ Thổ 20/12/2026 — TDP đó không chạy kiểm này cho các cột đã thành giá trị tĩnh).
Tham chiếu một ô tới sheet nguồn trong công thức lookup Trạng thái/Ghi chú/In lại, kể cả bọc nhẹ
(`='Đất NN'!C5&""`, `=IF(TRUE,'Đất NN'!C5,"")`, `=TEXT('Đất NN'!P5,"@")`), phải trỏ đúng sheet chứa
thửa + cột + dòng của thửa (`lookup_sai_dong_cot`); dải ô/cột/dòng (INDEX/MATCH/VLOOKUP) ở đúng sheet
chứa thửa không kết luận theo kiểm này, nhưng dải trỏ sheet nguồn khác (vd thửa ở Đất NN mà
`=INDEX('Đất ở'!C:C,ROW())`, kể cả dải guard MATCH hay đi kèm ô đúng) cũng là `lookup_sai_dong_cot` —
giá trị lặng lẽ theo sheet không chứa thửa, trước đây lọt vì có nhắc tên sheet nguồn; tham chiếu phụ
cùng sheet + cùng dòng của thửa (guard mã) đi kèm ô đúng thì được phép.
Tham chiếu một ô ngay trong Chi tiết (trần như `=C5` hay ghi rõ `='Chi tiết'!C5`) ở các cột đó mà sai
dòng của thửa, hoặc tự tham chiếu chính ô lookup, cũng là `lookup_sai_dong_cot` kể cả đi kèm ô nguồn
đúng — trước đây dạng này lọt hẳn (ô đúng kèm `&C5` không cảnh báo, dạng trần chỉ cảnh báo không trỏ
nguồn); guard cùng dòng ở cột khác của Chi tiết và trỏ sheet phụ (vd Quy chủ) vẫn như cũ.
Cột Tờ thửa cũng theo kiểm đó: công thức phải ghép cặp Số tờ/Số thửa 2 cấp cùng dòng ở Chi tiết
(`=F4&"_"&G4`), hoặc trỏ ô Tờ thửa / cặp tờ-thửa đúng dòng ở sheet nguồn — ghép cặp dòng thửa khác,
cặp 3 cấp, trùng một cột, hay một nửa hằng số (`=F4&"_1"`, `="328_"&G4`) đều là `lookup_sai_dong_cot`
vì mã hiện ở Chi tiết không còn theo tờ/thửa của chính dòng đó.
Tham chiếu tới sheet nguồn của tệp ngoài (`='[TDP_khac.xlsx]Đất NN'!C4`, kể cả dải INDEX hay đi kèm
ô đúng) cũng là `lookup_sai_dong_cot`: tên sheet trùng sheet nguồn nhưng giá trị theo tệp khác, trước
đây lọt hẳn vì kiểm sai ô chỉ nhận sheet nguồn trong tệp và cảnh báo không trỏ nguồn chỉ dò chuỗi con
tên sheet; cảnh báo đó nay xét đúng tên sheet được tham chiếu, nên sheet giống tên nguồn
(`'Đất NN cũ'!C4`) hay sheet phụ tệp ngoài cũng bị cảnh báo như sheet phụ trong tệp.
Tham chiếu hỏng `#REF!` ngoài chuỗi ký tự trong công thức lookup (ô/dòng/cột đích đã bị xoá, vd
`='Đất NN'!#REF!` hay ô đúng kèm `&#REF!`) là lỗi chặn `lookup_ref_hong`: giá trị lookup thành lỗi
`#REF!` chứ không theo sheet nguồn, dù công thức vẫn nhắc tên sheet nguồn. Hằng lỗi khác ngoài
chuỗi ký tự (`#VALUE!`, `#DIV/0!`, `#NAME?`, `#N/A`, `#NUM!`, `#NULL!`, `#ERROR!`…) cũng là lỗi
chặn `lookup_loi_cong_thuc` kể cả khi đi kèm ô nguồn đúng (`='Đất NN'!P6&#VALUE!`) hay nằm trong
nhánh IF: giá trị lookup thành lỗi đó chứ không theo sheet nguồn; chữ lỗi nằm trong chuỗi ký tự
(vd so sánh `="...#VALUE!..."`) thì không tính.
Tham chiếu động `OFFSET`/`INDIRECT` trong công thức lookup cũng là lỗi chặn
`lookup_tham_chieu_dong`, kể cả đích hiện đúng hay đi kèm ô nguồn đúng: `=OFFSET('Đất NN'!C4,1,0)`
neo đúng ô của thửa nhưng giá trị lặng lẽ là thửa dòng dưới (kiểm sai ô chỉ thấy ô neo), còn
`INDIRECT` theo chuỗi ký tự không theo chèn dòng/đổi tên sheet và đích không kiểm chứng được theo
khuôn tham chiếu trực tiếp — sửa thành tham chiếu trực tiếp đúng ô của thửa (INDEX/MATCH theo mã
ở đúng sheet chứa thửa vẫn như cũ, chữ `OFFSET(`/`INDIRECT(` trong chuỗi ký tự không tính).
"""

import hashlib
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

import openpyxl

from trung_tam.dong_bo_tdp import REPRINT, FORM_STATUS, normalize
from trung_tam.sheet_tdp import DEFAULT_TDP_FILES

REQUIRED_SHEETS = ('Tổng hợp', 'Chi tiết', 'Đất ở', 'Đất NN', 'Danh mục')
SOURCE_SHEETS = ('Đất ở', 'Đất NN', 'Đất khác')
# Tiêu đề dòng 2 → khóa nội bộ; hai tiêu đề trùng tên lấy theo thứ tự xuất hiện (2 cấp trước, 3 cấp sau).
HEADER_KEYS = {'Tờ thửa': 'ma', 'Trạng thái': 'trang_thai', 'Xã 2 cấp': 'xa_2', 'Xã 3 cấp': 'xa_3',
           'Thông tin chủ': 'chu', 'Địa chỉ thửa đất chi tiết': 'dia_chi', 'Diện tích (m²)': 'dien_tich',
           'Mã loại đất': 'ma_loai_dat', 'Mã GCN': 'ma_gcn', 'TDP cũ': 'tdp_cu', 'Ghi chú': 'ghi_chu',
           'In lại': 'in_lai'}
PAIRED_HEADERS = {'Số tờ bản đồ': ('to_2', 'to_3'), 'Số thứ tự thửa đất': ('thua_2', 'thua_3')}
DETAIL_LOOKUP_KEYS = ('ma', 'trang_thai', 'ghi_chu', 'in_lai')     # phải là công thức lookup thật ở Chi tiết, không hằng số trá hình
DETAIL_COMPARE_KEYS = ('xa_2', 'xa_3', 'to_3', 'thua_3', 'chu', 'dia_chi', 'dien_tich', 'ma_loai_dat', 'ma_gcn')
COLUMN_NAMES = {value: key for key, value in HEADER_KEYS.items()} | {'to_3': 'Số tờ bản đồ (3 cấp)', 'thua_3': 'Số thứ tự thửa đất (3 cấp)'}
LIST_LIMIT = 100          # mã liệt kê tối đa mỗi mục lỗi; phần còn chỉ đếm

# Giải thích tiếng Việt dễ hiểu + gợi ý sửa cho từng loại lỗi/cảnh báo (chỉ thêm field vào báo cáo,
# không đổi quy tắc kiểm tra). Dùng chung cho báo cáo JSON và output CLI.
EXPLANATION = {
    'thieu_sheet': ('Thiếu sheet bắt buộc trong file.',
                    'Bổ sung đủ các sheet Tổng hợp / Chi tiết / Đất ở / Đất NN / Danh mục (Đất khác tùy chọn).'),
    'thieu_cot': ('Thiếu cột bắt buộc trong sheet.',
                  'Bổ sung cột theo tiêu đề dòng 2 đúng khuôn TDP.'),
    'cot_trung': ('Tiêu đề cột ở dòng 2 trùng quá số lần cho phép (cột thường chỉ một lần, '
                  'cặp Số tờ bản đồ / Số thứ tự thửa đất đúng hai lần cho 2 cấp + 3 cấp) — '
                  'cột trùng thừa bị bỏ lặng lẽ khi dò cột, validator có thể đạt trên cột '
                  'khác cột import đọc.',
                  'Xóa hoặc đổi tên cột trùng thừa, giữ đúng một cột cho mỗi tiêu đề '
                  '(riêng Số tờ bản đồ / Số thứ tự thửa đất giữ đúng hai cột 2 cấp + 3 cấp).'),
    'ma_trung': ('Mã tờ-thửa trùng nhau trong cùng một sheet.',
                 'Xóa hoặc sửa mã trùng, mỗi thửa chỉ xuất hiện một lần trong sheet.'),
    'dong_ma_hong': ('Dòng có một nửa mã tờ-thửa nhưng nửa còn lại trống/không phải số nguyên dương — '
                      'thửa sẽ bị bỏ lặng lẽ khi import.',
                      'Điền đủ Số tờ bản đồ + Số thứ tự thửa đất dạng số nguyên dương, hoặc xóa dòng nếu không phải thửa.'),
    'ma_3_cap_hong': ('Cặp tờ-thửa 3 cấp hỏng một nửa hoặc không phải số nguyên dương — '
                       'thửa không khớp được tờ xã cũ/bản đồ 3 cấp.',
                       'Điền đủ cả Số tờ bản đồ (3 cấp) + Số thứ tự thửa đất (3 cấp) dạng số nguyên dương, '
                       'hoặc để trống cả hai nếu chưa có số 3 cấp.'),
    'lookup_sai_dong_cot': ('Công thức lookup ở Chi tiết chứa tham chiếu một ô nhưng sai sheet chứa thửa, sai '
                             'cột hoặc sai dòng của thửa, hoặc dải ô/cột/dòng INDEX/MATCH trỏ sheet nguồn khác sheet chứa thửa '
                             '(kể cả bọc hàm/nối chuỗi như '
                             '=IF(TRUE,\'Đất NN\'!C5,"") hay =\'Đất NN\'!C5&"") — Trạng thái/Ghi chú/In lại sẽ '
                             'lặng lẽ lấy giá trị thửa khác; tham chiếu ngay trong Chi tiết sai dòng (vd ô đúng '
                             'kèm &C5, =\'Chi tiết\'!C5) hay tự tham chiếu chính ô lookup cũng vậy; tham chiếu '
                             'sheet nguồn của tệp ngoài (vd =\'[TDP_khac.xlsx]Đất NN\'!C4, kể cả dải INDEX hay '
                             'đi kèm ô đúng) cũng vậy vì giá trị theo tệp khác; riêng Tờ thửa '
                             'ghép cặp tờ/thửa sai dòng, cặp 3 cấp, trùng một cột hay một nửa hằng số '
                             '(vd =F4&"_1") thì mã không theo chính dòng đó.',
                             'Sửa công thức trỏ đúng ô cùng cột, đúng dòng của thửa ở sheet nguồn chứa thửa đó, '
                             'bỏ tham chiếu Chi tiết sai dòng/tự tham chiếu; Tờ thửa ghép cặp Số tờ bản đồ / '
                             'Số thứ tự thửa đất 2 cấp cùng dòng ở Chi tiết (hoặc ô Tờ thửa / cặp tờ-thửa '
                             'đúng dòng ở sheet nguồn).'),
    'ma_trung_giua_sheet_nguon': ('Mã tờ-thửa xuất hiện ở nhiều sheet nguồn khác nhau.',
                                  'Giữ mã thửa ở đúng một sheet nguồn, xóa khỏi các sheet còn lại.'),
    'thieu_o_chi_tiet': ('Có thửa ở sheet nguồn nhưng thiếu ở Chi tiết.',
                         'Bổ sung đủ thửa vào Chi tiết.'),
    'thua_o_chi_tiet': ('Có thửa ở Chi tiết nhưng không có ở sheet nguồn.',
                        'Xóa thửa thừa khỏi Chi tiết, hoặc bổ sung thửa vào sheet nguồn.'),
    'lech_chi_tiet_nguon': ('Giá trị cột tĩnh ở Chi tiết khác với sheet nguồn.',
                            'Sửa Chi tiết cho khớp sheet nguồn từng thửa; sheet nguồn là chuẩn.'),
    'chi_tiet_go_truc_tiep': ('Cột lookup ở Chi tiết bị gõ trực tiếp thay vì công thức.',
                              'Đặt lại công thức cho cột lookup, không gõ trực tiếp.'),
    'lookup_trong': ('Ô lookup ở Chi tiết trống hẳn (không công thức, không giá trị) — '
                     'Tờ thửa/Trạng thái/Ghi chú/In lại của thửa mất lặng lẽ.',
                     'Đặt lại công thức lookup cho ô trống, trỏ đúng ô của thửa ở sheet nguồn.'),
    'lookup_hang_so': ('Công thức lookup ở Chi tiết chỉ là hằng số, không chứa tham chiếu ô/sheet nào ngoài '
                       'chuỗi ký tự (vd ="đã thu đơn", ="", ="328"&"_"&"1", =IF(TRUE,"đã thu đơn","")) — '
                       'gõ trực tiếp trá hình, không theo sheet nguồn khi nguồn đổi.',
                       'Đặt lại công thức lookup trỏ đúng ô của thửa ở sheet nguồn, không để hằng số.'),
    'lookup_ref_hong': ('Công thức lookup ở Chi tiết chứa tham chiếu hỏng #REF! (ô/dòng/cột đích đã bị xoá, '
                        'vd =\'Đất NN\'!#REF! hay ô đúng kèm &#REF!) — giá trị lookup thành lỗi #REF! chứ '
                        'không theo sheet nguồn, dù công thức vẫn nhắc tên sheet nguồn.',
                        'Đặt lại công thức lookup trỏ đúng ô của thửa ở sheet nguồn, xóa phần #REF!.'),
    'lookup_loi_cong_thuc': ('Công thức lookup ở Chi tiết chứa hằng lỗi (#VALUE!, #DIV/0!, #NAME?, #N/A, '
                             '#NUM!, #NULL!, #ERROR!…) ngoài chuỗi ký tự, kể cả đi kèm ô nguồn đúng hay '
                             'nằm trong nhánh IF — giá trị lookup thành lỗi đó chứ không theo sheet nguồn.',
                             'Đặt lại công thức lookup trỏ đúng ô của thửa ở sheet nguồn, xóa hằng lỗi.'),
    'lookup_tham_chieu_dong': ('Công thức lookup ở Chi tiết dùng tham chiếu động OFFSET/INDIRECT '
                               '(vd =OFFSET(\'Đất NN\'!C4,1,0) neo đúng ô của thửa nhưng giá trị là thửa '
                               'dòng dưới, =INDIRECT("\'Đất NN\'!Q6") đích theo chuỗi ký tự, kể cả đi kèm '
                               'ô nguồn đúng) — đích không kiểm chứng được theo khuôn tham chiếu trực tiếp, '
                               'INDIRECT chuỗi còn không theo chèn dòng/đổi tên sheet nên Trạng thái/Ghi chú/'
                               'In lại/Tờ thửa lặng lẽ theo thửa khác.',
                               'Đặt lại công thức lookup tham chiếu trực tiếp đúng ô của thửa ở sheet nguồn '
                               '(Tờ thửa ghép cặp tờ/thửa 2 cấp cùng dòng), không dùng OFFSET/INDIRECT.'),
    'ngoai_danh_muc': ('Giá trị Trạng thái / In lại ngoài danh mục cho phép.',
                       'Sửa giá trị về đúng danh mục.'),
    'dien_tich_hong': ('Diện tích không phải số dương hữu hạn (kể cả chữ inf/nan hay số tràn thành vô cực).',
                       'Sửa diện tích thành số dương hữu hạn (m²).'),
    'thieu_ma_loai_dat': ('Thiếu mã loại đất.',
                          'Bổ sung mã loại đất cho các thửa liệt kê.'),
    'danh_muc_thieu': ('Danh mục thiếu giá trị bắt buộc.',
                       'Bổ sung đủ giá trị vào sheet Danh mục.'),
    'tong_lech_ky_vong': ('Tổng số thửa nguồn lệch so với kỳ vọng.',
                          'Kiểm tra lại tổng thửa kỳ vọng, hoặc bổ sung / xóa thửa cho khớp.'),
    'to_lech_ky_vong': ('Số thửa của tờ lệch so với kỳ vọng.',
                        'Kiểm tra lại số thửa kỳ vọng của tờ, hoặc bổ sung / xóa thửa cho khớp.'),
    'to_ngoai_ky_vong': ('Có tờ ở sheet nguồn nằm ngoài danh sách tờ kỳ vọng.',
                         'Xóa thửa của tờ ngoài phạm vi khỏi file, hoặc bổ sung tờ vào kỳ vọng nếu đúng phạm vi import.'),
    'lookup_khong_tro_nguon': ('Công thức lookup ở Chi tiết không nhắc tới sheet nguồn nào (Đất ở / Đất NN / Đất khác).',
                               'Kiểm tra công thức có trỏ đúng sheet nguồn của thửa không; trỏ sheet phụ khác (vd Quy chủ) '
                               'thì bỏ qua cảnh báo này.'),
    'tong_hop_lech': ('Số thửa ở dòng Cộng của sheet Tổng hợp lệch với số thửa nguồn.',
                      'Sửa số ở Tổng hợp cho khớp số thửa nguồn.'),
    'filter_thua': ('Vùng lọc autoFilter của Chi tiết kéo quá dòng dữ liệu cuối.',
                    'Thu hẹp vùng lọc về đúng dòng dữ liệu cuối.'),
    'chu_trong': ('Có thửa trống thông tin chủ ở nguồn.',
                  'Chủ trống giữ trống khi import, không suy chủ.'),
    'chua_anh_xa_drive': ('TDP chưa có ánh xạ file Drive chính thức.',
                          'Có file Drive rồi mới thêm ánh xạ (PR riêng); không đoán sang file TDP khác.'),
}


def _enrich(item):
    """Thêm giải thích + gợi ý sửa vào một mục lỗi/cảnh báo, và số mã còn lại chưa liệt kê."""
    explanation = EXPLANATION.get(item['loai'])
    if explanation:
        item['giai_thich'], item['goi_y'] = explanation
    if 'ma' in item and 'so' in item:
        item['con_lai'] = max(0, item['so'] - len(item['ma']))
    return item


def _number(value):
    """Ô số → float hữu hạn; chữ số có dấu phẩy thập phân cũng nhận; không phải số hữu hạn → None.

    Chữ 'inf'/'nan' (hay '1e999' tràn thành vô cực) float() vẫn nhận: diện tích inf/nan lọt qua
    kiểm số dương làm tổng diện tích + JSON báo cáo hỏng, còn Tổng hợp inf làm int() nổ
    OverflowError — cả hai phải thành lỗi/cảnh báo thường, không traceback.
    """
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value) if isinstance(value, (int, float)) else float(str(value).strip().replace(',', '.'))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _parcel_code(sheet_no, parcel_no):
    sheet_no, parcel_no = _number(sheet_no), _number(parcel_no)
    if (sheet_no is None or parcel_no is None or not sheet_no.is_integer() or not parcel_no.is_integer()
            or sheet_no <= 0 or parcel_no <= 0):
        return ''
    return f'{int(sheet_no)}_{int(parcel_no)}'


# Công thức hằng số trá hình: không chứa tham chiếu nào ngoài chuỗi ký tự — ="đã thu đơn", ="",
# ="328"&"_"&"1", kể cả bọc hàm =IF(TRUE,"đã thu đơn",""), =CHOOSE(1,"đã thu đơn"), =TEXT("đã in","@").
# Trông như công thức nên qua được kiểm gõ trực tiếp, nhưng không trỏ ô/sheet nào — nguồn đổi là Chi
# tiết lệch lặng lẽ. Nhận diện theo "có tham chiếu thật không" thay vì liệt kê dạng hằng số: bỏ chuỗi
# ký tự (tham chiếu nhắc trong chuỗi, vd ="'Đất NN'!C4" hay INDIRECT("Đất NN!C4"), không tính — khuôn
# TDP là tham chiếu trực tiếp) và hằng lỗi (#REF!/#N/A… dấu ! của lỗi không phải tham chiếu sheet),
# rồi tìm tham chiếu sheet (!), dải dòng nguyên (4:4) hoặc định danh trần. Định danh trần không phải
# tên hàm/TRUE/FALSE coi là tham chiếu (ô A1/$A$1, cột C:C, bảng, named range có thể trỏ nguồn) nên
# không chặn — cột Trạng thái/Ghi chú/In lại vẫn bị cảnh báo lookup_khong_tro_nguon như công thức trỏ
# sheet phụ; tên hàm (định danh ngay trước dấu mở ngoặc, kể cả DEC2BIN/LOG10) không phải tham chiếu.
_STRING_LITERAL = re.compile(r'"(?:[^"]|"")*"')
_ERROR_LITERAL = re.compile(r'#[A-Za-z0-9_./?]+[!?]?')
_ROW_RANGE = re.compile(r'(?<![\w$.])\$?\d+\s*:\s*\$?\d+(?![\w$.])')
_IDENTIFIER = re.compile(r'(?<![\w$.])\$?[^\W\d][\w$.]*')


def _formula_without_strings(value):
    """Công thức đã bỏ chuỗi ký tự + hằng lỗi: tham chiếu chỉ nhắc trong chuỗi không tính là trỏ nguồn."""
    return _ERROR_LITERAL.sub('', _STRING_LITERAL.sub('""', value))


def _is_constant_formula(value):
    if not isinstance(value, str) or not value.startswith('='):
        return False
    formula = _formula_without_strings(value)
    if '!' in formula or _ROW_RANGE.search(formula):
        return False
    for match in _IDENTIFIER.finditer(formula):
        if match.group().upper() in ('TRUE', 'FALSE'):
            continue
        if formula[match.end():].lstrip().startswith('('):     # tên hàm, không phải tham chiếu
            continue
        return False                                            # định danh trần: ô/cột/bảng/named range
    return True


# Tham chiếu hỏng #REF!: ô/dòng/cột đích của công thức đã bị xoá, Excel/Sheets thay tham chiếu bằng
# #REF! (='Đất NN'!#REF!, =#REF!&"_"&G4, ô đúng kèm &#REF!). Trước đây dạng đi kèm tên sheet nguồn
# lọt hẳn: không phải hằng số (còn dấu !/tham chiếu thật), không trích được tham chiếu một ô để kết
# luận sai ô, lại có nhắc tên sheet nguồn nên cũng không bị cảnh báo không trỏ nguồn — Chi tiết hiện
# lỗi #REF! thay vì Trạng thái/Ghi chú/In lại của thửa. Chỉ tính #REF! ngoài chuỗi ký tự (so sánh
# với chữ "#REF!" trong chuỗi là hợp lệ) và ngoài tên sheet đặt trong ngoặc đơn.
_QUOTED_SHEET = re.compile(r"'(?:[^']|'')*'")


def _has_broken_ref(value):
    if not isinstance(value, str) or not value.startswith('='):
        return False
    formula = _QUOTED_SHEET.sub("''", _STRING_LITERAL.sub('""', value))
    return '#REF!' in formula.upper()


# Hằng lỗi khác #REF! trong công thức lookup: ='Đất NN'!P6&#VALUE!, =IF('Đất NN'!Q7="",#DIV/0!,'Đất NN'!Q7),
# =#NAME?&"_"&G4. Trước đây dạng đi kèm ô đúng lọt hẳn như #REF! từng lọt: không phải hằng số (còn tham chiếu
# thật), tham chiếu một ô trích được lại đúng ô của thửa, có nhắc tên sheet nguồn nên cũng không bị cảnh báo
# không trỏ nguồn — Chi tiết hiện lỗi #VALUE!/#DIV/0! thay vì Trạng thái/Ghi chú/In lại của thửa. Chỉ nhận
# danh sách hằng lỗi đã biết của Excel/Sheets (không bắt mọi chữ bắt đầu bằng #), ngoài chuỗi ký tự và ngoài
# tên sheet đặt trong ngoặc đơn như _has_broken_ref; #REF! giữ loại riêng lookup_ref_hong ở trên.
_ERROR_LITERAL_KNOWN = re.compile(
    r'#(?:VALUE!|DIV/0!|NAME\?|N/A|NUM!|NULL!|ERROR!|GETTING_DATA|SPILL!|CALC!|FIELD!|BLOCKED!|UNKNOWN!|CONNECT!|BUSY!)',
    re.IGNORECASE)


def _has_error_literal(value):
    if not isinstance(value, str) or not value.startswith('='):
        return False
    formula = _QUOTED_SHEET.sub("''", _STRING_LITERAL.sub('""', value))
    return bool(_ERROR_LITERAL_KNOWN.search(formula))


# Tham chiếu động OFFSET/INDIRECT trong công thức lookup: =OFFSET('Đất NN'!C4,1,0) neo đúng ô của
# thửa nên kiểm sai ô không kết luận, nhưng giá trị là thửa dòng dưới; ô đúng kèm &INDIRECT("P6")
# cũng lọt, còn =INDIRECT("'Đất NN'!Q6") đích đúng lại bị xếp nhầm hằng số. Đích của hai hàm này
# không kiểm chứng được theo khuôn tham chiếu trực tiếp của TDP (INDIRECT chuỗi không theo chèn
# dòng/đổi tên sheet) nên chặn cả khi đích hiện đúng — INDEX/MATCH theo mã ở đúng sheet chứa thửa
# tự khớp mã nên giữ như cũ. Chỉ tính tên hàm ngoài chuỗi ký tự và ngoài tên sheet trong ngoặc đơn
# (so sánh với chữ "OFFSET(" trong chuỗi, hay sheet tên chứa OFFSET(, là hợp lệ).
_DYNAMIC_REF = re.compile(r'(?<![\w$.])(?:OFFSET|INDIRECT)\s*\(', re.IGNORECASE)


def _has_dynamic_ref(value):
    if not isinstance(value, str) or not value.startswith('='):
        return False
    formula = _QUOTED_SHEET.sub("''", _STRING_LITERAL.sub('""', value))
    return bool(_DYNAMIC_REF.search(formula))


# Tham chiếu một ô tới sheet nguồn trong công thức lookup, không chỉ dạng trần ='Đất NN'!C4:
# bọc nhẹ ='Đất NN'!C5&"", =IF(TRUE,'Đất NN'!C5,""), =TEXT('Đất NN'!P5,"@") trước đây lách kiểm
# sai ô (không khớp dạng trần, lại có nhắc tên sheet nguồn nên cũng không bị cảnh báo không trỏ nguồn).
# Chỉ trích tham chiếu một ô ngoài chuỗi ký tự; dải ô/cột/dòng có dấu ':' (INDEX/MATCH/VLOOKUP,
# 'Đất NN'!C:C, $B$4:$B$5, 4:4) loại trừ — công thức phức tạp theo dải không bị kết luận sai dòng/cột.
_CELL_REF = re.compile(r"(?:'((?:[^']|'')+)'|([^\s!(),:;+\-*/&^=<>'\"]+))!\$?([A-Za-z]+)\$?(\d+)(?![\w(])")
_LOCAL_CELL_REF = re.compile(r"(?<![\w$.!'])\$?([A-Za-z]{1,3})\$?(\d+)(?![\w(])")


def _column_number(letters):
    column = 0
    for letter in letters.upper():
        column = column * 26 + (ord(letter) - ord('A') + 1)
    return column - 1


def _cell_refs(formula):
    """[(tên sheet hoặc None nếu tham chiếu ngay trong Chi tiết, chỉ số cột 0-based, số dòng)].

    Mọi tham chiếu một ô ngoài chuỗi ký tự; đầu/cuối một dải ô (có dấu ':') không phải ô đơn nên
    loại trừ như trước. Tham chiếu trần không tên sheet là ô của chính sheet Chi tiết chứa công thức.
    """
    if not isinstance(formula, str) or not formula.startswith('='):
        return []
    stripped = _formula_without_strings(formula)
    refs = []
    for pattern, sheet_group, column_group, row_group in ((_CELL_REF, 1, 3, 4), (_LOCAL_CELL_REF, None, 1, 2)):
        for match in pattern.finditer(stripped):
            before = stripped[:match.start()].rstrip()
            after = stripped[match.end():].lstrip()
            if before.endswith(':') or after.startswith(':'):   # đầu/cuối một dải ô, không phải ô đơn
                continue
            if sheet_group is None:
                sheet = None
            elif match.group(sheet_group):
                sheet = match.group(sheet_group).replace("''", "'")
            else:
                sheet = match.group(2)
            refs.append((sheet, _column_number(match.group(column_group)), int(match.group(row_group))))
    return refs


def _source_cell_refs(formula):
    """[(tên sheet nguồn, chỉ số cột 0-based, số dòng)] của mọi tham chiếu một ô tới sheet nguồn."""
    return [ref for ref in _cell_refs(formula) if ref[0] in SOURCE_SHEETS]


# Dải ô/cột/dòng tới sheet nguồn khác sheet chứa thửa: =INDEX('Đất ở'!C:C,ROW()) cho thửa ở Đất NN,
# MATCH guard trên dải 'Đất ở'!$B$4:$B$5, hay ô đúng kèm dải Đất khác. _cell_refs loại đầu/cuối dải nên
# kiểm sai ô không thấy, mà công thức có nhắc tên sheet nguồn nên cũng không bị cảnh báo không trỏ
# nguồn — đạt lặng lẽ với giá trị sheet không chứa thửa. Dải ở đúng sheet chứa thửa vẫn không kết luận
# dòng/cột như cũ; dải sheet phụ (Quy chủ) giữ cảnh báo như cũ. Tham chiếu 3D qua nhiều sheet
# ('Đất ở:Đất NN'!C4) gộp giá trị nhiều sheet, không phải lookup của thửa, cũng chặn khi chạm sheet nguồn.
_SHEET_RANGE_REF = re.compile(
    r"(?:'((?:[^']|'')+)'|([^\s!(),:;+\-*/&^=<>'\"]+))!"
    r"(?:\$?[A-Za-z]+\$?\d*\s*:\s*\$?[A-Za-z]+\$?\d*|\$?\d+\s*:\s*\$?\d+)")
_SHEET_TOKEN_REF = re.compile(r"(?:'((?:[^']|'')+)'|([^\s!(),;+\-*/&^=<>'\"]+))!")


def _wrong_source_range(formula, source_name):
    """Công thức có dải/tham chiếu 3D chạm sheet nguồn khác sheet chứa thửa không."""
    if not isinstance(formula, str) or not formula.startswith('='):
        return False
    stripped = _formula_without_strings(formula)
    for match in _SHEET_RANGE_REF.finditer(stripped):
        sheet = match.group(1).replace("''", "'") if match.group(1) else match.group(2)
        if sheet in SOURCE_SHEETS and sheet != source_name:
            return True
    for match in _SHEET_TOKEN_REF.finditer(stripped):
        sheet = match.group(1).replace("''", "'") if match.group(1) else match.group(2)
        if ':' in sheet and any(part in SOURCE_SHEETS for part in sheet.split(':')):
            return True
    return False


def _sheet_tokens(formula):
    """Tên sheet đứng trước dấu ! ngoài chuỗi ký tự (ô đơn, dải, 3D, tệp ngoài đều tính)."""
    if not isinstance(formula, str) or not formula.startswith('='):
        return []
    return [match.group(1).replace("''", "'") if match.group(1) else match.group(2)
            for match in _SHEET_TOKEN_REF.finditer(_formula_without_strings(formula))]


# Tham chiếu sheet nguồn của tệp ngoài: ='[TDP_khac.xlsx]Đất NN'!C4 (kể cả đường dẫn đầy đủ
# 'C:\…\[TDP_khac.xlsx]Đất NN'!C4), dải =INDEX('[TDP_khac.xlsx]Đất NN'!C:C,ROW()) hay ô đúng kèm
# &'[TDP_khac.xlsx]Đất NN'!C4. Trước đây lọt hẳn: tên sheet trích được là '[TDP_khac.xlsx]Đất NN'
# không thuộc SOURCE_SHEETS nên kiểm sai ô/dải sai sheet không kết luận, mà cảnh báo không trỏ nguồn
# dò chuỗi con 'Đất NN' trong công thức nên cũng không cảnh báo — Chi tiết lặng lẽ theo tệp khác.
# Tên sheet trong tệp không chứa được dấu [ ] nên dạng [tệp] + tên sheet nguồn là chắc chắn tệp ngoài.
_EXTERNAL_SOURCE = re.compile(r'\](?:' + '|'.join(map(re.escape, SOURCE_SHEETS)) + r')$')


def _external_source_ref(formula):
    """Công thức có tham chiếu sheet nguồn của tệp ngoài (giả danh sheet nguồn trong tệp) không."""
    return any(_EXTERNAL_SOURCE.search(token) for token in _sheet_tokens(formula))


def _mentions_source_sheet(formula):
    """Công thức có tham chiếu đúng tên sheet nguồn trong tệp không (không tính chuỗi con giống tên).

    Sheet 'Đất NN cũ' hay '[TDP_khac.xlsx]Đất NN' chứa chuỗi 'Đất NN' nhưng không phải sheet nguồn
    của tệp này; dò chuỗi con như trước làm các dạng đó né được cảnh báo không trỏ nguồn.
    """
    return any(token in SOURCE_SHEETS for token in _sheet_tokens(formula))


def _lookup_refs_wrong(refs, source_name, expected_column, expected_row):
    """Tham chiếu một ô nguồn có sai ô của thửa không.

    Không tham chiếu nào trỏ đúng ô (sheet chứa thửa + cột + dòng) → sai: bọc hàm/nối chuỗi
    quanh ô thửa khác vẫn chặn như dạng trần. Đã có ô đúng thì tham chiếu phụ cùng sheet +
    cùng dòng của thửa được phép (guard mã kiểu =IF('Đất NN'!A4=A4,'Đất NN'!C4,"") — không
    phân biệt được với nối thêm cột khác cùng dòng, chấp nhận caveat đó), nhưng tham chiếu
    sai sheet chứa thửa hoặc sai dòng vẫn chặn dù đi kèm ô đúng.
    """
    if not refs:
        return False
    if (source_name, expected_column, expected_row) not in refs:
        return True
    return any(sheet != source_name or row != expected_row for sheet, _column, row in refs)


# Tham chiếu một ô ngay trong Chi tiết ở cột Trạng thái/Ghi chú/In lại trước đây không qua kiểm sai ô
# (chỉ tham chiếu sheet nguồn mới xét): ='Đất NN'!C4&C5 (ô đúng kèm Trạng thái thửa dòng dưới ở Chi
# tiết) đạt hẳn không cảnh báo, còn =C5 / ='Chi tiết'!C5 / tự tham chiếu =C4 chỉ bị cảnh báo không trỏ
# nguồn — giá trị lặng lẽ theo thửa khác hoặc vòng lặp. Guard cùng dòng ở cột khác (vd =IF(B4="",…))
# là khuôn hợp lệ nên giữ; trỏ sheet phụ khác (Quy chủ) cũng giữ cảnh báo như cũ, không chặn ở đây.
def _detail_refs_wrong(formula, detail_column, detail_row):
    """Tham chiếu Chi tiết trong công thức lookup có sai dòng của thửa / tự tham chiếu không."""
    if detail_row is None:
        return False
    return any(sheet in (None, 'Chi tiết')
               and (row != detail_row or column == detail_column)
               for sheet, column, row in _cell_refs(formula))


# Cột Tờ thửa ở Chi tiết trước đây không qua kiểm sai ô (chỉ Trạng thái/Ghi chú/In lại): =F5&"_"&G5
# (mã của thửa dòng dưới), =F4&"_"&F4 (trùng cột tờ), =H4&"_"&I4 (cặp 3 cấp), ='Đất NN'!B5 (ô mã dòng
# khác) và một nửa hằng số =F4&"_1" / ="328_"&G4 (hiện đúng mã nhưng tờ/thửa đổi là mã lệch lặng lẽ,
# không phải hằng số thuần nên lookup_hang_so không bắt) đều đạt hẳn. Khuôn đúng: ghép cặp tờ/thửa
# 2 cấp cùng dòng ở Chi tiết, hoặc ô Tờ thửa / cặp tờ-thửa đúng dòng ở sheet nguồn chứa thửa.
def _ma_lookup_wrong(formula, detail_columns, detail_row, source_name, source_columns, source_row):
    """Công thức Tờ thửa có ghép/trỏ sai tờ-thửa của chính thửa không.

    Tham chiếu một ô ở Chi tiết/sheet nguồn sai dòng của thửa luôn sai, kể cả đi kèm cặp đúng
    (như guard sai dòng ở các cột lookup khác). Đủ một bộ đúng (cặp 2 cấp Chi tiết, cặp 2 cấp
    nguồn, hoặc ô Tờ thửa nguồn) thì tham chiếu phụ cùng dòng được phép (guard). Chưa đủ bộ đúng
    mà công thức còn dải ô/named range có thể cấp nửa còn lại thì không kết luận
    (OFFSET/INDIRECT đã chặn riêng lookup_tham_chieu_dong trước khi tới kiểm này)
    (như dải INDEX/MATCH ở các cột khác); còn lại là ghép thiếu nửa — nửa hằng số, trùng cột,
    cặp 3 cấp hay trỏ sheet khác — đều chặn.
    """
    if _external_source_ref(formula) or _wrong_source_range(formula, source_name):
        return True                                             # tệp ngoài/dải sheet nguồn khác không cấp mã của thửa
    refs = {('Chi tiết' if sheet is None else sheet, column, row)
            for sheet, column, row in _cell_refs(formula)}
    if not refs:
        return False                                            # dải ô/named range: không kết luận
    if any((sheet == 'Chi tiết' and row != detail_row) or (sheet == source_name and row != source_row)
           for sheet, _column, row in refs):
        return True
    complete_options = []
    if detail_columns.get('to_2') is not None and detail_columns.get('thua_2') is not None:
        complete_options.append({('Chi tiết', detail_columns['to_2'], detail_row),
                                 ('Chi tiết', detail_columns['thua_2'], detail_row)})
    if source_columns.get('to_2') is not None and source_columns.get('thua_2') is not None:
        complete_options.append({(source_name, source_columns['to_2'], source_row),
                                 (source_name, source_columns['thua_2'], source_row)})
    if source_columns.get('ma') is not None:
        complete_options.append({(source_name, source_columns['ma'], source_row)})
    if any(option <= refs for option in complete_options):
        return False
    stripped = _formula_without_strings(formula)
    if ':' in stripped:
        return False                                            # dải ô có thể cấp nửa còn lại
    unquoted = _QUOTED_SHEET.sub("''", stripped)
    for match in _IDENTIFIER.finditer(unquoted):
        name = match.group()
        rest = unquoted[match.end():].lstrip()
        if name.upper() in ('TRUE', 'FALSE') or rest.startswith(('(', '!')):
            continue                                            # hằng logic / tên hàm / tên sheet
        if re.fullmatch(r'\$?[A-Za-z]{1,3}\$?\d+', name):
            continue                                            # tham chiếu một ô đã xét ở trên
        return False                                            # named range/bảng có thể cấp nửa còn lại
    return True


def _column_index(ws):
    """{khóa nội bộ: chỉ số cột 0-based} dò theo tiêu đề dòng 2 của sheet."""
    seen, columns = Counter(), {}
    for i, cell in enumerate(ws[2]):
        name = normalize(cell.value)
        if name in PAIRED_HEADERS:
            pair = PAIRED_HEADERS[name]
            if seen[name] < len(pair):
                columns[pair[seen[name]]] = i
            seen[name] += 1
        elif name in HEADER_KEYS:
            columns.setdefault(HEADER_KEYS[name], i)
    return columns


def _duplicate_headers(ws):
    """[tiêu đề dòng 2 trùng quá số lần cho phép] — cột thường 1 lần, cặp tờ/thửa 2 lần (2 cấp + 3 cấp).

    Lần xuất hiện thừa bị `_column_index` bỏ lặng lẽ (`setdefault` lấy cột đầu, cặp tờ/thửa lần 3
    không còn khóa), nên phải chặn riêng: validator đạt trên cột đầu trong khi import có thể đọc cột sau.
    """
    seen = Counter(normalize(cell.value) for cell in ws[2])
    return [name for name in (*HEADER_KEYS, *PAIRED_HEADERS)
            if seen[name] > (len(PAIRED_HEADERS[name]) if name in PAIRED_HEADERS else 1)]


def _read_sheet(ws):
    """(cot, {mã: {khóa: ô}}, [mã trùng], [dòng mã hỏng]) — dòng dữ liệu đủ tờ + thửa 2 cấp số nguyên.

    Dòng ngăn mục (cả tờ lẫn thửa trống) bỏ qua; dòng chỉ có một nửa mã hoặc mã không phải số nguyên
    là lỗi chặn: import sẽ bỏ lặng lẽ thửa đó mà tổng vẫn có thể khớp do bù trừ.
    """
    columns = _column_index(ws)
    rows, duplicates, bad_rows = {}, [], []
    if 'to_2' not in columns or 'thua_2' not in columns:
        return columns, rows, duplicates, bad_rows
    for row in ws.iter_rows(min_row=3):
        sheet_value, parcel_value = row[columns['to_2']].value, row[columns['thua_2']].value
        code = _parcel_code(sheet_value, parcel_value)
        if not code:
            if normalize(sheet_value) or normalize(parcel_value):
                bad_rows.append(row[columns['to_2']].row)
            continue
        if code in rows:
            duplicates.append(code)
            continue
        rows[code] = {key: row[i] for key, i in columns.items()}
    return columns, rows, duplicates, bad_rows


def _listed(codes):
    codes = sorted(codes)
    return codes[:LIST_LIMIT]


def validate_sheet(path, tdp='', expected_total=None, expected_per_sheet=None):
    """Kiểm tra khô một file sheet TDP → báo cáo dict {ok, loi, canh_bao, summary, thong_ke} (JSON được).

    `summary` (thêm mới, tương thích ngược): tổng thửa nguồn/Chi tiết, số mục lỗi chặn, số cảnh báo,
    số mục lỗi chặn theo nhóm, kết luận 'dat'/'chua_dat'. Mỗi mục lỗi/cảnh báo có thêm `giai_thich`
    + `goi_y` (tiếng Việt) và `con_lai` (số mã chưa liệt kê khi vượt giới hạn 100 mã mỗi mục).

    `expected_total`: tổng thửa kỳ vọng ở sheet nguồn; `expected_per_sheet`: {tờ 2 cấp: số thửa kỳ vọng}.
    Lỗi (ok=False, chặn import/ánh xạ): thiếu sheet/cột, tiêu đề cột trùng quá số lần cho phép
    (`cot_trung`), mã trùng, dòng mã tờ-thửa hỏng một nửa/không dương,
    cặp tờ-thửa 3 cấp hỏng một nửa, Chi tiết ↔ nguồn lệch tập thửa hay lệch giá trị cột tĩnh, ô lookup Chi tiết
    trống hẳn, gõ trực tiếp, chứa tham chiếu hỏng `#REF!` ngoài chuỗi ký tự (`lookup_ref_hong`, xét trước
    hằng số/sai ô để mỗi ô chỉ một mục lỗi), chứa hằng lỗi khác ngoài chuỗi ký tự (`lookup_loi_cong_thuc`:
    `#VALUE!`/`#DIV/0!`/`#NAME?`/`#N/A`…, kể cả đi kèm ô nguồn đúng hay nằm trong nhánh IF), dùng tham chiếu
    động `OFFSET`/`INDIRECT` (`lookup_tham_chieu_dong`: neo đúng ô nhưng dịch sang thửa khác, đích theo chuỗi
    không kiểm chứng được, kể cả đích hiện đúng hay đi kèm ô nguồn đúng; INDEX/MATCH theo mã ở đúng sheet
    chứa thửa vẫn như cũ), công thức hằng số trá hình kể cả bọc hàm không trỏ ô/sheet nào
    (`lookup_hang_so`) hoặc chứa tham chiếu một ô sai sheet/cột/dòng của thửa kể cả bọc hàm/nối chuỗi
    (`lookup_sai_dong_cot` — Trạng thái/Ghi chú/In lại trỏ sai ô nguồn, tham chiếu sheet nguồn của
    tệp ngoài giả danh (`'[TDP_khac.xlsx]Đất NN'!C4`) kể cả dải/đi kèm ô đúng, hoặc tham chiếu ngay trong
    Chi tiết sai dòng của thửa/tự tham chiếu chính ô lookup kể cả đi kèm ô nguồn đúng; Tờ thửa ghép
    cặp tờ/thửa sai dòng, cặp 3 cấp, trùng một cột hay một nửa hằng số thay vì cặp 2 cấp cùng dòng ở Chi tiết hoặc ô
    Tờ thửa/cặp tờ-thửa đúng dòng ở nguồn; dải INDEX/MATCH/VLOOKUP ở đúng sheet chứa thửa không kết
    luận dòng/cột nhưng dải trỏ sheet nguồn khác chặn như sai ô, guard cùng sheet +
    cùng dòng kèm ô đúng được phép), trạng thái/in lại ngoài danh mục, Danh mục
    thiếu giá trị, diện tích không phải số dương hữu hạn (inf/nan chặn), tổng/từng tờ lệch kỳ vọng, tờ ngoài danh sách kỳ vọng.
    Cảnh báo (không chặn): TDP chưa ánh xạ Drive, chủ trống, Mã GCN trống, autoFilter kéo quá dòng dữ liệu,
    Tổng hợp lệch, công thức lookup Chi tiết không nhắc sheet nguồn nào.
    """
    p = Path(path)
    errors, warnings = [], []
    wb = openpyxl.load_workbook(p, data_only=False)
    stats = {'tep': p.name, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'tdp': tdp,
                'sheet': list(wb.sheetnames)}

    missing_sheets = [sheet_name for sheet_name in REQUIRED_SHEETS if sheet_name not in wb.sheetnames]
    if missing_sheets:
        errors.append({'loai': 'thieu_sheet', 'sheet': missing_sheets})
    source, detail, sheet_columns = {}, {}, {}
    for name in (*SOURCE_SHEETS, 'Chi tiết'):
        if name not in wb.sheetnames:
            continue
        columns, rows, duplicates, bad_rows = _read_sheet(wb[name])
        sheet_columns[name] = columns
        missing_columns = [COLUMN_NAMES.get(key, key) for key in (*HEADER_KEYS.values(), 'to_2', 'thua_2', 'to_3', 'thua_3')
                     if key not in columns and not (key == 'tdp_cu' and name in SOURCE_SHEETS)]
        if missing_columns:
            errors.append({'loai': 'thieu_cot', 'sheet': name, 'cot': missing_columns})
        duplicate_headers = _duplicate_headers(wb[name])
        if duplicate_headers:
            errors.append({'loai': 'cot_trung', 'sheet': name, 'so': len(duplicate_headers),
                           'cot': duplicate_headers})
        if duplicates:
            errors.append({'loai': 'ma_trung', 'sheet': name, 'so': len(duplicates), 'ma': _listed(duplicates)})
        if bad_rows:
            errors.append({'loai': 'dong_ma_hong', 'sheet': name, 'so': len(bad_rows),
                           'dong': bad_rows[:LIST_LIMIT]})
        if name == 'Chi tiết':
            detail = rows
        else:
            for code in rows:
                if code in source:
                    errors.append({'loai': 'ma_trung_giua_sheet_nguon', 'ma': [code], 'sheet': name})
                source.setdefault(code, (name, rows[code]))

    stats['thua_nguon'] = len(source)
    stats['thua_chi_tiet'] = len(detail)
    stats['theo_to'] = dict(sorted(Counter(code.split('_')[0] for code in source).items(), key=lambda x: int(x[0])))
    stats['theo_sheet_nguon'] = dict(Counter(sheet_name for sheet_name, _ in source.values()))
    stats['tdp_cu'] = dict(Counter(normalize(row_cells['tdp_cu'].value) for row_cells in detail.values() if 'tdp_cu' in row_cells))
    stats['ma_loai_dat'] = dict(Counter(normalize(row_cells['ma_loai_dat'].value) for _, row_cells in source.values()
                                           if 'ma_loai_dat' in row_cells))
    stats['chu_trong_nguon'] = sum(1 for _, row_cells in source.values() if 'chu' in row_cells and not normalize(row_cells['chu'].value))
    stats['ma_gcn_trong_nguon'] = sum(1 for _, row_cells in source.values() if 'ma_gcn' in row_cells and not normalize(row_cells['ma_gcn'].value))

    missing_in_detail, extra_in_detail = set(source) - set(detail), set(detail) - set(source)
    if missing_in_detail:
        errors.append({'loai': 'thieu_o_chi_tiet', 'so': len(missing_in_detail), 'ma': _listed(missing_in_detail)})
    if extra_in_detail:
        errors.append({'loai': 'thua_o_chi_tiet', 'so': len(extra_in_detail), 'ma': _listed(extra_in_detail)})

    # Cột tĩnh Chi tiết phải khớp sheet nguồn từng thửa; cột lookup phải là công thức, không gõ trực tiếp.
    # Công thức lookup (trừ Tờ thửa, vốn ghép ngay trong Chi tiết) không nhắc sheet nguồn nào thì cảnh báo:
    # dấu hiệu trỏ nhầm sheet/dòng khiến Trạng thái/Ghi chú/In lại lặng lẽ sai — chỉ cảnh báo vì công thức
    # hợp lệ vẫn có thể trỏ sheet phụ khác (vd Quy chủ).
    mismatched, typed_directly, lookup_empty, lookup_broken_ref, lookup_error_literal, lookup_dynamic, lookup_constant, lookup_off_source, lookup_wrong_cell = {}, {}, {}, {}, {}, {}, {}, {}, {}
    for code in set(detail) & set(source):
        _, source_row = source[code]
        for key in DETAIL_COMPARE_KEYS:
            if key in detail[code] and key in source_row and normalize(detail[code][key].value) != normalize(source_row[key].value):
                mismatched.setdefault(key, []).append(code)
    for code, row_cells in detail.items():
        for key in DETAIL_LOOKUP_KEYS:
            value = row_cells[key].value if key in row_cells else None
            if key in row_cells and (value is None or (isinstance(value, str) and not value.strip())):
                # Trống hẳn cũng chặn như gõ trực tiếp: xoá trắng ô lookup làm Trạng thái/In lại mất lặng lẽ.
                lookup_empty.setdefault(key, []).append(code)
            elif value is not None and not (isinstance(value, str) and value.startswith('=')):
                typed_directly.setdefault(key, []).append(code)
            elif _has_broken_ref(value):
                # #REF! xét trước hằng số/sai ô: =#REF! không phải hằng số trá hình mà là tham chiếu
                # đích đã bị xoá, còn ô đúng kèm &#REF! vẫn thành lỗi — mỗi ô chỉ một mục lỗi chặn.
                lookup_broken_ref.setdefault(key, []).append(code)
            elif _has_error_literal(value):
                # Hằng lỗi khác xét như #REF!: ô đúng kèm &#VALUE! hay #DIV/0! trong nhánh IF vẫn
                # thành lỗi, còn =#NAME? không phải hằng số trá hình — mỗi ô chỉ một mục lỗi chặn.
                lookup_error_literal.setdefault(key, []).append(code)
            elif _has_dynamic_ref(value):
                # OFFSET/INDIRECT xét trước hằng số/sai ô: neo đúng ô nhưng dịch sang thửa khác thì
                # kiểm sai ô không thấy, INDIRECT chuỗi đích đúng không phải hằng số trá hình mà là
                # đích động không kiểm chứng được — mỗi ô chỉ một mục lỗi chặn.
                lookup_dynamic.setdefault(key, []).append(code)
            elif _is_constant_formula(value):
                # Hằng số trá hình công thức (kể cả Tờ thửa ="328_1" vốn không bị cảnh báo trỏ nguồn):
                # chặn như gõ trực tiếp, không hạ xuống cảnh báo lookup_khong_tro_nguon.
                lookup_constant.setdefault(key, []).append(code)
            elif key == 'ma' and isinstance(value, str) and value.startswith('='):
                # Tờ thửa phải ghép cặp tờ/thửa 2 cấp cùng dòng ở Chi tiết (hoặc trỏ ô Tờ thửa/cặp
                # tờ-thửa đúng dòng ở nguồn): ghép dòng khác/cặp 3 cấp/một nửa hằng số là mã lệch
                # lặng lẽ. Thửa thừa ở Chi tiết đã bị thua_o_chi_tiet chặn, không nhân đôi mục lỗi.
                if code in source:
                    source_name, source_row = source[code]
                    detail_row = row_cells['to_2'].row if 'to_2' in row_cells else row_cells[key].row
                    if _ma_lookup_wrong(value, sheet_columns.get('Chi tiết', {}), detail_row,
                                        source_name, sheet_columns.get(source_name, {}),
                                        source_row['to_2'].row if 'to_2' in source_row else None):
                        lookup_wrong_cell.setdefault(key, []).append(code)
            elif isinstance(value, str) and value.startswith('='):
                # Mọi tham chiếu một ô tới sheet nguồn (kể cả bọc hàm/nối chuỗi) phải trỏ đúng sheet
                # chứa thửa + cột + dòng; sai là lặng lẽ lấy Trạng thái/Ghi chú/In lại của thửa khác.
                # Tên sheet nguồn chỉ nhắc trong chuỗi ký tự không tính là trỏ nguồn.
                refs = _source_cell_refs(value)
                if code in source and _external_source_ref(value):
                    # Sheet nguồn của tệp ngoài giả danh sheet nguồn trong tệp: chặn như sai ô, kể cả
                    # đi kèm ô đúng; thửa thừa ở Chi tiết đã bị thua_o_chi_tiet chặn, không nhân đôi.
                    lookup_wrong_cell.setdefault(key, []).append(code)
                elif code in source and _detail_refs_wrong(
                        value, sheet_columns.get('Chi tiết', {}).get(key),
                        row_cells[key].row if key in row_cells else None):
                    # Tham chiếu Chi tiết sai dòng/tự tham chiếu chặn như sai ô nguồn, kể cả đi kèm
                    # ô nguồn đúng; thửa thừa ở Chi tiết đã bị thua_o_chi_tiet chặn, không nhân đôi.
                    lookup_wrong_cell.setdefault(key, []).append(code)
                elif code in source and _wrong_source_range(value, source[code][0]):
                    # Dải INDEX/MATCH trỏ sheet nguồn khác chặn như sai ô, kể cả đi kèm ô đúng;
                    # dải đúng sheet chứa thửa vẫn không kết luận dòng/cột như cũ.
                    lookup_wrong_cell.setdefault(key, []).append(code)
                elif refs and code in source:
                    source_name, source_row = source[code]
                    expected_column = sheet_columns.get(source_name, {}).get(key)
                    expected_row = source_row[key].row if key in source_row else None
                    if _lookup_refs_wrong(refs, source_name, expected_column, expected_row):
                        lookup_wrong_cell.setdefault(key, []).append(code)
                elif not _mentions_source_sheet(value):
                    lookup_off_source.setdefault(key, []).append(code)
    for key, codes in sorted(mismatched.items()):
        errors.append({'loai': 'lech_chi_tiet_nguon', 'cot': COLUMN_NAMES.get(key, key), 'so': len(codes), 'ma': _listed(codes)})
    for key, codes in sorted(typed_directly.items()):
        errors.append({'loai': 'chi_tiet_go_truc_tiep', 'cot': COLUMN_NAMES.get(key, key), 'so': len(codes), 'ma': _listed(codes)})
    for key, codes in sorted(lookup_empty.items()):
        errors.append({'loai': 'lookup_trong', 'cot': COLUMN_NAMES.get(key, key), 'so': len(codes), 'ma': _listed(codes)})
    for key, codes in sorted(lookup_broken_ref.items()):
        errors.append({'loai': 'lookup_ref_hong', 'cot': COLUMN_NAMES.get(key, key), 'so': len(codes), 'ma': _listed(codes)})
    for key, codes in sorted(lookup_error_literal.items()):
        errors.append({'loai': 'lookup_loi_cong_thuc', 'cot': COLUMN_NAMES.get(key, key), 'so': len(codes), 'ma': _listed(codes)})
    for key, codes in sorted(lookup_dynamic.items()):
        errors.append({'loai': 'lookup_tham_chieu_dong', 'cot': COLUMN_NAMES.get(key, key), 'so': len(codes), 'ma': _listed(codes)})
    for key, codes in sorted(lookup_constant.items()):
        errors.append({'loai': 'lookup_hang_so', 'cot': COLUMN_NAMES.get(key, key), 'so': len(codes), 'ma': _listed(codes)})
    for key, codes in sorted(lookup_wrong_cell.items()):
        errors.append({'loai': 'lookup_sai_dong_cot', 'cot': COLUMN_NAMES.get(key, key), 'so': len(codes), 'ma': _listed(codes)})

    # Cặp tờ-thửa 3 cấp: cả hai trống = chưa có số 3 cấp (bỏ qua); hỏng một nửa/không nguyên dương là lỗi chặn
    # như mã 2 cấp — thửa sẽ không khớp được tờ xã cũ khi vẽ bản đồ/tách thôn.
    broken_3level = {}
    for sheet_name, rows_by_code in [(name, {code: row for code, (src, row) in source.items() if src == name})
                                     for name in SOURCE_SHEETS] + [('Chi tiết', detail)]:
        for code, row_cells in rows_by_code.items():
            if 'to_3' not in row_cells or 'thua_3' not in row_cells:
                continue
            sheet_3, parcel_3 = row_cells['to_3'].value, row_cells['thua_3'].value
            if (normalize(sheet_3) or normalize(parcel_3)) and not _parcel_code(sheet_3, parcel_3):
                broken_3level.setdefault(sheet_name, []).append(code)
    for sheet_name in (*SOURCE_SHEETS, 'Chi tiết'):
        codes = broken_3level.get(sheet_name)
        if codes:
            errors.append({'loai': 'ma_3_cap_hong', 'sheet': sheet_name, 'so': len(codes), 'ma': _listed(codes)})
    for key, codes in sorted(lookup_off_source.items()):
        warnings.append({'loai': 'lookup_khong_tro_nguon', 'cot': COLUMN_NAMES.get(key, key),
                         'so': len(codes), 'ma': _listed(codes)})

    # Giá trị nguồn: trạng thái/in lại trong danh mục, diện tích số dương hữu hạn, mã loại đất không trống.
    off_catalog, bad_area, missing_land_type = {}, [], []
    total_area = 0.0
    for code, (_, row_cells) in source.items():
        for key, catalog in (('trang_thai', FORM_STATUS), ('in_lai', REPRINT)):
            if key in row_cells and normalize(row_cells[key].value) not in catalog:
                off_catalog.setdefault(key, []).append(code)
        area = _number(row_cells['dien_tich'].value) if 'dien_tich' in row_cells else None
        if area is None or area <= 0:
            bad_area.append(code)
        else:
            total_area += area
        if 'ma_loai_dat' in row_cells and not normalize(row_cells['ma_loai_dat'].value):
            missing_land_type.append(code)
    stats['tong_dien_tich_nguon'] = round(total_area, 1)
    for key, codes in sorted(off_catalog.items()):
        errors.append({'loai': 'ngoai_danh_muc', 'cot': COLUMN_NAMES.get(key, key), 'so': len(codes), 'ma': _listed(codes)})
    if bad_area:
        errors.append({'loai': 'dien_tich_hong', 'so': len(bad_area), 'ma': _listed(bad_area)})
    if missing_land_type:
        errors.append({'loai': 'thieu_ma_loai_dat', 'so': len(missing_land_type), 'ma': _listed(missing_land_type)})

    if 'Danh mục' in wb.sheetnames:
        catalog = [normalize(c.value) for c in wb['Danh mục']['A'] if normalize(c.value)]
        stats['danh_muc'] = catalog
        missing_catalog = [value for value in (*FORM_STATUS[1:], *REPRINT[1:]) if value not in catalog]
        if missing_catalog:
            errors.append({'loai': 'danh_muc_thieu', 'gia_tri': missing_catalog})

    if expected_total is not None and len(source) != expected_total:
        errors.append({'loai': 'tong_lech_ky_vong', 'ky_vong': expected_total, 'thuc_te': len(source)})
    for sheet_no, expected in sorted((expected_per_sheet or {}).items(), key=lambda x: int(x[0])):
        actual = stats['theo_to'].get(str(sheet_no), 0)
        if actual != expected:
            errors.append({'loai': 'to_lech_ky_vong', 'to': str(sheet_no), 'ky_vong': expected, 'thuc_te': actual})
    # Tờ có ở nguồn nhưng ngoài danh sách kỳ vọng cũng chặn: vd kiểm Thiết Sơn 328–331 mà file lẫn thửa
    # tờ 326–327 (phần đã thuộc Ngân Xuân) thì tổng có thể vẫn khớp do bù trừ, import sẽ sai phạm vi.
    if expected_per_sheet:
        for sheet_no in sorted(set(stats['theo_to']) - {str(k) for k in expected_per_sheet}, key=int):
            codes = [code for code in source if code.split('_')[0] == sheet_no]
            errors.append({'loai': 'to_ngoai_ky_vong', 'to': sheet_no, 'so': len(codes), 'ma': _listed(codes)})

    # Tổng hợp: dòng "Cộng" cột Tổng thửa (dò theo tiêu đề dòng 3) phải khớp số thửa nguồn.
    if 'Tổng hợp' in wb.sheetnames:
        ws = wb['Tổng hợp']
        total_column = next((i for i, cell in enumerate(ws[3]) if normalize(cell.value) == 'Tổng thửa'), None)
        if total_column is not None:
            for row in ws.iter_rows(min_row=4, values_only=True):
                if normalize(row[0]) == 'Cộng' and _number(row[total_column]) is not None and int(_number(row[total_column])) != len(source):
                    warnings.append({'loai': 'tong_hop_lech', 'tong_hop': int(_number(row[total_column])),
                                     'thua_nguon': len(source)})

    # autoFilter Chi tiết kéo quá dòng dữ liệu cuối: dấu hiệu file dựng dở / vùng lọc thừa (openpyxl
    # sửa file cũng hay làm hỏng filter — sửa xong phải khôi phục nguyên văn rồi kiểm lại bằng lệnh này).
    if 'Chi tiết' in wb.sheetnames and detail:
        ws = wb['Chi tiết']
        last_row = max(row_cells['to_2'].row for row_cells in detail.values())
        ref = ws.auto_filter.ref or ''
        ref_end = ref.rsplit(':', 1)[-1]
        ref_row = ''.join(c for c in ref_end if c.isdigit())
        if ref_row and int(ref_row) > last_row:
            warnings.append({'loai': 'filter_thua', 'filter': ref, 'dong_du_lieu_cuoi': last_row})

    if stats['chu_trong_nguon']:
        warnings.append({'loai': 'chu_trong', 'so': stats['chu_trong_nguon'],
                         'ghi_chu': 'chủ trống giữ trống khi import, không suy chủ'})
    if tdp:
        mapping = DEFAULT_TDP_FILES.get(unicodedata.normalize('NFC', tdp.strip()))
        stats['anh_xa_drive'] = mapping['ten_file'] if mapping else None
        if not mapping:
            warnings.append({'loai': 'chua_anh_xa_drive', 'tdp': tdp,
                             'ghi_chu': 'chưa có file Drive chính thức trong DEFAULT_TDP_FILES — '
                                        'không đoán sang file TDP khác; có file rồi mới thêm ánh xạ (PR riêng)'})
    errors = [_enrich(item) for item in errors]
    warnings = [_enrich(item) for item in warnings]
    summary = {'thua_nguon': len(source), 'thua_chi_tiet': len(detail),
               'so_loi_chan': len(errors), 'so_canh_bao': len(warnings),
               'nhom_loi_chan': dict(sorted(Counter(item['loai'] for item in errors).items())),
               'ket_luan': 'dat' if not errors else 'chua_dat'}
    return {'ok': not errors, 'loi': errors, 'canh_bao': warnings, 'tom_tat': summary, 'thong_ke': stats}
