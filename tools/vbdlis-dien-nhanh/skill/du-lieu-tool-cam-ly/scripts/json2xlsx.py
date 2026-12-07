# Ghi danh sách TB (dạng JSON của tool) ra file Excel nạp được vào "VBDLIS Điền Nhanh – Cẩm Lý" (xã Cẩm Lý)
# Mỗi TB: 1 dòng "Người nộp" (kèm các ô của cả TB), các dòng "Chủ 1..", các dòng "Thửa 1.."
# Dùng: python3 json2xlsx.py in1.json [in2.json ...] out.xlsx
import json, sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
COLS = [('tb','TB'),('dong','Dòng'),('hoTen','Họ tên'),('ngaySinh','Ngày sinh'),('namSinh','Năm sinh'),('gioiTinh','Giới tính'),
        ('loaiGiayTo','Loại giấy tờ'),('soGiayTo','Số giấy tờ'),('soTo','Số tờ'),('soThua','Số thửa'),('dienTich','Diện tích'),
        ('mdsd','MĐSD'),('nguonGoc','Nguồn gốc'),('thoiHan','Thời hạn'),('diaChi','Địa chỉ'),('soBienNhan','Số biên nhận'),
        ('diaChiTaiSan','Địa chỉ tài sản'),('giayTo','Giấy tờ'),('ghiChu','Ghi chú')]
TEXT = {'tb','soGiayTo','soTo','soThua','dienTich','ngaySinh','namSinh','soBienNhan'}   # ghi kiểu chữ (giữ số 0 đầu CCCD, 56.5…)
def rows_of(x):
    tbv = {'soBienNhan': x.get('soBienNhan',''), 'diaChiTaiSan': x.get('diaChiTaiSan',''),
           'giayTo': '; '.join(x.get('giayTo') or []), 'ghiChu': x.get('ghiChu','')}
    n = x.get('nguoiNop') or {}
    yield {**tbv, 'dong':'Người nộp', 'hoTen':n.get('hoTen',''), 'soGiayTo':n.get('soGiayTo',''), 'diaChi':n.get('diaChi','')}
    for i,p in enumerate(x.get('chu') or [], 1):
        yield {'dong':f'Chủ {i}', **{k:p.get(k,'') for k in ('hoTen','ngaySinh','namSinh','gioiTinh','loaiGiayTo','soGiayTo','diaChi')}}
    for i,t in enumerate(x.get('thua') or [], 1):
        yield {'dong':f'Thửa {i}', **{k:t.get(k,'') for k in ('soTo','soThua','dienTich','mdsd','nguonGoc','thoiHan','diaChi')}}
def write(items, out):
    wb = Workbook(); ws = wb.active; ws.title = 'DuLieu'
    ws.append([c[1] for c in COLS])
    for c in ws[1]:
        c.font = Font(name='Arial', bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor='1F4E78'); c.alignment = Alignment(wrap_text=True)
    for x in items:
        for r in rows_of(x):
            r['tb'] = str(x['tb'])
            ws.append([str(r.get(k,'') if r.get(k) is not None else '') for k,_ in COLS])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.number_format = '@'; c.font = Font(name='Arial')
    W = {'TB':7,'Dòng':10,'Họ tên':24,'Ngày sinh':12,'Năm sinh':9,'Giới tính':8,'Loại giấy tờ':18,'Số giấy tờ':15,'Số tờ':7,'Số thửa':8,
         'Diện tích':10,'MĐSD':10,'Nguồn gốc':28,'Thời hạn':12,'Địa chỉ':34,'Số biên nhận':24,'Địa chỉ tài sản':30,'Giấy tờ':30,'Ghi chú':30}
    for i,(k,lab) in enumerate(COLS,1): ws.column_dimensions[ws.cell(1,i).column_letter].width = W.get(lab,12)
    ws.freeze_panes = 'C2'
    wb.save(out)
if __name__ == '__main__':
    items = []
    for f in sys.argv[1:-1]: items += json.load(open(f, encoding='utf-8'))
    write(items, sys.argv[-1]); print(len(items), 'TB ->', sys.argv[-1])
