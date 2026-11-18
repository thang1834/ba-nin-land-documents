"""API trang Tiến độ — danh sách kiểm 07 "Bổ sung sau soát" mục D, nhãn [TĐ] và [Chung]; tương đương
tests/test_ui_pages.py::test_trang_tien_do_so_lieu_bieu_do_va_moc và phần Tiến độ của test_pages_render_on_empty_project."""

import zipfile

import pytest

from core import tien_do as TD
from test_tien_do import _dia_ban_gia, _ra_soat

URL = '/api/tien-do'


@pytest.fixture
def gia(dia_ban_tam):
    return _dia_ban_gia(dia_ban_tam, dia_ban_tam.DATA_ROOT)


def test_dia_ban_o_so_thanh_va_bang(gia, may):
    d = may.get(f'{URL}/dia-ban').json()
    assert d['ten'] == 't › p' and d['co_du_lieu']
    assert [(o['nhan'], o['gia_tri']) for o in d['o_so']] == [('Thửa Bước 1', '110'), ('Hồ sơ quét', '6'), ('Đã OCR', '6'),
                                                            ('Dòng đã kiểm', '5/7'), ('Báo cáo Bước 5', '2'), ('Đã thu GCN (sổ)', '1')]
    phu = {o['nhan']: (o['phu'], o['mau_phu']) for o in d['o_so']}
    assert phu['Thửa Bước 1'] == ('còn 40 cần quy chủ', 'do') and phu['Dòng đã kiểm'] == ('còn 2', 'do')        # D.59
    assert phu['Đã thu GCN (sổ)'] == ('+1 ngoài phân loại', 'xam') and phu['Hồ sơ quét'][0] == ''
    assert d['o_so'][0]['goi_y'].startswith('Thửa trong kết quả Bước 1, kể cả thửa UBND: 70 có chủ')
    # D.58, D.60: phần trăm làm tròn như Python (13/40 → 32 %, 2/70 → 3 %), bốn ô thanh
    assert [t['chu'] for t in d['thanh']] == ['Quy chủ: 13/40 (32 %)', 'Hồ sơ đã nộp: 2/70 (3 %)', 'OCR hồ sơ: 6/6 (100 %)',
                                              'Rà soát OCR: 5/7 (71 %)']
    assert d['thanh'][0]['ty_le'] == 13 / 40 and d['thanh'][0]['chu_thich'] == 'thửa cần quy chủ đã có tên chủ'
    # D.62: Phân loại Bước 1 — bốn nhóm + Tổng, Chưa quy chủ = cần − đã; biểu đồ A theo thứ tự nhóm, chồng theo MAU_TRANG_THAI
    pl = d['phan_loai']
    assert [r['nhom'] for r in pl['bang']] == ['Đất ở', 'Đất nông nghiệp', 'Đất UBND', 'Đất khác', 'Tổng']
    t = pl['bang'][4]
    assert (t['so_thua'], t['co_chu'], t['can_quy_chu'], t['da_quy_chu'], t['chua_quy_chu']) == (110, 70, 40, 13, 27)
    assert pl['bieu_do']['thu_tu'] == ['Đất ở', 'Đất nông nghiệp', 'Đất UBND', 'Đất khác']
    assert pl['bieu_do']['loai'] == ['Có chủ', 'Đã quy chủ', 'Chưa quy chủ'] and pl['bieu_do']['mau'] == ['#0d0d0d', '#6e6e6e', '#e0e0e0']
    # D.63: bảng theo thôn — dòng (chưa gán thôn) cuối, tờ 2 cấp / 3 cấp
    tt = d['theo_to']
    assert [r['thon'] for r in tt['bang']] == ['An Đức', 'Chợ Sa', 'Tứ Sơn', '(chưa gán thôn)'] and not tt['chua_gan_to']
    assert [r['to_2_cap'] for r in tt['bang']] == ['1, 3', '2', '', '4-6']
    assert [r['to_3_cap'] for r in tt['bang']] == ['26-27, 34; Cũ A: 11, 13', 'Cũ A: 12', '', 'Cũ A: 14-16']   # An Đức gộp tờ thôn cũ (11/11/2026)
    assert [r['thon_cu'] for r in tt['bang']] == ['Triệu: 26-27, 34\nBưởi', '', '', ''] and tt['co_thon_cu']    # thôn cũ gộp vào (11/11/2026)
    a = tt['bang'][0]
    assert [a[k] for k in ('so_thua', 'con_quy_chu', 'da_thu_gcn', 'da_nop_don', 'con_ho_so')] == [30, 8, 0, 1, 21]
    assert tt['bieu_do']['loai'] == ['Chưa quy chủ', 'Đã thu GCN', 'Đã nộp đơn ĐKĐĐ', 'Còn thu hồ sơ / đơn']   # thứ tự khóa MAU_TRANG_THAI


def test_dia_ban_tab_ocr_viec_va_phien(gia, may):
    d = may.get(f'{URL}/dia-ban').json()
    th = d['thon']
    assert [r['thon'] for r in th['bang']] == ['An Đức', 'Chợ Sa', 'Tứ Sơn'] and len(th['bang'][0]) == 11      # D.67: 11 cột
    an_duc = th['bang'][0]
    assert an_duc['don'] == '1 hồ sơ, 1 dòng chưa kiểm' and an_duc['bao_cao_gan_nhat'] == '30/10/2026 08:00 · đạt'
    assert th['bang'][1]['bao_cao_gan_nhat'] == '05/11/2026 07:30'                         # không có file kiểm: chỉ giờ
    viec = th['viec']
    assert len(viec) == 3 and all('.py' not in v['cau'] and 'python' not in v['cau'] for v in viec)           # D.66
    assert viec[0]['thon'] == 'An Đức' and viec[0]['cau'].startswith('1 hồ sơ mới chưa OCR') and 'Đơn ĐKĐĐ: 1 dòng chưa kiểm' in viec[0]['cau']
    assert th['bieu_do_ocr']['loai'] == ['Đã OCR', 'Chưa OCR'] and th['bieu_do_ra_soat']['loai'] == ['Đã kiểm', 'Loại bỏ', 'Chưa kiểm']
    ph = {p['ma']: p for p in d['phien']}
    assert ph['ocr_dang_chay']['xong_luc'].endswith(' (đang chạy)') and ph['phien_1']['loai'] == 'Bước 1'       # D.73
    assert ph['ocr_an_duc']['loai'] == 'OCR hồ sơ' and ph['ddk_an_duc']['loai'] == 'OCR đơn ĐKĐĐ'
    assert ph['ocr_an_duc']['ra_soat'] == '3/5 đã kiểm' and ph['ocr_an_duc']['bao_cao'] == '1 lần, gần nhất 30/10/2026 08:00'


def test_dia_ban_ban_giao_cot_thanh_va_canh_bao(gia, may):
    """Sổ bàn giao (14/11/2026): chưa có sổ → không có cột / thanh / dòng phụ bàn giao; có sổ → bảng theo thôn thêm Đã bàn giao, Chờ bàn
    giao, ô Báo cáo Bước 5 có dòng phụ, thanh thứ năm Bàn giao; sổ hỏng → câu cảnh báo, trang vẫn hiện."""
    from datetime import date
    import ban_giao
    d = may.get(f'{URL}/dia-ban').json()
    assert 'da_ban_giao' not in d['thon']['bang'][0] and len(d['thanh']) == 4 and d['canh_bao_ban_giao'] == ''
    so = ban_giao.duong_dan(gia)
    ban_giao.ghi_bao_cao(so, 'dot/ocr_an_duc/bao_cao/a.xlsx', {'HS0': {'phien': 'ocr_an_duc', 'thon': 'An Đức'}}, date(2026, 11, 14))
    d = may.get(f'{URL}/dia-ban').json()
    a = d['thon']['bang'][0]
    assert (a['da_ban_giao'], a['cho_ban_giao']) == (1, 1) and len(d['thon']['bang'][0]) == 13
    bc = {o['nhan']: o for o in d['o_so']}['Báo cáo Bước 5']
    assert bc['phu'] == '1 hồ sơ đã bàn giao' and 'chờ bàn giao' in bc['goi_y']
    assert len(d['thanh']) == 5 and d['thanh'][4]['chu'].startswith('Bàn giao: 1/')
    so.write_bytes(b'hong')
    d = may.get(f'{URL}/dia-ban').json()
    assert 'không đọc được' in d['canh_bao_ban_giao'] and len(d['thanh']) == 4


def test_tong_quan_moi_dia_ban(gia, may, dia_ban_tam):
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)                      # địa bàn trống
    d = may.get(f'{URL}/tong-quan').json()
    dong = {r['ma']: r for r in d['dong']}
    tp = dong['t/p']
    assert tp['ten'] == 't › p' and tp['thua_buoc1'] == '110 — 70 có chủ / 40 cần quy chủ' and tp['da_thu_gcn'] == '1/3 (33 %)'   # D.68
    assert tp['ngoai_phan_loai'] == '1 thửa, 1 đã thu GCN' and tp['dong_da_kiem'] == '5/7 (71 %)'
    trong = dong['bac_ninh/cam_ly']
    assert trong['thua_buoc1'] == '0' and trong['da_thu_gcn'] == 'chưa có sổ' and trong['cap_nhat'] == 'chưa có dữ liệu'
    assert d['loi'] == []


def test_mot_dia_ban_hong_khong_lam_vo_trang(gia, may, dia_ban_tam, monkeypatch):
    """D.52, D.54, A.6: .xlsx hỏng (BadZipFile — không thuộc OSError) ở địa bàn khác → cảnh báo riêng, địa bàn đang chọn vẫn hiện;
    địa bàn đang chọn hỏng → 422 khong_tinh_duoc kèm câu, bảng mọi địa bàn vẫn có."""
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    goc = TD.tinh

    def tinh(db, root=None):
        if db == 'bac_ninh/cam_ly':
            raise zipfile.BadZipFile('File is not a zip file')
        return goc(db, root)
    monkeypatch.setattr(TD, 'tinh', tinh)
    d = may.get(f'{URL}/tong-quan').json()
    assert [r['ma'] for r in d['dong']] == ['t/p']
    assert d['loi'] == [{'dia_ban': 'bac_ninh/cam_ly',
                         'cau': 'Không tính được tiến độ của bac_ninh/cam_ly: file không phải Excel (.xlsx) hoặc bị hỏng'}]
    assert may.get(f'{URL}/dia-ban').status_code == 200
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    r = may.get(f'{URL}/dia-ban')
    assert r.status_code == 422 and r.json()['ma'] == 'khong_tinh_duoc' and 'BadZipFile' not in r.json()['loi']
    assert may.get(f'{URL}/tong-quan').status_code == 200
    assert may.post(f'{URL}/moc').json() == {'da_chup': ['t/p']}                                    # địa bàn lỗi bỏ qua


def test_dia_ban_trong_khong_co_du_lieu_va_khong_chup_moc(may, dia_ban_tam):
    """D.26, D.53: địa bàn chưa có kết quả → co_du_lieu=false + câu; POST moc không tạo thư mục tien_do/."""
    d = may.get(f'{URL}/dia-ban').json()
    assert d == {'dia_ban': 't/p', 'ten': 't › p', 'co_du_lieu': False, 'cau': 'Địa bàn chưa có kết quả bước nào — chạy Bước 1 ở trang '
                 'Chạy bước Excel hoặc Bước 4 ở trang Chạy bước OCR rồi quay lại.'}
    r = may.post(f'{URL}/moc')
    assert r.status_code == 200 and r.json() == {'da_chup': []}
    assert not (dia_ban_tam.DATA_ROOT / 'data' / 't' / 'p' / 'tien_do').exists()


def test_theo_thoi_gian_va_moc(gia, may):
    d = may.get(f'{URL}/theo-thoi-gian').json()
    assert d['ky'] == 'tuan' and [(s['nhan'], s['cong_don_cuoi'], s['don_vi']) for s in d['su_kien']] == \
        [('Hồ sơ OCR mới', 7, 'hồ sơ'), ('Lần xuất báo cáo Bước 5', 2, 'lần')]                       # D.70: không có phan_loai
    cot = d['su_kien'][0]['cot']
    assert cot['thu_tu'][0].startswith('T') and cot['loai'] == sorted(cot['loai'], key=str.casefold)
    assert len(cot['dong']) == len(cot['thu_tu']) * len(cot['loai'])                                 # D.69: kỳ trống vẫn có
    assert d['so_moc'] == 0 and d['duong'] is None
    # GET không chụp mốc; POST chụp cho mọi địa bàn có dữ liệu
    assert not TD.doc_moc(gia)
    assert may.post(f'{URL}/moc').json() == {'da_chup': ['t/p']}
    moc = TD.doc_moc(gia)
    assert len(moc) == 1 and moc[0][1]['tong']['da_kiem'] == 4
    d = may.get(f'{URL}/theo-thoi-gian', params={'ky': 'thang'}).json()
    assert d['ky'] == 'thang' and d['so_moc'] == 1 and d['cau_mot_moc'].startswith('Mới có một mốc (')
    assert 'dòng đã kiểm 4' in d['cau_mot_moc']                                                      # D.71 / B.9: chỉ Đã kiểm
    # hai mốc → đường G + bảng tăng theo kỳ
    from datetime import date, timedelta
    (TD.thu_muc_moc(gia) / f'moc_{date.today() - timedelta(days=40):%Y-%m-%d}.json').write_text(
        '{"luc": "x", "tong": {"da_kiem": 1, "da_ocr": 2}}', encoding='utf-8')
    d = may.get(f'{URL}/theo-thoi-gian', params={'ky': 'thang'}).json()
    assert d['so_moc'] == 2 and d['duong']['chi_so'][0] == 'Dòng đã kiểm' and len(d['duong']['dong']) == 10
    assert d['chu_thich_ky'].startswith('Tăng trong tháng') and d['bang_ky'][0]['da_kiem'] == 0
    assert d['bang_ky'][-1]['da_kiem'] == 3 and [c['nhan'] for c in d['cot_ky']][0] == 'Kỳ'
    assert may.get(f'{URL}/theo-thoi-gian', params={'ky': 'nam'}).status_code == 422


def test_doc_lai_cho_so_moi_ngay_va_tinh_mot_lan(gia, may, monkeypatch):
    """D.72: ↻ (lam_moi=<lượt bấm>) cho số mới ngay; dia-ban + tong-quan + moc cùng lượt bấm chỉ tính địa bàn một lần (B.16b)."""
    assert may.get(f'{URL}/dia-ban').json()['o_so'][3]['gia_tri'] == '5/7'
    dem = []
    goc = TD.tinh
    monkeypatch.setattr(TD, 'tinh', lambda db, root=None: dem.append(db) or goc(db, root))
    assert may.get(f'{URL}/dia-ban').json()['o_so'][3]['gia_tri'] == '5/7' and dem == []          # dấu vết không đổi: nhớ
    # đổi thứ dấu vết không bắt được (giữ mtime) rồi bấm ↻
    f = gia['DOT_DIR'] / 'ocr_cho_sa' / 'ra_soat.xlsx'
    import os
    st = f.stat()
    _ra_soat(f, [TD.DA_KIEM, TD.CHUA_KIEM])
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert may.get(f'{URL}/dia-ban').json()['o_so'][3]['gia_tri'] == '5/7'
    assert may.get(f'{URL}/dia-ban', params={'lam_moi': '1'}).json()['o_so'][3]['gia_tri'] == '4/7'
    may.get(f'{URL}/tong-quan', params={'lam_moi': '1'})
    may.post(f'{URL}/moc')
    assert dem == ['t/p']


def test_che_do_kho_tu_choi_khong_cham_kho(gia, may, dv, monkeypatch, dia_ban_tam):
    """D.29, B.17: chế độ kho → mọi endpoint 409 chi_che_do_may, 0 lời gọi kho, không ghi mốc."""
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)

    def cam(*a, **k):
        raise AssertionError('không được gọi kho')
    monkeypatch.setattr(dv.kho, 'ds_dia_ban', cam)
    monkeypatch.setattr(dv.kho, 'trang_thai', cam)
    for m, u in (('get', 'dia-ban'), ('get', 'tong-quan'), ('get', 'theo-thoi-gian'), ('post', 'moc')):
        r = getattr(may, m)(f'{URL}/{u}')
        assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may' and r.json()['loi'].startswith('Trang Tiến độ chưa dùng được'), u
    assert not TD.thu_muc_moc(gia).exists()


def test_moc_ngu_canh_lech_va_khoa(gia, may, may_khac, dv, dia_ban_tam):
    """[Chung] D.31: tab cũ (ngữ cảnh lệch) → 409, không ghi mốc; thiếu header → 422; tab khác đang chụp → 423."""
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    r = may_khac.post(f'{URL}/moc')
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi' and not TD.thu_muc_moc(gia).exists()
    r = may.c.post(f'{URL}/moc', headers={'X-GTDD': '1'})
    assert r.status_code == 422 and r.json()['truong'] == 'ngu_canh' and not TD.thu_muc_moc(gia).exists()
    with dv.khoa.giu(f'tien_do:moc:{dv.root}'):
        import time
        t0 = time.monotonic()
        dv_cho = dv.khoa
        # khóa đang giữ: lệnh thứ hai chờ tối đa 60 s rồi 423 — rút ngắn chờ để test nhanh
        goc = dv_cho.giu
        dv_cho.giu = lambda ten, cau='Thao tác này đang chạy ở tab khác — chờ xong rồi làm lại.', cho=0.0: goc(ten, cau, 0.1)
        try:
            r = may.post(f'{URL}/moc')
        finally:
            dv_cho.giu = goc
        assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa' and time.monotonic() - t0 < 30
    assert not TD.thu_muc_moc(gia).exists()


def test_chua_chon_dia_ban(dia_ban_tam, may):
    dia_ban_tam.dat_dia_ban(None, root=dia_ban_tam.DATA_ROOT, root_mau=dia_ban_tam.MAU_ROOT)
    for u in ('dia-ban', 'tong-quan', 'theo-thoi-gian'):
        r = may.c.get(f'{URL}/{u}')
        assert r.status_code == 409 and r.json()['ma'] == 'chua_co_dia_ban', u                       # D.34


def test_loi_la_cua_mot_dia_ban_va_moc_la_dang(gia, may, dia_ban_tam, monkeypatch):
    """Soát #142: lỗi ngoài bộ LOI (AttributeError từ file lạ) của một địa bàn → cảnh báo riêng, không 500; mốc có "tong" sai kiểu →
    loi_moc, biểu đồ sự kiện vẫn có."""
    cfg = dia_ban_tam
    cfg.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=cfg.DATA_ROOT)
    goc = TD.tinh

    def tinh(db, root=None):
        if db == 'bac_ninh/cam_ly':
            raise AttributeError("'list' object has no attribute 'get'")
        return goc(db, root)
    monkeypatch.setattr(TD, 'tinh', tinh)
    r = may.get(f'{URL}/tong-quan')
    assert r.status_code == 200 and [l['dia_ban'] for l in r.json()['loi']] == ['bac_ninh/cam_ly']
    assert 'AttributeError' not in r.json()['loi'][0]['cau']
    tm = TD.thu_muc_moc(gia)
    tm.mkdir(parents=True, exist_ok=True)
    (tm / 'moc_2026-11-01.json').write_text('{"luc": "x", "tong": [1, 2]}', encoding='utf-8')
    d = may.get(f'{URL}/theo-thoi-gian').json()
    assert d['loi_moc'].startswith('Không đọc được mốc chụp') and d['su_kien'] and d['so_moc'] == 0


def test_lam_moi_dai_va_get_khong_ghi_gi(gia, may, dia_ban_tam):
    """Soát #142: lam_moi > 40 ký tự → 422; GET dia-ban / tong-quan / theo-thoi-gian không tạo file nào."""
    assert may.get(f'{URL}/dia-ban', params={'lam_moi': 'x' * 41}).status_code == 422
    goc = dia_ban_tam.DATA_ROOT
    truoc = sorted(str(p) for p in goc.rglob('*'))
    for u in ('dia-ban', 'tong-quan', 'theo-thoi-gian'):
        assert may.get(f'{URL}/{u}').status_code == 200, u
    assert sorted(str(p) for p in goc.rglob('*')) == truoc
