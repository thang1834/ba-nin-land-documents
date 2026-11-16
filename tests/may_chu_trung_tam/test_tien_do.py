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
    """Địa bàn giả t/p trên máy (file dưới data/ tạm) — nguồn của giao diện trên máy."""
    return _dia_ban_gia(dia_ban_tam, dia_ban_tam.DATA_ROOT)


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
    assert set(a) == set(b) and a['dia_ban'] == b['dia_ban'] == 't/p' and a['ten'] == b['ten'] == 't › p' and a['co_du_lieu']
    # ô số: cùng giá trị / dòng phụ; hai ô tả thư mục trên máy có gợi ý riêng của máy chủ
    assert [(o['nhan'], o['gia_tri'], o['phu'], o['mau_phu']) for o in a['o_so']] == [(o['nhan'], o['gia_tri'], o['phu'], o['mau_phu']) for o in b['o_so']]
    assert [(o['nhan'], o['gia_tri']) for o in a['o_so']] == [('Thửa Bước 1', '110'), ('Hồ sơ quét', '6'), ('Đã OCR', '6'),
                                                            ('Dòng đã kiểm', '5/7'), ('Báo cáo Bước 5', '2'), ('Đã thu GCN (sổ)', '1')]
    goi_y = [(x['goi_y'], y['goi_y']) for x, y in zip(a['o_so'], b['o_so'])]
    assert [x == y for x, y in goi_y] == [True, False, False, True, True, True]
    assert all('dau_vao' not in x and '.json' not in x for x, _ in goi_y)
    assert a['thanh'] == b['thanh'] and [t['chu'] for t in a['thanh']] == ['Quy chủ: 13/40 (32 %)', 'Hồ sơ đã nộp: 2/70 (3 %)',
                                                                         'OCR hồ sơ: 6/6 (100 %)', 'Rà soát OCR: 5/7 (71 %)']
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
    assert d == {'dia_ban': 't/q', 'ten': 't › q', 'co_du_lieu': False, 'cau': d['cau']} and 'chưa có kết quả bước nào' in d['cau']
