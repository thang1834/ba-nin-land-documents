"""Tự dọn theo hạn lưu trên máy chủ trung tâm (BM-13 — người dùng chốt 29/11/2026: "ok, nhưng trên drive thì giữ alll nhé").

  python -m trung_tam.han_luu [--thu]

Một lượt rồi thoát (timer banin-han-luu, mỗi đêm 02:40 giờ Việt Nam — trung_tam/trien_khai/cai_van_hanh.sh). Ba luật, chỉ theo tuổi:
  1. ảnh trang Tiếp nhận của hồ sơ đã chuyển / đã hủy quá NGAY_ANH ngày — tính cả từ ngày nhận lẫn từ lúc chuyển / hủy (chuyen.luc,
     sua_luc) — như nút Dọn ảnh cũ (tiep_nhan.don_anh, không xét người gửi): bỏ ảnh từng trang trên máy chủ, giữ hồ sơ (mã, thôn, ngày,
     lần chuyển), PDF đã ghép và kết quả OCR. CHỈ khi Drive giữ bản gốc kho tệp và mọi ảnh của hồ sơ đã có dấu lên Drive (kho.dau);
     máy chủ không có Drive thì luật này không xóa gì (ghi lý do vào kết quả);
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

from sqlalchemy import DateTime, delete, func, or_, select, text

from trung_tam import lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

LOG = logging.getLogger(__name__)
NGAY_ANH = TN.NGAY_GIU_ANH             # 30 — cùng hạn với nút Dọn ảnh cũ
NGAY_TN_LICH_SU = 90
THANG_NHAT_KY = 24                     # = hạn viết cứng trong trigger nhat_ky_chi_them (migration 2c4f374671d6)


def anh_qua_han(phien, truoc, kho=None):
    """Hồ sơ Tiếp nhận đã chuyển / đã hủy quá hạn còn ảnh trang → [(địa bàn id, mã địa bàn, mã hồ sơ, số trang, id hồ sơ)]. Quá hạn = nhận
    trước `truoc` VÀ lần chuyển / hủy (chuyen.luc nếu có, và lần sửa cuối sua_luc) cũng cũ hơn NGAY_ANH ngày — phía an toàn: hồ sơ nhận
    lâu mà mới chuyển hôm qua chưa tới hạn. `kho` có Drive: chỉ hồ sơ mà MỌI ảnh trang đã có dấu đã lên Drive (kho.dau) — tệp chưa lên
    Drive (token chết…) là bản duy nhất, không xóa."""
    moc = func.now() - timedelta(days=NGAY_ANH)
    luc_chuyen = M.TnHoSo.chuyen['luc'].astext.cast(DateTime(timezone=True))
    cau = (select(M.TnHoSo.dia_ban_id, M.DiaBan.ma, M.TnHoSo.ma, func.count(M.TnTrang.id), M.TnHoSo.id, func.array_agg(M.Tep.sha256))
           .join(M.TnTrang, M.TnTrang.ho_so_id == M.TnHoSo.id).join(M.Tep, M.Tep.id == M.TnTrang.tep_id)
           .join(M.DiaBan, M.DiaBan.id == M.TnHoSo.dia_ban_id)
           .where(M.TnHoSo.ngay < truoc, M.TnHoSo.trang_thai.in_(TN.XONG), M.TnHoSo.sua_luc < moc,
                  or_(luc_chuyen.is_(None), luc_chuyen < moc))
           .group_by(M.TnHoSo.dia_ban_id, M.DiaBan.ma, M.TnHoSo.id, M.TnHoSo.ma).order_by(M.TnHoSo.dia_ban_id, M.TnHoSo.id))
    out = []
    for db_id, db_ma, ma, n, id_, shas in phien.execute(cau):
        if kho is not None and not all(kho.dau(s).is_file() for s in shas):
            continue
        out.append((db_id, db_ma, ma, n, id_))
    return out


def co_drive(kho):
    """Luật ảnh chỉ chạy khi Drive giữ bản gốc kho tệp (TRUNG_TAM_KHO_DRIVE_TOKEN): không có Drive thì ảnh trên đĩa là bản duy nhất."""
    return kho is not None and kho.drive is not None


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
    kho = app.state.kho_tep
    with app.state.nha_may_phien() as phien:
        anh = anh_qua_han(phien, truoc, kho) if co_drive(kho) else []
        tom['anh_tiep_nhan'] = {'truoc_ngay': truoc.isoformat(), 'ho_so': len(anh), 'trang': sum(d[3] for d in anh),
                                'ma': sorted({f'{d[1]}: {d[2] or "(chưa có mã)"}' for d in anh})}
        if not co_drive(kho):
            tom['anh_tiep_nhan']['bo_qua'] = 'máy chủ không có Drive giữ bản gốc kho tệp — ảnh trên đĩa là bản duy nhất, không xóa'
        tom['tn_lich_su'] = phien.execute(select(func.count()).select_from(M.TnLichSu).where(_tn_lich_su_cu())).scalar()
        tom['nhat_ky'] = phien.execute(text('SELECT nhat_ky_xoa_qua_han(true)')).scalar()
    if cd == 'thu':
        return tom

    xoa, so = [], {'ho_so': 0, 'trang': 0}
    with app.state.nha_may_phien() as phien:
        lich_su.dat(phien, nguon='tu_dong')
        for db_id in sorted({d[0] for d in anh}):
            t, x = TN.don_anh(phien, None, db_id, truoc, ids={d[4] for d in anh if d[0] == db_id})
            so, xoa = {k: so[k] + t[k] for k in so}, xoa + x
        phien.commit()
    tom['anh_tiep_nhan'].update(so)
    for sha in xoa:                                      # chỉ tệp đã có dấu lên Drive (anh_qua_han) — bản trên Drive còn nguyên; dưới khóa
        TN.xoa_tep_neu_bo(app.state.nha_may_phien, kho, sha)    # theo sha256: ảnh cùng nội dung vừa gửi lại thì giữ
    tom['anh_tiep_nhan']['tep_xoa'] = len(xoa)
    with app.state.nha_may_phien() as phien:
        lich_su.dat(phien, nguon='tu_dong')
        tom['tn_lich_su'] = phien.execute(delete(M.TnLichSu).where(_tn_lich_su_cu())).rowcount
        tom['nhat_ky'] = phien.execute(text('SELECT nhat_ky_xoa_qua_han(false)')).scalar()
        if tom['anh_tiep_nhan']['ho_so'] or tom['tn_lich_su'] or tom['nhat_ky']:
            nhat_ky.ghi(phien, None, 'han_luu', 'csdl', sau={'anh_ho_so': tom['anh_tiep_nhan']['ho_so'],
                                                             'anh_trang': tom['anh_tiep_nhan']['trang'], 'tn_lich_su': tom['tn_lich_su'],
                                                             'nhat_ky': tom['nhat_ky'], 'ma': tom['anh_tiep_nhan']['ma']})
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
