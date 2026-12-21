"""Kiểm tra khô sheet TDP trước import/ánh xạ Drive (#1079) — dữ liệu giả, khuôn như file Thiết Sơn."""

import json

import openpyxl
import pytest

from trung_tam.kiem_tra_sheet_tdp import validate_sheet

HEADERS = ['STT', 'Tờ thửa', 'Trạng thái', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất',
           'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết',
           'Diện tích (m²)', 'Mã loại đất', 'Mã GCN', 'TDP cũ', 'Ghi chú', 'In lại']
CATALOG_VALUES = ['đã thu đơn', 'đã scan gcn', 'đã thu hồi', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu',
            'đã in', 'chưa in']


def _row(sheet, parcel, owner='Chủ Giả', status='', reprint='', area=100.0):
    return [None, f'{sheet}_{parcel}', status, 'Việt Yên', 'Minh Đức', sheet, parcel, sheet - 225, parcel, owner,
            'Thôn Giả', area, 'LUC', '', 'Chùa', '', reprint]


def _make_file(tmp_path, source_rows, detail_rows=None, catalog_values=CATALOG_VALUES):
    """Workbook khuôn TDP: nguồn vào Đất NN, Chi tiết lookup công thức (trừ khi truyền detail_rows riêng)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Tổng hợp'
    ws.append(['TỔNG HỢP'])
    ws.append([])
    ws.append(['TDP cũ', 'Số chủ', 'Tổng thửa'])
    ws.append(['Chùa', 1, len(source_rows)])
    ws.append(['Cộng', 1, len(source_rows)])
    for name in ('Chi tiết', 'Đất ở', 'Đất NN'):
        w = wb.create_sheet(name)
        w.append([''] * len(HEADERS))
        w.append(HEADERS)
    wb['Đất NN'].append(['TDP CŨ: CHÙA'])
    for row in source_rows:
        wb['Đất NN'].append(row)
    if detail_rows is None:
        detail_rows = []
        for i, row in enumerate(source_rows, start=4):
            detail = list(row)
            detail[1] = f'=F{i}&"_"&G{i}'
            detail[2] = f"='Đất NN'!C{i}"
            detail[15] = f"='Đất NN'!P{i}"
            detail[16] = f"='Đất NN'!Q{i}"
            detail_rows.append(detail)
    wb['Chi tiết'].append(['TDP CŨ: CHÙA'])
    for row in detail_rows:
        wb['Chi tiết'].append(row)
    wb['Chi tiết'].auto_filter.ref = f'A2:Q{3 + len(detail_rows)}'
    dm = wb.create_sheet('Danh mục')
    for v in catalog_values:
        dm.append([v])
    p = tmp_path / 'TDP_Gia.xlsx'
    wb.save(p)
    return p


def test_valid_file_passes_with_correct_counts(tmp_path):
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2, owner=''), _row(329, 3)])
    report = validate_sheet(p, tdp='Mỏ Thổ', expected_total=3, expected_per_sheet={'328': 2, '329': 1})
    assert report['ok'] and report['loi'] == []
    assert report['thong_ke']['theo_to'] == {'328': 2, '329': 1}
    assert report['thong_ke']['anh_xa_drive'] == 'TDP Mỏ Thổ'
    assert [detail['loai'] for detail in report['canh_bao']] == ['chu_trong']     # chủ trống chỉ cảnh báo, giữ trống


def test_catches_real_thiet_son_style_errors(tmp_path):
    """Chi tiết thiếu thửa + lệch chủ + Danh mục thiếu 'đất đấu thầu' + filter thừa (file thật 15/12/2026)."""
    source_rows = [_row(328, 9, owner='Chủ Nguồn'), _row(329, 3, owner='')]
    detail_rows = [list(source_rows[0])]
    detail_rows[0][1], detail_rows[0][2], detail_rows[0][15], detail_rows[0][16] = '=F4&"_"&G4', "='Đất NN'!C4", "='Đất NN'!P4", "='Đất NN'!Q4"
    detail_rows[0][9] = ''                                             # chủ bị mất ở Chi tiết
    p = _make_file(tmp_path, source_rows, detail_rows=detail_rows, catalog_values=[v for v in CATALOG_VALUES if v != 'đất đấu thầu'])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết'].auto_filter.ref = 'A2:Q1074'
    wb.save(p)
    report = validate_sheet(p, tdp='Thiết Sơn', expected_total=2, expected_per_sheet={'328': 1, '329': 1})
    assert not report['ok']
    errors = {x['loai']: x for x in report['loi']}
    assert errors['thieu_o_chi_tiet']['ma'] == ['329_3']
    assert errors['lech_chi_tiet_nguon'] == {'loai': 'lech_chi_tiet_nguon', 'cot': 'Thông tin chủ',
                                          'so': 1, 'ma': ['328_9']}
    assert errors['danh_muc_thieu']['gia_tri'] == ['đất đấu thầu']
    assert {detail['loai'] for detail in report['canh_bao']} == {'filter_thua', 'chu_trong', 'chua_anh_xa_drive'}
    assert report['thong_ke']['anh_xa_drive'] is None                   # chưa ánh xạ: không đoán file khác


def test_duplicate_codes_off_catalog_and_direct_typing(tmp_path):
    source_rows = [_row(328, 1, status='trạng thái lạ'), _row(328, 1), _row(328, 2, area=0)]
    detail_rows = [list(source_rows[0]), list(source_rows[2])]
    detail_rows[0][2] = 'đã thu đơn'                                   # gõ trực tiếp vào cột lookup Chi tiết
    p = _make_file(tmp_path, source_rows, detail_rows=detail_rows)
    report = validate_sheet(p, expected_total=99, expected_per_sheet={'328': 5})
    kinds = {x['loai'] for x in report['loi']}
    assert {'ma_trung', 'ngoai_danh_muc', 'dien_tich_hong', 'chi_tiet_go_truc_tiep',
            'tong_lech_ky_vong', 'to_lech_ky_vong'} <= kinds
    assert not report['ok']


def test_missing_sheet_and_columns(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = 'Chi tiết'
    wb.active.append([])
    wb.active.append(['STT'])
    p = tmp_path / 'hong.xlsx'
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    assert {'thieu_sheet', 'thieu_cot'} <= {x['loai'] for x in report['loi']}


def test_cli_exit_codes_and_json_report(tmp_path, capsys):
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, 1)])
    report_path = tmp_path / 'bao-cao.json'
    assert main([str(p), '--tdp', 'Thiết Sơn', '--tong-ky-vong', '1', '--ky-vong-to', '328=1',
                 '--bao-cao', str(report_path)]) == 0
    assert 'DRY-RUN' in capsys.readouterr().out
    report = json.loads(report_path.read_text(encoding='utf-8'))
    assert report['ok'] and report['thong_ke']['tdp'] == 'Thiết Sơn'
    assert main([str(p), '--tong-ky-vong', '227']) == 1             # lệch kỳ vọng → mã thoát 1
    with pytest.raises(SystemExit):
        main([str(p), '--ky-vong-to', '328-112'])                   # sai dạng tờ=số
