//! Phiên MicroStation V8i ngầm qua COM — bản Rust của phần phiên trong `scripts/ban_do/doc_dgn.py` (`PhienMicroStation`, `xuat_dxf`,
//! `doc_com`, file PID, dọn MicroStation mồ côi, DXF tạm): khởi động một MicroStation riêng, mở .dgn chỉ đọc, ra key-in
//! `export dxf <tạm>` rồi đợi file DXF xong (hay quét từng phần tử qua COM — `--cach com`, mô-đun [`quet`]), tắt khi hết phiên. Đọc DXF ở crate `ban_do::dxf`. Câu nhật ký và câu lỗi như bản Python.
//!
//! Khác bản Python (chủ ý): máy đang có `ustation.exe` thì từ chối TRƯỚC khi gọi COM (V8i đơn thể hiện: gọi là bám vào MicroStation đó);
//! ustation của phiên buộc vào Job Windows nên chương trình này chết kiểu gì cũng tắt theo (bản Python cần file PID và lượt sau); canh giờ
//! cả lúc khởi động (hộp thoại bản quyền: [`HAN_KHOI_DONG`]) và lúc mở + xuất (`HAN_DXF`, bản Python chỉ đợi file sau khi key-in trả
//! về); xong khi DXF kết thúc bằng EOF và MicroStation đã nhả file (mở ghi độc quyền được), bản Python ngủ từng giây chờ cỡ file đứng yên.
//! File PID vẫn ghi như bản Python (`microstation_<pid ustation>.pid`, "<pid ustation>\t<pid tiến trình mở phiên>") để nút ⏹ Dừng và
//! `xuat_ban_do_ngam.py --dung` (`doc_dgn.close_recorded_microstation`) tắt được.
//!
//! `unsafe` chỉ ở hai mô-đun gọi Win32 / COM (`com`, `tien_trinh`), có chú thích từng chỗ; phần còn lại cấm (`unsafe_code = "deny"`).

use std::fs;
use std::path::Path;
use std::time::{Duration, SystemTime};

#[cfg(windows)]
mod com;
#[cfg(windows)]
mod phien;
#[cfg(windows)]
mod pid;
pub mod quet;
#[cfg(windows)]
mod tien_trinh;

#[cfg(windows)]
pub use phien::Phien;
pub use quet::ThoCom;

/// `doc_dgn.NOT_WINDOWS`
pub const KHONG_WINDOWS: &str = "Máy này không phải Windows — đọc .dgn cần máy Windows có MicroStation V8i";
/// `doc_dgn.MicroStationAlreadyOpen`
pub const DANG_MO: &str = "MicroStation đang mở trên máy này (cửa sổ của bạn hoặc một lượt đọc khác) — lưu, đóng MicroStation đang mở \
     (hoặc chờ lượt đọc kia xong) rồi đọc lại; không thấy cửa sổ MicroStation nào (bản ngầm còn sót sau khi máy treo hoặc tắt giao diện \
     giữa lúc đọc) thì bấm ⏹ Dừng ở trang Quản trị, mục Bộ bản đồ (khi còn hiện lượt đọc đang chạy) hoặc tắt ustation.exe trong Task Manager";
/// `xuat_dxf(cho_toi_da=1800)`
pub const GIAY_DXF: u64 = 1800;
/// Khởi động MicroStation quá từng này giây (hộp thoại bản quyền, treo) thì tắt ustation vừa sinh, báo lỗi. Bản Python đợi mãi.
pub const HAN_KHOI_DONG: Duration = Duration::from_secs(300);
/// `doc_dgn.LEFTOVER_DXF_SECONDS`: DXF tạm cũ hơn từng này giây là sót của lần bị Hủy
const GIAY_DXF_SOT: u64 = 3600;

/// Lỗi đọc .dgn qua MicroStation (`doc_dgn.MicroStationError`): câu như bản Python, trừ phần lỗi COM (chữ của Windows thay chữ pywin32).
#[derive(Debug, Clone)]
pub enum LoiMs {
    KhongWindows,
    DangMo,
    /// `Không khởi động được MicroStation (chưa cài hoặc chưa đăng ký COM): <lỗi>`
    KhoiDong(String),
    /// `MicroStation không mở được <file>: <lỗi>`
    KhongMo {
        file: String,
        loi: String,
    },
    /// `MicroStation không xuất xong DXF sau 1800 giây` (phiên đã tắt)
    HetGio,
    /// Lỗi COM khác giữa lúc xuất (bản Python để ngoại lệ pywin32 làm dừng cả lượt; bản này báo file đó lỗi rồi đọc tiếp)
    Com(String),
    /// Lỗi COM ở vòng ngoài lượt quét phần tử (`--cach com`; bản Python: ngoại lệ pywin32 dừng cả lượt)
    Quet(String),
}

impl std::fmt::Display for LoiMs {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            LoiMs::KhongWindows => f.write_str(KHONG_WINDOWS),
            LoiMs::DangMo => f.write_str(DANG_MO),
            LoiMs::KhoiDong(e) => write!(f, "Không khởi động được MicroStation (chưa cài hoặc chưa đăng ký COM): {e}"),
            LoiMs::KhongMo { file, loi } => write!(f, "MicroStation không mở được {file}: {loi}"),
            LoiMs::HetGio => write!(f, "MicroStation không xuất xong DXF sau {GIAY_DXF} giây"),
            LoiMs::Com(e) => write!(f, "MicroStation lỗi khi xuất DXF: {e}"),
            LoiMs::Quet(e) => write!(f, "MicroStation lỗi khi quét phần tử: {e}"),
        }
    }
}

impl std::error::Error for LoiMs {}

/// `doc_dgn.can_read`: máy này đọc .dgn được không (Windows; MicroStation có cài hay không thì lúc khởi động mới biết).
pub fn co_the_doc() -> Result<(), &'static str> {
    if cfg!(windows) { Ok(()) } else { Err(KHONG_WINDOWS) }
}

/// Máy không phải Windows: không có phiên.
#[cfg(not(windows))]
pub enum Phien {}

#[cfg(not(windows))]
impl Phien {
    pub fn mo(_pid_dir: Option<&Path>, _log: &mut dyn FnMut(&str)) -> Result<Phien, LoiMs> {
        Err(LoiMs::KhongWindows)
    }

    pub fn xuat_dxf(&mut self, _dgn: &Path, _ten: &str, _log: &mut dyn FnMut(&str)) -> Result<std::path::PathBuf, LoiMs> {
        match *self {}
    }

    pub fn quet(&mut self, _dgn: &Path, _ten: &str, _log: &mut dyn FnMut(&str)) -> Result<ThoCom, LoiMs> {
        match *self {}
    }

    pub fn hong(&self) -> bool {
        match *self {}
    }

    pub fn pid(&self) -> u32 {
        match *self {}
    }

    pub fn dong(self) {}
}

/// `doc_dgn.temp_dxf_name`: tên DXF tạm CHỈ ASCII (`re.sub(r'[^A-Za-z0-9_-]+', '_', stem).strip('_') or 'dgn'`): tên .dgn có dấu qua key-in
/// MicroStation bị đổi nên chờ mãi không thấy file.
pub fn ten_dxf_tam(dgn: &Path, pid: u32) -> String {
    let goc = dgn.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let mut ten = String::new();
    let mut trong_cum = false;
    for c in goc.chars() {
        if c.is_ascii_alphanumeric() || c == '-' || c == '_' {
            ten.push(c);
            trong_cum = false;
        } else if !trong_cum {
            ten.push('_');
            trong_cum = true;
        }
    }
    let ten = ten.trim_matches('_');
    format!("gtdd_{}_{pid}.dxf", if ten.is_empty() { "dgn" } else { ten })
}

/// `doc_dgn._delete_temp_dxf`: file chính và file model phụ MicroStation ghi kèm (`<tên>_<model>.dxf`) — bản sao nội dung tờ không nằm lại
/// %TEMP%.
pub fn xoa_dxf_tam(tmp: &Path) {
    let _ = fs::remove_file(tmp);
    let (Some(cha), Some(than)) = (tmp.parent(), tmp.file_stem().map(|s| s.to_string_lossy().to_lowercase())) else {
        return;
    };
    let dau = format!("{than}_");
    for p in fs::read_dir(cha).into_iter().flatten().flatten().map(|e| e.path()) {
        let ten = p.file_name().map(|s| s.to_string_lossy().to_lowercase()).unwrap_or_default();
        if ten.starts_with(&dau) && ten.ends_with(".dxf") {
            let _ = fs::remove_file(&p);
        }
    }
}

/// `doc_dgn._clean_leftover_dxf`: DXF tạm `gtdd_*.dxf` cũ hơn một giờ (sót của lần bị Hủy / --dung).
pub fn don_dxf_sot(thu_muc: &Path) {
    let han = SystemTime::now().checked_sub(Duration::from_secs(GIAY_DXF_SOT));
    for e in fs::read_dir(thu_muc).into_iter().flatten().flatten() {
        let ten = e.file_name().to_string_lossy().to_lowercase();
        if !(ten.starts_with("gtdd_") && ten.ends_with(".dxf")) {
            continue;
        }
        if let (Some(han), Ok(gio)) = (han, e.metadata().and_then(|m| m.modified()))
            && gio < han
        {
            let _ = fs::remove_file(e.path());
        }
    }
}

/// DXF đã xuất xong: kết thúc bằng `EOF` và không ai còn giữ file (mở ghi độc quyền được).
pub fn dxf_xong(p: &Path) -> bool {
    use std::io::{Read, Seek, SeekFrom};
    let mut mo = fs::OpenOptions::new();
    mo.read(true).write(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        mo.share_mode(0);
    }
    let Ok(mut f) = mo.open(p) else {
        return false;
    };
    let mut duoi = Vec::new();
    f.seek(SeekFrom::End(-16)).is_ok() && f.read_to_end(&mut duoi).is_ok() && duoi.trim_ascii_end().ends_with(b"EOF")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ten_dxf_chi_ascii_nhu_python() {
        let t = |s: &str| ten_dxf_tam(Path::new(s), 7);
        assert_eq!(t("dc117 (đông ).dgn"), "gtdd_dc117_ng_7.dxf");
        assert_eq!(t("a_ b.dgn"), "gtdd_a__b_7.dxf");
        assert_eq!(t("DC-81.dgn"), "gtdd_DC-81_7.dxf");
        assert_eq!(t("đ.dgn"), "gtdd_dgn_7.dxf");
        assert_eq!(t("__x__.dgn"), "gtdd_x_7.dxf");
    }

    #[test]
    fn dxf_chi_xong_khi_co_eof_va_khong_ai_giu() -> std::io::Result<()> {
        let p = std::env::temp_dir().join(format!("thums_eof_{}.dxf", std::process::id()));
        assert!(!dxf_xong(&p));
        fs::write(&p, "  0\r\nSECTION\r\n 2\r\nENTITIES\r\n")?;
        assert!(!dxf_xong(&p));
        fs::write(&p, "  0\r\nSECTION\r\n  0\r\nEOF\r\n")?;
        let giu = fs::File::open(&p)?;
        assert_eq!(dxf_xong(&p), !cfg!(windows));
        drop(giu);
        assert!(dxf_xong(&p));
        fs::remove_file(&p)
    }

    #[test]
    fn xoa_dxf_tam_ca_file_model_phu() -> std::io::Result<()> {
        let d = std::env::temp_dir().join(format!("thums_xoa_{}", std::process::id()));
        fs::create_dir_all(&d)?;
        let tmp = d.join("gtdd_dc1_5.dxf");
        for t in ["gtdd_dc1_5.dxf", "gtdd_dc1_5_Default.dxf", "gtdd_dc1_55.dxf", "khac.dxf"] {
            fs::write(d.join(t), "x")?;
        }
        xoa_dxf_tam(&tmp);
        let mut con: Vec<String> = fs::read_dir(&d)?
            .flatten()
            .map(|e| e.file_name().to_string_lossy().into_owned())
            .collect();
        con.sort();
        assert_eq!(con, ["gtdd_dc1_55.dxf", "khac.dxf"]);
        fs::remove_dir_all(&d)
    }

    #[test]
    fn cau_loi_nhu_python() {
        assert!(
            LoiMs::DangMo
                .to_string()
                .starts_with("MicroStation đang mở trên máy này (cửa sổ của bạn hoặc một lượt đọc khác) — lưu,")
        );
        assert_eq!(LoiMs::HetGio.to_string(), "MicroStation không xuất xong DXF sau 1800 giây");
        let e = LoiMs::KhongMo {
            file: "a.dgn".into(),
            loi: "x".into(),
        };
        assert_eq!(e.to_string(), "MicroStation không mở được a.dgn: x");
    }
}
