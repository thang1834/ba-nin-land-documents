"""
Lưu vào hồ sơ → ghi THẲNG kết quả vào phiên đơn ĐKĐĐ ddk_<thôn> (11/11/2026, người dùng: đơn gõ ở trang Nhập đơn đăng ký đã chuẩn,
"không cần rà soát" — trước đó Lưu chỉ ghi hai PDF rồi Bước 4 --loai ddk OCR lại chính tờ đơn vừa in bằng LLM, vừa tốn vừa có thể sai).

Sau khi don_dang_ky.save_dossier ghi "<Mã> - GCN.pdf" (đơn đã ký) + "<Mã> - GT.pdf" (CCCD) vào dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/,
ghi_phien làm đúng những gì Bước 4 chế độ đơn ĐKĐĐ làm cho một hồ sơ (4_ocr_processor._complete_dossier_dkdd / _result_dkdd /
ocr_dkdd_form [3] [4]) nhưng từ dữ liệu gõ thay vì văn bản OCR:
  - tiếp nhận bản sao PDF vào dot/ddk_<thôn>/ho_so/<Mã>/ (ingest.ingest_supplement — trang Rà soát / Bước 5 --xuat-ho-so đọc từ đây);
  - don = don_tu_form (cùng dạng don_dkdd.parse_application_pages, src None), persons = nguoi_tu_cccd (họ tên, số, ngày sinh, giới tính, địa chỉ
    từ mã QR trên thẻ do điện thoại đọc — may_chu/cccd.parse_qr; không có thẻ → [] và dòng ghi "thiếu CCCD" như Bước 4);
  - rows = don_dkdd.build_application_rows (mỗi thửa một dòng Biểu 01, C = CHUACOGIAY_…, AY Loại 5) + _id / _phan_loai, JSON <Mã>.json
    (loai_ho_so DDK, 'nguon': 'nhap_don' — Bước 4 ddk thấy JSON thì bỏ qua hồ sơ, không OCR lại; Ép chạy lại vẫn OCR được);
  - manifest.json + tong_ket.json của phiên gộp như Bước 4 (merge_manifest / merge_total_result của 4_ocr_processor);
  - nối dòng vào bảng rà soát của phiên (review.append_review — chưa có bảng thì write_review) rồi đặt ngay "Đã kiểm" + ghi chú người kiểm
    GHI_CHU_NHAP_DON (review.update_review): Bước 5 xuất luôn, trang Rà soát hiện dòng đã kiểm, không bắt rà lại;
  - hẹn ghi sổ theo dõi ở nền (so_nen.scheduler().schedule — như trang Rà soát sau mỗi lần lưu).
Mọi lỗi ở đây ném LoiGhiPhien (câu tiếng Việt): PDF đã nằm trong bieu_mau_da_ky nên Bước 4 ddk vẫn OCR được hồ sơ sau.
Chỉ chế độ máy (như Bước 4 ddk).
"""

from datetime import date, datetime
from pathlib import Path

from core import don_dang_ky as registration_form, paths, so_nen
from ocr import don_dkdd, ingest, review, validate
from ocr.extract import parse_area

TYPED_FORM_NOTE = 'Nhập từ trang Nhập đơn đăng ký (dữ liệu gõ, không OCR) — không cần rà soát'
SOURCE = 'nhap_don'


class SessionWriteError(Exception):
    """Không ghi được kết quả vào phiên ddk_<thôn> (PDF trong bieu_mau_da_ky vẫn còn — Bước 4 chế độ OCR đơn ĐKĐĐ sẽ OCR hồ sơ)."""


def _field(raw, value=None):
    """Trường kiểu don_dkdd._field từ ô gõ (không có nguồn ảnh)."""
    return don_dkdd._field(raw, value, None)


def form_from_input(form_kind, data):
    """Ô nhập của trang (dict sau nhap_don.chuan_bi) → dict cùng dạng don_dkdd.parse_application_pages: ho_ten, so_cccd, dia_chi_chu, dien_thoai,
    thoi_diem, so_luong_thua, ngay_ky (hôm nay), thua [{so_thua, so_to, dia_chi, dien_tich, loai_dat, thoi_han, nguon_goc}], trang 1,
    issues []. Mẫu nhiều thửa: mỗi dòng bảng có chữ một thửa; mẫu một thửa: ô thua / to …"""
    compact = registration_form._compact
    if form_kind == 'nnN':
        parcels = [{'thua': compact(entered.get('thua')), 'to': compact(entered.get('to')), 'dia_chi': compact(entered.get('dia_chi')), 'dien_tich': compact(entered.get('dien_tich')),
               'loai_dat': compact(entered.get('loai_dat')), 'thoi_han': compact(entered.get('thoi_han')), 'nguon_goc': compact(entered.get('nguon_goc'))} for entered in registration_form.entered_parcels(data)]
        since = ''
    else:
        parcels = [{output_key: compact(data.get(input_key)) for output_key, input_key in (('thua', 'thua'), ('to', 'to'), ('dia_chi', 'dia_chi_thua'), ('dien_tich', 'dien_tich'),
                                              ('loai_dat', 'loai_dat'), ('thoi_han', 'thoi_han'), ('nguon_goc', 'nguon_goc'))}]
        since = compact(registration_form._start_date_text(data.get('thoi_diem')))
    form = {'trang': 1, 'issues': [], 'thua': [],
           'ho_ten': _field(compact(data.get('ho_ten')), compact(data.get('ho_ten')).upper()), 'so_cccd': _field(compact(data.get('cccd'))),
           'dia_chi_chu': _field(compact(data.get('dia_chi'))), 'dien_thoai': _field(compact(data.get('dien_thoai'))),
           'so_luong_thua': _field(str(len(parcels)), len(parcels)), 'ngay_ky': _field(registration_form.today().strftime('%d/%m/%Y')), 'thoi_diem': _field(since)}
    for parcel in parcels:
        form['thua'].append({'so_thua': _field(parcel['thua'], validate.sheet_parcel_number(parcel['thua'])), 'so_to': _field(parcel['to'], validate.sheet_parcel_number(parcel['to'])),
                            'dia_chi': _field(parcel['dia_chi']), 'dien_tich': _field(parcel['dien_tich'], parse_area(parcel['dien_tich'])),
                            'loai_dat': _field(parcel['loai_dat'], parcel['loai_dat'].upper()), 'thoi_han': _field(parcel['thoi_han']),
                            'nguon_goc': _field(parcel['nguon_goc'])})
    return form


def _parse_date(text):
    """'15/10/1993' (mã QR) → date; khác → ''."""
    try:
        return datetime.strptime(str(text or '').strip(), '%d/%m/%Y').date()
    except ValueError:
        return ''


def persons_from_id_card(id_card):
    """Kết quả đọc thẻ của điện thoại (phiên đơn, may_chu/cccd: so, ho_ten, ngay_sinh dd/mm/yyyy, gioi_tinh, dia_chi, nguon qr | chu)
    → persons cùng dạng extract.merge_cards cho don_dkdd.build_application_rows; không có số → []."""
    card = id_card or {}
    number = str(card.get('so') or '').strip()
    if not number:
        return []
    source = {'file': '', 'page': 0, 'bbox': None, 'conf': None, 'nguon': card.get('nguon') or ''}
    return [{'so_dinh_danh': number, 'so_dinh_danh_mat_truoc': number, 'loai_giay': 'CCCD',
             'ho_ten': {'raw': card.get('ho_ten') or '', 'value': ' '.join(str(card.get('ho_ten') or '').split()), 'src': source},
             'ngay_sinh': {'raw': card.get('ngay_sinh') or '', 'value': _parse_date(card.get('ngay_sinh')), 'src': source},
             'gioi_tinh': {'raw': card.get('gioi_tinh') or '', 'value': ' '.join(str(card.get('gioi_tinh') or '').split()), 'src': source},
             'thuong_tru': {'raw': card.get('dia_chi') or '', 'value': ' '.join(str(card.get('dia_chi') or '').split()), 'src': source},
             'nguon': card.get('nguon') or '', 'issues': []}]


def build_record(code, form_kind, data, id_card, commune_code, files, tracker_path=None, first_id=1):
    """→ (ho_so JSON như Bước 4 ddk, rows) từ dữ liệu gõ; files {'GCN': [tên], 'GT': [tên]}. tracker_path: sổ theo dõi để đối chiếu (None bỏ).
    first_id: số của ID dòng đầu ('<Mã>#<first_id>') — đơn đã lưu được sửa rồi lưu lại vào cùng phiên đánh số tiếp sau dòng cũ đã Loại bỏ
    (như hồ sơ OCR lại của Bước 4; JSON ghi 'id_dau' khi khác 1)."""
    form = form_from_input(form_kind, data)
    persons = persons_from_id_card(id_card)
    rows, issues = don_dkdd.build_application_rows(code, form, persons, [], files, commune_code, page_number='nhập đơn')
    tracker_matches = don_dkdd.compare_register(rows, tracker_path) if tracker_path else 0
    for row_number, row in enumerate(rows, first_id):
        row['_id'] = f'{code}#{row_number}'
        row['_phan_loai'] = validate.classify(row)
    record = {'ma_ho_so': code, 'loai_ho_so': don_dkdd.DOSSIER_TYPE, 'ma_xa': commune_code, 'thu_muc_nguon': ingest.dossier_folder_name(code),
             'nguon': SOURCE, 'documents': [], 'people': persons, 'certificate': None, 'don': form, 'rows': rows, 'issues': issues,
             'gt_orphans': [], 'khop_so': tracker_matches}
    if first_id != 1:
        record['id_dau'] = first_id
    return record, rows


def write_session(code, hamlet, locality, form_kind, data, id_card, schedule_tracker=True):
    """Ghi kết quả của hồ sơ <Mã> (PDF đã nằm ở bieu_mau_da_ky/<thôn>/<Mã>/) vào phiên ddk_<thôn> của địa bàn dd (config.require_locality()).
    → {'phien', 'row_count', 'json' (đường dẫn tương đối địa bàn), 'ra_soat' (tên file)}. Lỗi → LoiGhiPhien."""
    import config
    from ocr import extract
    try:
        session = config.dkdd_session_of(hamlet)
        batch = config.batch_folder(session)
        commune_code = config.read_commune_code()
        source_dir = config.dkdd_source_folder(hamlet, locality['INPUT_SIGNED_FORMS'])
        folder = ingest.dossier_folder_name(config.nfc(code))
        pdf_names = sorted(path.name for path in (source_dir / folder).glob('*.pdf'))
        if not pdf_names:
            raise SessionWriteError(f'Thư mục hồ sơ {folder} không có PDF nào')
        batch['BATCH'].mkdir(parents=True, exist_ok=True)
        batch['DOSSIER'].mkdir(parents=True, exist_ok=True)
        _, entries = ingest.ingest_supplement(source_dir, batch['DOSSIER'], [f'{folder}/{p}' for p in pdf_names])
        groups = ingest.group_by_dossier(entries)
        documents = groups.get(code)
        if not documents:
            raise SessionWriteError('không tiếp nhận được PDF: ' + '; '.join(f'{entry.ten_file}: {entry.ly_do}' for entry in entries if entry.ly_do))
        files = {'GCN': [entry.ten_file for entry in documents['GCN']], 'GT': [entry.ten_file for entry in documents['GT']], '_gt_pages': 0}
        from core import go_phien
        record, rows = build_record(code, form_kind, data, id_card, commune_code, files, tracker_path=locality.get('TRACKING_PATH'),
                                 first_id=go_phien.largest_row_number(code, batch) + 1)
        record['documents'] = [{'file': entry.ten_file, 'loai': entry.loai, 'sha256': entry.sha256, 'ghi_chu_ten': entry.ghi_chu_ten, 'pages': []}
                              for kind in ('GCN', 'GT') for entry in documents[kind]]
        step4 = paths.load_script('4_ocr_processor')
        result_dir = ingest.result_dossier_folder(batch['BATCH'], code)
        result_dir.mkdir(parents=True, exist_ok=True)
        json_path = result_dir / f'{step4.safe_stem(code)}.json'
        step4.write_json(json_path, review.deep_clean(extract.to_jsonable(record)))
        # manifest + total_result gộp như Bước 4 [3]
        now = datetime.now()
        old_manifest = step4._read_json(batch['MANIFEST']) if batch['MANIFEST'].exists() else None
        old_summary = step4._read_json(batch['SUMMARY']) if batch['SUMMARY'].exists() else None
        run = {'thoi_gian': now.isoformat(timespec='seconds'), 'loai': don_dkdd.DOSSIER_TYPE, 'ho_so_moi': 1, 'ho_so_loi': 0,
               'da_ocr_bo_qua': 0, 'ghi_de': False, 'nguon': SOURCE}
        environment = (old_manifest or {}).get('moi_truong') or {'nguon': SOURCE}
        manifest = step4.merge_manifest(old_manifest, entries, [], session, hamlet, source_dir, environment, run_info=run)
        manifest['thu_muc'], manifest['loai'] = str(batch['DOSSIER']), don_dkdd.DOSSIER_TYPE
        all_entries = step4._from_dict(manifest['files'])
        all_groups = ingest.group_by_dossier(all_entries)
        stats = {'ho_so': 1, **{status_key: 0 for status_key in step4.PAGE_KEYS}}
        summary = step4.merge_total_result(old_summary, session, all_entries, all_groups, rows, stats, environment, now, now, {}, {code}, run,
                             {'don_vi': hamlet, 'loai': don_dkdd.DOSSIER_TYPE, 'ma_xa': commune_code})
        step4.write_json(batch['MANIFEST'], manifest)
        step4.write_json(batch['SUMMARY'], summary)
        # bảng rà soát [4]: nối dòng rồi đặt Đã kiểm ngay
        skipped = [{'ma_ho_so': entry.ma_ho_so, 'ten_file': entry.ten_file, 'trang_thai': entry.trang_thai, 'ly_do': entry.ly_do,
                    'canh_bao': ' | '.join(entry.canh_bao)} for entry in all_entries if entry.trang_thai != 'ok' or entry.canh_bao]
        counts = {group_code: (len(group['GCN']), len(group['GT'])) for group_code, group in all_groups.items()}
        tables = config.review_tables(batch['BATCH'])
        if not tables:
            new_entry = config.review_table(batch['BATCH'])                  # manifest vừa ghi: tên theo thôn của phiên
            review.write_review(new_entry, rows, skipped, counts)
            tables = [new_entry]
        else:
            for table in tables:
                review.append_review(table, rows, skipped, counts, backup_dir=batch['REVIEW_BACKUP'])
        for table in tables:
            review.update_review(table, {row['_id']: {'_trang_thai': review.STATUS_DONE, '_ghi_chu': TYPED_FORM_NOTE} for row in rows},
                                 backup_dir=batch['REVIEW_BACKUP'])
    except SessionWriteError:
        raise
    except (OSError, ValueError, KeyError, review.ReviewChanged) as error:
        raise SessionWriteError(str(error)) from error
    if schedule_tracker:
        so_nen.scheduler().schedule(session, batch['REVIEW'])
    root = locality.get('LOCALITY_DIR')
    return {'phien': session, 'so_dong': len(rows), 'ra_soat': batch['REVIEW'].name,
            'json': str(json_path.relative_to(root)).replace('\\', '/') if root else str(json_path)}


def add_id_card(code, hamlet, locality, id_card, schedule_tracker=True):
    """Hồ sơ đã lưu thiếu CCCD, nay có "<Mã> - GT.pdf" (don_dang_ky.save_id_card — 11/11/2026 "bổ sung sau"): bản sao GT vào ho_so/<Mã>/, JSON
    thêm thẻ (people, documents) và dựng lại dòng từ `don` đã lưu (H/I/J/K/L theo thẻ, giữ ID dòng), manifest thêm file, bảng rà soát sửa
    H/I/J/K/L + ghi chú (vẫn Đã kiểm), hẹn ghi sổ. Hồ sơ không có JSON (Bước 4 OCR, hoặc lưu trước 11/11/2026) → chỉ bản sao PDF +
    manifest, trả 'json': False (người dùng Ép chạy lại Bước 4 nếu cần). → {'phien', 'row_count', 'json': bool}. Lỗi → LoiGhiPhien."""
    import json
    import config
    from ocr import extract
    try:
        session = config.dkdd_session_of(hamlet)
        batch = config.batch_folder(session)
        commune_code = config.read_commune_code()
        source_dir = config.dkdd_source_folder(hamlet, locality['INPUT_SIGNED_FORMS'])
        folder = ingest.dossier_folder_name(config.nfc(code))
        id_card_file = f'{folder} - GT.pdf'
        if not (source_dir / folder / id_card_file).exists():
            raise SessionWriteError(f'Thư mục hồ sơ {folder} chưa có {id_card_file}')
        batch['DOSSIER'].mkdir(parents=True, exist_ok=True)
        _, entries = ingest.ingest_supplement(source_dir, batch['DOSSIER'], [f'{folder}/{id_card_file}'])
        card_entry = next((entry for entry in entries if entry.trang_thai == 'ok' and entry.loai == 'GT'), None)
        if card_entry is None:
            raise SessionWriteError('không tiếp nhận được file CCCD: ' + '; '.join(f'{entry.ten_file}: {entry.ly_do}' for entry in entries if entry.ly_do))
        step4 = paths.load_script('4_ocr_processor')
        old_manifest = step4._read_json(batch['MANIFEST']) if batch['MANIFEST'].exists() else None
        manifest = step4.merge_manifest(old_manifest, entries, [], session, hamlet, source_dir, (old_manifest or {}).get('moi_truong') or {'nguon': SOURCE})
        manifest['thu_muc'], manifest['loai'] = str(batch['DOSSIER']), don_dkdd.DOSSIER_TYPE
        step4.write_json(batch['MANIFEST'], manifest)
        json_path = ingest.result_dossier_folder(batch['BATCH'], code) / f'{step4.safe_stem(code)}.json'
        if not json_path.exists():
            return {'phien': session, 'so_dong': 0, 'json': False}
        record = json.loads(json_path.read_text(encoding='utf-8'))
        persons = persons_from_id_card(id_card)
        files = {'GCN': [document['file'] for document in record.get('documents') or [] if document.get('loai') == 'GCN'], 'GT': [card_entry.ten_file], '_gt_pages': 0}
        rows, issues = don_dkdd.build_application_rows(code, record['don'], persons, [], files, commune_code, page_number='nhập đơn')
        old_rows = record.get('rows') or []
        for row_number, row in enumerate(rows, 1):
            row['_id'] = old_rows[row_number - 1]['_id'] if row_number <= len(old_rows) and old_rows[row_number - 1].get('_id') else f'{code}#{row_number}'
            row['_phan_loai'] = validate.classify(row)
        record['documents'] = [document for document in record.get('documents') or [] if document.get('loai') != 'GT'] + [
            {'file': card_entry.ten_file, 'loai': 'GT', 'sha256': card_entry.sha256, 'ghi_chu_ten': card_entry.ghi_chu_ten, 'pages': []}]
        record.update({'people': persons, 'rows': rows, 'issues': issues, 'bo_sung_gt': datetime.now().isoformat(timespec='seconds')})
        step4.write_json(json_path, review.deep_clean(extract.to_jsonable(record)))
        note = f'{TYPED_FORM_NOTE} — CCCD bổ sung {registration_form.today().strftime("%d/%m/%Y")}'
        changes = {row['_id']: {column: row[column] for column in ('H', 'I', 'J', 'K', 'L')} | {'_trang_thai': review.STATUS_DONE, '_ghi_chu': note} for row in rows}
        for table in config.review_tables(batch['BATCH']):
            known_ids = set(review.review_ids(table))
            if any(row_id in known_ids for row_id in changes):
                review.update_review(table, {row_id: change for row_id, change in changes.items() if row_id in known_ids}, backup_dir=batch['REVIEW_BACKUP'])
    except SessionWriteError:
        raise
    except (OSError, ValueError, KeyError, review.ReviewChanged) as error:
        raise SessionWriteError(str(error)) from error
    if schedule_tracker:
        so_nen.scheduler().schedule(session, batch['REVIEW'])
    return {'phien': session, 'so_dong': len(rows), 'json': True}


def replace_form_pdf(code, hamlet, locality):
    """Ký bù (core/ky_bu — 12/11/2026): "<Mã> - GCN.pdf" trong bieu_mau_da_ky/<thôn>/<Mã>/ vừa được thay bằng bản có chữ ký → chép đè
    bản sao trong ho_so/<Mã>/ của phiên ddk_<thôn> (bản chưa ký đã nằm trong _cu_ của sổ đơn), sửa sha / cỡ file của nó trong manifest
    và trong JSON hồ sơ (thêm 'ky_bu': giờ). Dòng báo cáo, bảng rà soát, sổ theo dõi không đổi. Không dùng config toàn cục cho đường dẫn
    (máy chủ tiếp nhận cũng gọi). → mã phiên, hoặc '' khi hồ sơ chưa có bản sao trong phiên (lưu PDF xong mà ghi phiên hỏng — Bước 4
    chế độ OCR đơn ĐKĐĐ sẽ tiếp nhận bản đã ký). Lỗi → LoiGhiPhien."""
    import json
    import os
    import shutil
    import config
    try:
        session = config.dkdd_session_of(hamlet)
        batch = config.batch_folder(session, locality['BATCH_DIR'])
        folder = ingest.dossier_folder_name(config.nfc(code))
        certificate = f'{folder} - GCN.pdf'
        destination = batch['DOSSIER'] / folder / certificate
        if not destination.is_file():
            return ''
        temp = destination.with_name(f'.{certificate}.part')
        shutil.copy2(config.dkdd_source_folder(hamlet, locality['INPUT_SIGNED_FORMS']) / folder / certificate, temp)
        os.replace(temp, destination)
        new_entry = ingest.manifest_to_dicts(ingest.build_manifest(batch['DOSSIER'], only=[destination.relative_to(batch['DOSSIER'])]))[0]
        now = datetime.now().isoformat(timespec='seconds')
        if batch['MANIFEST'].exists():
            manifest = json.loads(batch['MANIFEST'].read_text(encoding='utf-8'))
            def entry_key(entry):
                return (entry.get('duong_dan') or '').replace('\\', '/').casefold(), entry.get('ten_file') or ''
            manifest['files'] = [new_entry if entry_key(entry) == entry_key(new_entry) else entry for entry in manifest.get('files') or []]
            manifest['cap_nhat'] = now
            config.write_json(batch['MANIFEST'], manifest)
        for record_path in (path for path in destination.parent.glob('*.json') if not path.name.startswith('_')):
            record = json.loads(record_path.read_text(encoding='utf-8'))
            for document in record.get('documents') or []:
                if document.get('file') == certificate:
                    document['sha256'] = new_entry['sha256']
            record['ky_bu'] = now
            config.write_json(record_path, record)
    except (OSError, ValueError, KeyError, IndexError) as error:
        raise SessionWriteError(str(error)) from error
    return session
