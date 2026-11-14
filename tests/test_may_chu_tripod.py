"""Chế độ tripod của máy chủ tiếp nhận (scripts/may_chu/tripod.py + các tuyến /api/tripod…, /quan-tri/tripod… trong ung_dung.py,
12/11/2026) qua TestClient — không mở cổng, không camera thật: "điện thoại" là một client đã ghép nối hỏi lệnh rồi gửi ảnh giả. Máy
tính bấm Chụp là một yêu cầu CHỜ ảnh về nên chạy ở luồng khác. Chỉ dữ liệu giả (số CCCD, họ tên bịa)."""

import threading

import pytest
from fastapi.testclient import TestClient

from may_chu import tripod as TP
from test_may_chu_api import GOC, H, anh, dien_thoai, may_chu  # noqa: F401 — fixture máy chủ + điện thoại đã ghép nối


def _nen(ham):
    """Chạy `ham` ở luồng khác → (luồng, dict nhận 'r')."""
    kq = {}
    t = threading.Thread(target=lambda: kq.update(r=ham()), daemon=True)
    t.start()
    return t, kq


def _chup(qt, **than):
    return _nen(lambda: qt.post('/quan-tri/tripod/chup', json=than, headers=H))


def _gui(dt, lenh, kieu='anh', du_lieu=None):
    return dt.post(f'/api/tripod/lenh/{lenh["id"]}/anh', files={'anh': ('tripod.jpg', du_lieu or anh(), 'image/jpeg')}, data={'kieu': kieu}, headers=H)


def _ho_so(qt):
    return qt.get('/quan-tri/ho-so').json()['ho_so'][0]


def test_may_tinh_bam_chup_anh_vao_dung_ho_so(dien_thoai):  # noqa: F811
    """Điện thoại bật tripod, máy tính tạo hồ sơ rồi bấm Chụp: điện thoại nhận lệnh qua long-poll, gửi ảnh kèm id lệnh, máy chủ ghi vào
    ĐÚNG hồ sơ + loại của lệnh; chụp lại giữ số trang; ảnh gửi lần hai cho lệnh đã xong bị từ chối."""
    dt, qt = dien_thoai
    assert qt.get('/quan-tri/tripod').json() == {'san_sang': False, 'thiet_bi': None, 'anh': {}, 'dang_chup': False}
    assert qt.post('/quan-tri/tripod/chup', json={'kieu': 'ho_so', 'ho_so_id': 'x', 'loai': 'GCN'}, headers=H).status_code == 404
    assert qt.post('/quan-tri/ho-so', json={'thon': 'An Đức'}, headers=H).status_code == 409      # chưa có điện thoại tripod để gán
    assert dt.get('/api/tripod/lenh').status_code == 409                            # chưa bật: không giữ lượt chờ

    assert dt.post('/api/tripod/bat', json={'rong': 4000, 'cao': 3000, 'kieu': 'anh'}, headers=H).json() == {'ok': True, 'thay': ''}
    tt = qt.get('/quan-tri/tripod').json()
    assert tt['san_sang'] and tt['thiet_bi']['ten'] == 'Máy Thắng' and tt['anh'] == {'rong': 4000, 'cao': 3000, 'kieu': 'anh'}

    assert qt.post('/quan-tri/ho-so', json={'thon': 'Thôn lạ'}, headers=H).status_code == 409
    hs = qt.post('/quan-tri/ho-so', json={'thon': 'An Đức'}, headers=H).json()
    assert hs['trang_thai'] == 'dang_chup' and hs['thon'] == 'An Đức' and dt.get('/api/ho-so').json()['ho_so'][0]['id'] == hs['id']

    t, kq = _chup(qt, kieu='ho_so', ho_so_id=hs['id'], loai='gcn')
    lenh = dt.get('/api/tripod/lenh').json()['lenh']
    assert lenh['kieu'] == 'ho_so' and lenh['nhan'] == 'Hồ sơ chưa có mã · GCN trang 1'
    assert set(lenh) == {'id', 'kieu', 'nhan'}                                      # điện thoại không nhận đích, không tự chọn hồ sơ
    assert qt.get('/quan-tri/tripod').json()['dang_chup']
    r = qt.post('/quan-tri/tripod/chup', json={'kieu': 'ho_so', 'ho_so_id': hs['id'], 'loai': 'GT'}, headers=H)
    assert r.status_code == 409 and 'đang chụp ảnh trước' in r.json()['loi']        # một lệnh một lúc
    g = _gui(dt, lenh)
    assert g.status_code == 200 and (g.json()['anh_goc']['rong'], g.json()['anh_goc']['cao'], g.json()['anh_goc']['kieu']) == (1600, 1200, 'anh')
    t.join(10)
    d = kq['r'].json()
    assert kq['r'].status_code == 200 and d['trang']['loai'] == 'GCN' and d['trang']['stt'] == 1 and d['thiet_bi'] == 'Máy Thắng'
    assert d['anh_goc']['rong'] == 1600 and d['anh_goc']['kieu'] == 'anh'
    assert _ho_so(qt)['so_trang'] == {'GCN': 1, 'GT': 0} and _ho_so(qt)['ma'] == 'AA 00305474'   # trang GCN đầu: máy đọc mã như ảnh chạm để chụp
    assert _gui(dt, lenh).status_code == 409                                        # lệnh đã xong: ảnh thừa không vào hồ sơ
    assert _ho_so(qt)['so_trang']['GCN'] == 1

    t, kq = _chup(qt, kieu='ho_so', ho_so_id=hs['id'], loai='GT')                   # trang GT, gửi khung hình video
    lenh = dt.get('/api/tripod/lenh').json()['lenh']
    assert lenh['nhan'] == 'AA 00305474 · GT trang 1'
    assert _gui(dt, lenh, kieu='khung', du_lieu=anh(size=(1920, 1080))).status_code == 200
    t.join(10)
    assert kq['r'].json()['anh_goc']['kieu'] == 'khung' and kq['r'].json()['trang']['loai'] == 'GT'

    trang_cu = d['trang']['id']
    t, kq = _chup(qt, kieu='ho_so', ho_so_id=hs['id'], loai='GCN', thay=trang_cu)   # chụp lại trang GCN 1
    lenh = dt.get('/api/tripod/lenh').json()['lenh']
    assert lenh['nhan'] == 'AA 00305474 · chụp lại GCN trang 1'
    assert _gui(dt, lenh, du_lieu=anh('gray')).status_code == 200
    t.join(10)
    moi = kq['r'].json()['trang']
    assert moi['stt'] == 1 and moi['id'] != trang_cu and _ho_so(qt)['so_trang'] == {'GCN': 1, 'GT': 1}


def test_ranh_gioi_loi_va_het_gio(dien_thoai, may_chu, monkeypatch):  # noqa: F811
    dt, qt = dien_thoai
    dt.post('/api/tripod/bat', json={'rong': 1920, 'cao': 1080, 'kieu': 'khung'}, headers=H)
    hs = qt.post('/quan-tri/ho-so', json={'thon': 'An Đức'}, headers=H).json()
    than = {'kieu': 'ho_so', 'ho_so_id': hs['id'], 'loai': 'GCN'}

    # ranh giới: quản trị chỉ từ chính máy chủ; điện thoại phải ghép nối; loại / trang / đơn sai
    la = TestClient(may_chu, base_url=GOC, client=('192.168.1.77', 5002))
    assert la.post('/quan-tri/tripod/chup', json=than, headers=H).status_code == 403 and la.get('/quan-tri/tripod').status_code == 403
    assert la.post('/quan-tri/ho-so', json={'thon': 'An Đức'}, headers=H).status_code == 403
    for duong in ('/api/tripod/bat', '/api/tripod/tat', '/api/tripod/lenh/abc/loi'):
        assert la.post(duong, json={}, headers=H).status_code == 401, duong
    assert la.get('/api/tripod/lenh').status_code == 401
    assert qt.post('/quan-tri/tripod/chup', json={**than, 'loai': 'XYZ'}, headers=H).status_code == 422
    assert qt.post('/quan-tri/tripod/chup', json={**than, 'thay': 'khong-co'}, headers=H).status_code == 404
    assert qt.post('/quan-tri/tripod/chup', json={'kieu': 'don', 'don_id': '0' * 16, 'loai': 'truoc'}, headers=H).status_code == 404

    # điện thoại báo không chụp được → máy tính nhận lỗi ngay, không đợi hết giờ
    t, kq = _chup(qt, **than)
    lenh = dt.get('/api/tripod/lenh').json()['lenh']
    assert dt.post(f'/api/tripod/lenh/{lenh["id"]}/loi', json={'loi': 'camera chưa có hình'}, headers=H).status_code == 200
    t.join(10)
    assert kq['r'].status_code == 502 and kq['r'].json()['loi'] == 'Điện thoại tripod không chụp được: camera chưa có hình'

    # ảnh không dùng được (không phải JPEG / PNG) → lỗi về cả hai phía, hồ sơ không thêm trang
    t, kq = _chup(qt, **than)
    lenh = dt.get('/api/tripod/lenh').json()['lenh']
    assert _gui(dt, lenh, du_lieu=b'GIF89a' + b'\x00' * 64).status_code in (415, 422)
    t.join(10)
    assert kq['r'].status_code == 502 and _ho_so(qt)['so_trang']['GCN'] == 0

    # không có lệnh: lượt chờ hết hạn trả lenh None
    monkeypatch.setattr(TP, 'CHO_LENH', 0.1)
    assert dt.get('/api/tripod/lenh').json() == {'lenh': None}

    # điện thoại không gửi ảnh về → 504; ảnh về muộn không được nhận
    monkeypatch.setattr(TP, 'CHO_LENH', 25.0)
    monkeypatch.setattr(TP, 'CHO_ANH', 0.4)
    t, kq = _chup(qt, **than)
    lenh = dt.get('/api/tripod/lenh').json()['lenh']
    t.join(10)
    assert kq['r'].status_code == 504 and 'không gửi ảnh về' in kq['r'].json()['loi']
    assert _gui(dt, lenh).status_code == 409
    assert _ho_so(qt)['so_trang']['GCN'] == 0 and not qt.get('/quan-tri/tripod').json()['dang_chup']

    # hồ sơ đã Hoàn tất: không chụp tiếp (Mở lại để chụp trước)
    monkeypatch.setattr(TP, 'CHO_ANH', 30.0)
    t, kq = _chup(qt, **than)
    assert _gui(dt, dt.get('/api/tripod/lenh').json()['lenh']).status_code == 200
    t.join(10)
    assert qt.post(f'/quan-tri/ho-so/{hs["id"]}/hoan-tat', json={'rev': _ho_so(qt)['rev']}, headers=H).status_code == 200
    r = qt.post('/quan-tri/tripod/chup', json=than, headers=H)
    assert r.status_code == 409 and 'Mở lại để chụp' in r.json()['loi']

    # điện thoại tắt chế độ tripod → chưa sẵn sàng
    assert dt.post('/api/tripod/tat', json={}, headers=H).json() == {'ok': True}
    assert not qt.get('/quan-tri/tripod').json()['san_sang']


def test_san_sang_theo_luot_cho_lenh():
    """Sẵn sàng = đang giữ một lượt chờ lệnh, hoặc vừa hỏi trong SONG giây; quá hạn thì máy tính không ra lệnh được."""
    gio = {'v': 1000.0}
    tp = TP.Tripod(dong_ho=lambda: gio['v'])
    assert tp.bat({'id': 'a', 'ten': 'A'}, {'rong': 'x', 'cao': -5, 'kieu': 'la'}) == ''
    assert tp.san_sang() and tp.thong_so == {'rong': 0, 'cao': 0, 'kieu': 'khung'}  # thông số lạ không làm hỏng
    gio['v'] += TP.SONG + 1
    assert not tp.san_sang()
    with pytest.raises(TP.ChuaSanSang):
        tp.ra_lenh('ho_so', {}, 'x')
    tp.vao_cho()                                                                    # đang giữ lượt chờ: sẵn sàng dù lâu
    gio['v'] += 100
    assert tp.san_sang()
    l = tp.ra_lenh('ho_so', {'ho_so_id': 'h'}, 'nhãn')
    with pytest.raises(TP.DangChup):
        tp.ra_lenh('ho_so', {}, 'x')
    with pytest.raises(TP.HetHan):
        tp.lenh_cua(l['id'], 'may-khac')                                            # lệnh của điện thoại tripod, máy khác không gửi ảnh vào được
    assert tp.nhan_lenh('a') == {'id': l['id'], 'kieu': 'ho_so', 'nhan': 'nhãn'} and tp.nhan_lenh('a') is None
    tp.xong(l['id'], ket_qua={'ok': 1})
    assert l['xong'] and l['ket_qua'] == {'ok': 1}
    with pytest.raises(TP.HetHan):
        tp.lenh_cua(l['id'], 'a')


def test_dien_thoai_bat_sau_thay_may_truoc(dien_thoai, may_chu):  # noqa: F811
    dt, qt = dien_thoai
    pin = qt.post('/quan-tri/pin', headers=H).json()['pin']
    dt2 = TestClient(may_chu, base_url=GOC, client=('192.168.1.24', 5003))
    assert dt2.post('/api/ghep-noi', json={'pin': pin, 'ten': 'Máy Lan'}, headers=H).status_code == 200
    dt.post('/api/tripod/bat', json={}, headers=H)
    assert dt2.post('/api/tripod/bat', json={}, headers=H).json()['thay'] == 'Máy Thắng'
    r = dt.get('/api/tripod/lenh')                                                  # máy trước được báo ở lượt hỏi kế tiếp
    assert r.status_code == 409 and 'Điện thoại khác vừa bật chế độ tripod' in r.json()['loi']
    assert qt.get('/quan-tri/tripod').json()['thiet_bi']['ten'] == 'Máy Lan'
    dt.post('/api/tripod/tat', json={}, headers=H)                                  # máy đã bị thay bấm tắt: không gỡ máy đang giữ
    assert qt.get('/quan-tri/tripod').json()['thiet_bi']['ten'] == 'Máy Lan'


def test_chup_mat_the_vao_dung_don(dien_thoai, may_chu, monkeypatch):  # noqa: F811
    """Trang Nhập đơn bấm Chụp mặt trước: ảnh vào đúng mặt của đúng phiên đơn, qua cùng đường xử lý thẻ như ảnh chạm để chụp."""
    from may_chu import cccd
    dt, qt = dien_thoai
    monkeypatch.setattr(cccd, 'doc_cccd',
                        lambda truoc, sau, anh_goc=(): {'so': '001099000001', 'ho_ten': 'NGUYỄN VĂN THỬ', 'nguon': 'qr'} if truoc else None)
    kd = may_chu.state.cau_hinh.don
    don_id = kd.tao_phien()
    dt.post('/api/tripod/bat', json={'rong': 4000, 'cao': 3000, 'kieu': 'anh'}, headers=H)
    assert qt.post('/quan-tri/tripod/chup', json={'kieu': 'don', 'don_id': don_id, 'loai': 'chu_ky'}, headers=H).status_code == 422
    t, kq = _chup(qt, kieu='don', don_id=don_id, loai='truoc')
    lenh = dt.get('/api/tripod/lenh').json()['lenh']
    assert lenh['kieu'] == 'don' and lenh['nhan'] == 'CCCD mặt trước'
    assert _gui(dt, lenh).status_code == 200
    t.join(20)
    d = kq['r'].json()
    assert kq['r'].status_code == 200 and set(d['don']['anh']) == {'truoc'} and d['don']['cccd']['so'] == '001099000001'
    assert kd.duong_dan(don_id, 'truoc').is_file() and not kd.duong_dan(don_id, 'sau').is_file()


def test_https_lien_ket_va_ca(may_chu, tmp_path, monkeypatch):  # noqa: F811
    """Máy chủ có chứng chỉ (tls) → liên kết điện thoại / mã QR là https://, /api/suc-khoe báo https, /ca.crt trả CA để cài; không có
    → http:// như trước và /ca.crt 404."""
    from may_chu import tls, ung_dung
    pytest.importorskip('cryptography')
    qt = TestClient(may_chu, base_url=GOC, client=('127.0.0.1', 5000))
    assert qt.post('/quan-tri/phien', headers=H).json()['url'].startswith('http://192.168.1.9:')
    assert qt.get('/api/suc-khoe').json()['https'] is False and qt.get('/ca.crt').status_code == 404
    assert qt.get('/api/suc-khoe').json()['van_tay_ca'] == '' and 'fp=' not in qt.get('/quan-tri/phien').json()['url']
    cfg = may_chu.state.cau_hinh
    cc = tls.ChungChi(tmp_path / 'tls')
    monkeypatch.setattr(tls, 'ip_may', lambda them=(): {'127.0.0.1', *them})
    cc.dam_bao()
    app = ung_dung.tao_ung_dung(root=cfg.root, dong_bo=True, ip='192.168.1.9', root_mau=cfg.root_mau, tls=cc)
    qt = TestClient(app, base_url=GOC, client=('127.0.0.1', 5000))
    p = qt.post('/quan-tri/phien', headers=H).json()
    r = qt.get('/ca.crt')
    assert r.status_code == 200 and r.content.startswith(b'-----BEGIN CERTIFICATE-----') and b'PRIVATE' not in r.content
    assert r.headers['content-type'].startswith('application/x-x509-ca-cert')
    # liên kết ghép nối / mã QR kèm vân tay SHA-256 của đúng CA phát ở /ca.crt (fp=): app Bá Nin Quét so trước khi gửi PIN
    import hashlib
    import ssl
    vt = hashlib.sha256(ssl.PEM_cert_to_DER_cert(r.text)).hexdigest()
    assert p['url'] == f'https://192.168.1.9:{cfg.cong}/?pin={p["pin"]}&fp={vt}' and '192.168.1.9' in cc.ips   # IP của liên kết đã vào chứng chỉ
    sk = qt.get('/api/suc-khoe').json()
    assert sk['https'] is True and sk['van_tay_ca'] == vt and 'fp=' not in sk['url']                  # liên kết không PIN: không kèm
