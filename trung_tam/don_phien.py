"""Lưu vào hồ sơ đơn ĐKĐĐ trên máy chủ trung tâm (18/11/2026 — bản web làm được như hộp "Lưu vào hồ sơ đơn ĐKĐĐ" của trang Nhập đơn trên
máy): một đơn ĐÃ LƯU trên máy chủ (bảng don_dkdd, "<Mã> - GCN.pdf" + "<Mã> - GT.pdf" trong kho tệp) được ghi THẲNG vào phiên ddk_<thôn>
— không qua máy thợ / Bước 4, dòng Biểu 01 đặt "Đã kiểm" ngay (người dùng 11/11/2026: đơn gõ ở trang Nhập đơn đã chuẩn, "không cần rà
soát").

Không viết lại quy tắc: làm đúng những gì ui/core/don_phien.write_session làm trên máy, chỉ khác chỗ ghi là CSDL thay thư mục phiên:
  - tiếp nhận hai PDF bằng ingest.ingest_supplement trong một thư mục tạm (tên file, mã, loại, sha256 như Bước 4 tiếp nhận);
  - JSON hồ sơ + dòng bằng core/don_phien.build_record (form_from_input, persons_from_id_card, don_dkdd.build_application_rows, doi_chieu_so với sổ theo
    dõi trong CSDL — theo_doi.dung_file chỉ các thửa của đơn), ID dòng đánh tiếp sau số lớn nhất phiên đã dùng cho mã đó;
  - manifest / tổng kết của phiên gộp bằng merge_manifest / merge_total_result của 4_ocr_processor (như Bước 4 và core/don_phien);
  - dòng bảng: review.write_review rồi read_review(full=True) — đúng dạng máy thợ gửi lên — nối vào các bảng rà soát của phiên bằng
    may_tho.ap_bang (cách máy chủ áp dòng mới của Bước 4), trạng thái "Đã kiểm" + ghi chú GHI_CHU_NHAP_DON;
  - hồ sơ (JSON + PDF) vào bảng ho_so bằng ho_so.ap_ho_so; hai PDF vào hồ sơ quét đơn ĐKĐĐ của thôn (ho_so_quet.ghi, '<Mã>/<tên>') như
    lúc máy thợ nhận việc của Chuyển vào OCR (may_tho.chuan_hoa_viec_ocr) — sửa / hủy / ký bù đơn sau đó gỡ / thay đúng như đơn đã
    chuyển (routers/don_dkdd._go_ocr, _thay_don_ocr);
  - hẹn ghi sổ theo dõi nền (so_nen.hen) như trang Rà soát sau mỗi lần lưu.
Kiểm trước khi ghi (như chuyen.kiem_trung ddk=True trên máy): mã đã OCR ở phiên nào của địa bàn, mã đã có trong hồ sơ quét đơn ĐKĐĐ
→ 409 trung_ma; máy thợ đang OCR phiên đó → 409 dang_ocr; phiên đang chờ Ép chạy lại → 423. Mọi thứ trong giao dịch của bên gọi.

Bản Rust (cửa máy chủ): rust/crates/may_chu/src/tuyen_ghi/nhap_don_ho_so.rs — cùng các bước, kiểm PDF / đếm trang bằng lopdf thay pdfium,
đối chiếu sổ đọc thẳng theo_doi_thua thay file sổ tạm; tong_ket.dia_ban (config.LOCALITY) chỉ ghi null — tiến trình chọn địa bàn
(GTDD_DIA_BAN / data/cau_hinh.json) thì bản Rust nhường. Đổi ở đây thì đổi ở đó."""

import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import select, text

from trung_tam import dong_bo as SYNC
from trung_tam import ho_so as RECORDS
from trung_tam import ho_so_quet as SCAN_RECORDS
from trung_tam import mo_hinh as MODELS
from trung_tam import ra_soat as REVIEW
from trung_tam import so_nen as BACKGROUND_BOOK
from trung_tam import theo_doi as TRACKING
from trung_tam import tiep_nhan as INTAKE
from trung_tam.loi import ApiError

MAIN_TABLE = 'ra_soat.xlsx'          # tên bảng chính của phiên trên máy chủ (config.table_key)


def _core():
    """→ (config, ingest, review, core.don_phien, ocr.don_dkdd) — mã dùng chung với giao diện trên máy."""
    config, ingest, _, _, _ = INTAKE.error()
    _, review = REVIEW.error()
    from core import don_phien
    from ocr import don_dkdd
    return config, ingest, review, don_phien, don_dkdd


def parcel_lock(form_kind, data):
    """Khóa (tờ, thửa) của các thửa trên đơn — như don_dkdd._register_key so sổ theo dõi."""
    _, _, _, _, form_dkdd = _core()
    from core import don_dang_ky as REGISTRATION
    items = REGISTRATION.entered_parcels(data) if form_kind == 'nnN' else [{'to': data.get('to'), 'thua': data.get('thua')}]
    return {form_dkdd._register_key(parcel.get('to'), parcel.get('thua')) for parcel in items}


def max_row_number(session, ocr_session, code_key):
    """Số n lớn nhất của ID dòng '<Mã>#n' của mã (khóa config.dossier_code_key) trong mọi bảng của phiên — như go_phien.largest_row_number."""
    config = INTAKE.error()[0]
    largest = 0
    for row_id, code in session.execute(select(MODELS.ReviewRow.ma_dong, MODELS.ReviewRow.ma_ho_so).where(MODELS.ReviewRow.phien_ocr_id == ocr_session.id)):
        n = str(row_id).rsplit('#', 1)[-1]
        if '#' in str(row_id) and n.isdigit() and config.dossier_code_key(code) == code_key:
            largest = max(largest, int(n))
    return largest


def write_tables(session, ocr_session):
    """Bảng nhận dòng mới — như core/don_phien: mọi bảng rà soát đang dùng của phiên (bảng chính + bảng phụ ra_soat_moi_*; bảng đã cất
    `…_cu_…` thì không); phiên chưa có bảng → bảng chính."""
    config = INTAKE.error()[0]
    items = [table_name['ten'] for table_name in REVIEW.tables(session, [ocr_session.id]).get(ocr_session.id, []) if '_cu_' not in table_name['ten'] and config.is_review_table(table_name['ten'])]
    return items or [MAIN_TABLE]


def check_before(session, locality_id, code, village):
    """Kiểm trước khi ghi một hồ sơ đơn vào phiên ddk_<thôn> → (mã phiên, đơn vị). Khóa phiên (như may_tho xếp OCR) và giữ khóa việc OCR
    đang mở của phiên tới hết giao dịch — máy thợ nhận việc sau đó thì gói đã có hồ sơ này."""
    from trung_tam import may_tho as WORKER
    from trung_tam.routers.don_dkdd import cau_da_ocr, ma_da_ocr
    from trung_tam import cap_dia_ban
    config = INTAKE.error()[0]
    unit_label = config.village_owner(cap_dia_ban.commune_level_id(session, locality_id))          # phường: TDP (28/11/2026)
    try:
        session_code, unit_name = config.dkdd_session_of(village), config.unit_name(village)
    except ValueError:
        raise ApiError(422, 'du_lieu_sai', f'Tên {unit_label} "{village}" không dùng được làm phiên OCR đơn ĐKĐĐ — nhờ quản trị viên sửa tên {unit_label}.',
                     truong='thon') from None
    session.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ocr:{locality_id}:{session_code}'})
    open_job = INTAKE._open_job(session, locality_id, f'ocr:{session_code}', key_row=True)
    if open_job is not None and open_job.trang_thai == 'dang_lam':
        raise ApiError(409, 'dang_ocr', f'Máy thợ đang chạy OCR đơn ĐKĐĐ của {unit_label} {village} — chờ xong rồi lưu lại.', thon=[village])
    code_key = config.dossier_code_key(code)
    already_ocr = ma_da_ocr(session, locality_id, code_key)
    if already_ocr:
        raise ApiError(409, 'trung_ma', cau_da_ocr(code, already_ocr), phien=already_ocr)
    for unit, path in session.execute(select(MODELS.ScannedDossier.don_vi, MODELS.ScannedDossier.duong).where(MODELS.ScannedDossier.dia_ban_id == locality_id,
                                                                                       MODELS.ScannedDossier.loai == 'ddk')):
        if '/' in path and config.dossier_code_key(path.split('/', 1)[0]) == code_key:
            raise ApiError(409, 'trung_ma', f'Mã {code} đã có trong hồ sơ đơn ĐKĐĐ chờ OCR của {unit_label} {unit} — không lưu trùng.')
    ocr_session = session.execute(select(MODELS.OcrSession).where(MODELS.OcrSession.dia_ban_id == locality_id, MODELS.OcrSession.ma == session_code)).scalar()
    if ocr_session is not None:
        WORKER.block_when_forcing_rerun(session, ocr_session)
    return session_code, unit_name


def write_session(session, store, actor, locality, form_record, form_kind, data, id_card, commune_code):
    """Ghi đơn đã lưu `form_record` (DonDkdd, có tệp đơn) vào phiên ddk_<thôn> của địa bàn `locality`. form_kind, data: ô nhập đã chuẩn hóa
    (nhap_don_form.prepare); id_card: kết quả đọc thẻ của phiên đơn (so, ho_ten, ngay_sinh, gioi_tinh, dia_chi, nguon — {} khi không có).
    → {'phien', 'row_count', 'bang': [tên], 'tep': [{ten, sha256}]}. Lỗi → ApiError (chưa ghi gì — bên gọi bỏ giao dịch)."""
    config, ingest, review, FORM_SESSION, form_dkdd = _core()
    from ocr import extract
    _, images = RECORDS._image_core()
    STEP4 = INTAKE._b4()
    code, village = form_record.ma, form_record.thon
    session_code, unit_name = check_before(session, locality.id, code, village)
    form_files = [(f'{code} - GCN.pdf', form_record.tep_don_id)] + ([(f'{code} - GT.pdf', form_record.tep_cccd_id)] if form_record.tep_cccd_id else [])
    sha_by_id = dict(session.execute(select(MODELS.FileRecord.id, MODELS.FileRecord.sha256).where(MODELS.FileRecord.id.in_([t for _, t in form_files]))).all())
    ocr_session = RECORDS.get_ocr_session(session, locality.id, session_code)
    code_key = config.dossier_code_key(code)
    with tempfile.TemporaryDirectory(prefix='banin_luu_ho_so_') as temp_dir:
        temp_dir = Path(temp_dir)
        source_dir = temp_dir / 'nguon'
        folder_name = ingest.dossier_folder_name(config.nfc(code))
        (source_dir / folder_name).mkdir(parents=True)
        from trung_tam.kho_tep import NoFile
        try:
            for file_name, file_id in form_files:
                shutil.copyfile(store.open_file(sha_by_id[file_id]), source_dir / folder_name / file_name)
        except (NoFile, KeyError):
            raise ApiError(409, 'chua_co_tep', 'Tệp của đơn không còn trong kho tệp của máy chủ — lưu lại đơn rồi thử lại.') from None
        record_dir = temp_dir / 'ho_so'
        _, entries = ingest.ingest_supplement(source_dir, record_dir, [f'{folder_name}/{t}' for t, _ in form_files])
        docs = ingest.group_by_dossier(entries).get(code)
        if not docs or not docs['GCN']:
            raise ApiError(422, 'loi_pdf', 'Không tiếp nhận được PDF của đơn: '
                         + ('; '.join(f'{entry.ten_file}: {entry.ly_do}' for entry in entries if entry.ly_do) or 'không rõ lý do') + '.')
        files = {'GCN': [entry.ten_file for entry in docs['GCN']], 'GT': [entry.ten_file for entry in docs['GT']], '_gt_pages': 0}
        tracking_path = temp_dir / 'theo_doi.xlsx'
        parcel_keys = parcel_lock(form_kind, data)
        has_tracking = TRACKING.build_file(session, locality.id, tracking_path, filter=lambda g: form_dkdd._register_key(g.get('Số tờ bản đồ'), g.get('Số thứ tự thửa đất')) in parcel_keys)
        record, rows = FORM_SESSION.build_record(code, form_kind, data, id_card, commune_code, files, tracker_path=tracking_path if has_tracking is not None else None,
                                    first_id=max_row_number(session, ocr_session, code_key) + 1)
        record['documents'] = [{'file': entry.ten_file, 'loai': entry.loai, 'sha256': entry.sha256, 'ghi_chu_ten': entry.ghi_chu_ten, 'pages': []}
                              for kind in ('GCN', 'GT') for entry in docs[kind]]
        result = review.deep_clean(extract.to_jsonable(record))
        record_files = []
        for entry in docs['GCN'] + docs['GT']:
            file_path = record_dir / entry.duong_dan
            sha256, size, _ = store.import_file(file_path)
            record_files.append((entry.ten_file, sha256, size, images.page_count(file_path)))
        record_counts = {'them': 0, 'sua': 0, 'khong_doi': 0}
        record_counts[RECORDS.apply_dossier(session, ocr_session, None, code, result, record_files)] += 1
        # manifest + tổng kết gộp như Bước 4 [3] (core/don_phien.write_session)
        now = datetime.now()
        run_info = {'thoi_gian': now.isoformat(timespec='seconds'), 'loai': form_dkdd.DOSSIER_TYPE, 'ho_so_moi': 1, 'ho_so_loi': 0, 'da_ocr_bo_qua': 0,
               'ghi_de': False, 'nguon': FORM_SESSION.SOURCE}
        old_manifest, old_summary = ocr_session.manifest, ocr_session.tong_ket
        env = (old_manifest or {}).get('moi_truong') or {'nguon': FORM_SESSION.SOURCE}
        source_name = (old_manifest or {}).get('nguon') or f'dau_vao/bieu_mau_da_ky/{unit_name}'
        manifest = STEP4.merge_manifest(old_manifest, entries, [], session_code, unit_name, source_name, env, run_info=run_info)
        manifest['loai'], manifest['dia_ban'] = form_dkdd.DOSSIER_TYPE, (old_manifest or {}).get('dia_ban') or locality.ma
        all_entries = STEP4._from_dict(manifest['files'])
        all_groups = ingest.group_by_dossier(all_entries)
        stats = {'ho_so': 1, **{k: 0 for k in STEP4.PAGE_KEYS}}
        summary = STEP4.merge_total_result(old_summary, session_code, all_entries, all_groups, rows, stats, env, now, now, {}, {code}, run_info,
                             {'don_vi': unit_name, 'loai': form_dkdd.DOSSIER_TYPE, 'ma_xa': commune_code})
        RECORDS.get_ocr_session(session, locality.id, session_code, manifest, summary)
        # dòng bảng đúng dạng máy thợ đọc từ bảng xlsx Bước 4 ghi (read_review full) → Đã kiểm ngay
        skipped = [{'ma_ho_so': entry.ma_ho_so, 'ten_file': entry.ten_file, 'trang_thai': entry.trang_thai, 'ly_do': entry.ly_do,
                    'canh_bao': ' | '.join(entry.canh_bao)} for entry in entries if entry.trang_thai != 'ok' or entry.canh_bao]
        table_path = temp_dir / MAIN_TABLE
        review.write_review(table_path, rows, skipped, {code: (len(docs['GCN']), len(docs['GT']))})
        table_rows = review.read_review(table_path, full=True)
    for row in table_rows:
        row['_trang_thai'], row['_ghi_chu_kiem'] = review.STATUS_DONE, FORM_SESSION.TYPED_FORM_NOTE
    from trung_tam import may_tho as WORKER
    table_names = write_tables(session, ocr_session)
    applied = {table_name: WORKER.apply_table(session, ocr_session, table_name, [REVIEW.row_from_json(REVIEW.row_to_json(row)) for row in table_rows], []) for table_name in table_names}
    # hai PDF vào hồ sơ quét đơn ĐKĐĐ của thôn — như máy thợ nhận việc của Chuyển vào OCR (may_tho.chuan_hoa_viec_ocr)
    size_by_id = dict(session.execute(select(MODELS.FileRecord.id, MODELS.FileRecord.co).where(MODELS.FileRecord.id.in_([t for _, t in form_files]))).all())
    scan_result = SCAN_RECORDS.write(session, locality.id, 'ddk', unit_name, [(f'{code}/{t}', sha_by_id[file_id], size_by_id.get(file_id, 0)) for t, file_id in form_files], actor.user.id)
    RECORDS.write_summary(session, ocr_session, {**record_counts, 'tep_moi': 0, 'byte_moi': 0, 'loi': []})
    SYNC.emit(session, 'sua', 'ho_so_quet', locality.id, locality.id, {'loai': 'ddk', 'don_vi': unit_name, **scan_result})
    SYNC.emit(session, 'nhap', 'ra_soat_bang', ocr_session.id, locality.id, {'phien_ocr_id': ocr_session.id, 'phien': ocr_session.ma, 'bang': applied, 'nhap_don': code})
    BACKGROUND_BOOK.schedule_update(session, actor, ocr_session, table_names[0])
    session.flush()
    return {'phien': session_code, 'so_dong': len(table_rows), 'bang': table_names,
            'tep': [{'ten': t, 'sha256': sha_by_id[file_id]} for t, file_id in form_files]}
