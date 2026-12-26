"""Dọn ảnh của vùng chờ tiếp nhận (13/11/2026, kế hoạch giai đoạn 2 mục 15): ngày cũ hơn NGAY_GIU ngày mà mọi hồ sơ đã chuyển vào thư
mục quét (hoặc đã hủy) → trang Tiếp nhận nhắc, nút Dọn ảnh đã chuyển dời ẢNH của từng hồ sơ (GCN / GT .jpg, _thu_nho/, _xoa/) sang
tiep_nhan/_thung_rac/<ngày>/<id>/. Không xóa byte nào (quy ước dự án); ho_so.json ở lại chỗ cũ nên thư mục ngày vẫn là sổ thu hồ sơ
(trang Tiếp nhận, báo cáo đếm như cũ). Ảnh đã dọn vẫn xem được trên trang Tiếp nhận (duong_dan_anh tìm cả ở _thung_rac); Thu hồi hồ sơ
đã chuyển (KhoTam.thu_hoi) gọi tra_anh đưa ảnh về để chuyển lại được.

Chỉ đụng hồ sơ ĐÃ CHUYỂN / ĐÃ HỦY — máy chủ tiếp nhận không ghi gì vào thư mục của chúng (điện thoại không mở lại được hồ sơ đã chuyển,
Thu hồi đi qua khóa chuyển của trang Tiếp nhận) nên trang dọn thẳng, không qua máy chủ."""

import os
from datetime import date, datetime, timedelta, timezone

from may_chu import kho_tam as KT

THU_MUC_THUNG_RAC = '_thung_rac'
NGAY_GIU = 7
XONG = (KT.DA_CHUYEN, KT.HUY)


def thu_muc_rac(kho, ho_so_id):
    return kho.goc / THU_MUC_THUNG_RAC / kho.ngay_cua(ho_so_id) / str(ho_so_id)


def _con_anh(d):
    """Thư mục hồ sơ còn gì ngoài ho_so.json (ảnh, _thu_nho, _xoa)."""
    try:
        return any(p.name != KT.TEP_HO_SO and not p.name.startswith('.') for p in d.iterdir())
    except OSError:
        return False


def ngay_don_duoc(kho, hom_nay=None, liet_ke=None):
    """[{'ngay', 'so_ho_so'}] — ngày cũ hơn NGAY_GIU ngày, có hồ sơ, mọi hồ sơ đã chuyển / đã hủy, còn ít nhất một hồ sơ chưa dọn ảnh.
    Cũ trước. liet_ke(ngày) thay kho.liet_ke_ngay (trang Tiếp nhận truyền bản có nhớ đệm — hàm này chạy ở mỗi lượt hỏi 5 giây)."""
    moc = (hom_nay or datetime.now(timezone(timedelta(hours=7))).date()) - timedelta(days=NGAY_GIU)
    out = []
    for ngay in sorted(kho.cac_ngay()):
        try:
            if date.fromisoformat(ngay) > moc:
                continue
        except ValueError:
            continue
        ds = (liet_ke or kho.liet_ke_ngay)(ngay)
        if not ds or any(h.get('trang_thai') not in XONG for h in ds):
            continue
        con = [h for h in ds if _con_anh(kho.thu_muc(h['id']))]
        if con:
            out.append({'ngay': ngay, 'so_ho_so': len(con)})
    return out


def don_ngay(kho, ngay):
    """Dời ảnh của mọi hồ sơ đã chuyển / đã hủy của một ngày vào _thung_rac/<ngày>/<id>/ → {'so_ho_so', 'so_tep'}. Hồ sơ chưa xong
    (vừa thu hồi, ngày chưa đủ điều kiện) để nguyên; tên đã có ở thùng rác thì thêm hậu tố, không đè."""
    so_hs = so_tep = 0
    with kho._khoa:
        for h in kho.liet_ke_ngay(ngay):
            try:
                h = kho.doc(h['id'])                       # đọc lại trong khóa: trạng thái lúc dời mới là trạng thái quyết định
            except KT.KhongCo:
                continue
            if h.get('trang_thai') not in XONG:
                continue
            d, rac = kho.thu_muc(h['id']), thu_muc_rac(kho, h['id'])
            dem = 0
            for p in list(d.iterdir()):
                if p.name == KT.TEP_HO_SO or p.name.startswith('.'):
                    continue
                rac.mkdir(parents=True, exist_ok=True)
                dich, n = rac / p.name, 1
                while dich.exists():
                    dich, n = rac / f'{p.stem}_{n}{p.suffix}', n + 1
                os.replace(p, dich)
                dem += 1
            so_hs += bool(dem)
            so_tep += dem
    return {'so_ho_so': so_hs, 'so_tep': so_tep}


def tra_anh(kho, ho_so_id):
    """Đưa ảnh đã dọn của một hồ sơ về thư mục của nó (Thu hồi). Tên đã có ở chỗ cũ thì giữ bản ở thùng rác. → số mục đã trả."""
    rac = thu_muc_rac(kho, ho_so_id)
    if not rac.is_dir():
        return 0
    d, dem = kho.thu_muc(ho_so_id), 0
    for p in list(rac.iterdir()):
        if not (d / p.name).exists():
            os.replace(p, d / p.name)
            dem += 1
    try:
        rac.rmdir()
    except OSError:
        pass
    return dem


def tim_anh(kho, ho_so, trang, nho=False):
    """Đường dẫn ảnh (nho: ảnh nhỏ) của trang ở thư mục hồ sơ, không có thì ở _thung_rac — None khi cả hai đều không có."""
    for goc in (kho.thu_muc(ho_so['id']), thu_muc_rac(kho, ho_so['id'])):
        p = goc / KT.THU_MUC_THU_NHO / trang['tep'] if nho else goc / trang['tep']
        if p.is_file():
            return p
    return None
