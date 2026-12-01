//! `banin doi-ten-bang-ra-soat` (scripts/doi_ten_bang_ra_soat.py): đổi tên ra_soat.xlsx của các phiên đã có sang "Rà soát <thôn>.xlsx" /
//! "Đơn ĐKĐĐ <thôn>.xlsx" theo manifest.json của phiên — cùng tham số, dòng in (in dần từng dòng), mã thoát. Không có --dia-ban mà thư mục
//! data/ không có: bản Python ném FileNotFoundError kèm traceback → nhường (chưa in gì). Đổi tên như `Path.rename`: trên Windows không ghi
//! đè (`doi_ten_gcn::doi_file` — `MoveFileExW` không cờ; đích xuất hiện giữa lúc kiểm và lúc đổi → FileExistsError, dừng như Python).

use std::io;
use std::path::{Path, PathBuf};

use cau_hinh::phien::{TEN_BANG_CU, don_vi_phien, ten_bang_ra_soat};
use cau_hinh::{CauHinh, Kq, Loi, tep};

use crate::nhuong::{self, nhuong};
use crate::tham_so::{GiaTri, Kieu, Lenh, mot};

pub fn lenh() -> Lenh {
    Lenh {
        ten: "doi-ten-bang-ra-soat",
        mo_ta: "Đổi tên ra_soat.xlsx của các phiên sang \"Rà soát <thôn>.xlsx\" / \"Đơn ĐKĐĐ <thôn>.xlsx\".",
        tham_so: vec![
            mot(
                &["--dia-ban"],
                Kieu::Mot,
                "DIA_BAN",
                "mã địa bàn <tỉnh>/<xã> (mặc định mọi địa bàn trong data/)",
            ),
            mot(&["--data-root"], Kieu::Mot, "DATA_ROOT", "thư mục data/ (mặc định của dự án)"),
            mot(&["--chay"], Kieu::Co, "", "đổi tên thật (không có: chỉ in việc sẽ làm)"),
        ],
    }
}

/// `Path.rename`: Windows không ghi đè (đích đã có → lỗi 183 = FileExistsError như `os.rename`); nơi khác `rename(2)` như Python.
fn doi_ten(cu: &Path, moi: &Path) -> io::Result<()> {
    #[cfg(windows)]
    return crate::doi_ten_gcn::doi_file::doi_ten(cu, moi);
    #[cfg(not(windows))]
    return std::fs::rename(cu, moi);
}

/// Một việc: (tệp cũ, tệp mới | None, lý do bỏ qua)
type Viec = (PathBuf, Option<PathBuf>, String);

/// `viec_doi_ten`: việc cho mọi phiên dưới dot_dir có ra_soat.xlsx; dot_dir không đọc được → lỗi như `iterdir()` của bản Python.
fn viec_doi_ten(dot_dir: &Path) -> Kq<Vec<Viec>> {
    let mut ra = Vec::new();
    let cac = if dot_dir.is_dir() {
        tep::con_xep(dot_dir).map_err(|e| Loi::Tep(dot_dir.to_path_buf(), e))?
    } else {
        Vec::new()
    };
    for d in cac.into_iter().filter(|p| p.is_dir()) {
        let cu = d.join(TEN_BANG_CU);
        if !cu.is_file() {
            continue;
        }
        let ten = ten_bang_ra_soat(&tep::ten(&d), &don_vi_phien(&d));
        if ten == TEN_BANG_CU {
            ra.push((cu, None, "phiên không theo thôn (manifest không có don_vi)".to_string()));
        } else if d.join(&ten).exists() {
            ra.push((cu, None, format!("đã có \"{ten}\"")));
        } else if d.join(format!("~${TEN_BANG_CU}")).exists() {
            ra.push((cu, None, "bảng đang mở trong Excel — đóng rồi chạy lại".to_string()));
        } else {
            ra.push((cu, Some(d.join(ten)), String::new()));
        }
    }
    Ok(ra)
}

/// Mọi `<tỉnh>/<xã>` dưới goc có thư mục dot/ (tỉnh bắt đầu "_" bỏ qua), xếp theo chuỗi; goc không đọc được → None.
fn cac_dia_ban(goc: &Path) -> Option<Vec<String>> {
    let mut ra = Vec::new();
    for t in tep::con(goc).ok()? {
        let ten_t = tep::ten(&t);
        if !t.is_dir() || ten_t.starts_with('_') {
            continue;
        }
        for x in tep::con(&t).ok()? {
            if x.join("dot").is_dir() {
                ra.push(format!("{ten_t}/{}", tep::ten(&x)));
            }
        }
    }
    ra.sort();
    Some(ra)
}

fn chay_kq(c: &CauHinh, ts: &GiaTri) -> nhuong::Kq<u8> {
    let goc = match ts.lay("--data-root").filter(|r| !r.is_empty()) {
        Some(r) => tep::path(r),
        None => c.goc_du_lieu.join("data"),
    };
    let chay = ts.co("--chay");
    let cac_db = match ts.lay("--dia-ban").filter(|d| !d.is_empty()) {
        Some(d) => vec![d.to_string()],
        None => match cac_dia_ban(&goc) {
            Some(ds) => ds,
            None => return nhuong("thư mục data/ không đọc được (bản Python ném lỗi kèm traceback)"),
        },
    };
    let (mut doi, mut bo) = (0usize, 0usize);
    for db in &cac_db {
        for (cu, moi, ly_do) in viec_doi_ten(&goc.join(tep::path(db)).join("dot"))? {
            let ten_cu = tep::ten(&cu);
            let nhan = format!("{db}/{}", cu.parent().map(tep::ten).unwrap_or_default());
            let Some(moi) = moi else {
                bo += 1;
                println!("  – {nhan}: giữ {ten_cu} ({ly_do})");
                continue;
            };
            if chay {
                doi_ten(&cu, &moi).map_err(|e| Loi::Tep(cu.clone(), e))?;
            }
            doi += 1;
            println!("  {} {nhan}: {ten_cu} → {}", if chay { "✓" } else { "→" }, tep::ten(&moi));
        }
    }
    let nhac = if chay || doi == 0 {
        ""
    } else {
        " Thêm --chay để đổi thật."
    };
    println!("{} {doi} bảng, giữ {bo}.{nhac}", if chay { "Đã đổi" } else { "Sẽ đổi" });
    Ok(0)
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    nhuong::ket("doi-ten-bang-ra-soat", chay_kq(c, ts))
}

#[cfg(test)]
mod tests {
    use std::fs;

    use super::*;

    fn phien(goc: &Path, ma: &str, don_vi: Option<&str>) -> PathBuf {
        let d = goc.join(ma);
        fs::create_dir_all(&d).unwrap();
        let m = don_vi.map_or("{}".to_string(), |v| format!("{{\"don_vi\": \"{v}\"}}"));
        fs::write(d.join("manifest.json"), m).unwrap();
        fs::write(d.join(TEN_BANG_CU), b"x").unwrap();
        d
    }

    #[test]
    fn viec_doi_ten_theo_thon_va_bo_qua() {
        let tam = std::env::temp_dir().join(format!("banin_doi_ten_bang_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tam);
        phien(&tam, "ocr_an_duc", Some("An Đức"));
        phien(&tam, "ddk_vu_xa", Some("Vũ Xá"));
        phien(&tam, "phien_cu", None);
        let co = phien(&tam, "ocr_cho_sa", Some("Chợ Sa"));
        fs::write(co.join("Rà soát Chợ Sa.xlsx"), b"y").unwrap();
        let mo = phien(&tam, "ocr_tam_kieu", Some("Tam Kiều"));
        fs::write(mo.join("~$ra_soat.xlsx"), b"").unwrap();
        fs::create_dir_all(tam.join("ocr_khong_bang")).unwrap();
        let v = viec_doi_ten(&tam).unwrap();
        let ten: Vec<(String, Option<String>)> = v
            .iter()
            .map(|(cu, moi, _)| (tep::ten(cu.parent().unwrap()), moi.as_deref().map(tep::ten)))
            .collect();
        assert_eq!(
            ten,
            [
                ("ddk_vu_xa".to_string(), Some("Đơn ĐKĐĐ Vũ Xá.xlsx".to_string())),
                ("ocr_an_duc".to_string(), Some("Rà soát An Đức.xlsx".to_string())),
                ("ocr_cho_sa".to_string(), None),
                ("ocr_tam_kieu".to_string(), None),
                ("phien_cu".to_string(), None),
            ]
        );
        assert_eq!(v[2].2, "đã có \"Rà soát Chợ Sa.xlsx\"");
        assert!(viec_doi_ten(&tam.join("khong_co")).unwrap().is_empty());
        // đích xuất hiện sau lúc kiểm: Windows không ghi đè, báo FileExistsError như Path.rename; hai file giữ nguyên
        let (cu, moi) = (
            tam.join("ocr_an_duc").join(TEN_BANG_CU),
            tam.join("ocr_an_duc").join("Rà soát An Đức.xlsx"),
        );
        fs::write(&moi, b"moi").unwrap();
        if cfg!(windows) {
            let e = doi_ten(&cu, &moi).unwrap_err();
            assert_eq!(Loi::Tep(cu.clone(), e).ten(), "FileExistsError");
            assert_eq!(fs::read(&moi).unwrap(), b"moi");
            assert_eq!(fs::read(&cu).unwrap(), b"x");
        }
        let _ = fs::remove_dir_all(&tam);
    }
}
