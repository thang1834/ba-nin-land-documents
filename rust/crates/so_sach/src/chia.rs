//! Chia bảng rà soát cho nhiều người và đọc bảng trả về (phần đọc ghi xlsx / ZIP của ui/core/chia_gop_ra_soat.py). So ba chiều làm ở nơi
//! khác; [`ghi_gop`] nhận kết quả đã chọn.
//!
//! Mới cho nhóm A (trung_tam/chia_gop.py): [`cac_lan_chia`], [`ke_hoach_zip`], [`danh_dau_da_gop`], [`ung_vien_goc`],
//! [`doc_bang_tra_ve`].

use std::collections::BTreeSet;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use cau_hinh::duong_dan::Phien;
use cau_hinh::json::{self, J, Tu as TuJ};
use cau_hinh::tep as ct;
use chrono::{Datelike, NaiveDate, NaiveDateTime, Timelike};
use loi::gia::Tu;
use loi::ma::ten_thu_muc_ho_so;
use loi::py;
use sha2::{Digest, Sha256};
use xlsx::{Doi, GiaTri, chu_cot};
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipWriter};

use crate::gia::chu_o;
use crate::ra_soat::{self, SHEET};
use crate::{Kq, Loi, gia_tri_loi, khoa_loi, loi_tep, ten, tep};

pub const TAB_CHIA: &str = "_CHIA";
pub const THU_MUC: &str = "chia";
pub const TEP_GOC: &str = "goc.xlsx";
pub const TEP_CHIA: &str = "chia.json";

/// Câu `ValueError` của `chia_gop.doc_bang_tra_ve` khi không đọc được bảng trả về.
pub const CAU_KHONG_DOC_DUOC: &str = "không đọc được — không phải bảng rà soát (thiếu tab Rà soát / cột ID dòng) hoặc file hỏng";

/// Khóa bản gốc "bảng chính hiện tại" của `base_candidates` (`chia_gop_ra_soat.MAIN_SOURCE`, bản `loi` giữ hằng này riêng).
pub const NGUON_CHINH: &str = "chinh";

/// `loc_bang`: chép bảng `nguon` sang `dich`, tab Rà soát chỉ còn dòng của các mã `mas` (giữ định dạng, ô vàng, tab phụ), thêm tab ẩn
/// `_CHIA` (A1 = JSON `dau`, từ A2 mỗi ô một mã) → số dòng còn lại.
pub fn loc_bang(nguon: &Path, dich: &Path, mas: &BTreeSet<String>, dau: &J) -> Kq<usize> {
    let mut so = ra_soat::mo_ghi(nguon)?;
    let Some(i) = so.vi_tri(SHEET) else {
        return khoa_loi(format!("Worksheet {SHEET} does not exist."));
    };
    let (ws, _) = so.sua(i)?;
    let hm = ra_soat::doc::tieu_de_cot(ws, false)?;
    let Some(cm) = ra_soat::doc::cot_cua(&hm, "Mã hồ sơ") else {
        return khoa_loi("Mã hồ sơ".to_string());
    };
    let cuoi = ws.dong_cuoi();
    // bản Python: `_mo_ghi` (iter_rows từ dòng 2) và `_header_map` (ws[1]) tạo ô trống tới cột cuối ở mọi dòng, nên `ws.max_column` sau
    // khi xóa dòng vẫn là cột cuối lúc trước (ô xa nhất có thể nằm ở dòng bị xóa)
    let cot_truoc = ws.cot_cuoi();
    let mut bo = Vec::new();
    for r in 2..=cuoi {
        if !mas.contains(&chu_o(&ws.gia_tri(r, cm)?)?) {
            bo.push(r);
        }
    }
    let con = (cuoi as usize).saturating_sub(1 + bo.len());
    let mut khuc: Vec<(u32, u32)> = Vec::new();
    for r in bo {
        match khuc.last_mut() {
            Some(k) if k.0 + k.1 == r => k.1 += 1,
            _ => khuc.push((r, 1)),
        }
    }
    for (r, n) in khuc.into_iter().rev() {
        ws.xoa_dong(r, n)?;
    }
    if ws.khoi("autoFilter").and_then(|t| t.lay("ref")).is_some_and(|r| !r.is_empty()) {
        ws.loc(&format!("A1:{}{}", chu_cot(cot_truoc), 2.max(con + 1)));
    }
    if let Some(j) = so.vi_tri(TAB_CHIA) {
        so.xoa_sheet(j)?;
    }
    let j = so.them_sheet(TAB_CHIA, None)?;
    {
        let (ws, k) = so.sua(j)?;
        ws.dat(k, 1, 1, GiaTri::tu_chu(&json::ghi(dau, None, false))?)?;
        for (r, m) in (2..).zip(mas) {
            ws.dat(k, r, 1, GiaTri::chu_thuan(m)?)?;
            ws.doi_kieu(k, r, 1, &Doi::default().dang_so("@"))?;
        }
    }
    so.dat_trang_thai(j, "hidden")?;
    so.tinh_lai_mac_dinh();
    let b = so.xong()?;
    fs::write(dich, b).map_err(loi_tep(dich))?;
    Ok(con)
}

/// `doc_dau_chia`: tab ẩn `_CHIA` → {id, phien, nguoi, luc, bang, ma: [mã]}; không có tab / tab hỏng / không mở được → None.
pub fn doc_dau_chia(path: &Path) -> Kq<Option<J>> {
    if tep::kiem_duoi(path).is_err() {
        return Ok(None);
    }
    let Ok(b) = fs::read(path) else { return Ok(None) };
    doc_dau_chia_byte(&b)
}

/// Như [`doc_dau_chia`] với byte của file (bảng trả về nhận qua thân yêu cầu, không có đường dẫn).
fn doc_dau_chia_byte(b: &[u8]) -> Kq<Option<J>> {
    let mut so = match tep::mo(b.to_vec()) {
        Ok(so) => so,
        Err(Loi::KhongChac(s)) => return Err(Loi::KhongChac(s)),
        Err(_) => return Ok(None),
    };
    let Some(i) = so.vi_tri(TAB_CHIA) else { return Ok(None) };
    let hang: Vec<GiaTri> = so
        .dong_ro(i, 1, false)?
        .into_iter()
        .map(|r| r.into_iter().next().unwrap_or_default())
        .collect();
    let Some(GiaTri::Chu(dau)) = hang.first() else {
        return Ok(None);
    };
    let Ok(J::Tu(mut dau)) = json::doc(dau) else { return Ok(None) };
    if !dau.lay("id").is_some_and(J::co) {
        return Ok(None);
    }
    let ma = hang.iter().skip(1).filter(|v| !v.trong()).map(chu_o).collect::<Kq<Vec<_>>>()?;
    dau.dat("ma", J::from(ma));
    Ok(Some(J::Tu(dau)))
}

/// `chia_gop.doc_bang_tra_ve`: nội dung một file .xlsx trả về → (dòng `read_review(full=True)`, đầu chia | None). Không đọc được →
/// ValueError (`CAU_KHONG_DOC_DUOC`, như bản Python bọc mọi lỗi của `read_review`).
pub fn doc_bang_tra_ve(du_lieu: &[u8]) -> Kq<(Vec<Tu>, Option<J>)> {
    let loi = || Loi::Py(cau_hinh::Loi::GiaTri(CAU_KHONG_DOC_DUOC.to_string()));
    let dong = ra_soat::doc::doc_byte(du_lieu.to_vec(), "bang.xlsx", true).map_err(|_| loi())?;
    let dau = doc_dau_chia_byte(du_lieu).map_err(|_| loi())?;
    Ok((dong, dau))
}

/// `_kiem_giao`: [(tên, [mã])] → [(tên, tên file an toàn, [mã])]; sai → ValueError (câu cho người dùng).
fn kiem_giao(giao: &[(String, Vec<String>)], ma_bang: &BTreeSet<String>) -> Kq<Vec<(String, String, Vec<String>)>> {
    let (mut kq, mut da_ten, mut da_ma) = (Vec::new(), BTreeSet::new(), Vec::<(String, String)>::new());
    for (ten, ma) in giao {
        let ten = py::noi_tu(ten);
        let tep = ten_thu_muc_ho_so(&ten);
        if ten.is_empty() || tep.is_empty() {
            return gia_tri_loi("Tên người nhận còn trống — gõ tên từng người.".to_string());
        }
        if !da_ten.insert(py::casefold(&tep)) {
            return gia_tri_loi(format!("Tên người nhận \"{ten}\" bị trùng — mỗi người một tên khác nhau."));
        }
        let mut ds: Vec<String> = Vec::new();
        for m in ma {
            if !ds.contains(m) {
                ds.push(m.clone());
            }
        }
        if ds.is_empty() {
            return gia_tri_loi(format!(
                "{ten} chưa được giao hồ sơ nào — giao ít nhất một hồ sơ hoặc bỏ người này."
            ));
        }
        for m in &ds {
            if !ma_bang.contains(m) {
                return gia_tri_loi(format!("Hồ sơ {m} không có trong bảng rà soát — bấm ↻ Đọc lại rồi chia lại."));
            }
            if let Some((_, ai)) = da_ma.iter().find(|x| x.0 == *m) {
                return gia_tri_loi(format!("Hồ sơ {m} đang giao cho cả {ai} và {ten} — mỗi hồ sơ chỉ giao một người."));
            }
            da_ma.push((m.clone(), ten.clone()));
        }
        kq.push((ten, tep, ds));
    }
    if kq.is_empty() {
        return gia_tri_loi("Chưa giao hồ sơ cho ai.".to_string());
    }
    Ok(kq)
}

/// Một file vào ZIP không nén, giờ sửa theo giờ máy như zipfile.
fn them_zip(z: &mut ZipWriter<fs::File>, f: &Path, ten: &str) -> Kq<()> {
    let m = fs::metadata(f).map_err(loi_tep(f))?;
    let gio = ct::gio_may(m.modified().map_err(loi_tep(f))?);
    let luc = (|| -> Option<zip::DateTime> {
        let n = |x: u32| u8::try_from(x).ok();
        zip::DateTime::from_date_and_time(
            u16::try_from(gio.year()).ok()?,
            n(gio.month())?,
            n(gio.day())?,
            n(gio.hour())?,
            n(gio.minute())?,
            n(gio.second())?,
        )
        .ok()
    })();
    let Some(luc) = luc else {
        return crate::khong_chac("giờ sửa file ngoài khoảng ZIP nhận");
    };
    let tuy = SimpleFileOptions::default()
        .compression_method(CompressionMethod::Stored)
        .last_modified_time(luc)
        .large_file(m.len() >= 0xFFFF_FFFF);
    z.start_file(ten, tuy).map_err(|e| Loi::KhongChac(format!("ZIP: {e}")))?;
    let mut doc = fs::File::open(f).map_err(loi_tep(f))?;
    io::copy(&mut doc, z).map_err(loi_tep(f))?;
    Ok(())
}

/// `chia_phien`: chia bảng `bang` của phiên cho từng người → (nội dung chia.json, thư mục lần chia). ValueError khi giao sai.
pub fn chia_phien(
    td: &Phien,
    bang: &Path,
    phien: &str,
    giao: &[(String, Vec<String>)],
    tien_to_zip: &str,
    luc: NaiveDateTime,
) -> Kq<(J, PathBuf)> {
    let rows = ra_soat::doc(bang, false)?;
    let ma_bang: BTreeSet<String> = rows
        .iter()
        .map(|r| r.lay("_ma_ho_so").and_then(loi::gia::V::chu).unwrap_or_default().to_string())
        .collect();
    let ds = kiem_giao(giao, &ma_bang)?;
    let ma_chia = luc.format("%Y%m%d_%H%M%S").to_string();
    let goc = td.dot.join(THU_MUC);
    let mut d = goc.join(&ma_chia);
    let mut n = 1;
    while d.exists() {
        n += 1;
        d = goc.join(format!("{ma_chia}_{n}"));
    }
    let ma_chia = ten(&d);
    fs::create_dir_all(&d).map_err(loi_tep(&d))?;
    tep::chep(bang, &d.join(TEP_GOC))?;
    let tien_to = tien_to_zip.trim_matches('/');
    let luc_iso = luc.format("%Y-%m-%dT%H:%M:%S").to_string();
    let ten_bang = ten(bang);
    let mut nguoi = Vec::new();
    for (ten_nguoi, tep_nguoi, ma) in ds {
        let tam = d.join(format!("_{tep_nguoi}.xlsx.tmp"));
        let mut dau = TuJ::default();
        dau.dat("id", ma_chia.as_str());
        dau.dat("phien", phien);
        dau.dat("nguoi", ten_nguoi.as_str());
        dau.dat("luc", luc_iso.as_str());
        dau.dat("bang", ten_bang.as_str());
        let mas: BTreeSet<String> = ma.iter().cloned().collect();
        let ten_zip = format!("{phien}__{tep_nguoi}.zip");
        let mut thieu = Vec::new();
        let kq = (|| -> Kq<usize> {
            let so_dong = loc_bang(bang, &tam, &mas, &J::Tu(dau))?;
            let p = d.join(&ten_zip);
            let mut z = ZipWriter::new(fs::File::create(&p).map_err(loi_tep(&p))?);
            them_zip(&mut z, &tam, &format!("{tien_to}/{ten_bang}"))?;
            for x in [&td.manifest, &td.tong_ket] {
                if x.is_file() {
                    them_zip(&mut z, x, &format!("{tien_to}/{}", ten(x)))?;
                }
            }
            for m in &ma {
                let hs = td.ho_so.join(ten_thu_muc_ho_so(m));
                if !hs.is_dir() {
                    thieu.push(m.clone());
                    continue;
                }
                let mut tep_hs: Vec<PathBuf> = ct::cay(&hs).into_iter().filter(|p| p.is_file()).collect();
                tep_hs.sort_by_cached_key(|p| ct::khoa_sap(p));
                for f in tep_hs {
                    them_zip(&mut z, &f, &format!("{tien_to}/ho_so/{}", ct::tuong_doi(&f, &td.ho_so)))?;
                }
            }
            z.finish().map_err(|e| Loi::KhongChac(format!("ZIP: {e}")))?;
            Ok(so_dong)
        })();
        let _ = fs::remove_file(&tam);
        let mut x = TuJ::default();
        x.dat("ten", ten_nguoi.as_str());
        x.dat("ma", J::from(ma));
        x.dat("so_dong", kq?);
        x.dat("zip", ten_zip);
        x.dat("thieu_ho_so", J::from(thieu));
        x.dat("gop", J::Rong);
        nguoi.push(J::Tu(x));
    }
    let mut kq = TuJ::default();
    kq.dat("id", ma_chia.as_str());
    kq.dat("phien", phien);
    kq.dat("luc", luc_iso);
    kq.dat("bang", ten_bang);
    kq.dat("nguoi", J::Ds(nguoi));
    let kq = J::Tu(kq);
    ct::ghi_chu(&d.join(TEP_CHIA), &json::ghi(&kq, Some(1), false)).map_err(Loi::Py)?;
    Ok((kq, d))
}

/// Giờ Việt Nam hiện tại không có phần lẻ giây: bản máy chủ Python `chia_gop._bay_gio` ghim GIO_VN (+07),
/// không theo múi giờ máy chạy (máy CI hosted là UTC — Kiểm tổng #737 lệch đúng 7 giờ).
pub fn bay_gio() -> NaiveDateTime {
    let t = chrono::Utc::now().naive_utc() + chrono::Duration::hours(7);
    t.with_nanosecond(0).unwrap_or(t)
}

/// sha256 của byte, chữ thường hex (như `tep/chia.rs` của `may_chu`).
fn sha256(b: &[u8]) -> String {
    Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

/// `chia_gop.cac_lan_chia`: các lần chia của phiên (nội dung `chia.json` trong `dot/<phiên>/chia/`, mới nhất trước), mỗi lần thêm
/// `_goc`: sha256 của `goc.xlsx` | null. Thư mục chia không có → rỗng; `chia.json` hỏng / không phải dict → bỏ lần chia đó.
pub fn cac_lan_chia(td: &Phien) -> Kq<Vec<J>> {
    let goc = td.dot.join(THU_MUC);
    let Ok(ds) = fs::read_dir(&goc) else { return Ok(Vec::new()) };
    let mut tep: Vec<PathBuf> = Vec::new();
    for e in ds.flatten() {
        let f = e.path().join(TEP_CHIA);
        if f.is_file() {
            tep.push(f);
        }
    }
    tep.sort_by(|a, b| b.cmp(a));
    let mut kq = Vec::new();
    for f in tep {
        let Ok(chu) = fs::read_to_string(&f) else { continue };
        let Ok(J::Tu(mut c)) = json::doc(&chu) else { continue };
        let goc_xlsx = f.parent().map(|p| p.join(TEP_GOC)).unwrap_or_default();
        let goc_sha = fs::read(&goc_xlsx).ok().map(|b| sha256(&b));
        c.dat("_goc", goc_sha);
        kq.push(J::Tu(c));
    }
    Ok(kq)
}

/// `chia_gop_ra_soat.display_time`: giờ ISO (`2026-11-16T12:00:00`, cả dạng chỉ ngày) → `16/11/2026 12:00`; lạ → giữ nguyên chữ.
fn gio_hien(iso: Option<&J>) -> String {
    let Some(s) = iso.and_then(J::chu) else { return String::new() };
    for fmt in ["%Y-%m-%dT%H:%M:%S%.f", "%Y-%m-%dT%H:%M:%S"] {
        if let Ok(n) = NaiveDateTime::parse_from_str(s, fmt) {
            return n.format("%d/%m/%Y %H:%M").to_string();
        }
    }
    if let Ok(d) = NaiveDate::parse_from_str(s, "%Y-%m-%d") {
        return d.format("%d/%m/%Y 00:00").to_string();
    }
    s.to_string()
}

/// `chia_gop.ung_vien_goc`: bản gốc chọn được cho bảng trả về không có tab `_CHIA` — bảng chính hiện tại (so thẳng hai bảng) + bảng
/// lúc chia của từng lần chia (chỉ lần còn `goc.xlsx`). Không có bản sao lưu như bản trên máy: máy chủ không giữ thư mục sao lưu.
pub fn ung_vien_goc(lan_chia: &[J]) -> Kq<Vec<J>> {
    let mut ra = Vec::new();
    let mut chinh = TuJ::default();
    chinh.dat("khoa", NGUON_CHINH);
    chinh.dat("nhan", "Bảng chính hiện tại (so thẳng hai bảng)");
    ra.push(J::Tu(chinh));
    for c in lan_chia {
        if !matches!(c.lay("_goc"), Some(J::Chu(s)) if !s.is_empty()) {
            continue;
        }
        let Some(id) = c.lay("id").and_then(J::chu) else { continue };
        let mut d = TuJ::default();
        d.dat("khoa", format!("chia:{id}"));
        d.dat("nhan", format!("Bảng lúc chia {}", gio_hien(c.lay("luc"))));
        ra.push(J::Tu(d));
    }
    Ok(ra)
}

/// `chia_gop.danh_dau_da_gop`: ghi giờ gộp (`luc`, giờ ISO không phần lẻ giây) vào `chia.json` của các phần vừa gộp.
/// `da_gop`: {(mã lần chia, tên phần)}. File không có / JSON hỏng → bỏ qua; chỉ ghi lại file có phần đổi giờ gộp.
pub fn danh_dau_da_gop(td: &Phien, da_gop: &BTreeSet<(String, String)>, luc: NaiveDateTime) -> Kq<()> {
    let luc = luc.format("%Y-%m-%dT%H:%M:%S").to_string();
    let da_xem: BTreeSet<&str> = da_gop.iter().map(|(m, _)| m.as_str()).collect();
    for ma_chia in da_xem {
        let f = td.dot.join(THU_MUC).join(ma_chia).join(TEP_CHIA);
        let Ok(chu) = fs::read_to_string(&f) else { continue };
        let Ok(J::Tu(mut c)) = json::doc(&chu) else { continue };
        let Some((_, J::Ds(nguoi))) = c.0.iter_mut().find(|(k, _)| k.as_str() == "nguoi") else {
            continue;
        };
        let mut doi = false;
        for ng in nguoi.iter_mut() {
            let J::Tu(t) = ng else { continue };
            let ten = t.lay("ten").and_then(J::chu).unwrap_or("");
            if da_gop.contains(&(ma_chia.to_string(), ten.to_string())) {
                t.dat("gop", luc.as_str());
                doi = true;
            }
        }
        if !doi {
            continue;
        }
        c.bo("_goc");
        ct::ghi_chu(&f, &json::ghi(&J::Tu(c), Some(1), false)).map_err(Loi::Py)?;
    }
    Ok(())
}

/// Thư mục tạm riêng cho một lần lọc bảng, dọn sau khi xong (như `tep::tao_tam`).
fn thu_muc_tam() -> Kq<PathBuf> {
    let goc = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_nanos());
    for lan in 0..100u128 {
        let so = (goc ^ (u128::from(std::process::id()) << 64)).wrapping_add(lan * 7919);
        let tam = std::env::temp_dir().join(format!("banin_chia_{:x}", so & 0xffff_ffff_ffff));
        match fs::create_dir(&tam) {
            Ok(()) => return Ok(tam),
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {}
            Err(e) => return Err(loi_tep(&tam)(e)),
        }
    }
    crate::khong_chac("không tạo được thư mục tạm")
}

/// `ingest.safe_stem`: mã hồ sơ → tên file an toàn (`"AA 00100007"` → `"AA_00100007"`).
fn an_toan_ten_tep(ma: &str) -> String {
    let mut ra = String::new();
    let mut gach = false;
    for c in ma.chars() {
        if matches!(c, '\\' | '/' | ':' | '*' | '?' | '"' | '<' | '>' | '|') || c.is_whitespace() {
            gach = true;
        } else {
            if gach && !ra.is_empty() {
                ra.push('_');
            }
            gach = false;
            ra.push(c);
        }
    }
    let ra = ra.trim_matches('_').to_string();
    if ra.is_empty() { "khong_ma".to_string() } else { ra }
}

/// Nguồn của một mục trong kế hoạch ZIP — cùng dạng `GoiZip::moi` của `may_chu::tep::goi_zip` nhận: tệp trong kho hay nội dung dựng sẵn.
pub enum NguonMuc {
    Kho { sha256: String, co: u64 },
    Bytes(Vec<u8>),
}

/// Một mục của gói ZIP: đường dẫn bên trong + nguồn.
pub struct MucZip {
    pub duong: String,
    pub nguon: NguonMuc,
}

/// Kế hoạch gói ZIP của một phần: các mục để `GoiZip::moi` phát + tệp chỉ còn trên Drive.
pub struct KeHoachZip {
    pub muc: Vec<MucZip>,
    /// `mã hồ sơ/tên tệp` chỉ còn trên Drive — handler NHƯỜNG Python khi danh sách này không rỗng (không tự tải Drive).
    pub chi_tren_drive: Vec<String>,
}

/// Một tệp của hồ sơ trong kế hoạch ZIP.
pub struct TepHoSo<'a> {
    pub ten: &'a str,
    /// (sha256, số byte) khi tệp còn trên đĩa; None = chỉ còn trên Drive.
    pub kho: Option<(String, u64)>,
}

/// Một hồ sơ trong kế hoạch ZIP.
pub struct HoSoZip<'a> {
    pub ma: &'a str,
    pub ket_qua: &'a J,
    pub tep: Vec<TepHoSo<'a>>,
}

/// `chia_gop.ke_hoach_zip`: nội dung file ZIP của một phần — cùng tệp và đường dẫn bên trong như `chia_phien` (bản trên máy): bảng đã
/// lọc từ `goc.xlsx` + manifest / tổng kết + JSON và mọi tệp của từng hồ sơ. `goc`: byte của `goc.xlsx` lúc chia (None = lần chia
/// không còn bản gốc → KeyError như bản Python). `manifest` / `tong_ket`: JSON của phiên (None = chưa có). `tien_to`:
/// `data/<địa bàn>/dot/<phiên>`; `phien`: mã phiên. Phần / bảng gốc không có → KeyError.
#[allow(clippy::too_many_arguments)]
pub fn ke_hoach_zip(
    td: &Phien,
    lan: &J,
    ten_phan: &str,
    phien: &str,
    tien_to: &str,
    goc: Option<&[u8]>,
    manifest: Option<&J>,
    tong_ket: Option<&J>,
    ho_so: &[HoSoZip<'_>],
) -> Kq<KeHoachZip> {
    let ds_nguoi: &[J] = lan.lay("nguoi").and_then(J::ds).unwrap_or(&[]);
    let ng = ds_nguoi.iter().find(|n| n.lay("ten").and_then(J::chu) == Some(ten_phan));
    let (Some(ng), Some(goc)) = (ng, goc) else {
        return khoa_loi(ten_phan.to_string());
    };
    let Some(id) = lan.lay("id").and_then(J::chu) else {
        return khoa_loi("id".to_string());
    };
    let Some(bang) = lan.lay("bang").and_then(J::chu) else {
        return khoa_loi("bang".to_string());
    };
    let ma: Vec<&str> = match ng.lay("ma").and_then(J::ds) {
        Some(ds) => ds.iter().filter_map(J::chu).collect(),
        None => return khoa_loi("ma".to_string()),
    };
    let mut dau = TuJ::default();
    dau.dat("id", id);
    dau.dat("phien", phien);
    dau.dat("nguoi", ten_phan);
    dau.dat("luc", lan.lay("luc").cloned().unwrap_or(J::Rong));
    dau.dat("bang", bang);
    let tam = thu_muc_tam()?;
    let bang_bytes = (|| -> Kq<Vec<u8>> {
        let nguon = tam.join(TEP_GOC);
        fs::write(&nguon, goc).map_err(loi_tep(&nguon))?;
        let dich = tam.join("bang.xlsx");
        let mas: BTreeSet<String> = ma.iter().map(|m| m.to_string()).collect();
        loc_bang(&nguon, &dich, &mas, &J::Tu(dau))?;
        fs::read(&dich).map_err(loi_tep(&dich))
    })();
    let _ = fs::remove_dir_all(&tam);
    let bang_bytes = bang_bytes?;
    let mut muc = vec![MucZip {
        duong: format!("{tien_to}/{bang}"),
        nguon: NguonMuc::Bytes(bang_bytes),
    }];
    if let Some(m) = manifest {
        muc.push(MucZip {
            duong: format!("{tien_to}/{}", ten(&td.manifest)),
            nguon: NguonMuc::Bytes(json::ghi(m, None, false).into_bytes()),
        });
    }
    if let Some(t) = tong_ket {
        muc.push(MucZip {
            duong: format!("{tien_to}/{}", ten(&td.tong_ket)),
            nguon: NguonMuc::Bytes(json::ghi(t, None, false).into_bytes()),
        });
    }
    let mut chi_tren_drive = Vec::new();
    let mut ds_ho_so: Vec<&HoSoZip<'_>> = ho_so.iter().collect();
    ds_ho_so.sort_by(|a, b| a.ma.cmp(b.ma));
    for hs in ds_ho_so {
        let d = format!("{tien_to}/ho_so/{}", ten_thu_muc_ho_so(hs.ma));
        muc.push(MucZip {
            duong: format!("{d}/{}.json", an_toan_ten_tep(hs.ma)),
            nguon: NguonMuc::Bytes(json::ghi(hs.ket_qua, None, false).into_bytes()),
        });
        let mut ds_tep: Vec<&TepHoSo<'_>> = hs.tep.iter().collect();
        ds_tep.sort_by(|a, b| a.ten.cmp(b.ten));
        for t in ds_tep {
            match &t.kho {
                Some((sha, co)) => muc.push(MucZip {
                    duong: format!("{d}/{}", t.ten),
                    nguon: NguonMuc::Kho {
                        sha256: sha.clone(),
                        co: *co,
                    },
                }),
                None => chi_tren_drive.push(format!("{}/{}", hs.ma, t.ten)),
            }
        }
    }
    Ok(KeHoachZip { muc, chi_tren_drive })
}

/// Hàm `ra_soat.ly_do_khong_xoa(các dòng còn lại, dòng)`: Some = không xóa được, vì…
pub type LyDo<'a> = &'a dyn Fn(&[Tu], &Tu) -> Kq<Option<String>>;

/// Kết quả gộp đã chọn: ô sửa theo ID, dòng thêm, ID dòng xóa.
pub struct Gop<'a> {
    pub doi: &'a [(String, Tu)],
    pub moi: &'a [Tu],
    pub xoa: &'a [String],
    /// Dòng bảng chính lúc so.
    pub chinh: &'a [Tu],
    pub sao_luu: Option<&'a Path>,
    /// Giờ sửa lúc nạp (BangDaDoi khi khác).
    pub gio: Option<f64>,
}

/// Phần ghi của `apply_merge`: một lần sửa ô + thêm dòng (một bản sao lưu, kiểm giờ sửa), rồi xóa từng dòng còn xóa được. → (số dòng đã
/// xóa, cảnh báo).
pub fn ghi_gop(path: &Path, g: &Gop<'_>, ly_do: LyDo<'_>) -> Kq<(usize, Vec<String>)> {
    let Gop {
        doi,
        moi,
        xoa,
        chinh,
        sao_luu,
        gio,
    } = *g;
    let mut gio = gio;
    if !doi.is_empty() || !moi.is_empty() {
        ra_soat::cap_nhat(path, doi, moi, sao_luu, gio)?;
        gio = None;
    }
    let (mut con, mut da_xoa, mut canh_bao) = (chinh.to_vec(), 0, Vec::new());
    for id in xoa {
        let i = con
            .iter()
            .position(|r| r.lay("_id").and_then(loi::gia::V::chu) == Some(id.as_str()));
        let ly = match i {
            Some(i) => ly_do(&con, &con[i])?,
            None => Some("dòng không còn trong bảng".to_string()),
        };
        if let Some(l) = ly {
            canh_bao.push(format!("Không xóa dòng {id}: {l}"));
            continue;
        }
        ra_soat::xoa(path, id, sao_luu, gio)?;
        gio = None;
        if let Some(i) = i {
            con.remove(i);
        }
        da_xoa += 1;
    }
    Ok((da_xoa, canh_bao))
}

/// Cầu nối cho `may_chu`: module `cau_hinh` cục bộ của nó che mất crate `cau_hinh`
/// ngoài, nên code `may_chu` không đặt tên `cau_hinh::json::J` / `cau_hinh::duong_dan::Phien`
/// được mà gọi hai hàm này (A3/A4 dùng cho `tep/chia.rs::goi_chia`).
pub fn doc_json(chu: &str) -> Kq<J> {
    json::doc(chu).map_err(|h| Loi::KhongChac(h.0.to_string()))
}
pub fn thu_muc_phien(ma_phien: &str) -> Kq<Phien> {
    cau_hinh::duong_dan::thu_muc_dot(ma_phien, Path::new("dot")).map_err(Loi::from)
}

#[cfg(test)]
mod tests {
    use super::*;
    use xlsx::So;

    /// Thư mục tạm riêng cho một test (tên + giờ nano + pid), dọn sau khi xong.
    fn tam_rieng(ten: &str) -> PathBuf {
        let goc = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_nanos());
        let tam = std::env::temp_dir().join(format!(
            "banin_chia_test_{ten}_{:x}",
            (goc ^ (u128::from(std::process::id()) << 64)) & 0xffff_ffff_ffff
        ));
        let _ = fs::remove_dir_all(&tam);
        fs::create_dir_all(&tam).unwrap();
        tam
    }

    /// `Phien` trỏ vào thư mục tạm: mọi trường nằm dưới `goc`.
    fn phien_tam(goc: &Path) -> Phien {
        Phien {
            dot: goc.join("dot"),
            phan_loai: goc.join("phan_loai"),
            bieu_mau: goc.join("bieu_mau"),
            ho_so: goc.join("ho_so"),
            manifest: goc.join("manifest.json"),
            tong_ket: goc.join("tong_ket.json"),
            ra_soat: goc.join("ra_soat.xlsx"),
            bao_cao: goc.join("bao_cao"),
            danh_gia: goc.join("danh_gia"),
            log: goc.join("log"),
            ra_soat_backup: goc.join("log").join("sao_luu_ra_soat"),
        }
    }

    /// Một lần chia (JSON) cho test `ung_vien_goc`.
    fn lan_json(id: &str, luc: &str, goc: Option<&str>) -> J {
        let mut c = TuJ::default();
        c.dat("id", id);
        c.dat("luc", luc);
        c.dat("bang", "ra_soat.xlsx");
        c.dat("_goc", goc);
        J::Tu(c)
    }

    /// Bảng rà soát tối thiểu: tiêu đề + 2 dòng (AA 1, AA 2); `chia` = thêm tab `_CHIA` với đầu cho trước.
    fn bang_bytes(chia: Option<&J>) -> Kq<Vec<u8>> {
        let mut so = So::moi(SHEET)?;
        {
            let (ws, k) = so.sua(0)?;
            for (c, t) in ["ID dòng", "Mã hồ sơ", "Trạng thái rà soát", "Ghi chú người kiểm"]
                .iter()
                .enumerate()
            {
                ws.dat(k, 1, c as u32 + 1, GiaTri::tu_chu(t)?)?;
            }
            for (r, (id, ma)) in [("AA 1#1", "AA 1"), ("AA 2#1", "AA 2")].iter().enumerate() {
                let r = r as u32 + 2;
                ws.dat(k, r, 1, GiaTri::tu_chu(id)?)?;
                ws.dat(k, r, 2, GiaTri::tu_chu(ma)?)?;
                ws.dat(k, r, 3, GiaTri::tu_chu("Chưa kiểm")?)?;
            }
        }
        if let Some(dau) = chia {
            let j = so.them_sheet(TAB_CHIA, None)?;
            {
                let (ws, k) = so.sua(j)?;
                ws.dat(k, 1, 1, GiaTri::tu_chu(&json::ghi(dau, None, false))?)?;
                ws.dat(k, 2, 1, GiaTri::chu_thuan("AA 1")?)?;
                ws.doi_kieu(k, 2, 1, &Doi::default().dang_so("@"))?;
            }
            so.dat_trang_thai(j, "hidden")?;
        }
        Ok(so.xong()?)
    }

    #[test]
    fn gio_hien_iso_va_la() {
        assert_eq!(gio_hien(Some(&J::Chu("2026-11-16T12:34:56".to_string()))), "16/11/2026 12:34");
        assert_eq!(gio_hien(Some(&J::Chu("2026-11-16".to_string()))), "16/11/2026 00:00");
        assert_eq!(gio_hien(Some(&J::Chu("khong-phai-ngay".to_string()))), "khong-phai-ngay");
        assert_eq!(gio_hien(None), "");
        assert_eq!(gio_hien(Some(&J::Rong)), "");
    }

    #[test]
    fn ung_vien_goc_chinh_truoc_chia_sau() -> Kq<()> {
        let lan = vec![
            lan_json("20261116_120000", "2026-11-16T12:00:00", Some("abc")),
            lan_json("20261117_120000", "2026-11-17T12:00:00", None),
        ];
        let uv = ung_vien_goc(&lan)?;
        assert_eq!(uv.len(), 2);
        assert_eq!(uv[0].lay("khoa").and_then(J::chu), Some("chinh"));
        assert_eq!(uv[0].lay("nhan").and_then(J::chu), Some("Bảng chính hiện tại (so thẳng hai bảng)"));
        assert_eq!(uv[1].lay("khoa").and_then(J::chu), Some("chia:20261116_120000"));
        assert_eq!(uv[1].lay("nhan").and_then(J::chu), Some("Bảng lúc chia 16/11/2026 12:00"));
        Ok(())
    }

    #[test]
    fn an_toan_ten_tep_doi_khoang_trang_va_ky_tu_cam() {
        assert_eq!(an_toan_ten_tep("AA 00100007"), "AA_00100007");
        assert_eq!(an_toan_ten_tep("CV 300012/GCN:1"), "CV_300012_GCN_1");
        assert_eq!(an_toan_ten_tep("  "), "khong_ma");
        assert_eq!(an_toan_ten_tep(""), "khong_ma");
    }

    #[test]
    fn cac_lan_chia_moi_nhat_truoc() -> Kq<()> {
        let tam = tam_rieng("cac_lan_chia");
        let td = phien_tam(&tam);
        let goc_chia = td.dot.join(THU_MUC);
        for (ma, noi_dung) in [("20261116_120000", "goc-cu"), ("20261117_120000", "goc-moi")] {
            let d = goc_chia.join(ma);
            fs::create_dir_all(&d).unwrap();
            fs::write(d.join(TEP_GOC), noi_dung).unwrap();
            fs::write(
                d.join(TEP_CHIA),
                format!("{{\"id\": \"{ma}\", \"phien\": \"ocr_x\", \"luc\": \"2026-11-16T12:00:00\", \"bang\": \"ra_soat.xlsx\", \"nguoi\": []}}"),
            )
            .unwrap();
        }
        let lan = cac_lan_chia(&td)?;
        assert_eq!(lan.len(), 2);
        assert_eq!(lan[0].lay("id").and_then(J::chu), Some("20261117_120000"));
        assert_eq!(lan[1].lay("id").and_then(J::chu), Some("20261116_120000"));
        let sha_moi = sha256(b"goc-moi");
        assert_eq!(lan[0].lay("_goc").and_then(J::chu), Some(sha_moi.as_str()));
        let _ = fs::remove_dir_all(&tam);
        Ok(())
    }

    #[test]
    fn cac_lan_chia_bo_json_hong_va_goc_vang() -> Kq<()> {
        let tam = tam_rieng("cac_lan_chia_hong");
        let td = phien_tam(&tam);
        assert!(cac_lan_chia(&td)?.is_empty());
        let goc_chia = td.dot.join(THU_MUC);
        let d = goc_chia.join("20261116_120000");
        fs::create_dir_all(&d).unwrap();
        fs::write(d.join(TEP_CHIA), "{\"id\": \"20261116_120000\", \"nguoi\": []}").unwrap();
        let d_hong = goc_chia.join("20261117_120000");
        fs::create_dir_all(&d_hong).unwrap();
        fs::write(d_hong.join(TEP_CHIA), "{khong phai json").unwrap();
        let lan = cac_lan_chia(&td)?;
        assert_eq!(lan.len(), 1);
        assert_eq!(lan[0].lay("id").and_then(J::chu), Some("20261116_120000"));
        assert!(matches!(lan[0].lay("_goc"), Some(J::Rong)));
        let _ = fs::remove_dir_all(&tam);
        Ok(())
    }

    #[test]
    fn danh_dau_da_gop_chi_ghi_phan_duoc_gop() -> Kq<()> {
        let tam = tam_rieng("danh_dau_da_gop");
        let td = phien_tam(&tam);
        let d = td.dot.join(THU_MUC).join("20261116_120000");
        fs::create_dir_all(&d).unwrap();
        fs::write(
            d.join(TEP_CHIA),
            "{\"id\": \"20261116_120000\", \"phien\": \"ocr_x\", \"luc\": \"2026-11-16T12:00:00\", \"bang\": \"ra_soat.xlsx\", \"nguoi\": [{\"ten\": \"An\", \"ma\": [\"AA 1\"], \"gop\": null}, {\"ten\": \"Binh\", \"ma\": [\"AA 2\"], \"gop\": null}]}",
        )
        .unwrap();
        let luc = NaiveDateTime::parse_from_str("2026-11-17T09:30:00", "%Y-%m-%dT%H:%M:%S").unwrap();
        let mut da_gop = BTreeSet::new();
        da_gop.insert(("20261116_120000".to_string(), "An".to_string()));
        danh_dau_da_gop(&td, &da_gop, luc)?;
        let chu = fs::read_to_string(d.join(TEP_CHIA)).unwrap();
        let Ok(c) = json::doc(&chu) else {
            panic!("chia.json sau khi ghi không đọc được")
        };
        let nguoi = c.lay("nguoi").and_then(J::ds).unwrap();
        assert_eq!(nguoi[0].lay("gop").and_then(J::chu), Some("2026-11-17T09:30:00"));
        assert!(matches!(nguoi[1].lay("gop"), Some(J::Rong)));
        let _ = fs::remove_dir_all(&tam);
        Ok(())
    }

    #[test]
    fn ke_hoach_zip_thieu_phan() -> Kq<()> {
        let tam = tam_rieng("ke_hoach_zip_thieu");
        let td = phien_tam(&tam);
        let mut lan = TuJ::default();
        lan.dat("id", "20261116_120000");
        lan.dat("bang", "ra_soat.xlsx");
        lan.dat("nguoi", J::Ds(vec![]));
        let lan = J::Tu(lan);
        let r = ke_hoach_zip(
            &td,
            &lan,
            "KhongCo",
            "ocr_x",
            "data/bac_ninh/viet_yen/dot/ocr_x",
            Some(b"goc"),
            None,
            None,
            &[],
        );
        assert!(matches!(r, Err(Loi::Py(cau_hinh::Loi::Khac("KeyError", _)))));
        let _ = fs::remove_dir_all(&tam);
        Ok(())
    }

    #[test]
    fn ke_hoach_zip_khong_goc() -> Kq<()> {
        let tam = tam_rieng("ke_hoach_zip_khong_goc");
        let td = phien_tam(&tam);
        let mut lan = TuJ::default();
        lan.dat("id", "20261116_120000");
        lan.dat("bang", "ra_soat.xlsx");
        let mut ng = TuJ::default();
        ng.dat("ten", "An");
        ng.dat("ma", J::from(vec!["AA 1".to_string()]));
        lan.dat("nguoi", J::Ds(vec![J::Tu(ng)]));
        let r = ke_hoach_zip(&td, &J::Tu(lan), "An", "ocr_x", "data/x/dot/ocr_x", None, None, None, &[]);
        assert!(matches!(r, Err(Loi::Py(cau_hinh::Loi::Khac("KeyError", _)))));
        let _ = fs::remove_dir_all(&tam);
        Ok(())
    }

    #[test]
    fn ke_hoach_zip_du_tep() -> Kq<()> {
        let tam = tam_rieng("ke_hoach_zip_du");
        let td = phien_tam(&tam);
        let goc = bang_bytes(None)?;
        let mut lan = TuJ::default();
        lan.dat("id", "20261116_120000");
        lan.dat("luc", "2026-11-16T12:00:00");
        lan.dat("bang", "ra_soat.xlsx");
        let mut ng = TuJ::default();
        ng.dat("ten", "An");
        ng.dat("ma", J::from(vec!["AA 1".to_string()]));
        lan.dat("nguoi", J::Ds(vec![J::Tu(ng)]));
        let lan = J::Tu(lan);
        let mut manifest = TuJ::default();
        manifest.dat("xong", true);
        let manifest = J::Tu(manifest);
        let mut kq = TuJ::default();
        kq.dat("ma_ho_so", "AA 1");
        let kq = J::Tu(kq);
        let hs = HoSoZip {
            ma: "AA 1",
            ket_qua: &kq,
            tep: vec![
                TepHoSo {
                    ten: "gcn.pdf",
                    kho: Some(("0".repeat(64), 10)),
                },
                TepHoSo { ten: "gt.pdf", kho: None },
            ],
        };
        let kh = ke_hoach_zip(
            &td,
            &lan,
            "An",
            "ocr_x",
            "data/bac_ninh/viet_yen/dot/ocr_x",
            Some(&goc),
            Some(&manifest),
            None,
            &[hs],
        )?;
        assert_eq!(kh.chi_tren_drive, vec!["AA 1/gt.pdf".to_string()]);
        let duong: Vec<&str> = kh.muc.iter().map(|m| m.duong.as_str()).collect();
        assert!(duong.iter().any(|d| d.ends_with("/ra_soat.xlsx")));
        assert!(duong.iter().any(|d| d.ends_with("/manifest.json")));
        assert!(duong.iter().any(|d| d.ends_with("/ho_so/AA 1/AA_1.json")));
        assert!(duong.iter().any(|d| d.ends_with("/ho_so/AA 1/gcn.pdf")));
        assert!(!duong.iter().any(|d| d.ends_with("gt.pdf")));
        let bang = kh.muc.iter().find(|m| m.duong.ends_with("/ra_soat.xlsx")).unwrap();
        let NguonMuc::Bytes(b) = &bang.nguon else {
            panic!("bảng lọc phải là Bytes")
        };
        let dong = ra_soat::doc::doc_byte(b.clone(), "bang.xlsx", false)?;
        assert_eq!(dong.len(), 1);
        assert_eq!(dong[0].lay("_ma_ho_so").and_then(loi::gia::V::chu), Some("AA 1"));
        let _ = fs::remove_dir_all(&tam);
        Ok(())
    }

    #[test]
    fn doc_bang_tra_ve_doc_duoc() -> Kq<()> {
        let b = bang_bytes(None)?;
        let (dong, dau) = doc_bang_tra_ve(&b)?;
        assert_eq!(dong.len(), 2);
        assert_eq!(dong[0].lay("_id").and_then(loi::gia::V::chu), Some("AA 1#1"));
        assert_eq!(dong[1].lay("_ma_ho_so").and_then(loi::gia::V::chu), Some("AA 2"));
        assert!(dau.is_none());
        Ok(())
    }

    #[test]
    fn doc_bang_tra_ve_co_tab_chia() -> Kq<()> {
        let mut dau = TuJ::default();
        dau.dat("id", "20261116_120000");
        dau.dat("phien", "ocr_x");
        dau.dat("nguoi", "An");
        dau.dat("luc", "2026-11-16T12:00:00");
        dau.dat("bang", "ra_soat.xlsx");
        let b = bang_bytes(Some(&J::Tu(dau)))?;
        let (dong, dau) = doc_bang_tra_ve(&b)?;
        assert_eq!(dong.len(), 2);
        let dau = dau.expect("phải đọc được tab _CHIA");
        assert_eq!(dau.lay("id").and_then(J::chu), Some("20261116_120000"));
        assert_eq!(dau.lay("ma").and_then(J::ds).map(|ds| ds.len()), Some(1));
        Ok(())
    }

    #[test]
    fn doc_bang_tra_ve_file_hong() {
        let r = doc_bang_tra_ve(b"khong phai xlsx");
        assert!(matches!(r, Err(Loi::Py(cau_hinh::Loi::GiaTri(c))) if c == CAU_KHONG_DOC_DUOC));
    }
}
