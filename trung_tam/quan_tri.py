"""Lệnh quản trị chạy trên máy chủ (không qua API — dùng khi chưa có ai đăng nhập được, ví dụ tạo admin đầu tiên).

python -m trung_tam.quan_tri them-nguoi --email ten@gmail.com [--ho-ten "…"] [--vai admin|nhan_vien]
    Thêm người (hoặc đổi họ tên / vai, mở khóa nếu đã có). Ghi nhật ký với người làm = trống (lệnh máy chủ).

python -m trung_tam.quan_tri nhap-dia-ban <tỉnh>/<xã> [--goc <thư mục dự án có data/>]
    Đưa địa bàn đang làm trên máy (data/<tỉnh>/<xã>/thon.json + dia_ban.json, tên có dấu như giao diện) vào CSDL: thêm / cập nhật
    địa bàn và từng thôn (tên, thứ tự, tờ bản đồ, thôn cũ) theo tên. Chạy lại không tạo trùng, không đổi gì nếu file không đổi; thôn
    chỉ có trong CSDL (không còn trong file) giữ nguyên và được liệt kê — xóa thì làm trên app. Đọc file bằng chính hàm của
    scripts/config.py (doc_thon, doc_to_thon, doc_thon_cu, doc_ma_xa, ten_co_dau). Mỗi thay đổi có nhật ký + sự kiện."""

import argparse
import re
import sys
from pathlib import Path

from sqlalchemy import func, select

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import CauHinh
from trung_tam.csdl import tao_engine, tao_nha_may

COT = ('email', 'ho_ten', 'vai', 'khoa')
COT_DIA_BAN = ('ma', 'ten_tinh', 'ten_xa', 'ma_xa')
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
    return {'ma': ma, 'ten_tinh': tinh, 'ten_xa': xa, 'ma_xa': ma_xa if ma_xa and re.fullmatch(r'\d{5}', ma_xa) else None}, thon


def _ghi(phien, mo_hinh, cot, gia_tri, cu, doi_tuong, dia_ban_id_cua):
    """Thêm (cu None) hoặc sửa khi khác → 'them' / 'sua' / None (không đổi). Nhật ký + sự kiện trong cùng giao dịch."""
    if cu is None:
        moi = mo_hinh(**gia_tri)
        phien.add(moi)
        phien.flush()
        db_id = dia_ban_id_cua(moi)
        nhat_ky.ghi(phien, None, 'them', doi_tuong, moi.id, sau=nhat_ky.anh(moi, cot), dia_ban_id=db_id)
        dong_bo.phat(phien, 'them', doi_tuong, moi.id, db_id, nhat_ky.anh(moi, cot))
        return moi, 'them'
    truoc = nhat_ky.anh(cu, cot)
    if all(truoc[c] == gia_tri[c] for c in cot if c in gia_tri):
        return cu, None
    for c, v in gia_tri.items():
        setattr(cu, c, v)
    cu.phien_ban, cu.sua_luc = cu.phien_ban + 1, func.now()
    phien.flush()
    db_id = dia_ban_id_cua(cu)
    nhat_ky.ghi(phien, None, 'sua', doi_tuong, cu.id, truoc=truoc, sau=nhat_ky.anh(cu, cot), dia_ban_id=db_id)
    dong_bo.phat(phien, 'sua', doi_tuong, cu.id, db_id, nhat_ky.anh(cu, cot))
    return cu, 'sua'


def nhap_dia_ban(phien, ma, goc=GOC_DU_AN):
    """→ {'dia_ban': them|sua|None, 'them': [thôn], 'sua': [thôn], 'chi_trong_csdl': [thôn]}."""
    gia_tri, ds_thon = doc_dia_ban_may(ma, goc)
    cu = phien.execute(select(M.DiaBan).where(M.DiaBan.ma == ma).with_for_update()).scalar()
    db, viec = _ghi(phien, M.DiaBan, COT_DIA_BAN, gia_tri, cu, 'dia_ban', lambda x: x.id)
    kq = {'dia_ban': viec, 'them': [], 'sua': [], 'chi_trong_csdl': []}
    co = {t.ten: t for t in phien.execute(select(M.Thon).where(M.Thon.dia_ban_id == db.id).with_for_update()).scalars()}
    for t in ds_thon:
        _, v = _ghi(phien, M.Thon, COT_THON, {**t, 'dia_ban_id': db.id}, co.pop(t['ten'], None), 'thon', lambda x: x.dia_ban_id)
        if v:
            kq[v].append(t['ten'])
    kq['chi_trong_csdl'] = sorted(co)
    return kq


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.quan_tri', description='Lệnh quản trị máy chủ trung tâm')
    lenh = p.add_subparsers(dest='lenh', required=True)
    tn = lenh.add_parser('them-nguoi', help='thêm người dùng (hoặc đổi vai / mở khóa người đã có)')
    tn.add_argument('--email', required=True, help='Gmail người dùng đăng nhập')
    tn.add_argument('--ho-ten', default='', help='họ tên hiển thị (để trống thì lấy tên Google lúc đăng nhập đầu)')
    tn.add_argument('--vai', default='nhan_vien', choices=M.VAI_NGUOI, help='admin hoặc nhan_vien (mặc định)')
    nd_ = lenh.add_parser('nhap-dia-ban', help='đưa địa bàn trên máy (thon.json, dia_ban.json) vào CSDL')
    nd_.add_argument('ma', help='mã địa bàn như thư mục data/, vd bac_ninh/cam_ly')
    nd_.add_argument('--goc', default=str(GOC_DU_AN), help='thư mục dự án chứa data/ (mặc định thư mục của mã nguồn này)')
    a = p.parse_args(argv)
    engine = tao_engine(CauHinh.tu_moi_truong().db_url)
    with tao_nha_may(engine).begin() as phien:
        if a.lenh == 'them-nguoi':
            nd, da_co = them_nguoi(phien, a.email, a.ho_ten, a.vai)
            print(f'{"Đã cập nhật" if da_co else "Đã thêm"} {nd.email} (vai {nd.vai})')
        else:
            kq = nhap_dia_ban(phien, a.ma, Path(a.goc))
            print(f'Địa bàn {a.ma}: {({"them": "đã thêm", "sua": "đã cập nhật"}).get(kq["dia_ban"], "không đổi")}; thôn thêm '
                  f'{len(kq["them"])}, sửa {len(kq["sua"])}' + (f'; chỉ có trong CSDL (giữ nguyên): {", ".join(kq["chi_trong_csdl"])}'
                                                                if kq['chi_trong_csdl'] else ''))
    engine.dispose()
    return 0


if __name__ == '__main__':
    sys.exit(main())
