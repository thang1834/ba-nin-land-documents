//! `merge`, `_dien_trong`: ghép nguồn Bước 1 vào sổ cũ.

use std::collections::{HashMap, HashSet};

use loi::py;

use crate::cot::{ALL_COLUMNS, COMPARE_SOURCE, COT_DIEN, KHOA, MANUAL_COLUMNS, SHEET_OCR, mac_dinh};
use crate::khung::{self, Khung};
use crate::loi::Kq;
use crate::o::{O, text};

/// Một dòng sheet "Xung đột nguồn" (CONFLICT_COLUMNS). `khoa` giữ nguyên giá trị (dòng sổ thiếu Mã tờ-thửa: NaN như bản Python).
#[derive(Debug, Clone, PartialEq)]
pub struct XungDot {
    pub khoa: O,
    pub cot: String,
    pub dang: String,
    pub moi: String,
    pub ghi_chu: String,
}

impl XungDot {
    pub fn o(&self) -> [O; 5] {
        [
            self.khoa.clone(),
            O::chu(&self.cot),
            O::chu(&self.dang),
            O::chu(&self.moi),
            O::chu(&self.ghi_chu),
        ]
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct KetQuaGhep {
    pub out: Khung,
    pub xung_dot: Vec<XungDot>,
    pub so_moi: usize,
    pub so_cu: usize,
}

fn chi_so(df: &Khung) -> HashMap<String, usize> {
    let mut ra = HashMap::with_capacity(df.so_dong);
    if let Some(c) = df.cot(KHOA) {
        for (i, v) in c.gt.iter().enumerate() {
            if let O::Chu(s) = v {
                ra.entry(s.clone()).or_insert(i);
            }
        }
    }
    ra
}

/// `_dien_trong(existing, i, nguon)`: ô COT_DIEN trống ở dòng i ← giá trị nguồn (dòng j của `nguon`) dạng chữ → số ô điền.
fn dien_trong(existing: &mut Khung, i: usize, nguon: &Khung, j: usize) -> usize {
    let mut n = 0;
    for c in COT_DIEN {
        let v = nguon.o(j, c).map(text).unwrap_or_default();
        if v.is_empty() {
            continue;
        }
        if let Some(cot) = existing.cot_mut(c)
            && let Some(o) = cot.gt.get_mut(i)
            && text(o).is_empty()
        {
            *o = O::Chu(v);
            n += 1;
        }
    }
    n
}

/// `merge(src, existing, dien)`. In dòng "Điền … ô" như script.
pub fn merge(src: &Khung, existing: Option<&Khung>, dien: Option<&Khung>, in_ra: &mut Vec<String>) -> Kq<KetQuaGhep> {
    let Some(existing) = existing else {
        let mut out = src.clone();
        for c in MANUAL_COLUMNS {
            out.dat_chu(c, mac_dinh(c));
        }
        let so_moi = out.so_dong;
        return Ok(KetQuaGhep {
            out,
            xung_dot: Vec::new(),
            so_moi,
            so_cu: 0,
        });
    };
    let mut existing = existing.clone();
    let khoa_cu: HashSet<String> = existing
        .cot(KHOA)
        .map(|c| {
            c.gt.iter()
                .filter_map(|v| if let O::Chu(s) = v { Some(s.clone()) } else { None })
                .collect()
        })
        .unwrap_or_default();
    let giu: Vec<bool> = (0..src.so_dong)
        .map(|i| !matches!(src.o(i, KHOA), Some(O::Chu(s)) if khoa_cu.contains(s)))
        .collect();
    let mut moi = src.loc(&giu);
    for c in MANUAL_COLUMNS {
        moi.dat_chu(c, mac_dinh(c));
    }
    let src_idx = chi_so(src);
    let dien_idx = dien.map(chi_so);
    let mut xung_dot = Vec::new();
    let (mut dong_dien, mut o_dien) = (0, 0);
    for i in 0..existing.so_dong {
        let k = existing.o(i, KHOA).cloned().unwrap_or(O::Trong);
        let j = if let O::Chu(s) = &k { src_idx.get(s).copied() } else { None };
        let Some(j) = j else {
            if text(existing.o(i, "Sheet nguồn").unwrap_or(&O::Trong)) == SHEET_OCR {
                continue;
            }
            if let (Some(d), Some(idx), O::Chu(s)) = (dien, &dien_idx, &k)
                && let Some(&jd) = idx.get(s)
            {
                let n = dien_trong(&mut existing, i, d, jd);
                dong_dien += usize::from(n > 0);
                o_dien += n;
                continue;
            }
            xung_dot.push(XungDot {
                khoa: k,
                cot: "(dòng)".to_string(),
                dang: String::new(),
                moi: String::new(),
                ghi_chu: "Không còn trong nguồn Bước 1 (đã thu hồi/UBND/đã xử lý?) — giữ dòng, tự kiểm tra".to_string(),
            });
            continue;
        };
        let n = dien_trong(&mut existing, i, src, j);
        dong_dien += usize::from(n > 0);
        o_dien += n;
        for c in COMPARE_SOURCE {
            let a = text(existing.o(i, c).unwrap_or(&O::Trong));
            let b = text(src.o(j, c).unwrap_or(&O::Trong));
            if COT_DIEN.contains(&c) && b.is_empty() {
                continue;
            }
            if py::nfc(&a) != py::nfc(&b) {
                xung_dot.push(XungDot {
                    khoa: k.clone(),
                    cot: c.to_string(),
                    dang: a,
                    moi: b,
                    ghi_chu: "Nguồn thay đổi; không tự ghi đè".to_string(),
                });
            }
        }
    }
    let ten_moi: Vec<&str> = ALL_COLUMNS.iter().copied().filter(|c| moi.co(c)).collect();
    let out = khung::noi(&[existing.chon(&ALL_COLUMNS), moi.chon(&ten_moi)])?;
    if dong_dien > 0 {
        in_ra.push(format!(
            "   ✓ Điền {o_dien} ô còn trống ({}) ở {dong_dien} dòng cũ từ nguồn",
            COT_DIEN.join(", ")
        ));
    }
    Ok(KetQuaGhep {
        out,
        xung_dot,
        so_moi: moi.so_dong,
        so_cu: existing.so_dong,
    })
}
