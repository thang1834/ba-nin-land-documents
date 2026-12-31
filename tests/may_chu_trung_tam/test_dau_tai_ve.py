"""Header tải file có dấu phải mã hóa RFC 5987 (docs/quy-uoc-ten-file.md, issue #1041)."""
from urllib.parse import unquote

from trung_tam import goi_zip as GZ
from trung_tam.dau_tep import file_name_prefix
from trung_tam.routers.tho import _download_header


def test_download_header_ten_co_dau_ma_hoa_rfc5987():
    dau = _download_header('Mỏ Thổ phân loại đất.xlsx')
    assert dau.startswith('attachment; filename="Mo Tho phan loai dat.xlsx"; filename*=UTF-8\'\'')
    assert unquote(dau.split("filename*=UTF-8''", 1)[1]) == 'Mỏ Thổ phân loại đất.xlsx'
    assert dau.isascii()
    assert _download_header('PHAN_LOAI_DAT.xlsx') == (
        'attachment; filename="PHAN_LOAI_DAT.xlsx"; filename*=UTF-8\'\'PHAN_LOAI_DAT.xlsx')
    # Tên Bước 1 tách theo thôn (tuyến tep/tai nhánh thường cũng dùng _download_header, không filename= của
    # FileResponse chỉ có filename*): giữ nguyên tên hiển thị, bản ASCII bỏ dấu đúng, giữ hoa/thường.
    dau = _download_header('Đông phân loại đất - đã có chủ.xlsx')
    assert dau.startswith('attachment; filename="Dong phan loai dat - da co chu.xlsx"; filename*=UTF-8\'\'')
    assert unquote(dau.split("filename*=UTF-8''", 1)[1]) == 'Đông phân loại đất - đã có chủ.xlsx'
    # Dấu nháy / gạch chéo ngược / ký tự điều khiển không lọt vào filename= (vỡ header), filename* giữ nguyên.
    dau = _download_header('Tờ "a" b.xlsx')
    assert dau == 'attachment; filename="To a b.xlsx"; filename*=UTF-8\'\'T%E1%BB%9D%20%22a%22%20b.xlsx'
    assert _download_header('"\\\r\n').startswith('attachment; filename="tai_ve";')


def test_dau_ten_file_zip_va_xem_tep_don_co_ban_ascii():
    # Gói ZIP (goi_zip.tra_loi: gói hồ sơ báo cáo + ZIP phần Chia phiên) và xem tệp đơn inline
    # (don_dkdd.tep_don) trước chỉ có filename* — nay cùng mẫu filename ASCII + filename* UTF-8 (#1041).
    # Cùng kỳ vọng với test Rust dau_ten_file_rfc5987_nhu_python (tep/tho.rs).
    assert file_name_prefix('Gói hồ sơ Mỏ Thổ.zip') == (
        'attachment; filename="Goi ho so Mo Tho.zip"; '
        "filename*=UTF-8''G%C3%B3i%20h%E1%BB%93%20s%C6%A1%20M%E1%BB%8F%20Th%E1%BB%95.zip")
    assert file_name_prefix('Đơn ĐKĐĐ - GCN.pdf', 'inline') == (
        'inline; filename="Don DKDD - GCN.pdf"; '
        "filename*=UTF-8''%C4%90%C6%A1n%20%C4%90K%C4%90%C4%90%20-%20GCN.pdf")
    # Header thật của trả lời gói ZIP: cả gói (200), một khoảng (206) và khoảng ngoài gói (416) đều đủ hai bản tên.
    goi = GZ.ZipPackage([('a.txt', b'x')])
    for khoang, ma in [((0, goi.size - 1), 200), ((0, 0), 206), (None, 416)]:
        tl = GZ.reply(goi, khoang, 'Gói hồ sơ Mỏ Thổ.zip')
        assert tl.status_code == ma
        assert tl.headers['content-disposition'] == file_name_prefix('Gói hồ sơ Mỏ Thổ.zip')


def test_dau_ten_file_bao_cao_thong_bao_pdf_ho_so_co_ban_ascii():
    # Báo cáo (bao_cao.tai_bao_cao), thông báo (bao_cao.tai_thong_bao), bộ cài / gói mã
    # (ban_app.tep_ban_app, goi_ma.tep_goi_ma / tep_ban_rust) attachment và PDF hồ sơ sổ theo dõi
    # (so_theo_doi.file_dossier) inline trước dùng filename= của FileResponse — tên có dấu chỉ có
    # filename*, thiếu bản ASCII dự phòng; nay cùng mẫu dau_ten_file (#1041). Cùng kỳ vọng với
    # test Rust dau_ten_file_rfc5987_nhu_python (tep/tho.rs, qua file_response).
    assert file_name_prefix('Báo cáo Mỏ Thổ.xlsx') == (
        'attachment; filename="Bao cao Mo Tho.xlsx"; '
        "filename*=UTF-8''B%C3%A1o%20c%C3%A1o%20M%E1%BB%8F%20Th%E1%BB%95.xlsx")
    assert file_name_prefix('Thông báo kết quả ĐKĐĐ.docx') == (
        'attachment; filename="Thong bao ket qua DKDD.docx"; '
        "filename*=UTF-8''Th%C3%B4ng%20b%C3%A1o%20k%E1%BA%BFt%20qu%E1%BA%A3%20%C4%90K%C4%90%C4%90.docx")
    assert file_name_prefix('Hồ sơ GCN - Nguyễn Văn Đức.pdf', 'inline') == (
        'inline; filename="Ho so GCN - Nguyen Van Duc.pdf"; '
        "filename*=UTF-8''H%E1%BB%93%20s%C6%A1%20GCN%20-%20Nguy%E1%BB%85n%20V%C4%83n%20%C4%90%E1%BB%A9c.pdf")
    # Tên ASCII (bộ cài / gói mã thường không dấu) cũng đủ hai bản, filename* giữ nguyên tên.
    assert file_name_prefix('BaNin_0.2.0_x64-setup.exe') == (
        'attachment; filename="BaNin_0.2.0_x64-setup.exe"; '
        "filename*=UTF-8''BaNin_0.2.0_x64-setup.exe")
