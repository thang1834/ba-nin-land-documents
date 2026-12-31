"""Tự dọn theo hạn lưu trên máy chủ trung tâm (BM-13 — người dùng chốt 29/11/2026: "ok, nhưng trên drive thì giữ alll nhé").

  python -m trung_tam.han_luu [--thu]

Một lượt rồi thoát (timer banin-han-luu, mỗi đêm 02:40 giờ Việt Nam — trung_tam/trien_khai/cai_van_hanh.sh). Ba luật, chỉ theo tuổi:
  1. ảnh trang Tiếp nhận của hồ sơ đã chuyển / đã hủy quá IMAGE_DAYS ngày — tính cả từ ngày nhận lẫn từ lúc chuyển / hủy (chuyen.luc,
     sua_luc) — như nút Dọn ảnh cũ (tiep_nhan.don_anh, không xét người gửi): bỏ ảnh từng trang trên máy chủ, giữ hồ sơ (mã, thôn, ngày,
     lần chuyển), PDF đã ghép và kết quả OCR. CHỈ khi Drive giữ bản gốc kho tệp và mọi ảnh của hồ sơ đã có dấu lên Drive (store.dau);
     máy chủ không có Drive thì luật này không xóa gì (ghi lý do vào kết quả);
  2. dòng tn_lich_su (Lịch sử thao tác / Hoàn tác của trang Tiếp nhận) cũ hơn TN_HISTORY_DAYS ngày — kể cả dòng mồ côi (hồ sơ không còn);
  3. dòng nhat_ky (kể cả lượt xem giấy tờ) cũ hơn LOG_MONTHS tháng — qua hàm CSDL nhat_ky_xoa_qua_han (migration 2c4f374671d6), đường
     xóa duy nhất mà trigger chỉ-thêm của bảng chấp nhận, và chỉ cho dòng quá hạn.

Chế độ theo biến TRUNG_TAM_HAN_LUU (trung_tam/cau_hinh.py — kiểm lúc khởi động): `tat` (mặc định) không làm gì; `thu` chỉ liệt kê; `bat`
xóa thật. `--thu`: chỉ liệt kê dù biến đặt gì (xem trước khi bật). KHÔNG gọi Drive: bản trên Drive (kho tệp, sao lưu) giữ tất cả — xóa tệp
ở đây chỉ bỏ bản trên đĩa máy chủ. In một dòng JSON tóm tắt (số dòng, mã hồ sơ — không họ tên, không số giấy); lượt có xóa thì ghi một
dòng nhat_ky `han_luu` (chỉ số đếm). Bản Rust: `banin-may-chu han-luu [--thu]` (viec_nen/han_luu.rs, 24/12/2026) cùng chế độ / tóm tắt / thay đổi; timer vẫn chạy bản Python, chưa nối lịch sang Rust. Cách bật / chạy thử: docs/quan-tri-may-chu.md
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
IMAGE_DAYS = TN.IMAGE_KEEP_DAYS             # 30 — cùng hạn với nút Dọn ảnh cũ
TN_HISTORY_DAYS = 90
LOG_MONTHS = 24                     # = hạn viết cứng trong trigger nhat_ky_chi_them (migration 2c4f374671d6)


def _expired_images(session, before, store=None):
    """Hồ sơ Tiếp nhận đã chuyển / đã hủy quá hạn còn ảnh trang → [(địa bàn id, mã địa bàn, mã hồ sơ, số trang, id hồ sơ)]. Quá hạn = nhận
    trước `before` VÀ lần chuyển / hủy (chuyen.luc nếu có, và lần sửa cuối sua_luc) cũng cũ hơn IMAGE_DAYS ngày — phía an toàn: hồ sơ nhận
    lâu mà mới chuyển hôm qua chưa tới hạn. `store` có Drive: chỉ hồ sơ mà MỌI ảnh trang đã có dấu đã lên Drive (store.dau) — tệp chưa lên
    Drive (token chết…) là bản duy nhất, không xóa."""
    cutoff = func.now() - timedelta(days=IMAGE_DAYS)
    moved_at = M.IntakeDossier.chuyen['luc'].astext.cast(DateTime(timezone=True))
    query = (select(M.IntakeDossier.dia_ban_id, M.Locality.ma, M.IntakeDossier.ma, func.count(M.IntakePage.id), M.IntakeDossier.id, func.array_agg(M.FileRecord.sha256))
           .join(M.IntakePage, M.IntakePage.ho_so_id == M.IntakeDossier.id).join(M.FileRecord, M.FileRecord.id == M.IntakePage.tep_id)
           .join(M.Locality, M.Locality.id == M.IntakeDossier.dia_ban_id)
           .where(M.IntakeDossier.ngay < before, M.IntakeDossier.trang_thai.in_(TN.DONE), M.IntakeDossier.sua_luc < cutoff,
                  or_(moved_at.is_(None), moved_at < cutoff))
           .group_by(M.IntakeDossier.dia_ban_id, M.Locality.ma, M.IntakeDossier.id, M.IntakeDossier.ma).order_by(M.IntakeDossier.dia_ban_id, M.IntakeDossier.id))
    rows = []
    for locality_id, locality_code, record_code, page_count, record_id, hashes in session.execute(query):
        if store is not None and not all(store.stamp_path(sha).is_file() for sha in hashes):
            continue
        rows.append((locality_id, locality_code, record_code, page_count, record_id))
    return rows


def has_drive(store):
    """Luật ảnh chỉ chạy khi Drive giữ bản gốc kho tệp (TRUNG_TAM_KHO_DRIVE_TOKEN): không có Drive thì ảnh trên đĩa là bản duy nhất."""
    return store is not None and store.drive is not None


def _old_tn_history():
    return M.IntakeHistory.luc < func.now() - timedelta(days=TN_HISTORY_DAYS)


def mode(config, thu=False):
    """'tat' | 'thu' | 'bat'. Giá trị lạ của biến (config đã báo ĐÁNG NGỜ lúc khởi động) tính như 'tat'."""
    if thu:
        return 'thu'
    return config.retention if config.retention in ('thu', 'bat') else 'tat'


def run_pass(app, thu=False):
    """Một lượt theo chế độ → tóm tắt (dict). Chế độ 'bat': mỗi luật một giao dịch; tệp ảnh bỏ khỏi đĩa SAU khi giao dịch ghi xong."""
    mode_value = mode(app.state.config, thu)
    summary = {'che_do': mode_value}
    if mode_value == 'tat':
        return summary
    before = TN.today() - timedelta(days=IMAGE_DAYS)
    store = app.state.file_store
    with app.state.session_factory() as session:
        images = _expired_images(session, before, store) if has_drive(store) else []
        summary['anh_tiep_nhan'] = {'truoc_ngay': before.isoformat(), 'ho_so': len(images), 'trang': sum(row[3] for row in images),
                                'ma': sorted({f'{row[1]}: {row[2] or "(chưa có mã)"}' for row in images})}
        if not has_drive(store):
            summary['anh_tiep_nhan']['bo_qua'] = 'máy chủ không có Drive giữ bản gốc kho tệp — ảnh trên đĩa là bản duy nhất, không xóa'
        summary['tn_lich_su'] = session.execute(select(func.count()).select_from(M.IntakeHistory).where(_old_tn_history())).scalar()
        summary['nhat_ky'] = session.execute(text('SELECT nhat_ky_xoa_qua_han(true)')).scalar()
    if mode_value == 'thu':
        return summary

    to_delete, counts = [], {'ho_so': 0, 'trang': 0}
    with app.state.session_factory() as session:
        lich_su.set(session, source='tu_dong')
        for locality_id in sorted({row[0] for row in images}):
            cleaned, removed_hashes = TN.clean_image(session, None, locality_id, before, ids={row[4] for row in images if row[0] == locality_id})
            counts, to_delete = {k: counts[k] + cleaned[k] for k in counts}, to_delete + removed_hashes
        session.commit()
    summary['anh_tiep_nhan'].update(counts)
    # chỉ tệp đã có dấu lên Drive (_expired_images) — bản trên Drive còn nguyên; dưới khóa theo sha256: ảnh cùng nội dung vừa gửi lại thì
    # giữ, không đếm vào tep_xoa
    summary['anh_tiep_nhan']['tep_xoa'] = sum(TN.delete_file_if_removed(app.state.session_factory, store, sha) for sha in to_delete)
    with app.state.session_factory() as session:
        lich_su.set(session, source='tu_dong')
        summary['tn_lich_su'] = session.execute(delete(M.IntakeHistory).where(_old_tn_history())).rowcount
        summary['nhat_ky'] = session.execute(text('SELECT nhat_ky_xoa_qua_han(false)')).scalar()
        if summary['anh_tiep_nhan']['ho_so'] or summary['tn_lich_su'] or summary['nhat_ky']:
            nhat_ky.write(session, None, 'han_luu', 'csdl', after={'anh_ho_so': summary['anh_tiep_nhan']['ho_so'],
                                                             'anh_trang': summary['anh_tiep_nhan']['trang'], 'tn_lich_su': summary['tn_lich_su'],
                                                             'nhat_ky': summary['nhat_ky'], 'ma': summary['anh_tiep_nhan']['ma']})
        session.commit()
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m trung_tam.han_luu',
                                description='Tự dọn theo hạn lưu trên máy chủ (ảnh Tiếp nhận 30 ngày, tn_lich_su 90 ngày, nhật ký 24 tháng); '
                                            'theo TRUNG_TAM_HAN_LUU (mặc định tắt), không đụng Drive')
    parser.add_argument('--thu', action='store_true', help='chỉ liệt kê những gì quá hạn, không xóa gì (dù TRUNG_TAM_HAN_LUU đặt gì)')
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    from trung_tam.ung_dung import create_app
    app = create_app()
    try:
        summary = run_pass(app, args.thu)
    finally:
        app.state.engine.dispose()
    if summary['che_do'] == 'tat':
        summary['cau'] = 'Tự dọn theo hạn lưu đang tắt (TRUNG_TAM_HAN_LUU) — không làm gì; xem trước bằng --thu'
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
