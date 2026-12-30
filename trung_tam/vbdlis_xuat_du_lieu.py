"""Exporter VBDLIS (Giai đoạn 2 — kế hoạch tích hợp VBDLIS, 07/12/2026).

Xuất file dữ liệu nạp cho extension "VBDLIS Điền Nhanh" từ danh sách TB của một đợt, **chuẩn chính là CSV**
(theo extension 1.21.18, "file luôn đúng", tránh Excel đổi số 0 đầu CCCD / diện tích). XLSX giữ lại qua
`tools/vbdlis-dien-nhanh/skill/du-lieu-tool-cam-ly/scripts/json2xlsx.py` đã có trong repo — cùng một mô hình
hàng (1 dòng Người nộp + các dòng Chủ + các dòng Thửa) và cùng 19 cột, nên CSV này và XLSX đó nạp vào
extension cho kết quả giống nhau.

Đầu vào (không nối thẳng CSDL — xem "Chưa nối CSDL" dưới):
- `ds_tb`: danh sách TB, mỗi TB đúng hình dạng JSON mà skill dùng (`SKILL.md` §5):
  `{'tb', 'thon', 'soBienNhan', 'diaChiTaiSan', 'giayTo' (danh sách), 'ghiChu',
    'nguoiNop': {'hoTen', 'soGiayTo', 'diaChi'},
    'chu': [{'hoTen', 'ngaySinh', 'namSinh', 'gioiTinh', 'loaiGiayTo', 'soGiayTo', 'diaChi'}],
    'thua': [{'soTo', 'soThua', 'dienTich', 'mdsd', 'nguonGoc', 'thoiHan', 'diaChi'}]}`
  Các trường `thon`, `tep_tbxn`, `tep_ddk` (đường dẫn file TBXN/DDK đã ký) là tùy chọn — chỉ có khi chạy từ
  máy thợ có file ký số; không có thì để trống, không tự đoán.
- `cau_hinh`: dict cấu hình VBDLIS của địa bàn, đúng khuôn `trung_tam/vbdlis_cau_hinh.py`
  (`ConfigVbdlis`, Giai đoạn 1). Khi gộp vào repo, tuyến API / CLI phải kiểm khuôn bằng `ConfigVbdlis`
  trước rồi mới đưa dict vào đây; module này chỉ kiểm các khóa nó dùng, để chạy độc lập trong test.

Cấu hình dùng vào việc gì:
- `so_bien_nhan.mau` + `che_do`: sinh số biên nhận (`thua_dau`: thửa đầu; `noi_moi_thua`: nối mọi thửa).
- `mdsd_dat_o`: `giu_ont` giữ nguyên ONT / ONT+CLN; `doi_odt` đổi ONT / ONT+CLN → ODT.
- `ma_dvhc`: thay vào mẫu số biên nhận; thiếu mẫu thì TB đó không xuất được (ghi lý do).
- `nguon_goc` / `thoi_han` trong cấu hình KHÔNG ghi vào file: để trống để extension tự điền theo xã
  (đúng quy tắc skill §5), trừ khi dữ liệu thửa ghi khác chuẩn — khi đó ghi giá trị khác + cờ trong Ghi chú.
  Sau Giai đoạn 3 extension đọc cấu hình thẳng từ API nên ô trống vẫn ra đúng giá trị của xã.

Quy tắc thiếu dữ liệu (khớp skill §1, §4):
- LOẠI, không xuất TB đó (ghi lý do vào `khong-xuat-<đợt>.csv`): thiếu số TB; không có thửa nào; thửa
  thiếu số tờ / số thửa / diện tích; diện tích không phải số > 0 (chỉ chấp nhận dấu chấm thập phân, `56.5`);
  người nộp thiếu họ tên hoặc số giấy tờ; CCCD/CMND không phải 9 hoặc 12 chữ số; CCCD 12 số mà năm sinh
  hoặc giới tính (khi đã có) không khớp mã số trong CCCD — dấu hiệu thẻ kẹp của người khác; trùng số TB
  trong đợt; trùng CCCD + bộ thửa với đợt trước (đưa qua `da_xuat`); chưa có mẫu số biên nhận;
  thửa thiếu MĐSD.
- XUẤT KÈM CỜ "Cần xem" trong Ghi chú (vẫn xuất, để người vận hành đối chiếu): thiếu ngày sinh /
  giới tính (thường TBXN không có — lấy từ MRZ thẻ sau); nguồn gốc / thời hạn khác chuẩn; MĐSD ONT+CLN;
  `noi_moi_thua` mà TB có > 1 thửa (dạng nối chưa xác minh trên VBDLIS thật — xem docs).

Chưa nối CSDL: chưa xác minh được dữ liệu Cẩm Lý đã ở PostgreSQL chưa (câu hỏi treo từ Giai đoạn 0),
nên module này chưa có hàm truy vấn `ho_so` / `chu_don` / `thua`. Khi câu đó có đáp án, thêm một lớp
chuyển đổi riêng (DB → hình dạng JSON trên) rồi nối vào CLI, không sửa logic xuất ở đây. Bảng ánh xạ
từng cột ← bảng/field nào trong DB ghi ở `docs/vbdlis-xuat-du-lieu.md` mục "Cần xem".

Không có dữ liệu cá nhân thật trong file này hay trong test: mọi ví dụ đều là dữ liệu giả.
"""

import csv
import io
import json
import re
import unicodedata
from pathlib import Path

# 19 cột, đúng thứ tự + đúng tên cột như json2xlsx.py COLS và skill §5. Đổi thứ tự ở đây là đổi file nạp.
EXPORT_COLUMN = [
    ('tb', 'TB'), ('dong', 'Dòng'), ('hoTen', 'Họ tên'), ('ngaySinh', 'Ngày sinh'),
    ('namSinh', 'Năm sinh'), ('gioiTinh', 'Giới tính'), ('loaiGiayTo', 'Loại giấy tờ'),
    ('soGiayTo', 'Số giấy tờ'), ('soTo', 'Số tờ'), ('soThua', 'Số thửa'),
    ('dienTich', 'Diện tích'), ('mdsd', 'MĐSD'), ('nguonGoc', 'Nguồn gốc'),
    ('thoiHan', 'Thời hạn'), ('diaChi', 'Địa chỉ'), ('soBienNhan', 'Số biên nhận'),
    ('diaChiTaiSan', 'Địa chỉ tài sản'), ('giayTo', 'Giấy tờ'), ('ghiChu', 'Ghi chú'),
]

# danh-sach-<đợt>.csv: đúng 12 cột như skill §6 (để đối chiếu + chia thư mục TB).
LIST_COLUMN = [
    ('tb', 'TB'), ('phan', 'Phần'), ('thon', 'Thôn'), ('hoTen', 'Họ tên'),
    ('soGiayTo', 'CCCD'), ('ngaySinh', 'Ngày sinh'), ('gioiTinh', 'Giới tính'),
    ('soThua', 'Số thửa'), ('soBienNhan', 'Số biên nhận'), ('tep_tbxn', 'File TBXN'),
    ('tep_ddk', 'File đơn'), ('ghiChu', 'Ghi chú'),
]

JOIN_MODE = 'noi_moi_thua'
_GENDER_FROM_CCCD = {'0': 'Nam', '1': 'Nữ', '2': 'Nam', '3': 'Nữ'}   # chữ số thứ 4 của CCCD 12 số
_RECEIPT_NUMBER_PATTERN = re.compile(r'\{to\}.*\{thua\}|\{thua\}.*\{to\}')


def _string(value):
    return '' if value is None else str(value).strip()


def _is_area_number(value):
    """Diện tích hợp lệ: số > 0, dấu chấm thập phân ('56.5'). Dấu phẩy là sai — sửa ở nguồn, không tự đoán."""
    try:
        return float(_string(value)) > 0
    except (TypeError, ValueError):
        return False


def create_receipt_number(config, parcel):
    """Sinh số biên nhận từ mẫu cấu hình. `thua` là danh sách thửa (đã kiểm, ít nhất 1 thửa).

    `thua_dau`: `KH2959.07519.<tờ>.<thửa>` của thửa đầu (khớp panel.js dòng 2220–2225).
    `noi_moi_thua`: nối mọi thửa bằng `-`, vd `KH2959.07777.20.15-20.16` — CHƯA XÁC MINH: trong repo
    không có code hay ví dụ nào cho dạng nối (chỉ có ghi chú "nối mọi thửa"); kiểm lại trên VBDLIS thật
    trước lần chạy Việt Yên đầu tiên, rồi sửa hàm này + test.
    Trả về None khi cấu hình thiếu mẫu hoặc mẫu thiếu chỗ `{to}` / `{thua}`.
    """
    receipt_number = (config or {}).get('so_bien_nhan') or {}
    sample = _string(receipt_number.get('mau'))
    if not parcel or not sample or not _RECEIPT_NUMBER_PATTERN.search(sample):
        return None
    code_admin_unit = _string((config or {}).get('ma_dvhc'))

    def mot(parcel_one):
        return sample.replace('{ma_dvhc}', code_admin_unit).replace('{to}', _string(parcel_one.get('soTo'))).replace(
            '{thua}', _string(parcel_one.get('soThua')))

    if receipt_number.get('che_do') == JOIN_MODE and len(parcel) > 1:
        first = mot(parcel[0])
        return first + ''.join('-' + _string(t.get('soTo')) + '.' + _string(t.get('soThua')) for t in parcel[1:])
    return mot(parcel[0])


def change_residential_land_use(land_use, config):
    """MĐSD đất ở theo cấu hình: `doi_odt` đổi ONT / ONT+CLN → ODT; `giu_ont` (mặc định) giữ nguyên."""
    land_use = _string(land_use)
    if (config or {}).get('mdsd_dat_o') == 'doi_odt' and land_use in ('ONT', 'ONT+CLN'):
        return 'ODT'
    return land_use


def _check_cccd(chu, ly_do):
    """CCCD/CMND phải là 9 hoặc 12 chữ số. Với CCCD 12 số, năm sinh + giới tính (khi đã có) phải khớp mã
    trong số — không khớp là dấu hiệu thẻ kẹp của người khác (skill §4) nên loại TB."""
    number = _string(chu.get('soGiayTo'))
    if not number.isdigit() or len(number) not in (9, 12):
        ly_do.append('số giấy tờ không phải 9 hoặc 12 chữ số')
        return
    if len(number) == 12:
        nam = _string(chu.get('namSinh'))
        if nam and nam != ('19' if number[3] in '01' else '20') + number[4:6]:
            ly_do.append('năm sinh không khớp số CCCD')
        limit = _string(chu.get('gioiTinh'))
        if limit and limit != _GENDER_FROM_CCCD.get(number[3]):
            ly_do.append('giới tính không khớp số CCCD')


def check_notice(tb, config, tb_already_replace, cccd_parcel_already_replace):
    """Trả về danh sách lý do loại TB (rỗng = xuất được). Không sửa `tb`."""
    ly_do = []
    so_tb = _string(tb.get('tb'))
    if not so_tb:
        return ['thiếu số TB']
    parcel = tb.get('thua') or []
    if not parcel:
        ly_do.append('không có thửa nào')
    for i, t in enumerate(parcel, 1):
        if not _string(t.get('soTo')):
            ly_do.append(f'thửa {i} thiếu số tờ')
        if not _string(t.get('soThua')):
            ly_do.append(f'thửa {i} thiếu số thửa')
        if not _is_area_number(t.get('dienTich')):
            ly_do.append(f'thửa {i} thiếu diện tích hoặc diện tích không phải số > 0')
        if not _string(t.get('mdsd')):
            ly_do.append(f'thửa {i} thiếu MĐSD')
    user_submit = tb.get('nguoiNop') or {}
    if not _string(user_submit.get('hoTen')):
        ly_do.append('người nộp thiếu họ tên')
    if not _string(user_submit.get('soGiayTo')):
        ly_do.append('người nộp thiếu số giấy tờ')
    for chu in tb.get('chu') or []:
        _check_cccd(chu, ly_do)
    _check_cccd(user_submit, ly_do)
    if so_tb in tb_already_replace:
        ly_do.append('trùng số TB trong đợt')
    key = (_string(user_submit.get('soGiayTo')),
            tuple(sorted((_string(t.get('soTo')), _string(t.get('soThua'))) for t in parcel)))
    if key[0] and key in cccd_parcel_already_replace:
        ly_do.append('trùng CCCD + bộ thửa với đợt trước')
    if create_receipt_number(config, parcel) is None:
        ly_do.append('cấu hình chưa có mẫu số biên nhận')
    return ly_do


def _has_need_view(tb, config, receipt_number):
    """Các cờ "Cần xem" ghi vào Ghi chú của TB xuất được (không loại TB)."""
    has = []
    for chu in tb.get('chu') or []:
        if not _string(chu.get('ngaySinh')):
            has.append('chưa có ngày sinh')
            break
    if (config or {}).get('so_bien_nhan', {}).get('che_do') == JOIN_MODE and len(tb.get('thua') or []) > 1:
        has.append('số biên nhận nối nhiều thửa — dạng nối chưa xác minh trên VBDLIS thật')
    if any(_string(t.get('mdsd')) == 'ONT+CLN' for t in tb.get('thua') or []):
        has.append('thửa ONT+CLN')
    for t in tb.get('thua') or []:
        if _string(t.get('nguonGoc')) or _string(t.get('thoiHan')):
            has.append('nguồn gốc / thời hạn ghi khác chuẩn')
            break
    return has


def notice_row(tb, config):
    """Các hàng CSV của một TB đã qua kiểm: 1 dòng Người nộp + các dòng Chủ + các dòng Thửa, đúng như
    `json2xlsx.rows_of`. Mọi giá trị đều là chuỗi (CSV không có kiểu — số 0 đầu CCCD và `56.5` giữ nguyên)."""
    parcel = tb.get('thua') or []
    receipt_number = create_receipt_number(config, parcel) or ''
    has = _has_need_view(tb, config, receipt_number)
    write_owner = _string(tb.get('ghiChu'))
    if has:
        write_owner = (write_owner + '; ' if write_owner else '') + 'Cần xem: ' + '; '.join(has)
    shared = {'tb': _string(tb.get('tb')), 'soBienNhan': receipt_number,
             'diaChiTaiSan': _string(tb.get('diaChiTaiSan')),
             'giayTo': '; '.join(tb.get('giayTo') or []), 'ghiChu': write_owner}
    user_submit = tb.get('nguoiNop') or {}
    row = [{**shared, 'dong': 'Người nộp', 'hoTen': _string(user_submit.get('hoTen')),
             'soGiayTo': _string(user_submit.get('soGiayTo')), 'diaChi': _string(user_submit.get('diaChi'))}]
    for i, p in enumerate(tb.get('chu') or [], 1):
        row.append({'dong': f'Chủ {i}', **{k: _string(p.get(k)) for k in
                                            ('hoTen', 'ngaySinh', 'namSinh', 'gioiTinh', 'loaiGiayTo',
                                             'soGiayTo', 'diaChi')}})
    for i, t in enumerate(parcel, 1):
        row.append({'dong': f'Thửa {i}', **{k: _string(t.get(k)) for k in
                                             ('soTo', 'soThua', 'dienTich', 'nguonGoc', 'thoiHan', 'diaChi')},
                     'mdsd': change_residential_land_use(t.get('mdsd'), config)})
    return [{k: r.get(k, '') for k, _ in EXPORT_COLUMN} for r in row]


def split_parts(list_tb, number_part):
    """Chia danh sách TB (đã qua kiểm, giữ đúng thứ tự) thành `so_phan` phần liên tiếp, cân theo số thửa
    (khớp skill §6: không tách riêng đất ở). Mỗi phần ít nhất 1 TB — `so_phan` lớn hơn số TB thì lỗi."""
    if number_part < 1:
        raise ValueError('số phần phải ≥ 1')
    if number_part > len(list_tb):
        raise ValueError(f'số phần ({number_part}) lớn hơn số TB xuất được ({len(list_tb)})')
    total = sum(len(t.get('thua') or []) for t in list_tb)
    area_accumulate = []
    run = 0
    for t in list_tb:
        run += len(t.get('thua') or [])
        area_accumulate.append(run)
    cut = [0]
    for k in range(1, number_part):
        item = k * total / number_part
        # điểm cắt gần mốc nhất, vẫn giữ mỗi phần ≥ 1 TB và các điểm cắt tăng dần
        i = min(range(cut[-1], len(list_tb) - (number_part - k)), key=lambda j: abs(area_accumulate[j] - item))
        cut.append(i + 1)
    cut.append(len(list_tb))
    return [list_tb[cut[i]:cut[i + 1]] for i in range(number_part)]


_NEGATIVE_NUMBER = re.compile(r'-\d+(?:[.,]\d+)?\Z')


def neutralize_csv_cell(cell):
    """Ô chữ bắt đầu (sau khoảng trắng / tab / xuống dòng đầu) bằng `= + - @` → thêm tiền tố `'` để Excel đọc là
    chữ, không chạy công thức / DDE khi người nhận mở file (CSV formula injection, #1030). Số âm hợp lệ
    (`-5`, `-1,5`) giữ nguyên; ô không phải chữ giữ nguyên."""
    if not isinstance(cell, str):
        return cell
    cut = cell.lstrip(' \t\r\n')
    if cut[:1] in ('=', '+', '-', '@') and not _NEGATIVE_NUMBER.match(cut):
        return "'" + cell
    return cell


def write_csv(row, column):
    """Một file CSV hoàn chỉnh dạng text: utf-8-sig (Excel Windows mở đúng tiếng Việt), CRLF, mọi ô là chuỗi;
    ô nguy hiểm công thức qua trung_hoa_o_csv (#1030)."""
    buf = io.StringIO(newline='')
    write = csv.writer(buf, lineterminator='\r\n')
    write.writerow([neutralize_csv_cell(receive) for _, receive in column])
    for r in row:
        write.writerow([neutralize_csv_cell(r.get(k, '')) for k, _ in column])
    return '\ufeff' + buf.getvalue()


def _write_csv(path, row, column):
    """Ghi CSV dạng text ra tệp: mở với newline='' để không nhân đôi \r\n trên Windows (Path.write_text dùng newline=None
    nên '\r\n' trong text thành '\r\r\n' khi ghi, đọc lại thành dòng trống)."""
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(write_csv(row, column))


def clean_batch_name(name_batch):
    """Làm sạch tên đợt để ghép vào tên file CSV (docs/quy-uoc-ten-file.md, issue #1041).

    Tên đợt do người dùng đặt tự do (có dấu, khoảng trắng, ký tự cấm của Windows, thậm chí
    `../`) không được đi thẳng vào đường dẫn file: bỏ dấu, mọi ký tự ngoài `[A-Za-z0-9._-]`
    thành `-`, gộp `-` liên tiếp, cắt đầu/cuối `-` và `.`, giới hạn 60 ký tự. Tên rỗng sau
    làm sạch thành `dot`. Tên hiển thị đầy đủ vẫn giữ ở báo cáo trả về (`dot`), chỉ tên file
    dùng bản đã làm sạch. Tên đã sạch (vd `Cam-Ly-01-12`) giữ nguyên.
    """
    no_first = unicodedata.normalize('NFKD', str(name_batch or '').replace('đ', 'd').replace('Đ', 'D'))
    ascii_ = ''.join(c for c in no_first if not unicodedata.combining(c))
    clean = re.sub(r'[^A-Za-z0-9._-]+', '-', ascii_)
    clean = re.sub(r'-{2,}', '-', clean).strip('-.')[:60].strip('-.')
    return clean or 'dot'


def export_batch(list_tb, config, name_batch, number_part, folder_out, already_export=None):
    """Xuất cả đợt: `du-lieu-<đợt>-Phan-k.csv` cho từng phần + `danh-sach-<đợt>.csv` + `khong-xuat-<đợt>.csv`.

    `<đợt>` trong tên file là `clean_batch_name(ten_dot)`; báo cáo trả về vẫn giữ `ten_dot` gốc.

    `da_xuat`: `{'tb': [...], 'cccd_thua': [[cccd, [[to, thua], ...]], ...]}` — số TB và CCCD + bộ thửa của
    các đợt trước cùng địa bàn, để chống trùng (skill §2). Trả về báo cáo dict (số TB / thửa từng phần,
    danh sách TB không xuất + lý do, đường dẫn file) — CLI in báo cáo này ra.
    """
    already_export = already_export or {}
    tb_already_replace = set(already_export.get('tb') or [])
    cccd_parcel_already_replace = {(cccd, tuple(tuple(x) for x in bo)) for cccd, bo in (already_export.get('cccd_thua') or [])}
    allowed, no = [], []
    for tb in list_tb:
        ly_do = check_notice(tb, config, tb_already_replace, cccd_parcel_already_replace)
        if ly_do:
            no.append({'tb': _string(tb.get('tb')) or '(không số)', 'ly_do': '; '.join(ly_do)})
            continue
        allowed.append(tb)
        tb_already_replace.add(_string(tb.get('tb')))
        user_submit = tb.get('nguoiNop') or {}
        cccd_parcel_already_replace.add((_string(user_submit.get('soGiayTo')), tuple(sorted(
            (_string(t.get('soTo')), _string(t.get('soThua'))) for t in tb.get('thua') or []))))
    if not allowed:
        raise ValueError('không có TB nào xuất được: ' + '; '.join(k['tb'] + ': ' + k['ly_do'] for k in no))
    part = split_parts(allowed, number_part)
    name_batch_clean = clean_batch_name(name_batch)
    folder_out = Path(folder_out)
    folder_out.mkdir(parents=True, exist_ok=True)
    file_part, row_list = [], []
    for k, items in enumerate(part, 1):
        row = [r for tb in items for r in notice_row(tb, config)]
        name = f'du-lieu-{name_batch_clean}-Phan-{k}.csv'
        _write_csv(folder_out / name, row, EXPORT_COLUMN)
        file_part.append({'phan': k, 'tep': name, 'so_tb': len(items),
                         'so_thua': sum(len(t.get('thua') or []) for t in items)})
        for tb in items:
            user_submit = tb.get('nguoiNop') or {}
            owner_first = (tb.get('chu') or [{}])[0]
            row_list.append({
                'tb': _string(tb.get('tb')), 'phan': str(k), 'thon': _string(tb.get('thon')),
                'hoTen': _string(user_submit.get('hoTen')), 'soGiayTo': _string(user_submit.get('soGiayTo')),
                'ngaySinh': _string(owner_first.get('ngaySinh')), 'gioiTinh': _string(owner_first.get('gioiTinh')),
                'soThua': str(len(tb.get('thua') or [])),
                'soBienNhan': create_receipt_number(config, tb.get('thua') or []) or '',
                'tep_tbxn': _string(tb.get('tep_tbxn')), 'tep_ddk': _string(tb.get('tep_ddk')),
                'ghiChu': _string(tb.get('ghiChu'))})
    name_list = f'danh-sach-{name_batch_clean}.csv'
    _write_csv(folder_out / name_list, row_list, LIST_COLUMN)
    name_no = f'khong-xuat-{name_batch_clean}.csv'
    _write_csv(folder_out / name_no, [{'tb': k['tb'], 'ly_do': k['ly_do']} for k in no],
             [('tb', 'TB'), ('ly_do', 'Lý do')])
    return {'dot': name_batch, 'so_tb': len(allowed), 'so_thua': sum(len(t.get('thua') or []) for t in allowed),
            'so_tb_khong_xuat': len(no), 'phan': file_part, 'danh_sach': name_list,
            'khong_xuat': name_no, 'tb_khong_xuat': no}
