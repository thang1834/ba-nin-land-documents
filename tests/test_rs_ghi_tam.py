"""Rà soát C5b / C5a — ghi file qua tên tạm, hai tiến trình cùng ghi, và runner dừng việc khi đóng app (T4-106, T4-107, T3-307, T4-102).
Tách từ test_rs_kho.py khi gỡ chế độ kho Drive (22/11/2026): phần chế độ máy còn dùng.

Kỹ thuật (hunter): (i) trong tiến trình — hai luồng gọi thẳng hàm thuần, lịch ép tại os.replace bằng threading.Event; (ii) hai tiến
trình THẬT — driver import module rồi bọc os.replace bằng cổng chờ file-cờ (rendezvous có hạn giờ), GTDD_DATA_ROOT tạm; (iii) hook
Path.open: tiến trình / tab khác đọc đúng lúc đang ghi."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading

import config
import openpyxl

from conftest import ROOT, SCRIPTS, load_script
from test_rs_so_theo_doi import DRIVER_DAU, _cho_co, _CongDoiTen, _tien_trinh

XBD = load_script('xuat_ban_do.py')
DRIVER_BAO_CAO_NGAY = DRIVER_DAU + '''
import bao_cao_ngay as BCN
_goc = os.replace


def cong(src, dst):
    cho_cong()                                  # đã write_bytes(BAO_CAO_HANG_NGAY…tmp) xong, sắp đổi tên
    return _goc(src, dst)


os.replace = cong
sys.exit(BCN.main(sys.argv[5:]))
'''


def _ket_qua(p):
    out, err = p.communicate(timeout=120)
    return p.returncode, out, err


def _chay_con(ma, root):
    """Tiến trình con đọc data/cau_hinh.json của máy `root` (GTDD_DATA_ROOT) → dòng cuối in ra."""
    env = {k: v for k, v in os.environ.items() if k not in (config.KHO_BACKEND_ENV, 'GTDD_DIA_BAN', 'GTDD_TDP')}
    env.update({config.DATA_ROOT_ENV: str(root), 'PYTHONUTF8': '1', 'GTDD_MAY': 'MAY_T3'})
    r = subprocess.run([sys.executable, '-X', 'utf8', '-c', f"import sys; sys.path.insert(0, {str(SCRIPTS)!r}); {ma}"],
                       env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip().splitlines()[-1]


def _la_cau_hinh(path):
    """File đích cau_hinh.json, hoặc file tạm của nó (cau_hinh.json.<…>.tmp) — hook bắt đúng lúc ĐANG GHI dù ghi thẳng hay qua tạm."""
    return path.name.startswith(config.CAU_HINH_FILE_NAME)


def test_T4_106_xuat_ban_do_ghi_json_hai_ben_cung_to_FileNotFoundError(tmp_path, monkeypatch):
    """T4-106 (scripts/xuat_ban_do.py _ghi_json): xuất ngầm và 'Đọc lại' trên trang cùng ghi một tờ → trước đây .tmp cố định, bên đổi tên
    sau FileNotFoundError → cả lượt chết. MONG ĐỢI: hai bên cùng ghi một tờ không làm chết lượt (tên tạm riêng mỗi tiến trình).
    Hai bên là hai TIẾN TRÌNH nên mỗi luồng của test mang một PID giả riêng."""
    pid_that = os.getpid
    monkeypatch.setattr(os, 'getpid', lambda: {'A': 1001, 'B': 1002}.get(threading.current_thread().name) or pid_that())
    p = tmp_path / 'ban_do' / 'bo' / '81.json'
    p.parent.mkdir(parents=True)
    cong = _CongDoiTen(monkeypatch, p.name)
    loi = cong.chay(lambda: XBD._ghi_json(p, {'to': 81, 'nguon': 'ngầm'}), lambda: XBD._ghi_json(p, {'to': 81, 'nguon': 'trang'}))
    assert p.exists() and not loi, f'bên bị traceback: {loi}'
    assert json.loads(p.read_text(encoding='utf-8'))['nguon'] == 'trang' and not list(p.parent.glob('*.tmp'))


def test_T4_107_bao_cao_ngay_lich_va_nut_cap_nhat_hom_nay_hai_tien_trinh(tmp_path):
    """T4-107 (scripts/bao_cao_ngay.py): lượt Task Scheduler (`--lich`) và nút '▶ Cập nhật hôm nay' cùng ghi file báo cáo — trước đây .tmp
    cố định, bên đổi tên sau gặp FileNotFoundError, mã 1 dù số liệu đã ghi.
    MONG ĐỢI: cả hai lượt kết thúc mã 0, file báo cáo mở được, không còn file tạm."""
    from test_bao_cao_ngay import THUA, _mau_gia, _phan_loai_gia
    root = tmp_path / 'root'
    config.tao_dia_ban('t', 'p', root=root)
    d = config.duong_dan(root, 't/p', root_mau=config.PROJECT_ROOT)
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
    openpyxl.load_workbook(d['BAO_CAO_NGAY_PATH']).close()                                          # file đích vẫn mở được
    assert (rc1, rc2) == (0, 0), f'nút: mã {rc1}\n{out1[-800:]}\n{err1[-1200:]}\n--- lịch: mã {rc2}\n{out2[-800:]}\n{err2[-1200:]}'
    assert not list(d['BAO_CAO_NGAY_DIR'].glob('*.tmp'))
    assert json.loads((d['BAO_CAO_NGAY_DIR'] / 'bao_cao_ngay.json').read_text(encoding='utf-8'))['tdp']


def test_T3_307_tien_trinh_khac_doc_cau_hinh_luc_dang_ghi(tmp_path, monkeypatch):
    """T3-307 (config.py luu_tdp / luu_dia_ban): ghi thẳng thì file bị cắt về 0 byte trước khi ghi, tiến trình khác đọc đúng khe đó mất
    địa bàn (và không thấy máy còn đặt "kho": "drive"). Hai tiến trình thật: tiến trình cha giữ file đang ghi tới khi tiến trình con đọc
    xong. MONG ĐỢI: tiến trình con luôn đọc được 't/p' và câu báo chế độ kho đã gỡ (ghi .tmp rồi os.replace)."""
    root = tmp_path / 'may'
    f = root / 'data' / config.CAU_HINH_FILE_NAME
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({'kho': 'drive', 'dia_ban': 't/p', 'tdp': {'t/p': 'Bích Động'}}), encoding='utf-8')
    goc_open = pathlib.Path.open
    con = {}
    ma = (f'import config, json; from pathlib import Path; config.CAU_HINH_FILE = Path({str(f)!r}); '
          'print(json.dumps({"kho": bool(config.loi_kho_drive_da_go()), "dia_ban": config.DIA_BAN}))')

    def open_xen(self, mode='r', *a, **kw):
        fh = goc_open(self, mode, *a, **kw)                      # 'w': file mở ghi (ghi thẳng: đích đã bị cắt về 0 byte tại đây)
        if _la_cau_hinh(self) and 'w' in mode and 'kq' not in con:
            con['kq'] = _chay_con(ma, root)                      # tiến trình con đọc trong khe ghi
        return fh
    monkeypatch.setattr(pathlib.Path, 'open', open_xen)
    try:
        config.luu_tdp('t/p', 'Bích Động 2', root=root)
    finally:
        monkeypatch.setattr(pathlib.Path, 'open', goc_open)
    sau = json.loads(f.read_text(encoding='utf-8'))
    assert sau['kho'] == 'drive' and sau['tdp']['t/p'] == 'Bích Động 2'
    assert 'kq' in con, 'hook không chạy'
    assert json.loads(con['kq']) == {'kho': True, 'dia_ban': 't/p'}, f'tiến trình con đọc lúc file đang được ghi: {con["kq"]}'
    assert [x.name for x in f.parent.iterdir()] == [config.CAU_HINH_FILE_NAME]          # không sót file tạm


def test_T4_102_doc_cau_hinh_dung_luc_dang_ghi_thay_file_rong(tmp_path, monkeypatch):
    """T4-102: tab khác đọc đúng giữa lúc mở ghi và ghi xong (config.chon_dia_ban, chon_tdp).
    MONG ĐỢI: người đọc luôn thấy bản cũ hoặc bản mới, không bao giờ thấy file rỗng."""
    root = tmp_path
    f = root / 'data' / config.CAU_HINH_FILE_NAME
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({'dia_ban': 't/p', 'tdp': {'t/p': 'Bích Động'}}, ensure_ascii=False), encoding='utf-8')
    monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
    monkeypatch.delenv('GTDD_TDP', raising=False)
    assert config.chon_dia_ban(root) == 't/p' and config.chon_tdp('t/p', root) == 'Bích Động'
    thay = {}
    goc = pathlib.Path.open

    def mo(self, mode='r', *a, **k):
        fh = goc(self, mode, *a, **k)
        if _la_cau_hinh(self) and 'w' in mode and not thay:
            thay['dia_ban'] = config.chon_dia_ban(root)                # tab khác / tiến trình con đọc đúng lúc này
            thay['tdp'] = config.chon_tdp('t/p', root)
        return fh
    monkeypatch.setattr(pathlib.Path, 'open', mo)
    config.luu_ten_dia_ban('u/q', 'U', 'Q', root)                      # một tab tạo địa bàn có dấu
    assert json.loads(f.read_text(encoding='utf-8'))['dia_ban'] == 't/p'          # sau khi ghi xong thì file lành
    assert thay == {'dia_ban': 't/p', 'tdp': 'Bích Động'}, f'đọc giữa lúc ghi: {thay}'


def test_control_runner_dang_ky_atexit_dung_viec_khi_dong_app(monkeypatch, tmp_path):
    """CONTROL (A.xung_dot_luong#24; ui/core/runner.py): JobRunner đăng ký stop với atexit → đóng chay_giao_dien.bat bình thường thì tiến
    trình con bị dừng."""
    sys.path.insert(0, str(ROOT / 'ui'))
    from core import runner as R
    dang_ky = []
    monkeypatch.setattr(R.atexit, 'register', lambda f, *a, **kw: dang_ky.append(f))
    r = R.JobRunner(log_dir=tmp_path)
    assert dang_ky == [r.stop]
