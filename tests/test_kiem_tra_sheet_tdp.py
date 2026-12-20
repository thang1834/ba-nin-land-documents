"""Kiểm tra khô sheet TDP trước import/ánh xạ Drive (#1079) — dữ liệu giả, khuôn như file Thiết Sơn."""

import json

import openpyxl
import pytest

from trung_tam.kiem_tra_sheet_tdp import kiem_tra

TIEU_DE = ['STT', 'Tờ thửa', 'Trạng thái', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất',
           'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết',
           'Diện tích (m²)', 'Mã loại đất', 'Mã GCN', 'TDP cũ', 'Ghi chú', 'In lại']
DANH_MUC = ['đã thu đơn', 'đã scan gcn', 'đã thu hồi', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu',
            'đã in', 'chưa in']


def _dong(to, thua, chu='Chủ Giả', trang_thai='', in_lai='', dien_tich=100.0):
    return [None, f'{to}_{thua}', trang_thai, 'Việt Yên', 'Minh Đức', to, thua, to - 225, thua, chu,
            'Thôn Giả', dien_tich, 'LUC', '', 'Chùa', '', in_lai]


def _file(tmp_path, nguon, chi_tiet=None, danh_muc=DANH_MUC):
    """Workbook khuôn TDP: nguồn vào Đất NN, Chi tiết lookup công thức (trừ khi truyền chi_tiet riêng)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Tổng hợp'
    ws.append(['TỔNG HỢP'])
    ws.append([])
    ws.append(['TDP cũ', 'Số chủ', 'Tổng thửa'])
    ws.append(['Chùa', 1, len(nguon)])
    ws.append(['Cộng', 1, len(nguon)])
    for ten in ('Chi tiết', 'Đất ở', 'Đất NN'):
        w = wb.create_sheet(ten)
        w.append([''] * len(TIEU_DE))
        w.append(TIEU_DE)
    wb['Đất NN'].append(['TDP CŨ: CHÙA'])
    for d in nguon:
        wb['Đất NN'].append(d)
    if chi_tiet is None:
        chi_tiet = []
        for i, d in enumerate(nguon, start=4):
            c = list(d)
            c[1] = f'=F{i}&"_"&G{i}'
            c[2] = f"='Đất NN'!C{i}"
            c[15] = f"='Đất NN'!P{i}"
            c[16] = f"='Đất NN'!Q{i}"
            chi_tiet.append(c)
    wb['Chi tiết'].append(['TDP CŨ: CHÙA'])
    for d in chi_tiet:
        wb['Chi tiết'].append(d)
    wb['Chi tiết'].auto_filter.ref = f'A2:Q{3 + len(chi_tiet)}'
    dm = wb.create_sheet('Danh mục')
    for v in danh_muc:
        dm.append([v])
    p = tmp_path / 'TDP_Gia.xlsx'
    wb.save(p)
    return p


def test_file_dung_khuon_dat_va_dem_dung(tmp_path):
    p = _file(tmp_path, [_dong(328, 1), _dong(328, 2, chu=''), _dong(329, 3)])
    bc = kiem_tra(p, tdp='Mỏ Thổ', tong_ky_vong=3, ky_vong_to={'328': 2, '329': 1})
    assert bc['ok'] and bc['loi'] == []
    assert bc['thong_ke']['theo_to'] == {'328': 2, '329': 1}
    assert bc['thong_ke']['anh_xa_drive'] == 'TDP Mỏ Thổ'
    assert [c['loai'] for c in bc['canh_bao']] == ['chu_trong']     # chủ trống chỉ cảnh báo, giữ trống


def test_bat_loi_that_kieu_thiet_son(tmp_path):
    """Chi tiết thiếu thửa + lệch chủ + Danh mục thiếu 'đất đấu thầu' + filter thừa (file thật 15/12/2026)."""
    nguon = [_dong(328, 9, chu='Chủ Nguồn'), _dong(329, 3, chu='')]
    chi_tiet = [list(nguon[0])]
    chi_tiet[0][1], chi_tiet[0][2], chi_tiet[0][15], chi_tiet[0][16] = '=F4&"_"&G4', "='Đất NN'!C4", "='Đất NN'!P4", "='Đất NN'!Q4"
    chi_tiet[0][9] = ''                                             # chủ bị mất ở Chi tiết
    p = _file(tmp_path, nguon, chi_tiet=chi_tiet, danh_muc=[v for v in DANH_MUC if v != 'đất đấu thầu'])
    wb = openpyxl.load_workbook(p)
    wb['Chi tiết'].auto_filter.ref = 'A2:Q1074'
    wb.save(p)
    bc = kiem_tra(p, tdp='Thiết Sơn', tong_ky_vong=2, ky_vong_to={'328': 1, '329': 1})
    assert not bc['ok']
    loi = {x['loai']: x for x in bc['loi']}
    assert loi['thieu_o_chi_tiet']['ma'] == ['329_3']
    assert loi['lech_chi_tiet_nguon'] == {'loai': 'lech_chi_tiet_nguon', 'cot': 'Thông tin chủ',
                                          'so': 1, 'ma': ['328_9']}
    assert loi['danh_muc_thieu']['gia_tri'] == ['đất đấu thầu']
    assert {c['loai'] for c in bc['canh_bao']} == {'filter_thua', 'chu_trong', 'chua_anh_xa_drive'}
    assert bc['thong_ke']['anh_xa_drive'] is None                   # chưa ánh xạ: không đoán file khác


def test_ma_trung_ngoai_danh_muc_go_truc_tiep(tmp_path):
    nguon = [_dong(328, 1, trang_thai='trạng thái lạ'), _dong(328, 1), _dong(328, 2, dien_tich=0)]
    chi_tiet = [list(nguon[0]), list(nguon[2])]
    chi_tiet[0][2] = 'đã thu đơn'                                   # gõ trực tiếp vào cột lookup Chi tiết
    p = _file(tmp_path, nguon, chi_tiet=chi_tiet)
    bc = kiem_tra(p, tong_ky_vong=99, ky_vong_to={'328': 5})
    loai = {x['loai'] for x in bc['loi']}
    assert {'ma_trung', 'ngoai_danh_muc', 'dien_tich_hong', 'chi_tiet_go_truc_tiep',
            'tong_lech_ky_vong', 'to_lech_ky_vong'} <= loai
    assert not bc['ok']


def test_thieu_sheet_va_cot(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = 'Chi tiết'
    wb.active.append([])
    wb.active.append(['STT'])
    p = tmp_path / 'hong.xlsx'
    wb.save(p)
    bc = kiem_tra(p)
    assert not bc['ok']
    assert {'thieu_sheet', 'thieu_cot'} <= {x['loai'] for x in bc['loi']}


def test_cli_ma_thoat_va_bao_cao_json(tmp_path, capsys):
    from scripts.kiem_tra_sheet_tdp import main
    p = _file(tmp_path, [_dong(328, 1)])
    ra = tmp_path / 'bao-cao.json'
    assert main([str(p), '--tdp', 'Thiết Sơn', '--tong-ky-vong', '1', '--ky-vong-to', '328=1',
                 '--bao-cao', str(ra)]) == 0
    assert 'DRY-RUN' in capsys.readouterr().out
    bc = json.loads(ra.read_text(encoding='utf-8'))
    assert bc['ok'] and bc['thong_ke']['tdp'] == 'Thiết Sơn'
    assert main([str(p), '--tong-ky-vong', '227']) == 1             # lệch kỳ vọng → mã thoát 1
    with pytest.raises(SystemExit):
        main([str(p), '--ky-vong-to', '328-112'])                   # sai dạng tờ=số
