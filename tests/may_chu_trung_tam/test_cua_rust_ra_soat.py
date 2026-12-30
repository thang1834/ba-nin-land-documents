"""Tuyến của trang Rà soát OCR qua cửa Rust (rust/crates/may_chu/src/tuyen/ra_soat_dong.rs, tuyen_ghi/ra_soat.rs, tuyen_ghi/khoi_phuc.rs) trả lời
và ghi CSDL đúng như máy chủ Python: GET bảng / câu sổ nền, lưu / thêm chép / xóa dòng, ai đang làm hồ sơ nào, khôi phục từ lịch sử.

Cách so như test_cua_rust_ghi.py: chạy LẦN LƯỢT cùng chuỗi yêu cầu trên cùng CSDL thử (xóa bảng, bộ đếm về 1, gieo lại) — một lần thẳng
Python, một lần qua cửa — rồi so từng trả lời và ảnh chụp mọi bảng (nhật ký, lịch sử do trigger ghi, sự kiện, việc ghi sổ nền hẹn giờ,
khoa_lap, dang_lam). Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import re
import threading
from pathlib import Path

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import B, _anh, _cho, _dem, _dien, _gieo, _so_anh, _so_tra_loi, may, sessionmaker_  # noqa: F401 — may: fixture

GOC = Path(__file__).resolve().parents[2]
# Tuyến ghi của bảng cửa mà test này (không phải test_cua_rust_ghi.py) phải phủ
MAU_TUYEN = re.compile(r'/ra-soat-dong/|/dang-lam$|/khoi-phuc')


def _gieo_ra_soat(m):
    c = _gieo(m)
    from trung_tam import ra_soat as RS
    RS.loi()
    import config
    with sessionmaker_(m) as p:
        def them(x):
            p.add(x)
            p.flush()
            return x
        db0, db1 = c['db0'], c['db1']
        po = {k: them(M.PhienOcr(dia_ban_id=d, ma=ma, manifest=mf, tong_ket=tk)) for k, d, ma, mf, tk in (
            ('a', db0, 'ocr_alpha', {'don_vi': 'Alpha'}, {'ho_so': 3}), ('ep', db0, 'ocr_ep', None, None), ('rong', db0, 'ocr_rong', None, None),
            ('x', db1, 'ocr_x', {}, {}))}
        c.update({f'po_{k}': v.id for k, v in po.items()})
        gt1 = {'C': 'AB 123456', 'D': {'ngay': '2015-03-04'}, 'H': 'Nguyễn Văn A', 'I': '012345678901', 'J': {'ngay': '1960-01-02'}, 'K': 'Nam',
               'T': '5', 'U': '12', 'V': '5', 'W': '12', 'X': 'Thôn Alpha, Xã Cẩm Lý, Thành phố Bắc Ninh', 'Z': 'ONT', 'AA': 120.5, 'AF': 30,
               'AB': 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất'}
        may1 = {'_rel': 'Chủ trên GCN (1)', '_file_gcn': 'HS1/gcn.pdf', '_file_gt': 'HS1/gt.pdf', '_issues': 'mờ | viết tay', '_yellow': ['H', 'C', 'H'],
                '_phan_loai': 'Đất ở', '_so_trang': '2'}
        dong = [
            ('a', 'ra_soat.xlsx', 'HS1#1', 'HS1', 'Chưa kiểm', '', gt1, may1),
            ('a', 'ra_soat.xlsx', 'HS1#2', 'HS1', 'Chưa kiểm', 'xem lại', {'H': 'Trần Thị B', 'J': '1955', 'AA': 0.1}, {'_rel': 'Chủ trên GCN (2)'}),
            ('a', 'ra_soat.xlsx', 'HS1#tay1', 'HS1', 'Đã kiểm', '', {'H': 'Thêm Tay'}, {'_rel': 'Dòng người kiểm thêm tay'}),
            ('a', 'ra_soat.xlsx', 'HS2#1', 'HS2', 'Chưa kiểm', '', {'C': 'CD 000111', 'T': '7', 'U': '3', 'D': {'ngay': '1700-01-01'}},
             {'_file_gcn': 'HS2/gcn.pdf', '_khong_cot': ['AJ', 'AK', 'AL', 'AZ']}),
            ('a', 'ra_soat.xlsx', 'HS2#0', 'HS2', 'Chưa kiểm', '', {}, {'_phan_loai': 'Chưa OCR xong'}),
            ('a', 'ra_soat.xlsx', 'CHUACOGIAY_07519_1_1#1', 'CHUACOGIAY_07519_1_1', 'Chưa kiểm', '',
             {'C': 'CHUACOGIAY_07519_1_1', 'H': 'Lê Văn Đơn', 'T': '1', 'U': '1', 'V': '1', 'W': '1'}, {'_file_gcn': 'DON/don.pdf'}),
            ('a', 'ra_soat_moi.xlsx', 'HS3#1', 'HS3', 'Chưa kiểm', '', {'H': 'Bảng Mới'}, {}),
            ('ep', 'ra_soat.xlsx', 'EP#1', 'EP', 'Chưa kiểm', '', {'H': 'Ép'}, {}),
            ('ep', 'ra_soat_cu_20261101.xlsx', 'EP#1', 'EP', 'Chưa kiểm', '', {'H': 'Cũ'}, {}),
            ('x', 'ra_soat.xlsx', 'X#1', 'X', 'Chưa kiểm', '', {'H': 'Xã A'}, {}),
        ]
        for k, bang, ma_dong, ma, tt, gc, gt, mv in dong:
            bg = them(M.RaSoatDong(phien_ocr_id=po[k].id, bang=bang, ma_dong=ma_dong, ma_ho_so=ma, trang_thai=tt, ghi_chu=gc, gia_tri=gt, may=mv))
            c[re.sub(r'\W', '_', f'{k}_{bang[:12]}_{ma_dong}').lower()] = bg.id
        p.add(M.TheoDoiThua(dia_ban_id=db0, tab='THEO DÕI', ma_to_thua='5_12', thu_tu=1, gia_tri={}))
        p.add_all([
            M.Viec(dia_ban_id=db0, loai='cap_nhat_so', trang_thai='xong', phien_ocr_id=po['a'].id, khoa_trung=f'so_nen:{po["a"].id}:ra_soat.xlsx',
                   ket_qua={'tom_tat': {'thoi_gian': '2026-11-23T08:09:10', 'cap_nhat_so': {'danh_dau': 3, 'them': 1}, 'ho_so_cho': ['HS2']}}),
            M.Viec(dia_ban_id=db0, loai='cap_nhat_so', trang_thai='dang_lam', phien_ocr_id=po['a'].id, tham_so={'bang': 'ra_soat_moi.xlsx'},
                   khoa_trung=f'so_nen:{po["a"].id}:ra_soat_moi.xlsx'),
            M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='cho', khoa_trung='ocr:ocr_ep', tham_so={'ghi_de': True}),
        ])
        ng = them(M.DaLamNguon(dia_ban_id=db0, ten='Biểu 1.xlsx', sheet='Sheet1', so_dong=2))
        p.add_all([M.DaLamDong(dia_ban_id=db0, dong=5, ma='AB 123456', khoa_ma=config.dossier_code_key('AB 123456'), to_thua='5_12', chu='Nguyễn Văn A',
                               dia_chi=None),
                   M.DaLamDong(dia_ban_id=db0, dong=6, ma='EF 9', khoa_ma=config.dossier_code_key('EF 9'), to_thua='1_1', chu=None, dia_chi='Thôn Alpha')])
        assert ng.id
        p.commit()
    return c


PO, RS, DL = '/api/v1/phien-ocr', '/api/v1/ra-soat-dong', '/api/v1/dia-ban'
HS1_1, HS1_2, HS1_T, HS2_1, HS2_0 = ('{a_ra_soat_xlsx_hs1_1}', '{a_ra_soat_xlsx_hs1_2}', '{a_ra_soat_xlsx_hs1_tay1}', '{a_ra_soat_xlsx_hs2_1}',
                                    '{a_ra_soat_xlsx_hs2_0}')
DON, MOI, EP, EP_CU, XA = ('{a_ra_soat_xlsx_chuacogiay_07519_1_1_1}', '{a_ra_soat_moi__hs3_1}', '{ep_ra_soat_xlsx_ep_1}', '{ep_ra_soat_cu_2_ep_1}',
                           '{x_ra_soat_xlsx_x_1}')
GET_BANG = [B('bang', 'nv', 'GET', PO + '/{po_a}/ra-soat'), B('bang_moi', 'xem', 'GET', PO + '/{po_a}/ra-soat?bang=ra_soat_moi.xlsx'),
            B('so_nen', 'nv', 'GET', PO + '/{po_a}/so-nen'), B('so_nen_moi', 'nv', 'GET', PO + '/{po_a}/so-nen?bang=ra_soat_moi.xlsx')]

BUOC = [
    *GET_BANG,
    B('bang_khong_co_ten', 'nv', 'GET', PO + '/{po_a}/ra-soat?bang=khong.xlsx'),
    B('bang_chua_co', 'admin', 'GET', PO + '/{po_rong}/ra-soat'),
    B('bang_ep', 'admin', 'GET', PO + '/{po_ep}/ra-soat'),
    B('bang_ep_cu', 'admin', 'GET', PO + '/{po_ep}/ra-soat?bang=ra_soat_cu_20261101.xlsx'),
    B('bang_khong_quyen', 'nv2', 'GET', PO + '/{po_a}/ra-soat'),
    B('bang_khong_phien', 'admin', 'GET', PO + '/999999/ra-soat'),
    B('bang_xa_khac', 'nv', 'GET', PO + '/{po_x}/ra-soat'),
    B('so_nen_khong_bat', 'admin', 'GET', PO + '/{po_x}/so-nen'),
    # --- lưu
    B('luu_khong_doi', 'nv', 'PATCH', RS + '/' + HS1_1, json={'phien_ban': 1, 'form': {'H': 'Nguyễn Văn A', 'D': '2015-03-04', 'AA': '120.5'},
                                                              'trang_thai': 'Chưa kiểm'}),
    B('luu', 'nv', 'PATCH', RS + '/' + HS1_1, khoa='k-luu', json={
        'phien_ban': 1, 'form': {'H': ' Nguyễn  Văn B ', 'AA': '1.234,5', 'D': '2016-05-06', 'K': 'Nữ', 'Z': 'onT', 'X': '', 'J': '1961', 'AF': ''},
        'trang_thai': 'Đã kiểm', 'ghi_chu': ' xong '}),
    B('luu_lai', 'nv', 'PATCH', RS + '/' + HS1_1, khoa='k-luu', json={
        'phien_ban': 1, 'form': {'H': ' Nguyễn  Văn B ', 'AA': '1.234,5', 'D': '2016-05-06', 'K': 'Nữ', 'Z': 'onT', 'X': '', 'J': '1961', 'AF': ''},
        'trang_thai': 'Đã kiểm', 'ghi_chu': ' xong '}),
    B('luu_ban_cu', 'nv', 'PATCH', RS + '/' + HS1_1, json={'phien_ban': 1, 'form': {'H': 'Khác'}, 'trang_thai': 'Đã kiểm'}),
    B('luu_dien_tich_sai', 'nv', 'PATCH', RS + '/' + HS1_2, json={'phien_ban': 1, 'form': {'AA': 'abc', 'AF': '-3', 'H': 'x'}, 'trang_thai': 'Chưa kiểm'}),
    B('luu_trang_thai_sai', 'nv', 'PATCH', RS + '/' + HS1_2, json={'phien_ban': 1, 'trang_thai': 'Xong'}),
    B('luu_cot_la', 'nv', 'PATCH', RS + '/' + HS1_2, json={'phien_ban': 1, 'form': {'ZZ': '1', 'H': 'a'}, 'trang_thai': 'Chưa kiểm'}),
    B('luu_ngay_sai', 'nv', 'PATCH', RS + '/' + HS1_2, json={'phien_ban': 1, 'form': {'D': '2016-13-01'}, 'trang_thai': 'Chưa kiểm'}),
    B('luu_gioi_tinh_sai', 'nv', 'PATCH', RS + '/' + HS1_2, json={'phien_ban': 1, 'form': {'K': 'X'}, 'trang_thai': 'Chưa kiểm'}),
    B('luu_thieu', 'nv', 'PATCH', RS + '/' + HS1_2, json={'form': []}),
    B('luu_form_so', 'nv', 'PATCH', RS + '/' + HS1_2, 'python', json={'phien_ban': 1, 'form': {'H': 5}, 'trang_thai': 'Chưa kiểm'}),
    B('luu_khong_co', 'nv', 'PATCH', RS + '/999999', json={'phien_ban': 1, 'trang_thai': 'Chưa kiểm'}),
    B('luu_chi_xem', 'xem', 'PATCH', RS + '/' + HS1_2, json={'phien_ban': 1, 'trang_thai': 'Chưa kiểm'}),
    B('luu_xa_chi_xem', 'nv', 'PATCH', RS + '/' + XA, json={'phien_ban': 1, 'trang_thai': 'Chưa kiểm'}),
    B('luu_ep', 'nv', 'PATCH', RS + '/' + EP, khoa='k-ep', json={'phien_ban': 1, 'form': {'H': 'x'}, 'trang_thai': 'Chưa kiểm'}),
    B('luu_ep_bang_cu', 'nv', 'PATCH', RS + '/' + EP_CU, json={'phien_ban': 1, 'form': {'H': 'Cũ sửa'}, 'trang_thai': 'Chưa kiểm'}),
    B('luu_loai', 'nv', 'PATCH', RS + '/' + HS1_2, json={'phien_ban': 1, 'form': {'J': '', 'AA': ' 0,1 '}, 'trang_thai': 'Loại bỏ', 'ghi_chu': 'trùng'}),
    B('luu_dang_ghi_so', 'nv', 'PATCH', RS + '/' + MOI, json={'phien_ban': 1, 'form': {'H': 'Bảng Mới 2'}, 'trang_thai': 'Đã kiểm'}),
    B('luu_don', 'nv', 'PATCH', RS + '/' + DON, json={'phien_ban': 1, 'form': {'V': '2', 'W': '15', 'H': 'Lê Văn Đơn'}, 'trang_thai': 'Chưa kiểm'}),
    B('luu_don_thieu_to', 'nv', 'PATCH', RS + '/' + DON, json={'phien_ban': 2, 'form': {'V': '', 'W': '', 'T': '', 'U': ''}, 'trang_thai': 'Chưa kiểm'}),
    B('luu_bang_cu', 'nv', 'PATCH', RS + '/' + HS2_1, json={'phien_ban': 1, 'form': {'AJ': 'luc', 'AZ': '', 'D': ''}, 'trang_thai': 'Chưa kiểm'}),
    # --- thêm dòng chép
    B('chep', 'nv', 'POST', RS + '/' + HS1_1 + '/chep', khoa='k-chep', json={'phien_ban': 2, 'form': {'H': 'Chép'}, 'trang_thai': 'Chưa kiểm'}),
    B('chep_lai', 'nv', 'POST', RS + '/' + HS1_1 + '/chep', khoa='k-chep', json={'phien_ban': 2, 'form': {'H': 'Chép'}, 'trang_thai': 'Chưa kiểm'}),
    B('chep_khong_doi', 'nv', 'POST', RS + '/' + HS2_0 + '/chep', json={'phien_ban': 1, 'trang_thai': 'Chưa kiểm'}),
    B('chep_ban_cu', 'nv', 'POST', RS + '/' + HS1_1 + '/chep', json={'phien_ban': 1, 'form': {'H': 'Cũ'}, 'trang_thai': 'Chưa kiểm'}),
    B('chep_ban_cu_khong_doi', 'nv', 'POST', RS + '/' + HS1_1 + '/chep', json={'phien_ban': 1, 'trang_thai': 'Chưa kiểm'}),
    B('chep_don', 'nv', 'POST', RS + '/' + DON + '/chep', json={'phien_ban': 3, 'form': {'V': '3'}, 'trang_thai': 'Đã kiểm'}),
    B('chep_ep', 'nv', 'POST', RS + '/' + EP + '/chep', json={'phien_ban': 1, 'trang_thai': 'Chưa kiểm'}),
    B('chep_dien_tich_sai', 'nv', 'POST', RS + '/' + HS1_1 + '/chep', json={'phien_ban': 3, 'form': {'AA': 'x'}, 'trang_thai': 'Chưa kiểm'}),
    # --- xóa dòng
    B('xoa_may_doc_cuoi', 'nv', 'DELETE', RS + '/' + HS2_1 + '?phien_ban=2'),
    B('xoa_dong_cho', 'nv', 'DELETE', RS + '/' + HS2_0 + '?phien_ban=1'),
    B('xoa', 'nv', 'DELETE', RS + '/' + HS1_T + '?phien_ban=1', khoa='k-xoa'),
    B('xoa_lai', 'nv', 'DELETE', RS + '/' + HS1_T + '?phien_ban=1', khoa='k-xoa'),
    B('xoa_ban_cu', 'nv', 'DELETE', RS + '/' + HS1_2 + '?phien_ban=1'),
    B('xoa_may_doc', 'nv', 'DELETE', RS + '/' + HS1_2 + '?phien_ban=2'),
    B('xoa_thieu', 'nv', 'DELETE', RS + '/' + HS1_2),
    B('xoa_chu', 'nv', 'DELETE', RS + '/' + HS1_2 + '?phien_ban=x', 'python'),
    B('xoa_khong_co', 'nv', 'DELETE', RS + '/999999?phien_ban=1'),
    B('xoa_ep', 'nv', 'DELETE', RS + '/' + EP + '?phien_ban=1'),
    # --- ai đang làm hồ sơ nào
    B('dang_lam', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't1', 'phien_ocr_id': '{po_a}', 'bang': 'ra_soat.xlsx', 'ma_ho_so': 'HS1',
                                                            'ma_dong': 'HS1#1'}),
    B('dang_lam_admin', 'admin', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't2', 'phien_ocr_id': '{po_a}', 'ma_ho_so': 'HS2'}),
    B('dang_lam_xem', 'xem', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't9', 'phien_ocr_id': '{po_a}', 'ma_ho_so': 'HS1', 'ma_dong': 'HS1#2'}),
    B('dang_lam_doi', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't1', 'phien_ocr_id': '{po_a}', 'bang': 'ra_soat.xlsx', 'ma_ho_so': 'HS2'}),
    B('dang_lam_khong_ho_so', 'admin', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't2', 'phien_ocr_id': '{po_a}'}),
    B('dang_lam_phien_khac', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't1', 'phien_ocr_id': '{po_x}', 'ma_ho_so': 'X'}),
    B('dang_lam_khong_phien', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't1', 'phien_ocr_id': 999999, 'ma_ho_so': 'X'}),
    B('dang_lam_tab_dai', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't' * 65, 'bang': 'b' * 201}),
    B('dang_lam_thieu', 'nv', 'PUT', DL + '/{db0}/dang-lam', json={'phien_ocr_id': None}),
    B('dang_lam_khong_db', 'nv', 'PUT', DL + '/999999/dang-lam', json={'tab': 't1'}),
    B('dang_lam_khong_quyen', 'nv2', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't1'}),
    B('dang_lam_so_chu', 'nv', 'PUT', DL + '/{db0}/dang-lam', 'python', json={'tab': 't1', 'phien_ocr_id': '5'}),
    B('roi', 'nv', 'DELETE', DL + '/{db0}/dang-lam?tab=t1'),
    B('roi_thieu', 'nv', 'DELETE', DL + '/{db0}/dang-lam'),
    B('roi_rong', 'nv', 'DELETE', DL + '/{db0}/dang-lam?tab=&tab='),
    B('roi_khong_quyen', 'nv2', 'DELETE', DL + '/999999/dang-lam?tab=x&tab=t1'),
    # 28/11/2026: rời trang cũng kiểm địa bàn + quyền xem như PUT — người ngoài địa bàn 403 (khuôn tab sai vẫn 422 trước), người chỉ xem 204
    B('roi_dia_ban_khac', 'nv2', 'DELETE', DL + '/{db0}/dang-lam?tab=t1'),
    B('roi_dia_ban_khac_thieu_tab', 'nv2', 'DELETE', DL + '/{db0}/dang-lam'),
    B('roi_xem', 'xem', 'DELETE', DL + '/{db0}/dang-lam?tab=t9'),
    B('dang_lam_sau', 'admin', 'PUT', DL + '/{db0}/dang-lam', json={'tab': 't3'}),
    # --- bảng sau mọi lần ghi
    *[{**b, 'ten': b['ten'] + '_sau'} for b in GET_BANG],
]


def SQL(ten, cau):
    """Bước lấy một id từ CSDL giữa chuỗi (id lịch sử do trigger ghi) → ngữ cảnh[ten]; không gửi yêu cầu nào."""
    return {'ten': ten, 'sql': cau}


def _chay(m, kh, buoc):
    c = _gieo_ra_soat(m)
    ra = []
    for b in buoc:
        if 'sql' in b:
            c[b['ten']] = _dem(m, _dien(b['sql'], c))
            ra.append(None)
            continue
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw))
    return ra, _anh(m)


def _so_chuoi(may, buoc, che_bam=False):
    """che_bam: thân có mã lượt lịch sử (uuid mỗi yêu cầu, khác giữa hai lần chạy) — băm thân của khoa_lap khác nhau là đúng, không so."""
    ra_py, anh_py = _chay(may, may.py, buoc)
    ra_rs, anh_rs = _chay(may, may.rs, buoc)
    for anh in (anh_py, anh_rs) if che_bam else ():
        for d in anh['khoa_lap']:
            d['bam_than'] = 'CHE'
    lech = []
    for b, a, r in zip(buoc, ra_py, ra_rs):
        if 'sql' in b:
            continue
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    return ra_rs


def test_ra_soat_trung_ban_python(may):
    ra = _so_chuoi(may, BUOC)
    ma = {r.status_code for r in ra}
    assert {200, 201, 204, 403, 404, 409, 422, 423} <= ma, ma
    phat_lai = [b['ten'] for b, r in zip(BUOC, ra) if r.headers.get('idempotent-replayed') == 'true']
    # xóa xong rồi gửi lại cùng khóa: 404 — bản Python tìm dòng (_dong) TRƯỚC lap_lai, bản Rust giữ đúng thứ tự đó
    assert phat_lai == ['luu_lai', 'chep_lai'] and ra[[b['ten'] for b in BUOC].index('xoa_lai')].status_code == 404, phat_lai
    ma_roi = {b['ten']: r.status_code for b, r in zip(BUOC, ra) if b['ten'].startswith('roi')}
    assert ma_roi == {'roi': 204, 'roi_thieu': 422, 'roi_rong': 422, 'roi_khong_quyen': 404, 'roi_dia_ban_khac': 403,
                      'roi_dia_ban_khac_thieu_tab': 422, 'roi_xem': 204}, ma_roi
    # câu sổ nền đủ các trạng thái: kết quả lần ghi trước, chờ (việc vừa hẹn), đang ghi
    cau = {b['ten']: r.json().get('so_nen') for b, r in zip(BUOC, ra) if b['pt'] == 'PATCH' and r.status_code == 200}
    assert cau['luu_khong_doi'].startswith('Sổ theo dõi 08:09: 3 thửa') and 'ghi sau 60 giây' in cau['luu'] and cau['luu_dang_ghi_so'].endswith('đang ghi…')
    with may.engine.connect() as kn:
        assert kn.execute(text("SELECT tham_so -> 'lai' FROM viec WHERE loai = 'cap_nhat_so' AND trang_thai = 'dang_lam'")).scalar() is True


def test_moi_tuyen_ra_soat_cua_bang_deu_duoc_lam():
    """Mọi tuyến ghi của trang Rà soát trong bảng của cửa đều có bước ở test này và bản Rust làm thành công ít nhất một lần."""
    tep = (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')
    bang = {(pt, d) for pt, d in re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', tep) if MAU_TUYEN.search(d)}
    co = {(b['pt'], re.sub(r'\{\w+\}|(?<=/)\d+(?=/|$)', '{id}', b['duong'].split('?')[0])) for b in BUOC + BUOC_KHOI_PHUC
          if b.get('mong') == 'rust'}
    assert bang <= co, bang - co


# ------------------------------------------------------------------------------------------------------------ khôi phục (lịch sử)
KP, KPD, KPL = RS + '/' + HS1_1 + '/khoi-phuc', PO + '/{po_a}/khoi-phuc-dong', PO + '/{po_a}/khoi-phuc-luot'
LS = "SELECT max(id) FROM lich_su WHERE viec = '{viec}' AND ma = '{ma}'"
BUOC_KHOI_PHUC = [
    B('luu_1', 'nv', 'PATCH', RS + '/' + HS1_1, json={'phien_ban': 1, 'form': {'H': 'Sửa 1', 'AA': '99', 'X': ''}, 'trang_thai': 'Đã kiểm'}),
    SQL('ls1', LS.format(viec='sua', ma='HS1#1')),
    B('luu_2', 'nv', 'PATCH', RS + '/' + HS1_1, json={'phien_ban': 2, 'form': {'H': 'Sửa 2'}, 'trang_thai': 'Đã kiểm'}),
    SQL('ls2', LS.format(viec='sua', ma='HS1#1')),
    B('kp_da_sua_tiep', 'nv', 'POST', KP, json={'phien_ban': 3, 'lich_su_id': '{ls1}'}),
    B('kp_mot_o', 'nv', 'POST', KP, json={'phien_ban': 3, 'lich_su_id': '{ls1}', 'o': ['AA']}),
    B('kp_dong_y', 'nv', 'POST', KP, khoa='k-kp', json={'phien_ban': 4, 'lich_su_id': '{ls1}', 'dong_y': True}),
    B('kp_dong_y_lai', 'nv', 'POST', KP, khoa='k-kp', json={'phien_ban': 4, 'lich_su_id': '{ls1}', 'dong_y': True}),
    B('kp_khong_doi', 'nv', 'POST', KP, json={'phien_ban': 5, 'lich_su_id': '{ls1}', 'o': ['AA']}),
    B('kp_o_la', 'nv', 'POST', KP, json={'phien_ban': 5, 'lich_su_id': '{ls1}', 'o': ['ZZ']}),
    B('kp_o_qua_nhieu', 'nv', 'POST', KP, json={'phien_ban': 5, 'lich_su_id': '{ls1}', 'o': ['H'] * 101}),
    B('kp_khong_co_lan', 'nv', 'POST', KP, json={'phien_ban': 5, 'lich_su_id': 999999}),
    B('kp_lan_cua_dong_khac', 'nv', 'POST', RS + '/' + HS1_2 + '/khoi-phuc', json={'phien_ban': 1, 'lich_su_id': '{ls1}'}),
    B('kp_ban_cu', 'nv', 'POST', KP, json={'phien_ban': 1, 'lich_su_id': '{ls2}'}),
    B('kp_thieu', 'nv', 'POST', KP, json={'o': 'H', 'dong_y': None}),
    B('kp_chi_xem', 'xem', 'POST', KP, json={'phien_ban': 5, 'lich_su_id': '{ls2}'}),
    B('luu_don', 'nv', 'PATCH', RS + '/' + DON, json={'phien_ban': 1, 'form': {'V': '2', 'W': '15'}, 'trang_thai': 'Chưa kiểm'}),
    SQL('ls_don', LS.format(viec='sua', ma='CHUACOGIAY_07519_1_1#1')),
    B('kp_don', 'nv', 'POST', RS + '/' + DON + '/khoi-phuc', json={'phien_ban': 2, 'lich_su_id': '{ls_don}'}),
    B('luu_bang_cu', 'nv', 'PATCH', RS + '/' + HS2_1, json={'phien_ban': 1, 'form': {'AJ': 'LUC', 'AK': '5'}, 'trang_thai': 'Loại bỏ'}),
    SQL('ls_cu', LS.format(viec='sua', ma='HS2#1')),
    B('kp_bang_cu', 'nv', 'POST', RS + '/' + HS2_1 + '/khoi-phuc', json={'phien_ban': 2, 'lich_su_id': '{ls_cu}', 'o': ['AJ', 'trang_thai']}),
    B('xoa_tay', 'nv', 'DELETE', RS + '/' + HS1_T + '?phien_ban=1'),
    SQL('ls_xoa', LS.format(viec='xoa', ma='HS1#tay1')),
    B('kpd', 'nv', 'POST', KPD, khoa='k-kpd', json={'lich_su_id': '{ls_xoa}'}),
    B('kpd_lai', 'nv', 'POST', KPD, khoa='k-kpd', json={'lich_su_id': '{ls_xoa}'}),
    B('kpd_da_co', 'nv', 'POST', KPD, json={'lich_su_id': '{ls_xoa}'}),
    B('kpd_khong_phai_xoa', 'nv', 'POST', KPD, json={'lich_su_id': '{ls1}'}),
    B('kpd_phien_khac', 'admin', 'POST', PO + '/{po_ep}/khoi-phuc-dong', json={'lich_su_id': '{ls_xoa}'}),
    B('kpd_chi_xem', 'xem', 'POST', KPD, json={'lich_su_id': '{ls_xoa}'}),
    B('kpd_khong_phien', 'nv', 'POST', PO + '/999999/khoi-phuc-dong', json={'lich_su_id': '{ls_xoa}'}),
    B('kpd_thieu', 'nv', 'POST', KPD, json={}),
    # khôi phục cả lượt: lượt thêm chép (sửa dòng gốc + thêm dòng), lượt xóa của dòng đã thêm lại, lượt xóa rồi thêm lại
    B('chep_luot', 'nv', 'POST', RS + '/' + HS1_2 + '/chep', json={'phien_ban': 1, 'form': {'H': 'Chép Lượt', 'K': 'Nam'}, 'trang_thai': 'Đã kiểm'}),
    SQL('luot_chep', "SELECT luot FROM lich_su WHERE ma = 'HS1#2' ORDER BY id DESC LIMIT 1"),
    B('luu_sau_chep', 'nv', 'PATCH', RS + '/' + HS1_2, json={'phien_ban': 2, 'form': {'K': 'Nữ'}, 'trang_thai': 'Đã kiểm'}),
    B('kpl', 'nv', 'POST', KPL, khoa='k-kpl', json={'luot': '{luot_chep}'}),
    B('kpl_lai', 'nv', 'POST', KPL, khoa='k-kpl', json={'luot': '{luot_chep}'}),
    B('kpl_lan_hai', 'nv', 'POST', KPL, json={'luot': '{luot_chep}'}),
    SQL('luot_xoa', "SELECT luot FROM lich_su WHERE viec = 'xoa' AND ma = 'HS1#tay1' ORDER BY id DESC LIMIT 1"),
    B('kpl_dong_da_co', 'nv', 'POST', KPL, json={'luot': '{luot_xoa}'}),
    SQL('id_tay1', "SELECT id FROM ra_soat_dong WHERE ma_dong = 'HS1#tay1'"),
    B('xoa_tay_lai', 'nv', 'DELETE', RS + '/{id_tay1}?phien_ban=1'),
    SQL('luot_xoa2', "SELECT luot FROM lich_su WHERE viec = 'xoa' AND ma = 'HS1#tay1' ORDER BY id DESC LIMIT 1"),
    B('kpl_them_lai', 'nv', 'POST', KPL, json={'luot': '{luot_xoa2}'}),
    B('kpl_khong_co', 'nv', 'POST', KPL, json={'luot': 'khong-co'}),
    B('kpl_rong', 'nv', 'POST', KPL, json={'luot': ''}),
    B('kpl_chi_xem', 'xem', 'POST', KPL, json={'luot': '{luot_chep}'}),
    B('kpl_khong_phien', 'nv', 'POST', PO + '/999999/khoi-phuc-luot', json={'luot': '{luot_chep}'}),
    *[{**b, 'ten': b['ten'] + '_sau'} for b in GET_BANG],
]


def test_khoi_phuc_trung_ban_python(may):
    ra = _so_chuoi(may, BUOC_KHOI_PHUC, che_bam=True)
    phat_lai = [b['ten'] for b, r in zip(BUOC_KHOI_PHUC, ra) if r is not None and r.headers.get('idempotent-replayed') == 'true']
    assert phat_lai == ['kp_dong_y_lai', 'kpd_lai', 'kpl_lai'], phat_lai
    tb = {b['ten']: r.json().get('thong_bao') for b, r in zip(BUOC_KHOI_PHUC, ra) if r is not None and r.status_code == 200}
    assert 'thêm lại 1 dòng' in tb['kpl_them_lai'] and '1 dòng lượt đó thêm vẫn để lại' in tb['kpl'], tb
    assert '1 ô đã được sửa tiếp' in tb['kpl'] and '1 dòng bỏ qua' in tb['kpl_dong_da_co'], tb
    ma = {b['ten']: r.status_code for b, r in zip(BUOC_KHOI_PHUC, ra) if r is not None}
    assert (ma['kp_da_sua_tiep'], ma['kp_mot_o'], ma['kp_ban_cu'], ma['kpd'], ma['kpd_da_co']) == (409, 200, 409, 201, 409), ma
    with may.engine.connect() as kn:
        assert kn.execute(text("SELECT count(*) FROM lich_su WHERE nguon = 'khoi_phuc'")).scalar() >= 5


# ------------------------------------------------------------------------------------------------------------ cùng lúc
@pytest.mark.parametrize('dau, sau', [('rs', 'rs'), ('py', 'rs'), ('rs', 'py')])
def test_hai_nguoi_chep_cung_ho_so_khong_trung_ma(may, dau, sau):
    """Thêm dòng chép giữ khóa cả hồ sơ: hai lần thêm cùng lúc (Python / cửa xen kẽ) ra #tay2 và #tay3, không trùng, không 500."""
    c = _gieo_ra_soat(may)
    id_ = c['a_ra_soat_xlsx_hs1_1']
    kq = {}
    with may.engine.connect() as giu:
        gd = giu.begin()
        giu.execute(text('SELECT id FROM ra_soat_dong WHERE id = :i FOR UPDATE'), {'i': c['a_ra_soat_xlsx_hs1_2']})
        luong = [threading.Thread(target=lambda i=i, kh=kh: kq.__setitem__(i, kh.post(
            f'{RS}/{id_}/chep', headers=c['h']['nv'], json={'phien_ban': 1, 'trang_thai': 'Chưa kiểm'})))
            for i, kh in enumerate((getattr(may, dau), getattr(may, sau)))]
        cho = "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database()"
        try:
            luong[0].start()
            _cho(may, cho, 1)
            luong[1].start()
            _cho(may, cho, 2)
        finally:
            gd.rollback()
        for t in luong:
            t.join(30)
    assert sorted(r.status_code for r in kq.values()) == [201, 201], [r.text[:300] for r in kq.values()]
    assert sorted(r.json()['dong_moi']['_id'] for r in kq.values()) == ['HS1#tay2', 'HS1#tay3']
    assert _dem(may, "SELECT count(*) FROM ra_soat_dong WHERE ma_ho_so = 'HS1'") == 5
