"""Rà soát C5a — KHÓA THUÊ (kho/khoa.py, chép từ hunter T3a): giai_phong_cua_may bỏ cả khóa còn hạn của job khác cùng máy (T3-102);
luồng nhịp tim chết im khi lỗi không phải KhoLoi (T3-103). Kèm CONTROL (xanh): con_giu trước khi đẩy, runner đăng ký atexit (T3-105).
Drive giả, không mạng, không time.sleep làm bằng chứng."""

import subprocess
import sys

import pytest

import chay_tren_kho
import config
from conftest import ROOT
from kho import khoa, vung_tam
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'


def kho_cua(mc, email, may='MAY01', viec=None):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=viec), cho_chi_muc=0)


@pytest.fixture
def mc(tmp_path, monkeypatch):
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T3')
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))   # không nhịp tim, không chờ
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    k = kho_cua(m, KHO)
    for p in (DB, '_he_thong'):
        fid = k.dam_bao_diem_vao(p).id
        m.chia_se(fid, AN, 'writer')
        m.chia_se(fid, BINH, 'writer')
    return m


@pytest.fixture
def tien_trinh_song():
    p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])
    yield p
    p.kill()
    p.wait()


# ---------------------------------------------------------------- T3-102: Giải phóng khóa của máy này bỏ khóa của job đang sống
def test_t3_102_giai_phong_cua_may_giu_lai_khoa_con_han_cua_job_dang_song(mc, tien_trinh_song):
    """T3-102 (A.xung_dot_luong#11; khoa.py:163-174 @6e7ed15, kho_ui.py:717 @6e7ed15). Bước 4 --tham-gia chạy ở terminal trên máy
    MAY01 (Gmail An) đang giữ khóa hồ sơ; trên giao diện cùng máy cùng Gmail (runner rỗi → nút không bị khóa) bấm "Giải phóng khóa
    của máy này". ĐÚNG mong đợi: khóa còn hạn của job còn PID sống (gj = job có vùng tạm pha 'chay', pid_script sống) không bị bỏ.
    SAI hiện tại: bỏ hết (không xét gx, gj) → Bình giành được → hai máy cùng OCR một hồ sơ."""
    vt = vung_tam.tao(4, 'p1', han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', dia_ban=DB, vai='nguoi', script='4_ocr_processor.py', tham_so=['--dot', 'p1', '--tham-gia'],
                      pid_script=tien_trinh_song.pid)
    cli = kho_cua(mc, AN, 'MAY01', viec=vt.job)
    k = khoa.gianh_khoa(cli, f'{DB}:phien_p1_hs_HS1', cho=0)
    assert k is not None and mc.files[k.id]['properties']['gj'] == vt.job
    giao_dien = kho_cua(mc, AN, 'MAY01', viec='giao_dien')
    so = khoa.giai_phong_cua_may(giao_dien)
    binh = khoa.gianh_khoa(kho_cua(mc, BINH, 'MAY02'), f'{DB}:phien_p1_hs_HS1', cho=0)
    assert khoa.con_giu(cli, k) and binh is None, (f'giải phóng {so} khóa — bỏ cả khóa còn hạn của job {vt.job} đang chạy '
                                                   f'(PID {tien_trinh_song.pid} sống); Bình giành được: {binh is not None}')


# ---------------------------------------------------------------- T3-103: luồng nhịp tim chỉ bắt KhoLoi
def test_t3_103_nhip_tim_chet_vi_loi_khong_phai_kholoi_phai_bat_co_mat(mc):
    """T3-103 (A.mau_rui_ro khoa.py:197-209 @6e7ed15). Luồng nhịp tim `except KhoLoi` thôi; gia_han → con_giu → _con_han →
    dr.gio_may_chu() ném ValueError (drive_rest.py:143 parsedate_to_datetime với header Date lạ) hay KeyError (thiếu header Date)
    → luồng chết im, self.mat vẫn False, khóa hết hạn sau 10 phút trong khi việc vẫn chạy. ĐÚNG mong đợi: người giữ phải biết
    (mat=True) hoặc luồng còn sống để gia hạn tiếp."""
    an = kho_cua(mc, AN)
    giu = khoa.GiuKhoa(an, f'{DB}:theo_doi', nhip=0.01, cho=0)
    giu.__enter__()
    try:
        def hong():
            raise ValueError('Date header lạ')                  # như parsedate_to_datetime(r.headers['Date']) ném ra
        an.dr.gio_may_chu = hong
        giu._luong.join(timeout=10)
        da_chet = not giu._luong.is_alive()
        del an.dr.gio_may_chu                                    # Drive bình thường lại
        mc.tien_gio(khoa.TTL + 1)                                # 10 phút sau: không ai gia hạn → khóa hết hạn thật
        con = khoa.con_giu(an, giu.khoa)
        assert da_chet and not con                               # tiền đề: luồng đã chết, khóa đã hết hạn
        assert giu.mat or giu._luong.is_alive(), ('luồng nhịp tim chết im lặng: mat=False trong khi khóa đã hết hạn — việc vẫn '
                                                   'chạy mà không biết mình mất khóa')
    finally:
        giu.__exit__(None, None, None)


# ---------------------------------------------------------------- CONTROL (rào chắn có thật — phải xanh)
def test_control_bo_chay_khong_day_khi_mat_khoa_trong_luc_chay(mc, capsys):
    """CONTROL (A.khoa 'GiuKhoa… con_giu là rào chắn'; chay_tren_kho.py:107-110 @6e7ed15): khóa hết hạn lúc script chạy (máy ngủ
    > 10 phút), Bình giành được → bộ chạy báo 'Mất khóa … KHÔNG đẩy', không ghi gì lên kho, vùng tạm giữ lại pha 'loi'."""
    ky = kho_cua(mc, KHO)
    ky.ghi_bytes(f'{DB}/dau_vao/excel/TDP X.xlsx', b'excel tdp')

    def chay(script, tham_so, vt, dia_ban):
        f = vt.cuc_bo(f'{dia_ban}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b'ket qua')
        mc.tien_gio(khoa.TTL + 1)                                                  # máy ngủ quá 10 phút
        assert khoa.gianh_khoa(kho_cua(mc, BINH, 'MAY02'), f'{DB}:phien_p1_excel', cho=0) is not None
        return 0
    argv = ['--buoc', '1', '--dot', 'p1', '--dia-ban', DB, '--', '1_process_land_data.py',
            '--moi', 'kho:dau_vao/excel/TDP X.xlsx', '--dot', 'p1']
    assert chay_tren_kho.main(argv, kho=kho_cua(mc, AN), chay=chay) == 1
    out = capsys.readouterr().out
    assert 'Mất khóa' in out and 'KHÔNG đẩy' in out
    assert ky.thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') is None
    assert [v.trang_thai()['pha'] for v in vung_tam.con_sot()] == ['loi']


def test_control_runner_dang_ky_atexit_dung_viec_khi_dong_app(monkeypatch, tmp_path):
    """CONTROL (A.xung_dot_luong#24; ui/core/runner.py:38): JobRunner đăng ký stop với atexit → đóng chay_giao_dien.bat bình thường
    thì tiến trình con bị dừng; khóa còn lại tự hết hạn (10 phút) và bộ chạy dọn khóa hết hạn của mình ở lần sau
    (test_chay_tren_kho::test_bo_chay_don_khoa_het_han_cua_minh_khi_bat_dau); vùng tạm giữ lại để Đẩy tiếp."""
    sys.path.insert(0, str(ROOT / 'ui'))
    from core import runner as R
    dang_ky = []
    monkeypatch.setattr(R.atexit, 'register', lambda f, *a, **kw: dang_ky.append(f))
    r = R.JobRunner(log_dir=tmp_path)
    assert dang_ky == [r.stop]
