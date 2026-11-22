//! Thử nghiệm đọc .dgn qua MicroStation bằng Rust (docs/ke-hoach-rust.md, thử nghiệm (d)). Không in nội dung nhãn, chỉ in số.
//!
//!   thu-dgn ms <thư mục ra> <file.dgn>…      MicroStation: export DXF, quét COM hai cách, đo giây (chỉ khi máy chưa mở MicroStation)
//!   thu-dgn het-gio <file.dgn> <mili giây>   quét COM mà canh giờ cố tình ngắn: phải báo lỗi và không để sót ustation.exe
//!   thu-dgn treo <file.dgn>                  mở phiên rồi ngủ: để bên ngoài giết tiến trình này, kiểm ustation.exe tự tắt theo
//!   thu-dgn dxf <that|python> <file.dxf> <ra.json>
//!   thu-dgn hinh-hoc <vào.json> <ra.json>    [[[x,y],…],…] → {"da_giac", "thong_ke"}
//!   thu-dgn nhan <vào.json> <ra.json>        [Chu] → [Chu] đã giải mã
//!   thu-dgn toa-do <vào.json> <ra.json>      [[x,y],…] → [[kinh,vĩ],…] (kinh tuyến trục 107)

#[cfg(windows)]
mod com;
mod dxf;
mod hinh_hoc;
#[cfg(windows)]
mod microstation;
mod nhan;
mod tho;
#[cfg(windows)]
mod tien_trinh;
mod toa_do;

use std::error::Error;
use std::fs;
use std::path::Path;
use std::time::Instant;

use serde::{Serialize, de::DeserializeOwned};

type Kq = Result<(), Box<dyn Error>>;

fn main() -> Kq {
    let ts: Vec<String> = std::env::args().skip(1).collect();
    let ts: Vec<&str> = ts.iter().map(String::as_str).collect();
    match ts[..] {
        ["dxf", cach, vao, ra] => {
            let lat = if cach == "python" {
                dxf::Lat::NhuPython
            } else {
                dxf::Lat::That
            };
            let byte = fs::read(vao)?;
            let t = Instant::now();
            let tho = dxf::doc(&byte, lat)?;
            bao(
                "đọc DXF",
                t,
                &format!("{} đoạn, {} nhãn", tho.doan.len(), tho.texts.len()),
            );
            ghi(ra, &tho)
        }
        ["hinh-hoc", vao, ra] => {
            let doan: Vec<Vec<tho::Diem>> = doc(vao)?;
            let t = Instant::now();
            let (da_giac, tk) = hinh_hoc::dung_da_giac(&doan);
            bao("dựng đa giác", t, &format!("{} đa giác", da_giac.len()));
            ghi(
                ra,
                &serde_json::json!({ "da_giac": da_giac, "thong_ke": tk }),
            )
        }
        ["nhan", vao, ra] => {
            let texts: Vec<tho::Chu> = doc(vao)?;
            let t = Instant::now();
            let kq = nhan::giai_ma_texts(&texts);
            bao("giải mã nhãn", t, &format!("{} nhãn", kq.len()));
            ghi(ra, &kq)
        }
        ["toa-do", vao, ra] => {
            let ds: Vec<tho::Diem> = doc(vao)?;
            let t = Instant::now();
            let kq = toa_do::vn2000_sang_wgs84(&ds, 107.0)?;
            bao("đổi tọa độ", t, &format!("{} điểm", kq.len()));
            ghi(ra, &kq)
        }
        #[cfg(windows)]
        ["ms", ra, ref files @ ..] if !files.is_empty() => ms::doc_het(Path::new(ra), files),
        #[cfg(windows)]
        ["het-gio", file, ms] => ms::het_gio(Path::new(file), ms.parse()?),
        #[cfg(windows)]
        ["treo", file] => ms::treo(Path::new(file)),
        _ => Err("tham số sai, xem đầu src/main.rs".into()),
    }
}

fn bao(viec: &str, t: Instant, them: &str) {
    println!("{viec}: {:.4} giây, {them}", t.elapsed().as_secs_f64());
}

fn doc<T: DeserializeOwned>(p: &str) -> Result<T, Box<dyn Error>> {
    Ok(serde_json::from_slice(&fs::read(p)?)?)
}

fn ghi<T: Serialize>(p: impl AsRef<Path>, v: &T) -> Kq {
    Ok(fs::write(p, serde_json::to_vec(v)?)?)
}

#[cfg(windows)]
mod ms {
    use super::{Kq, bao, dxf, ghi};
    use crate::com::so_luot;
    use crate::microstation::{LoiMs, Phien, ten_dxf_tam};
    use std::fs;
    use std::path::Path;
    use std::time::{Duration, Instant};

    const HAN: Duration = Duration::from_secs(120);

    pub fn doc_het(ra: &Path, files: &[&str]) -> Kq {
        fs::create_dir_all(ra)?;
        let t = Instant::now();
        let mut p = Phien::mo()?;
        bao(
            "khởi động",
            t,
            &format!("pid {}, bản {}", p.tt.pid, p.phien_ban()?),
        );
        for f in files {
            // lỗi một file không được bỏ rơi phiên: in rồi sang file sau, hết giờ / mất kết nối thì dừng
            if let Err(e) = mot_file(&mut p, Path::new(f), ra) {
                println!("{f}: ✗ {e}");
                break;
            }
        }
        let t = Instant::now();
        let tu_thoat = p.dong();
        bao("đóng", t, &format!("tự thoát: {tu_thoat}"));
        Ok(())
    }

    fn mot_file(p: &mut Phien, f: &Path, ra: &Path) -> Kq {
        let ten = f.file_stem().unwrap_or_default().to_string_lossy();
        let t = Instant::now();
        p.co_han(HAN, |p| p.mo_file(f))?;
        bao(&format!("{ten} mở"), t, "");
        let tam = ten_dxf_tam(f);
        let t = Instant::now();
        let kq = p.co_han(HAN, |p| p.xuat_dxf(&tam, HAN));
        bao(
            &format!("{ten} xuất DXF"),
            t,
            &format!("SendKeyin trả về sau {:?}", kq.as_ref().ok()),
        );
        let byte = kq.and_then(|_| Ok(fs::read(&tam)?));
        let _ = fs::remove_file(&tam);
        let t = Instant::now();
        let tho = dxf::doc(&byte?, dxf::Lat::NhuPython)?;
        bao(
            &format!("{ten} đọc DXF"),
            t,
            &format!("{} đoạn, {} nhãn", tho.doan.len(), tho.texts.len()),
        );
        ghi(ra.join(format!("{ten}.dxf.json")), &tho)?;
        for (cach, lo) in [("com", false), ("com-lo", true)] {
            let (t, n) = (Instant::now(), so_luot());
            let (tho, loi) = p.co_han(HAN, |p| p.quet(lo))?;
            let luot = so_luot() - n;
            bao(
                &format!("{ten} {cach}"),
                t,
                &format!(
                    "{} đoạn, {} nhãn, {loi} lỗi, {luot} lượt COM",
                    tho.doan.len(),
                    tho.texts.len()
                ),
            );
            ghi(ra.join(format!("{ten}.{cach}.json")), &tho)?;
        }
        Ok(())
    }

    pub fn het_gio(f: &Path, mili: u64) -> Kq {
        let mut p = Phien::mo()?;
        p.co_han(HAN, |p| p.mo_file(f))?;
        let t = Instant::now();
        let kq = p.co_han(Duration::from_millis(mili), |p| p.quet(true));
        bao(
            "quét có canh giờ ngắn",
            t,
            &match &kq {
                Ok(_) => "KHÔNG bị cắt".to_string(),
                Err(e) => e.to_string(),
            },
        );
        let t = Instant::now();
        bao("đóng", t, &format!("đã thoát: {}", p.dong()));
        match kq {
            Err(LoiMs::HetGio(_)) => Ok(()),
            _ => Err("không hết giờ như mong đợi".into()),
        }
    }

    pub fn treo(f: &Path) -> Kq {
        let mut p = Phien::mo()?;
        p.co_han(HAN, |p| p.mo_file(f))?;
        println!("pid ustation {}", p.tt.pid);
        std::thread::sleep(Duration::from_secs(120));
        Ok(())
    }
}
