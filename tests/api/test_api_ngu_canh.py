"""Ngữ cảnh địa bàn / thôn: ba cổng, hai tab đổi chéo nhau → 409, khóa khi đang chạy việc, định danh (01 mục 5.4, 02 D.5–D.9,
D.50–D.52; tương đương tests/test_rs_giao_dien.py::TestC5bHaiTab)."""

import json
import time

from fastapi.routing import APIRoute

from api.ngu_canh import NC, nc_doc, nc_ghi


def _cau_hinh(cfg):
    f = cfg.DATA_ROOT / 'data' / 'cau_hinh.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}


def _tuyen_ghi(app):
    """Tuyến thử: ghi một file vào địa bàn của ngữ cảnh đã qua cổng (như lệnh xóa / tải lên của trang)."""
    from fastapi import Depends

    def ghi(nc: NC = Depends(nc_ghi())):
        (nc.dd['DIA_BAN_DIR'] / 'da_ghi.txt').write_text(nc.tdp or 'ca_xa', encoding='utf-8')
        return {'dia_ban': nc.dia_ban}

    def doc(nc: NC = Depends(nc_doc())):
        return {'dia_ban': nc.dia_ban, 'tdp': nc.tdp}
    app.router.routes.insert(0, APIRoute('/api/thu/ghi', ghi, methods=['POST']))
    app.router.routes.insert(0, APIRoute('/api/thu/doc', doc, methods=['GET']))


def test_get_ngu_canh_khong_ghi_gi(dia_ban_tam, app_api, may):
    f = dia_ban_tam.DATA_ROOT / 'data' / 'cau_hinh.json'
    f.unlink()
    d = may.get('/api/ngu-canh').json()
    assert d['dia_ban'] == 't/p' and d['tdp'] == '' and d['tieu_de_tab'] == 'GTDD — t/p' and not f.exists()


def test_tu_chon_dia_ban_dau_khi_chua_ghi(dia_ban_tam, app_api, may):
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    cfg.dat_dia_ban(None, root=cfg.DATA_ROOT, root_mau=cfg.MAU_ROOT)
    (cfg.DATA_ROOT / 'data' / 'cau_hinh.json').unlink()
    assert may.get('/api/ngu-canh').json()['dia_ban'] is None
    r = may.post('/api/ngu-canh/tu-chon')
    assert r.status_code == 200 and r.json()['dia_ban'] == 'bac_ninh/cam_ly'                # danh sách xếp theo tên thư mục
    assert r.json()['tieu_de_tab'] == 'GTDD — Bắc Ninh › Cẩm Lý' and _cau_hinh(cfg)['dia_ban'] == 'bac_ninh/cam_ly'
    assert may.post('/api/ngu-canh/tu-chon').json()['dia_ban'] == 'bac_ninh/cam_ly'         # đã có thì giữ


def test_danh_sach_va_doi_dia_ban(dia_ban_tam, app_api, may):
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    d = may.get('/api/dia-ban/danh-sach').json()
    assert [x['ma'] for x in d['ds']] == ['bac_ninh/cam_ly', 't/p'] and d['ds'][0]['ten_xa'] == 'Cẩm Lý' and not d['loi']
    r = may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    assert r.status_code == 200 and cfg.DIA_BAN == 'bac_ninh/cam_ly' and _cau_hinh(cfg)['dia_ban'] == 'bac_ninh/cam_ly'
    assert may.nc['dia_ban'] == 'bac_ninh/cam_ly'
    for sai in ('../x', 'bac_ninh/khong_co', 'Bắc Ninh/Cẩm Lý', 'C:/x', ''):
        r = may.put('/api/dia-ban/dang-chon', json={'dia_ban': sai})
        assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai' and r.json()['truong'] == 'dia_ban', sai
    assert cfg.DIA_BAN == 'bac_ninh/cam_ly' and not (cfg.DATA_ROOT / 'data' / 'bac_ninh' / 'khong_co').exists()


def test_danh_sach_dia_ban_kem_cap_don_vi(dia_ban_tam, app_api, may, monkeypatch):
    """Ô Địa bàn làm việc đầu trang ghi chữ cấp thật trước ô chọn (người dùng 11/11/2026: "Bắc Ninh giờ là thành phố rồi"): mỗi địa bàn kèm
    cap_tinh / cap_xa lấy từ chữ đầu của DIA_CHI_2_CAP 'tinh_moi' / 'xa_moi'; địa bàn chưa cấu hình → '' (giao diện ghi nhãn chung),
    riêng cấp tỉnh theo địa bàn đã cấu hình cùng tỉnh."""
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    cfg.tao_dia_ban('Bắc Ninh', 'Việt Yên', root=cfg.DATA_ROOT)
    cap = {x['ma']: (x['cap_tinh'], x['cap_xa']) for x in may.get('/api/dia-ban/danh-sach').json()['ds']}
    assert cap == {'bac_ninh/cam_ly': ('Thành phố', 'Xã'), 'bac_ninh/viet_yen': ('Thành phố', ''), 't/p': ('', '')}
    monkeypatch.setitem(cfg.DIA_CHI_2_CAP, 't/p', {'xa_moi': 'Phường Thử', 'tinh_moi': 'Tỉnh Thử'})
    d = next(x for x in may.get('/api/dia-ban/danh-sach').json()['ds'] if x['ma'] == 't/p')
    assert (d['cap_tinh'], d['cap_xa']) == ('Tỉnh', 'Phường')


def test_hai_tab_doi_dia_ban_cheo(dia_ban_tam, app_api, may, may_khac):
    """Tab B giữ ngữ cảnh cũ; tab A đổi địa bàn → lệnh ghi / đọc của B nhận 409 đúng câu, không ghi gì vào địa bàn mới; A không bị báo."""
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    _tuyen_ghi(app_api)
    assert may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'}).status_code == 200
    r = may_khac.post('/api/thu/ghi')
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi' and r.json()['loai'] == 'dia_ban'
    assert r.json()['loi'] == ('Địa bàn vừa được đổi ở tab khác: t/p → Bắc Ninh › Cẩm Lý. Trang đã nạp lại theo địa bàn mới — thao tác '
                               'vừa bấm KHÔNG được thực hiện; kiểm lại rồi làm lại nếu cần.')
    assert r.json()['ngu_canh']['dia_ban'] == 'bac_ninh/cam_ly'
    assert not (cfg.DATA_ROOT / 'data' / 'bac_ninh' / 'cam_ly' / 'da_ghi.txt').exists()
    assert may_khac.get('/api/thu/doc').status_code == 409                       # đọc cũng không trả dữ liệu B dưới tiêu đề A
    assert may.post('/api/thu/ghi').status_code == 200                            # tab tự đổi: không cảnh báo
    may_khac.lay_nc()                                                             # B nạp lại theo ngữ cảnh mới (SPA làm ở ApiClient)
    assert may_khac.post('/api/thu/ghi').status_code == 200


def test_doi_qua_lai_theo_gia_tri_khong_tinh_la_doi(dia_ban_tam, app_api, may, may_khac):
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    _tuyen_ghi(app_api)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 't/p'})
    assert may_khac.post('/api/thu/ghi').status_code == 200


def test_thon_doi_o_tab_khac(dia_ban_tam, app_api, may, may_khac):
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức', 'Chợ Sa'])
    _tuyen_ghi(app_api)
    d = may.get('/api/thon/danh-sach').json()
    assert d == {'lua_chon': ['An Đức', 'Chợ Sa'], 'dang_chon': '', 'nguon': 'thon_json'}
    r = may.put('/api/thon/dang-chon', json={'tdp': 'an đức'})                    # so bằng chuan_tdp, lưu dạng trong danh sách
    assert r.status_code == 200 and r.json()['tdp'] == 'An Đức' and _cau_hinh(cfg)['tdp'] == {'t/p': 'An Đức'}
    r = may_khac.post('/api/thu/ghi')
    assert r.status_code == 409 and r.json()['loai'] == 'tdp'
    assert r.json()['loi'].startswith('Thôn / TDP vừa được đổi ở tab khác: (cả xã) → An Đức. Trang đã nạp lại theo thôn mới')
    assert may.post('/api/thu/ghi').status_code == 200
    assert (cfg.DIA_BAN_DIR / 'da_ghi.txt').read_text(encoding='utf-8') == 'An Đức'
    r = may.put('/api/thon/dang-chon', json={'tdp': 'Thôn Lạ'})
    assert r.status_code == 422 and r.json()['truong'] == 'tdp'
    assert may.put('/api/thon/dang-chon', json={'tdp': ''}).json()['tdp'] == ''


def test_ghi_thieu_header_ngu_canh(app_api, may):
    _tuyen_ghi(app_api)
    r = may.c.post('/api/thu/ghi', headers={'X-GTDD': '1'})
    assert r.status_code == 422 and r.json()['truong'] == 'ngu_canh'
    assert may.c.get('/api/thu/doc').status_code == 200                       # đọc không bắt buộc header


def test_dang_chay_viec_khong_doi_duoc_dia_ban_thon(dia_ban_tam, dv, may, kich_ban):
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    cfg.luu_thon(['An Đức'])
    dv.viec.chay('thu', 'Việc thử', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        for url, than in (('/api/dia-ban/dang-chon', {'dia_ban': 'bac_ninh/cam_ly'}), ('/api/thon/dang-chon', {'tdp': 'An Đức'})):
            r = may.put(url, json=than)
            assert r.status_code == 423 and r.json() == {'loi': 'Đang chạy: Việc thử. Dừng việc đó hoặc chờ xong.', 'ma': 'dang_chay_viec'}
        assert cfg.DIA_BAN == 't/p' and cfg.chon_tdp('t/p', root=cfg.DATA_ROOT) == ''
        assert may.get('/api/ngu-canh').json()['dang_chay'] is True
    finally:
        dv.viec.runner.stop()


def test_cong_chua_co_dia_ban(dia_ban_tam, app_api, may):
    cfg = dia_ban_tam
    _tuyen_ghi(app_api)
    cfg.dat_dia_ban(None, root=cfg.DATA_ROOT, root_mau=cfg.MAU_ROOT)
    r = may.c.get('/api/thu/doc')
    assert r.status_code == 409 and r.json()['ma'] == 'chua_co_dia_ban' and r.json()['loi'].startswith('Chọn địa bàn ở ô **Địa bàn làm việc** đầu trang')
    assert '--dia-ban' not in r.json()['loi']                                    # không phải câu dòng lệnh của can_dia_ban


def test_cong_che_do_kho(app_api, may, dv, monkeypatch):
    """Chưa đăng nhập Gmail → 401; đăng nhập rồi mà địa bàn chưa được chia sẻ → 403; đọc kho lỗi → 502 câu lỗi kho (01 mục 1.3)."""
    _tuyen_ghi(app_api)
    trang_thai = {'che_do': 'drive', 'da_dang_nhap': False, 'dang_cho_dang_nhap': False}
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    monkeypatch.setattr(dv.kho, 'trang_thai', lambda: dict(trang_thai))
    r = may.get('/api/thu/doc')
    assert r.status_code == 401 and r.json()['ma'] == 'chua_dang_nhap_kho' and r.json()['loi'].startswith('Chế độ kho Drive: đăng nhập')
    trang_thai['da_dang_nhap'] = True
    monkeypatch.setattr(dv.kho, 'ds_dia_ban', lambda: [('khac/xa', True, 'id1')])
    r = may.get('/api/thu/doc')
    assert r.status_code == 403 and r.json()['ma'] == 'dia_ban_chua_chia_se' and 't/p' in r.json()['loi']
    from kho.loi import KhoMatKetNoi

    def mat_mang():
        raise KhoMatKetNoi('Không kết nối được Google Drive — kiểm mạng')
    monkeypatch.setattr(dv.kho, 'ds_dia_ban', mat_mang)
    r = may.get('/api/thu/doc')
    assert r.status_code == 502 and r.json()['ma'] == 'loi_kho'
    monkeypatch.setattr(dv.kho, 'ds_dia_ban', lambda: [('t/p', True, 'id1')])
    assert may.get('/api/thu/doc').status_code == 200


def test_khoa_doc_ghi_doi_dia_ban_cho_yeu_cau_dang_doc():
    """Đổi địa bàn chờ yêu cầu đang giữ khóa đọc xong (so và làm trong cùng vùng găng); quá hạn → 423 chứ không treo."""
    import threading

    import pytest

    from api.khoa import KhoaDocGhi
    from api.loi import LoiApi
    k = KhoaDocGhi()
    thu_tu = []
    k.mo_doc()

    def doi():
        with k.ghi():
            thu_tu.append('ghi')
    t = threading.Thread(target=doi)
    t.start()
    time.sleep(0.2)
    thu_tu.append('doc_xong')
    k.nha_doc()
    t.join(5)
    assert thu_tu == ['doc_xong', 'ghi']
    k.mo_doc()
    with pytest.raises(LoiApi) as e:
        with k.ghi(giay=0.1):
            pass
    assert e.value.status == 423
    k.nha_doc()


def test_khoa_doc_ghi_nguoi_doc_moi_khong_cho_nguoi_ghi_dang_cho():
    """Rà soát 11/11/2026: người ghi đang XẾP HÀNG (chờ một yêu cầu đọc dài) không chặn người đọc mới — chỉ người ghi đang GHI mới chặn."""
    import threading

    import pytest

    from api.khoa import KhoaDocGhi
    from api.loi import LoiApi
    k = KhoaDocGhi()
    k.mo_doc()                                                     # yêu cầu đọc dài đang giữ
    kq = []

    def doi():
        try:
            with k.ghi(giay=5):
                kq.append('ghi')
        except LoiApi as e:
            kq.append(e.status)
    t = threading.Thread(target=doi)
    t.start()
    time.sleep(0.2)                                                # người ghi đã xếp hàng
    k.mo_doc(giay=0.2)                                             # người đọc mới vào ngay, không 423
    k.nha_doc()
    assert kq == []                                                # người ghi vẫn chờ người đọc dài
    k.nha_doc()
    t.join(5)
    assert kq == ['ghi']
    with k.ghi():                                                  # đang GHI thật thì người đọc chờ, quá hạn → 423
        with pytest.raises(LoiApi) as e:
            k.mo_doc(giay=0.1)
        assert e.value.status == 423


def test_doc_dai_khong_lam_tab_khac_423_khi_doi_dia_ban(dia_ban_tam, app_api, may, may_khac, dv):
    """Rà soát 11/11/2026 (tuyến đọc chạy lâu — xuất PDF chờ Edge 90 s, chuyển hồ sơ): một yêu cầu đọc đang giữ khóa + tab khác đổi địa bàn
    xếp hàng chờ nó → yêu cầu đọc THỨ BA (thăm dò 1 s của khung việc) vẫn 200 ngay, không 423 "Đang đổi địa bàn"; đổi địa bàn xong khi
    yêu cầu dài xong. Tuyến khai nc_doc(giu_khoa=False) nhả khóa ngay sau khi chụp ngữ cảnh — đổi địa bàn không phải chờ nó."""
    import threading

    from fastapi import Depends
    from fastapi.routing import APIRoute
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    _tuyen_ghi(app_api)
    dang_doc, cho_xong, thay = threading.Event(), threading.Event(), {}

    def doc_dai(nc: NC = Depends(nc_doc())):
        thay['giu'] = dv.khoa_nc._doc
        dang_doc.set()
        cho_xong.wait(10)
        return {'dia_ban': nc.dia_ban}

    def doc_nha(nc: NC = Depends(nc_doc(giu_khoa=False))):
        thay['nha'] = dv.khoa_nc._doc
        return {'dia_ban': nc.dia_ban}
    app_api.router.routes.insert(0, APIRoute('/api/thu/doc-dai', doc_dai, methods=['GET']))
    app_api.router.routes.insert(0, APIRoute('/api/thu/doc-nha', doc_nha, methods=['GET']))
    assert may.get('/api/thu/doc-nha').json() == {'dia_ban': 't/p'} and thay['nha'] == 0      # đã nhả trước khi thân tuyến chạy
    kq = {}
    t_doc = threading.Thread(target=lambda: kq.__setitem__('doc', may.get('/api/thu/doc-dai')))
    t_doc.start()
    assert dang_doc.wait(5) and thay['giu'] == 1
    t_ghi = threading.Thread(target=lambda: kq.__setitem__('ghi', may_khac.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})))
    t_ghi.start()
    time.sleep(0.3)                                                # đổi địa bàn đã xếp hàng sau yêu cầu đọc dài
    assert 'ghi' not in kq
    t0 = time.monotonic()
    r = may_khac.get('/api/thu/doc')                               # yêu cầu đọc thứ ba: không chờ, không 423
    assert r.status_code == 200 and r.json()['dia_ban'] == 't/p' and time.monotonic() - t0 < 2
    cho_xong.set()
    t_doc.join(5)
    t_ghi.join(5)
    assert kq['doc'].status_code == 200 and kq['ghi'].status_code == 200 and cfg.DIA_BAN == 'bac_ninh/cam_ly'
