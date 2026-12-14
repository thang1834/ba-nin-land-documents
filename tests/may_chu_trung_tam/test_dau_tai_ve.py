"""Header tải file có dấu phải mã hóa RFC 5987 (docs/quy-uoc-ten-file.md, issue #1041)."""
from urllib.parse import unquote

from trung_tam.routers.tho import _dau_tai_ve


def test_dau_tai_ve_ten_co_dau_ma_hoa_rfc5987():
    dau = _dau_tai_ve('Mỏ Thổ phân loại đất.xlsx')
    assert dau.startswith('attachment; filename="Mo Tho phan loai dat.xlsx"; filename*=UTF-8\'\'')
    assert unquote(dau.split("filename*=UTF-8''", 1)[1]) == 'Mỏ Thổ phân loại đất.xlsx'
    assert dau.isascii()
    assert _dau_tai_ve('PHAN_LOAI_DAT.xlsx') == (
        'attachment; filename="PHAN_LOAI_DAT.xlsx"; filename*=UTF-8\'\'PHAN_LOAI_DAT.xlsx')
