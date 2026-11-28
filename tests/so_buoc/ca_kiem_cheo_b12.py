"""Ca so thêm của lượt kiểm chéo GĐ3 Bước 1 / 2 (23/11/2026): dạng file và tham số khác bộ ca trong ca_buoc.py — sheet ẩn, ô gộp, tiêu đề
lệch, ô ngày / giờ / lỗi / công thức đã tính / số quá 64 bit, đường dẫn có dấu và dấu cách, tham số viết tắt / dạng `--x=y`, file đang mở.
Nạp ở cuối ca_buoc.py (dùng chung `them`). Ca nhường (mã 75) không để ở đây vì bộ so gọi thẳng nhị phân: nhật ký quy chủ dạng lạ ở
tests/test_banin_lenh.py; `-h` của bản Rust in khác argparse (tên chương trình, cách ngắt dòng) — chưa làm trùng."""

from datetime import date, datetime, time
import zipfile

import openpyxl

import du_lieu_gia as D
from ca_buoc import P2, SO, TACH, X, hong, noi, sua_xlsx, them, xa

TEN = 'Kiểm chéo/TDP Hai  Dấu Cách_1.xlsx'
TDP = f'{X}{TEN}'
P1 = f'1|--moi|{TDP}|--dot|kc'
PL = 'dot/b1_an_phu/phan_loai/PHAN_LOAI_DAT.xlsx'


def tdp(sua=None, dau=False, tren=None):
    """File TDP giả dau_vao/excel/TEN (6 thửa); sua(wb) sửa thêm; dau: thêm sheet ẩn đứng đầu sổ."""
    def f(db):
        dong = [D.thua(301, 1, 1, 1, 'CHỦ MỘT'), D.thua(301, 2, 1, 2, 'CHỦ HAI', ma='LUC', dt=55.25), D.thua(301, 3, 1, 3, None, 'TÊN BA'),
                D.thua(302, 4, 2, 4, 'UBND xã', ma='DGT'), D.thua(302, 5, 2, 5, '', ma='SKC'), D.thua(302, 6, 2, 6, 'SÁU', ma='ODT+CLN')]
        p = D.file_tdp(db / 'dau_vao' / 'excel' / TEN, dong, tren=tren)
        if sua or dau:
            wb = openpyxl.load_workbook(p)
            if dau:
                an = wb.create_sheet('Ẩn đầu', 0)
                an.append(['rác'])
                an.sheet_state = 'hidden'
            if sua:
                sua(wb)
            wb.save(p)
    return f


def va_xml(doi, sheet_xml='xl/worksheets/sheet1.xml'):
    """Sửa thẳng XML sheet đầu của TEN (ô công thức kèm giá trị đã tính như Excel lưu)."""
    def f(db):
        p = db / 'dau_vao' / 'excel' / TEN
        with zipfile.ZipFile(p) as z:
            phan = {n: z.read(n) for n in z.namelist()}
        phan[sheet_xml] = doi(phan[sheet_xml].decode('utf-8')).encode('utf-8')
        with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
            for n, b in phan.items():
                z.writestr(n, b)
    return f


def an_sheet_dau(wb):
    wb.create_sheet('Hiện').append(['x'])
    wb.active = 1
    wb.worksheets[0].sheet_state = 'hidden'


def gop(wb):
    ws = wb.worksheets[0]
    ws.insert_rows(1)
    ws['C1'] = 'Thửa đất'
    ws.merge_cells('C1:F1')                   # dòng nhóm gộp nhiều cột
    ws.merge_cells('A4:A6')                   # Xã 2 cấp gộp dọc
    ws.merge_cells('H7:I7')                   # Tên chủ gộp sang Địa chỉ


def kieu_o(wb):
    ws = wb.worksheets[0]
    ws['G3'] = datetime(2026, 1, 2, 3, 4, 5)  # Thông tin chủ là ngày giờ
    ws['G4'] = True
    ws['J5'] = time(7, 8, 9)                  # Diện tích là giờ
    ws['G6'] = '#DIV/0!'
    ws['J6'] = 1e20
    ws['J7'] = -0.0
    ws['H8'] = 12345678901234
    ws['J8'] = '1e3'


def ngay_khong_gio(wb):
    ws = wb.worksheets[0]
    ws['G3'] = date(2026, 1, 2)
    ws['G3'].number_format = 'dd/mm/yyyy'


def tieu_de_lech(wb):
    ws = wb.worksheets[0]
    ws.insert_rows(1, 4)
    ws['A1'] = 'UBND XÃ THỬ'
    ws['A2'] = 'BIỂU TỔNG HỢP'
    ws['H6'] = ' Tên  chủ '               # khoảng trắng cứng, hai dấu cách
    ws['G6'] = 'Thông tin\nchủ'


def dat(ws, o, v):
    ws[o] = v


# ---------------------------------------------------------------- Bước 1
them('kc_b1_duong_dan_dau_cach', P1, chuan_bi=xa(tdp()))
them('kc_b1_sheet_an_dau', P1, chuan_bi=xa(tdp(dau=True)))
them('kc_b1_sheet_dau_bi_an', P1, chuan_bi=xa(tdp(an_sheet_dau)))
them('kc_b1_o_gop', P1, chuan_bi=xa(tdp(gop, tren={3: 'Thửa 2 cấp'})))
them('kc_b1_kieu_o', P1, chuan_bi=xa(tdp(kieu_o)))
them('kc_b1_ngay_khong_gio', P1, chuan_bi=xa(tdp(ngay_khong_gio)))
them('kc_b1_so_qua_64_bit', P1, chuan_bi=xa(tdp(lambda wb: dat(wb.worksheets[0], 'H3', 2 ** 70))))
them('kc_b1_tieu_de_lech', P1, chuan_bi=xa(tdp(tieu_de_lech)))
them('kc_b1_cong_thuc_da_tinh', P1, chuan_bi=xa(noi(tdp(lambda wb: dat(wb.worksheets[0], 'J3', '=50*2')),
                                                    va_xml(lambda x: x.replace('<f>50*2</f><v></v>', '<f>50*2</f><v>100</v>')
                                                           .replace('<f>50*2</f><v/>', '<f>50*2</f><v>100</v>')))))
them('kc_b1_cu_la_file_moi', f'{P1}|--cu|{TDP}', chuan_bi=xa(tdp()))
them('kc_b1_tham_so_bang', f'1|--moi={TDP}|--dot=kc|--tdp=  Có  Cách ', chuan_bi=xa(tdp()))
them('kc_b1_tham_so_viet_tat', f'1|--mo|{TDP}|--ph|kc|--roi', chuan_bi=xa(tdp()))
them('kc_b1_viet_tat_mo_ho', '1|--tach|--dot|b1_an_phu')
them('kc_b1_dot_hai_lan', f'{P1}|--dot|kc2', chuan_bi=xa(tdp()))
them('kc_b1_tdp_trang', f'{P1}|--tdp|   ', chuan_bi=xa(tdp()))
them('kc_b1_da_xu_ly_sheet_khong_file', f'{P1}|--da-xu-ly-sheet|BIEU 01', chuan_bi=xa(tdp()))
them('kc_b1_roi_b2_so_dang_mo', f'{P1}|--roi-buoc-2', chuan_bi=xa(tdp()), khoa=f'tinh_gia/xa_thu/{SO}')
them('kc_b1_nguon_dang_mo', P1, chuan_bi=xa(tdp()), khoa=f'tinh_gia/xa_thu/dau_vao/excel/{TEN}')
them('kc_b1_tach_nguon_gop_o', TACH, chuan_bi=xa(sua_xlsx(PL, lambda wb: (wb['TỔNG HỢP'].merge_cells('B1:D1'), wb['TỔNG HỢP'].merge_cells('J3:K3')))))
them('kc_b1_tach_nguon_kieu_o', TACH + '|--loc-chu|co_chu', chuan_bi=xa(sua_xlsx(PL, lambda wb: (
    dat(wb['TỔNG HỢP'], 'J3', datetime(2026, 2, 3, 4, 5)), dat(wb['TỔNG HỢP'], 'K4', True), dat(wb['Đất ở - Có chủ'], 'J3', '#REF!'),
    dat(wb['TỔNG HỢP'], 'M5', 1e-7)))))
them('kc_b1_tach_sheet_an', '1|--tach-theo-thon-cu|--dot|b1_an_phu', chuan_bi=xa(sua_xlsx(PL, lambda wb: setattr(wb['NN - Có chủ'], 'sheet_state', 'hidden'))))

# ---------------------------------------------------------------- Bước 2
them('kc_b2_nguon_kieu_o', P2, chuan_bi=xa(sua_xlsx(PL, lambda wb: (
    dat(wb['Đất ở - Có chủ'], 'J3', datetime(2026, 2, 3, 4, 5, 6)), dat(wb['Đất ở - Có chủ'], 'M4', True), dat(wb['NN - Có chủ'], 'J3', '#N/A'),
    dat(wb['NN - Có chủ'], 'M4', 1e15), dat(wb['NN - Có chủ'], 'G5', 7.0)))))
them('kc_b2_nguon_gop_o', P2, chuan_bi=xa(sua_xlsx(PL, lambda wb: (wb['Đất ở - Có chủ'].merge_cells('J3:K3'), wb['NN - Có chủ'].merge_cells('A1:C1')))))
them('kc_b2_nguon_sheet_an', P2, chuan_bi=xa(sua_xlsx(PL, lambda wb: setattr(wb['Đất ở - Có chủ'], 'sheet_state', 'hidden'))))
them('kc_b2_so_kieu_o', P2, chuan_bi=xa(sua_xlsx(SO, lambda wb: (
    dat(wb['THEO DÕI'], 'Q2', datetime(2026, 3, 4, 5, 6, 7)), dat(wb['THEO DÕI'], 'Q3', True), dat(wb['THEO DÕI'], 'Q4', 3.5),
    dat(wb['THEO DÕI'], 'Q5', '#VALUE!'), dat(wb['THEO DÕI'], 'Q6', 42)))))
them('kc_b2_so_gop_o', P2, chuan_bi=xa(sua_xlsx(SO, lambda wb: wb['THEO DÕI'].merge_cells('P3:Q3'))))
them('kc_b2_so_sheet_nguoi_dung', P2, chuan_bi=xa(sua_xlsx(SO, lambda wb: (wb.create_sheet('Ghi chép riêng').append(['a', 1]),
                                                                          setattr(wb['HỒ SƠ OCR'], 'sheet_state', 'hidden')))))
them('kc_b2_so_cong_thuc', P2, chuan_bi=xa(sua_xlsx(SO, lambda wb: dat(wb['THEO DÕI'], 'Q2', '=1+1'))))
them('kc_b2_tracker_dau_cach', P2 + '|--tracker|{goc}/Sổ có dấu cách/Theo dõi  mới.xlsx')
them('kc_b2_tracker_rong', P2 + '|--tracker=')
them('kc_b2_input_bang', '2|--input={db}/dot/b1_an_phu/phan_loai/PHAN_LOAI_DAT.xlsx|--dia-ban=' + D.XA)
them('kc_b2_input_hai_lan', P2 + '|--input|{db}/khong_co.xlsx')
them('kc_b2_input_thu_muc', '2|--input|{db}/dot')
them('kc_b2_input_khong_xlsx', '2|--input|{db}/dia_ban.json')
them('kc_b2_input_rong', '2|--input|{db}/rong.xlsx', chuan_bi=xa(hong('rong.xlsx', b'')))
them('kc_b2_input_khong_phai_zip', '2|--input|{db}/hong.xlsx', chuan_bi=xa(hong('hong.xlsx')))


# ---------------------------------------------------------------- chữ bắt đầu bằng = + - @ (BM-9, 28/11/2026)
CHU_DAU = ['=1+1', '+84 912 345 678', '-x', '@SUM(A1)', '=HYPERLINK("http://vi-du.invalid","y")']


def chu_dau(ws, *ten_cot, dong_ten=2):
    """Ô CHỮ (kiểu 's', như Excel lưu ô dạng Text) bắt đầu bằng = + - @ ở các cột tên `ten_cot`, từ dòng dưới dòng tên cột. Hai bản phải
    ghi lại là ô chữ nguyên văn, không thành công thức (excel_io.chu_thuan / xlsx::GiaTri::chu_thuan)."""
    cot = {}
    for o in ws[dong_ten]:
        cot.setdefault(str(o.value).strip(), o.column)
    for t in ten_cot:
        for r, v in zip(range(dong_ten + 1, ws.max_row + 1), CHU_DAU):
            ws.cell(r, cot[t]).value = v
            ws.cell(r, cot[t]).data_type = 's'


them('kc_b1_chu_dau_cong_thuc', P1 + '|--roi-buoc-2', '1|--tach-theo-thon|--dot|kc',
     chuan_bi=xa(tdp(lambda wb: chu_dau(wb.worksheets[0], 'Thông tin chủ', 'Tên chủ', 'Địa chỉ thửa đất chi tiết'))))
them('kc_b1_tach_chu_dau_cong_thuc', TACH, '1|--tach-theo-thon-cu|--dot|b1_an_phu',
     chuan_bi=xa(sua_xlsx(PL, lambda wb: [chu_dau(wb[s], 'Thông tin chủ', 'Tên chủ', 'Ghi chú') for s in ('TỔNG HỢP', 'Đất ở - Có chủ', 'NN - Có chủ')])))
them('kc_b2_nguon_chu_dau_cong_thuc', P2,
     chuan_bi=xa(sua_xlsx(PL, lambda wb: [chu_dau(wb[s], 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết') for s in ('Đất ở - Có chủ', 'NN - Có chủ')])))
them('kc_b2_so_chu_dau_cong_thuc', P2,
     chuan_bi=xa(sua_xlsx(SO, lambda wb: chu_dau(wb['THEO DÕI'], 'Ghi chú', 'Chủ sử dụng xác minh', 'Thông tin chủ', dong_ten=1))))
