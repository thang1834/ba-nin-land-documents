//! Đổi tên theo kế hoạch người dùng đã duyệt (`tho_doi_ten doi`: `sua_sach`, `doi_ten_gcn.doi_ten`, `_tach_trang`, `cau_ket_qua_doi`):
//! đổi tên trong cùng thư mục không ghi đè, tách GCN của file gộp ra file riêng (pdfium của `pypdfium2_raw`, chép nguyên trang), chuyển
//! file trùng mã vào `_trung`, file gốc đã tách đủ vào `_goc`, cập nhật bộ nhớ đọc mã (mã đã duyệt `chot`), ghi một file
//! `nhat_ky_doi_ten_<giờ>.xlsx`. Mọi chỗ nhường nằm trước lần đổi tên đầu tiên ([`kiem_truoc`]); từ đó trở đi bản Rust làm trọn lượt.

use std::collections::HashMap;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

use cau_hinh::json::{J, Tu};
use chrono::Local;

use super::ke_hoach::{DOI_DUOC, Dong, Sua, THU_MUC_GOC, THU_MUC_TRUNG};
use super::kho::{self, KIEU_DOC, lay};
use super::nhat_ky::{self, COT, RONG_DOI, TIEN_TO_NHAT_KY};
use crate::buoc_4::pdf;
use crate::nhuong::{Kq, nhuong};

/// `sua_sach(sua, ten_co)`: chỉ khóa dòng của file đang có, chỉ hai trường ma / doi (None bỏ).
pub fn sua_sach(sua: &J, ten_co: &[String]) -> Kq<HashMap<String, Sua>> {
    let J::Tu(t) = sua else {
        return nhuong("file sửa không phải dict");
    };
    let mut ra = HashMap::new();
    for (khoa, s) in &t.0 {
        let J::Tu(s) = s else { continue };
        let goc = khoa.rsplit_once('|').map_or("", |x| x.0);
        if !ten_co.iter().any(|t| t == khoa || t == goc) {
            continue;
        }
        let ma = match s.lay("ma") {
            None | Some(J::Rong) => None,
            Some(J::Chu(x)) => Some(x.clone()),
            Some(J::Nguyen(n)) => Some(n.to_string()),
            Some(_) => return nhuong("mã sửa dạng lạ"),
        };
        let doi = s.lay("doi").filter(|v| !matches!(v, J::Rong)).map(J::co);
        if ma.is_some() || doi.is_some() {
            ra.insert(khoa.clone(), Sua { ma, doi });
        }
    }
    Ok(ra)
}

/// Mã lỗi Windows mà Python đổi thành PermissionError (EACCES).
fn la_quyen(e: &io::Error) -> bool {
    e.kind() == io::ErrorKind::PermissionDenied || matches!(e.raw_os_error(), Some(5 | 19 | 32 | 33 | 65 | 82 | 83 | 108 | 132 | 167))
}

/// `type(e).__name__` của OSError từ lỗi Windows.
pub fn ten_loi(e: &io::Error) -> &'static str {
    if la_quyen(e) {
        "PermissionError"
    } else {
        match e.raw_os_error() {
            Some(2 | 3) => "FileNotFoundError",
            Some(80 | 183) => "FileExistsError",
            _ => "OSError",
        }
    }
}

/// Kế hoạch cần những gì chưa chắc làm như bản Python thì nhường TRƯỚC lần đổi đầu tiên: dòng tách mà trang không liền nhau, PDF gộp
/// không mở được bằng pdfium bản Rust / có form; dòng tách cần pdfium mà máy không có.
pub fn kiem_truoc(goc_du_an: &Path, thu_muc: &Path, viec: &[&Dong]) -> Kq<()> {
    let tach: Vec<&&Dong> = viec.iter().filter(|d| d.tach).collect();
    if tach.is_empty() {
        return Ok(());
    }
    let Some(tep) = pdf::tim(goc_du_an) else {
        return nhuong("không thấy pdfium");
    };
    pdf::nap(&tep).or_else(|_| nhuong::<()>("không nạp được pdfium"))?;
    for d in tach {
        let cac: Vec<i64> = d
            .cac_trang
            .iter()
            .filter_map(|x| if let J::Nguyen(n) = x { Some(*n) } else { None })
            .collect();
        if cac.is_empty() || cac.len() != d.cac_trang.len() || cac.windows(2).any(|w| w[1] != w[0] + 1) || cac[0] < 1 {
            return nhuong("trang GCN không liền nhau");
        }
        let nguon = thu_muc.join(&d.ten);
        if nguon.is_file()
            && let Err(pdf::Loi::Nhuong(l)) = pdf::co_trang(&nguon)
        {
            return nhuong(l);
        }
    }
    Ok(())
}

/// `_tach_trang(nguon, dich, cac_trang)` → lỗi cho nhật ký ('' khi được).
fn tach_trang(nguon: &Path, dich: &Path, cac: &[J]) -> String {
    let so = |x: &J| if let J::Nguyen(n) = x { usize::try_from(*n - 1).ok() } else { None };
    let (Some(dau), Some(cuoi)) = (cac.first().and_then(so), cac.last().and_then(so)) else {
        return "không cắt được các trang này ra file mới".into();
    };
    let thu_muc = dich.parent().unwrap_or(Path::new("."));
    // mkstemp(dir=dich.parent, prefix='tach.', suffix='.tmp')
    let tam = (0..100u32)
        .map(|i| thu_muc.join(format!("tach.{}{i}.tmp", std::process::id())))
        .find(|p| fs::OpenOptions::new().write(true).create_new(true).open(p).is_ok());
    let Some(tam) = tam else {
        return "file đang mở ở chương trình khác".into();
    };
    let kq = (|| -> Result<(), String> {
        pdf::tach(nguon, dau, cuoi, &tam).map_err(|_| "không cắt được các trang này ra file mới".to_string())?;
        if dich.exists() {
            return Err("không cắt được các trang này ra file mới".into());
        }
        super::doi_file::doi_ten(&tam, dich).map_err(|e| {
            if la_quyen(&e) {
                "file đang mở ở chương trình khác"
            } else {
                "không cắt được các trang này ra file mới"
            }
            .to_string()
        })
    })();
    if tam.exists() {
        let _ = fs::remove_file(&tam);
    }
    kq.err().unwrap_or_default()
}

/// `muc_cua(kho, khoa)` cho dòng tách: (tên file, thứ tự GCN) khi khóa có dạng '<tên>|<k>' và mục có GCN thứ k.
fn gcn_cua(kho: &Tu, khoa: &str) -> Option<(String, usize)> {
    if kho.lay(khoa).is_some() {
        return None;
    }
    let (ten, k) = khoa.rsplit_once('|')?;
    let k: usize = k.parse().ok().filter(|_| k.bytes().all(|b| b.is_ascii_digit()))?;
    match lay(kho.lay(ten)?, "gcn") {
        J::Ds(d) if k < d.len() => Some((ten.to_string(), k)),
        _ => None,
    }
}

fn tu_mut<'a>(kho: &'a mut Tu, k: &str) -> Option<&'a mut Tu> {
    match kho.0.iter_mut().find(|(x, _)| x == k) {
        Some((_, J::Tu(t))) => Some(t),
        _ => None,
    }
}

/// Kết quả `doi_ten`: [(tên cũ, tên mới, lỗi)], tên file nhật ký, câu cảnh báo (DaDoiChuaGhiDu).
pub struct KqDoi {
    pub kq: Vec<(String, String, String)>,
    pub ten_nk: Option<String>,
    pub canh_bao: String,
}

/// `doi_ten(thu_muc, cac_dong)`. Err(OSError): không file nào đổi được mà ghi lỗi / thư mục không ghi được — câu `✗` của nơi gọi.
pub fn doi_ten(thu_muc: &Path, f_kho: &Path, kho: Tu, viec: &[&Dong]) -> Result<KqDoi, io::Error> {
    let bay_gio = Local::now();
    // mkstemp(dir=thu_muc, prefix='nhat_ky_doi_ten.', suffix='.tmp'): tạo trước khi đổi — thư mục không ghi được thì chưa đổi gì
    let mut tam: Option<PathBuf> = None;
    let mut loi_tao = None;
    for i in 0..100u32 {
        let p = thu_muc.join(format!("{TIEN_TO_NHAT_KY}.{}{i}.tmp", std::process::id()));
        match fs::OpenOptions::new().write(true).create_new(true).open(&p) {
            Ok(_) => {
                tam = Some(p);
                break;
            }
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {}
            Err(e) => {
                loi_tao = Some(e);
                break;
            }
        }
    }
    let Some(tam) = tam else {
        return Err(loi_tao.unwrap_or_else(|| io::Error::from(io::ErrorKind::AlreadyExists)));
    };
    let kq = lam_doi(thu_muc, f_kho, kho, viec, bay_gio, &tam);
    if tam.exists() {
        let _ = fs::remove_file(&tam);
    }
    kq
}

fn lam_doi(
    thu_muc: &Path,
    f_kho: &Path,
    mut kho: Tu,
    viec: &[&Dong],
    bay_gio: chrono::DateTime<Local>,
    tam: &Path,
) -> Result<KqDoi, io::Error> {
    // `kho`: bộ nhớ nơi gọi đã đọc + kiểm dạng lúc lập kế hoạch (bản Python đọc lại cùng file)
    let luc = bay_gio.format("%Y-%m-%d %H:%M:%S").to_string();
    let may = nhat_ky::ten_may();
    let mut kq: Vec<(String, String, String)> = Vec::new();
    let mut dong_nk: Vec<Vec<J>> = Vec::new();
    for d in viec {
        let (nguon, dich) = (thu_muc.join(&d.ten), thu_muc.join(&d.ten_moi));
        let (chuyen, tach) = (d.tinh_trang == "trung_chuyen", d.tach);
        let giu = d.giu.clone().unwrap_or_default();
        let cung_file = || match (fs::canonicalize(&nguon), fs::canonicalize(&dich)) {
            (Ok(a), Ok(b)) => a == b,
            _ => false,
        };
        let loi: String = if !nguon.is_file() {
            "không còn file này trong thư mục".into()
        } else if chuyen && !thu_muc.join(&giu).is_file() {
            format!("chưa có file {giu} giữ mã này nên chưa chuyển")
        } else if dich.exists() && (tach || !cung_file()) {
            if chuyen {
                format!("thư mục {THU_MUC_TRUNG} đã có file cùng tên")
            } else {
                "thư mục đã có file cùng tên".into()
            }
        } else if tach {
            tach_trang(&nguon, &dich, &d.cac_trang)
        } else {
            let r = (|| {
                if chuyen
                    && let Some(p) = dich.parent()
                    && !p.is_dir()
                {
                    fs::create_dir(p)?;
                }
                super::doi_file::doi_ten(&nguon, &dich)
            })();
            match r {
                Ok(()) => String::new(),
                Err(e) if la_quyen(&e) => "file đang mở ở chương trình khác".into(),
                Err(_) => "máy không cho đổi tên file".into(),
            }
        };
        if loi.is_empty() && tach {
            if let Some((ten, k)) = gcn_cua(&kho, &d.khoa) {
                let mut g = Tu::default();
                if let Some(J::Ds(ds)) = tu_mut(&mut kho, &ten)
                    .and_then(|m| m.0.iter_mut().find(|(x, _)| x == "gcn"))
                    .map(|x| &mut x.1)
                    && let Some(J::Tu(gt)) = ds.get_mut(k)
                {
                    gt.dat("da_tach", d.ten_moi.as_str());
                    gt.dat("chot", d.ma.as_str());
                    g = gt.clone();
                }
                g.dat("dau", kho::dau(&dich).unwrap_or(J::Rong));
                g.dat("kieu", KIEU_DOC);
                g.dat("trang", 1i64);
                g.dat("luc", luc.as_str());
                g.dat("so_trang", d.cac_trang.len());
                g.dat("cac_trang", J::from((1..=d.cac_trang.len()).collect::<Vec<usize>>()));
                g.bo("da_tach");
                kho.dat(&d.ten_moi, J::Tu(g));
            }
        } else if loi.is_empty()
            && let Some(i) = kho.0.iter().position(|(x, _)| *x == d.ten)
        {
            let (_, muc) = kho.0.remove(i);
            if !chuyen {
                let mut m = muc.tu().cloned().unwrap_or_default();
                m.dat("chot", d.ma.as_str());
                kho.dat(&d.ten_moi, J::Tu(m));
            }
        }
        let xong = if chuyen {
            format!("Trùng mã với {giu} — đã chuyển vào {THU_MUC_TRUNG}")
        } else if tach {
            "Đã tách ra file riêng".into()
        } else {
            "Đã đổi".into()
        };
        let ket_qua = if loi.is_empty() {
            xong
        } else {
            format!("Không {}: {loi}", if tach { "tách" } else { "đổi" })
        };
        dong_nk.push(vec![
            J::from(luc.as_str()),
            J::from(may.as_str()),
            J::from(d.ten.as_str()),
            J::from(if tach { d.trang.as_str() } else { "" }),
            J::from(d.ten_moi.as_str()),
            J::from(d.ma.as_str()),
            J::from(d.nguon),
            J::from(d.may_doc.as_str()),
            J::from(ket_qua),
        ]);
        kq.push((d.ten.clone(), d.ten_moi.clone(), loi));
    }
    // file gộp vừa tách: đủ mọi GCN → chuyển file gốc vào _goc
    let mut da_xet: Vec<&str> = Vec::new();
    for d in viec.iter().filter(|d| d.tach) {
        if da_xet.contains(&d.ten.as_str()) {
            continue;
        }
        da_xet.push(&d.ten);
        let ten = &d.ten;
        let n_gcn = match kho.lay(ten).map(|m| lay(m, "gcn")) {
            Some(J::Ds(g)) if !g.is_empty() && g.iter().all(|x| lay(x, "da_tach").co()) => g.len(),
            _ => continue,
        };
        if !thu_muc.join(ten).is_file() {
            continue;
        }
        let goc_dir = thu_muc.join(THU_MUC_GOC);
        let (than, duoi) = match ten.rfind('.') {
            Some(i) if i > 0 => (&ten[..i], &ten[i..]),
            _ => (ten.as_str(), ""),
        };
        let (mut ten_goc, mut so) = (ten.clone(), 2);
        while goc_dir.join(&ten_goc).exists() {
            ten_goc = format!("{than} ({so}){duoi}");
            so += 1;
        }
        let r = (|| {
            if !goc_dir.is_dir() {
                fs::create_dir(&goc_dir)?;
            }
            super::doi_file::doi_ten(&thu_muc.join(ten), &goc_dir.join(&ten_goc))
        })();
        let loi = match r {
            Ok(()) => {
                kho.bo(ten);
                String::new()
            }
            Err(e) if la_quyen(&e) => "file đang mở ở chương trình khác".into(),
            Err(_) => "máy không cho chuyển file".into(),
        };
        let ket_qua = if loi.is_empty() {
            format!("Đã tách đủ {n_gcn} GCN — file gốc chuyển vào {THU_MUC_GOC}")
        } else {
            format!("Đã tách đủ {n_gcn} GCN nhưng không chuyển được file gốc: {loi}")
        };
        let moi = format!("{THU_MUC_GOC}/{ten_goc}");
        dong_nk.push(vec![
            J::from(luc.as_str()),
            J::from(may.as_str()),
            J::from(ten.as_str()),
            J::from(""),
            J::from(moi.as_str()),
            J::from(""),
            J::from(""),
            J::from(""),
            J::from(ket_qua),
        ]);
        kq.push((ten.clone(), moi, loi));
    }
    let da_doi = kq.iter().filter(|k| k.2.is_empty()).count();
    let mut thieu: Vec<&str> = Vec::new();
    let mut loi_dau: Option<io::Error> = None;
    if let Err(e) = kho::luu_kho_nho(f_kho, &kho) {
        thieu.push("bộ nhớ mã đã duyệt (lần đọc sau máy sẽ đề xuất lại mã máy đọc cho các file vừa đổi)");
        loi_dau = Some(e);
    }
    let mut ten_nk = None;
    let ghi = (|| -> Result<String, io::Error> {
        let b = nhat_ky::so_nhat_ky(&COT, &RONG_DOI, &dong_nk).map_err(|_| io::Error::other("xlsx"))?;
        fs::write(tam, b)?;
        let ten = nhat_ky::ten_chua_co(thu_muc, &format!("{TIEN_TO_NHAT_KY}_{}", bay_gio.format("%Y%m%d_%H%M%S")));
        fs::rename(tam, thu_muc.join(&ten))?;
        Ok(ten)
    })();
    match ghi {
        Ok(t) => ten_nk = Some(t),
        Err(e) => {
            thieu.push("file nhật ký của lần này");
            loi_dau = loi_dau.or(Some(e));
        }
    }
    let mut canh_bao = String::new();
    if !thieu.is_empty() {
        if da_doi == 0 {
            return Err(loi_dau.unwrap_or_else(|| io::Error::other("ghi")));
        }
        canh_bao = format!(
            "Đã đổi tên {da_doi} file nhưng chưa ghi được {} — thư mục / ổ đĩa không ghi được (đầy, chỉ đọc, file đang mở)",
            thieu.join(" và ")
        );
    }
    Ok(KqDoi { kq, ten_nk, canh_bao })
}

/// `cau_ket_qua_doi(kh, kq, ten_nk, canh_bao)` → (thanh_cong, loi).
pub fn cau_ket_qua_doi(kh: &[Dong], k: &KqDoi) -> (String, Vec<String>) {
    let cap_tach: Vec<(&str, &str)> = kh.iter().filter(|d| d.tach).map(|d| (d.ten.as_str(), d.ten_moi.as_str())).collect();
    let la_tach = |cu: &str, moi: &str| cap_tach.contains(&(cu, moi));
    let xong: Vec<&(String, String, String)> = k.kq.iter().filter(|x| x.2.is_empty()).collect();
    let trung = format!("{THU_MUC_TRUNG}/");
    let goc_d = format!("{THU_MUC_GOC}/");
    let chuyen = xong.iter().filter(|x| x.1.starts_with(&trung)).count();
    let goc = xong.iter().filter(|x| x.1.starts_with(&goc_d)).count();
    let tach = xong.iter().filter(|x| la_tach(&x.0, &x.1)).count();
    let doi = xong.len() as i64 - chuyen as i64 - goc as i64 - tach as i64;
    let mut phan: Vec<String> = if doi != 0 || tach == 0 {
        vec![format!("Đã đổi tên {doi} file")]
    } else {
        Vec::new()
    };
    if tach > 0 {
        let mut c = format!("{} {tach} GCN ra file riêng", if phan.is_empty() { "Đã tách" } else { "tách" });
        if goc > 0 {
            c += &format!(" (chuyển {goc} file gốc đã tách đủ vào thư mục {THU_MUC_GOC})");
        }
        phan.push(c);
    }
    if chuyen > 0 {
        phan.push(format!("chuyển {chuyen} file trùng mã vào thư mục {THU_MUC_TRUNG}"));
    }
    let thanh_cong = if xong.is_empty() {
        String::new()
    } else {
        phan.join(", ")
            + &k.ten_nk
                .as_ref()
                .map_or_else(|| ".".to_string(), |t| format!(" — nhật ký của lần này: {t}."))
    };
    let loi =
        k.kq.iter()
            .filter(|x| !x.2.is_empty())
            .map(|(cu, moi, ly_do)| {
                let v = if la_tach(cu, moi) {
                    "tách"
                } else if moi.starts_with(&goc_d) {
                    "chuyển"
                } else {
                    "đổi"
                };
                format!("Không {v} được {cu} → {moi}: {ly_do}.")
            })
            .collect();
    (thanh_cong, loi)
}

/// `viec` của `doi_ten`: dòng tick và được đổi, đổi tên trước, tách sau, chuyển `_trung` cuối (sắp ổn định).
pub fn viec_cua(kh: &[Dong]) -> Vec<&Dong> {
    let mut v: Vec<&Dong> = kh.iter().filter(|d| d.doi && DOI_DUOC.contains(&d.tinh_trang)).collect();
    v.sort_by_key(|d| if d.tinh_trang == "trung_chuyen" { 2 } else { u8::from(d.tach) });
    v
}
