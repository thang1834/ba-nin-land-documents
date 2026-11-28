//! Cấu hình máy và gợi ý số luồng đọc (`doi_ten_gcn.cau_hinh_may`, `so_nhan_that`, `tran_gpu`, `ram_moi_tien_trinh`,
//! `goi_y_song_song`, `doc_toc_do` / `ghi_toc_do`, `cau_may`, `canh_bao_doc`; `toa_do.bo_nho_gpu_gb` / `tien_trinh_toi_da`). Tên CPU và bộ
//! nhớ card đọc từ registry như bản Python (crate `windows-registry`); số nhân thật, RAM tổng / trống từ crate `sysinfo`
//! (GetLogicalProcessorInformationEx, GlobalMemoryStatusEx — cùng hàm Windows bản Python gọi qua ctypes).

use std::path::{Path, PathBuf};

use cau_hinh::json::{self, J, Tu};

use super::ke_hoach::{nghin, so_vn};
use crate::nhuong::{Kq, nhuong};

const RAM_MOI_TIEN_TRINH_GB: f64 = 0.6;
const RAM_DU_TRU_GB: f64 = 1.5;
const GPU_GB_DU_TRU: f64 = 1.5;
/// `config.RAPIDOCR_GPU_TIEN_TRINH`
const RAPIDOCR_GPU_TIEN_TRINH: usize = 2;
/// `config.DOI_TEN_GPU_TIEN_TRINH`
const DOI_TEN_GPU_TIEN_TRINH: usize = 4;
pub const SO_FILE_DO_TOC_DO: usize = 10;

/// `cau_hinh_may()`
pub struct May {
    pub cpu: String,
    pub nhan: Option<usize>,
    pub luong: usize,
    pub ram_gb: Option<f64>,
    pub ram_trong_gb: Option<f64>,
}

/// `os.cpu_count() or 1`
pub fn so_luong_cpu() -> usize {
    std::thread::available_parallelism().map_or(1, usize::from)
}

/// `round(x, 1)`
fn tron_1(x: f64) -> f64 {
    loi::py::lam_tron(x, 1)
}

/// `cau_hinh_may()` của CHÍNH máy đang chạy.
pub fn cau_hinh_may() -> May {
    let cpu = windows_registry::LOCAL_MACHINE
        .open(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        .and_then(|k| k.get_string("ProcessorNameString"))
        .map(|s| loi::py::cac_tu(&s).collect::<Vec<_>>().join(" "))
        .unwrap_or_default();
    let mut s = sysinfo::System::new();
    s.refresh_memory();
    let gb = |b: u64| (b > 0).then(|| tron_1(b as f64 / f64::from(1u32 << 30)));
    let tong = gb(s.total_memory());
    May {
        cpu,
        nhan: sysinfo::System::physical_core_count().filter(|n| *n > 0),
        luong: so_luong_cpu(),
        ram_gb: tong,
        ram_trong_gb: tong.and(gb(s.available_memory()).or(Some(0.0))),
    }
}

/// `toa_do.bo_nho_gpu_gb()`: bộ nhớ riêng (GB) của card lớn nhất trong registry; không đọc được → None.
fn bo_nho_gpu_gb() -> Option<f64> {
    let goc = windows_registry::LOCAL_MACHINE
        .open(r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}")
        .ok()?;
    let mut lon: u128 = 0;
    for ten in goc.keys().ok()?.take(64) {
        let Ok(card) = goc.open(&ten) else { continue };
        let Ok(v) = card.get_value("HardwareInformation.qwMemorySize") else {
            continue;
        };
        // REG_QWORD / REG_DWORD là số; REG_BINARY: int.from_bytes(v, 'little')
        let n = v.iter().rev().fold(0u128, |a, b| a.wrapping_shl(8) | u128::from(*b));
        lon = lon.max(n);
    }
    (lon > 0).then(|| tron_1(lon as f64 / f64::from(1u32 << 30)))
}

/// `GPU_GB_MOI_TIEN_TRINH.get(loai_gpu(), max(...))`
fn gpu_gb_moi(gpu: &str) -> f64 {
    if gpu == "CUDA" { 1.3 } else { 1.5 }
}

/// `tran_gpu()`
pub fn tran_gpu(gpu: &str) -> usize {
    let san = RAPIDOCR_GPU_TIEN_TRINH.max(1);
    let theo_card = bo_nho_gpu_gb().map_or(0, |gb| ((gb - GPU_GB_DU_TRU) / gpu_gb_moi(gpu)).trunc().max(0.0) as usize);
    DOI_TEN_GPU_TIEN_TRINH.min(san.max(theo_card)).max(1)
}

/// `ram_moi_tien_trinh()`
pub fn ram_moi_tien_trinh(gpu: &str) -> f64 {
    match gpu {
        "CUDA" => 1.5,
        "DirectML" => 0.8,
        _ => RAM_MOI_TIEN_TRINH_GB,
    }
}

/// `_tien_trinh_toi_da(so_luong_cpu)` = `toa_do.tien_trinh_toi_da(so_luong_cpu, tran_gpu())`
pub fn tien_trinh_toi_da(gpu: &str, so_luong_cpu: usize) -> usize {
    if gpu.is_empty() {
        (so_luong_cpu / 2).max(1)
    } else {
        tran_gpu(gpu).max(1)
    }
}

/// Một mức trong số đo tốc độ: số file, tổng giây, tổng trang (chỉ khi mọi lượt đều biết số trang).
#[derive(Clone, Debug)]
pub struct Muc {
    pub file: i64,
    pub giay: f64,
    pub trang: Option<i64>,
}

/// `_tep_toc_do()`
fn tep_toc_do(he_thong: &Path, gpu: &str) -> PathBuf {
    he_thong.join("doi_ten").join(if gpu.is_empty() {
        "toc_do_mot_nhan.json"
    } else {
        "toc_do_gpu.json"
    })
}

/// `int(v)` của số trong file (chuỗi / kiểu khác → nhường).
fn nguyen(v: Option<&J>) -> Kq<Option<i64>> {
    Ok(match v {
        Some(J::Nguyen(n)) => Some(*n),
        Some(J::Thuc(x)) if x.is_finite() && x.abs() < 9e18 => Some(x.trunc() as i64),
        Some(J::Dung(b)) => Some(i64::from(*b)),
        None => None,
        Some(_) => return nhuong("số đo tốc độ dạng lạ"),
    })
}

/// `doc_toc_do()` → [(số luồng, mức)] theo thứ tự trong file.
pub fn doc_toc_do(he_thong: &Path, gpu: &str) -> Kq<Vec<(i64, Muc)>> {
    let Ok(chu) = std::fs::read_to_string(tep_toc_do(he_thong, gpu)) else {
        return Ok(Vec::new());
    };
    let Ok(J::Tu(d)) = json::doc(&chu) else {
        return Ok(Vec::new());
    };
    let mut ra: Vec<(i64, Muc)> = Vec::new();
    for (k, v) in &d.0 {
        // int(k) lỗi → ValueError → {}
        let Ok(k) = k.trim().parse::<i64>() else {
            return Ok(Vec::new());
        };
        let J::Tu(v) = v else {
            return Ok(Vec::new());
        };
        let (Some(file), Some(giay)) = (nguyen(v.lay("file"))?, v.lay("giay")) else {
            return Ok(Vec::new());
        };
        let giay = match giay {
            J::Nguyen(n) => *n as f64,
            J::Thuc(x) => *x,
            _ => return nhuong("số đo tốc độ dạng lạ"),
        };
        let trang = match v.lay("trang") {
            None | Some(J::Rong) => 0,
            x => nguyen(x)?.unwrap_or(0),
        };
        if file > 0 && giay > 0.0 {
            let m = Muc {
                file,
                giay,
                trang: (trang > 0).then_some(trang),
            };
            match ra.iter_mut().find(|x| x.0 == k) {
                Some(x) => x.1 = m,
                None => ra.push((k, m)),
            }
        }
    }
    Ok(ra)
}

/// `ghi_toc_do(so_luong, so_file, giay, so_trang)`; lượt dưới SO_FILE_DO_TOC_DO file không ghi.
pub fn ghi_toc_do(he_thong: &Path, gpu: &str, so_luong: usize, so_file: usize, giay: f64, so_trang: i64) -> Kq<()> {
    if so_file < SO_FILE_DO_TOC_DO || giay <= 0.0 {
        return Ok(());
    }
    let mut d = doc_toc_do(he_thong, gpu)?;
    let k = i64::try_from(so_luong).unwrap_or(i64::MAX);
    let cu = d.iter().find(|x| x.0 == k).map_or(
        Muc {
            file: 0,
            giay: 0.0,
            trang: None,
        },
        |x| x.1.clone(),
    );
    let co_trang = so_trang > 0 && (cu.file == 0 || cu.trang.is_some());
    let moi = Muc {
        file: cu.file + i64::try_from(so_file).unwrap_or(0),
        giay: tron_1(cu.giay + giay),
        trang: co_trang.then(|| cu.trang.unwrap_or(0) + so_trang),
    };
    match d.iter_mut().find(|x| x.0 == k) {
        Some(x) => x.1 = moi,
        None => d.push((k, moi)),
    }
    d.sort_by_key(|x| x.0);
    let mut t = Tu::default();
    for (k, m) in &d {
        let mut v = Tu::default();
        v.dat("file", m.file);
        v.dat("giay", J::Thuc(m.giay));
        if let Some(n) = m.trang {
            v.dat("trang", n);
        }
        t.dat(&k.to_string(), J::Tu(v));
    }
    let f = tep_toc_do(he_thong, gpu);
    let ghi = || -> std::io::Result<()> {
        if let Some(p) = f.parent() {
            std::fs::create_dir_all(p)?;
        }
        let tam = f.with_file_name(format!("{}.{}.tmp", cau_hinh::tep::ten(&f), std::process::id()));
        std::fs::write(&tam, json::ghi(&J::Tu(t), None, false))?;
        std::fs::rename(&tam, &f)
    };
    // bản Python: lỗi ghi ở đây ném OSError (traceback) sau khi đã đọc xong — giữ kết quả, không làm hỏng lượt
    ghi().or_else(|_| nhuong("không ghi được số đo tốc độ"))
}

/// `_giay_mot_don_vi(toc_do)` → ([(k, giây mỗi đơn vị)], 'trang' | 'file').
fn giay_mot_don_vi(toc_do: &[(i64, Muc)]) -> (Vec<(i64, f64)>, &'static str) {
    let theo_trang = !toc_do.is_empty() && toc_do.iter().all(|(_, m)| m.trang.is_some());
    let bang = toc_do
        .iter()
        .map(|(k, m)| {
            let n = if theo_trang { m.trang.unwrap_or(1) } else { m.file };
            (*k, m.giay / n as f64)
        })
        .collect();
    (bang, if theo_trang { "trang" } else { "file" })
}

/// `goi_y_song_song(may, None, toc_do)` → (gợi ý, tối đa).
pub fn goi_y_song_song(may: &May, gpu: &str, toc_do: &[(i64, Muc)]) -> (i64, i64) {
    let mut toi_da = may.luong.min(tien_trinh_toi_da(gpu, may.luong)).max(1) as i64;
    if let Some(trong) = may.ram_trong_gb {
        toi_da = toi_da
            .min(((trong - RAM_DU_TRU_GB) / ram_moi_tien_trinh(gpu)).trunc() as i64)
            .max(1);
    }
    let mut goi_y = may.nhan.unwrap_or(may.luong / 2).max(1) as i64;
    if toc_do.len() >= 2 {
        let (bang, _) = giay_mot_don_vi(toc_do);
        let mut tot: Option<(i64, f64)> = None;
        for (k, g) in bang {
            if tot.is_none_or(|(_, t)| g < t) {
                tot = Some((k, g));
            }
        }
        if let Some((k, _)) = tot {
            goi_y = k;
        }
    }
    (toi_da.min(goi_y).max(1), toi_da)
}

/// `cau_may(may, toc_do, goi_y, toi_da, chu)` — bản Rust không chạy khi máy có gói GPU mà phiên onnxruntime lùi CPU (nhường).
pub fn cau_may(may: &May, gpu: &str, toc_do: &[(i64, Muc)], goi_y: i64, toi_da: i64, chu: &str) -> String {
    let nhan = may.nhan.map_or_else(String::new, |n| format!("{n} nhân / "));
    let gpu_cau = if gpu.is_empty() {
        String::new()
    } else {
        format!(" · đọc mã bằng **card màn hình (GPU, {gpu})**, CPU nhẹ")
    };
    let ram = match (may.ram_gb, may.ram_trong_gb) {
        (Some(t), Some(tr)) if t != 0.0 => format!(" · RAM {} GB (đang trống {} GB)", so_vn(t), so_vn(tr)),
        _ => String::new(),
    };
    let cau_do = if toc_do.is_empty() {
        format!(
            " {chu} chưa có số đo tốc độ: gợi ý tạm tính mỗi nhân CPU một luồng đọc; đọc xong một lượt từ {SO_FILE_DO_TOC_DO} file \
             trở lên trang sẽ ghi tốc độ thật của máy."
        )
    } else {
        let (bang, don_vi) = giay_mot_don_vi(toc_do);
        let mut xep: Vec<&(i64, Muc)> = toc_do.iter().collect();
        xep.sort_by_key(|x| x.0);
        let da_do: Vec<String> = xep
            .iter()
            .map(|(k, m)| {
                let g = bang.iter().find(|x| x.0 == *k).map_or(0.0, |x| x.1);
                let n = if don_vi == "trang" { m.trang.unwrap_or(0) } else { m.file };
                format!("{k} luồng {} giây/{don_vi} ({} {don_vi})", so_vn(g), nghin(n))
            })
            .collect();
        format!(
            " Đã đo trên {}: {}.{}",
            chu.to_lowercase(),
            da_do.join(" · "),
            if toc_do.len() > 1 {
                " Gợi ý lấy mức nhanh nhất đã đo."
            } else {
                " Muốn biết mức nào nhanh nhất thì đọc lại với số luồng khác."
            }
        )
    };
    let cpu = if may.cpu.is_empty() { "CPU" } else { &may.cpu };
    format!(
        "{chu}: {cpu} · {nhan}{} luồng CPU{ram}{gpu_cau}. Gợi ý đọc **{goi_y}** luồng song song, tối đa **{toi_da}** (mỗi luồng đọc chiếm \
         khoảng một nhân CPU và {} GB RAM — máy cần làm việc khác thì giảm xuống, đọc chậm hơn).{cau_do}",
        may.luong,
        so_vn(ram_moi_tien_trinh(gpu))
    )
}

/// `canh_bao_doc(thong_ke, llm_hong=0, nut)` — bản Rust không đọc LLM, không có tiến trình con hỏng.
pub fn canh_bao_doc(nhat_ky: Option<&str>, so_file: usize) -> Vec<String> {
    let mut bao = Vec::new();
    if nhat_ky.is_none() && so_file > 0 {
        bao.push(
            "Không ghi được file nhật ký đọc mã vào thư mục này (thư mục / ổ đĩa không ghi được) — kết quả đọc vẫn được nhớ.".to_string(),
        );
    }
    bao
}
