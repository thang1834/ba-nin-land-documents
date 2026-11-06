"""Bước 3 (scripts/3_generate_forms.py) trên máy: đơn mà lần chạy mới không tạo lại (thửa không còn đủ điều kiện, đổi tên chủ) dời
sang bieu_mau/_cu_<giờ>/, thư mục đơn chỉ còn đơn đúng với sổ theo dõi hiện tại. Chế độ kho: test_so_theo_doi_kho.py."""

import sys

import pandas as pd

import kho
from conftest import load_script

T = load_script('2_gcn_tracker.py')
DU = {'Xác minh chủ': 'Đã xác minh', 'Tình trạng cấp GCN': 'Chưa cấp', 'Loại đất': 'Đất ở', 'Mã loại đất': 'ODT', 'Diện tích': '100',
      'Địa chỉ thửa đất chi tiết': 'TDP X', 'Số tờ bản đồ': '1'}


def _so(path, *dong):
    """Sổ theo dõi xlsx (sheet THEO DÕI) với các thửa 1_1, 1_2… đủ điều kiện, sửa riêng từng dòng bằng dict trong dong."""
    rows = [{**{c: '' for c in T.ALL_COLUMNS}, **DU, 'Mã tờ-thửa': f'1_{i}', 'Số thứ tự thửa đất': str(i), **d}
            for i, d in enumerate(dong, 1)]
    with pd.ExcelWriter(path) as w:
        pd.DataFrame(rows, columns=T.ALL_COLUMNS).to_excel(w, sheet_name='THEO DÕI', index=False)


def _chay(monkeypatch, so, out):
    monkeypatch.setattr(sys, 'argv', ['3_generate_forms.py', '--tracker', str(so), '--out-dir', str(out), '--dot', 'p1'])
    load_script('3_generate_forms.py').main()


def _don(d):
    return sorted(f.name for f in d.glob('*.docx') if not f.name.startswith('~$'))


def test_don_khong_tao_lai_doi_sang_cu(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    _so(so, {'Chủ sử dụng xác minh': 'A'}, {'Chủ sử dụng xác minh': 'B'}, {'Chủ sử dụng xác minh': 'C'})
    _chay(monkeypatch, so, out)
    assert _don(out / 'dat_o') == ['Don_A_To1_Thua1.docx', 'Don_B_To1_Thua2.docx', 'Don_C_To1_Thua3.docx']
    assert not list(out.glob('_cu_*'))
    (out / 'dat_o' / '~$n_A_To1_Thua1.docx').write_bytes(b'')         # file khóa của Word đang mở đơn: để nguyên
    _so(so, {'Chủ sử dụng xác minh': 'A'}, {'Chủ sử dụng xác minh': 'B', 'Xác minh chủ': 'Chưa xác minh'},
        {'Chủ sử dụng xác minh': 'C2'})                                 # 1_2 bỏ xác minh, 1_3 đổi tên chủ
    capsys.readouterr()
    _chay(monkeypatch, so, out)
    assert _don(out / 'dat_o') == ['Don_A_To1_Thua1.docx', 'Don_C2_To1_Thua3.docx']
    cu = list(out.glob('_cu_*'))
    assert len(cu) == 1 and _don(cu[0] / 'dat_o') == ['Don_B_To1_Thua2.docx', 'Don_C_To1_Thua3.docx']
    assert (out / 'dat_o' / '~$n_A_To1_Thua1.docx').exists()
    assert '2 đơn cũ không tạo lại lần này' in capsys.readouterr().out
    _chay(monkeypatch, so, out)                                        # sổ không đổi: không dời gì thêm
    assert len(list(out.glob('_cu_*'))) == 1 and _don(out / 'dat_o') == ['Don_A_To1_Thua1.docx', 'Don_C2_To1_Thua3.docx']


def test_don_de_trong_phan_nguoi(tmp_path, monkeypatch):
    """Người dùng chốt 06/11/2026: sổ không còn Số CCCD / Địa chỉ thường trú / Điện thoại / Đồng sử dụng / Thời điểm / Nguồn gốc /
    Thời hạn → đơn vẫn tạo khi đã xác minh chủ + chưa cấp; tên chủ và thửa in sẵn, CCCD / địa chỉ / điện thoại là dòng chấm."""
    from docx import Document
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    _so(so, {'Chủ sử dụng xác minh': 'Nguyễn Văn A'})
    _chay(monkeypatch, so, out)
    assert _don(out / 'dat_o') == ['Don_Nguyễn_Văn_A_To1_Thua1.docx']
    b3 = load_script('3_generate_forms.py')
    chu = '\n'.join(p.text for p in Document(out / 'dat_o' / 'Don_Nguyễn_Văn_A_To1_Thua1.docx').paragraphs)
    assert 'NGUYỄN VĂN A' in chu and f'CCCD {b3.CHO_VIET_TAY}' in chu and f'Địa chỉ (4): {b3.CHO_VIET_TAY}' in chu
    assert '{{' not in chu
    assert b3.eligibility({**DU, 'Chủ sử dụng xác minh': 'A', 'Số thứ tự thửa đất': '1', 'Loại đất': 'Đất ở'}) == ''
