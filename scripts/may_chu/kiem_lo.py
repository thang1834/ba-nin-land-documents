"""Kiểm hồ sơ trước khi chuyển (13/11/2026, kế hoạch giai đoạn 2 mục 6 — như BatchValidator / BatchExporter.check của Bá Nin Quét
Scanner): hàm thuần trên danh sách ho_so.json của MỘT ngày, không đọc đĩa — trang Tiếp nhận gọi ở mỗi lượt hỏi 5 giây.

Ba mức cho mỗi hồ sơ đã Hoàn tất chưa chuyển (chờ chuyển / trùng mã / lỗi chuyển):
- LOI — không chuyển, kể cả khi tích ô: chưa có trang GCN; trùng mã với hồ sơ khác trong ngày (chờ chuyển hoặc đã chuyển); lần chuyển
  trước báo trùng / lỗi (sửa mã hoặc đổi thôn thì hồ sơ về chờ chuyển).
- KIEM — mã chưa chắc / chưa có mã (can_kiem: mã CHUARO_…, máy đọc chưa chắc).
- CANH_BAO — mã không đúng dạng số phát hành GCN (2 chữ cái + 6 hoặc 8 chữ số; mẫu cũ có thể khác nên chỉ nhắc), GCN khác 2 trang, chưa
  có GT, GT lẻ mặt, ảnh ít điểm ảnh / mờ / tối (anh.cham_anh lúc nhận trang).
KIEM chỉ chuyển khi người dùng tích "Chuyển cả hồ sơ chưa kiểm mã" (như trước). CANH_BAO chỉ hiện (dấu ⚠ ở danh sách, câu ở khung chi
tiết), KHÔNG giữ hồ sơ lại: lời nhắc chất lượng ảnh đã chốt là không chặn chuyển (anh.cham_anh, 13/11/2026), thiếu GT / số trang lạ trước
đây cũng chỉ tô cam — kế hoạch ban đầu (gộp cảnh báo vào ô tích) đổi lại cho khớp."""

import config
from may_chu import goi_y_ma
from may_chu import kho_tam as KT

LOI, KIEM, CANH_BAO = 'loi', 'kiem', 'canh_bao'
THU_TU = {LOI: 0, KIEM: 1, CANH_BAO: 2}


def _co_ma_that(h):
    ma = h.get('ma') or ''
    return bool(ma) and not ma.startswith(KT.CHUA_RO)


def dung_dang(ma):
    """Mã đúng dạng số phát hành GCN (cả chuỗi, bỏ khoảng trắng thừa, không phân biệt hoa thường)."""
    m = goi_y_ma.MA_GCN_RE.fullmatch(' '.join(str(ma or '').upper().split()))
    return bool(m)


def kiem_ho_so(h, trung=None):
    """[(mức, câu)] của một hồ sơ, lỗi trước; rỗng = đạt. trung: câu khi mã trùng hồ sơ khác trong ngày (kiem_lo tính)."""
    ra = []
    tt = h.get('trang_thai')
    so = {l: sorted((t for t in h.get('trang', []) if t['loai'] == l), key=lambda t: t['stt']) for l in KT.LOAI}
    if not so['GCN']:
        ra.append((LOI, 'Chưa có trang GCN'))
    if trung:
        ra.append((LOI, trung))
    if tt in (KT.TRUNG, KT.LOI_CHUYEN):
        ly = str((h.get('chuyen') or {}).get('ly_do') or '').rstrip('.')
        ra.append((LOI, f'{KT.TEN_TRANG_THAI[tt]}{": " + ly if ly else ""} — sửa mã hoặc thôn rồi chuyển lại'))
    if h.get('can_kiem') and not (trung and h.get('ly_do_kiem') == 'trung_ngay'):    # lỗi trùng đã nói rõ hơn — không nhắc hai lần
        ly = goi_y_ma.TEN_LY_DO.get(h.get('ly_do_kiem') or '', '')
        ra.append((KIEM, ly or ('Mã máy đọc chưa chắc' if _co_ma_that(h) else 'Chưa có mã — gõ mã từ ảnh bìa')))
    if _co_ma_that(h) and not dung_dang(h['ma']):
        ra.append((CANH_BAO, 'Mã không đúng dạng số phát hành GCN (2 chữ cái + 6 hoặc 8 chữ số)'))
    if so['GCN'] and len(so['GCN']) != 2:
        ra.append((CANH_BAO, f'GCN có {len(so["GCN"])} trang (thường 2: mặt ngoài và mặt trong)'))
    if not so['GT']:
        ra.append((CANH_BAO, 'Chưa có GT'))
    elif len(so['GT']) % 2:
        ra.append((CANH_BAO, f'GT có {len(so["GT"])} trang (thường chẵn: hai mặt mỗi thẻ)'))
    for l in KT.LOAI:
        for t in so[l]:
            if t.get('canh_bao'):
                ra.append((CANH_BAO, f'{l} {t["stt"]}: {", ".join(t["canh_bao"])}'))
    return sorted(ra, key=lambda x: THU_TU[x[0]])


def kiem_lo(ds):
    """ds = ho_so.json của một ngày → {id: [(mức, câu)]} cho mọi hồ sơ đã Hoàn tất chưa chuyển (KT.CHO). Trùng mã: hồ sơ khác cùng
    ngày cùng mã (config.khoa_ma_ho_so), đang chờ chuyển hoặc đã chuyển, chưa hủy."""
    theo_ma = {}
    for h in ds:
        if _co_ma_that(h) and h.get('trang_thai') in (*KT.CHO, KT.DA_CHUYEN):
            theo_ma.setdefault(config.khoa_ma_ho_so(h['ma']), []).append(h)
    out = {}
    for h in ds:
        if h.get('trang_thai') not in KT.CHO:
            continue
        trung = ''
        if _co_ma_that(h):
            khac = [x for x in theo_ma.get(config.khoa_ma_ho_so(h['ma']), []) if x['id'] != h['id']]
            if khac:
                x = khac[0]
                trung = (f'Trùng mã với hồ sơ chụp lúc {str(x.get("tao_luc", ""))[11:16]} ({x.get("thon", "")}, '
                         f'{KT.TEN_TRANG_THAI.get(x.get("trang_thai"), "")}) — kiểm lại mã hoặc xóa hồ sơ chụp trùng')
        out[h['id']] = kiem_ho_so(h, trung)
    return out


def muc(loi_ds):
    """Mức nặng nhất của danh sách [(mức, câu)] — '' khi đạt."""
    return min((m for m, _ in loi_ds), key=THU_TU.get, default='')


def chuyen_duoc(loi_ds, ca_chua_kiem):
    """Hồ sơ có được chuyển không: không có lỗi; cần kiểm mã chỉ khi ca_chua_kiem; cảnh báo không giữ lại."""
    m = muc(loi_ds)
    return m != LOI and (ca_chua_kiem or m != KIEM)


def tong(kq):
    """{id: [...]} → {'dat', 'canh_bao', 'kiem', 'loi'} theo mức nặng nhất của từng hồ sơ."""
    out = {'dat': 0, KIEM: 0, CANH_BAO: 0, LOI: 0}
    for v in kq.values():
        out[muc(v) or 'dat'] += 1
    return out
