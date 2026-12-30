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
REMOVED_DIR = '_xoa'
THU_MUC_CHUYEN = '_chuyen'                 # nơi dựng gói bàn giao (chuyen.py), cùng ổ với ho_so_quet → rename nguyên tử
RECALLED_DIR = '_thu_hoi'               # thư mục hồ sơ đã chuyển bị thu hồi khỏi ho_so_quet: <giờ>_<id>/<Mã>/ (không xóa)
REOPEN_FILE = '_mo_lai.json'                # {"ids": [...]}: hồ sơ máy tính mở lại để chụp — điện thoại liệt kê không phải quét mọi ngày
DANG_CHUP, CHO_CHUYEN, DA_CHUYEN, TRUNG, LOI_CHUYEN, HUY = 'dang_chup', 'cho_chuyen', 'da_chuyen', 'trung', 'loi_chuyen', 'huy'
TRANG_THAI = (DANG_CHUP, CHO_CHUYEN, DA_CHUYEN, TRUNG, LOI_CHUYEN, HUY)
CHO = (CHO_CHUYEN, TRUNG, LOI_CHUYEN)      # đã Hoàn tất, chưa vào thư mục quét
TEN_TRANG_THAI = {DANG_CHUP: 'Đang chụp', CHO_CHUYEN: 'Chờ chuyển', DA_CHUYEN: 'Đã chuyển', TRUNG: 'Trùng mã',
                  LOI_CHUYEN: 'Lỗi chuyển', HUY: 'Đã hủy'}
LOAI = ('GCN', 'GT')
CHUA_RO = 'CHUARO'                         # mã tạm khi không đọc được: CHUARO_<YYYYMMDD>_<n> (có chữ số → ingest.code_from_folder nhận)
LOI_MA = 'Mã hồ sơ phải có chữ số, không chứa \\ / : * ? " < > |, tối đa 40 ký tự (ví dụ AA 00305474)'


class KhongCo(LookupError):
    """Không có hồ sơ / trang với id này."""


class RevCu(ValueError):
    """rev gửi lên khác rev hiện tại: người khác đã sửa, tải lại rồi làm tiếp."""


class SaiTrangThai(ValueError):
    """Hành động không hợp với trạng thái hiện tại của hồ sơ."""


def _gio(luc=None):
    return (luc or datetime.now()).replace(microsecond=0).isoformat()


def _ghi_json(path, data):
    temp = path.with_name(f'.{path.name}.{os.getpid()}.{threading.get_ident()}.tmp')
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
        for attempt in range(5):
            try:
                os.replace(temp, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.1 * (attempt + 1))
    finally:
        temp.unlink(missing_ok=True)               # ghi lỗi / 5 lần không đổi tên được: không để file tạm nằm lại (11/11/2026)


_ROOT_LOCKS = {}                # thư mục vùng chờ (normcase) → RLock dùng chung mọi KhoTam cùng thư mục trong tiến trình
_ROOT_LOCKS_GUARD = threading.Lock()


def _lock_for(root):
    key = os.path.normcase(os.path.abspath(str(root)))
    with _ROOT_LOCKS_GUARD:
        return _ROOT_LOCKS.setdefault(key, threading.RLock())


class KhoTam:
    """Thao tác vùng chờ của MỘT địa bàn (goc = dd['TIEP_NHAN_DIR']). Khóa theo tiến trình cho mọi cập nhật ho_so.json — một khóa cho
    mỗi thư mục vùng chờ, chung mọi bản KhoTam (trang Tiếp nhận tạo bản mới mỗi lần gọi; khóa riêng từng bản thì hai luồng ghi thẳng
    cùng một ho_so.json đè nhau — 10/11/2026)."""

    def __init__(self, goc):
        self.goc = Path(goc)
        self._khoa = _lock_for(self.goc)

    # ---------------------------------------------------------------- đường dẫn
    @staticmethod
    def ngay_cua(ho_so_id):
        """id = <YYYYMMDD>_<HHMMSS>_<4 ký tự thiết bị>_<4 hex> → thư mục ngày 'YYYY-MM-DD'."""
        text = str(ho_so_id)
        if len(text) < 8 or not text[:8].isdigit():
            raise KhongCo(f'Mã hồ sơ tiếp nhận không hợp lệ: {text!r}')
        return f'{text[:4]}-{text[4:6]}-{text[6:8]}'

    def thu_muc(self, ho_so_id):
        text = str(ho_so_id)
        if not text or '/' in text or '\\' in text or text.startswith('.') or '..' in text:
            raise KhongCo(f'Mã hồ sơ tiếp nhận không hợp lệ: {text!r}')
        return self.goc / self.ngay_cua(text) / text

    def thu_muc_ngay(self, ngay):
        return self.goc / (ngay.isoformat() if isinstance(ngay, date) else str(ngay))

    # ---------------------------------------------------------------- đọc
    def doc(self, ho_so_id):
        path = self.thu_muc(ho_so_id) / TEP_HO_SO
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            raise KhongCo(f'Không có hồ sơ tiếp nhận {ho_so_id}') from None
        except (OSError, ValueError) as error:        # chữ của hệ điều hành kèm đường dẫn (có tên tài khoản Windows): chỉ vào nhật ký (12/11/2026)
            print(f'[tiếp nhận] hồ sơ {ho_so_id} đọc không được: {type(error).__name__}: {error}', file=sys.stderr)
            raise KhongCo(f'Hồ sơ tiếp nhận {ho_so_id} đọc không được (file hỏng hoặc đang bị chương trình khác giữ) — thử lại; '
                          'lặp lại thì báo người quản trị') from None

    def liet_ke_ngay(self, ngay):
        """Mọi hồ sơ của một ngày (thư mục ngày), xếp theo lúc tạo; file hỏng bỏ qua."""
        day_dir = self.thu_muc_ngay(ngay)
        records = []
        if not day_dir.is_dir():
            return records
        for folder in sorted(candidate for candidate in day_dir.iterdir() if candidate.is_dir() and not candidate.name.startswith(('_', '.'))):
            try:
                records.append(json.loads((folder / TEP_HO_SO).read_text(encoding='utf-8')))
            except (OSError, ValueError):
                continue
        return records

    def cac_ngay(self):
        """Các ngày đã có hồ sơ, mới nhất trước."""
        if not self.goc.is_dir():
            return []
        return sorted((entry.name for entry in self.goc.iterdir() if entry.is_dir() and len(entry.name) == 10 and entry.name[4] == '-'), reverse=True)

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
    def _save(self, ho_so, su_kien=None, chi_tiet=None, luc=None):
        ho_so['rev'] = int(ho_so.get('rev', 0)) + 1
        ho_so['cap_nhat_luc'] = _gio(luc)
        if su_kien:
            ho_so.setdefault('su_kien', []).append({'luc': ho_so['cap_nhat_luc'], 'loai': su_kien, 'chi_tiet': chi_tiet or {}})
        _ghi_json(self.thu_muc(ho_so['id']) / TEP_HO_SO, ho_so)
        return ho_so

    @staticmethod
    def _cover(ho_so):
        """Dấu vết trang GCN 1 (sha256) — đổi khi chụp mới / chụp lại / xóa trang đầu; None khi chưa có."""
        return next((page['sha256'] for page in ho_so.get('trang', []) if page['loai'] == 'GCN' and page['stt'] == 1), None)

    def _update_cover(self, ho_so, old_cover, from_ui=False):
        """Trang GCN 1 đổi → bia_rev + 1: kết quả OCR của bìa cũ (ghi_goi_y với bia_rev cũ) bị bỏ, không đè mã của bìa mới. giao_dien
        (máy tính thay / xóa trang bìa): mã đang là mã máy đọc từ bìa CŨ → cần kiểm lại (lý do 'bia_doi') — máy chủ tiếp nhận đang chạy sẽ
        đọc lại và ghi đè, đang tắt thì người kiểm đối chiếu ảnh bìa mới."""
        if self._cover(ho_so) != old_cover:
            ho_so['bia_rev'] = int(ho_so.get('bia_rev', 0)) + 1
            if from_ui and ho_so.get('ma_nguon') == 'rapidocr':
                ho_so['can_kiem'], ho_so['ly_do_kiem'] = True, 'bia_doi'

    # ---------------------------------------------------------------- sổ hồ sơ mở lại (điện thoại nào cũng chụp lại được)
    def _read_reopened(self):
        try:
            ids = json.loads((self.goc / REOPEN_FILE).read_text(encoding='utf-8')).get('ids')
        except (OSError, ValueError, AttributeError):
            return []
        return [record_id for record_id in ids if isinstance(record_id, str)] if isinstance(ids, list) else []

    def _write_reopened(self, ho_so_id, flag):
        ids = [record_id for record_id in self._read_reopened() if record_id != ho_so_id] + ([ho_so_id] if flag else [])
        path = self.goc / REOPEN_FILE
        if ids or path.exists():
            _ghi_json(path, {'ids': ids})

    def ds_mo_lai(self):
        """Hồ sơ máy tính đã mở lại để chụp và còn đang chụp (mọi ngày, mọi điện thoại), mới mở trước."""
        records = []
        for record_id in reversed(self._read_reopened()):
            try:
                record = self.doc(record_id)
            except KhongCo:
                continue
            if record.get('mo_lai') and record.get('trang_thai') == DANG_CHUP:
                records.append(record)
        return records

    @staticmethod
    def _check_rev(ho_so, rev):
        if rev is not None and int(rev) != int(ho_so.get('rev', 0)):
            raise RevCu('Hồ sơ vừa được sửa ở nơi khác — tải lại rồi làm tiếp')

    def tao_ho_so(self, thon, thiet_bi, dia_ban, luc=None):
        """Hồ sơ mới ở trạng thái đang chụp. thon đã kiểm hợp lệ (config.loi_don_vi) bởi bên gọi; thiet_bi = {'id', 'ten'}."""
        luc = luc or datetime.now()
        device_code = ''.join(char for char in str(thiet_bi.get('id', '')) if char.isalnum())[:4] or 'xxxx'
        with self._khoa:
            while True:
                record_id = f'{luc:%Y%m%d_%H%M%S}_{device_code}_{secrets.token_hex(2)}'
                record_dir = self.thu_muc(record_id)
                if not record_dir.exists():
                    break
            (record_dir / THU_MUC_THU_NHO).mkdir(parents=True)
            ho_so = {'id': record_id, 'dia_ban': dia_ban, 'thon': config.ten_don_vi(thon),
                     'thiet_bi': {'id': thiet_bi.get('id', ''), 'ten': thiet_bi.get('ten', '')},
                     'tao_luc': _gio(luc), 'cap_nhat_luc': _gio(luc), 'rev': 0, 'trang_thai': DANG_CHUP,
                     'ma': None, 'ma_goi_y': None, 'can_kiem': None, 'ma_ung_vien': [], 'ma_diem': None, 'ma_nguon': None,
                     'ly_do_kiem': '', 'bia_rev': 0,
                     'trang': [], 'op': {}, 'chuyen': None, 'su_kien': []}
            return self._save(ho_so, 'tao', {'thon': ho_so['thon']}, luc)

    def them_trang(self, ho_so_id, loai, jpeg, rong, cao, op, thay=None, luc=None, giao_dien=False):
        """Lưu một trang (jpeg đã chuẩn hóa) → (trang, ho_so, moi). Cùng op gửi lại → trả trang đã có, không ghi gì (moi=False).
        thay = id trang cần thay (Chụp lại): file cũ vào _xoa/, trang mới giữ stt cũ. Hồ sơ không còn đang chụp → SaiTrangThai — trừ
        giao_dien=True (trang Tiếp nhận thay / thêm trang bằng file từ máy tính): nhận cả hồ sơ đã Hoàn tất chưa chuyển (CHO)."""
        loai = str(loai).upper()
        if loai not in LOAI:
            raise ValueError('Loại trang phải là GCN hoặc GT')
        from may_chu import anh as IMAGE
        from may_chu import cat_giay as CROP
        original = jpeg
        jpeg, rong, cao, crop = CROP.cat_trang(jpeg, loai, rong, cao)   # config.MAY_CHU_CAT_GIAY: trang GCN cắt theo tờ giấy (13/11/2026)
        warning = IMAGE.cham_anh(jpeg, loai, rong, cao)     # lời nhắc chụp lại (ít điểm ảnh, mờ, tối) — đo ngoài khóa
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            if op in ho_so['op']:
                return self.trang_cua(ho_so, ho_so['op'][op]), ho_so, False
            if ho_so['trang_thai'] != DANG_CHUP and not (giao_dien and ho_so['trang_thai'] in CHO):
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()}, không nhận thêm trang')
            record_dir = self.thu_muc(ho_so_id)
            old_cover = self._cover(ho_so)
            if thay:
                old_page = self.trang_cua(ho_so, thay)
                self._move_to_removed(record_dir, old_page)
                ho_so['trang'] = [entry for entry in ho_so['trang'] if entry['id'] != thay]
                ho_so['op'] = {op_key: page_id for op_key, page_id in ho_so['op'].items() if page_id != thay}
                position, file_name = old_page['stt'], old_page['tep']
                if old_page['loai'] != loai:
                    position = 1 + max((entry['stt'] for entry in ho_so['trang'] if entry['loai'] == loai), default=0)
                    file_name = f'{loai} {position}.jpg'
            else:
                position = 1 + max((entry['stt'] for entry in ho_so['trang'] if entry['loai'] == loai), default=0)
                file_name = f'{loai} {position}.jpg'
            temp = record_dir / f'.{file_name}.part'
            temp.write_bytes(jpeg)
            os.replace(temp, record_dir / file_name)
            (record_dir / THU_MUC_THU_NHO).mkdir(exist_ok=True)
            thumb_temp = record_dir / THU_MUC_THU_NHO / f'.{file_name}.part'
            thumb_temp.write_bytes(IMAGE.thu_nho(jpeg))
            os.replace(thumb_temp, record_dir / THU_MUC_THU_NHO / file_name)   # /thu-nho không thấy ảnh ghi dở (11/11/2026)
            page = {'id': f't{secrets.token_hex(3)}', 'loai': loai, 'stt': position, 'tep': file_name,
                     'sha256': hashlib.sha256(jpeg).hexdigest(), 'kich_thuoc': len(jpeg), 'rong': rong, 'cao': cao, 'op': op,
                     'luc': _gio(luc)}
            if warning:
                page['canh_bao'] = warning
            if crop is not None:
                page['cat'] = crop
                if crop['ok']:
                    (record_dir / CROP.ten_goc(file_name)).write_bytes(original)
            ho_so['trang'].append(page)
            ho_so['trang'].sort(key=lambda entry: (LOAI.index(entry['loai']), entry['stt']))
            ho_so['op'][op] = page['id']
            self._update_cover(ho_so, old_cover, giao_dien)
            self._save(ho_so, 'trang', {'loai': loai, 'stt': position, 'thay': thay, **({'boi': 'giao_dien'} if giao_dien else {})}, luc)
            return page, ho_so, True

    def _move_to_removed(self, record_dir, page):
        (record_dir / REMOVED_DIR).mkdir(exist_ok=True)
        source = record_dir / page['tep']
        if source.exists():
            os.replace(source, record_dir / REMOVED_DIR / f'{Path(page["tep"]).stem}_{page["id"]}.jpg')
        original = record_dir / f'{Path(page["tep"]).stem}.goc.jpg'           # ảnh gốc trước khi cắt theo giấy (cat_giay.ten_goc)
        if original.exists():
            os.replace(original, record_dir / REMOVED_DIR / f'{Path(page["tep"]).stem}_{page["id"]}.goc.jpg')
        thumb = record_dir / THU_MUC_THU_NHO / page['tep']
        if thumb.exists():
            thumb.unlink()

    def xoa_trang(self, ho_so_id, trang_id, luc=None, giao_dien=False):
        """Bỏ một trang (ảnh vào _xoa/), đánh lại stt liên tục của loại đó (đổi tên file theo stt mới). giao_dien=True (trang Tiếp nhận):
        nhận cả hồ sơ đã Hoàn tất chưa chuyển, nhưng hồ sơ đó phải còn ít nhất một trang GCN (không thì không dựng được PDF khi chuyển)."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            already_done = giao_dien and ho_so['trang_thai'] in CHO
            if ho_so['trang_thai'] != DANG_CHUP and not already_done:
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()}, không bỏ trang được')
            page = self.trang_cua(ho_so, trang_id)
            if already_done and page['loai'] == 'GCN' and sum(1 for entry in ho_so['trang'] if entry['loai'] == 'GCN') <= 1:
                raise SaiTrangThai('Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN — thay trang này bằng file, hoặc Mở lại để chụp')
            record_dir = self.thu_muc(ho_so_id)
            old_cover = self._cover(ho_so)
            self._move_to_removed(record_dir, page)
            ho_so['trang'] = [entry for entry in ho_so['trang'] if entry['id'] != trang_id]
            ho_so['op'] = {k: v for k, v in ho_so['op'].items() if v != trang_id}
            self._renumber(record_dir, ho_so, page['loai'])
            self._update_cover(ho_so, old_cover, giao_dien)
            if not any(entry['loai'] == 'GT' for entry in ho_so['trang']):
                ho_so.pop('gt_chep_tu', None)              # bỏ hết trang GT đã chép: hồ sơ không còn GT của hồ sơ kia
            return self._save(ho_so, 'xoa_trang', {'loai': page['loai'], 'stt': page['stt'], **({'boi': 'giao_dien'} if giao_dien else {})}, luc)

    def _renumber(self, record_dir, ho_so, kind):
        pages = sorted((page for page in ho_so['trang'] if page['loai'] == kind), key=lambda page: page['stt'])
        changed = [(page, position) for position, page in enumerate(pages, 1) if page['stt'] != position]
        for page, _ in changed:                                   # hai lượt qua tên tạm để không đè nhau
            os.replace(record_dir / page['tep'], record_dir / f'.{page["id"]}.doi')
            thumb = record_dir / THU_MUC_THU_NHO / page['tep']
            if thumb.exists():
                os.replace(thumb, record_dir / THU_MUC_THU_NHO / f'.{page["id"]}.doi')
            if (record_dir / f'{Path(page["tep"]).stem}.goc.jpg').exists():      # ảnh gốc trước khi cắt theo giấy đi theo trang
                os.replace(record_dir / f'{Path(page["tep"]).stem}.goc.jpg', record_dir / f'.{page["id"]}.goc.doi')
        for page, position in changed:
            page['stt'], page['tep'] = position, f'{kind} {position}.jpg'
            os.replace(record_dir / f'.{page["id"]}.doi', record_dir / page['tep'])
            if (record_dir / f'.{page["id"]}.goc.doi').exists():
                os.replace(record_dir / f'.{page["id"]}.goc.doi', record_dir / f'{kind} {position}.goc.jpg')
            if (record_dir / THU_MUC_THU_NHO / f'.{page["id"]}.doi').exists():
                os.replace(record_dir / THU_MUC_THU_NHO / f'.{page["id"]}.doi', record_dir / THU_MUC_THU_NHO / page['tep'])

    # ---------------------------------------------------------------- sửa trang từ máy tính (13/11/2026, kế hoạch giai đoạn 2 mục 8)
    PAGE_ACTIONS = ('xoay_trai', 'xoay_phai', 'doi_loai', 'len', 'xuong')

    def _reorder(self, record_dir, ho_so, new_positions):
        """moi = {id trang: (loại, stt)} cho MỌI trang → đổi tên file (ảnh + ảnh nhỏ + ảnh gốc trước khi cắt theo giấy "<tên>.goc.jpg") theo
        vị trí mới, hai lượt qua tên tạm để không đè nhau."""
        changed = [page for page in ho_so['trang'] if (page['loai'], page['stt']) != new_positions[page['id']]]
        for page in changed:
            os.replace(record_dir / page['tep'], record_dir / f'.{page["id"]}.doi')
            thumb = record_dir / THU_MUC_THU_NHO / page['tep']
            if thumb.exists():
                os.replace(thumb, record_dir / THU_MUC_THU_NHO / f'.{page["id"]}.doi')
            if (record_dir / f'{Path(page["tep"]).stem}.goc.jpg').exists():
                os.replace(record_dir / f'{Path(page["tep"]).stem}.goc.jpg', record_dir / f'.{page["id"]}.goc.doi')
        for page in changed:
            page['loai'], page['stt'] = new_positions[page['id']]
            page['tep'] = f'{page["loai"]} {page["stt"]}.jpg'
            os.replace(record_dir / f'.{page["id"]}.doi', record_dir / page['tep'])
            if (record_dir / f'.{page["id"]}.goc.doi').exists():
                os.replace(record_dir / f'.{page["id"]}.goc.doi', record_dir / f'{Path(page["tep"]).stem}.goc.jpg')
            if (record_dir / THU_MUC_THU_NHO / f'.{page["id"]}.doi').exists():
                os.replace(record_dir / THU_MUC_THU_NHO / f'.{page["id"]}.doi', record_dir / THU_MUC_THU_NHO / page['tep'])
        ho_so['trang'].sort(key=lambda page: (LOAI.index(page['loai']), page['stt']))

    def _editable_record(self, ho_so_id, rev):
        ho_so = self.doc(ho_so_id)
        self._check_rev(ho_so, rev)
        if ho_so['trang_thai'] != DANG_CHUP and ho_so['trang_thai'] not in CHO:
            raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()} — không sửa trang được (Thu hồi trước)')
        return ho_so

    @staticmethod
    def _require_certificate_page(ho_so, new_positions):
        if ho_so['trang_thai'] in CHO and not any(kind == 'GCN' for kind, _ in new_positions.values()):
            raise SaiTrangThai('Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN')

    def sua_trang(self, ho_so_id, trang_id, viec, rev=None, luc=None):
        """Trang Tiếp nhận sửa một trang của hồ sơ chưa chuyển (đang chụp / đã Hoàn tất): xoay_trai / xoay_phai (ghi 'xoay' 0/90/180/270
        theo chiều kim đồng hồ — ảnh không ghi lại, áp lúc xem và lúc ghép PDF, như Bá Nin Quét), doi_loai (GCN ↔ GT, vào cuối loại kia),
        len / xuong (đổi chỗ với trang liền trước / sau cùng loại). Trang GCN 1 đổi → bia_rev + 1 (máy chủ đọc lại mã)."""
        if viec not in self.PAGE_ACTIONS:
            raise ValueError('Việc sửa trang không hợp lệ')
        with self._khoa:
            ho_so = self._editable_record(ho_so_id, rev)
            page = self.trang_cua(ho_so, trang_id)
            if viec.startswith('xoay'):
                page['xoay'] = (int(page.get('xoay', 0)) + (90 if viec == 'xoay_phai' else 270)) % 360
                return self._save(ho_so, 'xoay_trang', {'loai': page['loai'], 'stt': page['stt'], 'xoay': page['xoay'], 'boi': 'giao_dien'}, luc)
            new_positions = {entry['id']: (entry['loai'], entry['stt']) for entry in ho_so['trang']}
            same_kind = sorted((entry for entry in ho_so['trang'] if entry['loai'] == page['loai']), key=lambda entry: entry['stt'])
            if viec == 'doi_loai':
                other_kind = 'GT' if page['loai'] == 'GCN' else 'GCN'
                for index, entry in enumerate(entry for entry in same_kind if entry['id'] != trang_id):
                    new_positions[entry['id']] = (page['loai'], index + 1)
                new_positions[trang_id] = (other_kind, 1 + sum(1 for entry in ho_so['trang'] if entry['loai'] == other_kind))
            else:
                index = same_kind.index(page)
                other_index = index - 1 if viec == 'len' else index + 1
                if not 0 <= other_index < len(same_kind):
                    raise SaiTrangThai('Trang này đã ở ' + ('đầu' if viec == 'len' else 'cuối') + f' nhóm {page["loai"]}')
                new_positions[trang_id], new_positions[same_kind[other_index]['id']] = (page['loai'], same_kind[other_index]['stt']), (page['loai'], page['stt'])
            self._require_certificate_page(ho_so, new_positions)
            old_cover = self._cover(ho_so)
            self._reorder(self.thu_muc(ho_so_id), ho_so, new_positions)
            self._update_cover(ho_so, old_cover, True)
            return self._save(ho_so, 'sua_trang', {'viec': viec, 'trang': trang_id, 'boi': 'giao_dien'}, luc)

    def nan_trang(self, ho_so_id, trang_id, goc, rev=None, luc=None):
        """Chỉnh 4 góc (14/11/2026): ghi trang['goc'] (0–1 theo ảnh gốc, nan.kiem_goc) — ảnh gốc giữ nguyên, nắn lúc xem và lúc ghép PDF;
        goc=None bỏ nắn (Lấy lại ảnh gốc). Trang GCN 1 đổi hình → bia_rev + 1 (máy chủ đọc lại mã từ bìa đã nắn); mã đang là mã máy đọc
        thì cần kiểm lại, lý do 'bia_doi' (như thay trang bìa từ máy tính)."""
        from may_chu import nan
        goc = None if goc is None else nan.kiem_goc(goc)
        with self._khoa:
            ho_so = self._editable_record(ho_so_id, rev)
            page = self.trang_cua(ho_so, trang_id)
            if goc is None:
                page.pop('goc', None)
            else:
                page['goc'] = goc
            if page['loai'] == 'GCN' and page['stt'] == 1:
                ho_so['bia_rev'] = int(ho_so.get('bia_rev', 0)) + 1
                if ho_so.get('ma_nguon') == 'rapidocr':
                    ho_so['can_kiem'], ho_so['ly_do_kiem'] = True, 'bia_doi'
            return self._save(ho_so, 'nan_trang', {'loai': page['loai'], 'stt': page['stt'], 'goc': goc, 'boi': 'giao_dien'}, luc)

    def doi_nhom(self, ho_so_id, rev=None, luc=None):
        """Đổi chỗ cả nhóm: mọi trang GCN thành GT và ngược lại, giữ thứ tự trong nhóm (người chụp chụp GT vào mục GCN và ngược lại)."""
        with self._khoa:
            ho_so = self._editable_record(ho_so_id, rev)
            if not ho_so['trang']:
                raise SaiTrangThai('Hồ sơ chưa có trang nào')
            new_positions = {page['id']: ('GT' if page['loai'] == 'GCN' else 'GCN', page['stt']) for page in ho_so['trang']}
            self._require_certificate_page(ho_so, new_positions)
            old_cover = self._cover(ho_so)
            self._reorder(self.thu_muc(ho_so_id), ho_so, new_positions)
            self._update_cover(ho_so, old_cover, True)
            return self._save(ho_so, 'doi_nhom', {'boi': 'giao_dien'}, luc)

    # ---------------------------------------------------------------- dùng GT của hồ sơ khác (13/11/2026)
    def nguon_gt(self, ho_so_id):
        """Hồ sơ lấy được GT cho ho_so_id: cùng ngày, cùng địa bàn, chưa hủy, có trang GT, không phải chính nó — mới nhất trước."""
        target = self.doc(ho_so_id)
        return sorted((record for record in self.liet_ke_ngay(self.ngay_cua(ho_so_id))
                       if record['id'] != ho_so_id and record.get('trang_thai') != HUY and record.get('dia_ban') == target.get('dia_ban')
                       and any(page['loai'] == 'GT' for page in record.get('trang', []))),
                      key=lambda record: record.get('tao_luc', ''), reverse=True)

    def chep_gt(self, ho_so_id, nguon_id, rev=None, luc=None):
        """Một chủ nhiều GCN cùng một CCCD: chép mọi trang GT của hồ sơ nguon_id thành file riêng của hồ sơ ho_so_id (ảnh + ảnh nhỏ,
        GT 1…n theo thứ tự trang nguồn, sha256 tính lại), ghi 'gt_chep_tu' = nguon_id + sự kiện 'chep_gt'. Từ chối (SaiTrangThai) khi hồ
        sơ đích không đang chụp / đã có GT, nguồn là chính nó / khác ngày / khác địa bàn / đã hủy / không có GT. Gọi lại với cùng nguồn
        (điện thoại gửi lại vì mất mạng) → trả hồ sơ, không chép lần hai."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            has_gt = any(source_page['loai'] == 'GT' for source_page in ho_so['trang'])
            if has_gt and ho_so.get('gt_chep_tu') == nguon_id:
                return ho_so
            self._check_rev(ho_so, rev)
            if ho_so['trang_thai'] != DANG_CHUP:
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()}, không chép GT vào được')
            if has_gt:
                raise SaiTrangThai('Hồ sơ này đã có trang GT — xóa các trang GT đang có trước nếu muốn dùng GT của hồ sơ khác')
            if nguon_id == ho_so_id:
                raise SaiTrangThai('Chọn một hồ sơ khác để lấy GT')
            source = self.doc(nguon_id)
            if self.ngay_cua(nguon_id) != self.ngay_cua(ho_so_id):
                raise SaiTrangThai('Chỉ dùng được GT của hồ sơ chụp cùng ngày')
            if source.get('dia_ban') != ho_so.get('dia_ban'):
                raise SaiTrangThai('Chỉ dùng được GT của hồ sơ cùng địa bàn')
            if source.get('trang_thai') == HUY:
                raise SaiTrangThai('Hồ sơ lấy GT đã bị hủy — chọn hồ sơ khác')
            pages = sorted((source_page for source_page in source['trang'] if source_page['loai'] == 'GT'), key=lambda source_page: source_page['stt'])
            if not pages:
                raise SaiTrangThai('Hồ sơ được chọn chưa có trang GT — chọn hồ sơ khác')
            record_dir, source_dir = self.thu_muc(ho_so_id), self.thu_muc(nguon_id)
            (record_dir / THU_MUC_THU_NHO).mkdir(exist_ok=True)
            for position, source_page in enumerate(pages, 1):
                try:
                    jpeg = (source_dir / source_page['tep']).read_bytes()
                except OSError:
                    raise KhongCo(f'Hồ sơ được chọn thiếu ảnh GT trang {source_page["stt"]} — chọn hồ sơ khác hoặc chụp GT') from None
                try:
                    thumb = (source_dir / THU_MUC_THU_NHO / source_page['tep']).read_bytes()
                except OSError:
                    from may_chu import anh as IMAGE
                    thumb = IMAGE.thu_nho(jpeg)
                file_name = f'GT {position}.jpg'
                for destination, data in ((record_dir / file_name, jpeg), (record_dir / THU_MUC_THU_NHO / file_name, thumb)):
                    temp = destination.with_name(f'.{file_name}.part')
                    temp.write_bytes(data)
                    os.replace(temp, destination)
                op_id = f'chep-{nguon_id}-{source_page["id"]}'
                page = {'id': f't{secrets.token_hex(3)}', 'loai': 'GT', 'stt': position, 'tep': file_name, 'sha256': hashlib.sha256(jpeg).hexdigest(),
                         'kich_thuoc': len(jpeg), 'rong': source_page.get('rong'), 'cao': source_page.get('cao'), 'op': op_id, 'luc': _gio(luc)}
                if source_page.get('canh_bao'):
                    page['canh_bao'] = source_page['canh_bao']
                ho_so['trang'].append(page)
                ho_so['op'][op_id] = page['id']
            ho_so['trang'].sort(key=lambda source_page: (LOAI.index(source_page['loai']), source_page['stt']))
            ho_so['gt_chep_tu'] = nguon_id
            return self._save(ho_so, 'chep_gt', {'tu': nguon_id, 'ma': source.get('ma'), 'so_trang': len(pages)}, luc)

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
                clean_code = ingest.code_from_folder(ma) if ma else ''
                ho_so['ma'] = clean_code or None
                ho_so['can_kiem'] = bool(can_kiem) or not clean_code
                ho_so['ma_nguon'] = 'rapidocr' if clean_code else None
                if clean_code:
                    self._mark_same_day_duplicate(ho_so, clean_code, luc)
            return self._save(ho_so, 'goi_y_ma', {'ma': ma, 'can_kiem': bool(ho_so['can_kiem']), 'ung_vien': list(ung_vien or []),
                                                 'ly_do': ho_so['ly_do_kiem']}, luc)

    def _mark_same_day_duplicate(self, ho_so, ma, luc=None):
        """Hồ sơ khác cùng ngày có cùng mã (không phân biệt hoa thường), chưa hủy / chưa chuyển → cả hai can_kiem, ly_do 'trung_ngay'
        (như Bá Nin Quét hạ mã tự đọc trùng trong lô xuống "gợi ý"); hồ sơ kia chỉ bị đánh dấu khi mã của nó do máy đọc."""
        code_key = config.khoa_ma_ho_so(ma)
        found_duplicate = False
        for other in self.liet_ke_ngay(self.ngay_cua(ho_so['id'])):
            if other['id'] == ho_so['id'] or not other.get('ma') or other.get('trang_thai') in (HUY, DA_CHUYEN) or config.khoa_ma_ho_so(other['ma']) != code_key:
                continue
            found_duplicate = True
            if other.get('ma_nguon') == 'rapidocr' and not other.get('can_kiem'):
                other['can_kiem'], other['ly_do_kiem'] = True, 'trung_ngay'
                self._save(other, 'trung_ngay', {'voi': ho_so['id'], 'ma': ma}, luc)
        if found_duplicate:
            ho_so['can_kiem'], ho_so['ly_do_kiem'] = True, 'trung_ngay'

    def dat_ma(self, ho_so_id, ma, boi, rev=None, luc=None):
        """Người sửa mã (boi = 'dien_thoai' | 'giao_dien'): mã qua ingest.code_from_folder (ValueError nếu không dùng được làm thư mục);
        hồ sơ đã chuyển / hủy → SaiTrangThai. can_kiem về False; hồ sơ trùng / lỗi chuyển quay về chờ chuyển."""
        clean_code = ingest.code_from_folder(ma or '')
        if not clean_code:
            raise ValueError(LOI_MA)
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            self._check_rev(ho_so, rev)
            if ho_so['trang_thai'] in (DA_CHUYEN, HUY):
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()} — đổi mã theo quy tắc của thư mục quét')
            old_code = ho_so['ma']
            ho_so['ma'], ho_so['can_kiem'], ho_so['ma_nguon'], ho_so['ly_do_kiem'] = clean_code, False, f'tay_{boi}', ''
            if ho_so['trang_thai'] in (TRUNG, LOI_CHUYEN):
                ho_so['trang_thai'] = CHO_CHUYEN
            return self._save(ho_so, 'sua_ma', {'tu': old_code, 'den': clean_code, 'boi': boi}, luc)

    def _unknown_code(self, ho_so):
        day = self.ngay_cua(ho_so['id'])
        existing = {record.get('ma') for record in self.liet_ke_ngay(day)}
        number = 1
        while f'{CHUA_RO}_{day.replace("-", "")}_{number}' in existing:
            number += 1
        return f'{CHUA_RO}_{day.replace("-", "")}_{number}'

    def hoan_tat(self, ho_so_id, rev=None, luc=None):
        """Người chụp bấm Hoàn tất: cần ≥ 1 trang GCN; chưa có mã → CHUARO_<ngày>_<n>, can_kiem=True. → cho_chuyen."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            self._check_rev(ho_so, rev)
            if ho_so['trang_thai'] == CHO_CHUYEN:
                return ho_so
            if ho_so['trang_thai'] != DANG_CHUP:
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()}')
            if not any(page['loai'] == 'GCN' for page in ho_so['trang']):
                raise SaiTrangThai('Chưa có trang GCN nào — chụp ít nhất trang bìa GCN trước khi Hoàn tất')
            if not ho_so['ma']:
                ho_so['ma'], ho_so['can_kiem'], ho_so['ma_nguon'] = self._unknown_code(ho_so), True, 'cho_san'
            ho_so['trang_thai'] = CHO_CHUYEN
            if ho_so.pop('mo_lai', None):
                self._write_reopened(ho_so_id, False)
            return self._save(ho_so, 'hoan_tat', {'ma': ho_so['ma'], 'can_kiem': ho_so['can_kiem']}, luc)

    def mo_lai(self, ho_so_id, rev=None, luc=None, boi=None):
        """Trang Tiếp nhận mở lại hồ sơ đã Hoàn tất (chờ chuyển / trùng / lỗi chuyển) để chụp lại trên điện thoại → dang_chup + cờ
        'mo_lai' (điện thoại nào đã ghép nối cũng mở được — ung_dung.ho_so_cua). Đã chuyển / hủy → SaiTrangThai (Thu hồi trước).
        boi (13/11/2026): tên điện thoại khi chính điện thoại mở lại để chụp bổ sung — ghi vào sự kiện."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            self._check_rev(ho_so, rev)
            if ho_so['trang_thai'] not in (DANG_CHUP, *CHO):
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()} — không mở lại để chụp được')
            ho_so['trang_thai'], ho_so['mo_lai'] = DANG_CHUP, True
            self._write_reopened(ho_so_id, True)
            return self._save(ho_so, 'mo_lai', {'boi': boi} if boi else None, luc)

    def doi_thon(self, ho_so_id, thon, rev=None, luc=None):
        """Trang Tiếp nhận sửa thôn của hồ sơ chưa chuyển (thon đã kiểm có trong danh sách thôn bởi bên gọi); hồ sơ trùng / lỗi chuyển
        quay về chờ chuyển (thôn khác thì lý do trùng có thể hết)."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            self._check_rev(ho_so, rev)
            if ho_so['trang_thai'] in (DA_CHUYEN, HUY):
                raise SaiTrangThai(f'Hồ sơ đã {TEN_TRANG_THAI[ho_so["trang_thai"]].lower()} — không đổi thôn được ở đây')
            old_village, ho_so['thon'] = ho_so.get('thon'), config.ten_don_vi(thon)
            if ho_so['trang_thai'] in (TRUNG, LOI_CHUYEN):
                ho_so['trang_thai'] = CHO_CHUYEN
            return self._save(ho_so, 'doi_thon', {'tu': old_village, 'den': ho_so['thon']}, luc)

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
            return self._save(ho_so, 'thu_hoi', chi_tiet, luc)

    def huy(self, ho_so_id, luc=None, boi=None):
        """Bỏ hồ sơ (người chụp, hoặc boi='giao_dien': nút Xóa hồ sơ của trang Tiếp nhận) — chỉ đổi trạng thái, ảnh còn nguyên trong thư mục."""
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            if ho_so['trang_thai'] == DA_CHUYEN:
                raise SaiTrangThai('Hồ sơ đã chuyển vào thư mục quét, không hủy được ở đây')
            ho_so['trang_thai'] = HUY
            if ho_so.pop('mo_lai', None):
                self._write_reopened(ho_so_id, False)
            return self._save(ho_so, 'huy', {'boi': boi} if boi else None, luc)

    def dat_trang_thai(self, ho_so_id, trang_thai, su_kien, chi_tiet=None, chuyen=None, luc=None):
        """chuyen.py ghi kết quả bàn giao (da_chuyen / trung / loi_chuyen)."""
        if trang_thai not in TRANG_THAI:
            raise ValueError(trang_thai)
        with self._khoa:
            ho_so = self.doc(ho_so_id)
            ho_so['trang_thai'] = trang_thai
            if chuyen is not None:
                ho_so['chuyen'] = chuyen
            return self._save(ho_so, su_kien, chi_tiet, luc)


# -------------------------------------------------------------------- tổng hợp cho trang Tiếp nhận / báo cáo
def thieu(ho_so):
    """Hồ sơ còn thiếu gì theo số trang (13/11/2026 — nhãn ở danh sách của điện thoại, như "Bổ sung hồ sơ cũ" của Bá Nin Quét; cùng
    quy tắc số trang lạ của trang Tiếp nhận): 'thiếu GCN', 'GCN mới 1 trang', 'thiếu GT', 'GT lẻ mặt' — nối bằng ' · ', '' khi đủ."""
    certificate_count = sum(1 for page in ho_so.get('trang', []) if page['loai'] == 'GCN')
    id_page_count = sum(1 for page in ho_so.get('trang', []) if page['loai'] == 'GT')
    return ' · '.join(part for part in ('thiếu GCN' if certificate_count == 0 else 'GCN mới 1 trang' if certificate_count == 1 else '',
                                  'thiếu GT' if id_page_count == 0 else 'GT lẻ mặt' if id_page_count % 2 else '') if part)


def tom_tat(ds):
    """Danh sách ho_so.json → số liệu: tổng, theo trạng thái, cần kiểm mã, đã sửa mã, theo thôn, theo thiết bị, số trang (bỏ hồ sơ hủy)."""
    active = [record for record in ds if record.get('trang_thai') != HUY]
    summary = {'tong': len(active), 'huy': len(ds) - len(active), 'trang_thai': {status_key: 0 for status_key in TRANG_THAI if status_key != HUY},
           'can_kiem': 0, 'da_sua_ma': 0, 'thon': {}, 'thiet_bi': {}, 'trang': {'GCN': 0, 'GT': 0}}
    for record in active:
        status = record.get('trang_thai', DANG_CHUP)
        summary['trang_thai'][status] = summary['trang_thai'].get(status, 0) + 1
        summary['can_kiem'] += bool(record.get('can_kiem')) and status != DA_CHUYEN
        summary['da_sua_ma'] += any(event.get('loai') == 'sua_ma' for event in record.get('su_kien', []))
        summary['thon'][record.get('thon', '')] = summary['thon'].get(record.get('thon', ''), 0) + 1
        device_name = (record.get('thiet_bi') or {}).get('ten') or (record.get('thiet_bi') or {}).get('id') or '?'
        summary['thiet_bi'][device_name] = summary['thiet_bi'].get(device_name, 0) + 1
        for page in record.get('trang', []):
            summary['trang'][page['loai']] = summary['trang'].get(page['loai'], 0) + 1
    return summary
