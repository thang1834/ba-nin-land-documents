"""Sổ bàn giao báo cáo Bước 5 (scripts/ban_giao.py, 14/11/2026): đọc / ghi / bỏ đánh dấu, dấu nội dung hồ sơ, hồ sơ của một báo cáo (kiem.json
hoặc DoiChieu của báo cáo cũ); Bước 5 mặc định không xuất lại hồ sơ đã bàn giao, đợt _dot<N>, cảnh báo hồ sơ sửa sau bàn giao, bản bổ
sung (--chi-sua-sau-ban-giao), xuất cả (--ke-ca-da-ban-giao). Dữ liệu bịa, OCR giả (test_ocr_theo_don_vi), không gọi LibreOffice."""

import json
import sys
from datetime import date
from pathlib import Path

import openpyxl
import pytest

import ban_giao
import config
from conftest import load_script
from ocr import ingest, review
from test_ocr_theo_don_vi import DV, PHIEN, P, _chay, _chuan_bi

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'ui'))          # core.commands


def _dong(ma, n=1, tt=review.STATUS_DONE, **kw):
    r = {'_id': f'{ma}#{n}', '_ma_ho_so': ma, '_trang_thai': tt, '_ghi_chu_kiem': ''}
    r.update({c: '' for c in ban_giao.DATA_COLUMNS})
    r.update(kw)
    return r


def test_content_fingerprints_change_with_data_not_review_note():
    a = ban_giao.content_fingerprints([_dong('HS1', 1, H='A'), _dong('HS1', 2, H='B'), _dong('HS2', H='C')])
    assert set(a) == {'HS1', 'HS2'} and len(a['HS1']) == 16
    assert ban_giao.content_fingerprints([_dong('HS1', 2, H='B'), _dong('HS1', 1, H='A')])['HS1'] == a['HS1']          # không theo thứ tự dòng
    assert ban_giao.content_fingerprints([_dong('HS1', 1, H='A', _ghi_chu_kiem='x'), _dong('HS1', 2, H='B')])['HS1'] == a['HS1']
    assert ban_giao.content_fingerprints([_dong('HS1', 1, H='A'), _dong('HS1', 2, H='B', D=date(2020, 1, 2))])['HS1'] != a['HS1']
    assert ban_giao.content_fingerprints([_dong('HS1', 1, H='A'), _dong('HS1', 2, H='B', tt=review.STATUS_REJECTED)])['HS1'] != a['HS1']


def test_ledger_write_read_replace_remove(tmp_path):
    p = tmp_path / 'ban_giao' / ban_giao.FILE_NAME
    assert ban_giao.read_entries(p) == []
    hs = {'HS2': {'phien': 'ocr_x', 'thon': 'X', 'dong': 2, 'dau': 'd2'}, 'HS1': {'phien': 'ocr_x', 'thon': 'X', 'dong': 1, 'dau': 'd1'}}
    assert ban_giao.mark_report_handed_over(p, 'dot/ocr_x/bao_cao/A.xlsx', hs, date(2026, 11, 14), '  Anh   Nam ') == 2
    d = ban_giao.read_entries(p)
    assert [x['ma'] for x in d] == ['HS1', 'HS2'] and d[0]['ngay'] == '2026-11-14' and d[0]['ghi_chu'] == 'Anh Nam' and d[0]['dong'] == '1'
    ban_giao.mark_report_handed_over(p, 'dot/ocr_x/bao_cao/A.xlsx', hs, date(2026, 11, 15))         # đánh dấu lại: thay, không nhân dòng
    assert len(ban_giao.read_entries(p)) == 2 and ban_giao.read_entries(p)[0]['ngay'] == '2026-11-15'
    ban_giao.mark_report_handed_over(p, 'dot/ocr_x/bao_cao/B.xlsx', {'hs1': {'phien': 'ocr_x', 'dong': 1, 'dau': 'd9'}}, date(2026, 11, 20))
    so = ban_giao.latest_by_record(ban_giao.read_entries(p))
    assert so[ban_giao.record_key('HS1')]['bao_cao'].endswith('B.xlsx') and so[ban_giao.record_key('HS1')]['dau'] == 'd9'   # lần mới nhất
    assert ban_giao.report_summaries(ban_giao.read_entries(p))['dot/ocr_x/bao_cao/A.xlsx']['so_ho_so'] == 2
    assert ban_giao.unmark_report(p, 'dot/ocr_x/bao_cao/B.xlsx') == 1 and ban_giao.unmark_report(p, 'khong_co.xlsx') == 0
    assert so != ban_giao.latest_by_record(ban_giao.read_entries(p)) and len(ban_giao.read_entries(p)) == 2
    assert any((p.parent / 'sao_luu').glob('so_ban_giao_*.xlsx'))
    p.write_bytes(b'hong')
    with pytest.raises(ValueError, match='không đọc được'):
        ban_giao.read_entries(p)


def test_report_records_old_report_reads_reconciliation(tmp_path):
    """Báo cáo xuất trước 14/11/2026 (kiem.json không có "ho_so"): hồ sơ = dòng DoiChieu có STT; báo cáo gom lấy thôn ở ghi chú."""
    f = tmp_path / 'bc.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'DoiChieu'
    for i, (ma, gc) in enumerate([('HS1', 'Thôn: An Đức | x'), ('HS1', 'Thôn: An Đức'), ('HS2', 'y')], 6):
        ws.cell(i, 1).value, ws.cell(i, 2).value, ws.cell(i, 13).value = i - 5, ma, gc
    ws.cell(9, 2).value, ws.cell(9, 12).value = 'HS9', 'Bỏ qua / lỗi'          # dòng bỏ qua: không STT
    wb.save(f)
    assert ban_giao.report_records(f, {'batch_id': 'ocr_an_duc'}) == {
        'HS1': {'phien': 'ocr_an_duc', 'thon': 'An Đức', 'dong': 2, 'dau': ''}, 'HS2': {'phien': 'ocr_an_duc', 'thon': '', 'dong': 1, 'dau': ''}}
    assert ban_giao.report_records(f, {'batch_id': 'a, b'})['HS1']['phien'] == ''
    assert ban_giao.report_records(f, {'ho_so': {'X': {'dong': 1}}}) == {'X': {'dong': 1}}


def _chay5(td, monkeypatch, capsys, *them, thu_muc='bc'):
    """Chạy Bước 5 → (log, báo cáo mới | None khi dừng). folder: thư mục ra (hai báo cáo cùng tên trong cùng phút thì Bước 5 không đè)."""
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', '--dot', PHIEN, '--khong-cap-nhat-so',
                                      '--out-dir', str(td['BATCH'] / thu_muc), *them])
    capsys.readouterr()
    try:
        load_script('5_export_ocr_report.py').main()
    except SystemExit as e:
        return capsys.readouterr().out + str(e), None
    out = capsys.readouterr().out
    bc = max((td['BATCH'] / thu_muc).glob('*.xlsx'), key=lambda f: f.stat().st_mtime_ns)
    return out, bc


def _ma_trong(bc):
    dc = openpyxl.load_workbook(bc)['DoiChieu']
    xuat = sorted({dc.cell(r, 2).value for r in range(6, dc.max_row + 1) if isinstance(dc.cell(r, 1).value, int)})
    bo = {dc.cell(r, 2).value: dc.cell(r, 13).value for r in range(6, dc.max_row + 1) if dc.cell(r, 12).value == 'Bỏ qua / lỗi'}
    return xuat, bo


def test_buoc5_khong_xuat_lai_ho_so_da_ban_giao(b4, dia_ban_tam, monkeypatch, capsys):
    _chuan_bi(b4, monkeypatch, [])
    ingest.save_upload([('HS1 - GCN.pdf', P('1g')), ('HS2 - GCN.pdf', P('2g')), ('HS4 - GCN.pdf', P('4g'))], dia_ban_tam.ocr_source_folder(DV))
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.batch_folder(PHIEN)
    review.update_review(td['REVIEW'], {'HS1#1': {'_trang_thai': review.STATUS_DONE}, 'HS2#1': {'_trang_thai': review.STATUS_DONE}})
    out, bc1 = _chay5(td, monkeypatch, capsys, '--tach-chua-dat')
    assert bc1 is not None and '_dot' not in bc1.name and '2 hồ sơ trong báo cáo — mang đi bàn giao thì bấm' in out, out
    kiem = json.loads((td['LOG'] / f'{bc1.stem}_kiem.json').read_text(encoding='utf-8'))
    assert set(kiem['ho_so']) == {'HS1', 'HS2'} and kiem['ho_so']['HS1']['phien'] == PHIEN and kiem['ho_so']['HS1']['thon'] == DV
    assert kiem['ho_so']['HS1']['dau'] and kiem['pham_vi'] == 'chua-ban-giao' and kiem['da_ban_giao_bo'] == 0
    # đánh dấu đã bàn giao (như nút trên giao diện)
    so = ban_giao.ledger_path()
    rel = bc1.relative_to(dia_ban_tam.LOCALITY_DIR).as_posix()
    assert ban_giao.mark_report_handed_over(so, rel, ban_giao.report_records(bc1, kiem), date(2026, 11, 14), 'VPĐK') == 2
    # rà soát tiếp: HS4 đã kiểm, HS1 sửa sau bàn giao
    review.update_review(td['REVIEW'], {'HS4#1': {'_trang_thai': review.STATUS_DONE}, 'HS1#1': {'H': 'NGUYỄN VĂN SỬA'}})
    out, bc2 = _chay5(td, monkeypatch, capsys)
    assert bc2.name.startswith(f'BaoCao_ThuThap_OCR_{config.normalize_name(DV)}_dot2_'), bc2.name
    assert '2 hồ sơ đã bàn giao — không xuất lại' in out and '↳ 2 hồ sơ bàn giao ngày 14/11/2026 — ' + bc1.name in out, out
    assert '⚠ 1 hồ sơ đã bàn giao bị sửa sau đó trong bảng rà soát — xuất bản bổ sung: --chi-sua-sau-ban-giao' in out and '↳ HS1 (bàn giao 14/11/2026)' in out, out
    xuat, bo = _ma_trong(bc2)
    assert xuat == ['HS4'] and set(bo) == {'HS1', 'HS2'}, (xuat, bo)
    assert bo['HS1'].startswith(f'Đã bàn giao ngày 14/11/2026 (báo cáo {bc1.name}) — bảng rà soát đã sửa sau đó — không xuất lại')
    assert 'đã sửa sau đó' not in bo['HS2']
    kiem2 = json.loads((td['LOG'] / f'{bc2.stem}_kiem.json').read_text(encoding='utf-8'))
    assert set(kiem2['ho_so']) == {'HS4'} and kiem2['da_ban_giao_bo'] == 2 and kiem2['sua_sau_ban_giao'] == ['HS1']
    # bản bổ sung: chỉ HS1
    out, bc3 = _chay5(td, monkeypatch, capsys, '--chi-sua-sau-ban-giao')
    assert '_bo_sung_' in bc3.name and _ma_trong(bc3) == (['HS1'], {}), out
    # xuất cả
    out, bc4 = _chay5(td, monkeypatch, capsys, '--ke-ca-da-ban-giao', thu_muc='bc_tat_ca')
    assert '_dot' not in bc4.name and _ma_trong(bc4)[0] == ['HS1', 'HS2', 'HS4'] and 'không xuất lại' not in out, out
    # bàn giao cả HS4 + bản sửa HS1 → không còn gì: dừng, không tạo file
    ban_giao.mark_report_handed_over(so, bc4.relative_to(dia_ban_tam.LOCALITY_DIR).as_posix(),
                         ban_giao.report_records(bc4, json.loads((td['LOG'] / f'{bc4.stem}_kiem.json').read_text(encoding='utf-8'))),
                         date(2026, 11, 15))
    out, _ = _chay5(td, monkeypatch, capsys)
    assert '✗ Không còn hồ sơ nào chưa bàn giao để xuất (3 hồ sơ đã bàn giao)' in out, out
    out, _ = _chay5(td, monkeypatch, capsys, '--chi-sua-sau-ban-giao')
    assert '✗ Không có hồ sơ đã bàn giao nào bị sửa sau lần bàn giao' in out, out


def test_buoc5_so_hong_dung_co_cach_sua(b4, dia_ban_tam, monkeypatch, capsys):
    _chuan_bi(b4, monkeypatch, [])
    ingest.save_upload([('HS1 - GCN.pdf', P('1g'))], dia_ban_tam.ocr_source_folder(DV))
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.batch_folder(PHIEN)
    review.update_review(td['REVIEW'], {'HS1#1': {'_trang_thai': review.STATUS_DONE}})
    p = ban_giao.ledger_path()
    p.parent.mkdir(parents=True)
    p.write_bytes(b'hong')
    out, bc = _chay5(td, monkeypatch, capsys)
    assert bc is None and 'không đọc được' in out and '--ke-ca-da-ban-giao' in out, out
    out, bc = _chay5(td, monkeypatch, capsys, '--ke-ca-da-ban-giao')
    assert bc is not None, out


def test_build_argv_pham_vi():
    from core import commands
    _, a, w = commands.build_argv(5, {'batch_id': 'ocr_x', 'pham_vi': 'tat-ca'})
    assert '--ke-ca-da-ban-giao' in a and any('đã bàn giao' in x for x in w)
    _, a, _ = commands.build_argv(5, {'batch_id': 'ocr_x', 'pham_vi': 'sua-sau-ban-giao'})
    assert '--chi-sua-sau-ban-giao' in a
    _, a, _ = commands.build_argv(5, {'batch_id': 'ocr_x', 'pham_vi': 'chua-ban-giao'})
    assert '--ke-ca-da-ban-giao' not in a and '--chi-sua-sau-ban-giao' not in a


@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')
