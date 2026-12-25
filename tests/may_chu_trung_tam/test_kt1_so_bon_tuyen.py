"""KT-1 (#1073) — bốn tuyến đọc còn giữ `so` so được nội dung ở chế độ `so` của cửa Rust, sẵn sàng tích
bằng chứng khớp trước khi Walter chốt mở từng tuyến (test này không bật tuyến Rust nào: Python vẫn trả
lời người dùng, bản Rust chỉ chạy kèm).

- `GET /api/v1/quan-tri/so-do`: số đo theo tiến trình/số sống không so nguyên văn — so hình dạng +
  `nguong_cham_ms` (rust/crates/may_chu/src/so.rs::lech_so_do).
- `GET /api/v1/quan-tri/truy-van-cham`: số `pg_stat_statements` trôi giữa hai lượt — so `bat`/`ly_do`, tập
  câu đã rút gọn, hình dạng + thứ tự sắp xếp trong từng bản (lech_truy_van_cham).
- `GET /api/v1/suc-khoe`: so nguyên văn.
- `GET /api/v1/su-kien?mot_lan=1`: luồng đóng ngay, so từng byte SSE; luồng mở vẫn Python và không đếm.

Bằng chứng là hàng `kt1_so_ngay` tăng `so_khop` (nguồn `kiem_soat` khi mang nhãn X-Banin-KT1 như
scripts/kt1_so.py --tao-luot), không tăng `so_lech`/`so_5xx`, nhật ký cửa không có dòng LỆCH cho bốn
tuyến. Bỏ qua khi chưa dựng nhị phân banin-may-chu (fixture `may` của test_cua_rust.py)."""

import time

import httpx
from sqlalchemy import text

from . import http_that, so_cua
from .test_cua_rust import _h, may  # noqa: F401 — fixture máy chủ Python + cửa Rust

# (tuyến đếm trong kt1_so_ngay, đường gọi) — đúng kế hoạch lượt kiểm soát của scripts/kt1_so.py.
BON_TUYEN = [
    ('GET /api/v1/suc-khoe', '/api/v1/suc-khoe'),
    ('GET /api/v1/quan-tri/so-do', '/api/v1/quan-tri/so-do'),
    ('GET /api/v1/quan-tri/truy-van-cham', '/api/v1/quan-tri/truy-van-cham?gioi_han=3'),
    ('GET /api/v1/su-kien', '/api/v1/su-kien?tu=999999999&mot_lan=1'),
]
NHAN = {'X-Banin-KT1': 'so-co-kiem-soat'}


def _dem(may):
    """{(tuyến, nguồn): (khớp, lệch, 5xx)} cộng mọi ngày của bốn tuyến."""
    with may.nha_may() as p:
        dong = p.execute(text(
            'SELECT tuyen, nguon, sum(so_khop), sum(so_lech), sum(so_5xx) FROM kt1_so_ngay '
            'WHERE tuyen = ANY(:ds) GROUP BY tuyen, nguon'), {'ds': [t for t, _ in BON_TUYEN]}).all()
    return {(t, n): (int(k), int(l), int(x)) for t, n, k, l, x in dong}


def _cho_dem(may, truoc, het_giay=15):
    """Chờ bộ đếm KT-1 tăng đủ một lượt khớp kiểm soát cho mỗi tuyến (so chạy nền sau khi Python trả lời)."""
    het = time.monotonic() + het_giay
    while True:
        sau = _dem(may)
        du = all(sau.get((t, 'kiem_soat'), (0, 0, 0))[0] >= truoc.get((t, 'kiem_soat'), (0, 0, 0))[0] + 1
                 for t, _ in BON_TUYEN)
        if du or time.monotonic() >= het:
            return sau
        time.sleep(0.1)


def test_bon_tuyen_so_noi_dung_o_che_do_so(may):
    cua = may.bat_cua(BANIN_CUA_TAT='so *')
    kh = httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60,
                      limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    truoc = _dem(may)
    with kh:
        for _tuyen, duong in BON_TUYEN:
            r = kh.get(duong, headers={**_h(may.nguoi['admin']), **NHAN})
            # Chế độ so: Python trả lời người dùng (không header cửa Rust), mã 200 như gọi thẳng Python.
            assert r.status_code == 200, (duong, r.text[:300])
            assert 'x-banin-cua' not in r.headers, duong
    sau = _cho_dem(may, truoc)
    for tuyen, _duong in BON_TUYEN:
        k_truoc = truoc.get((tuyen, 'kiem_soat'), (0, 0, 0))
        k_sau = sau.get((tuyen, 'kiem_soat'), (0, 0, 0))
        assert k_sau[0] >= k_truoc[0] + 1, (tuyen, truoc, sau)          # có lượt so khớp được đếm
        assert k_sau[1] == k_truoc[1] and k_sau[2] == k_truoc[2], (tuyen, truoc, sau)   # không lệch, không 5xx
    nk = cua.nhat_ky.read_text('utf-8')
    for tuyen, _duong in BON_TUYEN:
        assert f'LỆCH {tuyen}' not in nk, tuyen


def test_su_kien_luong_mo_o_che_do_so_van_python_khong_dem(may):
    """Luồng mở (không mot_lan) ở chế độ so: Python trả lời, cửa không chạy kèm nên không đếm lượt so —
    bằng chứng KT-1 của su-kien chỉ lấy từ lượt mot_lan có kiểm soát, không suy diễn từ luồng thật."""
    cua = may.bat_cua(BANIN_CUA_TAT='so *')
    truoc = _dem(may).get(('GET /api/v1/su-kien', 'kiem_soat'), (0, 0, 0))
    # Mở luồng rồi đóng ngay phía khách: chỉ cần thấy Python trả lời 200 (không header cửa Rust).
    with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=10, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh, \
            kh.stream('GET', '/api/v1/su-kien', headers={**_h(may.nguoi['admin']), **NHAN}) as r:
        assert r.status_code == 200 and 'x-banin-cua' not in r.headers
        assert r.headers['content-type'].startswith('text/event-stream')
    time.sleep(1.5)     # đủ cho một lượt so nền (nếu có) kết luận + đếm
    assert _dem(may).get(('GET /api/v1/su-kien', 'kiem_soat'), (0, 0, 0)) == truoc
    assert 'LỆCH GET /api/v1/su-kien' not in cua.nhat_ky.read_text('utf-8')
    assert http_that.goi('GET', cua.goc + '/api/v1/suc-khoe').status_code == 200   # cửa vẫn sống sau khi khách ngắt luồng
