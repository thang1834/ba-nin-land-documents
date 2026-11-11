"""Sửa .py → F5 trên máy chủ giao diện mới (Q3; 02-ha-tang mục 1.5, B.18, D.53–D.58, D.85): vỏ ASGI api/vo_nap_lai dựng lại app khi
code đổi, dịch vụ của app mới dùng chung trạng thái với app cũ (api/dich_vu.giu) nên việc đang chạy / việc nền / khóa không mất.

Vỏ thử trên một gói tạm (không chạm file thật của dự án — sửa file thật lúc pytest chạy là bẫy đã biết). Phần dịch vụ thử bằng hai lần
tao_ung_dung cùng `ben` trên cây tạm.
"""

import ast
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from co_dinh_api import CONG, GOC_URL, May

ROOT = Path(__file__).resolve().parents[2]
HTML = {'Accept': 'text/html,application/xhtml+xml'}

APP_THU = '''
import importlib
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

BAN = {ban}


def tao(ben=None, ma_nap='', **kw):
    dem = ben.setdefault('dem', [0])

    async def trang(request):
        dem[0] += 1
        return PlainTextResponse(f'{{BAN}}|{{ma_nap}}|{{dem[0]}}')

    async def nhap(request):
        importlib.import_module('goi_vo_thu.muon')
        return PlainTextResponse('ok')

    app = Starlette(routes=[Route('/nhap', nhap), Route('/{{p:path}}', trang)])
    app.state.tat = lambda: ben.__setitem__('tat', True)
    return app
'''


def _sua(f, noi_dung):
    f.write_text(noi_dung, encoding='utf-8')
    t = time.time() + 2                       # đẩy mtime để chắc khác lần trước (NTFS / FAT làm tròn)
    os.utime(f, (t, t))


@pytest.fixture
def goi_vo(tmp_path, monkeypatch):
    from core import nap_lai
    g = tmp_path / 'goi_vo_thu'
    g.mkdir()
    (g / '__init__.py').write_text('', encoding='utf-8')
    (g / 'app_thu.py').write_text(APP_THU.format(ban=1), encoding='utf-8')
    (g / 'muon.py').write_text('X = 1\n', encoding='utf-8')
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(nap_lai, '_mtime', {})
    yield g
    for k in [k for k in sys.modules if k.startswith('goi_vo_thu')]:
        sys.modules.pop(k, None)


def test_vo_dung_lai_app_khi_file_doi_giu_trang_thai(goi_vo, tmp_path):
    from api.vo_nap_lai import VoNapLai
    vo = VoNapLai('goi_vo_thu.app_thu', 'tao', goc=[tmp_path])
    c = TestClient(vo)
    assert c.get('/', headers=HTML).text == '1||1'
    _sua(goi_vo / 'app_thu.py', APP_THU.format(ban=2))
    assert c.get('/api/viec/trang-thai').text == '1||2'                 # lời gọi API (SPA hỏi mỗi giây) không nạp lại
    assert c.get('/assets/a.js', headers={'Accept': '*/*'}).text == '1||3'   # tải file tĩnh không nạp lại
    r = c.get('/so_theo_doi', headers=HTML).text                           # tải trang (F5) → app mới; trạng thái `ben` giữ nguyên
    assert r == f'2|{vo.ma_nap()}|4' and vo.ma_nap().endswith(':1') and vo.lan == 1
    # file đang sửa dở (lỗi cú pháp): giữ app cũ, báo lỗi, thử lại ở mỗi lần tải trang sau
    _sua(goi_vo / 'app_thu.py', 'def hong(:\n')
    assert c.get('/', headers=HTML).text.startswith('2|') and vo.loi.startswith('SyntaxError')
    assert sys.modules['goi_vo_thu.app_thu'].BAN == 2              # sys.modules trả về đúng bản app cũ đang phục vụ (import trong hàm)
    assert c.get('/', headers=HTML).text.startswith('2|') and vo.lan == 1
    _sua(goi_vo / 'app_thu.py', APP_THU.format(ban=3))
    r = c.get('/', headers=HTML).text
    assert r.startswith('3|') and r.endswith(':2|7') and vo.loi == '' and vo.lan == 2


def test_vo_module_import_muon_trong_yeu_cau_van_duoc_nap_lai(goi_vo, tmp_path):
    """Module import trong thân hàm xử lý (sau lần tải trang): vỏ ghi mtime ngay sau yêu cầu → sửa nó rồi F5 vẫn có bản mới (02 B.18a)."""
    from api.vo_nap_lai import VoNapLai
    vo = VoNapLai('goi_vo_thu.app_thu', 'tao', goc=[tmp_path])
    c = TestClient(vo)
    assert 'goi_vo_thu.muon' not in sys.modules
    assert c.get('/nhap').text == 'ok' and 'goi_vo_thu.muon' in sys.modules
    _sua(goi_vo / 'muon.py', 'X = 2\n')
    assert c.get('/', headers=HTML).text.endswith(':1|1') and 'goi_vo_thu.muon' not in sys.modules


def test_vo_giu_lifespan_tat_goi_app_hien_hanh(goi_vo, tmp_path):
    from api.vo_nap_lai import VoNapLai
    vo = VoNapLai('goi_vo_thu.app_thu', 'tao', goc=[tmp_path])
    with TestClient(vo) as c:
        assert c.get('/', headers=HTML).status_code == 200
        assert 'tat' not in vo.ben
    assert vo.ben['tat'] is True


def test_giu_chung_trang_thai_giua_hai_lop():
    """Lớp của mã vừa nạp (B) dùng chung __dict__ với đối tượng của mã cũ (A); thuộc tính mới của B lấy giá trị của B."""
    from api.dich_vu import giu

    class A:
        def __init__(self):
            self.x, self.ds = 1, []

    class B:
        def __init__(self):
            self.x, self.ds, self.y = 2, ['moi'], 3

    ben = {}
    a = giu(ben, 'dv', A())
    a.ds.append('cu')
    b = giu(ben, 'dv', B())
    assert (b.x, b.ds, b.y) == (1, ['cu'], 3)
    b.x = 5
    assert a.x == 5 and a.y == 3


def test_hai_lan_dung_app_chung_viec_dang_chay_va_viec_nen(dia_ban_tam, web_gia, runner_tam, kich_ban):
    """Dựng lại app (nạp lại code) giữa lúc một việc đang chạy: app mới thấy đúng việc đó (loại, dữ liệu, 423 khi chạy thêm), log không
    đếm lại từ đầu, việc nền trong tiến trình và khóa theo tên là cùng một bộ; nhớ đệm trang thì làm mới (02 D.53, D.85)."""
    from api.loi import LoiApi
    from api.ung_dung import tao_ung_dung
    from core.runner import wait_until
    cfg = dia_ban_tam
    cfg.luu_dia_ban('t/p', cfg.DATA_ROOT)
    ben = {}
    kw = dict(root=cfg.DATA_ROOT, root_mau=cfg.MAU_ROOT, web_dist=web_gia, cong=CONG, runner=runner_tam, ben=ben)
    app1 = tao_ung_dung(**kw)
    dv1 = app1.state.dv
    ngu = kich_ban('ngu.py', 'import time\nprint("bắt đầu", flush=True)\ntime.sleep(30)\n')
    dv1.viec.chay('thu', 'Việc dài', ngu, [], du_lieu={'phien': 'p1'}, dia_ban='t/p')
    tv = dv1.noi_bo.chay('thu_nen', 'Việc nền', 'khoa_thu', lambda tv: tv.cho(30))
    try:
        assert wait_until(lambda: runner_tam._lines.tong >= 1, timeout=15)
        tong = runner_tam._lines.tong
        dv1.nho['x'] = 1
        app2 = tao_ung_dung(**kw, ma_nap='abc:1')
        dv2 = app2.state.dv
        assert dv2 is not dv1 and dv2.viec is not dv1.viec
        assert dv2.viec.viec_hien_tai()['loai'] == 'thu' and dv2.viec.viec_hien_tai()['du_lieu']['phien'] == 'p1'
        with pytest.raises(LoiApi) as e:
            dv2.viec.can_ranh()
        assert e.value.status == 423
        assert runner_tam._lines.tong >= tong                       # bộ đếm dòng log không bị bọc lại từ 0
        assert dv2.noi_bo.dang_chay('khoa_thu') is tv
        assert dv2.khoa._dang is dv1.khoa._dang and dv2.khoa_nc._c is dv1.khoa_nc._c
        assert dv2.nho == {}                                        # nạp lại = xóa nhớ đệm phía máy chủ
        m1, m2 = May(TestClient(app1, base_url=GOC_URL)), May(TestClient(app2, base_url=GOC_URL))
        assert m1.get('/api/he-thong/khoi-dong').json()['nap_lai'] == ''
        kd = m2.get('/api/he-thong/khoi-dong').json()
        assert kd['nap_lai'] == 'abc:1' and kd['nap_lai_loi'] is False and kd['can_khoi_dong_lai'] is False
        app2.state.vo_nap_lai = SimpleNamespace(loi='SyntaxError: x', can_khoi_dong_lai={'scripts/quy_chu.py'})
        kd = m2.get('/api/he-thong/khoi-dong').json()
        assert kd['nap_lai_loi'] is True and kd['can_khoi_dong_lai'] is True                 # SPA hiện cảnh báo, không lộ tên file
        assert 'SyntaxError' not in str(kd) and 'quy_chu' not in str(kd)
        m2.lay_nc()
        assert m2.get('/api/viec/trang-thai').json()['dang_chay'] is True
        assert dv2.viec.dung() is True
    finally:
        dv1.noi_bo.dung_het()
        runner_tam.stop()


def test_may_chu_dung_vo_nap_lai_khi_chay_tu_ma_nguon(dia_ban_tam, web_gia, runner_tam, monkeypatch):
    from api.vo_nap_lai import VoNapLai
    from core import nap_lai
    monkeypatch.setattr(nap_lai, '_mtime', {})
    sys.path.insert(0, str(ROOT / 'scripts'))
    import may_chu_giao_dien as mcgd
    assert mcgd.tham_so([]).cong is None and mcgd.tham_so(['--cong', '8502']).cong == 8502   # None → config.GIAO_DIEN_CONG lúc chạy
    kw = dict(web_dist=web_gia, cong=CONG, runner=runner_tam)
    vo = mcgd.dung_app(kw, nap_lai=True)
    assert isinstance(vo, VoNapLai) and vo.app.state.dv.ma_nap == ''
    app = mcgd.dung_app(kw, nap_lai=False)                         # bản đóng gói: app thường, không theo dõi file
    assert not isinstance(app, VoNapLai) and hasattr(app.state, 'dv')


def test_vo_sua_file_bo_qua_bao_can_khoi_dong_lai_khong_tinh_ban_moi(goi_vo, tmp_path, monkeypatch):
    """Sửa file của module giữ một bản (BO_QUA — quy_chu, so_nen, runner…): dựng lại không làm nó đổi → không báo "bản mới" (ma_nap giữ
    nguyên) mà ghi cần khởi động lại; sửa file thường sau đó vẫn là bản mới."""
    from api.vo_nap_lai import VoNapLai
    from core import nap_lai
    (goi_vo / 'giu.py').write_text('Y = 1\n', encoding='utf-8')
    monkeypatch.setattr(nap_lai, 'BO_QUA', nap_lai.BO_QUA | {'goi_vo_thu.giu'})
    import goi_vo_thu.giu  # noqa: F401
    vo = VoNapLai('goi_vo_thu.app_thu', 'tao', goc=[tmp_path])
    c = TestClient(vo)
    _sua(goi_vo / 'giu.py', 'Y = 2\n')
    assert c.get('/', headers=HTML).text == '1||1' and vo.lan == 0
    assert vo.can_khoi_dong_lai and all(f.endswith('giu.py') for f in vo.can_khoi_dong_lai)
    _sua(goi_vo / 'app_thu.py', APP_THU.format(ban=2))
    assert c.get('/', headers=HTML).text.startswith('2|') and vo.lan == 1 and vo.can_khoi_dong_lai


def test_cau_tiep_nhan_dung_moi_moi_lan_dung_lai(dia_ban_tam, web_gia, runner_tam):
    """TiepNhanBridge nhớ đối tượng KhoTam của may_chu.kho_tam: giữ qua lần nạp lại code thì đối tượng cũ ném lớp lỗi của module cũ
    (KhongCo / RevCu…) mà router mới không bắt → 500 thay 404 / 409 / 422. Cầu dựng mới mỗi lần dựng app; hồ sơ không có vẫn 404."""
    from api.ung_dung import tao_ung_dung
    cfg = dia_ban_tam
    cfg.luu_dia_ban('t/p', cfg.DATA_ROOT)
    cfg.luu_thon(['An Đức'])
    ben = {}
    kw = dict(root=cfg.DATA_ROOT, root_mau=cfg.MAU_ROOT, web_dist=web_gia, cong=CONG, runner=runner_tam, ben=ben)
    app1 = tao_ung_dung(**kw)
    m1 = May(TestClient(app1, base_url=GOC_URL))
    m1.lay_nc()
    assert m1.get('/api/tiep-nhan/ho-so', params={'id': '20990101_000000_ab12_ffff'}).status_code == 404
    app2 = tao_ung_dung(**kw, ma_nap='x:1')
    assert app2.state.dv.tiep_nhan is not app1.state.dv.tiep_nhan and app2.state.dv.tiep_nhan._kho == {}
    m2 = May(TestClient(app2, base_url=GOC_URL))
    m2.lay_nc()
    assert m2.get('/api/tiep-nhan/ho-so', params={'id': '20990101_000000_ab12_ffff'}).status_code == 404


def test_xoa_cache_trang_khong_keo_streamlit_vao_may_chu(monkeypatch):
    from core import nap_lai
    monkeypatch.delitem(sys.modules, 'streamlit', raising=False)
    monkeypatch.setattr('builtins.__import__', _cam_streamlit(__import__))
    nap_lai._xoa_cache_trang()                                       # không import streamlit khi tiến trình chưa có


def _cam_streamlit(goc):
    def imp(name, *a, **kw):
        assert not name.startswith('streamlit'), 'nap_lai kéo streamlit vào tiến trình máy chủ'
        return goc(name, *a, **kw)
    return imp


def test_bo_qua_gom_vo_va_hang_ghi_nen():
    from core import nap_lai
    assert {'api.vo_nap_lai', 'core.runner', 'core.so_nen', 'quy_chu', 'kho.loi', 'core.nap_lai'} <= nap_lai.BO_QUA


@pytest.mark.ma_nguon
def test_vo_khong_import_module_nap_lai_duoc_o_cap_module():
    """Module giữ một bản mà cầm module nạp lại được thì dùng mãi bản cũ (02 mục 1.4): vỏ chỉ import thư viện ngoài và core.nap_lai."""
    cay = ast.parse((ROOT / 'ui' / 'api' / 'vo_nap_lai.py').read_text(encoding='utf-8'))
    ten = set()
    for n in cay.body:
        if isinstance(n, ast.Import):
            ten |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            ten |= {f'{n.module}.{a.name}' if n.module == 'core' else n.module for a in n.names}
    assert ten <= {'importlib', 'sys', 'threading', 'traceback', 'uuid', 'starlette.concurrency', 'core.nap_lai'}, ten
