"""Dựng cây dữ liệu GIẢ đủ một địa bàn (và vài địa bàn phụ) cho bộ so — mọi tên, số, mã đều bịa. dung(gốc) tạo gốc/data/…

  tinh_gia/xa_thu        địa bàn chính: thon.json (tờ chung, thôn cũ tách), dia_ban.json (quy đổi tờ theo xã cũ, Biểu 1), file TDP nhiều dạng
                         tiêu đề, phiên Bước 1, sổ theo dõi, sáu phiên OCR (kể cả phiên hỏng), hai phiên đơn, nhật ký quy chủ, đơn đã lưu
  tinh_gia/phuong_thu    bảng quy đổi kiểu "mac_dinh", không khai mã xã (tra bảng phường), thôn khai bằng sheet báo cáo
  bac_ninh/cam_ly        chỉ dữ liệu giả: bảng quy đổi / địa chỉ lấy từ mã nguồn (không có dia_ban.json)
  tinh_gia/trong         chưa có gì ngoài dau_vao/

Các hàm con (file_tdp, file_phan_loai, phien_ocr, so_theo_doi…) dùng lại được trong ca_buoc.py."""

import importlib
import json
import os
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Border, Side

GOC = Path(__file__).resolve().parents[2]
for _p in (GOC / 'scripts', GOC / 'ui'):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

XA, PHUONG, CAM_LY, TRONG = 'tinh_gia/xa_thu', 'tinh_gia/phuong_thu', 'bac_ninh/cam_ly', 'tinh_gia/trong'
MOC = datetime(2026, 11, 20, 8, 0).timestamp()                  # giờ sửa của mọi file đầu vào (nơi nào so mtime vẫn tất định)


def nfd(s):
    return unicodedata.normalize('NFD', s)


def ghi_json(p, d, **kw):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, **({'indent': 1} | kw)), encoding='utf-8')
    return p


def luu(wb, p):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)
    return p


# ---------------------------------------------------------------- Excel TDP (đầu vào Bước 1)
COT_TDP = ['Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Tên chủ',
           'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất']


def thua(to, so, to3='', so3='', bddc='', ten=None, dc='Thôn An Phú', dt=100, ma='ONT', x2='Xã Thử', x3='Xã Đồng Cũ'):
    return [x2, x3, to, so, to3, so3, bddc, ten, dc, dt, ma]


def file_tdp(p, dong, *, cot=COT_TDP, dong_ten=2, tren=None, phu_tren=(), them=(), o_rieng=None):
    """Sheet đầu: dòng tên cột ở `dong_ten`, dòng ngay trên là tiêu đề nhóm (`tren` {cột: chữ}); phu_tren: chữ các dòng trên nữa; them:
    [(tên sheet, [[ô…]…])]; o_rieng {tọa độ: giá trị}."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Danh sách'
    for i, chu in enumerate(phu_tren, 1):
        ws.cell(i, 1).value = chu
    for c, chu in (tren or {}).items():
        ws.cell(dong_ten - 1, c).value = chu
    for c, chu in enumerate(cot, 1):
        ws.cell(dong_ten, c).value = chu
    for r, d in enumerate(dong, dong_ten + 1):
        for c, v in enumerate(d, 1):
            if v is not None:
                ws.cell(r, c).value = v
    for o, v in (o_rieng or {}).items():
        ws[o] = v
    for ten, hang in them:
        w = wb.create_sheet(ten)
        for h in hang:
            w.append(h)
    return luu(wb, p)


def excel_dau_vao(d):
    """dau_vao/excel của địa bàn chính."""
    # bản mới: hai dòng tiêu đề phía trên, tên cột ở dòng 4 (gõ dấu tổ hợp, khoảng trắng cứng, xuống dòng), 'Đã thu hồi' / STT chỉ ở dòng nhóm,
    # cột phụ phải bỏ, ô chỉ có định dạng tới dòng 400
    cot = [None, *COT_TDP]
    cot[cot.index('Diện tích')] = nfd('Diện  tích')
    cot[cot.index('Địa chỉ thửa đất chi tiết')] = 'Địa chỉ thửa đất\nchi tiết'
    cot += ['Ghi chú', 'Ghi chú', None, None, 'Tổng cộng', 'Loại đất pkhai', 123.5]
    dong = [
        thua(101, 1, 1, 1, 'NGUYỄN VĂN GIẢ', None, dt=100.5, ma='ONT'),
        thua('101', '002', '1', '2', 'TRẦN THỊ BỊA', 'TRẦN THỊ BỊA SỬA', dt='250', ma='LUC'),
        thua(101.0, ' 3 ', 1, 3, None, None, ma='ODT+CLN', dt=300),
        thua('0101', '4.0', 1, 4, ' ', nfd('LÊ VĂN ĐẶT'), ma='ODT(100)+CLN(227.3)', dt=327.3),
        thua(101, 1, 1, 1, 'NGUYỄN VĂN GIẢ', None, dt=100.5, ma='ONT'),                       # trùng hoàn toàn
        thua(101, 2, 1, 2, 'TÊN KHÁC', None, dt=251, ma='CLN'),                                  # trùng, khác biệt
        thua(None, 5, None, None, 'THIẾU TỜ', None),
        thua(101, '', 1, '', 'THIẾU THỬA', None),
        thua('A1', '12a', 'B', '7b', 'TỜ CHỮ', None, ma='ont'),
        thua('-5.0', 6, '', '', 'SỐ ÂM', None, ma='XYZ'),
        thua(102, 7, 1, 7, 'UBND xã Thử', None, ma='DGT'),
        thua(102, 8, 1, 8, 'Ubnd phường', 'NGƯỜI DÂN KHAI', ma='BHK'),                           # Tên chủ thắng UBND
        thua(102, 9, 1, 9, 'NGƯỜI A', 'đất UBND quản lý', ma='RSN'),
        thua(102, 10, 1, 10, 'THU HỒI SỐ', None), thua(102, 11, 1, 11, 'THU HỒI CHỮ', None), thua(102, 12, 1, 12, 'CỜ LẠ', None),
        thua(102, 13, 1, 13, 'KHÔNG MÃ ĐẤT', None, ma=None), thua(102, 14, 1, 14, 'MÃ TRỐNG', None, ma='  '),
        thua(103, 15, 2, 15, 'ĐÃ XỬ LÝ', None), thua(103, 16, 2, 16, '', None, ma='NTS', dt=0),
        thua(103, 17, 2, 17, nfd('PHẠM VĂN SẮC'), None, dc='Xứ đồng rất dài ' * 20, ma='SKC'),
        thua(104, 18, 3, 18, 'CHỦ BĐĐC', None, ma='LUC/CLN'), thua(104, 19, 3, 19, '#N/A', None, ma='CLN;LUK'),
    ]
    co = {13: 1, 14: ' 1 ', 15: 'x'}
    dong = [[i + 1, *r, f'ghi {i}', None, None, co.get(i), None, 'ONT', i] for i, r in enumerate(dong)]
    wb_p = file_tdp(d / 'TDP An Phú_1.xlsx', dong, cot=cot, dong_ten=4, tren={1: 'STT', 4: 'Thửa đất 2 cấp', 16: 'Đã thu hồi'},
                    phu_tren=['BIỂU TỔNG HỢP THỬA ĐẤT'])
    wb = openpyxl.load_workbook(wb_p)
    ws = wb.active
    ws['O30'] = 'ngoài'                       # cột O không tên ở cả hai dòng → "Cột O", có giá trị
    for r in range(60, 400):
        ws.cell(r, 2).border = Border(left=Side(style='thin'))
    ws.cell(40, 3).value = '   '
    luu(wb, wb_p)
    # bản cũ: không có Tên chủ, cờ thu hồi ở sheet con (một cờ không có trong sheet chính)
    cu = [c for c in COT_TDP if c != 'Tên chủ']
    bo = COT_TDP.index('Tên chủ')
    file_tdp(d / 'Thôn Bình An (1).xlsx',
             [[v for i, v in enumerate(r) if i != bo] for r in (
                 thua(101, 1, 1, 1, 'NGUYỄN VĂN GIẢ', dt=100.5), thua(101, 3, 1, 3, 'CHỦ MỚI', dt=301, ma='ONT'),
                 thua(104, 20, 4, 1, 'THÔN BÌNH AN', ma='LUA'), thua(104, 20, 4, 1, 'TRÙNG TRONG FILE CŨ', ma='LUA'),
                 thua(104, 21, 4, 2, 'BỊ THU HỒI', ma='LUA'), thua('', '', '', '', 'KHÔNG KHÓA'), thua(105, 22, 5, 3, None, ma='CLN', dt=12.25))],
             cot=cu, tren={1: 'Tên đơn vị hành chính cấp xã', 3: 'Thửa đất 2 cấp', 5: 'Thửa đất 3 cấp'},
             them=[('Thu hồi', [['', ''], ['Số tờ bản đồ', 'Số thứ tự thửa đất', 'Đã thu hồi'], [104, 21, 1], [999, 1, '1'], [101, 3, 0]]),
                   ('Ghi chép', [['a', 'b'], ['x', 'y']])])
    # một cặp tờ / thửa, không đâu có cột thu hồi
    c1 = [c for i, c in enumerate(COT_TDP) if i not in (4, 5)]
    file_tdp(d / 'Khu phố 12.xlsx', [[v for i, v in enumerate(r) if i not in (4, 5)] for r in (
        thua(201, 1, bddc='MỘT', ma='ONT'), thua(201, 2, bddc='', ma='LUC'), thua(201, 3, bddc='UBND', ma='DGT'))], cot=c1)
    file_tdp(d / '1.xlsx', [thua(1, 1)])
    file_tdp(d / 'TDP Thiếu cột.xlsx', [[1, 2]], cot=['Xã 2 cấp', 'Số tờ bản đồ'])
    file_tdp(d / 'TDP Rỗng.xlsx', [])
    file_tdp(d / 'TDP Công thức.xlsx', [thua(301, 1, 1, 1, 'CÔNG THỨC', dt='=50*2'), thua(301, 2, 1, 2, 'HAI', dt=20)])
    _fods(d / 'TDP Cẩm Giả.fods', [COT_TDP, thua(302, 1, 1, 1, 'TỪ FODS', 'X', dt=10.5), thua(302, 2, 1, 2, '', '', dt=20, ma='LUC')])
    (d / 'TDP Hỏng.xlsx').write_bytes(b'khong phai xlsx')
    # đã xử lý: mẫu hiện hành (tiêu đề dòng 2, dòng 4 số thứ tự cột) và sheet tên khác gõ dấu tổ hợp
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'BIEU 01'
    _bieu_01(ws, [('AA 1', 103, 15, 'Thôn A'), ('AA 2', '0103', '15.0', 'Thôn B'), ('UBND xã', 104, 18, None), (None, None, None, None)])
    w2 = wb.create_sheet(nfd('Biểu  cũ'))
    w2.append(['STT', 'Số hiệu tờ trên bản đồ địa chính', 'Số thứ tự thửa trên bản đồ địa chính', 'Địa chỉ thửa đất'])
    w2.append([1, 101, 4, nfd('Xứ Đồng Đặt')])
    w2.append(['x', 2, 1, 'thửa 1 tờ 2 (không phải dòng số thứ tự cột)'])
    wb.create_sheet('Thiếu').append(['Số hiệu tờ trên bản đồ địa chính', 'x'])
    luu(wb, d / 'Da xu ly.xlsx')


def _bieu_01(ws, dong):
    """Bố cục BIEU 01 hiện hành: tiêu đề dòng 1–2, dòng 4 số thứ tự cột, dữ liệu từ dòng 5; dong = [(mã, V, W, địa chỉ[, chủ])]."""
    ws['A1'] = 'Số TT'
    for o, v in (('C2', 'Số phát hành GCN'), ('H2', 'Họ và tên chủ sử dụng/ Họ tên người đại diện tổ chức'),
                 ('V2', 'Số hiệu tờ trên bản đồ địa chính'), ('W2', 'Số thứ tự thửa trên bản đồ địa chính'), ('X2', 'Địa chỉ thửa đất')):
        ws[o] = v
    for c in range(2, 25):
        ws.cell(4, c).value = c - 1
    for r, (ma, v, w, dc, *chu) in enumerate(dong, 5):
        ws[f'C{r}'], ws[f'V{r}'], ws[f'W{r}'], ws[f'X{r}'] = ma, v, w, dc
        ws[f'H{r}'] = chu[0] if chu else None
    r = 5 + len(dong)
    ws[f'C{r}'], ws[f'V{r}'], ws[f'W{r}'] = 'Số phát hành GCN', 'Số hiệu tờ trên bản đồ địa chính', 'x'      # tiêu đề lặp cuối file


def _fods(p, hang):
    """Bảng tính OpenDocument dạng XML phẳng (LibreOffice chuyển được, không cần file nhị phân)."""
    from xml.sax.saxutils import escape

    def o(v):
        if v in (None, ''):
            return '<table:table-cell/>'
        if isinstance(v, (int, float)):
            return f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
        return f'<table:table-cell office:value-type="string"><text:p>{escape(str(v))}</text:p></table:table-cell>'
    than = ''.join('<table:table-row>' + ''.join(map(o, h)) + '</table:table-row>' for h in [['Nhóm'], *hang])
    ns = 'urn:oasis:names:tc:opendocument:xmlns:'
    p.write_text(f'<?xml version="1.0" encoding="UTF-8"?><office:document xmlns:office="{ns}office:1.0" xmlns:table="{ns}table:1.0" '
                 f'xmlns:text="{ns}text:1.0" office:version="1.2" office:mimetype="application/vnd.oasis.opendocument.spreadsheet">'
                 f'<office:body><office:spreadsheet><table:table table:name="S1">{than}</table:table></office:spreadsheet></office:body>'
                 '</office:document>', encoding='utf-8')


# ---------------------------------------------------------------- kết quả Bước 1 có sẵn
COT_PL = ['STT', 'Mã tờ-thửa', 'TDP', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)',
          'Số thứ tự thửa đất (3 cấp)', 'Thông tin chủ', 'Tên chủ', 'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất',
          'Ghi chú', 'Nguồn']
SHEET_B1 = ('TỔNG HỢP', 'Đất ở - Có chủ', 'Đất ở - Chưa có chủ', 'NN - Có chủ', 'NN - Chưa có chủ', 'Đất UBND', 'Đất khác')


def pl(ma, tdp='An Phú', chu=None, ten=None, dt=100, loai='ONT', to3='', so3='', x3='Xã Đồng Cũ', dc='Thôn An Phú', gc=None):
    to, _, so = ma.partition('_')
    return [None, ma, tdp, 'Xã Thử', x3, int(to) if to.isdigit() else to, int(so) if so.isdigit() else so, to3, so3, chu, ten, dc, dt, loai,
            'Đất ở tại nông thôn' if loai == 'ONT' else None, gc, 'nguon.xlsx']


PHAN_LOAI = {
    'Đất ở - Có chủ': [pl('101_1', chu='NGUYỄN VĂN GIẢ', dt=100.5, to3=1, so3=1), pl('101_2', chu='TRẦN THỊ BỊA', to3=1, so3=2),
                       pl('101_4', chu='LÊ VĂN ĐẶT', to3=1, so3=4), pl('103_5', chu='HOÀNG VĂN TỜ CHUNG', to3=2, so3=5),
                       pl('103_5', chu='TRÙNG SHEET', to3=2)],
    'Đất ở - Chưa có chủ': [pl('101_3', chu='vắng chủ', to3=1, so3=3), pl('101_6', ten='ĐÃ QUY CHỦ', dt=66, to3=2),
                            pl('104_9', tdp='Bình An', chu='#N/A', to3='4', so3='9'), pl('', chu='THIẾU MÃ')],
    'NN - Có chủ': [pl('102_7', chu='NGUYỄN VĂN GIẢ', loai='LUC', dt=1182.1, to3=1, so3=7), pl('105_10', tdp='Cầu Đá', chu='CẦU ĐÁ', loai='CLN',
                    to3=3, x3='Xã Sông Cũ'), pl('999_1', chu='CHƯA GÁN', loai='LUC'), pl('A1_12a', chu='TỜ CHỮ', loai='LUC')],
    'NN - Chưa có chủ': [pl('102_8', loai='BHK', to3=1, so3=8), pl('998_2', loai='LUK', to3='x'), pl('997_3', loai='LUK')],
    'Đất UBND': [pl('102_20', chu='UBND xã Thử', loai='DGT', to3=1), pl('106_21', chu='UBND xã', ten='DÂN NHẬN', loai='NTS', to3=9),
                 pl('104_30', tdp='Bình An', loai='DGT')],
    'Đất khác': [pl('103_22', chu='', loai='SKC', to3=2), pl('104_23', chu='CÓ TÊN', loai='TMD', to3=4)],
}


def file_phan_loai(p, theo_sheet, cot=COT_PL, sheets=SHEET_B1, them=True):
    """PHAN_LOAI_DAT.xlsx như Bước 1 ghi (dòng 1 nhóm cột, dòng 2 tên cột) + sheet người dùng thêm, sheet ẩn, dòng trống xen giữa."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    vt = [COT_PL.index(c) for c in cot]
    tong = [r for s in ('Đất ở - Có chủ', 'Đất ở - Chưa có chủ', 'NN - Có chủ', 'NN - Chưa có chủ', 'Đất khác') for r in theo_sheet.get(s, [])]
    for ten in sheets:
        ws = wb.create_sheet(ten)
        ws.append([None, 'Tên đơn vị hành chính cấp xã'])
        ws.append([*cot, None])
        for i, r in enumerate(tong if ten == 'TỔNG HỢP' else theo_sheet.get(ten, []), 1):
            d = [r[j] for j in vt]
            d[0] = i
            ws.append(d)
            if i == 2:
                ws.append([])
        ws.row_dimensions[1].height = 40
    if them:
        ws = wb.create_sheet('Cần rà soát')
        ws.append([])
        ws.append([*cot, 'Lý do'])
        ws.append([1, '101_3', *[None] * (len(cot) - 2), 'Trống mã loại đất'])
        wb.create_sheet('Khác biệt trùng khóa').append(['Mã tờ-thửa', 'Khác biệt'])
        wb.create_sheet('Của người dùng').append(['ghi gì cũng được'])
        an = wb.create_sheet('_DANH_MUC')
        an.append(['Số tờ bản đồ'])
        an.append(['Số tờ bản đồ'])
        an.sheet_state = 'hidden'
    return luu(wb, p)


def phien_b1(db, ma, theo_sheet=None, tdp='An Phú', luc='2026-11-18T09:00:00', log=True, **kw):
    d = db / 'dot' / ma / 'phan_loai'
    file_phan_loai(d / 'PHAN_LOAI_DAT.xlsx', PHAN_LOAI if theo_sheet is None else theo_sheet, **kw)
    if log:
        ghi_json(d / 'phan_loai.json', {'run_id': ma, 'tdp': tdp, 'thoi_gian': luc, 'doc_file': [{'file': 'TDP Suy Ra_1.xlsx'}]})
    return d


# ---------------------------------------------------------------- phiên OCR
def r_gcn(ma, n=1, **kw):
    """Dòng người–thửa như Bước 4 ghi vào JSON hồ sơ."""
    from ocr import review
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update(C=ma, D=date(2010, 5, 20), E='CH 00012', H='NGUYỄN VĂN GIẢ', I='001080000001', J=date(1980, 2, 2), K='Nam',
             L='Thôn An Phú, xã Thử', M='Cá nhân', N='Cá nhân', T='1', U='1', X='Địa chỉ thửa đất: Thôn An Phú, xã Đồng Cũ', Z='ONT', AA=100.5,
             AB='', AY='Loại 1', _thoi_han='Lâu dài')
    r.update(_id=f'{ma}#{n}', _ma_ho_so=ma, _file_gcn=f'{ma}-GCN.pdf', _file_gt=f'{ma}-GT.pdf', _rel='Chủ trên GCN', _so_trang='2 / 2',
             _phan_loai='Đủ C, D, I, J', _issues=['Ngày cấp viết tay'], _fields_src={'D': {'conf': 55}})
    r.update(kw)
    return r


def r_don(ma, n=1, to='101', so='7', **kw):
    from ocr import don_dkdd
    r = r_gcn(ma, n, C=ma, D='', E='', T=to, U=so, V='', W='', AY=don_dkdd.THAT_CLASSIFICATION, X='Thôn An Phú, xã Thử', Z='LUC', AA=250.0,
              _loai_ho_so='DDK', _thoi_han='', _thoi_diem='1993', _rel=don_dkdd.REL_MATCH, _phan_loai='Đủ C, I, J, T, U', _issues=[])
    r.update(kw)
    return r


def phien_ocr(db, ma, rows, *, don_vi=None, loai=None, sua=None, them_bang=(), bo_bang=(), id_dau=None, files=None, ten_bang=None,
              khong_json=(), bo_qua=()):
    """Phiên Bước 4: JSON hồ sơ, manifest.json, tong_ket.json, bảng rà soát. sua {ID: {tiêu đề cột hoặc chữ cột: giá trị}} sửa ô của bảng;
    them_bang: dòng chỉ có trong bảng (như người kiểm chép / thêm tay); files: mục manifest thêm; khong_json: mã không có JSON."""
    from ocr import ingest, review
    d = db / 'dot' / ma
    theo = {}
    for r in rows:
        theo.setdefault(r['_ma_ho_so'], []).append(r)
    for m, ds in theo.items():
        if m in khong_json:
            continue
        hs = {'ma_ho_so': m, 'documents': [], 'rows': ds, 'issues': []}
        if id_dau and m in id_dau:
            hs['id_dau'] = id_dau[m]
        td = ingest.result_dossier_folder(d, m)
        ghi_json(td / f'{ingest.safe_stem(m)}.json', hs, default=str)
        for dd in ('GCN', 'GT'):
            (td / f'{m}-{dd}.pdf').write_bytes(b'%PDF-1.4 gia ' + f'{m}-{dd}'.encode())
    mf = {'files': [{'ten_file': f'{m}-{x}.pdf', 'ma_ho_so': m, 'loai': x, 'trang_thai': 'ok', 'so_trang': 1,
                     'duong_dan': f'{ingest.dossier_folder_name(m)}\\{m}-{x}.pdf'} for m in theo for x in ('GCN', 'GT')]
          + list(files or []) + [{'ten_file': t, 'ma_ho_so': m, 'loai': lo, 'trang_thai': 'bo_qua', 'ly_do': ly} for t, m, lo, ly in bo_qua]}
    if don_vi:
        mf['don_vi'] = don_vi
    if loai:
        mf['loai'] = loai
    ghi_json(d / 'manifest.json', mf)
    ghi_json(d / 'tong_ket.json', {'batch_id': ma, 'don_vi': don_vi or '', 'ho_so': len(theo), 'pdf_hop_le': 2 * len(theo), 'pdf_bo_qua': len(bo_qua),
                                   'pdf_loi': 0, 'du_CDIJ': 1.5, 'co': True})
    bang = d / (ten_bang or (f'{"Đơn ĐKĐĐ" if ma.startswith("ddk_") else "Rà soát"} {don_vi}.xlsx' if don_vi else 'ra_soat.xlsx'))
    bang_rows = [r for r in rows if r['_id'] not in bo_bang] + list(them_bang)
    review.write_review(bang, bang_rows, mf['files'][-1:], {m: (1, 1) for m in theo})
    sua_bang(bang, sua or {})
    return d


def sua_bang(p, sua, mac_dinh='Đã kiểm'):
    """Đặt trạng thái mặc định cho mọi dòng rồi sửa ô theo ID dòng (ID trùng: sửa theo '<ID>@<lần>'; khóa '*' = cả dòng)."""
    from ocr import review
    wb = openpyxl.load_workbook(p)
    ws = wb[review.SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    cot = dict(hm) | {t.split(' · ')[0]: i for t, i in hm.items() if t and ' · ' in t}
    cot |= {'tt': hm['Trạng thái rà soát'], 'gc': hm['Ghi chú người kiểm']}
    lan = {}
    for r in range(2, ws.max_row + 1):
        i = ws.cell(r, hm['ID dòng']).value
        lan[i] = lan.get(i, 0) + 1
        ws.cell(r, cot['tt']).value = mac_dinh
        for k, v in (sua.get(i if lan[i] == 1 else f'{i}@{lan[i]}') or {}).items():
            for c in range(1, ws.max_column + 1) if k == '*' else (cot[k],):       # '*': xóa trắng cả dòng
                ws.cell(r, c).value = v
    luu(wb, p)


DON = 'CHUACOGIAY_01234_{}_{}'
CCCD2 = '001080000002'


def phien_binh_an(db):
    """Bảng tên cũ ra_soat.xlsx, đủ loại chưa đạt, có bảng tạo sau."""
    from ocr import review
    binh = [r_gcn('BB 200001', T='3', U='9', V='104', W='9', D='2026-13-45'), r_gcn('BB 200002', T='4', U='1', H='CHƯA KIỂM'), r_gcn('BB 200003', J='1965', H='CHỈ NĂM SINH'),
            r_gcn('BB 200004', D='', I='', H='THIẾU D I'), r_gcn('BB 200005', H='TRẠNG THÁI LẠ'), r_gcn('BB 200006', J='không rõ', H='J TỰ DO', D='31/02/2020'),
            r_gcn('BB 200007', 1, H='NGƯỜI MỘT'), r_gcn('BB 200007', 2, H='NGƯỜI HAI')]
    phien_ocr(db, 'ocr_binh_an', binh, don_vi='Bình An', ten_bang='ra_soat.xlsx',
              sua={'BB 200002#1': {'tt': 'Chưa kiểm'}, 'BB 200003#1': {'J': 1965}, 'BB 200004#1': {'tt': None}, 'BB 200005#1': {'tt': 'Xong'},
                   'BB 200006#1': {'J': 'không rõ', 'AA': 'abc'}, 'BB 200007#2': {'tt': 'Chưa kiểm'}})
    p = db / 'dot' / 'ocr_binh_an' / 'ra_soat.xlsx'          # bảng tạo trước 05/11/2026: chưa có cột AZ
    wb = openpyxl.load_workbook(p)
    ws = wb[review.SHEET]
    ws.delete_cols(next(c.column for c in ws[1] if str(c.value).startswith('AZ ·')))
    luu(wb, p)
    for g in ('20261101_080000', '20261102_080000', '20261103_080000', '20261104_080000'):
        review.write_review(db / 'dot' / 'ocr_binh_an' / f'ra_soat_moi_{g}.xlsx', binh[:1], [], {})


def cac_phien(db):
    """Phiên OCR của địa bàn chính."""
    an_phu = [
        r_gcn('AA 100001'),                                                                      # khớp sổ 101_1
        r_gcn('AA 100002', 1, U='2', H='TRẦN THỊ BỊA', I='001080000003', K='Nữ', _file_gt=''), r_gcn('AA 100002', 2, U='2', H='LÊ VĂN CHỒNG', I='001080000004'),
        r_gcn('AA 100002', 3, U='3', H='TRẦN THỊ BỊA', I='001080000003'), r_gcn('AA 100002', 4, U='3', H='LÊ VĂN CHỒNG', I='001080000004'),
        r_gcn('AA 100003', V='101', W='4', H='LÊ VĂN ĐẶT'),                                      # sổ đã có mã khác
        r_gcn('AA 100004', V='0101', W='6.0', H='KHÔNG ÁP DỤNG'),                                # sổ "Không áp dụng"
        r_gcn('AA 100005', T='', U='', V='102', W='7', H='CHỦ KHÁC SỔ', AA=1200.0, Z='LUC'),     # chủ, diện tích khác sổ
        r_gcn('AA 100006', T='9', U='99', H='NGUYỄN VĂN GIẢ', Z='CLN', D=date(2005, 1, 1)),      # không có trong sổ → HỒ SƠ OCR
        r_gcn('AA 100007', T='9', U='98', X='Thôn Xa, xã Nơi Khác', H='NGOÀI XÃ'),               # V trống kèm lý do
        r_gcn('AA 100008', U='5', H='ĐÃ LÀM'),                                                   # có trong Biểu 1
        r_gcn('AA 100009', V='102', W='8', H='TRÙNG THỬA BIỂU 1'), r_gcn('AA 100010', V='104', W='23', H='TRÙNG THỬA UBND'),
        r_gcn('AA 100011', I='Chết', T='2', U='11', X='', Z='ONT', AA='', AF='12,5', AE='LUK', AB='Nguồn gốc ghi nguyên văn GCN', H='NGƯỜI ĐÃ MẤT'),
        r_gcn('AA 100012', T='2', U='12', H='BỊ LOẠI'),
        r_gcn('AA 100013', T='2', U='13', E='=1+1', H='TRẦN\x0bTHỊ ĐIỀU KHIỂN', L='=HYPERLINK("x")', AJ='NTS', AK=5.25, AL='x'),
        r_gcn('AA 100015', 3, T='2', U='15', H='OCR LẠI'),
        r_gcn('AA 100016', T='1', U='1', H='THỬA ĐÃ GẮN HỒ SƠ TRƯỚC'),
        r_gcn('AA 100017', T='2', U='17', I='123456789', AZ='123456789', H='CHỈ CÓ CMND'),
        r_gcn('AA 100018', T='30', U='1', X='Thôn An Phú', H='KHÔNG RÕ XÃ CŨ', D=datetime(2011, 2, 3)),
        r_gcn('AA 100019', T='3', U='3', X='Thôn Vũ, xã Sông Cũ', H='SÔNG CŨ', _thoi_han='', _issues=[], _so_trang=''),
    ]
    hai = [r_gcn('AA 100001', 1, _id='', U='77', H='NGƯỜI THÊM TAY', E='', K='', L='', AB=''), r_gcn('', 1, _id='', H='KHÔNG MÃ HỒ SƠ'),
           r_gcn('AA 100019', 1, H='CHÉP DÒNG QUÊN XÓA ID'), r_gcn('AA 100099', 1, T='2', U='19', H='MẤT JSON'),
           r_gcn('AA 100015', 1, T='2', U='15', H='DÒNG LẦN TRƯỚC'), r_gcn(DON.format(101, 60), 1, _id='tay#1', V='', W='', T='101', U='60', H='ĐƠN THÊM TAY')]
    phien_ocr(db, 'ocr_an_phu', an_phu, don_vi='An Phú', them_bang=hai, id_dau={'AA 100015': 3},
              sua={'AA 100001#1': {'AA': 100.6, 'E': 'CH 00013', 'gc': 'sửa diện tích'}, 'AA 100012#1': {'tt': 'Loại bỏ', 'gc': 'trang trắng'},
                   'AA 100013#1': {'J': '03/02/1981', 'D': datetime(2012, 12, 12), 'H': nfd('TRẦN THỊ ĐIỀU KHIỂN')},
                   'AA 100006#1': {'tt': nfd('Đã kiểm'), 'L': nfd('Thôn An Phú, xã Thử')}, 'AA 100018#1': {'T': 30.0, 'V': None, 'C': 'AA 100018.0'}},
              bo_bang=('AA 100016#9',), bo_qua=[('rac.txt', '', '', 'không phải PDF'), ('AA 9-GCN.pdf', 'AA 9', 'GCN', 'trùng nội dung')],
              files=[{'ten_file': 'khac.pdf', 'ma_ho_so': 'AA 100001', 'loai': 'GCN', 'trang_thai': 'ok', 'duong_dan': 'AA 100001\\khac.pdf'},
                     {'ten_file': 'mat.pdf', 'ma_ho_so': 'AA 100002', 'loai': 'GT', 'trang_thai': 'ok', 'duong_dan': 'AA 100002/mat.pdf'},
                     {'ten_file': 'AA 100001-GCN.pdf', 'ma_ho_so': nfd('AA 100001'), 'loai': 'GCN', 'trang_thai': 'ok', 'duong_dan': 'AA 100001\\AA 100001-GCN.pdf'},
                     {'ten_file': 'khac.pdf', 'ma_ho_so': 'AA 100003', 'loai': 'GCN', 'trang_thai': 'ok', 'duong_dan': 'phu\\khac.pdf'},
                     {'ten_file': 'x', 'ma_ho_so': 'AA 100003', 'loai': 'XX', 'trang_thai': 'ok', 'duong_dan': ''},
                     {'ten_file': 'AA 100003-GCN.pdf', 'ma_ho_so': 'AA 100003', 'loai': 'GCN', 'trang_thai': 'ok', 'duong_dan': 'phu2\\AA 100003-GCN.pdf'}])
    (db / 'dot' / 'ocr_an_phu' / 'ho_so' / 'AA 100004' / 'AA 100004-GT.pdf').unlink()
    for f, nd in (('AA 100001/khac.pdf', b'1'), ('phu/khac.pdf', b'2'), ('phu2/AA 100003-GCN.pdf', b'3')):
        p = db / 'dot' / 'ocr_an_phu' / 'ho_so' / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(nd)
    phien_binh_an(db)
    phien_ocr(db, 'ocr_cau_da', [r_gcn('CC 300001', H='LOẠI HẾT')], don_vi='Cầu Đá', sua={'CC 300001#1': {'tt': 'Loại bỏ'}})
    # đơn ĐKĐĐ
    don = [r_don(DON.format(101, 7), so='7', H='ĐƠN MỘT'), r_don(DON.format(101, 8), 1, so='8', Z='', H='ĐƠN NHIỀU'),
           r_don(DON.format(101, 8), 2, so='9', Z='LUC', H='ĐƠN NHIỀU', _thoi_han='15/10/2063'), r_don(DON.format(101, 1), so='1', Z='ONT', H='ĐẤT Ở', I='Chết', AA=80.0),
           r_don(DON.format(999, 5), to='999', so='5', Z='', H='KHÔNG BIẾT LOẠI ĐẤT', J=date(1970, 1, 1)),
           r_don(DON.format(60, 31), to='1', so='3', V='101', W='3', H='TỜ XÃ CŨ'), r_don(DON.format('12a', 4), to='12a', so='4', H='TỜ CHỮ'), r_don('DDK_CHUA_RO_thu muc a', to='', so='', C='', H='CHƯA RÕ', _phan_loai='Thiếu C, T, U')]
    phien_ocr(db, 'ddk_an_phu', don, don_vi='An Phú', loai='DDK', sua={'DDK_CHUA_RO_thu muc a#1': {'tt': 'Loại bỏ'}},
              files=[{'ten_file': 'x GT.pdf', 'ma_ho_so': DON.format(101, 7), 'loai': 'GT', 'trang_thai': 'ok', 'duong_dan': f'{DON.format(101, 7)}\\mat GT.pdf'}])
    for p in (db / 'dot' / 'ddk_an_phu' / 'ho_so' / DON.format(101, 1)).glob('*.pdf'):
        p.unlink()                                                          # file đơn trong manifest đã mất
    phien_ocr(db, 'ddk_binh_an', [r_don(DON.format(104, 40), to='104', so='40', H='ĐƠN BÌNH AN')], don_vi='Bình An', loai='DDK')
    # phiên không theo thôn + JSON phẳng kiểu cũ + JSON thiếu '_id'
    d = phien_ocr(db, 'mau_cu', [r_gcn('DD 400001'), r_gcn('AA 100001', H='CÙNG HỒ SƠ PHIÊN KHÁC')])
    for p in list((d / 'ho_so').glob('*/*.json')):
        hs = json.loads(p.read_text(encoding='utf-8'))
        for r in hs['rows']:
            r.pop('_id')
        ghi_json(d / 'ho_so' / p.name, hs)
        p.unlink()
    (db / 'dot' / 'ghi chú của tôi.txt').write_text('x', encoding='utf-8')


def phien_hong(db):
    """Phiên hỏng: mỗi phiên một kiểu."""
    for ma in ('loi_tong_ket', 'loi_manifest', 'loi_bang', 'loi_bang_hong', 'loi_sheet', 'loi_cot'):
        phien_ocr(db, ma, [r_gcn('EE 500001')], don_vi='Đông Hải')
    d = db / 'dot'
    (d / 'loi_tong_ket' / 'tong_ket.json').write_text('{"ho_so": 1', encoding='utf-8')
    (d / 'loi_manifest' / 'manifest.json').unlink()
    (d / 'loi_bang' / 'Rà soát Đông Hải.xlsx').unlink()
    (d / 'loi_bang_hong' / 'Rà soát Đông Hải.xlsx').write_bytes(b'PK khong phai')
    for ma, f in (('loi_sheet', lambda ws: setattr(ws, 'title', 'Khác')), ('loi_cot', lambda ws: setattr(ws['C1'], 'value', 'Trạng thái'))):
        p = d / ma / 'Rà soát Đông Hải.xlsx'
        wb = openpyxl.load_workbook(p)
        f(wb['Rà soát'])
        luu(wb, p)


# ---------------------------------------------------------------- sổ theo dõi
def so_theo_doi(db, dong=None, ocr=True, ten='THEO_DOI_GCN.xlsx'):
    """Sổ cấu trúc hiện hành, có số liệu nhập tay và sheet HỒ SƠ OCR."""
    import pandas as pd
    T = importlib.import_module('2_gcn_tracker')
    mac = {'STT': None, 'Xã 2 cấp': 'Xã Thử', 'Xã 3 cấp': 'Xã Đồng Cũ', 'Loại đất': 'Đất ở', 'Mã loại đất': 'ONT', 'Diện tích': '100', 'Sheet nguồn': 'Đất ở - Có chủ',
           **T.DEFAULTS}

    def d(ma, **kw):
        to, _, so = ma.partition('_')
        return {**mac, 'Mã tờ-thửa': ma, 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': so, **{k.replace('__', ' '): v for k, v in kw.items()}}
    if dong is None:
        dong = [d('101_1', **{'Thông tin chủ': 'NGUYỄN VĂN GIẢ', 'Diện tích': '100.5', 'Ghi chú': 'ghi tay', 'Số tờ bản đồ (3 cấp)': '1'}),
                d('101_2', **{'Thông tin chủ': nfd('TRẦN THỊ BỊA'), 'Xác minh chủ': 'Đã xác minh', 'Chủ sử dụng xác minh': 'TRẦN THỊ BỊA'}),
                d('101_4', **{'Thông tin chủ': 'LÊ VĂN ĐẶT', 'Hồ sơ GCN/GT': '0099', 'Đã thu GCN': 'Đã thu GCN', 'Phiên GCN/GT': 'ocr_cu'}),
                d('101_6', **{'Đã thu GCN': 'Không áp dụng', 'Tình trạng cấp GCN': 'Chưa cấp', 'Sheet nguồn': 'Đất ở - Chưa có chủ'}),
                d('102_7', **{'Thông tin chủ': 'NGUYỄN VĂN GIẢ', 'Diện tích': '1182.1', 'Loại đất': 'Đất nông nghiệp', 'Mã loại đất': 'LUC', 'Ghi chú': 'cũ'}),
                d('102_8', **{'Đã thu CCCD': 'Đã thu CCCD', 'Diện tích': '1.182,1', 'Tên file GCN': 'có sẵn.pdf'}),
                d('104_23', **{'Sheet nguồn': 'Đất khác', 'Xã 3 cấp': '', 'Số tờ bản đồ (3 cấp)': ''}),
                d('106_21', **{'Sheet nguồn': 'Đất UBND', 'Xã 3 cấp': None}),
                d('888_1', **{'Thông tin chủ': 'KHÔNG CÒN TRONG NGUỒN', 'Diện tích': ''}), d('101_7', **{'Số thứ tự thửa đất': '007'}), d('101_9'),
                d('104_9', **{'Thông tin chủ': 'ĐỔI', 'Xã 3 cấp': '', 'Diện tích': '99'})]
        if ocr:
            dong.append(d('109_88', **{'Sheet nguồn': T.SHEET_OCR, 'Hồ sơ GCN/GT': 'ZZ 1', 'Phiên GCN/GT': 'ocr_cu', 'Ghi chú': 'Thêm từ hồ sơ'}))
    p = db / 'theo_doi' / ten
    p.parent.mkdir(parents=True, exist_ok=True)
    T.write_tracker(pd.DataFrame(dong).reindex(columns=T.ALL_COLUMNS), [], p)
    return p


def so_cu(db, doi=1):
    """Sổ các đời cấu trúc cũ: 1 = trước 06/11/2026 (Tên chủ, CCCD, Mã hồ sơ…), 2 = cùng đời nhưng thiếu nhiều cột, ô số, dòng trống."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'THEO DÕI'
    if doi == 1:
        cot = ['STT', 'Mã tờ-thửa', 'TDP', 'Loại đất', 'Mã loại đất', 'Tên loại đất', 'Diện tích', 'Thông tin chủ', 'Tên chủ', 'Đồng sử dụng', 'Số CCCD',
               'Địa chỉ thửa đất chi tiết', 'Sheet nguồn', 'Chủ sử dụng xác minh', 'Đã thu GCN', 'Mã hồ sơ', 'Ghi chú', 'Cột người dùng thêm']
        ws.append(cot)
        for i, d in enumerate((['101_1', 'An Phú', 'Đất ở', 'ONT', 'Đất ở tại nông thôn', 100.5, 'NGUYỄN VĂN GIẢ', 'GIẢ', '', '001', 'x', 'Đất ở - Có chủ', '', 'Đã thu GCN', 'AA 1', 'gc', 'u'],
                               [' 101_3 ', 'An Phú', 'Đất ở', 'ONT', '', 100, None, None, None, None, None, 'Đất ở - Chưa có chủ', None, None, 'chuacogiay_01234_101_3', None, None],
                               ['102_20', 'An Phú', 'Đất UBND', 'DGT', '', 5, 'UBND', None, None, None, None, 'Đất UBND', None, None, None, None, None]), 1):
            ws.append([i, *d])
    else:
        ws.append(['Mã tờ-thửa', 'Xã 2 cấp', 'Diện tích', 'Ghi chú', 'Số tờ bản đồ'])
        ws.append(['101_1', 'Xã Thử', '100.50', datetime(2026, 1, 2), 101.0])
        ws.append([None] * 5)
        ws.append([nfd('A1_12ạ'), '', 'chữ', 12, 'A1'])
        ws.append([None, 'dòng không mã', None, None, None])
    return luu(wb, db / 'theo_doi' / 'THEO_DOI_GCN.xlsx')


# ---------------------------------------------------------------- sổ bàn giao, nhật ký quy chủ, đơn đã lưu
def so_ban_giao(db, cac, bao_cao='dot/ocr_an_phu/bao_cao/BaoCao_ThuThap_OCR_an_phu_01-11-2026_08h00.xlsx'):
    """cac = [(mã, phiên, đổi dấu?)] — dấu thật của bảng rà soát hiện tại ('' khi None)."""
    import ban_giao
    from ocr import review
    dong, nho = [], {}
    for i, (ma, phien, doi) in enumerate(cac):
        if phien not in nho:
            f = next((db / 'dot' / phien).glob('*.xlsx'))
            nho[phien] = ban_giao.content_fingerprints(review.read_review(f))
        dau = '' if doi is None else 'khacdaunoidung00' if doi else nho[phien].get(ma, '')
        dong.append({'ma': ma, 'phien': phien, 'thon': 'An Phú', 'bao_cao': bao_cao if i % 2 == 0 else bao_cao.replace('01-11', '05-11'),
                     'ngay': '2026-11-0' + str(1 + i % 5), 'ghi_chu': '', 'dong': 1, 'dau': dau, 'luc': f'2026-11-0{1 + i % 5}T08:00:00', 'may': 'MAY_THU'})
    p = db / 'ban_giao' / 'so_ban_giao.xlsx'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(ban_giao.ledger_bytes(dong))
    return p


def nhat_ky(db, them=()):
    """Nhật ký quy chủ: sửa hai lần (lần sau đứng trước trong file), TDP khác, ngoài danh sách, ô trống, chữ bắt đầu '='."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'NHAT KY'
    ws.append(['Thời điểm', 'Máy', 'TDP', 'Phiên', 'Sheet', 'Mã tờ-thửa', 'Cột', 'Cũ', 'Mới'])
    for d in (('2026-11-19 10:00:00', 'An Phú', 'TỔNG HỢP', '101_3', 'Tên chủ', '', 'QUY CHỦ SAU'), ('2026-11-18 10:00:00', 'An Phú', 'TỔNG HỢP', '101_3', 'Tên chủ', '', 'QUY CHỦ TRƯỚC'),
              ('gõ tay', 'AN PHÚ', 'NN', '102_8', 'Ghi chú', '', '=> ghi chú'), ('2026-11-19 11:00:00', '', 'x', '102_8', 'Thông tin chủ', '', nfd('CHỦ TỪ ĐƠN')),
              ('2026-11-19 12:00:00', 'Khác TDP', 'x', '101_2', 'Tên chủ', '', 'KHÔNG ÁP'), ('2026-11-19 12:00:00', 'An Phú', 'Ngoài danh sách phân loại', '555_5', 'Tên chủ', '', 'NGOÀI'),
              ('2026-11-19 12:00:00', 'An Phú', 'x', '777_7', 'Tên chủ', '', 'KHÔNG CÓ THỬA'), ('2026-11-19 12:00:00', 'An Phú', 'x', '101_1', 'Tên chủ', 'a', ''),
              ('2026-11-19 12:00:00', 'An Phú', 'x', '101_1', 'Cột lạ', 'a', 'b'), *them):
        t, tdp, sh, ma, cot, cu, moi = d
        ws.append([t, 'MAY', tdp, 'p', sh, ma, cot, cu, moi])
        ws.cell(ws.max_row, 9).data_type = 's'
    return luu(wb, db / 'ban_do' / 'nhat_ky_quy_chu.xlsx')


def don_da_luu(db):
    dl = {'ho_ten': 'Đơn Một', 'nam_sinh': '1974', 'cccd': CCCD2, 'dia_chi': 'Thôn An Phú', 'giay_to': ['CCCD', 'Sổ hộ khẩu giả', ''], 'thua': '7', 'to': '101',
          'dia_chi_thua': 'Thôn An Phú', 'dien_tich': '250,5', 'dt_chung': '50', 'loai_dat': 'LUC', 'thoi_diem': '', 'thoi_diem_ngay': '1993-10-15', 'thoi_han': '', 'nguon_goc': 'Tự khai phá'}
    nhieu = {**dl, 'ho_ten': 'Đơn Nhiều', 'cac_thua': [{'thua': '8', 'to': '101', 'dia_chi': 'Thôn An Phú', 'dien_tich': '250', 'loai_dat': '', 'thoi_han': '', 'nguon_goc': ''}] * 3}
    for i, (ma, mau, d, tt, tao) in enumerate(((DON.format(101, 7), 'nn1', dl, 'da_luu', '2026-11-15T09:00:00'), (DON.format(101, 7), 'nn1', dl, 'da_luu', '2026-11-14T09:00:00'),
                                               (DON.format(101, 8), 'nnN', nhieu, 'da_luu', 'lạ'), (DON.format(101, 1), 'mau_la', dl, 'da_luu', '2026-11-15T09:00:00'),
                                               (DON.format(999, 5), 'nn1', dl, 'da_xoa', '2026-11-15T09:00:00'))):
        ghi_json(db / 'nhap_don' / '2026-11-15' / f'20261115_09000{i}_abcd' / 'don.json',
                 {'id': str(i), 'tao_luc': tao, 'cap_nhat_luc': tao, 'trang_thai': tt, 'ma': ma, 'thon': 'An Phú', 'mau': mau, 'du_lieu': d})
    p = db / 'nhap_don' / '2026-11-15' / '20261115_100000_abcd' / 'don.json'
    p.parent.mkdir(parents=True)
    p.write_text('{hỏng', encoding='utf-8')


# ---------------------------------------------------------------- địa bàn
QUY_DOI = {'xa_moi': 'Thử', 'thon_xa_cu': {'An Phú': 'Đồng Cũ', 'Chợ': 'Sông Cũ'},
           'xa_cu': [{'ten': 'Thử', 'to_tu': 1, 'to_den': 250, 'cong': 0}, {'ten': 'Đồng Cũ', 'to_tu': 1, 'to_den': 50, 'cong': 100, 'to_doi_thua': [101, 102, 110]},
                     {'ten': 'Sông Cũ', 'to_tu': 1, 'to_den': 30, 'cong': 200}]}
THON = {'thon': ['An Phú', 'Bình An', nfd('Cầu  Đá'), 'Đông Hải', ' an phú ', 5, 'a/b'],
        'to_ban_do': {'An Phú': [101, '0102', 103.0], 'Bình An': ['103', '104', '104'], 'CẦU ĐÁ': ['105', ''], 'Thôn lạ': [1]},
        'thon_cu': {'An Phú': {'Làng Thượng': [1, 2], 'Làng Giữa': []}, 'Bình An': {'Làng Thượng': [2, '3'], 'Làng Hạ': ['4', 'x']},
                    'Cầu Đá': {' Làng: Cầu? ': [3]}, 'Đông Hải': {'Không tờ': [9]}}}


def khai_bao(db):
    for t in ('excel', 'ho_so_quet', 'ban_do', 'bieu_mau_da_ky'):
        (db / 'dau_vao' / t).mkdir(parents=True, exist_ok=True)
    ghi_json(db / 'dia_ban.json', {'ma_xa': '01234', 'ten': ['Tỉnh Giả', 'Thử'], 'quy_doi_to': QUY_DOI,
                                   'dia_chi_2_cap': {'xa_moi': 'Xã Thử', 'tinh_moi': 'Tỉnh Tỉnh Giả', 'xa_cu': ['Đồng Cũ', 'Sông Cũ'], 'thon_doi': {'Triệu': 'An Phú'}},
                                   'da_lam': {'file': 'Bieu 1.xlsx', 'sheet': 'BIEU 01'}})
    ghi_json(db / 'thon.json', THON)
    wb = openpyxl.Workbook()
    wb.active.title = 'BIEU 01'
    _bieu_01(wb.active, [('AA 100008', 101, 5, 'x', 'ĐÃ LÀM'), ('aa  100008', 101, 5, 'x'), ('ZZ 999999', '102', '8', 'x'), ('UBND xã', 104, 23, None)])
    luu(wb, db / 'dau_vao' / 'excel' / 'Bieu 1.xlsx')


def dia_ban_chinh(db):
    khai_bao(db)
    excel_dau_vao(db / 'dau_vao' / 'excel')
    phien_b1(db, 'b1_an_phu')
    phien_b1(db, 'b1_an_phu_cu', {'Đất ở - Có chủ': [pl('101_77', chu='PHIÊN CŨ')]}, luc='2026-10-01T09:00:00')
    phien_b1(db, 'b1_khong_log', {'Đất ở - Có chủ': [pl('107_1', chu='KHÔNG LOG')], 'Đất khác': []}, log=False, sheets=('TỔNG HỢP', 'Đất ở - Có chủ', 'Đất khác'))
    phien_b1(db, 'b1_suy_ten', {'NN - Có chủ': [pl('108_1', chu='SUY TÊN'), pl('101_1', chu='TRÙNG PHIÊN KHÁC')]}, tdp='')
    (db / 'dot' / 'b1_hong' / 'phan_loai').mkdir(parents=True)
    (db / 'dot' / 'b1_hong' / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx').write_bytes(b'hong')
    cac_phien(db)
    phien_hong(db)
    so_theo_doi(db)
    don_da_luu(db)


def dung_nho(goc):
    """Cây rút gọn (chỉ địa bàn chính: một phiên Bước 1, phiên Bình An, sổ) cho test nhanh."""
    data = Path(goc) / 'data'
    ghi_json(data / 'cau_hinh.json', {'dia_ban': XA})
    db = data / Path(*XA.split('/'))
    khai_bao(db)
    phien_b1(db, 'b1_an_phu')
    phien_binh_an(db)
    so_theo_doi(db)
    dat_gio(data)


def dung(goc):
    """Dựng cây dữ liệu giả ở goc/data."""
    data = Path(goc) / 'data'
    ghi_json(data / 'cau_hinh.json', {'dia_ban': XA, 'ten_dia_ban': {PHUONG: ['Tỉnh Giả', 'Phường Thử']}})
    dia_ban_chinh(data / 'tinh_gia' / 'xa_thu')
    p = data / 'tinh_gia' / 'phuong_thu'
    (p / 'dau_vao' / 'excel').mkdir(parents=True)
    ghi_json(p / 'dia_ban.json', {'quy_doi_to': {'mac_dinh': [{'to_tu': 1, 'to_den': 54, 'cong': 100}, {'to_tu': 200, 'to_den': 9999, 'cong': 0}]}})
    ghi_json(p / 'thon.json', {'thon': ['Tự', 'TDP Minh Đức'], 'to_ban_do': {'Tự': [101]}})
    phien_ocr(p, 'ocr_tu', [r_gcn('PP 600001', T='1', U='1', X='Tổ dân phố Tự, phường Tự Lạn, thị xã Việt Yên, tỉnh Bắc Giang'), r_gcn('PP 600002', T='70', U='2', X='Tự, Bích Động'),
                             r_gcn('PP 600003', T='101', U='3', X='không rõ'), r_gcn('PP 600004', T='', U='4')], don_vi='Tự')
    phien_b1(p, 'b1', {'Đất ở - Có chủ': [pl('101_1', tdp='TDP Tự', chu='A'), pl('102_2', chu='B')], 'NN - Chưa có chủ': [pl('103_3')]}, tdp='TDP Minh Đức')
    c = data / 'bac_ninh' / 'cam_ly'
    (c / 'dau_vao').mkdir(parents=True)
    ghi_json(c / 'thon.json', {'thon': ['An Đức']})
    phien_ocr(c, 'ocr_an_duc', [r_gcn('QQ 700001', T='60', U='1', X='Thôn Triệu, xã Đan Hội'), r_gcn('QQ 700002', T='2', U='2', X='xã Cẩm Lý'),
                                 r_gcn('QQ 700003', T='5', U='3', X='Thôn Giếng, xã Khám Lạng'), r_gcn('QQ 700004', T='5', U='4', X='Vũ Xá')], don_vi='An Đức')
    (data / 'tinh_gia' / 'trong' / 'dau_vao').mkdir(parents=True)
    dat_gio(data)


def dat_gio(d):
    """Mọi file về cùng giờ sửa MOC (nơi mã đọc mtime không phụ thuộc lúc dựng)."""
    for p in sorted(Path(d).rglob('*'), reverse=True):
        os.utime(p, (MOC, MOC))

