"""Bảng "Đối chiếu chủ" của trang Nhập đơn (14/11/2026 — core/doi_chieu_chu.py, routers/nhap_don_doi_chieu.py): họ tên trên đơn đã lưu
khác cột Thông tin chủ của danh sách phân loại Bước 1 → bảng (khác cách viết / chứa nhau / khác người / nhiều đơn cùng thửa), Dùng tên
trên đơn (nhật ký quy chủ), Giữ nguyên; lưu đơn báo số thửa lệch. Chỉ dữ liệu giả."""

import openpyxl
import pytest

from core import doi_chieu_chu as DC
from test_api_nhap_don import URL, _don, _du_anh, _khong_goi_may_chu_tiep_nhan_that, co_thon, du_luu, pdf_gia  # noqa: F401

DC_URL = f'{URL}/doi-chieu-chu'


@pytest.mark.parametrize('a, b, kieu', [
    ('nguyễn văn hoà', 'NGUYỄN VĂN HÒA', None),                 # hoa / thường, chỗ đặt dấu thanh
    ('Ông  Nguyễn Văn Thuỳ', 'nguyễn văn thùy', None),          # tiền tố Ông, khoảng trắng
    ('Nguyen Van Hoa', 'Nguyễn Văn Hòa', 'khac_cach_viet'),
    ('Nguyễn Văn Hỏa', 'Nguyễn Văn Hòa', 'khac_cach_viet'),
    ('Nguyễn Văn A', 'Nguyễn Văn A và Trần Thị B', 'chua_nhau'),
    ('Trần Thị B', 'Nguyễn Văn A, Trần Thị B', 'chua_nhau'),
    ('Nguyễn Văn An', 'Nguyễn Văn Anh', 'khac_nguoi'),          # không chứa theo từng chữ
    ('Lê Văn C', 'Nguyễn Văn A', 'khac_nguoi'),
    ('Ba Văn X', 'Văn X', 'chua_nhau'),                         # "Ba" không phải tiền tố bỏ được
])
def test_kieu_lech(a, b, kieu):
    assert DC.kieu_lech(a, b) == kieu


def _phan_loai(cfg, thua):
    """PHAN_LOAI_DAT.xlsx giả với cột Thông tin chủ: thua = [(Mã tờ-thửa, sheet, Thông tin chủ)]."""
    from core import ban_do as BD
    from test_bao_cao_ngay import _phan_loai_gia
    pl = _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', [(m, s, '') for m, s, _ in thua])
    chu = {m: c for m, _, c in thua}
    wb = openpyxl.load_workbook(pl)
    for ws in wb.worksheets:
        for hang in ws.iter_rows(min_row=3):
            hang[BD.GD1_COT.index('Thông tin chủ')].value = chu.get(hang[0].value) or None
    wb.save(pl)
    return pl


def _luu(may, ho_ten, *thua):
    p = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    don = _don('nnN', cac_thua=[{'to': t.split('_')[0], 'thua': t.split('_')[1]} for t in thua], ho_ten=ho_ten)
    r = may.post(f'{URL}/luu-ho-so', json={**don, 'don_id': p, 'thon': 'An Đức'})
    assert r.status_code == 200, r.json()
    return r.json()


def test_bang_doi_chieu_dung_ten_giu_nguyen(du_luu, may, pdf_gia, monkeypatch):
    import quy_chu as QC
    xep = []
    monkeypatch.setattr(QC, 'xep_ghi', lambda *a: xep.append(a))                       # không chạy luồng ghi nền
    assert may.get(DC_URL).status_code == 422                                           # chưa có Bước 1
    _phan_loai(du_luu, [('9_5', 'NN - Có chủ', 'Nguyễn Văn Hòa'), ('9_6', 'Đất ở - Có chủ', 'NGUYEN VAN A'),
                        ('9_7', 'Đất khác', 'Trần Văn X và Lê Thị Y'), ('9_8', 'Đất khác', 'Phạm Văn Z'), ('9_9', 'NN - Có chủ', ''),
                        ('9_10', 'NN - Có chủ', 'Hoàng Văn R')])
    assert _luu(may, 'nguyễn văn hoà', '9_5', '9_9')['lech_chu'] == 0                   # cùng tên sau chuẩn hóa; ô trống không tính
    assert _luu(may, 'Nguyễn Văn A', '9_6')['lech_chu'] == 1
    _luu(may, 'Trần Văn X', '9_7')
    _luu(may, 'Lê Văn Q', '9_8')
    assert _luu(may, 'Hoàng Văn R', '9_10', '9_8')['lech_chu'] == 1                     # 9_10 khớp, 9_8 lệch
    d = may.get(DC_URL).json()
    dong = {(x['ma_thua'], x['ten_don']): x for x in d['dong']}
    assert {k: v['kieu'] for k, v in dong.items()} == {('9_6', 'Nguyễn Văn A'): 'khac_cach_viet', ('9_7', 'Trần Văn X'): 'chua_nhau',
                                                    ('9_8', 'Lê Văn Q'): 'nhieu_don', ('9_8', 'Hoàng Văn R'): 'nhieu_don'}
    x = dong[('9_6', 'Nguyễn Văn A')]
    assert (x['chu_hien'], x['sheet'], x['tdp'], x['to'], x['thua'], x['nhan_kieu']) == ('NGUYEN VAN A', 'Đất ở - Có chủ', 'Bích Động', '9', '6',
                                                                                     'Khác cách viết')
    assert dong[('9_8', 'Lê Văn Q')]['ten_khac'] == ['Hoàng Văn R'] and d['dem']['nhieu_don'] == 2 and d['da_giu'] == 0
    # Giữ nguyên: dòng 9_7 không hiện lại
    r = may.post(f'{DC_URL}/giu-nguyen', json={'ids': [dong[('9_7', 'Trần Văn X')]['id'], 'khong|co']}).json()
    assert r == {'so_dong': 1, 'bo_qua': 1}
    d = may.get(DC_URL).json()
    assert d['da_giu'] == 1 and ('9_7', 'Trần Văn X') not in {(x['ma_thua'], x['ten_don']) for x in d['dong']}
    # hai tên khác nhau cho một thửa cùng lúc → 422, chưa ghi gì
    r = may.post(f'{DC_URL}/dung-ten-don', json={'ids': [dong[('9_8', 'Lê Văn Q')]['id'], dong[('9_8', 'Hoàng Văn R')]['id']]})
    assert r.status_code == 422 and not du_luu.BAN_DO_NHAT_KY.exists()
    # nhật ký đang mở trong Excel → 423
    ghi_that = QC.ghi_nhat_ky
    monkeypatch.setattr(QC, 'ghi_nhat_ky', lambda *a: (_ for _ in ()).throw(PermissionError(13, 'mở')))
    r = may.post(f'{DC_URL}/dung-ten-don', json={'ids': [x['id']]})
    assert r.status_code == 423 and 'đang mở trong Excel' in r.json()['loi']
    monkeypatch.setattr(QC, 'ghi_nhat_ky', ghi_that)
    r = may.post(f'{DC_URL}/dung-ten-don', json={'ids': [x['id'], dong[('9_8', 'Lê Văn Q')]['id']]}).json()
    assert r == {'so_thua': 2, 'bo_qua': 0}
    nk = [(n['Mã tờ-thửa'], n['Cột'], n['Cũ'], n['Mới'], n['Sheet'], n['Phiên']) for n in QC.doc_nhat_ky(du_luu.BAN_DO_NHAT_KY)]
    assert ('9_6', 'Thông tin chủ', 'NGUYEN VAN A', 'Nguyễn Văn A', 'Đất ở - Có chủ', 'p1') in nk
    assert ('9_8', 'Thông tin chủ', 'Phạm Văn Z', 'Lê Văn Q', 'Đất khác', 'p1') in nk and len(xep) == 1
    d = may.get(DC_URL).json()                                                          # thấy ngay (phủ nhật ký), file chưa ghi
    assert [(x['ma_thua'], x['ten_don'], x['chu_hien'], x['kieu']) for x in d['dong']] == [('9_8', 'Hoàng Văn R', 'Lê Văn Q', 'nhieu_don')]


def test_chi_che_do_may(du_luu, may, dv, monkeypatch):
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    r = may.get(DC_URL)
    assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may'
