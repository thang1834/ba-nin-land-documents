"""Rà soát — MicroStation COM và tiến trình đọc bản đồ ngoài JobRunner.

Gộp ngày 02/11/2026 từ 2 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c5b_microstation.py
- test_rs_c5f_microstation.py"""

import json
import os
import subprocess
import sys
import time
from types import ModuleType

import pytest

from conftest import load_script, ROOT
from test_giao_dien_kho import DB as KDB
import test_giao_dien_kho

sys.path.insert(0, str(ROOT / 'ui'))

try:
    from streamlit.testing.v1 import AppTest  # noqa: E402
except ImportError:      # thiếu streamlit.testing: chỉ bỏ qua các lớp cần AppTest (trước 02/11/2026 là importorskip cả file)
    AppTest = None
CAN_APPTEST = pytest.mark.skipif(AppTest is None, reason='cần streamlit.testing.v1')


# ======================================================================== từ test_rs_c5b_microstation.py
TRANG_BAN_DO = ROOT / 'ui' / 'views' / '5_ban_do.py'


# ---------------------------------------------------------------- MicroStation giả (COM đơn thể hiện)
class _DgnGia:
    def __init__(self, path):
        self.path, self.dong = path, False

    def Close(self):
        self.dong = True


class _AppGia:
    def __init__(self, may, pid, cua_ai):
        self.may, self.pid, self.cua_ai = may, pid, cua_ai
        self.visible, self.mo, self.thoat = [], [], False

    @property
    def Visible(self):
        return not self.visible or self.visible[-1]

    @Visible.setter
    def Visible(self, v):
        self.visible.append(v)

    def OpenDesignFile(self, path, chi_doc):
        if self.thoat:
            raise RuntimeError((-2147023174, 'The RPC server is unavailable.', None, None))
        self.mo.append(path)
        return _DgnGia(path)

    def Quit(self):
        self.thoat = True
        self.may.song.pop(self.pid, None)


class _MayGia:
    """Các ustation.exe đang chạy trên máy giả; DispatchEx bám vào cái đang chạy (COM đơn thể hiện) hoặc sinh cái mới."""

    def __init__(self):
        self.song, self._pid = {}, 7000

    def mo_tay(self, cua_ai='người dùng'):
        """Người dùng tự mở MicroStation (bấm đúp .dgn / mở qua COM)."""
        self._pid += 4
        self.song[self._pid] = _AppGia(self, self._pid, cua_ai)
        return self.song[self._pid]

    def dispatch_ex(self, ten):
        assert ten == 'MicroStationDGN.Application'
        if self.song:
            return next(iter(self.song.values()))
        return self.mo_tay('lượt đọc')


# ---------------------------------------------------------------- T4-203: microstation.pid còn PID cũ
class ChanTaskkill:
    """Chặn mọi `taskkill` qua subprocess.run (ghi lại argv, trả mã 0, KHÔNG chạy); lệnh khác (tasklist…) chạy thật."""

    def __init__(self, monkeypatch):
        self.goi = []
        that = subprocess.run

        def gia(argv, *a, **kw):
            if argv and str(argv[0]).lower().startswith('taskkill'):
                self.goi.append([str(x) for x in argv])
                return subprocess.CompletedProcess(argv, 0, '', '')
            return that(argv, *a, **kw)
        monkeypatch.setattr(subprocess, 'run', gia)

    def nham(self, pid):
        return [g for g in self.goi if str(pid) in g]


# ---------------------------------------------------------------- T9-103: --dung sau khi đổi địa bàn
def _gia_run(goi):
    """subprocess.run giả: tasklist theo PID → python 515151 đang chạy; tasklist ustation.exe (CSV) → 424242 là ustation.exe (để
    tat_microstation_da_ghi — sau T4-203 chỉ tắt PID còn là ustation.exe — nhận ra); taskkill chỉ ghi lại."""
    def run(cmd, *a, **kw):
        goi.append(list(cmd))
        out = ''
        if cmd[0] == 'tasklist':
            out = ('"ustation.exe","424242","Console","1","50,000 K"' if 'IMAGENAME eq ustation.exe' in cmd
                   else 'python.exe                  515151 Console    1     10,000 K')
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr='')
    return run


def _dung_sau_khi_chuyen(cfg, monkeypatch, tmp_path, doi_dia_ban):
    root, mau = cfg.DATA_ROOT, cfg.PROJECT_ROOT
    cfg.tao_dia_ban('a', 'x', root=root)
    cfg.dat_dia_ban('a/x', root=root, root_mau=mau)                       # lần chạy ngầm được khởi chạy khi đang ở địa bàn A
    tm = cfg.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    (tm['JSON'] / 'microstation.pid').write_text('424242\n', encoding='utf-8')   # PhienMicroStation ghi PID ustation.exe ở đây
    ngam = load_script('xuat_ban_do_ngam.py')
    monkeypatch.setattr(ngam, 'PID_FILE', tmp_path / 'dang_chay.pid')
    ngam.PID_FILE.write_text('515151\tlog\n', encoding='utf-8')
    if doi_dia_ban:
        cfg.dat_dia_ban('t/p', root=root, root_mau=mau)                   # người dùng đổi địa bàn ở thanh bên
    goi = []
    monkeypatch.setattr(subprocess, 'run', _gia_run(goi))
    ngam.dung()
    return [c[2] for c in goi if c[0] == 'taskkill']


# ---------------------------------------------------------------- T4-201: trang Bản đồ không biết lần đọc ngầm
def _con_ghi(dich):
    """Tiến trình con python (ngoài JobRunner) ghi liên tục vào file dich — đóng vai xuat_ban_do.py do xuat_ban_do_ngam khởi chạy."""
    code = ('import sys, time, pathlib\np = pathlib.Path(sys.argv[1]); p.parent.mkdir(parents=True, exist_ok=True)\n'
            'while True:\n    p.write_text("x", encoding="utf-8")\n    time.sleep(0.05)\n')
    return subprocess.Popen([sys.executable, '-c', code, str(dich)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _to_json(so, thua=()):
    return {'to': so, 'nguon': f'DC{so}.dgn', 'xuat_luc': '2026-10-24T08:00:00', 'level_ranh': 'Level 10', 'loi': '', 'to_ung_vien': [so],
            'thong_ke': {'so_da_giac': len(thua), 'co_so_thua': len(thua), 'canh_cut': 0}, 'thua': list(thua)}


def _xuat_ngam(tmp_path, monkeypatch):
    """Module xuat_ban_do_ngam với LOG_DIR / PID_FILE (tính lúc import từ config) trỏ vào thư mục tạm của test."""
    import xuat_ban_do_ngam as XBN
    he = tmp_path / 'he_thong_ban_do'
    he.mkdir(exist_ok=True)
    monkeypatch.setattr(XBN, 'LOG_DIR', he)
    monkeypatch.setattr(XBN, 'PID_FILE', he / 'dang_chay.pid')
    return XBN, he


def _bo_co_dgn(cfg):
    tm = cfg.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    tm['DGN'].mkdir(parents=True)
    (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81)), encoding='utf-8')
    (tm['DGN'] / 'DC81.dgn').write_bytes(b'dgn 81')
    (tm['DGN'] / 'DC82.dgn').write_bytes(b'dgn 82')
    return tm


# ---------------------------------------------------------------- T4-203 (cùng mẫu): Hủy đọc chế độ kho và vùng tạm cũ
class _RunnerDoc:
    """JobRunner giả: bộ chạy kho đang đọc bản đồ (nhãn 'Đọc bản đồ'), bắt đầu lúc started_at."""

    def __init__(self, started_at):
        self.label, self.started_at, self.chay, self.dung = 'Đọc bản đồ', started_at, True, 0
        self.argv = ['chay_tren_kho.py', '--buoc', 'ban_do']

    def status(self):
        return {'running': self.chay, 'label': self.label, 'argv': list(self.argv), 'elapsed': '0 phút 5 giây',
                'returncode': None if self.chay else 1, 'log_file': ''}

    def is_running(self):
        return self.chay

    def finished_count(self):
        return 0 if self.chay else 1

    def tail(self, n=400):
        return ''

    def stop(self):
        self.dung += 1
        self.chay = False
        return True


def _huy_doc_kho(kg, monkeypatch, lech_giay, pid_script):
    """Trang Bản đồ chế độ kho đang đọc (runner giả bắt đầu lech_giay giây trước khi tạo vùng tạm; âm = vùng tạm có trước), một vùng
    tạm ban_do pha 'chay'; bấm Hủy. → (runner giả, các lệnh taskkill đã chặn)."""
    from datetime import datetime, timedelta
    import streamlit as st
    from core import ban_do as BD, runner as R
    from kho import ke_hoach, vung_tam
    k = kg.k
    k.ghi_bytes(f'{KDB}/ban_do/sau_quy_hoach/81.json', json.dumps(_to_json(81)).encode())
    k.ghi_bytes(f'{KDB}/ban_do/bo_ban_do.json', json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau QH'}}}).encode())
    monkeypatch.setattr(BD, 'ket_noi_kho', lambda: kg.mo())
    vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', pid_script=pid_script, tham_so=['--bo', 'sau_quy_hoach'])
    r = _RunnerDoc(datetime.now() - timedelta(seconds=lech_giay))
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    st.cache_data.clear()
    st.cache_resource.clear()
    at = AppTest.from_file(str(TRANG_BAN_DO), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    chan = ChanTaskkill(monkeypatch)
    at.button(key='btn_huy').click().run()
    assert not at.exception, at.exception
    return r, chan.goi


@CAN_APPTEST
class TestC5bMicrostation:
    """Rà soát C5b — MicroStation COM và tiến trình ngoài JobRunner (T9-901, T9-903, T4-203, T9-103, T4-201).

    Không có MicroStation thật: COM giả lập đúng tính chất V8i đã ghi nhận (config.BAN_DO_PHIEN_MS, docs/cac-buoc.md) — COM đơn thể
    hiện: DispatchEx khi đã có ustation.exe chạy thì trả về đúng tiến trình đó, không sinh tiến trình mới. Danh sách ustation.exe
    (doc_dgn._pid_ustation) lấy từ máy giả. Không gọi taskkill thật: subprocess.run bị chặn (ghi lại lệnh); tasklist chạy thật ở các test
    cần (chỉ đọc). Bối cảnh sống (MicroStation thật): kịch bản kich_ban_T9_microstation.py của hunter, cần người dùng kiểm lại trên máy."""

    kg = staticmethod(test_giao_dien_kho.kg)

    @pytest.fixture
    def may(self, monkeypatch):
        from ban_do import doc_dgn
        m = _MayGia()
        goi = ModuleType('win32com')
        goi.client = ModuleType('win32com.client')
        goi.client.DispatchEx = m.dispatch_ex
        monkeypatch.setitem(sys.modules, 'win32com', goi)
        monkeypatch.setitem(sys.modules, 'win32com.client', goi.client)
        monkeypatch.setattr(doc_dgn, '_pid_ustation', lambda: set(m.song))
        monkeypatch.setattr(doc_dgn, 'duong_dan_ansi', lambda p: str(p))
        return m

    def test_t9_901_dang_mo_microstation_doc_ban_do_khong_bam_khong_tat_phien_nguoi_dung(self, may, tmp_path):
        """T9-901. Người vận hành đang mở MicroStation (file A) — HUONG_DAN còn bảo mở .dgn trong MicroStation để kiểm rồi Đọc lại. Lượt
        đọc gọi DispatchEx: V8i COM đơn thể hiện trả về đúng MicroStation của người dùng (moi=False). Trước khi sửa: ẩn cửa sổ (Visible=False),
        OpenDesignFile đóng file A, __exit__ Quit() tắt MicroStation của người dùng không hỏi lưu.
        MONG ĐỢI: LoiMicroStation 'MicroStation đang mở…' ngay ở __enter__, không đụng Visible / file / Quit của phiên người dùng."""
        from ban_do import doc_dgn
        cua_toi = may.mo_tay()
        with pytest.raises(doc_dgn.LoiMicroStation, match='MicroStation đang mở'):
            with doc_dgn.PhienMicroStation(pid_dir=tmp_path) as ms:
                ms.mo(tmp_path / 'DC81.dgn')
        assert not cua_toi.thoat, 'lượt đọc đã Quit() MicroStation người dùng đang mở'
        assert cua_toi.visible == [] and cua_toi.mo == [], f'lượt đọc đã ẩn cửa sổ / mở file trong phiên người dùng: {cua_toi.visible} {cua_toi.mo}'
        assert not list(tmp_path.glob(doc_dgn.PID_MAU))             # PID người dùng không vào file PID (Hủy không tắt nó)

    def test_t9_901_xuat_ban_do_tuan_tu_bao_tung_file_va_ma_1(self, may, tmp_path, monkeypatch, capsys):
        """T9-901, đường trang Bản đồ: xuat_ban_do.py --bo … (không --phien-ms → BAN_DO_PHIEN_MS = 1, nhánh tuần tự). MONG ĐỢI: mỗi file báo
        '✗ MicroStation đang mở…', mã 1, MicroStation người dùng còn nguyên."""
        from ban_do import doc_dgn
        XB = load_script('xuat_ban_do.py')
        cua_toi = may.mo_tay()
        monkeypatch.setattr(doc_dgn, 'doc', lambda f, log=print, cach='dxf', pid_dir=None, ms=None: ms.mo(f) and {'doan': [], 'texts': []})
        dgn = tmp_path / 'dgn'
        dgn.mkdir()
        for ten in ('DC81.dgn', 'DC82.dgn'):
            (dgn / ten).write_bytes(b'dgn')
        ma = XB.main(['--dgn', str(dgn / 'DC81.dgn'), str(dgn / 'DC82.dgn'), '--out', str(tmp_path / 'json'), '--phien-ms', '1',
                      '--song-song', '1'])
        out = capsys.readouterr().out
        assert not cua_toi.thoat and cua_toi.mo == [] and cua_toi.visible == [], out
        assert ma == 1 and out.count('✗ MicroStation đang mở') == 2, out

    def test_t9_903_hai_luot_doc_cung_luc_luot_sau_khong_tat_microstation_cua_luot_truoc(self, may, tmp_path):
        """T9-903. Lượt 1 (xuất ngầm) đang đọc bằng MicroStation nó tự sinh (moi=True). Lượt 2 (Đọc lại trên trang / app khác) DispatchEx
        bám vào cùng tiến trình. Trước khi sửa: lượt 2 xong file thì Quit() → lượt 1 'MicroStation không mở được … RPC server is
        unavailable' cho mọi file còn lại. MONG ĐỢI: lượt 2 báo ngay LoiMicroStation, lượt 1 đọc tiếp được."""
        from ban_do import doc_dgn
        with doc_dgn.PhienMicroStation(pid_dir=tmp_path / 'luot1') as l1:
            assert l1.moi and doc_dgn.file_pid(tmp_path / 'luot1', l1.pid).exists()
            l1.mo(tmp_path / 'DC1.dgn')
            with pytest.raises(doc_dgn.LoiMicroStation, match='MicroStation đang mở'):
                with doc_dgn.PhienMicroStation(pid_dir=tmp_path / 'luot2') as l2:
                    l2.mo(tmp_path / 'DC9.dgn')
            assert l1.mo(tmp_path / 'DC4.dgn'), 'lượt 2 đã tắt MicroStation lượt 1 đang dùng'
            assert l1.app.mo == [str(tmp_path / 'DC1.dgn'), str(tmp_path / 'DC4.dgn')]
        assert l1.app.thoat and not may.song                        # lượt 1 xong: tắt đúng MicroStation nó sinh, xóa PID
        assert not list((tmp_path / 'luot1').glob(doc_dgn.PID_MAU))

    def test_control_t9_khong_co_microstation_luot_doc_tu_sinh_va_tu_tat(self, may, tmp_path):
        """CONTROL: máy không có MicroStation nào mở → lượt đọc sinh ustation riêng (moi=True), ẩn cửa sổ, ghi PID, đọc, Quit, xóa PID."""
        from ban_do import doc_dgn
        with doc_dgn.PhienMicroStation(pid_dir=tmp_path) as ms:
            assert ms.moi and ms.app.cua_ai == 'lượt đọc' and ms.app.visible == [False]
            assert doc_dgn.file_pid(tmp_path, ms.pid).read_text(encoding='utf-8').split() == [str(ms.pid), str(os.getpid())]
            ms.mo(tmp_path / 'DC81.dgn')
        assert ms.app.thoat and not may.song and not list(tmp_path.glob(doc_dgn.PID_MAU))

    def test_t4_203_tat_microstation_da_ghi_khong_kiem_pid_la_ustation(self, tmp_path, monkeypatch):
        """T4-203 (A.mau_rui_ro#79, A.khoa#71). microstation.pid còn PID cũ (máy treo / mất điện giữa lần đọc nên __exit__ không xóa dòng),
        nay Windows cấp lại cho tiến trình khác (ở đây: tiến trình test). Nút Hủy (5_ban_do.py) và --dung (xuat_ban_do_ngam.py) gọi
        tat_microstation_da_ghi: phải chỉ taskkill PID đang là ustation.exe (có sẵn _pid_ustation()). Trước khi sửa: taskkill /F mọi số."""
        from ban_do import doc_dgn
        (tmp_path / doc_dgn.PID_FILE).write_text(f'{os.getpid()}\n', encoding='utf-8')
        chan = ChanTaskkill(monkeypatch)
        doc_dgn.tat_microstation_da_ghi(tmp_path)
        assert not chan.nham(os.getpid()), f'taskkill /F nhắm vào PID {os.getpid()} không phải ustation.exe: {chan.goi}'
        assert not (tmp_path / doc_dgn.PID_FILE).exists()

    def test_control_t4_203_pid_dang_la_ustation_van_tat(self, tmp_path, monkeypatch):
        """CONTROL: PID trong microstation.pid đang là ustation.exe (tasklist giả) → vẫn taskkill /F, đếm 1, xóa file."""
        from ban_do import doc_dgn
        (tmp_path / doc_dgn.PID_FILE).write_text('4242\n', encoding='utf-8')
        monkeypatch.setattr(doc_dgn, '_pid_ustation', lambda: {4242})
        chan = ChanTaskkill(monkeypatch)
        assert doc_dgn.tat_microstation_da_ghi(tmp_path) == 1
        assert chan.goi == [['taskkill', '/PID', '4242', '/F']] and not (tmp_path / doc_dgn.PID_FILE).exists()

    def test_control_dung_cung_dia_ban_tat_ca_microstation(self, dia_ban_tam, monkeypatch, tmp_path):
        """CONTROL (xanh): không đổi địa bàn → --dung tắt cả python (515151) lẫn MicroStation đã ghi (424242)."""
        assert _dung_sau_khi_chuyen(dia_ban_tam, monkeypatch, tmp_path, doi_dia_ban=False) == ['515151', '424242']

    def test_t9_103_dung_sau_khi_doi_dia_ban_bo_sot_microstation(self, dia_ban_tam, monkeypatch, tmp_path):
        """T9-103. Đổi địa bàn giữa lúc chạy ngầm rồi --dung → mong đợi vẫn tắt MicroStation 424242 của lần chạy đó."""
        da_tat = _dung_sau_khi_chuyen(dia_ban_tam, monkeypatch, tmp_path, doi_dia_ban=True)
        print('\ntaskkill đã gọi:', da_tat)
        assert '424242' in da_tat, f'--dung chỉ tắt {da_tat}; MicroStation ngầm 424242 của địa bàn A còn sống, microstation.pid còn nằm lại'

    def test_t4_201_trang_ban_do_khong_biet_xuat_ngam_dang_chay(self, dia_ban_tam, tmp_path, monkeypatch):
        """T4-201 (A.xung_dot_luong#18, A.khoa#70, A.todo). Có lần đọc ngầm (xuat_ban_do_ngam: dang_chay.pid trỏ tới tiến trình python đang
        sống, đang ghi raw/*.tmp vào thư mục bộ) thì trang Bản đồ phải coi là ĐANG ĐỌC: khóa 'Đọc lại tất cả' / Đọc / Xóa / tải lên (như khi
        runner đang đọc) hoặc ít ra cảnh báo. Trước khi sửa: dang_doc chỉ xét runner → nút mở, không một lời."""
        XBN, he = _xuat_ngam(tmp_path, monkeypatch)
        tm = _bo_co_dgn(dia_ban_tam)
        con = _con_ghi(tm['RAW'] / '82.raw.json.tmp')
        try:
            log = he / 'xuat_20261029_080000.log'
            log.write_text('GIAI ĐOẠN 1\n', encoding='utf-8')
            (he / 'dang_chay.pid').write_text(f'{con.pid}\t{log}\n', encoding='utf-8')
            assert XBN.trang_thai() == 2                       # chính cơ chế ngầm nói: ĐANG CHẠY (pid sống)
            at = AppTest.from_file(str(TRANG_BAN_DO), default_timeout=60)
            at.run()
            assert not at.exception, at.exception
            nut = [b for b in at.button if b.key == 'btn_doc_tat_ca']
            assert nut, 'không thấy nút Đọc lại tất cả (bộ có .dgn)'
            canh_bao = [w.value for w in at.warning] + [e.value for e in at.error] + [i.value for i in at.info]
            assert nut[0].disabled or any('ngầm' in c or 'dang_chay' in c for c in canh_bao), \
                f'trang không biết có lần đọc ngầm đang ghi vào bộ: nút mở (disabled={nut[0].disabled}), thông báo={canh_bao}'
            assert nut[0].disabled and any('ngầm' in c and str(con.pid) not in c for c in canh_bao), canh_bao   # không hiện pid (03/11/2026)
            assert not [b for b in at.button if b.key == 'btn_huy'], 'nút Hủy của runner không áp dụng cho lần đọc ngầm'
        finally:
            con.kill()
            con.wait(10)

    def test_control_t4_201_pid_cu_cap_lai_cho_python_khac_khong_khoa_trang(self, dia_ban_tam, tmp_path, monkeypatch):
        """CONTROL (điều kiện của judge: không khóa nhầm trang): dang_chay.pid cũ (lần chạy ngầm đã xong lâu, ví dụ trước khi khởi động lại
        máy) mà Windows cấp lại PID đó cho một python.exe khác tạo SAU lúc ghi file → trang không khóa, không cảnh báo đọc ngầm."""
        XBN, he = _xuat_ngam(tmp_path, monkeypatch)
        _bo_co_dgn(dia_ban_tam)
        con = _con_ghi(tmp_path / 'khac.txt')
        try:
            f = he / 'dang_chay.pid'
            f.write_text(f'{con.pid}\t{he / "xuat_cu.log"}\n', encoding='utf-8')
            cu = time.time() - 3600
            os.utime(f, (cu, cu))                               # file ghi một giờ trước khi tiến trình mang PID này ra đời
            assert XBN.trang_thai() == 0                        # --trang-thai cũng không còn báo ĐANG CHẠY (rà soát T4-202, C6)
            assert XBN.dang_doc_ngam() is None
            at = AppTest.from_file(str(TRANG_BAN_DO), default_timeout=60)
            at.run()
            assert not at.exception, at.exception
            nut = [b for b in at.button if b.key == 'btn_doc_tat_ca']
            assert nut and not nut[0].disabled
            assert not [w.value for w in at.warning if 'ngầm' in w.value]
        finally:
            con.kill()
            con.wait(10)

    def test_t4_203_huy_doc_kho_khong_taskkill_pid_script_cua_vung_tam_cu(self, kg, monkeypatch):
        """T4-203 (cùng mẫu, 5_ban_do.py _huy_doc_kho): vùng tạm ban_do của lần đọc TRƯỚC treo lại ở pha 'chay' (máy treo / mất điện), lần
        đọc này chưa tạo vùng tạm (đang giành khóa). Bấm Hủy → trước khi sửa: taskkill /T /F pid_script của vùng tạm cũ — PID đã cấp lại
        cho tiến trình khác (ở đây: tiến trình test). MONG ĐỢI: không taskkill PID đó, dừng bộ chạy đang chạy như khi chưa tới lúc đọc."""
        r, goi = _huy_doc_kho(kg, monkeypatch, lech_giay=-5, pid_script=os.getpid())
        assert not [g for g in goi if str(os.getpid()) in g], f'Hủy đọc taskkill /T /F PID {os.getpid()} của vùng tạm cũ: {goi}'
        assert r.dung == 1

    def test_control_t4_203_huy_doc_kho_tat_script_cua_lan_doc_dang_chay(self, kg, monkeypatch):
        """CONTROL: vùng tạm của chính lần đọc đang chạy (tạo sau lúc runner bắt đầu), pha 'chay' → Hủy tắt riêng script đọc (pid_script),
        bộ chạy chạy tiếp để đẩy các tờ đã đọc."""
        r, goi = _huy_doc_kho(kg, monkeypatch, lech_giay=5, pid_script=424243)
        assert ['taskkill', '/PID', '424243', '/T', '/F'] in goi and r.dung == 0


# ======================================================================== từ test_rs_c5f_microstation.py
def _cau_dang_mo(may, tmp_path):
    from ban_do import doc_dgn
    may.mo_tay()                                                    # người dùng (hoặc bản ngầm còn sót) đang mở MicroStation
    with pytest.raises(doc_dgn.MicroStationDangMo) as e:
        with doc_dgn.PhienMicroStation(pid_dir=tmp_path):
            pass
    return str(e.value)


class _RunnerXong:
    """JobRunner giả: lượt đọc bản đồ vừa xong (mã 1) với log của xuat_ban_do."""

    def __init__(self, log):
        self.log, self.label, self.started_at = log, 'Đọc bản đồ', None

    def status(self):
        return {'running': False, 'label': self.label, 'argv': [], 'elapsed': '0 phút 3 giây', 'returncode': 1, 'log_file': ''}

    def is_running(self):
        return False

    def finished_count(self):
        return 1

    def tail(self, n=400):
        return self.log

    def stop(self):
        return False


class TestC5fMicrostation:
    """Rà soát C5f (T9-901b — người dùng chốt 29/10/2026 "giữ chặn khi có ustation.exe đang chạy, câu báo chỉ cách tắt (Hủy / Task
    Manager)"): câu doc_dgn.MicroStationDangMo nói rõ đóng MicroStation đang mở rồi đọc lại; không thấy cửa sổ nào (bản ngầm còn sót sau khi
    máy treo / tắt giao diện giữa lúc đọc) thì bấm Hủy ở trang Bản đồ hoặc tắt ustation.exe trong Task Manager — và trang Bản đồ hiện đủ câu
    đó (ô đỏ) sau lượt đọc, không bắt mở Log. COM giả như test_rs_microstation::TestC5bMicrostation (không có MicroStation thật), AppTest, không mạng."""

    may = TestC5bMicrostation.may

    def test_t9_901b_cau_microstation_dang_mo_chi_cach_tat(self, may, tmp_path):
        """Câu báo: đóng MicroStation đang mở rồi đọc lại; không thấy cửa sổ (bản ngầm còn sót sau máy treo / tắt giao diện giữa lúc đọc)
        → bấm ⏹ Dừng ở trang Bản đồ (nút Hủy trước rà soát RV-3 của C4) hoặc tắt ustation.exe trong Task Manager. Vẫn chặn (MicroStationDangMo), không đụng phiên đang mở."""
        cau = _cau_dang_mo(may, tmp_path)
        assert cau.startswith('MicroStation đang mở trên máy này')
        for y in ('đóng MicroStation đang mở', 'rồi đọc lại', 'không thấy cửa sổ MicroStation nào', 'máy treo', 'tắt giao diện giữa lúc đọc',
                  'bấm ⏹ Dừng ở trang Bản đồ', 'tắt ustation.exe trong Task Manager'):
            assert y in cau, (y, cau)
        assert all(not a.thoat and a.visible == [] and a.mo == [] for a in may.song.values())

    def test_t9_901b_trang_ban_do_hien_du_cau_microstation(self, may, dia_ban_tam, tmp_path, monkeypatch):
        """Trang Bản đồ sau lượt đọc bị từ chối vì MicroStation đang mở: khung kết quả hiện đủ câu (cách đóng, Hủy, Task Manager) — trước đây chỉ
        'Đọc dừng/lỗi (mã 1)', câu nằm trong Log thu gọn."""
        from core import runner as R
        cau = _cau_dang_mo(may, tmp_path)
        _bo_co_dgn(dia_ban_tam)
        log = f'GIAI ĐOẠN 1: đọc 1 file\n[1/1] [DC82.dgn] tờ 82\n  ✗ {cau}\nXONG: 0 tờ, 1 lỗi\n'
        monkeypatch.setattr(R, 'get_runner', lambda: _RunnerXong(log))
        at = AppTest.from_file(str(TRANG_BAN_DO), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        # khung kết quả (PR #33) liệt kê từng lỗi kèm lý do: câu đầy đủ hiện ngay, không kèm gợi ý chung 'kiểm MicroStation V8i…'
        dong = [m.value for m in at.markdown if cau in m.value]
        assert dong, [m.value[:120] for m in at.markdown]
        assert not any('cách xử lý' in d for d in dong), dong

    def test_control_t9_901b_luot_doc_loi_khac_khong_hien_cau_microstation(self, dia_ban_tam, monkeypatch):
        """CONTROL: lượt đọc lỗi vì lý do khác (không phải MicroStation đang mở) → trang không thêm ô đỏ về MicroStation."""
        from core import runner as R
        _bo_co_dgn(dia_ban_tam)
        log = 'GIAI ĐOẠN 1: đọc 1 file\n[1/1] [DC82.dgn] tờ 82\n  ✗ MicroStation không mở được DC82.dgn: lỗi giả\nXONG: 0 tờ, 1 lỗi\n'
        monkeypatch.setattr(R, 'get_runner', lambda: _RunnerXong(log))
        at = AppTest.from_file(str(TRANG_BAN_DO), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert not [e.value for e in at.error if 'MicroStation' in e.value]
