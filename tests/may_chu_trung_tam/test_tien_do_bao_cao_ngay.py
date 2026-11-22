"""Tab Báo cáo ngày của trang Tiến độ trên máy chủ trung tâm (trung_tam/routers/tien_do_bao_cao_ngay.py): nguồn đọc CSDL (NguonCsdl) phải
cho scripts/bao_cao_ngay.py ĐÚNG số của nguồn đọc file (NguonMay) trên cùng một địa bàn giả; các tuyến trả cùng khuôn với
/api/bao-cao-ngay/* của giao diện trên máy; file báo cáo nằm trong cây tệp của địa bàn; quyền xem / sửa. Dữ liệu giả, không PII."""

import io
from datetime import date, datetime, timedelta, timezone

import openpyxl
import pytest

import bao_cao_ngay as BCN
import quy_chu as QC
from core import ban_do as BD
from test_bao_cao_ngay import DON, THUA, _khung_cu, _phan_loai_gia, _ra_soat_gia, _thon_gia
from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam import tep_dia_ban as TDB
from trung_tam.kho_tep import KhoTep
from trung_tam.routers.tien_do_bao_cao_ngay import CAU_CHUA_TAO, NguonCsdl

VN = timezone(timedelta(hours=7))
THON = {'An Đức': ['1'], 'Chợ Sa': ['2'], 'Tứ Sơn': []}
# sheet tờ bản đồ thôn cũ (17/11/2026) — thứ tự khai cố ý khác thứ tự khóa JSONB: máy chủ giữ đúng thứ tự khai (migration e7a1c5d9b3f2)
THON_CU = {'An Đức': {'Triệu': ['26', '27'], 'Bưởi': []}}
BUOC_1 = [('p0', 'Cẩm Lý', THUA[:1], '2026-10-20T09:00:00'),                                      # cũ, cùng TDP với p1 — không dùng
          ('p1', 'Cẩm Lý', THUA + [('1_5', 'Đất UBND', ''), ('2_1', 'NN - Chưa có chủ', ''), ('2_2', 'Đất ở - Có chủ', 'B'),
                                   ('9_1', 'Đất khác', '')], '2026-10-27T09:00:00'),
          ('p2', 'TDP Chợ Sa', [('7_1', 'Đất ở - Chưa có chủ', ''), ('2_1', 'Đất ở - Có chủ', 'TRÙNG')], '2026-10-27T10:00:00')]
# (phiên, thôn của phiên | None, [(Mã hồ sơ, Trạng thái, C, T, U, V, W[, Z])]) — như test_so_lieu_thon_theo_to_ten_phien_va_loai_dat
RA_SOAT = [('ocr_cho_sa', 'Chợ Sa', [
    ('HS1', 'Đã kiểm', 'AB 1', '5', '6', '01', '1'), ('HS1', '', 'AB 1', '5', '6', '1', '1.0'), ('HS2', 'Đã kiểm', 'AB 2', '', '', '2', '2'),
    ('HS4', 'Chưa kiểm', 'AB 4', '', '', '1', '3'), ('HS5', 'Loại bỏ', 'AB 5', '', '', '1', '4'), ('HS6', 'Đã kiểm', 'AB 6', '8', '8', '', '', 'LUC'),
    ('HS7', 'Đã kiểm', 'AB 7', '', '', '5', '5', 'ont+CLN'), ('HS8', '', 'AB 8', '', '', '1', '99'),
    ('HS9', 'Đã kiểm', 'AB 9', '', '', '', '', 'RSX'), ('HS9', 'Đã kiểm', 'AB 9', '', '', '', '', 'RSX')]),
    ('ocr_y', None, [('HS2', '', 'AB 2', '', '', '2', '2')]),
    ('ddk_x', None, [(DON.format(1, 2), 'Đã kiểm', DON.format(1, 2), '1', '2', '', ''), (DON.format(7, 1), 'Chưa kiểm', DON.format(7, 1), '7', '1', '', ''),
                     (DON.format(9, 5), 'Đã kiểm', DON.format(9, 5), '9', '5', '', '')])]


@pytest.fixture
def tren_may(dia_ban_tam):
    """Địa bàn giả t/p trên máy (file dưới data/ tạm): thôn + tờ, ba phiên Bước 1, ba bảng rà soát, nhật ký quy chủ."""
    cfg = dia_ban_tam
    _thon_gia(cfg, list(THON), {t: ds for t, ds in THON.items() if ds}, THON_CU)
    for ma, tdp, thua, luc in BUOC_1:
        _phan_loai_gia(cfg.thu_muc_dot(ma)['PHAN_LOAI'], tdp, thua, luc=luc)
    for ma, don_vi, dong in RA_SOAT:
        _ra_soat_gia(cfg, ma, dong, don_vi=don_vi)
    QC.ghi_nhat_ky(cfg.BAN_DO_NHAT_KY, [{'Mã tờ-thửa': '1_5', 'Cột': 'Tên chủ', 'Cũ': '', 'Mới': 'TRAN B'}])
    return BCN.NguonMay('t/p')


@pytest.fixture
def db(tren_may, phien, app_thu, goc_may_chu):
    """Cùng địa bàn giả trong CSDL: thôn, Bước 1 + nhật ký quy chủ đưa lên bằng chính hàm của lệnh đẩy, phiên OCR + dòng rà soát. Máy chủ
    thử có kho tệp tạm. → DiaBan."""
    app_thu.state.kho_tep = KhoTep(goc_may_chu / 'kho_tep')
    d = M.DiaBan(ma='t/p', ten_tinh='t', ten_xa='p')
    phien.add(d)
    phien.flush()
    for i, (ten, to) in enumerate(THON.items()):
        phien.add(M.Thon(dia_ban_id=d.id, ten=ten, thu_tu=i, to_ban_do=to, thon_cu=THON_CU.get(ten, {})))
    BDT.ap_phan_loai(phien, d, [{'tdp': tdp, 'phien': ma, 'dong': BD.nap_gd1(f)} for tdp, ma, _, f in tren_may.phien_buoc1()],
                     tren_may.doc_nhat_ky())
    for ma, don_vi, dong in RA_SOAT:
        po = M.PhienOcr(dia_ban_id=d.id, ma=ma, tong_ket={'don_vi': don_vi} if don_vi else None)
        phien.add(po)
        phien.flush()
        for i, (hs, tt, *o) in enumerate(dong):
            phien.add(M.RaSoatDong(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'{hs}#{i}', ma_ho_so=hs, trang_thai=tt or 'Chưa kiểm',
                                   gia_tri={c: v for c, v in zip('CTUVWZ', o) if v}))
        # bảng khác tên của cùng phiên: không tính (máy chỉ đọc ra_soat.xlsx)
        phien.add(M.RaSoatDong(phien_ocr_id=po.id, bang='ra_soat_moi_1.xlsx', ma_dong='HSX#1', ma_ho_so='HSX', trang_thai='Đã kiểm',
                               gia_tri={'C': 'AB X', 'V': '1', 'W': '50'}))
    phien.commit()
    return d


def _ban_giao(phien, d, ma, ma_phien):
    phien.add(M.BanGiao(dia_ban_id=d.id, bao_cao=f'dot/{ma_phien}/bao_cao/a.xlsx', ma_ho_so=ma, khoa_ma=BCN.config.khoa_ma_ho_so(ma),
                        phien=ma_phien, ngay=date(2026, 11, 14)))


def test_nguon_csdl_cho_dung_so_cua_nguon_may(tren_may, db, phien):
    """Cùng địa bàn giả: thửa Bước 1, thửa trên hồ sơ, số theo thôn + loại đất và cảnh báo từ CSDL bằng đúng từ file — cả khi có sổ bàn giao."""
    import ban_giao
    ng = NguonCsdl(phien, db)
    assert ng.danh_sach_thon() == tren_may.danh_sach_thon() == list(THON) and ng.to_thon() == tren_may.to_thon()
    assert ng.thon_cu() == tren_may.thon_cu() == THON_CU and ng.quy_doi_to() is tren_may.quy_doi_to() is None
    assert ng.doc_nhat_ky()['1_5']['Tên chủ'] == 'TRAN B'
    assert ng.thua_buoc1(ng.doc_nhat_ky()) == tren_may.thua_buoc1(tren_may.doc_nhat_ky())
    assert ng.ho_so_ra_soat() == tren_may.ho_so_ra_soat() and len(ng.ho_so_ra_soat()) == 10
    assert ng.so_ban_giao() is None and tren_may.so_ban_giao() is None
    a, b = BCN.so_lieu_thon(ng, list(THON)), BCN.so_lieu_thon(tren_may, list(THON))
    assert a == b and a[0]['an đức']['thua'] == 5 and a[0]['chợ sa']['ho_so'] == 8 and len(a[1]) == 2
    # 18/11/2026: thửa trên hồ sơ tính cho thôn của phiên OCR (ocr_cho_sa) — sáu thửa chưa khớp đều về Chợ Sa, An Đức không có phiên OCR
    assert a[0]['chợ sa']['loai']['ngoai']['thu_gcn'] == 6 and a[0]['an đức']['loai']['ngoai']['thu_gcn'] == 0 and a[0]['an đức']['ho_so'] == 1
    assert a[0]['an đức']['loai']['khac_co']['tong'] == 2                                         # 1_5 UBND có tên trong nhật ký quy chủ
    assert 'giao_gcn' not in a[0]['chợ sa']['loai']['o_co']
    # quy chủ sửa ngay trên máy chủ (bảng quy_chu_sua) tính như nhật ký: 9_1 Đất khác chưa gán thôn không đổi; 1_2 đất ở giữ sheet
    phien.add(M.QuyChuSua(dia_ban_id=db.id, ma_to_thua='1_4', gia_tri={'Tên chủ': '', 'luc': {'Tên chủ': '2026-11-17 09:00:00'}}))
    phien.commit()
    assert BCN.so_lieu_thon(NguonCsdl(phien, db), ['An Đức'])[0]['an đức']['loai']['khac_co']['tong'] == 1     # 1_4 bị xóa tên → không chủ
    phien.execute(M.QuyChuSua.__table__.delete())
    # sổ bàn giao: H, I tự đếm như máy
    so = ban_giao.duong_dan(tren_may.d)
    for ma, ma_phien in (('hs2', 'ocr_cho_sa'), (DON.format(1, 2), 'ddk_x')):
        ban_giao.ghi_bao_cao(so, f'dot/{ma_phien}/bao_cao/a.xlsx', {ma: {'phien': ma_phien}}, date(2026, 11, 14))
        _ban_giao(phien, db, ma, ma_phien)
    phien.commit()
    a, b = BCN.so_lieu_thon(NguonCsdl(phien, db), list(THON)), BCN.so_lieu_thon(tren_may, list(THON))
    assert a == b and a[0]['chợ sa']['loai']['o_co']['giao_gcn'] == 1 and a[0]['an đức']['loai']['o_khong']['giao_don'] == 1


def test_tuyen_cung_khuon_voi_giao_dien_tren_may(tren_may, db, phien, may_khach, vao, may):
    """Vòng dùng của bản web: mở tab (tự tạo file) → Cập nhật hôm nay → Lưu số nhập tay → Lưu kỳ → Tải file — trả lời từng bước bằng
    đúng trả lời của giao diện trên máy làm cùng việc trên cùng địa bàn giả."""
    u = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay'
    h = vao('sua@gmail.com', quyen={db.id: 'sua'})
    tt = may_khach.get(f'{u}/trang-thai', headers=h).json()
    tm = may.get('/api/bao-cao-ngay/trang-thai').json()
    assert set(tt) == set(tm) | {'duoc_sua', 'google_sheet'} and tt['duoc_sua'] is True and tt['google_sheet'] is False   # chưa nối Drive
    assert {k: tt[k] for k in ('dia_ban', 'thon', 'loi_thon', 'co_file', 'ten_file', 'tom_tat', 'loi_tom_tat', 'chu_thon')} == \
        {k: tm[k] for k in ('dia_ban', 'thon', 'loi_thon', 'co_file', 'ten_file', 'tom_tat', 'loi_tom_tat', 'chu_thon')}
    assert tt['co_file'] is False and tt['thon'] == list(THON) and tt['tep'] == 'BAO_CAO_CONG_VIEC.xlsx' and 'data/' in tm['tep']
    assert may_khach.get(f'{u}/bao-cao', headers=h).json()['ma'] == may_khach.get(f'{u}/tai-file', headers=h).json()['ma'] == 'chua_co_file'
    # tạo file: một lần, lần sau 409 da_co như máy
    r, rm = may_khach.post(f'{u}/tao-file', headers=h), may.post('/api/bao-cao-ngay/tao-file')
    assert r.status_code == rm.status_code == 200 and r.json() == rm.json() and r.json()['cau'].startswith('Đã tạo file báo cáo theo mẫu')
    assert may_khach.post(f'{u}/tao-file', headers=h).json()['ma'] == may.post('/api/bao-cao-ngay/tao-file').json()['ma'] == 'da_co'
    a, b = may_khach.get(f'{u}/bao-cao', headers=h).json(), may.get('/api/bao-cao-ngay/bao-cao').json()
    assert a == b and a['chua_cap_nhat'] and a['ghi_chu'] == '' and len(a['bang_phu']) == 2       # hai sheet tờ thôn cũ / quy đổi tờ
    assert [d['c2'] for d in a['bang_phu'][0]['dong']] == ['Triệu', 'Bưởi', '(chưa khai)', '(chưa khai)']
    assert a['bang_phu'][1]['dong'] == [{'c0': '(chưa khai)', 'c1': '', 'c2': '', 'c3': '', 'c4': ''}]
    assert TDB.mot(phien, db.id, 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx') is not None               # file nằm trong cây tệp của địa bàn
    # ▶ Cập nhật hôm nay: máy chủ làm ngay trong yêu cầu; trên máy là một việc — chạy thẳng script
    r = may_khach.post(f'{u}/cap-nhat', headers=h)
    assert r.status_code == 200 and r.json()['cau'] == 'Đã cập nhật báo cáo: 2 thôn / TDP có số liệu.' and r.json()['bo_qua'] == ['Tứ Sơn']
    assert len(r.json()['canh_bao']) == 2
    assert BCN.chay(tren_may, tinh_lai=False, in_ra=lambda _dong: None)[0] == 0
    a, b = may_khach.get(f'{u}/bao-cao', headers=h).json(), may.get('/api/bao-cao-ngay/bao-cao').json()
    assert a == b and not a['chua_cap_nhat']
    # Tổng phân khai tự tính từ danh sách phân loại theo thôn (không nhập tay): An Đức 5 thửa tờ 1, Chợ Sa 3; tờ 9 chưa gán → ghi chú
    assert [r['tong_phan_khai'] for r in a['tong_hop']] == [5, 3, 0] and a['tong_cong']['tong_phan_khai'] == 8
    assert 'Danh sách có 9 thửa; 1 thửa ở tờ chưa gán thôn chưa tính cho thôn nào. 6 thửa trên hồ sơ đã thu chưa khớp được với danh sách' in a['ghi_chu']
    assert '2 thửa trùng thửa của danh sách nhưng ở tờ của thôn khác (có thể là số tờ xã cũ)' in a['ghi_chu']
    assert a['tong_hop'][1]['thu_gcn'] == 1 and a['tong_hop'][1]['ngoai']['thu_gcn'] == 6 and a['tong_cong']['ngoai']['thu_gcn'] == 6
    an_duc = {d['ma']: d for d in a['thon'][0]['dong']}
    assert (an_duc['o_co']['tong'], an_duc['o_co']['thu_gcn'], an_duc['o_khong']['hoan_don']) == (1, 0, 1)
    assert an_duc['o_khong']['ngay'] == datetime.now(VN).strftime('%d/%m/%Y') and a['ky'] == f"đến {datetime.now(VN):%d/%m/%Y}"
    tt, tm = may_khach.get(f'{u}/trang-thai', headers=h).json()['tom_tat'], may.get('/api/bao-cao-ngay/trang-thai').json()['tom_tat']
    assert {k: v for k, v in tt.items() if k not in ('luc', 'may', 'email')} == {k: v for k, v in tm.items() if k not in ('luc', 'may', 'email')}
    assert (tt['may'], tt['email']) == ('chủ trung tâm', 'sua@gmail.com') and tt['luc'][:10] == datetime.now(VN).strftime('%d/%m/%Y')
    assert tt['bo_qua'] == ['Tứ Sơn'] and tt['cong_thuc_loi'] == tt['khong_tinh_thu'] == []        # không tính thử bằng LibreOffice
    # 💾 Lưu số nhập tay + Lưu kỳ
    than = {'thon': 'An Đức', 'phan_khai_2026': 40, 'phan_khai_2027': None, 'ban_giao': {'o_co': {'giao_gcn': 1, 'giao_don': None}}}
    r, rm = may_khach.put(f'{u}/nhap-tay', headers=h, json=than), may.put('/api/bao-cao-ngay/nhap-tay', json=than)
    assert r.status_code == rm.status_code == 200 and r.json() == rm.json() == {'cau': 'Đã lưu số nhập tay của An Đức.'}
    r, rm = may_khach.put(f'{u}/ky-theo-doi', headers=h, json={'ky': '05/11–30/11/2026'}), may.put('/api/bao-cao-ngay/ky-theo-doi', json={'ky': '05/11–30/11/2026'})
    assert r.json() == rm.json() == {'cau': 'Đã lưu kỳ theo dõi.'}
    a, b = may_khach.get(f'{u}/bao-cao', headers=h).json(), may.get('/api/bao-cao-ngay/bao-cao').json()
    assert a == b and a['ky'] == '05/11–30/11/2026' and a['tong_hop'][0]['phan_khai_2026'] == 40      # nhập tay không cộng vào tổng
    assert a['tong_hop'][0]['tong_phan_khai'] == 5 and a['tong_hop'][0]['con'] == 4 and a['thon'][0]['dong'][0]['giao_gcn'] == 1
    # sai: thôn không có trong file, loại đất lạ, số âm — như máy
    for sai in ({**than, 'thon': 'Thôn Lạ'}, {**than, 'ban_giao': {'la': {'giao_gcn': 1}}}, {**than, 'phan_khai_2026': -1}):
        r, rm = may_khach.put(f'{u}/nhap-tay', headers=h, json=sai), may.put('/api/bao-cao-ngay/nhap-tay', json=sai)
        assert r.status_code == rm.status_code == 422 and r.json()['ma'] == rm.json()['ma'] == 'du_lieu_sai', sai
    # cập nhật lại: số nhập tay còn nguyên; sổ bàn giao có dòng → ô chưa nhập tay tự đếm
    _ban_giao(phien, db, DON.format(1, 2), 'ddk_x')
    phien.commit()
    assert may_khach.post(f'{u}/cap-nhat', headers=h).status_code == 200
    a = may_khach.get(f'{u}/bao-cao', headers=h).json()
    d = {x['ma']: x for x in a['thon'][0]['dong']}
    assert (d['o_co']['giao_gcn'], d['o_co']['giao_tu']) == (1, [False, True]) and (d['o_khong']['giao_don'], d['o_khong']['giao_tu']) == (1, [True, True])
    assert a['tong_hop'][0]['phan_khai_2026'] == 40 and a['ky'] == '05/11–30/11/2026'
    # ⬇ Tải file báo cáo: đúng file trong cây tệp, mở được, có số vừa lưu
    r = may_khach.get(f'{u}/tai-file', headers=h)
    assert r.status_code == 200 and 'BAO_CAO_CONG_VIEC.xlsx' in r.headers['content-disposition']
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == [BCN.SHEET_TONG, *THON, *BCN.SHEET_PHU]
    assert [c.value for c in wb[BCN.SHEET_LUU_Y][5]][:3] == [1, 'Thửa ở tờ chưa gán thôn', 1]       # sheet LƯU Ý: tờ 9 chưa gán thôn
    assert wb[BCN.SHEET_TONG]['C6'].value == 40 and wb[BCN.SHEET_TONG]['E6'].value == "='An Đức'!C14" and wb['An Đức']['H7'].value == 1
    assert [c.value for c in wb[BCN.SHEET_THON_CU][5]][:6] == [1, 'An Đức', '1', 'Triệu', None, '26-27']
    assert wb[BCN.SHEET_TONG]['A2'].value == 'Kỳ theo dõi: 05/11–30/11/2026' and wb['An Đức']['I8'].value == 1
    nk = [(n.hanh_dong, n.doi_tuong) for n in phien.query(M.NhatKy).filter_by(doi_tuong='bao_cao_ngay').order_by(M.NhatKy.id)]
    assert nk == [('them', 'bao_cao_ngay')] + [('sua', 'bao_cao_ngay')] * 4 + [('tai_ve', 'bao_cao_ngay')]     # mọi lần ghi, lượt tải có nhật ký


def test_quyen_va_cac_truong_hop_khong_lam_duoc(db, phien, may_khach, vao, app_thu):
    u = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay'
    ghi = (('post', 'tao-file', None), ('post', 'cap-nhat', None), ('put', 'nhap-tay', {'thon': 'An Đức'}), ('put', 'ky-theo-doi', {'ky': 'x'}))
    for pt, d, than in (('get', 'trang-thai', None), ('get', 'bao-cao', None), ('get', 'tai-file', None), *ghi):
        assert getattr(may_khach, pt)(f'{u}/{d}', **({'json': than} if than else {})).status_code == 401, d
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    # người chỉ xem: đọc được, không ghi được; chưa có file thì câu nói ai tạo được
    tt = may_khach.get(f'{u}/trang-thai', headers=xem).json()
    assert tt['duoc_sua'] is False and tt['co_file'] is False
    r = may_khach.post(f'{u}/tao-file', headers=xem)
    assert r.status_code == 403 and r.json() == {'loi': CAU_CHUA_TAO, 'ma': 'khong_du_quyen'}
    for pt, d, than in ghi[1:]:
        assert getattr(may_khach, pt)(f'{u}/{d}', headers=xem, **({'json': than} if than else {})).status_code == 403, d
    assert TDB.doc(phien, db.id, 'bao_cao_ngay/') == {}
    la = vao('la@gmail.com')
    assert may_khach.get(f'{u}/trang-thai', headers=la).status_code == 403
    assert may_khach.get('/api/v1/dia-ban/999999/bao-cao-ngay/trang-thai', headers=xem).status_code == 404
    sua = vao('sua@gmail.com', quyen={db.id: 'sua'})
    # chưa có file: lưu số nhập tay / kỳ → 404; ▶ Cập nhật hôm nay tự tạo file (như script)
    assert may_khach.put(f'{u}/nhap-tay', headers=sua, json={'thon': 'An Đức'}).json()['ma'] == 'chua_co_file'
    assert may_khach.post(f'{u}/cap-nhat', headers=sua).status_code == 200
    assert may_khach.get(f'{u}/bao-cao', headers=xem).json()['tong_hop'][1]['ngoai']['thu_gcn'] == 6     # người xem đọc được
    assert may_khach.get(f'{u}/tai-file', headers=xem).status_code == 200
    # địa bàn chưa có thôn: không tạo, không cập nhật — câu không nhắc file / lệnh
    trong = M.DiaBan(ma='t/q', ten_tinh='t', ten_xa='q')
    phien.add(trong)
    phien.commit()
    ad = vao('admin@gmail.com', 'admin')
    v = f'/api/v1/dia-ban/{trong.id}/bao-cao-ngay'
    assert may_khach.get(f'{v}/trang-thai', headers=ad).json()['thon'] == []
    r = may_khach.post(f'{v}/tao-file', headers=ad)
    assert r.status_code == 422 and r.json()['ma'] == 'chua_co_thon' and 'thon.json' not in r.json()['loi']
    r = may_khach.post(f'{v}/cap-nhat', headers=ad)
    assert r.status_code == 422 and r.json()['ma'] == 'khong_cap_nhat_duoc'
    assert r.json()['loi'] == 'Chưa có thôn / TDP nào của địa bàn — khai danh sách thôn ở trang Quản trị.'
    # có thôn mà chưa thôn nào có thửa Bước 1 hay hồ sơ: file được tạo nhưng không có gì để ghi — câu của script
    phien.add(M.Thon(dia_ban_id=trong.id, ten='Thôn Một', thu_tu=0))
    phien.commit()
    r = may_khach.post(f'{v}/cap-nhat', headers=ad)
    assert r.status_code == 422 and r.json()['loi'].startswith('Chưa thôn nào có thửa Bước 1 hay hồ sơ đã thu')
    # máy chủ chưa đặt kho tệp: lệnh ghi 503, không 500
    app_thu.state.kho_tep = None
    for pt, d, than in ghi:
        r = getattr(may_khach, pt)(f'{u}/{d}', headers=sua, **({'json': than} if than else {}))
        assert r.status_code == 503 and r.json()['ma'] == 'chua_co_kho_tep', d


def test_file_dua_len_tu_may_quan_tri(tren_may, db, phien, may_khach, vao, app_thu):
    """File báo cáo đang dùng ở máy quản trị đưa vào cây tệp của địa bàn (như `day_len --tep bao_cao_ngay`) → bản web đọc đúng số nhập tay
    đã có và ghi tiếp lên chính file đó; file hỏng → câu báo, không 500."""
    import hashlib
    tren_may.tao_bao_cao(list(THON))
    tren_may.sua(lambda wb: BCN.ghi_nhap_tay(wb, 'Chợ Sa', (12, 8), {'nn_co': (3, None)}, date(2026, 11, 10)))
    nd = tren_may.doc_bao_cao()
    sha = hashlib.sha256(nd).hexdigest()
    app_thu.state.kho_tep.nhan(sha, [nd])
    TDB.ghi(phien, db.id, [('bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', sha, len(nd))])
    phien.commit()
    u, h = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay', vao('sua@gmail.com', quyen={db.id: 'sua'})
    tt = may_khach.get(f'{u}/trang-thai', headers=h).json()
    assert tt['co_file'] and tt['sua_luc'] and tt['tom_tat'] is None
    a = may_khach.get(f'{u}/bao-cao', headers=h).json()
    assert (a['tong_hop'][1]['phan_khai_2026'], a['tong_hop'][1]['phan_khai_2027'], a['tong_hop'][1]['tong_phan_khai']) == (12, 8, 0)
    assert a['thon'][1]['dong'][2]['giao_gcn'] == 3 and a['thon'][1]['dong'][2]['ngay'] == '10/11/2026'
    assert may_khach.post(f'{u}/cap-nhat', headers=h).status_code == 200
    a = may_khach.get(f'{u}/bao-cao', headers=h).json()
    assert (a['tong_hop'][1]['phan_khai_2026'], a['tong_hop'][1]['phan_khai_2027'], a['tong_hop'][1]['tong_phan_khai']) == (12, 8, 3)
    assert a['thon'][1]['dong'][2]['giao_gcn'] == 3 and a['tong_hop'][1]['thu_gcn'] + a['tong_hop'][1]['ngoai']['thu_gcn'] == 7
    assert TDB.doc(phien, db.id, 'bao_cao_ngay/')['bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx']['phien_ban'] == 2
    # file không phải Excel
    app_thu.state.kho_tep.nhan(hashlib.sha256(b'hong').hexdigest(), [b'hong'])
    TDB.ghi(phien, db.id, [('bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', hashlib.sha256(b'hong').hexdigest(), 4)])
    phien.commit()
    r = may_khach.get(f'{u}/bao-cao', headers=h)
    assert r.status_code == 422 and r.json()['ma'] == 'file_hong' and 'BadZipFile' not in r.json()['loi']
    assert r.json()['loi'] == ('Không đọc được file báo cáo trên máy chủ (file báo cáo BAO_CAO_CONG_VIEC.xlsx hỏng hoặc rỗng (không phải file '
                               'Excel đọc được)) — báo quản trị viên.')
    assert may_khach.get(f'{u}/trang-thai', headers=h).status_code == 200
    r = may_khach.post(f'{u}/cap-nhat', headers=h)
    assert r.status_code == 422 and r.json()['ma'] == 'file_hong'
    r = may_khach.put(f'{u}/ky-theo-doi', headers=h, json={'ky': 'x'})
    assert r.status_code == 422 and r.json()['loi'].startswith('Không lưu được: file báo cáo') and 'Excel nếu đang mở' not in r.json()['loi']


def test_luot_day_gui_kem_luc_chay_buoc_1_va_khong_de_bao_cao_sua_tren_web(tren_may, db, phien, may_khach, vao, tmp_path):
    """17/11/2026: (1) lệnh đẩy gửi kèm lúc Bước 1 của từng phiên chạy (phan_loai.json 'thoi_gian') để máy chủ so với lượt chạy ở máy
    thợ; (2) file Báo cáo ngày vừa tạo / sửa bằng CHÍNH các tuyến của bản web không bị `day_len --tep bao_cao_ngay` đè — trả giu_may_chu;
    ghi_de_bao_cao_ngay thì thay và ghi mốc, lượt đẩy sau đó lại thay được."""
    import hashlib
    assert {(d['tdp'], d['phien']): d['luc'] for d in BDT.doc_may(tmp_path, 't/p')['phan_loai']} == \
        {('Cẩm Lý', 'p1'): '2026-10-27T09:00:00', ('TDP Chợ Sa', 'p2'): '2026-10-27T10:00:00'}
    u, h, admin = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay', vao('sua@gmail.com', quyen={db.id: 'sua'}), vao('admin@gmail.com', 'admin')
    kho, duong = may_khach.app.state.kho_tep, 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx'

    def day(nd, **kw):
        sha = hashlib.sha256(nd).hexdigest()
        kho.nhan(sha, [nd])
        r = may_khach.put(f'/api/v1/nhap/dia-ban/{db.id}/tep', headers=admin, json={'tep': [{'duong': duong, 'sha256': sha}], **kw})
        assert r.status_code == 200, r.text
        phien.expire_all()
        return r.json(), TDB.mot(phien, db.id, duong)[1] == sha
    assert may_khach.post(f'{u}/tao-file', headers=h).status_code == 200                    # bản web tạo file: nhật ký 'them' của người đó
    kq, da_thay = day(b'ban may quan tri')
    assert not da_thay and kq['them'] == kq['thay'] == 0
    assert kq['giu_may_chu']['tep'] == [duong] and kq['giu_may_chu']['nguoi'] == 'sua@gmail.com'
    assert may_khach.get(f'{u}/bao-cao', headers=h).status_code == 200                      # file của bản web còn nguyên, đọc được
    kq, da_thay = day(b'ban may quan tri', ghi_de_bao_cao_ngay=True)
    assert da_thay and kq['thay'] == 1 and 'giu_may_chu' not in kq
    nk = phien.query(M.NhatKy).filter_by(dia_ban_id=db.id, doi_tuong='bao_cao_ngay').order_by(M.NhatKy.id.desc()).first()
    assert nk.hanh_dong == 'day_len' and nk.sau == {'tep': [duong]}
    assert day(b'ban may quan tri 2')[1]                                                     # mốc gần nhất là lượt đẩy → thay được


def test_thon_cu_tach_va_to_chung_cho_dung_so_cua_may(dia_ban_tam, phien):
    """18/11/2026 — Vũ Xá của Cẩm Lý trên bản web ra 2.451 thửa, máy 2.965: bảng phan_loai_thua không giữ cột tờ 3 cấp của danh sách
    phân loại nên phần "thôn cũ tách" (thửa khớp thôn cũ khai ở hai thôn mới tính cho cả thôn mới khai nó KHÔNG kèm tờ) không chạy.
    Nay NguonCsdl lấy tờ 3 cấp theo sổ theo dõi (như trang Tiến độ của bản web) → cùng số với máy, kể cả tờ chung và tờ chưa gán; địa
    bàn chưa có sổ trên máy chủ thì thôn mới kia thiếu đúng phần thôn cũ tách."""
    cfg = dia_ban_tam
    to, cu = {'A': ['1', '2'], 'B': ['2', '3'], 'C': ['4']}, {'B': {'Xóm X': ['5']}, 'C': {'Xóm X': []}}
    thua = [('1_1', 'Đất ở - Có chủ', 'N A', '9'), ('2_1', 'Đất ở - Có chủ', 'N B', '9'), ('2_2', 'NN - Chưa có chủ', '', '9'),
            ('3_1', 'Đất ở - Chưa có chủ', '', '5'), ('3_2', 'Đất khác', '', '6'), ('9_1', 'Đất UBND', '', '9')]
    _thon_gia(cfg, list(to), to, cu)
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Xã', thua)
    _ra_soat_gia(cfg, 'ocr_b', [('HS1', 'Đã kiểm', 'AB 1', '', '', '2', '1'), ('HS2', '', 'AB 2', '', '', '3', '77')], don_vi='B')
    tren_may = BCN.NguonMay('t/p')
    d = M.DiaBan(ma='t/p', ten_tinh='t', ten_xa='p')
    phien.add(d)
    phien.flush()
    for i, ten in enumerate(to):
        phien.add(M.Thon(dia_ban_id=d.id, ten=ten, thu_tu=i, to_ban_do=to[ten], thon_cu=cu.get(ten, {})))
    BDT.ap_phan_loai(phien, d, [{'tdp': tdp, 'phien': ma, 'dong': BD.nap_gd1(f)} for tdp, ma, _, f in tren_may.phien_buoc1()], {})
    po = M.PhienOcr(dia_ban_id=d.id, ma='ocr_b', tong_ket={'don_vi': 'B'})
    phien.add(po)
    phien.flush()
    for i, (hs, tt, v, w) in enumerate((('HS1', 'Đã kiểm', '2', '1'), ('HS2', 'Chưa kiểm', '3', '77'))):
        phien.add(M.RaSoatDong(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'{hs}#{i}', ma_ho_so=hs, trang_thai=tt,
                               gia_tri={'C': f'AB {i + 1}', 'V': v, 'W': w}))
    phien.commit()
    may = BCN.so_lieu_thon(tren_may, list(to))
    assert [may[0][k]['thua'] for k in 'abc'] == [3, 4, 1]                                         # 3_1 khớp Xóm X của B → cả C
    # chưa có sổ theo dõi trên máy chủ: không có tờ 3 cấp → C không nhận thửa của thôn cũ tách; phần còn lại vẫn đúng
    web = BCN.so_lieu_thon(NguonCsdl(phien, d), list(to))
    assert [web[0][k]['thua'] for k in 'abc'] == [3, 4, 0] and web[0]['a'] == may[0]['a'] and web[0]['b'] == may[0]['b']
    # có sổ theo dõi (dựng từ chính file Bước 1, giữ cột tờ 3 cấp): hai nguồn cho cùng số, cùng cảnh báo, cùng thống kê
    for i, (ma, _, _, to3) in enumerate(thua):
        phien.add(M.TheoDoiThua(dia_ban_id=d.id, tab='THEO DÕI', ma_to_thua=ma, thu_tu=i, gia_tri={'Mã tờ-thửa': ma, 'Số tờ bản đồ (3 cấp)': to3}))
    phien.commit()
    tk_web, tk_may = {}, {}
    assert BCN.so_lieu_thon(NguonCsdl(phien, d), list(to), tk_web) == BCN.so_lieu_thon(tren_may, list(to), tk_may)
    assert tk_web == tk_may == {'thua': 6, 'tinh': 8, 'chung': 3, 'chua_gan': 1, 'ngoai': 1, 'to_chua_gan': {'9': 1}, 'khong_thon': 0,
                                'ly_do_chua_khop': {'thieu': 0, 'lech_thua': 1, 'lech_to': 0, 'thon_khac': 0},
                                    'don_quy_doi': 0}


def test_file_khung_cu_tren_may_chu_len_khung_moi_khi_cap_nhat(tren_may, db, phien, may_khach, vao, app_thu):
    """File báo cáo đang nằm trên máy chủ tạo theo khung trước 17/11/2026 (E = C + D, không có khối Ngoài danh sách, không có hai sheet
    tờ): ▶ Cập nhật hôm nay trên bản web đưa file về khung hiện hành — không phải tạo lại, số nhập tay (phân khai, bàn giao, kỳ) còn
    nguyên; dòng TỔNG CỘNG ghi số thửa không trùng; phần chưa khớp danh sách phân khai tách riêng."""
    import hashlib
    wb = _khung_cu(list(THON), 'p')
    BCN.ghi_nhap_tay(wb, 'Chợ Sa', (12, 8), {'nn_co': (3, None)}, date(2026, 11, 10))
    BCN.ghi_ky(wb, 'Tháng 11/2026')
    buf = io.BytesIO()
    wb.save(buf)
    sha = hashlib.sha256(buf.getvalue()).hexdigest()
    app_thu.state.kho_tep.nhan(sha, [buf.getvalue()])
    TDB.ghi(phien, db.id, [('bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', sha, len(buf.getvalue()))])
    phien.commit()
    u, h = f'/api/v1/dia-ban/{db.id}/bao-cao-ngay', vao('sua@gmail.com', quyen={db.id: 'sua'})
    a = may_khach.get(f'{u}/bao-cao', headers=h).json()                                          # đọc được file khung cũ trước khi cập nhật
    assert a['bang_phu'] == [] and a['ky'] == 'Tháng 11/2026' and a['tong_hop'][1]['phan_khai_2026'] == 12
    assert may_khach.post(f'{u}/cap-nhat', headers=h).status_code == 200
    a = may_khach.get(f'{u}/bao-cao', headers=h).json()
    assert [b['ten'] for b in a['bang_phu']] == ['Tờ bản đồ thôn cũ', 'Quy đổi tờ bản đồ', 'Lưu ý'] and a['ky'] == 'Tháng 11/2026'    # kỳ nhập tay giữ
    assert (a['tong_hop'][1]['phan_khai_2026'], a['tong_hop'][1]['phan_khai_2027'], a['thon'][1]['dong'][2]['giao_gcn']) == (12, 8, 3)
    assert [r['tong_phan_khai'] for r in a['tong_hop']] == [5, 3, 0] and a['tong_cong']['tong_phan_khai'] == 8     # 9 thửa − 1 ở tờ chưa gán
    assert a['tong_hop'][1]['ngoai']['thu_gcn'] == 6 and a['tong_cong']['con'] == 8 - 3
    w = openpyxl.load_workbook(io.BytesIO(may_khach.get(f'{u}/tai-file', headers=h).content))
    ws = w[BCN.SHEET_TONG]
    assert w.sheetnames == [BCN.SHEET_TONG, *THON, *BCN.SHEET_PHU] and ws['O3'].value == 'Chưa khớp danh sách phân khai'
    assert (ws['E7'].value, ws['N7'].value, ws['E9'].value, ws['C7'].value) == ("='Chợ Sa'!C14", "='Chợ Sa'!J14", 8, 12)
    assert (w['Chợ Sa']['B13'].value, w['Chợ Sa']['H9'].value, w['Chợ Sa']['C14'].value) == ('Chưa khớp danh sách phân khai', 3, '=SUM(C7:C13)')


def test_lich_tu_cap_nhat_luc_23_gio(db, phien, app_thu, may_khach, vao):
    """20/11/2026 — "11h tối tự động cập nhật báo cáo ngày" (trung_tam/lich_bao_cao_ngay.py): lần chạy kế tiếp là 23:00 giờ Việt Nam; một
    lượt làm như nút ▶ Cập nhật hôm nay cho mọi địa bàn đã khai thôn, tóm tắt ghi "tự động lúc 23:00", nhật ký không người; địa bàn có
    thôn mà chưa có số liệu bỏ qua, không tạo file; địa bàn chưa khai thôn không đụng tới."""
    from trung_tam import lich_bao_cao_ngay as LBC
    assert LBC.lan_toi(datetime(2026, 11, 20, 22, 59, tzinfo=VN)) == datetime(2026, 11, 20, 23, 0, tzinfo=VN)
    assert LBC.lan_toi(datetime(2026, 11, 20, 23, 0, tzinfo=VN)) == datetime(2026, 11, 21, 23, 0, tzinfo=VN)
    assert LBC.lan_toi(datetime(2026, 11, 20, 16, 30, tzinfo=timezone.utc)) == datetime(2026, 11, 21, 23, 0, tzinfo=VN)   # 23:30 giờ VN
    chua_so = M.DiaBan(ma='t/r', ten_tinh='t', ten_xa='r')
    phien.add_all([chua_so, M.DiaBan(ma='t/q', ten_tinh='t', ten_xa='q')])
    phien.flush()
    phien.add(M.Thon(dia_ban_id=chua_so.id, ten='Thôn Một', thu_tu=0, to_ban_do=['1'], thon_cu={}))
    phien.commit()
    assert LBC.chay_mot_luot(app_thu) == {db.id: 2, chua_so.id: None}
    assert TDB.mot(phien, chua_so.id, 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx') is None
    h = vao('xem@gmail.com', quyen={db.id: 'xem'})
    tt = may_khach.get(f'/api/v1/dia-ban/{db.id}/bao-cao-ngay/trang-thai', headers=h).json()['tom_tat']
    assert (tt['may'], tt['email']) == ('chủ trung tâm', 'tự động lúc 23:00') and tt['bo_qua'] == ['Tứ Sơn']
    assert not may_khach.get(f'/api/v1/dia-ban/{db.id}/bao-cao-ngay/bao-cao', headers=h).json()['chua_cap_nhat']
    nk = phien.query(M.NhatKy).filter_by(doi_tuong='bao_cao_ngay').all()
    assert len(nk) == 1 and nk[0].nguoi_dung_id is None and nk[0].sau['tu_dong'] is True and nk[0].dia_ban_id == db.id
    app_thu.state.kho_tep = None                                       # máy chủ chưa đặt kho tệp: không làm gì
    assert LBC.chay_mot_luot(app_thu) == {}
