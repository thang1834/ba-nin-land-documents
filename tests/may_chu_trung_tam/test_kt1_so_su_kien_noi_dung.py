"""KT-1 (#1073) — so NỘI DUNG SSE của `GET /api/v1/su-kien` ở chế độ `so` bằng dữ liệu tổng hợp.

PR #1397 đã xây cách so (`mot_lan=1|true`: bản Rust chạy kèm chỉ đọc, so từng byte, đếm `kt1_so_ngay`) nhưng
test KT-1 của nó (`test_kt1_so_bon_tuyen.py`) chỉ gọi `tu=999999999&mot_lan=1` — thân rỗng, nên bằng chứng
khớp ở chế độ `so` chưa từng đi qua một khung sự kiện thật nào; nội dung sự kiện mới chỉ được so ở chế độ
`rust` (`test_cua_rust_su_kien.py`). File này lấp phần thiếu: gieo sự kiện tổng hợp (chung / địa bàn có quyền /
địa bàn không quyền, `du_lieu` JSONB viết lạ, 450 sự kiện qua trang đọc 200) rồi gọi `mot_lan` qua cửa `so *`
— Python vẫn trả lời người dùng, thân SSE phải đủ khung đúng thứ tự/quyền và trùng nguyên văn kỳ vọng
`json.dumps(..., ensure_ascii=False)`, bộ đếm `kt1_so_ngay` tăng đúng số lượt ở nguồn `kiem_soat` với
0 lệch / 0 lỗi 5xx, nhật ký cửa không có dòng LỆCH. Ca lỗi mở luồng (401/403) ở chế độ `so` cũng phải được
so và đếm khớp. Không bật tuyến Rust nào; bỏ qua khi chưa dựng nhị phân banin-may-chu (fixture `may`)."""

import json
import time

import httpx
from sqlalchemy import text

from . import so_cua
from .test_cua_rust import _h, may  # noqa: F401 — fixture máy chủ Python + cửa Rust

SK = '/api/v1/su-kien'
TUYEN = 'GET /api/v1/su-kien'
NHAN = {'X-Banin-KT1': 'so-co-kiem-soat'}
# Giá trị JSONB viết lạ (số 1.10, 1e2, -0, chữ điều khiển, khóa có dấu nháy, số nguyên lớn) — json.dumps của
# Python viết lại; khung SSE ở cả hai bản phải trùng từng byte (cùng bộ giá trị với test_cua_rust_su_kien.py).
DU_LIEU = ['{"a": 1.10, "b": [1e2, -0, "x\\u0001é\\n"], "c": null, "d\\"": {"z": 0.000001, "y": 1e-7, "x": 12345678901234567890}}',
           'null', None, '[]', '"chữ"', '{"viec": {"id": 5, "tham_so": {}, "qua_han": false, "giay": 3.0}}']


def _dem(may):
    """(khớp, lệch, 5xx) cộng mọi ngày của su-kien ở nguồn kiem_soat."""
    with may.nha_may() as p:
        dong = p.execute(text(
            "SELECT coalesce(sum(so_khop), 0), coalesce(sum(so_lech), 0), coalesce(sum(so_5xx), 0) "
            "FROM kt1_so_ngay WHERE tuyen = :t AND nguon = 'kiem_soat'"), {'t': TUYEN}).one()
    return tuple(int(x) for x in dong)


def _cho_dem(may, truoc, them, het_giay=20):
    """Chờ bộ đếm tăng đủ `them` lượt khớp (so chạy nền sau khi Python trả lời)."""
    het = time.monotonic() + het_giay
    while True:
        sau = _dem(may)
        if sau[0] >= truoc[0] + them or time.monotonic() >= het:
            return sau
        time.sleep(0.1)


def _gieo(may):
    """Gieo sự kiện tổng hợp một lần cho cả module → (con trỏ trước khi gieo, [địa bàn], [hàng sự kiện đã gieo]).

    Nhân viên `nv` có quyền địa bàn đầu (xem) nhưng không có quyền địa bàn thứ hai (fixture test_cua_rust.py);
    18 sự kiện đầu phủ chung/có quyền/không quyền × 6 dạng du_lieu, thêm 450 sự kiện địa bàn có quyền để
    lượt mot_lan phải đọc qua trang 200."""
    if getattr(may, 'kt1_sse', None) is not None:
        return may.kt1_sse
    with may.nha_may.begin() as p:
        db = [r[0] for r in p.execute(text('SELECT id FROM dia_ban ORDER BY id LIMIT 2')).all()]
        con_tro = p.execute(text('SELECT coalesce(max(id), 0) FROM su_kien')).scalar()
        for i, dl in enumerate(DU_LIEU):
            for dia_ban in (None, db[0], db[1]):
                p.execute(text('INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) '
                               'VALUES (:d, :l, :o, :i, CAST(:j AS jsonb))'),
                          {'d': dia_ban, 'l': ('them', 'sua', 'xoa')[i % 3], 'o': 'thu "lạ"\t',
                           'i': None if i == 2 else f'{i}\n"', 'j': dl})
        p.execute(text("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) "
                       "SELECT :d, 'sua', 'viec', g::text, jsonb_build_object('so', g, 'thuc', g / 7.0) "
                       'FROM generate_series(1, 450) g'), {'d': db[0]})
        hang = p.execute(text('SELECT id, loai, doi_tuong, doi_tuong_id, dia_ban_id, du_lieu FROM su_kien '
                              'WHERE id > :c ORDER BY id'), {'c': con_tro}).all()
    may.kt1_sse = (con_tro, db, hang)
    return may.kt1_sse


def _khung(hang):
    """Khung SSE kỳ vọng của một hàng sự kiện, đúng routers/su_kien._frame của bản Python."""
    id_, loai, doi_tuong, doi_tuong_id, dia_ban_id, du_lieu = hang
    payload = {'doi_tuong': doi_tuong, 'doi_tuong_id': doi_tuong_id, 'dia_ban_id': dia_ban_id, 'du_lieu': du_lieu}
    return f'id: {id_}\nevent: {loai}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n'


def test_so_mot_lan_noi_dung_tong_hop_dem_khop(may):
    con_tro, db, hang = _gieo(may)
    assert len(hang) == 468
    cua = may.bat_cua(BANIN_CUA_TAT='so *')
    kh = httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60,
                      limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    truoc = _dem(may)
    with kh:
        # Quản trị viên thấy mọi sự kiện; nhân viên chỉ sự kiện chung + địa bàn có quyền (không thấy db[1]).
        r_admin = kh.get(f'{SK}?tu={con_tro}&mot_lan=1', headers={**_h(may.nguoi['admin']), **NHAN})
        r_nv = kh.get(f'{SK}?tu={con_tro}&mot_lan=1', headers={**_h(may.nguoi['nv']), **NHAN})
        # Nối lại bằng Last-Event-ID: chỉ phần sau con trỏ, vẫn so nội dung.
        moc = hang[460][0]
        r_noi = kh.get(f'{SK}?mot_lan=1', headers={**_h(may.nguoi['admin']), **NHAN, 'Last-Event-ID': str(moc)})
        # Con trỏ tu giữa chừng + mot_lan=true, nhân viên: phần còn lại vẫn lọc theo quyền địa bàn.
        moc_nv = hang[10][0]
        r_nv_tu = kh.get(f'{SK}?tu={moc_nv}&mot_lan=true', headers={**_h(may.nguoi['nv']), **NHAN})
    for r in (r_admin, r_nv, r_noi, r_nv_tu):
        # Chế độ so: Python trả lời người dùng (không header cửa Rust), luồng đóng ngay.
        assert r.status_code == 200, r.text[:300]
        assert 'x-banin-cua' not in r.headers
        assert r.headers['content-type'].startswith('text/event-stream')
    assert r_admin.text == ''.join(_khung(h) for h in hang)
    assert r_nv.text == ''.join(_khung(h) for h in hang if h[4] is None or h[4] == db[0])
    assert r_noi.text == ''.join(_khung(h) for h in hang if h[0] > moc)
    assert r_nv_tu.text == ''.join(_khung(h) for h in hang if h[0] > moc_nv and (h[4] is None or h[4] == db[0]))
    sau = _cho_dem(may, truoc, them=4)
    assert sau[0] >= truoc[0] + 4, (truoc, sau)                       # 4 lượt so nội dung được đếm khớp
    assert sau[1] == truoc[1] and sau[2] == truoc[2], (truoc, sau)    # không lệch, không 5xx
    assert f'LỆCH {TUYEN}' not in cua.nhat_ky.read_text('utf-8')


def test_so_mot_lan_loi_mo_luong_dem_khop(may):
    """Lỗi mở luồng ở chế độ so (không phiên 401, người bị khóa / khóa máy thợ 403) cũng so nguyên văn và
    đếm khớp — gate KT-1 không chỉ dựa vào lượt 200 thân rỗng."""
    cua = may.bat_cua(BANIN_CUA_TAT='so *')
    kh = httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60,
                      limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    truoc = _dem(may)
    ca = [(None, 401), ('khoa', 403), ('tho', 403)]
    with kh:
        for ten, ma in ca:
            dau = {**NHAN} if ten is None else {**_h(may.nguoi[ten]), **NHAN}
            r = kh.get(f'{SK}?tu=0&mot_lan=1', headers=dau)
            assert r.status_code == ma, (ten, r.status_code, r.text[:300])
            assert 'x-banin-cua' not in r.headers, ten                 # Python trả lời, Rust chỉ chạy kèm
    sau = _cho_dem(may, truoc, them=len(ca))
    assert sau[0] >= truoc[0] + len(ca), (truoc, sau)
    assert sau[1] == truoc[1] and sau[2] == truoc[2], (truoc, sau)
    assert f'LỆCH {TUYEN}' not in cua.nhat_ky.read_text('utf-8')
