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
    # Tên Bước 1 tách theo thôn (tuyến tep/tai nhánh thường cũng dùng _dau_tai_ve, không filename= của
    # FileResponse chỉ có filename*): giữ nguyên tên hiển thị, bản ASCII bỏ dấu đúng, giữ hoa/thường.
    dau = _dau_tai_ve('Đông phân loại đất - đã có chủ.xlsx')
    assert dau.startswith('attachment; filename="Dong phan loai dat - da co chu.xlsx"; filename*=UTF-8\'\'')
    assert unquote(dau.split("filename*=UTF-8''", 1)[1]) == 'Đông phân loại đất - đã có chủ.xlsx'
    # Dấu nháy / gạch chéo ngược / ký tự điều khiển không lọt vào filename= (vỡ header), filename* giữ nguyên.
    dau = _dau_tai_ve('Tờ "a" b.xlsx')
    assert dau == 'attachment; filename="To a b.xlsx"; filename*=UTF-8\'\'T%E1%BB%9D%20%22a%22%20b.xlsx'
    assert _dau_tai_ve('"\\\r\n').startswith('attachment; filename="tai_ve";')
