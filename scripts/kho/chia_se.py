"""
Chia sẻ thư mục kho cho Gmail từng người (chỉ quản trị dùng — scripts/kho_chia_se.py chạy bằng token kho). Chia theo thư mục
địa bàn (<tinh>/<phuong>) hoặc thư mục dùng chung (templates, chuan); không chia cả thư mục gốc, không bao giờ cấp cho "bất kỳ ai
có đường liên kết". Thư mục đã chia thì tắt quyền chia sẻ lại của người được sửa (writersCanShare=false).
"""

import re

from kho import dinh_danh as dd
from kho.loi import KhoKhongCo, KhoLoi

VAI_TRO = ('reader', 'commenter', 'writer')
TEN_VAI = {'owner': 'chủ sở hữu', 'writer': 'sửa', 'commenter': 'nhận xét', 'reader': 'xem'}    # vai Drive → chữ hiện cho người dùng
_EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _thu_muc(kho, p):
    p = dd.chuan_duong_dan(p) if p else ''
    if not p:
        raise KhoLoi('Không chia sẻ cả thư mục gốc kho — chia theo thư mục địa bàn <tinh>/<phuong>')
    t = kho.thong_tin(p)
    if t is None:
        raise KhoKhongCo(f'Không có thư mục {p} trong kho — tạo trước: kho_chia_se.py --tao {p}')
    if t.kieu != dd.THU_MUC:
        raise KhoLoi(f'{p} không phải thư mục — chia sẻ theo thư mục')
    return t


def liet_ke_quyen(kho, p):
    """[{'email', 'vai', 'loai', 'cho_nhan'}] của thư mục p (cả chủ sở hữu)."""
    t = _thu_muc(kho, p)
    return [{'email': q.get('emailAddress'), 'vai': q.get('role'), 'loai': q.get('type'), 'cho_nhan': bool(q.get('pendingOwner'))}
            for q in kho.dr.quyen_liet_ke(t.id)]


def email_hop_le(email):
    return bool(_EMAIL.match(email or ''))


def cap_quyen(kho, p, email, vai_tro='writer', gui_thu=False):
    if vai_tro not in VAI_TRO:
        raise ValueError(f'Vai trò phải là một trong {VAI_TRO}, nhận {vai_tro!r}')
    if not email_hop_le(email):
        raise ValueError(f'Email không hợp lệ: {email!r}')
    t = _thu_muc(kho, p)
    for q in kho.dr.quyen_liet_ke(t.id):
        if q.get('type') == 'user' and (q.get('emailAddress') or '').casefold() == email.casefold():
            if q.get('role') == 'owner':
                raise KhoLoi(f'{email} là chủ sở hữu {p}')
            kho.dr.quyen_sua(t.id, q['id'], {'role': vai_tro})
            break
    else:
        kho.dr.quyen_tao(t.id, {'type': 'user', 'role': vai_tro, 'emailAddress': email}, gui_thu=gui_thu)
    kho.dr.sua(t.id, {'writersCanShare': False})
    return liet_ke_quyen(kho, p)


GOI_NGUOI_LAM = (('_he_thong', 'writer'), ('templates', 'reader'), ('chuan', 'reader'))   # kèm theo mọi người làm


def them_nguoi(kho, email, dia_ban_ds):
    """Cấp trọn gói cho một người làm: sửa các địa bàn được giao và _he_thong (khóa, nhật ký, số liệu dung lượng), xem templates
    và chuan. → [(thư mục, vai)] đã cấp."""
    from kho.kho import la_dia_ban
    dia_ban_ds = [dd.chuan_duong_dan(x) for x in dia_ban_ds]
    if not dia_ban_ds:
        raise ValueError('Cần ít nhất một địa bàn <tinh>/<phuong>')
    for x in dia_ban_ds:
        if not la_dia_ban(x):
            raise ValueError(f'{x} không phải địa bàn <tinh>/<phuong>')
    goi = [(x, 'writer') for x in dia_ban_ds] + list(GOI_NGUOI_LAM)
    for p, vai in goi:
        cap_quyen(kho, p, email, vai)
    return goi


def thu_quyen(kho, p, email):
    """Bỏ quyền của email trên thư mục p. Trả False nếu email vốn không có quyền riêng ở đó."""
    t = _thu_muc(kho, p)
    for q in kho.dr.quyen_liet_ke(t.id):
        if q.get('type') == 'user' and (q.get('emailAddress') or '').casefold() == email.casefold():
            if q.get('role') == 'owner':
                raise KhoLoi(f'Không bỏ được quyền chủ sở hữu {email}')
            kho.dr.quyen_bo(t.id, q['id'])
            return True
    return False


def quyen_cong_khai(dr, file_id):
    """Quyền dạng "bất kỳ ai có đường liên kết" / cả tên miền trên file_id (phải rỗng)."""
    return [q for q in dr.quyen_liet_ke(file_id) if q.get('type') in ('anyone', 'domain')]
