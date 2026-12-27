"""Sync form status from the database to the TDP sheets (D2): scripts/dong_bo_trang_thai_don.py.

Fake data only. Safety focus: never write the detail sheet, an empty database value never clears the
sheet status, the database wins on conflict (Walter, 15/12/2026) while the plan still marks overwritten
cells, and the real write backs up, stops if a cell changed since the dry-run, and verifies afterwards.
"""

import hashlib
import json

import dong_bo_trang_thai_don as DB
import openpyxl
import pytest

HEADER_16 = ['STT', 'Tờ thửa', 'Trạng thái', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất',
             'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Địa chỉ', 'Diện tích', 'Mã loại đất',
             'Mã GCN', 'Ghi chú', 'In lại']                       # Mo Tho: reprint column P
HEADER_17 = HEADER_16[:-2] + ['TDP cũ', 'Ghi chú', 'In lại']     # other TDPs: reprint column Q


def _row(sheet_no, parcel_no, status='', reprint='', columns=16):
    r = [None] * columns
    r[1], r[2], r[5], r[6] = f'{sheet_no}_{parcel_no}', status or None, sheet_no, parcel_no
    r[columns - 1] = reprint or None
    return r


def _make_tdp_file(tmp_path, sheets, header=HEADER_16, name='tdp.xlsx'):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for sheet_name, rows in sheets.items():
        ws = wb.create_sheet(sheet_name)
        ws.append([None] * len(header))
        ws.append(header)
        for r in rows:
            ws.append(r)
    path = tmp_path / name
    wb.save(path)
    return path


def _plan(tmp_path, db_side, sheets, baseline=None, header=HEADER_16, tdp='Mỏ Thổ'):
    path = _make_tdp_file(tmp_path, sheets, header)
    return DB.lap_ke_hoach(db_side, {tdp: DB.doc_sheet_tdp(path)}, baseline,
                           file_tdp={tdp: {'drive_id': 'local', 'ten_file': 'test'}})


def test_writes_into_empty_sheet_cell_without_baseline(tmp_path):
    report = _plan(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã kiểm, chưa ký', 'In lại': 'chưa in'}},
                   {'Đất NN': [_row(251, 10)]})
    assert [(x['sheet'], x['dia_chi'], x['cot'], x['phia_csdl']) for x in report['se_ghi']] == [
        ('Đất NN', 'C3', 'Trạng thái', 'đã kiểm, chưa ký'), ('Đất NN', 'P3', 'In lại', 'chưa in')]
    assert report['bo_qua'] == [] and report['moc_de_xuat']['o']['Mỏ Thổ|251_10|Trạng thái'] == 'đã kiểm, chưa ký'


def test_reprint_column_follows_header_not_fixed_letter(tmp_path):
    report = _plan(tmp_path, {('Ngân Xuân', '1_2'): {'In lại': 'đã in'}},
                   {'Đất ở': [_row(1, 2, columns=17)]}, header=HEADER_17, tdp='Ngân Xuân')
    assert [x['dia_chi'] for x in report['se_ghi']] == ['Q3']


def test_without_baseline_db_wins_over_existing_value(tmp_path):
    report = _plan(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Đất NN': [_row(251, 10, status='đã thu hồi')]})
    assert [(x['tren_sheet'], x['phia_csdl'], x['xung_dot']) for x in report['se_ghi']] == [
        ('đã thu hồi', 'đã thu đơn', 'chua_co_moc')] and report['bo_qua'] == []


def test_empty_db_value_does_not_clear_sheet_status(tmp_path):
    report = _plan(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': '', 'In lại': ''}},
                   {'Đất NN': [_row(251, 10, status='đã thu đơn', reprint='đã in')]})
    assert report['se_ghi'] == [] and [x['loai'] for x in report['bo_qua']] == ['chua_danh_dau', 'chua_danh_dau']


def test_with_baseline_can_overwrite_and_clear(tmp_path):
    baseline = {'o': {'Mỏ Thổ|251_10|Trạng thái': 'đã kiểm, chưa ký', 'Mỏ Thổ|251_11|Trạng thái': 'bán'}}
    report = _plan(tmp_path,
                   {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'},
                    ('Mỏ Thổ', '251_11'): {'Trạng thái đơn': ''}},
                   {'Đất NN': [_row(251, 10, status='đã kiểm, chưa ký'), _row(251, 11, status='bán')]},
                   baseline=baseline)
    assert [(x['ma'], x['phia_csdl']) for x in report['se_ghi']] == [('251_10', 'đã thu đơn'), ('251_11', '')]


def test_manual_edit_after_baseline_db_still_wins(tmp_path):
    baseline = {'o': {'Mỏ Thổ|251_10|Trạng thái': 'đã kiểm, chưa ký'}}
    report = _plan(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Đất NN': [_row(251, 10, status='bán')]}, baseline=baseline)
    assert [(x['tren_sheet'], x['phia_csdl'], x['xung_dot']) for x in report['se_ghi']] == [
        ('bán', 'đã thu đơn', 'sua_tay_sau_moc')]
    assert report['moc_de_xuat']['o']['Mỏ Thổ|251_10|Trạng thái'] == 'đã thu đơn'


def test_clearing_after_manual_edit_does_not_overwrite(tmp_path):
    baseline = {'o': {'Mỏ Thổ|251_10|Trạng thái': 'đã kiểm, chưa ký'}}
    report = _plan(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': ''}},
                   {'Đất NN': [_row(251, 10, status='bán')]}, baseline=baseline)
    assert report['se_ghi'] == [] and [x['loai'] for x in report['bo_qua']] == ['xung_dot_xoa_trang']


def test_equal_values_seed_baseline(tmp_path):
    report = _plan(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đất đấu thầu'}},
                   {'Đất NN': [_row(251, 10, status='đất đấu thầu')]})
    assert report['se_ghi'] == [] and report['giong_nhau'] == 1
    assert report['moc_de_xuat']['o'] == {'Mỏ Thổ|251_10|Trạng thái': 'đất đấu thầu'}


def test_never_writes_detail_or_duplicate_sheets(tmp_path):
    # Parcel only on the detail / duplicate / removed sheets counts as not found on a source sheet.
    report = _plan(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Chi tiết': [_row(251, 10)], 'Đất NN trừ tờ 126': [_row(251, 10)],
                    'Đã loại bỏ': [_row(251, 10)], 'Đất NN': [_row(252, 1)]})
    assert report['se_ghi'] == [] and [x['loai'] for x in report['bo_qua']] == ['khong_thay_tren_sheet']


def test_duplicate_source_row_is_skipped(tmp_path):
    report = _plan(tmp_path, {('Như Thiết', '336_1'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Đất NN': [_row(336, 1, columns=17)], 'Đất khác': [_row(336, 1, columns=17)]},
                   header=HEADER_17, tdp='Như Thiết')
    assert report['se_ghi'] == [] and [x['loai'] for x in report['bo_qua']] == ['trung_dong_nguon']


def test_other_land_sheet_is_a_source(tmp_path):
    report = _plan(tmp_path, {('Như Thiết', '336_1'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Đất khác': [_row(336, 1, columns=17)]}, header=HEADER_17, tdp='Như Thiết')
    assert [x['sheet'] for x in report['se_ghi']] == ['Đất khác']


def test_unknown_value_and_formula_cell_are_skipped(tmp_path):
    path = _make_tdp_file(tmp_path, {'Đất NN': [_row(251, 10), _row(251, 11)]})
    wb = openpyxl.load_workbook(path)
    wb['Đất NN']['C4'] = '=Danh_muc'  # formula cell on a source sheet: never overwrite
    wb.save(path)
    report = DB.lap_ke_hoach({('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã ký rồi'},
                          ('Mỏ Thổ', '251_11'): {'Trạng thái đơn': 'đã thu đơn'}},
                         {'Mỏ Thổ': DB.doc_sheet_tdp(path)},
                         file_tdp={'Mỏ Thổ': {'drive_id': 'local', 'ten_file': 'test'}})
    assert report['se_ghi'] == [] and [x['loai'] for x in report['bo_qua']] == ['gia_tri_la', 'o_cong_thuc']


def test_tdp_without_file_and_unknown_tdp():
    report = DB.lap_ke_hoach({('Đức Liễn', '342_1'): {'Trạng thái đơn': 'đã thu đơn'},
                          ('', '251_10'): {'Trạng thái đơn': 'đã thu đơn'},
                          ('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}}, {})
    assert [x['loai'] for x in report['bo_qua']] == ['khong_ro_tdp', 'tdp_chua_co_file', 'tdp_chua_co_file']


def test_read_journal_takes_latest_and_drops_form_note(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'NHAT KY'
    ws.append(['Thời điểm', 'Máy', 'TDP', 'Phiên', 'Sheet', 'Mã tờ-thửa', 'Cột', 'Cũ', 'Mới'])
    ws.append(['2026-12-14 10:00:00', 'Máy chủ trung tâm', 'Mỏ Thổ', '', 'Đất NN', '251_10', 'Trạng thái đơn', '', 'đã kiểm, chưa ký'])
    ws.append(['2026-12-14 11:00:00', 'Máy chủ trung tâm', 'Mỏ Thổ', '', 'Đất NN', '251_10', 'Ghi chú đơn', '', 'sai tên'])
    ws.append(['2026-12-14 09:00:00', 'Máy chủ trung tâm', 'Mỏ Thổ', '', 'Đất NN', '251_10', 'Trạng thái đơn', '', 'bán'])
    ws.append(['2026-12-14 12:00:00', 'Máy chủ trung tâm', 'Mỏ Thổ', '', 'Đất NN', '251_10', 'In lại', '', 'chưa in'])
    path = tmp_path / 'nhat_ky.xlsx'
    wb.save(path)
    assert DB.doc_nhat_ky(path) == {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã kiểm, chưa ký', 'In lại': 'chưa in'}}


def test_read_server_json(tmp_path):
    path = tmp_path / 'quy_chu_sua.json'
    path.write_text(json.dumps([{'ma': '251_10', 'gia_tri': {'TDP': 'Ngân Xuân', 'Trạng thái đơn': 'bán',
                                                           'Ghi chú đơn': 'x', 'Tên chủ': 'y'}}]), encoding='utf-8')
    assert DB.doc_json_may_chu(path) == {('Ngân Xuân', '251_10'): {'Trạng thái đơn': 'bán', 'Tên chủ': 'y'}}  # owner name synced since 19/12


def test_cli_dry_run_leaves_file_and_writes_report(tmp_path, capsys):
    tdp_file = _make_tdp_file(tmp_path, {'Đất NN': [_row(251, 10)]})
    before = hashlib.sha256(tdp_file.read_bytes()).hexdigest()
    json_path = tmp_path / 'csdl.json'
    json_path.write_text(json.dumps([{'ma': '251_10', 'gia_tri': {'TDP': 'Ngân Xuân', 'Trạng thái đơn': 'đã thu đơn'}}]),
                  encoding='utf-8')
    report_path = tmp_path / 'bao_cao.json'
    exit_code = DB.main(['--json-may-chu', str(json_path), '--tep', f'Ngân Xuân={tdp_file}', '--bao-cao', str(report_path)])
    assert exit_code == 0 and 'DRY-RUN' in capsys.readouterr().out
    assert hashlib.sha256(tdp_file.read_bytes()).hexdigest() == before
    assert json.loads(report_path.read_text(encoding='utf-8'))['se_ghi'][0]['dia_chi'] == 'C3'


def test_cli_skips_exit_3_and_lists_files(tmp_path, capsys):
    assert DB.main(['--liet-ke-file']) == 0
    out = capsys.readouterr().out
    assert 'Ngân Xuân' in out and 'Như Thiết' in out and 'Mỏ Thổ' not in out and 'Đức Liễn' not in out
    tdp_file = _make_tdp_file(tmp_path, {'Đất NN': [_row(251, 10, status='bán')]})
    json_path = tmp_path / 'csdl.json'
    json_path.write_text(json.dumps([{'ma': '251_99', 'gia_tri': {'TDP': 'Ngân Xuân', 'Trạng thái đơn': 'đã thu đơn'}}]),
                  encoding='utf-8')
    assert DB.main(['--json-may-chu', str(json_path), '--tep', f'Ngân Xuân={tdp_file}']) == 3


@pytest.mark.parametrize('tdp', ['Ngân Xuân', 'Minh Đức', 'Dục Quang', 'Như Thiết'])
def test_default_mapping_covers_four_tdps(tdp):
    assert DB.DEFAULT_TDP_FILES[tdp]['drive_id']


def test_mo_tho_khong_anh_xa_file_cua_walter():
    # Walter 26/12/2026: file Drive TDP Mỏ Thổ là của anh, hệ thống không ghi vào nữa
    assert 'Mỏ Thổ' not in DB.DEFAULT_TDP_FILES


def test_write_backs_up_writes_and_verifies(tmp_path):
    tdp_file = _make_tdp_file(tmp_path, {'Đất NN': [_row(251, 10, status='bán'), _row(251, 11)]})
    report = DB.lap_ke_hoach({('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                         {'Mỏ Thổ': DB.doc_sheet_tdp(tdp_file)},
                         file_tdp={'Mỏ Thổ': {'drive_id': 'local', 'ten_file': 'test'}})
    result = DB.ghi_that(tdp_file, report['se_ghi'], tmp_path / 'sao-luu')
    assert result['da_ghi'] == 1 and hashlib.sha256(open(result['sao_luu'], 'rb').read()).hexdigest() == result['sha256_truoc']
    after = DB.doc_sheet_tdp(tdp_file)
    assert after['251_10'][0]['o']['Trạng thái']['gia_tri'] == 'đã thu đơn'
    assert after['251_11'][0]['o']['Trạng thái']['gia_tri'] == ''  # outside the plan, untouched


def test_write_stops_when_cell_changed_since_dry_run(tmp_path):
    tdp_file = _make_tdp_file(tmp_path, {'Đất NN': [_row(251, 10, status='bán')]})
    report = DB.lap_ke_hoach({('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                         {'Mỏ Thổ': DB.doc_sheet_tdp(tdp_file)},
                         file_tdp={'Mỏ Thổ': {'drive_id': 'local', 'ten_file': 'test'}})
    wb = openpyxl.load_workbook(tdp_file)
    wb['Đất NN']['C3'] = 'đã thu hồi'  # someone hand-edited after the dry-run
    wb.save(tdp_file)
    with pytest.raises(ValueError, match='đã đổi từ lúc lập kế hoạch'):
        DB.ghi_that(tdp_file, report['se_ghi'], tmp_path / 'sao-luu')
    assert DB.doc_sheet_tdp(tdp_file)['251_10'][0]['o']['Trạng thái']['gia_tri'] == 'đã thu hồi'


def test_write_preserves_auto_filter_verbatim(tmp_path):
    tdp_file = _make_tdp_file(tmp_path, {'Đất NN': [_row(251, 10), _row(251, 11, status='bán')]})
    wb = openpyxl.load_workbook(tdp_file)
    ws = wb['Đất NN']
    ws.auto_filter.ref = 'A2:P4'
    ws.auto_filter.add_filter_column(2, ['bán'])
    wb.save(tdp_file)
    report = DB.lap_ke_hoach({('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                         {'Mỏ Thổ': DB.doc_sheet_tdp(tdp_file)},
                         file_tdp={'Mỏ Thổ': {'drive_id': 'local', 'ten_file': 'test'}})
    DB.ghi_that(tdp_file, report['se_ghi'], tmp_path / 'sao-luu')
    wb2 = openpyxl.load_workbook(tdp_file)
    assert wb2['Đất NN'].auto_filter.ref == 'A2:P4'
    filter_columns = wb2['Đất NN'].auto_filter.filterColumn
    assert filter_columns and filter_columns[0].filters.filter == ['bán']


def test_cli_write_requires_confirmation_and_saves_baseline(tmp_path, capsys):
    tdp_file = _make_tdp_file(tmp_path, {'Đất NN': [_row(251, 10, status='bán')]})
    json_path = tmp_path / 'csdl.json'
    json_path.write_text(json.dumps([{'ma': '251_10', 'gia_tri': {'TDP': 'Ngân Xuân', 'Trạng thái đơn': 'đã thu đơn'}}]),
                  encoding='utf-8')
    with pytest.raises(SystemExit):  # missing --xac-nhan-ghi-that/--thu-muc-sao-luu: argparse refuses
        DB.main(['--json-may-chu', str(json_path), '--tep', f'Ngân Xuân={tdp_file}', '--ghi-that'])
    moc_ra = tmp_path / 'moc.json'
    exit_code = DB.main(['--json-may-chu', str(json_path), '--tep', f'Ngân Xuân={tdp_file}', '--ghi-that',
                        '--xac-nhan-ghi-that', '--thu-muc-sao-luu', str(tmp_path / 'sao-luu'),
                        '--moc-ra', str(moc_ra)])
    assert exit_code == 0 and 'ĐÃ GHI' in capsys.readouterr().out
    assert json.loads(moc_ra.read_text(encoding='utf-8'))['o']['Ngân Xuân|251_10|Trạng thái'] == 'đã thu đơn'
