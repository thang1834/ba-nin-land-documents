//! Nhường bản Python: lệnh gặp đầu vào bản Rust không chắc làm trùng (`KhongChac`, lỗi mà bản Python sẽ báo bằng câu của thư viện) thì
//! hoàn tác mọi file đã ghi, không in gì và thoát mã [`MA_NHUONG`]; `scripts/lenh_rust.py` (tấm đệm) thấy mã đó thì chạy script Python
//! với cùng tham số. Vì vậy lệnh nhường được gom chữ in ra tới cuối lượt (in một lần khi chắc chắn không nhường).

use std::collections::HashSet;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

/// Mã thoát "nhường bản Python" — không script nào dùng (0, 1, 2).
pub const MA_NHUONG: u8 = 75;

enum Viec {
    TaoTep(PathBuf),
    SuaTep(PathBuf, Vec<u8>),
    TaoThuMuc(PathBuf),
}

/// Sổ các việc ghi đĩa của một lượt, để hoàn tác khi nhường.
#[derive(Default)]
pub struct SoGhi {
    viec: Vec<Viec>,
    da_ghi: HashSet<PathBuf>,
}

impl SoGhi {
    /// `Path(d).mkdir(parents=True, exist_ok=True)`, nhớ các thư mục vừa tạo.
    pub fn tao_thu_muc(&mut self, d: &Path) -> io::Result<()> {
        let mut thieu = Vec::new();
        let mut x = Some(d);
        while let Some(p) = x.filter(|p| !p.as_os_str().is_empty() && !p.exists()) {
            thieu.push(p.to_path_buf());
            x = p.parent();
        }
        fs::create_dir_all(d)?;
        self.viec.extend(thieu.into_iter().rev().map(Viec::TaoThuMuc));
        Ok(())
    }

    /// Gọi trước khi ghi / thay `p`: nhớ nội dung cũ (hay việc tạo mới) một lần cho mỗi file.
    pub fn truoc_khi_ghi(&mut self, p: &Path) {
        if !self.da_ghi.insert(p.to_path_buf()) {
            return;
        }
        match fs::read(p) {
            Ok(b) => self.viec.push(Viec::SuaTep(p.to_path_buf(), b)),
            Err(_) if !p.exists() => self.viec.push(Viec::TaoTep(p.to_path_buf())),
            Err(_) => {}
        }
    }

    /// Có ghi gì chưa
    pub fn rong(&self) -> bool {
        self.viec.is_empty()
    }

    /// Hoàn tác theo thứ tự ngược: xóa file / thư mục đã tạo, ghi lại nội dung cũ.
    pub fn hoan_tac(&mut self) {
        for v in self.viec.drain(..).rev() {
            let _ = match v {
                Viec::TaoTep(p) => fs::remove_file(p),
                Viec::SuaTep(p, b) => fs::write(p, b),
                Viec::TaoThuMuc(d) => fs::remove_dir(d),
            };
        }
        self.da_ghi.clear();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hoan_tac_het() {
        let goc = std::env::temp_dir().join(format!("banin_nhuong_{}", std::process::id()));
        let _ = fs::remove_dir_all(&goc);
        fs::create_dir_all(&goc).unwrap();
        let cu = goc.join("cu.txt");
        fs::write(&cu, b"cu").unwrap();
        let mut s = SoGhi::default();
        let d = goc.join("a").join("b");
        s.tao_thu_muc(&d).unwrap();
        s.truoc_khi_ghi(&d.join("moi.txt"));
        fs::write(d.join("moi.txt"), b"moi").unwrap();
        s.truoc_khi_ghi(&cu);
        fs::write(&cu, b"doi").unwrap();
        s.truoc_khi_ghi(&cu);
        fs::write(&cu, b"doi 2").unwrap();
        assert!(!s.rong());
        s.hoan_tac();
        assert_eq!(fs::read(&cu).unwrap(), b"cu");
        assert!(!goc.join("a").exists());
        fs::remove_dir_all(&goc).unwrap();
    }
}
