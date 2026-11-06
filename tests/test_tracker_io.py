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
    assert list(hm) == T.ALL_COLUMNS and not set(T.COT_DA_BO) & set(hm)
    assert len(ws.data_validations.dataValidation) == len(T.DROPDOWNS) and ws.freeze_panes == 'C2'
    assert T.CONFLICT_SHEET in openpyxl.load_workbook(p).sheetnames
    # Bước 3 đọc được dòng đủ điều kiện
    df = pd.read_excel(p, sheet_name=T.TRACKER_SHEET, dtype=str)
    assert df.loc[0, 'Chủ sử dụng xác minh'] == 'Nguyễn Văn A'


def test_merge_theo_tdp(tmp_path):
    """Sổ dùng chung cả xã, mỗi lần chạy một đợt (một TDP): dòng TDP khác không bị ghi "không còn trong nguồn";
    dòng cũ chưa có TDP được điền từ nguồn."""
    def _src(rows, tdp):
        return pd.DataFrame([{'Mã tờ-thửa': k, 'TDP': tdp, 'Loại đất': 'Đất ở', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': i, 'Mã loại đất': 'ODT',
                              'Diện tích': 100.0, 'Thông tin chủ': 'A',
                              'Địa chỉ thửa đất chi tiết': 'X', 'Sheet nguồn': 'Đất ở - Có chủ'} for i, k in enumerate(rows, 1)])
    p = tmp_path / 'THEO_DOI_GCN.xlsx'
    df, c, _, _ = T.merge(_src(['1_1', '1_2'], 'A'), None)
    T.write_tracker(df, c, p)
    df, c, n_moi, n_cu = T.merge(_src(['2_1', '2_2'], 'B'), T.read_existing(p))
    assert c == [] and n_moi == 2 and n_cu == 2                               # dòng TDP A không bị coi là mất nguồn
    assert sorted(zip(df['Mã tờ-thửa'], df['TDP'])) == [('1_1', 'A'), ('1_2', 'A'), ('2_1', 'B'), ('2_2', 'B')]
    T.write_tracker(df, c, p)
    df, c, _, _ = T.merge(_src(['1_1'], 'A'), T.read_existing(p))              # chạy lại A thiếu 1_2 → chỉ 1_2 bị báo
    assert [x['Mã tờ-thửa'] for x in c] == ['1_2']
    # sổ cũ chưa có TDP (cột trống) → điền từ nguồn, không báo gì
    src0 = _src(['3_1'], '').drop(columns=['TDP'])
    df, c, _, _ = T.merge(src0.assign(TDP=''), None)
    p2 = tmp_path / 'cu.xlsx'
    T.write_tracker(df, c, p2)
    df, c, _, _ = T.merge(_src(['3_1'], 'C'), T.read_existing(p2))
    assert c == [] and list(df['TDP']) == ['C']


def test_merge_so_nguon_bo_qua_dau_to_hop(tmp_path):
    """Nguồn gõ tên bằng dấu tổ hợp (chữ rời + dấu, NFD — 4 ô ở file Cẩm Lý 28/10/2026) còn sổ giữ dấu gộp (NFC) → không phải
    đổi nguồn, sổ giữ nguyên giá trị đang có; tên khác thật vẫn báo."""
    import unicodedata

    def _src(chu):
        return pd.DataFrame([{'Mã tờ-thửa': '1_1', 'TDP': 'A', 'Loại đất': 'Đất ở', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 1,
                              'Mã loại đất': 'ODT', 'Diện tích': 100.0, 'Thông tin chủ': chu, 'Địa chỉ thửa đất chi tiết': 'X', 'Sheet nguồn': 'Đất ở - Có chủ'}])
    nfc = 'Phạm Văn Sắc'
    nfd = unicodedata.normalize('NFD', nfc)
    assert nfd != nfc and T.chuan_so(nfd) == nfc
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
    src, dien = T.read_source(nguon), T.read_dien(nguon)
    assert list(dien['Mã tờ-thửa']) == ['9_9']
    df, c, n_moi, n_cu = T.merge(src, T.read_existing(so), dien)
    out = capsys.readouterr().out
    assert 'Sổ cấu trúc cũ: bỏ 14 cột' in out and 'Số CCCD 3' in out and 'Điền 12 ô còn trống' in out, out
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
    khoa = tracker_io.khoa_tim({'Mã tờ-thửa': '1_1', 'Hồ sơ GCN/GT': 'AA 000123', 'Chủ sử dụng xác minh': 'Phạm Văn Sắc',
                                'Đơn ĐKĐĐ': 'CHUACOGIAY_01234_1_1'})
    assert all(x in khoa for x in ('1_1', 'pham van sac', 'aa 000123', 'chuacogiay_01234_1_1'))
