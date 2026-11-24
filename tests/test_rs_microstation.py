"""Rà soát — MicroStation COM và tiến trình đọc bản đồ ngoài JobRunner.

Gộp ngày 02/11/2026 từ 2 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c5b_microstation.py
- test_rs_c5f_microstation.py"""

import json
import re
import os
import subprocess
import sys
import time
from types import ModuleType

import pytest

from conftest import load_script, ROOT
from co_dinh_api import _may

sys.path.insert(0, str(ROOT / 'ui'))


# ======================================================================== từ test_rs_c5b_microstation.py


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


class TestC5bMicrostation:
    """Rà soát C5b — MicroStation COM và tiến trình ngoài JobRunner (T9-901, T9-903, T4-203, T9-103, T4-201).

    Không có MicroStation thật: COM giả lập đúng tính chất V8i đã ghi nhận (config.BAN_DO_PHIEN_MS, docs/cac-buoc.md) — COM đơn thể
    hiện: DispatchEx khi đã có ustation.exe chạy thì trả về đúng tiến trình đó, không sinh tiến trình mới. Danh sách ustation.exe
    (doc_dgn._pid_ustation) lấy từ máy giả. Không gọi taskkill thật: subprocess.run bị chặn (ghi lại lệnh); tasklist chạy thật ở các test
    cần (chỉ đọc). Bối cảnh sống (MicroStation thật): kịch bản kich_ban_T9_microstation.py của hunter, cần người dùng kiểm lại trên máy."""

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

    @pytest.mark.ngoai_goi
    def test_t4_201_trang_ban_do_khong_biet_xuat_ngam_dang_chay(self, dia_ban_tam, app_api, tmp_path, monkeypatch):
        """T4-201 (A.xung_dot_luong#18, A.khoa#70, A.todo). Có lần đọc ngầm (xuat_ban_do_ngam: dang_chay.pid trỏ tới tiến trình python đang
        sống, đang ghi raw/*.tmp vào thư mục bộ) thì trang Bản đồ phải coi là ĐANG ĐỌC: khóa 'Đọc lại tất cả' / Đọc / Xóa / tải lên (như khi
        runner đang đọc) hoặc ít ra cảnh báo. Trước khi sửa: dang_doc chỉ xét runner → nút mở, không một lời. Kiểm qua API trang Bản đồ
        (GET /api/ban-do/tong-quan, /doc; lệnh đọc bị 423)."""
        XBN, he = _xuat_ngam(tmp_path, monkeypatch)
        tm = _bo_co_dgn(dia_ban_tam)
        con = _con_ghi(tm['RAW'] / '82.raw.json.tmp')
        try:
            log = he / 'xuat_20261029_080000.log'
            log.write_text('GIAI ĐOẠN 1\n', encoding='utf-8')
            (he / 'dang_chay.pid').write_text(f'{con.pid}\t{log}\n', encoding='utf-8')
            assert XBN.trang_thai() == 2                       # chính cơ chế ngầm nói: ĐANG CHẠY (pid sống)
            m = _may(app_api)                                  # dây nối thật: không vá dang_doc_ngam
            assert m.get('/api/ban-do/tong-quan').json()['dang_doc'] == 'ngam'
            assert m.get('/api/quan-tri-ban-do/doc').json() == {'tinh_trang': 'ngam'}     # không phải lượt đọc của runner: không có ⏹ Dừng
            r = m.post('/api/quan-tri-ban-do/bo', json={'ten': 'Mới'})
            assert r.status_code == 423 and 'ngầm' in r.json()['loi'] and str(con.pid) not in r.text, r.text   # không hiện pid (03/11/2026)
        finally:
            con.kill()
            con.wait(10)

    def test_control_t4_201_pid_cu_cap_lai_cho_python_khac_khong_khoa_trang(self, dia_ban_tam, app_api, tmp_path, monkeypatch):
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
            m = _may(app_api)
            assert m.get('/api/ban-do/tong-quan').json()['dang_doc'] is None
            assert m.get('/api/quan-tri-ban-do/doc').json().get('tinh_trang') != 'ngam'
        finally:
            con.kill()
            con.wait(10)


# ======================================================================== từ test_rs_c5f_microstation.py
def _cau_dang_mo(may, tmp_path):
    from ban_do import doc_dgn
    may.mo_tay()                                                    # người dùng (hoặc bản ngầm còn sót) đang mở MicroStation
    with pytest.raises(doc_dgn.MicroStationDangMo) as e:
        with doc_dgn.PhienMicroStation(pid_dir=tmp_path):
            pass
    return str(e.value)


class TestC5fMicrostation:
    """Rà soát C5f (T9-901b — người dùng chốt 29/10/2026 "giữ chặn khi có ustation.exe đang chạy, câu báo chỉ cách tắt (Hủy / Task
    Manager)"): câu doc_dgn.MicroStationDangMo nói rõ đóng MicroStation đang mở rồi đọc lại; không thấy cửa sổ nào (bản ngầm còn sót sau khi
    máy treo / tắt giao diện giữa lúc đọc) thì bấm ⏹ Dừng ở trang Quản trị, mục Bộ bản đồ hoặc tắt ustation.exe trong Task Manager. COM giả như
    TestC5bMicrostation (không có MicroStation thật), không mạng."""

    may = TestC5bMicrostation.may

    def test_t9_901b_cau_microstation_dang_mo_chi_cach_tat(self, may, tmp_path):
        """Câu báo: đóng MicroStation đang mở rồi đọc lại; không thấy cửa sổ (bản ngầm còn sót sau máy treo / tắt giao diện giữa lúc đọc)
        → bấm ⏹ Dừng ở trang Quản trị, mục Bộ bản đồ (nút Hủy trước rà soát RV-3 của C4) hoặc tắt ustation.exe trong Task Manager. Vẫn chặn (MicroStationDangMo), không đụng phiên đang mở."""
        cau = _cau_dang_mo(may, tmp_path)
        assert cau.startswith('MicroStation đang mở trên máy này')
        for y in ('đóng MicroStation đang mở', 'rồi đọc lại', 'không thấy cửa sổ MicroStation nào', 'máy treo', 'tắt giao diện giữa lúc đọc',
                  'bấm ⏹ Dừng ở trang Quản trị, mục Bộ bản đồ', 'tắt ustation.exe trong Task Manager'):
            assert y in cau, (y, cau)
        assert all(not a.thoat and a.visible == [] and a.mo == [] for a in may.song.values())

    def test_cau_dang_mo_ban_rust_trung(self, may, tmp_path):
        """GĐ6 (24/11/2026): bản Rust (crate microstation, `DANG_MO`) báo đúng câu này."""
        lib = (ROOT / 'rust' / 'crates' / 'microstation' / 'src' / 'lib.rs').read_text(encoding='utf-8')
        cau = re.sub(r'\\\n\s*', '', re.search(r'pub const DANG_MO: &str = "(.*?)";', lib, re.S).group(1))
        assert _cau_dang_mo(may, tmp_path) == cau


def test_tien_trinh_mo_phien_banin_cung_la_con_song(monkeypatch):
    """GĐ6 (24/11/2026): `banin xuat-ban-do` (crate microstation) cũng ghi file PID "<pid ustation>\t<pid banin>"; lượt đọc Python sau
    đó không coi MicroStation của một lượt Rust đang chạy là mồ côi (_python_song nhận cả banin.exe)."""
    from ban_do import doc_dgn
    ra = {'out': ''}
    monkeypatch.setattr(doc_dgn.subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=ra['out']))
    for ten, song in (('banin.exe', True), ('python.exe', True), ('notepad.exe', False)):
        ra['out'] = f'{ten}                    4321 Console                    1     12,000 K\n'
        assert doc_dgn._python_song(4321) is song
    ra['out'] = 'INFO: No tasks are running which match the specified criteria.\n'
    assert doc_dgn._python_song(4321) is False
