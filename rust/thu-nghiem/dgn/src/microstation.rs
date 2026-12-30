//! Phiên MicroStation V8i ngầm và hai cách đọc như scripts/ban_do/doc_dgn.py: `xuat_dxf` (key-in export dxf) và `quet` (từng phần tử).

use std::fs::{self, OpenOptions};
use std::io::{Read, Seek, SeekFrom};
use std::os::windows::fs::OpenOptionsExt;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use windows::Win32::Storage::FileSystem::GetShortPathNameW;
use windows::Win32::System::Variant::VARIANT;
use windows::core::{BSTR, HSTRING};

use crate::com::{DoiTuong, LoiCom, PhongCom};
use crate::tho::{Chu, Doan, Tho};
use crate::tien_trinh::{CanhGio, TienTrinh, pid_theo_ten};

const EXE: &str = "ustation.exe";
/// Loại phần tử DGN (MsdElementType) đọc được, như doc_dgn.py.
const CELL: i32 = 2;
const LINE: i32 = 3;
const LINESTRING: i32 = 4;
const SHAPE: i32 = 6;
const TEXTNODE: i32 = 7;
const COMPLEXSTRING: i32 = 12;
const COMPLEXSHAPE: i32 = 14;
const ARC: i32 = 16;
const TEXT: i32 = 17;

#[derive(Debug, thiserror::Error)]
pub enum LoiMs {
    #[error(
        "MicroStation đang mở trên máy này (cửa sổ của người dùng hoặc một lượt đọc khác) — không đụng vào"
    )]
    DangMo,
    #[error("MicroStation không mở được {file}: {loi}")]
    KhongMo { file: String, loi: LoiCom },
    #[error("hết {0:?} mà chưa xong, đã tắt MicroStation của phiên này")]
    HetGio(Duration),
    #[error("MicroStation không xuất xong DXF sau {0:?}")]
    DxfHetGio(Duration),
    #[error(transparent)]
    Com(#[from] LoiCom),
    #[error(transparent)]
    Win(#[from] windows::core::Error),
    #[error(transparent)]
    Io(#[from] std::io::Error),
}

/// V8i không nhận đường dẫn có ký tự ngoài ANSI hay tương đối → tuyệt đối + tên ngắn 8.3.
pub fn duong_dan_ansi(p: &Path) -> std::io::Result<String> {
    let s = std::path::absolute(p)?.to_string_lossy().into_owned();
    if s.is_ascii() {
        return Ok(s);
    }
    let mut dem = vec![0u16; 1024];
    let n = unsafe { GetShortPathNameW(&HSTRING::from(&s), Some(&mut dem)) } as usize;
    if n == 0 || n > dem.len() {
        return Err(std::io::Error::last_os_error());
    }
    Ok(String::from_utf16_lossy(&dem[..n]))
}

pub struct Phien {
    app: DoiTuong,
    file: Option<DoiTuong>,
    pub tt: TienTrinh,
    _phong: PhongCom, // bỏ sau cùng
}

impl Phien {
    /// Một MicroStation ngầm riêng. Máy đã có ustation.exe thì từ chối TRƯỚC khi gọi COM (V8i đơn thể hiện: gọi là bám vào nó).
    pub fn mo() -> Result<Self, LoiMs> {
        let truoc = pid_theo_ten(EXE)?;
        if !truoc.is_empty() {
            return Err(LoiMs::DangMo);
        }
        let phong = PhongCom::mo()?;
        let app = DoiTuong::tao("MicroStationDGN.Application", "Application", true)?;
        // Người dùng mở MicroStation đúng lúc ở giữa: hai PID mới → không biết cái nào của mình, coi như đang mở
        let moi: Vec<u32> = pid_theo_ten(EXE)?.difference(&truoc).copied().collect();
        let [pid] = moi[..] else {
            return Err(LoiMs::DangMo);
        };
        let tt = TienTrinh::giu(pid)?;
        let p = Self {
            app,
            file: None,
            tt,
            _phong: phong,
        };
        p.app.dat("Visible", VARIANT::from(false))?;
        Ok(p)
    }

    pub fn phien_ban(&self) -> Result<String, LoiMs> {
        Ok(self.app.lay("Version")?.chu()?)
    }

    /// Chạy `f` có canh giờ: quá `han` thì tắt ustation của phiên, lượt COM đang kẹt trả lỗi, báo `HetGio`.
    pub fn co_han<R>(
        &mut self,
        han: Duration,
        f: impl FnOnce(&mut Self) -> Result<R, LoiMs>,
    ) -> Result<R, LoiMs> {
        let canh: CanhGio = self.tt.canh(han);
        let kq = f(self);
        if canh.thoi() {
            self.file = None;
            return Err(LoiMs::HetGio(han));
        }
        kq
    }

    pub fn mo_file(&mut self, p: &Path) -> Result<(), LoiMs> {
        self.dong_file();
        let d = self
            .app
            .goi(
                "OpenDesignFile",
                vec![
                    VARIANT::from(BSTR::from(duong_dan_ansi(p)?)),
                    VARIANT::from(true),
                ],
            )
            .and_then(|v| v.doi_tuong("DesignFile"))
            .map_err(|loi| LoiMs::KhongMo {
                file: p.display().to_string(),
                loi,
            })?;
        self.file = Some(d);
        Ok(())
    }

    fn dong_file(&mut self) {
        if let Some(f) = self.file.take() {
            let _ = f.goi("Close", vec![]);
        }
    }

    /// File đang mở → DXF tại `ra` (đường dẫn ASCII). Xong khi file kết thúc bằng EOF và MicroStation đã nhả (mở ghi độc quyền được).
    pub fn xuat_dxf(&mut self, ra: &Path, han: Duration) -> Result<Duration, LoiMs> {
        let _ = fs::remove_file(ra);
        let t0 = Instant::now();
        let hang = self.app.con("CadInputQueue", "CadInputQueue")?;
        let lenh = format!("export dxf {}", ra.display());
        hang.goi("SendKeyin", vec![VARIANT::from(BSTR::from(lenh))])?;
        let tra_ve = t0.elapsed();
        while t0.elapsed() < han {
            if dxf_xong(ra) {
                return Ok(tra_ve);
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        Err(LoiMs::DxfHetGio(han))
    }

    /// Quét phần tử qua COM. `lo`: lấy cả lô phần tử bằng BuildArrayFromContents và hỏi `Type` một lần; ngược lại hỏi như
    /// doc_dgn.read_com (MoveNext, Current, rồi lần lượt IsXxxElement).
    pub fn quet(&mut self, lo: bool) -> Result<(Tho, usize), LoiMs> {
        let file = self.file.clone().ok_or(LoiMs::DangMo)?;
        let model = file.con("DefaultModelReference", "ModelReference")?;
        let dk = self
            .app
            .goi(
                "CreateObjectInMicroStation",
                vec![VARIANT::from(BSTR::from(
                    "MicroStationDGN.ElementScanCriteria",
                ))],
            )?
            .doi_tuong("ElementScanCriteria")?;
        dk.goi("ExcludeAllTypes", vec![])?;
        for t in [
            CELL,
            LINE,
            LINESTRING,
            SHAPE,
            TEXTNODE,
            COMPLEXSTRING,
            COMPLEXSHAPE,
            TEXT,
        ] {
            dk.goi("IncludeType", vec![VARIANT::from(t)])?;
        }
        let ds = model
            .goi("Scan", vec![dk.lam_tham_so()])?
            .doi_tuong("ElementEnumerator")?;
        let mut q = Quet {
            lo,
            tho: Tho::default(),
            loi: 0,
            loi_dau: None,
        };
        q.ca_tap(&ds, 0)?;
        if let Some(e) = q.loi_dau {
            eprintln!("  ! phần tử lỗi đầu tiên: {e}");
        }
        Ok((q.tho, q.loi))
    }

    /// Quit, chờ tối đa 20 giây rồi tắt hẳn. Trả về true nếu tự thoát.
    pub fn dong(mut self) -> bool {
        self.dong_file();
        let _ = self.app.goi("Quit", vec![]);
        self.tt.cho_thoat(Duration::from_secs(20))
        // Drop của TienTrinh đóng Job: chưa thoát thì Windows tắt
    }
}

fn dxf_xong(p: &Path) -> bool {
    let Ok(mut f) = OpenOptions::new()
        .read(true)
        .write(true)
        .share_mode(0)
        .open(p)
    else {
        return false;
    };
    let mut duoi = Vec::new();
    f.seek(SeekFrom::End(-16)).is_ok()
        && f.read_to_end(&mut duoi).is_ok()
        && duoi.trim_ascii_end().ends_with(b"EOF")
}

struct Quet {
    lo: bool,
    tho: Tho,
    loi: usize,
    loi_dau: Option<LoiCom>,
}

impl Quet {
    fn ca_tap(&mut self, ds: &DoiTuong, sau: u32) -> Result<(), LoiCom> {
        if self.lo {
            for el in ds
                .goi("BuildArrayFromContents", vec![])?
                .cac_doi_tuong("Element")?
            {
                self.xet(&el, sau)?;
            }
            return Ok(());
        }
        while ds.goi("MoveNext", vec![])?.dung_sai()? {
            let el = ds.con("Current", "Element")?;
            self.xet(&el, sau)?;
        }
        Ok(())
    }

    /// Phần tử hỏng ("Bad element") → đếm, bỏ qua; mất kết nối thì dừng cả lượt.
    fn xet(&mut self, el: &DoiTuong, sau: u32) -> Result<(), LoiCom> {
        match self.mot(el, sau) {
            Err(e @ (LoiCom::MatKetNoi(_) | LoiCom::Ban(_))) => Err(e),
            Err(e) => {
                self.loi += 1;
                self.loi_dau.get_or_insert(e);
                Ok(())
            }
            Ok(()) => Ok(()),
        }
    }

    fn loai(&self, el: &DoiTuong) -> Result<i32, LoiCom> {
        if self.lo {
            return el.lay("Type")?.so_nguyen();
        }
        for (ten, t) in [
            ("IsCellElement", CELL),
            ("IsTextElement", TEXT),
            ("IsTextNodeElement", TEXTNODE),
            ("IsLineElement", LINE),
            ("IsShapeElement", SHAPE),
            ("IsComplexShapeElement", COMPLEXSHAPE),
            ("IsComplexStringElement", COMPLEXSTRING),
        ] {
            if el.lay(ten)?.dung_sai()? {
                return Ok(t);
            }
        }
        Ok(0)
    }

    fn mot(&mut self, el: &DoiTuong, sau: u32) -> Result<(), LoiCom> {
        let level = match el.con("Level", "Level").and_then(|l| l.lay("Name")?.chu()) {
            Err(e @ LoiCom::MatKetNoi(_)) => return Err(e),
            kq => kq.unwrap_or_default(),
        };
        let doan = |kind: &str, pts| Doan {
            level: level.clone(),
            kind: kind.into(),
            pts,
        };
        match self.loai(el)? {
            CELL if sau < 3 => {
                let c = ep(el, "AsCellElement", "CellElement")?;
                let con = c
                    .goi("GetSubElements", vec![])?
                    .doi_tuong("ElementEnumerator")?;
                return self.ca_tap(&con, sau + 1);
            }
            TEXT => {
                let t = ep(el, "AsTextElement", "TextElement")?;
                let lines = vec![t.lay("Text")?.chu()?];
                let [x, y] = t.lay("Origin")?.diem()?;
                self.tho.texts.push(Chu { level, lines, x, y });
            }
            TEXTNODE => {
                let t = ep(el, "AsTextNodeElement", "TextNodeElement")?;
                let n = t.lay("TextLinesCount")?.so_nguyen()?;
                let lines = (1..=n)
                    .map(|i| t.goi("TextLine", vec![VARIANT::from(i)])?.chu())
                    .collect::<Result<_, _>>()?;
                let [x, y] = t.lay("Origin")?.diem()?;
                self.tho.texts.push(Chu { level, lines, x, y });
            }
            LINE | LINESTRING => self.tho.doan.push(doan(
                "line",
                dinh(&ep(el, "AsLineElement", "LineElement")?)?,
            )),
            SHAPE => self.tho.doan.push(doan(
                "shape",
                dinh(&ep(el, "AsShapeElement", "ShapeElement")?)?,
            )),
            COMPLEXSHAPE => {
                let c = ep(el, "AsComplexShapeElement", "ComplexShapeElement")?;
                let pts = self.phuc_hop(&c)?;
                self.tho.doan.push(doan("shape", pts));
            }
            COMPLEXSTRING => {
                let c = ep(el, "AsComplexStringElement", "ComplexStringElement")?;
                let pts = self.phuc_hop(&c)?;
                self.tho.doan.push(doan("line", pts));
            }
            _ => {}
        }
        Ok(())
    }

    fn phuc_hop(&self, c: &DoiTuong) -> Result<Vec<[f64; 2]>, LoiCom> {
        let ds = c
            .goi("GetSubElements", vec![])?
            .doi_tuong("ElementEnumerator")?;
        let mut pts = Vec::new();
        while ds.goi("MoveNext", vec![])?.dung_sai()? {
            let s = ds.con("Current", "Element")?;
            let t = s.lay("Type")?.so_nguyen()?;
            if t == LINE || t == LINESTRING {
                pts.extend(dinh(&ep(&s, "AsLineElement", "LineElement")?)?);
            } else if t == ARC {
                let a = ep(&s, "AsArcElement", "ArcElement")?;
                pts.push(a.lay("StartPoint")?.diem()?);
                pts.push(a.lay("EndPoint")?.diem()?);
            }
        }
        Ok(pts)
    }
}

fn ep(el: &DoiTuong, ten: &'static str, loai: &'static str) -> Result<DoiTuong, LoiCom> {
    el.lay(ten)?.doi_tuong(loai)
}

fn dinh(el: &DoiTuong) -> Result<Vec<[f64; 2]>, LoiCom> {
    el.goi("GetVertices", vec![])?.cac_diem()
}

/// DXF tạm chỉ ASCII (doc_dgn.temp_dxf_name).
pub fn ten_dxf_tam(p: &Path) -> PathBuf {
    let goc = p
        .file_stem()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_default();
    let mut ten = String::new();
    for c in goc.chars() {
        if c.is_ascii_alphanumeric() || c == '-' || c == '_' {
            ten.push(c);
        } else if !ten.ends_with('_') {
            ten.push('_');
        }
    }
    let ten = ten.trim_matches('_');
    let ten = if ten.is_empty() { "dgn" } else { ten };
    std::env::temp_dir().join(format!("thudgn_{ten}_{}.dxf", std::process::id()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ten_dxf_chi_ascii() {
        let t = ten_dxf_tam(Path::new("dc117 (đông ).dgn"));
        let t = t
            .file_name()
            .map(|s| s.to_string_lossy().into_owned())
            .unwrap_or_default();
        assert!(t.starts_with("thudgn_dc117_ng_"), "{t}");
        assert!(t.is_ascii());
    }

    #[test]
    fn duong_dan_co_dau_thanh_ten_ngan() -> std::io::Result<()> {
        let d = std::env::temp_dir().join(format!("thử đọc {}", std::process::id()));
        fs::create_dir_all(&d)?;
        let s = duong_dan_ansi(&d)?;
        fs::remove_dir(&d)?;
        assert!(s.is_ascii(), "{s}");
        Ok(())
    }

    #[test]
    fn dxf_chi_xong_khi_co_eof_va_khong_ai_giu() -> std::io::Result<()> {
        let p = std::env::temp_dir().join(format!("thudgn_eof_{}.dxf", std::process::id()));
        assert!(!dxf_xong(&p));
        fs::write(&p, "  0\r\nSECTION\r\n 2\r\nENTITIES\r\n")?;
        assert!(!dxf_xong(&p));
        fs::write(&p, "  0\r\nSECTION\r\n  0\r\nEOF\r\n")?;
        let giu = fs::File::open(&p)?;
        assert!(!dxf_xong(&p));
        drop(giu);
        assert!(dxf_xong(&p));
        fs::remove_file(&p)
    }
}
