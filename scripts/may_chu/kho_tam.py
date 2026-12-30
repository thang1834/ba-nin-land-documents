"""Vùng chờ hồ sơ chụp từ điện thoại: data/<địa bàn>/tiep_nhan/<YYYY-MM-DD>/<id>/ — mỗi hồ sơ một thư mục với ho_so.json (trạng thái,
trang, mã, sự kiện) + "GCN 1.jpg", "GT 1.jpg"… đã chuẩn hóa (tên theo quy ước ảnh của ocr/ingest), _thu_nho/ (ảnh nhỏ), _xoa/ (ảnh
đã thay / xóa — không xóa byte). Thư mục ngày chính là sổ thu hồ sơ theo ngày: trang Tiếp nhận và báo cáo chỉ đếm ho_so.json.

ho_so.json ghi qua file tạm + os.replace (người đọc luôn thấy bản cũ hoặc bản mới); một tiến trình máy chủ ghi, máy chủ giao diện ghi
qua API cục bộ (khi máy chủ tắt thì gọi thẳng module này). Mỗi lần ghi tăng rev; hàm nhận rev thì từ chối rev cũ (RevCu).

Trạng thái: dang_chup → cho_chuyen (Hoàn tất) → da_chuyen (chuyen.py) | trung | loi_chuyen; huy (người chụp bỏ hồ sơ / máy tính xóa).
11/11/2026 — trang Tiếp nhận sửa hồ sơ: open_again (chờ chuyển → đang chụp, cờ 'open_again' + sổ _mo_lai.json để điện thoại NÀO đã ghép nối cũng
mở được và chụp lại), change_village, xóa / thay / thêm trang từ máy tính khi hồ sơ đã Hoàn tất (giao_dien=True), revoke (da_chuyen → cho_chuyen
sau khi trang Tiếp nhận đã dời thư mục trong ho_so_quet và gỡ kết quả OCR).
13/11/2026 — sửa trang từ máy tính (kế hoạch giai đoạn 2 mục 8): edit_page (xoay — chỉ ghi 'xoay', đổi GCN ↔ GT, dời trước / sau trong
nhóm), change_group (đổi cả nhóm GCN ↔ GT); revoke trả ảnh đã dọn vào _thung_rac (may_chu/don_vung_cho).
13/11/2026 — copy_gt: một chủ nhiều GCN dùng chung một CCCD — chép các trang GT của hồ sơ khác cùng ngày thành file riêng của hồ sơ
đang chụp, ghi 'gt_chep_tu' (id hồ sơ nguồn).
14/11/2026 — straighten_page: chỉnh 4 góc trang từ máy tính (ghi 'goc' — ảnh gốc không ghi lại, may_chu/nan.py nắn lúc xem / ghép PDF)."""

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

DOSSIER_FILE = 'ho_so.json'
THUMBNAIL_DIR = '_thu_nho'
REMOVED_DIR = '_xoa'
CONVERT_DIR = '_chuyen'                 # nơi dựng gói bàn giao (chuyen.py), cùng ổ với ho_so_quet → rename nguyên tử
RECALLED_DIR = '_thu_hoi'               # thư mục hồ sơ đã chuyển bị thu hồi khỏi ho_so_quet: <giờ>_<id>/<Mã>/ (không xóa)
REOPEN_FILE = '_mo_lai.json'                # {"ids": [...]}: hồ sơ máy tính mở lại để chụp — điện thoại liệt kê không phải quét mọi ngày
CAPTURING, WAITING_CONVERT, CONVERTED, DUPLICATE, CONVERT_ERROR, CANCELLED = 'dang_chup', 'cho_chuyen', 'da_chuyen', 'trung', 'loi_chuyen', 'huy'
STATUSES = (CAPTURING, WAITING_CONVERT, CONVERTED, DUPLICATE, CONVERT_ERROR, CANCELLED)
PENDING = (WAITING_CONVERT, DUPLICATE, CONVERT_ERROR)      # đã Hoàn tất, chưa vào thư mục quét
STATUS_NAMES = {CAPTURING: 'Đang chụp', WAITING_CONVERT: 'Chờ chuyển', CONVERTED: 'Đã chuyển', DUPLICATE: 'Trùng mã',
                  CONVERT_ERROR: 'Lỗi chuyển', CANCELLED: 'Đã hủy'}
KINDS = ('GCN', 'GT')
PENDING_CLEAR = 'CHUARO'                         # mã tạm khi không đọc được: CHUARO_<YYYYMMDD>_<n> (có chữ số → ingest.code_from_folder nhận)
ERROR_CODE = 'Mã hồ sơ phải có chữ số, không chứa \\ / : * ? " < > |, tối đa 40 ký tự (ví dụ AA 00305474)'


class Missing(LookupError):
    """Không có hồ sơ / trang với id này."""


class StaleRevision(ValueError):
    """rev gửi lên khác rev hiện tại: người khác đã sửa, tải lại rồi làm tiếp."""


class WrongStatus(ValueError):
    """Hành động không hợp với trạng thái hiện tại của hồ sơ."""


def _hour(time=None):
    return (time or datetime.now()).replace(microsecond=0).isoformat()


def _write_json(path, data):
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


class TempStore:
    """Thao tác vùng chờ của MỘT địa bàn (goc = dd['INTAKE_DIR']). Khóa theo tiến trình cho mọi cập nhật ho_so.json — một khóa cho
    mỗi thư mục vùng chờ, chung mọi bản KhoTam (trang Tiếp nhận tạo bản mới mỗi lần gọi; khóa riêng từng bản thì hai luồng ghi thẳng
    cùng một ho_so.json đè nhau — 10/11/2026)."""

    def __init__(self, root):
        self.root = Path(root)
        self._lock = _lock_for(self.root)

    # ---------------------------------------------------------------- đường dẫn
    @staticmethod
    def date_of(dossier_id):
        """id = <YYYYMMDD>_<HHMMSS>_<4 ký tự thiết bị>_<4 hex> → thư mục ngày 'YYYY-MM-DD'."""
        text = str(dossier_id)
        if len(text) < 8 or not text[:8].isdigit():
            raise Missing(f'Mã hồ sơ tiếp nhận không hợp lệ: {text!r}')
        return f'{text[:4]}-{text[4:6]}-{text[6:8]}'

    def folder(self, dossier_id):
        text = str(dossier_id)
        if not text or '/' in text or '\\' in text or text.startswith('.') or '..' in text:
            raise Missing(f'Mã hồ sơ tiếp nhận không hợp lệ: {text!r}')
        return self.root / self.date_of(text) / text

    def date_folder(self, day):
        return self.root / (day.isoformat() if isinstance(day, date) else str(day))

    # ---------------------------------------------------------------- đọc
    def read(self, dossier_id):
        path = self.folder(dossier_id) / DOSSIER_FILE
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            raise Missing(f'Không có hồ sơ tiếp nhận {dossier_id}') from None
        except (OSError, ValueError) as error:        # chữ của hệ điều hành kèm đường dẫn (có tên tài khoản Windows): chỉ vào nhật ký (12/11/2026)
            print(f'[tiếp nhận] hồ sơ {dossier_id} đọc không được: {type(error).__name__}: {error}', file=sys.stderr)
            raise Missing(f'Hồ sơ tiếp nhận {dossier_id} đọc không được (file hỏng hoặc đang bị chương trình khác giữ) — thử lại; '
                          'lặp lại thì báo người quản trị') from None

    def list_date(self, day):
        """Mọi hồ sơ của một ngày (thư mục ngày), xếp theo lúc tạo; file hỏng bỏ qua."""
        day_dir = self.date_folder(day)
        records = []
        if not day_dir.is_dir():
            return records
        for folder in sorted(candidate for candidate in day_dir.iterdir() if candidate.is_dir() and not candidate.name.startswith(('_', '.'))):
            try:
                records.append(json.loads((folder / DOSSIER_FILE).read_text(encoding='utf-8')))
            except (OSError, ValueError):
                continue
        return records

    def dates(self):
        """Các ngày đã có hồ sơ, mới nhất trước."""
        if not self.root.is_dir():
            return []
        return sorted((entry.name for entry in self.root.iterdir() if entry.is_dir() and len(entry.name) == 10 and entry.name[4] == '-'), reverse=True)

    def path_image(self, dossier, page):
        return self.folder(dossier['id']) / page['tep']

    def thumbnail_path(self, dossier, page):
        return self.folder(dossier['id']) / THUMBNAIL_DIR / page['tep']

    @staticmethod
    def page_of(dossier, page_id):
        for t in dossier['trang']:
            if t['id'] == page_id:
                return t
        raise Missing(f'Hồ sơ không có trang {page_id}')

    # ---------------------------------------------------------------- ghi
    def _save(self, dossier, event=None, only_detail=None, time=None):
        dossier['rev'] = int(dossier.get('rev', 0)) + 1
        dossier['cap_nhat_luc'] = _hour(time)
        if event:
            dossier.setdefault('su_kien', []).append({'luc': dossier['cap_nhat_luc'], 'loai': event, 'chi_tiet': only_detail or {}})
        _write_json(self.folder(dossier['id']) / DOSSIER_FILE, dossier)
        return dossier

    @staticmethod
    def _cover(dossier):
        """Dấu vết trang GCN 1 (sha256) — đổi khi chụp mới / chụp lại / xóa trang đầu; None khi chưa có."""
        return next((page['sha256'] for page in dossier.get('trang', []) if page['loai'] == 'GCN' and page['stt'] == 1), None)

    def _update_cover(self, dossier, old_cover, from_ui=False):
        """Trang GCN 1 đổi → bia_rev + 1: kết quả OCR của bìa cũ (write_suggestion với bia_rev cũ) bị bỏ, không đè mã của bìa mới. giao_dien
        (máy tính thay / xóa trang bìa): mã đang là mã máy đọc từ bìa CŨ → cần kiểm lại (lý do 'bia_doi') — máy chủ tiếp nhận đang chạy sẽ
        đọc lại và ghi đè, đang tắt thì người kiểm đối chiếu ảnh bìa mới."""
        if self._cover(dossier) != old_cover:
            dossier['bia_rev'] = int(dossier.get('bia_rev', 0)) + 1
            if from_ui and dossier.get('ma_nguon') == 'rapidocr':
                dossier['can_kiem'], dossier['ly_do_kiem'] = True, 'bia_doi'

    # ---------------------------------------------------------------- sổ hồ sơ mở lại (điện thoại nào cũng chụp lại được)
    def _read_reopened(self):
        try:
            ids = json.loads((self.root / REOPEN_FILE).read_text(encoding='utf-8')).get('ids')
        except (OSError, ValueError, AttributeError):
            return []
        return [record_id for record_id in ids if isinstance(record_id, str)] if isinstance(ids, list) else []

    def _write_reopened(self, dossier_id, flag):
        ids = [record_id for record_id in self._read_reopened() if record_id != dossier_id] + ([dossier_id] if flag else [])
        path = self.root / REOPEN_FILE
        if ids or path.exists():
            _write_json(path, {'ids': ids})

    def list_open_again(self):
        """Hồ sơ máy tính đã mở lại để chụp và còn đang chụp (mọi ngày, mọi điện thoại), mới mở trước."""
        records = []
        for record_id in reversed(self._read_reopened()):
            try:
                record = self.read(record_id)
            except Missing:
                continue
            if record.get('mo_lai') and record.get('trang_thai') == CAPTURING:
                records.append(record)
        return records

    @staticmethod
    def _check_rev(dossier, rev):
        if rev is not None and int(rev) != int(dossier.get('rev', 0)):
            raise StaleRevision('Hồ sơ vừa được sửa ở nơi khác — tải lại rồi làm tiếp')

    def create_dossier(self, village, design_passive, locality, time=None):
        """Hồ sơ mới ở trạng thái đang chụp. thon đã kiểm hợp lệ (config.unit_error) bởi bên gọi; thiet_bi = {'id', 'ten'}."""
        time = time or datetime.now()
        device_code = ''.join(char for char in str(design_passive.get('id', '')) if char.isalnum())[:4] or 'xxxx'
        with self._lock:
            while True:
                record_id = f'{time:%Y%m%d_%H%M%S}_{device_code}_{secrets.token_hex(2)}'
                record_dir = self.folder(record_id)
                if not record_dir.exists():
                    break
            (record_dir / THUMBNAIL_DIR).mkdir(parents=True)
            dossier = {'id': record_id, 'dia_ban': locality, 'thon': config.unit_name(village),
                     'thiet_bi': {'id': design_passive.get('id', ''), 'ten': design_passive.get('ten', '')},
                     'tao_luc': _hour(time), 'cap_nhat_luc': _hour(time), 'rev': 0, 'trang_thai': CAPTURING,
                     'ma': None, 'ma_goi_y': None, 'can_kiem': None, 'ma_ung_vien': [], 'ma_diem': None, 'ma_nguon': None,
                     'ly_do_kiem': '', 'bia_rev': 0,
                     'trang': [], 'op': {}, 'chuyen': None, 'su_kien': []}
            return self._save(dossier, 'tao', {'thon': dossier['thon']}, time)

    def add_page(self, dossier_id, kind, jpeg, width, height, op, replace=None, time=None, handover_fill=False):
        """Lưu một trang (jpeg đã chuẩn hóa) → (trang, ho_so, moi). Cùng op gửi lại → trả trang đã có, không ghi gì (moi=False).
        thay = id trang cần thay (Chụp lại): file cũ vào _xoa/, trang mới giữ stt cũ. Hồ sơ không còn đang chụp → SaiTrangThai — trừ
        giao_dien=True (trang Tiếp nhận thay / thêm trang bằng file từ máy tính): nhận cả hồ sơ đã Hoàn tất chưa chuyển (CHO)."""
        kind = str(kind).upper()
        if kind not in KINDS:
            raise ValueError('Loại trang phải là GCN hoặc GT')
        from may_chu import anh as IMAGE
        from may_chu import cat_giay as CROP
        original = jpeg
        jpeg, width, height, crop = CROP.cut_page(jpeg, kind, width, height)   # config.SERVER_PAPER_CUT: trang GCN cắt theo tờ giấy (13/11/2026)
        warning = IMAGE.score_image(jpeg, kind, width, height)     # lời nhắc chụp lại (ít điểm ảnh, mờ, tối) — đo ngoài khóa
        with self._lock:
            dossier = self.read(dossier_id)
            if op in dossier['op']:
                return self.page_of(dossier, dossier['op'][op]), dossier, False
            if dossier['trang_thai'] != CAPTURING and not (handover_fill and dossier['trang_thai'] in PENDING):
                raise WrongStatus(f'Hồ sơ đã {STATUS_NAMES[dossier["trang_thai"]].lower()}, không nhận thêm trang')
            record_dir = self.folder(dossier_id)
            old_cover = self._cover(dossier)
            if replace:
                old_page = self.page_of(dossier, replace)
                self._move_to_removed(record_dir, old_page)
                dossier['trang'] = [entry for entry in dossier['trang'] if entry['id'] != replace]
                dossier['op'] = {op_key: page_id for op_key, page_id in dossier['op'].items() if page_id != replace}
                position, file_name = old_page['stt'], old_page['tep']
                if old_page['loai'] != kind:
                    position = 1 + max((entry['stt'] for entry in dossier['trang'] if entry['loai'] == kind), default=0)
                    file_name = f'{kind} {position}.jpg'
            else:
                position = 1 + max((entry['stt'] for entry in dossier['trang'] if entry['loai'] == kind), default=0)
                file_name = f'{kind} {position}.jpg'
            temp = record_dir / f'.{file_name}.part'
            temp.write_bytes(jpeg)
            os.replace(temp, record_dir / file_name)
            (record_dir / THUMBNAIL_DIR).mkdir(exist_ok=True)
            thumb_temp = record_dir / THUMBNAIL_DIR / f'.{file_name}.part'
            thumb_temp.write_bytes(IMAGE.thumbnail(jpeg))
            os.replace(thumb_temp, record_dir / THUMBNAIL_DIR / file_name)   # /thu-nho không thấy ảnh ghi dở (11/11/2026)
            page = {'id': f't{secrets.token_hex(3)}', 'loai': kind, 'stt': position, 'tep': file_name,
                     'sha256': hashlib.sha256(jpeg).hexdigest(), 'kich_thuoc': len(jpeg), 'rong': width, 'cao': height, 'op': op,
                     'luc': _hour(time)}
            if warning:
                page['canh_bao'] = warning
            if crop is not None:
                page['cat'] = crop
                if crop['ok']:
                    (record_dir / CROP.name_root(file_name)).write_bytes(original)
            dossier['trang'].append(page)
            dossier['trang'].sort(key=lambda entry: (KINDS.index(entry['loai']), entry['stt']))
            dossier['op'][op] = page['id']
            self._update_cover(dossier, old_cover, handover_fill)
            self._save(dossier, 'trang', {'loai': kind, 'stt': position, 'thay': replace, **({'boi': 'giao_dien'} if handover_fill else {})}, time)
            return page, dossier, True

    def _move_to_removed(self, record_dir, page):
        (record_dir / REMOVED_DIR).mkdir(exist_ok=True)
        source = record_dir / page['tep']
        if source.exists():
            os.replace(source, record_dir / REMOVED_DIR / f'{Path(page["tep"]).stem}_{page["id"]}.jpg')
        original = record_dir / f'{Path(page["tep"]).stem}.goc.jpg'           # ảnh gốc trước khi cắt theo giấy (paper_cut.name_root)
        if original.exists():
            os.replace(original, record_dir / REMOVED_DIR / f'{Path(page["tep"]).stem}_{page["id"]}.goc.jpg')
        thumb = record_dir / THUMBNAIL_DIR / page['tep']
        if thumb.exists():
            thumb.unlink()

    def delete_page(self, dossier_id, page_id, time=None, handover_fill=False):
        """Bỏ một trang (ảnh vào _xoa/), đánh lại stt liên tục của loại đó (đổi tên file theo stt mới). giao_dien=True (trang Tiếp nhận):
        nhận cả hồ sơ đã Hoàn tất chưa chuyển, nhưng hồ sơ đó phải còn ít nhất một trang GCN (không thì không dựng được PDF khi chuyển)."""
        with self._lock:
            dossier = self.read(dossier_id)
            already_done = handover_fill and dossier['trang_thai'] in PENDING
            if dossier['trang_thai'] != CAPTURING and not already_done:
                raise WrongStatus(f'Hồ sơ đã {STATUS_NAMES[dossier["trang_thai"]].lower()}, không bỏ trang được')
            page = self.page_of(dossier, page_id)
            if already_done and page['loai'] == 'GCN' and sum(1 for entry in dossier['trang'] if entry['loai'] == 'GCN') <= 1:
                raise WrongStatus('Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN — thay trang này bằng file, hoặc Mở lại để chụp')
            record_dir = self.folder(dossier_id)
            old_cover = self._cover(dossier)
            self._move_to_removed(record_dir, page)
            dossier['trang'] = [entry for entry in dossier['trang'] if entry['id'] != page_id]
            dossier['op'] = {k: v for k, v in dossier['op'].items() if v != page_id}
            self._renumber(record_dir, dossier, page['loai'])
            self._update_cover(dossier, old_cover, handover_fill)
            if not any(entry['loai'] == 'GT' for entry in dossier['trang']):
                dossier.pop('gt_chep_tu', None)              # bỏ hết trang GT đã chép: hồ sơ không còn GT của hồ sơ kia
            return self._save(dossier, 'xoa_trang', {'loai': page['loai'], 'stt': page['stt'], **({'boi': 'giao_dien'} if handover_fill else {})}, time)

    def _renumber(self, record_dir, dossier, kind):
        pages = sorted((page for page in dossier['trang'] if page['loai'] == kind), key=lambda page: page['stt'])
        changed = [(page, position) for position, page in enumerate(pages, 1) if page['stt'] != position]
        for page, _ in changed:                                   # hai lượt qua tên tạm để không đè nhau
            os.replace(record_dir / page['tep'], record_dir / f'.{page["id"]}.doi')
            thumb = record_dir / THUMBNAIL_DIR / page['tep']
            if thumb.exists():
                os.replace(thumb, record_dir / THUMBNAIL_DIR / f'.{page["id"]}.doi')
            if (record_dir / f'{Path(page["tep"]).stem}.goc.jpg').exists():      # ảnh gốc trước khi cắt theo giấy đi theo trang
                os.replace(record_dir / f'{Path(page["tep"]).stem}.goc.jpg', record_dir / f'.{page["id"]}.goc.doi')
        for page, position in changed:
            page['stt'], page['tep'] = position, f'{kind} {position}.jpg'
            os.replace(record_dir / f'.{page["id"]}.doi', record_dir / page['tep'])
            if (record_dir / f'.{page["id"]}.goc.doi').exists():
                os.replace(record_dir / f'.{page["id"]}.goc.doi', record_dir / f'{kind} {position}.goc.jpg')
            if (record_dir / THUMBNAIL_DIR / f'.{page["id"]}.doi').exists():
                os.replace(record_dir / THUMBNAIL_DIR / f'.{page["id"]}.doi', record_dir / THUMBNAIL_DIR / page['tep'])

    # ---------------------------------------------------------------- sửa trang từ máy tính (13/11/2026, kế hoạch giai đoạn 2 mục 8)
    PAGE_ACTIONS = ('xoay_trai', 'xoay_phai', 'doi_loai', 'len', 'xuong')

    def _reorder(self, record_dir, dossier, new_positions):
        """moi = {id trang: (loại, stt)} cho MỌI trang → đổi tên file (ảnh + ảnh nhỏ + ảnh gốc trước khi cắt theo giấy "<tên>.goc.jpg") theo
        vị trí mới, hai lượt qua tên tạm để không đè nhau."""
        changed = [page for page in dossier['trang'] if (page['loai'], page['stt']) != new_positions[page['id']]]
        for page in changed:
            os.replace(record_dir / page['tep'], record_dir / f'.{page["id"]}.doi')
            thumb = record_dir / THUMBNAIL_DIR / page['tep']
            if thumb.exists():
                os.replace(thumb, record_dir / THUMBNAIL_DIR / f'.{page["id"]}.doi')
            if (record_dir / f'{Path(page["tep"]).stem}.goc.jpg').exists():
                os.replace(record_dir / f'{Path(page["tep"]).stem}.goc.jpg', record_dir / f'.{page["id"]}.goc.doi')
        for page in changed:
            page['loai'], page['stt'] = new_positions[page['id']]
            page['tep'] = f'{page["loai"]} {page["stt"]}.jpg'
            os.replace(record_dir / f'.{page["id"]}.doi', record_dir / page['tep'])
            if (record_dir / f'.{page["id"]}.goc.doi').exists():
                os.replace(record_dir / f'.{page["id"]}.goc.doi', record_dir / f'{Path(page["tep"]).stem}.goc.jpg')
            if (record_dir / THUMBNAIL_DIR / f'.{page["id"]}.doi').exists():
                os.replace(record_dir / THUMBNAIL_DIR / f'.{page["id"]}.doi', record_dir / THUMBNAIL_DIR / page['tep'])
        dossier['trang'].sort(key=lambda page: (KINDS.index(page['loai']), page['stt']))

    def _editable_record(self, dossier_id, rev):
        dossier = self.read(dossier_id)
        self._check_rev(dossier, rev)
        if dossier['trang_thai'] != CAPTURING and dossier['trang_thai'] not in PENDING:
            raise WrongStatus(f'Hồ sơ đã {STATUS_NAMES[dossier["trang_thai"]].lower()} — không sửa trang được (Thu hồi trước)')
        return dossier

    @staticmethod
    def _require_certificate_page(dossier, new_positions):
        if dossier['trang_thai'] in PENDING and not any(kind == 'GCN' for kind, _ in new_positions.values()):
            raise WrongStatus('Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN')

    def edit_page(self, dossier_id, page_id, work, rev=None, time=None):
        """Trang Tiếp nhận sửa một trang của hồ sơ chưa chuyển (đang chụp / đã Hoàn tất): xoay_trai / xoay_phai (ghi 'xoay' 0/90/180/270
        theo chiều kim đồng hồ — ảnh không ghi lại, áp lúc xem và lúc ghép PDF, như Bá Nin Quét), doi_loai (GCN ↔ GT, vào cuối loại kia),
        len / xuong (đổi chỗ với trang liền trước / sau cùng loại). Trang GCN 1 đổi → bia_rev + 1 (máy chủ đọc lại mã)."""
        if work not in self.PAGE_ACTIONS:
            raise ValueError('Việc sửa trang không hợp lệ')
        with self._lock:
            dossier = self._editable_record(dossier_id, rev)
            page = self.page_of(dossier, page_id)
            if work.startswith('xoay'):
                page['xoay'] = (int(page.get('xoay', 0)) + (90 if work == 'xoay_phai' else 270)) % 360
                return self._save(dossier, 'xoay_trang', {'loai': page['loai'], 'stt': page['stt'], 'xoay': page['xoay'], 'boi': 'giao_dien'}, time)
            new_positions = {entry['id']: (entry['loai'], entry['stt']) for entry in dossier['trang']}
            same_kind = sorted((entry for entry in dossier['trang'] if entry['loai'] == page['loai']), key=lambda entry: entry['stt'])
            if work == 'doi_loai':
                other_kind = 'GT' if page['loai'] == 'GCN' else 'GCN'
                for index, entry in enumerate(entry for entry in same_kind if entry['id'] != page_id):
                    new_positions[entry['id']] = (page['loai'], index + 1)
                new_positions[page_id] = (other_kind, 1 + sum(1 for entry in dossier['trang'] if entry['loai'] == other_kind))
            else:
                index = same_kind.index(page)
                other_index = index - 1 if work == 'len' else index + 1
                if not 0 <= other_index < len(same_kind):
                    raise WrongStatus('Trang này đã ở ' + ('đầu' if work == 'len' else 'cuối') + f' nhóm {page["loai"]}')
                new_positions[page_id], new_positions[same_kind[other_index]['id']] = (page['loai'], same_kind[other_index]['stt']), (page['loai'], page['stt'])
            self._require_certificate_page(dossier, new_positions)
            old_cover = self._cover(dossier)
            self._reorder(self.folder(dossier_id), dossier, new_positions)
            self._update_cover(dossier, old_cover, True)
            return self._save(dossier, 'sua_trang', {'viec': work, 'trang': page_id, 'boi': 'giao_dien'}, time)

    def straighten_page(self, dossier_id, page_id, root, rev=None, time=None):
        """Chỉnh 4 góc (14/11/2026): ghi trang['goc'] (0–1 theo ảnh gốc, nan.check_root) — ảnh gốc giữ nguyên, nắn lúc xem và lúc ghép PDF;
        goc=None bỏ nắn (Lấy lại ảnh gốc). Trang GCN 1 đổi hình → bia_rev + 1 (máy chủ đọc lại mã từ bìa đã nắn); mã đang là mã máy đọc
        thì cần kiểm lại, lý do 'bia_doi' (như thay trang bìa từ máy tính)."""
        from may_chu import nan
        root = None if root is None else nan.check_root(root)
        with self._lock:
            dossier = self._editable_record(dossier_id, rev)
            page = self.page_of(dossier, page_id)
            if root is None:
                page.pop('goc', None)
            else:
                page['goc'] = root
            if page['loai'] == 'GCN' and page['stt'] == 1:
                dossier['bia_rev'] = int(dossier.get('bia_rev', 0)) + 1
                if dossier.get('ma_nguon') == 'rapidocr':
                    dossier['can_kiem'], dossier['ly_do_kiem'] = True, 'bia_doi'
            return self._save(dossier, 'nan_trang', {'loai': page['loai'], 'stt': page['stt'], 'goc': root, 'boi': 'giao_dien'}, time)

    def change_group(self, dossier_id, rev=None, time=None):
        """Đổi chỗ cả nhóm: mọi trang GCN thành GT và ngược lại, giữ thứ tự trong nhóm (người chụp chụp GT vào mục GCN và ngược lại)."""
        with self._lock:
            dossier = self._editable_record(dossier_id, rev)
            if not dossier['trang']:
                raise WrongStatus('Hồ sơ chưa có trang nào')
            new_positions = {page['id']: ('GT' if page['loai'] == 'GCN' else 'GCN', page['stt']) for page in dossier['trang']}
            self._require_certificate_page(dossier, new_positions)
            old_cover = self._cover(dossier)
            self._reorder(self.folder(dossier_id), dossier, new_positions)
            self._update_cover(dossier, old_cover, True)
            return self._save(dossier, 'doi_nhom', {'boi': 'giao_dien'}, time)

    # ---------------------------------------------------------------- dùng GT của hồ sơ khác (13/11/2026)
    def source_gt(self, dossier_id):
        """Hồ sơ lấy được GT cho ho_so_id: cùng ngày, cùng địa bàn, chưa hủy, có trang GT, không phải chính nó — mới nhất trước."""
        target = self.read(dossier_id)
        return sorted((record for record in self.list_date(self.date_of(dossier_id))
                       if record['id'] != dossier_id and record.get('trang_thai') != CANCELLED and record.get('dia_ban') == target.get('dia_ban')
                       and any(page['loai'] == 'GT' for page in record.get('trang', []))),
                      key=lambda record: record.get('tao_luc', ''), reverse=True)

    def copy_gt(self, dossier_id, source_id, rev=None, time=None):
        """Một chủ nhiều GCN cùng một CCCD: chép mọi trang GT của hồ sơ nguon_id thành file riêng của hồ sơ ho_so_id (ảnh + ảnh nhỏ,
        GT 1…n theo thứ tự trang nguồn, sha256 tính lại), ghi 'gt_chep_tu' = nguon_id + sự kiện 'copy_gt'. Từ chối (SaiTrangThai) khi hồ
        sơ đích không đang chụp / đã có GT, nguồn là chính nó / khác ngày / khác địa bàn / đã hủy / không có GT. Gọi lại với cùng nguồn
        (điện thoại gửi lại vì mất mạng) → trả hồ sơ, không chép lần hai."""
        with self._lock:
            dossier = self.read(dossier_id)
            has_gt = any(source_page['loai'] == 'GT' for source_page in dossier['trang'])
            if has_gt and dossier.get('gt_chep_tu') == source_id:
                return dossier
            self._check_rev(dossier, rev)
            if dossier['trang_thai'] != CAPTURING:
                raise WrongStatus(f'Hồ sơ đã {STATUS_NAMES[dossier["trang_thai"]].lower()}, không chép GT vào được')
            if has_gt:
                raise WrongStatus('Hồ sơ này đã có trang GT — xóa các trang GT đang có trước nếu muốn dùng GT của hồ sơ khác')
            if source_id == dossier_id:
                raise WrongStatus('Chọn một hồ sơ khác để lấy GT')
            source = self.read(source_id)
            if self.date_of(source_id) != self.date_of(dossier_id):
                raise WrongStatus('Chỉ dùng được GT của hồ sơ chụp cùng ngày')
            if source.get('dia_ban') != dossier.get('dia_ban'):
                raise WrongStatus('Chỉ dùng được GT của hồ sơ cùng địa bàn')
            if source.get('trang_thai') == CANCELLED:
                raise WrongStatus('Hồ sơ lấy GT đã bị hủy — chọn hồ sơ khác')
            pages = sorted((source_page for source_page in source['trang'] if source_page['loai'] == 'GT'), key=lambda source_page: source_page['stt'])
            if not pages:
                raise WrongStatus('Hồ sơ được chọn chưa có trang GT — chọn hồ sơ khác')
            record_dir, source_dir = self.folder(dossier_id), self.folder(source_id)
            (record_dir / THUMBNAIL_DIR).mkdir(exist_ok=True)
            for position, source_page in enumerate(pages, 1):
                try:
                    jpeg = (source_dir / source_page['tep']).read_bytes()
                except OSError:
                    raise Missing(f'Hồ sơ được chọn thiếu ảnh GT trang {source_page["stt"]} — chọn hồ sơ khác hoặc chụp GT') from None
                try:
                    thumb = (source_dir / THUMBNAIL_DIR / source_page['tep']).read_bytes()
                except OSError:
                    from may_chu import anh as IMAGE
                    thumb = IMAGE.thumbnail(jpeg)
                file_name = f'GT {position}.jpg'
                for destination, data in ((record_dir / file_name, jpeg), (record_dir / THUMBNAIL_DIR / file_name, thumb)):
                    temp = destination.with_name(f'.{file_name}.part')
                    temp.write_bytes(data)
                    os.replace(temp, destination)
                op_id = f'chep-{source_id}-{source_page["id"]}'
                page = {'id': f't{secrets.token_hex(3)}', 'loai': 'GT', 'stt': position, 'tep': file_name, 'sha256': hashlib.sha256(jpeg).hexdigest(),
                         'kich_thuoc': len(jpeg), 'rong': source_page.get('rong'), 'cao': source_page.get('cao'), 'op': op_id, 'luc': _hour(time)}
                if source_page.get('canh_bao'):
                    page['canh_bao'] = source_page['canh_bao']
                dossier['trang'].append(page)
                dossier['op'][op_id] = page['id']
            dossier['trang'].sort(key=lambda source_page: (KINDS.index(source_page['loai']), source_page['stt']))
            dossier['gt_chep_tu'] = source_id
            return self._save(dossier, 'chep_gt', {'tu': source_id, 'ma': source.get('ma'), 'so_trang': len(pages)}, time)

    def write_suggestion(self, dossier_id, code, need_check, response_staff, point=None, time=None, reason='', cover_rev=None):
        """Kết quả RapidOCR cho trang GCN đầu: đặt mã nếu chưa có mã do tay đặt; luôn ghi ma_goi_y / ứng viên / ly_do_kiem.
        bia_rev (đợt A): số bìa lúc gửi OCR — bìa đã đổi trong lúc OCR chạy (chụp lại / xóa trang đầu) thì bỏ kết quả, trả hồ sơ nguyên.
        Mã OCR trùng với hồ sơ khác trong ngày (chưa hủy / chưa chuyển) → cả hai cần kiểm, lý do 'trung_ngay'."""
        with self._lock:
            dossier = self.read(dossier_id)
            if cover_rev is not None and int(cover_rev) != int(dossier.get('bia_rev', 0)):
                return dossier
            dossier['ma_goi_y'], dossier['ma_ung_vien'], dossier['ma_diem'] = code, list(response_staff or []), point
            dossier['ly_do_kiem'] = reason or ('khong_doc_duoc' if not code else '')
            if dossier['ma_nguon'] not in ('tay_dien_thoai', 'tay_giao_dien') and dossier['trang_thai'] in (CAPTURING, WAITING_CONVERT):
                clean_code = ingest.code_from_folder(code) if code else ''
                dossier['ma'] = clean_code or None
                dossier['can_kiem'] = bool(need_check) or not clean_code
                dossier['ma_nguon'] = 'rapidocr' if clean_code else None
                if clean_code:
                    self._mark_same_day_duplicate(dossier, clean_code, time)
            return self._save(dossier, 'goi_y_ma', {'ma': code, 'can_kiem': bool(dossier['can_kiem']), 'ung_vien': list(response_staff or []),
                                                 'ly_do': dossier['ly_do_kiem']}, time)

    def _mark_same_day_duplicate(self, dossier, code, time=None):
        """Hồ sơ khác cùng ngày có cùng mã (không phân biệt hoa thường), chưa hủy / chưa chuyển → cả hai can_kiem, ly_do 'trung_ngay'
        (như Bá Nin Quét hạ mã tự đọc trùng trong lô xuống "gợi ý"); hồ sơ kia chỉ bị đánh dấu khi mã của nó do máy đọc."""
        code_key = config.dossier_code_key(code)
        found_duplicate = False
        for other in self.list_date(self.date_of(dossier['id'])):
            if other['id'] == dossier['id'] or not other.get('ma') or other.get('trang_thai') in (CANCELLED, CONVERTED) or config.dossier_code_key(other['ma']) != code_key:
                continue
            found_duplicate = True
            if other.get('ma_nguon') == 'rapidocr' and not other.get('can_kiem'):
                other['can_kiem'], other['ly_do_kiem'] = True, 'trung_ngay'
                self._save(other, 'trung_ngay', {'voi': dossier['id'], 'ma': code}, time)
        if found_duplicate:
            dossier['can_kiem'], dossier['ly_do_kiem'] = True, 'trung_ngay'

    def set_code(self, dossier_id, code, boi, rev=None, time=None):
        """Người sửa mã (boi = 'dien_thoai' | 'giao_dien'): mã qua ingest.code_from_folder (ValueError nếu không dùng được làm thư mục);
        hồ sơ đã chuyển / hủy → SaiTrangThai. can_kiem về False; hồ sơ trùng / lỗi chuyển quay về chờ chuyển."""
        clean_code = ingest.code_from_folder(code or '')
        if not clean_code:
            raise ValueError(ERROR_CODE)
        with self._lock:
            dossier = self.read(dossier_id)
            self._check_rev(dossier, rev)
            if dossier['trang_thai'] in (CONVERTED, CANCELLED):
                raise WrongStatus(f'Hồ sơ đã {STATUS_NAMES[dossier["trang_thai"]].lower()} — đổi mã theo quy tắc của thư mục quét')
            old_code = dossier['ma']
            dossier['ma'], dossier['can_kiem'], dossier['ma_nguon'], dossier['ly_do_kiem'] = clean_code, False, f'tay_{boi}', ''
            if dossier['trang_thai'] in (DUPLICATE, CONVERT_ERROR):
                dossier['trang_thai'] = WAITING_CONVERT
            return self._save(dossier, 'sua_ma', {'tu': old_code, 'den': clean_code, 'boi': boi}, time)

    def _unknown_code(self, dossier):
        day = self.date_of(dossier['id'])
        existing = {record.get('ma') for record in self.list_date(day)}
        number = 1
        while f'{PENDING_CLEAR}_{day.replace("-", "")}_{number}' in existing:
            number += 1
        return f'{PENDING_CLEAR}_{day.replace("-", "")}_{number}'

    def complete(self, dossier_id, rev=None, time=None):
        """Người chụp bấm Hoàn tất: cần ≥ 1 trang GCN; chưa có mã → CHUARO_<ngày>_<n>, can_kiem=True. → cho_chuyen."""
        with self._lock:
            dossier = self.read(dossier_id)
            self._check_rev(dossier, rev)
            if dossier['trang_thai'] == WAITING_CONVERT:
                return dossier
            if dossier['trang_thai'] != CAPTURING:
                raise WrongStatus(f'Hồ sơ đã {STATUS_NAMES[dossier["trang_thai"]].lower()}')
            if not any(page['loai'] == 'GCN' for page in dossier['trang']):
                raise WrongStatus('Chưa có trang GCN nào — chụp ít nhất trang bìa GCN trước khi Hoàn tất')
            if not dossier['ma']:
                dossier['ma'], dossier['can_kiem'], dossier['ma_nguon'] = self._unknown_code(dossier), True, 'cho_san'
            dossier['trang_thai'] = WAITING_CONVERT
            if dossier.pop('mo_lai', None):
                self._write_reopened(dossier_id, False)
            return self._save(dossier, 'hoan_tat', {'ma': dossier['ma'], 'can_kiem': dossier['can_kiem']}, time)

    def open_again(self, dossier_id, rev=None, time=None, boi=None):
        """Trang Tiếp nhận mở lại hồ sơ đã Hoàn tất (chờ chuyển / trùng / lỗi chuyển) để chụp lại trên điện thoại → dang_chup + cờ
        'open_again' (điện thoại nào đã ghép nối cũng mở được — ung_dung.ho_so_cua). Đã chuyển / hủy → SaiTrangThai (Thu hồi trước).
        boi (13/11/2026): tên điện thoại khi chính điện thoại mở lại để chụp bổ sung — ghi vào sự kiện."""
        with self._lock:
            dossier = self.read(dossier_id)
            self._check_rev(dossier, rev)
            if dossier['trang_thai'] not in (CAPTURING, *PENDING):
                raise WrongStatus(f'Hồ sơ đã {STATUS_NAMES[dossier["trang_thai"]].lower()} — không mở lại để chụp được')
            dossier['trang_thai'], dossier['mo_lai'] = CAPTURING, True
            self._write_reopened(dossier_id, True)
            return self._save(dossier, 'mo_lai', {'boi': boi} if boi else None, time)

    def change_village(self, dossier_id, village, rev=None, time=None):
        """Trang Tiếp nhận sửa thôn của hồ sơ chưa chuyển (thon đã kiểm có trong danh sách thôn bởi bên gọi); hồ sơ trùng / lỗi chuyển
        quay về chờ chuyển (thôn khác thì lý do trùng có thể hết)."""
        with self._lock:
            dossier = self.read(dossier_id)
            self._check_rev(dossier, rev)
            if dossier['trang_thai'] in (CONVERTED, CANCELLED):
                raise WrongStatus(f'Hồ sơ đã {STATUS_NAMES[dossier["trang_thai"]].lower()} — không đổi thôn được ở đây')
            old_village, dossier['thon'] = dossier.get('thon'), config.unit_name(village)
            if dossier['trang_thai'] in (DUPLICATE, CONVERT_ERROR):
                dossier['trang_thai'] = WAITING_CONVERT
            return self._save(dossier, 'doi_thon', {'tu': old_village, 'den': dossier['thon']}, time)

    def revoke(self, dossier_id, only_detail=None, time=None):
        """Hồ sơ đã chuyển → chờ chuyển, sau khi bên gọi (trang Tiếp nhận) đã dời thư mục của nó khỏi ho_so_quet và gỡ kết quả OCR.
        'chuyen' giữ lại nơi đã chuyển cũ + chi_tiet ({'folder', 'phien': […]}) dưới khóa 'revoke'."""
        with self._lock:
            dossier = self.read(dossier_id)
            if dossier['trang_thai'] != CONVERTED:
                raise WrongStatus(f'Hồ sơ đang {STATUS_NAMES[dossier["trang_thai"]].lower()}, chỉ thu hồi hồ sơ Đã chuyển')
            dossier['trang_thai'] = WAITING_CONVERT
            dossier['chuyen'] = {'ly_do': '', 'thu_hoi': {'luc': _hour(time), 'dich_cu': (dossier.get('chuyen') or {}).get('dich', ''), **(only_detail or {})}}
            from may_chu import don_vung_cho
            don_vung_cho.restore_images(self, dossier_id)           # ảnh đã dọn vào _thung_rac (13/11/2026) về lại để chuyển lại được
            return self._save(dossier, 'thu_hoi', only_detail, time)

    def cancel(self, dossier_id, time=None, boi=None):
        """Bỏ hồ sơ (người chụp, hoặc boi='giao_dien': nút Xóa hồ sơ của trang Tiếp nhận) — chỉ đổi trạng thái, ảnh còn nguyên trong thư mục."""
        with self._lock:
            dossier = self.read(dossier_id)
            if dossier['trang_thai'] == CONVERTED:
                raise WrongStatus('Hồ sơ đã chuyển vào thư mục quét, không hủy được ở đây')
            dossier['trang_thai'] = CANCELLED
            if dossier.pop('mo_lai', None):
                self._write_reopened(dossier_id, False)
            return self._save(dossier, 'huy', {'boi': boi} if boi else None, time)

    def set_status(self, dossier_id, status, event, only_detail=None, convert=None, time=None):
        """chuyen.py ghi kết quả bàn giao (da_chuyen / trung / loi_chuyen)."""
        if status not in STATUSES:
            raise ValueError(status)
        with self._lock:
            dossier = self.read(dossier_id)
            dossier['trang_thai'] = status
            if convert is not None:
                dossier['chuyen'] = convert
            return self._save(dossier, event, only_detail, time)


# -------------------------------------------------------------------- tổng hợp cho trang Tiếp nhận / báo cáo
def missing(dossier):
    """Hồ sơ còn thiếu gì theo số trang (13/11/2026 — nhãn ở danh sách của điện thoại, như "Bổ sung hồ sơ cũ" của Bá Nin Quét; cùng
    quy tắc số trang lạ của trang Tiếp nhận): 'thiếu GCN', 'GCN mới 1 trang', 'thiếu GT', 'GT lẻ mặt' — nối bằng ' · ', '' khi đủ."""
    certificate_count = sum(1 for page in dossier.get('trang', []) if page['loai'] == 'GCN')
    id_page_count = sum(1 for page in dossier.get('trang', []) if page['loai'] == 'GT')
    return ' · '.join(part for part in ('thiếu GCN' if certificate_count == 0 else 'GCN mới 1 trang' if certificate_count == 1 else '',
                                  'thiếu GT' if id_page_count == 0 else 'GT lẻ mặt' if id_page_count % 2 else '') if part)


def summary(records):
    """Danh sách ho_so.json → số liệu: tổng, theo trạng thái, cần kiểm mã, đã sửa mã, theo thôn, theo thiết bị, số trang (bỏ hồ sơ hủy)."""
    active = [record for record in records if record.get('trang_thai') != CANCELLED]
    summary = {'tong': len(active), 'huy': len(records) - len(active), 'trang_thai': {status_key: 0 for status_key in STATUSES if status_key != CANCELLED},
           'can_kiem': 0, 'da_sua_ma': 0, 'thon': {}, 'thiet_bi': {}, 'trang': {'GCN': 0, 'GT': 0}}
    for record in active:
        status = record.get('trang_thai', CAPTURING)
        summary['trang_thai'][status] = summary['trang_thai'].get(status, 0) + 1
        summary['can_kiem'] += bool(record.get('can_kiem')) and status != CONVERTED
        summary['da_sua_ma'] += any(event.get('loai') == 'sua_ma' for event in record.get('su_kien', []))
        summary['thon'][record.get('thon', '')] = summary['thon'].get(record.get('thon', ''), 0) + 1
        device_name = (record.get('thiet_bi') or {}).get('ten') or (record.get('thiet_bi') or {}).get('id') or '?'
        summary['thiet_bi'][device_name] = summary['thiet_bi'].get(device_name, 0) + 1
        for page in record.get('trang', []):
            summary['trang'][page['loai']] = summary['trang'].get(page['loai'], 0) + 1
    return summary
