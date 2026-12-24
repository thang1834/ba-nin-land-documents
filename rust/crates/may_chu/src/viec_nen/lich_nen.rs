//! `banin-may-chu lich-nen bao-cao-ngay` = `python -m trung_tam.lich_nen bao-cao-ngay`: MỘT lượt đầy đủ của lịch 23:00 Báo cáo ngày, không
//! cần luồng Python — ExecStart của banin-bao-cao-ngay.service qua vỏ `trung_tam/trien_khai/banin-lich-nen` khi `BANIN_LICH_RUST=1`
//! (`banin-van-hanh rust bat lich`). Giờ chạy do timer (`OnCalendar=*-*-* 23:00:00 Asia/Ho_Chi_Minh`, không chạy bù); timer đã bật thì luồng
//! trong banin-api thôi (`lich_nen.da_bat_timer`).
//!
//! Một lượt = `lich_bao_cao_ngay.chay_luot`:
//! 1. Khóa lượt dùng chung với bản Python ([`KHOA_LUOT`] — `pg_try_advisory_lock` số `khoa_chung.so('lich_bao_cao_ngay')`, giữ trên kết nối
//!    riêng tới hết lượt): luồng trong API, timer bản Python và bản này không chạy chồng nhau. Đang có tiến trình khác giữ → bỏ lượt (mã 0).
//! 2. Mỗi địa bàn đã khai thôn / TDP theo id: phần cập nhật như `cap_nhat_mot` ([`super::lich::mot_dia_ban`] — cùng thân với
//!    `banin-may-chu lich-bao-cao-ngay`), rồi đưa lên Google Sheet như `dong_bo_nen` khi máy chủ nối Drive (TRUNG_TAM_KHO_DRIVE_TOKEN):
//!    `kho_drive::sheet::mo::bao_cao_ngay` (khóa chung `sheet:…`, `sheet_nho`, dấu sha256). Lỗi Drive chỉ ghi một dòng như LOG.warning.
//!    Phần Sheet theo công tắc của các lượt Sheet nền: bản Rust chỉ khi `BANIN_LENH_RUST` có `drive-sheet`, không thì bản Python (`--sheet`).
//! 3. Địa bàn bản Rust nhường (tệp không còn trên đĩa, dạng chưa chắc trùng…; chưa ghi gì) → bản Python làm ngay, đúng thứ tự:
//!    `$BANIN_LICH_PYTHON -m trung_tam.lich_nen bao-cao-ngay --dia-ban <id>` (cập nhật + Sheet, in một dòng JSON kết quả). Phần Sheet nhường
//!    → `… --sheet <id>`. BANIN_LICH_PYTHON mặc định `python3` (vỏ đặt /opt/banin/venv/bin/python). Mỗi lần gọi tối đa [`HAN_PYTHON_GIAY`]
//!    giây (Drive chậm, CSDL treo…): quá thì giết tiến trình con, ghi lỗi địa bàn đó, làm tiếp địa bàn sau.
//! 4. Dòng cuối "xong x/y địa bàn" như bản Python. Câu ghi nhật ký ra stderr (journald), cùng câu với LOG của bản Python.
//!
//! Nhường cả lượt (mã 75, TRƯỚC khi ghi gì — vỏ chạy bản Python): tham số khác đúng `bao-cao-ngay`, kho tệp chưa đặt / tương đối, thiếu /
//! lạ TRUNG_TAM_DB_URL, CSDL không tới được trước địa bàn đầu tiên.

use std::path::{Path, PathBuf};
use std::process::{ExitCode, Stdio};
use std::sync::Arc;

use google::drive::Drive;
use google::{CauHinh as CauHinhHttps, Https, TokenTep};
use kho_drive::kho::Kho;
use kho_drive::sheet::{LoiSheet, mo};
use serde_json::Value;
use sqlx::PgConnection;

use super::khoa_chung::MotMinh;
use super::lich::{self, Mot};
use super::{Kq, NHUONG, Thoat};
use crate::tuyen::bao_cao_ngay::DUONG;

/// Tên khóa lượt (`lich_bao_cao_ngay.KHOA_LUOT`).
pub const KHOA_LUOT: &str = "lich_bao_cao_ngay";
/// Hạn một lần gọi bản Python (một địa bàn); `BANIN_LICH_HAN_GIAY` đặt khác (test).
pub const HAN_PYTHON_GIAY: u64 = 600;

fn han_python() -> std::time::Duration {
    std::time::Duration::from_secs(
        std::env::var("BANIN_LICH_HAN_GIAY")
            .ok()
            .and_then(|s| s.parse().ok())
            .filter(|&s| s > 0)
            .unwrap_or(HAN_PYTHON_GIAY),
    )
}

/// `lenh_rust.nhi_phan('drive-sheet')`: các lượt Sheet nền (và phần Sheet của lượt này) chạy bằng Rust — tên cách nhau dấu phẩy / khoảng trắng.
fn sheet_rust() -> bool {
    std::env::var("BANIN_LENH_RUST")
        .unwrap_or_default()
        .replace(',', " ")
        .split_whitespace()
        .any(|x| x == "drive-sheet")
}

/// `banin-may-chu lich-nen <việc>`: chỉ `bao-cao-ngay`; việc khác (so-theo-doi-sheet, phan-loai-sheet), `--help`, tham số thừa → nhường.
pub async fn chay(args: &[String]) -> ExitCode {
    match args {
        [v] if v == "bao-cao-ngay" => super::ma_thoat(luot().await),
        _ => ExitCode::from(NHUONG),
    }
}

async fn luot() -> Kq<()> {
    let goc = lich::kho_tep()?;
    let url = crate::cau_hinh::lay("TRUNG_TAM_DB_URL").ok_or(Thoat::Nhuong("thiếu TRUNG_TAM_DB_URL"))?;
    let tc = crate::cau_hinh::ket_noi_csdl(&url).map_err(|_| Thoat::Nhuong("TRUNG_TAM_DB_URL lạ"))?;
    let mut khoa = MotMinh::moi(tc, KHOA_LUOT);
    if !khoa.la_minh().await? {
        eprintln!("Báo cáo ngày tự động: lượt đang chạy ở tiến trình khác — bỏ lượt này");
        return Ok(());
    }
    let kq = cac_dia_ban(&goc, &url).await;
    khoa.nha().await;
    kq
}

async fn cac_dia_ban(goc: &Path, url: &str) -> Kq<()> {
    let (mut kn, ds) = lich::ket_noi_luot().await?;
    let token = crate::cau_hinh::lay("TRUNG_TAM_KHO_DRIVE_TOKEN").map(PathBuf::from);
    let kho = Kho::moi(goc);
    let rust_sheet = sheet_rust();
    let mut xong = 0;
    for &id in &ds {
        let mot = match lich::mot_dia_ban(&mut kn, goc, id).await {
            Mot::Nhuong(vi) => {
                eprintln!("Báo cáo ngày tự động: địa bàn id {id} để bản Python làm ({vi})");
                python_dia_ban(id).await
            }
            mot => {
                // R._co_drive: token Drive (kho tệp đã có)
                match (&mot, &token) {
                    (Mot::Xong(_), Some(tep)) if rust_sheet => len_sheet(&mut kn, url, tep, &kho, id).await,
                    (Mot::Xong(_), Some(_)) => python_sheet(id).await,
                    _ => {}
                }
                mot
            }
        };
        if matches!(mot, Mot::Xong(_)) {
            xong += 1;
        }
    }
    eprintln!("Báo cáo ngày tự động: xong {xong}/{} địa bàn", ds.len());
    Ok(())
}

/// `request.app.state.drive_kho()` (`kho_drive.tao_drive`: đọc file token mỗi lần). Dựng không được → None (bản Python làm phần Sheet).
pub(super) fn drive(tep: &Path) -> Option<Drive<TokenTep>> {
    let goc = kho_drive::goc_google().ok()?;
    let http = Https::moi(CauHinhHttps {
        goc,
        ..CauHinhHttps::default()
    })
    .ok()?;
    let token = TokenTep::doc(tep, &[kho_drive::PHAM_VI], http.clone()).ok()?;
    Some(Drive::moi(http, Arc::new(token)))
}

/// `tien_do_bao_cao_ngay.dong_bo_nen(app, id_)`: file báo cáo hiện có của địa bàn lên Google Sheet; lỗi chỉ ghi một dòng (lượt sau hay nút
/// Mở trên Google Sheets đưa lại); dạng nhường → bản Python làm phần này.
async fn len_sheet(kn: &mut PgConnection, url: &str, tep: &Path, kho: &Kho, id: i64) {
    let doc = async {
        let sha: Option<String> = sqlx::query_scalar(
            "SELECT t.sha256 FROM tep_dia_ban f JOIN tep t ON t.id = f.tep_id WHERE f.dia_ban_id = $1 AND f.duong = $2 LIMIT 1",
        )
        .bind(id)
        .bind(DUONG)
        .fetch_optional(&mut *kn)
        .await?;
        let ten_xa: Option<String> = sqlx::query_scalar("SELECT ten_xa FROM dia_ban WHERE id = $1")
            .bind(id)
            .fetch_optional(&mut *kn)
            .await?;
        Ok::<_, sqlx::Error>((sha, ten_xa.unwrap_or_default()))
    };
    let (sha, ten_xa) = match doc.await {
        Ok(x) => x,
        Err(_) => return python_sheet(id).await,
    };
    let Some(sha) = sha else {
        return;
    };
    let Some(dr) = drive(tep) else {
        eprintln!("Báo cáo ngày tự động: Google Sheet của địa bàn id {id} để bản Python làm (không dựng được Drive / token)");
        return python_sheet(id).await;
    };
    match mo::bao_cao_ngay(url, kn, &dr, kho, id, &ten_xa, DUONG, sha).await {
        Ok(_) => {}
        Err(LoiSheet::Nhuong(vi)) => {
            eprintln!("Báo cáo ngày tự động: Google Sheet của địa bàn id {id} để bản Python làm ({vi})");
            python_sheet(id).await
        }
        // chỉ lớp lỗi (phần sau có thể mang thân trả lời của Drive)
        Err(LoiSheet::Loi(s)) => eprintln!(
            "Không đưa được file Báo cáo ngày của địa bàn {id} lên Google Sheet ({})",
            s.split(':').next().unwrap_or_default()
        ),
    }
}

/// Bản Python của một phần: `$BANIN_LICH_PYTHON -m trung_tam.lich_nen bao-cao-ngay <cờ> <id>` → (mã thoát, stdout). Không chạy được → None.
async fn python(co: &str, id: i64) -> Option<(Option<i32>, Vec<u8>)> {
    let py = std::env::var("BANIN_LICH_PYTHON")
        .ok()
        .filter(|p| !p.is_empty())
        .unwrap_or_else(|| "python3".into());
    // spawn + wait_with_output, không output(): output() của tokio luôn đặt stderr thành pipe — nhật ký của bản Python mất khỏi journald
    let con = tokio::process::Command::new(&py)
        .args(["-m", "trung_tam.lich_nen", "bao-cao-ngay", co, &id.to_string()])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit())
        .kill_on_drop(true)
        .spawn();
    let con = match con {
        Ok(con) => con,
        Err(e) => {
            eprintln!("Báo cáo ngày tự động: lỗi ở địa bàn id {id} (không chạy được {py}: {:?})", e.kind());
            return None;
        }
    };
    let han = han_python();
    // quá hạn: bỏ tương lai → Child bị drop → kill_on_drop giết tiến trình con
    match tokio::time::timeout(han, con.wait_with_output()).await {
        Ok(Ok(r)) => Some((r.status.code(), r.stdout)),
        Ok(Err(e)) => {
            eprintln!("Báo cáo ngày tự động: lỗi ở địa bàn id {id} (chờ {py} hỏng: {:?})", e.kind());
            None
        }
        Err(_) => {
            eprintln!(
                "Báo cáo ngày tự động: lỗi ở địa bàn id {id} (bản Python {co} chạy quá {} giây, đã dừng)",
                han.as_secs()
            );
            None
        }
    }
}

/// Địa bàn bản Rust nhường: bản Python cập nhật + đưa lên Sheet, in `{"dia_ban_id": id, "so_thon": n | null}`.
async fn python_dia_ban(id: i64) -> Mot {
    let Some((ma, ra)) = python("--dia-ban", id).await else {
        return Mot::KhongDuoc;
    };
    match (ma, ket_qua_python(&ra, id)) {
        (Some(0), Some(mot)) => mot,
        _ => {
            eprintln!("Báo cáo ngày tự động: lỗi ở địa bàn id {id} (bản Python thoát mã {ma:?})");
            Mot::KhongDuoc
        }
    }
}

async fn python_sheet(id: i64) {
    if let Some((ma, _)) = python("--sheet", id).await
        && ma != Some(0)
    {
        eprintln!("Không đưa được file Báo cáo ngày của địa bàn {id} lên Google Sheet (bản Python thoát mã {ma:?})");
    }
}

/// Dòng JSON cuối của `lich_nen bao-cao-ngay --dia-ban <id>` → kết quả; dạng khác (khác id, so_thon không phải số tự nhiên / null) → None.
fn ket_qua_python(ra: &[u8], id: i64) -> Option<Mot> {
    let dong = String::from_utf8_lossy(ra);
    let x: Value = serde_json::from_str(dong.lines().rev().find(|d| !d.trim().is_empty())?).ok()?;
    if x.get("dia_ban_id")?.as_i64()? != id {
        return None;
    }
    match x.get("so_thon")? {
        Value::Null => Some(Mot::KhongDuoc),
        n => Some(Mot::Xong(usize::try_from(n.as_u64()?).ok()?)),
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn doc_ket_qua_cua_ban_python() {
        assert_eq!(ket_qua_python(b"{\"dia_ban_id\": 4, \"so_thon\": 2}\n", 4), Some(Mot::Xong(2)));
        assert_eq!(
            ket_qua_python(b"rac\n{\"dia_ban_id\": 4, \"so_thon\": null}\r\n\n", 4),
            Some(Mot::KhongDuoc)
        );
        for ra in [
            &b""[..],
            b"{\"dia_ban_id\": 5, \"so_thon\": 2}",
            b"{\"dia_ban_id\": 4.0, \"so_thon\": 2}",
            b"{\"dia_ban_id\": 4}",
            b"{\"dia_ban_id\": 4, \"so_thon\": -1}",
            b"{\"dia_ban_id\": 4, \"so_thon\": \"2\"}",
            b"{\"dia_ban_id\": 4, \"so_thon\": 2",
        ] {
            assert_eq!(ket_qua_python(ra, 4), None, "{}", String::from_utf8_lossy(ra));
        }
    }

    /// Cùng số khóa với `khoa_chung.so('lich_bao_cao_ngay')` của bản Python (khoa_chung.rs đã kiểm số này).
    #[test]
    fn khoa_luot_nhu_python() {
        assert_eq!(super::super::khoa_chung::so(&[KHOA_LUOT]), 4_205_228_166_114_962_964);
    }

    #[tokio::test]
    async fn tham_so_khac_thi_nhuong() {
        for a in [
            &[][..],
            &["--help"],
            &["so-theo-doi-sheet"],
            &["phan-loai-sheet"],
            &["bao-cao-ngay", "--dia-ban", "3"],
        ] {
            let a: Vec<String> = a.iter().map(|s| s.to_string()).collect();
            assert_eq!(chay(&a).await, ExitCode::from(NHUONG), "{a:?}");
        }
    }
}
