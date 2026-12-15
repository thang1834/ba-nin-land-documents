//! Số đo của cửa cho quản trị viên (docs/ke-hoach-cai-thien.md PC-1, docs/may-chu-trung-tam.md mục 11a): đếm mọi yêu cầu qua cửa
//! (như `trung_tam/quan_sat.SoDo` của bản Python — mỗi `<phương thức> <mẫu tuyến>` một dòng [số, 5xx, chậm, tổng ms, lớn nhất ms]) rồi
//! ghi xuống PostgreSQL (bảng `so_do_tuyen` / `so_do_meta`, migration sqlx `0007_so_do_postgresql.sql` + Alembic
//! `20261207_25a9fd3e1aa9_so_do_postgresql.py`), không giữ theo tiến trình như bản Python nữa (người dùng chốt 07/12/2026).
//!
//! - Đếm trong bộ nhớ (khởi động lại cửa là về 0, như bản Python); ghi (flush) xuống CSDL mỗi 60 giây (`GHI_GIAY`, như
//!   `quan_sat.GHI_TEP_GIAY`), khi tuyến `so-do` đọc (trừ chế độ `so`), và khi tắt êm (cố gắng lần cuối). Ghi hỏng chỉ ghi nhật ký,
//!   không làm hỏng yêu cầu.
//! - Khởi động: xóa hết các hàng cũ (tiến trình mới đếm lại từ đầu — `banin-van-hanh kiem-tra` nhận ra tiến trình bằng pid + tu_luc).
//! - Số yêu cầu bị từ chối vì hết chỗ (`tu_choi`): bản Python đếm 503 `qua_tai` của cổng phiên CSDL; cửa không có cổng đó — đếm lần
//!   lấy kết nối khỏi bể quá hạn (`sqlx::Error::PoolTimedOut`, `csdl::lay` / `csdl::bat_dau`).

use std::collections::HashMap;
use std::sync::Mutex;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

use chrono::{DateTime, SecondsFormat};
use sqlx::Row;
use sqlx::postgres::PgPool;

use crate::ghi;

/// Tên header nội bộ: bản Python (`quan_sat.GanMaYeuCau`) gắn mẫu tuyến của yêu cầu vào mọi trả lời để cửa đếm đúng mẫu của tuyến
/// chuyển tiếp; cửa đọc rồi bỏ trước khi trả cho người gọi.
pub const HEADER_TUYEN: &str = "x-banin-tuyen";
/// Chu kỳ ghi số đo xuống PostgreSQL (giây).
pub const GHI_GIAY: u64 = 60;
/// Khóa của hàng duy nhất trong `so_do_meta`.
const KHOA_CHINH: &str = "chinh";

/// Một dòng số đo: [số yêu cầu, 5xx, chậm, tổng ms, lớn nhất ms].
#[derive(Clone, Copy, Default)]
// pub vì SoDo::anh (pub) trả về Dong.
pub struct Dong {
    so: u64,
    loi_5xx: u64,
    cham: u64,
    tong_ms: f64,
    lon_nhat_ms: f64,
}

/// Số đo của tiến trình cửa từ lúc khởi động.
pub struct SoDo {
    /// Giờ khởi động, giây epoch (float, như `quan_sat.SoDo.tu_luc`).
    pub tu_luc: f64,
    bang: Mutex<HashMap<String, Dong>>,
    tu_choi: AtomicU64,
    khoa_ghi: tokio::sync::Mutex<()>,
}

impl Default for SoDo {
    fn default() -> Self {
        Self::moi()
    }
}

impl SoDo {
    pub fn moi() -> Self {
        Self {
            tu_luc: gio_epoch(),
            bang: Mutex::new(HashMap::new()),
            tu_choi: AtomicU64::new(0),
            khoa_ghi: tokio::sync::Mutex::new(()),
        }
    }

    /// Đếm một yêu cầu đã trả lời: mẫu tuyến, mã trả lời, độ trễ (ms, tới lúc bắt đầu trả lời), có chậm không.
    pub fn ghi(&self, tuyen: &str, ma: u16, ms: f64, cham: bool) {
        if let Ok(mut bang) = self.bang.lock() {
            let d = bang.entry(tuyen.to_string()).or_default();
            d.so += 1;
            d.loi_5xx += u64::from(ma >= 500);
            d.cham += u64::from(cham);
            d.tong_ms += ms;
            d.lon_nhat_ms = d.lon_nhat_ms.max(ms);
        }
    }

    /// Một lần lấy kết nối khỏi bể quá hạn (hết chỗ).
    pub fn tang_tu_choi(&self) {
        self.tu_choi.fetch_add(1, Ordering::Relaxed);
    }

    pub fn tu_choi(&self) -> u64 {
        self.tu_choi.load(Ordering::Relaxed)
    }

    /// Ảnh hiện tại (sắp theo tổng ms giảm dần, cùng thì theo tên — như `quan_sat.SoDo.anh`).
    pub fn anh(&self) -> Vec<(String, Dong)> {
        let mut ds = self
            .bang
            .lock()
            .map(|b| b.iter().map(|(k, v)| (k.clone(), *v)).collect::<Vec<_>>())
            .unwrap_or_default();
        ds.sort_by(|a, b| {
            b.1.tong_ms
                .partial_cmp(&a.1.tong_ms)
                .unwrap_or(std::cmp::Ordering::Equal)
                .then(a.0.cmp(&b.0))
        });
        ds
    }

    /// Xóa mọi hàng số đo cũ (lúc khởi động): tiến trình mới đếm lại từ đầu. Bảng chưa có (migration chưa chạy) thì thôi.
    pub async fn xoa_cu(be: &PgPool) {
        let kq = async {
            sqlx::query("DELETE FROM so_do_tuyen").execute(be).await?;
            sqlx::query("DELETE FROM so_do_meta").execute(be).await
        }
        .await;
        if let Err(e) = kq {
            ghi!(
                "số đo: không xóa được hàng cũ ({}); số mới vẫn ghi theo tu_luc riêng",
                crate::loi_api::loai_csdl(&e)
            );
        }
    }

    /// Ghi ảnh tuyệt đối hiện tại xuống CSDL (xóa hàng của tiến trình này rồi ghi lại + hàng meta). Ghi hỏng chỉ ghi nhật ký.
    pub async fn ghi_xuong(&self, be: &PgPool) {
        let _khoa = self.khoa_ghi.lock().await;
        let ds = self.anh();
        let tu_choi = self.tu_choi();
        let kq = async {
            let mut gd = match be.begin().await {
                Ok(gd) => gd,
                Err(e) => {
                    if matches!(e, sqlx::Error::PoolTimedOut) {
                        self.tang_tu_choi();
                    }
                    return Err(e);
                }
            };
            sqlx::query("DELETE FROM so_do_tuyen WHERE tu_luc = $1")
                .bind(self.tu_luc)
                .execute(&mut *gd)
                .await?;
            // Một câu INSERT cho mọi mẫu tuyến (UNNEST) thay vì một câu cho mỗi dòng: mỗi lần đọc
            // so-do đều ghi xuống đồng bộ trong lúc giữ khoa_ghi, và số mẫu tuyến lên tới vài trăm —
            // ghi từng dòng là vài trăm vòng đi-về CSDL nối tiếp trong giao dịch, trên máy chạy CI
            // đang tải (4 worker xdist) đủ chậm để chạm ngưỡng timeout của test so-do-viec (#1052).
            if !ds.is_empty() {
                let (tuyen, so, loi_5xx, cham, tong_ms, lon_nhat_ms) = mang_ghi(&ds);
                sqlx::query(
                    "INSERT INTO so_do_tuyen (tuyen, tu_luc, so_yeu_cau, loi_5xx, cham, tong_ms, lon_nhat_ms)
                     SELECT t.tuyen, $1, t.so_yeu_cau, t.loi_5xx, t.cham, t.tong_ms, t.lon_nhat_ms
                     FROM UNNEST($2::text[], $3::bigint[], $4::bigint[], $5::bigint[], $6::float8[], $7::float8[])
                          AS t(tuyen, so_yeu_cau, loi_5xx, cham, tong_ms, lon_nhat_ms)",
                )
                .bind(self.tu_luc)
                .bind(tuyen)
                .bind(so)
                .bind(loi_5xx)
                .bind(cham)
                .bind(tong_ms)
                .bind(lon_nhat_ms)
                .execute(&mut *gd)
                .await?;
            }
            sqlx::query(
                "INSERT INTO so_do_meta (khoa, pid, tu_luc, tu_choi) VALUES ($1, $2, $3, $4)
                 ON CONFLICT (khoa) DO UPDATE SET pid = EXCLUDED.pid, tu_luc = EXCLUDED.tu_luc, tu_choi = EXCLUDED.tu_choi, cap_nhat = now()",
            )
            .bind(KHOA_CHINH)
            .bind(i32::try_from(std::process::id()).unwrap_or(i32::MAX))
            .bind(self.tu_luc)
            .bind(i64::try_from(tu_choi).unwrap_or(i64::MAX))
            .execute(&mut *gd)
            .await?;
            gd.commit().await
        }
        .await;
        if let Err(e) = kq {
            ghi!("số đo: không ghi được xuống PostgreSQL ({})", crate::loi_api::loai_csdl(&e));
        }
    }
}

/// Ảnh số đo → các mảng cột cho câu INSERT ... UNNEST của `ghi_xuong` (thứ tự giữ nguyên như `anh`).
#[allow(clippy::type_complexity)]
fn mang_ghi(ds: &[(String, Dong)]) -> (Vec<String>, Vec<i64>, Vec<i64>, Vec<i64>, Vec<f64>, Vec<f64>) {
    let kep = |n: u64| i64::try_from(n).unwrap_or(i64::MAX);
    (
        ds.iter().map(|(t, _)| t.clone()).collect(),
        ds.iter().map(|(_, d)| kep(d.so)).collect(),
        ds.iter().map(|(_, d)| kep(d.loi_5xx)).collect(),
        ds.iter().map(|(_, d)| kep(d.cham)).collect(),
        ds.iter().map(|(_, d)| d.tong_ms).collect(),
        ds.iter().map(|(_, d)| d.lon_nhat_ms).collect(),
    )
}

/// Giây epoch (float) lúc này.
pub fn gio_epoch() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64())
}

/// Giờ epoch (float) → chữ ISO như `datetime.fromtimestamp(…, UTC).isoformat()` của Python (bỏ phần giây lẻ khi bằng 0,
/// bỏ các số 0 ở cuối phần giây lẻ, `+00:00`).
pub fn iso(tu_luc: f64) -> String {
    let giay = tu_luc.floor() as i64;
    let nano = ((tu_luc - giay as f64) * 1_000_000_000.0).round() as u32;
    let s = DateTime::from_timestamp(giay, nano)
        // use_z = false: UTC in ra `+00:00` như Python, không phải `Z`.
        .map(|d| d.to_rfc3339_opts(SecondsFormat::AutoSi, false))
        .unwrap_or_default();
    // `to_rfc3339_opts(AutoSi)` giữ 3/6/9 chữ số phần lẻ (.500), còn Python `isoformat()` bỏ các số 0
    // ở cuối (.500 → .5); cắt thủ công cho khớp.
    cat_so_0_cuoi_phan_le(&s)
}

/// Bỏ các số 0 ở cuối phần giây lẻ của chuỗi ISO (`...16.500+00:00` → `...16.5+00:00`); bỏ luôn dấu
/// chấm nếu phần lẻ thành rỗng (`...16.000+00:00` → `...16+00:00`).
fn cat_so_0_cuoi_phan_le(s: &str) -> String {
    let dau_cham = match s.find('.') {
        Some(i) => i,
        None => return s.to_string(),
    };
    let dau_mu = match s[dau_cham..].find(['+', '-']) {
        Some(i) => dau_cham + i,
        None => return s.to_string(),
    };
    let le = s[dau_cham + 1..dau_mu].trim_end_matches('0');
    if le.is_empty() {
        format!("{}{}", &s[..dau_cham], &s[dau_mu..])
    } else {
        format!("{}.{}{}", &s[..dau_cham], le, &s[dau_mu..])
    }
}

/// `round(x, 1)` của Python: làm tròn giá trị nhị phân đúng của `x` tới 1 chữ số thập phân, nửa về chẵn.
/// Không nhân 10 rồi `round_ties_even` như trước — phép nhân làm mất thông tin: 0.05 * 10 ra đúng 0.5 nên
/// bị làm tròn về 0.0, trong khi giá trị nhị phân của 0.05 hơi lớn hơn 0.05 nên Python cho 0.1.
/// Định dạng `{:.1}` của Rust làm tròn đúng giá trị nhị phân (nửa về chẵn) — cùng cách `tuyen/so_do.rs`
/// đã dùng — rồi đọc lại thành f64.
pub fn lam_tron_1(x: f64) -> f64 {
    format!("{x:.1}").parse().unwrap_or(x)
}

/// Hàng của `so_do_meta` (khoa `chinh`) + các dòng `so_do_tuyen` của tiến trình đó → (pid, tu_luc, tu_choi, [(tuyen, so, 5xx, cham,
/// tong_ms, lon_nhat_ms)]). Bảng chưa có (42P01) hay lỗi khác → lỗi CSDL để tuyến nhường Python.
pub async fn doc(be: &PgPool, so_do: &SoDo) -> crate::loi_api::Kq<(i64, f64, i64, Vec<(String, i64, i64, i64, f64, f64)>)> {
    let mut kn = crate::csdl::lay(be, so_do).await?;
    let meta = sqlx::query("SELECT pid, tu_luc, tu_choi FROM so_do_meta WHERE khoa = $1")
        .bind(KHOA_CHINH)
        .fetch_optional(&mut *kn)
        .await?;
    let (pid, tu_luc, tu_choi) = match meta {
        Some(r) => (i64::from(r.try_get::<i32, _>("pid")?), r.try_get("tu_luc")?, r.try_get("tu_choi")?),
        None => (i32::try_from(std::process::id()).unwrap_or(i32::MAX) as i64, 0.0, 0),
    };
    let dong = sqlx::query(
        "SELECT tuyen, so_yeu_cau, loi_5xx, cham, tong_ms, lon_nhat_ms FROM so_do_tuyen
         WHERE tu_luc = $1 ORDER BY tong_ms DESC, tuyen ASC",
    )
    .bind(tu_luc)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        Ok((
            r.try_get("tuyen")?,
            r.try_get("so_yeu_cau")?,
            r.try_get("loi_5xx")?,
            r.try_get("cham")?,
            r.try_get("tong_ms")?,
            r.try_get("lon_nhat_ms")?,
        ))
    })
    .collect::<crate::loi_api::Kq<Vec<_>>>()?;
    Ok((pid, tu_luc, tu_choi, dong))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn lam_tron_1_nhu_python() {
        // round(2.25, 1) = 2.2 (nửa về chẵn), round(2.35, 1) = 2.4 — f64::round cho 2.3 / 2.4
        assert_eq!(lam_tron_1(2.25), 2.2);
        assert_eq!(lam_tron_1(2.35), 2.4);
        assert_eq!(lam_tron_1(0.05), 0.1);
        assert_eq!(lam_tron_1(0.0), 0.0);
        assert_eq!(lam_tron_1(12.0), 12.0);
    }

    #[test]
    fn iso_nhu_python() {
        assert_eq!(iso(1_765_123_456.0), "2025-12-07T16:04:16+00:00");
        assert_eq!(iso(1_765_123_456.5), "2025-12-07T16:04:16.5+00:00");
        assert_eq!(iso(1_765_123_456.25), "2025-12-07T16:04:16.25+00:00");
        assert_eq!(iso(1_765_123_456.125), "2025-12-07T16:04:16.125+00:00");
        assert!(!iso(1_765_123_456.0).contains('.'));
    }

    #[test]
    fn dem_va_anh_xep_theo_tong_ms() {
        let sd = SoDo::moi();
        sd.ghi("GET /a", 200, 10.0, false);
        sd.ghi("GET /a", 500, 30.0, true);
        sd.ghi("GET /b", 200, 100.0, false);
        sd.tang_tu_choi();
        let ds = sd.anh();
        assert_eq!(ds[0].0, "GET /b");
        assert_eq!((ds[1].1.so, ds[1].1.loi_5xx, ds[1].1.cham), (2, 1, 1));
        assert_eq!(ds[1].1.tong_ms, 40.0);
        assert_eq!(ds[1].1.lon_nhat_ms, 30.0);
        assert_eq!(sd.tu_choi(), 1);
    }

    #[test]
    fn mang_ghi_giu_thu_tu_va_kep_so_lon() {
        let sd = SoDo::moi();
        sd.ghi("GET /a", 200, 10.0, false);
        sd.ghi("GET /b", 500, 30.0, true);
        let (tuyen, so, loi_5xx, cham, tong_ms, lon_nhat_ms) = mang_ghi(&sd.anh());
        assert_eq!(tuyen, ["GET /b", "GET /a"]);
        assert_eq!(so, [1, 1]);
        assert_eq!(loi_5xx, [1, 0]);
        assert_eq!(cham, [1, 0]);
        assert_eq!(tong_ms, [30.0, 10.0]);
        assert_eq!(lon_nhat_ms, [30.0, 10.0]);
        assert!(mang_ghi(&[]).0.is_empty());
    }
}
