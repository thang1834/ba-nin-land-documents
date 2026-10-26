"""Bộ chạy bước trên kho (scripts/chay_tren_kho.py), kế hoạch từng bước, config GTDD_DATA_ROOT và nối giao diện — Drive giả."""

import sys

import pytest

import config
import chay_tren_kho
from conftest import ROOT, load_script

sys.path.insert(0, str(ROOT / 'ui'))
from kho import dinh_danh as dd, ke_hoach, khoa, so_huu, vung_tam
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoLoi

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 'bac_ninh/viet_yen'


def kho_cua(mc, email, may='MAY01'):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email), cho_chi_muc=0)


@pytest.fixture
def mc(tmp_path, monkeypatch):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))   # không luồng nhịp tim, không chờ
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    k = kho_cua(m, KHO)
    for p in (DB, '_he_thong'):
        m.chia_se(k.dam_bao_diem_vao(p).id, AN, 'writer')
    k.ghi_bytes(f'{DB}/dau_vao/excel/TDP Bích Động.xlsx', b'excel tdp')
    return m


def gia_buoc1(ra=b'phan loai', ma=0):
    """Thay subprocess: kiểm đầu vào đã nằm trong vùng tạm, ghi đầu ra như Bước 1."""
    goi = []

    def chay(script, tham_so, vt, dia_ban):
        goi.append((script, tham_so, vt.goc, dia_ban))
        moi = tham_so[tham_so.index('--moi') + 1]
        assert open(moi, 'rb').read() == b'excel tdp' and str(vt.goc) in moi
        f = vt.cuc_bo(f'{dia_ban}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(ra)
        return ma
    return chay, goi


ARGV1 = ['--buoc', '1', '--dot', 'p1', '--dia-ban', DB, '--', '1_process_land_data.py',
         '--moi', 'kho:dau_vao/excel/TDP Bích Động.xlsx', '--dot', 'p1', '--tdp', 'Bích Động']


def test_ke_hoach_tung_buoc():
    k1 = ke_hoach.lap(1, DB, 'p1')
    assert k1.khoa == (f'{DB}:phien_p1_excel',) and k1.day == (f'{DB}/dot/p1/phan_loai',) == k1.goc_day
    assert ke_hoach.lap(2, DB).keo_neu_co == (f'{DB}/theo_doi/THEO_DOI_GCN.xlsx',)
    assert ke_hoach.lap(3, DB, 'p1').keo == (f'{DB}/theo_doi/THEO_DOI_GCN.xlsx',)
    assert ke_hoach.lap(0, DB).day == ()
    with pytest.raises(KhoLoi, match='mã phiên'):
        ke_hoach.lap(1, DB)
    with pytest.raises(KhoLoi, match='giai đoạn 4'):
        ke_hoach.lap(4, DB, 'p1')


def test_doi_duong_dan_kho(tmp_path, monkeypatch):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path))
    vt = vung_tam.tao(1, han_che_quyen=False)
    moi, keo = chay_tren_kho.doi_duong_dan_kho(['--moi', 'kho:dau_vao/excel/a.xlsx', '--cu=kho:dau_vao/excel/b.xlsx', 'p1'], DB, vt)
    assert keo == [f'{DB}/dau_vao/excel/a.xlsx', f'{DB}/dau_vao/excel/b.xlsx']
    assert moi[1] == str(vt.cuc_bo(keo[0])) and moi[2] == f'--cu={vt.cuc_bo(keo[1])}' and moi[3] == 'p1'


def test_chay_tron_mot_luot_keo_chay_day_kiem_don(mc, capsys):
    chay, goi = gia_buoc1()
    an = kho_cua(mc, AN)
    assert chay_tren_kho.main(ARGV1, kho=an, chay=chay) == 0
    out = capsys.readouterr().out
    assert '[kho] Chạy 1_process_land_data.py trên kho Drive' in out and 'Kéo về 1 file' in out and '1 tạo' in out
    assert 'Kiểm trên kho: khớp' in out and 'Đã xóa vùng tạm' in out
    ky = kho_cua(mc, KHO)
    t = ky.thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
    assert ky.doc_bytes(t.duong_dan) == b'phan loai' and t.chu == AN and t.thuoc_tinh['gj'] == goi[0][2].name
    assert set(so_huu.nhan_so_huu(mc.ket_noi(KHO), KHO).xong) >= {t.id}                  # đã đề nghị chuyển về kho
    assert vung_tam.con_sot() == [] and khoa.xem_khoa(an, f'{DB}:phien_p1_excel') == []
    assert ky.liet_ke('_he_thong/su_kien', de_quy=True)                                    # nhật ký sự kiện lên kho


def test_chay_lai_ghi_de_dung_file_cu_khong_tao_xung_dot(mc, capsys):
    an = kho_cua(mc, AN)
    chay_tren_kho.main(ARGV1, kho=an, chay=gia_buoc1(b'lan 1')[0])
    id_cu = kho_cua(mc, KHO).thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx').id
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=gia_buoc1(b'lan 2')[0]) == 0
    t = kho_cua(mc, KHO).thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
    assert t.id == id_cu and kho_cua(mc, KHO).doc_bytes(t.duong_dan) == b'lan 2'
    assert '1 cập nhật' in capsys.readouterr().out
    assert not [x for x in kho_cua(mc, KHO).liet_ke(f'{DB}/dot/p1/phan_loai') if 'xung_dot' in x.duong_dan]


def test_script_loi_van_day_phan_da_ghi_va_tra_ma_loi(mc, capsys):
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=gia_buoc1(ma=3)[0]) == 3
    assert 'mã thoát 3 — vẫn đẩy phần đã ghi' in capsys.readouterr().out
    assert kho_cua(mc, KHO).thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') is not None


def test_khoa_dang_bi_giu_thi_dung_som_va_xoa_vung_tam(mc, capsys):
    mc.chia_se(kho_cua(mc, KHO).thong_tin(DB).id, BINH, 'writer')
    mc.chia_se(kho_cua(mc, KHO).thong_tin('_he_thong').id, BINH, 'writer')
    khoa.gianh_khoa(kho_cua(mc, BINH, 'MAY02'), f'{DB}:phien_p1_excel', cho=0)
    chay, goi = gia_buoc1()
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay) == 1
    out = capsys.readouterr().out
    assert f'Đang có người giữ "{DB}:phien_p1_excel": {BINH} (MAY02' in out and goi == [] and vung_tam.con_sot() == []


def test_day_loi_thi_giu_vung_tam(mc, capsys, monkeypatch):
    from kho import dong_bo

    def hong(*a, **kw):
        raise KhoLoi('mất mạng giả')
    monkeypatch.setattr(dong_bo, 'kiem', hong)
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=gia_buoc1()[0]) == 1
    out = capsys.readouterr().out
    assert 'mất mạng giả' in out and 'Vùng tạm giữ lại' in out
    con = vung_tam.con_sot()
    assert len(con) == 1 and con[0].trang_thai()['pha'] == 'loi'
    assert con[0].cuc_bo(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx').read_bytes() == b'phan loai'


def test_sai_script_thieu_dau_vao_va_buoc_chua_ho_tro(mc, capsys):
    assert chay_tren_kho.main(['--buoc', '1', '--dot', 'p1', '--', '3_generate_forms.py'], kho=kho_cua(mc, AN)) == 2
    assert chay_tren_kho.main(['--buoc', '1'], kho=kho_cua(mc, AN)) == 2
    argv = ARGV1[:ARGV1.index('--moi') + 1] + ['kho:dau_vao/excel/khong_co.xlsx'] + ARGV1[ARGV1.index('--moi') + 2:]
    assert chay_tren_kho.main(argv, kho=kho_cua(mc, AN), chay=gia_buoc1()[0]) == 1
    assert 'Không có trên kho' in capsys.readouterr().out and vung_tam.con_sot() == []
    with pytest.raises(SystemExit):
        chay_tren_kho.main(['--buoc', '4', '--', '4_ocr_processor.py'], kho=kho_cua(mc, AN))


def test_buoc1_that_chay_trong_vung_tam(mc, tmp_path):
    """Chạy đúng scripts/1_process_land_data.py (tiến trình con) trên Excel TDP giả: đầu ra lên kho, máy không còn gì."""
    from test_stage1 import make_tdp
    f = tmp_path / 'TDP Thử.xlsx'
    make_tdp(f, [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, 'B', 'y', 200, 'LUC', None)])
    kho_cua(mc, KHO).tai_len(f, f'{DB}/dau_vao/excel/TDP Thử.xlsx')
    argv = ['--buoc', '1', '--dot', 'p9', '--dia-ban', DB, '--', '1_process_land_data.py',
            '--moi', 'kho:dau_vao/excel/TDP Thử.xlsx', '--dot', 'p9', '--tdp', 'Thử']
    assert chay_tren_kho.main(argv, kho=kho_cua(mc, AN)) == 0
    ra = {x.duong_dan.rsplit('/', 1)[1] for x in kho_cua(mc, KHO).liet_ke(f'{DB}/dot/p9/phan_loai')}
    assert {'PHAN_LOAI_DAT.xlsx', 'phan_loai.json'} <= ra and vung_tam.con_sot() == []


# ---------- config và giao diện ----------

def test_chan_chay_thang_o_che_do_drive(monkeypatch, dia_ban_tam):
    import argparse
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    with pytest.raises(SystemExit, match='chay_tren_kho.py'):
        config.ap_dung_dia_ban(argparse.Namespace(dia_ban='t/p'))
    monkeypatch.setenv(config.DATA_ROOT_ENV, str(dia_ban_tam.DATA_ROOT))
    assert config.ap_dung_dia_ban(argparse.Namespace(dia_ban='t/p')) == 't/p'


def test_build_argv_boc_qua_bo_chay_o_che_do_drive(monkeypatch, dia_ban_tam):
    from core import commands, tien_trinh
    moi = dia_ban_tam.INPUT_EXCEL / 'TDP Bích Động.xlsx'
    p = {'moi': str(moi), 'run_id': 'p1', 'tdp': 'Bích Động'}
    script, args, _ = commands.build_argv(1, p)
    assert script == '1_process_land_data.py'
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    script, args, warn = commands.build_argv(1, p)
    assert script == 'chay_tren_kho.py' and args[:5] == ['--buoc', '1', '--dot', 'p1', '--']
    assert args[5] == '1_process_land_data.py' and 'kho:dau_vao/excel/TDP Bích Động.xlsx' in args and 'kho Drive' in warn[-1]
    assert commands.viec_thuoc({'argv': [script, *args]}) == ('excel', 1)
    assert tien_trinh.mo_goi_kho(['x.py', '--a']) == ['x.py', '--a']
    with pytest.raises(ValueError, match='giai đoạn 4'):
        commands.build_argv(5, {'batch_id': 'p1'})
    with pytest.raises(ValueError, match='ngoài thư mục địa bàn'):
        commands.build_argv(1, {**p, 'moi': str(dia_ban_tam.DATA_ROOT.parent / 'ngoai.xlsx')})


def test_lich_su_log_nhan_buoc_ben_trong_bo_chay(tmp_path):
    from core import tien_trinh
    (tmp_path / '20261026_100000_chay_tren_kho.log').write_text(
        '[kho] Chạy 1_process_land_data.py trên kho Drive — địa bàn t/p, phiên p1\n[kho] ✓ Đã xóa vùng tạm trên máy\n', encoding='utf-8')
    ls = tien_trinh.lich_su_log(tmp_path)
    assert ls[0]['script'] == '1_process_land_data' and ls[0]['buoc'] == 1


def test_dd_dung_cho_test(mc):
    assert dd.ma_gp('a') and load_script


def test_nhat_ky_su_kien_cung_duoc_de_nghi_chuyen_va_gom_phan_sot(mc):
    """Lần chạy thật đầu (26/10): nhật ký sự kiện ghi sau khi đề nghị nên còn thuộc người làm. Giờ ghi trước, và mỗi lần chạy gom
    cả file app tạo mà người làm còn giữ từ lần trước."""
    an = kho_cua(mc, AN)
    sot = an.ghi_bytes(f'{DB}/dot/p0/sot.json', b'{}')                      # lần trước bị ngắt trước khi đề nghị
    assert chay_tren_kho.main(ARGV1, kho=an, chay=gia_buoc1()[0]) == 0
    so_huu.nhan_so_huu(mc.ket_noi(KHO), KHO)
    assert [f['name'] for f in so_huu.cua_toi_trong_kho(mc.ket_noi(AN))] == []
    assert kho_cua(mc, KHO).thong_tin(f'{DB}/dot/p0/sot.json').id == sot.id
    assert all(x.cua_kho for x in kho_cua(mc, KHO).liet_ke('_he_thong/su_kien', de_quy=True))
