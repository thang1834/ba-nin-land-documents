//! `scripts/excel_io.py`: đọc Excel đầu vào cho đúng giá trị; LibreOffice (chương trình ngoài) chuyển file không phải .xlsx và tính lại file
//! có công thức chưa lưu giá trị. File nguồn không bao giờ bị sửa.
//!
//! `pham_vi_du_lieu` ở [`crate::Sheet`], `dong_nhanh` ở [`crate::doc_nhanh`].

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU32, Ordering};
use std::thread;
use std::time::{Duration, Instant, SystemTime};

pub use loi::chu::chuan_hoa_ten_cot;

use crate::doc_nhanh;
use crate::loi::{Kq, loi};
use crate::so::So;

/// Giây chờ tối đa một lệnh LibreOffice.
pub const LO_TIMEOUT: u64 = 300;
const HO_SO_DAI: usize = 140;
const CU: Duration = Duration::from_secs(86_400);

/// Số ô công thức chưa có giá trị tính sẵn của cả sổ.
pub fn cong_thuc_chua_tinh(b: &[u8]) -> Kq<usize> {
    let mut so = So::mo(b)?;
    let mt = so.moi_truong();
    let cac: Vec<usize> = so.cac_sheet().enumerate().filter(|(_, s)| s.la_sheet()).map(|(i, _)| i).collect();
    cac.iter()
        .map(|&i| {
            let x = so.doc_xml_sheet(i)?;
            if x.contains("<f") {
                doc_nhanh::cong_thuc_chua_tinh(&x, &mt)
            } else {
                Ok(0)
            }
        })
        .sum()
}

/// LibreOffice headless với hồ sơ riêng của tiến trình, xóa khi thôi dùng.
pub struct Soffice {
    soffice: PathBuf,
    ho_so: PathBuf,
}

/// Kết quả một lệnh soffice.
pub struct KetQua {
    ma: Option<i32>,
    chu: String,
}

impl Drop for Soffice {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.ho_so);
    }
}

impl Soffice {
    /// `goc`: thư mục hồ sơ chung (data/_he_thong/libreoffice). Bản Python đặt tên hồ sơ p<pid>, ở đây r<pid>: hai bên không dọn của nhau.
    /// Hồ sơ sót của lần chạy bị giết thì dọn sau một ngày.
    pub fn moi(soffice: &Path, goc: &Path) -> Kq<Self> {
        don_cu(goc);
        let ho_so = goc.join(format!("r{}", std::process::id()));
        fs::create_dir_all(&ho_so)?;
        Ok(Soffice {
            soffice: soffice.to_path_buf(),
            ho_so: std::path::absolute(&ho_so)?,
        })
    }

    fn lenh(&self) -> Command {
        let mut c = Command::new(&self.soffice);
        c.args(["--headless", "--norestore"]);
        c.arg(format!("-env:UserInstallation={}", uri(&self.ho_so)));
        c
    }

    /// Chạy một lệnh, chờ tối đa `han` giây (quá thì giết).
    fn chay(&self, tham_so: &[&str], han: u64) -> Kq<Option<KetQua>> {
        let mut con = self
            .lenh()
            .args(tham_so)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()?;
        // đọc hai ống ở luồng riêng: ống đầy thì soffice đứng
        let doc = |r: Option<Box<dyn std::io::Read + Send>>| {
            thread::spawn(move || {
                let mut b = Vec::new();
                if let Some(mut r) = r {
                    let _ = r.read_to_end(&mut b);
                }
                String::from_utf8_lossy(&b).trim().to_string()
            })
        };
        let ra = doc(con.stdout.take().map(|r| Box::new(r) as Box<_>));
        let loi_ra = doc(con.stderr.take().map(|r| Box::new(r) as Box<_>));
        let het = Instant::now() + Duration::from_secs(han);
        let ma = loop {
            if let Some(s) = con.try_wait()? {
                break s.code();
            }
            if Instant::now() >= het {
                let _ = con.kill();
                let _ = con.wait();
                return Ok(None);
            }
            thread::sleep(Duration::from_millis(100));
        };
        let (ra, loi_ra) = (ra.join().unwrap_or_default(), loi_ra.join().unwrap_or_default());
        let chu = if loi_ra.is_empty() { ra } else { loi_ra };
        Ok(Some(KetQua { ma, chu }))
    }

    /// `excel_io.ly_do_soffice`
    fn ly_do(&self, k: &KetQua) -> String {
        let ma = match k.ma {
            None => "None".to_string(),
            Some(m) if (0..256).contains(&m) => m.to_string(),
            Some(m) => format!("0x{:08X}", u32::from_ne_bytes(m.to_ne_bytes())),
        };
        let n = k.chu.chars().count();
        let cuoi: String = k.chu.chars().skip(n.saturating_sub(300)).collect();
        let mut s = if cuoi.is_empty() {
            format!("mã thoát {ma}, LibreOffice không in lý do")
        } else {
            format!("mã thoát {ma}: {cuoi}")
        };
        let ho_so = self.ho_so.to_string_lossy();
        if ma == "0xC0000409" && ho_so.chars().count() > HO_SO_DAI {
            s.push_str(&format!(
                " — LibreOffice không tạo được hồ sơ {ho_so} vì đường dẫn quá dài: đặt dữ liệu ở thư mục ngắn (ví dụ C:\\BaNin)"
            ));
        }
        s
    }

    /// `convert_with_libreoffice`: chuyển / tính lại file → .xlsx trong `ra_dir`. `log`: in từng dòng như bản Python.
    pub fn chuyen(&self, tep: &Path, ra_dir: &Path, han: u64, log: &mut dyn FnMut(&str)) -> Kq<PathBuf> {
        fs::create_dir_all(ra_dir)?;
        let ten = tep.file_name().unwrap_or_default().to_string_lossy().into_owned();
        log(&format!("   · LibreOffice đang chuyển {ten} (chờ tối đa {han} s)…"));
        let t0 = Instant::now();
        let mut ra = ra_dir.join(tep.file_stem().unwrap_or_default()).into_os_string();
        ra.push(".xlsx");
        let ra = PathBuf::from(ra);
        let (tep_s, dir_s) = (tep.to_string_lossy(), ra_dir.to_string_lossy());
        let ts = ["--convert-to", "xlsx", "--outdir", &dir_s, &tep_s];
        let mut kq = None;
        // thoát không ra file → chạy lại đúng một lần: hồ sơ mới ở đường dẫn dài, lần khởi động đầu tự dừng
        for lan in 0..2 {
            let Some(k) = self.chay(&ts, han)? else {
                return loi(format!(
                    "LibreOffice không trả lời sau {han} s khi chuyển {ten}. Kết thúc tiến trình soffice.exe / soffice.bin còn treo (Task \
                     Manager), đóng cửa sổ LibreOffice rồi chạy lại; nếu vẫn vậy, mở file bằng Excel và Lưu dưới dạng .xlsx"
                ));
            };
            let xong = k.ma == Some(0) || ra.exists();
            if !xong && lan == 0 {
                log(&format!(
                    "   · LibreOffice dừng khi chuyển {ten} ({}) — chạy lại một lần",
                    self.ly_do(&k)
                ));
            }
            kq = Some(k);
            if xong {
                break;
            }
        }
        if let Some(k) = kq
            && (k.ma != Some(0) || !ra.exists())
        {
            return loi(format!(
                "LibreOffice không chuyển được {ten} — chạy lại; còn lỗi thì kết thúc soffice.exe / soffice.bin còn chạy trong Task Manager, \
                 hoặc mở file bằng Excel, Lưu dưới dạng .xlsx rồi chạy lại. Chi tiết: {}",
                self.ly_do(&k)
            ));
        }
        log(&format!("   · LibreOffice chuyển xong sau {:.0} s", t0.elapsed().as_secs_f64()));
        Ok(ra)
    }
}

fn don_cu(goc: &Path) {
    let Ok(ds) = fs::read_dir(goc) else { return };
    for d in ds.flatten() {
        let ten = d.file_name().to_string_lossy().into_owned();
        let la_ho_so = ten
            .strip_prefix('r')
            .is_some_and(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()));
        let cu = d
            .metadata()
            .and_then(|m| m.modified())
            .is_ok_and(|t| SystemTime::now().duration_since(t).is_ok_and(|k| k > CU));
        if la_ho_so && cu {
            let _ = fs::remove_dir_all(d.path());
        }
    }
}

/// Path.as_uri()
fn uri(p: &Path) -> String {
    let s = p.to_string_lossy().replace('\\', "/");
    let s = s.strip_prefix("//?/").unwrap_or(&s);
    let mut ra = String::from(if s.starts_with('/') { "file://" } else { "file:///" });
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || b"-._~/:".contains(&b) {
            ra.push(char::from(b));
        } else {
            ra.push_str(&format!("%{b:02X}"));
        }
    }
    ra
}

/// Nội dung file để mở bằng [`So::mo`], kèm cách đã đọc.
pub struct TepDoc {
    pub du_lieu: Vec<u8>,
    /// "openpyxl" / "libreoffice→openpyxl" như bản Python ghi nhật ký.
    pub doc_bang: &'static str,
    pub ly_do: Option<String>,
}

static SO_TAM: AtomicU32 = AtomicU32::new(0);

/// `excel_io.load_values`: đọc giá trị bằng `gia_tri_nho`. `office`: tạo [`Soffice`] khi cần (None: máy chưa cài LibreOffice).
pub fn load_values(tep: &Path, office: &dyn Fn() -> Kq<Option<Soffice>>, log: &mut dyn FnMut(&str)) -> Kq<TepDoc> {
    if !tep.exists() {
        return loi(format!("✗ Không thấy file: {}", tep.display()));
    }
    let ten = tep.file_name().unwrap_or_default().to_string_lossy().into_owned();
    let du_lieu = fs::read(tep)?;
    #[allow(clippy::cast_precision_loss)]
    let mb = du_lieu.len() as f64 / 1e6;
    log(&format!("   · {ten} ({mb:.1} MB): đang đọc…"));
    let duoi = tep.extension().unwrap_or_default().to_string_lossy().to_lowercase();
    let ly_do = if duoi != "xlsx" && duoi != "xlsm" {
        let duoi = tep.extension().map(|e| format!(".{}", e.to_string_lossy())).unwrap_or_default();
        format!("định dạng {duoi} — chuyển sang .xlsx bằng LibreOffice")
    } else {
        match cong_thuc_chua_tinh(&du_lieu)? {
            0 => {
                return Ok(TepDoc {
                    du_lieu,
                    doc_bang: "openpyxl",
                    ly_do: None,
                });
            }
            n => format!("{n} ô công thức chưa có giá trị lưu — tính lại bằng LibreOffice"),
        }
    };
    log(&format!("   ⚠ {ten}: {ly_do}"));
    let Some(o) = office()? else {
        return loi("Không tìm thấy LibreOffice (cần để chuyển .xls/.ods hoặc tính lại công thức)");
    };
    let tam = std::env::temp_dir().join(format!(
        "gtdd_xlsx_{}_{}",
        std::process::id(),
        SO_TAM.fetch_add(1, Ordering::Relaxed)
    ));
    let kq = o.chuyen(tep, &tam, LO_TIMEOUT, log).and_then(|p| Ok(fs::read(p)?));
    // bản chuyển đổi có tên chủ, CCCD: xóa ngay, còn bị giữ thì thôi
    let _ = fs::remove_dir_all(&tam);
    Ok(TepDoc {
        du_lieu: kq?,
        doc_bang: "libreoffice→openpyxl",
        ly_do: Some(ly_do),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn duong_dan() {
        assert_eq!(uri(Path::new("C:\\Bá Nin\\a")), "file:///C:/B%C3%A1%20Nin/a");
        assert_eq!(uri(Path::new("/tmp/a")), "file:///tmp/a");
    }

    #[test]
    fn thieu_file() {
        let e = load_values(Path::new("khong-co.xlsx"), &|| Ok(None), &mut |_| {})
            .map(|_| ())
            .unwrap_err();
        assert!(e.to_string().contains("Không thấy file"));
    }
}
