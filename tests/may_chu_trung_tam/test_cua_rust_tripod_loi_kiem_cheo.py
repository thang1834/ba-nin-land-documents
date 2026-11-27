"""Kiểm chéo #749: POST /api/v1/tripod/lenh/{id}/loi qua cửa Rust (tuyen_ghi/tripod_loi.rs) đúng như routers/tripod.bao_loi.

Mỗi ca gieo lại CSDL + một dòng tripod với lệnh ở trạng thái riêng (của thiết bị khác, quá hạn, đã xong, lệnh JSON null / NULL…), gọi một
lần thẳng Python rồi một lần qua cửa, so mã, header, thân và ảnh chụp mọi bảng (kể cả khoa_lap — tuyến không dùng Idempotency-Key).
Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import pytest
from sqlalchemy import text

from .test_cua_rust_ghi import JSON, _anh, _gieo, _so_anh, _so_tra_loi
from .test_cua_rust_tiep_nhan import may  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

ID = 'abc0123456789def'


def _gieo_lenh(m, luc="clock_timestamp()", lenh="'{\"kieu\": \"don\", \"dich\": {\"don_mo_id\": 1, \"loai\": \"sau\"}, \"nhan\": \"x\"}'::jsonb",
               xong='false'):
    """CSDL gieo của test_cua_rust_ghi + máy tripod của (db0, nv) là thiết bị nv_web, đang có lệnh ID cho thiết bị đó."""
    c = _gieo(m)
    with m.engine.begin() as kn:
        kn.execute(text(f"""INSERT INTO tripod (dia_ban_id, nguoi_dung_id, thiet_bi_id, ten, thong_so, lan_cuoi, lenh_id, lenh_thiet_bi_id,
                                                lenh, lenh_luc, lenh_giao, lenh_xong, lenh_ket_qua, lenh_loi)
                            VALUES (:db, :nd, :tb, 'Máy web', '{{}}', clock_timestamp(), :id, :tb, {lenh}, {luc}, true, {xong},
                                    '{{"cu": 1}}', 'lỗi cũ')"""),
                   {'db': c['db0'], 'nd': c['id_nv'], 'tb': c['tb_nv_web'], 'id': ID})
    return c


DUONG = f'/api/v1/tripod/lenh/{ID}/loi'
# (tên, người gọi, kiểu lệnh gieo, đường, thân, mã mong, bên trả lời mong)
CA = [
    ('strip_unicode', 'nv_web', {}, DUONG, {'json': {'loi': '\x1c　 lỗi máy ảnh\t\xa0\x1f '}}, 200, 'rust'),
    ('khong_strip_180e_200b', 'nv_web', {}, DUONG, {'json': {'loi': '᠎ x ​'}}, 200, 'rust'),
    ('cat_200_ky_tu', 'nv_web', {}, DUONG, {'json': {'loi': ' ' + 'ắ' * 199 + '😀😀 đuôi'}}, 200, 'rust'),
    ('chi_khoang_trang', 'nv_web', {}, DUONG, {'json': {'loi': ' \n\x1d '}}, 200, 'rust'),
    ('thieu_loi', 'nv_web', {}, DUONG, {'json': {}}, 200, 'rust'),
    ('thua_truong', 'nv_web', {}, DUONG, {'json': {'loi': 'a', 'khac': [1, None]}}, 200, 'rust'),
    ('khoa_lap_sau_thang', 'nv_web', {}, DUONG, {'content': b'{"loi": 5, "loi": "sau"}', 'headers': JSON}, 200, 'rust'),
    ('co_idempotency_key', 'nv_web', {}, DUONG, {'json': {'loi': 'k'}, 'headers': {'Idempotency-Key': 'k-1'}}, 200, 'rust'),
    ('con_han_30_giay', 'nv_web', {'luc': "clock_timestamp() - interval '30 seconds'"}, DUONG, {'json': {'loi': 'x'}}, 200, 'rust'),
    ('ten_co_cham_gach', 'nv_web', {}, '/api/v1/tripod/lenh/a.b-c_D/loi', {'json': {'loi': 'x'}}, 409, 'rust'),
    ('thiet_bi_khac_cung_tai_khoan', 'nv', {}, DUONG, {'json': {'loi': 'x'}}, 409, 'rust'),
    ('tai_khoan_khac', 'admin', {}, DUONG, {'json': {'loi': 'x'}}, 409, 'rust'),
    ('qua_han_36_giay', 'nv_web', {'luc': "clock_timestamp() - interval '36 seconds'"}, DUONG, {'json': {'loi': 'x'}}, 409, 'rust'),
    ('da_xong', 'nv_web', {'xong': 'true'}, DUONG, {'json': {'loi': 'x'}}, 409, 'rust'),
    ('lenh_json_null', 'nv_web', {'lenh': "'null'::jsonb"}, DUONG, {'json': {'loi': 'x'}}, 409, 'rust'),
    ('lenh_sql_null', 'nv_web', {'lenh': 'NULL'}, DUONG, {'json': {'loi': 'x'}}, 409, 'rust'),
    ('loi_dung_sai', 'nv_web', {}, DUONG, {'json': {'loi': True}}, 422, 'rust'),
    ('loi_mang', 'nv_web', {}, DUONG, {'json': {'loi': ['x']}}, 422, 'rust'),
    ('loi_so_thuc', 'nv_web', {}, DUONG, {'json': {'loi': 1.5}}, 422, 'rust'),
    ('may_tho', 'tho', {}, DUONG, {'json': {'loi': 'x'}}, 403, 'rust'),
    ('tai_khoan_khoa', 'khoa', {}, DUONG, {'json': {'loi': 'x'}}, 403, 'rust'),
    # nhường Python
    ('than_mang', 'nv_web', {}, DUONG, {'json': ['x']}, 422, 'python'),
    ('than_rong', 'nv_web', {}, DUONG, {'content': b'', 'headers': JSON}, 422, 'python'),
    ('text_plain', 'nv_web', {}, DUONG, {'content': b'{"loi": "x"}', 'headers': {'Content-Type': 'text/plain'}}, 422, 'python'),
    ('json_hong_chua_dang_nhap', None, {}, DUONG, {'content': b'{"loi": ', 'headers': JSON}, 422, 'python'),
    ('id_co_phan_tram', 'nv_web', {}, '/api/v1/tripod/lenh/%C3%A1/loi', {'json': {'loi': 'x'}}, 409, 'python'),
]


@pytest.mark.parametrize('ten, ai, lenh, duong, kw, ma, ben', CA, ids=[x[0] for x in CA])
def test_bao_loi_nhu_python(may, ten, ai, lenh, duong, kw, ma, ben):  # noqa: F811
    ra, anh = [], []
    for kh in (may.py, may.rs):
        c = _gieo_lenh(may, **lenh)
        r = kh.post(duong, headers={**c['h'][ai], **kw.get('headers', {})}, **{k: v for k, v in kw.items() if k != 'headers'})
        ra.append(r)
        anh.append(_anh(may))
    a, b = ra
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
    assert not (kq := _so_anh(*anh)), kq[:20]
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (b.status_code, b.text[:300])
    if ma == 200:
        assert b.json() == {'ok': True} and b.content == b'{"ok":true}'
        dong = [d for d in anh[1]['tripod']]
        assert len(dong) == 1 and dong[0]['lenh_xong'] == 'true' and dong[0]['lenh_ket_qua'] is None
        assert dong[0]['lenh_loi'].startswith('Điện thoại tripod không chụp được: ')
        assert anh[1]['khoa_lap'] == []


def test_bao_loi_noi_dung_cau(may):  # noqa: F811
    """Câu lỗi lưu trong lệnh: strip của Python (cả \\x1c–\\x1f), 200 ký tự, rỗng → 'không rõ lý do' — đọc lại bảng sau bản Rust."""
    for loi, mong in (('\x1c　 lỗi máy ảnh\t\xa0\x1f ', 'lỗi máy ảnh'), (' \n\x1d ', 'không rõ lý do'),
                      ('᠎ x ​', '᠎ x ​'), (' ' + 'ắ' * 199 + '😀😀', 'ắ' * 199 + '😀')):
        c = _gieo_lenh(may)
        r = may.rs.post(DUONG, headers=c['h']['nv_web'], json={'loi': loi})
        assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust')
        with may.engine.connect() as kn:
            assert kn.execute(text('SELECT lenh_loi FROM tripod')).scalar() == 'Điện thoại tripod không chụp được: ' + mong
