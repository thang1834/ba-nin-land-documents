"""Google Sheet "Danh sách phân loại" của một phiên Bước 1, CÓ PHỦ QUY CHỦ, tự cập nhật (21/11/2026 — người dùng: "có thêm nút để mở cái
danh sách phân loại ra nhé, tôi cần check 1 số thứ"; rồi "cách cập nhật data sheet phân loại, khi quy chủ trên bản đồ thì cũng ghi vào
danh sách phân loại", chọn làm Sheet tự cập nhật).

Danh sách phân loại = dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx trong cây tệp của địa bàn (Bước 1 trên máy chủ ghi vào — trung_tam/
buoc_1.py; Bước 1 chạy trên máy quản trị thì lệnh day_len đẩy file lên). Kho tệp đưa nó lên Drive dưới tên = sha256 nên không có chỗ cố
định để mở. Ở đây máy chủ giữ MỘT Google Sheet cho mỗi (địa bàn, phiên), cùng đường với Sheet Báo cáo ngày / Sổ theo dõi theo thôn
(trung_tam/bao_cao_drive.dong_bo_chung — thư mục `0. Bảng theo dõi` của xã, tên ở ten()), nhận ra bằng thuộc tính
`banin_pl_<sha1(phiên)[:16]>` = id địa bàn (mã phiên có thể có chữ có dấu — khóa thuộc tính chỉ dùng chữ hex).

Nội dung = file Bước 1 PHỦ quy chủ (trung_tam/phan_loai_phu.py, chạy ở tiến trình riêng): Tên chủ / Ghi chú / Thông tin chủ mới nhất của
từng thửa — quy chủ trên bản đồ máy chủ (quy_chu_sua), nhật ký quy chủ của máy quản trị đã đẩy (quy_chu_thua), phần trang Nhập đơn tự điền
— ghép theo từng cột, lúc sửa mới hơn thắng (ban_do.ghep_quy_chu, như trang Bản đồ); quy chủ mang TDP khác TDP của phiên thì bỏ (như
quy_chu.moi_nhat của chế độ máy). Ô có quy chủ chữ đỏ đậm, thêm tab "Quy chủ trên bản đồ". Thửa đã có hồ sơ (sổ theo dõi, sheet THEO
DÕI: đã nộp hồ sơ GCN/GT hoặc đơn ĐKĐĐ — ho_so) tô vàng cả dòng, cột Tên hồ sơ ghi mã hồ sơ. File Bước 1 trong kho tệp KHÔNG bị sửa: chạy lại
Bước 1 thì bản phủ dựng lại từ file mới, quy chủ vẫn giữ (nằm ở CSDL).

Khi nào cập nhật: dấu = sha256 file + quy chủ đang áp + hồ sơ của sổ (dau); dấu đổi mới dựng lại + tải lên (thay nội dung chính Sheet đó, giữ link).
- Luồng nền bat_dau(): mỗi CHU_KY giây, cho phiên Bước 1 mới nhất của từng TDP (bảng phan_loai_thua) CÓ file trong cây tệp — chưa có
  Sheet thì tạo luôn — và các phiên có người bấm Mở trong DA_MO_NGAY ngày qua (bảng phan_loai_da_mo). Lượt đó (luot) chạy được ngoài
  API: timer banin-phan-loai-sheet (trung_tam/lich_nen.py, KT-5) — timer đã bật thì luồng trong API thôi.
- Nút Mở danh sách phân loại (POST /dia-ban/{id}/buoc-1/google-sheet): đồng bộ ngay rồi trả link.
- Nút Tải về của file này ở trang Chạy bước Excel (GET …/tep/tai?phu_quy_chu=true): cùng bản phủ (ban_phu)."""

import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import ban_do as MAP
from trung_tam import bao_cao_drive as DAILY_REPORT_DRIVE
from trung_tam import buoc_2
from trung_tam import mo_hinh as MODELS
from trung_tam import tep_dia_ban as LOCALITY_FILES
from trung_tam import theo_doi as TRACKING

logger = logging.getLogger(__name__)
OVERLAY_VERSION = 2                   # đổi cách phủ (cột, tab, màu) thì tăng: mọi Sheet được dựng lại ở lượt sau
SYNC_INTERVAL_SECONDS = 300                    # giây giữa hai lượt đồng bộ nền
OVERLAY_TIMEOUT_SECONDS = 900              # tiến trình phủ quá lâu (file rất lớn, máy quá tải) → bỏ lượt này
RUST_TIMEOUT_SECONDS = 120             # như trên cho bản Rust (file Cẩm Lý vài giây): quá thì lùi về bản Python
OVERLAY_RUST = '/opt/banin/rust/banin-phu-phan-loai'        # dua_len.py --rust đặt (docs/may-chu-trung-tam.md mục 9)
PROJECT_ROOT = Path(__file__).resolve().parent.parent

OPENED_WITHIN_DAYS = 7
_cache = {}                       # (id địa bàn, phiên) → (dấu, bytes xlsx đã phủ) — bản gần nhất, khỏi phủ lại khi không đổi
_lock = threading.Lock()


def lock_key(batch):
    return 'banin_pl_' + hashlib.sha1(batch.encode('utf-8'), usedforsecurity=False).hexdigest()[:16]  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật


def name_of(locality_name, batch='', tdp=None):
    """Tên Sheet của phiên `dot`; tdp: {phiên Bước 1 mới nhất: TDP} của địa bàn. Một TDP: `Danh sách phân loại — <xã>`; nhiều TDP thêm
    `— <TDP>`; phiên cũ (không còn là phiên mới nhất của TDP nào) thêm `— <phiên>`. muc_luc_drive sửa tên Sheet đang có theo đây."""
    base_name = f'Danh sách phân loại — {locality_name}'
    if not batch:
        return base_name
    if batch not in (tdp or {}):
        return f'{base_name} — {batch}'
    return f'{base_name} — {tdp[batch] or batch}' if len(tdp) > 1 else base_name


def latest_batches(session, locality_id):
    """{phiên Bước 1 mới nhất của một TDP: TDP} của địa bàn."""
    return {p: t for p, t in session.execute(select(MODELS.ParcelClassification.phien, MODELS.ParcelClassification.tdp).where(MODELS.ParcelClassification.dia_ban_id == locality_id)
                                           .distinct()) if p}


def path_of(batch):
    """Đường dẫn danh sách phân loại của phiên trong cây tệp của địa bàn."""
    return buoc_2.source_path(batch)


# ------------------------------------------------------------------------------------------------------------ quy chủ
def batch_tdp(session, locality_id, batch):
    """TDP của phiên Bước 1 trong bảng phan_loai_thua ('' khi phiên không còn ở đó / chưa gắn TDP → không lọc quy chủ theo TDP)."""
    return session.execute(select(MODELS.ParcelClassification.tdp).where(MODELS.ParcelClassification.dia_ban_id == locality_id, MODELS.ParcelClassification.phien == batch)
                         .limit(1)).scalar_one_or_none() or ''


def owner_overrides(session, locality_id, tdp=''):
    """(can, ngoai): quy chủ của địa bàn đang áp — {mã: {cột của COT_QUY_CHU: giá trị, 'Thời điểm': lúc sửa cuối}} cho thửa trong danh
    sách phân loại (lọc theo `tdp` như quy_chu.moi_nhat: quy chủ chưa gắn TDP coi là khớp) và cho thửa ngoài danh sách."""
    _, config, _ = MAP.error()
    uploaded = dict(session.execute(select(MODELS.ParcelOwnerAssignment.ma_to_thua, MODELS.ParcelOwnerAssignment.gia_tri).where(MODELS.ParcelOwnerAssignment.dia_ban_id == locality_id)).all())
    edited = dict(session.execute(select(MODELS.OwnerAssignmentEdit.ma_to_thua, MODELS.OwnerAssignmentEdit.gia_tri).where(MODELS.OwnerAssignmentEdit.dia_ban_id == locality_id)).all())
    k = config.normalize_tdp(tdp) if tdp else ''

    def compact(d):
        return {**{c: str(d[c] or '') for c in MAP.COLUMN_OWNER_ASSIGNMENT if c in d}, 'Thời điểm': str(d.get('Thời điểm') or '')}
    inside = {parcel_code: compact(d) for parcel_code, d in MAP.join_owner_assignment(uploaded, edited).items()
           if not k or not d.get('TDP') or config.normalize_tdp(d['TDP']) == k}
    return inside, {parcel_code: compact(d) for parcel_code, d in MAP.join_owner_assignment(uploaded, edited, outside=True).items()}


def dossier_records(session, locality_id):
    """{mã tờ-thửa: mã hồ sơ} thửa sổ theo dõi (sheet THEO DÕI) đã nộp hồ sơ GCN/GT hoặc đơn ĐKĐĐ (cờ da_nop_gcn / da_nop_don như hai ô
    lọc của trang Sổ theo dõi); mã = "Hồ sơ GCN/GT" và "Đơn ĐKĐĐ" khác rỗng nối "; " ('' khi đã nộp mà sổ không ghi mã)."""
    _, tracker = TRACKING.error()
    results = {}
    for parcel_code, row_values in session.execute(select(MODELS.ParcelTracking.ma_to_thua, MODELS.ParcelTracking.gia_tri).where(
            MODELS.ParcelTracking.dia_ban_id == locality_id, MODELS.ParcelTracking.tab == tracker.TRACKER_SHEET,
            MODELS.ParcelTracking.da_nop_gcn | MODELS.ParcelTracking.da_nop_don)):
        results[parcel_code] = '; '.join(dict.fromkeys(m for m in (str(row_values.get(tracker.DOSSIER_GCN) or '').strip(), str(row_values.get(tracker.DKDD_FORM) or '').strip()) if m))
    return results


def fingerprint(sha256, inside, outside, records=None):
    """Dấu của bản phủ: file Bước 1 + quy chủ đang áp + hồ sơ của sổ + cách phủ."""
    return hashlib.sha256(json.dumps([OVERLAY_VERSION, sha256, inside, outside, records or {}], ensure_ascii=False, sort_keys=True)
                          .encode('utf-8')).hexdigest()


# ------------------------------------------------------------------------------------------------------------ dựng bản phủ
def _overlay(store, sha256, inside, outside, records):
    """bytes xlsx đã phủ — chạy ở tiến trình riêng (không giữ GIL của tiến trình API): nhị phân Rust (PHU_RUST; biến TRUNG_TAM_PHU_RUST trỏ
    chỗ khác, "0" = không dùng) khi có; không có hay lỗi thì trung_tam.phan_loai_phu. Hai bản ra cùng kết quả từng ô."""
    with tempfile.TemporaryDirectory(prefix='banin_pl_') as t:
        qc, out = Path(t) / 'quy_chu.json', Path(t) / 'ra.xlsx'
        qc.write_text(json.dumps({'can': inside, 'ngoai': outside, 'ho_so': records}, ensure_ascii=False), encoding='utf-8')

        def run_overlay(command, timeout):
            return subprocess.run([*command, str(store.open_file(sha256)), str(qc), str(out)], cwd=PROJECT_ROOT, capture_output=True, text=True, encoding='utf-8',
                                  errors='replace', timeout=timeout)
        rust_binary = os.environ.get('TRUNG_TAM_PHU_RUST') or OVERLAY_RUST
        if rust_binary != '0' and os.path.isfile(rust_binary):
            try:
                result = run_overlay([rust_binary], RUST_TIMEOUT_SECONDS)
                if result.returncode == 0 and zipfile.is_zipfile(out):
                    return out.read_bytes()
                logger.warning('Phủ danh sách phân loại bằng Rust hỏng (mã %s), dùng bản Python: %s', result.returncode, (result.stderr or '').strip()[-800:])
            except (OSError, subprocess.SubprocessError) as error:
                logger.warning('Phủ danh sách phân loại bằng Rust hỏng, dùng bản Python: %s', type(error).__name__)
        result = run_overlay([sys.executable, '-X', 'utf8', '-m', 'trung_tam.phan_loai_phu'], OVERLAY_TIMEOUT_SECONDS)
        if result.returncode != 0:
            raise RuntimeError(f'Phủ quy chủ lên danh sách phân loại hỏng: {(result.stderr or "").strip()[-800:]}')
        return out.read_bytes()


def _cached_overlay(store, locality_id, batch, sha256, d, inside, outside, records):
    k = (locality_id, batch)
    with _lock:
        c = _cache.get(k)
    if c and c[0] == d:
        return c[1]
    overlay = _overlay(store, sha256, inside, outside, records)
    with _lock:
        _cache[k] = (d, overlay)
    return overlay


def overlay_copy(store, session, locality, batch, sha256):
    """bytes xlsx danh sách phân loại của phiên đã phủ quy chủ (nút Tải về)."""
    inside, outside = owner_overrides(session, locality.id, batch_tdp(session, locality.id, batch))
    records = dossier_records(session, locality.id)
    return _cached_overlay(store, locality.id, batch, sha256, fingerprint(sha256, inside, outside, records), inside, outside, records)


# ------------------------------------------------------------------------------------------------------------ đồng bộ
def sync(drive, store, session, locality, batch, sha256):
    """Sheet danh sách phân loại phiên `dot` của địa bàn `db` mang đúng file `sha256` (tệp trong kho tệp) phủ quy chủ hiện có → id
    Sheet. Đã đúng thì không dựng, không tải lại."""
    def build():
        inside, outside = owner_overrides(session, locality.id, batch_tdp(session, locality.id, batch))
        records = dossier_records(session, locality.id)
        d = fingerprint(sha256, inside, outside, records)
        return d, lambda: _cached_overlay(store, locality.id, batch, sha256, d, inside, outside, records)
    return DAILY_REPORT_DRIVE.sync_shared(session.get_bind().engine, drive, lock_key(batch), locality.id, locality.ten_xa, name_of(locality.ten_xa, batch, latest_batches(session, locality.id)), build)


def opened(session, locality_id, batch):
    """Ghi nhớ phiên vừa có người bấm Mở — luồng nền giữ Sheet đó theo kịp quy chủ."""
    timestamp = {'luc': func.clock_timestamp()}
    session.execute(pg_insert(MODELS.OpenedClassification).values(dia_ban_id=locality_id, phien=batch, **timestamp)
                  .on_conflict_do_update(index_elements=['dia_ban_id', 'phien'], set_=timestamp))


def batches_to_sync(session):
    """[(id địa bàn, phiên)] luồng nền đồng bộ: phiên Bước 1 mới nhất của từng TDP (phan_loai_thua) + các phiên vừa có người bấm Mở."""
    batches = {(d, p) for d, p in session.execute(select(MODELS.ParcelClassification.dia_ban_id, MODELS.ParcelClassification.phien).distinct()).all() if p}
    batches |= {tuple(result) for result in session.execute(select(MODELS.OpenedClassification.dia_ban_id, MODELS.OpenedClassification.phien).where(
        MODELS.OpenedClassification.luc > func.clock_timestamp() - timedelta(days=OPENED_WITHIN_DAYS)))}
    return sorted(batches)


def run_one_pass(app):
    """Đồng bộ mọi phiên của cac_phien có file trong cây tệp (chưa có Sheet thì tạo). Lỗi của một phiên không chặn phiên sau →
    {(id địa bàn, phiên): id Sheet | None}."""
    if getattr(app.state, 'drive_store', None) is None or getattr(app.state, 'file_store', None) is None:
        return {}
    drive, store = app.state.drive_store(), app.state.file_store
    with app.state.session_factory() as session:
        batches = batches_to_sync(session)
    results = {}
    for locality_id, batch in batches:
        try:
            with app.state.session_factory() as session:
                locality, result = session.get(MODELS.Locality, locality_id), LOCALITY_FILES.one_file(session, locality_id, path_of(batch))
                results[(locality_id, batch)] = sync(drive, store, session, locality, batch, result[1]) if locality is not None and result is not None else None
        except Exception:                       # Drive chậm / token hết hiệu lực / file hỏng: lượt sau thử lại
            logger.warning('Không đưa được danh sách phân loại %s của địa bàn %s lên Google Sheet', batch, locality_id, exc_info=True)
            results[(locality_id, batch)] = None
    return results


def run_rust():
    """BANIN_LENH_RUST có drive-sheet: lượt này do `banin-may-chu kho-drive sheet phan-loai` làm (cùng Sheet, cùng dấu, cùng sheet_nho —
    rust/README.md mục Đồng bộ Sheet) → mã thoát; None (tắt, nhường) → bản Python làm lượt này."""
    from trung_tam import kho_drive as DRIVE_STORE
    return DRIVE_STORE.run_rust(['sheet', 'phan-loai'], command='drive-sheet')


def run_pass(app):
    """Một lượt nền: bản Rust (chay_rust) làm được thì thôi, không thì chay_mot_luot — luồng nền _vong và timer (`python -m
    trung_tam.lich_nen phan-loai-sheet`, KT-5) cùng gọi."""
    if run_rust() != 0:
        run_one_pass(app)


def _loop(app):
    from trung_tam import lich_nen
    while True:
        time.sleep(SYNC_INTERVAL_SECONDS)
        try:
            if app.state.background_lock.is_alone() and not lich_nen.timer_enabled('phan-loai-sheet'):     # timer đã bật: lượt do nó chạy
                run_pass(app)
        except Exception:                       # CSDL mất kết nối…: lượt sau thử lại, luồng không chết
            logger.exception('Danh sách phân loại: lượt đồng bộ Google Sheet hỏng')


def start(app):
    """Bật luồng nền đồng bộ (daemon: tắt theo tiến trình); nhiều tiến trình cùng bật thì chỉ một làm (app.state.background_lock)."""
    threading.Thread(target=_loop, args=(app,), name='phan_loai_sheet', daemon=True).start()
