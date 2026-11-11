"""Báo cáo ngày theo mẫu trong code (scripts/bao_cao_ngay.py, 09/11/2026): dựng file BÁO CÁO HẰNG NGÀY cho danh sách thôn (tao_mau:
sheet BÁO CÁO TỔNG tham chiếu sheet thôn, công thức lũy kế), ghép tên sheet ↔ thôn, số liệu theo thôn từ Bước 1 + sổ theo dõi + nhật
ký quy chủ (thửa thuộc thôn theo tờ bản đồ hoặc tên phiên), điền dòng hôm nay (lũy đẳng trong ngày, thêm dòng ngày chép công thức, số
âm có cảnh báo, ô tổng thiếu), CLI trên máy (tự tạo file, chạy lại, json, file đang mở), đọc lại file cho trang, lịch Task Scheduler
và --lich."""

import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import openpyxl
import pytest

import bao_cao_ngay as BCN
import config

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import ban_do as BD  # noqa: E402

DB = 't/p'
NGAY = date(2026, 10, 22)
CT = {'G': '=IF(A{r}="","",SUMIF($A$7:$A$1196,"<="&A{r},$B$7:$B$1196))', 'H': '=IF(A{r}="","",SUMIF($A$7:$A$1196,"<="&A{r},$C$7:$C$1196))',
      'I': '=IF(A{r}="","",SUMIF($A$7:$A$1196,"<="&A{r},$D$7:$D$1196))', 'J': '=IF(A{r}="","",SUMIF($A$7:$A$1196,"<="&A{r},$E$7:$E$1196))',
      'K': '=IF(A{r}="","",SUMIF($A$7:$A$1196,"<="&A{r},$F$7:$F$1196))', 'L': '=IF(A{r}="","",MAX(0,I{r}-J{r}))'}


def _mau_gia(path, sheets, so_ngay=0, goc=None, ten='Phường P'):
    """File BÁO CÁO HẰNG NGÀY dựng bằng tao_mau cho `sheets` (thôn), thêm so_ngay dòng ngày từ 22/10 (cột A); goc = {sheet: (B, C, D, E)}
    số gõ tay ở dòng ngày đầu. Trả về path."""
    wb = BCN.tao_mau(ten, sheets)
    for s in sheets:
        w = wb[BCN.ten_sheet(s)]
        for i in range(so_ngay):
            w.cell(7 + i, 1, datetime.combine(NGAY + timedelta(days=i), datetime.min.time()))
        if goc and s in goc:
            for c, v in zip('BCDE', goc[s]):
                w[f'{c}7'] = v
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return Path(path)


def _phan_loai_gia(thu_muc, tdp, thua, luc='2026-10-27T10:00:00'):
    """Kết quả Bước 1 giả trong thu_muc: PHAN_LOAI_DAT.xlsx (sheet TỔNG HỢP + các sheet phân loại, tiêu đề 2 dòng) + phan_loai.json.
    thua: [(Mã tờ-thửa, sheet, Tên chủ)]."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for ten in ['TỔNG HỢP'] + BD.GD1_SHEETS:
        ws = wb.create_sheet(ten)
        ws.append([ten.upper()])
        ws.append(BD.GD1_COT)
        for khoa_, sheet, chu in thua:
            if ten == 'TỔNG HỢP' or ten == sheet:
                to, so = khoa_.split('_')
                ws.append([khoa_, to, so, chu, '', '', '100', 'ONT', 'Đất ở'])
    wb.save(thu_muc / config.PHAN_LOAI_FILE)
    (thu_muc / 'phan_loai.json').write_text(json.dumps({'run_id': thu_muc.parent.name, 'tdp': tdp, 'thoi_gian': luc,
                                                        'ket_qua': {'tong_hop': len(thua)}}, ensure_ascii=False), encoding='utf-8')
    return thu_muc / config.PHAN_LOAI_FILE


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


def _thon_gia(cfg, thon, to_ban_do=None):
    cfg.THON_PATH.parent.mkdir(parents=True, exist_ok=True)
    cfg.THON_PATH.write_text(json.dumps({'thon': thon, 'to_ban_do': to_ban_do or {}}, ensure_ascii=False), encoding='utf-8')


THUA = [('1_1', 'Đất ở - Có chủ', 'NGUYEN A'), ('1_2', 'Đất ở - Chưa có chủ', ''), ('1_3', 'NN - Chưa có chủ', ''), ('1_4', 'Đất khác', 'UBND X')]


def test_khoa_tdp_va_khop_sheet():
    assert BCN.khoa_tdp('TDP Minh Đức') == BCN.khoa_tdp('Minh Đức') == BCN.khoa_tdp('  minh  đức ') == 'minh đức'
    assert BCN.khoa_tdp('Mỏ Thổ ') == BCN.khoa_tdp('Mỏ Thổ') and BCN.khoa_tdp('Tự') == 'tự'
    khop, cb = BCN.khop_sheet_tdp([BCN.SHEET_TONG, 'Bích Động', 'TDP Bích Động', 'Mỏ Thổ '])
    assert khop == {'bích động': 'Bích Động', 'mỏ thổ': 'Mỏ Thổ '} and cb == ['sheet "TDP Bích Động" trùng thôn / TDP với sheet "Bích Động" — bỏ qua']
    assert BCN.ten_sheet('An Đức / Tứ Sơn: [1]') == 'An Đức Tứ Sơn 1'


def test_tao_mau_cong_thuc_va_doc_tong_hop(tmp_path):
    """tao_mau: BÁO CÁO TỔNG một dòng mỗi thôn tham chiếu đúng ô sheet thôn, dòng TỔNG CỘNG, mục tiêu B3 và C4 điền sẵn; sheet thôn có
    tiêu đề, công thức lũy kế G–L ở mọi dòng 7–1196 và ô tổng; doc_tong_hop cộng lại các dòng ngày cho trang; thôn trống → ValueError."""
    wb = BCN.tao_mau('Cẩm Lý', ['An Đức', 'Chợ Sa'], 100, {'An Đức': 40})
    ws = wb[BCN.SHEET_TONG]
    assert ws['A1'].value == 'BÁO CÁO HẰNG NGÀY - CẨM LÝ' and ws['A2'].value.startswith('TỔNG HỢP 2 THÔN / TDP') and ws['B3'].value == 100
    assert [c.value for c in ws[6]] == BCN.DAU_BANG_TONG
    assert [c.value for c in ws[7]][:8] == [1, 'An Đức', "='An Đức'!C4", "='An Đức'!E4", "='An Đức'!I4", "='An Đức'!G4", "='An Đức'!E5", "='An Đức'!G5"]
    assert ws['I8'].value == '=MAX(0,F8-G8)' and ws['J8'].value == '=IFERROR(D8/C8,0)' and ws['K8'].value == '=IFERROR(G8/F8,0)'
    assert ws['B9'].value == 'TỔNG CỘNG' and ws['C9'].value == '=SUM(C7:C8)' and ws['B4'].value == '=SUM(D7:D8)' and ws['D5'].value == '=SUM(F7:F8)'
    assert ws['B5'].value == '=IFERROR(B4/B3,0)' and ws['F5'].value == '=IFERROR(D4/D5,0)' and ws.freeze_panes == 'A7'
    w = wb['An Đức']
    assert w['A1'].value == 'BÁO CÁO HẰNG NGÀY - AN ĐỨC' and w['A2'].value == 'CẨM LÝ' and w['C3'].value == "='BÁO CÁO TỔNG'!$D$3"
    assert w['C4'].value == 40 and wb['Chợ Sa']['C4'].value is None and [c.value for c in w[6]] == BCN.DAU_BANG_THON
    for o, ct in BCN.O_TONG.items():
        assert w[o].value == ct
    for r in (7, 500, 1196):
        assert {col: w[f'{col}{r}'].value for col in CT} == {col: ct.format(r=r) for col, ct in CT.items()}
        assert w[f'A{r}'].number_format == 'dd/MM/yyyy' and w[f'B{r}'].number_format == '#,##0'
    assert w['A1197'].value is None and w.freeze_panes == 'A7'
    with pytest.raises(ValueError, match='không có thôn'):
        BCN.tao_mau('X', [])
    f = _mau_gia(tmp_path / 'm.xlsx', ['An Đức', 'Chợ Sa'], so_ngay=2, goc={'An Đức': (1, 2, 3, 4)})
    wb = openpyxl.load_workbook(f)
    wb['An Đức']['B8'], wb['An Đức']['E8'], wb['An Đức']['F8'] = 5, 1, 7
    wb.save(f)
    th = BCN.doc_tong_hop(f.read_bytes())
    assert th['muc_tieu'] is None and [r['thon'] for r in th['thon']] == ['An Đức', 'Chợ Sa']
    a = th['thon'][0]
    assert (a['don'], a['thu_thap'], a['can_quy_chu'], a['da_quy_chu'], a['khong_su_dung'], a['tong']) == (6, 2, 3, 5, 7, None)
    assert a['ngay'] == [(NGAY, 1, 2, 3, 4, 0), (NGAY + timedelta(days=1), 5, 0, 0, 1, 7)]
    assert th['thon'][1]['ngay'] == [(NGAY, 0, 0, 0, 0, 0), (NGAY + timedelta(days=1), 0, 0, 0, 0, 0)]


def test_so_lieu_thon_theo_to_va_ten_phien(dia_ban_tam):
    """Thửa Bước 1 thuộc thôn theo tờ (to_ban_do); phiên mang tên thôn thì thửa tờ chưa gán cũng về thôn đó; thửa tờ lạ → cảnh báo; cần /
    đã quy chủ theo nhóm chưa có chủ + nhật ký quy chủ; đã thu thập / đơn theo sổ; phiên cùng TDP lấy phiên mới nhất; thửa trùng đếm một."""
    cfg = dia_ban_tam
    _thon_gia(cfg, ['An Đức', 'Chợ Sa'], {'An Đức': ['1'], 'Chợ Sa': ['2']})
    _phan_loai_gia(cfg.thu_muc_dot('p0')['PHAN_LOAI'], 'Cẩm Lý', THUA[:1], luc='2026-10-20T09:00:00')      # cũ, cùng TDP với p1
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Cẩm Lý', THUA + [('2_1', 'NN - Chưa có chủ', ''), ('2_2', 'Đất ở - Có chủ', 'B'),
                                                                        ('9_1', 'Đất khác', '')], luc='2026-10-27T09:00:00')
    _phan_loai_gia(cfg.thu_muc_dot('p2')['PHAN_LOAI'], 'TDP Chợ Sa', [('7_1', 'Đất ở - Chưa có chủ', ''), ('2_1', 'Đất ở - Có chủ', 'TRÙNG')])
    _so_gia(cfg.THEO_DOI_PATH, [('1_1', 'HS1', 'Đã nộp'), ('1_2', '', 'Đã nộp'), ('2_2', 'HS2', ''), ('9_9', 'HS3', '')])
    ng = BCN.NguonMay(DB)
    assert [t[0] for t in ng.phien_buoc1()] == ['Cẩm Lý', 'TDP Chợ Sa'] and ng.phien_buoc1()[0][1] == 'p1'
    sl, cb = BCN.so_lieu_thon(ng, ng.danh_sach_thon())
    assert sl['an đức'] == {'tdp': 'An Đức', 'thua': 4, 'can_quy_chu': 3, 'da_quy_chu': 1, 'thu_thap': 1, 'don': 2}   # 1_4 Đất khác có tên
    assert sl['chợ sa'] == {'tdp': 'Chợ Sa', 'thua': 3, 'can_quy_chu': 2, 'da_quy_chu': 0, 'thu_thap': 1, 'don': 0}   # 2_1, 2_2, 7_1 (tên phiên)
    assert cb == ['2 thửa ở tờ chưa gán thôn (9) không tính cho thôn nào — gán tờ cho thôn ở trang Địa bàn làm việc (Sửa danh sách thôn)']
    import quy_chu                                           # quy chủ trên bản đồ: thửa 1_2 có tên → đã quy chủ
    quy_chu.ghi_nhat_ky(cfg.BAN_DO_NHAT_KY, [{'Mã tờ-thửa': '1_2', 'Cột': 'Tên chủ', 'Cũ': '', 'Mới': 'TRAN B'}])
    sl, _ = BCN.so_lieu_thon(ng, ['An Đức'])
    assert (sl['an đức']['can_quy_chu'], sl['an đức']['da_quy_chu']) == (3, 2)


def test_danh_sach_thon_lui_ve_sheet_cua_file(dia_ban_tam, tmp_path):
    """Chưa có thon.json: thôn = tên các sheet của file báo cáo đã có (bỏ BÁO CÁO TỔNG); chưa có cả file → []."""
    ng = BCN.NguonMay(DB)
    assert ng.danh_sach_thon() == []
    _mau_gia(dia_ban_tam.BAO_CAO_NGAY_PATH, ['Bích Động', 'Tự'])
    assert ng.danh_sach_thon() == ['Bích Động', 'Tự']


def test_dien_sheet_ngay_lan_dau_chay_lai_ngay_sau_va_them_dong(tmp_path):
    """Dòng ngày = lũy kế hôm nay − tổng các dòng trước; chạy lại cùng ngày ghi đè; ngày mới sau ngày cuối thêm dòng chép công thức;
    số âm có cảnh báo; ô tổng trống được ghi công thức; ngày giữa không có dòng → lỗi."""
    f = _mau_gia(tmp_path / 'mau.xlsx', ['Bích Động', 'Tự'], so_ngay=3, goc={'Bích Động': (0, 100, 20, 5)})
    wb = openpyxl.load_workbook(f)
    ws = wb['Bích Động']
    ws['E4'] = None                                                                              # ô tổng thiếu (sửa tay)
    r = BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=1), {'don': 1, 'thu_thap': 100, 'can_quy_chu': 22, 'da_quy_chu': 8})
    assert (r['dong'], r['tang'], r['them_dong']) == (8, {'don': 1, 'thu_thap': 0, 'can_quy_chu': 2, 'da_quy_chu': 3}, False)
    assert r['luy_ke'] == {'don': 1, 'thu_thap': 100, 'can_quy_chu': 22, 'da_quy_chu': 8}
    assert ws['E4'].value == BCN.O_TONG['E4'] and any('ô E4 trống' in c for c in r['canh_bao'])
    r = BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=1), {'don': 1, 'thu_thap': 100, 'can_quy_chu': 22, 'da_quy_chu': 9})
    assert r['tang'] == {'don': 1, 'thu_thap': 0, 'can_quy_chu': 2, 'da_quy_chu': 4} and [ws.cell(8, c).value for c in (2, 3, 4, 5)] == [1, 0, 2, 4]
    assert not r['canh_bao']
    r = BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=2), {'don': 1, 'thu_thap': 90, 'can_quy_chu': 22, 'da_quy_chu': 9})
    assert r['dong'] == 9 and r['tang'] == {'don': 0, 'thu_thap': -10, 'can_quy_chu': 0, 'da_quy_chu': 0}
    assert any('nhỏ hơn lũy kế' in c and 'số âm' in c for c in r['canh_bao'])
    r = BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=4), {'don': 2, 'thu_thap': 95, 'can_quy_chu': 23, 'da_quy_chu': 9})   # sau ngày cuối (24/10)
    assert r['dong'] == 10 and r['them_dong'] and r['tang'] == {'don': 1, 'thu_thap': 5, 'can_quy_chu': 1, 'da_quy_chu': 0}
    assert ws['A10'].value == datetime(2026, 10, 26) and ws['A10'].number_format == 'dd/MM/yyyy'
    assert ws['G10'].value == CT['G'].format(r=10) and ws['L10'].value == CT['L'].format(r=10) and ws['B10'].number_format == '#,##0'
    with pytest.raises(ValueError, match='không có dòng ngày 25/10/2026'):
        BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=3), {'don': 0, 'thu_thap': 95, 'can_quy_chu': 23, 'da_quy_chu': 9})
    ws2 = wb['Tự']                                                                               # sheet chưa có số nào: lũy kế = dòng đầu
    r = BCN.dien_sheet_tdp(ws2, NGAY, {'don': 0, 'thu_thap': 7, 'can_quy_chu': 1, 'da_quy_chu': 0})
    assert r['dong'] == 7 and not r['them_dong'] and [ws2.cell(7, c).value for c in (2, 3, 4, 5)] == [0, 7, 1, 0] and not r['canh_bao']
    ws2.delete_rows(7, 3)                                                                       # không còn dòng ngày nào → tự mở dòng 7
    r = BCN.dien_sheet_tdp(ws2, NGAY, {'don': 0, 'thu_thap': 7, 'can_quy_chu': 1, 'da_quy_chu': 0})
    assert r['dong'] == 7 and r['them_dong'] and ws2['A7'].value == datetime(2026, 10, 22) and ws2['C7'].value == 7


def test_chay_tren_may_tu_tao_file_chay_lai_va_json(dia_ban_tam, capsys, monkeypatch):
    """Chế độ máy: chưa có thôn → ✗; có thon.json → tự tạo file theo mẫu (C4 = số thửa Bước 1) rồi điền dòng hôm nay cho thôn có số liệu,
    thôn chưa có gì giữ nguyên; chạy lại không đổi; thêm quy chủ rồi chạy lại → đã quy chủ tăng; bao_cao_ngay.json cho trang; file
    đang mở → ✗."""
    cfg = dia_ban_tam
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 1
    assert 'Chưa có thôn / TDP' in capsys.readouterr().out and not cfg.BAO_CAO_NGAY_PATH.exists()
    _thon_gia(cfg, ['Bích Động', 'Minh Đức', 'Mỏ Thổ'], {'Bích Động': ['1']})
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA[:3], luc='2026-10-26T09:00:00')
    _phan_loai_gia(cfg.thu_muc_dot('p2')['PHAN_LOAI'], 'TDP Bích Động', THUA, luc='2026-10-27T09:00:00')      # mới hơn → dùng
    _so_gia(cfg.THEO_DOI_PATH, [('1_1', 'HS1', 'Đã nộp'), ('1_2', '', 'Đã nộp')])
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0
    out = capsys.readouterr().out
    assert 'Đã tạo data/t/p/bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx theo mẫu: 3 thôn / TDP (Bích Động, Minh Đức, Mỏ Thổ)' in out
    assert '✓ Bích Động dòng 7 mới: đơn ĐKĐĐ +2, thu thập +1, cần quy chủ +3, đã quy chủ +1' in out    # 1_4 Đất khác có tên: đã quy chủ
    assert 'Chưa có số liệu, giữ nguyên: Minh Đức, Mỏ Thổ' in out and 'tính thử' not in out
    wb = openpyxl.load_workbook(cfg.BAO_CAO_NGAY_PATH)
    assert wb[BCN.SHEET_TONG]['B3'].value == 4 and wb['Bích Động']['C4'].value == 4 and wb['Minh Đức']['C4'].value is None
    ws = wb['Bích Động']
    assert ws['A7'].value.date() == date.today() and [ws.cell(7, c).value for c in (2, 3, 4, 5)] == [2, 1, 3, 1] and ws['A8'].value is None
    tt = json.loads((cfg.BAO_CAO_NGAY_DIR / BCN.TEN_TOM_TAT).read_text(encoding='utf-8'))
    assert tt['tdp']['Bích Động']['luy_ke'] == {'don': 2, 'thu_thap': 1, 'can_quy_chu': 3, 'da_quy_chu': 1} and tt['bo_qua'] == ['Minh Đức', 'Mỏ Thổ']
    assert tt['tdp']['Bích Động']['dong'] == 7 and tt['ngay'] == date.today().isoformat() and tt['tinh_lai'] is None
    import quy_chu                                       # quy chủ trên bản đồ = nhật ký quy chủ (05/11/2026)
    quy_chu.ghi_nhat_ky(cfg.BAN_DO_NHAT_KY, [{'Mã tờ-thửa': '1_2', 'Cột': 'Tên chủ', 'Cũ': '', 'Mới': 'TRAN B'}])
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0
    ws = openpyxl.load_workbook(cfg.BAO_CAO_NGAY_PATH)['Bích Động']
    assert [ws.cell(7, c).value for c in (2, 3, 4, 5)] == [2, 1, 3, 2] and ws['A8'].value is None and ws['C4'].value == 4

    def _loi(*a, **k):
        raise PermissionError('đang mở')
    monkeypatch.setattr(os, 'replace', _loi)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 1
    assert 'đang mở trong Excel' in capsys.readouterr().out and not list(cfg.BAO_CAO_NGAY_DIR.glob('*.tmp'))


def test_kiem_tinh_lai_khong_co_libreoffice(monkeypatch):
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    assert BCN.kiem_tinh_lai(b'', {'tdp': {}}) == {'engine': None, 'loi': [], 'tong': {}}


@pytest.mark.skipif(not config.find_libreoffice(), reason='cần LibreOffice để tính thử công thức của mẫu')
def test_mau_tinh_bang_libreoffice(dia_ban_tam, capsys, monkeypatch):
    """Mẫu dựng bằng code tính được trong LibreOffice: sau khi điền, BÁO CÁO TỔNG ra đúng số từ sheet thôn, không ô lỗi."""
    cfg = dia_ban_tam
    _thon_gia(cfg, ['Bích Động', 'Tự'], {'Bích Động': ['1']})
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA)
    _so_gia(cfg.THEO_DOI_PATH, [('1_1', 'HS1', 'Đã nộp')])
    assert BCN.main(['--dia-ban', DB]) == 0
    out = capsys.readouterr().out
    assert 'Công thức tính được (LibreOffice)' in out and 'Bích Động: tổng 4, đã thu thập 1, đơn 1, cần quy chủ 3, đã quy chủ 1, còn 2' in out
    tt = json.loads((cfg.BAO_CAO_NGAY_DIR / BCN.TEN_TOM_TAT).read_text(encoding='utf-8'))
    assert tt['tinh_lai']['engine'] == 'libreoffice' and tt['tinh_lai']['loi'] == []


def test_cai_go_lich_va_lich_moi_dia_ban(dia_ban_tam, monkeypatch, tmp_path, capsys):
    """--cai-lich đặt Task Scheduler HOURLY /MO <giờ> chạy --lich; --go-lich; --lich chạy mọi địa bàn trên máy, địa bàn chưa có file báo
    cáo bỏ qua (không tự tạo), in vào log data/_he_thong/bao_cao_ngay/<ngày>.log."""
    cfg = dia_ban_tam
    goi = []

    class R:
        returncode, stdout, stderr = 0, 'SUCCESS', ''
    assert BCN.main(['--cai-lich', '--gio', '3'], chay_lenh=lambda lenh, **kw: goi.append(lenh) or R()) == 0
    lenh = goi[0]
    assert lenh[:2] == ['schtasks', '/Create'] and lenh[lenh.index('/SC') + 1] == 'HOURLY' and lenh[lenh.index('/MO') + 1] == '3'
    assert lenh[lenh.index('/TN') + 1] == BCN.TEN_LICH and lenh[-1].endswith('bao_cao_ngay.py" --lich') and '-X utf8' in lenh[-1]
    assert 'mỗi 3 giờ' in capsys.readouterr().out
    assert BCN.main(['--go-lich'], chay_lenh=lambda lenh, **kw: goi.append(lenh) or R()) == 0 and goi[1][:2] == ['schtasks', '/Delete']
    R.returncode = 1
    assert BCN.main(['--go-lich'], chay_lenh=lambda lenh, **kw: R()) == 1
    monkeypatch.setattr(config, 'HE_THONG_DIR', tmp_path / 'he_thong')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    cfg.tao_dia_ban('u', 'q', root=cfg.DATA_ROOT)                                                # địa bàn chưa có file báo cáo
    _thon_gia(cfg, ['Bích Động'])
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA)
    _mau_gia(cfg.BAO_CAO_NGAY_PATH, ['Bích Động'])
    capsys.readouterr()
    assert BCN.main(['--lich']) == 0
    assert capsys.readouterr().out == ''
    log = next((tmp_path / 'he_thong' / 'bao_cao_ngay').glob('*.log')).read_text(encoding='utf-8')
    assert log.startswith('--- ') and '✓ Bích Động dòng 7' in log and '⚠ u/q: chưa có file báo cáo ngày — bỏ qua' in log


def test_file_bao_cao_hong_bao_loi_ro_rang(dia_ban_tam, capsys, monkeypatch):
    """Lỗi 10/11/2026: file báo cáo 0 byte / hỏng → zipfile.BadZipFile lọt qua mọi chỗ bắt lỗi (trang bắt OSError / ValueError) — trang
    Báo cáo ngày vỡ. Nay ValueError câu tiếng Việt: trang báo lỗi, lượt chạy báo ✗ mã 1."""
    cfg = dia_ban_tam
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    cfg.BAO_CAO_NGAY_PATH.parent.mkdir(parents=True, exist_ok=True)
    cfg.BAO_CAO_NGAY_PATH.write_bytes(b'')
    ng = BCN.NguonMay(DB)
    for ham in (ng.danh_sach_thon, lambda: BCN.doc_tong_hop(ng.doc_bao_cao()), lambda: BCN.so_lieu_hien_tai(ng)):
        with pytest.raises(ValueError, match='hỏng hoặc rỗng'):
            ham()
    _thon_gia(cfg, ['Bích Động'])
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 1
    assert 'hỏng hoặc rỗng' in capsys.readouterr().out
