"""Trang Tiến độ của bản web / app Bá Nin 0.7.0 (17/11/2026, docs/ban-web.md): sáu ô số + các thanh ở đầu trang và bốn tab Quy chủ và
phân loại, Hồ sơ OCR theo thôn, Theo thời gian, Mọi địa bàn. Bản web không có máy chủ giao diện 8501 nên máy chủ trung tâm trả lời — CÙNG
KHUÔN với /api/tien-do/* của 8501 (ui/api/routers/tien_do.py) để trang dùng một cách vẽ.

GET  /api/v1/dia-ban/{id}/tien-do                      quyền xem — địa bàn đang chọn: tiêu đề, ô số, thanh, tab Quy chủ và tab Hồ sơ OCR;
                                                       thêm su_kien_id (sự kiện mới nhất lúc bắt đầu đọc — trang nghe /su-kien từ đó, nạp
                                                       lại khi việc máy thợ xong, báo cáo, bàn giao, Bước 1, quy chủ… của địa bàn này)
GET  /api/v1/dia-ban/{id}/tien-do/theo-thoi-gian?ky=   quyền xem — tab Theo thời gian: sự kiện theo tuần / tháng + mốc chụp hàng ngày
GET  /api/v1/tien-do/tong-quan                         đã đăng nhập — bảng Mọi địa bàn: chỉ địa bàn người này được xem (quản trị viên: tất cả)
POST /api/v1/tien-do/moc                               đã đăng nhập — chụp mốc hôm nay cho mọi địa bàn người này được xem và đã có dữ liệu
                                                       (bản Rust: rust/crates/may_chu/src/tuyen_ghi/tien_do_moc.rs)

Không viết lại quy tắc đếm: dữ liệu đọc từ CSDL được đưa về đúng dạng "đã đọc" của ui/core/tien_do.py rồi tính bằng CHÍNH các hàm của
bản trên máy (dem_dong_so, dong_phan_loai / dem_phan_loai_dong / gop_phan_loai, dien_ocr, theo_thon_tu, theo_to_dia_ban, tong_hop —
việc tiếp theo, sổ bàn giao, tờ 3 cấp của thôn cũ đều theo đó), khuôn trả lời do ui/core/tien_do_hien.py dựng. Nguồn thay cho file:

  thon.json                          bảng thon (thứ tự, to_ban_do, thon_cu); bảng quy đổi tờ: dia_ban.cau_hinh (trung_tam/ban_do.quy_doi)
  dau_vao/ho_so_quet/<thôn>/<Mã>/    bảng ho_so_quet loại gcn: thư mục <Mã>/ (đoạn đầu của `duong`, bỏ tên bắt đầu bằng _) của từng đơn vị,
                                     HỢP với mã hồ sơ đã có ở phiên OCR hồ sơ GCN của đơn vị (bảng ho_so — _scanned_record_counts)
  dot/<phiên>/tong_ket.json, …       bảng phien_ocr (tong_ket, manifest; chưa có tong_ket = đang chạy), số hồ sơ: bảng ho_so
  dot/<phiên>/ra_soat.xlsx           bảng ra_soat_dong, chỉ bảng tên ra_soat.xlsx (như máy — bảng ra_soat_moi_… không tính)
  dot/<phiên>/bao_cao/*.xlsx         bảng bao_cao (giờ xuất = tao_luc; đạt / chưa đạt từ `kiem`) — báo cáo xuất trên máy chủ và báo cáo
                                     đã xuất ở máy quản trị do day_len đẩy lên (PUT /api/v1/nhap/dia-ban/{id}/bao-cao)
  bao_cao_ocr/*.xlsx                 bảng bao_cao, dòng không gắn phiên (phien_ocr_id trống) — báo cáo gom cả xã (hai nguồn như trên)
  tien_do/moc_<ngày>.json            bảng tien_do_moc (mỗi địa bàn mỗi ngày một dòng — ngày theo giờ Việt Nam); mốc đã chụp ở máy quản
                                     trị do day_len đẩy lên (PUT /api/v1/nhap/dia-ban/{id}/tien-do-moc — chỉ thêm ngày máy chủ chưa có)
  ban_giao/so_ban_giao.xlsx          bảng ban_giao (chưa có dòng nào = chưa có sổ: không cột / thanh Bàn giao)
  theo_doi/THEO_DOI_GCN.xlsx         bảng theo_doi_thua (hai tab THEO DÕI / HỒ SƠ OCR)
  dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx + nhật ký quy chủ
                                     bảng phan_loai_thua (mỗi TDP một phiên Bước 1) phủ quy chủ quy_chu_thua + quy_chu_sua
                                     (trung_tam/ban_do.ghep_quy_chu — như trang Bản đồ trên máy chủ)

Khác bản trên máy (ghi ở docs/may-chu-trung-tam.md mục 5t):
- Bảng phan_loai_thua đổi khi quản trị viên đẩy lên (day_len → PUT /api/v1/nhap/dia-ban/{id}/ban-do/phan-loai — thay cả bảng) và khi
  việc Bước 1 Phân loại của máy thợ báo xong (may_tho.ghi_phan_loai_sau_buoc_1 — thay phần của TDP vừa chạy, 17/11/2026).
- phan_loai_thua không có cột giờ chạy: "Xong lúc" của phiên Bước 1 lấy ở nhật ký của hai nguồn ghi bảng (_step1_times — lượt đẩy từ
  17/11/2026 ghi kèm 'thoi_gian' của phan_loai.json; phiên đẩy lên trước đó để trống tới lần đẩy sau; phan_loai.json không có
  'thoi_gian' thì trống, máy lấy giờ sửa file). Bảng cũng không giữ cột Xã 3 cấp / Số tờ bản đồ (3 cấp): tờ 3 cấp của thửa lấy theo
  dòng cùng Mã tờ-thửa của sổ theo dõi (sổ dựng từ chính file Bước 1).
- Hồ sơ quét: máy đếm thư mục trong dau_vao/ho_so_quet/; máy chủ đếm hợp của bảng ho_so_quet và hồ sơ đã OCR (_scanned_record_counts) — hồ sơ
  quét CHƯA OCR ở máy quản trị chỉ có trên máy chủ khi đã đẩy bằng day_len --ho-so-quet / --moi-ho-so-quet.
- Báo cáo Bước 5: máy chủ có cả báo cáo tự xuất lẫn báo cáo máy quản trị đẩy lên nên có thể nhiều hơn máy; báo cáo máy quản trị đã
  xóa sau khi đẩy vẫn còn trên máy chủ.
- Mốc chụp: POST moc chụp các địa bàn NGƯỜI GỌI được xem (máy: mọi địa bàn trong data/); ngày có mốc ở cả hai nơi thì giữ mốc của
  máy chủ.
- Giờ / ngày theo giờ Việt Nam (máy chủ chạy múi giờ khác); không nhớ đệm — mỗi lượt đọc tính lại từ CSDL."""

from datetime import datetime
from pathlib import PurePosixPath

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from trung_tam import ban_do as BDT
from trung_tam import cap_dia_ban, dong_bo
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam.csdl import SESSION
from trung_tam.loi import INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
REVIEW_TABLE_NAME = 'ra_soat.xlsx'
STEP1_COLUMNS = ('Sheet nguồn', 'Tên chủ', 'Thông tin chủ', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)')
# Gợi ý của hai ô số tả thư mục / file trên máy — bản web nói theo máy chủ (các ô còn lại dùng nguyên câu của bản trên máy)
WEB_HINTS = {'Hồ sơ quét': 'Hồ sơ đã đưa lên chờ OCR và hồ sơ đã OCR của phiên thôn',
             'Đã OCR': 'Hồ sơ đã có kết quả Bước 4 của phiên thôn'}


def theo_cap(than, cap_xa):
    """Chữ thôn / "(cả xã)" của thân trang Tiến độ theo cấp của địa bàn (28/11/2026, người dùng: phường có tổ dân phố, "cả phường"):
    xã / chưa biết cấp giữ nguyên; phường → TDP, "(cả phường)"; đặc khu → thôn / TDP, "(cả đặc khu)" (#1677). Chỉ đổi các chữ máy chủ đặt (tên nhóm chưa gán,
    trục Thôn của biểu đồ, thôn "(cả xã)" của sự kiện, gợi ý của ô số) — tên thôn / TDP là dữ liệu, không đụng. Bản Rust nhường Python
    khi địa bàn không phải xã (tuyen/tien_do.rs)."""
    cfg = _core_modules()[0]
    t, t_dau = cfg.village_owner(cap_xa), cfg.first_village_owner(cap_xa)
    if t == 'thôn':
        return than
    doi = {'(chưa gán thôn)': f'(chưa gán {t})', '(cả xã)': f'({cfg.whole_commune_owner(cap_xa)})'}

    def di(v, khoa=None):
        if isinstance(v, dict):
            return {k: di(x, k) for k, x in v.items()}
        if isinstance(v, list):
            return [di(x) for x in v]
        if isinstance(v, str):
            if khoa == 'truc_nhom' and v == 'Thôn':
                return t_dau
            if khoa == 'goi_y':
                return v.replace('phiên thôn', f'phiên {t}').replace(' thôn đã có báo cáo', f' {t} đã có báo cáo')
            return doi.get(v, v)
        return v
    return di(than)


def _core_modules():
    """→ (config, core.tien_do, core.tien_do_hien, ban_giao) — mã dùng chung với giao diện trên máy (RS.loi nạp sys.path ui/ + scripts/)."""
    RS.error()
    import ban_giao
    import config
    from core import tien_do, tien_do_hien
    return config, tien_do, tien_do_hien, ban_giao


def _as_vietnam_time(moment):
    """Mốc giờ của CSDL (có múi) → giờ Việt Nam không múi, như giờ máy trong các file của bản trên máy."""
    return moment.astimezone(SS.VN_TIME).replace(tzinfo=None) if moment else None


# ------------------------------------------------------------------------------------------------------------ đọc CSDL
def _tracking_ledger(session, locality_id, TD, parcels):
    """Sổ theo dõi của địa bàn như TD.tracker_counts (thua nhận {Mã tờ-thửa: …}); chưa có dòng nào → None."""
    n, luc = session.execute(select(func.count(), func.max(M.ParcelTracking.sua_luc)).where(M.ParcelTracking.dia_ban_id == locality_id)).one()
    if not n:
        return None
    cot = [c for c in TD.TRACKER_COLUMNS if c != 'Mã tờ-thửa']
    dong = session.execute(select(M.ParcelTracking.tab, M.ParcelTracking.ma_to_thua, *(M.ParcelTracking.gia_tri[c].astext for c in cot))
                      .where(M.ParcelTracking.dia_ban_id == locality_id, M.ParcelTracking.tab.in_(TD.TRACKER_SHEETS)).order_by(M.ParcelTracking.thu_tu)).all()
    dong.sort(key=lambda r: TD.TRACKER_SHEETS.index(r[0]))            # sheet THEO DÕI trước, HỒ SƠ OCR sau — như thứ tự đọc file
    return TD.tracker_row_counts(((r[0], {'Mã tờ-thửa': r[1], **{c: v.strip() for c, v in zip(cot, r[2:]) if v}}) for r in dong), parcels, _as_vietnam_time(luc))


def _step1_times(session, locality_id, TD):
    """{mã phiên Bước 1: lúc chạy xong, giờ Việt Nam không múi} — bảng phan_loai_thua không có cột giờ nên lấy ở nhật ký của hai nguồn
    ghi bảng: lượt đẩy gần nhất của máy quản trị có ghi 'luc' {phiên: 'thoi_gian' của phan_loai.json} (routers/nhap.ban_do_phan_loai,
    17/11/2026 — lượt đẩy trước đó không ghi: cột Xong lúc trống tới lần đẩy sau) và việc Bước 1 của máy thợ báo xong (dòng tho_buoc_1,
    lúc ghi = lúc xong). Phiên có ở cả hai → lúc muộn hơn. Một lượt đọc các dòng nhật ký 'ban_do' của địa bàn (vài dòng mỗi lượt đẩy /
    mỗi lần chạy Bước 1)."""
    day, tho = {}, {}
    for hanh_dong, sau, luc in session.execute(
            select(M.AuditLog.hanh_dong, M.AuditLog.sau, M.AuditLog.luc)
            .where(M.AuditLog.dia_ban_id == locality_id, M.AuditLog.doi_tuong == 'ban_do', M.AuditLog.hanh_dong.in_(('day_len', 'tho_buoc_1')))
            .order_by(M.AuditLog.id)):
        sau = sau or {}
        if hanh_dong == 'tho_buoc_1':
            if p := (sau.get('phan_loai') or {}).get('phien'):
                tho[p] = _as_vietnam_time(luc)
        elif isinstance(sau.get('luc'), dict):             # dòng day_len của bộ / tờ không có khóa này
            day = sau['luc']
    out = {p: g for p, s in day.items() if (g := TD._time(s))}
    for p, luc in tho.items():
        out[p] = max(out.get(p) or luc, luc)
    return out


def _classification(session, locality_id, TD, sessions, ledger_parcels, step1_parcels):
    """Kết quả Bước 1 của địa bàn (bảng phan_loai_thua, mỗi TDP một phiên) phủ quy chủ → như TD.locality_classification; mỗi phiên Bước 1 thêm
    vào `phien` ({mã phiên: phiên dạng TD.list_sessions}), `thua` nhận {Mã tờ-thửa: …}. Số thửa / có chủ / cần quy chủ của phiên đếm từ chính
    các dòng (máy đọc phan_loai.json của phiên — máy chủ không có); lúc chạy theo _step1_times."""
    luc = _step1_times(session, locality_id, TD)
    moi = BDT.join_owner_assignment(dict(session.execute(select(M.ParcelOwnerAssignment.ma_to_thua, M.ParcelOwnerAssignment.gia_tri).where(M.ParcelOwnerAssignment.dia_ban_id == locality_id)).all()),
                           dict(session.execute(select(M.OwnerAssignmentEdit.ma_to_thua, M.OwnerAssignmentEdit.gia_tri).where(M.OwnerAssignmentEdit.dia_ban_id == locality_id)).all()))
    theo_phien = {}
    for tdp, ma_phien, ma, sheet, ten_chu, tt_chu, xa3, to3 in session.execute(
            select(M.ParcelClassification.tdp, M.ParcelClassification.phien, M.ParcelClassification.ma_to_thua, *(M.ParcelClassification.gia_tri[c].astext for c in STEP1_COLUMNS))
            .where(M.ParcelClassification.dia_ban_id == locality_id).order_by(M.ParcelClassification.thu_tu_tdp, M.ParcelClassification.id)):
        d = TD.classification_row(ma, ten_chu, tt_chu, xa3, to3, moi)
        if not d[3] and (s := ledger_parcels.get(d[0])):               # tờ 3 cấp: bảng không giữ → theo dòng cùng mã của sổ theo dõi
            d = (d[0], d[1], s['xa3'], s['to3'])
        theo_phien.setdefault((tdp, ma_phien), {}).setdefault(sheet or '', []).append(d)
    cac_ds = []
    for (tdp, ma_phien), theo_sheet in theo_phien.items():
        ds = TD.classification_row_counts(theo_sheet, step1_parcels)
        cac_ds.append(ds)
        so_thua, co_chu = sum(r['so_thua'] for r in ds), sum(r['co_chu'] for r in ds)
        p = sessions.setdefault(ma_phien, TD.empty_session(ma_phien))
        p.update(loai='phan_loai', don_vi=tdp,
                 phan_loai={'luc': luc.get(ma_phien), 'so_thua': so_thua, 'co_chu': co_chu, 'can_quy_chu': so_thua - co_chu})
    return TD.merge_classification(cac_ds)


def _reports_by_session(session, locality_id):
    """Báo cáo Bước 5 đã xuất của địa bàn → {id phiên OCR: [báo cáo dạng TD._reports, theo giờ xuất]}; khóa None = báo cáo gom cả xã
    (không gắn phiên — như thư mục bao_cao_ocr/ trên máy)."""
    out = {}
    for pid, ten, kiem, luc in session.execute(select(M.Report.phien_ocr_id, M.Report.ten, M.Report.kiem, M.Report.tao_luc)
                                          .where(M.Report.dia_ban_id == locality_id).order_by(M.Report.tao_luc, M.Report.id)):
        kc = (kiem or {}).get('kiem_cong_thuc')
        out.setdefault(pid, []).append({'file': PurePosixPath(ten), 'luc': _as_vietnam_time(luc), 'dong': (kiem or {}).get('dong'),
                                        'dat': kc.get('dat') if isinstance(kc, dict) else None, 'chua_kiem': (kiem or {}).get('chua_kiem')})
    return out


def _ocr_sessions(session, locality_id, TD, sessions, reports):
    """Mọi phiên OCR của địa bàn (bảng phien_ocr + ho_so + ra_soat_dong; reports = _reports_by_session) vào `sessions`, dạng TD.list_sessions.
    → {id phiên OCR: phiên đó trong `phien`}."""
    ds = session.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == locality_id).order_by(M.OcrSession.id)).scalars().all()  # ORDER BY id: thứ tự thôn xác định, trùng bản Rust
    ids = [po.id for po in ds]
    if not ids:
        return {}
    so_ho_so = dict(session.execute(select(M.Dossier.phien_ocr_id, func.count()).where(M.Dossier.phien_ocr_id.in_(ids)).group_by(M.Dossier.phien_ocr_id)).all())
    cua_bang = (M.ReviewRow.phien_ocr_id.in_(ids), M.ReviewRow.bang == REVIEW_TABLE_NAME)
    ra_soat, ra_soat_luc, da_kiem = {}, {}, {}
    for pid, tt, n, luc in session.execute(select(M.ReviewRow.phien_ocr_id, M.ReviewRow.trang_thai, func.count(), func.max(M.ReviewRow.sua_luc))
                                      .where(*cua_bang).group_by(M.ReviewRow.phien_ocr_id, M.ReviewRow.trang_thai)):
        dem = ra_soat.setdefault(pid, {TD.CHECKED: 0, TD.UNCHECKED: 0, TD.EXCLUDED: 0, 'dong': 0})
        dem[tt] += n
        dem['dong'] += n
        ra_soat_luc[pid] = max(ra_soat_luc.get(pid) or luc, luc)
    for pid, ma in session.execute(select(M.ReviewRow.phien_ocr_id, M.ReviewRow.ma_ho_so).where(*cua_bang, M.ReviewRow.trang_thai == TD.CHECKED)
                              .distinct()):
        da_kiem.setdefault(pid, set()).add(ma)
    cua = {}
    for po in ds:
        p = cua[po.id] = sessions.setdefault(po.ma, TD.empty_session(po.ma))
        TD.fill_ocr_session(p, po.tong_ket or {}, po.manifest or {}, po.tong_ket is not None, lambda: so_ho_so.get(po.id, 0), _as_vietnam_time(po.tao_luc))
        p.update(ra_soat=ra_soat.get(po.id), ra_soat_luc=_as_vietnam_time(ra_soat_luc.get(po.id)), ma_da_kiem=da_kiem.get(po.id, set()),
                 bao_cao=reports.get(po.id, []))
    return cua


def _scanned_record_counts(session, locality_id, config, ocr_sessions):
    """{đơn vị: số hồ sơ quét} thay TD.source_record_counts. Hồ sơ quét của một đơn vị = HỢP của (thư mục <Mã>/ của đơn vị trong bảng ho_so_quet
    loại gcn — bỏ đơn vị / thư mục _…, file rời không tính, như máy) và (mã hồ sơ đã có ở phiên OCR hồ sơ GCN của đơn vị đó — bảng
    ho_so; ocr_sessions = kết quả _ocr_sessions; phiên đơn ĐKĐĐ không tính), so theo config.dossier_code_key. Máy quản trị OCR tại chỗ rồi chỉ
    đẩy phiên thì bảng ho_so_quet trống mà hồ sơ đã OCR vẫn là hồ sơ quét (17/11/2026); số này không nhỏ hơn số Đã OCR của đơn vị."""
    ten, ma, da_ocr = {}, {}, {}
    for don_vi, duong in session.execute(select(M.ScannedDossier.don_vi, M.ScannedDossier.duong).where(M.ScannedDossier.dia_ban_id == locality_id, M.ScannedDossier.loai == 'gcn').order_by(M.ScannedDossier.id)):
        dau, _, con = duong.partition('/')
        if con and not dau.startswith('_') and not don_vi.startswith('_'):
            k = config.normalize_tdp(don_vi)
            ten.setdefault(k, don_vi)
            ma.setdefault(k, set()).add(config.dossier_code_key(dau))
    khoa_phien = {}
    for pid, p in ocr_sessions.items():
        if p['loai'] == 'ocr':
            k = khoa_phien[pid] = config.normalize_tdp(p['don_vi'])
            ten.setdefault(k, p['don_vi'])
            ma.setdefault(k, set())
            da_ocr[k] = da_ocr.get(k, 0) + p['ho_so']
    if khoa_phien:
        for pid, m in session.execute(select(M.Dossier.phien_ocr_id, M.Dossier.ma).where(M.Dossier.phien_ocr_id.in_(list(khoa_phien)))):
            ma[khoa_phien[pid]].add(config.dossier_code_key(m))
    return {ten[k]: max(len(s), da_ocr.get(k, 0)) for k, s in ma.items()}


def tinh(gd, db):
    """Số liệu tiến độ của một địa bàn từ CSDL → cùng kết quả với core/tien_do.compute_progress() của bản trên máy."""
    cfg, TD, _, ban_giao = _core_modules()
    thon = gd.execute(select(M.Hamlet).where(M.Hamlet.dia_ban_id == db.id).order_by(M.Hamlet.thu_tu, M.Hamlet.id)).scalars().all()
    ds_thon = [t.ten for t in thon]
    to_thon = {t.ten: ds for t in thon if (ds := list(dict.fromkeys(cfg.normalize_sheet(x) for x in t.to_ban_do or [] if cfg.normalize_sheet(x))))}
    sessions, thua_so, thua_b1 = {}, {}, {}
    so = _tracking_ledger(gd, db.id, TD, thua_so)
    chi_tiet = _classification(gd, db.id, TD, sessions, thua_so, thua_b1)
    bao_cao = _reports_by_session(gd, db.id)
    nguon = _scanned_record_counts(gd, db.id, cfg, _ocr_sessions(gd, db.id, TD, sessions, bao_cao))
    ds_phien = sorted(sessions.values(), key=lambda p: p['ma'].casefold())
    so_bg = SS.read_ledger(gd, db.id)
    so_bg = ban_giao.latest_by_record([SS.ledger_row(b) for b in so_bg]) if so_bg else None
    theo_to = TD.locality_by_sheet(thua_b1, thua_so, to_thon, ds_thon, {t.ten: t.thon_cu for t in thon if t.thon_cu}, BDT.convert(db))
    return TD.assemble_progress(db.ma, f'{db.ten_tinh} › {db.ten_xa}', ds_phien, TD.hamlet_rows_from(ds_thon, nguon, ds_phien, so_bg),
                       so, bao_cao.get(None, []), chi_tiet, theo_to, so_bg)


# ------------------------------------------------------------------------------------------------------------ tuyến
@router.get('/dia-ban/{id_}/tien-do')
def dia_ban(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    db = session.get(M.Locality, id_)
    if db is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'xem')
    su_kien_id = dong_bo.latest_event_id(session)    # đọc TRƯỚC khi tính: thay đổi xen giữa vẫn tới trang qua luồng sự kiện
    body = _core_modules()[2].locality_body(tinh(session, db), db.ma)
    for o in body.get('o_so', ()):
        o['goi_y'] = WEB_HINTS.get(o['nhan'], o['goi_y'])
    return {**theo_cap(body, cap_dia_ban.commune_level(db)), 'su_kien_id': su_kien_id}


@router.get('/dia-ban/{id_}/tien-do/theo-thoi-gian')
def theo_thoi_gian(id_: int, ky: str = Query('tuan'), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Tab Theo thời gian — như GET /api/tien-do/theo-thoi-gian của 8501: sự kiện có mốc giờ (lần chạy Bước 4 trong tong_ket của phiên,
    giờ xuất báo cáo Bước 5 — báo cáo gom ghi thôn "(cả xã)") gom theo tuần / tháng tới hôm nay (giờ Việt Nam), rồi mốc chụp hàng ngày
    của bảng tien_do_moc. Không ghi gì."""
    db = session.get(M.Locality, id_)
    if db is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'xem')
    _, TD, hien, _ = _core_modules()
    if ky not in TD.PERIOD_LABELS:
        raise ApiError(422, INVALID_DATA, 'Kỳ phải là tuan hoặc thang.', truong='ky')
    moc = [tuple(r) for r in session.execute(select(M.ProgressMilestone.ngay, M.ProgressMilestone.du_lieu).where(M.ProgressMilestone.dia_ban_id == id_)
                                           .order_by(M.ProgressMilestone.ngay))]
    out = hien.by_period(tinh(session, db), ky, len(moc), _now_vietnam().date())
    hien.add_snapshots(out, moc, ky)
    return theo_cap(out, cap_dia_ban.commune_level(db))


def _now_vietnam():
    """Giờ Việt Nam lúc này, không múi — ngày của mốc chụp và điểm cuối trục kỳ không theo múi giờ của máy chủ."""
    return datetime.now(SS.VN_TIME).replace(tzinfo=None)


def _visible_localities(session, user):
    """Địa bàn người này được xem (quản trị viên: tất cả), theo mã."""
    cau = select(M.Locality).where(M.Locality.cat_luc.is_(None)).order_by(M.Locality.ma)        # địa bàn đã cất: không hiện
    if not user.is_admin:
        cau = cau.where(M.Locality.id.in_(select(M.LocalityPermission.dia_ban_id).where(M.LocalityPermission.nguoi_dung_id == user.user.id)))
    return session.execute(cau).scalars().all()


@router.get('/tien-do/tong-quan')
def tong_quan(user: CurrentUser = SIGN_IN, session: Session = SESSION):
    hien = _core_modules()[2]
    return {'dong': [hien.locality_row(tinh(session, db)) for db in _visible_localities(session, user)], 'loi': []}


@router.post('/tien-do/moc')
def chup_moc(user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Chụp mốc hôm nay (ngày theo giờ Việt Nam) — như POST /api/tien-do/moc của 8501: trang gọi một lần mỗi ngày mỗi phiên trình duyệt,
    cho MỌI địa bàn người gọi được xem và đã có dữ liệu (địa bàn trống không có dòng). Cùng ngày ghi đè — giữ bản mới nhất trong ngày;
    hai người cùng mở trang thì dòng sau đè dòng trước. Số chụp là số ai xem được địa bàn cũng thấy nên quyền xem là đủ; mốc không
    phải dữ liệu người dùng sửa — không ghi nhật ký, không phát sự kiện."""
    TD = _core_modules()[1]
    luc, da_chup = _now_vietnam(), []
    for db in _visible_localities(session, user):
        kq = tinh(session, db)
        if not kq['co_du_lieu']:
            continue
        nd = TD.snapshot_content(kq, luc)
        session.execute(pg_insert(M.ProgressMilestone).values(dia_ban_id=db.id, ngay=luc.date(), du_lieu=nd)
                      .on_conflict_do_update(index_elements=['dia_ban_id', 'ngay'], set_={'du_lieu': nd, 'sua_luc': func.now()}))
        da_chup.append(db.ma)
    return {'da_chup': da_chup}
