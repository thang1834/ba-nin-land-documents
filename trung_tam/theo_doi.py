"""Sổ theo dõi trong CSDL (bảng theo_doi_thua) — thay THEO_DOI_GCN.xlsx: mỗi thửa một dòng, khóa lạc quan theo dòng, lọc / tìm /
phân trang ngay trong CSDL (sổ một xã ~30.000 dòng).

Quy tắc không viết lại: cột nguồn / cột vàng / danh sách chọn / giá trị mặc định là của scripts/2_gcn_tracker.py; đọc file, kiểm thay
đổi (chỉ cột vàng, giá trị trong danh sách), quy tắc cột Kiểm tra, khóa tìm, "đã nộp" là của ui/core/tracker_io.py — `loi()` nạp cả hai.
Dòng đưa ra ngoài ở đúng dạng dict của tracker_io.load ({tên cột: chữ}).

Cột Xem hồ sơ của trang (17/11/2026 — thay cột Mở hồ sơ của trang trên máy): tim_ho_so() tìm bản ghi ho_so của một dòng theo đúng quy tắc
của trang trên máy (tracker_io.ma_mo_ho_so), gan_mo() gắn kết quả vào từng dòng của một trang sổ, tep_ho_so() liệt kê file PDF của hồ sơ.

Cho Bước 5 trên máy chủ (trung_tam/bo_chay.py): dung_file() dựng lại file sổ xlsx trong vùng tạm bằng chính write_tracker của Bước 2;
Bước 5 đánh dấu "Đã thu GCN / CCCD", mã + phiên hồ sơ, tên file, ghi chú, thêm thửa vào HỒ SƠ OCR lên file đó; ap_tu_file() so file
sau khi chạy với bản lúc dựng và đưa đúng những ô Bước 5 đã đổi vào CSDL — ô mà người khác vừa sửa trong lúc Bước 5 chạy thì giữ của họ.
Ghi sổ nền (trung_tam/so_nen.py, 22/11/2026) không qua file: doc_so() đọc sổ thành dòng cho quy tắc đánh dấu của Bước 2
(2_gcn_tracker.SoDong + danh_dau), ap_so() đưa ô đã đổi vào CSDL bằng cùng phần ghi với ap_tu_file."""

from sqlalchemy import bindparam, delete, func, insert, or_, select, text, update

from trung_tam import dong_bo, lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS


def loi():
    """→ (core.tracker_io, module 2_gcn_tracker) của mã dùng chung với giao diện trên máy."""
    RS.loi()
    from core import tracker_io
    return tracker_io, tracker_io.T


def cot_gia_tri():
    """Cột của sổ được lưu trong `gia_tri`: mọi cột trừ STT và Kiểm tra."""
    _, T = loi()
    return [c for c in T.ALL_COLUMNS if c not in ('STT', T.CHECK_COLUMN)]


def _tu_dong(dong):
    """Dòng dạng tracker_io.load → các cột của bản ghi (gia_tri + cột tính sẵn)."""
    tio, _ = loi()
    gia_tri = {c: v for c in cot_gia_tri() if (v := tio._s(dong.get(c))) != ''}
    return {'gia_tri': gia_tri, 'khoa_tim': tio.khoa_tim(gia_tri), 'da_nop_gcn': tio.da_nop_gcn(gia_tri), 'da_nop_don': tio.da_nop_don(gia_tri)}


def dong_tu_ban_ghi(bg):
    """Bản ghi → dòng dạng tracker_io.load (đủ ALL_COLUMNS: STT theo thứ tự trong tab, Kiểm tra tính lại)."""
    tio, T = loi()
    dong = {c: bg.gia_tri.get(c, '') for c in cot_gia_tri()}
    dong['STT'] = str(bg.thu_tu + 1)
    dong[T.CHECK_COLUMN] = tio.check_rules(dong)
    return dong


def ra_dong(bg):
    return {**dong_tu_ban_ghi(bg), 'id': bg.id, 'tab': bg.tab, 'phien_ban': bg.phien_ban}


# ------------------------------------------------------------------------------------------------------------ nhập
def nhap_so(phien, dia_ban, theo_tab, ghi_de=False):
    """Đưa sổ đọc từ file ({tab: [dòng dạng tracker_io.load]}) vào CSDL → {tab: số dòng}. Sổ trong CSDL đã có dòng: ghi_de=False →
    SystemExit; ghi_de=True → sổ thành đúng file: thửa cùng (tab, Mã tờ-thửa) sửa khi khác (giữ id, tăng phien_ban), thửa mới thêm, thửa
    không còn xóa — lịch sử từng ô chỉ có phần thật sự đổi (sổ trống: không ghi hàng chục nghìn dòng "thêm" vào lịch sử). Dòng thiếu Mã tờ-thửa (gõ tay
    dưới bảng) hoặc trùng mã trong cùng tab → SystemExit kèm cách sửa."""
    tio, _ = loi()
    co = phien.execute(select(func.count()).select_from(M.TheoDoiThua).where(M.TheoDoiThua.dia_ban_id == dia_ban.id)).scalar_one()
    if co and not ghi_de:
        raise SystemExit(f'Sổ theo dõi của {dia_ban.ma} trong CSDL đã có {co} dòng — không nhập đè. Muốn bỏ sổ trên máy chủ (kể cả phần '
                         'mọi người đã sửa ở đó) và nhập lại từ file: thêm --ghi-de.')
    kq, ban_ghi = {}, []
    for tab, ds in theo_tab.items():
        da_gap = set()
        for i, dong in enumerate(ds):
            khoa = tio._s(dong.get(tio.KEY))
            if not khoa or khoa in da_gap:
                raise SystemExit(f'Sổ theo dõi, sheet "{tab}", dòng {i + 2}: ' + ('Mã tờ-thửa trùng với dòng phía trên' if khoa else 'trống Mã tờ-thửa')
                                 + ' — sửa trong Excel rồi nhập lại.')
            da_gap.add(khoa)
            ban_ghi.append({'dia_ban_id': dia_ban.id, 'tab': tab, 'ma_to_thua': khoa, 'thu_tu': i, **_tu_dong(dong)})
        kq[tab] = len(ds)
    sua, xoa = [], []
    if co:
        ban_ghi, sua, xoa = _so_voi_csdl(phien, dia_ban.id, ban_ghi)
        for dau in range(0, len(xoa), LO_KHOA):
            phien.execute(delete(M.TheoDoiThua).where(M.TheoDoiThua.id.in_(xoa[dau:dau + LO_KHOA])).execution_options(synchronize_session=False))
        if sua:
            b = M.TheoDoiThua.__table__
            phien.execute(update(b).where(b.c.id == bindparam('b_id')).values(
                {c: bindparam(f'b_{c}') for c in COT_GHI} | {'phien_ban': b.c.phien_ban + 1, 'sua_luc': func.now()}),
                [{'b_id': id_, **{f'b_{c}': d[c] for c in COT_GHI}} for id_, d in sua])
        phien.expire_all()                                       # ghi thẳng bảng: bản ghi ORM đang giữ (nếu có) phải đọc lại
    else:
        lich_su.dat(phien, bo_them=True)
    for dau in range(0, len(ban_ghi), 2000):
        phien.execute(insert(M.TheoDoiThua), ban_ghi[dau:dau + 2000])
    if not co:
        lich_su.dat(phien, bo_them=False)
    tom_tat = {'so_dong': kq, 'ghi_de': bool(co)}
    nhat_ky.ghi(phien, None, 'nhap', 'theo_doi', dia_ban.id, truoc={'so_dong': co} if co else None, dia_ban_id=dia_ban.id,
                sau={**tom_tat, 'them': len(ban_ghi), 'sua': len(sua), 'xoa': len(xoa)})
    dong_bo.phat(phien, 'nhap', 'theo_doi', dia_ban.id, dia_ban.id, tom_tat)
    return kq


COT_GHI = ('thu_tu', 'gia_tri', 'khoa_tim', 'da_nop_gcn', 'da_nop_don')


def _so_voi_csdl(phien, dia_ban_id, ban_ghi):
    """So các dòng sắp ghi với sổ trong CSDL (khóa cả sổ) → (dòng phải thêm, [(id, dòng)] phải sửa, [id] phải xóa)."""
    phien.flush()
    T = M.TheoDoiThua
    co = {(d.tab, d.ma_to_thua): d for d in phien.execute(select(T.id, T.tab, T.ma_to_thua, *(getattr(T, c) for c in COT_GHI))
                                                         .where(T.dia_ban_id == dia_ban_id).order_by(T.id).with_for_update())}
    them, sua = [], []
    for d in ban_ghi:
        cu = co.pop((d['tab'], d['ma_to_thua']), None)
        if cu is None:
            them.append(d)
        elif any(getattr(cu, c) != d[c] for c in COT_GHI):
            sua.append((cu.id, d))
    return them, sua, [d.id for d in co.values()]


# ------------------------------------------------------------------------------------------------------------ đọc / sửa
def cac_tab(phien, dia_ban_id):
    """[{ten, nhan, tong}] theo thứ tự sheet của sổ (THEO DÕI, HỒ SƠ OCR) — chỉ tab có dòng; `nhan` là tên hiện trên trang."""
    tio, T = loi()
    dem = dict(phien.execute(select(M.TheoDoiThua.tab, func.count()).where(M.TheoDoiThua.dia_ban_id == dia_ban_id).group_by(M.TheoDoiThua.tab)).all())
    return [{'ten': t, 'nhan': tio.TEN_SHEET.get(t, t), 'tong': dem[t]} for t in T.CAC_SHEET_THUA if t in dem]


def doc(phien, dia_ban_id, tab, tim='', loc_gcn=None, loc_don=None, bo_qua=0, gioi_han=100, sap='', giam=False, canh_bao=False, loc=None,
        hoac=False):
    """Dòng của một tab, lọc trong CSDL → (tổng số dòng khớp, [bản ghi của trang]). tim: chữ người dùng gõ (có dấu hay không đều khớp —
    config.khong_dau như ô Tìm trên máy); loc_gcn / loc_don: True = đã nộp, False = chưa nộp, None = tất cả; hoac: khớp một trong hai (chỉ khi cả hai cùng lọc —
    tracker_io.khop_loc_nop). Thứ tự: như trong sổ, hoặc
    theo cột `sap` (tăng / `giam`) trên cả các dòng đã lọc; canh_bao: chỉ dòng mà cột Kiểm tra có cảnh báo. loc: (các cột cần đọc,
    hàm {cột: chữ} → giữ dòng không) — lọc thêm trong bộ nhớ (thôn của thửa — trung_tam/theo_doi_thon.PhanThon.loc, 20/11/2026)."""
    tio, _ = loi()
    dk = [M.TheoDoiThua.dia_ban_id == dia_ban_id, M.TheoDoiThua.tab == tab]
    khoa = tio.paths.config.khong_dau(tim or '').strip()
    if khoa:
        dk.append(M.TheoDoiThua.khoa_tim.contains(khoa, autoescape=True))
    dk_nop = [cot.is_(gt) for cot, gt in ((M.TheoDoiThua.da_nop_gcn, loc_gcn), (M.TheoDoiThua.da_nop_don, loc_don)) if gt is not None]
    if hoac and len(dk_nop) == 2:
        dk.append(or_(*dk_nop))
    else:
        dk.extend(dk_nop)
    if sap or canh_bao or loc:
        return _doc_sap(phien, dk, sap, giam, canh_bao, bo_qua, gioi_han, loc)
    tong = phien.execute(select(func.count()).select_from(M.TheoDoiThua).where(*dk)).scalar_one()
    ds = phien.execute(select(M.TheoDoiThua).where(*dk).order_by(M.TheoDoiThua.thu_tu, M.TheoDoiThua.id).offset(bo_qua).limit(gioi_han)).scalars().all()
    return tong, ds


def _doc_sap(phien, dk, sap, giam, canh_bao, bo_qua, gioi_han, loc=None):
    """Phần sắp theo cột / chỉ dòng có cảnh báo / lọc `loc` của doc(). Quy tắc sắp (số trước chữ, chữ bỏ dấu, "Tờ 2" trước "Tờ 10", ô
    trống luôn cuối — tracker_io.sap_xep) và cột Kiểm tra (tracker_io.check_rules) là mã dùng chung với trang trên máy, không viết lại
    bằng SQL: lấy (id, đúng các ô cần) của MỌI dòng khớp bộ lọc, sắp / lọc trong bộ nhớ, rồi mới đọc đủ cột cho các dòng của trang."""
    tio, T = loi()
    can_kiem = canh_bao or sap == T.CHECK_COLUMN
    lay = list(tio.COT_KIEM_TRA) if can_kiem else []
    if sap and sap not in ('STT', T.CHECK_COLUMN, *lay):
        lay.append(sap)
    for c in loc[0] if loc else ():
        if c not in lay:
            lay.append(c)
    hang = phien.execute(select(M.TheoDoiThua.id, M.TheoDoiThua.thu_tu, *[M.TheoDoiThua.gia_tri[c].astext for c in lay])
                         .where(*dk).order_by(M.TheoDoiThua.thu_tu, M.TheoDoiThua.id)).all()
    ds = [{'id': h[0], 'STT': h[1] + 1, **{c: h[2 + i] or '' for i, c in enumerate(lay)}} for h in hang]
    if can_kiem:
        for d in ds:
            d[T.CHECK_COLUMN] = tio.check_rules(d)
    if canh_bao:
        ds = [d for d in ds if d[T.CHECK_COLUMN]]
    if loc:
        ds = [d for d in ds if loc[1](d)]
    if sap:
        ds = tio.sap_xep(ds, sap, giam)
    cac_id = [d['id'] for d in ds[bo_qua:bo_qua + gioi_han]]
    theo_id = {b.id: b for b in phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.id.in_(cac_id))).scalars()} if cac_id else {}
    return len(ds), [theo_id[i] for i in cac_id if i in theo_id]


def kiem_thay_doi(bg, thay_doi):
    """Thay đổi người dùng gửi ({cột: chữ}) → {cột: chữ đã chuẩn} chỉ gồm ô thật sự khác. Cột không phải cột vàng / giá trị ngoài danh
    sách chọn → ValueError (câu của tracker_io.validate)."""
    tio, _ = loi()
    sach = {c: tio._s(v) for c, v in thay_doi.items()}
    loi_ = tio.validate({bg.ma_to_thua: sach})
    if loi_:
        raise ValueError('; '.join(loi_))
    return {c: v for c, v in sach.items() if v != bg.gia_tri.get(c, '')}


def gia_tri_sau(bg, thay_doi):
    """gia_tri của bản ghi sau khi áp thay đổi + các cột tính sẵn (để cap_nhat ghi một lần)."""
    return _tu_dong({**bg.gia_tri, **thay_doi})


# ------------------------------------------------------------------------------------------------------------ hồ sơ của dòng (cột Xem hồ sơ)
def ho_so_dia_ban(phien, dia_ban_id):
    """Hồ sơ đã lên máy chủ của địa bàn → {khóa mã (config.khoa_ma_ho_so: tên thư mục hồ sơ, không kể hoa / thường): [(mã phiên, id hồ
    sơ)] xếp theo tên phiên}. Chỉ đọc ba cột ngắn của mọi hồ sơ — không đọc `ket_qua`."""
    tio, _ = loi()
    khoa = tio.paths.config.khoa_ma_ho_so
    ra = {}
    for hs_id, ma, ma_phien in phien.execute(select(M.HoSo.id, M.HoSo.ma, M.PhienOcr.ma).join(M.PhienOcr, M.PhienOcr.id == M.HoSo.phien_ocr_id)
                                             .where(M.PhienOcr.dia_ban_id == dia_ban_id)):
        ra.setdefault(khoa(ma), []).append((ma_phien, hs_id))
    for ds in ra.values():
        ds.sort(key=lambda x: (x[0].casefold(), x[0]))
    return ra


def ho_so_theo_c(phien, dia_ban_id, theo_ma, cac_dong):
    """Đơn ĐKĐĐ nhiều thửa (21/11/2026): Bước 5 ghi vào cột Đơn ĐKĐĐ của MỖI thửa ô C của dòng rà soát của thửa đó
    (CHUACOGIAY_<xã>_<tờ>_<thửa> của chính thửa), còn hồ sơ đơn mang mã của thửa đầu — thửa phụ không tìm được hồ sơ theo mã. Với các
    dòng mà không hồ sơ nào mang đúng mã trong sổ: tìm dòng rà soát (phiên của địa bàn) có ô C = mã ấy → {khóa mã trong sổ: [(mã phiên,
    mã hồ sơ)]} xếp theo tên phiên. Không dòng nào thiếu thì không hỏi CSDL."""
    tio, _ = loi()
    khoa = tio.paths.config.khoa_ma_ho_so
    thieu = set()
    for d in cac_dong:
        m = tio.ma_mo_ho_so(d)
        if m and khoa(tio._s(m[0])) not in theo_ma:
            thieu.add(tio._s(m[0]))
    if not thieu:
        return {}
    c = M.RaSoatDong.gia_tri['C'].astext
    ra = {}
    for ma_c, ma_hs, ma_phien in phien.execute(
            select(c, M.RaSoatDong.ma_ho_so, M.PhienOcr.ma).join(M.PhienOcr, M.PhienOcr.id == M.RaSoatDong.phien_ocr_id)
            .where(M.PhienOcr.dia_ban_id == dia_ban_id, func.upper(func.trim(c)).in_(sorted({x.upper() for x in thieu})))):
        ds = ra.setdefault(khoa(tio._s(ma_c)), [])
        if (ma_phien, ma_hs) not in ds:
            ds.append((ma_phien, ma_hs))
    for ds in ra.values():
        ds.sort(key=lambda x: (x[0].casefold(), x[0], x[1]))
    return ra


def tim_ho_so(theo_ma, dong, theo_c=None):
    """Hồ sơ của một dòng sổ theo ĐÚNG quy tắc cột Mở hồ sơ của trang trên máy (tracker_io.ma_mo_ho_so + tuyến mo-ho-so của
    ui/api/routers/so_theo_doi.py — ở đó là thư mục dot/<phiên>/ho_so/<Mã>/, ở đây là bản ghi ho_so): mã ở Hồ sơ GCN/GT, không có thì
    Đơn ĐKĐĐ; phiên ghi cùng mã có hồ sơ đó thì lấy, phiên trống / sai thì phiên đầu tiên theo tên có hồ sơ mang mã đó; mã chứa / \\ :
    không dùng được. Không hồ sơ nào mang mã đó → hồ sơ chứa dòng rà soát có ô C = mã (thửa phụ của đơn nhiều thửa — theo_c:
    ho_so_theo_c()), phiên ghi trong sổ trước. theo_ma: ho_so_dia_ban(). → None (dòng không ghi mã) | {'ma' (mã của hồ sơ tìm được; không
    có thì mã trong sổ), 'phien', 'ho_so_id' (None: máy chủ chưa có)}."""
    tio, _ = loi()
    khoa = tio.paths.config.khoa_ma_ho_so
    m = tio.ma_mo_ho_so(dong)
    if m is None:
        return None
    ma, ma_phien = tio._s(m[0]), tio._s(m[1])
    if any(x in ma for x in ('/', '\\', ':')):
        return {'ma': ma, 'phien': ma_phien, 'ho_so_id': None}
    ds = theo_ma.get(khoa(ma), [])
    chon = next((x for x in ds if x[0].casefold() == ma_phien.casefold()), ds[0] if ds else None)
    if chon:
        return {'ma': ma, 'phien': chon[0], 'ho_so_id': chon[1]}
    co = [(p, hs, id_hs) for p, hs in (theo_c or {}).get(khoa(ma), []) for p2, id_hs in theo_ma.get(khoa(hs), []) if p2 == p]
    chon = next((x for x in co if x[0].casefold() == ma_phien.casefold()), co[0] if co else None)
    if chon:
        return {'ma': chon[1], 'phien': chon[0], 'ho_so_id': chon[2]}
    return {'ma': ma, 'phien': ma_phien, 'ho_so_id': None}


def gan_mo(phien, dia_ban_id, cac_dong):
    """Thêm '_mo' vào từng dòng (dạng ra_dong) của một trang sổ: None (dòng không ghi mã hồ sơ) | {'ma', 'phien', 'co': máy chủ có hồ sơ
    đó không}. Trang không dòng nào ghi mã thì không hỏi CSDL."""
    tio, _ = loi()
    theo_ma = ho_so_dia_ban(phien, dia_ban_id) if any(tio.ma_mo_ho_so(d) for d in cac_dong) else {}
    theo_c = ho_so_theo_c(phien, dia_ban_id, theo_ma, cac_dong) if theo_ma else {}
    for d in cac_dong:
        m = tim_ho_so(theo_ma, d, theo_c)
        d['_mo'] = m and {'ma': m['ma'], 'phien': m['phien'], 'co': m['ho_so_id'] is not None}
    return cac_dong


def tep_ho_so(phien, ho_so_id):
    """File PDF của một hồ sơ → [(id ho_so_tep, tên file, số trang, số byte, sha256)] theo tên ("<Mã> - GCN.pdf" trước "<Mã> - GT.pdf")."""
    ds = phien.execute(select(M.HoSoTep.id, M.HoSoTep.ten, M.HoSoTep.so_trang, M.Tep.co, M.Tep.sha256)
                       .join(M.Tep, M.Tep.id == M.HoSoTep.tep_id).where(M.HoSoTep.ho_so_id == ho_so_id)).all()
    return sorted((tuple(t) for t in ds if t[1].lower().endswith('.pdf')), key=lambda t: (t[1].casefold(), t[0]))


# ------------------------------------------------------------------------------------------------------------ cho Bước 5 trên máy chủ
def dung_file(phien, dia_ban_id, duong, loc=None):
    """Sổ trong CSDL → file xlsx như Bước 2 ghi (write_tracker: hai sheet thửa, công thức Kiểm tra, danh sách chọn) tại `duong` →
    {(tab, Mã tờ-thửa): dòng} của bản vừa dựng (để ap_tu_file so), hoặc None khi địa bàn chưa có sổ (không tạo file). loc(gia_tri) →
    bool: chỉ ghi những dòng này (Lưu vào hồ sơ của trang Nhập đơn chỉ cần các thửa của một đơn để đối chiếu — trung_tam/don_phien.py);
    địa bàn có sổ mà không dòng nào qua lọc vẫn ghi file (sổ không có thửa đó)."""
    _, T = loi()
    import pandas as pd
    ds = phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.dia_ban_id == dia_ban_id)
                       .order_by(M.TheoDoiThua.tab.desc(), M.TheoDoiThua.thu_tu, M.TheoDoiThua.id)).scalars().all()   # THEO DÕI trước HỒ SƠ OCR
    if not ds:
        return None
    if loc is not None:
        ds = [b for b in ds if loc(b.gia_tri or {})]
    cot = cot_gia_tri()
    df = pd.DataFrame([{c: b.gia_tri.get(c) for c in cot} for b in ds], columns=cot)
    duong.parent.mkdir(parents=True, exist_ok=True)
    T.write_tracker(df, [], duong)
    return {(b.tab, b.ma_to_thua): {c: b.gia_tri.get(c, '') for c in cot} for b in ds}


LO_KHOA = 5000                      # số Mã tờ-thửa mỗi câu hỏi IN (…): Bước 2 có thể đổi / thêm cả chục nghìn dòng một lượt
KHOA_GHI_SO = 731_420_004           # khóa tư vấn (kèm id địa bàn): khoa_ghi_so()


def khoa_ghi_so(phien, dia_ban_id):
    """Giao dịch cuối của việc ghi sổ (Bước 5, Bước 2, ghi sổ nền — gọi ap_tu_file / ap_so) đi lần lượt theo địa bàn: hai làn của máy
    làm việc (trung_tam/lam_viec.py) chạy cùng lúc. Không khóa thì hai bên cùng thêm một thửa vào HỒ SƠ OCR (cùng thấy "chưa có" → vấp
    ràng buộc trùng, hai dòng cùng thu_tu), hay khóa dòng sổ / khóa sự kiện theo thứ tự ngược nhau (khóa chết). Gọi ĐẦU giao dịch, trước
    khi khóa thứ gì khác; giữ tới commit."""
    phien.execute(text('SELECT pg_advisory_xact_lock(:a, :b)'), {'a': KHOA_GHI_SO % 2_000_000_000, 'b': int(dia_ban_id) % 2_000_000_000})


def ap_tu_file(phien, dia_ban_id, duong, truoc, chi_cot=None):
    """Đưa những gì script (Bước 5, Bước 2) đã đổi trên file sổ vào CSDL → {'sua': số dòng, 'them': số dòng thêm, 'giu_cua_nguoi_khac':
    số ô không ghi}. So file sau khi chạy với `truoc` (bản lúc dựng): ô đổi được ghi vào dòng trong CSDL NẾU ô đó trong CSDL vẫn còn giá
    trị lúc dựng — ai đó vừa sửa đúng ô ấy trong lúc script chạy thì giữ giá trị của họ. Dòng mới (Bước 5 thêm thửa vào HỒ SƠ OCR, Bước
    2 thêm thửa vào THEO DÕI) nối cuối tab; thửa đó đã có trong CSDL (lượt chạy khác vừa thêm) thì không thêm lần hai.
    chi_cot: chỉ nhận ô đổi ở các cột này của dòng cũ (Bước 2 chỉ được điền COT_DIEN — nó ghi lại cả file nên ô khác có thể lệch cách
    viết mà không phải đổi thật); None = mọi cột."""
    tio, _ = loi()
    cot = cot_gia_tri()
    cot_so = cot if chi_cot is None else [c for c in cot if c in chi_cot]
    kq = {'sua': 0, 'them': 0, 'giu_cua_nguoi_khac': 0}
    for tab in tio.cac_sheet(duong):
        dong_file, _ = tio.load(duong, sheet=tab)
        doi, moi = {}, []
        for d in dong_file:
            khoa = tio._s(d.get(tio.KEY))
            cu = truoc.get((tab, khoa))
            if cu is None:
                if khoa:
                    moi.append(d)
                continue
            khac = {c: tio._s(d.get(c)) for c in cot_so if tio._s(d.get(c)) != cu.get(c, '')}
            if khac:
                doi[khoa] = (cu, khac)
        _ap_tab(phien, dia_ban_id, tab, doi, moi, kq)
    phien.flush()
    return kq


def doc_so(phien, dia_ban_id):
    """Cả sổ của địa bàn → {sheet: {Mã tờ-thửa: {cột: chữ}}} theo thứ tự trong sổ, {} khi địa bàn chưa có sổ. Chỉ đọc ba cột, không dựng
    bản ghi ORM: sổ một xã ~30.000 dòng."""
    ra = {}
    for tab, khoa, gia_tri in phien.execute(select(M.TheoDoiThua.tab, M.TheoDoiThua.ma_to_thua, M.TheoDoiThua.gia_tri)
                                            .where(M.TheoDoiThua.dia_ban_id == dia_ban_id).order_by(M.TheoDoiThua.thu_tu, M.TheoDoiThua.id)):
        ra.setdefault(tab, {})[khoa] = gia_tri
    return ra


def ap_so(phien, dia_ban_id, so):
    """Đưa những gì quy tắc đánh dấu đã đổi trên `so` (2_gcn_tracker.SoDong dựng từ doc_so) vào CSDL — kết quả và cách giữ ô người khác
    vừa sửa như ap_tu_file."""
    tio, T = loi()
    kq = {'sua': 0, 'them': 0, 'giu_cua_nguoi_khac': 0}
    for tab in T.CAC_SHEET_THUA:
        doi = {}
        for khoa, o in so.doi[tab].items():
            cu = so.goc[tab][khoa]
            khac = {c: v for c, v in o.items() if v != cu.get(c, '')}
            if khac:
                doi[khoa] = (cu, khac)
        _ap_tab(phien, dia_ban_id, tab, doi, list(so.moi.values()) if tab == T.OCR_SHEET else [], kq)
    phien.flush()
    return kq


def _ap_tab(phien, dia_ban_id, tab, doi, moi, kq):
    """Ghi phần đã đổi của một sheet vào CSDL (ap_tu_file, ap_so), cộng vào kq. doi: {Mã tờ-thửa: (dòng lúc đọc, {cột: chữ mới})};
    moi: dòng thêm mới, theo thứ tự thêm."""
    tio, _ = loi()
    cac_khoa = list(doi)
    for dau in range(0, len(cac_khoa), LO_KHOA):
        for bg in phien.execute(select(M.TheoDoiThua).where(M.TheoDoiThua.dia_ban_id == dia_ban_id, M.TheoDoiThua.tab == tab,
                                                            M.TheoDoiThua.ma_to_thua.in_(cac_khoa[dau:dau + LO_KHOA])).with_for_update()).scalars():
            cu, khac = doi[bg.ma_to_thua]
            ghi = {c: v for c, v in khac.items() if bg.gia_tri.get(c, '') == cu.get(c, '')}
            kq['giu_cua_nguoi_khac'] += sum(1 for c, v in khac.items() if c not in ghi and bg.gia_tri.get(c, '') != v)   # ô đã đúng giá trị mới: không tính
            if ghi:
                for k, v in gia_tri_sau(bg, ghi).items():
                    setattr(bg, k, v)
                bg.phien_ban, bg.sua_luc = bg.phien_ban + 1, func.now()
                kq['sua'] += 1
    if moi:                                 # thửa lượt chạy khác (phiên khác) vừa thêm vào sổ: đã có thì thôi, không thêm lần hai
        khoa_moi, da_co = [tio._s(d[tio.KEY]) for d in moi], set()
        for dau in range(0, len(khoa_moi), LO_KHOA):
            da_co.update(phien.execute(select(M.TheoDoiThua.ma_to_thua).where(
                M.TheoDoiThua.dia_ban_id == dia_ban_id, M.TheoDoiThua.tab == tab,
                M.TheoDoiThua.ma_to_thua.in_(khoa_moi[dau:dau + LO_KHOA]))).scalars())
        moi = [d for d in moi if tio._s(d[tio.KEY]) not in da_co]
    if moi:
        phien.flush()
        cuoi = phien.execute(select(func.coalesce(func.max(M.TheoDoiThua.thu_tu), -1)).where(M.TheoDoiThua.dia_ban_id == dia_ban_id,
                                                                                           M.TheoDoiThua.tab == tab)).scalar_one()
        ban_ghi = [{'dia_ban_id': dia_ban_id, 'tab': tab, 'ma_to_thua': tio._s(d[tio.KEY]), 'thu_tu': cuoi + i, **_tu_dong(d)}
                   for i, d in enumerate(moi, 1)]
        for dau in range(0, len(ban_ghi), 2000):
            phien.execute(insert(M.TheoDoiThua), ban_ghi[dau:dau + 2000])
        kq['them'] += len(moi)
