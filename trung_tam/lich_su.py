"""Ngữ cảnh của lịch sử từng ô: ai, máy nào, nguồn nào, lượt nào — đặt vào biến phiên của giao dịch CSDL (banin.*) để trigger ghi bảng
`lich_su` (và điền cột của `nhat_ky`) biết. Trigger ở migration c4f8a1e6d2b7; bảng có lịch sử: ra_soat_dong, theo_doi_thua, quy_chu_sua,
don_dkdd. Không đặt gì thì vẫn có lịch sử, nguồn là 'khac' (sửa thẳng CSDL).

Yêu cầu ghi của người đăng nhập: xac_thuc._nguoi đặt sẵn (nguồn 'tay'; máy thợ: 'ocr'). Đường khác gọi dat() ở đầu giao dịch; gọi lại chỉ
đổi những gì truyền vào (vd `lich_su.dat(phien, nguon='gop')` trong một tuyến giữ nguyên người và lượt)."""

import uuid
from contextlib import contextmanager

from sqlalchemy import event, text
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M

# tay: người sửa trên trang / app; ocr: máy thợ OCR; gop: gộp bảng chia; nhap_don: Lưu vào hồ sơ từ Nhập đơn; thu_hoi: gỡ hồ sơ / đơn khỏi
# OCR; day_len: đẩy dữ liệu từ máy quản trị; khoi_phuc: khôi phục từ Lịch sử; tu_dong: việc chạy nền của máy chủ; khac: sửa thẳng CSDL
SOURCE = ('tay', 'ocr', 'gop', 'nhap_don', 'thu_hoi', 'day_len', 'khoi_phuc', 'tu_dong', 'khac')
_VARIABLES = ('nguoi_dung_id', 'email', 'thiet_bi_id', 'nguon', 'luot', 'bo_them')
_STATEMENT = text("SELECT set_config('banin.nguoi_dung_id', :nguoi_dung_id, true), set_config('banin.email', :email, true), "
            "set_config('banin.thiet_bi_id', :thiet_bi_id, true), set_config('banin.nguon', :nguon, true), "
            "set_config('banin.luot', :luot, true), set_config('banin.bo_them', :bo_them, true)")


def set(session, actor=None, source=None, remove_add=None, user=None):
    """Đặt ngữ cảnh cho phiên (giao dịch đang mở và mọi giao dịch sau của phiên). actor: CurrentUser; nguon: một trong NGUON; bo_them=True:
    dòng THÊM không vào lịch sử (nạp cả sổ theo dõi hàng chục nghìn dòng); user: User không kèm thiết bị (việc nền)."""
    context = session.info.get('lich_su') or {**dict.fromkeys(_VARIABLES, ''), 'luot': uuid.uuid4().hex}
    if actor is not None:
        context = {**context, 'nguoi_dung_id': str(actor.user.id), 'email': actor.user.email, 'thiet_bi_id': str(actor.device.id)}
    if user is not None:
        context = {**context, 'nguoi_dung_id': str(user.id), 'email': user.email, 'thiet_bi_id': ''}
    if source is not None:
        if source not in SOURCE:
            raise ValueError(f'nguồn lịch sử không có: {source}')
        context = {**context, 'nguon': source}
    if remove_add is not None:
        context = {**context, 'bo_them': '1' if remove_add else ''}
    session.info['lich_su'] = context
    session.execute(_STATEMENT, context)


def set_job(session, user_id, remove_add=None):
    """Đầu giao dịch ghi của một việc nền trên máy chủ: nguồn 'tu_dong', người = người đã xếp việc (None: không rõ)."""
    set(session, source='tu_dong', remove_add=remove_add, user=session.get(M.User, user_id) if user_id else None)


@contextmanager
def with_source(session, source):
    """Một đoạn của giao dịch mang nguồn khác (vd gỡ OCR giữa lúc lưu đơn): thay đổi trước đó ghi xuống với nguồn cũ, hết đoạn thì nguồn
    quay lại như cũ. Đoạn ném lỗi thì giao dịch bỏ — không khôi phục."""
    session.flush()
    previous = (session.info.get('lich_su') or {}).get('nguon', '')
    set(session, source=source)
    yield
    session.flush()
    session.info['lich_su'] = {**session.info['lich_su'], 'nguon': previous}
    session.execute(_STATEMENT, session.info['lich_su'])


@event.listens_for(Session, 'after_begin')
def _restore_context(session, _transaction, connection):
    """Biến phiên hết hiệu lực khi giao dịch xong: phiên mở giao dịch mới thì đặt lại."""
    if (context := session.info.get('lich_su')) is not None:
        connection.execute(_STATEMENT, context)
