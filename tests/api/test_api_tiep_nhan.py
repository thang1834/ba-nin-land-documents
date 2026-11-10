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
