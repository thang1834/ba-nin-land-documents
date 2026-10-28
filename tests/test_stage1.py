"""Kiểm thử Bước 1 trên workbook giả lập: khóa 47/47.0/'47', thu hồi, UBND, thiếu cột, trùng khóa khác chủ."""

import json
import subprocess
import sys

import openpyxl
import pandas as pd
import pytest

from conftest import SCRIPTS

HDR1 = [None, 'STT', 'Tên đơn vị hành chính cấp xã', None, 'Thửa đất 2 cấp', None, 'Thửa đất 3 cấp', None,
        'Thông tin bổ sung tham khảo', None, None, None, 'Năm thực hiện', None]
HDR2 = [None, None, 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ',
        'Số thứ tự thửa đất', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', None,
        'Loại đất pkhai']


def make_tdp(path, rows, thu_hoi_col=False, sub_sheet_thu_hoi=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đông Lương'
    h1, h2 = list(HDR1), list(HDR2)
    if thu_hoi_col:
        h1.insert(1, 'Đã thu hồi')
        h2.insert(1, None)
    ws.append(h1)
    ws.append(h2)
    for r in rows:
        key, stt, to, thua, chu, dc, dt, ma, th = r
        line = [key, stt, 'Phường Việt Yên', 'Phường Bích Động', to, thua, to, str(thua), chu, dc, dt, ma, 'KH', 'nn']
        if thu_hoi_col:
            line.insert(1, th)
        ws.append(line)
    if sub_sheet_thu_hoi is not None:
        ws2 = wb.create_sheet('Không có tt chủ sử dụng')
        h1, h2 = list(HDR1), list(HDR2)
        h1.insert(1, 'Đã thu hồi')
        h2.insert(1, None)
        ws2.append(h1)
        ws2.append(h2)
        for key, to, thua, flag in sub_sheet_thu_hoi:
            ws2.append([key, flag, 1, 'x', 'y', to, thua, to, str(thua), '', 'addr', 1, 'LUC', 'KH', 'nn'])
    wb.save(path)


def make_processed(path, keys):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'BIEU 01'
    header = ['Số TT'] + [None] * 18 + ['Số tờ bản đồ ghi trên GCN', 'Số thứ tự thửa đất ghi trên GCN',
                                        'Số hiệu tờ trên bản đồ địa chính', 'Số thứ tự thửa trên bản đồ địa chính',
                                        'Địa chỉ thửa đất']
    ws.append(header)
    ws.append([None] * 24)
    ws.append([None] * 24)
    for to, thua in keys:
        ws.append([1] + [None] * 18 + ['1', '1', to, thua, 'TDP Đông Lương, phường Việt Yên'])
    wb.save(path)


def make_phan_loai_san(path, sheets, tieu_de_tren=()):
    """File đã phân loại sẵn: mỗi sheet (tên → dòng như make_tdp) cùng header hai dòng; sheet trong tieu_de_tren có thêm dòng tiêu đề
    phía trên như file thật."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for ten, rows in sheets.items():
        ws = wb.create_sheet(ten)
        if ten in tieu_de_tren:
            ws.append(['BẢNG THỐNG KÊ KẾT QUẢ RÀ SOÁT'])
            ws.append([])
        ws.append(list(HDR1))
        ws.append(list(HDR2))
        for key, stt, to, thua, chu, dc, dt, ma, th in rows:
            ws.append([key, stt, 'Xã Cẩm Lý', 'Xã Cẩm Lý', to, thua, to, str(thua), chu, dc, dt, ma, 'KH', 'nn'])
    wb.save(path)


def run_stage1(tmp_path, moi, cu=None, dxl=None, extra=()):
    out = tmp_path / 'out'
    cmd = [sys.executable, '-X', 'utf8', str(SCRIPTS / '1_process_land_data.py'), '--moi', str(moi)]
    if cu:
        cmd += ['--cu', str(cu)]
    if dxl:
        cmd += ['--da-xu-ly', str(dxl)]
    cmd += ['--run-id', 'test', '--out-dir', str(out), '--log-dir', str(out / 'logs'), *extra]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
    return proc, out / 'PHAN_LOAI_DAT.xlsx'


def test_phan_loai_san_lay_loai_theo_ten_sheet(tmp_path):
    """--phan-loai-san: loại đất và có/chưa có chủ lấy theo tên sheet (không theo mã đất / từ khóa UBND / trống chủ), đọc hết các sheet
    (cả sheet có dòng tiêu đề phía trên, tên viết thường hay có khoảng trắng quanh dấu gạch), sheet lạ bị bỏ qua kèm ⚠, thửa trùng giữa
    hai sheet giữ sheet đứng trước; sheet Khác xét có chủ theo cột; json ghi phan_loai_san và số dòng từng sheet."""
    moi = tmp_path / 'Cẩm Lý.xlsx'
    make_phan_loai_san(moi, {
        'Ở': [('1_1', 1, 1, 1, 'Nguyễn A', 'Thôn 1', 100, 'ONT', None),
              ('1_7', 2, 1, 7, 'Trùng', 'Thôn 1', 10, 'LUC', None)],                 # mã NN nhưng sheet Ở; trùng khóa với sheet NN
        'ở - ccc': [('1_2', 1, 1, 2, 'Có tên vẫn là chưa chủ', 'Thôn 1', 50, 'ONT', None)],
        'NN': [('1_3', 1, 1, 3, '', 'Thôn 1', 200, 'LUC', None),                      # trống chủ nhưng sheet nói có chủ
               ('1_7', 2, 1, 7, 'Trùng 2', 'Thôn 1', 10, 'LUC', None)],
        'NN-CCC': [('1_4', 1, 1, 4, '', 'Thôn 1', 300, 'BHK', None)],
        'UBND': [('1_5', 1, 1, 5, '', 'Thôn 1', 400, 'LUK', None)],                   # không có từ khóa UBND → vẫn UBND
        'Khác': [('1_6', 1, 1, 6, 'Trần B', 'Thôn 1', 20, 'ONT', None)],               # mã đất ở nhưng sheet Khác → Đất khác, có chủ
        'TỔNG HỢP': [('9_9', 1, 9, 9, 'Bỏ qua', 'Thôn 1', 1, 'ONT', None)],            # sheet lạ → bỏ qua
    }, tieu_de_tren=('NN',))
    proc, out = run_stage1(tmp_path, moi, extra=['--phan-loai-san'])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert 'bỏ qua sheet "TỔNG HỢP"' in proc.stdout and 'theo sheet UBND' in proc.stdout and 'Ở 2, ở - ccc 1, NN 2' in proc.stdout

    def keys(sheet):
        return sorted(pd.read_excel(out, sheet_name=sheet, header=1)['Mã tờ-thửa'].astype(str))
    assert keys('Đất ở - Có chủ') == ['1_1', '1_7']
    assert keys('Đất ở - Chưa có chủ') == ['1_2']
    assert keys('NN - Có chủ') == ['1_3']
    assert keys('NN - Chưa có chủ') == ['1_4']
    assert keys('Đất UBND') == ['1_5']
    khac = pd.read_excel(out, sheet_name='Đất khác', header=1)
    assert list(khac['Mã tờ-thửa'].astype(str)) == ['1_6'] and khac.iloc[0]['Có chủ'] == 'Đã có'
    assert keys('TỔNG HỢP') == ['1_1', '1_2', '1_3', '1_4', '1_6', '1_7']
    diff = pd.read_excel(out, sheet_name='Khác biệt trùng khóa', header=1)
    assert list(diff['Mã tờ-thửa'].astype(str)) == ['1_7']
    rs = pd.read_excel(out, sheet_name='Cần rà soát', header=1)
    assert '_sheet' not in rs.columns and '_sheet' not in khac.columns
    log = json.loads((out.parent / 'logs' / 'phan_loai.json').read_text(encoding='utf-8'))
    assert log['phan_loai_san'] is True and log['buoc']['ubnd'] == {'tach': 1, 'con_lai': 6, 'theo': 'sheet UBND'}
    assert log['doc_file'][0]['sheet'] == {'Ở': 2, 'ở - ccc': 1, 'NN': 2, 'NN-CCC': 1, 'UBND': 1, 'Khác': 1}
    assert log['doc_file'][0]['bo_qua'] == ['TỔNG HỢP']


def test_phan_loai_san_khong_di_cung_cu_va_can_sheet_dung_ten(tmp_path):
    """--phan-loai-san cùng --cu → ✗; file không có sheet nào tên Ở/NN/UBND/Khác → ✗ kể tên sheet đang có."""
    moi, cu, la = tmp_path / 'moi.xlsx', tmp_path / 'cu.xlsx', tmp_path / 'la.xlsx'
    make_phan_loai_san(moi, {'Ở': [('1_1', 1, 1, 1, 'A', 'x', 1, 'ONT', None)]})
    make_tdp(cu, [])
    proc, _ = run_stage1(tmp_path, moi, cu=cu, extra=['--phan-loai-san'])
    assert proc.returncode == 1 and 'không dùng cùng --cu' in proc.stdout + proc.stderr
    make_phan_loai_san(la, {'Sheet1': [('1_1', 1, 1, 1, 'A', 'x', 1, 'ONT', None)]})
    proc, _ = run_stage1(tmp_path, la, extra=['--phan-loai-san'])
    assert proc.returncode == 1 and 'không có sheet nào tên' in proc.stdout + proc.stderr and "['Sheet1']" in proc.stdout + proc.stderr


def test_norm_and_key(stage1):
    assert stage1.norm_number_text(47) == stage1.norm_number_text('47.0') == stage1.norm_number_text(' 047 ') == '47'
    assert stage1.make_key(47, '238') == '47_238'
    assert stage1.make_key(None, 5) == ''
    assert stage1.is_thu_hoi(1) and stage1.is_thu_hoi(' 1 ') and stage1.is_thu_hoi(1.0)
    assert not stage1.is_thu_hoi('x') and not stage1.is_thu_hoi(None)


def test_land_category_no_ubnd_from_code(stage1):
    assert stage1.get_land_category('TSC') == 'Đất khác'
    assert stage1.get_land_category('ODT+CLN') == 'Đất ở'
    assert stage1.get_land_category('ODT(100)+CLN(227.3)') == 'Đất ở'
    assert stage1.get_land_category('LUC') == 'Đất nông nghiệp'
    assert stage1.is_ubnd('UBND Thị trấn Bích Động') and not stage1.is_ubnd('Nguyễn Văn A')


def test_pipeline_counts(tmp_path):
    moi = tmp_path / 'moi.xlsx'
    cu = tmp_path / 'cu.xlsx'
    dxl = tmp_path / 'dxl.xlsx'
    make_tdp(moi, [
        ('47_1', 1, 47, 1, 'Nguyễn Văn A', 'Thôn X', 100.5, 'LUC', None),       # giữ
        ('47_2', 2, 47, 2, '', 'Thôn X', 50, 'ODT', None),                      # đất ở thiếu chủ
        ('47_3', 3, 47, 3, 'UBND Thị trấn', 'Thôn X', 10, 'TSC', None),         # UBND theo chủ
        ('47_4', 4, 47, 4, 'Trần B', 'Thôn X', 20, 'CCC', None),               # mã công cộng không UBND → Đất khác
        ('47_5', 5, 47, 5, 'Lê C', 'Thôn X', 30, 'LUK', None),                 # đã xử lý
        ('47_6', 6, 47, 6, 'Lê D', 'Thôn X', 30, 'LUK', None),                 # thu hồi qua sheet con
        ('', 7, None, 7, 'Thiếu tờ', 'Thôn X', 30, 'LUK', None),               # thiếu khóa
    ], sub_sheet_thu_hoi=[('47_6', 47, 6, '1'), ('47_2', 47, 2, None)])
    make_tdp(cu, [
        ('47_1', 1, '47.0', '1', 'Nguyễn Văn A KHÁC', 'Thôn X', 999, 'LUC', None),   # trùng khóa khác chủ → bị loại, báo
        ('48_1', 2, 48, 1, 'Phạm E', 'Thôn Y', 70, 'CLN', ' 1 '),                     # thu hồi chuỗi có khoảng trắng
        ('48_2', 3, 48, 2, 'Phạm F', 'Thôn Y', 70, 'ODT+CLN', None),                  # mã ghép → đất ở, rà soát
    ], thu_hoi_col=True)
    make_processed(dxl, [('47', '05'), (99, 1)])
    proc, out = run_stage1(tmp_path, moi, cu, dxl)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out.exists()
    tong = pd.read_excel(out, sheet_name='TỔNG HỢP', header=1)
    keys = set(tong['Mã tờ-thửa'].fillna('').astype(str))
    assert keys == {'47_1', '47_2', '47_4', '48_2', ''}, keys       # '' = dòng thiếu khóa vẫn giữ
    assert '47_5' not in keys and '47_6' not in keys and '48_1' not in keys and '47_3' not in keys
    row = tong[tong['Mã tờ-thửa'] == '47_1'].iloc[0]
    assert row['Thông tin chủ'] == 'Nguyễn Văn A'          # ưu tiên file mới
    ubnd = pd.read_excel(out, sheet_name='Đất UBND', header=1)
    assert list(ubnd['Mã tờ-thửa']) == ['47_3']
    khac = pd.read_excel(out, sheet_name='Đất khác', header=1)
    assert list(khac['Mã tờ-thửa']) == ['47_4']
    diff = pd.read_excel(out, sheet_name='Khác biệt trùng khóa', header=1)
    assert len(diff) == 1 and 'Thông tin chủ' in diff.iloc[0]['Khác biệt'] and 'Diện tích' in diff.iloc[0]['Khác biệt']
    rs = pd.read_excel(out, sheet_name='Cần rà soát', header=1)
    reasons = ' | '.join(rs['Lý do'].astype(str))
    assert 'Thiếu số tờ' in reasons and 'ODT+CLN' in reasons
    dat_o = pd.read_excel(out, sheet_name='Đất ở - Chưa có chủ', header=1)
    assert list(dat_o['Mã tờ-thửa']) == ['47_2']
    assert 'ghép 1 cờ từ sheet con' in proc.stdout


def test_missing_required_column_fails(tmp_path):
    moi = tmp_path / 'moi.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(['STT', 'A', 'B'])
    ws.append([None, 'Xã 2 cấp', 'Diện tích'])
    ws.append([1, 'x', 5])
    wb.save(moi)
    cu = tmp_path / 'cu.xlsx'
    make_tdp(cu, [])
    dxl = tmp_path / 'dxl.xlsx'
    make_processed(dxl, [])
    proc, out = run_stage1(tmp_path, moi, cu, dxl)
    assert proc.returncode != 0
    assert 'thiếu cột bắt buộc' in (proc.stdout + proc.stderr)
    assert not out.exists()


def test_only_moi_without_cu_and_processed(tmp_path):
    """Tổ chỉ có một file: bỏ --cu và --da-xu-ly, bước gộp/lọc đã xử lý được bỏ qua có ghi log."""
    moi = tmp_path / 'to_khac.xlsx'
    make_tdp(moi, [
        ('k1', 1, 10, 5, 'Nguyễn Văn A', 'TDP X', 100, 'ONT', None),
        ('k2', 2, 10, 6, '', 'TDP X', 200, 'LUC', None),
    ], thu_hoi_col=True)
    out = tmp_path / 'out'
    cmd = [sys.executable, '-X', 'utf8', str(SCRIPTS / '1_process_land_data.py'), '--moi', str(moi),
           '--run-id', 'test_one', '--out-dir', str(out), '--log-dir', str(out / 'logs')]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert 'Không có --cu' in proc.stdout and 'KHÔNG lọc thửa đã xử lý' in proc.stdout
    tong = pd.read_excel(out / 'PHAN_LOAI_DAT.xlsx', sheet_name='TỔNG HỢP', header=1)
    assert len(tong) == 2 and set(tong['Nguồn']) == {'to_khac.xlsx'}
    assert list(tong.columns[:3]) == ['STT', 'Mã tờ-thửa', 'TDP'] and set(tong['TDP']) == {'to_khac'}   # suy từ tên file --moi
    import json
    assert json.loads((out / 'logs' / 'phan_loai.json').read_text(encoding='utf-8'))['tdp'] == 'to_khac'


def test_excel_io_recalc_uncached_formula(tmp_path):
    """openpyxl lưu công thức không có giá trị; excel_io phải trả giá trị thật qua LibreOffice."""
    import config
    import excel_io
    if not config.find_libreoffice():
        pytest.skip('Không có LibreOffice')
    p = tmp_path / 'ct.xlsx'
    wb = openpyxl.Workbook()
    wb.active['A1'] = 2
    wb.active['A2'] = '=A1*21'
    wb.save(p)
    assert openpyxl.load_workbook(p, data_only=True).active['A2'].value is None
    log = {}
    ws = excel_io.load_values(p, log).active
    assert ws['A2'].value == 42 and log['doc_bang'] == 'libreoffice→openpyxl'
    assert openpyxl.load_workbook(p).active['A2'].value == '=A1*21'   # file gốc không đổi


def test_ten_chu_column_priority(tmp_path):
    """File có cột 'Tên chủ' (tổ ghi): xét có chủ / UBND theo Tên chủ trước, trống thì theo Thông tin chủ."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'TDP X'
    h1 = ['Tổng', 'Đã thu hồi', 'Địa chỉ thửa đất', 'Tên chủ'] + HDR1[1:]
    h2 = [4, None, None, None] + HDR2[1:]
    ws.append(h1)
    ws.append(h2)
    base = ['Phường Việt Yên', 'Phường Bích Động']
    ws.append(['10_1', None, 'thôn A', 'UBND thị trấn', 1] + base + [10, 1, 10, '1', '', 'addr', 100, 'LUC', 'KH', 'nn'])
    ws.append(['10_2', None, 'thôn A', 'Nguyễn Văn Hơi', 2] + base + [10, 2, 10, '2', '', 'addr', 100, 'LUC', 'KH', 'nn'])
    ws.append(['10_3', None, 'thôn A', '', 3] + base + [10, 3, 10, '3', 'Vũ Văn Đạt', 'addr', 100, 'ONT', 'KH', 'ở'])
    ws.append(['10_4', None, 'thôn A', '', 4] + base + [10, 4, 10, '4', '', 'addr', 100, 'ONT', 'KH', 'ở'])
    moi = tmp_path / 'moi.xlsx'
    wb.save(moi)
    out = tmp_path / 'out'
    cmd = [sys.executable, '-X', 'utf8', str(SCRIPTS / '1_process_land_data.py'), '--moi', str(moi),
           '--run-id', 'test_ten_chu', '--out-dir', str(out), '--log-dir', str(out / 'logs')]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
    assert proc.returncode == 0, proc.stdout + proc.stderr
    f = out / 'PHAN_LOAI_DAT.xlsx'
    ubnd = pd.read_excel(f, sheet_name='Đất UBND', header=1)
    assert list(ubnd['Mã tờ-thửa']) == ['10_1']
    nn_co = pd.read_excel(f, sheet_name='NN - Có chủ', header=1)
    assert list(nn_co['Mã tờ-thửa']) == ['10_2'] and list(nn_co['Tên chủ']) == ['Nguyễn Văn Hơi']
    assert pd.read_excel(f, sheet_name='NN - Chưa có chủ', header=1).empty
    do_co = pd.read_excel(f, sheet_name='Đất ở - Có chủ', header=1)
    assert list(do_co['Mã tờ-thửa']) == ['10_3']
    assert list(pd.read_excel(f, sheet_name='Đất ở - Chưa có chủ', header=1)['Mã tờ-thửa']) == ['10_4']


def test_pham_vi_du_lieu_bo_qua_o_chi_dinh_dang(stage1, tmp_path):
    """Sheet kẻ khung/định dạng tới tít dưới và bên phải (ô không giá trị): đọc đúng dữ liệu thật, không duyệt tới
    max_row/max_column của openpyxl (Bước 1 "đứng" ở Đọc file nguồn, 26/10/2026)."""
    from openpyxl.styles import Font
    p = tmp_path / 'khung.xlsx'
    make_tdp(p, [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, '', 'y', 50, 'LUC', None)])
    wb = openpyxl.load_workbook(p)
    wb.active.cell(60000, 40).font = Font(bold=True)
    wb.save(p)
    ws = openpyxl.load_workbook(p, data_only=True).active
    assert (ws.max_row, ws.max_column) == (60000, 40)
    assert stage1.pham_vi_du_lieu(ws) == (4, len(HDR1))
    df = stage1.read_two_row_header_sheet(ws)
    # cột khóa đầu tiên của file mẫu không có tên ở cả hai dòng header → 'Cột A' (đúng thiết kế); không có cột rác AN… từ ô định dạng
    assert len(df) == 2 and len(df.columns) == len(HDR1) and [c for c in df.columns if c.startswith('Cột ')] == ['Cột A']
    q = tmp_path / 'dxl.xlsx'
    make_processed(q, [(1, 1)])
    wb = openpyxl.load_workbook(q)
    wb.active.cell(70000, 30).font = Font(bold=True)
    wb.save(q)
    keys = stage1.read_processed_keys(q, {'da_xu_ly': {}})
    assert set(keys) == {stage1.make_key(1, 1)}


def test_tim_dong_ten_cot_va_chuan_hoa_ten(stage1, tmp_path):
    """File có dòng tiêu đề phía trên header, tên cột có xuống dòng / khoảng trắng cứng / gõ dấu kiểu tổ hợp (NFD): vẫn tìm đúng
    dòng tên cột, đủ cột bắt buộc, dữ liệu từ dòng kế sau (file "data cẩm lý.xlsx" 26/10/2026 bị báo thiếu mọi cột)."""
    import unicodedata
    assert all(unicodedata.normalize('NFC', c) == c for c in stage1.REQUIRED_COLUMNS)   # hằng số là NFC → khớp tên đã chuẩn hóa
    p = tmp_path / 'cam_ly.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Phân khai 2026 và 2026-2027'
    ws['A1'] = 'BIỂU PHÂN KHAI THỬA ĐẤT NĂM 2026'                       # dòng tiêu đề, dòng 2 trống
    h1 = ['STT', 'Tên đơn vị hành chính cấp xã', None, 'Thửa đất 2 cấp', None, 'Thửa đất 3 cấp', None, 'Thông tin bổ sung', None, None, None, 'Năm thực hiện']
    h2 = [None, 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ\nbản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
          unicodedata.normalize('NFD', 'Địa chỉ thửa đất chi tiết'), ' Diện tích ', unicodedata.normalize('NFD', 'Mã loại đất'), None]
    for i, v in enumerate(h1, 1):
        ws.cell(3, i, v)
    for i, v in enumerate(h2, 1):
        ws.cell(4, i, v)
    ws.append([1, 'Phường Cẩm Lý', 'Xã Cẩm Lý', 5, 12, 5, '12', 'Nguyễn Văn A', 'Thôn 1', 120.5, 'ONT', 2026])
    ws.append([2, 'Phường Cẩm Lý', 'Xã Cẩm Lý', 5, 13, 5, '13', '', 'Thôn 1', 300, 'LUC', 2026])
    wb.save(p)
    ws = openpyxl.load_workbook(p, data_only=True).active
    assert stage1.tim_dong_ten_cot(ws) == 4
    df = stage1.read_two_row_header_sheet(ws)
    assert [c for c in stage1.REQUIRED_COLUMNS if c not in df.columns] == []
    assert list(df.columns)[:7] == ['STT', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)']
    assert len(df) == 2 and df['Diện tích'].tolist() == [120.5, 300] and 'Năm thực hiện' in df.columns
    assert stage1.chuan_hoa_ten_cot(' Số  tờ\nbản đồ ') == 'Số tờ bản đồ' and stage1.chuan_hoa_ten_cot(None) == ''
    q = tmp_path / 'chuan.xlsx'                                       # bố cục chuẩn (dòng 1 nhóm, dòng 2 tên): vẫn dòng 2
    make_tdp(q, [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None)])
    assert stage1.tim_dong_ten_cot(openpyxl.load_workbook(q, data_only=True).active) == 2
