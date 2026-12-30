"""Sinh bộ ca chuẩn của crate buoc_2 bằng bản Python (scripts/2_gcn_tracker.py), dữ liệu bịa → ca/sinh.json: [[tên, [tham số]], kết quả].

    python -X utf8 rust/crates/buoc_2/ca/sinh_ca.py
    python -X utf8 rust/crates/buoc_2/ca/sinh_ca.py kiem     # chỉ so: bản Python hiện tại còn ra đúng sinh.json không

`cargo test -p buoc_2` chạy mọi ca qua bản Rust (tests/ca.rs). Sửa hàm Python đã chuyển thì test báo lệch: sửa cả bản Rust rồi chạy lại
lệnh trên. Ca gồm hằng của script, ca dựng tay (từng nhánh) và ca ngẫu nhiên có cấu trúc (hạt giống cố định, cùng bộ dựng với so_ngau_nhien.py).
"""

import contextlib
import json
import random
import sys
from pathlib import Path

import openpyxl
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ca_b2 as C  # noqa: E402

T, KHOA = C.T, C.KHOA
RA = Path(__file__).resolve().parent / 'sinh.json'
# số ca ngẫu nhiên mỗi hàm (cỡ nhỏ để file ca gọn; so_ngau_nhien.py chạy nhiều hơn)
SO_CA = {'nho': 300, 'doc_excel': 120, 'read_source': 80, 'read_dien': 40, 'read_existing': 80, 'merge': 60, 'write_tracker': 25, 'ghi_dong': 15,
         'danh_dau_dong': 150, 'danh_dau_bang': 80, 'main': 40}

COT_NGUON = [c for c in T.SOURCE_COLUMNS if c not in ('Loại đất', 'Sheet nguồn')]


def dong_nguon(k, xa2='Cẩm Lý', xa3='Xã Vũ Xá', to=5, thua=12, to3=3, thua3=7, ma='ONT', dt=120.5, chu='Nguyễn Văn An', dc='Thôn Triệu'):
    return [k, xa2, xa3, to, thua, to3, thua3, ma, dt, chu, dc]


def ca_nguon(tam, so, ten='read_source'):
    d = Path(tam) / 'PHAN_LOAI_DAT.xlsx'
    C.ghi_xlsx(so, d)
    bang = C.doc_lai(d)
    if ten == 'read_dien':
        return ['read_dien', [bang]], C.ma_khung(T.read_fill(d))
    src, in_, thoat = C.chay_in(T.read_source, d)
    if thoat is not None:
        return ['read_source', [bang]], {'thoat': str(thoat.code), 'in': C.dong_in(in_)}
    return ['read_source', [bang]], {'src': C.ma_khung(src), 'in': C.dong_in(in_)}


def so_file(tam, dong_theo_doi, ocr=None, tieu_de=None, ten_sheet=T.TRACKER_SHEET):
    """Sổ .xlsx dựng tay: tiêu đề (mặc định ALL_COLUMNS) + các dòng dict."""
    d = Path(tam) / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
    d.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = ten_sheet
    td = tieu_de or T.ALL_COLUMNS
    ws.append(td)
    for r in dong_theo_doi:
        ws.append([r.get(c) for c in td])
    if ocr is not None:
        w2 = wb.create_sheet(T.OCR_SHEET)
        w2.append(T.ALL_COLUMNS)
        for r in ocr:
            w2.append([r.get(c) for c in T.ALL_COLUMNS])
    wb.save(d)
    return d


def ca_existing(tam, d):
    with contextlib.chdir(tam):
        duong = str(Path(d).relative_to(tam))
        df, in_, thoat = C.chay_in(T.read_existing, Path(duong))
    tham = [C.doc_lai(d), Path(d).name, duong]
    if thoat is not None:
        return ['read_existing', tham], {'thoat': str(thoat.code), 'in': C.dong_in(in_)}
    return ['read_existing', tham], {'df': C.ma_khung(df), 'in': C.dong_in(in_)}


def ca_dong(theo_tab, cap, loai='gcn', thua=None, tep=None):
    tham = [[[t, [[k, [[c, v] for c, v in d.items()]] for k, d in dong.items()]] for t, dong in theo_tab.items()],
            C.ma_tham_dd(cap, loai, thua, tep)]
    so = T.RowRegister(theo_tab)
    kq, sua = T.danh_dau(so, cap, loai, thua, tep)
    doi = [[t, [[k, [[c, v] for c, v in o.items()]] for k, o in so.doi[t].items()]] for t in T.SHEETS_PARCEL]
    moi = [[k, [[c, v] for c, v in o.items()]] for k, o in so.moi.items()]
    o_doi = []
    for t in T.SHEETS_PARCEL:
        ds = []
        for k, o in so.doi[t].items():
            cu = so.goc[t][k]
            khac = {c: v for c, v in o.items() if v != cu.get(c, '')}
            if khac:
                ds.append([k, [[c, v] for c, v in khac.items()]])
        o_doi.append([t, ds])
    return ['danh_dau_dong', tham], {'doi': doi, 'moi': moi, 'o_doi': o_doi, 'them': [m[1] for m in moi], 'kq': C.ma_kq(kq), 'sua': sua}


def ca_bang(tam, d, cap, loai='gcn', thua=None, tep=None):
    wb = openpyxl.load_workbook(d)
    vao = C.xep_at(C.ta_so_nap(wb))
    wb.close()
    tham = [vao, Path(d).name, C.ma_tham_dd(cap, loai, thua, tep)]
    giu = {}
    cu = T.save_register
    T.save_register = lambda wb, *a: giu.setdefault('wb', wb)
    try:
        kq = T.mark_collected(d, cap, Path(tam) / 'sao_luu', kind=loai, parcel=thua, file=tep)
    except (KeyError, ValueError) as e:
        return ['danh_dau_bang', tham], {'loi': f'{type(e).__name__}: {e}'}
    finally:
        T.save_register = cu
    sua = 'wb' in giu
    return ['danh_dau_bang', tham], {'kq': C.ma_kq(kq), 'sua': sua, 'so': C.xep_at(C.ta_so_nap(giu['wb'])) if sua else vao}


def ca_hang():
    """Hằng của script (tên sheet / cột, danh sách chọn, công thức, hướng dẫn)."""
    kq = {'SOURCE_SHEETS': [list(x) for x in T.SOURCE_SHEETS.items()], 'SHEET_FILL': list(T.SHEET_FILL), 'SHEET_OCR': T.SHEET_OCR,
          'TRACKER_SHEET': T.TRACKER_SHEET, 'OCR_SHEET': T.OCR_SHEET, 'CONFLICT_SHEET': T.CONFLICT_SHEET, 'SOURCE_COLUMNS': T.SOURCE_COLUMNS,
          'COLUMN_FILL': T.COLUMN_FILL, 'MANUAL_COLUMNS': T.MANUAL_COLUMNS, 'COLUMN_DONE_SET': T.COLUMN_DONE_SET, 'CHECK_COLUMN': T.CHECK_COLUMN,
          'CHECK_TEMPLATE': T.CHECK_TEMPLATE, 'ALL_COLUMNS': T.ALL_COLUMNS, 'COMPARE_SOURCE': T.COMPARE_SOURCE,
          'DROPDOWNS': [list(x) for x in T.DROPDOWNS.items()], 'DEFAULTS': [list(x) for x in T.DEFAULTS.items()],
          'CONFLICT_COLUMNS': T.CONFLICT_COLUMNS, 'GUIDE_SHEET': T.GUIDE_SHEET, 'GUIDE': T.GUIDE,
          'TEXT_FORMAT_COLS': sorted(T.TEXT_FORMAT_COLS, key=[T.DOSSIER_GCN, T.DKDD_FORM].index), 'REGISTER_COLUMNS': list(T.REGISTER_COLUMNS),
          'COLUMN_DOSSIER': {k: list(v) for k, v in T.COLUMN_DOSSIER.items()}}
    return ['hang', []], kq


def ca_tay(tam):
    """Ca dựng tay theo từng nhánh của script."""
    td = COT_NGUON
    ra = [ca_hang()]
    # read_source: đủ bốn sheet, khóa lặp giữa sheet, dòng thiếu khóa, khóa có khoảng trắng / NFD, file TDP thiếu cột 3 cấp
    ra.append(ca_nguon(tam, {
        'Đất ở - Có chủ': [['BẢNG'], td, dong_nguon('1_1'), dong_nguon(' 1_2 '), dong_nguon(None), dong_nguon('1_3', chu='Tràn Văn B')],
        'Đất ở - Chưa có chủ': [['x'], td, dong_nguon('1_1', chu=None), dong_nguon('2_1')],
        'NN - Có chủ': [[], td, dong_nguon('2_1'), dong_nguon('2_2', ma='LUC', dt=1500)],
        'NN - Chưa có chủ': [[], td],
        'Đất UBND': [[], [KHOA, 'Xã 2 cấp', 'Xã 3 cấp'], ['9_9', 'Cẩm Lý', 'Xã Đan Hội'], ['1_1', 'Cẩm Lý', '']],
        'Đất khác': [[], ['Số tờ bản đồ', 'Số thứ tự thửa đất'], [1, 2]]}))
    ra.append(ca_nguon(tam, {'Đất ở - Có chủ': [[], [c for c in td if c not in T.COLUMN_FILL], [*dong_nguon('3_1')[:1], 3, 1, 'ONT', 10, 'A', 'x']]}))
    ra.append(ca_nguon(tam, {'Đất ở - Có chủ': [[], [c for c in td if c != 'Diện tích'], dong_nguon('3_1')[:-3] + ['A', 'x']]}))
    ra.append(ca_nguon(tam, {'Khác': [['x'], ['a']]}))
    ra.append(ca_nguon(tam, {'Đất UBND': [[], [KHOA, 'Xã 2 cấp'], ['5_5', 'X'], ['5_5', 'Y'], ['', 'Z']], 'Đất khác': [[], [KHOA], ['5_6']]},
                       'read_dien'))
    # read_existing: sổ mới, sổ cấu trúc cũ (Mã hồ sơ → Hồ sơ GCN/GT / Đơn ĐKĐĐ), sổ không có THEO DÕI, sổ thiếu cột khóa, có HỒ SƠ OCR
    ra.append(ca_existing(tam, so_file(tam, [{KHOA: '1_1', 'Ghi chú': ' a '}, {KHOA: '1_2', 'Diện tích': 12.5}],
                                       ocr=[{KHOA: '7_7', 'Sheet nguồn': T.SHEET_OCR}])))
    cu = ['STT', KHOA, 'TDP', 'Tên chủ', 'Số CCCD', 'Mã hồ sơ', T.DOSSIER_GCN, 'Ghi chú']
    ra.append(ca_existing(tam, so_file(tam, [{KHOA: '1_1', 'Mã hồ sơ': 'CHUACOGIAY_07519_1_1', 'Tên chủ': 'A'},
                                             {KHOA: '1_2', 'Mã hồ sơ': 'AA 123456', T.DOSSIER_GCN: 'BB 1'},
                                             {KHOA: '1_3', 'Mã hồ sơ': 'chuacogiay_x'}, {KHOA: '1_4'}], tieu_de=cu)))
    ra.append(ca_existing(tam, so_file(tam, [{KHOA: '1_1'}], tieu_de=['STT', KHOA, 'TDP'])))
    ra.append(ca_existing(tam, so_file(tam, [{KHOA: '1_1'}], ten_sheet='Sổ')))
    ra.append(ca_existing(tam, so_file(tam, [{'STT': 1}], tieu_de=['STT', 'Mã thửa'])))
    # list_first trên sổ dòng: thêm thửa (cùng tên > 5 thửa, xã cũ), ghi chú lệch, xung đột mã, phiên mới, tên file, Không áp dụng, ddk
    goc = {f'1_{i}': {KHOA: f'1_{i}', 'Thông tin chủ': 'Nguyễn Văn An', 'Diện tích': f'{100 + i}', 'Xã 3 cấp': 'Xã Đan Hội',
                      'Xã 2 cấp': 'Cẩm Lý', T.COLLECTED_GCN: 'Chưa'} for i in range(1, 8)}
    goc['1_2'].update({T.COLLECTED_GCN: 'Không áp dụng'})
    goc['1_3'].update({T.DOSSIER_GCN: 'CV 300012', T.SESSION_GCN: 'ocr_cu'})
    goc['1_4'].update({T.DOSSIER_GCN: 'AA 123456', T.SESSION_GCN: 'ocr_cu', 'Ghi chú': 'GCN AA 123456: đã ghi', T.COLLECTED_CCCD: 'Chưa'})
    goc['1_5'].update({'Sheet nguồn': T.SHEET_OCR, T.COLLECTED_GCN: 'Đã thu GCN'})
    cap = {'1_1': ('AA 1', 'ocr_trieu'), '1_2': ('AA 2', ''), '1_3': ('AA 3', 'ocr_trieu'), '1_4': ('AA 123456', 'ocr_moi'), '1_5': ('AA 5', None),
           '9_9': ('AA 9', 'ocr_trieu'), '8_8': ('AA 8', 'p'), ' 1_6 ': ('', 'x'), '7_7': ('AA 7', 'ocr_trieu')}
    t = {'V': '9', 'W': '009', 'T': '3', 'U': '', 'xa_cu': 'Đan Hội', 'chu': ['Nguyễn Văn An', 'Lê Thị B'], 'dien_tich': '1.182,1', 'ma_loai': 'ONT',
         'dia_chi': 'Thôn Triệu'}
    thua = {'1_1': {**t, 'chu': ['Trần C'], 'dien_tich': 101}, '1_3': t, '1_4': {**t, 'dien_tich': 104}, '9_9': t, '8_8': {**t, 'xa_cu': ''},
            '7_7': {}}
    tep = {'1_4': ('x - GCN.pdf', 'x - GT.pdf'), '9_9': ('', 'y - GT.pdf'), '1_1': ('a.pdf', '')}
    ra.append(ca_dong({T.TRACKER_SHEET: goc}, cap, 'gcn', thua, tep))
    ra.append(ca_dong({T.TRACKER_SHEET: goc, T.OCR_SHEET: {'7_7': {KHOA: '7_7'}}}, cap, 'ddk', thua, tep))
    ra.append(ca_dong({}, cap, 'gcn', thua, tep))
    # list_first trên bảng ô của file: sổ đủ, sổ cấu trúc cũ, sổ chưa có HỒ SƠ OCR (tạo sheet), HỒ SƠ OCR thiếu cột khóa
    dong = [{KHOA: k, **{c: v for c, v in d.items() if c != KHOA}} for k, d in goc.items()]
    d = Path(tam) / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
    T.write_tracker(pd.DataFrame(dong, columns=T.ALL_COLUMNS), [], d)
    ra.append(ca_bang(tam, d, cap, 'gcn', thua, tep))
    ra.append(ca_bang(tam, d, cap, 'ddk', thua, tep))
    ra.append(ca_bang(tam, so_file(tam, dong, tieu_de=cu), cap))
    ra.append(ca_bang(tam, so_file(tam, dong, ocr=[]), cap, 'gcn', thua))
    d2 = so_file(tam, dong)
    wb = openpyxl.load_workbook(d2)
    wb.create_sheet(T.OCR_SHEET).append(['STT', 'Ghi chú'])
    wb.save(d2)
    ra.append(ca_bang(tam, d2, cap, 'gcn', thua))
    return ra


def main():
    kiem = sys.argv[1:] == ['kiem']
    ca = []
    with C.thu_muc_tam() as tam:
        ca += ca_tay(tam)
        r = random.Random(20261123)
        for ten, n in SO_CA.items():
            for _ in range(n):
                x = C.sinh(ten, r, tam)
                if x is not None:
                    ca.append(x)
    ca = json.loads(json.dumps(ca, ensure_ascii=False))
    if kiem:                                  # bản Python còn ra như file ca không (sau khi sửa script / nâng pandas, openpyxl)
        cu = json.loads(RA.read_text(encoding='utf-8'))
        khac = [i for i, (a, b) in enumerate(zip(cu, ca)) if a != b]
        print(f'{len(ca)} ca, {len(khac) + abs(len(cu) - len(ca))} ca khác {RA.name}' + (f' (đầu tiên: ca {khac[0]}, {ca[khac[0]][0][0]})' if khac else ''))
        sys.exit(1 if khac or len(cu) != len(ca) else 0)
    RA.write_text(json.dumps(ca, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'{len(ca)} ca → {RA.name} ({RA.stat().st_size // 1024} KB)')


if __name__ == '__main__':
    main()
