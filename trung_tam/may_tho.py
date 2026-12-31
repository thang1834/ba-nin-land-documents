"""Phần máy chủ của chế độ MÁY THỢ (GĐ5): máy Windows quản trị (GPU, MicroStation, RapidOCR, khóa 9router) nhận việc nặng từ hàng đợi
(trung_tam/viec.py) qua API, chạy nguyên script cũ trên một vùng tạm, rồi trả kết quả lên. Tiến trình thợ: trung_tam/tho.py.

- KHÓA THỢ: quản trị viên cấp cho một máy một chuỗi phiên gắn với thiết bị loại `tho` (bảng thiet_bi), hạn xac_thuc.HAN_KHOA_THO tính
  từ lần dùng cuối — thu hồi bằng nút thu hồi thiết bị như mọi thiết bị. Thiết bị `tho` chỉ gọi được các tuyến của máy thợ
  (xac_thuc.TUYEN_CUA_THO), không làm được việc khác của quản trị viên dù khóa thuộc tài khoản quản trị; tải tệp kho chỉ được tệp của gói
  việc nó đang giữ (ghi_tep_goi / tep_cua_viec_dang_giu).
- Việc `ocr` (Bước 4): quản trị viên (từ 18/11/2026 — gọi 9router, xem mục "OCR qua 9router" dưới) xếp việc cho một đơn vị (thôn); máy thợ tải GÓI VÙNG TẠM (dung_goi_ocr) — cây data/
  của địa bàn mà Bước 4 đọc, dựng từ CSDL như Bước 5 trên máy chủ (bo_chay.dung_dia_ban …) + danh sách PDF cần kéo từ kho tệp — chạy
  scripts/4_ocr_processor.py KHÔNG ĐỔI, đẩy hồ sơ (JSON + PDF) qua các tuyến /nhap, rồi gửi phần khác nhau của bảng rà soát và thư mục
  nguồn để máy chủ áp (ap_ket_qua_ocr) trong cùng giao dịch với báo xong.
- Áp bảng rà soát kiểu ba chiều theo ô (như theo_doi.ap_tu_file của Bước 5): ô Bước 4 đổi chỉ ghi khi ô đó trên máy chủ vẫn còn giá trị
  lúc dựng gói — người rà soát sửa đúng ô ấy trong lúc OCR chạy thì giữ của họ. Dòng mới nối cuối bảng; dòng đã có thì thôi.
- NHIỀU MÁY THỢ CÙNG OCR MỘT PHIÊN (xep_ocr so_may > 1): hồ sơ của đơn vị chia thành lô (chia_lo — hồ sơ chưa OCR chia đều), mỗi lô một
  việc `ocr` khóa 'ocr:<mã phiên>#<lô>' mà gói vùng tạm chỉ chứa nguồn của lô đó. Các lô chạy song song chỉ cùng ghi manifest / tong_ket
  của phiên: gói cất bản lúc dựng vào kho tệp (ghi_goc_lo), lúc báo xong máy chủ gộp ba chiều (gop_ba_chieu) với bản đang có — máy thợ
  không đổi gì. Bảng rà soát, hồ sơ, thư mục nguồn của các lô không chạm nhau (ID dòng '<Mã>#n', hồ sơ, đường dẫn nguồn khác lô)."""

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import bo_chay as STEP_RUNNER
from trung_tam import csdl as DB
from trung_tam import dong_bo as SYNC
from trung_tam import ho_so_quet as SCAN_RECORDS
from trung_tam import lich_su as HISTORY
from trung_tam import mo_hinh as MODELS
from trung_tam import nhat_ky as AUDIT_LOG
from trung_tam import ra_soat as REVIEW
from trung_tam import so_sach as BOOKS
from trung_tam import viec as JOBS
from trung_tam import xac_thuc as AUTH
from trung_tam.loi import INVALID_DATA, ApiError

KIND_OCR = 'ocr'
LEASE_SECONDS_WORKER = 300                 # máy thợ gia hạn mỗi phút, thuê 5 phút: máy chết thì việc về hàng đợi sau tối đa 5 phút
FILE_WORKER = '_tho.json'              # trong gói vùng tạm: thứ máy thợ cần biết (mã phiên, tệp cần kéo, bảng / nguồn lúc dựng)
SOURCE_DIRS = {'gcn': 'INPUT_DOSSIER', 'ddk': 'INPUT_SIGNED_FORMS'}
logger = logging.getLogger('trung_tam.may_tho')


# ------------------------------------------------------------------------------------------------------------ khóa thợ
def grant_worker_lock(session, user, name):
    """Quản trị viên `ai` cấp khóa cho một máy thợ → (chuỗi khóa, ThietBi). Chuỗi chỉ trả MỘT lần; CSDL giữ sha256 như phiên đăng nhập."""
    tb = MODELS.Device(nguoi_dung_id=user.user.id, ten=name, loai='tho')
    session.add(tb)
    session.flush()
    text_value = secrets.token_urlsafe(32)
    session.add(MODELS.LoginSession(thiet_bi_id=tb.id, bam=AUTH.hash_token(text_value), het_han_luc=func.now() + AUTH.WORKER_KEY_EXPIRY))
    session.flush()
    session.refresh(tb)
    AUDIT_LOG.write(session, user, 'cap_khoa_tho', 'thiet_bi', tb.id, after={'ten': name, 'loai': 'tho'})
    return text_value, tb


def worker_machines(session):
    """Máy thợ còn hiệu lực: id, tên, lần dùng cuối, việc đang giữ."""
    running = {}
    for v in session.execute(select(MODELS.Job).where(MODELS.Job.trang_thai == 'dang_lam')).scalars():
        running.setdefault(v.thiet_bi_nhan_id, []).append({'id': v.id, 'loai': v.loai, 'tien_do': v.tien_do, 'thong_bao': v.thong_bao})
    return [{'id': tb.id, 'ten': tb.ten, 'nguoi_dung_id': tb.nguoi_dung_id, 'tao_luc': tb.tao_luc.isoformat(),
             'dung_cuoi_luc': tb.dung_cuoi_luc.isoformat(), 'viec': running.get(tb.id, [])}
            for tb in session.execute(select(MODELS.Device).where(MODELS.Device.loai == 'tho', MODELS.Device.thu_hoi_luc.is_(None))
                                    .order_by(MODELS.Device.id)).scalars()]


DELETE_JOB_FILES_SQL = """DELETE FROM viec_tep WHERE ctid = ANY (ARRAY(
    SELECT ctid FROM viec_tep
     WHERE viec_id = :v OR viec_id IN (SELECT id FROM viec WHERE trang_thai <> 'dang_lam')
     ORDER BY viec_id, sha256 FOR UPDATE SKIP LOCKED))"""


def write_package_file(session, job_id, all_sha):
    """Gói vùng tạm của việc `viec_id` vừa phát với các tệp `cac_sha` (tep[].sha256 của _tho.json): thay danh sách tệp của việc (bảng
    viec_tep), dọn luôn danh sách của các việc đã thôi `dang_lam` — bảng chỉ giữ việc đang làm. Nơi gọi commit.
    Hai máy phát gói cùng lúc cùng dọn dòng của việc cũ: khóa dòng theo thứ tự cố định (viec_id, sha256) và bỏ dòng đang bị lượt kia giữ
    (SKIP LOCKED — lượt kia đang xóa chính nó) thay vì xóa thẳng theo thứ tự quét bảng, không kẹt chéo (40P01). Thêm cũng theo thứ tự
    sha256, trùng thì thôi (hai lượt phát gói của cùng việc)."""
    session.execute(text(DELETE_JOB_FILES_SQL), {'v': job_id})
    if all_sha:
        session.execute(pg_insert(MODELS.JobFile).on_conflict_do_nothing(), [{'viec_id': job_id, 'sha256': s} for s in sorted(set(all_sha))])


MESSAGE_FILE_NO_OF_JOB = 'Khóa máy thợ chỉ tải được tệp của việc máy này đang giữ.'     # 403 (cửa Rust tep/kho.rs viết cùng câu)


def held_job_file(session, device_id, sha256):
    """Tệp `sha256` có trong gói của một việc máy thợ này ĐANG GIỮ (đang làm, chưa hết hạn thuê) không (GET /tho/tep/{sha256})."""
    return session.execute(select(MODELS.JobFile.viec_id).join(MODELS.Job, MODELS.Job.id == MODELS.JobFile.viec_id)
                         .where(MODELS.JobFile.sha256 == sha256, MODELS.Job.thiet_bi_nhan_id == device_id, MODELS.Job.trang_thai == 'dang_lam',
                                MODELS.Job.han_thue > func.now()).limit(1)).first() is not None


# ------------------------------------------------------------------------------------------------------------ OCR qua 9router: chỉ quản trị viên
# Người dùng chốt 18/11/2026 ("chạy ocr thì giao tiếp với 9router ở máy (chỉ admin thôi)"): việc gọi model OCR qua 9router — Bước 4 (`ocr`,
# trừ Chỉ tạo lại bảng rà soát) và Đọc mã khi bật Đối chiếu bằng model OCR (`doi_ten_doc` llm) — chỉ quản trị viên xếp, và chạy ở MÁY THỢ
# CỦA CHÍNH quản trị viên đó (thiết bị `tho` của tài khoản họ): tham_so.may_tho = id máy (trang gửi tên máy đang mở app — lệnh `name_machine`
# của app — khớp tên máy thợ báo lên), không thì tham_so.may_tho_cua = id người (máy thợ nào của họ cũng được, viec.nhan lọc). Máy thợ
# báo tên máy + tình trạng 9router của nó (kiem_ket_noi) khi hỏi việc (luu_trang_thai); máy chủ không bao giờ tự gọi 9router.
ONLY_ADMIN_LLM = 'chi_quan_tri_llm'       # 403
NOT_YET_HAS_WORKER_MACHINE = 'chua_co_may_tho'         # 409 — không có máy thợ phù hợp đang chạy
CAP_WORKERS = 16                           # trần "Hồ sơ xử lý song song" một lần chạy Bước 4 (máy thợ kẹp lại lần nữa)
MINUTE_ACTIVITY = 10                         # máy thợ hỏi việc mỗi 10 giây; lần dùng cuối ghi tối đa 5 phút một lần (xac_thuc.CHAM_DUNG_CUOI)
START_WORKER_COMMAND = 'python -X utf8 -m trung_tam.tho cai-tu-chay --may-chu <địa chỉ máy chủ>'
START_WORKER_MESSAGE = (f'mở PowerShell ở thư mục dự án trên máy này, chạy {START_WORKER_COMMAND} (lần đầu chạy dang-ky trước — '
                   'docs/may-chu-trung-tam.md mục Máy thợ)')


def build_llm(kind, participate_number):
    """Việc này có gọi model OCR qua 9router không: Bước 4 thật (có đơn vị / thôn, không phải Chỉ tạo lại bảng rà soát), Đọc mã có
    Đối chiếu bằng model OCR."""
    ts = participate_number or {}
    if kind == KIND_OCR:
        return not ts.get('chi_tao_ra_soat') and bool(ts.get('don_vi') or ts.get('thon'))
    return kind == KIND_RENAME_READ and bool(ts.get('llm'))


def check_llm_permission(user, message='Chạy OCR (gọi model OCR qua 9router) chỉ quản trị viên xếp được — nhờ quản trị viên chạy.'):
    if not user.is_admin:
        raise ApiError(403, ONLY_ADMIN_LLM, message)


def _device_name(tb):
    """Các tên máy (chữ thường) một máy thợ mang: tên máy nó báo (hostname, COMPUTERNAME) + tên mặc định lúc dang-ky "Máy thợ <tên máy>"."""
    status = tb.thong_tin or {}
    name = {str(x).strip().casefold() for x in (status.get('ten_may'), status.get('ten_may_nb')) if x}
    if tb.ten.startswith('Máy thợ '):
        name.add(tb.ten[len('Máy thợ '):].strip().casefold())
    return name - {''}


# Có máy thợ còn hiệu lực, hỏi việc trong PHUT_HOAT_DONG phút, báo nhận loại việc :loai (thong_tin.loai — PUT /tho/thong-tin). Cửa Rust:
# nhap_don_phien.rs SQL_CO_MAY_THO (cùng câu). PR #975 (doc_phieu) có câu riêng cho doc_phieu — gộp hai chỗ khi gộp.
HAS_WORKER_SQL = text("SELECT EXISTS (SELECT 1 FROM thiet_bi WHERE loai = 'tho' AND thu_hoi_luc IS NULL "
                      "AND dung_cuoi_luc >= clock_timestamp() - make_interval(mins => :phut) "
                      "AND jsonb_typeof(thong_tin->'loai') = 'array' AND thong_tin->'loai' ? :loai)")


def has_worker_machine_receive(session, kind):
    """Có máy thợ đang chạy (chưa thu hồi, hỏi việc trong PHUT_HOAT_DONG phút) báo nhận việc `loai` không."""
    return bool(session.execute(HAS_WORKER_SQL, {'phut': MINUTE_ACTIVITY, 'loai': kind}).scalar())


def _is_active(tb, now=None):
    now = now or datetime.now(tb.dung_cuoi_luc.tzinfo)
    return tb.dung_cuoi_luc >= now - timedelta(minutes=MINUTE_ACTIVITY)


def worker_out(tb, machine_name=''):
    status = tb.thong_tin or {}
    llm = status.get('llm') if isinstance(status.get('llm'), dict) else None
    return {'id': tb.id, 'ten': tb.ten, 'ten_may': status.get('ten_may') or '', 'hoat_dong': _is_active(tb),
            'dung_cuoi_luc': tb.dung_cuoi_luc.isoformat(), 'may_nay': bool(machine_name) and machine_name.strip().casefold() in _device_name(tb),
            'llm': {'ok': bool(llm.get('ok')), 'ly_do': str(llm.get('ly_do') or '')[:300]} if llm else None}


def worker_machine_of(session, user_id):
    """Máy thợ còn hiệu lực của một người (thiết bị `tho` chưa thu hồi), máy dùng gần nhất trước → [ThietBi]."""
    return session.execute(select(MODELS.Device).where(MODELS.Device.loai == 'tho', MODELS.Device.thu_hoi_luc.is_(None),
                                                 MODELS.Device.nguoi_dung_id == user_id)
                         .order_by(MODELS.Device.dung_cuoi_luc.desc(), MODELS.Device.id.desc())).scalars().all()


def same_machine_worker(session, machine_name):
    """Máy thợ còn hiệu lực (của bất kỳ ai — chỉ quản trị viên cấp được khóa thợ) mang tên máy `ten_may`, dùng gần nhất trước."""
    k = machine_name.strip().casefold()
    return [tb for tb in session.execute(select(MODELS.Device).where(MODELS.Device.loai == 'tho', MODELS.Device.thu_hoi_luc.is_(None))
                                       .order_by(MODELS.Device.dung_cuoi_luc.desc(), MODELS.Device.id.desc())).scalars()
            if k in _device_name(tb)]


def choose_worker_machine(session, user_id, machine_name='', shared_machine=False):
    """Máy thợ của người `nguoi_id` cho việc gọi 9router → (ThietBi | None, câu khi None). ten_may (tên máy đang mở app): máy thợ cùng
    tên máy; không có: máy thợ đang chạy dùng gần nhất. Máy thợ không hỏi việc quá PHUT_HOAT_DONG phút coi như chưa chạy.
    cung_may (Bước 4, 19/11/2026): người đó không có máy thợ đang chạy trên máy đang mở app thì nhận cả máy thợ cùng tên máy của quản
    trị viên khác — máy chính chạy máy thợ bằng một Gmail quản trị, mở app bằng Gmail quản trị khác; vẫn là 9router của chính máy đó.
    Đổi tên trên thư mục bất kỳ không dùng cờ này: máy thợ chỉ nhận việc đó khi chính chủ nó xếp (tho.thu_muc_viec)."""
    all_items = worker_machine_of(session, user_id)
    machine_name = (machine_name or '').strip()
    if machine_name:
        shared = [tb for tb in all_items if machine_name.casefold() in _device_name(tb)]
        if shared_machine and not any(_is_active(tb) for tb in shared):
            shared += [tb for tb in same_machine_worker(session, machine_name) if tb.nguoi_dung_id != user_id]
        for tb in shared:
            if _is_active(tb):
                return tb, ''
        if shared:
            return None, (f'Máy thợ trên máy này ({machine_name}) không hỏi việc hơn {MINUTE_ACTIVITY} phút — bật lại: {START_WORKER_MESSAGE}.')
        if not shared_machine and any(_is_active(tb) for tb in same_machine_worker(session, machine_name)):
            # 19/11/2026: máy thợ trên máy này chạy bằng Gmail quản trị khác — Đổi tên trên thư mục của máy chỉ chạy bằng máy thợ của
            # chính người xếp (máy thợ tự kiểm người xếp), nên nói rõ thay vì "chưa chạy máy thợ"
            return None, (f'Máy thợ trên máy này ({machine_name}) đăng ký bằng Gmail khác — việc này chỉ chạy bằng máy thợ của chính bạn: trên máy '
                          f'này chạy python -X utf8 -m trung_tam.tho dang-ky --may-chu <địa chỉ máy chủ> (lấy Gmail đang đăng nhập app) rồi '
                          f'{START_WORKER_COMMAND} để máy thợ chạy bằng khóa mới.')
        return None, f'Máy này ({machine_name}) chưa chạy máy thợ — {START_WORKER_MESSAGE}.'
    for tb in all_items:
        if _is_active(tb):
            return tb, ''
    return None, f'Bạn chưa có máy thợ nào đang chạy — {START_WORKER_MESSAGE}.'


def worker_machine_mismatch(session, user, machine_name='', case_group=False):
    """Tham số nhắm máy thợ cho việc gọi 9router của quản trị viên `ai` → {'may_tho': id} (máy thợ cùng tên máy đang mở app) hoặc
    {'may_tho_cua': id người} (máy thợ nào của họ cũng được — không có tên máy, hoặc ca_nhom: chia lô cho nhiều máy). Không có máy
    thợ phù hợp đang chạy → 409 chua_co_may_tho."""
    tb, message = choose_worker_machine(session, user.user.id, '' if case_group else machine_name, shared_machine=True)
    if tb is None:
        raise ApiError(409, NOT_YET_HAS_WORKER_MACHINE, message)
    return {'may_tho': tb.id} if (machine_name or '').strip() and not case_group else {'may_tho_cua': user.user.id}


def worker_machine_status(session, user, machine_name='', shared_machine=False):
    """GET /may-tho/cua-toi: trang Chạy bước OCR / Đổi tên (quản trị viên) hiện máy thợ sẽ nhận việc gọi 9router và tình trạng 9router
    nó báo. Người không phải quản trị viên: chỉ {'quan_tri': False} (trang ẩn nút chạy OCR). cung_may: như chon_may_tho (trang OCR)."""
    if not user.is_admin:
        return {'quan_tri': False, 'may': [], 'dich': None, 'cau': ''}
    tb, message = choose_worker_machine(session, user.user.id, machine_name, shared_machine=shared_machine)
    return {'quan_tri': True, 'may': [worker_out(x, machine_name) for x in worker_machine_of(session, user.user.id)],
            'dich': worker_out(tb, machine_name) if tb is not None else None, 'cau': message}


def save_status(session, user, machine):
    """Máy thợ hỏi việc kèm tên máy + tình trạng 9router của nó → thiet_bi.thong_tin (chỉ ghi khi đổi)."""
    tb = session.get(MODELS.Device, user.device.id)
    old = tb.thong_tin or {}
    new = {**old, **{k: machine[k] for k in ('ten_may', 'ten_may_nb') if machine.get(k)}}
    if isinstance(machine.get('llm'), dict):
        new['llm'] = {'ok': bool(machine['llm'].get('ok')), 'ly_do': str(machine['llm'].get('ly_do') or '')[:300]}
    if new != old:
        tb.thong_tin = new
        session.flush()


# ------------------------------------------------------------------------------------------------------------ xếp việc OCR
def ocr_session_code(form_position, kind):
    cfg, _, _ = BOOKS.error()
    return (cfg.dkdd_session_of if kind == 'ddk' else cfg.ocr_session_of)(form_position)


def open_ocr_job(session, locality_id, session_code):
    """Việc OCR đang mở của một phiên: việc cả phiên (khóa 'ocr:<mã>') và các lô ('ocr:<mã>#<lô>') → [Viec], cũ trước."""
    k = f'ocr:{session_code}'
    return session.execute(select(MODELS.Job).where(MODELS.Job.dia_ban_id == locality_id, MODELS.Job.trang_thai.in_(JOBS.OPEN),
                                              (MODELS.Job.khoa_trung == k) | MODELS.Job.khoa_trung.startswith(k + '#', autoescape=True))
                         .order_by(MODELS.Job.id)).scalars().all()


def group_lock(path):
    """Hồ sơ mà một file nguồn thuộc về, để chia lô: thư mục cấp một ('<Mã>/…'), không thì mã trong tên file (`HS1 - GCN.pdf` cùng nhóm
    với thư mục `HS1/`); file rời không đọc được mã → '' (gom một lô — Bước 4 ghép ảnh rời theo cả thư mục)."""
    cfg, _, _ = BOOKS.error()
    from ocr import ingest
    if '/' in path:
        return cfg.dossier_code_key(path.split('/', 1)[0])
    ma, _, _, reason = ingest.parse_name(path)
    return cfg.dossier_code_key(ma) if ma and not reason else ''


def split_batch(all_path, da_ocr, so_lo):
    """Chia hồ sơ của nguồn thành tối đa `so_lo` lô → [[khóa nhóm]]: hồ sơ chưa OCR (khóa không có trong da_ocr) chia đều trước —
    số lô không quá số hồ sơ chưa OCR —, hồ sơ đã OCR rải tiếp cho đủ (Bước 4 chỉ so PDF rồi bỏ qua, nhưng vẫn phải thấy để biết PDF đổi).
    File rời không mã (khóa '') vào lô đầu."""
    group = sorted({group_lock(d) for d in all_path})
    new = [k for k in group if k and k not in da_ocr]
    n = max(1, min(so_lo, len(new)))
    batch = [[] for _ in range(n)]
    if '' in group:
        batch[0].append('')
    for i, k in enumerate(new + [k for k in group if k and k in da_ocr]):
        batch[i % n].append(k)
    return batch


def _already_ocred(session, locality_id):
    """Hàm như config.ocr_done_dossier(chi_ma=…) cho bảng hồ sơ của máy chủ: [mã] → {dossier_code_key: [{'phien', 'folder', 'json', 'pdf'}]}
    theo tên phiên — hồ sơ đã có kết quả (bản ghi ho_so) ở mọi phiên OCR của địa bàn; 'pdf' {tên: (số byte, None)} theo ho_so_tep."""
    cfg, _, _ = BOOKS.error()

    def done_rows(all_code):
        needed = {cfg.dossier_code_key(m) for m in all_code}
        records = [(i, ma, ph) for i, ma, ph in session.execute(
            select(MODELS.Dossier.id, MODELS.Dossier.ma, MODELS.OcrSession.ma).join(MODELS.OcrSession, MODELS.OcrSession.id == MODELS.Dossier.phien_ocr_id)
            .where(MODELS.OcrSession.dia_ban_id == locality_id)) if cfg.dossier_code_key(ma) in needed]
        pdf = {}
        if records:
            for i, name, present in session.execute(select(MODELS.DossierFile.ho_so_id, MODELS.DossierFile.ten, MODELS.FileRecord.co).join(MODELS.FileRecord, MODELS.FileRecord.id == MODELS.DossierFile.tep_id)
                                            .where(MODELS.DossierFile.ho_so_id.in_([i for i, _, _ in records]))):
                if name.lower().endswith('.pdf'):
                    pdf.setdefault(i, {})[name] = (present, None)
        out = {}
        for i, ma, ph in sorted(records, key=lambda x: (x[2], x[1])):
            out.setdefault(cfg.dossier_code_key(ma), []).append({'phien': ph, 'thu_muc': ma, 'json': [f'{ma}.json'], 'pdf': pdf.get(i, {})})
        return out
    return done_rows


def _has_result(session, ocr_session):
    """Phiên đã có kết quả OCR trên máy chủ (hồ sơ hay tổng kết) — như Ép chạy lại hiện được trên máy (paths.list_batches()[…]['ocr'])."""
    return ocr_session is not None and (ocr_session.tong_ket is not None or session.execute(select(MODELS.Dossier.id).where(MODELS.Dossier.phien_ocr_id == ocr_session.id).limit(1)).first()
                               is not None)


def ocr_status(session, locality, form_position, kind='gcn', overwrite=False, plan_case_already_work=False, ocr_again=(), attached_work=False):
    """Bước 4 của một đơn vị trên máy chủ, như /api/luong-ocr/ho-so-don-vi (gcn) và /don-dkdd (ddk) của giao diện trên máy, tính trên
    hồ sơ quét của máy chủ (bảng ho_so_quet) + hồ sơ đã OCR (bảng ho_so) bằng cùng lõi config.unit_status_from_file /
    dkdd_status_from_file và core.commands.unit_summary / tom_tat_ddk. → gcn: {loai, don_vi, phien, co_ho_so, co_the_ep, da_lam {co,
    ten, canh_bao}, ma_ocr_lai, ma_pdf_moi, o_so, cau}; ddk: {loai, don_vi, phien, co_ho_so, co_the_ep, ma_xa, so_roi, roi (≤ 5),
    folder, o_so, cau}. Không có ước thời gian (số hồ sơ song song do máy thợ chọn). kem_lam (gcn, dùng nội bộ — xep_ocr): thêm 'lam'
    [mã hồ sơ lần này OCR] (ô Chờ OCR)."""
    cfg, _, _ = BOOKS.error()
    from core import commands
    if cfg.unit_error(form_position):
        raise ApiError(422, INVALID_DATA, cfg.unit_error(form_position), truong='don_vi')
    form_position = cfg.unit_name(form_position)
    files = list(SCAN_RECORDS.read(session, locality.id, kind, form_position))
    session_code = ocr_session_code(form_position, kind)
    ocr_session = session.execute(select(MODELS.OcrSession).where(MODELS.OcrSession.dia_ban_id == locality.id, MODELS.OcrSession.ma == session_code)).scalar()
    done_rows = _already_ocred(session, locality.id)
    out = {'loai': kind, 'don_vi': form_position, 'phien': session_code}
    if kind == 'ddk':
        folder = f'dau_vao/bieu_mau_da_ky/{form_position}'
        status = cfg.dkdd_status_from_file(form_position, folder, locality.ma_xa or '', files, done_rows)
        has_force = bool(status['da_ocr']) or _has_result(session, ocr_session)
        out.update(co_ho_so=bool(status['ho_so']), co_the_ep=has_force, ma_xa=status['ma_xa'], so_roi=len(status['roi']), roi=status['roi'][:5], thu_muc=folder)
        if status['ho_so']:
            out.update(commands.ddk_summary(status, overwrite and has_force))
        return out
    status = cfg.unit_status_from_file(form_position, session_code, None, files, done_rows, lambda: (ocr_session.tong_ket if ocr_session is not None else None) or {})
    data, ng = BOOKS.read_done(session, locality.id)
    has_force = bool(status['da_ocr']) or _has_result(session, ocr_session)
    out.update(co_ho_so=bool(status['ho_so']), co_the_ep=has_force, da_lam={'co': data is not None, 'ten': ng.ten if ng else '', 'canh_bao': ''})
    if status['ho_so']:
        summary = commands.unit_summary(status, session_code, overwrite and has_force, None if plan_case_already_work else data, ocr_again)
        out.update(ma_ocr_lai=summary['ma_ocr_lai'], ma_pdf_moi=summary['ma_pdf_moi'], o_so=summary['o_so'], cau=summary['cau'] + '.')
        if attached_work:
            out['lam'] = summary['lam']
    return out


def queue_ocr(session, user, locality, form_position, kind='gcn', overwrite=False, ocr_again=(), plan_case_already_work=False, number_machine=1, machine_name='', workers=None,
            sort=True):
    """Xếp việc Bước 4 cho một đơn vị → [Viec] (một việc; so_may > 1: chia lô cho nhiều máy thợ, mỗi lô một việc). Đơn vị chưa có hồ sơ
    quét nào trên máy chủ → 422; phiên đang có việc OCR (cả phiên hay một lô) → 409 da_co. ocr_lai: chỉ hồ sơ OCR lại được
    (tinh_trang_ocr 'ma_ocr_lai' — đã OCR ở chính phiên của đơn vị), mã khác → 422; ghi tên đúng như trong nguồn. Bước 4 gọi model OCR qua
    9router: chỉ quản trị viên (403), việc nhắm máy thợ của chính họ (nham_may_tho — ten_may: máy đang mở app; chia lô: các máy thợ của họ),
    không có máy thợ phù hợp đang chạy → 409 chua_co_may_tho. workers: số hồ sơ song song của lần chạy (--workers, None = máy thợ tự đặt);
    sap_xep=False: --khong-sap-xep (không tự xếp file rời vào <Mã>/)."""
    check_llm_permission(user)
    cfg, _, _ = BOOKS.error()
    if cfg.unit_error(form_position):
        raise ApiError(422, INVALID_DATA, cfg.unit_error(form_position), truong='don_vi')
    form_position = cfg.unit_name(form_position)
    if overwrite and ocr_again:
        raise ApiError(422, INVALID_DATA, 'Chọn một trong hai: Ép chạy lại cả đơn vị hoặc OCR lại vài hồ sơ.', truong='ocr_lai')
    if ocr_again and kind != 'gcn':
        raise ApiError(422, INVALID_DATA, 'OCR lại hồ sơ chọn chỉ dùng cho hồ sơ GCN.', truong='ocr_lai')
    if number_machine > 1 and (overwrite or ocr_again):
        raise ApiError(422, INVALID_DATA, 'Chia cho nhiều máy thợ chỉ dùng khi OCR hồ sơ mới — bỏ Ép chạy lại / OCR lại hồ sơ chọn.',
                     truong='so_may')
    source = SCAN_RECORDS.read(session, locality.id, kind, form_position)
    if not source:
        raise ApiError(422, 'chua_co_ho_so_quet', f'Đơn vị "{form_position}" chưa có hồ sơ quét nào trên máy chủ — đưa hồ sơ lên trước.')
    if ocr_again:
        ok_count = {cfg.dossier_code_key(m): m for m in ocr_status(session, locality, form_position).get('ma_ocr_lai') or ()}
        wrong = [m for m in ocr_again if cfg.dossier_code_key(m) not in ok_count]
        if wrong:
            raise ApiError(422, INVALID_DATA, f'Không OCR lại được {", ".join(wrong[:5])} — chỉ hồ sơ đã OCR ở phiên của đơn vị (tải lại trang rồi '
                         'chọn lại).', truong='ocr_lai')
        ocr_again = list(dict.fromkeys(ok_count[cfg.dossier_code_key(m)] for m in ocr_again))
    new_group = None
    if kind == 'gcn' and not overwrite and not ocr_again and number_machine <= 1:
        # OCR hồ sơ mới trên một máy: gói vùng tạm chỉ chứa nguồn của hồ sơ lần này OCR (ô Chờ OCR — chưa OCR / chưa OCR xong, trừ Biểu 1)
        # + file rời không mã, như một lô (19/11/2026: 16 hồ sơ mới Trung Tâm mà máy thợ kéo 2032 tệp). Hồ sơ đã OCR không kéo: Bước 4
        # vốn bỏ qua chúng; manifest giữ mục cũ, total_result cộng dồn. Không có hồ sơ nào cần OCR (chỉ bù bảng) → giữ cả thư mục.
        work = ocr_status(session, locality, form_position, plan_case_already_work=plan_case_already_work, attached_work=True).get('lam') or []
        if work:
            new_group = sorted({cfg.dossier_code_key(m) for m in work} | ({''} if any(group_lock(d) == '' for d in source) else set()))
    session_code = ocr_session_code(form_position, kind)
    session.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ocr:{locality.id}:{session_code}'})
    if open_jobs := open_ocr_job(session, locality.id, session_code):
        raise ApiError(409, JOBS.ALREADY_EXISTS, 'Phiên này đang có việc OCR chờ hoặc đang chạy — chờ xong (hoặc hủy) rồi xếp lại.', hien_tai=JOBS.job_out(open_jobs[0]))
    ocr_session = session.execute(select(MODELS.OcrSession).where(MODELS.OcrSession.dia_ban_id == locality.id, MODELS.OcrSession.ma == session_code)).scalar()
    participate_number = {'don_vi': form_position, 'loai': kind, 'ma_phien': session_code, 'ghi_de': bool(overwrite), 'ocr_lai': list(ocr_again or ()),
               'ke_ca_da_lam': bool(plan_case_already_work), **({'workers': max(1, min(int(workers), CAP_WORKERS))} if workers else {}),
               **({} if sort else {'sap_xep': False})}
    participate_number.update(worker_machine_mismatch(session, user, machine_name, case_group=number_machine > 1))
    batch = [None]
    if number_machine > 1:
        da_ocr = {cfg.dossier_code_key(m) for m in session.execute(
            select(MODELS.Dossier.ma).join(MODELS.OcrSession, MODELS.OcrSession.id == MODELS.Dossier.phien_ocr_id).where(MODELS.OcrSession.dia_ban_id == locality.id)).scalars()}
        batch = split_batch(source, da_ocr, number_machine)
    if len(batch) == 1:
        if new_group is not None:
            participate_number['nhom'] = new_group
        return [JOBS.create(session, user.user.id, locality.id, KIND_OCR, participate_number, ocr_session.id if ocr_session else None, f'ocr:{session_code}')]
    if ocr_session is None:                                    # tạo phiên trước: các lô báo xong cùng lúc không tranh nhau tạo
        from trung_tam import ho_so as HS
        ocr_session = HS.get_ocr_session(session, locality.id, session_code)
    return [JOBS.create(session, user.user.id, locality.id, KIND_OCR, {**participate_number, 'lo': i, 'so_lo': len(batch), 'nhom': group}, ocr_session.id,
                  f'ocr:{session_code}#{i}') for i, group in enumerate(batch, 1)]


def queue_recreate(session, user, locality, session_code):
    """Chế độ *Chỉ tạo lại bảng rà soát* (Bước 4 --chi-tao-ra-soat, không OCR): việc `ocr` của máy thợ dựng bảng rà soát mới từ kết quả
    đã có của một phiên trên máy chủ — gói vùng tạm có JSON hồ sơ + bảng đang có, bảng mới mang tên ra_soat_moi_<giờ>.xlsx (phiên đã có
    ra_soat.xlsx) và được nối vào phiên như một bảng mới; bảng cũ để nguyên. Phiên không có hồ sơ đã OCR → 422; phiên đang có việc OCR →
    409 da_co. → Viec."""
    cfg, _, _ = BOOKS.error()
    session_code = cfg.nfc(session_code or '').strip()
    ocr_session = session.execute(select(MODELS.OcrSession).where(MODELS.OcrSession.dia_ban_id == locality.id, MODELS.OcrSession.ma == session_code)).scalar()
    if ocr_session is None or session.execute(select(MODELS.Dossier.id).where(MODELS.Dossier.phien_ocr_id == ocr_session.id).limit(1)).first() is None:
        raise ApiError(422, INVALID_DATA, f'Phiên "{session_code}" chưa có hồ sơ đã OCR trên máy chủ — không có gì để dựng lại bảng.', truong='phien')
    if ocr_session.manifest is None:
        raise ApiError(422, INVALID_DATA, f'Phiên "{session_code}" thiếu manifest trên máy chủ — không dựng lại bảng được.', truong='phien')
    session.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ocr:{locality.id}:{session_code}'})
    if open_jobs := open_ocr_job(session, locality.id, session_code):
        raise ApiError(409, JOBS.ALREADY_EXISTS, 'Phiên này đang có việc OCR chờ hoặc đang chạy — chờ xong (hoặc hủy) rồi xếp lại.', hien_tai=JOBS.job_out(open_jobs[0]))
    kind = 'ddk' if session_code.startswith(cfg.DKDD_SESSION_PREFIX) else 'gcn'
    participate_number = {'chi_tao_ra_soat': True, 'don_vi': str((ocr_session.manifest or {}).get('don_vi') or ''), 'loai': kind, 'ma_phien': session_code,
               'ghi_de': False, 'ocr_lai': [], 'ke_ca_da_lam': False}
    return JOBS.create(session, user.user.id, locality.id, KIND_OCR, participate_number, ocr_session.id, f'ocr:{session_code}')


FORCING_RERUN = 'dang_ep_chay_lai'     # 423 — phiên có việc OCR Ép chạy lại đang chờ / đang chạy


def force_rerun_open(session, ocr_session):
    """Việc OCR *Ép chạy lại* (ghi_de) đang chờ / đang chạy trên phiên `po`, hoặc None. Đây là trường hợp DUY NHẤT phải chặn rà soát
    trong lúc có việc chạy: lúc máy thợ báo xong, mọi bảng của phiên bị đổi tên thành `…_cu_<giờ>.xlsx` (cat_bang_cu) và bảng mới được
    dựng lại từ đầu — phần vừa rà soát sẽ nằm lại ở bảng cũ, bảng chia ra sẽ gộp nhầm vào dòng vừa OCR lại. OCR thường (thêm hồ sơ mới,
    OCR lại vài hồ sơ) áp kết quả theo từng ô (ap_bang), Bước 5 và ghi sổ nền chỉ đọc một bản chụp: không cần chặn."""
    return session.execute(select(MODELS.Job).where(MODELS.Job.dia_ban_id == ocr_session.dia_ban_id, MODELS.Job.loai == KIND_OCR, MODELS.Job.khoa_trung == f'ocr:{ocr_session.ma}',
                                              MODELS.Job.trang_thai.in_(JOBS.OPEN), MODELS.Job.tham_so['ghi_de'].astext == 'true')
                         .order_by(MODELS.Job.id.desc()).limit(1)).scalar()


def force_rerun_message(v):
    """Câu cho người rà soát khi phiên đang có việc Ép chạy lại `v`."""
    first = 'Máy thợ đang OCR lại toàn bộ phiên này (Ép chạy lại)' if v.trang_thai == 'dang_lam' else         'Phiên này đang chờ máy thợ OCR lại toàn bộ (Ép chạy lại)'
    return first + ' — xong thì bảng hiện tại được cất thành bảng cũ và có bảng mới. Chờ OCR xong rồi làm trên bảng mới, hoặc hủy việc OCR đó.'


def block_when_forcing_rerun(session, ocr_session, table=''):
    """Lệnh ghi vào bảng rà soát (lưu / thêm / xóa dòng, chia, ghi kết quả gộp): phiên đang có việc Ép chạy lại → 423. Bảng đã cất
    (`…_cu_…`) không bị thay nữa nên không chặn."""
    if '_cu_' in (table or ''):
        return
    v = force_rerun_open(session, ocr_session)
    if v is not None:
        raise ApiError(423, FORCING_RERUN, force_rerun_message(v), viec=JOBS.job_out(v))


def normalize_ocr_job(session, v):
    """Việc `ocr` do phần Tiếp nhận / Nhập đơn xếp (GĐ6–7: tham_so {nguon, loai_ho_so, thon, ho_so: [{id, ma, tep: [{ten, sha256}]}]} —
    tệp đi kèm việc thay vì nằm sẵn trong bảng nguồn) → ghi các tệp đó vào hồ sơ quét của thôn (<Mã>/<tên>, như máy quản trị chép vào
    dau_vao/ho_so_quet/<thôn>/<Mã>/) rồi đưa tham_so về dạng của xep_ocr. Việc đã đúng dạng thì không làm gì. → True khi đã đổi."""
    ts = dict(v.tham_so or {})
    if ts.get('don_vi') or not ts.get('thon'):
        return False
    cfg, _, _ = BOOKS.error()
    kind = 'ddk' if ts.get('loai_ho_so') == 'ddk' else 'gcn'
    form_position = cfg.unit_name(ts['thon'])
    present = dict(session.execute(select(MODELS.FileRecord.sha256, MODELS.FileRecord.co).where(MODELS.FileRecord.sha256.in_(
        [t['sha256'] for h in ts.get('ho_so') or () for t in h.get('tep') or ()] or ['']))).all())
    all_file = [(f'{h["ma"]}/{t["ten"]}', t['sha256'], present.get(t['sha256'], 0)) for h in ts.get('ho_so') or () for t in h.get('tep') or ()]
    result = SCAN_RECORDS.write(session, v.dia_ban_id, kind, form_position, all_file, v.nguoi_tao_id)
    session_code = ocr_session_code(form_position, kind)
    ocr_session = session.execute(select(MODELS.OcrSession).where(MODELS.OcrSession.dia_ban_id == v.dia_ban_id, MODELS.OcrSession.ma == session_code)).scalar()
    v.tham_so = {**ts, 'don_vi': form_position, 'loai': kind, 'ma_phien': session_code, 'ghi_de': False, 'ocr_lai': [], 'ke_ca_da_lam': False}
    if ocr_session is not None and v.phien_ocr_id is None:
        v.phien_ocr_id = ocr_session.id
    if result['them'] or result['thay']:
        SYNC.emit(session, 'sua', 'ho_so_quet', v.dia_ban_id, v.dia_ban_id, {'loai': kind, 'don_vi': form_position, **result})
    session.flush()
    return True


# ------------------------------------------------------------------------------------------------------------ gói vùng tạm Bước 4
def _candidate_code(path):
    """Các mã hồ sơ một file nguồn có thể mang (tên thư mục, mã trong tên file) → tập khóa so (config.dossier_code_key)."""
    cfg, _, _ = BOOKS.error()
    from ocr import ingest
    *parent, name = path.split('/')
    candidate = set(parent)
    ma, _, _, reason = ingest.parse_name(name)
    if ma and not reason:
        candidate.add(ma)
    return {cfg.dossier_code_key(x) for x in candidate if x}


def build_ocr_package(session, v, root):
    """Dựng vùng tạm của việc OCR `v` dưới `goc` (cây data/ như máy quản trị) — chỉ JSON / xlsx; PDF máy thợ kéo theo danh sách → nội
    dung _tho.json: {tham_so (đã chuẩn hóa), ma_phien, don_vi, loai, thu_muc_nguon (tương đối goc), nguon {đường dẫn: sha256}, tep [{duong, sha256, co}],
    bang [tên bảng]}. Đồng thời ghi _tho.json vào goc."""
    cfg, _, _ = BOOKS.error()
    from ocr import ingest
    ts = v.tham_so or {}
    locality = session.get(MODELS.Locality, v.dia_ban_id)
    kind, form_position, session_code = ts.get('loai') or 'gcn', ts['don_vi'], ts['ma_phien']
    root = Path(root)
    dd = STEP_RUNNER.build_locality(session, root, locality)
    # Chỉ tạo lại bảng rà soát (xep_tao_lai): không cần hồ sơ quét — chỉ JSON hồ sơ + bảng của phiên
    source = {} if ts.get('chi_tao_ra_soat') else SCAN_RECORDS.read(session, locality.id, kind, form_position)
    if isinstance(ts.get('nhom'), list):              # một lô (chia nhiều máy thợ) / OCR hồ sơ mới (xep_ocr): chỉ nguồn của các hồ sơ đó
        group = set(ts['nhom'])
        source = {d: x for d, x in source.items() if group_lock(d) in group}
    source_dir = Path(dd[SOURCE_DIRS[kind]]) / form_position
    source_dir.mkdir(parents=True, exist_ok=True)
    file_entry = [{'duong': (source_dir / d).relative_to(root).as_posix(), 'sha256': s, 'co': c} for d, (s, c) in source.items()]
    source_key = set().union(*(_candidate_code(d) for d in source)) if source else set()
    tables = []
    for ocr_session in session.execute(select(MODELS.OcrSession).where(MODELS.OcrSession.dia_ban_id == locality.id)).scalars():
        td = cfg.batch_folder(ocr_session.ma, batch_dir=dd['BATCH_DIR'])
        records = [(h.id, h.ma) for h in session.execute(select(MODELS.Dossier.id, MODELS.Dossier.ma).where(MODELS.Dossier.phien_ocr_id == ocr_session.id))]
        needs_pdf = {i: ma for i, ma in records if cfg.dossier_code_key(ma) in source_key}       # bản đã OCR của hồ sơ nguồn: Bước 4 so PDF
        if ocr_session.ma == session_code:
            if ocr_session.manifest is not None:
                STEP_RUNNER._write_json(td['MANIFEST'], ocr_session.manifest)
            if ocr_session.tong_ket is not None:
                STEP_RUNNER._write_json(td['SUMMARY'], ocr_session.tong_ket)
            reader = STEP_RUNNER.write_dossier_json(session, ocr_session, td['BATCH'])
            for table_name in [b['ten'] for b in REVIEW.tables(session, [ocr_session.id]).get(ocr_session.id, [])]:
                STEP_RUNNER.write_table(session, ocr_session, table_name, td['BATCH'] / table_name, reader)
                tables.append(table_name)
        elif needs_pdf:
            STEP_RUNNER.write_dossier_json(session, ocr_session, td['BATCH'], only_code=list(needs_pdf.values()))
        if needs_pdf:
            for ma, name, sha256, present in session.execute(
                    select(MODELS.Dossier.ma, MODELS.DossierFile.ten, MODELS.FileRecord.sha256, MODELS.FileRecord.co).join(MODELS.DossierFile, MODELS.DossierFile.ho_so_id == MODELS.Dossier.id)
                    .join(MODELS.FileRecord, MODELS.FileRecord.id == MODELS.DossierFile.tep_id).where(MODELS.Dossier.id.in_(list(needs_pdf)))):
                path = ingest.result_dossier_folder(td['BATCH'], ma) / name
                file_entry.append({'duong': path.relative_to(root).as_posix(), 'sha256': sha256, 'co': present})
    worker = {'viec_id': v.id, 'tham_so': ts, 'ma_dia_ban': locality.ma, 'dia_ban_id': locality.id, 'ma_phien': session_code, 'don_vi': form_position, 'loai': kind,
           'thu_muc_nguon': source_dir.relative_to(root).as_posix(), 'nguon': {d: s for d, (s, _) in source.items()}, 'tep': file_entry,
           'bang': tables}
    (root / FILE_WORKER).write_text(json.dumps(worker, ensure_ascii=False), encoding='utf-8')
    return worker


# ------------------------------------------------------------------------------------------------------------ áp kết quả
def _flatten(status, write_owner, value, machine):
    """Một dòng ở dạng phẳng để so ba chiều theo từng ô: ('t',) trạng thái, ('g',) ghi chú, ('c', cột) ô dữ liệu, ('m', khóa) phần máy."""
    out = {('t',): status, ('g',): write_owner or ''}
    out.update({('c', k): v for k, v in (value or {}).items()})
    out.update({('m', k): v for k, v in (machine or {}).items()})
    return out


def _flatten_row(d):
    return _flatten(d.get('_trang_thai'), d.get('_ghi_chu_kiem'), REVIEW.value_from_row(d), REVIEW.machine_from_row(d))


def _flatten_record(bg):
    return _flatten(bg.trang_thai, bg.ghi_chu, bg.gia_tri, bg.may)


def _unflatten_record(bg, flatten):
    bg.trang_thai, bg.ghi_chu = flatten[('t',)], flatten[('g',)]
    bg.gia_tri = {k[1]: v for k, v in flatten.items() if k[0] == 'c' and v is not None}
    bg.may = {k[1]: v for k, v in flatten.items() if k[0] == 'm' and v is not None}


def apply_table(session, ocr_session, name, add, edit):
    """Áp thay đổi của Bước 4 lên một bảng rà soát trong CSDL. them: [dòng bảng] (dạng RS.dong_tu_json) — thêm nếu ID chưa có; sua:
    [(dòng lúc dựng, dòng sau Bước 4)] — ô đổi ghi khi ô trên máy chủ vẫn bằng lúc dựng. → {'them', 'sua', 'giu_cua_nguoi_khac'}."""
    _, review = REVIEW.error()
    result = {'them': 0, 'sua': 0, 'giu_cua_nguoi_khac': 0}
    if edit:
        by_id = {s['_id']: (t, s) for t, s in edit}
        for bg in session.execute(select(MODELS.ReviewRow).where(MODELS.ReviewRow.phien_ocr_id == ocr_session.id, MODELS.ReviewRow.bang == name,
                                                           MODELS.ReviewRow.ma_dong.in_(list(by_id))).with_for_update()).scalars():
            before, after = (_flatten_row(x) for x in by_id[bg.ma_dong])
            show = _flatten_record(bg)
            pair = False
            for k in set(before) | set(after):
                if before.get(k) == after.get(k):
                    continue
                if show.get(k) == before.get(k):
                    show[k], pair = after.get(k), True
                elif show.get(k) != after.get(k):
                    result['giu_cua_nguoi_khac'] += 1
            if pair:
                _unflatten_record(bg, show)
                bg.phien_ban, bg.sua_luc = bg.phien_ban + 1, func.now()
                result['sua'] += 1
    if add:
        existing = set(session.execute(select(MODELS.ReviewRow.ma_dong).where(MODELS.ReviewRow.phien_ocr_id == ocr_session.id, MODELS.ReviewRow.bang == name)).scalars())
        for d in add:
            row_code, ma = str(d.get('_id') or ''), str(d.get('_ma_ho_so') or '').strip()
            if not row_code or not ma or row_code in existing:
                continue
            if d.get('_trang_thai') not in review.STATUSES:
                d['_trang_thai'] = review.STATUS_PENDING
            session.add(MODELS.ReviewRow(phien_ocr_id=ocr_session.id, bang=name, ma_dong=row_code, ma_ho_so=ma, trang_thai=d['_trang_thai'],
                                   ghi_chu=d.get('_ghi_chu_kiem') or '', gia_tri=REVIEW.value_from_row(d), may=REVIEW.machine_from_row(d)))
            existing.add(row_code)
            result['them'] += 1
    session.flush()
    return result


def cut_old_table(session, ocr_session, time=None):
    """Ép chạy lại (Bước 4 --ghi-de dời kết quả cũ vào _cu_<giờ>/): các bảng đang có của phiên đổi tên thành <tên>_cu_<giờ>.xlsx — vẫn
    mở được ở Rà soát, như thư mục _cu_ trên máy. → {tên cũ: tên mới}."""
    hour = (time or datetime.now()).strftime('%Y%m%d_%H%M%S')
    pair = {}
    for b in REVIEW.tables(session, [ocr_session.id]).get(ocr_session.id, []):
        if '_cu_' in b['ten']:
            continue
        new = f'{b["ten"][:-5]}_cu_{hour}.xlsx'
        session.execute(update(MODELS.ReviewRow).where(MODELS.ReviewRow.phien_ocr_id == ocr_session.id, MODELS.ReviewRow.bang == b['ten']).values(bang=new))
        pair[b['ten']] = new
    return pair


def merge_three_way(root, of_batch, show):
    """Gộp phần một lô đã đổi (goc → cua_lo) vào bản đang có trên máy chủ (hien — các lô khác có thể đã ghi). Dict: theo từng khóa (lô bỏ
    khóa thì bỏ); danh sách: bỏ phần tử lô bỏ, thêm phần tử lô thêm (so cả nội dung — mục manifest, lan_chay); số: cộng phần lô đổi
    (đếm hồ sơ / trang / dòng của tong_ket là cộng dồn theo hồ sơ); còn lại: lấy của lô nếu lô có đổi."""
    if of_batch == root:
        return show
    if show == root:
        return of_batch
    if isinstance(of_batch, dict) and isinstance(show, dict) and isinstance(root, (dict, type(None))):
        root, out = root or {}, dict(show)
        for k in set(root) | set(of_batch):
            if k in root and k in of_batch and of_batch[k] == root[k]:
                continue                                  # lô không đổi khóa này: giữ như đang có
            if k not in of_batch:
                out.pop(k, None)
            else:
                out[k] = merge_three_way(root.get(k), of_batch[k], show.get(k))
        return out
    if isinstance(of_batch, list) and isinstance(show, list) and isinstance(root, (list, type(None))):
        def key(x):
            return json.dumps(x, sort_keys=True, ensure_ascii=False)
        base_key, batch_key = {key(x) for x in root or ()}, {key(x) for x in of_batch}
        bo = base_key - batch_key
        out = [x for x in show if key(x) not in bo]
        present = {key(x) for x in out}
        return out + [x for x in of_batch if (k := key(x)) not in base_key and k not in present]
    count = (int, float)
    if isinstance(of_batch, count) and not isinstance(of_batch, bool) and all(x is None or (isinstance(x, count) and not isinstance(x, bool))
                                                                     for x in (root, show)):
        result = (show or 0) + of_batch - (root or 0)
        # số thực của total_result chỉ có 'giay' của khối 'llm' (số đếm lời gọi model, Bước 4 ghi 1 chữ số lẻ — llm_ocr.add_counters): làm tròn
        # như nơi ghi, không để nhiễu nhị phân (17.900000000000002)
        return round(result, 1) if isinstance(result, float) else result
    return of_batch


def merge_summary(root, of_batch, show):
    """gop_ba_chieu cho tong_ket.json, giữ giờ OCR bắt đầu sớm nhất / kết thúc muộn nhất của các lô."""
    out = merge_three_way(root, of_batch, show)
    if isinstance(out, dict) and isinstance(show, dict) and isinstance(of_batch, dict):
        for k, chosen in (('ocr_bat_dau', min), ('ocr_ket_thuc', max)):
            value = [x for x in (show.get(k), of_batch.get(k)) if isinstance(x, str) and x]
            if value:
                out[k] = chosen(value)
    return out


def write_batch_original(session, store, v):
    """Lúc dựng gói của một lô: cất manifest / tong_ket của phiên ở thời điểm dựng vào kho tệp, ghi sha256 vào tham_so.goc_lo (theo lần
    nhận) — bản gốc để gộp ba chiều khi lô báo xong."""
    ocr_session = session.get(MODELS.OcrSession, v.phien_ocr_id) if v.phien_ocr_id else None
    body = json.dumps({'manifest': ocr_session.manifest if ocr_session else None, 'tong_ket': ocr_session.tong_ket if ocr_session else None}, ensure_ascii=False).encode('utf-8')
    sha = hashlib.sha256(body).hexdigest()
    store.receive_file(sha, [body])
    v.tham_so = {**(v.tham_so or {}), 'goc_lo': {'lan_nhan': v.so_lan_nhan, 'sha256': sha}}


def _batch_base(v, time_receive, store):
    """Bản gốc manifest / tong_ket của lô (ghi_goc_lo) → dict, hoặc None (việc không chia lô, gói của lần nhận khác, kho không có)."""
    g = (v.tham_so or {}).get('goc_lo') or {}
    if store is None or not isinstance((v.tham_so or {}).get('nhom'), list) or g.get('lan_nhan') != time_receive:
        return None
    try:
        return json.loads(Path(store.open_file(g['sha256'])).read_bytes())
    except Exception:                                  # noqa: BLE001 — mất bản gốc thì ghi thẳng như việc một máy
        return None


def apply_ocr_result(session, user, job_id, time_receive, enter, store=None):
    """Máy thợ báo xong việc OCR: kiểm máy còn giữ việc (409 mat_viec nếu không), rồi trong CÙNG giao dịch — tổng kết của phiên, các
    bảng rà soát (cắt bảng cũ nếu Ép chạy lại, áp thêm / sửa), thư mục nguồn, nhật ký + sự kiện, báo xong. vao: dict đã kiểm dạng
    (routers/tho.py KetQuaOcr). → Viec."""
    HISTORY.set(session, user, source='ocr')
    v = JOBS._held(session, user.device.id, job_id, time_receive)
    ts = v.tham_so or {}
    from trung_tam import ho_so as HS
    mf, tk = enter.get('manifest'), enter.get('tong_ket')
    if (root := _batch_base(v, time_receive, store)) is not None and v.phien_ocr_id:
        # một lô của việc chia nhiều máy thợ: khóa phiên (các lô báo xong lần lượt), gộp phần lô này đổi vào bản đang có
        ocr_session = session.execute(select(MODELS.OcrSession).where(MODELS.OcrSession.id == v.phien_ocr_id).with_for_update()).scalar_one()
        if isinstance(mf, dict):
            mf = merge_three_way(root.get('manifest'), mf, ocr_session.manifest)
        if isinstance(tk, dict):
            tk = merge_summary(root.get('tong_ket'), tk, ocr_session.tong_ket)
    ocr_session = HS.get_ocr_session(session, v.dia_ban_id, ts['ma_phien'], mf, tk)
    session.flush()
    if v.phien_ocr_id is None:
        v.phien_ocr_id = ocr_session.id
    summary = {'phien': ocr_session.ma, 'bang': {}, 'cat_bang_cu': {}}
    if enter.get('thay_bang'):
        summary['cat_bang_cu'] = cut_old_table(session, ocr_session)
    for name, b in (enter.get('bang') or {}).items():
        if not re.fullmatch(r'ra_soat[\w.\-]*\.xlsx', name) or len(name) > 200:
            raise ApiError(422, INVALID_DATA, 'Tên bảng rà soát phải dạng ra_soat….xlsx.', truong='bang')
        add = [REVIEW.row_from_json(d) for d in b.get('them') or ()]
        edit = [(REVIEW.row_from_json(x['truoc']), REVIEW.row_from_json(x['sau'])) for x in b.get('sua') or ()]
        summary['bang'][name] = apply_table(session, ocr_session, name, add, edit)
    ng = enter.get('nguon') or {}
    if ng.get('bo') or ng.get('them'):
        summary['nguon'] = SCAN_RECORDS.apply_change(session, v.dia_ban_id, ts.get('loai') or 'gcn', ts['don_vi'], [(x['duong'], x['sha256']) for x in ng.get('bo') or ()],
                                 [(x['duong'], x['sha256'], x['co']) for x in ng.get('them') or ()], user.user.id)
        SYNC.emit(session, 'sua', 'ho_so_quet', v.dia_ban_id, v.dia_ban_id, {'loai': ts.get('loai') or 'gcn', 'don_vi': ts['don_vi'], **summary['nguon']})
    if summary['bang'] or summary['cat_bang_cu']:
        SYNC.emit(session, 'nhap', 'ra_soat_bang', ocr_session.id, v.dia_ban_id, {'phien_ocr_id': ocr_session.id, 'phien': ocr_session.ma, 'viec_id': v.id,
                                                                             'bang': summary['bang'], 'cat_bang_cu': summary['cat_bang_cu']})
    AUDIT_LOG.write(session, user, 'tho_ocr', 'phien_ocr', ocr_session.id, after=summary, locality_id=v.dia_ban_id)
    return JOBS.done(session, user.device.id, job_id, time_receive, {**(enter.get('ket_qua') or {}), **summary, 'phien_ocr_id': ocr_session.id})


# ------------------------------------------------------------------------------------------------------------ việc chạy script trên cây tệp
# Việc mà đầu vào / kết quả là file của địa bàn (trung_tam/tep_dia_ban.py): máy chủ lập KẾ HOẠCH (script, đối số, file kéo về, phạm vi
# đẩy lên), máy thợ kéo file, chạy script không đổi, đẩy file mới / đổi trong phạm vi.
# 18/11/2026: Bước 1 (`buoc_1`) theo cùng kế hoạch nhưng do máy làm việc CỦA MÁY CHỦ chạy ngay (trung_tam/buoc_1.py) — máy thợ không nhận
# nữa (viec.CHI_MAY_CHU); đọc bản đồ DGN (`doc_ban_do`) vẫn ở máy thợ (MicroStation).
KIND_STEP1 = 'buoc_1'
KIND_MAP = 'doc_ban_do'              # đọc .dgn (MicroStation ở máy thợ) → tờ vào bảng bản đồ của GĐ4 (trung_tam/ban_do.py)
RUN_ON_TREE = (KIND_STEP1, KIND_MAP)
LOCALITY_PLACEHOLDER = '{dia_ban}'                       # trong đối số: thư mục địa bàn trong vùng tạm (máy thợ / máy làm việc của máy chủ)
STEP1_KINDS = ('phan_loai', 'tach_thon', 'tach_thon_cu')


STEP1_OWNER_FILTERS = {'co_chu': 'đã có chủ', 'can_quy_chu': 'cần quy chủ'}    # nhãn = hậu tố tên file của script (1_process_land_data.FILTER_OWNER)
OVERWRITE_STEP1 = 'ghi_de_buoc1'          # 409 — phiên đã có kết quả Bước 1 mà trang chưa cho người dùng thấy cảnh báo ghi đè


def _dash_error(value, name):
    """Giá trị đứng sau một cờ của script (--dot, --tdp, --da-xu-ly-sheet) mà bắt đầu bằng '-' thì argparse hiểu là cờ khác → câu lỗi
    ('' khi dùng được). Cùng câu với ui/api/chay_buoc.loi_gach_dau của giao diện trên máy (mô-đun của máy chủ 8501, ở đây không nạp)."""
    return f'{name} không được bắt đầu bằng dấu "-" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu "-" ở đầu.' if str(value).startswith('-') else ''


def step1_session_code_error(batch):
    """Câu lỗi của một mã phiên Bước 1 ('' khi dùng được) — như ui/api/chay_buoc.phien_excel của giao diện trên máy."""
    cfg, _, _ = BOOKS.error()
    return cfg.session_code_error(batch) or _dash_error(batch, 'Mã phiên')


def step1_sessions(session, store, locality_id):
    """Phiên đã có PHAN_LOAI_DAT.xlsx trong cây tệp của địa bàn (dot/<mã>/phan_loai/) → [(mã phiên, TDP)], file mới nhất trước. TDP đọc
    từ phan_loai.json của phiên bằng paths.tdp_from_log như giao diện trên máy (kho None / thiếu tệp: TDP '')."""
    from trung_tam import tep_dia_ban as TDB
    cfg = BOOKS.error()[0]
    from core import paths
    by_key = {}
    for path, x in TDB.read(session, locality_id, 'dot/').items():
        m = re.fullmatch(r'dot/([^/]+)/phan_loai/(.+)', path)
        if not m:
            continue
        p = by_key.setdefault(m[1], {'tdp': '', 'moc': ''})
        if m[2] == cfg.CLASSIFICATION_FILE:
            p['moc'] = x['sua_luc']
        elif m[2] == 'phan_loai.json' and store is not None:
            try:
                p['tdp'] = paths.tdp_from_log(json.loads(Path(store.open_file(x['sha256'])).read_text(encoding='utf-8')))[0]
            except (OSError, ValueError, AttributeError):          # thiếu tệp trong kho, JSON hỏng / không phải dict: coi như chưa gắn TDP
                pass
    return [(ma, p['tdp']) for ma, p in sorted(by_key.items(), key=lambda t: t[1]['moc'], reverse=True) if p['moc']]


def step1_list(session, store, locality):
    """Phiên Bước 1 mà trang Chạy bước Excel của bản web làm việc (22/11/2026 — trang không còn ô phiên): commands.step1_sessions như
    giao diện trên máy, từ phiên Bước 1 mới nhất của từng TDP (bảng phan_loai_thua — phiên mà trang Bản đồ, Tiến độ, Google Sheet danh
    sách phân loại đang theo), rồi phiên trong cây tệp của TDP chưa có ở bảng. `co`: phiên đã có PHAN_LOAI_DAT.xlsx trên máy chủ."""
    REVIEW.error()
    from core import commands
    table = session.execute(select(MODELS.ParcelClassification.phien, MODELS.ParcelClassification.tdp)
                         .where(MODELS.ParcelClassification.dia_ban_id == locality.id, MODELS.ParcelClassification.phien != '')
                         .group_by(MODELS.ParcelClassification.phien, MODELS.ParcelClassification.tdp).order_by(func.min(MODELS.ParcelClassification.thu_tu_tdp))).all()
    tree = step1_sessions(session, store, locality.id)
    present = {ma for ma, _ in tree}
    return [{**d, 'co': d['phien'] in present} for d in commands.step1_sessions([*table, *tree], locality.ten_xa)]


def step1_tdp_list(session, store, locality_id):
    """TDP đã có Bước 1 trên máy chủ (như paths.list_tdp của máy): TDP của các phiên trong cây tệp (mới nhất trước) rồi TDP của bảng
    phan_loai_thua (máy quản trị đẩy lên) — gom theo config.normalize_tdp, giữ tên gặp trước."""
    from trung_tam import ban_do as BDT
    cfg = BOOKS.error()[0]
    out = {}
    for t in [t for _, t in step1_sessions(session, store, locality_id)] + BDT.tdp_list(session, locality_id):
        if t:
            out.setdefault(cfg.normalize_tdp(t), t)
    return list(out.values())


def step1_context(session, store, locality, new=''):
    """Dữ liệu mở trang Chạy bước Excel của bản web — như /api/luong-excel/ngu-canh của giao diện trên máy: danh_sach (phiên, TDP do máy
    chủ tự chọn — danh_sach_buoc_1; từ hai mục thì trang hỏi ô Tổ dân phố), tdp_theo_file (TDP của mục trùng tên file TDP mới `moi`), danh
    sách đã làm của địa bàn trên máy chủ (bảng da_lam — mục 5f)."""
    REVIEW.error()
    from core import commands
    items = step1_list(session, store, locality)
    data, ng = BOOKS.read_done(session, locality.id)
    return {'danh_sach': items, 'tdp_theo_file': commands.tdp_from_file(items, new),
            'da_lam': {'co': data is not None, 'ten': ng.ten if ng else '', 'sheet': ng.sheet if ng else '',
                       'so_ma': len(data.code) if data else 0, 'so_thua': len(data.sheet_parcel) if data else 0}}


def step1_params(session, locality, store=None, type='phan_loai', batch='', new='', old='', already_process='', already_process_sheet='', tdp='',
                   filter_owner='tat_ca', already_work_locality=False):
    """Kiểm lựa chọn của một lần chạy Bước 1 → tham_so của việc (sai → ApiError 422 kèm `truong`). phan_loai: gộp / lọc / phân loại từ file
    TDP trong cây tệp (moi bắt buộc, cu / da_xu_ly tùy chọn — đường dẫn trong thư mục địa bàn, vd dau_vao/excel/TDP X.xlsx);
    da_lam_dia_ban: lọc thửa đã xử lý bằng danh sách đã làm của địa bàn trên máy chủ (bảng da_lam, mục 5f — gói vùng tạm dựng lại Biểu 1)
    thay cho một file da_xu_ly; tdp gõ tay trùng TDP đã có (khác hoa / thường, cách gõ dấu) → đúng tên đã có. tach_thon / tach_thon_cu:
    tách PHAN_LOAI_DAT.xlsx đã có của phiên theo thôn (loc_chu như --loc-chu)."""
    from trung_tam import tep_dia_ban as TDB
    cfg, _, _ = BOOKS.error()
    if type not in STEP1_KINDS:
        raise ApiError(422, INVALID_DATA, f'Chế độ phải là một trong {", ".join(STEP1_KINDS)}.', truong='kieu')
    batch = cfg.nfc(batch or '')
    if not batch or step1_session_code_error(batch):
        raise ApiError(422, INVALID_DATA, step1_session_code_error(batch) if batch else 'Thiếu mã phiên.', truong='dot')
    if filter_owner not in ('tat_ca', *STEP1_OWNER_FILTERS):
        raise ApiError(422, INVALID_DATA, 'Lọc theo chủ phải là tat_ca, co_chu hoặc can_quy_chu.', truong='loc_chu')
    participate_number = {'kieu': type, 'dot': batch}
    if type == 'phan_loai':
        if filter_owner != 'tat_ca':
            from trung_tam import cap_dia_ban
            raise ApiError(422, INVALID_DATA, f'Lọc theo chủ chỉ dùng khi tách theo {cap_dia_ban.hamlet(locality)}.', truong='loc_chu')
        if already_work_locality and already_process:
            raise ApiError(422, INVALID_DATA, 'Chọn một trong hai: danh sách đã làm của địa bàn hoặc một file Tổng hợp thửa đã xử lý.',
                         truong='da_xu_ly')
        for name, path in (('moi', new), ('cu', old), ('da_xu_ly', already_process)):
            if not path:
                if name == 'moi':
                    raise ApiError(422, INVALID_DATA, 'Chọn file TDP mới.', truong='moi')
                continue
            try:
                path = SCAN_RECORDS.normalize_path(path)
            except ValueError:
                raise ApiError(422, INVALID_DATA, f'Đường dẫn file không hợp lệ: {path}', truong=name) from None
            if TDB.one_file(session, locality.id, path) is None:
                raise ApiError(422, 'chua_co_tep', f'Máy chủ chưa có file {path} của địa bàn — đưa file lên trước.', truong=name)
            participate_number[name] = path
        sheet = cfg.nfc(already_process_sheet or '').strip()
        if error := _dash_error(sheet, 'Tên sheet đã xử lý'):
            raise ApiError(422, INVALID_DATA, error, truong='da_xu_ly_sheet')
        tdp = ' '.join(cfg.nfc(tdp or '').split())
        if tdp:
            if error := cfg.unit_error(tdp) or _dash_error(tdp, 'Tên tổ dân phố'):
                raise ApiError(422, INVALID_DATA, error.replace('đơn vị OCR', 'tổ dân phố'), truong='tdp')
            tdp = next((t for t in step1_tdp_list(session, store, locality.id) if cfg.normalize_tdp(t) == cfg.normalize_tdp(tdp)), tdp)
        participate_number.update({'da_xu_ly_sheet': sheet, 'tdp': tdp})
        if already_work_locality:
            if BOOKS.read_done(session, locality.id)[1] is None:
                raise ApiError(422, INVALID_DATA, 'Địa bàn chưa có danh sách đã làm trên máy chủ — chọn một file, hoặc nhờ quản trị viên '
                             'đưa danh sách đã làm của địa bàn lên.', truong='da_xu_ly')
            participate_number['da_lam_dia_ban'] = True
    else:
        if TDB.one_file(session, locality.id, f'dot/{batch}/phan_loai/{cfg.CLASSIFICATION_FILE}') is None:
            raise ApiError(422, 'chua_co_tep', 'Địa bàn chưa có danh sách phân loại trên máy chủ — chạy Bước 1 chế độ Phân loại trước.', truong='dot')
        participate_number['loc_chu'] = filter_owner
    return participate_number


def step1_warning(session, locality, ts):
    """Câu cảnh báo trước khi chạy Bước 1 với tham_so `ts` (đã qua tham_so_buoc_1) → ([câu], phiên đã có kết quả Bước 1 sẽ bị ghi đè).
    Cùng câu với ui/core/commands.build_argv của giao diện trên máy, chỉ khác nơi xét là cây tệp của địa bàn trên máy chủ."""
    from trung_tam import tep_dia_ban as TDB
    cfg, _, _ = BOOKS.error()
    REVIEW.error()
    from core import commands
    pl = f'dot/{ts["dot"]}/phan_loai/'
    if ts['kieu'] != 'phan_loai':
        from trung_tam import cap_dia_ban
        old, t = ts['kieu'] == 'tach_thon_cu', cap_dia_ban.hamlet(locality)              # phường: TDP (28/11/2026)
        name, filtered = ('thôn cũ' if old else t), STEP1_OWNER_FILTERS.get(ts.get('loc_chu'))
        village = session.execute(select(MODELS.Hamlet).where(MODELS.Hamlet.dia_ban_id == locality.id).order_by(MODELS.Hamlet.thu_tu, MODELS.Hamlet.id)).scalars().all()
        warn = []
        missing = [t.ten for t in village if not t.to_ban_do]
        if missing:
            warn.append(f'{cap_dia_ban.first_hamlet(locality)} chưa khai tờ bản đồ (không có file): {", ".join(missing)}')
        suffix = f' phân loại đất - {filtered}.xlsx' if filtered else ' phân loại đất.xlsx'
        if any(d.endswith(suffix) for d in TDB.read(session, locality.id, pl + (cfg.CLASSIFICATION_BY_OLD_VILLAGE if old else cfg.CLASSIFICATION_BY_VILLAGE) + '/')):
            warn.append(f'Đã có file tách theo {name}' + (f' (chỉ thửa {filtered})' if filtered else '') + f' — chạy lại ghi đè file của từng {name}')
        return warn, False
    warn = ['Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên']
    overwrite = TDB.one_file(session, locality.id, pl + cfg.CLASSIFICATION_FILE) is not None
    if overwrite:
        warn.append(f'{commands.STEP1_OVERWRITE_NOTE} — sẽ bị ghi đè')
        if mismatch := commands.tdp_mismatch_warning(ts['moi'], ts['tdp'], locality.ten_xa):
            warn.append(mismatch)
    if not ts.get('cu'):
        warn.append('Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp')
    if not ts.get('da_xu_ly') and not ts.get('da_lam_dia_ban'):
        warn.append('Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý')
    return warn, overwrite


_STEP1_ENTER = {'kieu': 'type', 'dot': 'batch', 'moi': 'new', 'cu': 'old', 'da_xu_ly': 'already_process',
                'da_xu_ly_sheet': 'already_process_sheet', 'loc_chu': 'filter_owner', 'da_lam_dia_ban': 'already_work_locality'}


def _step1_kwargs(enter):
    return {_STEP1_ENTER.get(k, k): v for k, v in enter.items()}


def check_step1(session, locality, store=None, **enter):
    """Kiểm lựa chọn trước khi bấm chạy (như POST /api/luong-excel/kiem-lenh của giao diện trên máy) → {'loi' (câu, '' khi chạy được),
    'truong', 'canh_bao': [câu], 'ghi_de' (phiên đã có kết quả Bước 1 — sẽ bị ghi đè)}. Không ghi gì, không xếp việc."""
    try:
        ts = step1_params(session, locality, store, **_step1_kwargs(enter))
    except ApiError as e:
        return {'loi': e.message, 'truong': e.detail.get('truong', ''), 'canh_bao': [], 'ghi_de': False}
    warn, overwrite = step1_warning(session, locality, ts)
    return {'loi': '', 'truong': '', 'canh_bao': warn, 'ghi_de': overwrite}


def queue_step1(session, user, locality, store=None, already_replace_overwrite=None, **enter):
    """Xếp việc Bước 1 (1_process_land_data.py) — máy làm việc của máy chủ nhận ngay và chạy (trung_tam/buoc_1.py), không qua máy thợ;
    tham số như tham_so_buoc_1. → Viec; một phiên một việc Bước 1 mở (409
    da_co). da_thay_ghi_de (trang gửi mã phiên mà người dùng đã thấy câu "sẽ bị ghi đè", '' = chưa thấy; None = không kiểm — lời gọi
    cũ): phiên đã có kết quả Bước 1 mà chưa thấy cảnh báo (người khác vừa chạy Bước 1 phiên này) → 409 ghi_de_buoc1 kèm `canh_bao`, chưa
    xếp."""
    already_replace_overwrite = enter.pop('da_thay_ghi_de', already_replace_overwrite)
    ts = step1_params(session, locality, store, **_step1_kwargs(enter))
    if already_replace_overwrite is not None:
        warn, overwrite = step1_warning(session, locality, ts)
        if overwrite and already_replace_overwrite != ts['dot']:
            raise ApiError(409, OVERWRITE_STEP1, 'Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè (người khác vừa chạy Bước 1) — chưa '
                         'chạy; kiểm lại rồi bấm lần nữa nếu vẫn muốn ghi đè.', canh_bao=warn, phien=ts['dot'])
    return JOBS.create(session, user.user.id, locality.id, KIND_STEP1, ts, None, f'excel:{ts["dot"]}')


# ------------------------------------------------------------------------------------------------------------ Bước 0 — Kiểm tra (luồng Excel)
# 17/11/2026: Bước 0 của trang Chạy bước Excel chạy NGAY TRÊN MÁY CHỦ (không qua máy thợ): nó chỉ đọc file đã có trên máy chủ (Excel TDP
# trong cây tệp, Biểu 1 dựng từ bảng da_lam, tên các phiên), vài giây là xong — người dùng không phải chờ một máy thợ đang chạy. Cùng cách
# với Bước 5 trên máy chủ (bo_chay): dựng vùng tạm có cây data/ mà scripts/0_kiem_tra.py đọc rồi chạy script KHÔNG ĐỔI (--luong excel).
STEP0_TIMEOUT = 300                        # giây — đọc .xls / file có công thức chưa tính qua LibreOffice mất 10–20 giây mỗi file
_STEP0_SLOTS = threading.BoundedSemaphore(2)          # tối đa hai lượt cùng lúc trên máy chủ (LibreOffice nặng)
STEP0_LABEL = 'Bước 0 — Kiểm tra · Luồng Excel đất đai'      # = core.commands.stage_label(0, 'excel') của giao diện trên máy


def log_line(chu, first=1):
    """Chữ nhật ký (chuỗi, hoặc danh sách dòng) → [{'so', 'chu', 'lop'}] cho LogView.vue (lớp màu theo core.logview.classify như khối Log
    của giao diện trên máy); dau: số thứ tự của dòng đầu."""
    REVIEW.error()
    from core import logview
    items = (chu or '').splitlines() if isinstance(chu, str) else list(chu)
    return [{'so': i, 'chu': d, 'lop': logview.classify(d)} for i, d in enumerate(items, first)]


def _has_value(n):
    return f'{n / 1e6:.1f} MB'


def _capacity(session, locality_id):
    """Dòng "Dung lượng địa bàn …" của Bước 0 tính trên máy chủ (vùng tạm chỉ có vài file nên số của script không đúng): đầu vào = cây
    tệp dau_vao/ + hồ sơ quét chờ OCR, các phiên = cây tệp dot/ + file hồ sơ đã OCR, bản đồ = cây tệp ban_do/."""
    total = {'dau_vao/': 0, 'dot/': 0, 'ban_do/': 0}
    for path, present in session.execute(select(MODELS.LocalityFile.duong, MODELS.FileRecord.co).join(MODELS.FileRecord, MODELS.FileRecord.id == MODELS.LocalityFile.tep_id)
                                   .where(MODELS.LocalityFile.dia_ban_id == locality_id)):
        for k in total:
            if path.startswith(k):
                total[k] += present
    total['dau_vao/'] += int(session.execute(select(func.coalesce(func.sum(MODELS.FileRecord.co), 0)).join(MODELS.ScannedDossier, MODELS.ScannedDossier.tep_id == MODELS.FileRecord.id)
                                          .where(MODELS.ScannedDossier.dia_ban_id == locality_id)).scalar_one())
    total['dot/'] += int(session.execute(select(func.coalesce(func.sum(MODELS.FileRecord.co), 0)).join(MODELS.DossierFile, MODELS.DossierFile.tep_id == MODELS.FileRecord.id)
                                      .join(MODELS.Dossier, MODELS.Dossier.id == MODELS.DossierFile.ho_so_id).join(MODELS.OcrSession, MODELS.OcrSession.id == MODELS.Dossier.phien_ocr_id)
                                      .where(MODELS.OcrSession.dia_ban_id == locality_id)).scalar_one())
    return total


def build_step0_area(session, store, root, locality, ts):
    """Vùng tạm của Bước 0 dưới `goc` → (đối số của 0_kiem_tra.py, thư mục địa bàn trong vùng tạm). Có: dia_ban.json + thon.json +
    Biểu 1 (bo_chay.dung_dia_ban), các file Excel chọn (chép từ kho tệp), thư mục rỗng của mọi phiên của địa bàn (cây tệp dot/ + phiên OCR — dòng "Phiên đã có"), file RỖNG
    cùng tên với file của phiên đang kiểm (mục [4] chỉ xét có file hay không) và file sổ theo dõi rỗng khi địa bàn đã có sổ trong CSDL
    (dòng "Sổ theo dõi: có …") — không kéo nội dung nào không cần."""
    from trung_tam import tep_dia_ban as TDB
    dd = STEP_RUNNER.build_locality(session, root, locality)
    folder = Path(dd['LOCALITY_PATH']).parent
    change_number = ['--luong', 'excel', '--dot', ts['dot']]
    for name, present in (('moi', '--moi'), ('cu', '--cu'), ('da_xu_ly', '--da-xu-ly')):
        if ts.get(name):
            r = TDB.one_file(session, locality.id, ts[name])
            target = folder / ts[name]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(store.open_file(r[1]), target)          # chép, không liên kết: script chỉ đọc nhưng kho tệp không được phép đổi
            change_number += [present, str(target)]
    if ts.get('da_xu_ly') and ts.get('da_xu_ly_sheet'):
        change_number += ['--da-xu-ly-sheet', ts['da_xu_ly_sheet']]
    if ts.get('da_lam_dia_ban') and (ng := BOOKS.read_done(session, locality.id)[1]) is not None:
        change_number += ['--da-xu-ly', str(Path(dd['INPUT_EXCEL']) / ng.ten), '--da-xu-ly-sheet', ng.sheet]
    sessions = {ocr_session for ocr_session in session.execute(select(MODELS.OcrSession.ma).where(MODELS.OcrSession.dia_ban_id == locality.id)).scalars()}
    for path in TDB.read(session, locality.id, 'dot/'):
        part = path.split('/')
        if len(part) < 3:
            continue
        sessions.add(part[1])
        if part[1] == ts['dot']:
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).touch()
    for ma in sessions:
        (Path(dd['BATCH_DIR']) / ma).mkdir(parents=True, exist_ok=True)
    if session.execute(select(MODELS.ParcelTracking.id).where(MODELS.ParcelTracking.dia_ban_id == locality.id).limit(1)).first() is not None:
        Path(dd['TRACKING_PATH']).parent.mkdir(parents=True, exist_ok=True)
        Path(dd['TRACKING_PATH']).touch()
    return change_number, folder


def run_step0(root, locality_code, change_number):
    """Chạy scripts/0_kiem_tra.py trên vùng tạm → (mã thoát, toàn bộ chữ script in ra) — như bo_chay.chay_buoc_5."""
    cfg, _, _ = BOOKS.error()
    import lenh_rust
    command = lenh_rust.command(STEP_RUNNER.PROJECT_ROOT / 'scripts' / '0_kiem_tra.py', change_number)
    env = {**os.environ, cfg.DATA_ROOT_ENV: str(root), 'GTDD_DIA_BAN': locality_code, 'PYTHONIOENCODING': 'utf-8', cfg.STORE_BACKEND_ENV: 'local'}
    try:
        p = subprocess.run(command, env=env, cwd=str(STEP_RUNNER.PROJECT_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=STEP0_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode('utf-8', 'replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        return 124, out + f'\n✗ Bước 0 chạy quá {STEP0_TIMEOUT // 60} phút — đã dừng.'
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def check_step0(session, locality, store, run=run_step0, **enter):
    """Bước 0 — Kiểm tra trước khi chạy (luồng Excel) cho lựa chọn của ô Bước 1 (dot, moi, cu, da_xu_ly, da_xu_ly_sheet, da_lam_dia_ban —
    kiểm như tham_so_buoc_1, sai → 422) → {'nhan', 'ma_thoat', 'giay', 'nhat_ky' [{so, chu, lop}], 'dong_loi' [≤ 3 dòng ✗ cuối],
    'dong_ket_qua' [dòng ✅ cuối], 'so_loi', 'so_canh_bao'}. Chạy đồng bộ trong yêu cầu (vài giây); không ghi gì vào CSDL hay cây tệp.
    Đường dẫn vùng tạm bỏ khỏi nhật ký; dòng "Dung lượng địa bàn" thay bằng số của máy chủ (_dung_luong)."""
    if store is None:
        raise ApiError(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp — đặt TRUNG_TAM_KHO_TEP.')
    ts = step1_params(session, locality, store, type='phan_loai', **{_STEP1_ENTER[k]: enter.get(k, '') for k in ('dot', 'moi', 'cu', 'da_xu_ly', 'da_xu_ly_sheet')},
                        already_work_locality=bool(enter.get('da_lam_dia_ban')))
    if not _STEP0_SLOTS.acquire(timeout=60):
        raise ApiError(503, 'ban', 'Máy chủ đang chạy Bước 0 cho người khác — bấm lại sau ít phút.')
    try:
        with tempfile.TemporaryDirectory(prefix='banin_buoc0_') as temp:
            root = Path(temp)
            locality_code, locality_id = locality.ma, locality.id
            change_number, folder = build_step0_area(session, store, root, locality, ts)
            total = _capacity(session, locality_id)
            session.rollback()                                    # nhả kết nối CSDL trong lúc script chạy
            DB.return_slot(session)                                 # … và chỗ của cổng: script chạy lâu không chiếm chỗ của yêu cầu khác
            started = time.monotonic()
            ma, log = run(root, locality_code, change_number)
            seconds = round(time.monotonic() - started)
    finally:
        _STEP0_SLOTS.release()
    for path in (folder, root):                                # đường dẫn trong vùng tạm → tính từ thư mục địa bàn ("dot/p1")
        for text_value in dict.fromkeys((str(path), str(path).replace('\\', '/'))):
            log = log.replace(text_value + '\\', '').replace(text_value + '/', '').replace(text_value, '')
    row = []
    for d in log.splitlines():
        if d.startswith('[1] Công cụ'):
            d = re.sub(r', thư mục dự án .*\)$', ')', d)                 # thư mục cài đặt của máy chủ: không cho người dùng xem
        elif d.strip().startswith('✓ Dung lượng địa bàn'):
            d = (d[:len(d) - len(d.lstrip())] + f'✓ Dung lượng địa bàn {locality_code} trên máy chủ: đầu vào {_has_value(total["dau_vao/"])}, các phiên '
                 f'{_has_value(total["dot/"])}, bản đồ {_has_value(total["ban_do/"])}')
        row.append(d)
    log = '\n'.join(row)
    summary = log_summary(log)
    result_text = [d.strip() for d in row if d.strip().startswith('✅')]
    return {'nhan': STEP0_LABEL, 'ma_thoat': ma, 'giay': seconds, 'nhat_ky': log_line(log), 'dong_loi': summary['dong_loi'][-3:],
            'dong_ket_qua': result_text[-1:], 'so_loi': sum(1 for d in row if d.startswith('   ✗')),
            'so_canh_bao': sum(1 for d in row if d.strip().startswith('⚠'))}


# ------------------------------------------------------------------------------------------------------------ nhật ký chạy trực tiếp
# 17/11/2026: máy thợ gửi dần nhật ký của script trong lúc chạy (theo lô, kèm lần gia hạn — trung_tam/tho.GiuViec), máy chủ giữ phần đuôi
# có trần ở cột viec.nhat_ky_truc_tiep; trang web xem bằng LogView.vue như khối Log của trang trên máy. Máy thợ bản cũ không gửi: trang chỉ
# thấy nhật ký khi việc xong (ket_qua) như trước.
CAP_LOG_LINE = 1000                # dòng giữ lại trên máy chủ cho một việc
LOG_CHAR_LIMIT = 200_000            # tổng số ký tự giữ lại
CAP_ROW_ONE_BATCH = 500                  # = trung_tam/tho.TRAN_LO_NHAT_KY — dòng một lần gửi
LOG_LINE_CHAR_LIMIT = 2000


def write_log_direct(session, user, job_id, time_receive, first, row, lease_seconds=JOBS.DEFAULT_LEASE_SECONDS, progress=None, notice=None):
    """Máy thợ đang giữ việc gửi một lô dòng nhật ký (dòng `dau` trở đi, đánh số từ 1 theo lần nhận) — kiêm gia hạn như POST …/gia-han
    (409 mat_viec khi không còn giữ). Lô gửi lại (lỗi mạng) thì bỏ phần đã có; lô hụt dòng (máy thợ bỏ bớt khi dồn quá trần) thì phần đuôi
    bắt đầu lại từ một dòng "…" — số thứ tự các dòng luôn liền nhau. Giữ ≤ TRAN_DONG_NHAT_KY dòng / TRAN_KY_TU_NHAT_KY ký tự cuối. Không phát sự kiện cho nhật ký. → Viec."""
    v = JOBS.extend_lease(session, user.device.id if user else None, job_id, time_receive, lease_seconds, progress, notice)   # ai None: máy chủ (buoc_1.py)
    old = v.nhat_ky_truc_tiep if isinstance(v.nhat_ky_truc_tiep, dict) else {}
    total, items = int(old.get('tong') or 0), list(old.get('dong') or [])
    new = [str(d)[:LOG_LINE_CHAR_LIMIT] for d in row]
    if first <= total:                                     # gửi lại: bỏ phần đã nhận
        new, first = new[total - first + 1:], total + 1
    if not new:
        return v
    if first > total + 1:                                  # lô hụt dòng: phần đuôi bắt đầu lại từ một dòng "…" (mang số dau - 1)
        items = [f'… ({first - total - 1} dòng nhật ký không gửi kịp — máy thợ bỏ bớt khi in quá nhanh)']
    items += new
    total = first + len(new) - 1
    items = items[-CAP_LOG_LINE:]
    chars = sum(len(d) for d in items)
    bo = 0
    while chars > LOG_CHAR_LIMIT and bo < len(items) - 1:
        chars -= len(items[bo])
        bo += 1
    v.nhat_ky_truc_tiep = {'tong': total, 'dong': items[bo:]}
    session.flush()
    return v


def read_log_direct(v, after=0):
    """Nhật ký của một việc cho LogView của bản web → {'nguon': 'truc_tiep' (máy thợ đang / đã gửi dần) | 'ket_qua' (việc xong: nhật ký
    cuối trong ket_qua — máy thợ bản cũ, hay việc đã xong) | '' (chưa có), 'tong', 'dau' (số của dòng đầu còn giữ), 'dong' [{so, chu,
    lop}] (chỉ dòng số > sau), 'trang_thai', 'tien_do', 'thong_bao'}."""
    audit_entry = v.nhat_ky_truc_tiep if isinstance(v.nhat_ky_truc_tiep, dict) else {}
    result = v.ket_qua if isinstance(v.ket_qua, dict) else {}
    chu = '\n\n'.join(x for x in (result.get('canh_bao'), result.get('nhat_ky'), result.get('nhat_ky_chay')) if isinstance(x, str) and x)
    if audit_entry.get('dong') and (v.trang_thai in JOBS.OPEN or not chu):     # việc đã kết thúc: nhật ký cuối (đủ tới dòng chót) nếu có
        items, total, source = list(audit_entry['dong']), int(audit_entry.get('tong') or 0), 'truc_tiep'
    else:
        items = chu.splitlines()
        total, source = len(items), 'ket_qua' if items else ''
    first = total - len(items) + 1
    from_value = max(int(after) + 1, first)
    return {'nguon': source, 'tong': total, 'dau': first, 'dong': log_line(items[from_value - first:], from_value), 'trang_thai': v.trang_thai,
            'tien_do': v.tien_do, 'thong_bao': v.thong_bao}


def queue_read_map(session, user, locality, bo, dgn=(), overwrite=False, sheet_count=''):
    """Xếp việc đọc bản đồ của bộ `bo` (xuat_ban_do.py --bo, MicroStation ở máy thợ). .dgn lấy từ cây tệp `dau_vao/ban_do/<bộ>/` (dgn:
    chỉ các file này, đường dẫn trong thư mục địa bàn; rỗng = mọi .dgn của bộ; so_to: --to của đúng một file — trang Quản trị → Bộ bản đồ
    đã kiểm). Bộ phải có trên máy chủ (danh sách bộ — GĐ4) → Viec."""
    from trung_tam import tep_dia_ban as TDB
    if session.execute(select(MODELS.MapSet.id).where(MODELS.MapSet.dia_ban_id == locality.id, MODELS.MapSet.ma == bo,
                                                MODELS.MapSet.bo_luc.is_(None))).scalar() is None:
        raise ApiError(422, INVALID_DATA, f'Chưa có bộ bản đồ "{bo}" trên máy chủ — quản trị viên đẩy danh sách bộ lên trước.', truong='bo')
    present = [d for d in TDB.read(session, locality.id, f'dau_vao/ban_do/{bo}/') if d.lower().endswith('.dgn')]
    if dgn:
        missing = [d for d in dgn if d not in present]
        if missing:
            raise ApiError(422, 'chua_co_tep', f'Máy chủ chưa có file {", ".join(missing[:5])} của bộ — đưa file lên trước.', truong='dgn')
    elif not present:
        raise ApiError(422, 'chua_co_tep', f'Bộ "{bo}" chưa có file .dgn nào trên máy chủ — báo quản trị viên đưa file .dgn của bộ lên trước.',
                     truong='bo')
    ts = {'bo': bo, 'dgn': list(dgn or ()), 'ghi_de': bool(overwrite), **({'so_to': str(sheet_count)} if sheet_count else {})}
    return JOBS.create(session, user.user.id, locality.id, KIND_MAP, ts, None, f'ban_do:{bo}')


def plan(session, v):
    """Kế hoạch của việc chạy script → {'script', 'doi_so' (DAT thay bằng thư mục địa bàn trong vùng tạm), 'keo' [đường dẫn], 'day'
    [tiền tố]}."""
    from trung_tam import tep_dia_ban as TDB
    cfg, _, _ = BOOKS.error()
    ts = v.tham_so or {}
    if v.loai == KIND_MAP:
        bo = ts['bo']
        dgn = list(ts.get('dgn') or ()) or [d for d in TDB.read(session, v.dia_ban_id, f'dau_vao/ban_do/{bo}/') if d.lower().endswith('.dgn')]
        pull = dgn + ([] if ts.get('ghi_de') else [d for d in TDB.read(session, v.dia_ban_id, f'ban_do/{bo}/') if d.endswith('.json')
                                                    and '/raw/' not in d])
        change_number = (['--bo', bo, '--dgn', *(f'{LOCALITY_PLACEHOLDER}/{d}' for d in dgn)] + (['--ghi-de'] if ts.get('ghi_de') else [])
                  + (['--to', str(ts['so_to'])] if ts.get('so_to') else []))
        return {'script': 'xuat_ban_do.py', 'doi_so': change_number, 'keo': pull, 'day': [f'ban_do/{bo}/'], 'bo_qua': ['*/raw/*', '*.pid']}
    if v.loai != KIND_STEP1:
        raise ApiError(422, INVALID_DATA, 'Việc này không chạy trên cây tệp.')
    classification = f'dot/{ts["dot"]}/phan_loai/'
    pull = list(TDB.read(session, v.dia_ban_id, classification))                # kết quả cũ: tách theo thôn đọc lại; phân loại ghi đè đúng file
    change_number = ['--dot', ts['dot']]
    if ts['kieu'] == 'phan_loai':
        for name, present in (('moi', '--moi'), ('cu', '--cu'), ('da_xu_ly', '--da-xu-ly')):
            if ts.get(name):
                pull.append(ts[name])
                change_number += [present, f'{LOCALITY_PLACEHOLDER}/{ts[name]}']
        if ts.get('da_xu_ly_sheet') and ts.get('da_xu_ly'):
            change_number += ['--da-xu-ly-sheet', ts['da_xu_ly_sheet']]
        if ts.get('da_lam_dia_ban') and (ng := BOOKS.read_done(session, v.dia_ban_id)[1]) is not None:
            # danh sách đã làm của địa bàn: gói vùng tạm dựng lại Biểu 1 từ CSDL ở dau_vao/excel/<tên file> (bo_chay.dung_dia_ban)
            change_number += ['--da-xu-ly', f'{LOCALITY_PLACEHOLDER}/dau_vao/excel/{ng.ten}', '--da-xu-ly-sheet', ng.sheet]
        if ts.get('tdp'):
            change_number += ['--tdp', ts['tdp']]
        pull += list(TDB.read(session, v.dia_ban_id, f'ban_do/{cfg.MAP_JOURNAL_FILE}'))     # quy chủ đã ghi: Bước 1 áp lại sau khi dựng file
    else:
        change_number += ['--tach-theo-thon-cu' if ts['kieu'] == 'tach_thon_cu' else '--tach-theo-thon']
        if ts.get('loc_chu', 'tat_ca') != 'tat_ca':
            change_number += ['--loc-chu', ts['loc_chu']]
    return {'script': '1_process_land_data.py', 'doi_so': change_number, 'keo': list(dict.fromkeys(pull)), 'day': [classification], 'bo_qua': []}


def build_step_package(session, v, root):
    """Gói vùng tạm của việc chạy script: cây data/ của địa bàn (dia_ban.json, thon.json, Biểu 1) + _tho.json {tham_so, ma_dia_ban,
    dia_ban_id, script, doi_so, day, thu_muc_dia_ban (tương đối goc), tep [{duong (tương đối goc), sha256, co}], truoc {đường dẫn
    trong địa bàn: sha256 lúc kéo}}. Đồng thời ghi _tho.json vào goc."""
    from trung_tam import tep_dia_ban as TDB
    root = Path(root)
    locality = session.get(MODELS.Locality, v.dia_ban_id)
    dd = STEP_RUNNER.build_locality(session, root, locality)
    folder = Path(dd['LOCALITY_PATH']).parent
    kh = plan(session, v)
    file_entry, before = [], {}
    for path in kh['keo']:
        r = TDB.one_file(session, locality.id, path)
        if r is None:
            continue
        file_entry.append({'duong': (folder / path).relative_to(root).as_posix(), 'sha256': r[1], 'co': r[2]})
        before[path] = r[1]
    worker = {'viec_id': v.id, 'tham_so': v.tham_so, 'ma_dia_ban': locality.ma, 'dia_ban_id': locality.id, 'script': kh['script'],
           'doi_so': kh['doi_so'], 'day': kh['day'], 'bo_qua': kh['bo_qua'], 'thu_muc_dia_ban': folder.relative_to(root).as_posix(), 'tep': file_entry, 'truoc': before}
    (root / FILE_WORKER).write_text(json.dumps(worker, ensure_ascii=False), encoding='utf-8')
    return worker


def apply_file_result(session, user, job_id, time_receive, all_file, result, store=None):
    """Máy thợ (ai None: máy làm việc của máy chủ — Bước 1, trung_tam/buoc_1.py) báo xong việc chạy script: kiểm máy còn giữ việc, file nằm trong phạm vi đẩy của kế hoạch, ghi vào cây tệp (xung đột thì
    sang tên khác), nhật ký + sự kiện `tep_dia_ban`, Bước 1 phân loại thì ghi kết quả của phiên vào bảng phan_loai_thua
    (ghi_phan_loai_sau_buoc_1), xếp luôn Bước 2 (xep_buoc_2_sau_buoc_1) và việc đẩy dữ liệu khi có máy thợ nhận
    (xep_day_len_sau_buoc_1, 28/11/2026), báo xong — một giao dịch. Việc Bước 1 thêm `dong_thong_ke` /
    `dong_loi` (tom_tat_nhat_ky) vào kết quả cho khung kết quả của trang. cac_tep [(đường dẫn, sha256, số byte, sha256 lúc kéo)]."""
    from trung_tam import tep_dia_ban as TDB
    tb = user.device.id if user else None
    v = JOBS._held(session, tb, job_id, time_receive)
    push = plan(session, v)['day']
    for path, *_ in all_file:
        if not any(SCAN_RECORDS.normalize_path(path).startswith(p) for p in push):
            raise ApiError(422, INVALID_DATA, f'File {path} nằm ngoài phạm vi kết quả của việc này.', truong='tep')
    written = TDB.write_result(session, v.dia_ban_id, all_file, user.user.id if user else None, v.id)
    summary = {**written, 'tep': sorted(SCAN_RECORDS.normalize_path(d) for d, *_ in all_file)}
    if v.loai == KIND_MAP:
        summary['to'] = apply_map_sheet(session, user, v, store, all_file)
    if all_file:
        AUDIT_LOG.write(session, user, 'tho_tep', 'dia_ban', v.dia_ban_id, after={'viec_id': v.id, **summary}, locality_id=v.dia_ban_id)
        SYNC.emit(session, 'sua', 'tep_dia_ban', v.dia_ban_id, v.dia_ban_id, {'viec_id': v.id, **summary})
    if v.loai == KIND_STEP1:
        summary.update({k: x for k, x in log_summary((result or {}).get('nhat_ky')).items() if k not in (result or {})})
    if v.loai == KIND_STEP1 and (v.tham_so or {}).get('kieu') == 'phan_loai' and not (result or {}).get('ma_thoat'):
        summary['phan_loai'] = write_classification_after_step1(session, user, v, store)
        summary['buoc_2'] = queue_step2_after_step1(session, user, v)
        if (d := queue_push_up_after_step1(session, user, v)) is not None:
            summary['day_len'] = d
    return JOBS.done(session, tb, job_id, time_receive, {**(result or {}), **summary})


def log_summary(log):
    """Nhật ký một lần chạy script → {'dong_thong_ke': [dòng sau ✅ cuối], 'dong_loi': [≤ 3 dòng ✗ cuối]} cho khung kết quả của trang —
    đọc bằng tien_trinh.summarize_log và thong_bao.message_from_log_line như khung kết quả của giao diện trên máy (ui/api/chay_buoc.ket_qua). Bỏ dòng
    📁 / 📄 (đường dẫn trong vùng tạm của máy thợ — trang đã có bảng file kết quả)."""
    REVIEW.error()
    from core import thong_bao, tien_trinh
    status = tien_trinh.summarize_log(log or '')
    return {'dong_thong_ke': [d for d in status['ket_qua'][1:] if not d.startswith(('📁', '📄'))],
            'dong_loi': list(dict.fromkeys(c for c in map(thong_bao.message_from_log_line, status['loi']) if c))}


def write_classification_after_step1(session, user, v, store):
    """Bước 1 phân loại `v` vừa xong → kết quả của phiên vào bảng phan_loai_thua (trang Tiến độ, trang Bản đồ và app điện thoại đọc bảng
    này), trong cùng giao dịch với báo xong. Làm như lệnh đẩy của máy quản trị (ban_do.doc_may → ap_phan_loai): đọc PHAN_LOAI_DAT.xlsx
    của phiên trong cây tệp bằng BD.load_step1, TDP lấy ở phan_loai.json của phiên (paths.tdp_from_log; không có thì tham_so.tdp), rồi THAY
    phần của TDP đó — phiên vừa chạy là phiên Bước 1 mới nhất của TDP nên đứng đầu (thu_tu_tdp 0, như paths.list_tdp), các TDP khác và
    quy chủ đã đẩy (quy_chu_thua) giữ nguyên, ghi lại bằng chính ap_phan_loai. Tách theo thôn / thôn cũ / lọc chủ không qua đây (không
    đổi danh sách phân loại). → {'so_thua', 'tdp', 'phien', 'canh_bao_nham_so_thua'} (hậu kiểm #1115 luôn có trong kết quả;
    nhật ký/sự kiện tho_buoc_1 chỉ mang canh_bao_nham_so_thua ở cấp ngoài khi so > 0, như các đường import bản đồ/phân loại khác); không đọc được file → {'loi': câu} (việc vẫn xong, bảng giữ như cũ)."""
    from trung_tam import ban_do as BDT
    from trung_tam import tep_dia_ban as TDB
    BD, cfg, paths = BDT.error()
    batch = v.tham_so['dot']
    folder = f'dot/{batch}/phan_loai/'
    file_entry = TDB.one_file(session, v.dia_ban_id, folder + cfg.CLASSIFICATION_FILE)
    if file_entry is None or store is None:
        return {'loi': 'Máy chủ không có danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi.'}
    try:
        row = BD.load_step1(store.open_file(file_entry[1]))
    except Exception:                                  # noqa: BLE001 — file hỏng kiểu nào cũng không được làm hỏng lượt báo xong của máy thợ
        logger.exception('việc %s: không đọc được danh sách phân loại phiên %s', v.id, batch)
        return {'loi': 'Không đọc được danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi.'}
    tdp = ''
    if (log := TDB.one_file(session, v.dia_ban_id, folder + 'phan_loai.json')) is not None:
        try:
            tdp = paths.tdp_from_log(json.loads(Path(store.open_file(log[1])).read_text(encoding='utf-8')))[0]
        except (OSError, ValueError, AttributeError):
            pass
    tdp = tdp or (v.tham_so.get('tdp') or '')
    db = session.get(MODELS.Locality, v.dia_ban_id)
    session.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'phan_loai:{db.id}'})    # hai phiên xong cùng lúc: lần lượt
    other = {}
    for t, session_code, ma, value in session.execute(
            select(MODELS.ParcelClassification.tdp, MODELS.ParcelClassification.phien, MODELS.ParcelClassification.ma_to_thua, MODELS.ParcelClassification.gia_tri)
            .where(MODELS.ParcelClassification.dia_ban_id == db.id).order_by(MODELS.ParcelClassification.thu_tu_tdp, MODELS.ParcelClassification.id)):
        if cfg.normalize_tdp(t) != cfg.normalize_tdp(tdp):
            other.setdefault(t, {'tdp': t, 'phien': session_code, 'dong': {}})['dong'][ma] = value
    owner_fix = dict(session.execute(select(MODELS.ParcelOwnerAssignment.ma_to_thua, MODELS.ParcelOwnerAssignment.gia_tri).where(MODELS.ParcelOwnerAssignment.dia_ban_id == db.id)).all())
    BDT.apply_classification(session, db, [{'tdp': tdp, 'phien': batch, 'dong': row}, *other.values()], owner_fix)
    warnings = BDT.mismatch_warning_parcel_number(session, db)     # hậu kiểm nhầm số thửa (#1115) với phân loại vừa ghi
    result = {'so_thua': len(row), 'tdp': tdp, 'phien': batch, 'canh_bao_nham_so_thua': warnings}
    BDT.notify_change(session, user, db, 'tho_buoc_1', {'phan_loai': {k: result[k] for k in ('so_thua', 'tdp', 'phien')}, 'viec_id': v.id,
                                              **({'canh_bao_nham_so_thua': warnings} if warnings['so'] else {})})
    return result


def queue_step2_after_step1(session, user, v):
    """Bước 1 phân loại `v` vừa xong → xếp luôn Bước 2 (thêm thửa của phiên vào sổ theo dõi — trung_tam/buoc_2.py) trong cùng giao dịch
    với báo xong; người xếp là người đã xếp Bước 1 (người dùng chốt 16/11/2026, không còn nút "Thêm thửa từ Bước 1"). Tách theo thôn /
    thôn cũ không xếp (không đổi danh sách phân loại của phiên); script Bước 1 thoát lỗi mà vẫn ra file (ket_qua.ma_thoat ≠ 0) cũng
    không. → {'viec_id', 'moi'} (moi False: dùng việc Bước 2 đang chờ của phiên), hoặc None khi phiên không có danh sách phân loại
    trên máy chủ."""
    from trung_tam import buoc_2 as B2
    from trung_tam import tep_dia_ban as TDB
    batch = v.tham_so['dot']
    if TDB.one_file(session, v.dia_ban_id, B2.source_path(batch)) is None:
        return None
    b2, new = B2.arrange(session, v.nguoi_tao_id, v.dia_ban_id, batch)
    if new:
        AUDIT_LOG.write(session, user, 'them', 'viec', b2.id, after={'loai': b2.loai, 'tham_so': b2.tham_so, 'sau_viec': v.id}, locality_id=v.dia_ban_id)
    return {'viec_id': b2.id, 'moi': new}


# ------------------------------------------------------------------------------------------------------------ đẩy dữ liệu từ máy quản trị
# 28/11/2026 (docs/ke-hoach-cai-thien.md CN-4): trang Tiến độ chỉ đủ số khi máy quản trị đã chạy lệnh đẩy (trung_tam/day_len.py — sổ bàn
# giao, sổ đơn, bản đồ, báo cáo đã xuất… nằm ở data/ của máy đó). Việc `day_len` nhắm một MÁY THỢ báo nhận loại này và có dữ liệu của
# địa bàn (máy thợ chỉ báo khi máy nó chạy có data/<tỉnh>/<xã>/thon.json, kèm danh sách mã đó — trung_tam/tho.py) — máy thợ chạy
# `python -m trung_tam.day_len <mã> --may-chu <địa chỉ của nó> --keo-khai-bao` trên dữ liệu của chính máy đó, bằng phiên app Bá Nin đã
# đăng nhập ở máy (như chạy tay). Quản trị viên xếp bằng nút ở trang Tiến độ (đẩy cả bản đồ); Bước 1 phân loại xong thì máy chủ tự xếp
# (xep_day_len_sau_buoc_1, không đẩy bản đồ) khi có máy thợ nhận.
KIND_PUSH_UP = 'day_len'
UPLOAD_LOCK_KEY = 'day_len'                # một việc đẩy dữ liệu mở mỗi địa bàn


def worker_push_up(session, ma, user_id=None, machine_name=''):
    """Máy thợ đang chạy (hỏi việc trong PHUT_HOAT_DONG phút) có báo nhận việc `day_len` và có dữ liệu của địa bàn `ma` (thong_tin.dia_ban —
    máy thợ báo các data/<tỉnh>/<xã>/thon.json của nó) → ThietBi | None: cùng tên máy `ten_may` trước, rồi máy thợ của người `nguoi_id`,
    rồi máy dùng gần nhất."""
    k = (machine_name or '').strip().casefold()
    all_items = [tb for tb in session.execute(select(MODELS.Device).where(MODELS.Device.loai == 'tho', MODELS.Device.thu_hoi_luc.is_(None))
                                      .order_by(MODELS.Device.dung_cuoi_luc.desc(), MODELS.Device.id.desc())).scalars()
           if isinstance(status := tb.thong_tin or {}, dict) and KIND_PUSH_UP in (status.get('loai') or []) and ma in (status.get('dia_ban') or [])
           and _is_active(tb)]
    all_items.sort(key=lambda tb: (not (k and k in _device_name(tb)), tb.nguoi_dung_id != user_id))
    return all_items[0] if all_items else None


def queue_push_up(session, user, locality, machine_name=''):
    """Quản trị viên xếp việc đẩy dữ liệu của địa bàn từ máy quản trị (nút ở trang Tiến độ) → Viec — đẩy cả bản đồ của máy. Chưa có máy
    thợ nhận (có dữ liệu của địa bàn) → 409 chua_co_may_tho; đang có việc đẩy mở ở địa bàn → 409 da_co (viec.tao)."""
    tb = worker_push_up(session, locality.ma, user.user.id, machine_name)
    if tb is None:
        raise ApiError(409, NOT_YET_HAS_WORKER_MACHINE, 'Chưa có máy thợ nào nhận việc đẩy dữ liệu đang chạy — máy thợ trên máy quản trị (máy có thư mục '
                     f'data/{locality.ma}/) tự nhận khi chạy bản mới; bật: {START_WORKER_MESSAGE}.')
    return JOBS.create(session, user.user.id, locality.id, KIND_PUSH_UP, {'ma': locality.ma, 'may_tho': tb.id}, None, UPLOAD_LOCK_KEY)


def queue_push_up_after_step1(session, user, v):
    """Bước 1 phân loại `v` vừa xong → xếp việc đẩy dữ liệu (người xếp = người đã xếp Bước 1, tham_so.tu_dong) khi có máy thợ nhận
    có dữ liệu của địa bàn, trong cùng giao dịch với báo xong. → {'viec_id', 'moi'} (moi False: dùng việc đẩy đang mở), hoặc None khi
    không có máy thợ nhận. Việc tự xếp KHÔNG đẩy bản đồ (tham_so.bo_qua_ban_do → day_len --bo-qua-ban-do): bộ bản đồ gốc từ máy quản trị
    chưa mang dấu sửa trên web, đẩy lên có thể bỏ tờ vừa đọc DGN trên web / thay tờ đọc lại bằng bản cũ của máy (ban_do.py)."""
    db = session.get(MODELS.Locality, v.dia_ban_id)
    tb = worker_push_up(session, db.ma)
    if tb is None:
        return None
    try:
        d = JOBS.create(session, v.nguoi_tao_id, db.id, KIND_PUSH_UP, {'ma': db.ma, 'may_tho': tb.id, 'tu_dong': True, 'bo_qua_ban_do': True},
                  None, UPLOAD_LOCK_KEY)
    except ApiError as e:
        if e.code != 'da_co':
            raise
        return {'viec_id': e.detail['hien_tai']['id'], 'moi': False}
    AUDIT_LOG.write(session, user, 'them', 'viec', d.id, after={'loai': d.loai, 'tham_so': d.tham_so, 'sau_viec': v.id}, locality_id=v.dia_ban_id)
    return {'viec_id': d.id, 'moi': True}


# ------------------------------------------------------------------------------------------------------------ đổi tên theo mã GCN
# Người dùng chốt 15/11/2026: thư mục PDF quét (có khi hàng trăm GB) nằm ở MÁY THỢ, không tải lên máy chủ. Máy thợ khai các thư mục gốc
# (tho.py --thu-muc-doi-ten) và báo danh sách thư mục con lên (thiet_bi.thong_tin); người dùng chọn một thư mục trên app → việc
# `doi_ten_doc` nhắm đúng máy đó (tham_so.may_tho) đọc mã, trả kế hoạch + ảnh cắt dòng mã; người dùng duyệt / sửa mã → việc `doi_ten_doi`
# đổi tên tại chỗ, trả kết quả từng file. Lõi đọc / đổi là scripts/doi_ten_gcn.py (như trang Đổi tên theo mã GCN trên máy).
KIND_RENAME_READ, KIND_RENAME_CHANGE = 'doi_ten_doc', 'doi_ten_doi'


def save_info(session, user, info):
    """Máy thợ báo thông tin của nó (loại việc nhận, thư mục đổi tên, tên máy) → lưu vào thiet_bi.thong_tin (chỉ khi đổi). Tên máy /
    tình trạng 9router nó báo lúc hỏi việc (luu_trang_thai) giữ lại khi lần báo này không mang."""
    tb = session.get(MODELS.Device, user.device.id)
    old = tb.thong_tin or {}
    info = {**{k: old[k] for k in ('ten_may', 'ten_may_nb', 'llm') if k in old}, **{k: v for k, v in info.items() if v is not None}}
    if tb.thong_tin != info:
        tb.thong_tin = info
        session.flush()
    return tb


def rename_worker_machines(session):
    """Máy thợ còn hiệu lực có thư mục đổi tên → [{id, ten, dung_cuoi_luc, folder: [{goc, con: [{ten, so_pdf}]}]}]."""
    return [{'id': tb.id, 'ten': tb.ten, 'dung_cuoi_luc': tb.dung_cuoi_luc.isoformat(), 'thu_muc': (tb.thong_tin or {}).get('thu_muc_doi_ten') or []}
            for tb in session.execute(select(MODELS.Device).where(MODELS.Device.loai == 'tho', MODELS.Device.thu_hoi_luc.is_(None))
                                    .order_by(MODELS.Device.id)).scalars()
            if (tb.thong_tin or {}).get('thu_muc_doi_ten')]


def _absolute_path(d):
    """Đường dẫn thư mục quản trị viên gõ / chọn trên máy của họ → chuỗi đã gọn; không phải đường dẫn tuyệt đối (ổ đĩa, máy trong mạng,
    /…) → 422. Máy thợ tự kiểm lại (thư mục có thật, việc do chính chủ máy thợ xếp) — tho.thu_muc_viec."""
    d = (d or '').strip().strip('"').strip()
    if not d or len(d) > 1000 or any(ord(c) < 32 for c in d) or not (PureWindowsPath(d).is_absolute() or PurePosixPath(d).is_absolute()):
        raise ApiError(422, INVALID_DATA, r'Đường dẫn thư mục phải đầy đủ, ví dụ D:\Quét\Thôn A.', truong='duong_dan')
    return d


def queue_rename(session, user, locality, kind, worker_machine, root, folder='', llm=False, gcn=False, parallel=2, edit=None, read_again=False, path='',
                machine_name=''):
    """Xếp việc đọc mã (`doi_ten_doc`) / đổi tên (`doi_ten_doi`) cho thư mục `<goc>/<folder>` ở máy thợ `may_tho`. Máy thợ không còn / không
    khai thư mục đó → 422. Một thư mục một việc mở (khoa_trung theo máy + thư mục: không đổi tên khi đang đọc). doc_lai (chỉ việc đọc):
    Đọc lại từ đầu — máy thợ bỏ kết quả máy đọc đã nhớ của thư mục rồi đọc lại, mã đã duyệt được giữ.
    18/11/2026: paths — thư mục BẤT KỲ trên máy của quản trị viên (chỉ quản trị viên, 403): việc nhắm máy thợ của chính họ (may_tho
    của họ, không thì máy thợ cùng ten_may / đang chạy — chon_may_tho), máy thợ chỉ nhận khi chính chủ nó xếp. llm (Đối chiếu bằng model
    OCR — gọi 9router): chỉ quản trị viên, và chỉ trên máy thợ của chính họ (422 nếu máy thợ chọn là của người khác)."""
    if llm and kind == KIND_RENAME_READ:
        check_llm_permission(user, 'Đối chiếu bằng model OCR (gọi 9router) chỉ quản trị viên bật được — tắt công tắc đó rồi bấm Đọc mã.')
    if path:
        check_llm_permission(user, 'Chọn thư mục bất kỳ trên máy chỉ quản trị viên làm được — chọn thư mục máy thợ đã khai.')
        path = _absolute_path(path)
        if worker_machine:
            tb = session.get(MODELS.Device, worker_machine)
            if tb is None or tb.loai != 'tho' or tb.thu_hoi_luc is not None or tb.nguoi_dung_id != user.user.id:
                raise ApiError(422, INVALID_DATA, 'Thư mục trên máy chỉ đổi tên được ở máy thợ của chính bạn.', truong='may_tho')
        else:
            tb, message = choose_worker_machine(session, user.user.id, machine_name)
            if tb is None:
                raise ApiError(409, NOT_YET_HAS_WORKER_MACHINE, message)
        participate_number = {'may_tho': tb.id, 'goc': '', 'thu_muc': '', 'duong_dan': path, 'gcn': bool(gcn)}
        key = f'doi_ten:{tb.id}:@{hashlib.sha256(path.casefold().encode()).hexdigest()[:24]}'
    else:
        tb = session.get(MODELS.Device, worker_machine)
        if tb is None or tb.loai != 'tho' or tb.thu_hoi_luc is not None:
            raise ApiError(422, INVALID_DATA, 'Không có máy thợ này (hoặc đã bị thu hồi).', truong='may_tho')
        bases = {g['goc']: g for g in (tb.thong_tin or {}).get('thu_muc_doi_ten') or ()}
        if root not in bases:
            raise ApiError(422, INVALID_DATA, f'Máy thợ "{tb.ten}" không khai thư mục "{root}".', truong='goc')
        folder = (folder or '').strip().strip('/').strip(chr(92))
        if folder and folder not in {c['ten'] for c in bases[root].get('con') or ()}:
            raise ApiError(422, INVALID_DATA, f'Thư mục "{root}" trên máy thợ không có thư mục con "{folder}".', truong='thu_muc')
        participate_number = {'may_tho': tb.id, 'goc': root, 'thu_muc': folder, 'gcn': bool(gcn)}
        key = f'doi_ten:{tb.id}:{root}/{folder}'
    if llm and kind == KIND_RENAME_READ and tb.nguoi_dung_id != user.user.id:
        raise ApiError(422, INVALID_DATA, f'Đối chiếu bằng model OCR chỉ chạy trên máy thợ của chính bạn (9router của máy bạn) — "{tb.ten}" là máy '
                     'thợ của người khác; tắt công tắc đó hoặc chọn máy thợ của bạn.', truong='llm')
    if kind == KIND_RENAME_READ:
        participate_number.update(llm=bool(llm), song_song=max(1, min(int(parallel or 1), 8)), **({'doc_lai': True} if read_again else {}))
    else:
        participate_number['sua'] = {str(k): {kk: vv for kk, vv in (v or {}).items() if kk in ('ma', 'doi')} for k, v in (edit or {}).items()}
    return JOBS.create(session, user.user.id, locality.id, kind, participate_number, None, key)


def rename_plan(v, gcn=False, edit=None):
    """Kế hoạch đổi tên của việc đọc mã / đổi tên đã xong `v`, tính lại theo ô sửa trên bảng (`sua` {khóa dòng: {ma?, doi?}}) và kiểu tên
    (`gcn`) bằng đúng lõi scripts/doi_ten_gcn.py (recalculate: trùng tên mới, mã gõ sai dạng, file trùng mã chuyển vào _trung — như trang
    trên máy tính lại ở /api/doi-ten/ke-hoach). Thư mục nằm ở máy thợ, nên dựng từ các dòng kế hoạch máy thợ đã trả (chúng mang đủ khóa
    NEN của lõi) + tên đang có trong _trung. → {bang: [dòng bảng], summary, chu_thich, se_doi, so_tach, xem_truoc}. Việc chưa có kế
    hoạch → 409 chua_co_ke_hoach; kết quả của máy thợ bản trước 17/11/2026 (dòng thiếu khóa NEN) → 409 may_tho_cu."""
    from trung_tam import ra_soat as RS
    REVIEW.error()
    import doi_ten_gcn as dt
    result = v.ket_qua or {}
    base_rows = result.get('ke_hoach')
    if v.loai not in (KIND_RENAME_READ, KIND_RENAME_CHANGE) or v.trang_thai != 'xong' or not isinstance(base_rows, list):
        raise ApiError(409, 'chua_co_ke_hoach', 'Việc này chưa có kế hoạch đổi tên — bấm Đọc mã.')
    if any(not isinstance(d, dict) or any(k not in d for k in dt.BASE_FIELDS) for d in base_rows):
        raise ApiError(409, 'may_tho_cu', 'Kế hoạch này do máy thợ bản cũ lập nên chưa kiểm được trùng tên mới — báo quản trị viên cập nhật máy '
                     'thợ rồi bấm Đọc mã lại.')
    key = {d['khoa'] for d in base_rows}
    kh = dt.recalculate(base_rows, {k: s for k, s in (edit or {}).items() if k in key}, gcn, result.get('trung_da_co') or ())
    table = [{'ten': d['ten'], 'khoa': d['khoa'], 'tach': d['tach'], 'trang': d['trang'], 'ma_may': d['ma_may'], 'anh': d['anh'], 'doi': d['doi'],
             'ma': d['ma'], 'ten_moi': d['ten_moi'], 'tinh_trang': dt.STATUS_NAME[d['tinh_trang']], 'khoa_tt': d['tinh_trang'],
             'ghi_chu': d['ghi_chu'], 'doi_duoc': d['tinh_trang'] in dt.RENAMEABLE} for d in kh]
    return {'bang': table, **dt.plan_summary(kh)}


def apply_map_sheet(session, user, v, store, all_file):
    """Tờ bản đồ máy thợ vừa đọc (ban_do/<bộ>/<tờ>.json trong kết quả) → bảng to_ban_do của GĐ4 bằng chính hàm nhập của GĐ4
    (ban_do.dong_goi_to + ap_to: JSON gọn nén gzip, tờ không đổi thì bỏ). → {'them', 'sua', 'khong_doi', 'loi': [câu],
    'canh_bao_nham_so_thua'} (hậu kiểm #1115 trên các tờ vừa đọc)."""
    from trung_tam import ban_do as BDT
    db = session.get(MODELS.Locality, v.dia_ban_id)
    bo = v.tham_so['bo']
    result = {'them': 0, 'sua': 0, 'khong_doi': 0, 'loi': []}
    sheets = []
    for path, sha256, *_ in all_file:
        p = PurePosixPath(SCAN_RECORDS.normalize_path(path))
        if p.parent.as_posix() != f'ban_do/{bo}' or p.suffix != '.json' or p.stem.startswith('_'):
            continue
        try:
            tj = json.loads(store.open_file(sha256).read_text(encoding='utf-8'))
            sha, base_rows = BDT.pack_sheet(tj)
            result[BDT.apply_sheet(session, db, bo, p.stem, sha, base_rows, BDT.sheet_root(tj))] += 1
            sheets.append((bo, p.stem))
        except (OSError, ValueError, KeyError, TypeError) as e:
            result['loi'].append(f'tờ {p.stem}: {type(e).__name__}')
    session.flush()
    warnings = BDT.mismatch_warning_parcel_number(session, db, sheets)
    if result['them'] or result['sua']:
        BDT.notify_change(session, user, db, 'tho_ban_do', {'bo': bo, 'to': {k: result[k] for k in ('them', 'sua', 'khong_doi')},
                                                  **({'canh_bao_nham_so_thua': warnings} if warnings['so'] else {})})
    return {**result, 'canh_bao_nham_so_thua': warnings}
