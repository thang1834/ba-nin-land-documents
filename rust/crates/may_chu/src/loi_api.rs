//! Lỗi của tuyến: lỗi chủ động (`trung_tam/loi.py` LoiApi), hoặc nhường — chuyển nguyên yêu cầu sang Python để Python trả lời.

use hyper::StatusCode;
use serde_json::{Map, Value};

pub const CHUA_DANG_NHAP: &str = "chua_dang_nhap";
pub const CHUA_DUOC_CAP: &str = "chua_duoc_cap";
pub const KHONG_DU_QUYEN: &str = "khong_du_quyen";
/// loi.KHAC_NGUON — yêu cầu ghi đi bằng cookie phiên không từ chính trang của máy chủ (403)
pub const KHAC_NGUON: &str = "khac_nguon";
pub const CAN_CAP_NHAT: &str = "can_cap_nhat";
pub const KHONG_CO: &str = "khong_co";

#[derive(Debug)]
pub enum Loi {
    Api {
        status: StatusCode,
        than: Value,
    },
    /// Đầu vào bản Rust không chắc làm trùng (tham số lạ, dữ liệu ngoài dạng thường): Python trả lời.
    Nhuong(&'static str),
    /// CSDL lỗi: Python trả lời (nó có câu báo riêng). Không in câu của CSDL ra nhật ký.
    Csdl(sqlx::Error),
}

pub type Kq<T> = Result<T, Loi>;

impl From<sqlx::Error> for Loi {
    fn from(e: sqlx::Error) -> Self {
        Loi::Csdl(e)
    }
}

impl From<loi::Loi> for Loi {
    /// Câu của lõi có thể mang giá trị nên không giữ.
    fn from(e: loi::Loi) -> Self {
        Loi::Nhuong(match e {
            loi::Loi::KhongChac(vi) => vi,
            loi::Loi::GiaTri(_) => "lõi báo lỗi giá trị",
        })
    }
}

pub fn api(status: StatusCode, ma: &str, loi: &str, them: Option<(&str, Value)>) -> Loi {
    let mut than = Map::new();
    than.insert("loi".into(), loi.into());
    than.insert("ma".into(), ma.into());
    if let Some((k, v)) = them {
        than.insert(k.into(), v);
    }
    Loi::Api {
        status,
        than: Value::Object(than),
    }
}

pub fn khong_co(cau: &str) -> Loi {
    api(StatusCode::NOT_FOUND, KHONG_CO, cau, None)
}

pub fn cam(cau: &str) -> Loi {
    api(StatusCode::FORBIDDEN, KHONG_DU_QUYEN, cau, None)
}

/// Loại lỗi CSDL cho nhật ký: mã SQLSTATE hoặc tên lỗi, không kèm câu (có thể mang giá trị).
pub fn loai_csdl(e: &sqlx::Error) -> String {
    match e {
        sqlx::Error::Database(d) => d.code().map_or_else(|| "csdl".to_string(), |c| format!("SQLSTATE {c}")),
        sqlx::Error::PoolTimedOut => "hết kết nối".into(),
        sqlx::Error::Io(x) => format!("mạng: {}", x.kind()),
        sqlx::Error::ColumnDecode { index, .. } => format!("cột {index}"),
        sqlx::Error::ColumnNotFound(c) => format!("thiếu cột {c}"),
        _ => "khác".into(),
    }
}
