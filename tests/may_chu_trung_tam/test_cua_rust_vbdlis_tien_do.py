"""Tiến độ VBDLIS qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/vbdlis_tien_do.rs) trùng máy chủ Python — cùng cách so
với test_cua_rust_ghi.py: chạy lần lượt Python rồi cửa (bật đích danh ba tuyến) trên cùng CSDL thử, so trả lời và ảnh
chụp mọi bảng. Dữ liệu giả: số TB / số biên nhận / trạng thái / giờ, không tên, không CCCD.

Ba tuyến nằm trong CHI_DICH_DANH: `rust ghi *` / `so *` của production không tự bật (test riêng ở cuối file)."""

import re
from datetime import datetime, timezone

import httpx

from trung_tam import mo_hinh as M

from . import so_cua
from .test_cua_rust_ghi import B, _anh, _dien, _gieo, _so_anh, _so_tra_loi, may, sessionmaker_  # noqa: F401 — fixture dùng chung

GIO = '2026-12-20T08:00:00+07:00'
GIO_MOI = '2026-12-20T09:00:00+07:00'
GIO_CU = '2026-12-20T07:00:00+07:00'
DUONG = '/api/v1/dia-ban/{db0}/vbdlis/tien-do'
JSON = {'Content-Type': 'application/json'}

#: tuyến của cửa mà chuỗi này phủ (test_cua_rust_ghi bỏ qua khi kiểm "mọi tuyến đã được bản Rust làm").
TUYEN = {('POST', '/api/v1/dia-ban/{id}/vbdlis/tien-do'), ('GET', '/api/v1/dia-ban/{id}/vbdlis/tien-do'),
         ('GET', '/api/v1/dia-ban/{id}/vbdlis/tien-do/xuat')}

CONG_TAC = '\n'.join(f'rust {pt} /api/v1/dia-ban/{{id}}/vbdlis/tien-do{duoi}'
                     for pt, duoi in (('POST', ''), ('GET', ''), ('GET', '/xuat')))


def _ban(tb, trang_thai='chua', luc=GIO, **kw):
    return {'tb': tb, 'trang_thai': trang_thai, 'cap_nhat_luc': luc, **kw}


BUOC = [
    # --- đẩy + xem
    B('day', 'nv', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [
        _ban('10', 'xong', gio_tiep_nhan=GIO, gio_tra=GIO_MOI, so_bien_nhan='KH2959.07519.1.2'),
        _ban('2', 'tn', gio_tiep_nhan=GIO),
        _ban('3', 'hoan'),
    ]}),
    B('xem', 'admin', 'GET', DUONG + '?dot=dot-1'),
    B('xem_loc', 'xem', 'GET', DUONG + '?dot=dot-1&trang_thai=tn'),
    B('xem_dot_khac', 'admin', 'GET', DUONG + '?dot=dot-khac'),
    B('xem_dot_rong', 'admin', 'GET', DUONG + '?dot='),                    # tuyến xem không khuôn mã đợt
    B('xem_dot_chu_tu_do', 'admin', 'GET', DUONG + '?dot=%C4%90%E1%BB%A3t%20x'),
    # --- chỉ bản mới hơn mới đè
    B('day_lai_cung_file', 'nv', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [
        _ban('10', 'xong', gio_tiep_nhan=GIO, gio_tra=GIO_MOI, so_bien_nhan='KH2959.07519.1.2'),
        _ban('2', 'tn', gio_tiep_nhan=GIO), _ban('3', 'hoan')]}),
    B('day_cu_hon', 'nv', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [_ban('10', 'chua', GIO_CU)]}),
    B('day_moi_hon', 'nv', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [_ban('10', 'hoan', GIO_MOI)]}),
    B('day_trung_trong_lo', 'nv', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [
        _ban('2', 'chua', GIO), _ban('2', 'tn', GIO_MOI, gio_nhap_don=GIO_MOI)]}),
    B('xem_sau_de', 'admin', 'GET', DUONG + '?dot=dot-1'),
    # --- trần 500 TB/lần
    B('day_500', 'nv', 'POST', DUONG, json={'dot': 'dot-lon', 'ban_ghi': [_ban(str(1000 + i)) for i in range(500)]}),
    B('xem_500', 'admin', 'GET', DUONG + '?dot=dot-lon&trang_thai=chua'),
    B('day_501', 'nv', 'POST', DUONG, json={'dot': 'dot-lon', 'ban_ghi': [_ban(str(i)) for i in range(501)]}),
    # --- trường lạ / đầu vào sai: 422, không ghi gì
    B('day_truong_la', 'nv', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [
        _ban('1', ho_ten='Người Thử', cccd='001234567890', ly_do_tam_hoan='chữ tự do', can_xem=True)]}),
    B('day_la_tang_ngoai', 'nv', 'POST', DUONG, json={'dot': 'dot-1', 'la': 1, 'ban_ghi': [_ban('1')]}),
    B('day_dot_chu_tu_do', 'nv', 'POST', DUONG, json={'dot': 'Đợt của Người Thử', 'ban_ghi': [_ban('1')]}),
    B('day_sai_nhieu_truong', 'nv', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [
        {'tb': 'TB1', 'trang_thai': 'xongg', 'cap_nhat_luc': '2026-12-20T08:00:00'}]}),
    B('day_rong', 'nv', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': []}),
    B('day_thieu_dot', 'nv', 'POST', DUONG, json={'ban_ghi': [1]}),
    B('day_json_hong', 'nv', 'POST', DUONG, 'python', content=b'{"dot": ', headers=JSON),
    # dạng giờ pydantic tự đổi kiểu: cửa nhường Python, kết quả vẫn đúng một lần ghi
    B('day_gio_epoch', 'nv', 'POST', DUONG, 'python',
      json={'dot': 'dot-1', 'ban_ghi': [{'tb': '42', 'trang_thai': 'tn', 'cap_nhat_luc': 1797753600}]}),
    # --- quyền / địa bàn không có
    B('day_chua_dang_nhap', None, 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [_ban('1')]}),
    B('day_chi_xem', 'xem', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [_ban('1')]}),
    B('day_khong_quyen', 'nv2', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [_ban('1')]}),
    B('day_tho', 'tho', 'POST', DUONG, json={'dot': 'dot-1', 'ban_ghi': [_ban('1')]}),
    B('day_khong_dia_ban', 'admin', 'POST', '/api/v1/dia-ban/999999/vbdlis/tien-do',
      json={'dot': 'dot-1', 'ban_ghi': [_ban('1')]}),
    B('xem_chua_dang_nhap', None, 'GET', DUONG + '?dot=dot-1'),
    B('xem_khong_quyen', 'nv2', 'GET', DUONG + '?dot=dot-1'),
    B('xem_khong_dia_ban', 'admin', 'GET', '/api/v1/dia-ban/999999/vbdlis/tien-do?dot=dot-1'),
    B('xem_thieu_dot', 'admin', 'GET', DUONG),
    B('xem_trang_thai_sai', 'admin', 'GET', DUONG + '?dot=dot-1&trang_thai=xongg'),
    # --- xuất CSV
    B('xuat', 'admin', 'GET', DUONG + '/xuat?dot=dot-1'),
    B('xuat_loc', 'xem', 'GET', DUONG + '/xuat?dot=dot-1&trang_thai=tn'),
    B('xuat_dot_trong', 'admin', 'GET', DUONG + '/xuat?dot=dot-trong'),
    B('xuat_du_lieu_ban', 'admin', 'GET', DUONG + '/xuat?dot=dot-ban'),
    B('xuat_chua_dang_nhap', None, 'GET', DUONG + '/xuat?dot=dot-1'),
    B('xuat_khong_quyen', 'nv2', 'GET', DUONG + '/xuat?dot=dot-1'),
    B('xuat_khong_dia_ban', 'admin', 'GET', '/api/v1/dia-ban/999999/vbdlis/tien-do/xuat?dot=dot-1'),
    B('xuat_dot_sai', 'admin', 'GET', DUONG + '/xuat?dot=..%2Fdot-1'),
    B('xuat_dot_rong', 'admin', 'GET', DUONG + '/xuat?dot='),
    B('xuat_thieu_dot', 'admin', 'GET', DUONG + '/xuat?trang_thai=xong'),
    B('xuat_trang_thai_sai', 'admin', 'GET', DUONG + '/xuat?dot=dot-1&trang_thai=xongg'),
]


def _gieo_vbdlis(m):
    c = _gieo(m)
    with sessionmaker_(m) as p:
        # dữ liệu bẩn lọt thẳng vào CSDL (bỏ qua khuôn POST): CSV phải quote + trung hòa công thức như bản Python
        p.add(M.VbdlisProgress(dia_ban_id=c['db0'], dot='dot-ban', tb='7', so_bien_nhan='=1+1,"Người Thử"\ndòng hai',
                             trang_thai='hoan', cap_nhat_luc=datetime(2026, 12, 20, 8, tzinfo=timezone.utc),
                             nguon='extension'))
        p.commit()
    return c


def _chay(m, kh):
    c = _gieo_vbdlis(m)
    ra = []
    for b in BUOC:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw))
    return ra, _anh(m)


TEN_FILE_GIO = re.compile(r'_\d{4}-\d{2}-\d{2}_\d{4}\.csv')


def _so_csv(a, b):
    """CSV so từng byte + header; chỉ giờ trong tên file (hai lượt có thể qua ranh giới phút) là chuẩn hóa."""
    lech = [f'mã {a.status_code} / {b.status_code}'] if a.status_code != b.status_code else []
    h = [{k: TEN_FILE_GIO.sub('_GIỜ.csv', v) for k, v in t.headers.multi_items() if k not in so_cua.BO_HEADER}
         for t in (a, b)]
    lech += [f'header {k}: {h[0].get(k)!r} / {h[1].get(k)!r}' for k in sorted(set(h[0]) | set(h[1])) if h[0].get(k) != h[1].get(k)]
    if a.content != b.content:
        lech.append('thân CSV khác byte')
    return lech


def test_chuoi_vbdlis_tien_do_trung_ban_python(may):
    cua = may.bat_cua(BANIN_CUA_TAT=CONG_TAC)
    with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60,
                      limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as rs:
        ra_py, anh_py = _chay(may, may.py)
        ra_rs, anh_rs = _chay(may, rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        la_csv = a.headers.get('content-type', '').startswith('text/csv')
        kq = _so_csv(a, r) if la_csv else _so_tra_loi(a, r, b['bo'])
        if kq:
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    j = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    assert j['day'].json()['ghi'] == 3 and j['day_lai_cung_file'].json()['bo_qua'] == 3
    assert j['day_cu_hon'].json() == {'ok': True, 'dia_ban_id': j['day'].json()['dia_ban_id'], 'dot': 'dot-1',
                                      'ghi': 0, 'bo_qua': 1}
    assert j['day_500'].json()['ghi'] == 500 and j['day_501'].status_code == 422
    xem = j['xem_sau_de'].json()
    assert [x['tb'] for x in xem['ban_ghi']] == ['2', '3', '10']
    assert xem['dem'] == {'chua': 0, 'tn': 1, 'xong': 0, 'hoan': 2}
    xong = [x for x in j['xem'].json()['ban_ghi'] if x['tb'] == '10'][0]
    assert xong['gio_tra'].startswith('2026-12-20T09:00:00') and xong['nguon'] == 'extension'
    assert j['xuat'].content.startswith(b'\xef\xbb\xbf') and b'\r\n' in j['xuat'].content
    assert re.fullmatch(r'attachment; filename="(vbdlis-tien-do-dot-1_\d{4}-\d{2}-\d{2}_\d{4}\.csv)"; filename\*=UTF-8\'\'\1',
                        j['xuat'].headers['content-disposition'])
    than_csv = j['xuat_du_lieu_ban'].content.decode('utf-8-sig')
    for cam in ('ho_ten', 'cccd', 'dia_chi', 'ly_do_tam_hoan', 'can_xem'):
        assert cam not in than_csv
    da_lam = {(b['pt'], re.sub(r'\{db0\}', '{id}', b['duong'].split('?')[0]))
              for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    assert TUYEN <= da_lam, TUYEN - da_lam


def test_cong_tac_chung_khong_tu_bat_vbdlis_tien_do(may):
    """`rust ghi *` (cửa của fixture may) và `so *` đều giữ ba tuyến ở Python — chỉ dòng đích danh mới bật."""
    c = _gieo_vbdlis(may)
    duong = f'/api/v1/dia-ban/{c["db0"]}/vbdlis/tien-do'
    than = {'dot': 'dot-1', 'ban_ghi': [_ban('1')]}
    r = may.rs.post(duong, headers=c['h']['nv'], json=than)
    assert r.status_code == 200 and 'x-banin-cua' not in r.headers
    r = may.rs.get(duong, headers=c['h']['nv'], params={'dot': 'dot-1'})
    assert r.status_code == 200 and 'x-banin-cua' not in r.headers
    cua = may.bat_cua(BANIN_CUA_TAT='so *\nrust ghi *')
    with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
        r = kh.get(duong + '/xuat', headers=c['h']['nv'], params={'dot': 'dot-1'})
        assert r.status_code == 200 and 'x-banin-cua' not in r.headers
