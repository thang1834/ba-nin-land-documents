"""Báo cáo công việc hằng ngày theo mẫu trong code (scripts/bao_cao_ngay.py, khung 12/11/2026): dựng file cho danh sách thôn (create_template:
sheet TỔNG HỢP tham chiếu dòng TỔNG CỘNG của sheet thôn, mỗi thôn sáu dòng loại đất), ghép tên sheet ↔ thôn, số liệu theo thôn + loại
đất từ Bước 1 + bảng rà soát (thửa trên hồ sơ) + nhật ký quy chủ (thửa thuộc thôn theo tờ bản đồ hoặc tên phiên), ghi đè số hôm nay (ngày
thực hiện chỉ đổi khi số đổi, cột nhập tay giữ nguyên), số nhập tay (phân khai, bàn giao VPĐK, kỳ theo dõi), CLI trên máy (tự tạo file,
chạy lại, json, file đang mở), đọc lại file cho trang, lịch Task Scheduler và --lich. 17/11/2026: Tổng phân khai tự tính theo quy tắc
Bước 1 Tách theo thôn (tờ chung, thôn cũ tách, tờ chưa gán), hai sheet tờ bản đồ thôn cũ / quy đổi tờ."""

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import openpyxl
import pytest

import bao_cao_ngay as BCN
import config

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import ban_do as BD  # noqa: E402

def _ngay_vn_chap_nhan():
    """Ngày VN lúc assert + ngày liền trước: lượt chạy qua nửa đêm ghi ngày cũ
    vẫn đúng, assert chỉ tính ngày hiện tại là flake đúng 0 giờ (31/12/2026)."""
    hom_nay = datetime.now(timezone(timedelta(hours=7))).date()
    return {hom_nay, hom_nay - timedelta(days=1)}


DB = 't/p'
NGAY = date(2026, 11, 12)
KHONG = dict.fromkeys(BCN.COLUMN_MACHINE, 0)


def _mau_gia(path, sheets, ten='Phường P'):
    """File báo cáo trắng dựng bằng create_template cho `sheets` (thôn). Trả về path."""
    wb = BCN.create_template(ten, sheets)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return Path(path)


def _phan_loai_gia(thu_muc, tdp, thua, luc='2026-10-27T10:00:00'):
    """Kết quả Bước 1 giả trong folder: PHAN_LOAI_DAT.xlsx (sheet TỔNG HỢP + các sheet phân loại, tiêu đề 2 dòng) + phan_loai.json.
    thua: [(Mã tờ-thửa, sheet, Tên chủ[, tờ 3 cấp — trước quy đổi])]."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for ten in ['TỔNG HỢP'] + BD.STEP1_SHEETS:
        ws = wb.create_sheet(ten)
        ws.append([ten.upper()])
        ws.append(BD.STEP1_COLUMNS + ['Số tờ bản đồ (3 cấp)'])
        for khoa_, sheet, chu, *to3 in thua:
            if ten == 'TỔNG HỢP' or ten == sheet:
                to, so = khoa_.split('_')
                ws.append([khoa_, to, so, chu, '', '', '100', 'ONT', 'Đất ở', '', *to3])
    wb.save(thu_muc / config.CLASSIFICATION_FILE)
    (thu_muc / 'phan_loai.json').write_text(json.dumps({'run_id': thu_muc.parent.name, 'tdp': tdp, 'thoi_gian': luc,
                                                        'ket_qua': {'tong_hop': len(thua)}}, ensure_ascii=False), encoding='utf-8')
    return thu_muc / config.CLASSIFICATION_FILE


def _so_gia(path, dong):
    """Sổ theo dõi giả (sheet THEO DÕI): dong = [(Mã tờ-thửa, Hồ sơ GCN/GT, Đơn ĐKĐĐ)]."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'THEO DÕI'
    ws.append(['STT', 'Mã tờ-thửa', 'Đã thu GCN', 'Đơn ĐKĐĐ', 'Hồ sơ GCN/GT'])
    for i, (ma, hs, don) in enumerate(dong, 1):
        ws.append([i, ma, '', don, hs])
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def _ra_soat_gia(cfg, phien, dong, don_vi=None):
    """Bảng rà soát giả dot/<phien>/ra_soat.xlsx (sheet Rà soát): dong = [(Mã hồ sơ, Trạng thái rà soát, C, T, U, V, W[, Z])]; don_vi →
    tong_ket.json của phiên (tên thôn của phiên OCR)."""
    td = cfg.batch_folder(phien)
    td['REVIEW'].parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Rà soát'
    ws.append(['ID dòng', 'Mã hồ sơ', 'Trạng thái rà soát', 'C · Số phát hành GCN', 'T · Số tờ ghi trên GCN', 'U · Số thửa ghi trên GCN',
               'V · Số tờ BĐĐC', 'W · Số thửa BĐĐC', 'Z · Loại đất 1'])
    for i, d in enumerate(dong, 1):
        ws.append([i, *d])
    wb.save(td['REVIEW'])
    if don_vi:
        td['SUMMARY'].write_text(json.dumps({'don_vi': don_vi, 'ho_so': len({d[0] for d in dong})}, ensure_ascii=False), encoding='utf-8')


def _thon_gia(cfg, thon, to_ban_do=None, thon_cu=None):
    cfg.VILLAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    cfg.VILLAGE_PATH.write_text(json.dumps({'thon': thon, 'to_ban_do': to_ban_do or {}, 'thon_cu': thon_cu or {}}, ensure_ascii=False),
                             encoding='utf-8')


def _khung_cu(thon, ten='X'):
    """Workbook theo khung TRƯỚC 17/11/2026 (dựng bằng cách gỡ phần khung mới khỏi create_template): TỔNG HỢP E = C + D, F–M lấy thẳng dòng TỔNG
    CỘNG của sheet thôn, N = E − L − M, dòng TỔNG CỘNG cộng cột, không có khối O–T, H / I không ẩn; sheet thôn dòng 13 trống, C14 =
    IF(E > 0, E, …), J14 = C14 − H14 − I14. Lượt chạy phải đưa file như thế về khung hiện hành mà không mất số nhập tay."""
    wb = BCN.create_template(ten, thon)
    ws = wb[BCN.SHEET_TOTAL]
    for vung in ('O3:T3', 'O4:P4', 'Q4:R4', 'S4:T4'):
        ws.unmerge_cells(vung)
    ws.delete_cols(15, 6)
    ws['F3'] = 'Triển khai thực hiện'
    ws.column_dimensions['H'].hidden = ws.column_dimensions['I'].hidden = False
    cuoi = BCN.ROW_VILLAGE + len(thon) - 1
    ws[f'N{cuoi + 1}'] = f'=SUM(N{BCN.ROW_VILLAGE}:N{cuoi})'
    for r, t in enumerate(thon, BCN.ROW_VILLAGE):
        ws[f'E{r}'], ws[f'N{r}'] = f'=SUM(C{r}:D{r})', f'=E{r}-L{r}-M{r}'
        for c, cot in zip('FGJKLM', 'DEFGHI'):
            ws[f'{c}{r}'] = f"='{t}'!{cot}14"
        w = wb[BCN.sheet_name(t)]
        w['C14'], w['J14'] = f"=IF('TỔNG HỢP'!E{r}>0,'TỔNG HỢP'!E{r},SUM(C7:C13))", '=C14-H14-I14'
        for c in range(1, 12):
            w.cell(13, c).value = None
            w.cell(13, c).fill = openpyxl.styles.PatternFill()
    return wb


def _dong(ws, r, cot='CDEFG'):
    return [ws[f'{c}{r}'].value for c in cot]


THUA = [('1_1', 'Đất ở - Có chủ', 'NGUYEN A'), ('1_2', 'Đất ở - Chưa có chủ', ''), ('1_3', 'NN - Chưa có chủ', ''), ('1_4', 'Đất khác', 'UBND X')]
DON = 'CHUACOGIAY_07519_{}_{}'


def test_khoa_tdp_va_khop_sheet():
    assert BCN.tdp_key('TDP Minh Đức') == BCN.tdp_key('Minh Đức') == BCN.tdp_key('  minh  đức ') == 'minh đức'
    assert BCN.tdp_key('Mỏ Thổ ') == BCN.tdp_key('Mỏ Thổ') and BCN.tdp_key('Tự') == 'tự'
    khop, cb = BCN.match_tdp_sheet([BCN.SHEET_TOTAL, 'Bích Động', 'TDP Bích Động', 'Mỏ Thổ '])
    assert khop == {'bích động': 'Bích Động', 'mỏ thổ': 'Mỏ Thổ '} and cb == ['sheet "TDP Bích Động" trùng thôn / TDP với sheet "Bích Động" — bỏ qua']
    assert BCN.sheet_name('An Đức / Tứ Sơn: [1]') == 'An Đức Tứ Sơn 1'
    assert (BCN.village_owner('Xã'), BCN.village_owner('Phường'), BCN.village_owner('')) == ('Thôn', 'TDP', '')


def test_tao_mau_khung_va_doc_noi_dung(tmp_path):
    """create_template theo khung 12/11/2026: TỔNG HỢP ba dòng tiêu đề gộp ô, mỗi thôn một dòng tham chiếu dòng TỔNG CỘNG của sheet thôn, cột H / I
    trống như mẫu (ẩn), dòng TỔNG CỘNG; sheet thôn sáu dòng loại đất + dòng 13 Chưa khớp danh sách phân khai (không có Tổng phải làm / Còn
    lại), TỔNG CỘNG cộng cả dòng 13, riêng Còn lại chỉ cộng sáu dòng; TỔNG HỢP (17/11/2026): Tổng phân khai (E) = Tổng phải làm của sheet
    thôn (không còn = C + D nhập tay), F–M = phần trong danh sách (TỔNG CỘNG − dòng 13), N = Còn lại của sheet thôn, khối O–T Ngoài danh
    sách phân khai = dòng 13; tiêu đề theo cấp xã / phường; read_content đọc lại cho trang; thôn trống → ValueError."""
    wb = BCN.create_template('Cẩm Lý', ['An Đức', 'Chợ Sa'], 'Xã', '05/11–30/11/2026')
    ws = wb[BCN.SHEET_TOTAL]
    assert ws['A1'].value == 'BÁO CÁO TỔNG HỢP TIẾN ĐỘ CSDL ĐẤT ĐAI — XÃ CẨM LÝ' and ws['A2'].value == 'Kỳ theo dõi: 05/11–30/11/2026'
    assert [ws[o].value for o in ('A3', 'B3', 'C3', 'D3', 'E3', 'F3', 'N3')] == [
        'STT', 'Tên thôn', 'Phân khai\n 2026', 'Phân khai \n2027', 'Tổng Phân khai 2026-2027',
        'Triển khai thực hiện — trong danh sách phân khai', 'Còn phải làm']
    assert [ws[o].value for o in ('O3', 'O4', 'Q4', 'S4')] == ['Chưa khớp danh sách phân khai', 'Đã cấp GCN', 'Đơn đăng ký', 'Đã bàn giao \nVPĐK']
    assert [c.value for c in ws[5]][14:20] == ['Thu thập (GCN, CCCD)', 'Hoàn thiện (Biểu 01)', 'Thu thập Đơn đăng ký', 'Hoàn thiện Đơn đăng ký',
                                               'Đã cấp GCN', 'Đơn đăng ký']
    assert {'O3:T3', 'O4:P4', 'Q4:R4', 'S4:T4'} <= {str(v) for v in ws.merged_cells.ranges}
    assert ws.column_dimensions['H'].hidden and ws.column_dimensions['I'].hidden and not ws.column_dimensions['G'].hidden
    assert [ws[o].value for o in ('F4', 'J4', 'L4')] == ['Đã cấp GCN', 'Đơn đăng ký', 'Đã bàn giao \nVPĐK']
    assert [c.value for c in ws[5]][5:13] == ['Thu thập (GCN, CCCD)', 'Hoàn thiện (Biểu 01)', None, None, 'Thu thập Đơn đăng ký',
                                             'Hoàn thiện Đơn đăng ký', 'Đã cấp GCN', 'Đơn đăng ký']
    assert {'A1:N1', 'A2:N2', 'A3:A5', 'F3:M3', 'F4:G4', 'J4:K4', 'L4:M4', 'N3:N5'} <= {str(v) for v in ws.merged_cells.ranges}
    assert [c.value for c in ws[7]] == [2, 'Chợ Sa', None, None, "='Chợ Sa'!C14", "='Chợ Sa'!D14-'Chợ Sa'!D13", "='Chợ Sa'!E14-'Chợ Sa'!E13",
                                        None, None, "='Chợ Sa'!F14-'Chợ Sa'!F13", "='Chợ Sa'!G14-'Chợ Sa'!G13", "='Chợ Sa'!H14-'Chợ Sa'!H13",
                                        "='Chợ Sa'!I14-'Chợ Sa'!I13", "='Chợ Sa'!J14", "='Chợ Sa'!D13", "='Chợ Sa'!E13", "='Chợ Sa'!F13",
                                        "='Chợ Sa'!G13", "='Chợ Sa'!H13", "='Chợ Sa'!I13"]
    assert ws['B8'].value == 'TỔNG CỘNG' and ws['C8'].value == '=SUM(C6:C7)' and ws['N8'].value == '=E8-L8-M8' and ws.freeze_panes == 'C6'
    assert ws['E8'].value == '=SUM(E6:E7)'                                                        # file chưa chạy lượt nào: cộng cột
    assert (ws['O8'].value, ws['T8'].value) == ('=SUM(O6:O7)', '=SUM(T6:T7)') and ws['T8'].font.bold
    assert (ws['H8'].value, ws['I8'].value) == (None, None) and ws.page_setup.fitToWidth == 1 and ws.sheet_properties.pageSetUpPr.fitToPage
    assert ws['A3'].fill.fgColor.rgb.endswith(BCN.HEADER_TEMPLATE) and ws['A3'].font.bold and ws['C6'].number_format == '#,##0'
    w = wb['An Đức']
    assert w['A1'].value == 'THEO DÕI TIẾN ĐỘ — THÔN AN ĐỨC' and w['A2'].value == "='TỔNG HỢP'!A2"
    assert [w[o].value for o in ('A4', 'B4', 'C4', 'D4', 'D5', 'F5', 'H5', 'J4', 'K4')] == [
        'STT', 'Loại đất', 'Tổng phải làm', 'Triển khai thực hiện', 'Đã cấp GCN', 'Đơn đăng ký', 'Đã bàn giao \nVPĐK', 'Còn lại phải làm',
        'Ngày thực hiện']
    assert [c.value for c in w[6]][3:9] == ['Thu thập (GCN, CCCD)', 'Hoàn thiện (Biểu 01)', 'Thu thập Đơn đăng ký', 'Hoàn thiện Đơn đăng ký',
                                           'Đã cấp GCN', 'Đơn đăng ký']
    assert [w[f'B{r}'].value for r in range(7, 14)] == [nhan for _, nhan in BCN.LAND_KIND] and len(BCN.LAND_KIND) == 7
    assert [c.value for c in w[13]] == [7, 'Chưa khớp danh sách phân khai', *[None] * 9] and BCN.LAND_KIND[-1][0] == BCN.CODE_OUTSIDE == 'ngoai'
    assert w['D13'].fill.fgColor.rgb.endswith(BCN.IMPORT_TEMPLATE) and not w['C13'].fill.fgColor.rgb.endswith(BCN.IMPORT_TEMPLATE)
    assert w['J9'].value == '=C9-H9-I9' and w['K9'].number_format == 'd/m/yyyy' and w['J4'].font.color.rgb.endswith('FF0000')
    assert [c.value for c in w[14]] == [None, 'TỔNG CỘNG', '=SUM(C7:C13)', '=SUM(D7:D13)', '=SUM(E7:E13)', '=SUM(F7:F13)', '=SUM(G7:G13)',
                                         '=SUM(H7:H13)', '=SUM(I7:I13)', '=SUM(J7:J12)', None]
    assert BCN.create_template('Việt Yên', ['Tự'], 'Phường')['Tự']['A1'].value == 'THEO DÕI TIẾN ĐỘ — TDP TỰ'
    khong_cap = BCN.create_template('P', ['Tự'])
    assert khong_cap[BCN.SHEET_TOTAL]['A1'].value.endswith('— P') and khong_cap[BCN.SHEET_TOTAL]['B3'].value == 'Tên thôn / TDP'
    assert khong_cap[BCN.SHEET_TOTAL]['A2'].value == 'Kỳ theo dõi:' and khong_cap['Tự']['A1'].value == 'THEO DÕI TIẾN ĐỘ — TỰ'
    with pytest.raises(ValueError, match='không có thôn'):
        BCN.create_template('X', [])
    f = tmp_path / 'm.xlsx'
    wb.save(f)
    nd = BCN.read_content(f.read_bytes())
    assert nd['ky'] == '05/11–30/11/2026' and [t['thon'] for t in nd['thon']] == ['An Đức', 'Chợ Sa']
    assert nd['ghi_chu'] == '' and nd['bang_phu'] == []                                          # mẫu trắng: chưa chạy lượt nào
    assert nd['thon'][0]['phan_khai'] == (None, None) and [d['ma'] for d in nd['thon'][0]['dong']] == [ma for ma, _ in BCN.LAND_KIND]
    assert nd['thon'][0]['dong'][0] == {'ma': 'o_co', 'nhan': 'Đất ở có chủ', **KHONG, 'giao_gcn': None, 'giao_don': None, 'ngay': None,
                                         'giao_tu': [False, False]}


def test_nhap_tay_phan_khai_ban_giao_va_ky(tmp_path):
    """Số nhập tay: phân khai → TỔNG HỢP C, D; bàn giao → sheet thôn H, I (None = trống), dòng có số bàn giao đổi mới ghi ngày thực hiện;
    kỳ theo dõi → A2; thôn lạ → ValueError; file không có sheet TỔNG HỢP → ValueError."""
    wb = BCN.create_template('Cẩm Lý', ['An Đức', 'Chợ Sa'], 'Xã')
    BCN.write_manual_entry(wb, 'Chợ Sa', (100, None), {'o_co': (3, None), 'nn_co': (None, 2), 'khac_co': (None, None)}, NGAY)
    BCN.write_sign(wb, '  05/11 –  30/11/2026 ')
    ws, w = wb[BCN.SHEET_TOTAL], wb['Chợ Sa']
    assert (ws['C7'].value, ws['D7'].value, ws['C6'].value, ws['A2'].value) == (100, None, None, 'Kỳ theo dõi: 05/11 – 30/11/2026')
    assert _dong(w, 7, 'HIK') == [3, None, datetime(2026, 11, 12)] and _dong(w, 9, 'HIK') == [None, 2, datetime(2026, 11, 12)]
    assert _dong(w, 11, 'HIK') == [None, None, None] and _dong(w, 8, 'HIK') == [None, None, None]        # không đổi → không ghi ngày
    BCN.write_manual_entry(wb, 'Chợ Sa', (100, 50), {'o_co': (3, None), 'nn_co': (None, None)}, date(2026, 11, 13))
    assert _dong(w, 7, 'HIK') == [3, None, datetime(2026, 11, 12)] and _dong(w, 9, 'HIK') == [None, None, datetime(2026, 11, 13)]
    wb.save(tmp_path / 'm.xlsx')
    nd = BCN.read_content((tmp_path / 'm.xlsx').read_bytes())
    assert nd['ky'] == '05/11 – 30/11/2026' and nd['thon'][1]['phan_khai'] == (100, 50)
    assert (nd['thon'][1]['dong'][0]['giao_gcn'], nd['thon'][1]['dong'][0]['giao_don'], nd['thon'][1]['dong'][0]['ngay']) == (3, None, NGAY)
    with pytest.raises(ValueError, match='không có trong file báo cáo'):
        BCN.write_manual_entry(wb, 'Thôn Lạ', (None, None), {}, NGAY)
    cu = openpyxl.Workbook()
    with pytest.raises(ValueError, match='không có sheet TỔNG HỢP'):
        BCN.write_sign(cu, 'x')


def test_so_lieu_thon_theo_to_ten_phien_va_loai_dat(dia_ban_tam):
    """Tổng phải làm: thửa Bước 1 thuộc thôn theo tờ (to_ban_do); phiên mang tên thôn thì thửa tờ chưa gán cũng về thôn đó; thửa tờ lạ →
    cảnh báo; Đất ở / NN theo sheet, Đất UBND + Đất khác theo tên chủ (nhật ký quy chủ phủ lên). Thu thập / hoàn thiện đếm theo THỬA
    TRÊN HỒ SƠ của bảng rà soát (dòng Loại bỏ không tính, nhiều dòng một thửa tính một, hoàn thiện khi mọi dòng đã kiểm, cùng hồ sơ ở hai
    phiên tính một lần): khớp danh sách Bước 1 thì thôn + loại đất theo danh sách; không khớp thì thôn theo tờ đã gán rồi tới thôn của
    phiên OCR, loại đất theo mã trên giấy vào dòng có chủ; không xác định được thôn → cảnh báo. Dòng đơn khóa theo T/U, dòng GCN theo V/W."""
    cfg = dia_ban_tam
    _thon_gia(cfg, ['An Đức', 'Chợ Sa'], {'An Đức': ['1'], 'Chợ Sa': ['2']})
    _phan_loai_gia(cfg.batch_folder('p0')['CLASSIFICATION'], 'Cẩm Lý', THUA[:1], luc='2026-10-20T09:00:00')      # cũ, cùng TDP với p1
    _phan_loai_gia(cfg.batch_folder('p1')['CLASSIFICATION'], 'Cẩm Lý', THUA + [('1_5', 'Đất UBND', ''), ('2_1', 'NN - Chưa có chủ', ''),
                                                                        ('2_2', 'Đất ở - Có chủ', 'B'), ('9_1', 'Đất khác', '')],
                   luc='2026-10-27T09:00:00')
    _phan_loai_gia(cfg.batch_folder('p2')['CLASSIFICATION'], 'TDP Chợ Sa', [('7_1', 'Đất ở - Chưa có chủ', ''), ('2_1', 'Đất ở - Có chủ', 'TRÙNG')])
    _so_gia(cfg.TRACKING_PATH, [('1_1', 'HS1', 'Đã nộp'), ('9_9', 'HS3', '')])                   # sổ theo dõi không còn được đếm
    _ra_soat_gia(cfg, 'ocr_cho_sa', [
        ('HS1', 'Đã kiểm', 'AB 1', '5', '6', '01', '1'), ('HS1', '', 'AB 1', '5', '6', '1', '1.0'),     # 1_1 khớp Bước 1, còn dòng chưa kiểm
        ('HS2', 'Đã kiểm', 'AB 2', '', '', '2', '2'), ('HS4', 'Chưa kiểm', 'AB 4', '', '', '1', '3'),    # 2_2, 1_3 khớp
        ('HS5', 'Loại bỏ', 'AB 5', '', '', '1', '4'),                                                    # Loại bỏ: không tính
        ('HS6', 'Đã kiểm', 'AB 6', '8', '8', '', '', 'LUC'),                                             # chưa có tờ / thửa BĐĐC → thôn của phiên
        ('HS7', 'Đã kiểm', 'AB 7', '', '', '5', '5', 'ont+CLN'),                                         # tờ 5 chưa gán → thôn của phiên
        ('HS8', '', 'AB 8', '', '', '1', '99'),                                                          # tờ 1 → An Đức, không mã loại đất
        ('HS9', 'Đã kiểm', 'AB 9', '', '', '', '', 'RSX'), ('HS9', 'Đã kiểm', 'AB 9', '', '', '', '', 'RSX')], don_vi='Chợ Sa')
    _ra_soat_gia(cfg, 'ocr_y', [('HS2', '', 'AB 2', '', '', '2', '2')])                            # HS2 trùng ở phiên khác, chưa kiểm
    _ra_soat_gia(cfg, 'ddk_x', [(DON.format(1, 2), 'Đã kiểm', DON.format(1, 2), '1', '2', '', ''),
                                (DON.format(7, 1), 'Chưa kiểm', DON.format(7, 1), '7', '1', '', ''),
                                (DON.format(9, 5), 'Đã kiểm', DON.format(9, 5), '9', '5', '', '')])       # tờ 9 chưa gán, phiên không phải thôn
    ng = BCN.MachineSource(DB)
    assert [t[0] for t in ng.session_step1()] == ['Cẩm Lý', 'TDP Chợ Sa'] and ng.session_step1()[0][1] == 'p1'
    hs = {(h['don'], h['ma'], h['loai']): h for h in ng.dossier_review()}
    assert len(hs) == 10 and hs[(False, '1_1', '')] == {'don': False, 'ma': '1_1', 'to': '1', 'thon': 'Chợ Sa', 'loai': '', 'kiem': False,
                                                     'ho_so': 'HS1'}
    assert hs[(False, '2_2', '')]['kiem'] and hs[(False, '', 'LUC')]['to'] == '' and hs[(True, '7_1', '')]['thon'] == 'x'
    sl, cb = BCN.village_figures(ng, ng.list_village())
    a, c = sl['an đức'], sl['chợ sa']
    # 18/11/2026: thửa trên hồ sơ tính cho thôn của PHIÊN OCR đã thu (ocr_cho_sa → Chợ Sa), không theo số tờ trên giấy — An Đức chưa có
    # phiên OCR nào nên chỉ còn đơn 1_2 của phiên ddk_x (phiên không mang tên thôn → theo tờ như trước)
    assert (a['tdp'], a['thua'], a['ho_so'], c['tdp'], c['thua'], c['ho_so']) == ('An Đức', 5, 1, 'Chợ Sa', 3, 8)
    assert a['loai'] == {'o_co': {**KHONG, 'tong': 1}, 'o_khong': {**KHONG, 'tong': 1, 'thu_don': 1, 'hoan_don': 1}, 'nn_co': KHONG,
                         'nn_khong': {**KHONG, 'tong': 1},
                         'khac_co': {**KHONG, 'tong': 1},                                          # 1_4 có tên chủ
                         'khac_khong': {**KHONG, 'tong': 1},                                       # 1_5 UBND chưa có tên
                         'ngoai': KHONG}
    assert c['loai'] == {'o_co': {**KHONG, 'tong': 1, 'thu_gcn': 1, 'hoan_gcn': 1},                # HS2 (đã kiểm ở một phiên)
                         'o_khong': {**KHONG, 'tong': 1, 'thu_don': 1},                            # 7_1 về Chợ Sa theo tên phiên Bước 1
                         'nn_co': KHONG, 'nn_khong': {**KHONG, 'tong': 1}, 'khac_co': KHONG, 'khac_khong': KHONG,
                         'ngoai': {**KHONG, 'thu_gcn': 6, 'hoan_gcn': 3}}                          # HS1, HS4, HS6, HS7, HS8, HS9
    tk = {}
    assert BCN.village_figures(ng, ng.list_village(), tk)[0] == sl and tk['ngoai'] == 6            # thửa chưa khớp danh sách đã về một thôn
    # vì sao chưa khớp: HS6, HS9 chưa có tờ / thửa bản đồ; HS8 tờ 1 có trong danh sách nhưng thửa 99 thì không; HS7 tờ 5 không có; HS1 (1_1)
    # và HS4 (1_3) trùng thửa của danh sách nhưng tờ 1 là của An Đức, không phải thôn đã thu hồ sơ (số tờ xã cũ trùng số) → chưa coi là khớp
    assert tk['ly_do_chua_khop'] == {'thieu': 2, 'lech_thua': 1, 'lech_to': 1, 'thon_khac': 2}
    # thửa ngoài danh sách không còn là cảnh báo (17/11/2026): tách riêng ở dòng Chưa khớp danh sách phân khai + ghi chú của TỔNG HỢP
    assert cb == [f'1 thửa ở tờ chưa gán thôn (9) không tính cho thôn nào — {config.declared_locality_sentence("to")}',
                  '1 thửa trên hồ sơ đã thu không xác định được thôn (tờ chưa gán thôn, phiên OCR không mang tên thôn) — không tính vào báo cáo']
    import quy_chu                                           # quy chủ trên bản đồ: thửa UBND 1_5 có tên → Đất khác có chủ; đất ở giữ sheet
    quy_chu.write_journal(cfg.MAP_JOURNAL, [{'Mã tờ-thửa': '1_5', 'Cột': 'Tên chủ', 'Cũ': '', 'Mới': 'TRAN B'},
                                             {'Mã tờ-thửa': '1_2', 'Cột': 'Tên chủ', 'Cũ': '', 'Mới': 'TRAN C'}])
    sl, _ = BCN.village_figures(ng, ['An Đức'])
    loai = sl['an đức']['loai']
    assert (loai['khac_co']['tong'], loai['khac_khong']['tong'], loai['o_khong']['tong'], loai['o_co']['tong']) == (2, 0, 1, 1)


def test_don_ghi_to_xa_cu_quy_doi_ve_danh_sach(dia_ban_tam):
    """20/11/2026 — đơn ghi số tờ theo bản đồ xã cũ (đơn Chợ Sa ghi tờ Đan Hội: tờ 60 thửa 31 là thửa 236_31 của danh sách): thửa trên đơn
    không khớp / khớp tờ của thôn khác mà quy đổi tờ theo bảng của địa bàn ra ĐÚNG MỘT thửa của danh sách thuộc thôn của phiên → tính như
    thửa đó (không vào Chưa khớp), thống kê don_quy_doi + một lưu ý; hai ứng viên hoặc không ứng viên → giữ lý do cũ; hồ sơ GCN (cột V /
    W đã quy đổi ở Bước 4) không quy đổi thêm."""
    cfg = dia_ban_tam
    _thon_gia(cfg, ['A', 'B'], {'A': ['1', '2'], 'B': ['101', '102', '201']})
    config.save_sheet_conversion({'xa_cu': [{'ten': 'X', 'to_tu': 1, 'to_den': 50, 'cong': 0},
                                     {'ten': 'Y', 'to_tu': 1, 'to_den': 10, 'cong': 100},
                                     {'ten': 'Z', 'to_tu': 1, 'to_den': 10, 'cong': 200}]}, cfg.LOCALITY_PATH)
    _phan_loai_gia(cfg.batch_folder('p1')['CLASSIFICATION'], 'Xã', [
        ('1_5', 'Đất ở - Có chủ', 'N A'), ('101_5', 'Đất ở - Có chủ', 'N B'),        # 1_5 của A; quy đổi Y → 101_5 của B
        ('102_7', 'NN - Chưa có chủ', ''),                                             # 2_7 không có; quy đổi Y → 102_7 của B
        ('103_9', 'Đất ở - Có chủ', 'N'), ('203_9', 'Đất ở - Có chủ', 'N')])          # 3_9: hai ứng viên (tờ 103 chưa gán, 203 không có)
    _ra_soat_gia(cfg, 'ddk_b', [(DON.format(1, 5), 'Đã kiểm', DON.format(1, 5), '1', '5', '', ''),
                                (DON.format(2, 7), 'Chưa kiểm', DON.format(2, 7), '2', '7', '', ''),
                                (DON.format(4, 4), 'Đã kiểm', DON.format(4, 4), '4', '4', '', '')], don_vi='B')
    _ra_soat_gia(cfg, 'ocr_b', [('HS1', 'Đã kiểm', 'AB 1', '', '', '1', '5')], don_vi='B')       # GCN: V/W đã quy đổi → không quy đổi thêm
    ng = BCN.MachineSource(DB)
    tk = {}
    sl, _ = BCN.village_figures(ng, ['A', 'B'], tk)
    b = sl['b']['loai']
    assert (b['o_co']['thu_don'], b['o_co']['hoan_don'], b['nn_khong']['thu_don'], b['nn_khong']['hoan_don']) == (1, 1, 1, 0)
    assert b['ngoai'] == {**KHONG, 'thu_don': 1, 'hoan_don': 1, 'thu_gcn': 1, 'hoan_gcn': 1}      # đơn 4_4 + HS1 (1_5 tờ của A)
    assert tk['don_quy_doi'] == 2 and tk['ly_do_chua_khop'] == {'thieu': 0, 'lech_thua': 0, 'lech_to': 1, 'thon_khac': 1}
    assert BCN.converted_form_sheet('3_9', BCN.conversion_range({'xa_cu': [{'to_tu': 1, 'to_den': 9, 'cong': 100},
                                                                   {'to_tu': 1, 'to_den': 9, 'cong': 200}]}),
                              {'103_9': (['b'], 'o_co'), '203_9': (['b'], 'o_co')}, 'b') is None        # hai ứng viên → không đoán
    assert BCN.conversion_range(None) == [] and BCN.conversion_range({'mac_dinh': [{'to_tu': 1, 'to_den': 54, 'cong': 100}]}) == [(1, 54, 100)]
    nhom = BCN.note_group(tk)
    assert [n[0][:2] for n in nhom if n[0][0].startswith('Thửa trên đơn')] == [['Thửa trên đơn ghi số tờ theo xã cũ — đã quy đổi', 2]]


def test_tong_phan_khai_theo_thon_nhu_tach_theo_thon(dia_ban_tam, capsys, monkeypatch):
    """17/11/2026 — Tổng phân khai / Tổng phải làm = danh sách phân loại chia theo thôn dựa trên tờ bản đồ, đúng quy tắc Bước 1 Tách theo
    thôn: thửa ở tờ chung tính cho MỌI thôn có tờ đó; thửa khớp thôn cũ tách (khai ở hai thôn mới) tính cho cả thôn mới không có tờ ấy;
    tờ chưa gán thôn không tính, có cảnh báo + thống kê. Thửa trên hồ sơ tính cho MỘT thôn — thôn của phiên OCR đã thu (18/11/2026; tờ
    chung thu ở phiên của thôn khai tờ SAU vẫn tính cho thôn đó, thôn chưa có phiên nào thì Thu thập = 0).
    Lượt chạy: TỔNG HỢP cột E lấy dòng TỔNG CỘNG của sheet thôn (file mẫu cũ E = C + D được đổi công thức), Phân khai nhập tay giữ
    nguyên, dòng ghi chú dưới TỔNG CỘNG, read_content trả ghi chú."""
    cfg = dia_ban_tam
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    _thon_gia(cfg, ['A', 'B', 'C'], {'A': ['1', '2'], 'B': ['2', '3'], 'C': ['4']}, {'B': {'Xóm X': ['5']}, 'C': {'Xóm X': []}})
    _phan_loai_gia(cfg.batch_folder('p1')['CLASSIFICATION'], 'Xã', [
        ('1_1', 'Đất ở - Có chủ', 'N A'), ('2_1', 'Đất ở - Có chủ', 'N B'), ('2_2', 'NN - Chưa có chủ', ''),        # tờ 2 chung A + B
        ('3_1', 'Đất ở - Chưa có chủ', '', '5'), ('3_2', 'Đất khác', '', '6'),                                     # 3_1 khớp Xóm X → B + C
        ('9_1', 'Đất UBND', ''), ('9_2', 'Đất khác', 'UBND')])                                                   # tờ 9 chưa gán thôn
    _ra_soat_gia(cfg, 'ocr_b', [('HS1', 'Đã kiểm', 'AB 1', '', '', '2', '1')], don_vi='B')                       # 2_1 ở tờ chung A + B, thu ở B
    ng = BCN.MachineSource(DB)
    tk = {}
    sl, cb = BCN.village_figures(ng, ['A', 'B', 'C'], tk)
    assert [sl[k]['thua'] for k in 'abc'] == [3, 4, 1] and tk == {'thua': 7, 'tinh': 8, 'chung': 3, 'chua_gan': 2, 'ngoai': 0,
                                                                  'to_chua_gan': {'9': 2}, 'khong_thon': 0,
                                                                  'ly_do_chua_khop': {'thieu': 0, 'lech_thua': 0, 'lech_to': 0, 'thon_khac': 0},
                                                                  'don_quy_doi': 0}
    assert {ma: o['tong'] for ma, o in sl['b']['loai'].items()} == {'o_co': 1, 'o_khong': 1, 'nn_co': 0, 'nn_khong': 1, 'khac_co': 0,
                                                                   'khac_khong': 1, 'ngoai': 0}
    assert sl['c']['loai']['o_khong']['tong'] == 1 and (sl['a']['loai']['o_co']['thu_gcn'], sl['b']['loai']['o_co']['thu_gcn']) == (0, 1)
    assert (sl['a']['ho_so'], sl['b']['ho_so'], sl['c']['ho_so']) == (0, 1, 0)                     # A khai tờ 2 trước nhưng hồ sơ thu ở phiên B
    assert cb[0] == f'2 thửa ở tờ chưa gán thôn (9) không tính cho thôn nào — {config.declared_locality_sentence("to")}'
    # 18/11/2026 ("Ghi chú vào excel luôn"): ghi chú nêu thửa chưa khớp KHÔNG có nghĩa là ngoài phân khai, kèm số thật của từng lý do
    assert BCN.declaration_sentence({'thua': 28631, 'tinh': 36016, 'chung': 7286, 'chua_gan': 375, 'ngoai': 3307,
                              'ly_do_chua_khop': {'thieu': 1624, 'lech_thua': 1621, 'lech_to': 62}}) == (
        'Tổng phân khai 2026-2027 là số thửa của danh sách phân loại (Bước 1) chia theo thôn dựa trên tờ bản đồ của thôn (Phân khai 2026 '
        '/ 2027 nhập tay nếu chia theo năm, không cộng vào tổng). Danh sách có 28.631 thửa; 7.286 thửa ở tờ chung của nhiều thôn tính '
        'cho mọi thôn có tờ đó nên cộng các thôn ra 36.016 — dòng TỔNG CỘNG ghi số thửa không trùng: 28.256; 375 thửa ở tờ chưa gán '
        'thôn chưa tính cho thôn nào. 3.307 thửa trên hồ sơ đã thu chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài '
        'phân khai: 1.624 thửa chưa có tờ / thửa bản đồ địa chính, 1.621 thửa có số thửa không có trên tờ đó của danh sách, 62 thửa ở tờ '
        'không có trong danh sách. Các thửa này tính riêng ở khối Chưa khớp danh sách phân khai, không tính vào Còn phải làm (chi tiết ở '
        'sheet LƯU Ý).')
    # lý do không có thửa thì không nêu; thống kê cũ chưa có số theo lý do thì chỉ nêu tổng
    assert ('chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài phân khai: 2 thửa chưa có tờ / thửa bản đồ địa chính. Các '
            'thửa này') in BCN.declaration_sentence({'thua': 4, 'tinh': 4, 'chung': 0, 'chua_gan': 0, 'ngoai': 2,
                                              'ly_do_chua_khop': {'thieu': 2, 'lech_thua': 0, 'lech_to': 0}})
    assert ' 5 thửa trên hồ sơ đã thu chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài phân khai. Các thửa này' in (
        BCN.declaration_sentence({'thua': 4, 'tinh': 4, 'chung': 0, 'chua_gan': 0, 'ngoai': 5}))
    assert BCN.declaration_sentence({'thua': 4, 'tinh': 4, 'chung': 0, 'chua_gan': 0}).endswith('không cộng vào tổng). Danh sách có 4 thửa.')
    # #1677: chữ thôn của câu ghi chú theo cấp địa bàn — phường TDP, đặc khu thôn / TDP, xã / chưa biết cấp giữ nguyên câu cũ
    tk1677 = {'thua': 10, 'tinh': 12, 'chung': 2, 'chua_gan': 1, 'ngoai': 1, 'ly_do_chua_khop': {'thon_khac': 1}}
    cau_phuong = BCN.declaration_sentence(tk1677, 'Phường')
    assert 'chia theo TDP dựa trên tờ bản đồ của TDP' in cau_phuong and 'tờ chung của nhiều TDP tính cho mọi TDP' in cau_phuong
    assert 'cộng các TDP ra 12' in cau_phuong and 'chưa gán TDP chưa tính cho TDP nào' in cau_phuong and 'tờ của TDP khác' in cau_phuong
    assert 'thôn' not in cau_phuong
    cau_dac_khu = BCN.declaration_sentence(tk1677, 'Đặc khu')
    assert 'chia theo thôn / TDP dựa trên tờ bản đồ của thôn / TDP' in cau_dac_khu and 'tờ của thôn / TDP khác' in cau_dac_khu
    assert BCN.declaration_sentence(tk1677, 'Xã') == BCN.declaration_sentence(tk1677) == BCN.declaration_sentence(tk1677, '')
    # #1677: sheet LƯU Ý (note_group) ghi chữ thôn theo cấp — nhãn + giải thích + câu khai tờ; xã / chưa biết giữ nguyên
    tk_luu_y = {'thua': 9, 'tinh': 10, 'chung': 1, 'chua_gan': 2, 'to_chua_gan': {'9': 2}, 'ngoai': 1, 'don_quy_doi': 1,
                'khong_thon': 1, 'ly_do_chua_khop': {'thon_khac': 1}}
    nhom_phuong = BCN.note_group(tk_luu_y, ['Tự'], 'Phường')
    chu_phuong = ' '.join(str(o) for nhom in nhom_phuong for dong in nhom for o in dong)
    assert [nhom[0][0] for nhom in nhom_phuong] == ['Thửa ở tờ chưa gán TDP', 'Thửa ở tờ chung của nhiều TDP',
                                                     'Thửa trên hồ sơ chưa khớp danh sách phân khai',
                                                     'Thửa trên đơn ghi số tờ theo xã cũ — đã quy đổi',
                                                     'Thửa trên hồ sơ không xác định được TDP', 'TDP chưa có số liệu']
    assert 'chưa gán cho TDP nào' in chu_phuong and 'gán tờ bản đồ cho từng TDP ở trang Quản trị' in chu_phuong
    assert 'ở tờ của TDP khác' in chu_phuong and 'thuộc TDP khác với TDP đã thu hồ sơ' in chu_phuong
    assert 'thuộc TDP đã thu đơn' in chu_phuong and 'Tờ chưa gán TDP và phiên OCR không mang tên TDP' in chu_phuong
    assert 'sheet của TDP giữ nguyên' in chu_phuong and 'thôn' not in chu_phuong.replace('Tách theo thôn', '')
    nhom_dac_khu = BCN.note_group(tk_luu_y, ['Tự'], 'Đặc khu')
    assert nhom_dac_khu[0][0][0] == 'Thửa ở tờ chưa gán thôn / TDP' and nhom_dac_khu[-1][0][0] == 'Thôn / TDP chưa có số liệu'
    assert BCN.note_group(tk_luu_y, ['Tự'], 'Xã') == BCN.note_group(tk_luu_y, ['Tự']) == BCN.note_group(tk_luu_y, ['Tự'], '')
    # file tạo theo khung trước 17/11/2026 (_khung_cu); người dùng đã nhập phân khai tay và số bàn giao tay
    wb = _khung_cu(['A', 'B', 'C'])
    ws = wb[BCN.SHEET_TOTAL]
    ws['C7'], ws['D7'], wb['B']['H7'] = 100, 50, 9
    cfg.DAILY_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    wb.save(cfg.DAILY_REPORT_PATH)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0
    assert '✓ B: 4 thửa' in capsys.readouterr().out
    wb = openpyxl.load_workbook(cfg.DAILY_REPORT_PATH)
    ws = wb[BCN.SHEET_TOTAL]
    assert [ws[f'E{r}'].value for r in (6, 7, 8)] == ["='A'!C14", "='B'!C14", "='C'!C14"] and wb['B']['C14'].value == '=SUM(C7:C13)'
    assert (ws['C7'].value, ws['D7'].value, ws['N7'].value) == (100, 50, "='B'!J14") and _dong(wb['B'], 7, 'CH') == [1, 9]
    assert (ws['F6'].value, ws['M7'].value, ws['O6'].value, ws['T8'].value) == ("='A'!D14-'A'!D13", "='B'!I14-'B'!I13", "='A'!D13", "='C'!I13")
    assert (ws['F3'].value, ws['O3'].value, ws['O9'].value) == (BCN.INNER_TITLE, 'Chưa khớp danh sách phân khai', '=SUM(O6:O8)')
    # dòng TỔNG CỘNG không cộng trùng thửa ở tờ chung (18/11/2026): 7 thửa của danh sách − 2 ở tờ chưa gán = 5 (cộng ba thôn ra 8)
    assert (ws['E9'].value, ws['N9'].value, ws['F9'].value, ws['C9'].value) == (5, '=E9-L9-M9', '=SUM(F6:F8)', '=SUM(C6:C8)')
    assert ws.column_dimensions['H'].hidden and 'O3:T3' in {str(v) for v in ws.merged_cells.ranges}
    assert [c.value for c in wb['A'][13]][:7] == [7, 'Chưa khớp danh sách phân khai', None, 0, 0, 0, 0] and wb['A']['J14'].value == '=SUM(J7:J12)'
    assert wb['A']['D7'].value == 0 and wb['B']['D7'].value == 1                                  # HS1 (2_1, tờ chung) tính cho B — thôn của phiên
    assert ws['A2'].value in {f'Kỳ theo dõi: đến {d:%d/%m/%Y}' for d in _ngay_vn_chap_nhan()}   # kỳ chưa nhập tay: lượt chạy tự ghi
    assert ws['A11'].value.startswith('Ghi chú: Tổng phân khai 2026-2027 là số thửa của danh sách phân loại') and 'A11:N11' in {
        str(v) for v in ws.merged_cells.ranges}
    assert ('Danh sách có 7 thửa; 3 thửa ở tờ chung của nhiều thôn tính cho mọi thôn có tờ đó nên cộng các thôn ra 8 — dòng TỔNG CỘNG ghi '
            'số thửa không trùng: 5; 2 thửa ở tờ chưa gán') in ws['A11'].value
    nd = BCN.read_content(cfg.DAILY_REPORT_PATH.read_bytes())
    assert nd['ghi_chu'].startswith('Tổng phân khai 2026-2027 là') and nd['thon'][1]['phan_khai'] == (100, 50) and nd['tong_phan_khai'] == 5
    sys.path.insert(0, str(ROOT / 'ui'))
    from core import tien_do_hien
    bc = tien_do_hien.daily_report(nd)                                                           # trang: tổng không trùng, còn = 5 − 9 bàn giao tay
    assert [r['tong_phan_khai'] for r in bc['tong_hop']] == [3, 4, 1] and (bc['tong_cong']['tong_phan_khai'], bc['tong_cong']['con']) == (5, -4)
    assert nd['ky'] in {f'đến {d:%d/%m/%Y}' for d in _ngay_vn_chap_nhan()} and [d['ma'] for d in nd['thon'][0]['dong']][-1] == 'ngoai'
    assert json.loads((cfg.DAILY_REPORT_DIR / BCN.SUMMARY_NAME).read_text(encoding='utf-8'))['phan_khai'] == tk
    # sheet LƯU Ý (18/11/2026): thửa ở tờ chưa gán thôn kèm từng tờ, thửa ở tờ chung — dựng lại mỗi lượt chạy, là sheet cuối file
    wl = wb[BCN.NOTE_SHEET]
    assert wb.sheetnames[-3:] == [BCN.SHEET_OLD_VILLAGE, BCN.CONVERSION_SHEET, BCN.NOTE_SHEET] and wl['A1'].value == 'LƯU Ý KHI ĐỌC BÁO CÁO'
    assert any(wl['A2'].value.startswith(f'Ghi lại mỗi lượt cập nhật — lượt gần nhất: {d:%d/%m/%Y}.') for d in _ngay_vn_chap_nhan())
    assert [c.value for c in wl[4]] == ['STT', 'Lưu ý', 'Số thửa', 'Giải thích']
    assert [c.value for c in wl[5]][:3] == [1, 'Thửa ở tờ chưa gán thôn', 2] and wl['D5'].value.startswith(
        'Tờ 9 chưa gán cho thôn nào nên thửa ở các tờ này không tính vào Tổng phân khai của thôn nào và không nằm trong dòng TỔNG CỘNG.')
    assert [c.value for c in wl[6]] == [None, 'Tờ 9', 2, None] and 'A5:A6' in {str(v) for v in wl.merged_cells.ranges}
    assert [c.value for c in wl[7]][:3] == [2, 'Thửa ở tờ chung của nhiều thôn', 3] and 'ra 8, dòng TỔNG CỘNG ghi số thửa không trùng 5.' in wl['D7'].value
    assert wl.max_row == 7 and nd['bang_phu'][-1]['ten'] == BCN.NOTE_SHEET and nd['bang_phu'][-1]['dong'][1] == ['Tờ 9', '2', '']
    assert [g[0][:2] for g in BCN.note_group({'thua': 9, 'tinh': 9, 'chung': 0, 'chua_gan': 3, 'ngoai': 4, 'khong_thon': 1,
                                              'to_chua_gan': {'1': 2, '17': 1}}, ['Tự'])] == [
        ['Thửa ở tờ chưa gán thôn', 3], ['Thửa trên hồ sơ chưa khớp danh sách phân khai', 4], ['Thửa trên hồ sơ không xác định được thôn', 1],
        ['Thôn chưa có số liệu', '']]
    assert BCN.note_group({'thua': 9, 'tinh': 9, 'chung': 0, 'chua_gan': 3, 'to_chua_gan': {'1': 2, '17': 1}})[0][1:] == [
        ['Tờ 1', 2, ''], ['Tờ 17', 1, '']]
    assert BCN.note_group({'thua': 4, 'tinh': 4, 'chung': 0, 'chua_gan': 0}) == [[['Không có lưu ý', '', '']]]
    # thửa chưa khớp danh sách: kèm mỗi lý do có thửa một dòng (lý do 0 thửa không ghi)
    nhom = BCN.note_group({'thua': 9, 'tinh': 9, 'chung': 0, 'chua_gan': 0, 'ngoai': 5, 'ly_do_chua_khop': {'thieu': 3, 'lech_thua': 2, 'lech_to': 0}})
    assert [d[:2] for d in nhom[0]] == [['Thửa trên hồ sơ chưa khớp danh sách phân khai', 5], ['Chưa có tờ / thửa bản đồ địa chính', 3],
                                        ['Số thửa không có trên tờ đó của danh sách', 2]]
    assert 'chưa chắc nằm ngoài phân khai' in nhom[0][0][2] and 'cột V, W' in nhom[0][1][2] and 'GCN cũ' in nhom[0][2][2]
    ws['A11'] = 'Người lập: Nguyễn Văn A'                                                          # chữ người dùng tự gõ: lượt sau không đè
    BCN.write_sign(wb, 'Tháng 11/2026')                                                               # kỳ nhập tay: lượt sau giữ nguyên
    ws['O3'], wb['A']['B13'] = 'Ngoài danh sách phân khai', 'Ngoài danh sách phân khai'           # tên của khung 17/11: lượt sau đổi tên
    wb.save(cfg.DAILY_REPORT_PATH)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0                                    # chạy lại trên khung mới: không đổi gì thêm
    ws = openpyxl.load_workbook(cfg.DAILY_REPORT_PATH)[BCN.SHEET_TOTAL]
    assert (ws['A11'].value, ws['A2'].value, ws['O6'].value) == ('Người lập: Nguyễn Văn A', 'Kỳ theo dõi: Tháng 11/2026', "='A'!D13")
    assert ws['O3'].value == 'Chưa khớp danh sách phân khai' == openpyxl.load_workbook(cfg.DAILY_REPORT_PATH)['A']['B13'].value
    assert BCN.read_content(cfg.DAILY_REPORT_PATH.read_bytes())['ghi_chu'] == ''
    wb = BCN.create_template('X', ['A'])                                                                   # kỳ tự ghi lượt trước → ghi lại ngày mới
    BCN.write_sign(wb, 'đến 01/11/2026')
    BCN.fill_auto_sign(wb, NGAY)
    assert wb[BCN.SHEET_TOTAL]['A2'].value == 'Kỳ theo dõi: đến 12/11/2026'


def test_sheet_to_ban_do_thon_cu_va_quy_doi_to(dia_ban_tam, monkeypatch):
    """17/11/2026 — hai sheet cuối file, dựng lại mỗi lượt ghi: TỜ BẢN ĐỒ THÔN CŨ (mỗi thôn cũ một dòng: xã cũ theo bảng quy đổi, tờ
    theo số xã cũ, tờ hiện hành tương ứng; STT / thôn / tờ hiện hành gộp ô theo thôn; thôn chưa khai → "(chưa khai)") và QUY ĐỔI TỜ
    BẢN ĐỒ (mỗi xã cũ một khoảng; kiểu một bảng chung; chưa có bảng → "(chưa khai)"). Không tính là sheet thôn; sheet thôn, số nhập
    tay và ô tự đếm không đổi khi dựng lại; thon.json đổi → lượt sau sheet theo cấu hình mới."""
    cfg = dia_ban_tam
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    quy_doi = {'xa_moi': 'Cẩm Lý', 'thon_xa_cu': {'An Đức': 'Đan Hội'}, 'xa_cu': [
        {'ten': 'Cẩm Lý', 'to_tu': 1, 'to_den': 250, 'cong': 0}, {'ten': 'Vũ Xá', 'to_tu': 1, 'to_den': 47, 'cong': 129, 'to_doi_thua': [130, 131, 147]},
        {'ten': 'Đan Hội', 'to_tu': 1, 'to_den': 74, 'cong': 176}]}
    nhom = BCN.old_village_group(['An Đức', 'Chợ Sa', 'Tự'], {'An Đức': ['202', '203', '193'], 'Chợ Sa': ['70', '71']},
                            {'An Đức': {'Triệu': ['26', '27'], 'Bưởi': ['17', '99'], 'Một phần': []}}, quy_doi)
    assert nhom == [[['An Đức', '193, 202-203', 'Triệu', 'Đan Hội', '26-27', '202-203'],
                     ['An Đức', '193, 202-203', 'Bưởi', 'Đan Hội', '17, 99', '193'],                 # tờ 99 ngoài khoảng 1–74 của Đan Hội cũ
                     ['An Đức', '193, 202-203', 'Một phần', '', '', '']],
                    [['Chợ Sa', '70-71', '(chưa khai)', '', '', '']], [['Tự', '(chưa khai)', '(chưa khai)', '', '', '']]]
    assert BCN.conversion_group(quy_doi) == [[['Cẩm Lý', '1-250', 0, '1-250', '']], [['Vũ Xá', '1-47', 129, '130-176', '130-131, 147']],
                                         [['Đan Hội', '1-74', 176, '177-250', '']]]
    assert BCN.conversion_group({'mac_dinh': [{'to_tu': 1, 'to_den': 54, 'cong': 100}, {'to_tu': 55, 'to_den': 55, 'cong': 0}]}) == [
        [['(cả địa bàn)', '1-54', 100, '101-154', '']], [['(cả địa bàn)', '55', 0, '55', '']]]
    assert BCN.conversion_group(None) == BCN.conversion_group({}) == [[['(chưa khai)', '', '', '', '']]]
    assert BCN.match_tdp_sheet([BCN.SHEET_TOTAL, 'Tự', BCN.SHEET_OLD_VILLAGE, 'quy đổi tờ bản đồ', 'Lưu ý']) == ({'tự': 'Tự'}, [])
    # lượt chạy thật: địa bàn có thôn cũ + bảng quy đổi trong dia_ban.json
    _thon_gia(cfg, ['An Đức', 'Chợ Sa'], {'An Đức': ['193', '202', '203']}, {'An Đức': {'Triệu': ['26', '27'], 'Bưởi': ['17']}})
    config.save_sheet_conversion(quy_doi, cfg.LOCALITY_PATH)
    _phan_loai_gia(cfg.batch_folder('p1')['CLASSIFICATION'], 'Cẩm Lý', [('202_1', 'Đất ở - Có chủ', 'N A')])
    ng = BCN.MachineSource(DB)
    ng.create_report(ng.list_village())
    ng.edit(lambda wb: BCN.write_manual_entry(wb, 'An Đức', (None, None), {'o_co': (7, None)}, NGAY))
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0
    wb = openpyxl.load_workbook(cfg.DAILY_REPORT_PATH)
    assert wb.sheetnames == [BCN.SHEET_TOTAL, 'An Đức', 'Chợ Sa', *BCN.SHEET_AUX] and wb.active.title == BCN.SHEET_TOTAL
    assert [c.value for c in wb[BCN.NOTE_SHEET][5]][:3] == [1, 'Thôn chưa có số liệu', None]     # Chợ Sa chưa có thửa lẫn hồ sơ
    assert (wb['An Đức']['H7'].value, wb['An Đức']['C7'].value) == (7, 1) and not BCN.is_self_counted(wb['An Đức']['H7'])     # số nhập tay còn
    ws = wb[BCN.SHEET_OLD_VILLAGE]
    assert ws['A1'].value == 'TỜ BẢN ĐỒ CỦA THÔN VÀ THÔN CŨ GỘP VÀO' and 'chưa khai thôn cũ' not in ws['A2'].value
    assert [c.value for c in ws[4]] == ['STT', 'Thôn / TDP', 'Tờ hiện hành của thôn (2 cấp)', 'Thôn cũ gộp vào', 'Xã cũ',
                                        'Tờ của thôn cũ (số tờ xã cũ, 3 cấp)', 'Tờ hiện hành tương ứng (sau quy đổi)']
    assert [c.value for c in ws[5]] == [1, 'An Đức', '193, 202-203', 'Triệu', 'Đan Hội', '26-27', '202-203']
    assert [c.value for c in ws[6]] == [None, None, None, 'Bưởi', 'Đan Hội', '17', '193']
    assert [c.value for c in ws[7]][:4] == [2, 'Chợ Sa', '(chưa khai)', '(chưa khai)'] and ws.max_row == 7
    assert {'A5:A6', 'B5:B6', 'C5:C6'} <= {str(v) for v in ws.merged_cells.ranges} and ws.freeze_panes == 'A5'
    w2 = wb[BCN.CONVERSION_SHEET]
    assert w2['A1'].value.startswith('BẢNG QUY ĐỔI TỜ BẢN ĐỒ') and w2['A2'].value.endswith('Xã cũ mặc định của thôn: An Đức → Đan Hội.')
    assert [c.value for c in w2[4]] == ['STT', 'Xã cũ', 'Tờ theo xã cũ (3 cấp)', 'Cộng thêm', 'Tờ hiện hành (2 cấp)',
                                        'Tờ đã đánh lại số thửa (số hiện hành)']
    assert [[c.value for c in w2[r]] for r in (5, 6, 7)] == [[1, 'Cẩm Lý', '1-250', 0, '1-250', None], [2, 'Vũ Xá', '1-47', 129, '130-176', '130-131, 147'],
                                                             [3, 'Đan Hội', '1-74', 176, '177-250', None]]
    nd = BCN.read_content(cfg.DAILY_REPORT_PATH.read_bytes())
    assert [t['thon'] for t in nd['thon']] == ['An Đức', 'Chợ Sa'] and [b['ten'] for b in nd['bang_phu']] == list(BCN.SHEET_AUX)
    assert nd['bang_phu'][0]['cot'][0] == 'Thôn / TDP' and nd['bang_phu'][0]['dong'] == [
        ['An Đức', '193, 202-203', 'Triệu', 'Đan Hội', '26-27', '202-203'],
        ['An Đức', '193, 202-203', 'Bưởi', 'Đan Hội', '17', '193'],                                # ô gộp dọc: lấy giá trị ô đầu
        ['Chợ Sa', '(chưa khai)', '(chưa khai)', '', '', '']]
    assert nd['bang_phu'][1]['dong'][1] == ['Vũ Xá', '1-47', '129', '130-176', '130-131, 147']
    # bỏ thôn cũ + bỏ bảng quy đổi → lượt sau dựng lại theo cấu hình mới, sheet khác giữ nguyên
    _thon_gia(cfg, ['An Đức', 'Chợ Sa'], {'An Đức': ['202']})
    config.save_sheet_conversion({}, cfg.LOCALITY_PATH)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0
    wb = openpyxl.load_workbook(cfg.DAILY_REPORT_PATH)
    ws = wb[BCN.SHEET_OLD_VILLAGE]
    assert wb.sheetnames[-3:] == list(BCN.SHEET_AUX) and ws['A2'].value.endswith('Địa bàn chưa khai thôn cũ gộp vào thôn.')
    assert [c.value for c in ws[5]][:4] == [1, 'An Đức', '202', '(chưa khai)'] and all(v.min_row < 4 for v in ws.merged_cells.ranges)
    assert [c.value for c in wb[BCN.CONVERSION_SHEET][5]][:2] == [1, '(chưa khai)'] and wb['An Đức']['H7'].value == 7


def test_danh_sach_thon_lui_ve_sheet_cua_file(dia_ban_tam, tmp_path):
    """Chưa có thon.json: thôn = tên các sheet của file báo cáo đã có (bỏ TỔNG HỢP); chưa có cả file → []."""
    ng = BCN.MachineSource(DB)
    assert ng.list_village() == []
    _mau_gia(dia_ban_tam.DAILY_REPORT_PATH, ['Bích Động', 'Tự'])
    assert ng.list_village() == ['Bích Động', 'Tự']


def test_dien_sheet_thon_ghi_de_va_ngay_thuc_hien():
    """Mỗi lượt ghi đè C–G; ngày thực hiện (K) chỉ ghi cho dòng có số D–G đổi so với lượt trước (tổng phải làm đổi không tính); H, I
    nhập tay không đụng."""
    ws = BCN.create_template('P', ['Tự'])['Tự']
    ws['H7'], ws['I8'] = 5, 6
    sl = {ma: dict(KHONG) for ma, _ in BCN.LAND_KIND}
    sl['o_co'].update(tong=10, thu_gcn=4, hoan_gcn=2)
    sl['nn_co'].update(tong=7)
    assert BCN.fill_village_sheet(ws, NGAY, sl) == 1
    assert _dong(ws, 7) == [10, 4, 2, 0, 0] and _dong(ws, 9) == [7, 0, 0, 0, 0] and _dong(ws, 12) == [0, 0, 0, 0, 0]
    assert ws['K7'].value == datetime(2026, 11, 12) and ws['K9'].value is None and (ws['H7'].value, ws['I8'].value) == (5, 6)
    sl['o_co']['tong'], sl['nn_co']['thu_don'] = 11, 3
    assert BCN.fill_village_sheet(ws, date(2026, 11, 13), sl) == 1                                    # chỉ dòng Đất NN có chủ đổi
    assert ws['K7'].value == datetime(2026, 11, 12) and ws['K9'].value == datetime(2026, 11, 13) and _dong(ws, 7)[0] == 11
    assert BCN.fill_village_sheet(ws, date(2026, 11, 14), sl) == 0 and ws['K9'].value == datetime(2026, 11, 13)


def test_dien_sheet_thon_ban_giao_tu_dem_va_so_tay():
    """Đã bàn giao VPĐK (H, I) tự đếm từ sổ bàn giao (14/11/2026): ô trống → số tự đếm nền xám; ô nhập tay giữ; ô xám còn đúng số lượt
    trước tự đếm → ghi đè; ô xám mà số khác (gõ đè trong Excel) → thành số tay; so_lieu không có khóa giao (chưa có sổ / sổ hỏng) → không
    đụng H, I và giữ số tự đếm lượt trước; số H, I đổi → K = ngày."""
    ws = BCN.create_template('P', ['Tự'])['Tự']
    ws['I7'] = 9                                                                                  # đơn: số nhập tay
    sl = {ma: {**KHONG, 'giao_gcn': 0, 'giao_don': 0} for ma, _ in BCN.LAND_KIND}
    sl['o_co'].update(giao_gcn=3, giao_don=1)
    td = {}
    assert BCN.fill_village_sheet(ws, NGAY, sl, None, td) == 1
    assert (ws['H7'].value, ws['I7'].value) == (3, 9) and BCN.is_self_counted(ws['H7']) and not BCN.is_self_counted(ws['I7'])
    assert td['o_co'] == [3, None] and td['nn_co'] == [0, 0] and ws['K7'].value == datetime(2026, 11, 12)
    sl['o_co']['giao_gcn'] = 5
    assert BCN.fill_village_sheet(ws, date(2026, 11, 13), sl, td, {}) == 1 and ws['H7'].value == 5          # ô xám, đúng số lượt trước → ghi đè
    ws['H7'] = 4                                                                                  # gõ đè trong Excel (ô vẫn xám)
    td2 = {}
    BCN.fill_village_sheet(ws, date(2026, 11, 14), sl, {'o_co': [5, None]}, td2)
    assert ws['H7'].value == 4 and not BCN.is_self_counted(ws['H7']) and td2['o_co'] == [None, None]
    khong_so = {ma: dict(KHONG) for ma, _ in BCN.LAND_KIND}
    td3 = {}
    BCN.fill_village_sheet(ws, date(2026, 11, 15), khong_so, {'nn_co': [0, 0]}, td3)
    assert td3['nn_co'] == [0, 0] and ws['H9'].value == 0


def test_ghi_nhap_tay_va_doc_noi_dung_ban_giao_tu_dem():
    """Lưu số tay trên trang: số → nền nhập tay; None → ô tự đếm giữ nguyên, ô số tay xóa (lượt sau tự đếm). read_content báo 'giao_tu'."""
    import io
    wb = BCN.create_template('P', ['Tự'])
    ws = wb['Tự']
    sl = {ma: {**KHONG, 'giao_gcn': 2, 'giao_don': 0} for ma, _ in BCN.LAND_KIND}
    BCN.fill_village_sheet(ws, NGAY, sl)
    BCN.write_manual_entry(wb, 'Tự', (None, None), {'o_co': (None, 7), 'o_khong': (6, None)}, NGAY)
    assert (ws['H7'].value, ws['I7'].value, ws['H8'].value) == (2, 7, 6)
    assert BCN.is_self_counted(ws['H7']) and not BCN.is_self_counted(ws['I7']) and not BCN.is_self_counted(ws['H8'])
    buf = io.BytesIO()
    wb.save(buf)
    nd = BCN.read_content(buf.getvalue())
    d = {x['ma']: x for x in nd['thon'][0]['dong']}
    assert d['o_co']['giao_tu'] == [True, False] and d['o_khong']['giao_tu'] == [False, True] and d['o_co']['giao_gcn'] == 2
    BCN.write_manual_entry(wb, 'Tự', (None, None), {'o_co': (None, None)}, NGAY)                      # xóa số tay I7 → trống, chờ tự đếm
    assert (ws['H7'].value, ws['I7'].value) == (2, None)


def test_so_lieu_thon_dem_ban_giao_tu_so(dia_ban_tam):
    """H, I = thửa trên hồ sơ (như Thu thập) có mã hồ sơ trong sổ bàn giao — GCN vào H, đơn ĐKĐĐ vào I; chưa có sổ → không có khóa giao
    (không tự đếm); sổ hỏng → cảnh báo, không đếm."""
    import ban_giao
    from datetime import date as d_
    cfg = dia_ban_tam
    _thon_gia(cfg, ['Chợ Sa'], {'Chợ Sa': ['1']})
    _ra_soat_gia(cfg, 'ocr_cho_sa', [('HS1', 'Đã kiểm', 'AB 1', '', '', '1', '1'), ('HS2', 'Đã kiểm', 'AB 2', '', '', '1', '2'),
                                     ('HS2', 'Đã kiểm', 'AB 2', '', '', '1', '3')], don_vi='Chợ Sa')
    _ra_soat_gia(cfg, 'ddk_cho_sa', [(DON.format(1, 9), 'Đã kiểm', DON.format(1, 9), '1', '9', '', '')], don_vi='Chợ Sa')
    ng = BCN.MachineSource(DB)
    sl, _ = BCN.village_figures(ng, ['Chợ Sa'])
    assert 'giao_gcn' not in sl['chợ sa']['loai']['o_co']
    so = ban_giao.ledger_path(cfg.paths(cfg.DATA_ROOT, DB))
    ban_giao.mark_report_handed_over(so, 'dot/ocr_cho_sa/bao_cao/a.xlsx', {'hs2': {'phien': 'ocr_cho_sa'}}, d_(2026, 11, 14))
    ban_giao.mark_report_handed_over(so, 'dot/ddk_cho_sa/bao_cao/b.xlsx', {DON.format(1, 9): {'phien': 'ddk_cho_sa'}}, d_(2026, 11, 14))
    sl, cb = BCN.village_figures(ng, ['Chợ Sa'])
    tong = {k: sum(o[k] for o in sl['chợ sa']['loai'].values()) for k in ('thu_gcn', 'giao_gcn', 'thu_don', 'giao_don')}
    assert tong == {'thu_gcn': 3, 'giao_gcn': 2, 'thu_don': 1, 'giao_don': 1}, tong                 # HS2: hai thửa
    so.write_bytes(b'hong')
    sl, cb = BCN.village_figures(ng, ['Chợ Sa'])
    assert 'giao_gcn' not in sl['chợ sa']['loai']['o_co'] and any('cột Đã bàn giao VPĐK lượt này không tự đếm' in c for c in cb), cb


def test_chay_tren_may_tu_tao_file_chay_lai_va_json(dia_ban_tam, capsys, monkeypatch):
    """Chế độ máy: chưa có thôn → ✗; có thon.json → tự tạo file theo mẫu rồi ghi số hôm nay cho thôn có thửa Bước 1 / hồ sơ, thôn chưa có gì giữ
    nguyên; chạy lại không đổi, số nhập tay (phân khai, bàn giao) còn nguyên; thêm dòng rà soát Đã kiểm rồi chạy lại → hoàn thiện tăng;
    bao_cao_ngay.json cho trang; file đang mở → ✗."""
    cfg = dia_ban_tam
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 1
    assert 'Chưa có thôn / TDP' in capsys.readouterr().out and not cfg.DAILY_REPORT_PATH.exists()
    _thon_gia(cfg, ['Bích Động', 'Minh Đức', 'Mỏ Thổ'], {'Bích Động': ['1']})
    _phan_loai_gia(cfg.batch_folder('p1')['CLASSIFICATION'], 'Bích Động', THUA[:3], luc='2026-10-26T09:00:00')
    _phan_loai_gia(cfg.batch_folder('p2')['CLASSIFICATION'], 'TDP Bích Động', THUA, luc='2026-10-27T09:00:00')      # mới hơn → dùng
    _ra_soat_gia(cfg, 'ocr_bich_dong', [('HS1', '', 'AB 1', '', '', '1', '1')], don_vi='Bích Động')
    _ra_soat_gia(cfg, 'ddk_bich_dong', [(DON.format(1, 2), 'Đã kiểm', DON.format(1, 2), '1', '2', '', '')], don_vi='Bích Động')
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0
    out = capsys.readouterr().out
    assert 'Đã tạo data/t/p/bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx theo mẫu: 3 thôn / TDP (Bích Động, Minh Đức, Mỏ Thổ)' in out
    assert '✓ Bích Động: 4 thửa — thu thập GCN 1, hoàn thiện Biểu 01 0, thu thập đơn 1, hoàn thiện đơn 1 (2 dòng đổi)' in out
    assert 'Chưa có thửa Bước 1 lẫn hồ sơ, giữ nguyên: Minh Đức, Mỏ Thổ' in out and 'tính thử' not in out
    wb = openpyxl.load_workbook(cfg.DAILY_REPORT_PATH)
    ws = wb['Bích Động']
    hom_nay = datetime.combine(datetime.now(timezone(timedelta(hours=7))).date(), datetime.min.time())
    assert _dong(ws, 7) == [1, 1, 0, 0, 0] and _dong(ws, 8) == [1, 0, 0, 1, 1] and _dong(ws, 9) == [0, 0, 0, 0, 0]
    assert _dong(ws, 10) == [1, 0, 0, 0, 0] and _dong(ws, 11) == [1, 0, 0, 0, 0] and _dong(ws, 12) == [0, 0, 0, 0, 0]     # 1_4 Đất khác có tên
    assert all(v in (hom_nay, hom_nay - timedelta(days=1)) for v in (ws['K7'].value, ws['K8'].value))
    assert [ws[f'K{r}'].value for r in range(9, 13)] == [None, None, None, None]
    assert wb['Minh Đức']['C7'].value is None and wb[BCN.SHEET_TOTAL]['C6'].value is None
    tt = json.loads((cfg.DAILY_REPORT_DIR / BCN.SUMMARY_NAME).read_text(encoding='utf-8'))
    assert tt['phien_ban'] == 3 and tt['tdp']['Bích Động']['loai']['o_co'] == {**KHONG, 'tong': 1, 'thu_gcn': 1}
    assert (tt['tdp']['Bích Động']['doi'], tt['tdp']['Bích Động']['ho_so']) == (2, 2) and tt['bo_qua'] == ['Minh Đức', 'Mỏ Thổ']
    assert tt['ngay'] in {d.isoformat() for d in _ngay_vn_chap_nhan()} and tt['tinh_lai'] is None
    ws['H7'], wb[BCN.SHEET_TOTAL]['C6'] = 1, 10                                                   # nhập tay (sửa trong Excel)
    ws['K7'] = datetime(2026, 1, 2)
    wb.save(cfg.DAILY_REPORT_PATH)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0
    assert '(không đổi)' in capsys.readouterr().out
    wb = openpyxl.load_workbook(cfg.DAILY_REPORT_PATH)
    assert (wb['Bích Động']['H7'].value, wb[BCN.SHEET_TOTAL]['C6'].value, wb['Bích Động']['K7'].value) == (1, 10, datetime(2026, 1, 2))
    _ra_soat_gia(cfg, 'ocr_bich_dong', [('HS1', 'Đã kiểm', 'AB 1', '', '', '1', '1')], don_vi='Bích Động')
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0
    assert 'hoàn thiện Biểu 01 1' in capsys.readouterr().out
    ws = openpyxl.load_workbook(cfg.DAILY_REPORT_PATH)['Bích Động']
    assert _dong(ws, 7) == [1, 1, 1, 0, 0] and ws['K7'].value == hom_nay and ws['H7'].value == 1

    def _loi(*a, **k):
        raise PermissionError('đang mở')
    monkeypatch.setattr(os, 'replace', _loi)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 1
    assert 'đang mở trong Excel' in capsys.readouterr().out and not list(cfg.DAILY_REPORT_DIR.glob('*.tmp'))


def test_tom_tat_cua_mau_cu_khong_doc(dia_ban_tam):
    """bao_cao_ngay.json của mẫu cũ (phien_ban 2, mỗi ngày một dòng) coi như chưa cập nhật lần nào; file cụt → ValueError."""
    ng = BCN.MachineSource(DB)
    assert ng.read_summary() is None
    f = dia_ban_tam.DAILY_REPORT_DIR / BCN.SUMMARY_NAME
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({'phien_ban': 2, 'tdp': {'X': {'dong': 7}}}), encoding='utf-8')
    assert ng.read_summary() is None
    f.write_text('{"cụt', encoding='utf-8')
    with pytest.raises(ValueError, match='không đọc được bao_cao_ngay.json'):
        ng.read_summary()


def test_kiem_tinh_lai_khong_co_libreoffice(monkeypatch):
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    assert BCN.check_recalculation(b'', {'tdp': {}}) == {'engine': None, 'loi': [], 'tong': {}}


@pytest.mark.skipif(not config.find_libreoffice(), reason='cần LibreOffice để tính thử công thức của mẫu')
def test_mau_tinh_bang_libreoffice(dia_ban_tam, capsys, monkeypatch):
    """Mẫu dựng bằng code tính được trong LibreOffice: sau khi điền, TỔNG HỢP ra đúng số từ sheet thôn, không ô lỗi."""
    cfg = dia_ban_tam
    _thon_gia(cfg, ['Bích Động', 'Tự'], {'Bích Động': ['1']})
    _phan_loai_gia(cfg.batch_folder('p1')['CLASSIFICATION'], 'Bích Động', THUA)
    _ra_soat_gia(cfg, 'ocr_bich_dong', [('HS1', '', 'AB 1', '', '', '1', '1'), (DON.format(1, 1), '', DON.format(1, 1), '1', '1', '', '')])
    ng = BCN.MachineSource(DB)
    ng.create_report(ng.list_village())
    wb = openpyxl.load_workbook(cfg.DAILY_REPORT_PATH)
    BCN.write_manual_entry(wb, 'Bích Động', (10, 5), {'o_co': (2, 1)}, NGAY)
    ng.save(wb)
    assert BCN.main(['--dia-ban', DB]) == 0
    out = capsys.readouterr().out
    assert 'Công thức tính được (LibreOffice)' in out
    # Tổng phân khai = 4 thửa của danh sách (không còn = 10 + 5 nhập tay); còn phải làm = 4 − 2 − 1
    assert 'Bích Động: tổng phân khai 4, thu thập GCN 1, hoàn thiện Biểu 01 0, thu thập đơn 1, hoàn thiện đơn 0, còn phải làm 1' in out
    tt = json.loads((cfg.DAILY_REPORT_DIR / BCN.SUMMARY_NAME).read_text(encoding='utf-8'))
    assert tt['tinh_lai']['engine'] == 'libreoffice' and tt['tinh_lai']['loi'] == []


def test_cai_go_lich_va_lich_moi_dia_ban(dia_ban_tam, monkeypatch, tmp_path, capsys):
    """--cai-lich đặt Task Scheduler HOURLY /MO <giờ> chạy --lich; --go-lich; --lich chạy mọi địa bàn trên máy, địa bàn chưa có file báo
    cáo bỏ qua (không tự tạo), in vào log data/_he_thong/bao_cao_ngay/<ngày>.log."""
    cfg = dia_ban_tam
    goi = []

    class R:
        returncode, stdout, stderr = 0, 'SUCCESS', ''
    assert BCN.main(['--cai-lich', '--gio', '3'], run_command=lambda lenh, **kw: goi.append(lenh) or R()) == 0
    lenh = goi[0]
    assert lenh[:2] == ['schtasks', '/Create'] and lenh[lenh.index('/SC') + 1] == 'HOURLY' and lenh[lenh.index('/MO') + 1] == '3'
    assert lenh[lenh.index('/TN') + 1] == BCN.SCHEDULE_NAME and lenh[-1].endswith('bao_cao_ngay.py" --lich') and '-X utf8' in lenh[-1]
    assert 'mỗi 3 giờ' in capsys.readouterr().out
    assert BCN.main(['--go-lich'], run_command=lambda lenh, **kw: goi.append(lenh) or R()) == 0 and goi[1][:2] == ['schtasks', '/Delete']
    R.returncode = 1
    assert BCN.main(['--go-lich'], run_command=lambda lenh, **kw: R()) == 1
    monkeypatch.setattr(config, 'SYSTEM_DIR', tmp_path / 'he_thong')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    cfg.create_locality('u', 'q', root=cfg.DATA_ROOT)                                                # địa bàn chưa có file báo cáo
    _thon_gia(cfg, ['Bích Động'])
    _phan_loai_gia(cfg.batch_folder('p1')['CLASSIFICATION'], 'Bích Động', THUA)
    _mau_gia(cfg.DAILY_REPORT_PATH, ['Bích Động'])
    capsys.readouterr()
    assert BCN.main(['--lich']) == 0
    assert capsys.readouterr().out == ''
    log = next((tmp_path / 'he_thong' / 'bao_cao_ngay').glob('*.log')).read_text(encoding='utf-8')
    assert log.startswith('--- ') and '✓ Bích Động: 4 thửa' in log and '⚠ u/q: chưa có file báo cáo ngày — bỏ qua' in log


def test_file_bao_cao_hong_bao_loi_ro_rang(dia_ban_tam, capsys, monkeypatch):
    """Lỗi 10/11/2026: file báo cáo 0 byte / hỏng → zipfile.BadZipFile lọt qua mọi chỗ bắt lỗi (trang bắt OSError / ValueError) — trang
    Báo cáo ngày vỡ. Nay ValueError câu tiếng Việt: trang báo lỗi, lượt chạy báo ✗ mã 1."""
    cfg = dia_ban_tam
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    cfg.DAILY_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    cfg.DAILY_REPORT_PATH.write_bytes(b'')
    ng = BCN.MachineSource(DB)
    for ham in (ng.list_village, lambda: BCN.read_content(ng.read_report())):
        with pytest.raises(ValueError, match='hỏng hoặc rỗng'):
            ham()
    _thon_gia(cfg, ['Bích Động'])
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 1
    assert 'hỏng hoặc rỗng' in capsys.readouterr().out
