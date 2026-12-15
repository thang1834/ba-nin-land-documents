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
  (`CauHinhVbdlis`, Giai đoạn 1). Khi gộp vào repo, tuyến API / CLI phải kiểm khuôn bằng `CauHinhVbdlis`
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
COT_XUAT = [
    ('tb', 'TB'), ('dong', 'Dòng'), ('hoTen', 'Họ tên'), ('ngaySinh', 'Ngày sinh'),
    ('namSinh', 'Năm sinh'), ('gioiTinh', 'Giới tính'), ('loaiGiayTo', 'Loại giấy tờ'),
    ('soGiayTo', 'Số giấy tờ'), ('soTo', 'Số tờ'), ('soThua', 'Số thửa'),
    ('dienTich', 'Diện tích'), ('mdsd', 'MĐSD'), ('nguonGoc', 'Nguồn gốc'),
    ('thoiHan', 'Thời hạn'), ('diaChi', 'Địa chỉ'), ('soBienNhan', 'Số biên nhận'),
    ('diaChiTaiSan', 'Địa chỉ tài sản'), ('giayTo', 'Giấy tờ'), ('ghiChu', 'Ghi chú'),
]

# danh-sach-<đợt>.csv: đúng 12 cột như skill §6 (để đối chiếu + chia thư mục TB).
COT_DANH_SACH = [
    ('tb', 'TB'), ('phan', 'Phần'), ('thon', 'Thôn'), ('hoTen', 'Họ tên'),
    ('soGiayTo', 'CCCD'), ('ngaySinh', 'Ngày sinh'), ('gioiTinh', 'Giới tính'),
    ('soThua', 'Số thửa'), ('soBienNhan', 'Số biên nhận'), ('tep_tbxn', 'File TBXN'),
    ('tep_ddk', 'File đơn'), ('ghiChu', 'Ghi chú'),
]

CHE_DO_NOI = 'noi_moi_thua'
_GIOI_TINH_TU_CCCD = {'0': 'Nam', '1': 'Nữ', '2': 'Nam', '3': 'Nữ'}   # chữ số thứ 4 của CCCD 12 số
_MAU_SO_BIEN_NHAN = re.compile(r'\{to\}.*\{thua\}|\{thua\}.*\{to\}')


def _chuoi(gia_tri):
    return '' if gia_tri is None else str(gia_tri).strip()


def _la_so_dien_tich(gia_tri):
    """Diện tích hợp lệ: số > 0, dấu chấm thập phân ('56.5'). Dấu phẩy là sai — sửa ở nguồn, không tự đoán."""
    try:
        return float(_chuoi(gia_tri)) > 0
    except (TypeError, ValueError):
        return False


def tao_so_bien_nhan(cau_hinh, thua):
    """Sinh số biên nhận từ mẫu cấu hình. `thua` là danh sách thửa (đã kiểm, ít nhất 1 thửa).

    `thua_dau`: `KH2959.07519.<tờ>.<thửa>` của thửa đầu (khớp panel.js dòng 2220–2225).
    `noi_moi_thua`: nối mọi thửa bằng `-`, vd `KH2959.07777.20.15-20.16` — CHƯA XÁC MINH: trong repo
    không có code hay ví dụ nào cho dạng nối (chỉ có ghi chú "nối mọi thửa"); kiểm lại trên VBDLIS thật
    trước lần chạy Việt Yên đầu tiên, rồi sửa hàm này + test.
    Trả về None khi cấu hình thiếu mẫu hoặc mẫu thiếu chỗ `{to}` / `{thua}`.
    """
    sbn = (cau_hinh or {}).get('so_bien_nhan') or {}
    mau = _chuoi(sbn.get('mau'))
    if not thua or not mau or not _MAU_SO_BIEN_NHAN.search(mau):
        return None
    ma_dvhc = _chuoi((cau_hinh or {}).get('ma_dvhc'))

    def mot(thua_mot):
        return mau.replace('{ma_dvhc}', ma_dvhc).replace('{to}', _chuoi(thua_mot.get('soTo'))).replace(
            '{thua}', _chuoi(thua_mot.get('soThua')))

    if sbn.get('che_do') == CHE_DO_NOI and len(thua) > 1:
        dau = mot(thua[0])
        return dau + ''.join('-' + _chuoi(t.get('soTo')) + '.' + _chuoi(t.get('soThua')) for t in thua[1:])
    return mot(thua[0])


def doi_mdsd_dat_o(mdsd, cau_hinh):
    """MĐSD đất ở theo cấu hình: `doi_odt` đổi ONT / ONT+CLN → ODT; `giu_ont` (mặc định) giữ nguyên."""
    mdsd = _chuoi(mdsd)
    if (cau_hinh or {}).get('mdsd_dat_o') == 'doi_odt' and mdsd in ('ONT', 'ONT+CLN'):
        return 'ODT'
    return mdsd


def _kiem_tra_cccd(chu, ly_do):
    """CCCD/CMND phải là 9 hoặc 12 chữ số. Với CCCD 12 số, năm sinh + giới tính (khi đã có) phải khớp mã
    trong số — không khớp là dấu hiệu thẻ kẹp của người khác (skill §4) nên loại TB."""
    so = _chuoi(chu.get('soGiayTo'))
    if not so.isdigit() or len(so) not in (9, 12):
        ly_do.append('số giấy tờ không phải 9 hoặc 12 chữ số')
        return
    if len(so) == 12:
        nam = _chuoi(chu.get('namSinh'))
        if nam and nam != ('19' if so[3] in '01' else '20') + so[4:6]:
            ly_do.append('năm sinh không khớp số CCCD')
        gioi = _chuoi(chu.get('gioiTinh'))
        if gioi and gioi != _GIOI_TINH_TU_CCCD.get(so[3]):
            ly_do.append('giới tính không khớp số CCCD')


def kiem_tra_tb(tb, cau_hinh, tb_da_thay, cccd_thua_da_thay):
    """Trả về danh sách lý do loại TB (rỗng = xuất được). Không sửa `tb`."""
    ly_do = []
    so_tb = _chuoi(tb.get('tb'))
    if not so_tb:
        return ['thiếu số TB']
    thua = tb.get('thua') or []
    if not thua:
        ly_do.append('không có thửa nào')
    for i, t in enumerate(thua, 1):
        if not _chuoi(t.get('soTo')):
            ly_do.append(f'thửa {i} thiếu số tờ')
        if not _chuoi(t.get('soThua')):
            ly_do.append(f'thửa {i} thiếu số thửa')
        if not _la_so_dien_tich(t.get('dienTich')):
            ly_do.append(f'thửa {i} thiếu diện tích hoặc diện tích không phải số > 0')
        if not _chuoi(t.get('mdsd')):
            ly_do.append(f'thửa {i} thiếu MĐSD')
    nguoi_nop = tb.get('nguoiNop') or {}
    if not _chuoi(nguoi_nop.get('hoTen')):
        ly_do.append('người nộp thiếu họ tên')
    if not _chuoi(nguoi_nop.get('soGiayTo')):
        ly_do.append('người nộp thiếu số giấy tờ')
    for chu in tb.get('chu') or []:
        _kiem_tra_cccd(chu, ly_do)
    _kiem_tra_cccd(nguoi_nop, ly_do)
    if so_tb in tb_da_thay:
        ly_do.append('trùng số TB trong đợt')
    khoa = (_chuoi(nguoi_nop.get('soGiayTo')),
            tuple(sorted((_chuoi(t.get('soTo')), _chuoi(t.get('soThua'))) for t in thua)))
    if khoa[0] and khoa in cccd_thua_da_thay:
        ly_do.append('trùng CCCD + bộ thửa với đợt trước')
    if tao_so_bien_nhan(cau_hinh, thua) is None:
        ly_do.append('cấu hình chưa có mẫu số biên nhận')
    return ly_do


def _co_can_xem(tb, cau_hinh, so_bien_nhan):
    """Các cờ "Cần xem" ghi vào Ghi chú của TB xuất được (không loại TB)."""
    co = []
    for chu in tb.get('chu') or []:
        if not _chuoi(chu.get('ngaySinh')):
            co.append('chưa có ngày sinh')
            break
    if (cau_hinh or {}).get('so_bien_nhan', {}).get('che_do') == CHE_DO_NOI and len(tb.get('thua') or []) > 1:
        co.append('số biên nhận nối nhiều thửa — dạng nối chưa xác minh trên VBDLIS thật')
    if any(_chuoi(t.get('mdsd')) == 'ONT+CLN' for t in tb.get('thua') or []):
        co.append('thửa ONT+CLN')
    for t in tb.get('thua') or []:
        if _chuoi(t.get('nguonGoc')) or _chuoi(t.get('thoiHan')):
            co.append('nguồn gốc / thời hạn ghi khác chuẩn')
            break
    return co


def hang_cua_tb(tb, cau_hinh):
    """Các hàng CSV của một TB đã qua kiểm: 1 dòng Người nộp + các dòng Chủ + các dòng Thửa, đúng như
    `json2xlsx.rows_of`. Mọi giá trị đều là chuỗi (CSV không có kiểu — số 0 đầu CCCD và `56.5` giữ nguyên)."""
    thua = tb.get('thua') or []
    so_bien_nhan = tao_so_bien_nhan(cau_hinh, thua) or ''
    co = _co_can_xem(tb, cau_hinh, so_bien_nhan)
    ghi_chu = _chuoi(tb.get('ghiChu'))
    if co:
        ghi_chu = (ghi_chu + '; ' if ghi_chu else '') + 'Cần xem: ' + '; '.join(co)
    chung = {'tb': _chuoi(tb.get('tb')), 'soBienNhan': so_bien_nhan,
             'diaChiTaiSan': _chuoi(tb.get('diaChiTaiSan')),
             'giayTo': '; '.join(tb.get('giayTo') or []), 'ghiChu': ghi_chu}
    nguoi_nop = tb.get('nguoiNop') or {}
    hang = [{**chung, 'dong': 'Người nộp', 'hoTen': _chuoi(nguoi_nop.get('hoTen')),
             'soGiayTo': _chuoi(nguoi_nop.get('soGiayTo')), 'diaChi': _chuoi(nguoi_nop.get('diaChi'))}]
    for i, p in enumerate(tb.get('chu') or [], 1):
        hang.append({'dong': f'Chủ {i}', **{k: _chuoi(p.get(k)) for k in
                                            ('hoTen', 'ngaySinh', 'namSinh', 'gioiTinh', 'loaiGiayTo',
                                             'soGiayTo', 'diaChi')}})
    for i, t in enumerate(thua, 1):
        hang.append({'dong': f'Thửa {i}', **{k: _chuoi(t.get(k)) for k in
                                             ('soTo', 'soThua', 'dienTich', 'nguonGoc', 'thoiHan', 'diaChi')},
                     'mdsd': doi_mdsd_dat_o(t.get('mdsd'), cau_hinh)})
    return [{k: r.get(k, '') for k, _ in COT_XUAT} for r in hang]


def chia_phan(ds_tb, so_phan):
    """Chia danh sách TB (đã qua kiểm, giữ đúng thứ tự) thành `so_phan` phần liên tiếp, cân theo số thửa
    (khớp skill §6: không tách riêng đất ở). Mỗi phần ít nhất 1 TB — `so_phan` lớn hơn số TB thì lỗi."""
    if so_phan < 1:
        raise ValueError('số phần phải ≥ 1')
    if so_phan > len(ds_tb):
        raise ValueError(f'số phần ({so_phan}) lớn hơn số TB xuất được ({len(ds_tb)})')
    tong = sum(len(t.get('thua') or []) for t in ds_tb)
    tich_luy = []
    chay = 0
    for t in ds_tb:
        chay += len(t.get('thua') or [])
        tich_luy.append(chay)
    cat = [0]
    for k in range(1, so_phan):
        muc = k * tong / so_phan
        # điểm cắt gần mốc nhất, vẫn giữ mỗi phần ≥ 1 TB và các điểm cắt tăng dần
        i = min(range(cat[-1], len(ds_tb) - (so_phan - k)), key=lambda j: abs(tich_luy[j] - muc))
        cat.append(i + 1)
    cat.append(len(ds_tb))
    return [ds_tb[cat[i]:cat[i + 1]] for i in range(so_phan)]


_SO_AM = re.compile(r'-\d+(?:[.,]\d+)?\Z')


def trung_hoa_o_csv(o):
    """Ô chữ bắt đầu (sau khoảng trắng / tab / xuống dòng đầu) bằng `= + - @` → thêm tiền tố `'` để Excel đọc là
    chữ, không chạy công thức / DDE khi người nhận mở file (CSV formula injection, #1030). Số âm hợp lệ
    (`-5`, `-1,5`) giữ nguyên; ô không phải chữ giữ nguyên."""
    if not isinstance(o, str):
        return o
    cat = o.lstrip(' \t\r\n')
    if cat[:1] in ('=', '+', '-', '@') and not _SO_AM.match(cat):
        return "'" + o
    return o


def viet_csv(hang, cot):
    """Một file CSV hoàn chỉnh dạng text: utf-8-sig (Excel Windows mở đúng tiếng Việt), CRLF, mọi ô là chuỗi;
    ô nguy hiểm công thức qua trung_hoa_o_csv (#1030)."""
    buf = io.StringIO(newline='')
    viet = csv.writer(buf, lineterminator='\r\n')
    viet.writerow([trung_hoa_o_csv(nhan) for _, nhan in cot])
    for r in hang:
        viet.writerow([trung_hoa_o_csv(r.get(k, '')) for k, _ in cot])
    return '\ufeff' + buf.getvalue()


def _ghi_csv(duong, hang, cot):
    """Ghi CSV dạng text ra tệp: mở với newline='' để không nhân đôi \r\n trên Windows (Path.write_text dùng newline=None
    nên '\r\n' trong text thành '\r\r\n' khi ghi, đọc lại thành dòng trống)."""
    with open(duong, 'w', encoding='utf-8', newline='') as f:
        f.write(viet_csv(hang, cot))


def clean_batch_name(ten_dot):
    """Làm sạch tên đợt để ghép vào tên file CSV (docs/quy-uoc-ten-file.md, issue #1041).

    Tên đợt do người dùng đặt tự do (có dấu, khoảng trắng, ký tự cấm của Windows, thậm chí
    `../`) không được đi thẳng vào đường dẫn file: bỏ dấu, mọi ký tự ngoài `[A-Za-z0-9._-]`
    thành `-`, gộp `-` liên tiếp, cắt đầu/cuối `-` và `.`, giới hạn 60 ký tự. Tên rỗng sau
    làm sạch thành `dot`. Tên hiển thị đầy đủ vẫn giữ ở báo cáo trả về (`dot`), chỉ tên file
    dùng bản đã làm sạch. Tên đã sạch (vd `Cam-Ly-01-12`) giữ nguyên.
    """
    khong_dau = unicodedata.normalize('NFKD', str(ten_dot or '').replace('đ', 'd').replace('Đ', 'D'))
    ascii_ = ''.join(c for c in khong_dau if not unicodedata.combining(c))
    sach = re.sub(r'[^A-Za-z0-9._-]+', '-', ascii_)
    sach = re.sub(r'-{2,}', '-', sach).strip('-.')[:60].strip('-.')
    return sach or 'dot'


def xuat_dot(ds_tb, cau_hinh, ten_dot, so_phan, thu_muc_ra, da_xuat=None):
    """Xuất cả đợt: `du-lieu-<đợt>-Phan-k.csv` cho từng phần + `danh-sach-<đợt>.csv` + `khong-xuat-<đợt>.csv`.

    `<đợt>` trong tên file là `clean_batch_name(ten_dot)`; báo cáo trả về vẫn giữ `ten_dot` gốc.

    `da_xuat`: `{'tb': [...], 'cccd_thua': [[cccd, [[to, thua], ...]], ...]}` — số TB và CCCD + bộ thửa của
    các đợt trước cùng địa bàn, để chống trùng (skill §2). Trả về báo cáo dict (số TB / thửa từng phần,
    danh sách TB không xuất + lý do, đường dẫn file) — CLI in báo cáo này ra.
    """
    da_xuat = da_xuat or {}
    tb_da_thay = set(da_xuat.get('tb') or [])
    cccd_thua_da_thay = {(cccd, tuple(tuple(x) for x in bo)) for cccd, bo in (da_xuat.get('cccd_thua') or [])}
    duoc, khong = [], []
    for tb in ds_tb:
        ly_do = kiem_tra_tb(tb, cau_hinh, tb_da_thay, cccd_thua_da_thay)
        if ly_do:
            khong.append({'tb': _chuoi(tb.get('tb')) or '(không số)', 'ly_do': '; '.join(ly_do)})
            continue
        duoc.append(tb)
        tb_da_thay.add(_chuoi(tb.get('tb')))
        nguoi_nop = tb.get('nguoiNop') or {}
        cccd_thua_da_thay.add((_chuoi(nguoi_nop.get('soGiayTo')), tuple(sorted(
            (_chuoi(t.get('soTo')), _chuoi(t.get('soThua'))) for t in tb.get('thua') or []))))
    if not duoc:
        raise ValueError('không có TB nào xuất được: ' + '; '.join(k['tb'] + ': ' + k['ly_do'] for k in khong))
    phan = chia_phan(duoc, so_phan)
    ten_dot_sach = clean_batch_name(ten_dot)
    thu_muc_ra = Path(thu_muc_ra)
    thu_muc_ra.mkdir(parents=True, exist_ok=True)
    tep_phan, hang_danh_sach = [], []
    for k, ds in enumerate(phan, 1):
        hang = [r for tb in ds for r in hang_cua_tb(tb, cau_hinh)]
        ten = f'du-lieu-{ten_dot_sach}-Phan-{k}.csv'
        _ghi_csv(thu_muc_ra / ten, hang, COT_XUAT)
        tep_phan.append({'phan': k, 'tep': ten, 'so_tb': len(ds),
                         'so_thua': sum(len(t.get('thua') or []) for t in ds)})
        for tb in ds:
            nguoi_nop = tb.get('nguoiNop') or {}
            chu_dau = (tb.get('chu') or [{}])[0]
            hang_danh_sach.append({
                'tb': _chuoi(tb.get('tb')), 'phan': str(k), 'thon': _chuoi(tb.get('thon')),
                'hoTen': _chuoi(nguoi_nop.get('hoTen')), 'soGiayTo': _chuoi(nguoi_nop.get('soGiayTo')),
                'ngaySinh': _chuoi(chu_dau.get('ngaySinh')), 'gioiTinh': _chuoi(chu_dau.get('gioiTinh')),
                'soThua': str(len(tb.get('thua') or [])),
                'soBienNhan': tao_so_bien_nhan(cau_hinh, tb.get('thua') or []) or '',
                'tep_tbxn': _chuoi(tb.get('tep_tbxn')), 'tep_ddk': _chuoi(tb.get('tep_ddk')),
                'ghiChu': _chuoi(tb.get('ghiChu'))})
    ten_ds = f'danh-sach-{ten_dot_sach}.csv'
    _ghi_csv(thu_muc_ra / ten_ds, hang_danh_sach, COT_DANH_SACH)
    ten_khong = f'khong-xuat-{ten_dot_sach}.csv'
    _ghi_csv(thu_muc_ra / ten_khong, [{'tb': k['tb'], 'ly_do': k['ly_do']} for k in khong],
             [('tb', 'TB'), ('ly_do', 'Lý do')])
    return {'dot': ten_dot, 'so_tb': len(duoc), 'so_thua': sum(len(t.get('thua') or []) for t in duoc),
            'so_tb_khong_xuat': len(khong), 'phan': tep_phan, 'danh_sach': ten_ds,
            'khong_xuat': ten_khong, 'tb_khong_xuat': khong}
