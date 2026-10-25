"""Giao diện rà soát ghi ngược vào ra_soat.xlsx: update_review giữ định dạng/dropdown, Bước 5 đọc được như sửa bằng Excel."""

from datetime import date

import openpyxl
import pytest

from conftest import load_script
from ocr import review


def _row(_id, ma, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}})
    r.update(kw)
    return r


def test_update_review_roundtrip(tmp_path):
    rows = [_row('HS1#1', 'HS1', C='AB 444 429', H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), AA=86.3),
            _row('HS2#1', 'HS2', C='CD 000001', D=date(2020, 1, 1), H='TRAN THI GIA', I='000000000002', J=date(1980, 2, 2))]
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, rows, [], {'HS1': (1, 1), 'HS2': (1, 1)})

    full = review.read_review(p, full=True)
    assert full[0]['_row'] == 2 and full[0]['_file_gcn'] == 'HS1-GCN.pdf' and 'D' in full[0]['_yellow'] and 'C' not in full[0]['_yellow']
    assert full[0]['_phan_loai'] == 'Thiếu D' and 'Cột D trống' in full[0]['_issues']

    n, m = review.update_review(p, {'HS1#1': {'C': 'AB 344129', 'D': date(2003, 10, 6), '_trang_thai': review.STATUS_DA, '_ghi_chu': 'Sửa theo ảnh'},
                                     'HS2#1': {'_trang_thai': review.STATUS_LOAI, '_ghi_chu': 'Thẻ rác'}},
                                new_rows=[{'_ma_ho_so': 'HS2', 'H': 'Lê Văn Giả', 'I': '000000000003', 'J': date(1990, 5, 5)}],
                                backup_dir=tmp_path / 'bk')
    assert (n, m) == (2, 1) and list((tmp_path / 'bk').glob('*.xlsx'))
    with pytest.raises(KeyError):
        review.update_review(p, {'KHONG#9': {'C': 'x'}})

    got = review.read_review(p)
    assert [r['_id'] for r in got] == ['HS1#1', 'HS2#1', 'HS2#tay1']
    assert got[0]['C'] == 'AB 344129' and got[0]['D'] == date(2003, 10, 6) and got[0]['_trang_thai'] == review.STATUS_DA
    assert got[1]['_trang_thai'] == review.STATUS_LOAI and got[2]['H'] == 'Lê Văn Giả' and got[2]['_trang_thai'] == review.STATUS_DA
    ws = openpyxl.load_workbook(p)[review.SHEET]
    hm = review._header_map(ws)
    assert ws.cell(2, hm['D · Ngày cấp GCN']).number_format == 'dd/mm/yyyy' and ws.cell(4, hm['I · Số định danh / CCCD']).number_format == '@'
    assert ws.cell(2, hm['D · Ngày cấp GCN']).fill.fgColor.rgb == 'FFFFFF00'      # ô vàng còn nguyên
    assert any('C2' in str(dv.sqref) for dv in ws.data_validations.dataValidation)  # dropdown còn

    # Bước 5 ghép như sửa bằng Excel
    exporter = load_script('5_export_ocr_report.py')
    out, removed, unreviewed = exporter.merge_review(rows, got)
    assert unreviewed == 0 and len(removed) == 1 and [r['_id'] for r in out] == ['HS1#1', 'HS2#tay1']
    assert out[0]['_issues'][0].startswith('Người kiểm sửa: C: AB 444 429 → AB 344129')
