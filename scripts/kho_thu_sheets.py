"""
Kiểm thử độ trung thực Google Sheets (F-01…F-12, đầu giai đoạn 3) và lớp bảng (L-01…L-06) trên Drive thật — chỉ dữ liệu giả, trong
_thu_nghiem/<lần chạy>_sheets/, xong bỏ vào thùng rác. Trả lời trước khi viết lớp bảng (kho/bang.py):

  F-01  PHAN_LOAI_DAT.xlsx (Bước 1 sinh) → Google Sheet → xlsx: tên tab, tab ẩn _DANH_MUC, ô gộp, mọi giá trị, định dạng chữ '@',
        dropdown (INDIRECT), độ rộng cột, màu tiêu đề; bộ đọc của Bước 2 (read_source) đọc bản xuất lại có giống bản gốc
  F-02  Excel TDP (bố cục chuẩn, có dòng tiêu đề + tên cột xuống dòng/NFD, bản .xls, bản .ods) → Sheet → xlsx: read_raw_file của
        Bước 1 cho cùng kết quả
  F-03  công thức chưa lưu giá trị (openpyxl ghi) → Sheet tính ra giá trị, bản xuất có sẵn giá trị (không cần LibreOffice)
  F-04  gõ như người dùng (USER_ENTERED) "06/10/2003", "86,3", "012345678901" ở locale vi_VN, có / không định dạng chữ
  F-05  dòng thêm bằng values.append (RAW) có mang định dạng cột (chữ cho CCCD, ngày dd/mm/yyyy, số) — INSERT_ROWS, OVERWRITE,
        INSERT_ROWS rồi đặt lại định dạng cột; dòng người gõ sau đó
  F-07  đặt locale vi_VN + múi giờ Asia/Ho_Chi_Minh
  F-08  công thức dấu phẩy hay chấm phẩy (vi_VN) qua API
  F-09  ba phiên cùng thêm dòng (appendCells, values.append INSERT_ROWS, values.append OVERWRITE; mỗi cách 3 × 80 dòng) → đủ dòng,
        không mất, không trùng
  F-10  vùng khóa: dòng tiêu đề chỉ kho sửa (thành viên ghi bị từ chối?), cột chỉ cảnh báo (thành viên ghi qua API được?)
  F-11  bảng lớn (mặc định 30 000 dòng × 36 cột như sổ theo dõi): thời gian chuyển, xuất xlsx dưới 10 MB?, đọc cả bảng qua API
  F-12  ghi đè nội dung Sheet bằng xlsx mới (files.update) giữ nguyên ID, quyền chia sẻ
Lớp bảng (kho/bang.py, kho/chuyen_doi.py) trên Sheets thật — cùng cột với tests/test_kho_bang.py:
  L-01  dam_bao_cau_truc: tiêu đề, _NHAT_KY ẩn, khóa cứng dòng tiêu đề, cột máy chỉ cảnh báo, cố định dòng, phiên bản; lần 2 không làm gì
  L-02  thành viên them_dong: hiển thị CCCD giữ 0 đầu, ngày dd/mm/yyyy, số '86,3', công thức Kiểm tra tính đúng; chạy lại không nhân dòng
  L-03  thành viên upsert cột máy; cột người kèm ky_vong khi ô đã bị sửa trên web → xung đột; _NHAT_KY; thành viên sửa tiêu đề bị chặn
  L-04  chuyen_doi.day_bang PHAN_LOAI (Bước 1 sinh): dropdown INDIRECT thành vùng trực tiếp, locale
  L-05  ba phiên them_dong cùng lúc (3 × 3 lô × 10 dòng): đủ dòng, mọi dòng đúng định dạng và công thức
  L-06  thay_tab hai lần: lần sau thay hết lần trước

Cần trên cùng máy: token kho (kho_dang_nhap.py --kho), token thành viên (kho_dang_nhap.py) cho F-10, LibreOffice cho F-02.
  python -X utf8 scripts/kho_thu_sheets.py                    # mọi mục
  python -X utf8 scripts/kho_thu_sheets.py --chi F-04 F-08    # vài mục
  python -X utf8 scripts/kho_thu_sheets.py --so-dong-lon 5000 --giu-lai
Kết quả: data/_he_thong/kho_thu_sheets/KET_QUA_<lần chạy>.json và .md. Mã thoát 1 nếu có mục ✗.
"""

import argparse
import dataclasses
import json
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parent.parent / 'tests'))
import config  # noqa: E402
import excel_io  # noqa: E402
from kho import bang as B, chia_se, chuyen_doi, dinh_danh as dd, mo_kho, ten_may, xac_thuc  # noqa: E402
from kho.kieu import CONG_THUC, NGAY, NGUOI, SO, Cot  # noqa: E402
from kho.loi import KhoKhongCoQuyen, KhoLoi  # noqa: E402
from kho.sheets_rest import SheetsRest  # noqa: E402
from kho_thu_song import DAT, GHI_NHAN, KHONG_DAT, KY, SoGhi  # noqa: E402

THU = '_thu_nghiem'
MUC = ('F-01', 'F-02', 'F-03', 'F-04', 'F-05', 'F-07', 'F-08', 'F-09', 'F-10', 'F-11', 'F-12', 'L-01', 'L-02', 'L-03', 'L-04', 'L-05', 'L-06')
COT_THU = [Cot('Mã'), Cot('Số CCCD'), Cot('Ngày cấp', NGAY), Cot('Diện tích', SO, mau_so='0.0'),
           Cot('Xác minh', chu=NGUOI, ds=('Chưa', 'Đã xác minh')), Cot('Ghi chú', chu=NGUOI),
           Cot('Kiểm tra', CONG_THUC, cong_thuc='=IF(AND({Xác minh}="Đã xác minh",{Ghi chú}=""),"Thiếu ghi chú","")'),
           Cot('Máy đọc', an=True)]
DONG_THU = [{'Mã': '1_1', 'Số CCCD': '012345678901', 'Ngày cấp': '06/10/2003', 'Diện tích': '86,3', 'Xác minh': 'Chưa'},
            {'Mã': '1_2', 'Số CCCD': '001234567890', 'Ngày cấp': date(2003, 10, 7), 'Diện tích': 120, 'Xác minh': 'Đã xác minh'},
            {'Mã': '2_5', 'Diện tích': 5.5}]


def _nap(ten):
    import importlib.util
    spec = importlib.util.spec_from_file_location(ten.replace('.py', ''), Path(__file__).resolve().parent / ten)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _gt(v):
    """Chuẩn hóa giá trị ô để so: ngày giờ 00:00 → ngày, số thực nguyên → int, chuỗi rỗng → None."""
    if isinstance(v, datetime):
        return v.date() if (v.hour, v.minute, v.second) == (0, 0, 0) else v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return None if v == '' else v


def so_sanh_workbook(goc, sau):
    """Khác biệt giữa hai file xlsx → dict từng khía cạnh (rỗng = giống)."""
    wa, wb = openpyxl.load_workbook(goc), openpyxl.load_workbook(sau)
    out = {'ten_tab': [], 'tab_an': [], 'o_gop': [], 'gia_tri': [], 'dinh_dang_chu': [], 'dropdown': [], 'do_rong': 0, 'mau': []}
    if wa.sheetnames != wb.sheetnames:
        out['ten_tab'] = [wa.sheetnames, wb.sheetnames]
    for ws in wa:
        if ws.title not in wb.sheetnames:
            continue
        w2 = wb[ws.title]
        if ws.sheet_state != w2.sheet_state:
            out['tab_an'].append(f'{ws.title}: {ws.sheet_state} → {w2.sheet_state}')
        g1, g2 = sorted(map(str, ws.merged_cells.ranges)), sorted(map(str, w2.merged_cells.ranges))
        if g1 != g2:
            out['o_gop'].append(f'{ws.title}: {g1[:4]} → {g2[:4]}')
        for hang in ws.iter_rows(max_row=max(ws.max_row, w2.max_row), max_col=max(ws.max_column, w2.max_column)):
            for c in hang:
                c2 = w2[c.coordinate]
                if _gt(c.value) != _gt(c2.value):
                    out['gia_tri'].append(f'{ws.title}!{c.coordinate}: {c.value!r} → {c2.value!r}')
                if c.value is not None and c.number_format == '@' and c2.number_format != '@':
                    out['dinh_dang_chu'].append(f'{ws.title}!{c.coordinate}: @ → {c2.number_format}')
                m1, m2 = (str(x.fill.fgColor.rgb)[-6:] if x.fill.fill_type else None for x in (c, c2))   # bỏ byte alpha (00/FF)
                if c.row <= 2 and m1 != m2:
                    out['mau'].append(f'{ws.title}!{c.coordinate}: {m1} → {m2}')
        d1 = sorted((str(d.sqref), d.type, str(d.formula1)) for d in ws.data_validations.dataValidation)
        d2 = sorted((str(d.sqref), d.type, str(d.formula1)) for d in w2.data_validations.dataValidation)
        if d1 != d2:
            out['dropdown'].append(f'{ws.title}: {len(d1)} quy tắc {d1[:2]} → {len(d2)} quy tắc {d2[:2]}')
        out['do_rong'] += sum(1 for k, d in ws.column_dimensions.items()
                              if d.width and abs((w2.column_dimensions[k].width or 0) - d.width) > 1)
    out['gia_tri'] = out['gia_tri'][:15] + ([f'… {len(out["gia_tri"]) - 15} ô khác nữa'] if len(out['gia_tri']) > 15 else [])
    out['dinh_dang_chu'] = out['dinh_dang_chu'][:10]
    out['mau'] = out['mau'][:4] + ([f'… {len(out["mau"]) - 4} ô khác nữa'] if len(out['mau']) > 4 else [])
    return out


def _so_df(a, b):
    import pandas as pd
    try:
        pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True), check_dtype=False)
        return None
    except AssertionError as e:
        return str(e).splitlines()[0:4]


def chay(kk, kn, run, so_dong_lon, chi, ghi):
    r = f'{THU}/{run}_sheets'
    sr = SheetsRest(kk.dr.phien)
    srn = SheetsRest(kn.dr.phien) if kn else None
    tmp = Path(tempfile.mkdtemp(prefix='gtdd_sheets_'))
    s = {}
    kk.dam_bao_diem_vao(THU)
    if kn:
        chia_se.cap_quyen(kk, THU, kn.ai.email, 'writer')
    kk.tao_thu_muc(r)

    def len_sheet(nguon, ten):
        return kk.tai_len(nguon, f'{r}/{ten}', kieu=dd.SHEET)

    def ve(t, ten):
        f = tmp / ten
        kk.tai_ve(t.duong_dan, f)
        return f

    def phan_loai():
        """Chạy Bước 1 trên Excel TDP giả → (PHAN_LOAI_DAT.xlsx, lỗi); chạy một lần cho F-01 và L-04."""
        if 'phan_loai' in s:
            return s['phan_loai']
        from test_stage1 import make_tdp
        tdp = tmp / 'TDP Thử.xlsx'
        make_tdp(tdp, [('1_1', 1, 1, 1, 'Nguyễn Văn Giả', 'thôn Thử', 100, 'ODT', None),
                       ('1_2', 2, 1, 2, 'Trần Thị Giả', 'thôn Thử', 200.5, 'LUC', None), ('2_5', 3, 2, 5, None, None, 150, 'CLN', None),
                       ('2_6', 4, 2, 6, 'UBND phường', None, 80, 'DGT', None)])
        ra = tmp / 'f01'
        p = subprocess.run([sys.executable, '-X', 'utf8', str(Path(__file__).resolve().parent / '1_process_land_data.py'),
                            '--moi', str(tdp), '--dot', 'f01', '--tdp', 'Thử', '--out-dir', str(ra), '--log-dir', str(ra)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        goc = ra / 'PHAN_LOAI_DAT.xlsx'
        s['phan_loai'] = (goc, None if p.returncode == 0 and goc.exists() else f'Bước 1 không chạy được: {p.stdout[-300:]} {p.stderr[-300:]}')
        return s['phan_loai']

    def f01():
        goc, loi = phan_loai()
        if loi:
            return KHONG_DAT, loi
        t0 = time.monotonic()
        t = len_sheet(goc, 'PHAN_LOAI_DAT.xlsx')
        sau = ve(t, 'f01_sau.xlsx')
        giay = time.monotonic() - t0
        kh = so_sanh_workbook(goc, sau)
        b2 = _nap('2_gcn_tracker.py')
        doc = _so_df(b2.read_source(goc), b2.read_source(sau))
        meta = sr.sheets_lay(t.id, fields='sheets(properties(title,hidden))')
        an_tren_sheet = [s['properties']['title'] for s in meta['sheets'] if s['properties'].get('hidden')]
        ws = next(w for w in openpyxl.load_workbook(goc) if w.data_validations.dataValidation)
        o = str(ws.data_validations.dataValidation[0].sqref).split()[0].split(':')[0]
        dv = sr.sheets_lay(t.id, fields='sheets(data(rowData(values(dataValidation))))', ranges=[f"'{ws.title}'!{o}"])
        dv = (((dv['sheets'][0].get('data') or [{}])[0].get('rowData') or [{}])[0].get('values') or [{}])[0].get('dataValidation')
        tom = (f'{giay:.0f} s; tab ẩn trên Sheet: {an_tren_sheet}; dropdown {ws.title}!{o} trên Sheet: {json.dumps(dv, ensure_ascii=False)}; khác: '
               + '; '.join(f'{k}={v}' for k, v in kh.items() if v) + (f'; read_source khác: {doc}' if doc else '; read_source giống'))
        ok = not (kh['ten_tab'] or kh['gia_tri'] or kh['o_gop']) and doc is None
        return (DAT if ok and not (kh['dropdown'] or kh['tab_an'] or kh['dinh_dang_chu']) else GHI_NHAN if ok else KHONG_DAT), tom

    def f02():
        from test_stage1 import make_tdp
        import unicodedata
        b1 = _nap('1_process_land_data.py')
        chuan = tmp / 'tdp_chuan.xlsx'
        make_tdp(chuan, [('1_1', 1, 1, 1, 'Nguyễn Văn Giả', 'thôn Thử', 100, 'ODT', None), ('1_2', 2, 1, 2, '', 'thôn Thử', 300, 'LUC', None)])
        tieu_de = tmp / 'tdp_tieu_de.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Phân khai 2026'
        ws['A1'] = 'BIỂU PHÂN KHAI THỬA ĐẤT NĂM 2026'
        h1 = ['STT', 'Tên đơn vị hành chính cấp xã', None, 'Thửa đất 2 cấp', None, 'Thửa đất 3 cấp', None, 'Thông tin bổ sung', None,
              None, None, 'Năm thực hiện']
        h2 = [None, 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ\nbản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
              unicodedata.normalize('NFD', 'Địa chỉ thửa đất chi tiết'), ' Diện tích ', unicodedata.normalize('NFD', 'Mã loại đất'), None]
        for i, v in enumerate(h1, 1):
            ws.cell(3, i, v)
        for i, v in enumerate(h2, 1):
            ws.cell(4, i, v)
        ws.merge_cells('B3:C3')
        ws.merge_cells('D3:E3')
        ws.append([1, 'Phường Cẩm Lý', 'Xã Cẩm Lý', 5, 12, 5, '12', 'Nguyễn Văn Giả', 'Thôn 1', 120.5, 'ONT', 2026])
        ws.append([2, 'Phường Cẩm Lý', 'Xã Cẩm Lý', 5, 13, 5, '13', '', 'Thôn 1', 300, 'LUC', 2026])
        wb.save(tieu_de)
        mau = [('chuẩn .xlsx', chuan), ('tiêu đề + gộp + NFD .xlsx', tieu_de)]
        for duoi in ('xls', 'ods'):
            excel_io.chay_soffice(excel_io.lenh_soffice('--convert-to', duoi, '--outdir', str(tmp), str(tieu_de)), f'chuyển {duoi}')
            mau.append((f'tiêu đề .{duoi}', tmp / f'tdp_tieu_de.{duoi}'))
        ket, ok = [], True
        for ten, f in mau:
            try:
                t = kk.tai_len(f, f'{r}/f02_{f.stem}_{f.suffix[1:]}.xlsx', kieu=dd.SHEET)
                sau = ve(t, f'f02_{f.stem}_{f.suffix[1:]}_sau.xlsx')
                a = b1.read_raw_file(f, defaultdict(list)).drop(columns=['Nguồn'], errors='ignore')
                b = b1.read_raw_file(sau, defaultdict(list)).drop(columns=['Nguồn'], errors='ignore')
                khac = _so_df(a, b)
                ket.append(f'{ten}: ' + ('giống' if khac is None else f'KHÁC {khac}'))
                ok &= khac is None
            except (KhoLoi, SystemExit, Exception) as e:  # noqa: BLE001 — ghi lại mọi lỗi của từng mẫu
                ket.append(f'{ten}: LỖI {type(e).__name__}: {e}')
                ok = False
        return (DAT if ok else KHONG_DAT), '; '.join(ket)

    def f03():
        f = tmp / 'cong_thuc.xlsx'
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append([2, 3, '=A1*B1', '=SUM(A1:B1)', '=IF(A1>1,"lớn","nhỏ")'])
        wb.save(f)
        truoc = excel_io._uncached_formulas(f)
        t = len_sheet(f, 'cong_thuc.xlsx')
        sau = ve(t, 'cong_thuc_sau.xlsx')
        v = [c.value for c in openpyxl.load_workbook(sau, data_only=True).active[1]]
        con_thieu = excel_io._uncached_formulas(sau)
        ok = v[2:5] == [6, 5, 'lớn'] and not con_thieu
        return (DAT if ok else KHONG_DAT), f'trước: thiếu giá trị={bool(truoc)}; sau khi qua Sheet: {v[2:5]}, còn thiếu giá trị={bool(con_thieu)}'

    def bang_kieu():
        if 'kieu' not in s:
            s['kieu'] = kk.tao_sheet(f'{r}/kieu_du_lieu')
        return s['kieu'].id

    def f07():
        sid = bang_kieu()
        sr.sheets_cap_nhat(sid, [{'updateSpreadsheetProperties': {'properties': {'locale': 'vi_VN', 'timeZone': 'Asia/Ho_Chi_Minh'},
                                                                   'fields': 'locale,timeZone'}}])
        p = sr.sheets_lay(sid, fields='properties(locale,timeZone)')['properties']
        ok = p.get('locale') == 'vi_VN' and p.get('timeZone') in ('Asia/Ho_Chi_Minh', 'Asia/Saigon')   # Google lưu theo tên cũ
        return (DAT if ok else KHONG_DAT), f'sau khi đặt: {p}'

    def f04():
        sid = bang_kieu()
        sr.sheets_cap_nhat(sid, [{'repeatCell': {'range': {'sheetId': 0, 'startRowIndex': 0, 'endRowIndex': 3, 'startColumnIndex': 2,
                                                           'endColumnIndex': 3},
                                                 'cell': {'userEnteredFormat': {'numberFormat': {'type': 'TEXT'}}},
                                                 'fields': 'userEnteredFormat.numberFormat'}}])
        sr.sheets_ghi_gia_tri(sid, 'A1:D1', [['06/10/2003', '86,3', '012345678901', '012345678901']], 'USER_ENTERED')
        sr.sheets_ghi_gia_tri(sid, 'A2:D2', [['06/10/2003', '86,3', '012345678901', '012345678901']], 'RAW')
        u = sr.sheets_doc(sid, ['A1:D2'])[0]
        f = sr.sheets_doc(sid, ['A1:D2'], gia_tri='FORMATTED_VALUE')[0]
        serial = (date(2003, 10, 6) - date(1899, 12, 30)).days
        nhan = [f'USER_ENTERED: ngày {u[0][0]!r} ({"đúng 06/10/2003" if u[0][0] == serial else "SAI"}), số {u[0][1]!r}, '
                f'CCCD cột chữ {u[0][2]!r}, CCCD cột thường {u[0][3]!r}',
                f'RAW: {u[1]!r}', f'hiển thị: {f}']
        ok = u[0][0] == serial and u[0][1] == 86.3 and u[0][2] == '012345678901'
        return (DAT if ok else GHI_NHAN), '; '.join(nhan)

    def f05():
        """Dòng thêm bằng values.append có mang định dạng cột (đặt sẵn từ dòng 2) không: INSERT_ROWS, OVERWRITE, và INSERT_ROWS rồi
        đặt lại định dạng cột (repeatCell từ dòng 2 tới hết) — cách lớp bảng định dùng vì F-09 cho thấy chỉ INSERT_ROWS không mất dòng."""
        serial = (date(2003, 10, 6) - date(1899, 12, 30)).days
        mong = [['012345678901', '06/10/2003', '86,3'], ['001234567890', '07/10/2003', '120,0'], ['012345678909', '08/10/2003', '5,0'],
                ['012345678902', '07/10/2003', '86,3']]
        dinh_dang = [{'repeatCell': {'range': {'sheetId': 0, 'startRowIndex': 1, 'startColumnIndex': c, 'endColumnIndex': c + 1},
                                     'cell': {'userEnteredFormat': {'numberFormat': nf}}, 'fields': 'userEnteredFormat.numberFormat'}}
                     for c, nf in ((1, {'type': 'TEXT'}), (2, {'type': 'DATE', 'pattern': 'dd/mm/yyyy'}), (3, {'type': 'NUMBER', 'pattern': '0.0'}))]
        ket, ok_cach_dung = [], False
        for ten, chen, dat_lai in (('INSERT_ROWS', True, False), ('OVERWRITE', False, False), ('INSERT_ROWS + đặt lại định dạng', True, True)):
            t = kk.tao_sheet(f'{r}/dinh_dang_cot_{int(chen)}{int(dat_lai)}')
            sr.sheets_cap_nhat(t.id, [{'updateSpreadsheetProperties': {'properties': {'locale': 'vi_VN'}, 'fields': 'locale'}}, *dinh_dang])
            sr.sheets_ghi_gia_tri(t.id, 'A1:D1', [['Khóa', 'CCCD', 'Ngày cấp', 'Diện tích']])
            for dong in ([['k1', '012345678901', serial, 86.3], ['k2', '001234567890', serial + 1, 120]], [['k9', '012345678909', serial + 2, 5]]):
                sr.sheets_noi_dong(t.id, 'A1:D1', dong, chen=chen)
                if dat_lai:
                    sr.sheets_cap_nhat(t.id, dinh_dang)
            sr.sheets_ghi_gia_tri(t.id, 'A5:D5', [['k3 (người gõ)', '012345678902', '07/10/2003', '86,3']], 'USER_ENTERED')
            u = sr.sheets_doc(t.id, ['A2:D5'])[0]
            hien = [h[1:4] for h in sr.sheets_doc(t.id, ['A2:D5'], gia_tri='FORMATTED_VALUE')[0]]
            ok = hien == mong and all(isinstance(h[1], str) for h in u)
            ok_cach_dung |= ok and dat_lai
            ket.append(f'{ten}: {"giữ" if ok else "MẤT"} định dạng — hiển thị {hien}')
        return (DAT if ok_cach_dung else KHONG_DAT), '; '.join(ket)

    def f08():
        sid = bang_kieu()
        sr.sheets_ghi_gia_tri(sid, 'F1:F3', [['x'], ['=IF(LEN(F1)>0,"có","không")'], ['=IF(LEN(F1)>0;"có";"không")']], 'USER_ENTERED')
        sr.sheets_cap_nhat(sid, [{'updateCells': {'start': {'sheetId': 0, 'rowIndex': 3, 'columnIndex': 5},
                                                  'rows': [{'values': [{'userEnteredValue': {'formulaValue': '=IF(LEN(F1)>0,"có","không")'}}]}],
                                                  'fields': 'userEnteredValue'}}])
        sr.sheets_ghi_gia_tri(sid, 'F5', [['=ROUND(86.25;1)']], 'USER_ENTERED')
        sr.sheets_ghi_gia_tri(sid, 'F6', [['=ROUND(86,25;1)']], 'USER_ENTERED')
        v = [x[0] if x else None for x in sr.sheets_doc(sid, ['F2:F6'], gia_tri='FORMATTED_VALUE')[0]]
        ct = [x[0] if x else None for x in sr.sheets_doc(sid, ['F3:F3'], gia_tri='FORMULA')[0]]
        return GHI_NHAN, (f'USER_ENTERED dấu phẩy → {v[0]!r}; USER_ENTERED chấm phẩy → {v[1]!r}; updateCells formulaValue dấu phẩy → '
                          f'{v[2]!r}; số thập phân trong công thức: 86.25 → {v[3]!r}, 86,25 → {v[4]!r}; đọc lại FORMULA → {ct!r}')

    def f09():
        """Ba luồng (như ba máy) cùng thêm dòng: appendCells của batchUpdate và values.append INSERT_ROWS, mỗi cách một bảng."""
        luong_so, lo_so, dong_lo = 3, 8, 10
        ket, ok = [], {}
        for cach in ('appendCells', 'values.append', 'values.append OVERWRITE'):
            t = kk.tao_sheet(f'{r}/ghi_song_song_{cach.replace(" ", "_")}')
            sr.sheets_ghi_gia_tri(t.id, 'A1:B1', [['Khóa', 'Phiên']])
            loi = []

            def ghi(ten):
                s2 = SheetsRest(xac_thuc.phien_http('kho'))
                for lo in range(lo_so):
                    khoa = [f'{ten}_{lo * dong_lo + i:03d}' for i in range(dong_lo)]
                    try:
                        if cach == 'appendCells':
                            rows = [{'values': [{'userEnteredValue': {'stringValue': k}}, {'userEnteredValue': {'stringValue': ten}}]}
                                    for k in khoa]
                            s2.sheets_cap_nhat(t.id, [{'appendCells': {'sheetId': 0, 'rows': rows, 'fields': 'userEnteredValue'}}])
                        else:
                            s2.sheets_noi_dong(t.id, 'A1:B1', [[k, ten] for k in khoa], chen=cach == 'values.append')
                    except KhoLoi as e:
                        loi.append(str(e)[:120])
            luong = [threading.Thread(target=ghi, args=(f'may{x}',)) for x in range(1, luong_so + 1)]
            for x in luong:
                x.start()
            for x in luong:
                x.join()
            khoa = [h[0] for h in sr.sheets_doc(t.id, ['A2:A2000'])[0] if h]
            du = luong_so * lo_so * dong_lo
            ok[cach] = len(khoa) == du and len(set(khoa)) == du and not loi
            ket.append(f'{cach}: {len(set(khoa))}/{du} khóa còn ({len(khoa)} dòng có dữ liệu){", lỗi " + str(loi[:2]) if loi else ""}')
        kq = DAT if all(ok.values()) else GHI_NHAN if ok['values.append'] else KHONG_DAT   # lớp bảng chỉ dùng values.append
        return kq, f'{luong_so} luồng × {lo_so} lô × {dong_lo} dòng — ' + '; '.join(ket)

    def f10():
        if srn is None:
            return KHONG_DAT, 'thiếu token thành viên (kho_dang_nhap.py)'
        t = kk.tao_sheet(f'{r}/vung_khoa')
        sr.sheets_ghi_gia_tri(t.id, 'A1:C2', [['Tiêu đề', 'Cột máy', 'Cột người'], ['a', 'b', 'c']])
        sr.sheets_cap_nhat(t.id, [
            {'addProtectedRange': {'protectedRange': {'range': {'sheetId': 0, 'startRowIndex': 0, 'endRowIndex': 1},
                                                      'description': 'Dòng tiêu đề', 'warningOnly': False,
                                                      'editors': {'users': [kk.ai.email]}}}},
            {'addProtectedRange': {'protectedRange': {'range': {'sheetId': 0, 'startRowIndex': 1, 'startColumnIndex': 1, 'endColumnIndex': 2},
                                                      'description': 'Cột máy', 'warningOnly': True}}}])
        ket = []
        for ai, s_, o in (('kho', sr, 'A1'), ('thành viên', srn, 'A1'), ('thành viên', srn, 'B2'), ('thành viên', srn, 'C2')):
            try:
                s_.sheets_ghi_gia_tri(t.id, o, [[f'{ai} sửa']])
                ket.append(f'{ai} ghi {o}: được')
            except KhoKhongCoQuyen:
                ket.append(f'{ai} ghi {o}: BỊ CHẶN')
            except KhoLoi as e:
                ket.append(f'{ai} ghi {o}: lỗi HTTP {getattr(e, "status", "?")} {getattr(e, "ly_do", "")}')
        chan = ('thành viên ghi A1: BỊ CHẶN', 'thành viên ghi A1: lỗi HTTP 400 INVALID_ARGUMENT')   # Sheets trả 400, không phải 403
        ok = ket[0] == 'kho ghi A1: được' and ket[1] in chan and ket[2:] == ['thành viên ghi B2: được', 'thành viên ghi C2: được']
        return (DAT if ok else GHI_NHAN), '; '.join(ket)

    def f11():
        b2 = _nap('2_gcn_tracker.py')
        cot = list(b2.ALL_COLUMNS)
        f = tmp / 'so_lon.xlsx'
        wb = openpyxl.Workbook(write_only=True)
        ws = wb.create_sheet('THEO DÕI')
        ws.append(cot)
        for i in range(so_dong_lon):
            hang = {c: None for c in cot}
            hang.update({'STT': i + 1, 'Mã tờ-thửa': f'{i // 300 + 1}_{i % 300 + 1}', 'TDP': 'Bích Động', 'Loại đất': 'Đất ở',
                         'Xã 2 cấp': 'Phường Bích Động', 'Xã 3 cấp': 'Thị trấn Bích Động',
                         'Số tờ bản đồ': i // 300 + 1, 'Số thứ tự thửa đất': i % 300 + 1, 'Mã loại đất': 'ODT',
                         'Số tờ bản đồ (3 cấp)': i // 300 + 1, 'Số thứ tự thửa đất (3 cấp)': i % 300 + 1,
                         'Diện tích': 100 + i % 97 + 0.5, 'Thông tin chủ': f'Nguyễn Văn Giả {i}',
                         'Địa chỉ thửa đất chi tiết': f'Thôn {i % 12 + 1}', 'Sheet nguồn': 'Đất ở - Có chủ', 'Hồ sơ GCN/GT': f'0{i:011d}',
                         'Xác minh chủ': 'Chưa xác minh', 'Tình trạng cấp GCN': 'Chưa xác minh'})
            ws.append([hang[c] for c in cot])
        wb.save(f)
        t0 = time.monotonic()
        t = len_sheet(f, 'so_lon.xlsx')
        t_len = time.monotonic() - t0
        t0 = time.monotonic()
        try:
            sau = ve(t, 'so_lon_sau.xlsx')
            xuat = f'xuất xlsx {sau.stat().st_size / 1e6:.1f} MB trong {time.monotonic() - t0:.0f} s'
            ok_xuat = True
        except KhoLoi as e:
            xuat, ok_xuat = f'XUẤT LỖI: {e}', False
        t0 = time.monotonic()
        du_lieu = sr.sheets_doc(t.id, [f'A1:{openpyxl.utils.get_column_letter(len(cot))}{so_dong_lon + 1}'])[0]
        doc = f'đọc qua API {len(du_lieu)} dòng trong {time.monotonic() - t0:.0f} s ({len(json.dumps(du_lieu)) / 1e6:.1f} MB JSON)'
        return (DAT if ok_xuat and len(du_lieu) == so_dong_lon + 1 else GHI_NHAN), (
            f'{so_dong_lon} dòng × {len(cot)} cột, file {f.stat().st_size / 1e6:.1f} MB; chuyển thành Sheet {t_len:.0f} s; {xuat}; {doc}')

    def f12():
        a, b = tmp / 'a.xlsx', tmp / 'b.xlsx'
        for f, gt in ((a, 'bản A'), (b, 'bản B')):
            wb = openpyxl.Workbook()
            wb.active['A1'] = gt
            wb.save(f)
        t = len_sheet(a, 'ghi_de.xlsx')
        if kn:
            kk.dr.quyen_tao(t.id, {'type': 'user', 'role': 'commenter', 'emailAddress': kn.ai.email})
        q1 = sorted((q.get('emailAddress'), q.get('role')) for q in kk.dr.quyen_liet_ke(t.id))
        t2 = len_sheet(b, 'ghi_de.xlsx')
        q2 = sorted((q.get('emailAddress'), q.get('role')) for q in kk.dr.quyen_liet_ke(t2.id))
        v = openpyxl.load_workbook(ve(t2, 'ghi_de_sau.xlsx')).active['A1'].value
        ok = t2.id == t.id and q1 == q2 and v == 'bản B' and t2.kieu == dd.SHEET
        return (DAT if ok else KHONG_DAT), (f'ID {"giữ nguyên" if t2.id == t.id else "ĐỔI"}, quyền {"giữ nguyên" if q1 == q2 else f"ĐỔI {q1} → {q2}"}, '
                                            f'nội dung sau ghi đè {v!r}, phiên bản {t.phien_ban} → {t2.phien_ban}')

    # ---------- lớp bảng (kho/bang.py, kho/chuyen_doi.py) trên Sheets thật ----------
    bk = B.mo_bang(kk, sr)
    bn = B.mo_bang(kn, srn) if kn else None

    def bang_thu():
        if 'lb' not in s:
            s['lb'] = B.BangRef(kk.tao_sheet(f'{r}/lop_bang').id, 'THEO DÕI')
            s['lb_moi'] = bk.dam_bao_cau_truc(s['lb'], COT_THU, 1)
        return s['lb']

    def l01():
        ref = bang_thu()
        lan2 = bk.dam_bao_cau_truc(ref, COT_THU, 1)
        m = sr.sheets_lay(ref.file_id, fields='properties(locale,timeZone),sheets(properties(title,hidden,gridProperties(frozenRowCount)),'
                                              'protectedRanges(description,warningOnly,editors),developerMetadata(metadataKey,metadataValue))')
        tabs = {x['properties']['title']: x for x in m['sheets']}
        tieu_de = sr.sheets_doc(ref.file_id, [f'{ref.a1}!1:1'])[0]
        tb = tabs.get(ref.tab, {})
        khoa = {k.get('description'): k for k in tb.get('protectedRanges', [])}
        ok = (s['lb_moi'] and not lan2 and tieu_de == [[c.ten for c in COT_THU]] and set(tabs) == {ref.tab, B.TAB_NHAT_KY}
              and tabs[B.TAB_NHAT_KY]['properties'].get('hidden') and B.MO_TA_TIEU_DE in khoa and not khoa[B.MO_TA_TIEU_DE].get('warningOnly')
              and tb['properties']['gridProperties'].get('frozenRowCount') == 1
              and [x['metadataValue'] for x in tb.get('developerMetadata', [])] == ['1'] and m['properties']['locale'] == 'vi_VN')
        return (DAT if ok else KHONG_DAT), (f'tab {list(tabs)}; vùng khóa {[(k, v.get("warningOnly", False)) for k, v in khoa.items()]}; '
                                            f'sửa tiêu đề: {khoa.get(B.MO_TA_TIEU_DE, {}).get("editors")}; lần 2 {"không làm gì" if not lan2 else "LÀM LẠI"}; '
                                            f'{m["properties"]}')

    def l02():
        if bn is None:
            return KHONG_DAT, 'thiếu token thành viên'
        ref = bang_thu()
        kq = bn.them_dong(ref, COT_THU, DONG_THU, khoa='Mã')
        kq2 = bn.them_dong(ref, COT_THU, DONG_THU[:1], khoa='Mã')
        hien = [d + [''] * (len(COT_THU) - 1 - len(d)) for d in
                sr.sheets_doc(ref.file_id, [f'{ref.a1}!A2:G4'], gia_tri='FORMATTED_VALUE')[0]]
        mong = [['1_1', '012345678901', '06/10/2003', '86,3', 'Chưa', '', ''],
                ['1_2', '001234567890', '07/10/2003', '120,0', 'Đã xác minh', '', 'Thiếu ghi chú'],
                ['2_5', '', '', '5,5', '', '', '']]
        ok = hien == mong and kq.them == ['1_1', '1_2', '2_5'] and kq2.khong_doi == ['1_1']
        return (DAT if ok else KHONG_DAT), f'thêm dòng {kq.dong_them}, chạy lại bỏ qua {kq2.khong_doi}; hiển thị {hien}'

    def l03():
        if bn is None:
            return KHONG_DAT, 'thiếu token thành viên'
        ref = bang_thu()
        if not bk.doc(ref):
            bn.them_dong(ref, COT_THU, DONG_THU, khoa='Mã')
        kq1 = bn.upsert_theo_khoa(ref, COT_THU, 'Mã', [{'Mã': '1_2', 'Diện tích': 121.5, 'Máy đọc': 'y'}])
        sr.sheets_ghi_gia_tri(ref.file_id, f'{ref.a1}!F2', [['Kho ghi trên web']], 'USER_ENTERED')      # người khác sửa sau khi đọc
        kq2 = bn.upsert_theo_khoa(ref, COT_THU, 'Mã', [{'Mã': '1_1', 'Ghi chú': 'TV ghi'}, {'Mã': '1_2', 'Ghi chú': 'TV ghi'}],
                                  cot_ghi=['Ghi chú'], ky_vong={'1_1': {'Ghi chú': ''}, '1_2': {'Ghi chú': ''}})
        d = {x['Mã']: x for x in bk.doc(ref, COT_THU)}
        nk = sr.sheets_doc(ref.file_id, [f"'{B.TAB_NHAT_KY}'"])[0]
        try:
            srn.sheets_ghi_gia_tri(ref.file_id, f'{ref.a1}!A1', [['đổi tiêu đề']])
            tieu_de = 'thành viên SỬA ĐƯỢC tiêu đề'
        except KhoLoi as e:
            tieu_de = f'thành viên sửa tiêu đề bị chặn ({getattr(e, "status", "?")})'
        ok = (kq1.ghi == [('1_2', 'Diện tích'), ('1_2', 'Máy đọc')] and kq2.ghi == [('1_2', 'Ghi chú')] and len(kq2.xung_dot) == 1
              and d['1_1']['Ghi chú'] == 'Kho ghi trên web' and d['1_2']['Ghi chú'] == 'TV ghi' and d['1_2']['Kiểm tra'] == ''
              and d['1_2']['Diện tích'] == 121.5 and len(nk) == 4 and 'bị chặn' in tieu_de)
        return (DAT if ok else KHONG_DAT), (f'cột máy {kq1.ghi}; cột người {kq2.ghi}, xung đột {[(x["khoa"], x["ly_do"]) for x in kq2.xung_dot]}; '
                                            f'Kiểm tra 1_2 sau khi có ghi chú {d["1_2"]["Kiểm tra"]!r}; _NHAT_KY {len(nk) - 1} dòng {nk[1:2]}; {tieu_de}')

    def l04():
        goc, loi = phan_loai()
        if loi:
            return KHONG_DAT, loi
        t, kq = chuyen_doi.day_bang(kk, goc, f'{r}/PHAN_LOAI_chuan_hoa.xlsx', sr=sr)
        wb = openpyxl.load_workbook(goc)
        ws = next(w for w in wb if w.data_validations.dataValidation)
        o = str(ws.data_validations.dataValidation[0].sqref).split()[0].split(':')[0]
        dv = sr.sheets_lay(t.id, fields='properties(locale,timeZone),sheets(data(rowData(values(dataValidation))))', ranges=[f"'{ws.title}'!{o}"])
        qt = (((dv['sheets'][0].get('data') or [{}])[0].get('rowData') or [{}])[0].get('values') or [{}])[0].get('dataValidation') or {}
        gt = ((qt.get('condition') or {}).get('values') or [{}])[0].get('userEnteredValue', '')
        ok = kq['dropdown'] > 0 and gt.startswith("='_DANH_MUC'!") and dv['properties']['timeZone'] in ('Asia/Ho_Chi_Minh', 'Asia/Saigon')
        return (DAT if ok else KHONG_DAT), f'{kq}; {ws.title}!{o} giờ là {gt!r}; {dv["properties"]}'

    def l05():
        ref = B.BangRef(kk.tao_sheet(f'{r}/lop_bang_song_song').id, 'THEO DÕI')
        bk.dam_bao_cau_truc(ref, COT_THU, 1)
        loi = []

        def ghi(ten):
            b = B.Bang(SheetsRest(xac_thuc.phien_http('kho')), kk.ai, kk.kho_email)
            for lo in range(3):
                try:
                    b.them_dong(ref, COT_THU, [{'Mã': f'{ten}_{lo}_{i}', 'Số CCCD': f'0{lo}{i:010d}', 'Ngày cấp': date(2003, 10, 6),
                                                'Diện tích': 1.5, 'Xác minh': 'Đã xác minh'} for i in range(10)], khoa='Mã')
                except KhoLoi as e:
                    loi.append(str(e)[:120])
        luong = [threading.Thread(target=ghi, args=(f'may{x}',)) for x in range(1, 4)]
        for x in luong:
            x.start()
        for x in luong:
            x.join()
        hien = sr.sheets_doc(ref.file_id, [f'{ref.a1}!A2:G200'], gia_tri='FORMATTED_VALUE')[0]
        khoa = [h[0] for h in hien if h]
        sai = [h for h in hien if len(h) < 7 or not h[1].startswith('0') or h[2] != '06/10/2003' or h[3] != '1,5' or h[6] != 'Thiếu ghi chú']
        ok = len(khoa) == 90 and len(set(khoa)) == 90 and not sai and not loi
        return (DAT if ok else KHONG_DAT), f'3 luồng × 3 lô × 10 dòng: {len(set(khoa))}/90 khóa, {len(sai)} dòng sai định dạng/công thức {sai[:2]}, lỗi {loi[:2]}'

    def l06():
        ref = B.BangRef(bang_thu().file_id, 'Xung đột nguồn')
        bk.thay_tab(ref, ['Mã tờ-thửa', 'Cột', 'Ghi chú'], [['1_1', 'Diện tích', 'Nguồn thay đổi'], ['1_2', '(dòng)', 'Không còn']])
        bk.thay_tab(ref, ['Mã tờ-thửa', 'Cột', 'Ghi chú'], [['2_5', 'Tên chủ', 'Nguồn thay đổi']])
        g = sr.sheets_doc(ref.file_id, [ref.a1])[0]
        ok = g == [['Mã tờ-thửa', 'Cột', 'Ghi chú'], ['2_5', 'Tên chủ', 'Nguồn thay đổi']]
        return (DAT if ok else KHONG_DAT), f'sau lần thay thứ hai: {g}'

    for ma, ten, ham in (('F-01', 'PHAN_LOAI_DAT xlsx → Sheet → xlsx', f01), ('F-02', 'Excel TDP các kiểu → Sheet → xlsx', f02),
                         ('F-03', 'Công thức chưa lưu giá trị', f03), ('F-07', 'Locale vi_VN, múi giờ', f07),
                         ('F-04', 'Gõ ngày / số / CCCD như người dùng', f04), ('F-05', 'Dòng thêm giữ định dạng cột', f05), ('F-08', 'Dấu phân cách công thức', f08),
                         ('F-09', 'Ba phiên cùng thêm dòng', f09), ('F-10', 'Vùng khóa với thành viên', f10),
                         ('F-11', f'Bảng lớn {so_dong_lon} dòng', f11), ('F-12', 'Ghi đè nội dung giữ ID và quyền', f12),
                         ('L-01', 'Lớp bảng: dựng cấu trúc', l01), ('L-02', 'Lớp bảng: thành viên thêm dòng', l02),
                         ('L-03', 'Lớp bảng: ghi theo khóa, xung đột, nhật ký', l03), ('L-04', 'Bảng loại B: đẩy + chuẩn hóa PHAN_LOAI', l04),
                         ('L-05', 'Lớp bảng: ba phiên cùng thêm dòng', l05), ('L-06', 'Lớp bảng: thay cả tab', l06)):
        if not chi or ma in chi:
            ghi(ma, ten, ham)
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description='Kiểm thử độ trung thực Google Sheets F-01…F-12 trên Drive thật (dữ liệu giả)')
    p.add_argument('--chi', nargs='+', choices=MUC, help='chỉ chạy các mục này')
    p.add_argument('--so-dong-lon', type=int, default=30000, help='số dòng bảng lớn của F-11 (mặc định 30000)')
    p.add_argument('--giu-lai', action='store_true', help='không bỏ dữ liệu thử vào thùng rác')
    a = p.parse_args(argv)
    run = f'{datetime.now():%Y%m%d_%H%M%S}_{ten_may()}'
    try:
        kk = mo_kho('kho')
        kn = mo_kho('nguoi') if xac_thuc.co_token('nguoi') else None
    except KhoLoi as e:
        print(f'✗ {e}')
        return 1
    kk.ai = dataclasses.replace(kk.ai, viec=run)
    print(f'Kiểm thử độ trung thực Google Sheets — lần chạy {run}: dữ liệu giả trong {THU}/{run}_sheets/\n', flush=True)
    so_ghi = SoGhi()
    r = chay(kk, kn, run, a.so_dong_lon, a.chi, so_ghi)
    if not a.giu_lai:
        try:
            kk.vao_thung_rac(r)
            print(f'\n✓ Đã bỏ {r} vào thùng rác')
        except KhoLoi as e:
            print(f'\n⚠ Không dọn được {r}: {e}')
    thu_muc = Path(config.HE_THONG_DIR) / 'kho_thu_sheets'
    thu_muc.mkdir(parents=True, exist_ok=True)
    (thu_muc / f'KET_QUA_{run}.json').write_text(json.dumps({'lan_chay': run, 'muc': so_ghi.muc}, ensure_ascii=False, indent=1),
                                                 encoding='utf-8')
    dong = [f'# Độ trung thực Google Sheets — {run}', '', '| Mục | Nội dung | Kết quả | Chi tiết | Giây |', '|---|---|---|---|---|']
    dong += [f'| {m["ma"]} | {m["ten"]} | {KY[m["ket_qua"]]} | {str(m["chi_tiet"]).replace("|", "/")} | {m["giay"]} |' for m in so_ghi.muc]
    (thu_muc / f'KET_QUA_{run}.md').write_text('\n'.join(dong) + '\n', encoding='utf-8')
    khong_dat = [m['ma'] for m in so_ghi.muc if m['ket_qua'] == KHONG_DAT]
    print(f'{"✗ Không đạt: " + ", ".join(khong_dat) if khong_dat else "✓ Mọi mục đạt hoặc đã ghi nhận"} — kết quả: {thu_muc / f"KET_QUA_{run}.json"}')
    return 1 if khong_dat else 0


if __name__ == '__main__':
    sys.exit(main())
