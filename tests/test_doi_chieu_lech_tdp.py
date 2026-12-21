"""Dry-run diff of Chi tiết vs the Đất ở/Đất NN split sheets (#1079) — fake data, Mỏ Thổ layout.

Mỏ Thổ 20/12/2026: Chi tiết status/note/reprint are static values (C/O/P), owner
(J) is an ArrayFormula looking up the Quy chủ sheet — the fixture keeps that
column layout, with no real data.
"""

import csv
import json
import re
import zipfile
from xml.sax.saxutils import escape

import openpyxl
from openpyxl.worksheet.formula import ArrayFormula

from trung_tam.doi_chieu_lech_tdp import doi_chieu

# 16 columns A–P: C status, J owner, O note, P reprint (Mỏ Thổ layout).
HEADERS = ['STT', 'Tờ thửa', 'Trạng thái', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất',
           'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết',
           'Diện tích (m²)', 'Mã loại đất', 'Mã GCN', 'Ghi chú', 'In lại']
SHEET_NAMES = ('Chi tiết', 'Đất ở', 'Đất NN')


def _row(sheet_no, parcel_no, owner='Chủ Giả', status='', note='', reprint='', land_code='LUC'):
    return [None, f'{sheet_no}_{parcel_no}', status, 'Việt Yên', 'Xã Giả', sheet_no, parcel_no, sheet_no, parcel_no, owner,
            'Thôn Giả', 100.0, land_code, '', note, reprint]


def _make_file(tmp_path, detail=(), residential=(), agricultural=()):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in zip(SHEET_NAMES, (detail, residential, agricultural), strict=True):
        ws = wb.create_sheet(name)
        ws.append([''] * len(HEADERS))
        ws.append(HEADERS)
        for row in rows:
            ws.append(row)
    p = tmp_path / 'TDP_Gia.xlsx'
    wb.save(p)
    return p


def _attach_cached_values(path, cached):
    """Attach cached values to formula cells {(sheet, cell): value}, as a calculated file has.

    openpyxl writes formulas without cached values; patch the zip XML to mimic a real Drive download.
    """
    out = path.with_name('TDP_Gia_luu.xlsx')
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zout:
        for entry in zin.infolist():
            data = zin.read(entry.filename)
            m = re.fullmatch(r'xl/worksheets/sheet(\d+)\.xml', entry.filename)
            if m:
                sheet_name = SHEET_NAMES[int(m.group(1)) - 1]
                xml = data.decode('utf-8')
                for (sheet, cell), value in cached.items():
                    if sheet != sheet_name:
                        continue
                    xml, n = re.subn(rf'<c r="{cell}"[^>]*>(<f[^>]*>.*?</f>)(?:<v\s*/>|<v>.*?</v>)</c>',
                                     rf'<c r="{cell}" t="str">\1<v>{escape(value)}</v></c>', xml)
                    assert n == 1, f'could not patch cell {sheet}!{cell}'
                data = xml.encode('utf-8')
            zout.writestr(entry, data)
    return out


def test_mismatch_four_columns_grouped_by_column_and_sheet(tmp_path):
    residential = [_row(251, 10, owner='Chủ A', status='đã thu đơn', reprint='đã in', land_code='ONT')]
    agricultural = [_row(252, 20, owner='Chủ B', reprint='chưa in'),
              _row(252, 21, owner='Chủ D', status='đã thu đơn')]
    detail = [_row(251, 10, owner='Chủ A', status='đã scan gcn', note='Không biết',
                      reprint='đã in', land_code='ONT'),                      # status + note mismatch
                _row(252, 20, owner='Chủ C', reprint='đã in'),                  # static owner + reprint mismatch
                _row(252, 21, owner='  Chủ D  ', status='đã thu đơn')]     # extra whitespace: matches
    report = doi_chieu(_make_file(tmp_path, detail, residential, agricultural))
    assert not report['ok'] and report['loi_cau_truc'] == [] and report['canh_bao'] == []
    stats = report['thong_ke']
    assert (stats['o_lech'], stats['thua_lech'], stats['thua_doi_chieu']) == (4, 2, 3)
    assert stats['lech_theo_cot'] == {'Trạng thái': 1, 'Ghi chú': 1, 'In lại': 1, 'Thông tin chủ': 1}
    assert stats['lech_theo_sheet_nguon'] == {'Đất ở': 2, 'Đất NN': 2}
    assert stats['lech_theo_cot_va_sheet']['Ghi chú'] == {'Đất ở': 1, 'Đất NN': 0}
    owner_mismatch = next(x for x in report['lech'] if x['cot'] == 'Thông tin chủ')
    assert owner_mismatch == {'ma': '252_20', 'cot': 'Thông tin chủ', 'sheet_nguon': 'Đất NN',
                        'ma_loai_dat': 'LUC', 'gia_tri_chi_tiet': 'Chủ C', 'gia_tri_nguon': 'Chủ B',
                        'dang_chi_tiet': 'tinh', 'dang_nguon': 'tinh',
                        'dong_chi_tiet': 4, 'dong_nguon': 3}


def test_formula_owner_reads_cached_value_and_static_owner_flagged(tmp_path):
    residential = [_row(251, 10, owner='Chủ A', status='')]
    agricultural = [_row(252, 20, owner='Chủ B', reprint='chưa in')]
    d1 = _row(251, 10, owner='Chủ A')
    d1[9] = ArrayFormula('J3', 'INDEX(QuyChu,MATCH(1,1,0))')    # owner via Quy chủ lookup, cached value matches source
    d1[2] = "='Đất ở'!C3"                                       # formula status, cached value differs from source
    d2 = _row(252, 20, owner='Chủ B')                            # static owner matches, but another row uses a formula
    d2[15] = "='Đất NN'!P3"                                     # formula reprint with no cached value yet
    p = _attach_cached_values(_make_file(tmp_path, [d1, d2], residential, agricultural),
                         {('Chi tiết', 'J3'): 'Chủ A', ('Chi tiết', 'C3'): 'đã in'})
    report = doi_chieu(p)
    assert [(x['ma'], x['cot'], x['dang_chi_tiet'], x['gia_tri_chi_tiet']) for x in report['lech']] == \
        [('251_10', 'Trạng thái', 'cong_thuc', 'đã in')]
    warnings = {x['loai']: x for x in report['canh_bao']}
    assert warnings['chu_tinh']['ma'] == ['252_20']
    assert warnings['khong_doc_duoc_gia_tri']['muc'] == [
        {'ma': '252_20', 'cot': 'In lại', 'sheet_nguon': 'Đất NN', 'phia': 'chi_tiet'}]
    assert not report['ok']                                          # one real mismatch remains


def test_duplicates_missing_extra_and_broken_rows_do_not_crash(tmp_path):
    residential = [_row(260, 3), _row(261, 1), _row(262, 1)]
    agricultural = [_row(260, 1), _row(260, 1),                      # duplicate within sheet
              _row(260, 2),                                     # missing from Chi tiết
              _row(262, 1),                                     # duplicate across Đất ở / Đất NN
              ['TDP CŨ: GIẢ'],                                   # section separator row: skipped
              _row(260, 'x'),                                   # non-numeric parcel: broken row
              _row('', 5)]                                      # missing sheet number: broken row
    detail = [_row(260, 3), _row(260, 4),                    # 260_4 extra in Chi tiết
                _row(260, 1), _row(262, 1),                    # duplicated source: own error, no stacked extra report
                _row(261, 1), _row(261, 1)]                    # duplicate in Chi tiết: no stacked missing report
    report = doi_chieu(_make_file(tmp_path, detail, residential, agricultural))
    assert not report['ok'] and report['lech'] == []                     # the only clean parcel 260_3 matches
    errors = {(x['loai'], x['ma']) for x in report['loi_cau_truc'] if isinstance(x.get('ma'), str)}
    assert {('ma_trung', '260_1'), ('ma_trung', '261_1'), ('ma_trung_giua_sheet_nguon', '262_1')} <= errors
    by_kind = {x['loai']: x for x in report['loi_cau_truc'] if x['loai'] in ('thieu_o_chi_tiet', 'thua_o_chi_tiet')}
    assert by_kind['thieu_o_chi_tiet']['ma'] == ['260_2']
    assert by_kind['thua_o_chi_tiet']['ma'] == ['260_4']
    broken = [(x['sheet'], x['to'], x['thua']) for x in report['loi_cau_truc'] if x['loai'] == 'dong_hong']
    assert broken == [('Đất NN', '260', 'x'), ('Đất NN', '', '5')]
    assert report['thong_ke']['dong_hong'] == 2
    assert report['thong_ke']['dong_bo_qua']['Đất NN'] == 1


def test_missing_sheet_and_column(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Chi tiết'
    ws.append([''] * len(HEADERS))
    ws.append([t if t != 'Ghi chú' else 'Ghi chu' for t in HEADERS])   # Ghi chú column header missing
    ws.append(_row(251, 10))
    p = tmp_path / 'broken.xlsx'
    wb.save(p)
    report = doi_chieu(p)
    assert not report['ok'] and report['lech'] == []
    errors = {x['loai']: x for x in report['loi_cau_truc']}
    assert errors['thieu_sheet']['sheet'] == ['Đất ở', 'Đất NN']
    assert errors['thieu_cot'] == {'loai': 'thieu_cot', 'sheet': 'Chi tiết', 'cot': ['Ghi chú']}


def test_values_are_case_sensitive(tmp_path):
    report = doi_chieu(_make_file(tmp_path, [_row(251, 10, reprint='Đã in')], [],
                         [_row(251, 10, reprint='đã in')]))
    assert [(x['ma'], x['cot']) for x in report['lech']] == [('251_10', 'In lại')]


def test_cli_exit_codes_csv_json_and_masked_values(tmp_path, capsys):
    from scripts.doi_chieu_lech_tdp import main
    p = _make_file(tmp_path, [_row(251, 10, owner='Chủ Bí Mật', note='Không biết')], [],
              [_row(251, 10, owner='Chủ Khác')])
    csv_out, json_out = tmp_path / 'lech.csv', tmp_path / 'bao-cao.json'
    assert main([str(p), '--csv', str(csv_out), '--bao-cao', str(json_out)]) == 1
    out = capsys.readouterr().out
    assert 'DRY-RUN' in out and 'LỆCH 251_10 · Ghi chú' in out and 'CÓ LỆCH' in out
    csv_rows = list(csv.DictReader(csv_out.open(encoding='utf-8-sig')))
    assert [(d['ma'], d['cot'], d['gia_tri_chi_tiet']) for d in csv_rows] == [
        ('251_10', 'Ghi chú', 'Không biết'), ('251_10', 'Thông tin chủ', 'Chủ Bí Mật')]
    report = json.loads(json_out.read_text(encoding='utf-8'))
    assert not report['ok'] and report['thong_ke']['o_lech'] == 2

    assert main([str(p), '--csv', str(csv_out), '--bao-cao', str(json_out), '--an-gia-tri']) == 1
    out = capsys.readouterr().out
    assert 'Chủ Bí Mật' not in out and 'Không biết' not in out and '•••' in out
    assert 'Chủ Bí Mật' not in csv_out.read_text(encoding='utf-8-sig')
    assert 'Chủ Bí Mật' not in json_out.read_text(encoding='utf-8')

    matching = _make_file(tmp_path, [_row(251, 10)], [], [_row(251, 10)])
    assert main([str(matching)]) == 0
    assert 'KHÔNG LỆCH' in capsys.readouterr().out
    assert main([str(tmp_path / 'khong-co.xlsx')]) == 2
