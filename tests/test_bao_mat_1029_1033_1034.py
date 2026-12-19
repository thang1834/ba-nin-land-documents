"""Phòng thủ chiều sâu #1029/#1033/#1034: trần giải nén gói máy thợ, header tệp inline/lỗi 500, cảnh báo CORS *, .gitignore.
Đợt còn lại (#1033): CSP cho HTML in PDF Chromium + cờ tắt mạng nền, header PDF hồ sơ inline, filename= bỏ dấu nháy."""
import sys
import zipfile
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parent.parent


def test_goi_tho_vuot_tran_bi_tu_choi(tmp_path, monkeypatch):
    from trung_tam import tho
    goi = tmp_path / 'goi.zip'
    with zipfile.ZipFile(goi, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('a.txt', 'x' * 10000)
    monkeypatch.setattr(tho, 'TRAN_GOI_GIAI_NEN', 100)
    with pytest.raises(tho.GoiLa):
        tho.giai_nen(goi, tmp_path / 'dich')
    # gói thường vẫn giải nén được
    monkeypatch.setattr(tho, 'TRAN_GOI_GIAI_NEN', 2 * 1024 ** 3)
    tho.giai_nen(goi, tmp_path / 'dich2')
    assert (tmp_path / 'dich2' / 'a.txt').read_text() == 'x' * 10000


def test_goi_tho_symlink_va_ten_trung_bi_tu_choi_truoc_khi_ghi(tmp_path):
    # #1029: gói vùng tạm máy thợ như ingest.check_zip — symlink và tên trùng
    # không phân biệt hoa/thường (Windows ghi đè nhau) bị từ chối, chưa ghi tệp nào.
    from trung_tam import tho
    goi = tmp_path / 'symlink.zip'
    with zipfile.ZipFile(goi, 'w') as z:
        z.writestr('a.txt', 'x')
        lien_ket = zipfile.ZipInfo('lien_ket.txt')
        lien_ket.external_attr = 0o120777 << 16
        z.writestr(lien_ket, 'a.txt')
    with pytest.raises(tho.GoiLa, match='symlink'):
        tho.giai_nen(goi, tmp_path / 'dich1')
    assert not (tmp_path / 'dich1' / 'a.txt').exists()
    goi2 = tmp_path / 'trung.zip'
    with zipfile.ZipFile(goi2, 'w') as z:
        z.writestr('A.txt', 'x')
        z.writestr('a.txt', 'y')
    with pytest.raises(tho.GoiLa, match='tên trùng'):
        tho.giai_nen(goi2, tmp_path / 'dich2')
    assert not (tmp_path / 'dich2' / 'A.txt').exists()
    # bản Rust máy thợ xét cùng hai điều kiện trước khi ghi
    rs = (GOC / 'rust/crates/tho/src/viec.rs').read_text(encoding='utf-8')
    assert 'external_attributes() >> 16' in rs and '0o120000' in rs and 'da_thay.insert(khoa)' in rs


def test_header_inline_va_loi_500():
    don = (GOC / 'trung_tam/routers/don_dkdd.py').read_text(encoding='utf-8')
    assert don.count("'Content-Security-Policy': 'sandbox'") >= 2
    assert don.count("'X-Content-Type-Options': 'nosniff'") >= 2
    loi = (GOC / 'trung_tam/loi.py').read_text(encoding='utf-8')
    for dau in ("'X-Content-Type-Options': 'nosniff'", "'Cache-Control': 'no-store'",
                "'Cross-Origin-Resource-Policy': 'same-origin'"):
        assert dau in loi


def test_cors_sao_canh_bao_va_gitignore_bi_mat():
    cau_hinh = (GOC / 'trung_tam/cau_hinh.py').read_text(encoding='utf-8')
    assert 'TRUNG_TAM_NGUON_GOC chứa "*"' in cau_hinh
    mau = (GOC / '.gitignore').read_text(encoding='utf-8').splitlines()
    for dong in ('*.env', '!*.env.example', '*.pem', '*.key', 'id_rsa*', 'google_client.json'):
        assert dong in mau


def test_html_in_csp_va_co_chromium_tat_mang():
    sys.path.insert(0, str(GOC / 'ui'))
    from core import don_dang_ky as DD
    h = DD._html_in('<!doctype html><html><head><meta charset="utf-8"><style>x</style></head>'
                    '<body><img src="data:image/png;base64,AA"><script>y</script></body></html>')
    # CSP ngay sau <head>, trước style/script; script/style nội tuyến + ảnh data: vẫn chạy (JS co trang), mạng bị chặn
    assert h.index('<head>') < h.index('Content-Security-Policy') < h.index('<style>')
    for phan in ("default-src 'none'", "script-src 'unsafe-inline'", "style-src 'unsafe-inline'", 'img-src data:'):
        assert phan in DD.CSP_IN
    assert DD._html_in(h) == h                      # không chèn hai lần
    assert DD._html_in('<p>x</p>').startswith('<meta http-equiv="Content-Security-Policy"')
    # cờ tắt mạng nền / đồng bộ / cập nhật / ping có ở cả hai bản gọi Chromium; --no-sandbox Linux giữ nguyên
    # (AppArmor + RestrictNamespaces của đơn vị systemd — test_don_vi_systemd.py)
    py = (GOC / 'ui/core/don_dang_ky.py').read_text(encoding='utf-8')
    rs = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/pdf_in.rs').read_text(encoding='utf-8')
    for co in ('--disable-background-networking', '--disable-sync', '--disable-component-update', '--no-pings'):
        assert f"'{co}'" in py and f'"{co}"' in rs, co
    assert "default-src 'none'" in rs and 'html_in(html)' in rs and '_html_in(h)' in py


def test_pdf_ho_so_inline_co_csp_sandbox():
    py = (GOC / 'trung_tam/routers/so_theo_doi.py').read_text(encoding='utf-8')
    assert "'Content-Security-Policy': 'sandbox'" in py and "'X-Content-Type-Options': 'nosniff'" in py
    rs = (GOC / 'rust/crates/may_chu/src/tep/kho.rs').read_text(encoding='utf-8')
    doan = rs[rs.index('tep_ho_so'):]
    assert 'CONTENT_SECURITY_POLICY' in doan and '"sandbox"' in doan and '"nosniff"' in doan


def test_tai_filename_ascii_bo_dau_nhay_va_dieu_khien():
    from trung_tam.routers.nhap_don import _tai
    tl = _tai(b'x', 'application/pdf', 'Don "Nguyen"\\\r\nA.pdf', 'Don_dang_ky.pdf')
    dau = tl.headers['content-disposition']
    # filename= ASCII không còn dấu nháy/gạch chéo/xuống dòng phá header; filename* giữ tên đã mã hóa %
    assert dau.startswith('attachment; filename="Don NguyenA.pdf"; filename*=utf-8\'\'')
    assert '%22' in dau and '\r' not in dau and '\n' not in dau
    # tên toàn ký tự lạ → tên dự phòng; bản Rust lọc cùng tập ký tự
    assert 'filename="Don_dang_ky.pdf"' in _tai(b'x', 'application/pdf', '"\\\r\n', 'Don_dang_ky.pdf').headers['content-disposition']
    rs = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/nhap_don_giay.rs').read_text(encoding='utf-8')
    assert "!matches!(c, '\"' | '\\\\')" in rs and 'is_control()' in rs


def test_tai_bao_cao_khong_dem_hai_ban():
    # #1034 còn lại: file báo cáo / Thông báo / báo cáo ngày chứa dữ liệu hồ sơ,
    # tải về không đệm ở cả Python lẫn Rust (gói ZIP hồ sơ đã no-store từ trước).
    bc = (GOC / 'trung_tam/routers/bao_cao.py').read_text(encoding='utf-8')
    assert bc.count("'Cache-Control': 'private, no-store'") >= 2   # dict header còn Content-Disposition (#1041) nên đếm chính header
    ngay = (GOC / 'trung_tam/routers/tien_do_bao_cao_ngay.py').read_text(encoding='utf-8')
    assert "'Cache-Control': 'private, no-store'" in ngay
    rs = (GOC / 'rust/crates/may_chu/src/tep/bao_cao.rs').read_text(encoding='utf-8')
    assert rs.count('"private, no-store"') >= 2
    rs_ngay = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/bao_cao_ngay.rs').read_text(encoding='utf-8')
    assert 'insert(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"))' in rs_ngay


def test_tai_tep_ho_so_khong_dem_hai_ban():
    # #1034 còn lại: PDF in cả ngày (đơn + CCCD), gói việc máy thợ, tệp kho qua
    # khóa thợ và file cây tệp địa bàn đều chứa dữ liệu hồ sơ — không đệm,
    # nosniff, ở cả Python lẫn Rust (gói việc bản Rust đã no-store từ trước,
    # bản Python thiếu nên lệch parity).
    don = (GOC / 'trung_tam/routers/don_dkdd.py').read_text(encoding='utf-8')
    doan = don[don.index('in_ca_ngay'):]
    assert "'Cache-Control': 'private, no-store'" in doan[:doan.index("@router.get('/don/{id_}')")]
    tho = (GOC / 'trung_tam/routers/tho.py').read_text(encoding='utf-8')
    assert tho.count("'Cache-Control': 'private, no-store, no-transform'") >= 1
    assert tho.count("'Cache-Control': 'private, no-store'") >= 4   # tho/tep x2 + tep/tai x2
    assert tho.count("'X-Content-Type-Options': 'nosniff'") >= 5
    rs_don = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/don_in.rs').read_text(encoding='utf-8')
    assert '("cache-control", "private, no-store".to_string())' in rs_don
    for tep_rs, so in (('rust/crates/may_chu/src/tep/kho.rs', 2),
                       ('rust/crates/may_chu/src/tep/tho.rs', 1),
                       ('rust/crates/may_chu/src/tep/goi.rs', 1)):
        rs = (GOC / tep_rs).read_text(encoding='utf-8')
        assert rs.count('header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff")') >= so, tep_rs
    assert (GOC / 'rust/crates/may_chu/src/tep/kho.rs').read_text(encoding='utf-8').count(
        'header::CACHE_CONTROL, HeaderValue::from_static("private, no-store")') >= 2
    # #1034: xuất nhật ký quản trị (xlsx lịch sử sửa hồ sơ) private, no-store hai bản
    nk = (GOC / 'trung_tam/routers/nhat_ky.py').read_text(encoding='utf-8')
    assert "'Cache-Control': 'private, no-store'" in nk
    rs_nk = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/nhat_ky_xuat.rs').read_text(encoding='utf-8')
    assert '("cache-control", "private, no-store".to_string())' in rs_nk
