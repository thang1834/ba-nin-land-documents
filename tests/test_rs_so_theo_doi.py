"""Rà soát — sổ THEO_DOI_GCN.xlsx (phần lõi còn lại sau khi bỏ giao diện Streamlit, 11/11/2026): ghi nguyên tử, không đè nhau, báo lỗi có câu.

Gộp ngày 02/11/2026 từ 5 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c1a_so_theo_doi.py
- test_rs_c1b_so_theo_doi.py
- test_rs_c2a_so_theo_doi.py
- test_rs_c1_rv.py (phần C)
- test_rs_c6_sau_review.py (phần SO)"""

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import config
import openpyxl
import pandas as pd
import pytest

from conftest import load_script, ROOT
from test_so_theo_doi_kho import nguon

sys.path.insert(0, str(ROOT / 'ui'))

from core import tracker_io  # noqa: E402


# ======================================================================== từ test_rs_c1a_so_theo_doi.py
T = tracker_io.T


# ---------------------------------------------------------------- tiện ích
def _so_may(cfg, *ma):
    """Sổ theo dõi xlsx trên máy (chế độ local) tại THEO_DOI_PATH của địa bàn tạm, các thửa `ma` (TDP 'X')."""
    df, cf, _, _ = T.merge(nguon(*[(m, 'X') for m in ma]), None)
    cfg.THEO_DOI_DIR.mkdir(parents=True, exist_ok=True)
    T.write_tracker(df, cf, cfg.THEO_DOI_PATH)
    return cfg.THEO_DOI_PATH


# ======================================================================== từ test_rs_c1b_so_theo_doi.py
SCRIPTS = ROOT / 'scripts'
COT_NGUON = ['Mã tờ-thửa', 'TDP', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Mã loại đất', 'Tên loại đất', 'Diện tích', 'Tên chủ',
             'Thông tin chủ', 'Địa chỉ thửa đất chi tiết']


def _nguon_xlsx(path, dong):
    """PHAN_LOAI_DAT.xlsx giả như Bước 1 (tiêu đề dòng 1, header dòng 2) chỉ có sheet 'Đất ở - Có chủ'. dong: list theo COT_NGUON."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đất ở - Có chủ'
    ws.append(['ĐẤT Ở - CÓ CHỦ'])
    ws.append(COT_NGUON)
    for d in dong:
        ws.append(d)
    wb.save(path)
    return path


def _dong_nguon(ma, dt=100.0, chu='Nguyễn Văn A'):
    to, so = ma.split('_')
    return [ma, 'X', int(to), int(so), 'ODT', 'Đất ở tại đô thị', dt, chu, chu, 'TDP X']


def _ghi_chu(path):
    rows, _ = tracker_io.load(path)
    return {r['Mã tờ-thửa']: r['Ghi chú'] for r in rows}


class _CongDoiTen:
    """Ép lịch tại os.replace(.tmp → <ten_dich>): luồng tới chỗ đổi tên báo Event rồi chờ cổng riêng của mình. A chạy tới chỗ đổi tên
    (đã lưu .tmp) → B bắt đầu và chạy tới chỗ đổi tên (đè .tmp của A) → A đổi tên xong → B đổi tên.
    Khác bản của hunter (test_rs_t4a_tmp_chung.py): B không bắt buộc phải tới chỗ đổi tên trong lúc A đang chờ — sau khi sửa, hàm ghi
    giữ khóa nên B đứng chờ khóa (không nạp file cũ); khi đó cổng của A mở sau 2 s và B chạy trọn sau A."""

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
        self.toi['B'].wait(timeout=2)           # trước khi sửa: B tới chỗ đổi tên (đã đè .tmp); sau khi sửa: B chờ khóa
        self.cong['A'].set()
        ta.join(timeout=20)
        self.cong['B'].set()
        tb.join(timeout=20)
        assert not ta.is_alive() and not tb.is_alive(), 'luồng treo'
        return {k: f'{type(v).__name__}: {v}' for k, v in loi.items()}


def _so_theo_doi(path, dong):
    df, conflicts, _, _ = T.merge(pd.DataFrame(dong), None)
    path.parent.mkdir(parents=True, exist_ok=True)
    T.write_tracker(df, conflicts, path)
    return path


def _dong(ma, sheet, chu, loai):
    to, so = ma.split('_')
    return {'Mã tờ-thửa': ma, 'TDP': 'Bịa', 'Loại đất': loai, 'Số tờ bản đồ': int(to), 'Số thứ tự thửa đất': int(so),
            'Mã loại đất': 'ODT' if loai == 'Đất ở' else 'LUC', 'Tên loại đất': 'Đất ở tại đô thị' if loai == 'Đất ở' else 'Đất chuyên trồng lúa',
            'Diện tích': 100.0, 'Tên chủ': chu, 'Thông tin chủ': chu, 'Địa chỉ thửa đất chi tiết': 'TDP Bịa', 'Sheet nguồn': sheet}


DONG = [_dong('1_1', 'Đất ở - Có chủ', 'Nguyễn Văn Bịa', 'Đất ở'), _dong('1_2', 'NN - Chưa có chủ', '', 'Đất nông nghiệp')]


DONG_MOI = DONG + [_dong('1_3', 'Đất ở - Chưa có chủ', '', 'Đất ở')]


# ---------------------------------------------------------------- hai tiến trình thật (T4-108) và Bước 2 bị Dừng (T1-303)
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


# Khác bản của hunter: cổng nhận *a, **k (write_tracker có thêm tham số dau=…)
DRIVER_BUOC2 = DRIVER_DAU + '''
T = importlib.import_module('2_gcn_tracker')
_goc = T.write_tracker


def cong(*a, **k):
    cho_cong()                                  # đã read_existing + sao lưu xong, sắp ghi đè cả sổ
    return _goc(*a, **k)


T.write_tracker = cong
sys.argv = ['2_gcn_tracker.py', *sys.argv[5:]]
T.main()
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


def _nguon_buoc1(path, dong):
    """PHAN_LOAI_DAT.xlsx tối thiểu cho Bước 2 (read_source: header dòng 2, bốn sheet SOURCE_SHEETS)."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    cot = [c for c in T.SOURCE_COLUMNS if c not in ('Loại đất', 'Sheet nguồn')]
    for sheet in T.SOURCE_SHEETS:
        ws = wb.create_sheet(sheet)
        ws.append([sheet.upper()])
        ws.append(cot)
        for d in dong:
            if d['Sheet nguồn'] == sheet:
                ws.append([d.get(c) for c in cot])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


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


# Hook: bên trong wb.save(...) của openpyxl — save_workbook đã mở ZipFile(<đích>, 'w') (file bị cắt về 0 byte) nhưng chưa ghi phần nào.
HOOK_OPENPYXL_SAVE = '''\
import openpyxl.writer.excel as OE
def _hook(self):
    tin.write_text('x')
    time.sleep(600)
OE.ExcelWriter.write_data = _hook
'''


def _giet_giua_luc_ghi(tmp_path, module, hook, argv):
    """Chạy <module>.main() trong tiến trình con với hook; chờ file `tin` (hook đã tới chỗ ghi) rồi kill (TerminateProcess, như
    taskkill /F của runner.stop). → nội dung log của tiến trình con."""
    kich_ban = tmp_path / f'con_{module}.py'
    kich_ban.write_text(CON.format(scripts=str(SCRIPTS), hook=hook, module=module), encoding='utf-8')
    tin, log = tmp_path / f'dang_ghi_{module}.tin', tmp_path / f'con_{module}.log'
    env = {**os.environ, 'PYTHONUTF8': '1', 'KHO_BACKEND': 'local', 'GTDD_DATA_ROOT': str(tmp_path / 'data_root'),
           'GTDD_KHO_TAM': str(tmp_path / 'kho_tam'), 'GTDD_MAY': 'MAY_T1'}
    with open(log, 'w', encoding='utf-8') as f:
        proc = subprocess.Popen([sys.executable, '-X', 'utf8', str(kich_ban), str(tin), *argv], env=env,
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


class TestC1bSoTheoDoi:
    """Rà soát C1b — sổ theo dõi THEO_DOI_GCN.xlsx (chế độ máy): ghi nguyên tử và không đè nhau giữa trang Sổ theo dõi
    (tracker_io.apply_changes) và Bước 2 (2_gcn_tracker). T1-108 / T4-103: hai tab lưu cùng lúc (tên tạm cố định, đọc-sửa-ghi không khóa);
    T1-106 / T4-108: Bước 2 chạy ngoài app ghi đè ô trang vừa lưu; T1-303: Bước 2 bị Dừng giữa lúc ghi để sổ 0 byte.
    Chép từ bộ test tái lập của đợt rà soát (test_rs_t1a_so_theo_doi.py, test_rs_t4a_tmp_chung.py, test_rs_t1_ghi_file_dich.py), giữ ID
    trong tên hàm; chỗ khác bản của hunter ghi ở docstring. Chỉ dữ liệu giả."""

    # ---------------------------------------------------------------- T1-108: hai tab lưu cùng lúc, .tmp chung
    def test_t1_108_hai_tab_luu_cung_luc_tmp_chung(self, dia_ban_tam, tmp_path, monkeypatch):
        """T1-108: tracker_io.apply_changes dùng tên tạm cố định THEO_DOI_GCN.tmp.xlsx rồi os.replace, không khóa. Hai phiên (hai tab cùng
        app) lưu gần nhau: A save(tmp), B save(tmp) đè, A replace → file chỉ còn sửa của B, B replace → FileNotFoundError (traceback).
        ĐÚNG mong đợi: cả hai ô đều được ghi, không lỗi.
        Khác bản của hunter: A chờ B lưu .tmp có hạn 2 s và không assert — sau khi sửa, apply_changes giữ khóa nên B đứng chờ khóa."""
        p = _so_may(dia_ban_tam, '1_1', '1_2')
        a_saved, b_saved, a_replaced = threading.Event(), threading.Event(), threading.Event()
        goc_copy2, goc_replace = shutil.copy2, os.replace

        def copy2_hook(*a, **k):                    # bước sao lưu ngay trước wb.save(tmp): B chờ A save tmp xong rồi mới save đè
            r = goc_copy2(*a, **k)
            if threading.current_thread().name == 'B':
                assert a_saved.wait(10)
            return r

        def replace_hook(src, dst):                 # ngay sau wb.save(tmp)
            ten = threading.current_thread().name
            if ten == 'A':
                a_saved.set()
                b_saved.wait(2)                     # trước khi sửa: B đã save đè .tmp; sau khi sửa: B chờ khóa
                try:
                    return goc_replace(src, dst)
                finally:
                    a_replaced.set()
            if ten == 'B':
                b_saved.set()
                assert a_replaced.wait(10)
            return goc_replace(src, dst)
        monkeypatch.setattr(shutil, 'copy2', copy2_hook)
        monkeypatch.setattr(os, 'replace', replace_hook)
        loi = {}

        def luu(ten, ch):
            try:
                tracker_io.apply_changes(p, ch, backup_dir=tmp_path / 'bk')
            except Exception as e:                  # noqa: BLE001 — ghi lại để báo
                loi[ten] = repr(e)
        ta = threading.Thread(target=luu, name='A', args=('A', {'1_1': {'Ghi chú': 'tab A'}}))
        tb = threading.Thread(target=luu, name='B', args=('B', {'1_2': {'Ghi chú': 'tab B'}}))
        ta.start(), tb.start(), ta.join(15), tb.join(15)
        rows, _ = tracker_io.load(p)
        assert not loi, loi
        assert (rows[0]['Ghi chú'], rows[1]['Ghi chú']) == ('tab A', 'tab B')
        assert sorted(x.name for x in p.parent.iterdir() if x.is_file()) == [p.name]          # không để file tạm

    def test_T4_103_so_theo_doi_hai_tab_luu_cung_luc_mat_sua_va_FileNotFoundError(self, tmp_path, monkeypatch):
        """T4-103: apply_changes nạp cả sổ → sửa → wb.save(<sổ>.tmp.xlsx) → os.replace; tên .tmp cố định, không khóa. Hai tab cùng bấm
        'Lưu vào sổ theo dõi': B save đè .tmp của A; A đổi tên → sổ = bản của B; B đổi tên → FileNotFoundError. Sửa của A không nằm ở bản
        sao lưu nào. MONG ĐỢI: cả hai sửa đều có trong sổ, không traceback."""
        p = _so_theo_doi(tmp_path / 'theo_doi' / config.THEO_DOI_FILE, DONG)
        bk = tmp_path / 'sao_luu'
        cong = _CongDoiTen(monkeypatch, p.name)
        loi = cong.chay(lambda: tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'tab A'}}, backup_dir=bk),
                        lambda: tracker_io.apply_changes(p, {'1_2': {'Ghi chú': 'tab B'}}, backup_dir=bk))
        ghi = _ghi_chu(p)
        trong_sao_luu = any('tab A' in _ghi_chu(b).values() for b in bk.glob('*.xlsx'))
        assert not loi and ghi == {'1_1': 'tab A', '1_2': 'tab B'}, \
            f'sổ sau hai lượt lưu: {ghi}; tab bị traceback: {loi}; sửa của tab A có trong sao lưu: {trong_sao_luu}'

    def test_t1_108_so_bi_ghi_ngoai_trong_luc_luu_thi_khong_de(self, tmp_path, monkeypatch):
        """T1-108 / T4-103 (bổ sung): tiến trình khác (Bước 2 dòng lệnh, Excel) ghi sổ trong lúc apply_changes đang nạp-sửa-ghi → ném
        SoDaDoi, không đè bản vừa ghi, không để file tạm; trang bấm Lưu lại là áp sửa lên bản mới."""
        p = _so_theo_doi(tmp_path / 'theo_doi' / config.THEO_DOI_FILE, DONG)
        goc_load = openpyxl.load_workbook

        def load_roi_ghi_ngoai(path, *a, **k):
            wb = goc_load(path, *a, **k)
            if Path(str(path)) == p and not a and not k:            # lần nạp của apply_changes: "nơi khác" ghi sổ ngay sau đó
                ngoai = goc_load(p)
                ngoai[T.TRACKER_SHEET].cell(3, T.ALL_COLUMNS.index('Ghi chú') + 1, 'ghi ngoài')
                ngoai.save(p.with_name('ngoai.xlsx'))
                os.replace(p.with_name('ngoai.xlsx'), p)
            return wb
        monkeypatch.setattr(openpyxl, 'load_workbook', load_roi_ghi_ngoai)
        with pytest.raises(tracker_io.SoDaDoi):
            tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'trang'}}, backup_dir=tmp_path / 'bk')
        monkeypatch.setattr(openpyxl, 'load_workbook', goc_load)
        assert _ghi_chu(p) == {'1_1': '', '1_2': 'ghi ngoài'}                                  # không đè bản ghi ngoài
        assert sorted(x.name for x in p.parent.iterdir() if x.is_file()) == [p.name]
        tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'trang'}}, backup_dir=tmp_path / 'bk')   # bấm Lưu lại
        assert _ghi_chu(p) == {'1_1': 'trang', '1_2': 'ghi ngoài'}


    # ---------------------------------------------------------------- T1-106 / T4-108: Bước 2 ghi đè ô trang vừa lưu
    def test_t1_106_buoc2_ghi_de_ban_vua_luu_tren_trang(self, dia_ban_tam, tmp_path, monkeypatch, capsys):
        """T1-106: Bước 2 (CLI / tiến trình khác — rào runner của trang chỉ thấy việc trong cùng app) đọc sổ (read_existing) rồi merge +
        write_tracker ghi đè CẢ file. Trang Sổ theo dõi lưu (tracker_io.apply_changes) trong khoảng đó → phần vừa lưu bị đè, không bản
        sao nào có nó. ĐÚNG mong đợi: ô vừa lưu còn trong sổ sau Bước 2.
        Khác bản của hunter: trang lưu MỘT lần (lần ghép đầu); sau khi sửa Bước 2 thấy sổ đổi, đọc lại và ghép lại — móc của hunter lưu
        lại mỗi lần ghép nên sổ đổi mãi."""
        cfg = dia_ban_tam
        trk = _so_may(cfg, '1_1', '1_2')
        src = _nguon_xlsx(tmp_path / 'PHAN_LOAI_DAT.xlsx', [_dong_nguon('1_1'), _dong_nguon('1_2'), _dong_nguon('1_3')])
        goc, lan = T.merge, []

        def merge_hook(src_df, existing, *a):           # đúng khe giữa read_existing và write_tracker: trang Sổ theo dõi bấm Lưu
            if not lan:
                tracker_io.apply_changes(trk, {'1_1': {'Ghi chú': 'nhập tay trên trang'}}, backup_dir=tmp_path / 'bk')
            lan.append(1)
            return goc(src_df, existing, *a)
        monkeypatch.setattr(T, 'merge', merge_hook)
        monkeypatch.setattr(sys, 'argv', ['2_gcn_tracker.py', '--input', str(src), '--tracker', str(trk)])
        T.main()
        rows, _ = tracker_io.load(trk)
        assert [r['Mã tờ-thửa'] for r in rows] == ['1_1', '1_2', '1_3']
        assert rows[0]['Ghi chú'] == 'nhập tay trên trang', 'Bước 2 ghi đè ô trang vừa lưu'
        assert 'vừa được ghi ở nơi khác' in capsys.readouterr().out
        assert sorted(x.name for x in trk.parent.iterdir() if x.is_file()) == [trk.name]

    def test_t1_106_buoc2_so_doi_mai_thi_dung_khong_ghi(self, dia_ban_tam, tmp_path, monkeypatch):
        """T1-106 (bổ sung): sổ bị ghi ở nơi khác trong mọi lần ghép → Bước 2 dừng (✗), không ghi; ô nơi khác ghi vẫn còn."""
        cfg = dia_ban_tam
        trk = _so_may(cfg, '1_1', '1_2')
        src = _nguon_xlsx(tmp_path / 'PHAN_LOAI_DAT.xlsx', [_dong_nguon('1_1'), _dong_nguon('1_2'), _dong_nguon('1_3')])
        goc, lan = T.merge, []

        def merge_hook(src_df, existing, *a):
            lan.append(1)
            tracker_io.apply_changes(trk, {'1_1': {'Ghi chú': f'lần {len(lan)}'}}, backup_dir=tmp_path / 'bk')
            return goc(src_df, existing, *a)
        monkeypatch.setattr(T, 'merge', merge_hook)
        monkeypatch.setattr(sys, 'argv', ['2_gcn_tracker.py', '--input', str(src), '--tracker', str(trk)])
        with pytest.raises(SystemExit, match='ghi ở nơi khác'):
            T.main()
        assert _ghi_chu(trk) == {'1_1': f'lần {len(lan)}', '1_2': ''}

    def test_kiem_soat_buoc2_chay_lai_giu_cot_vang(self, dia_ban_tam, tmp_path, monkeypatch):
        """CONTROL cho T1-106: Bước 2 chạy lại (main, chế độ máy) với nguồn đổi (diện tích 1_1 đổi, thêm 1_3, 1_2 không còn) giữ nguyên
        cột vàng đã nhập tay, ghi khác biệt vào 'Xung đột nguồn', có sao lưu."""
        cfg = dia_ban_tam
        trk = _so_may(cfg, '1_1', '1_2')
        tracker_io.apply_changes(trk, {'1_1': {'Ghi chú': 'nhập tay', 'Hồ sơ GCN/GT': '012345678901', 'Xác minh chủ': 'Đã xác minh',
                                               'Chủ sử dụng xác minh': 'Nguyễn Văn A'},
                                       '1_2': {'Tình trạng cấp GCN': 'Đã cấp'}}, backup_dir=tmp_path / 'bk')
        src = _nguon_xlsx(tmp_path / 'PHAN_LOAI_DAT.xlsx', [_dong_nguon('1_1', dt=120.0), _dong_nguon('1_3')])
        monkeypatch.setattr(sys, 'argv', ['2_gcn_tracker.py', '--input', str(src), '--tracker', str(trk)])
        T.main()
        rows, _ = tracker_io.load(trk)
        r = {x['Mã tờ-thửa']: x for x in rows}
        assert set(r) == {'1_1', '1_2', '1_3'}
        assert (r['1_1']['Ghi chú'], r['1_1']['Hồ sơ GCN/GT'], r['1_1']['Xác minh chủ'], r['1_1']['Diện tích']) == ('nhập tay', '012345678901', 'Đã xác minh', '100')
        assert r['1_2']['Tình trạng cấp GCN'] == 'Đã cấp' and r['1_3']['Xác minh chủ'] == 'Chưa xác minh'
        xd = pd.read_excel(trk, sheet_name=T.CONFLICT_SHEET, dtype=str)
        assert sorted(zip(xd['Mã tờ-thửa'], xd['Cột'])) == [('1_1', 'Diện tích'), ('1_2', '(dòng)')]
        assert list(cfg.THEO_DOI_BACKUP.glob('THEO_DOI_GCN_*.xlsx'))

    @pytest.mark.ma_nguon
    def test_T4_108_luu_so_tren_trang_dung_luc_buoc2_cli_ghi_de_TOCTOU_hai_tien_trinh(self, tmp_path):
        """T4-108: Bước 2 đọc sổ (read_existing), sao lưu, merge rồi ghi ĐÈ cả sổ; giữa đọc và ghi, trang Sổ theo dõi lưu (rào runner
        không thấy Bước 2 chạy từ terminal) → sửa tay vừa lưu bị bản merge từ dữ liệu cũ ghi đè, không nằm ở bản sao lưu nào.
        Hai tiến trình THẬT: Bước 2 CLI (cổng ngay trước write_tracker) và trang (tiến trình test) gọi tracker_io.apply_changes.
        MONG ĐỢI: sửa tay trên trang còn trong sổ sau khi Bước 2 xong."""
        root = tmp_path / 'root'
        config.tao_dia_ban('t', 'p', root=root)
        d = config.duong_dan(root, 't/p', root_mau=config.PROJECT_ROOT)
        so = _so_theo_doi(d['THEO_DOI_PATH'], DONG)
        nguon_b1 = _nguon_buoc1(config.thu_muc_dot('p1', d['DOT_DIR'])['PHAN_LOAI'] / config.PHAN_LOAI_FILE, DONG_MOI)
        driver = tmp_path / 'driver_b2.py'
        driver.write_text(DRIVER_BUOC2, encoding='utf-8')
        co, go = tmp_path / 'co', tmp_path / 'go'
        p = _tien_trinh(driver, root, 'MAY_T1', co, go, '--input', str(nguon_b1), '--dia-ban', 't/p')     # Bước 2 từ terminal
        _cho_co([p], co)                                                                                 # Bước 2 đã đọc sổ, chưa ghi
        assert tracker_io.apply_changes(so, {'1_1': {'Ghi chú': 'ghi tay trên trang'}}, backup_dir=d['THEO_DOI_BACKUP']) == 1
        assert _ghi_chu(so)['1_1'] == 'ghi tay trên trang'                                                # trang báo 'Đã lưu 1 thửa'
        go.touch()
        out, err = p.communicate(timeout=120)
        assert p.returncode == 0, f'Bước 2 mã {p.returncode}:\n{out[-800:]}\n{err[-1200:]}'
        ghi = _ghi_chu(so)
        sao_luu = {b.name: _ghi_chu(b).get('1_1') for b in d['THEO_DOI_BACKUP'].glob('*.xlsx')}
        assert '1_3' in ghi, 'Bước 2 chưa ghi thửa mới — kịch bản không đúng'
        assert ghi['1_1'] == 'ghi tay trên trang', f'sổ sau Bước 2: Ghi chú 1_1 = {ghi["1_1"]!r}; sao lưu: {sao_luu}'

    def test_buoc2_bi_dung_giua_luc_ghi_so_con_0_byte_khong_tu_khoi_phuc(self, tmp_path):
        """T1-303: write_tracker → wb.save(path) ghi THẲNG sổ; openpyxl mở ZipFile(path, 'w') nên sổ bị cắt về 0 byte trước khi ghi. Bấm
        Dừng (taskkill /F) hay mất điện lúc này → sổ với mọi cột vàng đã nhập hỏng.
        ĐÚNG mong đợi: sau khi bị ngắt, THEO_DOI_GCN.xlsx vẫn mở được và còn ô vàng (ghi file tạm + os.replace)."""
        TT = load_script('2_gcn_tracker.py')
        src = tmp_path / 'PHAN_LOAI_DAT.xlsx'
        cot = COT_NGUON
        with pd.ExcelWriter(src) as w:
            pd.DataFrame([[''] * len(cot), cot, ['1_1', 'TDP X', 1, 1, 'ODT', 'Đất ở tại đô thị', 100.0, 'Chủ Giả', 'Chủ Giả', 'TDP X']]
                         ).to_excel(w, sheet_name='Đất ở - Có chủ', index=False, header=False)
        so = tmp_path / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
        so.parent.mkdir()
        df, c, _, _ = TT.merge(TT.read_source(src), None)
        TT.write_tracker(df, c, so)
        wb = openpyxl.load_workbook(so)                                   # người dùng đã nhập cột vàng
        ws = wb[TT.TRACKER_SHEET]
        hm = {o.value: i for i, o in enumerate(ws[1], 1)}
        ws.cell(2, hm['Xác minh chủ'], 'Đã xác minh')
        ws.cell(2, hm['Chủ sử dụng xác minh'], 'Chủ Giả Nhập Tay')
        wb.save(so)

        _giet_giua_luc_ghi(tmp_path, '2_gcn_tracker', HOOK_OPENPYXL_SAVE, ['--input', str(src), '--tracker', str(so)])

        sao_luu = sorted(so.parent.rglob('THEO_DOI_GCN_*.xlsx'))
        assert sao_luu, 'Bước 2 không sao lưu trước khi ghi'
        assert so.stat().st_size > 0, (f'sổ bị cắt về 0 byte (sao lưu {sao_luu[-1].name} có nhưng không tự khôi phục, '
                                       'không báo cho người dùng)')
        ws2 = openpyxl.load_workbook(so)[TT.TRACKER_SHEET]
        assert ws2.cell(2, hm['Chủ sử dụng xác minh']).value == 'Chủ Giả Nhập Tay'


# ======================================================================== từ test_rs_c2a_so_theo_doi.py
class TestC2aSoTheoDoi:
    """Rà soát C2a — Lưu dòng Mã tờ-thửa không còn trong sổ ra KeyError không câu (T2-312): tracker_io.apply_changes báo câu tiếng Việt
    kèm cách xử lý. Các test trang Sổ theo dõi (AppTest) bỏ cùng giao diện Streamlit — tests/api/test_api_so_theo_doi.py kiểm ở tầng API."""

    def test_t2_312_apply_changes_khoa_khong_co_bao_lam_moi(self, dia_ban_tam):
        """T2-312 (tầng hàm): khóa không còn trong sổ → KeyError có câu tiếng Việt nói cách xử lý (↻ Đọc lại); máy chủ giao diện bắt và
        báo như T1-105."""
        p = _so_may(dia_ban_tam, '1_1')
        with pytest.raises(KeyError) as e:
            tracker_io.apply_changes(p, {'9_9': {'Ghi chú': 'x'}}, backup_dir=dia_ban_tam.THEO_DOI_BACKUP)
        assert 'Không có thửa "9_9"' in e.value.args[0] and '"↻ Đọc lại"' in e.value.args[0]
