//! Phần dùng chung của Bước 4 OCR theo đơn vị (`scripts/4_ocr_processor.py`), không phụ thuộc pdfium / LLM / Windows:
//!
//! - [`tiep_nhan`]: tiếp nhận bổ sung — chép PDF của nguồn vào `ho_so/<Mã>/` và lập mục manifest (`scripts/ocr/ingest.py`
//!   `ingest_bo_sung` + `build_manifest(chi=…)`);
//! - [`gop`]: gộp `manifest.json` / `tong_ket.json` của phiên sau một lần chạy (`gop_manifest`, `gop_tong_ket`, `tong_ket`), cộng sổ
//!   đếm lời gọi model (`llm_ocr.add_counters`);
//! - mục manifest ↔ JSON, nhóm theo hồ sơ (`group_by_ho_so`), `TRANG_KEYS`.
//!
//! Dùng bởi `banin buoc-4` (crate `banin`); sau này cả tuyến `luu-ho-so` của cửa máy chủ (crate `may_chu`).

pub mod gop;
pub mod tiep_nhan;

use cau_hinh::json::{J, repr_chu};
use loi::gia::{Tu, V};

pub use gop::{LanMoi, cong_dem, gio, gop_manifest, gop_tong_ket, int_py, tong_ket};
pub use tiep_nhan::{Muc, ingest_bo_sung};

/// Lượt gộp không làm tiếp được: nhường bản Python (dạng bản Rust chưa chắc làm trùng) hay lỗi như bản Python ném.
#[derive(Debug)]
pub enum Hong {
    Nhuong(String),
    Loi(cau_hinh::Loi),
}

/// `TRANG_KEYS`
pub const TRANG_KEYS: [&str; 9] = [
    "trang_ok",
    "trang_loi",
    "trang_thieu_engine",
    "trang_text_layer",
    "trang_llm",
    "trang_tesseract",
    "trang_het_han_muc",
    "trang_chua_ocr",
    "trang_chan",
];

/// Một file của hồ sơ (mục manifest đủ cho việc OCR).
#[derive(Clone, Debug)]
pub struct Tep {
    pub ten_file: String,
    pub duong_dan: String,
    pub sha256: String,
    pub ghi_chu_ten: String,
    pub so_trang: i64,
}

/// `{'GCN': [...], 'GT': [...]}`
#[derive(Clone, Debug, Default)]
pub struct Docs {
    pub gcn: Vec<Tep>,
    pub gt: Vec<Tep>,
}

/// `repr(list[str])` của Python
pub fn repr_ds(ds: &[String]) -> String {
    format!("[{}]", ds.iter().map(|s| repr_chu(s)).collect::<Vec<_>>().join(", "))
}

/// `str(r.get('_phan_loai') or '').startswith('Đủ')`; kiểu khác chuỗi → nhường
pub fn du(r: &Tu) -> Result<bool, Hong> {
    match r.lay("_phan_loai") {
        Some(V::Chu(s)) => Ok(s.starts_with("Đủ")),
        Some(x) if x.co() => Err(Hong::Nhuong("_phan_loai không phải chữ".into())),
        _ => Ok(false),
    }
}

/// Mục manifest JSON → Muc (`ManifestEntry(**…)`); thiếu ten_file / duong_dan hay giá trị không phải chữ / số → None
pub fn muc_tu_j(e: &J) -> Option<Muc> {
    let t = e.tu()?;
    let chu = |k: &str| -> Option<String> {
        match t.lay(k) {
            None => Some(String::new()),
            Some(J::Chu(s)) => Some(s.clone()),
            _ => None,
        }
    };
    let so = |k: &str| -> Option<i64> {
        match t.lay(k) {
            None => Some(0),
            Some(J::Nguyen(n)) => Some(*n),
            _ => None,
        }
    };
    t.lay("ten_file")?;
    t.lay("duong_dan")?;
    Some(Muc {
        ten_file: chu("ten_file")?,
        duong_dan: chu("duong_dan")?,
        sha256: chu("sha256")?,
        kich_thuoc: so("kich_thuoc")?,
        ma_ho_so: chu("ma_ho_so")?,
        loai: chu("loai")?,
        ghi_chu_ten: chu("ghi_chu_ten")?,
        so_trang: so("so_trang")?,
        trang_thai: chu("trang_thai")?,
        ly_do: chu("ly_do")?,
        canh_bao: match t.lay("canh_bao") {
            None => Vec::new(),
            Some(J::Ds(d)) => d.iter().map(|x| x.chu().map(str::to_string)).collect::<Option<_>>()?,
            _ => return None,
        },
    })
}

/// `group_by_ho_so`: (mã, docs) theo thứ tự gặp
pub fn nhom_ho_so(entries: &[Muc]) -> Vec<(String, Docs)> {
    let mut ra: Vec<(String, Docs)> = Vec::new();
    for e in entries
        .iter()
        .filter(|e| e.trang_thai == "ok" && (e.loai == "GCN" || e.loai == "GT"))
    {
        let t = Tep {
            ten_file: e.ten_file.clone(),
            duong_dan: e.duong_dan.clone(),
            sha256: e.sha256.clone(),
            ghi_chu_ten: e.ghi_chu_ten.clone(),
            so_trang: e.so_trang,
        };
        let i = match ra.iter().position(|x| x.0 == e.ma_ho_so) {
            Some(i) => i,
            None => {
                ra.push((e.ma_ho_so.clone(), Docs::default()));
                ra.len() - 1
            }
        };
        if let Some(x) = ra.get_mut(i) {
            if e.loai == "GCN" { &mut x.1.gcn } else { &mut x.1.gt }.push(t);
        }
    }
    ra
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn muc_qua_lai_json() {
        let m = Muc {
            ten_file: "A1_GCN.pdf".into(),
            duong_dan: "A1/A1_GCN.pdf".into(),
            ma_ho_so: "A1".into(),
            loai: "GCN".into(),
            so_trang: 2,
            trang_thai: "ok".into(),
            canh_bao: vec!["x".into()],
            ..Muc::default()
        };
        let lai = muc_tu_j(&m.json());
        assert_eq!(
            lai.map(|x| (x.ten_file, x.so_trang, x.canh_bao)),
            Some(("A1_GCN.pdf".into(), 2, vec!["x".into()]))
        );
        // thiếu duong_dan / số dạng chữ → None
        let mut t = cau_hinh::json::Tu::default();
        t.dat("ten_file", "a.pdf");
        assert!(muc_tu_j(&J::Tu(t.clone())).is_none());
        t.dat("duong_dan", "a.pdf");
        t.dat("so_trang", "2");
        assert!(muc_tu_j(&J::Tu(t)).is_none());
    }

    #[test]
    fn nhom_theo_ma_thu_tu_gap() {
        let m = |ten: &str, ma: &str, loai: &str, tt: &str| Muc {
            ten_file: ten.into(),
            ma_ho_so: ma.into(),
            loai: loai.into(),
            trang_thai: tt.into(),
            ..Muc::default()
        };
        let g = nhom_ho_so(&[
            m("B_GT.pdf", "B", "GT", "ok"),
            m("A_GCN.pdf", "A", "GCN", "ok"),
            m("B_GCN.pdf", "B", "GCN", "ok"),
            m("C_GCN.pdf", "C", "GCN", "loi"),
            m("A_X.pdf", "A", "KHAC", "ok"),
        ]);
        let tom: Vec<(&str, usize, usize)> = g.iter().map(|x| (x.0.as_str(), x.1.gcn.len(), x.1.gt.len())).collect();
        assert_eq!(tom, vec![("B", 1, 1), ("A", 1, 0)]);
    }

    #[test]
    fn du_theo_phan_loai() {
        let r = |v: V| Tu(vec![("_phan_loai".into(), v)]);
        assert!(matches!(du(&r(V::Chu("Đủ CDIJ".into()))), Ok(true)));
        assert!(matches!(du(&r(V::Chu("Thiếu".into()))), Ok(false)));
        assert!(matches!(du(&Tu(vec![])), Ok(false)));
        assert!(matches!(du(&r(V::So(1))), Err(Hong::Nhuong(_))));
    }
}
