"""Xóa theo hồ sơ và xóa ảnh hồ sơ đã bàn giao quá hạn — lệnh của quản trị viên (BM-13, người dùng chốt 29/11/2026; tuyến ở
trung_tam/routers/quan_tri_xoa.py, nút ở trang Quản trị → Hạn lưu).

Hồ sơ = mọi thứ của một mã hồ sơ (so bằng config.khoa_ma_ho_so; mã có khóa rỗng — ".", "***" — bị từ chối) trong MỘT địa bàn:
  - tệp trên máy chủ: ảnh trang Tiếp nhận (+ PDF đã ghép lúc chuyển), PDF hồ sơ của phiên OCR (ho_so_tep), bản quét chờ OCR
    (ho_so_quet), tệp cây tệp nằm dưới thư mục / mang tên mã (tep_dia_ban), PDF đơn / CCCD / chữ ký / hai mặt thẻ của đơn ĐKĐĐ, ảnh gốc
    CCCD / chữ ký của đơn đang mở (don_mo) mà đơn đã lưu từ đó;
  - hàng có dữ liệu cá nhân: dòng rà soát, đơn ĐKĐĐ, đơn đang mở, dòng sổ theo dõi ghi mã này, dòng danh sách đã làm, kết quả OCR (ho_so).
Tệp còn chỗ khác dùng (hồ sơ khác, địa bàn khác đã tải lên) thì giữ — số đếm `tep_giu`.

xoa_theo_yeu_cau (khi dân yêu cầu / nhập nhầm): xóa các tệp trên; ẩn danh hàng — bỏ họ tên, số giấy tờ, ngày sinh, giới tính, địa chỉ
thường trú, pháp nhân, lý do thay đổi (giữ mã, tờ / thửa, địa chỉ thửa, ngày); dòng rà soát thành Loại bỏ, đơn thành Đã hủy (ô Thông tin
chủ đơn đã tự điền trả về như trước — chu_don.dien_chu); khóa tìm của sổ tính lại; dòng sổ ghi cả mã hồ sơ khác chỉ bị bỏ mã này khỏi
ô (dữ liệu, lịch sử giữ); sự kiện cũ của các dòng bỏ phần `dong`, sự kiện mới phát cho dòng vừa sửa; bỏ trước / sau của các dòng
lich_su / nhat_ky GẮN với hồ sơ (bản ghi bị ẩn danh, mã hồ sơ, lượt hiện tại, lần ghi ô Thông tin chủ của thửa đơn đã tự điền có giá
trị đúng bằng họ tên đã điền — không dò chuỗi tự do: tên / địa chỉ / ngày sinh giống nhau giữa hai hồ sơ không làm mất lịch sử hồ sơ
khác) qua đường có kiểm soát của trigger chỉ-thêm (migration dcb436a69fc2: cờ phiên banin.an_danh mang danh sách bản ghi đang ẩn danh và
id từng dòng nhat_ky / lich_su được bỏ nội dung). Từ chối khi địa bàn có việc OCR chờ / đang
chạy đụng tới mã (máy thợ chạy xong sẽ ghi lại dữ liệu). Một dòng nhat_ky `xoa_theo_yeu_cau` (ai, lúc, lý do, số đếm) — không chép dữ
liệu đã xóa vào đâu cả.

xoa_anh_ban_giao (giữ suốt dự án, dọn ảnh sau bàn giao): hồ sơ mà lần bàn giao gần nhất (ban_giao) cũ hơn THANG_BAN_GIAO tháng — chỉ xóa
tệp vào kho TRƯỚC lần bàn giao đó, hàng giữ nguyên (mã, tờ / thửa, ngày). Chỉ khi Drive giữ bản gốc kho tệp và mọi tệp sẽ xóa của hồ sơ
đã có dấu lên Drive (như trung_tam.han_luu); hồ sơ có tệp chưa lên Drive hay đang có việc OCR mở thì bỏ qua (kết quả ghi lý do). Mỗi địa
bàn một dòng nhat_ky `xoa_anh_ban_giao` (số hồ sơ, số tệp, danh sách mã).

Cả hai KHÔNG gọi Drive: bản trên Drive còn nguyên (quản trị viên xóa tay nếu cần); bản trong data/ của máy quản trị và báo cáo Bước 5 đã
xuất (một tệp nhiều hồ sơ) cũng không đổi. Bên gọi xóa tệp khỏi đĩa SAU khi giao dịch ghi xong, như Dọn ảnh cũ (xoa_dia): từng tệp dưới
khóa theo sha256 và chỉ khi không còn dòng `tep` nào (tiep_nhan.xoa_tep_neu_bo — tệp cùng nội dung vừa được gửi lại thì giữ), hay qua
hàng việc của máy làm việc (tiep_nhan.hen_xoa_anh) khi TRUNG_TAM_NEN_HANG_VIEC bật."""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, null, or_, select, text, true, update

from trung_tam import lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

GIO_VN = timezone(timedelta(hours=7))
THANG_BAN_GIAO = 12
# cột báo cáo của dòng rà soát mang dữ liệu cá nhân (scripts/ocr/review.DATA_COLUMNS): họ tên, số định danh, ngày sinh, giới tính, địa
# chỉ thường trú, pháp nhân + vai trò, người sử dụng hiện tại (tên, CCCD, địa chỉ), lý do thay đổi (chữ tự do), số CMND trên GCN
COT_RIENG = ('H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'AZ')
COT_SO_MA = ('Hồ sơ GCN/GT', 'Đơn ĐKĐĐ')                                 # cột sổ theo dõi ghi mã hồ sơ (scripts/2_gcn_tracker.py)
COT_SO_RIENG = ('Chủ sử dụng xác minh', 'Tên file GCN', 'Tên file CCCD')
COT_CHU = 'Thông tin chủ'                                                 # chu_don.COT — ô đơn tự điền vào danh sách phân loại
BANG_LICH_SU = ('ra_soat_dong', 'don_dkdd', 'theo_doi_thua')             # bảng có trigger lich_su_ghi mà lệnh này ẩn danh
NHAT_KY_LENH = ('xoa_theo_yeu_cau', 'xoa_anh_ban_giao')                  # dòng nhật ký của chính hai lệnh này: không bao giờ bỏ nội dung
GHI_CHU = 'Đã xóa dữ liệu cá nhân theo yêu cầu'
CAU_DRIVE = 'Bản trên Drive (kho tệp, sao lưu) và trong data/ của máy quản trị không bị xóa — xóa tay nếu cần.'
_KHUC = re.compile(r'[0-9a-z]+')


def _khoa():
    return TN.loi()[0].khoa_ma_ho_so


def ma_hop_le(ma):
    """Mã có khóa so khác rỗng ("." / "..." / "***" / khoảng trắng → khóa rỗng, sẽ khớp mọi dòng không mã → không nhận)."""
    return bool(_khoa()(ma or ''))


def _loc(cot, k):
    """Lọc thô trong SQL trước khi so đủ khóa ở Python (không kéo cả bảng về): cột chứa khúc chữ-số dài nhất của khóa."""
    khuc = max(_KHUC.findall(k), key=len, default='')
    return cot.ilike(f'%{khuc}%') if khuc else true()


def _khop_duong(duong, k, khoa):
    """Đường dẫn có một khúc là thư mục mã, hay tệp "<mã> - GCN…" / "<mã> - GT…"."""
    for khuc in (duong or '').split('/'):
        m = re.match(r'^(.+?) - (?:GCN|GT)\b', khuc)
        if khoa(khuc) == k or (m and khoa(m.group(1)) == k):
            return True
    return False


# cột đi cặp với mã ở ô Hồ sơ GCN/GT / Đơn ĐKĐĐ (scripts/2_gcn_tracker.py): ô mã hết mã thì bỏ cùng
COT_DI_CAP = {'Hồ sơ GCN/GT': ('Phiên GCN/GT', 'Đã thu GCN'), 'Đơn ĐKĐĐ': ('Phiên ĐKĐĐ',)}
COT_TEN_TEP = {'Tên file GCN': (), 'Tên file CCCD': ('Đã thu CCCD',)}    # tên tệp mang mã này → bỏ (+ ô đã thu đi cùng)


def _bo_ma_khoi_so(gia_tri, k, khoa):
    """gia_tri của dòng sổ ghi cả mã hồ sơ khác, bỏ mã khóa `k`: mã bỏ khỏi ô (giữ dấu ngăn gốc — xuống dòng / chấm phẩy / phẩy); ô mã hết
    mã thì bỏ luôn các cột đi cặp (COT_DI_CAP); tên tệp mang mã này (COT_TEN_TEP) bỏ cùng ô đã thu đi cùng. Cột khác giữ nguyên."""
    g = dict(gia_tri)
    for c, cap in COT_DI_CAP.items():
        if c not in g:
            continue
        o = str(g[c])
        con = [x for x in _cac_ma(o) if khoa(x) != k]
        if con:
            g[c] = ('\n' if '\n' in o else '; ' if ';' in o else ', ').join(con)
        else:
            for x in (c, *cap):
                g.pop(x, None)
    for c, cap in COT_TEN_TEP.items():
        if _khop_duong(str(g.get(c) or ''), k, khoa):
            for x in (c, *cap):
                g.pop(x, None)
    return g


def _cac_ma(o):
    """Các mã trong một ô sổ (ngăn bằng dấu phẩy / chấm phẩy / xuống dòng)."""
    return [x.strip() for x in re.split(r'[,;\n]', str(o or '')) if x.strip()]


def _don_mo_cua(d):
    """Id đơn đang mở (don_mo) mà đơn `d` đã lưu từ đó: form.than.don_id, hay mã khách "web-<id>" của bản web."""
    than = (d.form or {}).get('than')
    out = {str(than.get('don_id') or '')} if isinstance(than, dict) else set()
    out.add(d.ma_khach[4:] if d.ma_khach.startswith('web-') else '')
    return {int(x) for x in out if x.isdigit() and len(x) <= 18}


def tim(phien, db_id, ma):
    """Mọi thứ của mã `ma` ở địa bàn → dict danh sách id / bản ghi (không đọc nội dung lớn)."""
    khoa = _khoa()
    k = khoa(ma)
    po = select(M.PhienOcr.id).where(M.PhienOcr.dia_ban_id == db_id)
    tn = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == db_id, M.TnHoSo.khoa_ma == k)).scalars().all()
    ho_so = [i for i, m in phien.execute(select(M.HoSo.id, M.HoSo.ma).where(M.HoSo.phien_ocr_id.in_(po), _loc(M.HoSo.ma, k)))
             if khoa(m) == k]
    dong = [i for i, m in phien.execute(select(M.RaSoatDong.id, M.RaSoatDong.ma_ho_so)
                                        .where(M.RaSoatDong.phien_ocr_id.in_(po), _loc(M.RaSoatDong.ma_ho_so, k))) if khoa(m) == k]
    quet = [i for i, d in phien.execute(select(M.HoSoQuet.id, M.HoSoQuet.duong)
                                        .where(M.HoSoQuet.dia_ban_id == db_id, _loc(M.HoSoQuet.duong, k))) if _khop_duong(d, k, khoa)]
    cay = [i for i, d in phien.execute(select(M.TepDiaBan.id, M.TepDiaBan.duong)
                                       .where(M.TepDiaBan.dia_ban_id == db_id, _loc(M.TepDiaBan.duong, k))) if _khop_duong(d, k, khoa)]
    don = phien.execute(select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == db_id, M.DonDkdd.khoa_ma == k)).scalars().all()
    mo_ids = set().union(*(_don_mo_cua(d) for d in don))
    don_mo = (phien.execute(select(M.DonMo).where(M.DonMo.dia_ban_id == db_id, M.DonMo.id.in_(mo_ids))).scalars().all()
              if mo_ids else [])
    # dòng sổ chỉ ghi mã này → ẩn danh cả dòng; dòng ghi thêm mã hồ sơ khác (cùng ô hay ô kia) → chỉ bỏ mã này khỏi ô
    so, so_chung = [], []
    for s in phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.dia_ban_id == db_id, _loc(M.TheoDoiThua.khoa_tim, k),
                                                      or_(*(M.TheoDoiThua.gia_tri.has_key(c) for c in COT_SO_MA)))).scalars():
        cac = [khoa(x) for c in COT_SO_MA for x in _cac_ma(s.gia_tri.get(c))]
        if k in cac:
            (so if set(cac) == {k} else so_chung).append(s.id)
    da_lam = [i for (i,) in phien.execute(select(M.DaLamDong.id).where(M.DaLamDong.dia_ban_id == db_id, M.DaLamDong.khoa_ma == k))]
    return {'db_id': db_id, 'k': k, 'tn': tn, 'ho_so': ho_so, 'dong': dong, 'quet': quet, 'cay': cay, 'don': don, 'don_mo': don_mo,
            'so': so, 'so_chung': so_chung, 'da_lam': da_lam}


def khoa_ocr(phien, db_id):
    """Giữ khóa xếp OCR (`ocr:<địa bàn>:<mã phiên>` — may_tho.xep_ocr, don_phien) của mọi phiên OCR của địa bàn tới hết giao dịch: không
    ai xếp được việc OCR mới vào giữa lúc kiểm viec_ocr_mo và lúc xóa."""
    for ma in sorted(phien.execute(select(M.PhienOcr.ma).where(M.PhienOcr.dia_ban_id == db_id)).scalars()):
        phien.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ocr:{db_id}:{ma}'})


def viec_ocr_mo(phien, db_id, k):
    """Việc OCR chờ / đang chạy của địa bàn có thể ghi lại dữ liệu của khóa `k` (máy thợ chạy xong Bước 4 ghi hồ sơ / dòng rà soát /
    bản quét): việc của Tiếp nhận / Nhập đơn (tham_so.ho_so) hay một lô (tham_so.nhom) chỉ tính khi có mã này; việc cả đơn vị / dựng lại
    bảng luôn tính. → [Viec]."""
    from trung_tam.may_tho import LOAI_OCR
    khoa = _khoa()
    out = []
    for v in phien.execute(select(M.Viec).where(M.Viec.dia_ban_id == db_id, M.Viec.loai == LOAI_OCR,
                                                M.Viec.trang_thai.in_(('cho', 'dang_lam'))).order_by(M.Viec.id)).scalars():
        ts = v.tham_so or {}
        if isinstance(ts.get('ho_so'), list):
            co = any(isinstance(h, dict) and khoa(str(h.get('ma') or '')) == k for h in ts['ho_so'])
        elif isinstance(ts.get('nhom'), list):
            co = k in ts['nhom']
        else:
            co = True
        if co:
            out.append(v)
    return out


def _tep_cua(phien, t, truoc=None):
    """Id tệp của mọi thứ trong `t` (kết quả tim) → set. `truoc`: chỉ tệp vào kho từ lúc đó trở về trước."""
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
    ids |= {x['tep_id'] for dm in t['don_mo'] for x in (dm.anh or {}).values() if isinstance(x, dict) and x.get('tep_id')}
    if truoc is not None and ids:
        ids = set(phien.execute(select(M.Tep.id).where(M.Tep.id.in_(ids), M.Tep.tao_luc <= truoc)).scalars())
    return ids


def _ban_ghi(t):
    return {'ra_soat_dong': t['dong'], 'don_dkdd': [d.id for d in t['don']], 'theo_doi_thua': t['so'], 'tn_ho_so': [h.id for h in t['tn']],
            'ho_so': t['ho_so'], 'don_mo': [d.id for d in t['don_mo']]}


def dau_vet(phien, t):
    """Phần cần đọc TRƯỚC khi ẩn danh để dò vết ô Thông tin chủ mà đơn của hồ sơ đã tự điền (chu_don.dien_chu) → ([mã tờ-thửa], [họ tên],
    [lượt]): thửa đơn đang giữ (don.dien_chu['thua']); mọi họ tên đơn đã mang (hiện tại, đã điền, và tên cũ trong lịch sử đơn — trước một
    lần Lưu thay đổi); các lượt ghi đơn (lich_su của don_dkdd — cột luot không bao giờ bị bỏ), vì lần tự điền / trả ô đi cùng lượt lưu /
    sửa / hủy đơn: đơn đã Hủy (dien_chu đã trả), thửa đã bỏ khỏi đơn vẫn tìm được."""
    thua = sorted({m for d in t['don'] for m in ((d.dien_chu or {}).get('thua') or {})})
    ten = {x for d in t['don'] for x in (str((d.dien_chu or {}).get('ten') or '').strip(), d.ho_ten.strip()) if x}
    luot = set()
    if t['don']:
        for lu, tr, sa in phien.execute(select(M.LichSu.luot, M.LichSu.truoc, M.LichSu.sau).where(
                M.LichSu.bang == 'don_dkdd', M.LichSu.ban_ghi_id.in_([d.id for d in t['don']]))):
            luot.add(lu)
            ten |= {str(v['ho_ten']).strip() for v in (tr, sa) if isinstance(v, dict) and str(v.get('ho_ten') or '').strip()}
    return thua, sorted(ten), sorted(luot)


def _dk_vet(phien, t, dau):
    """Điều kiện chọn dòng lich_su / nhat_ky GẮN với hồ sơ: theo bản ghi (bảng + id), theo mã hồ sơ (lich_su.ma_ho_so, nhat_ky.ma — so
    khóa, kể cả dòng mà bản ghi đã mất), và lần ghi ô Thông tin chủ của thửa đơn đã tự điền mà giá trị cũ / mới ĐÚNG BẰNG họ tên đã điền
    (dau_vet — bảng quy_chu_sua / nhật ký quy_chu). Không dò chuỗi tự do. → (điều kiện lich_su, điều kiện nhat_ky) — có thể rỗng."""
    khoa, k, db_id, bg = _khoa(), t['k'], t['db_id'], _ban_ghi(t)
    dk_ls = [(M.LichSu.bang == b) & M.LichSu.ban_ghi_id.in_(ids) for b, ids in bg.items() if ids and b in BANG_LICH_SU]
    dk_nk = [(M.NhatKy.doi_tuong == b) & M.NhatKy.doi_tuong_id.in_([str(i) for i in ids]) for b, ids in bg.items() if ids]
    ls = [i for i, m in phien.execute(select(M.LichSu.id, M.LichSu.ma_ho_so).where(M.LichSu.dia_ban_id == db_id,
                                                                                    _loc(M.LichSu.ma_ho_so, k))) if khoa(m or '') == k]
    nk = [i for i, m in phien.execute(select(M.NhatKy.id, M.NhatKy.ma).where(M.NhatKy.dia_ban_id == db_id, _loc(M.NhatKy.ma, k)))
          if khoa(m or '') == k]
    if ls:
        dk_ls.append(M.LichSu.id.in_(ls))
    if nk:
        dk_nk.append(M.NhatKy.id.in_(nk))
    thua, ten, luot = dau
    if ten and (thua or luot):
        tren_ls = or_(M.LichSu.ma.in_(thua), M.LichSu.luot.in_(luot))
        tren_nk = or_(M.NhatKy.doi_tuong_id.in_(thua), M.NhatKy.luot.in_(luot))
        dk_ls.append((M.LichSu.bang == 'quy_chu_sua') & tren_ls
                     & or_(M.LichSu.truoc[COT_CHU].astext.in_(ten), M.LichSu.sau[COT_CHU].astext.in_(ten)))
        dk_nk.append((M.NhatKy.doi_tuong == 'quy_chu') & tren_nk
                     & or_(M.NhatKy.truoc[COT_CHU].astext.in_(ten), M.NhatKy.sau[COT_CHU].astext.in_(ten)))
    return dk_ls, dk_nk


def _cau_vet(bang, db_id, dk):
    """Dòng còn nội dung (trước / sau) thỏa một trong `dk` — lich_su của địa bàn; nhat_ky của địa bàn hay dòng chung (bản ghi gắn theo
    id), trừ dòng nhật ký của chính hai lệnh này."""
    if bang is M.LichSu:
        pham_vi = [M.LichSu.dia_ban_id == db_id]
    else:
        pham_vi = [or_(M.NhatKy.dia_ban_id == db_id, M.NhatKy.dia_ban_id.is_(None)), M.NhatKy.hanh_dong.not_in(NHAT_KY_LENH)]
    return [*pham_vi, or_(*dk), or_(bang.truoc.is_not(None), bang.sau.is_not(None))]


def _dem_vet(phien, t):
    dk_ls, dk_nk = _dk_vet(phien, t, dau_vet(phien, t))
    n = phien.execute(select(func.count()).select_from(M.LichSu).where(*_cau_vet(M.LichSu, t['db_id'], dk_ls))).scalar() if dk_ls else 0
    if dk_nk:
        n += phien.execute(select(func.count()).select_from(M.NhatKy).where(*_cau_vet(M.NhatKy, t['db_id'], dk_nk))).scalar()
    return n


def dem(phien, t):
    """Số đếm (không dữ liệu cá nhân) cho phần xem trước và dòng nhật ký — kể cả số dòng nhật ký / lịch sử sẽ bị bỏ nội dung."""
    return {'ho_so_tiep_nhan': len(t['tn']),
            'trang_tiep_nhan': phien.execute(select(func.count()).select_from(M.TnTrang)
                                             .where(M.TnTrang.ho_so_id.in_([h.id for h in t['tn']]))).scalar(),
            'ho_so_ocr': len(t['ho_so']), 'ban_quet': len(t['quet']), 'tep_cay': len(t['cay']), 'don': len(t['don']),
            'don_mo': len(t['don_mo']), 'dong_ra_soat': len(t['dong']), 'dong_so_theo_doi': len(t['so']),
            'dong_so_chung': len(t['so_chung']), 'dong_da_lam': len(t['da_lam']),
            'tep': len(_tep_cua(phien, t)), 'dong_nhat_ky': _dem_vet(phien, t)}


def _bo_tep(phien, t, ids):
    """Bỏ mọi chỗ hồ sơ `t` trỏ tới các tệp `ids` rồi xóa tệp không còn ai dùng (dòng tep_tai_len của địa bàn này đi cùng tệp; tệp còn
    hồ sơ / địa bàn khác dùng — khóa ngoại RESTRICT — thì giữ nguyên, cả dòng tải lên) → [sha256 đã xóa khỏi CSDL]."""
    if not ids:
        return []
    db_id, tn_ids = t['db_id'], [h.id for h in t['tn']]
    bo_trang = set(phien.execute(select(M.TnTrang.ho_so_id).where(M.TnTrang.ho_so_id.in_(tn_ids), M.TnTrang.tep_id.in_(ids))).scalars())
    phien.execute(delete(M.TnTrang).where(M.TnTrang.ho_so_id.in_(tn_ids), M.TnTrang.tep_id.in_(ids)))
    luc = datetime.now(GIO_VN).isoformat(timespec='seconds')
    for h in t['tn']:
        if h.id in bo_trang:
            h.chuyen = {**(h.chuyen or {}), 'don_anh': luc}        # như Dọn ảnh cũ: không thu hồi được nữa
            TN._sua(h)
            TN.phat(phien, 'sua', h)
    phien.execute(delete(M.HoSoTep).where(M.HoSoTep.ho_so_id.in_(t['ho_so']), M.HoSoTep.tep_id.in_(ids)))
    phien.execute(delete(M.HoSoQuet).where(M.HoSoQuet.id.in_(t['quet']), M.HoSoQuet.tep_id.in_(ids)))
    phien.execute(delete(M.TepDiaBan).where(M.TepDiaBan.id.in_(t['cay']), M.TepDiaBan.tep_id.in_(ids)))
    for d in t['don']:
        for c in ('tep_don_id', 'tep_cccd_id', 'tep_chu_ky_id', 'tep_truoc_id', 'tep_sau_id', 'chu_ky_cho_tep_id'):
            if getattr(d, c) in ids:
                setattr(d, c, None)
    for dm in t['don_mo']:
        anh = {k: v for k, v in (dm.anh or {}).items() if not (isinstance(v, dict) and v.get('tep_id') in ids)}
        if anh != (dm.anh or {}):
            dm.anh = anh
    phien.flush()
    xoa = []
    for tid in sorted(ids):
        tep = phien.get(M.Tep, tid)
        if tep is None:
            continue
        lop = phien.begin_nested()
        try:
            phien.execute(delete(M.TepTaiLen).where(M.TepTaiLen.dia_ban_id == db_id, M.TepTaiLen.tep_id == tid))
            phien.delete(tep)
            phien.flush()
            lop.commit()
            xoa.append(tep.sha256)
        except Exception:                                           # còn chỗ khác dùng (khóa ngoại RESTRICT): giữ
            lop.rollback()
    return xoa


def xoa_dia(phien, bg, app, db_id, xoa):
    """Hẹn bỏ các tệp vừa xóa dòng `tep` khỏi đĩa máy chủ (không gọi Drive), như Dọn ảnh cũ: TRUNG_TAM_NEN_HANG_VIEC bật → một việc
    xoa_anh trong giao dịch này (máy làm việc xóa — TN.lam_xoa_anh); không → BackgroundTasks `bg` chạy TN.xoa_tep_neu_bo từng tệp sau khi
    phản hồi (giao dịch đã commit): giữ khóa theo sha256 từ lúc xét tới lúc xóa, còn dòng `tep` (gửi lại cùng nội dung) thì giữ tệp."""
    from trung_tam import viec
    if not xoa or app.state.kho_tep is None:
        return
    if viec.nen_qua_hang():
        TN.hen_xoa_anh(phien, db_id, xoa)
        return
    for sha in xoa:
        bg.add_task(TN.xoa_tep_neu_bo, app.state.nha_may_phien, app.state.kho_tep, sha)


def _xoa_vet(phien, t, dau, co):
    """Bỏ trước / sau của dòng lich_su / nhat_ky gắn với hồ sơ (_dk_vet) và của lượt hiện tại (chính lệnh này: trả ô Thông tin chủ…,
    và lần bỏ mã khỏi dòng sổ ghi chung — dòng lịch sử của riêng lần sửa đó cũng mất nội dung, các dòng cũ của dòng sổ giữ).
    Trigger chỉ-thêm chỉ cho đặt hai cột đó thành rỗng ở dòng có id trong danh sách của cờ banin.an_danh — chọn id trước, ghi vào cờ
    (nối sau `co`, phần bản ghi đang ẩn danh), rồi sửa đúng các id đó."""
    dk_ls, dk_nk = _dk_vet(phien, t, dau)
    luot = (phien.info.get('lich_su') or {}).get('luot')
    if luot:
        dk_ls.append(M.LichSu.luot == luot)
        dk_nk.append(M.NhatKy.luot == luot)
    ls = phien.execute(select(M.LichSu.id).where(*_cau_vet(M.LichSu, t['db_id'], dk_ls))).scalars().all() if dk_ls else []
    nk = phien.execute(select(M.NhatKy.id).where(*_cau_vet(M.NhatKy, t['db_id'], dk_nk))).scalars().all() if dk_nk else []
    _co(phien, co + ''.join(f'lich_su:{i},' for i in ls) + ''.join(f'nhat_ky:{i},' for i in nk))
    if ls:
        phien.execute(update(M.LichSu).where(M.LichSu.id.in_(ls)).values(truoc=null(), sau=null()))
    if nk:
        phien.execute(update(M.NhatKy).where(M.NhatKy.id.in_(nk)).values(truoc=null(), sau=null()))
    return len(ls) + len(nk)


def _co(phien, gia_tri):
    phien.execute(text("SELECT set_config('banin.an_danh', :g, true)"), {'g': gia_tri})


def xoa_theo_yeu_cau(phien, ai, db_id, ma, ly_do):
    """Lệnh xóa theo hồ sơ → (số đếm, [sha256 cần bỏ khỏi đĩa]). Không thấy gì của mã → ({…0}, []) và không ghi gì. Bên gọi đã kiểm
    ma_hop_le và viec_ocr_mo."""
    from trung_tam import chu_don, dong_bo
    from trung_tam import ra_soat as RS
    from trung_tam import theo_doi as TD
    lich_su.dat(phien, ai, nguon='tay')
    t = tim(phien, db_id, ma)
    so = dem(phien, t)
    if not any(v for v in so.values()):
        return so, []
    bg = _ban_ghi(t)
    dau = dau_vet(phien, t)
    # lich_su_ghi vẫn ghi mọi thay đổi; chỉ các dòng này (đang ẩn danh) thì dòng lịch sử bỏ trước / sau. Cờ chỉ sống trong giao dịch này
    co = ',' + ''.join(f'{b}:{i},' for b in BANG_LICH_SU for i in bg[b])
    _co(phien, co)
    for d in t['don']:
        if d.dien_chu:
            chu_don.dien_chu(phien, ai, d, xoa=True)         # ô Thông tin chủ đơn này đã tự điền trả về như trước
        d.ho_ten, d.form, d.dien_chu, d.chu_ky_cho_boi = '', {'thua': chu_don.thua_cua(d)}, None, ''
        d.trang_thai, d.phien_ban, d.sua_luc = 'huy', d.phien_ban + 1, func.now()
    for dm in t['don_mo']:
        dm.ket_qua, dm.dong_luc = {}, dm.dong_luc or func.now()
        dm.phien_ban, dm.sua_luc = dm.phien_ban + 1, func.now()
    phien.flush()
    xoa = _bo_tep(phien, t, _tep_cua(phien, t))
    so['tep_xoa'], so['tep_giu'] = len(xoa), so['tep'] - len(xoa)
    phien.execute(delete(M.HoSo).where(M.HoSo.id.in_(t['ho_so'])))
    for r in phien.execute(select(M.RaSoatDong).where(M.RaSoatDong.id.in_(t['dong']))).scalars():
        r.gia_tri = {c: v for c, v in r.gia_tri.items() if c not in COT_RIENG}
        r.may, r.ghi_chu, r.trang_thai = {}, GHI_CHU, _loai()
        r.phien_ban, r.sua_luc = r.phien_ban + 1, func.now()
    for s in phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.id.in_(t['so']))).scalars():
        for c, v in TD._tu_dong({c: v for c, v in s.gia_tri.items() if c not in COT_SO_RIENG}).items():
            setattr(s, c, v)                                # gia_tri + khóa tìm / hai ô lọc tính lại
        s.phien_ban, s.sua_luc = s.phien_ban + 1, func.now()
    khoa = _khoa()
    for s in phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.id.in_(t['so_chung']))).scalars():
        g = _bo_ma_khoi_so(s.gia_tri, t['k'], khoa)       # dòng có cả mã hồ sơ khác: chỉ bỏ mã này, dữ liệu của hồ sơ kia giữ
        for c, v in TD._tu_dong(g).items():
            setattr(s, c, v)
        s.phien_ban, s.sua_luc = s.phien_ban + 1, func.now()
    phien.execute(update(M.DaLamDong).where(M.DaLamDong.id.in_(t['da_lam'])).values(chu=None, dia_chi=None))
    phien.execute(delete(M.TnLichSu).where(M.TnLichSu.ho_so_id.in_([h.id for h in t['tn']])))
    for b in ('ra_soat_dong', 'theo_doi_thua'):            # sự kiện cũ mang cả dòng (`dong`) — nghe lại từ con trỏ cũ không thấy nữa
        if bg[b]:
            phien.execute(update(M.SuKien).where(M.SuKien.doi_tuong == b, M.SuKien.doi_tuong_id.in_([str(i) for i in bg[b]]),
                                                 M.SuKien.du_lieu.has_key('dong')).values(du_lieu=M.SuKien.du_lieu.op('-')('dong')))
    phien.flush()
    so['dong_nhat_ky'] = _xoa_vet(phien, t, dau, co)
    _co(phien, '')
    for d in t['don']:
        phien.refresh(d)
        _phat_don(phien, d)
    for r in phien.execute(select(M.RaSoatDong).where(M.RaSoatDong.id.in_(t['dong']))).scalars():
        dong_bo.phat(phien, 'sua', 'ra_soat_dong', r.id, db_id, {'phien_ocr_id': r.phien_ocr_id, 'bang': r.bang, 'id': r.id,
                                                                'ma_dong': r.ma_dong, 'dong': RS.ra_dong(r, RS.cung_ho_so(phien, r))})
    for s in phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.id.in_(t['so'] + t['so_chung']))).scalars():
        dong_bo.phat(phien, 'sua', 'theo_doi_thua', s.id, db_id, {'tab': s.tab, 'dong': TD.ra_dong(s)})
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
    """Hồ sơ của địa bàn mà lần bàn giao gần nhất cũ hơn THANG_BAN_GIAO tháng → [(mã, lúc bàn giao gần nhất)] (một mã mỗi khóa)."""
    moc = func.now() - func.make_interval(0, THANG_BAN_GIAO)   # make_interval(years, months, ...): SQLAlchemy không nhận kwarg months=
    cau = (select(func.min(M.BanGiao.ma_ho_so), func.max(M.BanGiao.tao_luc)).where(M.BanGiao.dia_ban_id == db_id)
           .group_by(M.BanGiao.khoa_ma).having(func.max(M.BanGiao.tao_luc) < moc).order_by(func.min(M.BanGiao.ma_ho_so)))
    return [tuple(r) for r in phien.execute(cau)]


def _ban_giao(phien, kho, db_id):
    """→ ([(mã, kết quả tim, id tệp sẽ xóa)], {lý do bỏ qua: số hồ sơ}). Chỉ tệp vào kho trước lần bàn giao gần nhất; hồ sơ có tệp chưa
    lên Drive (không dấu) hay đang có việc OCR mở thì bỏ qua; máy chủ không có Drive giữ bản gốc → không hồ sơ nào."""
    from trung_tam.han_luu import co_drive
    qua_han = ma_ban_giao_qua_han(phien, db_id)
    if not co_drive(kho):
        return [], ({'khong_drive': len(qua_han)} if qua_han else {})
    out, bo = [], {}
    for ma, luc in qua_han:
        t = tim(phien, db_id, ma)
        ids = _tep_cua(phien, t, truoc=luc)
        if not ids:
            continue
        ly_do = ''
        if viec_ocr_mo(phien, db_id, t['k']):
            ly_do = 'dang_ocr'
        elif not all(kho.dau(s).is_file() for s in phien.execute(select(M.Tep.sha256).where(M.Tep.id.in_(ids))).scalars()):
            ly_do = 'chua_len_drive'
        if ly_do:
            bo[ly_do] = bo.get(ly_do, 0) + 1
        else:
            out.append((ma, t, ids))
    return out, bo


def xem_anh_ban_giao(phien, kho, db_id):
    """Xem trước → {ho_so: [{ma, tep}], bo_qua: {lý do: số hồ sơ}}."""
    ds, bo = _ban_giao(phien, kho, db_id)
    return {'ho_so': [{'ma': ma, 'tep': len(ids)} for ma, _, ids in ds], 'bo_qua': bo}


def xoa_anh_ban_giao(phien, ai, kho, db_id):
    """Xóa tệp (vào kho trước lần bàn giao) của mọi hồ sơ quá hạn sau bàn giao, giữ hàng → (tóm tắt, [sha256 cần bỏ khỏi đĩa])."""
    lich_su.dat(phien, ai, nguon='tay')
    khoa_ocr(phien, db_id)
    ds, bo = _ban_giao(phien, kho, db_id)
    xoa, ma = [], []
    for m, t, ids in ds:                                    # tệp dùng chung còn giữ thì hồ sơ vẫn mất liên kết — vẫn ghi mã
        xoa += _bo_tep(phien, t, ids)
        ma.append(m)
    tom = {'ho_so': len(ma), 'tep_xoa': len(xoa), 'bo_qua': bo}
    if ma:
        nhat_ky.ghi(phien, ai, 'xoa_anh_ban_giao', 'dia_ban', db_id, sau={**tom, 'thang': THANG_BAN_GIAO, 'ma': ma}, dia_ban_id=db_id)
    return tom, xoa
