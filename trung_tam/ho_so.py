"""Hồ sơ của phiên OCR trong CSDL (GĐ3): đưa thư mục ho_so/ của một phiên Bước 4 lên máy chủ (JSON máy đọc vào bảng ho_so, PDF vào kho
tệp), và dựng danh sách trang ảnh của một dòng rà soát như giao diện trên máy (ui/api/anh_ho_so.py): mọi trang GCN rồi GT, nhãn
`<loại> i/n`, góc xoay + văn bản OCR của trang lấy từ JSON hồ sơ, vị trí ô trên ảnh. Quy tắc dùng lại lõi: ui/core/image_viewer.py,
ui/core/images.py, ui/core/ra_soat.py."""

import json
from pathlib import Path

from sqlalchemy import delete, func, select

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS


def _image_core():
    RS.error()                                   # thêm ui/ và scripts/ vào sys.path
    from core import image_viewer, images
    return image_viewer, images


# ------------------------------------------------------------------------------------------------------------ nhập hồ sơ của phiên
def get_ocr_session(session, locality_id, session_code, manifest=None, summary=None):
    """Phiên OCR của địa bàn (tạo nếu chưa có). manifest / summary (nội dung hai file JSON của phiên — Bước 5 trên máy chủ cần) truyền
    vào thì lưu khi khác bản đang có; None = không đụng."""
    _, review = RS.error()
    ocr_session = session.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == locality_id,
                                                           M.OcrSession.ma == session_code)).scalar()
    if ocr_session is None:
        ocr_session = M.OcrSession(dia_ban_id=locality_id, ma=session_code)
        session.add(ocr_session)
        session.flush()
    for column, content in (('manifest', manifest), ('tong_ket', summary)):
        if isinstance(content, dict):
            content = review.deep_clean(content)
            if getattr(ocr_session, column) != content:
                setattr(ocr_session, column, content)
    return ocr_session


def apply_dossier(session, ocr_session, record, code, result, files):
    """Ghi MỘT hồ sơ vào CSDL → 'them' | 'sua' | 'khong_doi'. record: bản ghi HoSo đang có của mã này (None = chưa có); result: nội dung
    <Mã>.json; files: [(tên file, sha256, số byte, số trang)] — các tệp ĐÃ nằm trong kho tệp. JSON đổi thì cập nhật, file đổi nội dung
    thì trỏ sang tệp mới, file không còn trong danh sách thì gỡ khỏi hồ sơ; có đổi thì tăng phien_ban."""
    _, review = RS.error()
    result = review.deep_clean(result)                         # bỏ ký tự điều khiển (JSONB không nhận \u0000), như Bước 4 làm với bảng
    is_new, changed = record is None, False
    if is_new:
        record = M.Dossier(phien_ocr_id=ocr_session.id, ma=code, ket_qua=result)
        session.add(record)
        session.flush()
        existing = {}
    else:
        if record.ket_qua != result:
            record.ket_qua, changed = result, True
        existing = {f.ten: f for f in session.execute(select(M.DossierFile).where(M.DossierFile.ho_so_id == record.id)).scalars()}
    for name, sha256, size, page_count in files:
        file_id = session.execute(select(M.FileRecord.id).where(M.FileRecord.sha256 == sha256)).scalar()
        if file_id is None:
            stored = M.FileRecord(sha256=sha256, co=size)
            session.add(stored)
            session.flush()
            file_id = stored.id
        link = existing.pop(name, None)
        if link is None:
            session.add(M.DossierFile(ho_so_id=record.id, ten=name, tep_id=file_id, so_trang=page_count))
            changed = True
        elif link.tep_id != file_id:
            link.tep_id, link.so_trang, changed = file_id, page_count, True
    if existing:
        session.execute(delete(M.DossierFile).where(M.DossierFile.id.in_([f.id for f in existing.values()])))
        changed = True
    if is_new:
        return 'them'
    if changed:
        record.phien_ban, record.sua_luc = record.phien_ban + 1, func.now()
        return 'sua'
    return 'khong_doi'


def write_summary(session, ocr_session, counts):
    """Một dòng nhật ký + một sự kiện cho một lượt đưa hồ sơ của phiên lên (chỉ khi có hồ sơ thêm / đổi)."""
    summary = {'phien_ocr_id': ocr_session.id, 'phien': ocr_session.ma,
               **{k: counts[k] for k in ('them', 'sua', 'khong_doi', 'tep_moi', 'byte_moi') if k in counts},
               'so_loi': len(counts.get('loi') or ())}
    if counts['them'] or counts['sua']:
        nhat_ky.write(session, None, 'nhap', 'ho_so_phien', ocr_session.id, after=summary, locality_id=ocr_session.dia_ban_id)
        dong_bo.emit(session, 'nhap', 'ho_so_phien', ocr_session.id, ocr_session.dia_ban_id, summary)


def read_session_json(batch_dir, name):
    """manifest.json / tong_ket.json của phiên trên máy → dict, hoặc None khi thiếu / hỏng."""
    try:
        content = json.loads((Path(batch_dir) / name).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return content if isinstance(content, dict) else None


def read_dossier_folder(batch_dir):
    """Hồ sơ của dot/<mã phiên>/ho_so/ trên máy → ([(mã, nội dung <Mã>.json, [đường dẫn PDF])], [câu lỗi]). JSON hỏng / thiếu mã / trùng
    mã với thư mục khác → vào danh sách lỗi, hồ sơ khác vẫn có."""
    from ocr import ingest
    records, errors, seen = [], [], set()
    for json_path in ingest.find_dossier_json(batch_dir):
        try:
            content = json.loads(json_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            errors.append(f'{json_path.parent.name}: không đọc được {json_path.name}')
            continue
        code = str(content.get('ma_ho_so') or '').strip() if isinstance(content, dict) else ''
        if not code or code in seen:
            errors.append(f'{json_path.parent.name}: {json_path.name} '
                          + ('trùng mã hồ sơ với thư mục khác' if code else 'không có mã hồ sơ'))
            continue
        seen.add(code)
        records.append((code, content,
                        sorted(p for p in json_path.parent.iterdir() if p.is_file() and p.suffix.lower() == '.pdf')))
    return records, errors


def import_session_dossier(session, store, locality, session_code, batch_dir):
    """Đưa mọi hồ sơ của dot/<mã phiên>/ho_so/ vào CSDL + kho tệp → {'them', 'sua', 'khong_doi', 'tep_moi', 'byte_moi', 'loi': [câu]}.
    Chạy lại được: hồ sơ không đổi thì không ghi gì, PDF đã có trong kho không chép lại; JSON đổi (OCR lại, tính thêm tọa độ ô) thì cập
    nhật và tăng phien_ban; file không còn trong thư mục thì gỡ khỏi hồ sơ. Hồ sơ chỉ có trên máy chủ (thư mục đã bị xóa) giữ nguyên.
    JSON hỏng / thiếu mã → ghi vào 'loi', các hồ sơ khác vẫn nhập. manifest.json + tong_ket.json của phiên (nếu có) vào phien_ocr."""
    _, images = _image_core()
    ocr_session = get_ocr_session(session, locality.id, session_code,
                                read_session_json(batch_dir, 'manifest.json'), read_session_json(batch_dir, 'tong_ket.json'))
    existing = {h.ma: h for h in session.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == ocr_session.id)).scalars()}
    records, errors = read_dossier_folder(batch_dir)
    counts = {'them': 0, 'sua': 0, 'khong_doi': 0, 'tep_moi': 0, 'byte_moi': 0, 'loi': errors}
    for code, result, pdfs in records:
        files = []
        for pdf in pdfs:
            sha256, size, is_new = store.import_file(pdf)
            counts['tep_moi'] += is_new
            counts['byte_moi'] += size if is_new else 0
            files.append((pdf.name, sha256, size, images.page_count(pdf)))
        counts[apply_dossier(session, ocr_session, existing.get(code), code, result, files)] += 1
    session.flush()
    write_summary(session, ocr_session, counts)
    return counts


# ------------------------------------------------------------------------------------------------------------ trang ảnh của một dòng
def row_page(session, row_record, same_record_rows):
    """Trang ảnh của dòng rà soát `row_record` → (trang [{'kind', 'file', 'page', 'label', 'k', 'sha256', 'rotation', 'text', 'text_focus'}],
    nguon_o {cột: k}, khung_o {cột: {k, bbox}}). Tên file lấy từ ô File GCN / File GT của dòng (dòng tay thiếu → của dòng đầu cùng hồ sơ
    có ghi — ra_soat.image_files), tra trong ho_so_tep của hồ sơ; file chưa đẩy lên máy chủ thì không có trang."""
    review, _ = RS.error()
    image_viewer, images = _image_core()
    row = RS.row_from_record(row_record)
    land_cert_files, id_card_files = review.image_files(row, [RS.row_from_record(x) for x in same_record_rows])
    record = session.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == row_record.phien_ocr_id,
                                                   M.Dossier.ma == row_record.ma_ho_so)).scalar()
    if record is None:
        return [], {}, {}
    stored = {name: (page_count, sha256) for name, page_count, sha256 in session.execute(
        select(M.DossierFile.ten, M.DossierFile.so_trang, M.FileRecord.sha256).join(M.FileRecord, M.FileRecord.id == M.DossierFile.tep_id)
        .where(M.DossierFile.ho_so_id == record.id))}
    by_page = images.record_pages(record.ket_qua)
    pages = []
    for kind, value in (('gcn', land_cert_files), ('gt', id_card_files)):
        entries = [(f, n, stored[f][1]) for f in image_viewer.split_file_names(value) if f in stored
                   for n in range(1, stored[f][0] + 1)]
        label = image_viewer.kind_label(row, kind)
        for i, (f, n, sha256) in enumerate(entries, 1):
            page_info = by_page.get((f, n), {})
            pages.append({'kind': kind, 'file': f, 'page': n, 'label': f'{label} {i}/{len(entries)}', 'k': f'{f}#{n}',
                          'sha256': sha256, 'rotation': page_info.get('rotation', 0), 'text': page_info.get('text', ''),
                          'text_focus': page_info.get('text_focus', '')})
    return (pages, images.record_field_sources(record.ket_qua).get(row_record.ma_dong) or {},
            images.record_field_boxes(record.ket_qua).get(row_record.ma_dong) or {})


def jpeg(store, page):
    """JPEG cạnh dài image_viewer.SIDE của một trang (mục của trang_dong), xoay sẵn theo góc của JSON hồ sơ. Nhớ trong tiến trình
    (images.cached_jpeg, 160 ảnh): tệp trong kho không bao giờ đổi nội dung nên khóa nhớ là đường dẫn theo sha256."""
    image_viewer, images = _image_core()
    return images.cached_jpeg(str(Path(store.open_file(page['sha256']))), 0, page['page'], page['rotation'], image_viewer.SIDE)
