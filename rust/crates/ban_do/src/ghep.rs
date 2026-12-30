//! Ghép nhãn chữ vào đa giác thửa: số thửa, loại đất, diện tích, chủ, địa chỉ (scripts/ban_do/ghep.py). Cùng thứ tự duyệt, cùng cách
//! chọn khi hòa (phần tử đầu của `min` / `max`, `sorted` ổn định) và cùng phép tính số thực với bản Python.

use std::cmp::Ordering;
use std::collections::{HashMap, HashSet};
use std::sync::LazyLock;

use loi::hinh_hoc::{diem_trong_da_giac, dien_tich, dung_da_giac, khung_bao};
use loi::nhan::{LoaiNhan, Nhan, giai_ma_texts, phan_loai, tach_dong};
use loi::py;
use regex::Regex;

use crate::loi::{Kq, khong_chac};
use crate::tho::{Chu, Diem, Doan};
use crate::toan::{dist, hypot};

static DIA_CHI: LazyLock<Option<Regex>> =
    LazyLock::new(|| Regex::new(r"(?i)^(?:thôn|tdp|tổ|khu|phố|xóm|xã|phường|thị trấn|tt\.|ấp|làng)\b").ok());
static KHONG_PHAI_CHU: LazyLock<Option<Regex>> = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:đường|đg\.|tl\.?|ql\.?|ao|hồ|mương|rãnh|kênh|sông|ngòi|suối|ngõ|tim đường|sửa ranh|tách thửa|gộp thửa)\b").ok()
});
/// Tên thôn / xã (để loại khỏi tên xứ đồng): cố ý KHÔNG gồm khu / tổ / phố — tên xứ đồng có thể mở đầu bằng "Khu"
/// ("Khu Sau Làng" ở Cẩm Lý). "Xóm" vẫn loại (tên xóm, không phải tên đồng).
static THON: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"(?i)^(?:thôn|tdp|xã|phường|thị trấn|tt\.|ấp|làng|xóm)\b").ok());
static SO: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"\d+").ok());

/// Level mang tên + ranh xứ đồng (phân tích 12/12/2026, docs/phan-tich-level-ban-do-viet-yen.md).
/// ĐIỀN SAU khi có bảng phân tích 4 bộ Việt Yên — rỗng = chưa trích xứ đồng.
pub const LEVEL_XU_DONG: &[&str] = &[];

const LECH_DIEN_TICH_M2: f64 = 1.0;
const LECH_DIEN_TICH_TY_LE: f64 = 0.01;
/// m: nhãn diện tích cách số thửa tối đa từng này (cùng level) thì coi là của số đó
const GAN_NHAN_DT: f64 = 10.0;
/// đa giác nhiều số: số có diện tích nhãn lệch diện tích tính ≤ 2 % thì chọn số đó
const KHOP_CHON_SO: f64 = 0.02;
/// m: nhãn diện tích nằm trên số thửa tính xa thêm từng này
const PHAT_NHAN_TREN: f64 = 5.0;
/// m: nhãn đặt nhờ cách thửa không số tối đa từng này thì xét ghép
const XA_DAT_NHO: f64 = 30.0;

/// Một thửa: khóa và thứ tự khóa như dict của bản Python (`wgs84`, `tam` thêm ở `xu_ly`).
#[derive(Clone, Debug, PartialEq)]
pub struct Thua {
    pub so_thua: Option<i64>,
    pub so_khac: Vec<i64>,
    pub ma_loai_dat: String,
    pub dien_tich: Option<f64>,
    pub dien_tich_tinh: f64,
    pub chu: String,
    pub dia_chi: String,
    pub ghi_chu: String,
    pub vn2000: Vec<Diem>,
    pub canh_bao: String,
    pub wgs84: Vec<Diem>,
    pub tam: Option<Diem>,
}

/// Một xứ đồng: tên, điểm chèn nhãn, đa giác ranh (VN-2000; `xu_ly` đổi sang WGS84).
#[derive(Clone, Debug, PartialEq)]
pub struct XuDong {
    pub ten: String,
    pub tam: Diem,
    pub ranh: Option<Vec<Diem>>,
}

/// Thống kê của `ghep`, thứ tự khóa như bản Python.
#[derive(Clone, Debug, PartialEq, Default)]
pub struct ThongKe {
    pub so_da_giac: usize,
    pub co_so_thua: usize,
    pub trung_so_thua: Vec<i64>,
    /// level → số nhãn ngoài đa giác (thứ tự gặp)
    pub nhan_ngoai_da_giac: Vec<(String, usize)>,
    pub level_so_thua: Option<String>,
    pub ghep_nhan_dat_nho: usize,
    /// số tờ cũ đầu node kiểu cũ (khóa chỉ có khi khác số tờ xuất)
    pub so_to_cu_trong_node: Option<i64>,
}

/// Nhãn của một đa giác, theo loại: (giá trị, level, là dòng đầu text node)
#[derive(Default)]
struct Gom<'a> {
    so: Vec<(i64, &'a str, bool)>,
    dien_tich: Vec<(f64, &'a str, bool)>,
    loai_dat: Vec<(String, &'a str, bool)>,
    ten: Vec<(String, &'a str, bool)>,
    /// vị trí số thửa / diện tích: (giá trị, level, x, y)
    vt_so: Vec<(i64, &'a str, f64, f64)>,
    vt_dt: Vec<(f64, &'a str, f64, f64)>,
    /// cặp số–diện tích trong cùng text node: (số thửa, diện tích)
    cap_node: Vec<(i64, f64)>,
}

/// Nhãn số thửa của tờ (cả ngoài đa giác)
struct NhanSo<'a> {
    so: i64,
    level: &'a str,
    x: f64,
    y: f64,
    dien_tich: Option<f64>,
    loai_dat: Option<String>,
}

fn so_sanh(a: f64, b: f64) -> Ordering {
    a.partial_cmp(&b).unwrap_or(Ordering::Equal)
}

/// `0 if y2 < y else PHAT_NHAN_TREN`
fn phat(y2: f64, y: f64) -> f64 {
    if y2 < y { 0.0 } else { PHAT_NHAN_TREN }
}

/// `_chon_theo_dien_tich`
fn chon_theo_dien_tich(ung_vien: &HashSet<i64>, g: &Gom, dt_tinh: f64, chu_dao: Option<&str>) -> Option<i64> {
    let so: Vec<(i64, f64, f64)> = g
        .vt_so
        .iter()
        .filter(|&&(v, lv, _, _)| ung_vien.contains(&v) && Some(lv) == chu_dao)
        .map(|&(v, _, x, y)| (v, x, y))
        .collect();
    let mut tot: Option<(f64, i64)> = None;
    for &(a, lv2, x2, y2) in &g.vt_dt {
        if Some(lv2) != chu_dao || a == 0.0 || so.is_empty() {
            continue;
        }
        // min((khoảng cách + phạt, số)): phần tử đầu khi bằng
        let mut gan: Option<(f64, i64)> = None;
        for &(v, x, y) in &so {
            let d = dist([x, y], [x2, y2]) + phat(y2, y);
            if gan.is_none_or(|(d0, v0)| so_sanh(d, d0).then(v.cmp(&v0)) == Ordering::Less) {
                gan = Some((d, v));
            }
        }
        let Some((d, v)) = gan else { continue };
        if d <= GAN_NHAN_DT {
            let lech = (a - dt_tinh).abs() / a;
            if lech <= KHOP_CHON_SO && tot.is_none_or(|(l, _)| lech < l) {
                tot = Some((lech, v));
            }
        }
    }
    if let Some(t) = tot {
        return Some(t.1);
    }
    // 16/12/2026 (Hồng Thái tờ 27 = tờ 345): cặp số–diện tích trong CÙNG text node là bằng chứng chắc nhất
    // (không phụ thuộc level/khoảng cách), chỉ khi khớp duy nhất tốt nhất để không đoán khi hai số cùng khớp.
    let mut khop: Vec<(f64, i64)> = g
        .cap_node
        .iter()
        .filter(|&&(v, a)| ung_vien.contains(&v) && a != 0.0 && (a - dt_tinh).abs() / a <= KHOP_CHON_SO)
        .map(|&(v, a)| ((a - dt_tinh).abs() / a, v))
        .collect();
    khop.sort_by(|x, y| so_sanh(x.0, y.0).then(x.1.cmp(&y.1)));
    if !khop.is_empty() && (khop.len() == 1 || khop[0].0 < khop[1].0 || khop[0].1 == khop[1].1) {
        return Some(khop[0].1);
    }
    // Nhãn rời: cặp số–diện tích cùng level với nhau (không nhất thiết level chủ đạo), ghép 1–1 theo khoảng
    // cách và chỉ nhận khi một số khớp duy nhất tốt nhất.
    let mut khop: Vec<(f64, i64)> = Vec::new();
    for &(a, lv2, x2, y2) in &g.vt_dt {
        let cung: Vec<(i64, f64, f64)> = g
            .vt_so
            .iter()
            .filter(|&&(v, lv, _, _)| ung_vien.contains(&v) && lv == lv2)
            .map(|&(v, _, x, y)| (v, x, y))
            .collect();
        if a == 0.0 || cung.is_empty() {
            continue;
        }
        let mut gan: Option<(f64, i64)> = None;
        for &(v, x, y) in &cung {
            let d = dist([x, y], [x2, y2]) + phat(y2, y);
            if gan.is_none_or(|(d0, v0)| so_sanh(d, d0).then(v.cmp(&v0)) == Ordering::Less) {
                gan = Some((d, v));
            }
        }
        if let Some((d, v)) = gan
            && d <= GAN_NHAN_DT
            && (a - dt_tinh).abs() / a <= KHOP_CHON_SO
        {
            khop.push(((a - dt_tinh).abs() / a, v));
        }
    }
    khop.sort_by(|x, y| so_sanh(x.0, y.0).then(x.1.cmp(&y.1)));
    if !khop.is_empty() && (khop.len() == 1 || khop[0].0 < khop[1].0 || khop[0].1 == khop[1].1) {
        return Some(khop[0].1);
    }
    None
}

/// `_tim_da_giac`: đa giác NHỎ NHẤT chứa điểm
fn tim_da_giac(p: Diem, da_giac: &[Vec<Diem>], khung: &[[f64; 4]], dt: &[f64]) -> Option<usize> {
    let mut tot: Option<usize> = None;
    for (i, pts) in da_giac.iter().enumerate() {
        let k = khung[i];
        if k[0] <= p[0] && p[0] <= k[2] && k[1] <= p[1] && p[1] <= k[3] && diem_trong_da_giac(p, pts) && tot.is_none_or(|j| dt[i] < dt[j]) {
            tot = Some(i);
        }
    }
    tot
}

/// `hinh_hoc._distance_segment(p, a, b)[0]`
fn khoang_cach_doan(p: Diem, a: Diem, b: Diem) -> f64 {
    let ([ax, ay], [bx, by]) = (a, b);
    let (dx, dy) = (bx - ax, by - ay);
    let l2 = dx * dx + dy * dy;
    let t = if l2 == 0.0 {
        0.0
    } else {
        let v = ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2;
        let v = if v < 1.0 { v } else { 1.0 }; // min(1.0, v)
        if v > 0.0 { v } else { 0.0 } // max(0.0, …)
    };
    hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))
}

/// `_cach_thua`: khoảng cách từ điểm tới thửa (0 nếu nằm trong)
fn cach_thua(p: Diem, pts: &[Diem]) -> f64 {
    if diem_trong_da_giac(p, pts) {
        return 0.0;
    }
    let mut nho = f64::INFINITY;
    for (i, &a) in pts.iter().enumerate() {
        let b = pts[(i + 1) % pts.len()];
        let d = khoang_cach_doan(p, a, b);
        if i == 0 || d < nho {
            nho = d;
        }
    }
    nho
}

fn noi(ds: impl IntoIterator<Item = String>) -> String {
    ds.into_iter().filter(|c| !c.is_empty()).collect::<Vec<_>>().join("; ")
}

fn ds_so(ds: &[i64]) -> String {
    format!("[{}]", ds.iter().map(i64::to_string).collect::<Vec<_>>().join(", "))
}

/// `_so_trong`: 'nhiều số thửa trong một thửa: [3, 5]' → [3, 5]
fn so_trong(c: &str) -> Kq<Vec<i64>> {
    let Some(re) = SO.as_ref() else {
        return khong_chac("mẫu số không dựng được");
    };
    let sau = c.split_once(':').map_or("", |x| x.1);
    re.find_iter(sau)
        .map(|m| py::so_nguyen(m.as_str()).ok_or(crate::Loi::KhongChac("số quá lớn")))
        .collect()
}

/// `_ghep_nhan_dat_nho`: thửa nhỏ có nhãn đặt nhờ → số thửa ghép được
fn ghep_nhan_dat_nho(
    thua: &mut [Thua],
    nhan_so: &[NhanSo],
    nhan_dt: &[(f64, &str, f64, f64)],
    chu_dao: Option<&str>,
    so_to: i64,
) -> Kq<usize> {
    let Some(chu_dao) = chu_dao else { return Ok(0) };
    let da_co: HashSet<i64> = thua.iter().filter_map(|t| t.so_thua).collect();
    let trong: Vec<usize> = (0..thua.len()).filter(|&i| thua[i].so_thua.is_none()).collect();
    if trong.is_empty() {
        return Ok(0);
    }
    let mut cap: Vec<(f64, usize, usize, f64)> = Vec::new();
    let dt_level: Vec<&(f64, &str, f64, f64)> = nhan_dt.iter().filter(|d| d.1 == chu_dao).collect();
    for (k, n) in nhan_so.iter().enumerate() {
        if n.level != chu_dao || da_co.contains(&n.so) || n.so == 0 || n.so == so_to {
            continue;
        }
        let a = match n.dien_tich {
            Some(a) => Some(a),
            None => {
                let mut gan: Option<(f64, f64)> = None;
                for &&(v, _, x, y) in &dt_level {
                    let d = dist([n.x, n.y], [x, y]) + phat(y, n.y);
                    if gan.is_none_or(|(d0, v0)| so_sanh(d, d0).then(so_sanh(v, v0)) == Ordering::Less) {
                        gan = Some((d, v));
                    }
                }
                gan.filter(|g| g.0 <= GAN_NHAN_DT).map(|g| g.1)
            }
        };
        let Some(a) = a.filter(|&a| a != 0.0) else { continue };
        for &i in &trong {
            let t = &thua[i];
            if (t.dien_tich_tinh - a).abs() <= LECH_DIEN_TICH_M2.max(KHOP_CHON_SO * a) {
                let d = cach_thua([n.x, n.y], &t.vn2000);
                if d <= XA_DAT_NHO {
                    cap.push((d, k, i, a));
                }
            }
        }
    }
    cap.sort_by(|x, y| so_sanh(x.0, y.0).then(x.1.cmp(&y.1)).then(x.2.cmp(&y.2)).then(so_sanh(x.3, y.3)));
    let (mut dung_so, mut dung_thua, mut n_ghep) = (HashSet::new(), HashSet::new(), 0);
    for (d, k, i, a) in cap {
        let n = &nhan_so[k];
        if dung_so.contains(&n.so) || dung_thua.contains(&i) {
            continue;
        }
        dung_so.insert(n.so);
        dung_thua.insert(i);
        let t = &mut thua[i];
        t.so_thua = Some(n.so);
        t.dien_tich = Some(a);
        if t.ma_loai_dat.is_empty() {
            t.ma_loai_dat = n.loai_dat.clone().unwrap_or_default();
        }
        let mut cb: Vec<String> = t
            .canh_bao
            .split("; ")
            .filter(|c| *c != "không có số thửa" && !c.starts_with("diện tích nhãn"))
            .map(str::to_string)
            .collect();
        cb.push(if d == 0.0 {
            String::new()
        } else {
            format!("số thửa lấy từ nhãn đặt ngoài thửa (cách {d:.0} m)")
        });
        t.canh_bao = noi(cb);
        n_ghep += 1;
    }
    for t in thua.iter_mut() {
        if t.so_khac.iter().any(|v| dung_so.contains(v)) {
            t.so_khac.retain(|v| !dung_so.contains(v));
            let mut cb = Vec::new();
            if !t.canh_bao.is_empty() {
                for c in t.canh_bao.split("; ") {
                    if let Some(dau_cau) = ["nhiều số thửa trong một thửa: ", "nhiều số thửa chưa chọn được theo diện tích: "]
                        .into_iter()
                        .find(|d| c.starts_with(d))
                    {
                        let con: Vec<i64> = so_trong(c)?.into_iter().filter(|v| !dung_so.contains(v)).collect();
                        cb.push(if con.len() > 1 {
                            format!("{dau_cau}{}", ds_so(&con))
                        } else {
                            String::new()
                        });
                    } else {
                        cb.push(c.to_string());
                    }
                }
            }
            t.canh_bao = noi(cb);
        }
    }
    Ok(n_ghep)
}

/// `ghep(da_giac, texts, ma_loai_dat, so_to, tong_so_thua)` → (thửa, thống kê)
pub fn ghep(
    da_giac: &[Vec<Diem>],
    texts: &[Chu],
    ma_loai_dat: &HashSet<String>,
    so_to: i64,
    tong_so_thua: Option<i64>,
) -> Kq<(Vec<Thua>, ThongKe)> {
    let (Some(re_dia_chi), Some(re_khong_chu)) = (DIA_CHI.as_ref(), KHONG_PHAI_CHU.as_ref()) else {
        return khong_chac("mẫu nhãn không dựng được");
    };
    let khung: Vec<[f64; 4]> = da_giac.iter().map(|p| khung_bao(p)).collect::<loi::Kq<_>>()?;
    let dt: Vec<f64> = da_giac.iter().map(|p| dien_tich(p).abs()).collect();
    let mut gom: Vec<Gom> = da_giac.iter().map(|_| Gom::default()).collect();
    let mut nhan_ngoai: Vec<(String, usize)> = Vec::new();
    let mut nhan_so: Vec<NhanSo> = Vec::new();
    let mut nhan_dt: Vec<(f64, &str, f64, f64)> = Vec::new();
    let nhan: Vec<Nhan> = texts
        .iter()
        .map(|t| Nhan {
            level: Some(t.level.clone()),
            lines: t.lines.clone(),
        })
        .collect();
    let giai = giai_ma_texts(&nhan);
    // Số tờ CŨ đứng đầu node kiểu cũ [tờ cũ, thửa, …] khi số tờ xuất là số tờ MỚI (Bích Động tờ 100,
    // 16/12/2026 #1115): đầu node lặp ở đa số node mà dòng hai gần như không trùng thì đầu node là số tờ.
    // Ngưỡng cao để không đoán: ≥10 node, ≥1/2 số node hai dòng đầu là số, ≥80 % dòng hai khác nhau.
    let cap_dau: Vec<(i64, i64)> = giai
        .iter()
        .filter_map(|lines| {
            let p: Vec<LoaiNhan> = tach_dong(lines).iter().map(|d| phan_loai(d, ma_loai_dat)).collect();
            match p.as_slice() {
                [LoaiNhan::So(a), LoaiNhan::So(b), ..] => Some((*a, *b)),
                _ => None,
            }
        })
        .collect();
    let mut so_to_cu: Option<i64> = None;
    if !cap_dau.is_empty() {
        // Counter.most_common(1): hòa → gặp trước
        let mut dem: Vec<(i64, usize)> = Vec::new();
        for &(d, _) in &cap_dau {
            match dem.iter_mut().find(|x| x.0 == d) {
                Some(x) => x.1 += 1,
                None => dem.push((d, 1)),
            }
        }
        let (dau, n_dau) = dem.into_iter().fold((0, 0), |tot, x| if x.1 > tot.1 { x } else { tot });
        let hai: Vec<i64> = cap_dau.iter().filter(|x| x.0 == dau).map(|x| x.1).collect();
        let khac: HashSet<i64> = hai.iter().copied().collect();
        if n_dau >= 10 && n_dau * 2 >= cap_dau.len() && khac.len() * 5 >= n_dau * 4 {
            so_to_cu = Some(dau);
        }
    }
    for (t, lines) in texts.iter().zip(&giai) {
        let lv = t.level.as_str();
        let i = tim_da_giac([t.x, t.y], da_giac, &khung, &dt);
        let dong: Vec<String> = tach_dong(lines).iter().map(|d| py::nfc(d).into_owned()).collect();
        let la_node = lines.len() > 1 || dong.len() > 1;
        let mut pl: Vec<LoaiNhan> = dong.iter().map(|d| phan_loai(d, ma_loai_dat)).collect();
        if la_node
            && pl.len() > 1
            && matches!(pl[0], LoaiNhan::So(v) if v == so_to || Some(v) == so_to_cu)
            && matches!(pl[1], LoaiNhan::So(_))
        {
            pl.remove(0);
        }
        if i.is_none() && (lines.len() > 1 || pl.iter().any(|l| matches!(l, LoaiNhan::So(_)))) {
            match nhan_ngoai.iter_mut().find(|(l, _)| l == lv) {
                Some((_, n)) => *n += 1,
                None => nhan_ngoai.push((lv.to_string(), 1)),
            }
        }
        let (mut truoc_so, mut cua_dt, mut cua_ld) = (false, None::<f64>, None::<String>);
        for (j, l) in pl.iter().enumerate() {
            #[allow(clippy::cast_precision_loss)] // số thửa tối đa 5 chữ số
            let l = match l {
                LoaiNhan::So(v) if j == 1 && truoc_so => LoaiNhan::DienTich(*v as f64),
                x => x.clone(),
            };
            let dau = la_node && j == 0;
            if let Some(i) = i {
                let g = &mut gom[i];
                match &l {
                    LoaiNhan::So(v) => {
                        g.so.push((*v, lv, dau));
                        g.vt_so.push((*v, lv, t.x, t.y));
                    }
                    LoaiNhan::DienTich(v) => {
                        g.dien_tich.push((*v, lv, dau));
                        g.vt_dt.push((*v, lv, t.x, t.y));
                    }
                    LoaiNhan::LoaiDat(s) => g.loai_dat.push((s.clone(), lv, dau)),
                    LoaiNhan::Ten(s) => g.ten.push((s.clone(), lv, dau)),
                    LoaiNhan::Khong => {}
                }
            }
            match &l {
                LoaiNhan::DienTich(v) if j > 0 => {
                    cua_dt.get_or_insert(*v);
                }
                LoaiNhan::LoaiDat(s) if j > 0 => {
                    cua_ld.get_or_insert_with(|| s.clone());
                }
                _ => {}
            }
            truoc_so = matches!(l, LoaiNhan::So(_));
        }
        if let (Some(i), Some(LoaiNhan::So(v)), Some(a)) = (i, pl.first(), cua_dt)
            && *v != 0
            && a != 0.0
        {
            gom[i].cap_node.push((*v, a));
        }
        match pl.first() {
            Some(LoaiNhan::So(v)) if *v != 0 => nhan_so.push(NhanSo {
                so: *v,
                level: lv,
                x: t.x,
                y: t.y,
                dien_tich: cua_dt,
                loai_dat: cua_ld,
            }),
            Some(LoaiNhan::DienTich(v)) if !la_node => nhan_dt.push((*v, lv, t.x, t.y)),
            _ => {}
        }
    }
    // level chủ đạo: có số nguyên rơi vào nhiều đa giác nhất; hòa → trung vị số nhỏ hơn, rồi tên level
    let mut dem_level: HashMap<&str, usize> = HashMap::new();
    let mut so_cua: HashMap<&str, Vec<i64>> = HashMap::new();
    for g in &gom {
        let cac: HashSet<&str> =
            g.so.iter()
                .filter(|&&(v, _, _)| v != 0 && v != so_to && Some(v) != so_to_cu && tong_so_thua.is_none_or(|t| t == 0 || v <= t))
                .map(|x| x.1)
                .collect();
        for lv in cac {
            *dem_level.entry(lv).or_default() += 1;
        }
        for &(v, lv, _) in &g.so {
            so_cua.entry(lv).or_default().push(v);
        }
    }
    let mut chu_dao: Option<(std::cmp::Reverse<usize>, i64, &str)> = None;
    for (&lv, &n) in &dem_level {
        let mut s = so_cua.get(lv).cloned().unwrap_or_default();
        s.sort_unstable();
        let khoa = (std::cmp::Reverse(n), s.get(s.len() / 2).copied().unwrap_or(0), lv);
        if chu_dao.is_none_or(|c| khoa < c) {
            chu_dao = Some(khoa);
        }
    }
    let chu_dao: Option<&str> = chu_dao.map(|c| c.2);

    let mut thua = Vec::with_capacity(da_giac.len());
    for (pts, g) in da_giac.iter().zip(&gom) {
        let dt_tinh = dien_tich(pts).abs();
        let mut canh_bao: Vec<String> = Vec::new();
        // số thửa đánh từ 1: nhãn "0" (Minh Đức tờ 48 = 278, rà soát #1115: 278_0 → đúng 276) không phải số thửa
        let mut uu_tien: Vec<i64> = g.so.iter().filter(|x| x.2 && x.0 != 0).map(|x| x.0).collect();
        if uu_tien.is_empty() {
            let khac_to: Vec<i64> =
                g.so.iter()
                    .map(|x| x.0)
                    .filter(|&v| v != 0 && v != so_to && Some(v) != so_to_cu)
                    .collect();
            let tren: Vec<i64> =
                g.so.iter()
                    .filter(|x| Some(x.1) == chu_dao && khac_to.contains(&x.0))
                    .map(|x| x.0)
                    .collect();
            uu_tien = if !tren.is_empty() {
                tren
            } else if !khac_to.is_empty() {
                khac_to
            } else {
                g.so.iter().map(|x| x.0).filter(|&v| v != 0).collect()
            };
        }
        let mut so_thua = uu_tien.first().copied();
        let mut chon: HashSet<i64> = uu_tien.iter().copied().collect();
        chon.extend(
            g.so.iter()
                .filter(|x| Some(x.1) == chu_dao && x.0 != 0 && x.0 != so_to && Some(x.0) != so_to_cu)
                .map(|x| x.0),
        );
        let chon_dt = if chon.len() > 1 {
            chon_theo_dien_tich(&chon, g, dt_tinh, chu_dao)
        } else {
            None
        };
        if let Some(v) = chon_dt {
            so_thua = Some(v);
        }
        let mut so_khac: Vec<i64> =
            g.so.iter()
                .map(|x| x.0)
                .filter(|&v| Some(v) != so_thua && v != 0 && v != so_to && Some(v) != so_to_cu)
                .collect();
        so_khac.sort_unstable();
        so_khac.dedup();
        let mut uu: Vec<i64> = uu_tien;
        uu.sort_unstable();
        uu.dedup();
        if so_thua.is_none() {
            canh_bao.push("không có số thửa".into());
        } else if chon.len() > 1 && chon_dt.is_none() {
            // nhiều số mà diện tích không chọn được → số đang gán có thể là nhãn đặt nhờ của thửa bên cạnh
            let mut ds: Vec<i64> = chon.iter().copied().collect();
            ds.sort_unstable();
            canh_bao.push(format!("nhiều số thửa chưa chọn được theo diện tích: {}", ds_so(&ds)));
        } else if uu.len() > 1 {
            canh_bao.push(format!("nhiều số thửa trong một thửa: {}", ds_so(&uu)));
        }
        // min(dts, key=|v − dt_tinh|): phần tử đầu khi bằng
        let mut dien_tich_nhan: Option<f64> = None;
        for &(v, _, _) in &g.dien_tich {
            if dien_tich_nhan.is_none_or(|d| (v - dt_tinh).abs() < (d - dt_tinh).abs()) {
                dien_tich_nhan = Some(v);
            }
        }
        if let Some(d) = dien_tich_nhan {
            let lech = (d - dt_tinh).abs();
            let lon = if dt_tinh > d { dt_tinh } else { d }; // max(dien_tich, dt_tinh)
            if lech > LECH_DIEN_TICH_M2 && lech > LECH_DIEN_TICH_TY_LE * lon {
                canh_bao.push(format!("diện tích nhãn {} khác diện tích tính {dt_tinh:.1}", py::repr(d)));
            }
        }
        let mut lds: Vec<String> = Vec::new();
        for (v, _, _) in &g.loai_dat {
            if !lds.contains(v) {
                lds.push(v.clone());
            }
        }
        if lds.len() > 1 {
            canh_bao.push(format!("nhiều loại đất: {}", py::repr_ds(&lds)));
        }
        let (mut chu, mut dia_chi, mut ghi_chu) = (String::new(), String::new(), Vec::new());
        for (v, _, _) in &g.ten {
            if re_dia_chi.is_match(v) {
                if dia_chi.is_empty() {
                    dia_chi = v.clone();
                }
            } else if chu.is_empty() && !v.chars().any(py::la_d) && !re_khong_chu.is_match(v) && py::cat(v).contains(' ') {
                chu = v.clone();
            } else {
                ghi_chu.push(v.clone());
            }
        }
        thua.push(Thua {
            so_thua,
            so_khac,
            ma_loai_dat: lds.first().cloned().unwrap_or_default(),
            dien_tich: dien_tich_nhan,
            dien_tich_tinh: py::lam_tron(dt_tinh, 1),
            chu,
            dia_chi,
            ghi_chu: ghi_chu.join("; "),
            vn2000: pts.iter().map(|&[x, y]| [py::lam_tron(x, 3), py::lam_tron(y, 3)]).collect(),
            canh_bao: canh_bao.join("; "),
            wgs84: Vec::new(),
            tam: None,
        });
    }
    let dat_nho = ghep_nhan_dat_nho(&mut thua, &nhan_so, &nhan_dt, chu_dao, so_to)?;
    let mut dem_so: HashMap<i64, usize> = HashMap::new();
    for v in thua.iter().filter_map(|t| t.so_thua) {
        *dem_so.entry(v).or_default() += 1;
    }
    let mut trung: Vec<i64> = dem_so.iter().filter(|(_, n)| **n > 1).map(|(s, _)| *s).collect();
    trung.sort_unstable();
    for t in &mut thua {
        if let Some(s) = t.so_thua.filter(|s| trung.contains(s)) {
            t.canh_bao = noi([std::mem::take(&mut t.canh_bao), format!("trùng số thửa {s}")]);
        }
    }
    let tk = ThongKe {
        so_da_giac: da_giac.len(),
        co_so_thua: thua.iter().filter(|t| t.so_thua.is_some()).count(),
        trung_so_thua: trung,
        nhan_ngoai_da_giac: nhan_ngoai,
        level_so_thua: chu_dao.map(str::to_string),
        ghep_nhan_dat_nho: dat_nho,
        so_to_cu_trong_node: so_to_cu.filter(|&v| v != so_to),
    };
    Ok((thua, tk))
}

/// 'Level 45' / '45' → "45"; tên level không phải số → tên đã strip (như bản Python `_so_level`).
fn chuan_level(ten: &str) -> String {
    crate::xu_ly::so_level(ten).unwrap_or_else(|| ten.trim().to_string())
}

/// `xu_dong(texts, doan, ma_loai_dat, level_xu_dong)` — chữ + ranh xứ đồng của tờ (bản Python `ghep.field_lines`).
pub fn xu_dong(texts: &[Chu], doan: &[Doan], ma_loai_dat: &HashSet<String>, level_xu_dong: &[&str]) -> Kq<Vec<XuDong>> {
    let lv_xd: HashSet<String> = level_xu_dong.iter().map(|l| chuan_level(l)).collect();
    if lv_xd.is_empty() {
        return Ok(Vec::new());
    }
    let (Some(re_thon), Some(re_khong_chu)) = (THON.as_ref(), KHONG_PHAI_CHU.as_ref()) else {
        return khong_chac("mẫu không dựng được");
    };
    let nhan: Vec<Nhan> = texts
        .iter()
        .map(|t| Nhan {
            level: Some(t.level.clone()),
            lines: t.lines.clone(),
        })
        .collect();
    let giai = giai_ma_texts(&nhan);
    let mut ten_ds: Vec<(String, f64, f64)> = Vec::new();
    for (t, l) in texts.iter().zip(giai) {
        if !lv_xd.contains(&chuan_level(&t.level)) {
            continue;
        }
        let dong: Vec<String> = tach_dong(&l).iter().map(|d| py::nfc(d).into_owned()).collect();
        let ten = dong.join(" ").trim().to_string();
        if ten.is_empty() {
            continue;
        }
        if !matches!(phan_loai(&ten, ma_loai_dat), LoaiNhan::Ten(_)) {
            continue;
        }
        if re_thon.is_match(&ten) || re_khong_chu.is_match(&ten) {
            continue;
        }
        ten_ds.push((ten, t.x, t.y));
    }
    let net: Vec<Vec<Diem>> = doan
        .iter()
        .filter(|s| lv_xd.contains(&chuan_level(&s.level)) && s.pts.len() >= 2)
        .map(|s| s.pts.clone())
        .collect();
    let da_giac = if net.is_empty() {
        Vec::new()
    } else {
        dung_da_giac(&net, true)?.da_giac
    };
    let khung: Vec<[f64; 4]> = da_giac.iter().map(|p| khung_bao(p)).collect::<loi::Kq<_>>()?;
    let dt: Vec<f64> = da_giac.iter().map(|p| dien_tich(p).abs()).collect();
    let mut gom: HashMap<(String, Option<usize>), XuDong> = HashMap::new();
    for (ten, x, y) in ten_ds {
        let i = tim_da_giac([x, y], &da_giac, &khung, &dt);
        let k = (ten.clone(), i);
        gom.entry(k).or_insert_with(|| XuDong {
            ten,
            tam: [x, y],
            ranh: i.map(|j| da_giac[j].clone()),
        });
    }
    let mut ra: Vec<XuDong> = gom.into_values().collect();
    ra.sort_by(|a, b| {
        a.ten
            .cmp(&b.ten)
            .then(so_sanh(a.tam[0], b.tam[0]))
            .then(so_sanh(a.tam[1], b.tam[1]))
    });
    Ok(ra)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn o(x: f64, y: f64) -> Vec<Diem> {
        vec![[x, y], [x + 10.0, y], [x + 10.0, y + 10.0], [x, y + 10.0]]
    }

    fn chu(level: &str, lines: &[&str], x: f64, y: f64) -> Chu {
        Chu {
            level: level.into(),
            lines: lines.iter().map(|s| (*s).to_string()).collect(),
            x,
            y,
        }
    }

    #[test]
    fn text_node_va_text_roi() -> Kq<()> {
        let ma: HashSet<String> = ["ONT", "LUC", "CLN"].iter().map(|s| (*s).to_string()).collect();
        let da_giac = [o(0.0, 0.0), o(10.0, 0.0)];
        let texts = [
            chu("Level 13", &["12", "100.0", "ONT", "NguyÔn V¨n A", "Th«n Mét"], 5.0, 5.0),
            chu("Level 13", &["15/99.5"], 15.0, 5.0),
            chu("Level 2", &["LUC"], 16.0, 6.0),
            chu("Level 2", &["CLN"], 16.0, 7.0),
        ];
        let (thua, tk) = ghep(&da_giac, &texts, &ma, 81, None)?;
        assert_eq!(thua[0].so_thua, Some(12));
        assert_eq!(thua[0].chu, "Nguyễn Văn A");
        assert_eq!(thua[0].dia_chi, "Thôn Một");
        assert_eq!(thua[0].dien_tich, Some(100.0));
        assert_eq!(thua[1].so_thua, Some(15));
        assert_eq!(thua[1].canh_bao, "nhiều loại đất: ['LUC', 'CLN']");
        assert_eq!(tk.level_so_thua.as_deref(), Some("Level 13"));
        Ok(())
    }

    fn doan(level: &str, pts: &[Diem]) -> Doan {
        Doan {
            level: level.into(),
            kind: "line".into(),
            pts: pts.to_vec(),
        }
    }

    fn vuong_doan(level: &str, x: f64, y: f64, r: f64) -> Vec<Doan> {
        let p = [[x, y], [x + r, y], [x + r, y + r], [x, y + r]];
        (0..4).map(|i| doan(level, &[p[i], p[(i + 1) % 4]])).collect()
    }

    /// Level xứ đồng dùng trong dữ liệu giả (không phải level thật của Việt Yên).
    const LV_XD: &[&str] = &["45"];

    #[test]
    fn guard_so_thua_0_va_don_canh_bao_dat_nho() -> Kq<()> {
        // 17/12/2026 (#1115): nhãn "0" không phải số thửa (278_0 → đúng 276); cảnh báo "chưa chọn được"
        // dọn khỏi thửa chứa nhãn sau khi nhãn đất nhỏ ghép về thửa của nó (parity bản Python).
        let ma: HashSet<String> = ["ONT", "LUC", "DGT"].iter().map(|s| (*s).to_string()).collect();
        let dg = [vec![[0.0, 0.0], [20.0, 0.0], [20.0, 10.6], [0.0, 10.6]]]; // 212 m²
        let (thua, tk) = ghep(&dg, &[chu("L13", &["0"], 2.0, 5.0)], &ma, 48, None)?;
        assert_eq!(thua[0].so_thua, None);
        assert!(thua[0].canh_bao.contains("không có số thửa") && tk.co_so_thua == 0);
        let texts = [chu("L13", &["0"], 2.0, 5.0), chu("L99", &["276", "212.0", "ONT"], 10.0, 5.0)];
        let (thua, _) = ghep(&dg, &texts, &ma, 48, None)?;
        assert_eq!(thua[0].so_thua, Some(276));
        assert!(thua[0].so_khac.is_empty() && !thua[0].canh_bao.contains("nhiều số thửa"));
        let lon = vec![[0.0, 0.0], [40.0, 0.0], [40.0, 17.135], [0.0, 17.135]];
        let nho = vec![[40.0, 0.0], [42.0, 0.0], [42.0, 4.3], [40.0, 4.3]];
        let texts = [
            chu("L13", &["51", "999.0", "LUC"], 10.0, 8.0),
            chu("L13", &["65", "8.6", "DGT"], 37.0, 3.0),
        ];
        let (thua, tk) = ghep(&[lon, nho], &texts, &ma, 44, None)?;
        assert_eq!(thua[1].so_thua, Some(65));
        assert_eq!(tk.ghep_nhan_dat_nho, 1);
        assert!(
            thua[0].so_khac.is_empty() && !thua[0].canh_bao.contains("nhiều số thửa"),
            "{}",
            thua[0].canh_bao
        );
        Ok(())
    }

    #[test]
    fn xu_dong_ten_va_ranh() -> Kq<()> {
        let ma: HashSet<String> = ["ONT", "LUC", "CLN"].iter().map(|s| (*s).to_string()).collect();
        let texts = [
            chu("Level 45", &["Khu Sau Làng"], 5.0, 5.0),
            chu("45", &["Cống Đá"], 25.0, 5.0),
            chu("Level 45", &["12"], 5.0, 25.0),
            chu("Level 45", &["LUC"], 25.0, 25.0),
            chu("Level 45", &["Thôn Đông"], 5.0, 45.0),
            chu("Level 10", &["Khu Ngoài"], 5.0, 65.0),
        ];
        let kq = xu_dong(&texts, &vuong_doan("Level 45", 0.0, 0.0, 10.0), &ma, LV_XD)?;
        assert_eq!(kq.len(), 2);
        assert_eq!(kq[0].ten, "Cống Đá");
        assert_eq!(kq[0].ranh, None);
        assert_eq!(kq[1].ten, "Khu Sau Làng");
        assert_eq!(kq[1].tam, [5.0, 5.0]);
        assert!(kq[1].ranh.is_some());
        Ok(())
    }

    #[test]
    fn xu_dong_gom_trung_ten_va_hai_vung() -> Kq<()> {
        let ma: HashSet<String> = ["ONT", "LUC", "CLN"].iter().map(|s| (*s).to_string()).collect();
        let texts = [
            chu("45", &["Đồng Lầy"], 5.0, 5.0),
            chu("45", &["Đồng Lầy"], 6.0, 6.0),
            chu("45", &["Đồng Lầy"], 25.0, 5.0),
        ];
        let mut net = vuong_doan("45", 0.0, 0.0, 10.0);
        net.extend(vuong_doan("45", 20.0, 0.0, 10.0));
        let kq = xu_dong(&texts, &net, &ma, LV_XD)?;
        assert_eq!(kq.len(), 2);
        assert!(kq.iter().all(|e| e.ten == "Đồng Lầy"));
        assert_eq!(kq[0].tam, [5.0, 5.0]);
        assert_eq!(kq[1].tam, [25.0, 5.0]);
        Ok(())
    }

    #[test]
    fn xu_dong_khong_level_thi_rong() -> Kq<()> {
        let ma: HashSet<String> = ["ONT", "LUC", "CLN"].iter().map(|s| (*s).to_string()).collect();
        let texts = [chu("45", &["Đồng Lầy"], 5.0, 5.0)];
        assert!(xu_dong(&texts, &[], &ma, &[])?.is_empty());
        assert!(xu_dong(&[], &[], &ma, LV_XD)?.is_empty());
        Ok(())
    }
}
