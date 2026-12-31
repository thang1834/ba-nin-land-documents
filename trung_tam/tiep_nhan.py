"""Tiếp nhận hồ sơ quét trên máy chủ trung tâm (GĐ6) — thay vùng chờ tiep_nhan/<ngày>/ của máy chủ tiếp nhận 8510 (scripts/may_chu/).
Điện thoại Bá Nin Quét và app ở bất cứ đâu gửi hồ sơ GCN / GT vào đây, không cần máy quản trị bật.

Một bộ quy tắc với máy chủ 8510 (không viết lại): chuẩn hóa ảnh + lời nhắc chất lượng (may_chu/anh.py: normalize_image, score_image), mã dùng
được làm thư mục (ocr/ingest.code_from_folder), phần còn thiếu theo số trang (may_chu/kho_tam.thieu), kiểm lô ba mức (may_chu/batch_check.py),
ghép PDF lúc chuyển (ocr/ingest.merge_pdf), khóa so mã (config.dossier_code_key). JSON một hồ sơ (`ra_ho_so`) cùng tên trường với
`GET /api/ho-so/{id}` của 8510 (`id`, `thon`, `ma`, `can_kiem`, `trang_thai`, `ten_trang_thai`, `rev`, `open_again`, `thieu`, `trang`…) để
hàng gửi của Bá Nin Quét (BaNinSync) dùng nguyên được — `rev` là `phien_ban` của bản ghi.

Trạng thái: dang_chup → (Hoàn tất) cho_chuyen → (Chuyển) da_chuyen | trung | loi_chuyen; hủy được khi chưa chuyển. Sửa mã / đổi thôn đưa
hồ sơ trung / lỗi chuyển về cho_chuyen. Bỏ bước Hoàn tất (20/11/2026, người dùng: "chụp xong kiểm tra không vấn đề là xong rồi"): hồ sơ
đang chụp cũng được kiểm lô và chuyển như hồ sơ chờ chuyển, trừ hồ sơ vừa nhận trang trong YEN_GIAY (dang_nhan — điện thoại có thể còn
gửi tiếp); điện thoại gửi / xóa trang hồ sơ đã chuyển thì tự Thu hồi (OCR lại ở lần Chuyển sau). Lệnh Hoàn tất giữ cho app cũ. Chuyển = ghép "<Mã> - GCN.pdf", "<Mã> - GT.pdf" vào kho tệp rồi xếp một việc OCR mỗi thôn cho máy
thợ (GĐ5) — máy thợ tải hai PDF về dau_vao/ho_so_quet/<thôn>/<Mã>/ và chạy Bước 4 như hồ sơ quét thường."""

import hashlib
import io
import json
import logging
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import cap_dia_ban, dong_bo, khoa_chung, lich_su, nhat_ky, viec
from trung_tam import mo_hinh as M
from trung_tam.kho_tep import NoFile
from trung_tam.loi import ALREADY_EXISTS, INVALID_DATA, NOT_FOUND, INSUFFICIENT_PERMISSION, ApiError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VN_TIME = timezone(timedelta(hours=7))            # ngày nhận / giờ hiện trên trang theo giờ Việt Nam, không theo múi giờ máy chủ
OBJECT = 'tn_ho_so'
JOB_KIND_OCR = 'ocr'                            # việc OCR cho máy thợ (GĐ5) — tham_so: nguon, loai_ho_so, thon, ho_so [{id, ma, tep}];
                                                 # khoa_trung 'ocr:<mã phiên>' (khoa_ocr)
JOB_KIND_COVER = 'doc_bia'                        # đọc mã từ bìa — máy làm việc của máy chủ (hen_doc_bia / lam_doc_bia); tham_so: ho_so_id
JOB_KIND_GT = 'do_gt'                           # dò thẻ trang GT (viec.nen_qua_hang — hen_gt / lam_do_gt); tham_so: ho_so_id, trang_id
JOB_KIND_DELETE_IMAGE = 'xoa_anh'                    # xóa tệp ảnh đã dọn khỏi đĩa (viec.nen_qua_hang — hen_xoa_anh / lam_xoa_anh); tham_so: sha256
STATUS_NAME = {'dang_chup': 'Đang chụp', 'cho_chuyen': 'Chờ chuyển', 'trung': 'Trùng mã', 'loi_chuyen': 'Lỗi chuyển',
                  'da_chuyen': 'Đã chuyển', 'huy': 'Đã hủy'}
WAIT = ('cho_chuyen', 'trung', 'loi_chuyen')      # đã Hoàn tất, chưa chuyển
DONE = ('da_chuyen', 'huy')
QUIET_SECONDS = 120                                   # hồ sơ đang chụp không nhận trang mới chừng này giây: coi như chụp xong, chuyển được
FOLDER_SHARPEN = '.lam_ro_gt'                    # bản làm rõ trang GT trong kho tệp (_duong_lam_ro) — tên chấm: kho_drive.tep_tren_dia bỏ qua
CARD_MISMATCH = 0.08                                  # ảnh (đã nắn) lệch tỉ lệ thẻ 85,6 : 54 dưới 8 %: là tấm thẻ đã cắt (_la_the)
ORIGINAL_CARD_MISMATCH = 0.25                              # trang GT có góc, ảnh nắn lệch tỉ lệ thẻ dưới 25 %: thẻ bị kéo giãn — đưa về tỉ lệ thẻ (_the_bgr)


def error():
    """→ (config, ingest, anh, kho_tam, batch_check) của scripts/ — mã dùng chung với máy chủ tiếp nhận 8510."""
    path = str(PROJECT_ROOT / 'scripts')
    if path not in sys.path:
        sys.path.insert(0, path)
    import config
    from may_chu import anh, kho_tam, kiem_lo
    from ocr import ingest
    return config, ingest, anh, kho_tam, kiem_lo


def mod(name):
    """Một mô-đun may_chu/<ten> của scripts/ (nan, code_suggestion, tripod…) — nạp sys.path qua loi()."""
    import importlib
    error()
    return importlib.import_module(f'may_chu.{name}')


def rust_image():
    """scripts/anh_rust.py: BANIN_ANH_RUST chọn bản Python / Rust cho dò góc, nắn, chiều thẻ, làm rõ thẻ (tắt: gọi thẳng bản Python)."""
    error()
    import anh_rust as m
    return m


def today():
    return datetime.now(VN_TIME).date()


def _hour(time):
    return time.astimezone(VN_TIME).strftime('%H:%M') if time else ''


# ------------------------------------------------------------------------------------------------------------ đọc / JSON
def page_out(t):
    """goc: góc nắn theo ảnh gốc (như lưu); goc_hien: cùng góc theo ảnh đang hiện (đã xoay) — khung Chỉnh 4 góc vẽ lại để chỉnh tiếp."""
    root_show = mod('nan').change_frame(t.goc, t.xoay, draw_root=False) if t.goc else None
    return {'id': t.id, 'loai': t.loai, 'stt': t.stt, 'rong': t.rong, 'cao': t.cao, 'xoay': t.xoay, 'goc': t.goc, 'goc_hien': root_show,
            'canh_bao': list(t.canh_bao or [])}


def check_dict(h, page):
    """Hồ sơ ở dạng ho_so.json mà may_chu/batch_check.py + kho_tam.thieu đọc."""
    return {'id': h.id, 'ma': h.ma or '', 'trang_thai': h.trang_thai, 'can_kiem': h.can_kiem, 'ly_do_kiem': h.ly_do_kiem,
            'thon': h.thon, 'tao_luc': h.tao_luc.astimezone(VN_TIME).isoformat() if h.tao_luc else '', 'chuyen': h.chuyen or {},
            'trang': [{'loai': t.loai, 'stt': t.stt, 'canh_bao': list(t.canh_bao or [])} for t in page]}


def visible(user, h, person=None):
    """Người dùng thấy / sửa được hồ sơ này không (sau kiem_quyen của địa bàn). 24/11/2026 (người dùng: "Cùng địa bàn xem và sửa hồ sơ
    của nhau ở tiếp nhận và nhập đơn, không xoá"): mọi người có quyền ở địa bàn thấy / sửa mọi hồ sơ của địa bàn (trước đó chỉ hồ sơ
    CHÍNH MÌNH gửi — 19/11/2026); `nguoi` (id) lọc hồ sơ của một người. Hủy / Thu hồi / Dọn ảnh vẫn chỉ người gửi + quản trị viên
    (xoa_duoc). Phiên điện thoại ghép bằng mã (ai.chi_dien_thoai, BM-5 — 28/11/2026): chỉ hồ sơ của chính mình hoặc hồ sơ hôm nay (đủ cho
    Chụp bổ sung, Dùng GT của hồ sơ khác — cùng ngày) — điện thoại bị lấy mất không tải được ảnh GCN / GT của cả địa bàn mọi ngày."""
    if getattr(user, 'phone_only', False) and h.nguoi_dung_id != user.user.id and h.ngay != today():
        return False
    return person is None or h.nguoi_dung_id == person


def filter_user(message, user, person=None):
    """thay_duoc dưới dạng điều kiện của câu truy vấn TnHoSo (cột Theo ngày, Tìm theo mã)."""
    return message.where(M.IntakeDossier.nguoi_dung_id == person) if person is not None else message


def deletable(user, h):
    """Hủy / Thu hồi / Dọn ảnh hồ sơ này được không: chỉ người gửi (nguoi_dung_id) và quản trị viên (24/11/2026 — người cùng địa bàn
    sửa được hồ sơ của nhau nhưng không xóa)."""
    return user.is_admin or h.nguoi_dung_id == user.user.id


def check_delete(user, h, job):
    """xoa_duoc, không thì 403 khong_du_quyen."""
    if not deletable(user, h):
        raise ApiError(403, INSUFFICIENT_PERMISSION, f'Chỉ người gửi hồ sơ này hoặc quản trị viên mới {job} được.')


def dossier_out(h, page, user=None, check=None):
    """JSON một hồ sơ — cùng trường với GET /api/ho-so/{id} của 8510, thêm phần trang Tiếp nhận cần."""
    _, _, _, KT, KL = error()
    number = {l: sum(1 for t in page if t.loai == l) for l in M.PAGE_KIND}
    result = {'id': h.id, 'dia_ban_id': h.dia_ban_id, 'ngay': h.ngay.isoformat(), 'thon': h.thon, 'ma': h.ma, 'ma_goi_y': h.ma_goi_y,
          'ma_ung_vien': list(h.ma_ung_vien or []), 'bia_rev': h.bia_rev,
          'can_kiem': h.can_kiem, 'ly_do_kiem': h.ly_do_kiem, 'ma_nguon': h.ma_nguon, 'trang_thai': h.trang_thai,
          'ten_trang_thai': STATUS_NAME.get(h.trang_thai, h.trang_thai), 'rev': h.phien_ban, 'phien_ban': h.phien_ban,
          'mo_lai': h.open_again, 'thieu': KT.missing(check_dict(h, page)), 'so_trang': number, 'gt_chep_tu': h.gt_chep_tu,
          'trang': [page_out(t) for t in page], 'thiet_bi': {'ten': h.ten_thiet_bi}, 'gio': _hour(h.tao_luc),
          'tao_luc': h.tao_luc.isoformat() if h.tao_luc else None, 'chuyen': h.chuyen}
    if user is not None:
        result['cua_toi'] = h.nguoi_dung_id == user.user.id
        result['xoa_duoc'] = deletable(user, h)               # nút Hủy / Thu hồi của trang Tiếp nhận (24/11/2026)
    if check is not None:
        result['kiem'] = [{'muc': m, 'cau': c} for m, c in check]
        result['muc'] = KL.item(check)
    return result


def pages(session, dossier_ids):
    """{id hồ sơ: [trang theo loại GCN trước, stt]}"""
    out = {i: [] for i in dossier_ids}
    if not dossier_ids:
        return out
    for t in session.execute(select(M.IntakePage).where(M.IntakePage.ho_so_id.in_(list(dossier_ids)))
                           .order_by(M.IntakePage.ho_so_id, M.IntakePage.loai, M.IntakePage.stt)).scalars():
        out[t.ho_so_id].append(t)          # 'GCN' < 'GT' theo chữ: GCN trước
    return out


def read(session, id_, key=False):
    message = select(M.IntakeDossier).where(M.IntakeDossier.id == id_)
    # khoa: populate_existing để đối tượng đã nạp ở lần doc() trước (kiểm quyền) được làm mới theo hàng vừa khóa —
    # không thì kiem_rev so với phien_ban cũ trong identity map, hai người cùng rev đều qua (Kiểm #709; bản Rust trả 409 đúng).
    h = session.execute(message.with_for_update() if key else message,
                      execution_options={'populate_existing': True} if key else {}).scalar()
    if h is None:
        raise ApiError(404, NOT_FOUND, 'Không có hồ sơ tiếp nhận này (có thể đã bị xóa).')
    return h


def receiving(h, page, now=None):
    """Hồ sơ đang chụp vừa nhận trang (hoặc vừa tạo, chưa có trang) trong YEN_GIAY — điện thoại có thể còn gửi tiếp, chưa chuyển."""
    if h.trang_thai != 'dang_chup':
        return False
    timestamp = max([t.tao_luc for t in page if t.tao_luc] + ([h.tao_luc] if h.tao_luc else []), default=None)
    return timestamp is not None and (now or datetime.now(timezone.utc)) - timestamp < timedelta(seconds=QUIET_SECONDS)


def not_transferred(h):
    """Hồ sơ kiểm lô / chuyển được: đã Hoàn tất chưa chuyển, hoặc đang chụp (bỏ bước Hoàn tất 20/11/2026)."""
    return h.trang_thai == 'dang_chup' or h.trang_thai in WAIT


def check_date(all, page_of):
    """{id: [(mức, câu)]} của batch_check cho các hồ sơ của MỘT ngày (hồ sơ chưa chuyển). Hồ sơ đang chụp kiểm như đã Hoàn tất (chưa có mã
    thì cần kiểm, như complete)."""
    _, _, _, _, KL = error()
    items = []
    for h in all:
        d = check_dict(h, page_of[h.id])
        if h.trang_thai == 'dang_chup':
            d['trang_thai'], d['can_kiem'] = 'cho_chuyen', h.can_kiem or not h.ma
        items.append(d)
    return KL.batch_check(items)


def dossier_date(session, locality_id, day):
    all = session.execute(select(M.IntakeDossier).where(M.IntakeDossier.dia_ban_id == locality_id, M.IntakeDossier.ngay == day)
                        .order_by(M.IntakeDossier.id)).scalars().all()
    return all, pages(session, [h.id for h in all])


LIST_ORDER = {'loi': 0, 'kiem': 1, 'canh_bao': 2, '': 3}
STATUS_ORDER = {'cho_chuyen': 0, 'trung': 0, 'loi_chuyen': 0, 'dang_chup': 1, 'da_chuyen': 2, 'huy': 3}


def sort(items):
    """Thứ tự cột hồ sơ như tiep_nhan.ho_so_ngay: cần kiểm / lỗi trước, rồi chờ chuyển, đang chụp, đã chuyển, hủy; cùng nhóm thì mới trước."""
    return sorted(items, key=lambda x: (STATUS_ORDER.get(x['trang_thai'], 9), LIST_ORDER.get(x.get('muc', ''), 3), -x['id']))


# ------------------------------------------------------------------------------------------------------------ ghi
def _edit(h):
    h.phien_ban, h.sua_luc = h.phien_ban + 1, func.now()


def check_rev(h, rev, to_json):
    if rev is not None and rev != h.phien_ban:
        raise ApiError(409, 'du_lieu_doi', 'Hồ sơ vừa được sửa ở nơi khác — đã tải bản mới, làm lại thao tác.', hien_tai=to_json(h))


def emit(session, kind, h):
    dong_bo.emit(session, kind, OBJECT, h.id, h.dia_ban_id,
                 {'ngay': h.ngay.isoformat(), 'trang_thai': h.trang_thai, 'phien_ban': h.phien_ban})


def strange_hamlet_message(session, locality_id, hamlet):
    """'Thôn "X" không có trong danh sách thôn của địa bàn.' — phường: TDP (cap_dia_ban, 28/11/2026)."""
    cfg, cap = cap_dia_ban._config(), cap_dia_ban.commune_level_id(session, locality_id)
    return f'{cfg.first_village_owner(cap)} "{hamlet}" không có trong danh sách {cfg.village_owner(cap)} của địa bàn.'


def create(session, user, locality_id, hamlet):
    has = session.execute(select(M.Hamlet.ten).where(M.Hamlet.dia_ban_id == locality_id, M.Hamlet.ten == hamlet)).scalar()
    if has is None:
        raise ApiError(422, INVALID_DATA, strange_hamlet_message(session, locality_id, hamlet), truong='thon')
    h = M.IntakeDossier(dia_ban_id=locality_id, ngay=today(), thon=hamlet, nguoi_dung_id=user.user.id, thiet_bi_id=user.device.id,
                 ten_thiet_bi=user.device.ten)
    session.add(h)
    session.flush()
    session.refresh(h)
    nhat_ky.write(session, user, 'them', OBJECT, h.id, after={'thon': hamlet}, locality_id=locality_id)
    emit(session, 'them', h)
    return h


def file_lock(session, sha256):
    """Khóa giao dịch theo nội dung một tệp kho (pg_advisory_xact_lock, số khoa_chung.so('tep', sha256) — tính được bằng ngôn ngữ khác):
    bên GHI ảnh (nhan_trang) lấy trước khi ghi tệp lên đĩa và giữ tới khi dòng `tep` commit; bên XÓA ảnh đã dọn (xoa_tep_neu_bo) lấy
    trước khi xét dòng `tep` và giữ tới khi xóa xong tệp. Hai bên loại trừ nhau: ảnh cùng nội dung gửi lại đúng lúc dọn không bị xóa mất.
    Phạm vi: chỉ đường gửi ảnh Tiếp nhận (nhan_trang) giữ khóa. Đường khác thêm dòng `tep` (đơn mở / ký chờ, chữ ký đơn, nhập đơn, nhập
    tệp, hồ sơ quét, tệp địa bàn, báo cáo ngày — Python lẫn Rust) không giữ: tệp bị xóa ở đây là ảnh trang đã mã hóa lại (normalize_image),
    trùng từng byte với tệp đường khác gần như không xảy ra."""
    session.execute(text('SELECT pg_advisory_xact_lock(:k)'), {'k': khoa_chung.lock_number('tep', sha256)})


def file_id(session, sha256, has):
    """id dòng `tep` của nội dung này (thêm nếu chưa có; hai yêu cầu cùng lúc không trùng)."""
    session.execute(pg_insert(M.FileRecord).values(sha256=sha256, co=has).on_conflict_do_nothing(index_elements=['sha256']))
    return session.execute(select(M.FileRecord.id).where(M.FileRecord.sha256 == sha256)).scalar_one()


def _numbering(session, dossier_id, kind):
    """stt 1..n liên tục cho trang của một loại (sau xóa / thay) — chỉ ghi trang đổi số, lần lượt (như UPDATE … WHERE t.stt <> x.so
    của cửa Rust)."""
    for i, t in enumerate(session.execute(select(M.IntakePage).where(M.IntakePage.ho_so_id == dossier_id, M.IntakePage.loai == kind)
                                        .order_by(M.IntakePage.stt, M.IntakePage.id)).scalars().all(), 1):
        if t.stt != i:
            t.stt = i
            session.flush()
    session.flush()


def _open_for_phone(session, user, h):
    """Điện thoại thêm / bớt trang (bỏ bước Hoàn tất 20/11/2026): hồ sơ chưa chuyển nào cũng nhận và về Đang chụp (chờ YEN_GIAY rồi
    mới chuyển); hồ sơ đã chuyển thì tự Thu hồi trước — OCR lại ở lần Chuyển sau (thôn đang chạy OCR / ảnh đã dọn → 409 của revoke);
    đã hủy → 409."""
    if h.trang_thai == 'huy':
        raise ApiError(409, 'khong_dang_chup', 'Hồ sơ đã hủy — chụp hồ sơ mới.')
    if h.trang_thai == 'da_chuyen':
        revoke(session, user, h, automatic=True)
    if h.trang_thai != 'dang_chup':
        h.trang_thai = 'dang_chup'


def _cover(session, dossier_id):
    """Trang GCN 1 (bìa — máy chủ đọc mã từ trang này) | None."""
    return session.execute(select(M.IntakePage).where(M.IntakePage.ho_so_id == dossier_id, M.IntakePage.loai == 'GCN')
                         .order_by(M.IntakePage.stt, M.IntakePage.id).limit(1)).scalar()


def _cover_image(session, dossier_id):
    t = _cover(session, dossier_id)
    return None if t is None else (t.id, t.tep_id, t.goc)


def _after_cover_change(session, h, before):
    """Gọi sau một thay đổi trang: bìa đổi hình (trang khác, ảnh khác, góc nắn khác) → bia_rev + 1 (kết quả đọc bìa cũ đang chạy bị bỏ);
    mã đang là mã máy chủ đọc thì cần kiểm lại, lý do 'bia_doi' (như KhoTam._update_cover của 8510). → True khi đổi."""
    session.flush()
    if _cover_image(session, h.id) == before:
        return False
    h.bia_rev = (h.bia_rev or 0) + 1
    if h.ma_nguon == 'rapidocr':
        h.can_kiem, h.ly_do_kiem = True, 'bia_doi'
    return True


def need_read_cover(session, h):
    """Nên cho máy chủ đọc mã từ bìa: có bìa, hồ sơ chưa chuyển, mã chưa do người / điện thoại đặt."""
    return h.trang_thai in ('dang_chup', 'cho_chuyen') and h.ma_nguon not in ('dien_thoai', 'tay') and _cover(session, h.id) is not None


def _must_be_editable(h, job='sửa trang'):
    """Đang chụp hoặc đã Hoàn tất mà chưa chuyển (trang Tiếp nhận sửa được) — như KhoTam._editable_record của 8510."""
    if h.trang_thai in DONE:
        raise ApiError(409, 'khong_sua_duoc', f'Hồ sơ đã {STATUS_NAME[h.trang_thai].lower()} — không {job} được'
                                            + (' (Thu hồi trước).' if h.trang_thai == 'da_chuyen' else '.'))


def receive_page(session, store, user, h, kind, data, op=None, replace=None, computer=False):
    """Một trang ảnh điện thoại gửi → (TnTrang, đã có từ trước, bìa đổi). `op` gửi lại → trả trang lần trước, không thêm (trang đó đã
    bị xóa / hoàn tác thì trả bản dựng lại từ tn_lich_su — tiep_nhan_hoan_tac.trang_da_bo); `thay` = id
    trang cũ (chụp lại): trang mới vào đúng chỗ trang cũ nếu cùng loại. may_tinh=True (trang Tiếp nhận thay / thêm trang bằng file từ
    máy tính): nhận cả hồ sơ đã Hoàn tất chưa chuyển. Trang GT mới: tuyến gọi xếp xu_ly_gt_nen (BackgroundTasks) — trang trả về chưa
    có góc / độ xoay tự dò."""
    _, _, image, _, _ = error()
    if op:
        old = session.execute(select(M.IntakePage).where(M.IntakePage.ho_so_id == h.id, M.IntakePage.op == op)).scalar()
        if old is not None:
            return old, True, False
        from trung_tam import tiep_nhan_hoan_tac
        bo = tiep_nhan_hoan_tac.removed_page(session, h.id, op)
        if bo is not None:                   # trang này đã nhận rồi bị xóa / hoàn tác: gửi lại cùng op (mất phản hồi) không thêm lại
            return bo, True, False
    if computer:
        _must_be_editable(h, 'thêm / thay trang')
    else:
        _open_for_phone(session, user, h)
    cover_before = _cover_image(session, h.id)
    try:
        jpeg, empty, high = image.normalize_image(data)
    except (image.InvalidImage, image.ImageTooLarge, image.BrokenImage) as e:
        raise ApiError(422, 'anh_sai', str(e), truong='anh') from None
    warning = image.score_image(jpeg, kind, empty, high)
    root = _quadrant(jpeg, kind) if kind == 'GCN' else None      # GT: dò thẻ / làm rõ / xoay chạy nền sau khi trả lời (xu_ly_gt_nen)
    sha = hashlib.sha256(jpeg).hexdigest()
    file_lock(session, sha)                               # giữ tới commit: việc xóa ảnh đã dọn cùng nội dung chờ (xoa_tep_neu_bo)
    store.receive_file(sha, [jpeg])
    tid = file_id(session, sha, len(jpeg))
    old = session.get(M.IntakePage, replace) if replace else None
    if old is not None and old.ho_so_id != h.id:
        old = None
    if old is not None and old.loai == kind:
        ordinal = old.stt
    else:
        ordinal = (session.execute(select(func.max(M.IntakePage.stt)).where(M.IntakePage.ho_so_id == h.id, M.IntakePage.loai == kind)).scalar() or 0) + 1
    if old is not None:
        kind_old = old.loai
        session.delete(old)
        session.flush()
        if kind_old != kind:
            _numbering(session, h.id, kind_old)
    t = M.IntakePage(ho_so_id=h.id, loai=kind, stt=ordinal, tep_id=tid, rong=empty, cao=high, canh_bao=warning, op=op or None, goc=root)
    session.add(t)
    session.flush()
    session.refresh(t)
    change_cover = _after_cover_change(session, h, cover_before)
    _edit(h)
    nhat_ky.write(session, user, 'them_trang', OBJECT, h.id, after={'trang': t.id, 'loai': kind, 'stt': ordinal, 'thay': replace,
                                                               **({'may_tinh': True} if computer else {}),
                                                               **({'goc_tu_do': root} if root else {})}, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)
    return t, False, change_cover


def _quadrant(jpeg, kind):
    """Góc tờ giấy (GCN) / tấm thẻ (GT) máy chủ tự dò trên ảnh vừa nhận (may_chu/cat_giay.root_from_measure, 19/11/2026) — ghi vào tn_trang.goc
    như người kiểm bấm Chỉnh 4 góc: ảnh gốc giữ nguyên, trang hiện / ghép PDF đã nắn, "Lấy lại ảnh gốc" bỏ. Ảnh điện thoại đã cắt sẵn,
    không chắc, thiếu OpenCV hay lỗi bất ngờ → None (giữ toàn ảnh; lỗi chỉ ghi nhật ký máy chủ, không làm hỏng việc nhận trang)."""
    try:
        return rust_image().detect_corners(jpeg, kind, mod('cat_giay').root_from_measure)
    except Exception as e:
        print(f'[tiếp nhận] không tự dò được góc trang: {e!r}', file=sys.stderr)
        return None


def delete_page(session, user, h, page_id):
    t = session.get(M.IntakePage, page_id)
    if t is None or t.ho_so_id != h.id:
        raise ApiError(404, NOT_FOUND, 'Trang này không còn trong hồ sơ.')
    if h.trang_thai == 'da_chuyen':                  # điện thoại xóa trang hồ sơ máy chủ đã tự chuyển: thu hồi, OCR lại sau
        _open_for_phone(session, user, h)
    if h.trang_thai in DONE:
        raise ApiError(409, 'khong_dang_chup', f'Hồ sơ đã {STATUS_NAME[h.trang_thai].lower()} — không xóa trang được.')
    if h.trang_thai != 'dang_chup' and t.loai == 'GCN':
        remaining = session.execute(select(func.count()).where(M.IntakePage.ho_so_id == h.id, M.IntakePage.loai == 'GCN')).scalar_one()
        if remaining <= 1:
            raise ApiError(422, 'can_gcn', 'Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN.')
    before = {'trang': t.id, 'loai': t.loai, 'stt': t.stt}
    cover_before = _cover_image(session, h.id)
    session.delete(t)
    session.flush()
    _numbering(session, h.id, before['loai'])
    change_cover = _after_cover_change(session, h, cover_before)
    _edit(h)
    nhat_ky.write(session, user, 'xoa_trang', OBJECT, h.id, before=before, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)
    return change_cover


def rotate_page(session, user, h, page_id, do):
    t = session.get(M.IntakePage, page_id)
    if t is None or t.ho_so_id != h.id:
        raise ApiError(404, NOT_FOUND, 'Trang này không còn trong hồ sơ.')
    if h.trang_thai in DONE:
        raise ApiError(409, 'khong_dang_chup', f'Hồ sơ đã {STATUS_NAME[h.trang_thai].lower()} — không xoay trang được.')
    before = t.xoay
    t.xoay = (t.xoay + do) % 360
    _edit(h)
    nhat_ky.write(session, user, 'xoay_trang', OBJECT, h.id, before={'trang': t.id, 'xoay': before}, after={'trang': t.id, 'xoay': t.xoay},
                locality_id=h.dia_ban_id)
    emit(session, 'sua', h)


PAGE_JOB = ('doi_loai', 'len', 'xuong')


def _page_of(session, h, page_id):
    t = session.get(M.IntakePage, page_id)
    if t is None or t.ho_so_id != h.id:
        raise ApiError(404, NOT_FOUND, 'Trang này không còn trong hồ sơ — tải lại.')
    return t


def _rearrange(session, h, new):
    """moi: {id trang: (loại, stt)} cho MỌI trang → ghi, giữ stt liên tục; hồ sơ đã Hoàn tất phải còn trang GCN (như KhoTam._require_certificate_page)."""
    if h.trang_thai in WAIT and not any(l == 'GCN' for l, _ in new.values()):
        raise ApiError(422, 'can_gcn', 'Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN.')
    # một bước, chỉ trang đổi, lần lượt theo thứ tự cac_trang — như xep_lai của cửa Rust (UPDATE … WHERE loai <> $2 OR stt <> $3): không
    # có ràng buộc duy nhất trên (loại, stt) nên không cần bước stt âm tạm; trigger tn_lich_su_ghi (Hoàn tác, 29/11/2026) ghi đúng một
    # dòng cho mỗi trang đổi, cùng thứ tự với bản Rust (test_cua_rust_tiep_nhan so từng dòng)
    for t in pages(session, [h.id])[h.id]:
        kind, ordinal = new[t.id]
        if (t.loai, t.stt) != (kind, ordinal):
            t.loai, t.stt = kind, ordinal
            session.flush()


def edit_page(session, user, h, page_id, job):
    """Trang Tiếp nhận sửa một trang của hồ sơ chưa chuyển (như KhoTam.edit_page của 8510): doi_loai (GCN ↔ GT, vào cuối loại kia),
    len / xuong (đổi chỗ với trang liền trước / sau cùng loại). Xoay là tuyến /xoay. → True khi bìa đổi."""
    _must_be_editable(h)
    t = _page_of(session, h, page_id)
    stop_case = pages(session, [h.id])[h.id]
    new = {x.id: (x.loai, x.stt) for x in stop_case}
    shared = [x for x in stop_case if x.loai == t.loai]
    if job == 'doi_loai':
        other = 'GT' if t.loai == 'GCN' else 'GCN'
        for i, x in enumerate(x for x in shared if x.id != t.id):
            new[x.id] = (t.loai, i + 1)
        new[t.id] = (other, 1 + sum(1 for x in stop_case if x.loai == other))
    else:
        i = [x.id for x in shared].index(t.id)
        j = i - 1 if job == 'len' else i + 1
        if not 0 <= j < len(shared):
            raise ApiError(409, 'het_cho', 'Trang này đã ở ' + ('đầu' if job == 'len' else 'cuối') + f' nhóm {t.loai}.')
        new[t.id], new[shared[j].id] = (t.loai, shared[j].stt), (t.loai, t.stt)
    cover_before = _cover_image(session, h.id)
    _rearrange(session, h, new)
    change_cover = _after_cover_change(session, h, cover_before)
    _edit(h)
    nhat_ky.write(session, user, 'sua_trang', OBJECT, h.id, after={'viec': job, 'trang': page_id}, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)
    return change_cover


def change_group(session, user, h):
    """Đổi chỗ cả nhóm: mọi trang GCN thành GT và ngược lại, giữ thứ tự (người chụp chụp GT vào mục GCN và ngược lại)."""
    _must_be_editable(h)
    stop_case = pages(session, [h.id])[h.id]
    if not stop_case:
        raise ApiError(409, 'chua_co_trang', 'Hồ sơ chưa có trang nào.')
    cover_before = _cover_image(session, h.id)
    _rearrange(session, h, {t.id: ('GT' if t.loai == 'GCN' else 'GCN', t.stt) for t in stop_case})
    change_cover = _after_cover_change(session, h, cover_before)
    _edit(h)
    nhat_ky.write(session, user, 'doi_nhom', OBJECT, h.id, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)
    return change_cover


def straighten_page(session, user, h, page_id, root):
    """Chỉnh 4 góc (như KhoTam.straighten_page của 8510): goc [[x, y] × 4] 0–1 trên ẢNH ĐANG HIỆN (đã xoay) → đổi về khung ảnh gốc
    (nan.change_frame) rồi ghi tn_trang.goc; ảnh gốc giữ nguyên, nắn lúc xem và lúc ghép PDF. goc None = Lấy lại ảnh gốc. Tứ giác sai →
    422 truong 'goc'. → True khi bìa đổi."""
    straighten = mod('nan')
    _must_be_editable(h)
    t = _page_of(session, h, page_id)
    if root is not None:
        try:
            root = straighten.check_root(straighten.change_frame(straighten.check_root(root), t.xoay, draw_root=True))
        except ValueError as e:
            raise ApiError(422, INVALID_DATA, str(e), truong='goc') from None
    cover_before = _cover_image(session, h.id)
    before = t.goc
    t.goc = root
    change_cover = _after_cover_change(session, h, cover_before)
    _edit(h)
    nhat_ky.write(session, user, 'nan_trang', OBJECT, h.id, before={'trang': t.id, 'goc': before}, after={'trang': t.id, 'goc': root},
                locality_id=h.dia_ban_id)
    emit(session, 'sua', h)
    return change_cover


def set_code(session, user, h, ma, by):
    """boi: 'dien_thoai' (seri điện thoại đọc / người gõ trên điện thoại) | 'tay' (người kiểm trên trang Tiếp nhận)."""
    config, ingest, _, KT, _ = error()
    clean = ingest.code_from_folder(ma or '')
    if not clean:
        raise ApiError(422, INVALID_DATA, KT.ERROR_CODE, truong='ma')
    if h.trang_thai in DONE:
        raise ApiError(409, 'da_chuyen', f'Hồ sơ đã {STATUS_NAME[h.trang_thai].lower()} — không đổi mã ở đây được.')
    before = {'ma': h.ma, 'trang_thai': h.trang_thai}
    h.ma, h.khoa_ma, h.ma_nguon, h.can_kiem, h.ly_do_kiem = clean, config.dossier_code_key(clean), by, False, ''
    if h.trang_thai in ('trung', 'loi_chuyen'):
        h.trang_thai = 'cho_chuyen'
    _edit(h)
    nhat_ky.write(session, user, 'sua_ma', OBJECT, h.id, before=before, after={'ma': clean, 'trang_thai': h.trang_thai}, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)


def change_hamlet(session, user, h, hamlet):
    if session.execute(select(M.Hamlet.id).where(M.Hamlet.dia_ban_id == h.dia_ban_id, M.Hamlet.ten == hamlet)).scalar() is None:
        raise ApiError(422, INVALID_DATA, strange_hamlet_message(session, h.dia_ban_id, hamlet), truong='thon')
    if h.trang_thai in DONE:
        raise ApiError(409, 'da_chuyen', f'Hồ sơ đã {STATUS_NAME[h.trang_thai].lower()} — không đổi '
                     f'{cap_dia_ban._config().village_owner(cap_dia_ban.commune_level_id(session, h.dia_ban_id))} ở đây được.')
    before = h.thon
    h.thon = hamlet
    if h.trang_thai in ('trung', 'loi_chuyen'):
        h.trang_thai = 'cho_chuyen'
    _edit(h)
    nhat_ky.write(session, user, 'doi_thon', OBJECT, h.id, before={'thon': before}, after={'thon': hamlet}, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)


def complete(session, user, h):
    """Lệnh của app cũ (bỏ bước Hoàn tất 20/11/2026 — không bắt buộc nữa)."""
    if h.trang_thai in WAIT or h.trang_thai == 'da_chuyen':
        return                                   # gửi lại lệnh Hoàn tất / máy chủ đã tự chuyển: không đổi gì
    if h.trang_thai == 'huy':
        raise ApiError(409, 'khong_dang_chup', 'Hồ sơ đã hủy.')
    if not session.execute(select(func.count()).where(M.IntakePage.ho_so_id == h.id, M.IntakePage.loai == 'GCN')).scalar_one():
        raise ApiError(422, 'can_gcn', 'Chưa có trang GCN — chụp bìa GCN trước khi Hoàn tất.')
    h.trang_thai, h.hoan_tat_luc, h.open_again = 'cho_chuyen', func.now(), False
    if not h.ma:
        h.can_kiem = True
    _edit(h)
    nhat_ky.write(session, user, 'hoan_tat', OBJECT, h.id, after={'ma': h.ma}, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)


def reopen(session, user, h):
    if h.trang_thai in DONE:
        raise ApiError(409, 'da_chuyen', f'Hồ sơ đã {STATUS_NAME[h.trang_thai].lower()} — không mở lại được.')
    before = h.trang_thai
    h.trang_thai, h.open_again = 'dang_chup', True
    _edit(h)
    nhat_ky.write(session, user, 'mo_lai', OBJECT, h.id, before={'trang_thai': before}, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)


def cancel(session, user, h):
    check_delete(user, h, 'hủy')
    if h.trang_thai == 'huy':
        return
    if h.trang_thai == 'da_chuyen':
        raise ApiError(409, 'da_chuyen', 'Hồ sơ đã chuyển vào OCR — không hủy được.')
    before = h.trang_thai
    h.trang_thai = 'huy'
    _edit(h)
    nhat_ky.write(session, user, 'huy', OBJECT, h.id, before={'trang_thai': before}, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)


def other_out(h, page, user):
    """Một hồ sơ cho điện thoại chọn (Dùng GT của hồ sơ khác, Chụp bổ sung) — trường như /nguon-gt, /bo-sung của 8510; `cua_toi` theo
    THIẾT BỊ như 8510 (điện thoại hiện "máy này"), không theo tài khoản."""
    result = dossier_out(h, page)
    return {'id': h.id, 'ma': h.ma, 'thon': h.thon, 'tao_luc': result['tao_luc'], 'so_gt': result['so_trang']['GT'], 'so_trang': result['so_trang'],
            'thiet_bi': h.ten_thiet_bi, 'cua_toi': h.thiet_bi_id == user.device.id, 'thieu': result['thieu'], 'trang_thai': h.trang_thai,
            'gio': result['gio']}


def gt_source(session, user, h):
    """Hồ sơ lấy được GT cho h (như KhoTam.source_gt của 8510): cùng địa bàn, cùng ngày, chưa hủy, có trang GT, không phải chính nó —
    của mọi điện thoại, mới nhất trước."""
    all = session.execute(select(M.IntakeDossier).where(M.IntakeDossier.dia_ban_id == h.dia_ban_id, M.IntakeDossier.ngay == h.ngay, M.IntakeDossier.id != h.id,
                                               M.IntakeDossier.trang_thai != 'huy').order_by(M.IntakeDossier.tao_luc.desc(), M.IntakeDossier.id.desc())).scalars().all()
    all = [x for x in all if visible(user, x)]
    page_of = pages(session, [x.id for x in all])
    return [other_out(x, page_of[x.id], user) for x in all if any(t.loai == 'GT' for t in page_of[x.id])]


def copy_gt(session, user, h, source_id):
    """Dùng GT của hồ sơ khác (một chủ nhiều GCN cùng một CCCD — như KhoTam.copy_gt của 8510): mọi trang GT của nguồn thành trang GT
    của h, cùng tệp trong kho (kho tệp theo sha256 nên không chép byte), giữ thứ tự, độ xoay, lời nhắc; ghi gt_chep_tu. Gửi lại với cùng
    nguồn (mất mạng) → không chép lần hai. Từ chối khi h không đang chụp / đã có GT, nguồn là chính nó / khác ngày / khác địa bàn / đã
    hủy / không có GT."""
    co_gt = session.execute(select(func.count()).where(M.IntakePage.ho_so_id == h.id, M.IntakePage.loai == 'GT')).scalar_one()
    if co_gt and h.gt_chep_tu == source_id:
        return
    _open_for_phone(session, user, h)
    if co_gt:
        raise ApiError(409, 'da_co_gt', 'Hồ sơ này đã có trang GT — xóa các trang GT đang có trước nếu muốn dùng GT của hồ sơ khác.')
    if source_id == h.id:
        raise ApiError(409, 'nguon_sai', 'Chọn một hồ sơ khác để lấy GT.')
    source = session.get(M.IntakeDossier, source_id)
    if source is None or source.dia_ban_id != h.dia_ban_id or not visible(user, source):
        raise ApiError(409, 'nguon_sai', 'Chỉ dùng được GT của hồ sơ cùng địa bàn.')
    if source.ngay != h.ngay:
        raise ApiError(409, 'nguon_sai', 'Chỉ dùng được GT của hồ sơ chụp cùng ngày.')
    if source.trang_thai == 'huy':
        raise ApiError(409, 'nguon_sai', 'Hồ sơ lấy GT đã bị hủy — chọn hồ sơ khác.')
    all = [t for t in pages(session, [source_id])[source_id] if t.loai == 'GT']
    if not all:
        raise ApiError(409, 'nguon_sai', 'Hồ sơ được chọn chưa có trang GT — chọn hồ sơ khác.')
    for i, t in enumerate(all, 1):
        session.add(M.IntakePage(ho_so_id=h.id, loai='GT', stt=i, tep_id=t.tep_id, rong=t.rong, cao=t.cao, xoay=t.xoay,
                            canh_bao=list(t.canh_bao or [])))
    session.flush()                                     # trang trước, gt_chep_tu sau — cùng thứ tự với cửa Rust (dòng tn_lich_su)
    h.gt_chep_tu = source_id
    session.flush()
    _edit(h)
    nhat_ky.write(session, user, 'chep_gt', OBJECT, h.id, after={'nguon': source_id, 'so_trang': len(all)}, locality_id=h.dia_ban_id)
    emit(session, 'sua', h)


def supplement(session, user, locality_id):
    """Hồ sơ hôm nay chưa chuyển (đang chụp — bỏ bước Hoàn tất 20/11/2026 — / chờ chuyển / trùng mã / lỗi chuyển) của MỌI điện thoại —
    để chụp bổ sung không cần ai ở máy tính bấm Mở lại (như /api/ho-so/bo-sung của 8510): hồ sơ còn thiếu trước, rồi mới nhất trước."""
    all = session.execute(select(M.IntakeDossier).where(M.IntakeDossier.dia_ban_id == locality_id, M.IntakeDossier.ngay == today(),
                                               M.IntakeDossier.trang_thai.in_(('dang_chup', *WAIT))).order_by(M.IntakeDossier.tao_luc.desc(), M.IntakeDossier.id.desc())).scalars().all()
    all = [x for x in all if visible(user, x)]
    page_of = pages(session, [x.id for x in all])
    items = [other_out(x, page_of[x.id], user) for x in all]
    return sorted(items, key=lambda x: not x['thieu'])


# ------------------------------------------------------------------------------------------------------------ ảnh
def _is_card(empty, high):
    """Cỡ ảnh ra tỉ lệ tấm thẻ 85,6 : 54 (ngang hay dọc, lệch dưới LECH_THE)."""
    return bool(empty and high) and abs(max(empty, high) / min(empty, high) / (85.6 / 54) - 1) < CARD_MISMATCH


def _sharpen_path(store, sha, root):
    """Bản làm rõ của ảnh `sha` nắn theo `goc` (chưa xoay) — mỗi bộ góc một tệp, đổi góc là tệp khác."""
    k = hashlib.sha256(json.dumps(root).encode()).hexdigest()[:12] if root else 'nguyen'
    return store.root / FOLDER_SHARPEN / sha[:2] / f'{sha}_{k}.jpg'


def _card_bgr(data, root):
    """Ảnh trang (nắn theo goc nếu có) → mảng BGR khi ra tỉ lệ tấm thẻ, không thì None. Có góc (khung là tấm thẻ) mà ảnh nắn lệch tỉ lệ
    thẻ dưới LECH_THE_GOC (21/11/2026: PDF CamScanner kéo giãn thẻ cho vừa trang — paper_cut._card_kin_frame) thì co về đúng tỉ lệ thẻ,
    giữ cạnh dài, để xét chiều (cccd.rotate_card) và làm rõ như thẻ chụp."""
    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert('RGB')
    if root:
        im = rust_image().flatten_page(im, root, mod('nan').straighten)
        w, h = im.size
        if not _is_card(w, h) and abs(max(w, h) / min(w, h) / (85.6 / 54) - 1) < ORIGINAL_CARD_MISMATCH:
            im = im.resize((w, round(w * 54 / 85.6)) if w >= h else (round(h * 54 / 85.6), h), Image.LANCZOS)
    return np.ascontiguousarray(np.asarray(im)[:, :, ::-1]) if _is_card(*im.size) else None


def _write_sharpened(store, sha, root, bgr):
    """Làm rõ tấm thẻ như CCCD của đơn (cccd.clarify_card) → ghi vào _duong_lam_ro (tên tạm rồi đổi tên) → bytes JPEG."""
    import cv2
    ok, buf = cv2.imencode('.jpg', rust_image().enhance_card(bgr, mod('cccd').clarify_card), [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        return None
    target = _sharpen_path(store, sha, root)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=target.parent, suffix='.tam')
    with os.fdopen(fd, 'wb') as f:
        f.write(buf.tobytes())
    os.replace(temp, target)
    return buf.tobytes()


def _gt_label(store, sha, jpeg, root):
    """Trang GT vừa nhận (19/11/2026 — xử lý như CCCD của đơn): ảnh (đã nắn theo góc tự dò) ra hình tấm thẻ → làm rõ sẵn vào
    _duong_lam_ro (xem / ghép PDF không phải chờ ~0,5 giây mỗi trang) và trả số độ xoay đúng chiều (cccd.rotate_card: thẻ dọc quay ngang,
    lộn ngược theo MRZ / mã QR) cho tn_trang.xoay. Không ra thẻ / thiếu OpenCV / lỗi → 0, ảnh giữ như cũ."""
    try:
        bgr = _card_bgr(jpeg, root)
        if bgr is None:
            return 0
        _write_sharpened(store, sha, root, bgr)
        return rust_image().orient_card(bgr, mod('cccd').rotate_card)
    except Exception as e:
        print(f'[tiếp nhận] không xử lý được trang GT: {e!r}', file=sys.stderr)
        return 0


def process_gt_background(factory, store, dossier_id, page_id):
    """Trang GT vừa nhận, chạy SAU khi tuyến đã trả lời (BackgroundTasks, phiên CSDL riêng — như doc_bia_nen): tự dò tấm thẻ trên ảnh
    chụp nguyên khung (_goc_tu_do → cccd.find_card, 1–5 giây trên máy chủ ARM), làm rõ sẵn + số độ xoay đúng chiều (_nhan_gt), rồi ghi
    góc / xoay vào trang và báo các trang đang mở. 20/11/2026: chạy ngay trong tuyến thì điện thoại chờ 3–7 giây mỗi trang GT gửi từ
    trình duyệt iPhone (ảnh nguyên khung). Trang đã bị xóa / thay / chỉnh góc hay xoay trong lúc dò, hay hồ sơ đã chuyển → bỏ kết quả."""
    with factory() as session:
        t = session.get(M.IntakePage, page_id)
        if t is None or t.loai != 'GT' or t.goc is not None or t.xoay:
            return
        tid, sha = t.tep_id, session.get(M.FileRecord, t.tep_id).sha256
    try:
        jpeg = store.open_file(sha).read_bytes()
    except (NoFile, OSError):
        return
    root = _quadrant(jpeg, 'GT')
    rotate = _gt_label(store, sha, jpeg, root)
    if not root and not rotate:                           # ảnh đã cắt sẵn đúng chiều / không ra thẻ: bản làm rõ (nếu có) đã ghi, CSDL không đổi
        return
    with factory() as session, session.begin():
        lich_su.set(session, source='tu_dong')
        h = session.execute(select(M.IntakeDossier).where(M.IntakeDossier.id == dossier_id).with_for_update()).scalar()
        t = session.get(M.IntakePage, page_id)
        if h is None or h.trang_thai in DONE or t is None or t.ho_so_id != h.id or t.tep_id != tid or t.goc is not None or t.xoay:
            return
        t.goc, t.xoay = root, rotate
        _edit(h)
        nhat_ky.write(session, None, 'tu_do_gt', OBJECT, h.id, after={'trang': t.id, **({'goc_tu_do': root} if root else {}),
                                                                  **({'xoay_tu_do': rotate} if rotate else {})}, locality_id=h.dia_ban_id)
        emit(session, 'sua', h)


# ------------------------------------------------------------------------------------------------------------ chạy song song trên máy thợ
# GĐ B của *Đẩy xử lý ảnh / PDF / OCR sang máy thợ* (docs/ke-hoach-rust.md GĐ5, 01/12/2026): trước khi chuyển hẳn do_gt / doc_bia sang
# máy thợ, chạy SONG SONG một tuần — máy làm việc của máy chủ vẫn làm và ghi như cũ, máy thợ (`banin-tho --loai image_page`) làm cùng ảnh
# bằng Rust và chỉ ghi kết quả vào việc của nó (tuyến chỉ-Rust POST /tho/viec/{id}/anh-so), không đổi hồ sơ; so hai bên bằng
# `python -m trung_tam.anh_so` (góc lệch ≤ 0,5 % cạnh, mã bìa trùng). Bật: TRUNG_TAM_ANH_SO = các mục cách nhau dấu phẩy — `gt` (dò thẻ
# trang GT; cần cả TRUNG_TAM_NEN_HANG_VIEC=1 để có việc do_gt), `bia` (đọc mã bìa — máy thợ đọc bằng RapidOCR Rust với onnxruntime +
# mô hình của gói Python đang cài trên máy đó; chỉ đặt khi máy thợ có, không thì mỗi lần đổi bìa một việc so lỗi), `1` =
# MUC_SO_MAC_DINH, `nhan` (so nhãn mờ / tối trên máy chủ, không cần máy thợ — so_nhan_nen) — và ít nhất một máy thợ chạy với --loai image_page: không thì việc so nằm chờ, kiem-tra báo sau 4 giờ. Việc so đã
# xong dọn bằng `python -m trung_tam.anh_so --don NGAY`.
JOB_KIND_IMAGE = 'anh_trang'
NUMBER_IMAGE_BOUNDARY = 'TRUNG_TAM_ANH_SO'


NUMBER_LEVEL_DEFAULT = ('gt',)                # `1` bật các mục này — bìa chỉ khi đặt tên (máy thợ chưa đọc được bìa thì việc so bìa lỗi)


def number_image_on(item):
    """Mục `muc` ('gt' | 'bia' | 'nhan') có bật chạy song song không (TRUNG_TAM_ANH_SO: `1` = MUC_SO_MAC_DINH, hay danh sách mục). Đọc lúc gọi."""
    start = {x.strip() for x in os.environ.get(NUMBER_IMAGE_BOUNDARY, '').split(',')}
    return item in start or ('1' in start and item in NUMBER_LEVEL_DEFAULT)


def schedule_ledger(session, h, item, t, add=None):
    """Xếp việc `anh_trang` chế độ so (tham_so.so) cho máy thợ: `muc` 'gt' (dò thẻ trang GT `t`) / 'bia' (đọc mã bìa `t`), ảnh của trang
    vào tham_so.tep (viec_tep lúc giao). Mỗi trang (bìa: mỗi bia_rev) một việc mở."""
    sha = session.get(M.FileRecord, t.tep_id).sha256
    key = f'anh_so:{item}:{t.id}' + (f':{h.bia_rev}' if item == 'bia' else '')
    try:
        viec.create(session, None, h.dia_ban_id, JOB_KIND_IMAGE, {'so': True, 'muc': item, 'ho_so_id': h.id, 'trang_id': t.id, 'tep': [sha], **(add or {})},
                 key_central=key)
    except ApiError as e:
        if e.code != ALREADY_EXISTS:
            raise


def schedule_gt(session, h, t):
    """Xếp việc LOAI_VIEC_GT cho trang GT `t` vừa nhận, trong giao dịch của yêu cầu (viec.nen_qua_hang bật — KT-5 phần 2): máy làm việc
    của máy chủ dò ở làn ngắn (lam_do_gt) thay BackgroundTasks của tiến trình API. Mỗi trang một việc (khoa_trung do_gt:<id trang>)."""
    try:
        viec.create(session, None, h.dia_ban_id, JOB_KIND_GT, {'ho_so_id': h.id, 'trang_id': t.id}, key_central=f'do_gt:{t.id}')
    except ApiError as e:
        if e.code != ALREADY_EXISTS:
            raise
    if number_image_on('gt'):
        schedule_ledger(session, h, 'gt', t)


# So nhãn mờ / tối (GĐ C của *Đẩy xử lý ảnh sang máy thợ*, hướng A — 01/12/2026): tuyến gửi trang bản Rust sẽ giữ byte gốc (không
# normalize_image), nên nhãn của nó tính trên ảnh khác ảnh bản Python lưu. TRUNG_TAM_ANH_SO có `nhan` (không nằm trong `1`): mỗi trang
# vừa nhận, SAU khi tuyến đã trả lời (BackgroundTasks), tính số đo bằng bản Rust trên byte gốc (banin_loi.anh_do_anh_tep) cạnh bản
# Python trên ảnh đã lưu, ghi một việc so `image_page` đã xong (muc `nhan`) — chỉ số đo, nhãn hai bên, cỡ ảnh, id trang. So:
# `python -m trung_tam.anh_so`. Lỗi của phần so chỉ ghi nhật ký máy chủ, không bao giờ đụng trang.
_log_ledger = logging.getLogger('trung_tam.anh_so')


def receipt_ledger_background(factory, store, page_id, data):
    """Chạy nền sau khi nhận trang `trang_id` từ byte gửi lên `du_lieu` (xem đoạn trên). Không có module Rust / module cũ → bỏ (ghi nhật
    ký); trang đã bị thay / xóa → bỏ."""
    try:
        _, _, image, _, _ = error()
        import loi_rust
        m = loi_rust.load()
        f = getattr(m, 'anh_do_anh_tep', None)
        if f is None:
            _log_ledger.warning('so nhãn: không có banin_loi.anh_do_anh_tep (module chưa dựng / bản cũ) — bỏ')
            return
        with factory() as session:
            t = session.get(M.IntakePage, page_id)
            if t is None:
                return
            h = session.get(M.IntakeDossier, t.ho_so_id)
            kind, empty, high, sha, locality_id, dossier_id = t.loai, t.rong, t.cao, session.get(M.FileRecord, t.tep_id).sha256, h.dia_ban_id, h.id
        py = image.measure_image(store.open_file(sha).read_bytes())
        try:
            net, light, r_empty, r_high = f(data)
            rust = {'net': net, 'sang': light, 'rong': r_empty, 'cao': r_high, 'nhan': image.receive_image({'net': net, 'sang': light}, kind, r_empty, r_high)}
        except m.KhongChac:
            rust = None                                   # bản Rust không giải được ảnh mà Python giải được: tính là lệch
        result = {'muc': 'nhan', 'may_chu': {**py, 'rong': empty, 'cao': high, 'nhan': image.receive_image(py, kind, empty, high)}, 'rust': rust}
        with factory() as session, session.begin():
            session.add(M.Job(dia_ban_id=locality_id, loai=JOB_KIND_IMAGE, trang_thai='xong', xong_luc=func.now(), ket_qua=result,
                             tham_so={'so': True, 'muc': 'nhan', 'ho_so_id': dossier_id, 'trang_id': page_id, 'loai_trang': kind}))
    except Exception as e:  # noqa: BLE001 — phần so không được làm hỏng gì: trang đã nhận, trả lời đã gửi
        _log_ledger.warning("so nhãn trang %s lỗi: %r", page_id, e)


def schedule_receipt_ledger(bg, factory, store, t, data):
    """Tuyến nhận trang gọi sau nhan_trang (trang mới, không phải gửi lại cùng op): xếp so_nhan_nen vào BackgroundTasks khi bật `nhan`."""
    if number_image_on('nhan'):
        bg.add_task(receipt_ledger_background, factory, store, t.id, data)


def delete_image_file(store, sha):
    """Xóa ảnh `sha` khỏi đĩa kho tệp cùng các bản làm rõ của nó (bản trên Drive — nếu có — giữ, như trước)."""
    store.path_of(sha).unlink(missing_ok=True)
    delete_sharpened(store, sha)


def delete_file_if_removed(factory, store, sha):
    """Xóa ảnh `sha` đã dọn khỏi đĩa (xoa_tep_anh) nếu KHÔNG còn dòng `tep` nào của nó → True đã xóa | False giữ. Một giao dịch riêng
    giữ khoa_tep từ lúc xét tới lúc xóa xong: ảnh cùng nội dung đang được gửi lại (nhan_trang giữ khóa tới commit) thì chờ nó xong rồi
    mới xét — thấy dòng `tep` thì giữ tệp; ngược lại lượt gửi chờ xóa xong rồi ghi lại tệp."""
    with factory() as p, p.begin():
        file_lock(p, sha)
        if p.execute(select(M.FileRecord.id).where(M.FileRecord.sha256 == sha)).first() is not None:
            return False
        delete_image_file(store, sha)
    return True


def schedule_delete_image(session, locality_id, all_sha):
    """Dọn ảnh cũ vừa xóa dòng `tep` của `cac_sha` (viec.nen_qua_hang bật): xếp việc LOAI_VIEC_XOA_ANH trong giao dịch của yêu cầu — máy
    làm việc xóa tệp khỏi đĩa (lam_xoa_anh) thay BackgroundTasks của tiến trình API (chết giữa chừng là còn tệp thừa)."""
    if all_sha:
        viec.create(session, None, locality_id, JOB_KIND_DELETE_IMAGE, {'sha256': list(all_sha)})


def run_delete_image(factory, store, job_id, time_receive):
    """Làm việc LOAI_VIEC_XOA_ANH: xóa từng tệp khỏi đĩa, TRỪ tệp đã có lại dòng `tep` (ảnh cùng nội dung được gửi lại sau lúc dọn — việc
    chạy chậm hơn BackgroundTasks cũ nên phải xét; xét từng tệp dưới khóa theo sha256 — xoa_tep_neu_bo), rồi XÓA việc khỏi bảng. Một
    tệp xóa hỏng (PermissionError…) không chặn tệp sau; còn tệp hỏng thì báo lỗi, còn lượt thì về hàng (tệp đã xóa thì lần sau bỏ qua),
    hết lượt thì `loi` (docs/loi-thuong-gap.md: tệp mồ côi). → 'xong' | 'loi'."""
    log = logging.getLogger(__name__)
    broken = 0
    try:
        with factory() as p:
            v = p.get(M.Job, job_id)
            all = [s for s in ((v.tham_so or {}).get('sha256') or []) if isinstance(s, str)] if v is not None else []
        for sha in all:
            try:
                delete_file_if_removed(factory, store, sha)
            except (OSError, ValueError):
                log.warning('không xóa được ảnh đã dọn %s…, việc %s', sha[:12], job_id, exc_info=True)
                broken += 1
    except Exception:                                  # noqa: BLE001 — lỗi không lường (CSDL…): việc không được treo ở "đang làm"
        log.exception('lỗi khi xóa ảnh đã dọn, việc %s', job_id)
        broken = -1
    if broken:
        message = ('Máy chủ gặp lỗi khi xóa ảnh đã dọn khỏi đĩa — báo quản trị viên.' if broken < 0 else
               f'Máy chủ không xóa được {broken} tệp ảnh đã dọn khỏi đĩa — báo quản trị viên (docs/loi-thuong-gap.md).')
        with factory.begin() as p:
            viec.report_error(p, None, job_id, time_receive, message, retry=True)
        return 'loi'
    with factory.begin() as p:
        p.delete(viec.done(p, None, job_id, time_receive))
    return 'xong'


def run_gt_measure(factory, store, job_id, time_receive):
    """Làm việc LOAI_VIEC_GT đã nhận: xu_ly_gt_nen (trang đã bị xóa / thay / chỉnh tay thì nó tự bỏ), rồi XÓA việc khỏi bảng như
    lam_doc_bia. Hỏng bất ngờ → báo lỗi, còn lượt thì về hàng. → 'xong' | 'loi'; ApiError mat_viec khi máy không còn giữ việc."""
    with factory() as p:
        v = p.get(M.Job, job_id)
        ts = (v.tham_so or {}) if v is not None else {}
    dossier_id, page_id = ts.get('ho_so_id'), ts.get('trang_id')
    try:
        if isinstance(dossier_id, int) and isinstance(page_id, int):
            process_gt_background(factory, store, dossier_id, page_id)
    except Exception:                                  # noqa: BLE001 — lỗi không lường (CSDL…): việc không được treo ở "đang làm"
        logging.getLogger(__name__).exception('lỗi khi dò thẻ trang GT, việc %s', job_id)
        with factory.begin() as p:
            viec.report_error(p, None, job_id, time_receive, 'Máy chủ gặp lỗi khi dò thẻ trên trang GT — báo quản trị viên.', retry=True)
        return 'loi'
    with factory.begin() as p:
        p.delete(viec.done(p, None, job_id, time_receive))
    return 'xong'


def _sharpened_card(store, sha, data, root):
    """bytes JPEG tấm thẻ đã nắn + làm rõ (đọc bản đã làm sẵn, chưa có thì làm và ghi lại) hoặc None khi ảnh không ra hình thẻ / lỗi."""
    p = _sharpen_path(store, sha, root)
    if p.is_file():
        return p.read_bytes()
    try:
        bgr = _card_bgr(data, root)
        return None if bgr is None else _write_sharpened(store, sha, root, bgr)
    except Exception as e:
        print(f'[tiếp nhận] không làm rõ được trang GT: {e!r}', file=sys.stderr)
        return None


def delete_sharpened(store, sha):
    """Xóa các bản làm rõ của ảnh `sha` (dọn ảnh cũ)."""
    for p in (store.root / FOLDER_SHARPEN / sha[:2]).glob(f'{sha}_*.jpg'):
        p.unlink(missing_ok=True)


def page_jpeg(store, session, t, side=None, straighten=True):
    """JPEG của một trang như trang hiện ra: nắn theo `goc` (Chỉnh 4 góc; nan=False — khung chấm góc — bỏ qua), trang GT ra hình tấm
    thẻ thì làm rõ như CCCD của đơn (_the_lam_ro; nan=False không làm), rồi xoay theo `xoay`, thu về cạnh `canh` nếu có. NoFile
    khi tệp không còn trong kho."""
    from PIL import Image
    sha = session.get(M.FileRecord, t.tep_id).sha256
    data = store.open_file(sha).read_bytes()
    root = t.goc if straighten else None
    if straighten and t.loai == 'GT' and (root or _is_card(t.rong, t.cao)):
        card = _sharpened_card(store, sha, data, root)
        if card is not None:
            data, root = card, None
    if not t.xoay and not side and not root:
        return data
    im = Image.open(io.BytesIO(data))
    if root:
        im = rust_image().flatten_page(im.convert('RGB'), root, mod('nan').straighten)
    if t.xoay:
        im = im.rotate(-t.xoay, expand=True)          # xoay theo chiều kim đồng hồ
    if side:
        im.thumbnail((side, side))
    out = io.BytesIO()
    im.convert('RGB').save(out, 'JPEG', quality=85 if side else 92)
    return out.getvalue()


# ------------------------------------------------------------------------------------------------------------ đọc mã bìa (RapidOCR)
def read_cover_lock(dossier_id):
    """`khoa_trung` của việc đọc bìa: mỗi hồ sơ một việc mở."""
    return f'doc_bia:{dossier_id}'


def schedule_read_cover(session, h):
    """Xếp việc LOAI_VIEC_BIA cho hồ sơ `h` trong giao dịch của yêu cầu vừa đổi bìa (KT-5, 28/11/2026 — trước đó BackgroundTasks của
    tiến trình API: tiến trình chết giữa chừng là mất lượt đọc). Máy làm việc của máy chủ làm ở làn ngắn (trung_tam/lam_viec.py →
    lam_doc_bia). Hồ sơ đã có việc mở thì không xếp trùng: việc đang chờ đọc bìa mới nhất lúc được nhận; việc đang làm thấy bia_rev đổi
    lúc xong thì tự xếp thêm một lượt."""
    try:
        viec.create(session, None, h.dia_ban_id, JOB_KIND_COVER, {'ho_so_id': h.id}, key_central=read_cover_lock(h.id))
    except ApiError as e:
        if e.code != ALREADY_EXISTS:
            raise
    if number_image_on('bia') and (t := _cover(session, h.id)) is not None:
        schedule_ledger(session, h, 'bia', t, {'bia_rev': h.bia_rev, 'loai_trang': t.loai, 'goc': t.goc, 'xoay': t.xoay})


def run_read_cover(factory, store, job_id, time_receive):
    """Làm việc LOAI_VIEC_BIA đã nhận (đúng lần nhận `lan_nhan`): đọc bìa như doc_bia_nen với bia_rev lúc bắt đầu, rồi XÓA việc khỏi
    bảng (mỗi bìa một việc — để lại thì chen hết danh sách việc của địa bàn); bìa đổi trong lúc đọc mà vẫn cần đọc → xếp lượt mới. Hỏng
    bất ngờ → báo lỗi, còn lượt thì về hàng. → 'xong' | 'loi'; ApiError mat_viec khi máy không còn giữ việc."""
    with factory() as p:
        v = p.get(M.Job, job_id)
        dossier_id = (v.tham_so or {}).get('ho_so_id') if v is not None else None
        h = p.get(M.IntakeDossier, dossier_id) if isinstance(dossier_id, int) else None
        cover_rev = h.bia_rev if h is not None else None
    try:
        if h is not None:
            read_cover_background(factory, store, dossier_id, cover_rev)
    except Exception:                                  # noqa: BLE001 — lỗi không lường (CSDL…): việc không được treo ở "đang làm"
        logging.getLogger(__name__).exception('lỗi khi đọc mã bìa, việc %s', job_id)
        with factory.begin() as p:
            viec.report_error(p, None, job_id, time_receive, 'Máy chủ gặp lỗi khi đọc mã từ bìa — báo quản trị viên.', retry=True)
        return 'loi'
    with factory.begin() as p:
        # khóa hồ sơ TRƯỚC việc, cùng thứ tự với tuyến đổi bìa (khóa hồ sơ rồi mới xếp việc) — ngược lại thì hai bên chờ nhau
        h = p.execute(select(M.IntakeDossier).where(M.IntakeDossier.id == dossier_id).with_for_update()).scalar() if h is not None else None
        p.delete(viec.done(p, None, job_id, time_receive))
        p.flush()
        if h is not None and h.bia_rev != cover_rev and need_read_cover(p, h):
            schedule_read_cover(p, h)
    return 'xong'


def read_cover_background(factory, store, dossier_id, cover_rev):
    """Đọc mã từ bìa (trang GCN 1, đã nắn + xoay) bằng RapidOCR — máy làm việc chạy SAU khi yêu cầu đã ghi (việc LOAI_VIEC_BIA —
    lam_doc_bia), phiên CSDL riêng, như goi_y_nen của 8510. Bìa đổi trong lúc đọc (bia_rev khác) → bỏ kết quả. Lỗi đọc không làm hỏng
    hồ sơ: ghi 'bien_the_loi', cần kiểm."""
    with factory() as session:
        h = session.get(M.IntakeDossier, dossier_id)
        t = _cover(session, dossier_id) if h is not None and h.bia_rev == cover_rev else None
        if t is None:
            return
        try:
            jpeg = page_jpeg(store, session, t)
        except (NoFile, OSError, ValueError):
            return
    try:
        result = mod('goi_y_ma').read_code(jpeg)
    except Exception:                                  # model lỗi: mã để người kiểm gõ
        result = {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'bien_the_loi'}
    if result.get('ly_do') == 'khong_rapidocr':            # máy chủ chưa cài RapidOCR: không ghi gì (Hoàn tất không mã thì cần kiểm như cũ)
        return
    with factory() as session, session.begin():
        lich_su.set(session, source='tu_dong')
        h = session.execute(select(M.IntakeDossier).where(M.IntakeDossier.id == dossier_id).with_for_update()).scalar()
        if h is None or h.bia_rev != cover_rev:
            return
        write_suggestion(session, h, result)


def write_suggestion(session, h, result):
    """Kết quả đọc bìa (như KhoTam.write_suggestion của 8510): luôn ghi ma_goi_y / ứng viên / lý do; đặt làm mã khi mã chưa do người /
    điện thoại đặt và hồ sơ chưa chuyển (ma_nguon 'rapidocr', cần kiểm khi đọc không chắc)."""
    config, ingest, _, _, _ = error()
    ma = result.get('ma') or None
    before = (h.ma_goi_y, list(h.ma_ung_vien or []), h.ly_do_kiem, h.ma, h.can_kiem, h.ma_nguon)
    h.ma_goi_y, h.ma_ung_vien = ma, list(result.get('ung_vien') or [])
    h.ly_do_kiem = result.get('ly_do') or ('khong_doc_duoc' if not ma else '')
    if h.ma_nguon not in ('dien_thoai', 'tay') and h.trang_thai in ('dang_chup', 'cho_chuyen'):
        clean = ingest.code_from_folder(ma) if ma else ''
        h.ma, h.khoa_ma = clean or None, config.dossier_code_key(clean) if clean else None
        h.can_kiem = bool(result.get('can_kiem')) or not clean
        h.ma_nguon = 'rapidocr' if clean else ''
    if (h.ma_goi_y, list(h.ma_ung_vien or []), h.ly_do_kiem, h.ma, h.can_kiem, h.ma_nguon) == before:
        return                                         # đọc lại ra như cũ: không tăng rev (điện thoại đang giữ rev khỏi bị 409)
    _edit(h)
    nhat_ky.write(session, None, 'goi_y_ma', OBJECT, h.id, after={'ma': ma, 'can_kiem': h.can_kiem, 'ly_do': h.ly_do_kiem},
                locality_id=h.dia_ban_id)
    emit(session, 'sua', h)


def read_area(store, session, h, page_id, area):
    """Khoanh vùng đọc mã (như /doc-vung của trang Tiếp nhận trên máy): RapidOCR chỉ trong vùng [x0, y0, x1, y1] 0–1 trên ảnh như trang
    hiện ra → {ma, ung_vien}. Chỉ đọc — mã điền vào ô để người kiểm bấm Xác nhận."""
    t = _page_of(session, h, page_id)
    x0, y0, x1, y1 = (min(max(v, 0.0), 1.0) for v in area)
    if abs(x1 - x0) < 0.01 or abs(y1 - y0) < 0.005:
        raise ApiError(422, INVALID_DATA, 'Vùng khoanh quá nhỏ — kéo một khung bao quanh số phát hành.', truong='vung')
    try:
        jpeg = page_jpeg(store, session, t)
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'Ảnh của trang này không còn trong kho tệp của máy chủ.') from None
    try:
        result = mod('goi_y_ma').read_code_region(jpeg, [x0, y0, x1, y1])
    except RuntimeError as e:
        raise ApiError(409, 'khong_rapidocr', str(e)) from None
    except (OSError, ValueError):
        raise ApiError(422, 'khong_doc_duoc', f'Không đọc được ảnh {t.loai} {t.stt}.') from None
    return {'ma': result['ma'] or '', 'ung_vien': result['ung_vien']}


# ------------------------------------------------------------------------------------------------------------ chuyển
def _has_code(session, locality_id):
    """{khóa mã: câu} của mã đã có ở địa bàn: hồ sơ tiếp nhận đã chuyển + hồ sơ của các phiên OCR (trùng thì không chuyển)."""
    config = error()[0]
    out = {}
    for ma, name in session.execute(select(M.Dossier.ma, M.OcrSession.ma).join(M.OcrSession, M.OcrSession.id == M.Dossier.phien_ocr_id)
                                 .where(M.OcrSession.dia_ban_id == locality_id)):
        out.setdefault(config.dossier_code_key(ma), f'Mã {ma} đã OCR ở phiên {name} — hồ sơ chụp trùng hoặc đọc sai mã')
    for key, ma, day in session.execute(select(M.IntakeDossier.khoa_ma, M.IntakeDossier.ma, M.IntakeDossier.ngay)
                                        .where(M.IntakeDossier.dia_ban_id == locality_id, M.IntakeDossier.trang_thai == 'da_chuyen',
                                               M.IntakeDossier.khoa_ma.is_not(None))):
        out.setdefault(key, f'Trùng mã với hồ sơ đã chuyển ngày {day.strftime("%d/%m/%Y")}')
    return out


def build_pdf(session, store, h, page):
    """Ghép "<Mã> - GCN.pdf", "<Mã> - GT.pdf" (ảnh đã xoay) vào kho tệp → [{ten, sha256, so_trang}]."""
    config, ingest, _, _, _ = error()
    temp = Path(tempfile.mkdtemp(prefix='banin_tn_'))
    try:
        out = []
        for kind in M.PAGE_KIND:
            all = [t for t in page if t.loai == kind]
            if not all:
                continue
            image = []
            for t in all:
                p = temp / f'{t.id}.jpg'
                p.write_bytes(page_jpeg(store, session, t))
                image.append(p)
            if config.SERVER_CLARIFY_PDF and kind != 'GT':            # trang GT ra hình thẻ đã làm rõ trong jpeg_trang
                from may_chu import lam_ro
                image = lam_ro.clarify_in(image, temp / f'_lam_ro_{kind}')
            name = f'{h.ma} - {kind}.pdf'
            target = temp / f'_{kind}.pdf'
            n = ingest.merge_pdf(image, target)
            sha, has, _ = store.import_file(target)
            file_id(session, sha, has)
            out.append({'ten': name, 'sha256': sha, 'so_trang': n})
        return out
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def ocr_lock(hamlet, dossier_kind):
    """khoa_trung của việc OCR một phiên: 'ocr:<mã phiên>' (ocr_<thôn> / ddk_<thôn>) — như lệnh "OCR mới" của máy thợ (GĐ5), nên một phiên
    chỉ có một việc OCR mở. Tên thôn không dùng được làm mã phiên → None (không khóa)."""
    config = error()[0]
    try:
        return 'ocr:' + (config.dkdd_session_of if dossier_kind == 'ddk' else config.ocr_session_of)(hamlet)
    except ValueError:
        return None


def _open_job(session, locality_id, key, key_row=False):
    """Việc OCR đang mở của phiên — cả các lô khi phiên chia cho nhiều máy thợ (khóa '<khoa>#<lô>', may_tho.xep_ocr); đang chạy trước."""
    message = select(M.Job).where(M.Job.dia_ban_id == locality_id, M.Job.trang_thai.in_(viec.OPEN),
                               (M.Job.khoa_trung == key) | M.Job.khoa_trung.startswith(key + '#', autoescape=True)
                               ).order_by(M.Job.trang_thai.desc(), M.Job.id)
    return session.execute(message.with_for_update() if key_row else message).scalar()


def _mergeable(v, dossier_kind):
    """Việc OCR đang mở mà lần chuyển này gộp thêm hồ sơ vào được: còn chờ (chưa máy thợ nào nhận) và là việc tiếp nhận / nhập đơn cùng loại."""
    ts = v.tham_so or {}
    return v.trang_thai == 'cho' and not ts.get('don_vi') and ts.get('loai_ho_so') == dossier_kind and isinstance(ts.get('ho_so'), list)


def check_ocring(session, locality_id, all_hamlet, dossier_kind):
    """Gọi TRƯỚC khi đổi gì: thôn nào đang chạy OCR (hay có việc OCR khác đang chờ) thì không chuyển — 409 dang_ocr, như trang trên máy
    ("Đang chạy … — chờ xong rồi chuyển")."""
    ban = []
    for hamlet in sorted(set(all_hamlet)):
        key = ocr_lock(hamlet, dossier_kind)
        v = key and _open_job(session, locality_id, key)
        if v and not _mergeable(v, dossier_kind):
            ban.append(hamlet)
    if ban:
        t = cap_dia_ban._config().first_village_owner(cap_dia_ban.commune_level_id(session, locality_id))
        raise ApiError(409, 'dang_ocr', f'{t} {", ".join(ban)} đang chạy OCR (hoặc đã có việc OCR khác chờ chạy) — chờ xong rồi chuyển.',
                     thon=ban)


def queue_ocr_job(session, user, locality_id, hamlet, dossier_kind, source, dossier):
    """Một việc OCR cho các hồ sơ vừa chuyển của một thôn → Viec. Phiên đã có việc của tiếp nhận / nhập đơn còn chờ → gộp hồ sơ vào việc
    đó (một phiên một việc OCR mở); việc đó vừa được máy thợ nhận → 409 dang_ocr (cả lượt chuyển hủy, bấm lại sau)."""
    key = ocr_lock(hamlet, dossier_kind)
    v = key and _open_job(session, locality_id, key, key_row=True)
    if v:
        if not _mergeable(v, dossier_kind):
            t = cap_dia_ban._config().first_village_owner(cap_dia_ban.commune_level_id(session, locality_id))
            raise ApiError(409, 'dang_ocr', f'{t} {hamlet} vừa bắt đầu chạy OCR — chờ xong rồi chuyển.', thon=[hamlet])
        ts = dict(v.tham_so)
        has = {h.get('id') for h in ts['ho_so']}
        ts['ho_so'] = ts['ho_so'] + [h for h in dossier if h['id'] not in has]
        v.tham_so = ts
        return viec._emit(session, v, 'sua')
    return viec.create(session, user.user.id, locality_id, JOB_KIND_OCR, participate_number={'nguon': source, 'loai_ho_so': dossier_kind, 'thon': hamlet,
                                                                        'ho_so': dossier}, key_central=key)


def transfer(session, store, user, locality_id, day, case_not_yet_check=False, only_id=None, person=None):
    """Chuyển hồ sơ chờ chuyển của MỘT ngày vào OCR → {ket_qua: [{id, ma, thon, ket_qua, ghi_chu}], viec: [...]}. Giữ khóa hàng mọi
    hồ sơ của ngày (FOR UPDATE) để hai người bấm Chuyển cùng lúc không chuyển một hồ sơ hai lần. Chuyển hồ sơ của mọi người ở địa bàn
    (thay_duoc — đang lọc một người: hồ sơ của người đó); kiểm lô (trùng mã trong ngày) vẫn tính trên mọi hồ sơ."""
    _, _, _, _, KL = error()
    all = session.execute(select(M.IntakeDossier).where(M.IntakeDossier.dia_ban_id == locality_id, M.IntakeDossier.ngay == day)
                        .order_by(M.IntakeDossier.id).with_for_update()).scalars().all()
    page_of = pages(session, [h.id for h in all])
    check = check_date(all, page_of)
    already_exists = _has_code(session, locality_id)
    now = datetime.now(timezone.utc)
    allowed = [h for h in all if (h.trang_thai == 'cho_chuyen' or h.trang_thai == 'dang_chup' and not receiving(h, page_of[h.id], now))
            and (only_id is None or h.id in only_id) and visible(user, h, person) and KL.convert_can(check.get(h.id, []), case_not_yet_check)]
    check_ocring(session, locality_id, [h.thon for h in allowed if h.ma], 'gcn')
    result, by_hamlet = [], {}
    for h in allowed:
        if not h.ma:
            ly_do, tt = 'Chưa có mã hồ sơ hợp lệ — sửa mã rồi chuyển lại', 'loi_chuyen'
        else:
            ly_do, tt = already_exists.get(h.khoa_ma, ''), 'trung'
        file = []
        if not ly_do:
            try:
                file = build_pdf(session, store, h, page_of[h.id])
            except (OSError, ValueError, NoFile) as e:
                ly_do, tt = f'Không dựng được hồ sơ: {getattr(e, "strerror", None) or "thiếu ảnh trang trong kho tệp"}', 'loi_chuyen'
        before = h.trang_thai
        if before == 'dang_chup':                    # không ai bấm Hoàn tất: chuyển là xong
            h.hoan_tat_luc, h.open_again = func.now(), False
        if ly_do:
            h.trang_thai, h.chuyen = tt, {'luc': datetime.now(VN_TIME).isoformat(timespec='seconds'), 'ly_do': ly_do}
        else:
            h.trang_thai = 'da_chuyen'
            h.chuyen = {'luc': datetime.now(VN_TIME).isoformat(timespec='seconds'), 'ly_do': '', 'tep': file}
            already_exists[h.khoa_ma] = f'Trùng mã với hồ sơ đã chuyển ngày {day.strftime("%d/%m/%Y")}'
            by_hamlet.setdefault(h.thon, []).append(h)
        _edit(h)
        nhat_ky.write(session, user, 'chuyen', OBJECT, h.id, before={'trang_thai': before}, after={'trang_thai': h.trang_thai, 'ly_do': ly_do},
                    locality_id=locality_id)
        emit(session, 'sua', h)
        result.append({'id': h.id, 'ma': h.ma or '', 'thon': h.thon, 'ket_qua': h.trang_thai, 'ghi_chu': ly_do})
    all_job = []
    for hamlet, items in by_hamlet.items():
        v = queue_ocr_job(session, user, locality_id, hamlet, 'gcn', 'tiep_nhan',
                         [{'id': h.id, 'ma': h.ma, 'tep': [{'ten': t['ten'], 'sha256': t['sha256']} for t in h.chuyen['tep']]} for h in items])
        for h in items:
            h.chuyen = {**h.chuyen, 'viec_id': v.id}
        all_job.append({'id': v.id, 'thon': hamlet, 'so_ho_so': len(items)})
    return {'ket_qua': result, 'viec': all_job}


# ------------------------------------------------------------------------------------------------------------ thu hồi
def _b4():
    """scripts/4_ocr_processor.py (merge_manifest / merge_total_result) — chỉ nạp khi thu hồi hồ sơ đã OCR."""
    import importlib.util
    error()
    name = 'banin_buoc_4'
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, PROJECT_ROOT / 'scripts' / '4_ocr_processor.py')
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name]


def remove_ocr_result(session, locality_id, ma, ocr_session, write_owner, time):
    """Gỡ kết quả OCR của mã khỏi một phiên OCR trong CSDL — như core/go_phien.remove_record_from_sessions của trang trên máy: mọi dòng rà soát của mã đặt
    "Loại bỏ" (dòng chưa có ghi chú người kiểm thì ghi lý do; ID dòng giữ nguyên nên lần OCR sau đánh số tiếp), bản ghi hồ sơ (JSON +
    PDF đã OCR) bỏ khỏi phiên để chuyển lại cùng mã không bị báo trùng và Bước 4 OCR lại như hồ sơ mới, manifest / tổng kết bỏ phần của
    hồ sơ. → {'phien', 'row_count'} | None khi phiên không có gì của mã."""
    config = error()[0]
    from trung_tam.ra_soat import error as loi_rs
    review = loi_rs()[1]
    key = config.dossier_code_key(ma)
    ocr_session = session.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == locality_id, M.OcrSession.ma == ocr_session)
                       .with_for_update()).scalar()
    if ocr_session is None:
        return None
    row_count = 0
    with lich_su.with_source(session, 'thu_hoi'):              # chỉ đoạn này: gỡ thường là một phần của tuyến tay (sửa / hủy đơn, gửi lại trang)
        for bg in session.execute(select(M.ReviewRow).where(M.ReviewRow.phien_ocr_id == ocr_session.id).with_for_update()).scalars():
            if config.dossier_code_key(bg.ma_ho_so) != key or bg.trang_thai == review.STATUS_REJECTED:
                continue
            bg.trang_thai = review.STATUS_REJECTED
            if not bg.ghi_chu:
                bg.ghi_chu = write_owner
            bg.phien_ban, bg.sua_luc = bg.phien_ban + 1, func.now()
            row_count += 1
    dossier = [x for x in session.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == ocr_session.id)).scalars() if config.dossier_code_key(x.ma) == key]
    if not row_count and not dossier:
        return None
    result = dossier[0].ket_qua if dossier else None
    for x in dossier:
        session.delete(x)
    if isinstance(ocr_session.manifest, dict):
        b4 = _b4()
        from ocr import ingest
        old = ocr_session.manifest
        mf = b4.merge_manifest(old, [], [], ocr_session.ma, old.get('don_vi') or '', old.get('nguon') or '', old.get('moi_truong') or {}, run_info=time,
                             set_code={key})
        mf['thu_muc'], mf['dia_ban'] = old.get('thu_muc') or '', old.get('dia_ban') or mf.get('dia_ban')
        if old.get('loai'):
            mf['loai'] = old['loai']
        if isinstance(ocr_session.tong_ket, dict):
            tk_old = ocr_session.tong_ket
            entries = b4._from_dict(mf['files'])
            time = datetime.now()
            keep = {k: tk_old[k] for k in ('don_vi', 'loai', 'ma_xa') if k in tk_old}
            ocr_session.tong_ket = b4.merge_total_result(tk_old, ocr_session.ma, entries, ingest.group_by_dossier(entries), [],
                                          {'ho_so': 0, **{k: 0 for k in b4.PAGE_KEYS}}, tk_old.get('moi_truong') or {}, time, time, {}, set(),
                                          time, keep, dossier_redo=[result] if isinstance(result, dict) else ())
        ocr_session.manifest = mf
    session.flush()
    dong_bo.emit(session, 'nhap', 'ra_soat_bang', ocr_session.id, locality_id, {'phien_ocr_id': ocr_session.id, 'phien': ocr_session.ma, 'go_ho_so': ma,
                                                                    'so_dong': row_count})
    return {'phien': ocr_session.ma, 'so_dong': row_count}


def revoke(session, user, h, automatic=False):
    """Thu hồi hồ sơ ĐÃ CHUYỂN (kể cả đã OCR) về Chờ chuyển để sửa / chụp lại rồi chuyển lại — như /ho-so/thu-hoi của trang Tiếp nhận
    trên máy: việc OCR còn chờ thì bỏ hồ sơ khỏi việc (hết hồ sơ thì hủy việc); máy thợ đang OCR thôn đó → 409 dang_ocr; đã OCR thì gỡ
    PDF khỏi hồ sơ quét của thôn và gỡ kết quả OCR khỏi phiên (go_ket_qua_ocr). Ảnh trang đã dọn → 409. tu_dong: điện thoại gửi / xóa
    trang hồ sơ đã chuyển (_mo_cho_dien_thoai) — câu lỗi và ghi chú dòng rà soát nói rõ."""
    config, ingest, _, _, _ = error()
    check_delete(user, h, 'thu hồi hồ sơ đã chuyển để sửa tiếp' if automatic else 'thu hồi')
    if h.trang_thai != 'da_chuyen':
        raise ApiError(409, 'chua_chuyen', f'Hồ sơ đang {STATUS_NAME[h.trang_thai].lower()} — chỉ thu hồi hồ sơ Đã chuyển.')
    old = dict(h.chuyen or {})
    if old.get('don_anh'):
        raise ApiError(409, 'da_don_anh', 'Ảnh trang của hồ sơ này đã được dọn — không ' + ('sửa' if automatic else 'thu hồi')
                     + ' được; chụp hồ sơ mới.')
    key_v = ocr_lock(h.thon, 'gcn')
    in_progress = key_v and _open_job(session, h.dia_ban_id, key_v, key_row=True)
    if in_progress and in_progress.trang_thai == 'dang_lam':
        t = cap_dia_ban._config().village_owner(cap_dia_ban.commune_level_id(session, h.dia_ban_id))
        raise ApiError(409, 'dang_ocr', f'Hồ sơ đã chuyển, {t} {h.thon} đang chạy OCR — chờ xong rồi '
                     + ('gửi lại phần sửa.' if automatic else 'thu hồi.'), thon=[h.thon])
    v = session.execute(select(M.Job).where(M.Job.id == old['viec_id']).with_for_update()).scalar() if old.get('viec_id') else None
    result = {'luc': datetime.now(VN_TIME).isoformat(timespec='seconds'), 'viec_id': old.get('viec_id'), 'phien': []}
    if v is not None and v.trang_thai == 'cho' and not (v.tham_so or {}).get('don_vi'):
        ts = dict(v.tham_so)
        ts['ho_so'] = [x for x in ts.get('ho_so') or () if x.get('id') != h.id]
        if ts['ho_so']:
            v.tham_so = ts
            viec._emit(session, v, 'sua')
        else:
            viec.cancel(session, v.id)
        result['bo_khoi_viec'] = True
    elif h.ma:
        key = config.dossier_code_key(h.ma)
        try:
            form_position = config.unit_name(h.thon)
        except ValueError:
            form_position = None
        if form_position:
            from trung_tam import ho_so_quet as HQ
            bo = [(d, sha) for d, (sha, _) in HQ.read(session, h.dia_ban_id, 'gcn', form_position).items()
                  if '/' in d and config.dossier_code_key(d.split('/', 1)[0]) == key]
            if bo:
                result['ho_so_quet'] = HQ.apply_change(session, h.dia_ban_id, 'gcn', form_position, bo, [], user.user.id)
                dong_bo.emit(session, 'sua', 'ho_so_quet', h.dia_ban_id, h.dia_ban_id, {'loai': 'gcn', 'don_vi': form_position, **result['ho_so_quet']})
        try:
            name_session = config.ocr_session_of(h.thon)
        except ValueError:
            name_session = None
        if name_session:
            time = datetime.now(VN_TIME)
            write_owner = (f'Điện thoại gửi phần sửa {time:%d/%m/%Y %H:%M} — tự thu hồi, hồ sơ chuyển và OCR lại' if automatic else
                       f'Thu hồi ở trang Tiếp nhận hồ sơ {time:%d/%m/%Y %H:%M} — hồ sơ được sửa / chụp lại rồi chuyển và OCR lại')
            time = {'thoi_gian': time.isoformat(timespec='seconds'), 'go_ho_so': h.ma, 'ly_do': write_owner}
            g = remove_ocr_result(session, h.dia_ban_id, h.ma, name_session, write_owner, time)
            if g:
                result['phien'].append(g)
    h.trang_thai, h.chuyen = 'cho_chuyen', {'ly_do': '', 'thu_hoi': result, 'truoc': {k: old.get(k) for k in ('luc', 'viec_id') if k in old}}
    _edit(h)
    nhat_ky.write(session, user, 'thu_hoi', OBJECT, h.id, before={'trang_thai': 'da_chuyen', 'chuyen': old}, after={'thu_hoi': result},
                locality_id=h.dia_ban_id)
    emit(session, 'sua', h)
    return result


# ------------------------------------------------------------------------------------------------------------ dọn ảnh cũ
IMAGE_KEEP_DAYS = 30


def clean_image(session, user, locality_id, before_day, ids=None):
    """Dọn ảnh trang của hồ sơ đã chuyển / đã hủy nhận TRƯỚC truoc_ngay (như "Dọn ảnh cũ" của trang Tiếp nhận trên máy — may_chu/
    don_vung_cho): PDF đã ghép lúc chuyển + kết quả OCR giữ nguyên, chỉ bỏ ảnh từng trang. Hồ sơ giữ lại (mã, thôn, ngày, lần chuyển)
    với chuyen.don_anh; không thu hồi được nữa. → (tóm tắt, [sha256 có thể xóa khỏi kho]) — bên gọi xóa tệp SAU khi ghi xong. ai=None:
    tự dọn theo hạn lưu (trung_tam/han_luu.py) — mọi hồ sơ, nhật ký không người; ids: chỉ các hồ sơ này (han_luu đã lọc tệp đã lên
    Drive, lúc chuyển / hủy)."""
    all = session.execute(select(M.IntakeDossier).where(M.IntakeDossier.dia_ban_id == locality_id, M.IntakeDossier.ngay < before_day,
                                               M.IntakeDossier.trang_thai.in_(DONE)).with_for_update()).scalars().all()
    all = [h for h in all if (user is None or deletable(user, h)) and (ids is None or h.id in ids)]          # nhân viên dọn ảnh hồ sơ của chính mình (xóa ảnh = như xóa)
    page_of = pages(session, [h.id for h in all])
    time = datetime.now(VN_TIME).isoformat(timespec='seconds')
    file, number_dossier, number_page = set(), 0, 0
    for h in all:
        if not page_of[h.id]:
            continue
        for t in page_of[h.id]:
            file.add(t.tep_id)
            session.delete(t)
        number_dossier, number_page = number_dossier + 1, number_page + len(page_of[h.id])
        h.chuyen = {**(h.chuyen or {}), 'don_anh': time}
        _edit(h)
        emit(session, 'sua', h)
    session.flush()
    delete = []
    for tid in file:                                    # tệp còn chỗ khác dùng (GT chép sang hồ sơ khác, hồ sơ chưa dọn…) thì giữ
        t = session.get(M.FileRecord, tid)
        if t is None:
            continue
        layer = session.begin_nested()
        try:
            session.delete(t)
            session.flush()
            layer.commit()
            delete.append(t.sha256)
        except Exception:
            layer.rollback()
    summary = {'truoc_ngay': before_day.isoformat(), 'ho_so': number_dossier, 'trang': number_page, 'tep_xoa': len(delete)}
    nhat_ky.write(session, user, 'don_anh', OBJECT, None, after=summary, locality_id=locality_id)
    return summary, delete
