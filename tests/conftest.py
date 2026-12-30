"""Fixture dùng chung: chỉ dữ liệu giả lập, không dùng hồ sơ thật."""

import faulthandler
import io
import importlib
import math
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / 'ui'))           # `from core import …` (ui/core) ở mức module của test — trước 24/11/2026 do tests/co_dinh_api.py thêm

# Bộ test chạy cả trên bản đóng gói (dong_goi, thư mục thu_test/ có VERSION.txt): ở đó không có phần quản trị
# nên bỏ các file test chỉ thử phần đó và mọi test gắn nhãn `ngoai_goi`; cũng không có mã nguồn (.py chỉ còn vỏ) nên bỏ test gắn
# nhãn `ma_nguon` (đọc chữ trong file .py, inspect.getsource, nạp lại code)
BAN_PHAT_HANH = (ROOT / 'PHIEN_BAN.txt').is_file()
# máy chủ trung tâm (trung_tam/, 14/11/2026) không vào gói; bộ so Python ↔ Rust (so_buoc/) cần trung_tam.so_xlsx và script .py
collect_ignore = ['may_chu_trung_tam', 'so_buoc'] if BAN_PHAT_HANH else []

# Lượt nhanh (PC-5, 29/11/2026): `pytest tests -m nhanh` — test thuần (không nhị phân Rust, mỗi file dưới ~3,5 giây lúc đo 29/11/2026),
# test tài liệu và vài file API trọng yếu của máy chủ trung tâm (cần CSDL thử); dưới 3 phút trên máy chính. File chậm, so hai bản Python ↔
# Rust, so_buoc/ để lượt đủ (theo đợt). Đường dẫn tính từ tests/; thêm file thì đo trước (docs/bao-tri.md mục 3).
LUOT_NHANH = frozenset({
    'test_ban_do_com.py', 'test_ban_do_mau_nut.py', 'test_bieu_tuong_app.py', 'test_bo_qua.py', 'test_buoc1_roi_buoc2.py',
    'test_cachnhap.py', 'test_chuyen_cau_truc.py', 'test_config_dia_ban.py', 'test_da_lam.py', 'test_dem_tuyen.py', 'test_dia_ban_app.py',
    'test_don_anh_trang.py', 'test_don_cu.py', 'test_don_dkdd.py', 'test_don_word.py', 'test_excel_io.py', 'test_ghep_anh.py',
    'test_image_viewer.py', 'test_json_dia_ban.py', 'test_kho_drive_rest.py', 'test_kiem_tra.py',
    'test_loc_thong_tin.py', 'test_log_buoc4_gon.py', 'test_luot_nhanh.py', 'test_may_chu_goi_y_ma.py', 'test_may_chu_kiem_sua_don.py',
    'test_may_chu_nan_doc_vung.py', 'test_may_chu_tripod.py', 'test_nfc.py', 'test_nhap_don_bang_thua_ngang.py',
    'test_nhap_don_chung_quyen.py', 'test_nhap_don_form_dien_thoai.py', 'test_ocr_ddk.py', 'test_ocr_dot.py', 'test_ocr_theo_don_vi.py',
    'test_quy_chu.py', 'test_ra_soat_11_11.py', 'test_ra_soat_core.py', 'test_review_roundtrip.py', 'test_review_update.py',
    'test_rs_ban_do.py', 'test_rs_cac_buoc.py', 'test_rs_ddk_giao_dien.py', 'test_rs_ghi_tam.py', 'test_rs_giao_dien.py',
    'test_rs_microstation.py', 'test_tai_lieu_khop_ma.py', 'test_ten_bang_ra_soat.py', 'test_tho_goi_la.py', 'test_thong_bao.py',
    'test_thong_bao_kq.py', 'test_tien_do.py', 'test_tien_trinh.py', 'test_tien_xu_ly.py', 'test_tinh_trang.py', 'test_toa_do.py',
    'test_tracker_io.py', 'test_ui_core.py',
    *(f'may_chu_trung_tam/{t}' for t in (
        'test_cau_hinh.py', 'test_chu_don.py', 'test_danh_tinh.py', 'test_ho_so.py', 'test_lich_su.py',
        'test_lich_su_api.py', 'test_nen.py', 'test_phien_web.py', 'test_quan_tri_dia_ban.py', 'test_ra_soat.py', 'test_so_sach.py', 'test_song_song.py',
        'test_tai_len_truoc_quyen.py', 'test_theo_doi.py', 'test_tim.py', 'test_viec_ton.py', 'test_web.py')),
})
# ca trong file của lượt nhanh mà vẫn để lượt đủ: thu cả bộ ở tiến trình con (~40 giây), bật pytest-xdist ở tiến trình con
NGOAI_LUOT_NHANH = frozenset({'test_tai_lieu_khop_ma.py::test_so_test_readme_khop_collect_only',
                              'test_luot_nhanh.py::test_loadgroup_moi_file_mot_nhom'})


def _tu_tests(path):
    try:
        return Path(path).relative_to(ROOT / 'tests').as_posix()
    except ValueError:
        return None


def pytest_ignore_collect(collection_path, config):
    """`-m nhanh`: không nạp file test ngoài lượt nhanh (thu cả bộ mất ~35 giây)."""
    if config.getoption('markexpr', '') == 'nhanh' and collection_path.name.startswith('test_') and collection_path.suffix == '.py':
        return _tu_tests(collection_path) not in LUOT_NHANH or None
    return None


def pytest_configure(config):
    config.addinivalue_line('markers', 'ngoai_goi: thử phần không có trong gói phát hành (quản trị) — bỏ qua trên bản đóng gói')
    config.addinivalue_line('markers', 'ma_nguon: kiểm trên mã nguồn (đọc file .py, inspect.getsource, nạp lại code) — bỏ qua trên bản đóng gói')
    config.addinivalue_line('markers', 'ho_so_lo_that: dùng excel_io.folder_dossier_batch() thật (không thay bằng hồ sơ LibreOffice của lần test)')
    config.addinivalue_line('markers', 'thu_model_that: dùng llm_ocr.test_model thật (test tự thay requests) thay vì bản giả "đạt"')
    config.addinivalue_line('markers', 'nhieu_ket_noi: test máy chủ trung tâm cần nhiều kết nối CSDL cùng lúc — trong tiến trình cũng commit thật'
                                       ' (tests/may_chu_trung_tam/conftest.py)')
    config.addinivalue_line('markers', 'chi_python(ly_do): test máy chủ trung tâm cần ruột tiến trình Python — bỏ qua ở chế độ HTTP thật'
                                       ' (tests/may_chu_trung_tam/conftest.py)')
    config.addinivalue_line('markers', 'doc_dgn_that: dùng doc_dgn.can_read thật (máy không phải Windows → không đọc được .dgn)')
    config.addinivalue_line('markers', 'nhanh: lượt nhanh mỗi PR (tự gắn theo LUOT_NHANH của tests/conftest.py) — `pytest tests -m nhanh`')
    # `--dist loadgroup`: ở tiến trình con pytest-xdist đặt option.loadgroup = True rồi đổi option.dist thành "no" (xdist/remote.py)
    config.stash[_THEO_NHOM] = bool(config.getoption('loadgroup', False)) or config.getoption('dist', 'no') == 'loadgroup'


_THEO_NHOM = pytest.StashKey()


@pytest.hookimpl(tryfirst=True)          # trước pytest-xdist: nó đọc nhãn xdist_group ngay trong bước này
def pytest_collection_modifyitems(config, items):
    theo_file = config.stash.get(_THEO_NHOM, False)
    for item in items:
        f = _tu_tests(item.path)
        if f in LUOT_NHANH and f'{f}::{getattr(item, "originalname", item.name)}' not in NGOAI_LUOT_NHANH:
            item.add_marker(pytest.mark.nhanh)
        # chạy song song `-n … --dist loadgroup` (kiem.yml): mỗi file một nhóm — cả file về một tiến trình, fixture cấp module (bật máy
        # chủ thử) không bật lại ở mỗi tiến trình; ca tự gắn nhóm riêng (xdist_group, vd các phần của so_buoc) thì chia theo nhóm đó
        if theo_file and not item.get_closest_marker('xdist_group'):
            item.add_marker(pytest.mark.xdist_group(f or item.path.name))
    if BAN_PHAT_HANH:
        bo = pytest.mark.skip(reason='bản đóng gói không có phần này')
        bo_nguon = pytest.mark.skip(reason='bản đóng gói không có mã nguồn')
        for item in items:
            if 'ngoai_goi' in item.keywords:
                item.add_marker(bo)
            elif 'ma_nguon' in item.keywords:
                item.add_marker(bo_nguon)


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_setupnodes(config, specs):
    """Chạy song song (pytest-xdist, `-n`): tiến trình test cũng chạy `python -X utf8` như lượt chính — execnet chỉ bật sys.executable
    trần (thiếu thì test đọc / ghi tệp có dấu đỏ)."""
    if sys.flags.utf8_mode:
        for s in specs:
            if s.popen and not s.python:
                s.python = f'"{sys.executable}" -X utf8'


_BO_QUA = pytest.StashKey()


def pytest_sessionfinish(session, exitstatus):
    """Ca bỏ qua vì thiếu CSDL thử / nhị phân Rust vượt trần BANIN_TRAN_BO_QUA → lượt pytest đỏ (tests/bo_qua.py)."""
    import bo_qua
    tr = session.config.pluginmanager.get_plugin('terminalreporter')
    if tr is None or session.config.option.collectonly:
        return
    tran = bo_qua.tran()
    kq = session.config.stash[_BO_QUA] = (*bo_qua.tong_hop(tr.stats.get('skipped', []), tran), tran)
    if kq[2] and session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter, config):
    """Bảng ca bỏ qua theo lý do ở cuối lượt; trên GitHub Actions kèm một dòng chú thích (cảnh báo / lỗi) ở trang lượt chạy."""
    import bo_qua
    if _BO_QUA not in config.stash:
        return
    dem, thieu, vuot, tran = config.stash[_BO_QUA]
    dong = bo_qua.dong_bang(dem, thieu, tran, vuot)
    if not dong:
        return
    terminalreporter.write_sep('=', 'ca bỏ qua theo lý do')
    for d in dong:
        terminalreporter.write_line(d)
    if thieu and os.environ.get('GITHUB_ACTIONS') == 'true':
        terminalreporter.write_line(f'::{"error" if vuot else "warning"} title=Ca bỏ qua::{dong[-1]}')


# Kiểm tổng #717 (19/12/2026): pytest dừng ở ~60%, một worker in "Windows fatal exception: code
# 0x80010108" (RPC_E_DISCONNECTED — COM Excel/MicroStation) rồi cả lượt đứng yên gần 2 giờ, log
# không cho biết test nào đang treo vì -q chỉ in dấu chấm. Chó canh: test nào chạy quá ngưỡng
# (mặc định 240 giây, BANIN_TEST_TREO_GIAY đổi được, 0 = tắt) thì faulthandler in stack của mọi
# luồng ra stderr mỗi ngưỡng giây — lần treo sau đọc log là biết đúng test/lệnh COM đang kẹt, thay
# vì chờ hết timeout-minutes của job. Chỉ in stack, không giết test (test dài hợp lệ vẫn chạy tiếp).
# Kiểm #721: dump ghi sys.stderr bị capture nuốt, huỷ là mất — nay ghi thẳng fd 2 và phủ cả
# setup/teardown (pytest_runtest_protocol), test_tao_so_moi treo 52 phút không dump nào lọt ra log.
_FD2 = None


def _fd2():
    # faulthandler mặc định ghi sys.stderr — pytest/xdist bắt (capture) nên dump chỉ hiện ở
    # summary cuối, lượt treo bị huỷ là mất (Kiểm #721 không thấy dump nào). Ghi thẳng fd 2
    # thật (bản sao) để dump ra log Actions ngay khi treo.
    global _FD2
    if _FD2 is None:
        try:
            _FD2 = io.open(os.dup(2), 'w', encoding='utf-8', errors='replace', closefd=True)
        except OSError:
            _FD2 = sys.stderr
    return _FD2


def _doc_giay(ten, mac_dinh):
    try:
        giay = float(os.environ.get(ten, str(mac_dinh)))
    except ValueError:
        return float(mac_dinh)
    # 'nan'/'inf' qua được float() nhưng không phải hạn giờ: Timer(inf) ném OverflowError,
    # dump_traceback_later(nan) không bao giờ bắn — cả hai làm chó canh chết lặng (#1155).
    return giay if math.isfinite(giay) else float(mac_dinh)


def _giet_treo(nodeid, giay, thoat=os._exit):
    # Trần cứng (#1155): dump stack rồi thoát hẳn worker — xdist ghi test lỗi và thay worker,
    # lượt kiểm kết thúc đỏ rõ ràng thay vì treo tới timeout-minutes của job (150 phút).
    try:
        _fd2().write(f'\n[cho-canh] test {nodeid} treo quá {giay:g} giây — thoát worker (issue #1155)\n')
        _fd2().flush()
        faulthandler.dump_traceback(file=_fd2())
    except Exception:
        pass
    thoat(3)


class _HenGiet:
    """Hẹn trần cứng có khóa quyết định giết/hủy (#1155): Timer.cancel() không rút lại được
    callback đã bắt đầu chạy — test xong đúng lúc timer bắn thì worker bị os._exit(3) giết
    oan ở test kế tiếp, log còn ghi nodeid của test đã xong. Khóa này serial hoá hai phía:
    hủy thắng khóa trước thì callback thấy đã hủy và không giết; callback thắng trước thì
    test thật sự chưa xong quá trần, giết là đúng."""

    def __init__(self, nodeid, giay, hen, thoat):
        self._khoa = threading.Lock()
        self._da_huy = False
        self._t = hen(giay, self._ban, args=(nodeid, giay), kwargs={'thoat': thoat})

    @property
    def daemon(self):
        return self._t.daemon

    @daemon.setter
    def daemon(self, gia_tri):
        self._t.daemon = gia_tri

    def _ban(self, nodeid, giay, thoat=os._exit):
        with self._khoa:
            if not self._da_huy:
                _giet_treo(nodeid, giay, thoat=thoat)

    def cancel(self):
        with self._khoa:
            self._da_huy = True
        self._t.cancel()


def _hen_giet(nodeid, giay, hen=threading.Timer, thoat=os._exit):
    if giay <= 0 or not math.isfinite(giay):
        return None
    t = _HenGiet(nodeid, giay, hen, thoat)
    t.daemon = True
    t._t.start()
    return t


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item, nextitem):
    # Cả setup/call/teardown: treo ở fixture cũng phải có dump, không chỉ thân test.
    nguong = _doc_giay('BANIN_TEST_TREO_GIAY', 240)
    if nguong > 0:
        faulthandler.dump_traceback_later(nguong, repeat=True, file=_fd2())
    # Trần cứng mặc định 1200 giây (gấp 5 ngưỡng dump, dài hơn mọi test hợp lệ đã đo —
    # subset 8 test dài nhất 609 giây tổng): BANIN_TEST_TREO_CUNG_GIAY đổi được, 0 = tắt.
    hen = _hen_giet(item.nodeid, _doc_giay('BANIN_TEST_TREO_CUNG_GIAY', 1200))
    try:
        return (yield)
    finally:
        if hen is not None:
            hen.cancel()
        faulthandler.cancel_dump_traceback_later()


def load_script(name):
    """Nạp script có tên bắt đầu bằng số (không viết `import` thường được) theo tên module như core.paths.load_script,
    nên bộ test chạy được cả trên cây đã biên dịch của dong_goi (chỉ còn file vỏ .py)."""
    return importlib.import_module(Path(name).stem)


@pytest.fixture(autouse=True)
def _kho_tach_biet(monkeypatch, tmp_path_factory):
    """Mọi test: không thấy token tài khoản kho thật của máy, KHO_BACKEND hay Gmail kho trong .secrets/khoa_api.env. Test nào cần thì tự
    đặt lại."""
    import config
    goc = tmp_path_factory.getbasetemp() / '_khong_co_token'
    monkeypatch.setattr(config, 'STORE_TOKEN_FILE', goc / 'kho.dpapi')
    monkeypatch.setenv(config.STORE_BACKEND_ENV, 'local')
    monkeypatch.delenv(config.DATA_ROOT_ENV, raising=False)
    monkeypatch.delenv(config.STORE_EMAIL_ENV, raising=False)
    monkeypatch.setenv('GTDD_DON_VI', '')        # thôn của phiên (ocr/validate.set_unit — Bước 4 đặt cho cả tiến trình): không lọt
    monkeypatch.delenv('GTDD_DON_VI')            # sang test sau — setenv trước để monkeypatch xóa lại khi test xong
    monkeypatch.setattr(config, 'STORE_EMAIL_DEFAULT', '')       # kho thật ghi trong config không lọt vào test
    from ocr import toa_do                       # tọa độ ô (RapidOCR, 08/11/2026): test không chạy model thật dù máy có cài —
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: False)    # test_toa_do.py đặt lại bằng RapidOCR giả
    monkeypatch.setattr(toa_do, 'rapidocr_reason', lambda: toa_do.MISSING_RAPIDOCR)    # câu ⚠ của Bước 4 không tùy máy cài gì (28/11/2026)
    monkeypatch.setattr(toa_do, '_get_engine', lambda luong=None: (_ for _ in ()).throw(RuntimeError('test không chạy RapidOCR thật')))
    monkeypatch.setattr(config, 'RAPIDOCR_GPU', False)          # kết quả test không tùy máy có cài onnxruntime-gpu hay không


@pytest.fixture(scope='session')
def _ho_so_lo_phien(tmp_path_factory):
    """Hồ sơ LibreOffice headless của lần pytest này (rà soát T11-101): không dùng chung data/_he_thong/libreoffice/ với app chạy trên
    cùng cây hay với lần pytest khác — hai soffice cùng hồ sơ chồng nhau thì lệnh sau thoát không ra file (test_write_report_structure
    đỏ ngẫu nhiên). Nằm trong --basetemp; basetemp dài thì dưới %TEMP%\\gtdd_lo_test_* (hồ sơ mới ở đường dẫn dài làm soffice tự dừng
    0xC0000409 ở lần chạy đầu — T8-211)."""
    d = tmp_path_factory.getbasetemp() / 'libreoffice'
    if len(str(d)) <= 100:
        d.mkdir(exist_ok=True)
        yield d
        return
    d = Path(tempfile.mkdtemp(prefix='gtdd_lo_test_'))
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture(autouse=True)
def _ho_so_lo_rieng(request, monkeypatch, _ho_so_lo_phien):
    """Mọi lệnh soffice của test dùng hồ sơ của lần pytest (test gắn `ho_so_lo_that` thử chính folder_dossier_batch thì giữ hàm thật)."""
    if request.node.get_closest_marker('ho_so_lo_that'):
        return
    import excel_io
    monkeypatch.setattr(excel_io, 'folder_dossier_batch', lambda: _ho_so_lo_phien)


@pytest.fixture(autouse=True)
def _doc_dgn_duoc(request, monkeypatch):
    """Trang Bản đồ / xuat_ban_do khóa việc đọc .dgn khi máy không phải Windows có pywin32 (doc_dgn.can_read, 03/11/2026): test đọc
    bằng MicroStation giả nên mọi test coi như máy đọc được — chạy bộ test trên macOS / Linux như trên Windows. Test gắn
    `doc_dgn_that` thử chính nhánh "không đọc được"."""
    if request.node.get_closest_marker('doc_dgn_that'):
        return
    from ban_do import doc_dgn
    monkeypatch.setattr(doc_dgn, 'can_read', lambda: (True, ''))


@pytest.fixture(autouse=True)
def _khong_thu_model(request, monkeypatch):
    """Bước 4 gửi một yêu cầu thử tới model OCR trước khi chạy (llm_ocr.test_model, 31/10/2026): mọi test coi như đạt, không gọi 9router
    thật (máy dev có thể đang chạy 9router ở cổng mặc định). Test gắn `thu_model_that` thử chính hàm đó (requests giả)."""
    if request.node.get_closest_marker('thu_model_that'):
        return
    from ocr import llm_ocr
    monkeypatch.setattr(llm_ocr, 'test_model', lambda providers=None, timeout=30: (True, '', 'giả'))


@pytest.fixture(autouse=True)
def _xoa_nho_tien_trinh():
    """Luồng ghi nền quy chủ (scripts/quy_chu.py, trang Bản đồ) dừng trước và sau mỗi test: việc
    nền của ca trước không chạy chồng sang ca sau — ca sau hay thay tạm shutil.copy2 / os.replace toàn cục, luồng nền giữ khóa giả của
    ca đó làm hai "tab" của ca chờ mãi (05/11/2026)."""
    def xoa():
        quy_chu = sys.modules.get('quy_chu')
        if quy_chu is not None:
            quy_chu.use_write_background()
    xoa()
    yield
    xoa()


@pytest.fixture
def stage1():
    return load_script('1_process_land_data.py')


@pytest.fixture
def dia_ban_tam(tmp_path):
    """Cây dữ liệu tạm theo địa bàn giả 't/p' dưới tmp_path (mẫu vẫn lấy từ dự án thật; bộ chuẩn data/chuan/ theo cây tạm); trả
    về module config đã trỏ sang đó. Sau test trả lại địa bàn cũ của tiến trình."""
    import config
    cu_root, cu_mau, cu_db = config.DATA_ROOT, config.TEMPLATE_ROOT, config.LOCALITY
    config.create_locality('t', 'p', root=tmp_path)
    config.set_locality('t/p', root=tmp_path, root_template=config.PROJECT_ROOT)
    yield config
    config.set_locality(cu_db, root=cu_root, root_template=cu_mau)


def pdf_gia(path, pages=1, size=(60, 40)):
    """PDF giả `pages` trang ảnh trắng cỡ `size` px (1 px = 1 pt) — bản sao PDF trong ho_so/<Mã>/ cho trang Rà soát dựng ảnh
    (từ 07/11/2026 Bước 4 không lưu ảnh trang PNG). Trả về path."""
    from PIL import Image
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    imgs = [Image.new('RGB', size, 'white') for _ in range(pages)]
    imgs[0].save(path, save_all=True, append_images=imgs[1:])
    return path
