//! Tiến trình Windows cho phiên MicroStation: liệt kê theo tên, tên / giờ tạo của một PID, tắt, giữ tay nắm và buộc vào Job (chương
//! trình này chết thì Windows tắt luôn ustation), canh giờ; tên ngắn 8.3 của đường dẫn.
//!
//! Vì sao `unsafe`: các hàm Win32 (ToolHelp, OpenProcess, Job, GetShortPathNameW) chỉ gọi được qua crate `windows`, nơi chúng là `unsafe`;
//! tay nắm bọc trong [`TayNam`] (đóng ở Drop). Ngoài mô-đun chỉ thấy hàm an toàn.
#![allow(unsafe_code)]

use std::collections::BTreeSet;
use std::sync::Arc;
use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender, channel};
use std::thread::JoinHandle;
use std::time::Duration;

use windows::Win32::Foundation::{CloseHandle, FILETIME, HANDLE, WAIT_OBJECT_0};
use windows::Win32::Storage::FileSystem::GetShortPathNameW;
use windows::Win32::System::Diagnostics::ToolHelp::{
    CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW, TH32CS_SNAPPROCESS,
};
use windows::Win32::System::JobObjects::{
    AssignProcessToJobObject, CreateJobObjectW, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
    JobObjectExtendedLimitInformation, SetInformationJobObject,
};
use windows::Win32::System::Threading::{
    GetProcessTimes, OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION, PROCESS_SET_QUOTA, PROCESS_SYNCHRONIZE, PROCESS_TERMINATE,
    TerminateProcess, WaitForSingleObject,
};
use windows::core::HSTRING;

struct TayNam(HANDLE);

// SAFETY: HANDLE tiến trình / Job / ảnh chụp là số định danh của nhân, dùng được từ mọi luồng; chỉ đóng một lần (Drop).
unsafe impl Send for TayNam {}
// SAFETY: như trên — các hàm dùng nó (Wait, Terminate) an toàn khi gọi đồng thời.
unsafe impl Sync for TayNam {}

impl Drop for TayNam {
    fn drop(&mut self) {
        // SAFETY: tay nắm hợp lệ do OpenProcess / CreateJobObjectW / CreateToolhelp32Snapshot trả về, chưa đóng.
        let _ = unsafe { CloseHandle(self.0) };
    }
}

/// (PID, tên ảnh) của mọi tiến trình đang chạy.
fn moi_tien_trinh() -> Vec<(u32, String)> {
    // SAFETY: ảnh chụp tiến trình, tay nắm đóng bởi TayNam.
    let Ok(h) = (unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) }) else {
        return Vec::new();
    };
    let anh = TayNam(h);
    let mut e = PROCESSENTRY32W {
        dwSize: u32::try_from(size_of::<PROCESSENTRY32W>()).unwrap_or(0),
        ..Default::default()
    };
    let mut ra = Vec::new();
    // SAFETY: `e` có dwSize đúng cỡ, sống suốt vòng lặp.
    let mut con = unsafe { Process32FirstW(anh.0, &raw mut e) }.is_ok();
    while con {
        let dai = e.szExeFile.iter().position(|&c| c == 0).unwrap_or(e.szExeFile.len());
        ra.push((e.th32ProcessID, String::from_utf16_lossy(&e.szExeFile[..dai])));
        // SAFETY: như trên.
        con = unsafe { Process32NextW(anh.0, &raw mut e) }.is_ok();
    }
    ra
}

/// PID của mọi tiến trình tên `ten` (không phân biệt hoa thường), như `tasklist /FI "IMAGENAME eq <tên>"`.
pub fn pid_theo_ten(ten: &str) -> BTreeSet<u32> {
    moi_tien_trinh()
        .into_iter()
        .filter(|(_, t)| t.eq_ignore_ascii_case(ten))
        .map(|(p, _)| p)
        .collect()
}

/// Tên ảnh của tiến trình `pid` (không còn → None).
pub fn ten_cua(pid: u32) -> Option<String> {
    moi_tien_trinh().into_iter().find(|(p, _)| *p == pid).map(|(_, t)| t)
}

fn mo(pid: u32, quyen: windows::Win32::System::Threading::PROCESS_ACCESS_RIGHTS) -> Option<TayNam> {
    // SAFETY: chỉ mở tay nắm, kết quả đóng bởi TayNam.
    unsafe { OpenProcess(quyen, false, pid) }.ok().map(TayNam)
}

/// Giờ tạo tiến trình (giây epoch), như `doc_dgn._created_at`; không hỏi được → None.
#[allow(clippy::cast_precision_loss)]
pub fn tao_luc(pid: u32) -> Option<f64> {
    let tay = mo(pid, PROCESS_QUERY_LIMITED_INFORMATION)?;
    let mut t = [FILETIME::default(); 4];
    let [a, b, c, d] = &mut t;
    // SAFETY: bốn ô nhận FILETIME do ta sở hữu, tay nắm có quyền hỏi.
    unsafe { GetProcessTimes(tay.0, a, b, c, d) }.ok()?;
    let tao = (u64::from(t[0].dwHighDateTime) << 32) | u64::from(t[0].dwLowDateTime);
    Some(tao as f64 / 1e7 - 11_644_473_600.0)
}

/// Tắt tiến trình `pid` (như `taskkill /PID <pid> /F`). → đã gửi lệnh tắt.
pub fn tat(pid: u32) -> bool {
    let Some(tay) = mo(pid, PROCESS_TERMINATE) else {
        return false;
    };
    // SAFETY: tay nắm có quyền PROCESS_TERMINATE.
    unsafe { TerminateProcess(tay.0, 1) }.is_ok()
}

/// Tên ngắn 8.3 (GetShortPathNameW) của đường dẫn đã có; không lấy được → None.
pub fn ten_ngan(s: &str) -> Option<String> {
    let mut dem = vec![0u16; 1024];
    // SAFETY: bộ đệm do ta sở hữu, hàm ghi tối đa `dem.len()` ký tự và trả về số ký tự (0 = lỗi, > len = thiếu chỗ).
    let n = usize::try_from(unsafe { GetShortPathNameW(&HSTRING::from(s), Some(&mut dem)) }).ok()?;
    (n > 0 && n <= dem.len()).then(|| String::from_utf16_lossy(&dem[..n]))
}

/// Tiến trình ustation do phiên này sinh ra. Giữ tay nắm nên PID không bị Windows cấp lại cho tiến trình khác.
pub struct TienTrinh {
    pub pid: u32,
    tay: Arc<TayNam>,
    _job: TayNam,
}

impl TienTrinh {
    /// Mở tay nắm và buộc vào Job KILL_ON_JOB_CLOSE: chương trình này chết kiểu gì (taskkill /F, sập, Hủy trên giao diện) thì Windows
    /// đóng tay nắm Job và tắt luôn ustation — bản Python phải nhờ file PID và lượt đọc sau.
    pub fn giu(pid: u32) -> windows::core::Result<Self> {
        let quyen = PROCESS_SET_QUOTA | PROCESS_TERMINATE | PROCESS_SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION;
        // SAFETY: mở tay nắm, đóng bởi TayNam.
        let tay = TayNam(unsafe { OpenProcess(quyen, false, pid) }?);
        // SAFETY: Job không tên, không thuộc tính bảo mật; đóng bởi TayNam.
        let job = TayNam(unsafe { CreateJobObjectW(None, None) }?);
        let mut han = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
        han.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        // SAFETY: `han` đúng kiểu của lớp JobObjectExtendedLimitInformation, cỡ truyền đúng; hai tay nắm còn mở.
        unsafe {
            SetInformationJobObject(
                job.0,
                JobObjectExtendedLimitInformation,
                (&raw const han).cast(),
                u32::try_from(size_of_val(&han)).unwrap_or(0),
            )?;
            AssignProcessToJobObject(job.0, tay.0)?;
        }
        Ok(Self {
            pid,
            tay: Arc::new(tay),
            _job: job,
        })
    }

    /// Chờ tiến trình thoát tối đa `han`. → đã thoát.
    pub fn cho_thoat(&self, han: Duration) -> bool {
        cho(&self.tay, han)
    }

    /// Quá `han` mà chưa thôi canh thì tắt ustation: lượt gọi COM đang kẹt (hộp thoại, treo) trả lỗi mất kết nối ngay.
    pub fn canh(&self, han: Duration) -> CanhGio {
        let (gui, nhan): (Sender<()>, Receiver<()>) = channel();
        let tay = Arc::clone(&self.tay);
        let luong = std::thread::spawn(move || {
            let het = matches!(nhan.recv_timeout(han), Err(RecvTimeoutError::Timeout));
            if het {
                // SAFETY: tay nắm còn mở (Arc), có quyền PROCESS_TERMINATE.
                let _ = unsafe { TerminateProcess(tay.0, 1) };
            }
            het
        });
        CanhGio {
            gui: Some(gui),
            luong: Some(luong),
        }
    }
}

fn cho(tay: &TayNam, han: Duration) -> bool {
    let ms = u32::try_from(han.as_millis()).unwrap_or(u32::MAX - 1);
    // SAFETY: tay nắm có quyền SYNCHRONIZE.
    (unsafe { WaitForSingleObject(tay.0, ms) }) == WAIT_OBJECT_0
}

pub struct CanhGio {
    gui: Option<Sender<()>>,
    luong: Option<JoinHandle<bool>>,
}

impl CanhGio {
    /// Thôi canh; true = đã hết giờ và đã tắt ustation.
    pub fn thoi(mut self) -> bool {
        self.gui.take();
        self.luong.take().is_some_and(|l| l.join().unwrap_or(false))
    }
}

impl Drop for CanhGio {
    fn drop(&mut self) {
        self.gui.take();
        if let Some(l) = self.luong.take() {
            let _ = l.join();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::process::Command;
    use std::time::Instant;

    fn ping() -> std::io::Result<std::process::Child> {
        Command::new("ping")
            .args(["-n", "60", "127.0.0.1"])
            .stdout(std::process::Stdio::null())
            .spawn()
    }

    #[test]
    fn het_gio_thi_tat_tien_trinh() -> std::io::Result<()> {
        let mut con = ping()?;
        let t = TienTrinh::giu(con.id())?;
        assert!(pid_theo_ten("PING.EXE").contains(&t.pid));
        assert!(ten_cua(t.pid).is_some_and(|t| t.eq_ignore_ascii_case("ping.exe")));
        let tao = tao_luc(t.pid).unwrap_or(0.0);
        let bay_gio = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0.0, |d| d.as_secs_f64());
        assert!((bay_gio - tao).abs() < 60.0, "{tao} {bay_gio}");
        let canh = t.canh(Duration::from_millis(200));
        let t0 = Instant::now();
        assert!(t.cho_thoat(Duration::from_secs(10)));
        assert!(t0.elapsed() < Duration::from_secs(5));
        assert!(canh.thoi());
        con.wait()?;
        assert!(ten_cua(t.pid).is_none() || tao_luc(t.pid) != Some(tao));
        Ok(())
    }

    #[test]
    fn thoi_canh_thi_khong_tat_bo_job_thi_tat() -> std::io::Result<()> {
        let mut con = ping()?;
        let t = TienTrinh::giu(con.id())?;
        assert!(!t.canh(Duration::from_secs(60)).thoi());
        assert!(!t.cho_thoat(Duration::from_millis(100)));
        let t0 = Instant::now();
        drop(t); // đóng Job = chương trình chết; ping tự chạy thì 60 giây
        con.wait()?;
        assert!(t0.elapsed() < Duration::from_secs(10));
        Ok(())
    }

    #[test]
    fn tat_va_ten_ngan() -> std::io::Result<()> {
        let mut con = ping()?;
        assert!(tat(con.id()));
        con.wait()?;
        assert!(!tat(u32::MAX - 3));
        let d = std::env::temp_dir().join(format!("thử đọc {}", std::process::id()));
        std::fs::create_dir_all(&d)?;
        let s = ten_ngan(&d.to_string_lossy());
        std::fs::remove_dir(&d)?;
        // ổ tắt tên 8.3 thì GetShortPathNameW trả lại tên dài
        assert!(s.is_some());
        assert!(ten_ngan("C:/khong/co/thu muc nay").is_none());
        Ok(())
    }
}
