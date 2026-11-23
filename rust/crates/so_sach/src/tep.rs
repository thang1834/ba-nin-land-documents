//! Ghi file như các bản Python: qua file tạm cạnh file rồi thay (os.replace), sao lưu bằng shutil.copy2, mở sổ, giờ sửa.

use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use chrono::Local;

use crate::{Kq, Loi, khong_chac, loi_tep, ten};

/// `path.stat().st_mtime` (giây, số thực như Python).
#[allow(clippy::cast_precision_loss)]
pub fn gio_sua(p: &Path) -> Kq<f64> {
    let t = fs::metadata(p).and_then(|m| m.modified()).map_err(loi_tep(p))?;
    Ok(match t.duration_since(UNIX_EPOCH) {
        Ok(d) => d.as_secs() as f64 + 1e-9 * f64::from(d.subsec_nanos()),
        Err(e) => -(e.duration().as_secs_f64()),
    })
}

/// (st_mtime_ns, st_size): dấu để biết file vừa bị ghi lại.
pub fn dau(p: &Path) -> Kq<(i128, u64)> {
    let m = fs::metadata(p).map_err(loi_tep(p))?;
    Ok((cau_hinh::tep::gio_sua_ns(&m), m.len()))
}

/// `shutil.copy2`: chép cả giờ sửa.
pub fn chep(tu: &Path, den: &Path) -> Kq<()> {
    fs::copy(tu, den).map_err(loi_tep(tu))?;
    let gio = fs::metadata(tu).and_then(|m| m.modified()).map_err(loi_tep(tu))?;
    let f = fs::OpenOptions::new().write(true).open(den).map_err(loi_tep(den))?;
    f.set_modified(gio).map_err(loi_tep(den))
}

/// Bản sao lưu bảng rà soát trước khi ghi: `<thư mục>/<tên thư mục cha>_<tên>_<giờ đến micro giây>.xlsx`, rồi dọn như `config.don_sao_luu`.
pub fn sao_luu(path: &Path, thu_muc: &Path) -> Kq<()> {
    fs::create_dir_all(thu_muc).map_err(loi_tep(thu_muc))?;
    let cha = path.parent().map(ten).unwrap_or_default();
    let luc = Local::now().format("%Y%m%d_%H%M%S_%6f");
    chep(path, &thu_muc.join(format!("{cha}_{}_{luc}.xlsx", than(path))))?;
    cau_hinh::don_sao_luu(thu_muc, 30, ".xlsx", 14);
    Ok(())
}

/// `<thư mục file>/sao_luu/<tên>_<ngày>.xlsx` nếu hôm nay chưa có: bản trước lần ghi đầu tiên trong ngày.
pub fn sao_luu_dau_ngay(path: &Path) -> Kq<()> {
    let d = path.parent().unwrap_or(Path::new("")).join("sao_luu");
    let sl = d.join(format!("{}_{}.xlsx", than(path), Local::now().format("%Y%m%d")));
    if !sl.exists() {
        fs::create_dir_all(&d).map_err(loi_tep(&d))?;
        chep(path, &sl)?;
    }
    Ok(())
}

/// `path.stem`
pub fn than(p: &Path) -> String {
    cau_hinh::tep::than(&ten(p)).to_string()
}

/// File tạm `<tên>.<chuỗi ngẫu nhiên>.tmp` cạnh `path` như tempfile.mkstemp (chỉ chủ đọc ghi được trên Linux).
fn tao_tam(path: &Path) -> Kq<(PathBuf, fs::File)> {
    let cha = path.parent().unwrap_or(Path::new(""));
    let goc = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_nanos());
    for lan in 0..100u128 {
        let so = (goc ^ (u128::from(std::process::id()) << 64)).wrapping_add(lan * 7919);
        let tam = cha.join(format!("{}.{:x}.tmp", than(path), so & 0xffff_ffff_ffff));
        let mut mo = fs::OpenOptions::new();
        mo.write(true).create_new(true);
        #[cfg(unix)]
        std::os::unix::fs::OpenOptionsExt::mode(&mut mo, 0o600);
        match mo.open(&tam) {
            Ok(f) => return Ok((tam, f)),
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {}
            Err(e) => return Err(loi_tep(&tam)(e)),
        }
    }
    khong_chac("không tạo được file tạm")
}

/// Ghi byte vào file tạm cạnh `path` rồi thay `path` (os.replace). `truoc_khi_thay`: gọi sau khi ghi xong, ngay trước khi thay — lỗi thì
/// không đè `path`. File tạm luôn được dọn.
pub fn ghi_qua_tam(path: &Path, b: &[u8], truoc_khi_thay: impl FnOnce() -> Kq<()>) -> Kq<()> {
    let (tam, mut f) = tao_tam(path)?;
    let kq = (|| {
        std::io::Write::write_all(&mut f, b).map_err(loi_tep(&tam))?;
        drop(f);
        truoc_khi_thay()?;
        fs::rename(&tam, path).map_err(loi_tep(path))
    })();
    if kq.is_err() {
        let _ = fs::remove_file(&tam);
    }
    kq
}

/// Đọc file để mở sổ (FileNotFoundError… như Python).
pub fn doc(p: &Path) -> Kq<Vec<u8>> {
    fs::read(p).map_err(loi_tep(p))
}

/// Đuôi file openpyxl nhận khi mở bằng đường dẫn; khác → bản Python ném InvalidFileException.
pub fn kiem_duoi(p: &Path) -> Kq<()> {
    let duoi = p.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default();
    if ["xlsx", "xlsm", "xltx", "xltm"].contains(&duoi.as_str()) {
        Ok(())
    } else {
        khong_chac("đuôi file openpyxl không nhận")
    }
}

/// Cách mở sổ hỏng của openpyxl: (loại ngoại lệ, câu) khi cùng loại với bản Python; khác → None.
pub fn loi_mo(e: &Loi) -> Option<(&'static str, String)> {
    match e {
        Loi::Py(cau_hinh::Loi::Khac(t @ "BadZipFile", c)) if c == "File is not a zip file" => Some((t, c.clone())),
        Loi::Py(cau_hinh::Loi::Khac(t @ "KeyError", c)) => Some((t, c.clone())),
        _ => None,
    }
}

/// Mở sổ từ byte: không phải zip / thiếu [Content_Types].xml → lỗi như openpyxl (xem [`loi_mo`]); hỏng kiểu khác → KhongChac.
pub fn mo(b: Vec<u8>) -> Kq<xlsx::So<'static>> {
    cau_hinh::bang_tinh::mo_so(b).map_err(|e| {
        let e = Loi::Py(e);
        if loi_mo(&e).is_some() {
            e
        } else {
            Loi::KhongChac(format!("sổ không mở được: {e}"))
        }
    })
}
