"""Vùng chờ hồ sơ chụp từ điện thoại: data/<địa bàn>/tiep_nhan/<YYYY-MM-DD>/<id>/ — mỗi hồ sơ một thư mục với ho_so.json (trạng thái,
trang, mã, sự kiện) + "GCN 1.jpg", "GT 1.jpg"… đã chuẩn hóa (tên theo quy ước ảnh của ocr/ingest), _thu_nho/ (ảnh nhỏ), _xoa/ (ảnh
đã thay / xóa — không xóa byte). Thư mục ngày chính là sổ thu hồ sơ theo ngày: trang Tiếp nhận và báo cáo chỉ đếm ho_so.json.

ho_so.json ghi qua file tạm + os.replace (người đọc luôn thấy bản cũ hoặc bản mới); một tiến trình máy chủ ghi, máy chủ giao diện ghi
qua API cục bộ (khi máy chủ tắt thì gọi thẳng module này). Mỗi lần ghi tăng rev; hàm nhận rev thì từ chối rev cũ (RevCu).

Trạng thái: dang_chup → cho_chuyen (Hoàn tất) → da_chuyen (chuyen.py) | trung | loi_chuyen; huy (người chụp bỏ hồ sơ / máy tính xóa).
11/11/2026 — trang Tiếp nhận sửa hồ sơ: mo_lai (chờ chuyển → đang chụp, cờ 'mo_lai' + sổ _mo_lai.json để điện thoại NÀO đã ghép nối cũng
mở được và chụp lại), doi_thon, xóa / thay / thêm trang từ máy tính khi hồ sơ đã Hoàn tất (giao_dien=True), thu_hoi (da_chuyen → cho_chuyen
sau khi trang Tiếp nhận đã dời thư mục trong ho_so_quet và gỡ kết quả OCR).
13/11/2026 — sửa trang từ máy tính (kế hoạch giai đoạn 2 mục 8): sua_trang (xoay — chỉ ghi 'xoay', đổi GCN ↔ GT, dời trước / sau trong
nhóm), doi_nhom (đổi cả nhóm GCN ↔ GT); thu_hoi trả ảnh đã dọn vào _thung_rac (may_chu/don_vung_cho).
13/11/2026 — chep_gt: một chủ nhiều GCN dùng chung một CCCD — chép các trang GT của hồ sơ khác cùng ngày thành file riêng của hồ sơ
đang chụp, ghi 'gt_chep_tu' (id hồ sơ nguồn).
14/11/2026 — nan_trang: chỉnh 4 góc trang từ máy tính (ghi 'goc' — ảnh gốc không ghi lại, may_chu/nan.py nắn lúc xem / ghép PDF)."""

import hashlib
import json
import os
import secrets
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path

import config
from ocr import ingest

TEP_HO_SO = 'ho_so.json'
THU_MUC_THU_NHO = '_thu_nho'
THU_MUC_XOA = '_xoa'
THU_MUC_CHUYEN = '_chuyen'                 # nơi dựng gói bàn giao (chuyen.py), cùng ổ với ho_so_quet → rename nguyên tử
THU_MUC_THU_HOI = '_thu_hoi'               # thư mục hồ sơ đã chuyển bị thu hồi khỏi ho_so_quet: <giờ>_<id>/<Mã>/ (không xóa)
TEP_MO_LAI = '_mo_lai.json'                # {"ids": [...]}: hồ sơ máy tính mở lại để chụp — điện thoại liệt kê không phải quét mọi ngày
DANG_CHUP, CHO_CHUYEN, DA_CHUYEN, TRUNG, LOI_CHUYEN, HUY = 'dang_chup', 'cho_chuyen', 'da_chuyen', 'trung', 'loi_chuyen', 'huy'
TRANG_THAI = (DANG_CHUP, CHO_CHUYEN, DA_CHUYEN, TRUNG, LOI_CHUYEN, HUY)
CHO = (CHO_CHUYEN, TRUNG, LOI_CHUYEN)      # đã Hoàn tất, chưa vào thư mục quét
TEN_TRANG_THAI = {DANG_CHUP: 'Đang chụp', CHO_CHUYEN: 'Chờ chuyển', DA_CHUYEN: 'Đã chuyển', TRUNG: 'Trùng mã',
                  LOI_CHUYEN: 'Lỗi chuyển', HUY: 'Đã hủy'}
LOAI = ('GCN', 'GT')
CHUA_RO = 'CHUARO'                         # mã tạm khi không đọc được: CHUARO_<YYYYMMDD>_<n> (có chữ số → ingest.ma_tu_thu_muc nhận)
LOI_MA = 'Mã hồ sơ phải có chữ số, không chứa \\ / : * ? " < > |, tối đa 40 ký tự (ví dụ AA 00305474)'


class KhongCo(LookupError):
    """Không có hồ sơ / trang với id này."""


class RevCu(ValueError):
    """rev gửi lên khác rev hiện tại: người khác đã sửa, tải lại rồi làm tiếp."""


class SaiTrangThai(ValueError):
    """Hành động không hợp với trạng thái hiện tại của hồ sơ."""


def _gio(luc=None):
    return (luc or datetime.now()).replace(microsecond=0).isoformat()


def _ghi_json(f, d):
    tam = f.with_name(f'.{f.name}.{os.getpid()}.{threading.get_ident()}.tmp')
    try:
        tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
        for lan in range(5):
            try:
                os.replace(tam, f)
                return
            except PermissionError:
                if lan == 4:
                    raise
                time.sleep(0.1 * (lan + 1))
    finally:
        tam.unlink(missing_ok=True)               # ghi lỗi / 5 lần không đổi tên được: không để file tạm nằm lại (11/11/2026)


_KHOA_GOC = {}                # thư mục vùng chờ (normcase) → RLock dùng chung mọi KhoTam cùng thư mục trong tiến trình
_KHOA_GOC_CHUNG = threading.Lock()


def _khoa_cua(goc):
    k = os.path.normcase(os.path.abspath(str(goc)))
    with _KHOA_GOC_CHUNG:
        return _KHOA_GOC.setdefault(k, threading.RLock())


class KhoTam:
    """Thao tác vùng chờ của MỘT địa bàn (goc = dd['TIEP_NHAN_DIR']). Khóa theo tiến trình cho mọi cập nhật ho_so.json — một khóa cho
    mỗi thư mục vùng chờ, chung mọi bản KhoTam (trang Tiếp nhận tạo bản mới mỗi lần gọi; khóa riêng từng bản thì hai luồng ghi thẳng
    cùng một ho_so.json đè nhau — 10/11/2026)."""

    def __init__(self, goc):
        self.goc = Path(goc)
        self._khoa = _khoa_cua(self.goc)

    # ---------------------------------------------------------------- đường dẫn
    @staticmethod
    def ngay_cua(ho_so_id):
        """id = <YYYYMMDD>_<HHMMSS>_<4 ký tự thiết bị>_<4 hex> → thư mục ngày 'YYYY-MM-DD'."""
        s = str(ho_so_id)
        if len(s) < 8 or not s[:8].isdigit():
            raise KhongCo(f'Mã hồ sơ tiếp nhận không hợp lệ: {s!r}')
        return f'{s[:4]}-{s[4:6]}-{s[6:8]}'

    def thu_muc(self, ho_so_id):
        s = str(ho_so_id)
        if not s or '/' in s or '\\' in s or s.startswith('.') or '..' in s:
            raise KhongCo(f'Mã hồ sơ tiếp nhận không hợp lệ: {s!r}')
        return self.goc / self.ngay_cua(s) / s

    def thu_muc_ngay(self, ngay):
        return self.goc / (ngay.isoformat() if isinstance(ngay, date) else str(ngay))

    # ---------------------------------------------------------------- đọc
    def doc(self, ho_so_id):
        f = self.thu_muc(ho_so_id) / TEP_HO_SO
        try:
            return json.loads(f.read_text(encoding='utf-8'))
        except FileNotFoundError:
            raise KhongCo(f'Không có hồ sơ tiếp nhận {ho_so_id}') from None
        except (OSError, ValueError) as e:        # chữ của hệ điều hành kèm đường dẫn (có tên tài khoản Windows): chỉ vào nhật ký (12/11/2026)
            print(f'[tiếp nhận] hồ sơ {ho_so_id} đọc không được: {type(e).__name__}: {e}', file=sys.stderr)
            raise KhongCo(f'Hồ sơ tiếp nhận {ho_so_id} đọc không được (file hỏng hoặc đang bị chương trình khác giữ) — thử lại; '
                          'lặp lại thì báo người quản trị') from None

    def liet_ke_ngay(self, ngay):
        """Mọi hồ sơ của một ngày (thư mục ngày), xếp theo lúc tạo; file hỏng bỏ qua."""
        d = self.thu_muc_ngay(ngay)
        out = []
        if not d.is_dir():
            return out
        for t in sorted(p for p in d.iterdir() if p.is_dir() and not p.name.startswith(('_', '.'))):
            try:
                out.append(json.loads((t / TEP_HO_SO).read_text(encoding='utf-8')))
            except (OSError, ValueError):
                continue
        return out

    def cac_ngay(self):
        """Các ngày đã có hồ sơ, mới nhất trước."""
        if not self.goc.is_dir():
            return []
        return sorted((p.name for p in self.goc.iterdir() if p.is_dir() and len(p.name) == 10 and p.name[4] == '-'), reverse=True)

    def duong_dan_anh(self, ho_so, trang):
        return self.thu_muc(ho_so['id']) / trang['tep']

    def duong_dan_thu_nho(self, ho_so, trang):
        return self.thu_muc(ho_so['id']) / THU_MUC_THU_NHO / trang['tep']

    @staticmethod
    def trang_cua(ho_so, trang_id):
        for t in ho_so['trang']:
            if t['id'] == trang_id:
                return t
        raise KhongCo(f'Hồ sơ không có trang {trang_id}')

    # ---------------------------------------------------------------- ghi
    def _luu(self, ho_so, su_kien=None, chi_tiet=None, luc=None):
        ho_so['rev'] = int(ho_so.get('rev', 0)) + 1
        ho_so['cap_nhat_luc'] = _gio(luc)
        if su_kien:
            ho_so.setdefault('su_kien', []).append({'luc': ho_so['cap_nhat_luc'], 'loai': su_kien, 'chi_tiet': chi_tiet or {}})
        _ghi_json(self.thu_muc(ho_so['id']) / TEP_HO_SO, ho_so)
        return ho_so

    @staticmethod
    def _bia(ho_so):
        """Dấu vết trang GCN 1 (sha256) — đổi khi chụp mới / chụp lại / xóa trang đầu; None khi chưa có."""
        return next((t['sha256'] for t in ho_so.get('trang', []) if t['loai'] == 'GCN' and t['stt'] == 1), None)

    def _cap_nhat_bia(self, ho_so, bia_cu, giao_dien=False):
        """Trang GCN 1 đổi → bia_rev + 1: kết quả OCR của bìa cũ (ghi_goi_y với bia_rev cũ) bị bỏ, không đè mã của bìa mới. giao_dien
        (máy tính thay / xóa trang bìa): mã đang là mã máy đọc từ bìa CŨ → cần kiểm lại (lý do 'bia_doi') — máy chủ tiếp nhận đang chạy sẽ
        đọc lại và ghi đè, đang tắt thì người kiểm đối chiếu ảnh bìa mới."""
        if self._bia(ho_so) != bia_cu:
            ho_so['bia_rev'] = int(ho_so.get('bia_rev', 0)) + 1
            if giao_dien and ho_so.get('ma_nguon') == 'rapidocr':
                ho_so['can_kiem'], ho_so['ly_do_kiem'] = True, 'bia_doi'

    # ---------------------------------------------------------------- sổ hồ sơ mở lại (điện thoại nào cũng chụp lại được)
    def _doc_mo_lai(self):
        try:
            ids = json.loads((self.goc / TEP_MO_LAI).read_text(encoding='utf-8')).get('ids')
        except (OSError, ValueError, AttributeError):
            return []
        return [i for i in ids if isinstance(i, str)] if isinstance(ids, list) else []

    def _ghi_mo_lai(self, ho_so_id, co):
        ids = [i for i in self._doc_mo_lai() if i != ho_so_id] + ([ho_so_id] if co else [])
        f = self.goc / TEP_MO_LAI
        if ids or f.exists():
            _ghi_json(f, {'ids': ids})

    def ds_mo_lai(self):
        """Hồ sơ máy tính đã mở lại để chụp và còn đang chụp (mọi ngày, mọi điện thoại), mới mở trước."""
        out = []
        for i in reversed(self._doc_mo_lai()):
            try:
                h = self.doc(i)
            except KhongCo:
                continue
            if h.get('mo_lai') and h.get('trang_thai') == DANG_CHUP:
                out.append(h)
        return out

    @staticmethod
    def _kiem_rev(ho_so, rev):
        if rev is not None and int(rev) != int(ho_so.get('rev', 0)):
            raise RevCu('Hồ sơ vừa được sửa ở nơi khác — tải lại rồi làm tiếp')

    def tao_ho_so(self, thon, thiet_bi, dia_ban, luc=None):
        """Hồ sơ mới ở trạng thái đang chụp. thon đã kiểm hợp lệ (config.loi_don_vi) bởi bên gọi; thiet_bi = {'id', 'ten'}."""
        luc = luc or datetime.now()
        tb = ''.join(ch for ch in str(thiet_bi.get('id', '')) if ch.isalnum())[:4] or 'xxxx'
        with self._khoa:
            while True:
                hid = f'{luc:%Y%m%d_%H%M%S}_{tb}_{secrets.token_hex(2)}'
                d = self.thu_muc(hid)
                if not d.exists():
                    break
            (d / THU_MUC_THU_NHO).mkdir(parents=True)
            ho_so = {'id': hid, 'dia_ban': dia_ban, 'thon': config.ten_don_vi(thon),
                     'thiet_bi': {'id': thiet_bi.get('id', ''), 'ten': thiet_bi.get('ten', '')},
                     'tao_luc': _gio(luc), 'cap_nhat_luc': _gio(luc), 'rev': 0, 'trang_thai': DANG_CHUP,
                     'ma': None, 'ma_goi_y': None, 'can_kiem': None, 'ma_ung_vien': [], 'ma_diem': None, 'ma_nguon': None,
                     'ly_do_kiem': '', 'bia_rev': 0,
                     'trang': [], 'op': {}, 'chuyen': None, 'su_kien': []}
            return self._luu(ho_so, 'tao', {'thon': ho_so['thon']}, luc)

    def them_trang(self, ho_so_id, loai, jpeg, rong, cao, op, thay=None, luc=None, giao_dien=False):
        """Lưu một trang (jpeg đã chuẩn hóa) → (trang, ho_so, moi). Cùng op gửi lại → trả trang đã có, không ghi gì (moi=False).
        thay = id trang cần thay (Chụp lại): file cũ vào _xoa/, trang mới giữ stt cũ. Hồ sơ không còn đang chụp → SaiTrangThai — trừ
        giao_dien=True (trang Tiếp nhận thay / thêm trang bằng file từ máy tính): nhận cả hồ sơ đã Hoàn tất chưa chuyển (CHO)."""
        loai = str(loai).upper()
        if loai not in LOAI:
            raise ValueError('Loại trang phải là GCN hoặc GT')
        from may_chu import anh as ANH
        from may_chu import cat_giay as CAT
        goc = jpeg
        jpeg, rong, cao, cat = CAT.cat_trang(jpeg, loai, rong, cao)   # config.MAY_CHU_CAT_GIAY: trang GCN cắt theo tờ giấy (13/11/2026)
        canh_bao = ANH.cham_anh(jpeg, loai, rong, cao)     # lời nhắc chụp lại (ít điểm ảnh, mờ, tối) — đo ngoài khóa
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            if op in ho_so['op']:
                return self.trang_cua(ho_so, ho_so['op'][op]), ho_so, False
            if ho_so['trang_thai'] != DANG_CHUP and not (giao_dien and ho_so['trang_thai'] in CHO):
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()}, không nhận thêm trang')
            d = self.thu_muc(ho_so_id)
            bia_cu = self._bia(ho_so)
            if thay:
                cu = self.trang_cua(ho_so, thay)
                self._dua_vao_xoa(d, cu)
                ho_so['trang'] = [t for t in ho_so['trang'] if t['id'] != thay]
                ho_so['op'] = {k: v for k, v in ho_so['op'].items() if v != thay}
                stt, tep = cu['stt'], cu['tep']
                if cu['loai'] != loai:
                    stt = 1 + max((t['stt'] for t in ho_so['trang'] if t['loai'] == loai), default=0)
                    tep = f'{loai} {stt}.jpg'
            else:
                stt = 1 + max((t['stt'] for t in ho_so['trang'] if t['loai'] == loai), default=0)
                tep = f'{loai} {stt}.jpg'
            tam = d / f'.{tep}.part'
            tam.write_bytes(jpeg)
            os.replace(tam, d / tep)
            (d / THU_MUC_THU_NHO).mkdir(exist_ok=True)
            tam_nho = d / THU_MUC_THU_NHO / f'.{tep}.part'
            tam_nho.write_bytes(ANH.thu_nho(jpeg))
            os.replace(tam_nho, d / THU_MUC_THU_NHO / tep)   # /thu-nho không thấy ảnh ghi dở (11/11/2026)
            trang = {'id': f't{secrets.token_hex(3)}', 'loai': loai, 'stt': stt, 'tep': tep,
                     'sha256': hashlib.sha256(jpeg).hexdigest(), 'kich_thuoc': len(jpeg), 'rong': rong, 'cao': cao, 'op': op,
                     'luc': _gio(luc)}
            if canh_bao:
                trang['canh_bao'] = canh_bao
            if cat is not None:
                trang['cat'] = cat
                if cat['ok']:
                    (d / CAT.ten_goc(tep)).write_bytes(goc)
            ho_so['trang'].append(trang)
            ho_so['trang'].sort(key=lambda t: (LOAI.index(t['loai']), t['stt']))
            ho_so['op'][op] = trang['id']
            self._cap_nhat_bia(ho_so, bia_cu, giao_dien)
            self._luu(ho_so, 'trang', {'loai': loai, 'stt': stt, 'thay': thay, **({'boi': 'giao_dien'} if giao_dien else {})}, luc)
            return trang, ho_so, True

    def _dua_vao_xoa(self, d, trang):
        (d / THU_MUC_XOA).mkdir(exist_ok=True)
        nguon = d / trang['tep']
        if nguon.exists():
            os.replace(nguon, d / THU_MUC_XOA / f'{Path(trang["tep"]).stem}_{trang["id"]}.jpg')
        goc = d / f'{Path(trang["tep"]).stem}.goc.jpg'           # ảnh gốc trước khi cắt theo giấy (cat_giay.ten_goc)
        if goc.exists():
            os.replace(goc, d / THU_MUC_XOA / f'{Path(trang["tep"]).stem}_{trang["id"]}.goc.jpg')
        tn = d / THU_MUC_THU_NHO / trang['tep']
        if tn.exists():
            tn.unlink()

    def xoa_trang(self, ho_so_id, trang_id, luc=None, giao_dien=False):
        """Bỏ một trang (ảnh vào _xoa/), đánh lại stt liên tục của loại đó (đổi tên file theo stt mới). giao_dien=True (trang Tiếp nhận):
        nhận cả hồ sơ đã Hoàn tất chưa chuyển, nhưng hồ sơ đó phải còn ít nhất một trang GCN (không thì không dựng được PDF khi chuyển)."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            da_xong = giao_dien and ho_so['trang_thai'] in CHO
            if ho_so['trang_thai'] != DANG_CHUP and not da_xong:
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()}, không bỏ trang được')
            trang = self.trang_cua(ho_so, trang_id)
            if da_xong and trang['loai'] == 'GCN' and sum(1 for t in ho_so['trang'] if t['loai'] == 'GCN') <= 1:
                raise SaiTrangThai('Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN — thay trang này bằng file, hoặc Mở lại để chụp')
            d = self.thu_muc(ho_so_id)
            bia_cu = self._bia(ho_so)
            self._dua_vao_xoa(d, trang)
            ho_so['trang'] = [t for t in ho_so['trang'] if t['id'] != trang_id]
            ho_so['op'] = {k: v for k, v in ho_so['op'].items() if v != trang_id}
            self._danh_lai_stt(d, ho_so, trang['loai'])
            self._cap_nhat_bia(ho_so, bia_cu, giao_dien)
            if not any(t['loai'] == 'GT' for t in ho_so['trang']):
                ho_so.pop('gt_chep_tu', None)              # bỏ hết trang GT đã chép: hồ sơ không còn GT của hồ sơ kia
            return self._luu(ho_so, 'xoa_trang', {'loai': trang['loai'], 'stt': trang['stt'], **({'boi': 'giao_dien'} if giao_dien else {})}, luc)

    def _danh_lai_stt(self, d, ho_so, loai):
        cac = sorted((t for t in ho_so['trang'] if t['loai'] == loai), key=lambda t: t['stt'])
        doi = [(t, i) for i, t in enumerate(cac, 1) if t['stt'] != i]
        for t, _ in doi:                                   # hai lượt qua tên tạm để không đè nhau
            os.replace(d / t['tep'], d / f'.{t["id"]}.doi')
            tn = d / THU_MUC_THU_NHO / t['tep']
            if tn.exists():
                os.replace(tn, d / THU_MUC_THU_NHO / f'.{t["id"]}.doi')
            if (d / f'{Path(t["tep"]).stem}.goc.jpg').exists():      # ảnh gốc trước khi cắt theo giấy đi theo trang
                os.replace(d / f'{Path(t["tep"]).stem}.goc.jpg', d / f'.{t["id"]}.goc.doi')
        for t, i in doi:
            t['stt'], t['tep'] = i, f'{loai} {i}.jpg'
            os.replace(d / f'.{t["id"]}.doi', d / t['tep'])
            if (d / f'.{t["id"]}.goc.doi').exists():
                os.replace(d / f'.{t["id"]}.goc.doi', d / f'{loai} {i}.goc.jpg')
            if (d / THU_MUC_THU_NHO / f'.{t["id"]}.doi').exists():
                os.replace(d / THU_MUC_THU_NHO / f'.{t["id"]}.doi', d / THU_MUC_THU_NHO / t['tep'])

    # ---------------------------------------------------------------- sửa trang từ máy tính (13/11/2026, kế hoạch giai đoạn 2 mục 8)
    VIEC_TRANG = ('xoay_trai', 'xoay_phai', 'doi_loai', 'len', 'xuong')

    def _xep_lai(self, d, ho_so, moi):
        """moi = {id trang: (loại, stt)} cho MỌI trang → đổi tên file (ảnh + ảnh nhỏ + ảnh gốc trước khi cắt theo giấy "<tên>.goc.jpg") theo
        vị trí mới, hai lượt qua tên tạm để không đè nhau."""
        doi = [t for t in ho_so['trang'] if (t['loai'], t['stt']) != moi[t['id']]]
        for t in doi:
            os.replace(d / t['tep'], d / f'.{t["id"]}.doi')
            tn = d / THU_MUC_THU_NHO / t['tep']
            if tn.exists():
                os.replace(tn, d / THU_MUC_THU_NHO / f'.{t["id"]}.doi')
            if (d / f'{Path(t["tep"]).stem}.goc.jpg').exists():
                os.replace(d / f'{Path(t["tep"]).stem}.goc.jpg', d / f'.{t["id"]}.goc.doi')
        for t in doi:
            t['loai'], t['stt'] = moi[t['id']]
            t['tep'] = f'{t["loai"]} {t["stt"]}.jpg'
            os.replace(d / f'.{t["id"]}.doi', d / t['tep'])
            if (d / f'.{t["id"]}.goc.doi').exists():
                os.replace(d / f'.{t["id"]}.goc.doi', d / f'{Path(t["tep"]).stem}.goc.jpg')
            if (d / THU_MUC_THU_NHO / f'.{t["id"]}.doi').exists():
                os.replace(d / THU_MUC_THU_NHO / f'.{t["id"]}.doi', d / THU_MUC_THU_NHO / t['tep'])
        ho_so['trang'].sort(key=lambda t: (LOAI.index(t['loai']), t['stt']))

    def _ho_so_sua_duoc(self, ho_so_id, rev):
        ho_so = self.doc(ho_so_id)
        self._kiem_rev(ho_so, rev)
        if ho_so['trang_thai'] != DANG_CHUP and ho_so['trang_thai'] not in CHO:
            raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()} — không sửa trang được (Thu hồi trước)')
        return ho_so

    @staticmethod
    def _con_gcn(ho_so, moi):
        if ho_so['trang_thai'] in CHO and not any(l == 'GCN' for l, _ in moi.values()):
            raise SaiTrangThai('Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN')

    def sua_trang(self, ho_so_id, trang_id, viec, rev=None, luc=None):
        """Trang Tiếp nhận sửa một trang của hồ sơ chưa chuyển (đang chụp / đã Hoàn tất): xoay_trai / xoay_phai (ghi 'xoay' 0/90/180/270
        theo chiều kim đồng hồ — ảnh không ghi lại, áp lúc xem và lúc ghép PDF, như Bá Nin Quét), doi_loai (GCN ↔ GT, vào cuối loại kia),
        len / xuong (đổi chỗ với trang liền trước / sau cùng loại). Trang GCN 1 đổi → bia_rev + 1 (máy chủ đọc lại mã)."""
        if viec not in self.VIEC_TRANG:
            raise ValueError('Việc sửa trang không hợp lệ')
        with self._khoa:
            ho_so = self._ho_so_sua_duoc(ho_so_id, rev)
            t = self.trang_cua(ho_so, trang_id)
            if viec.startswith('xoay'):
                t['xoay'] = (int(t.get('xoay', 0)) + (90 if viec == 'xoay_phai' else 270)) % 360
                return self._luu(ho_so, 'xoay_trang', {'loai': t['loai'], 'stt': t['stt'], 'xoay': t['xoay'], 'boi': 'giao_dien'}, luc)
            moi = {x['id']: (x['loai'], x['stt']) for x in ho_so['trang']}
            cung = sorted((x for x in ho_so['trang'] if x['loai'] == t['loai']), key=lambda x: x['stt'])
            if viec == 'doi_loai':
                khac = 'GT' if t['loai'] == 'GCN' else 'GCN'
                for i, x in enumerate(x for x in cung if x['id'] != trang_id):
                    moi[x['id']] = (t['loai'], i + 1)
                moi[trang_id] = (khac, 1 + sum(1 for x in ho_so['trang'] if x['loai'] == khac))
            else:
                i = cung.index(t)
                j = i - 1 if viec == 'len' else i + 1
                if not 0 <= j < len(cung):
                    raise SaiTrangThai('Trang này đã ở ' + ('đầu' if viec == 'len' else 'cuối') + f' nhóm {t["loai"]}')
                moi[trang_id], moi[cung[j]['id']] = (t['loai'], cung[j]['stt']), (t['loai'], t['stt'])
            self._con_gcn(ho_so, moi)
            bia_cu = self._bia(ho_so)
            self._xep_lai(self.thu_muc(ho_so_id), ho_so, moi)
            self._cap_nhat_bia(ho_so, bia_cu, True)
            return self._luu(ho_so, 'sua_trang', {'viec': viec, 'trang': trang_id, 'boi': 'giao_dien'}, luc)

    def nan_trang(self, ho_so_id, trang_id, goc, rev=None, luc=None):
        """Chỉnh 4 góc (14/11/2026): ghi trang['goc'] (0–1 theo ảnh gốc, nan.kiem_goc) — ảnh gốc giữ nguyên, nắn lúc xem và lúc ghép PDF;
        goc=None bỏ nắn (Lấy lại ảnh gốc). Trang GCN 1 đổi hình → bia_rev + 1 (máy chủ đọc lại mã từ bìa đã nắn); mã đang là mã máy đọc
        thì cần kiểm lại, lý do 'bia_doi' (như thay trang bìa từ máy tính)."""
        from may_chu import nan
        goc = None if goc is None else nan.kiem_goc(goc)
        with self._khoa:
            ho_so = self._ho_so_sua_duoc(ho_so_id, rev)
            t = self.trang_cua(ho_so, trang_id)
            if goc is None:
                t.pop('goc', None)
            else:
                t['goc'] = goc
            if t['loai'] == 'GCN' and t['stt'] == 1:
                ho_so['bia_rev'] = int(ho_so.get('bia_rev', 0)) + 1
                if ho_so.get('ma_nguon') == 'rapidocr':
                    ho_so['can_kiem'], ho_so['ly_do_kiem'] = True, 'bia_doi'
            return self._luu(ho_so, 'nan_trang', {'loai': t['loai'], 'stt': t['stt'], 'goc': goc, 'boi': 'giao_dien'}, luc)

    def doi_nhom(self, ho_so_id, rev=None, luc=None):
        """Đổi chỗ cả nhóm: mọi trang GCN thành GT và ngược lại, giữ thứ tự trong nhóm (người chụp chụp GT vào mục GCN và ngược lại)."""
        with self._khoa:
            ho_so = self._ho_so_sua_duoc(ho_so_id, rev)
            if not ho_so['trang']:
                raise SaiTrangThai('Hồ sơ chưa có trang nào')
            moi = {t['id']: ('GT' if t['loai'] == 'GCN' else 'GCN', t['stt']) for t in ho_so['trang']}
            self._con_gcn(ho_so, moi)
            bia_cu = self._bia(ho_so)
            self._xep_lai(self.thu_muc(ho_so_id), ho_so, moi)
            self._cap_nhat_bia(ho_so, bia_cu, True)
            return self._luu(ho_so, 'doi_nhom', {'boi': 'giao_dien'}, luc)

    # ---------------------------------------------------------------- dùng GT của hồ sơ khác (13/11/2026)
    def nguon_gt(self, ho_so_id):
        """Hồ sơ lấy được GT cho ho_so_id: cùng ngày, cùng địa bàn, chưa hủy, có trang GT, không phải chính nó — mới nhất trước."""
        dich = self.doc(ho_so_id)
        return sorted((h for h in self.liet_ke_ngay(self.ngay_cua(ho_so_id))
                       if h['id'] != ho_so_id and h.get('trang_thai') != HUY and h.get('dia_ban') == dich.get('dia_ban')
                       and any(t['loai'] == 'GT' for t in h.get('trang', []))),
                      key=lambda h: h.get('tao_luc', ''), reverse=True)

    def chep_gt(self, ho_so_id, nguon_id, rev=None, luc=None):
        """Một chủ nhiều GCN cùng một CCCD: chép mọi trang GT của hồ sơ nguon_id thành file riêng của hồ sơ ho_so_id (ảnh + ảnh nhỏ,
        GT 1…n theo thứ tự trang nguồn, sha256 tính lại), ghi 'gt_chep_tu' = nguon_id + sự kiện 'chep_gt'. Từ chối (SaiTrangThai) khi hồ
        sơ đích không đang chụp / đã có GT, nguồn là chính nó / khác ngày / khác địa bàn / đã hủy / không có GT. Gọi lại với cùng nguồn
        (điện thoại gửi lại vì mất mạng) → trả hồ sơ, không chép lần hai."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            co_gt = any(t['loai'] == 'GT' for t in ho_so['trang'])
            if co_gt and ho_so.get('gt_chep_tu') == nguon_id:
                return ho_so
            self._kiem_rev(ho_so, rev)
            if ho_so['trang_thai'] != DANG_CHUP:
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()}, không chép GT vào được')
            if co_gt:
                raise SaiTrangThai('Hồ sơ này đã có trang GT — xóa các trang GT đang có trước nếu muốn dùng GT của hồ sơ khác')
            if nguon_id == ho_so_id:
                raise SaiTrangThai('Chọn một hồ sơ khác để lấy GT')
            nguon = self.doc(nguon_id)
            if self.ngay_cua(nguon_id) != self.ngay_cua(ho_so_id):
                raise SaiTrangThai('Chỉ dùng được GT của hồ sơ chụp cùng ngày')
            if nguon.get('dia_ban') != ho_so.get('dia_ban'):
                raise SaiTrangThai('Chỉ dùng được GT của hồ sơ cùng địa bàn')
            if nguon.get('trang_thai') == HUY:
                raise SaiTrangThai('Hồ sơ lấy GT đã bị hủy — chọn hồ sơ khác')
            cac = sorted((t for t in nguon['trang'] if t['loai'] == 'GT'), key=lambda t: t['stt'])
            if not cac:
                raise SaiTrangThai('Hồ sơ được chọn chưa có trang GT — chọn hồ sơ khác')
            d, d_nguon = self.thu_muc(ho_so_id), self.thu_muc(nguon_id)
            (d / THU_MUC_THU_NHO).mkdir(exist_ok=True)
            for i, t in enumerate(cac, 1):
                try:
                    jpeg = (d_nguon / t['tep']).read_bytes()
                except OSError:
                    raise KhongCo(f'Hồ sơ được chọn thiếu ảnh GT trang {t["stt"]} — chọn hồ sơ khác hoặc chụp GT') from None
                try:
                    nho = (d_nguon / THU_MUC_THU_NHO / t['tep']).read_bytes()
                except OSError:
                    from may_chu import anh as ANH
                    nho = ANH.thu_nho(jpeg)
                tep = f'GT {i}.jpg'
                for dich, du_lieu in ((d / tep, jpeg), (d / THU_MUC_THU_NHO / tep, nho)):
                    tam = dich.with_name(f'.{tep}.part')
                    tam.write_bytes(du_lieu)
                    os.replace(tam, dich)
                op = f'chep-{nguon_id}-{t["id"]}'
                trang = {'id': f't{secrets.token_hex(3)}', 'loai': 'GT', 'stt': i, 'tep': tep, 'sha256': hashlib.sha256(jpeg).hexdigest(),
                         'kich_thuoc': len(jpeg), 'rong': t.get('rong'), 'cao': t.get('cao'), 'op': op, 'luc': _gio(luc)}
                if t.get('canh_bao'):
                    trang['canh_bao'] = t['canh_bao']
                ho_so['trang'].append(trang)
                ho_so['op'][op] = trang['id']
            ho_so['trang'].sort(key=lambda t: (LOAI.index(t['loai']), t['stt']))
            ho_so['gt_chep_tu'] = nguon_id
            return self._luu(ho_so, 'chep_gt', {'tu': nguon_id, 'ma': nguon.get('ma'), 'so_trang': len(cac)}, luc)

    def ghi_goi_y(self, ho_so_id, ma, can_kiem, ung_vien, diem=None, luc=None, ly_do='', bia_rev=None):
        """Kết quả RapidOCR cho trang GCN đầu: đặt mã nếu chưa có mã do tay đặt; luôn ghi ma_goi_y / ứng viên / ly_do_kiem.
        bia_rev (đợt A): số bìa lúc gửi OCR — bìa đã đổi trong lúc OCR chạy (chụp lại / xóa trang đầu) thì bỏ kết quả, trả hồ sơ nguyên.
        Mã OCR trùng với hồ sơ khác trong ngày (chưa hủy / chưa chuyển) → cả hai cần kiểm, lý do 'trung_ngay'."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            if bia_rev is not None and int(bia_rev) != int(ho_so.get('bia_rev', 0)):
                return ho_so
            ho_so['ma_goi_y'], ho_so['ma_ung_vien'], ho_so['ma_diem'] = ma, list(ung_vien or []), diem
            ho_so['ly_do_kiem'] = ly_do or ('khong_doc_duoc' if not ma else '')
            if ho_so['ma_nguon'] not in ('tay_dien_thoai', 'tay_giao_dien') and ho_so['trang_thai'] in (DANG_CHUP, CHO_CHUYEN):
                ma_sach = ingest.ma_tu_thu_muc(ma) if ma else ''
                ho_so['ma'] = ma_sach or None
                ho_so['can_kiem'] = bool(can_kiem) or not ma_sach
                ho_so['ma_nguon'] = 'rapidocr' if ma_sach else None
                if ma_sach:
                    self._danh_dau_trung_ngay(ho_so, ma_sach, luc)
            return self._luu(ho_so, 'goi_y_ma', {'ma': ma, 'can_kiem': bool(ho_so['can_kiem']), 'ung_vien': list(ung_vien or []),
                                                 'ly_do': ho_so['ly_do_kiem']}, luc)

    def _danh_dau_trung_ngay(self, ho_so, ma, luc=None):
        """Hồ sơ khác cùng ngày có cùng mã (không phân biệt hoa thường), chưa hủy / chưa chuyển → cả hai can_kiem, ly_do 'trung_ngay'
        (như Bá Nin Quét hạ mã tự đọc trùng trong lô xuống "gợi ý"); hồ sơ kia chỉ bị đánh dấu khi mã của nó do máy đọc."""
        khoa = config.khoa_ma_ho_so(ma)
        trung = False
        for h in self.liet_ke_ngay(self.ngay_cua(ho_so['id'])):
            if h['id'] == ho_so['id'] or not h.get('ma') or h.get('trang_thai') in (HUY, DA_CHUYEN) or config.khoa_ma_ho_so(h['ma']) != khoa:
                continue
            trung = True
            if h.get('ma_nguon') == 'rapidocr' and not h.get('can_kiem'):
                h['can_kiem'], h['ly_do_kiem'] = True, 'trung_ngay'
                self._luu(h, 'trung_ngay', {'voi': ho_so['id'], 'ma': ma}, luc)
        if trung:
            ho_so['can_kiem'], ho_so['ly_do_kiem'] = True, 'trung_ngay'

    def dat_ma(self, ho_so_id, ma, boi, rev=None, luc=None):
        """Người sửa mã (boi = 'dien_thoai' | 'giao_dien'): mã qua ingest.ma_tu_thu_muc (ValueError nếu không dùng được làm thư mục);
        hồ sơ đã chuyển / hủy → SaiTrangThai. can_kiem về False; hồ sơ trùng / lỗi chuyển quay về chờ chuyển."""
        ma_sach = ingest.ma_tu_thu_muc(ma or '')
        if not ma_sach:
            raise ValueError(LOI_MA)
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            self._kiem_rev(ho_so, rev)
            if ho_so['trang_thai'] in (DA_CHUYEN, HUY):
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()} — đổi mã theo quy tắc của thư mục quét')
            cu = ho_so['ma']
            ho_so['ma'], ho_so['can_kiem'], ho_so['ma_nguon'], ho_so['ly_do_kiem'] = ma_sach, False, f'tay_{boi}', ''
            if ho_so['trang_thai'] in (TRUNG, LOI_CHUYEN):
                ho_so['trang_thai'] = CHO_CHUYEN
            return self._luu(ho_so, 'sua_ma', {'tu': cu, 'den': ma_sach, 'boi': boi}, luc)

    def _ma_chua_ro(self, ho_so):
        ngay = self.ngay_cua(ho_so['id'])
        da = {h.get('ma') for h in self.liet_ke_ngay(ngay)}
        n = 1
        while f'{CHUA_RO}_{ngay.replace("-", "")}_{n}' in da:
            n += 1
        return f'{CHUA_RO}_{ngay.replace("-", "")}_{n}'

    def hoan_tat(self, ho_so_id, rev=None, luc=None):
        """Người chụp bấm Hoàn tất: cần ≥ 1 trang GCN; chưa có mã → CHUARO_<ngày>_<n>, can_kiem=True. → cho_chuyen."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            self._kiem_rev(ho_so, rev)
            if ho_so['trang_thai'] == CHO_CHUYEN:
                return ho_so
            if ho_so['trang_thai'] != DANG_CHUP:
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()}')
            if not any(t['loai'] == 'GCN' for t in ho_so['trang']):
                raise SaiTrangThai('Chưa có trang GCN nào — chụp ít nhất trang bìa GCN trước khi Hoàn tất')
            if not ho_so['ma']:
                ho_so['ma'], ho_so['can_kiem'], ho_so['ma_nguon'] = self._ma_chua_ro(ho_so), True, 'cho_san'
            ho_so['trang_thai'] = CHO_CHUYEN
            if ho_so.pop('mo_lai', None):
                self._ghi_mo_lai(ho_so_id, False)
            return self._luu(ho_so, 'hoan_tat', {'ma': ho_so['ma'], 'can_kiem': ho_so['can_kiem']}, luc)

    def mo_lai(self, ho_so_id, rev=None, luc=None, boi=None):
        """Trang Tiếp nhận mở lại hồ sơ đã Hoàn tất (chờ chuyển / trùng / lỗi chuyển) để chụp lại trên điện thoại → dang_chup + cờ
        'mo_lai' (điện thoại nào đã ghép nối cũng mở được — ung_dung.ho_so_cua). Đã chuyển / hủy → SaiTrangThai (Thu hồi trước).
        boi (13/11/2026): tên điện thoại khi chính điện thoại mở lại để chụp bổ sung — ghi vào sự kiện."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            self._kiem_rev(ho_so, rev)
            if ho_so['trang_thai'] not in (DANG_CHUP, *CHO):
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()} — không mở lại để chụp được')
            ho_so['trang_thai'], ho_so['mo_lai'] = DANG_CHUP, True
            self._ghi_mo_lai(ho_so_id, True)
            return self._luu(ho_so, 'mo_lai', {'boi': boi} if boi else None, luc)

    def doi_thon(self, ho_so_id, thon, rev=None, luc=None):
        """Trang Tiếp nhận sửa thôn của hồ sơ chưa chuyển (thon đã kiểm có trong danh sách thôn bởi bên gọi); hồ sơ trùng / lỗi chuyển
        quay về chờ chuyển (thôn khác thì lý do trùng có thể hết)."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            self._kiem_rev(ho_so, rev)
            if ho_so['trang_thai'] in (DA_CHUYEN, HUY):
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()} — không đổi thôn được ở đây')
            cu, ho_so['thon'] = ho_so.get('thon'), config.ten_don_vi(thon)
            if ho_so['trang_thai'] in (TRUNG, LOI_CHUYEN):
                ho_so['trang_thai'] = CHO_CHUYEN
            return self._luu(ho_so, 'doi_thon', {'tu': cu, 'den': ho_so['thon']}, luc)

    def thu_hoi(self, ho_so_id, chi_tiet=None, luc=None):
        """Hồ sơ đã chuyển → chờ chuyển, sau khi bên gọi (trang Tiếp nhận) đã dời thư mục của nó khỏi ho_so_quet và gỡ kết quả OCR.
        'chuyen' giữ lại nơi đã chuyển cũ + chi_tiet ({'thu_muc', 'phien': […]}) dưới khóa 'thu_hoi'."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            if ho_so['trang_thai'] != DA_CHUYEN:
                raise SaiTrangThai(f'Hồ sơ đang {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()}, chỉ thu hồi hồ sơ Đã chuyển')
            ho_so['trang_thai'] = CHO_CHUYEN
            ho_so['chuyen'] = {'ly_do': '', 'thu_hoi': {'luc': _gio(luc), 'dich_cu': (ho_so.get('chuyen') or {}).get('dich', ''), **(chi_tiet or {})}}
            from may_chu import don_vung_cho
            don_vung_cho.tra_anh(self, ho_so_id)           # ảnh đã dọn vào _thung_rac (13/11/2026) về lại để chuyển lại được
            return self._luu(ho_so, 'thu_hoi', chi_tiet, luc)

    def huy(self, ho_so_id, luc=None, boi=None):
        """Bỏ hồ sơ (người chụp, hoặc boi='giao_dien': nút Xóa hồ sơ của trang Tiếp nhận) — chỉ đổi trạng thái, ảnh còn nguyên trong thư mục."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            if ho_so['trang_thai'] == DA_CHUYEN:
                raise SaiTrangThai('Hồ sơ đã chuyển vào thư mục quét, không hủy được ở đây')
            ho_so['trang_thai'] = HUY
            if ho_so.pop('mo_lai', None):
                self._ghi_mo_lai(ho_so_id, False)
            return self._luu(ho_so, 'huy', {'boi': boi} if boi else None, luc)

    def dat_trang_thai(self, ho_so_id, trang_thai, su_kien, chi_tiet=None, chuyen=None, luc=None):
        """chuyen.py ghi kết quả bàn giao (da_chuyen / trung / loi_chuyen)."""
        if trang_thai not in TRANG_THAI:
            raise ValueError(trang_thai)
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            ho_so['trang_thai'] = trang_thai
            if chuyen is not None:
                ho_so['chuyen'] = chuyen
            return self._luu(ho_so, su_kien, chi_tiet, luc)


# -------------------------------------------------------------------- tổng hợp cho trang Tiếp nhận / báo cáo
def thieu(ho_so):
    """Hồ sơ còn thiếu gì theo số trang (13/11/2026 — nhãn ở danh sách của điện thoại, như "Bổ sung hồ sơ cũ" của Bá Nin Quét; cùng
    quy tắc số trang lạ của trang Tiếp nhận): 'thiếu GCN', 'GCN mới 1 trang', 'thiếu GT', 'GT lẻ mặt' — nối bằng ' · ', '' khi đủ."""
    gcn = sum(1 for t in ho_so.get('trang', []) if t['loai'] == 'GCN')
    gt = sum(1 for t in ho_so.get('trang', []) if t['loai'] == 'GT')
    return ' · '.join(c for c in ('thiếu GCN' if gcn == 0 else 'GCN mới 1 trang' if gcn == 1 else '',
                                  'thiếu GT' if gt == 0 else 'GT lẻ mặt' if gt % 2 else '') if c)


def tom_tat(ds):
    """Danh sách ho_so.json → số liệu: tổng, theo trạng thái, cần kiểm mã, đã sửa mã, theo thôn, theo thiết bị, số trang (bỏ hồ sơ hủy)."""
    con = [h for h in ds if h.get('trang_thai') != HUY]
    out = {'tong': len(con), 'huy': len(ds) - len(con), 'trang_thai': {k: 0 for k in TRANG_THAI if k != HUY},
           'can_kiem': 0, 'da_sua_ma': 0, 'thon': {}, 'thiet_bi': {}, 'trang': {'GCN': 0, 'GT': 0}}
    for h in con:
        tt = h.get('trang_thai', DANG_CHUP)
        out['trang_thai'][tt] = out['trang_thai'].get(tt, 0) + 1
        out['can_kiem'] += bool(h.get('can_kiem')) and tt != DA_CHUYEN
        out['da_sua_ma'] += any(s.get('loai') == 'sua_ma' for s in h.get('su_kien', []))
        out['thon'][h.get('thon', '')] = out['thon'].get(h.get('thon', ''), 0) + 1
        tb = (h.get('thiet_bi') or {}).get('ten') or (h.get('thiet_bi') or {}).get('id') or '?'
        out['thiet_bi'][tb] = out['thiet_bi'].get(tb, 0) + 1
        for t in h.get('trang', []):
            out['trang'][t['loai']] = out['trang'].get(t['loai'], 0) + 1
    return out
