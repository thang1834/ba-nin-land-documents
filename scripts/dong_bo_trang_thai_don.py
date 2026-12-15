"""Đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2, 15/12/2026).

Mặc định CHỈ chạy thử (dry-run). Ghi thật chỉ khi truyền --ghi-that kèm --xac-nhan-ghi-that, và chỉ ghi
vào bản sao .xlsx tại máy (tải tươi từ Drive trước, tải lên lại sau là bước tay có kiểm chứng riêng).

Trạng thái đơn đánh dấu trên bản đồ nằm ở bảng quy_chu_sua của máy chủ trung tâm (gia_tri: 'Trạng thái đơn',
'In lại', 'Ghi chú đơn' — trung_tam/ban_do.py O_TRANG_THAI_DON, migration 0008/0009). Lệnh day_len kéo các ô
này về nhật ký quy chủ của máy quản trị (ban_do/nhat_ky_quy_chu.xlsx) cùng quy chủ, nhưng quy_chu.moi_nhat
bỏ qua chúng (COT_SUA không có hai cột này) nên sheet TDP trên Drive không tự đổi theo. Module này lập
KẾ HOẠCH ghi từ trạng thái phía CSDL sang sheet TDP để người quản trị xem trước. Ghi thật (khi được xác
nhận): sao lưu bản sao tại máy → kiểm ô chưa đổi từ lúc lập kế hoạch → ghi sheet nguồn → khôi phục
autoFilter/filter views nguyên văn → đọc lại đối chiếu → mới lưu mốc (docs/dong-bo-trang-thai-don-sheet.md).

Luật an toàn (kế hoạch D2 + chốt khi triển khai):
- Chỉ đồng bộ 'Trạng thái đơn' → cột 'Trạng thái' và 'In lại' → cột 'In lại' của sheet NGUỒN ('Đất ở',
  'Đất NN', 'Đất khác' nếu có). Không bao giờ ghi 'Chi tiết' (công thức lookup), 'Tổng hợp', 'Danh mục',
  'Đã loại bỏ' hay sheet trùng như 'Đất NN trừ tờ 126'. 'Ghi chú đơn' không đồng bộ (D5).
- Cột dò theo dòng tiêu đề của từng sheet, không ghim chữ cái cột: 'In lại' là cột P ở file Mỏ Thổ nhưng
  cột Q ở các file TDP còn lại. Tờ/thửa lấy cặp 'Số tờ bản đồ'/'Số thứ tự thửa đất' đầu tiên (2 cấp).
- Ô phía CSDL trống ('chưa đánh dấu') mà chưa có mốc đồng bộ thì BỎ QUA, không xóa trạng thái sẵn có trên
  sheet: sheet đang là nơi giữ trạng thái của hàng trăm thửa chưa từng đánh dấu trên bản đồ.
- DB THẮNG khi xung đột (Walter chốt 15/12/2026): giá trị phía CSDL đã đánh dấu (khác trống) ghi đè ô
  sheet kể cả khi chưa có mốc hay ô sheet đã sửa tay từ lần đồng bộ trước; các ô đè như vậy vẫn liệt kê
  trong kế hoạch với 'xung_dot' để duyệt diff trước khi ghi thật. Ô đã giống nhau thì ghi nhận để gieo mốc.
- DB thắng không áp cho ô CSDL trống chưa có mốc (chưa đánh dấu ≠ lệnh xóa, xem trên) và không áp cho
  lệnh xóa trắng khi ô sheet đã sửa tay khác mốc: hai trường hợp đó vẫn bỏ qua + liệt kê.
- Thửa không thấy ở sheet nguồn, thấy ở từ hai dòng nguồn trở lên, TDP chưa có file, giá trị phía CSDL
  ngoài danh mục, ô sheet là công thức: đều bỏ qua + liệt kê lý do, không đoán.
"""

import argparse
import hashlib
import io
import json
import shutil
import sys
import zipfile
from datetime import datetime
from xml.etree import ElementTree as ET
import unicodedata
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

# Cùng danh mục với trung_tam/ban_do.py TRANG_THAI_DON / IN_LAI (gồm 'đất đấu thầu' từ migration 0009);
# '' = chưa đánh dấu. Test giữ khớp bằng cách đọc hai hằng này, không nhập trung_tam (script máy quản trị).
TRANG_THAI_DON = ('', 'đã thu đơn', 'đã thu hồi', 'đã scan gcn', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu')
IN_LAI = ('', 'đã in', 'chưa in')
# Cột phía CSDL/nhật ký → (cột trên sheet TDP, danh mục giá trị được phép)
COT_DONG_BO = {'Trạng thái đơn': ('Trạng thái', TRANG_THAI_DON), 'In lại': ('In lại', IN_LAI)}
SHEET_NGUON = ('Đất ở', 'Đất NN', 'Đất khác')
NGOAI_DS = 'Ngoài danh sách phân loại'   # = quy_chu.NGOAI_DS: thửa ngoài danh sách phân loại, TDP thường trống

# Ánh xạ TDP Việt Yên → file sheet trên Drive (15/12/2026). Chỉ 5 TDP đã có file trạng thái riêng; TDP khác
# (kể cả Đức Liễn đã nhập CSDL nhưng chưa có file sheet trạng thái) chưa ánh xạ — thửa của chúng bị bỏ qua
# và liệt kê, không ghi nhầm sang file TDP khác. Ghi đè/thêm bằng --cau-hinh (JSON cùng dạng).
FILE_TDP_MAC_DINH = {
    'Mỏ Thổ': {'drive_id': '1Acd0b974ybLI6IBg3r0imycEsJQ023EN', 'ten_file': 'TDP Mỏ Thổ'},
    'Ngân Xuân': {'drive_id': '1iXdlaLrjHU1CK_aQwtLLWZXFm7dPEC5B', 'ten_file': 'TDP Ngân Xuân'},
    'Minh Đức': {'drive_id': '14fy2EkkWdFXs0xmfQYq733UiSOk3tOww', 'ten_file': 'TDP Minh Đức'},
    'Dục Quang': {'drive_id': '185YdS3swuVwnVXUNt5kG3WaH0Zu53R-f', 'ten_file': 'TDP Dục Quang'},
    'Như Thiết': {'drive_id': '1E7IV45sOH8hAEpmFKC-XL_Kx1_iwrLt2', 'ten_file': 'TDP Như Thiết'},
}


def chuan(v):
    """Giá trị ô → chữ NFC đã cắt khoảng trắng; None → ''. Số nguyên dạng 251.0 → '251' (mã tờ-thửa)."""
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return unicodedata.normalize('NFC', str(v)).strip()


def _ma(to, thua):
    to, thua = chuan(to), chuan(thua)
    return f'{to}_{thua}' if to and thua else ''


# ------------------------------------------------------------------ phía CSDL (đã kéo về máy quản trị)
def doc_nhat_ky(path):
    """Nhật ký quy chủ của máy quản trị (sau day_len) → {(tdp, mã): {cột CSDL: giá trị mới nhất}}.

    Chỉ lấy hai cột đồng bộ; 'Ghi chú đơn' và các cột quy chủ bỏ qua. Mới nhất theo cột Thời điểm (chữ
    'YYYY-MM-DD HH:MM:SS' so sánh được), hòa thì dòng sau thắng — như quy_chu.moi_nhat."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb['NHAT KY'] if 'NHAT KY' in wb.sheetnames else wb[wb.sheetnames[0]]
        rows = ws.iter_rows(values_only=True)
        header = [chuan(c) for c in next(rows, ())]
        idx = {ten: i for i, ten in enumerate(header)}
        thieu = [c for c in ('Thời điểm', 'TDP', 'Mã tờ-thửa', 'Cột', 'Mới') if c not in idx]
        if thieu:
            raise ValueError(f'{path}: nhật ký thiếu cột {", ".join(thieu)} — đúng file ban_do/nhat_ky_quy_chu.xlsx chưa?')
        out, luc = {}, {}
        for r in rows:
            cot = chuan(r[idx['Cột']])
            if cot not in COT_DONG_BO:
                continue
            ma, tdp = chuan(r[idx['Mã tờ-thửa']]), chuan(r[idx['TDP']])
            if not ma:
                continue
            khoa, thoi_diem = (tdp, ma, cot), chuan(r[idx['Thời điểm']])
            if khoa in luc and thoi_diem < luc[khoa]:
                continue
            luc[khoa] = thoi_diem
            out.setdefault((tdp, ma), {})[cot] = chuan(r[idx['Mới']])
        return out
    finally:
        wb.close()


def doc_json_may_chu(path):
    """Bản xuất quy_chu_sua dạng ds_quy_chu_sua ([{'ma', 'gia_tri': {'TDP', 'Trạng thái đơn', 'In lại', …}}])
    → cùng dạng doc_nhat_ky. Dùng khi muốn dry-run thẳng từ dữ liệu máy chủ mà chưa qua day_len."""
    ds = json.loads(Path(path).read_text(encoding='utf-8'))
    if isinstance(ds, dict):
        ds = ds.get('ds') or ds.get('quy_chu_sua') or []
    out = {}
    for r in ds:
        g = r.get('gia_tri') or {}
        ma = chuan(r.get('ma') or r.get('ma_to_thua'))
        if not ma:
            continue
        o = {cot: chuan(g[cot]) for cot in COT_DONG_BO if cot in g}
        if o:
            out[(chuan(g.get('TDP')), ma)] = o
    return out


# ------------------------------------------------------------------ phía sheet TDP (bản sao .xlsx tại máy)
def doc_sheet_tdp(path):
    """File sheet TDP (.xlsx tải về máy) → {mã tờ-thửa: [{'sheet', 'dong', 'o': {cột sheet: {'dia_chi',
    'gia_tri', 'cong_thuc'}}}]} chỉ từ sheet nguồn. Dòng tiêu đề dò trong 5 dòng đầu (có 'Trạng thái' +
    'In lại'); tờ/thửa lấy cặp 'Số tờ bản đồ'/'Số thứ tự thửa đất' đầu tiên (2 cấp). Thửa trùng nhiều dòng
    nguồn giữ cả để bên gọi bỏ qua. Đọc một lượt iter_rows (cell() trên read_only quét lại từ đầu mỗi ô)."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        out = {}
        for sn in SHEET_NGUON:
            if sn not in wb.sheetnames:
                continue
            cot = None
            for r, row in enumerate(wb[sn].iter_rows(values_only=True), 1):
                if cot is None:
                    if r > 5:
                        break
                    ten = [chuan(c) for c in row]
                    if all(c in ten for c in ('Trạng thái', 'In lại', 'Số tờ bản đồ', 'Số thứ tự thửa đất')):
                        cot = {c: ten.index(c) for c in ('Trạng thái', 'In lại', 'Số tờ bản đồ', 'Số thứ tự thửa đất')}
                    continue
                ma = _ma(row[cot['Số tờ bản đồ']], row[cot['Số thứ tự thửa đất']])
                if not ma:
                    continue
                o = {}
                for cot_sheet in ('Trạng thái', 'In lại'):
                    v = row[cot[cot_sheet]]
                    cong_thuc = isinstance(v, str) and v.startswith('=')
                    o[cot_sheet] = {'dia_chi': f'{get_column_letter(cot[cot_sheet] + 1)}{r}',
                                    'gia_tri': '' if cong_thuc else chuan(v), 'cong_thuc': cong_thuc}
                out.setdefault(ma, []).append({'sheet': sn, 'dong': r, 'o': o})
        return out
    finally:
        wb.close()


# ------------------------------------------------------------------ lập kế hoạch (dry-run)
def khoa_moc(tdp, ma, cot_sheet):
    return f'{tdp}|{ma}|{cot_sheet}'


def lap_ke_hoach(phia_csdl, sheet_theo_tdp, moc=None, file_tdp=None):
    """Kế hoạch đồng bộ (không ghi gì) → báo cáo dict: 'se_ghi', 'bo_qua' (kèm 'loai' + 'ly_do'),
    'giong_nhau' (số ô), 'moc_de_xuat' (mốc sau khi ghi thành công — chỉ lưu mốc khi đã ghi + kiểm chứng
    thật, dry-run không tự lưu). phia_csdl = doc_nhat_ky/doc_json_may_chu; sheet_theo_tdp = {tdp: doc_sheet_tdp};
    moc = {'o': {khoa_moc: giá trị sheet lần đồng bộ trước}} hoặc None."""
    moc_o = dict((moc or {}).get('o') or {})
    file_tdp = FILE_TDP_MAC_DINH if file_tdp is None else file_tdp
    se_ghi, bo_qua, giong = [], [], 0
    moc_moi = dict(moc_o)

    def bo(tdp, ma, loai, ly_do, **them):
        bo_qua.append({'tdp': tdp, 'ma': ma, 'loai': loai, 'ly_do': ly_do, **them})

    for (tdp, ma), o_csdl in sorted(phia_csdl.items()):
        if not tdp:
            bo(tdp, ma, 'khong_ro_tdp', 'Phía CSDL không ghi TDP (thửa ngoài danh sách phân loại?) — không biết ghi file nào.')
            continue
        if tdp not in file_tdp:
            bo(tdp, ma, 'tdp_chua_co_file', f'TDP {tdp} chưa có file sheet trạng thái trong ánh xạ — chưa đồng bộ.')
            continue
        if tdp not in sheet_theo_tdp:
            bo(tdp, ma, 'chua_cung_cap_tep', f'Chưa cung cấp bản sao .xlsx của TDP {tdp} (--tep) để đối chiếu.')
            continue
        dong_ds = sheet_theo_tdp[tdp].get(ma) or []
        if not dong_ds:
            bo(tdp, ma, 'khong_thay_tren_sheet', f'Không thấy thửa {ma} ở sheet nguồn của TDP {tdp}.')
            continue
        if len(dong_ds) > 1:
            noi = ', '.join(f'{d["sheet"]} dòng {d["dong"]}' for d in dong_ds)
            bo(tdp, ma, 'trung_dong_nguon', f'Thửa {ma} có {len(dong_ds)} dòng nguồn ({noi}) — không đoán dòng nào.')
            continue
        dong = dong_ds[0]
        for cot_csdl, (cot_sheet, danh_muc) in COT_DONG_BO.items():
            if cot_csdl not in o_csdl:
                continue
            moi, o = o_csdl[cot_csdl], dong['o'][cot_sheet]
            cu, khoa = o['gia_tri'], khoa_moc(tdp, ma, cot_sheet)
            chung = {'cot': cot_sheet, 'sheet': dong['sheet'], 'dia_chi': o['dia_chi'],
                     'tren_sheet': cu, 'phia_csdl': moi, 'moc': moc_o.get(khoa)}
            if moi not in danh_muc:
                bo(tdp, ma, 'gia_tri_la', f'Giá trị phía CSDL {moi!r} ngoài danh mục cột {cot_sheet}.', **chung)
            elif o['cong_thuc']:
                bo(tdp, ma, 'o_cong_thuc', f'Ô {dong["sheet"]}!{o["dia_chi"]} là công thức — không ghi đè.', **chung)
            elif cu == moi:
                giong += 1
                moc_moi[khoa] = cu
            elif not moi and khoa not in moc_o:
                bo(tdp, ma, 'chua_danh_dau',
                   'Phía CSDL chưa đánh dấu và chưa có mốc — giữ trạng thái sẵn có trên sheet, không xóa.', **chung)
            elif not moi and cu != moc_o[khoa]:
                bo(tdp, ma, 'xung_dot_xoa_trang',
                   f'Phía CSDL xóa trắng nhưng ô sheet đã sửa tay từ lần đồng bộ trước (mốc {moc_o[khoa]!r}, '
                   f'nay {cu!r}) — DB thắng không áp cho lệnh xóa, giữ nguyên xử lý tay.', **chung)
            else:
                # DB thắng: giá trị đã đánh dấu ghi đè kể cả chưa mốc / đã sửa tay; vẫn đánh dấu xung đột
                # trong kế hoạch để bảng diff duyệt trước khi ghi thật thấy rõ ô nào bị đè.
                xung_dot = ''
                if cu and khoa not in moc_o:
                    xung_dot = 'chua_co_moc'
                elif khoa in moc_o and cu != moc_o[khoa]:
                    xung_dot = 'sua_tay_sau_moc'
                se_ghi.append({'tdp': tdp, 'ma': ma, **chung, **({'xung_dot': xung_dot} if xung_dot else {})})
                moc_moi[khoa] = moi
    return {'se_ghi': se_ghi, 'bo_qua': bo_qua, 'giong_nhau': giong,
            'moc_de_xuat': {'phien_ban': 1, 'o': moc_moi}}


# ------------------------------------------------------------------ ghi thật (bản sao tại máy)
# openpyxl mở-lưu làm mất/méo autoFilter, filter views (customSheetViews) và extLst của sheet TDP;
# khôi phục nguyên văn ba phần tử này từ file gốc ở tầng XML sau khi ghi ô.
_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
_R_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
_PHAN_TU_GIU = ('autoFilter', 'customSheetViews', 'extLst')
# Thứ tự phần tử con của <worksheet> theo lược đồ OOXML (rút gọn các phần tử hay gặp) để chèn đúng chỗ.
_THU_TU_WS = ('sheetPr', 'dimension', 'sheetViews', 'sheetFormatPr', 'cols', 'sheetData', 'sheetCalcPr',
              'sheetProtection', 'protectedRanges', 'scenarios', 'autoFilter', 'sortState', 'dataConsolidate',
              'customSheetViews', 'mergeCells', 'phoneticPr', 'conditionalFormatting', 'dataValidations',
              'hyperlinks', 'printOptions', 'pageMargins', 'pageSetup', 'headerFooter', 'rowBreaks',
              'colBreaks', 'customSheetProps', 'cellWatches', 'ignoredErrors', 'smartTags', 'drawing',
              'legacyDrawing', 'drawingHF', 'picture', 'oleObjects', 'controls', 'webPublishItems',
              'tableParts', 'extLst')


def _ten_cuc_bo(tag):
    return tag.rsplit('}', 1)[-1]


def _duong_sheet_trong_zip(zf):
    """{tên sheet: đường dẫn xl/worksheets/*.xml} qua workbook.xml + quan hệ, không đoán sheet1/2/3."""
    ET.register_namespace('', _NS)
    ET.register_namespace('r', _R_NS)
    wb = ET.fromstring(zf.read('xl/workbook.xml'))
    rels = ET.fromstring(zf.read('xl/_rels/workbook.xml.rels'))
    dich = {r.get('Id'): r.get('Target') for r in rels}
    out = {}
    for sh in wb.iter(f'{{{_NS}}}sheet'):
        target = dich.get(sh.get(f'{{{_R_NS}}}id'), '')
        target = target.lstrip('/')
        out[sh.get('name')] = target if target.startswith('xl/') else 'xl/' + target
    return out


def _khoi_phuc_phan_tu_giu(goc_bytes, moi_bytes):
    """Bytes .xlsx sau openpyxl → bytes đã khôi phục autoFilter/customSheetViews/extLst nguyên văn từ gốc."""
    ET.register_namespace('', _NS)
    ET.register_namespace('r', _R_NS)
    with zipfile.ZipFile(io.BytesIO(goc_bytes)) as zg, zipfile.ZipFile(io.BytesIO(moi_bytes)) as zm:
        duong_goc, duong_moi = _duong_sheet_trong_zip(zg), _duong_sheet_trong_zip(zm)
        thay = {}
        for ten, duong in duong_moi.items():
            if ten not in duong_goc:
                continue
            goc = ET.fromstring(zg.read(duong_goc[ten]))
            giu = { _ten_cuc_bo(e.tag): e for e in goc if _ten_cuc_bo(e.tag) in _PHAN_TU_GIU }
            if not giu:
                continue
            moi = ET.fromstring(zm.read(duong))
            for e in list(moi):
                if _ten_cuc_bo(e.tag) in _PHAN_TU_GIU:
                    moi.remove(e)
            for ten_pt, e in giu.items():
                vi_tri = len(moi)
                for i, con in enumerate(moi):
                    if _THU_TU_WS.index(_ten_cuc_bo(con.tag)) > _THU_TU_WS.index(ten_pt) \
                            if _ten_cuc_bo(con.tag) in _THU_TU_WS else False:
                        vi_tri = i
                        break
                moi.insert(vi_tri, e)
            thay[duong] = ET.tostring(moi, encoding='UTF-8', xml_declaration=True)
        if not thay:
            return moi_bytes
        dem = io.BytesIO()
        with zipfile.ZipFile(dem, 'w', zipfile.ZIP_DEFLATED) as zd:
            for muc in zm.infolist():
                zd.writestr(muc, thay.get(muc.filename, zm.read(muc.filename)))
        return dem.getvalue()


def ghi_that(path, se_ghi, thu_muc_sao_luu, luc=None):
    """Ghi các ô se_ghi (của đúng một TDP/file) vào bản sao .xlsx tại máy. Trả dict kết quả.

    Hàng rào: (1) ô hiện tại phải còn đúng 'tren_sheet' của kế hoạch — đổi từ lúc dry-run thì dừng,
    không ghi ô nào; (2) sao lưu file gốc (hậu tố ngày-giờ + checksum) trước khi ghi; (3) chỉ ghi
    sheet nguồn trong kế hoạch; (4) khôi phục autoFilter/filter views nguyên văn; (5) đọc lại đối
    chiếu từng ô đã ghi — lệch thì khôi phục từ sao lưu và báo lỗi. Tải lên Drive là bước tay riêng."""
    path = Path(path)
    goc_bytes = path.read_bytes()
    hien_tai = doc_sheet_tdp(path)
    for x in se_ghi:
        dong_ds = hien_tai.get(x['ma']) or []
        if len(dong_ds) != 1 or dong_ds[0]['sheet'] != x['sheet'] \
                or dong_ds[0]['o'][x['cot']]['dia_chi'] != x['dia_chi'] \
                or dong_ds[0]['o'][x['cot']]['gia_tri'] != x['tren_sheet'] \
                or dong_ds[0]['o'][x['cot']]['cong_thuc']:
            raise ValueError(f'{x["ma"]} {x["sheet"]}!{x["dia_chi"]} đã đổi từ lúc lập kế hoạch '
                             f'(kế hoạch {x["tren_sheet"]!r}) — dừng, chạy dry-run lại.')
    thu_muc_sao_luu = Path(thu_muc_sao_luu)
    thu_muc_sao_luu.mkdir(parents=True, exist_ok=True)
    dau = (luc or datetime.now()).strftime('%Y%m%d-%H%M%S')
    sao_luu = thu_muc_sao_luu / f'{path.stem}-truoc-d2-{dau}{path.suffix}'
    sao_luu.write_bytes(goc_bytes)
    wb = openpyxl.load_workbook(path)
    try:
        for x in se_ghi:
            wb[x['sheet']][x['dia_chi']] = x['phia_csdl'] or None
        dem = io.BytesIO()
        wb.save(dem)
    finally:
        wb.close()
    path.write_bytes(_khoi_phuc_phan_tu_giu(goc_bytes, dem.getvalue()))
    sau = doc_sheet_tdp(path)
    lech = [x for x in se_ghi
            if (sau.get(x['ma']) or [{}])[0].get('o', {}).get(x['cot'], {}).get('gia_tri') != x['phia_csdl']]
    if lech:
        path.write_bytes(goc_bytes)
        raise ValueError(f'Đối chiếu sau ghi lệch {len(lech)} ô — đã khôi phục file gốc từ sao lưu {sao_luu}.')
    return {'da_ghi': len(se_ghi), 'sao_luu': str(sao_luu),
            'sha256_truoc': hashlib.sha256(goc_bytes).hexdigest(),
            'sha256_sau': hashlib.sha256(path.read_bytes()).hexdigest()}

def in_bao_cao(bc, gioi_han=200):
    print(f'DRY-RUN đồng bộ trạng thái đơn CSDL → sheet TDP: sẽ ghi {len(bc["se_ghi"])} ô, '
          f'giống nhau {bc["giong_nhau"]} ô, bỏ qua {len(bc["bo_qua"])} mục. Chưa ghi gì vào sheet/Drive.')
    for x in bc['se_ghi'][:gioi_han]:
        dau = f' [XUNG ĐỘT {x["xung_dot"]}: DB thắng]' if x.get('xung_dot') else ''
        print(f'  GHI {x["tdp"]} {x["ma"]} {x["sheet"]}!{x["dia_chi"]} {x["cot"]}: {x["tren_sheet"]!r} → {x["phia_csdl"]!r}{dau}')
    for x in bc['bo_qua'][:gioi_han]:
        noi = f' {x["sheet"]}!{x["dia_chi"]} {x["cot"]}' if 'dia_chi' in x else ''
        print(f'  BỎ QUA [{x["loai"]}] {x["tdp"] or "(không rõ TDP)"} {x["ma"]}{noi}: {x["ly_do"]}')
    thua = len(bc['se_ghi']) + len(bc['bo_qua']) - 2 * gioi_han
    if thua > 0:
        print('  … còn mục chưa in (xem --bao-cao để lấy đủ).')


def main(argv=None):
    p = argparse.ArgumentParser(description='Đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2), DB thắng khi xung đột. '
                                            'Mặc định dry-run; --ghi-that mới ghi bản sao tại máy, không ghi Drive.')
    p.add_argument('--nhat-ky', help='nhật ký quy chủ máy quản trị sau day_len (ban_do/nhat_ky_quy_chu.xlsx)')
    p.add_argument('--json-may-chu', help='bản xuất quy_chu_sua dạng JSON (thay --nhat-ky)')
    p.add_argument('--tep', action='append', default=[], metavar='TDP=DUONG_DAN',
                   help='bản sao .xlsx sheet TDP tại máy, lặp lại cho từng TDP (vd --tep "Mỏ Thổ=...xlsx")')
    p.add_argument('--moc', help='file mốc JSON của lần đồng bộ trước ({"o": {"TDP|mã|Cột": "giá trị"}})')
    p.add_argument('--cau-hinh', help='JSON ánh xạ TDP → {drive_id, ten_file} ghi đè/thêm vào ánh xạ mặc định')
    p.add_argument('--tdp', action='append', default=[], help='chỉ xét TDP này (lặp lại được)')
    p.add_argument('--bao-cao', help='ghi báo cáo kế hoạch đầy đủ (JSON) vào đường dẫn này')
    p.add_argument('--liet-ke-file', action='store_true', help='in ánh xạ TDP → file Drive rồi thoát')
    p.add_argument('--ma', action='append', default=[], help='chỉ xét mã tờ-thửa này (lặp lại được; thử một chủ)')
    p.add_argument('--ghi-that', action='store_true',
                   help='ghi thật vào bản sao .xlsx tại máy theo kế hoạch (DB thắng); mặc định chỉ dry-run')
    p.add_argument('--xac-nhan-ghi-that', action='store_true',
                   help='xác nhận đã duyệt bảng diff dry-run; bắt buộc kèm --ghi-that')
    p.add_argument('--thu-muc-sao-luu', help='thư mục sao lưu file trước ghi (bắt buộc khi --ghi-that)')
    p.add_argument('--moc-ra', help='ghi moc_de_xuat thành file mốc sau khi ghi thật + đối chiếu đạt')
    a = p.parse_args(argv)

    file_tdp = dict(FILE_TDP_MAC_DINH)
    if a.cau_hinh:
        file_tdp.update(json.loads(Path(a.cau_hinh).read_text(encoding='utf-8')))
    if a.liet_ke_file:
        for tdp, f in sorted(file_tdp.items()):
            print(f'{tdp}: {f.get("ten_file", "")} (Drive {f.get("drive_id", "?")})')
        return 0
    if bool(a.nhat_ky) == bool(a.json_may_chu):
        p.error('cần đúng một trong --nhat-ky / --json-may-chu')
    try:
        phia_csdl = doc_nhat_ky(a.nhat_ky) if a.nhat_ky else doc_json_may_chu(a.json_may_chu)
        sheet_theo_tdp = {}
        for muc in a.tep:
            tdp, sep, duong = muc.partition('=')
            if not sep:
                p.error(f'--tep phải dạng TDP=DUONG_DAN, nhận được {muc!r}')
            sheet_theo_tdp[chuan(tdp)] = doc_sheet_tdp(duong)
        moc = json.loads(Path(a.moc).read_text(encoding='utf-8')) if a.moc else None
    except (OSError, ValueError) as e:
        print(f'✗ {e}', file=sys.stderr)
        return 2
    if a.tdp:
        chon = {chuan(t) for t in a.tdp}
        phia_csdl = {k: v for k, v in phia_csdl.items() if k[0] in chon}
    if a.ma:
        chon_ma = {chuan(m) for m in a.ma}
        phia_csdl = {k: v for k, v in phia_csdl.items() if k[1] in chon_ma}
    # Đường dẫn bản sao theo TDP để ghi thật (sheet_theo_tdp chỉ giữ dữ liệu đã đọc).
    duong_theo_tdp = {}
    for muc in a.tep:
        tdp, _, duong = muc.partition('=')
        duong_theo_tdp[chuan(tdp)] = duong
    bc = lap_ke_hoach(phia_csdl, sheet_theo_tdp, moc, file_tdp)
    in_bao_cao(bc)
    if a.ghi_that:
        if not a.xac_nhan_ghi_that or not a.thu_muc_sao_luu:
            p.error('--ghi-that cần --xac-nhan-ghi-that (đã duyệt diff) và --thu-muc-sao-luu')
        try:
            for tdp in sorted({x['tdp'] for x in bc['se_ghi']}):
                kq = ghi_that(duong_theo_tdp[tdp], [x for x in bc['se_ghi'] if x['tdp'] == tdp],
                              a.thu_muc_sao_luu)
                print(f'ĐÃ GHI {tdp}: {kq["da_ghi"]} ô vào {duong_theo_tdp[tdp]}; sao lưu {kq["sao_luu"]}; '
                      f'đối chiếu sau ghi đạt. Chưa tải lên Drive — bước tay riêng.')
        except (OSError, ValueError) as e:
            print(f'✗ {e}', file=sys.stderr)
            return 2
        if a.moc_ra:
            Path(a.moc_ra).write_text(json.dumps(bc['moc_de_xuat'], ensure_ascii=False, indent=1),
                                       encoding='utf-8')
            print(f'Đã lưu mốc: {a.moc_ra}')
    if a.bao_cao:
        Path(a.bao_cao).write_text(json.dumps(bc, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'Báo cáo đầy đủ: {a.bao_cao} (moc_de_xuat chỉ lưu thành mốc sau khi ghi thật + kiểm chứng).')
    return 3 if bc['bo_qua'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
