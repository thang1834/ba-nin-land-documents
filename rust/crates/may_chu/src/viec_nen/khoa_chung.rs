//! Khóa giữa các tiến trình của máy chủ = `trung_tam/khoa_chung.py`: advisory lock của PostgreSQL giữ THEO KẾT NỐI riêng (đóng kết nối —
//! kể cả khi tiến trình chết — là nhả). Số khóa tính giống bản Python nên tiến trình Rust và Python loại trừ nhau đúng:
//! 8 byte đầu, big-endian, có dấu của sha256("banin:" + các phần nối bằng ":").
//!
//! [`MotMinh`] giữ khóa lượt `lich_bao_cao_ngay` của lịch 23:00 ([`super::lich_nen`]). Tên đang dùng ở bản Python:
//! `sheet:<thuộc tính>:<id địa bàn>`, `thu_muc_bang`, `chia_se:<id Sheet>`, `nen`, `lich_bao_cao_ngay`; `tep:<sha256>` là khóa GIAO DỊCH
//! (pg_advisory_xact_lock) giữa ghi ảnh Tiếp nhận và xóa ảnh đã dọn (tiep_nhan.khoa_tep, tuyen_ghi::tiep_nhan_anh).

use sha2::{Digest, Sha256};
use sqlx::postgres::PgConnectOptions;
use sqlx::{Connection, PgConnection};

/// khoa_chung.so(*parts)
pub fn so(phan: &[&str]) -> i64 {
    let bam = Sha256::digest(format!("banin:{}", phan.join(":")).as_bytes());
    let mut dau = [0u8; 8];
    dau.copy_from_slice(&bam[..8]);
    i64::from_be_bytes(dau)
}

/// khoa_chung.MotMinh: một việc chỉ một tiến trình làm — tiến trình lấy được khóa giữ tới khi nó tắt hay mất kết nối; tiến trình khác hỏi
/// lại ở mỗi lượt ([`MotMinh::la_minh`]) và thay khi khóa nhả.
pub struct MotMinh {
    so: i64,
    tc: PgConnectOptions,
    kn: Option<PgConnection>,
}

impl MotMinh {
    /// `tc`: tùy chọn kết nối (cau_hinh::ket_noi_csdl) — mỗi lần thử lấy khóa mở một kết nối mới ngoài bể, tự commit từng câu.
    pub fn moi(tc: PgConnectOptions, ten: &str) -> MotMinh {
        MotMinh {
            so: so(&[ten]),
            tc: tc.application_name("banin-mot-minh"),
            kn: None,
        }
    }

    /// Tiến trình này đang giữ (hoặc vừa lấy được) việc không. Kết nối đang giữ mà hỏng (PostgreSQL khởi động lại: khóa đã nhả theo kết nối
    /// cũ) thì bỏ rồi thử lấy lại. Không tới được CSDL → lỗi.
    pub async fn la_minh(&mut self) -> Result<bool, sqlx::Error> {
        if let Some(kn) = self.kn.as_mut() {
            if sqlx::query("SELECT 1").execute(&mut *kn).await.is_ok() {
                return Ok(true);
            }
            self.nha().await;
        }
        let mut kn = PgConnection::connect_with(&self.tc).await?;
        let co: bool = sqlx::query_scalar("SELECT pg_try_advisory_lock($1)")
            .bind(self.so)
            .fetch_one(&mut kn)
            .await?;
        if co {
            self.kn = Some(kn);
        } else {
            let _ = kn.close().await;
        }
        Ok(self.kn.is_some())
    }

    /// Nhả khóa (đóng kết nối đang giữ).
    pub async fn nha(&mut self) {
        if let Some(kn) = self.kn.take() {
            let _ = kn.close().await;
        }
    }
}

#[cfg(test)]
mod test {
    use super::*;

    /// Số do khoa_chung.so của bản Python tính (25/11/2026).
    #[test]
    fn so_nhu_python() {
        assert_eq!(so(&["nen"]), -1_764_613_807_958_296_499);
        assert_eq!(so(&["thu_muc_bang"]), -5_431_863_645_457_907_285);
        assert_eq!(so(&["sheet", "bao_cao_ngay", "12"]), -4_091_112_775_561_697_560);
        assert_eq!(so(&["chia_se", "1AbC-xyz"]), 8_505_848_756_666_425_159);
        assert_eq!(so(&["lich_bao_cao_ngay"]), 4_205_228_166_114_962_964);
        assert_eq!(so(&["Đổi tên"]), 1_890_504_533_160_814_917);
    }

    /// Hai bên cùng tên: một bên giữ, bên kia không lấy được tới khi bên giữ nhả. Cần CSDL thử (TRUNG_TAM_DB_THU), không có thì bỏ qua;
    /// chỉ dùng advisory lock của một số riêng, không đụng bảng.
    #[tokio::test]
    async fn mot_minh_tren_csdl_thu() {
        let Some(url) = std::env::var("TRUNG_TAM_DB_THU").ok().filter(|u| !u.is_empty()) else {
            return;
        };
        let tc = crate::cau_hinh::ket_noi_csdl(&url).unwrap();
        let ten = format!("thu_mot_minh:{}", std::process::id());
        let (mut a, mut b) = (MotMinh::moi(tc.clone(), &ten), MotMinh::moi(tc, &ten));
        assert!(a.la_minh().await.unwrap());
        assert!(a.la_minh().await.unwrap());
        assert!(!b.la_minh().await.unwrap());
        a.nha().await;
        assert!(b.la_minh().await.unwrap());
        assert!(!a.la_minh().await.unwrap());
        b.nha().await;
    }
}
