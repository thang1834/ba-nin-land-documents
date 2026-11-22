"""Lỗi khi gọi Google Drive (drive_rest, xac_thuc) — thông báo bằng tiếng Việt để in thẳng cho người vận hành."""


class KhoLoi(Exception):
    """Gốc của mọi lỗi kho."""


class KhoChuaDangNhap(KhoLoi):
    """Chưa có token, token không giải mã được, hoặc Google từ chối làm mới (invalid_grant) → cần đăng nhập lại."""


class KhoKhongCoQuyen(KhoLoi):
    """Tài khoản đang đăng nhập không có quyền với file/thư mục (chưa được chia sẻ, hoặc chỉ có quyền xem)."""


class KhoHetDungLuong(KhoLoi):
    """Drive báo hết dung lượng (storageQuotaExceeded) — của người tạo file."""


class KhoMatKetNoi(KhoLoi):
    """Mất mạng / Drive quá tải sau khi đã thử lại đủ số lần."""


class KhoLechSha(KhoLoi):
    """Nội dung tải về lệch sha256 bên gọi mong đợi (hỏng trên đường, hoặc file vừa bị thay nội dung sau lúc đọc / liệt kê)."""


class KhoLoiHttp(KhoLoi):
    """Drive trả lỗi HTTP không thuộc các loại trên (giữ mã và lý do để nơi gọi xử lý, ví dụ 404, 409)."""

    def __init__(self, status, ly_do='', chi_tiet=''):
        super().__init__(f'Drive HTTP {status}{" " + ly_do if ly_do else ""}{": " + chi_tiet if chi_tiet else ""}')
        self.status, self.ly_do, self.chi_tiet = status, ly_do, chi_tiet
