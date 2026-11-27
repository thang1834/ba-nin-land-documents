//! Lịch 23:00 tự cập nhật Báo cáo ngày (`trung_tam/lich_bao_cao_ngay.py`) — KHUNG, chưa chạy ở đâu.
//!
//! Bản Python là một luồng trong `banin-api`, chỉ tiến trình giữ khóa `nen` ([`super::khoa_chung::MotMinh`]) chạy: mỗi ngày 23:00 giờ Việt
//! Nam, với mọi địa bàn đã khai thôn (theo id), làm đúng việc của nút ▶ Cập nhật hôm nay dưới khóa của nút, nhật ký `bao_cao_ngay`
//! không người (`tu_dong`), rồi đưa bản mới lên Google Sheet của địa bàn khi máy chủ nối Drive.
//!
//! Còn thiếu để chạy độc lập bằng Rust (systemd timer / dịch vụ):
//! - thân "Cập nhật hôm nay" trong cửa Rust (`tuyen_ghi/bao_cao_ngay.rs`, PR #735 — chưa gộp 25/11/2026);
//! - đưa file lên Google Sheet (`dong_bo_nen`) — cần HTTPS tới Google từ Rust (crate google đang làm); trên Oracle máy chủ nối Drive nên
//!   lệnh ghi thành công của tab Báo cáo ngày ở cửa vẫn nhường Python;
//! - công tắc để luồng Python thôi chạy khi bản Rust bật (không thì hai bên cùng cập nhật lúc 23:00).
//!
//! Có sẵn ở đây: giờ chạy kế tiếp như `lan_toi` và khóa giữa tiến trình như `khoa_chung` — đủ trùng bản Python để dùng khi có ba phần trên.

use chrono::{DateTime, Days, FixedOffset, TimeZone, Utc};

/// lich_bao_cao_ngay.GIO_CHAY — giờ Việt Nam
pub const GIO_CHAY: u32 = 23;
/// lich_bao_cao_ngay.EMAIL — chỗ Gmail người bấm trong tóm tắt (trang hiện "máy chủ trung tâm (tự động lúc 23:00)")
pub const EMAIL: &str = "tự động lúc 23:00";

/// so_sach.GIO_VN: UTC+7, không đổi giờ theo mùa.
pub fn gio_vn() -> Option<FixedOffset> {
    FixedOffset::east_opt(7 * 3600)
}

/// lich_bao_cao_ngay.lan_toi: lần chạy kế tiếp (giờ Việt Nam) SAU `bay_gio` — đúng 23:00:00 hôm nay nếu chưa tới, không thì ngày mai.
pub fn lan_toi(bay_gio: DateTime<Utc>) -> Option<DateTime<FixedOffset>> {
    let vn = bay_gio.with_timezone(&gio_vn()?);
    let moc = gio_vn()?
        .from_local_datetime(&vn.date_naive().and_hms_opt(GIO_CHAY, 0, 0)?)
        .single()?;
    if moc > vn { Some(moc) } else { moc.checked_add_days(Days::new(1)) }
}

#[cfg(test)]
mod test {
    use super::*;

    /// Cùng các mốc đã chạy bằng lan_toi của bản Python (25/11/2026).
    #[test]
    fn lan_toi_nhu_python() {
        for (bay_gio, mong) in [
            ("2026-11-25T15:59:59+00:00", "2026-11-25T23:00:00+07:00"),
            ("2026-11-25T16:00:00+00:00", "2026-11-26T23:00:00+07:00"),
            ("2026-11-25T16:00:01+00:00", "2026-11-26T23:00:00+07:00"),
            ("2026-11-25T23:30:00+07:00", "2026-11-26T23:00:00+07:00"),
            ("2026-12-31T20:00:00+00:00", "2027-01-01T23:00:00+07:00"),
        ] {
            let t = DateTime::parse_from_rfc3339(bay_gio).unwrap().with_timezone(&Utc);
            assert_eq!(lan_toi(t).unwrap().to_rfc3339(), mong, "{bay_gio}");
        }
    }

    /// Kiểm chéo #747: sát mốc tới micro giây và giờ vào có múi khác (mốc do lan_toi bản Python tính, 27/11/2026).
    #[test]
    fn lan_toi_sat_moc_micro_giay() {
        for (bay_gio, mong) in [
            ("2026-11-25T15:59:59.999999+00:00", "2026-11-25T23:00:00+07:00"),
            ("2026-11-25T16:00:00.000001+00:00", "2026-11-26T23:00:00+07:00"),
            ("2026-03-01T00:00:00-12:00", "2026-03-01T23:00:00+07:00"),
        ] {
            let t = DateTime::parse_from_rfc3339(bay_gio).unwrap().with_timezone(&Utc);
            assert_eq!(lan_toi(t).unwrap().to_rfc3339(), mong, "{bay_gio}");
        }
    }
}
