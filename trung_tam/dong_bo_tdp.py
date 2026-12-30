"""Lõi đồng bộ trạng thái đơn + quy chủ CSDL → sheet TDP Việt Yên (D2, 15/12/2026; quy chủ 19/12/2026) — dùng chung máy chủ + script.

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
- Chỉ đồng bộ 'Trạng thái đơn' → cột 'Trạng thái', 'In lại' → cột 'In lại' và 'Tên chủ' (quy chủ trên
  bản đồ) → cột 'Thông tin chủ' của sheet NGUỒN ('Đất ở', 'Đất NN', 'Đất khác' nếu có). Không bao giờ
  ghi 'Chi tiết' (công thức lookup), 'Tổng hợp', 'Danh mục', 'Đã loại bỏ', sheet 'Quy chủ' (cấu trúc
  riêng của Mỏ Thổ, Chi tiết lookup trỏ vào đó cho thửa liệt kê — chưa xác định từ code nên không ghi,
  tên chủ vẫn vào sheet nguồn) hay sheet trùng như 'Đất NN trừ tờ 126'. 'Ghi chú' quy chủ và
  'Ghi chú đơn' không đồng bộ (D5).
- Tên chủ CHỈ đẩy CSDL → sheet, không kéo ngược: sheet giữ tên chủ ghi cũ của hầu hết thửa, kéo ngược
  theo luật chưa-mốc/CSDL-trống sẽ biến tên cũ thành quy chủ hàng loạt. DB là nguồn sự thật.
- Cột dò theo dòng tiêu đề của từng sheet, không ghim chữ cái cột: 'In lại' là cột P ở file Mỏ Thổ nhưng
  cột Q ở các file TDP còn lại. Tờ/thửa lấy cặp 'Số tờ bản đồ'/'Số thứ tự thửa đất' đầu tiên (2 cấp).
- Ô phía CSDL trống ('chưa đánh dấu') mà chưa có mốc đồng bộ thì BỎ QUA, không xóa trạng thái sẵn có trên
  sheet: sheet đang là nơi giữ trạng thái của hàng trăm thửa chưa từng đánh dấu trên bản đồ. Riêng
  'Tên chủ' trống thì luôn bỏ qua, kể cả đã có mốc — chưa quy chủ không phải lệnh xóa tên chủ trên sheet.
- DB THẮNG khi xung đột (Walter chốt 15/12/2026): giá trị phía CSDL đã đánh dấu (khác trống) ghi đè ô
  sheet kể cả khi chưa có mốc hay ô sheet đã sửa tay từ lần đồng bộ trước; các ô đè như vậy vẫn liệt kê
  trong kế hoạch với 'xung_dot' để duyệt diff trước khi ghi thật. Ô đã giống nhau thì ghi nhận để gieo mốc.
- DB thắng không áp cho ô CSDL trống chưa có mốc (chưa đánh dấu ≠ lệnh xóa, xem trên) và không áp cho
  lệnh xóa trắng khi ô sheet đã sửa tay khác mốc: hai trường hợp đó vẫn bỏ qua + liệt kê.
- Thửa không thấy ở sheet nguồn, thấy ở từ hai dòng nguồn trở lên, TDP chưa có file, giá trị phía CSDL
  ngoài danh mục, ô sheet là công thức: đều bỏ qua + liệt kê lý do, không đoán.
"""

import hashlib
import io
import json
import zipfile
from datetime import datetime
from xml.etree import ElementTree as ET
import unicodedata
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

from trung_tam.sheet_tdp import DEFAULT_TDP_FILES

# Cùng danh mục với trung_tam/ban_do.py TRANG_THAI_DON / IN_LAI (gồm 'đất đấu thầu' từ migration 0009);
# '' = chưa đánh dấu. Test giữ khớp bằng cách đọc hai hằng này, không nhập trung_tam (script máy quản trị).
TRANG_THAI_DON = ('', 'đã thu đơn', 'đã thu hồi', 'đã scan gcn', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu')
IN_LAI = ('', 'đã in', 'chưa in')
# Cột phía CSDL/nhật ký → (cột trên sheet TDP, danh mục giá trị được phép; None = chữ tự do, không danh mục)
COT_DONG_BO = {'Trạng thái đơn': ('Trạng thái', TRANG_THAI_DON), 'In lại': ('In lại', IN_LAI),
               'Tên chủ': ('Thông tin chủ', None)}
# Cột được kéo ngược sheet → CSDL: chỉ trạng thái đơn. Tên chủ không kéo (xem docstring đầu file).
COT_KEO = {cot: v for cot, v in COT_DONG_BO.items() if cot != 'Tên chủ'}
SHEET_NGUON = ('Đất ở', 'Đất NN', 'Đất khác')
NGOAI_DS = 'Ngoài danh sách phân loại'   # = quy_chu.OUTSIDE_LIST: thửa ngoài danh sách phân loại, TDP thường trống

# Ánh xạ TDP → file Drive: trung_tam/sheet_tdp.py (dùng chung với nút "Mở Google Sheets" trên bản đồ).
# Ghi đè/thêm bằng --cau-hinh (JSON cùng dạng).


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

    Chỉ lấy các cột đồng bộ (trạng thái đơn + Tên chủ); 'Ghi chú đơn'/'Ghi chú' bỏ qua. Mới nhất theo cột Thời điểm (chữ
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
    → cùng dạng read_journal. Dùng khi muốn dry-run thẳng từ dữ liệu máy chủ mà chưa qua day_len."""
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
    wb = openpyxl.load_workbook(io.BytesIO(path) if isinstance(path, (bytes, bytearray)) else path, read_only=True, data_only=False)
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
                        if 'Thông tin chủ' in ten:      # cột chủ sheet nguồn; thiếu thì lap_ke_hoach bỏ qua riêng cột này
                            cot['Thông tin chủ'] = ten.index('Thông tin chủ')
                    continue
                ma = _ma(row[cot['Số tờ bản đồ']], row[cot['Số thứ tự thửa đất']])
                if not ma:
                    continue
                o = {}
                for cot_sheet in ('Trạng thái', 'In lại', 'Thông tin chủ'):
                    if cot_sheet not in cot:
                        o[cot_sheet] = {'dia_chi': None, 'gia_tri': '', 'cong_thuc': False}
                        continue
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
    thật, dry-run không tự lưu). phia_csdl = read_journal/doc_json_may_chu; sheet_theo_tdp = {tdp: doc_sheet_tdp};
    moc = {'o': {khoa_moc: giá trị sheet lần đồng bộ trước}} hoặc None."""
    moc_o = dict((moc or {}).get('o') or {})
    file_tdp = DEFAULT_TDP_FILES if file_tdp is None else file_tdp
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
            if o['dia_chi'] is None:
                bo(tdp, ma, 'thieu_cot_sheet',
                   f'Sheet {dong["sheet"]} không có cột {cot_sheet} — không biết ghi ô nào.', **chung)
            elif danh_muc is not None and moi not in danh_muc:
                bo(tdp, ma, 'gia_tri_la', f'Giá trị phía CSDL {moi!r} ngoài danh mục cột {cot_sheet}.', **chung)
            elif o['cong_thuc']:
                bo(tdp, ma, 'o_cong_thuc', f'Ô {dong["sheet"]}!{o["dia_chi"]} là công thức — không ghi đè.', **chung)
            elif cu == moi:
                giong += 1
                moc_moi[khoa] = cu
            elif not moi and (khoa not in moc_o or cot_csdl == 'Tên chủ'):
                bo(tdp, ma, 'chua_danh_dau',
                   'Phía CSDL trống/chưa quy chủ — giữ giá trị sẵn có trên sheet, không xóa.', **chung)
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


# ------------------------------------------------------------------ đẩy lên Drive từ máy chủ (nút "Đẩy lên Drive")
import base64
import os
import threading
import time

KHOA_MAC_DINH = '/etc/banin/tdp_drive.json'
THU_MUC_MAC_DINH = '/var/lib/banin/dong-bo-tdp'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
_KHOA_TDP = {}
_KHOA_TDP_GUARD = threading.Lock()


class DongBoLoi(Exception):
    """Lỗi đẩy Drive có câu cho người dùng + mã HTTP gợi ý (router bọc thành LoiApi)."""
    def __init__(self, status, cau):
        super().__init__(cau)
        self.status, self.cau = status, cau


def _slug(tdp):
    s = unicodedata.normalize('NFD', tdp).replace('đ', 'd').replace('Đ', 'D')
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    return '-'.join(s.split())


def duong_moc(tdp, thu_muc=None):
    return Path(thu_muc or os.environ.get('BANIN_DONG_BO_TDP_THU_MUC', THU_MUC_MAC_DINH)) / f'moc-{_slug(tdp)}.json'


def doc_moc(tdp, thu_muc=None):
    p = duong_moc(tdp, thu_muc)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None


def _khoa_tdp(tdp):
    with _KHOA_TDP_GUARD:
        return _KHOA_TDP.setdefault(tdp, threading.Lock())


class DriveServiceAccount:
    """Drive API bằng service account: JWT RS256 tự ký (cryptography sẵn có), httpx sẵn có — không thêm dependency.
    Khóa JSON đọc từ BANIN_TDP_DRIVE_KHOA hoặc /etc/banin/tdp_drive.json; không hard-code, không log khóa/token."""

    def __init__(self, duong_khoa=None, http=None):
        self.duong_khoa = duong_khoa or os.environ.get('BANIN_TDP_DRIVE_KHOA', KHOA_MAC_DINH)
        self._http = http
        self._token, self._het = '', 0

    def _client(self):
        if self._http is None:
            import httpx
            self._http = httpx.Client(timeout=120, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        return self._http

    def _lay_token(self):
        if self._token and time.time() < self._het - 60:
            return self._token
        try:
            khoa = json.loads(Path(self.duong_khoa).read_text(encoding='utf-8'))
        except OSError:
            raise DongBoLoi(503, 'Máy chủ chưa có khóa service account Drive — chưa đẩy được.') from None
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        def b64(b):
            return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
        now = int(time.time())
        dau = b64(json.dumps({'alg': 'RS256', 'typ': 'JWT'}).encode())
        than = b64(json.dumps({'iss': khoa['client_email'], 'scope': 'https://www.googleapis.com/auth/drive',
                               'aud': 'https://oauth2.googleapis.com/token', 'iat': now, 'exp': now + 3600}).encode())
        ky = serialization.load_pem_private_key(khoa['private_key'].encode(), None).sign(
            f'{dau}.{than}'.encode(), padding.PKCS1v15(), hashes.SHA256())
        r = self._client().post('https://oauth2.googleapis.com/token',
                                data={'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
                                      'assertion': f'{dau}.{than}.{b64(ky)}'})
        if r.status_code != 200:
            raise DongBoLoi(502, 'Google từ chối khóa service account Drive — kiểm tra khóa trên máy chủ.')
        d = r.json()
        self._token, self._het = d['access_token'], time.time() + int(d.get('expires_in', 3600))
        return self._token

    def _goi(self, method, url, **kw):
        # gộp header của chỗ gọi (cap_nhat gửi Content-Type) với Authorization — truyền cả hai thành hai kwarg
        # `headers` là TypeError của httpx (lỗi 2ZYJX2, 22/12/2026: đẩy sheet lên Drive luôn 500)
        headers = {**kw.pop('headers', {}), 'Authorization': f'Bearer {self._lay_token()}'}
        r = self._client().request(method, url, headers=headers, **kw)
        if r.status_code in (401, 403):
            raise DongBoLoi(403, 'Service account không có quyền với file sheet này — chia sẻ file quyền Editor cho service account rồi thử lại.')
        if r.status_code >= 400:
            raise DongBoLoi(502, f'Drive trả lỗi {r.status_code} — chưa ghi gì, thử lại sau.')
        return r

    def thong_tin(self, drive_id):
        return self._goi('GET', f'https://www.googleapis.com/drive/v3/files/{drive_id}',
                         params={'fields': 'id,name,modifiedTime,md5Checksum,capabilities(canEdit)'}).json()

    def tai(self, drive_id):
        return self._goi('GET', f'https://www.googleapis.com/drive/v3/files/{drive_id}', params={'alt': 'media'}).content

    def cap_nhat(self, drive_id, noi_dung):
        return self._goi('PATCH', f'https://www.googleapis.com/upload/drive/v3/files/{drive_id}',
                         params={'uploadType': 'media', 'fields': 'id,modifiedTime,md5Checksum'},
                         content=noi_dung, headers={'Content-Type': MIME_XLSX}).json()


def _tom_tat(bc, gioi_han=50):
    return {'se_ghi': len(bc['se_ghi']), 'giong_nhau': bc['giong_nhau'], 'bo_qua': len(bc['bo_qua']),
            'xung_dot': sum(1 for x in bc['se_ghi'] if x.get('xung_dot')),
            'chi_tiet_ghi': bc['se_ghi'][:gioi_han],
            'chi_tiet_bo_qua': [{'ma': x['ma'], 'loai': x['loai'], 'ly_do': x['ly_do']} for x in bc['bo_qua'][:gioi_han]]}


def _ma_ke_hoach(tdp, md5_nguon, bc):
    goc = json.dumps({'tdp': tdp, 'md5': md5_nguon, 'se_ghi': bc['se_ghi']}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(goc.encode()).hexdigest()


def _ke_hoach_drive(tdp, phia_csdl, drive, thu_muc=None):
    f = DEFAULT_TDP_FILES.get(tdp)
    if not f:
        raise DongBoLoi(422, f'TDP {tdp} chưa có file sheet trên Drive — chưa đẩy được.')
    tt = drive.thong_tin(f['drive_id'])
    if not (tt.get('capabilities') or {}).get('canEdit'):
        raise DongBoLoi(403, f'Service account chưa có quyền sửa file {f["ten_file"]} — chia sẻ quyền Editor rồi thử lại.')
    noi_dung = drive.tai(f['drive_id'])
    md5 = hashlib.md5(noi_dung, usedforsecurity=False).hexdigest()
    if tt.get('md5Checksum') and tt['md5Checksum'] != md5:
        raise DongBoLoi(502, 'File tải về không khớp md5 Drive báo — dừng, thử lại.')
    bc = lap_ke_hoach(phia_csdl, {tdp: doc_sheet_tdp(noi_dung)}, doc_moc(tdp, thu_muc))
    return f, tt, noi_dung, md5, bc


def thu_day_drive(tdp, phia_csdl, drive=None, thu_muc=None):
    """Chế độ thử: chỉ đọc Drive + lập kế hoạch, không ghi gì. Trả tóm tắt diff + ma_ke_hoach để xác nhận ghi."""
    drive = drive or DriveServiceAccount()
    khoa = _khoa_tdp(tdp)
    if not khoa.acquire(blocking=False):
        raise DongBoLoi(409, f'Đang có lượt đẩy sheet {tdp} chạy — đợi xong rồi thử lại.')
    try:
        f, tt, _nd, md5, bc = _ke_hoach_drive(tdp, phia_csdl, drive, thu_muc)
        return {'tdp': tdp, 'ten_file': f['ten_file'], 'modified_time': tt.get('modifiedTime'), 'md5': md5,
                'ma_ke_hoach': _ma_ke_hoach(tdp, md5, bc), **_tom_tat(bc)}
    finally:
        khoa.release()


def _kiem_chi_tiet_lookup(noi_dung):
    """Chi tiết phải còn công thức lookup (không bị ghi giá trị cứng) sau ghi — đếm ô công thức cột Trạng thái/In lại."""
    wb = openpyxl.load_workbook(io.BytesIO(noi_dung), read_only=True, data_only=False)
    try:
        if 'Chi tiết' not in wb.sheetnames:
            return None
        cot, dem = None, 0
        for r, row in enumerate(wb['Chi tiết'].iter_rows(values_only=True), 1):
            if cot is None:
                if r > 5:
                    break
                ten = [chuan(c) for c in row]
                if 'Trạng thái' in ten and 'In lại' in ten:
                    cot = (ten.index('Trạng thái'), ten.index('In lại'))
                continue
            dem += sum(1 for i in cot if isinstance(row[i], str) and row[i].startswith('='))
        return dem
    finally:
        wb.close()


def ghi_day_drive(tdp, phia_csdl, ma_ke_hoach, drive=None, thu_muc=None, luc=None):
    """Chế độ ghi: kiểm lại md5/modifiedTime + ma_ke_hoach khớp lượt thử; lệch → dừng yêu cầu thử lại.
    Ghi bản tạm (sao lưu + kiểm chứng của ghi_that) → upload cùng file ID → tải lại kiểm chứng ô nguồn +
    Chi tiết còn lookup → mới lưu mốc. Trả kết quả kèm md5 trước/sau để router ghi nhật ký hệ thống."""
    drive = drive or DriveServiceAccount()
    thu_muc = Path(thu_muc or os.environ.get('BANIN_DONG_BO_TDP_THU_MUC', THU_MUC_MAC_DINH))
    khoa = _khoa_tdp(tdp)
    if not khoa.acquire(blocking=False):
        raise DongBoLoi(409, f'Đang có lượt đẩy sheet {tdp} chạy — đợi xong rồi thử lại.')
    try:
        f, tt, noi_dung, md5, bc = _ke_hoach_drive(tdp, phia_csdl, drive, thu_muc)
        if _ma_ke_hoach(tdp, md5, bc) != ma_ke_hoach:
            raise DongBoLoi(409, 'Sheet hoặc dữ liệu đã đổi từ lúc xem diff — bấm Đẩy lên Drive để xem diff mới rồi xác nhận lại.')
        if not bc['se_ghi']:
            return {'tdp': tdp, 'da_ghi': 0, 'md5_truoc': md5, 'md5_sau': md5, **_tom_tat(bc),
                    'cau': f'Sheet {f["ten_file"]} đã khớp CSDL — không có ô nào cần ghi.'}
        thu_muc.mkdir(parents=True, exist_ok=True)
        tam = thu_muc / f'{_slug(tdp)}-tam.xlsx'
        tam.write_bytes(noi_dung)
        kq = ghi_that(tam, bc['se_ghi'], thu_muc / 'sao-luu', luc=luc)
        moi = tam.read_bytes()
        sau = drive.cap_nhat(f['drive_id'], moi)
        tai_lai = drive.tai(f['drive_id'])
        md5_sau = hashlib.md5(tai_lai, usedforsecurity=False).hexdigest()
        kiem = doc_sheet_tdp(tai_lai)
        lech = [x for x in bc['se_ghi']
                if (kiem.get(x['ma']) or [{}])[0].get('o', {}).get(x['cot'], {}).get('gia_tri') != x['phia_csdl']]
        if lech:
            raise DongBoLoi(502, f'Đã upload nhưng tải lại kiểm chứng lệch {len(lech)} ô — chưa lưu mốc, kiểm tra file trên Drive ngay.')
        lookup = _kiem_chi_tiet_lookup(tai_lai)
        duong_moc(tdp, thu_muc).write_text(json.dumps(bc['moc_de_xuat'], ensure_ascii=False, indent=1), encoding='utf-8')
        return {'tdp': tdp, 'da_ghi': kq['da_ghi'], 'sao_luu': kq['sao_luu'], 'md5_truoc': md5,
                'md5_sau': sau.get('md5Checksum') or md5_sau, 'modified_time_sau': sau.get('modifiedTime'),
                'o_lookup_chi_tiet': lookup, **_tom_tat(bc),
                'cau': f'Đã đẩy {kq["da_ghi"]} ô lên sheet {f["ten_file"]} và kiểm chứng đạt.'}
    finally:
        khoa.release()


# ------------------------------------------------------------------ kéo sheet → CSDL (hai chiều, 17/12/2026)
def ke_hoach_keo_sheet(tdp, phia_csdl_day_du, sheet, moc=None):
    """Kế hoạch kéo sửa tay trên sheet về CSDL theo mốc lần đồng bộ trước (không ghi gì).

    phia_csdl_day_du = {mã: {cột CSDL: giá trị hiện tại}} cho MỌI thửa của TDP (kể cả trống);
    sheet = doc_sheet_tdp(...). Luật theo từng ô, so với mốc:
    - sheet == CSDL → khớp, gieo/cập nhật mốc.
    - sheet đổi so mốc, CSDL còn bằng mốc (hoặc chưa có mốc mà CSDL trống) → kéo sheet về CSDL.
    - CSDL đổi so mốc, sheet còn bằng mốc → không kéo (lượt đẩy sẽ ghi CSDL lên sheet).
    - cả hai cùng đổi khác nhau → xung đột, DB thắng (Walter chốt 15/12): không kéo, liệt kê.
    - chưa có mốc, cả hai có giá trị khác nhau → xung đột DB thắng như trên.
    - giá trị sheet ngoài danh mục / ô công thức / trùng dòng nguồn → bỏ qua + lý do.
    - 'Tên chủ' không nằm trong kế hoạch kéo (chỉ đẩy CSDL → sheet, xem docstring đầu file).
    → {'se_keo', 'xung_dot', 'bo_qua', 'giong_nhau', 'moc_de_xuat'}; mốc đề xuất chỉ lưu sau khi
    đã áp kéo + đẩy xong (router), để lần sau phân biệt được phía nào vừa sửa."""
    moc_o = dict((moc or {}).get('o') or {})
    moc_moi = dict(moc_o)
    se_keo, xung_dot, bo_qua, giong = [], [], [], 0
    for ma in sorted(sheet):
        dong_ds = sheet[ma]
        if ma not in phia_csdl_day_du:
            continue                       # thửa trên sheet không thuộc TDP/danh sách này — không đoán
        if len(dong_ds) > 1:
            bo_qua.append({'ma': ma, 'loai': 'trung_dong_nguon',
                           'ly_do': f'Thửa {ma} có {len(dong_ds)} dòng nguồn trên sheet — không kéo.'})
            continue
        dong = dong_ds[0]
        for cot_csdl, (cot_sheet, danh_muc) in COT_KEO.items():
            o = dong['o'][cot_sheet]
            tren, csdl = o['gia_tri'], chuan(phia_csdl_day_du[ma].get(cot_csdl))
            khoa = khoa_moc(tdp, ma, cot_sheet)
            chung = {'ma': ma, 'cot_csdl': cot_csdl, 'cot': cot_sheet, 'sheet': dong['sheet'],
                     'dia_chi': o['dia_chi'], 'tren_sheet': tren, 'phia_csdl': csdl, 'moc': moc_o.get(khoa)}
            if o['cong_thuc']:
                bo_qua.append({**chung, 'loai': 'o_cong_thuc', 'ly_do': 'Ô sheet là công thức — không kéo.'})
            elif tren not in danh_muc:
                bo_qua.append({**chung, 'loai': 'gia_tri_la',
                               'ly_do': f'Giá trị trên sheet {tren!r} ngoài danh mục cột {cot_sheet} — không kéo.'})
            elif tren == csdl:
                giong += 1
                moc_moi[khoa] = tren
            elif khoa in moc_o and tren != moc_o[khoa] and csdl == moc_o[khoa]:
                se_keo.append(chung)
                moc_moi[khoa] = tren
            elif khoa not in moc_o and not csdl:
                se_keo.append(chung)       # chưa mốc, CSDL trống: sheet là nơi giữ trạng thái → kéo về
                moc_moi[khoa] = tren
            elif khoa in moc_o and tren == moc_o[khoa]:
                pass                       # chỉ CSDL đổi — lượt đẩy lo, mốc cập nhật ở kế hoạch đẩy
            else:
                xung_dot.append({**chung, 'loai': 'ca_hai_cung_sua',
                                 'ly_do': 'Cả sheet và CSDL cùng đổi khác nhau — DB thắng, giữ giá trị trên web.'})
    return {'se_keo': se_keo, 'xung_dot': xung_dot, 'bo_qua': bo_qua, 'giong_nhau': giong,
            'moc_de_xuat': {'phien_ban': 1, 'o': moc_moi}}


def keo_tu_drive(tdp, phia_csdl_day_du, drive=None, thu_muc=None):
    """Đọc sheet TDP trên Drive + lập kế hoạch kéo về (không ghi CSDL, không lưu mốc — router áp dụng
    rồi đẩy ngược và mới lưu mốc gộp). Trả kế hoạch kèm md5/modified_time của file đã đọc."""
    drive = drive or DriveServiceAccount()
    f = DEFAULT_TDP_FILES.get(tdp)
    if not f:
        raise DongBoLoi(422, f'TDP {tdp} chưa có file sheet trên Drive — chưa đồng bộ được.')
    tt = drive.thong_tin(f['drive_id'])
    noi_dung = drive.tai(f['drive_id'])
    md5 = hashlib.md5(noi_dung, usedforsecurity=False).hexdigest()
    if tt.get('md5Checksum') and tt['md5Checksum'] != md5:
        raise DongBoLoi(502, 'File tải về không khớp md5 Drive báo — dừng, thử lại.')
    kh = ke_hoach_keo_sheet(tdp, phia_csdl_day_du, doc_sheet_tdp(noi_dung), doc_moc(tdp, thu_muc))
    return {'tdp': tdp, 'ten_file': f['ten_file'], 'modified_time': tt.get('modifiedTime'), 'md5': md5, **kh}


def luu_moc(tdp, moc, thu_muc=None):
    """Lưu mốc đồng bộ (sau khi kéo + đẩy đều xong và kiểm chứng đạt)."""
    thu_muc = Path(thu_muc or os.environ.get('BANIN_DONG_BO_TDP_THU_MUC', THU_MUC_MAC_DINH))
    thu_muc.mkdir(parents=True, exist_ok=True)
    duong_moc(tdp, thu_muc).write_text(json.dumps(moc, ensure_ascii=False, indent=1), encoding='utf-8')
