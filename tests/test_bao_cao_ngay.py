"""Báo cáo ngày theo mẫu phường (scripts/bao_cao_ngay.py): ghép tên sheet ↔ TDP, đếm số liệu từ Bước 1 + bảng cập nhật thửa, điền dòng
hôm nay vào mẫu (lũy đẳng trong ngày, thêm dòng ngày chép công thức, số âm có cảnh báo, sửa ô D4 thiếu), chạy trên máy (file, --mau,
file đang mở), trên kho Drive giả (Sheet Bước 1, file giữ ID + bản _xem, khóa), lịch Task Scheduler và --lich."""

import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest

import bao_cao_ngay as BCN
import config
from kho import bang as B, chia_se, dinh_danh as dd, khoa
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import ban_do as BD  # noqa: E402

KHO, AN, DB = 'kho.gtdd@gmail.com', 'an@gmail.com', 't/p'
NGAY = date(2026, 10, 22)
CT = {'F': '=IF(A{r}="","",SUMIF($A$7:$A$1196,"<="&A{r},$B$7:$B$1196))', 'G': '=IF(A{r}="","",SUMIF($A$7:$A$1196,"<="&A{r},$C$7:$C$1196))',
      'H': '=IF(A{r}="","",SUMIF($A$7:$A$1196,"<="&A{r},$D$7:$D$1196))', 'I': '=IF(A{r}="","",SUMIF($A$7:$A$1196,"<="&A{r},$E$7:$E$1196))',
      'J': '=IF(A{r}="","",MAX(0,G{r}-H{r}))'}


def _mau_gia(path, sheets, so_ngay=3, goc=None):
    """Mẫu BÁO CÁO HẰNG NGÀY thu nhỏ đúng công thức của mẫu thật: sheet BÁO CÁO TỔNG + mỗi TDP một sheet có so_ngay dòng ngày từ 22/10;
    goc = {sheet: (B, C, D)} số gõ tay ở dòng ngày đầu; sheet đầu thiếu D4 (như sheet Bích Sơn của mẫu thật)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = BCN.SHEET_TONG
    ws['A3'], ws['B3'], ws['C3'], ws['D3'] = 'MỤC TIÊU TOÀN PHƯỜNG', 1000, 'NGÀY BÁO CÁO', '=TODAY()'
    for c, h in enumerate(['STT', 'TỔ DÂN PHỐ', 'TỔNG HỒ SƠ', 'ĐÃ THU THẬP', 'CẦN QUY CHỦ', 'ĐÃ QUY CHỦ', 'KHÔNG SỬ DỤNG',
                           'CÒN CẦN QUY CHỦ', 'TỶ LỆ THU THẬP', 'TỶ LỆ QUY CHỦ'], 1):
        ws.cell(6, c, h)
    for i, s in enumerate(sheets, 7):
        ws.cell(i, 1, i - 6)
        ws.cell(i, 2, s)
        for c, o in zip((3, 4, 5, 6), ('B4', 'D4', 'F4', 'D5')):
            ws.cell(i, c, f"='{s}'!{o}")
        ws.cell(i, 8, f'=MAX(0,E{i}-F{i})')
        ws.cell(i, 9, f'=IFERROR(D{i}/C{i},0)')
        ws.cell(i, 10, f'=IFERROR(F{i}/E{i},0)')
    for j, s in enumerate(sheets):
        w = wb.create_sheet(s)
        w['A4'], w['B4'], w['C4'] = 'TỔNG SỐ HỒ SƠ', 100 + j, 'SỐ HỒ SƠ ĐÃ THU THẬP'
        if j:
            w['D4'] = BCN.O_TONG['D4']
        w['E4'], w['F4'] = 'SỐ HỒ SƠ CẦN QUY CHỦ', BCN.O_TONG['F4']
        w['A5'], w['B5'], w['C5'], w['D5'] = 'SỐ HỒ SƠ CÒN LẠI', BCN.O_TONG['B5'], 'SỐ HỒ SƠ ĐÃ QUY CHỦ', BCN.O_TONG['D5']
        for c, h in enumerate(['NGÀY', 'SỐ HỒ SƠ ĐÃ THU THẬP', 'SỐ HỒ SƠ CẦN QUY CHỦ', 'SỐ HỒ SƠ ĐÃ QUY CHỦ', None,
                               'SỐ HỒ SƠ ĐÃ THU THẬP', 'SỐ HỒ SƠ CẦN QUY CHỦ', 'SỐ HỒ SƠ ĐÃ QUY CHỦ'], 1):
            w.cell(6, c, h)
        for i in range(so_ngay):
            r = 7 + i
            w.cell(r, 1, datetime.combine(NGAY + timedelta(days=i), datetime.min.time())).number_format = 'dd/MM/yyyy'
            for col in 'BCD':
                w[f'{col}{r}'].number_format = '#,##0'
            for col, ct in CT.items():
                w[f'{col}{r}'] = ct.format(r=r)
        if goc and s in goc:
            w['B7'], w['C7'], w['D7'] = goc[s]
    wb.save(path)


def _phan_loai_gia(thu_muc, tdp, thua, luc='2026-10-27T10:00:00'):
    """Kết quả Bước 1 giả trong thu_muc: PHAN_LOAI_DAT.xlsx (sheet TỔNG HỢP + các sheet phân loại, tiêu đề 2 dòng) + phan_loai.json.
    thua: [(Mã tờ-thửa, sheet, Tên chủ)]."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for ten in [BCN.SHEET_TONG_HOP] + BD.GD1_SHEETS:
        ws = wb.create_sheet(ten)
        ws.append([ten.upper()])
        ws.append(BD.GD1_COT)
        for khoa_, sheet, chu in thua:
            if ten == BCN.SHEET_TONG_HOP or ten == sheet:
                to, so = khoa_.split('_')
                ws.append([khoa_, to, so, chu, '', '', '100', 'ONT', 'Đất ở'])
    wb.save(thu_muc / config.PHAN_LOAI_FILE)
    (thu_muc / 'phan_loai.json').write_text(json.dumps({'run_id': thu_muc.parent.name, 'tdp': tdp, 'thoi_gian': luc,
                                                        'ket_qua': {'tong_hop': len(thua)}}, ensure_ascii=False), encoding='utf-8')
    return thu_muc / config.PHAN_LOAI_FILE


THUA = [('1_1', 'Đất ở - Có chủ', 'NGUYEN A'), ('1_2', 'Đất ở - Chưa có chủ', ''), ('1_3', 'NN - Chưa có chủ', ''), ('1_4', 'Đất khác', 'UBND X')]


def test_khoa_tdp_va_khop_sheet():
    assert BCN.khoa_tdp('TDP Minh Đức') == BCN.khoa_tdp('Minh Đức') == BCN.khoa_tdp('  minh  đức ') == 'minh đức'
    assert BCN.khoa_tdp('Mỏ Thổ ') == BCN.khoa_tdp('Mỏ Thổ') and BCN.khoa_tdp('Tự') == 'tự'
    khop, cb = BCN.khop_sheet_tdp([BCN.SHEET_TONG, 'Bích Động', 'TDP Bích Động', 'Mỏ Thổ '])
    assert khop == {'bích động': 'Bích Động', 'mỏ thổ': 'Mỏ Thổ '} and cb == ['sheet "TDP Bích Động" trùng TDP với sheet "Bích Động" — bỏ qua']


def test_dem_thu_thap_va_so_lieu_tdp(tmp_path):
    f = _phan_loai_gia(tmp_path / 'p1' / 'phan_loai', 'Bích Động', THUA)
    assert BCN.dem_thu_thap(f) == 4 == json.loads((f.parent / 'phan_loai.json').read_text(encoding='utf-8'))['ket_qua']['tong_hop']
    gd1 = BD.nap_gd1(f)
    assert BCN.so_lieu_tdp(gd1, {}, 4) == {'thu_thap': 4, 'can_quy_chu': 2, 'da_quy_chu': 0}      # 1_2, 1_3; Đất khác có chủ không tính
    cap_nhat = {'1_3': {'Chủ sử dụng xác minh': 'TRAN B'}, '1_1': {'Chủ sử dụng xác minh': 'KHONG TINH'}}
    assert BCN.so_lieu_tdp(gd1, cap_nhat, 4) == {'thu_thap': 4, 'can_quy_chu': 2, 'da_quy_chu': 1}
    wb = openpyxl.Workbook()
    wb.active.title = 'Khác'
    buf = tmp_path / 'khong_tong_hop.xlsx'
    wb.save(buf)
    assert BCN.dem_thu_thap(buf) is None


def test_dien_sheet_ngay_lan_dau_chay_lai_ngay_sau_va_them_dong(tmp_path):
    """Dòng ngày = lũy kế hôm nay − tổng các dòng trước; chạy lại cùng ngày ghi đè; ngày mới sau ngày cuối thêm dòng chép công thức;
    số âm có cảnh báo; ô D4 trống được ghi công thức; ngày giữa không có dòng → lỗi."""
    f = tmp_path / 'mau.xlsx'
    _mau_gia(f, ['Bích Động', 'Tự'], so_ngay=3, goc={'Bích Động': (100, 20, 5)})
    wb = openpyxl.load_workbook(f)
    ws = wb['Bích Động']
    r = BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=1), {'thu_thap': 100, 'can_quy_chu': 22, 'da_quy_chu': 8})
    assert (r['dong'], r['tang'], r['them_dong']) == (8, {'thu_thap': 0, 'can_quy_chu': 2, 'da_quy_chu': 3}, False)
    assert r['luy_ke'] == {'thu_thap': 100, 'can_quy_chu': 22, 'da_quy_chu': 8}
    assert ws['D4'].value == BCN.O_TONG['D4'] and any('ô D4 trống' in c for c in r['canh_bao'])    # sheet đầu thiếu D4
    r = BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=1), {'thu_thap': 100, 'can_quy_chu': 22, 'da_quy_chu': 9})
    assert r['tang'] == {'thu_thap': 0, 'can_quy_chu': 2, 'da_quy_chu': 4} and [ws.cell(8, c).value for c in (2, 3, 4)] == [0, 2, 4]
    assert not r['canh_bao']                                                                     # D4 đã có, không báo nữa
    r = BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=2), {'thu_thap': 90, 'can_quy_chu': 22, 'da_quy_chu': 9})
    assert r['dong'] == 9 and r['tang'] == {'thu_thap': -10, 'can_quy_chu': 0, 'da_quy_chu': 0}
    assert any('nhỏ hơn lũy kế' in c and 'số âm' in c for c in r['canh_bao'])
    r = BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=4), {'thu_thap': 95, 'can_quy_chu': 23, 'da_quy_chu': 9})   # sau ngày cuối (24/10)
    assert r['dong'] == 10 and r['them_dong'] and r['tang'] == {'thu_thap': 5, 'can_quy_chu': 1, 'da_quy_chu': 0}
    assert ws['A10'].value == datetime(2026, 10, 26) and ws['A10'].number_format == 'dd/MM/yyyy'
    assert ws['F10'].value == CT['F'].format(r=10) and ws['J10'].value == CT['J'].format(r=10) and ws['B10'].number_format == '#,##0'
    with pytest.raises(ValueError, match='không có dòng ngày 25/10/2026'):
        BCN.dien_sheet_tdp(ws, NGAY + timedelta(days=3), {'thu_thap': 95, 'can_quy_chu': 23, 'da_quy_chu': 9})
    ws2 = wb['Tự']                                                                               # sheet chưa có số nào: lũy kế = dòng đầu
    r = BCN.dien_sheet_tdp(ws2, NGAY, {'thu_thap': 7, 'can_quy_chu': 1, 'da_quy_chu': 0})
    assert r['dong'] == 7 and not r['them_dong'] and [ws2.cell(7, c).value for c in (2, 3, 4)] == [7, 1, 0] and not r['canh_bao']
    ws2.delete_rows(7, 3)                                                                       # mẫu không có dòng ngày nào → tự mở dòng 7
    r = BCN.dien_sheet_tdp(ws2, NGAY, {'thu_thap': 7, 'can_quy_chu': 1, 'da_quy_chu': 0})
    assert r['dong'] == 7 and r['them_dong'] and ws2['A7'].value == datetime(2026, 10, 22) and ws2['B7'].value == 7


def test_chay_tren_may_thieu_file_mau_chay_lai_va_json(dia_ban_tam, capsys, monkeypatch):
    """Chế độ máy: chưa có file → ✗; --mau chép mẫu rồi điền dòng hôm nay cho TDP có Bước 1, sheet chưa có Bước 1 giữ nguyên;
    chạy lại không đổi; thêm cập nhật thửa rồi chạy lại → đã quy chủ tăng; bao_cao_ngay.json cho trang app; file đang mở → ✗."""
    cfg = dia_ban_tam
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA[:3], luc='2026-10-26T09:00:00')
    _phan_loai_gia(cfg.thu_muc_dot('p2')['PHAN_LOAI'], 'TDP Bích Động', THUA, luc='2026-10-27T09:00:00')      # mới hơn → dùng
    _phan_loai_gia(cfg.thu_muc_dot('p3')['PHAN_LOAI'], 'Lạ', THUA[:1])                                       # không có sheet
    mau = cfg.DATA_ROOT / 'mau.xlsx'
    _mau_gia(mau, ['Bích Động', 'TDP Minh Đức', 'Mỏ Thổ '], goc={'Bích Động': (3, 2, 0)})
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 1
    assert 'Chưa có file báo cáo ngày' in capsys.readouterr().out and not cfg.BAO_CAO_NGAY_PATH.exists()
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai', '--mau', str(mau)]) == 0
    out = capsys.readouterr().out
    assert 'Đã chép mẫu' in out and '✓ Bích Động (phiên p2)' in out and 'Chưa có Bước 1, giữ nguyên: TDP Minh Đức, Mỏ Thổ' in out
    assert 'phiên p3 (TDP "Lạ") không có sheet' in out and 'tính thử' not in out                   # --khong-tinh-lai: không nhắc LibreOffice
    ws = openpyxl.load_workbook(cfg.BAO_CAO_NGAY_PATH)['Bích Động']
    dong = [r for r in range(7, 60) if ws.cell(r, 1).value and ws.cell(r, 1).value.date() == date.today()]
    assert len(dong) == 1 and [ws.cell(dong[0], c).value for c in (2, 3, 4)] == [1, 0, 0]     # lũy kế 4/2/0 − dòng 22/10 (3, 2, 0)
    tt = json.loads((cfg.BAO_CAO_NGAY_DIR / BCN.TEN_TOM_TAT).read_text(encoding='utf-8'))
    assert tt['tdp']['Bích Động']['luy_ke'] == {'thu_thap': 4, 'can_quy_chu': 2, 'da_quy_chu': 0} and tt['bo_qua'] == ['TDP Minh Đức', 'Mỏ Thổ ']
    assert tt['tdp']['Bích Động']['dong'] == dong[0] and tt['ngay'] == date.today().isoformat() and tt['tinh_lai'] is None
    import quy_chu                                       # chế độ máy: quy chủ trên bản đồ = nhật ký quy chủ (05/11/2026)
    quy_chu.ghi_nhat_ky(cfg.BAN_DO_NHAT_KY, [{'Mã tờ-thửa': '1_2', 'Cột': 'Tên chủ', 'Cũ': '', 'Mới': 'TRAN B'}])
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 0
    ws = openpyxl.load_workbook(cfg.BAO_CAO_NGAY_PATH)['Bích Động']
    assert [ws.cell(dong[0], c).value for c in (2, 3, 4)] == [1, 0, 1] and ws.cell(dong[0] + 1, 1).value is None
    assert ws['D4'].value == BCN.O_TONG['D4'] and ws['B4'].value == 100                        # D4 thiếu được bổ sung, B4 giữ nguyên

    def _loi(*a, **k):
        raise PermissionError('đang mở')
    monkeypatch.setattr(os, 'replace', _loi)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai']) == 1
    assert 'đang mở trong Excel' in capsys.readouterr().out and not cfg.BAO_CAO_NGAY_PATH.with_suffix('.tmp').exists()


def test_kiem_tinh_lai_khong_co_libreoffice(monkeypatch):
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    assert BCN.kiem_tinh_lai(b'', {'tdp': {}}) == {'engine': None, 'loi': [], 'tong': {}}


@pytest.fixture
def kg(dia_ban_tam, monkeypatch):
    """Kho Drive + Sheets giả: địa bàn t/p chia cho An (Gmail người làm), Sheet xuất được xlsx; khóa không chờ chỉ mục."""
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))
    mc.xuat_sheet = ms.xuat_xlsx

    def mo(email=AN):
        return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may='MAY_A', email=email, viec=BCN.TEN_KHOA), cho_chi_muc=0)
    kk = mo(KHO)
    for p in (DB, '_he_thong'):
        chia_se.cap_quyen(kk, kk.dam_bao_diem_vao(p).duong_dan, AN)
    k = mo()
    return SimpleNamespace(mc=mc, ms=ms, mo=mo, kk=kk, k=k, b=B.Bang(ms.ket_noi(AN), k.ai, KHO))


def test_chay_tren_kho_sheet_buoc1_file_giu_id_ban_xem_va_khoa(kg, dia_ban_tam, tmp_path, capsys):
    """Chế độ kho: Bước 1 là Google Sheet (xuất xlsx), bảng cập nhật thửa là Sheet, file báo cáo .xlsx trên kho thay nội dung tại chỗ
    (cùng ID) kèm Sheet _xem và json; khóa trả sau khi chạy; máy khác đang giữ khóa → ⚠ mã 1; file đã bị đổi thành Sheet → ✗."""
    k, b = kg.k, kg.b
    f = _phan_loai_gia(tmp_path / 'p1' / 'phan_loai', 'Bích Động', THUA)
    k.tai_len(f, f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)
    k.tai_len(f.parent / 'phan_loai.json', f'{DB}/dot/p1/phan_loai/phan_loai.json')
    BD.luu_cap_nhat_kho(k, b, DB, '1_2', 1, 2, {'Chủ sử dụng xác minh': 'TRAN B', 'Xác minh chủ': 'Đã xác minh'}, {})
    mau = tmp_path / 'mau.xlsx'
    _mau_gia(mau, ['Bích Động', 'Tự'])
    ng = BCN.NguonKho(k, b, DB)
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai'], kho=k, bang=b) == 1
    assert 'Chưa có file báo cáo ngày' in capsys.readouterr().out
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai', '--mau', str(mau)], kho=k, bang=b) == 0
    out = capsys.readouterr().out
    assert '✓ Bích Động (phiên p1)' in out and 'Chưa có Bước 1, giữ nguyên: Tự' in out
    t1 = k.thong_tin(ng.p_bao_cao)
    assert t1.kieu == dd.NHI_PHAN and k.thong_tin(ng.p_xem).kieu == dd.SHEET
    ws = openpyxl.load_workbook(__import__('io').BytesIO(k.doc_bytes(ng.p_bao_cao)))['Bích Động']
    tt = ng.doc_tom_tat()
    dong = tt['tdp']['Bích Động']['dong']
    assert [ws.cell(dong, c).value for c in (2, 3, 4)] == [4, 2, 1] and ws.cell(dong, 1).value.date() == date.today()
    assert tt['tdp']['Bích Động']['luy_ke'] == {'thu_thap': 4, 'can_quy_chu': 2, 'da_quy_chu': 1} and tt['email'] == AN
    assert khoa.xem_khoa(k, f'{DB}:{BCN.TEN_KHOA}') == []                                        # khóa đã trả
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai'], kho=k, bang=b) == 0
    assert k.thong_tin(ng.p_bao_cao).id == t1.id                                                  # ghi đè tại chỗ, giữ ID
    assert {t.duong_dan for t in k.liet_ke(f'{DB}/bao_cao_ngay')} == {ng.p_bao_cao, ng.p_xem, ng.p_tom_tat}
    giu = khoa.gianh_khoa(kg.kk, f'{DB}:{BCN.TEN_KHOA}', cho=0)                                   # máy quản trị đang cập nhật
    assert BCN.main(['--dia-ban', DB, '--khong-tinh-lai'], kho=k, bang=b) == 1
    assert '⚠ t/p: Đang có người giữ' in capsys.readouterr().out
    khoa.tra_khoa(kg.kk, giu)
    k2 = kg.mo()                                                                                  # địa bàn khác: file đã thành Sheet
    kg.kk.dam_bao_diem_vao('u/q')
    chia_se.cap_quyen(kg.kk, 'u/q', AN)
    k2.tai_len(mau, f'u/q/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}', kieu=dd.SHEET)
    assert BCN.main(['--dia-ban', 'u/q', '--khong-tinh-lai'], kho=k2, bang=b) == 1
    assert 'đã bị chuyển thành Google Sheet' in capsys.readouterr().out


def test_cai_go_lich_va_lich_moi_dia_ban(dia_ban_tam, monkeypatch, tmp_path, capsys):
    """--cai-lich đặt Task Scheduler HOURLY /MO <giờ> chạy --lich --vai …; --go-lich; --lich chạy mọi địa bàn trên máy, địa bàn chưa có
    file báo cáo bỏ qua, in vào log data/_he_thong/bao_cao_ngay/<ngày>.log."""
    cfg = dia_ban_tam
    goi = []

    class R:
        returncode, stdout, stderr = 0, 'SUCCESS', ''
    assert BCN.main(['--cai-lich', '--gio', '3', '--vai', 'kho'], chay_lenh=lambda lenh, **kw: goi.append(lenh) or R()) == 0
    lenh = goi[0]
    assert lenh[:2] == ['schtasks', '/Create'] and lenh[lenh.index('/SC') + 1] == 'HOURLY' and lenh[lenh.index('/MO') + 1] == '3'
    assert lenh[lenh.index('/TN') + 1] == BCN.TEN_LICH and lenh[-1].endswith('bao_cao_ngay.py" --lich --vai kho') and '-X utf8' in lenh[-1]
    assert 'mỗi 3 giờ' in capsys.readouterr().out
    assert BCN.main(['--go-lich'], chay_lenh=lambda lenh, **kw: goi.append(lenh) or R()) == 0 and goi[1][:2] == ['schtasks', '/Delete']
    R.returncode = 1
    assert BCN.main(['--go-lich'], chay_lenh=lambda lenh, **kw: R()) == 1
    monkeypatch.setattr(config, 'HE_THONG_DIR', tmp_path / 'he_thong')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    cfg.tao_dia_ban('u', 'q', root=cfg.DATA_ROOT)                                                # địa bàn chưa có file báo cáo
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA)
    mau = tmp_path / 'mau.xlsx'
    _mau_gia(mau, ['Bích Động'])
    (cfg.BAO_CAO_NGAY_DIR).mkdir(parents=True)
    __import__('shutil').copy2(mau, cfg.BAO_CAO_NGAY_PATH)
    capsys.readouterr()
    assert BCN.main(['--lich']) == 0
    assert capsys.readouterr().out == ''
    log = next((tmp_path / 'he_thong' / 'bao_cao_ngay').glob('*.log')).read_text(encoding='utf-8')
    assert log.startswith('--- ') and '✓ Bích Động (phiên p1)' in log and '⚠ u/q: chưa có file báo cáo ngày — bỏ qua' in log
