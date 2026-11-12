"""Trang Quản trị địa bàn (/api/quan-tri-dia-ban/…, chế độ máy): thêm địa bàn, mã xã, danh sách đã làm, danh sách thôn — các hộp từng
ở thanh bên, 01-vo-ung-dung.md mục 4, 12 và "Bổ sung sau soát" D.5, D.10–D.22, D.25, D.66–D.74, D.99, D.106–D.118. File này không chạy
trên bản đóng gói (tests/conftest.py collect_ignore — gói không có router quản trị). Mọi lệnh ghi: 409 ngữ cảnh lệch (tab khác đổi địa bàn — B1),
423 đang chạy việc, 422 dữ liệu sai — và không ghi gì khi bị từ chối. Dữ liệu giả, không tên người thật."""

import json
import threading

from test_da_lam import TIEU_DE  # noqa: F401 — cùng mẫu BIEU 01 với test của lõi
from test_da_lam import bieu1_moi

DONG_GIA = [('XX 000001', '7', '302', '136', '302', 'Người A', 'Thôn 1'), ('XX 000002', '7', '303', '136', '303', 'Người B', 'Thôn 2')]


def _cau_hinh(cfg):
    f = cfg.DATA_ROOT / 'data' / 'cau_hinh.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}


def _ban(dv, kich_ban):
    """Một việc chạy dài (giữ runner bận) — test 423."""
    dv.viec.chay('thu', 'Việc thử', kich_ban('ngu.py', 'import time\ntime.sleep(30)\n'), [], dia_ban='t/p')


def _hai_dia_ban(cfg, may):
    """Tạo thêm địa bàn bac_ninh/cam_ly; tab `may` đổi sang đó → tab khác (vẫn mang t/p) bị 409."""
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    assert may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'}).status_code == 200


# ---------------------------------------------------------------- Thêm địa bàn (máy)
def test_kiem_ten_may(dia_ban_tam, may):
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': ' Bắc  Ninh ', 'phuong': 'Cẩm Lý'}).json()
    assert d['du'] and d['ma'] == 'bac_ninh/cam_ly' and d['nhanh'] == 'may' and d['nut'] == 'Tạo địa bàn' and not d['da_co']
    assert d['tinh'] == 'Bắc Ninh' and d['chu_thich'] == ('Thư mục sẽ tạo: `data/bac_ninh/cam_ly/dau_vao/` — nơi đặt Excel TDP, PDF '
                                                          'quét, bản đồ .dgn.')
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'T', 'phuong': 'P'}).json()
    assert d['da_co'] and d['nut'] == 'Chuyển sang' and d['chu_thich'].startswith('Đã có `data/t/p/` — chuyển sang địa bàn này')
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'Bắc Ninh"; echo x', 'phuong': 'P'}).json()
    assert not d['du'] and d['loi'] == ['Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )']                   # D.25
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'A', 'phuong': 'B', 'ma_xa': '123'}).json()
    assert not d['du'] and d['loi'][0].startswith('Mã xã "123" không đúng: cần đúng 5 chữ số')
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'Templates', 'phuong': 'B'}).json()
    assert not d['du'] and 'trùng thư mục hệ thống' in d['loi'][0]                                             # B10f


def test_tao_dia_ban_may(dia_ban_tam, may, dv, kich_ban):
    cfg = dia_ban_tam
    goc = cfg.DATA_ROOT / 'data' / 'bac_ninh'
    for than in ({'tinh': 'Bắc Ninh;', 'phuong': 'Cẩm Lý'}, {'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý', 'ma_xa': '12a45'},
                 {'tinh': '', 'phuong': 'Cẩm Lý'}):
        r = may.post('/api/quan-tri-dia-ban/tao', json=than)
        assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai', than
    assert not goc.exists() and cfg.DIA_BAN == 't/p'                                                             # D.20: không tạo gì
    _ban(dv, kich_ban)
    try:
        r = may.post('/api/quan-tri-dia-ban/tao', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý'})
        assert r.status_code == 423 and r.json()['ma'] == 'dang_chay_viec' and not goc.exists()
    finally:
        dv.viec.runner.stop()
    cfg.luu_tdp('t/p', 'Thôn cũ', root=cfg.DATA_ROOT)
    r = may.post('/api/quan-tri-dia-ban/tao', json={'tinh': ' Bắc  Ninh ', 'phuong': 'Cẩm Lý', 'ma_xa': '07519'})
    assert r.status_code == 200 and r.json()['dia_ban'] == 'bac_ninh/cam_ly' and r.json()['tdp'] == ''           # D.107: thôn cả xã
    assert r.json()['tieu_de_tab'] == 'GTDD — Bắc Ninh › Cẩm Lý' and may.nc['dia_ban'] == 'bac_ninh/cam_ly'
    assert (goc / 'cam_ly' / 'dau_vao' / 'excel').is_dir() and _cau_hinh(cfg)['dia_ban'] == 'bac_ninh/cam_ly'      # D.22
    assert _cau_hinh(cfg)['tdp'] == {'t/p': 'Thôn cũ'}                                                            # thôn cũ không sang
    assert json.loads((goc / 'cam_ly' / 'dia_ban.json').read_text(encoding='utf-8'))['ma_xa'] == '07519'
    r = may.post('/api/quan-tri-dia-ban/tao', json={'tinh': 'T', 'phuong': 'P'})                                          # đã có → chuyển sang
    assert r.status_code == 200 and r.json()['dia_ban'] == 't/p' and len(cfg.liet_ke_dia_ban(cfg.DATA_ROOT)) == 2   # D.21


def test_tao_dia_ban_che_do_kho_409(dia_ban_tam, may, dv, monkeypatch):
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    r = may.post('/api/quan-tri-dia-ban/tao', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý'})
    assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may' and not (dia_ban_tam.DATA_ROOT / 'data' / 'bac_ninh').exists()


# ---------------------------------------------------------------- Mã xã + dòng phụ
def test_ma_xa_luu_va_dong_phu(dia_ban_tam, may, may_khac, dv, kich_ban):
    cfg = dia_ban_tam
    f = cfg.DIA_BAN_PATH
    assert may.get('/api/quan-tri-dia-ban/khai-bao').json()['dong'] == 'Mã xã: chưa khai · Đã làm: chưa khai'
    for sai in ('', '123', '0751a', '075190'):
        r = may.put('/api/quan-tri-dia-ban/ma-xa', json={'ma_xa': sai})
        assert r.status_code == 422 and r.json()['truong'] == 'ma_xa', sai
    assert not f.exists()                                                                                        # D.17
    _ban(dv, kich_ban)
    try:
        assert may.put('/api/quan-tri-dia-ban/ma-xa', json={'ma_xa': '07519'}).status_code == 423 and not f.exists()
    finally:
        dv.viec.runner.stop()
    f.write_text('{"da_lam": {"file": "b.xlsx", "sheet": "BIEU 01"}}', encoding='utf-8')
    r = may.put('/api/quan-tri-dia-ban/ma-xa', json={'ma_xa': '07519'})
    assert r.status_code == 200 and json.loads(f.read_text(encoding='utf-8')) == {'da_lam': {'file': 'b.xlsx', 'sheet': 'BIEU 01'},
                                                                                   'ma_xa': '07519'}               # giữ khóa khác (D.10)
    assert may.get('/api/quan-tri-dia-ban/khai-bao').json()['dong'] == 'Mã xã: 07519 · Đã làm: b.xlsx'
    f.write_text('{"ma_xa": "0751', encoding='utf-8')                                                             # file hỏng
    r = may.put('/api/quan-tri-dia-ban/ma-xa', json={'ma_xa': '01234'})
    assert r.status_code == 422 and 'không ghi đè file hỏng' in r.json()['loi'] and f.read_text(encoding='utf-8') == '{"ma_xa": "0751'
    f.write_text('{}', encoding='utf-8')
    _hai_dia_ban(cfg, may)                                                                                       # B1: hộp mở cho t/p
    moi = cfg.DIA_BAN_PATH
    r = may_khac.put('/api/quan-tri-dia-ban/ma-xa', json={'ma_xa': '01234'})
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi' and not moi.exists() and f.read_text(encoding='utf-8') == '{}'


# ---------------------------------------------------------------- Danh sách đã làm
def test_da_lam_doc_thu_luu_bo(dia_ban_tam, may, may_khac, dv, kich_ban):
    cfg = dia_ban_tam
    f = cfg.DIA_BAN_PATH
    bieu1_moi(cfg.INPUT_EXCEL / 'b1.xlsx', DONG_GIA)
    (cfg.INPUT_EXCEL / 'khac.xlsx').write_bytes(b'khong phai zip')
    d = may.get('/api/quan-tri-dia-ban/da-lam').json()
    assert d['tep'] == ['b1.xlsx', 'khac.xlsx'] and d['khai_bao'] is None and d['sheet'] == 'BIEU 01' and not d['canh_bao']
    r = may.post('/api/quan-tri-dia-ban/da-lam/doc-thu', json={'file': 'b1.xlsx', 'sheet': 'BIEU 01'})
    assert r.status_code == 200 and r.json()['cau'] == 'Đọc được 2 mã GCN và 2 thửa (tờ/thửa bản đồ địa chính) trong 2 dòng.'
    for than in ({'file': 'khac.xlsx'}, {'file': 'b1.xlsx', 'sheet': 'Không có'}, {'file': '../b1.xlsx'}, {'file': 'C:/x.xlsx'},
                 {'file': 'khong_co.xlsx'}):
        r = may.put('/api/quan-tri-dia-ban/da-lam', json=than)
        assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai', than                                    # D.18
    assert not f.exists()
    _ban(dv, kich_ban)
    try:
        assert may.put('/api/quan-tri-dia-ban/da-lam', json={'file': 'b1.xlsx'}).status_code == 423 and not f.exists()
    finally:
        dv.viec.runner.stop()
    f.write_text('{"ma_xa": "07519"}', encoding='utf-8')
    r = may.put('/api/quan-tri-dia-ban/da-lam', json={'file': 'b1.xlsx', 'sheet': ''})
    assert r.status_code == 200 and r.json()['khai_bao'] == {'file': 'b1.xlsx', 'sheet': 'BIEU 01'}
    assert json.loads(f.read_text(encoding='utf-8'))['ma_xa'] == '07519'
    (cfg.INPUT_EXCEL / 'b1.xlsx').rename(cfg.INPUT_EXCEL / 'b2.xlsx')                                           # A2: file khai đã mất
    d = may.get('/api/quan-tri-dia-ban/da-lam').json()
    assert d['file_chon'] == '' and d['canh_bao'].startswith('File đang khai "b1.xlsx" không còn trong dau_vao/excel/')
    r = may.put('/api/quan-tri-dia-ban/da-lam', json={'file': None})                                                      # — không — : bỏ khóa
    assert r.status_code == 200 and json.loads(f.read_text(encoding='utf-8')) == {'ma_xa': '07519'}
    _hai_dia_ban(cfg, may)
    r = may_khac.put('/api/quan-tri-dia-ban/da-lam', json={'file': 'b2.xlsx'})
    assert r.status_code == 409 and not cfg.DIA_BAN_PATH.exists()


def test_ma_xa_va_da_lam_song_song_giu_ca_hai(dia_ban_tam, may):
    """D.11 (mới): hai yêu cầu song song cùng sửa dia_ban.json → file giữ cả hai khóa."""
    cfg = dia_ban_tam
    bieu1_moi(cfg.INPUT_EXCEL / 'b1.xlsx', DONG_GIA)
    may.post('/api/quan-tri-dia-ban/da-lam/doc-thu', json={'file': 'b1.xlsx'})                                           # đệm sẵn (nhanh)
    loi = []

    def chay(url, than):
        for _ in range(5):
            r = may.put(url, json=than)
            if r.status_code != 200:
                loi.append(r.status_code)
    a = threading.Thread(target=chay, args=('/api/quan-tri-dia-ban/ma-xa', {'ma_xa': '07519'}))
    b = threading.Thread(target=chay, args=('/api/quan-tri-dia-ban/da-lam', {'file': 'b1.xlsx'}))
    a.start(), b.start(), a.join(), b.join()
    d = json.loads(cfg.DIA_BAN_PATH.read_text(encoding='utf-8'))
    assert not loi and d['ma_xa'] == '07519' and d['da_lam']['file'] == 'b1.xlsx'


# ---------------------------------------------------------------- Danh sách thôn / TDP
def test_thon_bang_kiem_luu(dia_ban_tam, may, may_khac, dv, kich_ban):
    cfg = dia_ban_tam
    f = cfg.THON_PATH
    (cfg.INPUT_HO_SO / 'Thôn Gợi Ý' / 'HS1').mkdir(parents=True)
    d = may.get('/api/quan-tri-dia-ban/thon').json()
    assert d['dong'] == [] and d['goi_y'] == ['Thôn Gợi Ý'] and d['to_chon'] == []
    than = {'dong': [{'ten': 'An  Đức', 'to_ban_do': ['232', '234-236']}, {'ten': 'Chợ Sa', 'to_ban_do': []}, {'ten': ' '}],
            'them': ['Thôn Gợi Ý']}
    k = may.post('/api/quan-tri-dia-ban/thon/kiem', json=than).json()
    assert k == {'loi': [], 'trung': [], 'canh_bao': []}
    sai = {'dong': [{'ten': 'a/b'}, {'ten': 'Chợ Sa', 'to_ban_do': ['a-b']}]}
    k = may.post('/api/quan-tri-dia-ban/thon/kiem', json=sai).json()
    assert len(k['loi']) == 2 and k['loi'][1] == '"Chợ Sa" — Tờ bản đồ: "a-b" không phải số tờ (ghi 232, 234-236)'
    r = may.put('/api/quan-tri-dia-ban/thon', json=sai)
    assert r.status_code == 422 and r.json()['loi_dong'] == k['loi'] and not f.exists()                          # D.14, D.72
    assert may.put('/api/quan-tri-dia-ban/thon', json={'dong': [], 'them': ['Lạ']}).status_code == 422                       # gợi ý ngoài danh sách
    _ban(dv, kich_ban)
    try:
        assert may.put('/api/quan-tri-dia-ban/thon', json=than).status_code == 423 and not f.exists()
    finally:
        dv.viec.runner.stop()
    r = may.put('/api/quan-tri-dia-ban/thon', json=than)
    assert r.status_code == 200 and r.json()['thon'] == ['An Đức', 'Chợ Sa', 'Thôn Gợi Ý']
    assert json.loads(f.read_text(encoding='utf-8')) == {'thon': ['An Đức', 'Chợ Sa', 'Thôn Gợi Ý'],
                                                         'to_ban_do': {'An Đức': ['232', '234', '235', '236']}}  # D.15
    assert (cfg.INPUT_HO_SO / 'Chợ Sa').is_dir()                                                                # D.13
    assert may.get('/api/thon/danh-sach').json()['lua_chon'] == ['An Đức', 'Chợ Sa', 'Thôn Gợi Ý']
    d = may.get('/api/quan-tri-dia-ban/thon').json()
    assert d['dong'][2] == {'ten': 'Thôn Gợi Ý', 'to_ban_do': [], 'so_ho_so': 1} and d['goi_y'] == []
    bo = {'dong': [{'ten': 'An Đức', 'to_ban_do': ['232']}, {'ten': 'an đức'}]}
    k = may.post('/api/quan-tri-dia-ban/thon/kiem', json=bo).json()
    assert k['trung'] == ['an đức'] and k['canh_bao'][0] == 'Trùng tên (chỉ giữ một): an đức'                     # D.73: cảnh báo vàng
    assert k['canh_bao'][1].startswith('Bỏ / đổi tên "Thôn Gợi Ý": 1 hồ sơ trong `dau_vao/ho_so_quet/Thôn Gợi Ý/`')
    assert may.put('/api/quan-tri-dia-ban/thon', json=bo).status_code == 200 and (cfg.INPUT_HO_SO / 'Thôn Gợi Ý' / 'HS1').is_dir()   # D.12
    assert json.loads(f.read_text(encoding='utf-8'))['thon'] == ['An Đức']
    f.write_text('{"thon": ["X"', encoding='utf-8')                                                             # B7: file hỏng
    assert may.get('/api/quan-tri-dia-ban/thon').status_code == 422
    r = may.put('/api/quan-tri-dia-ban/thon', json=than)
    assert r.status_code == 422 and f.read_text(encoding='utf-8') == '{"thon": ["X"'
    f.write_text('{"thon": []}', encoding='utf-8')
    _hai_dia_ban(cfg, may)
    r = may_khac.put('/api/quan-tri-dia-ban/thon', json={'dong': [{'ten': 'Mới'}]})
    assert r.status_code == 409 and not cfg.THON_PATH.exists() and not (cfg.INPUT_HO_SO / 'Mới').exists()        # D.5


def test_xoa_het_thon_lui_ve_buoc_1(dia_ban_tam, may):
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức'])
    assert may.put('/api/quan-tri-dia-ban/thon', json={'dong': []}).status_code == 200
    assert json.loads(cfg.THON_PATH.read_text(encoding='utf-8')) == {'thon': []}
    assert may.get('/api/thon/danh-sach').json()['nguon'] == 'buoc_1'                                            # D.112


def test_chuyen_sang_bao_ro_ghi_de_ten_va_ma_xa(dia_ban_tam, may):
    """Q8: "Chuyển sang" địa bàn đã có vẫn ghi tên có dấu / mã xã vừa gõ nhưng báo rõ cũ → mới (kiem-ten trước, phản hồi tao sau)."""
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT, ma_xa='07519')
    than = {'tinh': 'Bắc Ninh', 'phuong': 'Cam Ly', 'ma_xa': '07591'}
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json=than).json()
    assert d['da_co'] and d['nut'] == 'Chuyển sang'
    assert d['ghi_de'] == ['Tên có dấu đang nhớ "Bắc Ninh › Cẩm Lý" sẽ đổi thành "Bắc Ninh › Cam Ly" — tên này in trên đơn Word và báo cáo.',
                           'Mã xã đang khai 07519 sẽ đổi thành 07591 — mã này vào cột B báo cáo BIEU 01 và mã hồ sơ '
                           'CHUACOGIAY_<mã xã>_<tờ>_<thửa>.']
    assert may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'Bắc Ninh', 'phuong': 'Cẩm Lý', 'ma_xa': '07519'}).json()['ghi_de'] == []
    assert may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'bac_ninh', 'phuong': 'cam_ly'}).json()['ghi_de'] == []   # gõ đúng mã: không nhớ tên
    r = may.post('/api/quan-tri-dia-ban/tao', json=than)
    assert r.status_code == 200 and r.json()['dia_ban'] == 'bac_ninh/cam_ly'
    assert [c.split(' → ')[0] for c in r.json()['ghi_de']] == ['Tên có dấu đang nhớ "Bắc Ninh › Cẩm Lý"', 'Mã xã đang khai 07519']
    assert 'đã đổi thành "Bắc Ninh › Cam Ly"' in r.json()['ghi_de'][0]
    assert cfg.doc_ma_xa(cfg.DIA_BAN_PATH) == '07591' and r.json()['ten_xa'] == 'Cam Ly'


def test_ten_thiet_bi_windows_bi_chan(dia_ban_tam, may):
    d = may.post('/api/quan-tri-dia-ban/kiem-ten', json={'tinh': 'Bắc Ninh', 'phuong': 'nul'}).json()
    assert not d['du'] and 'trùng tên thiết bị của Windows' in d['loi'][0]
    r = may.post('/api/quan-tri-dia-ban/tao', json={'tinh': 'Bắc Ninh', 'phuong': 'Con'})
    assert r.status_code == 422 and not (dia_ban_tam.DATA_ROOT / 'data' / 'bac_ninh').exists()
