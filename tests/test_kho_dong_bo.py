"""Giai đoạn 2 của kho Drive: vùng tạm, khóa thuê, nhật ký sự kiện, kéo/đẩy/kiểm — trên Drive giả (kho/kho_gia.py), không mạng."""

import dataclasses
from datetime import date

import pytest

import config
from kho import dinh_danh as dd, dong_bo, khoa, so_huu, vung_tam
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoKhongCo, KhoLoi
from kho.su_kien import NhatKySuKien, doc_su_kien

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 'bac_ninh/viet_yen'


def kho_cua(mc, email, may='MAY01', viec=None):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=viec), cho_chi_muc=0)


@pytest.fixture
def mc():
    """Drive giả: gốc GTDD của kho, địa bàn bac_ninh/viet_yen và _he_thong chia sẻ (sửa) cho An và Bình."""
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    k = kho_cua(m, KHO)
    for p in (DB, '_he_thong'):
        t = k.dam_bao_diem_vao(p)
        m.chia_se(t.id, AN, 'writer')
        m.chia_se(t.id, BINH, 'writer')
    return m


@pytest.fixture
def tam(tmp_path, monkeypatch):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    return tmp_path / 'GTDD_TAM'


# ---------- vùng tạm ----------

def test_vung_tam_trang_thai_nhat_ky_va_chi_xoa_khi_kiem_xong(tam):
    vt = vung_tam.tao(1, 'p1', han_che_quyen=False)
    assert vt.goc.parent == vung_tam.goc_vung_tam() and vt.data.is_dir() and '_b1_' in vt.job
    assert vt.trang_thai()['pha'] == 'moi' and vt.trang_thai()['ma_phien'] == 'p1'
    assert vt.cuc_bo(f'{DB}/dot/p1/a.json') == (vt.data / DB / 'dot' / 'p1' / 'a.json').resolve()
    assert vt.logic(vt.data / 'bac_ninh' / 'x.json') == 'bac_ninh/x.json'
    with pytest.raises(ValueError):
        vt.cuc_bo('../ngoai.json')
    vt.ghi_nhat_ky('thu', so=1)
    assert [d['hanh_dong'] for d in vt.doc_nhat_ky()] == ['tao', 'thu']
    with pytest.raises(ValueError):
        vt.ghi_trang_thai(pha='la')
    assert [v.job for v in vung_tam.con_sot()] == [vt.job]
    with pytest.raises(KhoLoi, match='chưa kiểm xong'):
        vt.xoa()
    vt.ghi_trang_thai(pha='kiem_xong')
    vt.xoa()
    assert not vt.goc.exists() and vung_tam.con_sot() == []


def test_vung_tam_tu_choi_duong_dan_co_dau(tmp_path, monkeypatch):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'Tạm'))
    with pytest.raises(KhoLoi, match='không dấu'):
        vung_tam.tao(1, han_che_quyen=False)


# ---------- khóa thuê ----------

def test_khoa_mot_nguoi_giu_nguoi_khac_cho_va_het_han(mc):
    an, binh = kho_cua(mc, AN, 'MAY01'), kho_cua(mc, BINH, 'MAY02')
    k = khoa.gianh_khoa(an, 'phien_p1_excel', cho=0)
    assert k and khoa.con_giu(an, k)
    assert khoa.gianh_khoa(binh, 'phien_p1_excel', cho=0) is None
    assert [(x.email, x.may) for x in khoa.xem_khoa(binh, 'phien_p1_excel')] == [(AN, 'MAY01')]
    assert khoa.gianh_khoa(binh, 'phien_p2_excel', cho=0)            # tên khác thì không vướng
    k = khoa.gia_han(an, k)
    mc.tien_gio(khoa.TTL + 1)                                        # máy An treo, không gia hạn
    assert not khoa.con_giu(an, k)
    kb = khoa.gianh_khoa(binh, 'phien_p1_excel', cho=0)
    assert kb and khoa.con_giu(binh, kb)
    with pytest.raises(KhoLoi, match='Mất khóa'):
        khoa.gia_han(an, k)
    khoa.tra_khoa(binh, kb)
    assert khoa.xem_khoa(an, 'phien_p1_excel') == []


def test_khoa_hai_may_tao_cung_luc_ban_som_nhat_thang(mc):
    """Bình tạo khóa trong lúc An đang chờ chỉ mục (cả hai đã qua bước xem trước): An tạo trước nên thắng, Bình thua và tự dọn."""
    an, binh = kho_cua(mc, AN, 'MAY01'), kho_cua(mc, BINH, 'MAY02')
    ket = {}

    def binh_xen(_giay):
        that, lan = binh.dr.files_list, []

        def loc(q, **kw):                     # bước xem trước của Bình chưa thấy khóa của An (chỉ mục chậm)
            if 'gl' in q and not lan:
                lan.append(1)
                return []
            return that(q, **kw)
        binh.dr.files_list = loc
        ket['b'] = khoa.gianh_khoa(binh, 'ban_do_bo1', cho=0)
        del binh.dr.files_list
    ka = khoa.gianh_khoa(an, 'ban_do_bo1', cho=1, ngu=binh_xen)
    assert ka is not None and ket['b'] is None
    con = [f for f in mc.files.values() if f['properties'].get('gk') == 'khoa' and not f['trashed']]
    assert [f['owner'] for f in con] == [AN]


def test_khoa_van_tinh_khoa_cua_minh_khi_chi_muc_cham(mc):
    mc.tre_chi_muc = True
    an = kho_cua(mc, AN)
    an.tao_thu_muc(khoa.THU_MUC_KHOA)
    mc.lap_chi_muc()
    assert khoa.gianh_khoa(an, 'x', cho=0) is not None


def test_giu_khoa_trong_khoi_with_va_bao_ai_dang_giu(mc):
    an, binh = kho_cua(mc, AN, 'MAY01'), kho_cua(mc, BINH, 'MAY02')
    with khoa.GiuKhoa(an, 'theo_doi', nhip=0, cho=0) as g:
        assert khoa.con_giu(an, g.khoa) and not g.mat
        with pytest.raises(KhoLoi, match=f'Đang có người giữ "theo_doi": {AN} \\(MAY01'):
            with khoa.GiuKhoa(binh, 'theo_doi', nhip=0, cho=0):
                pass
    assert khoa.xem_khoa(an, 'theo_doi') == []


def test_don_va_giai_phong_khoa_cua_minh(mc):
    an = kho_cua(mc, AN, 'MAY01')
    khoa.gianh_khoa(an, 'cu', cho=0)
    mc.tien_gio(khoa.TTL + 1)
    con_han = khoa.gianh_khoa(an, 'moi', cho=0)
    assert khoa.don_khoa_cua_minh(an) == 1 and khoa.xem_khoa(an, 'moi')[0].id == con_han.id
    assert khoa.giai_phong_cua_may(kho_cua(mc, AN, 'MAY_KHAC')) == 0      # khóa của máy khác cùng Gmail thì không đụng
    assert khoa.giai_phong_cua_may(an, 'moi') == 1 and khoa.xem_khoa(an, 'moi') == []


# ---------- nhật ký sự kiện ----------

def test_nhat_ky_su_kien_ghi_va_doc_theo_ngay(mc):
    an = kho_cua(mc, AN, 'MAY01')
    nk = NhatKySuKien(an, 'job1')
    nk.ghi('keo', so_file=2)
    nk.ghi('day', so_file=1)
    nk.day()
    nk2 = NhatKySuKien(kho_cua(mc, BINH, 'MAY02'), 'job2')
    nk2.ghi('kiem_xong')
    nk2.day()
    ds = doc_su_kien(kho_cua(mc, KHO), date.today())
    assert [(d['email'], d['job'], d['hanh_dong']) for d in ds] == [(AN, 'job1', 'keo'), (AN, 'job1', 'day'),
                                                                    (BINH, 'job2', 'kiem_xong')]


# ---------- kéo / đẩy / kiểm ----------

@pytest.fixture
def job(mc, tam):
    """Kho có Excel đầu vào + sổ theo dõi (Sheet); An mở một job Bước 1 trên máy MAY01."""
    k = kho_cua(mc, KHO)
    k.ghi_bytes(f'{DB}/dau_vao/excel/TDP Bích Động.xlsx', b'excel tdp')
    k.tai_len(b'so theo doi v1', f'{DB}/theo_doi/THEO_DOI_GCN.xlsx', kieu=dd.SHEET)
    vt = vung_tam.tao(1, 'p1', han_che_quyen=False)
    an = kho_cua(mc, AN, 'MAY01', viec=vt.job)
    return an, vt


def test_keo_ve_vung_tam_va_chay_tiep_khong_tai_lai(job):
    an, vt = job
    goc = dong_bo.keo(an, vt, [f'{DB}/dau_vao/excel', f'{DB}/theo_doi/THEO_DOI_GCN.xlsx'])
    assert vt.cuc_bo(f'{DB}/dau_vao/excel/TDP Bích Động.xlsx').read_bytes() == b'excel tdp'
    assert vt.cuc_bo(f'{DB}/theo_doi/THEO_DOI_GCN.xlsx').read_bytes() == b'so theo doi v1'      # Sheet xuất ra xlsx
    assert goc[f'{DB}/theo_doi/THEO_DOI_GCN.xlsx']['kieu'] == dd.SHEET and vt.trang_thai()['pha'] == 'keo_xong'
    so_keo = len([d for d in vt.doc_nhat_ky() if d['hanh_dong'] == 'keo'])
    dong_bo.keo(an, vt, [f'{DB}/dau_vao/excel'])
    assert len([d for d in vt.doc_nhat_ky() if d['hanh_dong'] == 'keo']) == so_keo
    assert dong_bo.keo(an, vt, [f'{DB}/dot/p1/phan_loai'], bat_buoc=False)
    with pytest.raises(KhoKhongCo):
        dong_bo.keo(an, vt, [f'{DB}/khong_co.xlsx'])


def test_day_kiem_de_nghi_so_huu_roi_xoa_vung_tam(mc, job):
    an, vt = job
    dong_bo.keo(an, vt, [f'{DB}/dau_vao/excel', f'{DB}/theo_doi/THEO_DOI_GCN.xlsx'])
    ra = vt.cuc_bo(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')                       # "chạy Bước 1"
    ra.parent.mkdir(parents=True)
    ra.write_bytes(b'phan loai')
    (ra.parent / '~$PHAN_LOAI_DAT.xlsx').write_bytes(b'file khoa excel')
    vt.cuc_bo(f'{DB}/theo_doi/THEO_DOI_GCN.xlsx').write_bytes(b'so theo doi v2')
    pham_vi = [f'{DB}/dot/p1', f'{DB}/theo_doi']
    assert dong_bo.thay_doi(vt, pham_vi) == [(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', 'moi'),
                                             (f'{DB}/theo_doi/THEO_DOI_GCN.xlsx', 'sua')]
    da = dong_bo.day(an, vt, pham_vi)
    assert da[f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx']['hanh_dong'] == 'tao'
    assert da[f'{DB}/theo_doi/THEO_DOI_GCN.xlsx']['hanh_dong'] == 'cap_nhat'
    ky = kho_cua(mc, KHO)
    assert ky.doc_bytes(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') == b'phan loai'
    so = ky.thong_tin(f'{DB}/theo_doi/THEO_DOI_GCN.xlsx')
    assert so.kieu == dd.SHEET and ky.doc_bytes(so.duong_dan) == b'so theo doi v2' and so.chu == KHO
    assert ky.thong_tin(f'{DB}/dot/p1/phan_loai/~$PHAN_LOAI_DAT.xlsx') is None
    assert dong_bo.day(an, vt, pham_vi) == {p: {k: v for k, v in kq.items() if k != 'da_kiem'}      # chạy lại: không đẩy trùng;
                                            for p, kq in da.items()}                                # da_kiem lượt trước bỏ (RV-1)
    dong_bo.kiem(an, vt)
    kq = dong_bo.de_nghi_so_huu(an, vt)
    assert len(kq.xong) == 4 and not kq.loi                                              # dot, p1, phan_loai, PHAN_LOAI_DAT.xlsx
    assert set(so_huu.nhan_so_huu(mc.ket_noi(KHO), KHO).xong) == set(kq.xong)
    assert ky.thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx').cua_kho
    vt.xoa()
    assert not vt.goc.exists()


def test_day_xung_dot_khi_kho_da_doi_va_nhan_file_trung_noi_dung(mc, job):
    an, vt = job
    dong_bo.keo(an, vt, [f'{DB}/theo_doi/THEO_DOI_GCN.xlsx'])
    kho_cua(mc, BINH, 'MAY02').tai_len(b'binh sua tren web', f'{DB}/theo_doi/THEO_DOI_GCN.xlsx', kieu=dd.SHEET)
    vt.cuc_bo(f'{DB}/theo_doi/THEO_DOI_GCN.xlsx').write_bytes(b'an sua')
    trung = vt.cuc_bo(f'{DB}/dau_vao/excel/TDP Bích Động.xlsx')                       # có trên kho nhưng job không kéo
    trung.parent.mkdir(parents=True, exist_ok=True)
    trung.write_bytes(b'excel tdp')
    da = dong_bo.day(an, vt, [f'{DB}/theo_doi', f'{DB}/dau_vao'])
    xd = da[f'{DB}/theo_doi/THEO_DOI_GCN.xlsx']
    assert xd['hanh_dong'] == 'xung_dot' and '.xung_dot_MAY01_' in xd['dich'] and xd['kieu'] == dd.NHI_PHAN
    ky = kho_cua(mc, KHO)
    assert ky.doc_bytes(f'{DB}/theo_doi/THEO_DOI_GCN.xlsx') == b'binh sua tren web'     # không đè sửa của Bình
    assert ky.doc_bytes(xd['dich']) == b'an sua'
    assert da[f'{DB}/dau_vao/excel/TDP Bích Động.xlsx']['hanh_dong'] == 'trung_noi_dung'
    dong_bo.kiem(an, vt)


def test_day_file_bi_xoa_tren_may(mc, job):
    an, vt = job
    an.ghi_bytes(f'{DB}/dot/p1/log/cu.log', b'cua an')
    dong_bo.keo(an, vt, [f'{DB}/dau_vao/excel', f'{DB}/dot/p1/log'])
    vt.cuc_bo(f'{DB}/dau_vao/excel/TDP Bích Động.xlsx').unlink()                      # file của kho
    vt.cuc_bo(f'{DB}/dot/p1/log/cu.log').unlink()                                      # file của An
    da = dong_bo.day(an, vt, [f'{DB}/dau_vao', f'{DB}/dot/p1'])
    assert da[f'{DB}/dau_vao/excel/TDP Bích Động.xlsx']['hanh_dong'] == 'can_kho_bo'
    assert da[f'{DB}/dot/p1/log/cu.log']['hanh_dong'] == 'thung_rac'
    assert an.thong_tin(f'{DB}/dot/p1/log/cu.log') is None and an.thong_tin(f'{DB}/dau_vao/excel/TDP Bích Động.xlsx')


def test_kiem_lech_sha_thi_giu_vung_tam(mc, job, monkeypatch):
    """Drive lưu nội dung khác bản gửi mà phản hồi tải lên không có sha256 (lúc tải không kiểm được): kiem đọc lại, bắt lệch, giữ
    vùng tạm. Từ 29/10/2026 file Drive đã trả sha256 khớp lúc tải lên thì kiem không đọc lại (tests/test_hieu_nang_kho_nen.py)."""
    an, vt = job
    f = vt.cuc_bo(f'{DB}/dot/p1/a.json')
    f.parent.mkdir(parents=True)
    f.write_bytes(b'{}')
    goc_tai_len = an.dr.tai_len

    def tai_len_sai(nguon, meta, **kw):
        tra = goc_tai_len(b'bi doi tren duong', meta, **kw)
        tra.pop('sha256Checksum', None)
        return tra
    monkeypatch.setattr(an.dr, 'tai_len', tai_len_sai)
    da = dong_bo.day(an, vt, [f'{DB}/dot/p1'])
    assert not da[f'{DB}/dot/p1/a.json'].get('da_kiem')
    with pytest.raises(KhoLoi, match='sha256'):
        dong_bo.kiem(an, vt)
    assert vt.trang_thai()['pha'] == 'loi'
    with pytest.raises(KhoLoi, match='chưa kiểm xong'):
        vt.xoa()


def test_kho_tu_chay_khong_can_de_nghi_so_huu(mc, tam):
    vt = vung_tam.tao(1, han_che_quyen=False)
    k = kho_cua(mc, KHO, viec=vt.job)
    assert dong_bo.de_nghi_so_huu(k, vt).xong == []
    assert dataclasses.replace(k.ai, viec='x').viec == 'x'
