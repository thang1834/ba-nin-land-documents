//! Mã QR của CCCD bằng `rxing` (bản Rust của zxing-cpp): dò + giải mã, hay chỉ dò vị trí. `_bien_the_qr`, `doc_qr`, `_vi_tri_qr` của
//! `scripts/may_chu/cccd.py`.

use std::panic::{AssertUnwindSafe, catch_unwind};

use rxing::common::{BitMatrix, DetectorRXingResult, GlobalHistogramBinarizer, HybridBinarizer};
use rxing::qrcode::cpp_port::decoder::Decode;
use rxing::qrcode::cpp_port::detector::{FindFinderPatterns, GenerateFinderPatternSets, SampleQR};
use rxing::{Binarizer, Luma8Source};

use crate::anh::{self, M8, Mat};
use crate::da_giac::D2;
use crate::mat_na;

/// Một mã thấy được: tâm 0–1, nội dung (None: thấy mà không giải được).
pub struct Ma {
    pub tam: D2,
    pub chu: Option<String>,
}

fn tu_ma_tran(m: &BitMatrix, w: f64, h: f64) -> Vec<Ma> {
    let mut fp = FindFinderPatterns(m, true, 0);
    let mut ra: Vec<Ma> = vec![];
    let mut chi_bo_ba = vec![];
    for bo in GenerateFinderPatternSets(&mut fp) {
        let Ok(d) = SampleQR(m, &bo) else {
            // ba ô vuông định vị mà không lấy mẫu được: như bộ dò QR của OpenCV (`_vi_tri_qr` lùi về nó), tâm giữa hai góc chéo
            chi_bo_ba.push(Ma {
                tam: [
                    f64::from(bo.bl.p.x + bo.tr.p.x) / 2.0 / w,
                    f64::from(bo.bl.p.y + bo.tr.p.y) / 2.0 / h,
                ],
                chu: None,
            });
            continue;
        };
        let p = d.getPoints();
        let n = p.len().max(1) as f64;
        let tong = p.iter().fold([0.0, 0.0], |t, q| [t[0] + f64::from(q.x), t[1] + f64::from(q.y)]);
        let chu = Decode(d.getBits()).ok().filter(|r| r.isValid()).map(|r| r.text());
        ra.push(Ma {
            tam: [tong[0] / n / w, tong[1] / n / h],
            chu,
        });
    }
    ra.extend(chi_bo_ba);
    ra
}

/// Các mã trên một ảnh xám. `rxing` ghi rõ hàm dò có thể panic: bắt lại, coi như không thấy.
fn mot_anh(a: &M8, toan_cuc: bool) -> Vec<Ma> {
    let (w, h) = (a.w as f64, a.h as f64);
    let lam = || {
        let Ok(s) = Luma8Source::new_with_slice(&a.d, a.w as u32, a.h as u32) else {
            return vec![];
        };
        if toan_cuc {
            let b = GlobalHistogramBinarizer::new(s);
            b.get_black_matrix().map_or(vec![], |m| tu_ma_tran(m, w, h))
        } else {
            let b = HybridBinarizer::new(s);
            b.get_black_matrix().map_or(vec![], |m| tu_ma_tran(m, w, h))
        }
    };
    catch_unwind(AssertUnwindSafe(lam)).unwrap_or_default()
}

/// Thu 3 lần bằng trung bình ô 3 × 3 (`LumImagePyramid` của zxing-cpp).
fn thu_3(a: &M8) -> M8 {
    let (w, h) = (a.w / 3, a.h / 3);
    let mut d = Vec::with_capacity(w * h);
    for y in 0..h {
        for x in 0..w {
            let mut t = 4u32;
            for yy in 0..3 {
                for xx in 0..3 {
                    t += u32::from(a.d[(y * 3 + yy) * a.w + x * 3 + xx]);
                }
            }
            d.push((t / 9) as u8);
        }
    }
    Mat { w, h, c: 1, d }
}

/// Như `zxingcpp.read_barcodes(QRCode)`: ảnh gốc rồi các bậc thu 3 lần khi cạnh dài còn quá 500 px.
fn doc(a: &M8, mut nhan: impl FnMut(Vec<Ma>) -> bool) -> bool {
    let mut bac = a.clone();
    loop {
        if nhan(mot_anh(&bac, false)) {
            return true;
        }
        if bac.w.max(bac.h) <= 500 || bac.w.min(bac.h) < 9 {
            return false;
        }
        bac = thu_3(&bac);
    }
}

/// Như `tach_qr`: chuỗi là QR của CCCD.
pub fn la_cccd(chu: &str) -> bool {
    let p: Vec<&str> = chu.split('|').map(str::trim).collect();
    p.len() >= 3 && p[0].len() == 12 && p[0].bytes().all(|c| c.is_ascii_digit()) && !p[2].is_empty()
}

/// `doc_qr` trên một ảnh BGR: chuỗi QR CCCD đầu tiên đọc được qua các biến thể.
pub fn doc_qr(img: &M8) -> Option<String> {
    let xam = anh::xam(img);
    let (w, h) = (xam.w, xam.h);
    let mut kq = None;
    let mut thu = |a: &M8| {
        doc(a, |ds| {
            kq = ds.into_iter().filter_map(|m| m.chu).find(|c| la_cccd(c));
            kq.is_some()
        }) || {
            kq = mot_anh(a, true).into_iter().filter_map(|m| m.chu).find(|c| la_cccd(c));
            kq.is_some()
        }
    };
    let goc = xam.cat((w as f64 * 0.55) as usize, 0, w, (h as f64 * 0.55) as usize);
    let _ = thu(&xam)
        || thu(&anh::resize_bac_ba(&goc, 2.0))
        || thu(&anh::resize_bac_ba(&goc, 3.0))
        || (w.max(h) <= 2000 && thu(&anh::resize_bac_ba(&xam, 2.0)))
        || thu(&mat_na::nguong_gauss(&xam, 31, 5));
    kq
}

/// `_vi_tri_qr`: tâm mã QR 0–1 trên ảnh thẻ xám, không cần giải mã được (gồm cả bộ ba ô định vị không lấy mẫu được).
pub fn vi_tri(xam: &M8) -> Option<D2> {
    tim_vi_tri(xam, false)
}

/// Như `vi_tri` nhưng chỉ nhận mã giải được: vị trí khi đó trùng zxing-cpp (lệch tâm p90 0,15 % bề rộng trên 119 thẻ thật).
pub fn vi_tri_giai_duoc(xam: &M8) -> Option<D2> {
    tim_vi_tri(xam, true)
}

fn tim_vi_tri(xam: &M8, giai_duoc: bool) -> Option<D2> {
    let mut kq = None;
    let lon = anh::resize_bac_ba(xam, 2.0);
    // mã giải được đáng tin hơn bộ ba ô vuông tình cờ
    let chon = |ds: Vec<Ma>| {
        ds.iter()
            .find(|m| m.chu.is_some())
            .or(if giai_duoc { None } else { ds.first() })
            .map(|m| m.tam)
    };
    doc(&lon, |ds| {
        kq = chon(ds);
        kq.is_some()
    });
    kq.or_else(|| chon(mot_anh(&lon, true)))
}
