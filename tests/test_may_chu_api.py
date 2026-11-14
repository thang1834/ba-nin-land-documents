"""API máy chủ tiếp nhận (scripts/may_chu/ung_dung.py, thiet_bi.py) qua TestClient — không mở cổng, RapidOCR giả."""

import io
import json
import re
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from may_chu import kho_tam, ung_dung
from may_chu import goi_y_ma as G
from ocr import ingest

H = {'X-GTDD': '1'}
GOC = f'http://127.0.0.1:{ung_dung.config.MAY_CHU_CONG}'     # header Host phải là địa chỉ của máy chủ (12/11/2026)


def anh(mau='white', size=(1600, 1200), dinh_dang='JPEG'):
    ra = io.BytesIO()
    Image.new('RGB', size, mau).save(ra, dinh_dang)
    return ra.getvalue()


@pytest.fixture
def may_chu(dia_ban_tam, monkeypatch):
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức', 'Chợ Sa'])
    cfg.luu_dia_ban('t/p', cfg.DATA_ROOT)                       # cau_hinh.json của cây tạm: máy chủ đọc địa bàn từ đó
    monkeypatch.setattr(G, 'doc_ma', lambda jpeg, luong=2, dong=None: {'ma': 'AA 00305474', 'can_kiem': False, 'ung_vien': ['AA 00305474'],
                                                                      'ly_do': '', 'phieu': {}})
    app = ung_dung.tao_ung_dung(root=cfg.DATA_ROOT, dong_bo=True, ip='192.168.1.9', root_mau=cfg.PROJECT_ROOT)
    return app


@pytest.fixture
def dien_thoai(may_chu):
    """Client đã ghép nối (cookie) + client quản trị cục bộ."""
    qt = TestClient(may_chu, base_url=GOC, client=('127.0.0.1', 5000))
    pin = qt.post('/quan-tri/pin', headers=H).json()['pin']
    dt = TestClient(may_chu, base_url=GOC, client=('192.168.1.23', 5001))
    r = dt.post('/api/ghep-noi', json={'pin': pin, 'ten': 'Máy Thắng'}, headers=H)
    assert r.status_code == 200 and r.json()['thiet_bi']['ten'] == 'Máy Thắng' and ung_dung.COOKIE in dt.cookies
    return dt, qt


def _tao(dt, thon='An Đức'):
    r = dt.post('/api/ho-so', json={'thon': thon}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def _trang(dt, hid, loai, op, mau='white', du_lieu=None, thay=None):
    data = {'loai': loai, 'op': op}
    if thay:
        data['thay'] = thay
    return dt.post(f'/api/ho-so/{hid}/trang', files={'anh': ('a.jpg', du_lieu or anh(mau), 'image/jpeg')}, data=data, headers=H)


def test_ghep_noi_pin_mot_lan_va_ranh_gioi(may_chu):
    qt = TestClient(may_chu, base_url=GOC, client=('127.0.0.1', 1))
    assert qt.get('/api/suc-khoe').json()['dia_ban'] == 't/p'
    assert qt.post('/quan-tri/pin').status_code == 403                      # thiếu X-GTDD
    r = qt.post('/quan-tri/pin', headers=H)
    pin, url = r.json()['pin'], r.json()['url']
    assert len(pin) == ung_dung.config.MAY_CHU_PIN_SO == 4 and pin.isdigit() and url == f'http://192.168.1.9:{ung_dung.config.MAY_CHU_CONG}/?pin={pin}'
    xa = TestClient(may_chu, base_url=GOC, client=('10.0.0.5', 2))
    assert xa.post('/quan-tri/pin', headers=H).status_code == 403            # quản trị chỉ máy này
    assert xa.get('/api/toi').status_code == 401
    assert xa.post('/api/ghep-noi', json={'pin': '000000', 'ten': 'x'}, headers=H).status_code == 401
    assert xa.post('/api/ghep-noi', json={'pin': pin, 'ten': 'x'}, headers={**H, 'Origin': 'http://khac.vn'}).status_code == 403
    assert xa.post('/api/ghep-noi', json={'pin': pin, 'ten': 'Điện thoại A'}, headers=H).status_code == 200
    assert xa.post('/api/ghep-noi', json={'pin': pin, 'ten': 'lần hai'}, headers=H).status_code == 401       # PIN dùng một lần
    assert xa.get('/api/toi').json()['thiet_bi']['ten'] == 'Điện thoại A'
    ds = qt.get('/quan-tri/thiet-bi', headers=H).json()['thiet_bi']
    assert [d['ten'] for d in ds] == ['Điện thoại A'] and ds[0]['con_han']
    assert qt.delete(f'/quan-tri/thiet-bi/{ds[0]["id"]}', headers=H).status_code == 200
    assert xa.get('/api/toi').status_code == 401                              # đã thu hồi
    # sai PIN 12 lần → 429
    ke = TestClient(may_chu, base_url=GOC, client=('10.0.0.6', 3))
    ke.app.state.cau_hinh.so._sai = {}
    ung_dung.ngu_mot_chut.__globals__['time'].sleep = lambda s: None
    for _ in range(12):
        ke.post('/api/ghep-noi', json={'pin': '111111', 'ten': 'x'}, headers=H)
    assert ke.post('/api/ghep-noi', json={'pin': '111111', 'ten': 'x'}, headers=H).status_code == 429
    assert qt.get('/quan-tri/qr.png', params={'pin': pin}, headers=H).content[:8] == b'\x89PNG\r\n\x1a\n'


def test_dia_ban_cho_app(dien_thoai, dia_ban_tam):
    dt, _ = dien_thoai
    d = dt.get('/api/dia-ban').json()
    assert d['dang_lam'] == 't/p' and [x['ma'] for x in d['dia_ban']] == ['t/p']
    assert d['dia_ban'][0]['thon'] == ['An Đức', 'Chợ Sa']
    from fastapi.testclient import TestClient as _TC
    assert _TC(dt.app, base_url=GOC).get('/api/dia-ban').status_code == 401          # chưa ghép nối


def test_thon_tao_ho_so_tai_trang_idempotent_ma_tu_dong(dien_thoai, dia_ban_tam):
    dt, qt = dien_thoai
    assert dt.get('/api/thon').json()['thon'] == ['An Đức', 'Chợ Sa']
    assert dt.post('/api/ho-so', json={'thon': 'Không Có'}, headers=H).status_code == 409
    hs = _tao(dt)
    assert hs['trang_thai'] == 'dang_chup' and hs['ma'] is None
    r = _trang(dt, hs['id'], 'gcn', 'op-aaaaaaaaaaaa')
    assert r.status_code == 200 and r.json()['trang']['stt'] == 1 and not r.json()['da_co']
    r2 = _trang(dt, hs['id'], 'gcn', 'op-aaaaaaaaaaaa', mau='black')          # gửi lại cùng op
    assert r2.json()['da_co'] and r2.json()['trang']['id'] == r.json()['trang']['id']
    assert _trang(dt, hs['id'], 'gt', 'op-bbbbbbbbbbbb').status_code == 200
    assert _trang(dt, hs['id'], 'gt', 'ngan').status_code == 422
    assert _trang(dt, hs['id'], 'gcn', 'op-cccccccccccc', du_lieu=b'\x00\x00\x00\x18ftypheic' + b'\x00' * 40).status_code == 415
    assert _trang(dt, hs['id'], 'gcn', 'op-dddddddddddd', du_lieu=b'hong').status_code == 422
    chi_tiet = dt.get(f'/api/ho-so/{hs["id"]}').json()
    assert chi_tiet['ma'] == 'AA 00305474' and chi_tiet['can_kiem'] is False and chi_tiet['ma_nguon'] == 'rapidocr'
    assert chi_tiet['so_trang'] == {'GCN': 1, 'GT': 1} and [t['loai'] for t in chi_tiet['trang']] == ['GCN', 'GT']
    tid = chi_tiet['trang'][0]['id']
    r = dt.get(f'/api/ho-so/{hs["id"]}/trang/{tid}/thu-nho')
    assert r.status_code == 200 and r.headers['content-type'] == 'image/jpeg' and r.headers['cache-control'] == 'no-store'
    d = dia_ban_tam.TIEP_NHAN_DIR / date.today().isoformat() / hs['id']
    assert sorted(p.name for p in d.iterdir()) == ['GCN 1.jpg', 'GT 1.jpg', '_thu_nho', 'ho_so.json']
    # chụp lại trang GCN 1 → thay tại chỗ
    r = _trang(dt, hs['id'], 'gcn', 'op-eeeeeeeeeeee', mau='black', thay=tid)
    assert r.status_code == 200 and r.json()['trang']['stt'] == 1
    assert (d / '_xoa').exists() and len(list((d / '_xoa').iterdir())) == 1
    # sửa mã trên điện thoại, cảnh báo trùng nếu có
    r = dt.put(f'/api/ho-so/{hs["id"]}/ma', json={'ma': 'AA 00305475', 'rev': 1}, headers=H)
    assert r.status_code == 409                                              # rev cũ
    rev = dt.get(f'/api/ho-so/{hs["id"]}').json()['rev']
    r = dt.put(f'/api/ho-so/{hs["id"]}/ma', json={'ma': 'AA 00305475', 'rev': rev}, headers=H)
    assert r.status_code == 200 and r.json() == {'ma': 'AA 00305475', 'can_kiem': False, 'rev': rev + 1, 'canh_bao': ''}
    assert dt.put(f'/api/ho-so/{hs["id"]}/ma', json={'ma': 'khong so'}, headers=H).status_code == 422
    # điện thoại khác không xem được
    pin = qt.post('/quan-tri/pin', headers=H).json()['pin']
    dt2 = TestClient(dt.app, base_url=GOC, client=('192.168.1.77', 9))
    dt2.post('/api/ghep-noi', json={'pin': pin, 'ten': 'Máy khác'}, headers=H)
    assert dt2.get(f'/api/ho-so/{hs["id"]}').status_code == 403
    assert dt2.get('/api/ho-so').json()['ho_so'] == []
    assert [h['id'] for h in dt.get('/api/ho-so').json()['ho_so']] == [hs['id']]


def test_hoan_tat_khong_ghi_ho_so_quet_roi_quan_tri_chuyen(dien_thoai, dia_ban_tam):
    dt, qt = dien_thoai
    cfg = dia_ban_tam
    hs = _tao(dt)
    assert dt.post(f'/api/ho-so/{hs["id"]}/hoan-tat', json={}, headers=H).status_code == 409        # chưa có GCN
    _trang(dt, hs['id'], 'gcn', 'op-111111111111')
    _trang(dt, hs['id'], 'gcn', 'op-222222222222', mau='black')
    _trang(dt, hs['id'], 'gt', 'op-333333333333')
    r = dt.post(f'/api/ho-so/{hs["id"]}/hoan-tat', json={}, headers=H)
    assert r.status_code == 200 and r.json()['trang_thai'] == 'cho_chuyen' and r.json()['ma'] == 'AA 00305474'
    nguon = cfg.thu_muc_nguon_ocr('An Đức')
    assert not list(nguon.iterdir())                                           # Hoàn tất chưa đụng ho_so_quet
    assert _trang(dt, hs['id'], 'gt', 'op-444444444444').status_code == 409  # không nhận thêm trang
    ds = qt.get('/quan-tri/ho-so', headers=H).json()['ho_so']
    assert [h['trang_thai'] for h in ds] == ['cho_chuyen']
    r = qt.post(f'/quan-tri/ho-so/{hs["id"]}/chuyen', headers=H)
    assert r.status_code == 200 and r.json()['trang_thai'] == 'da_chuyen'
    d = nguon / 'AA 00305474'
    assert sorted(p.name for p in d.iterdir()) == ['AA 00305474 - GCN.pdf', 'AA 00305474 - GT.pdf']
    files = [str(p.relative_to(nguon)) for p in nguon.rglob('*') if p.is_file()]
    assert set(ingest.phan_tich_nguon(files)[0]) == {'AA 00305474'}
    # hồ sơ thứ hai cùng mã → trùng; quản trị sửa mã → chuyển được
    hs2 = _tao(dt)
    _trang(dt, hs2['id'], 'gcn', 'op-555555555555')
    dt.post(f'/api/ho-so/{hs2["id"]}/hoan-tat', json={}, headers=H)
    r = qt.post(f'/quan-tri/ho-so/{hs2["id"]}/chuyen', headers=H)
    assert r.json()['trang_thai'] == 'trung' and 'Đã có thư mục' in r.json()['chuyen']['ly_do']
    r = qt.put(f'/quan-tri/ho-so/{hs2["id"]}/ma', json={'ma': 'AA 00305499'}, headers=H)
    assert r.status_code == 200 and r.json()['trang_thai'] == 'cho_chuyen' and r.json()['canh_bao'] == ''
    assert qt.post(f'/quan-tri/ho-so/{hs2["id"]}/chuyen', headers=H).json()['trang_thai'] == 'da_chuyen'
    assert dt.put(f'/api/ho-so/{hs2["id"]}/ma', json={'ma': 'AA 1'}, headers=H).status_code == 409   # đã chuyển
    assert dt.delete(f'/api/ho-so/{hs2["id"]}', headers=H).status_code == 409
    hs3 = _tao(dt, 'Chợ Sa')
    assert dt.delete(f'/api/ho-so/{hs3["id"]}', headers=H).json()['trang_thai'] == 'huy'
    tt = kho_tam.tom_tat(dt.app.state.cau_hinh.kho(cfg.can_dia_ban()).liet_ke_ngay(date.today()))
    assert tt['tong'] == 2 and tt['huy'] == 1 and tt['trang_thai']['da_chuyen'] == 2 and tt['da_sua_ma'] == 1


def test_khong_rapidocr_thi_chuaro_va_chua_dia_ban(dia_ban_tam, monkeypatch):
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức'])
    app = ung_dung.tao_ung_dung(root=cfg.DATA_ROOT, dong_bo=True, dia_ban='t/p', root_mau=cfg.PROJECT_ROOT)   # conftest: co_rapidocr False
    qt = TestClient(app, base_url=GOC, client=('127.0.0.1', 1))
    dt = TestClient(app, base_url=GOC, client=('192.168.1.2', 2))
    dt.post('/api/ghep-noi', json={'pin': qt.post('/quan-tri/pin', headers=H).json()['pin'], 'ten': 'x'}, headers=H)
    assert qt.get('/api/suc-khoe').json()['goi_y_ma'] is False
    hs = _tao(dt)
    _trang(dt, hs['id'], 'gcn', 'op-999999999999')
    assert dt.get(f'/api/ho-so/{hs["id"]}').json()['ma'] is None
    r = dt.post(f'/api/ho-so/{hs["id"]}/hoan-tat', json={}, headers=H).json()
    assert r['ma'] == f'CHUARO_{date.today():%Y%m%d}_1' and r['can_kiem'] is True
    # chưa chọn địa bàn: 409 rõ ràng
    app2 = ung_dung.tao_ung_dung(root=cfg.DATA_ROOT / 'trong', dong_bo=True, root_mau=cfg.PROJECT_ROOT)
    c2 = TestClient(app2, base_url=GOC, client=('127.0.0.1', 1))
    c2.post('/quan-tri/pin', headers=H)
    assert c2.get('/api/suc-khoe').json()['dia_ban'] is None
    assert c2.get('/quan-tri/ho-so', headers=H).status_code == 409


def test_phien_nhan_pin_dung_chung_mo_dong(may_chu, dia_ban_tam):
    """Mở nhận hồ sơ: một PIN dùng chung cho nhiều điện thoại tới khi Đóng; Đóng thu hồi mọi máy; PIN phiên sống qua lần tạo lại ứng dụng."""
    qt = TestClient(may_chu, base_url=GOC, client=('127.0.0.1', 1))
    assert qt.get('/api/suc-khoe').json()['phien'] == {'mo': False, 'so_thiet_bi': 0}
    a = TestClient(may_chu, base_url=GOC, client=('192.168.1.11', 2))
    r = a.post('/api/ghep-noi', json={'pin': '000000', 'ten': 'A'}, headers=H)
    assert r.status_code == 401 and 'chưa mở nhận hồ sơ' in r.json()['loi']
    p = qt.post('/quan-tri/phien', headers=H).json()
    assert p['mo'] and len(p['pin']) == 4 and p['url'].endswith(f'?pin={p["pin"]}')
    assert qt.post('/quan-tri/phien', headers=H).json()['pin'] == p['pin']            # mở lại: giữ PIN
    sk = TestClient(may_chu, base_url=GOC, client=('192.168.1.50', 4)).get('/api/suc-khoe').json()['phien']
    assert sk['mo'] is True and 'pin' not in sk                                       # sức khỏe công khai không lộ PIN
    assert qt.get('/quan-tri/qr.png', headers=H).content[:4] == b'\x89PNG'           # QR không cần truyền pin
    b = TestClient(may_chu, base_url=GOC, client=('192.168.1.12', 3))
    for c in (a, b):                                                                  # cùng PIN, hai máy
        assert c.post('/api/ghep-noi', json={'pin': p['pin'], 'ten': 'x'}, headers=H).status_code == 200
    assert a.get('/api/toi').status_code == 200 and qt.get('/quan-tri/phien', headers=H).json()['so_thiet_bi'] == 2
    r = a.post('/api/ghep-noi', json={'pin': '999999', 'ten': 'x'}, headers=H)
    assert r.status_code == 401 and 'PIN đang hiện' in r.json()['loi']
    # PIN phiên ghi file: ứng dụng mới cùng root vẫn mở
    app2 = ung_dung.tao_ung_dung(root=dia_ban_tam.DATA_ROOT, dong_bo=True, root_mau=dia_ban_tam.PROJECT_ROOT)
    assert TestClient(app2, base_url=GOC, client=('127.0.0.1', 9)).get('/quan-tri/phien', headers=H).json()['pin'] == p['pin']
    kq = qt.delete('/quan-tri/phien', headers=H).json()
    assert kq['da_thu_hoi'] == 2 and kq['mo'] is False and kq['so_thiet_bi'] == 0
    assert a.get('/api/toi').status_code == 401 and b.get('/api/toi').status_code == 401
    assert a.post('/api/ghep-noi', json={'pin': p['pin'], 'ten': 'x'}, headers=H).status_code == 401
    pin1 = qt.post('/quan-tri/pin', headers=H).json()['pin']                          # PIN một lần vẫn dùng được khi đóng
    assert a.post('/api/ghep-noi', json={'pin': pin1, 'ten': 'riêng'}, headers=H).status_code == 200


def test_sai_pin_tong_moi_ip_khoa_ghep_toi_khi_mo_lai(may_chu):
    """PIN 4 số: sai tổng cộng SAI_TONG_KHOA_GHEP lần từ nhiều IP (mỗi IP dưới mức chặn 12) → ngừng nhận ghép: phiên đóng
    (khoa_vi_sai_pin), PIN phiên + PIN một lần hết tác dụng — kể cả PIN đúng; máy đã ghép KHÔNG bị thu hồi; điện thoại được báo rõ;
    bấm Mở nhận hồ sơ lại → PIN mới, ghép được, đếm lại từ 0; sức khỏe công khai không lộ PIN."""
    from may_chu import thiet_bi
    qt = TestClient(may_chu, base_url=GOC, client=('127.0.0.1', 1))
    p = qt.post('/quan-tri/phien', headers=H).json()
    a = TestClient(may_chu, base_url=GOC, client=('192.168.1.11', 2))
    assert a.post('/api/ghep-noi', json={'pin': p['pin'], 'ten': 'A'}, headers=H).status_code == 200
    pin1 = qt.post('/quan-tri/pin', headers=H).json()['pin']
    sai = next(x for x in ('0000', '1111', '2222') if x not in (p['pin'], pin1))
    lan = iter(range(10 ** 4))

    def thu(pin=sai):
        i = next(lan)
        c = TestClient(may_chu, base_url=GOC, client=(f'10.{i // 2500}.{i // 50 % 50}.{i % 50 + 1}', 100 + i % 50))   # mỗi IP chỉ sai một lần
        return c.post('/api/ghep-noi', json={'pin': pin, 'ten': 'x'}, headers=H)
    for _ in range(thiet_bi.SAI_TONG_KHOA_GHEP - 1):
        assert thu().status_code == 401
    assert qt.get('/quan-tri/phien', headers=H).json()['mo'] is True                         # chưa đủ: vẫn nhận
    r = thu()
    assert r.status_code == 401
    ph = qt.get('/quan-tri/phien', headers=H).json()
    assert ph['mo'] is False and ph['khoa_vi_sai_pin'] is True and 'pin' not in ph
    sk = TestClient(may_chu, base_url=GOC, client=('192.168.1.50', 4)).get('/api/suc-khoe').json()['phien']
    assert sk['mo'] is False and sk['khoa_vi_sai_pin'] is True and 'pin' not in sk
    r = thu(p['pin'])                                                                        # PIN đúng cũng không ghép được
    assert r.status_code == 401 and 'tạm ngừng nhận ghép' in r.json()['loi']
    assert thu(pin1).status_code == 401                                                      # PIN một lần bị bỏ
    assert a.get('/api/toi').status_code == 200                                              # máy đã ghép giữ nguyên
    assert qt.get('/quan-tri/phien', headers=H).json()['so_thiet_bi'] == 1
    moi = qt.post('/quan-tri/phien', headers=H).json()                                       # bấm Mở nhận hồ sơ lại
    assert moi['mo'] is True and len(moi['pin']) == 4 and 'khoa_vi_sai_pin' not in moi
    b = TestClient(may_chu, base_url=GOC, client=('192.168.1.12', 3))
    assert b.post('/api/ghep-noi', json={'pin': moi['pin'], 'ten': 'B'}, headers=H).status_code == 200
    for _ in range(thiet_bi.SAI_TONG_KHOA_GHEP - 1):                                       # đếm lại từ 0 sau khi mở lại
        thu()
    assert qt.get('/quan-tri/phien', headers=H).json()['mo'] is True


def test_cli_dia_ban_giu_goc_du_lieu(monkeypatch, dia_ban_tam, tmp_path, capsys):
    """Lỗi 10/11/2026: --dia-ban gọi config.dat_dia_ban thiếu root → gốc data/ về thư mục dự án, bỏ qua GTDD_DATA_ROOT (máy chủ ghi
    vào data/ thật thay vì cây đang dùng)."""
    from conftest import load_script
    mc = load_script('may_chu_tiep_nhan.py')
    import uvicorn
    nhan = {}
    # main dựng uvicorn.Config rồi Server.run (12/11/2026: cần SSLContext đang nghe để nạp lại chứng chỉ khi máy đổi mạng) — chặn run
    monkeypatch.setattr(uvicorn.Server, 'run', lambda self, sockets=None: nhan.update(app=self.config.app, port=self.config.port, ssl=self.config.ssl))
    from may_chu import mang
    qr = []
    monkeypatch.setattr(mang, 'qr_chu', lambda noi_dung: qr.append(noi_dung) or '')
    mc.main(['--dia-ban', 't/p', '--cong', '8599', '--ip', '127.0.0.1', '--in-qr'])
    assert dia_ban_tam.DATA_ROOT == tmp_path and dia_ban_tam.DIA_BAN == 't/p'
    assert Path(nhan['app'].state.cau_hinh.root) == tmp_path and nhan['port'] == 8599
    # mặc định HTTPS: chứng chỉ tự ký sinh trong data/_he_thong/tiep_nhan/tls của CÂY ĐANG DÙNG, liên kết điện thoại là https://
    ch = nhan['app'].state.cau_hinh
    tls_dir = tmp_path / 'data' / '_he_thong' / 'tiep_nhan' / 'tls'
    vt = ch.tls.van_tay()                  # vân tay CA đi kèm liên kết ghép nối và mã QR --in-qr (fp=); liên kết không PIN thì không
    assert nhan['ssl'] is not None and ch.tls.ngu_canh is nhan['ssl'] and ch.url(pin='1234') == f'https://127.0.0.1:8599/?pin=1234&fp={vt}'
    assert len(vt) == 64 and qr == [f'https://127.0.0.1:8599/?fp={vt}'] and ch.url() == 'https://127.0.0.1:8599/'
    assert sorted(f.name for f in tls_dir.iterdir()) == ['ca.pem', 'ca_khoa.pem', 'may_chu.pem', 'may_chu_khoa.pem']
    # --khong-https: HTTP như trước, không có chứng chỉ để phát
    mc.main(['--dia-ban', 't/p', '--cong', '8599', '--ip', '127.0.0.1', '--khong-https'])
    ch = nhan['app'].state.cau_hinh
    assert nhan['ssl'] is None and ch.tls is None and ch.url() == 'http://127.0.0.1:8599/'
    assert 'chế độ tripod không bật được' in capsys.readouterr().out


def test_cli_tu_choi_che_do_kho(monkeypatch, capsys):
    from conftest import load_script
    mc = load_script('may_chu_tiep_nhan.py')
    monkeypatch.setenv(mc.config.KHO_BACKEND_ENV, 'drive')
    with pytest.raises(SystemExit, match='chế độ máy'):
        mc.main(['--cong', '8599'])
    monkeypatch.setenv(mc.config.KHO_BACKEND_ENV, 'local')
    assert mc.tham_so(['--khong-goi-y-ma', '--in-qr', '--ip', '10.0.0.1']).ip == '10.0.0.1'


def test_khong_co_ip_co_dinh_thi_ma_qr_theo_ip_moi(dia_ban_tam, monkeypatch):
    """Không truyền --ip: liên kết / mã QR dò IP mỗi lần — máy đổi mạng Wi-Fi thì theo IP mới (11/11/2026: máy khởi động ở mạng
    192.168.0.x rồi sang 192.168.100.x, mã QR vẫn trỏ IP cũ, điện thoại quét không vào được). Có --ip thì giữ IP đó."""
    cfg = dia_ban_tam
    cfg.luu_dia_ban('t/p', cfg.DATA_ROOT)
    qt = TestClient(ung_dung.tao_ung_dung(root=cfg.DATA_ROOT, dong_bo=True, root_mau=cfg.PROJECT_ROOT), base_url=GOC, client=('127.0.0.1', 5000))
    ip = {'v': '192.168.0.105'}
    monkeypatch.setattr(ung_dung.mang, 'ip_lan', lambda mac_dinh='127.0.0.1': ip['v'])
    assert qt.post('/quan-tri/phien', headers=H).json()['url'].startswith('http://192.168.0.105:')
    ip['v'] = '192.168.100.103'
    assert qt.get('/quan-tri/phien').json()['url'].startswith('http://192.168.100.103:')
    assert qt.get('/api/suc-khoe').json()['url'].startswith('http://192.168.100.103:')
    co_dinh = TestClient(ung_dung.tao_ung_dung(root=cfg.DATA_ROOT, dong_bo=True, ip='10.0.0.9', root_mau=cfg.PROJECT_ROOT),
                         base_url=GOC, client=('127.0.0.1', 5000))
    assert co_dinh.get('/api/suc-khoe').json()['url'].startswith('http://10.0.0.9:')


def test_may_tinh_mo_lai_dien_thoai_khac_chup_lai_va_lenh_quan_tri(dien_thoai, may_chu, dia_ban_tam):
    """11/11/2026: máy tính Mở lại để chụp → điện thoại KHÁC (ghép nối sau) thấy hồ sơ trong danh sách, chụp lại trang rồi Hoàn tất; sau đó
    hồ sơ lại chỉ của máy chụp ban đầu. Lệnh quản trị sửa hồ sơ: đổi thôn, thay / thêm trang (JPEG base64), xóa trang, thu hồi, hủy."""
    import base64
    dt, qt = dien_thoai
    hs = _tao(dt)
    t1 = _trang(dt, hs['id'], 'GCN', 'op-000000000001').json()['trang']
    assert dt.post(f'/api/ho-so/{hs["id"]}/hoan-tat', json={}, headers=H).json()['trang_thai'] == 'cho_chuyen'
    dt2 = TestClient(may_chu, base_url=GOC, client=('192.168.1.40', 5002))
    pin = qt.post('/quan-tri/pin', headers=H).json()['pin']
    assert dt2.post('/api/ghep-noi', json={'pin': pin, 'ten': 'Máy Hai'}, headers=H).status_code == 200
    assert dt2.get(f'/api/ho-so/{hs["id"]}').status_code == 403 and dt2.get('/api/ho-so').json()['ho_so'] == []
    r = qt.post(f'/quan-tri/ho-so/{hs["id"]}/mo-lai', json={}, headers=H)
    assert r.status_code == 200 and r.json()['trang_thai'] == 'dang_chup' and r.json()['mo_lai'] is True
    ds = dt2.get('/api/ho-so').json()['ho_so']
    assert [h['id'] for h in ds] == [hs['id']] and ds[0]['mo_lai'] is True
    assert _trang(dt2, hs['id'], 'GCN', 'op-000000000002', mau='gray', thay=t1['id']).status_code == 200
    assert _trang(dt2, hs['id'], 'GT', 'op-000000000003').status_code == 200
    assert dt2.post(f'/api/ho-so/{hs["id"]}/hoan-tat', json={}, headers=H).json()['trang_thai'] == 'cho_chuyen'
    assert dt2.get(f'/api/ho-so/{hs["id"]}').status_code == 403 and dt2.get('/api/ho-so').json()['ho_so'] == []
    kho = kho_tam.KhoTam(dia_ban_tam.TIEP_NHAN_DIR)
    assert 'mo_lai' not in kho.doc(hs['id']) and kho.ds_mo_lai() == []
    # quản trị: chỉ từ máy này
    assert dt.post(f'/quan-tri/ho-so/{hs["id"]}/mo-lai', json={}, headers=H).status_code == 403
    assert qt.put(f'/quan-tri/ho-so/{hs["id"]}/thon', json={'thon': 'Chợ Sa'}, headers=H).json()['thon'] == 'Chợ Sa'
    assert qt.put(f'/quan-tri/ho-so/{hs["id"]}/thon', json={'thon': 'Thôn Lạ'}, headers=H).status_code == 409
    jpeg = anh('blue', size=(400, 300))
    than = {'loai': 'GT', 'op': 'gd-0000000000000001', 'rong': 400, 'cao': 300, 'anh_b64': base64.b64encode(jpeg).decode()}
    r = qt.post(f'/quan-tri/ho-so/{hs["id"]}/trang', json=than, headers=H)
    assert r.status_code == 200 and r.json()['so_trang'] == {'GCN': 1, 'GT': 2}
    assert qt.post(f'/quan-tri/ho-so/{hs["id"]}/trang', json={**than, 'anh_b64': '!!'}, headers=H).status_code == 422
    gt2 = next(t for t in kho.doc(hs['id'])['trang'] if t['loai'] == 'GT' and t['stt'] == 2)
    assert (kho.thu_muc(hs['id']) / gt2['tep']).read_bytes() == jpeg                      # không nén lại lần nữa
    assert qt.delete(f'/quan-tri/ho-so/{hs["id"]}/trang/{gt2["id"]}', headers=H).json()['so_trang'] == {'GCN': 1, 'GT': 1}
    gcn = next(t for t in kho.doc(hs['id'])['trang'] if t['loai'] == 'GCN')
    assert qt.delete(f'/quan-tri/ho-so/{hs["id"]}/trang/{gcn["id"]}', headers=H).status_code == 409   # đã Hoàn tất: giữ ít nhất một trang GCN
    assert qt.post(f'/quan-tri/ho-so/{hs["id"]}/thu-hoi', json={}, headers=H).status_code == 409      # chưa chuyển
    assert qt.post(f'/quan-tri/ho-so/{hs["id"]}/chuyen', headers=H).json()['trang_thai'] == 'da_chuyen'
    r = qt.post(f'/quan-tri/ho-so/{hs["id"]}/thu-hoi', json={'chi_tiet': {'thu_muc': 'x', 'phien': []}}, headers=H)
    assert r.status_code == 200 and r.json()['trang_thai'] == 'cho_chuyen' and kho.doc(hs['id'])['chuyen']['thu_hoi']['thu_muc'] == 'x'
    assert qt.delete(f'/quan-tri/ho-so/{hs["id"]}', headers=H).json()['trang_thai'] == 'huy'
    assert kho.doc(hs['id'])['su_kien'][-1] == {'luc': kho.doc(hs['id'])['cap_nhat_luc'], 'loai': 'huy', 'chi_tiet': {'boi': 'giao_dien'}}


def test_ky_bu_tu_dien_thoai(may_chu, dien_thoai, dia_ban_tam, monkeypatch):
    """12/11/2026 — mục "Ký bù đơn đã lưu" trên điện thoại: GET /api/ky-bu liệt kê đơn đã lưu chưa ký (mới trước), POST /api/ky-bu/<id>
    ghép chữ ký vào đơn (ui/core/ky_bu: dựng lại "<Mã> - GCN.pdf" với ngày lưu đơn, bản chưa ký vào _cu_), đơn rời danh sách; ký lần
    hai 409, ảnh không nét 422, đơn lạ 404, chưa ghép nối 401. Dữ liệu giả."""
    import io
    import json
    import sys
    from PIL import Image, ImageDraw
    cfg = dia_ban_tam
    sys.path.insert(0, str(cfg.PROJECT_ROOT / 'ui'))
    from core import don_dang_ky as DD
    from core import so_don as SD
    dt, _ = dien_thoai
    html = []
    monkeypatch.setattr(DD, 'pdf_tu_html', lambda h, **k: html.append(h) or b'%PDF-da-ky')
    cfg.DIA_BAN_PATH.write_text(json.dumps({'ma_xa': '07519'}), encoding='utf-8')
    so = SD.SoDon(cfg.NHAP_DON_DIR)
    dl = {'ho_ten': 'trần thị thử', 'cccd': '', 'dia_chi': 'Thôn Chợ Sa, p, t', 'dien_thoai': '', 'email': '', 'giay_to': ['CCCD', '', ''],
          'thua': '67', 'to': '23', 'dia_chi_thua': 'Thôn Chợ Sa, p, t', 'dien_tich': '100', 'loai_dat': 'ONT', 'thoi_diem': '',
          'thoi_diem_ngay': '', 'thoi_han': '', 'nguon_goc': '', 'cac_thua': []}
    ma = 'CHUACOGIAY_07519_23_67'
    from datetime import datetime
    r = so.tao({'ma': ma, 'thon': 'Chợ Sa', 'mau': 'dat_o', 'ho_ten': 'trần thị thử', 'thua': [{'to': '23', 'thua': '67'}], 'du_lieu': dl,
                'form': None, 'cccd': {}, 'duong_dan': '', 'phien': ''}, luc=datetime(2026, 11, 5, 9, 30))
    da_ky = so.tao({'ma': 'CHUACOGIAY_07519_23_68', 'thon': 'Chợ Sa', 'mau': 'dat_o', 'ho_ten': 'đã ký', 'thua': [], 'du_lieu': dl,
                    'form': None, 'cccd': {}, 'duong_dan': '', 'phien': ''}, anh={'chu_ky': b'x'}, luc=datetime(2026, 11, 5, 9, 31))
    gcn = cfg.thu_muc_nguon_ddk('Chợ Sa', cfg.INPUT_BIEU_MAU_DA_KY) / ma / f'{ma} - GCN.pdf'
    gcn.parent.mkdir(parents=True)
    gcn.write_bytes(b'%PDF-chua-ky')

    assert TestClient(may_chu, base_url=GOC, client=('192.168.1.99', 1)).get('/api/ky-bu').status_code == 401
    ds = dt.get('/api/ky-bu').json()['ds']
    assert ds == [{'id': r['id'], 'ho_ten': 'trần thị thử', 'ma': ma, 'thon': 'Chợ Sa', 'so_thua': 1, 'ngay': '05.11.26'}]   # không có đơn đã ký

    def png(net=True):
        k = Image.new('RGBA', (600, 200), (0, 0, 0, 0))
        if net:
            ImageDraw.Draw(k).line([(30, 150), (200, 40), (380, 170)], fill=(0, 0, 0, 255), width=7)
        b = io.BytesIO()
        k.save(b, 'PNG')
        return b.getvalue()

    x = dt.post(f'/api/ky-bu/{r["id"]}', files={'anh': ('chu_ky.png', png(net=False), 'image/png')}, headers=H)
    assert x.status_code == 422 and 'nét ký' in x.json()['loi'] and gcn.read_bytes() == b'%PDF-chua-ky'
    x = dt.post(f'/api/ky-bu/{r["id"]}', files={'anh': ('chu_ky.png', png(), 'image/png')}, headers=H)
    assert x.status_code == 200, x.text
    assert x.json() == {'ma': ma, 'thon': 'Chợ Sa', 'ho_ten': 'trần thị thử', 'ngay_don': '2026-11-05', 'loi_phien': ''}
    import re
    chu = ' '.join(re.sub(r'<[^>]+>', '', html[0]).split())
    assert gcn.read_bytes() == b'%PDF-da-ky' and 'ngày 05 tháng 11 năm 2026' in chu and html[0].count('<img') == 1
    ban_ghi = so.doc(r['id'])
    assert ban_ghi['anh'] == ['chu_ky'] and ban_ghi['su_kien'][-1]['chi_tiet']['nguon'] == 'điện thoại Máy Thắng'
    cu = so.thu_muc(r['id']) / ban_ghi['su_kien'][-1]['chi_tiet']['cu'] / ma / gcn.name
    assert cu.read_bytes() == b'%PDF-chua-ky'
    assert dt.get('/api/ky-bu').json()['ds'] == []
    assert dt.post(f'/api/ky-bu/{r["id"]}', files={'anh': ('chu_ky.png', png(), 'image/png')}, headers=H).status_code == 409
    assert dt.post(f'/api/ky-bu/{da_ky["id"]}', files={'anh': ('chu_ky.png', png(), 'image/png')}, headers=H).status_code == 409
    assert dt.post('/api/ky-bu/20200101_000000_abcd', files={'anh': ('chu_ky.png', png(), 'image/png')}, headers=H).status_code == 404


def test_trang_dien_thoai_moi_khung_ky_nam_trong_khoi_ky_du_phan():
    """13/11/2026 — ký toàn màn hình: app.js (taoKhungKy) tìm khối .khoi-ky quanh mỗi khung ký và nút [data-ky-mo] trong khối ngay lúc
    nạp trang; thiếu một trong hai là cả trang điện thoại không chạy. Mỗi <canvas class="o-ky"> nằm trong một khối riêng, khối có đúng
    một nút Ký toàn màn hình và hai nút Ký lại / Gửi chữ ký."""
    from html.parser import HTMLParser
    goc = Path(ung_dung.config.PROJECT_ROOT) / 'data' / 'templates' / 'may_chu'
    khoi = {}                                                    # số thứ tự khối → {'canvas': [...], 'mo': n, 'nut': [...]}

    class Doc(HTMLParser):
        RONG = {'meta', 'link', 'input', 'img', 'br', 'hr'}

        def __init__(self):
            super().__init__()
            self.chong, self.dem = [], 0

        def handle_starttag(self, the, tt):
            tt = dict(tt)
            lop = (tt.get('class') or '').split()
            la_khoi = 'khoi-ky' in lop
            if la_khoi:
                self.dem += 1
                khoi[self.dem] = {'canvas': [], 'mo': 0, 'nut': []}
            trong = self.dem if la_khoi else next((k for _, k in reversed(self.chong) if k), 0)
            if the == 'canvas' and 'o-ky' in lop:
                assert trong, f'khung ký #{tt.get("id")} nằm ngoài khối .khoi-ky'
                khoi[trong]['canvas'].append(tt.get('id'))
            if trong and 'data-ky-mo' in tt:
                khoi[trong]['mo'] += 1
            if trong and the == 'button' and tt.get('id'):
                khoi[trong]['nut'].append(tt['id'])
            if the not in self.RONG:
                self.chong.append((the, trong))

        def handle_endtag(self, the):
            while self.chong and self.chong.pop()[0] != the:
                pass

    Doc().feed((goc / 'index.html').read_text(encoding='utf-8'))
    assert sorted(k['canvas'] for k in khoi.values()) == [['o-ky'], ['o-ky-bu']]
    assert all(k['mo'] == 1 for k in khoi.values())
    assert sorted(k['nut'] for k in khoi.values()) == [['nut-ky-bu-lai', 'nut-ky-bu-gui'], ['nut-ky-lai', 'nut-ky-gui']]
    js = (goc / 'app.js').read_text(encoding='utf-8')
    assert "taoKhungKy($('#o-ky'), 'man-don')" in js and "taoKhungKy($('#o-ky-bu'), 'man-ky-bu-ky')" in js
    css = (goc / 'style.css').read_text(encoding='utf-8')
    assert all(lop in css and lop in js for lop in ('ky-toan-man', 'ky-xoay', 'dang-ky-toan-man', 'co-net'))


def test_trang_dien_thoai_thu_nho_anh_dung_co_may_chu_luu():
    """14/11/2026 — trang điện thoại thu nhỏ ảnh GCN / GT trước khi gửi (anhGui): cạnh CANH_GUI phải bằng config.MAY_CHU_CANH_ANH —
    nhỏ hơn là trang lưu lại kém đi, lớn hơn là gửi thừa dữ liệu. guiTrang (gửi ngay và khay) gửi bản thu nhỏ, làm một lần."""
    goc = Path(ung_dung.config.PROJECT_ROOT) / 'data' / 'templates' / 'may_chu'
    js = (goc / 'app.js').read_text(encoding='utf-8')
    m = re.search(r'^const CANH_GUI = (\d+);$', js, re.M)
    assert m and int(m.group(1)) == ung_dung.config.MAY_CHU_CANH_ANH
    than = js[js.index('async function guiTrang(c)'):]
    than = than[:than.index('\n}\n')]
    assert 'c.gui = await anhGui(c.file)' in than and "fd.append('anh', c.gui," in than


def anh_net(size=(2000, 1500), nen=250, he_so=1.0):
    """Trang có nét mảnh dày đặc như chữ in (nét, sáng, 3 triệu điểm) — he_so < 1 làm tối cả ảnh."""
    from PIL import ImageDraw
    im = Image.new('RGB', size, (nen,) * 3)
    ve = ImageDraw.Draw(im)
    for y in range(20, size[1], 14):
        for x in range(20, size[0] - 60, 90):
            ve.line([(x, y), (x + 60, y)], fill=(20, 20, 20), width=2)
    if he_so != 1.0:
        im = im.point(lambda v: int(v * he_so))
    ra = io.BytesIO()
    im.save(ra, 'JPEG', quality=92)
    return ra.getvalue()


def test_nhan_chat_luong_trang_it_diem_anh_mo_toi(dien_thoai, dia_ban_tam):
    """13/11/2026 — máy chủ chấm mỗi trang lúc nhận (anh.cham_anh): trang nét, sáng, đủ điểm ảnh không có 'canh_bao'; ảnh nhỏ / trơn /
    làm mờ / tối có lời nhắc tương ứng. Lời nhắc ghi vào ho_so.json, trả ở phản hồi gửi trang lẫn GET hồ sơ; không chặn Hoàn tất."""
    from PIL import ImageFilter
    from may_chu import anh as ANH
    dt, _ = dien_thoai
    hs = _tao(dt)
    tot = _trang(dt, hs['id'], 'GCN', 'op-cl-0000000001', du_lieu=anh_net()).json()['trang']
    assert 'canh_bao' not in tot and tot['rong'] * tot['cao'] == 3_000_000
    nho = _trang(dt, hs['id'], 'GCN', 'op-cl-0000000002', du_lieu=anh('white', size=(1600, 1200))).json()['trang']
    assert nho['canh_bao'] == ['ít điểm ảnh, đưa máy lại gần', 'ảnh mờ']               # 1,92 triệu điểm < 2,0; ảnh trơn không có nét nào
    mo = io.BytesIO()
    Image.open(io.BytesIO(anh_net())).filter(ImageFilter.GaussianBlur(6)).save(mo, 'JPEG', quality=90)
    assert _trang(dt, hs['id'], 'GCN', 'op-cl-0000000003', du_lieu=mo.getvalue()).json()['trang']['canh_bao'] == ['ảnh mờ']
    assert _trang(dt, hs['id'], 'GT', 'op-cl-0000000004', du_lieu=anh_net(he_so=0.3)).json()['trang']['canh_bao'] == ['ảnh tối']
    the = _trang(dt, hs['id'], 'GT', 'op-cl-0000000005', du_lieu=anh_net(size=(1000, 640))).json()['trang']
    assert 'canh_bao' not in the                                                        # GT: 0,64 triệu điểm vẫn đủ (ngưỡng 0,5)
    xem = dt.get(f'/api/ho-so/{hs["id"]}').json()['trang']
    assert [t.get('canh_bao') for t in xem] == [None, ['ít điểm ảnh, đưa máy lại gần', 'ảnh mờ'], ['ảnh mờ'], ['ảnh tối'], None]
    kho = kho_tam.KhoTam(dia_ban_tam.TIEP_NHAN_DIR)
    assert [t.get('canh_bao') for t in kho.doc(hs['id'])['trang']] == [t.get('canh_bao') for t in xem]
    assert dt.post(f'/api/ho-so/{hs["id"]}/hoan-tat', json={}, headers=H).json()['trang_thai'] == 'cho_chuyen'
    assert ANH.cham_anh(b'khong phai anh', 'GCN', 2500, 1800) == []                     # không đo được: không nhắc, không ném lỗi
    assert ANH.DIEM_ANH_IT == {'GCN': 2.0, 'GT': 0.5} and ANH.NGUONG_NET == 40 and ANH.NGUONG_TOI == 110


def test_thieu_theo_so_trang():
    def hs(gcn, gt):
        return {'trang': [{'loai': 'GCN'}] * gcn + [{'loai': 'GT'}] * gt}
    assert [kho_tam.thieu(hs(*c)) for c in ((0, 0), (1, 0), (2, 0), (2, 1), (2, 2), (1, 3), (3, 4))] == [
        'thiếu GCN · thiếu GT', 'GCN mới 1 trang · thiếu GT', 'thiếu GT', 'GT lẻ mặt', '', 'GCN mới 1 trang · GT lẻ mặt', '']


def test_dien_thoai_tu_mo_lai_chup_bo_sung(dien_thoai, may_chu, dia_ban_tam):
    """13/11/2026 — chụp bổ sung không cần máy tính: /api/ho-so/bo-sung liệt kê hồ sơ hôm nay đã Hoàn tất chưa chuyển của MỌI điện
    thoại (hồ sơ còn thiếu đứng trước, kèm 'thieu', tên máy chụp, 'cua_toi'); điện thoại nào đã ghép nối cũng POST mo-lai được → hồ sơ về
    Đang chụp + cờ mo_lai, chụp thêm rồi Hoàn tất. Hồ sơ đang chụp / đã chuyển → 409; rev cũ → 409; chưa ghép nối → 401."""
    dt, qt = dien_thoai
    du = _tao(dt)
    for i, loai in enumerate(('GCN', 'GCN', 'GT', 'GT')):
        assert _trang(dt, du['id'], loai, f'op-du-000000000{i}').status_code == 200
    assert dt.put(f'/api/ho-so/{du["id"]}/ma', json={'ma': 'AB 12345678'}, headers=H).status_code == 200   # máy đọc giả cho mọi bìa cùng một mã
    assert dt.post(f'/api/ho-so/{du["id"]}/hoan-tat', json={}, headers=H).json()['trang_thai'] == 'cho_chuyen'
    thieu = _tao(dt, 'Chợ Sa')
    assert _trang(dt, thieu['id'], 'GCN', 'op-th-0000000001').status_code == 200
    assert dt.post(f'/api/ho-so/{thieu["id"]}/hoan-tat', json={}, headers=H).json()['trang_thai'] == 'cho_chuyen'
    dang = _tao(dt)                                                                     # đang chụp: không vào danh sách bổ sung
    dt2 = TestClient(may_chu, base_url=GOC, client=('192.168.1.40', 5002))
    assert dt2.get('/api/ho-so/bo-sung').status_code == 401
    pin = qt.post('/quan-tri/pin', headers=H).json()['pin']
    assert dt2.post('/api/ghep-noi', json={'pin': pin, 'ten': 'Máy Hai'}, headers=H).status_code == 200
    ds = dt2.get('/api/ho-so/bo-sung').json()['ho_so']
    assert [(h['id'], h['thieu'], h['thiet_bi'], h['cua_toi']) for h in ds] == [
        (thieu['id'], 'GCN mới 1 trang · thiếu GT', 'Máy Thắng', False), (du['id'], '', 'Máy Thắng', False)]
    assert [h['cua_toi'] for h in dt.get('/api/ho-so/bo-sung').json()['ho_so']] == [True, True]
    assert {h['id']: h['thieu'] for h in dt.get('/api/ho-so').json()['ho_so']}[thieu['id']] == 'GCN mới 1 trang · thiếu GT'
    assert dt2.post(f'/api/ho-so/{dang["id"]}/mo-lai', json={}, headers=H).status_code == 409          # đang chụp của máy khác
    assert dt2.post(f'/api/ho-so/{thieu["id"]}/mo-lai', json={'rev': 0}, headers=H).status_code == 409     # rev cũ
    r = dt2.post(f'/api/ho-so/{thieu["id"]}/mo-lai', json={'rev': ds[0]['rev']}, headers=H)
    assert r.status_code == 200 and r.json()['trang_thai'] == 'dang_chup' and r.json()['mo_lai'] is True
    kho = kho_tam.KhoTam(dia_ban_tam.TIEP_NHAN_DIR)
    assert kho.doc(thieu['id'])['su_kien'][-1]['chi_tiet'] == {'boi': 'Máy Hai'}
    assert [h['id'] for h in dt2.get('/api/ho-so/bo-sung').json()['ho_so']] == [du['id']]
    assert _trang(dt2, thieu['id'], 'GT', 'op-bs-0000000001').status_code == 200
    assert dt2.post(f'/api/ho-so/{thieu["id"]}/hoan-tat', json={}, headers=H).json()['trang_thai'] == 'cho_chuyen'
    assert dt2.get('/api/ho-so/bo-sung').json()['ho_so'][0]['thieu'] == 'GCN mới 1 trang · GT lẻ mặt'
    assert qt.post(f'/quan-tri/ho-so/{du["id"]}/chuyen', headers=H).json()['trang_thai'] == 'da_chuyen'
    r = dt.post(f'/api/ho-so/{du["id"]}/mo-lai', json={}, headers=H)
    assert r.status_code == 409 and 'Thu hồi' in r.json()['loi']
    assert dt.post('/api/ho-so/20261113_000000_xxxx_0000/mo-lai', json={}, headers=H).status_code == 404


def test_dung_gt_cua_ho_so_khac(dien_thoai, may_chu, dia_ban_tam):
    """13/11/2026 — Dùng GT của hồ sơ khác: GET /api/ho-so/{id}/nguon-gt liệt kê hồ sơ hôm nay có GT của mọi điện thoại (mã, thôn, số
    trang GT, tên máy); POST /api/ho-so/{id}/gt-tu/{id_khac} chép GT → hồ sơ gọn kèm gt_chep_tu; hồ sơ đã có GT / nguồn không có GT →
    409 câu tiếng Việt; hồ sơ đích của máy khác → 403; chưa ghép nối → 401; ảnh nhỏ của trang chép xem được."""
    dt, qt = dien_thoai
    nguon = _tao(dt)
    for i, loai in enumerate(('GCN', 'GT', 'GT')):
        assert _trang(dt, nguon['id'], loai, f'op-ng-000000000{i}').status_code == 200
    dt2 = TestClient(may_chu, base_url=GOC, client=('192.168.1.40', 5002))
    pin = qt.post('/quan-tri/pin', headers=H).json()['pin']
    assert dt2.post('/api/ghep-noi', json={'pin': pin, 'ten': 'Máy Hai'}, headers=H).status_code == 200
    dich = _tao(dt2, 'Chợ Sa')
    assert _trang(dt2, dich['id'], 'GCN', 'op-dc-0000000001').status_code == 200
    ds = dt2.get(f'/api/ho-so/{dich["id"]}/nguon-gt').json()['ho_so']
    assert [(h['id'], h['ma'], h['thon'], h['so_gt'], h['thiet_bi'], h['cua_toi']) for h in ds] == [
        (nguon['id'], 'AA 00305474', 'An Đức', 2, 'Máy Thắng', False)]
    assert dt.get(f'/api/ho-so/{dich["id"]}/nguon-gt').status_code == 403                   # hồ sơ đích của máy khác
    assert dt.post(f'/api/ho-so/{dich["id"]}/gt-tu/{nguon["id"]}', json={}, headers=H).status_code == 403
    assert TestClient(may_chu, base_url=GOC).post(f'/api/ho-so/{dich["id"]}/gt-tu/{nguon["id"]}', json={}, headers=H).status_code == 401
    r = dt2.post(f'/api/ho-so/{nguon["id"]}/gt-tu/{dich["id"]}', json={}, headers=H)
    assert r.status_code == 403
    r = dt.post(f'/api/ho-so/{nguon["id"]}/gt-tu/{dich["id"]}', json={}, headers=H)           # hồ sơ đã có GT
    assert r.status_code == 409 and 'đã có trang GT' in r.json()['loi']
    rev = dt2.get(f'/api/ho-so/{dich["id"]}').json()['rev']
    r = dt2.post(f'/api/ho-so/{dich["id"]}/gt-tu/{nguon["id"]}', json={'rev': rev}, headers=H)
    assert r.status_code == 200, r.text
    hs = r.json()
    assert hs['gt_chep_tu'] == nguon['id'] and hs['so_trang'] == {'GCN': 1, 'GT': 2} and hs['thieu'] == 'GCN mới 1 trang'
    t = next(t for t in hs['trang'] if t['loai'] == 'GT')
    r = dt2.get(f'/api/ho-so/{dich["id"]}/trang/{t["id"]}/thu-nho')
    assert r.status_code == 200 and r.content[:2] == b'\xff\xd8'
    assert dt2.post(f'/api/ho-so/{dich["id"]}/gt-tu/{nguon["id"]}', json={}, headers=H).json()['rev'] == hs['rev']   # gửi lại: không chép lần hai
    khong_gt = _tao(dt)
    r = dt.post(f'/api/ho-so/{khong_gt["id"]}/gt-tu/{khong_gt["id"]}', json={}, headers=H)
    assert r.status_code == 409 and r.json()['loi'] == 'Chọn một hồ sơ khác để lấy GT'
    assert dt.post(f'/api/ho-so/{khong_gt["id"]}/gt-tu/20261113_000000_xxxx_0000', json={}, headers=H).status_code == 404
    assert {h['id'] for h in dt.get(f'/api/ho-so/{khong_gt["id"]}/nguon-gt').json()['ho_so']} == {nguon['id'], dich['id']}
    kho = kho_tam.KhoTam(dia_ban_tam.TIEP_NHAN_DIR)
    assert kho.doc(dich['id'])['su_kien'][-1]['chi_tiet']['tu'] == nguon['id']


def test_trang_dien_thoai_moi_id_app_js_goi_deu_co_trong_index_html():
    """app.js gắn sự kiện bằng $('#id') ngay lúc nạp: một id không có trong index.html là cả trang điện thoại không chạy (13/11/2026 thêm
    nút Hoàn tất + hồ sơ kế tiếp, Mở lại để chụp bổ sung, màn Chụp bổ sung)."""
    import re
    goc = Path(ung_dung.config.PROJECT_ROOT) / 'data' / 'templates' / 'may_chu'
    js, html = (goc / 'app.js').read_text(encoding='utf-8'), (goc / 'index.html').read_text(encoding='utf-8')
    co = set(re.findall(r'\bid="([\w-]+)"', html))
    goi = set(re.findall(r"\$\('#([\w-]+)'", js))
    assert {'nut-hoan-tat-ke', 'nut-hoan-tat', 'nut-mo-lai', 'nut-vao-bo-sung', 'ds-bo-sung', 'trong-bo-sung', 'chi-doc'} <= goi
    assert {'buoc-ho-so', 'nut-gt-khac', 'khung-gt-khac', 'ds-gt-khac', 'trong-gt-khac', 'nut-thoi-gt-khac'} <= goi   # đợt C 13/11/2026
    assert goi - co == set()
    assert 'id="man-bo-sung"' in html and "hienMan('man-bo-sung')" in js
    # dòng bước, phản hồi khi ảnh gửi xong, hỏi lại khi rời trang còn ảnh chưa gửi
    assert "'Bước 1/2 · Chụp GCN (bìa trước)'" in js and '`Bước 2/2 · Chụp GT${' in js
    assert 'navigator.vibrate' in js and 'createOscillator' in js and "addEventListener('beforeunload'" in js
    assert '/gt-tu/' in js and 'Kiểm đúng người' in js



def test_trang_dien_thoai_muot_va_chup_nhieu_gui_mot_luot():
    """14/11/2026 (học CamScan): màu rê chuột chỉ trong @media (hover: hover); nút lún scale(.97) khi nhấn + touchstart rỗng cho Safari;
    bấm là khóa (khoaNut), chỉ mờ khi chờ quá 0,2 giây; ô chữ ≥ 16 px; nút ≥ 44 px; nút quay lại mũi tên tròn; ô tích "Chụp nhiều ảnh
    rồi gửi một lượt" (nhớ localStorage) — khay ảnh nhỏ 240 px theo nhóm, thanh "Gửi N ảnh", 409 nạp lại rồi thử một lần, chặn rời màn /
    Hoàn tất khi khay còn ảnh."""
    import re
    goc = Path(ung_dung.config.PROJECT_ROOT) / 'data' / 'templates' / 'may_chu'
    js, html, css = ((goc / f).read_text(encoding='utf-8') for f in ('app.js', 'index.html', 'style.css'))
    luat = re.sub(r'/\*.*?\*/', '', css, flags=re.S)                                    # bỏ chú thích
    truoc, hover = luat.split('@media (hover: hover)', 1)
    assert ':hover' in hover[:hover.index('}\n}') + 3] and ':hover' not in truoc + hover[hover.index('}\n}') + 3:]
    assert 'transform: scale(.97)' in css and "document.addEventListener('touchstart', () => {}, { passive: true })" in js
    assert "setTimeout(() => nut.classList.add('dang-cho'), 200)" in js and '.nut.dang-cho:disabled' in css
    assert 'font-size: max(16px, 1em)' in css and '.the .nut { min-height: var(--cao-nut)' in css and '--cao-nut: 44px' in css
    nut_thap = [m[0] for m in re.finditer(r'[^{}]*(?:\.nut|lien-ket)[^{}]*\{[^}]*min-height:\s*(?:3\d|[12]\d)px', luat)]
    assert not nut_thap and '.don-xem-dau .nut-phang { min-height: var(--cao-nut)' in css      # không còn nút thấp hơn 44 px
    assert 'class="nut-ve" id="nut-ve" aria-label="Quay lại"' in html and '<svg' in html.split('id="nut-ve"')[1][:80]
    # chụp nhiều rồi gửi một lượt
    assert 'Chụp nhiều ảnh rồi gửi một lượt' in html
    assert all(x in html for x in ('data-khay="GCN"', 'data-khay="GT"', 'id="thanh-gui"', 'id="nut-gui-khay"'))
    assert "KHOA_CHUP_NHIEU = 'gtdd_chup_nhieu'" in js and "createImageBitmap(c.file, { resizeWidth: 240" in js
    assert 'if (e.status !== 409) throw e;' in js and '`Đã gửi ${da}/${tong} ảnh.' in js and 'Gửi ${cua.length} ảnh' in js
    assert "if (st.man === 'man-ho-so' && !roiKhay()) return;" in js and 'ảnh trong khay chưa gửi — bấm' in js
    assert '!st.cho.length && !khay.ds.length' in js                                    # đóng tab khi khay còn ảnh: trình duyệt hỏi lại
    assert '.thanh-gui { position: sticky; bottom: 0;' in css

def test_quan_tri_sua_trang_doi_nhom_va_doc_lai_bia(dien_thoai, dia_ban_tam, monkeypatch):
    """13/11/2026 (bản 1.5, kế hoạch giai đoạn 2 mục 8): /quan-tri/…/trang/{id}/sua và /doi-nhom; bìa đổi → đọc lại mã từ bìa mới."""
    dt, qt = dien_thoai
    hs = _tao(dt)
    g1 = _trang(dt, hs['id'], 'GCN', 'op-000000000011', mau='red').json()['trang']
    g2 = _trang(dt, hs['id'], 'GCN', 'op-000000000012', mau='blue').json()['trang']
    assert dt.post(f'/api/ho-so/{hs["id"]}/hoan-tat', json={}, headers=H).json()['trang_thai'] == 'cho_chuyen'
    doc = []
    monkeypatch.setattr(G, 'doc_ma', lambda jpeg, luong=2, dong=None: doc.append(jpeg) or {
        'ma': 'BB 11111111', 'can_kiem': False, 'ung_vien': ['BB 11111111'], 'ly_do': '', 'phieu': {}})
    r = qt.post(f'/quan-tri/ho-so/{hs["id"]}/trang/{g1["id"]}/sua', json={'viec': 'xoay_phai'}, headers=H)
    assert r.status_code == 200 and not doc                                     # xoay: bìa không đổi, không đọc lại
    r = qt.post(f'/quan-tri/ho-so/{hs["id"]}/trang/{g2["id"]}/sua', json={'viec': 'len'}, headers=H)
    kho = kho_tam.KhoTam(dia_ban_tam.TIEP_NHAN_DIR)
    assert r.status_code == 200 and len(doc) == 1 and kho.doc(hs['id'])['ma'] == 'BB 11111111'
    assert [t['id'] for t in kho.doc(hs['id'])['trang']] == [g2['id'], g1['id']] and kho.doc(hs['id'])['trang'][1]['xoay'] == 90
    assert qt.post(f'/quan-tri/ho-so/{hs["id"]}/trang/{g2["id"]}/sua', json={'viec': 'xoay'}, headers=H).status_code == 422
    assert qt.post(f'/quan-tri/ho-so/{hs["id"]}/doi-nhom', json={}, headers=H).status_code == 409      # chưa có GT: GCN sẽ trống
    assert qt.post(f'/quan-tri/ho-so/{hs["id"]}/trang/{g2["id"]}/sua', json={'viec': 'len', 'rev': 1}, headers=H).status_code == 409
    assert dt.post(f'/quan-tri/ho-so/{hs["id"]}/doi-nhom', json={}, headers=H).status_code == 403      # chỉ từ máy này
    assert qt.get('/api/suc-khoe').json()['phien_ban'] == '1.6'


def test_quan_tri_nan_trang_doc_lai_bia_da_nan(dien_thoai, dia_ban_tam, monkeypatch):
    """14/11/2026 (bản 1.6, học CamScan "Chỉnh bốn góc"): /quan-tri/…/trang/{id}/nan ghi góc theo ảnh gốc; bìa đổi hình → đọc lại mã từ
    ảnh ĐÃ NẮN; góc sai 422; null bỏ nắn; chỉ từ máy này."""
    dt, qt = dien_thoai
    hs = _tao(dt)
    g1 = _trang(dt, hs['id'], 'GCN', 'op-000000000021', mau='red').json()['trang']
    doc = []
    monkeypatch.setattr(G, 'doc_ma', lambda jpeg, luong=2, dong=None: doc.append(jpeg) or {
        'ma': 'BB 22222222', 'can_kiem': False, 'ung_vien': ['BB 22222222'], 'ly_do': '', 'phieu': {}})
    goc = [[0.0, 0.0], [0.5, 0.0], [0.5, 1.0], [0.0, 1.0]]
    r = qt.post(f'/quan-tri/ho-so/{hs["id"]}/trang/{g1["id"]}/nan', json={'goc': goc}, headers=H)
    assert r.status_code == 200, r.text
    kho = kho_tam.KhoTam(dia_ban_tam.TIEP_NHAN_DIR)
    assert kho.doc(hs['id'])['trang'][0]['goc'] == goc and kho.doc(hs['id'])['ma'] == 'BB 22222222'
    from PIL import Image
    w, h = Image.open(io.BytesIO(doc[-1])).size
    assert abs(w * 2 - g1['rong']) <= 4 and h == g1['cao']                              # đọc mã trên nửa trái đã nắn
    r = qt.post(f'/quan-tri/ho-so/{hs["id"]}/trang/{g1["id"]}/nan', json={'goc': goc[::-1]}, headers=H)
    assert r.status_code == 422 and 'trái trên' in r.json()['loi']
    assert qt.post(f'/quan-tri/ho-so/{hs["id"]}/trang/{g1["id"]}/nan', json={'goc': None}, headers=H).status_code == 200
    assert 'goc' not in kho.doc(hs['id'])['trang'][0]
    assert dt.post(f'/quan-tri/ho-so/{hs["id"]}/trang/{g1["id"]}/nan', json={'goc': goc}, headers=H).status_code == 403
