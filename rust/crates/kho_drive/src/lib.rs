//! Bản Rust của `python -m trung_tam.kho_drive dong-bo | muc-luc` (Drive giữ bản gốc kho tệp, đĩa máy chủ là bộ đệm; thư mục
//! "Bá Nin — Dữ liệu"), chạy bằng `banin-may-chu kho-drive <lệnh>`. Cùng câu in, cùng mã thoát, cùng dấu `.drive/` và cùng lệnh
//! ghi Drive với bản Python (là chuẩn). Bật qua `BANIN_LENH_RUST` có `kho-drive` — `trung_tam/kho_drive.main` gọi nhị phân này.
//!
//! Chưa chắc làm trùng thì **nhường**: thoát mã 75 trước mọi lần ghi (đĩa, Drive), không in gì — bản Python chạy cả lượt: tham số
//! không đúng dạng gọn (viết tắt, `-h`, lệnh `danh-dau-lai` / `doi-ten-he-thong`), biến cấu hình thiếu hay lạ, CSDL không tới được,
//! file token đọc hỏng, CPU không chạy được graviola, tên tệp lạ trong kho, dữ liệu CSDL dạng lạ.

mod csdl;
pub mod dong_bo;
pub mod he_thong;
pub mod kho;
pub mod muc_luc;
pub mod sheet;

use std::collections::HashSet;
use std::io::Write;
use std::path::PathBuf;
use std::sync::Arc;

use cau_hinh::json::{J, Tu, ghi};
use google::drive::Drive;
use google::{CauHinh, Goc, Https, TokenTep};

pub const MA_NHUONG: u8 = 75;
pub const PHAM_VI: &str = "https://www.googleapis.com/auth/drive.file";
const TRAN_GB_MAC_DINH: f64 = 20.0;
/// Chỉ để thử: trỏ mọi lời gọi Google về máy chủ giả — nhận đúng `http://127.0.0.1:<cổng>` / `http://localhost:<cổng>` (token không bao
/// giờ đi ra ngoài máy), giá trị khác thì nhường.
pub const BIEN_GOOGLE_THU: &str = "BANIN_GOOGLE_GOC_THU";

#[derive(Debug, PartialEq)]
enum Lenh {
    DongBo {
        tran_gb: Option<f64>,
    },
    MucLuc {
        thu: bool,
    },
    /// Lượt đồng bộ nền một loại Sheet; `in_kq`: in kết quả (test so với bản Python).
    Sheet {
        phan_loai: bool,
        in_kq: bool,
    },
}

/// Ghi lý do nhường vào `BANIN_LENH_NHUONG` (như các lệnh `banin`) rồi trả mã 75.
fn nhuong(ly_do: &str) -> u8 {
    if let Some(tep) = std::env::var_os("BANIN_LENH_NHUONG").filter(|t| !t.is_empty())
        && let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(tep)
    {
        let _ = writeln!(f, "kho-drive\t{ly_do}");
    }
    MA_NHUONG
}

/// Số thực dạng thường (`12`, `-1.5`, `.5`) — dạng khác `float()` của Python có nhận (`1e3`, `1_0`, `inf`, khoảng trắng) thì None.
fn so_thuc(s: &str) -> Option<f64> {
    let b = s.strip_prefix(['-', '+']).unwrap_or(s);
    let (nguyen, le) = b.split_once('.').unwrap_or((b, ""));
    let hop =
        (!nguyen.is_empty() || !le.is_empty()) && nguyen.bytes().all(|c| c.is_ascii_digit()) && le.bytes().all(|c| c.is_ascii_digit());
    if hop { s.parse().ok() } else { None }
}

fn doc_lenh(argv: &[String]) -> Option<Lenh> {
    let a: Vec<&str> = argv.iter().map(String::as_str).collect();
    match a.as_slice() {
        ["dong-bo"] => Some(Lenh::DongBo { tran_gb: None }),
        ["dong-bo", "--tran-gb", n] => so_thuc(n).map(|t| Lenh::DongBo { tran_gb: Some(t) }),
        ["dong-bo", x] => x
            .strip_prefix("--tran-gb=")
            .and_then(so_thuc)
            .map(|t| Lenh::DongBo { tran_gb: Some(t) }),
        ["muc-luc"] => Some(Lenh::MucLuc { thu: false }),
        ["muc-luc", "--thu"] => Some(Lenh::MucLuc { thu: true }),
        ["sheet", loai] | ["sheet", loai, "--in-ket-qua"] if matches!(*loai, "so-theo-doi" | "phan-loai") => Some(Lenh::Sheet {
            phan_loai: *loai == "phan-loai",
            in_kq: a.len() == 3,
        }),
        _ => None,
    }
}

fn bien(k: &str) -> Option<String> {
    std::env::var(k).ok().filter(|v| !v.is_empty())
}

/// Số nguyên dạng `int()` nhận gọn (biến cấu hình khác mà `CauHinh.tu_moi_truong` đọc — sai dạng thì bản Python dừng).
fn so_nguyen_gon(s: &str) -> bool {
    let t = s.trim();
    let b = t.strip_prefix(['-', '+']).unwrap_or(t);
    !b.is_empty() && b.bytes().all(|c| c.is_ascii_digit())
}

/// Gốc các lời gọi Google: thật, hay máy chủ giả của test ([`BIEN_GOOGLE_THU`]); giá trị lạ → lỗi (người gọi nhường).
pub fn goc_google() -> Result<Goc, &'static str> {
    match std::env::var(BIEN_GOOGLE_THU) {
        Err(_) => Ok(Goc::google()),
        Ok(g) => {
            let sau = g
                .strip_prefix("http://127.0.0.1:")
                .or_else(|| g.strip_prefix("http://localhost:"))
                .map(|s| s.trim_end_matches('/'));
            match sau {
                Some(cong) if !cong.is_empty() && cong.bytes().all(|c| c.is_ascii_digit()) => Ok(Goc::mot_cho(&g)),
                _ => Err("BANIN_GOOGLE_GOC_THU không phải http://127.0.0.1:<cổng>"),
            }
        }
    }
}

fn in_json(kq: &Tu) {
    let mut o = std::io::stdout().lock();
    let _ = writeln!(o, "{}", ghi(&J::Tu(kq.clone()), None, false));
    let _ = o.flush();
}

/// `{'loi': [câu]}` — bản Python in khi cả lượt dừng vì một lỗi.
fn chi_loi(dong: Vec<String>) -> Tu {
    let mut kq = Tu::default();
    kq.dat("loi", J::Ds(dong.into_iter().map(J::Chu).collect()));
    kq
}

/// `banin-may-chu kho-drive <argv>` → mã thoát.
pub async fn chay(argv: &[String]) -> u8 {
    let Some(lenh) = doc_lenh(argv) else {
        return nhuong("tham số chưa chắc đọc như argparse");
    };
    let (Some(db_url), Some(kho_tep), Some(token)) = (
        bien("TRUNG_TAM_DB_URL"),
        bien("TRUNG_TAM_KHO_TEP"),
        bien("TRUNG_TAM_KHO_DRIVE_TOKEN"),
    ) else {
        return nhuong("thiếu TRUNG_TAM_DB_URL / TRUNG_TAM_KHO_TEP / TRUNG_TAM_KHO_DRIVE_TOKEN trong biến môi trường");
    };
    for k in ["TRUNG_TAM_BAN_TOI_THIEU", "TRUNG_TAM_HAN_PHIEN_NGAY", "TRUNG_TAM_HAN_PHIEN_WEB_GIO"] {
        if bien(k).is_some_and(|v| !so_nguyen_gon(&v)) {
            return nhuong("biến cấu hình số nguyên dạng lạ");
        }
    }
    let tran_env = match bien("TRUNG_TAM_KHO_TEP_TRAN_GB") {
        None => TRAN_GB_MAC_DINH,
        Some(v) => match so_thuc(v.trim()) {
            Some(t) => t,
            None => return nhuong("TRUNG_TAM_KHO_TEP_TRAN_GB dạng lạ"),
        },
    };
    let goc = match goc_google() {
        Ok(g) => g,
        Err(ly_do) => return nhuong(ly_do),
    };
    let http = match Https::moi(CauHinh { goc, ..CauHinh::default() }) {
        Ok(h) => h,
        Err(e) => return nhuong(&format!("không dựng được HTTPS: {e}")),
    };
    let token = match TokenTep::doc(&PathBuf::from(&token), &[PHAM_VI], http.clone()) {
        Ok(t) => Arc::new(t),
        Err(_) => return nhuong("file token Drive đọc hỏng"),
    };
    let dr = Drive::moi(http, token);
    let kho = kho::Kho::moi(&kho_tep);
    let mut kn = match csdl::ket_noi(&db_url).await {
        Ok(kn) => kn,
        Err(ly_do) => return nhuong(&ly_do),
    };
    match lenh {
        Lenh::DongBo { tran_gb } => {
            let tran = tran_gb.unwrap_or(tran_env) * 1e9;
            let giu: HashSet<String> = match csdl::tep_can_giu(&mut kn).await {
                Ok(g) => g,
                Err(ly_do) => return nhuong(&ly_do),
            };
            drop(kn);
            match kho::tep_tren_dia(&kho) {
                Ok(ds) if ds.iter().all(|t| kho::la_sha(&t.sha)) => {}
                _ => return nhuong("kho trên đĩa có tên tệp lạ / đọc thư mục hỏng"),
            }
            let kq = match dong_bo::dong_bo(&kho, &dr, tran, Some(&giu)).await {
                Ok(kq) => kq,
                Err(e) => chi_loi(vec![e.dong()]),
            };
            in_json(&kq);
            0
        }
        Lenh::Sheet { phan_loai, in_kq } => {
            drop(kn);
            let kq = if phan_loai {
                sheet::phan_loai::chay(&db_url, &dr, &kho).await.map(|ds| {
                    ds.into_iter()
                        .map(|((db, dot), id)| J::Ds(vec![J::Nguyen(db), J::Chu(dot), J::from(id)]))
                        .collect::<Vec<_>>()
                })
            } else {
                let gio = (chrono::Utc::now() + chrono::TimeDelta::hours(7))
                    .format("%H:%M %d/%m/%Y")
                    .to_string();
                sheet::so_theo_doi::chay(&db_url, &dr, &gio).await.map(|ds| {
                    ds.into_iter()
                        .map(|(db, id)| J::Ds(vec![J::Nguyen(db), J::from(id)]))
                        .collect::<Vec<_>>()
                })
            };
            match kq {
                Ok(ds) => {
                    if in_kq {
                        let mut o = std::io::stdout().lock();
                        let _ = writeln!(o, "{}", ghi(&J::Ds(ds), None, false));
                    }
                    0
                }
                Err(ly_do) => nhuong(&ly_do),
            }
        }
        Lenh::MucLuc { thu } => {
            let du_lieu = match muc_luc::doc_csdl(&mut kn).await {
                Ok(d) => d,
                Err(ly_do) => return nhuong(&ly_do),
            };
            drop(kn);
            let kq = match muc_luc::dong_bo_muc_luc(&dr, &kho, &du_lieu, thu).await {
                Ok(kq) => kq,
                Err(muc_luc::Dung::Nhuong(ly_do)) => return nhuong(&ly_do),
                Err(muc_luc::Dung::Loi(e)) => chi_loi(vec![e.dong()]),
            };
            in_json(&kq);
            0
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn a(s: &str) -> Vec<String> {
        s.split_whitespace().map(String::from).collect()
    }

    #[test]
    fn doc_tham_so_gon() {
        assert_eq!(doc_lenh(&a("dong-bo")), Some(Lenh::DongBo { tran_gb: None }));
        assert_eq!(doc_lenh(&a("dong-bo --tran-gb 1.5")), Some(Lenh::DongBo { tran_gb: Some(1.5) }));
        assert_eq!(doc_lenh(&a("dong-bo --tran-gb=-2")), Some(Lenh::DongBo { tran_gb: Some(-2.0) }));
        assert_eq!(doc_lenh(&a("muc-luc --thu")), Some(Lenh::MucLuc { thu: true }));
        for x in [
            "",
            "dong-bo --tran 1",
            "dong-bo --tran-gb 1e3",
            "dong-bo --tran-gb inf",
            "muc-luc -h",
            "danh-dau-lai",
            "doi-ten-he-thong --thu",
            "muc-luc --thu --thu",
        ] {
            assert_eq!(doc_lenh(&a(x)), None, "{x}");
        }
    }

    #[test]
    fn so_thuc_chi_dang_gon() {
        assert_eq!(so_thuc("20"), Some(20.0));
        assert_eq!(so_thuc(".5"), Some(0.5));
        assert_eq!(so_thuc("3."), Some(3.0));
        assert_eq!(so_thuc("."), None);
        assert_eq!(so_thuc("1_0"), None);
        assert_eq!(so_thuc(""), None);
    }
}
