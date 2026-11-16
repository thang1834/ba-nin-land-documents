"""Báo cáo tình trạng toàn trình: chạy được trên thư mục trống và trên thư mục có kết quả Bước 1 + sổ theo dõi giả."""

import json

import openpyxl

from conftest import load_script


def test_tinh_trang_empty_and_partial(tmp_path):
    import config
    tt = load_script('tinh_trang.py')
    text = tt.build(tmp_path)
    assert 'chưa chọn địa bàn' in text                                   # chưa có data/cau_hinh.json
    config.tao_dia_ban('t', 'p', root=tmp_path)
    config.luu_dia_ban('t/p', root=tmp_path)
    dd = config.duong_dan(tmp_path, 't/p')
    text = tt.build(tmp_path)
    assert 'địa bàn `t/p`' in text
    assert 'Bước 1 Phân loại | **Chưa chạy**' in text and 'Bước 4 OCR | **Chưa chạy**' in text
    assert 'Đặt Excel của tổ vào `dau_vao/excel/`' in text and 'Đặt PDF/ZIP' in text

    # Có Excel + kết quả Bước 1 + sổ theo dõi chưa nhập gì → bước tiếp là nhập sổ
    (dd['INPUT_EXCEL'] / 'to_a.xlsx').write_bytes(b'')
    run = config.thu_muc_dot('dot1', dd['DOT_DIR'])['PHAN_LOAI']
    run.mkdir(parents=True)
    openpyxl.Workbook().save(run / 'PHAN_LOAI_DAT.xlsx')
    (run / 'phan_loai.json').write_text(json.dumps({'buoc': {'gop': {'sau_gop': 10}, 'thu_hoi': {'loai': 1}, 'ubnd': {'tach': 2},
                                                              'da_xu_ly': {'loai': 3}, 'phan_loai': {'Đất ở': {'tong': 4, 'co_chu': 3, 'chua_co_chu': 1}}},
                                                    'ket_qua': {'tong_hop': 4, 'can_ra_soat': 0}}), encoding='utf-8')
    td = dd['THEO_DOI_DIR']
    td.mkdir(parents=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'THEO DÕI'
    ws.append(['STT', 'Mã tờ-thửa', 'Xác minh chủ', 'Tình trạng cấp GCN', 'Chủ sử dụng xác minh'])
    ws.append([1, '1_1', 'Chưa xác minh', 'Chưa xác minh', None])
    ws.append([2, '1_2', 'Đã xác minh', 'Chưa cấp', 'Nguyễn Văn A'])               # sổ 06/11/2026: không cần CCCD / địa chỉ / đồng sử dụng
    wb.create_sheet('Xung đột nguồn').append(['Mã tờ-thửa'])
    wb.save(td / 'THEO_DOI_GCN.xlsx')
    text = tt.build(tmp_path)
    assert 'TỔNG HỢP **4**' in text and 'đủ điều kiện làm đơn **1**' in text
    # Bước 3 (đơn Word hàng loạt) gỡ 16/11/2026: bước tiếp là nhập sổ, đơn làm từng người ở trang Nhập đơn đăng ký
    assert 'Chủ sử dụng xác minh: 1' in text and 'Bước 3' not in text
    assert 'Nhập sổ theo dõi (trang Sổ theo dõi): còn 1 thửa chưa xác minh chủ' in text and 'trang Nhập đơn đăng ký' in text


def test_stage5_doc_file_kiem_cua_bao_cao_moi_nhat(tmp_path):
    """Bước 5: mỗi báo cáo một file log/<tên báo cáo>_kiem.json; báo cáo xuất trước 24/10/2026 chỉ có kiem_bao_cao.json chung."""
    import os
    import config
    tt = load_script('tinh_trang.py')
    config.tao_dia_ban('t', 'p', root=tmp_path)
    dd = config.duong_dan(tmp_path, 't/p')
    td = config.thu_muc_dot('p1', dd['DOT_DIR'])
    td['BAO_CAO'].mkdir(parents=True)
    td['LOG'].mkdir(parents=True)
    cu = td['BAO_CAO'] / 'BaoCao_ThuThap_OCR_20-10-2026.xlsx'
    cu.write_bytes(b'')
    (td['LOG'] / 'kiem_bao_cao.json').write_text(json.dumps({'dong': 3, 'kiem_cong_thuc': {'dat': True, 'loi': []}}), encoding='utf-8')
    s = tt.stage5(dd)
    assert s[0]['batch_id'] == 'p1' and s[0]['dong'] == 3 and s[0]['dat'] is True

    moi = td['BAO_CAO'] / 'BaoCao_ThuThap_OCR_24-10-2026_14h05.xlsx'
    moi.write_bytes(b'')
    t = cu.stat().st_mtime + 60
    os.utime(moi, (t, t))
    (td['LOG'] / f'{moi.stem}_kiem.json').write_text(json.dumps({'dong': 7, 'kiem_cong_thuc': {'dat': False, 'loi': ['#REF!']}}),
                                                       encoding='utf-8')
    s = tt.stage5(dd)
    assert s[0]['file'] == moi and s[0]['dong'] == 7 and s[0]['dat'] is False and s[0]['loi'] == ['#REF!']
