"""Cây tệp của địa bàn trên máy chủ trung tâm (GĐ5, bảng tep_dia_ban) — thay các file nằm dưới data/<tỉnh>/<xã>/ trên máy quản trị cho
những bước chạy ở máy thợ mà kết quả là file (Bước 1 phân loại, về sau đọc bản đồ…): đầu vào (dau_vao/excel/<file TDP>.xlsx) và kết quả
(dot/<phiên>/phan_loai/…). Mỗi dòng: đường dẫn trong thư mục địa bàn như trên máy + tệp trong kho tệp (sha256) + phiên bản.

- Máy quản trị đẩy file vào bằng `day_len --tep` (tuyến /api/v1/nhap/dia-ban/{id}/tep); app liệt kê / tải về.
- Máy thợ kéo file theo kế hoạch của việc rồi ghi kết quả bằng `ghi_ket_qua`: file nào có sha256 lúc kéo khác bản đang có trên máy chủ
  (người khác vừa thay) thì kết quả ghi sang tên xung đột `<tên> (xung đột <giờ>).<đuôi>`, không đè."""

from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath

from sqlalchemy import delete, func, select

from trung_tam import mo_hinh as M
from trung_tam.ho_so_quet import normalize_path, file_id

VN_TZ = timezone(timedelta(hours=7))


def read(session, locality_id, prefix=''):
    """→ {đường dẫn: {'sha256', 'co', 'phien_ban', 'sua_luc'}} file của địa bàn bắt đầu bằng prefix (rỗng = mọi file)."""
    query = (select(M.LocalityFile.duong, M.FileRecord.sha256, M.FileRecord.co, M.LocalityFile.phien_ban, M.LocalityFile.sua_luc)
           .join(M.FileRecord, M.FileRecord.id == M.LocalityFile.tep_id).where(M.LocalityFile.dia_ban_id == locality_id).order_by(M.LocalityFile.duong))
    if prefix:
        query = query.where(M.LocalityFile.duong.startswith(prefix, autoescape=True))
    return {path: {'sha256': sha, 'co': size, 'phien_ban': version, 'sua_luc': modified.isoformat()} for path, sha, size, version, modified in session.execute(query)}


def one_file(session, locality_id, path):
    """(đường dẫn, sha256, số byte) của một file, hoặc None."""
    return session.execute(select(M.LocalityFile.duong, M.FileRecord.sha256, M.FileRecord.co).join(M.FileRecord, M.FileRecord.id == M.LocalityFile.tep_id)
                         .where(M.LocalityFile.dia_ban_id == locality_id, M.LocalityFile.duong == path)).first()


def write(session, locality_id, files, user_id=None, job_id=None):
    """Đưa file vào cây tệp (thêm, hoặc thay khi khác nội dung): files [(đường dẫn, sha256, số byte)] — tệp đã trong kho.
    → {'them', 'thay', 'giu'}."""
    result = {'them': 0, 'thay': 0, 'giu': 0}
    for path, sha256, size in files:
        path = normalize_path(path)
        file_id_value = file_id(session, sha256, size)
        row = session.execute(select(M.LocalityFile).where(M.LocalityFile.dia_ban_id == locality_id, M.LocalityFile.duong == path)
                           .with_for_update()).scalar()
        if row is None:
            session.add(M.LocalityFile(dia_ban_id=locality_id, duong=path, tep_id=file_id_value, nguoi_sua_id=user_id, viec_id=job_id))
            result['them'] += 1
        elif row.tep_id != file_id_value:
            row.tep_id, row.phien_ban, row.nguoi_sua_id, row.viec_id, row.sua_luc = file_id_value, row.phien_ban + 1, user_id, job_id, func.now()
            result['thay'] += 1
        else:
            result['giu'] += 1
        session.flush()
    return result


def delete_files(session, locality_id, paths):
    """Bỏ các file khỏi cây tệp của địa bàn (tệp vẫn ở kho tệp) → số file đã bỏ. Bước 3 trên máy chủ dùng khi đơn cũ đã dời sang _cu_."""
    paths, count = [normalize_path(path) for path in paths], 0
    for i in range(0, len(paths), 1000):                  # từng nghìn đường dẫn: một lệnh không vượt trần tham số của PostgreSQL
        count += session.execute(delete(M.LocalityFile).where(M.LocalityFile.dia_ban_id == locality_id,
                                                     M.LocalityFile.duong.in_(paths[i:i + 1000]))).rowcount
    return count


def conflict_name(path, at=None):
    parsed = PurePosixPath(path)
    return str(parsed.with_name(f'{parsed.stem} (xung đột {(at or datetime.now(VN_TZ)).strftime("%Y%m%d %H%M%S")}){parsed.suffix}'))


def write_result(session, locality_id, files, user_id=None, job_id=None):
    """Kết quả máy thợ: files [(đường dẫn, sha256, số byte, sha256 lúc kéo | None khi chưa có)]. Bản đang có khác bản lúc kéo → ghi
    sang tên xung đột. → {'them', 'thay', 'giu', 'xung_dot': [tên xung đột]}."""
    result = {'them': 0, 'thay': 0, 'giu': 0, 'xung_dot': []}
    for path, sha256, size, before in files:
        path = normalize_path(path)
        current = one_file(session, locality_id, path)
        if (current[1] if current else None) not in (before, sha256):
            path = conflict_name(path)
            result['xung_dot'].append(path)
        for key, count in write(session, locality_id, [(path, sha256, size)], user_id, job_id).items():
            result[key] += count
    return result
