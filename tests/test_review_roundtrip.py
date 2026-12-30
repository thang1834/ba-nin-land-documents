"""Vòng rà soát: Bước 4 ghi ra_soat.xlsx → người kiểm sửa → Bước 5 lấy giá trị đã sửa, ghi cũ → mới, loại bỏ, thêm tay."""

from datetime import date, datetime

import openpyxl

from conftest import load_script
from ocr import review


def _row(_id, ma, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}})
    r.update(kw)
    return r


def test_review_roundtrip(tmp_path):
    rows = [
        _row('HS1#1', 'HS1', C='AB 400 400', H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), AA=86.3),
        _row('HS1#2', 'HS1', H='', I='', J=''),
        _row('HS2#1', 'HS2', C='CD 000001', D=date(2020, 1, 1), H='TRAN THI GIA', I='000000000002', J=date(1980, 2, 2)),
    ]
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, rows, [{'ma_ho_so': '', 'ten_file': 'x.pdf', 'trang_thai': 'bo_qua', 'ly_do': 'sai', 'canh_bao': ''}],
                        {'HS1': (1, 1), 'HS2': (1, 1)})
    wb = openpyxl.load_workbook(p)
    ws = wb[review.SHEET]
    hdr = [c.value for c in ws[1]]
    col = lambda prefix: hdr.index(next(h for h in hdr if h.startswith(prefix))) + 1  # noqa: E731
    assert ws.cell(2, 1).value == 'HS1#1' and ws.cell(2, 3).value == review.STATUS_PENDING
    assert ws.cell(2, col('I ·')).number_format == '@' and ws.cell(2, col('D ·')).fill.fgColor.rgb == 'FFFFFF00'
    # Người kiểm sửa
    ws.cell(2, col('C ·')).value = 'AB 300100'
    ws.cell(2, col('D ·')).value = datetime(2003, 10, 6)
    ws.cell(2, 3).value = review.STATUS_DONE
    ws.cell(2, 4).value = 'Sửa theo ảnh'
    ws.cell(3, 3).value = review.STATUS_REJECTED
    ws.cell(3, 4).value = 'Thẻ rác'
    ws.cell(4, col('I ·')).value = None                      # xóa giá trị máy đọc sai
    ws.cell(4, 3).value = review.STATUS_DONE
    ws.append(['', 'HS2', review.STATUS_DONE, 'Thêm tay'] + [None] * (len(hdr) - 4))
    ws.cell(ws.max_row, col('H ·')).value = 'Lê Văn Giả'
    wb.save(p)

    reviewed = review.read_review(p)
    assert [r['_trang_thai'] for r in reviewed] == [review.STATUS_DONE, review.STATUS_REJECTED, review.STATUS_DONE, review.STATUS_DONE]
    assert reviewed[0]['D'] == date(2003, 10, 6) and reviewed[0]['I'] == '012345678901'

    exporter = load_script('5_export_ocr_report.py')
    out, removed, unreviewed = exporter.merge_review(rows, reviewed)
    assert unreviewed == 0 and len(removed) == 1 and 'Thẻ rác' in removed[0]['ly_do']
    assert [r['_id'] for r in out] == ['HS1#1', 'HS2#1', 'HS2#tay']
    r1 = out[0]
    assert r1['C'] == 'AB 300100' and r1['D'] == date(2003, 10, 6) and r1['_phan_loai'] == 'Đủ C, D, I, J'
    assert r1['_issues'][0].startswith('Người kiểm sửa: C: AB 400 400 → AB 300100; D: (trống) → 06/10/2003')
    assert 'Ghi chú người kiểm: Sửa theo ảnh' in r1['_issues'] and 'Cột D trống' in r1['_issues']
    r2 = out[1]
    assert r2['I'] == '' and 'I: 000000000002 → (trống)' in r2['_issues'][0] and r2['_phan_loai'] == 'Thiếu I'
    r3 = out[2]
    assert r3['H'] == 'Lê Văn Giả' and r3['AY'] == 'Loại 4' and r3['_rel'] == 'Dòng người kiểm thêm tay'
    # Đạt chuẩn = Đã kiểm + đủ C, D, I, J: HS1#1 đạt; HS2#1 thiếu I; dòng thêm tay thiếu C, D, I, J
    assert [r['_ly_do_chua_dat'] for r in out] == ['', 'Thiếu I', 'Thiếu C, D, I, J']
    dat, chua = exporter.split_set_standard(out)
    assert [r['_id'] for r in dat] == ['HS1#1'] and [r['_id'] for r in chua] == ['HS2#1', 'HS2#tay']
    # Dòng chưa kiểm được đếm; lý do ghi cả chưa kiểm lẫn thiếu cột
    reviewed[0]['_trang_thai'] = review.STATUS_PENDING
    reviewed[2]['_trang_thai'] = review.STATUS_PENDING
    out2, _, unreviewed2 = exporter.merge_review(rows, reviewed)
    assert unreviewed2 == 2 and out2[0]['_ly_do_chua_dat'] == 'Chưa kiểm' and out2[1]['_ly_do_chua_dat'] == 'Chưa kiểm; Thiếu I'
    assert not out2[0]['_issues'][0].startswith('CHƯA')              # lý do không chen vào ghi chú người kiểm
    assert exporter.split_set_standard(out2)[0] == []


def test_row_color(tmp_path):
    du = dict(C='AB 400400', D=date(2020, 1, 1), H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), T='5', U='12', AA=86.3,
              _issues=[])
    rows = [
        _row('HS1#1', 'HS1', **du),                                                   # đủ, không vấn đề → không tô
        _row('HS1#2', 'HS1', **dict(du, _file_gt='')),                                # hồ sơ thiếu GT → đỏ
        _row('HS1#3', 'HS1', **dict(du, _phan_loai='Chưa OCR xong')),                 # trang chưa OCR → đỏ
        _row('HS1#4', 'HS1', **dict(du, _rel='Trên GCN, thiếu GT')),                  # người không có thẻ → đỏ
        _row('HS1#5', 'HS1', **dict(du, H='', I='', J='')),                           # GT quét được nhưng trống hết → đỏ
        _row('HS1#6', 'HS1', **dict(du, D='')),                                       # thiếu trường quan trọng → vàng
        _row('HS1#7', 'HS1', **dict(du, _issues=['Cột H đọc mờ (độ tin cậy thấp), đối chiếu ảnh'])),   # đọc mờ → vàng
        _row('HS1#8', 'HS1', **dict(du, _fields_src={'E': {'conf': 50}})),            # đọc lại viết tay khác → vàng
    ]
    assert [review.warning_level(r) for r in rows] == ['', 'do', 'do', 'do', 'do', 'vang', 'vang', 'vang']
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, rows, [], {'HS1': (1, 1)})
    ws = openpyxl.load_workbook(p)[review.SHEET]
    assert ws.cell(2, 1).fill.fgColor.rgb != review.ROW_RED.fgColor.rgb
    assert ws.cell(3, 1).fill.fgColor.rgb == review.ROW_RED.fgColor.rgb
    assert ws.cell(7, 1).fill.fgColor.rgb == review.ROW_YELLOW.fgColor.rgb
    # Màu hàng không làm read_review nhầm ô vàng: hàng vàng chỉ có ô D tô vàng đậm
    assert [r['_yellow'] for r in review.read_review(p, full=True)][5] == {'D'}


def test_row_color_xanh():
    du = dict(C='AB 400400', D=date(2020, 1, 1), H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), T='5', U='12', AA=86.3,
              _issues=[])
    cases = [
        (dict(_issues=['Số giấy tờ trên GCN (120000019) khác GT (024058000021); nhập theo GT']), ''),       # CMND cũ → CCCD: không tính
        (dict(_issues=['Số giấy tờ trên GCN (024058000022) khác GT (024058000021); nhập theo GT']), 'xanh'),
        (dict(_rel='Chủ trên GCN (tên GCN đọc là "Võ Văn Soát", gần giống thẻ — xem ảnh)'), 'xanh'),
        (dict(_rel='Chỉ có GT, chưa thấy tên trên GCN'), 'xanh'),
        (dict(_issues=['Chủ cũ trên GCN (trước biến động chuyển quyền), không lập dòng: A']), 'xanh'),
        (dict(AB='ODT: Nhận thừa kế đất được Công nhận quyền sử dụng đất'), 'xanh'),
        (dict(AB='ODT: Nhận thừa kế', D=''), 'xanh'),                                                       # xanh trên vàng
        (dict(AB='ODT: Nhận thừa kế', _rel='Trên GCN, thiếu GT'), 'do'),                                   # đỏ trên xanh
    ]
    got = [review.warning_level(_row('HS#1', 'HS', **dict(du, **kw))) for kw, _ in cases]
    assert got == [want for _, want in cases]


def test_read_review_khong_quet_lai_ca_sheet_o_moi_dong(tmp_path, monkeypatch):
    """read_review đi bằng iter_rows: max_column (openpyxl quét mọi ô của sheet) không bị tính lại ở mỗi dòng — bảng rà soát 1.500 dòng
    từng mất 6 giây mỗi lần mở / sau mỗi lần lưu."""
    from openpyxl.worksheet.worksheet import Worksheet
    rows = [_row(f'HS{i}#1', f'HS{i}', C=f'AB {i:06d}') for i in range(40)]
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, rows, [], {f'HS{i}': (1, 1) for i in range(40)})
    goc, dem = Worksheet.max_column, []
    monkeypatch.setattr(Worksheet, 'max_column', property(lambda self: dem.append(1) or goc.fget(self)))
    assert len(review.read_review(p, full=True)) == 40 and len(dem) < 10
