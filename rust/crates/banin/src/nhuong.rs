//! Nhường bản Python: đầu vào mà bản Rust chưa chắc làm trùng (`Loi::KhongChac` của các crate tính, ô / file dạng lạ) thì lệnh thoát mã
//! [`MA_NHUONG`] mà không để lại gì khác bản Python sẽ ghi lại y hệt; `scripts/lenh_rust.py` (lớp bọc) khi đó chạy script Python với cùng
//! tham số. Lệnh nhường trước khi in / ghi gì (Bước 1, 2) chỉ cần [`Ngung`] / [`ket`]; lệnh chỉ biết nhường sau khi đã ghi (Bước 5, báo cáo
//! ngày) ghi qua [`SoGhi`] để hoàn tác, và gom chữ in ra tới cuối lượt (in một lần khi chắc chắn không nhường).

use std::collections::HashSet;
use std::fs;
use std::io;
use std::io::Write;
use std::path::{Path, PathBuf};

/// Mã thoát "nhường bản Python" (EX_TEMPFAIL; script Python không bao giờ thoát mã này).
pub const MA_NHUONG: u8 = 75;

/// Mã thoát "nhường tiếp": lệnh đã ghi một phần (phần ghi rồi đúng như bản Python sẽ ghi) rồi mới gặp dạng chưa chắc làm trùng; nơi gọi
/// chạy bản Python làm NỐT phần còn lại, không làm lại phần đã ghi (`banin doi-ten-gcn doc`: bộ nhớ đã có các file đọc xong — bản Python
/// chạy lại không `--doc-lai`). Chỉ nơi gọi biết cách làm nốt mới dùng (trung_tam/tho_doi_ten.py).
pub const MA_NHUONG_TIEP: u8 = 76;

/// File (tùy chọn) nhận thêm một dòng `<lệnh>\t<lý do>` mỗi lần nhường — bộ so / người đo đếm được. Lý do không mang giá trị ô.
pub const BIEN_GHI: &str = "BANIN_LENH_NHUONG";

/// Lệnh dừng: lỗi như bản Python, hay nhường bản Python.
#[derive(Debug)]
pub enum Ngung {
    Loi(cau_hinh::Loi),
    Nhuong(String),
}

pub type Kq<T> = Result<T, Ngung>;

impl From<cau_hinh::Loi> for Ngung {
    fn from(e: cau_hinh::Loi) -> Ngung {
        Ngung::Loi(e)
    }
}

impl From<buoc_4_chung::Hong> for Ngung {
    fn from(e: buoc_4_chung::Hong) -> Ngung {
        match e {
            buoc_4_chung::Hong::Nhuong(l) => Ngung::Nhuong(l),
            buoc_4_chung::Hong::Loi(l) => Ngung::Loi(l),
        }
    }
}

pub fn nhuong<T>(ly_do: impl Into<String>) -> Kq<T> {
    Err(Ngung::Nhuong(ly_do.into()))
}

/// Ghi lý do nhường vào file của [`BIEN_GHI`] (nếu đặt); lỗi ghi thì bỏ qua.
pub fn ghi_ly_do(lenh: &str, ly_do: &str) {
    let Some(tep) = std::env::var_os(BIEN_GHI).filter(|t| !t.is_empty()) else {
        return;
    };
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(tep) {
        let _ = writeln!(f, "{lenh}\t{}", ly_do.replace(['\n', '\t'], " "));
    }
}

/// Kết thúc lệnh: nhường → ghi lý do, trả [`MA_NHUONG`].
pub fn ket(lenh: &str, kq: Kq<u8>) -> cau_hinh::Kq<u8> {
    match kq {
        Ok(m) => Ok(m),
        Err(Ngung::Loi(e)) => Err(e),
        Err(Ngung::Nhuong(l)) => {
            ghi_ly_do(lenh, &l);
            Ok(MA_NHUONG)
        }
    }
}

enum Viec {
    TaoTep(PathBuf),
    SuaTep(PathBuf, Vec<u8>),
    TaoThuMuc(PathBuf),
}

/// Ảnh chụp một thư mục trước một việc tự ghi vào đó.
pub struct Chup {
    thu_muc: PathBuf,
    co: bool,
    /// file đang có (chưa có trong sổ) và nội dung lúc chụp
    tep: Vec<(PathBuf, Option<Vec<u8>>)>,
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

    /// Trước khi gọi một việc tự ghi vào thư mục `d` (đệm `_he_thong/da_lam/`…): chụp nội dung các file đang có. Sau việc đó gọi
    /// [`SoGhi::sau_chup`]: chỉ file đã đổi / mới / thư mục mới vào sổ — file việc đó không đụng (khóa của máy chủ giao diện…) không bị
    /// ghi lại khi hoàn tác, kẻo đè lên thay đổi của tiến trình khác.
    pub fn chup_thu_muc(&mut self, d: &Path) -> Chup {
        let tep = fs::read_dir(d)
            .map(|r| r.flatten().map(|e| e.path()).filter(|p| p.is_file()).collect::<Vec<_>>())
            .unwrap_or_default()
            .into_iter()
            .filter(|p| !self.da_ghi.contains(p))
            .map(|p| {
                let b = fs::read(&p).ok();
                (p, b)
            })
            .collect();
        Chup {
            thu_muc: d.to_path_buf(),
            co: d.is_dir(),
            tep,
        }
    }

    /// Xem [`SoGhi::chup_thu_muc`].
    pub fn sau_chup(&mut self, c: Chup) {
        if !c.co && c.thu_muc.is_dir() {
            self.viec.push(Viec::TaoThuMuc(c.thu_muc.clone()));
        }
        for (p, b) in &c.tep {
            // không đọc được lúc chụp (file đang khóa…) thì không hoàn tác được: bỏ qua như truoc_khi_ghi
            if let Some(b) = b
                && fs::read(p).ok().as_ref() != Some(b)
                && self.da_ghi.insert(p.clone())
            {
                self.viec.push(Viec::SuaTep(p.clone(), b.clone()));
            }
        }
        for e in fs::read_dir(&c.thu_muc)
            .map(|r| r.flatten().collect::<Vec<_>>())
            .unwrap_or_default()
        {
            let p = e.path();
            if p.is_file() && !c.tep.iter().any(|(x, _)| *x == p) && self.da_ghi.insert(p.clone()) {
                self.viec.push(Viec::TaoTep(p));
            }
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

    #[test]
    fn chup_chi_hoan_tac_file_da_doi() {
        let goc = std::env::temp_dir().join(format!("banin_nhuong_chup_{}", std::process::id()));
        let _ = fs::remove_dir_all(&goc);
        fs::create_dir_all(&goc).unwrap();
        let (giu, doi) = (goc.join("khoa.lock"), goc.join("dem.json"));
        fs::write(&giu, b"1").unwrap();
        fs::write(&doi, b"cu").unwrap();
        let mut s = SoGhi::default();
        let c = s.chup_thu_muc(&goc);
        fs::write(&doi, b"moi").unwrap();
        fs::write(goc.join("them.json"), b"x").unwrap();
        s.sau_chup(c);
        // tiến trình khác ghi file mà việc kia không đụng: hoàn tác không được đè
        fs::write(&giu, b"2").unwrap();
        s.hoan_tac();
        assert_eq!(fs::read(&giu).unwrap(), b"2");
        assert_eq!(fs::read(&doi).unwrap(), b"cu");
        assert!(!goc.join("them.json").exists());
        fs::remove_dir_all(&goc).unwrap();
    }
}
