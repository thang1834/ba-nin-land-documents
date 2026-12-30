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
from trung_tam.cau_hinh import CauHinh
from trung_tam.csdl import tao_engine, tao_nha_may

USER_COLUMNS = ('email', 'ho_ten', 'vai', 'khoa')
LOCALITY_COLUMNS = ('ma', 'ten_tinh', 'ten_xa', 'ma_xa', 'cau_hinh')
VILLAGE_COLUMNS = ('ten', 'thu_tu', 'to_ban_do', 'thon_cu')
GOC_DU_AN = Path(__file__).resolve().parent.parent


def them_nguoi(phien, email, ho_ten='', vai='nhan_vien'):
    """→ (NguoiDung, đã có từ trước hay không). Đã có thì cập nhật họ tên (nếu truyền), vai, mở khóa; tăng phien_ban."""
    if vai not in MODELS.VAI_NGUOI:
        raise SystemExit(f'Vai phải là một trong: {", ".join(MODELS.VAI_NGUOI)}')
    email = email.strip().lower()
    user = phien.execute(select(MODELS.NguoiDung).where(MODELS.NguoiDung.email == email).with_for_update()).scalar()
    if user is None:
        user = MODELS.NguoiDung(email=email, ho_ten=ho_ten.strip(), vai=vai)
        phien.add(user)
        phien.flush()
        AUDIT_LOG.ghi(phien, None, 'them', 'nguoi_dung', user.id, sau=AUDIT_LOG.anh(user, USER_COLUMNS))
        return user, False
    before = AUDIT_LOG.anh(user, USER_COLUMNS)
    user.ho_ten = ho_ten.strip() or user.ho_ten
    user.vai, user.khoa, user.phien_ban = vai, False, user.phien_ban + 1
    phien.flush()
    AUDIT_LOG.ghi(phien, None, 'sua', 'nguoi_dung', user.id, truoc=before, sau=AUDIT_LOG.anh(user, USER_COLUMNS))
    return user, True


def _user_by_email(phien, email):
    user = phien.execute(select(MODELS.NguoiDung).where(MODELS.NguoiDung.email == email.strip().lower()).with_for_update()).scalar()
    if user is None:
        raise SystemExit(f'Không có người dùng {email} — thêm bằng them-nguoi')
    return user


def dat_quyen(phien, email, ma_dia_ban, vai):
    """vai 'xem' / 'sua' → cấp hay đổi; 'bo' → bỏ quyền. → câu báo. Nhật ký như tuyến /quan-tri/nguoi-dung/{id}/quyen."""
    user = _user_by_email(phien, email)
    locality = phien.execute(select(MODELS.DiaBan).where(MODELS.DiaBan.ma == ma_dia_ban)).scalar()
    if locality is None:
        raise SystemExit(f'Không có địa bàn {ma_dia_ban}')
    grant = phien.execute(select(MODELS.QuyenDiaBan).where(MODELS.QuyenDiaBan.nguoi_dung_id == user.id, MODELS.QuyenDiaBan.dia_ban_id == locality.id)
                      .with_for_update()).scalar()
    key = f'{user.id}:{locality.ma}'
    if vai == 'bo':
        if grant is None:
            return f'{user.email} không có quyền ở {locality.ma}'
        AUDIT_LOG.ghi(phien, None, 'bo_quyen', 'quyen_dia_ban', key, truoc={'vai': grant.vai}, dia_ban_id=locality.id)
        phien.delete(grant)
        return f'Đã bỏ quyền của {user.email} ở {locality.ma}'
    if vai not in MODELS.VAI_DIA_BAN:
        raise SystemExit(f'Vai phải là một trong: {", ".join(MODELS.VAI_DIA_BAN)}, bo')
    AUDIT_LOG.ghi(phien, None, 'cap_quyen', 'quyen_dia_ban', key, truoc={'vai': grant.vai} if grant else None, sau={'vai': vai}, dia_ban_id=locality.id)
    if grant is None:
        phien.add(MODELS.QuyenDiaBan(nguoi_dung_id=user.id, dia_ban_id=locality.id, vai=vai))
    else:
        grant.vai = vai
    note = ' (admin vốn làm được mọi địa bàn)' if user.vai == 'admin' else ''
    return f'{user.email}: quyền {vai} ở {locality.ma}{note}'


def khoa_nguoi(phien, email):
    user = _user_by_email(phien, email)
    if user.vai == 'admin' and not user.khoa:
        remaining = phien.scalar(select(func.count()).select_from(MODELS.NguoiDung).where(MODELS.NguoiDung.vai == 'admin', MODELS.NguoiDung.khoa.is_(False)))
        if remaining <= 1:
            raise SystemExit('Đây là admin cuối cùng còn mở — thêm admin khác trước')
    if user.khoa:
        return f'{user.email} đã bị khóa từ trước'
    before = AUDIT_LOG.anh(user, USER_COLUMNS)
    user.khoa, user.phien_ban = True, user.phien_ban + 1
    phien.flush()
    AUDIT_LOG.ghi(phien, None, 'sua', 'nguoi_dung', user.id, truoc=before, sau=AUDIT_LOG.anh(user, USER_COLUMNS))
    return f'Đã khóa {user.email} — mọi phiên bị từ chối từ yêu cầu kế tiếp'


def ds_thiet_bi(phien, email=None, ca_da_thu_hoi=False):
    """[(ThietBi, email)] theo số thiết bị."""
    query = select(MODELS.ThietBi, MODELS.NguoiDung.email).join(MODELS.NguoiDung, MODELS.NguoiDung.id == MODELS.ThietBi.nguoi_dung_id).order_by(MODELS.ThietBi.id)
    if email:
        query = query.where(MODELS.NguoiDung.email == email.strip().lower())
    if not ca_da_thu_hoi:
        query = query.where(MODELS.ThietBi.thu_hoi_luc.is_(None))
    return list(phien.execute(query))


def thu_hoi_thiet_bi(phien, id_):
    device = phien.get(MODELS.ThietBi, id_, with_for_update=True)
    if device is None:
        raise SystemExit(f'Không có thiết bị số {id_}')
    if device.thu_hoi_luc is not None:
        return f'Thiết bị {id_} ({device.ten}) đã thu hồi từ trước'
    device.thu_hoi_luc = func.now()
    AUDIT_LOG.ghi(phien, None, 'thu_hoi', 'thiet_bi', device.id, sau={'ten': device.ten, 'nguoi_dung_id': device.nguoi_dung_id})
    return f'Đã thu hồi thiết bị {id_} ({device.ten}) — mọi phiên của nó hết hiệu lực ngay'


def _config():
    path = str(GOC_DU_AN / 'scripts')
    if path not in sys.path:
        sys.path.insert(0, path)
    import config
    return config


def doc_dia_ban_may(ma, goc=GOC_DU_AN):
    """Địa bàn trên máy → ({ma, ten_tinh, ten_xa, ma_xa}, [{ten, thu_tu, to_ban_do, old_village}]) theo thứ tự của thon.json."""
    cfg = _config()
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    paths = cfg.paths(goc, ma)
    if not Path(paths['VILLAGE_PATH']).parent.is_dir():
        raise SystemExit(f'Không có thư mục địa bàn {Path(paths["VILLAGE_PATH"]).parent}')
    province, commune = cfg.accented_name(ma, root=goc)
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
        AUDIT_LOG.ghi(session, actor, 'them', entity, new.id, sau=AUDIT_LOG.anh(new, columns), dia_ban_id=locality_id)
        SYNC.phat(session, 'them', entity, new.id, locality_id, AUDIT_LOG.anh(new, columns))
        return new, 'them'
    before = AUDIT_LOG.anh(existing, columns)
    # thôn cũ: khác thứ tự khai cũng là khác (dict == dict bỏ qua thứ tự khóa)
    if all(MODELS.giong_ca_thu_tu(before[column], values[column]) if column == 'thon_cu' else before[column] == values[column] for column in columns if column in values):
        return existing, None
    for column, value in values.items():
        setattr(existing, column, value)
    existing.phien_ban, existing.sua_luc = existing.phien_ban + 1, func.now()
    session.flush()
    locality_id = locality_id_of(existing)
    AUDIT_LOG.ghi(session, actor, 'sua', entity, existing.id, truoc=before, sau=AUDIT_LOG.anh(existing, columns), dia_ban_id=locality_id)
    SYNC.phat(session, 'sua', entity, existing.id, locality_id, AUDIT_LOG.anh(existing, columns))
    return existing, 'sua'


def nhap_dia_ban(phien, ma, goc=GOC_DU_AN):
    """→ {'dia_ban': them|sua|None, 'them': [thôn], 'sua': [thôn], 'chi_trong_csdl': [thôn]}."""
    result = ap_dia_ban(phien, *doc_dia_ban_may(ma, goc))
    result.pop('id')
    return result


def ap_dia_ban(phien, gia_tri, ds_thon, ai=None, xoa_thua=False):
    """Ghi địa bàn + thôn (dạng doc_dia_ban_may trả) vào CSDL — dùng chung cho lệnh nhap-dia-ban (đọc file trên máy chủ), tuyến nhận
    dữ liệu máy quản trị đẩy lên (trung_tam/routers/nhap.py) và trang Quản trị trên bản web (routers/quan_tri_dia_ban.py — `ai` là quản
    trị viên đang làm; xoa_thua=True: ds_thon là CẢ bảng thôn, thôn trong CSDL không có trong bảng thì xóa, kq['xoa']). → như
    nhap_dia_ban, thêm 'id'."""
    ma = gia_tri['ma']
    existing = phien.execute(select(MODELS.DiaBan).where(MODELS.DiaBan.ma == ma).with_for_update()).scalar()
    locality, action = _write_record(phien, MODELS.DiaBan, LOCALITY_COLUMNS, gia_tri, existing, 'dia_ban', lambda x: x.id, ai)
    result = {'id': locality.id, 'dia_ban': action, 'them': [], 'sua': [], 'chi_trong_csdl': []}
    existing = {village.ten: village for village in phien.execute(select(MODELS.Thon).where(MODELS.Thon.dia_ban_id == locality.id).with_for_update()).scalars()}
    for village in ds_thon:
        _, action = _write_record(phien, MODELS.Thon, VILLAGE_COLUMNS, {**village, 'dia_ban_id': locality.id}, existing.pop(village['ten'], None), 'thon', lambda row: row.dia_ban_id, ai)
        if action:
            result[action].append(village['ten'])
    if not xoa_thua:
        result['chi_trong_csdl'] = sorted(existing)
        return result
    for village in existing.values():
        before, id_ = AUDIT_LOG.anh(village, VILLAGE_COLUMNS), village.id
        phien.delete(village)
        phien.flush()
        AUDIT_LOG.ghi(phien, ai, 'xoa', 'thon', id_, truoc=before, dia_ban_id=locality.id)
        SYNC.phat(phien, 'xoa', 'thon', id_, locality.id, {'id': id_})
    result['xoa'] = sorted(existing)
    return result


# Khai báo địa bàn sửa được ở HAI nơi: file dia_ban.json / thon.json của máy quản trị (day_len đẩy lên ở đầu mỗi lượt) và máy chủ (trang
# Quản trị của bản web — routers/quan_tri_dia_ban.py; tuyến /dia-ban, /thon của app). 17/11/2026: lượt đẩy không được âm thầm ghi đè phần
# người ta vừa sửa trên máy chủ — tuyến PUT /api/v1/nhap/dia-ban hỏi hai hàm dưới.
DECLARATION_KEYS = {'dia_chi_2_cap': 'Địa chỉ 2 cấp', 'quy_doi_to': 'quy đổi tờ'}      # khóa của cau_hinh sửa được trên máy chủ


def nguoi_sua_khai_bao(phien, db_id):
    """Lần đổi khai báo GẦN NHẤT của địa bàn (nhật ký them / sua / xoa của bảng dia_ban, thon) là do một người làm trên máy chủ →
    (email, lúc). Do máy quản trị đẩy lên (ap_dia_ban không có `ai` — dòng nhật ký không người làm) hoặc chưa đổi lần nào → None."""
    entry = phien.execute(select(MODELS.NhatKy).where(MODELS.NhatKy.dia_ban_id == db_id, MODELS.NhatKy.doi_tuong.in_(('dia_ban', 'thon')),
                                              MODELS.NhatKy.hanh_dong.in_(('them', 'sua', 'xoa'))).order_by(MODELS.NhatKy.id.desc()).limit(1)).scalar()
    if entry is None or entry.nguoi_dung_id is None:
        return None
    user = phien.get(MODELS.NguoiDung, entry.nguoi_dung_id)
    return (user.email if user else ''), entry.luc


def khac_khai_bao(phien, locality, gia_tri, ds_thon):
    """Bản gửi lên (dạng doc_dia_ban_may) khác khai báo đang có của địa bàn `db` ở đâu → [nhãn] — chỉ xét phần sửa được trên máy chủ:
    tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ, danh sách thôn (tên + thứ tự), tờ của thôn, thôn cũ (kể cả thứ tự khai). [] = giống."""
    differences = []
    if (locality.ten_tinh, locality.ten_xa) != (gia_tri['ten_tinh'], gia_tri['ten_xa']):
        differences.append('tên')
    if (locality.ma_xa or None) != (gia_tri.get('ma_xa') or None):
        differences.append('mã xã')
    old, new = locality.cau_hinh or {}, gia_tri.get('cau_hinh') or {}
    differences += [label for field, label in DECLARATION_KEYS.items() if old.get(field) != new.get(field)]
    current = phien.execute(select(MODELS.Thon).where(MODELS.Thon.dia_ban_id == locality.id).order_by(MODELS.Thon.thu_tu, MODELS.Thon.id)).scalars().all()
    sent = sorted(ds_thon, key=lambda village: village.get('thu_tu', 0))
    if [village.ten for village in current] != [village['ten'] for village in sent]:
        differences.append('danh sách thôn')
    by_name = {village['ten']: village for village in sent}
    common = [(village, by_name[village.ten]) for village in current if village.ten in by_name]
    if any(list(current_row.to_ban_do or []) != list(sent_row.get('to_ban_do') or []) for current_row, sent_row in common):
        differences.append('tờ của thôn')
    if any(not MODELS.giong_ca_thu_tu(current_row.old_village, sent_row.get('thon_cu')) for current_row, sent_row in common):
        differences.append('thôn cũ')
    return differences


def nhap_ra_soat(phien, ma, ma_phien, goc=GOC_DU_AN, bang=None, ghi_de=False):
    """→ {tên bảng: số dòng đã nhập}."""
    from trung_tam import ra_soat as REVIEW
    cfg = _config()
    _, review = REVIEW.loi()
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    locality = phien.execute(select(MODELS.DiaBan).where(MODELS.DiaBan.ma == ma)).scalar()
    if locality is None:
        raise SystemExit(f'Địa bàn {ma} chưa có trong CSDL — chạy nhap-dia-ban {ma} trước.')
    folder = cfg.batch_folder(ma_phien, batch_dir=cfg.paths(goc, ma)['BATCH_DIR'])['BATCH']
    tables = cfg.review_tables(folder)
    if bang:
        tables = [path for path in tables if bang in (path.name, cfg.table_key(path.name))]
    if not tables:
        raise SystemExit(f'Không thấy bảng rà soát {bang or "ra_soat*.xlsx"} trong {folder}')
    return {cfg.table_key(path.name): REVIEW.nhap_bang(phien, locality, ma_phien, cfg.table_key(path.name), review.read_review(path, full=True), ghi_de=ghi_de)
            for path in tables}


def nhap_ho_so(phien, ma, ma_phien, goc=GOC_DU_AN, thu_muc_kho=None):
    """→ kết quả của ho_so.nhap_ho_so_phien. thu_muc_kho: thư mục kho tệp (mặc định TRUNG_TAM_KHO_TEP)."""
    from trung_tam import ho_so as RECORDS
    from trung_tam.kho_tep import KhoTep
    cfg = _config()
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    thu_muc_kho = thu_muc_kho or CauHinh.tu_moi_truong().kho_tep
    if not thu_muc_kho:
        raise SystemExit('Chưa đặt thư mục kho tệp — thêm TRUNG_TAM_KHO_TEP=<thư mục> vào biến môi trường hoặc .secrets/trung_tam.env.')
    locality = phien.execute(select(MODELS.DiaBan).where(MODELS.DiaBan.ma == ma)).scalar()
    if locality is None:
        raise SystemExit(f'Địa bàn {ma} chưa có trong CSDL — chạy nhap-dia-ban {ma} trước.')
    folder = cfg.batch_folder(ma_phien, batch_dir=cfg.paths(goc, ma)['BATCH_DIR'])['BATCH']
    if not (folder / 'ho_so').is_dir():
        raise SystemExit(f'Không thấy thư mục hồ sơ {folder / "ho_so"}')
    return RECORDS.nhap_ho_so_phien(phien, KhoTep(thu_muc_kho), locality, ma_phien, folder)


def _locality_in_db(phien, ma):
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    locality = phien.execute(select(MODELS.DiaBan).where(MODELS.DiaBan.ma == ma)).scalar()
    if locality is None:
        raise SystemExit(f'Địa bàn {ma} chưa có trong CSDL — chạy nhap-dia-ban {ma} trước.')
    return locality


def nhap_da_lam(phien, ma, goc=GOC_DU_AN, thu_muc_kho=None):
    """→ (tên file, số dòng đã nhập)."""
    from trung_tam import so_sach as BOOKS
    from trung_tam.kho_tep import KhoTep
    cfg, _, da_lam = BOOKS.loi()
    locality = _locality_in_db(phien, ma)
    paths = cfg.paths(goc, ma)
    try:
        done_list = da_lam.doc(paths['LOCALITY_PATH'], paths['INPUT_EXCEL'])
    except da_lam.DaLamLoi as e:
        raise SystemExit(f'Không đọc được danh sách đã làm của {ma}: {e}') from None
    if done_list is None:
        raise SystemExit(f'Địa bàn {ma} chưa khai danh sách đã làm (dia_ban.json "da_lam") — khai ở trang Quản trị địa bàn trên máy rồi chạy lại.')
    thu_muc_kho = thu_muc_kho or CauHinh.tu_moi_truong().kho_tep
    return done_list.ten, BOOKS.nhap_da_lam(phien, locality, done_list, KhoTep(thu_muc_kho) if thu_muc_kho else None)


def nhap_ban_giao(phien, ma, goc=GOC_DU_AN, ghi_de=False):
    """→ số dòng sổ đã nhập."""
    from trung_tam import so_sach as BOOKS
    cfg, ban_giao, _ = BOOKS.loi()
    locality = _locality_in_db(phien, ma)
    file_path = ban_giao.ledger_path(cfg.paths(goc, ma))
    if not file_path.is_file():
        raise SystemExit(f'Không thấy sổ bàn giao {file_path}')
    try:
        rows = ban_giao.read_entries(file_path)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    return BOOKS.nhap_so(phien, locality, rows, ghi_de=ghi_de)


def nhap_so_theo_doi(phien, ma, goc=GOC_DU_AN, ghi_de=False):
    """→ {sheet: số dòng đã nhập}."""
    from trung_tam import so_sach as BOOKS
    from trung_tam import theo_doi as TRACKING
    cfg, _, _ = BOOKS.loi()
    tracker_io, _ = TRACKING.loi()
    locality = _locality_in_db(phien, ma)
    file_path = Path(cfg.paths(goc, ma)['TRACKING_PATH'])
    if not file_path.is_file():
        raise SystemExit(f'Không thấy sổ theo dõi {file_path}')
    by_tab, missing = {}, []
    try:
        for tab in tracker_io.cac_sheet(file_path):
            by_tab[tab], _ = tracker_io.load(file_path, missing_columns=missing, sheet=tab)
    except (ValueError, KeyError) as e:
        raise SystemExit(str(e.args[0] if e.args else e)) from None
    if missing:
        raise SystemExit(f'Sổ {file_path.name} còn cấu trúc cũ (thiếu cột {", ".join(dict.fromkeys(missing))}) — chạy Bước 2 trên máy một lần để '
                         'chuyển sổ rồi nhập lại.')
    if not by_tab:
        raise SystemExit(f'Sổ {file_path.name} không có sheet thửa nào.')
    return TRACKING.nhap_so(phien, locality, by_tab, ghi_de=ghi_de)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m trung_tam.quan_tri', description='Lệnh quản trị máy chủ trung tâm')
    subparsers = parser.add_subparsers(dest='lenh', required=True)
    add_user_parser = subparsers.add_parser('them-nguoi', help='thêm người dùng (hoặc đổi vai / mở khóa người đã có)')
    add_user_parser.add_argument('--email', required=True, help='Gmail người dùng đăng nhập')
    add_user_parser.add_argument('--ho-ten', default='', help='họ tên hiển thị (để trống thì lấy tên Google lúc đăng nhập đầu)')
    add_user_parser.add_argument('--vai', default='nhan_vien', choices=MODELS.VAI_NGUOI, help='admin hoặc nhan_vien (mặc định)')
    grant_parser = subparsers.add_parser('quyen', help='cấp / đổi / bỏ quyền của một người ở một địa bàn')
    grant_parser.add_argument('--email', required=True, help='Gmail người dùng')
    grant_parser.add_argument('--dia-ban', required=True, help='mã địa bàn, vd bac_ninh/cam_ly')
    grant_parser.add_argument('--vai', required=True, choices=(*MODELS.VAI_DIA_BAN, 'bo'), help='xem, sua, hoặc bo (bỏ quyền)')
    lock_parser = subparsers.add_parser('khoa-nguoi', help='khóa một người (mở lại bằng them-nguoi)')
    lock_parser.add_argument('--email', required=True, help='Gmail người dùng')
    device_parser = subparsers.add_parser('thiet-bi', help='liệt kê thiết bị đã đăng nhập')
    device_parser.add_argument('--email', default='', help='chỉ thiết bị của người này')
    device_parser.add_argument('--ca-da-thu-hoi', action='store_true', help='kể cả thiết bị đã thu hồi')
    revoke_parser = subparsers.add_parser('thu-hoi-thiet-bi', help='thu hồi một thiết bị (mọi phiên của nó hết hiệu lực ngay)')
    revoke_parser.add_argument('id', type=int, help='số thiết bị (cột đầu của lệnh thiet-bi)')
    import_locality_parser = subparsers.add_parser('nhap-dia-ban', help='đưa địa bàn trên máy (thon.json, dia_ban.json) vào CSDL')
    import_locality_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_locality_parser.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_review_parser = subparsers.add_parser('nhap-ra-soat', help='đưa bảng rà soát xlsx của một phiên Bước 4 vào CSDL')
    import_review_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_review_parser.add_argument('phien', help='mã phiên Bước 4 (tên thư mục trong dot/)')
    import_review_parser.add_argument('--bang', default='', help='chỉ nhập bảng tên này (vd ra_soat.xlsx); mặc định mọi ra_soat*.xlsx của phiên')
    import_review_parser.add_argument('--ghi-de', action='store_true', help='bảng đã có trong CSDL: thay bằng file (dòng giống file giữ nguyên)')
    import_review_parser.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_records_parser = subparsers.add_parser('nhap-ho-so', help='đưa hồ sơ (JSON máy đọc + PDF) của một phiên Bước 4 lên máy chủ')
    import_records_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_records_parser.add_argument('phien', help='mã phiên Bước 4 (tên thư mục trong dot/)')
    import_records_parser.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_done_parser = subparsers.add_parser('nhap-da-lam', help='đưa danh sách hồ sơ đã làm (Biểu 1) của địa bàn vào CSDL')
    import_done_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_done_parser.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_handover_parser = subparsers.add_parser('nhap-ban-giao', help='đưa sổ bàn giao báo cáo Bước 5 của địa bàn vào CSDL')
    import_handover_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_handover_parser.add_argument('--ghi-de', action='store_true', help='sổ trong CSDL đã có dòng: thay cả sổ bằng file')
    import_handover_parser.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    import_tracking_parser = subparsers.add_parser('nhap-so-theo-doi', help='đưa sổ theo dõi THEO_DOI_GCN.xlsx của địa bàn vào CSDL')
    import_tracking_parser.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    import_tracking_parser.add_argument('--ghi-de', action='store_true', help='sổ trong CSDL đã có dòng: thay cả sổ bằng file (thửa giống file giữ nguyên)')
    import_tracking_parser.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    args = parser.parse_args(argv)
    engine = tao_engine(CauHinh.tu_moi_truong().db_url)
    with tao_nha_may(engine).begin() as phien:
        if args.lenh.startswith('nhap-'):
            HISTORY.dat(phien, nguon='day_len')
        if args.lenh == 'them-nguoi':
            user, existed = them_nguoi(phien, args.email, args.ho_ten, args.vai)
            print(f'{"Đã cập nhật" if existed else "Đã thêm"} {user.email} (vai {user.vai})')
        elif args.lenh == 'quyen':
            print(dat_quyen(phien, args.email, args.dia_ban, args.vai))
        elif args.lenh == 'khoa-nguoi':
            print(khoa_nguoi(phien, args.email))
        elif args.lenh == 'thiet-bi':
            for device, email in ds_thiet_bi(phien, args.email or None, args.ca_da_thu_hoi):
                format_time = lambda t: t.astimezone().strftime('%d/%m/%Y %H:%M') if t else '—'  # noqa: E731
                print(f'{device.id}\t{email}\t{device.ten}\t{device.loai}\tbản {device.ban_app or "?"}\tdùng cuối {format_time(device.dung_cuoi_luc)}'
                      + (f'\tthu hồi {format_time(device.thu_hoi_luc)}' if device.thu_hoi_luc else ''))
        elif args.lenh == 'thu-hoi-thiet-bi':
            print(thu_hoi_thiet_bi(phien, args.id))
        elif args.lenh == 'nhap-da-lam':
            name, count = nhap_da_lam(phien, args.ma, Path(args.goc))
            print(f'Danh sách đã làm của {args.ma}: đã nhập {count} dòng từ {name}')
        elif args.lenh == 'nhap-ban-giao':
            print(f'Sổ bàn giao của {args.ma}: đã nhập {nhap_ban_giao(phien, args.ma, Path(args.goc), args.ghi_de)} dòng')
        elif args.lenh == 'nhap-so-theo-doi':
            result = nhap_so_theo_doi(phien, args.ma, Path(args.goc), args.ghi_de)
            print(f'Sổ theo dõi của {args.ma}: đã nhập ' + ', '.join(f'{count} dòng sheet {sheet}' for sheet, count in result.items()))
        elif args.lenh == 'nhap-ho-so':
            result = nhap_ho_so(phien, args.ma, args.phien, Path(args.goc))
            print(f'Phiên {args.phien}: hồ sơ thêm {result["them"]}, cập nhật {result["sua"]}, không đổi {result["khong_doi"]}; chép {result["tep_moi"]} '
                  f'tệp mới ({result["byte_moi"] / 1e6:.1f} MB) vào kho tệp')
            for message in result['loi']:
                print(f'  bỏ qua — {message}')
        elif args.lenh == 'nhap-ra-soat':
            for name, count in nhap_ra_soat(phien, args.ma, args.phien, Path(args.goc), args.bang or None, args.ghi_de).items():
                print(f'Phiên {args.phien}, bảng {name}: đã nhập {count} dòng')
        else:
            result = nhap_dia_ban(phien, args.ma, Path(args.goc))
            print(f'Địa bàn {args.ma}: {({"them": "đã thêm", "sua": "đã cập nhật"}).get(result["dia_ban"], "không đổi")}; thôn thêm '
                  f'{len(result["them"])}, sửa {len(result["sua"])}' + (f'; chỉ có trong CSDL (giữ nguyên): {", ".join(result["chi_trong_csdl"])}'
                                                                if result['chi_trong_csdl'] else ''))
    engine.dispose()
    return 0


if __name__ == '__main__':
    sys.exit(main())
