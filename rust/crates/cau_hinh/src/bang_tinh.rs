//! Đọc bảng tính như openpyxl `data_only=True`, và `excel_io.load_values` (LibreOffice chuyển .xls / tính lại công thức chưa có giá trị).
//!
//! Đọc qua trait [`So`] trên crate `xlsx`.

use std::borrow::Cow;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant, SystemTime};

use chrono::{NaiveDate, NaiveDateTime};
use loi::chu::{chuan_hoa_ten_cot, nfc};
use loi::py;
use xlsx::goi::Goi;
use xlsx::{GiaTri, Luc, doc_nhanh};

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

struct SoXlsx(xlsx::So<'static>);

fn loi_xlsx(e: xlsx::Loi) -> Loi {
    Loi::Khac("ValueError", e.0)
}

/// Mở sổ .xlsx / .xlsm.
pub fn mo(p: &Path) -> Kq<Box<dyn So>> {
    mo_byte(fs::read(p).map_err(loi_tep(p))?)
}

/// Mở sổ .xlsx / .xlsm thành sổ của crate `xlsx` (đọc ô đúng kiểu openpyxl: ngày, giờ, ô lỗi…).
pub fn mo_xlsx(p: &Path) -> Kq<xlsx::So<'static>> {
    mo_so(fs::read(p).map_err(loi_tep(p))?)
}

pub fn mo_byte(b: Vec<u8>) -> Kq<Box<dyn So>> {
    Ok(Box::new(SoXlsx(mo_so(b)?)))
}

/// Mở sổ; byte không phải zip / thiếu phần bắt buộc thì cùng loại ngoại lệ với openpyxl.
pub fn mo_so<'a>(b: impl Into<Cow<'a, [u8]>>) -> Kq<xlsx::So<'a>> {
    const CUOI: &[u8] = b"PK\x05\x06";
    const LOAI: &str = "[Content_Types].xml";
    let b = b.into();
    let duoi = b.get(b.len().saturating_sub(22 + 65_535)..).unwrap_or_default();
    if !duoi.windows(CUOI.len()).any(|x| x == CUOI) {
        return Err(Loi::Khac("BadZipFile", "File is not a zip file".to_string()));
    }
    let goi = Goi::mo(b).map_err(|e| Loi::Khac("BadZipFile", e.0))?;
    if !goi.co(LOAI) {
        let cau = format!("\"There is no item named '{LOAI}' in the archive\"");
        return Err(Loi::Khac("KeyError", cau));
    }
    // gói thiếu xl/workbook.xml: openpyxl ném KeyError khi đọc phần đó
    let thieu_wb = !goi.co("xl/workbook.xml");
    xlsx::So::tu_goi(goi).map_err(|e| {
        if thieu_wb {
            Loi::Khac(
                "KeyError",
                "\"There is no item named 'xl/workbook.xml' in the archive\"".to_string(),
            )
        } else {
            loi_xlsx(e)
        }
    })
}

/// None: ô trống.
fn gia_tri(v: GiaTri) -> Option<O> {
    Some(match v {
        GiaTri::Rong | GiaTri::DoiTuong => return None,
        GiaTri::Dung(b) => O::Dung(b),
        GiaTri::Nguyen(n) => i64::try_from(n).map_or_else(|_| O::Chu(n.to_string()), O::Nguyen),
        GiaTri::Thuc(x) => O::Thuc(x),
        GiaTri::Chu(s) | GiaTri::Loi(s) | GiaTri::CongThuc(s) => O::Chu(s),
        GiaTri::Luc(l) => ngay_gio(l).map_or_else(|| O::Chu(l.to_string()), O::Ngay),
    })
}

/// datetime; giờ / khoảng thời gian không kèm ngày → None.
fn ngay_gio(l: Luc) -> Option<NaiveDateTime> {
    let Luc::NgayGio(n) = l else { return None };
    let (d, g) = (n.ngay, n.gio);
    NaiveDate::from_ymd_opt(d.nam, d.thang.into(), d.ngay.into())?.and_hms_micro_opt(g.gio, g.phut, g.giay, g.micro)
}

impl So for SoXlsx {
    fn ten_sheet(&self) -> Vec<String> {
        self.0.cac_sheet().map(|s| s.ten().to_string()).collect()
    }

    fn dau(&self) -> Option<String> {
        self.0.cac_sheet().find(|s| s.la_sheet()).map(|s| s.ten().to_string())
    }

    fn sheet(&mut self, ten: &str) -> Kq<Sheet> {
        let ws = self.0.sheet_ten(ten).map_err(loi_xlsx)?;
        let mut s = Sheet {
            ten: ten.to_string(),
            hang: Vec::new(),
        };
        for r in ws.cac_dong() {
            let o = ws.o_cua_dong(r, true).map_err(loi_xlsx)?;
            let o: Vec<(u32, O)> = o.into_iter().filter_map(|(c, v)| Some((c, gia_tri(v)?))).collect();
            if !o.is_empty() {
                s.hang.push((r, o));
            }
        }
        Ok(s)
    }

    fn cong_thuc_chua_tinh(&mut self) -> Kq<usize> {
        let mt = self.0.moi_truong();
        let cac: Vec<usize> = self
            .0
            .cac_sheet()
            .enumerate()
            .filter(|(_, s)| s.la_sheet())
            .map(|(i, _)| i)
            .collect();
        let mut n = 0;
        for i in cac {
            let x = self.0.doc_xml_sheet(i).map_err(loi_xlsx)?;
            if x.contains("<f") {
                n += doc_nhanh::cong_thuc_chua_tinh(&x, &mt).map_err(loi_xlsx)?;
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

/// Phần LibreOffice của `excel_report.recalc_check`: chép `bao_cao` vào thư mục tạm, `--convert-to xlsx` (chờ tối đa `giay` giây, thoát
/// mà không ra file thì chạy lại một lần, không in gì) → byte bản đã tính lại, hay `Err(ly_do_soffice)` khi LibreOffice không tạo file.
/// Máy chưa cài LibreOffice / hết giờ → `Loi::Chay`.
pub fn tinh_lai_libreoffice(c: &CauHinh, bao_cao: &Path, giay: u64) -> Kq<Result<Vec<u8>, String>> {
    let Some(soffice) = find_libreoffice() else {
        return Err(Loi::Chay("Không tìm thấy LibreOffice".to_string()));
    };
    let tam = Tam::tao()?;
    let vao = tam.0.join("in.xlsx");
    fs::copy(bao_cao, &vao).map_err(loi_tep(bao_cao))?;
    let ra = tam.0.join("out");
    fs::create_dir_all(&ra).map_err(loi_tep(&ra))?;
    let ho_so = HoSoLo::tao(&c.duong_chung().he_thong)?;
    let dich = ra.join("in.xlsx");
    let mut lan = 0;
    let x = loop {
        let mut lenh = Command::new(&soffice);
        lenh.args(["--headless", "--norestore"])
            .arg(format!("-env:UserInstallation={}", uri(&tep::that(&ho_so.0))))
            .args(["--convert-to", "xlsx", "--outdir"])
            .arg(&ra)
            .arg(&vao);
        let Some(x) = chay_han(&mut lenh, giay).map_err(loi_tep(&soffice))? else {
            return Err(Loi::Chay(format!("LibreOffice không trả lời sau {giay} s")));
        };
        lan += 1;
        if x.ma == Some(0) || dich.exists() || lan == 2 {
            break x;
        }
    };
    if !dich.exists() {
        return Ok(Err(ly_do(&x, &ho_so.0)));
    }
    Ok(Ok(fs::read(&dich).map_err(loi_tep(&dich))?))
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
    let (so, cach) = load_values_xlsx(c, p, bao)?;
    Ok((Box::new(SoXlsx(so)), cach))
}

/// `excel_io.load_values` trả sổ của crate `xlsx` (lệnh cần ô đúng kiểu openpyxl).
pub fn load_values_xlsx(c: &CauHinh, p: &Path, bao: &mut dyn FnMut(&str)) -> Kq<(xlsx::So<'static>, CachDoc)> {
    let Ok(m) = fs::metadata(p) else {
        return Err(Loi::Dung(format!("✗ Không thấy file: {}", tep::chu(p))));
    };
    let ten = tep::ten(p);
    bao(&format!("   · {ten} ({}): đang đọc…", tep::mb(m.len())));
    let duoi = tep::duoi(&ten);
    let ly_do = if duoi == ".xlsx" || duoi == ".xlsm" {
        let mut so = SoXlsx(mo_xlsx(p)?);
        match so.cong_thuc_chua_tinh()? {
            0 => {
                let cach = CachDoc {
                    doc_bang: "openpyxl",
                    ly_do: None,
                };
                return Ok((so.0, cach));
            }
            n => format!("{n} ô công thức chưa có giá trị lưu — tính lại bằng LibreOffice"),
        }
    } else {
        let goc = ten.get(tep::than(&ten).len()..).unwrap_or_default();
        format!("định dạng {goc} — chuyển sang .xlsx bằng LibreOffice")
    };
    bao(&format!("   ⚠ {ten}: {ly_do}"));
    let tam = Tam::tao()?;
    let so = mo_xlsx(&chuyen_libreoffice(c, p, &tam.0, bao)?)?;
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
