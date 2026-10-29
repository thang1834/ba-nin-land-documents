"""Rà soát C6 — tiến trình ngoài JobRunner và file tạm của đọc bản đồ (T4-202, T4-202b, T4-205, T4-209, T4-204, T9-201, T9-902).
Chép từ hunter T4b / T9b. Không giết tiến trình thật nào: mọi `taskkill` qua subprocess.run bị chặn (ghi lại lệnh); tasklist chạy thật.
MicroStation giả (COM) lấy từ test_rs_c5b_microstation.

Khác bản hunter:
- T4-202 / T4-202b: hunter ghi dang_chay.pid với PID của chính pytest NGAY trong test — tiến trình đó ra đời TRƯỚC lúc ghi file, điều
  không xảy ra ngoài đời (file ghi ngay sau Popen xuat_ban_do.py; PID chỉ bị cấp lại cho tiến trình ra đời SAU đó). Ở đây lùi mtime của
  file về 10 ngày trước (file của lần chạy đã xong từ lâu) — đúng tiền đề "PID cũ được cấp lại", và thêm control: PID ghi sau khi tiến
  trình ra đời (lần chạy ngầm thật) thì --dung vẫn taskkill.
- T4-209: hunter đòi runner.stop() giết cả tiến trình không phải con (WMI). Bản sửa theo phán quyết (không móc thêm vào runner): lượt
  đọc sau tắt MicroStation mồ côi của lượt đọc trước đã chết (PID ghi trong thư mục bộ) trước khi DispatchEx — test theo cơ chế đó.
- T4-204: hunter ép hai phiên thoát chen nhau trên file chung microstation.pid đã ghi sẵn; ở đây hai phiên mở thật (máy giả mở được nhiều
  ustation.exe — tiền đề --phien-ms ≥ 2) rồi thoát chen nhau; mong đợi giữ nguyên: không còn file PID nào."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import config
from test_rs_c5b_microstation import _MayGia, may  # noqa: F401 — MicroStation giả (COM đơn thể hiện)


# ---------------------------------------------------------------- tiện ích
class ChanTaskkill:
    """Chặn mọi `taskkill` qua subprocess.run (ghi lại argv, trả mã 0, KHÔNG chạy); lệnh khác (tasklist…) chạy thật. tat(pid) nếu có:
    gọi khi taskkill /PID pid (máy giả bỏ tiến trình đó)."""

    def __init__(self, monkeypatch, tat=None):
        self.goi = []
        that = subprocess.run

        def gia(argv, *a, **kw):
            if argv and str(argv[0]).lower().startswith('taskkill'):
                self.goi.append([str(x) for x in argv])
                if tat:
                    tat(int(argv[argv.index('/PID') + 1]))
                return subprocess.CompletedProcess(argv, 0, '', '')
            return that(argv, *a, **kw)
        monkeypatch.setattr(subprocess, 'run', gia)

    def nham(self, pid):
        return [g for g in self.goi if str(pid) in g]


def _xuat_ngam(tmp_path, monkeypatch):
    """Module xuat_ban_do_ngam với LOG_DIR / PID_FILE (tính lúc import từ config) trỏ vào thư mục tạm của test."""
    import xuat_ban_do_ngam as XBN
    he = tmp_path / 'he_thong_ban_do'
    he.mkdir(exist_ok=True)
    monkeypatch.setattr(XBN, 'LOG_DIR', he)
    monkeypatch.setattr(XBN, 'PID_FILE', he / 'dang_chay.pid')
    return XBN, he


def _pid_cu(he, pid):
    """dang_chay.pid của lần chạy ngầm đã xong từ 10 ngày trước (không ai xóa), nay PID đó là một python khác."""
    f = he / 'dang_chay.pid'
    f.write_text(f'{pid}\t{he / "xuat_cu.log"}\n', encoding='utf-8')
    t = time.time() - 10 * 24 * 3600
    os.utime(f, (t, t))


def _pid_da_chet():
    p = subprocess.Popen([sys.executable, '-c', 'pass'])
    p.wait(timeout=60)
    return p.pid


# ---------------------------------------------------------------- T4-202: PID tái dùng
def test_t4_202_dung_xuat_ngam_taskkill_pid_python_khong_phai_xuat_ban_do(dia_ban_tam, tmp_path, monkeypatch, capsys):
    """T4-202. dang_chay.pid còn PID cũ (khoi_chay ghi, không ai xóa khi xuat_ban_do.py kết thúc) và Windows cấp lại PID đó cho một
    python.exe khác — ở đây chính tiến trình test, đóng vai máy chủ Streamlit. `--dung` phải nhận ra đó không phải lần chạy ngầm và
    KHÔNG taskkill /T /F. Trước khi sửa: _dang_chay chỉ kiểm chữ 'python' trong tasklist."""
    XBN, he = _xuat_ngam(tmp_path, monkeypatch)
    _pid_cu(he, os.getpid())
    chan = ChanTaskkill(monkeypatch)
    assert XBN.dung() == 0
    out = capsys.readouterr().out
    assert not chan.nham(os.getpid()), f'--dung taskkill /T /F nhắm vào PID {os.getpid()} (python.exe không phải xuat_ban_do.py): {chan.goi}; in: {out!r}'
    assert not (he / 'dang_chay.pid').exists()


def test_t4_202b_khoi_chay_tu_choi_vi_pid_cu_trung_python_khac(dia_ban_tam, tmp_path, monkeypatch, capsys):
    """T4-202b. Cùng tiền đề T4-202: khởi chạy ngầm mới phải chạy được (mã 0, Popen xuat_ban_do.py). Trước khi sửa: từ chối 'Đang có lần
    chạy ngầm' — không có cách gỡ ngoài xóa file tay hoặc --dung (giết nhầm, T4-202). --trang-thai cũng không được báo ĐANG CHẠY."""
    XBN, he = _xuat_ngam(tmp_path, monkeypatch)
    _pid_cu(he, os.getpid())
    assert XBN.trang_thai() == 0 and 'ĐÃ KẾT THÚC' in capsys.readouterr().out
    goi = []
    that = subprocess.Popen

    def popen_gia(argv, *a, **kw):
        if any('xuat_ban_do.py' in str(x) for x in argv):
            goi.append([str(x) for x in argv])
            return SimpleNamespace(pid=4242)
        return that(argv, *a, **kw)
    monkeypatch.setattr(subprocess, 'Popen', popen_gia)
    ma = XBN.khoi_chay(['--bo', 'sau_quy_hoach'])
    out = capsys.readouterr().out
    assert ma == 0 and goi, f'khoi_chay trả {ma}, in: {out.strip()!r}'
    assert (he / 'dang_chay.pid').read_text(encoding='utf-8').startswith('4242\t')


def test_control_t4_202_lan_chay_ngam_that_van_dung_duoc(dia_ban_tam, tmp_path, monkeypatch, capsys):
    """CONTROL: dang_chay.pid ghi SAU khi tiến trình ra đời (như khoi_chay ghi ngay sau Popen) → đúng lần chạy ngầm: --trang-thai báo
    ĐANG CHẠY, khởi chạy mới bị từ chối, --dung taskkill /T /F đúng PID đó."""
    XBN, he = _xuat_ngam(tmp_path, monkeypatch)
    con = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])
    try:
        time.sleep(0.5)
        (he / 'dang_chay.pid').write_text(f'{con.pid}\t{he / "xuat_moi.log"}\n', encoding='utf-8')
        assert XBN.trang_thai() == 2 and 'ĐANG CHẠY' in capsys.readouterr().out
        assert XBN.khoi_chay([]) == 1 and 'Đang có lần chạy ngầm' in capsys.readouterr().out
        chan = ChanTaskkill(monkeypatch)
        assert XBN.dung() == 0
        assert chan.nham(con.pid) == [['taskkill', '/PID', str(con.pid), '/T', '/F']]
    finally:
        con.kill()
        con.wait(10)


def test_t4_202_che_do_kho_dung_khong_taskkill_pid_cu(dia_ban_tam, tmp_path, monkeypatch, capsys):
    """T4-202 ở chế độ kho (PR #37: --dung đi nhánh _dung_kho, tắt theo vùng tạm của bộ chạy): dang_chay.pid cũ mang PID nay là một
    python khác → không taskkill gì, báo không có lần chạy ngầm, xóa file — _dung_kho nhận PID qua dang_doc_ngam như chế độ máy."""
    XBN, he = _xuat_ngam(tmp_path, monkeypatch)
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    _pid_cu(he, os.getpid())
    chan = ChanTaskkill(monkeypatch)
    assert XBN.dung() == 0
    assert chan.goi == [] and 'Không có lần chạy ngầm nào' in capsys.readouterr().out
    assert not (he / 'dang_chay.pid').exists()


# ---------------------------------------------------------------- T4-205: icacls lỗi
def test_t4_205_icacls_that_bai_vung_tam_van_tao_khong_bao(tmp_path, monkeypatch, capsys):
    """T4-205. vung_tam.tao siết quyền thư mục (dữ liệu cá nhân kéo về máy) bằng icacls nhưng không kiểm mã trả về. icacls lỗi (quyền,
    ổ FAT/exFAT không có ACL) thì phải báo: KhoLoi, hoặc dòng nhật ký / cảnh báo ⚠ nói rõ. Trước khi sửa: lặng im."""
    from kho import vung_tam
    from kho.loi import KhoLoi
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
    goi = []

    def icacls_hong(argv, *a, **kw):
        goi.append([str(x) for x in argv])
        return subprocess.CompletedProcess(argv, 1, '', 'Access is denied.\r\nSuccessfully processed 0 files; Failed processing 1 files\r\n')
    monkeypatch.setattr(subprocess, 'run', icacls_hong)
    try:
        vt = vung_tam.tao('4', ma_phien='p1')
    except KhoLoi:
        return                                            # báo lỗi rõ: chấp nhận
    assert goi and goi[0][0] == 'icacls', goi
    out = capsys.readouterr().out
    nhat_ky = json.dumps(vt.doc_nhat_ky(), ensure_ascii=False) + json.dumps(vt.trang_thai(), ensure_ascii=False)
    assert 'icacls' in nhat_ky or 'quyền' in nhat_ky or '⚠' in out, \
        f'icacls trả mã 1 mà không KhoLoi, không nhật ký, không cảnh báo (in: {out!r}; nhật ký: {nhat_ky})'


def test_control_t4_205_icacls_thanh_cong_khong_canh_bao(tmp_path, monkeypatch, capsys):
    from kho import vung_tam
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
    monkeypatch.setattr(subprocess, 'run', lambda argv, *a, **kw: subprocess.CompletedProcess(argv, 0, 'Successfully processed 1 files', ''))
    vt = vung_tam.tao('4', ma_phien='p1')
    assert '⚠' not in capsys.readouterr().out and [d['hanh_dong'] for d in vt.doc_nhat_ky()] == ['tao']


# ---------------------------------------------------------------- T4-209: MicroStation mồ côi sau khi đóng giao diện
def test_t4_209_dung_runner_khong_toi_tien_trinh_khong_phai_con(may, tmp_path, monkeypatch):
    """T4-209. Đóng cửa sổ giao diện giữa lúc Đọc bản đồ: atexit → runner.stop → taskkill /T chỉ theo cây cha–con, MicroStation do DCOM
    sinh (không phải con) sống sót, PID còn ghi trong thư mục bộ. Lần đọc sau: V8i COM đơn thể hiện nên DispatchEx bám vào nó → 'MicroStation
    đang mở' dù người dùng không thấy cửa sổ nào. MONG ĐỢI: lượt đọc sau tắt MicroStation mồ côi đó (tiến trình đọc ghi PID đã chết, PID
    còn là ustation.exe) rồi tự mở phiên mới."""
    from ban_do import doc_dgn
    mo_coi = may.mo_tay('lượt đọc trước (đã bị giết)')
    chu = _pid_da_chet()
    (tmp_path / f'microstation_{mo_coi.pid}.pid').write_text(f'{mo_coi.pid}\t{chu}\n', encoding='utf-8')
    chan = ChanTaskkill(monkeypatch, tat=lambda pid: may.song.pop(pid, None))
    with doc_dgn.PhienMicroStation(pid_dir=tmp_path) as ms:
        assert ms.moi and ms.pid != mo_coi.pid, 'lượt đọc bám vào MicroStation mồ côi'
        ms.mo(tmp_path / 'DC81.dgn')
    assert chan.nham(mo_coi.pid) == [['taskkill', '/PID', str(mo_coi.pid), '/F']]
    assert mo_coi.pid not in may.song and not list(tmp_path.glob('microstation*.pid'))


def test_control_t4_209_luot_doc_khac_dang_song_khong_bi_tat(may, tmp_path, monkeypatch):
    """CONTROL (T9-903): tiến trình ghi PID còn sống (lượt đọc ngầm khác đang chạy) → lượt sau không tắt MicroStation của nó, báo đang mở."""
    from ban_do import doc_dgn
    cua_luot_kia = may.mo_tay('lượt đọc đang chạy')
    (tmp_path / f'microstation_{cua_luot_kia.pid}.pid').write_text(f'{cua_luot_kia.pid}\t{os.getpid()}\n', encoding='utf-8')
    chan = ChanTaskkill(monkeypatch, tat=lambda pid: may.song.pop(pid, None))
    with pytest.raises(doc_dgn.MicroStationDangMo):
        with doc_dgn.PhienMicroStation(pid_dir=tmp_path):
            pass
    assert not chan.goi and cua_luot_kia.pid in may.song and (tmp_path / f'microstation_{cua_luot_kia.pid}.pid').exists()


# ---------------------------------------------------------------- T4-204: hai phiên thoát cùng lúc
class _MayNhieuPhien(_MayGia):
    """Máy mở được nhiều ustation.exe (tiền đề --phien-ms ≥ 2): DispatchEx luôn sinh tiến trình mới."""

    def dispatch_ex(self, ten):
        return self.mo_tay('lượt đọc')


def test_t4_204_microstation_pid_hai_phien_thoat_cung_luc_mat_dong(may, tmp_path, monkeypatch):
    """T4-204. Hai phiên MicroStation cùng pid_dir (xuat_ban_do.py --phien-ms 3: mỗi tiến trình con một PhienMicroStation) thoát cùng lúc.
    Trước khi sửa: __exit__ đọc file chung – lọc PID mình – ghi lại, không khóa → còn PID ma (lần Hủy / --dung sau taskkill PID đã trả
    lại hệ thống). Giao thoa ép bằng Barrier trong read_text: cả hai đọc xong danh sách cũ rồi mới ghi. MONG ĐỢI: không còn file PID."""
    from ban_do import doc_dgn
    m = _MayNhieuPhien()
    sys.modules['win32com.client'].DispatchEx = m.dispatch_ex
    monkeypatch.setattr(doc_dgn, '_pid_ustation', lambda: set(m.song))
    phien = [doc_dgn.PhienMicroStation(pid_dir=tmp_path, log=lambda *_: None).__enter__() for _ in range(2)]
    assert len({p.pid for p in phien}) == 2 and len(list(tmp_path.glob('microstation*.pid'))) >= 1
    rao = threading.Barrier(2, timeout=5)
    that = Path.read_text

    def doc_roi_cho(self, *a, **kw):
        s = that(self, *a, **kw)
        if self.name.startswith('microstation') and self.suffix == '.pid':
            try:
                rao.wait()
            except threading.BrokenBarrierError:
                pass
        return s
    monkeypatch.setattr(Path, 'read_text', doc_roi_cho)
    ts = [threading.Thread(target=p.__exit__, args=(None, None, None)) for p in phien]
    for t in ts:
        t.start()
    for t in ts:
        t.join(15)
    monkeypatch.setattr(Path, 'read_text', that)
    con = {f.name: f.read_text(encoding='utf-8') for f in tmp_path.glob('microstation*.pid')}
    assert not con, f'cả hai phiên đã thoát mà file PID còn: {con}'


# ---------------------------------------------------------------- T9-201 / T9-902: DXF tạm trong %TEMP%
def _ms_gia(monkeypatch, tam, them_model=()):
    """Thay phiên MicroStation bằng bản giả: key-in 'export dxf <thư mục>\\<tên>' ghi DXF (đủ 'EOF') và, như MicroStation khi file .dgn có
    nhiều model, thêm <tên>_<model>.dxf cho mỗi model phụ."""
    import tempfile
    from contextlib import contextmanager
    from ban_do import doc_dgn
    monkeypatch.setattr(tempfile, 'tempdir', str(tam))
    monkeypatch.setattr(doc_dgn, 'duong_dan_ansi', lambda p: str(p))
    monkeypatch.setattr(doc_dgn.time, 'sleep', lambda s: None)
    monkeypatch.setattr(doc_dgn, 'doc_dxf', lambda f, log=print: {'doan': [], 'texts': []})

    class Hang:
        @staticmethod
        def SendKeyin(lenh):
            dich = Path(lenh[len('export dxf '):])
            dich.write_bytes(b'0\nSECTION\n' + b'x' * 4096 + b'\n0\nEOF\n')
            for m in them_model:
                (dich.parent / f'{dich.stem}_{m}.dxf').write_bytes(b'0\nSECTION\n0\nEOF\n')

    ms = SimpleNamespace(app=SimpleNamespace(CadInputQueue=Hang), mo=lambda p: None)

    @contextmanager
    def phien(m, pid_dir, log):
        yield ms
    monkeypatch.setattr(doc_dgn, '_phien', phien)
    return doc_dgn


def test_t9_201_dxf_tam_het_gio_cho_nam_lai_trong_temp(tmp_path, monkeypatch):
    """xuat_dxf ném LoiMicroStation khi hết giờ chờ (cho_toi_da) mà không xóa DXF dở; doc() gọi xuat_dxf NGOÀI try/finally."""
    tam = tmp_path / 'temp'
    tam.mkdir()
    doc_dgn = _ms_gia(monkeypatch, tam)
    monkeypatch.setattr(doc_dgn.xuat_dxf, '__defaults__', (None, print, 0, None))      # hết giờ ngay (thay 1800 s)
    with pytest.raises(doc_dgn.LoiMicroStation):
        doc_dgn.doc(tmp_path / 'DC301.dgn', log=lambda *a: None)
    con = sorted(p.name for p in tam.glob('gtdd_*'))
    assert con == [], f'DXF tạm còn lại trong %TEMP% sau khi hết giờ chờ: {len(con)} file'


def test_t9_201_dxf_model_phu_khong_bao_gio_duoc_xoa(tmp_path, monkeypatch):
    """MicroStation xuất model phụ thành <tên>_<model>.dxf cạnh file chính; doc() chỉ unlink file chính."""
    tam = tmp_path / 'temp'
    tam.mkdir()
    doc_dgn = _ms_gia(monkeypatch, tam, them_model=('Sheet', 'Floor Plan'))
    doc_dgn.doc(tmp_path / 'DC301.dgn', log=lambda *a: None)
    con = sorted(p.name for p in tam.glob('gtdd_*'))
    assert con == [], f'DXF tạm của model phụ còn lại trong %TEMP% sau một lần đọc thành công: {len(con)} file'


def test_t9_201_control_dxf_chinh_duoc_xoa_khi_doc_xong(tmp_path, monkeypatch):
    tam = tmp_path / 'temp'
    tam.mkdir()
    doc_dgn = _ms_gia(monkeypatch, tam)
    assert doc_dgn.doc(tmp_path / 'DC301.dgn', log=lambda *a: None) == {'doan': [], 'texts': []}
    assert list(tam.glob('gtdd_*')) == []


def test_t9_902_dxf_sot_cua_lan_huy_truoc_duoc_don_o_lan_doc_sau(tmp_path, monkeypatch):
    """T9-902. Hủy / --dung (taskkill /F) giữa lúc xuất: tiến trình chết trước finally nên DXF (bản sao nội dung tờ, gồm nhãn chủ) nằm
    lại %TEMP%. MONG ĐỢI: lần đọc sau dọn DXF tạm cũ của dự án (quá 1 giờ, không lượt đọc nào còn ghi); DXF mới của lượt đọc khác giữ nguyên."""
    tam = tmp_path / 'temp'
    tam.mkdir()
    doc_dgn = _ms_gia(monkeypatch, tam)
    cu = [tam / 'gtdd_DC1_26428.dxf', tam / 'gtdd_DC1_26428_Vertical Profiles.dxf']
    for f in cu:
        f.write_bytes(b'0\nSECTION\n')
        t = time.time() - 2 * 3600
        os.utime(f, (t, t))
    dang_ghi = tam / 'gtdd_DC9_31000.dxf'                                     # lượt đọc khác đang xuất (mới ghi)
    dang_ghi.write_bytes(b'0\nSECTION\n')
    khac = tam / 'bao_cao_khac.dxf'
    khac.write_bytes(b'x')
    t = time.time() - 2 * 3600
    os.utime(khac, (t, t))
    doc_dgn.doc(tmp_path / 'DC301.dgn', log=lambda *a: None)
    assert not any(f.exists() for f in cu), 'DXF tạm sót từ lần Hủy trước còn trong %TEMP%'
    assert dang_ghi.exists() and khac.exists()
