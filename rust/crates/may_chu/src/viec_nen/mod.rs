//! Việc nền của máy chủ trung tâm bằng Rust (kế hoạch Rust, bước 3 — 25/11/2026): lệnh con của `banin-may-chu` thay lệnh Python chạy
//! ngoài yêu cầu API, cùng dòng lệnh, câu in, mã thoát và cùng thay đổi trong CSDL (kể cả nhật ký) như bản Python. Dòng lệnh hay dạng
//! chưa chắc làm trùng thì thoát [`NHUONG`] (75) TRƯỚC khi ghi gì (giao dịch chưa commit thì bỏ) — vỏ chạy bản Python cùng tham số.
//! - `quan-tri …` = `python -m trung_tam.quan_tri` ([`quan_tri`]); vỏ `/usr/local/bin/banin-quan-tri` (trung_tam/trien_khai/banin-quan-tri).
//! - `lam-viec …` = vòng nhận việc của `python -m trung_tam.lam_viec` ([`lam_viec`]); vỏ trung_tam/trien_khai/banin-lam-viec
//!   (ExecStart của banin-tho.service).
//! - `lich-bao-cao-ngay` = phần cập nhật một lượt của lịch 23:00 Báo cáo ngày (`lich_bao_cao_ngay.chay_mot_luot` trừ Google Sheet) — luồng
//!   Python trong banin-api gọi khi `BANIN_LENH_RUST` có `lich-bao-cao-ngay` ([`lich`]).
//! - `han-luu [--thu]` = `python -m trung_tam.han_luu [--thu]`: tự dọn theo hạn lưu (BM-13) — timer banin-han-luu vẫn chạy bản
//!   Python, lệnh này chưa nối vào lịch ([`han_luu`]).
//! - `lich-nen bao-cao-ngay` = `python -m trung_tam.lich_nen bao-cao-ngay`: cả lượt 23:00 (khóa lượt [`khoa_chung`] dùng chung với bản
//!   Python, cập nhật từng địa bàn, Google Sheet, địa bàn nhường thì gọi bản Python) — timer banin-bao-cao-ngay qua vỏ
//!   trung_tam/trien_khai/banin-lich-nen khi `BANIN_LICH_RUST=1` ([`lich_nen`]).

pub mod bao_cao;
pub mod buoc_1;
pub mod buoc_2;
pub mod doc_bia;
pub mod han_luu;
pub mod khoa_chung;
pub mod lam_viec;
pub mod lich;
pub mod lich_nen;
pub mod quan_tri;

use std::process::ExitCode;

use serde_json::Value;
use sqlx::types::Json;
use sqlx::{Connection, PgConnection};

/// Mã thoát "nhường bản Python" (như `banin` và `banin-van-hanh`).
pub const NHUONG: u8 = 75;

pub enum Thoat {
    /// Chưa ghi gì: vỏ chạy bản Python.
    Nhuong(&'static str),
    /// `raise SystemExit(câu)` của Python: câu ra stderr, mã 1.
    Dung(String),
    /// Hỏng sau khi đã gửi lệnh ghi cuối (commit): không nhường nữa (có thể đã ghi) — câu ra stderr, mã 1 như traceback của Python.
    Hong(String),
}

impl From<sqlx::Error> for Thoat {
    fn from(_: sqlx::Error) -> Self {
        Thoat::Nhuong("lỗi CSDL")
    }
}

pub type Kq<T> = Result<T, Thoat>;

/// `tao_engine(CauHinh.tu_moi_truong().db_url)`: một kết nối riêng. Thiếu cấu hình / không nối được → nhường (bản Python báo lỗi của nó).
pub async fn ket_noi() -> Kq<PgConnection> {
    let url = crate::cau_hinh::lay("TRUNG_TAM_DB_URL").ok_or(Thoat::Nhuong("thiếu TRUNG_TAM_DB_URL"))?;
    let tc = crate::cau_hinh::ket_noi_csdl(&url).map_err(|_| Thoat::Nhuong("TRUNG_TAM_DB_URL lạ"))?;
    Ok(PgConnection::connect_with(&tc.application_name("banin-viec-nen")).await?)
}

/// commit: hỏng thì không nhường nữa.
pub async fn ghi_xong(gd: sqlx::Transaction<'_, sqlx::Postgres>) -> Kq<()> {
    gd.commit()
        .await
        .map_err(|e| Thoat::Hong(format!("Ghi CSDL hỏng: {}", loai_loi(&e))))
}

fn loai_loi(e: &sqlx::Error) -> String {
    match e {
        sqlx::Error::Database(d) => format!("mã {}", d.code().unwrap_or_default()),
        sqlx::Error::Io(i) => format!("{:?}", i.kind()),
        _ => "lỗi kết nối".into(),
    }
}

/// `nhat_ky.ghi(phien, None, …)`: lệnh chạy trên máy chủ, người làm / thiết bị trống. `None` của trước / sau là JSON null như cột JSONB
/// của SQLAlchemy.
pub async fn nhat_ky(
    kn: &mut PgConnection,
    hanh_dong: &str,
    doi_tuong: &str,
    doi_tuong_id: &str,
    truoc: Option<Value>,
    sau: Option<Value>,
    dia_ban_id: Option<i64>,
) -> Kq<()> {
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES (NULL, NULL, $1, $2, $3, $4, $5, $6)",
    )
    .bind(dia_ban_id)
    .bind(hanh_dong)
    .bind(doi_tuong)
    .bind(doi_tuong_id)
    .bind(Json(truoc))
    .bind(Json(sau))
    .execute(kn)
    .await?;
    Ok(())
}

/// Kết quả của một lệnh → mã thoát (câu của [`Thoat::Dung`] / [`Thoat::Hong`] ra stderr).
pub fn ma_thoat(kq: Kq<()>) -> ExitCode {
    match kq {
        Ok(()) => ExitCode::SUCCESS,
        Err(Thoat::Nhuong(_)) => ExitCode::from(NHUONG),
        Err(Thoat::Dung(cau) | Thoat::Hong(cau)) => {
            eprintln!("{cau}");
            ExitCode::FAILURE
        }
    }
}

/// Một tùy chọn dài của argparse: có giá trị (`--x v`, `--x=v`) hay cờ (`store_true`).
pub struct Tuy {
    pub ten: &'static str,
    pub gia_tri: bool,
}

/// Dòng lệnh đã đọc: giá trị theo tên tùy chọn (không có `--`), cờ đã bật, tham số vị trí.
#[derive(Default)]
pub struct DongLenh {
    gia_tri: Vec<(&'static str, String)>,
    co: Vec<&'static str>,
    pub vi_tri: Vec<String>,
}

impl DongLenh {
    pub fn lay(&self, ten: &str) -> Option<&str> {
        self.gia_tri.iter().find(|(t, _)| *t == ten).map(|(_, v)| v.as_str())
    }

    pub fn co(&self, ten: &str) -> bool {
        self.co.contains(&ten)
    }
}

/// Đọc phần sau tên lệnh con như argparse, chỉ những dạng chắc chắn hiểu trùng: tên tùy chọn đầy đủ, mỗi tùy chọn một lần, giá trị tách
/// rời không bắt đầu bằng `-`. Còn lại (`-h`, viết tắt, `--`, lặp, thiếu / thừa tham số vị trí) → nhường: argparse in trợ giúp / báo lỗi.
pub fn doc_dong_lenh(args: &[String], tuy: &[Tuy], so_vi_tri: usize) -> Kq<DongLenh> {
    let mut d = DongLenh::default();
    let mut i = 0;
    while let Some(t) = args.get(i) {
        i += 1;
        if !t.starts_with('-') {
            d.vi_tri.push(t.clone());
            continue;
        }
        let (ten, bang) = match t.split_once('=') {
            Some((ten, v)) => (ten, Some(v)),
            None => (t.as_str(), None),
        };
        let Some(x) = ten.strip_prefix("--").and_then(|ten| tuy.iter().find(|x| x.ten == ten)) else {
            return Err(Thoat::Nhuong("tùy chọn lạ"));
        };
        if d.lay(x.ten).is_some() || d.co(x.ten) {
            return Err(Thoat::Nhuong("tùy chọn lặp"));
        }
        match (x.gia_tri, bang) {
            (false, None) => d.co.push(x.ten),
            (false, Some(_)) => return Err(Thoat::Nhuong("cờ có giá trị")),
            (true, Some(v)) => d.gia_tri.push((x.ten, v.to_string())),
            (true, None) => match args.get(i) {
                Some(v) if !v.starts_with('-') => {
                    d.gia_tri.push((x.ten, v.clone()));
                    i += 1;
                }
                _ => return Err(Thoat::Nhuong("thiếu giá trị")),
            },
        }
    }
    if d.vi_tri.len() != so_vi_tri {
        return Err(Thoat::Nhuong("số tham số vị trí"));
    }
    Ok(d)
}

#[cfg(test)]
mod test {
    use super::*;

    fn ds(x: &[&str]) -> Vec<String> {
        x.iter().map(|s| s.to_string()).collect()
    }

    const TUY: [Tuy; 2] = [
        Tuy {
            ten: "email",
            gia_tri: true,
        },
        Tuy { ten: "ca", gia_tri: false },
    ];

    #[test]
    fn dong_lenh_chac_chan() {
        let Ok(d) = doc_dong_lenh(&ds(&["--email", "a@b", "--ca"]), &TUY, 0) else {
            unreachable!()
        };
        assert_eq!((d.lay("email"), d.co("ca")), (Some("a@b"), true));
        let Ok(d) = doc_dong_lenh(&ds(&["--email=-x", "7"]), &TUY, 1) else {
            unreachable!()
        };
        assert_eq!((d.lay("email"), d.vi_tri.as_slice()), (Some("-x"), ["7".to_string()].as_slice()));
        let Ok(d) = doc_dong_lenh(&ds(&["--email="]), &TUY, 0) else {
            unreachable!()
        };
        assert_eq!(d.lay("email"), Some(""));
    }

    #[test]
    fn dong_lenh_nhuong() {
        for x in [
            &["-h"][..],
            &["--em", "a"],
            &["--email"],
            &["--email", "-x"],
            &["--email", "a", "--email", "b"],
            &["--ca=1"],
            &["--", "x"],
            &["thua"],
        ] {
            assert!(matches!(doc_dong_lenh(&ds(x), &TUY, 0), Err(Thoat::Nhuong(_))), "{x:?}");
        }
    }
}
