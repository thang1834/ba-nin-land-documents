"""Rà soát C1b — đơn Word Bước 3 (scripts/3_generate_forms.py): tên file đơn trùng nhau giữa hai chủ cùng tên khác CCCD (T1-305, T8-104)
và đơn người dùng đã sửa tay trong Word bị sinh lại đè lên (T1-306 — chốt 29/10/2026: dời đơn cũ khác nội dung sang
bieu_mau/_cu_<giờ>/ trước khi ghi). Chép từ bộ test tái lập của đợt rà soát (test_rs_t1_don_word.py, test_rs_t8a_buoc3.py), giữ ID
trong tên hàm; control là tests/test_buoc3.py::test_don_khong_tao_lai_doi_sang_cu. Dữ liệu toàn bịa."""

import pandas as pd
from docx import Document

import kho
from test_buoc3 import _chay, _don, _so


def test_hai_chu_cung_ten_khac_cccd_cung_so_thua_don_sau_de_don_truoc(tmp_path, monkeypatch, capsys):
    """T1-305: tên đơn NN nhiều thửa `Don_<tên>_<n>_thua.docx` không chứa CCCD hay tờ-thửa → hai chủ CÙNG TÊN, khác CCCD, cùng số thửa
    ghi cùng một tên file; doc.save đè lặng lẽ, `created` đếm 2, LY_DO_CHUA_TAO không ghi gì.
    ĐÚNG mong đợi: mỗi chủ một đơn (tên file phân biệt, ví dụ thêm 4 số cuối CCCD)."""
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    nn = {'Loại đất': 'Đất nông nghiệp', 'Mã loại đất': 'LUC', 'Chủ sử dụng xác minh': 'Nguyễn Văn Hùng'}
    _so(so, {**nn, 'Số CCCD': '000000000001'}, {**nn, 'Số CCCD': '000000000001'},
        {**nn, 'Số CCCD': '000000000002', 'Địa chỉ thường trú': 'TDP Y'}, {**nn, 'Số CCCD': '000000000002', 'Địa chỉ thường trú': 'TDP Y'})
    _chay(monkeypatch, so, out)
    ra = capsys.readouterr().out
    don = _don(out / 'nong_nghiep_1chunhieuthua')
    ly_do = pd.read_excel(out / 'LY_DO_CHUA_TAO_p1.xlsx', sheet_name=None)
    so_dong_ly_do = sum(len(df) for df in ly_do.values())
    assert 'NN 1 chủ nhiều thửa' in ra and '(2 đơn)' in ra, ra            # script báo đã tạo 2 đơn
    assert len(don) == 2, f'thư mục chỉ còn {don} (script báo 2 đơn, LY_DO có {so_dong_ly_do} dòng) — đơn của một chủ bị đè lặng lẽ'
    assert don == ['Don_Nguyễn_Văn_Hùng_2_thua.docx', 'Don_Nguyễn_Văn_Hùng_2_thua_0002.docx']
    assert 'TDP Y' in '\n'.join(c.text for t in Document(out / 'nong_nghiep_1chunhieuthua' / don[1]).tables
                                for r in t.rows for c in r.cells) + '\n'.join(
        p.text for p in Document(out / 'nong_nghiep_1chunhieuthua' / don[1]).paragraphs)
    assert 'trùng tên' in ra
    _chay(monkeypatch, so, out)                                            # chạy lại, sổ không đổi: tên giữ nguyên, không dời gì
    assert _don(out / 'nong_nghiep_1chunhieuthua') == don and not list(out.glob('_cu_*'))


def test_hai_chu_cung_ten_khac_cccd_cung_so_thua_de_don(tmp_path, monkeypatch, capsys):
    """T8-104: hai chủ nông nghiệp cùng tên 'Nguyễn Văn Giả', CCCD khác nhau, mỗi người 2 thửa → cùng tên file
    Don_Nguyễn_Văn_Giả_2_thua.docx. Hành vi đúng: 2 đơn (tên file phân biệt) khớp số đếm."""
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    nn = {'Loại đất': 'Đất nông nghiệp', 'Mã loại đất': 'LUC', 'Chủ sử dụng xác minh': 'Nguyễn Văn Giả'}
    _so(so, {**nn, 'Số CCCD': '000000000001'}, {**nn, 'Số CCCD': '000000000001'},
        {**nn, 'Số CCCD': '000000000002'}, {**nn, 'Số CCCD': '000000000002'})
    _chay(monkeypatch, so, out)
    log = capsys.readouterr().out
    don = _don(out / 'nong_nghiep_1chunhieuthua')
    assert '(2 đơn)' in log
    assert len(don) == 2, f'log đếm 2 đơn nhưng trên đĩa chỉ có {don}'


def test_don_sua_tay_trong_word_bi_sinh_lai_de_len_khong_co_ban_o_cu(tmp_path, monkeypatch, capsys):
    """T1-306: generate() → doc.save(out_path) đè đơn CÙNG TÊN đang có; doi_don_cu chỉ dời đơn KHÔNG tạo lại. Sổ không đổi nên tên đơn
    giữ nguyên → đơn người dùng đã sửa tay trong Word bị thay bằng bản sinh lại, không có bản ở `_cu_`.
    ĐÚNG mong đợi (chốt): đơn đang có khác nội dung bản sinh lại thì dời vào `_cu_<giờ>/<thư mục>/` trước khi ghi; đơn không đổi thì
    để nguyên (không dời)."""
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    _so(so, {'Chủ sử dụng xác minh': 'A'}, {'Chủ sử dụng xác minh': 'B'})
    _chay(monkeypatch, so, out)
    don = out / 'dat_o' / 'Don_A_To1_Thua1.docx'
    assert don.exists()
    d = Document(don)
    d.add_paragraph('GHI CHÚ SỬA TAY TRONG WORD')
    d.save(don)
    capsys.readouterr()

    _chay(monkeypatch, so, out)                                             # chạy lại Bước 3, sổ không đổi

    van_ban = '\n'.join(p.text for p in Document(don).paragraphs)
    ban_cu = sorted(f for f in out.rglob('*.docx') if '_cu_' in f.as_posix())
    assert 'GHI CHÚ SỬA TAY TRONG WORD' in van_ban or ban_cu, 'đơn sửa tay bị ghi đè lặng lẽ, không có bản cũ ở _cu_'
    assert [f.relative_to(out).parts[1:] for f in ban_cu] == [('dat_o', 'Don_A_To1_Thua1.docx')]     # chỉ đơn đã sửa, không dời đơn B
    assert 'GHI CHÚ SỬA TAY TRONG WORD' in '\n'.join(p.text for p in Document(ban_cu[0]).paragraphs)
    assert 'GHI CHÚ SỬA TAY TRONG WORD' not in van_ban                       # đơn hiện hành là bản sinh từ sổ
    assert '1 đơn đang có khác bản vừa tạo' in capsys.readouterr().out


def test_t1_306_chi_khac_ngay_lap_thi_khong_doi(tmp_path, monkeypatch):
    """T1-306 (bổ sung): đơn đang có chỉ khác bản sinh lại ở ngày lập (chạy lại Bước 3 hôm khác) → không dời sang _cu_, ghi đơn mới."""
    import re
    monkeypatch.delenv(kho.VIEC_ENV, raising=False)
    so, out = tmp_path / 'so.xlsx', tmp_path / 'bm'
    _so(so, {'Chủ sử dụng xác minh': 'A'})
    _chay(monkeypatch, so, out)
    don = out / 'dat_o' / 'Don_A_To1_Thua1.docx'
    d, ngay = Document(don), re.compile(r'ngày\s*\d{1,2}\s*tháng\s*\d{1,2}\s*năm\s*\d{4}')
    doi = 0
    for p in [p for t in d.tables for r in t.rows for c in r.cells for p in c.paragraphs] + list(d.paragraphs):
        if ngay.search(p.text) and p.runs:
            p.runs[0].text, doi = ngay.sub('ngày 1 tháng 1 năm 2020', p.text), doi + 1
            for r in p.runs[1:]:
                r.text = ''
    assert doi
    d.save(don)
    _chay(monkeypatch, so, out)
    assert not list(out.glob('_cu_*'))
    assert '2020' not in '\n'.join(c.text for t in Document(don).tables for r in t.rows for c in r.cells)
