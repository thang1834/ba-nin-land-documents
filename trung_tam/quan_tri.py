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
    scripts/config.py (doc_thon, doc_to_thon, doc_thon_cu, doc_ma_xa, ten_co_dau). Mỗi thay đổi có nhật ký + sự kiện.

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
    Đưa sổ bàn giao báo cáo Bước 5 (data/<tỉnh>/<xã>/ban_giao/so_ban_giao.xlsx, đọc bằng scripts/ban_giao.py) vào CSDL, giữ "Ghi lúc"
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

from trung_tam import dong_bo, lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import CauHinh
from trung_tam.csdl import tao_engine, tao_nha_may

COT = ('email', 'ho_ten', 'vai', 'khoa')
COT_DIA_BAN = ('ma', 'ten_tinh', 'ten_xa', 'ma_xa', 'cau_hinh')
COT_THON = ('ten', 'thu_tu', 'to_ban_do', 'thon_cu')
GOC_DU_AN = Path(__file__).resolve().parent.parent


def them_nguoi(phien, email, ho_ten='', vai='nhan_vien'):
    """→ (NguoiDung, đã có từ trước hay không). Đã có thì cập nhật họ tên (nếu truyền), vai, mở khóa; tăng phien_ban."""
    if vai not in M.VAI_NGUOI:
        raise SystemExit(f'Vai phải là một trong: {", ".join(M.VAI_NGUOI)}')
    email = email.strip().lower()
    nd = phien.execute(select(M.NguoiDung).where(M.NguoiDung.email == email).with_for_update()).scalar()
    if nd is None:
        nd = M.NguoiDung(email=email, ho_ten=ho_ten.strip(), vai=vai)
        phien.add(nd)
        phien.flush()
        nhat_ky.ghi(phien, None, 'them', 'nguoi_dung', nd.id, sau=nhat_ky.anh(nd, COT))
        return nd, False
    truoc = nhat_ky.anh(nd, COT)
    nd.ho_ten = ho_ten.strip() or nd.ho_ten
    nd.vai, nd.khoa, nd.phien_ban = vai, False, nd.phien_ban + 1
    phien.flush()
    nhat_ky.ghi(phien, None, 'sua', 'nguoi_dung', nd.id, truoc=truoc, sau=nhat_ky.anh(nd, COT))
    return nd, True


def _nguoi_theo_email(phien, email):
    nd = phien.execute(select(M.NguoiDung).where(M.NguoiDung.email == email.strip().lower()).with_for_update()).scalar()
    if nd is None:
        raise SystemExit(f'Không có người dùng {email} — thêm bằng them-nguoi')
    return nd


def dat_quyen(phien, email, ma_dia_ban, vai):
    """vai 'xem' / 'sua' → cấp hay đổi; 'bo' → bỏ quyền. → câu báo. Nhật ký như tuyến /quan-tri/nguoi-dung/{id}/quyen."""
    nd = _nguoi_theo_email(phien, email)
    db = phien.execute(select(M.DiaBan).where(M.DiaBan.ma == ma_dia_ban)).scalar()
    if db is None:
        raise SystemExit(f'Không có địa bàn {ma_dia_ban}')
    q = phien.execute(select(M.QuyenDiaBan).where(M.QuyenDiaBan.nguoi_dung_id == nd.id, M.QuyenDiaBan.dia_ban_id == db.id)
                      .with_for_update()).scalar()
    khoa = f'{nd.id}:{db.ma}'
    if vai == 'bo':
        if q is None:
            return f'{nd.email} không có quyền ở {db.ma}'
        nhat_ky.ghi(phien, None, 'bo_quyen', 'quyen_dia_ban', khoa, truoc={'vai': q.vai}, dia_ban_id=db.id)
        phien.delete(q)
        return f'Đã bỏ quyền của {nd.email} ở {db.ma}'
    if vai not in M.VAI_DIA_BAN:
        raise SystemExit(f'Vai phải là một trong: {", ".join(M.VAI_DIA_BAN)}, bo')
    nhat_ky.ghi(phien, None, 'cap_quyen', 'quyen_dia_ban', khoa, truoc={'vai': q.vai} if q else None, sau={'vai': vai}, dia_ban_id=db.id)
    if q is None:
        phien.add(M.QuyenDiaBan(nguoi_dung_id=nd.id, dia_ban_id=db.id, vai=vai))
    else:
        q.vai = vai
    note = ' (admin vốn làm được mọi địa bàn)' if nd.vai == 'admin' else ''
    return f'{nd.email}: quyền {vai} ở {db.ma}{note}'


def khoa_nguoi(phien, email):
    nd = _nguoi_theo_email(phien, email)
    if nd.vai == 'admin' and not nd.khoa:
        con = phien.scalar(select(func.count()).select_from(M.NguoiDung).where(M.NguoiDung.vai == 'admin', M.NguoiDung.khoa.is_(False)))
        if con <= 1:
            raise SystemExit('Đây là admin cuối cùng còn mở — thêm admin khác trước')
    if nd.khoa:
        return f'{nd.email} đã bị khóa từ trước'
    truoc = nhat_ky.anh(nd, COT)
    nd.khoa, nd.phien_ban = True, nd.phien_ban + 1
    phien.flush()
    nhat_ky.ghi(phien, None, 'sua', 'nguoi_dung', nd.id, truoc=truoc, sau=nhat_ky.anh(nd, COT))
    return f'Đã khóa {nd.email} — mọi phiên bị từ chối từ yêu cầu kế tiếp'


def ds_thiet_bi(phien, email=None, ca_da_thu_hoi=False):
    """[(ThietBi, email)] theo số thiết bị."""
    cau = select(M.ThietBi, M.NguoiDung.email).join(M.NguoiDung, M.NguoiDung.id == M.ThietBi.nguoi_dung_id).order_by(M.ThietBi.id)
    if email:
        cau = cau.where(M.NguoiDung.email == email.strip().lower())
    if not ca_da_thu_hoi:
        cau = cau.where(M.ThietBi.thu_hoi_luc.is_(None))
    return list(phien.execute(cau))


def thu_hoi_thiet_bi(phien, id_):
    tb = phien.get(M.ThietBi, id_, with_for_update=True)
    if tb is None:
        raise SystemExit(f'Không có thiết bị số {id_}')
    if tb.thu_hoi_luc is not None:
        return f'Thiết bị {id_} ({tb.ten}) đã thu hồi từ trước'
    tb.thu_hoi_luc = func.now()
    nhat_ky.ghi(phien, None, 'thu_hoi', 'thiet_bi', tb.id, sau={'ten': tb.ten, 'nguoi_dung_id': tb.nguoi_dung_id})
    return f'Đã thu hồi thiết bị {id_} ({tb.ten}) — mọi phiên của nó hết hiệu lực ngay'


def _config():
    duong = str(GOC_DU_AN / 'scripts')
    if duong not in sys.path:
        sys.path.insert(0, duong)
    import config
    return config


def doc_dia_ban_may(ma, goc=GOC_DU_AN):
    """Địa bàn trên máy → ({ma, ten_tinh, ten_xa, ma_xa}, [{ten, thu_tu, to_ban_do, thon_cu}]) theo thứ tự của thon.json."""
    cfg = _config()
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    dd = cfg.duong_dan(goc, ma)
    if not Path(dd['THON_PATH']).parent.is_dir():
        raise SystemExit(f'Không có thư mục địa bàn {Path(dd["THON_PATH"]).parent}')
    tinh, xa = cfg.ten_co_dau(ma, root=goc)
    ma_xa = cfg.doc_ma_xa(dd['DIA_BAN_PATH'], ma) or None
    to, cu = cfg.doc_to_thon(dd['THON_PATH']), cfg.doc_thon_cu(dd['THON_PATH'])
    thon = [{'ten': t, 'thu_tu': i, 'to_ban_do': to.get(t, []), 'thon_cu': cu.get(t, {})}
            for i, t in enumerate(cfg.doc_thon(dd['THON_PATH']))]
    try:                                      # nguyên dia_ban.json (quy đổi tờ, địa chỉ 2 cấp, khai danh sách đã làm…): Bước 5 trên máy chủ cần
        cau_hinh = json.loads(Path(dd['DIA_BAN_PATH']).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        cau_hinh = {}
    return {'ma': ma, 'ten_tinh': tinh, 'ten_xa': xa, 'ma_xa': ma_xa if ma_xa and re.fullmatch(r'\d{5}', ma_xa) else None,
            'cau_hinh': cau_hinh if isinstance(cau_hinh, dict) else {}}, thon


def _ghi(phien, mo_hinh, cot, gia_tri, cu, doi_tuong, dia_ban_id_cua, ai=None):
    """Thêm (cu None) hoặc sửa khi khác → 'them' / 'sua' / None (không đổi). Nhật ký (người làm `ai`; None = lệnh chạy trên máy
    chủ) + sự kiện trong cùng giao dịch."""
    if cu is None:
        moi = mo_hinh(**gia_tri)
        phien.add(moi)
        phien.flush()
        db_id = dia_ban_id_cua(moi)
        nhat_ky.ghi(phien, ai, 'them', doi_tuong, moi.id, sau=nhat_ky.anh(moi, cot), dia_ban_id=db_id)
        dong_bo.phat(phien, 'them', doi_tuong, moi.id, db_id, nhat_ky.anh(moi, cot))
        return moi, 'them'
    truoc = nhat_ky.anh(cu, cot)
    # thôn cũ: khác thứ tự khai cũng là khác (dict == dict bỏ qua thứ tự khóa)
    if all(M.giong_ca_thu_tu(truoc[c], gia_tri[c]) if c == 'thon_cu' else truoc[c] == gia_tri[c] for c in cot if c in gia_tri):
        return cu, None
    for c, v in gia_tri.items():
        setattr(cu, c, v)
    cu.phien_ban, cu.sua_luc = cu.phien_ban + 1, func.now()
    phien.flush()
    db_id = dia_ban_id_cua(cu)
    nhat_ky.ghi(phien, ai, 'sua', doi_tuong, cu.id, truoc=truoc, sau=nhat_ky.anh(cu, cot), dia_ban_id=db_id)
    dong_bo.phat(phien, 'sua', doi_tuong, cu.id, db_id, nhat_ky.anh(cu, cot))
    return cu, 'sua'


def nhap_dia_ban(phien, ma, goc=GOC_DU_AN):
    """→ {'dia_ban': them|sua|None, 'them': [thôn], 'sua': [thôn], 'chi_trong_csdl': [thôn]}."""
    kq = ap_dia_ban(phien, *doc_dia_ban_may(ma, goc))
    kq.pop('id')
    return kq


def ap_dia_ban(phien, gia_tri, ds_thon, ai=None, xoa_thua=False):
    """Ghi địa bàn + thôn (dạng doc_dia_ban_may trả) vào CSDL — dùng chung cho lệnh nhap-dia-ban (đọc file trên máy chủ), tuyến nhận
    dữ liệu máy quản trị đẩy lên (trung_tam/routers/nhap.py) và trang Quản trị trên bản web (routers/quan_tri_dia_ban.py — `ai` là quản
    trị viên đang làm; xoa_thua=True: ds_thon là CẢ bảng thôn, thôn trong CSDL không có trong bảng thì xóa, kq['xoa']). → như
    nhap_dia_ban, thêm 'id'."""
    ma = gia_tri['ma']
    cu = phien.execute(select(M.DiaBan).where(M.DiaBan.ma == ma).with_for_update()).scalar()
    db, viec = _ghi(phien, M.DiaBan, COT_DIA_BAN, gia_tri, cu, 'dia_ban', lambda x: x.id, ai)
    kq = {'id': db.id, 'dia_ban': viec, 'them': [], 'sua': [], 'chi_trong_csdl': []}
    co = {t.ten: t for t in phien.execute(select(M.Thon).where(M.Thon.dia_ban_id == db.id).with_for_update()).scalars()}
    for t in ds_thon:
        _, v = _ghi(phien, M.Thon, COT_THON, {**t, 'dia_ban_id': db.id}, co.pop(t['ten'], None), 'thon', lambda x: x.dia_ban_id, ai)
        if v:
            kq[v].append(t['ten'])
    if not xoa_thua:
        kq['chi_trong_csdl'] = sorted(co)
        return kq
    for t in co.values():
        truoc, id_ = nhat_ky.anh(t, COT_THON), t.id
        phien.delete(t)
        phien.flush()
        nhat_ky.ghi(phien, ai, 'xoa', 'thon', id_, truoc=truoc, dia_ban_id=db.id)
        dong_bo.phat(phien, 'xoa', 'thon', id_, db.id, {'id': id_})
    kq['xoa'] = sorted(co)
    return kq


# Khai báo địa bàn sửa được ở HAI nơi: file dia_ban.json / thon.json của máy quản trị (day_len đẩy lên ở đầu mỗi lượt) và máy chủ (trang
# Quản trị của bản web — routers/quan_tri_dia_ban.py; tuyến /dia-ban, /thon của app). 17/11/2026: lượt đẩy không được âm thầm ghi đè phần
# người ta vừa sửa trên máy chủ — tuyến PUT /api/v1/nhap/dia-ban hỏi hai hàm dưới.
KHOA_KHAI_BAO = {'dia_chi_2_cap': 'Địa chỉ 2 cấp', 'quy_doi_to': 'quy đổi tờ'}      # khóa của cau_hinh sửa được trên máy chủ


def nguoi_sua_khai_bao(phien, db_id):
    """Lần đổi khai báo GẦN NHẤT của địa bàn (nhật ký them / sua / xoa của bảng dia_ban, thon) là do một người làm trên máy chủ →
    (email, lúc). Do máy quản trị đẩy lên (ap_dia_ban không có `ai` — dòng nhật ký không người làm) hoặc chưa đổi lần nào → None."""
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.dia_ban_id == db_id, M.NhatKy.doi_tuong.in_(('dia_ban', 'thon')),
                                              M.NhatKy.hanh_dong.in_(('them', 'sua', 'xoa'))).order_by(M.NhatKy.id.desc()).limit(1)).scalar()
    if nk is None or nk.nguoi_dung_id is None:
        return None
    nd = phien.get(M.NguoiDung, nk.nguoi_dung_id)
    return (nd.email if nd else ''), nk.luc


def khac_khai_bao(phien, db, gia_tri, ds_thon):
    """Bản gửi lên (dạng doc_dia_ban_may) khác khai báo đang có của địa bàn `db` ở đâu → [nhãn] — chỉ xét phần sửa được trên máy chủ:
    tên, mã xã, Địa chỉ 2 cấp, quy đổi tờ, danh sách thôn (tên + thứ tự), tờ của thôn, thôn cũ (kể cả thứ tự khai). [] = giống."""
    khac = []
    if (db.ten_tinh, db.ten_xa) != (gia_tri['ten_tinh'], gia_tri['ten_xa']):
        khac.append('tên')
    if (db.ma_xa or None) != (gia_tri.get('ma_xa') or None):
        khac.append('mã xã')
    cu, moi = db.cau_hinh or {}, gia_tri.get('cau_hinh') or {}
    khac += [nhan for k, nhan in KHOA_KHAI_BAO.items() if cu.get(k) != moi.get(k)]
    co = phien.execute(select(M.Thon).where(M.Thon.dia_ban_id == db.id).order_by(M.Thon.thu_tu, M.Thon.id)).scalars().all()
    gui = sorted(ds_thon, key=lambda t: t.get('thu_tu', 0))
    if [t.ten for t in co] != [t['ten'] for t in gui]:
        khac.append('danh sách thôn')
    theo_ten = {t['ten']: t for t in gui}
    chung = [(t, theo_ten[t.ten]) for t in co if t.ten in theo_ten]
    if any(list(c.to_ban_do or []) != list(g.get('to_ban_do') or []) for c, g in chung):
        khac.append('tờ của thôn')
    if any(not M.giong_ca_thu_tu(c.thon_cu, g.get('thon_cu')) for c, g in chung):
        khac.append('thôn cũ')
    return khac


def nhap_ra_soat(phien, ma, ma_phien, goc=GOC_DU_AN, bang=None, ghi_de=False):
    """→ {tên bảng: số dòng đã nhập}."""
    from trung_tam import ra_soat as RS
    cfg = _config()
    _, review = RS.loi()
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    db = phien.execute(select(M.DiaBan).where(M.DiaBan.ma == ma)).scalar()
    if db is None:
        raise SystemExit(f'Địa bàn {ma} chưa có trong CSDL — chạy nhap-dia-ban {ma} trước.')
    thu_muc = cfg.thu_muc_dot(ma_phien, dot_dir=cfg.duong_dan(goc, ma)['DOT_DIR'])['DOT']
    ds = cfg.cac_bang_ra_soat(thu_muc)
    if bang:
        ds = [p for p in ds if bang in (p.name, cfg.khoa_bang(p.name))]
    if not ds:
        raise SystemExit(f'Không thấy bảng rà soát {bang or "ra_soat*.xlsx"} trong {thu_muc}')
    return {cfg.khoa_bang(p.name): RS.nhap_bang(phien, db, ma_phien, cfg.khoa_bang(p.name), review.read_review(p, full=True), ghi_de=ghi_de)
            for p in ds}


def nhap_ho_so(phien, ma, ma_phien, goc=GOC_DU_AN, thu_muc_kho=None):
    """→ kết quả của ho_so.nhap_ho_so_phien. thu_muc_kho: thư mục kho tệp (mặc định TRUNG_TAM_KHO_TEP)."""
    from trung_tam import ho_so as HS
    from trung_tam.kho_tep import KhoTep
    cfg = _config()
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    thu_muc_kho = thu_muc_kho or CauHinh.tu_moi_truong().kho_tep
    if not thu_muc_kho:
        raise SystemExit('Chưa đặt thư mục kho tệp — thêm TRUNG_TAM_KHO_TEP=<thư mục> vào biến môi trường hoặc .secrets/trung_tam.env.')
    db = phien.execute(select(M.DiaBan).where(M.DiaBan.ma == ma)).scalar()
    if db is None:
        raise SystemExit(f'Địa bàn {ma} chưa có trong CSDL — chạy nhap-dia-ban {ma} trước.')
    thu_muc = cfg.thu_muc_dot(ma_phien, dot_dir=cfg.duong_dan(goc, ma)['DOT_DIR'])['DOT']
    if not (thu_muc / 'ho_so').is_dir():
        raise SystemExit(f'Không thấy thư mục hồ sơ {thu_muc / "ho_so"}')
    return HS.nhap_ho_so_phien(phien, KhoTep(thu_muc_kho), db, ma_phien, thu_muc)


def _dia_ban_trong_csdl(phien, ma):
    if not re.fullmatch(r'[a-z0-9_]+/[a-z0-9_]+', ma):
        raise SystemExit(f'Mã địa bàn dạng <tỉnh>/<xã> không dấu như thư mục data/ (vd bac_ninh/cam_ly), nhận được: {ma}')
    db = phien.execute(select(M.DiaBan).where(M.DiaBan.ma == ma)).scalar()
    if db is None:
        raise SystemExit(f'Địa bàn {ma} chưa có trong CSDL — chạy nhap-dia-ban {ma} trước.')
    return db


def nhap_da_lam(phien, ma, goc=GOC_DU_AN, thu_muc_kho=None):
    """→ (tên file, số dòng đã nhập)."""
    from trung_tam import so_sach as SS
    from trung_tam.kho_tep import KhoTep
    cfg, _, da_lam = SS.loi()
    db = _dia_ban_trong_csdl(phien, ma)
    dd = cfg.duong_dan(goc, ma)
    try:
        dl = da_lam.doc(dd['DIA_BAN_PATH'], dd['INPUT_EXCEL'])
    except da_lam.DaLamLoi as e:
        raise SystemExit(f'Không đọc được danh sách đã làm của {ma}: {e}') from None
    if dl is None:
        raise SystemExit(f'Địa bàn {ma} chưa khai danh sách đã làm (dia_ban.json "da_lam") — khai ở trang Quản trị địa bàn trên máy rồi chạy lại.')
    thu_muc_kho = thu_muc_kho or CauHinh.tu_moi_truong().kho_tep
    return dl.ten, SS.nhap_da_lam(phien, db, dl, KhoTep(thu_muc_kho) if thu_muc_kho else None)


def nhap_ban_giao(phien, ma, goc=GOC_DU_AN, ghi_de=False):
    """→ số dòng sổ đã nhập."""
    from trung_tam import so_sach as SS
    cfg, ban_giao, _ = SS.loi()
    db = _dia_ban_trong_csdl(phien, ma)
    tep = ban_giao.duong_dan(cfg.duong_dan(goc, ma))
    if not tep.is_file():
        raise SystemExit(f'Không thấy sổ bàn giao {tep}')
    try:
        dong = ban_giao.doc(tep)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    return SS.nhap_so(phien, db, dong, ghi_de=ghi_de)


def nhap_so_theo_doi(phien, ma, goc=GOC_DU_AN, ghi_de=False):
    """→ {sheet: số dòng đã nhập}."""
    from trung_tam import so_sach as SS
    from trung_tam import theo_doi as TD
    cfg, _, _ = SS.loi()
    tio, _ = TD.loi()
    db = _dia_ban_trong_csdl(phien, ma)
    tep = Path(cfg.duong_dan(goc, ma)['THEO_DOI_PATH'])
    if not tep.is_file():
        raise SystemExit(f'Không thấy sổ theo dõi {tep}')
    theo_tab, thieu = {}, []
    try:
        for tab in tio.cac_sheet(tep):
            theo_tab[tab], _ = tio.load(tep, thieu=thieu, sheet=tab)
    except (ValueError, KeyError) as e:
        raise SystemExit(str(e.args[0] if e.args else e)) from None
    if thieu:
        raise SystemExit(f'Sổ {tep.name} còn cấu trúc cũ (thiếu cột {", ".join(dict.fromkeys(thieu))}) — chạy Bước 2 trên máy một lần để '
                         'chuyển sổ rồi nhập lại.')
    if not theo_tab:
        raise SystemExit(f'Sổ {tep.name} không có sheet thửa nào.')
    return TD.nhap_so(phien, db, theo_tab, ghi_de=ghi_de)


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.quan_tri', description='Lệnh quản trị máy chủ trung tâm')
    lenh = p.add_subparsers(dest='lenh', required=True)
    tn = lenh.add_parser('them-nguoi', help='thêm người dùng (hoặc đổi vai / mở khóa người đã có)')
    tn.add_argument('--email', required=True, help='Gmail người dùng đăng nhập')
    tn.add_argument('--ho-ten', default='', help='họ tên hiển thị (để trống thì lấy tên Google lúc đăng nhập đầu)')
    tn.add_argument('--vai', default='nhan_vien', choices=M.VAI_NGUOI, help='admin hoặc nhan_vien (mặc định)')
    qy = lenh.add_parser('quyen', help='cấp / đổi / bỏ quyền của một người ở một địa bàn')
    qy.add_argument('--email', required=True, help='Gmail người dùng')
    qy.add_argument('--dia-ban', required=True, help='mã địa bàn, vd bac_ninh/cam_ly')
    qy.add_argument('--vai', required=True, choices=(*M.VAI_DIA_BAN, 'bo'), help='xem, sua, hoặc bo (bỏ quyền)')
    kn = lenh.add_parser('khoa-nguoi', help='khóa một người (mở lại bằng them-nguoi)')
    kn.add_argument('--email', required=True, help='Gmail người dùng')
    tb = lenh.add_parser('thiet-bi', help='liệt kê thiết bị đã đăng nhập')
    tb.add_argument('--email', default='', help='chỉ thiết bị của người này')
    tb.add_argument('--ca-da-thu-hoi', action='store_true', help='kể cả thiết bị đã thu hồi')
    th = lenh.add_parser('thu-hoi-thiet-bi', help='thu hồi một thiết bị (mọi phiên của nó hết hiệu lực ngay)')
    th.add_argument('id', type=int, help='số thiết bị (cột đầu của lệnh thiet-bi)')
    nd_ = lenh.add_parser('nhap-dia-ban', help='đưa địa bàn trên máy (thon.json, dia_ban.json) vào CSDL')
    nd_.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    nd_.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    rs = lenh.add_parser('nhap-ra-soat', help='đưa bảng rà soát xlsx của một phiên Bước 4 vào CSDL')
    rs.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    rs.add_argument('phien', help='mã phiên Bước 4 (tên thư mục trong dot/)')
    rs.add_argument('--bang', default='', help='chỉ nhập bảng tên này (vd ra_soat.xlsx); mặc định mọi ra_soat*.xlsx của phiên')
    rs.add_argument('--ghi-de', action='store_true', help='bảng đã có trong CSDL: thay bằng file (dòng giống file giữ nguyên)')
    rs.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    hs = lenh.add_parser('nhap-ho-so', help='đưa hồ sơ (JSON máy đọc + PDF) của một phiên Bước 4 lên máy chủ')
    hs.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    hs.add_argument('phien', help='mã phiên Bước 4 (tên thư mục trong dot/)')
    hs.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    dl = lenh.add_parser('nhap-da-lam', help='đưa danh sách hồ sơ đã làm (Biểu 1) của địa bàn vào CSDL')
    dl.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    dl.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    bg = lenh.add_parser('nhap-ban-giao', help='đưa sổ bàn giao báo cáo Bước 5 của địa bàn vào CSDL')
    bg.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    bg.add_argument('--ghi-de', action='store_true', help='sổ trong CSDL đã có dòng: thay cả sổ bằng file')
    bg.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    td = lenh.add_parser('nhap-so-theo-doi', help='đưa sổ theo dõi THEO_DOI_GCN.xlsx của địa bàn vào CSDL')
    td.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    td.add_argument('--ghi-de', action='store_true', help='sổ trong CSDL đã có dòng: thay cả sổ bằng file (thửa giống file giữ nguyên)')
    td.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    a = p.parse_args(argv)
    engine = tao_engine(CauHinh.tu_moi_truong().db_url)
    with tao_nha_may(engine).begin() as phien:
        if a.lenh.startswith('nhap-'):
            lich_su.dat(phien, nguon='day_len')
        if a.lenh == 'them-nguoi':
            nd, da_co = them_nguoi(phien, a.email, a.ho_ten, a.vai)
            print(f'{"Đã cập nhật" if da_co else "Đã thêm"} {nd.email} (vai {nd.vai})')
        elif a.lenh == 'quyen':
            print(dat_quyen(phien, a.email, a.dia_ban, a.vai))
        elif a.lenh == 'khoa-nguoi':
            print(khoa_nguoi(phien, a.email))
        elif a.lenh == 'thiet-bi':
            for tb, email in ds_thiet_bi(phien, a.email or None, a.ca_da_thu_hoi):
                gio = lambda t: t.astimezone().strftime('%d/%m/%Y %H:%M') if t else '—'  # noqa: E731
                print(f'{tb.id}\t{email}\t{tb.ten}\t{tb.loai}\tbản {tb.ban_app or "?"}\tdùng cuối {gio(tb.dung_cuoi_luc)}'
                      + (f'\tthu hồi {gio(tb.thu_hoi_luc)}' if tb.thu_hoi_luc else ''))
        elif a.lenh == 'thu-hoi-thiet-bi':
            print(thu_hoi_thiet_bi(phien, a.id))
        elif a.lenh == 'nhap-da-lam':
            ten, n = nhap_da_lam(phien, a.ma, Path(a.goc))
            print(f'Danh sách đã làm của {a.ma}: đã nhập {n} dòng từ {ten}')
        elif a.lenh == 'nhap-ban-giao':
            print(f'Sổ bàn giao của {a.ma}: đã nhập {nhap_ban_giao(phien, a.ma, Path(a.goc), a.ghi_de)} dòng')
        elif a.lenh == 'nhap-so-theo-doi':
            kq = nhap_so_theo_doi(phien, a.ma, Path(a.goc), a.ghi_de)
            print(f'Sổ theo dõi của {a.ma}: đã nhập ' + ', '.join(f'{n} dòng sheet {t}' for t, n in kq.items()))
        elif a.lenh == 'nhap-ho-so':
            kq = nhap_ho_so(phien, a.ma, a.phien, Path(a.goc))
            print(f'Phiên {a.phien}: hồ sơ thêm {kq["them"]}, cập nhật {kq["sua"]}, không đổi {kq["khong_doi"]}; chép {kq["tep_moi"]} '
                  f'tệp mới ({kq["byte_moi"] / 1e6:.1f} MB) vào kho tệp')
            for cau in kq['loi']:
                print(f'  bỏ qua — {cau}')
        elif a.lenh == 'nhap-ra-soat':
            for ten, n in nhap_ra_soat(phien, a.ma, a.phien, Path(a.goc), a.bang or None, a.ghi_de).items():
                print(f'Phiên {a.phien}, bảng {ten}: đã nhập {n} dòng')
        else:
            kq = nhap_dia_ban(phien, a.ma, Path(a.goc))
            print(f'Địa bàn {a.ma}: {({"them": "đã thêm", "sua": "đã cập nhật"}).get(kq["dia_ban"], "không đổi")}; thôn thêm '
                  f'{len(kq["them"])}, sửa {len(kq["sua"])}' + (f'; chỉ có trong CSDL (giữ nguyên): {", ".join(kq["chi_trong_csdl"])}'
                                                                if kq['chi_trong_csdl'] else ''))
    engine.dispose()
    return 0


if __name__ == '__main__':
    sys.exit(main())
