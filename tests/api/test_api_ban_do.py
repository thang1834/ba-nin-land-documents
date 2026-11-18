"""API trang Bản đồ (ui/api/routers/ban_do.py, tuyến URL) và mục Bộ bản đồ của trang Quản trị (quan_tri_ban_do.py, tuyến QL — đến
13/11/2026 là tab Quản lý bản đồ của trang Bản đồ; test để chung file vì dùng chung fixture bộ / tờ) — danh sách kiểm 06-ban-do.md "Bổ sung sau soát" mục D. Thay các test
AppTest của trang Streamlit (tests/test_ui_pages.py, test_rs_ban_do.py, test_rs_giao_dien.py T5-101) ở tầng API. Dữ liệu giả, không PII."""

import json
import time

import openpyxl
import pytest

import config
import quy_chu as QC
from core import ban_do as BD
from core import paths
from test_bao_cao_ngay import _phan_loai_gia

URL = '/api/ban-do'
QL = '/api/quan-tri-ban-do'        # quản lý bản đồ (bộ, .dgn, đọc): mục Bộ bản đồ của trang Quản trị từ 13/11/2026


def _thua(so, x0, ma='ODT', chu='A'):
    return {'so_thua': so, 'so_khac': [], 'ma_loai_dat': ma, 'dien_tich': 100.0, 'dien_tich_tinh': 100.0, 'chu': chu, 'dia_chi': '',
            'ghi_chu': '', 'canh_bao': '', 'vn2000': [(x0, 0), (x0 + 10, 0), (x0 + 10, 10), (x0, 10)],
            'wgs84': [(106.1 + x0 / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.3)],
            'tam': (106.1 + (x0 + 5) / 1e4, 21.23)}


def _ghi_to(cfg, ma_bo, so, thua, nguon=None):
    tm = cfg.thu_muc_bo_ban_do(ma_bo)
    tm['JSON'].mkdir(parents=True, exist_ok=True)
    tj = {'to': so, 'nguon': nguon or f'DC{so}.dgn', 'xuat_luc': '2026-10-24T08:00:00', 'level_ranh': '10', 'loi': '', 'to_ung_vien': [so],
          'thong_ke': {'so_da_giac': len(thua)}, 'thua': thua}
    (tm['JSON'] / f'{so}.json').write_text(json.dumps(tj), encoding='utf-8')
    return tm


@pytest.fixture
def hai_bo(dia_ban_tam):
    """Địa bàn t/p: hai bộ (Trước quy hoạch, Sau quy hoạch = bộ chính), tờ 81 ở cả hai bộ, tờ 82 chỉ ở bộ trước; Bước 1 phiên p1 (chưa gắn
    TDP): 81_1 có chủ, 81_2 chưa có chủ, 81_3 đất khác không tên."""
    cfg = dia_ban_tam
    BD.tao_bo('Trước quy hoạch')
    BD.tao_bo('Sau quy hoạch')
    BD.dat_bo_chinh('sau_quy_hoach')                    # bộ tạo đầu tiên là bộ chính; fixture cần bộ thứ hai làm bộ chính
    _ghi_to(cfg, 'sau_quy_hoach', 81, [_thua(1, 0), _thua(2, 20, chu=''), _thua(3, 40, chu='')])
    _ghi_to(cfg, 'truoc_quy_hoach', 81, [_thua(1, 0, 'CLN'), _thua(2, 20, chu='')])
    _ghi_to(cfg, 'truoc_quy_hoach', 82, [_thua(1, 0)])
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], '', [('81_1', 'Đất ở - Có chủ', 'Chủ Giả Một'), ('81_2', 'NN - Chưa có chủ', ''),
                                                             ('81_3', 'Đất khác', '')])
    return cfg


@pytest.fixture
def xep(monkeypatch):
    """Không chạy luồng ghi nền thật: ghi lại các lần xếp ghi."""
    goi = []
    monkeypatch.setattr(QC, 'xep_ghi', lambda path, nk, tdp='': goi.append((str(path), str(nk), tdp)))
    return goi


def _goi_start(dv, monkeypatch):
    goi = []
    monkeypatch.setattr(dv.viec.runner, 'start', lambda nhan, script, args, extra_env=None: goi.append((nhan, script, list(args), extra_env)))
    return goi


def _dong_nk(cfg):
    return QC.doc_nhat_ky(cfg.BAN_DO_NHAT_KY)


def _viec_doc_gia(dv, kich_ban, du_lieu, giay=20):
    from api.routers.ban_do import LOAI_DOC, NHAN_DOC
    return dv.viec.chay(LOAI_DOC, NHAN_DOC, kich_ban('doc.py', f'import time\ntime.sleep({giay})\n'), [], dia_ban='t/p', du_lieu=du_lieu)


# ------------------------------------------------------------------------------------------------ tổng quan, tờ
def test_chua_co_bo(dia_ban_tam, may):
    d = may.get(f'{URL}/tong-quan').json()
    assert d['bo']['ds'] == [] and d['to'] == [] and d['phang'] is None and d['che_do'] == 'may'
    assert d['goi_y_bo'] == {'ten': '', 'mau': config.BAN_DO_BO_MAU[0]}        # địa bàn không khai xã cũ: không gợi ý tên bộ


def test_tong_quan_nhan_to_hai_bo(hai_bo, may):
    """D.56: ô Tờ = hợp tờ mọi bộ, tăng dần; nhãn (cả 2 bộ) / (chỉ <bộ>)."""
    d = may.get(f'{URL}/tong-quan').json()
    assert d['bo']['chinh'] == 'sau_quy_hoach' and [b['so_to'] for b in d['bo']['ds']] == [2, 1]
    assert [(t['to'], t['nhan']) for t in d['to']] == [('81', '81 (cả 2 bộ)'), ('82', '82 (chỉ Trước quy hoạch)')]
    assert d['co_buoc_1'] and d['tdp'] == '' and d['dang_doc'] is None


def test_tong_quan_to_thon(hai_bo, may):
    """Ô Phạm vi của Hiện tất cả tờ: tổng quan kèm tờ của từng thôn theo thon.json (thôn không khai tờ → không có); chưa có thôn → []."""
    assert may.get(f'{URL}/tong-quan').json()['to_thon'] == []
    hai_bo.luu_thon(['Thôn A', 'Thôn B', 'Thôn C'], to_ban_do={'Thôn A': '81, 82', 'Thôn B': ['81']})
    assert may.get(f'{URL}/tong-quan').json()['to_thon'] == [{'ten': 'Thôn A', 'to': ['81', '82']}, {'ten': 'Thôn B', 'to': ['81']}]


def test_to_hai_bo_ghep_va_trang_thai(hai_bo, may):
    """D.57, D.59, D.66: lớp chính có trạng thái theo Bước 1, lớp phụ ghép theo số thửa ở máy chủ; tờ chỉ ở bộ phụ vẫn mở được."""
    d = may.get(f'{URL}/to', params={'so_to': '81', 'bo_phu': 'truoc_quy_hoach'}).json()
    p = {f['properties']['ma_to_thua']: f['properties'] for f in d['chinh']['features']}
    assert p['81_1']['trang_thai'] == 'Có chủ' and p['81_2']['trang_thai'] == 'Chưa có chủ' and p['81_3']['trang_thai'] == 'Khác'
    assert p['81_1']['doi_ung']['cach'] == 'so' and 'loại đất' in p['81_1']['khac'] and p['81_3']['doi_ung'] is None
    assert d['bo']['phu']['ma'] == 'truoc_quy_hoach' and len(d['phu']['features']) == 2 and d['khung'] and not d['loi']
    assert list(d['mau_trang_thai']) == list(BD.TRANG_THAI)
    d = may.get(f'{URL}/to', params={'so_to': '82', 'bo_phu': 'truoc_quy_hoach'}).json()
    assert d['chinh']['features'] == [] and len(d['phu']['features']) == 1 and not d['co_o_chinh']
    d = may.get(f'{URL}/to', params={'so_to': '82'}).json()              # Không so sánh: không có lớp phụ
    assert d['bo']['phu'] is None


@pytest.mark.parametrize('tham', [{'so_to': '99'}, {'so_to': '../81'}, {'so_to': '81', 'bo_phu': '..'},
                                  {'so_to': '81', 'bo_phu': 'sau_quy_hoach'}])
def test_to_dinh_danh_sai_422(hai_bo, may, tham):
    r = may.get(f'{URL}/to', params=tham)
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'


def test_to_json_hong_cau_loi(hai_bo, may):
    """D.47: JSON tờ hỏng → câu lỗi theo chế độ, tờ khác vẫn mở, không traceback."""
    (hai_bo.thu_muc_bo_ban_do('sau_quy_hoach')['JSON'] / '81.json').write_text('{"cụt', encoding='utf-8')
    d = may.get(f'{URL}/to', params={'so_to': '81'}).json()
    assert d['loi'][0].startswith('Tờ 81 (Sau quy hoạch): không đọc được 81.json (') and 'Đọc lại' in d['loi'][0]
    assert 'Error' not in d['loi'][0] and may.get(f'{URL}/to', params={'so_to': '82'}).status_code == 200


@pytest.mark.ngoai_goi
def test_nhat_ky_hong_tab_ban_do_dung_tab_quan_ly_van_dung(hai_bo, may):
    """D.46."""
    hai_bo.BAN_DO_NHAT_KY.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.active.title = 'KHAC'
    wb.save(hai_bo.BAN_DO_NHAT_KY)
    r = may.get(f'{URL}/to', params={'so_to': '81'})
    assert r.status_code == 422 and r.json()['loi'].startswith('Không đọc được nhật ký quy chủ') and 'NHAT KY' in r.json()['loi']
    assert may.get(f'{QL}/bo/file', params={'ma': 'sau_quy_hoach'}).status_code == 200


def test_nho_hai_luong_cung_muc_tinh_mot_lan(dv):
    """Mở trang: GET /to và GET /can-quy-chu cùng cần file phân loại Bước 1 chưa có trong nhớ đệm → một luồng đọc, luồng kia chờ kết quả
    (13/11/2026: trước đó mỗi luồng đọc một lần, bản đồ trắng lâu gấp đôi). Lượt tính lỗi không kẹt luồng chờ, không để lại khóa."""
    import threading

    from api.routers import ban_do as RB
    goi, vao, kq = [], threading.Event(), []

    def cham():
        goi.append(1)
        vao.set()
        time.sleep(0.3)
        return {'a': 1}

    def lay():
        kq.append(RB.nho(dv, 'thu', ('f', 1), cham))

    ts = [threading.Thread(target=lay) for _ in range(2)]
    ts[0].start()
    assert vao.wait(5)                      # luồng đầu đang tính thì luồng hai mới vào
    ts[1].start()
    for t in ts:
        t.join(10)
    assert len(goi) == 1 and kq[0] is kq[1] and not RB._DANG_TINH
    assert RB.nho(dv, 'thu', ('f', 2), lambda: 'khác khóa') == 'khác khóa'      # khóa khác: tính riêng

    def hong():
        raise ValueError('hỏng')

    with pytest.raises(ValueError):
        RB.nho(dv, 'thu', ('f', 3), hong)
    assert RB.nho(dv, 'thu', ('f', 3), lambda: 'lại') == 'lại' and not RB._DANG_TINH


@pytest.mark.ngoai_goi
def test_get_khong_ghi_gi(hai_bo, may):
    """D.6: mở thẻ, đổi thửa, tải lại — không ghi gì."""
    for u, p in (('tong-quan', {}), ('to', {'so_to': '81'}), ('thua', {'so_to': '81', 'ma': '81_2'}), ('can-quy-chu', {}),
                 ('bo/file', {'ma': 'sau_quy_hoach'}), ('doc', {})):
        assert may.get(f'{QL if u in ("bo/file", "doc") else URL}/{u}', params=p).status_code == 200, u
    assert may.get(f'{QL}/bo').json() == {'so_dgn': {'truoc_quy_hoach': 0, 'sau_quy_hoach': 0}}     # cột File .dgn của bảng bộ
    assert not hai_bo.BAN_DO_NHAT_KY.exists()


# ------------------------------------------------------------------------------------------------ quy chủ (máy)
def test_quy_chu_may_ghi_nhat_ky_va_xep_ghi(hai_bo, may, xep):
    """D.7–D.10, D.60, D.78–D.79: thẻ điền sẵn cột Tên chủ / Ghi chú; chỉ ô đổi thêm đúng một dòng nhật ký (Cũ = lúc mở thẻ) rồi xếp ghi
    nền file phân loại của phiên; phản hồi vá thửa (đã cập nhật, tên chủ mới) mà không đổi màu trạng thái."""
    the = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_2'}).json()
    assert the['o'] == {'chu': '', 'ghi_chu': ''} and the['phien'] == 'p1' and the['sheet'] == 'NN - Chưa có chủ' and not the['ly_do']
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': ' Người Giả  ', 'ghi_chu': ''}, 'goc': the['o']})
    d = r.json()
    assert r.status_code == 200 and d['cau'] == 'Đã lưu thửa 81_2 — đang ghi vào file phân loại' and d['da_luu'] == ['Chủ sử dụng xác minh']
    dong = _dong_nk(hai_bo)
    assert [(x['Mã tờ-thửa'], x['Cột'], x['Cũ'], x['Mới'], x['Phiên']) for x in dong] == [('81_2', 'Tên chủ', '', 'Người Giả', 'p1')]
    assert xep == [(str(BD.duong_dan_gd1('p1')), str(hai_bo.BAN_DO_NHAT_KY), '')]
    assert d['the']['o']['chu'] == 'Người Giả' and d['the']['sua_luc']
    assert d['thua']['da_cap_nhat'] and d['thua']['chu'] == 'Người Giả' and d['thua']['trang_thai'] == 'Chưa có chủ'
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'Người Giả'}, 'goc': d['the']['o']})
    assert r.json()['da_luu'] == [] and len(_dong_nk(hai_bo)) == 1                        # không đổi: không ghi
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'ghi_chu': '=> hẹn lại'}, 'goc': d['the']['o']})
    assert r.status_code == 200 and _dong_nk(hai_bo)[-1]['Mới'] == '=> hẹn lại'           # D.16: '=' là chữ
    assert openpyxl.load_workbook(hai_bo.BAN_DO_NHAT_KY)[QC.SHEET].cell(3, 9).data_type == 's'


def test_quy_chu_tab_khac_vua_sua_cung_o_409(hai_bo, may, may_khac, xep):
    """D.7, D.12: tab A mở thẻ (ô trống), tab B lưu tên; A sửa CÙNG ô → 409 du_lieu_doi, không ghi; A sửa ô KHÁC thì vẫn lưu, không ghi
    trả ô chủ về giá trị cũ."""
    goc = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_2'}).json()['o']
    assert may_khac.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'Bên B'}, 'goc': goc}).status_code == 200
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'Bên A', 'ghi_chu': ''}, 'goc': goc})
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi' and r.json()['xung_dot'][0]['hien_tai'] == 'Bên B'
    assert r.json()['the']['o']['chu'] == 'Bên B' and len(_dong_nk(hai_bo)) == 1
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': '', 'ghi_chu': 'ghi A'}, 'goc': goc})
    assert r.status_code == 200 and [x['Cột'] for x in _dong_nk(hai_bo)] == ['Tên chủ', 'Ghi chú']
    assert r.json()['the']['o'] == {'chu': 'Bên B', 'ghi_chu': 'ghi A'}


def test_quy_chu_hai_thua_hai_tab_lien_nhau(hai_bo, may, may_khac, xep):
    """D.12: hai tab tự lưu hai thửa khác nhau: cả hai còn trong nhật ký."""
    for m, ma in ((may, '81_2'), (may_khac, '81_3')):
        goc = m.get(f'{URL}/thua', params={'so_to': '81', 'ma': ma}).json()['o']
        assert m.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': ma, 'gia_tri': {'chu': f'Giả {ma}'}, 'goc': goc}).status_code == 200
    assert sorted(x['Mã tờ-thửa'] for x in _dong_nk(hai_bo)) == ['81_2', '81_3']


def test_quy_chu_tu_choi(hai_bo, may, may_khac, dv, xep):
    """D.1, D.5, D.48, D.55: ngữ cảnh lệch → 409; thiếu header → 422; thửa / ô lạ → 422; đang khóa → 423 — không dòng nhật ký nào. (Thửa
    không có trong file phân loại: quy chủ được từ 18/11/2026 — test_quy_chu_ngoai_danh_sach.)"""
    goc = {'chu': '', 'ghi_chu': ''}
    _ghi_to(hai_bo, 'sau_quy_hoach', 81, [_thua(1, 0), _thua(2, 20, chu=''), _thua(3, 40, chu=''), _thua(9, 60)])   # 81_9 ngoài Bước 1
    for than in ({'so_to': '81', 'ma': '81_99', 'gia_tri': {'chu': 'x'}, 'goc': goc},
                 {'so_to': '../81', 'ma': '81_2', 'gia_tri': {'chu': 'x'}, 'goc': goc},
                 {'so_to': '81', 'ma': '81_2', 'gia_tri': {'Xác minh chủ': 'Đã xác minh'}, 'goc': goc}):
        r = may.put(f'{URL}/quy-chu', json=than)
        assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai', than
    r = may.c.put(f'{URL}/quy-chu', headers={'X-GTDD': '1'}, json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'x'}, 'goc': goc})
    assert r.status_code == 422 and r.json()['truong'] == 'ngu_canh'
    with dv.khoa.giu('ban_do:quy_chu:t/p'):
        import api.routers.ban_do as R
        R_cho = dv.khoa.giu
        dv.khoa.giu = lambda ten, cau='', cho=0.0: R_cho(ten, cau, cho=0.1)
        try:
            r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'x'}, 'goc': goc})
        finally:
            dv.khoa.giu = R_cho
        assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa' and R
    hai_bo.tao_dia_ban('t', 'q', root=hai_bo.DATA_ROOT)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 't/q'})
    r = may_khac.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'x'}, 'goc': goc})
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi'
    assert not hai_bo.BAN_DO_NHAT_KY.exists() and xep == []


def test_quy_chu_ngoai_danh_sach(hai_bo, may, xep):
    """18/11/2026 (người dùng: thửa "KHÔNG CÓ trong danh sách phân loại cũng cho quy chủ (để dễ nhận diện tên) chứ không thay đổi gì ở danh
    sách"): thẻ có ô; lưu chỉ thêm dòng nhật ký với Sheet = NGOAI_DS (không xếp ghi file phân loại); nhãn / tìm theo tên thấy tên, trạng
    thái vẫn "Không có trong danh sách phân loại"; Cần quy chủ, file phân loại, moi_nhat không đổi."""
    _ghi_to(hai_bo, 'sau_quy_hoach', 81, [_thua(1, 0), _thua(2, 20, chu=''), _thua(3, 40, chu=''), _thua(9, 60, chu='')])   # 81_9 ngoài Bước 1
    qc_truoc = may.get(f'{URL}/can-quy-chu').json()
    the = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_9'}).json()
    assert the['ngoai_ds'] and not the['ly_do'] and the['o'] == {'chu': '', 'ghi_chu': ''}
    assert not may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_2'}).json()['ngoai_ds']
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_9', 'gia_tri': {'chu': 'Người Nhận Diện'}, 'goc': the['o']})
    d = r.json()
    assert r.status_code == 200 and d['cau'] == 'Đã lưu thửa 81_9' and d['the']['o']['chu'] == 'Người Nhận Diện' and d['the']['ngoai_ds']
    assert d['thua']['chu'] == 'Người Nhận Diện' and d['thua']['da_cap_nhat'] and d['thua']['trang_thai'] == 'Không có trong danh sách phân loại'
    assert [(x['Mã tờ-thửa'], x['Sheet'], x['TDP'], x['Phiên'], x['Mới']) for x in _dong_nk(hai_bo)] == [
        ('81_9', QC.NGOAI_DS, '', '', 'Người Nhận Diện')]
    assert xep == []                                                                     # không ghi file phân loại
    assert QC.moi_nhat(_dong_nk(hai_bo)) == {} and QC.ngoai_danh_sach(_dong_nk(hai_bo))['81_9']['Tên chủ'] == 'Người Nhận Diện'
    kq = QC.ap_dung(BD.duong_dan_gd1('p1'), hai_bo.BAN_DO_NHAT_KY)                       # chạy lại Bước 1 / ghi nền: không áp, không báo thiếu
    assert kq == {'o': 0, 'thua': 0, 'thieu': []}
    assert may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_9'}).json()['o']['chu'] == 'Người Nhận Diện'
    p = {f['properties']['so_thua']: f['properties'] for f in may.get(f'{URL}/to', params={'so_to': '81'}).json()['chinh']['features']}
    assert p[9]['chu'] == 'Người Nhận Diện' and p[9]['trang_thai'] == 'Không có trong danh sách phân loại'
    assert may.get(f'{URL}/can-quy-chu').json() == qc_truoc                               # Cần quy chủ không đổi
    t = may.get(f'{URL}/tim-chu', params={'q': 'nhan dien'}).json()
    assert [(x['ma'], x['chu'], x['tdp']) for x in t['ds']] == [('81_9', 'Người Nhận Diện', '')]


def test_tdp_khac_khong_sua(hai_bo, may, xep, monkeypatch):
    """D.48, D.82: thửa thuộc TDP khác TDP đang lọc → trạng thái TDP khác, tab Quy chủ chỉ có câu nhắc, PUT → 422."""
    _phan_loai_gia(hai_bo.thu_muc_dot('p2')['PHAN_LOAI'], 'Tổ Hai', [('81_2', 'NN - Chưa có chủ', '')], luc='2026-10-28T10:00:00')
    _phan_loai_gia(hai_bo.thu_muc_dot('p3')['PHAN_LOAI'], 'Tổ Ba', [('81_3', 'Đất khác', '')], luc='2026-10-28T11:00:00')
    hai_bo.luu_tdp('t/p', 'Tổ Ba', root=hai_bo.DATA_ROOT)
    may.lay_nc()
    the = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_2'}).json()
    assert the['trang_thai'] == 'TDP khác' and the['ly_do'] == 'tdp_khac'
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'x'}, 'goc': the['o']})
    assert r.status_code == 422 and 'Tổ Hai' in r.json()['loi'] and not hai_bo.BAN_DO_NHAT_KY.exists()
    d = may.get(f'{URL}/tong-quan').json()
    assert d['tdp'] == 'Tổ Ba' and d['to'][0]['nhan'] == '81 (cả 2 bộ) · 2 thửa Tổ Ba'      # 81_1 của phiên chưa gắn TDP vẫn trong phạm vi


def test_can_quy_chu(hai_bo, may, xep):
    """D.80–D.81: chỉ sheet Chưa có chủ / Đất khác không tên; còn / tổng; quy chủ trên bản đồ đánh dấu đã quy chủ (Đất khác vẫn còn)."""
    d = may.get(f'{URL}/can-quy-chu').json()
    assert (d['con'], d['tong']) == (2, 2) and [r['ma'] for r in d['ds']] == ['81_2', '81_3'] and d['co_buoc_1']
    assert d['to_bo_chinh'] == ['81'] and d['to_co_ban_do'] == ['81', '82']
    goc = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_3'}).json()['o']
    may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_3', 'gia_tri': {'chu': 'Chủ Giả'}, 'goc': goc})
    d = may.get(f'{URL}/can-quy-chu').json()
    assert (d['con'], d['tong']) == (1, 2) and d['ds'][1] == {**d['ds'][1], 'da_quy_chu': True, 'chu': 'Chủ Giả'}


def test_tim_chu(hai_bo, may, xep):
    """Ô tìm gõ tên: thửa Bước 1 có tên chủ chứa mọi từ, không dấu / hoa thường / một phần tên được; tên vừa quy chủ trên bản đồ tìm được
    ngay; chuỗi rỗng / không khớp → danh sách rỗng; không ghi gì."""
    def tim(q):
        return may.get(f'{URL}/tim-chu', params={'q': q}).json()
    d = tim('chu gia mot')
    assert d['co_buoc_1'] and not d['loi'] and d['tong'] == 1
    assert d['ds'] == [{'ma': '81_1', 'to': '81', 'thua': '1', 'chu': 'Chủ Giả Một', 'loai_dat': d['ds'][0]['loai_dat'],
                        'dien_tich': d['ds'][0]['dien_tich'], 'tdp': ''}]
    assert tim('GIẢ')['tong'] == 1 and tim('một chủ')['tong'] == 1 and tim('  ')['ds'] == [] and tim('Người Khác')['tong'] == 0
    goc = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_3'}).json()['o']
    may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_3', 'gia_tri': {'chu': 'Đồng Thêm, Chủ Giả Hai'}, 'goc': goc})
    d = tim('dong them')
    assert [(r['ma'], r['chu']) for r in d['ds']] == [('81_3', 'Đồng Thêm, Chủ Giả Hai')]
    assert [r['ma'] for r in tim('chu gia')['ds']] == ['81_1', '81_3']
    assert may.get(f'{URL}/tim-chu').status_code == 422


def test_tim_theo_chu_gioi_han_va_thu_tu():
    """BD.tim_theo_chu: xếp theo tờ, thửa (số, không theo chữ); cắt toi_da dòng nhưng 'tổng' đủ; chủ xác minh ở bảng cập nhật (kho) đứng
    trước Tên chủ."""
    gd1 = {f'{t}_{s}': {'Tên chủ': 'Nguyễn Văn Á', 'TDP': ''} for t, s in ((10, 2), (9, 15), (9, 3))}
    ds, tong = BD.tim_theo_chu(gd1, {'9_3': {'Chủ sử dụng xác minh': 'Trần Bê'}}, 'nguyen van a', toi_da=2)
    assert tong == 3 and [r['ma'] for r in ds] == ['9_3', '9_15'] and ds[0]['chu'] == 'Trần Bê'
    assert BD.tim_theo_chu(gd1, {'9_3': {'Chủ sử dụng xác minh': 'Trần Bê'}}, 'tran be')[1] == 1 and BD.tim_theo_chu(gd1, None, 'tran be')[1] == 0


# ------------------------------------------------------------------------------------------------ bộ bản đồ
@pytest.mark.ngoai_goi
def test_tao_sua_bo_chinh_bo(dia_ban_tam, may):
    """D.20–D.21, D.85–D.86."""
    r = may.post(f'{QL}/bo', json={'ten': 'Trước quy hoạch', 'mau': '#e53935'})
    assert r.status_code == 200 and r.json()['ma'] == 'truoc_quy_hoach' and r.json()['bo']['chinh'] == 'truoc_quy_hoach'
    assert may.post(f'{QL}/bo', json={'ten': 'trước  QUY hoạch'}).json()['loi'] == 'Đã có bộ tên "trước QUY hoạch"'
    assert may.post(f'{QL}/bo', json={'ten': '!!!'}).json()['loi'] == 'Tên bộ phải có ít nhất một chữ hoặc số'
    assert may.post(f'{QL}/bo', json={'ten': 'Sao lưu'}).json()['ma'] == 'sao_luu_2'
    assert may.post(f'{QL}/bo', json={'ten': 'X', 'mau': 'red'}).status_code == 422
    d = may.post(f'{QL}/bo', json={'ten': 'Sau quy hoạch'}).json()
    assert d['bo']['chinh'] == 'truoc_quy_hoach'                                 # bộ tạo sau không giành bộ chính (13/11/2026)
    assert may.put(f'{QL}/bo', json={'ma': 'sao_luu_2', 'ten': '  '}).status_code == 422
    assert may.put(f'{QL}/bo', json={'ma': 'sao_luu_2', 'ten': 'Sau Quy Hoạch'}).json()['loi'] == 'Đã có bộ tên "Sau Quy Hoạch"'
    d = may.put(f'{QL}/bo', json={'ma': 'sao_luu_2', 'ten': 'Bộ ba', 'mau': '#123456'}).json()
    assert {'ma': 'sao_luu_2', 'ten': 'Bộ ba', 'mau': '#123456', 'so_to': 0, 'xa_cu': ''} in d['bo']['ds']
    assert may.put(f'{QL}/bo-chinh', json={'ma': 'sau_quy_hoach'}).json()['bo']['chinh'] == 'sau_quy_hoach'
    r = may.delete(f'{QL}/bo', json={'ma': 'sau_quy_hoach'})
    assert r.status_code == 422 and r.json()['loi'] == 'Đang là bộ chính: chọn bộ khác làm bộ chính rồi mới xóa'
    assert may.put(f'{QL}/bo-chinh', json={'ma': 'truoc_quy_hoach'}).json()['bo']['chinh'] == 'truoc_quy_hoach'
    for u, m in (('bo', 'put'), ('bo-chinh', 'put'), ('bo', 'delete')):
        r = getattr(may, m)(f'{QL}/{u}', json={'ma': '../x'})
        assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai', u


@pytest.mark.ngoai_goi
def test_bo_bo_doi_dgn_sang_cu(hai_bo, may):
    """D.19: .dgn dời nguyên sang dau_vao/ban_do/_cu_<giờ>/<bộ>/, chỉ xóa thư mục tờ đã đọc."""
    tm = hai_bo.thu_muc_bo_ban_do('truoc_quy_hoach')
    tm['DGN'].mkdir(parents=True, exist_ok=True)
    (tm['DGN'] / 'DC82.dgn').write_bytes(b'gia')
    r = may.delete(f'{QL}/bo', json={'ma': 'truoc_quy_hoach'})
    assert r.status_code == 200 and r.json()['chinh'] == 'sau_quy_hoach'
    cu = list(hai_bo.INPUT_BAN_DO.glob('_cu_*/truoc_quy_hoach/DC82.dgn'))
    assert len(cu) == 1 and cu[0].read_bytes() == b'gia' and not tm['JSON'].exists() and not tm['DGN'].exists()


@pytest.mark.ngoai_goi
def test_t5_101_tab_cu_bo_bo_sau_khi_tab_khac_doi_dia_ban(hai_bo, may, may_khac):
    """D.3 (lỗi thật T5-101): t/p và t/q cùng có bộ 'truoc_quy_hoach'; tab B đang xem t/p, tab A đổi sang t/q; B bấm Bỏ bộ → 409, bộ của
    CẢ HAI địa bàn còn nguyên."""
    cfg = hai_bo
    cfg.tao_dia_ban('t', 'q', root=cfg.DATA_ROOT)
    cfg.dat_dia_ban('t/q', root=cfg.DATA_ROOT, root_mau=cfg.PROJECT_ROOT)
    BD.tao_bo('Trước quy hoạch')
    _ghi_to(cfg, 'truoc_quy_hoach', 81, [_thua(1, 0)])
    cfg.dat_dia_ban('t/p', root=cfg.DATA_ROOT, root_mau=cfg.PROJECT_ROOT, luu=True)
    may.lay_nc()
    may_khac.lay_nc()
    assert may.put('/api/dia-ban/dang-chon', json={'dia_ban': 't/q'}).status_code == 200
    for m, u, than in (('delete', 'bo', {'ma': 'truoc_quy_hoach'}), ('put', 'bo-chinh', {'ma': 'truoc_quy_hoach'}),
                       ('post', 'bo', {'ten': 'Mới'}), ('delete', 'to-khong-ro-nguon', {'ma': 'truoc_quy_hoach', 'da_thay': 0}),
                       ('post', 'doc', {'ma': 'truoc_quy_hoach', 'kieu': 'tat_ca'})):
        r = getattr(may_khac, m)(f'{QL}/{u}', json=than)
        assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi' and 'KHÔNG được thực hiện' in r.json()['loi'], u
    for db in ('t/p', 't/q'):
        d = config.duong_dan(cfg.DATA_ROOT, db)
        assert (d['BAN_DO_DIR'] / 'truoc_quy_hoach' / '81.json').exists(), db
        assert 'truoc_quy_hoach' in config.doc_bo_ban_do(d['BAN_DO_DIR'])['bo'], db
        assert not list(d['INPUT_BAN_DO'].glob('_cu_*')) and 'moi' not in config.doc_bo_ban_do(d['BAN_DO_DIR'])['bo']


@pytest.mark.ngoai_goi
def test_bo_cuc_phang_chuyen_vao_bo(dia_ban_tam, may, monkeypatch):
    """D.33, D.44: dữ liệu phẳng → chỉ cảnh báo + Chuyển; file đổi chỗ vào bộ mang tên xã của địa bàn (t/p → bộ "p" — 13/11/2026)."""
    cfg = dia_ban_tam
    cfg.BAN_DO_DIR.mkdir(parents=True)
    (cfg.BAN_DO_DIR / '81.json').write_text(json.dumps({'to': 81, 'thua': [_thua(1, 0)]}), encoding='utf-8')
    d = may.get(f'{URL}/tong-quan').json()
    assert d['phang'] == {**d['phang'], 'so_to': 1, 'so_dgn': 0, 'ma_bo': 'p', 'ten_bo': 'p'} and 'bo' not in d
    r = may.post(f'{QL}/chuyen-bo-phang')
    assert r.status_code == 200 and r.json()['cau'] == 'Đã chuyển 0 .dgn, 1 tờ'
    assert (cfg.BAN_DO_DIR / 'p' / '81.json').exists() and may.get(f'{URL}/tong-quan').json()['phang'] is None
    assert config.doc_bo_ban_do() == {'chinh': 'p', 'bo': {'p': {'ten': 'p', 'mau': config.BAN_DO_BO_MAU[0]}}}


# ------------------------------------------------------------------------------------------------ tải lên, đọc
def _file(ten, nd=b'gia'):
    return ('tep', (ten, nd, 'application/octet-stream'))


@pytest.mark.ngoai_goi
def test_tai_len_luu_va_doc(hai_bo, may, dv, monkeypatch):
    """D.23, D.26–D.29, D.87: chỉ .dgn, tên trần, cùng tên thay file cũ; đọc ngay vào bộ đang chọn, --to khi đúng một file có Số tờ, không
    kèm --ghi-de --doc-lai; GTDD_DIA_BAN = địa bàn lúc bấm."""
    goi = _goi_start(dv, monkeypatch)
    tm = hai_bo.thu_muc_bo_ban_do('truoc_quy_hoach')
    r = may.post(f'{QL}/tai-len', data={'ma': 'truoc_quy_hoach', 'so_to': '85'}, files=[_file('..\\..\\DC85-4.dgn'), _file('anh.png')])
    d = r.json()
    assert r.status_code == 200 and d['da_luu'] == ['DC85-4.dgn'] and d['da_chay_doc'] and d['dung_so_to']
    assert d['loi'] == 'Không tải lên: anh.png — chỉ nhận file .dgn' and (tm['DGN'] / 'DC85-4.dgn').read_bytes() == b'gia'
    assert not (hai_bo.INPUT_BAN_DO / 'DC85-4.dgn').exists() and not list(hai_bo.DATA_ROOT.glob('**/anh.png'))
    nhan, script, args, env = goi[0]
    assert (nhan, script) == ('Đọc bản đồ', 'xuat_ban_do.py') and env['GTDD_DIA_BAN'] == 't/p' and env['GTDD_DATA_ROOT'] == str(hai_bo.DATA_ROOT)
    assert args == ['--bo', 'truoc_quy_hoach', '--dgn', str(tm['DGN'] / 'DC85-4.dgn'), '--to', '85']
    goi.clear()
    may.post(f'{QL}/tai-len', data={'ma': 'truoc_quy_hoach', 'so_to': '85'}, files=[_file('a1.dgn', b'moi'), _file('DC85-4.dgn', b'moi')])
    assert '--to' not in goi[0][2] and '--ghi-de' not in goi[0][2] and (tm['DGN'] / 'DC85-4.dgn').read_bytes() == b'moi'


@pytest.mark.ngoai_goi
def test_tai_len_tu_choi_khong_luu(hai_bo, may, may_khac, dv, kich_ban, monkeypatch):
    """D.4, D.25, D.36, D.40: runner bận / ngữ cảnh lệch / Số tờ chữ → không lưu file; máy không đọc được → chỉ lưu, báo lý do."""
    tm = hai_bo.thu_muc_bo_ban_do('truoc_quy_hoach')
    r = may.post(f'{QL}/tai-len', data={'ma': 'truoc_quy_hoach', 'so_to': 'tờ 5'}, files=[_file('DC5.dgn')])
    assert r.status_code == 422 and r.json()['truong'] == 'so_to'
    r = may.post(f'{QL}/tai-len', data={'ma': '..', 'so_to': ''}, files=[_file('DC5.dgn')])
    assert r.status_code == 422
    dv.viec.chay('thu', 'Bước 1', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        r = may.post(f'{QL}/tai-len', data={'ma': 'truoc_quy_hoach'}, files=[_file('DC5.dgn')])
        assert r.status_code == 423 and r.json()['loi'] == 'Đang chạy "Bước 1", chờ xong hoặc bấm ⏹ Dừng rồi chọn file lại.'
    finally:
        dv.viec.runner.stop()
    hai_bo.tao_dia_ban('t', 'q', root=hai_bo.DATA_ROOT)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 't/q'})
    r = may_khac.post(f'{QL}/tai-len', data={'ma': 'truoc_quy_hoach'}, files=[_file('DC5.dgn')])
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi'
    assert not list(hai_bo.DATA_ROOT.glob('**/DC5.dgn'))
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 't/p'})
    from ban_do import doc_dgn
    monkeypatch.setattr(doc_dgn, 'co_the_doc', lambda: (False, doc_dgn.KHONG_WINDOWS))
    goi = _goi_start(dv, monkeypatch)
    d = may.post(f'{QL}/tai-len', data={'ma': 'truoc_quy_hoach'}, files=[_file('DC5.dgn')]).json()
    assert d['tin'] == f'Đã lưu 1 file .dgn vào bộ "Trước quy hoạch" — chưa đọc: {doc_dgn.KHONG_WINDOWS}.' and not goi
    r = may.post(f'{QL}/doc', json={'ma': 'truoc_quy_hoach', 'kieu': 'tat_ca'})
    assert r.status_code == 409 and r.json()['ma'] == 'khong_doc_duoc'


@pytest.mark.ngoai_goi
def test_doc_ba_kieu(hai_bo, may, dv, monkeypatch):
    """D.26, D.28, D.41, D.89: ba nút Đọc luôn --ghi-de --doc-lai; --to chỉ khi chọn đúng một file không phải file tổng."""
    tm = hai_bo.thu_muc_bo_ban_do('truoc_quy_hoach')
    tm['DGN'].mkdir(parents=True, exist_ok=True)
    for ten in ('DC81.dgn', 'DC82.dgn', 'tong.dgn'):
        (tm['DGN'] / ten).write_bytes(b'gia')
    _ghi_to(hai_bo, 'truoc_quy_hoach', 90, [_thua(1, 0)], nguon='tong.dgn')
    _ghi_to(hai_bo, 'truoc_quy_hoach', 91, [_thua(1, 0)], nguon='tong.dgn')
    goi = _goi_start(dv, monkeypatch)
    f = may.get(f'{QL}/bo/file', params={'ma': 'truoc_quy_hoach'}).json()
    assert [x['ten'] for x in f['file']] == ['DC81.dgn', 'DC82.dgn', 'tong.dgn'] and f['khong_ro'] == []
    assert f['file'][2]['to'] == '90, 91' and f['file'][2]['so_to'] == 2
    r = may.post(f'{QL}/doc', json={'ma': 'truoc_quy_hoach', 'kieu': 'chon', 'ten': ['DC82.dgn'], 'so_to': '7'})
    assert r.status_code == 202 and r.json()['dung_so_to'] and goi[-1][2][-4:] == ['--ghi-de', '--doc-lai', '--to', '7']
    may.post(f'{QL}/doc', json={'ma': 'truoc_quy_hoach', 'kieu': 'chon', 'ten': ['tong.dgn'], 'so_to': '7'})
    assert '--to' not in goi[-1][2]
    may.post(f'{QL}/doc', json={'ma': 'truoc_quy_hoach', 'kieu': 'chon', 'ten': ['DC81.dgn', 'DC82.dgn'], 'so_to': '7'})
    assert '--to' not in goi[-1][2]
    may.post(f'{QL}/doc', json={'ma': 'truoc_quy_hoach', 'kieu': 'tat_ca'})
    assert goi[-1][2] == ['--bo', 'truoc_quy_hoach', '--ghi-de', '--doc-lai']
    for than in ({'ma': 'truoc_quy_hoach', 'kieu': 'chon', 'ten': ['..\\x.dgn']}, {'ma': 'truoc_quy_hoach', 'kieu': 'chon', 'ten': []},
                 {'ma': 'truoc_quy_hoach', 'kieu': 'xoa'}, {'ma': 'raw', 'kieu': 'tat_ca'}):
        assert may.post(f'{QL}/doc', json=than).status_code == 422, than


@pytest.mark.ngoai_goi
def test_dang_doc_khoa_moi_lenh_doi(hai_bo, may, dv, kich_ban, monkeypatch):
    """D.36–D.38: đang đọc (runner) → 423 cho tạo / sửa / bộ chính / bỏ bộ / tải lên / đọc / xóa tờ; đọc ngầm cũng khóa, không lộ PID;
    runner bận việc khác: Đọc → 423 câu của runner, thêm bộ vẫn làm được."""
    _viec_doc_gia(dv, kich_ban, {'bo': 'truoc_quy_hoach', 'file': None, 'to_du_kien': [], 'kho': False})
    try:
        for m, u, kw in (('post', 'bo', {'json': {'ten': 'Mới'}}), ('put', 'bo', {'json': {'ma': 'truoc_quy_hoach', 'ten': 'Mới'}}),
                         ('put', 'bo-chinh', {'json': {'ma': 'truoc_quy_hoach'}}), ('delete', 'bo', {'json': {'ma': 'truoc_quy_hoach'}}),
                         ('post', 'doc', {'json': {'ma': 'truoc_quy_hoach', 'kieu': 'tat_ca'}}),
                         ('delete', 'to-khong-ro-nguon', {'json': {'ma': 'truoc_quy_hoach', 'da_thay': 0}}),
                         ('post', 'tai-len', {'data': {'ma': 'truoc_quy_hoach'}, 'files': [_file('DC9.dgn')]})):
            r = getattr(may, m)(f'{QL}/{u}', **kw)
            assert r.status_code == 423 and r.json()['ma'] == 'dang_chay_viec' and r.json()['loi'].startswith('Đang đọc bản đồ'), u
        assert may.get(f'{URL}/tong-quan').json()['dang_doc'] == 'runner'
        d = may.get(f'{QL}/doc').json()
        assert d['tinh_trang'] == 'dang_doc' and d['bo'] == 'truoc_quy_hoach' and d['ten_bo'] == 'Trước quy hoạch' and d['dai_pha']
    finally:
        dv.viec.runner.stop()
    for _ in range(50):
        if not dv.viec.dang_chay():
            break
        time.sleep(0.1)
    xbn = paths.load_script('xuat_ban_do_ngam.py')
    monkeypatch.setattr(xbn, 'dang_doc_ngam', lambda: (4242, 'x.log'))
    r = may.post(f'{QL}/bo', json={'ten': 'Mới'})
    assert r.status_code == 423 and 'đọc bản đồ ngầm' in r.json()['loi'] and '4242' not in r.text
    assert 'moi' not in config.doc_bo_ban_do()['bo'] and not list(hai_bo.DATA_ROOT.glob('**/DC9.dgn'))     # bị từ chối: không tạo gì
    assert may.get(f'{QL}/doc').json() == {'tinh_trang': 'ngam'}
    monkeypatch.setattr(xbn, 'dang_doc_ngam', lambda: None)
    (hai_bo.thu_muc_bo_ban_do('truoc_quy_hoach')['DGN'] / 'DC81.dgn').write_bytes(b'gia')
    dv.viec.chay('thu', 'Bước 1', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        r = may.post(f'{QL}/doc', json={'ma': 'truoc_quy_hoach', 'kieu': 'tat_ca'})
        assert r.status_code == 423 and r.json()['loi'] == 'Đang chạy: Bước 1. Dừng việc đó hoặc chờ xong.'
        assert may.post(f'{QL}/bo', json={'ten': 'Mới'}).status_code == 200
    finally:
        dv.viec.runner.stop()


@pytest.mark.ngoai_goi
def test_dung_doc_tat_microstation_bo_dang_doc_va_xoa_raw(hai_bo, may, dv, kich_ban, monkeypatch):
    """D.30, D.32 (L7): ⏹ Dừng qua /api/viec/dung chung (tab khác / sau F5 vẫn đúng): tắt MicroStation theo PID trong thư mục của BỘ ĐANG
    ĐỌC (không phải bộ chính), xóa raw của tờ dự kiến chưa có JSON, giữ raw của tờ đã đọc."""
    from ban_do import doc_dgn
    tat = []
    monkeypatch.setattr(doc_dgn, 'tat_microstation_da_ghi', lambda d: tat.append(str(d)) or 0)
    tm = hai_bo.thu_muc_bo_ban_do('truoc_quy_hoach')
    tm['RAW'].mkdir(parents=True, exist_ok=True)
    for so in (81, 85):
        (tm['RAW'] / f'{so}.raw.json').write_text('{}', encoding='utf-8')
    _viec_doc_gia(dv, kich_ban, {'bo': 'truoc_quy_hoach', 'file': ['DC81.dgn', 'DC85.dgn'], 'to_du_kien': [[81], [85]], 'kho': False})
    r = may.post('/api/viec/dung')
    assert r.status_code == 200 and r.json()['da_dung'] and tat == [str(tm['JSON'])]
    assert (tm['RAW'] / '81.raw.json').exists() and not (tm['RAW'] / '85.raw.json').exists()
    for _ in range(50):
        if not dv.viec.dang_chay():
            break
        time.sleep(0.1)
    d = may.get(f'{QL}/doc').json()
    assert d['tinh_trang'] == 'xong' and d['cau'].startswith('Bộ "Trước quy hoạch" — Đã hủy') and d['muc'] == 'warning'


@pytest.mark.ngoai_goi
def test_ket_qua_doc_tu_log(hai_bo, may, dv, kich_ban):
    """D.90–D.93: kết quả từ hợp đồng dòng log; lỗi kèm cách xử lý; chi tiết tờ khi hơn một tờ; log gọn / đầy đủ."""
    from api.routers.ban_do import LOAI_DOC, NHAN_DOC
    ma = ('print("GIAI ĐOẠN 1/2: đọc")\nprint("[1/2] [DC81.dgn] tờ 81 (ứng viên 81)")\nprint("đã quét 10 phần tử")\n'
          'print("GIAI ĐOẠN 2/2: dựng")\nprint("[1/2] tờ 81 (DC81.dgn): level \\"10\\", 5 thửa, 4 có số thửa, 1 cảnh báo")\n'
          'print("[2/2] ✗ tờ 9 (le.dgn): không đoán được số tờ: tên file không có số tờ")\nprint("XONG: 1/2 tờ ghi vào ban_do, 1 lỗi")\n'
          'raise SystemExit(1)\n')
    dv.viec.chay(LOAI_DOC, NHAN_DOC, kich_ban('doc.py', ma), [], dia_ban='t/p',
                 du_lieu={'bo': 'sau_quy_hoach', 'file': None, 'to_du_kien': [], 'kho': False})
    for _ in range(100):
        if not dv.viec.dang_chay():
            break
        time.sleep(0.1)
    d = may.get(f'{QL}/doc').json()
    assert d['tinh_trang'] == 'xong' and d['muc'] == 'warning' and d['cau'].startswith('Bộ "Sau quy hoạch" — Đọc xong 1/2 tờ: 5 thửa (4 có số)')
    assert d['loi'][0]['ten'] == 'Tờ 9 (le.dgn)' and d['loi'][0]['goi_y'].startswith('đổi tên file') and d['chi_tiet'] == []
    assert not any('đã quét' in x['chu'] for x in d['log'])
    assert any('đã quét' in x['chu'] for x in may.get(f'{QL}/doc', params={'day_du': 1}).json()['log'])


@pytest.mark.ngoai_goi
def test_xoa_to_khong_ro_nguon(hai_bo, may, dv):
    """D.22 + Q11: tính lại lúc bấm; số tờ khác số đã thấy → 409, không xóa; xóa JSON + raw, không đụng .dgn; kho → 409."""
    tm = hai_bo.thu_muc_bo_ban_do('truoc_quy_hoach')
    tm['DGN'].mkdir(parents=True, exist_ok=True)
    (tm['DGN'] / 'DC81.dgn').write_bytes(b'gia')
    tm['RAW'].mkdir(parents=True, exist_ok=True)
    (tm['RAW'] / '82.raw.json').write_text('{}', encoding='utf-8')
    f = may.get(f'{QL}/bo/file', params={'ma': 'truoc_quy_hoach'}).json()
    assert f['khong_ro'] == [{'to': '82', 'nguon': 'DC82.dgn'}]
    r = may.delete(f'{QL}/to-khong-ro-nguon', json={'ma': 'truoc_quy_hoach', 'da_thay': 2})
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi' and r.json()['so_moi'] == 1 and (tm['JSON'] / '82.json').exists()
    r = may.delete(f'{QL}/to-khong-ro-nguon', json={'ma': 'truoc_quy_hoach', 'da_thay': 1})
    assert r.json()['da_xoa'] == ['82'] and not (tm['JSON'] / '82.json').exists() and not (tm['RAW'] / '82.raw.json').exists()
    assert (tm['JSON'] / '81.json').exists() and (tm['DGN'] / 'DC81.dgn').exists()


@pytest.mark.ngoai_goi
def test_che_do_kho_khong_bo_bo_khong_xoa_to(hai_bo, may, dv, monkeypatch):
    """D.43: chế độ kho không có Bỏ bộ / Xóa tờ không rõ nguồn / bố cục phẳng (máy chủ từ chối, không chạm file)."""
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    monkeypatch.setattr(dv.kho, 'can_dang_nhap', lambda: None)
    monkeypatch.setattr(dv.kho, 'can_chia_se', lambda db: None)
    for m, u, than in (('delete', 'bo', {'ma': 'truoc_quy_hoach'}), ('delete', 'to-khong-ro-nguon', {'ma': 'truoc_quy_hoach', 'da_thay': 0}),
                       ('post', 'chuyen-bo-phang', None)):
        r = getattr(may, m)(f'{QL}/{u}', **({'json': than} if than else {}))
        assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may', u
    assert r.json()['loi'] == 'Chế độ kho không có bố cục phẳng.'
    assert (hai_bo.thu_muc_bo_ban_do('truoc_quy_hoach')['JSON'] / '82.json').exists()


# ------------------------------------------------------------------------------------------------ chế độ kho (Drive / Sheets giả)
import test_giao_dien_kho  # noqa: E402
from test_giao_dien_kho import kg  # noqa: E402,F401  (fixture: kho giả trên địa bàn t/p)


@pytest.mark.ngoai_goi
def test_che_do_kho_xem_to_va_quy_chu_ky_vong(kg, may, dv, monkeypatch):
    """D.13, D.14, D.52, D.79 [kho]: bộ / tờ đọc từ kho; tự lưu ghi CAP_NHAT_THUA kèm giá trị kỳ vọng — ô người khác vừa sửa KHÔNG bị đè,
    phản hồi báo xung đột và nạp lại giá trị trên kho; xóa tên chủ của thửa 'Đã xác minh' bỏ luôn xác minh; Bỏ bộ → 409."""
    from core import kho_ui
    k, b = kg.k, kg.b
    k.ghi_bytes('t/p/ban_do/sau_quy_hoach/81.json', json.dumps({'to': 81, 'nguon': 'DC81.dgn', 'loi': '', 'thua': [_thua(1, 0), _thua(2, 20)]}).encode())
    k.ghi_bytes('t/p/ban_do/bo_ban_do.json', json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau QH', 'mau': '#1e88e5'}}}).encode())
    monkeypatch.setattr(BD, 'ket_noi_kho', lambda: kg.mo())
    kho_ui.lam_moi()
    may.lay_nc()
    d = may.get(f'{URL}/tong-quan').json()
    assert d['che_do'] == 'kho' and [t['to'] for t in d['to']] == ['81'] and d['bo']['chinh'] == 'sau_quy_hoach'
    p = may.get(f'{URL}/to', params={'so_to': '81'}).json()['chinh']['features'][0]['properties']
    assert p['trang_thai'] == 'Không có trong danh sách phân loại' and not p['da_cap_nhat']
    the = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_1'}).json()
    assert the['che_do'] == 'kho' and the['o'] == {'chu': '', 'ghi_chu': ''} and not the['ly_do']     # kho: thửa ngoài Bước 1 vẫn có ô
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_1', 'gia_tri': {'chu': 'Chủ Giả'}, 'goc': the['o'], 'ban_ghi_goc': the['ban_ghi']})
    d = r.json()
    assert r.status_code == 200 and d['cau'] == 'Đã lưu thửa 81_1' and d['the']['o']['chu'] == 'Chủ Giả' and d['thua']['da_cap_nhat']
    t = k.thong_tin(BD.cap_nhat_tren_kho('t/p'))
    assert BD.nap_cap_nhat_kho(b, t.id)['81_1']['Chủ sử dụng xác minh'] == 'Chủ Giả'
    ky = d['the']
    k2, b2 = kg.mo('MAY_B', test_giao_dien_kho.BINH)               # máy khác sửa cùng ô
    BD.luu_cap_nhat_kho(k2, b2, 't/p', '81_1', 81, 1, {**{c: '' for c in BD.CAP_NHAT_SUA}, 'Chủ sử dụng xác minh': 'Người Khác'},
                        BD.nap_cap_nhat_kho(b2, t.id)['81_1'])
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_1', 'gia_tri': {'chu': 'Bên Này'}, 'goc': ky['o'], 'ban_ghi_goc': ky['ban_ghi']})
    d = r.json()
    assert r.status_code == 200 and d['cau'] == 'Đã lưu thửa 81_1 (có ô không lưu — xem cảnh báo)' and d['xung_dot']
    assert d['xung_dot'][0]['cot'] == 'Chủ sử dụng xác minh' and d['the']['o']['chu'] == 'Người Khác'
    assert BD.nap_cap_nhat_kho(b, t.id)['81_1']['Chủ sử dụng xác minh'] == 'Người Khác'
    r = may.delete(f'{QL}/bo', json={'ma': 'sau_quy_hoach'})
    assert r.status_code == 409 and r.json()['loi'] == 'Xóa bộ trên kho: nhờ quản trị (Drive).'


@pytest.mark.ngoai_goi
def test_bo_ban_do_json_hong_khong_ghi_de(hai_bo, may):
    """D.35 + PR #135: bo_ban_do.json hỏng → Tạo / sửa / bỏ bộ trả 422 câu tiếng Việt, file hỏng giữ nguyên (không đọc thành rỗng rồi ghi)."""
    f = hai_bo.BAN_DO_DIR / hai_bo.BAN_DO_BO_FILE
    f.write_text('{"cụt', encoding='utf-8')
    for m, u, than in (('post', 'bo', {'ten': 'Mới'}), ('put', 'bo-chinh', {'ma': 'truoc_quy_hoach'}),
                       ('delete', 'bo', {'ma': 'truoc_quy_hoach'})):
        r = getattr(may, m)(f'{QL}/{u}', json=than)
        assert r.status_code == 422 and 'Error' not in r.json()['loi'], (u, r.text)
    assert f.read_text(encoding='utf-8') == '{"cụt' and (hai_bo.thu_muc_bo_ban_do('truoc_quy_hoach')['JSON'] / '82.json').exists()


def test_ghi_nen_khong_lo_duong_dan(hai_bo, may, monkeypatch):
    """Soát PR #143: lõi ghép nguyên OSError vào câu ghi nền ([WinError …] + đường dẫn tuyệt đối) — máy chủ chỉ trả tên file."""
    monkeypatch.setitem(QC._TT, 'loi', "Chưa ghi được vào PHAN_LOAI_DAT.xlsx: [WinError 32] file đang dùng: "
                                       r"'C:\Users\may\data\t\p\dot\p1\phan_loai\PHAN_LOAI_DAT.xlsx' — app tự thử lại")
    loi = may.get(f'{URL}/quy-chu/ghi-nen').json()['loi']
    assert 'PHAN_LOAI_DAT.xlsx' in loi and 'C:' not in loi and 'WinError' not in loi and '\\' not in loi, loi
    assert 'C:' not in may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_2'}).json()['ghi_nen']['loi']


@pytest.mark.ngoai_goi
def test_xoa_to_khong_ro_nguon_bo_he_thong_422(hai_bo, may):
    """Bộ mang mã thư mục hệ thống (raw / sao_luu, ghi tay vào bo_ban_do.json) → không xóa tờ từ trang, như BD.xoa_bo."""
    f = hai_bo.BAN_DO_DIR / hai_bo.BAN_DO_BO_FILE
    d = json.loads(f.read_text(encoding='utf-8'))
    d['bo']['raw'] = {'ten': 'Thô', 'mau': '#123456'}
    f.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
    r = may.delete(f'{QL}/to-khong-ro-nguon', json={'ma': 'raw', 'da_thay': 0})
    assert r.status_code == 422 and 'thư mục hệ thống' in r.json()['loi']


# ------------------------------------------------------------------------------------------------ cách xem tờ 2 cấp (12/11/2026)
QUY_DOI_GIA = {'xa_moi': 'Xã Mới', 'xa_cu': [{'ten': 'Xã Mới', 'to_tu': 1, 'to_den': 30, 'cong': 0},
                                             {'ten': 'Bắc Giả', 'to_tu': 1, 'to_den': 9, 'cong': 10, 'to_doi_thua': [11]},
                                             {'ten': 'Nam Giả', 'to_tu': 1, 'to_den': 9, 'cong': 20}]}
HC = {'cach': 'hai_cap'}


@pytest.fixture
def bon_bo(dia_ban_tam, monkeypatch):
    """Địa bàn t/p có bảng xã cũ (Xã Mới +0, Bắc Giả +10, Nam Giả +20) và các bộ như Cẩm Lý thật: Nam Giả-Ở, Nam giả-NN (cùng xã cũ, tờ 5 ở
    cả hai), Xã Mới, Bắc Giả, Sau quy hoạch (bộ chính, không tờ). Bước 1 theo số tờ 2 cấp: 1_1 có chủ, 11_1 / 25_2 chưa có chủ, 25_3 đất
    khác không tên."""
    cfg = dia_ban_tam
    monkeypatch.setitem(cfg.QUY_DOI_TO, 't/p', QUY_DOI_GIA)
    for ten in ('Nam Giả-Ở', 'Nam giả-NN', 'Xã Mới', 'Bắc Giả', 'Sau quy hoạch'):
        BD.tao_bo(ten)
    BD.dat_bo_chinh('sau_quy_hoach')                    # bộ chính đặt tay: một bộ không tờ, không thuộc xã cũ nào
    _ghi_to(cfg, 'xa_moi', 1, [_thua(1, 0), _thua(2, 20)])
    _ghi_to(cfg, 'bac_gia', 1, [_thua(1, 0, chu=''), _thua(2, 20)])
    _ghi_to(cfg, 'nam_gia_o', 5, [_thua(1, 0), _thua(2, 20, chu=''), _thua(3, 40, chu='')])
    _ghi_to(cfg, 'nam_gia_nn', 5, [_thua(1, 0, 'CLN'), _thua(2, 20, chu='')])
    _ghi_to(cfg, 'nam_gia_nn', 6, [_thua(1, 0)])
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], '', [('1_1', 'Đất ở - Có chủ', 'Chủ Giả Một'), ('11_1', 'NN - Chưa có chủ', ''),
                                                             ('25_2', 'NN - Chưa có chủ', ''), ('25_3', 'Đất khác', '')])
    return cfg


@pytest.mark.ngoai_goi
def test_goi_y_bo_theo_xa_cu(dia_ban_tam, may, monkeypatch):
    """13/11/2026 (người dùng: "chúng ta không có bộ trước quy hoạch, sau quy hoạch"): bộ đặt theo xã cũ — ô Thêm bộ gợi ý xã cũ đầu tiên
    của bảng quy đổi chưa có bộ nào (bộ nhận xã cũ theo tên: "Bắc Giả-Ở" là bộ của Bắc Giả); xã cũ nào cũng có bộ thì không gợi ý."""
    monkeypatch.setitem(dia_ban_tam.QUY_DOI_TO, 't/p', QUY_DOI_GIA)
    goi_y = lambda: may.get(f'{URL}/tong-quan').json()['goi_y_bo']['ten']
    assert goi_y() == 'Xã Mới'
    for ten, sau in (('Xã Mới', 'Bắc Giả'), ('Bắc Giả-Ở', 'Nam Giả'), ('Nam Giả', '')):
        assert may.post(f'{QL}/bo', json={'ten': ten}).status_code == 200
        assert goi_y() == sau, ten
    assert config.doc_bo_ban_do()['chinh'] == 'xa_moi'                                       # bộ tạo đầu tiên là bộ chính


def test_tong_quan_hai_cap(bon_bo, may):
    """Danh sách tờ 2 cấp: tờ cũ + cong của xã cũ của bộ, nhãn kèm xã cũ + tờ cũ, nguồn theo thứ tự bộ; danh sách theo bộ giữ nguyên."""
    d = may.get(f'{URL}/tong-quan').json()
    assert d['bo']['chinh'] == 'sau_quy_hoach' and d['xa_cu'] == ['Xã Mới', 'Bắc Giả', 'Nam Giả']
    assert {b['ma']: b['xa_cu'] for b in d['bo']['ds']} == {'nam_gia_o': 'Nam Giả', 'nam_gia_nn': 'Nam Giả', 'xa_moi': 'Xã Mới',
                                                           'bac_gia': 'Bắc Giả', 'sau_quy_hoach': ''}
    hc = d['hai_cap']['to']
    assert [(t['to'], t['nhan'], t['doi_thua']) for t in hc] == [('1', '1 · Xã Mới', False), ('11', '11 · Bắc Giả 1', True),
                                                                 ('25', '25 · Nam Giả 5', False), ('26', '26 · Nam Giả 6', False)]
    assert hc[2]['nguon'] == [{'bo': 'nam_gia_o', 'ten': 'Nam Giả-Ở', 'to_cu': '5', 'xa_cu': 'Nam Giả'},
                              {'bo': 'nam_gia_nn', 'ten': 'Nam giả-NN', 'to_cu': '5', 'xa_cu': 'Nam Giả'}]
    assert [t['to'] for t in d['to']] == ['1', '5', '6']                                     # cách xem theo bộ: số tờ thô như trước


@pytest.mark.ngoai_goi
def test_khong_co_bang_xa_cu_khong_co_hai_cap(hai_bo, may):
    """Địa bàn không có bảng xã cũ: không có cách xem 2 cấp; cach=hai_cap → 422, không đọc gì."""
    d = may.get(f'{URL}/tong-quan').json()
    assert d['hai_cap'] is None and d['xa_cu'] == [] and all(b['xa_cu'] == '' for b in d['bo']['ds'])
    for u, p in (('to', {'so_to': '81'}), ('thua', {'so_to': '81', 'ma': '81_2'}), ('can-quy-chu', {})):
        r = may.get(f'{URL}/{u}', params={**p, **HC})
        assert r.status_code == 422 and r.json()['truong'] == 'cach', u
    assert may.put(f'{QL}/bo', json={'ma': 'sau_quy_hoach', 'xa_cu': 'Bắc Giả'}).status_code == 422


def test_to_hai_cap_ghep_buoc_1_theo_to_2_cap(bon_bo, may):
    """Tờ 2 cấp mở bản vẽ bộ xã cũ, thửa mang số tờ 2 cấp nên ghép đúng Bước 1; tờ ở hai bộ cùng xã cũ: bộ trước là lớp chính, bộ sau so
    sánh; tờ đã đánh lại số thửa có cảnh báo."""
    d = may.get(f'{URL}/to', params={'so_to': '11', **HC}).json()
    p = {f['properties']['ma_to_thua']: f['properties'] for f in d['chinh']['features']}
    assert sorted(p) == ['11_1', '11_2'] and p['11_1']['trang_thai'] == 'Chưa có chủ' and p['11_1']['to'] == 11 and p['11_1']['bo'] == 'bac_gia'
    assert d['to'] == '11' and d['cach'] == 'hai_cap' and d['bo']['chinh']['ma'] == 'bac_gia' and d['co_o_chinh'] and d['bo']['phu'] is None
    assert d['nguon'] == {'xa_cu': 'Bắc Giả', 'to_cu': '1'} and not d['loi']
    assert len(d['canh_bao']) == 1 and d['canh_bao'][0].startswith('Tờ 11 đã đánh lại số thửa sau sáp nhập')
    d = may.get(f'{URL}/to', params={'so_to': '25', 'bo_phu': 'nam_gia_nn', **HC}).json()
    p = {f['properties']['ma_to_thua']: f['properties'] for f in d['chinh']['features']}
    assert p['25_2']['trang_thai'] == 'Chưa có chủ' and p['25_3']['trang_thai'] == 'Khác' and d['canh_bao'] == []
    assert p['25_1']['doi_ung']['cach'] == 'so' and 'loại đất' in p['25_1']['khac'] and p['25_3']['doi_ung'] is None
    assert d['bo']['chinh']['ma'] == 'nam_gia_o' and d['bo']['phu']['ma'] == 'nam_gia_nn'
    assert [f['properties']['to'] for f in d['phu']['features']] == [25, 25]
    assert may.get(f'{URL}/to', params={'so_to': '25', **HC}).json()['bo']['phu'] is None                # Không so sánh
    d = may.get(f'{URL}/to', params={'so_to': '26', **HC}).json()                                         # chỉ có ở bộ NN: NN là lớp chính
    assert d['bo']['chinh']['ma'] == 'nam_gia_nn' and d['nguon'] == {'xa_cu': 'Nam Giả', 'to_cu': '6'}
    d = may.get(f'{URL}/to', params={'so_to': '1', **HC}).json()
    assert d['chinh']['features'][0]['properties']['trang_thai'] == 'Có chủ' and d['bo']['chinh']['ma'] == 'xa_moi'
    d = may.get(f'{URL}/to', params={'so_to': '1'}).json()                                               # theo bộ: như trước (bộ chính không tờ)
    assert d['chinh']['features'] == [] and d['cach'] == '' and d['nguon'] is None and d['canh_bao'] == [] and not d['co_o_chinh']


@pytest.mark.parametrize('tham', [{'so_to': '5'}, {'so_to': '25', 'bo_phu': 'bac_gia'}, {'so_to': '25', 'bo_phu': 'nam_gia_o'},
                                  {'so_to': '../25'}, {'so_to': '25', 'cach': 'la'}])
def test_to_hai_cap_dinh_danh_sai_422(bon_bo, may, tham):
    r = may.get(f'{URL}/to', params={**HC, **tham})
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'


# ------------------------------------------------------------------------------------------------ nhiều tờ (lớp tất cả tờ, 13/11/2026)
def test_nhieu_to_gon_khop_tung_to(hai_bo, may):
    """GET /nhieu-to: lớp chính của nhiều tờ bộ chính, thuộc tính gọn — từng khóa và tọa độ đúng như GET /to của tờ đó, không bộ so sánh."""
    d = may.get(f'{URL}/nhieu-to', params={'so_to': '81'}).json()
    assert d['loi_gd1'] == '' and [t['to'] for t in d['to']] == ['81']
    t = d['to'][0]
    assert t['dia_ban'] == 't/p' and t['cach'] == '' and t['loi'] == [] and t['bo']['phu'] is None
    assert t['bo']['chinh'] == {'ma': 'sau_quy_hoach', 'ten': 'Sau quy hoạch', 'mau': hai_bo.doc_bo_ban_do()['bo']['sau_quy_hoach']['mau']}
    du = may.get(f'{URL}/to', params={'so_to': '81', 'bo_phu': 'truoc_quy_hoach'}).json()['chinh']['features']
    assert len(t['chinh']['features']) == len(du) == 3
    khoa = {'to', 'so_thua', 'ma_to_thua', 'trang_thai', 'mau', 'tdp', 'chu', 'loai_dat', 'dien_tich', 'dien_tich_tinh', 'tam_lon', 'tam_lat',
            'da_cap_nhat', 'cap_nhat_luc'}
    for g, f in zip(t['chinh']['features'], du):
        assert set(g['properties']) == khoa
        assert g['properties'] == {k: f['properties'][k] for k in khoa} and g['geometry'] == f['geometry']
    assert [g['properties']['trang_thai'] for g in t['chinh']['features']] == ['Có chủ', 'Chưa có chủ', 'Khác']


@pytest.mark.parametrize('so_to', ['82', '99', '', ' , ', '../81', '81,82', ','.join(['81'] * 41)])
def test_nhieu_to_dinh_danh_sai_422(hai_bo, may, so_to):
    """Tờ không thuộc bộ chính (82 chỉ ở bộ trước), tờ lạ, rỗng, quá 40 tờ một lần → 422, không đọc gì."""
    r = may.get(f'{URL}/nhieu-to', params={'so_to': so_to})
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'


def test_nhieu_to_json_hong_va_quy_chu_moi(hai_bo, may, xep):
    """Tờ JSON hỏng: thửa rỗng kèm câu lỗi (trang đếm vào tờ không đọc được); tên chủ vừa quy chủ có ngay ở lần xin sau."""
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'Chủ Vừa Ghi', 'ghi_chu': ''},
                                        'goc': {'chu': '', 'ghi_chu': ''}})
    assert r.status_code == 200
    p = {f['properties']['ma_to_thua']: f['properties']
         for f in may.get(f'{URL}/nhieu-to', params={'so_to': '81'}).json()['to'][0]['chinh']['features']}
    assert p['81_2']['chu'] == 'Chủ Vừa Ghi' and p['81_2']['da_cap_nhat'] is True and p['81_1']['da_cap_nhat'] is False
    (hai_bo.thu_muc_bo_ban_do('sau_quy_hoach')['JSON'] / '81.json').write_text('{"cụt', encoding='utf-8')
    t = may.get(f'{URL}/nhieu-to', params={'so_to': '81'}).json()['to'][0]
    assert t['chinh']['features'] == [] and t['loi'][0].startswith('Tờ 81 (Sau quy hoạch): không đọc được 81.json (')


def test_nhieu_to_nho_dem(hai_bo, may, xep, monkeypatch):
    """Nhớ bản gọn (F5 khỏi đọc lại file, ghép, đóng gói): lần xin lại cùng dữ liệu không đọc file tờ, trả đúng như lần đầu; quy chủ,
    sửa Bước 1, đọc lại file tờ thì tính lại; tờ đọc lỗi không nhớ."""
    from api.routers import ban_do as RB
    doc = []
    goc = RB.nap_to
    monkeypatch.setattr(RB, 'nap_to', lambda dv, nc, so_to, ma_bo: doc.append(so_to) or goc(dv, nc, so_to, ma_bo))

    def xin():
        """(phản hồi, số tờ đã đọc file trong lần xin này)."""
        doc.clear()
        r = may.get(f'{URL}/nhieu-to', params={'so_to': '81'})
        assert r.status_code == 200 and r.headers['content-type'] == 'application/json'
        return r, len(doc)

    def chu(r):
        return {f['properties']['ma_to_thua']: f['properties']['chu'] for f in r.json()['to'][0]['chinh']['features']}

    dau, n = xin()
    lai, n2 = xin()
    assert n == 1 and n2 == 0 and lai.content == dau.content                          # lần hai: từ nhớ, không đọc file
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'Chủ Mới'}, 'goc': {'chu': '', 'ghi_chu': ''}})
    assert r.status_code == 200
    r, n = xin()
    assert chu(r)['81_2'] == 'Chủ Mới' and n == 1 and xin()[1] == 0                   # nhật ký quy chủ đổi → tính lại một lần
    _phan_loai_gia(hai_bo.thu_muc_dot('p1')['PHAN_LOAI'], '', [('81_1', 'Đất ở - Có chủ', 'Chủ Đổi Tên')])
    r, n = xin()
    assert chu(r)['81_1'] == 'Chủ Đổi Tên' and n == 1                                 # file Bước 1 đổi → tính lại
    _ghi_to(hai_bo, 'sau_quy_hoach', 81, [_thua(1, 0), _thua(2, 20, chu=''), _thua(3, 40, chu=''), _thua(4, 60)])
    r, n = xin()
    assert len(r.json()['to'][0]['chinh']['features']) == 4 and n == 1               # đọc lại file tờ → tính lại
    (hai_bo.thu_muc_bo_ban_do('sau_quy_hoach')['JSON'] / '81.json').write_text('{"cụt', encoding='utf-8')
    assert xin()[0].json()['to'][0]['loi'] and xin()[1] == 1                          # tờ lỗi không nhớ: lần nào cũng đọc


def test_nhieu_to_hai_cap(bon_bo, may):
    """cach=hai_cap: mỗi tờ lấy bản vẽ bộ nguồn đầu, thửa mang số tờ 2 cấp (ghép Bước 1); tờ theo bộ / tờ lạ → 422."""
    d = may.get(f'{URL}/nhieu-to', params={'so_to': '11, 25,1', **HC}).json()['to']
    assert [(t['to'], t['cach'], t['bo']['chinh']['ma']) for t in d] == [('11', 'hai_cap', 'bac_gia'), ('25', 'hai_cap', 'nam_gia_o'),
                                                                        ('1', 'hai_cap', 'xa_moi')]
    p = {f['properties']['ma_to_thua']: f['properties'] for t in d for f in t['chinh']['features']}
    assert sorted(p) == ['11_1', '11_2', '1_1', '1_2', '25_1', '25_2', '25_3']
    assert p['11_1']['trang_thai'] == 'Chưa có chủ' and p['11_1']['to'] == 11 and p['1_1']['trang_thai'] == 'Có chủ'
    assert p['25_3']['trang_thai'] == 'Khác'
    assert may.get(f'{URL}/nhieu-to', params={'so_to': '5', **HC}).status_code == 422
    assert may.get(f'{URL}/nhieu-to', params={'so_to': '1'}).status_code == 422          # theo bộ: bộ chính (Sau quy hoạch) không có tờ nào


def test_quy_chu_hai_cap_ghi_khoa_2_cap(bon_bo, may, xep):
    """Thẻ + tự lưu ở cách xem 2 cấp: mã thửa là khóa Bước 1 (tờ 2 cấp), nhật ký ghi đúng mã đó; không kèm cach thì tờ 25 không thuộc bộ chính."""
    the = may.get(f'{URL}/thua', params={'so_to': '25', 'ma': '25_2', **HC}).json()
    assert the['ma'] == '25_2' and the['to'] == '25' and the['phien'] == 'p1' and the['sheet'] == 'NN - Chưa có chủ' and not the['ly_do']
    r = may.put(f'{URL}/quy-chu', json={'so_to': '25', 'ma': '25_2', 'gia_tri': {'chu': 'Người Giả'}, 'goc': the['o'], **HC})
    d = r.json()
    assert r.status_code == 200 and d['cau'] == 'Đã lưu thửa 25_2 — đang ghi vào file phân loại'
    assert [(x['Mã tờ-thửa'], x['Cột'], x['Mới']) for x in _dong_nk(bon_bo)] == [('25_2', 'Tên chủ', 'Người Giả')]
    assert d['thua']['bo'] == 'nam_gia_o' and d['thua']['to'] == 25 and d['thua']['chu'] == 'Người Giả' and len(xep) == 1
    p = may.get(f'{URL}/to', params={'so_to': '25', **HC}).json()['chinh']['features'][1]['properties']
    assert p['ma_to_thua'] == '25_2' and p['da_cap_nhat'] and p['chu'] == 'Người Giả'
    assert may.get(f'{URL}/thua', params={'so_to': '5', 'ma': '5_2', **HC}).status_code == 422          # số tờ cũ không phải tờ 2 cấp
    assert may.get(f'{URL}/thua', params={'so_to': '25', 'ma': '25_2'}).status_code == 422               # theo bộ: bộ chính không có tờ 25
    r = may.put(f'{URL}/quy-chu', json={'so_to': '25', 'ma': '25_3', 'gia_tri': {'chu': 'x'}, 'goc': {'chu': '', 'ghi_chu': ''}})
    assert r.status_code == 422 and len(_dong_nk(bon_bo)) == 1


def test_can_quy_chu_hai_cap(bon_bo, may):
    d = may.get(f'{URL}/can-quy-chu', params=HC).json()
    assert d['to_co_ban_do'] == d['to_bo_chinh'] == ['1', '11', '25', '26'] and d['ten_bo_chinh'] == 'bản đồ các xã cũ'
    assert [r['ma'] for r in d['ds']] == ['11_1', '25_2', '25_3'] and (d['con'], d['tong']) == (3, 3)
    d = may.get(f'{URL}/can-quy-chu').json()                                                             # theo bộ: như trước
    assert d['to_co_ban_do'] == ['1', '5', '6'] and d['to_bo_chinh'] == [] and d['ten_bo_chinh'] == 'Sau quy hoạch'


@pytest.mark.ngoai_goi
def test_sua_bo_xa_cu(bon_bo, may):
    """Ô "Thuộc xã cũ" của khối sửa bộ: ghi bo_ban_do.json, '' = bỏ bộ khỏi cách xem 2 cấp, tên ngoài bảng → 422, sửa tên giữ xã cũ."""
    d = may.put(f'{QL}/bo', json={'ma': 'sau_quy_hoach', 'xa_cu': 'Bắc Giả'}).json()
    assert {b['ma']: b['xa_cu'] for b in d['bo']['ds']}['sau_quy_hoach'] == 'Bắc Giả'
    assert json.loads(bon_bo.BAN_DO_BO.read_text(encoding='utf-8'))['bo']['sau_quy_hoach']['xa_cu'] == 'Bắc Giả'
    d = may.put(f'{QL}/bo', json={'ma': 'bac_gia', 'ten': 'Bắc Giả', 'mau': '#123456', 'xa_cu': ''}).json()
    assert {b['ma']: b['xa_cu'] for b in d['bo']['ds']}['bac_gia'] == ''
    assert [t['to'] for t in may.get(f'{URL}/tong-quan').json()['hai_cap']['to']] == ['1', '25', '26']    # tờ 11 của Bắc Giả không còn
    r = may.put(f'{QL}/bo', json={'ma': 'bac_gia', 'xa_cu': 'Xã Lạ'})
    assert r.status_code == 422 and r.json()['truong'] == 'xa_cu'
    d = may.put(f'{QL}/bo', json={'ma': 'sau_quy_hoach', 'ten': 'Bộ mới'}).json()                        # không gửi xa_cu: giữ nguyên
    assert {b['ma']: b['xa_cu'] for b in d['bo']['ds']}['sau_quy_hoach'] == 'Bắc Giả'
