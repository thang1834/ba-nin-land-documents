//! File PID của phiên (`doc_dgn.file_pid`) và dọn MicroStation mồ côi của lượt đọc trước (`doc_dgn._close_orphan_windows`).

use std::fs;
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

use crate::tien_trinh::{pid_theo_ten, tao_luc, tat, ten_cua};

pub const EXE: &str = "ustation.exe";

/// `<thư mục>/microstation_<pid ustation>.pid`
pub fn file_pid(thu_muc: &Path, pid: u32) -> PathBuf {
    thu_muc.join(format!("microstation_{pid}.pid"))
}

/// Ghi "<pid ustation>\t<pid tiến trình này>\n" như bản Python.
pub fn ghi(thu_muc: &Path, pid: u32) -> std::io::Result<()> {
    fs::create_dir_all(thu_muc)?;
    fs::write(file_pid(thu_muc, pid), format!("{pid}\t{}\n", std::process::id()))
}

/// `_python_song`: tiến trình mở phiên còn sống — Python (bản cũ) hay `banin` (bản này; `doc_dgn._python_alive` nhận cả hai).
fn mo_phien_song(pid: u32) -> bool {
    ten_cua(pid).is_some_and(|t| {
        let t = t.to_lowercase();
        t.contains("python") || t.contains("banin")
    })
}

fn so(s: &str) -> Option<u32> {
    (!s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()))
        .then(|| s.parse().ok())
        .flatten()
}

/// MicroStation mồ côi của lượt đọc trước trong thư mục này: tiến trình mở phiên đã chết mà ustation.exe còn chạy (đóng giao diện / tắt
/// máy chủ giữa lúc đọc của bản Python). Tắt nó trước khi khởi động, không thì lượt đọc này gặp "MicroStation đang mở". Tiến trình mở
/// phiên còn sống thì để yên; ustation ra đời SAU lúc ghi file (+5 giây) là PID tái cấp: chỉ xóa file. → số tiến trình đã tắt.
pub fn tat_mo_coi(thu_muc: &Path) -> usize {
    let mut cac: Vec<PathBuf> = fs::read_dir(thu_muc)
        .into_iter()
        .flatten()
        .flatten()
        .map(|e| e.path())
        .filter(|p| {
            let t = p.file_name().map(|s| s.to_string_lossy().to_lowercase()).unwrap_or_default();
            t.starts_with("microstation_") && t.ends_with(".pid")
        })
        .collect();
    cac.sort();
    let (mut n, mut song) = (0, None);
    for f in cac {
        let (Ok(chu), Ok(gio)) = (fs::read_to_string(&f), fs::metadata(&f).and_then(|m| m.modified())) else {
            continue;
        };
        let ghi_luc = gio.duration_since(UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64());
        let cac_so: Vec<&str> = chu.split_whitespace().collect();
        let (Some(us), Some(mo)) = (cac_so.first().copied().and_then(so), cac_so.get(1).copied().and_then(so)) else {
            continue;
        };
        if mo_phien_song(mo) {
            continue;
        }
        if song.get_or_insert_with(|| pid_theo_ten(EXE)).contains(&us) && tao_luc(us).is_none_or(|tao| tao <= ghi_luc + 5.0) && tat(us) {
            n += 1;
        }
        let _ = fs::remove_file(&f);
    }
    n
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn file_pid_cua_tien_trinh_da_chet_thi_xoa_con_song_thi_giu() -> std::io::Result<()> {
        let d = std::env::temp_dir().join(format!("thums_pid_{}", std::process::id()));
        fs::create_dir_all(&d)?;
        // ustation không có (PID 4 là System, không phải ustation), tiến trình mở phiên chết → xóa file, không tắt gì
        fs::write(d.join("microstation_4.pid"), "4\t4294967000\n")?;
        // tiến trình mở phiên còn sống (chính bản test: tên không có python / banin → coi như đã chết)
        fs::write(d.join("microstation_8.pid"), format!("8\t{}\n", std::process::id()))?;
        fs::write(d.join("microstation_x.pid"), "abc\n")?;
        assert_eq!(tat_mo_coi(&d), 0);
        let mut con: Vec<String> = fs::read_dir(&d)?
            .flatten()
            .map(|e| e.file_name().to_string_lossy().into_owned())
            .collect();
        con.sort();
        assert_eq!(con, ["microstation_x.pid"]);
        ghi(&d, 123)?;
        assert_eq!(fs::read_to_string(file_pid(&d, 123))?, format!("123\t{}\n", std::process::id()));
        fs::remove_dir_all(&d)
    }

    #[test]
    fn chi_nhan_so_ascii() {
        assert_eq!(so("123"), Some(123));
        assert_eq!(so(""), None);
        assert_eq!(so("-1"), None);
        assert_eq!(so("99999999999"), None);
    }
}
