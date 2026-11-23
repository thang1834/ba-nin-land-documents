//! Sổ bàn giao báo cáo Bước 5 (scripts/ban_giao.py): đọc sổ, thêm / bỏ dòng, dấu nội dung, hồ sơ của một báo cáo.
//!
//! Chưa có phần ghi file sổ (`noi_dung`, `_ghi`): chờ crate ghi xlsx.

use std::path::{Path, PathBuf};

use chrono::{DateTime, Local, NaiveDate, NaiveDateTime};
use loi::chu::nfc;
use loi::ma::khoa_ma_ho_so;
use loi::py;
use sha1::{Digest, Sha1};

use crate::bang_tinh::{self, O, So};
use crate::json::{self, J, Tu};
use crate::loi::{Kq, Loi};
use crate::tep::TuDien;

pub const SHEET: &str = "Bàn giao";
pub const FILE: &str = "so_ban_giao.xlsx";
/// (tiêu đề cột, khóa)
pub const COT: [(&str, &str); 10] = [
    ("Mã hồ sơ", "ma"),
    ("Phiên", "phien"),
    ("Thôn", "thon"),
    ("Báo cáo", "bao_cao"),
    ("Ngày bàn giao", "ngay"),
    ("Ghi chú", "ghi_chu"),
    ("Số dòng", "dong"),
    ("Dấu nội dung", "dau"),
    ("Ghi lúc", "luc"),
    ("Máy", "may"),
];
const CAU_SAO_LUU: &str = "lấy bản trong ban_giao/sao_luu/ của địa bàn";

/// `duong_dan`
pub fn duong_dan(dia_ban_dir: &Path) -> PathBuf {
    dia_ban_dir.join("ban_giao").join(FILE)
}

/// `_chu`
pub fn chu(o: Option<&O>) -> String {
    match o {
        None => String::new(),
        Some(O::Ngay(t)) => iso(*t),
        Some(o) => nfc(&o.str()),
    }
}

/// `isoformat(timespec='seconds')`
fn iso(t: NaiveDateTime) -> String {
    t.format("%Y-%m-%dT%H:%M:%S").to_string()
}

/// `dau_ho_so`: dòng rà soát (mã hồ sơ, [ID dòng, trạng thái, các cột dữ liệu] qua `chu`) → {mã: dấu}
pub fn dau_ho_so(dong: &[(String, Vec<String>)]) -> Vec<(String, String)> {
    let mut theo: TuDien<Vec<Vec<String>>> = TuDien::default();
    for (ma, o) in dong.iter().filter(|d| !d.0.is_empty()) {
        theo.them(ma, o.clone());
    }
    let mot = |(ma, ds): &(String, Vec<Vec<String>>)| {
        let mut ds = ds.clone();
        ds.sort();
        let nd = json::ghi(&J::from(ds), None, false);
        let bam = Sha1::digest(nd.as_bytes()).iter().take(8).map(|b| format!("{b:02x}")).collect();
        (ma.clone(), bam)
    };
    theo.cac().iter().map(mot).collect()
}

/// `doc`: chưa có sổ → []
pub fn doc(path: &Path) -> Kq<Vec<Tu>> {
    if !path.exists() {
        return Ok(Vec::new());
    }
    doc_noi_dung(std::fs::read(path).map_err(crate::loi::tep(path))?)
}

/// `doc_noi_dung`: sổ dạng byte xlsx → các dòng theo khóa
pub fn doc_noi_dung(nd: Vec<u8>) -> Kq<Vec<Tu>> {
    let hong = |cau: String| Loi::GiaTri(format!("Sổ bàn giao {FILE} {cau}"));
    let mut wb = bang_tinh::mo_byte(nd).map_err(|e| {
        hong(format!(
            "không đọc được ({}) — {CAU_SAO_LUU}, hoặc đổi tên file hỏng rồi đánh dấu bàn giao lại",
            e.ten()
        ))
    })?;
    if !wb.ten_sheet().iter().any(|s| s == SHEET) {
        return Err(hong(format!("không có sheet \"{SHEET}\" — {CAU_SAO_LUU}")));
    }
    let ws = wb.sheet(SHEET)?;
    let (max_r, max_c) = ws.pham_vi();
    let dau: Vec<(u32, &str)> = (1..=max_c)
        .filter_map(|c| {
            let ten = chu(ws.o(1, c));
            COT.iter().find(|(t, _)| *t == ten).map(|(_, k)| (c, *k))
        })
        .collect();
    if !["ma", "bao_cao"].iter().all(|k| dau.iter().any(|(_, x)| x == k)) {
        return Err(hong(format!("thiếu cột Mã hồ sơ / Báo cáo — {CAU_SAO_LUU}")));
    }
    let mut ra = Vec::new();
    for r in 2..=max_r {
        let mut d = Tu::default();
        for (c, k) in &dau {
            d.dat(k, chu(ws.o(r, *c)));
        }
        if d.lay("ma").is_some_and(J::co) {
            ra.push(d);
        }
    }
    Ok(ra)
}

fn o<'a>(d: &'a Tu, k: &str) -> &'a str {
    d.lay(k).and_then(J::chu).unwrap_or_default()
}

/// `theo_ma`: khóa mã → lần bàn giao mới nhất
pub fn theo_ma(dong: &[Tu]) -> TuDien<Tu> {
    let mut ds: Vec<&Tu> = dong.iter().collect();
    ds.sort_by_key(|d| o(d, "luc"));
    let mut ra = TuDien::default();
    for d in ds {
        ra.dat(&khoa_ma_ho_so(o(d, "ma")), d.clone());
    }
    ra
}

/// `cac_bao_cao`: báo cáo → {'ngay', 'ghi_chu', 'so_ho_so', 'luc'}
pub fn cac_bao_cao(dong: &[Tu]) -> J {
    let mut dem: TuDien<(Tu, i64)> = TuDien::default();
    for d in dong {
        match dem.sua(o(d, "bao_cao")) {
            Some(x) => x.1 += 1,
            None => dem.dat(o(d, "bao_cao"), (d.clone(), 1)),
        }
    }
    let mot = |(ten, (d, n)): &(String, (Tu, i64))| {
        let mut b = Tu::default();
        b.dat("ngay", o(d, "ngay"));
        b.dat("ghi_chu", o(d, "ghi_chu"));
        b.dat("so_ho_so", *n);
        b.dat("luc", o(d, "luc"));
        (ten.clone(), J::Tu(b))
    };
    J::Tu(Tu(dem.cac().iter().map(mot).collect()))
}

/// Tên máy ghi vào sổ
pub fn ten_may() -> String {
    let bien = |k: &str| std::env::var(k).ok().filter(|v| !v.is_empty());
    let nut = || {
        std::fs::read_to_string("/proc/sys/kernel/hostname")
            .map(|s| s.trim().to_string())
            .unwrap_or_default()
    };
    bien("GTDD_MAY").or_else(|| bien("COMPUTERNAME")).unwrap_or_else(nut)
}

/// `them_bao_cao`: dòng sổ + đánh dấu báo cáo đã bàn giao → (dòng mới, số hồ sơ). ho_so: {mã: {'phien', 'thon', 'dong', 'dau'}}
pub fn them_bao_cao(
    dong: &[Tu],
    bao_cao: &str,
    ho_so: &Tu,
    ngay: NaiveDate,
    ghi_chu: &str,
    luc: DateTime<Local>,
    may: &str,
) -> (Vec<Tu>, usize) {
    let (mut ra, _) = bo_khoi(dong, bao_cao);
    let mut ds: Vec<&(String, J)> = ho_so.0.iter().collect();
    ds.sort_by_key(|x| py::casefold(&x.0));
    for (ma, h) in &ds {
        let cua = |k: &str| h.lay(k).cloned().unwrap_or_else(|| J::from(""));
        let mut d = Tu::default();
        d.dat("ma", ma.as_str());
        d.dat("phien", cua("phien"));
        d.dat("thon", cua("thon"));
        d.dat("bao_cao", bao_cao);
        d.dat("ngay", ngay.format("%Y-%m-%d").to_string());
        d.dat("ghi_chu", py::noi_tu(ghi_chu));
        d.dat("dong", cua("dong"));
        d.dat("dau", cua("dau"));
        d.dat("luc", iso(luc.naive_local()));
        d.dat("may", may);
        ra.push(d);
    }
    (ra, ds.len())
}

/// `bo_khoi`: bỏ các dòng của báo cáo → (dòng còn lại, số hồ sơ đã bỏ)
pub fn bo_khoi(dong: &[Tu], bao_cao: &str) -> (Vec<Tu>, usize) {
    let giu: Vec<Tu> = dong.iter().filter(|d| o(d, "bao_cao") != bao_cao).cloned().collect();
    let bo = dong.len() - giu.len();
    (giu, bo)
}

/// `ho_so_cua_bao_cao`: hồ sơ có dòng trong BIEU 01 → {mã: {'phien', 'thon', 'dong', 'dau'}}. kiem: nội dung <tên>_kiem.json;
/// báo cáo cũ không có khóa "ho_so" thì đọc sheet `sheet_doi_chieu` từ dòng `dong_dau` của báo cáo.
pub fn ho_so_cua_bao_cao(xlsx: &Path, kiem: &J, sheet_doi_chieu: &str, dong_dau: u32) -> Kq<J> {
    if let Some(J::Tu(t)) = kiem.lay("ho_so") {
        return Ok(J::Tu(t.clone()));
    }
    let phien = kiem
        .lay("batch_id")
        .and_then(J::chu)
        .filter(|s| !s.contains(','))
        .unwrap_or_default();
    let mut wb: Box<dyn So> = bang_tinh::mo(xlsx)?;
    let mut ra: TuDien<(String, i64)> = TuDien::default();
    if wb.ten_sheet().iter().any(|s| s == sheet_doi_chieu) {
        let ws = wb.sheet(sheet_doi_chieu)?;
        for r in dong_dau..=ws.pham_vi().0 {
            let so = matches!(ws.o(r, 1), Some(O::Nguyen(_) | O::Thuc(_) | O::Dung(_)));
            let ma = ws.o(r, 2).filter(|_| so).map_or_else(String::new, |x| chu(Some(x)));
            if ma.is_empty() {
                continue;
            }
            match ra.sua(&ma) {
                Some(x) => x.1 += 1,
                None => {
                    let gc = chu(ws.o(r, 13));
                    let thon = gc
                        .strip_prefix("Thôn: ")
                        .map_or("", |t| py::cat(t.split(" | ").next().unwrap_or_default()));
                    ra.dat(&ma, (thon.to_string(), 1));
                }
            }
        }
    }
    let mot = |(ma, (thon, n)): &(String, (String, i64))| {
        let mut d = Tu::default();
        d.dat("phien", phien);
        d.dat("thon", thon.as_str());
        d.dat("dong", *n);
        d.dat("dau", "");
        (ma.clone(), J::Tu(d))
    };
    Ok(J::Tu(Tu(ra.cac().iter().map(mot).collect())))
}
