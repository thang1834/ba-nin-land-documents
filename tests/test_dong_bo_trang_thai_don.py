"""Đồng bộ trạng thái đơn CSDL → sheet TDP (D2): scripts/dong_bo_trang_thai_don.py.

Chỉ dữ liệu giả. Trọng tâm an toàn: không ghi Chi tiết, ô trống phía CSDL không xóa trạng thái trên sheet,
DB thắng khi xung đột (Walter chốt 15/12/2026) nhưng vẫn đánh dấu ô bị đè trong kế hoạch, ghi thật có
sao lưu + dừng khi ô đổi từ lúc dry-run + đối chiếu sau ghi.
"""

import hashlib
import json

import dong_bo_trang_thai_don as DB
import openpyxl
import pytest

HEADER_16 = ['STT', 'Tờ thửa', 'Trạng thái', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất',
             'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Địa chỉ', 'Diện tích', 'Mã loại đất',
             'Mã GCN', 'Ghi chú', 'In lại']                       # Mỏ Thổ: In lại cột P
HEADER_17 = HEADER_16[:-2] + ['TDP cũ', 'Ghi chú', 'In lại']     # TDP khác: In lại cột Q


def _dong(to, thua, trang_thai='', in_lai='', cot=16):
    r = [None] * cot
    r[1], r[2], r[5], r[6] = f'{to}_{thua}', trang_thai or None, to, thua
    r[cot - 1] = in_lai or None
    return r


def _file_tdp(tmp_path, sheets, header=HEADER_16, ten='tdp.xlsx'):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for sn, rows in sheets.items():
        ws = wb.create_sheet(sn)
        ws.append([None] * len(header))
        ws.append(header)
        for r in rows:
            ws.append(r)
    p = tmp_path / ten
    wb.save(p)
    return p


def _ke_hoach(tmp_path, phia_csdl, sheets, moc=None, header=HEADER_16, tdp='Mỏ Thổ'):
    p = _file_tdp(tmp_path, sheets, header)
    return DB.lap_ke_hoach(phia_csdl, {tdp: DB.doc_sheet_tdp(p)}, moc)


def test_ghi_vao_o_sheet_trong_khi_chua_co_moc(tmp_path):
    bc = _ke_hoach(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã kiểm, chưa ký', 'In lại': 'chưa in'}},
                   {'Đất NN': [_dong(251, 10)]})
    assert [(x['sheet'], x['dia_chi'], x['cot'], x['phia_csdl']) for x in bc['se_ghi']] == [
        ('Đất NN', 'C3', 'Trạng thái', 'đã kiểm, chưa ký'), ('Đất NN', 'P3', 'In lại', 'chưa in')]
    assert bc['bo_qua'] == [] and bc['moc_de_xuat']['o']['Mỏ Thổ|251_10|Trạng thái'] == 'đã kiểm, chưa ký'


def test_cot_in_lai_theo_tieu_de_khong_ghim_chu_cai(tmp_path):
    bc = _ke_hoach(tmp_path, {('Ngân Xuân', '1_2'): {'In lại': 'đã in'}},
                   {'Đất ở': [_dong(1, 2, cot=17)]}, header=HEADER_17, tdp='Ngân Xuân')
    assert [x['dia_chi'] for x in bc['se_ghi']] == ['Q3']


def test_chua_co_moc_db_thang_de_gia_tri_san_co(tmp_path):
    bc = _ke_hoach(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Đất NN': [_dong(251, 10, trang_thai='đã thu hồi')]})
    assert [(x['tren_sheet'], x['phia_csdl'], x['xung_dot']) for x in bc['se_ghi']] == [
        ('đã thu hồi', 'đã thu đơn', 'chua_co_moc')] and bc['bo_qua'] == []


def test_csdl_trong_khong_xoa_trang_thai_tren_sheet(tmp_path):
    bc = _ke_hoach(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': '', 'In lại': ''}},
                   {'Đất NN': [_dong(251, 10, trang_thai='đã thu đơn', in_lai='đã in')]})
    assert bc['se_ghi'] == [] and [x['loai'] for x in bc['bo_qua']] == ['chua_danh_dau', 'chua_danh_dau']


def test_co_moc_thi_ghi_de_va_xoa_duoc(tmp_path):
    moc = {'o': {'Mỏ Thổ|251_10|Trạng thái': 'đã kiểm, chưa ký', 'Mỏ Thổ|251_11|Trạng thái': 'bán'}}
    bc = _ke_hoach(tmp_path,
                   {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'},
                    ('Mỏ Thổ', '251_11'): {'Trạng thái đơn': ''}},
                   {'Đất NN': [_dong(251, 10, trang_thai='đã kiểm, chưa ký'), _dong(251, 11, trang_thai='bán')]},
                   moc=moc)
    assert [(x['ma'], x['phia_csdl']) for x in bc['se_ghi']] == [('251_10', 'đã thu đơn'), ('251_11', '')]


def test_sua_tay_sau_moc_db_thang_van_de(tmp_path):
    moc = {'o': {'Mỏ Thổ|251_10|Trạng thái': 'đã kiểm, chưa ký'}}
    bc = _ke_hoach(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Đất NN': [_dong(251, 10, trang_thai='bán')]}, moc=moc)
    assert [(x['tren_sheet'], x['phia_csdl'], x['xung_dot']) for x in bc['se_ghi']] == [
        ('bán', 'đã thu đơn', 'sua_tay_sau_moc')]
    assert bc['moc_de_xuat']['o']['Mỏ Thổ|251_10|Trạng thái'] == 'đã thu đơn'


def test_xoa_trang_khi_sua_tay_sau_moc_thi_khong_de(tmp_path):
    moc = {'o': {'Mỏ Thổ|251_10|Trạng thái': 'đã kiểm, chưa ký'}}
    bc = _ke_hoach(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': ''}},
                   {'Đất NN': [_dong(251, 10, trang_thai='bán')]}, moc=moc)
    assert bc['se_ghi'] == [] and [x['loai'] for x in bc['bo_qua']] == ['xung_dot_xoa_trang']


def test_giong_nhau_thi_gieo_moc(tmp_path):
    bc = _ke_hoach(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đất đấu thầu'}},
                   {'Đất NN': [_dong(251, 10, trang_thai='đất đấu thầu')]})
    assert bc['se_ghi'] == [] and bc['giong_nhau'] == 1
    assert bc['moc_de_xuat']['o'] == {'Mỏ Thổ|251_10|Trạng thái': 'đất đấu thầu'}


def test_khong_ghi_chi_tiet_va_sheet_trung(tmp_path):
    # Thửa chỉ có ở Chi tiết / sheet trùng / Đã loại bỏ → coi như không thấy ở sheet nguồn.
    bc = _ke_hoach(tmp_path, {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Chi tiết': [_dong(251, 10)], 'Đất NN trừ tờ 126': [_dong(251, 10)],
                    'Đã loại bỏ': [_dong(251, 10)], 'Đất NN': [_dong(252, 1)]})
    assert bc['se_ghi'] == [] and [x['loai'] for x in bc['bo_qua']] == ['khong_thay_tren_sheet']


def test_trung_dong_nguon_thi_bo_qua(tmp_path):
    bc = _ke_hoach(tmp_path, {('Như Thiết', '336_1'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Đất NN': [_dong(336, 1, cot=17)], 'Đất khác': [_dong(336, 1, cot=17)]},
                   header=HEADER_17, tdp='Như Thiết')
    assert bc['se_ghi'] == [] and [x['loai'] for x in bc['bo_qua']] == ['trung_dong_nguon']


def test_dat_khac_la_sheet_nguon(tmp_path):
    bc = _ke_hoach(tmp_path, {('Như Thiết', '336_1'): {'Trạng thái đơn': 'đã thu đơn'}},
                   {'Đất khác': [_dong(336, 1, cot=17)]}, header=HEADER_17, tdp='Như Thiết')
    assert [x['sheet'] for x in bc['se_ghi']] == ['Đất khác']


def test_gia_tri_la_va_o_cong_thuc(tmp_path):
    p = _file_tdp(tmp_path, {'Đất NN': [_dong(251, 10), _dong(251, 11)]})
    wb = openpyxl.load_workbook(p)
    wb['Đất NN']['C4'] = '=Danh_muc'  # ô công thức ở sheet nguồn: không ghi đè
    wb.save(p)
    bc = DB.lap_ke_hoach({('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã ký rồi'},
                          ('Mỏ Thổ', '251_11'): {'Trạng thái đơn': 'đã thu đơn'}},
                         {'Mỏ Thổ': DB.doc_sheet_tdp(p)})
    assert bc['se_ghi'] == [] and [x['loai'] for x in bc['bo_qua']] == ['gia_tri_la', 'o_cong_thuc']


def test_tdp_chua_co_file_va_khong_ro_tdp():
    bc = DB.lap_ke_hoach({('Đức Liễn', '342_1'): {'Trạng thái đơn': 'đã thu đơn'},
                          ('', '251_10'): {'Trạng thái đơn': 'đã thu đơn'},
                          ('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}}, {})
    assert [x['loai'] for x in bc['bo_qua']] == ['khong_ro_tdp', 'chua_cung_cap_tep', 'tdp_chua_co_file']


def test_doc_nhat_ky_lay_moi_nhat_va_bo_ghi_chu_don(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'NHAT KY'
    ws.append(['Thời điểm', 'Máy', 'TDP', 'Phiên', 'Sheet', 'Mã tờ-thửa', 'Cột', 'Cũ', 'Mới'])
    ws.append(['2026-12-14 10:00:00', 'Máy chủ trung tâm', 'Mỏ Thổ', '', 'Đất NN', '251_10', 'Trạng thái đơn', '', 'đã kiểm, chưa ký'])
    ws.append(['2026-12-14 11:00:00', 'Máy chủ trung tâm', 'Mỏ Thổ', '', 'Đất NN', '251_10', 'Ghi chú đơn', '', 'sai tên'])
    ws.append(['2026-12-14 09:00:00', 'Máy chủ trung tâm', 'Mỏ Thổ', '', 'Đất NN', '251_10', 'Trạng thái đơn', '', 'bán'])
    ws.append(['2026-12-14 12:00:00', 'Máy chủ trung tâm', 'Mỏ Thổ', '', 'Đất NN', '251_10', 'In lại', '', 'chưa in'])
    p = tmp_path / 'nhat_ky.xlsx'
    wb.save(p)
    assert DB.doc_nhat_ky(p) == {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã kiểm, chưa ký', 'In lại': 'chưa in'}}


def test_doc_json_may_chu(tmp_path):
    p = tmp_path / 'quy_chu_sua.json'
    p.write_text(json.dumps([{'ma': '251_10', 'gia_tri': {'TDP': 'Mỏ Thổ', 'Trạng thái đơn': 'bán',
                                                           'Ghi chú đơn': 'x', 'Tên chủ': 'y'}}]), encoding='utf-8')
    assert DB.doc_json_may_chu(p) == {('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'bán', 'Tên chủ': 'y'}}  # Tên chủ đồng bộ từ 19/12


def test_cli_dry_run_khong_sua_file_va_ghi_bao_cao(tmp_path, capsys):
    tep = _file_tdp(tmp_path, {'Đất NN': [_dong(251, 10)]})
    truoc = hashlib.sha256(tep.read_bytes()).hexdigest()
    js = tmp_path / 'csdl.json'
    js.write_text(json.dumps([{'ma': '251_10', 'gia_tri': {'TDP': 'Mỏ Thổ', 'Trạng thái đơn': 'đã thu đơn'}}]),
                  encoding='utf-8')
    bao_cao = tmp_path / 'bao_cao.json'
    ma_thoat = DB.main(['--json-may-chu', str(js), '--tep', f'Mỏ Thổ={tep}', '--bao-cao', str(bao_cao)])
    assert ma_thoat == 0 and 'DRY-RUN' in capsys.readouterr().out
    assert hashlib.sha256(tep.read_bytes()).hexdigest() == truoc
    assert json.loads(bao_cao.read_text(encoding='utf-8'))['se_ghi'][0]['dia_chi'] == 'C3'


def test_cli_bo_qua_thoat_3_va_liet_ke_file(tmp_path, capsys):
    assert DB.main(['--liet-ke-file']) == 0
    out = capsys.readouterr().out
    assert 'Mỏ Thổ' in out and 'Như Thiết' in out and 'Đức Liễn' not in out
    tep = _file_tdp(tmp_path, {'Đất NN': [_dong(251, 10, trang_thai='bán')]})
    js = tmp_path / 'csdl.json'
    js.write_text(json.dumps([{'ma': '251_99', 'gia_tri': {'TDP': 'Mỏ Thổ', 'Trạng thái đơn': 'đã thu đơn'}}]),
                  encoding='utf-8')
    assert DB.main(['--json-may-chu', str(js), '--tep', f'Mỏ Thổ={tep}']) == 3


@pytest.mark.parametrize('tdp', ['Mỏ Thổ', 'Ngân Xuân', 'Minh Đức', 'Dục Quang', 'Như Thiết'])
def test_anh_xa_mac_dinh_du_5_tdp(tdp):
    assert DB.FILE_TDP_MAC_DINH[tdp]['drive_id']


def test_ghi_that_sao_luu_ghi_va_doi_chieu(tmp_path):
    tep = _file_tdp(tmp_path, {'Đất NN': [_dong(251, 10, trang_thai='bán'), _dong(251, 11)]})
    bc = DB.lap_ke_hoach({('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                         {'Mỏ Thổ': DB.doc_sheet_tdp(tep)})
    kq = DB.ghi_that(tep, bc['se_ghi'], tmp_path / 'sao-luu')
    assert kq['da_ghi'] == 1 and hashlib.sha256(open(kq['sao_luu'], 'rb').read()).hexdigest() == kq['sha256_truoc']
    sau = DB.doc_sheet_tdp(tep)
    assert sau['251_10'][0]['o']['Trạng thái']['gia_tri'] == 'đã thu đơn'
    assert sau['251_11'][0]['o']['Trạng thái']['gia_tri'] == ''  # ngoài kế hoạch không bị chạm


def test_ghi_that_dung_khi_o_doi_tu_luc_dry_run(tmp_path):
    tep = _file_tdp(tmp_path, {'Đất NN': [_dong(251, 10, trang_thai='bán')]})
    bc = DB.lap_ke_hoach({('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                         {'Mỏ Thổ': DB.doc_sheet_tdp(tep)})
    wb = openpyxl.load_workbook(tep)
    wb['Đất NN']['C3'] = 'đã thu hồi'  # ai đó sửa tay sau dry-run
    wb.save(tep)
    with pytest.raises(ValueError, match='đã đổi từ lúc lập kế hoạch'):
        DB.ghi_that(tep, bc['se_ghi'], tmp_path / 'sao-luu')
    assert DB.doc_sheet_tdp(tep)['251_10'][0]['o']['Trạng thái']['gia_tri'] == 'đã thu hồi'


def test_ghi_that_giu_auto_filter_nguyen_van(tmp_path):
    tep = _file_tdp(tmp_path, {'Đất NN': [_dong(251, 10), _dong(251, 11, trang_thai='bán')]})
    wb = openpyxl.load_workbook(tep)
    ws = wb['Đất NN']
    ws.auto_filter.ref = 'A2:P4'
    ws.auto_filter.add_filter_column(2, ['bán'])
    wb.save(tep)
    bc = DB.lap_ke_hoach({('Mỏ Thổ', '251_10'): {'Trạng thái đơn': 'đã thu đơn'}},
                         {'Mỏ Thổ': DB.doc_sheet_tdp(tep)})
    DB.ghi_that(tep, bc['se_ghi'], tmp_path / 'sao-luu')
    wb2 = openpyxl.load_workbook(tep)
    assert wb2['Đất NN'].auto_filter.ref == 'A2:P4'
    cot_loc = wb2['Đất NN'].auto_filter.filterColumn
    assert cot_loc and cot_loc[0].filters.filter == ['bán']


def test_cli_ghi_that_can_xac_nhan_va_luu_moc(tmp_path, capsys):
    tep = _file_tdp(tmp_path, {'Đất NN': [_dong(251, 10, trang_thai='bán')]})
    js = tmp_path / 'csdl.json'
    js.write_text(json.dumps([{'ma': '251_10', 'gia_tri': {'TDP': 'Mỏ Thổ', 'Trạng thái đơn': 'đã thu đơn'}}]),
                  encoding='utf-8')
    with pytest.raises(SystemExit):  # thiếu --xac-nhan-ghi-that/--thu-muc-sao-luu: argparse từ chối
        DB.main(['--json-may-chu', str(js), '--tep', f'Mỏ Thổ={tep}', '--ghi-that'])
    moc_ra = tmp_path / 'moc.json'
    ma_thoat = DB.main(['--json-may-chu', str(js), '--tep', f'Mỏ Thổ={tep}', '--ghi-that',
                        '--xac-nhan-ghi-that', '--thu-muc-sao-luu', str(tmp_path / 'sao-luu'),
                        '--moc-ra', str(moc_ra)])
    assert ma_thoat == 0 and 'ĐÃ GHI' in capsys.readouterr().out
    assert json.loads(moc_ra.read_text(encoding='utf-8'))['o']['Mỏ Thổ|251_10|Trạng thái'] == 'đã thu đơn'
