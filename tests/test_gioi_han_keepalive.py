"""Hồi quy WinError 10048 (Kiểm tổng #729): mọi httpx.Client socket thật trong tests phải dùng keep-alive hạn ngắn.

Tắt hẳn keep-alive (max_keepalive_connections=0, #1158) làm mỗi yêu cầu mở một kết nối TCP mới; phía khách đóng trước
nên cổng ephemeral nằm TIME_WAIT (Windows mặc định 120 giây, dải cổng động 16384) — 4 worker xdist gọi hàng chục nghìn
yêu cầu localhost là cạn cổng, 147 test vỡ WinError 10048. Hạn keepalive_expiry=1.0 giây ngắn hơn hạn keep-alive của
uvicorn (5 giây) nên pool tự đóng kết nối rỗi trước máy chủ, tránh cả WinError 10053/10054 của kết nối pool bị đóng sẵn
(#714/#716)."""

import ast
import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def _ten_httpx(cay):
    """Tên cục bộ trỏ tới module httpx và các tên import thẳng từ httpx trong một file:
    `import httpx as hx`, `from httpx import Client/Limits` đều phải bị chó canh thấy —
    quét chữ 'httpx.' từng dòng bỏ sót cả hai dạng lẫn Limits viết nhiều dòng (#1156)."""
    module, thang = {'httpx'}, {}
    for nut in ast.walk(cay):
        if isinstance(nut, ast.Import):
            for a in nut.names:
                if a.name == 'httpx':
                    module.add(a.asname or 'httpx')
        elif isinstance(nut, ast.ImportFrom) and nut.module == 'httpx':
            for a in nut.names:
                thang[a.asname or a.name] = a.name
    return module, thang


def _la_goi_httpx(nut, module, thang, ten):
    if not isinstance(nut, ast.Call):
        return False
    ham = nut.func
    return ((isinstance(ham, ast.Attribute) and ham.attr in ten
             and isinstance(ham.value, ast.Name) and ham.value.id in module)
            or (isinstance(ham, ast.Name) and thang.get(ham.id) in ten))


def _so(nut):
    return nut.value if isinstance(nut, ast.Constant) and isinstance(nut.value, (int, float)) else None


def test_moi_httpx_limits_deu_keepalive_han_ngan():
    sai = []
    dem = 0
    for tep in [*TESTS.rglob('*.py'), *(TESTS.parent / 'trung_tam').rglob('*.py')]:
        if tep == Path(__file__):
            continue
        cay = ast.parse(tep.read_text('utf-8'))
        module, thang = _ten_httpx(cay)
        for nut in ast.walk(cay):
            if not _la_goi_httpx(nut, module, thang, {'Limits'}):
                continue
            dem += 1
            khoa = {k.arg: k.value for k in nut.keywords if k.arg}
            han = _so(khoa['keepalive_expiry']) if 'keepalive_expiry' in khoa else None
            toi_da = _so(khoa['max_keepalive_connections']) if 'max_keepalive_connections' in khoa else None
            # Giá trị không phải số hằng (biến/biểu thức) cũng đỏ: chó canh không chứng minh
            # được hạn ngắn thì không cho qua, tránh lách bằng hằng số đặt tên khác.
            if han is None or not 0 < han <= 2 or toi_da == 0 or (
                    'max_keepalive_connections' in khoa and toi_da is None):
                sai.append(f'{tep.relative_to(TESTS.parent)}:{nut.lineno}: Limits keepalive_expiry='
                           f'{ast.unparse(khoa["keepalive_expiry"]) if "keepalive_expiry" in khoa else "(thiếu)"}')
    assert dem > 0, 'AST không quét được httpx.Limits nào — test xanh rỗng, kiểm tra lại mẫu quét'
    assert not sai, ('httpx.Limits phải keep-alive hạn <=2 giây (tắt hẳn cạn cổng WinError 10048 #729, '
                     'hạn dài vỡ 10053/10054 #714/#716):\n' + '\n'.join(sai))


def test_khong_goi_httpx_mot_lan_ngoai_pool():
    # httpx.get/post tạo Client + kết nối mới mỗi lời gọi: TIME_WAIT cạn cổng (10048 #1164), vòng chờ máy chủ bật
    # (50 ms/lần) là nguồn chính. Lời gọi một lần phải qua http_that.goi (pool dùng chung, keep-alive hạn 1 giây).
    sai = [f'{tep.relative_to(TESTS)}:{so}' for tep in TESTS.rglob('*.py') if tep != Path(__file__)
           for so, dong in enumerate(tep.read_text('utf-8').splitlines(), 1)
           if re.search(r'httpx\.(get|post|put|delete|patch|head|options|request)\(', dong)]
    assert not sai, 'dùng http_that.goi thay httpx.get/post một lần (cạn cổng WinError 10048 #1164):\n' + '\n'.join(sai)


def test_goi_thu_lai_get_khi_vo_ket_noi_pool_khong_che_loi_that(monkeypatch):
    """Flake #1139/#1140/#1192/#1164: GET/HEAD vỡ kết nối pool (10053/10054) thử lại đúng một lần;
    POST (có thể đã ghi), Timeout (test chủ ý ngắt), ConnectError (máy chủ chết thật) và lỗi lần hai
    đều ném nguyên. Nhận diện cổng bị chiếm (10048) chỉ đúng dấu bind, lỗi khác không. Dọn tiến
    trình có hạn, không treo teardown."""
    import importlib.util

    import httpx
    import pytest

    tep = TESTS / 'may_chu_trung_tam' / 'http_that.py'
    if not tep.exists():
        pytest.skip('bản đóng gói không có hạ tầng HTTP thật')
    spec = importlib.util.spec_from_file_location('http_that_flake', tep)
    http_that = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(http_that)

    yeu_cau = httpx.Request('GET', 'http://127.0.0.1/api/v1/toi')

    class KhachGia:
        def __init__(self, loi):
            self.loi, self.so_lan = list(loi), 0

        def request(self, phuong, url, **kw):
            self.so_lan += 1
            if self.loi:
                raise self.loi.pop(0)
            return 'ok'

    def dat(loi):
        kh = KhachGia(loi)
        monkeypatch.setattr(http_that, '_khach_chung', kh)
        return kh

    vo = lambda: httpx.ReadError('[WinError 10054] forcibly closed', request=yeu_cau)  # noqa: E731
    kh = dat([vo()])
    assert http_that.goi('GET', 'http://127.0.0.1/api/v1/toi') == 'ok' and kh.so_lan == 2
    kh = dat([httpx.RemoteProtocolError('Server disconnected', request=yeu_cau)])
    assert http_that.goi('HEAD', 'http://127.0.0.1/api/v1/toi') == 'ok' and kh.so_lan == 2
    for phuong, loi in (('POST', vo()), ('GET', httpx.ConnectTimeout('chậm', request=yeu_cau)),
                        ('GET', httpx.ConnectError('từ chối', request=yeu_cau))):
        kh = dat([loi])
        with pytest.raises(type(loi)):
            http_that.goi(phuong, 'http://127.0.0.1/api/v1/toi', json={})
        assert kh.so_lan == 1, phuong
    kh = dat([vo(), vo()])
    with pytest.raises(httpx.ReadError):
        http_that.goi('GET', 'http://127.0.0.1/api/v1/toi')
    assert kh.so_lan == 2

    assert http_that._cong_bi_chiem('[WinError 10048] Only one usage of each socket address')
    assert http_that._cong_bi_chiem('bind: Address already in use (os error 98)')
    assert not http_that._cong_bi_chiem('password authentication failed for user')
    assert not http_that._cong_bi_chiem('')

    class TienTrinhGia:
        def __init__(self, chet):
            self.chet, self.da_giet, self.han_cho = chet, False, None

        def poll(self):
            return 0 if self.chet else None

        def kill(self):
            self.da_giet = True

        def wait(self, timeout=None):
            self.han_cho = timeout
            if not self.chet:
                raise http_that.subprocess.TimeoutExpired('may-chu-thu', timeout)

    tt = TienTrinhGia(chet=False)
    http_that._dong_tien_trinh(tt, han=3)       # không chết hẳn cũng không treo/ném ở teardown
    assert tt.da_giet and tt.han_cho == 3
    tt = TienTrinhGia(chet=True)
    http_that._dong_tien_trinh(tt)
    assert not tt.da_giet


def test_moi_httpx_client_deu_co_limits_hoac_transport():
    """Flake #1164/#1139/#1140/#1192: test trên chỉ kiểm `httpx.Limits` đã viết ra — `httpx.Client`
    thiếu hẳn `limits=` lọt qua với mặc định keepalive_expiry=5 giây, bằng đúng hạn keep-alive của
    uvicorn nên pool có thể tái dùng kết nối máy chủ vừa đóng (WinError 10053/10054). Quét AST toàn
    tests/: mọi Client/AsyncClient socket thật phải có limits= (giá trị bị test trên khóa hạn ngắn);
    transport= là đường trong tiến trình, không socket nên miễn."""
    sai, dem = [], 0
    # 25/12/2026 (#1192): quét cả mã sản xuất trung_tam/ — 3 Client thật (day_len, dong_bo_tdp,
    # tho.tao_may_chu) từng thiếu limits=, mặc định keepalive 5 giây đua hạn uvicorn phía máy chủ.
    for tep in [*TESTS.rglob('*.py'), *(TESTS.parent / 'trung_tam').rglob('*.py')]:
        if tep == Path(__file__):
            continue
        cay = ast.parse(tep.read_text('utf-8'))
        module, thang = _ten_httpx(cay)
        for nut in ast.walk(cay):
            if not _la_goi_httpx(nut, module, thang, {'Client', 'AsyncClient'}):
                continue
            dem += 1
            khoa = {k.arg for k in nut.keywords}
            if 'limits' not in khoa and 'transport' not in khoa:
                sai.append(f'{tep.relative_to(TESTS.parent)}:{nut.lineno}: httpx Client thiếu limits=')
    assert dem > 0, 'AST không quét được httpx.Client nào — test xanh rỗng, kiểm tra lại mẫu quét'
    assert not sai, ('httpx.Client phải có limits keep-alive hạn ngắn (mặc định 5 giây đua hạn uvicorn, '
                     'vỡ WinError 10053/10054 #1139/#1140/#1192):\n' + '\n'.join(sai))


def test_duong_may_khach_thu_lai_get_khi_vo_ket_noi_pool_khong_che_loi_that():
    """Flake #1140: _Duong (đường may_khach, đường gọi chính của test HTTP thật) thử lại đúng một lần
    GET/HEAD không thân vỡ kết nối pool (10053/10054) như http_that.goi; POST, GET có thân, Timeout,
    ConnectError và lỗi lần hai ném nguyên, truoc() chỉ chạy một lần."""
    import importlib.util

    import httpx
    import pytest

    tep = TESTS / 'may_chu_trung_tam' / 'http_that.py'
    if not tep.exists():
        pytest.skip('bản đóng gói không có hạ tầng HTTP thật')
    spec = importlib.util.spec_from_file_location('http_that_duong', tep)
    http_that = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(http_that)

    class AppGia:
        cong = 18080

    class DuongGia:
        def __init__(self, loi):
            self.loi, self.so_lan = list(loi), 0

        def handle_request(self, request):
            self.so_lan += 1
            if self.loi:
                raise self.loi.pop(0)
            return httpx.Response(200, content=b'ok', request=request)

    def dat(loi):
        dem_truoc = []
        duong = http_that._Duong(AppGia(), lambda: dem_truoc.append(1))
        duong._that = DuongGia(loi)
        return duong, dem_truoc

    yeu_cau = lambda phuong, **kw: httpx.Request(phuong, 'http://testserver/api/v1/toi', **kw)  # noqa: E731
    vo = lambda phuong='GET': httpx.ReadError('[WinError 10054] forcibly closed', request=yeu_cau(phuong))  # noqa: E731

    duong, dem_truoc = dat([vo()])
    r = duong.handle_request(yeu_cau('GET'))
    assert r.status_code == 200 and duong._that.so_lan == 2 and len(dem_truoc) == 1
    duong, _ = dat([httpx.RemoteProtocolError('Server disconnected', request=yeu_cau('HEAD'))])
    assert duong.handle_request(yeu_cau('HEAD')).status_code == 200 and duong._that.so_lan == 2

    for phuong, loi, kw in (('POST', vo('POST'), {'json': {}}),
                            ('GET', vo(), {'content': b'x'}),
                            ('GET', httpx.ConnectTimeout('chậm', request=yeu_cau('GET')), {}),
                            ('GET', httpx.ConnectError('từ chối', request=yeu_cau('GET')), {})):
        duong, _ = dat([loi])
        with pytest.raises(type(loi)):
            duong.handle_request(yeu_cau(phuong, **kw))
        assert duong._that.so_lan == 1, phuong

    duong, _ = dat([vo(), vo()])
    with pytest.raises(httpx.ReadError):
        duong.handle_request(yeu_cau('GET'))
    assert duong._that.so_lan == 2


def test_khong_urlopen_khong_dong_va_khong_requests_mot_lan_trong_tests():
    """Flake #1164 phần còn lại: chó canh trên chỉ khóa httpx — `urllib.request.urlopen(...).read()`
    không đóng rò socket tới khi GC thu (fd + TIME_WAIT phía khách, cùng họ cạn cổng 10048), và
    `requests.get/post` một lần tạo Session + kết nối mới mỗi lời gọi như httpx.get đã cấm. Quét
    toàn tests/: urlopen phải nằm trong `with` (đóng ngay), requests một lần bị cấm — gọi HTTP thật
    đi qua http_that.goi/httpx.Client có limits, giả lập thì vá Session.request như sẵn có."""
    sai = []
    for tep in TESTS.rglob('*.py'):
        if tep == Path(__file__):
            continue
        for so, dong in enumerate(tep.read_text('utf-8').splitlines(), 1):
            if 'urllib.request.urlopen(' in dong and 'with ' not in dong.split('urllib.request.urlopen(')[0]:
                sai.append(f'{tep.relative_to(TESTS)}:{so}: urlopen không trong with — rò socket')
            if re.search(r'(?<![\w.])requests\.(get|post|put|delete|patch|head|options|request)\(', dong):
                sai.append(f'{tep.relative_to(TESTS)}:{so}: requests một lần — dùng pool http_that.goi')
    assert not sai, 'socket thật trong tests phải đóng/pool dùng chung (flake #1164):\n' + '\n'.join(sai)
