//! Đọc bảng tính như openpyxl `data_only=True`, và `excel_io.load_values` (LibreOffice chuyển .xls / tính lại công thức chưa có giá trị).
//!
//! Đọc qua trait [`So`]: calamine chỉ dùng tạm trong file này, đổi sang crate `xlsx` của dự án thì viết lại [`mo`].

use std::fs;
use std::io::{Cursor, Read};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant, SystemTime};

use calamine::{DataRef, Reader, SheetType, Xlsx, XlsxError};
use chrono::NaiveDateTime;
use loi::chu::{chuan_hoa_ten_cot, nfc};
use loi::py;

use crate::cau_hinh::{CauHinh, find_libreoffice};
use crate::json::J;
use crate::loi::{Kq, Loi, tep as loi_tep};
use crate::tep;

/// Giá trị một ô (không có biến thể rỗng: ô rỗng không được lưu).
#[derive(Debug, Clone, PartialEq)]
pub enum O {
    Dung(bool),
    Nguyen(i64),
    Thuc(f64),
    Chu(String),
    Ngay(NaiveDateTime),
}

impl O {
    /// `str(v)`
    pub fn str(&self) -> String {
        match self {
            O::Dung(b) => if *b { "True" } else { "False" }.to_string(),
            O::Nguyen(n) => n.to_string(),
            O::Thuc(x) => py::repr(*x),
            O::Chu(s) => s.clone(),
            O::Ngay(t) => {
                let s = t.format("%Y-%m-%d %H:%M:%S%.6f").to_string();
                s.strip_suffix(".000000").map_or(s.clone(), str::to_string)
            }
        }
    }

    /// `v in (None, '')`
    pub fn trong(&self) -> bool {
        matches!(self, O::Chu(s) if s.is_empty())
    }

    /// Giá trị để ghi JSON (`config.nfc_o`): chữ về NFC, số giữ kiểu, ngày thành chữ.
    pub fn json(&self) -> J {
        match self {
            O::Dung(b) => J::Dung(*b),
            O::Nguyen(n) => J::Nguyen(*n),
            O::Thuc(x) => J::Thuc(*x),
            O::Chu(s) => J::Chu(nfc(s)),
            O::Ngay(_) => J::Chu(self.str()),
        }
    }
}

/// `str(v or '')`
pub fn chu_hoac(o: Option<&O>) -> String {
    match o {
        None | Some(O::Dung(false) | O::Nguyen(0)) => String::new(),
        Some(O::Thuc(x)) if *x == 0.0 => String::new(),
        Some(o) => o.str(),
    }
}

/// `chuan_hoa_ten_cot(ô)`
pub fn ten_cot(o: Option<&O>) -> String {
    o.map_or_else(String::new, |o| chuan_hoa_ten_cot(&o.str()))
}

/// Một sheet: dòng, cột đếm từ 1.
#[derive(Debug, Clone, Default)]
pub struct Sheet {
    pub ten: String,
    /// (dòng, [(cột, giá trị)]) tăng dần
    hang: Vec<(u32, Vec<(u32, O)>)>,
}

impl Sheet {
    /// Dựng từ các ô theo thứ tự trong file.
    pub fn moi(ten: &str, o: Vec<((u32, u32), O)>) -> Sheet {
        let mut o = o;
        o.sort_by_key(|x| x.0); // sắp ổn định: ô lặp thì cái sau thắng
        let mut s = Sheet {
            ten: ten.to_string(),
            hang: Vec::new(),
        };
        for ((r, c), v) in o {
            if s.hang.last().is_none_or(|h| h.0 != r) {
                s.hang.push((r, Vec::new()));
            }
            if let Some((_, h)) = s.hang.last_mut() {
                match h.last_mut() {
                    Some(x) if x.0 == c => x.1 = v,
                    _ => h.push((c, v)),
                }
            }
        }
        s
    }

    /// `ws.cell(r, c).value`
    pub fn o(&self, r: u32, c: u32) -> Option<&O> {
        let (_, h) = self.hang.get(self.hang.binary_search_by_key(&r, |h| h.0).ok()?)?;
        h.get(h.binary_search_by_key(&c, |x| x.0).ok()?).map(|x| &x.1)
    }

    /// Các dòng có ô: (số dòng, [(cột, giá trị)])
    pub fn cac_hang(&self) -> &[(u32, Vec<(u32, O)>)] {
        &self.hang
    }

    /// `pham_vi_du_lieu`: (dòng cuối, cột cuối) có giá trị
    pub fn pham_vi(&self) -> (u32, u32) {
        let mut ra = (0, 0);
        for (r, h) in &self.hang {
            for (c, _) in h.iter().filter(|x| !x.1.trong()) {
                ra = (ra.0.max(*r), ra.1.max(*c));
            }
        }
        ra
    }
}

/// Một sổ bảng tính đã mở.
pub trait So {
    /// `wb.sheetnames`
    fn ten_sheet(&self) -> Vec<String>;
    /// Sheet dữ liệu đầu tiên (`wb.worksheets[0].title`)
    fn dau(&self) -> Option<String>;
    fn sheet(&mut self, ten: &str) -> Kq<Sheet>;
    /// Số ô có công thức mà file không lưu giá trị (`excel_io._uncached_formulas`)
    fn cong_thuc_chua_tinh(&mut self) -> Kq<usize>;
}

struct SoXlsx(Xlsx<Cursor<Vec<u8>>>);

fn loi_xlsx(e: XlsxError) -> Loi {
    match e {
        XlsxError::Zip(_) => Loi::Khac("BadZipFile", "File is not a zip file".to_string()),
        XlsxError::FileNotFound(f) => Loi::Khac("KeyError", format!("\"There is no item named '{f}' in the archive\"")),
        e => Loi::Khac("ValueError", e.to_string()),
    }
}

/// Mở sổ .xlsx / .xlsm.
pub fn mo(p: &Path) -> Kq<Box<dyn So>> {
    mo_byte(fs::read(p).map_err(loi_tep(p))?)
}

pub fn mo_byte(b: Vec<u8>) -> Kq<Box<dyn So>> {
    let so = Xlsx::new(Cursor::new(b)).map_err(loi_xlsx)?;
    // gói thiếu xl/workbook.xml: calamine mở được (không sheet nào), openpyxl thì không
    if so.sheet_names().is_empty() {
        return Err(loi_xlsx(XlsxError::FileNotFound("xl/workbook.xml".to_string())));
    }
    Ok(Box::new(SoXlsx(so)))
}

fn gia_tri(v: DataRef<'_>) -> Option<O> {
    #[allow(clippy::cast_possible_truncation)]
    let so = |x: f64| {
        if x.fract() == 0.0 && x.abs() < 9e15 {
            O::Nguyen(x as i64)
        } else {
            O::Thuc(x)
        }
    };
    Some(match v {
        DataRef::Empty => return None,
        DataRef::String(s) if s.is_empty() => return None, // công thức ra chuỗi rỗng: openpyxl cho None
        DataRef::Int(n) => O::Nguyen(n),
        DataRef::Float(x) => so(x),
        DataRef::String(s) | DataRef::DateTimeIso(s) | DataRef::DurationIso(s) => O::Chu(s),
        DataRef::SharedString(s) => O::Chu(s.to_string()),
        DataRef::Bool(b) => O::Dung(b),
        DataRef::DateTime(d) => match d.as_datetime().filter(|_| !d.is_duration()) {
            Some(t) => O::Ngay(t),
            None => so(d.as_f64()),
        },
        DataRef::Error(e) => O::Chu(e.to_string()),
    })
}

impl SoXlsx {
    fn cac_sheet(&self) -> Vec<String> {
        let md = self.0.sheets_metadata();
        md.iter()
            .filter(|s| s.typ == SheetType::WorkSheet)
            .map(|s| s.name.clone())
            .collect()
    }
}

impl So for SoXlsx {
    fn ten_sheet(&self) -> Vec<String> {
        self.0.sheet_names()
    }

    fn dau(&self) -> Option<String> {
        self.cac_sheet().into_iter().next()
    }

    fn sheet(&mut self, ten: &str) -> Kq<Sheet> {
        let mut doc = self.0.worksheet_cells_reader(ten).map_err(loi_xlsx)?;
        let mut o = Vec::new();
        while let Some(x) = doc.next_cell().map_err(loi_xlsx)? {
            let (r, c) = x.get_position();
            if let Some(v) = gia_tri(x.get_value().clone()) {
                o.push(((r + 1, c + 1), v));
            }
        }
        Ok(Sheet::moi(ten, o))
    }

    fn cong_thuc_chua_tinh(&mut self) -> Kq<usize> {
        let mut n = 0;
        for ten in self.cac_sheet() {
            let mut doc = self.0.worksheet_cells_reader(&ten).map_err(loi_xlsx)?;
            while let Some(x) = doc.next_cell_with_formula_metadata().map_err(loi_xlsx)? {
                let trong = match &x.value {
                    DataRef::Empty => true,
                    DataRef::String(s) => s.is_empty(),
                    _ => false,
                };
                n += usize::from(x.formula.is_some() && trong);
            }
        }
        Ok(n)
    }
}

// ---------------------------------------------------------------- LibreOffice
const LO_TIMEOUT: u64 = 300;

/// Kết quả một lệnh đã chạy xong.
struct Xong {
    ma: Option<i32>,
    ra: String,
    loi: String,
}

/// Chạy lệnh, chờ tối đa `giay` giây; hết giờ → giết, None.
fn chay_han(lenh: &mut Command, giay: u64) -> std::io::Result<Option<Xong>> {
    let mut con = lenh.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
    let hut = |ong: Option<Box<dyn Read + Send>>| {
        std::thread::spawn(move || {
            let mut b = Vec::new();
            if let Some(mut o) = ong {
                let _ = o.read_to_end(&mut b);
            }
            String::from_utf8_lossy(&b).into_owned()
        })
    };
    let ra = hut(con.stdout.take().map(|o| Box::new(o) as Box<dyn Read + Send>));
    let loi = hut(con.stderr.take().map(|o| Box::new(o) as Box<dyn Read + Send>));
    let bat_dau = Instant::now();
    loop {
        if let Some(tt) = con.try_wait()? {
            return Ok(Some(Xong {
                ma: tt.code(),
                ra: ra.join().unwrap_or_default(),
                loi: loi.join().unwrap_or_default(),
            }));
        }
        if bat_dau.elapsed().as_secs() >= giay {
            let _ = con.kill();
            let _ = con.wait();
            return Ok(None);
        }
        std::thread::sleep(Duration::from_millis(50));
    }
}

/// `p.as_uri()`
fn uri(p: &Path) -> String {
    let mut ra = "file://".to_string();
    let chu = tep::chu(p).replace('\\', "/");
    let than = match chu.get(..2) {
        Some(o) if o.ends_with(':') => {
            ra += &format!("/{o}");
            chu.get(2..).unwrap_or_default()
        }
        _ => chu.as_str(),
    };
    for b in than.bytes() {
        if b.is_ascii_alphanumeric() || b"/_.-~".contains(&b) {
            ra.push(char::from(b));
        } else {
            ra += &format!("%{b:02X}");
        }
    }
    ra
}

/// Hồ sơ người dùng LibreOffice của tiến trình này, xóa khi xong. Tên "r<pid>": bản Python dọn "p<pid>" của tiến trình không phải python.
struct HoSoLo(PathBuf);

impl HoSoLo {
    fn tao(he_thong: &Path) -> Kq<HoSoLo> {
        let goc = he_thong.join("libreoffice");
        for d in tep::con(&goc).unwrap_or_default() {
            // hồ sơ sót của lượt bị giết: cũ quá một ngày
            let cu = fs::metadata(&d)
                .and_then(|m| m.modified())
                .is_ok_and(|t| t.elapsed().is_ok_and(|x| x.as_secs() > 86_400));
            let ten = tep::ten(&d);
            if cu && ten.strip_prefix('r').is_some_and(|s| s.parse::<u32>().is_ok()) {
                let _ = fs::remove_dir_all(&d);
            }
        }
        let d = goc.join(format!("r{}", std::process::id()));
        fs::create_dir_all(&d).map_err(loi_tep(&d))?;
        Ok(HoSoLo(d))
    }
}

impl Drop for HoSoLo {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// `ly_do_soffice`
fn ly_do(x: &Xong, ho_so: &Path) -> String {
    let ma = match x.ma {
        Some(m) if (0..256).contains(&m) => m.to_string(),
        Some(m) => format!("0x{m:08X}"),
        None => "không rõ".to_string(),
    };
    let chu = if py::cat(&x.loi).is_empty() {
        py::cat(&x.ra)
    } else {
        py::cat(&x.loi)
    };
    let dai = py::dai(chu);
    let chi_tiet: String = chu.chars().skip(dai.saturating_sub(300)).collect();
    let mut kq = if chi_tiet.is_empty() {
        format!("mã thoát {ma}, LibreOffice không in lý do")
    } else {
        format!("mã thoát {ma}: {chi_tiet}")
    };
    let ho_so = tep::chu(&tep::that(ho_so));
    if ma == "0xC0000409" && py::dai(&ho_so) > 140 {
        kq += &format!(" — LibreOffice không tạo được hồ sơ {ho_so} vì đường dẫn quá dài: đặt dữ liệu ở thư mục ngắn (ví dụ C:\\BaNin)");
    }
    kq
}

/// `convert_with_libreoffice`: chuyển / tính lại thành .xlsx trong `ra` → đường dẫn mới
pub fn chuyen_libreoffice(c: &CauHinh, p: &Path, ra: &Path, bao: &mut dyn FnMut(&str)) -> Kq<PathBuf> {
    let Some(soffice) = find_libreoffice() else {
        return Err(Loi::Chay(
            "Không tìm thấy LibreOffice (cần để chuyển .xls/.ods hoặc tính lại công thức)".to_string(),
        ));
    };
    fs::create_dir_all(ra).map_err(loi_tep(ra))?;
    let ho_so = HoSoLo::tao(&c.duong_chung().he_thong)?;
    let ten = tep::ten(p);
    bao(&format!("   · LibreOffice đang chuyển {ten} (chờ tối đa {LO_TIMEOUT} s)…"));
    let t0 = Instant::now();
    let dich = ra.join(format!("{}.xlsx", tep::than(&ten)));
    let mut lan = 0;
    let x = loop {
        let mut lenh = Command::new(&soffice);
        lenh.args(["--headless", "--norestore"])
            .arg(format!("-env:UserInstallation={}", uri(&tep::that(&ho_so.0))))
            .args(["--convert-to", "xlsx", "--outdir"])
            .arg(ra)
            .arg(p);
        let Some(x) = chay_han(&mut lenh, LO_TIMEOUT).map_err(loi_tep(&soffice))? else {
            return Err(Loi::Chay(format!(
                "LibreOffice không trả lời sau {LO_TIMEOUT} s khi chuyển {ten}. Kết thúc tiến trình soffice.exe / soffice.bin còn treo (Task \
                 Manager), đóng cửa sổ LibreOffice rồi chạy lại; nếu vẫn vậy, mở file bằng Excel và Lưu dưới dạng .xlsx"
            )));
        };
        lan += 1;
        if x.ma == Some(0) || dich.exists() || lan == 2 {
            break x;
        }
        bao(&format!(
            "   · LibreOffice dừng khi chuyển {ten} ({}) — chạy lại một lần",
            ly_do(&x, &ho_so.0)
        ));
    };
    if x.ma != Some(0) || !dich.exists() {
        return Err(Loi::Chay(format!(
            "LibreOffice không chuyển được {ten} — chạy lại; còn lỗi thì kết thúc soffice.exe / soffice.bin còn chạy trong Task Manager, hoặc mở \
             file bằng Excel, Lưu dưới dạng .xlsx rồi chạy lại. Chi tiết: {}",
            ly_do(&x, &ho_so.0)
        )));
    }
    bao(&format!("   · LibreOffice chuyển xong sau {:.0} s", t0.elapsed().as_secs_f64()));
    Ok(dich)
}

/// Thư mục tạm xóa khi xong.
struct Tam(PathBuf);

impl Tam {
    /// Như tempfile.mkdtemp: thư mục mới (có sẵn là lỗi), chỉ chủ vào được (Linux) — bản chuyển đổi có họ tên, CCCD.
    fn tao() -> Kq<Tam> {
        let luc = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).map_or(0, |d| d.as_nanos());
        let d = std::env::temp_dir().join(format!("gtdd_xlsx_{}_{luc}", std::process::id()));
        #[cfg(unix)]
        let tao = std::os::unix::fs::DirBuilderExt::mode(&mut fs::DirBuilder::new(), 0o700).create(&d);
        #[cfg(not(unix))]
        let tao = fs::create_dir(&d);
        tao.map_err(loi_tep(&d))?;
        Ok(Tam(d))
    }
}

impl Drop for Tam {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// Cách đã đọc một file (`log['doc_bang']`, `log['ly_do']`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CachDoc {
    pub doc_bang: &'static str,
    pub ly_do: Option<String>,
}

/// `excel_io.load_values`: sổ với giá trị đúng. `bao` nhận các dòng nhật ký.
pub fn load_values(c: &CauHinh, p: &Path, bao: &mut dyn FnMut(&str)) -> Kq<(Box<dyn So>, CachDoc)> {
    let Ok(m) = fs::metadata(p) else {
        return Err(Loi::Dung(format!("✗ Không thấy file: {}", tep::chu(p))));
    };
    let ten = tep::ten(p);
    bao(&format!("   · {ten} ({}): đang đọc…", tep::mb(m.len())));
    let duoi = tep::duoi(&ten);
    let ly_do = if duoi == ".xlsx" || duoi == ".xlsm" {
        let mut so = mo(p)?;
        match so.cong_thuc_chua_tinh()? {
            0 => {
                let cach = CachDoc {
                    doc_bang: "openpyxl",
                    ly_do: None,
                };
                return Ok((so, cach));
            }
            n => format!("{n} ô công thức chưa có giá trị lưu — tính lại bằng LibreOffice"),
        }
    } else {
        let goc = ten.get(tep::than(&ten).len()..).unwrap_or_default();
        format!("định dạng {goc} — chuyển sang .xlsx bằng LibreOffice")
    };
    bao(&format!("   ⚠ {ten}: {ly_do}"));
    let tam = Tam::tao()?;
    let so = mo(&chuyen_libreoffice(c, p, &tam.0, bao)?)?;
    let cach = CachDoc {
        doc_bang: "libreoffice→openpyxl",
        ly_do: Some(ly_do),
    };
    Ok((so, cach))
}

#[cfg(all(test, unix))]
mod test {
    use std::os::unix::fs::PermissionsExt;

    #[test]
    fn thu_muc_tam_chi_chu_vao() {
        let t = super::Tam::tao().unwrap();
        assert_eq!(std::fs::metadata(&t.0).unwrap().permissions().mode() & 0o777, 0o700);
    }
}
