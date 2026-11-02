"""
Lớp bảng Google Sheets (kế hoạch §5.1): đọc / ghi bảng cộng tác theo dòng, không dựng lại cả file. `Bang` gắn với một kết nối
Sheets (sheets_rest.SheetsRest thật hoặc bang_gia.SheetsGia) và người làm (email, máy, việc — ghi vào _NHAT_KY).

Sheets không có ghi có điều kiện, nên theo kiểm thử độ trung thực 26/10/2026 (kho_thu_sheets.py):
 1. Mỗi thao tác đọc cả tab một lượt (values.batchGet: 30 000 dòng × 36 cột ~1–2 s — F-11). Khóa trùng trong bảng → không ghi khóa đó
    (bảng chỉ mục của máy như TRANG_THAI: trung_ghi_dong_dau → ghi vào dòng đầu, cảnh báo dòng thừa).
 2. Dòng có sẵn: máy chỉ ghi cột chu=MAY; cột chu=NGUOI chỉ ghi khi có ky_vong (giá trị người gọi thấy lúc đọc — giao diện), ô đã bị
    đổi ở trình duyệt → bỏ qua, báo xung đột. Dòng mới ghi mọi cột.
 3. Sửa dòng có sẵn: một values.batchUpdate RAW với giá trị có kiểu (kho/kieu.py), rồi đọc lại cột khóa — dòng bị dời (có người xóa /
    chèn / sắp xếp xen giữa) thì ghi lại đúng dòng, trả lại giá trị cũ (theo bản đọc trước khi ghi) cho ô đã ghi nhầm vào dòng của
    khóa khác nếu ô còn đúng giá trị mình vừa ghi (một lượt đọc các ô đó), và báo dòng đã bị ghi nhầm (kq.canh_bao).
 4. Thêm dòng: values.append INSERT_ROWS RAW (chỉ cách này không mất dòng khi nhiều người cùng thêm — F-09), rồi một batchUpdate đặt
    lại định dạng cột và dropdown từ dòng đầu dữ liệu tới hết, và công thức cho các dòng vừa thêm (dòng chèn không mang định dạng —
    F-05; công thức theo locale của bảng — F-08). Có khóa: đọc lại cột khóa ngay trước values.append, bỏ khóa vừa có (máy khác vừa
    thêm). values.append không lũy đẳng nên lỗi mạng / hết giờ đọc không gửi lại mù: đọc lại cột khóa — đủ khóa thì coi như đã thêm,
    chưa có thì gửi lại.
 5. Mỗi ô sửa ở dòng có sẵn ghi một dòng vào tab ẩn _NHAT_KY (giờ, email, máy, việc, tab, khóa, cột, cũ, mới), cũng bằng INSERT_ROWS.
 6. Cấu trúc (tiêu đề tô xanh cột máy / vàng cột người, định dạng, dropdown, cột ẩn, cố định dòng tiêu đề, khóa cứng dòng tiêu đề cho tài khoản kho, cột máy chỉ cảnh
    báo, _NHAT_KY, locale vi_VN) dựng bởi dam_bao_cau_truc(); phiên bản cấu trúc ghi bằng developer metadata gtdd.cau_truc của tab —
    khớp phiên bản thì chỉ tốn một lượt đọc.

Số lời gọi: doc 1 đọc; upsert_theo_khoa 2 đọc + 1 ghi (+1 ghi nhật ký, +thêm dòng); them_dong 1 đọc + 2 ghi (có khóa: +1 đọc cột khóa;
+1 đọc thông tin bảng lần đầu); thay_tab 1 ghi (+1 đọc lần đầu). Thông tin bảng (sheetId, locale) đọc một lần rồi nhớ trong đối tượng.
"""

import json
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime

from kho import kieu
from kho.kieu import CONG_THUC, MAY, NGUOI
from kho.loi import KhoLoi, KhoLoiHttp, KhoMatKetNoi

TAB_NHAT_KY = '_NHAT_KY'
COT_NHAT_KY = ['Thời điểm', 'Email', 'Máy', 'Việc', 'Tab', 'Khóa', 'Cột', 'Cũ', 'Mới']
KHOA_CAU_TRUC = 'gtdd.cau_truc'
MO_TA_TIEU_DE, MO_TA_COT_MAY = 'gtdd:tieu_de', 'gtdd:cot_may:'
MAU_TIEU_DE = {MAY: {'red': 0.839, 'green': 0.894, 'blue': 0.941},     # xanh D6E4F0 / vàng FFF2CC như tiêu đề sổ xlsx
               NGUOI: {'red': 1.0, 'green': 0.949, 'blue': 0.8}}
_TAB_MAC_DINH = re.compile(r'^(Sheet|Trang tính)\d+$')
_TRUONG_TT = ('properties(locale,timeZone),sheets(properties(sheetId,title,hidden,gridProperties),'
              'protectedRanges(protectedRangeId,description,warningOnly,range),developerMetadata(metadataId,metadataKey,metadataValue))')
_TOI_DA_VUNG = 2000                          # số vùng mỗi lời gọi values.batchUpdate (giữ thân lời gọi dưới ~2 MB)


@dataclass(frozen=True)
class BangRef:
    file_id: str
    tab: str
    dong_tieu_de: int = 1                    # số dòng (từ 1) của dòng tiêu đề; dữ liệu từ dòng kế tiếp

    @property
    def a1(self):
        return "'" + self.tab.replace("'", "''") + "'"


@dataclass
class KetQua:
    ghi: list = field(default_factory=list)          # (khóa, cột) đã ghi ở dòng có sẵn
    them: list = field(default_factory=list)         # khóa đã thêm dòng
    khong_doi: list = field(default_factory=list)    # khóa không phải ghi gì
    khong_co: list = field(default_factory=list)     # khóa không có trong bảng (không thêm)
    xung_dot: list = field(default_factory=list)     # {'khoa', 'cot', 'ly_do', 'hien_tai', 'ky_vong'}
    dong_them: tuple | None = None                   # (dòng đầu, dòng cuối) vừa thêm
    canh_bao: list = field(default_factory=list)


def _dong_trong_vung(a1):
    """"'Tab'!A5:AJ6" → (5, 6)."""
    m = re.search(r'!?\$?[A-Za-z]+\$?(\d+)(?::\$?[A-Za-z]+\$?(\d+))?$', a1)
    return int(m[1]), int(m[2] or m[1])


def _o_tu_dong(v):
    """userEnteredValue cho giá trị không khai báo kiểu cột (thay_tab)."""
    if v is None or (isinstance(v, str) and v == ''):
        return {}
    if isinstance(v, bool):
        return {'userEnteredValue': {'boolValue': v}}
    if isinstance(v, (int, float)):
        return {'userEnteredValue': {'numberValue': v}}
    if hasattr(v, 'year'):
        return {'userEnteredValue': {'numberValue': kieu.serial(v)}}
    return {'userEnteredValue': {'stringValue': kieu.chuoi(v)}}


class Bang:
    def __init__(self, sr, ai=None, kho_email=None):
        self.sr, self.ai, self.kho_email = sr, ai, kho_email
        self._tt = {}

    # ---------- thông tin bảng ----------
    def _thong_tin(self, file_id, lam_moi=False):
        if lam_moi or file_id not in self._tt:
            self._tt[file_id] = self.sr.sheets_lay(file_id, fields=_TRUONG_TT)
        return self._tt[file_id]

    def _tab(self, ref, lam_moi=False):
        for s in self._thong_tin(ref.file_id, lam_moi)['sheets']:
            if s['properties']['title'] == ref.tab:
                return s
        return None

    def sheet_id(self, ref):
        s = self._tab(ref) or self._tab(ref, lam_moi=True)
        if s is None:
            raise KhoLoi(f'Bảng {ref.file_id} không có tab "{ref.tab}"')
        return s['properties']['sheetId']

    def locale(self, file_id):
        return self._thong_tin(file_id)['properties'].get('locale', 'vi_VN')

    # ---------- đọc ----------
    def _doc_bang(self, ref):
        """→ (tiêu đề đã chuẩn hóa, [(số dòng, [giá trị…])…] các dòng dữ liệu)."""
        vals = self.sr.sheets_doc(ref.file_id, [ref.a1])[0]
        h = ref.dong_tieu_de
        tieu_de = [kieu.ten_cot(x) for x in (vals[h - 1] if len(vals) >= h else [])]
        return tieu_de, [(h + 1 + i, d) for i, d in enumerate(vals[h:])]

    @staticmethod
    def _vi_tri(tieu_de):
        out = {}
        for i, t in enumerate(tieu_de):
            if t and t not in out:
                out[t] = i
        return out

    def doc(self, ref, cot=(), ngay='date'):
        """→ [dict theo tiêu đề + '_dong' (số dòng trên Sheet)], bỏ dòng trống. Cột có trong `cot` đổi theo kiểu (kieu.gia_tri_doc)."""
        tieu_de, du_lieu = self._doc_bang(ref)
        cd = {c.ten: c for c in cot}
        out = []
        for so, d in du_lieu:
            if all(v in (None, '') for v in d):
                continue
            r = {}
            for i, t in enumerate(tieu_de):
                if t:
                    v = d[i] if i < len(d) else ''
                    r[t] = kieu.gia_tri_doc(v, cd[t], ngay) if t in cd else v
            r['_dong'] = so
            out.append(r)
        return out

    def doc_df(self, ref, cot=()):
        """DataFrame mọi giá trị là chuỗi như pandas.read_excel(dtype=str): ngày 'dd/mm/yyyy', số không '.0', ô trống NaN."""
        import pandas as pd
        dong = self.doc(ref, cot, ngay='chuoi')
        tieu_de = [t for t in self._vi_tri(self._doc_bang(ref)[0])] if not dong else [k for k in dong[0] if k != '_dong']
        return pd.DataFrame([{t: (kieu.chuoi(r.get(t)) or None) for t in tieu_de} for r in dong], columns=tieu_de)

    # ---------- ghi theo khóa ----------
    def upsert_theo_khoa(self, ref, cot, khoa, dong, cot_ghi=None, ky_vong=None, them_moi=False, kiem_lai=True, trung_ghi_dong_dau=False,
                         ky_vong_ca_dong=False):
        """Ghi `dong` (danh sách dict có cột khóa) vào các dòng có sẵn theo khóa. cot_ghi: cột được ghi ở dòng có sẵn (mặc định mọi
        cột MAY trừ khóa và công thức); cột NGUOI phải có ky_vong {khóa: {cột: giá trị lúc đọc}}. them_moi: khóa chưa có thì thêm dòng
        (máy khác vừa thêm cùng khóa → xung đột, không thêm trùng). trung_ghi_dong_dau: khóa trùng trong bảng thì ghi vào dòng đầu và
        cảnh báo dòng thừa thay vì từ chối (bảng chỉ mục mọi cột của máy — TRANG_THAI). ky_vong_ca_dong: mọi cột trong ky_vong của một
        dòng (kể cả cột không ghi) phải còn như lúc đọc, lệch một ô thì không ghi ô nào của dòng đó (xung đột) — ghi quyết theo cả dòng
        đã đọc (bảng rà soát: dòng cũ của hồ sơ OCR lại chỉ đặt Loại bỏ khi mọi ô vẫn bằng giá trị máy đọc, rà soát R4-4)."""
        cd = {c.ten: c for c in cot}
        if cot_ghi is None:
            cot_ghi = [c.ten for c in cot if c.chu == MAY and c.kieu != CONG_THUC and c.ten != khoa]
        ky_vong = ky_vong or {}
        tieu_de, du_lieu = self._doc_bang(ref)
        vt = self._vi_tri(tieu_de)
        thieu = [c for c in [khoa, *cot_ghi] if c not in vt]
        if thieu:
            raise KhoLoi(f'Tab "{ref.tab}" thiếu cột {thieu} — chạy dam_bao_cau_truc trước')
        theo_khoa, trung = {}, {}
        for so, d in du_lieu:
            k = kieu.chuoi(d[vt[khoa]] if vt[khoa] < len(d) else '')
            if k:
                (trung.setdefault(k, [theo_khoa[k][0]]).append(so) if k in theo_khoa else theo_khoa.__setitem__(k, (so, d)))
        kq, can_ghi, moi = KetQua(), [], []
        for d in dong:
            k = kieu.chuoi(d.get(khoa))
            if not k:
                kq.canh_bao.append(f'Dòng không có "{khoa}" — bỏ qua: {d}')
            elif k in trung and not trung_ghi_dong_dau:
                kq.xung_dot.append({'khoa': k, 'cot': khoa, 'ly_do': 'khóa trùng trong bảng — sửa trên Sheet trước'})
            elif k not in theo_khoa:
                (moi if them_moi else kq.khong_co).append(d if them_moi else k)
            else:
                so, hien = theo_khoa[k]
                if k in trung:
                    kq.canh_bao.append(f'Khóa "{k}" trùng trong bảng "{ref.tab}" (dòng {", ".join(map(str, trung[k]))}) — ghi vào dòng '
                                       f'{so}; xóa dòng thừa trên Sheet')
                n_truoc = len(can_ghi) + len(kq.xung_dot)
                if ky_vong_ca_dong:
                    kv = ky_vong.get(k, {})
                    lech = [c for c, v in kv.items() if c in vt and c in cd
                            and not kieu.bang_nhau(hien[vt[c]] if vt[c] < len(hien) else '', v, cd[c])]
                    if lech:
                        kq.xung_dot += [{'khoa': k, 'cot': c, 'ly_do': 'đã được sửa ở trình duyệt', 'ky_vong': kv[c],
                                         'hien_tai': hien[vt[c]] if vt[c] < len(hien) else ''} for c in lech]
                        continue
                for c in cot_ghi:
                    if c not in d:
                        continue
                    cc, kv = cd[c], ky_vong.get(k, {})
                    if cc.chu == NGUOI and c not in kv:
                        raise ValueError(f'Cột người nhập "{c}" ở dòng có sẵn phải kèm ky_vong (giá trị lúc đọc)')
                    cu = hien[vt[c]] if vt[c] < len(hien) else ''
                    if c in kv and not kieu.bang_nhau(cu, kv[c], cc):
                        kq.xung_dot.append({'khoa': k, 'cot': c, 'ly_do': 'đã được sửa ở trình duyệt', 'hien_tai': cu, 'ky_vong': kv[c]})
                    elif not kieu.bang_nhau(cu, d[c], cc):
                        can_ghi.append((k, c, so, kieu.gia_tri_ghi(d[c], cc), cu))
                if len(can_ghi) + len(kq.xung_dot) == n_truoc:
                    kq.khong_doi.append(k)
        if can_ghi:
            self._ghi_o(ref, vt, can_ghi)
            if kiem_lai:
                self._kiem_lai(ref, vt, khoa, can_ghi, kq, theo_khoa, cd)
            kq.ghi = [(k, c) for k, c, *_ in can_ghi]
            self._nhat_ky(ref, [(k, c, cu, v) for k, c, _, v, cu in can_ghi], kq)
        if moi:
            for d in self._them(ref, cd, moi, tieu_de, kq, khoa):
                kq.xung_dot.append({'khoa': kieu.chuoi(d.get(khoa)), 'cot': khoa,
                                    'ly_do': 'máy khác vừa thêm dòng cùng khóa — đọc lại rồi ghi lại'})
        return kq

    def _ghi_o(self, ref, vt, can_ghi):
        """values.batchUpdate: gộp các ô liền nhau cùng dòng thành một vùng."""
        o = sorted(((so, vt[c], '' if v is None else v) for _, c, so, v, _ in can_ghi))
        vung, i = [], 0
        while i < len(o):
            so, c0, _ = o[i]
            j = i
            while j + 1 < len(o) and o[j + 1][0] == so and o[j + 1][1] == o[j][1] + 1:
                j += 1
            vung.append((f'{ref.a1}!{kieu.chu_cot(c0)}{so}', [[x[2] for x in o[i:j + 1]]]))
            i = j + 1
        for a in range(0, len(vung), _TOI_DA_VUNG):
            self.sr.sheets_ghi_nhieu(ref.file_id, vung[a:a + _TOI_DA_VUNG])

    def _cot_khoa(self, ref, vt, khoa):
        """Cột khóa đọc lại (một lượt đọc) → [(số dòng trên Sheet, khóa)] các dòng dữ liệu có khóa."""
        L = kieu.chu_cot(vt[khoa])
        cot_khoa = self.sr.sheets_doc(ref.file_id, [f'{ref.a1}!{L}:{L}'])[0]
        return [(i + 1, k) for i, d in enumerate(cot_khoa) if i >= ref.dong_tieu_de and (k := kieu.chuoi(d[0] if d else ''))]

    def _kiem_lai(self, ref, vt, khoa, can_ghi, kq, theo_khoa=None, cd=None):
        """Đọc lại cột khóa: khóa không còn ở dòng đã ghi → ghi lại đúng dòng mới; ô đã ghi nhầm vào dòng của khóa khác được trả lại giá
        trị của khóa đó theo bản đọc trước khi ghi (theo_khoa); báo dòng bị ghi nhầm."""
        o_dong, khoa_o = {}, {}
        for so, k in self._cot_khoa(ref, vt, khoa):
            o_dong.setdefault(k, so)
            khoa_o[so] = k
        lech = [x for x in can_ghi if o_dong.get(x[0]) != x[2]]
        if not lech:
            return
        ghi_lai = []
        for k, c, so, v, cu in lech:
            if k in o_dong:
                ghi_lai.append((k, c, o_dong[k], v, cu))
            else:
                kq.xung_dot.append({'khoa': k, 'cot': c, 'ly_do': 'dòng không còn trong bảng khi ghi'})
        tra = self._tra_lai(ref, vt, lech, ghi_lai, khoa_o, theo_khoa or {}, cd or {})
        da_tra = {(so, c) for _, c, so, _, _ in tra}
        for so in sorted({x[2] for x in lech}):
            het = all((so, c) in da_tra for _, c, s2, _, _ in lech if s2 == so)
            kq.canh_bao.append(f'Dòng {so} của "{ref.tab}" đổi chỗ trong lúc ghi nên bị ghi nhầm — '
                               + ('đã trả lại giá trị cũ (xem lịch sử phiên bản của Sheet nếu cần)' if het else 'xem lịch sử phiên bản của Sheet'))
        if ghi_lai or tra:
            self._ghi_o(ref, vt, ghi_lai + tra)

    def _tra_lai(self, ref, vt, lech, ghi_lai, khoa_o, theo_khoa, cd):
        """Ô (dòng so, cột c) vừa ghi nhầm — dòng so giờ là của khóa khác có trong bản đọc trước khi ghi — còn đúng giá trị mình vừa
        ghi (một lượt đọc các ô đó: không ai sửa sau) và không thuộc phần ghi lại → [(khóa, cột, dòng, giá trị theo bản đọc, giá trị
        nhầm)] để ghi trả."""
        bi_ghi = {(so, c) for _, c, so, _, _ in ghi_lai}
        ung = []
        for _, c, so, v, _ in lech:
            k2 = khoa_o.get(so)
            if k2 is None or k2 not in theo_khoa or (so, c) in bi_ghi:
                continue
            d2 = theo_khoa[k2][1]
            ung.append((k2, c, so, d2[vt[c]] if vt[c] < len(d2) else '', v))
        if not ung:
            return []
        hien = self.sr.sheets_doc(ref.file_id, [f'{ref.a1}!{kieu.chu_cot(vt[c])}{so}' for _, c, so, _, _ in ung])
        out = []
        for (k2, c, so, cu2, v), o in zip(ung, hien):
            gt = o[0][0] if o and o[0] else ''
            if kieu.bang_nhau(gt, v, cd[c]) if c in cd else kieu.chuoi(gt) == kieu.chuoi(v):
                out.append((k2, c, so, cu2, v))
        return out

    def _nhat_ky(self, ref, thay_doi, kq):
        if not thay_doi:
            return
        ai = self.ai
        luc = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
        dong = [[luc, getattr(ai, 'email', '') or '', getattr(ai, 'may', '') or '', getattr(ai, 'viec', '') or '', ref.tab, k, c,
                 kieu.chuoi(cu), kieu.chuoi(moi)] for k, c, cu, moi in thay_doi]
        vung = f"'{TAB_NHAT_KY}'!A1:{kieu.chu_cot(len(COT_NHAT_KY) - 1)}1"
        try:
            try:
                self.sr.sheets_noi_dong(ref.file_id, vung, dong, thu_lai_mang=True)    # dòng nhật ký trùng vô hại
            except KhoLoiHttp as e:
                if e.status != 400 or self._tab(BangRef(ref.file_id, TAB_NHAT_KY), lam_moi=True) is not None:
                    raise
                self.sr.sheets_cap_nhat(ref.file_id, self._tao_nhat_ky())
                self._tt.pop(ref.file_id, None)
                self.sr.sheets_noi_dong(ref.file_id, vung, dong, thu_lai_mang=True)
        except KhoLoi as e:
            kq.canh_bao.append(f'Không ghi được nhật ký {TAB_NHAT_KY}: {e}')

    @staticmethod
    def _tao_nhat_ky():
        sid = secrets.randbelow(2 ** 31 - 2) + 1
        return [{'addSheet': {'properties': {'sheetId': sid, 'title': TAB_NHAT_KY, 'hidden': True,
                                             'gridProperties': {'rowCount': 1000, 'columnCount': len(COT_NHAT_KY), 'frozenRowCount': 1}}}},
                {'updateCells': {'start': {'sheetId': sid, 'rowIndex': 0, 'columnIndex': 0}, 'fields': 'userEnteredValue',
                                 'rows': [{'values': [{'userEnteredValue': {'stringValue': t}} for t in COT_NHAT_KY]}]}}]

    # ---------- thêm dòng ----------
    def them_dong(self, ref, cot, dong, khoa=None, bo_qua_khoa_da_co=True):
        """Thêm dòng cuối bảng. khoa + bo_qua_khoa_da_co: bỏ dòng có khóa đã có trong bảng hoặc lặp trong `dong` (chạy lại không nhân dòng)."""
        tieu_de, du_lieu = self._doc_bang(ref)
        kq = KetQua()
        if khoa and bo_qua_khoa_da_co:
            vt = self._vi_tri(tieu_de)
            if khoa not in vt:
                raise KhoLoi(f'Tab "{ref.tab}" thiếu cột khóa "{khoa}"')
            da_co = {kieu.chuoi(d[vt[khoa]]) for _, d in du_lieu if vt[khoa] < len(d)}
            loc = []
            for d in dong:
                k = kieu.chuoi(d.get(khoa))
                if k in da_co:
                    kq.khong_doi.append(k)
                else:
                    da_co.add(k)
                    loc.append(d)
            dong = loc
        if dong:
            kq.khong_doi += [kieu.chuoi(d.get(khoa)) for d in self._them(ref, {c.ten: c for c in cot}, dong, tieu_de, kq, khoa)]
        return kq

    def _them(self, ref, cd, dong, tieu_de, kq, khoa=None):
        """values.append các dòng rồi đặt định dạng / công thức. khoa: đọc lại cột khóa ngay trước khi gửi, bỏ dòng có khóa vừa có
        (máy khác vừa thêm); lỗi mạng sau khi gửi thì đọc lại cột khóa: đủ khóa → máy chủ đã chèn, chưa có → gửi lại.
        → [dict bị bỏ vì khóa vừa có]."""
        vt = self._vi_tri(tieu_de)
        thua = sorted({k for d in dong for k in d if not k.startswith('_') and k not in vt})
        if thua:
            raise KhoLoi(f'Tab "{ref.tab}" thiếu cột {thua} — chạy dam_bao_cau_truc trước')
        bo = []
        if khoa:
            da_co = {k for _, k in self._cot_khoa(ref, vt, khoa)}
            bo = [d for d in dong if kieu.chuoi(d.get(khoa)) in da_co]
            dong = [d for d in dong if kieu.chuoi(d.get(khoa)) not in da_co]
            if not dong:
                return bo
        gia_tri = [[(kieu.gia_tri_ghi(d.get(t), cd[t]) if t in cd else (kieu.chuoi(d[t]) if t in d else None)) if t else None
                    for t in tieu_de] for d in dong]
        h, n = ref.dong_tieu_de, len(tieu_de)
        for lan in range(3):
            try:
                kq_noi = self.sr.sheets_noi_dong(ref.file_id, f'{ref.a1}!A{h}:{kieu.chu_cot(n - 1)}{h}', gia_tri)
                r1, r2 = _dong_trong_vung(kq_noi['updates']['updatedRange'])
                break
            except KhoMatKetNoi:
                if not khoa or lan == 2:
                    raise
                o = {k: so for so, k in self._cot_khoa(ref, vt, khoa)}
                co = [o[kieu.chuoi(d.get(khoa))] for d in dong if kieu.chuoi(d.get(khoa)) in o]
                if len(co) == len(dong):
                    r1, r2 = min(co), max(co)                   # máy chủ đã chèn rồi mới mất kết nối: không gửi lại
                    break
                if co:
                    raise KhoLoi(f'Mất kết nối lúc thêm dòng vào "{ref.tab}": {len(co)}/{len(dong)} khóa đã có trên Sheet — kiểm trên '
                                 'Sheet rồi thêm lại phần thiếu') from None
        kq.dong_them = (r1, r2)
        kq.them += [kieu.chuoi(d.get(khoa)) for d in dong] if khoa else []
        sid, locale = self.sheet_id(ref), self.locale(ref.file_id)
        chu = {t: kieu.chu_cot(i) for t, i in vt.items()}
        rq = []
        for t, i in vt.items():
            c = cd.get(t)
            if c is None:
                continue
            vung = {'sheetId': sid, 'startRowIndex': h, 'endRowIndex': r2, 'startColumnIndex': i, 'endColumnIndex': i + 1}
            nf = kieu.dinh_dang(c)
            if nf:
                rq.append({'repeatCell': {'range': vung, 'cell': {'userEnteredFormat': {'numberFormat': nf}},
                                          'fields': 'userEnteredFormat.numberFormat'}})
            if c.ds:
                rq.append({'setDataValidation': {'range': vung, 'rule': _quy_tac_ds(c.ds)}})
            if c.kieu == CONG_THUC:
                rq.append({'updateCells': {'start': {'sheetId': sid, 'rowIndex': r1 - 1, 'columnIndex': i}, 'fields': 'userEnteredValue',
                                           'rows': [{'values': [{'userEnteredValue': {
                                               'formulaValue': kieu.cong_thuc_dong(c.cong_thuc, r, chu, locale)}}]} for r in range(r1, r2 + 1)]}})
        if rq:
            self.sr.sheets_cap_nhat(ref.file_id, rq)
        return bo

    # ---------- xóa dòng ----------
    def xoa_dong(self, ref, khoa, gia_tri, cot):
        """Xóa hẳn dòng có cột `khoa` = `gia_tri` (dòng thừa của bảng cộng tác — nút 🗑 trang Rà soát). Sheets không có xóa có điều
        kiện: đọc cả tab, deleteDimension theo số dòng, đọc lại cột khóa. Dòng bị dời trong lúc xóa (có người xóa / sắp xếp xen giữa)
        nên lỡ xóa dòng của khóa khác → thêm lại dòng đó theo bản đọc trước khi xóa (cuối bảng, định dạng như dòng mới — cot) rồi
        KhoLoi (dòng cần xóa vẫn còn — bấm lại). Nội dung dòng vừa xóa ghi vào _NHAT_KY (cột '(xóa dòng)', cũ = các ô dạng JSON).
        Số lời gọi: 2 đọc + 1 ghi + 1 ghi nhật ký. → (KetQua, {tiêu đề: giá trị} của dòng vừa xóa). KeyError khi không có khóa,
        ValueError khi khóa có ở nhiều dòng."""
        tieu_de, du_lieu = self._doc_bang(ref)
        vt = self._vi_tri(tieu_de)
        if khoa not in vt:
            raise KhoLoi(f'Tab "{ref.tab}" thiếu cột khóa "{khoa}"')
        theo_khoa = {}
        for so, d in du_lieu:
            if k := kieu.chuoi(d[vt[khoa]] if vt[khoa] < len(d) else ''):
                theo_khoa.setdefault(k, []).append((so, d))
        hang = theo_khoa.get(gia_tri, [])
        if not hang:
            raise KeyError(f'Không có dòng {khoa} "{gia_tri}" trong "{ref.tab}"')
        if len(hang) > 1:
            raise ValueError(f'{khoa} "{gia_tri}" có ở {len(hang)} dòng (dòng {", ".join(str(so) for so, _ in hang)} của "{ref.tab}") — '
                             'xóa dòng thừa trên Sheet')
        so, d = hang[0]
        cu = {t: (d[i] if i < len(d) else '') for t, i in vt.items()}
        self.sr.sheets_cap_nhat(ref.file_id, [{'deleteDimension': {'range': {
            'sheetId': self.sheet_id(ref), 'dimension': 'ROWS', 'startIndex': so - 1, 'endIndex': so}}}])
        con = {k for _, k in self._cot_khoa(ref, vt, khoa)}
        kq = KetQua()
        if gia_tri in con:                                  # dòng dời trong lúc xóa: đã xóa dòng của khóa khác
            mat = [k for k, ds in theo_khoa.items() if k != gia_tri and len(ds) == 1 and k not in con]
            dong = [{t: (theo_khoa[k][0][1][i] if i < len(theo_khoa[k][0][1]) else '') for t, i in vt.items()} for k in mat]
            if dong:
                self._them(ref, {c.ten: c for c in cot}, dong, tieu_de, kq, khoa)
            raise KhoLoi(f'Bảng "{ref.tab}" đổi chỗ dòng trong lúc xóa nên đã xóa nhầm dòng {", ".join(mat) or "khác"}'
                         + (' — đã thêm lại dòng đó ở cuối bảng' if dong else '') + f'; dòng {gia_tri} chưa bị xóa, bấm xóa lại')
        self._nhat_ky(ref, [(gia_tri, '(xóa dòng)', json.dumps(cu, ensure_ascii=False, default=str), '')], kq)
        return kq, cu

    # ---------- thay cả tab ----------
    def thay_tab(self, ref, tieu_de, dong, cot=()):
        """Thay toàn bộ nội dung một tab (bảng phụ máy sinh, ví dụ 'Xung đột nguồn'); chưa có tab thì tạo. dong: list[list] theo tieu_de."""
        cd = {c.ten: c for c in cot}
        tab = self._tab(ref)
        h, can_hang, can_cot = ref.dong_tieu_de, ref.dong_tieu_de + len(dong), max(len(tieu_de), 1)
        rq = []
        if tab is None:
            sid = secrets.randbelow(2 ** 31 - 2) + 1
            rq.append({'addSheet': {'properties': {'sheetId': sid, 'title': ref.tab, 'gridProperties': {
                'rowCount': max(1000, can_hang), 'columnCount': max(26, can_cot), 'frozenRowCount': h}}}})
        else:
            sid, g = tab['properties']['sheetId'], tab['properties']['gridProperties']
            if g['rowCount'] < can_hang or g['columnCount'] < can_cot:
                rq.append({'updateSheetProperties': {'properties': {'sheetId': sid, 'gridProperties': {
                    'rowCount': max(g['rowCount'], can_hang), 'columnCount': max(g['columnCount'], can_cot)}},
                    'fields': 'gridProperties.rowCount,gridProperties.columnCount'}})
            rq.append({'updateCells': {'range': {'sheetId': sid}, 'fields': 'userEnteredValue'}})
        hang = [{'values': [{'userEnteredValue': {'stringValue': kieu.ten_cot(t)}} for t in tieu_de]}]
        for d in dong:
            hang.append({'values': [({'userEnteredValue': o} if (o := kieu.o_ghi(v, cd[t])) else {}) if t in cd else _o_tu_dong(v)
                                    for t, v in zip(tieu_de, d)]})
        rq.append({'updateCells': {'start': {'sheetId': sid, 'rowIndex': h - 1, 'columnIndex': 0}, 'fields': 'userEnteredValue', 'rows': hang}})
        rq.append({'repeatCell': {'range': {'sheetId': sid, 'startRowIndex': h - 1, 'endRowIndex': h},
                                  'cell': {'userEnteredFormat': {'textFormat': {'bold': True}}}, 'fields': 'userEnteredFormat.textFormat'}})
        self.sr.sheets_cap_nhat(ref.file_id, rq)
        if tab is None:
            self._tt.pop(ref.file_id, None)

    # ---------- cấu trúc ----------
    def dam_bao_cau_truc(self, ref, cot, phien_ban, khoa_tieu_de=True):
        """Dựng / bổ sung cấu trúc tab theo `cot` (giữ thứ tự cột đang có, cột thiếu thêm vào cuối). Phiên bản đã ghi bằng phien_ban →
        không làm gì (trả False). Người làm chạy (Bước 2 lần đầu) thì Sheets cho chính họ sửa dòng tiêu đề tới khi việc nền máy quản
        trị nhận sở hữu và siết lại (siet_khoa_tieu_de); sau đó đổi phiên bản cấu trúc phải chạy bằng tài khoản kho."""
        tt = self._thong_tin(ref.file_id, lam_moi=True)
        tab = self._tab(ref)
        meta = next((m for m in (tab or {}).get('developerMetadata', []) if m.get('metadataKey') == KHOA_CAU_TRUC), None)
        if meta and meta.get('metadataValue') == str(phien_ban):
            return False
        h, rq = ref.dong_tieu_de, []
        if tab is None:
            ds_tab = tt['sheets']
            if len(ds_tab) == 1 and _TAB_MAC_DINH.match(ds_tab[0]['properties']['title']):
                sid = ds_tab[0]['properties']['sheetId']                     # bảng mới tạo: đổi tên tab mặc định
                rq.append({'updateSheetProperties': {'properties': {'sheetId': sid, 'title': ref.tab}, 'fields': 'title'}})
                g = ds_tab[0]['properties']['gridProperties']
            else:
                sid, g = secrets.randbelow(2 ** 31 - 2) + 1, {'rowCount': 1000, 'columnCount': 26}
                rq.append({'addSheet': {'properties': {'sheetId': sid, 'title': ref.tab, 'gridProperties': dict(g)}}})
            tieu_de, khoa_co = [], []
        else:
            sid, g = tab['properties']['sheetId'], tab['properties']['gridProperties']
            tieu_de = [kieu.ten_cot(x) for x in (self.sr.sheets_doc(ref.file_id, [f'{ref.a1}!{h}:{h}'])[0] or [[]])[0]]
            khoa_co = [k.get('description') or '' for k in tab.get('protectedRanges', [])]
        while tieu_de and not tieu_de[-1]:
            tieu_de.pop()
        vt = self._vi_tri(tieu_de)
        moi = [c.ten for c in cot if c.ten not in vt]
        for i, t in enumerate(moi):
            vt[t] = len(tieu_de) + i
        tong = len(tieu_de) + len(moi)
        if g.get('columnCount', 26) < tong:
            rq.append({'updateSheetProperties': {'properties': {'sheetId': sid, 'gridProperties': {'columnCount': tong}},
                                                 'fields': 'gridProperties.columnCount'}})
        if moi:
            rq.append({'updateCells': {'start': {'sheetId': sid, 'rowIndex': h - 1, 'columnIndex': len(tieu_de)}, 'fields': 'userEnteredValue',
                                       'rows': [{'values': [{'userEnteredValue': {'stringValue': t}} for t in moi]}]}})
        rq.append({'repeatCell': {'range': {'sheetId': sid, 'startRowIndex': h - 1, 'endRowIndex': h, 'startColumnIndex': 0, 'endColumnIndex': tong},
                                  'cell': {'userEnteredFormat': {'textFormat': {'bold': True}}}, 'fields': 'userEnteredFormat.textFormat'}})
        rq.append({'updateSheetProperties': {'properties': {'sheetId': sid, 'gridProperties': {'frozenRowCount': h}},
                                             'fields': 'gridProperties.frozenRowCount'}})
        for c in cot:
            i = vt[c.ten]
            rq.append({'repeatCell': {'range': {'sheetId': sid, 'startRowIndex': h - 1, 'endRowIndex': h, 'startColumnIndex': i, 'endColumnIndex': i + 1},
                                      'cell': {'userEnteredFormat': {'backgroundColor': MAU_TIEU_DE[c.chu]}},
                                      'fields': 'userEnteredFormat.backgroundColor'}})
            vung = {'sheetId': sid, 'startRowIndex': h, 'startColumnIndex': i, 'endColumnIndex': i + 1}
            nf = kieu.dinh_dang(c)
            if nf:
                rq.append({'repeatCell': {'range': vung, 'cell': {'userEnteredFormat': {'numberFormat': nf}}, 'fields': 'userEnteredFormat.numberFormat'}})
            if c.ds:
                rq.append({'setDataValidation': {'range': vung, 'rule': _quy_tac_ds(c.ds)}})
            if c.an:
                rq.append({'updateDimensionProperties': {'range': {'sheetId': sid, 'dimension': 'COLUMNS', 'startIndex': i, 'endIndex': i + 1},
                                                         'properties': {'hiddenByUser': True}, 'fields': 'hiddenByUser'}})
            if c.chu == MAY and MO_TA_COT_MAY + c.ten not in khoa_co:
                rq.append({'addProtectedRange': {'protectedRange': {'range': vung, 'description': MO_TA_COT_MAY + c.ten, 'warningOnly': True}}})
        if khoa_tieu_de and MO_TA_TIEU_DE not in khoa_co:
            pr = {'range': {'sheetId': sid, 'startRowIndex': h - 1, 'endRowIndex': h}, 'description': MO_TA_TIEU_DE, 'warningOnly': False}
            if self.kho_email:
                pr['editors'] = {'users': [self.kho_email]}
            rq.append({'addProtectedRange': {'protectedRange': pr}})
        if not any(s['properties']['title'] == TAB_NHAT_KY for s in tt['sheets']):
            rq += self._tao_nhat_ky()
        p = tt['properties']
        if p.get('locale') != 'vi_VN' or p.get('timeZone') not in ('Asia/Ho_Chi_Minh', 'Asia/Saigon'):
            rq.append({'updateSpreadsheetProperties': {'properties': {'locale': 'vi_VN', 'timeZone': 'Asia/Ho_Chi_Minh'},
                                                       'fields': 'locale,timeZone'}})
        if meta:
            rq.append({'updateDeveloperMetadata': {'dataFilters': [{'developerMetadataLookup': {'metadataId': meta['metadataId']}}],
                                                   'developerMetadata': {'metadataValue': str(phien_ban)}, 'fields': 'metadataValue'}})
        else:
            rq.append({'createDeveloperMetadata': {'developerMetadata': {
                'metadataKey': KHOA_CAU_TRUC, 'metadataValue': str(phien_ban), 'location': {'sheetId': sid}, 'visibility': 'DOCUMENT'}}})
        try:
            self.sr.sheets_cap_nhat(ref.file_id, rq)
        except KhoLoiHttp as e:
            if tab is None or e.status != 400:
                raise
            raise KhoLoi(f'Không nâng được cấu trúc tab "{ref.tab}" lên phiên bản {phien_ban} ({e.ly_do}): dòng tiêu đề đã khóa chỉ cho '
                         'tài khoản kho sửa — chạy lần này trên máy quản trị bằng tài khoản kho (chay_tren_kho.py --vai kho …)') from e
        self._tt.pop(ref.file_id, None)
        return True


def siet_khoa_tieu_de(sr, sheet_id, kho_email):
    """(Token kho, sau khi nhận sở hữu) mọi vùng khóa dòng tiêu đề (gtdd:tieu_de) của bảng chỉ còn tài khoản kho sửa được: Sheets tự
    thêm người tạo vùng khóa vào danh sách người sửa, nên người chạy dam_bao_cau_truc (Bước 2 lần đầu) vẫn sửa được tiêu đề trên web.
    Một lượt đọc, tối đa một lượt ghi. → số vùng đã siết (0 = đã đúng)."""
    d = sr.sheets_lay(sheet_id, fields='sheets(protectedRanges(protectedRangeId,description,warningOnly,editors))')
    rq = []
    for s in d.get('sheets') or []:
        for pr in s.get('protectedRanges') or []:
            if pr.get('description') != MO_TA_TIEU_DE or pr.get('warningOnly'):
                continue
            ed = pr.get('editors') or {}
            if [u.casefold() for u in ed.get('users') or []] != [kho_email.casefold()] or ed.get('groups') or ed.get('domainUsersCanEdit'):
                rq.append({'updateProtectedRange': {'protectedRange': {'protectedRangeId': pr['protectedRangeId'],
                                                                       'editors': {'users': [kho_email]}}, 'fields': 'editors'}})
    if rq:
        sr.sheets_cap_nhat(sheet_id, rq)
    return len(rq)


def _quy_tac_ds(ds):
    return {'condition': {'type': 'ONE_OF_LIST', 'values': [{'userEnteredValue': str(x)} for x in ds]}, 'strict': True, 'showCustomUi': True}


def mo_bang(kho, sr=None):
    """Bang cho người đang đăng nhập của `kho` (cùng phiên HTTP với Drive); sr để thay bằng Sheets giả trong test."""
    if sr is None:
        from kho.sheets_rest import SheetsRest
        sr = SheetsRest(kho.dr.phien)
    return Bang(sr, kho.ai, kho.kho_email)
