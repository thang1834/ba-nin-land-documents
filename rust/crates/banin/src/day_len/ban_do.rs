//! Phần bản đồ của `day_len`: đọc bản đồ trên máy (`trung_tam.ban_do.doc_may`: bộ theo bo_ban_do.json, tờ JSON đóng gói như
//! `dong_goi_to`, Bước 1 mới nhất của từng TDP đọc như `ui/core/ban_do.nap_gd1`, quy chủ `moi_nhat_theo_cot` của nhật ký) và kéo quy
//! chủ sửa trên máy chủ về nhật ký + file phân loại của máy này (`keo_quy_chu`).

use std::cmp::Ordering;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

use cau_hinh::bang_tinh::{self, O, Sheet};
use cau_hinh::duong_dan::{CuaDiaBan, PHAN_LOAI_FILE, thu_muc_bo_ban_do, thu_muc_dot};
use cau_hinh::json::{self, J, Tu};
use cau_hinh::{khai_bao, tep};
use loi::chu::{chuan_tdp, tdp_tu_ten_file};
use loi::gia::V;
use loi::py;
use so_sach::quy_chu::{self as qc, COT_MA, COT_SUA, NGOAI_DS};

use super::doc::{ThuTu, sha256};
use super::gui::{co_so_la, gon};
use super::{Dung, Kq, nhuong};

/// trung_tam/ban_do.COT_THUA
const COT_THUA: [&str; 12] = [
    "so_thua",
    "so_khac",
    "ma_loai_dat",
    "dien_tich",
    "dien_tich_tinh",
    "chu",
    "dia_chi",
    "ghi_chu",
    "vn2000",
    "canh_bao",
    "wgs84",
    "tam",
];
/// ui/core/ban_do.GD1_SHEETS, GD1_RA_SOAT_SHEET, GD1_COT
const SHEET: [&str; 6] = [
    "Đất ở - Có chủ",
    "Đất ở - Chưa có chủ",
    "NN - Có chủ",
    "NN - Chưa có chủ",
    "Đất UBND",
    "Đất khác",
];
const SHEET_RA_SOAT: &str = "Cần rà soát";
const COT_GD1: [&str; 10] = [
    "Mã tờ-thửa",
    "Số tờ bản đồ",
    "Số thứ tự thửa đất",
    "Tên chủ",
    "Thông tin chủ",
    "Địa chỉ thửa đất chi tiết",
    "Diện tích",
    "Mã loại đất",
    "Tên loại đất",
    "Ghi chú",
];
/// pandas `STR_NA_VALUES`
const NA: [&str; 19] = [
    "", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN", "<NA>", "N/A", "NA", "NULL", "NaN", "None",
    "n/a", "nan", "null",
];
/// cột quy chủ giữ trên máy chủ (= quy_chu.COT_SUA)
pub const GIU_BO: [(&str, &str); 4] = [
    ("them", "thêm trên bản web, máy này không có"),
    ("sua", "sửa trên bản web, khác bản của máy này"),
    ("bo", "đã bỏ trên bản web"),
    ("chinh", "được đặt làm bộ chính trên bản web"),
];

// ---------------------------------------------------------------- tờ
/// Một tờ đã đóng gói: (mã bộ, số tờ) → (sha256 JSON gọn, gzip, nguồn).
pub struct To {
    pub bo: String,
    pub so_to: String,
    pub sha: String,
    pub nen: Vec<u8>,
    pub goc: J,
}

/// `gzip.compress(b, 6, mtime=0)`: đầu gzip của Python (không cờ, mtime 0, XFL 0, OS 255), deflate mức 6, CRC32, cỡ.
fn gzip(b: &[u8]) -> Kq<Vec<u8>> {
    let mut ra = vec![0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 0xff];
    let mut e = flate2::write::DeflateEncoder::new(Vec::new(), flate2::Compression::new(6));
    e.write_all(b).or_else(|_| nhuong("nén tờ"))?;
    ra.extend(e.finish().or_else(|_| nhuong("nén tờ"))?);
    let mut crc = flate2::Crc::new();
    crc.update(b);
    ra.extend(crc.sum().to_le_bytes());
    ra.extend(u32::try_from(b.len() % (1 << 32)).unwrap_or_default().to_le_bytes());
    Ok(ra)
}

/// `str(tj.get(k) or '')`
fn chu(t: &Tu, k: &str) -> String {
    J::str_hoac(t.lay(k))
}

/// `dong_goi_to(tj)` + `goc_to(tj)` của một tờ JSON đủ; dạng lạ → nhường.
fn dong_goi(tj: &J) -> Kq<(String, Vec<u8>, J)> {
    let J::Tu(t) = tj else {
        return nhuong("tờ JSON không phải dict");
    };
    let mut thua = Vec::new();
    for x in t
        .lay("thua")
        .filter(|v| v.co())
        .map(|v| v.ds())
        .unwrap_or(Some(&[]))
        .unwrap_or_default()
    {
        let J::Tu(x) = x else {
            return nhuong("thửa của tờ không phải dict");
        };
        thua.push(J::Tu(Tu(COT_THUA
            .iter()
            .filter_map(|k| x.lay(k).map(|v| ((*k).to_string(), v.clone())))
            .collect())));
    }
    if t.lay("thua").is_some_and(|v| v.co() && v.ds().is_none()) {
        return nhuong("thửa của tờ không phải danh sách");
    }
    let mut g = Tu::default();
    g.dat("to", t.lay("to").cloned().unwrap_or_default());
    g.dat("loi", t.lay("loi").filter(|v| v.co()).cloned().unwrap_or_else(|| J::from("")));
    g.dat("thua", J::Ds(thua));
    g.dat(
        "xu_dong",
        t.lay("xu_dong").filter(|v| v.co()).cloned().unwrap_or_else(|| J::Ds(vec![])),
    );
    let b = gon(&J::Tu(g)).or_else(|_| nhuong("số NaN trong tờ"))?.into_bytes();
    let mut goc = Tu::default();
    goc.dat("nguon", chu(t, "nguon"));
    goc.dat("xuat_luc", chu(t, "xuat_luc"));
    goc.dat("sha_nguon", chu(t, "sha_nguon"));
    goc.dat("loi", chu(t, "loi").chars().take(300).collect::<String>());
    Ok((sha256(&b), gzip(&b)?, J::Tu(goc)))
}

// ---------------------------------------------------------------- Bước 1 (`paths.list_tdp`, `nap_gd1`)
/// `stat().st_mtime`
#[allow(clippy::cast_precision_loss)]
fn gio_sua(p: &Path) -> Kq<f64> {
    let t = fs::metadata(p).and_then(|m| m.modified()).or_else(|_| nhuong("giờ sửa"))?;
    let d = t.duration_since(UNIX_EPOCH).or_else(|_| nhuong("giờ sửa trước 1970"))?;
    Ok(d.as_secs() as f64 + f64::from(d.subsec_nanos()) * 1e-9)
}

/// `paths.tdp_cua_dot(td)[0]`
fn tdp_cua_dot(phan_loai: &Path) -> Kq<String> {
    let Some(log) = fs::read(phan_loai.join("phan_loai.json"))
        .ok()
        .and_then(|b| String::from_utf8(b).ok())
        .and_then(|s| json::doc(&s).ok())
    else {
        return Ok(String::new());
    };
    let J::Tu(t) = log else {
        return nhuong("phan_loai.json không phải dict");
    };
    if let Some(v) = t.lay("tdp").filter(|v| v.co()) {
        return Ok(py::noi_tu(&loi::chu::nfc(&v.str())));
    }
    match t.lay("doc_file").filter(|v| v.co()) {
        None => Ok(String::new()),
        Some(J::Ds(ds)) => match ds.first() {
            Some(J::Tu(f)) => match f.lay("file") {
                None => tdp_tu_ten_file("").or_else(|_| nhuong("tên file TDP lạ")),
                Some(J::Chu(s)) => tdp_tu_ten_file(s).or_else(|_| nhuong("tên file TDP lạ")),
                Some(_) => nhuong("phan_loai.json: tên file không phải chuỗi"),
            },
            _ => nhuong("phan_loai.json: doc_file lạ"),
        },
        Some(_) => nhuong("phan_loai.json: doc_file lạ"),
    }
}

/// `paths.list_tdp(ca_chua_gan=True, dot_dir)`: [(TDP, [phiên có Bước 1, mới nhất trước])]
pub fn list_tdp(dot_dir: &Path) -> Kq<Vec<(String, Vec<String>)>> {
    struct Dot {
        ten: String,
        tdp: String,
        co: bool,
        moc: f64,
        gio: f64,
    }
    if !dot_dir.exists() {
        return Ok(Vec::new());
    }
    let mut ds = Vec::new();
    for p in tep::con(dot_dir).or_else(|_| nhuong("không đọc được thư mục dot/"))? {
        if !p.is_dir() {
            continue;
        }
        let ten = p.file_name().and_then(|t| t.to_str()).map(str::to_string);
        let Some(ten) = ten else {
            return nhuong("tên phiên không phải UTF-8");
        };
        let td = thu_muc_dot(&ten, dot_dir).or_else(|_| nhuong("tên phiên lạ"))?;
        let f = td.phan_loai.join(PHAN_LOAI_FILE);
        let co = f.exists();
        ds.push(Dot {
            tdp: tdp_cua_dot(&td.phan_loai)?,
            moc: if co { gio_sua(&f)? } else { 0.0 },
            gio: gio_sua(&p)?,
            co,
            ten,
        });
    }
    let giam = |a: f64, b: f64| b.partial_cmp(&a).unwrap_or(Ordering::Equal);
    // Mới nhất trước; khi mtime bằng nhau (hai file ghi liền nhau trong cùng một lượt day) thì
    // dùng tên phiên làm tiêu chí phụ để thứ tự luôn xác định và khớp với Python (tránh chập chờn).
    ds.sort_by(|a, b| giam(a.moc, b.moc).then_with(|| giam(a.gio, b.gio)).then_with(|| b.ten.cmp(&a.ten)));
    let mut ten: Vec<(String, String)> = Vec::new();
    let mut ra: Vec<(String, Vec<String>)> = Vec::new();
    for d in ds.iter().filter(|d| d.co) {
        let k = chuan_tdp(&d.tdp);
        let hien = match ten.iter().find(|x| x.0 == k) {
            Some(x) => x.1.clone(),
            None => {
                ten.push((k, d.tdp.clone()));
                d.tdp.clone()
            }
        };
        match ra.iter_mut().find(|x| x.0 == hien) {
            Some(x) => x.1.push(d.ten.clone()),
            None => ra.push((hien, vec![d.ten.clone()])),
        }
    }
    Ok(ra)
}

/// Số nguyên mà float64 của pandas còn giữ đúng
const SO_CHAC: i64 = 1 << 53;

/// `text(v)` của chuỗi: bỏ trắng hai đầu, ".0" cuối khi phần trước là chữ số
fn text(s: &str) -> String {
    let t = py::cat(s);
    t.strip_suffix(".0").filter(|x| py::isdigit(x)).unwrap_or(t).to_string()
}

/// `T.chuan_so(r.get(cot))` của một ô pandas đọc (`header=1`): chỗ pandas có thể đổi kiểu cả cột mà kết quả khác → nhường.
fn chuan_so(o: Option<&O>) -> Kq<String> {
    let s = match o {
        None => return Ok(String::new()),
        Some(O::Chu(s)) if NA.contains(&s.as_str()) => return Ok(String::new()),
        Some(O::Chu(s)) => {
            let t = text(s);
            let so = py::cat(s);
            let la_so = !so.contains('_') && (py::float(so).is_some() || ["true", "false"].iter().any(|x| so.eq_ignore_ascii_case(x)));
            if la_so {
                // pandas có thể đọc cả cột thành số: chuỗi ra cùng chữ thì không sao
                let doi = match py::so_nguyen(so) {
                    Some(n) if (0..SO_CHAC).contains(&n) => Some(n.to_string()),
                    Some(_) => None,
                    None => py::float(so).filter(|x| x.is_finite()).map(|x| text(&py::repr(x))),
                };
                if doi.as_deref() != Some(t.as_str()) {
                    return nhuong("ô Bước 1 dạng số");
                }
            }
            t
        }
        Some(O::Nguyen(n)) if (0..SO_CHAC).contains(n) => n.to_string(),
        Some(O::Nguyen(_)) => return nhuong("ô Bước 1 số âm / quá lớn"),
        Some(O::Thuc(x)) if x.is_finite() => text(&py::repr(*x)),
        Some(o @ (O::Dung(_) | O::Ngay(_))) => text(&o.str()),
        Some(O::Thuc(_)) => return nhuong("ô Bước 1 không phải số hữu hạn"),
    };
    Ok(py::nfc(&s).into_owned())
}

/// Cột đầu tiên có tên `ten` ở dòng tên cột (dòng 2).
fn cot(sh: &Sheet, ten: &str) -> Option<u32> {
    let (_, cac) = sh.cac_hang().iter().find(|h| h.0 == 2)?;
    cac.iter().find(|(_, o)| matches!(o, O::Chu(s) if s == ten)).map(|x| x.0)
}

/// `nap_gd1(path)` → {Mã tờ-thửa: dòng}
fn nap_gd1(f: &Path) -> Kq<J> {
    let mut so = bang_tinh::mo(f).or_else(|_| nhuong("không mở được danh sách phân loại Bước 1"))?;
    let co = so.ten_sheet();
    let mut ra: ThuTu<Tu> = ThuTu::default();
    for ten in SHEET.iter().chain([&SHEET_RA_SOAT]) {
        if !co.iter().any(|x| x == ten) {
            continue;
        }
        let sh = so.sheet(ten).or_else(|_| nhuong("không đọc được sheet Bước 1"))?;
        match sh.pham_vi().0 {
            0 => continue,
            1 => return nhuong("sheet Bước 1 chỉ có một dòng"),
            _ => {}
        }
        let cot_cua: Vec<Option<u32>> = COT_GD1.iter().map(|c| cot(&sh, c)).collect();
        let c_khoa = cot(&sh, "Mã tờ-thửa");
        let c_ly_do = cot(&sh, "Lý do");
        for (r, o) in sh.cac_hang().iter().filter(|h| h.0 > 2) {
            if o.iter().all(|x| matches!(&x.1, O::Chu(s) if NA.contains(&s.as_str()))) {
                continue;
            }
            let khoa = chuan_so(c_khoa.and_then(|c| sh.o(*r, c)))?;
            if *ten == SHEET_RA_SOAT {
                if ra.lay(&khoa).is_some() {
                    let ly_do = chuan_so(c_ly_do.and_then(|c| sh.o(*r, c)))?;
                    if let Some(x) = ra.cac.iter_mut().find(|x| x.0 == khoa) {
                        x.1.dat("Lý do rà soát", ly_do);
                    }
                }
                continue;
            }
            if khoa.is_empty() || ra.lay(&khoa).is_some() {
                continue;
            }
            let mut rec = Tu::default();
            for (c, j) in COT_GD1.iter().zip(&cot_cua) {
                rec.dat(c, chuan_so(j.and_then(|j| sh.o(*r, j)))?);
            }
            rec.dat("Sheet nguồn", *ten);
            rec.dat("Lý do rà soát", "");
            ra.dat(&khoa, rec);
        }
    }
    Ok(J::Tu(Tu(ra.cac.into_iter().map(|(k, v)| (k, J::Tu(v))).collect())))
}

/// Chữ một ô nhật ký
fn o_nk<'a>(d: &'a loi::gia::Tu, k: &str) -> &'a str {
    d.lay(k).and_then(V::chu).unwrap_or_default()
}

fn tu_v(t: &loi::gia::Tu) -> Tu {
    Tu(t.0
        .iter()
        .map(|(k, v)| (k.to_string(), J::Chu(v.chu().unwrap_or_default().to_string())))
        .collect())
}

/// `trung_tam.ban_do.moi_nhat_theo_cot(nhat_ky)`
fn moi_nhat_theo_cot(nk: &[qc::Dong]) -> Kq<J> {
    let khong = |e: so_sach::Loi| Dung::Nhuong(format!("nhật ký quy chủ: {e}"));
    let mut out: ThuTu<Tu> = ThuTu::default();
    for (ma, d) in qc::moi_nhat(nk, None).map_err(khong)? {
        out.dat(&ma, tu_v(&d));
    }
    for (ma, d) in qc::ngoai_danh_sach(nk).map_err(khong)? {
        if out.lay(&ma).is_none() {
            let mut t = tu_v(&d);
            t.dat("TDP", "");
            t.dat("Phiên", "");
            t.dat("Sheet", NGOAI_DS);
            out.dat(&ma, t);
        }
    }
    for d in qc::theo_thoi_diem(nk).map_err(khong)? {
        let (ma, cot) = (o_nk(d, COT_MA), o_nk(d, "Cột"));
        let Some(x) = out.cac.iter_mut().find(|x| x.0 == ma) else {
            continue;
        };
        let ngoai = x.1.lay("Sheet").and_then(J::chu) == Some(NGOAI_DS);
        if COT_SUA.contains(&cot) && (o_nk(d, "Sheet") == NGOAI_DS) == ngoai {
            let mut luc = match x.1.lay("luc") {
                Some(J::Tu(t)) => t.clone(),
                _ => Tu::default(),
            };
            luc.dat(cot, o_nk(d, "Thời điểm"));
            x.1.dat("luc", luc);
        }
    }
    Ok(J::Tu(Tu(out.cac.into_iter().map(|(k, v)| (k, J::Tu(v))).collect())))
}

/// Bước 1 + quy chủ của `doc_may` (đọc lại sau khi kéo quy chủ về).
pub struct Buoc1 {
    pub phan_loai: Vec<J>,
    pub quy_chu: J,
}

/// Phần `phan_loai`, `quy_chu` của `doc_may`; lỗi đọc (bản Python ghi vào `loi` bằng câu của pandas / openpyxl) → nhường.
pub fn buoc_1(dd: &CuaDiaBan) -> Kq<Buoc1> {
    let mut phan_loai = Vec::new();
    for (tdp, cac) in list_tdp(&dd.dot)? {
        let Some(p) = cac.first() else { continue };
        let td = thu_muc_dot(p, &dd.dot).or_else(|_| nhuong("tên phiên lạ"))?;
        let luc = match tep::json(&td.phan_loai.join("phan_loai.json")) {
            Some(J::Tu(t)) => J::str_hoac(t.lay("thoi_gian")),
            _ => String::new(),
        };
        let mut d = Tu::default();
        d.dat("tdp", tdp);
        d.dat("phien", p.as_str());
        d.dat("luc", luc);
        d.dat("dong", nap_gd1(&td.phan_loai.join(PHAN_LOAI_FILE))?);
        phan_loai.push(J::Tu(d));
    }
    let nk = qc::doc_nhat_ky(&dd.ban_do_nhat_ky).or_else(|e| nhuong(format!("nhật ký quy chủ: {e}")))?;
    Ok(Buoc1 {
        phan_loai,
        quy_chu: moi_nhat_theo_cot(&nk)?,
    })
}

/// Một bộ của `doc_may`: mục gửi (không có 'to') và các tờ {số tờ: file}.
pub struct Bo {
    pub tu: Tu,
    pub to: Vec<(String, PathBuf)>,
}

pub struct BanDo {
    pub chinh: J,
    pub bo: Vec<Bo>,
    pub to: Vec<To>,
    pub b1: Buoc1,
}

/// `doc_may(goc, ma)` + đóng gói mọi tờ.
pub fn doc_may(dd: &CuaDiaBan) -> Kq<BanDo> {
    let cfg = khai_bao::doc_bo_ban_do(&dd.ban_do);
    let mut bo = Vec::new();
    let mut to = Vec::new();
    for (m, b) in cfg.lay("bo").and_then(J::tu).map(|t| &t.0[..]).unwrap_or_default() {
        let thu_muc = thu_muc_bo_ban_do(m, &dd.input_ban_do, &dd.ban_do).json;
        let mut cac: Vec<PathBuf> = if thu_muc.is_dir() {
            tep::con(&thu_muc)
                .unwrap_or_default()
                .into_iter()
                .filter(|p| tep::co_duoi(&tep::ten(p), ".json"))
                .collect()
        } else {
            Vec::new()
        };
        cac.sort_by_cached_key(|p| tep::khoa_sap(p));
        // {f.stem: f}: hai file cùng stem (khác hoa thường) thì file sau thắng, giữ chỗ file trước
        let mut theo: ThuTu<PathBuf> = ThuTu::default();
        for f in cac {
            theo.dat(tep::than(&tep::ten(&f)), f);
        }
        let mut t = Tu::default();
        t.dat("ma", m.as_str());
        t.dat("ten", b.lay("ten").cloned().unwrap_or_default());
        t.dat("mau", b.lay("mau").cloned().unwrap_or_default());
        if let Some(x) = b.lay("xa_cu") {
            t.dat("xa_cu", x.clone());
        }
        for (so_to, f) in &theo.cac {
            let Ok(nd) = fs::read(f) else {
                return nhuong("không đọc được tờ");
            };
            let Ok(s) = std::str::from_utf8(&nd) else {
                return nhuong("tờ không phải UTF-8");
            };
            let Ok(tj) = json::doc(s) else { return nhuong("tờ JSON hỏng") };
            let (sha, nen, goc) = dong_goi(&tj)?;
            to.push(To {
                bo: m.clone(),
                so_to: so_to.clone(),
                sha,
                nen,
                goc,
            });
        }
        bo.push(Bo { tu: t, to: theo.cac });
    }
    if co_so_la(&cfg) {
        return nhuong("số NaN trong bo_ban_do.json");
    }
    Ok(BanDo {
        chinh: cfg.lay("chinh").cloned().unwrap_or_default(),
        bo,
        to,
        b1: buoc_1(dd)?,
    })
}

// ---------------------------------------------------------------- kéo quy chủ về
/// Giá trị JSON của máy chủ → ô nhật ký (`_chu(v)`); dạng lạ → nhường.
fn v_cua(v: Option<&J>) -> Kq<V> {
    Ok(match v {
        None | Some(J::Rong) => V::Rong,
        Some(J::Chu(s)) => V::Chu(s.clone()),
        Some(J::Nguyen(n)) => V::So(*n),
        Some(J::Thuc(x)) => V::Thuc(*x),
        Some(J::Dung(b)) => V::Dung(*b),
        Some(_) => return nhuong("giá trị quy chủ trên máy chủ lạ"),
    })
}

/// `BDT.dong_nhat_ky_tu_may_chu(ds, nhat_ky)`
pub fn dong_tu_may_chu(ds: &[J], nk: &[qc::Dong]) -> Kq<Vec<loi::gia::Tu>> {
    let khong = |e: so_sach::Loi| Dung::Nhuong(format!("nhật ký quy chủ: {e}"));
    let da_co: std::collections::HashSet<(String, String, String, String)> = nk
        .iter()
        .map(|d| {
            let s = |k: &str| o_nk(d, k).to_string();
            (s(COT_MA), s("Cột"), s("Mới"), s("Thời điểm"))
        })
        .collect();
    let hien = qc::moi_nhat(nk, None).map_err(khong)?;
    let hien_ngoai = qc::ngoai_danh_sach(nk).map_err(khong)?;
    let mut ra = Vec::new();
    for r in ds {
        let J::Tu(r) = r else {
            return nhuong("quy chủ trên máy chủ lạ");
        };
        let ma = match r.lay("ma") {
            Some(J::Chu(s)) => s.clone(),
            _ => return nhuong("mã quy chủ trên máy chủ lạ"),
        };
        let g = match r.lay("gia_tri").filter(|v| v.co()) {
            None => Tu::default(),
            Some(J::Tu(t)) => t.clone(),
            Some(_) => return nhuong("quy chủ trên máy chủ lạ"),
        };
        let ngoai = g.lay("Sheet").and_then(J::chu) == Some(NGOAI_DS);
        let nguon = if ngoai { &hien_ngoai } else { &hien };
        let cu = nguon.iter().find(|x| x.0 == ma).map(|x| &x.1);
        let mut luc: Vec<(String, String)> = Vec::new();
        match g.lay("luc").filter(|v| v.co()) {
            None => {}
            Some(J::Tu(t)) => {
                for (k, v) in &t.0 {
                    let J::Chu(v) = v else { return nhuong("lúc sửa quy chủ lạ") };
                    luc.push((k.clone(), v.clone()));
                }
            }
            Some(_) => return nhuong("lúc sửa quy chủ lạ"),
        }
        luc.sort_by(|a, b| a.1.cmp(&b.1));
        for (cot, l) in luc {
            let Some(moi) = g.lay(&cot) else { continue };
            if !qc_cot(&cot) {
                continue;
            }
            let J::Chu(moi_s) = moi else {
                return nhuong("quy chủ trên máy chủ không phải chữ");
            };
            if da_co.contains(&(ma.clone(), cot.clone(), moi_s.clone(), l.clone())) {
                continue;
            }
            let nguoi = J::str_hoac(r.lay("nguoi"));
            let may = if nguoi.is_empty() {
                "Máy chủ trung tâm".to_string()
            } else {
                format!("Máy chủ trung tâm · {nguoi}")
            };
            let cu_v = cu.and_then(|t| t.lay(&cot)).cloned().unwrap_or_else(|| V::from(""));
            let mut d = loi::gia::Tu::default();
            for (k, v) in [
                ("Thời điểm", V::Chu(l.clone())),
                ("Máy", V::Chu(may)),
                ("TDP", v_cua(Some(g.lay("TDP").unwrap_or(&J::Chu(String::new()))))?),
                ("Phiên", v_cua(Some(g.lay("Phiên").unwrap_or(&J::Chu(String::new()))))?),
                ("Sheet", v_cua(Some(g.lay("Sheet").unwrap_or(&J::Chu(String::new()))))?),
                (COT_MA, V::Chu(ma.clone())),
                ("Cột", V::Chu(cot.clone())),
                ("Cũ", cu_v),
                ("Mới", V::Chu(moi_s.clone())),
            ] {
                d.0.push((k.into(), v));
            }
            ra.push(d);
        }
    }
    Ok(ra)
}

/// cột quy chủ giữ trên máy chủ (`COT_QUY_CHU` = quy_chu.COT_SUA)
fn qc_cot(c: &str) -> bool {
    COT_SUA.contains(&c)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn gzip_mo_lai_duoc() {
        let b = br#"{"to":"5","loi":"","thua":[]}"#;
        let n = gzip(b).unwrap_or_default();
        assert_eq!(n.get(..10), Some(&[0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 0xff][..]));
        let mut d = flate2::read::GzDecoder::new(&n[..]);
        let mut ra = Vec::new();
        assert!(std::io::Read::read_to_end(&mut d, &mut ra).is_ok());
        assert_eq!(ra, b);
    }

    #[test]
    fn chuan_so_nhu_pandas() {
        let c = |o: O| chuan_so(Some(&o)).ok();
        assert_eq!(c(O::Nguyen(12)).as_deref(), Some("12"));
        assert_eq!(c(O::Thuc(86.3)).as_deref(), Some("86.3"));
        assert_eq!(c(O::Chu("12".into())).as_deref(), Some("12"));
        assert_eq!(c(O::Chu("NA".into())).as_deref(), Some(""));
        assert_eq!(c(O::Chu("012".into())), None);
        assert_eq!(c(O::Chu(" Nguyễn Văn A ".into())).as_deref(), Some("Nguyễn Văn A"));
    }

    #[test]
    fn dong_goi_to_gon() {
        let tj =
            json::doc(r#"{"to": 5, "nguon": "a.dgn", "thua": [{"so_thua": "1", "x": 2, "chu": "A"}], "loi": null}"#).unwrap_or_default();
        let (sha, _, goc) = dong_goi(&tj).unwrap_or_else(|_| (String::new(), Vec::new(), J::Rong));
        assert_eq!(sha, sha256(br#"{"to":5,"loi":"","thua":[{"so_thua":"1","chu":"A"}],"xu_dong":[]}"#));
        assert_eq!(goc.lay("nguon"), Some(&J::from("a.dgn")));
    }
}
