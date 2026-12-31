"""Hai sổ của địa bàn trong CSDL: danh sách hồ sơ ĐÃ LÀM (Biểu 1) và sổ BÀN GIAO báo cáo Bước 5 — thay hai file Excel trên máy quản trị
(dau_vao/excel/<Biểu 1>.xlsx khai ở dia_ban.json "da_lam"; ban_giao/handover_count.xlsx), để mọi người xem và đánh dấu bàn giao từ app.

Quy tắc không viết lại: khóa so mã (config.dossier_code_key), cách đọc file và tra cứu (scripts/da_lam.py — lớp DaLam), tóm tắt sổ bàn giao
theo báo cáo / theo hồ sơ (scripts/ban_giao.py — report_summaries, latest_by_record) đều gọi mã dùng chung với giao diện trên máy. Dòng sổ bàn giao
đưa ra ngoài ở đúng dạng dict của ban_giao.py (khóa ma, phien, thon, bao_cao, ngay, ghi_chu, dong, dau, luc, may) nên các hàm đó — và
ban_giao.ledger_bytes() khi Bước 5 trên máy chủ cần lại file xlsx — dùng thẳng được."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, insert, select, text

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS

VN_TIME = timezone(timedelta(hours=7))   # "Ghi lúc" của sổ là giờ Việt Nam không kèm múi (như file xlsx) — không theo múi giờ máy chủ / CSDL
KEY_HANDOVER = 731_420_002          # khóa tư vấn (pg_advisory_xact_lock, kèm id địa bàn): ghi sổ bàn giao của một địa bàn đi lần lượt


def error():
    """→ (config, ban_giao, da_lam) của scripts/."""
    RS.error()
    import ban_giao
    import config
    import da_lam
    return config, ban_giao, da_lam


# ------------------------------------------------------------------------------------------------------------ danh sách đã làm
def import_done(session, locality, data, store=None, user=None):
    """Thay cả danh sách đã làm của địa bàn bằng `dl` (da_lam.DaLam vừa đọc từ file) → số dòng. kho (FileStore) có thì giữ bản gốc của
    file trong kho tệp. Một dòng nhật ký + một sự kiện. `ai`: người lưu NGAY TRÊN MÁY CHỦ (ô Tổng hợp thửa đã xử lý của bản web —
    luu_da_lam_tu_tep); máy quản trị đẩy lên / lệnh nhap-da-lam thì không có (dòng nhật ký không người làm — nguoi_luu_da_lam)."""
    _, _, already_work = error()
    by_row = {}
    for group in (data.code, data.sheet_parcel):
        for items in group.values():
            for d in items:
                by_row[d['dong']] = d
    old = session.execute(select(M.DoneSource).where(M.DoneSource.dia_ban_id == locality.id)).scalar()
    before = None if old is None else {'ten': old.ten, 'sheet': old.sheet, 'so_dong': old.row_count}
    session.execute(delete(M.DoneRow).where(M.DoneRow.dia_ban_id == locality.id))
    session.execute(delete(M.DoneSource).where(M.DoneSource.dia_ban_id == locality.id))
    if by_row:
        session.execute(insert(M.DoneRow), [{'dia_ban_id': locality.id, 'dong': d['dong'], 'ma': d['ma'] or '',
                                             'khoa_ma': already_work.key_code(d['ma']) or None, 'to_thua': d['to_thua'] or None,
                                             'chu': d.get('chu'), 'dia_chi': d.get('dia_chi')}
                                            for _, d in sorted(by_row.items())])
    file_id = None
    if store is not None and data.path.is_file():
        sha256, has, _ = store.import_file(data.path)
        file_id = session.execute(select(M.FileRecord.id).where(M.FileRecord.sha256 == sha256)).scalar()
        if file_id is None:
            file = M.FileRecord(sha256=sha256, co=has)
            session.add(file)
            session.flush()
            file_id = file.id
    session.add(M.DoneSource(dia_ban_id=locality.id, ten=data.name, sheet=data.sheet, tep_id=file_id, so_dong=len(by_row)))
    session.flush()
    after = {'ten': data.name, 'sheet': data.sheet, 'so_dong': len(by_row), 'so_ma': len(data.code), 'so_thua': len(data.sheet_parcel)}
    nhat_ky.write(session, user, 'nhap', 'da_lam', locality.id, before=before, after=after, locality_id=locality.id)
    dong_bo.emit(session, 'nhap', 'da_lam', locality.id, locality.id, after)
    return len(by_row)


# 17/11/2026: danh sách đã làm của địa bàn lưu được ở HAI nơi — file khai ở dia_ban.json của máy quản trị (day_len đẩy lên mỗi lượt) và ô
# Tổng hợp thửa đã xử lý của bản web (luu_da_lam_tu_tep). Lượt đẩy không được âm thầm thay bản người ta vừa lưu trên máy chủ: tuyến
# PUT /api/v1/nhap/dia-ban/{id}/da-lam hỏi hai hàm dưới — như khai báo địa bàn (quan_tri.nguoi_sua_khai_bao / khac_khai_bao).
def done_saver(session, locality_id):
    """Lần thay danh sách đã làm GẦN NHẤT của địa bàn là do một người lưu trên máy chủ → (email, lúc). Do máy quản trị đẩy lên / lệnh
    nhap-da-lam (dòng nhật ký 'nhap' không người làm) hoặc chưa nhập lần nào → None."""
    nk = session.execute(select(M.AuditLog).where(M.AuditLog.dia_ban_id == locality_id, M.AuditLog.doi_tuong == 'da_lam', M.AuditLog.hanh_dong == 'nhap')
                       .order_by(M.AuditLog.id.desc()).limit(1)).scalar()
    if nk is None or nk.nguoi_dung_id is None:
        return None
    nd = session.get(M.User, nk.nguoi_dung_id)
    return (nd.email if nd else ''), nk.luc


def done_same(session, locality_id, data):
    """Danh sách `dl` (vừa đọc / vừa gửi lên) trùng danh sách đang có của địa bàn: cùng tên file, sheet và từng dòng."""
    show, _ = read_done(session, locality_id)
    if show is None:
        return False

    def dang(d):
        j = done_to_json(d)
        return j['ten'], j['sheet'], [(x['dong'], x['ma'] or '', x['to_thua'] or '', x.get('chu') or '', x.get('dia_chi') or '') for x in j['dong']]
    return dang(show) == dang(data)


def save_done_from_file(session, store, user, locality, path, sheet=''):
    """Ô Tổng hợp thửa đã xử lý của bản web (như PUT /api/luong-excel/da-lam của giao diện trên máy — "chọn là lưu"): file Excel `duong`
    (dau_vao/excel/<tên> trong cây tệp của địa bàn) thành danh sách đã làm của địa bàn — đọc bằng da_lam.doc_file, ghi bằng nhap_da_lam
    (thay cả danh sách; dùng chung cho Bước 1, Bước 4, Bước 5, trang Rà soát OCR). → {'ten', 'sheet', 'row_count', 'so_ma', 'so_thua'}.
    Đường dẫn sai / file không có / không đọc được (thiếu sheet, thiếu cột tờ - thửa BĐĐC, file hỏng) → ApiError 422, không ghi gì."""
    import shutil
    import tempfile
    import zipfile
    from pathlib import Path

    from trung_tam import tep_dia_ban as TDB
    from trung_tam.ho_so_quet import normalize_path
    from trung_tam.loi import INVALID_DATA, ApiError
    cfg, _, already_work = error()
    try:
        path = normalize_path(path)
    except ValueError:
        path = ''
    if not path.startswith('dau_vao/excel/'):
        raise ApiError(422, INVALID_DATA, 'Chọn một file Excel trong dau_vao/excel/ của địa bàn.', truong='tep')
    sheet = ' '.join(cfg.nfc(sheet or '').split()) or already_work.DEFAULT_SHEET
    file = TDB.one_file(session, locality.id, path)
    if file is None:
        raise ApiError(422, 'chua_co_tep', f'Máy chủ chưa có file {path} của địa bàn — tải file lên trước.', truong='tep')
    with tempfile.TemporaryDirectory(prefix='banin_da_lam_') as temp:
        ban = Path(temp) / Path(path).name               # chép ra đúng tên file: danh sách mang tên file, kho tệp không được phép đổi
        shutil.copyfile(store.open_file(file[1]), ban)
        try:
            data = already_work.read_file(ban, sheet)
        except zipfile.BadZipFile:
            raise ApiError(422, INVALID_DATA, 'File Excel hỏng hoặc không phải file Excel (.xlsx) — mở thử bằng Excel; hỏng thì tải lại file.',
                         truong='tep') from None
        except (already_work.DoneListError, ValueError, KeyError, OSError) as e:
            raise ApiError(422, INVALID_DATA, str(e).replace(str(ban), ban.name), truong='tep') from None
        n = import_done(session, locality, data, store, user)
    return {'ten': data.name, 'sheet': data.sheet, 'so_dong': n, 'so_ma': len(data.code), 'so_thua': len(data.sheet_parcel)}


def done_to_json(data):
    """DaLam đọc từ file → {'ten', 'sheet', 'dong': [{dong, ma, sheet_parcel, chu, dia_chi}]} gửi được qua JSON (máy quản trị đẩy lên)."""
    by_row = {}
    for group in (data.code, data.sheet_parcel):
        for items in group.values():
            for d in items:
                by_row[d['dong']] = d
    return {'ten': data.name, 'sheet': data.sheet, 'dong': [by_row[k] for k in sorted(by_row)]}


def done_from_json(name, sheet, row):
    """Ngược của da_lam_ra_json → da_lam.DaLam (không có file trên máy chủ: nhap_da_lam không giữ bản gốc)."""
    _, _, already_work = error()
    data = already_work.DoneList(name, sheet)
    for d in row:
        d = {'dong': int(d['dong']), 'ma': d.get('ma') or '', 'to_thua': d.get('to_thua') or '', 'chu': d.get('chu'), 'dia_chi': d.get('dia_chi')}
        key = already_work.key_code(d['ma'])
        if not key and not d['to_thua']:
            continue
        data.row_count += 1
        if key:
            data.code.setdefault(key, []).append(d)
        if d['to_thua']:
            data.row_count_has_key += 1
            data.sheet_parcel.setdefault(d['to_thua'], []).append(d)
    return data


def read_done(session, locality_id):
    """Danh sách đã làm của địa bàn → (da_lam.DaLam dựng từ CSDL, bản ghi nguồn), hoặc (None, None) khi chưa nhập. Cùng lớp với bản
    đọc từ file nên mọi chỗ tra cứu (row_of_code, by_sheet_parcel…) dùng chung."""
    _, _, already_work = error()
    ng = session.execute(select(M.DoneSource).where(M.DoneSource.dia_ban_id == locality_id)).scalar()
    if ng is None:
        return None, None
    data = already_work.DoneList(ng.ten, ng.sheet)
    column = (M.DoneRow.dong, M.DoneRow.ma, M.DoneRow.khoa_ma, M.DoneRow.to_thua, M.DoneRow.chu, M.DoneRow.dia_chi)
    for row, ma, code_key, sheet_parcel, chu, land_only in session.execute(select(*column).where(M.DoneRow.dia_ban_id == locality_id)
                                                                   .order_by(M.DoneRow.dong)):
        d = {'dong': row, 'ma': ma, 'to_thua': sheet_parcel or '', 'chu': chu, 'dia_chi': land_only}
        data.row_count += 1
        if code_key:
            data.code.setdefault(code_key, []).append(d)
        if sheet_parcel:
            data.row_count_has_key += 1
            data.sheet_parcel.setdefault(sheet_parcel, []).append(d)
    return data, ng


# ------------------------------------------------------------------------------------------------------------ sổ bàn giao
def ledger_row(b):
    """Bản ghi → dòng sổ dạng dict của scripts/ban_giao.py."""
    return {'ma': b.ma_ho_so, 'phien': b.phien, 'thon': b.thon, 'bao_cao': b.bao_cao, 'ngay': b.ngay.isoformat(), 'ghi_chu': b.ghi_chu,
            'dong': '' if b.row_count is None else str(b.row_count), 'dau': b.dau,
            'luc': b.tao_luc.astimezone(VN_TIME).replace(tzinfo=None).isoformat(timespec='seconds'), 'may': b.may}


def read_ledger(session, locality_id, report=None):
    """Dòng sổ bàn giao của địa bàn (cũ trước), hoặc chỉ của một báo cáo."""
    message = select(M.Handover).where(M.Handover.dia_ban_id == locality_id).order_by(M.Handover.tao_luc, M.Handover.id)
    if report is not None:
        message = message.where(M.Handover.bao_cao == report)
    return session.execute(message).scalars().all()


def _ledger_lock(session, locality_id):
    session.execute(text('SELECT pg_advisory_xact_lock(:a, :b)'), {'a': KEY_HANDOVER % 2_000_000_000, 'b': int(locality_id) % 2_000_000_000})


def _set(session, locality_id, report):
    old = read_ledger(session, locality_id, report)
    if old:
        session.execute(delete(M.Handover).where(M.Handover.id.in_([b.id for b in old])))
    return old


def mark(session, user, locality_id, report, dossier, day, write_owner=''):
    """Đánh dấu báo cáo `bao_cao` đã bàn giao ngày `ngay`: mọi hồ sơ của nó (ho_so {mã: {'phien', 'thon', 'dong', 'dau'}}) vào sổ;
    báo cáo đã đánh dấu thì thay (đổi ngày / ghi chú / danh sách) → số hồ sơ. Hai mã chỉ khác cách viết (cùng khóa) tính là một."""
    config, _, _ = error()
    _ledger_lock(session, locality_id)
    old = _set(session, locality_id, report)
    write_owner = ' '.join(str(write_owner or '').split())
    already_exists, new = set(), []
    for ma, h in sorted(dossier.items(), key=lambda x: x[0].casefold()):
        key = config.dossier_code_key(ma)
        if not key or key in already_exists:
            continue
        already_exists.add(key)
        new.append(M.Handover(dia_ban_id=locality_id, bao_cao=report, ma_ho_so=ma, khoa_ma=key, phien=h.get('phien') or '',
                             thon=h.get('thon') or '', ngay=day, ghi_chu=write_owner, so_dong=h.get('dong'), dau=h.get('dau') or '',
                             may=user.device.ten if user else '', nguoi_dung_id=user.user.id if user else None))
    session.add_all(new)
    session.flush()
    summary = {'bao_cao': report, 'ngay': day.isoformat(), 'ghi_chu': write_owner, 'so_ho_so': len(new)}
    nhat_ky.write(session, user, 'danh_dau', 'ban_giao', before={'so_ho_so': len(old)} if old else None, after=summary, locality_id=locality_id)
    dong_bo.emit(session, 'sua', 'ban_giao', None, locality_id, {**summary, 'da_ban_giao': True})
    return len(new)


def unmark(session, user, locality_id, report):
    """Bỏ đánh dấu bàn giao của một báo cáo → số hồ sơ đã bỏ (0: báo cáo chưa từng đánh dấu). Dòng cũ giữ trong nhật ký."""
    _ledger_lock(session, locality_id)
    old = _set(session, locality_id, report)
    if old:
        nhat_ky.write(session, user, 'bo_danh_dau', 'ban_giao', before={'bao_cao': report, 'dong': [ledger_row(b) for b in old]}, locality_id=locality_id)
        dong_bo.emit(session, 'sua', 'ban_giao', None, locality_id, {'bao_cao': report, 'so_ho_so': len(old), 'da_ban_giao': False})
    return len(old)


def import_ledger(session, locality, row, overwrite=False):
    """Đưa sổ bàn giao đọc từ file xlsx (ban_giao.read_entries) vào CSDL → số dòng. Sổ trong CSDL đã có dòng: ghi_de=False → SystemExit;
    ghi_de=True → thay cả sổ. Giữ nguyên "Ghi lúc" và tên máy của từng dòng; cùng báo cáo + cùng hồ sơ lặp lại thì lấy dòng ghi sau."""
    config, _, _ = error()
    _ledger_lock(session, locality.id)
    has = session.execute(select(func.count()).select_from(M.Handover).where(M.Handover.dia_ban_id == locality.id)).scalar_one()
    if has and not overwrite:
        raise SystemExit(f'Sổ bàn giao của {locality.ma} trong CSDL đã có {has} dòng — không nhập đè. Muốn bỏ sổ trên máy chủ (kể cả phần '
                         'mọi người đã đánh dấu ở đó) và nhập lại từ file: thêm --ghi-de.')
    if has:
        session.execute(delete(M.Handover).where(M.Handover.dia_ban_id == locality.id))
    by = {}
    for i, d in enumerate(sorted(row, key=lambda d: d.get('luc') or ''), 1):
        key = config.dossier_code_key(d.get('ma') or '')
        if not key or not d.get('bao_cao'):
            continue
        try:
            day = date.fromisoformat(str(d.get('ngay') or '')[:10])
        except ValueError:
            raise SystemExit(f'Sổ bàn giao: hồ sơ {d.get("ma")} của báo cáo {d.get("bao_cao")} có "Ngày bàn giao" không đọc được '
                             f'("{d.get("ngay")}") — sửa trong file (yyyy-mm-dd) rồi nhập lại.') from None
        try:
            time = datetime.fromisoformat(d['luc'])
            time = time.replace(tzinfo=VN_TIME) if time.tzinfo is None else time
        except (KeyError, ValueError):
            time = None
        row_count = int(d['dong']) if str(d.get('dong') or '').strip().isdigit() else None
        by[(d['bao_cao'], key)] = {'dia_ban_id': locality.id, 'bao_cao': d['bao_cao'], 'ma_ho_so': d['ma'], 'khoa_ma': key,
                                      'phien': d.get('phien') or '', 'thon': d.get('thon') or '', 'ngay': day,
                                      'ghi_chu': d.get('ghi_chu') or '', 'so_dong': row_count, 'dau': d.get('dau') or '',
                                      'may': d.get('may') or '', **({'tao_luc': time} if time else {})}
    for value in by.values():
        session.add(M.Handover(**value))
    session.flush()
    summary = {'so_dong': len(by), 'so_bao_cao': len({k[0] for k in by}), 'ghi_de': bool(has)}
    nhat_ky.write(session, None, 'nhap', 'ban_giao', before={'so_dong': has} if has else None, after=summary, locality_id=locality.id)
    dong_bo.emit(session, 'nhap', 'ban_giao', None, locality.id, summary)
    return len(by)
