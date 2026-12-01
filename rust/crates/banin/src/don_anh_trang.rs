//! `banin don-anh-trang` (scripts/don_anh_trang.py): xóa ảnh trang `<stem>_p<n>.png` của phiên OCR cũ khi cùng thư mục có `<stem>.pdf`
//! mở được và đủ số trang — đếm trang bằng chính pdfium của `pypdfium2_raw` (`buoc_4::pdf::so_trang`). Cùng tham số, dòng in, mã thoát.
//! Quét mọi phiên trước (chưa in, chưa xóa gì) rồi mới in / xóa, nên nhường được (mã 75): cần đếm trang mà không có / không nạp được
//! pdfium, hay máy không phải Windows.

use std::path::{Path, PathBuf};
use std::sync::LazyLock;

use cau_hinh::{CauHinh, Kq, Loi, duong_dan, tep};
use regex::Regex;

use crate::nhuong::{self, nhuong};
use crate::tham_so::{DIA_BAN, GiaTri, Kieu, Lenh, mot};

pub fn lenh() -> Lenh {
    Lenh {
        ten: "don-anh-trang",
        mo_ta: "Xóa ảnh trang PNG của phiên OCR cũ (ảnh dựng lại được từ PDF)",
        tham_so: vec![
            mot(&["--dot", "--phien"], Kieu::Mot, "DOT", "mã phiên cần dọn (dot/<mã>/)"),
            mot(&["--tat-ca"], Kieu::Co, "", "dọn mọi phiên của địa bàn"),
            mot(&["--thu"], Kieu::Co, "", "chỉ liệt kê, không xóa"),
            DIA_BAN,
        ],
    }
}

pub fn kiem_tham_so(ts: &GiaTri) -> String {
    let co_dot = ts.lay("--dot").is_some_and(|d| !d.is_empty());
    if co_dot == ts.co("--tat-ca") {
        return "cần --dot <mã phiên> hoặc --tat-ca (một trong hai)".to_string();
    }
    String::new()
}

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static PNG: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^(.*)_p(\d+)\.png$").expect("mẫu viết sẵn"));

/// Một phiên: (ảnh xóa được [(png, byte)], ảnh giữ lại [(png, lý do)]).
type Quet = (Vec<(PathBuf, u64)>, Vec<(PathBuf, &'static str)>);

/// `quet`: ảnh trong dot/<mã>/ho_so/ theo mẫu `<stem>_p<n>.png`, xếp như `sorted(rglob(...))`. Đếm trang: `so_trang(pdf)` (0 = không mở
/// được), nhớ theo PDF như `_so_trang`.
fn quet(dot: &Path, so_trang: &mut dyn FnMut(&Path) -> nhuong::Kq<usize>) -> nhuong::Kq<Quet> {
    let (mut xoa, mut giu) = (Vec::new(), Vec::new());
    let ho_so = dot.join("ho_so");
    if !ho_so.is_dir() {
        return Ok((xoa, giu));
    }
    let mut cac: Vec<PathBuf> = tep::cay(&ho_so).into_iter().filter(|p| PNG.is_match(&tep::ten(p))).collect();
    cac.sort_by_key(|p| tep::khoa_sap(p));
    let mut nho: Vec<(PathBuf, usize)> = Vec::new();
    for png in cac {
        let ten = tep::ten(&png);
        let Some(m) = PNG.captures(&ten) else { continue };
        let (than, so) = (m.get(1).map_or("", |x| x.as_str()), m.get(2).map_or("", |x| x.as_str()));
        let Ok(so) = so.parse::<usize>() else {
            return nhuong("số trang trong tên ảnh không phải chữ số ASCII");
        };
        let pdf = png.with_file_name(format!("{than}.pdf"));
        if !pdf.is_file() {
            giu.push((png, "không có PDF cùng tên"));
            continue;
        }
        let n = match nho.iter().find(|(p, _)| *p == pdf) {
            Some((_, n)) => *n,
            None => {
                let n = so_trang(&pdf)?;
                nho.push((pdf, n));
                n
            }
        };
        if n < so {
            giu.push((
                png,
                if n > 0 {
                    "PDF không mở được hoặc ít trang hơn"
                } else {
                    "PDF không mở được"
                },
            ));
        } else {
            let byte = std::fs::metadata(&png).map_err(|e| Loi::Tep(png.clone(), e))?.len();
            xoa.push((png, byte));
        }
    }
    Ok((xoa, giu))
}

/// `f'{byte / 1e9:.1f}'`
fn gb(byte: u64) -> String {
    #[allow(clippy::cast_precision_loss)] // như Python: int / float
    let x = byte as f64 / 1e9;
    format!("{x:.1}")
}

#[cfg(windows)]
fn dem_trang(c: &CauHinh) -> impl FnMut(&Path) -> nhuong::Kq<usize> + '_ {
    let mut da_nap = false;
    move |pdf: &Path| {
        if !da_nap {
            let Some(tep_pdfium) = crate::buoc_4::pdf::tim(&c.goc_du_an) else {
                return nhuong("không thấy thư viện pdfium");
            };
            crate::buoc_4::pdf::nap(&tep_pdfium).map_err(nhuong::Ngung::Nhuong)?;
            da_nap = true;
        }
        match crate::buoc_4::pdf::so_trang(pdf) {
            Ok(n) => Ok(n),
            Err(crate::buoc_4::pdf::Loi::Pdf(_)) => Ok(0),
            Err(crate::buoc_4::pdf::Loi::Nhuong(l)) => nhuong(l),
        }
    }
}

#[cfg(not(windows))]
fn dem_trang(_: &CauHinh) -> impl FnMut(&Path) -> nhuong::Kq<usize> {
    |_: &Path| nhuong("đếm trang PDF bằng pdfium chỉ có trên Windows")
}

fn chay_kq(c: &mut CauHinh, ts: &GiaTri) -> nhuong::Kq<u8> {
    // `config.ap_dung_dia_ban` kiểm cả `--dot ""` ("✗ --dot: Mã phiên trống", không xóa gì) — truyền nguyên, chỉ lọc rỗng lúc chọn phiên
    let cua = c.ap_dung_dia_ban(ts.lay("--dia-ban"), ts.lay("--dot"))?;
    let dot = ts.lay("--dot").filter(|d| !d.is_empty());
    let phien = match dot {
        Some(ma) => {
            let d = duong_dan::thu_muc_dot(ma, &cua.dot)?.dot;
            if !d.is_dir() {
                return Err(Loi::Dung(format!("✗ Không có phiên {ma} ở {}", tep::chu(&cua.dot))).into());
            }
            vec![d]
        }
        None if cua.dot.is_dir() => tep::con_xep(&cua.dot)
            .map_err(|e| Loi::Tep(cua.dot.clone(), e))?
            .into_iter()
            .filter(|p| p.is_dir() && !tep::ten(p).starts_with('_'))
            .collect(),
        None => Vec::new(),
    };
    // liên kết / junction (phiên, ho_so hay bên trong): rglob của Python đi vào junction còn Rust không, hai phiên trỏ cùng đích thì bản
    // Python xóa ở phiên trước rồi phiên sau không còn gì — nhường trước khi in / xóa gì
    if phien.iter().any(|d| crate::don_cu::co_lien_ket(d)) {
        return nhuong("phiên có liên kết / junction");
    }
    let thu = ts.co("--thu");
    let mut dem = dem_trang(c);
    let mut cac = Vec::new();
    for d in phien {
        let q = quet(&d, &mut dem)?;
        cac.push((d, q));
    }
    // xóa thật: ảnh chỉ-đọc / liên kết — `remove_file` của Rust (Windows) có thể xóa được chỗ `unlink` của Python báo lỗi → nhường trước
    let khac = |p: &Path| std::fs::symlink_metadata(p).map_or(true, |m| m.file_type().is_symlink() || m.permissions().readonly());
    if !thu && cac.iter().any(|(_, (xoa, _))| xoa.iter().any(|(p, _)| khac(p))) {
        return nhuong("ảnh trang chỉ-đọc / liên kết: xóa có thể khác unlink của Python");
    }
    let (mut tong_xoa, mut tong_byte, mut tong_giu) = (0usize, 0u64, 0usize);
    for (d, (xoa, giu)) in cac {
        if xoa.is_empty() && giu.is_empty() {
            continue;
        }
        let byte: u64 = xoa.iter().map(|x| x.1).sum();
        let dau = if thu { "[thử] " } else { "" };
        println!(
            "{dau}{}: {} ảnh xóa được ({} GB), {} giữ lại",
            tep::ten(&d),
            xoa.len(),
            gb(byte),
            giu.len()
        );
        for (png, ly_do) in &giu {
            println!("   ⚠ giữ {}: {ly_do}", tep::chu(png.strip_prefix(&d).unwrap_or(png)));
        }
        if !thu {
            for (png, _) in &xoa {
                std::fs::remove_file(png).map_err(|e| Loi::Tep(png.clone(), e))?;
            }
        }
        (tong_xoa, tong_byte, tong_giu) = (tong_xoa + xoa.len(), tong_byte + byte, tong_giu + giu.len());
    }
    let nhac = if thu && tong_xoa > 0 {
        " — chạy lại không --thu để xóa"
    } else {
        ""
    };
    let dau = if thu { "Sẽ xóa" } else { "✅ Đã xóa" };
    println!("{dau} {tong_xoa} ảnh trang, {} GB; giữ lại {tong_giu}{nhac}", gb(tong_byte));
    Ok(0)
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    nhuong::ket("don-anh-trang", chay_kq(c, ts))
}
