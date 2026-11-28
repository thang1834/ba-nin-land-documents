//! Đổi tên file KHÔNG ghi đè như `os.rename` của Python trên Windows (`MoveFileExW` không cờ): đích đã có → lỗi 183 (FileExistsError),
//! đổi tên chỉ khác hoa / thường vẫn được (cùng một file). `std::fs::rename` thì gọi `MoveFileExW(…, MOVEFILE_REPLACE_EXISTING)` — đè
//! lặng lẽ một PDF hồ sơ xuất hiện ở đích giữa lúc kiểm và lúc đổi (thư mục đồng bộ Drive, hai việc cùng thư mục).
//!
//! `unsafe` chỉ ở mô-đun này (crate để `unsafe_code = "deny"` thay `forbid`, như `crates/microstation`), mỗi chỗ có chú thích SAFETY.
#![allow(unsafe_code)]

use std::io;
use std::path::Path;

use windows::Win32::Storage::FileSystem::{MOVE_FILE_FLAGS, MoveFileExW};
use windows::core::HSTRING;

/// HRESULT của lỗi Win32 (0x8007xxxx) → `io::Error` mang mã Win32 (để `raw_os_error()` / `kind()` như lỗi của `std::fs`).
fn loi_io(e: &windows::core::Error) -> io::Error {
    let ma = e.code().0 as u32;
    if ma & 0xFFFF_0000 == 0x8007_0000 {
        io::Error::from_raw_os_error((ma & 0xFFFF) as i32)
    } else {
        io::Error::other(e.message())
    }
}

/// `os.rename(cu, moi)`: không ghi đè, không chép sang ổ khác.
pub fn doi_ten(cu: &Path, moi: &Path) -> io::Result<()> {
    let (a, b) = (HSTRING::from(cu), HSTRING::from(moi));
    // SAFETY: `a`, `b` là chuỗi UTF-16 kết thúc bằng 0 do HSTRING giữ, sống tới hết lời gọi; MoveFileExW chỉ đọc hai chuỗi này, không
    // giữ con trỏ sau khi trả về. Cờ 0: không MOVEFILE_REPLACE_EXISTING (đích có → lỗi), không MOVEFILE_COPY_ALLOWED — như os.rename.
    unsafe { MoveFileExW(&a, &b, MOVE_FILE_FLAGS(0)) }.map_err(|e| loi_io(&e))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn khong_ghi_de_va_doi_hoa_thuong() {
        let goc = std::env::temp_dir().join(format!("banin_doi_file_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&goc);
        std::fs::create_dir_all(&goc).unwrap();
        let (a, b) = (goc.join("a.pdf"), goc.join("b.pdf"));
        std::fs::write(&a, b"a").unwrap();
        std::fs::write(&b, b"b").unwrap();
        // đích đã có: lỗi 183 như FileExistsError, hai file giữ nguyên
        let e = doi_ten(&a, &b).unwrap_err();
        assert_eq!(e.raw_os_error(), Some(183));
        assert_eq!(std::fs::read(&b).unwrap(), b"b");
        assert_eq!(std::fs::read(&a).unwrap(), b"a");
        // chỉ khác hoa / thường: được, tên mới đúng chữ
        doi_ten(&a, &goc.join("A.pdf")).unwrap();
        let ten: Vec<String> = std::fs::read_dir(&goc)
            .unwrap()
            .map(|e| e.unwrap().file_name().to_string_lossy().into_owned())
            .collect();
        assert!(ten.contains(&"A.pdf".to_string()) && !ten.contains(&"a.pdf".to_string()));
        // đổi sang tên chưa có
        doi_ten(&goc.join("A.pdf"), &goc.join("c.pdf")).unwrap();
        assert_eq!(std::fs::read(goc.join("c.pdf")).unwrap(), b"a");
        std::fs::remove_dir_all(&goc).unwrap();
    }
}
