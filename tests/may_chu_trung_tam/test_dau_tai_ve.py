"""Header tải file có dấu phải mã hóa RFC 5987 (docs/quy-uoc-ten-file.md, issue #1041)."""
from urllib.parse import unquote

from trung_tam import goi_zip as GZ
from trung_tam.dau_tep import dau_ten_file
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


def test_dau_ten_file_zip_va_xem_tep_don_co_ban_ascii():
    # Gói ZIP (goi_zip.tra_loi: gói hồ sơ báo cáo + ZIP phần Chia phiên) và xem tệp đơn inline
    # (don_dkdd.tep_don) trước chỉ có filename* — nay cùng mẫu filename ASCII + filename* UTF-8 (#1041).
    # Cùng kỳ vọng với test Rust dau_ten_file_rfc5987_nhu_python (tep/tho.rs).
    assert dau_ten_file('Gói hồ sơ Mỏ Thổ.zip') == (
        'attachment; filename="Goi ho so Mo Tho.zip"; '
        "filename*=UTF-8''G%C3%B3i%20h%E1%BB%93%20s%C6%A1%20M%E1%BB%8F%20Th%E1%BB%95.zip")
    assert dau_ten_file('Đơn ĐKĐĐ - GCN.pdf', 'inline') == (
        'inline; filename="Don DKDD - GCN.pdf"; '
        "filename*=UTF-8''%C4%90%C6%A1n%20%C4%90K%C4%90%C4%90%20-%20GCN.pdf")
    # Header thật của trả lời gói ZIP: cả gói (200), một khoảng (206) và khoảng ngoài gói (416) đều đủ hai bản tên.
    goi = GZ.GoiZip([('a.txt', b'x')])
    for khoang, ma in [((0, goi.co - 1), 200), ((0, 0), 206), (None, 416)]:
        tl = GZ.tra_loi(goi, khoang, 'Gói hồ sơ Mỏ Thổ.zip')
        assert tl.status_code == ma
        assert tl.headers['content-disposition'] == dau_ten_file('Gói hồ sơ Mỏ Thổ.zip')
