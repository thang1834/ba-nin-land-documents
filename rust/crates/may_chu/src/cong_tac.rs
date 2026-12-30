//! Công tắc từng tuyến: bản Rust trả lời, hay về Python, hay chạy kèm để so. Đọc từ file (BANIN_CUA_TUYEN) mỗi khi file đổi, không phải
//! khởi động lại; biến BANIN_CUA_TAT thêm dòng cố định (phân cách dấu phẩy hoặc xuống dòng).
//!
//! Mỗi dòng `[chế độ] <tuyến>`: chế độ `python` (mặc định), `so`, `rust`; tuyến như bảng `tuyen::BANG` (`GET /api/v1/dia-ban/{id}/viec`) hay
//! `tuyen_ghi::BANG` (`PATCH /api/v1/thon/{id}`), `*` = mọi tuyến đọc (GET), `ghi *` = mọi tuyến ghi. Dòng nêu đích danh thắng dòng `*` /
//! `ghi *`; cùng loại thì dòng sau thắng. `#` mở đầu chú thích.
//! Tuyến đọc: không đặt file thì chạy bản Rust. Tuyến ghi: chỉ chạy bản Rust khi có dòng `rust <tuyến>` hay `rust ghi *`; chế độ `so` của
//! tuyến ghi là Python (không chạy một lệnh ghi hai lần). Đặt file mà không đọc được (thiếu, sai mã): MỌI tuyến về Python.

use std::path::PathBuf;
use std::sync::{Mutex, PoisonError};
use std::time::{Duration, Instant, SystemTime};

use crate::ghi;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CheDo {
    Python,
    /// Python trả lời, bản Rust chạy kèm (không ghi gì) rồi so.
    So,
    Rust,
}

const NHIP_XEM: Duration = Duration::from_secs(1);

pub struct CongTac {
    tep: Option<PathBuf>,
    co_dinh: String,
    ten: Vec<&'static str>,
    nho: Mutex<Nho>,
}

struct Nho {
    xem_luc: Option<Instant>,
    dau: Option<(SystemTime, u64)>,
    che_do: Vec<CheDo>,
}

impl CongTac {
    pub fn moi(tep: Option<PathBuf>, co_dinh: String, ten: Vec<&'static str>) -> Self {
        let che_do = tinh(&co_dinh, &ten);
        Self {
            tep,
            co_dinh,
            ten,
            nho: Mutex::new(Nho {
                xem_luc: None,
                dau: None,
                che_do,
            }),
        }
    }

    /// Chế độ của tuyến thứ `i` (thứ tự như `ten`).
    pub fn che_do(&self, i: usize) -> CheDo {
        let mut nho = self.nho.lock().unwrap_or_else(PoisonError::into_inner);
        if let Some(tep) = &self.tep
            && nho.xem_luc.is_none_or(|l| l.elapsed() >= NHIP_XEM)
        {
            let lan_dau = nho.xem_luc.is_none();
            nho.xem_luc = Some(Instant::now());
            let dau = std::fs::metadata(tep).and_then(|m| Ok((m.modified()?, m.len()))).ok();
            if lan_dau || dau != nho.dau {
                nho.dau = dau;
                nho.che_do = match std::fs::read_to_string(tep) {
                    Ok(chu) => tinh(&format!("{}\n{}", self.co_dinh, chu.trim_start_matches('\u{feff}')), &self.ten),
                    Err(e) => {
                        ghi!("công tắc: không đọc được file ({}) — mọi tuyến về Python", e.kind());
                        vec![CheDo::Python; self.ten.len()]
                    }
                };
                let dem = |c| nho.che_do.iter().filter(|x| **x == c).count();
                ghi!(
                    "công tắc: {} tuyến Rust, {} chạy kèm để so, {} về Python",
                    dem(CheDo::Rust),
                    dem(CheDo::So),
                    dem(CheDo::Python)
                );
            }
        }
        nho.che_do.get(i).copied().unwrap_or(CheDo::Python)
    }
}

/// Tuyến ghi: mọi phương thức trừ GET, và GET có ghi của bảng tuyến ghi (lượt chờ lệnh tripod) / bảng tuyến tệp (tải có nhật ký).
fn la_ghi(ten: &str) -> bool {
    !ten.starts_with("GET ") || crate::tuyen_ghi::la_get_ghi(ten) || crate::tep::la_ghi(ten)
}

fn tinh(chu: &str, ten: &[&str]) -> Vec<CheDo> {
    let (mut chung, mut chung_ghi) = (CheDo::Rust, CheDo::Python);
    let mut rieng = vec![None; ten.len()];
    // bỏ chú thích `#` của cả dòng TRƯỚC khi tách dấu phẩy — chú thích có dấu phẩy (như dòng đầu của tệp mặc định) không thành "tuyến"
    let cac = chu.lines().flat_map(|d| d.split('#').next().unwrap_or_default().split(','));
    for dong in cac {
        let dong = dong.split_whitespace().collect::<Vec<_>>();
        let (che_do, tuyen) = match dong.as_slice() {
            [] => continue,
            ["python", t @ ..] => (CheDo::Python, t.join(" ")),
            ["so", t @ ..] => (CheDo::So, t.join(" ")),
            ["rust", t @ ..] => (CheDo::Rust, t.join(" ")),
            t => (CheDo::Python, t.join(" ")),
        };
        if tuyen == "*" {
            chung = che_do;
        } else if tuyen == "ghi *" {
            chung_ghi = che_do;
        } else if let Some(o) = ten.iter().position(|t| *t == tuyen).and_then(|i| rieng.get_mut(i)) {
            *o = Some(che_do);
        } else {
            ghi!("công tắc: không có tuyến {tuyen:?} trong bảng của cửa — bỏ qua dòng này");
        }
    }
    rieng
        .into_iter()
        .zip(ten)
        .map(|(r, t)| match (la_ghi(t), r) {
            (false, r) => r.unwrap_or(chung),
            // tuyến chỉ bật bằng dòng đích danh (trả lời khác dạng bản Python — crate::tuyen_ghi::CHI_DICH_DANH): `rust ghi *` không bật
            (true, None) if crate::tuyen_ghi::CHI_DICH_DANH.contains(t) => CheDo::Python,
            (true, r) => match r.unwrap_or(chung_ghi) {
                CheDo::So => CheDo::Python, // Python làm một lần; bản Rust không chạy kèm vì sẽ ghi lần hai
                c => c,
            },
        })
        .collect()
}

#[cfg(test)]
mod test {
    use super::CheDo::{Python, Rust, So};
    use super::*;

    const TEN: [&str; 3] = ["GET /a", "GET /b/{id}", "GET /c"];
    const CO_GHI: [&str; 4] = ["GET /a", "POST /a", "PATCH /b/{id}", "DELETE /b/{id}"];

    #[test]
    fn dong_cong_tac() {
        assert_eq!(tinh("", &TEN), [Rust, Rust, Rust]);
        assert_eq!(tinh("GET /a", &TEN), [Python, Rust, Rust]);
        assert_eq!(
            tinh("# ghi chú\n*\nso  GET /b/{id}   # vì sao\n rust GET /c", &TEN),
            [Python, So, Rust]
        );
        assert_eq!(tinh("rust GET /a, so *, GET /khong-co", &TEN), [Rust, So, So]);
        assert_eq!(tinh("GET /a\nrust GET /a", &TEN), [Rust, Rust, Rust]);
        // chú thích có dấu phẩy (dòng đầu tệp mặc định của banin-van-hanh) không thành "tuyến": "rust *" sau dấu phẩy trong chú thích bị bỏ
        assert_eq!(
            tinh("# Mỗi dòng: [python | so | rust] <tuyến>, rust *, so GET /a\nso *", &TEN),
            [So, So, So]
        );
    }

    #[test]
    fn tuyen_ghi_mac_dinh_python_va_khong_chay_kem() {
        assert_eq!(tinh("", &CO_GHI), [Rust, Python, Python, Python]);
        assert_eq!(tinh("rust *\nso *", &CO_GHI), [So, Python, Python, Python]);
        assert_eq!(tinh("rust PATCH /b/{id}", &CO_GHI), [Rust, Python, Rust, Python]);
        assert_eq!(tinh("rust ghi *\nDELETE /b/{id}", &CO_GHI), [Rust, Rust, Rust, Python]);
        assert_eq!(tinh("so ghi *\nso POST /a", &CO_GHI), [Rust, Python, Python, Python]);
        assert_eq!(tinh("rust ghi *, python ghi *", &CO_GHI), [Rust, Python, Python, Python]);
        // tuyến đọc phiếu kê thửa trên máy thợ: chỉ dòng đích danh bật
        let doc = [crate::tuyen_ghi::CHI_DICH_DANH[0]];
        assert_eq!(tinh("rust ghi *", &doc), [Python]);
        // tuyến nạp ảnh Nhập đơn: cũng chỉ dòng đích danh bật (đo trên điện thoại thật trước)
        let anh = [crate::tuyen_ghi::CHI_DICH_DANH[1]];
        assert_eq!(tinh("rust ghi *", &anh), [Python]);
        assert_eq!(tinh(&format!("rust ghi *\nrust {}", anh[0]), &anh), [Rust]);
        assert_eq!(
            tinh(
                &format!(
                    "rust ghi *
rust {}",
                    doc[0]
                ),
                &doc
            ),
            [Rust]
        );
        // sheet TDP trên Drive: cả GET lẫn POST chỉ dòng đích danh bật
        let sheet = &crate::tuyen_ghi::CHI_DICH_DANH[2..4];
        assert_eq!(tinh("rust ghi *\nso *", sheet), [Python, Python]);
        // tiến độ VBDLIS: cả POST lẫn hai GET chỉ dòng đích danh bật — `rust ghi *` / `so *` của production giữ Python
        let vbdlis = &crate::tuyen_ghi::CHI_DICH_DANH[4..7];
        assert_eq!(vbdlis.len(), 3);
        assert_eq!(tinh("rust ghi *\nso *", vbdlis), [Python, Python, Python]);
        assert_eq!(
            tinh(&format!("rust ghi *\nrust {}\nrust {}", vbdlis[0], vbdlis[2]), vbdlis),
            [Rust, Python, Rust]
        );
        // Chỉ in CCCD (#1767): cả GET ảnh mặt thẻ lẫn hai POST chỉ dòng đích danh bật
        let cccd = &crate::tuyen_ghi::CHI_DICH_DANH[7..];
        assert_eq!(cccd.len(), 3);
        assert_eq!(tinh("rust ghi *\nso *", cccd), [Python, Python, Python]);
        assert_eq!(tinh(&format!("rust ghi *\nrust {}", cccd[1]), cccd), [Python, Rust, Python]);
    }

    #[test]
    fn nap_lai_khi_file_doi_va_thieu_file_thi_ve_python() {
        let tep = std::env::temp_dir().join(format!("banin_cong_tac_{}.txt", std::process::id()));
        let _ = std::fs::remove_file(&tep);
        let c = CongTac::moi(Some(tep.clone()), "GET /c".into(), TEN.to_vec());
        let xem = || (0..3).map(|i| c.che_do(i)).collect::<Vec<_>>();
        let cho = || std::thread::sleep(NHIP_XEM + Duration::from_millis(100));
        assert_eq!(xem(), [Python, Python, Python]);
        std::fs::write(&tep, "\u{feff}so GET /a").unwrap();
        cho();
        assert_eq!(xem(), [So, Rust, Python]);
        std::fs::write(&tep, "rust *").unwrap();
        cho();
        assert_eq!(xem(), [Rust, Rust, Python]);
        std::fs::remove_file(&tep).unwrap();
        cho();
        assert_eq!(xem(), [Python, Python, Python]);
    }

    #[test]
    fn file_hong_thi_moi_tuyen_ghi_ve_python() {
        let tep = std::env::temp_dir().join(format!("banin_cong_tac_hong_{}.txt", std::process::id()));
        std::fs::write(&tep, b"rust ghi *\n\xff\xfe").unwrap();
        let c = CongTac::moi(Some(tep.clone()), "rust ghi *".into(), CO_GHI.to_vec());
        assert_eq!((0..4).map(|i| c.che_do(i)).collect::<Vec<_>>(), [Python; 4]);
        std::fs::remove_file(&tep).unwrap();
    }
}
