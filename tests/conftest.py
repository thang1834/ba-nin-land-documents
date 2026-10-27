"""Fixture dùng chung: chỉ dữ liệu giả lập, không dùng hồ sơ thật."""

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))


def load_script(name):
    """Nạp script có tên bắt đầu bằng số (không import được theo cách thường)."""
    spec = importlib.util.spec_from_file_location(name.replace('.py', ''), SCRIPTS / name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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
