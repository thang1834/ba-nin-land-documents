//! Cập nhật thư mục Bá Nin (docs/app-windows.md mục 5e): phần trang + bước xử lý (`scripts/`, `ui/` gồm `ui/web/dist`, `python/`…) nằm
//! ở thư mục Bá Nin trên máy chứ không trong app, nên bấm Cập nhật thì app tải thêm GÓI MÃ từ máy chủ trung tâm
//! (trung_tam/goi_ma.py, tuyến /api/v1/goi-ma — phải đăng nhập), kiểm sha256 + chữ ký (cùng khóa công khai với bản app), tắt giao
//! diện trên máy, thay `scripts/`, `ui/` (và `python/` khi thư viện đổi), chép đè phần còn lại — `data/`, `.secrets/` giữ nguyên —
//! rồi bật lại giao diện nếu nó đang chạy. Hỏng giữa chừng thì trả các thư mục cũ về chỗ.
//! Thư mục mã nguồn (có `.git`, hoặc không có PHIEN_BAN.txt) không bao giờ bị đè: cập nhật bằng git pull.
//! Lỗi trả về giao diện là MỘT câu tiếng Việt cho người dùng; chi tiết kỹ thuật chỉ in ra stderr.

use std::collections::{HashMap, HashSet};
use std::fs;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use base64::engine::general_purpose::STANDARD;
use base64::Engine;
use minisign_verify::{PublicKey, Signature};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use tauri::{AppHandle, Emitter};

use crate::giao_dien::{chuan_dia_chi, dang_chay, khoi_dong_giao_dien};
use crate::phien;

// Cùng chữ với trung_tam/goi_ma.py (và dong_goi/dong_goi.py, scripts/config.py)
const DAU_CHI_RA_SOAT: &str = "Bản: chỉ Rà soát OCR";
const DAU_CHI_DOI_TEN: &str = "Bản: chỉ Đổi tên theo mã GCN";
const DAU_KHONG_OCR: &str = "Bản: không chạy OCR";
const DAU_CHE_DO_MAY: &str = "Chế độ: máy";
const TEN_PHIEN_BAN: &str = "PHIEN_BAN.txt";
const TEN_DAU_PYTHON: &str = "python/DAU_GOI.txt";
/// Thư mục tạm trong thư mục Bá Nin (cùng ổ đĩa → đổi chỗ thư mục là đổi tên, không chép).
const TAM: &str = "_cap_nhat";
/// Lệnh trong cây tiến trình giao diện chạy từ thư mục này (chay_giao_dien.bat, phần khay PowerShell của nó).
const DAU_TIEN_TRINH: [&str; 2] = ["chay_giao_dien.bat", "gtdd_bat"];
const SU_KIEN: &str = "cap_nhat_tien_do";
const LOI_MANG: &str = "Không tải được gói mã từ máy chủ trung tâm — kiểm tra mạng rồi thử lại.";
const LOI_CHU_KY: &str = "Gói mã tải về không đúng chữ ký của quản trị — không cài. Báo quản trị.";

// ------------------------------------------------------------------------------------------------------------ phần thuần
/// Nội dung PHIEN_BAN.txt → loại gói (cùng quy tắc trung_tam/goi_ma.py `loai_goi`).
pub fn loai_goi(phien_ban: &str) -> String {
    if phien_ban.contains(DAU_CHI_RA_SOAT) {
        return "BaNin_RaSoat".into();
    }
    if phien_ban.contains(DAU_CHI_DOI_TEN) {
        return "BaNin_DoiTen".into();
    }
    let goc = if phien_ban.contains(DAU_KHONG_OCR) { "BaNin_KhongOCR" } else { "BaNin" };
    if phien_ban.contains(DAU_CHE_DO_MAY) { goc.into() } else { format!("{goc}_Drive") }
}

/// Dòng "Mã nguồn: <commit> <ngày>" → "<commit> <ngày>".
pub fn ma_nguon(phien_ban: &str) -> String {
    phien_ban.lines().find_map(|d| d.strip_prefix("Mã nguồn:")).map(|s| s.trim().to_string()).unwrap_or_default()
}

/// Thư mục mã nguồn (git) hoặc không phải gói phát hành → None; gói phát hành → nội dung PHIEN_BAN.txt (byte).
pub fn phien_ban_goi(thu_muc: &Path) -> Option<Vec<u8>> {
    if thu_muc.join(".git").exists() {
        return None;
    }
    fs::read(thu_muc.join(TEN_PHIEN_BAN)).ok()
}

pub fn hex_sha256(b: &[u8]) -> String {
    Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

/// Một tiến trình của máy (Win32_Process).
#[derive(Debug, Clone)]
pub struct TienTrinh {
    pub pid: u32,
    pub cha: u32,
    pub exe: String,
    pub lenh: String,
}

fn chuan(p: &str) -> String {
    p.replace('/', "\\").trim_end_matches('\\').to_lowercase()
}

/// Các tiến trình phải tắt (kèm cả cây con) trước khi thay mã: mọi python.exe của thư mục này (`<thư mục>\python\…`) — máy chủ giao
/// diện, máy chủ tiếp nhận, việc đang chạy — nhưng tắt từ tổ tiên cao nhất còn là chay_giao_dien.bat / phần khay của nó, để biểu
/// tượng khay không hiện "Giao diện đã tắt" và cửa sổ đen không đứng ở "Press any key".
pub fn chon_can_tat(ds: &[TienTrinh], thu_muc: &Path) -> Vec<u32> {
    let goc_py = format!("{}\\python\\", chuan(&thu_muc.to_string_lossy()));
    let theo_pid: HashMap<u32, &TienTrinh> = ds.iter().map(|t| (t.pid, t)).collect();
    let mut ra: Vec<u32> = Vec::new();
    for t in ds.iter().filter(|t| chuan(&t.exe).starts_with(&goc_py)) {
        let (mut chon, mut hien, mut da_qua) = (t.pid, t, HashSet::from([t.pid]));
        while let Some(cha) = theo_pid.get(&hien.cha).filter(|c| da_qua.insert(c.pid)) {
            let lenh = cha.lenh.to_lowercase();
            if DAU_TIEN_TRINH.iter().any(|d| lenh.contains(d)) {
                chon = cha.pid;
            }
            hien = cha;
        }
        if !ra.contains(&chon) {
            ra.push(chon);
        }
    }
    ra
}

/// Đường dẫn trong ZIP → đường dẫn tương đối an toàn (không tuyệt đối, không "..", không ổ đĩa); bỏ thư mục `_cap_nhat`.
fn duong_an_toan(ten: &str) -> Option<PathBuf> {
    let p = PathBuf::from(ten.replace('\\', "/"));
    let ok = p.components().all(|c| matches!(c, std::path::Component::Normal(_)));
    (ok && p.components().next().is_some() && !p.starts_with(TAM)).then_some(p)
}

/// Các thư mục đã dời sang `_cap_nhat/cu` — hỏng thì trả về, xong thì xóa.
pub struct DaDoi {
    thu_muc: PathBuf,
    doi: Vec<String>,
}

impl DaDoi {
    pub fn moi(thu_muc: &Path) -> Self {
        DaDoi { thu_muc: thu_muc.to_path_buf(), doi: Vec::new() }
    }

    fn cu(&self) -> PathBuf {
        self.thu_muc.join(TAM).join("cu")
    }

    /// Dời thư mục `ten` (scripts / ui / python) sang chỗ cũ; chưa có thì thôi. Lỗi (tệp đang mở) → chưa đụng gì tới thư mục đó.
    fn doi_di(&mut self, ten: &str) -> std::io::Result<()> {
        let nguon = self.thu_muc.join(ten);
        if !nguon.exists() {
            return Ok(());
        }
        fs::create_dir_all(self.cu())?;
        let _ = fs::remove_dir_all(self.cu().join(ten));
        fs::rename(&nguon, self.cu().join(ten))?;
        self.doi.push(ten.to_string());
        Ok(())
    }

    /// Hỏng: xóa phần mới giải nén của các thư mục đã dời rồi trả bản cũ về.
    pub fn tra_lai(&mut self) {
        let cu = self.cu();
        for ten in std::mem::take(&mut self.doi).into_iter().rev() {
            let _ = fs::remove_dir_all(self.thu_muc.join(&ten));
            if let Err(e) = fs::rename(cu.join(&ten), self.thu_muc.join(&ten)) {
                eprintln!("[vo] không trả lại được {ten}: {e}");
            }
        }
    }

    pub fn xong(self) {
        let _ = fs::remove_dir_all(self.cu());
    }
}

/// Giải nén một tệp gói vào thư mục Bá Nin: các thư mục `thay` dời đi trước (thay cả thư mục, bỏ được tệp thừa của bản cũ), còn
/// lại chép đè từng tệp; PHIEN_BAN.txt ghi sau cùng — hỏng giữa chừng thì máy vẫn mang dấu bản cũ và lần sau được mời cập nhật lại.
pub fn giai_nen(tep_zip: &Path, thu_muc: &Path, thay: &[&str], da_doi: &mut DaDoi) -> Result<(), String> {
    let loi = |e: &dyn std::fmt::Display| {
        eprintln!("[vo] giải nén {}: {e}", tep_zip.display());
        "Không chép được bản mới vào thư mục Bá Nin — đóng các cửa sổ / tệp đang mở trong thư mục đó rồi thử lại.".to_string()
    };
    let mut z = zip::ZipArchive::new(fs::File::open(tep_zip).map_err(|e| loi(&e))?).map_err(|e| loi(&e))?;
    for ten in thay {
        da_doi.doi_di(ten).map_err(|e| loi(&e))?;
    }
    let mut cuoi = None;
    for i in 0..z.len() {
        let mut muc = z.by_index(i).map_err(|e| loi(&e))?;
        if muc.is_dir() {
            continue;
        }
        let ten = muc.name().map(|t| t.to_string()).map_err(|e| loi(&e))?;
        let Some(tuong_doi) = duong_an_toan(&ten) else {
            return Err(loi(&format!("đường dẫn lạ trong gói: {ten}")));
        };
        if tuong_doi == Path::new(TEN_PHIEN_BAN) {
            cuoi = Some(i);
            continue;
        }
        ghi_muc(&mut muc, &thu_muc.join(tuong_doi)).map_err(|e| loi(&e))?;
    }
    if let Some(i) = cuoi {
        let mut muc = z.by_index(i).map_err(|e| loi(&e))?;
        ghi_muc(&mut muc, &thu_muc.join(TEN_PHIEN_BAN)).map_err(|e| loi(&e))?;
    }
    Ok(())
}

fn ghi_muc(muc: &mut impl Read, dich: &Path) -> std::io::Result<()> {
    if let Some(cha) = dich.parent() {
        fs::create_dir_all(cha)?;
    }
    let mut f = fs::File::create(dich)?;
    std::io::copy(muc, &mut f)?;
    f.flush()
}

/// Kiểm chữ ký minisign (khóa công khai và chữ ký đều dạng base64 như trình cập nhật Tauri dùng) của một tệp, đọc từng khối.
/// Chú thích tin cậy của chữ ký phải ghi đúng tên tệp (`tauri signer sign` ghi "file:<tên>") — máy chủ không đổi được tệp này lấy
/// một tệp khác cũng do quản trị ký.
pub fn kiem_chu_ky(khoa_b64: &str, chu_ky_b64: &str, tep: &Path) -> Result<(), String> {
    let giai = |s: &str| STANDARD.decode(s.trim()).ok().and_then(|b| String::from_utf8(b).ok());
    let khoa = giai(khoa_b64).and_then(|k| PublicKey::decode(&k).ok()).ok_or("khóa công khai hỏng")?;
    let chu_ky = giai(chu_ky_b64).and_then(|c| Signature::decode(&c).ok()).ok_or("chữ ký hỏng")?;
    let mut kiem = khoa.verify_stream(&chu_ky).map_err(|e| e.to_string())?;
    let mut f = fs::File::open(tep).map_err(|e| e.to_string())?;
    let mut dem = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut dem).map_err(|e| e.to_string())?;
        if n == 0 {
            break;
        }
        kiem.update(&dem[..n]);
    }
    kiem.finalize().map_err(|e| e.to_string())?;
    let ten = tep.file_name().and_then(|t| t.to_str()).unwrap_or_default();
    if !chu_ky.trusted_comment().split('\t').any(|p| p == format!("file:{ten}")) {
        return Err(format!("chữ ký của tệp khác ({})", chu_ky.trusted_comment()));
    }
    Ok(())
}

// ------------------------------------------------------------------------------------------------------------ máy chủ, mạng
fn khach() -> ureq::Agent {
    ureq::AgentBuilder::new().timeout_connect(Duration::from_secs(15)).timeout_read(Duration::from_secs(60)).build()
}

/// GET /api/v1/goi-ma/<loại> → Some(mô tả) / None khi máy chủ chưa phát hành loại này.
fn hoi_goi(may_chu: &str, phien: &str, loai: &str) -> Result<Option<Value>, String> {
    match khach().get(&format!("{may_chu}/api/v1/goi-ma/{loai}")).set("Authorization", &format!("Bearer {phien}")).call() {
        Ok(r) => serde_json::from_str::<Value>(&r.into_string().unwrap_or_default()).map(Some).map_err(|e| {
            eprintln!("[vo] gói mã: thân lạ: {e}");
            LOI_MANG.to_string()
        }),
        Err(ureq::Error::Status(404, _)) => Ok(None),
        Err(ureq::Error::Status(401, _)) => Err("Phiên đăng nhập đã hết — đăng nhập lại rồi cập nhật.".into()),
        Err(e) => {
            eprintln!("[vo] gói mã: {e}");
            Err(LOI_MANG.into())
        }
    }
}

/// Tải một tệp của gói về `dich`, vừa tải vừa tính sha256; báo tiến độ (đã tải thêm bao nhiêu byte) qua `tien`.
fn tai(url: &str, phien: &str, dich: &Path, sha256: &str, mut tien: impl FnMut(u64)) -> Result<(), String> {
    let loi = |e: &dyn std::fmt::Display| {
        eprintln!("[vo] tải {url}: {e}");
        LOI_MANG.to_string()
    };
    let r = khach().get(url).set("Authorization", &format!("Bearer {phien}")).call().map_err(|e| loi(&e))?;
    let mut doc = r.into_reader();
    let mut f = fs::File::create(dich).map_err(|e| loi(&e))?;
    let mut h = Sha256::new();
    let mut dem = vec![0u8; 1 << 16];
    loop {
        let n = doc.read(&mut dem).map_err(|e| loi(&e))?;
        if n == 0 {
            break;
        }
        h.update(&dem[..n]);
        f.write_all(&dem[..n]).map_err(|e| loi(&e))?;
        tien(n as u64);
    }
    f.flush().map_err(|e| loi(&e))?;
    let co: String = h.finalize().iter().map(|x| format!("{x:02x}")).collect();
    if co != sha256 {
        eprintln!("[vo] {url}: sha256 {co} ≠ {sha256}");
        return Err("Gói mã tải về bị hỏng (sai mã kiểm) — thử lại.".into());
    }
    Ok(())
}

/// Đầu ra JSON của Get-CimInstance Win32_Process → danh sách; không đọc được → None (KHÔNG coi là "không có tiến trình nào":
/// thế thì sẽ thay mã dưới chân giao diện đang chạy).
pub fn doc_ds_tien_trinh(json_ra: &[u8]) -> Option<Vec<TienTrinh>> {
    let v: Value = serde_json::from_slice(json_ra).ok()?;
    let chu = |x: &Value| x.as_str().unwrap_or_default().to_string();
    let ds = v.as_array()?;
    let ra: Vec<TienTrinh> = ds.iter().map(|t| TienTrinh {
        pid: t["ProcessId"].as_u64().unwrap_or(0) as u32,
        cha: t["ParentProcessId"].as_u64().unwrap_or(0) as u32,
        exe: chu(&t["ExecutablePath"]),
        lenh: chu(&t["CommandLine"]),
    }).collect();
    (!ra.is_empty()).then_some(ra)
}

/// Danh sách tiến trình của máy (PowerShell CIM — có sẵn trên Windows, không cần thêm thư viện). Đầu ra ép UTF-8: đường dẫn có dấu
/// ("Bá Nin…") in theo bảng mã của console thì JSON hỏng.
fn ds_tien_trinh() -> Result<Vec<TienTrinh>, String> {
    let mut lenh = Command::new("powershell.exe");
    lenh.args(["-NoProfile", "-Command",
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; ConvertTo-Json -Compress -InputObject @(Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,ExecutablePath,CommandLine)"])
        .stdin(Stdio::null()).stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        lenh.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let ra = lenh.output().map_err(|e| e.to_string())?;
    doc_ds_tien_trinh(&ra.stdout).ok_or_else(|| format!("đầu ra lạ ({} byte)", ra.stdout.len()))
}

/// Tắt giao diện trên máy chạy từ thư mục này (cả việc đang chạy), chờ tới khi không còn python.exe nào của thư mục.
pub(crate) fn tat_giao_dien(thu_muc: &Path) -> Result<(), String> {
    let het_han = Instant::now() + Duration::from_secs(30);
    loop {
        let ds = ds_tien_trinh().map_err(|e| {
            eprintln!("[vo] không đọc được danh sách tiến trình: {e}");
            "Không kiểm được giao diện trên máy có đang chạy không — tắt ở biểu tượng Bá Nin trong khay (Thoát) rồi bấm Cập nhật lại."
                .to_string()
        })?;
        let can = chon_can_tat(&ds, thu_muc);
        if can.is_empty() {
            return Ok(());
        }
        if Instant::now() > het_han {
            eprintln!("[vo] còn tiến trình chưa tắt: {can:?}");
            return Err("Không tắt được giao diện trên máy — tắt ở biểu tượng Bá Nin trong khay (Thoát) rồi bấm Cập nhật lại.".into());
        }
        for pid in can {
            let mut lenh = Command::new("taskkill.exe");
            lenh.args(["/PID", &pid.to_string(), "/T", "/F"]).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                lenh.creation_flags(0x0800_0000);
            }
            let _ = lenh.status();
        }
        std::thread::sleep(Duration::from_millis(800));
    }
}

fn khoa_cong_khai(app: &AppHandle) -> Result<String, String> {
    app.config().plugins.0.get("updater").and_then(|u| u["pubkey"].as_str()).map(str::to_string)
        .ok_or_else(|| "Bản app này chưa có khóa kiểm bản cập nhật — báo quản trị.".to_string())
}

// ------------------------------------------------------------------------------------------------------------ lệnh
struct Ngu {
    may_chu: String,
    phien: String,
    thu_muc: PathBuf,
    phien_ban: Vec<u8>,
}

/// None → thư mục mã nguồn / chưa chọn / chưa đăng nhập (kèm trạng thái để hiện).
fn chuan_bi(may_chu: &str, thu_muc: &str) -> Result<Result<Ngu, &'static str>, String> {
    if thu_muc.trim().is_empty() {
        return Ok(Err("chua_chon"));
    }
    let thu_muc = PathBuf::from(thu_muc);
    let Some(phien_ban) = phien_ban_goi(&thu_muc) else { return Ok(Err("ma_nguon")) };
    let may_chu = chuan_dia_chi(may_chu)?;
    if may_chu.is_empty() {
        return Ok(Err("chua_dang_nhap"));
    }
    let Some(phien) = phien::doc(&may_chu)? else { return Ok(Err("chua_dang_nhap")) };
    Ok(Ok(Ngu { may_chu, phien, thu_muc, phien_ban }))
}

fn can_python(thu_muc: &Path, goi: &Value) -> bool {
    let tren_may = fs::read_to_string(thu_muc.join(TEN_DAU_PYTHON)).unwrap_or_default();
    tren_may.trim() != goi["python"]["dau"].as_str().unwrap_or_default() || !thu_muc.join("python").join("python.exe").is_file()
}

/// {trang_thai, dang_co, ban_moi, ghi_chu, co_tai}. trang_thai: chua_chon / ma_nguon (thư mục git — cập nhật bằng git pull) /
/// chua_dang_nhap / chua_phat_hanh / moi_nhat / co_ban_moi.
#[tauri::command(async)]
pub fn kiem_goi_ma(may_chu: String, thu_muc: String) -> Result<Value, String> {
    let ngu = match chuan_bi(&may_chu, &thu_muc)? {
        Ok(n) => n,
        Err(tt) => return Ok(json!({ "trang_thai": tt })),
    };
    let phien_ban = String::from_utf8_lossy(&ngu.phien_ban).to_string();
    let dang_co = ma_nguon(&phien_ban);
    let Some(goi) = hoi_goi(&ngu.may_chu, &ngu.phien, &loai_goi(&phien_ban))? else {
        return Ok(json!({ "trang_thai": "chua_phat_hanh", "dang_co": dang_co }));
    };
    if goi["phien_ban_sha"].as_str() == Some(hex_sha256(&ngu.phien_ban).as_str()) {
        return Ok(json!({ "trang_thai": "moi_nhat", "dang_co": dang_co }));
    }
    let co = goi["ma"]["co"].as_u64().unwrap_or(0) + if can_python(&ngu.thu_muc, &goi) { goi["python"]["co"].as_u64().unwrap_or(0) } else { 0 };
    Ok(json!({ "trang_thai": "co_ban_moi", "dang_co": dang_co, "ban_moi": goi["ma_nguon"], "ghi_chu": goi["ghi_chu"], "co_tai": co }))
}

/// Tải + kiểm + thay gói mã; giao diện đang chạy thì tắt rồi bật lại. Báo tiến độ qua sự kiện `cap_nhat_tien_do`
/// {buoc: tai | tat | chep | khoi_dong, da, tong}. Trả true khi đã thay, false khi không có gì để thay.
#[tauri::command(async)]
pub fn cai_goi_ma(app: AppHandle, may_chu: String, thu_muc: String) -> Result<bool, String> {
    let Ok(ngu) = chuan_bi(&may_chu, &thu_muc)? else { return Ok(false) };
    let phien_ban = String::from_utf8_lossy(&ngu.phien_ban).to_string();
    let Some(goi) = hoi_goi(&ngu.may_chu, &ngu.phien, &loai_goi(&phien_ban))? else { return Ok(false) };
    if goi["phien_ban_sha"].as_str() == Some(hex_sha256(&ngu.phien_ban).as_str()) {
        return Ok(false);
    }
    let khoa = khoa_cong_khai(&app)?;
    let mut phan = vec!["ma"];
    if can_python(&ngu.thu_muc, &goi) {
        phan.insert(0, "python");
    }
    let tong: u64 = phan.iter().map(|p| goi[*p]["co"].as_u64().unwrap_or(0)).sum();
    let bao = |buoc: &str, da: u64| {
        let _ = app.emit(SU_KIEN, json!({ "buoc": buoc, "da": da, "tong": tong }));
    };
    let tam = ngu.thu_muc.join(TAM);
    let _ = fs::remove_dir_all(&tam);
    fs::create_dir_all(tam.join("tai")).map_err(|e| {
        eprintln!("[vo] tạo {}: {e}", tam.display());
        "Không ghi được vào thư mục Bá Nin — kiểm tra quyền ghi thư mục đó.".to_string()
    })?;
    // tải + kiểm hết các tệp trước khi đụng vào thư mục Bá Nin; hỏng thì dọn phần đã tải
    let mut da = 0u64;
    let mut tai_het = || -> Result<Vec<(&str, PathBuf)>, String> {
        let mut tep = Vec::new();
        for p in &phan {
            let ten = goi[*p]["tep"].as_str().unwrap_or_default();
            let dich = tam.join("tai").join(duong_an_toan(ten).filter(|d| d.components().count() == 1).ok_or(LOI_MANG)?);
            tai(goi[*p]["url"].as_str().unwrap_or_default(), &ngu.phien, &dich, goi[*p]["sha256"].as_str().unwrap_or_default(), |n| {
                da += n;
                bao("tai", da);
            })?;
            kiem_chu_ky(&khoa, goi[*p]["chu_ky"].as_str().unwrap_or_default(), &dich).map_err(|e| {
                eprintln!("[vo] chữ ký {ten}: {e}");
                LOI_CHU_KY.to_string()
            })?;
            tep.push((*p, dich));
        }
        Ok(tep)
    };
    let tep = tai_het().inspect_err(|_| {
        let _ = fs::remove_dir_all(&tam);
    })?;
    let dang_chay_truoc = dang_chay();
    bao("tat", tong);
    tat_giao_dien(&ngu.thu_muc).inspect_err(|_| {
        let _ = fs::remove_dir_all(&tam);
    })?;
    bao("chep", tong);
    let mut da_doi = DaDoi::moi(&ngu.thu_muc);
    for (p, dich) in &tep {
        let thay: &[&str] = if *p == "python" { &["python"] } else { &["scripts", "ui"] };
        if let Err(e) = giai_nen(dich, &ngu.thu_muc, thay, &mut da_doi) {
            da_doi.tra_lai();
            let _ = fs::remove_dir_all(&tam);
            if dang_chay_truoc {
                let _ = khoi_dong_giao_dien(ngu.thu_muc.to_string_lossy().to_string());
            }
            return Err(e);
        }
    }
    da_doi.xong();
    let _ = fs::remove_dir_all(&tam);
    if dang_chay_truoc {
        bao("khoi_dong", tong);
        khoi_dong_giao_dien(ngu.thu_muc.to_string_lossy().to_string())?;
    }
    Ok(true)
}

#[cfg(test)]
mod kiem {
    use super::*;

    const PB: &str = "Mã nguồn: abc1234 2026-11-15\nDựng: 15/11/2026 20:00\n";

    #[test]
    fn loai_goi_cung_quy_tac_may_chu() {
        assert_eq!(loai_goi(&format!("{PB}Chế độ: máy (…)\n")), "BaNin");
        assert_eq!(loai_goi(PB), "BaNin_Drive");
        assert_eq!(loai_goi(&format!("{PB}Chế độ: máy\nBản: không chạy OCR (…)\n")), "BaNin_KhongOCR");
        assert_eq!(loai_goi(&format!("{PB}Bản: không chạy OCR\n")), "BaNin_KhongOCR_Drive");
        assert_eq!(loai_goi(&format!("{PB}Bản: chỉ Rà soát OCR (…)\n")), "BaNin_RaSoat");
        assert_eq!(loai_goi(&format!("{PB}Bản: chỉ Đổi tên theo mã GCN\n")), "BaNin_DoiTen");
        assert_eq!(ma_nguon(PB), "abc1234 2026-11-15");
        assert_eq!(ma_nguon("Dựng: x"), "");
    }

    fn tt(pid: u32, cha: u32, exe: &str, lenh: &str) -> TienTrinh {
        TienTrinh { pid, cha, exe: exe.into(), lenh: lenh.into() }
    }

    #[test]
    fn tat_tu_goc_chay_giao_dien_khong_dung_thu_muc_khac() {
        let ds = vec![
            tt(1, 0, "C:\\Windows\\explorer.exe", "explorer"),
            tt(10, 1, "C:\\Users\\a\\AppData\\Local\\BaNin\\BaNin.exe", "BaNin.exe"),
            // khay: app → cmd /c chay_giao_dien.bat khay → powershell (GTDD_BAT) → cmd /c python … → python
            tt(11, 10, "C:\\Windows\\System32\\cmd.exe", "cmd.exe /c chay_giao_dien.bat khay"),
            tt(12, 11, "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe", "powershell -Command \"iex (Get-Content -LiteralPath $env:GTDD_BAT)\""),
            tt(13, 12, "C:\\Windows\\System32\\cmd.exe", "cmd.exe /c \"\"C:\\BaNin\\python\\python.exe\" scripts\\may_chu_giao_dien.py\""),
            tt(14, 13, "C:\\BaNin\\python\\python.exe", "python scripts\\may_chu_giao_dien.py"),
            tt(15, 12, "C:\\BaNin\\python\\python.exe", "python scripts\\may_chu_tiep_nhan.py"),
            // việc đang chạy: con của máy chủ giao diện
            tt(16, 14, "C:/BaNin/python/python.exe", "python scripts/buoc4.py"),
            // python của thư mục khác, và chạy tay không qua .bat
            tt(20, 1, "C:\\BaNin_RaSoat\\python\\python.exe", "python"),
            tt(30, 1, "C:\\Windows\\System32\\cmd.exe", "cmd"),
            tt(31, 30, "c:\\banin\\PYTHON\\python.exe", "python x.py"),
        ];
        assert_eq!(chon_can_tat(&ds, Path::new("C:\\BaNin\\")), vec![11, 31]);
        assert!(chon_can_tat(&ds, Path::new("D:\\Khac")).is_empty());
        // vòng cha – con (pid dùng lại) không treo
        let vong = vec![tt(1, 2, "C:\\BaNin\\python\\python.exe", ""), tt(2, 1, "x", "chay_giao_dien.bat")];
        assert_eq!(chon_can_tat(&vong, Path::new("C:\\BaNin")), vec![2]);
    }

    #[test]
    fn doc_danh_sach_tien_trinh_hong_thi_khong_coi_la_trong() {
        let ds = doc_ds_tien_trinh(r#"[{"ProcessId":4,"ParentProcessId":0,"ExecutablePath":null,"CommandLine":null},
            {"ProcessId":14,"ParentProcessId":13,"ExecutablePath":"C:/Bá Nin/python/python.exe","CommandLine":"python"}]"#.as_bytes()).unwrap();
        assert_eq!((ds[1].pid, ds[1].cha, ds[1].exe.as_str()), (14, 13, "C:/Bá Nin/python/python.exe"));
        assert_eq!(ds[0].exe, "");
        // chữ có dấu in theo bảng mã của console (á = 0xE1, không phải UTF-8), đầu ra rỗng, không phải mảng → không đọc được
        assert!(doc_ds_tien_trinh(b"[{\"ProcessId\":1,\"ExecutablePath\":\"C:/B\xe1 Nin\"}]").is_none());
        assert!(doc_ds_tien_trinh(b"").is_none() && doc_ds_tien_trinh(b"{}").is_none() && doc_ds_tien_trinh(b"[]").is_none());
    }

    #[test]
    fn duong_trong_zip_khong_thoat_ra_ngoai() {
        assert_eq!(duong_an_toan("ui/web/dist/index.html"), Some(PathBuf::from("ui/web/dist/index.html")));
        for sai in ["../x", "a/../../x", "/etc/x", "C:/x", "C:\\x", "", "_cap_nhat/cu/x"] {
            assert!(duong_an_toan(sai).is_none(), "{sai}");
        }
    }

    fn thu_muc_thu(ten: &str) -> PathBuf {
        let goc = std::env::temp_dir().join(format!("banin_goi_ma_{ten}_{}", std::process::id()));
        let _ = fs::remove_dir_all(&goc);
        fs::create_dir_all(&goc).unwrap();
        goc
    }

    fn zip(duong: &Path, tep: &[(&str, &str)]) {
        let mut z = zip::ZipWriter::new(fs::File::create(duong).unwrap());
        for (ten, noi_dung) in tep {
            z.start_file(*ten, zip::write::SimpleFileOptions::default()).unwrap();
            z.write_all(noi_dung.as_bytes()).unwrap();
        }
        z.finish().unwrap();
    }

    #[test]
    fn giai_nen_thay_thu_muc_giu_data_va_tra_lai_khi_hong() {
        let goc = thu_muc_thu("giai_nen");
        let bn = goc.join("BaNin");
        for (ten, nd) in [("scripts/cu.pyd", "cũ"), ("ui/web/dist/index.html", "cũ"), ("data/ho_so.xlsx", "dữ liệu"),
                          (".secrets/khoa_api.env", "bí mật"), ("PHIEN_BAN.txt", "Mã nguồn: cu")] {
            fs::create_dir_all(bn.join(ten).parent().unwrap()).unwrap();
            fs::write(bn.join(ten), nd).unwrap();
        }
        assert!(phien_ban_goi(&bn).is_some());
        let tot = goc.join("ma.zip");
        zip(&tot, &[("PHIEN_BAN.txt", "Mã nguồn: moi"), ("scripts/moi.pyd", "mới"), ("ui/web/dist/index.html", "mới"),
                    ("data/templates/mau.xlsx", "mẫu"), ("chay_giao_dien.bat", "rem")]);
        let mut da_doi = DaDoi::moi(&bn);
        giai_nen(&tot, &bn, &["scripts", "ui"], &mut da_doi).unwrap();
        da_doi.xong();
        assert!(!bn.join("scripts/cu.pyd").exists(), "thư mục scripts thay cả, không còn tệp thừa");
        assert_eq!(fs::read_to_string(bn.join("ui/web/dist/index.html")).unwrap(), "mới");
        assert_eq!(fs::read_to_string(bn.join("data/ho_so.xlsx")).unwrap(), "dữ liệu");
        assert_eq!(fs::read_to_string(bn.join(".secrets/khoa_api.env")).unwrap(), "bí mật");
        assert_eq!(fs::read_to_string(bn.join("data/templates/mau.xlsx")).unwrap(), "mẫu");
        assert_eq!(fs::read_to_string(bn.join("PHIEN_BAN.txt")).unwrap(), "Mã nguồn: moi");
        assert!(!bn.join(TAM).join("cu").exists());

        // gói có đường dẫn thoát ra ngoài: dừng, trả scripts / ui cũ về, PHIEN_BAN.txt không đổi
        let xau = goc.join("xau.zip");
        zip(&xau, &[("scripts/khac.pyd", "x"), ("../ngoai.txt", "x"), ("PHIEN_BAN.txt", "Mã nguồn: xau")]);
        let mut da_doi = DaDoi::moi(&bn);
        assert!(giai_nen(&xau, &bn, &["scripts", "ui"], &mut da_doi).is_err());
        da_doi.tra_lai();
        assert!(bn.join("scripts/moi.pyd").exists() && !bn.join("scripts/khac.pyd").exists());
        assert_eq!(fs::read_to_string(bn.join("ui/web/dist/index.html")).unwrap(), "mới");
        assert_eq!(fs::read_to_string(bn.join("PHIEN_BAN.txt")).unwrap(), "Mã nguồn: moi");
        assert!(!goc.join("ngoai.txt").exists());

        // thư mục git không phải gói phát hành: không bao giờ đè
        fs::create_dir_all(bn.join(".git")).unwrap();
        assert!(phien_ban_goi(&bn).is_none());
        fs::remove_dir_all(&goc).unwrap();
    }
}
