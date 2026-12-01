//! `banin don-cu` (scripts/don_cu.py): liệt kê / xóa hẳn bản cũ quá hạn lưu (`_cu_<giờ>/`, `_xoa/`, mục con của `_thu_hoi/`) của một
//! địa bàn, và một lượt `--tu-dong` mọi địa bàn theo khóa "don_cu_tu_dong" của data/cau_hinh.json (ghi vào
//! data/_he_thong/don_cu/<năm-tháng>.log). Cùng tham số, dòng in, mã thoát, cây file sau khi chạy.
//!
//! Nhường (mã 75, chưa in / ghi gì): `--dang-ky-lich` / `--go-lich` (Task Scheduler, lệnh lịch gọi chính Python đang chạy);
//! `--tu-dong` khi bật ("thu" / "bat") mà có "ntfy_url" (gửi ntfy chưa có bản Rust); data/cau_hinh.json không phải dict.

use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::SystemTime;

use cau_hinh::json::J;
use cau_hinh::{CauHinh, Kq, Loi, duong_dan, tep};
use chrono::Local;
use loi::py;

use crate::nhuong::{self, nhuong};
use crate::tham_so::{DIA_BAN, GiaTri, Kieu, Lenh, ThamSo, mot};

const HAN_NGAY: i64 = 90;
const CHE_DO: [&str; 3] = ["tat", "thu", "bat"];

const fn lich(ten: &'static [&'static str], giup: &'static str) -> ThamSo {
    ThamSo {
        ten,
        kieu: Kieu::Co,
        gia_tri: "",
        giup,
        bat_buoc: false,
        nhom: "lich",
    }
}

pub fn lenh() -> Lenh {
    Lenh {
        ten: "don-cu",
        mo_ta: "Dọn bản cũ (_cu_<giờ>, _xoa, _thu_hoi) quá hạn lưu của địa bàn; mặc định chỉ liệt kê",
        tham_so: vec![
            mot(
                &["--cu-hon"],
                Kieu::SoNguyen,
                "NGÀY",
                "hạn lưu: chỉ lấy bản cũ không được ghi thêm gì trong từng ấy ngày (mặc định 90)",
            ),
            mot(
                &["--xac-nhan"],
                Kieu::Co,
                "",
                "xóa hẳn các mục liệt kê (không vào Thùng rác); không có cờ này chỉ liệt kê",
            ),
            lich(
                &["--tu-dong"],
                "một lượt mọi địa bàn theo \"don_cu_tu_dong\" của data/cau_hinh.json (tat — mặc định / thu / bat), gửi ntfy; lịch gọi",
            ),
            lich(
                &["--dang-ky-lich"],
                "đăng ký Task Scheduler chạy --tu-dong ngày 1 mỗi tháng lúc 02:00",
            ),
            lich(&["--go-lich"], "gỡ lịch đã đăng ký"),
            DIA_BAN,
        ],
    }
}

fn cu_hon(ts: &GiaTri) -> i64 {
    ts.lay("--cu-hon").and_then(|v| v.parse().ok()).unwrap_or(HAN_NGAY)
}

pub fn kiem_tham_so(ts: &GiaTri) -> String {
    if cu_hon(ts) < 1 {
        return "--cu-hon phải từ 1 ngày trở lên".to_string();
    }
    let lich = ts.co("--tu-dong") || ts.co("--dang-ky-lich") || ts.co("--go-lich");
    if lich && (ts.co("--xac-nhan") || ts.lay("--dia-ban").is_some_and(|d| !d.is_empty())) {
        return "--tu-dong / --dang-ky-lich / --go-lich không đi với --xac-nhan, --dia-ban (chế độ lấy ở data/cau_hinh.json)".to_string();
    }
    String::new()
}

/// Nơi in: stdout, hay file nhật ký của `--tu-dong` (chế độ văn bản của Python: CRLF trên Windows).
enum Ra {
    Man,
    Tep(File, PathBuf),
}

impl Ra {
    fn dong(&mut self, s: &str) -> Kq<()> {
        match self {
            Ra::Man => {
                println!("{s}");
                Ok(())
            }
            Ra::Tep(f, p) => f
                .write_all(tep::chu_tep(&format!("{s}\n")).as_bytes())
                .map_err(|e| Loi::Tep(p.clone(), e)),
        }
    }
}

/// Chính `p` hay thứ gì bên trong là liên kết / junction (`is_symlink` của Rust gồm cả junction, còn `os.walk` / `rglob` của Python đi vào
/// junction): Rust với Python đếm / liệt kê / xóa khác nhau — nơi gọi nhường. Chỗ không đọc được thì bỏ như os.walk.
pub(crate) fn co_lien_ket(p: &Path) -> bool {
    let Ok(m) = fs::symlink_metadata(p) else { return false };
    if m.file_type().is_symlink() {
        return true;
    }
    m.is_dir() && fs::read_dir(p).is_ok_and(|cac| cac.flatten().any(|e| co_lien_ket(&e.path())))
}

/// Chỉ chính `p` là liên kết / junction (không xét bên trong).
fn co_lien_ket_rieng(p: &Path) -> bool {
    fs::symlink_metadata(p).is_ok_and(|m| m.file_type().is_symlink())
}

/// `tim`: mọi bản cũ dưới goc — thư mục `_cu_*`, `_xoa` và từng mục con của `_thu_hoi` (không đi vào bên trong chúng), như os.walk
/// (chỗ không đọc được thì bỏ); xếp như `sorted()`. `_thu_hoi` không đọc được → lỗi như `iterdir()`. Gặp liên kết / junction ở đường đi
/// hay trong một bản cũ → nhường ([`co_lien_ket`]).
fn tim(goc: &Path) -> nhuong::Kq<Vec<PathBuf>> {
    fn di(d: &Path, ra: &mut Vec<PathBuf>) -> nhuong::Kq<()> {
        let Ok(cac) = fs::read_dir(d) else { return Ok(()) };
        for e in cac.flatten() {
            let p = e.path();
            let ten = tep::ten(&p);
            if e.file_type().is_ok_and(|t| t.is_symlink()) {
                return nhuong("liên kết / junction trong cây địa bàn");
            }
            if !p.is_dir() {
                continue;
            }
            if ten.starts_with("_cu_") || ten == "_xoa" {
                ra.push(p);
            } else if ten == "_thu_hoi" {
                ra.extend(tep::con(&p).map_err(|e| Loi::Tep(p.clone(), e))?);
            } else {
                di(&p, ra)?;
            }
        }
        Ok(())
    }
    let mut ra = Vec::new();
    di(goc, &mut ra)?;
    if ra.iter().any(|p| co_lien_ket(p)) {
        return nhuong("bản cũ có liên kết / junction bên trong");
    }
    ra.sort_by_key(|p| tep::khoa_sap(p));
    Ok(ra)
}

fn giay(m: &fs::Metadata) -> f64 {
    #[allow(clippy::cast_precision_loss)] // st_mtime: số thực như Python
    let ns = tep::gio_sua_ns(m) as f64;
    ns / 1e9
}

/// `do`: (giờ sửa mới nhất, tổng byte) của một mục: chính nó và mọi thư mục / file bên trong.
fn do_muc(p: &Path) -> Kq<(f64, u64)> {
    let st = fs::metadata(p).map_err(|e| Loi::Tep(p.to_path_buf(), e))?;
    let (mut moi, mut byte) = (giay(&st), if st.is_dir() { 0 } else { st.len() });
    if st.is_dir() {
        for q in tep::cay(p) {
            let st = fs::metadata(&q).map_err(|e| Loi::Tep(q.clone(), e))?;
            moi = moi.max(giay(&st));
            if !st.is_dir() {
                byte += st.len();
            }
        }
    }
    Ok((moi, byte))
}

/// `qua_han`: [(đường dẫn, số ngày, byte)] quá `cu_hon` ngày, cũ nhất trước.
fn qua_han(goc: &Path, cu_hon: i64, luc: f64) -> nhuong::Kq<Vec<(PathBuf, i64, u64)>> {
    let mut ra = Vec::new();
    for p in tim(goc)? {
        let (moi, byte) = do_muc(&p)?;
        #[allow(clippy::cast_possible_truncation)] // int((luc - moi) // 86400)
        let ngay = ((luc - moi) / 86400.0).floor() as i64;
        if ngay >= cu_hon {
            ra.push((p, ngay, byte));
        }
    }
    ra.sort_by_key(|m| -m.1);
    Ok(ra)
}

#[allow(clippy::cast_precision_loss)] // byte / 1e6, / 1e9 như Python
fn chia(byte: u64, cho: f64) -> f64 {
    byte as f64 / cho
}

/// `e.strerror or e` của OSError: câu hệ điều hành, không kèm "(os error N)" và dấu chấm cuối (FormatMessage như Python).
fn cau_loi(e: &std::io::Error) -> String {
    let s = e.to_string();
    let s = s.rsplit_once(" (os error").map_or(s.as_str(), |(a, _)| a);
    s.trim_end_matches('.').to_string()
}

/// Một mục sẽ xóa có chỗ `shutil.rmtree` / `unlink` của bản Python làm khác `remove_dir_all` / `remove_file` không: tệp / thư mục
/// chỉ-đọc (Windows: Rust vẫn xóa, Python PermissionError) — liên kết / junction đã nhường từ lúc tìm, ở đây soát lại cho chắc.
fn xoa_khac_python(p: &Path) -> bool {
    let Ok(m) = fs::symlink_metadata(p) else { return true };
    if m.file_type().is_symlink() || m.permissions().readonly() {
        return true;
    }
    m.is_dir() && fs::read_dir(p).map_or(true, |cac| cac.flatten().any(|e| xoa_khac_python(&e.path())))
}

/// Danh sách sắp xóa thật: có mục xóa khác bản Python → nhường trước khi xóa gì.
fn kiem_xoa(muc: &[(PathBuf, i64, u64)]) -> nhuong::Kq<()> {
    if muc.iter().any(|(p, _, _)| xoa_khac_python(p)) {
        return nhuong("bản cũ có liên kết / tệp chỉ-đọc: rmtree của Python xóa khác remove_dir_all");
    }
    Ok(())
}

/// `don`: liệt kê (và xóa khi xac_nhan) các bản cũ quá hạn `muc` (của `qua_han(goc, …)`) → ([đường dẫn tương đối], số lỗi).
fn don(ra: &mut Ra, goc: &Path, cu_hon: i64, xac_nhan: bool, muc: &[(PathBuf, i64, u64)]) -> Kq<(Vec<String>, usize)> {
    let (mut loi, mut xong) = (0usize, Vec::new());
    for (p, ngay, byte) in muc {
        let ten = tep::tuong_doi(p, goc);
        ra.dong(&format!("{ngay:>5} ngày {:>10} MB  {ten}", format!("{:.1}", chia(*byte, 1e6))))?;
        if xac_nhan {
            let kq = if p.is_dir() { fs::remove_dir_all(p) } else { fs::remove_file(p) };
            if let Err(e) = kq {
                loi += 1;
                ra.dong(&format!("   ⚠ không xóa được (đang mở ở chương trình khác?): {}", cau_loi(&e)))?;
                continue;
            }
        }
        xong.push(ten);
    }
    let tong_byte: u64 = muc.iter().map(|m| m.2).sum();
    let tong = format!("{} bản cũ quá {cu_hon} ngày, {:.2} GB", muc.len(), chia(tong_byte, 1e9));
    if !xac_nhan {
        let nhac = if muc.is_empty() {
            ""
        } else {
            " — chạy lại với --xac-nhan để xóa hẳn"
        };
        ra.dong(&format!("Tìm thấy {tong}{nhac}"))?;
    } else if loi > 0 {
        ra.dong(&format!("⚠ {tong}: {loi} mục không xóa được, đã xóa {}", muc.len() - loi))?;
    } else {
        ra.dong(&format!("✅ Đã xóa {tong}"))?;
    }
    Ok((xong, loi))
}

fn bay_gio() -> f64 {
    SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)
        .map_or(0.0, |d| d.as_secs_f64())
}

/// `doc_tu_dong`: (chế độ | None khi lạ, có ntfy_url); data/cau_hinh.json là JSON mà không phải dict → nhường (bản Python AttributeError).
fn doc_tu_dong(c: &CauHinh) -> nhuong::Kq<(Option<&'static str>, bool)> {
    let f = c.goc_du_lieu.join("data").join(duong_dan::CAU_HINH_FILE_NAME);
    let ch = tep::json(&f).unwrap_or(J::Tu(Default::default()));
    if ch.tu().is_none() {
        return nhuong("data/cau_hinh.json không phải dict");
    }
    let cd = J::str_hoac(ch.lay("don_cu_tu_dong"));
    let cd = if cd.is_empty() { "tat".to_string() } else { cd };
    let cd = py::cat(&cd);
    let url = J::str_hoac(ch.lay("ntfy_url"));
    Ok((CHE_DO.into_iter().find(|x| *x == cd), !py::cat(&url).is_empty()))
}

/// Bản cũ quá hạn của một địa bàn: (địa bàn, thư mục, mục)
type DiaBanCu = (String, PathBuf, Vec<(PathBuf, i64, u64)>);

/// `tu_dong`: một lượt mọi địa bàn (`ds` đã tìm trước) → mã thoát (0 ổn, 1 có mục không xóa được, 2 chế độ lạ).
fn tu_dong(ra: &mut Ra, cd: Option<&str>, cu_hon: i64, ds: &[DiaBanCu]) -> Kq<u8> {
    let Some(cd) = cd else {
        ra.dong("⚠ data/cau_hinh.json: \"don_cu_tu_dong\" không phải \"tat\" / \"thu\" / \"bat\" — coi như tắt, không làm gì")?;
        return Ok(2);
    };
    if cd == "tat" {
        ra.dong("Tự dọn bản cũ đang tắt (\"don_cu_tu_dong\" trong data/cau_hinh.json) — không làm gì")?;
        return Ok(0);
    }
    let mut loi = 0;
    for (db, goc, muc) in ds {
        ra.dong(&format!("— {db}"))?;
        loi += don(ra, goc, cu_hon, cd == "bat", muc)?.1;
    }
    Ok(u8::from(loi > 0))
}

fn chay_kq(c: &mut CauHinh, ts: &GiaTri) -> nhuong::Kq<u8> {
    if ts.co("--dang-ky-lich") || ts.co("--go-lich") {
        return nhuong("lịch Task Scheduler (schtasks) chưa có bản Rust");
    }
    let cu_hon = cu_hon(ts);
    if ts.co("--tu-dong") {
        let (cd, co_ntfy) = doc_tu_dong(c)?;
        if co_ntfy && matches!(cd, Some("thu" | "bat")) {
            return nhuong("gửi ntfy chưa có bản Rust");
        }
        // tìm trước mọi địa bàn (chưa ghi gì): lỗi đọc hay mục xóa khác bản Python thì còn nhường được
        let mut ds = Vec::new();
        if matches!(cd, Some("thu" | "bat")) {
            let luc = bay_gio();
            for db in c.liet_ke_dia_ban(&c.goc_du_lieu) {
                let goc = c.goc_du_lieu.join("data").join(tep::path(&db));
                // tỉnh / xã là liên kết (hai địa bàn trỏ cùng đích: bản Python xóa ở địa bàn trước, địa bàn sau không còn gì)
                if goc.parent().is_some_and(co_lien_ket_rieng) || co_lien_ket_rieng(&goc) {
                    return nhuong("địa bàn là liên kết / junction");
                }
                let muc = match qua_han(&goc, cu_hon, luc) {
                    Ok(m) => m,
                    Err(nhuong::Ngung::Loi(e)) => return nhuong(format!("đọc bản cũ lỗi ({})", e.ten())),
                    Err(n) => return Err(n),
                };
                if cd == Some("bat") {
                    kiem_xoa(&muc)?;
                }
                ds.push((db, goc, muc));
            }
        }
        let thu_muc = c.goc_du_lieu.join("data").join("_he_thong").join("don_cu");
        fs::create_dir_all(&thu_muc).map_err(|e| Loi::Tep(thu_muc.clone(), e))?;
        let bay = Local::now();
        let f = thu_muc.join(format!("{}.log", bay.format("%Y-%m")));
        let tep_log = OpenOptions::new()
            .create(true)
            .append(true)
            .open(&f)
            .map_err(|e| Loi::Tep(f.clone(), e))?;
        let mut ra = Ra::Tep(tep_log, f);
        ra.dong(&format!("--- {}", bay.format("%Y-%m-%d %H:%M:%S")))?;
        return Ok(tu_dong(&mut ra, cd, cu_hon, &ds)?);
    }
    let cua = c.ap_dung_dia_ban(ts.lay("--dia-ban"), None)?;
    let muc = qua_han(&cua.dir, cu_hon, bay_gio())?;
    if ts.co("--xac-nhan") {
        kiem_xoa(&muc)?;
    }
    let (_, loi) = don(&mut Ra::Man, &cua.dir, cu_hon, ts.co("--xac-nhan"), &muc)?;
    Ok(u8::from(loi > 0))
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    nhuong::ket("don-cu", chay_kq(c, ts))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tim_ban_cu_khong_vao_ben_trong() {
        let tam = std::env::temp_dir().join(format!("banin_don_cu_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tam);
        for d in ["a/_cu_1/_cu_2", "a/b/_xoa/x", "tiep_nhan/_thu_hoi/20261101_5", "c/d"] {
            fs::create_dir_all(tam.join(d)).unwrap();
        }
        fs::write(tam.join("tiep_nhan/_thu_hoi/le.txt"), b"x").unwrap();
        let ten: Vec<String> = tim(&tam).unwrap().iter().map(|p| tep::tuong_doi(p, &tam)).collect();
        assert_eq!(
            ten,
            ["a/_cu_1", "a/b/_xoa", "tiep_nhan/_thu_hoi/20261101_5", "tiep_nhan/_thu_hoi/le.txt"]
        );
        let _ = fs::remove_dir_all(&tam);
    }

    #[test]
    fn cau_loi_bo_ma_va_cham() {
        let e = std::io::Error::from_raw_os_error(2);
        assert!(!cau_loi(&e).contains("os error") && !cau_loi(&e).ends_with('.'));
    }
}
