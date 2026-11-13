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
    assert r['thiet_bi'] == 'Máy A' and r['gio'] == hs['tao_luc'][11:16] and len(r['gio']) == 5          # 12/11/2026: hàng ghi giờ + điện thoại gửi
    assert d['tong_ket']['ho_so'] == 1 and d['can_kiem'] == 1 and d['cho'] == 1
    assert d['goi_y_tong_ket'] == 'Theo thôn: An Đức 1\n\nTheo điện thoại: Máy A 1'
    # ngày lạ (không có hồ sơ) → về hôm nay; ngày sai dạng → 422 (C-03)
    assert may.get(f'{URL}/trang-thai', params={'ngay': '2020-01-01'}).json()['ngay'] == hom_nay
    assert may.get(f'{URL}/trang-thai', params={'ngay': '../x'}).status_code == 422


def test_chi_tiet_anh_va_dinh_danh(m, may):
    hs = _ho_so(m, 'AA 00305474', False, gt=2)
    d = may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()
    assert d['ma'] == 'AA 00305474' and d['co_ma'] and len(d['trang']['GCN']) == 1 and len(d['trang']['GT']) == 2
    assert d['cau'] == 'Tự đặt mã. Kiểm tra lại nếu cần.' and d['thon'] == 'An Đức' and d['thiet_bi'] == 'Máy A'
    r = may.get(f'{URL}/anh', params={'id': hs['id'], 'trang': d['trang']['GT'][1]['id']})
    assert r.status_code == 200 and r.headers['content-type'] == 'image/jpeg' and r.content[:2] == b'\xff\xd8'
    assert r.headers['cache-control'] == 'no-store'                                                               # C-04
    for id_ in ('../x', '.an', 'a/b', '20261111_x\\y'):
        assert may.get(f'{URL}/ho-so', params={'id': id_}).status_code == 422, id_
    assert may.get(f'{URL}/ho-so', params={'id': '20990101_000000_ab12_ffff'}).status_code == 404
    assert may.get(f'{URL}/anh', params={'id': hs['id'], 'trang': '../../thon.json'}).status_code == 404
    tim = may.get(f'{URL}/tim', params={'tu': 'aa0030'}).json()
    assert [x['id'] for x in tim['ds']] == [hs['id']] and tim['ds'][0]['ngay'] == date.today().isoformat()
    assert tim['ds'][0]['thiet_bi'] == 'Máy A' and tim['ds'][0]['gio'] == d['gio']                       # kết quả tìm cũng có giờ + điện thoại
    assert d['gt_chep_tu'] == ''


def test_chi_tiet_ghi_nguon_gt_chep_tu_ho_so_khac(m, may):
    """13/11/2026 — điện thoại Dùng GT của hồ sơ khác: khung chi tiết trả 'gt_chep_tu' = mã hiện tại của hồ sơ nguồn (đổi mã nguồn thì
    theo mã mới); hồ sơ nguồn không còn đọc được thì lấy mã ghi lúc chép."""
    nguon = _ho_so(m, 'AA 00305474', False, gt=2)
    dich = _ho_so(m, 'AA 00305475', False, hoan_tat=False)
    m.kho.chep_gt(dich['id'], nguon['id'])
    assert may.get(f'{URL}/ho-so', params={'id': dich['id']}).json()['gt_chep_tu'] == 'AA 00305474'
    m.kho.dat_ma(nguon['id'], 'AA 00305476', 'giao_dien')
    d = may.get(f'{URL}/ho-so', params={'id': dich['id']}).json()
    assert d['gt_chep_tu'] == 'AA 00305476' and len(d['trang']['GT']) == 2
    (m.kho.thu_muc(nguon['id']) / 'ho_so.json').unlink()
    assert may.get(f'{URL}/ho-so', params={'id': dich['id']}).json()['gt_chep_tu'] == 'AA 00305474'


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
    hs2 = _ho_so(m, 'AA 00305474', False)
    lenh = []
    monkeypatch.setattr(dv.viec.runner, 'start', lambda nhan, script, args, extra_env=None: lenh.append((nhan, script, args, extra_env)))
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    r = may.post(f'{URL}/chuyen', json={'ngay': date.today().isoformat()})
    assert r.status_code == 200, r.json()
    d = r.json()
    assert d['so_da_chuyen'] == 1 and d['ket_qua'][0]['ket_qua'] == '✓ Đã chuyển' and d['hang_doi']['du_lieu']['thon'] == ['An Đức']
    assert sorted(p.name for p in (m.cfg.thu_muc_nguon_ocr('An Đức') / 'AA 00305474').iterdir()) == ['AA 00305474 - GCN.pdf']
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
    _ho_so(m, 'AA 00305474', False)
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (False, 'không nối được'))
    monkeypatch.setattr(dv.viec.runner, 'start', lambda *a, **k: pytest.fail('không được chạy Bước 4'))
    may.post(f'{URL}/chuyen', json={})
    tv = dv.noi_bo.lay(f'tiep_nhan_ocr:{dv.root}')
    assert tv.cho_xong(10) and tv.ket_qua['canh_bao'].startswith('Hồ sơ đã vào thư mục quét nhưng máy này không gọi được model OCR')
    assert may.get(f'{URL}/trang-thai').json()['hang_doi']['ket_qua']['canh_bao'] == tv.ket_qua['canh_bao']
    assert may.post(f'{URL}/hang-doi/huy').json() == {'da_huy': False}


def test_chuyen_khi_dang_chay_viec_423(m, may, dv, kich_ban):
    hs = _ho_so(m, 'AA 00305474', False)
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
    _ho_so(m, 'AA 00305474', False)
    that = subprocess.Popen

    def chi_chan_may_chu(a, *b, **k):
        """Chỉ chặn việc khởi động máy chủ tiếp nhận; lệnh dò tiến trình giữ cổng (lsof / ps / netstat của thay_ban_cu, 11/11/2026) vẫn
        chạy thật — cổng ở đây do chính pytest giữ nên bản không dấu gốc cũng không bị thay."""
        if any('may_chu_tiep_nhan.py' in str(x) for x in a):
            pytest.fail('không được khởi động máy chủ tiếp nhận')
        return that(a, *b, **k)

    for goc in ('khac0000000000000', ''):
        g = may_chu_gia(goc)
        r = may.put(f'{URL}/ma', json={'id': hs['id'], 'ma': 'AB 123456'})
        assert r.status_code == 409 and r.json()['ma'] == 'may_chu_khac_goc'
        r = may.post(f'{URL}/chuyen', json={'ca_chua_kiem': True})
        assert r.status_code == 200 and all('thư mục dữ liệu khác' in k['ket_qua'] for k in r.json()['ket_qua'])
        assert may.get(f'{URL}/ket-noi').json()['ma'] == 'may_chu_khac_goc'
        assert may.get(f'{URL}/trang-thai').json()['may_chu']['khac_goc'].startswith(f'Cổng tiếp nhận {g.cong}')
        monkeypatch.setattr(subprocess, 'Popen', chi_chan_may_chu)
        monkeypatch.setattr(TN, 'luat_tuong_lua_co', lambda: True)
        r = may.post(f'{URL}/mo-nhan')
        assert r.status_code == 200, r.text
        buoc = r.json()['buoc']
        assert buoc[-1]['buoc'] == 'Máy chủ' and not buoc[-1]['ok'] and 'thư mục dữ liệu khác' in buoc[-1]['cau']
        assert not [x for x in g.goi if x[0] in ('PUT', 'POST')]
    assert m.kho.doc(hs['id'])['ma'].startswith('CHUARO')
    assert not (m.cfg.thu_muc_nguon_ocr('An Đức') / 'AA 00305474').exists()                     # không chuyển thẳng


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
    a = _ho_so(m, 'AA 00305474', False)
    hs = m.kho.tao_ho_so('Chợ Sa', {'id': 'tb1', 'ten': 'Máy A'}, 't/p')
    jpeg, w, h = m.ANH.chuan_hoa_anh(_jpeg())
    m.kho.them_trang(hs['id'], 'GCN', jpeg, w, h, 'op-cs-1')
    m.kho.ghi_goi_y(hs['id'], 'BB 00305475', False, ['BB 00305475'])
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
    hs = _ho_so(m, 'AA 00305474', False)
    r = may.post(f'{URL}/mo-thu-muc', json={'id': hs['id']})
    assert r.status_code == 200 and mo == [m.kho.thu_muc(hs['id'])] and r.json()['da_chuyen'] is False
    assert r.json()['cau'].startswith('Đã mở thư mục ảnh chụp của hồ sơ ở vùng chờ')
    dd = m.cfg.duong_dan(m.cfg.DATA_ROOT, m.cfg.DIA_BAN)
    assert chuyen.chuyen_vao_ho_so_quet(m.kho, hs['id'], dd)['trang_thai'] == m.KT.DA_CHUYEN
    dich = m.cfg.thu_muc_nguon_ocr('An Đức') / 'AA 00305474'
    r = may.post(f'{URL}/mo-thu-muc', json={'id': hs['id']})
    assert r.status_code == 200 and mo[-1] == dich and r.json() == {
        'cau': 'Đã mở thư mục hồ sơ AA 00305474 trong thư mục quét của thôn An Đức.', 'da_chuyen': True}
    dich.rename(dich.with_name('AA 00305475'))                                    # người dùng đổi tên thư mục sau khi chuyển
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


# ------------------------------------------------------------------------------------------------ sửa hồ sơ (11/11/2026)
def _png():
    ra = io.BytesIO()
    Image.new('RGB', (640, 480), 'gray').save(ra, 'PNG')
    return ra.getvalue()


def test_mo_lai_hoan_tat_doi_thon_xoa_ho_so(m, may):
    """Mở lại để chụp → Đang chụp + cờ mo_lai (sổ _mo_lai.json) → Hoàn tất hộ → Chờ chuyển; đổi thôn theo danh sách; rev cũ 409; Xóa hồ sơ
    = hủy (ảnh còn nguyên), danh sách không còn."""
    m.cfg.luu_thon(['An Đức', 'Chợ Sa'])
    hs = _ho_so(m, 'AA 00305474', False)
    r = may.post(f'{URL}/ho-so/mo-lai', json={'id': hs['id'], 'rev': hs['rev']})
    assert r.status_code == 200, r.json()
    h = m.kho.doc(hs['id'])
    assert h['trang_thai'] == m.KT.DANG_CHUP and h['mo_lai'] is True and [x['id'] for x in m.kho.ds_mo_lai()] == [hs['id']]
    d = may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()
    assert d['mo_lai'] and d['trang_thai'] == 'dang_chup' and d['cau'].startswith('Đã mở lại để chụp lại') and d['thon_ds'] == ['An Đức', 'Chợ Sa']
    assert may.get(f'{URL}/trang-thai').json()['ds'][0]['mo_lai'] is True
    r = may.post(f'{URL}/ho-so/hoan-tat', json={'id': hs['id'], 'rev': hs['rev']})                      # rev cũ: không ghi
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi'
    assert may.post(f'{URL}/ho-so/hoan-tat', json={'id': hs['id'], 'rev': h['rev']}).status_code == 200
    h = m.kho.doc(hs['id'])
    assert h['trang_thai'] == m.KT.CHO_CHUYEN and 'mo_lai' not in h and m.kho.ds_mo_lai() == [] and h['ma'] == 'AA 00305474'
    r = may.put(f'{URL}/thon', json={'id': hs['id'], 'thon': 'Chợ Sa'})
    assert r.status_code == 200 and m.kho.doc(hs['id'])['thon'] == 'Chợ Sa'
    assert may.put(f'{URL}/thon', json={'id': hs['id'], 'thon': 'Thôn Lạ'}).status_code == 422
    assert may.put(f'{URL}/thon', json={'id': hs['id'], 'thon': ''}).status_code == 422
    thu_muc = m.kho.thu_muc(hs['id'])
    assert may.post(f'{URL}/ho-so/xoa', json={'id': hs['id']}).status_code == 200
    assert m.kho.doc(hs['id'])['trang_thai'] == m.KT.HUY and (thu_muc / 'GCN 1.jpg').is_file()
    assert may.get(f'{URL}/trang-thai').json()['ds'] == []
    assert may.post(f'{URL}/ho-so/mo-lai', json={'id': hs['id']}).status_code == 422                     # đã hủy: không mở lại
    assert may.post(f'{URL}/ho-so/xoa', json={'id': '../x'}).status_code == 422


def test_xoa_thay_them_trang_tu_may_tinh(m, may):
    """Hồ sơ đã Hoàn tất: xóa trang (dồn số), không xóa trang GCN cuối cùng; thay trang bìa bằng file → mã máy đọc cũ thành cần kiểm;
    thêm trang GT; file không phải ảnh 415, loại sai 422."""
    hs = _ho_so(m, 'AA 00305474', False, gcn=2, gt=1)
    tr = {t['loai'] + str(t['stt']): t for t in m.kho.doc(hs['id'])['trang']}
    assert may.post(f'{URL}/trang/xoa', json={'id': hs['id'], 'trang': tr['GCN1']['id']}).status_code == 200
    h = m.kho.doc(hs['id'])
    assert [(t['loai'], t['stt']) for t in h['trang']] == [('GCN', 1), ('GT', 1)] and h['trang'][0]['id'] == tr['GCN2']['id']
    assert (m.kho.thu_muc(hs['id']) / '_xoa').is_dir()
    r = may.post(f'{URL}/trang/xoa', json={'id': hs['id'], 'trang': tr['GCN2']['id']})
    assert r.status_code == 422 and 'ít nhất một trang GCN' in r.json()['loi']
    assert may.post(f'{URL}/trang/xoa', json={'id': hs['id'], 'trang': 'tkhongco'}).status_code == 404
    sha = h['trang'][0]['sha256']
    r = may.post(f'{URL}/trang', data={'id': hs['id'], 'loai': 'GCN', 'thay': tr['GCN2']['id']}, files={'tep': ('bia.png', _png(), 'image/png')})
    assert r.status_code == 200, r.json()
    h = m.kho.doc(hs['id'])
    gcn = [t for t in h['trang'] if t['loai'] == 'GCN']
    assert len(gcn) == 1 and gcn[0]['stt'] == 1 and gcn[0]['sha256'] != sha and gcn[0]['id'] != tr['GCN2']['id'] and h['trang_thai'] == m.KT.CHO_CHUYEN
    assert h['can_kiem'] is True and h['ly_do_kiem'] == 'bia_doi'                        # bìa đổi, mã vẫn là mã máy đọc từ bìa cũ
    r = may.post(f'{URL}/trang', data={'id': hs['id'], 'loai': 'gt'}, files={'tep': ('the.jpg', _jpeg(), 'image/jpeg')})
    assert r.status_code == 200 and [t['stt'] for t in m.kho.doc(hs['id'])['trang'] if t['loai'] == 'GT'] == [1, 2]
    d = may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()
    assert len(d['trang']['GT']) == 2 and may.get(f'{URL}/anh', params={'id': hs['id'], 'trang': d['trang']['GT'][1]['id']}).status_code == 200
    assert may.post(f'{URL}/trang', data={'id': hs['id'], 'loai': 'GCN'}, files={'tep': ('a.txt', b'khong phai anh', 'text/plain')}).status_code in (415, 422)
    assert may.post(f'{URL}/trang', data={'id': hs['id'], 'loai': 'XX'}, files={'tep': ('a.jpg', _jpeg(), 'image/jpeg')}).status_code == 422
    assert may.post(f'{URL}/trang', data={'id': hs['id'], 'loai': 'GCN', 'thay': 'tkhongco'},
                    files={'tep': ('a.jpg', _jpeg(), 'image/jpeg')}).status_code == 404


def _phien_da_ocr(m, ma, thon='An Đức'):
    """Phiên ocr_<thôn> giả đã OCR hồ sơ `ma` (+ hồ sơ HS9 không liên quan): JSON, bản sao PDF, manifest, tong_ket, bảng rà soát."""
    import json
    from conftest import pdf_gia
    from ocr import review
    td = m.cfg.thu_muc_dot(m.cfg.phien_ocr_cua(thon))

    def dong(i, ma_):
        r = {c: '' for c, _ in review.DATA_COLUMNS}
        r.update({'_id': i, '_ma_ho_so': ma_, 'C': ma_, 'H': 'A', '_phan_loai': 'Thiếu D', '_issues': [], '_file_gcn': f'{ma_} - GCN.pdf'})
        return r
    rows = [dong(f'{ma}#1', ma), dong(f'{ma}#2', ma), dong('HS9#1', 'HS9')]
    files = []
    for ma_ in (ma, 'HS9'):
        pdf_gia(td['HO_SO'] / ma_ / f'{ma_} - GCN.pdf')
        (td['HO_SO'] / ma_ / f'{ma_}.json').write_text(json.dumps({'ma_ho_so': ma_, 'documents': [], 'rows': [r for r in rows if r['_ma_ho_so'] == ma_]},
                                                                  default=str), encoding='utf-8')
        files.append({'ten_file': f'{ma_} - GCN.pdf', 'duong_dan': f'{ma_}/{ma_} - GCN.pdf', 'ma_ho_so': ma_, 'loai': 'GCN', 'trang_thai': 'ok',
                      'so_trang': 1})
    td['MANIFEST'].write_text(json.dumps({'dot': td['DOT'].name, 'don_vi': thon, 'nguon': 'x', 'files': files}), encoding='utf-8')
    td['TONG_KET'].write_text(json.dumps({'dot': td['DOT'].name, 'dong_sau_tach': 3, 'can_bo_sung': 3, 'ho_so': 2, 'trang_ok': 2}), encoding='utf-8')
    review.write_review(td['RA_SOAT'], rows, [], {ma: (1, 0), 'HS9': (1, 0)})
    review.update_review(td['RA_SOAT'], {f'{ma}#2': {'_trang_thai': review.STATUS_DA, '_ghi_chu': 'người kiểm đã ghi'}})
    return td


def test_thu_hoi_ho_so_da_chuyen_da_ocr(m, may, dv, kich_ban):
    """Thu hồi hồ sơ đã chuyển + đã OCR: dòng rà soát của mã → Loại bỏ (giữ ghi chú người kiểm), ho_so/<Mã>/ của phiên → _cu_<giờ>/,
    manifest bỏ mục, thư mục trong ho_so_quet → tiep_nhan/_thu_hoi/, hồ sơ về Chờ chuyển và chuyển lại được; hồ sơ khác của phiên nguyên."""
    import json
    from may_chu import chuyen as CH
    from ocr import review
    ma = 'AA 00305474'
    hs = _ho_so(m, ma, False)
    assert may.post(f'{URL}/ho-so/thu-hoi', json={'id': hs['id']}).status_code == 409                    # chưa chuyển
    dd = m.cfg.can_dia_ban()
    assert CH.chuyen_vao_ho_so_quet(m.kho, hs['id'], dd)['trang_thai'] == m.KT.DA_CHUYEN
    quet = m.cfg.thu_muc_nguon_ocr('An Đức') / ma
    assert quet.is_dir()
    td = _phien_da_ocr(m, ma)
    d = may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()
    assert d['trang_thai'] == 'da_chuyen' and d['da_ocr'] == ['ocr_an_duc']
    assert may.post(f'{URL}/ho-so/xoa', json={'id': hs['id']}).json()['ma'] == 'da_chuyen'               # phải thu hồi trước
    dv.viec.chay('thu', 'Đọc bản đồ', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        assert may.post(f'{URL}/ho-so/thu-hoi', json={'id': hs['id']}).status_code == 423
    finally:
        dv.viec.runner.stop()
    assert quet.is_dir() and (td['HO_SO'] / ma).is_dir()
    for _ in range(100):                                    # runner dừng hẳn rồi mới thu hồi
        if not dv.viec.dang_chay():
            break
        time.sleep(0.1)
    r = may.post(f'{URL}/ho-so/thu-hoi', json={'id': hs['id']})
    assert r.status_code == 200, r.json()
    kq = r.json()
    assert kq['so_dong'] == 2 and kq['phien'][0]['phien'] == 'ocr_an_duc' and kq['thu_muc'].startswith('tiep_nhan/_thu_hoi/')
    assert not quet.exists() and (m.cfg.DIA_BAN_DIR / kq['thu_muc'] / f'{ma} - GCN.pdf').is_file()
    assert not (td['HO_SO'] / ma).exists() and (td['HO_SO'] / 'HS9' / 'HS9.json').is_file()
    cu = [p for p in td['DOT'].glob('_cu_*/ho_so/*')]
    assert [p.name for p in cu] == [ma] and (cu[0] / f'{ma}.json').is_file()
    bang = {x['_id']: x for x in review.read_review(td['RA_SOAT'])}
    assert bang[f'{ma}#1']['_trang_thai'] == review.STATUS_LOAI and bang[f'{ma}#1']['_ghi_chu_kiem'].startswith('Thu hồi ở trang Tiếp nhận')
    assert bang[f'{ma}#2']['_trang_thai'] == review.STATUS_LOAI and bang[f'{ma}#2']['_ghi_chu_kiem'] == 'người kiểm đã ghi'
    assert bang['HS9#1']['_trang_thai'] == review.STATUS_CHUA
    mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
    assert [f['ma_ho_so'] for f in mf['files']] == ['HS9'] and mf['lan_chay'][-1]['go_ho_so'] == ma
    tk = json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
    assert tk['dong_sau_tach'] == 1 and tk['ho_so'] == 1
    assert m.cfg.ho_so_da_ocr(chi_ma=[ma]) == {}
    h = m.kho.doc(hs['id'])
    assert h['trang_thai'] == m.KT.CHO_CHUYEN and h['chuyen']['thu_hoi']['phien'] == ['ocr_an_duc']
    assert 'Đã thu hồi khỏi thư mục quét' in may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()['cau']
    assert CH.chuyen_vao_ho_so_quet(m.kho, hs['id'], dd)['trang_thai'] == m.KT.DA_CHUYEN and quet.is_dir()   # chuyển lại: không còn báo trùng


def test_sua_ho_so_qua_may_chu_tiep_nhan(m, may, may_chu_gia):
    """Máy chủ tiếp nhận đang chạy → lệnh sửa đi qua API quản trị của nó (không ghi thẳng); thu hồi với máy chủ bản cũ (không báo
    phien_ban ≥ 1.1) → 409 may_chu_cu TRƯỚC khi dời gì."""
    from may_chu import chuyen as CH
    hs = _ho_so(m, 'AA 00305474', False)
    g = may_chu_gia()
    rev = m.kho.doc(hs['id'])['rev']
    assert may.post(f'{URL}/ho-so/mo-lai', json={'id': hs['id'], 'rev': rev}).status_code == 200
    assert g.goi[-1] == ('POST', f'/quan-tri/ho-so/{hs["id"]}/mo-lai', {'rev': rev})
    assert m.kho.doc(hs['id'])['trang_thai'] == m.KT.CHO_CHUYEN                                          # tiến trình kia ghi, không phải ta
    r = may.post(f'{URL}/trang', data={'id': hs['id'], 'loai': 'GT'}, files={'tep': ('the.jpg', _jpeg(), 'image/jpeg')})
    assert r.status_code == 200 and g.goi[-1][1] == f'/quan-tri/ho-so/{hs["id"]}/trang'
    than = g.goi[-1][2]
    assert than['loai'] == 'GT' and than['thay'] is None and than['rong'] == 800 and len(than['op']) >= 12 and than['anh_b64'][:4] == '/9j/'
    assert CH.chuyen_vao_ho_so_quet(m.kho, hs['id'], m.cfg.can_dia_ban())['trang_thai'] == m.KT.DA_CHUYEN
    quet = m.cfg.thu_muc_nguon_ocr('An Đức') / 'AA 00305474'
    r = may.post(f'{URL}/ho-so/thu-hoi', json={'id': hs['id']})
    assert r.status_code == 409 and r.json()['ma'] == 'may_chu_cu' and quet.is_dir() and m.kho.doc(hs['id'])['trang_thai'] == m.KT.DA_CHUYEN


def test_thu_hoi_bang_ra_soat_dang_mo_thi_chua_doi_gi(m, may, monkeypatch):
    """Bảng rà soát đang mở trong Excel (ghi ném PermissionError) → 423 file_dang_mo: thư mục quét đã dời được trả về chỗ, kết quả OCR,
    bảng và hồ sơ nguyên như trước — bấm lại sau khi đóng file thì thu hồi được."""
    from may_chu import chuyen as CH
    from ocr import review
    ma = 'AA 00305474'
    hs = _ho_so(m, ma, False)
    assert CH.chuyen_vao_ho_so_quet(m.kho, hs['id'], m.cfg.can_dia_ban())['trang_thai'] == m.KT.DA_CHUYEN
    quet = m.cfg.thu_muc_nguon_ocr('An Đức') / ma
    td = _phien_da_ocr(m, ma)
    that = review.update_review

    def dang_mo(*a, **k):
        raise PermissionError(13, 'Permission denied')
    monkeypatch.setattr(review, 'update_review', dang_mo)
    r = may.post(f'{URL}/ho-so/thu-hoi', json={'id': hs['id']})
    assert r.status_code == 423 and r.json()['ma'] == 'file_dang_mo'
    assert (quet / f'{ma} - GCN.pdf').is_file() and (td['HO_SO'] / ma / f'{ma}.json').is_file()
    assert not list((m.cfg.TIEP_NHAN_DIR / m.KT.THU_MUC_THU_HOI).glob('*')) and m.kho.doc(hs['id'])['trang_thai'] == m.KT.DA_CHUYEN
    assert {x['_id']: x['_trang_thai'] for x in review.read_review(td['RA_SOAT'])}[f'{ma}#1'] == review.STATUS_CHUA
    monkeypatch.setattr(review, 'update_review', that)
    assert may.post(f'{URL}/ho-so/thu-hoi', json={'id': hs['id']}).status_code == 200 and not quet.exists()


def test_ban_khong_ocr_chuyen_khong_xep_hang_buoc4(m, may, dv, monkeypatch):
    """Bản không chạy OCR (dong_goi --khong-ocr): Chuyển vẫn đưa hồ sơ vào thư mục quét của thôn nhưng không xếp hàng Bước 4."""
    import config
    monkeypatch.setattr(config, 'KHONG_OCR', True)
    _ho_so(m, 'AA 00305474', False)
    monkeypatch.setattr(dv.viec.runner, 'start', lambda *a, **k: pytest.fail('không được chạy Bước 4'))
    r = may.post(f'{URL}/chuyen', json={})
    assert r.status_code == 200, r.json()
    assert r.json()['so_da_chuyen'] == 1 and r.json()['hang_doi'] is None and dv.noi_bo.lay(f'tiep_nhan_ocr:{dv.root}') is None
    assert sorted(p.name for p in (m.cfg.thu_muc_nguon_ocr('An Đức') / 'AA 00305474').iterdir()) == ['AA 00305474 - GCN.pdf']


# ------------------------------------------------------------------------------------------------ chế độ tripod (12/11/2026)
TRIPOD_OK = {'san_sang': True, 'thiet_bi': {'id': 'tb1', 'ten': 'Máy A'}, 'anh': {'rong': 4000, 'cao': 3000, 'kieu': 'anh'}, 'dang_chup': False}


def _may_chu_tripod(dv, monkeypatch, tra):
    """Máy chủ tiếp nhận đang chạy (giả, không mở cổng): mọi lời gọi qua cầu được ghi lại (phương thức, đường, thân, hết giờ) và trả
    `tra[đường]` (mặc định 200 {})."""
    goi = []
    monkeypatch.setattr(dv.tiep_nhan, 'kiem', lambda dia_ban=None: 'chay')
    monkeypatch.setattr(dv.tiep_nhan, 'suc_khoe', lambda nho=True: ('chay', {'url': 'https://192.168.1.9:8530/', 'https': True}))

    def gia(path, method='GET', body=None, timeout=2.0, tho=False):
        goi.append((method, path, body, timeout))
        return tra.get(path, (200, {}))
    monkeypatch.setattr(dv.tiep_nhan, 'goi', gia)
    return goi


def test_tripod_trang_thai_va_lien_ket_https(m, may, dv, monkeypatch):
    """trang-thai kèm điện thoại tripod (máy chủ tắt → chưa sẵn sàng) + danh sách thôn cho nút Hồ sơ mới; máy chủ tiếp nhận chạy HTTPS →
    liên kết / mã QR ghép nối là https://."""
    d = may.get(f'{URL}/trang-thai').json()
    assert d['tripod'] == {'san_sang': False, 'ten': '', 'rong': 0, 'cao': 0, 'kieu': ''} and d['thon_ds'] == ['An Đức']
    _may_chu_tripod(dv, monkeypatch, {'/quan-tri/tripod': (200, TRIPOD_OK),
                                      '/quan-tri/phien': (200, {'mo': True, 'pin': '1234', 'mo_luc': '2026-11-12T08:00:00'})})
    d = may.get(f'{URL}/trang-thai').json()
    assert d['tripod'] == {'san_sang': True, 'ten': 'Máy A', 'rong': 4000, 'cao': 3000, 'kieu': 'anh'}
    assert may.get(f'{URL}/ket-noi').json()['url'] == f'https://192.168.1.9:{dv.tiep_nhan.cong}/?pin=1234'
    # máy chủ báo vân tay CA → liên kết / mã QR kèm fp= (app Bá Nin Quét kiểm CA trước khi gửi PIN); máy chủ chạy HTTP thì không kèm
    vt = 'ab' * 32
    monkeypatch.setattr(dv.tiep_nhan, 'suc_khoe', lambda nho=True: ('chay', {'url': 'https://192.168.1.9:8530/', 'https': True, 'van_tay_ca': vt}))
    d = may.get(f'{URL}/ket-noi').json()
    assert d['url'] == f'https://192.168.1.9:{dv.tiep_nhan.cong}/?pin=1234&fp={vt}' and d['qr'].startswith('data:image/png;base64,')
    from api.routers import tiep_nhan as TNR
    assert TNR.lien_ket_qr(dv, {'url': 'https://192.168.1.9:8530/', 'van_tay_ca': vt}, '1234', don=True)[0].endswith(f'?pin=1234&fp={vt}&don=1')
    assert TNR.lien_ket_qr(dv, {'url': 'http://192.168.1.9:8530/', 'van_tay_ca': vt}, '1234')[0].endswith('/?pin=1234')
    monkeypatch.setattr(dv.tiep_nhan, 'suc_khoe', lambda nho=True: ('chay', {'url': 'https://192.168.1.9:8530/', 'https': True}))
    # máy chủ tiếp nhận bản cũ chưa có tuyến tripod / đang bận: trang vẫn nạp được, tripod chưa sẵn sàng
    _may_chu_tripod(dv, monkeypatch, {'/quan-tri/tripod': (404, {'loi': 'Not Found'})})
    assert may.get(f'{URL}/trang-thai').json()['tripod']['san_sang'] is False
    monkeypatch.setattr(dv.tiep_nhan, 'goi', lambda *a, **k: (_ for _ in ()).throw(CTN.MayChuBan('hết giờ')))
    assert dv.tiep_nhan.tripod()['san_sang'] is False


def test_tripod_chup_vao_ho_so_dang_xem(m, may, dv, monkeypatch):
    """Bấm Chụp: lệnh mang đúng hồ sơ + loại (+ trang cần chụp lại) sang máy chủ tiếp nhận, chờ đủ lâu cho ảnh về; trả trang vừa có và
    cỡ ảnh gốc; ảnh là khung hình video nhỏ thì kèm cảnh báo."""
    hs = _ho_so(m, None, True, hoan_tat=False)
    trang = {'id': 'gcn-2', 'loai': 'GCN', 'stt': 2, 'rong': 2500, 'cao': 1875}
    tra = {'/quan-tri/tripod/chup': (200, {'trang': trang, 'rev': 5, 'anh_goc': {'rong': 4000, 'cao': 3000, 'kieu': 'anh', 'kb': 900}, 'thiet_bi': 'Máy A'})}
    goi = _may_chu_tripod(dv, monkeypatch, tra)
    r = may.post(f'{URL}/tripod/chup', json={'id': hs['id'], 'loai': 'gcn'})
    assert r.status_code == 200 and r.json() == {'ok': True, 'trang': {'id': 'gcn-2', 'loai': 'GCN', 'stt': 2}, 'thiet_bi': 'Máy A',
                                                 'anh': {'rong': 4000, 'cao': 3000, 'kieu': 'anh', 'canh_bao': ''}}
    assert goi[-1][:3] == ('POST', '/quan-tri/tripod/chup', {'kieu': 'ho_so', 'ho_so_id': hs['id'], 'loai': 'GCN', 'thay': None})
    assert goi[-1][3] > 30                                                         # chờ lâu hơn 30 giây máy chủ tiếp nhận đợi ảnh
    tid = m.kho.doc(hs['id'])['trang'][0]['id']
    tra['/quan-tri/tripod/chup'] = (200, {'trang': trang, 'anh_goc': {'rong': 1280, 'cao': 720, 'kieu': 'khung', 'kb': 200}})
    r = may.post(f'{URL}/tripod/chup', json={'id': hs['id'], 'loai': 'GCN', 'thay': tid})
    assert goi[-1][2]['thay'] == tid and '1280×720' in r.json()['anh']['canh_bao'] and 'khung hình video' in r.json()['anh']['canh_bao']

    # kiểm trước khi ra lệnh: loại sai, trang lạ, hồ sơ lạ, hồ sơ không còn Đang chụp → không lời gọi nào sang máy chủ tiếp nhận
    so = len(goi)
    assert may.post(f'{URL}/tripod/chup', json={'id': hs['id'], 'loai': 'XX'}).status_code == 422
    assert may.post(f'{URL}/tripod/chup', json={'id': hs['id'], 'loai': 'GCN', 'thay': 'la'}).status_code == 404
    assert may.post(f'{URL}/tripod/chup', json={'id': '../x', 'loai': 'GCN'}).status_code == 422
    xong = _ho_so(m, 'AA 00305474', False)
    r = may.post(f'{URL}/tripod/chup', json={'id': xong['id'], 'loai': 'GCN'})
    assert r.status_code == 409 and r.json()['ma'] == 'khong_dang_chup' and 'Mở lại để chụp' in r.json()['loi'] and len(goi) == so


def test_tripod_loi_cua_may_chu_tiep_nhan_thanh_cau_ro(m, may, dv, monkeypatch):
    hs = _ho_so(m, None, True, hoan_tat=False)
    than = {'id': hs['id'], 'loai': 'GT'}
    r = may.post(f'{URL}/tripod/chup', json=than)                                  # máy chủ tiếp nhận tắt hẳn (cổng không ai nghe)
    assert r.status_code == 409 and r.json()['ma'] == 'may_chu_tat'
    tra = {}
    _may_chu_tripod(dv, monkeypatch, tra)
    for ma, loi, mong_ma, mong_http in ((409, 'Chưa có điện thoại nào ở chế độ tripod', 'tripod_chua_san_sang', 409),
                                         (409, 'Điện thoại đang chụp ảnh trước — chờ xong rồi bấm lại.', 'tripod_chua_san_sang', 409),
                                         (504, 'Điện thoại tripod không gửi ảnh về trong 30 giây', 'tripod_loi', 502),
                                         (502, 'Điện thoại tripod không chụp được: camera chưa có hình', 'tripod_loi', 502),
                                         (404, 'Not Found', 'may_chu_cu', 409)):
        tra['/quan-tri/tripod/chup'] = (ma, {'loi': loi})
        r = may.post(f'{URL}/tripod/chup', json=than)
        assert r.status_code == mong_http and r.json()['ma'] == mong_ma, (ma, r.json())
        assert (loi in r.json()['loi']) or mong_ma == 'may_chu_cu'
    assert 'chưa có chế độ tripod' in r.json()['loi']                              # bản cũ: bảo khởi động lại, không hiện "Not Found"
    monkeypatch.setattr(dv.tiep_nhan, 'goi', lambda *a, **k: (_ for _ in ()).throw(CTN.MayChuBan('hết giờ')))
    assert may.post(f'{URL}/tripod/chup', json=than).json()['ma'] == 'may_chu_ban'
    assert m.kho.doc(hs['id'])['trang'] == _ho_so_trang(m, hs)                     # trang Tiếp nhận không tự ghi gì


def _ho_so_trang(m, hs):
    return m.kho.doc(hs['id'])['trang']


def test_tripod_ho_so_moi_tu_may_tinh(m, may, dv, monkeypatch):
    """Hồ sơ mới: thôn phải thuộc danh sách thôn; máy chủ tiếp nhận tạo (gán cho điện thoại tripod) và trả id để trang mở ngay."""
    goi = _may_chu_tripod(dv, monkeypatch, {'/quan-tri/ho-so': (200, {'id': '20261112_080000_tb1_ab12', 'trang_thai': 'dang_chup'})})
    r = may.post(f'{URL}/ho-so/moi', json={'thon': 'An Đức'})
    assert r.status_code == 200 and r.json() == {'ok': True, 'id': '20261112_080000_tb1_ab12', 'ngay': TN.hom_nay().isoformat(), 'thon': 'An Đức'}
    assert goi[-1][:3] == ('POST', '/quan-tri/ho-so', {'thon': 'An Đức'})
    so = len(goi)
    for thon in ('Thôn lạ', ''):
        assert may.post(f'{URL}/ho-so/moi', json={'thon': thon}).status_code == 422
    assert len(goi) == so
    _may_chu_tripod(dv, monkeypatch, {'/quan-tri/ho-so': (409, {'loi': 'Chưa có điện thoại nào ở chế độ tripod'})})
    r = may.post(f'{URL}/ho-so/moi', json={'thon': 'An Đức'})
    assert r.status_code == 409 and r.json()['ma'] == 'tripod_chua_san_sang'


def test_cau_tu_do_https_va_nhan_ra_may_chu_khac_qua_chung_chi(m, dv, monkeypatch, tmp_path):
    """Cầu nối tự dò giao thức và nhớ: thư mục dữ liệu chưa có CA thì gọi HTTP trước (gặp máy chủ HTTPS thì gọi lại bằng HTTPS), đã có
    CA thì gọi HTTPS trước; chứng chỉ phải do CA trong thư mục dữ liệu NÀY ký — CA khác (máy chủ tiếp nhận của thư mục dữ liệu khác) →
    trạng thái 'khac', không coi là bản cũ để tắt, không gửi gì qua nó."""
    import json
    import ssl
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    pytest.importorskip('cryptography')
    from may_chu import mang, tls
    b = dv.tiep_nhan
    goi = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            goi.append(self.path)
            than = json.dumps({'ok': True, 'goc': mang.dau_goc(m.cfg.DATA_ROOT), 'https': True}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(than)))
            self.end_headers()
            self.wfile.write(than)

    def may_chu(thu_muc_tls):
        k = tls.dam_bao(thu_muc_tls, {'127.0.0.1'})
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(k['chung_chi']), str(k['khoa']))
        sv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        sv.socket = ctx.wrap_socket(sv.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=sv.serve_forever, daemon=True).start()
        return sv

    khac = may_chu(tmp_path / 'thu_muc_du_lieu_khac' / 'tls')                       # thư mục dữ liệu này CHƯA có CA: HTTP trước rồi HTTPS
    try:
        monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(khac.server_address[1]))
        assert b._giao_thuc is None and b.suc_khoe(nho=False)[0] == 'khac' and not goi
    finally:
        khac.shutdown()
        khac.server_close()
    cua_ta = may_chu(m.cfg.duong_dan(m.cfg.DATA_ROOT)['HE_THONG_TIEP_NHAN'] / tls.THU_MUC)
    try:
        monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(cua_ta.server_address[1]))
        assert b.suc_khoe(nho=False)[0] == 'chay' and b._giao_thuc == 'https' and goi == ['/api/suc-khoe']
        assert b.goi('/api/suc-khoe')[0] == 200 and len(goi) == 2                   # lần sau gọi thẳng HTTPS
    finally:
        cua_ta.shutdown()
        cua_ta.server_close()
    khac = may_chu(tmp_path / 'thu_muc_du_lieu_khac' / 'tls')
    try:
        monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(khac.server_address[1]))
        so = len(goi)
        tt, sk = b.suc_khoe(nho=False)
        assert tt == 'khac' and sk.get('goc') and len(goi) == so                    # bắt tay bị từ chối: không yêu cầu nào tới ứng dụng kia
        assert b.thay_ban_cu(sk) is False                                           # có dấu → không phải "bản cũ của dự án" để tắt
        with pytest.raises(CTN.MayChuBan):
            b.goi('/quan-tri/phien', 'POST', {})
    finally:
        khac.shutdown()
        khac.server_close()


def test_kiem_lo_tren_trang_thai_va_chuyen_bo_ho_so_loi(m, may, dv, monkeypatch):
    """13/11/2026 (kế hoạch giai đoạn 2 mục 6): mỗi hàng có mức kiểm; hồ sơ lỗi (trùng mã trong ngày) không chuyển kể cả khi tích ô,
    cảnh báo (thiếu GT, GCN 1 trang) vẫn chuyển."""
    a = _ho_so(m, 'AB 123456', False)
    b = _ho_so(m, 'AB 123456', False)
    c = _ho_so(m, 'CD 654321', False)
    d = may.get(f'{URL}/trang-thai').json()
    hang = {r['id']: r for r in d['ds']}
    assert hang[a['id']]['kiem'] == hang[b['id']]['kiem'] == 'loi' and hang[c['id']]['kiem'] == 'canh_bao'
    assert any(x.startswith('Trùng mã với hồ sơ chụp lúc') for x in hang[a['id']]['kiem_cau']) and 'Chưa có GT' in hang[c['id']]['kiem_cau']
    assert d['kiem'] == {'dat': 0, 'kiem': 0, 'canh_bao': 1, 'loi': 2} and d['chuyen_ngay'] == d['chuyen_khi_tich'] == 1 and d['don'] == []
    ct = may.get(f'{URL}/ho-so', params={'id': a['id']}).json()
    assert ct['kiem'][0]['muc'] == 'loi' and ct['trang']['GCN'][0]['xoay'] == 0
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (False, 'giả'))
    r = may.post(f'{URL}/chuyen', json={'ca_chua_kiem': True})
    assert r.status_code == 200 and [k['ma'] for k in r.json()['ket_qua']] == ['CD 654321']
    assert m.kho.doc(a['id'])['trang_thai'] == m.KT.CHO_CHUYEN == m.kho.doc(b['id'])['trang_thai']
    assert dv.noi_bo.lay(f'tiep_nhan_ocr:{dv.root}').cho_xong(10)
    r = may.post(f'{URL}/chuyen', json={'ca_chua_kiem': True})
    assert r.status_code == 409 and r.json()['ma'] == 'co_loi'


def test_sua_trang_xoay_doi_loai_doi_nhom_qua_api(m, may):
    """13/11/2026 (mục 8): xoay chỉ ghi số độ — /anh trả ảnh đã xoay; đổi loại, đổi nhóm; việc lạ 422; hồ sơ đã chuyển không sửa."""
    hs = _ho_so(m, 'AB 123456', False, gcn=2, gt=1)
    g1, g2 = [t['id'] for t in hs['trang'] if t['loai'] == 'GCN']
    r = may.post(f'{URL}/trang/sua', json={'id': hs['id'], 'trang': g1, 'viec': 'xoay_phai', 'rev': hs['rev']})
    assert r.status_code == 200, r.json()
    anh = Image.open(io.BytesIO(may.get(f'{URL}/anh', params={'id': hs['id'], 'trang': g1}).content))
    assert anh.size == (600, 800)                                               # ảnh 800 × 600 xoay 90°
    assert may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()['trang']['GCN'][0]['xoay'] == 90
    assert may.post(f'{URL}/trang/sua', json={'id': hs['id'], 'trang': g1, 'viec': 'xoa'}).status_code == 422
    assert may.post(f'{URL}/trang/sua', json={'id': hs['id'], 'trang': 'tkhong', 'viec': 'len'}).status_code == 404
    assert may.post(f'{URL}/trang/sua', json={'id': hs['id'], 'trang': g2, 'viec': 'doi_loai'}).status_code == 200
    assert {l: len(v) for l, v in may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()['trang'].items()} == {'GCN': 1, 'GT': 2}
    r = may.post(f'{URL}/trang/sua', json={'id': hs['id'], 'trang': g1, 'viec': 'doi_loai'})
    assert r.status_code == 422 and 'ít nhất một trang GCN' in r.json()['loi']
    assert may.post(f'{URL}/ho-so/doi-nhom', json={'id': hs['id']}).status_code == 200
    assert {l: len(v) for l, v in may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()['trang'].items()} == {'GCN': 2, 'GT': 1}
    m.kho.dat_trang_thai(hs['id'], m.KT.DA_CHUYEN, 'chuyen')
    assert may.post(f'{URL}/trang/sua', json={'id': hs['id'], 'trang': g1, 'viec': 'xoay_trai'}).status_code == 422



def test_chinh_4_goc_qua_api_doi_khung_theo_xoay(m, may):
    """14/11/2026 (học CamScan): góc chấm trên ảnh đang hiện (đã xoay) đổi về khung ảnh gốc; /anh trả ảnh đã nắn, nan=0 ảnh chỉ xoay;
    /ho-so trả lại góc theo ảnh đang hiện; tứ giác sai 422 trường goc; null = Lấy lại ảnh gốc; hồ sơ đã chuyển 422."""
    hs = _ho_so(m, 'AB 123456', False, gcn=2)
    g1, g2 = [t['id'] for t in hs['trang'] if t['loai'] == 'GCN']
    assert may.post(f'{URL}/trang/sua', json={'id': hs['id'], 'trang': g2, 'viec': 'xoay_phai'}).status_code == 200
    rev = m.kho.doc(hs['id'])['rev']
    goc = [[0.1, 0.0], [0.6, 0.0], [0.6, 1.0], [0.1, 1.0]]                       # trên ảnh 600 × 800 đang hiện: dải 300 × 800
    r = may.post(f'{URL}/trang/nan', json={'id': hs['id'], 'trang': g2, 'goc': goc, 'rev': rev})
    assert r.status_code == 200, r.json()
    t = m.kho.trang_cua(m.kho.doc(hs['id']), g2)
    assert t['goc'] == [[0.0, 0.4], [1.0, 0.4], [1.0, 0.9], [0.0, 0.9]]                 # dải ngang của ảnh gốc 800 × 600
    assert may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()['trang']['GCN'][1]['goc'] == goc
    anh = Image.open(io.BytesIO(may.get(f'{URL}/anh', params={'id': hs['id'], 'trang': g2}).content))
    assert abs(anh.width - 300) <= 2 and abs(anh.height - 800) <= 2
    tho = Image.open(io.BytesIO(may.get(f'{URL}/anh', params={'id': hs['id'], 'trang': g2, 'nan': 0}).content))
    assert tho.size == (600, 800)
    r = may.post(f'{URL}/trang/nan', json={'id': hs['id'], 'trang': g2, 'goc': goc[::-1]})
    assert r.status_code == 422 and r.json()['truong'] == 'goc' and 'trái trên' in r.json()['loi']
    assert may.post(f'{URL}/trang/nan', json={'id': hs['id'], 'trang': g2, 'goc': goc, 'rev': rev}).status_code == 409   # rev cũ
    assert may.post(f'{URL}/trang/nan', json={'id': hs['id'], 'trang': 'tkhong', 'goc': goc}).status_code == 404
    assert may.post(f'{URL}/trang/nan', json={'id': hs['id'], 'trang': g2, 'goc': None}).status_code == 200
    assert 'goc' not in m.kho.trang_cua(m.kho.doc(hs['id']), g2)
    assert may.get(f'{URL}/ho-so', params={'id': hs['id']}).json()['trang']['GCN'][1]['goc'] is None
    m.kho.dat_trang_thai(hs['id'], m.KT.DA_CHUYEN, 'chuyen')
    assert may.post(f'{URL}/trang/nan', json={'id': hs['id'], 'trang': g1, 'goc': goc}).status_code == 422


def test_doc_vung_dien_ma_khong_ghi_ho_so(m, may, monkeypatch):
    """14/11/2026 (học CamScan "Chọn vùng OCR"): đọc mã chỉ trong vùng khoanh trên ảnh như đang hiện; không ghi ho_so.json; vùng quá
    nhỏ 422; máy không có RapidOCR 409."""
    from ocr import toa_do
    hs = _ho_so(m, None, True)
    bia = hs['trang'][0]['id']
    rev = m.kho.doc(hs['id'])['rev']
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'khung_dong', lambda im, luong=None: [['Số AB 123456', 0.2, 0.4, 0.8, 0.6, 0.9], ['CD 654321', 0, 0, 0.1, 0.05, 0.99]])
    r = may.post(f'{URL}/doc-vung', json={'id': hs['id'], 'trang': bia, 'vung': [0.6, 0.8, 0.9, 0.86]})
    assert r.status_code == 200 and r.json() == {'ma': 'AB 123456', 'ung_vien': ['AB 123456']}
    assert m.kho.doc(hs['id'])['rev'] == rev
    assert may.post(f'{URL}/doc-vung', json={'id': hs['id'], 'trang': bia, 'vung': [0.5, 0.5, 0.501, 0.6]}).status_code == 422
    assert may.post(f'{URL}/doc-vung', json={'id': hs['id'], 'trang': bia, 'vung': [0.5, 0.5]}).status_code == 422
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: False)
    r = may.post(f'{URL}/doc-vung', json={'id': hs['id'], 'trang': bia, 'vung': [0.6, 0.8, 0.9, 0.86]})
    assert r.status_code == 409 and r.json()['ma'] == 'khong_rapidocr' and 'RapidOCR' in r.json()['loi']

def test_don_vung_cho_ngay_cu_da_chuyen_het(m, may, monkeypatch):
    """13/11/2026 (mục 15): ngày cũ hơn 7 ngày mà mọi hồ sơ đã chuyển → trang-thai nhắc; dọn dời ảnh vào _thung_rac, ảnh vẫn xem được;
    ngày không đủ điều kiện → 409."""
    from datetime import datetime
    hs = m.kho.tao_ho_so('An Đức', {'id': 'tb1', 'ten': 'Máy A'}, 't/p', luc=datetime(2026, 10, 1, 9, 0, 0))
    jpeg, w, h = m.ANH.chuan_hoa_anh(_jpeg())
    t, _, _ = m.kho.them_trang(hs['id'], 'GCN', jpeg, w, h, 'op-cu-000000001')
    m.kho.dat_ma(hs['id'], 'AB 123456', 'giao_dien')
    m.kho.hoan_tat(hs['id'])
    _ho_so(m, 'CD 654321', False)                                               # hôm nay: còn chờ chuyển
    assert may.get(f'{URL}/trang-thai').json()['don'] == []
    assert may.post(f'{URL}/don-vung-cho', json={'ngay': ['2026-10-01']}).status_code == 409
    m.kho.dat_trang_thai(hs['id'], m.KT.DA_CHUYEN, 'chuyen')
    assert may.get(f'{URL}/trang-thai').json()['don'] == [{'ngay': '2026-10-01', 'nhan': '01.10.26', 'so': 1}]
    assert may.post(f'{URL}/don-vung-cho', json={'ngay': [date.today().isoformat()]}).status_code == 409
    assert may.post(f'{URL}/don-vung-cho', json={'ngay': []}).status_code == 422
    r = may.post(f'{URL}/don-vung-cho', json={'ngay': ['2026-10-01']})
    assert r.status_code == 200 and r.json()['so_ho_so'] == 1
    assert not (m.kho.thu_muc(hs['id']) / 'GCN 1.jpg').exists() and may.get(f'{URL}/trang-thai').json()['don'] == []
    assert may.get(f'{URL}/anh', params={'id': hs['id'], 'trang': t['id']}).status_code == 200
