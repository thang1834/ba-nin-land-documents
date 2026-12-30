"""Dọn ảnh của vùng chờ tiếp nhận (13/11/2026, kế hoạch giai đoạn 2 mục 15): ngày cũ hơn NGAY_GIU ngày mà mọi hồ sơ đã chuyển vào thư
mục quét (hoặc đã hủy) → trang Tiếp nhận nhắc, nút Dọn ảnh đã chuyển dời ẢNH của từng hồ sơ (GCN / GT .jpg, _thu_nho/, _xoa/) sang
tiep_nhan/_thung_rac/<ngày>/<id>/. Không xóa byte nào (quy ước dự án); ho_so.json ở lại chỗ cũ nên thư mục ngày vẫn là sổ thu hồ sơ
(trang Tiếp nhận, báo cáo đếm như cũ). Ảnh đã dọn vẫn xem được trên trang Tiếp nhận (duong_dan_anh tìm cả ở _thung_rac); Thu hồi hồ sơ
đã chuyển (KhoTam.thu_hoi) gọi tra_anh đưa ảnh về để chuyển lại được.

Chỉ đụng hồ sơ ĐÃ CHUYỂN / ĐÃ HỦY — máy chủ tiếp nhận không ghi gì vào thư mục của chúng (điện thoại không mở lại được hồ sơ đã chuyển,
Thu hồi đi qua khóa chuyển của trang Tiếp nhận) nên trang dọn thẳng, không qua máy chủ."""

import os
from datetime import date, datetime, timedelta, timezone

from may_chu import kho_tam as TEMP_STORE

THU_MUC_THUNG_RAC = '_thung_rac'
NGAY_GIU = 7
XONG = (TEMP_STORE.DA_CHUYEN, TEMP_STORE.HUY)


def thu_muc_rac(kho, ho_so_id):
    return kho.root / THU_MUC_THUNG_RAC / kho.ngay_cua(ho_so_id) / str(ho_so_id)


def _has_images(record_dir):
    """Thư mục hồ sơ còn gì ngoài ho_so.json (ảnh, _thu_nho, _xoa)."""
    try:
        return any(entry.name != TEMP_STORE.TEP_HO_SO and not entry.name.startswith('.') for entry in record_dir.iterdir())
    except OSError:
        return False


def ngay_don_duoc(kho, hom_nay=None, liet_ke=None):
    """[{'ngay', 'so_ho_so'}] — ngày cũ hơn NGAY_GIU ngày, có hồ sơ, mọi hồ sơ đã chuyển / đã hủy, còn ít nhất một hồ sơ chưa dọn ảnh.
    Cũ trước. liet_ke(ngày) thay kho.liet_ke_ngay (trang Tiếp nhận truyền bản có nhớ đệm — hàm này chạy ở mỗi lượt hỏi 5 giây)."""
    cutoff = (hom_nay or datetime.now(timezone(timedelta(hours=7))).date()) - timedelta(days=NGAY_GIU)
    result = []
    for ngay in sorted(kho.cac_ngay()):
        try:
            if date.fromisoformat(ngay) > cutoff:
                continue
        except ValueError:
            continue
        records = (liet_ke or kho.liet_ke_ngay)(ngay)
        if not records or any(record.get('trang_thai') not in XONG for record in records):
            continue
        remaining = [record for record in records if _has_images(kho.thu_muc(record['id']))]
        if remaining:
            result.append({'ngay': ngay, 'so_ho_so': len(remaining)})
    return result


def don_ngay(kho, ngay):
    """Dời ảnh của mọi hồ sơ đã chuyển / đã hủy của một ngày vào _thung_rac/<ngày>/<id>/ → {'so_ho_so', 'so_tep'}. Hồ sơ chưa xong
    (vừa thu hồi, ngày chưa đủ điều kiện) để nguyên; tên đã có ở thùng rác thì thêm hậu tố, không đè."""
    record_count = file_count = 0
    with kho._khoa:
        for record in kho.liet_ke_ngay(ngay):
            try:
                record = kho.doc(record['id'])                       # đọc lại trong khóa: trạng thái lúc dời mới là trạng thái quyết định
            except TEMP_STORE.KhongCo:
                continue
            if record.get('trang_thai') not in XONG:
                continue
            record_dir, trash_dir = kho.thu_muc(record['id']), thu_muc_rac(kho, record['id'])
            moved = 0
            for entry in list(record_dir.iterdir()):
                if entry.name == TEMP_STORE.TEP_HO_SO or entry.name.startswith('.'):
                    continue
                trash_dir.mkdir(parents=True, exist_ok=True)
                destination, suffix_number = trash_dir / entry.name, 1
                while destination.exists():
                    destination, suffix_number = trash_dir / f'{entry.stem}_{suffix_number}{entry.suffix}', suffix_number + 1
                os.replace(entry, destination)
                moved += 1
            record_count += bool(moved)
            file_count += moved
    return {'so_ho_so': record_count, 'so_tep': file_count}


def tra_anh(kho, ho_so_id):
    """Đưa ảnh đã dọn của một hồ sơ về thư mục của nó (Thu hồi). Tên đã có ở chỗ cũ thì giữ bản ở thùng rác. → số mục đã trả."""
    trash_dir = thu_muc_rac(kho, ho_so_id)
    if not trash_dir.is_dir():
        return 0
    record_dir, moved = kho.thu_muc(ho_so_id), 0
    for entry in list(trash_dir.iterdir()):
        if not (record_dir / entry.name).exists():
            os.replace(entry, record_dir / entry.name)
            moved += 1
    try:
        trash_dir.rmdir()
    except OSError:
        pass
    return moved


def tim_anh(kho, ho_so, trang, nho=False):
    """Đường dẫn ảnh (nho: ảnh nhỏ) của trang ở thư mục hồ sơ, không có thì ở _thung_rac — None khi cả hai đều không có."""
    for root in (kho.thu_muc(ho_so['id']), thu_muc_rac(kho, ho_so['id'])):
        entry = root / TEMP_STORE.THU_MUC_THU_NHO / trang['tep'] if nho else root / trang['tep']
        if entry.is_file():
            return entry
    return None
