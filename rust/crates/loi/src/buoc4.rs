//! Phần đọc trường của Bước 4 cho một hồ sơ, một lượt (`scripts/4_ocr_processor.py` `_doc_ho_so`): thẻ GT từng trang → ghép người, GCN
//! từng file (nhiều file cùng mã: gộp ứng viên), dòng người–thửa, phân loại, ID dòng. Gọi một lần mỗi hồ sơ để chỉ đổi dict hai lượt.

use crate::dong::{self, DiaBan};
use crate::gia::V;
use crate::loi::{Kq, khong_chac};
use crate::trang::Trang;
use crate::{gcn, quy_tac, the};

/// Các khóa danh sách của GCN được nối khi hồ sơ có nhiều file GCN.
const KHOA_GOP: &[&str] = &[
    "so_phat_hanh",
    "so_vao_so",
    "ngay_cap",
    "chu",
    "thua",
    "dia_chi_thua",
    "muc_dich",
    "thoi_han",
    "nguon_goc",
    "bien_dong",
    "trang",
    "issues",
];

/// Một file của hồ sơ: loại ("GCN" / "GT"), tên file, các trang đã đọc.
pub struct TaiLieu {
    pub gt: bool,
    pub file: String,
    pub trang: Vec<Trang>,
}

/// Kết quả: người (thẻ đã ghép), thẻ không có số, GCN, dòng, vấn đề.
pub struct HoSo {
    pub nguoi: Vec<V>,
    pub le: Vec<V>,
    pub cert: Option<V>,
    pub rows: Vec<V>,
    pub issues: Vec<String>,
}

fn noi(cert: &mut V, c: V, file: &str, bao_gop: bool) -> Kq<()> {
    let V::Tu(c) = c else { return khong_chac("GCN không phải dict") };
    for k in KHOA_GOP {
        let them = match c.lay(k).map(V::that) {
            Some(V::Ds(d)) => d.clone(),
            _ => return khong_chac("GCN thiếu danh sách"),
        };
        match cert.sua(k) {
            Some(V::Ds(d)) => d.extend(them),
            _ => return khong_chac("GCN thiếu danh sách"),
        }
    }
    if bao_gop {
        match cert.sua("issues") {
            Some(V::Ds(d)) => d.push(V::Chu(format!("Nhiều file GCN cùng mã ({file}): đã gộp ứng viên, kiểm tra lại"))),
            _ => return khong_chac("GCN thiếu danh sách"),
        }
    }
    Ok(())
}

/// Đọc trường một hồ sơ như `_doc_ho_so` của Bước 4. `bao_gop`: thêm vấn đề "Nhiều file GCN cùng mã" (lượt OCR; phân tích lại thì không);
/// `id_dau`: số của dòng đầu; `files`: {'GCN', 'GT', '_gt_pages'}; `nam_nay`: hai số cuối năm hiện tại (đọc thẻ).
pub fn doc_ho_so(ma: &str, tai_lieu: &[TaiLieu], files: &V, id_dau: i64, bao_gop: bool, nam_nay: i64, db: &DiaBan) -> Kq<HoSo> {
    let mut the_gt = Vec::new();
    let mut so_trang_gt = 0usize;
    let mut cert: Option<V> = None;
    for tl in tai_lieu {
        if tl.gt {
            so_trang_gt += tl.trang.len();
            for p in &tl.trang {
                the_gt.extend(the::parse_gt_page(p, nam_nay)?);
            }
            continue;
        }
        let c = gcn::parse_gcn_pages(&tl.trang, ma)?;
        match &mut cert {
            None => cert = Some(c),
            Some(cu) => noi(cu, c, &tl.file, bao_gop)?,
        }
    }
    let (nguoi, le, _) = the::merge_cards(&the_gt)?;
    let le: Vec<V> = le.into_iter().filter_map(|i| the_gt.get(i).cloned()).collect();
    let (mut rows, issues) = dong::build_rows(ma, &nguoi, &le, cert.as_ref(), files, db)?;
    let so_trang_gcn = match cert.as_ref().map(V::that) {
        Some(c) if c.co() => match c.lay("trang").map(V::that) {
            Some(V::Ds(d)) => d.len(),
            _ => return khong_chac("GCN thiếu danh sách trang"),
        },
        _ => 0,
    };
    for (n, r) in (id_dau..).zip(rows.iter_mut()) {
        let V::Tu(r) = r else {
            return khong_chac("dòng không phải dict");
        };
        r.dat("_id", format!("{ma}#{n}"));
        let pl = quy_tac::classify(r)?;
        r.dat("_phan_loai", pl);
        r.dat("_so_trang", format!("{so_trang_gcn} / {so_trang_gt}"));
    }
    Ok(HoSo {
        nguoi,
        le,
        cert,
        rows,
        issues,
    })
}
