"""API trang Tiếp nhận hồ sơ — danh sách kiểm 04 "Bổ sung sau soát" mục D (TN-…, C-01…C-06) và các chốt A1–A5, B6, B9, B14–B16;
tương đương tests/test_tiep_nhan_ui.py (AppTest). Máy chủ tiếp nhận: cổng GTDD_MAY_CHU_CONG trỏ một cổng không ai nghe (tắt hẳn → ghi
thẳng) — test KHÔNG BAO GIỜ gọi máy chủ tiếp nhận thật ở 8510. Chỉ dữ liệu giả."""

import io
import socket
import subprocess
import time
from datetime import date
from types import SimpleNamespace

import pytest
from PIL import Image

from api import cau_tiep_nhan as CTN
from core import commands
from core import tiep_nhan as TN

URL = '/api/tiep-nhan'


def _cong_trong():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def m(dia_ban_tam, monkeypatch):
    """Vùng chờ của địa bàn tạm; máy chủ tiếp nhận tắt hẳn (cổng không ai nghe) → ghi thẳng file."""
    from may_chu import anh as ANH
    from may_chu import kho_tam as KT
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức'])
    monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(_cong_trong()))
    return SimpleNamespace(cfg=cfg, KT=KT, ANH=ANH, kho=KT.KhoTam(cfg.TIEP_NHAN_DIR))


def _jpeg():
    ra = io.BytesIO()
    Image.new('RGB', (800, 600), 'white').save(ra, 'JPEG')
    return ra.getvalue()


def _ho_so(m, ma, can_kiem, hoan_tat=True, gcn=1, gt=0):
    hs = m.kho.tao_ho_so('An Đức', {'id': 'tb1', 'ten': 'Máy A'}, 't/p')
    jpeg, w, h = m.ANH.chuan_hoa_anh(_jpeg())
    for loai, so in (('GCN', gcn), ('GT', gt)):
        for i in range(so):
            m.kho.them_trang(hs['id'], loai, jpeg, w, h, f'op-{hs["id"]}-{loai}-{i}')
    if gcn:
        m.kho.ghi_goi_y(hs['id'], ma, can_kiem, [ma] if ma else [])
    return m.kho.hoan_tat(hs['id']) if hoan_tat else m.kho.doc(hs['id'])


def test_trang_thai_ba_cot_va_may_chu_tat(m, may):
    hs = _ho_so(m, None, True)
    d = may.get(f'{URL}/trang-thai').json()
    hom_nay = date.today().isoformat()
    assert d['hom_nay'] == hom_nay and d['ngay'] == hom_nay and d['cac_ngay'][0] == {'ngay': hom_nay, 'nhan': TN.nhan_ngay(hom_nay), 'so': 1}
    assert d['may_chu']['trang'] == 'tat' and not d['phien']['mo']
    r = d['ds'][0]
    assert r['id'] == hs['id'] and r['dau'] == 'chua_co_ma' and r['ma_hien'] == 'Chưa có mã' and not r['co_ma'] and r['can_kiem']
    assert r['gcn'] == 1 and r['gcn_la'] and r['gt_la'] and 'Chưa có GT.' in r['goi_y']
    assert d['tong_ket']['ho_so'] == 1 and d['can_kiem'] == 1 and d['cho'] == 1
    assert d['goi_y_tong_ket'] == 'Theo thôn: An Đức 1\n\nTheo điện thoại: Máy A 1'
    # ngày lạ (không có hồ sơ) → về hôm nay; ngày sai dạng → 422 (C-03)
    assert may.get(f'{URL}/trang-thai', params={'ngay': '2020-01-01'}).json()['ngay'] == hom_nay
    assert may.get(f'{URL}/trang-thai', params={'ngay': '../x'}).status_code == 422


def test_chi_tiet_anh_va_dinh_danh(m, may):
    hs = _ho_so(m, 'AA 00118474', False, gt=2)
    d = may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()
    assert d['ma'] == 'AA 00118474' and d['co_ma'] and len(d['trang']['GCN']) == 1 and len(d['trang']['GT']) == 2
    assert d['cau'] == 'Tự đặt mã. Kiểm tra lại nếu cần.' and d['thon'] == 'An Đức' and d['thiet_bi'] == 'Máy A'
    r = may.get(f'{URL}/anh', params={'id': hs['id'], 'trang': d['trang']['GT'][1]['id']})
    assert r.status_code == 200 and r.headers['content-type'] == 'image/jpeg' and r.content[:2] == b'\xff\xd8'
    assert r.headers['cache-control'] == 'no-store'                                                               # C-04
    for id_ in ('../x', '.an', 'a/b', '20261111_x\\y'):
        assert may.get(f'{URL}/ho-so', params={'id': id_}).status_code == 422, id_
    assert may.get(f'{URL}/ho-so', params={'id': '20990101_000000_ab12_ffff'}).status_code == 404
    assert may.get(f'{URL}/anh', params={'id': hs['id'], 'trang': '../../thon.json'}).status_code == 404
    tim = may.get(f'{URL}/tim', params={'tu': 'aa0011'}).json()
    assert [x['id'] for x in tim['ds']] == [hs['id']] and tim['ds'][0]['ngay'] == date.today().isoformat()


def test_sua_ma_ghi_thang_khi_tat_han_va_ban_thi_khong_ghi(m, may, dv, monkeypatch):
    """A1: máy chủ tắt hẳn → ghi thẳng (KhoTam dùng chung + khóa); bận (kết nối được mà không trả lời) → 503, không ghi gì."""
    hs = _ho_so(m, None, True)
    r = may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': 'AB  123456'})
    assert r.status_code == 200 and r.json()['ma'] == 'AB 123456' and r.json()['canh_bao'] == ''
    assert m.kho.doc(hs['id'])['ma_nguon'] == 'tay_giao_dien' and m.kho.doc(hs['id'])['can_kiem'] is False
    r = may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': 'khong'})
    assert r.status_code == 422 and 'chữ số' in r.json()['loi']
    assert may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': '   '}).status_code == 422
    rev = m.kho.doc(hs['id'])['rev']
    monkeypatch.setattr(dv.tiep_nhan, 'goi', lambda *a, **k: (_ for _ in ()).throw(CTN.MayChuBan('hết giờ')))
    r = may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': 'CD 654321'})
    assert r.status_code == 503 and r.json()['ma'] == 'may_chu_ban' and m.kho.doc(hs['id'])['rev'] == rev
    assert may.put(f'{URL}/ma', json={'id': '../x', 'ma': 'AB 1'}).status_code == 422


def test_chuyen_kiem_o_may_chu_va_xep_hang_ocr(m, may, dv, monkeypatch):
    """B6: cần kiểm chỉ đi khi ca_chua_kiem; Q6: xếp Bước 4 cho mọi thôn đã chuyển, lệnh như trang Streamlit (B10)."""
    hs1 = _ho_so(m, None, True)
    r = may.post(f'{URL}/chuyen', json={'ngay': ''})
    assert r.status_code == 409 and r.json()['ma'] == 'can_kiem' and m.kho.doc(hs1['id'])['trang_thai'] == m.KT.CHO_CHUYEN
    hs2 = _ho_so(m, 'AA 00118474', False)
    lenh = []
    monkeypatch.setattr(dv.viec.runner, 'start', lambda nhan, script, args, extra_env=None: lenh.append((nhan, script, args, extra_env)))
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    r = may.post(f'{URL}/chuyen', json={'ngay': date.today().isoformat()})
    assert r.status_code == 200, r.json()
    d = r.json()
    assert d['so_da_chuyen'] == 1 and d['ket_qua'][0]['ket_qua'] == '✓ Đã chuyển' and d['hang_doi']['du_lieu']['thon'] == ['An Đức']
    assert sorted(p.name for p in (m.cfg.thu_muc_nguon_ocr('An Đức') / 'AA 00118474').iterdir()) == ['AA 00118474 - GCN.pdf']
    assert m.kho.doc(hs1['id'])['trang_thai'] == m.KT.CHO_CHUYEN                                                # cần kiểm để lại
    tv = dv.noi_bo.lay(f'tiep_nhan_ocr:{dv.root}')
    assert tv.cho_xong(10) and tv.trang_thai == 'xong'
    assert lenh and lenh[0][1] == '4_ocr_processor.py' and lenh[0][2][:2] == ['--don-vi', 'An Đức'] and '--engine' in lenh[0][2]
    assert '--workers' not in lenh[0][2] and lenh[0][3]['GTDD_DATA_ROOT'] == str(m.cfg.DATA_ROOT) and lenh[0][3]['GTDD_DIA_BAN'] == 't/p'
    r = may.post(f'{URL}/chuyen', json={'ca_chua_kiem': True})
    assert r.status_code == 200 and r.json()['ket_qua'][0]['ma'].startswith('CHUARO')
    assert dv.noi_bo.lay(f'tiep_nhan_ocr:{dv.root}').cho_xong(10)                # hàng đợi lần 2 xong trước khi gỡ monkeypatch


def test_hang_doi_khong_goi_duoc_model_thi_bao_va_huy(m, may, dv, monkeypatch):
    """Không gọi được model OCR → câu báo giữ trên trang (A6); hủy hàng đợi → không chạy thêm thôn nào (Q5)."""
    _ho_so(m, 'AA 00118474', False)
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (False, 'không nối được'))
    monkeypatch.setattr(dv.viec.runner, 'start', lambda *a, **k: pytest.fail('không được chạy Bước 4'))
    may.post(f'{URL}/chuyen', json={})
    tv = dv.noi_bo.lay(f'tiep_nhan_ocr:{dv.root}')
    assert tv.cho_xong(10) and tv.ket_qua['canh_bao'].startswith('Hồ sơ đã vào thư mục quét nhưng máy này không gọi được model OCR')
    assert may.get(f'{URL}/trang-thai').json()['hang_doi']['ket_qua']['canh_bao'] == tv.ket_qua['canh_bao']
    assert may.post(f'{URL}/hang-doi/huy').json() == {'da_huy': False}


def test_chuyen_khi_dang_chay_viec_423(m, may, dv, kich_ban):
    hs = _ho_so(m, 'AA 00118474', False)
    dv.viec.chay('thu', 'Đọc bản đồ', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        r = may.post(f'{URL}/chuyen', json={})
        assert r.status_code == 423 and r.json()['ma'] == 'dang_chay_viec'
        assert m.kho.doc(hs['id'])['trang_thai'] == m.KT.CHO_CHUYEN
        assert may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': 'AB 123456'}).status_code == 200                # sửa mã vẫn được
    finally:
        dv.viec.runner.stop()


def test_mo_nhan_mot_lan_mot_luc_va_het_gio_uac(m, may, dv, monkeypatch):
    """B15: hai lần Mở chồng nhau → 423; A5: hết giờ chờ powershell / UAC thành một bước lỗi, không lỗi chương trình."""
    def het_gio():
        raise subprocess.TimeoutExpired('powershell', 20)
    monkeypatch.setattr(TN, 'luat_tuong_lua_co', lambda: False)
    monkeypatch.setattr(TN, 'mo_tuong_lua', het_gio)
    monkeypatch.setattr(dv.tiep_nhan, 'khoi_dong', lambda cho_giay=20: (False, 'Máy chủ tiếp nhận không lên sau khi khởi động'))
    d = may.post(f'{URL}/mo-nhan').json()
    assert [(b['buoc'], b['ok']) for b in d['buoc']] == [('Tường lửa', False), ('Máy chủ', False)]
    assert d['buoc'][0]['cau'].startswith('Hết giờ chờ hộp hỏi quyền quản trị')
    with dv.khoa.giu(f'tiep_nhan:mo:{dv.root}'):
        r = may.post(f'{URL}/mo-nhan')
        assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa'
    r = may.post(f'{URL}/dong-nhan')
    assert r.status_code == 409 and r.json()['ma'] == 'may_chu_tat'
    assert may.post(f'{URL}/thu-hoi', json={'id': 'x'}).status_code == 409


def test_ngu_canh_lech_che_do_kho_va_chua_dia_ban(m, may, may_khac, dv, monkeypatch):
    hs = _ho_so(m, None, True)
    m.cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=m.cfg.DATA_ROOT)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    for mt, u, j in (('put', 'ma', {'id': hs['id'], 'ma': 'AB 123456'}), ('post', 'chuyen', {'ca_chua_kiem': True}), ('post', 'mo-nhan', None)):
        r = getattr(may_khac, mt)(f'{URL}/{u}', json=j)
        assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi', u
    assert m.kho.doc(hs['id'])['ma'].startswith('CHUARO') and m.kho.doc(hs['id'])['trang_thai'] == m.KT.CHO_CHUYEN
    r = may.c.put(f'{URL}/ma', headers={'X-GTDD': '1'}, json={'id': hs['id'], 'ma': 'AB 1'})
    assert r.status_code == 422 and r.json()['truong'] == 'ngu_canh'
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    monkeypatch.setattr(dv.kho, 'ds_dia_ban', lambda: pytest.fail('không được gọi kho'))
    r = may.get(f'{URL}/trang-thai')
    assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may' and r.json()['loi'].startswith('Trang Tiếp nhận hồ sơ chỉ dùng')


def test_chua_chon_dia_ban(m, may):
    m.cfg.dat_dia_ban(None, root=m.cfg.DATA_ROOT, root_mau=m.cfg.MAU_ROOT)
    r = may.c.get(f'{URL}/trang-thai')
    assert r.status_code == 409 and r.json()['ma'] == 'chua_co_dia_ban'                                         # C-05


def test_cau_tiep_nhan_tat_han_va_ban(m, dv, monkeypatch):
    """TiepNhanBridge: cổng từ chối kết nối → MayChuTat; nghe mà không trả lời → MayChuBan (không ghi thẳng)."""
    b = dv.tiep_nhan
    with pytest.raises(CTN.MayChuTat):
        b.goi('/api/suc-khoe')
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    s.listen(16)
    try:
        monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(s.getsockname()[1]))
        t0 = time.monotonic()
        with pytest.raises(CTN.MayChuBan):
            b.goi('/api/suc-khoe', timeout=0.5)
        assert b.suc_khoe()[0] == 'ban' and time.monotonic() - t0 < 20
    finally:
        s.close()


# ------------------------------------------------------------------------------------------------ máy chủ tiếp nhận giả (soát #150)
class _MayChuGia:
    """Máy chủ tiếp nhận giả nghe ở một cổng tạm: /api/suc-khoe trả `goc` / `dia_ban` chọn trước; /quan-tri/* ghi lại lời gọi, trả 200."""

    def __init__(self, goc, dia_ban='t/p'):
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        self.goi = []
        ngoai = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _tra(self, d):
                b = json.dumps(d).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def _than(self):
                n = int(self.headers.get('Content-Length') or 0)
                return json.loads(self.rfile.read(n) or b'{}') if n else {}

            def do_GET(self):
                if self.path == '/api/suc-khoe':
                    return self._tra({'ok': True, 'goc': goc, 'dia_ban': dia_ban, 'url': f'http://127.0.0.1:{ngoai.cong}', 'goi_y_ma': True,
                                      'phien': {'mo': True}})
                ngoai.goi.append(('GET', self.path, None))
                if self.path == '/quan-tri/phien':
                    return self._tra({'mo': True, 'pin': '123456', 'so_thiet_bi': 1, 'mo_luc': '2026-11-11T08:00:00'})
                if self.path == '/quan-tri/thiet-bi':
                    return self._tra({'thiet_bi': [{'id': 'tb1', 'ten': 'Máy thử', 'ip': '10.0.0.2', 'lan_cuoi': '2026-11-11T08:05:00',
                                                    'con_han': True}]})
                return self._tra({})

            def do_PUT(self):
                ngoai.goi.append(('PUT', self.path, self._than()))
                return self._tra({'ma': 'AB 123456', 'trang_thai': 'cho_chuyen', 'canh_bao': ''})

            def do_POST(self):
                ngoai.goi.append(('POST', self.path, self._than()))
                return self._tra({'trang_thai': 'da_chuyen', 'chuyen': {'ly_do': ''}})

        self.sv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.cong = self.sv.server_address[1]
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()

    def tat(self):
        self.sv.shutdown()
        self.sv.server_close()


@pytest.fixture
def may_chu_gia(m, monkeypatch):
    from may_chu import mang
    tao = []

    def tao_may_chu(goc=None, dia_ban='t/p'):
        g = _MayChuGia(goc if goc is not None else mang.dau_goc(m.cfg.DATA_ROOT), dia_ban)
        monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(g.cong))
        tao.append(g)
        return g
    yield tao_may_chu
    for g in tao:
        g.tat()


def test_cung_goc_ghi_qua_may_chu_tiep_nhan_kem_rev(m, may, may_chu_gia):
    """Máy chủ tiếp nhận cùng gốc dữ liệu, cùng địa bàn → sửa mã / chuyển đi qua nó (kèm rev), không ghi thẳng; /ket-noi có QR + PIN."""
    hs = _ho_so(m, None, True)
    g = may_chu_gia()
    rev = m.kho.doc(hs['id'])['rev']
    r = may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': 'AB 123456', 'rev': rev})
    assert r.status_code == 200 and g.goi[-1] == ('PUT', f'/quan-tri/ho-so/{hs["id"]}/ma', {'ma': 'AB 123456', 'rev': rev})
    assert m.kho.doc(hs['id'])['ma'].startswith('CHUARO')                    # tiến trình kia ghi, không phải ta
    d = may.get(f'{URL}/ket-noi').json()
    assert d['pin'] == '123456' and d['qr'].startswith('data:image/png;base64,') and d['thiet_bi'][0]['ten'] == 'Máy thử'
    assert may.get(f'{URL}/trang-thai').json()['may_chu']['trang'] == 'chay'


def test_khac_goc_khong_ghi_khong_khoi_dong(m, may, dv, may_chu_gia, monkeypatch):
    """Soát #150 (chặn): máy chủ tiếp nhận của THƯ MỤC DỮ LIỆU KHÁC (hay bản cũ không có dấu) → 409 may_chu_khac_goc, không lời gọi ghi nào
    qua nó, không ghi thẳng, không khởi động máy chủ chồng lên cổng."""
    hs = _ho_so(m, None, True)
    _ho_so(m, 'AA 00118474', False)
    for goc in ('khac0000000000000', ''):
        g = may_chu_gia(goc)
        r = may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': 'AB 123456'})
        assert r.status_code == 409 and r.json()['ma'] == 'may_chu_khac_goc'
        r = may.post(f'{URL}/chuyen', json={'ca_chua_kiem': True})
        assert r.status_code == 200 and all('thư mục dữ liệu khác' in k['ket_qua'] for k in r.json()['ket_qua'])
        assert may.get(f'{URL}/ket-noi').json()['ma'] == 'may_chu_khac_goc'
        assert may.get(f'{URL}/trang-thai').json()['may_chu']['khac_goc'].startswith(f'Cổng tiếp nhận {g.cong}')
        monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: pytest.fail('không được khởi động máy chủ tiếp nhận'))
        monkeypatch.setattr(TN, 'luat_tuong_lua_co', lambda: True)
        buoc = may.post(f'{URL}/mo-nhan').json()['buoc']
        assert buoc[-1]['buoc'] == 'Máy chủ' and not buoc[-1]['ok'] and 'thư mục dữ liệu khác' in buoc[-1]['cau']
        assert not [x for x in g.goi if x[0] in ('PUT', 'POST')]
    assert m.kho.doc(hs['id'])['ma'].startswith('CHUARO')
    assert not (m.cfg.thu_muc_nguon_ocr('An Đức') / 'AA 00118474').exists()                     # không chuyển thẳng


def test_lech_dia_ban_khong_ghi(m, may, may_chu_gia):
    hs = _ho_so(m, None, True)
    g = may_chu_gia(dia_ban='khac/xa')
    r = may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': 'AB 123456'})
    assert r.status_code == 409 and r.json()['ma'] == 'lech_dia_ban' and 'khac/xa' in r.json()['loi']
    assert not g.goi and may.get(f'{URL}/trang-thai').json()['may_chu']['lech_dia_ban'] == 'khac/xa'


def test_rev_cu_khi_ghi_thang_409(m, may):
    """Q6: điện thoại / tab khác sửa sau khi trang mở hồ sơ → Lưu mã với rev cũ → 409 du_lieu_doi, mã không bị đè."""
    hs = _ho_so(m, None, True)
    rev = m.kho.doc(hs['id'])['rev']
    m.kho.dat_ma(hs['id'], 'CD 000001', 'dien_thoai')
    r = may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': 'AB 123456', 'rev': rev})
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi' and m.kho.doc(hs['id'])['ma'] == 'CD 000001'


def _hai_thon(m):
    m.cfg.luu_thon(['An Đức', 'Chợ Sa'])
    a = _ho_so(m, 'AA 00118474', False)
    hs = m.kho.tao_ho_so('Chợ Sa', {'id': 'tb1', 'ten': 'Máy A'}, 't/p')
    jpeg, w, h = m.ANH.chuan_hoa_anh(_jpeg())
    m.kho.them_trang(hs['id'], 'GCN', jpeg, w, h, 'op-cs-1')
    m.kho.ghi_goi_y(hs['id'], 'BB 00118475', False, ['BB 00118475'])
    m.kho.hoan_tat(hs['id'])
    return a


def test_b9_thon_truoc_loi_thi_dung_hang_doi(m, may, dv, kich_ban, monkeypatch):
    """B9: Bước 4 của thôn đầu thoát mã 1 → hàng đợi dừng, thôn sau không chạy, câu nêu thôn lỗi (mã thoát của CHÍNH việc đó)."""
    _hai_thon(m)
    chay = []
    loi = kich_ban('loi.py', 'import sys\nsys.exit(1)\n')
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    monkeypatch.setattr(commands, 'build_argv', lambda buoc, p: (chay.append(p['don_vi']) or loi, [], []))
    may.post(f'{URL}/chuyen', json={})
    tv = dv.noi_bo.lay(f'tiep_nhan_ocr:{dv.root}')
    assert tv.cho_xong(30) and len(chay) == 1
    assert tv.ket_qua['canh_bao'].startswith(f'Bước 4 của thôn {chay[0]} dừng / có lỗi')


def test_huy_hang_doi_khi_buoc_4_dang_chay(m, may, dv, kich_ban, monkeypatch):
    """Q5: Hủy hàng đợi khi Bước 4 đang chạy → không chạy thêm thôn nào; Bước 4 đang chạy để nguyên (dừng bằng ⏹)."""
    _hai_thon(m)
    chay = []
    ngu = kich_ban('ngu.py', 'import time\ntime.sleep(20)\n')
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    monkeypatch.setattr(commands, 'build_argv', lambda buoc, p: (chay.append(p['don_vi']) or ngu, [], []))
    try:
        may.post(f'{URL}/chuyen', json={})
        tv = dv.noi_bo.lay(f'tiep_nhan_ocr:{dv.root}')
        for _ in range(100):
            if dv.viec.dang_chay():
                break
            time.sleep(0.05)
        assert may.post(f'{URL}/hang-doi/huy').json() == {'da_huy': True}
        assert tv.cho_xong(10) and tv.trang_thai == 'dung' and len(chay) == 1 and dv.viec.dang_chay()
    finally:
        dv.viec.runner.stop()


def test_noi_hang_doi_khong_mat_thon(dv):
    """Soát #150: nối thôn vào hàng đợi đúng lúc nó quyết thoát → không mất thôn (nối trong khóa; việc đã đóng thì tạo việc mới)."""
    from api.viec_noi_bo import LocalTaskService
    s = LocalTaskService()
    xong = []

    def ham(tv):
        hd = tv.du_lieu['hd']
        while not s.dong_neu(tv, lambda: not hd):
            xong.append(hd.pop(0))
    tv = s.chay('x', 'x', 'k', ham, du_lieu={'hd': ['a']}, noi=lambda tv: tv.du_lieu['hd'].append('b'))
    tv.cho_xong(5)
    tv2 = s.chay('x', 'x', 'k', ham, du_lieu={'hd': ['b']}, noi=lambda tv: tv.du_lieu['hd'].append('b'))
    assert tv2 is not tv and tv2.cho_xong(5) and xong == ['a', 'b']


def test_may_chu_thu_dat_cong_tiep_nhan_khac(tmp_path):
    """Soát #150: may_chu_giao_dien --data-root <bản sao> chưa đặt GTDD_MAY_CHU_CONG → 8530; data/ của dự án hay đã đặt → giữ."""
    import importlib
    from pathlib import Path
    goc = Path(__file__).resolve().parents[2]
    mc = importlib.import_module('may_chu_giao_dien')      # theo tên module: bản đóng gói nạp bản biên dịch, không nạp file vỏ
    env = {}
    assert mc.dat_cong_tiep_nhan(str(tmp_path), env) == '8530' and env['GTDD_MAY_CHU_CONG'] == '8530'
    assert mc.dat_cong_tiep_nhan(str(tmp_path), {'GTDD_MAY_CHU_CONG': '9000'}) == '9000'
    env = {}
    assert mc.dat_cong_tiep_nhan(str(goc), env) is None and env == {}
    assert mc.dat_cong_tiep_nhan(None, env) is None


def test_trang_thai_tam_ngung_vi_sai_pin(m, may, dv, monkeypatch):
    """PR #160/#164: máy chủ tiếp nhận tự đóng phiên vì nhập sai PIN tổng 30 lần → trang-thai mang phien.khoa_vi_sai_pin (SPA ghi lý do
    thay "Chưa mở nhận hồ sơ"); phiên đang mở / máy chủ tắt → False."""
    monkeypatch.setattr(dv.tiep_nhan, 'suc_khoe', lambda nho=True: ('chay', {'url': 'http://192.168.1.9:8530/'}))
    for phien, mong in (({'mo': False, 'khoa_vi_sai_pin': True, 'khoa_luc': '2026-11-11T10:00:00'}, True), ({'mo': False}, False),
                        ({'mo': True, 'pin': '1234', 'mo_luc': '2026-11-11T09:00:00'}, False)):
        monkeypatch.setattr(dv.tiep_nhan, 'quan_tri', lambda p, *a, _ph=phien, **k: _ph)
        d = may.get(f'{URL}/trang-thai').json()
        assert d['phien']['khoa_vi_sai_pin'] is mong and d['phien']['mo'] is phien['mo'], phien
    monkeypatch.setattr(dv.tiep_nhan, 'suc_khoe', lambda nho=True: ('tat', None))
    assert may.get(f'{URL}/trang-thai').json()['phien']['khoa_vi_sai_pin'] is False


def test_mo_thu_muc_ho_so(m, may, may_khac, monkeypatch):
    """📂 Mở thư mục hồ sơ: chưa chuyển → thư mục ảnh chụp ở vùng chờ; đã chuyển → dau_vao/ho_so_quet/<thôn>/<Mã>/; thư mục đó đã đổi
    tên / dời → về vùng chờ kèm câu báo. id sai dạng → 422, không có → 404; tab lệch ngữ cảnh → 409 — không mở gì."""
    from core import paths
    from may_chu import chuyen
    mo = []
    monkeypatch.setattr(paths, 'mo_thu_muc', mo.append)
    hs = _ho_so(m, 'AA 00118474', False)
    r = may.post(f'{URL}/mo-thu-muc', json={'id': hs['id']})
    assert r.status_code == 200 and mo == [m.kho.thu_muc(hs['id'])] and r.json()['da_chuyen'] is False
    assert r.json()['cau'].startswith('Đã mở thư mục ảnh chụp của hồ sơ ở vùng chờ')
    dd = m.cfg.duong_dan(m.cfg.DATA_ROOT, m.cfg.DIA_BAN)
    assert chuyen.chuyen_vao_ho_so_quet(m.kho, hs['id'], dd)['trang_thai'] == m.KT.DA_CHUYEN
    dich = m.cfg.thu_muc_nguon_ocr('An Đức') / 'AA 00118474'
    r = may.post(f'{URL}/mo-thu-muc', json={'id': hs['id']})
    assert r.status_code == 200 and mo[-1] == dich and r.json() == {
        'cau': 'Đã mở thư mục hồ sơ AA 00118474 trong thư mục quét của thôn An Đức.', 'da_chuyen': True}
    dich.rename(dich.with_name('AA 00118475'))                                    # người dùng đổi tên thư mục sau khi chuyển
    r = may.post(f'{URL}/mo-thu-muc', json={'id': hs['id']})
    assert r.status_code == 200 and mo[-1] == m.kho.thu_muc(hs['id']) and r.json()['da_chuyen'] is False
    assert 'không còn trong thư mục quét của thôn An Đức' in r.json()['cau']
    for id_ in ('../x', '.an', 'a/b'):
        assert may.post(f'{URL}/mo-thu-muc', json={'id': id_}).status_code == 422, id_
    assert may.post(f'{URL}/mo-thu-muc', json={'id': '20990101_000000_ab12_ffff'}).status_code == 404
    m.cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=m.cfg.DATA_ROOT)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    r = may_khac.post(f'{URL}/mo-thu-muc', json={'id': hs['id']})
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi'
    assert len(mo) == 3
