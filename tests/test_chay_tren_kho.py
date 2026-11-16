"""Bộ chạy bước trên kho (scripts/chay_tren_kho.py), kế hoạch từng bước, config GTDD_DATA_ROOT và nối giao diện — Drive giả."""

import json
import os
import sys
from pathlib import Path

import pytest

import config
import chay_tren_kho
import xuat_ban_do_ngam
from conftest import ROOT, load_script

sys.path.insert(0, str(ROOT / 'ui'))
from kho import dinh_danh as dd, ke_hoach, khoa, so_huu, to_ban_do, vung_tam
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
    assert ke_hoach.lap(2, DB) == ke_hoach.KeHoach(2, khoa=(f'{DB}:theo_doi',))       # sổ là Google Sheet: ghi thẳng, không kéo / đẩy
    # Bước 1 --roi-buoc-2 (16/11/2026): chạy Bước 2 trong cùng lượt → khóa thêm sổ theo dõi; kéo / đẩy như cũ
    k1b = ke_hoach.lap(1, DB, 'p1', ['--moi', 'x', '--dot', 'p1', '--tdp', 'A', '--roi-buoc-2'])
    assert k1b.khoa == (f'{DB}:phien_p1_excel', f'{DB}:theo_doi') and k1b.day == k1.day and k1b.goc_day == k1.goc_day
    with pytest.raises(KhoLoi, match='Bước 3 không chạy được trên kho Drive'):     # Bước 3 (đơn Word hàng loạt) gỡ 16/11/2026
        ke_hoach.lap(3, DB, 'p1')
    assert 3 not in ke_hoach.HO_TRO
    assert ke_hoach.lap(0, DB).day == ()
    with pytest.raises(KhoLoi, match='mã phiên'):
        ke_hoach.lap(1, DB)
    d = f'{DB}/dot/p1'
    k4 = ke_hoach.lap(4, DB, 'p1', ['--dot', 'p1', '--source', 'x'])            # OCR mới: manifest có rồi thì script tự từ chối
    assert k4.khoa == (f'{DB}:phien_p1_ocr',) and k4.keo_neu_co == (f'{d}/manifest.json',) and k4.day == (d,) and not k4.keo_mau
    k4b = ke_hoach.lap(4, DB, 'p1', ['--dot', 'p1', '--chi-tao-ra-soat'])          # từ JSON: chỉ kéo JSON hồ sơ, không kéo ảnh trang
    assert k4b.keo == (f'{d}/manifest.json',) and k4b.keo_mau == ((f'{d}/ho_so', '[!_]*.json'),) and f'{d}/ho_so' in k4b.day
    assert ke_hoach.lap(4, DB, 'p1', ['--phan-tich-lai']).keo_mau == k4b.keo_mau
    assert ke_hoach.lap(4, DB, 'p1', ['--dot', 'p1', '--che-do', 'tiep-nhan', '--source', 'x']) == k4     # nhiều máy: tiếp nhận như OCR mới
    assert ke_hoach.lap(4, DB, 'p1', ['--dot', 'p1', '--tham-gia']) == ke_hoach.KeHoach(4)              # script tự khóa / kéo / đẩy từng hồ sơ
    assert ke_hoach.lap(4, DB, 'p1', ['--che-do=ocr']) == ke_hoach.KeHoach(4)
    assert ke_hoach.lap(4, DB, 'p1', ['--che-do', 'tong-hop']) == ke_hoach.KeHoach(4, khoa=k4.khoa)
    k5 = ke_hoach.lap(5, DB, 'p1')
    assert k5.khoa == k4.khoa and k5.keo == (f'{d}/manifest.json', f'{d}/tong_ket.json') and k5.day == (f'{d}/bao_cao', f'{d}/log')
    assert k5.keo_neu_co == (f'{DB}/ban_giao/so_ban_giao.xlsx',)                    # sổ bàn giao (14/11/2026): có thì kéo, không đẩy lại
    assert ke_hoach.lap(4, DB, 'p1', ['--dot', 'p1', '--source', 'x', '--ghi-de']) == k4    # --ghi-de: script dời kết quả cũ trên Drive
    with pytest.raises(KhoLoi, match='mã phiên'):
        ke_hoach.lap(5, DB)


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
        chay_tren_kho.main(['--buoc', '6', '--', '4_ocr_processor.py'], kho=kho_cua(mc, AN))


def test_buoc1_that_chay_trong_vung_tam(mc, tmp_path, capfd):
    """Chạy đúng scripts/1_process_land_data.py (tiến trình con) trên Excel TDP giả: đầu ra lên kho, máy không còn gì. Dòng kết quả
    sau ✅ mà trang Chạy bước hiện dưới khung xong: đường dẫn vùng tạm (đã xóa) đổi thành đường dẫn trên kho, số dòng giữ nguyên."""
    from core import kho_ui, tien_trinh
    from test_stage1 import make_tdp
    f = tmp_path / 'TDP Thử.xlsx'
    make_tdp(f, [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, 'B', 'y', 200, 'LUC', None)])
    kho_cua(mc, KHO).tai_len(f, f'{DB}/dau_vao/excel/TDP Thử.xlsx')
    argv = ['--buoc', '1', '--dot', 'p9', '--dia-ban', DB, '--', '1_process_land_data.py',
            '--moi', 'kho:dau_vao/excel/TDP Thử.xlsx', '--dot', 'p9', '--tdp', 'Thử']
    assert chay_tren_kho.main(argv, kho=kho_cua(mc, AN)) == 0
    ra = {x.duong_dan.rsplit('/', 1)[1] for x in kho_cua(mc, KHO).liet_ke(f'{DB}/dot/p9/phan_loai')}
    assert {'PHAN_LOAI_DAT.xlsx', 'phan_loai.json'} <= ra and vung_tam.con_sot() == []
    kq = tien_trinh.tom_tat_log(capfd.readouterr().out)['ket_qua'][1:]
    assert str(vung_tam.goc_vung_tam()) in kq[0]                                 # script in đường dẫn trong vùng tạm
    doi = [kho_ui.bo_vung_tam(x) for x in kq]
    assert doi[:2] == [f'📁 Kết quả: `{DB}/dot/p9/phan_loai/PHAN_LOAI_DAT.xlsx`', f'📄 Log:     `{DB}/dot/p9/phan_loai/phan_loai.json`']
    assert doi[2] == kq[2] and doi[2].startswith('📊 TỔNG HỢP 2 dòng')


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
    script, args, _ = commands.build_argv(5, {'batch_id': 'p1'})                  # Bước 5 chạy được trên kho (một máy)
    assert script == 'chay_tren_kho.py' and args[:6] == ['--buoc', '5', '--dot', 'p1', '--', '5_export_ocr_report.py']
    script, args, warn = commands.build_argv(4, {'don_vi': 'Bích Động', 'batch_id': 'ocr_bich_dong', 'workers': 2, 'ghi_de': True})
    assert script == 'chay_tren_kho.py' and args == ['--buoc', '4', '--dot', 'ocr_bich_dong', '--', '4_ocr_processor.py', '--don-vi',
                                                     'Bích Động', '--engine', 'llm', '--workers', '2', '--ghi-de']
    assert commands.viec_thuoc({'argv': [script, *args]}) == ('ocr', 4)
    assert 'ngay trên Drive' in warn[0]                  # Ép chạy lại: kết quả cũ trên kho dời vào _cu_ ngay trên Drive
    with pytest.raises(ValueError, match='ngoài thư mục địa bàn'):
        commands.build_argv(1, {**p, 'moi': str(dia_ban_tam.DATA_ROOT.parent / 'ngoai.xlsx')})


def test_build_argv_kho_buoc5_chon_mot_thon_co_dot(monkeypatch, dia_ban_tam):
    """Lỗi 10/11/2026: ô Thôn "(cả xã)" + Bước 5 chọn một thôn → trang gửi p['batch_ids'] (không có batch_id); bọc qua bộ chạy kho
    thiếu --dot nên bộ chạy dừng ("Bước 5 trên kho cần mã phiên")."""
    from core import commands
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    script, args, _ = commands.build_argv(5, {'batch_ids': ['ocr_an_duc']})
    assert script == 'chay_tren_kho.py' and args[:6] == ['--buoc', '5', '--dot', 'ocr_an_duc', '--', '5_export_ocr_report.py']
    assert args[6:] == ['--dot', 'ocr_an_duc']


def test_tien_do_giao_dien_doc_dung_pha_tu_log_bo_chay(mc, capsys):
    """Dải pha Kéo về → Chạy → Đẩy lên → Kiểm của trang Chạy bước (tien_trinh.doc_tien_do) đọc đúng log thật của bộ chạy: đi đủ
    bốn pha rồi dọn, đúng thứ tự, không lùi; lúc script chạy là pha Chạy kèm pha của chính script."""
    from core import tien_trinh
    chay0, _ = gia_buoc1()

    def chay(script, tham_so, vt, dia_ban):
        print('[1] Đọc file nguồn', flush=True)
        return chay0(script, tham_so, vt, dia_ban)
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay) == 0
    dong = capsys.readouterr().out.split('\n')
    pha = [tien_trinh.doc_tien_do(dong[:n], kho=True)['pha_kho'] for n in range(len(dong) + 1)]
    assert [p for i, p in enumerate(pha) if i == 0 or p != pha[i - 1]] == ['keo', 'chay', 'day', 'kiem', 'don']
    t = tien_trinh.doc_tien_do(dong[:dong.index('[1] Đọc file nguồn') + 1], kho=True)
    assert (t['pha_kho'], t['thong_diep']) == ('chay', 'Đọc file nguồn')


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


# ---------- đẩy tiếp vùng tạm dở dang ----------

def test_day_loi_roi_tiep_tuc_day_xong(mc, capsys, monkeypatch):
    from kho import dong_bo
    kiem_that = dong_bo.kiem

    def hong(*a, **kw):
        raise KhoLoi('mất mạng giả')
    monkeypatch.setattr(dong_bo, 'kiem', hong)
    assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=gia_buoc1()[0]) == 1
    job = vung_tam.con_sot()[0].job
    assert f'--tiep-tuc {job}' in capsys.readouterr().out
    assert chay_tren_kho.main(['--danh-sach']) == 0
    assert f'{job}: Bước 1, {DB}, phiên p1, pha loi — mất mạng giả' in capsys.readouterr().out
    monkeypatch.setattr(dong_bo, 'kiem', kiem_that)
    assert chay_tren_kho.main(['--tiep-tuc', job], kho=kho_cua(mc, AN)) == 0
    out = capsys.readouterr().out
    assert 'Tiếp tục vùng tạm' in out and 'Kiểm trên kho: khớp' in out and 'Đã xóa vùng tạm' in out
    assert vung_tam.con_sot() == [] and kho_cua(mc, KHO).thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
    assert chay_tren_kho.main(['--tiep-tuc']) == 0 and chay_tren_kho.main(['--tiep-tuc', 'khong_co']) == 1


def test_tiep_tuc_vung_tam_bi_ngat_khi_script_dang_chay_va_chua_chay(mc):
    vt = vung_tam.tao(1, 'p1', han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', dia_ban=DB, vai='nguoi', script='1_process_land_data.py')
    f = vt.cuc_bo(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
    f.parent.mkdir(parents=True)
    f.write_bytes(b'mot nua')
    chua = vung_tam.tao(1, 'p2', han_che_quyen=False)
    assert chay_tren_kho.main(['--tiep-tuc'], kho=kho_cua(mc, AN)) == 1                 # bị ngắt khi đang chạy: mã lỗi, vẫn đẩy
    assert kho_cua(mc, KHO).doc_bytes(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') == b'mot nua'
    assert vung_tam.con_sot() == [] and not chua.goc.exists()


def test_bo_chay_don_khoa_het_han_cua_minh_khi_bat_dau(mc):
    an = kho_cua(mc, AN)
    khoa.gianh_khoa(an, 'cu_cua_an', cho=0)
    mc.tien_gio(khoa.TTL + 1)
    chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=gia_buoc1()[0])
    assert not [f for f in mc.files.values() if f['properties'].get('gk') == 'khoa' and not f['trashed']]


# ---------- yêu cầu máy quản trị, việc nền ----------

@pytest.mark.ngoai_goi
def test_yeu_cau_bo_dau_ra_cu_cua_nguoi_khac(mc, capsys, monkeypatch):
    """File kéo về trong phạm vi đẩy (của Bình, đã về kho) mất trên máy An sau khi chạy → An gửi yêu cầu; máy quản trị kiểm rồi bỏ
    vào thùng rác. Kế hoạch giả kéo sổ xlsx như Bước 2 giai đoạn 2 (nay sổ là Google Sheet, không kéo) — Bước 4 sẽ dùng lại luồng này."""
    import kho_nhan_so_huu
    from kho import yeu_cau
    ky = kho_cua(mc, KHO)
    so = ky.ghi_bytes(f'{DB}/theo_doi/THEO_DOI_GCN.xlsx', b'so cu')
    monkeypatch.setattr(ke_hoach, 'lap', lambda buoc, db, ma=None, *_: ke_hoach.KeHoach(
        2, khoa=(f'{db}:theo_doi',), keo_neu_co=(f'{db}/theo_doi/THEO_DOI_GCN.xlsx',), day=(f'{db}/theo_doi',)))

    def xoa_so(script, tham_so, vt, dia_ban):
        vt.cuc_bo(f'{dia_ban}/theo_doi/THEO_DOI_GCN.xlsx').unlink()
        return 0
    argv = ['--buoc', '2', '--dia-ban', DB, '--', '2_gcn_tracker.py', '--input', 'kho:dau_vao/excel/TDP Bích Động.xlsx']
    assert chay_tren_kho.main(argv, kho=kho_cua(mc, AN), chay=xoa_so) == 0
    assert 'đã gửi máy quản trị bỏ' in capsys.readouterr().out
    assert len(yeu_cau.cho_xu_ly(ky)) == 1
    assert kho_nhan_so_huu.main([], kho=kho_cua(mc, KHO)) == 0
    assert f'{DB}/theo_doi/THEO_DOI_GCN.xlsx — xong' in capsys.readouterr().out
    assert kho_cua(mc, KHO).thong_tin(so.duong_dan) is None and yeu_cau.cho_xu_ly(kho_cua(mc, KHO)) == []
    assert kho_cua(mc, KHO).liet_ke(yeu_cau.DA_XU_LY)


def test_yeu_cau_khong_hop_le_bi_tu_choi(mc):
    from kho import yeu_cau
    ky = kho_cua(mc, KHO)
    vao = ky.ghi_bytes(f'{DB}/dau_vao/excel/x.xlsx', b'x')
    ra = ky.ghi_bytes(f'{DB}/dot/p1/a.json', b'{}')
    yeu_cau.gui(kho_cua(mc, AN), 'thung_rac', [{'id': vao.id, 'duong_dan': vao.duong_dan},
                                              {'id': vao.id, 'duong_dan': ra.duong_dan}])
    ket = yeu_cau.xu_ly(ky)[0]['ket_qua']
    assert ket[0][1].startswith('tu_choi: chỉ bỏ đầu ra') and ket[1][1] == 'tu_choi: đường dẫn không khớp ID'
    mc.chia_se(ky.thong_tin('_he_thong').id, BINH, 'writer')                          # Bình không có quyền với địa bàn
    yeu_cau.gui(kho_cua(mc, BINH), 'thung_rac', [{'id': ra.id, 'duong_dan': ra.duong_dan}])
    assert yeu_cau.xu_ly(ky)[0]['ket_qua'][0][1] == f'tu_choi: {BINH} không có quyền sửa địa bàn'
    assert ky.thong_tin(vao.duong_dan) and ky.thong_tin(ra.duong_dan)
    with pytest.raises(ValueError):
        yeu_cau.gui(ky, 'xoa_vinh_vien', [])


@pytest.mark.ngoai_goi
def test_viec_nen_don_khoa_cu_cua_kho_va_bao_khoa_nguoi_khac(mc, capsys):
    import kho_nhan_so_huu
    khoa.gianh_khoa(kho_cua(mc, KHO), 'cua_kho', cho=0)
    khoa.gianh_khoa(kho_cua(mc, AN), 'cua_an', cho=0)
    mc.tien_gio(2 * 24 * 3600)
    assert kho_nhan_so_huu.main([], kho=kho_cua(mc, KHO)) == 0
    out = capsys.readouterr().out
    assert 'Dọn 1 khóa hết hạn của kho' in out and f'1 khóa hết hạn quá 1 ngày của {AN}' in out


@pytest.mark.ngoai_goi
def test_cai_go_lich_va_chay_theo_lich_ghi_log(mc, monkeypatch, tmp_path, capsys):
    import kho_nhan_so_huu
    goi = []

    class R:
        returncode, stdout, stderr = 0, 'SUCCESS', ''
    assert kho_nhan_so_huu.main(['--cai-lich', '--phut', '15'], chay=lambda lenh, **kw: goi.append(lenh) or R()) == 0
    lenh = goi[0]
    assert lenh[:2] == ['schtasks', '/Create'] and lenh[lenh.index('/MO') + 1] == '15' and lenh[lenh.index('/TN') + 1] == kho_nhan_so_huu.TEN_LICH
    assert lenh[-1].endswith('kho_nhan_so_huu.py" --lich') and '-X utf8' in lenh[-1]
    assert kho_nhan_so_huu.main(['--go-lich'], chay=lambda lenh, **kw: goi.append(lenh) or R()) == 0 and goi[1][:2] == ['schtasks', '/Delete']
    R.returncode = 1
    assert kho_nhan_so_huu.main(['--go-lich'], chay=lambda lenh, **kw: R()) == 1
    monkeypatch.setattr(config, 'HE_THONG_DIR', tmp_path)
    capsys.readouterr()
    assert kho_nhan_so_huu.main(['--lich'], kho=kho_cua(mc, KHO)) == 0
    assert capsys.readouterr().out == ''
    log = next((tmp_path / 'kho_nhan_so_huu').glob('*.log')).read_text(encoding='utf-8')
    assert log.startswith('--- ') and 'Đã nhận sở hữu' in log and 'đã ghi _he_thong/dung_luong.json' in log


def test_cho_chuyen_bo_qua_file_ngoai_cay_duoc_chia_se_cho_kho(mc):
    """Gặp thật 26/10: người ngoài chia sẻ cho tài khoản kho file nằm ngoài cây GTDD — việc nền không coi là file chờ nhận."""
    ngoai = mc.ket_noi('ngoai@gmail.com').tao({'name': 'Data nhận - Cẩm Lý', 'mimeType': 'application/vnd.ms-excel'})
    mc.chia_se(ngoai['id'], KHO, 'writer')
    an = kho_cua(mc, AN)
    t = an.ghi_bytes(f'{DB}/dot/p1/a.json', b'{}')
    assert [f['id'] for f in so_huu.cho_chuyen(mc.ket_noi(KHO), KHO)] == [an.thong_tin(f'{DB}/dot').id,
                                                                          an.thong_tin(f'{DB}/dot/p1').id, t.id]


def test_yeu_cau_gia_danh_nguoi_khac_hoac_bi_sua_xen_bi_tu_choi(mc):
    """Rà soát bảo mật 26/10: người gửi lấy từ Drive (chủ + người sửa cuối của file yêu cầu), không tin trường 'tu' trong file."""
    import json as _json
    from kho import yeu_cau
    ky = kho_cua(mc, KHO)
    ra = ky.ghi_bytes(f'{DB}/dot/p1/a.json', b'{}')
    mc.chia_se(ky.thong_tin('_he_thong').id, BINH, 'writer')                          # Bình ghi được _he_thong, không có quyền địa bàn
    binh = kho_cua(mc, BINH, 'MAY02')
    gia = yeu_cau.gui(binh, 'thung_rac', [{'id': ra.id, 'duong_dan': ra.duong_dan}])
    d = _json.loads(binh.doc_bytes(gia.duong_dan))
    d['tu'] = AN                                                                       # khai là An (có quyền địa bàn)
    binh.ghi_bytes(gia.duong_dan, _json.dumps(d).encode())
    that = yeu_cau.gui(kho_cua(mc, AN), 'thung_rac', [{'id': ra.id, 'duong_dan': ra.duong_dan}])
    binh.ghi_bytes(that.duong_dan, binh.doc_bytes(that.duong_dan))                    # Bình sửa xen file yêu cầu của An
    ket = [bc['ket_qua'][0][1] for bc in yeu_cau.xu_ly(ky)]
    assert all(k.startswith('tu_choi: người gửi khai') for k in ket) and len(ket) == 2
    assert ky.thong_tin(ra.duong_dan) is not None


def test_file_yeu_cau_khong_bi_de_nghi_chuyen_so_huu(mc):
    from kho import yeu_cau
    an = kho_cua(mc, AN)
    t = yeu_cau.gui(an, 'thung_rac', [{'id': 'x', 'duong_dan': f'{DB}/dot/p1/x.json'}])
    assert mc.files[t.id]['properties']['gk'] == yeu_cau.GK
    assert t.id not in so_huu.de_nghi_cua_toi(an).xong
    assert t.id not in [f['id'] for f in so_huu.cho_chuyen(mc.ket_noi(KHO), KHO)]


@pytest.mark.ngoai_goi
def test_yeu_cau_dia_ban_viec_nen_chi_bao_quan_tri_ket_thuc(mc, capsys):
    """Thành viên xin địa bàn mới (loại 'dia_ban', 29/10): file yêu cầu có tên có dấu + mã, gk=yeu_cau; việc nền chỉ báo, không tạo và
    để nguyên; quản trị ket_thuc 'xong' → sang da_xu_ly/ kèm kết quả; tên không phải <tỉnh>/<phường> → ValueError, không ghi gì."""
    import kho_nhan_so_huu
    from kho import yeu_cau
    an, ky = kho_cua(mc, AN), kho_cua(mc, KHO)
    t = yeu_cau.gui(an, 'dia_ban', [], dia_ban='Bắc Ninh/Cẩm Lý')
    d = json.loads(an.doc_bytes(t.duong_dan))
    assert (d['loai'], d['dia_ban'], d['ma'], d['tu'], d['muc']) == ('dia_ban', 'Bắc Ninh/Cẩm Lý', 'bac_ninh/cam_ly', AN, [])
    assert mc.files[t.id]['properties']['gk'] == yeu_cau.GK
    assert [x['ma'] for _, x in yeu_cau.dang_cho(ky, 'dia_ban')] == ['bac_ninh/cam_ly'] and yeu_cau.dang_cho(ky, 'thung_rac') == []
    assert kho_nhan_so_huu.main([], kho=ky) == 0
    assert 'địa bàn mới "Bắc Ninh/Cẩm Lý" — chờ quản trị' in capsys.readouterr().out
    assert ky.thong_tin('bac_ninh/cam_ly') is None and len(yeu_cau.dang_cho(ky, 'dia_ban')) == 1       # vẫn chờ, không tạo
    [(t2, d2)] = yeu_cau.dang_cho(ky, 'dia_ban')
    yeu_cau.ket_thuc(ky, t2, d2, 'xong')
    assert yeu_cau.dang_cho(ky) == []
    [xong] = [x for x in ky.liet_ke(yeu_cau.DA_XU_LY) if x.duong_dan.endswith('.json')]
    kq = json.loads(ky.doc_bytes(xong.duong_dan))
    assert kq['ket_qua'] == 'xong' and kq['xu_ly_boi'] == KHO and kq['xu_ly_luc'] and kq['ma'] == 'bac_ninh/cam_ly'
    for sai in ('CẩmLý', 'a/b/c', 'templates'):
        with pytest.raises(ValueError):
            yeu_cau.gui(an, 'dia_ban', [], dia_ban=sai)
    assert yeu_cau.dang_cho(ky) == []


# ---------------------------------------------------------------- Đọc bản đồ trên kho (--buoc ban_do -- xuat_ban_do.py)
BD_DGN = f'{DB}/dau_vao/ban_do/sqh'
BD_TO = f'{DB}/ban_do/sqh'
ARGV_BD = ['--buoc', 'ban_do', '--dia-ban', DB, '--', 'xuat_ban_do.py', '--bo', 'sqh', '--dgn', 'kho:dau_vao/ban_do/sqh/DC81.dgn']


def test_ke_hoach_doc_ban_do():
    k = ke_hoach.lap('ban_do', DB, None, ['--bo', 'sqh', '--dgn', 'kho:dau_vao/ban_do/sqh/DC81.dgn'])
    assert k.khoa == (f'{DB}:ban_do_sqh',) and k.day == (BD_TO,) == k.goc_day and k.keo == () == k.keo_neu_co
    assert k.keo_mau == ((BD_TO, '*.json', False),) and k.day_thuoc_tinh is to_ban_do.thuoc_tinh   # tờ đã có, không raw/
    k2 = ke_hoach.lap('ban_do', DB, None, ['--bo', 'sqh', '--ghi-de', '--doc-lai'])                 # Đọc lại tất cả: mọi .dgn, không kéo tờ
    assert k2.keo_mau == ((BD_DGN, '*.dgn', False),)
    with pytest.raises(KhoLoi, match='--bo'):
        ke_hoach.lap('ban_do', DB, None, ['--dgn', 'x'])


def test_thuoc_tinh_to_ban_do(tmp_path):
    from kho.drive_rest import sha256_tep
    f = tmp_path / BD_TO / '81.json'
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({'to': 81, 'nguon': 'DC81.dgn', 'xuat_luc': '2026-10-27T10:00:00', 'loi': 'lệch khung',
                             'thong_ke': {'so_da_giac': 7}}), encoding='utf-8')
    tt = to_ban_do.thuoc_tinh(f'{BD_TO}/81.json', f)
    assert tt == {'bn': 'DC81.dgn', 'bd': '2026-10-27T10:00:00', 'bt': '7', 'bl': '1'}           # .dgn không có trên máy: không sha
    dgn = tmp_path / BD_DGN / 'DC81.dgn'
    dgn.parent.mkdir(parents=True)
    dgn.write_bytes(b'dgn 81')
    assert to_ban_do.thuoc_tinh(f'{BD_TO}/81.json', f)['bs'] == sha256_tep(dgn)                 # sha256 .dgn đã đọc ra tờ này
    f.write_text(json.dumps({'to': 81, 'nguon': 'Tờ ' + 'đ' * 80 + '.dgn'}), encoding='utf-8')
    tt = to_ban_do.thuoc_tinh(f'{BD_TO}/81.json', f)
    assert len(('bn' + tt['bn']).encode()) <= dd.TOI_DA_THUOC_TINH and tt['bn'].startswith('Tờ đđ')       # tên dài: cắt cho vừa
    assert to_ban_do.thuoc_tinh(f'{BD_TO}/raw/81.raw.json', f) is None
    assert to_ban_do.thuoc_tinh(f'{DB}/ban_do/bo_ban_do.json', f) is None
    f.write_text('{"to": 8', encoding='utf-8')
    assert to_ban_do.thuoc_tinh(f'{BD_TO}/81.json', f) is None


def gia_doc_ban_do(goi):
    """Thay xuat_ban_do.py: ghi lại .dgn và tờ thấy trong vùng tạm, ghi tờ 81 + raw + file PID MicroStation + tờ 82 đang ghi dở."""
    def chay(script, tham_so, vt, dia_ban):
        dgn = Path(tham_so[tham_so.index('--dgn') + 1])
        out = vt.cuc_bo(f'{dia_ban}/ban_do/sqh')
        goi.append({'dgn': dgn.read_bytes(), 'co': sorted(p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file())})
        (out / 'raw').mkdir(parents=True, exist_ok=True)
        (out / 'raw' / '81.raw.json').write_text('{"doan": []}', encoding='utf-8')
        (out / '81.json').write_text(json.dumps({'to': 81, 'nguon': dgn.name, 'xuat_luc': '2026-10-27T10:00:00', 'loi': '',
                                                 'thong_ke': {'so_da_giac': 2}, 'thua': []}), encoding='utf-8')
        (out / 'microstation.pid').write_text('1234\n', encoding='utf-8')
        (out / '82.json.tmp').write_text('{"to": 8', encoding='utf-8')
        return 0
    return chay


def test_doc_ban_do_tren_kho_keo_dgn_doc_day_to(mc, capsys):
    ky = kho_cua(mc, KHO)
    ky.ghi_bytes(f'{BD_DGN}/DC81.dgn', b'dgn 81')
    ky.ghi_bytes(f'{BD_TO}/80.json', b'{"to": 80}')                  # tờ đã có: kéo về để file tổng không đè tờ đọc từ file riêng
    ky.ghi_bytes(f'{BD_TO}/raw/80.raw.json', b'{}')                  # raw không kéo: MicroStation luôn đọc lại
    goi = []
    assert chay_tren_kho.main(ARGV_BD, kho=kho_cua(mc, AN), chay=gia_doc_ban_do(goi)) == 0
    assert goi == [{'dgn': b'dgn 81', 'co': ['80.json']}]
    out = capsys.readouterr().out
    assert 'Chạy xuat_ban_do.py trên kho Drive' in out and 'Kéo về 2 file' in out and 'Đã xóa vùng tạm' in out
    to = ky.thong_tin(f'{BD_TO}/81.json').thuoc_tinh                # bảng file .dgn của trang Bản đồ đọc từ đây, không tải tờ
    assert (to['bn'], to['bd'], to['bt'], to['bl']) == ('DC81.dgn', '2026-10-27T10:00:00', '2', '0')
    assert to['bs'] == ky.thong_tin(f'{BD_DGN}/DC81.dgn').sha256                                   # .dgn đã đọc: so được với .dgn trên kho
    assert ky.thong_tin(f'{BD_TO}/raw/81.raw.json') is not None and ky.thong_tin(f'{BD_TO}/raw/80.raw.json') is not None
    assert ky.thong_tin(f'{BD_TO}/microstation.pid') is None and ky.thong_tin(f'{BD_TO}/82.json.tmp') is None
    assert khoa.xem_khoa(kho_cua(mc, AN), f'{DB}:ban_do_sqh') == [] and vung_tam.con_sot() == []


def test_doc_lai_tat_ca_tren_kho_keo_moi_dgn_ghi_de_dung_to(mc):
    ky = kho_cua(mc, KHO)
    for ten in ('DC81.dgn', 'DC82.dgn', 'ghi_chu.txt'):
        ky.ghi_bytes(f'{BD_DGN}/{ten}', b'x')
    id81 = ky.ghi_bytes(f'{BD_TO}/81.json', b'{"to": 81}').id
    thay = []

    def chay(script, tham_so, vt, dia_ban):
        thay.extend(sorted(vt.logic(p) for p in vt.data.rglob('*') if p.is_file()))
        f = vt.cuc_bo(f'{BD_TO}/81.json')
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text('{"to": 81, "nguon": "DC81.dgn"}', encoding='utf-8')
        return 0
    argv = ['--buoc', 'ban_do', '--dia-ban', DB, '--', 'xuat_ban_do.py', '--bo', 'sqh', '--ghi-de', '--doc-lai']
    assert chay_tren_kho.main(argv, kho=kho_cua(mc, AN), chay=chay) == 0
    assert thay == [f'{BD_DGN}/DC81.dgn', f'{BD_DGN}/DC82.dgn']        # chỉ .dgn của bộ, không kéo tờ
    t = ky.thong_tin(f'{BD_TO}/81.json')
    assert t.id == id81 and t.thuoc_tinh['bn'] == 'DC81.dgn'          # ghi đè đúng tờ cũ, không thành bản xung đột


def test_ten_viec_cua_buoc_ban_do(mc, capsys):
    assert chay_tren_kho.main(['--buoc', 'ban_do', '--', '1_process_land_data.py'], kho=kho_cua(mc, AN)) == 2
    assert 'phải là script của Đọc bản đồ: xuat_ban_do.py' in capsys.readouterr().out


# ---------------------------------------------------------------- xuat_ban_do_ngam.py chế độ kho: bộ chạy ngầm, chỉ file cần đọc
def test_ngam_tren_kho_chi_doc_file_can_doc(mc, capsys):
    ky = kho_cua(mc, KHO)
    for ten in ('DC81.dgn', 'DC82.dgn', 'DC83.dgn', 'DC84.dgn', 'ghi_chu.txt'):      # DC82 chép thẳng lên Drive, chưa ai đọc
        ky.ghi_bytes(f'{BD_DGN}/{ten}', ten.encode())
    sha = {n: ky.thong_tin(f'{BD_DGN}/DC{n}.dgn').sha256 for n in (81, 84)}
    ky.ghi_bytes(f'{BD_TO}/81.json', b'{}', thuoc_tinh={'bn': 'DC81.dgn', 'bs': sha[81], 'bt': '5', 'bl': '0'})
    ky.ghi_bytes(f'{BD_TO}/83.json', b'{}', thuoc_tinh={'bn': 'DC83.dgn', 'bs': 'f' * 64, 'bt': '3', 'bl': '0'})   # .dgn đã thay
    ky.ghi_bytes(f'{BD_TO}/84.json', b'{}', thuoc_tinh={'bn': 'DC84.dgn', 'bs': sha[84], 'bt': '0', 'bl': '1'})    # đọc lỗi
    ky.ghi_bytes(f'{DB}/ban_do/bo_ban_do.json', json.dumps({'chinh': 'sqh', 'bo': {'tqh': {'ten': 'Trước quy hoạch'},
                                                                                 'sqh': {'ten': 'Sau quy hoạch'}}}).encode())
    lenh = xuat_ban_do_ngam.lenh_kho(['--dia-ban', DB, '--phien-ms', '2'], kho=kho_cua(mc, AN))
    assert lenh == ['--dia-ban', DB, '--buoc', 'ban_do', '--', 'xuat_ban_do.py', '--bo', 'sqh',
                    '--dgn', *[f'kho:dau_vao/ban_do/sqh/DC{n}.dgn' for n in (82, 83, 84)], '--ghi-de', '--doc-lai', '--phien-ms', '2']
    assert 'bộ "Sau quy hoạch" (sqh): 1 đã đọc, 1 chưa đọc, 1 cần đọc lại, 1 lỗi' in capsys.readouterr().out
    keo = []

    def chay(script, tham_so, vt, dia_ban):                                        # bộ chạy nhận đúng lệnh: kéo đúng 3 file đó
        keo.extend(Path(p).read_bytes() for p in tham_so[tham_so.index('--dgn') + 1:tham_so.index('--ghi-de')])
        return 0
    assert chay_tren_kho.main(lenh, kho=kho_cua(mc, AN), chay=chay) == 0
    assert keo == [b'DC82.dgn', b'DC83.dgn', b'DC84.dgn']


def test_ngam_tren_kho_khong_co_gi_de_doc_va_tham_so_khong_dung(mc, capsys):
    ky = kho_cua(mc, KHO)
    ky.ghi_bytes(f'{BD_DGN}/DC81.dgn', b'x')
    ky.ghi_bytes(f'{BD_TO}/81.json', b'{}', thuoc_tinh={'bn': 'DC81.dgn', 'bs': ky.thong_tin(f'{BD_DGN}/DC81.dgn').sha256, 'bl': '0'})
    an = kho_cua(mc, AN)
    assert xuat_ban_do_ngam.lenh_kho(['--dia-ban', DB], kho=an) is None            # chưa có bo_ban_do.json: bộ chính = thư mục có tờ
    assert xuat_ban_do_ngam.lenh_kho(['--dia-ban', DB, '--bo', 'tqh'], kho=an) is None
    out = capsys.readouterr().out
    assert 'bộ "sqh" (sqh): 1 đã đọc' in out and 'Không có file nào cần đọc' in out
    assert 'bộ "tqh" (tqh): chưa có file .dgn nào trong dau_vao/ban_do/tqh/' in out
    with pytest.raises(SystemExit, match='không dùng --dgn, --tu-raw'):
        xuat_ban_do_ngam.lenh_kho(['--dia-ban', DB, '--dgn', 'DC81.dgn', '--tu-raw'], kho=an)
    with pytest.raises(SystemExit, match='chưa có bộ bản đồ nào'):
        xuat_ban_do_ngam.lenh_kho(['--dia-ban', 'bac_ninh/khac'], kho=an)


def test_ngam_khoi_chay_bo_chay_kho_tach_roi(mc, tmp_path, monkeypatch, capsys):
    kho_cua(mc, KHO).ghi_bytes(f'{BD_DGN}/DC81.dgn', b'x')
    monkeypatch.setattr(xuat_ban_do_ngam, 'LOG_DIR', tmp_path / 'log')
    monkeypatch.setattr(xuat_ban_do_ngam, 'PID_FILE', tmp_path / 'log' / 'dang_chay.pid')
    goi = []

    class Proc:
        pid = 4321
    monkeypatch.setattr(xuat_ban_do_ngam.subprocess, 'Popen', lambda cmd, **kw: goi.append((cmd, kw)) or Proc())
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    assert xuat_ban_do_ngam.main(['--dia-ban', DB, '--bo', 'sqh'], kho=kho_cua(mc, AN)) == 0
    (cmd, kw), = goi
    assert Path(cmd[4]).name == 'chay_tren_kho.py' and cmd[5:] == [
        '--dia-ban', DB, '--buoc', 'ban_do', '--', 'xuat_ban_do.py', '--bo', 'sqh', '--dgn', 'kho:dau_vao/ban_do/sqh/DC81.dgn',
        '--ghi-de', '--doc-lai']
    assert kw['creationflags'] & 0x00000008 and (tmp_path / 'log' / 'dang_chay.pid').read_text(encoding='utf-8').startswith('4321\t')
    assert 'Đã khởi chạy ngầm (pid 4321)' in capsys.readouterr().out
    (tmp_path / 'log' / 'dang_chay.pid').unlink()
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'local')                              # chế độ máy: như trước, không đụng kho
    assert xuat_ban_do_ngam.main(['--bo', 'sqh']) == 0
    assert Path(goi[1][0][4]).name == 'xuat_ban_do.py' and goi[1][0][5:] == ['--bo', 'sqh']


def test_bo_chay_ghi_pid_cho_xuat_ban_do_ngam(mc):
    kho_cua(mc, KHO).ghi_bytes(f'{BD_DGN}/DC81.dgn', b'x')
    thay = []

    def chay(script, tham_so, vt, dia_ban):
        thay.append(vt.trang_thai().get('pid_bo_chay'))
        return 0
    assert chay_tren_kho.main(ARGV_BD, kho=kho_cua(mc, AN), chay=chay) == 0
    assert thay == [os.getpid()]


def test_ngam_dung_tren_kho_nhu_nut_huy(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    pid_file = tmp_path / 'dang_chay.pid'
    pid_file.write_text('1234\tlog\n', encoding='utf-8')
    monkeypatch.setattr(xuat_ban_do_ngam, 'PID_FILE', pid_file)
    monkeypatch.setattr(xuat_ban_do_ngam, '_dang_chay', lambda pid: True)
    tat, ms = [], []
    monkeypatch.setattr(xuat_ban_do_ngam.subprocess, 'run', lambda cmd, **kw: tat.append(cmd))
    from ban_do import doc_dgn
    monkeypatch.setattr(doc_dgn, 'tat_microstation_da_ghi', lambda d: ms.append(Path(d)) or 2)
    khac = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)                        # giao diện đang đọc bộ khác: không đụng
    khac.ghi_trang_thai(pha='chay', pid_bo_chay=999, pid_script=998, dia_ban=DB, tham_so=['--bo', 'tqh'])
    vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', pid_bo_chay=1234, pid_script=5678, dia_ban=DB, tham_so=['--bo', 'sqh', '--ghi-de'])
    assert xuat_ban_do_ngam.main(['--dung']) == 0                                    # đang đọc: chỉ tắt script + MicroStation
    assert tat == [['taskkill', '/PID', '5678', '/T', '/F']] and ms == [vt.cuc_bo(f'{DB}/ban_do/sqh')] and pid_file.exists()
    vt.ghi_trang_thai(pha='day')
    assert xuat_ban_do_ngam.main(['--dung']) == 0 and len(tat) == 1                  # đang đẩy tờ đã đọc: để làm nốt
    vt.ghi_trang_thai(pha='keo')
    assert xuat_ban_do_ngam.main(['--dung']) == 0                                    # chưa đọc: tắt cả bộ chạy
    assert tat[1:] == [['taskkill', '/PID', '1234', '/T', '/F']] and not pid_file.exists()
    out = capsys.readouterr().out
    assert 'đang đẩy các tờ đã đọc xong lên kho' in out and 'để nó làm nốt' in out and f'Vùng tạm {vt.job} còn lại' in out


# ---------------------------------------------------------------- Chấm điểm OCR trên kho (--buoc danh_gia -- danh_gia_ocr.py)
DG = f'{DB}/dot/p1'
ARGV_DG = ['--buoc', 'danh_gia', '--dot', 'p1', '--dia-ban', DB, '--', 'danh_gia_ocr.py', '--dot', 'p1']
BO_CHUAN_GIA = {'_nguon': 'giả', 'HS1': {'gcn': {'C': 'CS 01', 'D': '2020-01-02', 'T': '5', 'U': '12'},
                                         'nguoi': [{'I': '000000000001', 'H': 'Nguyễn Văn Thử', 'J': '', 'K': '', 'L': 'TDP Thử'}]}}


def ho_so_json(**sua):
    dong = {'_ma_ho_so': 'HS1', 'C': 'CS 01', 'D': '2020-01-02', 'T': '5', 'U': '12', 'H': 'Nguyễn Văn Thử', 'I': '000000000001',
            'L': 'TDP Thử', **sua}
    return json.dumps({'ma_ho_so': 'HS1', 'rows': [dong]}, ensure_ascii=False).encode()


def phien_da_ocr(mc, bo_chuan=True):
    """Phiên p1 đã OCR trên kho: JSON hồ sơ cạnh ảnh trang, PDF, dấu _xong.json; bộ chuẩn chuan/ do quản trị đưa lên, An chỉ được xem."""
    ky = kho_cua(mc, KHO)
    mc.chia_se(ky.dam_bao_diem_vao('chuan').id, AN, 'reader')
    if bo_chuan:
        ky.ghi_bytes(ke_hoach.BO_CHUAN, json.dumps(BO_CHUAN_GIA, ensure_ascii=False).encode())
    ky.ghi_bytes(f'{DG}/ho_so/HS1/HS1.json', ho_so_json())
    for ten in ('trang_1.png', 'HS1-GCN.pdf', '_xong.json'):
        ky.ghi_bytes(f'{DG}/ho_so/HS1/{ten}', b'x')
    ky.ghi_bytes(f'{DG}/manifest.json', b'{}')
    return ky


def test_ke_hoach_cham_diem():
    k = ke_hoach.lap('danh_gia', DB, 'p1', ['--dot', 'p1'])
    assert k.khoa == ke_hoach.lap(5, DB, 'p1').khoa == (f'{DB}:phien_p1_ocr',)              # phần OCR của phiên, như Bước 4 / 5
    assert k.keo == ('chuan/bo_chuan.json',) and k.keo_mau == ((f'{DG}/ho_so', '[!_]*.json'),)   # JSON hồ sơ, không ảnh trang
    assert k.day == (f'{DG}/danh_gia',) == k.goc_day and not k.keo_neu_co                     # chấm lại: ghi đè đúng file cũ
    k2 = ke_hoach.lap('danh_gia', DB, 'p1', ['--dot', 'p1', '--chuan', 'kho:dot/p1/bo_chuan_thu.json'])   # bộ chuẩn riêng: không kéo bộ chung
    assert k2.keo == () and k2.keo_mau == k.keo_mau and k2.day == k.day
    with pytest.raises(KhoLoi, match='mã phiên'):
        ke_hoach.lap('danh_gia', DB)
    for ts in (['--tao-chuan-tu-ra-soat', 'kho:dot/p1/ra_soat.xlsx'], ['--dot', 'p1', '--tao-chuan-tu-dot=p1']):
        with pytest.raises(KhoLoi, match='chưa chạy được trên kho'):                          # chuan/ chung cả kho, người làm chỉ xem
            ke_hoach.lap('danh_gia', DB, 'p1', ts)


def test_cham_diem_tren_kho_keo_json_va_bo_chuan_day_danh_gia(mc, capsys):
    """Chạy đúng scripts/danh_gia_ocr.py (tiến trình con) trong vùng tạm: chỉ JSON hồ sơ và bộ chuẩn của kho được kéo về (không ảnh
    trang, PDF, _xong.json, manifest); script đọc bộ chuẩn kéo về (config.BO_CHUAN_JSON theo gốc dữ liệu); danh_gia/<mã>.md lên kho.
    Chấm lại sau khi JSON đổi: ghi đè đúng file cũ, không thành bản xung đột."""
    ky = phien_da_ocr(mc)
    thay = []

    def chay(script, tham_so, vt, dia_ban):
        thay.append(sorted(vt.logic(p) for p in vt.data.rglob('*') if p.is_file()))
        return chay_tren_kho.chay_script(script, tham_so, vt, dia_ban)
    assert chay_tren_kho.main(ARGV_DG, kho=kho_cua(mc, AN), chay=chay) == 0
    assert thay[0] == [f'{DG}/ho_so/HS1/HS1.json', 'chuan/bo_chuan.json']
    out = capsys.readouterr().out
    assert 'Chạy danh_gia_ocr.py trên kho Drive' in out and f'Giữ khóa: {DB}:phien_p1_ocr' in out and 'Kéo về 2 file' in out
    assert '1 tạo' in out and 'Đã xóa vùng tạm' in out
    t = ky.thong_tin(f'{DG}/danh_gia/p1.md')
    assert '**Đúng 6/6 ô = 100.0%**' in ky.doc_bytes(t.duong_dan).decode('utf-8') and t.chu == AN
    ky.ghi_bytes(f'{DG}/ho_so/HS1/HS1.json', ho_so_json(C='CS 02'))                          # phân tích lại: C đọc sai
    assert chay_tren_kho.main(ARGV_DG, kho=kho_cua(mc, AN), chay=chay) == 0
    assert '1 cập nhật' in capsys.readouterr().out
    t2 = ky.thong_tin(f'{DG}/danh_gia/p1.md')
    md = ky.doc_bytes(t2.duong_dan).decode('utf-8')
    assert t2.id == t.id and '**Đúng 5/6 ô = 83.3%**' in md and '| HS1 | C | CS 01 | CS 02 |' in md
    assert [x.duong_dan for x in ky.liet_ke(f'{DG}/danh_gia')] == [f'{DG}/danh_gia/p1.md']     # không có bản xung đột
    assert vung_tam.con_sot() == [] and khoa.xem_khoa(kho_cua(mc, AN), f'{DB}:phien_p1_ocr') == []


def test_cham_diem_tren_kho_theo_bo_chuan_rieng(mc, capsys):
    """--chuan kho:<file trong địa bàn> (bộ chuẩn thử): kho không có chuan/bo_chuan.json vẫn chấm được, bộ chạy kéo file đó theo đối số kho:."""
    ky = phien_da_ocr(mc, bo_chuan=False)
    ky.ghi_bytes(f'{DG}/bo_chuan_thu.json', json.dumps(BO_CHUAN_GIA, ensure_ascii=False).encode())
    argv = ARGV_DG + ['--chuan', 'kho:dot/p1/bo_chuan_thu.json']
    assert chay_tren_kho.main(argv, kho=kho_cua(mc, AN), chay=chay_tren_kho.chay_script) == 0
    assert 'Kéo về 2 file' in capsys.readouterr().out                                      # JSON hồ sơ + bộ chuẩn riêng
    md = ky.doc_bytes(f'{DG}/danh_gia/p1.md').decode('utf-8')
    assert 'theo bộ chuẩn `bo_chuan_thu.json`' in md and '**Đúng 6/6 ô = 100.0%**' in md and vung_tam.con_sot() == []


def test_cham_diem_tren_kho_thieu_bo_chuan_va_tao_chuan_bi_tu_choi(mc, capsys):
    """Kho chưa có bộ chuẩn: dừng trước khi chạy script, không để lại vùng tạm hay khóa. Tạo bộ chuẩn qua bộ chạy: từ chối rõ ràng."""
    phien_da_ocr(mc, bo_chuan=False)
    goi = []
    assert chay_tren_kho.main(ARGV_DG, kho=kho_cua(mc, AN), chay=lambda *a: goi.append(a) or 0) == 1
    assert 'Không có trên kho: chuan/bo_chuan.json' in capsys.readouterr().out and goi == [] and vung_tam.con_sot() == []
    assert khoa.xem_khoa(kho_cua(mc, AN), f'{DB}:phien_p1_ocr') == []
    argv = ['--buoc', 'danh_gia', '--dia-ban', DB, '--', 'danh_gia_ocr.py', '--tao-chuan-tu-ra-soat', 'kho:dot/p1/ra_soat.xlsx']
    assert chay_tren_kho.main(argv, kho=kho_cua(mc, AN), chay=lambda *a: goi.append(a) or 0) == 1
    assert 'Tạo bộ chuẩn (--tao-chuan-tu-…) chưa chạy được trên kho' in capsys.readouterr().out and goi == []
    assert chay_tren_kho.main(['--buoc', 'danh_gia', '--dot', 'p1', '--', '5_export_ocr_report.py'], kho=kho_cua(mc, AN)) == 2
    assert 'phải là script của Chấm điểm OCR: danh_gia_ocr.py' in capsys.readouterr().out
