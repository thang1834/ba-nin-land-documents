"""
Bước 2: Bảng theo dõi xác minh chủ sử dụng và tình trạng GCN theo từng thửa.

Đọc kết quả Bước 1 (bốn sheet đất ở / nông nghiệp có / thiếu chủ, header dòng 2) và tạo hoặc
cập nhật một bảng theo dõi duy nhất: data/<địa bàn>/theo_doi/THEO_DOI_GCN.xlsx.

Nguyên tắc:
- Mỗi thửa một dòng; không áp trạng thái GCN của chủ cho mọi thửa.
- Xác minh chủ và tình trạng cấp GCN theo dõi độc lập; tình trạng giấy theo dõi riêng.
- Chạy lại giữ nguyên dữ liệu nhập tay, chỉ bổ sung thửa mới theo khóa; khác biệt nguồn
  được ghi vào sheet "Xung đột nguồn", không tự ghi đè.

Cách chạy:
  python scripts/2_gcn_tracker.py --input data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx
"""

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

SOURCE_SHEETS = {
    'Đất ở - Có chủ': 'Đất ở',
    'Đất ở - Chưa có chủ': 'Đất ở',
    'NN - Có chủ': 'Đất nông nghiệp',
    'NN - Chưa có chủ': 'Đất nông nghiệp',
}
TRACKER_SHEET = 'THEO DÕI'
CONFLICT_SHEET = 'Xung đột nguồn'

# Cột lấy từ nguồn Bước 1 (không nhập tay)
SOURCE_COLUMNS = ['Mã tờ-thửa', 'TDP', 'Loại đất', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Mã loại đất', 'Tên loại đất',
                  'Diện tích', 'Tên chủ', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết', 'Sheet nguồn']
# Cột nhập tay (giữ nguyên khi chạy lại)
MANUAL_COLUMNS = [
    'Đồng sử dụng', 'Chủ sử dụng xác minh', 'Số CCCD', 'Ngày sinh', 'Địa chỉ thường trú', 'Số điện thoại',
    'Xác minh chủ', 'Tình trạng cấp GCN', 'Tình trạng giấy', 'Số phát hành GCN', 'Nguồn/căn cứ', 'Ngày xác minh',
    'Thời điểm bắt đầu sử dụng', 'Nguồn gốc sử dụng', 'Thời hạn đề nghị',
    'Đã thu CCCD', 'Đã thu GCN', 'Lý do chưa thu', 'Tên file CCCD', 'Tên file GCN', 'Mã hồ sơ', 'Ghi chú',
]
CHECK_COLUMN = 'Kiểm tra'
ALL_COLUMNS = ['STT'] + SOURCE_COLUMNS + MANUAL_COLUMNS + [CHECK_COLUMN]
COMPARE_SOURCE = ['Loại đất', 'Mã loại đất', 'Diện tích', 'Tên chủ', 'Thông tin chủ']

DROPDOWNS = {
    'Đồng sử dụng': ['Không', 'Có', 'Chưa rõ'],
    'Xác minh chủ': ['Chưa xác minh', 'Đã xác minh'],
    'Tình trạng cấp GCN': ['Chưa xác minh', 'Đã cấp', 'Chưa cấp'],
    'Tình trạng giấy': ['Chưa rõ', 'Còn giữ', 'Báo mất', 'Hư hỏng'],
    'Đã thu CCCD': ['Chưa', 'Đã thu CCCD'],
    'Đã thu GCN': ['Chưa', 'Đã thu GCN', 'Không áp dụng'],
}
DEFAULTS = {'Đồng sử dụng': 'Chưa rõ', 'Xác minh chủ': 'Chưa xác minh', 'Tình trạng cấp GCN': 'Chưa xác minh',
            'Tình trạng giấy': 'Chưa rõ', 'Đã thu CCCD': 'Chưa', 'Đã thu GCN': 'Chưa'}


def read_source(path):
    frames = []
    for sheet, loai in SOURCE_SHEETS.items():
        try:
            df = pd.read_excel(path, sheet_name=sheet, header=1)
        except ValueError:
            print(f'   ⚠ Không có sheet "{sheet}" trong nguồn')
            continue
        df = df.dropna(how='all')
        df['Loại đất'] = loai
        df['Sheet nguồn'] = sheet
        frames.append(df)
    if not frames:
        raise SystemExit('✗ Nguồn không có sheet dữ liệu nào trong bốn sheet đất ở / NN')
    src = pd.concat(frames, ignore_index=True)
    if 'TDP' not in src.columns:                 # kết quả Bước 1 trước khi có cột TDP
        src['TDP'] = ''
    missing = [c for c in SOURCE_COLUMNS if c not in src.columns]
    if missing:
        raise SystemExit(f'✗ Nguồn thiếu cột {missing}')
    src = src[SOURCE_COLUMNS].copy()
    src['Mã tờ-thửa'] = src['Mã tờ-thửa'].astype(str).str.strip()
    src = src[src['Mã tờ-thửa'].ne('') & src['Mã tờ-thửa'].ne('nan')]
    dup = src[src.duplicated('Mã tờ-thửa', keep=False)]
    if not dup.empty:
        print(f'   ⚠ Nguồn có {dup["Mã tờ-thửa"].nunique()} khóa lặp giữa các sheet, giữ dòng đầu')
        src = src.drop_duplicates('Mã tờ-thửa', keep='first')
    return src


def read_existing(path):
    if not path.exists():
        return None
    df = pd.read_excel(path, sheet_name=TRACKER_SHEET, header=0, dtype=str)
    df = df.dropna(how='all')
    if 'Mã tờ-thửa' not in df.columns:
        raise SystemExit(f'✗ {path} không có cột "Mã tờ-thửa"; không thể ghép dữ liệu nhập tay')
    for c in ALL_COLUMNS:
        if c not in df.columns:
            df[c] = None
    return df


def text(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ''
    s = str(v).strip()
    return s[:-2] if s.endswith('.0') and s[:-2].isdigit() else s


def merge(src, existing):
    """Giữ dòng cũ (kể cả nhập tay), thêm thửa mới, ghi xung đột nguồn. Sổ dùng chung cả xã nhưng mỗi lần chạy chỉ một đợt
    (một TDP): dòng của TDP khác không bị coi là "không còn trong nguồn"; dòng cũ chưa có TDP được điền từ nguồn."""
    conflicts = []
    if existing is None:
        out = src.copy()
        for c in MANUAL_COLUMNS:
            out[c] = DEFAULTS.get(c, '')
        return out, conflicts, len(out), 0
    old_keys = set(existing['Mã tờ-thửa'])
    new_rows = src[~src['Mã tờ-thửa'].isin(old_keys)].copy()
    for c in MANUAL_COLUMNS:
        new_rows[c] = DEFAULTS.get(c, '')
    src_idx = src.set_index('Mã tờ-thửa')
    tdp_nguon = {text(t) for t in src['TDP']} - {''} if 'TDP' in src.columns else set()
    bo_qua_tdp = 0
    for i, row in existing.iterrows():
        k = row['Mã tờ-thửa']
        if k not in src_idx.index:
            if tdp_nguon and text(row.get('TDP')) and text(row.get('TDP')) not in tdp_nguon:
                bo_qua_tdp += 1              # thửa thuộc TDP khác đợt này → không xét
                continue
            conflicts.append({'Mã tờ-thửa': k, 'Cột': '(dòng)', 'Giá trị đang theo dõi': '', 'Giá trị nguồn mới': '',
                              'Ghi chú': 'Không còn trong nguồn Bước 1 (đã thu hồi/UBND/đã xử lý?) — giữ dòng, tự kiểm tra'})
            continue
        if not text(row.get('TDP')) and text(src_idx.loc[k].get('TDP')):
            existing.at[i, 'TDP'] = text(src_idx.loc[k].get('TDP'))     # sổ cũ chưa có TDP → điền
        for c in COMPARE_SOURCE:
            a, b = text(row.get(c)), text(src_idx.loc[k, c])
            if a != b:
                conflicts.append({'Mã tờ-thửa': k, 'Cột': c, 'Giá trị đang theo dõi': a, 'Giá trị nguồn mới': b,
                                  'Ghi chú': 'Nguồn thay đổi; không tự ghi đè'})
    out = pd.concat([existing[ALL_COLUMNS], new_rows[[c for c in ALL_COLUMNS if c in new_rows.columns]]],
                    ignore_index=True)
    if bo_qua_tdp:
        print(f'   - {bo_qua_tdp} dòng thuộc TDP khác (không có trong nguồn phiên này) giữ nguyên, không ghi xung đột')
    return out, conflicts, len(new_rows), len(existing)


def write_tracker(df, conflicts, path):
    df = df.copy()
    df['STT'] = range(1, len(df) + 1)
    df = df.reindex(columns=ALL_COLUMNS)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = TRACKER_SHEET
    ws.append(ALL_COLUMNS)
    col = {name: i + 1 for i, name in enumerate(ALL_COLUMNS)}
    for _, row in df.iterrows():
        values = []
        for c in ALL_COLUMNS:
            v = row[c]
            if c == CHECK_COLUMN:
                v = None
            elif isinstance(v, float) and pd.isna(v):
                v = None
            values.append(v)
        ws.append(values)
    # Công thức kiểm tra quy tắc nghiệp vụ, không ghi đè nhập tay
    L = {name: get_column_letter(i) for name, i in col.items()}
    for r in range(2, ws.max_row + 1):
        ws[f'{L[CHECK_COLUMN]}{r}'] = (
            f'=IF(AND({L["Tình trạng cấp GCN"]}{r}="Chưa cấp",{L["Đã thu GCN"]}{r}<>"Không áp dụng"),'
            f'"Chưa cấp GCN → Đã thu GCN phải là Không áp dụng",'
            f'IF(AND({L["Tình trạng giấy"]}{r}="Báo mất",{L["Lý do chưa thu"]}{r}=""),'
            f'"Báo mất: ghi lý do chưa thu, không đánh Không áp dụng",'
            f'IF(AND({L["Xác minh chủ"]}{r}="Đã xác minh",{L["Chủ sử dụng xác minh"]}{r}=""),'
            f'"Đã xác minh nhưng trống chủ sử dụng","")))'
        )
        ws[f'{L["Số CCCD"]}{r}'].number_format = '@'
        ws[f'{L["Mã hồ sơ"]}{r}'].number_format = '@'
    # Dropdown
    for name, values in DROPDOWNS.items():
        dv = DataValidation(type='list', formula1='"' + ','.join(values) + '"', allow_blank=True)
        dv.error = 'Chọn giá trị trong danh sách'
        dv.showErrorMessage = True
        ws.add_data_validation(dv)
        dv.add(f'{L[name]}2:{L[name]}{max(2, ws.max_row)}')
    # Định dạng
    thin = Side(style='thin')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    src_fill = PatternFill('solid', fgColor='D6E4F0')
    man_fill = PatternFill('solid', fgColor='FFF2CC')
    for c in range(1, ws.max_column + 1):
        cell = ws.cell(1, c)
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border
        cell.fill = man_fill if ALL_COLUMNS[c - 1] in MANUAL_COLUMNS else src_fill
        ws.column_dimensions[get_column_letter(c)].width = 16
    ws.column_dimensions[L['Địa chỉ thửa đất chi tiết']].width = 36
    ws.column_dimensions[L['Thông tin chủ']].width = 24
    ws.column_dimensions[L[CHECK_COLUMN]].width = 44
    ws.row_dimensions[1].height = 42
    ws.freeze_panes = 'C2'
    ws.auto_filter.ref = ws.dimensions

    ws2 = wb.create_sheet(CONFLICT_SHEET)
    ws2.append(['Mã tờ-thửa', 'Cột', 'Giá trị đang theo dõi', 'Giá trị nguồn mới', 'Ghi chú'])
    for cf in conflicts:
        ws2.append([cf[k] for k in ['Mã tờ-thửa', 'Cột', 'Giá trị đang theo dõi', 'Giá trị nguồn mới', 'Ghi chú']])
    for c in range(1, 6):
        ws2.cell(1, c).font = Font(bold=True)
        ws2.column_dimensions[get_column_letter(c)].width = 28

    ws3 = wb.create_sheet('HƯỚNG DẪN')
    for line in [
        'Cột xanh: lấy từ kết quả Bước 1, không sửa ở đây. Cột vàng: nhập tay, được giữ nguyên khi chạy lại script.',
        'Xác minh chủ: Chưa xác minh / Đã xác minh. Có thông tin chủ ở BĐĐC không đồng nghĩa đã xác minh.',
        'Tình trạng cấp GCN: Chưa xác minh / Đã cấp / Chưa cấp. Thiếu thông tin chủ không đồng nghĩa chưa cấp GCN.',
        'Tình trạng giấy (chỉ khi Đã cấp): Chưa rõ / Còn giữ / Báo mất / Hư hỏng. GCN bị mất KHÔNG chuyển thành chưa cấp.',
        'Nguồn/căn cứ: ghi rõ lời khai của ai, giấy tờ nào, ngày nào. Lời khai phải ghi nguồn.',
        'Chưa cấp (đã xác minh): Đã thu GCN = Không áp dụng; thu đơn đã ký + CCCD. Báo mất: ghi Lý do chưa thu.',
        'Một người có thể có nhiều GCN, một GCN có thể nhiều thửa: ghi Số phát hành GCN theo từng thửa.',
        'Đồng sử dụng: Có / Không / Chưa rõ. "Có" hoặc "Chưa rõ" sẽ không được tạo đơn tự động ở Bước 3.',
        'Thời điểm bắt đầu sử dụng, Nguồn gốc sử dụng, Thời hạn đề nghị: chỉ điền khi có căn cứ; Bước 3 không tự điền.',
        'Mã hồ sơ: mã dùng đặt tên file quét <Mã hồ sơ>-GCN.pdf / <Mã hồ sơ>-GT.pdf (không phải số phát hành GCN nếu chưa cấp).',
        'Cột Kiểm tra: công thức cảnh báo mâu thuẫn, không sửa.',
    ]:
        ws3.append([line])
    ws3.column_dimensions['A'].width = 120
    wb.save(path)


def main():
    parser = argparse.ArgumentParser(description='Bước 2: bảng theo dõi xác minh chủ và GCN')
    parser.add_argument('--input', required=True, help='PHAN_LOAI_DAT.xlsx của Bước 1')
    parser.add_argument('--tracker', default=None, help='Sổ theo dõi (mặc định theo_doi/THEO_DOI_GCN.xlsx của địa bàn)')
    config.them_tham_so_dia_ban(parser)
    args = parser.parse_args()
    if not args.tracker:
        config.ap_dung_dia_ban(args)
        args.tracker = str(config.THEO_DOI_PATH)

    print('=' * 80)
    print('BƯỚC 2: THEO DÕI XÁC MINH CHỦ VÀ GCN')
    print('=' * 80)
    src_path, tracker_path = Path(args.input), Path(args.tracker)
    if not src_path.exists():
        raise SystemExit(f'✗ Không thấy nguồn {src_path}')
    tracker_path.parent.mkdir(parents=True, exist_ok=True)

    print(f'\n📂 Nguồn Bước 1: {src_path}')
    src = read_source(src_path)
    print(f'   ✓ {len(src)} thửa từ {len(SOURCE_SHEETS)} sheet')

    existing = read_existing(tracker_path)
    if existing is not None:
        backup_dir = config.THEO_DOI_BACKUP if config.THEO_DOI_BACKUP else tracker_path.parent / 'sao_luu'
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f'THEO_DOI_GCN_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        shutil.copy2(tracker_path, backup)
        print(f'   ✓ Bảng theo dõi hiện có {len(existing)} dòng; đã sao lưu: {backup}')

    merged, conflicts, n_new, n_old = merge(src, existing)
    write_tracker(merged, conflicts, tracker_path)

    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH')
    print(f'📁 {tracker_path}')
    print(f'   Giữ {n_old} dòng cũ, thêm {n_new} thửa mới, tổng {len(merged)}; xung đột nguồn: {len(conflicts)}')
    if conflicts:
        print(f'   ⚠ Xem sheet "{CONFLICT_SHEET}" và tự quyết định, script không ghi đè.')
    print('=' * 80)


if __name__ == '__main__':
    main()
