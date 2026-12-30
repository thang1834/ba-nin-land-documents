"""Lỗi khi gọi Google Drive (drive_rest, xac_thuc) — thông báo bằng tiếng Việt để in thẳng cho người vận hành."""


class StoreError(Exception):
    """Gốc của mọi lỗi kho."""


class StoreNotSignedIn(StoreError):
    """Chưa có token, token không giải mã được, hoặc Google từ chối làm mới (invalid_grant) → cần đăng nhập lại."""


class StoreNoPermission(StoreError):
    """Tài khoản đang đăng nhập không có quyền với file/thư mục (chưa được chia sẻ, hoặc chỉ có quyền xem)."""


class StoreOutOfSpace(StoreError):
    """Drive báo hết dung lượng (storageQuotaExceeded) — của người tạo file."""


class StoreDisconnected(StoreError):
    """Mất mạng / Drive quá tải sau khi đã thử lại đủ số lần."""


class StoreShaMismatch(StoreError):
    """Nội dung tải về lệch sha256 bên gọi mong đợi (hỏng trên đường, hoặc file vừa bị thay nội dung sau lúc đọc / liệt kê)."""


class StoreHttpError(StoreError):
    """Drive trả lỗi HTTP không thuộc các loại trên (giữ mã và lý do để nơi gọi xử lý, ví dụ 404, 409)."""

    def __init__(self, status, reason='', detail=''):
        super().__init__(f'Drive HTTP {status}{" " + reason if reason else ""}{": " + detail if detail else ""}')
        self.status, self.reason, self.detail = status, reason, detail
