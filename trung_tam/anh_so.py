"""So kết quả ảnh của máy thợ với máy chủ trong tuần chạy song song (GĐ B của *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*,
docs/ke-hoach-rust.md GĐ5, 01/12/2026): việc `anh_trang` chế độ so (tiep_nhan.hen_so, tham_so.so) đã xong mang kết quả của máy thợ ở
ket_qua.may_tho (tuyến chỉ-Rust POST /tho/viec/{id}/anh-so); kết quả của máy chủ đọc lại từ CSDL:

- 'gt' (dò thẻ trang GT): nhật ký `tu_do_gt` mới nhất của hồ sơ có `sau.trang` = trang (goc_tu_do / xoay_tu_do); việc do_gt của trang
  còn mở → chưa so được ('cho'). Không có nhật ký: xu_ly_gt_nen không ghi gì cả khi máy chủ không ra thẻ lẫn khi nó BỎ QUA trang (trang
  đã có góc / xoay người chỉnh, hồ sơ đã chuyển / hủy, trang bị thay ảnh / xóa) — chỉ coi là "máy chủ không ra thẻ" (góc None, xoay 0)
  khi trang vẫn chưa có góc, chưa xoay, còn đúng ảnh của việc và hồ sơ chưa chuyển / hủy; còn lại 'bo_qua' (không tính). Đạt khi cùng có / không có góc, mọi tọa độ
  lệch ≤ NGUONG_GOC (0,5 % cạnh — góc lưu 0–1 theo ảnh) và cùng số độ xoay. Góc đạt mà máy thợ không quyết được chiều (xoay None —
  `anh::rotate_card` của Rust không giải được mã QR mà bản Python dựa vào) → 'khong_chac', đếm riêng: chuyển hẳn cần nhóm này gần 0.
- 'bia' (đọc mã bìa): tn_ho_so.ma_goi_y khi bia_rev vẫn bằng lúc xếp và việc doc_bia của hồ sơ đã xong; bìa đổi → bỏ ('bia_doi'). Đạt
  khi cùng mã (None = ''), so đúng từng ký tự, không chuẩn hóa khoảng trắng / hoa thường — có chủ ý: sau khi chuyển hẳn, mã máy thợ
  đọc ghi thẳng vào ma_goi_y, nên khác định dạng cũng là lệch cần sửa ở bản Rust; máy thợ báo không chắc (ocr::ma_bia nhường) → 'khong_chac'.

- 'nhan' (nhãn mờ / tối của trang vừa nhận, GĐ C hướng A — tiep_nhan.so_nhan_nen ghi thẳng việc đã xong, không qua máy thợ): bản Python
  (measure_image trên ảnh đã chuẩn hóa lưu trong kho) với bản Rust (banin_loi.anh_do_anh_tep trên BYTE GỐC gửi lên — như tuyến gửi trang bản
  Rust sẽ làm). Đạt khi cùng tập nhãn (ít điểm ảnh / mờ / tối); bản Rust không giải được ảnh → lệch. Số đo bên nào nằm sát ngưỡng
  (|net − NGUONG_NET| ≤ SAT_NET × NGUONG_NET hay |sang − THRESHOLD_TO| ≤ SAT_SANG) thì việc còn được đếm / kê riêng ở 'sat' — lệch ở
  đó là lật nhãn quanh ngưỡng, khác lệch hẳn. Đếm thêm số ngày (giờ Việt Nam) có lượt so (điều kiện bật tuyến Rust: docs/ke-hoach-rust.md GĐ5).

    python -m trung_tam.anh_so [--tu YYYY-MM-DD] [--chi-tiet]     tóm tắt (đạt / lệch / chờ / bỏ theo mục) + các ca lệch — chỉ đọc
    python -m trung_tam.anh_so --don NGAY                          xóa việc so đã kết thúc từ NGAY ngày trước (0: mọi việc so — sau tuần
                                                                   chạy song song / bước chuyển hẳn)
Cần TRUNG_TAM_DB_URL như máy chủ."""

import argparse
import json
import sys
from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config
from trung_tam.csdl import create_db_engine

ANGLE_THRESHOLD = 0.005
KIND_NUMBER = 'anh_trang'
THRESHOLD_NET, DARK_THRESHOLD = 40, 110             # = scripts/may_chu/anh.py (test_anh_so kiểm hai bên bằng nhau)
SHARPNESS = 0.25                               # 'net' trong ±25 % ngưỡng (30–50): sát ngưỡng mờ
VN_TIME = ZoneInfo('Asia/Ho_Chi_Minh')         # đếm "số ngày có lượt so" theo ngày làm việc
BRIGHTNESS_ADJACENT = 10                                # 'sang' trong ±10 mức ngưỡng (100–120): sát ngưỡng tối


def angle_mismatch(first, second):
    """Lệch lớn nhất giữa hai bộ góc [[x, y] × 4] (0–1); một bên None → None; sai dạng → 1.0 (lệch hẳn)."""
    if not first or not second:
        return None
    try:
        return max(abs(float(left[i]) - float(right[i])) for left, right in zip(first, second, strict=True) for i in (0, 1))
    except (TypeError, ValueError, IndexError):
        return 1.0


def _compare_gt(session, params, worker):
    page_id = params.get('trang_id')
    open_job = session.execute(select(M.Job.id).where(M.Job.khoa_trung == f'do_gt:{page_id}', M.Job.trang_thai.in_(('cho', 'dang_lam')))).first()
    if open_job is not None:
        return 'cho', {}
    logs = [x for x in session.execute(select(M.AuditLog.sau).where(M.AuditLog.hanh_dong == 'tu_do_gt', M.AuditLog.doi_tuong == 'tn_ho_so',
                                                              M.AuditLog.doi_tuong_id == str(params.get('ho_so_id')))
                                   .order_by(M.AuditLog.id.desc())).scalars() if isinstance(x, dict) and x.get('trang') == page_id]
    if not logs:
        page, record = session.get(M.IntakePage, page_id), session.get(M.IntakeDossier, params.get('ho_so_id'))
        sha = session.get(M.FileRecord, page.tep_id).sha256 if page is not None else None
        if (record is None or page is None or record.trang_thai in ('da_chuyen', 'huy') or page.goc is not None or page.xoay
                or sha != (params.get('tep') or [None])[0]):
            return 'bo_qua', {}
    server = logs[0] if logs else {}
    server_corners, server_rotation = server.get('goc_tu_do'), int(server.get('xoay_tu_do') or 0)
    worker_corners, worker_rotation = worker.get('goc'), worker.get('xoay')          # xoay None: máy thợ không chắc chiều thẻ (mã QR không giải được) → lệch
    diff = angle_mismatch(server_corners, worker_corners)
    corners_match = (bool(server_corners) == bool(worker_corners)) and (diff is None or diff <= ANGLE_THRESHOLD)
    status = 'lech' if not corners_match else 'khong_chac' if worker_rotation is None else 'dat' if server_rotation == int(worker_rotation) else 'lech'
    return status, {'may_chu': {'goc': server_corners, 'xoay': server_rotation}, 'may_tho': {'goc': worker_corners, 'xoay': worker_rotation}, 'lech_goc': diff}


def _compare_cover(session, params, worker):
    record = session.get(M.IntakeDossier, params.get('ho_so_id'))
    if record is None or record.bia_rev != params.get('bia_rev'):
        return 'bia_doi', {}
    open_job = session.execute(select(M.Job.id).where(M.Job.khoa_trung == f'doc_bia:{record.id}', M.Job.trang_thai.in_(('cho', 'dang_lam')))).first()
    if open_job is not None:
        return 'cho', {}
    server, worker_code = record.ma_goi_y or '', worker.get('ma') or ''
    if worker.get('khong_chac'):                                 # bản Rust không chắc đọc trùng bản Python: máy chủ giữ phần việc này
        return 'khong_chac', {'may_chu': server}
    return ('dat' if server == worker_code else 'lech'), {'may_chu': server, 'may_tho': worker_code}


def near_threshold(measures):
    """Số đo {net, sang} (một bên) có nằm sát ngưỡng mờ / tối không."""
    try:
        return abs(float(measures['net']) - THRESHOLD_NET) <= SHARPNESS * THRESHOLD_NET or abs(float(measures['sang']) - DARK_THRESHOLD) <= BRIGHTNESS_ADJACENT
    except (KeyError, TypeError, ValueError):
        return False


def _compare_label(result):
    """ket_qua của việc so `nhan` → ('dat' | 'lech', chi tiết, sát ngưỡng?)."""
    server, rust = result.get('may_chu') or {}, result.get('rust')
    near = near_threshold(server) or (rust is not None and near_threshold(rust))
    status = 'dat' if rust is not None and sorted(server.get('nhan') or []) == sorted(rust.get('nhan') or []) else 'lech'
    return status, {'may_chu': server, 'rust': rust, 'sat_nguong': near}, near


def compare_number(session, from_=None):
    """→ {'gt' | 'bia': {'dat', 'lech', 'khong_chac', 'cho', 'bia_doi', 'bo_qua'}, 'nhan': {'dat', 'lech', 'sat', 'ngay'}: số việc (sat:
    số việc có số đo sát ngưỡng, ngay: số ngày có lượt so), 'ca_lech': [{viec_id, muc, ho_so_id, trang_id, …}], 'ca_sat': [… việc `nhan`
    sát ngưỡng]}."""
    result = {section: {'dat': 0, 'lech': 0, 'khong_chac': 0, 'cho': 0, 'bia_doi': 0, 'bo_qua': 0} for section in ('gt', 'bia')}
    result['nhan'] = {'dat': 0, 'lech': 0, 'sat': 0, 'ngay': 0}
    days = set()
    mismatches, near_cases = [], []
    query = select(M.Job).where(M.Job.loai == KIND_NUMBER, M.Job.trang_thai == 'xong', M.Job.tham_so['so'].as_boolean().is_(True))
    if from_ is not None:
        query = query.where(M.Job.xong_luc >= from_)
    for job in session.execute(query.order_by(M.Job.id)).scalars():
        params, worker = job.tham_so or {}, ((job.ket_qua or {}).get('may_tho') or {})
        section = params.get('muc')
        if section not in result:
            continue
        row = {'viec_id': job.id, 'muc': section, 'ho_so_id': params.get('ho_so_id'), 'trang_id': params.get('trang_id')}
        if section == 'nhan':
            status, detail, near = _compare_label(job.ket_qua or {})
            result['nhan'][status] += 1
            if job.xong_luc is not None:                   # ngày theo giờ Việt Nam: lượt 00:00–07:00 không tính sang ngày trước (UTC)
                days.add(job.xong_luc.astimezone(VN_TIME).date())
            if near:
                result['nhan']['sat'] += 1
                near_cases.append({**row, **detail})
            if status == 'lech' and not near:
                mismatches.append({**row, **detail})
            continue
        status, detail = (_compare_gt if section == 'gt' else _compare_cover)(session, params, worker)
        result[section][status] += 1
        if status == 'lech':
            mismatches.append({**row, **detail})
    result['nhan']['ngay'] = len(days)
    return {**result, 'ca_lech': mismatches, 'ca_sat': near_cases}


def clean(session, days):
    """Xóa việc so (anh_trang, tham_so.so) đã xong / lỗi / hủy từ `ngay` ngày trước trở về trước → số việc đã xóa. Việc so chỉ để đếm
    trong tuần chạy song song — mỗi trang GT / mỗi lần đổi bìa một dòng, không dọn thì bảng viec dài mãi."""
    from datetime import timedelta

    from sqlalchemy import delete, func
    conditions = [M.Job.loai == KIND_NUMBER, M.Job.tham_so['so'].as_boolean().is_(True), M.Job.trang_thai.in_(('xong', 'loi', 'huy'))]
    if days > 0:                                     # 0: mọi việc so đã kết thúc, không xét giờ
        conditions.append(func.coalesce(M.Job.xong_luc, M.Job.tao_luc) <= func.now() - timedelta(days=days))
    return session.execute(delete(M.Job).where(*conditions)).rowcount


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m trung_tam.anh_so', description='So kết quả ảnh của máy thợ với máy chủ (tuần chạy song song).')
    parser.add_argument('--tu', type=date.fromisoformat, help='chỉ việc xong từ ngày này (YYYY-MM-DD)')
    parser.add_argument('--chi-tiet', action='store_true', help='in từng ca lệch')
    parser.add_argument('--don', type=int, metavar='NGAY', help='xóa việc so đã kết thúc từ NGAY ngày trước (0 = mọi việc so đã kết thúc — sau '
                    'tuần chạy song song) rồi thoát')
    args = parser.parse_args(argv)
    if args.don is not None:
        with Session(create_db_engine(Config.from_env().db_url)) as session, session.begin():
            print(f'Đã xóa {clean(session, max(args.don, 0))} việc so.')
        return 0
    with Session(create_db_engine(Config.from_env().db_url)) as session:
        result = compare_number(session, args.tu)
    for section, label in (('gt', 'Dò thẻ GT'), ('bia', 'Đọc mã bìa')):
        counts = result[section]
        total = counts['dat'] + counts['lech']
        rate = f'{counts["dat"] * 100 / total:.1f} %' if total else '—'
        print(f'{label}: đạt {counts["dat"]} / {total} ({rate}), lệch {counts["lech"]}, góc đạt mà máy thợ không chắc chiều {counts["khong_chac"]}, '
              f'chờ máy chủ {counts["cho"]}, bìa đổi {counts["bia_doi"]}, máy chủ bỏ qua trang {counts["bo_qua"]}')
    counts = result['nhan']
    total = counts['dat'] + counts['lech']
    rate = f'{counts["dat"] * 100 / total:.1f} %' if total else '—'
    print(f'Nhãn mờ / tối (byte gốc, bản Rust): trùng {counts["dat"]} / {total} ({rate}), lệch {counts["lech"]}, số đo sát ngưỡng {counts["sat"]}, '
          f'{counts["ngay"]} ngày có lượt so')
    if args.chi_tiet:
        for case in result['ca_lech']:
            print(json.dumps(case, ensure_ascii=False))
        for case in result['ca_sat']:
            print('sát ngưỡng:', json.dumps(case, ensure_ascii=False))
    return 1 if result['ca_lech'] else 0


if __name__ == '__main__':
    sys.exit(main())
