"""Tự dọn theo hạn lưu trên máy chủ trung tâm (BM-13 — người dùng chốt 29/11/2026: "ok, nhưng trên drive thì giữ alll nhé").

  python -m trung_tam.han_luu [--thu]

Một lượt rồi thoát (timer banin-han-luu, mỗi đêm 02:40 giờ Việt Nam — trung_tam/trien_khai/cai_van_hanh.sh). Ba luật, chỉ theo tuổi:
  1. ảnh trang Tiếp nhận của hồ sơ đã chuyển / đã hủy nhận trước hôm nay NGAY_ANH ngày — như nút Dọn ảnh cũ (tiep_nhan.don_anh, không
     xét người gửi): bỏ ảnh từng trang trên máy chủ, giữ hồ sơ (mã, thôn, ngày, lần chuyển), PDF đã ghép và kết quả OCR;
  2. dòng tn_lich_su (Lịch sử thao tác / Hoàn tác của trang Tiếp nhận) cũ hơn NGAY_TN_LICH_SU ngày — kể cả dòng mồ côi (hồ sơ không còn);
  3. dòng nhat_ky (kể cả lượt xem giấy tờ) cũ hơn THANG_NHAT_KY tháng — qua hàm CSDL nhat_ky_xoa_qua_han (migration 2c4f374671d6), đường
     xóa duy nhất mà trigger chỉ-thêm của bảng chấp nhận, và chỉ cho dòng quá hạn.

Chế độ theo biến TRUNG_TAM_HAN_LUU (trung_tam/cau_hinh.py — kiểm lúc khởi động): `tat` (mặc định) không làm gì; `thu` chỉ liệt kê; `bat`
xóa thật. `--thu`: chỉ liệt kê dù biến đặt gì (xem trước khi bật). KHÔNG gọi Drive: bản trên Drive (kho tệp, sao lưu) giữ tất cả — xóa tệp
ở đây chỉ bỏ bản trên đĩa máy chủ. In một dòng JSON tóm tắt (số dòng, mã hồ sơ — không họ tên, không số giấy); lượt có xóa thì ghi một
dòng nhat_ky `han_luu` (chỉ số đếm). Bản Rust: chưa có — việc này chỉ chạy bằng Python. Cách bật / chạy thử: docs/quan-tri-may-chu.md
mục 3, *Hạn lưu*."""

import argparse
import json
import logging
import sys
from datetime import timedelta

from sqlalchemy import delete, func, select, text

from trung_tam import lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

LOG = logging.getLogger(__name__)
NGAY_ANH = TN.NGAY_GIU_ANH             # 30 — cùng hạn với nút Dọn ảnh cũ
NGAY_TN_LICH_SU = 90
THANG_NHAT_KY = 24                     # = hạn viết cứng trong trigger nhat_ky_chi_them (migration 2c4f374671d6)


def anh_qua_han(phien, truoc):
    """Hồ sơ Tiếp nhận đã chuyển / đã hủy nhận trước `truoc` còn ảnh trang → [(địa bàn id, mã địa bàn, mã hồ sơ, số trang)]."""
    cau = (select(M.TnHoSo.dia_ban_id, M.DiaBan.ma, M.TnHoSo.ma, func.count(M.TnTrang.id))
           .join(M.TnTrang, M.TnTrang.ho_so_id == M.TnHoSo.id).join(M.DiaBan, M.DiaBan.id == M.TnHoSo.dia_ban_id)
           .where(M.TnHoSo.ngay < truoc, M.TnHoSo.trang_thai.in_(TN.XONG))
           .group_by(M.TnHoSo.dia_ban_id, M.DiaBan.ma, M.TnHoSo.id, M.TnHoSo.ma).order_by(M.TnHoSo.dia_ban_id, M.TnHoSo.id))
    return [tuple(d) for d in phien.execute(cau)]


def _tn_lich_su_cu():
    return M.TnLichSu.luc < func.now() - timedelta(days=NGAY_TN_LICH_SU)


def che_do(cau_hinh, thu=False):
    """'tat' | 'thu' | 'bat'. Giá trị lạ của biến (cau_hinh đã báo ĐÁNG NGỜ lúc khởi động) tính như 'tat'."""
    if thu:
        return 'thu'
    return cau_hinh.han_luu if cau_hinh.han_luu in ('thu', 'bat') else 'tat'


def luot(app, thu=False):
    """Một lượt theo chế độ → tóm tắt (dict). Chế độ 'bat': mỗi luật một giao dịch; tệp ảnh bỏ khỏi đĩa SAU khi giao dịch ghi xong."""
    cd = che_do(app.state.cau_hinh, thu)
    tom = {'che_do': cd}
    if cd == 'tat':
        return tom
    truoc = TN.hom_nay() - timedelta(days=NGAY_ANH)
    with app.state.nha_may_phien() as phien:
        anh = anh_qua_han(phien, truoc)
        tom['anh_tiep_nhan'] = {'truoc_ngay': truoc.isoformat(), 'ho_so': len(anh), 'trang': sum(d[3] for d in anh),
                                'ma': sorted({f'{d[1]}: {d[2] or "(chưa có mã)"}' for d in anh})}
        tom['tn_lich_su'] = phien.execute(select(func.count()).select_from(M.TnLichSu).where(_tn_lich_su_cu())).scalar()
        tom['nhat_ky'] = phien.execute(text('SELECT nhat_ky_xoa_qua_han(true)')).scalar()
    if cd == 'thu':
        return tom

    kho, xoa, so = app.state.kho_tep, [], {'ho_so': 0, 'trang': 0}
    with app.state.nha_may_phien() as phien:
        lich_su.dat(phien, nguon='tu_dong')
        for db_id in sorted({d[0] for d in anh}):
            t, x = TN.don_anh(phien, None, db_id, truoc)
            so, xoa = {k: so[k] + t[k] for k in so}, xoa + x
        phien.commit()
    tom['anh_tiep_nhan'].update(so)
    for sha in xoa:
        if kho is not None:
            kho.duong(sha).unlink(missing_ok=True)
            TN.xoa_lam_ro(kho, sha)
    tom['anh_tiep_nhan']['tep_xoa'] = len(xoa)
    with app.state.nha_may_phien() as phien:
        lich_su.dat(phien, nguon='tu_dong')
        tom['tn_lich_su'] = phien.execute(delete(M.TnLichSu).where(_tn_lich_su_cu())).rowcount
        tom['nhat_ky'] = phien.execute(text('SELECT nhat_ky_xoa_qua_han(false)')).scalar()
        if tom['anh_tiep_nhan']['ho_so'] or tom['tn_lich_su'] or tom['nhat_ky']:
            nhat_ky.ghi(phien, None, 'han_luu', 'csdl', sau={'anh_ho_so': tom['anh_tiep_nhan']['ho_so'],
                                                             'anh_trang': tom['anh_tiep_nhan']['trang'], 'tn_lich_su': tom['tn_lich_su'],
                                                             'nhat_ky': tom['nhat_ky']})
        phien.commit()
    return tom


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.han_luu',
                                description='Tự dọn theo hạn lưu trên máy chủ (ảnh Tiếp nhận 30 ngày, tn_lich_su 90 ngày, nhật ký 24 tháng); '
                                            'theo TRUNG_TAM_HAN_LUU (mặc định tắt), không đụng Drive')
    p.add_argument('--thu', action='store_true', help='chỉ liệt kê những gì quá hạn, không xóa gì (dù TRUNG_TAM_HAN_LUU đặt gì)')
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    from trung_tam.ung_dung import tao_ung_dung
    app = tao_ung_dung()
    try:
        tom = luot(app, a.thu)
    finally:
        app.state.engine.dispose()
    if tom['che_do'] == 'tat':
        tom['cau'] = 'Tự dọn theo hạn lưu đang tắt (TRUNG_TAM_HAN_LUU) — không làm gì; xem trước bằng --thu'
    print(json.dumps(tom, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
