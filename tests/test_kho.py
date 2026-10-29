"""Lớp Kho, chuyển sở hữu, chia sẻ, dung lượng, mục [0] Kho của Bước 0 và kịch bản kiểm thử sống (kho_thu_song.py) — chạy trên
Drive giả (kho/kho_gia.py), không mạng."""

import json
from datetime import timedelta

import pytest

import config
from conftest import load_script
from kho import chia_se, dinh_danh as dd, dung_luong, kiem_tra, so_huu
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoHetDungLuong, KhoKhongCo, KhoKhongCoQuyen, KhoLoi, KhoXungDot

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 'bac_ninh/viet_yen'


@pytest.fixture
def mc():
    """Drive giả: tài khoản kho có gốc GTDD và địa bàn bac_ninh/viet_yen; An được chia sẻ địa bàn (sửa)."""
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    kho_cua(m, KHO).tao_thu_muc(DB)
    chia_se.cap_quyen(kho_cua(m, KHO), DB, AN)
    return m


def kho_cua(mc, email, may='MAY01'):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email), cho_chi_muc=0)


# ---------- lớp Kho ----------

def test_ghi_doc_liet_ke_qua_diem_vao_dia_ban(mc, tmp_path):
    an = kho_cua(mc, AN)
    t = an.ghi_bytes(f'{DB}/dot/p1/manifest.json', b'{"a": 1}')
    assert (t.chu, t.cua_kho, t.kich_thuoc, t.thuoc_tinh['gd'], t.thuoc_tinh['gm']) == (AN, False, 8, 'p1', 'MAY01')
    assert an.doc_bytes(f'{DB}/dot/p1/manifest.json') == b'{"a": 1}'
    assert [x.duong_dan for x in an.liet_ke(DB, de_quy=True)] == [f'{DB}/dot', f'{DB}/dot/p1', f'{DB}/dot/p1/manifest.json']
    an.tai_ve(f'{DB}/dot/p1/manifest.json', tmp_path / 'm.json')
    assert (tmp_path / 'm.json').read_bytes() == b'{"a": 1}'
    # An không thấy gốc lẫn thư mục tỉnh, vẫn tới được địa bàn nhờ thuộc tính gv; tài khoản kho đi từ gốc cũng thấy cùng file
    with pytest.raises(KhoLoi):
        an.dr.files_get(mc.goc)
    assert kho_cua(mc, KHO).thong_tin(f'{DB}/dot/p1/manifest.json').id == t.id
    assert [x.duong_dan for x in an.liet_ke_dia_ban()] == [DB] and an.liet_ke_dia_ban()[0].sua_duoc
    import unicodedata
    co_dau = an.ghi_bytes(f'{DB}/dot/Bích Động/x.json', b'1')
    assert an.thong_tin(unicodedata.normalize('NFD', f'{DB}\\dot\\Bích Động\\x.json')).id == co_dau.id


def test_ghi_lai_giu_id_va_chong_ghi_de(mc):
    an = kho_cua(mc, AN)
    p = f'{DB}/dot/p1/tong_ket.json'
    t1 = an.ghi_bytes(p, b'1')
    t2 = an.ghi_bytes(p, b'22')
    assert t2.id == t1.id and t2.phien_ban > t1.phien_ban and t2.kich_thuoc == 2
    with pytest.raises(KhoXungDot, match='đã đổi'):
        an.ghi_bytes(p, b'3', neu_phien_ban=t1.phien_ban)
    assert an.ghi_bytes(p, b'3', neu_phien_ban=t2.phien_ban).kich_thuoc == 1
    with pytest.raises(KhoXungDot, match='không ghi đè'):
        an.ghi_bytes(p, b'4', neu_phien_ban='moi')


def test_sheet_ten_khong_duoi_xuat_xlsx_va_khong_ghi_de_bang_nhi_phan(mc, tmp_path):
    an = kho_cua(mc, AN)
    p = f'{DB}/dot/p1/ra_soat.xlsx'
    t = an.tai_len(b'PK xlsx gia', p, kieu=dd.SHEET)
    assert (t.ten_drive, t.kieu, t.sha256) == ('ra_soat', dd.SHEET, None)
    assert [x.duong_dan for x in an.liet_ke(f'{DB}/dot/p1')] == [p]
    an.tai_ve(p, tmp_path / 'rs.xlsx')
    assert (tmp_path / 'rs.xlsx').read_bytes() == b'PK xlsx gia'
    with pytest.raises(KhoXungDot, match='là sheet'):
        an.ghi_bytes(p, b'x')
    with pytest.raises(KhoXungDot):
        an.tao_sheet(p)
    assert an.tao_sheet(f'{DB}/TRANG_THAI').kieu == dd.SHEET


def test_sheet_bao_drive_dung_loai_file_goc(mc, tmp_path, monkeypatch):
    an = kho_cua(mc, AN)
    goi = []
    goc = an.dr.tai_len
    monkeypatch.setattr(an.dr, 'tai_len', lambda nguon, meta, **kw: goi.append(kw['mime']) or goc(nguon, meta, **kw))
    for duoi in ('xls', 'ods', 'xlsx'):
        (tmp_path / f'tdp.{duoi}').write_bytes(b'x')
        an.tai_len(tmp_path / f'tdp.{duoi}', f'{DB}/dau_vao/excel/tdp_{duoi}.xlsx', kieu=dd.SHEET)
    an.tai_len(b'PK', f'{DB}/dau_vao/excel/byte.xlsx', kieu=dd.SHEET)
    assert goi == ['application/vnd.ms-excel', 'application/vnd.oasis.opendocument.spreadsheet', dd.MIME_XLSX, dd.MIME_XLSX]


def test_trung_ten_ban_tao_som_nhat_thang(mc):
    an = kho_cua(mc, AN)
    an.ghi_bytes(f'{DB}/a/x.json', b'1')
    cha = an.thong_tin(f'{DB}/a').id
    thua = an.dr.tai_len(b'2', {'name': 'x.json', 'parents': [cha], 'properties': dd.thuoc_tinh(f'{DB}/a/x.json', dd.NHI_PHAN)})
    moi = kho_cua(mc, AN)
    assert moi.doc_bytes(f'{DB}/a/x.json') == b'1' and moi.trung == [(f'{DB}/a/x.json', [thua['id']])]


def test_hai_may_tao_cung_thu_muc_thi_dung_chung_mot(mc):
    mc.chia_se(kho_cua(mc, KHO).thong_tin(DB).id, BINH, 'writer')
    an, binh = kho_cua(mc, AN, 'MAY01'), kho_cua(mc, BINH, 'MAY02')
    tao_that = an.dr.tao_thu_muc

    def tao_xen(*a, **kw):          # Bình tạo trọn thư mục ngay trước khi lệnh tạo của An tới Drive
        if not getattr(tao_xen, 'da', False):
            tao_xen.da = True
            binh.tao_thu_muc(f'{DB}/dot')
        return tao_that(*a, **kw)
    an.dr.tao_thu_muc = tao_xen
    ta = an.tao_thu_muc(f'{DB}/dot')
    assert ta.id == binh.thong_tin(f'{DB}/dot').id and ta.chu == BINH
    cung_ten = [f for f in mc.files.values() if f['name'] == 'dot']
    assert len(cung_ten) == 2 and [f['trashed'] for f in cung_ten if f['owner'] == AN] == [True]


def test_di_chuyen_ca_thu_muc_file_con_van_tim_thay(mc):
    an = kho_cua(mc, AN)
    an.ghi_bytes(f'{DB}/dot/p1/ho_so/U1/U1.json', b'{}')
    t = an.di_chuyen(f'{DB}/dot/p1/ho_so', f'{DB}/dot/p1/_cu_20261026/ho_so')
    assert an.thong_tin(f'{DB}/dot/p1/ho_so') is None
    assert an.doc_bytes(f'{DB}/dot/p1/_cu_20261026/ho_so/U1/U1.json') == b'{}'
    an.ghi_bytes(f'{DB}/a.json', b'a')
    doi = an.di_chuyen(f'{DB}/a.json', f'{DB}/b.json')
    assert doi.ten_drive == 'b.json' and an.thong_tin(f'{DB}/b.json').id == doi.id and an.thong_tin(f'{DB}/a.json') is None
    with pytest.raises(KhoXungDot):
        an.di_chuyen(f'{DB}/b.json', f'{DB}/dot/p1/_cu_20261026/ho_so')
    with pytest.raises(KhoKhongCo):
        an.di_chuyen(f'{DB}/khong_co.json', f'{DB}/c.json')
    assert t.id


def test_sao_chep_thuoc_nguoi_sao_va_khong_sao_thu_muc(mc):
    kho_cua(mc, KHO).ghi_bytes(f'{DB}/mau.xlsx', b'mau')
    an = kho_cua(mc, AN)
    ban = an.sao_chep(f'{DB}/mau.xlsx', f'{DB}/dot/p1/mau.xlsx')
    assert ban.chu == AN and an.doc_bytes(f'{DB}/dot/p1/mau.xlsx') == b'mau'
    with pytest.raises(KhoLoi, match='thư mục'):
        an.sao_chep(f'{DB}/dot', f'{DB}/dot2')


def test_thung_rac_chi_chu_so_huu_va_khoi_phuc(mc):
    kho, an = kho_cua(mc, KHO), kho_cua(mc, AN)
    kho.ghi_bytes(f'{DB}/a.json', b'x')
    with pytest.raises(KhoKhongCoQuyen):
        an.vao_thung_rac(f'{DB}/a.json')
    t = kho.vao_thung_rac(f'{DB}/a.json')
    assert kho.thong_tin(f'{DB}/a.json') is None and an.thong_tin(f'{DB}/a.json') is None
    assert kho.khoi_phuc(t.id, f'{DB}/a.json').id == t.id and an.doc_bytes(f'{DB}/a.json') == b'x'


def test_quyen_xem_khong_ghi_nguoi_ngoai_khong_thay_va_het_dung_luong(mc):
    kho_cua(mc, KHO).ghi_bytes(f'{DB}/a.json', b'x')
    chia_se.cap_quyen(kho_cua(mc, KHO), DB, 'xem@gmail.com', 'reader')
    xem = kho_cua(mc, 'xem@gmail.com')
    assert xem.doc_bytes(f'{DB}/a.json') == b'x' and not xem.liet_ke_dia_ban()[0].sua_duoc
    with pytest.raises(KhoKhongCoQuyen):
        xem.ghi_bytes(f'{DB}/b.json', b'y')
    ngoai = kho_cua(mc, 'ngoai@gmail.com')
    assert ngoai.thong_tin(f'{DB}/a.json') is None and ngoai.liet_ke(DB) == [] and ngoai.liet_ke_dia_ban() == []
    mc.han_muc[AN] = 10
    with pytest.raises(KhoHetDungLuong):
        kho_cua(mc, AN).ghi_bytes(f'{DB}/to.bin', b'x' * 11)


def test_file_tai_tren_web_khong_co_thuoc_tinh_nhan_theo_ten(mc):
    an = kho_cua(mc, AN)
    cha = an.tao_thu_muc(f'{DB}/dau_vao').id
    an.dr.tai_len(b'pdf', {'name': 'U 1-GCN.pdf', 'parents': [cha]})
    an.dr.tai_len(b'xlsx', {'name': 'ra_soat', 'parents': [cha], 'mimeType': dd.MIME_SHEET})
    assert an.doc_bytes(f'{DB}/dau_vao/U 1-GCN.pdf') == b'pdf'
    assert an.thong_tin(f'{DB}/dau_vao/ra_soat.xlsx').kieu == dd.SHEET


# ---------- chuyển sở hữu ----------

def test_chuyen_so_huu_hai_buoc(mc):
    an = kho_cua(mc, AN)
    p = f'{DB}/dot/p1/ho_so/U1/U1.json'
    an.ghi_bytes(p, b'12345')
    assert mc.da_dung(AN) == 5 and mc.da_dung(KHO) == 0
    dr_kho = mc.ket_noi(KHO)
    assert so_huu.nhan_so_huu(dr_kho, KHO).xong == []                       # chưa ai đề nghị thì kho không tự lấy được
    cua_an = [f['id'] for f in an.dr.files_list("'me' in owners and trashed = false")]
    assert len(cua_an) == 5                                                 # dot, p1, ho_so, U1, U1.json
    assert so_huu.de_nghi_chuyen(an.dr, cua_an, KHO).xong == cua_an
    assert so_huu.de_nghi_chuyen(an.dr, cua_an, KHO).bo_qua == cua_an       # lặp lại an toàn
    cho = so_huu.cho_chuyen(dr_kho, KHO)
    assert {f['id'] for f in cho} == set(cua_an) and all(f['quyen_id'] and f['chu'] == AN for f in cho)
    kq = so_huu.nhan_so_huu(dr_kho, KHO)
    assert set(kq.xong) == set(cua_an) and not kq.chua_de_nghi and not kq.loi
    t = an.thong_tin(p)
    assert t.cua_kho and t.chu == KHO and mc.da_dung(AN) == 0 and mc.da_dung(KHO) == 5
    assert an.ghi_bytes(p, b'678').chu == KHO                               # An vẫn sửa được nội dung, chủ vẫn là kho
    with pytest.raises(KhoKhongCoQuyen):
        an.vao_thung_rac(p)                                                 # chỉ chủ bỏ được
    assert so_huu.de_nghi_chuyen(an.dr, [t.id], KHO).bo_qua == [t.id]
    assert so_huu.cho_chuyen(dr_kho, KHO) == []


def test_de_nghi_cua_toi_khong_hoi_lai_tung_file_da_de_nghi(mc):
    """Gom phần sót cuối mỗi lần chạy: quyền lấy kèm lượt liệt kê, file đã đề nghị bỏ qua không gọi Drive thêm (trước 29/10/2026 hỏi
    lại từng file — 125 file ≈ 7 phút); file chưa đề nghị vẫn được đề nghị."""
    an = kho_cua(mc, AN)
    an.ghi_bytes(f'{DB}/dot/p1/a.json', b'1')
    cu = [f['id'] for f in so_huu.cua_toi_trong_kho(an.dr, fields='id')]
    so_huu.de_nghi_chuyen(an.dr, cu, KHO)
    moi = an.ghi_bytes(f'{DB}/dot/p1/b.json', b'2').id                          # tạo sau, chưa đề nghị (lần chạy bị ngắt)
    goi = []
    for ten in ('files_get', 'quyen_liet_ke'):
        goc = getattr(an.dr, ten)
        setattr(an.dr, ten, lambda *a, _g=goc, _t=ten, **kw: (goi.append(_t), _g(*a, **kw))[1])
    kq = so_huu.de_nghi_cua_toi(an)
    assert kq.xong == [moi] and sorted(kq.bo_qua) == sorted(cu) and goi == []
    assert any(q['pendingOwner'] for q in an.dr.quyen_liet_ke(moi))


def test_nguoi_khac_khong_nhan_thay_kho(mc):
    mc.chia_se(kho_cua(mc, KHO).thong_tin(DB).id, BINH, 'writer')
    an = kho_cua(mc, AN)
    t = an.ghi_bytes(f'{DB}/a.json', b'x')
    so_huu.de_nghi_chuyen(an.dr, [t.id], KHO)
    q = next(q for q in an.dr.quyen_liet_ke(t.id) if q['pendingOwner'])
    with pytest.raises(KhoKhongCoQuyen):
        mc.ket_noi(BINH).quyen_sua(t.id, q['id'], {'role': 'owner'}, chuyen_so_huu=True)


# ---------- chia sẻ ----------

def test_cap_thu_quyen_theo_dia_ban(mc):
    kho = kho_cua(mc, KHO)
    ds = chia_se.cap_quyen(kho, DB, BINH, 'commenter')
    assert {'email': BINH, 'vai': 'commenter', 'loai': 'user', 'cho_nhan': False} in ds
    assert chia_se.cap_quyen(kho, DB, BINH, 'writer') and kho_cua(mc, BINH).liet_ke_dia_ban()[0].sua_duoc
    assert mc.files[kho.thong_tin(DB).id]['writersCanShare'] is False
    assert chia_se.thu_quyen(kho, DB, BINH) and kho_cua(mc, BINH).liet_ke_dia_ban() == []
    assert chia_se.thu_quyen(kho, DB, BINH) is False
    with pytest.raises(KhoLoi, match='gốc'):
        chia_se.cap_quyen(kho, '', BINH)
    with pytest.raises(ValueError):
        chia_se.cap_quyen(kho, DB, BINH, 'owner')
    with pytest.raises(ValueError):
        chia_se.cap_quyen(kho, DB, 'khong-phai-email')
    with pytest.raises(KhoLoi, match='chủ sở hữu'):
        chia_se.thu_quyen(kho, DB, KHO)


def test_thu_muc_tao_tay_tren_web_duoc_gan_diem_vao(mc):
    kho = kho_cua(mc, KHO)
    tinh = kho.tao_thu_muc('bac_giang').id
    tay = mc.ket_noi(KHO).tao_thu_muc('yen_dung', tinh)               # tạo tay trên web: không có thuộc tính
    chia_se.cap_quyen(kho, 'bac_giang/yen_dung', BINH)
    assert kho_cua(mc, BINH).liet_ke_dia_ban() == []                     # Bình không tìm thấy (không thấy thư mục tỉnh)
    t = kho.dam_bao_diem_vao('bac_giang/yen_dung')
    assert t.id == tay['id'] and t.thuoc_tinh['gv'] == 'bac_giang/yen_dung' and t.thuoc_tinh['gl'] == 'dia_ban'
    assert [x.duong_dan for x in kho_cua(mc, BINH).liet_ke_dia_ban()] == ['bac_giang/yen_dung']
    assert kho.dam_bao_diem_vao('_he_thong').thuoc_tinh['gv'] == '_he_thong'
    with pytest.raises(KhoLoi, match='không phải thư mục địa bàn'):
        kho.dam_bao_diem_vao('bac_giang/yen_dung/dot')


@pytest.mark.ngoai_goi
def test_cli_chia_se(mc, capsys):
    import kho_chia_se
    assert kho_chia_se.main(['--tao', 'bac_giang/yen_dung'], kho=kho_cua(mc, KHO)) == 0
    assert kho_chia_se.main(['--cap', DB, BINH], kho=kho_cua(mc, KHO)) == 0
    assert kho_chia_se.main(['--liet-ke', DB], kho=kho_cua(mc, KHO)) == 0
    out = capsys.readouterr().out
    assert f'{BINH}: sửa' in out and f'{KHO}: chủ sở hữu' in out
    assert kho_chia_se.main(['--cap', '', BINH], kho=kho_cua(mc, KHO)) == 1


@pytest.mark.ngoai_goi
def test_cli_nhan_so_huu_ghi_dung_luong(mc, capsys):
    import kho_nhan_so_huu
    an = kho_cua(mc, AN)
    t = an.ghi_bytes(f'{DB}/a.json', b'abc')
    so_huu.de_nghi_chuyen(an.dr, [t.id], KHO)
    an.ghi_bytes(f'{DB}/b.json', b'chua')                                  # chưa đề nghị
    mc.han_muc[KHO] = 100 * 1024 ** 3
    assert kho_nhan_so_huu.main([], kho=kho_cua(mc, KHO)) == 0
    out = capsys.readouterr().out
    assert 'Đã nhận sở hữu 1 file' in out and '1 file app tạo chưa thuộc kho mà chủ chưa đề nghị' in out
    dl = dung_luong.doc_ban_ghi_kho(kho_cua(mc, KHO))
    moc = kho_cua(mc, KHO).thong_tin(kho_nhan_so_huu.TRANG_THAI).kich_thuoc            # mốc siết khóa tiêu đề cũng là file của kho
    assert dl.email == KHO and dl.gioi_han == 100 * 1024 ** 3 and dl.da_dung == 3 + moc and dl.luc


# ---------- dung lượng ----------

def test_danh_gia_dung_luong():
    G = 1024 ** 3
    kho = dung_luong.DungLuong(KHO, 100 * G, 79 * G, 79 * G, 0)
    assert dung_luong.danh_gia_kho(kho)[0] == '✓'
    assert dung_luong.danh_gia_kho(kho, them=2 * G)[0] == '⚠'
    assert dung_luong.danh_gia_kho(kho, them=17 * G)[0] == '✗'
    assert dung_luong.danh_gia_kho(dung_luong.DungLuong(KHO, None, 5, 5, 0))[0] == '✓'
    assert dung_luong.danh_gia_ca_nhan(dung_luong.DungLuong(AN, 15 * G, 14 * G, 1, 0))[0] == '⚠'
    assert dung_luong.danh_gia_ca_nhan(dung_luong.DungLuong(AN, 15 * G, 1 * G, 1, 0))[0] == '✓'
    cu = dung_luong.DungLuong(KHO, None, 0, 0, 0, luc='2026-10-26T00:00:00Z')
    from datetime import datetime, timezone
    assert dung_luong.ban_ghi_cu(cu, datetime(2026, 10, 26, 2, tzinfo=timezone.utc))
    assert not dung_luong.ban_ghi_cu(cu, datetime(2026, 10, 26, 0, 30, tzinfo=timezone.utc))


# ---------- mục [0] Kho của Bước 0 ----------

@pytest.fixture
def b0(dia_ban_tam, mc, monkeypatch):
    """0_kiem_tra trên địa bàn tạm t/p, Drive giả có địa bàn bac_ninh/viet_yen; máy 'đã đăng nhập' An."""
    from ocr import llm_ocr
    monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
    monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
    monkeypatch.setenv(config.KHO_EMAIL_ENV, KHO)
    monkeypatch.setenv(config.KHO_GOC_ID_ENV, mc.goc)
    from kho import xac_thuc
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)
    mc.nguoi = AN
    monkeypatch.setattr(kiem_tra, '_mo_drive', lambda vai='nguoi': mc.ket_noi(mc.nguoi))
    return load_script('0_kiem_tra.py')


def _chay(b0, capsys, *argv):
    try:
        b0.main([*argv, '--dia-ban', 't/p', '--luong', 'excel'])
    except SystemExit:
        pass
    return capsys.readouterr().out


def test_buoc0_che_do_local_chua_dang_nhap_khong_co_muc_kho(dia_ban_tam, monkeypatch, capsys):
    from ocr import llm_ocr
    monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
    out = _chay(load_script('0_kiem_tra.py'), capsys)
    assert '[0]' not in out and '[1] Công cụ' in out


def test_buoc0_che_do_drive_chua_dang_nhap_la_loi_chan(dia_ban_tam, monkeypatch, capsys):
    from ocr import llm_ocr
    monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    kt = load_script('0_kiem_tra.py')
    with pytest.raises(SystemExit, match='chay_tren_kho.py'):                     # chạy thẳng ở chế độ drive bị chặn
        kt.main(['--dia-ban', 't/p', '--luong', 'excel', '--moi', 'x'])
    monkeypatch.setenv(config.DATA_ROOT_ENV, str(dia_ban_tam.DATA_ROOT))           # như khi bộ chạy kho gọi
    with pytest.raises(SystemExit) as e:
        kt.main(['--dia-ban', 't/p', '--luong', 'excel', '--moi', 'x'])
    out = capsys.readouterr().out
    assert e.value.code == 1 and '[0] Kho dữ liệu chung Google Drive (chế độ drive)' in out
    assert '✗ Máy này chưa đăng nhập Gmail của bạn' in out


def test_buoc0_dang_nhap_dung_nguoi_du_quyen(b0, mc, monkeypatch, capsys):
    kho = kho_cua(mc, KHO)
    dung_luong.ghi_ban_ghi_kho(kho, dung_luong.doc(kho.dr))
    mc.chia_se(kho.thong_tin('_he_thong').id, AN, 'reader')
    out = _chay(b0, capsys)
    assert '[0] Kho dữ liệu chung Google Drive (chế độ local)' in out
    assert f'✓ Đang đăng nhập: {AN}' in out and f'✓ Được chia sẻ 1 địa bàn: {DB}' in out
    assert '✗ Chưa được chia sẻ địa bàn đang chọn t/p' in out              # địa bàn tạm của test không có trên Drive giả
    assert '✓ Dung lượng kho:' in out and '✓ Không thư mục địa bàn nào chia sẻ công khai' in out
    assert '✓ Không có file nào của bạn chờ chuyển sở hữu về kho' in out


def test_buoc0_bat_loi_tai_khoan_kho_cong_khai_va_file_cho_lau(b0, mc, monkeypatch, capsys):
    an = kho_cua(mc, AN)
    an.ghi_bytes(f'{DB}/b.json', b'y')
    mc.files[an.ghi_bytes(f'{DB}/a.json', b'x').id]['createdTime'] = '2026-01-01T00:00:00.000Z'   # tạo từ lâu, kho chưa nhận
    mc.files[kho_cua(mc, KHO).thong_tin(DB).id]['quyen'].append(
        {'id': 'qx', 'type': 'anyone', 'emailAddress': None, 'role': 'reader', 'pendingOwner': False})
    out = _chay(b0, capsys)
    assert '⚠ 2 file của bạn chờ kho nhận sở hữu, 1 file quá 24 giờ' in out
    assert f'✗ Đang chia sẻ "bất kỳ ai có đường liên kết": {DB}' in out
    assert '⚠ Chưa có số liệu dung lượng kho' in out
    mc.nguoi = KHO
    out = _chay(b0, capsys)
    assert f'✗ Đang đăng nhập tài khoản kho {KHO} ở vai người làm' in out


def test_lech_gio_va_vung_tam_co_dau(b0, mc, monkeypatch, capsys):
    mc.tien_gio(120)
    monkeypatch.setenv(config.KHO_TAM_ENV, r'C:\Tạm GTDD')
    out = _chay(b0, capsys)
    assert '⚠ Đồng hồ máy lệch giờ Drive' in out and '✗ Vùng tạm C:\\Tạm GTDD có ký tự có dấu' in out
    assert timedelta(seconds=120) > kiem_tra.LECH_GIO_TOI_DA


# ---------- kịch bản kiểm thử sống chạy trên Drive giả ----------

@pytest.fixture
def song(mc, monkeypatch, tmp_path):
    import kho_thu_song
    monkeypatch.setattr(config, 'HE_THONG_DIR', tmp_path)
    monkeypatch.setattr(kho_thu_song, 'CHO_TOI_DA', 0)

    def chay(kn_email=AN):
        ma = kho_thu_song.main(['--co-lon-mb', '0.01'], kk=kho_cua(mc, KHO), kn=kho_cua(mc, kn_email))
        kq = json.loads(sorted((tmp_path / 'kho_thu_song').glob('KET_QUA_*.json'))[-1].read_text(encoding='utf-8'))
        return ma, kq, {m['ma']: m for m in kq['muc']}
    return chay


@pytest.mark.ngoai_goi
def test_kiem_thu_song_tren_drive_gia_moi_muc_dat(song, mc):
    ma, kq, muc = song()
    assert ma == 0 and [m['ma'] for m in kq['muc'] if m['ket_qua'] == 'khong_dat'] == []
    assert [m['ma'] for m in kq['muc']] == ['K01', 'K02', 'K03', 'K04', 'K05', 'K06', 'K07', 'K08', 'K09', 'K10', 'K11', 'K12',
                                            'K13', 'F-14', 'F-13', 'K14', 'Dọn']
    assert muc['F-14']['ket_qua'] == 'ghi_nhan' and muc['F-14']['chi_tiet'].count('kho nhận xong') == 3
    assert 'thành viên không còn bỏ được vào thùng rác' in muc['F-14']['chi_tiet']
    assert muc['F-13']['chi_tiet'].count('thành viên DI CHUYỂN ĐƯỢC') == 2
    assert muc['K08']['ket_qua'] == 'dat' and muc['Dọn']['ket_qua'] == 'dat'
    thu = kho_cua(mc, KHO).thong_tin('_thu_nghiem')
    assert thu is not None and not [f for f in mc.files.values()
                                    if f['properties'].get('gj') == kq['lan_chay'] and not f['trashed'] and f['id'] != thu.id]


@pytest.mark.ngoai_goi
def test_kiem_thu_song_ghi_nhan_khi_drive_khong_cho_di_chuyen(song, mc):
    mc.editor_di_chuyen = False
    ma, _, muc = song()
    assert ma == 0 and muc['F-13']['chi_tiet'].count('thành viên KHÔNG di chuyển được') == 2


@pytest.mark.ngoai_goi
def test_kiem_thu_song_dung_ngay_khi_token_nguoi_la_tai_khoan_kho(song):
    ma, kq, muc = song(kn_email=KHO)
    assert ma == 1 and list(muc) == ['K01'] and 'Gmail thành viên' in muc['K01']['chi_tiet']


# ---------- cấu hình kho, thư mục tạo tay trên web, cấp quyền trọn gói ----------

def test_cau_hinh_kho_mac_dinh_va_bien_moi_truong_de(monkeypatch):
    monkeypatch.setattr(config, 'KHO_EMAIL_MAC_DINH', KHO)
    monkeypatch.setattr(config, 'KHO_GOC_ID_MAC_DINH', 'GOC1')
    assert (config.kho_email(), config.kho_goc_id()) == (KHO, 'GOC1')
    monkeypatch.setenv(config.KHO_GOC_ID_ENV, ' GOC2 ')
    assert config.kho_goc_id() == 'GOC2'


def test_nhan_thu_muc_tinh_xa_tao_tay_ten_co_dau():
    """Quản trị đã tạo tay "Bắc Ninh/Cẩm Lý" trên web: --tao nhận đúng hai thư mục đó (giữ tên hiển thị), không tạo bac_ninh trùng."""
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    dr = m.ket_noi(KHO)
    bn = dr.tao_thu_muc('Bắc Ninh', m.goc)
    cl = dr.tao_thu_muc('Cẩm Lý', bn['id'])
    m.chia_se(cl['id'], BINH, 'writer')
    assert kho_cua(m, KHO).thong_tin('bac_ninh/cam_ly').id == cl['id']
    assert kho_cua(m, BINH).liet_ke_dia_ban() == []                      # chưa gắn thuộc tính thì người được chia sẻ chưa thấy
    t = kho_cua(m, KHO).dam_bao_diem_vao('bac_ninh/cam_ly')
    assert (t.id, t.ten_drive, t.thuoc_tinh['gv'], t.thuoc_tinh['gl']) == (cl['id'], 'Cẩm Lý', 'bac_ninh/cam_ly', 'dia_ban')
    assert m.files[bn['id']]['name'] == 'Bắc Ninh' and m.files[bn['id']]['properties']['gp'] == dd.ma_gp('bac_ninh')
    assert [x.duong_dan for x in kho_cua(m, BINH).liet_ke_dia_ban()] == ['bac_ninh/cam_ly']
    vy = kho_cua(m, KHO).dam_bao_diem_vao('bac_ninh/viet_yen')
    assert m.files[vy.id]['parents'] == [bn['id']]
    assert len([f for f in m.files.values() if f['mimeType'] == dd.MIME_THU_MUC and m.goc in f['parents']]) == 1


@pytest.mark.ngoai_goi
def test_them_nguoi_tron_goi(mc, capsys):
    import kho_chia_se
    kho = kho_cua(mc, KHO)
    assert kho_chia_se.main(['--tao', '_he_thong', 'templates', 'chuan'], kho=kho) == 0
    assert kho_chia_se.main(['--them-nguoi', BINH, DB], kho=kho) == 0
    out = capsys.readouterr().out
    assert f'{BINH}: sửa {DB}' in out and f'{BINH}: sửa _he_thong' in out and f'{BINH}: xem templates' in out
    assert f'thêm {BINH} vào Test users' in out
    binh = kho_cua(mc, BINH)
    assert binh.liet_ke_dia_ban()[0].sua_duoc and binh.thong_tin('chuan') is not None
    assert {'email': BINH, 'vai': 'reader', 'loai': 'user', 'cho_nhan': False} in chia_se.liet_ke_quyen(kho, 'templates')
    assert kho_chia_se.main(['--them-nguoi', BINH], kho=kho) == 1
    with pytest.raises(ValueError, match='không phải địa bàn'):
        chia_se.them_nguoi(kho, BINH, ['_he_thong'])


# ---------- tên có dấu trên Drive ----------

def test_tach_ten_hien_thi():
    from kho.kho import tach_ten_hien_thi
    assert tach_ten_hien_thi('Bắc Ninh/Cẩm Lý') == ('bac_ninh/cam_ly', 'Bắc Ninh/Cẩm Lý')
    assert tach_ten_hien_thi('bac_ninh/cam_ly') == ('bac_ninh/cam_ly', None)
    assert tach_ten_hien_thi('_he_thong') == ('_he_thong', None)
    with pytest.raises(ValueError):
        tach_ten_hien_thi('Bắc Ninh/!!!')


@pytest.mark.ngoai_goi
def test_tao_dia_ban_ten_co_dau_va_doi_ten_thu_muc_khong_dau(capsys):
    """Gõ "Bắc Giang/Yên Dũng": Drive mang tên có dấu, app dùng bac_giang/yen_dung; thư mục cũ tên không dấu (cam_ly) được đổi
    sang "Cẩm Lý" khi gõ tên có dấu, gõ không dấu thì không đổi lại."""
    import kho_chia_se
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    kho = kho_cua(m, KHO)
    assert kho_chia_se.main(['--tao', 'Bắc Giang/Yên Dũng'], kho=kho) == 0
    assert '("Yên Dũng" trên Drive)' in capsys.readouterr().out
    t = kho.thong_tin('bac_giang/yen_dung')
    tinh = kho.thong_tin('bac_giang')
    assert (t.ten_drive, tinh.ten_drive, t.thuoc_tinh['gv']) == ('Yên Dũng', 'Bắc Giang', 'bac_giang/yen_dung')
    cu = kho.dam_bao_diem_vao('bac_ninh/cam_ly')
    assert cu.ten_drive == 'cam_ly' and kho.thong_tin('bac_ninh').ten_drive == 'bac_ninh'
    assert kho_chia_se.main(['--tao', 'Bắc Ninh/Cẩm Lý'], kho=kho_cua(m, KHO)) == 0
    moi = kho_cua(m, KHO).thong_tin('bac_ninh/cam_ly')
    assert (moi.id, moi.ten_drive, kho_cua(m, KHO).thong_tin('bac_ninh').ten_drive) == (cu.id, 'Cẩm Lý', 'Bắc Ninh')
    assert kho_cua(m, KHO).dam_bao_diem_vao('bac_ninh/cam_ly').ten_drive == 'Cẩm Lý'
    assert kho_chia_se.main(['--them-nguoi', BINH, 'Bắc Giang/Yên Dũng'], kho=kho_cua(m, KHO)) == 1   # chưa có _he_thong
    kho_chia_se.main(['--tao', '_he_thong', 'templates', 'chuan'], kho=kho_cua(m, KHO))
    assert kho_chia_se.main(['--them-nguoi', BINH, 'Bắc Giang/Yên Dũng'], kho=kho_cua(m, KHO)) == 0
    assert [(x.duong_dan, x.ten_drive) for x in kho_cua(m, BINH).liet_ke_dia_ban()] == [('bac_giang/yen_dung', 'Yên Dũng')]


def test_doc_lai_ngay_sau_khi_ghi_khi_tim_kiem_cua_drive_cham():
    """Drive thật: Sheet vừa tạo chưa tìm thấy được vài giây (K08 lần chạy sống đầu). Cùng một Kho đọc lại bằng ID vừa ghi;
    máy khác chờ chỉ mục; file đã vào thùng rác thì không trả từ bộ nhớ."""
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    m.tre_chi_muc = True
    k = kho_cua(m, KHO)
    p = 'bac_ninh/cam_ly/ra_soat.xlsx'
    k.tai_len(b'PK', p, kieu=dd.SHEET)
    assert k.doc_bytes(p) == b'PK' and k.thong_tin(p).kieu == dd.SHEET
    assert kho_cua(m, KHO).thong_tin(p) is None
    m.lap_chi_muc()
    khac = kho_cua(m, KHO)
    assert khac.thong_tin(p).id == k.thong_tin(p).id
    khac.vao_thung_rac(p)
    assert k.thong_tin(p) is None


def test_tai_len_biet_chua_co_khong_do_va_xin_id_theo_lo(mc, monkeypatch):
    """Chuyển dữ liệu tải hàng nghìn file nhỏ: file vừa liệt kê thấy chưa có thì không dò lại (ba truy vấn tìm kiếm mỗi file mới),
    ID dựng sẵn xin LO_ID cái một lần; tải thường vẫn dò."""
    from collections import Counter
    from kho import kho as kho_mod
    k = kho_cua(mc, KHO)
    dem = Counter()
    for ten in ('files_list', 'generate_ids'):
        goc = getattr(k.dr, ten)
        monkeypatch.setattr(k.dr, ten, lambda *a, _g=goc, _t=ten, **kw: (dem.update([_t]), _g(*a, **kw))[1])
    assert k.tao_thu_muc(f'{DB}/dot/p1/ho_so').kieu == dd.THU_MUC
    dem.clear()
    for i in range(kho_mod.LO_ID + 5):
        k.tai_len(f'json {i}'.encode(), f'{DB}/dot/p1/ho_so/{i}.json', neu_phien_ban='moi', biet_chua_co=True)
    assert dem['files_list'] == 0 and 1 <= dem['generate_ids'] <= 2
    assert k.doc_bytes(f'{DB}/dot/p1/ho_so/7.json') == b'json 7'
    dem.clear()
    k.tai_len(b'x', f'{DB}/dot/p1/ho_so/khac.json', neu_phien_ban='moi')
    assert dem['files_list'] >= 1
    with pytest.raises(KhoXungDot):
        k.tai_len(b'y', f'{DB}/dot/p1/ho_so/khac.json', neu_phien_ban='moi')
