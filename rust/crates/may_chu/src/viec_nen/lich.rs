//! Lịch 23:00 tự cập nhật Báo cáo ngày (`trung_tam/lich_bao_cao_ngay.py`): `banin-may-chu lich-bao-cao-ngay` = phần cập nhật của MỘT lượt
//! (`chay_mot_luot` trừ đưa lên Google Sheet).
//!
//! Bản Python là một luồng trong `banin-api`, chỉ tiến trình giữ khóa `nen` (`khoa_chung.MotMinh`) chạy: mỗi ngày 23:00 giờ Việt Nam, với
//! mọi địa bàn đã khai thôn (theo id), làm đúng việc của nút ▶ Cập nhật hôm nay dưới khóa của nút, nhật ký `bao_cao_ngay` không người
//! (`tu_dong`), rồi đưa bản mới lên Google Sheet của địa bàn khi máy chủ nối Drive. Giờ chạy, khóa `nen`, "một lần mỗi ngày" và "không
//! chạy bù" vẫn là của luồng Python đó: khi `BANIN_LENH_RUST` có `lich-bao-cao-ngay`, tới giờ luồng gọi lệnh này thay vì tự cập nhật
//! (`lich_bao_cao_ngay.chay_rust`), rồi tự làm phần còn lại — địa bàn bản Rust nhường, địa bàn chưa báo (lệnh chết giữa chừng), đưa lên
//! Google Sheet (cửa chưa gọi Drive). Lệnh nhường cả lượt (mã 75, chưa ghi gì) → luồng Python làm cả lượt như khi tắt.
//!
//! Mỗi địa bàn một giao dịch: `lich_su.dat(nguon='tu_dong')` (biến `banin.*`, người / email / thiết bị trống), khóa của nút
//! (`pg_advisory_xact_lock(731420021, id)`), thân "Cập nhật hôm nay" của cửa (`tuyen_ghi::bao_cao_ngay::chay`, email "tự động lúc
//! 23:00"), tệp vào kho + cây tệp (người sửa trống), nhật ký `sua` / `bao_cao_ngay` `{cap_nhat, thon, tu_dong: true}`, commit. Không cập
//! nhật được (chưa thôn nào có số liệu, file hỏng) → bỏ giao dịch, một dòng stderr như `LOG.info` / `LOG.warning` của bản Python. Dạng cửa
//! nhường (tệp không còn trên đĩa, sổ hỏng kiểu lạ…) hay lỗi CSDL trước commit → bỏ giao dịch, báo nhường địa bàn đó.
//!
//! stdout: mỗi địa bàn một dòng JSON ngay khi xong — `{"dia_ban_id": 3, "so_thon": 2}` (đã cập nhật), `{"dia_ban_id": 3, "so_thon":
//! null}` (không cập nhật được — như `cap_nhat_mot` trả None), `{"dia_ban_id": 3, "nhuong": "<lý do>"}` (bản Python làm địa bàn này).
//!
//! Phần từng địa bàn ([`mot_dia_ban`]) cũng là thân của lượt đầy đủ `banin-may-chu lich-nen bao-cao-ngay` ([`super::lich_nen`] — timer
//! banin-bao-cao-ngay, không cần luồng Python); [`lan_toi`] = `lan_toi` của bản Python (mốc của timer `OnCalendar=… 23:00:00`).

use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use chrono::{DateTime, Days, FixedOffset, TimeZone, Utc};
use serde_json::{Value, json};
use sqlx::{Connection, PgConnection};

use super::{Kq, NHUONG, Thoat};
use crate::loi_api::Loi;
use crate::tuyen::bao_cao_ngay::nguon::{self, NguonCsdl};
use crate::tuyen::bao_cao_ngay::{DUONG, DUONG_TOM_TAT, FILE_HONG, cap_xa, doc_kho_goc, sha_tep};
use crate::tuyen_ghi::bao_cao_ngay::{self as bcn, ghi_het, hom_nay, khoa};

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

/// Kết quả một địa bàn.
#[derive(Debug, PartialEq)]
pub(super) enum Mot {
    /// Đã cập nhật: số thôn có số liệu.
    Xong(usize),
    /// Không cập nhật được (cap_nhat_mot → None).
    KhongDuoc,
    /// Bản Python làm địa bàn này.
    Nhuong(&'static str),
}

/// Dòng stdout của một địa bàn.
fn dong(id: i64, mot: &Mot) -> Value {
    match mot {
        Mot::Xong(n) => json!({"dia_ban_id": id, "so_thon": n}),
        Mot::KhongDuoc => json!({"dia_ban_id": id, "so_thon": null}),
        Mot::Nhuong(vi) => json!({"dia_ban_id": id, "nhuong": vi}),
    }
}

/// `banin-may-chu lich-bao-cao-ngay` (không tham số; có tham số → nhường).
pub async fn chay(args: &[String]) -> ExitCode {
    if !args.is_empty() {
        return ExitCode::from(NHUONG);
    }
    super::ma_thoat(mot_luot().await)
}

/// Thư mục kho tệp (TRUNG_TAM_KHO_TEP). Bản Python: chưa đặt thì cảnh báo, không làm gì; KhoTep nhận cả đường dẫn tương đối — hai dạng đó
/// nhường.
pub(super) fn kho_tep() -> Kq<PathBuf> {
    crate::cau_hinh::lay("TRUNG_TAM_KHO_TEP")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .ok_or(Thoat::Nhuong("kho tệp chưa đặt hay là đường dẫn tương đối"))
}

/// Kết nối của lượt (múi giờ của phiên theo máy chủ CSDL như psycopg — như lam_viec.rs) và các địa bàn đã khai thôn / TDP theo id.
pub(super) async fn ket_noi_luot() -> Kq<(PgConnection, Vec<i64>)> {
    let mut kn = super::ket_noi().await?;
    sqlx::query("SELECT set_config('TimeZone', coalesce((SELECT split_part(x, '=', 2) FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase, unnest(s.setconfig) x WHERE d.datname = current_database() AND s.setrole = 0 AND x ILIKE 'timezone=%' LIMIT 1), current_setting('log_timezone')), false)")
        .execute(&mut kn)
        .await?;
    let ds: Vec<i64> = sqlx::query_scalar("SELECT DISTINCT dia_ban_id::bigint FROM thon ORDER BY 1")
        .fetch_all(&mut kn)
        .await?;
    Ok((kn, ds))
}

async fn mot_luot() -> Kq<()> {
    let goc = kho_tep()?;
    let (mut kn, ds) = ket_noi_luot().await?;
    let mut ra = std::io::stdout();
    for id in ds {
        let mot = mot_dia_ban(&mut kn, &goc, id).await;
        if let Mot::Nhuong(vi) = mot {
            eprintln!("Báo cáo ngày tự động: địa bàn id {id} để bản Python làm ({vi})");
        }
        let _ = writeln!(ra, "{}", dong(id, &mot)).and_then(|()| ra.flush());
    }
    Ok(())
}

/// `cap_nhat_mot(app, id_)` trừ phần đưa lên Google Sheet.
pub(super) async fn mot_dia_ban(kn: &mut PgConnection, goc: &Path, id: i64) -> Mot {
    let Ok(mut gd) = kn.begin().await else {
        return Mot::Nhuong("không mở được giao dịch");
    };
    match lam(&mut gd, goc, id).await {
        Ok(Some(n)) => match gd.commit().await {
            Ok(()) => Mot::Xong(n),
            // có thể đã ghi: không nhường nữa — như ngoại lệ ở bản Python (LOG.exception, None)
            Err(e) => {
                eprintln!(
                    "Báo cáo ngày tự động: lỗi ở địa bàn id {id} (ghi CSDL hỏng: {})",
                    super::loai_loi(&e)
                );
                Mot::KhongDuoc
            }
        },
        Ok(None) => {
            let _ = gd.rollback().await;
            Mot::KhongDuoc
        }
        Err(e) => {
            let _ = gd.rollback().await;
            Mot::Nhuong(match e {
                Loi::Nhuong(vi) => vi,
                Loi::Csdl(_) => "lỗi CSDL",
                Loi::Api { .. } => "lỗi của tuyến",
            })
        }
    }
}

/// Thân trong giao dịch → số thôn có số liệu; None = không cập nhật được (đã ghi một dòng stderr).
async fn lam(kn: &mut PgConnection, goc: &Path, id: i64) -> crate::loi_api::Kq<Option<usize>> {
    // lich_su.dat(phien, nguon='tu_dong'): người / email / thiết bị trống, lượt mới
    sqlx::query(
        "SELECT set_config('banin.nguoi_dung_id', '', true), set_config('banin.email', '', true),
                set_config('banin.thiet_bi_id', '', true), set_config('banin.nguon', 'tu_dong', true), set_config('banin.luot', $1, true),
                set_config('banin.bo_them', '', true)",
    )
    .bind(crate::tuyen_ghi::uuid4_hex()?)
    .execute(&mut *kn)
    .await?;
    khoa(&mut *kn, id).await?;
    let tho = nguon::doc(&mut *kn, id).await?;
    let (ma, ten_xa, cap) = cap_xa(&mut *kn, id).await?;
    let sha = sha_tep(&mut *kn, id, DUONG).await?;
    let sha_tt = sha_tep(&mut *kn, id, DUONG_TOM_TAT).await?;
    let (ngay, luc) = hom_nay(&mut *kn).await?;
    let kq = tokio::task::block_in_place(|| {
        let file = sha.as_deref().map(|s| doc_kho_goc(goc, s)).transpose()?;
        let tom = sha_tt.as_deref().map(|s| doc_kho_goc(goc, s)).transpose()?;
        let mut ng = NguonCsdl::dung(&tho)?;
        bcn::chay(&mut ng, file, tom.as_deref(), &ten_xa, cap, ngay, &luc, EMAIL)
    })?;
    let kq = match kq {
        Ok(kq) => kq,
        Err((loai, _)) if loai == FILE_HONG => {
            eprintln!("Báo cáo ngày tự động: không đọc được file của địa bàn {ma}");
            return Ok(None);
        }
        Err((_, cau)) => {
            eprintln!("Báo cáo ngày tự động: bỏ qua địa bàn {ma} — {cau}");
            return Ok(None);
        }
    };
    let so_thon = kq.tdp.len();
    let sau = json!({"cap_nhat": ngay.iso(), "thon": kq.tdp, "tu_dong": true});
    ghi_het(&mut *kn, None, goc, id, kq.tep).await?;
    super::nhat_ky(&mut *kn, "sua", "bao_cao_ngay", &id.to_string(), None, Some(sau), Some(id))
        .await
        .map_err(|_| Loi::Nhuong("ghi nhật ký"))?;
    Ok(Some(so_thon))
}

#[cfg(test)]
mod test {
    use super::*;

    /// Dòng stdout luồng Python đọc (lich_bao_cao_ngay.chay_rust): so_thon số / null, nhường không có so_thon.
    #[test]
    fn dong_stdout_cho_luong_python() {
        assert_eq!(dong(3, &Mot::Xong(2)), json!({"dia_ban_id": 3, "so_thon": 2}));
        assert_eq!(dong(4, &Mot::KhongDuoc), json!({"dia_ban_id": 4, "so_thon": null}));
        let n = dong(5, &Mot::Nhuong("x"));
        assert!(n.get("so_thon").is_none() && n["nhuong"] == "x" && n["dia_ban_id"] == 5);
    }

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
