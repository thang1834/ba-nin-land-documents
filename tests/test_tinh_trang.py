"""Whole-pipeline status report: runs on an empty tree and on a tree with fake stage 1 results + tracker."""

import json

import openpyxl

from conftest import load_script


def test_tinh_trang_empty_and_partial(tmp_path):
    import config
    status = load_script('tinh_trang.py')
    text = status.build(tmp_path)
    assert 'chưa chọn địa bàn' in text                                   # no data/cau_hinh.json yet
    config.create_locality('t', 'p', root=tmp_path)
    config.save_locality('t/p', root=tmp_path)
    paths = config.paths(tmp_path, 't/p')
    text = status.build(tmp_path)
    assert 'địa bàn `t/p`' in text
    assert 'Bước 1 Phân loại | **Chưa chạy**' in text and 'Bước 4 OCR | **Chưa chạy**' in text
    assert 'Đặt Excel của tổ vào `dau_vao/excel/`' in text and 'Đặt PDF/ZIP' in text

    # Excel + stage 1 results + an untouched tracker -> next step is entering the tracker
    (paths['INPUT_EXCEL'] / 'to_a.xlsx').write_bytes(b'')
    run = config.batch_folder('dot1', paths['BATCH_DIR'])['CLASSIFICATION']
    run.mkdir(parents=True)
    openpyxl.Workbook().save(run / 'PHAN_LOAI_DAT.xlsx')
    (run / 'phan_loai.json').write_text(json.dumps({'buoc': {'gop': {'sau_gop': 10}, 'thu_hoi': {'loai': 1}, 'ubnd': {'tach': 2},
                                                              'da_xu_ly': {'loai': 3}, 'phan_loai': {'Đất ở': {'tong': 4, 'co_chu': 3, 'chua_co_chu': 1}}},
                                                    'ket_qua': {'tong_hop': 4, 'can_ra_soat': 0}}), encoding='utf-8')
    tracker_dir = paths['TRACKING_DIR']
    tracker_dir.mkdir(parents=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'THEO DÕI'
    ws.append(['STT', 'Mã tờ-thửa', 'Xác minh chủ', 'Tình trạng cấp GCN', 'Chủ sử dụng xác minh'])
    ws.append([1, '1_1', 'Chưa xác minh', 'Chưa xác minh', None])
    ws.append([2, '1_2', 'Đã xác minh', 'Chưa cấp', 'Nguyễn Văn A'])               # tracker since 06/11/2026: no CCCD / address / co-user needed
    wb.create_sheet('Xung đột nguồn').append(['Mã tờ-thửa'])
    wb.save(tracker_dir / 'THEO_DOI_GCN.xlsx')
    text = status.build(tmp_path)
    assert 'TỔNG HỢP **4**' in text and 'đủ điều kiện làm đơn **1**' in text
    # Stage 3 (bulk Word forms) removed 16/11/2026: next is the tracker, forms are made per person on the entry page
    assert 'Chủ sử dụng xác minh: 1' in text and 'Bước 3' not in text
    assert 'Nhập sổ theo dõi (trang Sổ theo dõi): còn 1 thửa chưa xác minh chủ' in text and 'trang Nhập đơn đăng ký' in text


def test_stage5_reads_check_file_of_newest_report(tmp_path):
    """Stage 5: one log/<report name>_kiem.json per report; reports exported before 24/10/2026 only have the shared kiem_bao_cao.json."""
    import os
    import config
    status = load_script('tinh_trang.py')
    config.create_locality('t', 'p', root=tmp_path)
    paths = config.paths(tmp_path, 't/p')
    run_paths = config.batch_folder('p1', paths['BATCH_DIR'])
    run_paths['REPORT'].mkdir(parents=True)
    run_paths['LOG'].mkdir(parents=True)
    old_report = run_paths['REPORT'] / 'BaoCao_ThuThap_OCR_20-10-2026.xlsx'
    old_report.write_bytes(b'')
    (run_paths['LOG'] / 'kiem_bao_cao.json').write_text(json.dumps({'dong': 3, 'kiem_cong_thuc': {'dat': True, 'loi': []}}), encoding='utf-8')
    result = status.stage5(paths)
    assert result[0]['batch_id'] == 'p1' and result[0]['rows'] == 3 and result[0]['passed'] is True

    new_report = run_paths['REPORT'] / 'BaoCao_ThuThap_OCR_24-10-2026_14h05.xlsx'
    new_report.write_bytes(b'')
    timestamp = old_report.stat().st_mtime + 60
    os.utime(new_report, (timestamp, timestamp))
    (run_paths['LOG'] / f'{new_report.stem}_kiem.json').write_text(json.dumps({'dong': 7, 'kiem_cong_thuc': {'dat': False, 'loi': ['#REF!']}}),
                                                       encoding='utf-8')
    result = status.stage5(paths)
    assert result[0]['file'] == new_report and result[0]['rows'] == 7 and result[0]['passed'] is False and result[0]['errors'] == ['#REF!']
