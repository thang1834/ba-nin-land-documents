"""Phủ quy chủ lên danh sách phân loại (PHAN_LOAI_DAT.xlsx của một phiên Bước 1) — bản cho Google Sheet "Danh sách phân loại" và nút Tải
về của trang Chạy bước Excel (trung_tam/phan_loai_sheet.py; 21/11/2026 — người dùng: "khi quy chủ trên bản đồ thì cũng ghi vào danh sách
phân loại").

Như scripts/quy_chu.ap_dung của chế độ máy: giá trị quy chủ mới nhất của từng thửa (Tên chủ / Ghi chú sửa trên bản đồ, Thông tin chủ do
trang Nhập đơn tự điền) ghi vào MỌI sheet có cột 'Mã tờ-thửa' và cột đó (sheet của thửa + TỔNG HỢP). Khác chế độ máy: không sửa file Bước
1 trong kho tệp (mỗi lần quy chủ sẽ là một bản file mới trên Drive) — chỉ dựng một BẢN PHỦ khi cần; ô có quy chủ chữ đỏ đậm; thêm tab
TAB_QUY_CHU liệt kê mọi thửa đã quy chủ (kể cả thửa ngoài danh sách phân loại — chỉ để nhận diện, không ghi vào các sheet).

Thửa ĐÃ CÓ HỒ SƠ (21/11/2026 — người dùng: "những thửa đã có hồ sơ được bôi vàng hết chưa đã ghi tên hồ sơ chưa"; chốt: vàng cả dòng,
tính cả hồ sơ GCN/GT lẫn đơn ĐKĐĐ): thửa sổ theo dõi ghi đã nộp hồ sơ GCN/GT hoặc đơn ĐKĐĐ (`ho_so` — trung_tam/phan_loai_sheet.ho_so)
tô vàng cả dòng ở mọi sheet có thửa, cột "Tên hồ sơ" ghi mã hồ sơ GCN/GT và / hoặc mã đơn (cách nhau "; "); thửa đã nộp mà sổ không có
mã thì chỉ tô, giữ ô cũ.

Bản Rust cùng đầu vào, cùng kết quả: rust/crates/phu_phan_loai (phan_loai_sheet._phu dùng khi máy chủ có, hỏng thì lùi về đây). Sửa quy tắc ở
đây thì sửa cả bản đó.

Chạy ở TIẾN TRÌNH RIÊNG (`python -m trung_tam.phan_loai_phu <vào.xlsx> <quy_chu.json> <ra.xlsx>`): openpyxl nạp + ghi lại file Cẩm Lý
(4,5 MB, ~50.000 dòng) mất ~20 giây trên máy bàn, giữ GIL suốt lúc đó — chạy trong tiến trình API thì mọi yêu cầu khác chậm theo. Chỉ cần
openpyxl, không nạp config / CSDL."""

import io
import json
import sys
import unicodedata

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

COT_MA = 'Mã tờ-thửa'
COT_SUA = ('Tên chủ', 'Ghi chú', 'Thông tin chủ')           # = scripts/quy_chu.COT_SUA = trung_tam/ban_do.COT_QUY_CHU
COT_HO_SO = 'Tên hồ sơ'
TO_VANG = PatternFill('solid', fgColor='FFF2CC')            # cả dòng thửa đã có hồ sơ
CHU_QUY_CHU = Font(color='C00000', bold=True)               # ô đã quy chủ
TAB_QUY_CHU = 'Quy chủ trên bản đồ'
COT_TAB = [COT_MA, *COT_SUA, 'Sửa lúc', 'Trong danh sách phân loại']
RONG_TAB = {COT_MA: 14, 'Tên chủ': 30, 'Ghi chú': 30, 'Thông tin chủ': 40, 'Sửa lúc': 20, 'Trong danh sách phân loại': 26}
CO, KHONG_THAY, NGOAI = 'Có', 'Không thấy trong file', 'Ngoài danh sách phân loại'


def _chu(v):
    return '' if v is None else unicodedata.normalize('NFC', str(v)).strip()


def _chu_thuan(o):
    """Ô mang chữ bắt đầu bằng '=' giữ là chữ, không thành công thức (giá trị quy chủ do người gõ)."""
    if isinstance(o.value, str) and o.value.startswith('='):
        o.data_type = 's'


def _dau_cot(ws):
    """(số dòng tiêu đề, {tên cột: chỉ số 1-based}) — tiêu đề là dòng có ô 'Mã tờ-thửa' trong 3 dòng đầu (file Bước 1: dòng 2)."""
    for i, hang in enumerate(ws.iter_rows(min_row=1, max_row=3, values_only=True), 1):
        ten = [_chu(v) for v in hang]
        if COT_MA in ten:
            return i, {t: j + 1 for j, t in enumerate(ten) if t}
    return None, {}


def phu(du_lieu, can, ngoai, ho_so=None):
    """du_lieu: bytes xlsx Bước 1; can: {mã: {cột của COT_SUA: giá trị, 'Thời điểm': …}} quy chủ của thửa trong danh sách; ngoai: như vậy
    cho thửa ngoài danh sách; ho_so: {mã: mã hồ sơ ('' = đã nộp mà sổ không ghi mã)} thửa đã có hồ sơ → (bytes xlsx đã phủ, {'o': số ô
    quy chủ, 'thua': số thửa quy chủ có trong file, 'thieu': số mã quy chủ không thấy, 'ho_so': số thửa có hồ sơ thấy trong file})."""
    can = {_chu(m): v for m, v in can.items()}
    ho_so = {_chu(m): _chu(v) for m, v in (ho_so or {}).items()}
    co_hs = set()
    wb = openpyxl.load_workbook(io.BytesIO(du_lieu))
    if TAB_QUY_CHU in wb.sheetnames:                             # bản đã phủ đưa vào lại: dựng tab mới
        del wb[TAB_QUY_CHU]
    co, so_o = set(), 0
    for ws in wb.worksheets:
        hang_dau, cot = _dau_cot(ws)
        if not hang_dau or COT_MA not in cot:
            continue
        so_cot = max(cot.values())
        for hang in ws.iter_rows(min_row=hang_dau + 1):
            if cot[COT_MA] > len(hang):
                continue
            ma = _chu(hang[cot[COT_MA] - 1].value)
            if ma in ho_so:
                co_hs.add(ma)
                for o in hang[:so_cot]:
                    o.fill = TO_VANG
                if ho_so[ma] and COT_HO_SO in cot and cot[COT_HO_SO] <= len(hang):
                    o = hang[cot[COT_HO_SO] - 1]
                    o.value = ho_so[ma]
                    _chu_thuan(o)
            if ma not in can:
                continue
            co.add(ma)
            for c in COT_SUA:
                if c not in can[ma] or c not in cot or cot[c] > len(hang):
                    continue
                o, moi = hang[cot[c] - 1], _chu(can[ma][c])
                if _chu(o.value) != moi:
                    o.value = moi or None
                    _chu_thuan(o)
                o.font = CHU_QUY_CHU
                so_o += 1
    ws = wb.create_sheet(TAB_QUY_CHU)
    ws.append(COT_TAB)
    for o in ws[1]:
        o.font = Font(bold=True)
    for ma, d, trong in sorted([(m, d, CO if m in co else KHONG_THAY) for m, d in can.items()]
                               + [(_chu(m), d, NGOAI) for m, d in ngoai.items()]):
        ws.append([ma, *(_chu(d.get(c)) or None for c in COT_SUA), _chu(d.get('Thời điểm')) or None, trong])
        for o in ws[ws.max_row]:
            _chu_thuan(o)
    for j, c in enumerate(COT_TAB, 1):
        ws.column_dimensions[get_column_letter(j)].width = RONG_TAB[c]
    ws.freeze_panes = 'A2'
    ra = io.BytesIO()
    wb.save(ra)
    wb.close()
    return ra.getvalue(), {'o': so_o, 'thua': len(co), 'thieu': len(set(can) - co), 'ho_so': len(co_hs)}


def main(argv=None):
    vao, f_qc, ra = (argv or sys.argv[1:])[:3]
    with open(f_qc, encoding='utf-8') as f:
        qc = json.load(f)
    with open(vao, 'rb') as f:
        b, kq = phu(f.read(), qc.get('can') or {}, qc.get('ngoai') or {}, qc.get('ho_so') or {})
    with open(ra, 'wb') as f:
        f.write(b)
    print(json.dumps(kq))


if __name__ == '__main__':
    main()
