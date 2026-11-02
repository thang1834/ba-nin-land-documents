"""Rà soát — kho chung Google Drive / Sheets: khóa thuê, vùng tạm, bộ chạy, dung lượng (chặn ≥ 95 %), điều phối nhiều máy, bảng TRANG_THAI, việc nền, bảng Sheets khi hai bên cùng ghi, phiên bản Drive tự tăng, tạo-đua, ghi qua tên tạm, tải file lên.

Gộp ngày 02/11/2026 từ 16 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c5a_khoa.py
- test_rs_c5a_vung_tam.py
- test_rs_c5a_bo_chay.py
- test_rs_c2rv_dung_luong.py
- test_rs_c5a_dung_luong_giao_dien.py
- test_rs_c5f_kho_day_tai_len.py
- test_rs_c5f_kho_day_tham_gia.py
- test_rs_c5a_dieu_phoi.py
- test_rs_c5a_giao_dien_dieu_phoi.py
- test_rs_c5a_trang_thai.py
- test_rs_c5a_viec_nen.py
- test_rs_c5a_bang.py
- test_rs_c5a_phien_ban_tu_tang.py
- test_rs_c5a_tao_dua.py
- test_rs_c5b_ghi_tam.py
- test_rs_c5b_tai_len.py"""

import functools
import gc
import glob
import inspect
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import chay_tren_kho
import config
import kho
import openpyxl
import pytest
from kho import bang as B, chia_se, dieu_phoi, dinh_danh as dd, dong_bo, dung_luong, kho as kho_mod, khoa, kiem_tra, so_huu, trang_thai, vung_tam, yeu_cau
from kho.bang import BangRef
from kho.bang_gia import MayChuSheets, SheetsGia
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.kieu import CONG_THUC, Cot, NGUOI as NGUOI_C5A_BANG
from kho.loi import KhoDangGiu, KhoKhongCoQuyen, KhoLoi, KhoMatKetNoi
from ocr import ingest, review

from conftest import load_script, ROOT, SCRIPTS
from test_dieu_phoi import _im, _tiep_nhan, NGUOI, ocr_gia, P, PH
from test_giao_dien_kho import _RunnerGia, BO_FILE
from test_so_theo_doi_kho import nguon, SO
import test_dieu_phoi
import test_giao_dien_kho

sys.path.insert(0, str(ROOT / 'ui'))

from core import commands, kho_ui, ra_soat  # noqa: E402

try:
    from streamlit.testing.v1 import AppTest  # noqa: E402
except ImportError:      # thiếu streamlit.testing: chỉ bỏ qua các lớp cần AppTest (trước 02/11/2026 là importorskip cả file)
    AppTest = None
CAN_APPTEST = pytest.mark.skipif(AppTest is None, reason='cần streamlit.testing.v1')


# ======================================================================== từ test_rs_c5a_khoa.py
KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'


def kho_cua(mc, email, may='MAY01', viec=None):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=viec), cho_chi_muc=0)


class TestC5aKhoa:
    """Rà soát C5a — KHÓA THUÊ (kho/khoa.py, chép từ hunter T3a): giai_phong_cua_may bỏ cả khóa còn hạn của job khác cùng máy (T3-102);
    luồng nhịp tim chết im khi lỗi không phải KhoLoi (T3-103). Kèm CONTROL (xanh): con_giu trước khi đẩy, runner đăng ký atexit (T3-105).
    Drive giả, không mạng, không time.sleep làm bằng chứng."""

    @pytest.fixture
    def mc(self, tmp_path, monkeypatch):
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
    def tien_trinh_song(self):
        p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])
        yield p
        p.kill()
        p.wait()

    # ---------------------------------------------------------------- T3-102: Giải phóng khóa của máy này bỏ khóa của job đang sống
    def test_t3_102_giai_phong_cua_may_giu_lai_khoa_con_han_cua_job_dang_song(self, mc, tien_trinh_song):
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
    def test_t3_103_nhip_tim_chet_vi_loi_khong_phai_kholoi_phai_bat_co_mat(self, mc):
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
    def test_control_bo_chay_khong_day_khi_mat_khoa_trong_luc_chay(self, mc, capsys):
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

    def test_control_runner_dang_ky_atexit_dung_viec_khi_dong_app(self, monkeypatch, tmp_path):
        """CONTROL (A.xung_dot_luong#24; ui/core/runner.py:38): JobRunner đăng ký stop với atexit → đóng chay_giao_dien.bat bình thường
        thì tiến trình con bị dừng; khóa còn lại tự hết hạn (10 phút) và bộ chạy dọn khóa hết hạn của mình ở lần sau
        (test_chay_tren_kho::test_bo_chay_don_khoa_het_han_cua_minh_khi_bat_dau); vùng tạm giữ lại để Đẩy tiếp."""
        sys.path.insert(0, str(ROOT / 'ui'))
        from core import runner as R
        dang_ky = []
        monkeypatch.setattr(R.atexit, 'register', lambda f, *a, **kw: dang_ky.append(f))
        r = R.JobRunner(log_dir=tmp_path)
        assert dang_ky == [r.stop]


# ======================================================================== từ test_rs_c5a_vung_tam.py
def _pid_chet():
    p = subprocess.Popen([sys.executable, '-c', 'pass'])
    p.wait()
    return p.pid


def _job_dang_chay(buoc, ma_phien, script, tham_so, pid):
    vt = vung_tam.tao(buoc, ma_phien, han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', dia_ban=DB, vai='nguoi', script=script, tham_so=tham_so, pid_script=pid)
    return vt


def _lui_gio_trang_thai(vt, giay):
    """trang_thai.json như được ghi từ `giay` giây trước (PID ghi lúc đó)."""
    import os
    import time
    p = vt.goc / '_kho' / 'trang_thai.json'
    t = time.time() - giay
    os.utime(p, (t, t))


class TestC5aVungTam:
    """Rà soát C5a — VÙNG TẠM (chép từ hunter T3a, T4b): `chay_tren_kho.py --tiep-tuc` (= nút ⬆ Đẩy tiếp lên kho) đụng vào job chạy ngoài
    runner (CLI, --tham-gia ở terminal) — T3-101, T4-210; khóa của job vừa bị Dừng chặn chính Đẩy tiếp — T3-105. Drive giả, không mạng,
    không time.sleep làm bằng chứng."""

    kg = staticmethod(test_giao_dien_kho.kg)

    @pytest.fixture
    def mc(self, tmp_path, monkeypatch):
        """Drive giả: địa bàn t/p + _he_thong chia (sửa) cho An và Bình; vùng tạm dưới tmp_path; GiuKhoa không nhịp tim, không chờ."""
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setenv('GTDD_MAY', 'MAY_T3')
        monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
        monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
        m = MayChuGia(KHO)
        m.goc = m.tao_goc()
        k = kho_cua(m, KHO)
        for p in (DB, '_he_thong'):
            fid = k.dam_bao_diem_vao(p).id
            m.chia_se(fid, AN, 'writer')
            m.chia_se(fid, BINH, 'writer')
        return m

    @pytest.fixture
    def tien_trinh_song(self):
        """Tiến trình con còn sống suốt test — thay cho script bước đang chạy ngoài runner (PID ghi ở pid_script của vùng tạm)."""
        p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])
        yield p
        p.kill()
        p.wait()

    # ---------------------------------------------------------------- T3-101: --tiep-tuc đụng job đang sống
    def test_t3_101a_tiep_tuc_khong_xoa_vung_tam_cua_job_dang_song_buoc_khong_khoa(self, mc, tien_trinh_song, capsys):
        """T3-101 (A.xung_dot_luong#10; vung_tam.py:129-135, chay_tren_kho.py:251-277,294-306 @6e7ed15). Bước 4 --tham-gia chạy ở
        terminal (kế hoạch không khóa, không đẩy) đang OCR trong vùng tạm; trên giao diện cùng máy bấm ⬆ Đẩy tiếp lên kho
        (= chay_tren_kho.py --tiep-tuc; nút chỉ bị khóa theo runner nên vẫn bấm được). ĐÚNG mong đợi: job còn PID sống (pid_script)
        thì bỏ qua / từ chối, vùng tạm còn nguyên. SAI hiện tại: đẩy rỗng, kiểm, rồi xóa cả vùng tạm đang OCR."""
        vt = _job_dang_chay(4, 'p1', '4_ocr_processor.py', ['--dot', 'p1', '--tham-gia'], tien_trinh_song.pid)
        f = vt.cuc_bo(f'{DB}/dot/p1/ho_so/HS1/HS1.json')
        f.parent.mkdir(parents=True)
        f.write_bytes(b'{"dang": "ocr"}')
        ma = chay_tren_kho.main(['--tiep-tuc'], kho=kho_cua(mc, AN))
        out = capsys.readouterr().out
        assert tien_trinh_song.poll() is None                                   # script vẫn đang chạy
        assert vt.goc.exists() and f.exists(), (f'vùng tạm của job đang sống (PID {tien_trinh_song.pid}) bị xóa — '
                                                f'mã thoát {ma}; log:\n{out}')
        assert [v.job for v in vung_tam.con_sot()] == [vt.job]

    def test_t3_101b_tiep_tuc_khong_de_trang_thai_cua_job_dang_song_buoc_co_khoa(self, mc, tien_trinh_song, capsys):
        """T3-101 (A.xung_dot_luong#10; chay_tren_kho.py:181-193 @6e7ed15). Bước 1 chạy bằng CLI (ngoài runner) đang ở pha 'chay' và
        còn giữ khóa phiên; --tiep-tuc trên cùng máy gặp KhoDangGiu → _xu_ly_loi ghi pha='loi' + câu lỗi vào trang_thai.json CỦA JOB
        ĐANG SỐNG (đọc-sửa-ghi không khóa, đua với ghi_trang_thai của job đó). ĐÚNG mong đợi: không đụng vào job còn PID sống."""
        vt = _job_dang_chay(1, 'p1', '1_process_land_data.py', ['--moi', 'x.xlsx', '--dot', 'p1'], tien_trinh_song.pid)
        cli = kho_cua(mc, AN, viec=vt.job)
        k = khoa.gianh_khoa(cli, f'{DB}:phien_p1_excel', cho=0)
        assert k is not None
        ma = chay_tren_kho.main(['--tiep-tuc', vt.job], kho=kho_cua(mc, AN))
        out = capsys.readouterr().out
        st = vt.trang_thai()
        assert khoa.con_giu(cli, k)                                              # khóa của job sống vẫn còn (không bị đụng)
        assert st.get('pha') == 'chay' and 'loi' not in st, (f'trang_thai.json của job đang sống bị ghi đè: pha={st.get("pha")!r}, '
                                                              f'loi={st.get("loi")!r} (mã {ma});\n{out}')

    # ---------------------------------------------------------------- T3-105: Đẩy tiếp sau khi Dừng bị chính khóa của job chết chặn
    def test_t3_105_day_tiep_sau_khi_dung_bi_chinh_khoa_cua_job_chet_chan(self, mc, capsys):
        """T3-105 (láng giềng A.xung_dot_luong#24/#26; chay_tren_kho.py:196-207,271-272 @6e7ed15). Bấm Dừng (taskkill /T /F) lúc bộ chạy
        đang đẩy: GiuKhoa.__exit__ không chạy, khóa của chính job đó còn hạn tới 10 phút; _mo chỉ dọn khóa HẾT HẠN. Thanh bên hiện
        "1 lần chạy chưa đẩy xong" + nút ⬆ Đẩy tiếp → --tiep-tuc giành lại đúng khóa đó → KhoDangGiu 'Đang có người giữ…: an@gmail.com
        (MAY01…)' — chính mình. ĐÚNG mong đợi: khóa mang gj = job này (cùng máy, cùng Gmail, job đã chết) được nhận lại / bỏ rồi đẩy
        tiếp xong (mã 0, kết quả lên kho, vùng tạm xóa)."""
        vt = vung_tam.tao(1, 'p1', han_che_quyen=False)
        vt.ghi_trang_thai(pha='day', dia_ban=DB, vai='nguoi', script='1_process_land_data.py', tham_so=['--dot', 'p1'], ma_thoat=0,
                          pid_script=_pid_chet())
        f = vt.cuc_bo(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
        f.parent.mkdir(parents=True)
        f.write_bytes(b'ket qua')
        chet = kho_cua(mc, AN, viec=vt.job)
        assert khoa.gianh_khoa(chet, f'{DB}:phien_p1_excel', cho=0) is not None     # khóa còn hạn của job vừa bị Dừng
        ma = chay_tren_kho.main(['--tiep-tuc'], kho=kho_cua(mc, AN))
        out = capsys.readouterr().out
        assert ma == 0 and not vt.goc.exists(), f'Đẩy tiếp thất bại vì khóa của chính job đã chết (mã {ma}):\n{out}'
        assert kho_cua(mc, KHO).thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') is not None

    # ---------------------------------------------------------------- T4-210: con_sot() trả cả job đang sống
    def test_t4_210_con_sot_tra_ca_job_dang_song(self, kg, tien_trinh_song):
        """T4-210 (bản hunter T4b, sửa tiền đề). Vùng tạm pha 'chay' với pid_script ĐANG SỐNG (Bước 4 --tham-gia ở terminal) không phải
        'dở dang': thanh bên (kho_ui.tom_tat → 'N lần chạy trên máy này chưa đẩy xong' + nút ⬆ Đẩy tiếp) phải bỏ qua job sống. Bản hunter
        đòi chính con_sot() bỏ job sống — sai tiền đề: nút Hủy đọc bản đồ (5_ban_do._huy_doc_kho) và giai_phong_cua_may cần con_sot() thấy
        job sống, nên con_sot() giữ nguyên, lọc ở thanh bên (VungTam.dang_song)."""
        from test_giao_dien_kho import THANH_BEN, AppTest
        from core import kho_ui
        song = _job_dang_chay(4, 'p1', '4_ocr_processor.py', ['--dot', 'p1', '--tham-gia'], tien_trinh_song.pid)
        do_dang = vung_tam.tao(1, 'p2', han_che_quyen=False)
        do_dang.ghi_trang_thai(pha='loi', dia_ban=DB, vai='nguoi', pid_script=_pid_chet())
        assert song.dang_song() and not do_dang.dang_song()
        assert sorted(v.job for v in vung_tam.con_sot()) == sorted([song.job, do_dang.job])     # Hủy / giải phóng khóa vẫn thấy job sống
        assert [v.job for v in kho_ui.tom_tat()['vung_tam']] == [do_dang.job], 'thanh bên đếm cả vùng tạm của job đang chạy'
        at = AppTest.from_string(THANH_BEN, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert any('1 lần chạy trên máy này chưa đẩy xong' in w.value for w in at.warning), [w.value for w in at.warning]

    def test_t4_210_chi_job_song_thi_thanh_ben_khong_bao(self, kg, tien_trinh_song):
        """T4-210: chỉ có job đang sống (Bước 4 --tham-gia ở terminal) → thanh bên không báo 'chưa đẩy xong', không có nút ⬆ Đẩy tiếp."""
        from test_giao_dien_kho import THANH_BEN, AppTest
        _job_dang_chay(4, 'p1', '4_ocr_processor.py', ['--dot', 'p1', '--tham-gia'], tien_trinh_song.pid)
        at = AppTest.from_string(THANH_BEN, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert not [w.value for w in at.warning if 'chưa đẩy xong' in w.value] and not [b for b in at.button if b.key == 'kho_tiep_tuc']

    def test_t4_210_vung_tam_biet_job_dang_song(self, tmp_path, monkeypatch):
        """T4-210 / T3-101: VungTam.dang_song() — PID bộ chạy (pid_bo_chay, ghi lúc tạo) hoặc PID script (pid_script) còn là tiến trình
        python đang chạy; PID đã chết thì không; bộ chạy hiện tại (cùng tiến trình) không tính là job khác đang sống."""
        import os
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
        vt = vung_tam.tao('4', ma_phien='p1', han_che_quyen=False)
        assert vt.trang_thai()['pid_bo_chay'] == os.getpid() and not vt.dang_song()
        vt.ghi_trang_thai(pha='chay', pid_script=_pid_chet())
        assert not vt.dang_song()
        vt.ghi_trang_thai(pid_script=os.getpid())
        assert vt.dang_song()

    def test_rv3_pid_script_cap_lai_cho_python_khac_sau_mat_dien_khong_coi_la_dang_chay(self, tmp_path, monkeypatch, tien_trinh_song):
        """RV-3 (rà soát vung_tam.dang_song): mất điện khi Bước 4 đang ở pha 'chay' (pid_script=P ghi một giờ trước). Khởi động lại máy,
        Windows cấp đúng PID P cho một python khác (máy chủ Streamlit, job runner…) → trước khi sửa dang_song() thấy 'P còn là python' nên
        coi job còn sống mãi: '⬆ Đẩy tiếp lên kho' báo 'đang chạy ở tiến trình khác… chờ nó xong', 'Giải phóng khóa của máy này' giữ khóa.
        MONG ĐỢI: tiến trình mang PID ra đời SAU lúc ghi PID là PID tái dùng — coi như đã chết."""
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
        vt = vung_tam.tao('4', ma_phien='p1', han_che_quyen=False)
        vt.ghi_trang_thai(pha='chay', pid_script=tien_trinh_song.pid, dia_ban=DB)
        _lui_gio_trang_thai(vt, 3600)
        assert not vt.dang_song(), f'PID {tien_trinh_song.pid} (python tạo sau lúc ghi PID một giờ) bị coi là job còn chạy'

    def test_rv3_bo_chay_moi_mang_dung_pid_script_cu_khong_coi_la_dang_chay(self, tmp_path, monkeypatch):
        """RV-3 (trường hợp hẹp): bộ chạy --tiep-tuc mới được cấp đúng PID của script cũ — trước khi sửa _pid_song trả True ngay ở nhánh
        pid == os.getpid(). MONG ĐỢI: tiến trình hiện tại ra đời sau lúc ghi pid_script → không tính là job đang sống."""
        import os
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
        vt = vung_tam.tao('4', ma_phien='p1', han_che_quyen=False)
        vt.ghi_trang_thai(pha='chay', pid_script=os.getpid(), dia_ban=DB)
        _lui_gio_trang_thai(vt, 30 * 86400)                     # ghi PID từ trước khi tiến trình pytest này ra đời
        assert not vt.dang_song()

    def test_control_rv3_pid_script_ghi_sau_khi_tien_trinh_ra_doi_van_song(self, tmp_path, monkeypatch, tien_trinh_song):
        """CONTROL: script chạy ngoài runner (PID ghi sau khi tiến trình ra đời, như chay_tren_kho._chay_script) → vẫn là job đang sống."""
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
        vt = vung_tam.tao('4', ma_phien='p1', han_che_quyen=False)
        vt.ghi_trang_thai(pha='chay', pid_script=tien_trinh_song.pid, dia_ban=DB)
        assert vt.dang_song()


# ======================================================================== từ test_rs_c5a_bo_chay.py
ARGV1 = ['--buoc', '1', '--dot', 'p1', '--dia-ban', DB, '--', '1_process_land_data.py',
         '--moi', 'kho:dau_vao/excel/TDP X.xlsx', '--dot', 'p1']


def chay_buoc1(script, tham_so, vt, dia_ban):
    f = vt.cuc_bo(f'{dia_ban}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b'phan loai')
    return 0


class TestC5aBoChay:
    """Rà soát C5a — BỘ CHẠY (chép từ hunter T3a): kho ≥ 95 % dung lượng thì bộ chạy CHẶN đẩy (quyết định người dùng 29/10 — T3-106):
    báo 'Kho gần đầy', giữ vùng tạm, Đẩy tiếp sau khi quản trị dọn. CONTROL: ngưỡng báo 80 % / 95 %. Drive giả, không mạng."""

    @pytest.fixture
    def mc(self, tmp_path, monkeypatch):
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setenv('GTDD_MAY', 'MAY_T3')
        monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
        monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
        m = MayChuGia(KHO)
        m.goc = m.tao_goc()
        k = kho_cua(m, KHO)
        for p in (DB, '_he_thong'):
            fid = k.dam_bao_diem_vao(p).id
            m.chia_se(fid, AN, 'writer')
            m.chia_se(fid, BINH, 'writer')
        k.ghi_bytes(f'{DB}/dau_vao/excel/TDP X.xlsx', b'excel tdp')
        return m

    # ---------------------------------------------------------------- T3-106: kho ≥ 95 % chỉ báo, bộ chạy vẫn đẩy
    def test_t3_106_kho_tu_95_phan_tram_bo_chay_phai_chan_day(self, mc, capsys):
        """T3-106 (A.mau_rui_ro dung_luong.py:12,53-62; chay_tren_kho.py:104-139 @6e7ed15). Tài liệu hứa kho ≥ 95 % 'chặn đẩy thêm'
        (HUONG_DAN_SU_DUNG.md:72,492; docs/kho-drive.md:120,465; ui/core/huong_dan.py:89,449) và hằng số tên NGUONG_CHAN 'chặn đẩy thêm'.
        Máy quản trị đã ghi _he_thong/dung_luong.json = 96 %, mọi máy đọc ra mức ✗. ĐÚNG theo tài liệu: bộ chạy không đẩy, báo 'Kho gần
        đầy', giữ vùng tạm để Đẩy tiếp sau khi quản trị dọn. SAI hiện tại: đẩy bình thường, mã 0 (không nơi nào gọi danh_gia_kho trong
        bộ chạy)."""
        ky = kho_cua(mc, KHO)
        gb = 1024 ** 3
        dung_luong.ghi_ban_ghi_kho(ky, dung_luong.DungLuong(email=KHO, gioi_han=100 * gb, da_dung=96 * gb, trong_drive=96 * gb,
                                                           thung_rac=0))
        muc, cau = dung_luong.danh_gia_kho(dung_luong.doc_ban_ghi_kho(kho_cua(mc, AN)))
        assert muc == dung_luong.ERR and 'Kho gần đầy' in cau            # tiền đề: máy An đọc ra mức 'chặn'
        ma = chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1)
        out = capsys.readouterr().out
        da_day = ky.thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') is not None
        assert ma != 0 and 'Kho gần đầy' in out and not da_day, f'kho 96 % mà bộ chạy vẫn đẩy (mã {ma}, đã lên kho: {da_day}):\n{out}'

    def test_control_danh_gia_kho_bao_vang_tu_80_do_tu_95(self, mc):
        """CONTROL (dung_luong.py:53-62): hàm đánh giá trả đúng mức; thanh bên (kho_ui.py:724-726) và Bước 0 (kiem_tra.py:130) hiện câu
        này — phần 'báo' có thật, chỉ phần 'chặn' là chưa (T3-106)."""
        gb = 1024 ** 3
        dl = lambda pt: dung_luong.DungLuong(email=KHO, gioi_han=100 * gb, da_dung=pt * gb, trong_drive=pt * gb, thung_rac=0)   # noqa: E731
        assert dung_luong.danh_gia_kho(dl(79))[0] == dung_luong.OK
        assert dung_luong.danh_gia_kho(dl(80))[0] == dung_luong.WARN
        assert dung_luong.danh_gia_kho(dl(95))[0] == dung_luong.ERR
        assert dung_luong.danh_gia_kho(dl(90), them=5 * gb)[0] == dung_luong.ERR     # tính cả phần sắp đẩy

    def test_t3_106_day_tiep_sau_khi_quan_tri_don(self, mc, capsys):
        """T3-106 (chốt người dùng): bị chặn vì kho ≥ 95 % thì vùng tạm giữ lại; quản trị dọn xong (bản ghi dung lượng mới < 95 %) bấm
        ⬆ Đẩy tiếp (--tiep-tuc) → đẩy, kiểm, xóa vùng tạm, mã 0."""
        ky = kho_cua(mc, KHO)
        gb = 1024 ** 3
        dl = lambda pt: dung_luong.DungLuong(email=KHO, gioi_han=100 * gb, da_dung=pt * gb, trong_drive=pt * gb, thung_rac=0)   # noqa: E731
        dung_luong.ghi_ban_ghi_kho(ky, dl(96))
        assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1) == 1
        con = vung_tam.con_sot()
        assert [v.trang_thai()['pha'] for v in con] == ['loi'] and 'Kho gần đầy' in capsys.readouterr().out
        dung_luong.ghi_ban_ghi_kho(ky, dl(60))                                         # quản trị dọn _cu_* / thùng rác
        assert chay_tren_kho.main(['--tiep-tuc'], kho=kho_cua(mc, AN)) == 0
        assert vung_tam.con_sot() == [] and ky.doc_bytes(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') == b'phan loai'

    def test_t3_106_ban_ghi_cu_khong_chan(self, mc, capsys, monkeypatch):
        """T3-106: bản ghi dung lượng cũ quá 1 giờ (việc nền máy quản trị dừng) không đủ căn cứ để chặn — bộ chạy vẫn đẩy (Bước 0 và thanh
        bên đã báo việc nền không cập nhật)."""
        ky = kho_cua(mc, KHO)
        gb = 1024 ** 3
        dung_luong.ghi_ban_ghi_kho(ky, dung_luong.DungLuong(email=KHO, gioi_han=100 * gb, da_dung=96 * gb, trong_drive=96 * gb, thung_rac=0))
        monkeypatch.setattr(dung_luong, 'ban_ghi_cu', lambda dl, bay_gio=None: True)
        assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1) == 0
        assert ky.thong_tin(f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx') is not None


# ======================================================================== từ test_rs_c2rv_dung_luong.py
GB = 1024 ** 3
KQ = f'{DB}/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'


def _ban_ghi(**doi):
    d = {'email': KHO, 'gioi_han': 100 * GB, 'da_dung': 50 * GB, 'trong_drive': 40 * GB, 'thung_rac': 0,
         'luc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
    d.update(doi)
    return json.dumps(d).encode()


LA = {
    'them_truong': lambda: _ban_ghi(con_trong=50 * GB),                       # máy quản trị chạy mã mới hơn
    'json_hong': lambda: b'{"email": "kho.gtdd@gmail.com", "gioi_han": 10',     # sửa tay trên Drive / file cụt
    'luc_khac_dang': lambda: _ban_ghi(luc='2026-10-29 08:00:00'),              # giờ không đúng dạng ...Z
    'kieu_sai': lambda: _ban_ghi(gioi_han='100'),                              # số ghi thành chuỗi khi sửa tay
}


HONG = ('json_hong', 'luc_khac_dang', 'kieu_sai')


class TestC2rvDungLuong:
    """Rà soát C2 (sửa sau review, RV-1 của T7-102): bản ghi _he_thong/dung_luong.json lạ dạng không chỉ làm vỡ thanh bên mà cả bộ chạy
    kho (chay_tren_kho._kiem_dung_luong, gọi ở mọi lần chạy bước và ở ⬆ Đẩy tiếp) và Bước 0 (kho/kiem_tra._dung_luong_kho) — hai nơi chỉ
    bắt KhoLoi. ĐÚNG mong đợi: dung_luong.doc_ban_ghi_kho bỏ trường lạ (máy quản trị chạy mã mới hơn thêm trường), bản ghi không đọc được
    (JSON cụt, thiếu trường / sai kiểu, 'luc' khác dạng) → dung_luong.BanGhiHong (một KhoLoi); bộ chạy không chặn đẩy, Bước 0 báo ⚠.
    Drive giả (MayChuGia), không mạng."""

    mc = TestC5aBoChay.mc

    @pytest.mark.parametrize('ten', list(LA))
    def test_rv1_bo_chay_ban_ghi_dung_luong_la_van_day(self, mc, capsys, ten):
        """Bước 1 chế độ kho chạy xong, tới _day_va_kiem → _kiem_dung_luong: trước bản sửa TypeError / ValueError lọt khỏi main(),
        kết quả kẹt trong vùng tạm. Kho mới dùng 50 % nên phải đẩy bình thường, mã 0."""
        kho_cua(mc, KHO).ghi_bytes(dung_luong.BAN_GHI_KHO, LA[ten]())
        ma = chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1)
        out = capsys.readouterr().out
        assert ma == 0 and kho_cua(mc, KHO).thong_tin(KQ) is not None, f'[{ten}] mã {ma}:\n{out}'
        assert vung_tam.con_sot() == []

    @pytest.mark.parametrize('ten', list(LA))
    def test_rv1_day_tiep_ban_ghi_dung_luong_la_van_day(self, mc, capsys, ten):
        """Bị chặn vì kho 96 % (vùng tạm giữ lại), rồi bản ghi thành lạ dạng → bấm ⬆ Đẩy tiếp lên kho (--tiep-tuc) phải đẩy được."""
        ky = kho_cua(mc, KHO)
        dung_luong.ghi_ban_ghi_kho(ky, dung_luong.DungLuong(email=KHO, gioi_han=100 * GB, da_dung=96 * GB, trong_drive=96 * GB,
                                                           thung_rac=0))
        assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1) == 1
        ky.ghi_bytes(dung_luong.BAN_GHI_KHO, LA[ten]())
        ma = chay_tren_kho.main(['--tiep-tuc'], kho=kho_cua(mc, AN))
        out = capsys.readouterr().out
        assert ma == 0 and vung_tam.con_sot() == [] and ky.doc_bytes(KQ) == b'phan loai', f'[{ten}] mã {ma}:\n{out}'

    @pytest.mark.parametrize('ten', HONG)
    def test_rv1_buoc0_ban_ghi_dung_luong_khong_doc_duoc_bao_vang(self, mc, ten):
        """Bước 0 mục [0]: trước bản sửa _dung_luong_kho ném TypeError / ValueError (kiem_kho chỉ bắt KhoLoi / ImportError) → traceback.
        ĐÚNG: một dòng ⚠ nói bản ghi không đọc được, báo quản trị."""
        kho_cua(mc, KHO).ghi_bytes(dung_luong.BAN_GHI_KHO, LA[ten]())
        dong = []
        kiem_tra._dung_luong_kho(lambda lv, msg: dong.append((lv, msg)), kho_cua(mc, AN), None)
        assert [lv for lv, _ in dong] == [kiem_tra.WARN] and 'không đọc được' in dong[0][1] and 'quản trị' in dong[0][1], dong

    def test_rv1_ban_ghi_them_truong_doc_duoc_va_van_chan_tu_95(self, mc, capsys):
        """Trường lạ (mã mới hơn của máy quản trị) bị bỏ qua: số liệu vẫn dùng được — Bước 0 báo dung lượng, bộ chạy vẫn chặn khi ≥ 95 %."""
        ky = kho_cua(mc, KHO)
        ky.ghi_bytes(dung_luong.BAN_GHI_KHO, _ban_ghi(da_dung=96 * GB, con_trong=4 * GB))
        dl = dung_luong.doc_ban_ghi_kho(kho_cua(mc, AN))
        assert (dl.gioi_han, dl.da_dung) == (100 * GB, 96 * GB) and not dung_luong.ban_ghi_cu(dl)
        dong = []
        kiem_tra._dung_luong_kho(lambda lv, msg: dong.append((lv, msg)), kho_cua(mc, AN), None)
        assert dong and dong[0][0] == kiem_tra.ERR and 'Kho gần đầy' in dong[0][1], dong
        assert chay_tren_kho.main(ARGV1, kho=kho_cua(mc, AN), chay=chay_buoc1) == 1
        assert 'Kho gần đầy' in capsys.readouterr().out and ky.thong_tin(KQ) is None


# ======================================================================== từ test_rs_c5a_dung_luong_giao_dien.py
@CAN_APPTEST
class TestC5aDungLuongGiaoDien:
    """Rà soát C5a (T3-106 phần giao diện = T7-203 của hunter T7b): kho ≥ 95 % → khung 'Sẵn sàng?' của trang Chạy bước có dòng ❌ về dung
    lượng kho (quyết định người dùng 29/10: chặn thật — bộ chạy không đẩy, Sẵn sàng? đỏ). Drive giả + Sheets giả, AppTest."""

    kg = staticmethod(test_giao_dien_kho.kg)

    def test_t7_202_kho_96_phan_tram_san_sang_khong_bao_va_nut_chay_van_mo(self, kg):
        """T3-106 / T7-203 (bản hunter): kho 96 % (bản ghi máy quản trị còn mới) → thanh bên báo đỏ; ĐÚNG mong đợi: khung 'Sẵn sàng?' của
        trang Chạy bước Excel có dòng ❌ về dung lượng kho (hoặc nút ▶ Chạy tắt)."""
        kho_ui.tai_len_excel([('TDP A.xlsx', b'x')])
        dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=96, trong_drive=96, thung_rac=0))
        kho_ui.lam_moi()
        assert dung_luong.danh_gia_kho(kho_ui.tom_tat()['kho'])[0] == dung_luong.ERR          # thanh bên: 'Kho gần đầy (96%) …'
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        san_sang = [m.value for m in at.markdown if m.value.startswith(('✅', '❌'))]
        chay = [x for x in at.button if x.label == '▶ Chạy']
        assert chay and san_sang
        assert any(v.startswith('❌') and 'Kho' in v and '%' in v for v in san_sang) or chay[0].disabled, (
            f'kho 96 %: Sẵn sàng? = {san_sang}; ▶ Chạy disabled = {chay[0].disabled}')

    def test_t3_106_san_sang_khong_them_dong_khi_kho_con_cho(self, kg):
        """T3-106: kho dưới 95 % (hoặc chưa có bản ghi) → 'Sẵn sàng?' không thêm dòng dung lượng; bản ghi cũ (việc nền dừng) cũng không
        chặn — thanh bên đã báo."""
        kho_ui.lam_moi()
        assert not any('Kho gần đầy' in m for _, m in commands.readiness(1))
        dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=85, trong_drive=85, thung_rac=0))
        kho_ui.lam_moi()
        assert not any(not ok and 'Kho' in m and '%' in m for ok, m in commands.readiness(1))


# ======================================================================== từ test_rs_c5f_kho_day_tai_len.py
CHAN = 'KHÔNG đẩy (kho từ 95%)'


def _ban_ghi_c5f_kho_day_tai_len(kg, da_dung, gioi_han=100):
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=gioi_han, da_dung=da_dung, trong_drive=da_dung,
                                                           thung_rac=0))
    kho_ui.lam_moi()


@CAN_APPTEST
class TestC5fKhoDayTaiLen:
    """Rà soát C5f (T3-106b — người dùng chốt 29/10/2026 "chặn ≥ 95 % cả nút tải lên giao diện và Bước 4 --tham-gia"): kho đã dùng ≥ 95 %
    (bản ghi _he_thong/dung_luong.json của máy quản trị còn mới) thì các nút tải file lên kho báo đỏ, không tải file nào — cùng câu với bộ
    chạy ('… KHÔNG đẩy (kho từ 95%) …'). Drive + Sheets giả (fixture kg của test_giao_dien_kho), AppTest, không mạng."""

    kg = staticmethod(test_giao_dien_kho.kg)

    def test_t3_106b_kho_96_phan_tram_cac_ham_tai_len_khong_tai(self, kg):
        """Kho 96 %: tai_len_excel / tai_len_ho_so / tai_len_dgn → KhoLoi 'Kho gần đầy … KHÔNG đẩy (kho từ 95%); chưa tải file nào lên';
        tai_len_bao_cao_ngay trả câu đó (trang Báo cáo ngày st.error); không file nào lên kho."""
        _ban_ghi_c5f_kho_day_tai_len(kg, 96)
        for ham in (lambda: kho_ui.tai_len_excel([('TDP A.xlsx', b'x')]),
                    lambda: kho_ui.tai_len_ho_so('bo1', [('HS1-GCN.pdf', b'%PDF')]),
                    lambda: kho_ui.tai_len_dgn('sqh', [('DC81.dgn', b'dgn')])):
            with pytest.raises(KhoLoi, match=r'Kho gần đầy \(\d+%\).*KHÔNG đẩy \(kho từ 95%\); chưa tải file nào lên'):   # gói giả 100 byte
                ham()
        cau = kho_ui.tai_len_bao_cao_ngay(b'xlsx')
        assert 'Kho gần đầy' in cau and CHAN in cau
        for p in ('dau_vao/excel/TDP A.xlsx', 'dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf', 'dau_vao/ban_do/sqh/DC81.dgn',
                  f'bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}'):
            assert kg.k.thong_tin(f'{DB}/{p}') is None, p

    def test_t3_106b_tinh_ca_phan_sap_tai(self, kg):
        """Kho 90 % (gói 100 byte giả): tải 6 byte → 96 % sau khi tải → chặn; tải 1 byte → 91 % → tải được (cùng cách tính với bộ chạy)."""
        _ban_ghi_c5f_kho_day_tai_len(kg, 90)
        with pytest.raises(KhoLoi, match='KHÔNG đẩy'):
            kho_ui.tai_len_excel([('TDP A.xlsx', b'x' * 6)])
        assert kho_ui.tai_len_excel([('TDP B.xlsx', b'x')])[0][2] == ''

    def test_control_t3_106b_kho_con_cho_hoac_ban_ghi_cu_van_tai(self, kg, monkeypatch):
        """CONTROL: chưa có bản ghi, kho 60 %, hay bản ghi cũ quá 1 giờ (việc nền máy quản trị dừng — thanh bên đã báo) → tải bình thường."""
        assert kho_ui.tai_len_excel([('TDP A.xlsx', b'a')])[0][2] == ''
        _ban_ghi_c5f_kho_day_tai_len(kg, 60)
        assert kho_ui.tai_len_ho_so('bo1', [('HS1-GCN.pdf', b'%PDF')])[0][2] == ''
        _ban_ghi_c5f_kho_day_tai_len(kg, 96)
        monkeypatch.setattr(dung_luong, 'ban_ghi_cu', lambda dl, bay_gio=None: True)
        assert kho_ui.tai_len_dgn('sqh', [('DC81.dgn', b'dgn')])[0][2] == ''
        assert kho_ui.tai_len_bao_cao_ngay(b'xlsx') == ''

    def test_t3_106b_trang_chay_buoc_nut_tai_len_bao_do_khong_tai(self, kg):
        """Trang Chạy bước Excel chế độ kho, kho 96 %: chọn file → '⬆ Tải lên kho' → st.error 'Không tải lên kho được: Kho gần đầy … KHÔNG
        đẩy (kho từ 95%)…', không có dòng ✓ đã tải, file không lên kho."""
        _ban_ghi_c5f_kho_day_tai_len(kg, 96)
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        at.get('file_uploader')[0].set_value(('TDP A.xlsx', b'x', 'application/octet-stream')).run()
        at.button(key='excel_tai_len_nut').click().run()
        assert not at.exception, at.exception
        loi = [e.value for e in at.error if 'Không tải lên kho được' in e.value]
        assert loi and 'Kho gần đầy' in loi[0] and CHAN in loi[0], [e.value for e in at.error]
        assert not [s.value for s in at.success if 'TDP A.xlsx' in s.value]
        assert kg.k.thong_tin(f'{DB}/dau_vao/excel/TDP A.xlsx') is None

    def test_t3_106b_trang_ban_do_tai_dgn_bao_do_khong_tai_khong_doc(self, kg, monkeypatch):
        """Trang Bản đồ chế độ kho, kho 96 %: chọn file .dgn (tự tải lên rồi đọc) → st.error 'Không tải lên kho được: … KHÔNG đẩy (kho từ
        95%)…', .dgn không lên kho, không chạy lượt đọc."""
        from core import runner as R
        kg.k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sqh', 'bo': {'sqh': {'ten': 'Sau QH'}}}).encode())
        r = _RunnerGia()
        monkeypatch.setattr(R, 'get_runner', lambda: r)
        _ban_ghi_c5f_kho_day_tai_len(kg, 96)
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        next(f for f in at.get('file_uploader') if f.key == 'up_dgn').set_value(('DC81.dgn', b'dgn', 'application/octet-stream')).run()
        assert not at.exception, at.exception
        loi = [e.value for e in at.error if 'Không tải lên kho được' in e.value]
        assert loi and CHAN in loi[0], [e.value for e in at.error]
        assert kg.k.thong_tin(f'{DB}/dau_vao/ban_do/sqh/DC81.dgn') is None and not r.goi, r.goi


# ======================================================================== từ test_rs_c5f_kho_day_tham_gia.py
def _ban_ghi_c5f_kho_day_tham_gia(kg, phan_tram):
    kk = Kho(kg.mc.ket_noi(KHO), kg.mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    dung_luong.ghi_ban_ghi_kho(kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=phan_tram, trong_drive=phan_tram, thung_rac=0))


class TestC5fKhoDayThamGia:
    """Rà soát C5f (T3-106b — người dùng chốt 29/10/2026 "chặn ≥ 95 % cả nút tải lên giao diện và Bước 4 --tham-gia"): Bước 4 --tham-gia
    tự đẩy từng hồ sơ (bộ chạy không đẩy gì cho chế độ này nên không chặn hộ). Kho đã dùng ≥ 95 % (bản ghi _he_thong/dung_luong.json của
    máy quản trị còn mới) → dừng trước khi nhận hồ sơ mới, cùng câu với bộ chạy ('… KHÔNG đẩy (kho từ 95%) …'); hồ sơ đã xong giữ trên
    kho. Drive + Sheets giả (fixture kg của test_dieu_phoi), OCR giả, không mạng."""

    b4 = staticmethod(test_dieu_phoi.b4)
    kg = staticmethod(test_dieu_phoi.kg)

    def test_t3_106b_tham_gia_kho_96_phan_tram_khong_nhan_ho_so(self, kg, tmp_path):
        """Kho 96 %: vong_nhan_viec (--tham-gia, cho_xong) → KhoLoi 'Kho gần đầy … KHÔNG đẩy (kho từ 95%); máy này dừng, không nhận hồ sơ
        mới…'; không OCR, không giữ khóa hồ sơ, không dấu hoàn tất nào."""
        k, _ = _tiep_nhan(kg, ['HS01', 'HS02'])
        _, _, groups = dieu_phoi.doc_manifest(k, PH)
        _ban_ghi_c5f_kho_day_tham_gia(kg, 96)
        da_ocr = []

        def ocr(ma):
            da_ocr.append(ma)
            return ocr_gia(tmp_path / 'A')(ma)
        with pytest.raises(KhoLoi, match=r'Kho gần đầy \(96%\).*KHÔNG đẩy \(kho từ 95%\); máy này dừng, không nhận hồ sơ mới'):
            dieu_phoi.vong_nhan_viec([kg.mo('MAY_A')], PH, groups, ocr, tmp_path / 'A', cho_xong=True, in_ra=_im)
        assert da_ocr == [] and dieu_phoi.cac_dau(k, PH, groups) == {}

    def test_t3_106b_kho_day_giua_chung_dung_truoc_ho_so_ke_tiep(self, kg, tmp_path):
        """Kho chạm 96 % sau khi máy xong hồ sơ đầu (máy quản trị vừa ghi bản ghi mới) → hồ sơ đó đã lên kho (dấu hoàn tất), máy dừng trước
        hồ sơ kế tiếp — không nhận thêm."""
        k, _ = _tiep_nhan(kg, ['HS01', 'HS02', 'HS03'])
        _, _, groups = dieu_phoi.doc_manifest(k, PH)
        goc = ocr_gia(tmp_path / 'A')
        da_ocr = []

        def ocr(ma):
            da_ocr.append(ma)
            _ban_ghi_c5f_kho_day_tham_gia(kg, 96)
            return goc(ma)
        with pytest.raises(KhoLoi, match=CHAN.replace('(', r'\(').replace(')', r'\)')):
            dieu_phoi.vong_nhan_viec([kg.mo('MAY_A')], PH, groups, ocr, tmp_path / 'A', cho_xong=True, in_ra=_im)
        assert len(da_ocr) == 1 and sorted(dieu_phoi.cac_dau(k, PH, groups)) == da_ocr

    def test_control_t3_106b_tham_gia_kho_con_cho_van_lam_het(self, kg, tmp_path):
        """CONTROL: kho 60 % (hoặc chưa có bản ghi) → --tham-gia nhận và xong mọi hồ sơ như trước."""
        k, _ = _tiep_nhan(kg, ['HS01', 'HS02'])
        _, _, groups = dieu_phoi.doc_manifest(k, PH)
        _ban_ghi_c5f_kho_day_tham_gia(kg, 60)
        dem = dieu_phoi.vong_nhan_viec([kg.mo('MAY_A')], PH, groups, ocr_gia(tmp_path / 'A'), tmp_path / 'A', cho_xong=True, in_ra=_im)
        assert dem['xong'] == 2 and sorted(dieu_phoi.cac_dau(k, PH, groups)) == ['HS01', 'HS02']

    def test_t3_106b_script_buoc4_tham_gia_dung_voi_cau_ro(self, kg, b4, dia_ban_tam, tmp_path, monkeypatch):
        """Đường script (4_ocr_processor.py --dot p1 --tham-gia qua bộ chạy): kho 96 % → SystemExit '✗ Kho gần đầy … KHÔNG đẩy (kho từ 95%);
        máy này dừng…' (bộ chạy in mã thoát 1, TRANG_THAI 'lần chạy cuối lỗi'); không gọi OCR."""
        _tiep_nhan(kg, ['HS01'])
        _ban_ghi_c5f_kho_day_tham_gia(kg, 96)
        monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: kg.mo('MAY_A'))
        monkeypatch.setenv(kho.VIEC_ENV, 'job1')
        goi = []
        monkeypatch.setattr(b4, 'process_ho_so', lambda *a, **kw: goi.append(a) or ocr_gia(tmp_path)(a[0]))
        monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
        monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng
        monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', P, '--dia-ban', DB, '--tham-gia', '--engine', 'llm'])
        with pytest.raises(SystemExit, match=r'✗ Kho gần đầy \(96%\).*KHÔNG đẩy \(kho từ 95%\); máy này dừng, không nhận hồ sơ mới'):
            b4.main()
        assert goi == []


# ======================================================================== từ test_rs_c5a_dieu_phoi.py
LUC = '20261029_120000'


def qua_han_nho_thu_muc(monkeypatch):
    """Đồng hồ của Kho chạy quá hạn nhớ ID thư mục: kết nối sống lâu đọc lại sau vài phút."""
    monkeypatch.setattr(kho_mod, '_dong_ho', lambda: time.monotonic() + getattr(kho_mod, 'NHO_THU_MUC', 0) + 1, raising=False)


def _tiep_nhan_lai(kg, mas, noi_dung='v2'):
    """Máy C: Bước 4 --ghi-de trên kho (dieu_phoi.chuyen_ket_qua_cu) rồi tiếp nhận lại phiên với PDF MỚI
    → (Kho C, Bang C, thư mục _cu_ trên kho, [tên đã dời], BangRef bảng rà soát mới)."""
    k_c, b_c = kg.mo('MAY_C')
    cu_dir, da = dieu_phoi.chuyen_ket_qua_cu(k_c, PH, luc=LUC)
    entries = [ingest.ManifestEntry(ten_file=f'{ma}-GCN.pdf', duong_dan=f'{ma}/{ma}-GCN.pdf', ma_ho_so=ma, loai='GCN', trang_thai='ok',
                                    so_trang=1) for ma in mas]
    for ma in mas:
        k_c.ghi_bytes(f'{PH.goc}/ho_so/{ma}/{ma}-GCN.pdf', f'%PDF {noi_dung} {ma}'.encode())
    k_c.ghi_bytes(f'{PH.goc}/manifest.json', json.dumps({'dot': P, 'moi_truong': {'tesseract': ''},
                                                        'files': ingest.manifest_to_dicts(entries)}).encode())
    t = k_c.tao_sheet(f'{PH.goc}/ra_soat.xlsx')
    review.tao_ra_soat_sheets(b_c, t.id, [], [], {ma: (1, 0) for ma in mas})
    return k_c, b_c, cu_dir, da, BangRef(t.id, review.SHEET)


def _a_ngu_roi_c_ghi_de(kg, tmp_path):
    """Tình huống chung của T3-201: máy A --tham-gia (cho_xong) làm HS01; HS02 đang có máy B giữ khóa → A ngủ 30 s giữa hai vòng
    (không giữ khóa nào). Trong lúc A ngủ: máy B treo (khóa hết hạn), máy C chạy --ghi-de (chuyen_ket_qua_cu không thấy khóa _hs_
    nào → chấp nhận) rồi tiếp nhận lại phiên với PDF mới. A tỉnh và chạy tiếp. → (Kho A, Bang A, ref bảng cũ, kết quả của C,
    Counter của A hoặc KhoLoi A dừng)."""
    mas = ['HS01', 'HS02']
    k_a, b_a = _tiep_nhan(kg, mas)
    _, _, groups = dieu_phoi.doc_manifest(k_a, PH)
    ref_cu = dieu_phoi.bang_ra_soat(k_a, PH)
    k_b, _ = kg.mo('MAY_B')
    assert khoa.gianh_khoa(k_b, PH.khoa_hs('HS02'), cho=0) is not None          # máy B đang OCR HS02
    xen = {}

    def ngu(giay):                                                              # A ngủ giữa hai vòng nhận việc
        if xen:
            return
        xen['ngu'] = giay
        kg.mc.tien_gio(khoa.TTL + 1)                                            # B treo: khóa hồ sơ hết hạn
        xen['c'] = _tiep_nhan_lai(kg, mas)                                      # C: --ghi-de + tiếp nhận lại
    noi_lam = tmp_path / 'A'
    try:
        dem = dieu_phoi.vong_nhan_viec([(k_a, b_a)], PH, groups, ocr_gia(noi_lam), noi_lam, cho_xong=True, in_ra=_im, ngu=ngu)
    except KhoLoi as e:                                                         # A dừng với lỗi rõ thay vì ghi vào kết quả cũ
        dem = e
    assert xen['ngu'] == 30 and xen['c'][3]                 # tiền đề: A có ngủ; --ghi-de của C KHÔNG bị từ chối (không còn khóa _hs_)
    return k_a, b_a, ref_cu, xen['c'], dem


class TestC5aDieuPhoi:
    """Rà soát C5a — điều phối nhiều máy trên kho (chép từ test của hunter T3b, mốc 6e7ed15): --ghi-de xen vào máy --tham-gia đang ngủ
    giữa hai vòng (T3-201, T3-201b), Kho nhớ ID thư mục sau khi máy khác dời cây (T3-202, T3-202b), dấu thua bị kho nhận sở hữu trước
    khi bỏ vào thùng rác (T3-205); control tổng hợp làm nốt khi khóa hết hạn (test_t3_207_control). Drive giả + Sheets giả, không mạng.

    Khác bản hunter (ghi trong docstring từng hàm): T3-201 chấp nhận máy A DỪNG với KhoLoi rõ ràng (docstring hunter đã cho phép 'hoặc A
    dừng với lỗi rõ'); T3-202/T3-202b cho đồng hồ của Kho chạy quá hạn nhớ ID thư mục (kho.NHO_THU_MUC) trước lần đọc lại — kết nối sống
    lâu (giao diện, trang Rà soát) đọc lại sau vài phút, không phải cùng một phần nghìn giây với lúc máy khác dời."""

    b4 = staticmethod(test_dieu_phoi.b4)
    kg = staticmethod(test_dieu_phoi.kg)

    def test_t3_201_tham_gia_ngu_giua_hai_vong_khong_ghi_vao_ket_qua_cu_da_doi(self, kg, tmp_path):
        """T3-201. Máy --tham-gia ngủ giữa hai vòng (không giữ khóa) trong lúc máy khác --ghi-de rồi tiếp nhận lại phiên.
        ĐÚNG mong đợi: khi tỉnh, máy A không thêm dòng vào bảng rà soát CŨ (đã dời vào _cu_/, đổi tên '(cũ …)') và không ghi dấu / ảnh vào
        _cu_/ho_so/; kết quả HS02 (nếu làm) phải nằm ở ho_so/ và bảng rà soát MỚI của phiên — hoặc A dừng với lỗi rõ (KhoLoi nêu phiên
        vừa được tiếp nhận lại)."""
        k_a, b_a, ref_cu, (k_c, b_c, cu_dir, da, ref_moi), dem = _a_ngu_roi_c_ghi_de(kg, tmp_path)
        k_moi, _ = kg.mo('MAY_C')                                                   # kết nối mới, không nhớ gì: sự thật trên kho
        ids_cu = sorted(r['_id'] for r in review.doc_ra_soat_sheets(b_a, ref_cu))
        ids_moi = sorted(r['_id'] for r in review.doc_ra_soat_sheets(b_c, ref_moi))
        dau_cu = k_moi.thong_tin(f'{cu_dir}/ho_so/HS02/{dieu_phoi.DAU}')
        dau_moi = k_moi.thong_tin(PH.dau('HS02'))
        assert ids_cu == ['HS01#1', 'HS01#2'] and dau_cu is None, (
            f'máy A ghi vào kết quả CŨ đã dời: bảng cũ có {ids_cu}, dấu HS02 trong {cu_dir}/ho_so: {dau_cu is not None}; '
            f'bảng mới {ids_moi}, dấu HS02 của phiên mới: {dau_moi is not None}; A đếm {dem!r}')
        if isinstance(dem, KhoLoi):
            assert 'tiếp nhận lại' in str(dem), dem

    def test_t3_201b_tham_gia_tu_tong_hop_phien_moi_bang_ket_qua_cu(self, kg, b4, tmp_path):
        """T3-201b (hệ quả T3-201 + T3-202): sau vòng nhận việc, máy --tham-gia xong cuối tự tổng hợp (4_ocr_processor.nhan_viec_tren_kho)
        với cùng đối tượng Kho. ĐÚNG mong đợi: phiên vừa tiếp nhận lại chưa có hồ sơ nào OCR → tong_hop từ chối 'Còn 2/2 hồ sơ chưa OCR xong',
        không ghi tong_ket.json, không thêm dòng (kết quả OCR của phiên cũ) vào bảng rà soát mới."""
        k_a, b_a, ref_cu, (k_c, b_c, cu_dir, da, ref_moi), dem = _a_ngu_roi_c_ghi_de(kg, tmp_path)
        k_moi, _ = kg.mo('MAY_C')
        assert not dieu_phoi.cac_dau(k_moi, PH, dieu_phoi.doc_manifest(k_moi, PH)[2])   # tiền đề: phiên mới chưa có dấu nào
        try:
            kq = dieu_phoi.tong_hop(k_a, b_a, PH, functools.partial(b4.tong_ket, P), in_ra=_im)
        except KhoLoi as e:
            assert 'chưa OCR xong' in str(e)
            return
        tk = k_moi.thong_tin(f'{PH.goc}/tong_ket.json')
        ids_moi = sorted(r['_id'] for r in review.doc_ra_soat_sheets(b_c, ref_moi))
        pytest.fail(f'tong_hop không từ chối: xong={kq["xong"]}/{kq["ho_so"]}, thieu={kq["thieu"]}; tong_ket.json ghi vào phiên mới: '
                    f'{tk is not None}; bảng rà soát MỚI nhận {ids_moi} (dòng OCR của phiên CŨ trong {cu_dir})')

    def test_t3_202_kho_nho_id_thu_muc_sau_khi_may_khac_di_chuyen(self, kg, monkeypatch):
        """T3-202: Kho._thu_muc nhớ ID thư mục vô hạn (_quen chỉ chạy trong đối tượng tự dời). Máy C dời ho_so/ vào _cu_/ rồi tiếp nhận lại
        (file mới cùng đường dẫn); kết nối sống lâu của máy A đọc lại đường dẫn đó sau hạn nhớ ID thư mục.
        ĐÚNG mong đợi: thong_tin / doc_bytes / liet_ke trả file HIỆN TẠI trên kho (ID mới, nội dung mới), không phải file trong thư mục đã dời."""
        k_a, _ = _tiep_nhan(kg, ['HS01'])
        pdf = f'{PH.goc}/ho_so/HS01/HS01-GCN.pdf'
        assert [dd.ten(x.duong_dan) for x in k_a.liet_ke(f'{PH.goc}/ho_so/HS01')] == ['HS01-GCN.pdf']     # A đã liệt kê: nhớ ID thư mục
        k_c, _ = kg.mo('MAY_C')
        k_c.di_chuyen(f'{PH.goc}/ho_so', f'{PH.goc}/_cu_{LUC}/ho_so')
        moi = k_c.ghi_bytes(pdf, b'%PDF v2 HS01')
        qua_han_nho_thu_muc(monkeypatch)
        t = k_a.thong_tin(pdf)
        ds = [x.id for x in k_a.liet_ke(f'{PH.goc}/ho_so/HS01')]
        assert t is not None and t.id == moi.id and k_a.doc_bytes(pdf) == b'%PDF v2 HS01' and ds == [moi.id], (
            f'A trả về file cũ đã dời: id {t.id if t else None} (mới {moi.id}), nội dung {k_a.doc_bytes(pdf)!r}; '
            f'liet_ke(ho_so/HS01) của A: {ds}')

    def test_t3_202_quen_thu_muc_bat_kiem_lai_ngay(self, kg):
        """T3-202 (lối gọi tường minh): Kho.quen_thu_muc(p) — bên gọi biết máy khác có thể vừa dời cây (giao diện bấm Làm mới, --tham-gia
        sau mỗi vòng, tổng hợp) — bắt kiểm lại ID thư mục đã nhớ dưới p ngay lần dùng sau, không chờ hết hạn nhớ."""
        k_a, _ = _tiep_nhan(kg, ['HS01'])
        pdf = f'{PH.goc}/ho_so/HS01/HS01-GCN.pdf'
        assert k_a.thong_tin(pdf) is not None
        k_c, _ = kg.mo('MAY_C')
        k_c.di_chuyen(f'{PH.goc}/ho_so', f'{PH.goc}/_cu_{LUC}/ho_so')
        moi = k_c.ghi_bytes(pdf, b'%PDF v2 HS01')
        k_a.quen_thu_muc(PH.goc)
        assert k_a.thong_tin(pdf).id == moi.id and k_a.doc_bytes(pdf) == b'%PDF v2 HS01'

    def test_t3_202b_trang_ra_soat_kho_hien_anh_json_cu_sau_ghi_de(self, kg, tmp_path, monkeypatch):
        """T3-202b: ui/core/ra_soat.trang_kho dùng kết nối cache_resource 30 phút (một đối tượng Kho cho cả trang). Sau khi phiên bị
        --ghi-de + tiếp nhận lại (PDF mới, chưa OCR) và người rà soát quay lại hồ sơ (sau hạn nhớ ID thư mục), ĐÚNG mong đợi: hồ sơ mới
        chưa có ảnh trang / JSON → ([], None); không hiện ảnh và JSON của kết quả CŨ (trong _cu_/) cạnh dòng rà soát mới."""
        k_a, b_a = _tiep_nhan(kg, ['HS01'])
        _, _, groups = dieu_phoi.doc_manifest(k_a, PH)
        ref = dieu_phoi.bang_ra_soat(k_a, PH)
        assert dieu_phoi.lam_mot_ho_so(k_a, b_a, PH, ref, 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im) == 'xong'
        trang, jtep = ra_soat.trang_kho(k_a, DB, P, 'HS01', 'HS01-GCN.pdf', '')
        assert [x['label'] for x in trang] == ['GCN 1/1'] and jtep is not None       # trang Rà soát đã xem hồ sơ: nhớ ID thư mục
        _tiep_nhan_lai(kg, ['HS01'])
        qua_han_nho_thu_muc(monkeypatch)
        kq = ra_soat.trang_kho(k_a, DB, P, 'HS01', 'HS01-GCN.pdf', '')
        assert kq == ([], None), f'trang Rà soát hiện ảnh/JSON cũ: {[x["tep"].duong_dan for x in kq[0]]}, JSON {kq[1].duong_dan if kq[1] else None}'

    def test_t3_205_dau_thua_bi_kho_nhan_so_huu_truoc_khi_bo_vao_thung_rac(self, kg, tmp_path):
        """T3-205: so_huu.de_nghi_cua_toi đề nghị chuyển MỌI file app tạo mà Gmail còn sở hữu — kể cả dấu _xong.json mà job khác cùng Gmail
        đang ghi. Dấu của A thua (B có dấu sớm hơn, chỉ mục chậm nên A không thấy lúc tạo); kho nhận sở hữu dấu đó trong lúc A chờ chỉ mục.
        ĐÚNG mong đợi: ghi_dau trả None ('thua'), không ném KhoKhongCoQuyen (vong_nhan_viec sẽ đếm hồ sơ này là 'loi', mã thoát 1)."""
        k_a, _ = _tiep_nhan(kg, ['HS01'])
        k_b, _ = kg.mo('MAY_B')
        assert k_a.thong_tin(PH.thu_muc('HS01')) is not None                        # A nhớ ID thư mục hồ sơ (như trong lam_mot_ho_so)
        kg.mc.tre_chi_muc = True                                                    # tìm kiếm Drive chậm: dấu vừa tạo chưa hiện
        k_b.ghi_bytes(PH.dau('HS01'), dieu_phoi._json({'ma_ho_so': 'HS01', 'may': 'MAY_B', 'hoan_tat': False}), neu_phien_ban='moi')
        xen = {}

        def hook(_giay):                                                            # A đang chờ chỉ mục sau khi tạo dấu của mình
            kg.mc.lap_chi_muc()
            k_a2, _ = kg.mo('MAY_A')                                                # job khác cùng Gmail của A vừa kết thúc (_ket_thuc)
            xen['de_nghi'] = so_huu.de_nghi_cua_toi(k_a2).xong
            xen['nhan'] = so_huu.nhan_so_huu(kg.mc.ket_noi(KHO), KHO).xong         # việc nền máy quản trị nhận sở hữu
        dau_a = {'ma_ho_so': 'HS01', 'may': 'MAY_A', 'hoan_tat': False}
        try:
            kq = dieu_phoi.ghi_dau(k_a, PH, 'HS01', dau_a, cho=1, ngu=hook)
        except KhoKhongCoQuyen as e:
            dau = [f for f in kg.mc.files.values() if f['name'] == dieu_phoi.DAU and not f['trashed']]
            pytest.fail(f'ghi_dau ném {type(e).__name__} thay vì trả None (thua): {e} — job khác đã đề nghị {len(xen["de_nghi"])} file, kho nhận '
                        f'{len(xen["nhan"])}; còn {len(dau)} dấu _xong.json sống trong ho_so/HS01 (chủ: {sorted(f["owner"] for f in dau)})')
        assert kq is None

    def test_t3_207_control_tong_hop_cho_khoa_song_roi_lam_not_khi_het_han(self, kg, b4, tmp_path, monkeypatch):
        """Control (T3-201, T3-205): dấu chưa hoan_tat của máy A (treo sau khi ghi dấu) + khóa hồ sơ còn sống → tong_hop chờ từng lượt; khóa
        hết hạn → làm nốt: dời file từ _tam vào ho_so/, thêm đúng số dòng, đánh dấu hoan_tat — không trộn, không mất."""
        k, b = _tiep_nhan(kg, ['HS01'])
        _, _, groups = dieu_phoi.doc_manifest(k, PH)
        ref = dieu_phoi.bang_ra_soat(k, PH)
        goc = dieu_phoi._dat_ket_qua

        def treo(*_a, **_kw):
            raise RuntimeError('máy treo')
        monkeypatch.setattr(dieu_phoi, '_dat_ket_qua', treo)                        # A treo sau khi ghi dấu, trước khi dời file
        with pytest.raises(RuntimeError):
            dieu_phoi.lam_mot_ho_so(k, b, PH, ref, 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im)
        monkeypatch.setattr(dieu_phoi, '_dat_ket_qua', goc)
        assert not json.loads(k.doc_bytes(PH.dau('HS01')))['hoan_tat'] and len(k.liet_ke(f'{PH.goc}/_tam')) == 1
        k_b, b_b = kg.mo('MAY_B')
        assert khoa.gianh_khoa(k_b, PH.khoa_hs('HS01'), cho=0) is not None          # khóa hồ sơ còn sống (máy đang hoàn tất / treo giữ khóa)
        ngu = []

        def het_han(giay):
            ngu.append(giay)
            if len(ngu) == 2:
                kg.mc.tien_gio(khoa.TTL + 1)                                        # không ai gia hạn: khóa hết hạn
        kq = dieu_phoi.tong_hop(k_b, b_b, PH, functools.partial(b4.tong_ket, P), in_ra=_im, so_lan_cho=6, ngu=het_han)
        assert ngu == [dieu_phoi.NGHI_HOAN_TAT] * 2                                 # chờ đúng tới khi khóa hết hạn, không chờ hết 6 lượt
        assert kq['xong'] == 1 and not kq['thieu'] and kq['dong_them'] == 2 and not kq['mo_coi'] and not kq['trung_id']
        d = json.loads(k.doc_bytes(PH.dau('HS01')))
        assert d['hoan_tat'] and d['hoan_tat_may'] == 'MAY_B' and d['may'] == 'MAY_A'
        assert {dd.ten(x.duong_dan) for x in k.liet_ke(PH.thu_muc('HS01'))} >= {'HS01.json', 'HS01-GCN_p1.png', dieu_phoi.TK}
        assert sorted(r['_id'] for r in review.doc_ra_soat_sheets(b, ref)) == ['HS01#1', 'HS01#2']
        assert json.loads(k.doc_bytes(f'{PH.goc}/tong_ket.json'))['nhieu_may'] == {'theo_may': {'MAY_A': 1}, 'thieu': []}


# ======================================================================== từ test_rs_c5a_giao_dien_dieu_phoi.py
class TestC5aGiaoDienDieuPhoi:
    """Rà soát C5a (T3-203, chép từ hunter T3b): bảng điều phối (kho/dieu_phoi.bang_dieu_phoi) đọc bằng một kết nối kho sống lâu — trước
    29/10/2026 là kết nối của giao diện (kho_ui.ket_noi, sống suốt tiến trình Streamlit); trang Chạy bước OCR đã bỏ chế độ nhiều máy và bảng
    điều phối (người dùng chốt 29/10/2026), hàm vẫn giữ ở kho/dieu_phoi.py nên test giữ với kết nối sống lâu của fixture kg — sau khi phiên
    bị Ép chạy lại (--ghi-de + tiếp nhận lại) từ bộ chạy (kết nối khác). Drive giả + Sheets giả, không AppTest.

    Khác bản hunter: đồng hồ của Kho chạy quá hạn nhớ ID thư mục (kho.NHO_THU_MUC) trước lần đọc lại — bước Ép chạy lại (kéo, tiếp nhận,
    đẩy) chạy lâu hơn hạn đó."""

    kg = staticmethod(test_giao_dien_kho.kg)

    def test_t3_203_bang_dieu_phoi_dem_dau_cu_sau_ghi_de(self, kg, tmp_path, monkeypatch):
        """T3-203: kết nối sống lâu đã đọc bảng điều phối của phiên p1 (2/2 xong); bộ chạy (kết nối khác) Ép chạy lại: --ghi-de dời ho_so/
        vào _cu_/ rồi tiếp nhận lại. ĐÚNG mong đợi: đọc lại bằng kết nối cũ, bảng hiện mọi hồ sơ ○ chưa — phiên mới chưa có dấu nào."""
        mas = ['HS01', 'HS02']
        k_a, b_a = _tiep_nhan(kg, mas)                                              # bộ chạy máy A tiếp nhận
        _, _, groups = dieu_phoi.doc_manifest(k_a, PH)
        noi_lam = tmp_path / 'A'
        assert dieu_phoi.vong_nhan_viec([(k_a, b_a)], PH, groups, ocr_gia(noi_lam), noi_lam, in_ra=_im)['xong'] == 2
        assert [r['trang_thai'] for r in dieu_phoi.bang_dieu_phoi(kg.k, PH, groups)] == ['xong', 'xong']   # kết nối cũ nhớ ID ho_so/<Mã>
        _tiep_nhan_lai(kg, mas)                                                     # Ép chạy lại (tiếp nhận lại) từ bộ chạy — kết nối khác
        qua_han_nho_thu_muc(monkeypatch)
        tt = [(r['ma'], r['trang_thai'], r['may']) for r in dieu_phoi.bang_dieu_phoi(kg.k, PH, dieu_phoi.doc_manifest(kg.k, PH)[2])]
        assert [x[1] for x in tt] == ['chua', 'chua'], f'bảng điều phối sau Ép chạy lại: {tt} — dấu của kết quả CŨ trong _cu_/'


# ======================================================================== từ test_rs_c5a_trang_thai.py
def _dong_p1(kg, ref):
    return [r for r in kg.ms.gia_tri(ref.file_id, trang_thai.TAB)[1:] if r and r[0] == 'p1']


def _hai_may_cung_them_p1(kg, monkeypatch):
    """Máy A (Bước 1 phiên p1) và máy B (bước khác cùng phiên) cùng thấy chưa có dòng p1 rồi cùng values.append. Rào ở values.append
    của tab 'Trạng thái' chờ tối đa 3 s: máy kia không tới được (đang chờ khóa ngắn '<địa bàn>:trang_thai') thì máy này thêm một mình.
    → (k_a, b_a, ref)."""
    monkeypatch.setattr(trang_thai, 'NGHI_KHOA_THEM', 0.05)
    k_a, b_a = kg.mo('MAY_A')
    k_b, b_b = kg.mo('MAY_B')
    ref = trang_thai.mo(k_a, b_a, DB)                       # bảng đã có (tạo-đua bảng đã được bảo vệ — test_kho_phien.py)
    rao = threading.Barrier(2, timeout=3)
    goc = SheetsGia.sheets_noi_dong

    def noi_dong_cho(self, sheet_id, vung, *a, **kw):       # cả hai máy đã đọc bảng (chưa có p1) rồi mới tới lượt thêm dòng
        if trang_thai.TAB in vung:
            try:
                rao.wait()
            except threading.BrokenBarrierError:
                pass
        return goc(self, sheet_id, vung, *a, **kw)
    monkeypatch.setattr(SheetsGia, 'sheets_noi_dong', noi_dong_cho)
    loi = []

    def ghi(k, b, cot):
        try:
            trang_thai.ghi(k, b, DB, {'p1': cot})
        except Exception as e:  # noqa: BLE001
            loi.append(e)
    ds = [threading.Thread(target=ghi, args=(k_a, b_a, {'Bước 1': 'xong 29/10 10:00', 'TDP': 'Bích Động'})),
          threading.Thread(target=ghi, args=(k_b, b_b, {'Bước 4': 'đã tiếp nhận 29/10 10:00', 'Số hồ sơ': 3}))]
    for t in ds:
        t.start()
    for t in ds:
        t.join(20)
    monkeypatch.setattr(SheetsGia, 'sheets_noi_dong', goc)
    assert not loi, loi
    return k_a, b_a, ref


class TestC5aTrangThai:
    """Rà soát C5a — bảng TRANG_THAI (kho/trang_thai.py, chép từ hunter T3b): hai máy thêm dòng phiên mới cùng lúc (T3-204a),
    tinh_trang --dung-lai-chi-muc đè số liệu mới bằng ảnh chụp cũ (T3-204b). Drive giả + Sheets giả, không mạng.

    Khác bản hunter: T3-204a — người dùng chốt 29/10 "khóa ngắn <địa bàn>:trang_thai trước khi thêm dòng phiên mới, không xóa dòng".
    Trong khóa chỉ một máy tới được values.append nên rào (Barrier) đặt ở values.append có hạn chờ: trước khi sửa hai máy cùng tới
    (hai dòng), sau khi sửa máy giữ khóa chờ hết hạn rồi thêm, máy kia đọc lại trong khóa và ghi vào dòng đó. Phần 'dòng thừa không chặn lần
    ghi sau, bộ chạy báo ⚠ chứ không ✓' dựng dòng thừa thẳng trên Sheet (bản trước khi có khóa, người thêm tay). T3-204b: luồng tinh_trang
    truyền bản đọc TRANG_THAI lúc bắt đầu chụp (truoc=) như tinh_trang.main mới làm."""

    b4 = staticmethod(test_dieu_phoi.b4)
    kg = staticmethod(test_dieu_phoi.kg)

    def test_t3_204a_hai_may_them_dong_phien_moi_cung_luc_thanh_hai_dong(self, kg, monkeypatch, capsys):
        """T3-204a (bản hunter): ĐÚNG mong đợi: bảng có đúng MỘT dòng p1 (mang cột của cả hai máy) và lần ghi sau vẫn cập nhật được."""
        k_a, b_a, ref = _hai_may_cung_them_p1(kg, monkeypatch)
        dong = _dong_p1(kg, ref)
        kq = trang_thai.ghi(k_a, b_a, DB, {'p1': {'Hồ sơ xong': 3}})
        assert len(dong) == 1 and not kq.xung_dot, f'{len(dong)} dòng "p1"; lần ghi sau: xung_dot={kq.xung_dot}'
        p1 = trang_thai.doc(k_a, b_a, DB)['p1']
        assert p1['Bước 1'] == 'xong 29/10 10:00' and p1['Bước 4'] == 'đã tiếp nhận 29/10 10:00' and p1['Hồ sơ xong'] == 3

    def test_t3_204a_control_hai_may_gianh_khoa_them_dung_cung_luc_mot_dong(self, kg, monkeypatch):
        """T3-204a control (sau khi sửa): hai máy cùng thấy chưa có dòng p1 và cùng giành khóa '<địa bàn>:trang_thai' đúng một lúc (rào
        ở gianh_khoa) → một máy thêm dòng, máy kia thử lại, đọc lại bảng trong khóa và ghi vào dòng đó: đúng MỘT dòng p1, đủ cột của hai
        máy, không lỗi, khóa đã trả."""
        monkeypatch.setattr(trang_thai, 'NGHI_KHOA_THEM', 0.05)
        k_a, b_a = kg.mo('MAY_A')
        k_b, b_b = kg.mo('MAY_B')
        ref = trang_thai.mo(k_a, b_a, DB)
        rao, goc, lan_dau = threading.Barrier(2, timeout=10), khoa.gianh_khoa, threading.local()

        def gianh_cung_luc(kho, ten, *a, **kw):
            if ten == f'{DB}:trang_thai' and not getattr(lan_dau, 'da', False):
                lan_dau.da = True
                rao.wait()
            return goc(kho, ten, *a, **kw)
        monkeypatch.setattr(khoa, 'gianh_khoa', gianh_cung_luc)
        loi = []

        def ghi(k, b, cot):
            try:
                trang_thai.ghi(k, b, DB, {'p1': cot})
            except Exception as e:  # noqa: BLE001
                loi.append(e)
        ds = [threading.Thread(target=ghi, args=(k_a, b_a, {'Bước 1': 'xong 29/10 10:00'})),
              threading.Thread(target=ghi, args=(k_b, b_b, {'Bước 4': 'OCR 1/3 29/10 10:01', 'Số hồ sơ': 3}))]
        for t in ds:
            t.start()
        for t in ds:
            t.join(30)
        assert not loi, loi
        assert len(_dong_p1(kg, ref)) == 1, f'{len(_dong_p1(kg, ref))} dòng "p1"'
        p1 = trang_thai.doc(k_a, b_a, DB)['p1']
        assert p1['Bước 1'] == 'xong 29/10 10:00' and p1['Bước 4'] == 'OCR 1/3 29/10 10:01' and p1['Số hồ sơ'] == 3
        assert khoa.xem_khoa(k_a, f'{DB}:trang_thai') == []

    def test_t3_204a_cho_khoa_them_co_han_roi_bao_ro(self, kg, monkeypatch):
        """T3-204a: máy khác giữ khóa thêm dòng quá CHO_KHOA_THEM giây → KhoDangGiu nêu ai giữ và phiên chưa thêm (bộ chạy chỉ in ⚠, không
        hỏng bước); dòng của phiên đã có vẫn ghi không cần khóa."""
        monkeypatch.setattr(trang_thai, 'CHO_KHOA_THEM', 0.2)
        monkeypatch.setattr(trang_thai, 'NGHI_KHOA_THEM', 0.05)
        k_a, b_a = kg.mo('MAY_A')
        trang_thai.ghi(k_a, b_a, DB, {'p0': {'Bước 1': 'xong 28/10 09:00'}})
        k_b, _ = kg.mo('MAY_B')
        assert khoa.gianh_khoa(k_b, f'{DB}:trang_thai', cho=0) is not None          # máy B đang thêm dòng (treo)
        kq = trang_thai.ghi(k_a, b_a, DB, {'p0': {'Bước 3': 'xong 29/10 09:00'}})
        assert kq.ghi and not kq.xung_dot
        with pytest.raises(KhoDangGiu, match=r'binh@gmail\.com \(MAY_B\) đang thêm dòng vào bảng TRANG_THAI .* phiên p1'):
            trang_thai.ghi(k_a, b_a, DB, {'p1': {'Bước 1': 'xong 29/10 10:00'}})
        assert 'p1' not in trang_thai.doc(k_a, b_a, DB)

    def test_t3_204a_dong_thua_khong_chan_ghi_va_bo_chay_bao_canh_bao(self, kg, monkeypatch, capsys):
        """T3-204a: bảng đã có hai dòng cùng 'Mã phiên' p1 (bản trước khi có khóa thêm dòng, hoặc người thêm tay trên web), lần ghi sau của
        bộ chạy KHÔNG bị từ chối mãi 'khóa trùng' — ghi vào dòng p1 đầu và cảnh báo dòng thừa; bộ chạy in ⚠ (không in ✓ khi bảng có xung
        đột / cảnh báo)."""
        import chay_tren_kho
        k_a, b_a = kg.mo('MAY_A')
        ref = trang_thai.mo(k_a, b_a, DB)
        for cot in ({'Bước 1': 'xong 29/10 10:00', 'TDP': 'Bích Động'}, {'Bước 4': 'đã tiếp nhận 29/10 10:00', 'Số hồ sơ': 3}):
            b_a.them_dong(ref, trang_thai.COT, [{'Mã phiên': 'p1', **cot}])             # không theo khóa: dòng thừa thật trên Sheet
        assert len(_dong_p1(kg, ref)) == 2                       # tiền đề: bảng có dòng thừa
        capsys.readouterr()
        chay_tren_kho._ghi_trang_thai(k_a, kg.ms.ket_noi(NGUOI['MAY_A']), DB, 4, 'p1', 0, ())      # bộ chạy ghi tiếp sau Bước 4
        out = capsys.readouterr().out
        assert '⚠ Bảng TRANG_THAI' in out and '✓ Bảng TRANG_THAI' not in out and 'trùng' in out, out
        kq = trang_thai.ghi(k_a, b_a, DB, {'p1': {'Hồ sơ xong': 3}})
        assert not kq.xung_dot and kq.ghi and any('trùng' in c for c in kq.canh_bao), kq
        dau = _dong_p1(kg, ref)[0]
        hien = kg.ms.gia_tri(ref.file_id, trang_thai.TAB)[0]
        assert dau[hien.index('Hồ sơ xong')] == 3

    def test_t3_204b_dung_lai_chi_muc_de_so_lieu_moi_bang_anh_chup_cu(self, kg, b4, tmp_path):
        """T3-204b: tinh_trang --dung-lai-chi-muc tính dòng từ ảnh chụp kho (build, ~66 s thật) rồi trang_thai.ghi. Bộ chạy máy khác ghi
        Bước 4 'xong' SAU ảnh chụp nhưng TRƯỚC lần ghi của tinh_trang. ĐÚNG mong đợi: cột Bước 4 / Hồ sơ xong giữ giá trị mới hơn ('xong', 3),
        không lùi về 'OCR 1/3'. (Luồng tinh_trang đọc TRANG_THAI lúc bắt đầu chụp và truyền truoc= như tinh_trang.main.)"""
        import functools
        k, b = _tiep_nhan(kg, ['HS01', 'HS02', 'HS03'])
        _, _, groups = dieu_phoi.doc_manifest(k, PH)
        ref = dieu_phoi.bang_ra_soat(k, PH)
        assert dieu_phoi.lam_mot_ho_so(k, b, PH, ref, 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im) == 'xong'
        trang_thai.sau_buoc(k, b, DB, 'p1', 4, 0)
        assert trang_thai.doc(k, b, DB)['p1']['Bước 4'].startswith('OCR 1/3 ')
        k_tt, b_tt = kg.mo('MAY_B')                                                 # máy B: tinh_trang --dung-lai-chi-muc
        da_xong, da_ghi = threading.Event(), threading.Event()
        anh_chup, ket = {}, []

        def tinh_trang():
            truoc = trang_thai.doc(k_tt, b_tt, DB)                                  # bảng lúc bắt đầu chụp
            chu, so = trang_thai.buoc4(dieu_phoi.tom_tat(k_tt, PH))                 # ảnh chụp lúc build (chi_muc): 'OCR 1/3'
            anh_chup.update(so, **{trang_thai.COT_BUOC[4]: f'{chu} 29/10 10:00'})
            da_xong.wait(10)                                                        # … build còn đọc các phiên khác (~66 s thật)
            ket.append(trang_thai.ghi(k_tt, b_tt, DB, {'p1': dict(anh_chup)}, truoc=truoc))
            da_ghi.set()

        def bo_chay():
            dieu_phoi.vong_nhan_viec([(k, b)], PH, groups, ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im)
            dieu_phoi.tong_hop(k, b, PH, functools.partial(b4.tong_ket, 'p1'), in_ra=_im)
            trang_thai.sau_buoc(k, b, DB, 'p1', 4, 0)                               # Bước 4: 'xong', 3/3
            da_xong.set()
        t1 = threading.Thread(target=tinh_trang)
        t1.start()
        while not anh_chup:                                                         # bộ chạy chỉ ghi sau khi tinh_trang đã chụp
            threading.Event().wait(0.01)
        bo_chay()
        t1.join(20)
        assert da_ghi.is_set() and ket and anh_chup[trang_thai.COT_BUOC[4]].startswith('OCR 1/3')
        dong = trang_thai.doc(k, b, DB)['p1']
        assert dong['Bước 4'].startswith('xong ') and dong['Hồ sơ xong'] == 3, (
            f'--dung-lai-chi-muc đè số liệu mới bằng ảnh chụp cũ: Bước 4 = {dong["Bước 4"]!r}, Hồ sơ xong = {dong["Hồ sơ xong"]!r}')

    def test_t3_204b_dung_lai_chi_muc_van_ghi_phien_khong_ai_doi(self, kg, b4, tmp_path):
        """T3-204b control: không ai ghi xen giữa lúc chụp và lúc ghi → --dung-lai-chi-muc vẫn ghi đè dòng (sửa chỉ mục lệch) và thêm phiên
        chưa có dòng."""
        k, b = _tiep_nhan(kg, ['HS01'])
        trang_thai.ghi(k, b, DB, {'p1': {'Bước 4': 'sai tay 01/01 00:00'}})
        truoc = trang_thai.doc(k, b, DB)
        kq = trang_thai.ghi(k, b, DB, {'p1': {'Bước 4': 'đã tiếp nhận 29/10 10:00', 'Số hồ sơ': 1}, 'p2': {'Bước 1': 'xong 29/10 09:00'}},
                            truoc=truoc)
        dong = trang_thai.doc(k, b, DB)
        assert not kq.xung_dot and dong['p1']['Bước 4'] == 'đã tiếp nhận 29/10 10:00' and dong['p2']['Bước 1'] == 'xong 29/10 09:00'


# ======================================================================== từ test_rs_c5a_viec_nen.py
def kho_cua_c5a_viec_nen(mc, email, may='MAY01'):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email), cho_chi_muc=0)


def gui_yeu_cau(mc, ten='cu.json'):
    """Kho có file đầu ra cũ t/p/dot/p1/<ten>; An gửi yêu cầu 'thung_rac' bỏ nó → (TepKho yêu cầu, đường dẫn file cần bỏ)."""
    ra = kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT').ghi_bytes(f'{DB}/dot/p1/{ten}', b'{}')
    t = yeu_cau.gui(kho_cua_c5a_viec_nen(mc, AN), 'thung_rac', [{'id': ra.id, 'duong_dan': ra.duong_dan}], 'rà soát T3c')
    return t, ra.duong_dan


# ---------------------------------------------------------------- (7) lượt kẹt → mọi máy báo việc nền không cập nhật
class _GioDrive:
    """datetime giả cho kho/dung_luong: now() lấy theo giờ Drive giả để tiến giờ được trong test."""
    mc = None

    @classmethod
    def now(cls, tz=None):
        return cls.mc.gio

    strptime = staticmethod(datetime.strptime)


class TestC5aViecNen:
    """Rà soát C5a — việc nền máy quản trị (scripts/kho_nhan_so_huu.py + scripts/kho/yeu_cau.py) trên Drive giả, không mạng (chép từ
    hunter T3c): hai lượt chồng một yêu cầu (T3-301), một lỗi Drive không chặn cả lượt (T3-302, T3-303), file yêu cầu mang gk=yeu_cau
    ngay lúc tạo (T3-304). Docstring ghi ID và hành vi ĐÚNG mong đợi."""

    @pytest.fixture
    def mc(self, tmp_path, monkeypatch):
        """Drive giả: địa bàn t/p và _he_thong của kho, chia sẻ (writer) cho An."""
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
        m = MayChuGia(KHO)
        m.goc = m.tao_goc()
        k = kho_cua_c5a_viec_nen(m, KHO, 'MAYQT')
        for p in (DB, '_he_thong'):
            m.chia_se(k.dam_bao_diem_vao(p).id, AN, 'writer')
        return m

    # ---------------------------------------------------------------- (1) hai lượt chồng lên một yêu cầu
    @pytest.mark.ngoai_goi
    def test_T3_301_hai_luot_viec_nen_chong_lan_mot_yeu_cau_khong_lam_ket_moi_luot_sau(self, mc, monkeypatch, capsys):
        """A.xung_dot_luong#4 / A.trang_thai_chung#14 (kho_nhan_so_huu.py:65-106, kho/yeu_cau.py:44-51,97-111 @6e7ed15):
        lượt lịch Task Scheduler và lượt tay (▶ Chạy ngay trang Quản trị / CLI) cùng liệt kê MỘT yêu cầu đang chờ; lượt A làm xong và dời
        sang da_xu_ly/; lượt B làm tiếp theo danh sách đã liệt kê: thấy người sửa cuối là kho nên từ chối, ghi_bytes TẠO LẠI file ở
        _he_thong/yeu_cau/, rồi di_chuyen sang da_xu_ly/ đã có cùng tên.
        ĐÚNG mong đợi: lượt B không ném lỗi ra ngoài (yêu cầu đã dời thì bỏ qua), _he_thong/yeu_cau/ không còn file lạ, và lượt C
        10 phút sau chạy trọn (mã 0)."""
        import kho_nhan_so_huu
        gui_yeu_cau(mc)
        kA, kB = kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT'), kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT')
        rao = threading.Barrier(2, timeout=30)
        a_xong = threading.Event()
        goc = yeu_cau.cho_xu_ly

        def cho_xu_ly_chong(kho):
            ds = goc(kho)
            rao.wait()                                       # cả hai lượt đã liệt kê cùng một yêu cầu
            if kho is kB:
                assert a_xong.wait(30)                       # B làm tiếp sau khi A đã dời yêu cầu sang da_xu_ly/
            return ds
        monkeypatch.setattr(yeu_cau, 'cho_xu_ly', cho_xu_ly_chong)
        kq = {}

        def luot(ten, k):
            try:
                kq[ten] = kho_nhan_so_huu.main([], kho=k)
            except BaseException as e:                       # noqa: BLE001 — lỗi nào nổi ra cũng là bằng chứng
                kq[ten] = repr(e)
            finally:
                if ten == 'A':
                    a_xong.set()
        tA, tB = threading.Thread(target=luot, args=('A', kA)), threading.Thread(target=luot, args=('B', kB))
        tA.start()
        tB.start()
        tA.join(60)
        tB.join(60)
        monkeypatch.setattr(yeu_cau, 'cho_xu_ly', goc)
        out_ab = capsys.readouterr().out
        assert not tA.is_alive() and not tB.is_alive() and kq['A'] == 0, (kq, out_ab)
        mc.tien_gio(600)                                     # lượt C theo lịch, 10 phút sau
        ma_c = kho_nhan_so_huu.main([], kho=kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT'))
        out_c = capsys.readouterr().out
        con_cho = [t.duong_dan for t, _ in yeu_cau.cho_xu_ly(kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT'))]
        assert (kq['B'], ma_c, con_cho) == (0, 0, []), \
            f'lượt B mã {kq["B"]!r}; lượt C mã {ma_c}; yêu cầu còn chờ {con_cho}\n--- A+B ---\n{out_ab}\n--- C ---\n{out_c}'

    # ---------------------------------------------------------------- (2) một lỗi ở xu_ly chặn cả lượt
    @pytest.mark.ngoai_goi
    def test_T3_302_loi_di_chuyen_mot_yeu_cau_khong_chan_phan_con_lai_cua_luot(self, mc, monkeypatch, capsys):
        """A.mau_rui_ro#13 (kho_nhan_so_huu.py:76; kho/yeu_cau.py:106-111 chỉ bắt KhoLoi trong _bo_mot, không bắt ở ghi_bytes /
        di_chuyen): một lỗi Drive lúc ghi kết quả hay dời MỘT yêu cầu nổi lên mot_luot → _chay in ✗ và thoát 1 ngay.
        ĐÚNG mong đợi: yêu cầu lỗi được báo ✗ (mã thoát 1) nhưng yêu cầu còn lại vẫn được làm, lượt vẫn siết khóa, dọn khóa và ghi
        dung_luong.json (mọi máy đọc để biết việc nền còn sống)."""
        import kho_nhan_so_huu
        t1, p1 = gui_yeu_cau(mc, 'cu1.json')
        t2, p2 = gui_yeu_cau(mc, 'cu2.json')
        dau, sau = sorted([(t1, p1), (t2, p2)], key=lambda x: x[0].duong_dan)     # xu_ly làm theo tên: yêu cầu đầu lỗi
        k = kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT')
        goc = k.di_chuyen

        def di_chuyen_loi(cu, moi, **kw):
            if cu == dau[0].duong_dan:
                raise KhoMatKetNoi('Drive giả: mất kết nối lúc dời yêu cầu thứ nhất')
            return goc(cu, moi, **kw)
        monkeypatch.setattr(k, 'di_chuyen', di_chuyen_loi)
        ma = kho_nhan_so_huu.main([], kho=k)
        out = capsys.readouterr().out
        assert ma == 1 and '✗' in out, out
        kk = kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT')
        ban_ghi = dung_luong.doc_ban_ghi_kho(kk)
        da_bo_sau = kk.thong_tin(sau[1]) is None
        assert ban_ghi is not None and da_bo_sau, \
            f'yêu cầu thứ hai {"đã làm" if da_bo_sau else "CHƯA làm"}; dung_luong.json {"có" if ban_ghi else "KHÔNG được ghi"}\n{out}'

    @pytest.mark.ngoai_goi
    def test_T3_303_luot_ket_lam_buoc0_moi_may_bao_viec_nen_khong_cap_nhat(self, mc, monkeypatch, capsys):
        """A.trang_thai_chung#15 (kho_nhan_so_huu.py:102-105; kho/dung_luong.py:73-91): dung_luong.json chỉ được ghi ở CUỐI lượt; lượt
        kẹt ở bước yêu cầu (xem T3_302) thì mốc 'luc' đứng lại dù việc nền vẫn chạy 10 phút một lần.
        ĐÚNG mong đợi: sau các lượt có một yêu cầu hỏng, Bước 0 ở máy người làm vẫn thấy việc nền còn sống (không có dòng
        'Máy quản trị không cập nhật từ …')."""
        import kho_nhan_so_huu
        _GioDrive.mc = mc
        monkeypatch.setattr(dung_luong, 'datetime', _GioDrive)
        assert kho_nhan_so_huu.main([], kho=kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT')) == 0           # lượt lành: có bản ghi dung lượng
        luc_0 = dung_luong.doc_ban_ghi_kho(kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT')).luc
        t, _ = gui_yeu_cau(mc, 'hong.json')
        for _ in range(3):                                                               # ba lượt sau, mỗi lượt 40 phút
            mc.tien_gio(40 * 60)
            k = kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT')
            goc = k.di_chuyen

            def di_chuyen_loi(cu, moi, goc=goc, **kw):
                if cu.startswith(yeu_cau.THU_MUC + '/') and '/da_xu_ly/' not in cu:
                    raise KhoMatKetNoi('Drive giả: dời yêu cầu thất bại')
                return goc(cu, moi, **kw)
            monkeypatch.setattr(k, 'di_chuyen', di_chuyen_loi)
            kho_nhan_so_huu.main([], kho=k)
        capsys.readouterr()
        dong = []
        kiem_tra._dung_luong_kho(lambda lv, msg: dong.append(f'{lv} {msg}'), kho_cua_c5a_viec_nen(mc, AN), mc.gio)
        canh_bao = [d for d in dong if 'không cập nhật' in d]
        luc_cuoi = dung_luong.doc_ban_ghi_kho(kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT')).luc
        assert not canh_bao and luc_cuoi != luc_0, f'Bước 0 máy người làm in: {dong}; mốc dung lượng {luc_0} → {luc_cuoi}'

    # ---------------------------------------------------------------- (6) khe gk=nhi_phan trước khi đổi gk=yeu_cau
    def test_T3_304_de_nghi_so_huu_xen_giua_tao_file_yeu_cau_va_doi_gk(self, mc, monkeypatch):
        """A.mau_rui_ro#33 (kho/yeu_cau.py:39-40 @6e7ed15): file yêu cầu sinh ra với gk=nhi_phan (kho.ghi_bytes) rồi mới sửa gk=yeu_cau
        bằng lời gọi thứ hai. Nếu de_nghi_cua_toi của một job khác cùng Gmail (chay_tren_kho._ket_thuc) chạy xen và lượt việc nền nhận sở
        hữu ngay sau đó, file yêu cầu đổi chủ sang kho → nguoi_gui_that trả None → yêu cầu bị từ chối.
        ĐÚNG mong đợi (docstring kho/yeu_cau.py): file yêu cầu KHÔNG BAO GIỜ được đề nghị / nhận sở hữu; chủ file vẫn là An; yêu cầu 'xong'."""
        kk = kho_cua_c5a_viec_nen(mc, KHO, 'MAYQT')
        ra = kk.ghi_bytes(f'{DB}/dot/p1/cu.json', b'{}')
        an = kho_cua_c5a_viec_nen(mc, AN)
        goc = an.ghi_bytes

        def ghi_bytes_xen(p, b, **kw):
            t = goc(p, b, **kw)
            so_huu.de_nghi_cua_toi(an)                       # job khác của An kết thúc đúng khe này: đề nghị mọi file gk của mình
            so_huu.nhan_so_huu(kk.dr, KHO)                   # lượt việc nền nhận sở hữu ngay sau
            return t
        monkeypatch.setattr(an, 'ghi_bytes', ghi_bytes_xen)
        t = yeu_cau.gui(an, 'thung_rac', [{'id': ra.id, 'duong_dan': ra.duong_dan}])
        chu = mc.files[t.id]['owner']
        ket = yeu_cau.xu_ly(kk)[0]['ket_qua'][0][1]
        assert (chu, ket) == (AN, 'xong'), f'chủ file yêu cầu: {chu}; kết quả xử lý: {ket}'


# ======================================================================== từ test_rs_c5a_bang.py
class TestC5aBang:
    """Rà soát C5a — bảng Google Sheets (scripts/kho/bang.py) khi hai bên cùng ghi (chép từ hunter T3c): Bước 2 ghi Sheet trực tiếp sau
    khi khóa hết hạn (nhân dòng, T3-305), thêm dòng song song khác khóa (control F-09, T3-306). Drive giả + Sheets giả, không mạng."""

    @pytest.fixture
    def kg(self, dia_ban_tam, monkeypatch):
        """Kho giả có địa bàn t/p chia cho An và Bình; Sheets giả dựng bảng từ nội dung Drive giả."""
        monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
        mc = MayChuGia(KHO)
        mc.goc = mc.tao_goc()
        kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
        for p in (DB, '_he_thong'):                                  # _he_thong: thư mục khóa thuê _he_thong/khoa
            kk.dam_bao_diem_vao(p)
            for email in (AN, BINH):
                chia_se.cap_quyen(kk, p, email)
        ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

        def mo(email=AN, may='MAY_A'):
            k = Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=f'job_{may}'), cho_chi_muc=0)
            return k, B.Bang(ms.ket_noi(email), k.ai, KHO)
        monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: mo())
        return SimpleNamespace(mc=mc, ms=ms, mo=mo, kk=kk)

    # ---------------------------------------------------------------- (3) hai Bước 2 sau khi khóa hết hạn
    def test_T3_305_hai_buoc2_sau_khoa_het_han_nhan_dong_so(self, kg, monkeypatch):
        """A.xung_dot_luong#2 / A.khoa#3 (2_gcn_tracker.py:308-341 ghi Sheet trực tiếp; chay_tren_kho.py:104-110 chỉ kiểm con_giu trước
        khi ĐẨY file): bộ chạy máy A giữ khóa <db>:theo_doi; máy A ngủ / mất mạng quá TTL (600 s) giữa lần đọc sổ và lần thêm dòng → khóa hết
        hạn, máy B giành được khóa và chạy Bước 2 trọn với cùng nguồn; máy A tỉnh, thêm dòng theo danh sách đã đọc.
        ĐÚNG mong đợi: sổ không có 'Mã tờ-thửa' trùng (Bước 2 kiểm còn giữ khóa trước khi ghi Sheet, hoặc them_dong đọc lại khóa ngay
        trước values.append)."""
        T = load_script('2_gcn_tracker.py')
        kA, _ = kg.mo(AN, 'MAY_A')
        kB, _ = kg.mo(BINH, 'MAY_B')
        kh_a = khoa.gianh_khoa(kA, f'{DB}:theo_doi', cho=0)
        assert kh_a is not None
        kg.mc.tien_gio(khoa.TTL + 1)                                 # máy A ngủ quá hạn khóa, nhịp tim không gia hạn
        kh_b = khoa.gianh_khoa(kB, f'{DB}:theo_doi', cho=0)
        assert kh_b is not None and not khoa.con_giu(kA, kh_a)      # B giành được; A đã mất khóa nhưng script của A không biết
        goc = B.Bang._them
        da_xen = []

        def them_xen(self, ref, cd, dong, tieu_de, kq, khoa_=None):
            if not da_xen:                                           # A vừa đọc sổ, chưa thêm dòng: B chạy trọn Bước 2 cùng nguồn
                da_xen.append(1)
                monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: kg.mo(BINH, 'MAY_B'))
                T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
            return goc(self, ref, cd, dong, tieu_de, kq, khoa_)
        monkeypatch.setattr(B.Bang, '_them', them_xen)
        monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: kg.mo(AN, 'MAY_A'))
        T.chay_tren_kho(nguon(('1_1',), ('1_2',)))                  # máy A tỉnh, tiếp tục với danh sách đã đọc
        monkeypatch.setattr(B.Bang, '_them', goc)
        k, b = kg.mo()
        t = k.thong_tin(SO)
        ma = [r[1] for r in kg.ms.gia_tri(t.id, T.TRACKER_SHEET)[1:]]
        # hiện tượng tiếp theo: trang Sổ theo dõi / Bước 2 lần sau upsert theo khóa bị từ chối vì khóa trùng
        kq = b.upsert_theo_khoa(B.BangRef(t.id, T.TRACKER_SHEET), T.cot_sheets(), 'Mã tờ-thửa', [{'Mã tờ-thửa': '1_1', 'TDP': 'X'}], cot_ghi=['TDP'])
        assert ma == sorted(set(ma)), f'Mã tờ-thửa trong sổ: {ma}; upsert sau đó: {kq.xung_dot}'

    # ---------------------------------------------------------------- (8) control: thêm dòng song song khác khóa
    def test_T3_306_control_them_dong_song_song_hai_nguoi_khac_khoa_khong_mat_dong(self, kg):
        """A.xung_dot_luong#19 (bang.py:292-323 them_dong INSERT_ROWS + batchUpdate đặt lại định dạng, control F-09): hai người cùng
        them_dong các khóa KHÁC nhau, cả hai đọc bảng xong rồi mới cùng values.append.
        ĐÚNG mong đợi (control, xanh): không mất dòng, không nhân dòng, công thức có ở đúng các dòng vừa thêm."""
        COT = [Cot('Mã'), Cot('Ghi chú', chu=NGUOI_C5A_BANG), Cot('Kiểm tra', CONG_THUC, cong_thuc='=IF({Ghi chú}="","thiếu","")')]
        sid = kg.ms.tao('S1')
        ref = B.BangRef(sid, 'THEO DÕI')
        bk = B.Bang(kg.ms.ket_noi(KHO), NguoiLam(may='MAYQT', email=KHO), KHO)
        assert bk.dam_bao_cau_truc(ref, COT, 1)
        rao = threading.Barrier(2, timeout=30)
        goc = B.Bang._them

        def them_cho(self, *a, **kw):
            rao.wait()                                               # cả hai đã đọc bảng, chưa ai append
            return goc(self, *a, **kw)
        B.Bang._them = them_cho
        kq, loi = {}, []
        try:
            def them(email):
                try:
                    _, b = kg.mo(email, f'MAY_{email[0].upper()}')
                    kq[email] = b.them_dong(ref, COT, [{'Mã': f'{email[0]}_1'}, {'Mã': f'{email[0]}_2'}], khoa='Mã')
                except BaseException as e:                           # noqa: BLE001
                    loi.append(repr(e))
            ts = [threading.Thread(target=them, args=(e,)) for e in (AN, BINH)]
            for t in ts:
                t.start()
            for t in ts:
                t.join(60)
        finally:
            B.Bang._them = goc
        assert not loi, loi
        g = kg.ms.gia_tri(sid, 'THEO DÕI')
        assert sorted(r[0] for r in g[1:]) == ['a_1', 'a_2', 'b_1', 'b_2'] and len(g) == 5
        for so in range(2, 6):
            assert kg.ms.o(sid, f"'THEO DÕI'!C{so}").get('f', '').startswith('=IF('), (so, kg.ms.o(sid, f"'THEO DÕI'!C{so}"))
        assert sorted(x for k in kq.values() for x in k.them) == ['a_1', 'a_2', 'b_1', 'b_2']


# ======================================================================== từ test_rs_c5a_phien_ban_tu_tang.py
DB_C5A_PHIEN_BAN_TU_TANG = 'bac_ninh/viet_yen'
P_C5A_PHIEN_BAN_TU_TANG = f'{DB_C5A_PHIEN_BAN_TU_TANG}/dot/p1/manifest.json'


def _drive_tu_tang(mc, fid):
    f = mc.files[fid]
    f['version'] += 1                         # modifiedTime giữ nguyên, nội dung giữ nguyên


def _chay(mc, keo_truoc_khi_tang):
    t = kho_cua(mc, BINH, 'MAY02').ghi_bytes(P_C5A_PHIEN_BAN_TU_TANG, b'{"phien": "p1", "buoc": 1}')     # job trước (máy Bình) vừa đẩy manifest
    if not keo_truoc_khi_tang:
        _drive_tu_tang(mc, t.id)
    vt = vung_tam.tao(3, 'p1', han_che_quyen=False)
    an = kho_cua(mc, AN, 'MAY01', viec=vt.job)
    dong_bo.keo(an, vt, [P_C5A_PHIEN_BAN_TU_TANG])                  # job sau (máy An) kéo manifest
    if keo_truoc_khi_tang:
        _drive_tu_tang(mc, t.id)              # vài giây sau Drive tự tăng version
    vt.cuc_bo(P_C5A_PHIEN_BAN_TU_TANG).write_bytes(b'{"phien": "p1", "buoc": 3}')                         # An chạy bước, sửa manifest
    da = dong_bo.day(an, vt, [f'{DB_C5A_PHIEN_BAN_TU_TANG}/dot/p1'])
    return da[P_C5A_PHIEN_BAN_TU_TANG], kho_cua(mc, KHO).doc_bytes(P_C5A_PHIEN_BAN_TU_TANG)


class TestC5aPhienBanTuTang:
    """Rà soát C5a (hunter T7, Drive giả) — Drive tự tăng `version` vài giây sau khi tạo file dù không ai sửa (modifiedTime giữ nguyên;
    ghi ở scripts/kho/kho.py:11-13 và mô phỏng bằng MayChuGia.tang_phien_ban_sau_tao — nhưng bản giả tăng NGAY ở lần đọc đầu tiên nên
    không bao giờ có lần đọc "trước khi tăng").

    T7-902 (đỏ): job kéo một file máy khác vừa tạo (trước khi Drive tự tăng) → gốc ba bên ghi phiên bản trước-tăng; job đẩy bản sửa →
    dong_bo.day thấy r.phien_ban != b['phien_ban'] (scripts/kho/dong_bo.py:158-161) → 'xung_dot': bản sửa thành file *.xung_dot_<máy>_*,
    file chính trên kho không được cập nhật, dù không ai khác sửa.
    Control (xanh): kéo SAU khi Drive đã tự tăng → 'cap_nhat' bình thường.
    """

    @pytest.fixture
    def mc(self, tmp_path, monkeypatch):
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        m = MayChuGia(KHO)
        m.goc = m.tao_goc()
        k = kho_cua(m, KHO)
        t = k.dam_bao_diem_vao(DB_C5A_PHIEN_BAN_TU_TANG)
        m.chia_se(t.id, AN, 'writer')
        m.chia_se(t.id, BINH, 'writer')
        m.tang_phien_ban_sau_tao = False          # Drive thật: tăng theo thời gian (~vài giây), không theo lần đọc
        return m

    def test_t7_902_keo_truoc_khi_drive_tu_tang_phien_ban_thi_day_thanh_xung_dot(self, mc):
        kq, tren_kho = _chay(mc, keo_truoc_khi_tang=True)
        assert (kq['hanh_dong'], tren_kho) == ('cap_nhat', b'{"phien": "p1", "buoc": 3}'), \
            f"không ai sửa manifest nhưng đẩy thành {kq['hanh_dong']} → {kq.get('dich')}"

    def test_t7_control_keo_sau_khi_drive_tu_tang_thi_cap_nhat(self, mc):
        kq, tren_kho = _chay(mc, keo_truoc_khi_tang=False)
        assert (kq['hanh_dong'], tren_kho) == ('cap_nhat', b'{"phien": "p1", "buoc": 3}')


# ======================================================================== từ test_rs_c5a_tao_dua.py
DB_C5A_TAO_DUA = 'bac_ninh/viet_yen'
CHO = 30


def _mc():
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    k = Kho(m.ket_noi(KHO), m.goc, KHO, NguoiLam(may='MAYK', email=KHO), cho_chi_muc=0)
    for p in (DB_C5A_TAO_DUA, '_he_thong'):
        t = k.dam_bao_diem_vao(p)
        m.chia_se(t.id, AN, 'writer')
        m.chia_se(t.id, BINH, 'writer')
    k.tao_thu_muc(khoa.THU_MUC_KHOA)
    m.tre_chi_muc = True                     # từ đây file mới chưa vào kết quả tìm kiếm cho tới khi test cho vào
    return m


def _xen_ke(mc, viec_an, viec_binh):
    """An tạo trước (A), Bình tạo sau (B). Chỉ mục: có B trước A. An liệt kê lần kiểm (chỉ thấy B); NGAY SAU đó A vào chỉ mục và
    Bình liệt kê lần kiểm (thấy cả A lẫn B); rồi An mới làm tiếp. viec_x(ngu) → kết quả của máy x; trả (kq_an, kq_binh, tạo)."""
    e_a_tao, e_b_tao, e_a_liet_ke, e_b_xong = (threading.Event() for _ in range(4))
    tao = {}
    trang = {'a_da_ngu': False}

    def ngu_a(_):
        trang['a_da_ngu'] = True
        e_a_tao.set()
        assert e_b_tao.wait(CHO)

    def ngu_b(_):
        mc._chua_lap.discard(tao['b'])      # bản của Bình vào chỉ mục trước bản của An
        e_b_tao.set()
        assert e_a_liet_ke.wait(CHO)
        mc.lap_chi_muc()                    # bản của An vào chỉ mục trước lần liệt kê kiểm của Bình

    an = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY01', email=AN), ngu=ngu_a)
    binh = Kho(mc.ket_noi(BINH), mc.goc, KHO, NguoiLam(may='MAY02', email=BINH), ngu=ngu_b)
    for x, kx in (('a', an), ('b', binh)):
        for ham in ('tao', 'tao_thu_muc'):
            goc = getattr(kx.dr, ham)

            def boc(*a, _goc=goc, _x=x, **kw):
                f = _goc(*a, **kw)
                if f.get('name') != 'khoa':
                    tao[_x] = f['id']
                return f
            setattr(kx.dr, ham, boc)
    liet_ke_that = an.dr.files_list

    def liet_ke_a(*a, **kw):
        ds = liet_ke_that(*a, **kw)
        if trang['a_da_ngu'] and not e_a_liet_ke.is_set():   # lần liệt kê kiểm của An (sau khi chờ chỉ mục)
            e_a_liet_ke.set()
            assert e_b_xong.wait(CHO)
        return ds
    an.dr.files_list = liet_ke_a
    kq = {}

    def chay_a():
        kq['a'] = viec_an(an)

    def chay_b():
        assert e_a_tao.wait(CHO)
        try:
            kq['b'] = viec_binh(binh)
        finally:
            e_b_xong.set()
    th = [threading.Thread(target=chay_a), threading.Thread(target=chay_b)]
    [t.start() for t in th]
    [t.join(CHO * 2) for t in th]
    return kq.get('a'), kq.get('b'), tao, an, binh


class TestC5aTaoDua:
    """Rà soát C5a (hunter T7, Drive giả) — tạo-đua khi chỉ mục tìm kiếm của Drive cập nhật KHÔNG đều: kết quả liệt kê của một máy có
    thư mục máy kia vừa tạo nhưng chưa có thư mục của chính mình (Drive nhất quán dần, mỗi lời gọi có thể rơi vào bản chỉ mục khác).

    - T7-901 (đỏ): Kho._tao_thu_muc_dua (scripts/kho/kho.py:205-213) chỉ tính thư mục của mình khi kết quả liệt kê RỖNG
      (`... or [moi]`). Thấy mỗi thư mục của máy kia thì coi máy kia thắng dù thư mục của mình tạo sớm hơn, bỏ thư mục của mình vào
      thùng rác; máy kia liệt kê ngay sau đó thấy cả hai, chọn đúng bản sớm nhất (của mình) và bỏ bản của nó → CẢ HAI thư mục vào
      thùng rác, mỗi máy tiếp tục ghi vào một thư mục đã ở thùng rác.
    - Control (xanh): khoa.gianh_khoa cùng thứ tự xen kẽ — luôn thêm khóa của mình khi chỉ mục chưa có (khoa.py:84-85) → đúng một
      bên thắng. trang_thai.mo (trang_thai.py:42-43) và dieu_phoi.ghi_dau (dieu_phoi.py:151-152) cũng có dòng thêm bản của mình này.

    Thứ tự xen kẽ dựng bằng threading.Event + móc ngu/files_list (không sleep làm bằng chứng; CHO chỉ chống treo).
    """

    def test_t7_901_chi_muc_mot_phan_ca_hai_thu_muc_tao_dua_vao_thung_rac(self):
        mc = _mc()
        p = f'{DB_C5A_TAO_DUA}/dot'
        ta, tb, tao, _, _ = _xen_ke(mc, lambda k: k.tao_thu_muc(p), lambda k: k.tao_thu_muc(p))
        som_nhat = tao['a']                                       # An tạo trước
        thay = {
            'hai_may_dung_chung_mot_thu_muc': ta.id == tb.id,
            'an_dung_ban_som_nhat': ta.id == som_nhat,
            'thu_muc_an_dung_con_ngoai_thung_rac': not mc.files[ta.id]['trashed'],
            'thu_muc_binh_dung_con_ngoai_thung_rac': not mc.files[tb.id]['trashed'],
            'so_thu_muc_dot_ngoai_thung_rac': sum(1 for f in mc.files.values() if f['name'] == 'dot' and not f['trashed']),
        }
        assert thay == {'hai_may_dung_chung_mot_thu_muc': True, 'an_dung_ban_som_nhat': True,
                        'thu_muc_an_dung_con_ngoai_thung_rac': True, 'thu_muc_binh_dung_con_ngoai_thung_rac': True,
                        'so_thu_muc_dot_ngoai_thung_rac': 1}

    def test_t7_901_hau_qua_file_ghi_sau_do_khong_ai_thay(self):
        """Sau khe trên: An ghi manifest vào 'dot' (thư mục An đang nhớ là bản đã ở thùng rác) — kho và máy khác dò lại không thấy."""
        mc = _mc()
        p = f'{DB_C5A_TAO_DUA}/dot'
        ta, tb, _, an, _ = _xen_ke(mc, lambda k: k.tao_thu_muc(p), lambda k: k.tao_thu_muc(p))
        mc.lap_chi_muc()                                          # chính Kho của An làm tiếp (đã nhớ ID 'dot' = ta.id)
        an.ghi_bytes(f'{p}/manifest.json', b'{"phien": 1}')
        mc.lap_chi_muc()
        kho = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYK', email=KHO), cho_chi_muc=0)
        assert kho.thong_tin(f'{p}/manifest.json') is not None, 'manifest An vừa ghi không tìm thấy từ máy khác (thư mục ở thùng rác)'

    def test_t7_control_gianh_khoa_cung_xen_ke_dung_mot_ben_thang(self):
        mc = _mc()
        ten = f'{DB_C5A_TAO_DUA}:theo_doi'
        ka, kb, tao, _, _ = _xen_ke(mc, lambda k: khoa.gianh_khoa(k, ten, ngu=k.ngu), lambda k: khoa.gianh_khoa(k, ten, ngu=k.ngu))
        assert (ka is not None, kb is None) == (True, True)
        assert ka.id == tao['a'] and mc.files[tao['b']]['trashed'] and not mc.files[tao['a']]['trashed']


# ======================================================================== từ test_rs_c5b_ghi_tam.py
XBD = load_script('xuat_ban_do.py')


# ---------------------------------------------------------------- T4-106: _ghi_json của xuat_ban_do
class _CongDoiTen:
    """Ép lịch tại os.replace(.tmp → <ten_dich>): luồng tới chỗ đổi tên báo Event rồi chờ cổng riêng của mình; cả hai đã lưu .tmp
    thì cho A đổi tên xong trước rồi mới tới B (lịch tuần tự tất định)."""

    def __init__(self, monkeypatch, ten_dich):
        self.ten, self.cong, self.toi, self.goc = ten_dich, {}, {}, os.replace
        monkeypatch.setattr(os, 'replace', self._replace)

    def _replace(self, src, dst):
        if Path(dst).name == self.ten:
            ten = threading.current_thread().name
            self.toi[ten].set()
            assert self.cong[ten].wait(timeout=20), 'cổng không mở'
        return self.goc(src, dst)

    def chay(self, viec_a, viec_b):
        """A chạy tới chỗ đổi tên (đã lưu .tmp) → B bắt đầu, chạy tới chỗ đổi tên → A đổi tên xong → B đổi tên. → {luồng: ngoại lệ}."""
        loi = {}

        def boc(ten, f):
            def _():
                try:
                    f()
                except BaseException as e:      # noqa: BLE001 — traceback người dùng sẽ thấy
                    loi[ten] = e
                    self.toi[ten].set()
            return _

        self.toi = {'A': threading.Event(), 'B': threading.Event()}
        self.cong = {'A': threading.Event(), 'B': threading.Event()}
        ta = threading.Thread(target=boc('A', viec_a), name='A', daemon=True)
        ta.start()
        assert self.toi['A'].wait(timeout=20), 'A không tới chỗ đổi tên'
        tb = threading.Thread(target=boc('B', viec_b), name='B', daemon=True)
        tb.start()
        assert self.toi['B'].wait(timeout=20), 'B không tới chỗ đổi tên'
        self.cong['A'].set()
        ta.join(timeout=20)
        self.cong['B'].set()
        tb.join(timeout=20)
        assert not ta.is_alive() and not tb.is_alive(), 'luồng treo'
        return {k: f'{type(v).__name__}: {v}' for k, v in loi.items()}


# ---------------------------------------------------------------- T4-107: báo cáo ngày, lịch và nút cùng lúc (hai tiến trình thật)
DRIVER_DAU = '''import importlib, os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
co, go, token = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
import config
config.KHO_TOKEN_FILES = {'nguoi': token / 'nguoi.dpapi', 'kho': token / 'kho.dpapi'}       # không bao giờ đụng token thật
config.KHO_EMAIL_MAC_DINH = config.KHO_GOC_ID_MAC_DINH = ''


def cho_cong():
    """Rendezvous: báo đã tới chỗ ghi, chờ test mở cổng (hạn 90 s)."""
    co.touch()
    het = time.time() + 90
    while not go.exists():
        if time.time() > het:
            raise SystemExit('rendezvous quá hạn')
        time.sleep(0.02)
'''


DRIVER_BAO_CAO_NGAY = DRIVER_DAU + '''
import bao_cao_ngay as BCN
_goc = os.replace


def cong(src, dst):
    cho_cong()                                  # đã write_bytes(BAO_CAO_HANG_NGAY…tmp) xong, sắp đổi tên
    return _goc(src, dst)


os.replace = cong
sys.exit(BCN.main(sys.argv[5:]))
'''


def _env(root, may, kho_tam):
    env = {k: v for k, v in os.environ.items() if k not in ('GTDD_DIA_BAN', 'GTDD_TDP', 'GTDD_KHO_VIEC', 'GTDD_KHO_VAI')}
    env.update({config.KHO_BACKEND_ENV: 'local', config.DATA_ROOT_ENV: str(root), config.KHO_TAM_ENV: str(kho_tam), 'GTDD_MAY': may,
                'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'})
    return env


def _tien_trinh(driver, root, may, co, go, *tham_so):
    token = root / 'token_khong_co'
    return subprocess.Popen([sys.executable, '-X', 'utf8', str(driver), str(SCRIPTS), str(co), str(go), str(token), *tham_so],
                            cwd=str(ROOT), env=_env(root, may, root / 'kho_tam'), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding='utf-8', errors='replace')


def _cho_co(tien_trinh, *co, han=90):
    """Chờ mọi tiến trình tới cổng (file-cờ); tiến trình chết trước khi tới cổng → fail ngay với output của nó."""
    het = time.time() + han
    while not all(c.exists() for c in co):
        for p in tien_trinh:
            if p.poll() is not None:
                out, err = p.communicate()
                raise AssertionError(f'tiến trình thoát {p.returncode} trước khi tới cổng:\n{out[-1500:]}\n{err[-1500:]}')
        assert time.time() < het, f'rendezvous quá hạn: thiếu {[c.name for c in co if not c.exists()]}'
        time.sleep(0.05)


def _ket_qua(p):
    out, err = p.communicate(timeout=120)
    return p.returncode, out, err


def _cay_dia_ban(root):
    """Cây data/ tạm như fixture dia_ban_tam (địa bàn t/p) dưới root — tiến trình con trỏ GTDD_DATA_ROOT vào đây."""
    config.tao_dia_ban('t', 'p', root=root)
    return config.duong_dan(root, 't/p', root_mau=config.PROJECT_ROOT)


ARGV_BD = ['--buoc', 'ban_do', '--dia-ban', DB, '--', 'xuat_ban_do.py', '--bo', 'sqh', '--dgn', 'kho:dau_vao/ban_do/sqh/DC81.dgn']


# ---------------------------------------------------------------- T3-307 / T4-102: data/cau_hinh.json ghi không nguyên tử
def _env_con(root, tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in (config.KHO_BACKEND_ENV, 'GTDD_DIA_BAN', 'GTDD_TDP')}
    env.update({config.DATA_ROOT_ENV: str(root), 'PYTHONUTF8': '1', 'GTDD_MAY': 'MAY_T3', config.KHO_TAM_ENV: str(tmp_path / 'GTDD_TAM')})
    return env


def _chay_con(ma, env):
    r = subprocess.run([sys.executable, '-X', 'utf8', '-c', f"import sys; sys.path.insert(0, {str(SCRIPTS)!r}); {ma}"],
                       env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip().splitlines()[-1]


def _la_cau_hinh(path):
    """File đích cau_hinh.json, hoặc file tạm của nó (cau_hinh.json.<…>.tmp) — hook bắt đúng lúc ĐANG GHI dù ghi thẳng hay qua tạm.
    (Bản hunter chỉ bắt tên cau_hinh.json; ghi qua file tạm thì hook không chạy — chính là hành vi đúng mong đợi.)"""
    return path.name.startswith(config.CAU_HINH_FILE_NAME)


class TestC5bGhiTam:
    """Rà soát C5b — ghi file qua tên tạm và kiểm phiên bản (T4-106, T4-107, T3-107, T3-307, T4-102; chép từ hunter T4a / T3a / T3c).

    Kỹ thuật (hunter): (i) trong tiến trình — hai luồng gọi thẳng hàm thuần, lịch ép tại os.replace bằng threading.Event; (ii) hai tiến
    trình THẬT — driver import module rồi bọc os.replace bằng cổng chờ file-cờ (rendezvous có hạn giờ), GTDD_DATA_ROOT tạm, KHO_BACKEND
    =local; (iii) hook Path.open: tiến trình / tab khác đọc đúng lúc đang ghi. Drive giả cho phần kho, không mạng."""

    def test_T4_106_xuat_ban_do_ghi_json_hai_ben_cung_to_FileNotFoundError(self, tmp_path, monkeypatch):
        """T4-106 (scripts/xuat_ban_do.py _ghi_json; 5_ban_do.py dang_doc; xuat_ban_do_ngam.py): _ghi_json ghi <tờ>.json.tmp cố định rồi
        os.replace, không bắt lỗi; xuất ngầm và 'Đọc lại' trên trang cùng ghi một tờ → bên đổi tên sau FileNotFoundError → cả lượt chết.
        MONG ĐỢI: hai bên cùng ghi một tờ không làm chết lượt (tên tạm riêng mỗi tiến trình).
        Khác bản hunter: hai bên là hai TIẾN TRÌNH (xuất ngầm và runner của trang) nên mỗi luồng của test mang một PID giả riêng."""
        pid_that = os.getpid
        monkeypatch.setattr(os, 'getpid', lambda: {'A': 1001, 'B': 1002}.get(threading.current_thread().name) or pid_that())
        p = tmp_path / 'ban_do' / 'bo' / '81.json'
        p.parent.mkdir(parents=True)
        cong = _CongDoiTen(monkeypatch, p.name)
        loi = cong.chay(lambda: XBD._ghi_json(p, {'to': 81, 'nguon': 'ngầm'}), lambda: XBD._ghi_json(p, {'to': 81, 'nguon': 'trang'}))
        assert p.exists() and not loi, f'bên bị traceback: {loi}'
        assert json.loads(p.read_text(encoding='utf-8'))['nguon'] == 'trang' and not list(p.parent.glob('*.tmp'))

    def test_T4_107_bao_cao_ngay_lich_va_nut_cap_nhat_hom_nay_hai_tien_trinh(self, tmp_path):
        """T4-107 (scripts/bao_cao_ngay.py NguonMay.ghi_bao_cao, _chay_may, --lich; 7_bao_cao_ngay.py nút Cập nhật hôm nay): chế độ máy
        không có khóa nào. Lượt Task Scheduler (`--lich`) và nút '▶ Cập nhật hôm nay' cùng ghi BAO_CAO_HANG_NGAY.tmp cố định rồi os.replace;
        bên đổi tên sau gặp FileNotFoundError — _chay_may chỉ bắt PermissionError/ValueError → traceback, mã 1 dù số liệu đã ghi.
        MONG ĐỢI: cả hai lượt kết thúc mã 0, file báo cáo mở được, không còn file tạm."""
        from test_bao_cao_ngay import THUA, _mau_gia, _phan_loai_gia
        root = tmp_path / 'root'
        d = _cay_dia_ban(root)
        _phan_loai_gia(config.thu_muc_dot('p1', d['DOT_DIR'])['PHAN_LOAI'], 'Bích Động', THUA, luc='2026-10-27T09:00:00')
        mau = tmp_path / 'mau.xlsx'
        _mau_gia(mau, ['Bích Động'])
        d['BAO_CAO_NGAY_DIR'].mkdir(parents=True)
        shutil.copy2(mau, d['BAO_CAO_NGAY_PATH'])
        driver = tmp_path / 'driver_bcn.py'
        driver.write_text(DRIVER_BAO_CAO_NGAY, encoding='utf-8')
        co1, co2, go1, go2 = tmp_path / 'co1', tmp_path / 'co2', tmp_path / 'go1', tmp_path / 'go2'
        p1 = _tien_trinh(driver, root, 'MAY_T1', co1, go1, '--dia-ban', 't/p', '--khong-tinh-lai')     # nút trên trang (runner)
        p2 = _tien_trinh(driver, root, 'MAY_T2', co2, go2, '--lich', '--khong-tinh-lai')                # lượt Task Scheduler
        _cho_co([p1, p2], co1, co2)                                   # cả hai đã ghi file tạm xong, đang chờ đổi tên
        go1.touch()
        rc1, out1, err1 = _ket_qua(p1)                                # nút đổi tên xong trước (lịch tuần tự — tất định), rồi tới lịch
        go2.touch()
        rc2, out2, err2 = _ket_qua(p2)
        log_lich = '\n'.join(f.read_text(encoding='utf-8')[-600:] for f in (d['HE_THONG_DIR'] / 'bao_cao_ngay').glob('*.log'))
        openpyxl.load_workbook(d['BAO_CAO_NGAY_PATH']).close()                                          # file đích vẫn mở được
        assert (rc1, rc2) == (0, 0), (f'nút: mã {rc1}\n{out1[-800:]}\n{err1[-1200:]}\n--- lịch: mã {rc2}\n{out2[-800:]}\n{err2[-1200:]}\n'
                                      f'--- log lịch:\n{log_lich}')
        assert not list(d['BAO_CAO_NGAY_DIR'].glob('*.tmp'))
        assert json.loads((d['BAO_CAO_NGAY_DIR'] / 'bao_cao_ngay.json').read_text(encoding='utf-8'))['tdp']

    @pytest.fixture
    def mc(self, tmp_path, monkeypatch):
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setenv('GTDD_MAY', 'MAY_T3')
        monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
        monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
        m = MayChuGia(KHO)
        m.goc = m.tao_goc()
        k = kho_cua(m, KHO)
        for p in (DB, '_he_thong'):
            fid = k.dam_bao_diem_vao(p).id
            m.chia_se(fid, AN, 'writer')
            m.chia_se(fid, BINH, 'writer')
        k.ghi_bytes(f'{DB}/dau_vao/excel/TDP X.xlsx', b'excel tdp')
        return m

    def test_control_doi_dgn_tren_kho_giua_luc_may_khac_keo_thi_tai_ban_hien_tai(self, mc, capsys):
        """CONTROL (hunter T3a): máy An kéo DC81.dgn về (Đọc bản đồ) đúng lúc Bình tải bản .dgn mới cùng tên lên từ trình duyệt
        (kho_ui._day ghi_de=True → tai_len neu_phien_ban=None). Kho.tai_ve kiểm sha256 theo siêu dữ liệu vừa đọc → lệch → đọc lại một
        lần rồi tải bản hiện tại (rà soát RV-2, 29/10/2026 — trước đó KhoLoi 'lệch sha256', bộ chạy dừng trước khi đọc): script đọc bản
        mới và bản gốc ghi đúng phiên bản + sha256 của bản đó — đường kéo-về vẫn có rào (không nhận nội dung mới với phiên bản cũ)."""
        import hashlib
        import chay_tren_kho
        from kho import vung_tam
        p = f'{DB}/dau_vao/ban_do/sqh/DC81.dgn'
        ky = kho_cua(mc, KHO)
        ky.ghi_bytes(p, b'dgn cu')
        an, binh = kho_cua(mc, AN, 'MAY01'), kho_cua(mc, BINH, 'MAY02')
        goc_doc, da_xen = an.dr.doc_noi_dung, []

        def xen(file_id, xuat_mime=None):                                   # giữa files.get (sha mong đợi) và alt=media — một lần
            if not da_xen:
                da_xen.append(1)
                binh.tai_len(b'dgn moi', p, neu_phien_ban=None)
            return goc_doc(file_id, xuat_mime)
        an.dr.doc_noi_dung = xen
        thay = []

        def chay(script, tham_so, vt, dia_ban):
            thay.append((vt.cuc_bo(p).read_bytes(), vt.trang_thai()['goc'][p]))
            return 0
        ma = chay_tren_kho.main(ARGV_BD, kho=an, chay=chay)
        out = capsys.readouterr().out
        assert ma == 0 and 'lệch sha256' not in out and vung_tam.con_sot() == []
        del an.dr.doc_noi_dung
        t = ky.thong_tin(p)
        assert ky.doc_bytes(p) == b'dgn moi' and len(thay) == 1 and thay[0][0] == b'dgn moi'
        assert thay[0][1]['phien_ban'] == t.phien_ban and thay[0][1]['sha256'] == hashlib.sha256(b'dgn moi').hexdigest()

    def test_t3_107_bao_cao_ngay_ghi_de_mau_vua_tai_len_giua_luc_tinh(self, mc, monkeypatch):
        """T3-107. bao_cao_ngay (lịch 2 giờ/lần ở máy quản trị, hoặc máy khác bấm Cập nhật) đọc BAO_CAO_HANG_NGAY.xlsx (mẫu T1) → tính
        (LibreOffice, hàng chục giây) → ghi lại. Giữa hai bước, file trên kho bị thay (mẫu mới T2 — trang tải mẫu chỉ hiện khi chưa có file
        nên đường thực tế là tải tay trên Drive web / máy khác). MONG ĐỢI: ghi_bao_cao kiểm phiên bản đã đọc → KhoXungDot, T2 còn nguyên.
        Trước khi sửa: báo cáo tính từ T1 đè mất T2 (chỉ còn trong lịch sử phiên bản Drive)."""
        from types import SimpleNamespace
        import bao_cao_ngay
        from kho import chuyen_doi
        from kho.loi import KhoXungDot
        ky = kho_cua(mc, KHO)
        p = f'{DB}/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}'
        ky.ghi_bytes(p, b'mau cu T1')
        ng = bao_cao_ngay.NguonKho(kho_cua(mc, AN, 'MAY01'), SimpleNamespace(sr=None), DB)
        assert ng.co_bao_cao() and ng.doc_bao_cao() == b'mau cu T1'          # bao_cao_ngay.chay đọc mẫu / báo cáo hiện có
        kho_cua(mc, BINH, 'MAY02').tai_len(b'mau moi T2', p, neu_phien_ban=None)
        monkeypatch.setattr(chuyen_doi, 'day_bang', lambda *a, **kw: None)       # bản xem Google Sheet: ngoài phạm vi test
        try:
            ng.ghi_bao_cao(b'bao cao tinh tu T1', {'phien_ban': 1})
            bi_chan = False
        except KhoXungDot:
            bi_chan = True
        nd = ky.doc_bytes(p)
        assert bi_chan and nd == b'mau moi T2', (f'mẫu mới vừa tải lên bị báo cáo tính từ mẫu cũ đè mất (bị chặn: {bi_chan}); '
                                                 f'kho giờ là {nd!r}')

    def test_control_t3_107_khong_ai_thay_file_thi_ghi_binh_thuong(self, mc, monkeypatch):
        """CONTROL: không ai thay file giữa lúc đọc và ghi → ghi đè tại chỗ (giữ ID) như trước; file tồn tại từ trước nên version Drive
        tự tăng sau khi tạo đã xong lúc đọc, không báo xung đột giả."""
        from types import SimpleNamespace
        import bao_cao_ngay
        from kho import chuyen_doi
        ky = kho_cua(mc, KHO)
        p = f'{DB}/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}'
        t0 = ky.ghi_bytes(p, b'mau T1')
        monkeypatch.setattr(chuyen_doi, 'day_bang', lambda *a, **kw: None)
        ng = bao_cao_ngay.NguonKho(kho_cua(mc, AN, 'MAY01'), SimpleNamespace(sr=None), DB)
        assert ng.co_bao_cao() and ng.doc_bao_cao() == b'mau T1'
        ng.ghi_bao_cao(b'bao cao', {'phien_ban': 1})
        t = ky.thong_tin(p)
        assert ky.doc_bytes(p) == b'bao cao' and t.id == t0.id

    def test_T3_307_ghi_cau_hinh_khong_nguyen_tu_tien_trinh_khac_doc_ra_local_va_mat_dia_ban(self, tmp_path, monkeypatch):
        """T3-307 (config.py luu_tdp/luu_dia_ban/luu_ten_dia_ban → Path.write_text; kho/__init__.py che_do() đọc CAU_HINH_FILE ở MỖI lần
        gọi; tiến trình con đọc cau_hinh.json lúc import config). write_text mở 'w' (cắt về 0 byte) rồi mới ghi; tiến trình khác đọc đúng
        khe đó nhận JSON rỗng → che_do()='local', DIA_BAN=None. Hai tiến trình thật, rendezvous: tiến trình cha giữ file đang ghi cho tới khi
        tiến trình con đọc xong. MONG ĐỢI: tiến trình con luôn đọc được 'drive' và 't/p' (ghi .tmp rồi os.replace)."""
        root = tmp_path / 'may'
        f = root / 'data' / config.CAU_HINH_FILE_NAME
        f.parent.mkdir(parents=True)
        f.write_text(json.dumps({'kho': 'drive', 'dia_ban': 't/p', 'tdp': {'t/p': 'Bích Động'}}), encoding='utf-8')
        goc_open = pathlib.Path.open
        con = {}
        ma = 'import config, kho, json; print(json.dumps({"che_do": kho.che_do(), "dia_ban": config.DIA_BAN}))'

        def open_xen(self, mode='r', *a, **kw):
            fh = goc_open(self, mode, *a, **kw)                      # 'w': file mở ghi (ghi thẳng: đích đã bị cắt về 0 byte tại đây)
            if _la_cau_hinh(self) and 'w' in mode and 'kq' not in con:
                con['kq'] = _chay_con(ma, _env_con(root, tmp_path))  # tiến trình con đọc trong khe ghi
            return fh
        monkeypatch.setattr(pathlib.Path, 'open', open_xen)
        try:
            config.luu_tdp('t/p', 'Bích Động 2', root=root)
        finally:
            monkeypatch.setattr(pathlib.Path, 'open', goc_open)
        sau = json.loads(f.read_text(encoding='utf-8'))
        assert sau['kho'] == 'drive' and sau['tdp']['t/p'] == 'Bích Động 2'
        assert 'kq' in con, 'hook không chạy'
        doc = json.loads(con['kq'])
        assert (doc['che_do'], doc['dia_ban']) == ('drive', 't/p'), f'tiến trình con đọc lúc file đang được ghi: {doc}'
        assert [x.name for x in f.parent.iterdir()] == [config.CAU_HINH_FILE_NAME]          # không sót file tạm

    def test_T4_102_doc_cau_hinh_dung_luc_dang_ghi_thay_file_rong(self, tmp_path, monkeypatch):
        """T4-102: ghi bằng Path.write_text = open('w') (cắt file về 0 byte) rồi write — không qua .tmp + os.replace. Tab khác / tiến trình
        con đọc đúng lúc giữa hai bước đó (config.chon_dia_ban, chon_tdp; kho.che_do) thấy file rỗng → None / '' / 'local'.
        MONG ĐỢI: người đọc luôn thấy bản cũ hoặc bản mới, không bao giờ thấy file rỗng."""
        root = tmp_path
        f = root / 'data' / config.CAU_HINH_FILE_NAME
        f.parent.mkdir(parents=True)
        f.write_text(json.dumps({'dia_ban': 't/p', 'kho': 'drive', 'tdp': {'t/p': 'Bích Động'}}, ensure_ascii=False), encoding='utf-8')
        monkeypatch.delenv(config.KHO_BACKEND_ENV, raising=False)          # chế độ kho đặt trong cau_hinh.json (kho/__init__.py)
        monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
        monkeypatch.delenv('GTDD_TDP', raising=False)
        monkeypatch.setattr(config, 'CAU_HINH_FILE', f)
        import kho
        assert config.chon_dia_ban(root) == 't/p' and kho.che_do() == 'drive' and config.chon_tdp('t/p', root) == 'Bích Động'

        thay = {}
        goc = pathlib.Path.open

        def mo(self, mode='r', *a, **k):
            fh = goc(self, mode, *a, **k)
            if _la_cau_hinh(self) and 'w' in mode and not thay:
                thay['dia_ban'] = config.chon_dia_ban(root)                # tab khác / tiến trình con đọc đúng lúc này
                thay['che_do'] = kho.che_do()
                thay['tdp'] = config.chon_tdp('t/p', root)
                thay['kich_co'] = f.stat().st_size
            return fh

        monkeypatch.setattr(pathlib.Path, 'open', mo)
        config.luu_ten_dia_ban('u/q', 'U', 'Q', root)                      # một tab tạo địa bàn có dấu
        assert thay, 'hook không chạy'
        assert json.loads(f.read_text(encoding='utf-8'))['dia_ban'] == 't/p'          # sau khi ghi xong thì file lành
        assert thay['dia_ban'] == 't/p', f'đọc giữa lúc ghi: dia_ban={thay["dia_ban"]!r} (file {thay["kich_co"]} byte)'
        assert thay['che_do'] == 'drive', f'đọc giữa lúc ghi: kho.che_do()={thay["che_do"]!r} — mất chế độ kho tạm thời'
        assert thay['tdp'] == 'Bích Động', f'đọc giữa lúc ghi: chon_tdp={thay["tdp"]!r}'


# ======================================================================== từ test_rs_c5b_tai_len.py
MB = 1024 * 1024


def _con_giu(m):
    return sum(len(f.data) for ds in m.file_storage.values() for f in ds.values())


@CAN_APPTEST
class TestC5bTaiLen:
    """Rà soát C5b — tải file từ trình duyệt lên kho (T9-204 bộ nhớ file tải lên, T7-105 tên chỉ khác hoa/thường). Drive + Sheets giả
    (fixture kg của test_giao_dien_kho), không mạng."""

    kg = staticmethod(test_giao_dien_kho.kg)

    # ---------------------------------------------------------------- T9-204: file tải lên nằm trong RAM tới khi đóng tab
    @pytest.fixture
    def mgr_chung(self, monkeypatch):
        """Một MemoryUploadedFileManager cho mọi lượt chạy — như máy chủ Streamlit thật (một trình quản lý cả tiến trình, chỉ bỏ file khi
        trình duyệt gửi DELETE lúc bấm ✕ hoặc khi phiên đóng). AppTest mặc định tạo trình quản lý mới mỗi lượt nên không thấy file cũ còn
        nằm lại."""
        from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager
        from streamlit.testing.v1 import local_script_runner as L
        m = MemoryUploadedFileManager('/mock/upload')
        monkeypatch.setattr(L, 'MemoryUploadedFileManager', lambda *a, **kw: m)
        return m

    def test_t9_204_tai_len_kho_xong_file_van_nam_trong_ram_tien_trinh(self, kg, mgr_chung):
        """T9-204 (tái lập phía máy chủ, tracemalloc). Trang Chạy bước Excel chế độ kho: chọn file 20 MB → '⬆ Tải lên kho'. _tai_len đổi
        key khung tải lên (tai_len_n + 1); bundle FileUploader của trình duyệt chỉ gọi DELETE khi bấm ✕ (không khi khung bị gỡ — xem
        test_control_t9_204_trinh_duyet_chi_xoa_file_khi_bam_x), nên bytes ở lại MemoryUploadedFileManager tới khi đóng tab. Người vận hành
        để tab mở cả ngày, tải 3–4 ZIP vài trăm MB → tiến trình Streamlit giữ vài GB. MONG ĐỢI: đẩy xong là bỏ file khỏi trình quản lý
        (như streamlit/elements/widgets/chat.py), RAM giữ lại không còn cỡ file."""
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        tracemalloc.start()
        try:
            truoc = tracemalloc.get_traced_memory()[0]
            at.get('file_uploader')[0].set_value(('TDP Bích Động.xlsx', bytes(20 * MB), 'application/octet-stream')).run()
            at.button(key='excel_tai_len_nut').click().run()
            assert not at.exception, at.exception
            assert any('TDP Bích Động.xlsx' in s.value and 'dau_vao/excel' in s.value for s in at.success), [s.value for s in at.success]
            at.run()                                                # lượt vẽ sau: khung tải lên mới (key khác), file cũ không còn ai dùng
            at.run()                                                # (Streamlit bỏ trạng thái của khung cũ sau một lượt không vẽ nó)
            gc.collect()
            giu = tracemalloc.get_traced_memory()[0] - truoc
        finally:
            tracemalloc.stop()
        print(f'\nsau khi tải lên xong: trình quản lý còn {_con_giu(mgr_chung) / MB:.1f} MB, tracemalloc giữ thêm {giu / MB:.1f} MB')
        assert _con_giu(mgr_chung) == 0, f'đẩy lên kho xong mà file vẫn nằm trong RAM tiến trình ({_con_giu(mgr_chung) / MB:.1f} MB)'
        # AppTest tự giữ một bản (khung tải lên giả của bộ test, ~20 MB); trước khi sửa trình quản lý của Streamlit giữ thêm một bản (~40 MB)
        assert giu < 30 * MB, f'RAM giữ thêm {giu / MB:.1f} MB sau khi tải lên xong'

    def test_rv5_o_tai_dgn_ban_do_tai_len_kho_xong_bo_file_khoi_ram(self, kg, mgr_chung, monkeypatch):
        """RV-5 (rà soát bản sửa T9-204): ô tải .dgn trang Bản đồ (key cố định up_dgn, on_change=_bat_dau_doc) chưa gọi
        kho_ui.bo_file_tai_len — tải lên kho và bắt đầu đọc xong, bytes .dgn vẫn nằm trong MemoryUploadedFileManager tới khi đóng tab.
        MONG ĐỢI: tải lên kho xong là bỏ file khỏi trình quản lý; .dgn đã lên kho, lệnh đọc chạy qua bộ chạy kho."""
        import json
        from core import runner as R
        from test_giao_dien_kho import BO_FILE, _RunnerGia
        kg.k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sqh', 'bo': {'sqh': {'ten': 'Sau QH'}}}).encode())
        r = _RunnerGia()
        monkeypatch.setattr(R, 'get_runner', lambda: r)
        kho_ui.lam_moi()
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        nd = bytes(5 * MB)
        next(f for f in at.get('file_uploader') if f.key == 'up_dgn').set_value(('DC81.dgn', nd, 'application/octet-stream')).run()
        assert not at.exception, at.exception
        print(f'\nsau khi tải .dgn lên kho: trình quản lý còn {_con_giu(mgr_chung) / MB:.1f} MB | lệnh: {r.goi}')
        assert kg.k.doc_bytes(f'{DB}/dau_vao/ban_do/sqh/DC81.dgn') == nd
        assert r.goi and r.goi[0][1] == 'chay_tren_kho.py' and 'kho:dau_vao/ban_do/sqh/DC81.dgn' in r.goi[0][2], r.goi
        assert _con_giu(mgr_chung) == 0, f'tải .dgn lên kho xong mà file vẫn nằm trong RAM tiến trình ({_con_giu(mgr_chung) / MB:.1f} MB)'

    def test_control_t9_204_trinh_duyet_chi_xoa_file_khi_bam_x(self):
        """CONTROL (đọc mã Streamlit đang cài): MemoryUploadedFileManager chỉ bỏ file ở remove_file / remove_session_files; bundle
        FileUploader có đúng một lời gọi deleteFile (nút ✕ của người dùng) — không có đường dọn khi khung tải lên bị gỡ."""
        import streamlit
        from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager as M
        src = inspect.getsource(M)
        bo_file = sorted(re.findall(r'def (\w+)\(self[^)]*\)[^:]*:\s*(?:"""[\s\S]*?"""\s*)?(?:#[^\n]*\n\s*)*with self\._lock:[\s\S]*?\.pop\(', src))
        js = glob.glob(os.path.join(os.path.dirname(streamlit.__file__), 'static', 'static', 'js', 'FileUploader.*.js'))
        n_delete = sum(open(p, encoding='utf-8', errors='replace').read().count('deleteFile') for p in js)
        assert set(bo_file) <= {'remove_file', 'remove_session_files'} and js and n_delete == 1, (bo_file, js, n_delete)

    def test_control_t9_tai_len_khong_sao_them_ban_trong_ram_va_don_tam(self, tmp_path, monkeypatch):
        """CONTROL (hunter T9b): phần mã của app khi tải lên: UploadedFile.getvalue() không sao chép, kho_ui._day ghi ra
        TemporaryDirectory gtdd_tai_len_* rồi dọn; Drive tải lên nối tiếp từng khối 8 MB → app không thêm bản thứ hai của file."""
        import tempfile
        from types import SimpleNamespace
        from streamlit.runtime.uploaded_file_manager import UploadedFile, UploadedFileRec
        tam = tmp_path / 'temp'
        tam.mkdir()
        monkeypatch.setattr(tempfile, 'tempdir', str(tam))
        nd = bytes(50 * MB)
        f = UploadedFile(UploadedFileRec(file_id='1', name='bo.zip', type='application/zip', data=nd),
                         SimpleNamespace(upload_url='', delete_url='', file_id='1'))
        da_gui = []

        class K:
            def tai_len(self, nguon, p, neu_phien_ban=None):
                with open(nguon, 'rb') as g:
                    for khoi in iter(lambda: g.read(8 * MB), b''):
                        da_gui.append(len(khoi))
        tracemalloc.start()
        try:
            tep = [(f.name, f.getvalue()) for f in [f]]
            assert tep[0][1] is nd
            assert kho_ui._day(K(), 'bo.zip', tep[0][1], 't/p/dau_vao/ho_so_quet/bo.zip') == ''
            dinh = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert sum(da_gui) == len(nd)
        assert dinh < 20 * MB, f'đỉnh {dinh / MB:.1f} MB'
        assert list(tam.iterdir()) == []

    # ---------------------------------------------------------------- T7-105: tên chỉ khác hoa/thường
    def test_t7_105_tai_ho_so_ten_khac_hoa_thuong_thanh_hai_file_keo_ve_de_nhau(self, kg):
        """tai_len_ho_so hứa 'tên đã có trên kho thì không đè' và dinh_danh.khoa_so_sanh ghi 'hai đường dẫn cùng khóa (casefold) không
        được cùng tồn tại trong kho' — nhưng trước khi sửa không ai dùng khoa_so_sanh: tải 'HS1-GCN.pdf' rồi 'hs1-GCN.pdf' (quét lại, gõ
        tên thường) được nhận cả hai (thư mục HS1/ và hs1/ trên Drive). Bộ chạy kéo bộ về vùng tạm Windows (không phân biệt hoa/thường) →
        hai file đè lên nhau, Bước 4 chỉ còn một bản, không cảnh báo."""
        from kho import dinh_danh as dd, dong_bo, ke_hoach, vung_tam
        kq1 = kho_ui.tai_len_ho_so('bo1', [('HS1-GCN.pdf', b'%PDF ban quet 1')])
        kq2 = kho_ui.tai_len_ho_so('bo1', [('hs1-GCN.pdf', b'%PDF ban quet 2')])
        tren_kho = [x.duong_dan for x in kg.k.liet_ke(f'{DB}/dau_vao/ho_so_quet/bo1', de_quy=True)
                    if x.kieu != dd.THU_MUC and x.duong_dan.lower().endswith('.pdf')]
        vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
        dong_bo.keo(kg.k, vt, [f'{DB}/dau_vao/ho_so_quet/bo1'])
        tren_may = sorted(str(f.relative_to(vt.cuc_bo(f'{DB}/dau_vao/ho_so_quet/bo1'))) for f in
                          vt.cuc_bo(f'{DB}/dau_vao/ho_so_quet/bo1').rglob('*.pdf'))
        noi_dung = sorted(f.read_bytes() for f in vt.cuc_bo(f'{DB}/dau_vao/ho_so_quet/bo1').rglob('*.pdf'))
        assert kq2[0][2] != '' or len(tren_may) == len(tren_kho), (
            f'lần 1: {kq1}; lần 2: {kq2} (không báo trùng); trên kho {len(tren_kho)} PDF {tren_kho}; kéo về vùng tạm còn '
            f'{len(tren_may)}: {tren_may} nội dung {noi_dung}')
        assert kq2[0][1] is None and 'chỉ khác hoa/thường' in kq2[0][2] and 'HS1-GCN.pdf' in kq2[0][2], kq2
        assert tren_kho == [f'{DB}/dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf'] and noi_dung == [b'%PDF ban quet 1']

    def test_t7_105_ho_so_moi_vao_thu_muc_ho_so_da_co_va_cung_lan_tai(self, kg):
        """T7-105: file khác của cùng hồ sơ gõ mã thường ('hs1-GT.pdf' khi đã có HS1/) vào đúng thư mục HS1/ đã có, không sinh hs1/; hai
        file chỉ khác hoa/thường trong CÙNG một lần tải thì file sau bị từ chối; Excel / .dgn cùng quy tắc."""
        from kho import dinh_danh as dd
        kho_ui.tai_len_ho_so('bo1', [('HS1-GCN.pdf', b'%PDF 1')])
        kq = kho_ui.tai_len_ho_so('BO1', [('hs1-GT.pdf', b'%PDF 2'), ('HS2-GCN.pdf', b'%PDF 3'), ('hs2-gcn.pdf', b'%PDF 4')])
        assert [(t, p) for t, p, _ in kq] == [('hs1-GT.pdf', f'{DB}/dau_vao/ho_so_quet/bo1/HS1/hs1-GT.pdf'),
                                              ('HS2-GCN.pdf', f'{DB}/dau_vao/ho_so_quet/bo1/HS2/HS2-GCN.pdf'), ('hs2-gcn.pdf', None)], kq
        assert 'chỉ khác hoa/thường' in kq[2][2]
        tren_kho = sorted(x.duong_dan for x in kg.k.liet_ke(f'{DB}/dau_vao/ho_so_quet', de_quy=True) if x.kieu != dd.THU_MUC)
        assert tren_kho == sorted([f'{DB}/dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf', f'{DB}/dau_vao/ho_so_quet/bo1/HS1/hs1-GT.pdf',
                                   f'{DB}/dau_vao/ho_so_quet/bo1/HS2/HS2-GCN.pdf'])
        assert kho_ui.tai_len_excel([('TDP A.xlsx', b'x')])[0][2] == ''
        assert 'chỉ khác hoa/thường' in kho_ui.tai_len_excel([('tdp a.xlsx', b'y')])[0][2]
        assert kho_ui.tai_len_dgn('sau_quy_hoach', [('DC81.dgn', b'd')])[0][2] == ''
        assert kho_ui.tai_len_dgn('sau_quy_hoach', [('DC81.dgn', b'd2')])[0][2] == ''          # cùng tên đúng chữ: thay file cũ như trước
        assert 'chỉ khác hoa/thường' in kho_ui.tai_len_dgn('sau_quy_hoach', [('dc81.dgn', b'd3')])[0][2]

    def test_t7_105_keo_ve_hai_duong_dan_chi_khac_hoa_thuong_bao_loi(self, kg):
        """T7-105 (dữ liệu đã lỡ có trên kho từ trước bản sửa, hoặc tải tay trên web): dong_bo.keo gặp hai đường dẫn chỉ khác hoa/thường
        → KhoLoi nêu cả hai, không âm thầm đè trên vùng tạm Windows."""
        from kho import dong_bo, ke_hoach, vung_tam
        from kho.loi import KhoLoi
        kg.k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf', b'%PDF 1')
        kg.k.ghi_bytes(f'{DB}/dau_vao/ho_so_quet/bo1/hs1/hs1-GCN.pdf', b'%PDF 2')
        vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
        with pytest.raises(KhoLoi, match='chỉ khác hoa/thường'):
            dong_bo.keo(kg.k, vt, [f'{DB}/dau_vao/ho_so_quet/bo1'])
