"""Bốn điểm của rà soát bảo mật 12/11/2026 (máy chủ tiếp nhận cổng 8510 + thư mục tạm của dự án): (1) header Host phải là địa chỉ
của chính máy chủ; (2) thư mục tạm gtdd_anh_* / gtdd_don_* sót được dọn; (3) ảnh khai quá nhiều điểm bị từ chối trước khi giải mã;
(4) lỗi không do dự án viết câu thành câu cố định, không lộ đường dẫn. Chỉ dữ liệu giả (ảnh PIL, tên tài khoản bịa)."""

import http.client
import inspect
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import ImageFile

import config
from conftest import load_script
from may_chu import anh as ANH
from may_chu import cccd, kho_tam, mang, ung_dung
from test_may_chu_api import GOC, H, _tao, _trang, anh, dien_thoai, may_chu  # noqa: F401 — fixture máy chủ + điện thoại đã ghép nối

CONG = config.MAY_CHU_CONG


def _khach(app, host, may=('127.0.0.1', 5000)):
    return TestClient(app, base_url=f'http://{host}', client=may)


# ---------------------------------------------------------------- (1) header Host
def test_host_la_bi_tu_choi_ca_get_lan_post(may_chu, monkeypatch):  # noqa: F811
    """Trang web lạ trên chính máy chủ trỏ tên miền của nó về 127.0.0.1:8510 (DNS rebinding): Host là tên miền đó → 403 ở MỌI tuyến,
    kể cả phần quản trị gọi từ 127.0.0.1 có đủ X-GTDD; sai cổng / thiếu cổng / IP không phải của máy cũng 403."""
    monkeypatch.setattr(mang, 'ip_lan', lambda mac_dinh='127.0.0.1': '192.168.1.9')
    for host in ('trang-la.example', f'trang-la.example:{CONG}', f'127.0.0.1.trang-la.example:{CONG}', 'testserver', '127.0.0.1',
                 f'127.0.0.1:{CONG + 1}', f'localhost.:{CONG}'):
        la = _khach(may_chu, host)
        for r in (la.get('/'), la.get('/tinh/app.js'), la.get('/api/suc-khoe'), la.get('/quan-tri/phien'), la.get('/quan-tri/qr.png'),
                  la.post('/quan-tri/pin', headers=H), la.post('/quan-tri/phien', headers=H), la.delete('/quan-tri/phien', headers=H),
                  la.post('/api/ghep-noi', json={'pin': '0000', 'ten': 'x'}, headers=H)):
            assert r.status_code == 403 and r.json() == {'loi': ung_dung.CAU_SAI_HOST}, (host, r.request.url)
    ch = may_chu.state.cau_hinh
    assert not ch.so.phien().get('mo')                                        # không lệnh mở phiên nào tới được ứng dụng
    assert not ch.host_dung(f'10.9.9.9:{CONG}', '127.0.0.1')                  # IP không phải của máy (kết nối đi tới 127.0.0.1)


def test_host_dung_van_nhu_cu(may_chu):  # noqa: F811
    """localhost / 127.0.0.1 / [::1] / IP cố định của máy chủ (--ip), kèm đúng cổng: mọi thứ như trước."""
    for host in (f'127.0.0.1:{CONG}', f'localhost:{CONG}', f'LOCALHOST:{CONG}', f'[::1]:{CONG}', f'192.168.1.9:{CONG}'):
        c = _khach(may_chu, host)
        assert c.get('/api/suc-khoe').json()['ok'] is True, host
        assert c.post('/quan-tri/pin').status_code == 403                    # vẫn cần X-GTDD
        assert len(c.post('/quan-tri/pin', headers=H).json()['pin']) == config.MAY_CHU_PIN_SO, host
    xa = _khach(may_chu, f'192.168.1.9:{CONG}', may=('192.168.1.23', 5001))      # điện thoại trong mạng LAN: quản trị vẫn chỉ máy này
    assert xa.get('/api/suc-khoe').status_code == 200 and xa.post('/quan-tri/pin', headers=H).status_code == 403


def test_host_theo_ip_lan_hien_hanh_va_dia_chi_ket_noi(may_chu, monkeypatch):  # noqa: F811
    """Không --ip: Host phải là IP LAN đang dò được — máy đổi mạng Wi-Fi thì IP mới nhận ngay, IP cũ thôi nhận. Máy nhiều card mạng:
    Host là chính địa chỉ IP mà kết nối đi tới cũng nhận (tên miền thì không bao giờ)."""
    ip = ['192.168.1.9']
    monkeypatch.setattr(mang, 'ip_lan', lambda mac_dinh='127.0.0.1': ip[0])
    ch = may_chu.state.cau_hinh
    ch.ip = None

    def dung(dia_chi):                 # kết nối đi tới 127.0.0.1 (TestClient thì lấy luôn tên trong URL làm địa chỉ kết nối nên gọi thẳng)
        return ch.host_dung(f'{dia_chi}:{CONG}', '127.0.0.1')
    assert dung('192.168.1.9') and not dung('10.0.0.7')
    assert _khach(may_chu, f'192.168.1.9:{CONG}').get('/api/suc-khoe').status_code == 200
    ip[0] = '10.0.0.7'
    assert dung('10.0.0.7') and not dung('192.168.1.9')
    assert _khach(may_chu, f'10.0.0.7:{CONG}').get('/api/suc-khoe').status_code == 200
    assert ch.host_dung(f'172.16.5.4:{CONG}', '172.16.5.4') and not ch.host_dung(f'172.16.5.4:{CONG}', '172.16.5.5')
    assert not ch.host_dung(f'trang-la.example:{CONG}', 'trang-la.example') and not ch.host_dung(None) and not ch.host_dung('')
    assert ung_dung.tach_host('[::1]:8510') == ('::1', '8510') and ung_dung.tach_host('A.vn') == ('a.vn', '')


def test_cau_noi_goi_duoc_va_host_la_bi_chan_tren_uvicorn_that(dia_ban_tam, monkeypatch):
    """Máy chủ tiếp nhận chạy HTTP thật ở cổng tạm: cầu nối của máy chủ giao diện (ui/api/cau_tiep_nhan.py, gọi 127.0.0.1:<cổng>) vẫn
    gọi được cả phần quản trị; cùng kết nối 127.0.0.1 mà Host là tên miền lạ → 403."""
    import uvicorn

    from api import cau_tiep_nhan as CTN
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    cong = s.getsockname()[1]
    s.close()
    cfg = dia_ban_tam
    monkeypatch.setattr(mang, 'ip_lan', lambda mac_dinh='127.0.0.1': '192.168.1.9')
    app = ung_dung.tao_ung_dung(root=cfg.DATA_ROOT, dong_bo=True, cong=cong, root_mau=cfg.PROJECT_ROOT)
    sv = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=cong, log_level='critical', ws='none', lifespan='on',
                                       timeout_graceful_shutdown=1))
    t = threading.Thread(target=sv.run, daemon=True)
    t.start()

    def tho(host, path):
        c = http.client.HTTPConnection('127.0.0.1', cong, timeout=5)
        try:
            c.putrequest('GET', path, skip_host=True)
            c.putheader('Host', host)
            c.endheaders()
            r = c.getresponse()
            return r.status, r.read().decode('utf-8')
        finally:
            c.close()
    try:
        for _ in range(100):
            if sv.started:
                break
            time.sleep(0.05)
        monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(cong))
        b = CTN.TiepNhanBridge(cfg.DATA_ROOT)
        assert b.goi('/api/suc-khoe')[0] == 200 and b.suc_khoe(nho=False)[0] == 'chay'
        ma, p = b.goi('/quan-tri/phien', 'POST', {})
        assert ma == 200 and p['mo'] and b.goi('/quan-tri/phien', 'DELETE')[0] == 200
        for path in ('/quan-tri/phien', '/api/suc-khoe'):
            assert tho(f'127.0.0.1:{cong}', path)[0] == 200
            for la in (f'trang-la.example:{cong}', f'10.9.9.9:{cong}', f'127.0.0.1:{cong + 1}', 'localhost'):
                ma, than = tho(la, path)
                assert ma == 403 and ung_dung.CAU_SAI_HOST in than and 'pin' not in than, la
    finally:
        sv.should_exit = True
        t.join(5)


# ---------------------------------------------------------------- (2) thư mục tạm sót
def _cu(p, gio=2):
    t = time.time() - gio * 3600
    os.utime(p, (t, t))


def test_don_thu_muc_tam_sot_chi_xoa_thu_muc_cu_dung_tien_to(tmp_path, monkeypatch):
    tam = tmp_path / 'temp'
    tam.mkdir()
    cu_anh, cu_don, moi = tam / 'gtdd_anh_abc123', tam / 'gtdd_don_xyz789', tam / 'gtdd_anh_dang_chay'
    (cu_anh / 'con').mkdir(parents=True)
    (cu_anh / 'con' / 'a_p1.png').write_bytes(b'anh trang')
    (cu_don / 'ho_so_trinh_duyet').mkdir(parents=True)
    (cu_don / 'don.pdf').write_bytes(b'%PDF')
    (cu_don / 'don.html').write_text('<p>đơn</p>', encoding='utf-8')
    moi.mkdir()
    (moi / 'b_p1.png').write_bytes(b'dang doc')
    giu = [tam / 'gtdd_xlsx_cu', tam / 'gtdd_lo_test_cu', tam / 'du_an_khac', tam / 'anh_gtdd_anh_']     # tiền tố khác: không đụng
    for d in giu:
        d.mkdir()
        (d / 'f.txt').write_bytes(b'x')
    tep = tam / 'gtdd_anh_la_file.png'                                        # đúng tiền tố nhưng là FILE: không đụng
    tep.write_bytes(b'x')
    for p in (cu_anh, cu_don, tep, *giu):
        _cu(p)
    assert config.don_thu_muc_tam_sot(tam) == 2
    assert sorted(p.name for p in tam.iterdir()) == sorted(['gtdd_anh_dang_chay', 'gtdd_anh_la_file.png', *(d.name for d in giu)])
    assert (moi / 'b_p1.png').read_bytes() == b'dang doc' and all((d / 'f.txt').exists() for d in giu)
    assert config.don_thu_muc_tam_sot(tam) == 0 and config.don_thu_muc_tam_sot(tmp_path / 'khong_co') == 0
    _cu(moi)                                                                  # mặc định: thư mục tạm của hệ thống
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(tam))
    assert config.don_thu_muc_tam_sot() == 1 and not moi.exists()
    assert config.TAM_TIEN_TO == ('gtdd_anh_', 'gtdd_don_') and config.TAM_SOT_GIAY == 3600


def test_buoc4_don_thu_muc_tam_sot_khi_bat_dau(dia_ban_tam, monkeypatch):
    """Bước 4 gọi bộ dọn ngay khi bắt đầu, trước mọi việc OCR."""
    b4 = load_script('4_ocr_processor.py')

    class DaGoi(Exception):
        pass

    def don(*a, **k):
        raise DaGoi
    monkeypatch.setattr(b4.config, 'don_thu_muc_tam_sot', don)
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dia-ban', 't/p', '--dot', 'thu_don_tam', '--chi-tao-ra-soat'])
    with pytest.raises(DaGoi):
        b4.main()


@pytest.mark.ma_nguon
def test_may_chu_giao_dien_don_thu_muc_tam_sot_luc_khoi_dong():
    import importlib
    mc = importlib.import_module('may_chu_giao_dien')
    assert 'config.don_thu_muc_tam_sot' in inspect.getsource(mc.main)
    for f in (Path(config.PROJECT_ROOT) / 'scripts' / '4_ocr_processor.py', Path(config.PROJECT_ROOT) / 'ui' / 'core' / 'don_dang_ky.py'):
        ten = {t for t in config.TAM_TIEN_TO if f"prefix='{t}'" in f.read_text(encoding='utf-8')}
        assert ten, f'{f.name} không còn dựng thư mục tạm theo tiền tố trong config.TAM_TIEN_TO — sửa TAM_TIEN_TO cho khớp'


# ---------------------------------------------------------------- (3) ảnh khai quá nhiều điểm
def png_khai(rong, cao):
    """File PNG vài chục byte KHAI kích thước rong × cao (phần dữ liệu ảnh gần như trống)."""
    def khuc(loai, d):
        return struct.pack('>I', len(d)) + loai + d + struct.pack('>I', zlib.crc32(loai + d))
    return (b'\x89PNG\r\n\x1a\n' + khuc(b'IHDR', struct.pack('>IIBBBBB', rong, cao, 8, 2, 0, 0, 0))
            + khuc(b'IDAT', zlib.compress(b'\x00' * 64)) + khuc(b'IEND', b''))


def _cam_giai_ma(mp):
    goi = []

    def cam(self, *a, **k):
        goi.append(1)
        raise AssertionError('không được giải mã ảnh khai quá lớn')
    mp.setattr(ImageFile.ImageFile, 'load', cam)
    return goi


def test_anh_khai_qua_nhieu_diem_bi_tu_choi_truoc_khi_giai_ma(dien_thoai, monkeypatch):  # noqa: F811
    dt, qt = dien_thoai
    hs = _tao(dt)
    don_id = dt.app.state.cau_hinh.don.tao_phien()
    assert config.MAY_CHU_DIEM_ANH_TOI_DA == 60_000_000
    with monkeypatch.context() as mp:
        goi = _cam_giai_ma(mp)
        for i, kich in enumerate(((8000, 8000), (20000, 20000))):         # 64 triệu: trần của dự án; 400 triệu: Pillow tự từ chối khi mở
            du_lieu = png_khai(*kich)
            assert len(du_lieu) < 200
            r = _trang(dt, hs['id'], 'gcn', f'op-anh-qua-lon-{i}', du_lieu=du_lieu)
            assert r.status_code == 413 and r.json()['loi'].startswith('Ảnh quá nhiều điểm ảnh (tối đa 60 triệu điểm)'), r.text
            for loai in ('truoc', 'chu_ky'):
                r = dt.post(f'/api/don/{don_id}/anh', files={'anh': ('a.png', du_lieu, 'image/png')}, data={'loai': loai}, headers=H)
                assert r.status_code == 413 and 'quá nhiều điểm ảnh' in r.json()['loi'], (loai, r.text)
            r = dt.post('/api/ky-bu/don-nao-cung-vay', files={'anh': ('ky.png', du_lieu, 'image/png')}, headers=H)   # ký bù đơn đã lưu
            assert r.status_code == 413 and 'quá nhiều điểm ảnh' in r.json()['loi'], r.text
            for ham in (ANH.chuan_hoa_anh, cccd.chuan_chu_ky):
                with pytest.raises(ANH.AnhQuaLon) as e:
                    ham(du_lieu)
                assert isinstance(e.value, ANH.AnhHong) and 'Bomb' not in str(e.value)
        assert not goi
    assert dt.get(f'/api/ho-so/{hs["id"]}').json()['so_trang'] == {'GCN': 0, 'GT': 0}
    assert dt.get('/api/don').json()['anh'] == {}
    r = _trang(dt, hs['id'], 'gcn', 'op-anh-vua-tran', du_lieu=anh(size=(4000, 3000)))        # ảnh điện thoại 12 triệu điểm: vẫn nhận
    assert r.status_code == 200 and max(r.json()['trang']['rong'], r.json()['trang']['cao']) == config.MAY_CHU_CANH_ANH


def test_anh_hong_cau_co_dinh_khong_kem_chu_thu_vien(dien_thoai, capsys):  # noqa: F811
    dt, _ = dien_thoai
    hs = _tao(dt)
    capsys.readouterr()
    r = _trang(dt, hs['id'], 'gcn', 'op-anh-hong-000', du_lieu=b'day khong phai anh')
    assert r.status_code == 422 and r.json() == {'loi': 'Ảnh hỏng, không đọc được — chụp lại rồi gửi'}
    assert 'cannot identify' in capsys.readouterr().err                       # chữ của thư viện ảnh chỉ vào nhật ký máy chủ


# ---------------------------------------------------------------- (4) câu lỗi
def test_valueerror_khong_do_du_an_viet_thanh_cau_co_dinh(dien_thoai, capsys):  # noqa: F811
    """Trước: {"loi": "Invalid isoformat string: …"} / "Expecting property name…" (nguyên văn exception). Nay câu cố định, chi tiết
    vào nhật ký máy chủ; câu ValueError do dự án viết cho người dùng giữ nguyên."""
    dt, qt = dien_thoai
    hs = _tao(dt)
    capsys.readouterr()
    for r in (qt.get('/quan-tri/ho-so', params={'ngay': 'khong-phai-ngay'}), dt.get('/api/ho-so', params={'ngay': '2026-13-45'}),
              qt.post(f'/quan-tri/ho-so/{hs["id"]}/mo-lai', content=b'{khong phai json', headers={**H, 'Content-Type': 'application/json'}),
              dt.put(f'/api/ho-so/{hs["id"]}/ma', json={'ma': 'AA 00305474', 'rev': 'abc'}, headers=H)):
        assert r.status_code == 422 and r.json() == {'loi': ung_dung.CAU_DU_LIEU_SAI}, r.text
    nhat_ky = capsys.readouterr().err
    assert 'isoformat' in nhat_ky and 'chi tiết lỗi' in nhat_ky
    r = dt.put(f'/api/ho-so/{hs["id"]}/ma', json={'ma': 'khong so'}, headers=H)
    assert r.status_code == 422 and r.json() == {'loi': kho_tam.LOI_MA}
    r = _trang(dt, hs['id'], 'so_do', 'op-loai-sai-000')
    assert r.status_code == 422 and r.json() == {'loi': 'Loại trang phải là GCN hoặc GT'}
    assert dt.get('/api/don/0123456789abcdef/anh/khong_co').json()['loi'].startswith('Loại ảnh "khong_co" không có')


def test_cau_cua_du_an(capsys):
    giu = ['Loại trang phải là GCN hoặc GT', kho_tam.LOI_MA, 'Ảnh chữ ký hỏng — ký lại rồi gửi', 'Hồ sơ vừa được sửa ở nơi khác — tải lại rồi làm tiếp']
    assert [ung_dung.cau_cua_du_an(ValueError(c)) for c in giu] == giu
    assert capsys.readouterr().err == ''
    for c in ("invalid literal for int() with base 10: 'x'", 'Expecting value: line 1 column 1 (char 0)', '', 'dang_chup_sai',
              "Không đọc được 'C:\\Users\\nguoi_dung_gia\\Desktop\\du_lieu\\ho_so.json'", 'Hỏng /home/nguoi_dung_gia/du_lieu/x.json',
              'Lỗi ở \\\\may-chu\\chia_se\\tệp.json'):
        assert ung_dung.cau_cua_du_an(ValueError(c)) == ung_dung.CAU_DU_LIEU_SAI, c
    assert 'nguoi_dung_gia' in capsys.readouterr().err


def test_loi_doc_ho_so_khong_lo_duong_dan(dien_thoai, dia_ban_tam, monkeypatch, capsys):  # noqa: F811
    """ho_so.json không đọc được (bị chương trình khác giữ / hỏng): trước đây câu trả cho điện thoại chèn nguyên OSError kèm đường dẫn
    có tên tài khoản Windows. Nay câu cố định; đường dẫn chỉ vào nhật ký máy chủ."""
    dt, _ = dien_thoai
    hs = _tao(dt)
    that = Path.read_text

    def doc(self, *a, **k):
        if self.name == kho_tam.TEP_HO_SO:
            raise PermissionError(13, 'Permission denied', 'C:\\Users\\nguoi_dung_gia\\du_lieu\\tiep_nhan\\ho_so.json')
        return that(self, *a, **k)
    capsys.readouterr()
    with monkeypatch.context() as mp:
        mp.setattr(Path, 'read_text', doc)
        r = dt.get(f'/api/ho-so/{hs["id"]}')
        with pytest.raises(kho_tam.KhongCo) as e:
            kho_tam.KhoTam(dia_ban_tam.TIEP_NHAN_DIR).doc(hs['id'])
    for cau in (r.json()['loi'], str(e.value)):
        assert hs['id'] in cau and 'đọc không được' in cau
        assert not any(x in cau for x in ('nguoi_dung_gia', 'Users', 'Permission', 'Errno', '.json'))
    assert r.status_code == 404 and 'nguoi_dung_gia' in capsys.readouterr().err
    f = kho_tam.KhoTam(dia_ban_tam.TIEP_NHAN_DIR).thu_muc(hs['id']) / kho_tam.TEP_HO_SO
    f.write_text('{hỏng', encoding='utf-8')                                   # JSON hỏng: không kèm chữ của bộ đọc JSON
    r = dt.get(f'/api/ho-so/{hs["id"]}')
    assert r.status_code == 404 and 'Expecting' not in r.json()['loi'] and 'đọc không được' in r.json()['loi']
