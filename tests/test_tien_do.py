"""Lớp core/tien_do.py (trang Tiến độ): số liệu từng địa bàn / từng thôn, việc tiếp theo, sự kiện có mốc giờ gom theo tuần / tháng, mốc
chụp hàng ngày — trên cây dữ liệu giả."""

import json
import sys
from datetime import date, datetime
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import tien_do as TD  # noqa: E402


def _ra_soat(path, trang_thai):
    """Bảng rà soát giả: sheet 'Rà soát' với cột Trạng thái rà soát theo danh sách (None = ô trống)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = TD.REVIEW_SHEET
    ws.append(['ID dòng', 'Mã hồ sơ', TD.STATUS_COLUMN, 'H · Họ và tên'])
    for i, tt in enumerate(trang_thai):
        ws.append([f'HS{i}#1', f'HS{i}', tt, 'A'])
    ws.append([None, None, None, None])
    wb.create_sheet('Hồ sơ').append(['Mã hồ sơ', 'GCN', 'GT'])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def _so(path, dong, ocr=()):
    """Sổ theo dõi giả: THEO DÕI + HỒ SƠ OCR với ba cột trang Tiến độ đếm; dong / ocr = [(Đã thu GCN, Đơn ĐKĐĐ, Hồ sơ GCN/GT)]."""
    wb = openpyxl.Workbook()
    for ten, ds in ((TD.TRACKER_SHEETS[0], dong), (TD.TRACKER_SHEETS[1], ocr)):
        ws = wb.create_sheet(ten)
        ws.append(['STT', 'Mã tờ-thửa', 'Đã thu GCN', 'Đơn ĐKĐĐ', 'Hồ sơ GCN/GT', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)'])
        for i, (thu, don, hs) in enumerate(ds):
            ws.append([i + 1, f'1_{i}', thu, don, hs, 'Xã Cũ B', 99])
    del wb['Sheet']
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def _phien_ocr(dd, ma, don_vi, lan_chay, trang_thai, bao_cao=(), tong_ket=True):
    """Phiên Bước 4 giả: tong_ket.json (lan_chay, ho_so, don_vi), ho_so/<Mã>/, ra_soat.xlsx, báo cáo Bước 5 + _kiem.json."""
    td = TD.config.batch_folder(ma, dd['BATCH_DIR'])
    n = sum(h for _, h in lan_chay)
    for i in range(n):
        (td['DOSSIER'] / f'HS{i}').mkdir(parents=True, exist_ok=True)
    if tong_ket:
        td['SUMMARY'].write_text(json.dumps({'batch_id': ma, 'don_vi': don_vi, 'ho_so': n, 'ocr_ket_thuc': lan_chay[-1][0],
                                              'lan_chay': [{'thoi_gian': g, 'ho_so_moi': h} for g, h in lan_chay]}), encoding='utf-8')
    else:                                       # đang chạy: mới có manifest (Bước 4 ghi lan_chay vào đó trước khi tổng kết)
        td['MANIFEST'].write_text(json.dumps({'batch_id': ma, 'don_vi': don_vi,
                                              'lan_chay': [{'thoi_gian': g, 'ho_so_moi': h} for g, h in lan_chay]}), encoding='utf-8')
    if trang_thai is not None:
        _ra_soat(td['REVIEW'], trang_thai)
    for ten, gio, dong, dat in bao_cao:
        td['REPORT'].mkdir(parents=True, exist_ok=True)
        (td['REPORT'] / f'{ten}.xlsx').write_bytes(b'x')
        (td['REPORT'] / f'{ten}_recalc_check.xlsx').write_bytes(b'x')         # bản kiểm công thức: không phải báo cáo
        if gio is not None:
            td['LOG'].mkdir(parents=True, exist_ok=True)
            (td['LOG'] / f'{ten}_kiem.json').write_text(json.dumps({'thoi_gian': gio, 'dong': dong, 'kiem_cong_thuc': {'dat': dat}}),
                                                        encoding='utf-8')
    return td


def _phan_loai_xlsx(path):
    """PHAN_LOAI_DAT.xlsx giả: tiêu đề dòng 2; mỗi sheet một tờ (Mã tờ-thửa <tờ>_<i>): có chủ Ở tờ 1 × 20 / NN tờ 2 × 50; cần quy chủ Ở
    tờ 3 × 10 (2 có Thông tin chủ, 1 "#N/A", 1 "Vắng chủ"), NN tờ 4 × 10 (1 có Tên chủ trong file), UBND tờ 5 × 10 (3 "UBND"), Khác tờ 6 × 10
    (6 có Thông tin chủ) → 110 thửa, 70 có chủ, 40 cần quy chủ, 12 đã quy chủ trong file (+1 4_1 từ nhật ký, 3_2 xóa Tên chủ nhưng còn
    Thông tin chủ)."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    def sheet(ten, tien_to, n, chu=()):
        ws = wb.create_sheet(ten)
        ws.append(['', 'Thửa đất'])
        ws.append(['STT', 'Mã tờ-thửa', 'Thông tin chủ', 'Tên chủ', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)'])
        for i in range(1, n + 1):
            tt, tc = dict(chu).get(i, ('', ''))
            ws.append([i, f'{tien_to}_{i}', tt, tc, 'Xã Cũ A', int(tien_to) + 10])      # tờ 3 cấp = tờ 2 cấp + 10 (trước quy đổi)
    sheet('TỔNG HỢP', '9', 3)
    sheet('Đất ở - Có chủ', '1', 20)
    sheet('NN - Có chủ', '2', 50)
    sheet('Đất ở - Chưa có chủ', '3', 10, {1: ('Nguyễn A', ''), 2: ('Trần B', 'Trần B'), 3: ('#N/A', ''), 4: ('Vắng chủ', '')})
    sheet('NN - Chưa có chủ', '4', 10, {5: ('', 'Phạm D')})
    sheet('Đất UBND', '5', 10, {1: ('UBND', ''), 2: ('UBND', ''), 3: ('đường', '')})
    sheet('Đất khác', '6', 10, {i: ('Miếu', '') for i in range(1, 7)})
    wb.save(path)


def _dia_ban_gia(cfg, root):
    dd = TD.locality_paths('t/p', root)
    (dd['VILLAGE_PATH']).write_text(json.dumps({'thon': ['An Đức', 'Chợ Sa', 'Tứ Sơn'], 'to_ban_do': {'An Đức': ['1', '3'], 'Chợ Sa': ['2']},
                                             'thon_cu': {'An Đức': {'Triệu': ['27', '26', '34'], 'Bưởi': []}}},
                                            ensure_ascii=False), encoding='utf-8')    # tờ của thôn (09/11/2026): tờ 4, 5, 6 chưa gán; thôn cũ (11/11)
    for thon, so in (('An Đức', 4), ('Chợ Sa', 2), ('_cu_bo', 3)):
        for i in range(so):
            (dd['INPUT_DOSSIER'] / thon / f'HS{i}').mkdir(parents=True, exist_ok=True)
    (dd['INPUT_DOSSIER'] / 'An Đức' / 'roi.pdf').write_bytes(b'%PDF')                       # PDF rời: không tính là hồ sơ
    _phien_ocr(dd, 'ocr_an_duc', 'An Đức', [('2026-10-28T10:00:00', 2), ('2026-11-03T09:00:00', 1)],
               [TD.CHECKED, TD.CHECKED, TD.UNCHECKED, TD.EXCLUDED, None],
               bao_cao=[('BaoCao_ThuThap_OCR_an_duc_30-10-2026_08h00', '2026-10-30T08:00:00', 2, True)])
    _phien_ocr(dd, 'ocr_cho_sa', 'Chợ Sa', [('2026-11-04T09:00:00', 2)], [TD.CHECKED, TD.CHECKED],
               bao_cao=[('BaoCao_ThuThap_OCR_cho_sa_05-11-2026_07h30', None, None, None)])      # không có file kiểm: giờ theo tên file
    _phien_ocr(dd, 'ddk_an_duc', 'An Đức', [('2026-11-05T20:00:00', 1)], [TD.UNCHECKED])
    _phien_ocr(dd, 'ocr_dang_chay', 'Tứ Sơn', [('2026-11-06T08:00:00', 1)], None, tong_ket=False)   # chưa có total_result: đang chạy
    pl = TD.config.batch_folder('phien_1', dd['BATCH_DIR'])['CLASSIFICATION']
    pl.mkdir(parents=True)
    _phan_loai_xlsx(pl / cfg.CLASSIFICATION_FILE)
    import quy_chu                                                       # quy chủ trên bản đồ chưa ghi file: nhật ký phủ lên
    quy_chu.write_journal(dd['MAP_JOURNAL'], [{'Mã tờ-thửa': '4_1', 'Cột': 'Tên chủ', 'Cũ': '', 'Mới': 'Lê Văn C'},
                                               {'Mã tờ-thửa': '3_2', 'Cột': 'Tên chủ', 'Cũ': 'Trần B', 'Mới': ''}])
    (pl / 'phan_loai.json').write_text(json.dumps({'tdp': 'Cả xã', 'thoi_gian': '2026-10-20T15:00:00', 'ket_qua': {'tong_hop': 100, 'ubnd': 10},
                                                   'buoc': {'phan_loai': {'Đất ở': {'tong': 30, 'co_chu': 20, 'chua_co_chu': 10},
                                                                          'Đất nông nghiệp': {'tong': 60, 'co_chu': 50, 'chua_co_chu': 10},
                                                                          'Đất khác': {'tong': 10, 'co_chu': 6, 'chua_co_chu': 4}}}}),
                                       encoding='utf-8')
    _so(dd['TRACKING_PATH'], [('Đã thu GCN', '', 'HS0'), ('Chưa', 'CHUACOGIAY_1', ''), ('Chưa', '', '')], ocr=[('Đã thu GCN', '', 'HS1')])
    return dd


@pytest.fixture
def dia_ban_gia(dia_ban_tam, tmp_path):
    return dia_ban_tam, _dia_ban_gia(dia_ban_tam, tmp_path)


def test_dem_trang_thai_va_so(dia_ban_gia):
    cfg, dd = dia_ban_gia
    rs = TD.review_status_counts(dd['BATCH_DIR'] / 'ocr_an_duc' / 'ra_soat.xlsx')
    assert rs == {TD.CHECKED: 2, TD.UNCHECKED: 2, TD.EXCLUDED: 1, 'dong': 5}         # ô trống = Chưa kiểm, dòng trống bỏ
    assert TD.review_status_counts(dd['BATCH_DIR'] / 'khong_co.xlsx')['dong'] == 0
    so = TD.tracker_counts(dd['TRACKING_PATH'])
    assert (so['so_thua'], so['da_thu_gcn'], so['don_da_nop'], so['ho_so_gcn']) == (3, 1, 1, 1) and so['luc']   # chỉ sheet THEO DÕI
    assert so['ngoai'] == {'so_thua': 1, 'da_thu_gcn': 1}                      # sheet HỒ SƠ OCR: ngoài danh sách phân loại, tính riêng
    assert TD.tracker_counts(dd['TRACKING_DIR'] / 'khong.xlsx') is None


def test_cac_phien_va_theo_thon(dia_ban_gia):
    cfg, dd = dia_ban_gia
    phien = {p['ma']: p for p in TD.list_sessions(dd)}
    assert set(phien) == {'ocr_an_duc', 'ocr_cho_sa', 'ddk_an_duc', 'ocr_dang_chay', 'phien_1'}
    p = phien['ocr_an_duc']
    assert p['loai'] == 'ocr' and p['don_vi'] == 'An Đức' and p['ho_so'] == 3 and len(p['lan_chay']) == 2
    assert p['ocr_luc'] == datetime(2026, 11, 3, 9) and p['ra_soat']['dong'] == 5
    assert [(b['file'].stem, b['luc'], b['dong'], b['dat']) for b in p['bao_cao']] == \
        [('BaoCao_ThuThap_OCR_an_duc_30-10-2026_08h00', datetime(2026, 10, 30, 8), 2, True)]       # bỏ _recalc_check
    assert phien['ocr_cho_sa']['bao_cao'][0]['luc'] == datetime(2026, 11, 5, 7, 30)                  # giờ trong tên file
    assert phien['ocr_cho_sa']['bao_cao'][0]['dat'] is None
    # giờ trong tên báo cáo: mẫu ISO mới và mẫu cũ đều đọc được (#1041), ngày không thật → None
    assert TD.report_time_from_name('BaoCao_ThuThap_OCR_cho_sa_2026-11-05_0730') == datetime(2026, 11, 5, 7, 30)
    assert TD.report_time_from_name('BaoCao_ThuThap_OCR_cho_sa_05-11-2026_07h30') == datetime(2026, 11, 5, 7, 30)
    assert TD.report_time_from_name('BaoCao_2026-02-31_0905') is None and TD.report_time_from_name('BaoCao') is None
    assert phien['ddk_an_duc']['loai'] == 'ddk' and phien['ocr_dang_chay']['dang_chay'] and phien['ocr_dang_chay']['ho_so'] == 1
    assert phien['phien_1']['loai'] == 'phan_loai' and phien['phien_1']['phan_loai'] == {'luc': datetime(2026, 10, 20, 15), 'so_thua': 110, 'co_chu': 70, 'can_quy_chu': 40}
    # người dùng chốt 09/11/2026: thửa Bước 1 tính cả UBND (tong_hop 100 + ubnd 10); có chủ = Ở + NN có chủ; cần quy chủ = còn lại
    assert TD._step1_parcels({'ket_qua': {'tong_hop': 5}}) == {'so_thua': 5, 'co_chu': None, 'can_quy_chu': None}     # log cũ
    assert TD._step1_parcels({}) == {'so_thua': None, 'co_chu': None, 'can_quy_chu': None}

    thon = {r['thon']: r for r in TD.hamlet_rows(dd)}
    assert list(thon) == ['An Đức', 'Chợ Sa', 'Tứ Sơn']                   # thứ tự thon.json; _cu_bo không phải thôn
    a = thon['An Đức']
    assert (a['ho_so'], a['da_ocr'], a['dong'], a['da_kiem'], a['chua_kiem'], a['loai_bo'], a['so_bao_cao']) == (4, 3, 5, 2, 2, 1, 1)
    assert a['don'] == {'ho_so': 1, 'dong': 1, 'da_kiem': 0, 'chua_kiem': 1, 'bao_cao': None} and a['phien'] == ['ddk_an_duc', 'ocr_an_duc']
    assert a['viec'].startswith('1 hồ sơ mới chưa OCR — chạy Bước 4. Rà soát 2 dòng Chưa kiểm ở trang Rà soát OCR. Bảng rà soát sửa sau')
    c = thon['Chợ Sa']
    assert (c['ho_so'], c['da_ocr'], c['chua_kiem']) == (2, 2, 0) and c['bao_cao']['dat'] is None
    assert c['viec'].startswith('Bảng rà soát sửa sau lần xuất báo cáo')     # ra_soat.xlsx vừa ghi (mtime hôm nay) > báo cáo 05/11
    assert thon['Tứ Sơn']['dang_chay'] and thon['Tứ Sơn']['viec'].startswith('Bước 4 chưa xong')


def test_viec_tiep_theo():
    goc = {'dang_chay': False, 'ho_so': 3, 'da_ocr': 3, 'chua_kiem': 0, 'bao_cao': None, 'ra_soat_luc': None}
    assert TD.next_action({**goc, 'da_ocr': 0}) == '3 hồ sơ chưa OCR — chạy Bước 4 ở trang Chạy bước OCR.'
    assert TD.next_action({**goc, 'ho_so': 0, 'da_ocr': 0}) == 'Chưa có hồ sơ quét.'
    assert TD.next_action(goc) == 'Đã rà soát xong — xuất báo cáo Bước 5 ở trang Chạy bước OCR.'
    assert TD.next_action({**goc, 'chua_kiem': 2}) == 'Rà soát 2 dòng Chưa kiểm ở trang Rà soát OCR. Chưa xuất báo cáo — Bước 5 ở trang Chạy bước OCR.'
    bc = {'luc': datetime(2026, 11, 7, 8), 'dat': True}
    assert TD.next_action({**goc, 'bao_cao': bc, 'ra_soat_luc': datetime(2026, 11, 7, 7)}) == 'Báo cáo đạt — bàn giao file và thư mục hồ sơ.'
    assert TD.next_action({**goc, 'bao_cao': {**bc, 'dat': False}}).startswith('Báo cáo gần nhất chưa đạt')
    assert TD.next_action({**goc, 'bao_cao': bc, 'ra_soat_luc': datetime(2026, 11, 7, 9)}).startswith('Bảng rà soát sửa sau')
    assert 'bàn giao' not in TD.next_action({**goc, 'bao_cao': bc, 'chua_kiem': 1})       # còn dòng chưa kiểm: không bảo bàn giao
    for cau in (TD.next_action(goc), TD.next_action({**goc, 'da_ocr': 0})):
        assert '.py' not in cau and 'python' not in cau                     # không lộ lệnh / file code (03/11/2026)


def test_tinh_va_tong_quan(dia_ban_gia, tmp_path):
    cfg, dd = dia_ban_gia
    kq = TD.compute_progress('t/p', tmp_path)
    t = kq['tong']
    assert kq['dia_ban'] == 't/p' and kq['co_du_lieu'] and kq['ten']
    assert (t['thua_buoc1'], t['ho_so'], t['da_ocr'], t['dong'], t['da_kiem'], t['chua_kiem'], t['loai_bo']) == (110, 6, 6, 7, 4, 2, 1)
    assert (t['b1_co_chu'], t['b1_can_quy_chu'], t['b1_da_quy_chu']) == (70, 40, 13)
    # phân loại chi tiết từ file Bước 1 + nhật ký quy chủ (09/11/2026): cần quy chủ = chưa có chủ + UBND + khác; đã quy chủ = có tên ở
    # Thông tin chủ / Tên chủ (nhật ký mới hơn file: N_1 thêm, O_2 xóa Tên chủ nhưng Thông tin chủ còn), #N/A / Vắng chủ không tính
    pl = kq['phan_loai']
    assert [(r['nhom'], r['so_thua'], r['co_chu'], r['can_quy_chu'], r['da_quy_chu']) for r in pl['nhom']] == \
        [('Đất ở', 30, 20, 10, 2), ('Đất nông nghiệp', 60, 50, 10, 2), ('Đất UBND', 10, 0, 10, 3), ('Đất khác', 10, 0, 10, 6)]
    assert pl['tong'] == {'so_thua': 110, 'co_chu': 70, 'can_quy_chu': 40, 'da_quy_chu': 13}
    assert TD.classification_counts(tmp_path / 'khong_co.xlsx') is None
    # theo tờ / thôn (09/11/2026): thửa theo file Bước 1; 1_0 chỉ có trong sổ (HỒ SƠ OCR) → bảng 'ngoai' riêng, không cộng (người dùng
    # chốt); tờ 1, 3 → An Đức; tờ 2 → Chợ Sa; 4-6 chưa gán. Tờ 1: 20 thửa, 1_1 đã nộp đơn → còn thu hồ sơ 19; tờ 3: 8 còn quy chủ
    tt = kq['theo_to']
    to = {r['to']: r for r in tt['to']}
    assert [r['to'] for r in tt['to']] == ['1', '2', '3', '4', '5', '6']                 # TỔNG HỢP (tờ 9) không đếm
    assert (to['1']['thon'], to['1']['so_thua'], to['1']['con_quy_chu'], to['1']['da_thu_gcn'], to['1']['da_nop_don'], to['1']['con_ho_so']) == \
        ('An Đức', 20, 0, 0, 1, 19)
    assert (to['3']['con_quy_chu'], to['3']['con_ho_so'], to['4']['con_quy_chu'], to['5']['con_quy_chu'], to['6']['con_quy_chu'], to['6']['thon']) == \
        (8, 2, 8, 7, 4, '')
    assert to['1']['to3'] == {'Cũ A': ['11']} and TD.sheet3_text(to['1']['to3']) == 'Cũ A: 11'      # tờ 3 cấp trước quy đổi (09/11/2026)
    assert tt['thon_cu'] == {'An Đức': {'Triệu': ['27', '26', '34'], 'Bưởi': []}}                 # thôn cũ gộp vào thôn (11/11/2026)
    assert TD.old_hamlets_text(tt['thon_cu']['An Đức']) == 'Triệu: 26-27, 34\nBưởi' and TD.old_hamlets_text({}) == ''
    # tờ của thôn cũ là tờ 3 cấp của thôn (11/11/2026): An Đức gộp thêm tờ thôn Triệu — địa bàn t/p không có bảng quy đổi → xã ''
    assert tt['thon'][0]['to3'] == {'': ['26', '27', '34'], 'Cũ A': ['11', '13']} and tt['thon'][3]['to3'] == {'Cũ A': ['14', '15', '16']}
    assert TD.sheet3_text(tt['thon'][0]['to3']) == '26-27, 34; Cũ A: 11, 13' and to['1']['to3'] == {'Cũ A': ['11']}      # dòng tờ giữ nguyên
    # xã cũ của thôn cũ = mục quy đổi đưa nhiều tờ nhất vào tờ 2 cấp của thôn: Chiền (Đan Hội cũ, +176), Hòn Tròn (Cẩm Lý cũ, giữ số)
    qd = TD.config.SHEET_CONVERSION['bac_ninh/cam_ly']
    assert TD.add_old_hamlet_sheet3({'Đan Hội': ['59', '13']}, {'Hòn Tròn': ['70', '71'], 'Chiền': ['13', '14', '49'], 'Trống': []},
                               ['70', '71', '189', '190', '225', '235'], qd) == {'Cẩm Lý': ['70', '71'], 'Đan Hội': ['13', '14', '49', '59']}
    assert TD.add_old_hamlet_sheet3({}, {'Dăm': ['5', '6']}, ['134', '135'], qd) == {'Vũ Xá': ['5', '6']}
    assert TD.add_old_hamlet_sheet3({}, {'X': ['5']}, ['999'], qd) == {'': ['5']} and TD.add_old_hamlet_sheet3({'A': ['1']}, {}, ['1']) == {'A': ['1']}
    assert TD.sheet3_text({'': ['5', '6'], 'Đan Hội': ['18', '19', '22']}) == '5-6; Đan Hội: 18-19, 22' and TD.old_commune_name(' xã  Đan Hội ') == 'Đan Hội'
    assert [(r['thon'], r['to'], r['so_thua'], r['con_quy_chu'], r['da_thu_gcn'], r['da_nop_don'], r['con_ho_so']) for r in tt['thon']] == \
        [('An Đức', ['1', '3'], 30, 8, 0, 1, 21), ('Chợ Sa', ['2'], 50, 0, 0, 0, 50), ('Tứ Sơn', [], 0, 0, 0, 0, 0),
         ('', ['4', '5', '6'], 30, 19, 0, 0, 11)]
    assert tt['ngoai'] == {'to': [{'to': '1', 'thon': 'An Đức', 'so_thua': 1, 'da_thu_gcn': 1, 'da_nop_don': 0, 'to3': {'Cũ B': ['99']}}],
                           'thon': [{'thon': 'An Đức', 'to': ['1', '3'], 'to3': {'Cũ B': ['99']}, 'so_thua': 1, 'da_thu_gcn': 1, 'da_nop_don': 0}]}
    kq0 = TD.by_sheet_and_hamlet({}, {'7_1': {'gcn': True, 'don': False}}, {}, ['X'])
    assert kq0['to'] == [] and kq0['thon'] == [{'thon': 'X', 'to': [], 'to3': {}, 'so_thua': 0, 'con_quy_chu': 0, 'da_thu_gcn': 0,
                                               'da_nop_don': 0, 'con_ho_so': 0}]
    assert kq0['ngoai']['thon'] == [{'thon': '', 'to': ['7'], 'to3': {}, 'so_thua': 1, 'da_thu_gcn': 1, 'da_nop_don': 0}]
    assert (t['so_bao_cao'], t['thon_co_bao_cao'], t['so_thon'], t['don_ho_so'], t['don_chua_kiem']) == (2, 2, 3, 1, 1)
    assert (t['so_thua'], t['da_thu_gcn'], t['don_da_nop'], t['ngoai_so_thua'], t['ngoai_da_thu_gcn']) == (3, 1, 1, 1, 1)
    assert kq['cap_nhat'] >= datetime(2026, 11, 6, 8)
    cfg.create_locality('t', 'q', root=tmp_path)                                  # địa bàn trống: vẫn có dòng, không dữ liệu
    tq = {k['dia_ban']: k for k in TD.all_localities_progress(tmp_path)}
    assert set(tq) == {'t/p', 't/q'} and not tq['t/q']['co_du_lieu'] and tq['t/q']['so'] is None and tq['t/q']['cap_nhat'] is None
    assert tq['t/q']['tong']['da_thu_gcn'] is None and tq['t/q']['thon'] == []
    dv = TD.data_fingerprint('t/p', tmp_path)
    assert any(s.endswith('ra_soat.xlsx') for s, _ in dv) and all(isinstance(m, float) for _, m in dv)
    assert TD.data_fingerprint('t/q', tmp_path) != dv


def test_su_kien_gom_tuan_thang(dia_ban_gia, tmp_path):
    cfg, dd = dia_ban_gia
    kq = TD.compute_progress('t/p', tmp_path)
    sk = kq['su_kien']
    assert [e['luc'] for e in sk] == sorted(e['luc'] for e in sk)
    assert [(e['loai'], e['thon'], e['so']) for e in sk if e['loai'] == 'ocr'] == \
        [('ocr', 'An Đức', 2), ('ocr', 'An Đức', 1), ('ocr', 'Chợ Sa', 2), ('ocr', 'An Đức (đơn)', 1), ('ocr', 'Tứ Sơn', 1)]
    assert [(e['thon'], e['so']) for e in sk if e['loai'] == 'bao_cao'] == [('An Đức', 1), ('Chợ Sa', 1)]      # mỗi lần xuất = 1
    assert [(e['thon'], e['so']) for e in sk if e['loai'] == 'phan_loai'] == [('Cả xã', 110)]
    g = TD.group_events(sk, 'ocr', 'tuan', until=date(2026, 11, 8))
    assert g['ky'] == ['T44 · 26/10', 'T45 · 02/11'] and g['thon'] == ['An Đức', 'An Đức (đơn)', 'Chợ Sa', 'Tứ Sơn']
    assert len(g['bang']) == 8 and {(b['Kỳ'], b['Thôn']): b['Số'] for b in g['bang']}[('T45 · 02/11', 'An Đức')] == 1
    assert g['cong_don'] == [('T44 · 26/10', 2), ('T45 · 02/11', 7)]
    g = TD.group_events(sk, 'ocr', 'thang', until=date(2026, 12, 3))                     # tháng không có sự kiện vẫn có trên trục
    assert g['ky'] == ['10/2026', '11/2026', '12/2026'] and g['cong_don'] == [('10/2026', 2), ('11/2026', 7), ('12/2026', 7)]
    assert TD.group_events(sk, 'khong_co', 'tuan') is None
    assert TD.periods_between(date(2026, 12, 20), date(2027, 1, 5), 'thang') == [date(2026, 12, 1), date(2027, 1, 1)]
    assert TD.period_label(date(2026, 12, 28), 'tuan') == 'T53 · 28/12'
    assert TD.period_start(datetime(2026, 11, 8, 23), 'tuan') == date(2026, 11, 2)     # Chủ nhật thuộc tuần bắt đầu thứ Hai 02/11


def test_chup_moc_va_chuoi(dia_ban_gia, tmp_path):
    cfg, dd = dia_ban_gia
    kq = TD.compute_progress('t/p', tmp_path)
    f = TD.write_snapshot(kq, tmp_path, today=date(2026, 11, 2))
    assert f == TD.snapshot_dir(dd) / 'moc_2026-11-02.json'
    d = json.loads(f.read_text(encoding='utf-8'))
    assert d['tong']['da_kiem'] == 4 and d['tong']['da_thu_gcn'] == 1 and d['tong']['ngoai_da_thu_gcn'] == 1
    assert d['tong']['b1_da_quy_chu'] == 13                                              # mốc theo dõi quy chủ (09/11/2026)
    assert d['thon']['An Đức']['chua_kiem'] == 2 and d['luc']
    # ngày sau: đã kiểm tăng; cùng ngày ghi đè; file hỏng bỏ qua; địa bàn không dữ liệu không ghi
    kq['tong']['da_kiem'], kq['tong']['da_thu_gcn'] = 6, 5
    TD.write_snapshot(kq, tmp_path, today=date(2026, 11, 10))
    kq['tong']['da_kiem'] = 7
    TD.write_snapshot(kq, tmp_path, today=date(2026, 11, 10))
    (TD.snapshot_dir(dd) / 'moc_hong.json').write_text('x', encoding='utf-8')
    (TD.snapshot_dir(dd) / 'moc_2026-11-11.json').write_text('{', encoding='utf-8')
    assert TD.write_snapshot({**kq, 'co_du_lieu': False}, tmp_path) is None
    moc = TD.read_snapshots(dd)
    assert [n for n, _ in moc] == [date(2026, 11, 2), date(2026, 11, 10)] and moc[1][1]['tong']['da_kiem'] == 7
    ch = TD.snapshot_series(moc, 'tuan')
    assert [r['Ngày'] for r in ch['ngay']] == [date(2026, 11, 2), date(2026, 11, 10)]
    assert ch['ngay'][1]['Dòng đã kiểm'] == 7 and ch['ngay'][1]['Thửa đã thu GCN (sổ)'] == 5
    assert [(r['Kỳ'], r['Dòng đã kiểm'], r['Thửa đã thu GCN (sổ)']) for r in ch['ky']] == [('T45 · 02/11', 0, 0), ('T46 · 09/11', 3, 4)]
    ch = TD.snapshot_series(moc, 'thang')
    assert [(r['Kỳ'], r['Dòng đã kiểm']) for r in ch['ky']] == [('11/2026', 0)]       # cùng một tháng: chỉ mốc cuối
    assert TD.snapshot_series([], 'tuan') is None


def test_chup_moc_ghi_nguyen_tu(dia_ban_gia, tmp_path, monkeypatch):
    """Lỗi 10/11/2026: mốc ghi thẳng bằng write_text — lỗi giữa chừng (đĩa đầy, máy tắt) để lại moc_<ngày>.json cụt, doc_moc bỏ cả
    ngày đó (mất mốc đã chụp trước trong ngày). Nay ghi tạm + os.replace: bản cũ còn nguyên."""
    cfg, dd = dia_ban_gia
    kq = TD.compute_progress('t/p', tmp_path)
    f = TD.write_snapshot(kq, tmp_path, today=date(2026, 11, 10))
    cu = f.read_text(encoding='utf-8')
    that = Path.write_text

    def cut(self, s, *a, **k):
        that(self, s[:10], *a, **k)                                   # ghi được một đoạn rồi hỏng
        raise OSError(28, 'đĩa đầy')
    monkeypatch.setattr(Path, 'write_text', cut)
    kq['tong']['da_kiem'] = 99
    assert TD.write_snapshot(kq, tmp_path, today=date(2026, 11, 10)) is None
    monkeypatch.undo()
    assert f.read_text(encoding='utf-8') == cu and not list(f.parent.glob('*.tmp'))
    assert [n for n, _ in TD.read_snapshots(dd)] == [date(2026, 11, 10)]


def test_xlsx_hong_0_byte_khong_lam_vo_tinh(dia_ban_gia, tmp_path):
    """Lỗi 10/11/2026: xlsx 0 byte / hỏng → openpyxl ném zipfile.BadZipFile (không phải OSError / ValueError) — lọt qua mọi except,
    trang Tiến độ (và Báo cáo ngày, dùng chung các hàm đếm) vỡ cho MỌI địa bàn. Nay coi như file hỏng theo đúng docstring: đếm 0 / None."""
    cfg, dd = dia_ban_gia
    rs = dd['BATCH_DIR'] / 'ocr_an_duc' / 'ra_soat.xlsx'
    rs.write_bytes(b'')
    assert TD.review_status_counts(rs) == {TD.CHECKED: 0, TD.UNCHECKED: 0, TD.EXCLUDED: 0, 'dong': 0}
    dd['TRACKING_PATH'].write_bytes(b'PK\x03\x04 hong')
    assert TD.tracker_counts(dd['TRACKING_PATH'])['so_thua'] == 0
    pl = TD.config.batch_folder('phien_1', dd['BATCH_DIR'])['CLASSIFICATION'] / cfg.CLASSIFICATION_FILE
    pl.write_bytes(b'')
    assert TD.classification_counts(pl) is None
    dd['MAP_JOURNAL'].write_bytes(b'')                                # nhật ký quy chủ hỏng: phân loại tính không có nhật ký
    kq = TD.compute_progress('t/p', tmp_path)
    assert kq['co_du_lieu']


def test_ban_giao_theo_thon_viec_va_tong(dia_ban_gia, tmp_path):
    """Sổ bàn giao (14/11/2026): chưa có sổ → không có số bàn giao (None), câu việc như trước; có sổ → mỗi thôn Đã bàn giao (theo Thôn /
    Phiên của sổ) và Chờ bàn giao (hồ sơ có dòng Đã kiểm chưa trong sổ), câu "Còn N hồ sơ đã kiểm chờ bàn giao"; sổ hỏng → cảnh báo,
    không vỡ trang; dấu vết nhớ đệm có file sổ."""
    import ban_giao
    cfg, dd = dia_ban_gia
    kq = TD.compute_progress('t/p', tmp_path)
    c = {r['thon']: r for r in kq['thon']}['Chợ Sa']
    assert (c['da_ban_giao'], c['cho_ban_giao'], kq['tong']['da_ban_giao'], kq['loi_ban_giao']) == (None, None, None, '')
    so = ban_giao.ledger_path(dd)
    assert str(so) in {k for k, _ in TD.data_fingerprint('t/p', tmp_path)} or not so.exists()
    ban_giao.mark_report_handed_over(so, 'dot/ocr_cho_sa/bao_cao/a.xlsx', {'HS0': {'phien': 'ocr_cho_sa', 'thon': 'Chợ Sa'}}, date(2026, 11, 14))
    assert str(so) in {k for k, _ in TD.data_fingerprint('t/p', tmp_path)}
    kq = TD.compute_progress('t/p', tmp_path)
    thon = {r['thon']: r for r in kq['thon']}
    c, a = thon['Chợ Sa'], thon['An Đức']
    # dữ liệu giả dùng chung mã HS0 / HS1 cho hai thôn: sổ theo mã hồ sơ (như Bước 5) nên HS0 của An Đức cũng tính đã bàn giao
    assert (c['da_ban_giao'], c['cho_ban_giao']) == (1, 1) and (a['da_ban_giao'], a['cho_ban_giao']) == (0, 1)
    assert c['viec'].startswith('Còn 1 hồ sơ đã kiểm chờ bàn giao — xuất Bước 5'), c['viec']
    assert (kq['tong']['da_ban_giao'], kq['tong']['cho_ban_giao']) == (1, 2)
    ban_giao.mark_report_handed_over(so, 'dot/ocr_cho_sa/bao_cao/b.xlsx', {'hs1': {'phien': 'ocr_cho_sa'}}, date(2026, 11, 15))   # theo Phiên, không Thôn
    c = {r['thon']: r for r in TD.compute_progress('t/p', tmp_path)['thon']}['Chợ Sa']
    assert (c['da_ban_giao'], c['cho_ban_giao']) == (2, 0) and 'chờ bàn giao' not in c['viec']
    assert TD.next_action({'dang_chay': False, 'ho_so': 2, 'da_ocr': 2, 'chua_kiem': 0, 'bao_cao': {'luc': datetime(2026, 11, 7), 'dat': True},
                              'ra_soat_luc': None, 'cho_ban_giao': 0, 'da_ban_giao': 2}) == 'Đã bàn giao hết 2 hồ sơ đã kiểm.'
    so.write_bytes(b'hong')
    kq = TD.compute_progress('t/p', tmp_path)
    assert kq['tong']['da_ban_giao'] is None and 'không đọc được' in kq['loi_ban_giao']


def test_dem_trang_thai_thu_ho_so_da_kiem(dia_ban_gia):
    cfg, dd = dia_ban_gia
    ma = set()
    rs = TD.review_status_counts(dd['BATCH_DIR'] / 'ocr_an_duc' / 'ra_soat.xlsx', ma)
    assert rs['dong'] == 5 and ma == {'HS0', 'HS1'}
