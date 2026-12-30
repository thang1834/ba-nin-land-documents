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
    rows = [_row('HS1#1', 'HS1', C='AB 400 400', H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), AA=86.3),
            _row('HS2#1', 'HS2', C='CD 000001', D=date(2020, 1, 1), H='TRAN THI GIA', I='000000000002', J=date(1980, 2, 2))]
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, rows, [], {'HS1': (1, 1), 'HS2': (1, 1)})

    full = review.read_review(p, full=True)
    assert full[0]['_row'] == 2 and full[0]['_file_gcn'] == 'HS1-GCN.pdf' and 'D' in full[0]['_yellow'] and 'C' not in full[0]['_yellow']
    assert full[0]['_phan_loai'] == 'Thiếu D' and 'Cột D trống' in full[0]['_issues']

    n, m = review.update_review(p, {'HS1#1': {'C': 'AB 300100', 'D': date(2003, 10, 6), '_trang_thai': review.STATUS_DONE, '_ghi_chu': 'Sửa theo ảnh'},
                                     'HS2#1': {'_trang_thai': review.STATUS_REJECTED, '_ghi_chu': 'Thẻ rác'}},
                                new_rows=[{'_ma_ho_so': 'HS2', 'H': 'Lê Văn Giả', 'I': '000000000003', 'J': date(1990, 5, 5)}],
                                backup_dir=tmp_path / 'bk')
    assert (n, m) == (2, 1) and list((tmp_path / 'bk').glob('*.xlsx'))
    with pytest.raises(KeyError):
        review.update_review(p, {'KHONG#9': {'C': 'x'}})

    got = review.read_review(p)
    assert [r['_id'] for r in got] == ['HS1#1', 'HS2#1', 'HS2#tay1']
    assert got[0]['C'] == 'AB 300100' and got[0]['D'] == date(2003, 10, 6) and got[0]['_trang_thai'] == review.STATUS_DONE
    assert got[1]['_trang_thai'] == review.STATUS_REJECTED and got[2]['H'] == 'Lê Văn Giả' and got[2]['_trang_thai'] == review.STATUS_DONE
    ws = openpyxl.load_workbook(p)[review.SHEET]
    hm = review._header_map(ws)
    assert ws.cell(2, hm['D · Ngày cấp GCN']).number_format == 'dd/mm/yyyy' and ws.cell(4, hm['I · Số định danh / CCCD']).number_format == '@'
    assert ws.cell(2, hm['D · Ngày cấp GCN']).fill.fgColor.rgb == 'FFFFFF00'      # ô vàng còn nguyên
    assert any('C2' in str(dv.sqref) for dv in ws.data_validations.dataValidation)  # dropdown còn

    # Bước 5 ghép như sửa bằng Excel
    exporter = load_script('5_export_ocr_report.py')
    out, removed, unreviewed = exporter.merge_review(rows, got)
    assert unreviewed == 0 and len(removed) == 1 and [r['_id'] for r in out] == ['HS1#1', 'HS2#tay1']
    assert out[0]['_issues'][0].startswith('Người kiểm sửa: C: AB 400 400 → AB 300100')


def test_xoa_dong_review_xoa_han_dong_sao_luu_va_buoc5_khong_con(tmp_path):
    """Nút 🗑 trang Rà soát (02/11/2026): xóa hẳn dòng thừa khỏi ra_soat.xlsx — sao lưu trước, định dạng dòng khác còn nguyên, Bước 5
    không còn dòng đó; ID không có / trùng / mtime cũ → lỗi, không xóa gì."""
    rows = [_row('HS1#1', 'HS1', C='AB 1', H='A'), _row('HS1#2', 'HS1', H='B'), _row('HS2#1', 'HS2', H='C')]
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, rows, [], {'HS1': (1, 1), 'HS2': (1, 1)})
    review.update_review(p, {}, new_rows=[{'_ma_ho_so': 'HS1', 'H': 'Thừa'}])
    with pytest.raises(review.ReviewChanged):
        review.delete_review_row(p, 'HS1#2', mtime=p.stat().st_mtime - 5)
    with pytest.raises(KeyError):
        review.delete_review_row(p, 'KHONG#9')
    cu = review.delete_review_row(p, 'HS1#2', backup_dir=tmp_path / 'bk')
    assert cu['ID dòng'] == 'HS1#2' and cu['H · Họ và tên'] == 'B' and len(list((tmp_path / 'bk').glob('*.xlsx'))) == 1
    review.delete_review_row(p, 'HS1#tay1')
    got = review.read_review(p)
    assert [r['_id'] for r in got] == ['HS1#1', 'HS2#1'] and got[1]['H'] == 'C'
    ws = openpyxl.load_workbook(p)[review.SHEET]
    assert ws.cell(3, review._header_map(ws)['D · Ngày cấp GCN']).fill.fgColor.rgb == 'FFFFFF00'   # dòng HS2#1 dời lên giữ ô vàng
    out, _, _ = load_script('5_export_ocr_report.py').merge_review(rows, got)
    assert [r['_id'] for r in out] == ['HS1#1', 'HS2#1']

    review.update_review(p, {}, new_rows=[{'_ma_ho_so': 'HS2', 'H': 'x'}])
    wb = openpyxl.load_workbook(p)
    ws = wb[review.SHEET]
    ws.cell(4, review._header_map(ws)['ID dòng']).value = 'HS2#1'                  # sao chép dòng trong Excel quên đổi ID
    wb.save(p)
    with pytest.raises(ValueError, match='có ở 2 dòng'):
        review.delete_review_row(p, 'HS2#1')
    assert len(review.read_review(p)) == 3
