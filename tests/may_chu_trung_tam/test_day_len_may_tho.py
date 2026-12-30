"""Đẩy dữ liệu từ máy quản trị qua máy thợ (28/11/2026 — docs/ke-hoach-cai-thien.md CN-4): quản trị viên xếp việc `day_len` (nút ở trang
Tiến độ, POST /api/v1/dia-ban/{id}/day-len) cho máy thợ báo nhận loại này và có dữ liệu của địa bàn; máy thợ tự dựng lệnh `python -m
trung_tam.day_len <mã> --may-chu <máy chủ của nó> --keo-khai-bao` trên data/ của chính máy; Bước 1 phân loại xong thì máy chủ tự xếp việc
đó (không đẩy bản đồ)."""

from trung_tam import day_len, tho
from trung_tam import may_tho as MT
from trung_tam import mo_hinh as M

from .test_buoc_1 import _dua_dia_ban, _lam
from .test_day_len import MA_DB, _gui, goc, kho  # noqa: F401 — fixture dùng chung
from .test_may_tho import tho_khach  # noqa: F401

MAY_CHU = 'https://may-chu.thu'


def _db_id(may_khach, admin, goc):
    assert day_len.push(_gui(may_khach, admin), goc, MA_DB, [], in_ra=lambda *_: None) == []
    return next(d['id'] for d in may_khach.get('/api/v1/dia-ban', headers=admin).json() if d['ma'] == MA_DB)


def test_xep_day_len_chi_quan_tri_va_may_tho_nhan_loai_nay(phien, may_khach, vao, goc, kho, tho_khach):
    admin, kh, tb_id = tho_khach
    db_id = _db_id(may_khach, admin, goc)
    url = f'/api/v1/dia-ban/{db_id}/day-len'
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})
    assert may_khach.post(url, json={}, headers=nv).status_code == 403                      # chỉ quản trị viên
    # máy thợ chưa báo nhận day_len (máy không có data/, bản cũ) → 409, chưa xếp gì
    assert kh.put('/api/v1/tho/thong-tin', json={'loai': ['ocr'], 'thu_muc_doi_ten': []}).status_code == 200
    r = may_khach.post(url, json={}, headers=admin)
    assert (r.status_code, r.json()['ma']) == (409, 'chua_co_may_tho') and 'cai-tu-chay' in r.json()['loi']
    assert phien.query(M.Job).filter_by(dia_ban_id=db_id, loai='day_len').count() == 0
    # nhận day_len mà không báo có dữ liệu của địa bàn này (không báo dia_ban / chỉ địa bàn khác) → 409, không giao bừa
    for dia_ban in (None, ['tinh_t/xa_khac']):
        than = {'loai': ['ocr', 'day_len'], 'thu_muc_doi_ten': [], **({'dia_ban': dia_ban} if dia_ban else {})}
        assert kh.put('/api/v1/tho/thong-tin', json=than).status_code == 200
        r = may_khach.post(url, json={}, headers=admin)
        assert (r.status_code, r.json()['ma']) == (409, 'chua_co_may_tho') and f'data/{MA_DB}/' in r.json()['loi']
    assert kh.put('/api/v1/tho/thong-tin', json={'loai': ['ocr'], 'dia_ban': ['x' * 101]}).status_code == 422
    assert kh.put('/api/v1/tho/thong-tin', json={'loai': ['ocr', 'day_len'], 'thu_muc_doi_ten': [],
                                                 'dia_ban': ['tinh_t/xa_khac', MA_DB]}).status_code == 200
    assert phien.query(M.Job).filter_by(dia_ban_id=db_id, loai='day_len').count() == 0
    r = may_khach.post(url, json={'ten_may': 'may-khac'}, headers=admin)
    assert r.status_code == 201, r.text
    v = r.json()
    assert (v['loai'], v['tham_so'], v['trang_thai']) == ('day_len', {'ma': MA_DB, 'may_tho': tb_id}, 'cho')
    r = may_khach.post(url, json={}, headers=admin)
    assert (r.status_code, r.json()['ma'], r.json()['hien_tai']['id']) == (409, 'da_co', v['id'])       # một việc đẩy mở mỗi địa bàn
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['ocr']}).json()['viec'] is None
    assert kh.post('/api/v1/viec/nhan', json={'loai': ['day_len']}).json()['viec']['id'] == v['id']


def _lam_day(kh, v, monkeypatch, goc, tmp_path, ma, log):
    da = []

    def chay(lenh, goc_, ma_, giu, moi_dong=None):
        da.append((lenh, goc_))
        return ma, log
    monkeypatch.setattr(tho, 'PROJECT_ROOT', goc)
    monkeypatch.setitem(tho.OWNER_INFO, 'may_chu', MAY_CHU)
    kq = tho.run_one_job(tho.Server(kh), v, tho.CountStore(tmp_path / 'dem'), work=lambda *a, **kw: tho.run_push_up(*a, **kw, run=chay),
                          pause_extend_lease=3600)
    return kq, da


def test_may_tho_chay_lenh_day_tren_data_cua_may(phien, may_khach, vao, goc, kho, tho_khach, tmp_path, monkeypatch):
    admin, kh, _ = tho_khach
    db_id = _db_id(may_khach, admin, goc)
    kh.put('/api/v1/tho/thong-tin', json={'loai': ['day_len'], 'thu_muc_doi_ten': [], 'dia_ban': [MA_DB]})

    def mot(ma, log):
        assert may_khach.post(f'/api/v1/dia-ban/{db_id}/day-len', json={}, headers=admin).status_code == 201
        v = kh.post('/api/v1/viec/nhan', json={'loai': ['day_len']}).json()['viec']
        kq, da = _lam_day(kh, v, monkeypatch, goc, tmp_path, ma, log)
        return kq, da, may_khach.get(f'/api/v1/viec/{v["id"]}', headers=admin).json()
    # lệnh do máy thợ dựng: đúng mã địa bàn, địa chỉ máy chủ của máy thợ, kéo khai báo của máy chủ về trước; chạy trên data/ của máy
    kq, da, v = mot(0, '✓ địa bàn\n\nXong: đã đẩy hết.\n')
    assert kq == 'xong' and da == [(['-m', 'trung_tam.day_len', MA_DB, '--may-chu', MAY_CHU, '--keo-khai-bao'], None)]
    assert v['trang_thai'] == 'xong' and v['ket_qua']['canh_bao'] == '' and 'Xong: đã đẩy hết.' in v['ket_qua']['nhat_ky']
    # có mục không đẩy được (mã 1 sau dòng Xong:) → vẫn xong, kèm cảnh báo
    kq, _, v = mot(1, '✗ sổ bàn giao: máy chủ đã có sổ\n\nXong: 1 mục không đẩy được.\n')
    assert kq == 'xong' and v['ket_qua']['canh_bao'] == 'Xong: 1 mục không đẩy được. sổ bàn giao: máy chủ đã có sổ'
    # lệnh dừng trước khi đẩy (chưa đăng nhập app ở máy) → lỗi kèm câu của lệnh
    kq, _, v = mot(1, 'Chưa có phiên đăng nhập cho https://may-chu.thu — mở app Bá Nin\n')
    assert kq == 'loi' and v['trang_thai'] == 'loi' and v['loi'] == 'Đẩy dữ liệu không được: Chưa có phiên đăng nhập cho https://may-chu.thu — mở app Bá Nin'
    # máy thợ không có dữ liệu của địa bàn → lỗi, không chạy gì
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/day-len', json={}, headers=admin).status_code == 201
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['day_len']}).json()['viec']
    kq, da = _lam_day(kh, v, monkeypatch, tmp_path / 'may_khac', tmp_path, 0, '')
    assert kq == 'loi' and da == []
    assert f'không có dữ liệu của địa bàn {MA_DB}' in may_khach.get(f'/api/v1/viec/{v["id"]}', headers=admin).json()['loi']
    # mã địa bàn lạ trong việc (máy chủ bị chiếm gửi đường dẫn ra ngoài data/) → máy thợ từ chối, không chạy gì
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/day-len', json={}, headers=admin).status_code == 201
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['day_len']}).json()['viec']
    kq, da = _lam_day(kh, {**v, 'tham_so': {'ma': '../x'}}, monkeypatch, goc, tmp_path, 0, '')
    assert kq == 'loi' and da == []
    assert 'Máy thợ từ chối việc này (mã địa bàn lạ: ../x)' in may_khach.get(f'/api/v1/viec/{v["id"]}', headers=admin).json()['loi']


def test_may_tho_chi_day_ma_co_thon_json_va_viec_tu_dong_bo_qua_ban_do(phien, may_khach, vao, goc, kho, tho_khach, tmp_path, monkeypatch):
    """Mã đúng dạng tỉnh/xã mà không phải địa bàn (thư mục git theo dõi như data/templates/excel, data/_he_thong/…) → từ chối, không chạy
    lệnh đẩy (lệnh đó ghi dia_ban.json / thon.json vào thư mục); việc mang bo_qua_ban_do (máy chủ tự xếp sau Bước 1) → --bo-qua-ban-do."""
    admin, kh, _ = tho_khach
    db_id = _db_id(may_khach, admin, goc)
    kh.put('/api/v1/tho/thong-tin', json={'loai': ['day_len'], 'thu_muc_doi_ten': [], 'dia_ban': [MA_DB]})
    for ma in ('templates/excel', '_he_thong/sao_luu_khai_bao'):
        (goc / 'data' / ma).mkdir(parents=True)
        assert may_khach.post(f'/api/v1/dia-ban/{db_id}/day-len', json={}, headers=admin).status_code == 201
        v = kh.post('/api/v1/viec/nhan', json={'loai': ['day_len']}).json()['viec']
        kq, da = _lam_day(kh, {**v, 'tham_so': {'ma': ma}}, monkeypatch, goc, tmp_path, 0, '')
        assert kq == 'loi' and da == [] and sorted(p.name for p in (goc / 'data' / ma).iterdir()) == []
        assert f'không có dữ liệu của địa bàn {ma}' in may_khach.get(f'/api/v1/viec/{v["id"]}', headers=admin).json()['loi']
    assert may_khach.post(f'/api/v1/dia-ban/{db_id}/day-len', json={}, headers=admin).status_code == 201
    v = kh.post('/api/v1/viec/nhan', json={'loai': ['day_len']}).json()['viec']
    kq, da = _lam_day(kh, {**v, 'tham_so': {**v['tham_so'], 'tu_dong': True, 'bo_qua_ban_do': True}}, monkeypatch, goc, tmp_path, 0, 'Xong: đã đẩy hết.')
    assert kq == 'xong' and da == [(['-m', 'trung_tam.day_len', MA_DB, '--may-chu', MAY_CHU, '--keo-khai-bao', '--bo-qua-ban-do'], None)]


def test_mac_dinh_nhan_day_len_chi_khi_may_co_data(tmp_path):
    assert not tho.has_machine_data(tmp_path)
    (tmp_path / 'data' / 'templates' / 'excel').mkdir(parents=True)
    assert not tho.has_machine_data(tmp_path)
    (tmp_path / 'data' / 'tinh_t' / 'xa_p').mkdir(parents=True)
    (tmp_path / 'data' / 'tinh_t' / 'xa_p' / 'thon.json').write_text('{}', encoding='utf-8')
    assert tho.has_machine_data(tmp_path)
    assert tho.KIND_PUSH_UP == MT.KIND_PUSH_UP and tho.KIND_PUSH_UP in tho.HANDLERS


def test_bao_thong_tin_kem_dia_ban_khi_nhan_day_len(tmp_path, monkeypatch):
    """Máy nhận day_len báo mã các data/<tỉnh>/<xã>/thon.json của nó (dia_ban) — máy chủ chỉ giao việc đẩy của địa bàn máy có; máy không
    nhận day_len không gửi trường này (thân như bản Rust banin-tho)."""
    for ma in ('tinh_t/xa_p', 'tinh_a/xa_b', 'Tinh/Hoa'):
        (tmp_path / 'data' / ma).mkdir(parents=True)
        (tmp_path / 'data' / ma / 'thon.json').write_text('{}', encoding='utf-8')
    (tmp_path / 'data' / 'templates' / 'excel').mkdir(parents=True)
    assert tho.machine_localities(tmp_path) == ['tinh_a/xa_b', 'tinh_t/xa_p']          # mã lạ (chữ hoa) không phải địa bàn
    monkeypatch.setattr(tho, 'PROJECT_ROOT', tmp_path)
    monkeypatch.setattr(tho, 'RENAME_FOLDER', {})
    gui = []

    class Mc:
        def call(self, pt, duong, json=None):
            gui.append((pt, duong, json))
    tho.report_info(Mc(), ['ocr', 'day_len'])
    tho.report_info(Mc(), ['ocr'])
    assert [x[:2] for x in gui] == [('PUT', '/api/v1/tho/thong-tin')] * 2
    assert gui[0][2]['dia_ban'] == ['tinh_a/xa_b', 'tinh_t/xa_p'] and gui[0][2]['loai'] == ['ocr', 'day_len']
    assert 'dia_ban' not in gui[1][2]


def test_buoc_1_phan_loai_xong_tu_xep_day_len(phien, may_khach, vao, goc, kho, tho_khach, app_thu):
    admin, kh, tb_id = tho_khach
    db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/excel/TDP Mới.xlsx': b'moi'})
    nv = vao('nv@gmail.com', quyen={db_id: 'sua'})

    def chay(goc_, tho_, gui):
        out = goc_ / tho_['thu_muc_dia_ban'] / 'dot' / tho_['tham_so']['dot'] / 'phan_loai'
        out.mkdir(parents=True, exist_ok=True)
        (out / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'ket qua ' + tho_['tham_so']['dot'].encode())
        return 0, 'xong'

    def buoc_1(dot):
        r = may_khach.post(f'/api/v1/dia-ban/{db_id}/buoc-1', json={'dot': dot, 'moi': 'dau_vao/excel/TDP Mới.xlsx'}, headers=nv)
        assert r.status_code == 201, r.text
        assert _lam(app_thu, kho, chay) == 'xong'
        return may_khach.get(f'/api/v1/viec/{_lam.viec_id}', headers=nv).json()['ket_qua']
    # chưa có máy thợ nhận day_len → Bước 1 xong như cũ, không xếp gì thêm
    assert 'day_len' not in buoc_1('p1')
    # máy thợ nhận day_len nhưng không có dữ liệu của địa bàn này → không xếp
    kh.put('/api/v1/tho/thong-tin', json={'loai': ['ocr', 'day_len'], 'thu_muc_doi_ten': [], 'dia_ban': ['tinh_t/xa_khac']})
    assert 'day_len' not in buoc_1('p1b')
    kh.put('/api/v1/tho/thong-tin', json={'loai': ['ocr', 'day_len'], 'thu_muc_doi_ten': [], 'dia_ban': [MA_DB]})
    kq = buoc_1('p2')
    d = phien.get(M.Job, kq['day_len']['viec_id'])
    # việc tự xếp không đẩy bản đồ (bo_qua_ban_do → máy thợ thêm --bo-qua-ban-do): không xóa / thay tờ vừa đọc DGN trên web
    assert kq['day_len']['moi'] is True and (d.loai, d.tham_so, d.trang_thai) == (
        'day_len', {'ma': MA_DB, 'may_tho': tb_id, 'tu_dong': True, 'bo_qua_ban_do': True}, 'cho')
    assert d.nguoi_tao_id == phien.get(M.Job, _lam.viec_id).nguoi_tao_id                 # người xếp = người đã xếp Bước 1
    # việc đẩy còn đang chờ → dùng việc đó, không xếp thêm
    assert buoc_1('p3')['day_len'] == {'viec_id': d.id, 'moi': False}
    assert phien.query(M.Job).filter_by(dia_ban_id=db_id, loai='day_len').count() == 1
