"""Fixture dùng chung: chỉ dữ liệu giả lập, không dùng hồ sơ thật."""

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

# Bộ test chạy cả trên bản đóng gói (dong_goi, thư mục thu_test/ có PHIEN_BAN.txt): ở đó không có phần quản trị và kho_thu_*.py,
# nên bỏ hai file test chỉ thử phần đó và mọi test gắn nhãn `ngoai_goi`
BAN_PHAT_HANH = (ROOT / 'PHIEN_BAN.txt').is_file()
collect_ignore = ['test_quan_tri_kho.py', 'test_kho_chuyen.py'] if BAN_PHAT_HANH else []


def pytest_configure(config):
    config.addinivalue_line('markers', 'ngoai_goi: thử phần không có trong gói phát hành (quản trị, kho_thu_*) — bỏ qua trên bản đóng gói')


def pytest_collection_modifyitems(config, items):
    if BAN_PHAT_HANH:
        bo = pytest.mark.skip(reason='bản đóng gói không có phần này')
        for item in items:
            if 'ngoai_goi' in item.keywords:
                item.add_marker(bo)


def load_script(name):
    """Nạp script có tên bắt đầu bằng số (không viết `import` thường được) theo tên module như core.paths.load_script,
    nên bộ test chạy được cả trên cây đã biên dịch của dong_goi (chỉ còn file vỏ .py)."""
    return importlib.import_module(Path(name).stem)


@pytest.fixture(autouse=True)
def _kho_tach_biet(monkeypatch, tmp_path_factory):
    """Mọi test: chế độ kho local, không thấy token Google thật của máy hay cấu hình kho trong .secrets/khoa_api.env
    (Bước 0 không gọi Drive thật). Test nào cần thì tự đặt lại."""
    import config
    goc = tmp_path_factory.getbasetemp() / '_khong_co_token'
    monkeypatch.setattr(config, 'KHO_TOKEN_FILES', {'nguoi': goc / 'nguoi.dpapi', 'kho': goc / 'kho.dpapi'})
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'local')
    monkeypatch.delenv(config.DATA_ROOT_ENV, raising=False)
    for ten in (config.KHO_EMAIL_ENV, config.KHO_GOC_ID_ENV, config.KHO_TAM_ENV):
        monkeypatch.delenv(ten, raising=False)
    monkeypatch.setattr(config, 'KHO_EMAIL_MAC_DINH', '')       # kho thật ghi trong config không lọt vào test
    monkeypatch.setattr(config, 'KHO_GOC_ID_MAC_DINH', '')


@pytest.fixture
def stage1():
    return load_script('1_process_land_data.py')


@pytest.fixture
def dia_ban_tam(tmp_path):
    """Cây dữ liệu tạm theo địa bàn giả 't/p' dưới tmp_path (mẫu vẫn lấy từ dự án thật; bộ chuẩn data/chuan/ theo cây tạm); trả
    về module config đã trỏ sang đó. Sau test trả lại địa bàn cũ của tiến trình."""
    import config
    cu_root, cu_mau, cu_db = config.DATA_ROOT, config.MAU_ROOT, config.DIA_BAN
    config.tao_dia_ban('t', 'p', root=tmp_path)
    config.dat_dia_ban('t/p', root=tmp_path, root_mau=config.PROJECT_ROOT)
    yield config
    config.dat_dia_ban(cu_db, root=cu_root, root_mau=cu_mau)
