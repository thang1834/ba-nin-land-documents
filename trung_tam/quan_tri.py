"""Lệnh quản trị chạy trên máy chủ (không qua API — dùng khi chưa có ai đăng nhập được, ví dụ tạo admin đầu tiên).

python -m trung_tam.quan_tri them-nguoi --email ten@gmail.com [--ho-ten "…"] [--vai admin|nhan_vien]
    Thêm người (hoặc đổi họ tên / vai, mở khóa nếu đã có). Ghi nhật ký với người làm = trống (lệnh máy chủ).

python -m trung_tam.quan_tri quyen --email ten@gmail.com --dia-ban <tỉnh>/<xã> --vai xem|sua|bo
    Cấp / đổi (xem, sua) hay bỏ (bo) quyền của một nhân viên ở một địa bàn (admin không cần). Có hiệu lực ở yêu cầu kế tiếp.

python -m trung_tam.quan_tri khoa-nguoi --email ten@gmail.com
    Khóa người: mọi phiên của người đó bị từ chối ngay (mở lại bằng them-nguoi). Không tự khóa admin cuối cùng.

python -m trung_tam.quan_tri thiet-bi [--email ten@gmail.com] [--ca-da-thu-hoi]
    Liệt kê thiết bị đã đăng nhập: số, người, tên máy, loại, mã số bản app, lần dùng cuối, lúc thu hồi.

python -m trung_tam.quan_tri thu-hoi-thiet-bi <số thiết bị>
    Thu hồi một thiết bị (mất máy, máy cũ): mọi phiên của thiết bị đó hết hiệu lực ngay; đăng nhập lại là thiết bị mới.

python -m trung_tam.quan_tri nhap-dia-ban <tỉnh>/<xã> [--goc <thư mục dự án có data/>]
    Đưa địa bàn đang làm trên máy (data/<tỉnh>/<xã>/thon.json + dia_ban.json, tên có dấu như giao diện) vào CSDL: thêm / cập nhật
    địa bàn (kèm nguyên nội dung dia_ban.json vào cột cau_hinh) và từng thôn (tên, thứ tự, tờ bản đồ, thôn cũ) theo tên. Chạy lại không tạo trùng, không đổi gì nếu file không đổi; thôn
    chỉ có trong CSDL (không còn trong file) giữ nguyên và được liệt kê — xóa thì làm trên app. Đọc file bằng chính hàm của
    scripts/config.py (read_villages, read_sheet_villages, read_old_villages, read_commune_code, accented_name). Mỗi thay đổi có nhật ký + sự kiện.

python -m trung_tam.quan_tri nhap-ra-soat <tỉnh>/<xã> <mã phiên> [--bang <tên file>] [--ghi-de] [--goc <thư mục dự án có data/>]
    Đưa bảng rà soát của một phiên Bước 4 trên máy (data/<tỉnh>/<xã>/dot/<mã phiên>/ra_soat*.xlsx — mọi bảng, hoặc chỉ --bang) vào
    CSDL: mỗi hàng một dòng `ra_soat_dong` (giá trị, trạng thái, ghi chú người kiểm, phần máy ghi, ô tô vàng). Địa bàn phải có trong
    CSDL trước (nhap-dia-ban). Bảng đã có dòng trong CSDL thì dừng, không đè việc đã kiểm trên máy chủ; --ghi-de xóa hết dòng cũ của
    bảng rồi nhập lại từ file. Đọc file bằng scripts/ocr/review.read_review. Mỗi bảng một dòng nhật ký + một sự kiện.

python -m trung_tam.quan_tri nhap-ho-so <tỉnh>/<xã> <mã phiên> [--goc <thư mục dự án có data/>]
    Đưa hồ sơ của một phiên Bước 4 trên máy (data/<tỉnh>/<xã>/dot/<mã phiên>/ho_so/<Mã>/: <Mã>.json + các PDF) lên máy chủ: JSON
    máy đọc vào bảng `ho_so`, PDF vào kho tệp (thư mục TRUNG_TAM_KHO_TEP, theo sha256 — file đã có không chép lại). Chạy lại được:
    hồ sơ không đổi thì bỏ qua, JSON / PDF đổi thì cập nhật. Cần cho ảnh trang của Rà soát; bảng rà soát nhập riêng (nhap-ra-soat).

python -m trung_tam.quan_tri nhap-da-lam <tỉnh>/<xã> [--goc <thư mục dự án có data/>]
    Đưa danh sách hồ sơ đã làm (Biểu 1) của địa bàn vào CSDL: file khai ở dia_ban.json "da_lam" (trong dau_vao/excel/), đọc bằng
    scripts/da_lam.py. Mỗi lần chạy thay cả danh sách (danh sách chỉ đọc, nguồn là file). Có TRUNG_TAM_KHO_TEP thì giữ cả bản gốc của file.

python -m trung_tam.quan_tri nhap-ban-giao <tỉnh>/<xã> [--ghi-de] [--goc <thư mục dự án có data/>]
    Đưa sổ bàn giao báo cáo Bước 5 (data/<tỉnh>/<xã>/ban_giao/handover_count.xlsx, đọc bằng scripts/ban_giao.py) vào CSDL, giữ "Ghi lúc"
    và tên máy từng dòng. Sổ trong CSDL đã có dòng thì dừng — không đè phần mọi người đã đánh dấu trên máy chủ; --ghi-de thay cả sổ.

python -m trung_tam.quan_tri nhap-so-theo-doi <tỉnh>/<xã> [--ghi-de] [--goc <thư mục dự án có data/>]
    Đưa sổ theo dõi (data/<tỉnh>/<xã>/theo_doi/THEO_DOI_GCN.xlsx — sheet THEO DÕI và HỒ SƠ OCR, đọc bằng ui/core/tracker_io.load) vào
    CSDL, mỗi thửa một dòng. Sổ còn cấu trúc cũ (thiếu cột) thì dừng: chạy Bước 2 trên máy một lần để chuyển. Sổ trong CSDL đã có
    dòng thì dừng; --ghi-de thay cả sổ."""

import argparse
import json
import re
import sys
from pathlib import Path

from sqlalchemy import func, select

from trung_tam import dong_bo as SYNC
from trung_tam import lich_su as HISTORY
from trung_tam import mo_hinh as MODELS
from trung_tam import nhat_ky as AUDIT_LOG
from trung_tam.cau_hinh import Config
from trung_tam.csdl import create_db_engine, create_factory

USER_COLUMNS = ('email', 'ho_ten', 'vai', 'khoa')
LOCALITY_COLUMNS = ('ma', 'ten_tinh', 'ten_xa', 'ma_xa', 'cau_hinh')
VILLAGE_COLUMNS = ('ten', 'thu_tu', 'to_ban_do', 'thon_cu')
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def add_user(session, email, full_name='', role='nhan_vien'):
    """→ (User, đã có từ trước hay không). Đã có thì cập nhật họ tên (nếu truyền), vai, mở khóa; tăng phien_ban."""
    if role not in MODELS.USER_ROLE:
        raise SystemExit(f'Vai phải là một trong: {", ".join(MODELS.USER_ROLE)}')
    email = email.strip().lower()
    user = session.execute(select(MODELS.User).where(MODELS.User.email == email).with_for_update()).scalar()
    if user is None:
        user = MODELS.User(email=email, ho_ten=full_name.strip(), vai=role)
        session.add(user)
        session.flush()
        AUDIT_LOG.write(session, None, 'them', 'nguoi_dung', user.id, after=AUDIT_LOG.snapshot(user, USER_COLUMNS))
        return user, False
    before = AUDIT_LOG.snapshot(user, USER_COLUMNS)
    user.ho_ten = full_name.strip() or user.ho_ten
    user.vai, user.khoa, user.phien_ban = role, False, user.phien_ban + 1
    session.flush()
    AUDIT_LOG.write(session, None, 'sua', 'nguoi_dung', user.id, before=before, after=AUDIT_LOG.snapshot(user, USER_COLUMNS))
    return user, True


def _user_by_email(session, email):
    user = session.execute(select(MODELS.User).where(MODELS.User.email == email.strip().lower()).with_for_update()).scalar()
    if user is None:
        raise SystemExit(f'Không có người dùng {email} — thêm bằng them-nguoi')
    return user


def set_permission(session, email, locality_code, role):
    """vai 'xem' / 'sua' → cấp hay đổi; 'bo' → bỏ quyền. → câu báo. Nhật ký như tuyến /quan-tri/nguoi-dung/{id}/quyen."""
    user = _user_by_email(session, email)
    locality = session.execute(select(MODELS.Locality).where(MODELS.Locality.ma == locality_code)).scalar()
    if locality is None:
        raise SystemExit(f'Không có địa bàn {locality_code}')
    grant = session.execute(select(MODELS.LocalityPermission).where(MODELS.LocalityPermission.nguoi_dung_id == user.id, MODELS.LocalityPermission.dia_ban_id == locality.id)
                      .with_for_update()).scalar()
    key = f'{user.id}:{locality.ma}'
    if role == 'bo':
        if grant is None:
            return f'{user.email} không có quyền ở {locality.ma}'
        AUDIT_LOG.write(session, None, 'bo_quyen', 'quyen_dia_ban', key, before={'vai': grant.vai}, locality_id=locality.id)
        session.delete(grant)
        return f'Đã bỏ quyền của {user.email} ở {locality.ma}'
    if role not in MODELS.LOCALITY_ROLE:
        raise SystemExit(f'Vai phải là một trong: {", ".join(MODELS.LOCALITY_ROLE)}, bo')
    AUDIT_LOG.write(session, None, 'cap_quyen', 'quyen_dia_ban', key, before={'vai': grant.vai} if grant else None, after={'vai': role}, locality_id=locality.id)
    if grant is None:
        session.add(MODELS.LocalityPermission(nguoi_dung_id=user.id, dia_ban_id=locality.id, vai=role))
    else:
        grant.vai = role
    note = ' (admin vốn làm được mọi địa bàn)' if user.vai == 'admin' else ''
    return f'{user.email}: quyền {role} ở {locality.ma}{note}'


def lock_user(session, email):
    user = _user_by_email(session, email)
    if user.vai == 'admin' and not user.khoa:
        remaining = session.scalar(select(func.count()).select_from(MODELS.User).where(MODELS.User.vai == 'admin', MODELS.User.khoa.is_(False)))
        if remaining <= 1:
            raise SystemExit('Đây là admin cuối cùng còn mở — thêm admin khác trước')
    if user.khoa:
        return f'{user.email} đã bị khóa từ trước'
    before = AUDIT_LOG.snapshot(user, USER_COLUMNS)
    user.khoa, user.phien_ban = True, user.phien_ban + 1
    session.flush()
    AUDIT_LOG.write(session, None, 'sua', 'nguoi_dung', user.id, before=before, after=AUDIT_LOG.snapshot(user, USER_COLUMNS))
    return f'Đã khóa {user.email} — mọi phiên bị từ chối từ yêu cầu kế tiếp'


def device_list(session, email=None, case_already_revoke=False):
    """[(ThietBi, email)] theo số thiết bị."""
    query = select(MODELS.Device, MODELS.User.email).join(MODELS.User, MODELS.User.id == MODELS.Device.nguoi_dung_id).order_by(MODELS.Device.id)
    if email:
        query = query.where(MODELS.User.email == email.strip().lower())
    if not case_already_revoke:
        query = query.where(MODELS.Device.thu_hoi_luc.is_(None))
    return list(session.execute(query))


def revoke_device(session, id_):
    device = session.get(MODELS.Device, id_, with_for_update=True)
    if device is None:
        raise SystemExit(f'Không có thiết bị số {id_}')
    if device.thu_hoi_luc is not None:
        return f'Thiết bị {id_} ({device.ten}) đã thu hồi từ trước'
    device.thu_hoi_luc = func.now()
    AUDIT_LOG.write(session, None, 'thu_hoi', 'thiet_bi', device.id, after={'ten': device.ten, 'nguoi_dung_id': device.nguoi_dung_id})
    return f'Đã thu hồi thiết bị {id_} ({device.ten}) — mọi phiên của nó hết hiệu lực ngay'


def _config():
    path = str(PROJECT_ROOT / 'scripts')
    if path not in sys.path:
        sys.path.insert(0, path)
    import config
    return config


def read_machine_locality(ma, root=PROJECT_ROOT):
    """Địa bàn trên máy → ({ma, ten_tinh, ten_xa, ma_xa}, [{ten, thu_tu, to_ban_do, old_village}]) theo thứ tự của thon.json."""
    cfg = _config()
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    paths = cfg.paths(root, ma)
    if not Path(paths['VILLAGE_PATH']).parent.is_dir():
        raise SystemExit(f'Không có thư mục địa bàn {Path(paths["VILLAGE_PATH"]).parent}')
    province, commune = cfg.accented_name(ma, root=root)
    commune_code = cfg.read_commune_code(paths['LOCALITY_PATH'], ma) or None
    sheets, old_villages = cfg.read_sheet_villages(paths['VILLAGE_PATH']), cfg.read_old_villages(paths['VILLAGE_PATH'])
    villages = [{'ten': name, 'thu_tu': i, 'to_ban_do': sheets.get(name, []), 'thon_cu': old_villages.get(name, {})}
            for i, name in enumerate(cfg.read_villages(paths['VILLAGE_PATH']))]
    try:                                      # nguyên dia_ban.json (quy đổi tờ, địa chỉ 2 cấp, khai danh sách đã làm…): Bước 5 trên máy chủ cần
        config_data = json.loads(Path(paths['LOCALITY_PATH']).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        config_data = {}
    return {'ma': ma, 'ten_tinh': province, 'ten_xa': commune, 'ma_xa': commune_code if commune_code and re.fullmatch(r'\d{5}', commune_code) else None,
            'cau_hinh': config_data if isinstance(config_data, dict) else {}}, villages


def _write_record(session, model, columns, values, existing, entity, locality_id_of, actor=None):
    """Thêm (cu None) hoặc sửa khi khác → 'them' / 'sua' / None (không đổi). Nhật ký (người làm `ai`; None = lệnh chạy trên máy
    chủ) + sự kiện trong cùng giao dịch."""
    if existing is None:
        new = model(**values)
        session.add(new)
        session.flush()
        locality_id = locality_id_of(new)
        AUDIT_LOG.write(session, actor, 'them', entity, new.id, after=AUDIT_LOG.snapshot(new, columns), locality_id=locality_id)
        SYNC.emit(session, 'them', entity, new.id, locality_id, AUDIT_LOG.snapshot(new, columns))
        return new, 'them'
    before = AUDIT_LOG.snapshot(existing, columns)
    # thôn cũ: khác thứ tự khai cũng là khác (dict == dict bỏ qua thứ tự khóa)
    if all(MODELS.same_old_hamlet_order(before[column], values[column]) if column == 'thon_cu' else before[column] == values[column] for column in columns if column in values):
        return existing, None
    for column, value in values.items():
        setattr(existing, column, value)
    existing.phien_ban, existing.sua_luc = existing.phien_ban + 1, func.now()
    session.flush()
    locality_id = locality_id_of(existing)
    AUDIT_LOG.write(session, actor, 'sua', entity, existing.id, before=before, after=AUDIT_LOG.snapshot(existing, columns), locality_id=locality_id)
    SYNC.emit(session, 'sua', entity, existing.id, locality_id, AUDIT_LOG.snapshot(existing, columns))
    return existing, 'sua'


def import_locality(session, ma, root=PROJECT_ROOT):
    """→ {'dia_ban': them|sua|None, 'them': [thôn], 'sua': [thôn], 'chi_trong_csdl': [thôn]}."""
    result = apply_locality(session, *read_machine_locality(ma, root))
    result.pop('id')
    return result


def apply_locality(session, value, list_hamlet, user=None, delete_parcel=False):
    """Ghi địa bàn + thôn (dạng doc_dia_ban_may trả) vào CSDL — dùng chung cho lệnh nhap-dia-ban (đọc file trên máy chủ), tuyến nhận
    dữ liệu máy quản trị đẩy lên (trung_tam/routers/nhap.py) và trang Quản trị trên bản web (routers/quan_tri_dia_ban.py — `ai` là quản
    trị viên đang làm; xoa_thua=True: ds_thon là CẢ bảng thôn, thôn trong CSDL không có trong bảng thì xóa, kq['xoa']). → như
    nhap_dia_ban, thêm 'id'."""
    ma = value['ma']
    existing = session.execute(select(MODELS.Locality).where(MODELS.Locality.ma == ma).with_for_update()).scalar()
    locality, action = _write_record(session, MODELS.Locality, LOCALITY_COLUMNS, value, existing, 'dia_ban', lambda x: x.id, user)
    result = {'id': locality.id, 'dia_ban': action, 'them': [], 'sua': [], 'chi_trong_csdl': []}
    existing = {village.ten: village for village in session.execute(select(MODELS.Hamlet).where(MODELS.Hamlet.dia_ban_id == locality.id).with_for_update()).scalars()}
    for village in list_hamlet:
        _, action = _write_record(session, MODELS.Hamlet, VILLAGE_COLUMNS, {**village, 'dia_ban_id': locality.id}, existing.pop(village['ten'], None), 'thon', lambda row: row.dia_ban_id, user)
        if action:
            result[action].append(village['ten'])
    if not delete_parcel:
        result['chi_trong_csdl'] = sorted(existing)
        return result
    for village in existing.values():
        before, id_ = AUDIT_LOG.snapshot(village, VILLAGE_COLUMNS), village.id
        session.delete(village)
        session.flush()
        AUDIT_LOG.write(session, user, 'xoa', 'thon', id_, before=before, locality_id=locality.id)
        SYNC.emit(session, 'xoa', 'thon', id_, locality.id, {'id': id_})
    result['xoa'] = sorted(existing)
    return result


# Khai báo địa bàn sửa được ở HAI nơi: file dia_ban.json / thon.json của máy quản trị (day_len đẩy lên ở đầu mỗi lượt) và máy chủ (trang
# Quản trị của bản web — routers/quan_tri_dia_ban.py; tuyến /dia-ban, /thon của app). 17/11/2026: lượt đẩy không được âm thầm ghi đè phần
# người ta vừa sửa trên máy chủ — tuyến PUT /api/v1/nhap/dia-ban hỏi hai hàm dưới.
DECLARATION_KEYS = {'dia_chi_2_cap': 'Địa chỉ 2 cấp', 'quy_doi_to': 'quy đổi tờ'}      # khóa của cau_hinh sửa được trên máy chủ


def declaration_editor(session, db_id):
    """Lần đổi khai báo GẦN NHẤT của địa bàn (nhật ký them / sua / xoa của bảng dia_ban, thon) là do một người làm trên máy chủ →
    (email, lúc). Do máy quản trị đẩy lên (ap_dia_ban không có `ai` — dòng nhật ký không người làm) hoặc chưa đổi lần nào → None."""
    entry = session.execute(select(MODELS.AuditLog).where(MODELS.AuditLog.dia_ban_id == db_id, MODELS.AuditLog.doi_tuong.in_(('dia_ban', 'thon')),
                                              MODELS.AuditLog.hanh_dong.in_(('them', 'sua', 'xoa'))).order_by(MODELS.AuditLog.id.desc()).limit(1)).scalar()
    if entry is None or entry.nguoi_dung_id is None:
        return None
    user = session.get(MODELS.User, entry.nguoi_dung_id)
    return (user.email if user else ''), entry.luc


def declaration_differs(session, locality, value, list_hamlet):
    """Bản gửi lên (dạng doc_dia_ban_may) khác khai báo đang có của địa bàn `db` ở đâu → [nhãn] — chỉ xét phần sửa được trên máy chủ:
    tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ, danh sách thôn (tên + thứ tự), tờ của thôn, thôn cũ (kể cả thứ tự khai). [] = giống."""
    differences = []
    if (locality.ten_tinh, locality.ten_xa) != (value['ten_tinh'], value['ten_xa']):
        differences.append('tên')
    if (locality.ma_xa or None) != (value.get('ma_xa') or None):
        differences.append('mã xã')
    old, new = locality.cau_hinh or {}, value.get('cau_hinh') or {}
    differences += [label for field, label in DECLARATION_KEYS.items() if old.get(field) != new.get(field)]
    current = session.execute(select(MODELS.Hamlet).where(MODELS.Hamlet.dia_ban_id == locality.id).order_by(MODELS.Hamlet.thu_tu, MODELS.Hamlet.id)).scalars().all()
    sent = sorted(list_hamlet, key=lambda village: village.get('thu_tu', 0))
    if [village.ten for village in current] != [village['ten'] for village in sent]:
        differences.append('danh sách thôn')
    by_name = {village['ten']: village for village in sent}
    common = [(village, by_name[village.ten]) for village in current if village.ten in by_name]
    if any(list(current_row.to_ban_do or []) != list(sent_row.get('to_ban_do') or []) for current_row, sent_row in common):
        differences.append('tờ của thôn')
    if any(not MODELS.same_old_hamlet_order(current_row.thon_cu, sent_row.get('thon_cu')) for current_row, sent_row in common):
        differences.append('thôn cũ')
    return differences


def import_review(session, ma, session_code, root=PROJECT_ROOT, table=None, overwrite=False):
    """→ {tên bảng: số dòng đã nhập}."""
    from trung_tam import ra_soat as REVIEW
    cfg = _config()
    _, review = REVIEW.error()
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    locality = session.execute(select(MODELS.Locality).where(MODELS.Locality.ma == ma)).scalar()
    if locality is None:
        raise SystemExit(f'Địa bàn {ma} chưa có trong CSDL — chạy nhap-dia-ban {ma} trước.')
    folder = cfg.batch_folder(session_code, batch_dir=cfg.paths(root, ma)['BATCH_DIR'])['BATCH']
    tables = cfg.review_tables(folder)
    if table:
        tables = [path for path in tables if table in (path.name, cfg.table_key(path.name))]
    if not tables:
        raise SystemExit(f'Không thấy bảng rà soát {table or "ra_soat*.xlsx"} trong {folder}')
    return {cfg.table_key(path.name): REVIEW.import_table(session, locality, session_code, cfg.table_key(path.name), review.read_review(path, full=True), overwrite=overwrite)
            for path in tables}


def import_dossier(session, ma, session_code, root=PROJECT_ROOT, store_folder=None):
    """→ kết quả của ho_so.nhap_ho_so_phien. thu_muc_kho: thư mục kho tệp (mặc định TRUNG_TAM_KHO_TEP)."""
    from trung_tam import ho_so as RECORDS
    from trung_tam.kho_tep import FileStore
    cfg = _config()
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    store_folder = store_folder or Config.from_env().file_store
    if not store_folder:
        raise SystemExit('Chưa đặt thư mục kho tệp — thêm TRUNG_TAM_KHO_TEP=<thư mục> vào biến môi trường hoặc .secrets/trung_tam.env.')
    locality = session.execute(select(MODELS.Locality).where(MODELS.Locality.ma == ma)).scalar()
    if locality is None:
        raise SystemExit(f'Địa bàn {ma} chưa có trong CSDL — chạy nhap-dia-ban {ma} trước.')
    folder = cfg.batch_folder(session_code, batch_dir=cfg.paths(root, ma)['BATCH_DIR'])['BATCH']
    if not (folder / 'ho_so').is_dir():
        raise SystemExit(f'Không thấy thư mục hồ sơ {folder / "ho_so"}')
    return RECORDS.import_session_dossier(session, FileStore(store_folder), locality, session_code, folder)


def _locality_in_db(session, ma):
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    locality = session.execute(select(MODELS.Locality).where(MODELS.Locality.ma == ma)).scalar()
    if locality is None:
        raise SystemExit(f'Địa bàn {ma} chưa có trong CSDL — chạy nhap-dia-ban {ma} trước.')
    return locality


def import_done(session, ma, root=PROJECT_ROOT, store_folder=None):
    """→ (tên file, số dòng đã nhập)."""
    from trung_tam import so_sach as BOOKS
    from trung_tam.kho_tep import FileStore
    cfg, _, already_work = BOOKS.error()
    locality = _locality_in_db(session, ma)
    paths = cfg.paths(root, ma)
    try:
        done_list = already_work.read(paths['LOCALITY_PATH'], paths['INPUT_EXCEL'])
    except already_work.DoneListError as e:
        raise SystemExit(f'Không đọc được danh sách đã làm của {ma}: {e}') from None
    if done_list is None:
        raise SystemExit(f'Địa bàn {ma} chưa khai danh sách đã làm (dia_ban.json "da_lam") — khai ở trang Quản trị địa bàn trên máy rồi chạy lại.')
    store_folder = store_folder or Config.from_env().file_store
    return done_list.name, BOOKS.import_done(session, locality, done_list, FileStore(store_folder) if store_folder else None)


def import_handover(session, ma, root=PROJECT_ROOT, overwrite=False):
    """→ số dòng sổ đã nhập."""
    from trung_tam import so_sach as BOOKS
    cfg, handover, _ = BOOKS.error()
    locality = _locality_in_db(session, ma)
    file_path = handover.ledger_path(cfg.paths(root, ma))
    if not file_path.is_file():
        raise SystemExit(f'Không thấy sổ bàn giao {file_path}')
    try:
        rows = handover.read_entries(file_path)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    return BOOKS.import_ledger(session, locality, rows, overwrite=overwrite)


def import_tracker(session, ma, root=PROJECT_ROOT, overwrite=False):
    """→ {sheet: số dòng đã nhập}."""
    from trung_tam import so_sach as BOOKS
    from trung_tam import theo_doi as TRACKING
    cfg, _, _ = BOOKS.error()
    tracker_io, _ = TRACKING.error()
    locality = _locality_in_db(session, ma)
    file_path = Path(cfg.paths(root, ma)['TRACKING_PATH'])
    if not file_path.is_file():
        raise SystemExit(f'Không thấy sổ theo dõi {file_path}')
    by_tab, missing = {}, []
    try:
        for tab in tracker_io.parcel_sheets(file_path):
            by_tab[tab], _ = tracker_io.load(file_path, missing=missing, sheet=tab)
    except (ValueError, KeyError) as e:
        raise SystemExit(str(e.args[0] if e.args else e)) from None
    if missing:
        raise SystemExit(f'Sổ {file_path.name} còn cấu trúc cũ (thiếu cột {", ".join(dict.fromkeys(missing))}) — chạy Bước 2 trên máy một lần để '
                         'chuyển sổ rồi nhập lại.')
    if not by_tab:
        raise SystemExit(f'Sổ {file_path.name} không có sheet thửa nào.')
    return TRACKING.import_ledger(session, locality, by_tab, overwrite=overwrite)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m trung_tam.quan_tri', description='Lệnh quản trị máy chủ trung tâm')
    subparsers = parser.add_subparsers(dest='lenh', required=True)
    add_user_parser = subparsers.add_parser('them-nguoi', help='thêm người dùng (hoặc đổi vai / mở khóa người đã có)')
    add_user_parser.add_argument('--email', required=True, help='Gmail người dùng đăng nhập')
    add_user_parser.add_argument('--ho-ten', default='', help='họ tên hiển thị (để trống thì lấy tên Google lúc đăng nhập đầu)')
    add_user_parser.add_argument('--vai', default='nhan_vien', choices=MODELS.USER_ROLE, help='admin hoặc nhan_vien (mặc định)')
    grant_parser = subparsers.add_parser('quyen', help='cấp / đổi / bỏ quyền của một người ở một địa bàn')
    grant_parser.add_argument('--email', required=True, help='Gmail người dùng')
    grant_parser.add_argument('--dia-ban', required=True, help='mã địa bàn, vd bac_ninh/cam_ly')
    grant_parser.add_argument('--vai', required=True, choices=(*MODELS.LOCALITY_ROLE, 'bo'), help='xem, sua, hoặc bo (bỏ quyền)')
    lock_parser = subparsers.add_parser('khoa-nguoi', help='khóa một người (mở lại bằng them-nguoi)')
    lock_parser.add_argument('--email', required=True, help='Gmail người dùng')
    device_parser = subparsers.add_parser('thiet-bi', help='liệt kê thiết bị đã đăng nhập')
    device_parser.add_argument('--email', default='', help='chỉ thiết bị của người này')
    device_parser.add_argument('--ca-da-thu-hoi', action='store_true', help='kể cả thiết bị đã thu hồi')
    revoke_parser = subparsers.add_parser('thu-hoi-thiet-bi', help='thu hồi một thiết bị (mọi phiên của nó hết hiệu lực ngay)')
    revoke_parser.add_argument('id', type=int, help='số thiết bị (cột đầu của lệnh thiet-bi)')
    import_locality_parser = subparsers.add_parser('nhap-dia-ban', help='đưa địa bàn trên máy (thon.json, dia_ban.json) vào CSDL')
    import_locality_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_locality_parser.add_argument('--goc', default=str(PROJECT_ROOT), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_review_parser = subparsers.add_parser('nhap-ra-soat', help='đưa bảng rà soát xlsx của một phiên Bước 4 vào CSDL')
    import_review_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_review_parser.add_argument('phien', help='mã phiên Bước 4 (tên thư mục trong dot/)')
    import_review_parser.add_argument('--bang', default='', help='chỉ nhập bảng tên này (vd ra_soat.xlsx); mặc định mọi ra_soat*.xlsx của phiên')
    import_review_parser.add_argument('--ghi-de', action='store_true', help='bảng đã có trong CSDL: thay bằng file (dòng giống file giữ nguyên)')
    import_review_parser.add_argument('--goc', default=str(PROJECT_ROOT), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_records_parser = subparsers.add_parser('nhap-ho-so', help='đưa hồ sơ (JSON máy đọc + PDF) của một phiên Bước 4 lên máy chủ')
    import_records_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_records_parser.add_argument('phien', help='mã phiên Bước 4 (tên thư mục trong dot/)')
    import_records_parser.add_argument('--goc', default=str(PROJECT_ROOT), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_done_parser = subparsers.add_parser('nhap-da-lam', help='đưa danh sách hồ sơ đã làm (Biểu 1) của địa bàn vào CSDL')
    import_done_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_done_parser.add_argument('--goc', default=str(PROJECT_ROOT), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_handover_parser = subparsers.add_parser('nhap-ban-giao', help='đưa sổ bàn giao báo cáo Bước 5 của địa bàn vào CSDL')
    import_handover_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_handover_parser.add_argument('--ghi-de', action='store_true', help='sổ trong CSDL đã có dòng: thay cả sổ bằng file')
    import_handover_parser.add_argument('--goc', default=str(PROJECT_ROOT), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_tracking_parser = subparsers.add_parser('nhap-so-theo-doi', help='đưa sổ theo dõi THEO_DOI_GCN.xlsx của địa bàn vào CSDL')
    import_tracking_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_tracking_parser.add_argument('--ghi-de', action='store_true', help='sổ trong CSDL đã có dòng: thay cả sổ bằng file (thửa giống file giữ nguyên)')
    import_tracking_parser.add_argument('--goc', default=str(PROJECT_ROOT), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    args = parser.parse_args(argv)
    engine = create_db_engine(Config.from_env().db_url)
    with create_factory(engine).begin() as session:
        if args.lenh.startswith('nhap-'):
            HISTORY.set(session, source='day_len')
        if args.lenh == 'them-nguoi':
            user, existed = add_user(session, args.email, args.ho_ten, args.vai)
            print(f'{"Đã cập nhật" if existed else "Đã thêm"} {user.email} (vai {user.vai})')
        elif args.lenh == 'quyen':
            print(set_permission(session, args.email, args.dia_ban, args.vai))
        elif args.lenh == 'khoa-nguoi':
            print(lock_user(session, args.email))
        elif args.lenh == 'thiet-bi':
            for device, email in device_list(session, args.email or None, args.ca_da_thu_hoi):
                format_time = lambda t: t.astimezone().strftime('%d/%m/%Y %H:%M') if t else '—'  # noqa: E731
                print(f'{device.id}\t{email}\t{device.ten}\t{device.loai}\tbản {device.ban_app or "?"}\tdùng cuối {format_time(device.dung_cuoi_luc)}'
                      + (f'\tthu hồi {format_time(device.thu_hoi_luc)}' if device.thu_hoi_luc else ''))
        elif args.lenh == 'thu-hoi-thiet-bi':
            print(revoke_device(session, args.id))
        elif args.lenh == 'nhap-da-lam':
            name, count = import_done(session, args.ma, Path(args.goc))
            print(f'Danh sách đã làm của {args.ma}: đã nhập {count} dòng từ {name}')
        elif args.lenh == 'nhap-ban-giao':
            print(f'Sổ bàn giao của {args.ma}: đã nhập {import_handover(session, args.ma, Path(args.goc), args.ghi_de)} dòng')
        elif args.lenh == 'nhap-so-theo-doi':
            result = import_tracker(session, args.ma, Path(args.goc), args.ghi_de)
            print(f'Sổ theo dõi của {args.ma}: đã nhập ' + ', '.join(f'{count} dòng sheet {sheet}' for sheet, count in result.items()))
        elif args.lenh == 'nhap-ho-so':
            result = import_dossier(session, args.ma, args.phien, Path(args.goc))
            print(f'Phiên {args.phien}: hồ sơ thêm {result["them"]}, cập nhật {result["sua"]}, không đổi {result["khong_doi"]}; chép {result["tep_moi"]} '
                  f'tệp mới ({result["byte_moi"] / 1e6:.1f} MB) vào kho tệp')
            for message in result['loi']:
                print(f'  bỏ qua — {message}')
        elif args.lenh == 'nhap-ra-soat':
            for name, count in import_review(session, args.ma, args.phien, Path(args.goc), args.bang or None, args.ghi_de).items():
                print(f'Phiên {args.phien}, bảng {name}: đã nhập {count} dòng')
        else:
            result = import_locality(session, args.ma, Path(args.goc))
            print(f'Địa bàn {args.ma}: {({"them": "đã thêm", "sua": "đã cập nhật"}).get(result["dia_ban"], "không đổi")}; thôn thêm '
                  f'{len(result["them"])}, sửa {len(result["sua"])}' + (f'; chỉ có trong CSDL (giữ nguyên): {", ".join(result["chi_trong_csdl"])}'
                                                                if result['chi_trong_csdl'] else ''))
    engine.dispose()
    return 0


if __name__ == '__main__':
    sys.exit(main())
