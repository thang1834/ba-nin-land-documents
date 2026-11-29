//! Giới hạn tần suất của hai tuyến đăng nhập (`bao_mat.LopBaoMat` phần 2 — `thu`, `don`): mỗi IP tối đa [`SO_LAN`] lần trong
//! [`CUA_SO_GIAY`] giây mỗi tuyến, tính cả lần đúng lẫn lần sai, đếm ở CÙNG bảng UNLOGGED `gioi_han_dang_nhap` với bản Python (một bộ
//! đếm cho cả hai bản: đổi qua lại giữa Rust và Python không đếm lại từ đầu). Như bản Python:
//!
//! - lần đếm đi qua cổng riêng [`SO_CHO_DEM`] chỗ (chờ tối đa [`CHO_DEM`], quá thì 503 `qua_tai`) — dồn đăng nhập không chiếm hết bể kết nối
//!   của các tuyến khác; giao dịch đếm có `lock_timeout` [`HAN_KHOA_DEM`]; hết chỗ bể / chờ khóa quá hạn → 503 `qua_tai`, lỗi CSDL khác →
//!   503 `csdl_loi` (không cho qua mà không đếm);
//! - CSDL trả "bị chặn tới T" thì tiến trình nhớ (tuyến, IP) → T và tới T trả 429 ngay, không hỏi CSDL (lần bị chặn không được ghi, nên
//!   CSDL chắc chắn còn chặn tới T); bảng nhớ đầy [`TRAN_NHO_CHAN`] thì bỏ khóa hết hạn, còn đầy thì bỏ cả bảng nhớ (CSDL vẫn là chuẩn);
//! - dòng đã ra khỏi cửa sổ dọn tối đa một lần mỗi [`DON_CACH`] trong tiến trình, cùng giao dịch đếm, SKIP LOCKED.

use std::collections::HashMap;
use std::sync::{Mutex, PoisonError};
use std::time::{Duration, Instant};

use sqlx::{PgConnection, Postgres, Transaction};
use tokio::sync::Semaphore;

use crate::UngDung;

/// bao_mat.SO_LAN, CUA_SO_GIAY
pub const SO_LAN: i32 = 10;
pub const CUA_SO_GIAY: f64 = 60.0;
/// bao_mat.SO_CHO_DEM, CHO_DEM_GIAY
const SO_CHO_DEM: usize = 2;
const CHO_DEM: Duration = Duration::from_secs(5);
/// bao_mat.HAN_KHOA_DEM
const HAN_KHOA_DEM: &str = "SET LOCAL lock_timeout = '2s'";
/// bao_mat.TRAN_NHO_CHAN
const TRAN_NHO_CHAN: usize = 10_000;
/// bao_mat.DON_CACH_GIAY
const DON_CACH: Duration = Duration::from_secs(60);

static CONG: Semaphore = Semaphore::const_new(SO_CHO_DEM);
/// (tuyến, IP) → lúc hết bị chặn.
static CHAN: Mutex<Option<HashMap<(String, String), Instant>>> = Mutex::new(None);
static DON_LUC: Mutex<Option<Instant>> = Mutex::new(None);

/// Lần đếm không làm được → 503 như bản Python (`bao_mat._loi_dem`).
#[derive(Debug, PartialEq, Eq)]
pub enum KhongDem {
    /// Cổng đếm đầy, bể kết nối hết chỗ, chờ khóa dòng quá hạn: `qua_tai`.
    QuaTai,
    /// Không tới được CSDL: `csdl_loi`.
    Csdl,
}

/// Một lần gọi tuyến `tuyen` từ `ip` → 0 khi được đi tiếp (lần này đã ghi); bị chặn → số giây còn phải chờ (> 0), lần này không ghi.
pub async fn dem(app: &UngDung, tuyen: &str, ip: &str) -> Result<f64, KhongDem> {
    let khoa = (tuyen.to_string(), ip.to_string());
    if let Some(con) = con_chan(&khoa) {
        return Ok(con);
    }
    let Ok(Ok(_cho)) = tokio::time::timeout(CHO_DEM, CONG.acquire()).await else {
        return Err(KhongDem::QuaTai);
    };
    let lam_don = {
        let mut luc = DON_LUC.lock().unwrap_or_else(PoisonError::into_inner);
        let den = luc.is_none_or(|l| l.elapsed() >= DON_CACH);
        if den {
            *luc = Some(Instant::now());
        }
        den
    };
    let cho = mot_lan(app, tuyen, ip, lam_don).await.map_err(|e| {
        crate::ghi!("không đếm được lần đăng nhập · POST {tuyen} · {}", crate::loi_api::loai_csdl(&e));
        match &e {
            sqlx::Error::PoolTimedOut => KhongDem::QuaTai,
            sqlx::Error::Database(d) if d.code().as_deref() == Some("55P03") => KhongDem::QuaTai,
            _ => KhongDem::Csdl,
        }
    })?;
    if cho > 0.0 {
        nho_chan(khoa, cho);
    }
    Ok(cho)
}

fn con_chan(khoa: &(String, String)) -> Option<f64> {
    let mut chan = CHAN.lock().unwrap_or_else(PoisonError::into_inner);
    let bang = chan.as_mut()?;
    let het = *bang.get(khoa)?;
    let bay_gio = Instant::now();
    if het <= bay_gio {
        bang.remove(khoa);
        return None;
    }
    Some((het - bay_gio).as_secs_f64())
}

fn nho_chan(khoa: (String, String), cho: f64) {
    let mut chan = CHAN.lock().unwrap_or_else(PoisonError::into_inner);
    let bang = chan.get_or_insert_with(HashMap::new);
    let bay_gio = Instant::now();
    if bang.len() >= TRAN_NHO_CHAN {
        bang.retain(|_, het| *het > bay_gio);
        if bang.len() >= TRAN_NHO_CHAN {
            bang.clear();
        }
    }
    bang.insert(khoa, bay_gio + Duration::from_secs_f64(cho.min(CUA_SO_GIAY)));
}

/// Một giao dịch ngắn: khóa dòng (tuyến, IP), ghi lần này nếu còn dưới giới hạn, dọn nếu tới lượt.
async fn mot_lan(app: &UngDung, tuyen: &str, ip: &str, lam_don: bool) -> Result<f64, sqlx::Error> {
    let mut gd: Transaction<'_, Postgres> = app.be.begin().await?;
    sqlx::query(HAN_KHOA_DEM).execute(&mut *gd).await?;
    let cho = thu(&mut gd, tuyen, ip).await?;
    if lam_don {
        don(&mut gd).await?;
    }
    gd.commit().await?;
    Ok(cho)
}

/// bao_mat.thu: cửa sổ trượt — dòng giữ thời điểm các lần trong cửa sổ, khóa dòng (FOR UPDATE) tới hết giao dịch nên hai lần cùng lúc ở
/// hai tiến trình (Rust hay Python) không cùng lọt quá giới hạn. Giờ là `clock_timestamp()` của CSDL (chung mọi tiến trình), lấy một lần.
async fn thu(kn: &mut PgConnection, tuyen: &str, ip: &str) -> Result<f64, sqlx::Error> {
    // dòng vừa bị lượt dọn của tiến trình khác xóa (FOR UPDATE thấy trống sau khi chờ) thì tạo lại
    loop {
        let co = sqlx::query("SELECT 1 FROM gioi_han_dang_nhap WHERE tuyen = $1 AND ip = $2 FOR UPDATE")
            .bind(tuyen)
            .bind(ip)
            .fetch_optional(&mut *kn)
            .await?;
        if co.is_some() {
            break;
        }
        sqlx::query("INSERT INTO gioi_han_dang_nhap (tuyen, ip, luc) VALUES ($1, $2, clock_timestamp()) ON CONFLICT DO NOTHING")
            .bind(tuyen)
            .bind(ip)
            .execute(&mut *kn)
            .await?;
    }
    sqlx::query_scalar(
        "WITH a AS MATERIALIZED (SELECT clock_timestamp() AS bay),
              b AS MATERIALIZED (SELECT bay, bay - make_interval(secs => $3) AS han FROM a),
              c AS MATERIALIZED (
                SELECT b.bay, b.han, array(SELECT t FROM unnest(g.lan) WITH ORDINALITY AS u(t, i) WHERE t > b.han ORDER BY i) AS lan
                  FROM gioi_han_dang_nhap g CROSS JOIN b WHERE g.tuyen = $1 AND g.ip = $2),
              d AS (SELECT bay, han, lan, cardinality(lan) >= $4 AS chan FROM c)
         UPDATE gioi_han_dang_nhap g
            SET lan = CASE WHEN d.chan THEN d.lan ELSE d.lan || d.bay END,
                luc = CASE WHEN d.chan THEN d.lan[cardinality(d.lan)] ELSE d.bay END
           FROM d WHERE g.tuyen = $1 AND g.ip = $2
      RETURNING CASE WHEN d.chan THEN extract(epoch FROM d.lan[1] - d.han)::float8 ELSE 0 END",
    )
    .bind(tuyen)
    .bind(ip)
    .bind(CUA_SO_GIAY)
    .bind(SO_LAN)
    .fetch_one(&mut *kn)
    .await
}

/// bao_mat.don: xóa các dòng có lần cuối đã ra khỏi cửa sổ (chỉ mục trên luc); SKIP LOCKED — không chờ dòng đang có lần đếm giữ.
async fn don(kn: &mut PgConnection) -> Result<(), sqlx::Error> {
    sqlx::query(
        "DELETE FROM gioi_han_dang_nhap WHERE (tuyen, ip) IN (
           SELECT tuyen, ip FROM gioi_han_dang_nhap WHERE luc <= clock_timestamp() - make_interval(secs => $1) FOR UPDATE SKIP LOCKED)",
    )
    .bind(CUA_SO_GIAY)
    .execute(kn)
    .await?;
    Ok(())
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn nho_chan_roi_het_han() {
        let k = ("/thu/nho".to_string(), "10.9.9.9".to_string());
        assert_eq!(con_chan(&k), None);
        nho_chan(k.clone(), 30.0);
        let con = con_chan(&k).unwrap();
        assert!(con > 29.0 && con <= 30.0, "{con}");
        nho_chan(k.clone(), 0.000_001);
        std::thread::sleep(Duration::from_millis(5));
        assert_eq!(con_chan(&k), None);
    }
}
