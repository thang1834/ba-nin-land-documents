"""Trang Quản trị địa bàn (/api/quan-tri-dia-ban/…, chế độ máy): thêm địa bàn, mã xã, danh sách đã làm, danh sách thôn — các hộp từng
ở thanh bên, 01-vo-ung-dung.md mục 4, 12 và "Bổ sung sau soát" D.5, D.10–D.22, D.25, D.66–D.74, D.99, D.106–D.118. File này không chạy
trên bản đóng gói (tests/conftest.py collect_ignore — gói không có router quản trị). Mọi lệnh ghi: 409 ngữ cảnh lệch (tab khác đổi địa bàn — B1),
423 đang chạy việc, 422 dữ liệu sai — và không ghi gì khi bị từ chối. Dữ liệu giả, không tên người thật."""

import json
import threading

from test_da_lam import TIEU_DE  # noqa: F401 — cùng mẫu BIEU 01 với test của lõi
from test_da_lam import bieu1_moi

URL = '/api/quan-tri-dia-ban'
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
def test_sua_xa_ten_va_ma_xa(dia_ban_tam, may, may_khac, dv, kich_ban):
    """Hộp Sửa của dòng xã (PUT /xa, 13/11/2026 — thay khung Tên hiển thị và khung Mã xã của tab Thông tin): tên có dấu + mã xã của xã bất kỳ
    có thư mục trên máy, không đổi địa bàn đang làm; mã sai / tên sai / xã lạ → 422 không ghi; đang chạy việc → 423; giữ khóa khác của
    dia_ban.json (D.10); mã trống = giữ; file hỏng → 422 không ghi đè; tab ngữ cảnh cũ → 409."""
    cfg = dia_ban_tam
    f = cfg.DIA_BAN_PATH
    for sai in ({'ma_xa': '123'}, {'ma_xa': '0751a'}, {'ma_xa': '075190'}, {'ten': 'P;'}, {'ten': ' '}, {'dia_ban': 'x/y'}):
        r = may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'Phường P', **sai})
        assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai', sai
    assert may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'P', 'ma_xa': '12'}).json()['truong'] == 'ma_xa'
    assert not f.exists()                                                                                        # D.17
    _ban(dv, kich_ban)
    try:
        assert may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'P', 'ma_xa': '07519'}).status_code == 423 and not f.exists()
    finally:
        dv.viec.runner.stop()
    f.write_text('{"da_lam": {"file": "b.xlsx", "sheet": "BIEU 01"}}', encoding='utf-8')
    r = may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': ' Phường  P ', 'ma_xa': '07519'})
    assert r.status_code == 200 and (r.json()['ten_tinh'], r.json()['ten_xa']) == ('t', 'Phường P')
    assert json.loads(f.read_text(encoding='utf-8')) == {'da_lam': {'file': 'b.xlsx', 'sheet': 'BIEU 01'}, 'ten': ['t', 'Phường P'],
                                                         'ma_xa': '07519'}                                       # giữ khóa khác (D.10)
    assert may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'Phường P', 'ma_xa': ''}).status_code == 200        # mã trống = giữ
    assert json.loads(f.read_text(encoding='utf-8'))['ma_xa'] == '07519'
    tq = {x['ma']: x for x in may.get(f'{URL}/tong-quan').json()['ds']}
    assert (tq['t/p']['ten_xa'], tq['t/p']['ma_xa']) == ('Phường P', '07519')
    f.write_text('{"ma_xa": "0751', encoding='utf-8')                                                             # file hỏng
    r = may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'P', 'ma_xa': '01234'})
    assert r.status_code == 422 and 'không ghi đè file hỏng' in r.json()['loi'] and f.read_text(encoding='utf-8') == '{"ma_xa": "0751'
    f.write_text('{}', encoding='utf-8')
    _hai_dia_ban(cfg, may)                                                                                       # B1: tab khác vẫn mang t/p
    r = may_khac.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'P', 'ma_xa': '01234'})
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi' and f.read_text(encoding='utf-8') == '{}'
    r = may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'Phường P', 'ma_xa': '01234'})                          # xã không đang làm
    assert r.status_code == 200 and r.json()['dia_ban'] == 'bac_ninh/cam_ly' and json.loads(f.read_text(encoding='utf-8'))['ma_xa'] == '01234'


# ---------------------------------------------------------------- Danh sách đã làm (từ 13/11/2026 ở ô của Bước 1 — test_api_luong_excel.py)
def test_ma_xa_va_da_lam_song_song_giu_ca_hai(dia_ban_tam, may):
    """D.11 (mới): hai yêu cầu song song cùng sửa dia_ban.json (hộp Sửa xã của trang Quản trị và ô Tổng hợp thửa đã xử lý của Bước 1) →
    file giữ cả hai khóa."""
    cfg = dia_ban_tam
    bieu1_moi(cfg.INPUT_EXCEL / 'b1.xlsx', DONG_GIA)
    assert may.put('/api/luong-excel/da-lam', json={'file': 'b1.xlsx'}).status_code == 200                       # đệm sẵn (nhanh)
    loi = []

    def chay(url, than):
        for _ in range(5):
            r = may.put(url, json=than)
            if r.status_code != 200:
                loi.append(r.status_code)
    a = threading.Thread(target=chay, args=(f'{URL}/xa', {'dia_ban': 't/p', 'ten': 'P', 'ma_xa': '07519'}))
    b = threading.Thread(target=chay, args=('/api/luong-excel/da-lam', {'file': 'b1.xlsx'}))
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
    assert k == {'loi': [], 'trung': [], 'canh_bao': [], 'ghi_chu': []}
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
    assert d['dong'][2] == {'ten': 'Thôn Gợi Ý', 'to_ban_do': [], 'so_ho_so': 1, 'thon_cu': [], 'ten_cu': []} and d['goi_y'] == []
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


# ---------------------------------------------------------------- trang mới 12/11/2026: thôn cũ, ghi chú tờ, bảng Các địa bàn, cất, tên, quy đổi tờ, địa chỉ 2 cấp


def test_thon_cu_va_ghi_chu_to(dia_ban_tam, may):
    """Bảng thôn sửa được thôn cũ gộp vào (trước đó sửa tay thon.json) và ghi chú tờ gán cho nhiều thôn / tờ đã đọc chưa gán thôn nào —
    ghi chú không chặn Lưu; dòng không gửi 'thon_cu' thì giữ phần đang có."""
    cfg = dia_ban_tam
    d = cfg.thu_muc_bo_ban_do('truoc')['JSON']
    d.mkdir(parents=True)
    for t in ('1', '2', '3', '9'):
        (d / f'{t}.json').write_text('{}', encoding='utf-8')
    than = {'dong': [{'ten': 'An Đức', 'to_ban_do': ['1', '2'], 'thon_cu': [{'ten': ' Triệu ', 'to': ['26-27']}, {'ten': '', 'to': []}]},
                     {'ten': 'Chợ Sa', 'to_ban_do': ['2'], 'thon_cu': []}]}
    k = may.post(f'{URL}/thon/kiem', json=than).json()
    assert k['loi'] == [] and k['ghi_chu'] == ['1 tờ gán cho nhiều thôn (thửa của tờ tính cho mọi thôn có tờ đó): 2 (An Đức, Chợ Sa)',
                                               '2 tờ đã đọc bản đồ chưa gán thôn nào (thửa của tờ không về thôn nào): 3, 9']
    assert may.put(f'{URL}/thon', json=than).status_code == 200
    assert json.loads(cfg.THON_PATH.read_text(encoding='utf-8'))['thon_cu'] == {'An Đức': {'Triệu': ['26', '27']}}
    g = may.get(f'{URL}/thon').json()
    assert g['dong'][0]['thon_cu'] == [{'ten': 'Triệu', 'to': ['26', '27']}] and g['dong'][1]['thon_cu'] == [] and g['ghi_chu'] == k['ghi_chu']
    sai = {'dong': [{'ten': 'An Đức', 'thon_cu': [{'ten': 'Triệu', 'to': ['x-y']}, {'ten': '', 'to': ['5']}]}]}
    k = may.post(f'{URL}/thon/kiem', json=sai).json()
    assert k['loi'] == ['"An Đức" — Thôn cũ "Triệu": "x-y" không phải số tờ (ghi 232, 234-236)', '"An Đức" — Thôn cũ: có tờ mà chưa có tên thôn cũ']
    assert may.put(f'{URL}/thon', json=sai).status_code == 422 and cfg.doc_thon_cu() == {'An Đức': {'Triệu': ['26', '27']}}
    assert may.put(f'{URL}/thon', json={'dong': [{'ten': 'An Đức', 'to_ban_do': ['1']}]}).status_code == 200     # không gửi thon_cu: giữ
    assert cfg.doc_thon_cu() == {'An Đức': {'Triệu': ['26', '27']}}
    assert may.put(f'{URL}/thon', json={'dong': [{'ten': 'An Đức', 'thon_cu': []}]}).status_code == 200          # gửi rỗng: bỏ
    assert cfg.doc_thon_cu() == {}



def test_ten_cu_trong_dia_chi_cua_thon(dia_ban_tam, may):
    """Ô Tên cũ trong địa chỉ của hộp Sửa thôn (14/11/2026, người dùng: "phần thôn cũ cho vào thôn"): mỗi dòng gửi 'ten_cu' → "thon_doi" của
    Địa chỉ 2 cấp (thôn cũ tách về nhiều thôn = có ở nhiều dòng); đổi tên / bỏ thôn thì tên cũ đi theo; cặp trỏ vào thôn không có trong danh
    sách giữ nguyên; không gửi 'ten_cu' thì giữ. Xã chưa khai Địa chỉ 2 cấp mà có tên cũ → lỗi, không ghi gì."""
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức', 'Vũ Xá', 'Hoàng Lạt'])
    than = {'dong': [{'ten': 'An Đức', 'ten_cu': ['Triệu', ' Bưởi ']}, {'ten': 'Vũ Xá', 'ten_cu': ['Hoàng Lạt', 'Dăm']},
                     {'ten': 'Hoàng Lạt', 'ten_cu': ['Hoàng Lạt']}]}
    k = may.post(f'{URL}/thon/kiem', json=than).json()
    assert len(k['loi']) == 1 and 'chưa khai Địa chỉ 2 cấp' in k['loi'][0]
    assert may.put(f'{URL}/thon', json={**than, 'dong': than['dong'][:2]}).status_code == 422 and cfg.doc_thon() == ['An Đức', 'Vũ Xá', 'Hoàng Lạt']
    assert may.put(f'{URL}/thon', json={'dong': [{**d, 'ten_cu': []} for d in than['dong']]}).status_code == 200    # không có tên cũ: không cần khai
    cfg.luu_dia_chi_2_cap({'xa_moi': 'Xã P', 'tinh_moi': 'Tỉnh T', 'xa_cu': ['P'], 'thon_doi': {'Lạ': 'Thôn Ngoài'}})
    assert may.post(f'{URL}/thon/kiem', json=than).json()['loi'] == []
    assert may.put(f'{URL}/thon', json=than).status_code == 200
    assert cfg.dia_chi_2_cap() == {'xa_moi': 'Xã P', 'tinh_moi': 'Tỉnh T', 'xa_cu': ['P'], 'thon_doi': {
        'Lạ': 'Thôn Ngoài', 'Triệu': 'An Đức', 'Bưởi': 'An Đức', 'Hoàng Lạt': ['Vũ Xá', 'Hoàng Lạt'], 'Dăm': 'Vũ Xá'}}
    g = may.get(f'{URL}/thon').json()
    assert g['co_dia_chi'] is True and [d['ten_cu'] for d in g['dong']] == [['Triệu', 'Bưởi'], ['Hoàng Lạt', 'Dăm'], ['Hoàng Lạt']]
    assert may.put(f'{URL}/thon', json={'dong': [{'ten': t} for t in ('An Đức', 'Vũ Xá', 'Hoàng Lạt')]}).status_code == 200  # không gửi ten_cu: giữ
    assert cfg.dia_chi_2_cap()['thon_doi']['Hoàng Lạt'] == ['Vũ Xá', 'Hoàng Lạt']
    doi = [{'ten': 'An Đức Mới', 'ten_cu': ['Triệu', 'Bưởi']}, {'ten': 'Vũ Xá', 'ten_cu': ['Hoàng Lạt', 'Dăm']}]       # đổi tên An Đức; Hoàng Lạt đã bỏ
    assert may.put(f'{URL}/thon', json={'dong': doi}).status_code == 200
    assert cfg.dia_chi_2_cap()['thon_doi'] == {'Lạ': 'Thôn Ngoài', 'Triệu': 'An Đức Mới', 'Bưởi': 'An Đức Mới', 'Hoàng Lạt': 'Vũ Xá', 'Dăm': 'Vũ Xá'}


def test_tong_quan_va_cat_dia_ban(dia_ban_tam, may, may_khac, dv, kich_ban, monkeypatch):
    """Bảng Các địa bàn: mỗi địa bàn kèm số thôn / hồ sơ / phiên và các khai báo; Cất = đổi tên thư mục sang data/_cu_/…, không xóa —
    cất địa bàn đang làm thì chuyển sang địa bàn còn lại, không còn thì về chưa chọn."""
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức', 'Chợ Sa'])
    (cfg.INPUT_HO_SO / 'An Đức' / 'HS1').mkdir(parents=True)
    (cfg.INPUT_HO_SO / 'An Đức' / 'HS2').mkdir()
    cfg.thu_muc_dot('d1')['DOT'].mkdir(parents=True)
    cfg.luu_ma_xa('01234')
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    d = may.get(f'{URL}/tong-quan').json()
    assert [x['ma'] for x in d['ds']] == ['bac_ninh/cam_ly', 't/p'] and d['loi'] == '' and d['tren_kho'] is False
    tp = d['ds'][1]
    assert {k: tp[k] for k in ('so_thon', 'so_ho_so', 'so_phien', 'ma_xa', 'da_lam', 'quy_doi_to', 'dia_chi_2_cap', 'tren_may')} == {
        'so_thon': 2, 'so_ho_so': 2, 'so_phien': 1, 'ma_xa': '01234', 'da_lam': '', 'quy_doi_to': False, 'dia_chi_2_cap': False, 'tren_may': True}
    cl = d['ds'][0]
    assert (cl['ten_xa'], cl['cap_xa'], cl['ma_xa'], cl['quy_doi_to'], cl['so_thon']) == ('Cẩm Lý', 'Xã', '07519', True, 0)   # bảng trong code
    assert may.post(f'{URL}/cat', json={'dia_ban': 'x/y'}).status_code == 422
    _ban(dv, kich_ban)
    try:
        assert may.post(f'{URL}/cat', json={'dia_ban': 'bac_ninh/cam_ly'}).status_code == 423
    finally:
        dv.viec.runner.stop()
    goc = cfg.DATA_ROOT / 'data'
    r = may.post(f'{URL}/cat', json={'dia_ban': 'bac_ninh/cam_ly'})                                # không phải địa bàn đang làm
    assert r.status_code == 200 and r.json()['dia_ban'] == 't/p' and r.json()['cat_vao'].startswith('data/_cu_/bac_ninh/cam_ly_')
    assert not (goc / 'bac_ninh' / 'cam_ly').exists() and (goc / r.json()['cat_vao'][5:] / 'dau_vao' / 'excel').is_dir()
    assert cfg.liet_ke_dia_ban(cfg.DATA_ROOT) == ['t/p'] and [x['ma'] for x in may.get(f'{URL}/tong-quan').json()['ds']] == ['t/p']
    r = may.post(f'{URL}/cat', json={'dia_ban': 't/p'})                                            # địa bàn đang làm, không còn địa bàn nào
    assert r.status_code == 200 and r.json()['dia_ban'] is None and _cau_hinh(cfg).get('dia_ban') == ''
    assert list((goc / '_cu_' / 't').glob('p_*/dau_vao/ho_so_quet/An Đức/HS1')) and cfg.liet_ke_dia_ban(cfg.DATA_ROOT) == []
    assert may.get(f'{URL}/tong-quan').json()['ds'] == []
    assert may.post(f'{URL}/tao', json={'tinh': 'T', 'phuong': 'P'}).json()['dia_ban'] == 't/p'     # tạo lại cùng tên: thư mục mới, bản cất còn
    assert len(list((goc / '_cu_' / 't').glob('p_*'))) == 1
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    assert may.post(f'{URL}/cat', json={'dia_ban': 't/p'}).json()['ma'] == 'chi_che_do_may' and (goc / 't' / 'p').is_dir()


def test_ten_quy_doi_to_dia_chi_2_cap(dia_ban_tam, may, may_khac, dv, kich_ban):
    """Ba khai báo mới trong dia_ban.json sửa trên trang: tên có dấu (mục Tỉnh + hộp Sửa xã), bảng quy đổi tờ (kèm tính thử theo bảng
    đang gõ hoặc bảng đã lưu — khung Thử quy đổi tờ ở mục Tổng quan), địa chỉ 2 cấp —
    sai → 422 không ghi, đang chạy việc → 423, tab khác đã đổi địa bàn → 409."""
    cfg = dia_ban_tam
    f = cfg.DIA_BAN_PATH
    cfg.luu_thon(['An Đức'])
    assert may.put(f'{URL}/tinh', json={'tinh': 't', 'ten': ' Tỉnh  T '}).status_code == 200
    f.unlink()
    r = may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'Phường P'})
    assert r.status_code == 200 and (r.json()['ten_tinh'], r.json()['ten_xa']) == ('Tỉnh T', 'Phường P')
    assert json.loads(f.read_text(encoding='utf-8')) == {'ten': ['Tỉnh T', 'Phường P']}
    assert may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'P;'}).status_code == 422
    assert may.get('/api/dia-ban/danh-sach').json()['ds'][0]['ten_xa'] == 'Phường P'
    # quy đổi tờ
    assert may.get(f'{URL}/quy-doi-to').json() == {'bang': {}, 'nguon': '', 'thon': ['An Đức']}
    bang = {'xa_moi': 'P', 'thon_xa_cu': {'An Đức': 'Cũ B'}, 'xa_cu': [{'ten': 'P', 'to_tu': 1, 'to_den': 50, 'cong': 0},
                                                                      {'ten': 'Cũ B', 'to_tu': 1, 'to_den': 20, 'cong': 50, 'to_doi_thua': '60-61'}]}
    assert may.post(f'{URL}/quy-doi-to/thu', json={'bang': bang, 'to': '5', 'xa_cu': 'cũ b'}).json() == {'to': '55', 'ly_do': ''}   # chưa lưu
    assert may.post(f'{URL}/quy-doi-to/thu', json={'bang': bang, 'to': '5', 'xa_cu': ''}).json()['to'] == ''                       # không rõ xã cũ
    assert may.post(f'{URL}/quy-doi-to/thu', json={'bang': {}, 'to': '5'}).json()['ly_do'].startswith('Địa bàn chưa có bảng quy đổi tờ')
    assert may.post(f'{URL}/quy-doi-to/thu', json={'to': '5'}).json()['ly_do'].startswith('Địa bàn chưa có bảng quy đổi tờ')    # bảng đã lưu: chưa có
    assert may.post(f'{URL}/quy-doi-to/thu', json={'bang': bang, 'to': 'a'}).status_code == 422
    sai = {'xa_cu': [{'ten': 'A', 'to_tu': 9, 'to_den': 5}]}
    assert may.post(f'{URL}/quy-doi-to/thu', json={'bang': sai, 'to': '1'}).status_code == 422
    r = may.put(f'{URL}/quy-doi-to', json={'bang': sai})
    assert r.status_code == 422 and 'tờ đến (5) nhỏ hơn tờ từ (9)' in r.json()['loi'] and 'quy_doi_to' not in json.loads(f.read_text(encoding='utf-8'))
    _ban(dv, kich_ban)
    try:
        for url, than in ((f'{URL}/quy-doi-to', {'bang': bang}), (f'{URL}/xa', {'dia_ban': 't/p', 'ten': 'B'}),
                          (f'{URL}/xa', {'dia_ban': 't/p', 'ten': 'P', 'cap_xa': 'Xã'})):
            assert may.put(url, json=than).status_code == 423
    finally:
        dv.viec.runner.stop()
    d = may.put(f'{URL}/quy-doi-to', json={'bang': bang}).json()
    assert d['nguon'] == 'file' and d['bang']['xa_cu'][1] == {'ten': 'Cũ B', 'to_tu': 1, 'to_den': 20, 'cong': 50, 'to_doi_thua': [60, 61]}
    assert cfg.quy_doi_to() == d['bang'] and may.get(f'{URL}/tong-quan').json()['ds'][0]['quy_doi_to'] is True
    assert may.post(f'{URL}/quy-doi-to/thu', json={'to': '5', 'xa_cu': 'cũ b'}).json() == {'to': '55', 'ly_do': ''}    # theo bảng đã lưu
    assert may.put(f'{URL}/quy-doi-to', json={'bang': None}).json() == {'bang': {}, 'nguon': '', 'thon': ['An Đức']}
    # địa chỉ 2 cấp ở hộp Sửa xã (14/11/2026): cấp xã + các xã cũ; tỉnh mới theo tên + cấp của tỉnh
    sua = {'dia_ban': 't/p', 'ten': 'P'}
    r = may.put(f'{URL}/xa', json={**sua, 'xa_cu': ['P']})
    assert r.status_code == 422 and 'Chọn cấp xã' in r.json()['loi']
    assert may.put(f'{URL}/xa', json={**sua, 'cap_xa': 'Thị trấn'}).status_code == 422
    r = may.put(f'{URL}/xa', json={**sua, 'cap_xa': 'Phường'})
    assert r.status_code == 422 and 'chưa có cấp' in r.json()['loi'] and 'dia_chi_2_cap' not in json.loads(f.read_text(encoding='utf-8'))
    assert may.put(f'{URL}/tinh', json={'tinh': 't', 'ten': 'Tỉnh T', 'cap': 'Thành phố'}).status_code == 200
    r = may.put(f'{URL}/xa', json={**sua, 'cap_xa': 'Phường', 'xa_cu': ['P', 'Cũ B', ' P ']})
    assert r.status_code == 200 and r.json()['dia_ban'] == 't/p'
    assert cfg.dia_chi_2_cap() == {'xa_moi': 'Phường P', 'tinh_moi': 'Thành phố Tỉnh T', 'xa_cu': ['P', 'Cũ B'], 'thon_doi': {}}
    assert may.get('/api/dia-ban/danh-sach').json()['ds'][0]['ten_xa'] == 'P'
    db = may.get('/api/dia-ban/danh-sach').json()['ds'][0]
    assert (db['cap_tinh'], db['cap_xa']) == ('Thành phố', 'Phường')                                 # chữ cấp của ô Địa bàn theo file
    tq = may.get(f'{URL}/tong-quan').json()['ds'][0]
    assert (tq['dia_chi_2_cap'], tq['xa_cu']) == (True, ['P', 'Cũ B'])
    cfg.luu_dia_chi_2_cap({**cfg.dia_chi_2_cap(), 'thon_doi': {'Triệu': 'An Đức'}})
    assert may.put(f'{URL}/xa', json={'dia_ban': 't/p', 'ten': 'Phường Q'}).status_code == 200    # không gửi cấp / xã cũ: giữ; tên đã có chữ cấp
    assert cfg.dia_chi_2_cap() == {'xa_moi': 'Phường Q', 'tinh_moi': 'Thành phố Tỉnh T', 'xa_cu': ['P', 'Cũ B'],
                                   'thon_doi': {'Triệu': 'An Đức'}}
    assert set(json.loads(f.read_text(encoding='utf-8'))) == {'ten', 'dia_chi_2_cap'}
    _hai_dia_ban(cfg, may)
    for url, than in ((f'{URL}/xa', {'dia_ban': 't/p', 'ten': 'B'}), (f'{URL}/quy-doi-to', {'bang': bang})):
        assert may_khac.put(url, json=than).status_code == 409
    assert may.get(f'{URL}/dia-chi-2-cap').status_code in (404, 405)                               # khối Địa chỉ 2 cấp đã bỏ


# ---------------------------------------------------------------- giao diện quản trị 13/11/2026: mục Tờ bản đồ, mục Tỉnh / thành phố
def test_bang_to_gan_thon_tu_phia_to(dia_ban_tam, may, may_khac, dv, kich_ban):
    """Mục Tờ bản đồ: mỗi tờ (đã đọc hoặc đã gán) một dòng kèm thôn, bộ bản đồ đã đọc, tờ trên GCN cũ theo bảng quy đổi; Lưu ghi lại tờ
    của mọi thôn theo bảng, giữ danh sách thôn và thôn cũ. Thôn lạ / số tờ sai → 422 không ghi, đang chạy việc → 423, tab khác đã đổi địa
    bàn → 409."""
    cfg = dia_ban_tam
    d = cfg.thu_muc_bo_ban_do('truoc')['JSON']
    d.mkdir(parents=True)
    for t in ('1', '2', '60'):
        (d / f'{t}.json').write_text('{}', encoding='utf-8')
    r = may.put(f'{URL}/to', json={'dong': [{'to': '1', 'thon': ['An Đức']}]})
    assert r.status_code == 422 and 'chưa có thôn nào' in r.json()['loi'] and not cfg.THON_PATH.exists()
    cfg.luu_thon(['An Đức', 'Chợ Sa'], to_ban_do={'An Đức': ['2', '7'], 'Chợ Sa': ['2']}, thon_cu={'An Đức': {'Triệu': ['26']}})
    cfg.luu_quy_doi_to({'xa_cu': [{'ten': 'P', 'to_tu': 1, 'to_den': 50, 'cong': 0}, {'ten': 'Cũ B', 'to_tu': 1, 'to_den': 20, 'cong': 50}]})
    bo = cfg.doc_bo_ban_do()['bo']['truoc']['ten']
    g = may.get(f'{URL}/to').json()
    assert g == {'thon': ['An Đức', 'Chợ Sa'], 'dong': [
        {'to': '1', 'thon': [], 'bo': [bo], 'tu': []}, {'to': '2', 'thon': ['An Đức', 'Chợ Sa'], 'bo': [bo], 'tu': []},
        {'to': '7', 'thon': ['An Đức'], 'bo': [], 'tu': []}, {'to': '60', 'thon': [], 'bo': [bo], 'tu': ['Cũ B 10']}]}
    assert may.get(f'{URL}/tong-quan').json()['ds'][0]['so_to'] == 2
    for sai, cau in (({'to': '1', 'thon': ['Thôn Lạ']}, 'không có thôn "Thôn Lạ"'), ({'to': 'x-y', 'thon': ['An Đức']}, 'không phải số tờ')):
        r = may.put(f'{URL}/to', json={'dong': [sai]})
        assert r.status_code == 422 and cau in r.json()['loi']
    than = {'dong': [{'to': '1', 'thon': ['Chợ Sa']}, {'to': '2', 'thon': ['an đức']}, {'to': '7', 'thon': []}, {'to': '61-62', 'thon': ['An Đức']},
                     {'to': '', 'thon': ['An Đức']}]}
    _ban(dv, kich_ban)
    try:
        assert may.put(f'{URL}/to', json=than).status_code == 423
    finally:
        dv.viec.runner.stop()
    assert cfg.doc_to_thon() == {'An Đức': ['2', '7'], 'Chợ Sa': ['2']}
    r = may.put(f'{URL}/to', json=than)
    assert r.status_code == 200 and [x['to'] for x in r.json()['dong']] == ['1', '2', '60', '61', '62']      # tờ 7: hết gán, chưa đọc → hết dòng
    assert cfg.doc_to_thon() == {'An Đức': ['2', '61', '62'], 'Chợ Sa': ['1']}
    assert cfg.doc_thon() == ['An Đức', 'Chợ Sa'] and cfg.doc_thon_cu() == {'An Đức': {'Triệu': ['26']}}
    _hai_dia_ban(cfg, may)
    assert may_khac.put(f'{URL}/to', json={'dong': []}).status_code == 409
    assert cfg.doc_to_thon(cfg.DATA_ROOT / 'data' / 't' / 'p' / 'thon.json') == {'An Đức': ['2', '61', '62'], 'Chợ Sa': ['1']}


def test_tinh_ten_va_cap_cho_moi_xa(dia_ban_tam, may, dv, kich_ban):
    """Mục Tỉnh / thành phố: tên có dấu ghi vào dia_ban.json của MỌI xã của tỉnh (tên xã giữ nguyên), chữ cấp thay chữ đầu 'tinh_moi' của
    xã đã khai Địa chỉ 2 cấp (tỉnh mới ghi lại theo cấp + tên — 14/11/2026); tỉnh khác không đổi. Sai → 422 không ghi, đang chạy việc → 423, một
    dia_ban.json hỏng → 422 và chưa ghi file nào."""
    cfg = dia_ban_tam
    cfg.tao_dia_ban('t', 'q', root=cfg.DATA_ROOT)
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    goc = cfg.DATA_ROOT / 'data'
    fp, fq, fcl = goc / 't' / 'p' / 'dia_ban.json', goc / 't' / 'q' / 'dia_ban.json', goc / 'bac_ninh' / 'cam_ly' / 'dia_ban.json'
    doc = lambda f: json.loads(f.read_text(encoding='utf-8'))     # noqa: E731
    for than in ({'tinh': 'x', 'ten': 'A'}, {'tinh': 't', 'ten': 'A;'}, {'tinh': 't', 'ten': ''}, {'tinh': 't', 'ten': 'A', 'cap': 'Huyện'}):
        assert may.put(f'{URL}/tinh', json=than).status_code == 422, than
    assert not fp.exists() and not fq.exists() and not (goc / 't' / 'tinh.json').exists()
    _ban(dv, kich_ban)
    try:
        assert may.put(f'{URL}/tinh', json={'tinh': 't', 'ten': 'Tê Mới'}).status_code == 423
    finally:
        dv.viec.runner.stop()
    r = may.put(f'{URL}/tinh', json={'tinh': 't', 'ten': ' Tê  Mới '})
    assert r.status_code == 200 and (r.json()['ten_tinh'], r.json()['doi_ten'], r.json()['doi_cap']) == ('Tê Mới', ['t/p', 't/q'], [])
    assert doc(fp) == {'ten': ['Tê Mới', 'p']} and doc(fq) == {'ten': ['Tê Mới', 'q']} and not fcl.exists()
    assert doc(goc / 't' / 'tinh.json') == {'ten': 'Tê Mới', 'cap': ''}                                 # bản ghi riêng của tỉnh
    # chưa xã nào khai Địa chỉ 2 cấp: cấp vẫn lưu được — vào bản ghi riêng (13/11/2026); xã không có chỗ ghi cấp nên không đổi
    r = may.put(f'{URL}/tinh', json={'tinh': 't', 'ten': 'Tê Mới', 'cap': 'Tỉnh'})
    assert r.status_code == 200 and (r.json()['doi_ten'], r.json()['doi_cap']) == ([], []) and doc(goc / 't' / 'tinh.json')['cap'] == 'Tỉnh'
    assert {x['ma']: x['cap_tinh'] for x in may.get(f'{URL}/tong-quan').json()['ds']}['t/q'] == 'Tỉnh'
    cfg.luu_dia_chi_2_cap({'xa_moi': 'Phường P', 'tinh_moi': 'Tỉnh  Tê Cũ', 'xa_cu': ['P'], 'thon_doi': {'A': 'B'}})
    r = may.put(f'{URL}/tinh', json={'tinh': 't', 'ten': 'Tê Mới', 'cap': 'Thành phố'})
    assert r.status_code == 200 and (r.json()['doi_ten'], r.json()['doi_cap']) == ([], ['t/p'])
    # tỉnh mới trong địa chỉ theo tên + cấp của tỉnh (14/11/2026 — khối sửa riêng phần tên đã bỏ)
    assert doc(fp)['dia_chi_2_cap'] == {'xa_moi': 'Phường P', 'tinh_moi': 'Thành phố Tê Mới', 'xa_cu': ['P'], 'thon_doi': {'A': 'B'}}
    assert doc(fq) == {'ten': ['Tê Mới', 'q']}                                                          # xã chưa khai địa chỉ: không có chỗ ghi cấp
    ds = {x['ma']: x for x in may.get(f'{URL}/tong-quan').json()['ds']}
    assert (ds['t/p']['cap_tinh'], ds['t/q']['cap_tinh'], ds['t/q']['ten_tinh'], ds['bac_ninh/cam_ly']['ten_tinh']) == (
        'Thành phố', 'Thành phố', 'Tê Mới', 'Bắc Ninh')
    fq.write_text('{', encoding='utf-8')
    assert may.put(f'{URL}/tinh', json={'tinh': 't', 'ten': 'Khác'}).status_code == 422 and doc(fp)['ten'] == ['Tê Mới', 'p']


def test_them_tinh_chua_co_xa_va_them_xa_chon_tinh(dia_ban_tam, may, dv, kich_ban):
    """Mục Tỉnh / thành phố thêm tỉnh chưa có xã (13/11/2026): data/<mã>/tinh.json (tên có dấu, cấp), GET /tong-quan trả cả tỉnh đó; sai /
    trùng → 422 không ghi, đang chạy việc → 423. Hộp Thêm xã / phường gửi mã tỉnh chọn trong danh sách (tinh_ma): xã vào đúng thư mục tỉnh
    kể cả khi tên có dấu của tỉnh đã sửa khác mã; mã lạ → lỗi."""
    cfg = dia_ban_tam
    goc = cfg.DATA_ROOT / 'data'
    doc = lambda f: json.loads(f.read_text(encoding='utf-8'))     # noqa: E731
    for than in ({'ten': '', 'cap': 'Tỉnh'}, {'ten': 'Lạng; Sơn', 'cap': 'Tỉnh'}, {'ten': 'Lạng Sơn', 'cap': 'Huyện'}, {'ten': 'Lạng Sơn'},
                 {'ten': 'Templates', 'cap': 'Tỉnh'}, {'ten': 'Con', 'cap': 'Tỉnh'}, {'ten': 'T', 'cap': 'Tỉnh'}):
        r = may.post(f'{URL}/tinh', json=than)
        assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai', than
    assert not (goc / 'lang_son').exists() and not (goc / 't' / 'tinh.json').exists()          # 'T' trùng tỉnh của địa bàn t/p
    _ban(dv, kich_ban)
    try:
        assert may.post(f'{URL}/tinh', json={'ten': 'Lạng Sơn', 'cap': 'Tỉnh'}).status_code == 423 and not (goc / 'lang_son').exists()
    finally:
        dv.viec.runner.stop()
    r = may.post(f'{URL}/tinh', json={'ten': ' Lạng  Sơn ', 'cap': 'Tỉnh'})
    assert r.status_code == 200 and r.json() == {'ma': 'lang_son', 'ten': 'Lạng Sơn', 'cap': 'Tỉnh'}
    assert doc(goc / 'lang_son' / 'tinh.json') == {'ten': 'Lạng Sơn', 'cap': 'Tỉnh'} and cfg.liet_ke_dia_ban(cfg.DATA_ROOT) == ['t/p']
    assert may.post(f'{URL}/tinh', json={'ten': 'lạng sơn', 'cap': 'Thành phố'}).status_code == 422                # trùng mã
    d = may.get(f'{URL}/tong-quan').json()
    assert d['tinh'] == [{'ma': 't', 'ten': 't', 'cap': '', 'rieng': False}, {'ma': 'lang_son', 'ten': 'Lạng Sơn', 'cap': 'Tỉnh', 'rieng': True}]
    r = may.put(f'{URL}/tinh', json={'tinh': 'lang_son', 'ten': 'Xứ Lạng', 'cap': 'Thành phố'})            # sửa tỉnh chưa có xã
    assert r.status_code == 200 and (r.json()['doi_ten'], r.json()['doi_cap']) == ([], [])
    assert doc(goc / 'lang_son' / 'tinh.json') == {'ten': 'Xứ Lạng', 'cap': 'Thành phố'}
    k = may.post(f'{URL}/kiem-ten', json={'tinh_ma': 'lang_son', 'phuong': 'Đồng Đăng'}).json()
    assert k['du'] and k['ma'] == 'lang_son/dong_dang' and k['tinh'] == 'Xứ Lạng' and not k['da_co']
    k = may.post(f'{URL}/kiem-ten', json={'tinh_ma': 'khong_co', 'phuong': 'Đồng Đăng'}).json()
    assert not k['du'] and k['loi'][0].startswith('Chọn tỉnh / thành phố trong danh sách')
    assert may.post(f'{URL}/tao', json={'tinh_ma': 'khong_co', 'phuong': 'Đồng Đăng'}).status_code == 422
    r = may.post(f'{URL}/tao', json={'tinh_ma': 'lang_son', 'phuong': 'Đồng Đăng'})
    assert r.status_code == 200 and r.json()['dia_ban'] == 'lang_son/dong_dang' and r.json()['ten_tinh'] == 'Xứ Lạng'
    assert (goc / 'lang_son' / 'dong_dang' / 'dau_vao' / 'excel').is_dir() and not (goc / 'xu_lang').exists()
    d = may.get(f'{URL}/tong-quan').json()
    assert [x['ma'] for x in d['ds']] == ['lang_son/dong_dang', 't/p'] and d['ds'][0]['cap_tinh'] == 'Thành phố'   # cấp tỉnh từ tinh.json
    assert [t['ma'] for t in d['tinh']] == ['lang_son', 't']


def test_thon_moi_xa_va_sua_thon_xa_khac(dia_ban_tam, may, may_khac, dv, kich_ban):
    """Mục Thôn / TDP làm trên mọi xã (13/11/2026): GET /thon-moi-xa gom bảng thôn của mọi xã có thư mục trên máy; GET /thon, POST /thon/kiem,
    PUT /thon nhận `dia_ban` để làm trên xã khác mà không đổi địa bàn đang làm. Xã lạ → 422, đang chạy việc → 423, tab cũ (ngữ cảnh đổi) →
    409; thon.json của một xã hỏng → 'loi' của xã đó, xã khác vẫn hiện."""
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức'])
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    cl = cfg.duong_dan(cfg.DATA_ROOT, 'bac_ninh/cam_ly')
    (cl['INPUT_HO_SO'] / 'Chợ Sa' / 'HS1').mkdir(parents=True)
    d = may.get(f'{URL}/thon-moi-xa').json()['xa']
    assert [(x['ma'], x['ten_xa'], x['ten_tinh']) for x in d] == [('bac_ninh/cam_ly', 'Cẩm Lý', 'Bắc Ninh'), ('t/p', 'p', 't')]
    assert d[0]['dong'] == [] and d[0]['goi_y'] == ['Chợ Sa'] and d[0]['loi'] == ''
    assert [x['ten'] for x in d[1]['dong']] == ['An Đức']
    than = {'dia_ban': 'bac_ninh/cam_ly', 'dong': [{'ten': 'Tứ Sơn', 'to_ban_do': ['5', '7-8']}], 'them': ['Chợ Sa']}
    assert may.post(f'{URL}/thon/kiem', json=than).json() == {'loi': [], 'trung': [], 'canh_bao': [], 'ghi_chu': []}
    for sai in ({**than, 'dia_ban': 'x/y'}, {**than, 'dia_ban': 'Bắc Ninh/Cẩm Lý'}):
        assert may.put(f'{URL}/thon', json=sai).status_code == 422, sai
    _ban(dv, kich_ban)
    try:
        assert may.put(f'{URL}/thon', json=than).status_code == 423 and not cl['THON_PATH'].exists()
    finally:
        dv.viec.runner.stop()
    r = may.put(f'{URL}/thon', json=than)
    assert r.status_code == 200 and r.json()['thon'] == ['Tứ Sơn', 'Chợ Sa'] and r.json()['dia_ban'] == 'bac_ninh/cam_ly'
    assert r.json()['ngu_canh']['dia_ban'] == 't/p' and cfg.DIA_BAN == 't/p'                                # không đổi địa bàn đang làm
    assert json.loads(cl['THON_PATH'].read_text(encoding='utf-8')) == {'thon': ['Tứ Sơn', 'Chợ Sa'], 'to_ban_do': {'Tứ Sơn': ['5', '7', '8']}}
    assert cfg.doc_thon() == ['An Đức'] and (cl['INPUT_HO_SO'] / 'Tứ Sơn').is_dir()                         # xã đang làm giữ nguyên
    d = may.get(f'{URL}/thon', params={'dia_ban': 'bac_ninh/cam_ly'}).json()
    assert [(x['ten'], x['so_ho_so']) for x in d['dong']] == [('Tứ Sơn', 0), ('Chợ Sa', 1)] and d['goi_y'] == [] and d['to_chon'] == ['5', '7', '8']
    k = may.post(f'{URL}/thon/kiem', json={'dia_ban': 'bac_ninh/cam_ly', 'dong': [{'ten': 'Tứ Sơn'}]}).json()
    assert k['canh_bao'] == ['Bỏ / đổi tên "Chợ Sa": 1 hồ sơ trong `dau_vao/ho_so_quet/Chợ Sa/` và phiên OCR của thôn vẫn giữ nguyên, '
                             'chỉ không còn trong ô Thôn / TDP.']
    assert [x['ten'] for x in may.get(f'{URL}/thon').json()['dong']] == ['An Đức']                        # không gửi = địa bàn đang làm
    cfg.THON_PATH.write_text('{"thon": [', encoding='utf-8')                                               # thon.json của t/p hỏng
    d = {x['ma']: x for x in may.get(f'{URL}/thon-moi-xa').json()['xa']}
    assert d['t/p']['loi'] and d['t/p']['dong'] == [] and [x['ten'] for x in d['bac_ninh/cam_ly']['dong']] == ['Tứ Sơn', 'Chợ Sa']
    _hai_dia_ban(cfg, may)                                                                                 # tab khác đổi địa bàn
    r = may_khac.put(f'{URL}/thon', json={**than, 'dong': []})
    assert r.status_code == 409 and json.loads(cl['THON_PATH'].read_text(encoding='utf-8'))['thon'] == ['Tứ Sơn', 'Chợ Sa']
