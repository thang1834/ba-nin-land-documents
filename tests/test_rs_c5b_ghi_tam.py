"""Rà soát C5b — ghi file qua tên tạm và kiểm phiên bản (T4-106, T4-107, T3-107, T3-307, T4-102; chép từ hunter T4a / T3a / T3c).

Kỹ thuật (hunter): (i) trong tiến trình — hai luồng gọi thẳng hàm thuần, lịch ép tại os.replace bằng threading.Event; (ii) hai tiến
trình THẬT — driver import module rồi bọc os.replace bằng cổng chờ file-cờ (rendezvous có hạn giờ), GTDD_DATA_ROOT tạm, KHO_BACKEND
=local; (iii) hook Path.open: tiến trình / tab khác đọc đúng lúc đang ghi. Drive giả cho phần kho, không mạng."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import openpyxl
import pytest

import config
from conftest import SCRIPTS, load_script
from kho import khoa
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia

ROOT = Path(__file__).resolve().parent.parent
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


def test_T4_106_xuat_ban_do_ghi_json_hai_ben_cung_to_FileNotFoundError(tmp_path, monkeypatch):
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


def test_T4_107_bao_cao_ngay_lich_va_nut_cap_nhat_hom_nay_hai_tien_trinh(tmp_path):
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


# ---------------------------------------------------------------- T3-107: ghi báo cáo ngày trên kho không kiểm phiên bản đã đọc
KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'
ARGV_BD = ['--buoc', 'ban_do', '--dia-ban', DB, '--', 'xuat_ban_do.py', '--bo', 'sqh', '--dgn', 'kho:dau_vao/ban_do/sqh/DC81.dgn']


def kho_cua(mc, email, may='MAY01', viec=None):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=viec), cho_chi_muc=0)


@pytest.fixture
def mc(tmp_path, monkeypatch):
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


def test_control_doi_dgn_tren_kho_giua_luc_may_khac_keo_thi_tai_ban_hien_tai(mc, capsys):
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


def test_t3_107_bao_cao_ngay_ghi_de_mau_vua_tai_len_giua_luc_tinh(mc, monkeypatch):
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


def test_control_t3_107_khong_ai_thay_file_thi_ghi_binh_thuong(mc, monkeypatch):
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


def test_T3_307_ghi_cau_hinh_khong_nguyen_tu_tien_trinh_khac_doc_ra_local_va_mat_dia_ban(tmp_path, monkeypatch):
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


def test_T4_102_doc_cau_hinh_dung_luc_dang_ghi_thay_file_rong(tmp_path, monkeypatch):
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
