"""
Bảng loại B (máy sinh hoặc người nộp rồi chuyển, kế hoạch §5): đẩy file xlsx/xls/ods lên kho thành Google Sheet rồi chuẩn hóa một lượt.

Kiểm thử độ trung thực 26/10/2026 (F-01, F-02, F-03, F-12) cho thấy Drive chuyển đổi giữ đủ tab ẩn, ô gộp, giá trị, định dạng chữ '@',
độ rộng, màu, dropdown, tính công thức chưa có giá trị và ghi đè giữ ID + quyền — nên chuẩn hóa chỉ còn:
- dropdown INDIRECT("'_DANH_MUC'!$A$2:$A$69") (Bước 1 sinh) thành quy tắc ONE_OF_RANGE mang nguyên công thức INDIRECT; API không cho
  biết giao diện Sheets có hiện danh sách không → đổi thành vùng trực tiếp ='_DANH_MUC'!$A$2:$A$69 (giữ strict, thông báo nhập);
- locale vi_VN + múi giờ Asia/Ho_Chi_Minh (bảng tạo theo locale tài khoản kho, múi giờ Etc/GMT).
Kéo về vẫn là xuất xlsx (Kho.tai_ve): sổ 30 000 dòng × 36 cột chỉ 2,2 MB, xa giới hạn xuất 10 MB (F-11).
Bộ chạy (chay_tren_kho) gọi chuan_hoa cho mọi file đẩy thành Sheet theo KeHoach.day_sheet / day_xem (dong_bo.day).
Tên trên Drive: kết quả Bước 1 là '<phường/xã> phân loại đất' (ten_hien_thi — người dùng chốt 30/10/2026), tên logic vẫn
PHAN_LOAI_DAT.xlsx (thuộc tính gn); bảng khác giữ tên mặc định (tên logic bỏ .xlsx).
"""

import json
import re
from pathlib import Path

import config
from kho import dinh_danh as dd

_INDIRECT = re.compile(r'^=\s*INDIRECT\(\s*"([^"]+)"\s*\)\s*$', re.IGNORECASE)
_TRUONG = 'properties(locale,timeZone),sheets(properties(sheetId,title),data(startRow,startColumn,rowData(values(dataValidation))))'


def doi_indirect(f):
    """'=INDIRECT("\\'_DANH_MUC\\'!$A$2:$A$69")' → "='_DANH_MUC'!$A$2:$A$69"; không phải INDIRECT một vùng cố định → None."""
    m = _INDIRECT.match(str(f or ''))
    return f'={m[1]}' if m and '!' in m[1] else None


def _quy_tac_moi(qt):
    dk = (qt or {}).get('condition') or {}
    if dk.get('type') != 'ONE_OF_RANGE' or len(dk.get('values') or []) != 1:
        return None
    moi = doi_indirect(dk['values'][0].get('userEnteredValue'))
    if moi is None:
        return None
    return {**qt, 'condition': {'type': 'ONE_OF_RANGE', 'values': [{'userEnteredValue': moi}]}}


def chuan_hoa(sr, sheet_id):
    """Một lượt đọc + tối đa một batchUpdate. → {'dropdown': số vùng đổi, 'locale': đã đặt lại locale/múi giờ}."""
    d = sr.sheets_lay(sheet_id, fields=_TRUONG, include_grid=True)
    rq = []
    for s in d.get('sheets') or []:
        sid = s['properties']['sheetId']
        for khoi in s.get('data') or []:
            r0, c0 = khoi.get('startRow', 0), khoi.get('startColumn', 0)
            theo_cot = {}                                  # cột → [(dòng, quy tắc mới)]
            for i, row in enumerate(khoi.get('rowData') or []):
                for j, o in enumerate(row.get('values') or []):
                    moi = _quy_tac_moi(o.get('dataValidation'))
                    if moi:
                        theo_cot.setdefault(c0 + j, []).append((r0 + i, moi))
            for c, ds in sorted(theo_cot.items()):
                i = 0
                while i < len(ds):                         # gộp các dòng liền nhau cùng quy tắc thành một vùng
                    j = i
                    while j + 1 < len(ds) and ds[j + 1][0] == ds[j][0] + 1 and ds[j + 1][1] == ds[i][1]:
                        j += 1
                    rq.append({'setDataValidation': {'range': {'sheetId': sid, 'startRowIndex': ds[i][0], 'endRowIndex': ds[j][0] + 1,
                                                               'startColumnIndex': c, 'endColumnIndex': c + 1}, 'rule': ds[i][1]}})
                    i = j + 1
    so_dropdown = len(rq)
    p = d.get('properties') or {}
    doi_locale = p.get('locale') != 'vi_VN' or p.get('timeZone') not in ('Asia/Ho_Chi_Minh', 'Asia/Saigon')
    if doi_locale:
        rq.append({'updateSpreadsheetProperties': {'properties': {'locale': 'vi_VN', 'timeZone': 'Asia/Ho_Chi_Minh'},
                                                   'fields': 'locale,timeZone'}})
    if rq:
        sr.sheets_cap_nhat(sheet_id, rq)
    return {'dropdown': so_dropdown, 'locale': doi_locale}


def ten_hien_thi(p, tep):
    """Tên trên Drive của bảng loại B khi khác tên mặc định (Kho.tai_len ten_hien_thi), hoặc None: kết quả Bước 1
    (<địa bàn>/dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx) → '<phường/xã> phân loại đất' (config.ten_phan_loai), TDP của phiên đọc ở
    phan_loai.json Bước 1 ghi cạnh file tep (vùng tạm của bộ chạy, data/ khi chuyển lên kho); không đọc được thì bỏ nguồn TDP."""
    p = dd.chuan_duong_dan(p)
    if dd.ten(p) != config.PHAN_LOAI_FILE or dd.ten(dd.cha(p)) != 'phan_loai':
        return None
    try:
        tdp = config.nfc(json.loads((Path(tep).parent / 'phan_loai.json').read_text(encoding='utf-8')).get('tdp'))
    except (OSError, TypeError, ValueError, AttributeError):
        tdp = ''
    return config.ten_phan_loai('/'.join(p.split('/')[:2]), [tdp] if tdp else ())


def day_bang(kho, nguon, p, sr=None, neu_phien_ban=None):
    """Đẩy file bảng (xlsx/xls/ods/csv) lên đường dẫn logic p thành Google Sheet (đã có thì ghi đè nội dung, giữ ID và quyền; tên
    trên Drive theo ten_hien_thi) rồi chuẩn hóa. → (TepKho, kết quả chuan_hoa)."""
    if sr is None:
        from kho.sheets_rest import SheetsRest
        sr = SheetsRest(kho.dr.phien)
    t = kho.tai_len(nguon, p, kieu=dd.SHEET, neu_phien_ban=neu_phien_ban, ten_hien_thi=ten_hien_thi(p, nguon))
    return t, chuan_hoa(sr, t.id)
