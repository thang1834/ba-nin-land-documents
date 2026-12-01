"""Ảnh của lệnh tripod qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/tripod_anh.rs) đúng như máy chủ Python (routers/tripod.anh) — tuyến
ảnh đầu tiên chuyển theo cách so của docs/ke-hoach-rust.md GĐ5 mục *Tuyến ảnh*: lệnh của đơn đang mở ghi nguyên byte ảnh (so từng byte:
trả lời, mọi bảng, kho tệp), rộng / cao ảnh gốc đọc từ header — so siêu dữ liệu với Pillow trên ảnh thật do Pillow dựng (JPEG baseline /
progressive / xám / có EXIF, PNG RGB / RGBA / bảng màu / 16 bit / có pHYs). Ca phải nhường (ảnh giả Pillow không đọc được — Pillow trả
0 × 0 —, lệnh của hồ sơ Tiếp nhận) nằm trong chuỗi với mong = 'python'; ca lỗi (không phải JPEG / PNG, đơn đã đóng giữa chừng) báo
xong lệnh kèm câu lỗi như Python (máy tính nhận 502). Máy tính (lượt chờ Chụp) và điện thoại chạy song song như test_cua_rust_tiep_nhan."""

import io
import json
import re

import pytest
from PIL import Image
from sqlalchemy import text

from .test_cua_rust_ghi import _anh, _so_anh, _so_tra_loi
from .test_cua_rust_tiep_nhan import _cho_lenh_mo, _gieo_tn, _kho, _song_song, may  # noqa: F401 — may: fixture

pytestmark = pytest.mark.nhieu_ket_noi

TUYEN = {('POST', '/api/v1/tripod/lenh/{ten}/anh')}        # test_cua_rust_tiep_nhan.py: tuyến này phủ ở file này


def _luu(mau, co, dang, **kw):
    b = io.BytesIO()
    im = Image.new(mau, co, 'red' if mau in ('RGB', 'RGBA') else 7)
    if mau == 'P':
        im.putpalette([0, 0, 0, 255, 0, 0, 0, 255, 0])
    im.save(b, dang, **kw)
    return b.getvalue()


def _exif():
    ex = Image.Exif()
    ex[0x0112] = 6                      # xoay 90°: kích thước gốc vẫn là của header (Pillow chưa xoay theo EXIF)
    ex[0x010F] = 'Gia'
    return ex.tobytes()


ANH = {
    'jpeg': _luu('RGB', (64, 48), 'JPEG'),
    'jpeg_tien': _luu('RGB', (33, 17), 'JPEG', progressive=True, exif=_exif()),
    'jpeg_xam': _luu('L', (5, 300), 'JPEG', quality=50),
    'png': _luu('RGB', (20, 10), 'PNG'),
    'png_rgba': _luu('RGBA', (7, 9), 'PNG', dpi=(300, 300)),
    'png_bang_mau': _luu('P', (11, 3), 'PNG'),
    'png_16': _luu('I;16', (4, 6), 'PNG'),
    'gia': b'\xff\xd8\xff\xe0' + b'anh mat sau' * 50,     # Pillow không đọc được: 0 × 0 — bản Rust không đoán
    'gif': _luu('P', (3, 3), 'GIF'),
}

DON, HO_SO = 'don', 'ho_so'
# (tên, ảnh, trường kieu của form, đích Chụp, ai trả lời ảnh, đóng đơn sau khi điện thoại nhận lệnh)
CA = [
    ('jpeg', 'jpeg', 'anh', DON, 'rust', False),
    ('jpeg_tien', 'jpeg_tien', None, DON, 'rust', False),
    ('jpeg_xam', 'jpeg_xam', 'khac', DON, 'rust', False),
    ('png', 'png', 'khung', DON, 'rust', False),
    ('png_rgba', 'png_rgba', 'anh', DON, 'rust', False),
    ('png_bang_mau', 'png_bang_mau', 'anh', DON, 'rust', False),
    ('png_16', 'png_16', 'anh', DON, 'rust', False),
    ('gia', 'gia', 'anh', DON, 'python', False),
    ('gif_415', 'gif', 'anh', DON, 'rust', False),
    ('ho_so', 'jpeg', 'anh', HO_SO, 'python', False),
    ('don_da_dong', 'png', 'anh', DON, 'rust', True),
]


def _luot(m, kh):
    c = _gieo_tn(m)
    dt, mt = c['h']['nv'], c['h']['nv_web']
    duong = f'/api/v1/dia-ban/{c["db0"]}/tripod'
    ra = [kh.post(duong + '/bat', headers=dt, json={'rong': 4000, 'cao': 3000})]
    d = kh.post(f'/api/v1/dia-ban/{c["db0"]}/don-mo', headers=mt, json={}).json()['id']
    for ten, anh, kieu, dich, _, dong in CA:
        def dien_thoai():
            _cho_lenh_mo(m)
            r = kh.get(duong + '/lenh', headers=dt)
            if dong:
                with m.engine.begin() as kn:
                    kn.execute(text('UPDATE don_mo SET dong_luc = now() WHERE id = :d'), {'d': d})
            x = kh.post(f'/api/v1/tripod/lenh/{r.json()["lenh"]["id"]}/anh', headers=dt, files={'anh': (f'{ten}.bin', ANH[anh], 'image/jpeg')},
                        data={} if kieu is None else {'kieu': kieu})
            return r, x
        than = ({'kieu': 'don', 'don_mo_id': d, 'loai': 'sau' if len(ra) % 2 else 'truoc'} if dich == DON else
                {'kieu': 'ho_so', 'ho_so_id': c['h1'], 'loai': 'GCN'})
        chup, (lenh, gui) = _song_song(lambda: kh.post(duong + '/chup', headers=mt, json=than), dien_thoai)
        ra += [lenh, gui, chup]
    # op của trang hồ sơ nhận qua tripod = 'tripod-<id lệnh>' — id lệnh ngẫu nhiên mỗi lượt
    anh = json.loads(re.sub(r'tripod-[0-9a-f]{16}', 'tripod-LENH', json.dumps(_anh(m), ensure_ascii=False)))
    return ra, anh, _kho(m)


def test_anh_cua_lenh_tripod_trung_ban_python(may):  # noqa: F811
    ra_py, anh_py, kho_py = _luot(may, may.py)
    ra_rs, anh_rs, kho_rs = _luot(may, may.rs)
    lech = [f'{i}: {kq} — {a.text[:300]} / {b.text[:300]}' for i, (a, b) in enumerate(zip(ra_py, ra_rs))
            if (kq := _so_tra_loi(a, b, ('id', 'luc', 'san_sang', 'gio')))]      # gio của hồ sơ: giờ:phút lúc chạy (như GIO_HS)
    assert not lech, '\n'.join(lech)
    gui = {ten: ra_rs[2 + 3 * i] for i, (ten, *_) in enumerate(CA)}
    ai = {ten: r.headers.get('x-banin-cua', 'python') for ten, r in gui.items()}
    assert ai == {ten: mong for ten, _, _, _, mong, _ in CA}, ai
    ma = {ten: r.status_code for ten, r in gui.items()}
    assert ma == {**{ten: 200 for ten, *_ in CA}, 'gif_415': 415, 'don_da_dong': 409}, ma
    # rộng / cao là của header, chưa xoay theo EXIF; kieu chỉ giữ 'anh', còn lại 'khung'
    assert gui['jpeg_tien'].json()['anh_goc'] == {'rong': 33, 'cao': 17, 'kieu': 'khung', 'kb': len(ANH['jpeg_tien']) // 1024}
    assert gui['png_16'].json()['anh_goc']['rong'] == 4 and gui['gia'].json()['anh_goc']['rong'] == 0
    chup = {ten: ra_rs[3 + 3 * i] for i, (ten, *_) in enumerate(CA)}
    assert chup['jpeg'].status_code == 200 and chup['jpeg'].json()['anh_goc']['rong'] == 64
    assert (chup['gif_415'].status_code, chup['don_da_dong'].status_code) == (502, 502)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert kho_py == kho_rs and len(kho_rs) >= 7
