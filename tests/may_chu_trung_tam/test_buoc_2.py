"""Bước 2 trên máy chủ trung tâm (trung_tam/buoc_2.py): xếp việc → máy làm việc dựng vùng tạm (danh sách phân loại từ cây tệp, sổ từ
CSDL) → chạy scripts/2_gcn_tracker.py THẬT → thửa mới + ô xã / tờ-thửa 3 cấp vừa điền vào CSDL, cột vàng và ô người khác vừa sửa giữ
nguyên, "Xung đột nguồn" nằm ở kết quả của việc."""

import json

import openpyxl
import pytest
from sqlalchemy import select

from trung_tam import buoc_2 as B2
from trung_tam import lam_viec
from trung_tam import mo_hinh as M
from trung_tam import tep_dia_ban as TDB
from trung_tam import theo_doi as TD
from trung_tam.kho_tep import KhoTep

from .test_theo_doi import MA_DB, _doc, dia_ban, goc, so  # noqa: F401 — fixture dùng chung

COT_NGUON = ['Mã tờ-thửa', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)',
             'Mã loại đất', 'Diện tích', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết']
BON_SHEET = ('Đất ở - Có chủ', 'Đất ở - Chưa có chủ', 'NN - Có chủ', 'NN - Chưa có chủ')


def _thua(khoa, chu=None, dien_tich=86.3, to3=None, thua3=None):
    to, thua = khoa.split('_')
    return {'Mã tờ-thửa': khoa, 'Xã 2 cấp': 'Xã P', 'Xã 3 cấp': 'Xã Cũ', 'Số tờ bản đồ': int(to), 'Số thứ tự thửa đất': int(thua),
            'Số tờ bản đồ (3 cấp)': to3, 'Số thứ tự thửa đất (3 cấp)': thua3, 'Mã loại đất': 'ONT', 'Diện tích': dien_tich, 'Thông tin chủ': chu}


def _ghi_nguon(duong, theo_sheet):
    """File như PHAN_LOAI_DAT.xlsx của Bước 1: mỗi sheet dòng 1 là tên bảng, dòng 2 là tiêu đề cột."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for sheet in BON_SHEET:
        ws = wb.create_sheet(sheet)
        ws.append([sheet.upper()])
        ws.append(COT_NGUON)
        for d in theo_sheet.get(sheet, ()):
            ws.append([d.get(c) for c in COT_NGUON])
    duong.parent.mkdir(parents=True, exist_ok=True)
    wb.save(duong)
    return duong


@pytest.fixture
def kho(tmp_path, app_thu):
    k = KhoTep(tmp_path / 'kho_tep')
    app_thu.state.kho_tep = k
    return k


def _dua_nguon(phien, kho, db, tmp_path, dot, theo_sheet):
    """Danh sách phân loại của phiên `dot` vào cây tệp của địa bàn (như việc Bước 1 của máy thợ / day_len --tep ghi)."""
    sha256, co, _ = kho.nhap(_ghi_nguon(tmp_path / f'{dot}.xlsx', theo_sheet))
    TDB.ghi(phien, db.id, [(B2.duong_nguon(dot), sha256, co)])
    phien.commit()


def _su_kien_so(kh, h):
    ra = []
    for khoi in kh.get('/api/v1/su-kien?tu=0&mot_lan=1', headers=h).text.split('\n\n'):
        dong = dict(x.split(': ', 1) for x in khoi.splitlines() if ': ' in x and not x.startswith(':'))
        if dong and json.loads(dong['data'])['doi_tuong'] == 'theo_doi':
            ra.append((dong['event'], json.loads(dong['data'])['du_lieu']))
    return ra


def test_buoc_2_them_thua_dien_o_trong_khong_dung_cot_vang(phien, may_khach, app_thu, vao, dia_ban, so, kho, tmp_path):
    """Sổ trong CSDL: THEO DÕI 12_34, 47_5, 7_8, 9_9 + HỒ SƠ OCR 99_1 (chưa dòng nào có tờ / thửa 3 cấp). Nguồn: 12_34 và 99_1 kèm tờ /
    thửa 3 cấp, 47_5 đổi diện tích, không còn 7_8, thêm 60_1 và 61_2."""
    _, T = TD.loi()
    _dua_nguon(phien, kho, dia_ban, tmp_path, 'p1', {
        'Đất ở - Có chủ': [_thua('12_34', 'Nguyễn Văn Giả', to3=3, thua3=40), _thua('47_5', 'Trần Thị Giả', dien_tich=120),
                           _thua('60_1', 'Người Mới', dien_tich=200), _thua('99_1', 'Phạm Thị Ocr', to3=9, thua3=1)],
        'NN - Chưa có chủ': [_thua('9_9'), _thua('61_2', dien_tich=50)]})
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/buoc-2', headers=h, json={'dot': 'p1'})
    assert r.status_code == 201 and r.json()['loai'] == 'buoc_2' and r.json()['tham_so'] == {'dot': 'p1'}, r.text
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/buoc-2', headers=h, json={'dot': 'p1'}).status_code == 409    # một địa bàn một việc mở
    xem = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/buoc-2', headers=h).json()
    assert [p['ma'] for p in xem['phien']] == ['p1'] and xem['viec']['trang_thai'] == 'cho'
    vung_tam = []

    def chay(goc_, ma_dia_ban, nguon):
        vung_tam.append(str(goc_))
        kq = B2.chay_buoc_2(goc_, ma_dia_ban, nguon)                 # script Bước 2 thật
        # trong lúc Bước 2 chạy: một người gõ Ghi chú của 12_34, và ô "Số tờ bản đồ (3 cấp)" của nó đã được điền ở nơi khác
        bg = phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.ma_to_thua == '12_34')).scalar_one()
        for k, v in TD.gia_tri_sau(bg, {'Ghi chú': 'đang gọi chủ', 'Số tờ bản đồ (3 cấp)': '77'}).items():
            setattr(bg, k, v)
        phien.commit()
        return kq
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay) == 'xong'
    v = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/buoc-2', headers=h).json()['viec']
    kq = v['ket_qua']
    assert v['trang_thai'] == 'xong' and kq['so_theo_doi'] == {'sua': 2, 'them': 2, 'giu_cua_nguoi_khac': 1, 'so_moi': False}
    xd = kq['xung_dot']
    assert xd['cot'] == T.CONFLICT_COLUMNS and (xd['tong'], xd['khong_con_trong_nguon']) == (3, 1)
    assert {(d[0], d[1]) for d in xd['dong']} == {('47_5', 'Diện tích'), ('7_8', '(dòng)'), ('9_9', 'Loại đất')}
    assert next(d for d in xd['dong'] if d[0] == '47_5')[2:4] == ['100', '120']
    assert 'HOÀN THÀNH' in kq['nhat_ky'] and vung_tam[0] not in kq['nhat_ky']
    # sổ: dòng cũ giữ thứ tự, thửa mới nối cuối sheet THEO DÕI với giá trị mặc định của cột vàng; sheet HỒ SƠ OCR không thêm dòng
    td = _doc(may_khach, h, dia_ban.id)
    assert [d['Mã tờ-thửa'] for d in td['dong']] == ['12_34', '47_5', '7_8', '9_9', '60_1', '61_2']
    moi = td['dong'][4]
    assert (moi['STT'], moi['Thông tin chủ'], moi['Loại đất'], moi['Sheet nguồn'], moi['Diện tích']) == ('5', 'Người Mới', 'Đất ở', 'Đất ở - Có chủ', '200')
    assert all(moi[c] == v_ for c, v_ in T.DEFAULTS.items()) and td['dong'][5]['Loại đất'] == 'Đất nông nghiệp'
    d12 = td['dong'][0]
    assert (d12['Ghi chú'], d12['Số tờ bản đồ (3 cấp)'], d12['Số thứ tự thửa đất (3 cấp)']) == ('đang gọi chủ', '77', '40')   # ô người khác: giữ
    assert d12['phien_ban'] == 2 and td['dong'][1]['Diện tích'] == '100' and td['dong'][1]['phien_ban'] == 1   # nguồn đổi: không tự ghi đè
    ocr = _doc(may_khach, h, dia_ban.id, tab=T.OCR_SHEET)
    assert ocr['tong'] == 1 and (ocr['dong'][0]['Số tờ bản đồ (3 cấp)'], ocr['dong'][0]['Số thứ tự thửa đất (3 cấp)']) == ('9', '1')
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.doi_tuong == 'theo_doi', M.NhatKy.hanh_dong == 'cap_nhat')).scalar_one()
    assert nk.sau == {'sua': 2, 'them': 2, 'giu_cua_nguoi_khac': 1, 'buoc_2': 'p1', 'so_moi': False, 'xung_dot': 3}
    sk = _su_kien_so(may_khach, h)
    assert [e for e, _ in sk] == ['nhap', 'sua'] and sk[1][1]['buoc_2'] == 'p1' and sk[1][1]['them'] == 2
    # chạy lại cùng phiên: không thêm lần hai, không ghi gì
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/buoc-2', headers=h, json={'dot': 'p1'}).status_code == 201
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho) == 'xong'
    kq2 = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/buoc-2', headers=h).json()['viec']['ket_qua']
    assert kq2['so_theo_doi'] == {'sua': 0, 'them': 0, 'giu_cua_nguoi_khac': 0, 'so_moi': False}
    assert _doc(may_khach, h, dia_ban.id)['tong'] == 6 and len(_su_kien_so(may_khach, h)) == 2


def test_dia_ban_chua_co_so_thi_buoc_2_tao_so(phien, may_khach, app_thu, vao, dia_ban, kho, tmp_path):
    _, T = TD.loi()
    _dua_nguon(phien, kho, dia_ban, tmp_path, 'p1', {'Đất ở - Có chủ': [_thua('1_2', 'Người Một')], 'NN - Có chủ': [_thua('3_4', 'Người Hai')]})
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/buoc-2', headers=h, json={'dot': 'p1'}).status_code == 201
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho) == 'xong'
    kq = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/buoc-2', headers=h).json()['viec']['ket_qua']
    assert kq['so_theo_doi'] == {'sua': 0, 'them': 2, 'giu_cua_nguoi_khac': 0, 'so_moi': True} and kq['xung_dot']['tong'] == 0
    td = _doc(may_khach, h, dia_ban.id)
    assert [t['ten'] for t in td['cac_tab']] == [T.TRACKER_SHEET] and [d['Mã tờ-thửa'] for d in td['dong']] == ['1_2', '3_4']
    assert td['dong'][1]['Loại đất'] == 'Đất nông nghiệp' and td['dong'][1]['Xác minh chủ'] == 'Chưa xác minh'


def test_buoc_2_quyen_du_lieu_sai_va_script_loi(phien, may_khach, app_thu, vao, dia_ban, so, kho, tmp_path):
    xem, sua = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'}), vao('sua@gmail.com', quyen={dia_ban.id: 'sua'})
    duong = f'/api/v1/dia-ban/{dia_ban.id}/buoc-2'
    assert may_khach.get(duong, headers=xem).json() == {'phien': [], 'viec': None}
    assert may_khach.post(duong, headers=xem, json={'dot': 'p1'}).status_code == 403
    assert may_khach.get('/api/v1/dia-ban/999999/buoc-2', headers=sua).status_code == 404
    r = may_khach.post(duong, headers=sua, json={'dot': 'p1'})
    assert (r.status_code, r.json()['ma'], r.json()['truong']) == (422, 'chua_co_tep', 'dot')
    assert may_khach.post(duong, headers=sua, json={'dot': '../x'}).status_code == 422
    # file tách theo thôn nằm dưới phan_loai/ không tính là một phiên; phiên có danh sách phân loại thì có
    _dua_nguon(phien, kho, dia_ban, tmp_path, 'p1', {'Đất ở - Có chủ': [_thua('12_34', 'Nguyễn Văn Giả')]})
    TDB.ghi(phien, dia_ban.id, [('dot/p1/phan_loai/theo_thon/PHAN_LOAI_DAT.xlsx', 'a' * 64, 1), ('dot/p2/phan_loai/phan_loai.json', 'b' * 64, 1)])
    phien.commit()
    assert [p['ma'] for p in may_khach.get(duong, headers=xem).json()['phien']] == ['p1']
    # script dừng với câu ✗ → việc lỗi kèm đúng câu đó (bỏ đường dẫn vùng tạm), sổ không đổi, xếp lại được
    assert may_khach.post(duong, headers=sua, json={'dot': 'p1'}).status_code == 201

    def chay(goc_, ma_dia_ban, nguon):
        return 1, f'BƯỚC 2\n✗ Nguồn thiếu cột [\'Diện tích\'] ({goc_})'
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho, chay) == 'loi'
    v = may_khach.get(duong, headers=xem).json()['viec']
    assert v['trang_thai'] == 'loi' and v['loi'] == "Nguồn thiếu cột ['Diện tích'] ()" and 'BƯỚC 2' in v['ket_qua']['nhat_ky']
    assert _doc(may_khach, xem, dia_ban.id)['tong'] == 4
    # tệp nguồn có trong CSDL nhưng không còn trong kho tệp → việc lỗi kèm câu, không treo
    TDB.ghi(phien, dia_ban.id, [(B2.duong_nguon('p1'), 'c' * 64, 1)])
    phien.commit()
    assert may_khach.post(duong, headers=sua, json={'dot': 'p1'}).status_code == 201
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho) == 'loi'
    assert 'thiếu tệp danh sách phân loại' in may_khach.get(duong, headers=xem).json()['viec']['loi']
    assert lam_viec.lam_mot_viec(app_thu.state.nha_may_phien, kho) is None


def test_doc_xung_dot_chi_giu_dong_dau(tmp_path, monkeypatch):
    import pandas as pd
    _, T = TD.loi()
    monkeypatch.setattr(B2, 'SO_XUNG_DOT_GIU', 2)
    xd = [{'Mã tờ-thửa': f'1_{i}', 'Cột': '(dòng)' if i % 2 else 'Diện tích', 'Giá trị đang theo dõi': i, 'Giá trị nguồn mới': '', 'Ghi chú': 'x'}
          for i in range(5)]
    T.write_tracker(pd.DataFrame([], columns=TD.cot_gia_tri()), xd, tmp_path / 'so.xlsx')
    kq = B2.doc_xung_dot(tmp_path / 'so.xlsx')
    assert (kq['tong'], kq['khong_con_trong_nguon'], len(kq['dong'])) == (5, 2, 2) and kq['dong'][0] == ['1_0', 'Diện tích', '0', '', 'x']
