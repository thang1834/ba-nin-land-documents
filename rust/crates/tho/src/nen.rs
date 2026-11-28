//! Chạy nền bằng Task Scheduler: `cai-tu-chay` đăng ký tác vụ "BaNin\May tho" chạy vỏ `banin-tho-nen giu-chay …` khi đăng nhập Windows
//! (ứng dụng cửa sổ, không mở cửa sổ dòng lệnh — như pythonw), `go-tu-chay` gỡ; vỏ giu-chay chạy `banin-tho chay …` không cửa sổ, nhật
//! ký nối vào %LOCALAPPDATA%\BaNin\tho\nhat_ky.txt (quá 10 MB thì đổi sang nhat_ky.1.txt), chạy lại ngay khi thoát mã 3, sau 60 giây
//! khi mã khác. Vỏ chết / bị Task Scheduler dừng thì máy thợ con thấy đầu vào chuẩn (ống từ vỏ) đóng và tự dừng cả cây — thay cho Job
//! Object của bản Python, không cần gọi API Windows.

use std::ffi::OsString;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use cau_hinh::tep;

use crate::chay;
use crate::khoa;
use crate::py;
use crate::vong::MA_THOAT_DOI_MA;

pub const TEN_TAC_VU: &str = r"\BaNin\May tho";
/// tên tác vụ khác (chỉ để thử — test không được đụng tác vụ thật)
pub const BIEN_TAC_VU: &str = "BANIN_THO_TAC_VU";
/// đặt trong máy thợ con của vỏ giu-chay: theo dõi đầu vào chuẩn, đóng là vỏ đã chết
pub const BIEN_VO: &str = "BANIN_THO_VO";
const NHAT_KY_TOI_DA: u64 = 10 * 1024 * 1024;
const NGHI_KHI_LOI: f64 = 60.0;

pub fn ten_tac_vu() -> String {
    std::env::var(BIEN_TAC_VU)
        .ok()
        .filter(|x| !x.is_empty())
        .unwrap_or_else(|| TEN_TAC_VU.to_string())
}

pub fn file_nhat_ky() -> PathBuf {
    khoa::thu_muc_may().join("nhat_ky.txt")
}

/// Nhị phân cùng thư mục với nhị phân đang chạy (`banin-tho.exe`, `banin-tho-nen.exe`); không có thì chính nhị phân đang chạy.
fn nhi_phan_canh(ten: &str) -> PathBuf {
    let exe = std::env::current_exe().unwrap_or_default();
    let canh = exe.with_file_name(format!("{ten}{}", std::env::consts::EXE_SUFFIX));
    if canh.is_file() { canh } else { exe }
}

/// Máy thợ con của vỏ: đầu vào chuẩn đóng (vỏ chết / bị dừng) → dừng cả cây tiến trình của mình.
pub fn theo_doi_vo() {
    if std::env::var_os(BIEN_VO).is_none_or(|x| x.is_empty()) {
        return;
    }
    let _ = std::thread::Builder::new().name("theo_doi_vo".into()).spawn(|| {
        let mut buf = [0u8; 256];
        let mut vao = std::io::stdin();
        loop {
            match vao.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(_) => {}
            }
        }
        chay::dung_cay(std::process::id());
        std::process::exit(0);
    });
}

/// Vỏ chạy nền: chạy `banin-tho chay <argv_chay>` mãi tới khi bị dừng.
pub fn giu_chay(argv_chay: &[String], goc_du_an: &Path) -> i32 {
    let nk = file_nhat_ky();
    if let Some(cha) = nk.parent() {
        let _ = fs::create_dir_all(cha);
    }
    let tho = nhi_phan_canh("banin-tho");
    loop {
        if fs::metadata(&nk).is_ok_and(|m| m.is_file() && m.len() > NHAT_KY_TOI_DA) {
            let _ = fs::rename(&nk, nk.with_file_name("nhat_ky.1.txt"));
        }
        let ma = (|| -> std::io::Result<i64> {
            let f = fs::OpenOptions::new().create(true).append(true).open(&nk)?;
            let f2 = f.try_clone()?;
            let mut c = Command::new(&tho);
            c.arg("chay")
                .args(argv_chay)
                .current_dir(goc_du_an)
                .env("PYTHONIOENCODING", "utf-8")
                .env(BIEN_VO, "1")
                .stdin(Stdio::piped())
                .stdout(f)
                .stderr(f2);
            chay::khong_cua_so(&mut c);
            let mut con = c.spawn()?;
            let _giu_ong = con.stdin.take(); // giữ đầu ghi tới khi con thoát
            Ok(chay::ma_thoat(con.wait()?))
        })()
        .unwrap_or(-1);
        if ma != i64::from(MA_THOAT_DOI_MA) {
            std::thread::sleep(std::time::Duration::from_secs_f64(NGHI_KHI_LOI));
        }
    }
}

fn xml_escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

/// Định nghĩa tác vụ Task Scheduler: chạy khi người dùng này đăng nhập, không giới hạn thời gian, vẫn chạy khi máy dùng pin, tự chạy
/// lại nếu lỗi (= `tho.xml_tac_vu`).
pub fn xml_tac_vu(lenh: &str, tham_so: &str, thu_muc: &str) -> String {
    let nguoi = format!(
        "{}\\{}",
        xml_escape(&std::env::var("USERDOMAIN").unwrap_or_default()),
        xml_escape(&std::env::var("USERNAME").unwrap_or_default())
    );
    format!(
        r#"<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Máy thợ Bá Nin: nhận việc OCR / bản đồ từ máy chủ trung tâm (banin-tho)</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{nguoi}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>
    <StartWhenAvailable>true</StartWhenAvailable>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>{}</Command><Arguments>{}</Arguments><WorkingDirectory>{}</WorkingDirectory></Exec></Actions>
</Task>
"#,
        xml_escape(lenh),
        xml_escape(tham_so),
        xml_escape(thu_muc)
    )
}

fn schtasks(doi_so: &[OsString]) -> std::io::Result<std::process::Output> {
    let mut c = Command::new("schtasks");
    c.args(doi_so).stdin(Stdio::null());
    chay::khong_cua_so(&mut c);
    c.output()
}

fn cau_ra(o: &std::process::Output) -> String {
    let e = String::from_utf8_lossy(&o.stderr).trim().to_string();
    if e.is_empty() {
        String::from_utf8_lossy(&o.stdout).trim().to_string()
    } else {
        e
    }
}

/// Đăng ký tác vụ chạy vỏ giu-chay khi đăng nhập Windows rồi chạy nó ngay → Err(câu) khi không được.
pub fn cai_tu_chay(argv_chay: &[String], goc_du_an: &Path) -> Result<i32, String> {
    if !cfg!(windows) {
        return Err("Tự chạy bằng Task Scheduler chỉ có trên Windows.".into());
    }
    let ten = ten_tac_vu();
    let nen = nhi_phan_canh("banin-tho-nen");
    let tham_so = py::list2cmdline(&[vec!["giu-chay".to_string()], argv_chay.to_vec()].concat());
    let xml = xml_tac_vu(&tep::chu(&nen), &tham_so, &tep::chu(goc_du_an));
    let thu_muc = std::env::temp_dir().join(format!("banin_tho_tac_vu_{}", py::ngau_nhien(4).map_err(|e| e.to_string())?));
    fs::create_dir_all(&thu_muc).map_err(|e| e.to_string())?;
    let f = thu_muc.join("tac_vu.xml");
    // encoding='utf-16' của Python: BOM + UTF-16LE
    let mut b = vec![0xffu8, 0xfe];
    b.extend(xml.encode_utf16().flat_map(u16::to_le_bytes));
    let kq = fs::write(&f, &b).map_err(|e| e.to_string()).and_then(|()| {
        schtasks(&[
            "/Create".into(),
            "/TN".into(),
            ten.clone().into(),
            "/XML".into(),
            f.clone().into(),
            "/F".into(),
        ])
        .map_err(|e| e.to_string())
    });
    let _ = fs::remove_dir_all(&thu_muc);
    let o = kq.map_err(|e| format!("✗ Không đăng ký được tác vụ Task Scheduler: {e}"))?;
    if !o.status.success() {
        return Err(format!("✗ Không đăng ký được tác vụ Task Scheduler: {}", cau_ra(&o)));
    }
    // tác vụ thử (BANIN_THO_TAC_VU) không chạy ngay: vỏ chạy thật sẽ ghi nhật ký / bộ đệm ở thư mục máy thật của máy thợ đang chạy
    if ten == TEN_TAC_VU {
        let _ = schtasks(&["/End".into(), "/TN".into(), ten.clone().into()]);
        let _ = schtasks(&["/Run".into(), "/TN".into(), ten.clone().into()]);
    }
    println!(
        "✓ Đã đăng ký tác vụ \"{}\" (chạy khi đăng nhập Windows) và chạy ngay. Nhật ký: {}",
        ten.trim_matches('\\'),
        tep::chu(&file_nhat_ky())
    );
    Ok(0)
}

/// Tác vụ tự chạy ([`ten_tac_vu`]) đang có trong Task Scheduler không (`schtasks /Query` thoát mã 0). Không gọi được schtasks → false.
pub fn co_tac_vu() -> bool {
    cfg!(windows) && schtasks(&["/Query".into(), "/TN".into(), ten_tac_vu().into()]).is_ok_and(|o| o.status.success())
}

pub fn go_tu_chay() -> Result<i32, String> {
    if !cfg!(windows) {
        return Err("Tự chạy bằng Task Scheduler chỉ có trên Windows.".into());
    }
    let ten = ten_tac_vu();
    let _ = schtasks(&["/End".into(), "/TN".into(), ten.clone().into()]);
    let o = schtasks(&["/Delete".into(), "/TN".into(), ten.into(), "/F".into()]).map_err(|e| format!("✗ Không gỡ được tác vụ: {e}"))?;
    if !o.status.success() {
        return Err(format!("✗ Không gỡ được tác vụ: {}", cau_ra(&o)));
    }
    println!("✓ Đã gỡ tác vụ tự chạy máy thợ. Máy thợ đang làm dở việc nào thì việc đó về hàng đợi sau tối đa 5 phút.");
    Ok(0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn xml_khong_gioi_han_thoi_gian_va_chay_ca_khi_dung_pin() {
        let x = xml_tac_vu(r"C:\a & b\banin-tho-nen.exe", "giu-chay --may-chu https://x", r"C:\goc");
        assert!(x.contains("<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>") && x.contains("<DisallowStartIfOnBatteries>false"));
        assert!(x.contains(r"<Command>C:\a &amp; b\banin-tho-nen.exe</Command>"));
        assert!(x.contains("<Arguments>giu-chay --may-chu https://x</Arguments>"));
    }
}
