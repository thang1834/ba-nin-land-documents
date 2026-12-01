"""Xóa theo hồ sơ và xóa ảnh hồ sơ đã bàn giao quá hạn — lệnh của quản trị viên (BM-13, người dùng chốt 29/11/2026; tuyến ở
trung_tam/routers/quan_tri_xoa.py, nút ở trang Quản trị → Hạn lưu).

Hồ sơ = mọi thứ của một mã hồ sơ (so bằng config.khoa_ma_ho_so) trong MỘT địa bàn:
  - tệp trên máy chủ: ảnh trang Tiếp nhận (+ PDF đã ghép lúc chuyển), PDF hồ sơ của phiên OCR (ho_so_tep), bản quét chờ OCR
    (ho_so_quet), tệp cây tệp nằm dưới thư mục / mang tên mã (tep_dia_ban), PDF đơn / CCCD / chữ ký / hai mặt thẻ của đơn ĐKĐĐ;
  - hàng có dữ liệu cá nhân: dòng rà soát, đơn ĐKĐĐ, dòng sổ theo dõi ghi mã này, dòng danh sách đã làm, kết quả OCR (ho_so).

xoa_theo_yeu_cau (khi dân yêu cầu / nhập nhầm): xóa các tệp trên; ẩn danh hàng — bỏ họ tên, số giấy tờ, ngày sinh, giới tính, địa chỉ
thường trú (giữ mã, tờ / thửa, địa chỉ thửa, ngày); dòng rà soát thành Loại bỏ, đơn thành Đã hủy (ô Thông tin chủ đơn đã tự điền trả về
như trước — chu_don.dien_chu); bỏ trước / sau của các dòng lich_su / nhat_ky của hồ sơ (dòng còn: ai, lúc, việc) qua đường có kiểm soát
của trigger chỉ-thêm (migration dcb436a69fc2: cờ phiên banin.an_danh, chỉ được đặt trước / sau thành rỗng); lần sửa của chính lệnh này
không vào lich_su / tn_lich_su. Một dòng nhat_ky `xoa_theo_yeu_cau` (ai, lúc, lý do, số đếm) — không chép dữ liệu đã xóa vào đâu cả.

xoa_anh_ban_giao (giữ suốt dự án, dọn ảnh sau bàn giao): hồ sơ mà lần bàn giao gần nhất (ban_giao) cũ hơn THANG_BAN_GIAO tháng — chỉ xóa
các tệp trên, hàng giữ nguyên (mã, tờ / thửa, ngày). Mỗi địa bàn một dòng nhat_ky `xoa_anh_ban_giao` (số hồ sơ, số tệp, danh sách mã).

Cả hai KHÔNG đụng Drive: khi Drive giữ bản gốc kho tệp, bản trên Drive còn nguyên (quản trị viên xóa tay nếu cần); bản trong data/ của
máy quản trị và báo cáo Bước 5 đã xuất (một tệp nhiều hồ sơ) cũng không đổi. Bên gọi xóa tệp khỏi đĩa SAU khi giao dịch ghi xong (xoa_dia)."""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import Text, cast, delete, func, null, or_, select, text, update

from trung_tam import lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

GIO_VN = timezone(timedelta(hours=7))
THANG_BAN_GIAO = 12
# cột báo cáo của dòng rà soát mang dữ liệu cá nhân (scripts/ocr/review.DATA_COLUMNS): họ tên, số định danh, ngày sinh, giới tính, địa
# chỉ thường trú, người sử dụng hiện tại (tên, CCCD, địa chỉ), số CMND trên GCN
COT_RIENG = ('H', 'I', 'J', 'K', 'L', 'O', 'P', 'Q', 'AZ')
COT_SO_MA = ('Hồ sơ GCN/GT', 'Đơn ĐKĐĐ')                                 # cột sổ theo dõi ghi mã hồ sơ (scripts/2_gcn_tracker.py)
COT_SO_RIENG = ('Chủ sử dụng xác minh', 'Tên file GCN', 'Tên file CCCD')
GHI_CHU = 'Đã xóa dữ liệu cá nhân theo yêu cầu'
CAU_DRIVE = 'Bản trên Drive (kho tệp, sao lưu) và trong data/ của máy quản trị không bị xóa — xóa tay nếu cần.'
DAI_TOI_THIEU = 5                       # chuỗi cá nhân ngắn hơn (giới tính, năm sinh…) không dùng để dò dòng nhật ký


def _khoa():
    return TN.loi()[0].khoa_ma_ho_so


def _khop_duong(duong, k, khoa):
    """Đường dẫn có một khúc là thư mục mã, hay tệp "<mã> - GCN…" / "<mã> - GT…"."""
    for khuc in (duong or '').split('/'):
        m = re.match(r'^(.+?) - (?:GCN|GT)\b', khuc)
        if khoa(khuc) == k or (m and khoa(m.group(1)) == k):
            return True
    return False


def _co_ma(o, k, khoa):
    return any(khoa(x) == k for x in re.split(r'[,;\n]', str(o or '')) if x.strip())


def tim(phien, db_id, ma):
    """Mọi thứ của mã `ma` ở địa bàn → dict danh sách id / bản ghi (không đọc nội dung lớn)."""
    khoa = _khoa()
    k = khoa(ma)
    po = select(M.PhienOcr.id).where(M.PhienOcr.dia_ban_id == db_id)
    tn = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == db_id, M.TnHoSo.khoa_ma == k)).scalars().all()
    ho_so = [i for i, m in phien.execute(select(M.HoSo.id, M.HoSo.ma).where(M.HoSo.phien_ocr_id.in_(po))) if khoa(m) == k]
    dong = [i for i, m in phien.execute(select(M.RaSoatDong.id, M.RaSoatDong.ma_ho_so).where(M.RaSoatDong.phien_ocr_id.in_(po)))
            if khoa(m) == k]
    quet = [i for i, d in phien.execute(select(M.HoSoQuet.id, M.HoSoQuet.duong).where(M.HoSoQuet.dia_ban_id == db_id))
            if _khop_duong(d, k, khoa)]
    cay = [i for i, d in phien.execute(select(M.TepDiaBan.id, M.TepDiaBan.duong).where(M.TepDiaBan.dia_ban_id == db_id))
           if _khop_duong(d, k, khoa)]
    don = phien.execute(select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == db_id, M.DonDkdd.khoa_ma == k)).scalars().all()
    so = [t.id for t in phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.dia_ban_id == db_id,
                                                                  or_(*(M.TheoDoiThua.gia_tri.has_key(c) for c in COT_SO_MA)))).scalars()
          if any(_co_ma(t.gia_tri.get(c), k, khoa) for c in COT_SO_MA)]
    da_lam = [i for (i,) in phien.execute(select(M.DaLamDong.id).where(M.DaLamDong.dia_ban_id == db_id, M.DaLamDong.khoa_ma == k))]
    return {'k': k, 'tn': tn, 'ho_so': ho_so, 'dong': dong, 'quet': quet, 'cay': cay, 'don': don, 'so': so, 'da_lam': da_lam}


def _tep_cua(phien, t):
    """Id tệp của mọi thứ trong `t` (kết quả tim) → set."""
    tn_ids = [h.id for h in t['tn']]
    ids = set(phien.execute(select(M.TnTrang.tep_id).where(M.TnTrang.ho_so_id.in_(tn_ids))).scalars())
    sha = [x.get('sha256') for h in t['tn'] for x in ((h.chuyen or {}).get('tep') or []) if isinstance(x, dict)]
    if sha:
        ids |= set(phien.execute(select(M.Tep.id).where(M.Tep.sha256.in_([s for s in sha if s]))).scalars())
    ids |= set(phien.execute(select(M.HoSoTep.tep_id).where(M.HoSoTep.ho_so_id.in_(t['ho_so']))).scalars())
    ids |= set(phien.execute(select(M.HoSoQuet.tep_id).where(M.HoSoQuet.id.in_(t['quet']))).scalars())
    ids |= set(phien.execute(select(M.TepDiaBan.tep_id).where(M.TepDiaBan.id.in_(t['cay']))).scalars())
    for d in t['don']:
        ids |= {x for x in (d.tep_don_id, d.tep_cccd_id, d.tep_chu_ky_id, d.tep_truoc_id, d.tep_sau_id, d.chu_ky_cho_tep_id) if x}
    return ids


def dem(phien, t):
    """Số đếm (không dữ liệu cá nhân) cho phần xem trước và dòng nhật ký."""
    return {'ho_so_tiep_nhan': len(t['tn']),
            'trang_tiep_nhan': phien.execute(select(func.count()).select_from(M.TnTrang)
                                             .where(M.TnTrang.ho_so_id.in_([h.id for h in t['tn']]))).scalar(),
            'ho_so_ocr': len(t['ho_so']), 'ban_quet': len(t['quet']), 'tep_cay': len(t['cay']), 'don': len(t['don']),
            'dong_ra_soat': len(t['dong']), 'dong_so_theo_doi': len(t['so']), 'dong_da_lam': len(t['da_lam']),
            'tep': len(_tep_cua(phien, t))}


def _bo_tep(phien, t):
    """Bỏ mọi chỗ trỏ tới tệp của hồ sơ rồi xóa các tệp không còn ai dùng (tệp chung với hồ sơ khác giữ) → [sha256 đã xóa khỏi CSDL]."""
    ids = _tep_cua(phien, t)
    tn_ids = [h.id for h in t['tn']]
    phien.execute(delete(M.TnTrang).where(M.TnTrang.ho_so_id.in_(tn_ids)))
    luc = datetime.now(GIO_VN).isoformat(timespec='seconds')
    for h in t['tn']:
        h.chuyen = {**(h.chuyen or {}), 'don_anh': luc}            # như Dọn ảnh cũ: không thu hồi được nữa
        TN._sua(h)
        TN.phat(phien, 'sua', h)
    phien.execute(delete(M.HoSoTep).where(M.HoSoTep.ho_so_id.in_(t['ho_so'])))
    phien.execute(delete(M.HoSoQuet).where(M.HoSoQuet.id.in_(t['quet'])))
    phien.execute(delete(M.TepDiaBan).where(M.TepDiaBan.id.in_(t['cay'])))
    for d in t['don']:
        d.tep_don_id = d.tep_cccd_id = d.tep_chu_ky_id = d.tep_truoc_id = d.tep_sau_id = d.chu_ky_cho_tep_id = None
    phien.flush()
    xoa = []
    for tid in sorted(ids):
        tep = phien.get(M.Tep, tid)
        if tep is None:
            continue
        lop = phien.begin_nested()
        try:
            phien.delete(tep)
            phien.flush()
            lop.commit()
            xoa.append(tep.sha256)
        except Exception:                                           # còn chỗ khác dùng (khóa ngoại RESTRICT): giữ
            lop.rollback()
    return xoa


def xoa_dia(kho, xoa):
    """Sau khi giao dịch ghi xong: bỏ các tệp đã xóa khỏi đĩa máy chủ (không gọi Drive)."""
    for sha in xoa:
        if kho is not None:
            kho.duong(sha).unlink(missing_ok=True)
            TN.xoa_lam_ro(kho, sha)


def _chuoi_rieng(phien, t):
    """Các chuỗi cá nhân của hồ sơ (để dò dòng nhật ký / lịch sử còn mang chúng) — đọc TRƯỚC khi ẩn danh, chỉ giữ trong bộ nhớ."""
    out = set()
    for gt in phien.execute(select(M.RaSoatDong.gia_tri).where(M.RaSoatDong.id.in_(t['dong']))).scalars():
        out |= {str(gt.get(c)).strip() for c in COT_RIENG if isinstance(gt.get(c), (str, int))}
    for d in t['don']:
        out |= {d.ho_ten.strip(), str((d.dien_chu or {}).get('ten') or '').strip()}
        than = (d.form or {}).get('than')
        o = than.get('du_lieu') if isinstance(than, dict) and isinstance(than.get('du_lieu'), dict) else {}
        out |= {str(v).strip() for k, v in o.items() if isinstance(v, str) and re.search(r'ten|cccd|cmnd|so_giay|sinh|dia_chi_tt|thuong_tru', k)}
    for gt in phien.execute(select(M.TheoDoiThua.gia_tri).where(M.TheoDoiThua.id.in_(t['so']))).scalars():
        out.add(str(gt.get('Chủ sử dụng xác minh') or '').strip())
    out |= {str(c or '').strip() for c in phien.execute(select(M.DaLamDong.chu).where(M.DaLamDong.id.in_(t['da_lam']))).scalars()}
    return sorted(x for x in out if len(x) >= DAI_TOI_THIEU)


def _xoa_vet(phien, db_id, t, chuoi, ban_ghi):
    """Bỏ trước / sau của dòng lich_su / nhat_ky mang dữ liệu của hồ sơ: theo bản ghi bị ẩn danh, theo mã, theo lượt hiện tại, và mọi dòng
    của địa bàn còn chứa một chuỗi cá nhân của hồ sơ. Trigger chỉ-thêm chỉ cho đặt hai cột đó thành rỗng khi cờ banin.an_danh bật."""
    khoa = _khoa()
    dk_ls = [M.LichSu.ban_ghi_id.in_(ids) & (M.LichSu.bang == bang) for bang, ids in ban_ghi.items() if ids]
    dk_nk = [M.NhatKy.doi_tuong_id.in_([str(i) for i in ids]) & (M.NhatKy.doi_tuong == bang) for bang, ids in ban_ghi.items() if ids]
    luot = (phien.info.get('lich_su') or {}).get('luot')
    if luot:
        dk_nk.append(M.NhatKy.luot == luot)
    for c in chuoi:
        mau = '%' + c.replace('\\', '\\\\').replace('%', r'\%').replace('_', r'\_') + '%'
        dk_ls.append(func.concat(cast(M.LichSu.truoc, Text), cast(M.LichSu.sau, Text)).like(mau))
        dk_nk.append(func.concat(cast(M.NhatKy.truoc, Text), cast(M.NhatKy.sau, Text)).like(mau))
    so = 0
    if dk_ls:
        so += phien.execute(update(M.LichSu).where(M.LichSu.dia_ban_id == db_id, or_(*dk_ls),
                                                    or_(M.LichSu.truoc.is_not(None), M.LichSu.sau.is_not(None)))
                            .values(truoc=null(), sau=null())).rowcount
    ma_nk = [i for i, m in phien.execute(select(M.NhatKy.id, M.NhatKy.ma).where(M.NhatKy.dia_ban_id == db_id, M.NhatKy.ma.is_not(None),
                                                                                  M.NhatKy.hanh_dong != 'xoa_theo_yeu_cau'))
             if khoa(m) == t['k']]
    if ma_nk:
        dk_nk.append(M.NhatKy.id.in_(ma_nk))
    so += phien.execute(update(M.NhatKy).where(or_(M.NhatKy.dia_ban_id == db_id, M.NhatKy.dia_ban_id.is_(None)), or_(*dk_nk),
                                                or_(M.NhatKy.truoc.is_not(None), M.NhatKy.sau.is_not(None)))
                        .values(truoc=null(), sau=null())).rowcount
    return so


def _co(phien, gia_tri):
    phien.execute(text("SELECT set_config('banin.an_danh', :g, true)"), {'g': gia_tri})


def xoa_theo_yeu_cau(phien, ai, db_id, ma, ly_do):
    """Lệnh xóa theo hồ sơ → (số đếm, [sha256 cần bỏ khỏi đĩa]). Không thấy gì của mã → ({…0}, []) và không ghi gì."""
    from trung_tam import chu_don
    lich_su.dat(phien, ai, nguon='tay')
    t = tim(phien, db_id, ma)
    so = dem(phien, t)
    if not any(v for v in so.values()):
        return so, []
    chuoi = _chuoi_rieng(phien, t)
    ban_ghi = {'ra_soat_dong': t['dong'], 'don_dkdd': [d.id for d in t['don']], 'theo_doi_thua': t['so'],
               'tn_ho_so': [h.id for h in t['tn']]}
    _co(phien, 'on')                                       # cờ chỉ sống trong giao dịch này (set_config … true); lỗi → rollback cả lượt
    for d in t['don']:
        if d.dien_chu:
            chu_don.dien_chu(phien, ai, d, xoa=True)         # ô Thông tin chủ đơn này đã tự điền trả về như trước
        d.ho_ten, d.form, d.dien_chu, d.chu_ky_cho_boi = '', {'thua': chu_don.thua_cua(d)}, None, ''
        d.trang_thai, d.phien_ban, d.sua_luc = 'huy', d.phien_ban + 1, func.now()
    phien.flush()
    xoa = _bo_tep(phien, t)
    phien.execute(delete(M.HoSo).where(M.HoSo.id.in_(t['ho_so'])))
    for r in phien.execute(select(M.RaSoatDong).where(M.RaSoatDong.id.in_(t['dong']))).scalars():
        r.gia_tri = {c: v for c, v in r.gia_tri.items() if c not in COT_RIENG}
        r.may, r.ghi_chu, r.trang_thai = {}, GHI_CHU, _loai()
        r.phien_ban, r.sua_luc = r.phien_ban + 1, func.now()
    for s in phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.id.in_(t['so']))).scalars():
        s.gia_tri = {c: v for c, v in s.gia_tri.items() if c not in COT_SO_RIENG}
        s.phien_ban, s.sua_luc = s.phien_ban + 1, func.now()
    phien.execute(update(M.DaLamDong).where(M.DaLamDong.id.in_(t['da_lam'])).values(chu=None))
    phien.execute(delete(M.TnLichSu).where(M.TnLichSu.ho_so_id.in_([h.id for h in t['tn']])))
    phien.flush()
    so['dong_nhat_ky'] = _xoa_vet(phien, db_id, t, chuoi, ban_ghi)
    _co(phien, '')
    for d in t['don']:
        phien.refresh(d)
        _phat_don(phien, d)
    nhat_ky.ghi(phien, ai, 'xoa_theo_yeu_cau', 'ho_so', ma, sau={'ma': ma, 'ly_do': ly_do, 'dem': so}, dia_ban_id=db_id)
    return so, xoa


def _loai():
    from trung_tam.ra_soat import loi as loi_rs
    return loi_rs()[1].STATUS_LOAI


def _phat_don(phien, d):
    from trung_tam import dong_bo
    dong_bo.phat(phien, 'sua', 'don_dkdd', d.id, d.dia_ban_id, {'ngay_luu': d.ngay_luu.isoformat(), 'trang_thai': d.trang_thai,
                                                               'phien_ban': d.phien_ban})


# ------------------------------------------------------------------------------------------------------------ ảnh hồ sơ đã bàn giao
def ma_ban_giao_qua_han(phien, db_id):
    """Mã hồ sơ của địa bàn mà lần bàn giao gần nhất cũ hơn THANG_BAN_GIAO tháng → [mã] (theo khóa, một mã mỗi hồ sơ)."""
    moc = func.now() - text(f"interval '{THANG_BAN_GIAO} months'")
    cau = (select(func.min(M.BanGiao.ma_ho_so)).where(M.BanGiao.dia_ban_id == db_id).group_by(M.BanGiao.khoa_ma)
           .having(func.max(M.BanGiao.tao_luc) < moc).order_by(func.min(M.BanGiao.ma_ho_so)))
    return list(phien.execute(cau).scalars())


def xem_anh_ban_giao(phien, db_id):
    """Xem trước: mã + số tệp còn trên máy chủ của từng hồ sơ quá hạn (hồ sơ không còn tệp nào thì bỏ)."""
    out = []
    for ma in ma_ban_giao_qua_han(phien, db_id):
        n = len(_tep_cua(phien, tim(phien, db_id, ma)))
        if n:
            out.append({'ma': ma, 'tep': n})
    return out


def xoa_anh_ban_giao(phien, ai, db_id):
    """Xóa tệp của mọi hồ sơ quá hạn sau bàn giao, giữ hàng → (tóm tắt, [sha256 cần bỏ khỏi đĩa])."""
    lich_su.dat(phien, ai, nguon='tay')
    xoa, ma = [], []
    for m in ma_ban_giao_qua_han(phien, db_id):
        t = tim(phien, db_id, m)
        if _tep_cua(phien, t):
            xoa += _bo_tep(phien, t)
            ma.append(m)
    tom = {'ho_so': len(ma), 'tep_xoa': len(xoa)}
    if ma:
        nhat_ky.ghi(phien, ai, 'xoa_anh_ban_giao', 'dia_ban', db_id, sau={**tom, 'thang': THANG_BAN_GIAO, 'ma': ma}, dia_ban_id=db_id)
    return tom, xoa
