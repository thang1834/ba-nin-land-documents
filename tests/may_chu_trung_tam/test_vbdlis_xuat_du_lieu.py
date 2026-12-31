"""Exporter VBDLIS Giai đoạn 2: CSV nạp extension, số biên nhận, MĐSD đất ở, chia phần, chống trùng, loại TB thiếu dữ liệu.

Thuần Python, không cần CSDL hay máy chủ — mọi dữ liệu trong test đều là dữ liệu giả (tên "Mẫu", CCCD giả
nhưng đúng khuôn: 12 số, chữ số thứ 4 và 2 số năm khớp giới tính / năm sinh).
"""

import csv
import importlib.util
import io
import json
from pathlib import Path

import pytest

from trung_tam.vbdlis_xuat_du_lieu import (
    LIST_COLUMN, EXPORT_COLUMN, split_parts, change_residential_land_use, notice_row, check_notice,
    clean_batch_name, create_receipt_number, write_csv, export_batch,
)

CAM_LY = {
    'ma_dvhc': '07519', 'ma_vbdlis': '7519', 'ten': 'Xã Cẩm Lý',
    'so_bien_nhan': {'mau': 'KH2959.{ma_dvhc}.{to}.{thua}', 'che_do': 'thua_dau'},
    'mdsd_dat_o': 'giu_ont',
}
VIET_YEN = {
    'ma_dvhc': '07777', 'ma_vbdlis': 'Phường Việt Yên (Phường Bích Động - Thị xã Việt Yên cũ)',
    'ten': 'Phường Việt Yên',
    'so_bien_nhan': {'mau': 'KH2959.{ma_dvhc}.{to}.{thua}', 'che_do': 'noi_moi_thua'},
    'mdsd_dat_o': 'doi_odt',
}
THUA_NN = {'soTo': '12', 'soThua': '45', 'dienTich': '56.5', 'mdsd': 'LUC', 'diaChi': 'Thôn Mẫu, xã Cẩm Lý'}
THUA_O = {'soTo': '12', 'soThua': '46', 'dienTich': '120', 'mdsd': 'ONT', 'diaChi': 'Thôn Mẫu, xã Cẩm Lý'}
THUA_O_CLN = {'soTo': '12', 'soThua': '47', 'dienTich': '80.25', 'mdsd': 'ONT+CLN',
              'diaChi': 'Thôn Mẫu, xã Cẩm Lý'}
CHU_NAM_1985 = {'hoTen': 'Nguyễn Văn Mẫu', 'ngaySinh': '01/01/1985', 'namSinh': '1985',
                'gioiTinh': 'Nam', 'loaiGiayTo': 'Căn cước công dân', 'soGiayTo': '001085012345',
                'diaChi': 'Thôn Mẫu, xã Cẩm Lý'}
CHU_NU_1990 = {'hoTen': 'Trần Thị Mẫu', 'ngaySinh': '02/02/1990', 'namSinh': '1990',
               'gioiTinh': 'Nữ', 'loaiGiayTo': 'Căn cước công dân', 'soGiayTo': '001190067890',
               'diaChi': 'Thôn Mẫu, xã Cẩm Lý'}


def _tb(so='1', chu=None, thua=None, **them):
    tb = {'tb': so, 'thon': 'Thôn Mẫu', 'diaChiTaiSan': 'Thôn Mẫu, xã Cẩm Lý',
          'giayTo': ['Đơn đăng ký', 'Thông báo xác nhận kết quả đăng ký'],
          'nguoiNop': {'hoTen': (chu or [CHU_NAM_1985])[0]['hoTen'],
                        'soGiayTo': (chu or [CHU_NAM_1985])[0]['soGiayTo'],
                        'diaChi': 'Thôn Mẫu, xã Cẩm Lý'},
          'chu': chu if chu is not None else [CHU_NAM_1985],
          'thua': thua if thua is not None else [THUA_NN]}
    tb.update(them)
    return tb


def test_cot_xuat_dung_19_cot_dung_thu_tu():
    assert [k for k, _ in EXPORT_COLUMN] == ['tb', 'dong', 'hoTen', 'ngaySinh', 'namSinh', 'gioiTinh',
                                        'loaiGiayTo', 'soGiayTo', 'soTo', 'soThua', 'dienTich', 'mdsd',
                                        'nguonGoc', 'thoiHan', 'diaChi', 'soBienNhan', 'diaChiTaiSan',
                                        'giayTo', 'ghiChu']
    assert [nhan for _, nhan in EXPORT_COLUMN][0] == 'TB' and len(EXPORT_COLUMN) == 19
    assert len(LIST_COLUMN) == 12


def test_so_bien_nhan_cam_ly_lay_thua_dau():
    assert create_receipt_number(CAM_LY, [THUA_NN, THUA_O]) == 'KH2959.07519.12.45'


def test_so_bien_nhan_viet_yen_noi_moi_thua():
    # Dạng nối CHƯA XÁC MINH trên VBDLIS thật (không có code/ví dụ trong repo) — test khóa đúng định dạng
    # tạm này để lần kiểm lại sau sửa một chỗ duy nhất (hàm + test này).
    assert create_receipt_number(VIET_YEN, [THUA_NN, THUA_O]) == 'KH2959.07777.12.45-12.46'


def test_so_bien_nhan_thieu_mau_tra_none():
    assert create_receipt_number({'ma_dvhc': '07519', 'so_bien_nhan': {'mau': None}}, [THUA_NN]) is None
    assert create_receipt_number({'ma_dvhc': '07519', 'so_bien_nhan': {'mau': 'KH2959'}}, [THUA_NN]) is None


def test_mdsd_dat_o_giu_ont_va_doi_odt():
    assert change_residential_land_use('ONT', CAM_LY) == 'ONT'
    assert change_residential_land_use('ONT+CLN', CAM_LY) == 'ONT+CLN'
    assert change_residential_land_use('ONT', VIET_YEN) == 'ODT'
    assert change_residential_land_use('ONT+CLN', VIET_YEN) == 'ODT'
    assert change_residential_land_use('LUC', VIET_YEN) == 'LUC'


def test_hang_cua_tb_1_tb_2_chu_2_thua_ra_5_hang():
    hang = notice_row(_tb(chu=[CHU_NAM_1985, CHU_NU_1990], thua=[THUA_NN, THUA_O]), CAM_LY)
    assert [h['dong'] for h in hang] == ['Người nộp', 'Chủ 1', 'Chủ 2', 'Thửa 1', 'Thửa 2']
    assert hang[0]['soBienNhan'] == 'KH2959.07519.12.45' and hang[0]['hoTen'] == 'Nguyễn Văn Mẫu'
    assert hang[3]['soTo'] == '12' and hang[3]['dienTich'] == '56.5' and hang[4]['mdsd'] == 'ONT'
    assert all(set(h) == {k for k, _ in EXPORT_COLUMN} for h in hang)


def test_thieu_ngay_sinh_van_xuat_nhung_co_can_xem():
    tb = _tb(chu=[{**CHU_NAM_1985, 'ngaySinh': ''}])
    assert check_notice(tb, CAM_LY, set(), set()) == []
    assert 'Cần xem: chưa có ngày sinh' in notice_row(tb, CAM_LY)[0]['ghiChu']


def test_thieu_dien_tich_va_thieu_so_thua_bi_loai():
    tb = _tb(thua=[{**THUA_NN, 'dienTich': ''}])
    assert any('diện tích' in x for x in check_notice(tb, CAM_LY, set(), set()))
    tb = _tb(thua=[{**THUA_NN, 'soThua': ''}])
    assert any('số thửa' in x for x in check_notice(tb, CAM_LY, set(), set()))
    tb = _tb(thua=[{**THUA_NN, 'dienTich': '56,5'}])   # dấu phẩy: sai, sửa ở nguồn
    assert any('diện tích' in x for x in check_notice(tb, CAM_LY, set(), set()))
    tb = _tb(thua=[{**THUA_NN, 'mdsd': ''}])
    assert any('MĐSD' in x for x in check_notice(tb, CAM_LY, set(), set()))


def test_cccd_sai_dinh_dang_va_nam_sinh_khong_khop_bi_loai():
    tb = _tb(chu=[{**CHU_NAM_1985, 'soGiayTo': '12345'}])
    assert any('9 hoặc 12' in x for x in check_notice(tb, CAM_LY, set(), set()))
    tb = _tb(chu=[{**CHU_NAM_1985, 'namSinh': '1990'}])   # CCCD ...085... là sinh 1985
    assert any('năm sinh không khớp' in x for x in check_notice(tb, CAM_LY, set(), set()))
    tb = _tb(chu=[{**CHU_NAM_1985, 'gioiTinh': 'Nữ'}])    # chữ số thứ 4 = 0 là Nam
    assert any('giới tính không khớp' in x for x in check_notice(tb, CAM_LY, set(), set()))


def test_trung_so_tb_trong_dot_va_trung_dot_truoc_bi_loai():
    tb = _tb()
    assert any('trùng số TB' in x for x in check_notice(tb, CAM_LY, {'1'}, set()))
    truoc = {('001085012345', (('12', '45'),))}
    assert any('đợt trước' in x for x in check_notice(tb, CAM_LY, set(), truoc))


def test_chia_phan_can_theo_so_thua_giu_thu_tu():
    ds = [_tb(str(i), thua=[THUA_NN] * n) for i, n in enumerate([1, 5, 1, 5], 1)]
    phan = split_parts(ds, 2)
    assert [[t['tb'] for t in p] for p in phan] == [['1', '2'], ['3', '4']]   # 6 thửa / 6 thửa
    assert [sum(len(t['thua']) for t in p) for p in phan] == [6, 6]
    with pytest.raises(ValueError):
        split_parts(ds, 5)


def test_xuat_dot_dau_ra_csv_bom_giu_so_0_dau_va_danh_sach():
    ds = [_tb('1', thua=[THUA_NN, THUA_O]), _tb('2', chu=[CHU_NU_1990], thua=[THUA_O_CLN]),
          _tb('3', thua=[{**THUA_NN, 'dienTich': ''}])]
    bao_cao = export_batch(ds, CAM_LY, 'Mau 01-12', 2, '/tmp/vbdlis-phase2-test')
    assert bao_cao['so_tb'] == 2 and bao_cao['so_thua'] == 3 and bao_cao['so_tb_khong_xuat'] == 1
    assert [p['so_tb'] for p in bao_cao['phan']] == [1, 1]
    assert bao_cao['tb_khong_xuat'][0]['tb'] == '3'
    van_ban = open('/tmp/vbdlis-phase2-test/du-lieu-Mau-01-12-Phan-1.csv', encoding='utf-8').read()
    assert van_ban.startswith('\ufeffTB,Dòng,Họ tên')
    doc = list(csv.reader(io.StringIO(van_ban)))
    assert doc[1][7] == '001085012345' and doc[3][10] == '56.5'   # số 0 đầu + dấu chấm giữ nguyên
    assert 'ONT+CLN' in open('/tmp/vbdlis-phase2-test/du-lieu-Mau-01-12-Phan-2.csv',
                             encoding='utf-8').read()
    ds_csv = open('/tmp/vbdlis-phase2-test/danh-sach-Mau-01-12.csv', encoding='utf-8').read()
    assert 'KH2959.07519.12.45' in ds_csv and 'KH2959.07519.12.47' in ds_csv


def test_viet_csv_trung_hoa_o_cong_thuc():
    # #1030: ô bắt đầu = + - @ (kể cả sau khoảng trắng/tab) thành chữ; số âm hợp lệ giữ nguyên
    cot = [('a', 'A'), ('b', 'B')]
    hang = [{'a': x, 'b': 'Nguyễn Văn A'} for x in
            ('=2+5', '+cmd', '@SUM(A1:A9)', '-2+5', ' =HYPERLINK("x")', '\t=DDE', '-5', '-1,5', '56.5', '')]
    doc = list(csv.reader(io.StringIO(write_csv(hang, cot))))
    assert [r[0] for r in doc[1:]] == ["'=2+5", "'+cmd", "'@SUM(A1:A9)", "'-2+5", "' =HYPERLINK(\"x\")",
                                        "'\t=DDE", '-5', '-1,5', '56.5', '']
    assert all(r[1] == 'Nguyễn Văn A' for r in doc[1:])


def test_xuat_dot_khong_tb_nao_duoc_thi_loi():
    with pytest.raises(ValueError, match='không có TB nào xuất được'):
        export_batch([_tb(thua=[])], CAM_LY, 'Rong', 1, '/tmp/vbdlis-phase2-test')


def test_clean_batch_name_lam_sach_ten_dot():
    # #1041: tên đợt tự do không đi thẳng vào tên file (dấu, khoảng trắng, ký tự cấm, ../)
    assert clean_batch_name('Cẩm Lý 01-12') == 'Cam-Ly-01-12'
    assert clean_batch_name('Đợt 1: Việt/Yên*?') == 'Dot-1-Viet-Yen'
    assert clean_batch_name('../../etc') == 'etc'
    assert clean_batch_name('  --..--  ') == 'dot'
    assert clean_batch_name('') == 'dot'
    assert clean_batch_name('Cam-Ly-01-12') == 'Cam-Ly-01-12'   # tên đã sạch giữ nguyên
    assert len(clean_batch_name('x' * 200)) == 60


def test_xuat_dot_ten_dot_ban_thi_ten_file_sach_bao_cao_giu_ten_goc(tmp_path):
    bao_cao = export_batch([_tb('1', thua=[THUA_NN])], CAM_LY, 'Cẩm Lý 01/12', 1, tmp_path)
    assert bao_cao['dot'] == 'Cẩm Lý 01/12'
    assert bao_cao['phan'][0]['tep'] == 'du-lieu-Cam-Ly-01-12-Phan-1.csv'
    assert bao_cao['danh_sach'] == 'danh-sach-Cam-Ly-01-12.csv'
    assert bao_cao['khong_xuat'] == 'khong-xuat-Cam-Ly-01-12.csv'
    assert (tmp_path / bao_cao['phan'][0]['tep']).is_file()


def test_cli_export_keeps_vietnamese_flags_and_exit_codes(tmp_path, capsys):
    # #1045: internal names are English, but the CLI contract stays Vietnamese.
    spec = importlib.util.spec_from_file_location(
        'vbdlis_export_cli', Path(__file__).resolve().parents[2] / 'scripts' / 'vbdlis_xuat_du_lieu.py')
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    notices = tmp_path / 'ds.json'
    config = tmp_path / 'cau-hinh.json'
    notices.write_text(json.dumps([_tb('1')]), encoding='utf-8')
    config.write_text(json.dumps({'cau_hinh': CAM_LY}), encoding='utf-8')
    assert cli.main(['--tu-json', str(notices), '--cau-hinh', str(config), '--dot', 'Mau 01-12',
                     '--phan', '1', '--ra', str(tmp_path / 'ra')]) == 0
    assert 'Đợt Mau 01-12: 1 TB, 1 thửa, 0 TB không xuất' in capsys.readouterr().out
    assert (tmp_path / 'ra' / 'du-lieu-Mau-01-12-Phan-1.csv').is_file()
    notices.write_text(json.dumps([_tb('1', thua=[])]), encoding='utf-8')
    assert cli.main(['--tu-json', str(notices), '--cau-hinh', str(config), '--dot', 'Rong',
                     '--ra', str(tmp_path / 'ra2')]) == 2
    assert 'không có TB nào xuất được' in capsys.readouterr().err
