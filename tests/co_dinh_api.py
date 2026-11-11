"""Hạ tầng test API của giao diện mới (FastAPI, ui/api) — docs/chuyen-giao-dien/quy-uoc.md mục "Test". Test nằm ở tests/api/.

Plugin pytest nạp từ tests/conftest.py (pytest_plugins), KHÔNG đặt thành tests/api/conftest.py: thư mục test không có __init__.py nên
conftest con cũng mang tên module `conftest`, đè conftest gốc trong sys.modules — các test cũ `from conftest import load_script` vỡ.

- Dữ liệu: luôn trên cây tạm của fixture `dia_ban_tam` (tests/conftest.py) — tao_ung_dung từ chối root khác config.DATA_ROOT, nên
  test quên fixture không ghi được vào data/ thật.
- Không nạp lại code: fixture dựng app thường (tao_ung_dung), không qua vỏ api/vo_nap_lai — 02 mục 8.4 bẫy 1; vỏ có test riêng trên
  gói tạm (tests/api/test_api_nap_lai.py).
- Bộ chạy việc: JobRunner riêng mỗi test (log ở thư mục tạm), không phải get_runner() của tiến trình; tiến trình con nhận
  GTDD_DATA_ROOT = cây tạm (JobService tự đặt).
- Bản web: thư mục dist giả (index.html + một file assets) — không cần npm khi chạy pytest.
- Máy khách `may` gửi đúng header của SPA: X-GTDD, X-GTDD-Dia-Ban, X-GTDD-TDP theo ngữ cảnh nó đang "hiển thị" (may.nc), cập nhật khi
  chính nó đổi — giống ApiClient. Hai tab = hai máy khách (may, may_khac).
"""

import sys
from pathlib import Path
from urllib.parse import quote

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'ui') not in sys.path:
    sys.path.insert(0, str(ROOT / 'ui'))

CONG = 8502
GOC_URL = f'http://127.0.0.1:{CONG}'


class May:
    """TestClient kèm ngữ cảnh đang hiển thị (dict dia_ban / tdp) — mọi yêu cầu mang header như ApiClient của SPA."""

    def __init__(self, client):
        self.c = client
        self.nc = {'dia_ban': '', 'tdp': ''}

    def lay_nc(self):
        d = self.c.get('/api/ngu-canh').json()
        self.nc = {'dia_ban': d['dia_ban'] or '', 'tdp': d['tdp'] or ''}
        return d

    def header(self, them=None):
        h = {'X-GTDD': '1', 'X-GTDD-Dia-Ban': self.nc['dia_ban'], 'X-GTDD-TDP': quote(self.nc['tdp'] or '', safe='')}
        h.update(them or {})
        return h

    def get(self, url, **kw):
        kw['headers'] = self.header(kw.get('headers'))
        return self.c.get(url, **kw)

    def _ghi(self, method, url, **kw):
        kw['headers'] = self.header(kw.get('headers'))
        r = self.c.request(method, url, **kw)
        if r.status_code == 200 and isinstance(r.headers.get('content-type'), str) and 'json' in r.headers['content-type']:
            d = r.json()
            if isinstance(d, dict) and 'dia_ban' in d and 'tdp' in d and 'tieu_de_tab' in d:   # lệnh đổi trả ngữ cảnh mới
                self.nc = {'dia_ban': d['dia_ban'] or '', 'tdp': d['tdp'] or ''}
        return r

    def post(self, url, **kw):
        return self._ghi('POST', url, **kw)

    def put(self, url, **kw):
        return self._ghi('PUT', url, **kw)

    def delete(self, url, **kw):
        return self._ghi('DELETE', url, **kw)


@pytest.fixture
def web_gia(tmp_path):
    d = tmp_path / '_web_dist'
    (d / 'assets').mkdir(parents=True)
    (d / 'index.html').write_text('<!doctype html><html lang="vi"><title>GTDD</title><div id="app"></div></html>', encoding='utf-8')
    (d / 'assets' / 'index-abc123.js').write_text('console.log(1)', encoding='utf-8')
    return d


@pytest.fixture
def runner_tam(tmp_path):
    from core.runner import JobRunner
    r = JobRunner(log_dir=tmp_path / '_log_giao_dien')
    yield r
    r.stop()


@pytest.fixture
def app_api(dia_ban_tam, web_gia, runner_tam):
    """App trên cây tạm, địa bàn 't/p' đã chọn và đã ghi data/cau_hinh.json của cây tạm."""
    from api.ung_dung import tao_ung_dung
    cfg = dia_ban_tam
    cfg.luu_dia_ban('t/p', cfg.DATA_ROOT)
    app = tao_ung_dung(root=cfg.DATA_ROOT, root_mau=cfg.MAU_ROOT, web_dist=web_gia, cong=CONG, runner=runner_tam)
    yield app
    app.state.dv.noi_bo.dung_het()                # việc nền trong tiến trình (hàng đợi OCR, đọc mã) dừng trước khi gỡ monkeypatch


def _may(app):
    from fastapi.testclient import TestClient
    m = May(TestClient(app, base_url=GOC_URL))
    m.lay_nc()
    return m


@pytest.fixture
def may(app_api):
    return _may(app_api)


@pytest.fixture
def may_khac(app_api):
    """Tab thứ hai trên cùng máy chủ."""
    return _may(app_api)


@pytest.fixture
def dv(app_api):
    return app_api.state.dv


@pytest.fixture
def kich_ban(tmp_path):
    """kich_ban(tên, mã) → đường dẫn tuyệt đối của một script Python giả cho bộ chạy việc (JobRunner ghép scripts/ / <đường dẫn tuyệt
    đối> ra chính đường dẫn đó) — test việc không chạy script thật của dự án."""
    def tao(ten, ma):
        f = tmp_path / '_kich_ban' / ten
        f.parent.mkdir(exist_ok=True)
        f.write_text(ma, encoding='utf-8')
        return str(f)
    return tao
