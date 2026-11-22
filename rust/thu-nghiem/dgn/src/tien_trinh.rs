//! Tiến trình ustation.exe: liệt kê, giữ tay nắm, buộc vào Job để tự tắt khi chương trình này chết, canh giờ.

use std::collections::BTreeSet;
use std::sync::Arc;
use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender, channel};
use std::thread::JoinHandle;
use std::time::Duration;

use windows::Win32::Foundation::{CloseHandle, HANDLE, WAIT_OBJECT_0};
use windows::Win32::System::Diagnostics::ToolHelp::{
    CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW, TH32CS_SNAPPROCESS,
};
use windows::Win32::System::JobObjects::{
    AssignProcessToJobObject, CreateJobObjectW, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JobObjectExtendedLimitInformation,
    SetInformationJobObject,
};
use windows::Win32::System::Threading::{
    OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION, PROCESS_SET_QUOTA, PROCESS_SYNCHRONIZE,
    PROCESS_TERMINATE, TerminateProcess, WaitForSingleObject,
};
use windows::core::Result;

struct TayNam(HANDLE);

// HANDLE tiến trình / Job dùng được từ mọi luồng.
unsafe impl Send for TayNam {}
unsafe impl Sync for TayNam {}

impl Drop for TayNam {
    fn drop(&mut self) {
        let _ = unsafe { CloseHandle(self.0) };
    }
}

/// PID của mọi tiến trình tên `ten` (không phân biệt hoa thường).
pub fn pid_theo_ten(ten: &str) -> Result<BTreeSet<u32>> {
    let anh = TayNam(unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) }?);
    let mut e = PROCESSENTRY32W {
        dwSize: size_of::<PROCESSENTRY32W>() as u32,
        ..Default::default()
    };
    let mut ra = BTreeSet::new();
    let mut con = unsafe { Process32FirstW(anh.0, &mut e) }.is_ok();
    while con {
        let dai = e
            .szExeFile
            .iter()
            .position(|&c| c == 0)
            .unwrap_or(e.szExeFile.len());
        if String::from_utf16_lossy(&e.szExeFile[..dai]).eq_ignore_ascii_case(ten) {
            ra.insert(e.th32ProcessID);
        }
        con = unsafe { Process32NextW(anh.0, &mut e) }.is_ok();
    }
    Ok(ra)
}

/// Tiến trình ustation do phiên này sinh ra. Giữ tay nắm nên PID không bị Windows cấp lại cho tiến trình khác.
pub struct TienTrinh {
    pub pid: u32,
    tay: Arc<TayNam>,
    _job: TayNam,
}

impl TienTrinh {
    /// Mở tay nắm và buộc vào Job KILL_ON_JOB_CLOSE: chương trình này chết kiểu gì (taskkill /F, sập) thì Windows đóng tay nắm Job
    /// và tắt luôn ustation — bản Python phải tìm file PID rồi tắt ở lượt sau.
    pub fn giu(pid: u32) -> Result<Self> {
        let quyen = PROCESS_SET_QUOTA
            | PROCESS_TERMINATE
            | PROCESS_SYNCHRONIZE
            | PROCESS_QUERY_LIMITED_INFORMATION;
        let tay = TayNam(unsafe { OpenProcess(quyen, false, pid) }?);
        let job = TayNam(unsafe { CreateJobObjectW(None, None) }?);
        let mut han = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
        han.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        unsafe {
            SetInformationJobObject(
                job.0,
                JobObjectExtendedLimitInformation,
                (&raw const han).cast(),
                size_of_val(&han) as u32,
            )?;
            AssignProcessToJobObject(job.0, tay.0)?;
        }
        Ok(Self {
            pid,
            tay: Arc::new(tay),
            _job: job,
        })
    }

    pub fn cho_thoat(&self, han: Duration) -> bool {
        (unsafe { WaitForSingleObject(self.tay.0, han.as_millis() as u32) }) == WAIT_OBJECT_0
    }

    /// Quá `han` mà chưa bỏ canh thì tắt ustation: lượt gọi COM đang kẹt (hộp thoại, treo) trả lỗi mất kết nối ngay.
    pub fn canh(&self, han: Duration) -> CanhGio {
        let (gui, nhan): (Sender<()>, Receiver<()>) = channel();
        let tay = Arc::clone(&self.tay);
        let luong = std::thread::spawn(move || {
            let het = matches!(nhan.recv_timeout(han), Err(RecvTimeoutError::Timeout));
            if het {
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
        assert!(pid_theo_ten("PING.EXE")?.contains(&t.pid));
        let canh = t.canh(Duration::from_millis(200));
        let t0 = Instant::now();
        assert!(t.cho_thoat(Duration::from_secs(10)));
        assert!(t0.elapsed() < Duration::from_secs(5));
        assert!(canh.thoi());
        con.wait()?;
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
}
