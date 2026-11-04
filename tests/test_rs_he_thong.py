"""Rà soát — hệ thống: cau_hinh.json, ghi file kết quả nguyên tử, LibreOffice headless, mã phiên không hợp lệ, tiến trình ngoài JobRunner và file tạm của đọc bản đồ.

Gộp ngày 02/11/2026 từ 8 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c5a_cau_hinh.py
- test_rs_c6_cau_hinh.py
- test_rs_c6_ghi_nguyen_tu.py
- test_rs_c2c_libreoffice.py
- test_rs_c6_libreoffice.py
- test_rs_c2c_ma_phien_xong_ban_do.py
- test_rs_c6_tien_trinh.py
- test_rs_c6_sau_review.py (phần HT)"""

import datetime as _dt
import importlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import config
import danh_gia_ocr as dg
import excel_io
import kho
import openpyxl
import pandas as pd
import pytest
from kho import dinh_danh as dd
from kho.loi import KhoMatKetNoi
from ocr import ingest, review

from conftest import load_script, ROOT, SCRIPTS
from test_ocr_dot import _pdf_trang
from test_rs_microstation import _MayGia
from test_stage1 import make_processed, make_tdp
from test_tracker_io import _tracker
import test_rs_microstation

sys.path.insert(0, str(ROOT / 'ui'))
sys.path.insert(0, str(ROOT / 'scripts'))

from core import ban_do as BD, tracker_io  # noqa: E402

try:
    from streamlit.testing.v1 import AppTest  # noqa: E402
except ImportError:      # thiếu streamlit.testing: chỉ bỏ qua các lớp cần AppTest (trước 02/11/2026 là importorskip cả file)
    AppTest = None
CAN_APPTEST = pytest.mark.skipif(AppTest is None, reason='cần streamlit.testing.v1')


# ======================================================================== từ test_rs_c5a_cau_hinh.py
def _chay_con(ma, env):
    r = subprocess.run([sys.executable, '-X', 'utf8', '-c', f"import sys; sys.path.insert(0, {str(SCRIPTS)!r}); {ma}"],
                       env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip().splitlines()[-1]


def _env_bo_chay(tmp_path, monkeypatch):
    """env mà chay_tren_kho.chay_script đưa cho script bước (Popen giả: ghi lại env, không chạy gì)."""
    import chay_tren_kho
    from kho import vung_tam
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setenv('GTDD_MAY', 'MAY_T3')
    bat = {}

    class _P:
        pid = 0

        def wait(self):
            return 0

    def popen_gia(argv, env=None, cwd=None, **kw):
        bat['env'] = dict(env)
        return _P()
    vt = vung_tam.tao(0, han_che_quyen=False)
    with monkeypatch.context() as m:
        m.setattr(chay_tren_kho.subprocess, 'Popen', popen_gia)
        assert chay_tren_kho.chay_script('0_kiem_tra.py', [], vt, 't/p') == 0
    return bat['env']


class TestC5aCauHinh:
    """Rà soát C5a (T3-309, chép từ hunter T3c): kho.che_do() của script bước trong bộ chạy — chế độ kho đặt bằng data/cau_hinh.json
    ["kho"]="drive" (không setx KHO_BACKEND) phải tới được tiến trình con có GTDD_DATA_ROOT = vùng tạm. Mọi file nằm trong tmp_path; tiến
    trình con thật. Không gọi Drive thật.

    Khác bản hunter: env của tiến trình con lấy từ chính chay_tren_kho.chay_script (Popen giả ghi lại env) thay cho env dựng tay trong test
    (bản hunter dựng sẵn env KHÔNG có KHO_BACKEND nên không kiểm được bộ chạy); Bước 0 trong tiến trình test chạy với KHO_BACKEND như env đó."""

    def test_T3_309_che_do_trong_vung_tam_bo_chay_thanh_local_buoc0_ha_loi_kho_xuong_canh_bao(self, dia_ban_tam, tmp_path, monkeypatch, capsys):
        """T3-309: chế độ kho đặt bằng data/cau_hinh.json["kho"]="drive" (nguồn 'cau_hinh' được hỗ trợ). Trong bộ chạy, CAU_HINH_FILE của
        script bước là <vùng tạm>/data/cau_hinh.json (không có khóa "kho"). ĐÚNG mong đợi: tiến trình con thấy chế độ 'drive' như máy đang
        đặt; Bước 0 báo ✗ và thoát 1 khi kho lỗi (không hạ xuống ⚠ rồi '✅ Không có lỗi chặn')."""
        from ocr import llm_ocr
        from kho import kiem_tra, xac_thuc
        may = tmp_path / 'may'
        (may / 'data').mkdir(parents=True)
        (may / 'data' / config.CAU_HINH_FILE_NAME).write_text(json.dumps({'kho': 'drive', 'dia_ban': 't/p'}), encoding='utf-8')
        monkeypatch.delenv(config.KHO_BACKEND_ENV, raising=False)
        monkeypatch.delenv('GTDD_DIA_BAN', raising=False)
        monkeypatch.setattr(config, 'CAU_HINH_FILE', may / 'data' / config.CAU_HINH_FILE_NAME)
        assert kho.che_do() == 'drive'                               # giao diện / bộ chạy trên máy thấy chế độ drive
        env = _env_bo_chay(tmp_path, monkeypatch)                    # tiến trình con của bộ chạy: GTDD_DATA_ROOT = vùng tạm
        che_do_con = _chay_con('import kho; print(kho.che_do())', env)
        # Bước 0 như trong tiến trình con (config trỏ vùng tạm = dia_ban_tam, env như bộ chạy đặt), máy đã đăng nhập nhưng Drive lỗi
        monkeypatch.setattr(config, 'CAU_HINH_FILE', tmp_path / 'data' / config.CAU_HINH_FILE_NAME)
        for ten in (config.KHO_BACKEND_ENV, config.DATA_ROOT_ENV, kho.VIEC_ENV, kho.VAI_ENV):     # biến bộ chạy đặt cho script bước
            if env.get(ten):
                monkeypatch.setenv(ten, env[ten])
        monkeypatch.setattr(dia_ban_tam, 'TESSERACT_ENABLED', False)
        monkeypatch.setattr(dia_ban_tam, 'find_libreoffice', lambda: None)
        monkeypatch.setattr(llm_ocr, 'available_providers', lambda *a, **k: [])
        monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)

        def mat_ket_noi(vai='nguoi'):
            raise KhoMatKetNoi('Drive giả: không kết nối được')
        monkeypatch.setattr(kiem_tra, '_mo_drive', mat_ket_noi)
        kt = load_script('0_kiem_tra.py')
        ma_thoat = 0
        try:
            kt.main(['--dia-ban', 't/p'])
        except SystemExit as e:
            ma_thoat = e.code
        out = capsys.readouterr().out
        assert (che_do_con, ma_thoat) == ('drive', 1) and '✗ Kho Drive' in out, \
            f'tiến trình con che_do()={che_do_con!r}; Bước 0 thoát {ma_thoat}\n{out}'


# ======================================================================== từ test_rs_c6_cau_hinh.py
def _cho(rao):
    try:
        rao.wait()
    except threading.BrokenBarrierError:
        pass


def _chay_song_song(*viec):
    """Chạy các hàm trên các luồng riêng, trả {thứ tự: ngoại lệ} của luồng bị lỗi."""
    loi = {}

    def boc(i, f):
        def _():
            try:
                f()
            except BaseException as e:      # noqa: BLE001 — ghi lại mọi lỗi của luồng
                loi[i] = e
        return _

    ts = [threading.Thread(target=boc(i, f), daemon=True) for i, f in enumerate(viec)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in ts), 'luồng treo'
    return loi


# ---------------------------------------------------------------- T4-101: mọi cặp hàm ghi cau_hinh.json
def _cong_ghi_sau_khi_ca_hai_da_doc(monkeypatch, ten_file):
    """Hook lịch chạy: Path.write_text lên <ten_file> (hoặc file tạm <ten_file>.*.tmp) chỉ ghi khi cả hai luồng đã đọc-sửa xong và tới
    chỗ ghi (chờ tối đa 2 s); hai lượt ghi sau đó tuần tự."""
    rao, tuan_tu = threading.Barrier(2, timeout=2), threading.Lock()
    goc = pathlib.Path.write_text

    def ghi(self, data, *a, **k):
        if self.name == ten_file or (self.name.startswith(ten_file + '.') and self.name.endswith('.tmp')):
            _cho(rao)
            with tuan_tu:
                return goc(self, data, *a, **k)
        return goc(self, data, *a, **k)

    monkeypatch.setattr(pathlib.Path, 'write_text', ghi)


class TestC6CauHinh:
    """Rà soát C6 — data/cau_hinh.json đọc-sửa-ghi không khóa (T3-308, T4-101; chép từ hunter T3c / T4a). Hai tab trình duyệt = hai luồng
    trong CÙNG tiến trình máy chủ Streamlit → hai luồng gọi thẳng config.luu_tdp / luu_dia_ban / luu_ten_dia_ban; lịch chạy ép bằng
    threading.Barrier. Mọi file trong tmp_path.

    Khác bản hunter: Barrier của hunter chờ VÔ ĐIỀU KIỆN cả hai luồng cùng đọc (T3-308) / cùng tới chỗ ghi (T4-101) — có khóa thì luồng
    thứ hai không vào được, luồng đầu chờ tới hết giờ rồi lỗi BrokenBarrierError. Ở đây rào chỉ chờ tối đa 2 s: không khóa → hai luồng xen
    nhau như hunter ép (mất cập nhật); có khóa → luồng đầu đi tiếp sau 2 s, luồng sau đọc bản mới. Hook ghi của T4-101 bắt cả file tạm
    cau_hinh.json.<pid>_<luồng>.tmp (C5 đã đổi sang ghi file tạm rồi os.replace — hook theo tên cũ không còn ép được gì)."""

    # ---------------------------------------------------------------- T3-308: hai tab cùng lưu TDP và địa bàn
    def test_T3_308_hai_tab_cung_luu_tdp_va_dia_ban_mat_mot_cap_nhat(self, tmp_path, monkeypatch):
        """T3-308 (config.luu_tdp, luu_dia_ban): đọc cả file → sửa một khóa → ghi đè cả file, không khóa giữa các luồng (hai tab Streamlit
        cùng server). Cả hai đọc bản cũ rồi lần lượt ghi. ĐÚNG mong đợi: cau_hinh.json giữ cả 'dia_ban' mới lẫn 'tdp' mới (và 'kho')."""
        root = tmp_path / 'may'
        f = root / 'data' / config.CAU_HINH_FILE_NAME
        f.parent.mkdir(parents=True)
        f.write_text(json.dumps({'kho': 'drive', 'dia_ban': 't/p'}), encoding='utf-8')
        rao = threading.Barrier(2, timeout=2)
        goc = pathlib.Path.read_text

        def read_text_xen(self, *a, **kw):
            s = goc(self, *a, **kw)
            if self.name == config.CAU_HINH_FILE_NAME:
                _cho(rao)                                            # cả hai tab đã đọc bản cũ, chưa ai ghi (nếu không có khóa)
            return s
        monkeypatch.setattr(pathlib.Path, 'read_text', read_text_xen)
        loi = _chay_song_song(lambda: config.luu_tdp('t/p', 'Bích Động', root=root), lambda: config.luu_dia_ban('t/q', root=root))
        monkeypatch.setattr(pathlib.Path, 'read_text', goc)
        assert not loi, loi
        van = f.read_text(encoding='utf-8')
        try:
            d = json.loads(van)
        except ValueError:
            d = {'JSON hỏng': van}
        assert (d.get('dia_ban'), (d.get('tdp') or {}).get('t/p'), d.get('kho')) == ('t/q', 'Bích Động', 'drive'), d

    def test_control_luu_tuan_tu_giu_khoa_khac(self, tmp_path):
        """CONTROL (như test_config_dia_ban::test_chon_dat_liet_ke_dia_ban): lưu lần lượt thì mỗi hàm giữ các khóa khác."""
        root = tmp_path
        config.luu_dia_ban('t/p', root=root)
        config.luu_tdp('t/p', 'Bích Động', root=root)
        config.luu_ten_dia_ban('u/q', 'U', 'Q', root=root)
        d = json.loads((root / 'data' / config.CAU_HINH_FILE_NAME).read_text(encoding='utf-8'))
        assert d == {'dia_ban': 't/p', 'tdp': {'t/p': 'Bích Động'}, 'ten_dia_ban': {'u/q': ['U', 'Q']}}

    @pytest.mark.parametrize('ten, viec_a, viec_b, kiem', [
        ('tab A đổi Tổ dân phố (luu_tdp) · tab B tạo địa bàn có dấu (tao_dia_ban → luu_ten_dia_ban)',
         lambda r: config.luu_tdp('t/p', 'Bích Động', r),
         lambda r: config.luu_ten_dia_ban('u/q', 'U', 'Q', r),
         lambda d: d.get('tdp', {}).get('t/p') == 'Bích Động' and d.get('ten_dia_ban', {}).get('u/q') == ['U', 'Q']),
        ('tab A đổi Tổ dân phố (luu_tdp) · tab B chọn địa bàn khác (dat_dia_ban luu=True → luu_dia_ban)',
         lambda r: config.luu_tdp('t/p', 'Bích Động', r),
         lambda r: config.luu_dia_ban('u/q', r),
         lambda d: d.get('tdp', {}).get('t/p') == 'Bích Động' and d.get('dia_ban') == 'u/q'),
        ('tab A tạo địa bàn có dấu (luu_ten_dia_ban) · tab B chọn địa bàn khác (luu_dia_ban)',
         lambda r: config.luu_ten_dia_ban('u/q', 'U', 'Q', r),
         lambda r: config.luu_dia_ban('u/q', r),
         lambda d: d.get('ten_dia_ban', {}).get('u/q') == ['U', 'Q'] and d.get('dia_ban') == 'u/q'),
    ])
    def test_T4_101_hai_tab_ghi_cau_hinh_mat_cap_nhat_cua_nhau(self, tmp_path, monkeypatch, ten, viec_a, viec_b, kiem):
        """T4-101 (config.luu_tdp, luu_dia_ban, luu_ten_dia_ban): hai tab (hai luồng) cùng đọc bản gốc rồi lần lượt ghi → bản ghi sau xóa
        khóa bản ghi trước vừa thêm. MONG ĐỢI: sau hai lượt ghi, file có ĐỦ cả hai cập nhật."""
        root = tmp_path
        f = root / 'data' / config.CAU_HINH_FILE_NAME
        f.parent.mkdir(parents=True)
        f.write_text(json.dumps({'dia_ban': 't/p'}, ensure_ascii=False), encoding='utf-8')
        _cong_ghi_sau_khi_ca_hai_da_doc(monkeypatch, config.CAU_HINH_FILE_NAME)
        loi = _chay_song_song(lambda: viec_a(root), lambda: viec_b(root))
        assert not loi, f'luồng lỗi: {loi}'
        d = json.loads(f.read_text(encoding='utf-8'))
        assert kiem(d), f'{ten}: cau_hinh.json sau hai lượt ghi chỉ còn {d} — một cập nhật bị mất'


# ======================================================================== từ test_rs_c6_ghi_nguyen_tu.py
# ---------------------------------------------------------------- T1-304: Bước 1 PHAN_LOAI_DAT.xlsx 0 byte khi bị Dừng
CON = '''\
import importlib, sys, time
from pathlib import Path
sys.path.insert(0, {scripts!r})
tin = Path(sys.argv[1])
{hook}
mod = importlib.import_module({module!r})
sys.argv = [{module!r} + '.py'] + sys.argv[2:]
mod.main()
'''
# Hook: Bước 1 — lần gọi export_land_sheet đầu tiên, tức ngay sau `with pd.ExcelWriter(...)` (pandas mở file 'wb' ngay trong __init__).
HOOK_BUOC1_EXPORT = '''\
S1 = importlib.import_module('1_process_land_data')
def _hook(*a, **k):
    tin.write_text('x')
    time.sleep(600)
S1.export_land_sheet = _hook
'''


def _env(tmp_path):
    return {**os.environ, 'PYTHONUTF8': '1', 'KHO_BACKEND': 'local', 'GTDD_DATA_ROOT': str(tmp_path / 'data_root'),
            'GTDD_KHO_TAM': str(tmp_path / 'kho_tam'), 'GTDD_MAY': 'MAY_T1'}


def _giet_giua_luc_ghi(tmp_path, module, hook, argv):
    """Chạy <module>.main() trong tiến trình con với hook; chờ file `tin` (hook đã tới chỗ ghi) rồi kill (TerminateProcess, như
    taskkill /F của runner.stop). → nội dung log của tiến trình con."""
    kich_ban = tmp_path / f'con_{module}.py'
    kich_ban.write_text(CON.format(scripts=str(SCRIPTS), hook=hook, module=module), encoding='utf-8')
    tin, log = tmp_path / f'dang_ghi_{module}.tin', tmp_path / f'con_{module}.log'
    with open(log, 'w', encoding='utf-8') as f:
        proc = subprocess.Popen([sys.executable, '-X', 'utf8', str(kich_ban), str(tin), *argv], env=_env(tmp_path),
                                stdout=f, stderr=subprocess.STDOUT)
        han = time.monotonic() + 180
        try:
            while not tin.exists():
                if proc.poll() is not None:
                    raise AssertionError('tiến trình con kết thúc trước khi tới chỗ ghi:\n' + log.read_text(encoding='utf-8', errors='replace'))
                assert time.monotonic() < han, 'quá 180 s chưa tới chỗ ghi'
                time.sleep(0.05)                       # đồng bộ hóa với tiến trình con, không phải bằng chứng
        finally:
            proc.kill()
            proc.wait(timeout=60)
    return log.read_text(encoding='utf-8', errors='replace')


# ---------------------------------------------------------------- T1-309 / T4-112: tên sao lưu chỉ tới giây
class _CoDinh(_dt.datetime):
    """Đồng hồ giả: mọi lần hỏi đều trong cùng MỘT giây (08:00:00), micro giây tăng dần như đồng hồ thật. Bản hunter đứng yên cả micro
    giây — điều đồng hồ thật không làm — nên không phân biệt được tên sao lưu tới micro giây."""
    _dem = [0]

    @classmethod
    def now(cls, tz=None):
        cls._dem[0] += 1
        return cls(2026, 10, 29, 8, 0, 0, cls._dem[0] * 1000)


def _nguon(tmp_path, mas):
    src = tmp_path / 'nguon'
    for ma in mas:
        (src / ma).mkdir(parents=True, exist_ok=True)
        _pdf_trang(src / ma / f'{ma}-GCN.pdf')
    return src


def _dong(ma):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}, 'H': 'A'})
    return r


def _ocr_gia(b4):
    """Như process_ho_so: ghi <Mã>.json vào ho_so/<Mã>/, trả (dòng, số vấn đề, thống kê)."""
    def ocr(ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract'):
        d = ingest.thu_muc_ho_so_ket_qua(out_dir, ma)
        d.mkdir(parents=True, exist_ok=True)
        r = _dong(ma)
        (d / f'{ingest.safe_stem(ma)}.json').write_text(
            json.dumps({'ma_ho_so': ma, 'documents': [], 'rows': [r], 'issues': []}, ensure_ascii=False), encoding='utf-8')
        st = {k: 0 for k in b4.TRANG_KEYS}
        st.update({'trang_ok': 1, 'trang_llm': 1, 'giay': 0.1})
        return [r], len(r['_issues']), st
    return ocr


def _chuan_bi(b4, monkeypatch):
    monkeypatch.setattr(b4, 'process_ho_so', _ocr_gia(b4))
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng


def _chay(b4, monkeypatch, *tham_so):
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', 'p1', '--dia-ban', 't/p', '--engine', 'llm', *tham_so])
    b4.main()


class _JsonNgat:
    """json với dump ghi nửa nội dung rồi ngắt (đĩa đầy / mất điện / taskkill giữa lúc ghi) đúng một lần, cho dict có khóa `khoa`."""

    def __init__(self, khoa=None):
        self.khoa, self.da_ngat = khoa, False

    def __getattr__(self, ten):
        return getattr(json, ten)

    def dump(self, obj, fp, **kw):
        s = json.dumps(obj, **kw)
        if isinstance(obj, dict) and (self.khoa is None or self.khoa in obj) and not self.da_ngat:
            self.da_ngat = True
            fp.write(s[: len(s) // 2])
            fp.flush()
            raise OSError('đĩa đầy / ngắt giữa lúc ghi (giả)')
        fp.write(s)


# ---------------------------------------------------------------- T8-208: bộ chuẩn chấm OCR
def _dong_kiem(ma):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf', '_rel': 'Chủ trên GCN',
              '_so_trang': '2 / 2', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_fields_src': {},
              'C': f'AB {ma}', 'D': _dt.date(2020, 1, 1), 'H': f'NGUYEN VAN {ma}', 'I': '012345678901', 'J': _dt.date(1980, 2, 2),
              'T': '5', 'U': '12'})
    return r


def _ra_soat_da_kiem(path, mas):
    import openpyxl
    review.write_review(path, [_dong_kiem(ma) for ma in mas], [], {ma: (1, 1) for ma in mas})
    wb = openpyxl.load_workbook(path)
    ws = wb[review.SHEET]
    for r in range(2, ws.max_row + 1):
        ws.cell(r, 3).value = review.STATUS_DA
    wb.save(path)
    return path


class TestC6GhiNguyenTu:
    """Rà soát C6 — ghi file kết quả không nguyên tử và tên sao lưu trùng (T1-304, T1-309 / T4-112, T8-202, T8-208). Chép từ hunter T1c / T8b.

    Tiến trình con do test tạo (hook ghi file `tin` rồi đứng yên đúng chỗ cần) bị test kill như runner.stop → taskkill /F; vòng chờ file
    `tin` chỉ là đồng bộ hóa, không phải bằng chứng. json "ngắt giữa lúc ghi" = proxy json.dump ghi nửa nội dung rồi ném OSError.

    Khác bản hunter: thêm test tên sao lưu sổ theo dõi (tracker_io, cùng mẫu T4-112) bên cạnh test bảng cập nhật thửa (ban_do); đồng hồ giả
    của T1-309 giữ cùng một giây nhưng micro giây tăng dần (bản hunter đứng yên cả micro giây — đồng hồ thật không vậy); thêm test bộ chuẩn
    cũ hỏng ở nhánh tạo bộ chuẩn (T8-208) và control ghi manifest / tong_ket bình thường (T8-202)."""

    def test_buoc1_bi_dung_khi_bat_dau_xuat_phan_loai_cu_cua_phien_con_0_byte(self, tmp_path):
        """T1-304: `with pd.ExcelWriter(output_file)` mở file đích 'wb' NGAY KHI TẠO và chỉ ghi nội dung lúc đóng: suốt pha xuất,
        PHAN_LOAI_DAT.xlsx trên đĩa là 0 byte. Chạy lại Bước 1 cùng phiên rồi Dừng → kết quả cũ của phiên mất (trang Bản đồ / Bước 2 /
        báo cáo ngày đọc file 0 byte). ĐÚNG mong đợi: bị ngắt thì kết quả cũ của phiên vẫn đọc được, không để lại file tạm mới ở đích."""
        moi, cu, dxl, out = tmp_path / 'moi.xlsx', tmp_path / 'cu.xlsx', tmp_path / 'dxl.xlsx', tmp_path / 'out'
        make_tdp(moi, [('47_1', 1, 47, 1, 'Chủ Giả A', 'Thôn X', 100.5, 'LUC', None), ('47_2', 2, 47, 2, '', 'Thôn X', 50, 'ODT', None)])
        make_tdp(cu, [('48_1', 1, 48, 1, 'Chủ Giả B', 'Thôn Y', 70, 'CLN', None)], thu_hoi_col=True)
        make_processed(dxl, [(99, 1)])
        argv = ['--moi', str(moi), '--cu', str(cu), '--da-xu-ly', str(dxl), '--run-id', 'test', '--out-dir', str(out),
                '--log-dir', str(out / 'logs')]
        proc = subprocess.run([sys.executable, '-X', 'utf8', str(SCRIPTS / '1_process_land_data.py'), *argv], env=_env(tmp_path),
                              capture_output=True, text=True, encoding='utf-8', errors='replace')
        assert proc.returncode == 0, proc.stdout + proc.stderr
        pl = out / 'PHAN_LOAI_DAT.xlsx'
        assert pl.stat().st_size > 0
        assert sorted(p.name for p in out.iterdir() if p.is_file()) == ['PHAN_LOAI_DAT.xlsx']       # chạy xong không sót file tạm

        _giet_giua_luc_ghi(tmp_path, '1_process_land_data', HOOK_BUOC1_EXPORT, argv)     # chạy lại cùng phiên, ngắt ngay khi bắt đầu xuất

        assert pl.stat().st_size > 0, 'PHAN_LOAI_DAT.xlsx bị cắt về 0 byte ngay khi mở ExcelWriter, trước khi ghi sheet nào; không có sao lưu'
        pd.read_excel(pl, sheet_name='TỔNG HỢP', header=1)

    def test_hai_lan_luu_trong_cung_giay_mat_mot_ban_sao_luu(self, tmp_path, monkeypatch):
        """T1-309: tên sao lưu CAP_NHAT_THUA_<%Y%m%d_%H%M%S>.xlsx (ui/core/ban_do.py) chỉ tới GIÂY; tự lưu đổi hai ô liên tiếp trong cùng
        giây → shutil.copy2 đè bản sao lưu trước. ĐÚNG mong đợi: mỗi lần ghi một bản sao lưu riêng (3 lần lưu → 2 bản)."""
        monkeypatch.setattr(BD, 'datetime', _CoDinh)
        p, sl = tmp_path / 'CAP_NHAT_THUA.xlsx', tmp_path / 'sl'
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'v1'}, backup_dir=sl)        # tạo file, chưa có gì để sao lưu
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'v2'}, backup_dir=sl)        # sao lưu bản v1
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'v3'}, backup_dir=sl)        # sao lưu bản v2 — cùng tên → đè bản v1
        assert len(list(sl.glob('*.xlsx'))) == 2, 'bản sao lưu trước bị đè vì tên chỉ tới giây'

    def test_t4_112_so_theo_doi_hai_lan_luu_cung_giay_giu_hai_ban_sao_luu(self, tmp_path, monkeypatch):
        """T4-112 (cùng mẫu tên ở 2_gcn_tracker.luu_so, ui/core/tracker_io.py gọi): hai lượt lưu sổ theo dõi trong cùng giây → hai bản sao
        lưu, không đè nhau."""
        p = _tracker(tmp_path)
        monkeypatch.setattr(tracker_io.T, 'datetime', _CoDinh)
        bk = tmp_path / 'bk'
        tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'lần 1'}}, backup_dir=bk)
        tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'lần 2'}}, backup_dir=bk)
        assert len(list(bk.glob('THEO_DOI_GCN_*.xlsx'))) == 2, 'bản sao lưu trước bị đè vì tên chỉ tới giây'

    # ---------------------------------------------------------------- T8-202: manifest / tong_ket ghi không nguyên tử
    @pytest.fixture(scope='module')
    def b4(self):
        return importlib.import_module('4_ocr_processor')

    @pytest.mark.parametrize('ten, khoa', [('tong_ket.json', 'ocr_bat_dau'), ('manifest.json', 'nguon')])
    def test_json_phien_ghi_khong_nguyen_tu(self, b4, dia_ban_tam, tmp_path, monkeypatch, ten, khoa):
        """T8-202: ngắt giữa lúc ghi manifest.json / tong_ket.json. ĐÚNG mong đợi: ghi file tạm rồi os.replace → file hoặc không có, hoặc
        là JSON hợp lệ (không còn file tạm). Trước khi sửa: file tồn tại nhưng cụt → paths.list_batches coi phiên 'xong' (tong_ket),
        Bước 5 / --chi-tao-ra-soat json.load vỡ, chạy lại bị 'Đã có kết quả OCR'."""
        _chuan_bi(b4, monkeypatch)
        src = _nguon(tmp_path, ['HS1'])
        td = dia_ban_tam.thu_muc_dot('p1')
        monkeypatch.setattr(b4, 'json', _JsonNgat(khoa))
        with pytest.raises(OSError, match='ngắt giữa lúc ghi'):
            _chay(b4, monkeypatch, '--source', str(src))
        f = td['DOT'] / ten
        if f.exists():
            try:
                json.loads(f.read_text(encoding='utf-8'))
            except ValueError as e:
                pytest.fail(f'{ten} tồn tại nhưng cụt (ghi thẳng file đích, không qua file tạm): {e}')
        assert not list(td['DOT'].glob('*.json.tmp'))

    def test_control_t8_202_ocr_xong_ghi_du_manifest_tong_ket(self, b4, dia_ban_tam, tmp_path, monkeypatch):
        """CONTROL: không ngắt → manifest.json và tong_ket.json đọc được, không sót file tạm."""
        _chuan_bi(b4, monkeypatch)
        _chay(b4, monkeypatch, '--source', str(_nguon(tmp_path, ['HS1'])))
        td = dia_ban_tam.thu_muc_dot('p1')
        assert json.loads(td['MANIFEST'].read_text(encoding='utf-8'))['nguon'] and json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
        assert not list(td['DOT'].glob('*.json.tmp'))

    def test_tao_chuan_ngat_giua_chung_khong_mat_bo_chuan_cu(self, tmp_path, monkeypatch):
        """T8-208a: --tao-chuan-tu-ra-soat đè lên bộ chuẩn đang có; ghi bị ngắt. ĐÚNG mong đợi: ghi file tạm rồi os.replace → bộ chuẩn cũ
        (tài sản dựng từ dòng người kiểm đã đối chiếu) còn nguyên. Trước khi sửa: bo_chuan.json cụt — mất cả cũ lẫn mới."""
        chuan = tmp_path / 'chuan' / 'bo_chuan.json'
        chuan.parent.mkdir()
        cu = {'_nguon': 'cũ', 'HS9': {'gcn': {'C': 'AB HS9'}, 'nguoi': [{'I': '000000000009', 'H': 'LE VAN HS9', 'J': '', 'K': '', 'L': ''}]}}
        chuan.write_text(json.dumps(cu, ensure_ascii=False), encoding='utf-8')
        xlsx = _ra_soat_da_kiem(tmp_path / 'ra_soat.xlsx', ['HS1'])
        monkeypatch.setattr(dg, 'json', _JsonNgat())
        monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--tao-chuan-tu-ra-soat', str(xlsx), '--chuan', str(chuan)])
        with pytest.raises(OSError, match='ngắt giữa lúc ghi'):
            dg.main()
        try:
            moi = json.loads(chuan.read_text(encoding='utf-8'))
        except ValueError as e:
            pytest.fail(f'bo_chuan.json cụt sau khi ghi bị ngắt — mất bộ chuẩn cũ: {e}')
        assert 'HS9' in moi and not list(chuan.parent.glob('*.tmp'))

    def test_bo_chuan_hong_bao_ro_khong_traceback(self, dia_ban_tam, tmp_path, monkeypatch):
        """T8-208b: bộ chuẩn hỏng (hệ quả 208a, hoặc sửa tay sai). ĐÚNG mong đợi: SystemExit '✗ Bộ chuẩn … không đọc được: … — tạo lại bằng
        --tao-chuan-tu-ra-soat'. Trước khi sửa: traceback json.JSONDecodeError."""
        td = dia_ban_tam.thu_muc_dot('p1')
        (td['HO_SO'] / 'HS1').mkdir(parents=True)
        (td['HO_SO'] / 'HS1' / 'HS1.json').write_text(json.dumps({'ma_ho_so': 'HS1', 'rows': [_dong_kiem('HS1')]}, default=str), encoding='utf-8')
        chuan = tmp_path / 'bo_chuan.json'
        chuan.write_text('{"_nguon": "cũ", "HS1": {"gcn": {"C": "AB HS1"', encoding='utf-8')
        monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--dot', 'p1', '--dia-ban', 't/p', '--chuan', str(chuan)])
        with pytest.raises(SystemExit, match='Bộ chuẩn .*không đọc được.*--tao-chuan-tu-ra-soat'):
            dg.main()

    def test_t8_208_tao_chuan_khi_bo_cu_hong_bao_ro(self, tmp_path, monkeypatch):
        """Cùng T8-208b ở nhánh tạo bộ chuẩn: bộ chuẩn cũ hỏng → ✗ nói rõ file nào và cách xử lý (không traceback, không ghi đè lặng lẽ)."""
        chuan = tmp_path / 'bo_chuan.json'
        chuan.write_text('{"_nguon": "cũ", "HS9": ', encoding='utf-8')
        xlsx = _ra_soat_da_kiem(tmp_path / 'ra_soat.xlsx', ['HS1'])
        monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--tao-chuan-tu-ra-soat', str(xlsx), '--chuan', str(chuan)])
        with pytest.raises(SystemExit, match='Bộ chuẩn cũ .*không đọc được.*đổi tên hoặc xóa'):
            dg.main()
        assert chuan.read_text(encoding='utf-8') == '{"_nguon": "cũ", "HS9": '

    def test_control_thieu_bo_chuan_bao_ro_cli(self, dia_ban_tam, tmp_path, monkeypatch):
        """Rào chắn hiện có: CLI --dot không có bộ chuẩn → ✗ gợi cách tạo; --tao-chuan-tu-ra-soat không có dòng Đã kiểm → ✗ giữ bộ chuẩn
        cũ. (Chấm điểm theo bộ chuẩn chỉ còn ở dòng lệnh — giao diện bỏ chế độ này 29/10/2026.)"""
        td = dia_ban_tam.thu_muc_dot('p1')
        (td['HO_SO'] / 'HS1').mkdir(parents=True)
        (td['HO_SO'] / 'HS1' / 'HS1.json').write_text(json.dumps({'ma_ho_so': 'HS1', 'rows': [_dong_kiem('HS1')]}, default=str), encoding='utf-8')
        chuan = tmp_path / 'bo_chuan.json'
        monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--dot', 'p1', '--dia-ban', 't/p', '--chuan', str(chuan)])
        with pytest.raises(SystemExit, match='Chưa có bộ chuẩn .*--tao-chuan-tu-ra-soat hoặc --tao-chuan-tu-dot'):
            dg.main()
        assert not dia_ban_tam.BO_CHUAN_JSON.exists()
        xlsx =review.write_review(tmp_path / 'chua_kiem.xlsx', [_dong_kiem('HS1')], [], {'HS1': (1, 1)}) or tmp_path / 'chua_kiem.xlsx'
        chuan.write_text('{"_nguon": "cũ", "HS9": {"gcn": {}, "nguoi": []}}', encoding='utf-8')
        monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--tao-chuan-tu-ra-soat', str(xlsx), '--chuan', str(chuan)])
        with pytest.raises(SystemExit, match='Không có dòng nào để làm bộ chuẩn .*giữ nguyên bộ chuẩn cũ'):
            dg.main()
        assert 'HS9' in json.loads(chuan.read_text(encoding='utf-8'))


# ======================================================================== từ test_rs_c2c_libreoffice.py
DONG_SOFFICE = ('convert C:\\Users\\x\\Bá Nin Land Documents\\data\\t\\p\\dau_vao\\excel\\TDP Bích Động.xls -> '
                'C:\\Users\\x\\Bá Nin Land Documents\\data\\t\\p\\TDP Bích Động.xlsx using filter : Calc MS Excel 2007 XML\n')


def _soffice_gia(tmp_path, bytes_ra, ma=0):
    """'soffice' giả: file .cmd in đúng các byte bytes_ra ra stdout (như soffice in dòng `convert <đường dẫn> -> …`) rồi thoát mã ma."""
    ra = tmp_path / 'ra.bin'
    ra.write_bytes(bytes_ra)
    cmd = tmp_path / 'soffice.cmd'
    cmd.write_text(f'@echo off\r\ntype "{ra}"\r\nexit /b {ma}\r\n', encoding='ascii')
    return cmd


class TestC2cLibreoffice:
    """Rà soát C2c — T4-208: lệnh LibreOffice (excel_io.chay_soffice, ocr/excel_report.recalc_check) đọc stdout/stderr của soffice không
    errors='replace'. Script chạy ở chế độ UTF-8 (-X utf8 / PYTHONUTF8=1 của giao diện), soffice in dòng `convert <đường dẫn có dấu>` theo
    bảng mã ANSI của Windows → luồng đọc của subprocess chết (traceback '_readerthread' vào log), stdout None; soffice lỗi thì
    convert_with_libreoffice ném AttributeError thay câu 'LibreOffice không chuyển được …'. soffice giả: file .cmd in đúng các byte cho trước."""

    def test_t4_208_chay_soffice_stdout_cp1252_vo_UnicodeDecodeError(self, dia_ban_tam, tmp_path, monkeypatch):
        """chay_soffice trả CompletedProcess có stdout là chuỗi (đọc được dòng convert), không để luồng đọc chết."""
        import excel_io
        assert sys.flags.utf8_mode == 1, 'chạy test bằng python -X utf8 như giao diện / runner'
        cmd_path = _soffice_gia(tmp_path, DONG_SOFFICE.encode('cp1252', errors='replace'))
        monkeypatch.setattr(config, 'find_libreoffice', lambda: cmd_path)
        cmd = excel_io.lenh_soffice('--convert-to', 'xlsx', '--outdir', str(tmp_path), 'x.xls')
        try:
            kq = excel_io.chay_soffice(cmd, 'chuyển TDP Bích Động.xls', timeout=60)
        except UnicodeDecodeError as e:
            pytest.fail(f'UnicodeDecodeError lọt ra ngoài chay_soffice: {e}')
        assert isinstance(kq.stdout, str) and 'convert' in kq.stdout, f'stdout soffice mất: {kq.stdout!r}'

    def test_t4_208b_convert_with_libreoffice_loi_thanh_AttributeError(self, dia_ban_tam, tmp_path, monkeypatch):
        """soffice thất bại (mã 1, không ra file): Bước 1 phải nhận RuntimeError 'LibreOffice không chuyển được …' kèm cách xử lý
        (1_process_land_data bắt RuntimeError → ✗), không phải AttributeError 'NoneType' object has no attribute 'strip'."""
        import excel_io
        cmd_path = _soffice_gia(tmp_path, DONG_SOFFICE.encode('cp1252', errors='replace'), ma=1)
        monkeypatch.setattr(config, 'find_libreoffice', lambda: cmd_path)
        nguon = tmp_path / 'TDP x.xls'
        nguon.write_bytes(b'xls')
        with pytest.raises(RuntimeError) as e:
            excel_io.convert_with_libreoffice(nguon, tmp_path / 'ra', timeout=60)
        assert 'LibreOffice không chuyển được TDP x.xls' in str(e.value) and 'Lưu dưới dạng .xlsx' in str(e.value), str(e.value)
        assert 'convert' in str(e.value)                                           # chi tiết soffice in ra vẫn còn

    def test_t4_208_control_recalc_check_khong_vo(self, dia_ban_tam, tmp_path, monkeypatch):
        """Control (xanh trước và sau): Bước 5 excel_report.recalc_check cùng đầu ra soffice đó không vỡ, chỉ ghi dòng lỗi LibreOffice."""
        import openpyxl
        from ocr import excel_report
        bc = tmp_path / 'bao_cao.xlsx'
        openpyxl.Workbook().save(bc)
        cmd_path = _soffice_gia(tmp_path, DONG_SOFFICE.encode('cp1252', errors='replace'))
        monkeypatch.setattr(config, 'find_libreoffice', lambda: cmd_path)
        kq = excel_report.recalc_check(bc, 0, tmp_path / 'log')
        assert kq['loi'] and kq['loi'][0].startswith('LibreOffice'), kq


# ======================================================================== từ test_rs_c6_libreoffice.py
LO_THAT = bool(config.find_libreoffice()) and sys.platform == 'win32'


# ---------------------------------------------------------------- tiện ích (chép từ hunter T4a)
def _soffice_gia_c6_libreoffice(lenh):
    """subprocess.run giả: ghi lại lệnh, tạo file .xlsx đầu ra như soffice --convert-to."""
    def run(cmd, **kw):
        lenh.append(list(cmd))
        out_dir, src = Path(cmd[cmd.index('--outdir') + 1]), Path(cmd[-1])
        wb = openpyxl.Workbook()
        wb.active.append(['Tên chủ bịa', '000000000000'])
        wb.save(out_dir / (src.stem + '.xlsx'))
        return subprocess.CompletedProcess(cmd, 0, '', '')
    return run


# ---------------------------------------------------------------- T4-110: mỗi tiến trình một hồ sơ LibreOffice
CON_HO_SO = '''\
import sys, time, pathlib
sys.path.insert(0, {scripts!r})
import excel_io
print(excel_io.thu_muc_ho_so_lo(), flush=True)
co = pathlib.Path(sys.argv[1])
han = time.monotonic() + 60
while not co.exists() and time.monotonic() < han:
    time.sleep(0.05)
'''


def _xlsx_nho(f):
    wb = openpyxl.Workbook()
    wb.active['A1'], wb.active['A2'], wb.active['A3'] = 2, 3, '=A1*A2'
    wb.save(f)
    return f


def _xlsx_lon(f, n=60000):
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in range(1, n + 1):
        ws.cell(r, 1, r)
        ws.cell(r, 2, f'=A{r}*2+SUM(A$1:A{r})')
    wb.save(f)
    return f


def _so_bin():
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq soffice.bin', '/FO', 'CSV', '/NH'], capture_output=True, text=True).stdout
    return sum(1 for ln in out.splitlines() if ln.startswith('"soffice.bin"'))


def _hai_lenh_chong_nhau(tmp_path, monkeypatch, ho_so_1, ho_so_2):
    """Lệnh 1 (excel_io.lenh_soffice, hồ sơ 1) đang tính file lớn thì lệnh 2 (convert_with_libreoffice, hồ sơ 2) bắt đầu.
    → (kết quả lệnh 2: đường dẫn hoặc RuntimeError, lệnh 1 còn chạy khi lệnh 2 xong?)."""
    for h in {ho_so_1, ho_so_2}:                                  # khởi tạo hồ sơ trước: lần đầu của hồ sơ mới ở đường dẫn dài
        monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda h=h: h)      # có thể thoát 0xC0000409 (T8-211) → thử tới 3 lần
        for lan in range(3):
            try:
                excel_io.convert_with_libreoffice(_xlsx_nho(tmp_path / 'am.xlsx'), tmp_path / f'am_{h.name}')
                break
            except RuntimeError:
                if lan == 2:
                    raise
    lon, nho = _xlsx_lon(tmp_path / 'lon.xlsx'), _xlsx_nho(tmp_path / 'nho.xlsx')
    monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: ho_so_1)
    truoc = _so_bin()
    p1 = subprocess.Popen(excel_io.lenh_soffice('--convert-to', 'xlsx', '--outdir', str(tmp_path / 'out1'), str(lon)),
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        het = time.time() + 30
        while time.time() < het and p1.poll() is None and _so_bin() <= truoc:
            time.sleep(0.2)
        time.sleep(1.0)                                           # đồng bộ: lệnh 1 đã nạp hồ sơ, đang tính (không phải bằng chứng)
        if p1.poll() is not None:
            pytest.skip('lệnh 1 xong trước khi lệnh 2 bắt đầu — không tạo được chồng lấn')
        monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: ho_so_2)
        try:
            kq = excel_io.convert_with_libreoffice(nho, tmp_path / 'out2', timeout=120)
        except RuntimeError as e:
            kq = e
        return kq, p1.poll() is None
    finally:
        p1.wait(timeout=300)


class TestC6Libreoffice:
    """Rà soát C6 — LibreOffice headless và thư mục tạm của excel_io (T11-101, T4-110, T8-211, T4-111). Chép từ hunter T4a / T11 / T8b.

    - T4-110 / T11-101: mọi lệnh soffice dùng chung một hồ sơ data/_he_thong/libreoffice/ — hai tiến trình (Bước 1 chuyển .xls, báo cáo
      ngày tính lại theo lịch, Bước 5 kiểm công thức, hay pytest chạy cùng app trên một cây) chồng nhau thì lệnh sau thoát mã 1, không ra
      file, không lời nào. Mong đợi: mỗi tiến trình một hồ sơ (p<pid>), dọn khi tiến trình thoát; bộ test một hồ sơ riêng của lần chạy.
    - T8-211: soffice thoát không ra file (hồ sơ mới ở đường dẫn dài → 0xC0000409) thì thông báo trống. Mong đợi: có mã thoát + cách xử lý.
    - T4-111: load_values để lại %TEMP%\\gtdd_xlsx_* (bản chuyển đổi Excel TDP: tên chủ, CCCD, địa chỉ). Mong đợi: dọn ngay sau khi nạp.

    Khác bản hunter:
    - test_T4_110: bản hunter dùng hai LUỒNG trong cùng tiến trình (giả lập hai tiến trình) và đòi hai hồ sơ khác nhau; mọi lệnh soffice
      của sản phẩm chạy trong tiến trình script bước riêng (runner / lịch / bộ chạy kho), mỗi script gọi soffice tuần tự — nên ở đây là hai
      TIẾN TRÌNH con thật, sống cùng lúc, hỏi excel_io.thu_muc_ho_so_lo().
    - test_hai_lenh_soffice_cung_ho_so…: hunter chấp nhận "lệnh sau ra file HOẶC báo rõ lý do" (docstring) nhưng chỉ assert ra file; hai
      lệnh chồng nhau trên CÙNG hồ sơ (test tự ép) vẫn có thể thoát mã 1 — giờ chấp nhận khi câu lỗi có mã thoát.
    - test_recalc_check_ho_so_lo_moi_duong_dan_dai: cùng mong đợi của hunter ("nếu vẫn lỗi thì thông báo phải có mã thoát").
    - test_ho_so_libreoffice_cua_bo_test…: hồ sơ của lần pytest nằm trong --basetemp, hoặc dưới %TEMP%\\gtdd_lo_test_* khi basetemp dài
      (hồ sơ mới ở đường dẫn dài làm soffice tự dừng — T8-211); điều cốt lõi là không dùng chung với app trên cùng cây.
    - test_chung_cu_lan_hai_cung_ho_so_chay_duoc (chứng cứ cơ chế của hunter) không chép: nó khẳng định đúng câu lỗi trống cũ."""

    # ---------------------------------------------------------------- T4-111: thư mục tạm gtdd_xlsx_* không dọn
    def test_T4_111_excel_io_thu_muc_tam_gtdd_xlsx_khong_duoc_don(self, tmp_path, monkeypatch, dia_ban_tam):
        """T4-111 (excel_io.py load_values): chuyển .xls/.ods hoặc file công thức chưa lưu qua tempfile.mkdtemp('gtdd_xlsx_') rồi KHÔNG
        xóa → bản chuyển đổi của Excel TDP nằm lại %TEMP%. MONG ĐỢI: sau load_values (workbook đã nạp vào bộ nhớ) thư mục tạm được dọn."""
        temp = tmp_path / 'TEMP'
        temp.mkdir()
        monkeypatch.setattr(tempfile, 'tempdir', str(temp))              # %TEMP% giả, không đụng máy thật
        monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
        monkeypatch.setattr(excel_io.subprocess, 'run', _soffice_gia_c6_libreoffice([]))
        src = tmp_path / 'TDP Bịa 2026.xls'
        src.write_bytes(b'x')
        truoc = set(temp.glob('gtdd_xlsx_*'))
        wb = excel_io.load_values(src)
        assert wb.active['A1'].value == 'Tên chủ bịa'                     # đọc đúng bản đã chuyển
        wb.close()
        con = set(temp.glob('gtdd_xlsx_*')) - truoc
        assert not con, ('thư mục tạm còn lại sau load_values: ' + ', '.join(f'{p.name}/{[q.name for q in p.iterdir()]}' for p in con))

    def test_T4_111_loi_libreoffice_cung_don_thu_muc_tam(self, tmp_path, monkeypatch, dia_ban_tam):
        """Cùng T4-111, nhánh lỗi: LibreOffice không chuyển được → RuntimeError như cũ, thư mục tạm vẫn được dọn."""
        temp = tmp_path / 'TEMP'
        temp.mkdir()
        monkeypatch.setattr(tempfile, 'tempdir', str(temp))
        monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
        monkeypatch.setattr(excel_io.subprocess, 'run', lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, '', ''))
        src = tmp_path / 'TDP Bịa 2026.xls'
        src.write_bytes(b'x')
        with pytest.raises(RuntimeError, match='LibreOffice không chuyển được'):
            excel_io.load_values(src)
        assert not list(temp.glob('gtdd_xlsx_*'))

    @pytest.mark.ho_so_lo_that
    def test_T4_110_hai_tien_trinh_cung_ho_so_libreoffice_chung(self, tmp_path):
        """T4-110 (excel_io.thu_muc_ho_so_lo / lenh_soffice): ở chế độ máy mọi lệnh soffice headless dùng chung -env:UserInstallation =
        data/_he_thong/libreoffice. Bước 1 (.xls) chạy cùng lúc báo cáo ngày theo lịch / Bước 5 → hai soffice cùng hồ sơ, bản thứ hai thoát
        mã 1 không ra file. MONG ĐỢI: hai tiến trình sống cùng lúc có hai hồ sơ khác nhau dưới data/_he_thong/libreoffice/, mỗi hồ sơ
        được dọn khi tiến trình của nó thoát."""
        goc = tmp_path / 'root'
        (goc / 'data').mkdir(parents=True)
        env = {**os.environ, config.DATA_ROOT_ENV: str(goc), config.KHO_BACKEND_ENV: 'local', 'PYTHONUTF8': '1'}
        kb = tmp_path / 'con.py'
        kb.write_text(CON_HO_SO.format(scripts=str(SCRIPTS)), encoding='utf-8')
        co = tmp_path / 'xong.co'
        ps = [subprocess.Popen([sys.executable, '-X', 'utf8', str(kb), str(co)], env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace') for _ in range(2)]
        try:
            ho_so = [Path(p.stdout.readline().strip()) for p in ps]          # cả hai còn sống (chờ file cờ)
            assert all(h.is_dir() for h in ho_so), ho_so
            assert ho_so[0] != ho_so[1], f'hai tiến trình chạy đồng thời cùng một hồ sơ LibreOffice: {ho_so[0]}'
            assert all((goc / 'data' / '_he_thong' / 'libreoffice').resolve() in h.resolve().parents for h in ho_so), ho_so
        finally:
            co.write_text('x')
            for p in ps:
                p.wait(timeout=60)
        assert not any(h.exists() for h in ho_so), f'hồ sơ LibreOffice của tiến trình đã thoát chưa được dọn: {ho_so}'

    @pytest.mark.ho_so_lo_that
    def test_T4_110_ho_so_cua_tien_trinh_da_chet_duoc_don(self, dia_ban_tam):
        """Hồ sơ sót của tiến trình đã chết (bị giết trước atexit) được dọn ở lần tạo hồ sơ kế tiếp; hồ sơ của chính tiến trình giữ nguyên."""
        goc = Path(dia_ban_tam.HE_THONG_DIR) / 'libreoffice'
        p = subprocess.Popen([sys.executable, '-c', 'pass'])
        p.wait(timeout=60)
        sot = goc / f'p{p.pid}' / 'user'
        sot.mkdir(parents=True)
        (sot / 'registrymodifications.xcu').write_text('x', encoding='utf-8')
        excel_io._ho_so_da_tao.discard(goc / f'p{os.getpid()}')            # lần đầu tiến trình này tạo hồ sơ dưới cây tạm
        d = excel_io.thu_muc_ho_so_lo()
        assert d == goc / f'p{os.getpid()}' and d.is_dir()
        assert not sot.parent.exists(), 'hồ sơ của tiến trình đã chết còn nằm lại'

    # ---------------------------------------------------------------- T11-101: hồ sơ LibreOffice của bộ test
    def test_ho_so_libreoffice_cua_bo_test_nam_trong_basetemp(self, tmp_path_factory):
        """Hồ sơ LibreOffice mà mọi test write_report / recalc dùng phải riêng của lần pytest này (trong --basetemp, hoặc %TEMP%\\gtdd_lo_test_*
        khi basetemp dài), không phải hồ sơ của app trên cùng cây (chay_giao_dien.bat: data/_he_thong/libreoffice)."""
        ho_so = Path(excel_io.thu_muc_ho_so_lo()).resolve()
        cua_app = (Path(config.PROJECT_ROOT) / 'data' / '_he_thong' / 'libreoffice').resolve()
        assert ho_so != cua_app and cua_app not in ho_so.parents, f'bộ test dùng chung hồ sơ LibreOffice với app trên cây này: {ho_so}'
        rieng = tmp_path_factory.getbasetemp().resolve() in ho_so.parents or ho_so.name.startswith('gtdd_lo_test_')
        assert rieng and len(str(ho_so)) <= 100, ho_so

    @pytest.mark.skipif(not LO_THAT, reason='cần LibreOffice trên Windows')
    def test_hai_lenh_soffice_cung_ho_so_chong_nhau_deu_chay_duoc(self, tmp_path, monkeypatch):
        """Hai soffice CÙNG hồ sơ chồng nhau (trước 29/10/2026: Bước 1 .xls đúng lúc báo cáo ngày / Bước 5, hay pytest cùng app trên một
        cây). Mong đợi: lệnh sau vẫn ra file, hoặc báo rõ lý do (mã thoát + cách xử lý) thay vì câu lỗi trống."""
        h = tmp_path / 'ho_so_chung'
        kq, _ = _hai_lenh_chong_nhau(tmp_path, monkeypatch, h, h)
        assert not isinstance(kq, RuntimeError) or ('mã thoát' in str(kq) and 'Task Manager' in str(kq)), str(kq)

    @pytest.mark.skipif(not LO_THAT, reason='cần LibreOffice trên Windows')
    def test_control_hai_lenh_soffice_khac_ho_so_chong_nhau_deu_chay_duoc(self, tmp_path, monkeypatch):
        kq, _ = _hai_lenh_chong_nhau(tmp_path, monkeypatch, tmp_path / 'ho_so_1', tmp_path / 'ho_so_2')
        assert not isinstance(kq, RuntimeError), str(kq)
        assert openpyxl.load_workbook(kq, data_only=True).active['A3'].value == 6

    # ---------------------------------------------------------------- T8-211: soffice không ra file → câu lỗi có mã thoát
    def test_t8_211_soffice_khong_ra_file_bao_ma_thoat_va_cach_xu_ly(self, tmp_path, monkeypatch, dia_ban_tam):
        """soffice thoát không tạo file, không in gì (hồ sơ mới ở đường dẫn dài: 0xC0000409; soffice khác giữ hồ sơ: mã 1). Mong đợi: câu
        lỗi của Bước 5 (recalc_check) và của Bước 1 / báo cáo ngày (convert_with_libreoffice) có mã thoát và cách xử lý — trước chỉ có
        'LibreOffice không tạo file: ' trống."""
        from ocr import excel_report
        monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
        monkeypatch.setattr(excel_io.subprocess, 'run', lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, '', ''))
        src = tmp_path / 'TDP A.xls'
        src.write_bytes(b'x')
        with pytest.raises(RuntimeError) as e:
            excel_io.convert_with_libreoffice(src, tmp_path / 'ra')
        assert 'TDP A.xls' in str(e.value) and 'mã thoát 1' in str(e.value) and 'Task Manager' in str(e.value), str(e.value)

        bc = tmp_path / 'bao_cao.xlsx'
        openpyxl.Workbook().save(bc)
        monkeypatch.setattr(excel_report.subprocess, 'run', lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0xC0000409, '', ''))
        dai = Path(tempfile.gettempdir()) / ('x' * 200)              # câu "đường dẫn quá dài" chỉ khi hồ sơ thật sự nằm sâu (RV-3)
        monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: dai)
        kq = excel_report.recalc_check(bc, 0, tmp_path / 'log')
        assert not kq['dat'] and len(kq['loi']) == 1, kq
        assert 'mã thoát 0xC0000409' in kq['loi'][0] and 'đường dẫn' in kq['loi'][0] and 'chạy lại' in kq['loi'][0], kq['loi']

    @pytest.mark.skipif(not LO_THAT, reason='máy không có LibreOffice')
    def test_recalc_check_ho_so_lo_moi_duong_dan_dai(self, tmp_path, monkeypatch):
        """T8-211 (excel_report.recalc_check): hồ sơ LibreOffice MỚI dưới tmp_path (đường dẫn dài) — lần khởi động đầu soffice có thể thoát
        0xC0000409 không stderr. ĐÚNG mong đợi: báo cáo đạt kiểm công thức, hoặc nếu vẫn lỗi thì thông báo phải có mã thoát."""
        from datetime import date
        from ocr import excel_report
        dong = {'C': 'AB 000001', 'D': date(2025, 1, 14), 'E': 'CN 1', 'H': 'Nguyễn Văn Giả', 'I': '012345678901', 'J': date(1990, 5, 30),
                'K': 'Nam', 'L': 'Thôn C', 'T': '84', 'U': '15', 'X': 'TDP X', 'B': '07777', 'Z': 'ODT', 'AA': 300.0, 'AY': 'Loại 4',
                '_ma_ho_so': 'AB 000001', '_file_gcn': 'AB 000001-GCN.pdf', '_file_gt': 'AB 000001-GT.pdf', '_rel': 'Chủ trên GCN',
                '_so_trang': '2 / 2', '_thoi_han': 'Lâu dài', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_ly_do_chua_dat': ''}
        prof = tmp_path / 'ho_so_libreoffice_moi'
        prof.mkdir()
        monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: prof)
        path, _ = excel_report.write_report(config.EXCEL_OCR_TEMPLATE, [dong], tmp_path / 'bc' / 'BaoCao.xlsx', 'test',
                                            {'pdf_hop_le': 1, 'pdf_bo_qua': 0, 'pdf_loi': 0, 'ho_so': 1, 'bo_qua': []})
        check = excel_report.recalc_check(path, 1, tmp_path / 'logs')
        assert check['dat'] or (check['loi'] and 'mã thoát' in check['loi'][0]), \
            f'{check["loi"]} (mã thoát soffice không được ghi lại — người vận hành không biết vì sao)'


# ======================================================================== từ test_rs_c2c_ma_phien_xong_ban_do.py
# ---------------------------------------------------------------- T8-105
def _kiem(base, ma):
    """Hành vi đúng: ValueError (mã không hợp lệ) hoặc DOT là con trực tiếp của base và khác base."""
    try:
        td = config.thu_muc_dot(ma, dot_dir=base)
    except ValueError:
        return
    d = td['DOT'].resolve()
    assert d != base.resolve() and d.parent == base.resolve(), f'mã phiên {ma!r} → {td["DOT"]} (ngoài dot/ hoặc không phải con trực tiếp của {base})'


MA_RAW = {'doan': [{'level': 'Level 10', 'kind': 'line', 'pts': [(x + 406503, y + 2351807) for x, y in p]} for p in
                   [[(0, 0), (10, 0)], [(10, 0), (10, 10)], [(10, 10), (0, 10)], [(0, 10), (0, 0)]]],
          'texts': [{'level': 'L1', 'lines': ['5', '100', 'ODT'], 'x': 406508, 'y': 2351812}]}


class _PhienGia:
    moi = True

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestC2cMaPhienXongBanDo:
    """Rà soát C2c — T8-105: config.thu_muc_dot ghép base/nfc(ma_dot) không kiểm mã phiên ('..', đường dẫn tuyệt đối, '/', '\\', ':',
    ký tự Windows cấm, mã rỗng trỏ ra ngoài dot/ của địa bàn); dòng lệnh của mọi script bước báo ✗ thay traceback.
    T9-904: dòng 'XONG: n/m tờ ghi vào …' của xuat_ban_do.py trừ cả lỗi giai đoạn 1 (file không đọc được) vào số tờ giai đoạn 2 đã ghi.
    Không cần MicroStation: PhienMicroStation / doc_dgn.doc thay bằng bản giả."""

    @pytest.mark.parametrize('ma', ['..', '../ngoai', 'a/b', 'a\\b', '', 'phien:1', 'a?b', 'phien.'])
    def test_t8_105_ma_phien_khong_hop_le_phai_bi_tu_choi(self, tmp_path, ma):
        """'..' / '../ngoai' thoát khỏi dot/; 'a/b', 'a\\b' lồng thư mục; '' trỏ vào chính dot/; ':', '?' Windows không nhận; dấu chấm cuối
        Windows tự bỏ (hai mã khác nhau thành một thư mục)."""
        base = tmp_path / 'dot'
        base.mkdir()
        _kiem(base, ma)
        with pytest.raises(ValueError, match='Mã phiên'):
            config.thu_muc_dot(ma, dot_dir=base)

    def test_t8_105_ma_phien_duong_dan_tuyet_doi_thay_ca_goc(self, tmp_path):
        """Path(base) / 'C:\\...' bỏ hẳn base → kết quả phiên ghi ra ngoài data/."""
        base = tmp_path / 'dot'
        base.mkdir()
        _kiem(base, str(tmp_path / 'ngoai_data'))
        with pytest.raises(ValueError):
            config.thu_muc_dot(str(tmp_path / 'ngoai_data'), dot_dir=base)

    @pytest.mark.parametrize('ma', ['phien_2026-10-29', 'Bích Động 1', 'p1', 'phien_29.10'])
    def test_t8_105_ma_phien_hop_le_van_dung_duoc(self, tmp_path, ma):
        td = config.thu_muc_dot(ma, dot_dir=tmp_path)
        assert td['DOT'].parent == tmp_path and td['DOT'].name == config.nfc(ma)

    def test_t8_105_dong_lenh_bao_loi_khong_traceback(self, dia_ban_tam, monkeypatch):
        """Dòng lệnh: --dot '29/10' → SystemExit '✗ … Mã phiên …' ngay khi chọn địa bàn (config.ap_dung_dia_ban), trước khi ghi gì."""
        b5 = load_script('5_export_ocr_report.py')
        monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', '29/10', '--dia-ban', 't/p'])
        with pytest.raises(SystemExit, match='Mã phiên'):
            b5.main()

    def test_t8_105_control_che_do_kho_chan_hai_cham_va_ky_tu_cam(self):
        """CONTROL: đường dẫn logic trên kho (kho/dinh_danh.chuan_duong_dan) từ chối '.', '..' và ký tự Windows cấm."""
        for xau in ('t/p/dot/..', 't/p/dot/../x', 't/p/dot/a?b'):
            with pytest.raises(ValueError):
                dd.chuan_duong_dan(xau)
        assert dd.chuan_duong_dan('t/p/dot/phien_01') == 't/p/dot/phien_01'

    def test_t9_904_xong_khong_tru_loi_giai_doan_1_vao_so_to_da_ghi(self, tmp_path, monkeypatch, capsys):
        """Hai file, DC82.dgn MicroStation không mở được (giai đoạn 1), tờ 81 ghi đủ → 'XONG: 1/1 tờ …, 1 lỗi' (trước: 'XONG: 0/1 tờ')."""
        import xuat_ban_do as X
        from ban_do import doc_dgn

        def doc_gia(path, log=print, cach='dxf', pid_dir=None, ms=None):
            if Path(path).name == 'DC82.dgn':
                raise doc_dgn.LoiMicroStation(f'MicroStation không mở được {path}: (-2147023174, RPC server unavailable)')
            return json.loads(json.dumps(MA_RAW))

        monkeypatch.setattr(doc_dgn, 'PhienMicroStation', _PhienGia)
        monkeypatch.setattr(doc_dgn, 'doc', doc_gia)
        for ten in ('DC81.dgn', 'DC82.dgn'):
            (tmp_path / ten).write_bytes(b'')
        out = tmp_path / 'ban_do'
        ma = X.main(['--dgn', str(tmp_path / 'DC81.dgn'), str(tmp_path / 'DC82.dgn'), '--out', str(out), '--doc-lai',
                     '--song-song', '1', '--phien-ms', '1'])
        o = capsys.readouterr().out
        tj = json.loads((out / '81.json').read_text(encoding='utf-8'))
        assert not tj['loi'] and len(tj['thua']) == 1                 # tờ 81 ghi đủ, không lỗi
        dong = [d for d in o.splitlines() if d.startswith('XONG')]
        assert dong and dong[0].startswith('XONG: 1/1 tờ') and dong[0].endswith(', 1 lỗi'), dong
        assert ma == 1                                                # vẫn báo có lỗi (file DC82 chưa đọc được)

    def test_t9_904_doi_chung_khong_loi_giai_doan_1(self, tmp_path, monkeypatch, capsys):
        """Đối chứng (xanh trước và sau): không có file đọc lỗi thì dòng XONG đếm đúng."""
        import xuat_ban_do as X
        from ban_do import doc_dgn
        monkeypatch.setattr(doc_dgn, 'PhienMicroStation', _PhienGia)
        monkeypatch.setattr(doc_dgn, 'doc', lambda *a, **k: json.loads(json.dumps(MA_RAW)))
        (tmp_path / 'DC81.dgn').write_bytes(b'')
        out = tmp_path / 'ban_do'
        assert X.main(['--dgn', str(tmp_path / 'DC81.dgn'), '--out', str(out), '--doc-lai', '--song-song', '1', '--phien-ms', '1']) == 0
        assert 'XONG: 1/1 tờ' in capsys.readouterr().out


# ======================================================================== từ test_rs_c6_tien_trinh.py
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


# ---------------------------------------------------------------- T4-204: hai phiên thoát cùng lúc
class _MayNhieuPhien(_MayGia):
    """Máy mở được nhiều ustation.exe (tiền đề --phien-ms ≥ 2): DispatchEx luôn sinh tiến trình mới."""

    def dispatch_ex(self, ten):
        return self.mo_tay('lượt đọc')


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


class TestC6TienTrinh:
    """Rà soát C6 — tiến trình ngoài JobRunner và file tạm của đọc bản đồ (T4-202, T4-202b, T4-205, T4-209, T4-204, T9-201, T9-902).
    Chép từ hunter T4b / T9b. Không giết tiến trình thật nào: mọi `taskkill` qua subprocess.run bị chặn (ghi lại lệnh); tasklist chạy thật.
    MicroStation giả (COM) lấy từ test_rs_microstation::TestC5bMicrostation.

    Khác bản hunter:
    - T4-202 / T4-202b: hunter ghi dang_chay.pid với PID của chính pytest NGAY trong test — tiến trình đó ra đời TRƯỚC lúc ghi file, điều
      không xảy ra ngoài đời (file ghi ngay sau Popen xuat_ban_do.py; PID chỉ bị cấp lại cho tiến trình ra đời SAU đó). Ở đây lùi mtime của
      file về 10 ngày trước (file của lần chạy đã xong từ lâu) — đúng tiền đề "PID cũ được cấp lại", và thêm control: PID ghi sau khi tiến
      trình ra đời (lần chạy ngầm thật) thì --dung vẫn taskkill.
    - T4-209: hunter đòi runner.stop() giết cả tiến trình không phải con (WMI). Bản sửa theo phán quyết (không móc thêm vào runner): lượt
      đọc sau tắt MicroStation mồ côi của lượt đọc trước đã chết (PID ghi trong thư mục bộ) trước khi DispatchEx — test theo cơ chế đó.
    - T4-204: hunter ép hai phiên thoát chen nhau trên file chung microstation.pid đã ghi sẵn; ở đây hai phiên mở thật (máy giả mở được nhiều
      ustation.exe — tiền đề --phien-ms ≥ 2) rồi thoát chen nhau; mong đợi giữ nguyên: không còn file PID nào."""

    may = test_rs_microstation.TestC5bMicrostation.may

    # ---------------------------------------------------------------- T4-202: PID tái dùng
    def test_t4_202_dung_xuat_ngam_taskkill_pid_python_khong_phai_xuat_ban_do(self, dia_ban_tam, tmp_path, monkeypatch, capsys):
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

    def test_t4_202b_khoi_chay_tu_choi_vi_pid_cu_trung_python_khac(self, dia_ban_tam, tmp_path, monkeypatch, capsys):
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

    def test_control_t4_202_lan_chay_ngam_that_van_dung_duoc(self, dia_ban_tam, tmp_path, monkeypatch, capsys):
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

    def test_khong_co_tasklist_coi_nhu_khong_chay_ngam(self, dia_ban_tam, tmp_path, monkeypatch, capsys):
        """Máy không có tasklist (macOS, data/ chép từ máy Windows kèm dang_chay.pid): dang_doc_ngam() → None thay vì FileNotFoundError
        (trang Bản đồ vỡ khi mở); --trang-thai báo ĐÃ KẾT THÚC."""
        XBN, he = _xuat_ngam(tmp_path, monkeypatch)
        (he / 'dang_chay.pid').write_text(f'16964\t{he / "xuat_cu.log"}\n', encoding='utf-8')
        that = subprocess.run

        def run_khong_tasklist(cmd, *a, **kw):
            if cmd[0] == 'tasklist':
                raise FileNotFoundError(2, 'No such file or directory', 'tasklist')
            return that(cmd, *a, **kw)
        monkeypatch.setattr(subprocess, 'run', run_khong_tasklist)
        assert XBN.dang_doc_ngam() is None
        assert XBN.trang_thai() == 0 and 'ĐÃ KẾT THÚC' in capsys.readouterr().out

    def test_t4_202_che_do_kho_dung_khong_taskkill_pid_cu(self, dia_ban_tam, tmp_path, monkeypatch, capsys):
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
    def test_t4_205_icacls_that_bai_vung_tam_van_tao_khong_bao(self, tmp_path, monkeypatch, capsys):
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

    def test_control_t4_205_icacls_thanh_cong_khong_canh_bao(self, tmp_path, monkeypatch, capsys):
        from kho import vung_tam
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setenv('GTDD_MAY', 'MAY_T4')
        monkeypatch.setattr(subprocess, 'run', lambda argv, *a, **kw: subprocess.CompletedProcess(argv, 0, 'Successfully processed 1 files', ''))
        vt = vung_tam.tao('4', ma_phien='p1')
        assert '⚠' not in capsys.readouterr().out and [d['hanh_dong'] for d in vt.doc_nhat_ky()] == ['tao']

    # ---------------------------------------------------------------- T4-209: MicroStation mồ côi sau khi đóng giao diện
    def test_t4_209_dung_runner_khong_toi_tien_trinh_khong_phai_con(self, may, tmp_path, monkeypatch):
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

    def test_control_t4_209_luot_doc_khac_dang_song_khong_bi_tat(self, may, tmp_path, monkeypatch):
        """CONTROL (T9-903): tiến trình ghi PID còn sống (lượt đọc ngầm khác đang chạy) → lượt sau không tắt MicroStation của nó, báo đang mở."""
        from ban_do import doc_dgn
        cua_luot_kia = may.mo_tay('lượt đọc đang chạy')
        (tmp_path / f'microstation_{cua_luot_kia.pid}.pid').write_text(f'{cua_luot_kia.pid}\t{os.getpid()}\n', encoding='utf-8')
        chan = ChanTaskkill(monkeypatch, tat=lambda pid: may.song.pop(pid, None))
        with pytest.raises(doc_dgn.MicroStationDangMo):
            with doc_dgn.PhienMicroStation(pid_dir=tmp_path):
                pass
        assert not chan.goi and cua_luot_kia.pid in may.song and (tmp_path / f'microstation_{cua_luot_kia.pid}.pid').exists()

    def test_t4_204_microstation_pid_hai_phien_thoat_cung_luc_mat_dong(self, may, tmp_path, monkeypatch):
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

    def test_t9_201_dxf_tam_het_gio_cho_nam_lai_trong_temp(self, tmp_path, monkeypatch):
        """xuat_dxf ném LoiMicroStation khi hết giờ chờ (cho_toi_da) mà không xóa DXF dở; doc() gọi xuat_dxf NGOÀI try/finally."""
        tam = tmp_path / 'temp'
        tam.mkdir()
        doc_dgn = _ms_gia(monkeypatch, tam)
        monkeypatch.setattr(doc_dgn.xuat_dxf, '__defaults__', (None, print, 0, None))      # hết giờ ngay (thay 1800 s)
        with pytest.raises(doc_dgn.LoiMicroStation):
            doc_dgn.doc(tmp_path / 'DC301.dgn', log=lambda *a: None)
        con = sorted(p.name for p in tam.glob('gtdd_*'))
        assert con == [], f'DXF tạm còn lại trong %TEMP% sau khi hết giờ chờ: {len(con)} file'

    def test_t9_201_dxf_model_phu_khong_bao_gio_duoc_xoa(self, tmp_path, monkeypatch):
        """MicroStation xuất model phụ thành <tên>_<model>.dxf cạnh file chính; doc() chỉ unlink file chính."""
        tam = tmp_path / 'temp'
        tam.mkdir()
        doc_dgn = _ms_gia(monkeypatch, tam, them_model=('Sheet', 'Floor Plan'))
        doc_dgn.doc(tmp_path / 'DC301.dgn', log=lambda *a: None)
        con = sorted(p.name for p in tam.glob('gtdd_*'))
        assert con == [], f'DXF tạm của model phụ còn lại trong %TEMP% sau một lần đọc thành công: {len(con)} file'

    def test_t9_201_control_dxf_chinh_duoc_xoa_khi_doc_xong(self, tmp_path, monkeypatch):
        tam = tmp_path / 'temp'
        tam.mkdir()
        doc_dgn = _ms_gia(monkeypatch, tam)
        assert doc_dgn.doc(tmp_path / 'DC301.dgn', log=lambda *a: None) == {'doan': [], 'texts': []}
        assert list(tam.glob('gtdd_*')) == []

    def test_t9_902_dxf_sot_cua_lan_huy_truoc_duoc_don_o_lan_doc_sau(self, tmp_path, monkeypatch):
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


# ======================================================================== từ test_rs_c6_sau_review.py (phần HT: test_rv_1_, test_control_rv_1_, test_rv_2_, test_rv_3_, test_rv_5_, test_rv_6_, test_rv_8_…)
# ---------------------------------------------------------------- RV-1: MicroStation mồ côi ở vùng tạm cũ (chế độ kho)
def _vung_tam_ban_do(vung_tam):
    """Một vùng tạm của bước Đọc bản đồ (như chay_tren_kho tạo) → (vùng tạm, thư mục JSON của bộ bo1 trong đó = pid_dir)."""
    from kho import ke_hoach
    vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay')
    d = vt.data / 't' / 'p' / 'ban_do' / 'bo1' / 'json'
    d.mkdir(parents=True)
    return vt, d


# ---------------------------------------------------------------- RV-3: soffice dừng ở lần đầu của hồ sơ mới
def _soffice_lan_dau_dung(lenh):
    """subprocess.run giả: lần đầu thoát 0xC0000409 không ra file (hồ sơ mới ở thư mục sâu), các lần sau tạo file như --convert-to."""
    def run(cmd, **kw):
        lenh.append(list(cmd))
        if len(lenh) == 1:
            return subprocess.CompletedProcess(cmd, 0xC0000409, '', '')
        out_dir, src = Path(cmd[cmd.index('--outdir') + 1]), Path(cmd[-1])
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, out_dir / (src.stem + '.xlsx'))
        return subprocess.CompletedProcess(cmd, 0, '', '')
    return run


@CAN_APPTEST
class TestC6SauReview:
    """Rà soát C6 — các phát hiện của reviewer độc lập sau bản sửa C6 (RV-1 … RV-8).

    - RV-1: chế độ kho mỗi lượt đọc bản đồ một vùng tạm mới → MicroStation mồ côi của lượt bị giết (file PID ở vùng tạm cũ) không được lượt
      sau tắt. Mong đợi: lượt sau quét cả vùng tạm sót của bước Đọc bản đồ.
    - RV-2: _tat_mo_coi tắt PID ghi trong file chỉ vì PID đó đang là ustation.exe — PID tái cấp (mất điện, người dùng tự mở MicroStation)
      bị tắt nhầm. Mong đợi: ustation ra đời sau lúc ghi file thì chỉ xóa file.
    - RV-3: mỗi tiến trình một hồ sơ LibreOffice mới → ở thư mục sâu lần soffice đầu của MỌI tiến trình tự dừng 0xC0000409. Mong đợi: chạy
      lại một lần; câu "đường dẫn quá dài" chỉ khi đường dẫn hồ sơ thật sự dài.
    - RV-4 / RV-5 / RV-6: file ngoài phạm vi C6, làm ở đợt tích hợp (trước đó xfail strict): Sổ theo dõi max_entries=2 cho _load /
      _load_kho, tên sao lưu ra_soat / Bước 2 tới micro giây, JSON hồ sơ OCR (reparse_batch / process_ho_so) ghi nguyên tử qua ghi_json.
    - RV-7: kết quả đăng nhập lỗi giữ ở biến module → câu lỗi hiện ở mọi tab, F5 không bỏ được. Mong đợi: theo phiên đọc kết quả.
    - RV-8: load_values: TemporaryDirectory ném PermissionError khi dọn (file còn bị giữ) làm hỏng lần đọc đã xong. Mong đợi: bỏ qua lỗi dọn.

    Không giết tiến trình thật nào (taskkill bị chặn — ChanTaskkill), không mở MicroStation (máy giả), không gọi Drive thật (kg)."""

    may = test_rs_microstation.TestC5bMicrostation.may

    def test_rv_1_che_do_kho_luot_doc_sau_tat_microstation_mo_coi_o_vung_tam_cu(self, may, tmp_path, monkeypatch):
        """RV-1. Chế độ kho: lượt đọc trước (job A) bị giết khi đóng giao diện, ustation.exe do DCOM sinh còn sống, file PID nằm trong vùng
        tạm A. Người dùng mở lại giao diện, bấm Đọc: job B có vùng tạm mới. Trước khi sửa _tat_mo_coi chỉ quét pid_dir của B → DispatchEx
        bám vào MicroStation mồ côi → 'MicroStation đang mở' mãi. MONG ĐỢI: lượt B tắt nó rồi tự mở phiên mới."""
        from ban_do import doc_dgn
        from kho import vung_tam
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setattr(doc_dgn, '_tao_luc', lambda pid: time.time() - 3600, raising=False)    # ustation ra đời trước lúc ghi file
        _, cu = _vung_tam_ban_do(vung_tam)
        mo_coi = may.mo_tay('lượt đọc trước (đã bị giết)')
        (cu / f'microstation_{mo_coi.pid}.pid').write_text(f'{mo_coi.pid}\t{_pid_da_chet()}\n', encoding='utf-8')
        _, moi = _vung_tam_ban_do(vung_tam)
        chan = ChanTaskkill(monkeypatch, tat=lambda pid: may.song.pop(pid, None))
        with doc_dgn.PhienMicroStation(pid_dir=moi, log=lambda *_: None) as ms:
            assert ms.moi and ms.pid != mo_coi.pid, 'lượt đọc bám vào MicroStation mồ côi của vùng tạm cũ'
        assert chan.nham(mo_coi.pid) == [['taskkill', '/PID', str(mo_coi.pid), '/F']]
        assert not list(cu.glob('microstation*.pid'))

    def test_control_rv_1_che_do_may_khong_quet_vung_tam(self, may, tmp_path, monkeypatch):
        """CONTROL: pid_dir ngoài vùng tạm (chế độ máy, data/<địa bàn>/ban_do/<bộ>/json) thì không quét vùng tạm của máy — như trước."""
        from ban_do import doc_dgn
        from kho import vung_tam
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setattr(doc_dgn, '_tao_luc', lambda pid: time.time() - 3600, raising=False)
        _, cu = _vung_tam_ban_do(vung_tam)
        mo_coi = may.mo_tay('lượt đọc trên kho trước')
        (cu / f'microstation_{mo_coi.pid}.pid').write_text(f'{mo_coi.pid}\t{_pid_da_chet()}\n', encoding='utf-8')
        chan = ChanTaskkill(monkeypatch, tat=lambda pid: may.song.pop(pid, None))
        may_dir = tmp_path / 'data' / 't' / 'p' / 'ban_do' / 'bo1' / 'json'
        may_dir.mkdir(parents=True)
        with pytest.raises(doc_dgn.MicroStationDangMo):
            with doc_dgn.PhienMicroStation(pid_dir=may_dir, log=lambda *_: None):
                pass
        assert not chan.goi and mo_coi.pid in may.song

    # ---------------------------------------------------------------- RV-2: PID tái cấp cho MicroStation của người dùng
    def test_rv_2_pid_tai_cap_cho_microstation_nguoi_dung_khong_bi_tat(self, may, tmp_path, monkeypatch):
        """RV-2. Mất điện lúc đang đọc: microstation_<pid>.pid nằm lại (tiến trình mở phiên đã chết). Khởi động lại, người dùng tự mở
        MicroStation và Windows cấp đúng PID cũ. Bấm Đọc: trước khi sửa _tat_mo_coi taskkill /F MicroStation của người dùng (mất bản vẽ chưa
        lưu). MONG ĐỢI: ustation ra đời SAU lúc ghi file → chỉ xóa file, không tắt; lượt đọc báo 'MicroStation đang mở' như T9-901."""
        from ban_do import doc_dgn
        cua_toi = may.mo_tay('người dùng (PID tái cấp)')
        f = tmp_path / f'microstation_{cua_toi.pid}.pid'
        f.write_text(f'{cua_toi.pid}\t{_pid_da_chet()}\n', encoding='utf-8')
        t = time.time() - 10 * 24 * 3600                                 # file của lần đọc 10 ngày trước
        os.utime(f, (t, t))
        monkeypatch.setattr(doc_dgn, '_tao_luc', lambda pid: time.time() - 60, raising=False)     # ustation mới mở 1 phút trước
        chan = ChanTaskkill(monkeypatch, tat=lambda pid: may.song.pop(pid, None))
        with pytest.raises(doc_dgn.MicroStationDangMo):
            with doc_dgn.PhienMicroStation(pid_dir=tmp_path, log=lambda *_: None):
                pass
        assert not chan.goi, f'đã taskkill MicroStation người dùng mở (PID tái cấp): {chan.goi}'
        assert cua_toi.pid in may.song and not cua_toi.thoat
        assert not f.exists(), 'file PID cũ còn nằm lại'

    def test_rv_3_soffice_dung_lan_dau_ho_so_moi_chay_lai_mot_lan(self, tmp_path, monkeypatch, capsys):
        """RV-3. Mỗi tiến trình (Bước 1 .xls, Bước 5, báo cáo ngày) một hồ sơ mới → ở thư mục dữ liệu sâu lần soffice đầu luôn 0xC0000409.
        Trước khi sửa: Bước 1 ✗ / Bước 5 chưa đạt lần nào cũng vậy. MONG ĐỢI: convert_with_libreoffice và recalc_check chạy lại đúng một lần."""
        from ocr import excel_report
        monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
        lenh = []
        monkeypatch.setattr(excel_io.subprocess, 'run', _soffice_lan_dau_dung(lenh))
        src = tmp_path / 'TDP A.xls'
        src.write_bytes(b'x')
        ra = excel_io.convert_with_libreoffice(src, tmp_path / 'ra')
        assert ra.exists() and len(lenh) == 2, lenh
        assert 'chạy lại một lần' in capsys.readouterr().out

        lenh.clear()
        bc = tmp_path / 'bao_cao.xlsx'
        wb = openpyxl.Workbook()
        for ten in (excel_report.SHEET_DATA, excel_report.SHEET_FULL, excel_report.SHEET_REVIEW):
            wb.create_sheet(ten)
        wb.save(bc)
        kq = excel_report.recalc_check(bc, 0, tmp_path / 'log')
        assert len(lenh) == 2 and not any('LibreOffice không tạo file' in x for x in kq['loi']), kq['loi']

    def test_rv_3_loi_that_chi_chay_lai_mot_lan_roi_bao(self, tmp_path, monkeypatch):
        """RV-3: soffice lần nào cũng thoát không ra file → chạy lại đúng một lần rồi báo lỗi như T8-211 (không lặp mãi)."""
        monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
        lenh = []
        monkeypatch.setattr(excel_io.subprocess, 'run', lambda cmd, **kw: lenh.append(cmd) or subprocess.CompletedProcess(cmd, 1, '', ''))
        src = tmp_path / 'TDP A.xls'
        src.write_bytes(b'x')
        with pytest.raises(RuntimeError, match='mã thoát 1'):
            excel_io.convert_with_libreoffice(src, tmp_path / 'ra')
        assert len(lenh) == 2

    def test_rv_3_ma_0xc0000409_chi_noi_duong_dan_dai_khi_ho_so_nam_sau(self, tmp_path, monkeypatch):
        """RV-3. 0xC0000409 là mã fast-fail chung: dữ liệu đã ở thư mục ngắn mà soffice tự dừng vì lý do khác thì câu lỗi không được bảo
        chuyển về thư mục ngắn. MONG ĐỢI: 'đường dẫn quá dài' chỉ khi đường dẫn hồ sơ dài hơn excel_io.HO_SO_DAI."""
        p = subprocess.CompletedProcess([], 0xC0000409, '', '')
        ngan = Path(tempfile.gettempdir()) / 'ho_so'
        monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: ngan)
        assert len(str(ngan.resolve())) <= getattr(excel_io, 'HO_SO_DAI', 140)
        assert 'mã thoát 0xC0000409' in excel_io.ly_do_soffice(p) and 'quá dài' not in excel_io.ly_do_soffice(p)
        dai = Path(tempfile.gettempdir()) / ('x' * 200)
        monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: dai)
        assert 'đường dẫn quá dài' in excel_io.ly_do_soffice(p)

    @pytest.mark.skipif(not LO_THAT, reason='cần LibreOffice trên Windows')
    def test_rv_3_libreoffice_that_ho_so_moi_o_thu_muc_sau_van_chuyen_duoc(self, tmp_path, monkeypatch, capsys):
        """RV-3 với LibreOffice thật: hồ sơ MỚI có đường dẫn 170 ký tự (đo 29/10/2026: lần đầu tự dừng 0xC0000409, lần sau chạy). Trước khi
        sửa: RuntimeError. MONG ĐỢI: ra file nhờ chạy lại một lần — LibreOffice bản khác dừng cả lần chạy lại thì ít nhất đã chạy lại."""
        goc = Path(tempfile.mkdtemp(prefix='gtdd_lo_rv3_'))
        try:
            ho_so = goc / ('x' * (170 - len(str(goc)) - 1))
            ho_so.mkdir()
            assert len(str(ho_so)) == 170
            monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: ho_so)
            try:
                ra = excel_io.convert_with_libreoffice(_xlsx_nho(tmp_path / 'in.xlsx'), tmp_path / 'ra')
            except RuntimeError as e:
                ra = e
            if isinstance(ra, RuntimeError):
                assert 'chạy lại một lần' in capsys.readouterr().out, f'không chạy lại: {ra}'
            else:
                assert openpyxl.load_workbook(ra, data_only=True).active['A3'].value == 6
        finally:
            shutil.rmtree(goc, ignore_errors=True)

    def test_rv_5_ten_sao_luu_ra_soat_toi_micro_giay(self, dia_ban_tam, tmp_path, monkeypatch):
        """RV-5 (cùng T1-309): review.update_review sao lưu ra_soat.xlsx thành <phiên>_ra_soat_<%Y%m%d_%H%M%S>.xlsx — hai lần Lưu (hai tab,
        hay Lưu rồi Thêm dòng) trong cùng giây thì bản sao lưu thứ hai đè bản trước lần lưu thứ nhất. MONG ĐỢI: tên tới micro giây."""
        from ocr import review
        p = tmp_path / 'p1' / 'ra_soat.xlsx'
        p.parent.mkdir()
        review.write_review(p, [_dong('HS1')], [], {'HS1': (1, 0)})
        ten, that = [], shutil.copy2
        monkeypatch.setattr(shutil, 'copy2', lambda a, b, **kw: ten.append(Path(b).name) or that(a, b, **kw))
        review.update_review(p, {'HS1#1': {'_ghi_chu': 'lần 1'}}, backup_dir=tmp_path / 'bk')
        assert len(ten) == 1 and re.search(r'_\d{8}_\d{6}_\d{6}\.xlsx$', ten[0]), ten

    def test_rv_6_tao_lai_ra_soat_ngat_giua_luc_ghi_json_ho_so_mat_ket_qua_ocr(self, dia_ban_tam, monkeypatch):
        """RV-6 (cùng T8-202): 'Chỉ tạo lại bảng rà soát' (reparse_batch) ghi đè thẳng ho_so/<Mã>/<Mã>.json — Dừng / đĩa đầy giữa lúc
        json.dump thì file cụt, văn bản OCR (đã trả tiền LLM) mất, lần sau json.load vỡ. MONG ĐỢI: bản cũ còn nguyên."""
        import importlib
        b4 = importlib.import_module('4_ocr_processor')
        td = dia_ban_tam.thu_muc_dot('p1')
        d = td['DOT'] / 'ho_so' / 'HS12'
        d.mkdir(parents=True)
        goc = {'ma_ho_so': 'HS12', 'documents': [], 'rows': [], 'issues': []}
        (d / 'HS12.json').write_text(json.dumps(goc, ensure_ascii=False), encoding='utf-8')
        monkeypatch.setattr(b4, 'json', _JsonNgat('ma_ho_so'))
        with pytest.raises(OSError, match='ngắt giữa lúc ghi'):
            b4.reparse_batch(td['DOT'])
        try:
            con = json.loads((d / 'HS12.json').read_text(encoding='utf-8'))
        except ValueError as e:
            raise AssertionError(f'HS12.json cụt sau khi ngắt (ghi thẳng file đích): {e}') from None
        assert con == goc

    # ---------------------------------------------------------------- RV-8: dọn thư mục tạm làm hỏng lần đọc đã xong
    @pytest.mark.skipif(sys.platform != 'win32', reason='file đang mở chỉ chặn xóa trên Windows')
    def test_rv_8_load_values_file_tam_con_bi_giu_van_tra_workbook(self, tmp_path, monkeypatch, dia_ban_tam):
        """RV-8. Bước 1 đọc Excel TDP .xls: LibreOffice chuyển xong, openpyxl đã nạp; lúc dọn thư mục tạm phần mềm diệt virus / lập chỉ mục
        còn mở file .xlsx vừa chuyển → TemporaryDirectory.__exit__ ném PermissionError [WinError 32], Bước 1 dừng traceback dù đã đọc đủ.
        MONG ĐỢI: load_values trả workbook (bỏ qua lỗi dọn)."""
        temp = tmp_path / 'TEMP'
        temp.mkdir()
        monkeypatch.setattr(tempfile, 'tempdir', str(temp))              # %TEMP% giả
        monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
        giu = []

        def run(cmd, **kw):
            out_dir, src = Path(cmd[cmd.index('--outdir') + 1]), Path(cmd[-1])
            wb = openpyxl.Workbook()
            wb.active['A1'] = 'Tên chủ bịa'
            wb.save(out_dir / (src.stem + '.xlsx'))
            giu.append(open(out_dir / (src.stem + '.xlsx'), 'rb'))         # "phần mềm diệt virus" mở file vừa ghi
            return subprocess.CompletedProcess(cmd, 0, '', '')
        monkeypatch.setattr(excel_io.subprocess, 'run', run)
        src = tmp_path / 'TDP Bịa 2026.xls'
        src.write_bytes(b'x')
        try:
            wb = excel_io.load_values(src)
            assert wb.active['A1'].value == 'Tên chủ bịa'
        finally:
            for f in giu:
                f.close()
