//! Máy thợ tự cập nhật nhị phân Rust (28/11/2026 — người dùng chốt "cho máy thợ tự cập nhật nhị phân Rust"). Máy chủ phát bộ nhị phân
//! Windows CI dựng (`GET /api/v1/tho/ban-rust` — trung_tam/ban_tho.py, phát bằng trung_tam/trien_khai/phat_hanh_tho.py); khóa thợ gọi được
//! hai tuyến đó (xac_thuc.TUYEN_CUA_THO).
//!
//! Chỉ làm khi: chạy dưới vỏ `giu-chay` (tác vụ Task Scheduler — có người chạy lại tiến trình), thư mục của nhị phân đang chạy có
//! `SHA256SUMS` (cài từ bộ — bộ cài `banin-cai` hay lần cập nhật trước; chạy từ thư mục dựng thì không bao giờ đụng), biến
//! `BANIN_THO_TU_CAP_NHAT` khác `0`. Hỏi lúc rảnh (hàng đợi trống — đang làm việc thì chờ việc xong), lần đầu ngay lúc rảnh đầu tiên, rồi mỗi
//! [`GIAY_NHIP`] giây.
//!
//! Một lượt: `dau` của máy chủ (sha256 của SHA256SUMS) khác sha256 của SHA256SUMS trong thư mục cài → tải SHA256SUMS của đúng bộ đó,
//! kiểm sha256 = `dau`, rồi tải từng tệp nó ghi vào `_cap_nhat/moi`, kiểm sha256 từng tệp (bắt buộc — sai / tải đứt là bỏ cả lượt), chạy
//! thử `banin-tho.exe --help` bản mới, rồi mới thay: dời các tệp của bộ cũ + bộ mới đang có trong thư mục sang `_cap_nhat/cu` (Windows
//! cho đổi tên cả .exe đang chạy), đặt tệp mới, SHA256SUMS sau cùng; hỏng giữa chừng thì trả bản cũ về. Xong → vòng nhận việc thoát mã 3,
//! vỏ chạy lại `banin-tho.exe` bản mới (vỏ `banin-tho-nen.exe` đang chạy giữ bản cũ tới lần tác vụ chạy lại). Tệp khác trong thư mục cài
//! không đụng. Chỉ tải từ máy chủ trung tâm đang nối (đường dẫn dựng ở đây, không theo `url` máy chủ trả).

use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use cau_hinh::json::J;
use reqwest::Method;
use sha2::{Digest, Sha256};

use crate::may_chu::{Loi, MayChu};
use crate::{nen, nhat_ky, py};

pub const TEN_KE: &str = "SHA256SUMS";
/// `0` = tắt tự cập nhật
pub const BIEN_TAT: &str = "BANIN_THO_TU_CAP_NHAT";
/// giây giữa hai lần hỏi (chỉ để thử)
pub const BIEN_NHIP: &str = "BANIN_THO_GIAY_CAP_NHAT";
pub const GIAY_NHIP: u64 = 600;
pub const TAM: &str = "_cap_nhat";
/// bộ thiếu hai tệp này thì vỏ không chạy lại được máy thợ: không nhận (= ban_tho.CAN)
pub const CAN: [&str; 2] = ["banin-tho.exe", "banin-tho-nen.exe"];

fn ten_dung(t: &str) -> bool {
    let mut c = t.chars();
    c.next().is_some_and(|d| d.is_ascii_alphanumeric()) && c.all(|x| x.is_ascii_alphanumeric() || matches!(x, '.' | '_' | '-'))
}

fn la_hex(s: &str, n: usize) -> bool {
    s.len() == n && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// Byte SHA256SUMS → [(tên, sha256)] theo thứ tự dòng; không phải ASCII, dòng lạ (kể cả CR), tên lặp / là SHA256SUMS, trống → None
/// (= ban_tho.doc_ke).
pub fn doc_ke(b: &[u8]) -> Option<Vec<(String, String)>> {
    if !b.is_ascii() {
        return None;
    }
    let chu = std::str::from_utf8(b).ok()?;
    let mut dong: Vec<&str> = chu.split('\n').collect();
    if dong.last() == Some(&"") {
        dong.pop();
    }
    let mut ke: Vec<(String, String)> = Vec::new();
    for d in dong {
        let (sha, ten) = d.split_once("  ")?;
        if !la_hex(sha, 64) || !ten_dung(ten) || ten == TEN_KE || ke.iter().any(|(t, _)| t == ten) {
            return None;
        }
        ke.push((ten.to_string(), sha.to_string()));
    }
    (!ke.is_empty()).then_some(ke)
}

fn sha_tep(p: &Path) -> std::io::Result<String> {
    let mut f = fs::File::open(p)?;
    let mut h = Sha256::new();
    let mut b = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut b)?;
        if n == 0 {
            break;
        }
        h.update(b.get(..n).unwrap_or_default());
    }
    Ok(py::hex(&h.finalize()))
}

/// Chạy thử nhị phân máy thợ mới (`--help`, mã 0) trước khi thay.
pub fn chay_thu(exe: &Path) -> bool {
    let mut c = std::process::Command::new(exe);
    c.arg("--help")
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    crate::chay::khong_cua_so(&mut c);
    c.status().is_ok_and(|s| s.success())
}

/// Dọn tệp cũ còn sót ở `_cap_nhat/cu` (bản cũ lúc đó đang chạy nên chưa xóa được) và `_cap_nhat/moi` (lượt hỏng giữa chừng).
pub fn don(thu_muc: &Path) {
    let tam = thu_muc.join(TAM);
    let _ = fs::remove_dir_all(tam.join("moi"));
    if let Ok(ds) = fs::read_dir(tam.join("cu")) {
        for f in ds.flatten() {
            let _ = fs::remove_file(f.path());
        }
    }
    let _ = fs::remove_dir(tam.join("cu"));
    let _ = fs::remove_dir(&tam);
}

/// Đặt các tệp `moi/<tên>` (bộ mới, SHA256SUMS sau cùng) vào `thu_muc`; tệp của bộ cũ / bộ mới đang có dời sang `_cap_nhat/cu`.
/// Hỏng giữa chừng → thư mục như trước khi gọi.
fn dat(thu_muc: &Path, moi: &Path, ten_moi: &[String], ten_cu: &[String]) -> Result<(), String> {
    let cu = thu_muc.join(TAM).join("cu");
    let loi = |e: std::io::Error| format!("không thay được nhị phân trong {}: {e}", cau_hinh::tep::chu(thu_muc));
    fs::create_dir_all(&cu).map_err(loi)?;
    let dau = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    let mut can_doi: Vec<&String> = ten_cu.iter().chain(ten_moi).collect();
    can_doi.sort();
    can_doi.dedup();
    let ke = TEN_KE.to_string();
    let mut da_doi: Vec<(PathBuf, PathBuf)> = Vec::new();
    let mut da_dat: Vec<PathBuf> = Vec::new();
    let mut lam = || -> std::io::Result<()> {
        for t in can_doi.iter().copied().chain([&ke]) {
            let p = thu_muc.join(t);
            if p.is_file() {
                let dich = cu.join(format!("{t}.{dau}"));
                fs::rename(&p, &dich)?;
                da_doi.push((p, dich));
            }
        }
        for t in ten_moi.iter().chain([&ke]) {
            fs::rename(moi.join(t), thu_muc.join(t))?;
            da_dat.push(thu_muc.join(t));
        }
        Ok(())
    };
    if let Err(e) = lam() {
        for p in da_dat.iter().rev() {
            let _ = fs::remove_file(p);
        }
        for (goc, dich) in da_doi.iter().rev() {
            let _ = fs::rename(dich, goc);
        }
        return Err(loi(e));
    }
    Ok(())
}

/// Một lượt hỏi + cập nhật thư mục cài `thu_muc` → Ok(Some(bản)) đã thay, Ok(None) không có bản mới / máy chủ chưa phát (máy chủ cũ
/// không có tuyến: 404 / 405; 403 — khóa thợ chưa được mở tuyến này), Err(câu) không cập nhật được — thư mục giữ nguyên bản cũ.
/// `chay_thu`: kiểm nhị phân máy thợ mới chạy được.
pub fn mot_luot(mc: &MayChu, thu_muc: &Path, chay_thu: &dyn Fn(&Path) -> bool) -> Result<Option<String>, String> {
    let ke_cu = fs::read(thu_muc.join(TEN_KE)).map_err(|e| format!("không đọc được {TEN_KE} của thư mục cài ({e})"))?;
    let tt = match mc.goi(Method::GET, "/api/v1/tho/ban-rust", None, None, false) {
        Ok(t) => t,
        Err(Loi::MayChu { ma: Some(403..=405), .. }) => return Ok(None),
        Err(e) => return Err(format!("hỏi bản mới không được: {e}")),
    };
    let dau = tt.lay("dau").and_then(J::chu).unwrap_or_default().to_string();
    let ban = tt.lay("ban").and_then(J::chu).unwrap_or_default().to_string();
    if !la_hex(&dau, 64) || dau.get(..12) != Some(ban.as_str()) {
        return Err("máy chủ trả bộ nhị phân dạng lạ".into());
    }
    if dau == py::hex(&Sha256::digest(&ke_cu)) {
        return Ok(None);
    }
    dat_bo(mc, thu_muc, &dau, &ban, &ke_cu, chay_thu).map(|()| Some(ban))
}

/// Bộ cài `banin-cai`: tải bộ máy chủ đang phát vào `thu_muc` (thư mục mới, hay cài lại — tệp của bộ cũ ghi trong SHA256SUMS dời đi)
/// → bản. Chưa phát / máy chủ cũ / lỗi → Err(câu); thư mục giữ như trước.
pub fn cai_bo(mc: &MayChu, thu_muc: &Path, chay_thu: &dyn Fn(&Path) -> bool) -> Result<String, String> {
    let tt = match mc.goi(Method::GET, "/api/v1/tho/ban-rust", None, None, false) {
        Ok(t) => t,
        Err(Loi::MayChu { ma: Some(404 | 405), .. }) => {
            return Err(
                "Máy chủ chưa phát bộ nhị phân máy thợ (hay bản mã máy chủ chưa có tuyến này) — quản trị viên chạy trung_tam/trien_khai/phat_hanh_tho.py"
                    .into(),
            );
        }
        Err(e) => return Err(format!("Hỏi bộ nhị phân máy thợ không được: {e}")),
    };
    let dau = tt.lay("dau").and_then(J::chu).unwrap_or_default().to_string();
    let ban = tt.lay("ban").and_then(J::chu).unwrap_or_default().to_string();
    if !la_hex(&dau, 64) || dau.get(..12) != Some(ban.as_str()) {
        return Err("máy chủ trả bộ nhị phân dạng lạ".into());
    }
    let ke_cu = fs::read(thu_muc.join(TEN_KE)).unwrap_or_default();
    dat_bo(mc, thu_muc, &dau, &ban, &ke_cu, chay_thu).map(|()| ban)
}

fn dat_bo(mc: &MayChu, thu_muc: &Path, dau: &str, ban: &str, ke_cu: &[u8], chay_thu: &dyn Fn(&Path) -> bool) -> Result<(), String> {
    let moi = thu_muc.join(TAM).join("moi");
    let kq = tai_va_dat(mc, thu_muc, &moi, dau, ban, ke_cu, chay_thu);
    don(thu_muc); // tệp tải dở; bản cũ đã dời mà không còn chạy
    kq
}

fn tai_va_dat(
    mc: &MayChu,
    thu_muc: &Path,
    moi: &Path,
    dau: &str,
    ban: &str,
    ke_cu: &[u8],
    chay_thu: &dyn Fn(&Path) -> bool,
) -> Result<(), String> {
    let _ = fs::remove_dir_all(moi);
    fs::create_dir_all(moi).map_err(|e| format!("không tạo được thư mục tạm ({e})"))?;
    let tai = |ten: &str| -> Result<String, String> {
        let part = moi.join(format!("{ten}.part"));
        mc.tai_ve(&format!("/api/v1/tho/ban-rust/{ban}/tep/{ten}"), &part)
            .map_err(|e| format!("tải {ten} không được: {e}"))?;
        let sha = sha_tep(&part).map_err(|e| format!("không đọc được {ten} vừa tải ({e})"))?;
        fs::rename(&part, moi.join(ten)).map_err(|e| format!("không đặt được {ten} ({e})"))?;
        Ok(sha)
    };
    if tai(TEN_KE)? != dau {
        return Err(format!("{TEN_KE} tải về sai mã kiểm — bỏ, giữ bản đang chạy"));
    }
    let ke_byte = fs::read(moi.join(TEN_KE)).map_err(|e| format!("không đọc được {TEN_KE} vừa tải ({e})"))?;
    let ke = doc_ke(&ke_byte).ok_or_else(|| format!("{TEN_KE} của máy chủ dạng lạ"))?;
    if CAN.iter().any(|c| !ke.iter().any(|(t, _)| t == c)) {
        return Err(format!("bộ nhị phân thiếu {}", CAN.join(" / ")));
    }
    for (ten, sha) in &ke {
        if &tai(ten)? != sha {
            return Err(format!("{ten} tải về sai mã kiểm — bỏ, giữ bản đang chạy"));
        }
    }
    if !chay_thu(&moi.join(CAN[0])) {
        return Err(format!("{} bản mới không chạy được — bỏ, giữ bản đang chạy", CAN[0]));
    }
    let ten_moi: Vec<String> = ke.into_iter().map(|(t, _)| t).collect();
    let ten_cu: Vec<String> = doc_ke(ke_cu).unwrap_or_default().into_iter().map(|(t, _)| t).collect();
    dat(thu_muc, moi, &ten_moi, &ten_cu)
}

/// Trạng thái tự cập nhật của một lần `chay`.
pub struct CapNhat {
    thu_muc: PathBuf,
    nhip: Duration,
    lan_cuoi: Option<Instant>,
}

impl CapNhat {
    /// Bật khi chạy dưới vỏ giu-chay, thư mục nhị phân có SHA256SUMS, biến tắt khác "0"; dọn phần sót của lần trước.
    pub fn moi() -> Option<CapNhat> {
        if std::env::var_os(nen::BIEN_VO).is_none_or(|x| x.is_empty()) || std::env::var(BIEN_TAT).is_ok_and(|x| x.trim() == "0") {
            return None;
        }
        let thu_muc = std::env::current_exe().ok()?.parent()?.to_path_buf();
        if !thu_muc.join(TEN_KE).is_file() {
            return None;
        }
        don(&thu_muc);
        let giay = std::env::var(BIEN_NHIP)
            .ok()
            .and_then(|x| x.trim().parse::<u64>().ok())
            .unwrap_or(GIAY_NHIP);
        Some(CapNhat {
            thu_muc,
            nhip: Duration::from_secs(giay),
            lan_cuoi: None,
        })
    }

    /// Lúc rảnh: tới lượt thì hỏi → true khi đã thay bản (vòng nhận việc thoát mã 3).
    pub fn luc_ranh(&mut self, mc: &MayChu) -> bool {
        if self.lan_cuoi.is_some_and(|l| l.elapsed() < self.nhip) {
            return false;
        }
        self.lan_cuoi = Some(Instant::now());
        match mot_luot(mc, &self.thu_muc, &chay_thu) {
            Ok(Some(ban)) => {
                nhat_ky::info(&format!("đã cập nhật nhị phân Rust lên bộ {ban} — thoát để chạy bản mới"));
                true
            }
            Ok(None) => false,
            Err(c) => {
                nhat_ky::canh_bao(&format!("không cập nhật được nhị phân Rust: {c}"));
                false
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{BufRead, BufReader, Write};
    use std::net::TcpListener;
    use std::sync::{Arc, Mutex};

    type Vet = Arc<Mutex<Vec<String>>>;

    /// Máy chủ giả: đường → (mã, thân, số byte khai trong Content-Length — lớn hơn thân là "tải đứt": đóng kết nối giữa chừng).
    fn may_chu(tra: Vec<(String, u16, Vec<u8>, usize)>) -> (String, Vet) {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}", l.local_addr().unwrap());
        let vet: Vet = Vet::default();
        let vet2 = Arc::clone(&vet);
        std::thread::spawn(move || {
            for s in l.incoming() {
                let Ok(mut s) = s else { return };
                let mut r = BufReader::new(s.try_clone().unwrap());
                let mut dau = String::new();
                let _ = r.read_line(&mut dau);
                loop {
                    let mut h = String::new();
                    if r.read_line(&mut h).is_err() || h.trim().is_empty() {
                        break;
                    }
                }
                let duong = dau.split_whitespace().nth(1).unwrap_or_default().to_string();
                vet2.lock().unwrap().push(duong.clone());
                let (ma, than, dai) = tra
                    .iter()
                    .find(|(d, ..)| *d == duong)
                    .map(|(_, m, t, n)| (*m, t.clone(), *n))
                    .unwrap_or((404, br#"{"ma": "khong_co", "loi": "Khong co"}"#.to_vec(), 0));
                let dai = if dai == 0 { than.len() } else { dai };
                let _ = write!(s, "HTTP/1.1 {ma} X\r\nContent-Length: {dai}\r\nConnection: close\r\n\r\n");
                let _ = s.write_all(&than);
                let _ = s.flush();
            }
        });
        (url, vet)
    }

    fn sha(b: &[u8]) -> String {
        py::hex(&Sha256::digest(b))
    }

    fn ke(tep: &[(&str, &[u8])]) -> Vec<u8> {
        tep.iter()
            .map(|(t, b)| format!("{}  {t}\n", sha(b)))
            .collect::<String>()
            .into_bytes()
    }

    struct Bo {
        tra: Vec<(String, u16, Vec<u8>, usize)>,
    }

    /// Bộ máy chủ phát: JSON + SHA256SUMS + từng tệp.
    fn bo(tep: &[(&str, &[u8])]) -> Bo {
        let k = ke(tep);
        let dau = sha(&k);
        let ban = &dau[..12];
        let mut tra = vec![(
            "/api/v1/tho/ban-rust".to_string(),
            200,
            format!(r#"{{"ban": "{ban}", "dau": "{dau}", "tep": []}}"#).into_bytes(),
            0,
        )];
        tra.push((format!("/api/v1/tho/ban-rust/{ban}/tep/SHA256SUMS"), 200, k, 0));
        for (t, b) in tep {
            tra.push((format!("/api/v1/tho/ban-rust/{ban}/tep/{t}"), 200, b.to_vec(), 0));
        }
        Bo { tra }
    }

    fn thu_muc(ten: &str, tep: &[(&str, &[u8])]) -> PathBuf {
        let d = std::env::temp_dir().join(format!("banin_cap_nhat_{ten}_{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        for (t, b) in tep {
            fs::write(d.join(t), b).unwrap();
        }
        fs::write(d.join(TEN_KE), ke(tep)).unwrap();
        fs::write(d.join("cau_hinh.json"), b"{}").unwrap(); // tệp khác của thư mục cài: không đụng
        d
    }

    fn noi_dung(d: &Path) -> Vec<(String, Vec<u8>)> {
        let mut v: Vec<(String, Vec<u8>)> = fs::read_dir(d)
            .unwrap()
            .flatten()
            .filter(|f| f.path().is_file())
            .map(|f| (f.file_name().to_string_lossy().into_owned(), fs::read(f.path()).unwrap()))
            .collect();
        v.sort();
        v
    }

    const CU: [(&str, &[u8]); 3] = [("banin-tho.exe", b"tho cu"), ("banin-tho-nen.exe", b"nen cu"), ("bo.exe", b"bo")];
    const MOI: [(&str, &[u8]); 3] = [
        ("banin-tho.exe", b"tho moi"),
        ("banin-tho-nen.exe", b"nen moi"),
        ("banin.exe", b"banin moi"),
    ];

    fn mc(url: &str) -> MayChu {
        MayChu::moi(url, "k").unwrap().khong_nghi()
    }

    #[test]
    fn co_ban_moi_thi_tai_kiem_roi_thay() {
        let d = thu_muc("thuong", &CU);
        let b = bo(&MOI);
        let (url, vet) = may_chu(b.tra);
        let thu_da = Mutex::new(Vec::new());
        let kq = mot_luot(&mc(&url), &d, &|p: &Path| {
            thu_da.lock().unwrap().push(fs::read(p).unwrap());
            true
        });
        let ban = sha(&ke(&MOI))[..12].to_string();
        assert_eq!(kq, Ok(Some(ban.clone())));
        assert_eq!(
            thu_da.into_inner().unwrap(),
            vec![b"tho moi".to_vec()],
            "chạy thử bản mới trước khi thay"
        );
        let mut can: Vec<(String, Vec<u8>)> = MOI.iter().map(|(t, b)| (t.to_string(), b.to_vec())).collect();
        can.push((TEN_KE.into(), ke(&MOI)));
        can.push(("cau_hinh.json".into(), b"{}".to_vec()));
        can.sort();
        assert_eq!(
            noi_dung(&d),
            can,
            "tệp bộ cũ không còn trong bộ mới (bo.exe) bị dời đi, tệp khác giữ"
        );
        assert!(!d.join(TAM).join("moi").exists());
        let vet = vet.lock().unwrap().clone();
        assert_eq!(vet.first().map(String::as_str), Some("/api/v1/tho/ban-rust"));
        assert_eq!(vet.get(1).cloned(), Some(format!("/api/v1/tho/ban-rust/{ban}/tep/SHA256SUMS")));
        // đã cùng bản: chỉ hỏi, không tải gì
        let b = bo(&MOI);
        let (url, vet) = may_chu(b.tra);
        assert_eq!(mot_luot(&mc(&url), &d, &|_: &Path| true), Ok(None));
        assert_eq!(vet.lock().unwrap().len(), 1);
        don(&d);
        assert!(!d.join(TAM).exists());
        let _ = fs::remove_dir_all(&d);
    }

    fn giu_nguyen(ten: &str, sua: impl Fn(&mut Bo), cau: &str) {
        let d = thu_muc(ten, &CU);
        let truoc = noi_dung(&d);
        let mut b = bo(&MOI);
        sua(&mut b);
        let (url, _) = may_chu(b.tra);
        let kq = mot_luot(&mc(&url), &d, &|_: &Path| true);
        assert!(matches!(&kq, Err(c) if c.contains(cau)), "{ten}: {kq:?}");
        assert_eq!(noi_dung(&d), truoc, "{ten}: thư mục cài giữ nguyên");
        assert!(!d.join(TAM).join("moi").exists(), "{ten}: không để lại tệp tải dở");
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn sai_ma_kiem_tai_dut_dang_la_giu_ban_cu() {
        giu_nguyen("sai_sha", |b| b.tra[4].2 = b"banin khac".to_vec(), "banin.exe tải về sai mã kiểm");
        giu_nguyen("sai_ke", |b| b.tra[1].2.push(b'\n'), "SHA256SUMS tải về sai mã kiểm");
        giu_nguyen("tai_dut", |b| b.tra[2].3 = 100_000, "tải banin-tho.exe không được");
        giu_nguyen("tep_404", |b| b.tra[3].1 = 404, "tải banin-tho-nen.exe không được");
        giu_nguyen("json_la", |b| b.tra[0].2 = br#"{"ban": "x", "dau": "y"}"#.to_vec(), "dạng lạ");
        giu_nguyen("may_chu_500", |b| b.tra[0].1 = 500, "hỏi bản mới không được");
        // SHA256SUMS dạng lạ / thiếu nhị phân máy thợ: dựng lại bộ cho đúng dau
        for (ten, k, cau) in [
            ("ke_crlf", format!("{}  banin-tho.exe\r\n", sha(b"x")), "dạng lạ"),
            ("ke_duong_dan", format!("{}  ../banin-tho.exe\n", sha(b"x")), "dạng lạ"),
            ("ke_thieu", format!("{}  banin-tho.exe\n", sha(b"tho moi")), "thiếu"),
        ] {
            giu_nguyen(
                ten,
                |b| {
                    let dau = sha(k.as_bytes());
                    b.tra = vec![
                        (
                            "/api/v1/tho/ban-rust".into(),
                            200,
                            format!(r#"{{"ban": "{}", "dau": "{dau}"}}"#, &dau[..12]).into_bytes(),
                            0,
                        ),
                        (
                            format!("/api/v1/tho/ban-rust/{}/tep/SHA256SUMS", &dau[..12]),
                            200,
                            k.clone().into_bytes(),
                            0,
                        ),
                    ];
                },
                cau,
            );
        }
    }

    #[test]
    fn chay_thu_hong_giu_ban_cu() {
        let d = thu_muc("chay_thu", &CU);
        let truoc = noi_dung(&d);
        let (url, _) = may_chu(bo(&MOI).tra);
        let kq = mot_luot(&mc(&url), &d, &|_: &Path| false);
        assert!(matches!(&kq, Err(c) if c.contains("không chạy được")), "{kq:?}");
        assert_eq!(noi_dung(&d), truoc);
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn may_chu_cu_hay_chua_phat_thi_thoi() {
        let d = thu_muc("chua_phat", &CU);
        let truoc = noi_dung(&d);
        for ma in [403u16, 404, 405] {
            let (url, vet) = may_chu(vec![("/api/v1/tho/ban-rust".into(), ma, b"{}".to_vec(), 0)]);
            assert_eq!(mot_luot(&mc(&url), &d, &|_: &Path| true), Ok(None), "{ma}");
            assert_eq!(vet.lock().unwrap().len(), 1);
        }
        assert_eq!(noi_dung(&d), truoc);
        let _ = fs::remove_dir_all(&d);
    }

    /// Đặt bản mới hỏng giữa chừng (chỗ đặt tệp thứ hai là một thư mục): mọi tệp trả về y nguyên.
    #[test]
    fn dat_hong_giua_chung_tra_ban_cu() {
        let d = thu_muc("dat_hong", &CU);
        fs::create_dir(d.join("banin.exe")).unwrap();
        let truoc = noi_dung(&d);
        let (url, _) = may_chu(bo(&MOI).tra);
        let kq = mot_luot(&mc(&url), &d, &|_: &Path| true);
        assert!(matches!(&kq, Err(c) if c.contains("không thay được")), "{kq:?}");
        assert_eq!(noi_dung(&d), truoc);
        let _ = fs::remove_dir_all(&d);
    }

    /// Nhị phân của bộ cũ đang chạy: vẫn thay được (đổi tên), tiến trình đang chạy không bị dừng, bản cũ nằm lại _cap_nhat/cu tới
    /// khi tiến trình thoát; don() lần sau xóa được.
    #[cfg(windows)]
    #[test]
    fn exe_dang_chay_van_thay_duoc() {
        let d = thu_muc("dang_chay", &CU);
        let exe = d.join("banin-tho.exe");
        let he = std::env::var_os("SystemRoot")
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from(r"C:\Windows"));
        fs::copy(he.join("System32").join("PING.EXE"), &exe).unwrap();
        let cu = fs::read(&exe).unwrap();
        fs::write(d.join(TEN_KE), ke(&[("banin-tho.exe", &cu), CU[1], CU[2]])).unwrap();
        let mut con = std::process::Command::new(&exe)
            .args(["-n", "30", "127.0.0.1"])
            .stdout(std::process::Stdio::null())
            .spawn()
            .unwrap();
        std::thread::sleep(Duration::from_millis(300));
        let (url, _) = may_chu(bo(&MOI).tra);
        assert!(matches!(mot_luot(&mc(&url), &d, &|_: &Path| true), Ok(Some(_))));
        assert_eq!(fs::read(&exe).unwrap(), b"tho moi");
        assert!(con.try_wait().unwrap().is_none(), "tiến trình đang chạy không bị dừng");
        don(&d);
        assert_eq!(fs::read_dir(d.join(TAM).join("cu")).unwrap().count(), 1, "bản đang chạy nằm lại");
        let _ = con.kill();
        let _ = con.wait();
        don(&d);
        assert!(!d.join(TAM).exists());
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn doc_ke_nhu_ban_python() {
        let a = sha(b"a");
        assert_eq!(
            doc_ke(format!("{a}  banin-tho.exe\n{a}  NGUON").as_bytes()),
            Some(vec![("banin-tho.exe".into(), a.clone()), ("NGUON".into(), a.clone())])
        );
        for la in [
            String::new(),
            "\n".into(),
            format!("{a}  x.exe\n\n"),
            format!("{a} *x.exe\n"),
            format!("{a}  x.exe\n{a}  x.exe\n"),
            format!("{a}  SHA256SUMS\n"),
            format!("{a}  .x\n"),
            format!("{a}  tên.exe\n"),
            format!("{}  x.exe\n", a.to_uppercase()),
        ] {
            assert_eq!(doc_ke(la.as_bytes()), None, "{la:?}");
        }
    }
}
