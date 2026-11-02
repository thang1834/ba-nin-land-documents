"""
Google Sheets giả trong bộ nhớ cho test lớp bảng (không mạng): SheetsGia có cùng tên hàm với sheets_rest.SheetsRest (sheets_lay,
sheets_doc, sheets_ghi_gia_tri, sheets_ghi_nhieu, sheets_noi_dong, sheets_cap_nhat). Mô phỏng những điều kiểm thử độ trung thực
26/10/2026 (kho_thu_sheets.py) thấy trên Sheets thật:

- values.append INSERT_ROWS chèn dòng mới KHÔNG mang định dạng / kiểm tra dữ liệu của cột (F-05); OVERWRITE ghi vào dòng sẵn có;
- appendCells bị từ chối (Sheets thật mất dòng khi nhiều người cùng thêm — F-09);
- ghi vào vùng khóa cứng khi không phải chủ / người sửa của vùng → HTTP 400 INVALID_ARGUMENT (F-10); vùng warningOnly ghi được;
- công thức sai dấu phân cách theo locale (vi_VN cần ';') → đọc ra '#ERROR!' (F-08); công thức đúng thì giả không tính, đọc ra trống;
- USER_ENTERED như người gõ: ô TEXT giữ chuỗi, ô khác đọc số / ngày dd/mm/yyyy (F-04); đặt múi giờ Asia/Ho_Chi_Minh lưu thành
  Asia/Saigon (F-07).

Mỗi lời gọi SheetsGia nguyên tử (khóa chung của MayChuSheets) như trên máy chủ thật — test nhiều luồng cùng ghi một bảng.
Bảng mới: locale vi_VN, múi giờ Etc/GMT, một tab 'Trang tính1' (sheetId 0) 1000 × 26 như tài khoản kho. nap_xlsx() dựng bảng từ file
xlsx như Drive chuyển đổi (giá trị, '@' → TEXT, tab ẩn, dòng cố định, dropdown: danh sách → ONE_OF_LIST, INDIRECT/vùng → ONE_OF_RANGE
giữ nguyên công thức — F-01). Không mô phỏng: hạn mức, định dạng hiển thị (FORMATTED_VALUE), sắp xếp, ô gộp.

  ms = MayChuSheets('kho@gmail.com', nguon=lambda fid: mc.files[fid]['noi_dung'])  # bảng chưa biết → dựng từ nội dung Drive giả
  sr = ms.ket_noi('nguoi@gmail.com')       # thay cho SheetsRest(xac_thuc.phien_http())
  ms.truoc_ghi = lambda sid: …             # chen thay đổi của người khác vào giữa lần đọc và lần ghi của lớp bảng
  ms.dem                                   # {'doc': n, 'ghi': n} — kiểm số lời gọi
"""

import copy
import functools
import inspect
import io
import re
import threading
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import range_boundaries

from kho import kieu
from kho.loi import KhoLoiHttp

TAB_MAC_DINH = 'Trang tính1'
_PHAM_VI = re.compile(r'^([A-Za-z]*)(\d*)(?::([A-Za-z]*)(\d*))?$')


def _loi(chi_tiet):
    return KhoLoiHttp(400, 'INVALID_ARGUMENT', chi_tiet)


def tach_a1(a1):
    """"'Tab ''x'''!A2:D" → ('Tab 'x'', (r0, r1, c0, c1)) 0-based, đầu cuối mở = None; 'A1:B2' → (None, …); "'Tab'" → ('Tab', cả bảng)."""
    s = a1.strip()
    ten, pv = None, s
    if s.startswith("'"):
        i, buf = 1, []
        while i < len(s):
            if s[i] == "'":
                if s[i + 1:i + 2] == "'":
                    buf.append("'")
                    i += 2
                    continue
                break
            buf.append(s[i])
            i += 1
        ten, pv = ''.join(buf), s[i + 1:]
        pv = pv[1:] if pv.startswith('!') else pv
    elif '!' in s:
        ten, pv = s.split('!', 1)
    elif not _PHAM_VI.match(s):
        ten, pv = s, ''
    if not pv:
        return ten, (0, None, 0, None)
    m = _PHAM_VI.match(pv)
    if not m:
        raise _loi(f'Unable to parse range: {a1}')
    c0 = kieu.so_cot(m[1]) if m[1] else 0
    r0 = int(m[2]) - 1 if m[2] else 0
    if m[3] is None and m[4] is None:
        return ten, (r0, r0 + 1 if m[2] else None, c0, c0 + 1 if m[1] else None)
    c1 = kieu.so_cot(m[3]) + 1 if m[3] else None
    r1 = int(m[4]) if m[4] else None
    return ten, (r0, r1, c0, c1)


def _sai_dau(f, locale):
    """Công thức dùng sai dấu phân cách của locale (vi_VN: ',' giữa đối số phải là ';')."""
    trong = None
    for i, ch in enumerate(f):
        if trong:
            trong = None if ch == trong else trong
        elif ch in '"\'':
            trong = ch
        elif locale in kieu.LOCALE_CHAM_PHAY and ch == ',' and not (0 < i < len(f) - 1 and f[i - 1].isdigit() and f[i + 1].isdigit()):
            return True
        elif locale not in kieu.LOCALE_CHAM_PHAY and ch == ';':
            return True
    return False


class MayChuSheets:
    def __init__(self, chu='kho@gmail.com', nguon=None):
        self.chu = chu                     # chủ mặc định của bảng (tài khoản kho)
        self.nguon = nguon                 # nguon(file_id) → bytes xlsx | None: bảng chưa có ở đây (vd. tạo qua Drive giả)
        self.bang = {}
        self.dem = {'doc': 0, 'ghi': 0}
        self.truoc_ghi = None
        self._dang_chen = False
        self._so = 0
        self.khoa = threading.RLock()      # mỗi lời gọi API một lượt (_nguyen_tu)

    def so_moi(self):
        self._so += 1
        return self._so

    @staticmethod
    def _tab_moi(sheet_id, title, index, hang=1000, cot=26, an=False, co_dinh=0):
        p = {'sheetId': sheet_id, 'title': title, 'index': index, 'sheetType': 'GRID', 'hidden': an,
             'gridProperties': {'rowCount': hang, 'columnCount': cot, 'frozenRowCount': co_dinh}}
        return {'properties': p, 'o': {}, 'khoa': [], 'meta': [], 'an_cot': {}}

    def tao(self, sheet_id=None, chu=None):
        sheet_id = sheet_id or f'S{self.so_moi()}'
        self.bang[sheet_id] = {'id': sheet_id, 'chu': chu or self.chu, 'meta': [],
                               'properties': {'title': sheet_id, 'locale': 'vi_VN', 'timeZone': 'Etc/GMT'},
                               'tabs': [self._tab_moi(0, TAB_MAC_DINH, 0)]}
        return sheet_id

    def nap_xlsx(self, sheet_id, nguon, chu=None):
        """Dựng bảng từ xlsx như Drive chuyển đổi."""
        b = nguon if isinstance(nguon, (bytes, bytearray)) else Path(nguon).read_bytes()
        wb = openpyxl.load_workbook(io.BytesIO(b))
        self.tao(sheet_id, chu)
        bang = self.bang[sheet_id]
        bang['tabs'] = []
        for i, ws in enumerate(wb.worksheets):
            co_dinh = ws.freeze_panes and int(re.sub(r'\D', '', ws.freeze_panes) or 1) - 1
            tab = self._tab_moi(0 if i == 0 else 1000 + 7919 * i, ws.title, i, max(1000, ws.max_row), max(26, ws.max_column),
                                ws.sheet_state != 'visible', co_dinh or 0)
            bang['tabs'].append(tab)
            for hang in ws.iter_rows():
                for c in hang:
                    o = {}
                    v = c.value
                    if isinstance(v, str) and v.startswith('='):
                        o['f'] = kieu.cong_thuc(v, bang['properties']['locale'])
                    elif isinstance(v, (date, datetime)):
                        o['v'] = kieu.serial(v)
                        o['nf'] = {'type': 'DATE', 'pattern': kieu.MAU_NGAY}
                    elif v is not None:
                        o['v'] = v
                    if c.number_format == '@':
                        o['nf'] = {'type': 'TEXT'}
                    if o:
                        tab['o'][(c.row - 1, c.column - 1)] = o
            for dv in ws.data_validations.dataValidation:
                f1 = str(dv.formula1 or '')
                if dv.type != 'list':
                    continue
                if f1.startswith('"'):
                    dk = {'type': 'ONE_OF_LIST', 'values': [{'userEnteredValue': x.strip()} for x in f1.strip('"').split(',')]}
                else:
                    dk = {'type': 'ONE_OF_RANGE', 'values': [{'userEnteredValue': '=' + f1}]}
                quy_tac = {'condition': dk, 'strict': True, 'showCustomUi': True}
                if dv.prompt:
                    quy_tac['inputMessage'] = dv.prompt
                for vung in str(dv.sqref).split():
                    c0, r0, c1, r1 = range_boundaries(vung)
                    for r in range(r0 - 1, min(r1, tab['properties']['gridProperties']['rowCount'])):
                        for c in range(c0 - 1, c1):
                            tab['o'].setdefault((r, c), {})['dv'] = copy.deepcopy(quy_tac)
        return sheet_id

    def xuat_xlsx(self, sheet_id):
        """Như Drive xuất Google Sheet ra xlsx (files.export): giá trị từng ô theo tab (ô định dạng ngày → ngày), tab ẩn giữ ẩn. Không
        mô phỏng định dạng, dropdown, định dạng có điều kiện. Gắn vào Drive giả: mc.xuat_sheet = ms.xuat_xlsx."""
        with self.khoa:
            bang = self.lay(sheet_id)
            wb = openpyxl.Workbook()
            wb.remove(wb.active)
            for t in sorted(bang['tabs'], key=lambda x: x['properties']['index']):
                ws = wb.create_sheet(t['properties']['title'])
                if t['properties'].get('hidden'):
                    ws.sheet_state = 'hidden'
                for (r, c), o in sorted(t['o'].items()):
                    v = _gia_tri_o(o, bang['properties']['locale'])
                    if v in (None, ''):
                        continue
                    if (o.get('nf') or {}).get('type') == 'DATE' and isinstance(v, (int, float)):
                        v = kieu.tu_serial(v)
                    ws.cell(r + 1, c + 1, v)
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def ket_noi(self, email):
        return SheetsGia(self, email)

    def lay(self, sheet_id):
        if sheet_id not in self.bang:
            if self.nguon is None:
                raise KhoLoiHttp(404, 'NOT_FOUND', f'Requested entity was not found: {sheet_id}')
            b = self.nguon(sheet_id)
            self.nap_xlsx(sheet_id, b) if b else self.tao(sheet_id)
        return self.bang[sheet_id]

    # tiện cho test: nhìn thẳng vào ô
    def o(self, sheet_id, a1):
        ten, (r0, _, c0, _) = tach_a1(a1)
        return _tab(self.lay(sheet_id), ten)['o'].get((r0, c0), {})

    def gia_tri(self, sheet_id, tab):
        return SheetsGia(self, self.chu)._doc_vung(self.lay(sheet_id), _tab(self.lay(sheet_id), tab), (0, None, 0, None))


def _tab(bang, ten=None, sheet_id=None):
    for t in bang['tabs']:
        if (sheet_id is not None and t['properties']['sheetId'] == sheet_id) or (sheet_id is None and ten in (None, t['properties']['title'])):
            return t
    raise _loi(f'Unable to parse range / no sheet: {ten if sheet_id is None else sheet_id}')


def _luoi(tab):
    g = tab['properties']['gridProperties']
    return g['rowCount'], g['columnCount']


def _pham_vi_luoi(tab, gr):
    """GridRange → (r0, r1, c0, c1) cắt theo lưới."""
    h, c = _luoi(tab)
    return (gr.get('startRowIndex', 0), min(gr.get('endRowIndex', h), h), gr.get('startColumnIndex', 0), min(gr.get('endColumnIndex', c), c))


def _gia_tri_o(o, locale):
    if 'f' in o:
        return '#ERROR!' if _sai_dau(o['f'], locale) else None
    return o.get('v')


def _ap_o(o, cell, fields):
    """Áp CellData lên ô theo fields ('*', 'userEnteredValue', 'userEnteredFormat.numberFormat', 'dataValidation'…)."""
    tat = fields.strip() == '*'
    if tat or 'userEnteredValue' in fields:
        o.pop('v', None)
        o.pop('f', None)
        uev = cell.get('userEnteredValue')
        if uev:
            if 'formulaValue' in uev:
                o['f'] = uev['formulaValue']
            else:
                o['v'] = next(iter(uev.values()))
    if tat or 'numberFormat' in fields or re.search(r'userEnteredFormat(?![.(])', fields):
        nf = (cell.get('userEnteredFormat') or {}).get('numberFormat')
        o.pop('nf', None) if nf is None else o.__setitem__('nf', copy.deepcopy(nf))
    if tat or 'textFormat' in fields:
        tf = (cell.get('userEnteredFormat') or {}).get('textFormat')
        o.pop('tf', None) if tf is None else o.__setitem__('tf', copy.deepcopy(tf))
    if tat or 'dataValidation' in fields:
        dv = cell.get('dataValidation')
        o.pop('dv', None) if dv is None else o.__setitem__('dv', copy.deepcopy(dv))


def _dat(d, duong, v):
    k = duong.split('.')
    for x in k[:-1]:
        d = d.setdefault(x, {})
    d[k[-1]] = copy.deepcopy(v)


def _lay_duong(d, duong):
    for x in duong.split('.'):
        d = (d or {}).get(x)
    return d


class SheetsGia:
    def __init__(self, may_chu, email):
        self.mc, self.email = may_chu, email

    # ---------- chung ----------
    def _ghi(self, sheet_id):
        """Trước mỗi lời gọi ghi: đếm, chạy móc truoc_ghi (một lần, không đệ quy), trả bản sao bảng để sửa nguyên tử."""
        self.mc.dem['ghi'] += 1
        if self.mc.truoc_ghi and not self.mc._dang_chen:
            self.mc._dang_chen = True
            try:
                self.mc.truoc_ghi(sheet_id)
            finally:
                self.mc._dang_chen = False
        return copy.deepcopy(self.mc.lay(sheet_id))

    def _xong(self, sheet_id, bang):
        self.mc.bang[sheet_id] = bang

    def _kiem_khoa(self, bang, tab, r0, r1, c0, c1):
        if self.email == bang['chu']:
            return
        for k in tab['khoa']:
            if k.get('warningOnly'):
                continue
            kr0, kr1, kc0, kc1 = _pham_vi_luoi(tab, k['range'])
            if r0 < kr1 and kr0 < r1 and c0 < kc1 and kc0 < c1 and self.email not in (k.get('editors') or {}).get('users', []):
                raise _loi('Bạn đang cố gắng chỉnh sửa ô hoặc đối tượng được bảo vệ.')

    def _doc_vung(self, bang, tab, pv):
        r0, r1, c0, c1 = pv
        h, c = _luoi(tab)
        r1, c1 = min(r1 if r1 is not None else h, h), min(c1 if c1 is not None else c, c)
        hang = []
        for r in range(r0, r1):
            dong = [_gia_tri_o(tab['o'].get((r, x), {}), bang['properties']['locale']) for x in range(c0, c1)]
            while dong and dong[-1] in (None, ''):
                dong.pop()
            hang.append(dong)
        while hang and not hang[-1]:
            hang.pop()
        return [[('' if v is None else v) for v in d] for d in hang]

    def _ghi_o(self, bang, tab, r, c, v, kieu_nhap):
        """Ghi một giá trị kiểu values API: None bỏ qua, '' xóa giá trị, còn lại RAW giữ nguyên / USER_ENTERED như người gõ."""
        if v is None:
            return
        h, cc = _luoi(tab)
        g = tab['properties']['gridProperties']
        g['rowCount'], g['columnCount'] = max(h, r + 1), max(cc, c + 1)     # values API tự nới lưới
        o = tab['o'].setdefault((r, c), {})
        o.pop('v', None)
        o.pop('f', None)
        if v == '':
            return
        if kieu_nhap == 'USER_ENTERED' and isinstance(v, str):
            if v.startswith('='):
                o['f'] = v
                return
            if (o.get('nf') or {}).get('type') != 'TEXT':
                d = kieu.doc_ngay(v) if kieu._NGAY_VN.match(v) else None
                x = kieu._so(v)
                v = kieu.serial(d) if d else x if x is not None else {'TRUE': True, 'FALSE': False}.get(v.upper(), v)
        o['v'] = v

    # ---------- đọc ----------
    def sheets_lay(self, sheet_id, fields=None, ranges=None, include_grid=False):
        self.mc.dem['doc'] += 1
        bang = self.mc.lay(sheet_id)
        muon = {}
        for a1 in ranges or ():
            ten, pv = tach_a1(a1)
            muon.setdefault(_tab(bang, ten)['properties']['sheetId'], []).append(pv)
        sheets = []
        for tab in bang['tabs']:
            sid = tab['properties']['sheetId']
            if ranges and sid not in muon:
                continue
            s = {'properties': copy.deepcopy(tab['properties']), 'protectedRanges': copy.deepcopy(tab['khoa']),
                 'developerMetadata': copy.deepcopy(tab['meta']), 'conditionalFormats': copy.deepcopy(tab.get('dk', []))}
            if ranges or include_grid:
                s['data'] = [self._du_lieu_luoi(bang, tab, pv) for pv in muon.get(sid, [(0, None, 0, None)])]
            sheets.append(s)
        return {'spreadsheetId': sheet_id, 'properties': copy.deepcopy(bang['properties']), 'sheets': sheets,
                'developerMetadata': copy.deepcopy(bang['meta'])}

    def _du_lieu_luoi(self, bang, tab, pv):
        r0, r1, c0, c1 = pv
        co = [k for k in tab['o'] if tab['o'][k]]
        r1 = r1 if r1 is not None else max([r + 1 for r, _ in co] or [r0])
        c1 = c1 if c1 is not None else max([c + 1 for _, c in co] or [c0])
        rows = []
        for r in range(r0, r1):
            vals = []
            for c in range(c0, c1):
                o, x = tab['o'].get((r, c), {}), {}
                if 'f' in o:
                    x['userEnteredValue'] = {'formulaValue': o['f']}
                elif 'v' in o:
                    k = 'stringValue' if isinstance(o['v'], str) else 'boolValue' if isinstance(o['v'], bool) else 'numberValue'
                    x['userEnteredValue'] = {k: o['v']}
                if 'nf' in o:
                    x['userEnteredFormat'] = {'numberFormat': copy.deepcopy(o['nf'])}
                if 'dv' in o:
                    x['dataValidation'] = copy.deepcopy(o['dv'])
                vals.append(x)
            rows.append({'values': vals})
        return {'startRow': r0, 'startColumn': c0, 'rowData': rows}

    def sheets_doc(self, sheet_id, ranges, gia_tri='UNFORMATTED_VALUE', ngay='SERIAL_NUMBER', chieu='ROWS'):
        if (gia_tri, ngay, chieu) != ('UNFORMATTED_VALUE', 'SERIAL_NUMBER', 'ROWS'):
            raise NotImplementedError('Sheets giả chỉ đọc UNFORMATTED_VALUE + SERIAL_NUMBER theo dòng')
        self.mc.dem['doc'] += 1
        bang = self.mc.lay(sheet_id)
        out = []
        for a1 in ranges:
            ten, pv = tach_a1(a1)
            out.append(self._doc_vung(bang, _tab(bang, ten), pv))
        return out

    # ---------- ghi giá trị ----------
    def sheets_ghi_gia_tri(self, sheet_id, vung, gia_tri, kieu_nhap='RAW'):
        return self.sheets_ghi_nhieu(sheet_id, [(vung, gia_tri)], kieu_nhap)

    def sheets_ghi_nhieu(self, sheet_id, du_lieu, kieu_nhap='RAW'):
        bang = self._ghi(sheet_id)
        for vung, gia_tri in du_lieu:
            ten, (r0, _, c0, _) = tach_a1(vung)
            tab = _tab(bang, ten)
            self._kiem_khoa(bang, tab, r0, r0 + len(gia_tri), c0, c0 + max([len(d) for d in gia_tri] or [0]))
            for i, dong in enumerate(gia_tri):
                for j, v in enumerate(dong):
                    self._ghi_o(bang, tab, r0 + i, c0 + j, v, kieu_nhap)
        self._xong(sheet_id, bang)
        return {'spreadsheetId': sheet_id, 'totalUpdatedRows': sum(len(g) for _, g in du_lieu)}

    def sheets_noi_dong(self, sheet_id, vung, gia_tri, kieu_nhap='RAW', chen=True, thu_lai_mang=False):
        """values.append: sau dòng cuối có dữ liệu trong các cột của vùng. chen=True chèn dòng mới (không định dạng — F-05).
        thu_lai_mang: như sheets_rest (bộ nhớ không có lỗi mạng)."""
        bang = self._ghi(sheet_id)
        ten, (r0, _, c0, c1) = tach_a1(vung)
        tab = _tab(bang, ten)
        co = [r for (r, c), o in tab['o'].items() if r >= r0 and c >= c0 and (c1 is None or c < c1) and ('v' in o or 'f' in o)]
        bat_dau, n = (max(co) + 1 if co else r0), len(gia_tri)
        if chen:
            tab['o'] = {((r + n, c) if r >= bat_dau else (r, c)): o for (r, c), o in tab['o'].items()}
            tab['properties']['gridProperties']['rowCount'] += n
        self._kiem_khoa(bang, tab, bat_dau, bat_dau + n, c0, c0 + max([len(d) for d in gia_tri] or [0]))
        for i, dong in enumerate(gia_tri):
            for j, v in enumerate(dong):
                self._ghi_o(bang, tab, bat_dau + i, c0 + j, v, kieu_nhap)
        self._xong(sheet_id, bang)
        rong = max([len(d) for d in gia_tri] or [1])
        ten_q = "'" + tab['properties']['title'].replace("'", "''") + "'"
        return {'spreadsheetId': sheet_id, 'updates': {
            'updatedRange': f'{ten_q}!{kieu.chu_cot(c0)}{bat_dau + 1}:{kieu.chu_cot(c0 + rong - 1)}{bat_dau + n}', 'updatedRows': n}}

    # ---------- batchUpdate ----------
    def sheets_cap_nhat(self, sheet_id, requests, tra_ve=False):
        bang = self._ghi(sheet_id)
        replies = []
        for rq in requests:
            (loai, d), = rq.items()
            ham = getattr(self, f'_rq_{loai}', None)
            if ham is None:
                raise NotImplementedError(f'Sheets giả chưa hỗ trợ {loai}' + (
                    ' — appendCells mất dòng khi nhiều người cùng thêm trên Sheets thật (F-09), dùng sheets_noi_dong'
                    if loai == 'appendCells' else ''))
            replies.append(ham(bang, d) or {})
        self._xong(sheet_id, bang)
        out = {'spreadsheetId': sheet_id, 'replies': replies}
        if tra_ve:
            out['updatedSpreadsheet'] = self.sheets_lay(sheet_id)
        return out

    def _rq_updateSpreadsheetProperties(self, bang, d):
        for f in d['fields'].split(','):
            v = d['properties'].get(f.strip())
            bang['properties'][f.strip()] = 'Asia/Saigon' if v == 'Asia/Ho_Chi_Minh' else v       # F-07: Google lưu tên cũ

    def _rq_addSheet(self, bang, d):
        p = d.get('properties') or {}
        title = p.get('title') or f'Trang tính{len(bang["tabs"]) + 1}'
        if any(t['properties']['title'] == title for t in bang['tabs']):
            raise _loi(f'A sheet with the name "{title}" already exists.')
        sid = p.get('sheetId', 100000 + self.mc.so_moi())
        if any(t['properties']['sheetId'] == sid for t in bang['tabs']):
            raise _loi(f'Duplicate sheet id {sid}')
        g = p.get('gridProperties') or {}
        tab = MayChuSheets._tab_moi(sid, title, p.get('index', len(bang['tabs'])), g.get('rowCount', 1000), g.get('columnCount', 26),
                                    p.get('hidden', False), g.get('frozenRowCount', 0))
        bang['tabs'].append(tab)
        return {'addSheet': {'properties': copy.deepcopy(tab['properties'])}}

    def _rq_updateSheetProperties(self, bang, d):
        tab = _tab(bang, sheet_id=d['properties']['sheetId'])
        for f in d['fields'].split(','):
            _dat(tab['properties'], f.strip(), _lay_duong(d['properties'], f.strip()))

    def _rq_updateCells(self, bang, d):
        if 'start' in d:
            tab = _tab(bang, sheet_id=d['start'].get('sheetId', 0))
            r0, c0 = d['start'].get('rowIndex', 0), d['start'].get('columnIndex', 0)
            rows = d.get('rows') or []
            r1, c1 = r0 + len(rows), c0 + max([len(x.get('values') or []) for x in rows] or [0])
        else:
            tab = _tab(bang, sheet_id=d['range'].get('sheetId', 0))
            r0, r1, c0, c1 = _pham_vi_luoi(tab, d['range'])
            rows = d.get('rows')
        h, cc = _luoi(tab)
        if r1 > h or c1 > cc:
            raise _loi(f'Range ({r0}:{r1}, {c0}:{c1}) exceeds grid limits ({h} × {cc})')
        self._kiem_khoa(bang, tab, r0, r1, c0, c1)
        if rows is None:                                            # không có rows: xóa các trường trong vùng
            for r in range(r0, r1):
                for c in range(c0, c1):
                    if (r, c) in tab['o']:
                        _ap_o(tab['o'][(r, c)], {}, d['fields'])
            return
        for i, row in enumerate(rows):
            for j, cell in enumerate(row.get('values') or []):
                _ap_o(tab['o'].setdefault((r0 + i, c0 + j), {}), cell, d['fields'])

    def _rq_deleteDimension(self, bang, d):
        """Xóa dòng [startIndex, endIndex): ô bên dưới dời lên, lưới bớt dòng (vùng bảo vệ / định dạng có điều kiện không dời theo —
        như values.append chèn dòng của bản giả)."""
        rg = d['range']
        if rg.get('dimension') != 'ROWS':
            raise NotImplementedError('Sheets giả chỉ xóa theo dòng')
        tab = _tab(bang, sheet_id=rg.get('sheetId', 0))
        r0, r1 = rg['startIndex'], rg['endIndex']
        h, cc = _luoi(tab)
        if not 0 <= r0 < r1 <= h:
            raise _loi(f'Invalid deleteDimension range {r0}:{r1} (grid {h} rows)')
        self._kiem_khoa(bang, tab, r0, r1, 0, cc)
        n = r1 - r0
        tab['o'] = {((r - n, c) if r >= r1 else (r, c)): o for (r, c), o in tab['o'].items() if not r0 <= r < r1}
        tab['properties']['gridProperties']['rowCount'] = h - n

    def _rq_repeatCell(self, bang, d):
        tab = _tab(bang, sheet_id=d['range'].get('sheetId', 0))
        r0, r1, c0, c1 = _pham_vi_luoi(tab, d['range'])
        self._kiem_khoa(bang, tab, r0, r1, c0, c1)
        for r in range(r0, r1):
            for c in range(c0, c1):
                _ap_o(tab['o'].setdefault((r, c), {}), d['cell'], d['fields'])

    def _rq_setDataValidation(self, bang, d):
        tab = _tab(bang, sheet_id=d['range'].get('sheetId', 0))
        r0, r1, c0, c1 = _pham_vi_luoi(tab, d['range'])
        self._kiem_khoa(bang, tab, r0, r1, c0, c1)
        for r in range(r0, r1):
            for c in range(c0, c1):
                _ap_o(tab['o'].setdefault((r, c), {}), {'dataValidation': d.get('rule')}, 'dataValidation')

    def _rq_addProtectedRange(self, bang, d):
        pr = copy.deepcopy(d['protectedRange'])
        tab = _tab(bang, sheet_id=pr['range'].get('sheetId', 0))
        pr['protectedRangeId'] = self.mc.so_moi()
        if not pr.get('warningOnly'):
            u = pr.setdefault('editors', {}).setdefault('users', [])
            for e in (bang['chu'], self.email):                     # chủ bảng và người tạo vùng khóa luôn sửa được
                if e not in u:
                    u.append(e)
        tab['khoa'].append(pr)
        return {'addProtectedRange': {'protectedRange': copy.deepcopy(pr)}}

    def _rq_updateProtectedRange(self, bang, d):
        pr = d['protectedRange']
        for tab in bang['tabs']:
            for k in tab['khoa']:
                if k['protectedRangeId'] == pr['protectedRangeId']:
                    if self.email != bang['chu'] and self.email not in (k.get('editors') or {}).get('users', []):
                        raise _loi('Bạn không có quyền sửa vùng được bảo vệ này.')
                    for f in d['fields'].split(','):
                        _dat(k, f.strip(), _lay_duong(pr, f.strip()))
                    return
        raise _loi(f'No protected range with id {pr["protectedRangeId"]}')

    def _rq_addConditionalFormatRule(self, bang, d):
        r = d['rule']
        tab = _tab(bang, sheet_id=r['ranges'][0].get('sheetId', 0))
        tab.setdefault('dk', []).insert(d.get('index', len(tab.get('dk', []))), copy.deepcopy(r))

    def _rq_updateDimensionProperties(self, bang, d):
        rg = d['range']
        tab = _tab(bang, sheet_id=rg.get('sheetId', 0))
        if rg['dimension'] == 'COLUMNS' and 'hiddenByUser' in d['fields']:
            for c in range(rg['startIndex'], rg['endIndex']):
                tab['an_cot'][c] = bool(d['properties'].get('hiddenByUser'))

    def _rq_createDeveloperMetadata(self, bang, d):
        m = copy.deepcopy(d['developerMetadata'])
        m['metadataId'] = self.mc.so_moi()
        vi_tri = m.get('location') or {}
        (_tab(bang, sheet_id=vi_tri['sheetId'])['meta'] if 'sheetId' in vi_tri else bang['meta']).append(m)
        return {'createDeveloperMetadata': {'developerMetadata': copy.deepcopy(m)}}

    def _rq_updateDeveloperMetadata(self, bang, d):
        ids = {f['developerMetadataLookup'].get('metadataId') for f in d['dataFilters']}
        for m in bang['meta'] + [m for t in bang['tabs'] for m in t['meta']]:
            if m['metadataId'] in ids:
                for f in d['fields'].split(','):
                    m[f.strip()] = d['developerMetadata'].get(f.strip())


def _nguyen_tu(ham):
    @functools.wraps(ham)
    def boc(self, *a, **kw):
        with self.mc.khoa:
            return ham(self, *a, **kw)
    return boc


for _ten, _ham in list(vars(SheetsGia).items()):              # mỗi lời gọi API một lượt, như máy chủ thật nhận từng yêu cầu
    if not _ten.startswith('_') and inspect.isfunction(_ham):
        setattr(SheetsGia, _ten, _nguyen_tu(_ham))
