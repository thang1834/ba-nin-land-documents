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
from may_chu import goi_y_ma as CODE_SUGGESTION
from may_chu import kho_tam as TEMP_STORE

LOI, KIEM, CANH_BAO = 'loi', 'kiem', 'canh_bao'
THU_TU = {LOI: 0, KIEM: 1, CANH_BAO: 2}


def _has_real_code(h):
    ma = h.get('ma') or ''
    return bool(ma) and not ma.startswith(TEMP_STORE.CHUA_RO)


def dung_dang(ma):
    """Mã đúng dạng số phát hành GCN (cả chuỗi, bỏ khoảng trắng thừa, không phân biệt hoa thường)."""
    m = CODE_SUGGESTION.MA_GCN_RE.fullmatch(' '.join(str(ma or '').upper().split()))
    return bool(m)


def kiem_ho_so(h, trung=None):
    """[(mức, câu)] của một hồ sơ, lỗi trước; rỗng = đạt. trung: câu khi mã trùng hồ sơ khác trong ngày (kiem_lo tính)."""
    issues = []
    status = h.get('trang_thai')
    pages_by_kind = {kind: sorted((t for t in h.get('trang', []) if t['loai'] == kind), key=lambda t: t['stt']) for kind in TEMP_STORE.LOAI}
    if not pages_by_kind['GCN']:
        issues.append((LOI, 'Chưa có trang GCN'))
    if trung:
        issues.append((LOI, trung))
    if status in (TEMP_STORE.TRUNG, TEMP_STORE.LOI_CHUYEN):
        reason_text = str((h.get('chuyen') or {}).get('ly_do') or '').rstrip('.')
        issues.append((LOI, f'{TEMP_STORE.TEN_TRANG_THAI[status]}{": " + reason_text if reason_text else ""} — sửa mã hoặc thôn rồi chuyển lại'))
    if h.get('can_kiem') and not (trung and h.get('ly_do_kiem') == 'trung_ngay'):    # lỗi trùng đã nói rõ hơn — không nhắc hai lần
        reason_text = CODE_SUGGESTION.TEN_LY_DO.get(h.get('ly_do_kiem') or '', '')
        issues.append((KIEM, reason_text or ('Mã máy đọc chưa chắc' if _has_real_code(h) else 'Chưa có mã — gõ mã từ ảnh bìa')))
    if _has_real_code(h) and not dung_dang(h['ma']):
        issues.append((CANH_BAO, 'Mã không đúng dạng số phát hành GCN (2 chữ cái + 6 hoặc 8 chữ số)'))
    if pages_by_kind['GCN'] and len(pages_by_kind['GCN']) != 2:
        issues.append((CANH_BAO, f'GCN có {len(pages_by_kind["GCN"])} trang (thường 2: mặt ngoài và mặt trong)'))
    if not pages_by_kind['GT']:
        issues.append((CANH_BAO, 'Chưa có GT'))
    elif len(pages_by_kind['GT']) % 2:
        issues.append((CANH_BAO, f'GT có {len(pages_by_kind["GT"])} trang (thường chẵn: hai mặt mỗi thẻ)'))
    for kind in TEMP_STORE.LOAI:
        for t in pages_by_kind[kind]:
            if t.get('canh_bao'):
                issues.append((CANH_BAO, f'{kind} {t["stt"]}: {", ".join(t["canh_bao"])}'))
    return sorted(issues, key=lambda other: THU_TU[other[0]])


def kiem_lo(ds):
    """ds = ho_so.json của một ngày → {id: [(mức, câu)]} cho mọi hồ sơ đã Hoàn tất chưa chuyển (KT.CHO). Trùng mã: hồ sơ khác cùng
    ngày cùng mã (config.khoa_ma_ho_so), đang chờ chuyển hoặc đã chuyển, chưa hủy."""
    by_code = {}
    for h in ds:
        if _has_real_code(h) and h.get('trang_thai') in (*TEMP_STORE.CHO, TEMP_STORE.DA_CHUYEN):
            by_code.setdefault(config.khoa_ma_ho_so(h['ma']), []).append(h)
    result = {}
    for h in ds:
        if h.get('trang_thai') not in TEMP_STORE.CHO:
            continue
        trung = ''
        if _has_real_code(h):
            others = [other for other in by_code.get(config.khoa_ma_ho_so(h['ma']), []) if other['id'] != h['id']]
            if others:
                other = others[0]
                trung = (f'Trùng mã với hồ sơ chụp lúc {str(other.get("tao_luc", ""))[11:16]} ({other.get("thon", "")}, '
                         f'{TEMP_STORE.TEN_TRANG_THAI.get(other.get("trang_thai"), "")}) — kiểm lại mã hoặc xóa hồ sơ chụp trùng')
        result[h['id']] = kiem_ho_so(h, trung)
    return result


def muc(loi_ds):
    """Mức nặng nhất của danh sách [(mức, câu)] — '' khi đạt."""
    return min((m for m, _ in loi_ds), key=THU_TU.get, default='')


def chuyen_duoc(loi_ds, ca_chua_kiem):
    """Hồ sơ có được chuyển không: không có lỗi; cần kiểm mã chỉ khi ca_chua_kiem; cảnh báo không giữ lại."""
    m = muc(loi_ds)
    return m != LOI and (ca_chua_kiem or m != KIEM)


def tong(kq):
    """{id: [...]} → {'dat', 'canh_bao', 'kiem', 'loi'} theo mức nặng nhất của từng hồ sơ."""
    result = {'dat': 0, KIEM: 0, CANH_BAO: 0, LOI: 0}
    for issues in kq.values():
        result[muc(issues) or 'dat'] += 1
    return result
