"""Bàn giao hồ sơ ở vùng chờ (cho_chuyen) vào dau_vao/ho_so_quet/<thôn>/<Mã>/ để Bước 4 OCR như hồ sơ quét thường.

Cách làm để Bước 4 đang chạy không bao giờ thấy hồ sơ dở: dựng trọn gói trong tiep_nhan/_chuyen/<id>/<Mã>/ (PDF "<Mã> - GCN.pdf",
"<Mã> - GT.pdf" bằng ingest.merge_pdf; ảnh gốc ở lại vùng chờ, không chép _anh_da_ghep/ — người dùng 09/11/2026) rồi MỘT lệnh
rename sang thư mục thôn (cùng ổ). Không dùng ingest.save_upload vì nó ghi từng ảnh vào cây thôn rồi ghép cả thôn. Trang người dùng
đã xoay trên trang Tiếp nhận (trang['xoay'], 13/11/2026) được xoay vào bản tạm trong _chuyen/<id>/ trước khi ghép — ảnh gốc không đổi.
PDF không ghi ngày / /ID nên cùng ảnh, cùng tên ra cùng byte (test giữ điều này).

Trùng (từ chối, không tự thêm " (2)" vì Bước 4 coi đó là hồ sơ khác): đã có thư mục cùng mã trong thôn, mã đã OCR ở phiên nào của địa
bàn (config.ocr_done_dossier), hoặc hồ sơ khác trong vùng chờ cùng mã đang chờ / đã chuyển. Người quản trị sửa mã rồi chuyển lại."""

import shutil

import config
from may_chu import kho_tam as TEMP_STORE
from ocr import ingest


def check_center(code, village, dd, store=None, set_result_id=None, dkdd=False, set_result_session=()):
    """'' khi mã dùng được trong thôn này; ngược lại câu lý do tiếng Việt. ddk=True (trang Nhập đơn, Lưu vào hồ sơ): hồ sơ đơn ĐKĐĐ
    chưa có GCN — thư mục đích là dau_vao/bieu_mau_da_ky/<thôn>/ (Bước 4 --loai ddk đọc), không phải ho_so_quet/. bo_qua_phien: phiên
    không tính là đã OCR (Lưu thay đổi đơn sang thôn khác: kết quả của chính đơn ở phiên thôn cũ sắp được gỡ)."""
    folder_name = ingest.dossier_folder_name(config.nfc(code))
    code_key = config.dossier_code_key(code)
    try:
        source_root = (config.dkdd_source_folder(village, dd['INPUT_SIGNED_FORMS']) if dkdd
               else config.ocr_source_folder(village, dd['INPUT_DOSSIER']))
    except ValueError as error:
        return str(error)
    if source_root.is_dir():
        for path in source_root.iterdir():
            if path.is_dir() and config.dossier_code_key(path.name) == code_key:
                where = 'thư mục đơn đã ký (bieu_mau_da_ky)' if dkdd else 'thư mục quét'
                return f'Đã có thư mục "{path.name}" trong {where} của thôn {village} — kiểm lại mã hoặc hồ sơ chụp trùng'
    ocr_history = config.ocr_done_dossier(only_code=[code], batch_dir=dd['BATCH_DIR']) if dd.get('BATCH_DIR') else {}
    sessions = sorted({x['phien'] for x in ocr_history.get(code_key, ())} - set(set_result_session))
    if sessions:
        return f'Mã {folder_name} đã OCR ở phiên {", ".join(sessions)} — hồ sơ chụp trùng hoặc đọc sai mã'
    if store is not None:
        for day in store.dates():
            for record in store.list_date(day):
                if record['id'] != set_result_id and record.get('ma') and config.dossier_code_key(record['ma']) == code_key\
                        and record.get('trang_thai') in (TEMP_STORE.WAITING_CONVERT, TEMP_STORE.CONVERTED):
                    captured_at = str(record.get('tao_luc', ''))[:16].replace('T', ' ')
                    return (f'Trùng mã với hồ sơ chụp lúc {captured_at} ({(record.get("thiet_bi") or {}).get("ten", "")}, '
                            f'{TEMP_STORE.STATUS_NAMES.get(record.get("trang_thai"), "")})')
    return ''


def _page_image(source_dir, page, temp_dir):
    """Đường dẫn ảnh đưa vào PDF cho một trang: ảnh gốc, hoặc bản đã nắn 4 góc ('goc', 14/11/2026 — may_chu/nan.py) / xoay ('xoay')
    ghi vào thư mục tạm của lần chuyển."""
    from may_chu import nan as flatten
    path = source_dir / page['tep']
    if not int(page.get('xoay') or 0) % 360 and not page.get('goc'):
        return path
    rotated_path = temp_dir / f'.xoay_{page["id"]}.jpg'
    rotated_path.write_bytes(flatten.image_page(path.read_bytes(), page))
    return rotated_path


def convert_in_dossier_scan(store, dossier_id, dd):
    """→ ho_so sau khi chuyển (trang_thai da_chuyen | trung | loi_chuyen; ho_so['chuyen'] = {'luc', 'dich', 'pdf', 'ly_do'})."""
    record = store.read(dossier_id)
    if record['trang_thai'] != TEMP_STORE.WAITING_CONVERT:
        raise TEMP_STORE.WrongStatus(f'Hồ sơ đang ở trạng thái "{TEMP_STORE.STATUS_NAMES[record["trang_thai"]]}", chỉ chuyển hồ sơ Chờ chuyển')
    code = ingest.code_from_folder(record.get('ma') or '')
    if not code:
        return store.set_status(dossier_id, TEMP_STORE.CONVERT_ERROR, 'loi', {'ly_do': 'chưa có mã hợp lệ'},
                                  convert={'ly_do': 'Chưa có mã hồ sơ hợp lệ — sửa mã rồi chuyển lại'})
    reason = check_center(code, record['thon'], dd, store, set_result_id=dossier_id)
    if reason:
        return store.set_status(dossier_id, TEMP_STORE.DUPLICATE, 'trung', {'ly_do': reason}, convert={'ly_do': reason})
    source_dir = store.folder(dossier_id)
    folder_name = ingest.dossier_folder_name(code)
    temp_root = store.root / TEMP_STORE.CONVERT_DIR / dossier_id
    temp_dir = temp_root / folder_name
    shutil.rmtree(temp_root, ignore_errors=True)
    temp_dir.mkdir(parents=True)
    pdf_names = []
    try:
        for kind in TEMP_STORE.KINDS:
            images = [_page_image(source_dir, page, temp_root) for page in sorted((page for page in record['trang'] if page['loai'] == kind), key=lambda page: page['stt'])]
            if not images:
                continue
            if config.SERVER_CLARIFY_PDF:                  # làm rõ màu (clarify.py): bản tạm trong _chuyen/<id>/, ảnh vùng chờ không đổi
                from may_chu import lam_ro as enhance
                images = enhance.clarify_in(images, temp_root / f'_lam_ro_{kind}')
            ingest.merge_pdf(images, temp_dir / f'{code} - {kind}.pdf')
            pdf_names.append(f'{code} - {kind}.pdf')
        destination = config.ocr_source_folder(record['thon'], dd['INPUT_DOSSIER']) / folder_name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            shutil.rmtree(temp_root, ignore_errors=True)
            reason = f'Thư mục "{folder_name}" vừa xuất hiện trong thôn {record["thon"]} — kiểm lại'
            return store.set_status(dossier_id, TEMP_STORE.DUPLICATE, 'trung', {'ly_do': reason}, convert={'ly_do': reason})
        temp_dir.rename(destination)                                   # cùng ổ: nguyên tử — Bước 4 chỉ thấy thư mục đã đủ file
    except (OSError, ValueError) as error:
        shutil.rmtree(temp_root, ignore_errors=True)
        reason = getattr(error, 'strerror', None) or str(error)       # OSError: chỉ câu lỗi, không đường dẫn tuyệt đối ra giao diện / điện thoại (11/11/2026)
        return store.set_status(dossier_id, TEMP_STORE.CONVERT_ERROR, 'loi', {'ly_do': reason}, convert={'ly_do': f'Không dựng được hồ sơ: {reason}'})
    shutil.rmtree(temp_root, ignore_errors=True)
    relative_path = str(destination.relative_to(dd['LOCALITY_DIR'])).replace('\\', '/') if dd.get('LOCALITY_DIR') else str(destination)
    return store.set_status(dossier_id, TEMP_STORE.CONVERTED, 'chuyen', {'dich': relative_path, 'pdf': pdf_names},
                              convert={'luc': TEMP_STORE._hour(), 'dich': relative_path, 'pdf': pdf_names, 'ly_do': ''})
