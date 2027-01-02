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
    monkeypatch.setattr(tho, 'PACKAGE_EXTRACT_CAP', 100)
    with pytest.raises(tho.StrangePackage):
        tho.extract(goi, tmp_path / 'dich')
    # gói thường vẫn giải nén được
    monkeypatch.setattr(tho, 'PACKAGE_EXTRACT_CAP', 2 * 1024 ** 3)
    tho.extract(goi, tmp_path / 'dich2')
    assert (tmp_path / 'dich2' / 'a.txt').read_text() == 'x' * 10000


def test_goi_tho_zip_bomb_so_muc_ty_le_va_header_noi_doi(tmp_path, monkeypatch):
    # #1029: khóa đủ ba trần gói vùng tạm máy thợ bằng gói tổng hợp — số mục, tỷ lệ nén
    # (trên sàn), và header khai nhỏ mà byte thực vượt trần (đếm byte thực khi ghi).
    import struct

    from trung_tam import tho
    # số mục vượt trần: chặn theo mục lục, chưa ghi tệp nào
    goi = tmp_path / 'nhieu_muc.zip'
    with zipfile.ZipFile(goi, 'w') as z:
        for ten in ('a.txt', 'b.txt', 'c.txt'):
            z.writestr(ten, 'x')
    monkeypatch.setattr(tho, 'PACKAGE_ITEM_CAP', 2)
    with pytest.raises(tho.StrangePackage, match='zip bomb'):
        tho.extract(goi, tmp_path / 'dich_muc')
    assert not (tmp_path / 'dich_muc' / 'a.txt').exists()
    monkeypatch.setattr(tho, 'PACKAGE_ITEM_CAP', 50000)
    # tỷ lệ nén vượt trần khi tổng trên sàn; trần tỷ lệ rộng thì cùng gói qua
    goi2 = tmp_path / 'ty_le.zip'
    with zipfile.ZipFile(goi2, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('a.txt', 'x' * 10000)
    monkeypatch.setattr(tho, 'PACKAGE_RATIO_FLOOR', 100)
    monkeypatch.setattr(tho, 'PACKAGE_RATIO_CAP', 2)
    with pytest.raises(tho.StrangePackage, match='zip bomb'):
        tho.extract(goi2, tmp_path / 'dich_ty_le')
    assert not (tmp_path / 'dich_ty_le' / 'a.txt').exists()
    monkeypatch.setattr(tho, 'PACKAGE_RATIO_CAP', 100000)
    tho.extract(goi2, tmp_path / 'dich_ty_le2')
    assert (tmp_path / 'dich_ty_le2' / 'a.txt').read_text() == 'x' * 10000
    # header nói dối: mục lục khai 10 byte, byte thực 2 MB — xét mục lục lọt nhưng
    # zipfile chặn CRC/cỡ khi đọc, gói bị từ chối GoiLa (không thử lại), không ghi byte nào;
    # đếm byte thực da_ghi là lớp chặn thứ hai nếu khúc đọc lọt qua
    goi3 = tmp_path / 'noi_doi.zip'
    with zipfile.ZipFile(goi3, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('a.txt', 'x' * 2_000_000)
    byte = bytearray(goi3.read_bytes())
    struct.pack_into('<I', byte, byte.find(b'PK\x01\x02') + 24, 10)
    goi3.write_bytes(byte)
    monkeypatch.setattr(tho, 'PACKAGE_EXTRACT_CAP', 1000)
    with pytest.raises(tho.StrangePackage, match='khai cỡ sai'):
        tho.extract(goi3, tmp_path / 'dich_noi_doi')
    tep = tmp_path / 'dich_noi_doi' / 'a.txt'
    assert not tep.exists() or tep.stat().st_size == 0
    # bản Rust máy thợ: cùng trần, lỗi gói là GoiLa (không thử lại) như bản Python;
    # phần nhị phân thay_bin cũng có trần 50.000 / 2 GiB / 20× + đọc có trần
    viec_rs = (GOC / 'rust/crates/tho/src/viec.rs').read_text(encoding='utf-8')
    assert 'Loi::GoiLa("gói vùng tạm quá lớn hoặc nghi zip bomb"' in viec_rs
    assert 'saturating_add(muc.size())' in viec_rs
    thay_bin_rs = (GOC / 'rust/crates/tho/src/thay_bin.rs').read_text(encoding='utf-8')
    assert 'muc: 50000' in thay_bin_rs and 'giai_nen: 2 * 1024 * 1024 * 1024' in thay_bin_rs
    assert 'ty_le: 20' in thay_bin_rs and 'Read::take(&mut f, con_lai.saturating_add(1))' in thay_bin_rs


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
    with pytest.raises(tho.StrangePackage, match='symlink'):
        tho.extract(goi, tmp_path / 'dich1')
    assert not (tmp_path / 'dich1' / 'a.txt').exists()
    goi2 = tmp_path / 'trung.zip'
    with zipfile.ZipFile(goi2, 'w') as z:
        z.writestr('A.txt', 'x')
        z.writestr('a.txt', 'y')
    with pytest.raises(tho.StrangePackage, match='tên trùng'):
        tho.extract(goi2, tmp_path / 'dich2')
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
    # #1034 bảo mật chặt: nguồn gốc CORS ngoài tên miền Bá Nin / localhost dev / Tauri (kể cả "*") bị lọc bỏ cả hai bản
    cau_hinh = (GOC / 'trung_tam/cau_hinh.py').read_text(encoding='utf-8')
    assert 'allowed_origin' in cau_hinh and 'https://banin.id.vn' in cau_hinh
    rs = (GOC / 'rust/crates/may_chu/src/cau_hinh.rs').read_text(encoding='utf-8')
    assert 'fn nguon_goc_duoc_phep' in rs and '"https://banin.id.vn"' in rs
    assert 'filter(|x| nguon_goc_duoc_phep(x))' in rs
    mau = (GOC / '.gitignore').read_text(encoding='utf-8').splitlines()
    for dong in ('*.env', '*.env.*', '.env.*', '!*.env.example', '!/.env.example', '*.pem', '*.key',
                 '*.p12', '*.pfx', '*.keystore', '*.jks', '*.ppk',
                 'id_rsa*', 'id_ed25519*', 'id_ecdsa*', '.netrc',
                 'google_client.json', 'credentials.json', '*service-account*.json',
                 'client_secret*.json', '*.key.json', 'token.json', '.aws/', '.ssh/', '*.dpapi'):
        assert dong in mau


def test_html_in_csp_va_co_chromium_tat_mang():
    sys.path.insert(0, str(GOC / 'ui'))
    from core import don_dang_ky as DD
    h = DD._print_html('<!doctype html><html><head><meta charset="utf-8"><style>x</style></head>'
                    '<body><img src="data:image/png;base64,AA"><script>y</script></body></html>')
    # CSP ngay sau <head>, trước style/script; script/style nội tuyến + ảnh data: vẫn chạy (JS co trang), mạng bị chặn
    assert h.index('<head>') < h.index('Content-Security-Policy') < h.index('<style>')
    for phan in ("default-src 'none'", "script-src 'unsafe-inline'", "style-src 'unsafe-inline'", 'img-src data:'):
        assert phan in DD.PRINT_CSP
    assert DD._print_html(h) == h                      # không chèn hai lần
    assert DD._print_html('<p>x</p>').startswith('<meta http-equiv="Content-Security-Policy"')
    # cờ tắt mạng nền / đồng bộ / cập nhật / ping có ở cả hai bản gọi Chromium; sandbox Chromium BẬT (#1033 —
    # không --no-sandbox, đơn vị systemd + profile AppArmor mở userns — test_don_vi_systemd.py)
    py = (GOC / 'ui/core/don_dang_ky.py').read_text(encoding='utf-8')
    rs = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/pdf_in.rs').read_text(encoding='utf-8')
    for co in ('--disable-background-networking', '--disable-sync', '--disable-component-update', '--no-pings'):
        assert f"'{co}'" in py and f'"{co}"' in rs, co
    assert "default-src 'none'" in rs and 'html_in(html)' in rs and '_print_html(html_text)' in py
    assert "'--no-sandbox'" not in py and '"--no-sandbox"' not in rs


def test_pdf_ho_so_inline_co_csp_sandbox():
    py = (GOC / 'trung_tam/routers/so_theo_doi.py').read_text(encoding='utf-8')
    assert "'Content-Security-Policy': 'sandbox'" in py and "'X-Content-Type-Options': 'nosniff'" in py
    rs = (GOC / 'rust/crates/may_chu/src/tep/kho.rs').read_text(encoding='utf-8')
    doan = rs[rs.index('tep_ho_so'):]
    assert 'CONTENT_SECURITY_POLICY' in doan and '"sandbox"' in doan and '"nosniff"' in doan


def test_anh_inline_co_csp_sandbox_hai_ban():
    # #1033 còn lại: bốn tuyến ảnh hiện inline không tự đặt CSP (ảnh đơn đang mở,
    # ảnh trang rà soát, ảnh trang tiếp nhận, ảnh kế hoạch đổi tên) — lớp chung
    # gắn Content-Security-Policy: sandbox + nosniff cho mọi trả lời image/* ở
    # cả Python (bao_mat.LopBaoMat) lẫn Rust (tep/mod.rs::ra), tuyến ảnh mới
    # không sót; CSP tuyến tự đặt (tệp đơn) được giữ, JSON không có CSP.
    for tep, tuyen in (('trung_tam/routers/don_mo.py', "@router.get('/don-mo/{id_}/anh/{loai}')"),
                       ('trung_tam/routers/ra_soat_anh.py', "@router.get('/ra-soat-dong/{id_}/anh')"),
                       ('trung_tam/routers/tiep_nhan.py', "@router.get('/tiep-nhan/{id_}/trang/{trang_id}/anh')"),
                       ('trung_tam/routers/tho.py', "@router.get('/viec/{id_}/anh/{sha256}')")):
        assert tuyen in (GOC / tep).read_text(encoding='utf-8'), tep
    rs_mod = (GOC / 'rust/crates/may_chu/src/tep/mod.rs').read_text(encoding='utf-8')
    for tuyen in ('/api/v1/don-mo/{id}/anh/{chu}', '/api/v1/ra-soat-dong/{id}/anh',
                  '/api/v1/tiep-nhan/{id}/trang/{id}/anh', '/api/v1/viec/{id}/anh/{chu}'):
        assert tuyen in rs_mod, tuyen
    assert 'starts_with(b"image/")' in rs_mod
    assert 'CONTENT_SECURITY_POLICY, HeaderValue::from_static("sandbox")' in rs_mod

    from fastapi import FastAPI
    from fastapi.responses import Response
    from fastapi.testclient import TestClient

    from trung_tam import bao_mat
    assert bao_mat.CSP_IMAGE == 'sandbox'
    app = FastAPI()

    @app.get('/anh')
    def anh():
        return Response(b'\xff\xd8\xff', media_type='image/jpeg', headers={'Cache-Control': 'private, max-age=86400'})

    @app.get('/svg')
    def svg():
        return Response(b'<svg/>', media_type='image/svg+xml', headers={'Content-Security-Policy': "default-src 'none'"})

    @app.get('/api/json')
    def du_lieu():
        return {'ok': True}

    app.add_middleware(bao_mat.SecurityLayer)
    kh = TestClient(app)
    r = kh.get('/anh')
    assert r.headers['content-security-policy'] == 'sandbox'
    assert r.headers['x-content-type-options'] == 'nosniff'
    assert r.headers['cache-control'] == 'private, max-age=86400'
    assert kh.get('/svg').headers['content-security-policy'] == "default-src 'none'"
    assert 'content-security-policy' not in kh.get('/api/json').headers


def test_tai_filename_ascii_bo_dau_nhay_va_dieu_khien():
    from trung_tam.routers.nhap_don import _download_response
    tl = _download_response(b'x', 'application/pdf', 'Don "Nguyen"\\\r\nA.pdf', 'Don_dang_ky.pdf')
    dau = tl.headers['content-disposition']
    # filename= ASCII không còn dấu nháy/gạch chéo/xuống dòng phá header; filename* giữ tên đã mã hóa %
    assert dau.startswith('attachment; filename="Don NguyenA.pdf"; filename*=UTF-8\'\'')
    assert '%22' in dau and '\r' not in dau and '\n' not in dau
    # #1033 thống nhất dau_ten_file: chữ có dấu bỏ dấu giữ chữ (không xóa hẳn như lọc ascii cũ)
    dau2 = _download_response(b'x', 'application/pdf', 'Đơn Nguyễn Văn Đức.pdf', 'Don_dang_ky.pdf').headers['content-disposition']
    assert dau2.startswith('attachment; filename="Don Nguyen Van Duc.pdf"; filename*=UTF-8\'\'')
    # tên toàn ký tự lạ → tên dự phòng; bản Rust qua dau_ten_file_du_phong cùng kỳ vọng
    assert 'filename="Don_dang_ky.pdf"' in _download_response(b'x', 'application/pdf', '"\\\r\n', 'Don_dang_ky.pdf').headers['content-disposition']
    rs = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/nhap_don_giay.rs').read_text(encoding='utf-8')
    assert 'crate::tep::dau_ten_file_du_phong(ten, "attachment", du_phong)' in rs
    # không còn filename=\" thô trong routers (in cả ngày don_dkdd là chỗ cuối, nay qua dau_ten_file inline)
    for tep in (GOC / 'trung_tam' / 'routers').glob('*.py'):
        assert 'filename=\\"' not in tep.read_text('utf-8'), tep.name
    don_in = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/don_in.rs').read_text(encoding='utf-8')
    assert 'crate::tep::dau_ten_file(&format!("don_{ngay}.pdf"), "inline")' in don_in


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


def test_than_tam_ghi_theo_khuc_dem_byte_thuc_va_don_dep():
    # #1029: thân thô 30-300 MB ghi theo khúc ra tệp tạm, đếm byte thực giữa chừng
    # (chunked không Content-Length cũng bị chặn), băm trong lúc nhận, tệp tạm
    # luôn bị xóa — kể cả vượt trần / ngắt giữa chừng.
    import asyncio
    import hashlib

    from trung_tam import tai_len as TL
    from trung_tam.loi import ApiError

    class YeuCauGia:
        def __init__(self, cac_khuc, ngat=False):
            self.cac_khuc, self.ngat = cac_khuc, ngat

        async def stream(self):
            for khuc in self.cac_khuc:
                yield khuc
            if self.ngat:
                raise ConnectionResetError('ngắt giữa chừng')

    async def chay():
        qua_lon = ApiError(413, 'tep_qua_lon', 'quá lớn')
        # đúng trần: qua, nội dung + băm + cỡ đúng, đọc lại theo khúc khớp
        async with TL.temp_body(YeuCauGia([b'ab', b'cde']), 5, qua_lon, suffix='.xlsx') as (tam, co, sha):
            assert tam.suffix == '.xlsx' and co == 5
            assert sha == hashlib.sha256(b'abcde').hexdigest()
            assert b''.join(TL.chunks(tam)) == b'abcde'
            duong = tam
        assert not duong.exists()
        # vượt trần ở khúc cuối: ném 413 của tuyến, không để lại tệp tạm
        with pytest.raises(ApiError) as loi:
            async with TL.temp_body(YeuCauGia([b'abc', b'def']), 5, qua_lon) as (tam, _co, _sha):
                pass
        assert loi.value.status == 413 and loi.value.code == 'tep_qua_lon'
        # ngắt giữa chừng: lỗi nổi lên, tệp tạm bị xóa (kiểm qua thư mục tạm không còn banin_than_ mới)
        import glob
        import tempfile
        truoc = set(glob.glob(str(Path(tempfile.gettempdir()) / 'banin_than_*')))
        with pytest.raises(ConnectionResetError):
            async with TL.temp_body(YeuCauGia([b'abc'], ngat=True), 5, qua_lon):
                pass
        assert set(glob.glob(str(Path(tempfile.gettempdir()) / 'banin_than_*'))) == truoc

    asyncio.run(chay())


def test_giai_nen_zip_muc_vuot_tran_thuc_bi_bo_khong_vao_ram(tmp_path, monkeypatch):
    # #1029: mục ZIP chép theo khúc, đếm byte thực — mục giải nén thật vượt trần
    # bị bỏ vào bo (không vào kho), mục thường vào kho đúng nội dung.
    import hashlib

    from trung_tam import ho_so_quet as HQ
    from trung_tam.kho_tep import FileStore

    monkeypatch.setattr(HQ, 'FILE_SIZE_IN_ZIP', 10)
    goi = tmp_path / 'ho_so.zip'
    with zipfile.ZipFile(goi, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('HS1/HS1 - GCN.pdf', b'%PDF nho')
        z.writestr('HS2/HS2 - GCN.pdf', b'%PDF ' + b'x' * 100)
    kho = FileStore(tmp_path / 'kho')
    kq = HQ.extract_zip(goi, 'Thôn A', kho)
    assert kq['loi'] == ''
    assert [(d, co) for d, _sha, co in kq['tep']] == [('HS1/HS1 - GCN.pdf', 8)]
    assert kq['tep'][0][1] == hashlib.sha256(b'%PDF nho').hexdigest()
    assert kho.open_file(kq['tep'][0][1]).read_bytes() == b'%PDF nho'
    assert len(kq['bo']) == 1 and 'lớn hơn' in kq['bo'][0]['ly_do']


def test_giai_nen_zip_tong_byte_thuc_vuot_tran_bi_bo_ca_muc_con_lai(tmp_path, monkeypatch):
    # #1029: trần tổng giải nén đếm byte THỰC cộng dồn vào kho (check_zip chỉ xét
    # header khai báo) — mục làm tổng vượt trần và mọi mục còn lại vào bo, không
    # giải nén tiếp, không vào kho; trần 1 GiB như ZIP_MAX_TOTAL_BYTES (#1029 hạ
    # 30/12/2026 từ 4 GiB: thân ZIP tối đa 300 MB, tỉ lệ thật hồ sơ ~1-2x).
    from trung_tam import ho_so_quet as HQ
    from trung_tam.kho_tep import FileStore

    assert HQ.TOTAL_SIZE_IN_ZIP == 1024 ** 3
    monkeypatch.setattr(HQ, 'TOTAL_SIZE_IN_ZIP', 15)
    goi = tmp_path / 'ho_so.zip'
    with zipfile.ZipFile(goi, 'w', zipfile.ZIP_DEFLATED) as z:
        for ma in ('HS1', 'HS2', 'HS3'):
            z.writestr(f'{ma}/{ma} - GCN.pdf', b'%PDF ' + ma.encode())   # mỗi mục 8 byte thực
    kho = FileStore(tmp_path / 'kho')
    kq = HQ.extract_zip(goi, 'Thôn A', kho)
    assert kq['loi'] == ''
    assert [(d, co) for d, _sha, co in kq['tep']] == [('HS1/HS1 - GCN.pdf', 8)]
    assert [b['ten'] for b in kq['bo']] == ['HS2/HS2 - GCN.pdf', 'HS3/HS3 - GCN.pdf']
    assert all('tổng dung lượng giải nén' in b['ly_do'] for b in kq['bo'])
    # bản Rust xét cùng trần tổng byte thực, cùng câu lý do
    zip_rs = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/zip_ho_so_quet.rs').read_text(encoding='utf-8')
    assert 'const ZIP_TOI_DA_TONG: u64 = 1024 * 1024 * 1024;' in zip_rs
    assert 'const ZIP_TOI_DA_TY_LE: f64 = 20.0;' in zip_rs
    assert 'vuot_tran_tong(tong_thuc, co as u64, ZIP_TOI_DA_TONG)' in zip_rs
    assert 'tổng dung lượng giải nén của ZIP vượt trần' in zip_rs


def test_tuyen_than_lon_khong_gom_vao_ram_hai_ban():
    # #1029: 4 tuyến thân thô Python đi qua tai_len.than_tam (không request.body()),
    # Rust tep-excel / ZIP hồ sơ quét chép theo khúc (không to_bytes / read_to_end cả mục).
    for tep in ('trung_tam/routers/nhap.py', 'trung_tam/routers/don_dkdd.py',
                'trung_tam/routers/tho.py', 'trung_tam/routers/ra_soat_chia_gop.py'):
        ma = (GOC / tep).read_text(encoding='utf-8')
        assert 'TL.temp_body(request' in ma, tep
        assert 'await request.body()' not in ma, tep
    excel = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/tep_excel.rs').read_text(encoding='utf-8')
    assert 'to_bytes(than' not in excel and 'nhan_than_excel' in excel and 'kho::nhan_tu_tep' in excel
    zip_rs = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/zip_ho_so_quet.rs').read_text(encoding='utf-8')
    assert 'read_to_end(&mut buf)' not in zip_rs and 'kho::nhan_tu_tep' in zip_rs
    kho_rs = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/kho.rs').read_text(encoding='utf-8')
    assert 'pub async fn nhan_tu_tep' in kho_rs


def test_bam_khoa_lap_khong_sao_chep_than_hai_ban():
    # #1029: băm Idempotency-Key không sao chép cả thân để nối đầu băm (Python thân tới
    # 300 MB, Rust tuyến TRAN_DAY_LEN 64 MB) — băm tăng dần, giá trị băm giữ nguyên công thức cũ.
    import asyncio
    import hashlib
    from types import SimpleNamespace

    from trung_tam.dong_bo import read_replay_lock

    than = b'{"tep": ["' + b'x' * 100_000 + b'"]}'

    class YeuCauGia:
        method = 'POST'
        url = SimpleNamespace(path='/api/v1/tho/viec/7/ocr-xong')
        headers = {'Idempotency-Key': 'khoa-gia-1'}

        async def body(self):
            return than

    lap = asyncio.run(read_replay_lock(YeuCauGia()))
    assert lap.key == 'khoa-gia-1'
    assert lap.hash == hashlib.sha256(b'POST /api/v1/tho/viec/7/ocr-xong\n' + than).hexdigest()
    py = (GOC / 'trung_tam/dong_bo.py').read_text(encoding='utf-8')
    assert ".encode() + body" not in py and 'hasher.update(body)' in py
    rs = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text(encoding='utf-8')
    assert 'extend_from_slice(self.than)' not in rs and 'bam_hex_phan(&[dau_bam.as_bytes(), self.than])' in rs
    ban_web = (GOC / 'rust/crates/may_chu/src/ban_web.rs').read_text(encoding='utf-8')
    assert 'pub fn bam_hex_phan' in ban_web and 'bam.update(phan)' in ban_web


def test_suc_khoe_giau_ban_csdl_ngoai_proxy():
    # #1034 còn lại: ban_csdl chỉ cho nội bộ (không XFF = cap_nhat.sh gọi 127.0.0.1,
    # hoặc XFF phần tử cuối loopback); qua Caddy từ Internet phần tử cuối là IP
    # khách thật nên chỉ còn {ok: true}. Bản Rust xét cùng quy tắc.
    from trung_tam.routers.suc_khoe import _is_internal
    assert _is_internal('') and _is_internal('127.0.0.1') and _is_internal('1.2.3.4, ::1')
    assert not _is_internal('203.0.113.9') and not _is_internal('127.0.0.1, 203.0.113.9')
    py = (GOC / 'trung_tam/routers/suc_khoe.py').read_text(encoding='utf-8')
    assert "return {'ok': True}" in py
    rs = (GOC / 'rust/crates/may_chu/src/tuyen/suc_khoe.rs').read_text(encoding='utf-8')
    assert 'fn noi_bo' in rs and 'skip_serializing_if' in rs and 'x-forwarded-for' in rs


def test_tran_giai_nen_to_va_goi_phat_hanh(tmp_path, monkeypatch):
    # #1029: gzip tờ bản đồ phình quá trần bị từ chối không nạp RAM; gói phát hành
    # vượt trần mục/tổng/tỉ lệ bị từ chối trước khi ghi tệp tách. Hai bản cùng số trần.
    import gzip
    import json

    from trung_tam import ban_do, goi_ma
    monkeypatch.setattr(ban_do, 'SHEET_EXTRACT_CAP', 1000)
    phinh = gzip.compress(json.dumps({'thua': ['x' * 5000]}).encode())
    with pytest.raises(ValueError, match='giải nén quá lớn'):
        ban_do.unpack_sheet(phinh)
    sha, tj = ban_do.unpack_sheet(gzip.compress(json.dumps({'thua': []}).encode()))
    assert tj == {'thua': []}
    goi = tmp_path / 'BaNin.zip'
    with zipfile.ZipFile(goi, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('BaNin/PHIEN_BAN.txt', 'Mã nguồn: abc\n')
        z.writestr('BaNin/python/python.exe', 'x' * 10000)
    monkeypatch.setattr(goi_ma, 'PACKAGE_EXTRACT_CAP', 100)
    with pytest.raises(goi_ma.PackageError, match='zip bomb'):
        goi_ma.split_package(goi, tmp_path / 'ra')
    assert not list((tmp_path / 'ra').glob('*.zip')) if (tmp_path / 'ra').exists() else True
    # trần hai bản khớp nhau trong mã Rust
    nhap = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/nhap.rs').read_text(encoding='utf-8')
    tach = (GOC / 'rust/crates/banin/src/phat_hanh_goi/tach.rs').read_text(encoding='utf-8')
    assert '64 * 1024 * 1024' in nhap and 'JSON tờ giải nén quá lớn' in nhap
    assert 'TRAN_GOI_MUC: usize = 50000' in tach and '2 * 1024 * 1024 * 1024' in tach
    assert 'const TRAN_GOI_TY_LE: u64 = 20;' in tach
    # #1029 (25/12/2026 tiếp): băm ZIP tách theo khúc hai bản — Python sha256_tep đọc
    # 1 MiB/lượt, Rust phan() không còn fs::read trọn tệp (python_*.zip vài trăm MB).
    assert 'file.read(1 << 20)' in (GOC / 'trung_tam/goi_ma.py').read_text(encoding='utf-8')
    phan_rs = tach.split('fn phan(')[1].split('/// `goi_ma.tach_goi')[0]
    assert 'vec![0u8; 1 << 20]' in phan_rs and 'h.update(' in phan_rs
    assert 'fs::read' not in phan_rs and 'read_to_end' not in phan_rs


def test_goi_phat_hanh_muc_ke_doc_co_tran_va_tran_hai_ban_khop(tmp_path, monkeypatch):
    # #1029: PHIEN_BAN.txt / bin/SHA256.txt là hai mục duy nhất tách gói đọc trọn vào RAM —
    # phải đọc có trần PACKAGE_META_CAP (header khai nhỏ, byte thật lớn không phình RAM),
    # từ chối trước khi ghi tệp tách; trần gói 50.000 mục / 2 GiB / 20× khóa khớp mọi điểm đặt
    # (goi_ma, tho.py, viec.rs, thay_bin.rs, tach.rs) để hạ trần sau đo gói python/ thật trên
    # Windows không sót điểm nào.
    from trung_tam import goi_ma, tho
    assert (goi_ma.PACKAGE_ITEM_CAP, goi_ma.PACKAGE_EXTRACT_CAP, goi_ma.PACKAGE_RATIO_CAP) == \
        (tho.PACKAGE_ITEM_CAP, tho.PACKAGE_EXTRACT_CAP, tho.PACKAGE_RATIO_CAP) == (50000, 2 * 1024 ** 3, 20)
    assert goi_ma.PACKAGE_META_CAP == 1024 * 1024
    viec_rs = (GOC / 'rust/crates/tho/src/viec.rs').read_text(encoding='utf-8')
    assert 'z.len() > 50000' in viec_rs and 'tong > 2 * 1024 * 1024 * 1024' in viec_rs
    assert '> 20.0 && tong > 50 * 1024 * 1024' in viec_rs
    tach = (GOC / 'rust/crates/banin/src/phat_hanh_goi/tach.rs').read_text(encoding='utf-8')
    assert 'const TRAN_MUC_KE: u64 = 1024 * 1024;' in tach
    assert 'Read::take(&mut f, TRAN_MUC_KE + 1)' in tach
    monkeypatch.setattr(goi_ma, 'PACKAGE_META_CAP', 1024)
    goi = tmp_path / 'BaNin.zip'
    with zipfile.ZipFile(goi, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('BaNin/PHIEN_BAN.txt', 'Mã nguồn: abc\n' + 'x' * 2000)
        z.writestr('BaNin/python/python.exe', 'x')
    with pytest.raises(goi_ma.PackageError, match=r'PHIEN_BAN\.txt quá lớn \(>1024 byte\)'):
        goi_ma.split_package(goi, tmp_path / 'ra1')
    assert not list((tmp_path / 'ra1').glob('*.zip')) if (tmp_path / 'ra1').exists() else True
    goi2 = tmp_path / 'BaNin2.zip'
    with zipfile.ZipFile(goi2, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('BaNin/PHIEN_BAN.txt', 'Mã nguồn: abc\n')
        z.writestr('BaNin/python/python.exe', 'x')
        z.writestr('BaNin/bin/SHA256.txt', 'a' * 64 + '  banin.exe\n' + 'x' * 2000)
        z.writestr('BaNin/bin/banin.exe', 'x')
    with pytest.raises(goi_ma.PackageError, match=r'bin/SHA256\.txt quá lớn \(>1024 byte\)'):
        goi_ma.split_package(goi2, tmp_path / 'ra2')
    assert not list((tmp_path / 'ra2').glob('*.zip')) if (tmp_path / 'ra2').exists() else True


def test_filename_quote_va_nosniff_csp_tep_inline_1033():
    """#1033 (25/12/2026): 3 tuyến tải tệp còn dựng `filename="…"` thô (CSV VBDLIS dia_ban,
    xuất nhật ký, tải báo cáo ngày) nay qua dau_ten_file RFC 5987 (filename ASCII + filename*
    UTF-8 quote) như tho.py; hai tuyến sau thêm nosniff tường minh; ảnh kế hoạch inline
    (tho.anh_ke_hoach) gắn nosniff + CSP sandbox ngay tại tuyến, không chỉ dựa middleware.
    Bản Rust vbdlis_tien_do/bao_cao_ngay đổi cùng kỳ vọng."""
    from trung_tam.dau_tep import file_name_prefix
    assert file_name_prefix('báo cáo "x".xlsx') == \
        'attachment; filename="bao cao x.xlsx"; filename*=UTF-8\'\'b%C3%A1o%20c%C3%A1o%20%22x%22.xlsx'
    for tep in ('dia_ban.py', 'nhat_ky.py', 'tien_do_bao_cao_ngay.py'):
        ma = (GOC / 'trung_tam' / 'routers' / tep).read_text('utf-8')
        assert 'file_name_prefix(' in ma, tep
        assert 'filename=\\"' not in ma, tep
    for tep in ('nhat_ky.py', 'tien_do_bao_cao_ngay.py'):
        ma = (GOC / 'trung_tam' / 'routers' / tep).read_text('utf-8')
        assert "'X-Content-Type-Options': 'nosniff'" in ma, tep
    tho = (GOC / 'trung_tam' / 'routers' / 'tho.py').read_text('utf-8')
    anh = tho.split('def anh_ke_hoach')[1].split('@router.')[0]
    assert "'X-Content-Type-Options': 'nosniff'" in anh and "'Content-Security-Policy': 'sandbox'" in anh
    rs = (GOC / 'rust' / 'crates' / 'may_chu' / 'src' / 'tuyen_ghi' / 'vbdlis_tien_do.rs').read_text('utf-8')
    assert 'crate::tep::dau_ten_file(&ten, "attachment")' in rs
    rs2 = (GOC / 'rust' / 'crates' / 'may_chu' / 'src' / 'tuyen_ghi' / 'bao_cao_ngay.rs').read_text('utf-8')
    assert "filename*=UTF-8''BAO_CAO_CONG_VIEC.xlsx" in rs2


def test_tran_than_theo_tuyen_ha_300_xuong_64_hai_ban():
    # #1029: header Authorization/cookie giả trước đây nâng MỌI tuyến lên 300 MB.
    # Nay tuyến thường có phiên trần 64 MB (= thân JSON/form hợp lệ lớn nhất:
    # TRAN_DAY_LEN cửa Rust, tệp thô 60 MB, ảnh 25 MB); chỉ hai tuyến thân thô
    # stream ra đĩa giữ 300 MB; không phiên vẫn 1 MB. Hai bản Python/Rust khớp.
    from trung_tam import bao_mat as BM
    assert BM.BODY_LIMIT == 64 * 1024 * 1024
    assert BM.body_limit('POST', '/api/v1/don', True) == BM.BODY_LIMIT
    assert BM.body_limit('PUT', '/api/v1/nhap/dia-ban/9/ban-do/to', True) == BM.BODY_LIMIT
    assert BM.body_limit('PUT', '/api/v1/nhap/tep/' + 'a' * 64, True) == BM.CAP_BODY
    assert BM.body_limit('PUT', '/api/v1/dia-ban/9/ho-so-quet/zip', True) == BM.CAP_BODY
    # sai phương thức / thêm đoạn đường dẫn thì không được trần 300 MB
    assert BM.body_limit('POST', '/api/v1/nhap/tep/' + 'a' * 64, True) == BM.BODY_LIMIT
    assert BM.body_limit('PUT', '/api/v1/nhap/tep/a/b', True) == BM.BODY_LIMIT
    assert BM.body_limit('PUT', '/api/v1/nhap/tep/' + 'a' * 64, False) == BM.CAP_NO_SIGN_IN
    than_lon_rs = (GOC / 'rust/crates/may_chu/src/than_lon.rs').read_text(encoding='utf-8')
    assert 'const BODY_LIMIT: u64 = 64 * 1024 * 1024;' in than_lon_rs
    assert 'pub fn body_limit(method: &Method, path: &str, has_session: bool) -> u64' in than_lon_rs
    chuyen_tiep_rs = (GOC / 'rust/crates/may_chu/src/chuyen_tiep.rs').read_text(encoding='utf-8')
    assert 'crate::than_lon::body_limit(&dau.method, dau.uri.path(), co_dang_nhap)' in chuyen_tiep_rs
    # thân 413 lớp ngoài Python gọn như serde_json Rust (Kiểm #800 đỏ
    # moc_qua_lon thân khác byte: json.dumps mặc định thêm dấu cách)
    bao_mat_py = (GOC / 'trung_tam/bao_mat.py').read_text(encoding='utf-8')
    assert "separators=(',', ':')" in bao_mat_py


def test_content_length_dang_la_dem_byte_thuc_khong_500():
    # #1029: Content-Length dạng lạ trước đây lọt cả hai lớp Python — bao_mat thấy
    # header có mặt nên không đếm byte thực (chỉ đếm khi length is None), 5 tuyến
    # tải lên int(...) thẳng nên ValueError 500; chuỗi >4300 chữ số cũng ValueError
    # ở int(). Nay declared_length: dạng lạ → None (đếm thực như chunked, khớp cửa
    # Rust parse::<u64>().ok()), chữ số dài bất thường → mốc quá mọi trần.
    import asyncio

    from trung_tam import bao_mat as BM
    assert BM.declared_length({}) is None
    assert BM.declared_length({'content-length': ' 123 '}) == 123
    assert BM.declared_length({'content-length': '0007'}) == 7
    # toàn số 0 là 0 thật (không phải dạng lạ): lstrip('0') rỗng từng làm int('') ValueError — Kiểm tổng #834
    for khong in ('0', '000', ' 0 ', '0' * 5000):
        assert BM.declared_length({'content-length': khong}) == 0, khong
    for la in ('', 'abc', '-5', '+5', '1.5', '12a', '²', '٣'):
        assert BM.declared_length({'content-length': la}) is None, la
    assert BM.declared_length({'content-length': '9' * 5000}) == 10 ** 18
    assert BM.declared_length({'content-length': '0' * 5000 + '7'}) == 7
    # không còn int(content-length) thô ở routers; cả 5 chỗ qua declared_length
    tong = 0
    for tep in (GOC / 'trung_tam' / 'routers').glob('*.py'):
        ma = tep.read_text('utf-8')
        assert "int(request.headers.get('content-length')" not in ma, tep.name
        tong += ma.count('bao_mat.declared_length(request.headers)')
    assert tong == 5

    async def goi(content_length, than):
        async def app(scope, receive, send):
            while True:
                tin = await receive()
                if tin['type'] == 'http.disconnect' or not tin.get('more_body'):
                    break
            await send({'type': 'http.response.start', 'status': 200,
                        'headers': [(b'content-type', b'application/json')]})
            await send({'type': 'http.response.body', 'body': b'{"ok":true}'})
        scope = {'type': 'http', 'method': 'POST', 'path': '/api/v1/don', 'headers': [
            (b'content-length', content_length.encode())] if content_length is not None else [],
            'client': ('203.0.113.9', 1234)}
        da_gui = []

        async def receive():
            return {'type': 'http.request', 'body': than, 'more_body': False}

        async def send(tin):
            da_gui.append(tin)
        await BM.SecurityLayer(app)(scope, receive, send)
        return next(t['status'] for t in da_gui if t['type'] == 'http.response.start')

    lon = b'x' * (BM.CAP_NO_SIGN_IN + 1)          # không phiên: trần 1 MB
    assert asyncio.run(goi('abc', lon)) == 413    # dạng lạ: đếm byte thực, không lọt
    assert asyncio.run(goi('-5', lon)) == 413
    assert asyncio.run(goi('9' * 5000, b'x')) == 413   # khai khổng lồ: 413, không ValueError
    assert asyncio.run(goi('abc', b'x')) == 200   # dạng lạ mà thân nhỏ: qua như chunked
    assert asyncio.run(goi('1', b'x')) == 200
    assert asyncio.run(goi('0', b'')) == 200      # Content-Length 0: qua, không ValueError (Kiểm tổng #834)
    assert asyncio.run(goi('000', b'')) == 200


def test_than_json_may_tho_python_vuot_tran_16mib_bi_chan_1029(tmp_path):
    # #1029: bản Python của máy thợ (tho.Server.call) khớp TRAN_THAN bản Rust (#1930) — đúng trần đọc trọn,
    # thân chunked không Content-Length vượt trần thì lỗi ngay, không thử lại (kể cả mã 502), không nạp trọn vào RAM.
    import httpx

    from trung_tam import tho
    assert tho.RESPONSE_BODY_CAP == 16 * 1024 * 1024
    for tep in ('rust/crates/tho/src/may_chu.rs', 'rust/crates/banin/src/day_len/gui.rs'):
        assert 'TRAN_THAN: usize = 16 * 1024 * 1024' in (GOC / tep).read_text('utf-8'), tep
    assert 'self.http.stream(' in (GOC / 'trung_tam/tho.py').read_text('utf-8')   # không http.request nạp trọn thân
    count = {'vuot': 0}

    def handle(request):
        if request.url.path == '/dung-tran':
            return httpx.Response(200, content=b'{"x":"' + b'a' * (tho.RESPONSE_BODY_CAP - 8) + b'"}',
                                  headers={'content-type': 'application/json'})
        if request.url.path == '/vuot-tran':
            count['vuot'] += 1
            return httpx.Response(502, content=(b'x' * 1024 * 1024 for _ in range(17)))
        if request.url.path == '/loi-lon':
            return httpx.Response(500, content=(b'x' * 1024 * 1024 for _ in range(17)))
        return httpx.Response(200, json={'ok': True})

    server = tho.Server(httpx.Client(transport=httpx.MockTransport(handle), base_url='http://may-chu-thu'))
    assert server.call('GET', '/nho') == {'ok': True}
    assert len(server.call('GET', '/dung-tran')['x']) == tho.RESPONSE_BODY_CAP - 8
    with pytest.raises(tho.ServerError, match='16 MiB') as error:
        server.call('GET', '/vuot-tran')
    assert error.value.ma_http is None and count['vuot'] == 1   # vượt trần: không thử lại 3 lần như lỗi mạng / 502 thường
    # thân lỗi của download (tệp lớn ghi thẳng ra đĩa) cũng chỉ đọc có trần để lấy câu lỗi
    with pytest.raises(tho.ServerError, match='máy chủ trả mã 500'):
        server.download('/loi-lon', tmp_path / 'goi.zip')
    assert not (tmp_path / 'goi.zip').exists()


def test_than_json_day_len_python_vuot_tran_16mib_bi_chan_1029(monkeypatch):
    # #1029: đẩy lên bằng bản Python (day_len.create_send) khớp TRAN_THAN bản Rust (#1930) — đúng trần đọc trọn,
    # thân chunked không Content-Length vượt trần thì CannotPush, dừng đọc theo byte thực.
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from trung_tam import day_len
    for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy'):
        monkeypatch.delenv(name, raising=False)   # máy chủ giả ở 127.0.0.1: không đi qua proxy của môi trường chạy test
    monkeypatch.setenv('NO_PROXY', '127.0.0.1,localhost')
    monkeypatch.setenv('no_proxy', '127.0.0.1,localhost')
    assert day_len.RESPONSE_BODY_CAP == 16 * 1024 * 1024
    assert 'kh.stream(' in (GOC / 'trung_tam/day_len.py').read_text('utf-8')   # không kh.request nạp trọn thân

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == '/dung-tran':
                body = b'{"x":"' + b'a' * (day_len.RESPONSE_BODY_CAP - 8) + b'"}'
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(200)
                self.send_header('Transfer-Encoding', 'chunked')
                self.send_header('Connection', 'close')
                self.end_headers()
                chunk = b'x' * 1024 * 1024
                for _ in range(17):
                    self.wfile.write(b'%x\r\n' % len(chunk) + chunk + b'\r\n')
                self.wfile.write(b'0\r\n\r\n')

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        send = day_len.create_send(f'http://127.0.0.1:{server.server_address[1]}', 'phien-thu')
        assert len(send('GET', '/dung-tran')['x']) == day_len.RESPONSE_BODY_CAP - 8
        with pytest.raises(day_len.CannotPush, match='16 MiB'):
            send('GET', '/vuot-tran')
    finally:
        server.shutdown()


@pytest.mark.thu_model_that
def test_than_llm_python_vuot_tran_16mib_bi_chan_1029(monkeypatch):
    # #1029: bản Python của llm_ocr (kiểm kết nối / thử model / gọi OCR) khớp TRAN_THAN bản Rust (#1930) — đúng trần
    # đọc trọn, thân chunked không Content-Length vượt trần thì ChunkedEncodingError như thân đứt (chuyển nhà cung cấp),
    # không nạp trọn thân phình vào RAM.
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from ocr import llm_ocr
    for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy'):
        monkeypatch.delenv(name, raising=False)   # máy chủ giả ở 127.0.0.1: không đi qua proxy của môi trường chạy test
    monkeypatch.setenv('NO_PROXY', '127.0.0.1,localhost')
    monkeypatch.setenv('no_proxy', '127.0.0.1,localhost')
    monkeypatch.setenv('BANIN_LLM_TRAN_KHOA', 'k')
    assert llm_ocr.RESPONSE_BODY_CAP == 16 * 1024 * 1024
    assert 'TRAN_THAN: usize = 16 * 1024 * 1024' in (GOC / 'rust/crates/llm_ocr/src/gui.rs').read_text('utf-8')
    source = (GOC / 'scripts/ocr/llm_ocr.py').read_text('utf-8')
    assert source.count('_capped_request(requests.') == 6   # kiểm kết nối + thử model + Gemini/OpenAI, không lượt nào đọc thân không trần

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self):
            self.rfile.read(int(self.headers.get('Content-Length') or 0))
            try:
                if self.path.startswith('/dung-tran/'):
                    body = b'{"x":"' + b'a' * (llm_ocr.RESPONSE_BODY_CAP - 8) + b'"}'
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(200)
                    self.send_header('Transfer-Encoding', 'chunked')
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    chunk = b'x' * 1024 * 1024
                    for _ in range(17):
                        self.wfile.write(b'%x\r\n' % len(chunk) + chunk + b'\r\n')
                    self.wfile.write(b'0\r\n\r\n')
            except (BrokenPipeError, ConnectionResetError):
                pass   # phía đọc dừng ngay khi vượt trần, không nhận phần còn lại

        do_GET = do_POST = _reply

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        root = f'http://127.0.0.1:{server.server_address[1]}'
        exact = {'name': 'gia', 'kind': 'openai', 'base_url': f'{root}/dung-tran/v1',
                 'key_env': ['BANIN_LLM_TRAN_KHOA'], 'model': 'm'}
        over = {**exact, 'base_url': f'{root}/vuot-tran/v1'}
        assert llm_ocr.check_connection([exact])[0] is True
        assert llm_ocr.test_model([exact]) == (True, '', 'gia')          # đúng trần: đọc trọn như cũ
        ok, reason = llm_ocr.check_connection([over])
        assert ok is False and 'không kết nối được' in reason            # vượt trần: như lỗi mạng, không đạt
        ok, kind, why = llm_ocr.test_model([over])
        assert (ok, kind) == (False, 'mang') and 'ChunkedEncodingError' in why
        with pytest.raises(llm_ocr.requests.exceptions.ChunkedEncodingError, match='16 MiB'):
            llm_ocr._call_openai(over, '', 'k')                          # lượt OCR thật: cùng lỗi mạng như bản Rust
    finally:
        server.shutdown()
