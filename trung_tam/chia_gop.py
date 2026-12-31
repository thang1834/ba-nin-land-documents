"""Chia bảng rà soát cho nhiều người và gộp các bảng trả về — trên máy chủ trung tâm (16/11/2026; người dùng chốt GIỮ tính năng này
khi bảng nằm trong CSDL). Bản trên máy: ui/core/chia_gop_ra_soat.py + ui/api/routers/ra_soat_ocr_chia_gop.py (13/11/2026).

Dùng khi một phần hồ sơ phải giao cho người KHÔNG làm trên máy chủ (không có tài khoản, không có mạng): họ nhận một file ZIP, làm
bằng bản chỉ Rà soát trên máy mình, trả lại bảng `.xlsx`; người có quyền sửa nạp bảng đó vào đây, so ba chiều rồi ghi vào bảng chung.

Quy tắc không viết lại — lõi `core.chia_gop_ra_soat` (cg): kiểm bảng giao, lọc bảng + tab ẩn `_CHIA`, so ba chiều theo `ID dòng` × cột,
lựa chọn mặc định, dạng JSON cho màn hình Gộp. Khác bản trên máy ở nơi đọc / ghi:

- CHIA: bảng lúc chia dựng từ CSDL bằng `bo_chay.ghi_bang` (đúng file Bước 5 đọc) → `goc.xlsx`; cùng `chia.json` (như bản trên máy)
  nằm trong CÂY TỆP của địa bàn ở `dot/<phiên>/chia/<mã lần chia>/` (trung_tam/tep_dia_ban.py — không thêm bảng CSDL nào).
- FILE ZIP của từng phần KHÔNG lưu: dựng lúc tải (bảng đã lọc từ `goc.xlsx` + manifest / tổng kết + JSON và PDF hồ sơ lấy từ kho tệp) —
  ZIP chứa lại mọi PDF của phần đó, lưu thì kho tệp (và Drive giữ bản gốc) phình gấp đôi. Phát dạng LUỒNG (ke_hoach_zip → goi_zip.GoiZip):
  không file tạm trên đĩa máy chủ, phần nhiều GB tải thẳng xuống đĩa người dùng qua vé tải, đứt mạng thì tải tiếp được
  (routers/ra_soat_chia_gop.py).
- GỘP: bảng chính là các dòng `ra_soat_dong` hiện tại, đưa về đúng dạng đọc từ file (`bo_chay.dong_nhu_buoc_5`) để so với bảng trả về.
  Trên máy chủ người khác vẫn lưu trong lúc gộp, nên lúc GHI không đòi "bảng không đổi từ lúc so" như bản trên máy: khóa các dòng của
  bảng rồi kiểm TỪNG Ô — ô nào trong CSDL không còn giá trị lúc so thì giữ của người vừa sửa, báo lại; dòng đề xuất xóa mà vừa bị sửa
  thì không xóa. Mỗi dòng đổi có nhật ký trước / sau và sự kiện `ra_soat_dong` như một lần lưu thường (người đang mở bảng thấy ngay).
- Bảng trả về không có tab `_CHIA`: bản gốc chọn được là bảng chính hiện tại (so thẳng hai bảng) hoặc bảng lúc chia của một lần chia
  (máy chủ không có bản sao lưu file như trên máy)."""

import json
import shutil
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from trung_tam import bo_chay
from trung_tam.kiem_office import check_office_zip
from trung_tam import mo_hinh as MODELS
from trung_tam import ra_soat as REVIEW
from trung_tam import so_sach as BOOKS
from trung_tam import tep_dia_ban as LOCALITY_FILES

UNREADABLE_MESSAGE = 'không đọc được — không phải bảng rà soát (thiếu tab Rà soát / cột ID dòng) hoặc file hỏng'


def error():
    """→ (core.chia_gop_ra_soat, ocr.review, ocr.ingest) của mã dùng chung với giao diện trên máy."""
    _, review = REVIEW.error()
    from core import chia_gop_ra_soat as cg
    from ocr import ingest
    return cg, review, ingest


def folder_of(ocr_session, split_id=''):
    """Đường dẫn trong cây tệp của địa bàn: dot/<phiên>/chia/[<mã lần chia>/]."""
    cg, _, _ = error()
    return f'dot/{ocr_session.ma}/{cg.SPLIT_DIR}/' + (f'{split_id}/' if split_id else '')


def _now():
    return datetime.now(BOOKS.VN_TIME).replace(tzinfo=None)


def _store_content(store, name, content):
    """Đưa một nội dung (bytes) vào kho tệp → (sha256, số byte)."""
    with tempfile.TemporaryDirectory(prefix='banin_chia_') as temp_dir:
        path = Path(temp_dir) / name
        path.write_bytes(content)
        sha256, size, _ = store.import_file(path)
    return sha256, size


def _as_xlsx(store, sha256, temp_dir):
    """Tệp trong kho (tên là sha256, không đuôi) → bản chép `goc.xlsx` trong thư mục tạm: openpyxl chỉ mở file có đuôi .xlsx."""
    cg, _, _ = error()
    destination = Path(temp_dir) / cg.BASE_FILE
    shutil.copyfile(store.open_file(sha256), destination)
    return destination


# ------------------------------------------------------------------------------------------------------------ chia
def split_times(session, store, ocr_session):
    """Các lần chia của phiên (nội dung chia.json trong cây tệp, mới nhất trước), mỗi lần thêm '_goc': sha256 của goc.xlsx | None."""
    cg, _, _ = error()
    files = LOCALITY_FILES.read(session, ocr_session.dia_ban_id, folder_of(ocr_session))
    splits = []
    for path in sorted(files, reverse=True):
        if not path.endswith('/' + cg.SPLIT_FILE):
            continue
        try:
            split_value = json.loads(store.open_file(files[path]['sha256']).read_text(encoding='utf-8'))
        except Exception:                                  # noqa: BLE001 — tệp không còn trong kho / JSON hỏng: bỏ lần chia đó
            continue
        original = files.get(path[:-len(cg.SPLIT_FILE)] + cg.BASE_FILE)
        splits.append({**split_value, '_goc': original['sha256'] if original else None})
    return splits


def split(session, store, actor, ocr_session, table, assignments):
    """Chia bảng `bang` của phiên thành các phần. giao: [(tên phần, [mã hồ sơ])] → nội dung chia.json. Giao sai → ValueError (câu cho
    người dùng, của cg._validate_assignments)."""
    cg, _, _ = error()
    records = REVIEW.read_table(session, ocr_session.id, table)
    parts = cg._validate_assignments(assignments, {record.ma_ho_so for record in records})
    now = _now()
    existing_ids = {split_value['id'] for split_value in split_times(session, store, ocr_session)}
    split_id, suffix = now.strftime('%Y%m%d_%H%M%S'), 1
    while split_id in existing_ids:
        suffix += 1
        split_id = f'{now:%Y%m%d_%H%M%S}_{suffix}'
    with tempfile.TemporaryDirectory(prefix='banin_chia_') as temp_dir:
        original_path = Path(temp_dir) / cg.BASE_FILE
        bo_chay.write_table(session, ocr_session, table, original_path,
                         bo_chay.table_reader_machine(session, ocr_session, records), records)
        original_sha, original_size, _ = store.import_file(original_path)
    row_counts = Counter(record.ma_ho_so for record in records)
    existing_dossiers = set(session.execute(
        select(MODELS.Dossier.ma).where(MODELS.Dossier.phien_ocr_id == ocr_session.id)).scalars())
    people = [{'ten': name, 'ma': codes, 'so_dong': sum(row_counts[code] for code in codes),
               'zip': f'{ocr_session.ma}__{file_name}.zip',
               'thieu_ho_so': [code for code in codes if code not in existing_dossiers], 'gop': None}
              for name, file_name, codes in parts]
    result = {'id': split_id, 'phien': ocr_session.ma, 'luc': now.isoformat(timespec='seconds'),
              'bang': table, 'nguoi': people}
    split_sha, split_size = _store_content(store, cg.SPLIT_FILE,
                                           json.dumps(result, ensure_ascii=False, indent=1).encode('utf-8'))
    directory = folder_of(ocr_session, split_id)
    LOCALITY_FILES.write(session, ocr_session.dia_ban_id,
                       [(directory + cg.BASE_FILE, original_sha, original_size),
                        (directory + cg.SPLIT_FILE, split_sha, split_size)],
                       actor.user.id if actor else None)
    return result


def mark_merged(session, store, actor, ocr_session, merged):
    """Ghi giờ gộp vào chia.json của các lần chia. da_gop: {(mã lần chia, tên phần)}."""
    cg, _, _ = error()
    merged_at = _now().isoformat(timespec='seconds')
    for split_value in split_times(session, store, ocr_session):
        if not any((split_value['id'], person.get('ten')) in merged for person in split_value.get('nguoi', [])):
            continue
        split_value = {key: value for key, value in split_value.items() if key != '_goc'}
        for person in split_value['nguoi']:
            if (split_value['id'], person.get('ten')) in merged:
                person['gop'] = merged_at
        sha256, size = _store_content(store, cg.SPLIT_FILE,
                                      json.dumps(split_value, ensure_ascii=False, indent=1).encode('utf-8'))
        LOCALITY_FILES.write(session, ocr_session.dia_ban_id,
                           [(folder_of(ocr_session, split_value['id']) + cg.SPLIT_FILE, sha256, size)],
                           actor.user.id if actor else None)


def zip_plan(session, store, ocr_session, locality, split, part_name):
    """Nội dung file ZIP của một phần — cùng tệp và đường dẫn bên trong như bản trên máy (cg.split_session): giải nén vào thư mục cài bản
    chỉ Rà soát là mở được. → ([(đường dẫn, bytes | (sha256, số byte))] cho goi_zip.GoiZip, [tên file không còn trong kho]). Phần /
    bảng gốc không có → KeyError. Mọi thứ cần CSDL đọc ở đây; lúc phát gói chỉ đọc kho tệp."""
    cg, _, ingest = error()
    config, _, _ = BOOKS.error()
    person = next((entry for entry in split.get('nguoi', []) if entry.get('ten') == part_name), None)
    if person is None or not split.get('_goc'):
        raise KeyError(part_name)
    paths = config.batch_folder(ocr_session.ma, batch_dir=Path('dot'))       # chỉ lấy tên file manifest / tổng kết
    prefix = f'data/{locality.ma}/dot/{ocr_session.ma}'
    header = {'id': split['id'], 'phien': ocr_session.ma, 'nguoi': person['ten'],
              'luc': split.get('luc'), 'bang': split['bang']}
    with tempfile.TemporaryDirectory(prefix='banin_chia_') as temp_dir:
        table_path = Path(temp_dir) / 'bang.xlsx'
        cg.filter_table(_as_xlsx(store, split['_goc'], temp_dir), table_path, person['ma'], header)
        entries = [(f'{prefix}/{split["bang"]}', table_path.read_bytes())]
    for name, content in ((paths['MANIFEST'].name, ocr_session.manifest),
                          (paths['SUMMARY'].name, ocr_session.tong_ket)):
        if content is not None:
            entries.append((f'{prefix}/{name}', json.dumps(content, ensure_ascii=False).encode('utf-8')))
    missing = []
    dossiers = session.execute(select(MODELS.Dossier).where(MODELS.Dossier.phien_ocr_id == ocr_session.id,
                                                         MODELS.Dossier.ma.in_(person['ma']))
                               .order_by(MODELS.Dossier.ma)).scalars().all()
    for dossier in dossiers:
        directory = f'{prefix}/ho_so/{ingest.dossier_folder_name(dossier.ma)}'
        entries.append((f'{directory}/{ingest.safe_stem(dossier.ma)}.json',
                        json.dumps(dossier.ket_qua, ensure_ascii=False).encode('utf-8')))
        files = session.execute(select(MODELS.DossierFile.ten, MODELS.FileRecord.sha256, MODELS.FileRecord.co)
                                .join(MODELS.FileRecord, MODELS.FileRecord.id == MODELS.DossierFile.tep_id)
                                .where(MODELS.DossierFile.ho_so_id == dossier.id)
                                .order_by(MODELS.DossierFile.ten)).all()
        for name, sha256, size in files:
            if store.has_file(sha256):
                entries.append((f'{directory}/{name}', (sha256, size)))
            else:
                missing.append(f'{dossier.ma}/{name}')
    return entries, missing


# ------------------------------------------------------------------------------------------------------------ gộp: đọc
def read_return_table(data):
    """Một file .xlsx trả về (bytes, hoặc đường dẫn tệp tạm đuôi .xlsx — tuyến nap ghi thân ra đĩa theo khúc, #1029)
    → (dòng read_review(full=True), đầu chia | None). Không đọc được → ValueError (câu cho người dùng)."""
    check_office_zip(data)             # chặn zip-bomb trước khi openpyxl nạp vào RAM tiến trình API (#1028)
    cg, review, _ = error()
    if isinstance(data, (str, Path)):
        try:
            return review.read_review(Path(data), full=True), cg.read_split_header(Path(data))
        except SystemExit:
            raise ValueError(UNREADABLE_MESSAGE) from None
        except Exception:                                  # noqa: BLE001 — không phải file xlsx
            raise ValueError(UNREADABLE_MESSAGE) from None
    with tempfile.TemporaryDirectory(prefix='banin_gop_') as temp_dir:
        path = Path(temp_dir) / 'bang.xlsx'
        path.write_bytes(data)
        try:
            return review.read_review(path, full=True), cg.read_split_header(path)
        except SystemExit:
            raise ValueError(UNREADABLE_MESSAGE) from None
        except Exception:                                  # noqa: BLE001 — không phải file xlsx
            raise ValueError(UNREADABLE_MESSAGE) from None


def read_original(store, sha256):
    """Dòng của bảng lúc chia (goc.xlsx trong kho tệp)."""
    _, review, _ = error()
    with tempfile.TemporaryDirectory(prefix='banin_gop_') as temp_dir:
        return review.read_review(_as_xlsx(store, sha256, temp_dir), full=True)


def current_row(session, ocr_session, table, key=False):
    """Bảng chính lúc này → ([bản ghi], [dòng ở đúng dạng đọc từ file], {ID dòng: (bản ghi, dòng)}). khoa=True: giữ khóa mọi dòng của
    bảng tới hết giao dịch (lúc ghi kết quả gộp)."""
    query = (select(MODELS.ReviewRow)
             .where(MODELS.ReviewRow.phien_ocr_id == ocr_session.id, MODELS.ReviewRow.bang == table)
             .execution_options(populate_existing=True))
    if key:
        query = query.with_for_update()
    records = sorted(session.execute(query).scalars().all(), key=lambda record: record.id)  # thứ tự bo_chay._dong_du_cot
    rows = bo_chay.row_like_step5(session, ocr_session, table, records)
    return records, rows, {record.ma_dong: (record, row) for record, row in zip(records, rows)}


def original_candidate(splits):
    """Bản gốc chọn được cho bảng trả về không có tab `_CHIA`: bảng chính hiện tại (so thẳng hai bảng) + bảng lúc chia của từng lần."""
    cg, _, _ = error()
    return [{'khoa': cg.MAIN_SOURCE, 'nhan': 'Bảng chính hiện tại (so thẳng hai bảng)'}] + [
        {'khoa': f'chia:{split_value["id"]}', 'nhan': f'Bảng lúc chia {cg.display_time(split_value.get("luc"))}'}
        for split_value in splits if split_value.get('_goc')]
