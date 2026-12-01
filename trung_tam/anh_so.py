"""So kết quả ảnh của máy thợ với máy chủ trong tuần chạy song song (GĐ B của *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*,
docs/ke-hoach-rust.md GĐ5, 01/12/2026): việc `anh_trang` chế độ so (tiep_nhan.hen_so, tham_so.so) đã xong mang kết quả của máy thợ ở
ket_qua.may_tho (tuyến chỉ-Rust POST /tho/viec/{id}/anh-so); kết quả của máy chủ đọc lại từ CSDL:

- 'gt' (dò thẻ trang GT): nhật ký `tu_do_gt` mới nhất của hồ sơ có `sau.trang` = trang (goc_tu_do / xoay_tu_do); việc do_gt của trang
  còn mở → chưa so được ('cho'). Không có nhật ký: xu_ly_gt_nen không ghi gì cả khi máy chủ không ra thẻ lẫn khi nó BỎ QUA trang (trang
  đã có góc / xoay người chỉnh, hồ sơ đã chuyển / hủy, trang bị thay ảnh / xóa) — chỉ coi là "máy chủ không ra thẻ" (góc None, xoay 0)
  khi trang vẫn chưa có góc, chưa xoay, còn đúng ảnh của việc và hồ sơ chưa chuyển / hủy; còn lại 'bo_qua' (không tính). Đạt khi cùng có / không có góc, mọi tọa độ
  lệch ≤ NGUONG_GOC (0,5 % cạnh — góc lưu 0–1 theo ảnh) và cùng số độ xoay. Góc đạt mà máy thợ không quyết được chiều (xoay None —
  `anh::xoay_the` của Rust không giải được mã QR mà bản Python dựa vào) → 'khong_chac', đếm riêng: chuyển hẳn cần nhóm này gần 0.
- 'bia' (đọc mã bìa): tn_ho_so.ma_goi_y khi bia_rev vẫn bằng lúc xếp và việc doc_bia của hồ sơ đã xong; bìa đổi → bỏ ('bia_doi'). Đạt
  khi cùng mã (None = ''), so đúng từng ký tự, không chuẩn hóa khoảng trắng / hoa thường — có chủ ý: sau khi chuyển hẳn, mã máy thợ
  đọc ghi thẳng vào ma_goi_y, nên khác định dạng cũng là lệch cần sửa ở bản Rust; máy thợ báo không chắc (ocr::ma_bia nhường) → 'khong_chac'.

- 'nhan' (nhãn mờ / tối của trang vừa nhận, GĐ C hướng A — tiep_nhan.so_nhan_nen ghi thẳng việc đã xong, không qua máy thợ): bản Python
  (do_anh trên ảnh đã chuẩn hóa lưu trong kho) với bản Rust (banin_loi.anh_do_anh_tep trên BYTE GỐC gửi lên — như tuyến gửi trang bản
  Rust sẽ làm). Đạt khi cùng tập nhãn (ít điểm ảnh / mờ / tối); bản Rust không giải được ảnh → lệch. Số đo bên nào nằm sát ngưỡng
  (|net − NGUONG_NET| ≤ SAT_NET × NGUONG_NET hay |sang − NGUONG_TOI| ≤ SAT_SANG) thì việc còn được đếm / kê riêng ở 'sat' — lệch ở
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
from trung_tam.cau_hinh import CauHinh
from trung_tam.csdl import tao_engine

NGUONG_GOC = 0.005
LOAI_SO = 'anh_trang'
NGUONG_NET, NGUONG_TOI = 40, 110             # = scripts/may_chu/anh.py (test_anh_so kiểm hai bên bằng nhau)
SAT_NET = 0.25                               # 'net' trong ±25 % ngưỡng (30–50): sát ngưỡng mờ
GIO_VN = ZoneInfo('Asia/Ho_Chi_Minh')         # đếm "số ngày có lượt so" theo ngày làm việc
SAT_SANG = 10                                # 'sang' trong ±10 mức ngưỡng (100–120): sát ngưỡng tối


def lech_goc(a, b):
    """Lệch lớn nhất giữa hai bộ góc [[x, y] × 4] (0–1); một bên None → None; sai dạng → 1.0 (lệch hẳn)."""
    if not a or not b:
        return None
    try:
        return max(abs(float(p[i]) - float(q[i])) for p, q in zip(a, b, strict=True) for i in (0, 1))
    except (TypeError, ValueError, IndexError):
        return 1.0


def _gt(phien, ts, mt):
    trang = ts.get('trang_id')
    mo = phien.execute(select(M.Viec.id).where(M.Viec.khoa_trung == f'do_gt:{trang}', M.Viec.trang_thai.in_(('cho', 'dang_lam')))).first()
    if mo is not None:
        return 'cho', {}
    nk = [x for x in phien.execute(select(M.NhatKy.sau).where(M.NhatKy.hanh_dong == 'tu_do_gt', M.NhatKy.doi_tuong == 'tn_ho_so',
                                                              M.NhatKy.doi_tuong_id == str(ts.get('ho_so_id')))
                                   .order_by(M.NhatKy.id.desc())).scalars() if isinstance(x, dict) and x.get('trang') == trang]
    if not nk:
        t, h = phien.get(M.TnTrang, trang), phien.get(M.TnHoSo, ts.get('ho_so_id'))
        sha = phien.get(M.Tep, t.tep_id).sha256 if t is not None else None
        if (h is None or t is None or h.trang_thai in ('da_chuyen', 'huy') or t.goc is not None or t.xoay
                or sha != (ts.get('tep') or [None])[0]):
            return 'bo_qua', {}
    py = nk[0] if nk else {}
    py_goc, py_xoay = py.get('goc_tu_do'), int(py.get('xoay_tu_do') or 0)
    mt_goc, mt_xoay = mt.get('goc'), mt.get('xoay')          # xoay None: máy thợ không chắc chiều thẻ (mã QR không giải được) → lệch
    l = lech_goc(py_goc, mt_goc)
    goc_dat = (bool(py_goc) == bool(mt_goc)) and (l is None or l <= NGUONG_GOC)
    tt = 'lech' if not goc_dat else 'khong_chac' if mt_xoay is None else 'dat' if py_xoay == int(mt_xoay) else 'lech'
    return tt, {'may_chu': {'goc': py_goc, 'xoay': py_xoay}, 'may_tho': {'goc': mt_goc, 'xoay': mt_xoay}, 'lech_goc': l}


def _bia(phien, ts, mt):
    h = phien.get(M.TnHoSo, ts.get('ho_so_id'))
    if h is None or h.bia_rev != ts.get('bia_rev'):
        return 'bia_doi', {}
    mo = phien.execute(select(M.Viec.id).where(M.Viec.khoa_trung == f'doc_bia:{h.id}', M.Viec.trang_thai.in_(('cho', 'dang_lam')))).first()
    if mo is not None:
        return 'cho', {}
    py, may = h.ma_goi_y or '', mt.get('ma') or ''
    if mt.get('khong_chac'):                                 # bản Rust không chắc đọc trùng bản Python: máy chủ giữ phần việc này
        return 'khong_chac', {'may_chu': py}
    return ('dat' if py == may else 'lech'), {'may_chu': py, 'may_tho': may}


def sat_nguong(d):
    """Số đo {net, sang} (một bên) có nằm sát ngưỡng mờ / tối không."""
    try:
        return abs(float(d['net']) - NGUONG_NET) <= SAT_NET * NGUONG_NET or abs(float(d['sang']) - NGUONG_TOI) <= SAT_SANG
    except (KeyError, TypeError, ValueError):
        return False


def _nhan(kq):
    """ket_qua của việc so `nhan` → ('dat' | 'lech', chi tiết, sát ngưỡng?)."""
    py, rs = kq.get('may_chu') or {}, kq.get('rust')
    sat = sat_nguong(py) or (rs is not None and sat_nguong(rs))
    tt = 'dat' if rs is not None and sorted(py.get('nhan') or []) == sorted(rs.get('nhan') or []) else 'lech'
    return tt, {'may_chu': py, 'rust': rs, 'sat_nguong': sat}, sat


def so(phien, tu=None):
    """→ {'gt' | 'bia': {'dat', 'lech', 'khong_chac', 'cho', 'bia_doi', 'bo_qua'}, 'nhan': {'dat', 'lech', 'sat', 'ngay'}: số việc (sat:
    số việc có số đo sát ngưỡng, ngay: số ngày có lượt so), 'ca_lech': [{viec_id, muc, ho_so_id, trang_id, …}], 'ca_sat': [… việc `nhan`
    sát ngưỡng]}."""
    kq = {m: {'dat': 0, 'lech': 0, 'khong_chac': 0, 'cho': 0, 'bia_doi': 0, 'bo_qua': 0} for m in ('gt', 'bia')}
    kq['nhan'] = {'dat': 0, 'lech': 0, 'sat': 0, 'ngay': 0}
    ngay = set()
    ca, ca_sat = [], []
    cau = select(M.Viec).where(M.Viec.loai == LOAI_SO, M.Viec.trang_thai == 'xong', M.Viec.tham_so['so'].as_boolean().is_(True))
    if tu is not None:
        cau = cau.where(M.Viec.xong_luc >= tu)
    for v in phien.execute(cau.order_by(M.Viec.id)).scalars():
        ts, mt = v.tham_so or {}, ((v.ket_qua or {}).get('may_tho') or {})
        muc = ts.get('muc')
        if muc not in kq:
            continue
        dong = {'viec_id': v.id, 'muc': muc, 'ho_so_id': ts.get('ho_so_id'), 'trang_id': ts.get('trang_id')}
        if muc == 'nhan':
            tt, ct, sat = _nhan(v.ket_qua or {})
            kq['nhan'][tt] += 1
            if v.xong_luc is not None:                   # ngày theo giờ Việt Nam: lượt 00:00–07:00 không tính sang ngày trước (UTC)
                ngay.add(v.xong_luc.astimezone(GIO_VN).date())
            if sat:
                kq['nhan']['sat'] += 1
                ca_sat.append({**dong, **ct})
            if tt == 'lech' and not sat:
                ca.append({**dong, **ct})
            continue
        tt, ct = (_gt if muc == 'gt' else _bia)(phien, ts, mt)
        kq[muc][tt] += 1
        if tt == 'lech':
            ca.append({**dong, **ct})
    kq['nhan']['ngay'] = len(ngay)
    return {**kq, 'ca_lech': ca, 'ca_sat': ca_sat}


def don(phien, ngay):
    """Xóa việc so (anh_trang, tham_so.so) đã xong / lỗi / hủy từ `ngay` ngày trước trở về trước → số việc đã xóa. Việc so chỉ để đếm
    trong tuần chạy song song — mỗi trang GT / mỗi lần đổi bìa một dòng, không dọn thì bảng viec dài mãi."""
    from datetime import timedelta

    from sqlalchemy import delete, func
    dk = [M.Viec.loai == LOAI_SO, M.Viec.tham_so['so'].as_boolean().is_(True), M.Viec.trang_thai.in_(('xong', 'loi', 'huy'))]
    if ngay > 0:                                     # 0: mọi việc so đã kết thúc, không xét giờ
        dk.append(func.coalesce(M.Viec.xong_luc, M.Viec.tao_luc) <= func.now() - timedelta(days=ngay))
    return phien.execute(delete(M.Viec).where(*dk)).rowcount


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m trung_tam.anh_so', description='So kết quả ảnh của máy thợ với máy chủ (tuần chạy song song).')
    ap.add_argument('--tu', type=date.fromisoformat, help='chỉ việc xong từ ngày này (YYYY-MM-DD)')
    ap.add_argument('--chi-tiet', action='store_true', help='in từng ca lệch')
    ap.add_argument('--don', type=int, metavar='NGAY', help='xóa việc so đã kết thúc từ NGAY ngày trước (0 = mọi việc so đã kết thúc — sau '
                    'tuần chạy song song) rồi thoát')
    a = ap.parse_args(argv)
    if a.don is not None:
        with Session(tao_engine(CauHinh.tu_moi_truong().db_url)) as p, p.begin():
            print(f'Đã xóa {don(p, max(a.don, 0))} việc so.')
        return 0
    with Session(tao_engine(CauHinh.tu_moi_truong().db_url)) as p:
        kq = so(p, a.tu)
    for muc, ten in (('gt', 'Dò thẻ GT'), ('bia', 'Đọc mã bìa')):
        d = kq[muc]
        tong = d['dat'] + d['lech']
        ty = f'{d["dat"] * 100 / tong:.1f} %' if tong else '—'
        print(f'{ten}: đạt {d["dat"]} / {tong} ({ty}), lệch {d["lech"]}, góc đạt mà máy thợ không chắc chiều {d["khong_chac"]}, '
              f'chờ máy chủ {d["cho"]}, bìa đổi {d["bia_doi"]}, máy chủ bỏ qua trang {d["bo_qua"]}')
    d = kq['nhan']
    tong = d['dat'] + d['lech']
    ty = f'{d["dat"] * 100 / tong:.1f} %' if tong else '—'
    print(f'Nhãn mờ / tối (byte gốc, bản Rust): trùng {d["dat"]} / {tong} ({ty}), lệch {d["lech"]}, số đo sát ngưỡng {d["sat"]}, '
          f'{d["ngay"]} ngày có lượt so')
    if a.chi_tiet:
        for c in kq['ca_lech']:
            print(json.dumps(c, ensure_ascii=False))
        for c in kq['ca_sat']:
            print('sát ngưỡng:', json.dumps(c, ensure_ascii=False))
    return 1 if kq['ca_lech'] else 0


if __name__ == '__main__':
    sys.exit(main())
