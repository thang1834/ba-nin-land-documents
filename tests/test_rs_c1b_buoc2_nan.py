"""Rà soát C1b — T8-101 / T1-104: Bước 2 (scripts/2_gcn_tracker.read_source) lọc dòng thiếu Mã tờ-thửa bằng chuỗi 'nan' — pandas 3
astype(str) giữ NaN nên dòng không khóa (Bước 1 "Thiếu khóa (giữ để rà soát)", dòng Tổng gõ tay) lọt vào sổ theo dõi và bị báo "khóa
lặp" giả. Chép từ bộ test tái lập của đợt rà soát (test_rs_t8a_tracker_nan.py, test_rs_t1a_so_theo_doi.py), giữ ID trong tên hàm;
`test_control_*` xanh trước và sau khi sửa. Chỉ dữ liệu giả."""

import sys
import warnings

import openpyxl
import pandas as pd

from conftest import load_script

T = load_script('2_gcn_tracker.py')
COT = [c for c in T.SOURCE_COLUMNS if c not in ('Loại đất', 'Sheet nguồn')]      # hai cột này read_source tự thêm theo sheet
DU = {'Mã loại đất': 'ODT', 'Tên loại đất': 'Đất ở tại đô thị', 'Diện tích': 100, 'Địa chỉ thửa đất chi tiết': 'TDP X', 'TDP': 'X'}
DONG = [
    {**DU, 'Mã tờ-thửa': '1_1', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': 1, 'Tên chủ': 'Nguyễn Văn Giả', 'Thông tin chủ': 'Nguyễn Văn Giả'},
    {**DU, 'Mã tờ-thửa': '', 'Số tờ bản đồ': 1, 'Số thứ tự thửa đất': None, 'Tên chủ': 'Trần Thị Giả', 'Thông tin chủ': 'Trần Thị Giả'},
    {**DU, 'Mã tờ-thửa': None, 'Số tờ bản đồ': None, 'Số thứ tự thửa đất': 5, 'Tên chủ': 'Lê Văn Giả', 'Thông tin chủ': 'Lê Văn Giả'},
]


def _nguon(path, rows=DONG):
    """PHAN_LOAI_DAT.xlsx giả: sheet 'Đất ở - Có chủ' tiêu đề 2 dòng (Bước 1 ghi dòng tên sheet rồi dòng cột; read_source header=1).
    Dòng 2 và 3 thiếu tờ hoặc thửa nên Mã tờ-thửa trống đúng như get_plot_key của Bước 1."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đất ở - Có chủ'
    ws.append(['ĐẤT Ở - CÓ CHỦ'] + [None] * (len(COT) - 1))
    ws.append(COT)
    for r in rows:
        ws.append([r.get(c) for c in COT])
    wb.save(path)
    return path


def test_read_source_bo_dong_thieu_ma_to_thua(tmp_path, capsys):
    """T8-101: hành vi đúng (như pandas 2): read_source chỉ trả dòng có khóa ('1_1'), không in '⚠ … khóa lặp'; báo số dòng bị bỏ.
    pandas 3: hai dòng khóa NaN đi qua bộ lọc, duplicated() coi NaN == NaN → báo 'khóa lặp', giữ dòng NaN đầu."""
    src = T.read_source(_nguon(tmp_path / 'PHAN_LOAI_DAT.xlsx'))
    out = capsys.readouterr().out
    khoa = [None if pd.isna(k) else k for k in src['Mã tờ-thửa']]
    assert khoa == ['1_1'] and 'khóa lặp' not in out, f'khóa trong nguồn sau lọc: {khoa}; log: {out.strip()!r}'
    assert 'Bỏ 2 dòng thiếu Mã tờ-thửa' in out, out


def test_so_theo_doi_khong_co_dong_trong_khoa(tmp_path, monkeypatch, capsys):
    """T8-101 (đầu-cuối): chạy Bước 2 trên máy với nguồn trên → sổ THEO_DOI_GCN.xlsx không được có dòng trống Mã tờ-thửa."""
    import kho
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    nguon, so = _nguon(tmp_path / 'PHAN_LOAI_DAT.xlsx'), tmp_path / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
    monkeypatch.setattr(sys, 'argv', ['2_gcn_tracker.py', '--input', str(nguon), '--tracker', str(so)])
    T.main()
    ws = openpyxl.load_workbook(so, read_only=True)[T.TRACKER_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    c = rows[0].index('Mã tờ-thửa')
    khoa = [r[c] for r in rows[1:] if any(v not in (None, '') for v in r)]
    assert all(k not in (None, '') for k in khoa), f'sổ có dòng không khóa: {khoa}'
    assert khoa == ['1_1']


def test_control_gia_dinh_pandas2_infer_string_tat(tmp_path, capsys):
    """CONTROL: cùng mã, tắt future.infer_string (ngữ nghĩa pandas 2: astype(str) → 'nan') thì bộ lọc loại đúng hai dòng thiếu khóa
    và không báo khóa lặp."""
    p = _nguon(tmp_path / 'PHAN_LOAI_DAT.xlsx')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        with pd.option_context('future.infer_string', False):
            src = T.read_source(p)
    assert list(src['Mã tờ-thửa']) == ['1_1'] and 'khóa lặp' not in capsys.readouterr().out


def test_t1_104_nguon_thieu_ma_to_thua_lot_vao_so(tmp_path):
    """T1-104: dòng không có Mã tờ-thửa (dòng Tổng cuối sheet, dòng gõ tay thiếu mã) lọt qua bộ lọc `.ne('nan')` trên pandas 3.
    ĐÚNG mong đợi: chỉ còn các dòng có mã."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đất ở - Có chủ'
    ws.append(['ĐẤT Ở - CÓ CHỦ'])
    ws.append(['Mã tờ-thửa', 'TDP', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Mã loại đất', 'Tên loại đất', 'Diện tích', 'Tên chủ',
               'Thông tin chủ', 'Địa chỉ thửa đất chi tiết'])
    ws.append(['1_1', 'X', 1, 1, 'ODT', 'Đất ở tại đô thị', 100.0, 'Nguyễn Văn A', 'Nguyễn Văn A', 'TDP X'])
    ws.append([None, 'X', None, None, None, None, 100.0, 'Tổng', None, None])
    wb.save(tmp_path / 'PHAN_LOAI_DAT.xlsx')
    src = T.read_source(tmp_path / 'PHAN_LOAI_DAT.xlsx')
    assert list(src['Mã tờ-thửa']) == ['1_1'], f'khóa trống lọt vào nguồn: {list(src["Mã tờ-thửa"])}'
