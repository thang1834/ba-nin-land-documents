"""Kiểm chéo tuyến ghi Tiếp nhận / đơn đang mở / tripod của cửa Rust (PR #674): các nhánh và đầu vào lạ mà chuỗi của
test_cua_rust_tiep_nhan.py chưa đi qua — quyền (404 trước 403, hồ sơ / đơn của người khác), multipart hỏng khi chưa đăng nhập, chữ có khoảng
trắng Unicode / NFD, Idempotency-Key lạ, khóa lạc quan, hai người cùng ghi một hồ sơ, lượt hỏi lệnh tripod hết giờ và máy tính ngắt giữa
lượt chờ ảnh.

Khác cách của file kia: mỗi kịch bản gieo lại dữ liệu, chạy một nhóm yêu cầu nhỏ qua Python rồi qua cửa, so trả lời (cả từng byte: thân
của cửa phải là JSON gọn như JSONResponse), ảnh chụp mọi bảng và kho tệp. Bỏ qua khi chưa dựng nhị phân banin-may-chu."""

import json
import socket
import threading
import time
import unicodedata

import pytest
from sqlalchemy import text

from .test_cua_rust_ghi import _anh, _dien, _so_anh, _so_tra_loi
from .test_cua_rust_tiep_nhan import JPEG, _gieo_tn, _kho, may  # noqa: F401 — may: fixture dùng chung

HS = '/api/v1/tiep-nhan'
TN_ = '/api/v1/dia-ban/{db0}/tiep-nhan'
DM = '/api/v1/don-mo'
TP = '/api/v1/dia-ban/{db0}/tripod'
GIO_HS = ('gio', 'dang_nhan')
THON_NFD = unicodedata.normalize('NFD', 'Thôn Đông')


def Y(ten, ai, pt, duong, mong='rust', khoa=None, bo=(), jsonb=False, **kw):
    """jsonb: thân có cột JSONB chép nguyên văn (mang khoảng trắng của PostgreSQL — lệ đã chấp nhận ở test_cua_rust.py) — không so gọn."""
    return {'ten': ten, 'ai': ai, 'pt': pt, 'duong': duong, 'mong': mong, 'khoa': khoa, 'bo': bo, 'jsonb': jsonb, 'kw': kw}


def _gon(r):
    """Thân là JSON viết gọn như JSONResponse của FastAPI (không khoảng trắng, chữ không thoát)."""
    try:
        v = r.json()
    except ValueError:
        return True
    return r.content == json.dumps(v, ensure_ascii=False, separators=(',', ':')).encode()


def _chay(m, kh, cac, truoc=None):
    c = _gieo_tn(m)
    if truoc:
        truoc(m, c)
    ra = []
    for y in cac:
        dau = {**c['h'][y['ai']], **y['kw'].get('headers', {})}
        if y['khoa'] is not None:
            dau['Idempotency-Key'] = y['khoa']
        kw = {k: _dien(v, c) for k, v in y['kw'].items() if k not in ('headers', 'files')}
        if 'files' in y['kw']:
            kw['files'] = y['kw']['files']
        ra.append(kh.request(y['pt'], _dien(y['duong'], c), headers=dau, **kw))
    return ra, _anh(m), _kho(m)


def _so(m, cac, truoc=None):
    ra_py, anh_py, kho_py = _chay(m, m.py, cac, truoc)
    ra_rs, anh_rs, kho_rs = _chay(m, m.rs, cac, truoc)
    lech = []
    for y, a, b in zip(cac, ra_py, ra_rs):
        if kq := _so_tra_loi(a, b, y['bo']):
            lech.append(f'{y["ten"]}: {", ".join(kq[:6])} | py {a.text[:200]} | rs {b.text[:200]}')
        ai = b.headers.get('x-banin-cua', 'python')
        if ai != y['mong']:
            lech.append(f'{y["ten"]}: {ai} trả lời, mong {y["mong"]}')
        if _gon(a) and not _gon(b) and not y['jsonb']:
            lech.append(f'{y["ten"]}: thân của cửa không gọn từng byte như Python')
    lech += _so_anh(anh_py, anh_rs)[:20]
    if kho_py != kho_rs:
        lech.append('kho tệp lệch')
    assert not lech, '\n'.join(lech)
    return ra_rs


# ------------------------------------------------------------------------------------------------------------ Tiếp nhận
QUYEN = [
    # quản trị viên sửa hồ sơ của nhân viên: được, trả lời kèm nguoi_lam
    Y('ma_admin_ho_so_nv', 'admin', 'PUT', HS + '/{h1}/ma', bo=GIO_HS, json={'ma': 'AF 9'}),
    Y('sua_rev_cu_admin', 'admin', 'POST', HS + '/{h1}/trang/{h1_t0}/sua', json={'viec': 'xuong', 'rev': 999}),
    # không có quyền ở địa bàn → 403 trước "của người khác"; hồ sơ không có → 404 trước 403
    Y('xoa_trang_nv2', 'nv2', 'DELETE', HS + '/{h1}/trang/{h1_t0}'),
    Y('xoa_trang_xem', 'xem', 'DELETE', HS + '/{h1}/trang/{h1_t0}'),
    Y('xoa_trang_khong_co_nv2', 'nv2', 'DELETE', HS + '/999999/trang/1'),
    Y('xoa_trang_cua_hs_khac', 'nv', 'DELETE', HS + '/{h1}/trang/{h2_t0}'),
    Y('huy_nguoi_khac', 'nv', 'DELETE', HS + '/{h5}'),
    Y('huy_nv2', 'nv2', 'DELETE', HS + '/{h1}'),
    Y('gt_tu_nv2', 'nv2', 'POST', HS + '/{h11}/gt-tu/{h10}', json={}),
    Y('gt_tu_nguoi_khac', 'nv', 'POST', HS + '/{h5}/gt-tu/{h10}', json={}),
    Y('doi_nhom_xem', 'xem', 'POST', HS + '/{h2}/doi-nhom', json={}),
    Y('thon_khong_co_xem', 'xem', 'PUT', HS + '/999999/thon', json={'thon': 'Alpha'}),
    Y('tao_xem_dia_ban_chi_xem', 'nv', 'POST', '/api/v1/dia-ban/{db1}/tiep-nhan', json={'thon': 'Alpha'}),
    *[Y(f'chua_dang_nhap_{i}', None, pt, d, **kw) for i, (pt, d, kw) in enumerate((
        ('POST', TN_, {'json': {'thon': 'Alpha'}}), ('PUT', HS + '/{h1}/ma', {'json': {'ma': 'A1'}}),
        ('DELETE', HS + '/{h1}/trang/{h1_t0}', {}), ('DELETE', HS + '/{h1}', {}),
        ('POST', HS + '/{h7}/gt-tu/{h10}', {'json': {}}), ('POST', HS + '/{h1}/trang/{h1_t0}/xoay', {'json': {'do': 90}})))],
    Y('chua_dang_nhap_json_hong', None, 'PUT', HS + '/{h1}/ma', 'python', content=b'{"ma": ',
      headers={'Content-Type': 'application/json'}),
]

LA = [
    # Python str.split(): \x1c–\x1f, NBSP, U+3000 là khoảng trắng
    Y('tao_thon_x1c', 'nv', 'POST', TN_, bo=GIO_HS, json={'thon': '\x1cAlpha\x1f'}),
    Y('tao_thon_nbsp', 'nv', 'POST', TN_, bo=GIO_HS, json={'thon': ' Beta　'}),
    Y('tao_thon_nfd', 'nv', 'POST', TN_, json={'thon': THON_NFD}),
    Y('tao_thon_chi_trang', 'nv', 'POST', TN_, json={'thon': '   '}),
    Y('tao_thon_201', 'nv', 'POST', TN_, json={'thon': 'ấ' * 201}),
    Y('tao_thon_200', 'nv', 'POST', TN_, json={'thon': 'ấ' * 200}),
    Y('tao_thon_so', 'nv', 'POST', TN_, json={'thon': 5}),
    Y('tao_thon_null_thua', 'nv', 'POST', TN_, json={'thon': None, 'x': [1, {'y': 2}]}),
    Y('tao_mang', 'nv', 'POST', TN_, 'python', json=['Alpha']),
    Y('tao_khoa_dai', 'nv', 'POST', TN_, khoa='k' * 101, json={'thon': 'Alpha'}),
    Y('tao_khoa_trong', 'nv', 'POST', TN_, khoa='', json={'thon': 'Alpha'}),
    Y('ma_khoa_1', 'nv', 'PUT', HS + '/{h1}/ma', khoa='k-dung-lai', json={'ma': 'AG 1'}),
    Y('ma_khoa_than_khac', 'nv', 'PUT', HS + '/{h1}/ma', khoa='k-dung-lai', json={'ma': 'AG 2'}),
    Y('thon_khoa_tuyen_khac', 'nv', 'PUT', HS + '/{h1}/thon', khoa='k-dung-lai', json={'ma': 'AG 1'}),
    Y('ma_nfd', 'nv', 'PUT', HS + '/{h10}/ma', json={'ma': unicodedata.normalize('NFD', 'Đ 12 ấ')}),
    Y('ma_khong_so', 'nv', 'PUT', HS + '/{h10}/ma', json={'ma': 'ABC'}),
    Y('ma_61', 'nv', 'PUT', HS + '/{h10}/ma', json={'ma': '1' * 61}),
    Y('ma_gach_duoi', 'nv', 'PUT', HS + '/{h10}/ma', json={'ma': '_sa 1'}),
    Y('ma_rev_dung', 'nv', 'PUT', HS + '/{h11}/ma', json={'ma': 'AH 7', 'rev': 1, 'boi': 'tay'}),
    Y('ma_rev_lon', 'nv', 'PUT', HS + '/{h11}/ma', 'python', json={'ma': 'AH 7', 'rev': 10 ** 20}),
    Y('xoay_450', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', json={'do': 450}),
    Y('xoay_thuc', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', 'python', json={'do': 90.0}),
    Y('xoay_rev_null', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', json={'do': 180, 'rev': None}),
    Y('xoay_180_lai', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', json={'do': 180}),
    Y('sua_viec_null', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/sua', 'python', json={'viec': None, 'rev': 'x'}),
    Y('hoan_tat_trung', 'nv', 'POST', HS + '/{h6}/hoan-tat', jsonb=True, json={}),
    Y('mo_lai_trung', 'nv', 'POST', HS + '/{h6}/mo-lai', jsonb=True, json={}),
    Y('hoan_tat_sau_mo_lai', 'nv', 'POST', HS + '/{h6}/hoan-tat', jsonb=True, json={}),
    Y('xoa_trang_gt_cho_chuyen', 'nv', 'DELETE', HS + '/{h2}/trang/{h2_t2}'),
    # bìa cuối cùng bị xóa, mã máy chủ đọc: không còn bìa để đọc lại → bản Rust làm (cần kiểm, lý do bia_doi)
    Y('xoa_bia_cuoi_rapidocr', 'nv', 'DELETE', HS + '/{h13}/trang/{h13_t0}', bo=GIO_HS),
    # bìa đổi, mã máy chủ đọc, còn bìa → Python đọc lại mã từ bìa
    Y('xoa_bia_rapidocr_con_bia', 'nv', 'DELETE', HS + '/{h9}/trang/{h9_t0}', 'python', bo=GIO_HS),
    Y('doi_nhom_bia_dien_thoai', 'nv', 'POST', HS + '/{h12}/doi-nhom', jsonb=True, json={}),
    Y('gt_tu_cho_chuyen_da_co', 'nv', 'POST', HS + '/{h2}/gt-tu/{h10}', json={}),
    Y('huy_trung', 'nv', 'DELETE', HS + '/{h6}', jsonb=True),
    Y('mo_lai_huy', 'nv', 'POST', HS + '/{h6}/mo-lai', jsonb=True, json={}),
]


def test_tiep_nhan_quyen(may):
    _so(may, QUYEN)


def test_tiep_nhan_dau_vao_la(may):
    ra = _so(may, LA)
    assert [r.status_code for r in ra[:2]] == [201, 201]


def test_hai_nguoi_cung_doi_ma(may):
    """Hai yêu cầu cùng rev cùng lúc trên một hồ sơ: một được, một 409 du_lieu_doi (khóa hàng FOR UPDATE) — như Python."""
    kq = {}
    for ten, kh in (('py', may.py), ('rs', may.rs)):
        c = _gieo_tn(may)
        duong = f'{HS}/{c["h1"]}/ma'
        rao = threading.Barrier(2)

        def goi(ma, ai):
            rao.wait()
            return kh.put(duong, headers=c['h'][ai], json={'ma': ma, 'rev': 1})
        ra = [None, None]
        luong = [threading.Thread(target=lambda i=i, ma=ma, ai=ai: ra.__setitem__(i, goi(ma, ai)))
                 for i, (ma, ai) in enumerate((('AJ 1', 'nv'), ('AJ 2', 'nv_web')))]
        for t in luong:
            t.start()
        for t in luong:
            t.join(30)
        kq[ten] = sorted(r.status_code for r in ra)
        with may.engine.connect() as kn:
            pb = kn.execute(text('SELECT phien_ban FROM tn_ho_so WHERE id = :i'), {'i': c['h1']}).scalar()
            nk = kn.execute(text("SELECT count(*) FROM nhat_ky WHERE hanh_dong = 'sua_ma'")).scalar()
        kq[ten] += [pb, nk]
        if ten == 'rs':
            assert all(r.headers.get('x-banin-cua') == 'rust' for r in ra)
    assert kq['py'] == kq['rs'] == [200, 409, 2, 1], kq


# ------------------------------------------------------------------------------------------------------------ đơn đang mở
def _phan(ten, gt, tep=None):
    tep = f'; filename="{tep}"' if tep else ''
    return f'--b0\r\nContent-Disposition: form-data; name="{ten}"{tep}\r\n\r\n'.encode() + gt + b'\r\n'


MP = {'Content-Type': 'multipart/form-data; boundary=b0'}
ANH_25 = b'\xff\xd8\xff' + bytes(25 * 1024 * 1024 - 3)

DON = [
    # multipart hỏng: FastAPI đọc form TRƯỚC xác thực → 400 kể cả khi chưa đăng nhập
    Y('anh_multipart_hong_chua_dang_nhap', None, 'POST', DM + '/{d1}/anh', 'python', content=b'rac', headers=MP),
    Y('anh_khong_ranh_gioi_chua_dang_nhap', None, 'POST', DM + '/{d1}/anh', 'python', content=b'x',
      headers={'Content-Type': 'multipart/form-data'}),
    Y('anh_khong_ranh_gioi', 'nv', 'POST', DM + '/{d1}/anh', 'python', content=b'x', headers={'Content-Type': 'multipart/form-data'}),
    Y('anh_chua_dang_nhap_dung', None, 'POST', DM + '/{d1}/anh', content=_phan('loai', b'sau') + _phan('anh', JPEG, 'a.jpg') + b'--b0--\r\n',
      headers=MP),
    Y('anh_loai_lap', 'nv', 'POST', DM + '/{d1}/anh', 'python',
      content=_phan('loai', b'sau') + _phan('loai', b'truoc') + _phan('anh', JPEG, 'a.jpg') + b'--b0--\r\n', headers=MP),
    Y('anh_rong', 'nv', 'POST', DM + '/{d1}/anh', content=_phan('loai', b'sau') + _phan('anh', b'', 'a.jpg') + b'--b0--\r\n', headers=MP),
    Y('anh_khong_ten_tep', 'nv', 'POST', DM + '/{d1}/anh', 'python', content=_phan('loai', b'sau') + _phan('anh', JPEG) + b'--b0--\r\n',
      headers=MP),
    Y('anh_truong_thua', 'nv', 'POST', DM + '/{d1}/anh',
      content=_phan('x', b'1') + _phan('loai', b'chu_ky') + _phan('anh', JPEG, 'a.jpg') + b'--b0--\r\n', headers=MP),
    Y('anh_admin_don_nv', 'admin', 'POST', DM + '/{d1}/anh', content=_phan('loai', b'sau') + _phan('anh', JPEG, 'a.jpg') + b'--b0--\r\n',
      headers=MP),
    Y('anh_xem', 'xem', 'POST', DM + '/{d1}/anh', content=_phan('loai', b'sau') + _phan('anh', b'GIF', 'a.gif') + b'--b0--\r\n', headers=MP),
    # ảnh đúng 25 MB: bản Rust nhận; hơn 1 byte: nhường, Python trả 413
    Y('anh_25mb', 'nv', 'POST', DM + '/{d1}/anh', content=_phan('loai', b'truoc') + _phan('anh', ANH_25, 'a.jpg') + b'--b0--\r\n', headers=MP),
    Y('anh_qua_25mb', 'nv', 'POST', DM + '/{d1}/anh', 'python', content=_phan('loai', b'truoc') + _phan('anh', ANH_25 + b'x', 'a.jpg')
      + b'--b0--\r\n', headers=MP),
    Y('ket_qua_canh_bao_11', 'nv', 'PUT', DM + '/{d1}/ket-qua', 'python', json={'anh': {'sau': {'sha256': '0' * 64, 'canh_bao': ['a'] * 11}}}),
    Y('ket_qua_cat_chu', 'nv', 'PUT', DM + '/{d1}/ket-qua', 'python', json={'anh': {'sau': {'sha256': '0' * 64, 'cat': 'true'}}}),
    Y('ket_qua_cccd_so', 'nv', 'PUT', DM + '/{d1}/ket-qua', 'python', json={'cccd': {'so': 1}}),
    Y('ket_qua_dung_sha', 'nv', 'PUT', DM + '/{d1}/ket-qua', json={'anh': {'chu_ky': {'sha256': 'b' * 64, 'canh_bao': ['Nghiêng']}},
                                                                     'cccd': {'nguon': 'tay'}}),
    Y('ket_qua_admin', 'admin', 'PUT', DM + '/{d1}/ket-qua', json={}),
    Y('mo_id_null', 'nv', 'POST', '/api/v1/dia-ban/{db0}/don-mo', json={'id': None}),
    Y('mo_dia_ban_chi_xem', 'nv', 'POST', '/api/v1/dia-ban/{db1}/don-mo', json={'id': '{d1}'}),
    Y('mo_admin_dia_ban_khac', 'admin', 'POST', '/api/v1/dia-ban/{db1}/don-mo', json={'id': '{d1}'}),
    Y('xoa_anh_nguoi_khac', 'nv', 'DELETE', DM + '/{d3}/anh/sau'),
    Y('xoa_anh_chu_ky', 'nv', 'DELETE', DM + '/{d1}/anh/chu_ky'),
    Y('dong_xem', 'xem', 'POST', DM + '/{d1}/dong'),
    Y('dong_khong_co', 'nv', 'POST', DM + '/999999/dong'),
]


def test_don_mo(may):
    _so(may, DON)


# ------------------------------------------------------------------------------------------------------------ tripod
def _may_dang_chup(m, c):
    """Điện thoại tripod của nv đang sẵn sàng và có lệnh chụp còn hạn chưa xong."""
    with m.engine.begin() as kn:
        kn.execute(text("""INSERT INTO tripod (dia_ban_id, nguoi_dung_id, thiet_bi_id, ten, thong_so, lan_cuoi, lenh_id, lenh_thiet_bi_id,
                                               lenh, lenh_luc)
                           SELECT :db, :nd, id, ten, '{}', clock_timestamp() + interval '1 minute', 'cu', id,
                                  '{"kieu": "ho_so", "nhan": "x"}', clock_timestamp()
                             FROM thiet_bi WHERE nguoi_dung_id = :nd ORDER BY id LIMIT 1"""), {'db': c['db0'], 'nd': c['id_nv']})
        c['d_admin'] = kn.execute(text('INSERT INTO don_mo (dia_ban_id, nguoi_dung_id) VALUES (:db, :nd) RETURNING id'),
                                  {'db': c['db1'], 'nd': c['id_admin']}).scalar()


TRIPOD = [
    Y('chup_dang_chup', 'nv_web', 'POST', TP + '/chup', json={'ho_so_id': '{h1}', 'loai': 'gt'}),
    Y('chup_don_nguoi_khac_admin', 'admin', 'POST', TP + '/chup', json={'kieu': 'don', 'don_mo_id': '{d1}', 'loai': 'sau'}),
    Y('chup_don_dia_ban_khac', 'admin', 'POST', TP + '/chup', json={'kieu': 'don', 'don_mo_id': '{d_admin}', 'loai': 'truoc'}),
    Y('chup_thay_dung', 'nv_web', 'POST', TP + '/chup', json={'ho_so_id': '{h1}', 'loai': 'GCN', 'thay': '{h1_t1}'}),
    Y('chup_kieu_null', 'nv_web', 'POST', TP + '/chup', json={'kieu': None, 'loai': 'GT'}),
    Y('chup_loai_thieu', 'nv_web', 'POST', TP + '/chup', json={'kieu': 'don'}),
    Y('chup_ho_so_chu', 'nv_web', 'POST', TP + '/chup', 'python', json={'ho_so_id': '1', 'loai': 'GT'}),
    Y('chup_xem', 'xem', 'POST', TP + '/chup', json={'loai': 'GT'}),
    Y('bat_rong_lon', 'nv', 'POST', TP + '/bat', 'python', json={'rong': 10 ** 20}),
    Y('bat_kieu_null', 'nv_web', 'POST', TP + '/bat', json={'kieu': None, 'cao': 7}),
    Y('bat_thay_may_dang_chup', 'nv', 'POST', TP + '/bat', json={}),
    Y('tat_xem', 'xem', 'POST', TP + '/tat'),
    Y('lenh_chua_dang_nhap', None, 'GET', TP + '/lenh'),
    Y('lenh_xem', 'xem', 'GET', TP + '/lenh'),
    Y('lenh_khong_dia_ban', 'nv', 'GET', '/api/v1/dia-ban/999999/tripod/lenh'),
    Y('tom_tat', 'nv', 'GET', TP, bo=('san_sang',), jsonb=True),
]


def test_tripod(may):
    _so(may, TRIPOD, _may_dang_chup)


def test_tripod_het_gio_va_may_tinh_ngat(may):
    """Lượt hỏi lệnh không có lệnh: hết 25 giây → {lenh: null}, trong lúc chờ máy chủ gửi nhịp hộ nên máy tính vẫn thấy sẵn sàng (ALIVE_SECONDS 6
    giây). Máy tính ngắt kết nối ngay sau khi bấm Chụp: bản Rust vẫn chờ đến hạn 30 giây rồi bỏ lệnh (như Python không bị hủy)."""
    kq = {}
    for ten in ('py', 'rs'):
        kh = getattr(may, ten)
        c = _gieo_tn(may)
        duong = f'/api/v1/dia-ban/{c["db0"]}/tripod'
        assert kh.post(duong + '/bat', headers=c['h']['nv'], json={}).status_code == 200
        t0 = time.monotonic()
        ra = {}
        hoi = threading.Thread(target=lambda: ra.__setitem__('hoi', kh.get(duong + '/lenh', headers=c['h']['nv'], timeout=60)))
        hoi.start()
        time.sleep(12)
        ra['tom_tat'] = kh.get(duong, headers=c['h']['nv_web'])
        hoi.join(60)
        ra['giay'] = time.monotonic() - t0
        # máy tính bấm Chụp rồi ngắt ngay (khách đóng socket)
        assert kh.post(duong + '/bat', headers=c['h']['nv'], json={}).status_code == 200
        host, cong = str(kh.base_url).removeprefix('http://').rstrip('/').split(':')
        than = json.dumps({'ho_so_id': c['h1'], 'loai': 'GT'}).encode()
        s = socket.create_connection((host, int(cong)), timeout=10)
        s.sendall(f'POST {duong}/chup HTTP/1.1\r\nHost: so-cua.test\r\nAuthorization: {c["h"]["nv_web"]["Authorization"]}\r\n'
                  f'Content-Type: application/json\r\nContent-Length: {len(than)}\r\n\r\n'.encode() + than)
        het = time.monotonic() + 10
        while not _dem(may, 'SELECT count(*) FROM tripod WHERE lenh_id IS NOT NULL'):
            assert time.monotonic() < het, 'chưa ra lệnh'
            time.sleep(0.05)
        s.close()
        time.sleep(26)
        ra['con_lenh_26s'] = _dem(may, 'SELECT count(*) FROM tripod WHERE lenh_id IS NOT NULL')
        het = time.monotonic() + 15
        while _dem(may, 'SELECT count(*) FROM tripod WHERE lenh_id IS NOT NULL') and time.monotonic() < het:
            time.sleep(0.2)
        ra['con_lenh_sau'] = _dem(may, 'SELECT count(*) FROM tripod WHERE lenh_id IS NOT NULL')
        kq[ten] = ra
    for ten, ra in kq.items():
        assert (ra['hoi'].status_code, ra['hoi'].content) == (200, b'{"lenh":null}'), (ten, ra['hoi'].text)
        assert 24.5 < ra['giay'] < 29, (ten, ra['giay'])
        assert ra['tom_tat'].json()['san_sang'] is True, (ten, ra['tom_tat'].text)
        assert (ra['con_lenh_26s'], ra['con_lenh_sau']) == (1, 0), (ten, ra)
    assert kq['rs']['hoi'].headers.get('x-banin-cua') == 'rust'


def _dem(m, sql):
    with m.engine.connect() as kn:
        return kn.execute(text(sql)).scalar()
