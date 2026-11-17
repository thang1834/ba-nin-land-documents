"""Trang Tiến độ trên máy chủ trung tâm (trung_tam/routers/tien_do.py — phần số liệu của bản web): cùng một địa bàn giả, dựng một lần
bằng file dưới data/ (tests/test_tien_do._dia_ban_gia) và một lần trong CSDL, hai máy chủ phải trả CÙNG khuôn, cùng số — trừ đúng các chỗ
máy chủ trung tâm không có nguồn (giờ chạy Bước 1, tờ 3 cấp trong bảng phan_loai_thua, gợi ý tả thư mục trên máy). Đọc theo quyền địa bàn;
bảng Mọi địa bàn chỉ gồm địa bàn được cấp. Dữ liệu giả, không PII."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest

import quy_chu as QC
from core import ban_do as BD
from core import tien_do as TD
from test_tien_do import _dia_ban_gia
from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M

VN = timezone(timedelta(hours=7))
TRANG_THAI = {'ocr_an_duc': [TD.DA_KIEM, TD.DA_KIEM, TD.CHUA_KIEM, TD.LOAI_BO, TD.CHUA_KIEM], 'ocr_cho_sa': [TD.DA_KIEM, TD.DA_KIEM],
              'ddk_an_duc': [TD.CHUA_KIEM]}
SO_HO_SO = {'ocr_an_duc': 3, 'ocr_cho_sa': 2, 'ddk_an_duc': 1, 'ocr_dang_chay': 1}
# (phiên, tên báo cáo, giờ xuất, nội dung _kiem.json) — như bao_cao của _dia_ban_gia
BAO_CAO = [('ocr_an_duc', 'BaoCao_ThuThap_OCR_an_duc_30-10-2026_08h00.xlsx', datetime(2026, 10, 30, 8, tzinfo=VN),
            {'thoi_gian': '2026-10-30T08:00:00', 'dong': 2, 'kiem_cong_thuc': {'dat': True}}),
           ('ocr_cho_sa', 'BaoCao_ThuThap_OCR_cho_sa_05-11-2026_07h30.xlsx', datetime(2026, 11, 5, 7, 30, tzinfo=VN), {})]


def _json(p):
    return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else None


@pytest.fixture
def gia(dia_ban_tam):
    """Địa bàn giả t/p trên máy (file dưới data/ tạm) — nguồn của giao diện trên máy. Thêm thư mục hồ sơ quét của hồ sơ đang OCR ở Tứ
    Sơn: trên máy chủ Tứ Sơn KHÔNG có dòng ho_so_quet nào (máy quản trị OCR tại chỗ, chỉ đẩy phiên) mà vẫn phải ra cùng số."""
    dd = _dia_ban_gia(dia_ban_tam, dia_ban_tam.DATA_ROOT)
    (dd['INPUT_HO_SO'] / 'Tứ Sơn' / 'HS0').mkdir(parents=True)
    return dd


@pytest.fixture
def tren_may_chu(gia, phien):
    """Cùng địa bàn giả trong CSDL: thôn, hồ sơ quét, phiên OCR (tong_ket / manifest của chính các file giả), hồ sơ, dòng rà soát, báo
    cáo, sổ theo dõi; Bước 1 + nhật ký quy chủ đưa lên bằng chính hàm của lệnh đẩy (BD.nap_gd1 → BDT.ap_phan_loai). → DiaBan."""
    cfg = TD.config
    db = M.DiaBan(ma='t/p', ten_tinh='t', ten_xa='p')
    tep = M.Tep(sha256='0' * 64, co=1)
    phien.add_all([db, tep])
    phien.flush()
    thon = json.loads(gia['THON_PATH'].read_text(encoding='utf-8'))
    for i, ten in enumerate(thon['thon']):
        phien.add(M.Thon(dia_ban_id=db.id, ten=ten, thu_tu=i, to_ban_do=thon['to_ban_do'].get(ten, []), thon_cu=thon['thon_cu'].get(ten, {})))
    for don_vi, n in (('An Đức', 4), ('Chợ Sa', 2), ('_cu_bo', 3)):
        for i in range(n):
            phien.add(M.HoSoQuet(dia_ban_id=db.id, don_vi=don_vi, duong=f'HS{i}/HS{i} - GCN.pdf', tep_id=tep.id))
    phien.add(M.HoSoQuet(dia_ban_id=db.id, don_vi='An Đức', duong='roi.pdf', tep_id=tep.id))                  # PDF rời: không tính
    phien.add(M.HoSoQuet(dia_ban_id=db.id, don_vi='An Đức', duong='_anh_da_ghep/a.jpg', tep_id=tep.id))       # thư mục _…: không tính
    phien.add(M.HoSoQuet(dia_ban_id=db.id, loai='ddk', don_vi='An Đức', duong='don_1/a.pdf', tep_id=tep.id))  # đơn ĐKĐĐ chờ: không tính
    po = {}
    for ma, n in SO_HO_SO.items():
        td = cfg.thu_muc_dot(ma, gia['DOT_DIR'])
        po[ma] = M.PhienOcr(dia_ban_id=db.id, ma=ma, tong_ket=_json(td['TONG_KET']), manifest=_json(td['MANIFEST']))
        phien.add(po[ma])
        phien.flush()
        for i in range(n):
            phien.add(M.HoSo(phien_ocr_id=po[ma].id, ma=f'HS{i}'))
        for i, tt in enumerate(TRANG_THAI.get(ma, ())):
            phien.add(M.RaSoatDong(phien_ocr_id=po[ma].id, bang='ra_soat.xlsx', ma_dong=f'HS{i}#1', ma_ho_so=f'HS{i}', trang_thai=tt))
    # bảng rà soát khác tên của cùng phiên: không tính (máy chỉ đếm ra_soat.xlsx)
    phien.add(M.RaSoatDong(phien_ocr_id=po['ocr_an_duc'].id, bang='ra_soat_moi_1.xlsx', ma_dong='HS9#1', ma_ho_so='HS9', trang_thai=TD.DA_KIEM))
    for ma, ten, luc, kiem in BAO_CAO:
        phien.add(M.BaoCao(dia_ban_id=db.id, phien_ocr_id=po[ma].id, ten=ten, duong_dan=f'dot/{ma}/bao_cao/{ten}', tep_id=tep.id, kiem=kiem,
                           tao_luc=luc))
    so = [('THEO DÕI', '1_0', 'Đã thu GCN', '', 'HS0'), ('THEO DÕI', '1_1', 'Chưa', 'CHUACOGIAY_1', ''), ('THEO DÕI', '1_2', 'Chưa', '', ''),
          ('HỒ SƠ OCR', '1_0', 'Đã thu GCN', '', 'HS1')]
    for i, (tab, ma, thu, don, hs) in enumerate(so):
        gt = {'Mã tờ-thửa': ma, 'Đã thu GCN': thu, 'Đơn ĐKĐĐ': don, 'Hồ sơ GCN/GT': hs, 'Xã 3 cấp': 'Xã Cũ B', 'Số tờ bản đồ (3 cấp)': '99'}
        phien.add(M.TheoDoiThua(dia_ban_id=db.id, tab=tab, ma_to_thua=ma, thu_tu=i, gia_tri={k: v for k, v in gt.items() if v}))
    f1 = cfg.thu_muc_dot('phien_1', gia['DOT_DIR'])['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE
    assert BDT.ap_phan_loai(phien, db, [{'tdp': 'Cả xã', 'phien': 'phien_1', 'dong': BD.nap_gd1(f1)}],
                            QC.moi_nhat(QC.doc_nhat_ky(gia['BAN_DO_NHAT_KY'])))['so_thua'] == 110
    phien.commit()
    return db


def _doc(may_khach, h, db_id):
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/tien-do', headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_dia_ban_khop_giao_dien_tren_may(tren_may_chu, may_khach, vao, may):
    """Cùng khuôn, cùng số với GET /api/tien-do/dia-ban của giao diện trên máy đọc cùng địa bàn giả từ file."""
    a = _doc(may_khach, vao('xem@gmail.com', quyen={tren_may_chu.id: 'xem'}), tren_may_chu.id)
    b = may.get('/api/tien-do/dia-ban').json()
    assert set(a) == set(b) | {'su_kien_id'} and a['dia_ban'] == b['dia_ban'] == 't/p' and a['ten'] == b['ten'] == 't › p' and a['co_du_lieu']
    # ô số: cùng giá trị / dòng phụ; hai ô tả thư mục trên máy có gợi ý riêng của máy chủ
    assert [(o['nhan'], o['gia_tri'], o['phu'], o['mau_phu']) for o in a['o_so']] == [(o['nhan'], o['gia_tri'], o['phu'], o['mau_phu']) for o in b['o_so']]
    assert [(o['nhan'], o['gia_tri']) for o in a['o_so']] == [('Thửa Bước 1', '110'), ('Hồ sơ quét', '7'), ('Đã OCR', '6'),
                                                            ('Dòng đã kiểm', '5/7'), ('Báo cáo Bước 5', '2'), ('Đã thu GCN (sổ)', '1')]
    assert a['o_so'][2]['phu'] == 'còn 1'                                                      # An Đức: HS3 đã quét, chưa OCR
    goi_y = [(x['goi_y'], y['goi_y']) for x, y in zip(a['o_so'], b['o_so'])]
    assert [x == y for x, y in goi_y] == [True, False, False, True, True, True]
    assert all('dau_vao' not in x and '.json' not in x for x, _ in goi_y)
    assert a['thanh'] == b['thanh'] and [t['chu'] for t in a['thanh']] == ['Quy chủ: 13/40 (32 %)', 'Hồ sơ đã nộp: 2/70 (3 %)',
                                                                         'OCR hồ sơ: 6/7 (86 %)', 'Rà soát OCR: 5/7 (71 %)']
    # tab Quy chủ và phân loại: Bước 1 (bảng phan_loai_thua) phủ nhật ký quy chủ đã đẩy
    assert a['phan_loai'] == b['phan_loai'] and a['phan_loai']['bang'][4]['da_quy_chu'] == 13
    # theo thôn và tờ: giống hết trừ cột Tờ 3 cấp — phan_loai_thua không giữ tờ 3 cấp nên lấy theo dòng cùng mã của sổ theo dõi
    # (1_1, 1_2: Xã Cũ B tờ 99), cộng tờ của thôn cũ như máy
    assert set(a['theo_to']) == set(b['theo_to']) and len(a['theo_to']['bang']) == len(b['theo_to']['bang']) == 4
    for k in ('chua_gan_to', 'co_thon_cu', 'bieu_do'):
        assert a['theo_to'][k] == b['theo_to'][k], k
    for x, y in zip(a['theo_to']['bang'], b['theo_to']['bang']):
        assert {k: v for k, v in x.items() if k not in ('to_3_cap', 'thon_cu')} == {k: v for k, v in y.items() if k not in ('to_3_cap', 'thon_cu')}
        assert sorted(x['thon_cu'].split('\n')) == sorted(y['thon_cu'].split('\n'))     # cột JSONB không giữ thứ tự thôn cũ của thon.json
    assert a['theo_to']['bang'][0]['thon_cu'] == 'Bưởi\nTriệu: 26-27, 34'
    assert [r['to_3_cap'] for r in a['theo_to']['bang']] == ['26-27, 34; Cũ B: 99', '', '', '']
    assert [r['to_3_cap'] for r in b['theo_to']['bang']] == ['26-27, 34; Cũ A: 11, 13', 'Cũ A: 12', '', 'Cũ A: 14-16']
    # tab Hồ sơ OCR theo thôn: giống hết trừ giờ OCR của phiên đang chạy (máy: giờ sửa thư mục; máy chủ: lúc tạo phiên)
    ta, tb = a['thon'], b['thon']
    assert [r['thon'] for r in ta['bang']] == ['An Đức', 'Chợ Sa', 'Tứ Sơn']                     # _cu_bo không phải thôn
    assert [r['ho_so'] for r in ta['bang']] == [4, 2, 1]             # Tứ Sơn: không dòng ho_so_quet nào, hồ sơ của phiên OCR vẫn tính
    assert [{k: v for k, v in r.items() if k != 'ocr_gan_nhat'} for r in ta['bang']] == \
        [{k: v for k, v in r.items() if k != 'ocr_gan_nhat'} for r in tb['bang']]
    assert [r['ocr_gan_nhat'] for r in ta['bang']][:2] == [r['ocr_gan_nhat'] for r in tb['bang']][:2] == ['03/11/2026 09:00', '04/11/2026 09:00']
    assert ta['bang'][0]['bao_cao_gan_nhat'] == '30/10/2026 08:00 · đạt' and ta['bang'][1]['bao_cao_gan_nhat'] == '05/11/2026 07:30'
    for k in ('bieu_do_ocr', 'bieu_do_ra_soat', 'viec', 'chua_ho_so'):
        assert ta[k] == tb[k], k
    assert ta['viec'][0]['cau'].startswith('1 hồ sơ mới chưa OCR') and ta['viec'][2]['cau'].startswith('Bước 4 chưa xong')
    # các phiên: Bước 1 không có giờ chạy trên máy chủ; phiên đang chạy khác giờ như trên
    pa, pb = ({p['ma']: p for p in d['phien']} for d in (a, b))
    assert list(pa) == list(pb) == ['ddk_an_duc', 'ocr_an_duc', 'ocr_cho_sa', 'ocr_dang_chay', 'phien_1']
    for ma in pa:
        assert {k: v for k, v in pa[ma].items() if k != 'xong_luc'} == {k: v for k, v in pb[ma].items() if k != 'xong_luc'}, ma
    assert pa['phien_1']['xong_luc'] == '' and pb['phien_1']['xong_luc'] == '20/10/2026 15:00'
    assert pa['ocr_dang_chay']['xong_luc'].endswith(' (đang chạy)') and pa['ocr_an_duc']['xong_luc'] == pb['ocr_an_duc']['xong_luc']
    assert pa['ocr_an_duc']['ra_soat'] == '3/5 đã kiểm'                                           # bảng ra_soat_moi_… không tính
    assert a['bao_cao_gom'] == [] and a['canh_bao_ban_giao'] == ''


def test_ho_so_quet_hop_voi_ho_so_da_ocr(tren_may_chu, phien, may_khach, vao):
    """17/11/2026: máy quản trị OCR tại chỗ rồi chỉ đẩy phiên (bảng ho_so_quet trống) → hồ sơ quét của đơn vị = hồ sơ đã có ở phiên OCR
    hồ sơ GCN của đơn vị đó, không còn 0; có cả hai nguồn thì hợp theo mã (không phân biệt hoa / thường), không nhỏ hơn số Đã OCR;
    phiên đơn ĐKĐĐ không tính."""
    h = vao('xem@gmail.com', quyen={tren_may_chu.id: 'xem'})
    phien.execute(M.HoSoQuet.__table__.delete())
    phien.commit()
    d = _doc(may_khach, h, tren_may_chu.id)
    o = {x['nhan']: x for x in d['o_so']}
    assert (o['Hồ sơ quét']['gia_tri'], o['Đã OCR']['gia_tri'], o['Đã OCR']['phu']) == ('6', '6', '')
    assert d['thanh'][2]['chu'] == 'OCR hồ sơ: 6/6 (100 %)' and [r['ho_so'] for r in d['thon']['bang']] == [3, 2, 1]   # ddk_an_duc không cộng
    assert d['thon']['bieu_do_ocr']['thu_tu'] == ['An Đức', 'Chợ Sa', 'Tứ Sơn'] and d['thon']['chua_ho_so'] == []
    # đẩy thêm hồ sơ quét: mã trùng hồ sơ đã OCR (khác hoa / thường) không đếm hai lần, mã mới là hồ sơ chưa OCR
    tep = phien.execute(M.Tep.__table__.select()).first().id
    for ma in ('hs0', 'HS1', 'HS7'):
        phien.add(M.HoSoQuet(dia_ban_id=tren_may_chu.id, don_vi='An Đức', duong=f'{ma}/{ma} - GCN.pdf', tep_id=tep))
    # phiên có tổng kết ghi 2 hồ sơ mà chưa có dòng ho_so nào trên máy chủ: Hồ sơ quét vẫn không nhỏ hơn Đã OCR
    cho_sa = phien.execute(M.PhienOcr.__table__.select().where(M.PhienOcr.ma == 'ocr_cho_sa')).first().id
    phien.execute(M.HoSo.__table__.delete().where(M.HoSo.phien_ocr_id == cho_sa))
    phien.commit()
    d = _doc(may_khach, h, tren_may_chu.id)
    assert [(r['ho_so'], r['da_ocr']) for r in d['thon']['bang']] == [(4, 3), (2, 2), (1, 1)]
    assert d['thon']['viec'][0]['cau'].startswith('1 hồ sơ mới chưa OCR') and {x['nhan']: x for x in d['o_so']}['Đã OCR']['phu'] == 'còn 1'


def test_phien_buoc_1_co_xong_luc_tu_nhat_ky(tren_may_chu, phien, may_khach, vao):
    """17/11/2026: bảng phan_loai_thua không có cột giờ — cột Xong lúc của phiên Bước 1 lấy ở nhật ký: 'luc' lượt đẩy của máy quản trị
    gửi kèm (thoi_gian của phan_loai.json), và lúc việc Bước 1 của máy thợ báo xong (dòng tho_buoc_1; có cả hai → lúc muộn hơn)."""
    admin = vao('admin@gmail.com', 'admin')

    def xong_luc():
        return {p['ma']: p['xong_luc'] for p in _doc(may_khach, admin, tren_may_chu.id)['phien'] if p['loai'] == 'Bước 1'}
    assert xong_luc() == {'phien_1': ''}                                           # bảng ghi thẳng, chưa có dòng nhật ký nào
    dong = {'1_0': {'Mã tờ-thửa': '1_0', 'Sheet nguồn': 'Đất khác'}}
    r = may_khach.put(f'/api/v1/nhap/dia-ban/{tren_may_chu.id}/ban-do/phan-loai', headers=admin, json={'tdp': [
        {'tdp': 'Cả xã', 'phien': 'phien_1', 'luc': '2026-10-20T15:00:00', 'dong': dong},
        {'tdp': 'TDP B', 'phien': 'phien_b', 'dong': {'2_0': {'Mã tờ-thửa': '2_0', 'Sheet nguồn': 'Đất khác'}}}]})     # lệnh bản cũ: không gửi luc
    assert r.status_code == 200, r.text
    assert xong_luc() == {'phien_1': '20/10/2026 15:00', 'phien_b': ''}
    for ma, luc in (('phien_b', datetime(2026, 11, 1, 9, tzinfo=VN)), ('phien_1', datetime(2026, 10, 1, 8, tzinfo=VN))):
        phien.add(M.NhatKy(dia_ban_id=tren_may_chu.id, hanh_dong='tho_buoc_1', doi_tuong='ban_do', luc=luc,
                           sau={'phan_loai': {'so_thua': 1, 'tdp': 'x', 'phien': ma}}))
    phien.commit()
    assert xong_luc() == {'phien_1': '20/10/2026 15:00', 'phien_b': '01/11/2026 09:00'}


def test_quy_chu_sua_tren_may_chu_va_so_ban_giao(tren_may_chu, phien, may_khach, vao):
    """Quy chủ sửa ngay trên máy chủ (bảng quy_chu_sua) tính như nhật ký; có dòng sổ bàn giao → cột / thanh / dòng phụ Bàn giao."""
    h = vao('xem@gmail.com', quyen={tren_may_chu.id: 'xem'})
    d = _doc(may_khach, h, tren_may_chu.id)
    assert 'da_ban_giao' not in d['thon']['bang'][0] and len(d['thanh']) == 4
    phien.add(M.QuyChuSua(dia_ban_id=tren_may_chu.id, ma_to_thua='4_2', gia_tri={'Tên chủ': 'Chủ Giả Mới', 'luc': {'Tên chủ': '2026-11-17 09:00:00'}}))
    phien.add(M.BanGiao(dia_ban_id=tren_may_chu.id, bao_cao='dot/ocr_an_duc/bao_cao/a.xlsx', ma_ho_so='HS0', khoa_ma=TD.config.khoa_ma_ho_so('HS0'),
                        phien='ocr_an_duc', thon='An Đức', ngay=date(2026, 11, 14)))
    phien.commit()
    d = _doc(may_khach, h, tren_may_chu.id)
    assert d['thanh'][0]['chu'] == 'Quy chủ: 14/40 (35 %)' and d['phan_loai']['bang'][1]['da_quy_chu'] == 3
    an_duc = d['thon']['bang'][0]
    assert (an_duc['da_ban_giao'], an_duc['cho_ban_giao']) == (1, 1) and len(d['thanh']) == 5
    assert d['thanh'][4]['chu'].startswith('Bàn giao: 1/')
    assert {o['nhan']: o for o in d['o_so']}['Báo cáo Bước 5']['phu'] == '1 hồ sơ đã bàn giao'


def test_bao_cao_gom_ca_xa(gia, tren_may_chu, phien, may_khach, vao, may):
    """Báo cáo gom cả xã của Bước 5 trên máy chủ (bao_cao không gắn phiên) tính như thư mục bao_cao_ocr/ trên máy: cộng vào ô Báo cáo
    Bước 5, liệt kê dưới bảng Các phiên, là sự kiện "(cả xã)" của tab Theo thời gian — không tính cho thôn nào."""
    ten = 'BaoCao_ThuThap_OCR_p_06-11-2026_10h00.xlsx'
    (gia['BAO_CAO_OCR_DIR'] / 'log').mkdir(parents=True)
    (gia['BAO_CAO_OCR_DIR'] / ten).write_bytes(b'x')
    (gia['BAO_CAO_OCR_DIR'] / 'log' / f'{ten[:-5]}_kiem.json').write_text(json.dumps({'thoi_gian': '2026-11-06T10:00:00', 'dong': 4}), encoding='utf-8')
    phien.add(M.BaoCao(dia_ban_id=tren_may_chu.id, phien_ocr_id=None, cac_phien=['ocr_an_duc', 'ocr_cho_sa'], ten=ten,
                       duong_dan=f'bao_cao_ocr/{ten}', tep_id=phien.execute(M.Tep.__table__.select()).first().id,
                       kiem={'dong': 4, 'phien': ['ocr_an_duc', 'ocr_cho_sa']}, tao_luc=datetime(2026, 11, 6, 10, tzinfo=VN)))
    phien.commit()
    h = vao('xem@gmail.com', quyen={tren_may_chu.id: 'xem'})
    a, b = _doc(may_khach, h, tren_may_chu.id), may.get('/api/tien-do/dia-ban', params={'lam_moi': 'gom'}).json()
    assert a['bao_cao_gom'] == b['bao_cao_gom'] == [{'file': ten, 'luc': '06/11/2026 10:00'}]
    bc = [{o['nhan']: o for o in d['o_so']}['Báo cáo Bước 5'] for d in (a, b)]
    assert bc[0] == bc[1] and bc[0]['gia_tri'] == '3' and '2/3 thôn đã có báo cáo' in bc[0]['goi_y']
    assert [r['bao_cao_gan_nhat'] for r in a['thon']['bang']] == [r['bao_cao_gan_nhat'] for r in b['thon']['bang']]
    tg = may_khach.get(f'/api/v1/dia-ban/{tren_may_chu.id}/tien-do/theo-thoi-gian', headers=h).json()
    xuat = tg['su_kien'][1]
    assert (xuat['loai'], xuat['cong_don_cuoi']) == ('bao_cao', 3) and xuat['cot']['loai'] == ['(cả xã)', 'An Đức', 'Chợ Sa']
    assert tg['su_kien'] == may.get('/api/tien-do/theo-thoi-gian').json()['su_kien']


def test_theo_thoi_gian_va_moc_chup(gia, tren_may_chu, phien, may_khach, vao, may):
    """Tab Theo thời gian: cùng khuôn, cùng số với GET /api/tien-do/theo-thoi-gian của giao diện trên máy; mốc chụp nằm ở bảng
    tien_do_moc — GET không ghi, POST moc chụp hôm nay (cùng ngày ghi đè), một mốc → câu tóm tắt, từ hai mốc → đường + bảng tăng theo kỳ."""
    url = f'/api/v1/dia-ban/{tren_may_chu.id}/tien-do/theo-thoi-gian'
    h = vao('xem@gmail.com', quyen={tren_may_chu.id: 'xem'})
    a, b = may_khach.get(url, headers=h).json(), may.get('/api/tien-do/theo-thoi-gian').json()
    assert a == b and a['ky'] == 'tuan' and a['so_moc'] == 0 and a['duong'] is None
    assert [(s['nhan'], s['cong_don_cuoi'], s['don_vi']) for s in a['su_kien']] == [('Hồ sơ OCR mới', 7, 'hồ sơ'), ('Lần xuất báo cáo Bước 5', 2, 'lần')]
    assert a['su_kien'][0]['cot']['loai'] == ['An Đức', 'An Đức (đơn)', 'Chợ Sa', 'Tứ Sơn']
    assert phien.execute(M.TienDoMoc.__table__.select()).first() is None                            # GET không chụp mốc
    assert may_khach.post('/api/v1/tien-do/moc', headers=h).json() == {'da_chup': ['t/p']}
    assert may.post('/api/tien-do/moc').json() == {'da_chup': ['t/p']}
    moc = phien.execute(M.TienDoMoc.__table__.select()).all()
    assert len(moc) == 1 and moc[0].dia_ban_id == tren_may_chu.id and moc[0].ngay == datetime.now(VN).date()
    tren_may = TD.doc_moc(gia)[0][1]
    assert moc[0].du_lieu['tong'] == tren_may['tong'] and moc[0].du_lieu['thon'] == tren_may['thon']   # cùng nội dung với mốc của máy
    assert moc[0].du_lieu['tong']['da_kiem'] == 4 and moc[0].du_lieu['tong']['b1_da_quy_chu'] == 13
    a, b = may_khach.get(url, headers=h, params={'ky': 'thang'}).json(), may.get('/api/tien-do/theo-thoi-gian', params={'ky': 'thang'}).json()
    assert a == b and a['so_moc'] == 1 and a['cau_mot_moc'].startswith('Mới có một mốc (') and 'dòng đã kiểm 4' in a['cau_mot_moc']
    # chụp lại trong ngày: ghi đè, vẫn một dòng — số mới nhất trong ngày
    phien.execute(M.RaSoatDong.__table__.update().where(M.RaSoatDong.ma_dong == 'HS2#1', M.RaSoatDong.bang == 'ra_soat.xlsx')
                  .values(trang_thai=TD.DA_KIEM))
    phien.commit()
    assert may_khach.post('/api/v1/tien-do/moc', headers=h).json() == {'da_chup': ['t/p']}
    phien.expire_all()
    moc = phien.execute(M.TienDoMoc.__table__.select()).all()
    assert len(moc) == 1 and moc[0].du_lieu['tong']['da_kiem'] == 5
    # hai mốc → đường theo ngày + bảng tăng theo kỳ
    phien.add(M.TienDoMoc(dia_ban_id=tren_may_chu.id, ngay=datetime.now(VN).date() - timedelta(days=40),
                          du_lieu={'luc': 'x', 'tong': {'da_kiem': 1, 'da_ocr': 2}}))
    phien.commit()
    d = may_khach.get(url, headers=h, params={'ky': 'thang'}).json()
    assert d['so_moc'] == 2 and d['cau_mot_moc'] == '' and d['duong']['chi_so'][0] == 'Dòng đã kiểm' and len(d['duong']['dong']) == 10
    assert d['chu_thich_ky'].startswith('Tăng trong tháng') and d['bang_ky'][0]['da_kiem'] == 0 and d['bang_ky'][-1]['da_kiem'] == 4
    assert [c['nhan'] for c in d['cot_ky']][0] == 'Kỳ' and d['loi_moc'] == ''


def test_theo_thoi_gian_va_moc_theo_quyen(tren_may_chu, phien, may_khach, vao):
    trong = M.DiaBan(ma='t/q', ten_tinh='t', ten_xa='q')
    phien.add(trong)
    phien.commit()
    url = f'/api/v1/dia-ban/{tren_may_chu.id}/tien-do/theo-thoi-gian'
    assert may_khach.get(url).status_code == 401 and may_khach.post('/api/v1/tien-do/moc').status_code == 401
    h = vao('xem@gmail.com', quyen={tren_may_chu.id: 'xem'})
    r = may_khach.get(url, headers=h, params={'ky': 'nam'})
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai' and r.json()['truong'] == 'ky'
    assert may_khach.get(f'/api/v1/dia-ban/{trong.id}/tien-do/theo-thoi-gian', headers=h).status_code == 403
    assert may_khach.get('/api/v1/dia-ban/999999/tien-do/theo-thoi-gian', headers=h).status_code == 404
    # người chưa được cấp địa bàn nào: không chụp gì; quản trị viên: mọi địa bàn có dữ liệu — địa bàn trống không có dòng
    assert may_khach.post('/api/v1/tien-do/moc', headers=vao('la@gmail.com')).json() == {'da_chup': []}
    assert phien.execute(M.TienDoMoc.__table__.select()).first() is None
    assert may_khach.post('/api/v1/tien-do/moc', headers=vao('admin@gmail.com', 'admin')).json() == {'da_chup': ['t/p']}
    assert [m.dia_ban_id for m in phien.execute(M.TienDoMoc.__table__.select())] == [tren_may_chu.id]
    # địa bàn trống: tab vẫn trả khuôn rỗng
    d = may_khach.get(f'/api/v1/dia-ban/{trong.id}/tien-do/theo-thoi-gian', headers=vao('admin@gmail.com', 'admin')).json()
    assert d['su_kien'] == [] and d['so_moc'] == 0


def test_moi_dia_ban_chi_dia_ban_duoc_cap(tren_may_chu, phien, may_khach, vao, may):
    trong = M.DiaBan(ma='t/q', ten_tinh='t', ten_xa='q')
    phien.add(trong)
    phien.commit()
    d = may_khach.get('/api/v1/tien-do/tong-quan', headers=vao('xem@gmail.com', quyen={tren_may_chu.id: 'xem'})).json()
    assert [r['ma'] for r in d['dong']] == ['t/p'] and d['loi'] == []
    tren_may = {r['ma']: r for r in may.get('/api/tien-do/tong-quan').json()['dong']}['t/p']
    assert {k: v for k, v in d['dong'][0].items() if k != 'cap_nhat'} == {k: v for k, v in tren_may.items() if k != 'cap_nhat'}
    assert d['dong'][0]['thua_buoc1'] == '110 — 70 có chủ / 40 cần quy chủ' and d['dong'][0]['da_thu_gcn'] == '1/3 (33 %)'
    assert d['dong'][0]['cap_nhat'] != 'chưa có dữ liệu'
    # quản trị viên: mọi địa bàn; địa bàn trống vẫn có dòng
    d = may_khach.get('/api/v1/tien-do/tong-quan', headers=vao('admin@gmail.com', 'admin')).json()
    assert [r['ma'] for r in d['dong']] == ['t/p', 't/q']
    q = d['dong'][1]
    assert q['ten'] == 't › q' and q['thua_buoc1'] == '0' and q['da_thu_gcn'] == 'chưa có sổ' and q['cap_nhat'] == 'chưa có dữ liệu'
    # người chưa được cấp địa bàn nào: bảng rỗng
    assert may_khach.get('/api/v1/tien-do/tong-quan', headers=vao('la@gmail.com')).json() == {'dong': [], 'loi': []}


def test_dia_ban_trong_va_quyen(tren_may_chu, phien, may_khach, vao):
    trong = M.DiaBan(ma='t/q', ten_tinh='t', ten_xa='q')
    phien.add(trong)
    phien.commit()
    assert may_khach.get(f'/api/v1/dia-ban/{tren_may_chu.id}/tien-do').status_code == 401
    assert may_khach.get('/api/v1/tien-do/tong-quan').status_code == 401
    h = vao('xem@gmail.com', quyen={tren_may_chu.id: 'xem'})
    assert may_khach.get(f'/api/v1/dia-ban/{trong.id}/tien-do', headers=h).status_code == 403
    assert may_khach.get('/api/v1/dia-ban/999999/tien-do', headers=h).status_code == 404
    d = _doc(may_khach, vao('admin@gmail.com', 'admin'), trong.id)
    assert d == {'dia_ban': 't/q', 'ten': 't › q', 'co_du_lieu': False, 'cau': d['cau'], 'su_kien_id': d['su_kien_id']}
    assert 'chưa có kết quả bước nào' in d['cau']


def test_su_kien_id_de_trang_nghe_tiep(tren_may_chu, phien, may_khach, vao):
    """su_kien_id = sự kiện mới nhất lúc đọc: trang web nghe /su-kien từ đó, thay đổi sau lần đọc (vd quy chủ trên Bản đồ) tới đủ."""
    from trung_tam import dong_bo
    h = vao('xem@gmail.com', quyen={tren_may_chu.id: 'xem'})
    dong_bo.phat(phien, 'sua', 'quy_chu', '4_2', tren_may_chu.id, {'ma': '4_2', 'cot': ['Tên chủ']})
    phien.commit()
    d = _doc(may_khach, h, tren_may_chu.id)
    assert d['su_kien_id'] == dong_bo.id_su_kien_moi_nhat(phien) > 0
    dong_bo.phat(phien, 'sua', 'ban_giao', None, tren_may_chu.id, {'da_ban_giao': True})
    phien.commit()
    r = may_khach.get('/api/v1/su-kien', headers=h, params={'tu': d['su_kien_id'], 'mot_lan': 1})
    assert r.status_code == 200 and r.text.count('event: ') == 1 and '"doi_tuong": "ban_giao"' in r.text
