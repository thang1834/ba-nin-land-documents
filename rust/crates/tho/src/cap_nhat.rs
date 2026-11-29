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
//! thử `banin-tho.exe --help` bản mới (chỉ khi là PE cùng kiểu máy, tối đa 30 giây), rồi mới thay: dời các tệp của bộ cũ + bộ mới đang có trong thư mục sang `_cap_nhat/cu` (Windows
//! cho đổi tên cả .exe đang chạy), đặt tệp mới, SHA256SUMS sau cùng; hỏng giữa chừng thì trả bản cũ về. Xong → vòng nhận việc thoát mã 3,
//! vỏ chạy lại `banin-tho.exe` bản mới (vỏ `banin-tho-nen.exe` đang chạy giữ bản cũ tới lần tác vụ chạy lại). Tệp khác trong thư mục cài
//! không đụng. Chỉ tải từ máy chủ trung tâm đang nối (đường dẫn dựng ở đây, không theo `url` máy chủ trả, không theo chuyển hướng —
//! may_chu.rs), và chỉ qua https hay http tới chính máy này ([`KENH_KHONG_AN_TOAN`]). Lượt hỏng thì lượt sau lùi dần (nhịp × 2, tối đa
//! 32 lần nhịp) tới khi một lượt hỏi được.
//!
//! Chữ ký (VH-8, 29/11/2026 — [`ky`]): bộ phải có `KE_KHAI` + `KE_KHAI.sig` (máy quản trị ký lúc phát, ghi trong SHA256SUMS như tệp
//! thường). Sau SHA256SUMS, máy thợ tải hai tệp đó trước, kiểm chữ ký Ed25519 bằng khóa công khai nhúng, kê khai khớp đúng từng dòng
//! SHA256SUMS, đúng kiểu máy, số phát hành không nhỏ hơn bộ đang cài (không lùi) — rồi mới tải nhị phân (sha256 từng tệp), chạy thử và thay.
//! Thiếu / sai chữ ký → không cập nhật, ghi nhật ký, chạy tiếp bản cũ. Bộ cũ chưa ký (phat_hanh_tho.py trước VH-8) không bao giờ được
//! nhận; máy thợ đời trước VH-8 vẫn cập nhật được lên bộ đã ký theo đường cũ (chỉ sha256 — hai tệp ký với nó là tệp thường).

use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use cau_hinh::json::J;
use reqwest::Method;
use sha2::{Digest, Sha256};

use crate::may_chu::{Loi, MayChu};
use crate::{nen, nhat_ky, py};

pub mod ky;

pub const TEN_KE: &str = "SHA256SUMS";
/// `0` = tắt tự cập nhật
pub const BIEN_TAT: &str = "BANIN_THO_TU_CAP_NHAT";
/// giây giữa hai lần hỏi (chỉ để thử)
pub const BIEN_NHIP: &str = "BANIN_THO_GIAY_CAP_NHAT";
pub const GIAY_NHIP: u64 = 600;
pub const TAM: &str = "_cap_nhat";
/// bộ thiếu hai tệp này thì vỏ không chạy lại được máy thợ: không nhận (= ban_tho.CAN)
pub const CAN: [&str; 2] = ["banin-tho.exe", "banin-tho-nen.exe"];

/// Nhị phân chỉ nhận qua https, hay http tới chính máy này (may_chu::kenh_an_toan): http tới máy khác thì kẻ đứng giữa thay được cả bản
/// kê lẫn nhị phân (sha256 lấy từ cùng kênh đó).
pub const KENH_KHONG_AN_TOAN: &str =
    "địa chỉ máy chủ không phải https:// (http:// chỉ nhận tới chính máy này) — không tải nhị phân qua kênh không mã hóa";
/// lượt hỏng liên tiếp thứ k thì chờ nhịp × 2^k, tối đa 2^5 (10 phút → 5 giờ 20 phút): bộ đang phát hỏng / bị trình diệt virus chặn thì
/// không tải lại cả bộ mỗi 10 phút mãi
const LUI_TOI_DA: u32 = 5;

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

/// Giây chờ `--help` của bản mới: quá thì coi như không chạy được và giết (bản thiếu DLL làm bộ nạp của Windows hiện hộp thoại lỗi chờ
/// người bấm — máy thợ chạy nền không có ai bấm)
const GIAY_CHAY_THU: u64 = 30;

/// Kiểu máy (IMAGE_FILE_HEADER.Machine) của tệp PE; `None` = không phải PE (thiếu "MZ" / "PE\0\0") hay đọc không được.
fn kieu_may_pe(p: &Path) -> Option<u16> {
    use std::io::{Seek, SeekFrom};
    let mut f = fs::File::open(p).ok()?;
    let mut dos = [0u8; 0x40];
    f.read_exact(&mut dos).ok()?;
    if dos.get(..2)? != b"MZ" {
        return None;
    }
    let pe = u64::from(u32::from_le_bytes(dos.get(0x3c..0x40)?.try_into().ok()?));
    f.seek(SeekFrom::Start(pe)).ok()?;
    let mut dau = [0u8; 6];
    f.read_exact(&mut dau).ok()?;
    let [p, e, z1, z2, m0, m1] = dau;
    ((p, e, z1, z2) == (b'P', b'E', 0, 0)).then_some(u16::from_le_bytes([m0, m1]))
}

/// Chạy thử nhị phân máy thợ mới (`--help`, mã 0) trước khi thay. Không phải PE cùng kiểu máy với bản đang chạy thì KHÔNG chạy: tiến trình
/// con thừa chế độ lỗi của cha, cha không đặt SEM_FAILCRITICALERRORS (máy chạy CI: cha là runner) thì Windows hiện hộp thoại "không chạy
/// được trên máy này" ngay trong CreateProcess và chờ mãi (CI 28/11/2026: ca bản mới không chạy được treo tới khi test bị giết).
pub fn chay_thu(exe: &Path) -> bool {
    if cfg!(windows) {
        // chỉ Windows mới hiện hộp thoại lỗi bộ nạp; máy khác (ELF) giữ cách cũ, chỉ có hạn GIAY_CHAY_THU
        let cua_ta = std::env::current_exe().ok().and_then(|e| kieu_may_pe(&e));
        match (kieu_may_pe(exe), cua_ta) {
            (None, _) => return false,
            (Some(m), Some(ta)) if m != ta => return false,
            _ => {}
        }
    }
    let mut c = std::process::Command::new(exe);
    c.arg("--help")
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    crate::chay::khong_cua_so(&mut c);
    let Ok(mut con) = c.spawn() else { return false };
    let het = Instant::now() + Duration::from_secs(GIAY_CHAY_THU);
    loop {
        match con.try_wait() {
            Ok(Some(s)) => return s.success(),
            Ok(None) if Instant::now() < het => std::thread::sleep(Duration::from_millis(50)),
            _ => {
                let _ = con.kill();
                let _ = con.wait();
                return false;
            }
        }
    }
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
/// `khoa`: khóa công khai được tin ([`ky::khoa_tin`]); `chay_thu`: kiểm nhị phân máy thợ mới chạy được.
pub fn mot_luot(mc: &MayChu, thu_muc: &Path, khoa: &[ky::Khoa], chay_thu: &dyn Fn(&Path) -> bool) -> Result<Option<String>, String> {
    if !mc.kenh_an_toan() {
        return Err(KENH_KHONG_AN_TOAN.into());
    }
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
    dat_bo(mc, thu_muc, &dau, &ban, &ke_cu, khoa, chay_thu, &|| {}).map(|()| Some(ban))
}

/// Bộ cài `banin-cai`: tải bộ máy chủ đang phát vào `thu_muc` (thư mục mới, hay cài lại — tệp của bộ cũ ghi trong SHA256SUMS dời đi)
/// → bản. Chưa phát / máy chủ cũ / lỗi → Err(câu); thư mục giữ như trước. `truoc_khi_thay`: gọi sau khi bộ đã tải + kiểm chữ ký +
/// sha256 + chạy thử xong, ngay trước khi tráo tệp (bộ cài dừng máy thợ đang chạy ở đây — bộ hỏng thì máy thợ cũ không bị dừng).
pub fn cai_bo(
    mc: &MayChu,
    thu_muc: &Path,
    khoa: &[ky::Khoa],
    chay_thu: &dyn Fn(&Path) -> bool,
    truoc_khi_thay: &dyn Fn(),
) -> Result<String, String> {
    if !mc.kenh_an_toan() {
        return Err(KENH_KHONG_AN_TOAN.into());
    }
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
    dat_bo(mc, thu_muc, &dau, &ban, &ke_cu, khoa, chay_thu, truoc_khi_thay).map(|()| ban)
}

#[allow(clippy::too_many_arguments)]
fn dat_bo(
    mc: &MayChu,
    thu_muc: &Path,
    dau: &str,
    ban: &str,
    ke_cu: &[u8],
    khoa: &[ky::Khoa],
    chay_thu: &dyn Fn(&Path) -> bool,
    truoc_khi_thay: &dyn Fn(),
) -> Result<(), String> {
    let moi = thu_muc.join(TAM).join("moi");
    let kq = tai_va_dat(mc, thu_muc, &moi, dau, ban, ke_cu, khoa, chay_thu, truoc_khi_thay);
    don(thu_muc); // tệp tải dở; bản cũ đã dời mà không còn chạy
    kq
}

/// Số phát hành của bộ đang cài (KE_KHAI trong thư mục cài; không có — cài từ bộ chưa ký — thì 0).
fn phat_cu(thu_muc: &Path) -> u64 {
    fs::read(thu_muc.join(ky::TEN_KE_KHAI))
        .ok()
        .and_then(|b| ky::doc_ke_khai(&b))
        .map_or(0, |k| k.phat)
}

fn gio(phat: u64) -> String {
    i64::try_from(phat)
        .ok()
        .and_then(|g| chrono::DateTime::from_timestamp(g, 0))
        .map_or_else(
            || phat.to_string(),
            |g| g.with_timezone(&chrono::Local).format("%d/%m/%Y %H:%M:%S").to_string(),
        )
}

/// Kê khai đã ký khớp bộ: đúng kiểu máy này, đúng từng dòng SHA256SUMS (trừ hai tệp ký), số phát hành không nhỏ hơn bộ đang cài
/// (bằng nhau được: `banin-cai cai` lại cùng bộ, hay mất điện giữa lúc tráo để KE_KHAI mới cạnh SHA256SUMS cũ — bộ vẫn phải ký đúng).
fn kiem_ke_khai(kk: &ky::KeKhai, ke: &[(String, String)], phat_cu: u64) -> Result<(), String> {
    let may = ky::kieu_may_nay();
    if kk.kieu_may != may {
        return Err(format!("bộ dựng cho {}, máy này {may} — bỏ, giữ bản đang chạy", kk.kieu_may));
    }
    let mut a: Vec<&(String, String)> = kk.tep.iter().collect();
    let mut b: Vec<&(String, String)> = ke.iter().filter(|(t, _)| t != ky::TEN_KE_KHAI && t != ky::TEN_CHU_KY).collect();
    a.sort();
    b.sort();
    if a != b {
        return Err(format!("{} không khớp {TEN_KE} — bỏ, giữ bản đang chạy", ky::TEN_KE_KHAI));
    }
    if kk.phat < phat_cu {
        return Err(format!(
            "bộ phát lúc {} cũ hơn bộ đang cài (phát lúc {}) — không lùi bản, giữ bản đang chạy",
            gio(kk.phat),
            gio(phat_cu)
        ));
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
fn tai_va_dat(
    mc: &MayChu,
    thu_muc: &Path,
    moi: &Path,
    dau: &str,
    ban: &str,
    ke_cu: &[u8],
    khoa: &[ky::Khoa],
    chay_thu: &dyn Fn(&Path) -> bool,
    truoc_khi_thay: &dyn Fn(),
) -> Result<(), String> {
    let _ = fs::remove_dir_all(moi);
    fs::create_dir_all(moi).map_err(|e| format!("không tạo được thư mục tạm ({e})"))?;
    // SHA256SUMS + hai tệp ký: tệp chữ nhỏ — chặn cỡ trước khi tải hết / đọc vào bộ nhớ
    let tai = |ten: &str| -> Result<String, String> {
        let part = moi.join(format!("{ten}.part"));
        let toi_da = [TEN_KE, ky::TEN_KE_KHAI, ky::TEN_CHU_KY].contains(&ten).then_some(ky::TOI_DA);
        mc.tai_ve_toi_da(&format!("/api/v1/tho/ban-rust/{ban}/tep/{ten}"), &part, toi_da)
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
    // chữ ký TRƯỚC khi tải nhị phân: bộ chưa ký / ký sai / bộ cũ phát lại thì không tải gì thêm
    let ten_ky = [ky::TEN_KE_KHAI, ky::TEN_CHU_KY];
    if ten_ky.iter().any(|c| !ke.iter().any(|(t, _)| t == c)) {
        return Err(format!(
            "bộ {ban} chưa có chữ ký ({}) — máy thợ này chỉ nhận bộ đã ký (phat_hanh_tho.py), giữ bản đang chạy",
            ten_ky.join(" + ")
        ));
    }
    for (ten, sha) in ke.iter().filter(|(t, _)| ten_ky.contains(&t.as_str())) {
        if &tai(ten)? != sha {
            return Err(format!("{ten} tải về sai mã kiểm — bỏ, giữ bản đang chạy"));
        }
    }
    let doc = |ten: &str| fs::read(moi.join(ten)).map_err(|e| format!("không đọc được {ten} vừa tải ({e})"));
    let kk_byte = doc(ky::TEN_KE_KHAI)?;
    let van_tay = ky::kiem(&kk_byte, &doc(ky::TEN_CHU_KY)?, khoa).map_err(|c| format!("{c} — bỏ bộ {ban}, giữ bản đang chạy"))?;
    let kk = ky::doc_ke_khai(&kk_byte).ok_or_else(|| format!("{} của bộ {ban} dạng lạ — bỏ, giữ bản đang chạy", ky::TEN_KE_KHAI))?;
    kiem_ke_khai(&kk, &ke, phat_cu(thu_muc))?;
    for (ten, sha) in ke.iter().filter(|(t, _)| !ten_ky.contains(&t.as_str())) {
        if &tai(ten)? != sha {
            return Err(format!("{ten} tải về sai mã kiểm — bỏ, giữ bản đang chạy"));
        }
    }
    if !chay_thu(&moi.join(CAN[0])) {
        return Err(format!("{} bản mới không chạy được — bỏ, giữ bản đang chạy", CAN[0]));
    }
    nhat_ky::info(&format!(
        "bộ {ban}: chữ ký hợp lệ (khóa {van_tay}), phát lúc {}, commit {}",
        gio(kk.phat),
        py::dau(&kk.commit, 12)
    ));
    truoc_khi_thay();
    let ten_moi: Vec<String> = ke.into_iter().map(|(t, _)| t).collect();
    let ten_cu: Vec<String> = doc_ke(ke_cu).unwrap_or_default().into_iter().map(|(t, _)| t).collect();
    dat(thu_muc, moi, &ten_moi, &ten_cu)
}

/// Trạng thái tự cập nhật của một lần `chay`.
pub struct CapNhat {
    thu_muc: PathBuf,
    nhip: Duration,
    lan_cuoi: Option<Instant>,
    /// số lượt hỏng liên tiếp (lùi dần nhịp hỏi)
    hong: u32,
    /// kênh tới máy chủ không an toàn: đã báo một lần, không hỏi nữa
    tat: bool,
    /// khóa ký thử (ky::BIEN_KHOA_THU) — chỉ dùng khi máy chủ là http tới chính máy này
    khoa_thu: Vec<ky::Khoa>,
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
            hong: 0,
            tat: false,
            khoa_thu: ky::khoa_thu_tu_bien(),
        })
    }

    /// Khoảng chờ trước lượt hỏi kế: nhịp, gấp đôi sau mỗi lượt hỏng liên tiếp (tối đa 2^[`LUI_TOI_DA`] lần nhịp).
    fn cho(&self) -> Duration {
        self.nhip.saturating_mul(1 << self.hong.min(LUI_TOI_DA))
    }

    /// Lúc rảnh: tới lượt thì hỏi → true khi đã thay bản (vòng nhận việc thoát mã 3).
    pub fn luc_ranh(&mut self, mc: &MayChu) -> bool {
        self.luc_ranh_voi(mc, &chay_thu)
    }

    fn luc_ranh_voi(&mut self, mc: &MayChu, chay_thu: &dyn Fn(&Path) -> bool) -> bool {
        if self.tat {
            return false;
        }
        if !mc.kenh_an_toan() {
            self.tat = true;
            nhat_ky::canh_bao(&format!("không tự cập nhật nhị phân Rust: {KENH_KHONG_AN_TOAN}"));
            return false;
        }
        if self.lan_cuoi.is_some_and(|l| l.elapsed() < self.cho()) {
            return false;
        }
        self.lan_cuoi = Some(Instant::now());
        match mot_luot(mc, &self.thu_muc, &ky::khoa_tin(mc, &self.khoa_thu), chay_thu) {
            Ok(Some(ban)) => {
                nhat_ky::info(&format!("đã cập nhật nhị phân Rust lên bộ {ban} — thoát để chạy bản mới"));
                true
            }
            Ok(None) => {
                self.hong = 0;
                false
            }
            Err(c) => {
                self.hong = self.hong.saturating_add(1);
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

    fn ke<T: AsRef<str>, B: AsRef<[u8]>>(tep: &[(T, B)]) -> Vec<u8> {
        tep.iter()
            .map(|(t, b)| format!("{}  {}\n", sha(b.as_ref()), t.as_ref()))
            .collect::<String>()
            .into_bytes()
    }

    struct Bo {
        tra: Vec<(String, u16, Vec<u8>, usize)>,
    }

    /// hạt khóa ký thử mà máy thợ trong test tin
    const K: u8 = 1;

    fn khoa() -> Vec<ky::Khoa> {
        vec![ky::tests::cap(K).1]
    }

    /// Kê khai của bộ CI `tep`, phát lúc `phat`, cho kiểu máy `may`.
    fn ke_khai<T: AsRef<str>, B: AsRef<[u8]>>(tep: &[(T, B)], phat: u64, may: &str) -> String {
        let mut s = format!("{}\nkieu_may={may}\nphat={phat}\ncommit={}\n", ky::DONG_DAU, "c".repeat(40));
        for (t, b) in tep {
            s += &format!("tep={}  {}\n", sha(b.as_ref()), t.as_ref());
        }
        s
    }

    /// Bộ CI `tep` + KE_KHAI `kk` + chữ ký của nó bằng khóa hạt `h` (như phat_hanh_tho.py).
    fn da_ky(tep: &[(&str, &[u8])], kk: &str, h: u8) -> Vec<(String, Vec<u8>)> {
        let mut v: Vec<(String, Vec<u8>)> = tep.iter().map(|(t, b)| (t.to_string(), b.to_vec())).collect();
        v.push((ky::TEN_KE_KHAI.into(), kk.as_bytes().to_vec()));
        v.push((ky::TEN_CHU_KY.into(), ky::tests::ky(&ky::tests::cap(h).0, kk.as_bytes())));
        v
    }

    /// Bộ máy chủ phát (đã ký bằng khóa K, phát lúc 2): JSON + SHA256SUMS + từng tệp.
    fn bo(tep: &[(&str, &[u8])]) -> Bo {
        bo_tu(&da_ky(tep, &ke_khai(tep, 2, &ky::kieu_may_nay()), K))
    }

    fn bo_tu<T: AsRef<str>, B: AsRef<[u8]>>(tep: &[(T, B)]) -> Bo {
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
            tra.push((
                format!("/api/v1/tho/ban-rust/{ban}/tep/{}", t.as_ref()),
                200,
                b.as_ref().to_vec(),
                0,
            ));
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
        let kq = mot_luot(&mc(&url), &d, &khoa(), &|p: &Path| {
            thu_da.lock().unwrap().push(fs::read(p).unwrap());
            true
        });
        let moi = da_ky(&MOI, &ke_khai(&MOI, 2, &ky::kieu_may_nay()), K);
        let ban = sha(&ke(&moi))[..12].to_string();
        assert_eq!(kq, Ok(Some(ban.clone())));
        assert_eq!(
            thu_da.into_inner().unwrap(),
            vec![b"tho moi".to_vec()],
            "chạy thử bản mới trước khi thay"
        );
        let mut can = moi.clone();
        can.push((TEN_KE.into(), ke(&moi)));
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
        // hai tệp ký tải ngay sau SHA256SUMS, trước mọi nhị phân
        assert_eq!(
            vet.get(2..4).map(<[String]>::to_vec),
            Some(vec![
                format!("/api/v1/tho/ban-rust/{ban}/tep/KE_KHAI"),
                format!("/api/v1/tho/ban-rust/{ban}/tep/KE_KHAI.sig")
            ])
        );
        // đã cùng bản: chỉ hỏi, không tải gì
        let b = bo(&MOI);
        let (url, vet) = may_chu(b.tra);
        assert_eq!(mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true), Ok(None));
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
        let kq = mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true);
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
        let kq = mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| false);
        assert!(matches!(&kq, Err(c) if c.contains("không chạy được")), "{kq:?}");
        assert_eq!(noi_dung(&d), truoc);
        let _ = fs::remove_dir_all(&d);
    }

    fn bo_ky(tep: &[(&str, &[u8])], kk: &str, h: u8) -> Bo {
        bo_tu(&da_ky(tep, kk, h))
    }

    /// Bộ không qua được kiểm chữ ký / kê khai: lỗi có `cau`, không tải nhị phân nào (chỉ SHA256SUMS + hai tệp ký), thư mục cài giữ nguyên.
    fn tu_choi(ten: &str, b: Bo, khoa: &[ky::Khoa], cau: &str) {
        let d = thu_muc(ten, &CU);
        let truoc = noi_dung(&d);
        let (url, vet) = may_chu(b.tra);
        let kq = mot_luot(&mc(&url), &d, khoa, &|_: &Path| true);
        assert!(matches!(&kq, Err(c) if c.contains(cau)), "{ten}: {kq:?}");
        assert_eq!(noi_dung(&d), truoc, "{ten}");
        let tai: Vec<String> = vet
            .lock()
            .unwrap()
            .iter()
            .filter(|x| x.contains("/tep/") && !x.ends_with("/SHA256SUMS") && !x.contains("/tep/KE_KHAI"))
            .cloned()
            .collect();
        assert!(tai.is_empty(), "{ten}: đã tải nhị phân {tai:?}");
        assert!(!d.join(TAM).exists(), "{ten}");
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn chu_ky_thieu_sai_khoa_la_ke_khai_sua_thi_giu_ban_cu() {
        let may = ky::kieu_may_nay();
        let kk = ke_khai(&MOI, 2, &may);
        // bộ chưa ký (phat_hanh_tho.py đời trước VH-8) / chỉ có kê khai, thiếu chữ ký
        tu_choi("chua_ky", bo_tu(&MOI), &khoa(), "chưa có chữ ký");
        let mut thieu = da_ky(&MOI, &kk, K);
        thieu.pop();
        tu_choi("thieu_sig", bo_tu(&thieu), &khoa(), "chưa có chữ ký");
        // ký bằng khóa lạ; máy thợ không nhúng khóa nào
        tu_choi("khoa_la", bo_ky(&MOI, &kk, 9), &khoa(), "không khớp khóa công khai");
        tu_choi("khong_khoa", bo(&MOI), &[], "chưa nhúng khóa");
        // kê khai bị sửa sau khi ký (SHA256SUMS dựng lại cho khớp — như máy chủ bị chiếm); chữ ký hỏng dạng
        let mut sua = da_ky(&MOI, &kk, K);
        sua[3].1 = kk.replace("phat=2", "phat=9").into_bytes();
        tu_choi("ke_khai_sua", bo_tu(&sua), &khoa(), "không khớp khóa công khai");
        let mut hong = da_ky(&MOI, &kk, K);
        hong[4].1 = b"xyz".to_vec();
        tu_choi("sig_hong", bo_tu(&hong), &khoa(), "dạng lạ");
        // ký đúng nhưng kê khai lệch SHA256SUMS: một nhị phân bị thay / kê khai thiếu tệp
        let khac: [(&str, &[u8]); 3] = [MOI[0], MOI[1], ("banin.exe", b"banin doc")];
        tu_choi("ke_khai_lech", bo_tu(&da_ky(&khac, &kk, K)), &khoa(), "không khớp SHA256SUMS");
        let thieu_tep = ke_khai(&MOI[..2], 2, &may);
        tu_choi("ke_khai_thieu", bo_ky(&MOI, &thieu_tep, K), &khoa(), "không khớp SHA256SUMS");
        // kiểu máy khác; kê khai dạng lạ mà vẫn ký đúng
        tu_choi(
            "kieu_may",
            bo_ky(&MOI, &ke_khai(&MOI, 2, "windows-khac"), K),
            &khoa(),
            "dựng cho windows-khac",
        );
        tu_choi("ke_khai_la", bo_ky(&MOI, &kk.replace("kieu_may=", "kieu="), K), &khoa(), "dạng lạ");
    }

    /// Máy chủ phát lại một bộ cũ đã ký (số phát hành nhỏ hơn bộ đang cài): không nhận. Cùng số phát hành (cài lại, mất điện giữa lúc
    /// tráo) thì nhận nếu chữ ký đúng. Quản trị viên ký lại bộ cũ (số mới) thì nhận.
    #[test]
    fn phien_ban_khong_lui() {
        let may = ky::kieu_may_nay();
        let d = thu_muc("lui_ban", &CU);
        let bo_phat = |tep: &[(&str, &[u8])], phat: u64| bo_ky(tep, &ke_khai(tep, phat, &may), K);
        let (url, _) = may_chu(bo_phat(&MOI, 5).tra);
        assert!(matches!(mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true), Ok(Some(_))));
        let sau_5 = noi_dung(&d);
        let khac: [(&str, &[u8]); 3] = [MOI[0], MOI[1], ("banin.exe", b"banin cu hon")];
        for phat in [0, 3, 4] {
            let (url, vet) = may_chu(bo_phat(&khac, phat).tra);
            let kq = mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true);
            assert!(matches!(&kq, Err(c) if c.contains("không lùi bản")), "{phat}: {kq:?}");
            assert_eq!(noi_dung(&d), sau_5);
            assert!(!vet.lock().unwrap().iter().any(|x| x.ends_with("/banin.exe")), "không tải nhị phân");
        }
        // cùng số phát hành mà ký bằng khóa lạ: vẫn từ chối
        let (url, _) = may_chu(bo_ky(&khac, &ke_khai(&khac, 5, &may), 9).tra);
        assert!(mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true).is_err());
        assert_eq!(noi_dung(&d), sau_5);
        let (url, _) = may_chu(bo_phat(&khac, 5).tra);
        assert!(
            matches!(mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true), Ok(Some(_))),
            "cùng số phát hành, ký đúng"
        );
        let (url, _) = may_chu(bo_phat(&MOI, 6).tra);
        assert!(matches!(mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true), Ok(Some(_))));
        let (url, _) = may_chu(bo_phat(&khac, 7).tra);
        assert!(matches!(mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true), Ok(Some(_))));
        assert_eq!(fs::read(d.join("banin.exe")).unwrap(), b"banin cu hon");
        don(&d);
        let _ = fs::remove_dir_all(&d);
    }

    /// `banin-cai cai` hai lần vào cùng thư mục, cùng bộ: lần hai vẫn cài được (cách sửa thư mục cài hỏng). Mất điện giữa lúc tráo (KE_KHAI
    /// mới đã đặt, SHA256SUMS còn của bộ cũ): lượt tự cập nhật sau cài lại đúng bộ đó, không kẹt "không lùi bản".
    #[test]
    fn cai_lai_cung_bo_va_mat_dien_giua_luc_trao() {
        let d = thu_muc("cai_lai", &CU);
        let b = || bo_ky(&MOI, &ke_khai(&MOI, 5, &ky::kieu_may_nay()), K);
        for lan in 0..2 {
            let (url, _) = may_chu(b().tra);
            assert!(cai_bo(&mc(&url), &d, &khoa(), &|_: &Path| true, &|| {}).is_ok(), "lần {lan}");
        }
        let du = noi_dung(&d);
        fs::write(d.join(TEN_KE), ke(&CU)).unwrap(); // tráo dở: SHA256SUMS chưa kịp thay
        let (url, _) = may_chu(b().tra);
        assert!(matches!(mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true), Ok(Some(_))));
        assert_eq!(noi_dung(&d), du);
        don(&d);
        let _ = fs::remove_dir_all(&d);
    }

    /// Bộ cài dừng máy thợ cũ (truoc_khi_thay) chỉ khi bộ mới đã tải + kiểm xong, ngay trước khi tráo; bộ hỏng thì không gọi.
    #[test]
    fn truoc_khi_thay_chi_goi_khi_bo_dung() {
        let d = thu_muc("truoc_khi_thay", &CU);
        let truoc = noi_dung(&d);
        let goi = Mutex::new(Vec::new());
        let hook = || goi.lock().unwrap().push(noi_dung(&d));
        for b in [bo_ky(&MOI, &ke_khai(&MOI, 2, &ky::kieu_may_nay()), 9), bo_tu(&MOI)] {
            let (url, _) = may_chu(b.tra);
            assert!(cai_bo(&mc(&url), &d, &khoa(), &|_: &Path| true, &hook).is_err());
            let (url, _) = may_chu(bo(&MOI).tra);
            assert!(cai_bo(&mc(&url), &d, &khoa(), &|_: &Path| false, &hook).is_err(), "chạy thử hỏng");
        }
        assert!(goi.lock().unwrap().is_empty());
        let (url, _) = may_chu(bo(&MOI).tra);
        assert!(cai_bo(&mc(&url), &d, &khoa(), &|_: &Path| true, &hook).is_ok());
        assert_eq!(
            goi.into_inner().unwrap(),
            vec![truoc],
            "gọi một lần, lúc thư mục cài còn nguyên bộ cũ"
        );
        let _ = fs::remove_dir_all(&d);
    }

    /// SHA256SUMS / KE_KHAI / KE_KHAI.sig dài quá 64 KiB: dừng tải, không đọc vào bộ nhớ, không tải nhị phân.
    #[test]
    fn tep_ky_qua_co_thi_khong_tai() {
        let kk = ke_khai(&MOI, 2, &ky::kieu_may_nay());
        let mut to = da_ky(&MOI, &kk, K);
        to[3].1 = vec![b'a'; 100_000];
        tu_choi("ke_khai_to", bo_tu(&to), &khoa(), "dài quá 65536 byte");
        let mut to = da_ky(&MOI, &kk, K);
        to[4].1 = vec![b'0'; 70_000];
        tu_choi("sig_to", bo_tu(&to), &khoa(), "dài quá 65536 byte");
    }

    /// Khóa thử (biến BANIN_THO_KHOA_KY_THU) chỉ được tin khi máy chủ là http tới chính máy này.
    #[test]
    fn khoa_thu_chi_tin_khi_may_chu_thu() {
        let thu = khoa();
        assert!(ky::khoa_tin(&mc("http://127.0.0.1:9"), &thu).contains(&thu[0]));
        assert!(ky::khoa_tin(&mc("http://localhost:9"), &thu).contains(&thu[0]));
        for xa in ["https://banin.id.vn", "https://127.0.0.1:9", "http://192.0.2.1:9"] {
            let k = ky::khoa_tin(&mc(xa), &thu);
            assert_eq!(k, ky::khoa_nhung(), "{xa}");
        }
    }

    #[test]
    fn may_chu_cu_hay_chua_phat_thi_thoi() {
        let d = thu_muc("chua_phat", &CU);
        let truoc = noi_dung(&d);
        for ma in [403u16, 404, 405] {
            let (url, vet) = may_chu(vec![("/api/v1/tho/ban-rust".into(), ma, b"{}".to_vec(), 0)]);
            assert_eq!(mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true), Ok(None), "{ma}");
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
        let kq = mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true);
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
        fs::write(d.join(TEN_KE), ke(&[("banin-tho.exe", cu.as_slice()), CU[1], CU[2]])).unwrap();
        let mut con = std::process::Command::new(&exe)
            .args(["-n", "30", "127.0.0.1"])
            .stdout(std::process::Stdio::null())
            .spawn()
            .unwrap();
        std::thread::sleep(Duration::from_millis(300));
        let (url, _) = may_chu(bo(&MOI).tra);
        assert!(matches!(mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true), Ok(Some(_))));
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

    /// Kiểm chéo: máy chủ trả 307 sang máy khác đang phát một bộ hợp lệ → không theo, không tải gì của máy kia, giữ bản cũ.
    #[test]
    fn khong_theo_chuyen_huong_sang_may_khac() {
        let d = thu_muc("chuyen_huong", &CU);
        let truoc = noi_dung(&d);
        let (kia, vet_kia) = may_chu(bo(&MOI).tra);
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}", l.local_addr().unwrap());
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
                let _ = write!(
                    s,
                    "HTTP/1.1 307 X\r\nLocation: {kia}{duong}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                );
            }
        });
        let kq = mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true);
        assert!(matches!(&kq, Err(c) if c.contains("dạng lạ")), "{kq:?}");
        assert_eq!(noi_dung(&d), truoc);
        assert!(vet_kia.lock().unwrap().is_empty(), "đã gọi máy khác: {:?}", vet_kia.lock().unwrap());
        let _ = fs::remove_dir_all(&d);
    }

    fn cap_nhat_thu(d: &Path, giay: u64) -> CapNhat {
        CapNhat {
            thu_muc: d.to_path_buf(),
            nhip: Duration::from_secs(giay),
            lan_cuoi: None,
            hong: 0,
            tat: false,
            khoa_thu: khoa(),
        }
    }

    /// Kiểm chéo: http tới máy không phải chính máy này → không hỏi, không tải (không mở kết nối nào); CapNhat báo một lần rồi thôi.
    #[test]
    fn http_toi_may_khac_thi_khong_tai() {
        let d = thu_muc("kenh", &CU);
        let truoc = noi_dung(&d);
        let xa = MayChu::moi("http://192.0.2.1:9", "k").unwrap().khong_nghi();
        let dau = Instant::now();
        assert_eq!(mot_luot(&xa, &d, &khoa(), &|_: &Path| true), Err(KENH_KHONG_AN_TOAN.to_string()));
        assert_eq!(
            cai_bo(&xa, &d, &khoa(), &|_: &Path| true, &|| {}),
            Err(KENH_KHONG_AN_TOAN.to_string())
        );
        assert!(dau.elapsed() < Duration::from_secs(2), "không được thử nối");
        let mut c = cap_nhat_thu(&d, 0);
        assert!(!c.luc_ranh_voi(&xa, &|_: &Path| true) && c.tat && c.lan_cuoi.is_none());
        assert!(!c.luc_ranh_voi(&xa, &|_: &Path| true));
        assert_eq!(noi_dung(&d), truoc);
        let _ = fs::remove_dir_all(&d);
    }

    /// Kiểm chéo: bộ đang phát hỏng (bản mới không chạy được) → lượt sau lùi dần, không tải lại cả bộ mỗi nhịp; hỏi được thì về nhịp thường.
    #[test]
    fn hong_lien_tiep_thi_lui_dan() {
        let d = thu_muc("lui", &CU);
        let (url, vet) = may_chu(bo(&MOI).tra);
        let m = mc(&url);
        let mut c = cap_nhat_thu(&d, 600);
        assert_eq!(c.cho(), Duration::from_secs(600));
        assert!(!c.luc_ranh_voi(&m, &|_: &Path| false));
        assert_eq!((c.hong, c.cho()), (1, Duration::from_secs(1200)));
        let da_goi = vet.lock().unwrap().len();
        assert!(da_goi >= 5, "lượt đầu tải cả bộ: {da_goi}");
        assert!(!c.luc_ranh_voi(&m, &|_: &Path| true), "chưa tới lượt");
        assert_eq!(vet.lock().unwrap().len(), da_goi, "chưa tới lượt thì không gọi máy chủ");
        for k in 2..=7u32 {
            c.lan_cuoi = None;
            assert!(!c.luc_ranh_voi(&m, &|_: &Path| false));
            assert_eq!(c.hong, k);
        }
        assert_eq!(c.cho(), Duration::from_secs(600 * 32), "lùi tối đa 32 lần nhịp");
        // máy chủ thôi phát (404): hỏi được → về nhịp thường
        let (url, _) = may_chu(vec![("/api/v1/tho/ban-rust".into(), 404, b"{}".to_vec(), 0)]);
        c.lan_cuoi = None;
        assert!(!c.luc_ranh_voi(&mc(&url), &|_: &Path| true));
        assert_eq!((c.hong, c.cho()), (0, Duration::from_secs(600)));
        // có bản chạy được: thay
        let (url, _) = may_chu(bo(&MOI).tra);
        c.lan_cuoi = None;
        assert!(c.luc_ranh_voi(&mc(&url), &|_: &Path| true));
        let _ = fs::remove_dir_all(&d);
    }

    /// Kiểm chéo: bản kê có đường dẫn / tên lạ, `ban` máy chủ trả có `..`, tên thiết bị Windows → không ghi gì ra ngoài thư mục cài, thư
    /// mục cài giữ nguyên.
    #[test]
    fn ten_la_trong_ban_ke_khong_ra_ngoai_thu_muc_cai() {
        for (ten, la) in [
            ("ten_o_dia", "C:x.exe"),
            ("ten_cha", ".."),
            ("ten_cha2", "a/../../x"),
            ("ten_nguoc", "..\\x.exe"),
            ("ten_luong", "banin.exe:x"),
            ("ten_cach", "banin.exe "),
            ("ten_tam", "_cap_nhat"),
            ("ten_an", ".banin"),
        ] {
            let k = format!(
                "{}  banin-tho.exe\n{}  banin-tho-nen.exe\n{}  {la}\n",
                sha(b"tho moi"),
                sha(b"nen moi"),
                sha(b"x")
            );
            assert_eq!(doc_ke(k.as_bytes()), None, "{la:?}");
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
                "dạng lạ",
            );
        }
        // `ban` máy chủ trả không phải 12 ký tự đầu của `dau` / có `..`: không dựng đường dẫn tải từ nó
        for ban in ["../../../x", "", "0123456789ab"] {
            giu_nguyen(
                "ban_la",
                |b| b.tra[0].2 = format!(r#"{{"ban": "{ban}", "dau": "{}"}}"#, sha(b"k")).into_bytes(),
                "dạng lạ",
            );
        }
        // tên thiết bị Windows (NUL) hợp dạng tên: không thành tệp / sai mã kiểm → giữ bản cũ, không treo
        if cfg!(windows) {
            let d = thu_muc("ten_thiet_bi", &CU);
            let truoc = noi_dung(&d);
            let tep: [(&str, &[u8]); 3] = [("banin-tho.exe", b"tho moi"), ("banin-tho-nen.exe", b"nen moi"), ("NUL", b"x")];
            let (url, _) = may_chu(bo(&tep).tra);
            let kq = mot_luot(&mc(&url), &d, &khoa(), &|_: &Path| true);
            assert!(kq.is_err(), "{kq:?}");
            assert_eq!(noi_dung(&d), truoc);
            let _ = fs::remove_dir_all(&d);
        }
    }

    #[cfg(windows)]
    #[test]
    fn chay_thu_khong_chay_tep_khong_phai_pe_hay_khac_kieu_may() {
        let d = std::env::temp_dir().join(format!("banin_chay_thu_{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        let pe = |machine: u16| {
            let mut b = vec![0u8; 0x80];
            b[..2].copy_from_slice(b"MZ");
            b[0x3c] = 0x40;
            b[0x40..0x44].copy_from_slice(b"PE\0\0");
            b[0x44..0x46].copy_from_slice(&machine.to_le_bytes());
            b
        };
        for (ten, noi_dung, ky_vong) in [
            ("chu.exe", b"MZ khong chay".to_vec(), None),
            ("rong.exe", Vec::new(), None),
            ("pe.exe", pe(0x8664), Some(0x8664)),
            ("arm.exe", pe(0xaa64), Some(0xaa64)),
        ] {
            let p = d.join(ten);
            fs::write(&p, noi_dung).unwrap();
            assert_eq!(kieu_may_pe(&p), ky_vong, "{ten}");
        }
        let ta = kieu_may_pe(&std::env::current_exe().unwrap());
        assert!(ta.is_some(), "tệp thử chạy phải là PE trên Windows");
        // PE khác kiểu máy / không phải PE: không chạy (không tạo tiến trình)
        let khac = if ta == Some(0x8664) { "arm.exe" } else { "pe.exe" };
        assert!(!chay_thu(&d.join(khac)));
        assert!(!chay_thu(&d.join("chu.exe")));
        assert!(!chay_thu(&d.join("khong_co.exe")));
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
