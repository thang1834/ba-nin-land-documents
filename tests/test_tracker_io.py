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
        {'Mã tờ-thửa': '1_1', 'Loại đất': 'Đất ở', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 1, 'Mã loại đất': 'ODT', 'Tên loại đất': 'Đất ở tại đô thị',
         'Diện tích': 100.0, 'Tên chủ': 'Nguyễn Văn A', 'Thông tin chủ': 'Nguyễn Văn A', 'Địa chỉ thửa đất chi tiết': 'TDP X', 'Sheet nguồn': 'Đất ở - Có chủ'},
        {'Mã tờ-thửa': '1_2', 'Loại đất': 'Đất nông nghiệp', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 2, 'Mã loại đất': 'LUC', 'Tên loại đất': 'Đất chuyên trồng lúa',
         'Diện tích': 200.0, 'Tên chủ': '', 'Thông tin chủ': '', 'Địa chỉ thửa đất chi tiết': 'TDP X', 'Sheet nguồn': 'NN - Chưa có chủ'},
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
    edited[0].update({'Xác minh chủ': 'Đã xác minh', 'Chủ sử dụng xác minh': 'Nguyễn Văn A', 'Số CCCD': '012345678901',
                      'Địa chỉ thường trú': 'TDP X', 'Tình trạng cấp GCN': 'Chưa cấp', 'Đồng sử dụng': 'Không', 'Đã thu GCN': 'Không áp dụng'})
    changes = tracker_io.diff(rows, edited)
    assert set(changes) == {'1_1'} and changes['1_1']['Số CCCD'] == '012345678901'
    assert tracker_io.validate({'1_1': {'Loại đất': 'x'}}) and tracker_io.validate({'1_1': {'Đồng sử dụng': 'Có lẽ'}})
    with pytest.raises(ValueError):
        tracker_io.apply_changes(p, {'1_1': {'Đồng sử dụng': 'Có lẽ'}}, backup_dir=tmp_path / 'bk')
    with pytest.raises(KeyError):
        tracker_io.apply_changes(p, {'9_9': {'Ghi chú': 'x'}}, backup_dir=tmp_path / 'bk')
    assert tracker_io.apply_changes(p, changes, backup_dir=tmp_path / 'bk') == 1
    assert list((tmp_path / 'bk').glob('THEO_DOI_GCN_*.xlsx'))

    rows2, mtime2 = tracker_io.load(p)
    assert mtime2 >= mtime and rows2[0]['Số CCCD'] == '012345678901' and rows2[0]['Xác minh chủ'] == 'Đã xác minh' and rows2[0]['Kiểm tra'] == ''
    # Quy tắc kiểm tra tính lại: chưa cấp mà chưa đánh Không áp dụng
    rows2[1].update({'Tình trạng cấp GCN': 'Chưa cấp'})
    assert tracker_io.check_rules(rows2[1]).startswith('Chưa cấp GCN')
    ws = openpyxl.load_workbook(p)[T.TRACKER_SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    assert str(ws.cell(2, hm['Kiểm tra']).value).startswith('=IF(') and ws.cell(2, hm['Số CCCD']).number_format == '@'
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
                              'Tên loại đất': 'Đất ở tại đô thị', 'Diện tích': 100.0, 'Tên chủ': 'A', 'Thông tin chủ': 'A',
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
                              'Mã loại đất': 'ODT', 'Tên loại đất': 'Đất ở tại đô thị', 'Diện tích': 100.0, 'Tên chủ': '',
                              'Thông tin chủ': chu, 'Địa chỉ thửa đất chi tiết': 'X', 'Sheet nguồn': 'Đất ở - Có chủ'}])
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
