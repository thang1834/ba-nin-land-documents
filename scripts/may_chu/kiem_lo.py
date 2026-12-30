"""Kiểm hồ sơ trước khi chuyển (13/11/2026, kế hoạch giai đoạn 2 mục 6 — như BatchValidator / BatchExporter.check của Bá Nin Quét
Scanner): hàm thuần trên danh sách ho_so.json của MỘT ngày, không đọc đĩa — trang Tiếp nhận gọi ở mỗi lượt hỏi 5 giây.

Ba mức cho mỗi hồ sơ đã Hoàn tất chưa chuyển (chờ chuyển / trùng mã / lỗi chuyển):
- LOI — không chuyển, kể cả khi tích ô: chưa có trang GCN; trùng mã với hồ sơ khác trong ngày (chờ chuyển hoặc đã chuyển); lần chuyển
  trước báo trùng / lỗi (sửa mã hoặc đổi thôn thì hồ sơ về chờ chuyển).
- KIEM — mã chưa chắc / chưa có mã (can_kiem: mã CHUARO_…, máy đọc chưa chắc).
- CANH_BAO — mã không đúng dạng số phát hành GCN (2 chữ cái + 6 hoặc 8 chữ số; mẫu cũ có thể khác nên chỉ nhắc), GCN khác 2 trang, chưa
  có GT, GT lẻ mặt, ảnh ít điểm ảnh / mờ / tối (anh.score_image lúc nhận trang).
KIEM chỉ chuyển khi người dùng tích "Chuyển cả hồ sơ chưa kiểm mã" (như trước). CANH_BAO chỉ hiện (dấu ⚠ ở danh sách, câu ở khung chi
tiết), KHÔNG giữ hồ sơ lại: lời nhắc chất lượng ảnh đã chốt là không chặn chuyển (anh.score_image, 13/11/2026), thiếu GT / số trang lạ trước
đây cũng chỉ tô cam — kế hoạch ban đầu (gộp cảnh báo vào ô tích) đổi lại cho khớp."""

import config
from may_chu import goi_y_ma as CODE_SUGGESTION
from may_chu import kho_tam as TEMP_STORE

ERROR, CHECK, SIDE_REPORT = 'loi', 'kiem', 'canh_bao'
ORDER = {ERROR: 0, CHECK: 1, SIDE_REPORT: 2}


def _has_real_code(h):
    code = h.get('ma') or ''
    return bool(code) and not code.startswith(TEMP_STORE.PENDING_CLEAR)


def use_in_progress(code):
    """Mã đúng dạng số phát hành GCN (cả chuỗi, bỏ khoảng trắng thừa, không phân biệt hoa thường)."""
    m = CODE_SUGGESTION.CODE_GCN_CHEAP.fullmatch(' '.join(str(code or '').upper().split()))
    return bool(m)


def check_dossier(h, center=None):
    """[(mức, câu)] của một hồ sơ, lỗi trước; rỗng = đạt. trung: câu khi mã trùng hồ sơ khác trong ngày (batch_check tính)."""
    issues = []
    status = h.get('trang_thai')
    pages_by_kind = {kind: sorted((t for t in h.get('trang', []) if t['loai'] == kind), key=lambda t: t['stt']) for kind in TEMP_STORE.KINDS}
    if not pages_by_kind['GCN']:
        issues.append((ERROR, 'Chưa có trang GCN'))
    if center:
        issues.append((ERROR, center))
    if status in (TEMP_STORE.DUPLICATE, TEMP_STORE.CONVERT_ERROR):
        reason_text = str((h.get('chuyen') or {}).get('ly_do') or '').rstrip('.')
        issues.append((ERROR, f'{TEMP_STORE.STATUS_NAMES[status]}{": " + reason_text if reason_text else ""} — sửa mã hoặc thôn rồi chuyển lại'))
    if h.get('can_kiem') and not (center and h.get('ly_do_kiem') == 'trung_ngay'):    # lỗi trùng đã nói rõ hơn — không nhắc hai lần
        reason_text = CODE_SUGGESTION.REASON_NAME.get(h.get('ly_do_kiem') or '', '')
        issues.append((CHECK, reason_text or ('Mã máy đọc chưa chắc' if _has_real_code(h) else 'Chưa có mã — gõ mã từ ảnh bìa')))
    if _has_real_code(h) and not use_in_progress(h['ma']):
        issues.append((SIDE_REPORT, 'Mã không đúng dạng số phát hành GCN (2 chữ cái + 6 hoặc 8 chữ số)'))
    if pages_by_kind['GCN'] and len(pages_by_kind['GCN']) != 2:
        issues.append((SIDE_REPORT, f'GCN có {len(pages_by_kind["GCN"])} trang (thường 2: mặt ngoài và mặt trong)'))
    if not pages_by_kind['GT']:
        issues.append((SIDE_REPORT, 'Chưa có GT'))
    elif len(pages_by_kind['GT']) % 2:
        issues.append((SIDE_REPORT, f'GT có {len(pages_by_kind["GT"])} trang (thường chẵn: hai mặt mỗi thẻ)'))
    for kind in TEMP_STORE.KINDS:
        for t in pages_by_kind[kind]:
            if t.get('canh_bao'):
                issues.append((SIDE_REPORT, f'{kind} {t["stt"]}: {", ".join(t["canh_bao"])}'))
    return sorted(issues, key=lambda other: ORDER[other[0]])


def batch_check(records):
    """ds = ho_so.json của một ngày → {id: [(mức, câu)]} cho mọi hồ sơ đã Hoàn tất chưa chuyển (KT.CHO). Trùng mã: hồ sơ khác cùng
    ngày cùng mã (config.dossier_code_key), đang chờ chuyển hoặc đã chuyển, chưa hủy."""
    by_code = {}
    for h in records:
        if _has_real_code(h) and h.get('trang_thai') in (*TEMP_STORE.PENDING, TEMP_STORE.CONVERTED):
            by_code.setdefault(config.dossier_code_key(h['ma']), []).append(h)
    result = {}
    for h in records:
        if h.get('trang_thai') not in TEMP_STORE.PENDING:
            continue
        center = ''
        if _has_real_code(h):
            others = [other for other in by_code.get(config.dossier_code_key(h['ma']), []) if other['id'] != h['id']]
            if others:
                other = others[0]
                center = (f'Trùng mã với hồ sơ chụp lúc {str(other.get("tao_luc", ""))[11:16]} ({other.get("thon", "")}, '
                         f'{TEMP_STORE.STATUS_NAMES.get(other.get("trang_thai"), "")}) — kiểm lại mã hoặc xóa hồ sơ chụp trùng')
        result[h['id']] = check_dossier(h, center)
    return result


def item(error_list):
    """Mức nặng nhất của danh sách [(mức, câu)] — '' khi đạt."""
    return min((m for m, _ in error_list), key=ORDER.get, default='')


def convert_can(error_list, case_pending_check):
    """Hồ sơ có được chuyển không: không có lỗi; cần kiểm mã chỉ khi ca_chua_kiem; cảnh báo không giữ lại."""
    m = item(error_list)
    return m != ERROR and (case_pending_check or m != CHECK)


def total(result_2):
    """{id: [...]} → {'dat', 'canh_bao', 'kiem', 'loi'} theo mức nặng nhất của từng hồ sơ."""
    result = {'dat': 0, CHECK: 0, SIDE_REPORT: 0, ERROR: 0}
    for issues in result_2.values():
        result[item(issues) or 'dat'] += 1
    return result
