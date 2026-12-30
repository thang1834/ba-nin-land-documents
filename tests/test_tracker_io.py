"""Sổ theo dõi sửa trên web: chỉ cột vàng, giữ công thức/dropdown, có sao lưu, từ chối giá trị sai."""

import sys
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import tracker_io  # noqa: E402

T = tracker_io.T


def nguon(*dong):
    """DataFrame như read_source của Bước 2: (mã, TDP, diện tích, loại đất); xã 2 / 3 cấp cố định, tờ 3 cấp = tờ + 20."""
    return pd.DataFrame([{'Mã tờ-thửa': ma, 'TDP': tdp, 'Xã 2 cấp': 'Xã X', 'Xã 3 cấp': 'Xã Y', 'Loại đất': loai,
                          'Số tờ bản đồ': int(ma.split('_')[0]), 'Số thứ tự thửa đất': int(ma.split('_')[1]),
                          'Số tờ bản đồ (3 cấp)': int(ma.split('_')[0]) + 20, 'Số thứ tự thửa đất (3 cấp)': int(ma.split('_')[1]),
                          'Mã loại đất': 'ODT' if loai == 'Đất ở' else 'LUC', 'Diện tích': dt, 'Thông tin chủ': 'Nguyễn Văn A',
                          'Địa chỉ thửa đất chi tiết': 'TDP X', 'Sheet nguồn': 'Đất ở - Có chủ'}
                         for ma, tdp, dt, loai in [d + ('', 100.0, 'Đất ở')[len(d) - 1:] for d in dong]])


def _tracker(tmp_path):
    src = pd.DataFrame([
        {'Mã tờ-thửa': '1_1', 'Loại đất': 'Đất ở', 'Xã 2 cấp': 'Xã Mới', 'Xã 3 cấp': 'Xã Cũ', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 1,
         'Số tờ bản đồ (3 cấp)': 11, 'Số thứ tự thửa đất (3 cấp)': 1, 'Mã loại đất': 'ODT',
         'Diện tích': 100.0, 'Thông tin chủ': 'Nguyễn Văn A', 'Địa chỉ thửa đất chi tiết': 'TDP X', 'Sheet nguồn': 'Đất ở - Có chủ'},
        {'Mã tờ-thửa': '1_2', 'Loại đất': 'Đất nông nghiệp', 'Xã 2 cấp': 'Xã Mới', 'Xã 3 cấp': 'Xã Cũ', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 2,
         'Số tờ bản đồ (3 cấp)': 11, 'Số thứ tự thửa đất (3 cấp)': 2, 'Mã loại đất': 'LUC',
         'Diện tích': 200.0, 'Thông tin chủ': '', 'Địa chỉ thửa đất chi tiết': 'TDP X', 'Sheet nguồn': 'NN - Chưa có chủ'},
    ])
    df, conflicts, _, _ = T.merge(src, None)
    p = tmp_path / 'THEO_DOI_GCN.xlsx'
    T.write_tracker(df, conflicts, p)
    return p


def test_load_diff_apply(tmp_path):
    p = _tracker(tmp_path)
    rows, mtime = tracker_io.load(p)
    assert [r['Mã tờ-thửa'] for r in rows] == ['1_1', '1_2'] and rows[0]['Xác minh chủ'] == 'Chưa xác minh' and rows[0]['Kiểm tra'] == ''
    edited = [dict(r) for r in rows]
    edited[0].update({'Xác minh chủ': 'Đã xác minh', 'Chủ sử dụng xác minh': 'Nguyễn Văn A', 'Đơn ĐKĐĐ': 'CHUACOGIAY_01234_1_1',
                      'Phiên ĐKĐĐ': 'ddk_x', 'Tình trạng cấp GCN': 'Chưa cấp', 'Đã thu GCN': 'Không áp dụng'})
    changes = tracker_io.diff(rows, edited)
    assert set(changes) == {'1_1'} and changes['1_1']['Đơn ĐKĐĐ'] == 'CHUACOGIAY_01234_1_1'
    assert tracker_io.validate({'1_1': {'Loại đất': 'x'}}) and tracker_io.validate({'1_1': {'Tình trạng giấy': 'Có lẽ'}})
    assert tracker_io.validate({'1_1': {'Số CCCD': '1'}})                      # cột đã bỏ (06/11/2026) không sửa được
    with pytest.raises(ValueError):
        tracker_io.apply_changes(p, {'1_1': {'Tình trạng giấy': 'Có lẽ'}}, backup_dir=tmp_path / 'bk')
    with pytest.raises(KeyError):
        tracker_io.apply_changes(p, {'9_9': {'Ghi chú': 'x'}}, backup_dir=tmp_path / 'bk')
    assert tracker_io.apply_changes(p, changes, backup_dir=tmp_path / 'bk') == 1
    assert list((tmp_path / 'bk').glob('THEO_DOI_GCN_*.xlsx'))

    rows2, mtime2 = tracker_io.load(p)
    assert mtime2 >= mtime and rows2[0]['Đơn ĐKĐĐ'] == 'CHUACOGIAY_01234_1_1' and rows2[0]['Xác minh chủ'] == 'Đã xác minh' and rows2[0]['Kiểm tra'] == ''
    assert (rows2[0]['Xã 3 cấp'], rows2[0]['Số tờ bản đồ (3 cấp)']) == ('Xã Cũ', '11')
    # Quy tắc kiểm tra tính lại: chưa cấp mà chưa đánh Không áp dụng
    rows2[1].update({'Tình trạng cấp GCN': 'Chưa cấp'})
    assert tracker_io.check_rules(rows2[1]).startswith('Chưa cấp GCN')
    ws = openpyxl.load_workbook(p)[T.TRACKER_SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    assert str(ws.cell(2, hm['Kiểm tra']).value).startswith('=IF(') and ws.cell(2, hm['Hồ sơ GCN/GT']).number_format == '@'
    assert list(hm) == T.ALL_COLUMNS and not set(T.COLUMN_DONE_SET) & set(hm)
    assert len(ws.data_validations.dataValidation) == len(T.DROPDOWNS) and ws.freeze_panes == 'C2'
    assert T.CONFLICT_SHEET in openpyxl.load_workbook(p).sheetnames
    # đọc lại được dòng đủ điều kiện
    df = pd.read_excel(p, sheet_name=T.TRACKER_SHEET, dtype=str)
    assert df.loc[0, 'Chủ sử dụng xác minh'] == 'Nguyễn Văn A'


def test_merge_so_khong_con_cot_tdp(tmp_path):
    """Người dùng chốt 06/11/2026: sổ bỏ cột TDP (đã có Xã 2 cấp, Xã 3 cấp) — nguồn Bước 1 vẫn có TDP nhưng sổ không ghi; chạy lại thiếu
    thửa thì thửa đó ghi "Không còn trong nguồn" (không còn lọc theo TDP của phiên)."""
    def _src(rows, tdp):
        return pd.DataFrame([{'Mã tờ-thửa': k, 'TDP': tdp, 'Loại đất': 'Đất ở', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': i, 'Mã loại đất': 'ODT',
                              'Diện tích': 100.0, 'Thông tin chủ': 'A',
                              'Địa chỉ thửa đất chi tiết': 'X', 'Sheet nguồn': 'Đất ở - Có chủ'} for i, k in enumerate(rows, 1)])
    p = tmp_path / 'THEO_DOI_GCN.xlsx'
    df, c, _, _ = T.merge(_src(['1_1', '1_2'], 'A'), None)
    T.write_tracker(df, c, p)
    assert 'TDP' not in T.ALL_COLUMNS and 'TDP' not in pd.read_excel(p, sheet_name=T.TRACKER_SHEET).columns
    df, c, n_moi, n_cu = T.merge(_src(['1_1', '2_1'], 'B'), T.read_existing(p))
    assert (n_moi, n_cu) == (1, 2) and [(x['Mã tờ-thửa'], x['Cột']) for x in c] == [('1_2', '(dòng)')]


def test_merge_so_nguon_bo_qua_dau_to_hop(tmp_path):
    """Nguồn gõ tên bằng dấu tổ hợp (chữ rời + dấu, NFD — 4 ô ở file Cẩm Lý 28/10/2026) còn sổ giữ dấu gộp (NFC) → không phải
    đổi nguồn, sổ giữ nguyên giá trị đang có; tên khác thật vẫn báo."""
    import unicodedata

    def _src(chu):
        return pd.DataFrame([{'Mã tờ-thửa': '1_1', 'TDP': 'A', 'Loại đất': 'Đất ở', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 1,
                              'Mã loại đất': 'ODT', 'Diện tích': 100.0, 'Thông tin chủ': chu, 'Địa chỉ thửa đất chi tiết': 'X', 'Sheet nguồn': 'Đất ở - Có chủ'}])
    nfc = 'Phạm Văn Sắc'
    nfd = unicodedata.normalize('NFD', nfc)
    assert nfd != nfc and T.normalize_register(nfd) == nfc
    p = tmp_path / 'THEO_DOI_GCN.xlsx'
    df, c, _, _ = T.merge(_src(nfc), None)
    T.write_tracker(df, c, p)
    df, c, _, _ = T.merge(_src(nfd), T.read_existing(p))
    assert c == [] and df.loc[0, 'Thông tin chủ'] == nfc
    df, c, _, _ = T.merge(_src('Phạm Văn Sắt'), T.read_existing(p))
    assert [(x['Cột'], x['Giá trị đang theo dõi'], x['Giá trị nguồn mới']) for x in c] == [('Thông tin chủ', nfc, 'Phạm Văn Sắt')]


def _nguon_b1(path, sheets):
    """Kết quả Bước 1 giả: {tên sheet: [dòng]} — tiêu đề ở dòng 2 như PHAN_LOAI_DAT.xlsx."""
    with pd.ExcelWriter(path) as w:
        for ten, dong in sheets.items():
            pd.DataFrame(dong).to_excel(w, sheet_name=ten, index=False, startrow=1)
    return path


def _dong_b1(k, to, thua, chu='A', xa3='Xã Cũ', to3=None):
    return {'STT': 1, 'Mã tờ-thửa': k, 'TDP': 'X', 'Xã 2 cấp': 'Xã Mới', 'Xã 3 cấp': xa3, 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': thua,
            'Số tờ bản đồ (3 cấp)': to3 if to3 is not None else to, 'Số thứ tự thửa đất (3 cấp)': thua, 'Thông tin chủ': chu,
            'Địa chỉ thửa đất chi tiết': 'TDP X', 'Diện tích': 100.5, 'Mã loại đất': 'ODT', 'Tên loại đất': 'Đất ở tại nông thôn',
            'Năm thực hiện': 2026, 'Ghi chú': None, 'Tên chủ': None}


COT_CU = ['STT', 'Mã tờ-thửa', 'TDP', 'Loại đất', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Mã loại đất', 'Tên loại đất', 'Diện tích', 'Tên chủ',
          'Thông tin chủ', 'Địa chỉ thửa đất chi tiết', 'Sheet nguồn', 'Đồng sử dụng', 'Chủ sử dụng xác minh', 'Số CCCD', 'Ngày sinh',
          'Địa chỉ thường trú', 'Số điện thoại', 'Xác minh chủ', 'Tình trạng cấp GCN', 'Tình trạng giấy', 'Số phát hành GCN', 'Nguồn/căn cứ',
          'Ngày xác minh', 'Thời điểm bắt đầu sử dụng', 'Nguồn gốc sử dụng', 'Thời hạn đề nghị', 'Đã thu CCCD', 'Đã thu GCN',
          'Lý do chưa thu', 'Tên file CCCD', 'Tên file GCN', 'Mã hồ sơ', 'Ghi chú', 'Kiểm tra']        # sổ trước 06/11/2026 (36 cột)


def _so_cu(path, dong):
    """Sổ cấu trúc cũ: dong = [(khóa, tờ, thửa, sheet nguồn, Mã hồ sơ, Ghi chú)]."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = T.TRACKER_SHEET
    ws.append(COT_CU)
    for i, (k, to, thua, sheet, ma, ghi) in enumerate(dong, 1):
        d = {c: None for c in COT_CU}
        d.update({'STT': i, 'Mã tờ-thửa': k, 'TDP': 'X', 'Loại đất': 'Đất ở', 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': thua,
                  'Mã loại đất': 'ODT', 'Tên loại đất': 'Đất ở tại nông thôn', 'Diện tích': 100.5, 'Thông tin chủ': 'A',
                  'Địa chỉ thửa đất chi tiết': 'TDP X', 'Sheet nguồn': sheet, 'Đồng sử dụng': 'Chưa rõ', 'Số CCCD': '012345678901',
                  'Xác minh chủ': 'Đã xác minh', 'Chủ sử dụng xác minh': 'Nguyễn Văn A', 'Mã hồ sơ': ma or None, 'Ghi chú': ghi or None})
        ws.append([d[c] for c in COT_CU])
    wb.save(path)
    return path


def test_so_cau_truc_cu_chuyen_tai_cho(tmp_path, capsys):
    """Người dùng chốt 06/11/2026: sổ cấu trúc cũ (36 cột: Tên chủ, Số CCCD, Đồng sử dụng, Mã hồ sơ…) chạy lại Bước 2 thì chuyển tại
    chỗ — bỏ cột đã bỏ, Mã hồ sơ sang Hồ sơ GCN/GT / Đơn ĐKĐĐ, cột xã / tờ-thửa 3 cấp điền từ nguồn (kể cả dòng Đất UBND), giữ mọi
    dòng và ô vàng; dòng Đất UBND không bị ghi "Không còn trong nguồn"; tờ / thửa / diện tích ghi lại là số."""
    so = _so_cu(tmp_path / 'THEO_DOI_GCN.xlsx', [('1_1', 1, 1, 'Đất ở - Có chủ', 'AA 000123', 'đã gọi'),
                                                ('1_2', 1, 2, 'Đất ở - Có chủ', 'CHUACOGIAY_01234_1_2', ''),
                                                ('9_9', 9, 9, 'Đất UBND', '', 'UBND')])
    nguon = _nguon_b1(tmp_path / 'PHAN_LOAI_DAT.xlsx', {
        'Đất ở - Có chủ': [_dong_b1('1_1', 1, 1, to3=21), _dong_b1('1_2', 1, 2, to3=21), _dong_b1('2_1', 2, 1)],
        'Đất UBND': [_dong_b1('9_9', 9, 9, chu='UBND xã', xa3='Xã Khác', to3=99)]})
    src, dien = T.read_source(nguon), T.read_fill(nguon)
    assert list(dien['Mã tờ-thửa']) == ['9_9']
    df, c, n_moi, n_cu = T.merge(src, T.read_existing(so), dien)
    out = capsys.readouterr().out
    assert 'Sổ cấu trúc cũ: bỏ 15 cột (TDP, ' in out and 'Số CCCD 3' in out and 'Điền 12 ô còn trống' in out, out
    assert (n_moi, n_cu) == (1, 3) and c == []                                 # 9_9 (Đất UBND) không bị báo mất nguồn
    T.write_tracker(df, c, so)
    ws = openpyxl.load_workbook(so)[T.TRACKER_SHEET]
    assert [x.value for x in ws[1]] == T.ALL_COLUMNS
    r = {d['Mã tờ-thửa']: d for d in pd.read_excel(so, sheet_name=T.TRACKER_SHEET, dtype=str).fillna('').to_dict('records')}
    assert (r['1_1']['Hồ sơ GCN/GT'], r['1_1']['Đơn ĐKĐĐ'], r['1_2']['Đơn ĐKĐĐ'], r['1_2']['Hồ sơ GCN/GT']) == \
        ('AA 000123', '', 'CHUACOGIAY_01234_1_2', '')
    assert (r['1_1']['Xã 3 cấp'], r['1_1']['Số tờ bản đồ (3 cấp)'], r['9_9']['Xã 3 cấp'], r['9_9']['Số tờ bản đồ (3 cấp)']) == \
        ('Xã Cũ', '21', 'Xã Khác', '99')
    assert (r['1_1']['Chủ sử dụng xác minh'], r['1_1']['Ghi chú'], r['9_9']['Ghi chú'], r['2_1']['Xác minh chủ']) == \
        ('Nguyễn Văn A', 'đã gọi', 'UBND', 'Chưa xác minh')
    hm = {x.value: i for i, x in enumerate(ws[1], 1)}
    assert [ws.cell(2, hm[k]).value for k in ('STT', 'Số tờ bản đồ', 'Số thứ tự thửa đất (3 cấp)', 'Diện tích')] == [1, 1, 1, 100.5]
    capsys.readouterr()
    _, c2, n_moi2, _ = T.merge(src, T.read_existing(so), dien)                 # chạy lại: không còn gì để chuyển / điền
    out = capsys.readouterr().out
    assert n_moi2 == 0 and c2 == [] and 'cấu trúc cũ' not in out and 'Điền' not in out, out


def test_doi_nguon_xa_3_cap_ghi_xung_dot_khong_ghi_de(tmp_path):
    """Ô xã / tờ-thửa 3 cấp đã có trong sổ mà nguồn đổi → ghi Xung đột nguồn, giữ giá trị sổ (như Thông tin chủ)."""
    so = tmp_path / 'THEO_DOI_GCN.xlsx'
    df, c, _, _ = T.merge(T.read_source(_nguon_b1(tmp_path / 'a.xlsx', {'Đất ở - Có chủ': [_dong_b1('1_1', 1, 1, to3=21)]})), None)
    T.write_tracker(df, c, so)
    nguon2 = _nguon_b1(tmp_path / 'b.xlsx', {'Đất ở - Có chủ': [_dong_b1('1_1', 1, 1, xa3='Xã Khác', to3=22)]})
    df, c, _, _ = T.merge(T.read_source(nguon2), T.read_existing(so))
    assert sorted((x['Cột'], x['Giá trị đang theo dõi'], x['Giá trị nguồn mới']) for x in c) == \
        [('Số tờ bản đồ (3 cấp)', '21', '22'), ('Xã 3 cấp', 'Xã Cũ', 'Xã Khác')]
    assert (df.loc[0, 'Xã 3 cấp'], df.loc[0, 'Số tờ bản đồ (3 cấp)']) == ('Xã Cũ', '21')


def test_nguon_khong_co_cot_3_cap_de_trong(tmp_path):
    """File TDP chỉ một cặp tờ / thửa (Bước 1 không có cột "(3 cấp)") → Bước 2 vẫn chạy, cột 3 cấp để trống."""
    dong = _dong_b1('1_1', 1, 1)
    for k in ('Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)'):
        dong.pop(k)
    df, c, _, _ = T.merge(T.read_source(_nguon_b1(tmp_path / 'a.xlsx', {'Đất ở - Có chủ': [dong]})), None)
    T.write_tracker(df, c, tmp_path / 'so.xlsx')
    r = pd.read_excel(tmp_path / 'so.xlsx', sheet_name=T.TRACKER_SHEET, dtype=str).iloc[0]
    assert pd.isna(r['Số tờ bản đồ (3 cấp)']) and r['Xã 2 cấp'] == 'Xã Mới' and r['Số tờ bản đồ'] == '1'


def test_trang_biet_cot_thieu_cua_so_cau_truc_cu(tmp_path):
    """tracker_io.load(path, thieu) trả thêm cột sổ chưa có — trang Sổ theo dõi báo "Sổ còn cấu trúc cũ" và khóa các cột đó; ô Tìm
    tìm cả chủ xác minh và mã hồ sơ."""
    p = _so_cu(tmp_path / 'cu.xlsx', [('1_1', 1, 1, 'Đất ở - Có chủ', 'HS1', 'x')])
    thieu = []
    rows, _ = tracker_io.load(p, thieu)
    assert 'Hồ sơ GCN/GT' in thieu and 'Xã 2 cấp' in thieu and 'Ghi chú' not in thieu and 'Kiểm tra' not in thieu
    assert list(rows[0]) == T.ALL_COLUMNS and rows[0]['Ghi chú'] == 'x' and 'Tên chủ' not in rows[0]
    thieu2 = []
    tracker_io.load(_tracker(tmp_path), thieu2)
    assert thieu2 == []
    khoa = tracker_io.search_key({'Mã tờ-thửa': '1_1', 'Hồ sơ GCN/GT': 'AA 000123', 'Chủ sử dụng xác minh': 'Phạm Văn Sắc',
                                'Đơn ĐKĐĐ': 'CHUACOGIAY_01234_1_1'})
    assert all(x in khoa for x in ('1_1', 'pham van sac', 'aa 000123', 'chuacogiay_01234_1_1'))


# ---------- row_nhanh: đọc thẳng XML của sheet, phải giống hệt iter_rows(values_only=True) ----------
def _hai_cach(p, sheet=None):
    """(row_nhanh, iter_rows) của một sheet về cùng dạng [(kiểu, giá trị)…]: bỏ None cuối dòng, bỏ dòng trống."""
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    nhanh, cham = tracker_io.row_nhanh(wb, ws), [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()

    def gon(rows):
        out = []
        for r in rows:
            r = list(r)
            while r and r[-1] is None:
                r.pop()
            if r:
                out.append([(type(v).__name__, v) for v in r])
        return out
    return (None if nhanh is None else gon(nhanh)), gon(cham)


def _sua_zip(p, sua, chuoi_chung=()):
    """Ghi lại file xlsx với XML của sheet đầu = sua(XML cũ); chuoi_chung → thêm xl/sharedStrings.xml (dạng Excel ghi)."""
    import zipfile
    ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    with zipfile.ZipFile(p) as z:
        tep = {n: z.read(n) for n in z.namelist()}
    tep['xl/worksheets/sheet1.xml'] = sua(tep['xl/worksheets/sheet1.xml'].decode('utf-8')).encode('utf-8')
    if chuoi_chung:
        tep['xl/sharedStrings.xml'] = (f'<sst xmlns="{ns}">' + ''.join(f'<si><t>{s}</t></si>' for s in chuoi_chung) + '</sst>').encode('utf-8')
        tep['[Content_Types].xml'] = tep['[Content_Types].xml'].replace(
            b'</Types>', b'<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            b'spreadsheetml.sharedStrings+xml"/></Types>')
    with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, b in tep.items():
            z.writestr(n, b)


def _sheet_xml(than):
    return lambda _: ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/'
                      f'spreadsheetml/2006/main"><sheetData>{than}</sheetData></worksheet>')


def test_dong_nhanh_giong_iter_rows_file_openpyxl(tmp_path):
    """File openpyxl ghi (sổ, bảng rà soát): chuỗi nội tuyến có ký tự XML đặc biệt, xuống dòng, khoảng trắng hai đầu, dấu tổ hợp; số
    nguyên / thực / mũ; ngày, giờ, khoảng thời gian; đúng / sai; ô công thức; ô lỗi; dòng và cột bỏ trống."""
    from datetime import date, datetime, time, timedelta
    p = tmp_path / 'a.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(['Chữ', 'Số', 'Ngày', 'Khác'])
    ws.append(['Nguyễn Văn A & B <"x"> \'y\' &amp; &#10;', 12, date(2026, 11, 12), True])
    ws.append(['  đầu cuối  ', 3.5, datetime(2026, 1, 2, 3, 4, 5), False])
    ws.append(['dòng 1\ndòng 2\r\ndòng 3\ttab', 1e-7, time(8, 30), None])
    ws.append(['ạ', -4, timedelta(hours=30), '=1+1'])
    ws.append([])
    ws.cell(8, 3).value = 'cách dòng, cách cột'
    ws.cell(9, 1).value = ''
    ws.cell(9, 2).value = '00123'
    ws.cell(10, 1).value = '#N/A'
    ws.cell(10, 28).value = 'cột AB'
    wb.save(p)
    nhanh, cham = _hai_cach(p)
    assert nhanh is not None and nhanh == cham and len(nhanh) == 8
    so = _tracker(tmp_path)                                  # sổ Bước 2 ghi: sheet thửa và sheet xung đột đều đi đường nhanh
    for sheet in (T.TRACKER_SHEET, T.CONFLICT_SHEET):
        nhanh, cham = _hai_cach(so, sheet)
        assert nhanh is not None and nhanh == cham


def test_dong_nhanh_giong_iter_rows_file_excel(tmp_path):
    """Dạng Excel ghi: chuỗi dùng chung (t="s"), kết quả công thức chữ / số, đúng-sai, lỗi, ô chỉ có định dạng, cột không theo thứ tự
    (sheet không có <dimension>: iter_rows cắt dòng ở ô cuối trong file — D4 rơi), dòng trống tự đóng, spans, xuống dòng giữa các thẻ."""
    p = tmp_path / 'e.xlsx'
    openpyxl.Workbook().save(p)
    _sua_zip(p, _sheet_xml(
        '<row r="1" spans="1:4">\n  <c r="A1" t="s"><v>0</v></c>\n  <c r="B1" t="s"><v>1</v></c><c r="D1" s="0" t="s"><v>2</v></c>\n</row>\n'
        '<row r="2" spans="1:4"><c r="A2" t="s"><v>3</v></c><c r="B2"><v>42</v></c><c r="C2" t="b"><v>1</v></c>'
        '<c r="D2" t="str"><f>A2&amp;"x"</f><v>Tom &amp; Jerry &#x41;</v></c></row>'
        '<row r="4"><c r="A4" s="0"/><c r="B4"><f t="shared" ref="B4:B5" si="0">SUM(B2:B3)</f><v>42.5</v></c>'
        '<c r="D4" t="e"><v>#DIV/0!</v></c><c r="C4" t="inlineStr"><is><t xml:space="preserve"> a&#10;b </t></is></c></row>'
        '<row r="5"/><row r="6" ht="15"><c r="B6"><f t="shared" si="0"/><v>1E+3</v></c><c r="C6" t="inlineStr"><is><t/></is></c></row>'),
        chuoi_chung=['Mã tờ-thửa', 'Số', 'Ghi chú', 'Thửa &amp; tờ'])
    nhanh, cham = _hai_cach(p)
    assert nhanh is not None and nhanh == cham
    assert [v for _, v in nhanh[1]] == ['Thửa & tờ', 42, True, 'Tom & Jerry A'] and nhanh[2][2] == ('str', ' a\nb ')


@pytest.mark.parametrize('than', [
    '<row r="1"><c r="A1" t="inlineStr"><is><r><t>Mã </t></r><r><t>tờ-thửa</t></r></is></c></row>',      # chữ nhiều định dạng
    '<row r="1"><c r="A1" t="inlineStr">\n<is><t>Mã tờ-thửa</t></is>\n</c></row>',                      # khoảng trắng bên trong ô
    '<row r="1"><c r="A1" t="inlineStr"><is><t><![CDATA[Mã tờ-thửa]]></t></is></c></row>',              # CDATA
    '<row r="1"><c t="inlineStr"><is><t>Mã tờ-thửa</t></is></c></row>',                                 # ô không ghi tọa độ
    '<row r="1"><c r="A1" t="d"><v>2026-11-12T00:00:00</v></c></row>',                                  # ngày ISO
    '<row r="2"><c r="A2" t="inlineStr"><is><t>Mã tờ-thửa</t></is></c></row>',                          # sheet không bắt đầu từ dòng 1
])
def test_dong_nhanh_dang_la_tra_none(tmp_path, than):
    """Dạng ô / dòng ngoài mẫu → None (không đoán): load() đọc bằng iter_rows như trước."""
    p = tmp_path / 'la.xlsx'
    openpyxl.Workbook().save(p)
    _sua_zip(p, _sheet_xml(than))
    nhanh, cham = _hai_cach(p)
    assert nhanh is None and cham


def test_load_lui_ve_iter_rows_khi_so_co_dang_la(tmp_path):
    p = _tracker(tmp_path)
    mong, _ = tracker_io.load(p)
    _sua_zip(p, lambda x: x.replace('<is><t>1_1</t></is>', '<is><r><t>1_</t></r><r><t>1</t></r></is>', 1))
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    assert tracker_io.row_nhanh(wb, wb[T.TRACKER_SHEET]) is None
    wb.close()
    assert tracker_io.load(p)[0] == mong
