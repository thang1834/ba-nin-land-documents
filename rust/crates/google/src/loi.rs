//! Lỗi của crate. Lỗi mạng giữ tên lớp lỗi của `requests` (`ConnectionError`, `ConnectTimeout`, `ReadTimeout`, `SSLError`) vì câu
//! báo của bản Python mang tên đó (`StoreDisconnected(... (ConnectionError(...)))`).

use std::fmt;

/// Loại lỗi mạng, đặt theo lớp lỗi của `requests`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum KieuMang {
    /// Không kết nối được / đứt kết nối (`requests.ConnectionError`).
    ConnectionError,
    /// Hết giờ lúc kết nối (`requests.ConnectTimeout`).
    ConnectTimeout,
    /// Hết giờ chờ byte từ máy chủ (`requests.ReadTimeout`).
    ReadTimeout,
    /// Bắt tay TLS / kiểm chứng thư hỏng (`requests.exceptions.SSLError`).
    SSLError,
}

impl KieuMang {
    pub fn ten(self) -> &'static str {
        match self {
            KieuMang::ConnectionError => "ConnectionError",
            KieuMang::ConnectTimeout => "ConnectTimeout",
            KieuMang::ReadTimeout => "ReadTimeout",
            KieuMang::SSLError => "SSLError",
        }
    }
}

/// Làm mới access token hỏng (= `google.auth.exceptions.RefreshError`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LoiToken {
    /// Câu như google-auth: `"<error>: <error_description>"`, thân trả về nếu không phải JSON, hay câu riêng.
    pub thong_bao: String,
    /// Lỗi thử lại được (500 / 503 / 504 / 408 / 429, `internal_failure`…) mà đã hết 3 lượt (`RefreshError.retryable`).
    pub thu_lai_duoc: bool,
}

/// ID token không qua kiểm (mọi loại ở `trung_tam/xac_thuc.kiem_google` đều thành 401 `token_sai`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum LoiIdToken {
    /// Không đủ 3 đoạn, đoạn không phải base64 / JSON object, thiếu `iat` / `exp`.
    SaiDang(String),
    /// Thuật toán ký không phải RS256.
    ThuatToan(String),
    /// Không có khóa nào khớp `kid` (đã nạp lại bộ khóa một lần).
    KhongCoKhoa(String),
    SaiChuKy,
    /// `iat` ở tương lai.
    ChuaToi,
    HetHan,
    /// `aud` không thuộc danh sách client.
    SaiAud(String),
    /// `iss` không phải accounts.google.com.
    SaiIss(String),
}

#[derive(Debug)]
pub enum Loi {
    /// Lỗi mạng; `da_nhan_header`: đứt khi đã nhận header (đang đọc thân).
    Mang {
        kieu: KieuMang,
        chi_tiet: String,
        da_nhan_header: bool,
    },
    /// Google trả mã lỗi; `ly_do` = `error.errors[0].reason` (hay `error.status`), `chi_tiet` = 200 ký tự đầu của thân.
    Http {
        ma: u16,
        ly_do: Option<String>,
        chi_tiet: String,
    },
    /// Hết lượt thử lại (`StoreDisconnected` của drive_rest); `han_muc`: lượt cuối vẫn 429.
    HetLanThu {
        so_lan: u32,
        han_muc: bool,
        cuoi: Box<Loi>,
    },
    Token(LoiToken),
    IdToken(LoiIdToken),
    Io(std::io::Error),
    /// JSON hỏng / thiếu trường (file token, thân trả về).
    Json(String),
    /// Không dựng được trình gọi HTTPS (CPU thiếu tính năng graviola cần, cấu hình TLS…).
    CauHinh(String),
}

impl fmt::Display for LoiIdToken {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            LoiIdToken::SaiDang(s) => write!(f, "ID token sai dạng: {s}"),
            LoiIdToken::ThuatToan(s) => write!(f, "thuật toán ký không hỗ trợ: {s}"),
            LoiIdToken::KhongCoKhoa(kid) => write!(f, "không có khóa ký cho kid {kid}"),
            LoiIdToken::SaiChuKy => f.write_str("chữ ký ID token không đúng"),
            LoiIdToken::ChuaToi => f.write_str("ID token dùng trước giờ cấp (iat) — kiểm đồng hồ máy"),
            LoiIdToken::HetHan => f.write_str("ID token đã hết hạn"),
            LoiIdToken::SaiAud(aud) => write!(f, "ID token cấp cho client khác ({aud})"),
            LoiIdToken::SaiIss(iss) => write!(f, "ID token không do Google cấp (iss {iss})"),
        }
    }
}

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Loi::Mang { kieu, chi_tiet, .. } => write!(f, "{}({chi_tiet})", kieu.ten()),
            Loi::Http { ma, ly_do, chi_tiet } => match ly_do {
                Some(l) => write!(f, "HTTP {ma} {l}: {chi_tiet}"),
                None => write!(f, "HTTP {ma}: {chi_tiet}"),
            },
            Loi::HetLanThu {
                so_lan,
                han_muc: true,
                cuoi,
            } => write!(f, "Google quá hạn mức (429) sau {so_lan} lần thử ({cuoi})"),
            Loi::HetLanThu {
                so_lan,
                han_muc: false,
                cuoi,
            } => write!(f, "Google không phản hồi sau {so_lan} lần thử ({cuoi})"),
            Loi::Token(t) => write!(f, "làm mới token Google lỗi: {}", t.thong_bao),
            Loi::IdToken(e) => e.fmt(f),
            Loi::Io(e) => e.fmt(f),
            Loi::Json(s) => f.write_str(s),
            Loi::CauHinh(s) => f.write_str(s),
        }
    }
}

impl std::error::Error for Loi {}

impl From<std::io::Error> for Loi {
    fn from(e: std::io::Error) -> Self {
        Loi::Io(e)
    }
}

impl From<LoiIdToken> for Loi {
    fn from(e: LoiIdToken) -> Self {
        Loi::IdToken(e)
    }
}
