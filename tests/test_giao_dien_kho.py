"""Giao diện ở chế độ kho Drive (giai đoạn 5) trên Drive + Sheets giả: danh sách lấy từ kho (Excel, hồ sơ của đơn vị OCR, phiên, bảng
rà soát) thành đường dẫn ảo mà commands.build_argv đổi ra kho:…, tải file lên kho, hồ sơ của đơn vị trên kho, lệnh Bước 0 / 4 theo đơn vị,
bảng điều phối (kho/dieu_phoi — giao diện đã bỏ chế độ nhiều máy), ⬇ Tải về kết quả, bộ bản đồ và .dgn trên kho. Fixture `kg`
(và KHO, AN, BINH, DB) dùng chung cho tests/api/* và các test kho khác."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import config
import kho
from kho import bang as B, dieu_phoi, khoa, xac_thuc
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoChuaDangNhap
from ocr import review

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import commands, kho_ui, paths, tien_trinh  # noqa: E402

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'


@pytest.fixture
def kg(dia_ban_tam, tmp_path, monkeypatch):
    """Chế độ kho trên địa bàn tạm t/p: Drive giả có t/p + _he_thong chia cho An, Bình; kho_ui.ket_noi → An (máy MAY_A)."""
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in (DB, '_he_thong'):
        fid = kk.dam_bao_diem_vao(p).id
        for email in (AN, BINH):
            mc.chia_se(fid, email, 'writer')
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

    def mo(may='MAY_A', email=AN):
        k = Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec='giao_dien'), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(email), k.ai, KHO)
    kn = mo()
    monkeypatch.setattr(kho_ui, 'ket_noi', lambda: kn)
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: mo())
    kho_ui.lam_moi()
    yield SimpleNamespace(mc=mc, ms=ms, mo=mo, kk=kk, k=kn[0], b=kn[1])
    kho_ui.lam_moi()


def test_excel_tren_kho_tai_len_chon_va_lenh(kg):
    assert paths.list_raw_excel() == []
    kq = kho_ui.tai_len_excel([('TDP Bích Động.xlsx', b'excel 1'), ('TDP B.xlsx', b'excel 2')])
    assert [d for _, d, _ in kq] == [f'{DB}/dau_vao/excel/TDP Bích Động.xlsx', f'{DB}/dau_vao/excel/TDP B.xlsx']
    ds = paths.list_raw_excel()
    assert [p.name for p in ds] == ['TDP B.xlsx', 'TDP Bích Động.xlsx'] and not ds[0].exists()      # đường dẫn ảo trong data/
    assert kho_ui.tai_len_excel([('TDP B.xlsx', b'khac')])[0][2].startswith('đã có file cùng tên')
    assert kg.k.doc_bytes(f'{DB}/dau_vao/excel/TDP B.xlsx') == b'excel 2'                            # không đè
    script, args, _ = commands.build_argv(1, {'run_id': 'p1', 'moi': str(ds[1]), 'tdp': 'Bích Động'})
    assert script == 'chay_tren_kho.py' and 'kho:dau_vao/excel/TDP Bích Động.xlsx' in args


def test_ho_so_quet_tren_kho_tai_len_va_tinh_trang_don_vi(kg):
    """Tải lên vào thẳng <đơn vị>/<Mã>/ trên kho; đếm hồ sơ của đơn vị trên kho (paths.tinh_trang_don_vi → kho_ui) cho chú thích Bước 4,
    biết file sẽ bị bỏ qua (ZIP đặt thẳng qua web vào thư mục đơn vị); thư mục <Mã>/ chỉ có "GCN.pdf" tính theo mã của thư mục."""
    kq = {t: (d, g) for t, d, g in kho_ui.tai_len_ho_so('bo1', [
        ('HS1-GCN.pdf', b'%PDF 1'), ('HS1-GT.pdf', b'%PDF 2'), ('HS2-GCN.pdf', b'%PDF 3'), ('ghi chu.pdf', b'x'), ('hong.zip', b'PK'),
        ('a.txt', b'')])}
    assert kq['HS1-GCN.pdf'][0] == f'{DB}/dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf'                 # vào thẳng <đơn vị>/<Mã>/
    assert kq['hong.zip'][0] is None and 'ZIP hỏng' in kq['hong.zip'][1] and kq['a.txt'] == (None, 'chỉ nhận PDF hoặc ZIP')
    assert kq['ghi chu.pdf'][0] is None and 'cú pháp' in kq['ghi chu.pdf'][1]
    kg.k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/bo1/bo2.zip', b'PK')                                 # ZIP đặt thẳng trên kho (web)
    kg.k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/bo1/HS9/GCN.pdf', b'%PDF 9')                         # thư mục <Mã>/ chỉ tên loại
    kho_ui.lam_moi()
    tt = paths.tinh_trang_don_vi('bo1')
    assert sorted(tt['ho_so']) == ['HS1', 'HS2', 'HS9'] and tt['zip'] == ['bo2.zip'] and tt['phien'] == 'ocr_bo1'
    assert commands.cau_don_vi(tt) == 'Đơn vị có 3 hồ sơ, 0 đã OCR — lần này OCR 3 hồ sơ chưa OCR'
    with pytest.raises(ValueError):
        kho_ui.tai_len_ho_so('a:b', [('HS1-GCN.pdf', b'x')])


def test_phien_tren_kho_trang_thai_bang_ra_soat_it_truy_van(kg, monkeypatch):
    k, b, g = kg.k, kg.b, f'{DB}/dot'
    k.ghi_bytes(f'{g}/p1/phan_loai/PHAN_LOAI_DAT.xlsx', b'x')
    k.ghi_bytes(f'{g}/p1/phan_loai/phan_loai.json', json.dumps({'tdp': 'Bích Động'}).encode())
    k.ghi_bytes(f'{g}/p1/bieu_mau/dat_o/a.docx', b'docx')
    k.ghi_bytes(f'{g}/p2/manifest.json', b'{}')
    for p in ('manifest.json', 'tong_ket.json', 'bao_cao/BaoCao.xlsx'):
        k.ghi_bytes(f'{g}/p3/{p}', b'{}')
    review.tao_ra_soat_sheets(b, k.tao_sheet(f'{g}/p3/ra_soat.xlsx').id, [], [], {})
    kg.mc.tien_gio(5)
    review.tao_ra_soat_sheets(b, k.tao_sheet(f'{g}/p3/ra_soat_moi_20261027_090000.xlsx').id, [], [], {})
    k.ghi_bytes(f'{DB}/theo_doi/THEO_DOI_GCN.xlsx', b'so')
    goi, goc = [], k.dr.files_list
    monkeypatch.setattr(k.dr, 'files_list', lambda q, *a, **kw: goi.append(q) or goc(q, *a, **kw))
    dot = dict(paths.list_dot())
    assert set(dot) == {'p1', 'p2', 'p3'} and dot['p1']['phan_loai'] and dot['p1']['tdp'] == 'Bích Động'
    assert (dot['p2']['ocr'], dot['p2']['ocr_xong'], dot['p3']['ocr_xong']) == (True, False, True)
    assert len(goi) <= 3                                  # dot/, mọi thư mục phiên, các thư mục con cần — không vài truy vấn mỗi phiên
    assert paths.list_tdp() == {'Bích Động': ['p1']} and dict(paths.list_batches()) == {'p2': False, 'p3': True}
    rs = paths.list_ra_soat('p3')
    assert [p.name for p in rs] == ['ra_soat_moi_20261027_090000.xlsx', 'ra_soat.xlsx'] and not rs[0].is_absolute()
    assert tien_trinh.trang_thai_dot('p1') == {0: None, 1: 'xong', 2: 'xong', 3: 'xong', 4: 'chua', 5: 'chua'}
    assert tien_trinh.trang_thai_dot('p2')[4] == 'dang'
    assert (tien_trinh.trang_thai_dot('p3')[4], tien_trinh.trang_thai_dot('p3')[5]) == ('xong', 'xong')   # bảng sau báo cáo 5 s: chưa cũ
    _, args, _ = commands.build_argv(5, {'batch_id': 'p3', 'ra_soat': str(rs[0])})
    assert args[args.index('--ra-soat') + 1] == 'ra_soat_moi_20261027_090000.xlsx'           # Bước 5 đọc thẳng Google Sheet theo tên
    kg.mc.tien_gio(120)                                   # bảng rà soát mới hơn báo cáo quá 60 giây → Bước 5 'cu' (14/11/2026)
    review.tao_ra_soat_sheets(b, k.tao_sheet(f'{g}/p3/ra_soat_moi_20261027_100000.xlsx').id, [], [], {})
    kho_ui.lam_moi()
    assert tien_trinh.trang_thai_dot('p3')[5] == 'cu'


def test_loi_kho_khong_vo_trang(kg, monkeypatch):
    def hong():
        raise KhoChuaDangNhap('Máy này chưa đăng nhập Gmail của bạn')
    monkeypatch.setattr(kho_ui, 'ket_noi', hong)
    kho_ui.lam_moi()
    assert paths.list_dot() == [] and 'chưa đăng nhập' in kho_ui.loi_gan_nhat()


def test_buoc1_tren_kho_canh_bao_ghi_de_phien_da_co(kg, monkeypatch):
    """Chế độ kho: phiên đã có kết quả Bước 1 trên kho → cảnh báo sẽ bị ghi đè (data/ trên máy trống, không kiểm ở đó được). Hỏi thẳng
    kho, không theo danh sách phiên đang nhớ: máy khác vừa chạy Bước 1 phiên đó thì cảnh báo vẫn hiện."""
    monkeypatch.setattr(kho_ui, 'NHO_NGAN_GIAY', 0)
    kho_ui.tai_len_excel([('TDP A.xlsx', b'x')])
    p = {'moi': str(paths.list_raw_excel()[0]), 'tdp': 'A'}

    def canh_bao(ma):
        return [w for w in commands.build_argv(1, {**p, 'run_id': ma})[2] if 'đã có kết quả Bước 1' in w]
    assert canh_bao('p1') == [] and 'p1' not in dict(paths.list_dot())            # danh sách phiên nhớ NHO_GIAY từ đây
    kg.mo('MAY_B', BINH)[0].ghi_bytes(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', b'x')    # máy khác vừa chạy Bước 1 phiên p1
    assert 'p1' not in dict(paths.list_dot())                                     # danh sách còn cũ…
    assert canh_bao('p1') == ['Mã phiên "p1" đã có kết quả Bước 1 trên kho — sẽ bị ghi đè; nên dùng mã mới']    # …cảnh báo vẫn có
    assert canh_bao('p2') == []


def test_lenh_buoc_ocr_theo_don_vi_tren_kho(kg):
    """Chế độ kho: Bước 0 / Bước 4 của luồng OCR bọc qua bộ chạy với --don-vi (script sắp + liệt kê nguồn của đơn vị ngay trên Drive);
    Bước 4 mang --dot ocr_<đơn vị> cho bộ chạy (khóa phiên); kết quả mở trên Drive là bảng rà soát của phiên."""
    def lenh(stage, p):
        return commands.build_argv(stage, p)[1]
    p = {'don_vi': 'Bích Động', 'batch_id': 'ocr_bich_dong', 'workers': 3, 'engine': 'llm'}
    assert lenh(4, p) == ['--buoc', '4', '--dot', 'ocr_bich_dong', '--', '4_ocr_processor.py', '--don-vi', 'Bích Động', '--engine',
                          'llm', '--workers', '3']
    assert lenh(4, {**p, 'ghi_de': True})[-1] == '--ghi-de' and '--ghi-de' not in lenh(4, p)
    assert lenh(0, {'luong': 'ocr', 'don_vi': 'Bích Động', 'sap_xep': True}) == [
        '--buoc', '0', '--', '0_kiem_tra.py', '--luong', 'ocr', '--don-vi', 'Bích Động', '--sap-xep']
    assert lenh(4, {'batch_id': 'phien_2026-10-28', 'chi_tao_ra_soat': True})[-4:] == [
        '4_ocr_processor.py', '--dot', 'phien_2026-10-28', '--chi-tao-ra-soat']
    assert kho_ui.logic(paths.ROOT / commands.ket_qua_duong_dan(4, p)) == f'{DB}/dot/ocr_bich_dong/ra_soat.xlsx'


def test_bang_dieu_phoi(kg, tmp_path, monkeypatch):
    """kho/dieu_phoi.bang_dieu_phoi (giữ ở dòng lệnh; giao diện đã bỏ bảng điều phối 29/10/2026): xong = dấu đã hoan_tat (thuộc tính ht,
    dấu cũ thì đọc nội dung một lần); dấu chưa hoan_tat (máy đang dời file / thêm dòng, hoặc treo sau khi ghi dấu) và khóa hồ sơ còn
    sống = đang làm."""
    from test_dieu_phoi import _im, _tiep_nhan, ocr_gia
    k, b = _tiep_nhan(kg, ['HS01', 'HS02', 'HS03', 'HS04', 'HS05'])
    ph = dieu_phoi.Phien(DB, 'p1')
    _, _, groups = dieu_phoi.doc_manifest(k, ph)
    assert dieu_phoi.lam_mot_ho_so(k, b, ph, dieu_phoi.bang_ra_soat(k, ph), 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'),
                                   tmp_path / 'A', in_ra=_im) == 'xong'
    kb = kg.mo('MAY_B', BINH)[0]
    assert khoa.gianh_khoa(kb, ph.khoa_hs('HS02'), cho=0) is not None
    assert dieu_phoi.ghi_dau(kb, ph, 'HS03', {'ma_ho_so': 'HS03', 'may': 'MAY_B', 'hoan_tat': False}, cho=0) is not None  # treo sau dấu
    k.ghi_bytes(ph.dau('HS04'), json.dumps({'ma_ho_so': 'HS04', 'hoan_tat': True}).encode())          # dấu hoàn tất ghi trước khi có ht
    assert [(r['ma'], r['trang_thai'], r['may']) for r in dieu_phoi.bang_dieu_phoi(kg.k, ph, groups)] == [
        ('HS01', 'xong', 'MAY_A'), ('HS02', 'dang', 'MAY_B'), ('HS03', 'dang', 'MAY_B'), ('HS04', 'xong', 'MAY_A'), ('HS05', 'chua', '')]
    doc, goc = [], k.dr.doc_noi_dung
    monkeypatch.setattr(k.dr, 'doc_noi_dung', lambda fid, *a, **kw: doc.append(fid) or goc(fid, *a, **kw))
    biet_xong = set()
    for _ in range(2):
        dieu_phoi.bang_dieu_phoi(k, ph, groups, biet_xong)
    assert len(doc) == 3                     # HS01 có ht: không đọc; HS03 chưa hoan_tat: đọc mỗi lần; HS04 dấu cũ: đọc một lần rồi nhớ


def test_kho_tai_ve_ket_qua(kg, monkeypatch):
    """Bước 3 xong trên kho: ⬇ Tải về (kho_ui.tai_ve) — lấy tên chưa đọc kho; gọi hàm mới đọc, đơn Word của bieu_mau/ nén zip trong
    RAM (Kho.doc_bytes, không ghi đĩa), bỏ đơn cũ _cu_<giờ>/, Google Sheet LY_DO_CHUA_TAO xuất xlsx. Kết quả là một bảng (Bước 1) →
    tải đúng file đó, tên '<phường/xã> phân loại đất.xlsx'; thư mục báo cáo Bước 5 bỏ bản xem Google Sheet _xem."""
    import io
    import zipfile
    k, g = kg.k, f'{DB}/dot/p1'
    k.ghi_bytes(f'{g}/bieu_mau/dat_o/Nguyễn Văn A.docx', b'don A')
    k.ghi_bytes(f'{g}/bieu_mau/nong_nghiep_co_chu/B.docx', b'don B')
    k.ghi_bytes(f'{g}/bieu_mau/_cu_20261027_090000/dat_o/C.docx', b'don cu')
    k.tao_sheet(f'{g}/bieu_mau/LY_DO_CHUA_TAO_p1.xlsx')
    kg.mc.xuat_sheet = lambda fid: b'xlsx xuat tu sheet'
    doc, goc_doc = [], k.doc_bytes
    monkeypatch.setattr(k, 'doc_bytes', lambda p, *a, **kw: doc.append(p) or goc_doc(p, *a, **kw))
    monkeypatch.setattr(k, 'tai_ve', lambda *a, **kw: pytest.fail('Tải về không được ghi file xuống đĩa'))
    ten, ham = kho_ui.tai_ve(kho_ui.logic(paths.ROOT / commands.ket_qua_duong_dan(3, {'run_id': 'p1'})))
    assert ten == 'p1_bieu_mau.zip' and doc == []                                          # lấy tên chưa đọc gì từ kho
    z = zipfile.ZipFile(io.BytesIO(ham()))
    assert sorted(z.namelist()) == ['LY_DO_CHUA_TAO_p1.xlsx', 'dat_o/Nguyễn Văn A.docx', 'nong_nghiep_co_chu/B.docx']
    assert z.read('dat_o/Nguyễn Văn A.docx') == b'don A' and z.read('LY_DO_CHUA_TAO_p1.xlsx') == b'xlsx xuat tu sheet'
    k.tao_sheet(f'{g}/phan_loai/PHAN_LOAI_DAT.xlsx')
    ten, ham = kho_ui.tai_ve(kho_ui.logic(paths.ROOT / commands.ket_qua_duong_dan(1, {'run_id': 'p1'})))
    assert (ten, ham()) == ('p phân loại đất.xlsx', b'xlsx xuat tu sheet')      # '<phường/xã> phân loại đất' (config.ten_phan_loai)
    k.ghi_bytes(f'{g}/bao_cao/BaoCao_ThuThap_OCR_27-10-2026_09h00.xlsx', b'bao cao')
    k.tao_sheet(f'{g}/bao_cao/BaoCao_ThuThap_OCR_27-10-2026_09h00_xem.xlsx')
    ten, ham = kho_ui.tai_ve(f'{g}/bao_cao')
    assert ten == 'p1_bao_cao.zip' and zipfile.ZipFile(io.BytesIO(ham())).namelist() == ['BaoCao_ThuThap_OCR_27-10-2026_09h00.xlsx']


def test_kho_tai_ve_phan_loai_ten_phuong_xa(kg):
    """Bước 1 xong trên kho: ⬇ Tải về lưu kết quả tên '<phường/xã> phân loại đất.xlsx' (người dùng chốt 30/10/2026) như tên Google
    Sheet bộ chạy đặt — phường/xã ở đây là TDP của phiên trùng tên thư mục địa bàn khi bỏ dấu (xã 2 cấp, như "Cẩm Lý" của cam_ly);
    đường dẫn trên kho vẫn là tên logic PHAN_LOAI_DAT.xlsx."""
    k, g = kg.k, f'{DB}/dot/p1/phan_loai'
    k.tao_sheet(f'{g}/{config.PHAN_LOAI_FILE}')
    k.ghi_bytes(f'{g}/phan_loai.json', json.dumps({'tdp': 'P'}).encode())
    kg.mc.xuat_sheet = lambda fid: b'xlsx xuat tu sheet'
    ten, ham = kho_ui.tai_ve(f'{g}/{config.PHAN_LOAI_FILE}')
    assert (ten, ham()) == ('P phân loại đất.xlsx', b'xlsx xuat tu sheet')


# ---------------------------------------------------------------- trang Bản đồ: bộ, tải .dgn lên kho, đọc qua bộ chạy, Hủy
BO_FILE = f'{DB}/ban_do/bo_ban_do.json'


def test_bo_ban_do_tren_kho_sua_tu_ban_moi_nhat(kg):
    from core import ban_do as BD
    assert BD.cac_bo() == {'chinh': None, 'bo': {}}
    ma, cfg = BD.tao_bo('Trước quy hoạch')
    assert ma == 'truoc_quy_hoach' and cfg['chinh'] == ma and not (config.INPUT_BAN_DO / ma).exists()   # trên máy không tạo gì
    BD.tao_bo('Sau quy hoạch')
    assert BD.cac_bo()['chinh'] == 'truoc_quy_hoach'                                            # bộ tạo đầu tiên giữ bộ chính
    kb = kg.mo('MAY_B', BINH)[0]                                                               # Bình đổi màu trong lúc máy An còn nhớ bản cũ
    d = json.loads(kb.doc_bytes(BO_FILE))
    d['bo']['truoc_quy_hoach']['mau'] = '#123456'
    kb.ghi_bytes(BO_FILE, json.dumps(d).encode(), neu_phien_ban=kb.thong_tin(BO_FILE).phien_ban)
    BD.doi_bo('sau_quy_hoach', ten='Sau QH')
    BD.dat_bo_chinh('sau_quy_hoach')
    d = json.loads(kg.k.doc_bytes(BO_FILE))
    assert d['bo']['truoc_quy_hoach']['mau'] == '#123456' and d['bo']['sau_quy_hoach']['ten'] == 'Sau QH'   # không đè mất của Bình
    assert d['chinh'] == 'sau_quy_hoach' == BD.cac_bo()['chinh']
    with pytest.raises(ValueError, match='quản trị'):
        BD.xoa_bo('sau_quy_hoach')


def test_tai_dgn_len_kho_cung_ten_thi_thay_file(kg):
    from kho import dinh_danh as dd
    td = []
    kq = kho_ui.tai_len_dgn('sqh', [('DC81.dgn', b'ban 1'), ('ghi chu.txt', b'x')], tien_do=lambda *a: td.append(a))
    assert [(t, p) for t, p, _ in kq] == [('DC81.dgn', f'{DB}/dau_vao/ban_do/sqh/DC81.dgn'), ('ghi chu.txt', None)]
    assert td == [(0, 2, 'DC81.dgn'), (1, 2, 'ghi chu.txt')]                                   # thanh tiến độ: trước mỗi file
    id1 = kg.k.thong_tin(kq[0][1]).id
    assert kho_ui.tai_len_dgn('sqh', [('DC81.dgn', b'ban 2')])[0][2] == ''                     # cùng tên: thay file cũ, như chế độ máy
    t = kg.k.thong_tin(kq[0][1])
    assert t.id == id1 and kg.k.doc_bytes(t.duong_dan) == b'ban 2'
    assert [dd.ten(x.duong_dan) for x in kho_ui.dgn_kho('sqh')] == ['DC81.dgn']
