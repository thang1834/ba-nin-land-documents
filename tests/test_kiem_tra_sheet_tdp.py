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


def _row(sheet, parcel, owner='Chủ Giả', status='', reprint='', area=100.0, ma_loai_dat='LUC'):
    return [None, f'{sheet}_{parcel}', status, 'Việt Yên', 'Minh Đức', sheet, parcel, sheet - 225, parcel, owner,
            'Thôn Giả', area, ma_loai_dat, '', 'Chùa', '', reprint]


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
    report = validate_sheet(p, tdp='Ngân Xuân', expected_total=3, expected_per_sheet={'328': 2, '329': 1})
    assert report['ok'] and report['loi'] == []
    assert report['thong_ke']['theo_to'] == {'328': 2, '329': 1}
    assert report['thong_ke']['anh_xa_drive'] == 'TDP Ngân Xuân'
    assert [detail['loai'] for detail in report['canh_bao']] == ['chu_trong']     # chủ trống chỉ cảnh báo, giữ trống
    assert report['tom_tat'] == {'thua_nguon': 3, 'thua_chi_tiet': 3, 'so_loi_chan': 0, 'so_canh_bao': 1,
                                 'nhom_loi_chan': {}, 'ket_luan': 'dat'}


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
    lech = errors['lech_chi_tiet_nguon']
    assert (lech['cot'], lech['so'], lech['ma']) == ('Thông tin chủ', 1, ['328_9'])
    assert lech['giai_thich'] and lech['goi_y']                      # lỗi có giải thích + gợi ý sửa
    assert lech['con_lai'] == 0                                      # liệt kê đủ, không còn mã
    assert errors['danh_muc_thieu']['gia_tri'] == ['đất đấu thầu']
    assert {detail['loai'] for detail in report['canh_bao']} == {'filter_thua', 'chu_trong', 'chua_anh_xa_drive'}
    assert report['thong_ke']['anh_xa_drive'] is None                   # chưa ánh xạ: không đoán file khác
    assert report['tom_tat']['thua_nguon'] == 2 and report['tom_tat']['thua_chi_tiet'] == 1
    assert report['tom_tat']['so_loi_chan'] == 3 and report['tom_tat']['ket_luan'] == 'chua_dat'
    assert report['tom_tat']['nhom_loi_chan'] == {'danh_muc_thieu': 1, 'lech_chi_tiet_nguon': 1,
                                                  'thieu_o_chi_tiet': 1}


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


def test_extra_parcels_in_detail(tmp_path):
    """Thửa thừa ở Chi tiết so với nguồn (thua_o_chi_tiet) — kèm giải thích và gợi ý sửa."""
    source_rows = [_row(328, 1)]
    extra = _row(328, 2)
    extra[1], extra[2], extra[15], extra[16] = '=F5&"_"&G5', "='Đất NN'!C5", "='Đất NN'!P5", "='Đất NN'!Q5"
    detail_rows = []
    for i, row in enumerate(source_rows, start=4):
        detail = list(row)
        detail[1] = f'=F{i}&"_"&G{i}'
        detail[2] = f"='Đất NN'!C{i}"
        detail[15] = f"='Đất NN'!P{i}"
        detail[16] = f"='Đất NN'!Q{i}"
        detail_rows.append(detail)
    detail_rows.append(extra)
    p = _make_file(tmp_path, source_rows, detail_rows=detail_rows)
    report = validate_sheet(p)
    assert not report['ok']
    thua = next(x for x in report['loi'] if x['loai'] == 'thua_o_chi_tiet')
    assert (thua['so'], thua['ma']) == (1, ['328_2'])
    assert 'Chi tiết' in thua['giai_thich'] and 'Chi tiết' in thua['goi_y']


def test_duplicate_codes_across_source_sheets(tmp_path):
    """Trùng mã qua các sheet nguồn khác nhau (ma_trung_giua_sheet_nguon)."""
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2)])
    wb = openpyxl.load_workbook(p)
    wb['Đất ở'].append(_row(328, 1))
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    trung = next(x for x in report['loi'] if x['loai'] == 'ma_trung_giua_sheet_nguon')
    assert trung['ma'] == ['328_1'] and trung['sheet'] == 'Đất NN'
    assert trung['giai_thich'] and trung['goi_y']


def test_missing_land_type_code(tmp_path):
    """Thiếu mã loại đất (thieu_ma_loai_dat)."""
    p = _make_file(tmp_path, [_row(328, 1, ma_loai_dat=''), _row(328, 2)])
    report = validate_sheet(p)
    assert not report['ok']
    thieu = next(x for x in report['loi'] if x['loai'] == 'thieu_ma_loai_dat')
    assert (thieu['so'], thieu['ma']) == (1, ['328_1'])
    assert 'mã loại đất' in thieu['giai_thich'].lower()


def test_tong_hop_count_mismatch_is_warning_only(tmp_path):
    """Cảnh báo số lượng thửa ở Tổng hợp (tong_hop_lech): không chặn, kết luận vẫn đạt."""
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2)])
    wb = openpyxl.load_workbook(p)
    wb['Tổng hợp']['C5'] = 99                                          # dòng Cộng ghi sai tổng
    wb.save(p)
    report = validate_sheet(p)
    assert report['ok']
    lech = next(x for x in report['canh_bao'] if x['loai'] == 'tong_hop_lech')
    assert (lech['tong_hop'], lech['thua_nguon']) == (99, 2)
    assert lech['giai_thich'] and lech['goi_y']
    assert report['tom_tat']['ket_luan'] == 'dat' and report['tom_tat']['so_canh_bao'] == 1


def test_long_error_list_reports_remaining_count(tmp_path):
    """Danh sách lỗi dài vượt giới hạn liệt kê: chỉ liệt kê 100 mã, báo rõ còn lại bao nhiêu."""
    source_rows = [_row(328, i) for i in range(1, 106)]
    p = _make_file(tmp_path, source_rows, detail_rows=[])
    report = validate_sheet(p)
    assert not report['ok']
    thieu = next(x for x in report['loi'] if x['loai'] == 'thieu_o_chi_tiet')
    assert thieu['so'] == 105 and len(thieu['ma']) == 100 and thieu['con_lai'] == 5
    assert report['tom_tat']['thua_nguon'] == 105 and report['tom_tat']['thua_chi_tiet'] == 0


def test_owner_names_not_in_json_or_cli(tmp_path, capsys):
    """Tên chủ tổng hợp không xuất hiện trong báo cáo JSON hay output CLI (chỉ mã + số đếm)."""
    from scripts.kiem_tra_sheet_tdp import main
    owner = 'Nguyễn Văn Giả Đặc Biệt 123'
    p = _make_file(tmp_path, [_row(328, 1, owner=owner), _row(328, 2, owner=owner)])
    report_path = tmp_path / 'bao-cao.json'
    assert main([str(p), '--bao-cao', str(report_path)]) == 0
    out = capsys.readouterr().out
    assert owner not in out and 'Nguyễn Văn' not in out
    assert owner not in report_path.read_text(encoding='utf-8')
    assert 'TÓM TẮT' in out and 'ĐẠT' in out


def test_readable_cli_output(tmp_path, capsys):
    """Output CLI mới dễ đọc: tóm tắt đầu, nhóm lỗi chặn kèm giải thích, cảnh báo tách riêng, còn lại bao nhiêu mã."""
    from scripts.kiem_tra_sheet_tdp import main
    source_rows = [_row(328, i) for i in range(1, 106)]
    p = _make_file(tmp_path, source_rows, detail_rows=[])
    assert main([str(p)]) == 1
    out = capsys.readouterr().out
    assert 'TÓM TẮT: nguồn 105 thửa, Chi tiết 0 thửa' in out
    assert 'LỖI CHẶN (1 mục)' in out and 'CẢNH BÁO' not in out
    assert 'Vì sao: Có thửa ở sheet nguồn nhưng thiếu ở Chi tiết.' in out
    assert 'Gợi ý: Bổ sung đủ thửa vào Chi tiết.' in out
    assert 'còn 5 mã chưa liệt kê (giới hạn 100 mã mỗi mục)' in out
    assert 'CHƯA ĐẠT — 1 mục lỗi chặn, 0 cảnh báo (không chặn)' in out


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
    with pytest.raises(SystemExit):
        main([str(p), '--ky-vong-to', '328=1,328=2'])               # trùng tờ: không ghi đè lặng lẽ
    with pytest.raises(SystemExit):
        main([str(p), '--tong-ky-vong', '-1'])                      # tổng kỳ vọng âm
    # File không tồn tại: mã thoát 2 + thông báo rõ, không traceback.
    assert main([str(tmp_path / 'khong-co.xlsx')]) == 2
    assert 'Không đọc được file sheet TDP' in capsys.readouterr().err
    # File hỏng / không phải .xlsx: cũng mã 2 (chưa kiểm gì), không traceback BadZipFile.
    hong = tmp_path / 'hong.xlsx'
    hong.write_text('khong phai xlsx', encoding='utf-8')
    assert main([str(hong)]) == 2
    assert 'Không đọc được file sheet TDP' in capsys.readouterr().err
    # Đường dẫn báo cáo không ghi được: mã 2 + thông báo, kết quả kiểm vẫn in.
    assert main([str(p), '--bao-cao', str(tmp_path / 'khong-co-thu-muc' / 'bao.json')]) == 2
    captured = capsys.readouterr()
    assert 'Không ghi được báo cáo' in captured.err and 'ĐẠT' in captured.out


def test_locks_exact_known_thiet_son_errors(tmp_path):
    """Khóa đúng 3 lỗi file Thiết Sơn thật 15/12/2026: thiếu 329_3, 7 lệch chủ, Danh mục thiếu đất đấu thầu."""
    mismatch_codes = ['328_9', '328_11', '328_32', '328_46', '328_49', '328_69', '328_88']
    source_rows = [_row(328, int(code.split('_')[1]), owner='Chủ Nguồn') for code in mismatch_codes]
    source_rows.append(_row(329, 3, owner=''))
    detail_rows = []
    for i, row in enumerate(source_rows[:-1], start=4):                # Chi tiết thiếu 329_3
        detail = list(row)
        detail[1] = f'=F{i}&"_"&G{i}'
        detail[2] = f"='Đất NN'!C{i}"
        detail[15] = f"='Đất NN'!P{i}"
        detail[16] = f"='Đất NN'!Q{i}"
        detail[9] = 'Chủ Khác'                                         # lệch chủ Chi tiết ↔ Đất NN
        detail_rows.append(detail)
    p = _make_file(tmp_path, source_rows, detail_rows=detail_rows,
                   catalog_values=[v for v in CATALOG_VALUES if v != 'đất đấu thầu'])
    report = validate_sheet(p, tdp='Thiết Sơn', expected_total=8,
                            expected_per_sheet={'328': 7, '329': 1, '330': 0, '331': 0})
    assert not report['ok'] and report['tom_tat']['so_loi_chan'] == 3
    errors = {x['loai']: x for x in report['loi']}
    assert errors['thieu_o_chi_tiet']['ma'] == ['329_3']
    lech = errors['lech_chi_tiet_nguon']
    assert lech['cot'] == 'Thông tin chủ' and lech['so'] == 7
    assert sorted(lech['ma'], key=lambda c: int(c.split('_')[1])) == mismatch_codes
    assert errors['danh_muc_thieu']['gia_tri'] == ['đất đấu thầu']


def test_sheet_outside_expected_scope_blocks(tmp_path):
    """Tờ ngoài danh sách kỳ vọng chặn import dù tổng khớp (lẫn tờ 327 phần Ngân Xuân khi kiểm 328–331)."""
    p = _make_file(tmp_path, [_row(328, 1), _row(327, 5)])
    report = validate_sheet(p, expected_total=2, expected_per_sheet={'328': 1})
    assert not report['ok']
    ngoai = next(x for x in report['loi'] if x['loai'] == 'to_ngoai_ky_vong')
    assert (ngoai['to'], ngoai['so'], ngoai['ma']) == ('327', 1, ['327_5'])
    assert ngoai['giai_thich'] and ngoai['goi_y']
    # Không truyền kỳ vọng từng tờ thì không áp kiểm này.
    assert validate_sheet(p)['ok']


def test_lookup_formula_not_pointing_to_source_is_warning_only(tmp_path):
    """Công thức lookup trỏ sheet lạ chỉ cảnh báo; Tờ thửa ghép trong Chi tiết không bị cảnh báo."""
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "='Sheet La'!C4"                            # Trạng thái trỏ sheet không phải nguồn
    wb.save(p)
    report = validate_sheet(p)
    assert report['ok'] and report['tom_tat']['ket_luan'] == 'dat'
    canh_bao = [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert len(canh_bao) == 1
    assert (canh_bao[0]['cot'], canh_bao[0]['so'], canh_bao[0]['ma']) == ('Trạng thái', 1, ['328_1'])
    assert canh_bao[0]['giai_thich'] and canh_bao[0]['goi_y']


def test_half_broken_parcel_code_row_blocks(tmp_path):
    """Dòng chỉ có một nửa mã tờ-thửa chặn import (thửa bị bỏ lặng lẽ); dòng ngăn mục vẫn bỏ qua."""
    broken = _row(328, 9)
    broken[6] = ''                                   # Số thứ tự thửa đất trống, Số tờ vẫn có
    p = _make_file(tmp_path, [_row(328, 1), broken])
    report = validate_sheet(p)
    assert not report['ok']
    hong = [x for x in report['loi'] if x['loai'] == 'dong_ma_hong']
    assert [(x['sheet'], x['so']) for x in hong] == [('Đất NN', 1), ('Chi tiết', 1)]
    assert all(x['giai_thich'] and x['goi_y'] and x['dong'] for x in hong)


def test_non_positive_parcel_code_row_blocks(tmp_path):
    """Tờ/thửa 0 hoặc âm không thành mã hợp lệ — dòng hỏng chặn import như hỏng một nửa."""
    zero_sheet = _row(0, 2)
    zero_sheet[7] = 103                                   # tờ 3 cấp giữ hợp lệ, chỉ hỏng mã 2 cấp
    p = _make_file(tmp_path, [_row(328, 1), zero_sheet])
    report = validate_sheet(p)
    assert not report['ok']
    hong = [x for x in report['loi'] if x['loai'] == 'dong_ma_hong']
    assert [(x['sheet'], x['so']) for x in hong] == [('Đất NN', 1), ('Chi tiết', 1)]


def test_half_broken_3cap_pair_blocks_but_both_blank_passes(tmp_path):
    """Cặp 3 cấp hỏng một nửa chặn; cả hai trống (chưa có số 3 cấp) không lỗi."""
    broken = _row(328, 1)
    broken[8] = ''                                        # có tờ 3 cấp, thiếu thửa 3 cấp
    no_3cap = _row(328, 2)
    no_3cap[7] = no_3cap[8] = ''
    p = _make_file(tmp_path, [broken, no_3cap])
    report = validate_sheet(p)
    assert not report['ok']
    hong = [x for x in report['loi'] if x['loai'] == 'ma_3_cap_hong']
    assert [(x['sheet'], x['so'], x['ma']) for x in hong] == [('Đất NN', 1, ['328_1']),
                                                              ('Chi tiết', 1, ['328_1'])]
    assert all(x['giai_thich'] and x['goi_y'] for x in hong)


def test_lookup_direct_ref_wrong_row_column_or_sheet_blocks(tmp_path):
    """Lookup trỏ đúng sheet nguồn nhưng sai dòng/cột, hoặc sai sheet chứa thửa, đều chặn."""
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "='Đất NN'!C5"                 # Trạng thái 328_1 lấy dòng của 328_2
    wb['Chi tiết']['P5'] = "='Đất NN'!Q5"                 # Ghi chú trỏ cột In lại
    wb['Chi tiết']['Q4'] = "='Đất ở'!Q4"                  # thửa ở Đất NN nhưng trỏ Đất ở
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    sai = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_sai_dong_cot'}
    assert sai['Trạng thái']['ma'] == ['328_1']
    assert sai['Ghi chú']['ma'] == ['328_2']
    assert sai['In lại']['ma'] == ['328_1']
    assert all(x['giai_thich'] and x['goi_y'] for x in sai.values())
    assert not [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']


def test_lookup_complex_formula_and_absolute_ref_not_flagged(tmp_path):
    """Công thức phức tạp không bị kết luận sai dòng/cột; tham chiếu tuyệt đối đúng ô vẫn đạt."""
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "=INDEX('Đất NN'!C:C,ROW())"
    wb['Chi tiết']['P4'] = "='Đất NN'!$P$4"
    wb.save(p)
    report = validate_sheet(p)
    assert report['ok'] and report['loi'] == []


def test_lookup_wrapped_wrong_ref_blocks(tmp_path):
    """Bọc nhẹ tham chiếu sai ô vẫn chặn lookup_sai_dong_cot: nối chuỗi sai dòng, IF sai cột, TEXT sai sheet.

    Trước đây chỉ dạng trần ='Đất NN'!C5 bị kết luận sai ô; bọc &""/IF(TRUE,…)/TEXT(…) không khớp dạng
    trần và có nhắc tên sheet nguồn nên cũng không bị cảnh báo không trỏ nguồn — đạt lặng lẽ với giá trị
    thửa khác. Ô đúng đi kèm tham chiếu sai dòng cũng chặn.
    """
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "='Đất NN'!C5&\"\""                  # Trạng thái 328_1 nối chuỗi ô dòng 328_2
    wb['Chi tiết']['P5'] = "=IF(TRUE,'Đất NN'!Q5,\"\")"        # Ghi chú 328_2 bọc IF trỏ cột In lại
    wb['Chi tiết']['Q4'] = "=TEXT('Đất ở'!Q4,\"@\")"           # In lại 328_1 bọc TEXT trỏ sai sheet chứa thửa
    wb['Chi tiết']['Q5'] = "='Đất NN'!Q5&'Đất NN'!Q4"          # ô đúng kèm tham chiếu sai dòng
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    sai = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_sai_dong_cot'}
    assert sai['Trạng thái']['ma'] == ['328_1']
    assert sai['Ghi chú']['ma'] == ['328_2']
    assert sai['In lại']['ma'] == ['328_1', '328_2']
    assert all(x['giai_thich'] and x['goi_y'] for x in sai.values())
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_sai_dong_cot': 3}
    assert not [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']


def test_lookup_guard_range_and_wrapped_correct_ref_not_flagged(tmp_path):
    """Guard cùng dòng + dải INDEX/MATCH + bọc hàm quanh ô đúng không bị chặn nhầm.

    Guard mã =IF('Đất NN'!A4=A4,'Đất NN'!C4,"") có tham chiếu phụ cùng sheet + cùng dòng đi kèm ô đúng;
    dải cột/dải ô của INDEX/MATCH không phải tham chiếu một ô nên không kết luận sai dòng/cột.
    """
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "=IF('Đất NN'!A4=A4,'Đất NN'!C4,\"\")"                 # guard mã + ô đúng
    wb['Chi tiết']['P4'] = "=INDEX('Đất NN'!P:P,MATCH($B4,'Đất NN'!$B$4:$B$5,0))"  # dải cột + dải ô
    wb['Chi tiết']['Q4'] = "=TEXT('Đất NN'!$Q$4,\"@\")"                           # bọc TEXT quanh ô đúng tuyệt đối
    wb['Chi tiết']['C5'] = "=INDEX('Đất NN'!C:C,ROW())"                           # dải cột như test phức tạp cũ
    wb['Chi tiết']['P5'] = "='Đất NN'!P5&\"\""                                    # nối chuỗi quanh ô đúng
    wb.save(p)
    report = validate_sheet(p)
    assert report['ok'] and report['loi'] == [] and report['canh_bao'] == []


def test_lookup_source_name_only_in_string_still_warns(tmp_path):
    """Tên sheet nguồn chỉ nằm trong chuỗi ký tự không tính là trỏ nguồn: vẫn cảnh báo không trỏ nguồn."""
    p = _make_file(tmp_path, [_row(328, 1)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "='Sheet La'!C4&\"Đất NN\""         # nhắc Đất NN trong chuỗi để né cảnh báo
    wb.save(p)
    report = validate_sheet(p)
    assert report['ok']
    canh_bao = [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert [(x['cot'], x['ma']) for x in canh_bao] == [('Trạng thái', ['328_1'])]


def test_blank_lookup_cells_block_per_column(tmp_path):
    """Ô lookup Chi tiết trống hẳn chặn từng cột (lookup_trong): xoá trắng không lọt như trước."""
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2), _row(328, 3), _row(328, 4)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['B4'] = None                     # Tờ thửa trống hẳn
    wb['Chi tiết']['C5'] = '   '                    # Trạng thái toàn khoảng trắng
    wb['Chi tiết']['P6'] = None                     # Ghi chú trống hẳn
    wb['Chi tiết']['Q7'] = ''                       # In lại trống hẳn
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    trong = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_trong'}
    assert trong['Tờ thửa']['ma'] == ['328_1']
    assert trong['Trạng thái']['ma'] == ['328_2']
    assert trong['Ghi chú']['ma'] == ['328_3']
    assert trong['In lại']['ma'] == ['328_4']
    assert all(x['so'] == 1 and x['giai_thich'] and x['goi_y'] for x in trong.values())
    assert not [x for x in report['loi'] if x['loai'] == 'chi_tiet_go_truc_tiep']


def test_non_finite_area_blocks_and_total_inf_does_not_crash(tmp_path):
    """Diện tích chữ inf/nan (float() nhận) chặn dien_tich_hong; Tổng hợp inf không nổ OverflowError."""
    p = _make_file(tmp_path, [_row(328, 1, area='inf'), _row(328, 2, area='nan'), _row(328, 3)])
    wb = openpyxl.load_workbook(p)
    wb['Tổng hợp']['C5'] = 'inf'                      # dòng Cộng: trước đây int(inf) nổ traceback
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    hong = next(x for x in report['loi'] if x['loai'] == 'dien_tich_hong')
    assert (hong['so'], hong['ma']) == (2, ['328_1', '328_2'])
    assert hong['giai_thich'] and hong['goi_y']
    assert report['thong_ke']['tong_dien_tich_nguon'] == 100.0   # chỉ thửa hợp lệ, không inf/nan
    json.dumps(report, allow_nan=False)               # JSON báo cáo strict được, không Infinity/NaN


def test_duplicate_column_headers_block(tmp_path, capsys):
    """Tiêu đề cột trùng chặn import (cot_trung): cột thường lần 2 và cặp tờ/thửa lần 3 đều bị bỏ lặng lẽ khi dò cột."""
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2)])
    wb = openpyxl.load_workbook(p)
    wb['Đất NN']['R2'] = ' Thông tin chủ '          # trùng cột chủ (chuẩn hoá khoảng trắng vẫn tính là trùng)
    wb['Đất NN']['R4'] = 'Chủ Khác'
    wb['Chi tiết']['R2'] = 'Số tờ bản đồ'           # cặp tờ/thửa lần 3, ngoài 2 cấp + 3 cấp cho phép
    wb['Chi tiết']['S2'] = 'Số thứ tự thửa đất'
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    trung = [x for x in report['loi'] if x['loai'] == 'cot_trung']
    assert [(x['sheet'], x['so'], x['cot']) for x in trung] == [
        ('Đất NN', 1, ['Thông tin chủ']),
        ('Chi tiết', 2, ['Số tờ bản đồ', 'Số thứ tự thửa đất'])]
    assert all(x['giai_thich'] and x['goi_y'] for x in trung)
    assert report['tom_tat']['nhom_loi_chan'] == {'cot_trung': 2}   # ngoài trùng cột, file vẫn đạt mọi kiểm khác
    assert main([str(p)]) == 1
    out = capsys.readouterr().out
    assert '[cot_trung] sheet Đất NN có cột tiêu đề trùng: Thông tin chủ' in out
    assert '[cot_trung] sheet Chi tiết có cột tiêu đề trùng: Số tờ bản đồ, Số thứ tự thửa đất' in out


def test_constant_formula_lookup_cells_block_per_column(tmp_path, capsys):
    """Công thức hằng số ở cột lookup Chi tiết chặn từng cột (lookup_hang_so): gõ trực tiếp trá hình.

    Trước đây ="đã thu đơn" chỉ bị cảnh báo không trỏ nguồn (vẫn đạt), còn Tờ thửa ="328_1" đạt hẳn —
    nguồn đổi là Chi tiết lệch lặng lẽ. Công thức lookup thật và INDEX/MATCH không bị chặn (test trên).
    """
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, 1), _row(328, 2), _row(328, 3), _row(328, 4)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['B4'] = '="328"&"_"&"1"'          # Tờ thửa hằng số nối chuỗi
    wb['Chi tiết']['C5'] = '="đã thu đơn"'           # Trạng thái hằng số
    wb['Chi tiết']['P6'] = '="Không biết"'           # Ghi chú hằng số
    wb['Chi tiết']['Q7'] = '=""'                     # In lại hằng số rỗng
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    hang_so = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_hang_so'}
    assert hang_so['Tờ thửa']['ma'] == ['328_1']
    assert hang_so['Trạng thái']['ma'] == ['328_2']
    assert hang_so['Ghi chú']['ma'] == ['328_3']
    assert hang_so['In lại']['ma'] == ['328_4']
    assert all(x['so'] == 1 and x['giai_thich'] and x['goi_y'] for x in hang_so.values())
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_hang_so': 4}   # ngoài hằng số, file đạt mọi kiểm khác
    assert not [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert main([str(p)]) == 1
    assert '[lookup_hang_so] 1 ô lookup cột Trạng thái ở Chi tiết là công thức hằng số' in capsys.readouterr().out


def test_function_wrapped_constant_lookup_cells_block(tmp_path, capsys):
    """Hằng số bọc hàm không trỏ ô/sheet nào cũng chặn lookup_hang_so: IF/CHOOSE/TEXT trá hình.

    Trước đây =IF(TRUE,"đã thu đơn","") chỉ bị cảnh báo không trỏ nguồn (vẫn đạt), Tờ thửa bọc hàm đạt
    hẳn. Tham chiếu nhắc trong chuỗi ký tự không tính là trỏ nguồn. Ngược lại IF có trỏ sheet nguồn
    không bị chặn nhầm, và định danh trần (named range có thể trỏ nguồn) không chặn — chỉ cảnh báo
    lookup_khong_tro_nguon như công thức trỏ sheet phụ.
    """
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, i) for i in range(1, 8)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = '=IF(TRUE,"đã thu đơn","")'        # Trạng thái hằng số bọc IF
    wb['Chi tiết']['P5'] = '=CHOOSE(1,"Không biết")'          # Ghi chú hằng số bọc CHOOSE
    wb['Chi tiết']['Q6'] = '=TEXT("đã in","@")'               # In lại hằng số bọc TEXT
    wb['Chi tiết']['B7'] = '=IF(TRUE,"328_4","")'             # Tờ thửa hằng số bọc IF (trước đạt hẳn)
    wb['Chi tiết']['C8'] = '=IF(\'Đất NN\'!C8="","",\'Đất NN\'!C8)'   # IF trỏ nguồn thật: không chặn
    wb['Chi tiết']['C9'] = '=TrangThaiNguon'                  # named range: không chặn, chỉ cảnh báo
    wb['Chi tiết']['P10'] = '=IF(TRUE,"\'Đất NN\'!P10","")'   # tham chiếu chỉ nằm trong chuỗi: vẫn hằng số
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    hang_so = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_hang_so'}
    assert hang_so['Trạng thái']['ma'] == ['328_1']
    assert hang_so['Ghi chú']['ma'] == ['328_2', '328_7']
    assert hang_so['In lại']['ma'] == ['328_3']
    assert hang_so['Tờ thửa']['ma'] == ['328_4']
    assert all(x['giai_thich'] and x['goi_y'] for x in hang_so.values())
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_hang_so': 4}   # ngoài hằng số bọc hàm, file đạt mọi kiểm khác
    canh_bao = [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert [(x['cot'], x['ma']) for x in canh_bao] == [('Trạng thái', ['328_6'])]   # chỉ named range bị cảnh báo
    assert main([str(p)]) == 1
    assert '[lookup_hang_so] 1 ô lookup cột Trạng thái ở Chi tiết là công thức hằng số' in capsys.readouterr().out


def test_broken_ref_lookup_cells_block_per_column(tmp_path, capsys):
    """Tham chiếu hỏng #REF! ở cột lookup Chi tiết chặn từng cột (lookup_ref_hong).

    Trước đây dạng đi kèm tên sheet nguồn lọt hẳn: ='Đất NN'!#REF! không phải hằng số, không trích
    được tham chiếu một ô để kết luận sai ô, lại nhắc tên sheet nguồn nên cũng không bị cảnh báo
    không trỏ nguồn; ô đúng kèm &#REF! hay #REF! trong nhánh IF cũng đạt lặng lẽ. Chữ #REF! nằm
    trong chuỗi ký tự của công thức hợp lệ thì không bị chặn nhầm.
    """
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, i) for i in range(1, 6)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['B4'] = '=#REF!&"_"&G4'                              # Tờ thửa: cột tờ đích đã bị xoá
    wb['Chi tiết']['C5'] = "='Đất NN'!#REF!"                            # Trạng thái: ô nguồn đã bị xoá
    wb['Chi tiết']['P6'] = "='Đất NN'!P6&#REF!"                         # Ghi chú: ô đúng kèm #REF!
    wb['Chi tiết']['Q7'] = "=IF('Đất NN'!Q7=\"\",#REF!,'Đất NN'!Q7)"    # In lại: #REF! trong nhánh IF
    wb['Chi tiết']['C8'] = "=IF('Đất NN'!C8=\"#REF!\",\"\",'Đất NN'!C8)"  # #REF! chỉ trong chuỗi: hợp lệ
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    ref_hong = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_ref_hong'}
    assert ref_hong['Tờ thửa']['ma'] == ['328_1']
    assert ref_hong['Trạng thái']['ma'] == ['328_2']
    assert ref_hong['Ghi chú']['ma'] == ['328_3']
    assert ref_hong['In lại']['ma'] == ['328_4']
    assert all(x['so'] == 1 and x['giai_thich'] and x['goi_y'] for x in ref_hong.values())
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_ref_hong': 4}  # ngoài #REF!, file đạt mọi kiểm khác
    assert not [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert main([str(p)]) == 1
    assert '[lookup_ref_hong] 1 ô lookup cột Trạng thái ở Chi tiết chứa tham chiếu hỏng #REF!' in capsys.readouterr().out


def test_error_literal_lookup_cells_block_per_column(tmp_path, capsys):
    """Hằng lỗi khác #REF! ở cột lookup Chi tiết chặn từng cột (lookup_loi_cong_thuc).

    Trước đây dạng đi kèm ô nguồn đúng lọt hẳn như #REF! từng lọt: ='Đất NN'!P6&#VALUE! không phải
    hằng số, tham chiếu một ô trích được lại đúng ô của thửa, có nhắc tên sheet nguồn nên cũng không
    bị cảnh báo không trỏ nguồn; #DIV/0! trong nhánh IF hay =#NAME?&"_"&G4 cũng đạt lặng lẽ. Chữ lỗi
    nằm trong chuỗi ký tự của công thức hợp lệ thì không bị chặn nhầm.
    """
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, i) for i in range(1, 7)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['B4'] = '=#NAME?&"_"&G4'                              # Tờ thửa: tên hàm/hằng lỗi
    wb['Chi tiết']['C5'] = "='Đất NN'!C5&#N/A"                           # Trạng thái: ô đúng kèm #N/A
    wb['Chi tiết']['P6'] = "='Đất NN'!P6&#VALUE!"                        # Ghi chú: ô đúng kèm #VALUE!
    wb['Chi tiết']['Q7'] = "=IF('Đất NN'!Q7=\"\",#DIV/0!,'Đất NN'!Q7)"   # In lại: #DIV/0! trong nhánh IF
    wb['Chi tiết']['C8'] = "=IF('Đất NN'!C8=\"#VALUE!\",\"\",'Đất NN'!C8)"  # #VALUE! chỉ trong chuỗi: hợp lệ
    wb['Chi tiết']['P9'] = "='Đất NN'!P9"                                # lookup đúng nguyên vẹn: hợp lệ
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    hang_loi = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_loi_cong_thuc'}
    assert hang_loi['Tờ thửa']['ma'] == ['328_1']
    assert hang_loi['Trạng thái']['ma'] == ['328_2']
    assert hang_loi['Ghi chú']['ma'] == ['328_3']
    assert hang_loi['In lại']['ma'] == ['328_4']
    assert all(x['so'] == 1 and x['giai_thich'] and x['goi_y'] for x in hang_loi.values())
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_loi_cong_thuc': 4}  # ngoài hằng lỗi, file đạt mọi kiểm khác
    assert not [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert main([str(p)]) == 1
    assert '[lookup_loi_cong_thuc] 1 ô lookup cột Trạng thái ở Chi tiết chứa hằng lỗi công thức' in capsys.readouterr().out


def test_ma_lookup_wrong_row_column_or_half_constant_blocks(tmp_path, capsys):
    """Tờ thửa ghép/trỏ sai tờ-thửa của chính thửa chặn lookup_sai_dong_cot, không đạt lặng lẽ như trước.

    Trước đây kiểm sai ô chỉ áp Trạng thái/Ghi chú/In lại: =F5&"_"&G5 (mã thửa dòng dưới), =F6&"_"&F6
    (trùng cột tờ), cặp 3 cấp, ='Đất NN'!B10 (ô mã dòng khác) và một nửa hằng số =F7&"_4" / ="328_"&G8
    (hiện đúng mã nhưng tờ/thửa đổi là lệch, không phải hằng số thuần) đều đạt hẳn. Khuôn đúng — cặp
    2 cấp cùng dòng Chi tiết, ô Tờ thửa/cặp tờ-thửa đúng dòng ở nguồn, guard cùng dòng, dải INDEX,
    named range, tham chiếu tuyệt đối — không bị chặn nhầm.
    """
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, i) for i in range(1, 17)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['B4'] = '=F5&"_"&G5'                       # 328_1 ghép cặp dòng của 328_2
    wb['Chi tiết']['B5'] = '=F5&"_"&G6'                       # 328_2 ghép thửa của dòng dưới
    wb['Chi tiết']['B6'] = '=F6&"_"&F6'                       # 328_3 trùng cột tờ, thiếu cột thửa
    wb['Chi tiết']['B7'] = '=F7&"_4"'                         # 328_4 một nửa hằng số (thửa gõ cứng)
    wb['Chi tiết']['B8'] = '="328_"&G8'                       # 328_5 một nửa hằng số (tờ gõ cứng)
    wb['Chi tiết']['B9'] = "='Đất NN'!B10"                    # 328_6 trỏ ô mã dòng của 328_7
    wb['Chi tiết']['B10'] = '=H10&"_"&I10'                    # 328_7 ghép cặp 3 cấp thay vì 2 cấp
    wb['Chi tiết']['B11'] = "=F11&\"_\"&G11&'Đất NN'!F12"     # 328_8 cặp đúng kèm tham chiếu sai dòng
    wb['Chi tiết']['B13'] = "='Đất NN'!B13"                   # 328_10 ô Tờ thửa đúng dòng ở nguồn: hợp lệ
    wb['Chi tiết']['B14'] = "='Đất NN'!F14&\"_\"&'Đất NN'!G14"  # 328_11 cặp tờ-thửa nguồn: hợp lệ
    wb['Chi tiết']['B15'] = '=IF(F15="","",F15&"_"&G15)'      # 328_12 guard cùng dòng + cặp đúng: hợp lệ
    wb['Chi tiết']['B16'] = '=INDEX(F:F,ROW())&"_"&INDEX(G:G,ROW())'  # 328_13 dải cột: không kết luận
    wb['Chi tiết']['B17'] = '=MaThua'                         # 328_14 named range: không chặn
    wb['Chi tiết']['B18'] = "='Chi tiết'!F18&\"_\"&'Chi tiết'!G18"    # 328_15 cặp đúng ghi rõ sheet
    wb['Chi tiết']['B19'] = '=$F$19&"_"&$G$19'                # 328_16 cặp đúng tuyệt đối
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    sai = [x for x in report['loi'] if x['loai'] == 'lookup_sai_dong_cot']
    assert len(sai) == 1 and sai[0]['cot'] == 'Tờ thửa' and sai[0]['so'] == 8
    assert sai[0]['ma'] == [f'328_{i}' for i in range(1, 9)]
    assert sai[0]['giai_thich'] and sai[0]['goi_y']
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_sai_dong_cot': 1}   # ngoài Tờ thửa, file đạt mọi kiểm khác
    assert report['canh_bao'] == []
    assert main([str(p)]) == 1
    assert '[lookup_sai_dong_cot] 8 công thức cột Tờ thửa ở Chi tiết trỏ/ghép sai sheet/cột/dòng của thửa' in capsys.readouterr().out
    # Chi tiết xếp khác thứ tự nguồn vẫn đạt: cặp Chi tiết theo dòng Chi tiết, ô mã nguồn theo dòng nguồn.
    source_rows = [_row(328, 1), _row(328, 2)]
    detail_rows = []
    for detail_row, source_row, row in ((4, 5, source_rows[1]), (5, 4, source_rows[0])):
        detail = list(row)
        detail[1] = f'=F{detail_row}&"_"&G{detail_row}' if detail_row == 4 else f"='Đất NN'!B{source_row}"
        detail[2] = f"='Đất NN'!C{source_row}"
        detail[15] = f"='Đất NN'!P{source_row}"
        detail[16] = f"='Đất NN'!Q{source_row}"
        detail_rows.append(detail)
    reordered = _make_file(tmp_path, source_rows, detail_rows=detail_rows)
    assert validate_sheet(reordered)['ok']


def test_lookup_detail_ref_wrong_row_or_self_blocks(tmp_path, capsys):
    """Tham chiếu ngay trong Chi tiết sai dòng/tự tham chiếu ở cột lookup chặn lookup_sai_dong_cot.

    Trước đây kiểm sai ô chỉ xét tham chiếu sheet nguồn: ô đúng kèm &C5 (Trạng thái thửa dòng dưới ở
    Chi tiết) đạt hẳn không cảnh báo, còn =C5 / ='Chi tiết'!C5 / tự tham chiếu =C4 chỉ bị cảnh báo
    không trỏ nguồn. Guard cùng dòng ở cột khác của Chi tiết vẫn hợp lệ; trỏ sheet phụ (Quy chủ) và
    tham chiếu cùng dòng cột khác chỉ cảnh báo như cũ, không chặn nhầm.
    """
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, i) for i in range(1, 10)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "='Đất NN'!C4&C5"                  # 328_1 ô đúng kèm Chi tiết dòng dưới
    wb['Chi tiết']['C5'] = "='Chi tiết'!C6"                   # 328_2 chỉ trỏ Chi tiết dòng dưới
    wb['Chi tiết']['P6'] = '=P7'                              # 328_3 Ghi chú trỏ trần dòng dưới
    wb['Chi tiết']['Q7'] = '=Q7'                              # 328_4 In lại tự tham chiếu
    wb['Chi tiết']['P8'] = "='Đất NN'!P8&'Chi tiết'!P9"       # 328_5 ô đúng kèm Chi tiết dòng dưới
    wb['Chi tiết']['C9'] = "=IF(B9=\"\",\"\",'Đất NN'!C9)"    # 328_6 guard cùng dòng cột khác: hợp lệ
    wb['Chi tiết']['C10'] = "='Quy chủ'!C10"                  # 328_7 sheet phụ: chỉ cảnh báo như cũ
    wb['Chi tiết']['P11'] = "='Đất NN'!P11&'Quy chủ'!P12"     # 328_8 ô đúng kèm sheet phụ: không chặn
    wb['Chi tiết']['Q12'] = '=B12'                            # 328_9 cùng dòng cột khác: chỉ cảnh báo
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    sai = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_sai_dong_cot'}
    assert sai['Trạng thái']['ma'] == ['328_1', '328_2']
    assert sai['Ghi chú']['ma'] == ['328_3', '328_5']
    assert sai['In lại']['ma'] == ['328_4']
    assert all(x['giai_thich'] and x['goi_y'] for x in sai.values())
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_sai_dong_cot': 3}   # ngoài các ô trên, file đạt mọi kiểm khác
    canh_bao = [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert [(x['cot'], x['ma']) for x in canh_bao] == [('In lại', ['328_9']), ('Trạng thái', ['328_7'])]
    assert main([str(p)]) == 1
    assert '[lookup_sai_dong_cot] 2 công thức cột Trạng thái ở Chi tiết trỏ/ghép sai sheet/cột/dòng của thửa' in capsys.readouterr().out


def test_lookup_range_to_wrong_source_sheet_blocks(tmp_path, capsys):
    """Dải INDEX/MATCH trỏ sheet nguồn khác sheet chứa thửa chặn lookup_sai_dong_cot.

    Trước đây đầu/cuối dải bị loại khỏi kiểm sai ô, mà công thức có nhắc tên sheet nguồn nên cũng
    không bị cảnh báo không trỏ nguồn: thửa ở Đất NN mà INDEX dải Đất ở, MATCH guard trên dải Đất ở,
    ô đúng kèm dải Đất khác, Tờ thửa INDEX dải Đất ở đều đạt lặng lẽ. Dải đúng sheet chứa thửa và
    dải sheet phụ (Quy chủ) giữ như cũ, không chặn nhầm.
    """
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, i) for i in range(1, 7)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "=INDEX('Đất ở'!C:C,ROW())"                              # 328_1 dải sai sheet nguồn
    wb['Chi tiết']['P5'] = "=INDEX('Đất NN'!P:P,MATCH($B5,'Đất ở'!$B$4:$B$9,0))"   # 328_2 guard MATCH sai sheet
    wb['Chi tiết']['Q6'] = "='Đất NN'!Q6&INDEX('Đất khác'!Q:Q,ROW())"              # 328_3 ô đúng kèm dải sai sheet
    wb['Chi tiết']['B7'] = "=INDEX('Đất ở'!B:B,ROW())"                              # 328_4 Tờ thửa dải sai sheet
    wb['Chi tiết']['C8'] = "=INDEX('Đất NN'!C:C,ROW())"                             # 328_5 dải đúng sheet: hợp lệ
    wb['Chi tiết']['P9'] = "=INDEX('Quy chủ'!P:P,ROW())"                            # 328_6 sheet phụ: chỉ cảnh báo
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    sai = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_sai_dong_cot'}
    assert sai['Trạng thái']['ma'] == ['328_1']
    assert sai['Ghi chú']['ma'] == ['328_2']
    assert sai['In lại']['ma'] == ['328_3']
    assert sai['Tờ thửa']['ma'] == ['328_4']
    assert all(x['giai_thich'] and x['goi_y'] for x in sai.values())
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_sai_dong_cot': 4}
    canh_bao = [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert [(x['cot'], x['ma']) for x in canh_bao] == [('Ghi chú', ['328_6'])]
    assert main([str(p)]) == 1
    assert '[lookup_sai_dong_cot] 1 công thức cột Tờ thửa ở Chi tiết trỏ/ghép sai sheet/cột/dòng của thửa' in capsys.readouterr().out


def test_lookup_external_workbook_source_sheet_blocks(tmp_path, capsys):
    """Tham chiếu sheet nguồn của tệp ngoài giả danh chặn lookup_sai_dong_cot, không đạt lặng lẽ.

    Trước đây ='[TDP_khac.xlsx]Đất NN'!C4 lọt hẳn: tên sheet trích được không thuộc sheet nguồn
    trong tệp nên kiểm sai ô/dải sai sheet không kết luận, mà cảnh báo không trỏ nguồn dò chuỗi
    con 'Đất NN' nên cũng không cảnh báo; dải INDEX tệp ngoài, ô đúng kèm tham chiếu tệp ngoài và
    Tờ thửa cặp đúng kèm tham chiếu tệp ngoài đều đạt. Sheet giống tên nguồn ('Đất NN cũ') và sheet
    phụ tệp ngoài ('[TDP_khac.xlsx]Quy chủ') chỉ cảnh báo không trỏ nguồn như sheet phụ trong tệp.
    """
    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, i) for i in range(1, 7)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "='[TDP_khac.xlsx]Đất NN'!C4"                       # 328_1 ô đơn tệp ngoài
    wb['Chi tiết']['P5'] = "=INDEX('[TDP_khac.xlsx]Đất NN'!P:P,ROW())"        # 328_2 dải tệp ngoài
    wb['Chi tiết']['Q6'] = "='Đất NN'!Q6&'[TDP_khac.xlsx]Đất NN'!Q6"          # 328_3 ô đúng kèm tệp ngoài
    wb['Chi tiết']['B7'] = "=F7&\"_\"&G7&'[TDP_khac.xlsx]Đất NN'!B7"          # 328_4 Tờ thửa cặp đúng kèm tệp ngoài
    wb['Chi tiết']['C8'] = "='Đất NN cũ'!C8"                                  # 328_5 sheet giống tên nguồn: cảnh báo
    wb['Chi tiết']['P9'] = "='[TDP_khac.xlsx]Quy chủ'!P9"                     # 328_6 sheet phụ tệp ngoài: cảnh báo
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    sai = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_sai_dong_cot'}
    assert sai['Trạng thái']['ma'] == ['328_1']
    assert sai['Ghi chú']['ma'] == ['328_2']
    assert sai['In lại']['ma'] == ['328_3']
    assert sai['Tờ thửa']['ma'] == ['328_4']
    assert all(x['giai_thich'] and x['goi_y'] for x in sai.values())
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_sai_dong_cot': 4}
    canh_bao = [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert [(x['cot'], x['ma']) for x in canh_bao] == [('Ghi chú', ['328_6']), ('Trạng thái', ['328_5'])]
    assert main([str(p)]) == 1
    assert '[lookup_sai_dong_cot] 1 công thức cột Trạng thái ở Chi tiết trỏ/ghép sai sheet/cột/dòng của thửa' in capsys.readouterr().out


def test_lookup_dynamic_offset_indirect_blocks(tmp_path, capsys):
    """Tham chiếu động OFFSET/INDIRECT ở cột lookup Chi tiết chặn lookup_tham_chieu_dong.

    Trước đây =OFFSET('Đất NN'!C4,1,0) đạt hẳn: tham chiếu một ô trích được là ô neo đúng của thửa
    nhưng giá trị lặng lẽ là Trạng thái thửa dòng dưới; ô đúng kèm &INDIRECT("P6") cũng đạt, còn
    INDIRECT chuỗi đích đúng bị xếp nhầm hằng số. Đích của OFFSET/INDIRECT không kiểm chứng được
    theo khuôn tham chiếu trực tiếp (INDIRECT chuỗi còn không theo chèn dòng/đổi tên sheet) nên
    chặn cả khi đích hiện đúng. INDEX/MATCH theo mã ở đúng sheet nguồn, chữ OFFSET( trong chuỗi
    ký tự và named range trỏ ô đúng giữ như cũ, không chặn nhầm.
    """
    from openpyxl.workbook.defined_name import DefinedName

    from scripts.kiem_tra_sheet_tdp import main
    p = _make_file(tmp_path, [_row(328, i) for i in range(1, 9)])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết']['C4'] = "=OFFSET('Đất NN'!C4,1,0)"                       # 328_1 neo đúng, dịch xuống thửa khác
    wb['Chi tiết']['P5'] = "='Đất NN'!P5&INDIRECT(\"P6\")"                  # 328_2 ô đúng kèm INDIRECT dòng dưới
    wb['Chi tiết']['Q6'] = "=INDIRECT(\"'Đất NN'!Q6\")"                     # 328_3 đích đúng nhưng động theo chuỗi
    wb['Chi tiết']['B7'] = "=OFFSET(F7,0,0)&\"_\"&G7"                       # 328_4 Tờ thửa một nửa qua OFFSET
    wb['Chi tiết']['C8'] = "=OFFSET('Đất NN'!C8,0,0)"                       # 328_5 đích đúng nhưng vẫn động
    wb['Chi tiết']['P9'] = "=INDEX('Đất NN'!P:P,MATCH($B9,'Đất NN'!$B$4:$B$11,0))"  # 328_6 INDEX/MATCH theo mã: hợp lệ
    wb['Chi tiết']['Q10'] = "=IF('Đất NN'!Q10=\"OFFSET(\",\"\",'Đất NN'!Q10)"        # 328_7 chữ trong chuỗi: hợp lệ
    wb.defined_names['TrangThaiNguon'] = DefinedName(name='TrangThaiNguon', attr_text="'Đất NN'!$C$11")
    wb['Chi tiết']['C11'] = '=TrangThaiNguon'                               # 328_8 named range: chỉ cảnh báo như cũ
    wb.save(p)
    report = validate_sheet(p)
    assert not report['ok']
    dong = {x['cot']: x for x in report['loi'] if x['loai'] == 'lookup_tham_chieu_dong'}
    assert dong['Trạng thái']['ma'] == ['328_1', '328_5']
    assert dong['Ghi chú']['ma'] == ['328_2']
    assert dong['In lại']['ma'] == ['328_3']
    assert dong['Tờ thửa']['ma'] == ['328_4']
    assert all(x['giai_thich'] and x['goi_y'] for x in dong.values())
    assert report['tom_tat']['nhom_loi_chan'] == {'lookup_tham_chieu_dong': 4}
    canh_bao = [x for x in report['canh_bao'] if x['loai'] == 'lookup_khong_tro_nguon']
    assert [(x['cot'], x['ma']) for x in canh_bao] == [('Trạng thái', ['328_8'])]
    assert main([str(p)]) == 1
    assert '[lookup_tham_chieu_dong] 2 ô lookup cột Trạng thái ở Chi tiết dùng tham chiếu động OFFSET/INDIRECT' in capsys.readouterr().out
