"""Hiệu năng tầng nền kho Drive + bộ chạy (Đợt A, 29/10/2026): trần số lời gọi Drive / Sheets và giây chờ cố định của các thao tác
chính, đếm trên Drive giả + Sheets giả (mỗi phương thức công khai của DriveGia / SheetsGia = một yêu cầu HTTP của DriveRest /
SheetsRest thật, chỉ tính lời gọi ngoài cùng; chờ cố định ghi qua tham số ngu, không ngủ thật). Trần = số đo sau sửa + biên nhỏ; số
trước sửa ghi ở chú thích từng test (đo bằng bộ đo hieu_nang/bo_do, main 8c40e94). Kèm các rào nhiều máy phải giữ nguyên: tạo-đua
thư mục, so phiên bản ba bên khi đẩy, sha256 lúc tải lên / kiem, T3-202 (máy khác dời cây) với bộ nhớ ID dùng chung."""

import functools
import inspect
import threading
from types import SimpleNamespace

import pytest

import config
import kho as kho_pkg
from kho import bang as B, dinh_danh as dd, dong_bo, drive_rest, khoa, vung_tam, xac_thuc
from kho import kho as kho_mod
from kho.bang_gia import MayChuSheets, SheetsGia
from kho.kho import Kho, LuotDo, NguoiLam
from kho.kho_gia import DriveGia, MayChuGia
from kho.loi import KhoLoi, KhoMatKetNoi

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 'bac_ninh/viet_yen'
P1 = f'{DB}/dot/p1'


class Dem:
    """Đếm lời gọi ngoài cùng của DriveGia / SheetsGia (theo luồng)."""

    def __init__(self):
        self.goi, self._sau = [], threading.local()

    def tu(self, moc):
        ds = self.goi[moc:]
        return SimpleNamespace(drive=sum(lop == 'drive' for lop, _ in ds), sheets=sum(lop == 'sheets' for lop, _ in ds),
                               ten=[t for _, t in ds])


@pytest.fixture
def dem(monkeypatch):
    d = Dem()
    for lop, loai in ((DriveGia, 'drive'), (SheetsGia, 'sheets')):
        for ten, ham in list(vars(lop).items()):
            if ten.startswith('_') or not inspect.isfunction(ham):
                continue

            def boc(self, *a, _h=ham, _t=ten, _l=loai, **kw):
                sau = getattr(d._sau, 'n', 0)
                if sau == 0:
                    d.goi.append((_l, _t))
                d._sau.n = sau + 1
                try:
                    return _h(self, *a, **kw)
                finally:
                    d._sau.n = sau
            monkeypatch.setattr(lop, ten, functools.wraps(ham)(boc))
    return d


@pytest.fixture
def dong_ho(monkeypatch):
    d = SimpleNamespace(t=1000.0)
    monkeypatch.setattr(kho_mod, '_dong_ho', lambda: d.t)
    return d


@pytest.fixture
def mc():
    """Drive giả: địa bàn bac_ninh/viet_yen + _he_thong chia sẻ (sửa) cho An và Bình; dot/p1 đã có (sau Bước 1)."""
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    kk = Kho(m.ket_noi(KHO), m.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in (DB, '_he_thong'):
        fid = kk.dam_bao_diem_vao(p).id
        for email in (AN, BINH):
            m.chia_se(fid, email, 'writer')
    kk.ghi_bytes(f'{P1}/manifest.json', b'{}')
    return m


@pytest.fixture
def tam(tmp_path, monkeypatch):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))


def kho_cua(m, email=AN, may='MAY_A', viec=None):
    ngu = []
    k = Kho(m.ket_noi(email), m.goc, KHO, NguoiLam(may=may, email=email, viec=viec), ngu=ngu.append)
    k.ngu_ds = ngu
    return k


def _vt_50(cay='ket_qua', noi_dung=b'{}'):
    vt = vung_tam.tao(4, 'p1', han_che_quyen=False)
    for i in range(50):
        f = vt.cuc_bo(f'{P1}/{cay}/hs{i // 10}/r{i:02d}.json')
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(noi_dung)
    return vt


# ------------------------------------------------------------------------------------------------ trần số lời gọi
def test_day_50_file_moi_khong_do_lai(mc, dem, dong_ho, tam):
    """A1: đẩy 50 file MỚI vào 5 thư mục mới (Kho lạnh) — một lượt liệt kê thay cho dò từng file hai lần. Trước: 280 Drive (221
    files.list) + 9 s chờ (≈ 121 s); sau: 70 + 9 s (≈ 37 s). tao_thang (A3, đang giữ khóa của bước): thư mục hs* là con của ket_qua lượt
    này vừa tạo → tạo thẳng, chỉ ket_qua (gốc phạm vi) chờ chỉ mục: 9 → 1,5 s."""
    k, vt = kho_cua(mc), _vt_50()
    m = len(dem.goi)
    da = dong_bo.day(k, vt, [f'{P1}/ket_qua'])
    r = dem.tu(m)
    assert r.drive <= 72 and sum(k.ngu_ds) == pytest.approx(9.0), (r.drive, r.ten)
    assert r.ten.count('files_list') <= 12 and r.ten.count('tai_len') == 50
    assert {kq['hanh_dong'] for kq in da.values()} == {'tao'} and all(kq.get('da_kiem') for kq in da.values())

    k2, vt2 = kho_cua(mc), _vt_50('ket_qua_2')
    m = len(dem.goi)
    dong_bo.day(k2, vt2, [f'{P1}/ket_qua_2'], tao_thang=[f'{P1}/ket_qua_2'])
    r = dem.tu(m)
    assert r.drive <= 67 and sum(k2.ngu_ds) == pytest.approx(1.5), (r.drive, r.ten)
    assert len([f for f in mc.files.values() if f['name'].startswith('hs') and not f['trashed']]) == 10


def test_day_50_file_sua_va_kiem(mc, dem, dong_ho, tam):
    """A1 + A2: đẩy 50 file SỬA — đọc lại theo ID một lần ngay trước khi quyết (rào phiên bản), Kho.tai_len nhận bản đó. Trước: 150
    Drive (100 files.get); sau: 102. kiem 50 file nhị phân Drive đã trả sha256 khớp lúc tải lên: trước 50 files.get, sau 0."""
    k0, vt0 = kho_cua(mc), _vt_50()
    dong_bo.day(k0, vt0, [f'{P1}/ket_qua'])
    k, vt = kho_cua(mc), vung_tam.tao(4, 'p1', han_che_quyen=False)
    dong_bo.keo(k, vt, [f'{P1}/ket_qua'])
    for i in range(50):
        vt.cuc_bo(f'{P1}/ket_qua/hs{i // 10}/r{i:02d}.json').write_bytes(b'{"sua": 1}')
    m = len(dem.goi)
    da = dong_bo.day(k, vt, [f'{P1}/ket_qua'])
    r = dem.tu(m)
    assert r.drive <= 104 and r.ten.count('files_get') == 50, (r.drive, r.ten)
    assert {kq['hanh_dong'] for kq in da.values()} == {'cap_nhat'}
    m = len(dem.goi)
    dong_bo.kiem(k, vt)
    assert dem.tu(m).drive == 0 and vt.trang_thai()['pha'] == 'kiem_xong'


def test_keo_theo_id_tu_danh_sach(mc, dem, dong_ho, tam):
    """A1: kéo thư mục 50 file (Kho lạnh) tải theo ID + sha256 của lượt liệt kê, không đọc lại từng file. Trước: 107 Drive (50
    files.get thừa); sau: 57."""
    k0, vt0 = kho_cua(mc), _vt_50()
    dong_bo.day(k0, vt0, [f'{P1}/ket_qua'])
    k, vt = kho_cua(mc), vung_tam.tao(4, 'p1', han_che_quyen=False)
    m = len(dem.goi)
    goc = dong_bo.keo(k, vt, [f'{P1}/ket_qua'])
    r = dem.tu(m)
    assert r.drive <= 58 and 'files_get' not in r.ten, (r.drive, r.ten)
    assert len(goc) == 50 and vt.cuc_bo(f'{P1}/ket_qua/hs4/r49.json').read_bytes() == b'{}'


def test_ghi_file_moi_hai_thu_muc_moi_khong_do_lai(mc, dem, dong_ho):
    """A1 (nhớ "vừa dò không thấy" trong một lời gọi): ghi file mới vào 2 thư mục chưa có. Trước: 12 Drive (8 files.list: dò hai lần)
    + 3 s; sau: 8 (4 files.list) + 3 s — hai thư mục vẫn tạo-đua (tạo, chờ chỉ mục, liệt kê)."""
    k = kho_cua(mc)
    k.thong_tin(f'{P1}/manifest.json')                              # Kho ấm tới dot/p1
    m = len(dem.goi)
    k.ghi_bytes(f'{P1}/moi_a/moi_b/x.json', b'1')
    r = dem.tu(m)
    assert r.drive <= 8 and r.ten.count('files_list') == 4 and r.ten.count('tao_thu_muc') == 2, (r.drive, r.ten)
    assert sum(k.ngu_ds) == pytest.approx(3.0)


def test_buoc4_mot_ho_so(dem, tmp_path, monkeypatch):
    """A1 + A3 Bước 4 nhiều máy: kết quả vào _tam/<Mã>__<hex> (tên ngẫu nhiên) tạo thẳng, không chờ chỉ mục, file không dò. Trước:
    HS02/HS03 43 Drive + 2/2 Sheets + 5,5 s chờ; sau: 34 + 2/2 + 4 s (2 s khóa + 2 s dấu: lõi "tạo trước, liệt kê sau" giữ nguyên)."""
    import test_dieu_phoi as tdp
    from kho import dieu_phoi
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in (tdp.DB, '_he_thong'):
        fid = kk.dam_bao_diem_vao(p).id
        for email in tdp.NGUOI.values():
            mc.chia_se(fid, email, 'writer')
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))
    ngu = []

    def mo(may='MAY_A'):
        k = Kho(mc.ket_noi(tdp.NGUOI[may]), mc.goc, KHO, NguoiLam(may=may, email=tdp.NGUOI[may], viec=f'job_{may}'), ngu=ngu.append)
        return k, B.Bang(ms.ket_noi(tdp.NGUOI[may]), k.ai, KHO)
    mas = ['HS01', 'HS02', 'HS03']
    k, b = tdp._tiep_nhan(SimpleNamespace(mc=mc, ms=ms, mo=mo), mas)
    _, _, groups = dieu_phoi.doc_manifest(k, tdp.PH)
    ref = dieu_phoi.bang_ra_soat(k, tdp.PH)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 2, ngu.append))
    for ma in mas:
        m, n0 = len(dem.goi), len(ngu)
        assert dieu_phoi.lam_mot_ho_so(k, b, tdp.PH, ref, ma, groups[ma], tdp.ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=tdp._im,
                                       cho=2, ngu=ngu.append) == 'xong'
        r, cho = dem.tu(m), sum(ngu[n0:])
        if ma == 'HS01':          # lần đầu: _he_thong/khoa/ và _tam/ chưa có — vẫn tạo-đua (máy khác cùng tạo); trước 52 Drive, 8,5 s
            assert r.drive <= 44 and ngu[n0:] == [kho_mod.CHO_CHI_MUC, 2, kho_mod.CHO_CHI_MUC, 2], (r.drive, r.ten, ngu[n0:])
        else:
            assert r.drive <= 35 and r.sheets <= 4 and cho == pytest.approx(4.0), (r.drive, r.ten, ngu[n0:])
    tam = [f for f in mc.files.values() if '__' in f['name'] and f['mimeType'] == dd.MIME_THU_MUC]
    assert len(tam) == 3 and all(f['trashed'] for f in tam)          # _tam đã dời hết file vào ho_so/<Mã>/ rồi bỏ


def test_mo_kho_hoi_email_mot_lan_va_dung_chung_id_thu_muc(mc, dem, dong_ho, tmp_path, monkeypatch):
    """A5: trong một tiến trình, mo_kho hỏi about một lần (nhớ theo mốc file token — đăng nhập lại thì hỏi lại) và mọi Kho cùng gốc
    + Gmail dùng chung bộ nhớ ID thư mục. Trước: mỗi kết nối 1 about + dò lạnh (6 cấp: 5 files.list); sau: kết nối thứ hai 0."""
    token = tmp_path / 'token_nguoi'
    token.write_bytes(b'v1')
    monkeypatch.setitem(config.KHO_TOKEN_FILES, 'nguoi', token)
    monkeypatch.setenv(config.KHO_GOC_ID_ENV, mc.goc)
    monkeypatch.setenv(config.KHO_EMAIL_ENV, KHO)
    monkeypatch.setattr(kho_pkg, '_EMAIL_THEO_TOKEN', {})
    monkeypatch.setattr(kho_mod, '_SO_NHO_CHUNG', {})
    monkeypatch.setattr(xac_thuc, 'phien_http', lambda vai='nguoi': 'phien')
    monkeypatch.setattr(drive_rest, 'DriveRest', lambda phien: mc.ket_noi(AN))
    m = len(dem.goi)
    k1 = kho_pkg.mo_kho('nguoi', 'giao_dien')
    k1.thong_tin(f'{P1}/manifest.json')
    assert dem.tu(m).ten.count('about') == 1 and k1.ai.email == AN
    m = len(dem.goi)
    k2 = kho_pkg.mo_kho('nguoi', 'ban_do')
    assert k2._thu_muc is k1._thu_muc and k2.ai.viec == 'ban_do'
    k2.liet_ke(P1)
    assert dem.tu(m).ten == ['files_list'], dem.tu(m).ten        # chỉ liệt kê: không about, không dò lại dot/p1
    token.write_bytes(b'dang nhap lai, token khac')
    m = len(dem.goi)
    kho_pkg.mo_kho('nguoi')
    assert dem.tu(m).ten.count('about') == 1


# ------------------------------------------------------------------------------------------------ rào nhiều máy giữ nguyên
def test_rao_ba_ben_kho_doi_sau_anh_chup_thi_xung_dot(mc, tam, monkeypatch):
    """A1: R lấy theo ID ngay trước khi quyết từng file (không từ ảnh chụp đầu lượt) — máy khác ghi file sau lượt liệt kê thì vẫn
    thành bản xung đột, không đè."""
    k0, vt0 = kho_cua(mc, BINH, 'MAY_B'), _vt_50()
    dong_bo.day(k0, vt0, [f'{P1}/ket_qua'])
    k, vt = kho_cua(mc), vung_tam.tao(4, 'p1', han_che_quyen=False)
    dong_bo.keo(k, vt, [f'{P1}/ket_qua'])
    p = f'{P1}/ket_qua/hs0/r00.json'
    vt.cuc_bo(p).write_bytes(b'an sua')
    goc_anh = Kho.anh_chup

    def anh_roi_binh_ghi(self, *a, **kw):
        out = goc_anh(self, *a, **kw)
        kho_cua(mc, BINH, 'MAY_B').ghi_bytes(p, b'binh sua sau anh chup')
        return out
    monkeypatch.setattr(Kho, 'anh_chup', anh_roi_binh_ghi)
    da = dong_bo.day(k, vt, [f'{P1}/ket_qua'])
    assert da[p]['hanh_dong'] == 'xung_dot' and '.xung_dot_MAY_A_' in da[p]['dich']
    assert kho_cua(mc, KHO, 'MAYQT').doc_bytes(p) == b'binh sua sau anh chup'


def test_rao_thua_tao_dua_thi_khong_tao_thang_va_khong_tin_thu_muc_rong(mc, tam):
    """A1 + A3: thư mục gốc phạm vi bị máy khác tạo trước (chỉ mục chưa kịp có lúc liệt kê) → lượt đẩy thua tạo-đua, dùng thư mục
    của máy kia; thư mục con vẫn tạo-đua (không tạo thẳng) và file trong đó vẫn dò (máy kia có thể đã ghi) — kể cả file ĐẦU TIÊN đẩy
    vào thư mục vắng trong lượt liệt kê (r00: thư mục cha được tạo-đua trước khi quyết, thua thì dò file trong thư mục thắng — rà soát
    RV-3; trước đó r00 được quyết "chưa có" rồi tạo thêm một r00.json cùng tên, bản của Bình che mất bản của An): file trùng tên khác
    nội dung thành bản xung đột, không đè, chỉ một thư mục ket_qua / hs0 và một r00.json ngoài thùng rác."""
    binh = kho_cua(mc, BINH, 'MAY_B')
    binh.thong_tin(f'{P1}/manifest.json')
    mc.tre_chi_muc = True
    binh.ghi_bytes(f'{P1}/ket_qua/hs0/r00.json', b'cua binh 0')          # chưa vào chỉ mục tìm kiếm
    binh.ghi_bytes(f'{P1}/ket_qua/hs0/r05.json', b'cua binh')
    an = kho_cua(mc)
    an.ngu = lambda s: (an.ngu_ds.append(s), mc.lap_chi_muc())          # tới lần chờ chỉ mục đầu tiên thì mọi thứ đã vào chỉ mục
    vt = _vt_50()
    da = dong_bo.day(an, vt, [f'{P1}/ket_qua'], tao_thang=[f'{P1}/ket_qua'])
    kk = kho_cua(mc, KHO, 'MAYQT')
    for ten, cua_binh in (('r00', b'cua binh 0'), ('r05', b'cua binh')):
        assert da[f'{P1}/ket_qua/hs0/{ten}.json']['hanh_dong'] == 'xung_dot', ten
        assert kk.doc_bytes(f'{P1}/ket_qua/hs0/{ten}.json') == cua_binh
    assert {kq['hanh_dong'] for p, kq in da.items() if '/hs0/' not in p} == {'tao'}
    assert len(an.ngu_ds) == 6                                          # ket_qua + 5 hs: thua nên không tạo thẳng thư mục con
    assert sum(1 for f in mc.files.values() if f['name'] == 'ket_qua' and not f['trashed']) == 1
    assert sum(1 for f in mc.files.values() if f['name'] == 'hs0' and not f['trashed']) == 1
    assert sum(1 for f in mc.files.values() if f['name'] == 'r00.json' and not f['trashed']) == 1


def test_rao_sheet_tao_tay_tren_web_khong_bi_tao_trung(mc, tam):
    """A1: tên logic '.xlsx' vắng trong lượt liệt kê vẫn dò theo tên (Google Sheet tạo tay trên web không có thuộc tính gn, liệt kê
    ra tên không đuôi) — không tạo Sheet thứ hai cùng tên."""
    cha = kho_cua(mc).tao_thu_muc(f'{P1}/ket_qua').id
    assert mc._them('webs1', 'bang', dd.MIME_SHEET, [cha], AN, b'x')['properties'] == {}
    vt = vung_tam.tao(4, 'p1', han_che_quyen=False)
    f = vt.cuc_bo(f'{P1}/ket_qua/bang.xlsx')
    f.parent.mkdir(parents=True)
    f.write_bytes(b'bang moi')
    da = dong_bo.day(kho_cua(mc), vt, [f'{P1}/ket_qua'], sheet=('*/bang.xlsx',))
    assert da[f'{P1}/ket_qua/bang.xlsx']['hanh_dong'] == 'xung_dot'
    assert sum(1 for x in mc.files.values() if x['name'] == 'bang' and not x['trashed']) == 1


def test_rao_tai_len_sai_van_bi_bat(mc, tam, monkeypatch):
    """A2: kiem tin sha256 Drive trả lúc tải lên — nên Drive nhận sai thì phải bị bắt NGAY lúc tải lên (Kho.tai_len ném KhoLoi, lượt
    đẩy dừng, vùng tạm giữ lại); Sheet và bản _xem vẫn được kiem đọc lại (Sheet bị bỏ vào thùng rác sau khi đẩy → lỗi)."""
    k, vt = kho_cua(mc), _vt_50()
    goc_tai_len = k.dr.tai_len
    monkeypatch.setattr(k.dr, 'tai_len', lambda nguon, meta, **kw: goc_tai_len(b'hong tren duong', meta, **kw))
    with pytest.raises(KhoLoi, match='lệch sha256'):
        dong_bo.day(k, vt, [f'{P1}/ket_qua'])
    assert not any(kq.get('xong') for kq in (vt.trang_thai().get('da_day') or {}).values())
    with pytest.raises(KhoLoi, match='chưa kiểm xong'):
        vt.xoa()
    k2, vt2 = kho_cua(mc), vung_tam.tao(5, 'p1', han_che_quyen=False)        # kết nối khác: tải lên bình thường
    f = vt2.cuc_bo(f'{P1}/bao_cao/BaoCao.xlsx')
    f.parent.mkdir(parents=True)
    f.write_bytes(b'xlsx bao cao')
    da = dong_bo.day(k2, vt2, [f'{P1}/bao_cao'], xem=('*/bao_cao/BaoCao*.xlsx',))
    kq = da[f'{P1}/bao_cao/BaoCao.xlsx']
    assert kq.get('da_kiem') and kq['xem']['id']
    mc.files[kq['xem']['id']]['trashed'] = True
    with pytest.raises(KhoLoi, match='thùng rác'):
        dong_bo.kiem(k2, vt2)


def test_rao_keo_noi_dung_doi_sau_khi_liet_ke_thi_tai_ban_hien_tai(mc, tam, monkeypatch):
    """A1 keo + RV-2: tải theo ID + sha256 của lượt liệt kê — file bị sửa giữa lúc liệt kê và lúc tải (máy khác chọn lại tờ .dgn trên
    trang Bản đồ, không xét khóa) thì lệch sha256 → đọc lại theo đường dẫn một lần (một files.get theo ID đã biết, như trước
    29/10/2026) rồi tải bản hiện tại; bản gốc ghi đúng phiên bản + sha256 của bản đã tải (không nhận nội dung mới với phiên bản cũ).
    Trước sửa: cả lượt kéo hỏng với câu lệch sha256 như lỗi đường truyền. Vẫn lệch sau lần đọc lại (hỏng trên đường) → KhoLoi."""
    k0, vt0 = kho_cua(mc), _vt_50()
    dong_bo.day(k0, vt0, [f'{P1}/ket_qua'])
    k, vt = kho_cua(mc), vung_tam.tao(4, 'p1', han_che_quyen=False)
    p = f'{P1}/ket_qua/hs0/r00.json'
    goc_lk = Kho.liet_ke

    def liet_ke_roi_sua(self, *a, **kw):
        out = goc_lk(self, *a, **kw)
        kho_cua(mc, BINH, 'MAY_B').ghi_bytes(p, b'sua giua chung')
        return out
    monkeypatch.setattr(Kho, 'liet_ke', liet_ke_roi_sua)
    doc_lai, goc_get = [], k.dr.files_get
    k.dr.files_get = lambda fid, **kw: doc_lai.append(fid) or goc_get(fid, **kw)
    goc = dong_bo.keo(k, vt, [f'{P1}/ket_qua'])
    t = kho_cua(mc, KHO, 'MAYQT').thong_tin(p)
    assert vt.cuc_bo(p).read_bytes() == b'sua giua chung' and len(doc_lai) == 1
    assert goc[p]['id'] == t.id and goc[p]['phien_ban'] == t.phien_ban and goc[p]['sha256'] == t.sha256
    monkeypatch.setattr(Kho, 'liet_ke', goc_lk)
    k2, vt2 = kho_cua(mc), vung_tam.tao(4, 'p1', han_che_quyen=False)
    k2.dr.doc_noi_dung = lambda fid, xuat_mime=None: b'hong tren duong'
    with pytest.raises(KhoLoi, match='lệch sha256'):
        dong_bo.keo(k2, vt2, [f'{P1}/ket_qua'])


def _day_dut_giua_chung(monkeypatch, k, vt, pham_vi, sau, **kw):
    """Lượt đẩy mất mạng sau `sau` file tải lên (vùng tạm giữ, pha day): các file đã đẩy có xong + da_kiem."""
    goc_tai_len, da = k.dr.tai_len, []

    def mat_mang(nguon, meta, **kw2):
        if len(da) == sau:
            raise KhoMatKetNoi('mất mạng giả')
        da.append(1)
        return goc_tai_len(nguon, meta, **kw2)
    monkeypatch.setattr(k.dr, 'tai_len', mat_mang)
    with pytest.raises(KhoMatKetNoi):
        dong_bo.day(k, vt, pham_vi, **kw)
    assert sum(1 for kq in vt.trang_thai()['da_day'].values() if kq.get('xong') and kq.get('da_kiem')) == sau


def test_day_tiep_kiem_doc_lai_file_lan_truoc(mc, dem, dong_ho, tam, monkeypatch):
    """RV-1 (trần): da_kiem chỉ tin trong lượt đẩy vừa tải lên. Đẩy dở 30/50 → đẩy tiếp 20 (kết nối mới) → kiem đọc lại đúng 30 file
    của lần trước (một files.get mỗi file, như trước 29/10/2026), 20 file lượt này vẫn tin sha256 Drive trả lúc tải lên. Đợt A gốc:
    0 files.get — sai, RV-1; lượt đẩy không bị ngắt vẫn 0 (test_day_50_file_sua_va_kiem)."""
    vt = _vt_50()
    _day_dut_giua_chung(monkeypatch, kho_cua(mc), vt, [f'{P1}/ket_qua'], 30)
    k2 = kho_cua(mc)
    da = dong_bo.day(k2, vt, [f'{P1}/ket_qua'])
    assert sum(1 for kq in da.values() if kq.get('da_kiem')) == 20
    m = len(dem.goi)
    dong_bo.kiem(k2, vt)
    assert dem.tu(m).ten == ['files_get'] * 30 and vt.trang_thai()['pha'] == 'kiem_xong'


def test_rao_day_tiep_sau_khi_thu_muc_vao_thung_rac_thi_giu_vung_tam(mc, tam, monkeypatch, capsys):
    """RV-1 (rào): Bước 1 Tách theo thôn đẩy được 12/20 file vào dot/p1/phan_loai/ thì mất mạng (vùng tạm giữ). Trong lúc đó có người
    bỏ phan_loai vào thùng rác trên Drive. Hôm sau ⬆ Đẩy tiếp (chay_tren_kho.tiep_tuc): 8 file còn lại vào phan_loai mới, kiem đọc lại
    12 file lần trước → thấy thùng rác → báo lỗi, giữ vùng tạm để đẩy lại. Trước sửa: kiem bỏ qua 12 file có da_kiem → kiem_xong, xóa
    vùng tạm — kho còn 8/20 file, 12 file chỉ còn trong thùng rác, không báo gì. (Trước 16/11/2026 kịch bản này dùng Bước 3 đơn Word.)"""
    import chay_tren_kho
    from kho import ke_hoach
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, lambda s: None))   # không nhịp tim, không chờ
    kh = ke_hoach.lap(1, DB, 'p1')
    vt = vung_tam.tao(1, 'p1', han_che_quyen=False)
    vt.ghi_trang_thai(dia_ban=DB, vai='nguoi', script='1_process_land_data.py', tham_so=['--tach-theo-thon', '--dot', 'p1'],
                      pha='chay_xong', ma_thoat=0)
    for i in range(20):
        f = vt.cuc_bo(f'{P1}/phan_loai/theo_thon/thon_{i:02d} phân loại đất.xlsx')
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(f'thon {i}'.encode())
    _day_dut_giua_chung(monkeypatch, kho_cua(mc, viec=vt.job), vt, list(kh.day), 12, tao_thang=kh.doc_quyen)
    kho_cua(mc).vao_thung_rac(f'{P1}/phan_loai')
    assert chay_tren_kho.tiep_tuc(vt, kho=kho_cua(mc)) == 1
    out = capsys.readouterr().out
    assert 'đã vào thùng rác trên kho' in out and 'Vùng tạm giữ lại' in out
    assert vt.goc.exists() and vt.trang_thai()['pha'] == 'loi' and len(vt.trang_thai()['loi_kiem']) == 12


def test_rao_t3_202_voi_bo_nho_id_dung_chung(mc, dong_ho):
    """A5: hai kết nối cùng tiến trình dùng chung bộ nhớ ID — máy khác dời cây phiên thì kết nối kia, sau NHO_THU_MUC giây, vẫn
    kiểm lại cha / thùng rác và không ghi vào cây đã dời (T3-202 giữ nguyên); quen_thu_muc của một kết nối áp cho cả hai."""
    sn = kho_mod.SoNho(mc.goc)                                        # như so_nho_chung(gốc, Gmail) của mo_kho
    k1 = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY_A', email=AN), cho_chi_muc=0, so_nho=sn)
    k2 = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY_A', email=AN), cho_chi_muc=0, so_nho=sn)
    k1.ghi_bytes(f'{P1}/ho_so/HS01/a.json', b'cu')
    assert k2.biet_thu_muc(f'{P1}/ho_so')
    kho_cua(mc, BINH, 'MAY_C').di_chuyen(f'{P1}/ho_so', f'{P1}/_cu_x/ho_so')
    dong_ho.t += kho_mod.NHO_THU_MUC + 1
    k2.ghi_bytes(f'{P1}/ho_so/HS01/b.json', b'moi')
    kk = kho_cua(mc, KHO, 'MAYQT')
    assert kk.thong_tin(f'{P1}/ho_so/HS01/b.json') is not None and kk.thong_tin(f'{P1}/_cu_x/ho_so/HS01/b.json') is None
    k1.thong_tin(f'{P1}/ho_so/HS01/b.json')
    k1.quen_thu_muc(P1)
    assert not any(x.startswith(P1) for x in k2._nho_luc)


def test_tao_thu_muc_ten_duy_nhat_khong_cho_khong_liet_ke(mc, dem, dong_ho):
    """A3: thư mục tên ngẫu nhiên tạo thẳng (một lời gọi tạo, không chờ, không liệt kê kiểm trùng); thư mục cha chưa có vẫn tạo-đua."""
    k = kho_cua(mc)
    k.thong_tin(f'{P1}/manifest.json')
    m = len(dem.goi)
    t = k.tao_thu_muc(f'{P1}/_tam/HS01__ab12cd34', ten_duy_nhat=True)
    r = dem.tu(m)
    assert r.ten.count('tao_thu_muc') == 2 and k.ngu_ds == [kho_mod.CHO_CHI_MUC], (r.ten, k.ngu_ds)   # _tam tạo-đua, tên ngẫu nhiên không
    assert t.kieu == dd.THU_MUC and k.biet_thu_muc(f'{P1}/_tam/HS01__ab12cd34')


def test_luot_do_chi_tao_thang_con_cua_thu_muc_vua_thang_trong_pham_vi():
    """A3: tạo thẳng chỉ khi cha nằm trong vua_tao (lượt này tạo và thắng) VÀ trong phạm vi độc quyền; gốc phạm vi không."""
    luot = LuotDo([f'{P1}/bieu_mau'])
    assert not luot.tao_thang_duoc(f'{P1}/bieu_mau')                     # gốc phạm vi: cha dot/p1 ngoài phạm vi
    assert not luot.tao_thang_duoc(f'{P1}/bieu_mau/dat_o')               # bieu_mau chưa do lượt này tạo
    luot.vua_tao.add(f'{P1}/bieu_mau')
    assert luot.tao_thang_duoc(f'{P1}/bieu_mau/dat_o')
    luot.vua_tao.add(f'{P1}/ho_so')
    assert not luot.tao_thang_duoc(f'{P1}/ho_so/HS01')                   # ngoài phạm vi


def test_ke_hoach_buoc4_khong_tao_thang_ho_so():
    """A3: Bước 4 không có phạm vi độc quyền (máy --tham-gia chỉ giữ khóa từng hồ sơ cũng tạo ho_so/<Mã>/) — ho_so/<Mã> luôn tạo-đua;
    các bước khác: đúng phạm vi đẩy dưới khóa của bước."""
    from kho import ke_hoach
    assert ke_hoach.lap(4, DB, 'p1', ['--dot', 'p1']).doc_quyen == ()
    assert ke_hoach.lap(1, DB, 'p1').doc_quyen == (f'{P1}/phan_loai',)
    assert ke_hoach.lap(ke_hoach.BAN_DO, DB, None, ['--bo', 'sqh']).doc_quyen == (f'{DB}/ban_do/sqh',)
    assert ke_hoach.lap(5, DB, 'p1').doc_quyen == (f'{P1}/bao_cao', f'{P1}/log')


# ------------------------------------------------------------------------------------------------ HTTP: gzip, fields, câu 429
def test_phien_xin_gzip_va_tai_ve_khong_nen(tmp_path):
    """A4: phiên HTTP xin gzip đúng điều kiện của Google (Accept-Encoding: gzip + "gzip" trong User-Agent); tải nội dung file xin bản
    không nén (Range tính đúng byte khi tải tiếp)."""
    from google.oauth2.credentials import Credentials
    from test_kho_nen import Resp, _thong_tin, drive
    s = xac_thuc.phien_tu_creds(Credentials(token='gia'))
    assert s.headers['Accept-Encoding'] == 'gzip' and 'gzip' in s.headers['User-Agent']
    # tai_ve hỏi version + md5 trước (rà soát 11/11/2026) rồi mới tải nội dung — lời gọi cuối là lời tải nội dung
    dr, _ = drive(lambda m, u, kw: Resp(200, {'version': '1', 'md5Checksum': ''}) if _thong_tin(kw) else Resp(200, content=b'abc'))
    dr.tai_ve('F1', tmp_path / 'x.bin')
    assert dr.phien.goi[-1][2]['headers']['Accept-Encoding'] == 'identity' and (tmp_path / 'x.bin').read_bytes() == b'abc'


def test_do_noi_bo_chi_lay_vai_truong(mc):
    """A4: dò thư mục / kiểm lại thư mục đã nhớ chỉ xin vài trường (liệt kê để dựng TepKho vẫn đủ trường); Drive giả trả đúng các
    trường xin (đọc trường không xin thì lộ)."""
    k = kho_cua(mc)
    xin = []
    goc_ls, goc_get = k.dr.files_list, k.dr.files_get
    k.dr.files_list = lambda q, **kw: xin.append(('list', kw.get('fields'))) or goc_ls(q, **kw)
    k.dr.files_get = lambda fid, **kw: xin.append(('get', kw.get('fields'))) or goc_get(fid, **kw)
    k.liet_ke(P1)
    assert len(xin) == 4 and all(f == kho_mod.TRUONG_DO for _, f in xin[:-1]) and xin[-1] == ('list', None), xin
    k._nho_luc.clear()
    xin.clear()
    k.liet_ke(P1)
    assert ('get', kho_mod.TRUONG_KIEM) in xin
    assert set(mc.ket_noi(AN).files_get(k._thu_muc[P1], fields=kho_mod.TRUONG_KIEM)) == {'id', 'parents', 'trashed'}


def test_cau_429_drive_khong_ghi_han_muc_sheets():
    """A4: hết lần thử vì 429 — Drive không còn ghi nhầm hạn mức 60/người của Sheets."""
    from test_kho_nen import Resp, drive
    dr, _ = drive(lambda m, u, kw: Resp(429, {'error': {}}))
    with pytest.raises(KhoMatKetNoi) as e:
        dr.files_get('x')
    assert str(e.value).startswith('Google Drive quá hạn mức (429') and '60/người' not in str(e.value)
