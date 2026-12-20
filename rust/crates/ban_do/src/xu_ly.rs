//! Dữ liệu thô của một tờ → JSON tờ (scripts/xuat_ban_do.py `xu_ly` và các hàm nó gọi): bỏ lưới km / khung tờ / level ký hiệu, đồng
//! mức, cạnh khung / bảng, chọn level ranh (chuẩn 10 / 23 / 31 / 32, level cắt ngang thửa, level ngoài phân lớp dựng thêm thửa khớp),
//! dựng thửa, ghép nhãn, bỏ mảnh vụn, giữ thửa trong khung (file tổng), đổi sang WGS84.
//!
//! Chỗ bản Python duyệt `set` chuỗi (thứ tự đổi theo PYTHONHASHSEED giữa các lần chạy) — khóa của `bo_level` thêm từ `lan - con` và
//! `them - tap` — ở đây theo thứ tự tên; giá trị JSON như nhau, chỉ thứ tự khóa của dict đó có thể khác.

use std::collections::{BTreeSet, HashMap, HashSet};
use std::sync::LazyLock;

use cau_hinh::json::{J, Tu};
use loi::hinh_hoc::{dung_da_giac, tam};
use loi::nhan::{Nhan, giai_ma_texts};
use loi::py;
use regex::Regex;

use crate::ghep::{LEVEL_XU_DONG, ThongKe, Thua, XuDong, ghep, xu_dong};
use crate::khung_to::{Khung, chu_nhat, thuoc_khung};
use crate::loi::{Kq, khong_chac};
use crate::tho::{Chu, Diem, Doan, Tho};
use crate::toa_do::{BoChuyen, kiem_tra_khung};
use crate::toan::{dist, tong, tron};

/// m: nét ngắn hơn từng này là nét ký hiệu
const DAI_KY_HIEU: f64 = 2.0;
/// level có từng này phần nét ngắn (≥ 5 nét) là level ký hiệu
const TY_LE_KY_HIEU: f64 = 0.8;
const LEVEL_DONG_MUC: [&str; 2] = ["25", "26"];
/// đường đồng mức: trung vị số đỉnh mỗi nét ≥ từng này
const DINH_DONG_MUC: usize = 10;
/// m²: đa giác không nhãn nhỏ hơn từng này là mảnh vụn
const DT_VUN: f64 = 1.0;
/// bỏ một level mà thêm từng này thửa khớp diện tích nhãn → level cắt ngang thửa
const NGUONG_CAT: usize = 3;
/// thửa "khớp diện tích nhãn": lệch ≤ 2 %
const KHOP_DT: f64 = 0.02;
const LEVEL_RANH_CHUAN: [&str; 4] = ["10", "23", "31", "32"];
/// level có từng này phần cạnh đứng / ngang tuyệt đối (≥ 20 cạnh): có khung / lưới / bảng
const TRUC_LAN: f64 = 0.3;
/// Lỗi lớn nhất của `proj4rs` so với pyproj, tính bằng độ: đo 221.029 điểm thật lệch tối đa 2,8·10⁻¹⁴ độ; kiểm chéo 24/11/2026 thêm
/// 6 triệu điểm ngẫu nhiên vùng Bắc Giang: kinh độ tới 2 ULP (2,8·10⁻¹⁴), vĩ độ tới 7 ULP (2,5·10⁻¹⁴ — ULP của vĩ độ ~21° nhỏ hơn 4
/// lần ULP của kinh độ ~106°, nên ngưỡng 4 ULP cũ để sót vĩ độ làm tròn khác pyproj). Giá trị cách ranh làm tròn 7 số lẻ dưới mức này
/// (khoảng gấp đôi lỗi đo được) thì nhường bản Python.
const SAI_SO_DO: f64 = 6e-14;

/// `config.VN2000_KINH_TUYEN_TRUC`
pub const VN2000_KINH_TUYEN_TRUC: f64 = 107.0;
/// `config.BAN_DO_KHUNG_WGS84` (lon_min, lat_min, lon_max, lat_max)
pub const BAN_DO_KHUNG_WGS84: [f64; 4] = [105.8, 21.1, 107.2, 21.65];

static SO_LEVEL: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"(?i)^\s*(?:level\s*)?(\d+)\s*$").ok());
static PHAY_MOT: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"^\d+,\d$").ok());
static TONG_SO_THUA: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"(?i)tổng\s*số\s*thửa\s*:?\s*(\d+)").ok());

fn mau(re: &'static LazyLock<Option<Regex>>) -> Kq<&'static Regex> {
    re.as_ref().ok_or(crate::Loi::KhongChac("mẫu không dựng được"))
}

/// `la_luoi`: đoạn lưới km (thẳng đứng / ngang, tọa độ tròn 100 m)
pub fn la_luoi(pts: &[Diem]) -> bool {
    let [[x1, y1], [x2, y2]] = pts else { return false };
    let (buoc, ds) = (100.0, 0.001);
    let tron_100 = |v: f64| (v / buoc - tron(v / buoc)).abs() * buoc < ds;
    ((x1 - x2).abs() < ds && tron_100(*x1)) || ((y1 - y2).abs() < ds && tron_100(*y1))
}

/// `la_net_goc`: nét có đỉnh ở gốc tọa độ (0, 0) — nét lạc, không phải ranh
pub fn la_net_goc(pts: &[Diem]) -> bool {
    pts.iter().any(|p| p[0].abs() < 1.0 && p[1].abs() < 1.0)
}

/// `so_level`: 'Level 25' / '25' → '25'
pub fn so_level(ten: &str) -> Option<String> {
    SO_LEVEL.as_ref()?.captures(ten)?.get(1).map(|m| m.as_str().to_string())
}

fn la_so_level(ten: &str, cac: &[&str]) -> bool {
    so_level(ten).is_some_and(|s| cac.contains(&s.as_str()))
}

/// Nhóm theo khóa, giữ thứ tự gặp đầu (defaultdict(list) của Python)
fn nhom<'a, T>(ds: impl Iterator<Item = (&'a str, T)>) -> Vec<(&'a str, Vec<T>)> {
    let mut ra: Vec<(&str, Vec<T>)> = Vec::new();
    let mut vi_tri: HashMap<&str, usize> = HashMap::new();
    for (k, v) in ds {
        match vi_tri.get(k) {
            Some(&i) => ra[i].1.push(v),
            None => {
                vi_tri.insert(k, ra.len());
                ra.push((k, vec![v]));
            }
        }
    }
    ra
}

/// `level_khong_ranh`: level ký hiệu / đồng mức → (level, lý do), thứ tự gặp
pub fn level_khong_ranh(doan: &[Doan]) -> Vec<(String, String)> {
    let mut loai = Vec::new();
    for (lv, ds) in nhom(doan.iter().map(|s| (s.level.as_str(), &s.pts))) {
        let ngan = ds
            .iter()
            .filter(|p| tong(p.windows(2).map(|w| dist(w[0], w[1]))) < DAI_KY_HIEU)
            .count();
        #[allow(clippy::cast_precision_loss)]
        let ky_hieu = ds.len() >= 5 && ngan as f64 >= TY_LE_KY_HIEU * ds.len() as f64;
        if ky_hieu {
            loai.push((lv.to_string(), "ký hiệu".to_string()));
        } else if la_so_level(lv, &LEVEL_DONG_MUC) {
            let mut so_dinh: Vec<usize> = ds.iter().map(|p| p.len()).collect();
            so_dinh.sort_unstable();
            if so_dinh[ds.len() / 2] >= DINH_DONG_MUC {
                loai.push((lv.to_string(), "đồng mức".to_string()));
            }
        }
    }
    loai
}

/// `level_nhan_do_cao`: level chữ ghi độ cao
pub fn level_nhan_do_cao(texts: &[Chu]) -> Kq<HashSet<String>> {
    let phay = mau(&PHAY_MOT)?;
    let mut ra = HashSet::new();
    for (lv, ds) in nhom(texts.iter().map(|t| (t.level.as_str(), py::cat(&t.lines.join(" ")).to_string()))) {
        if ds.len() < 2 {
            continue;
        }
        let mut chia_25 = true;
        for d in &ds {
            if !py::isdigit(d) {
                chia_25 = false;
                break;
            }
            // int(d) % 25 (chữ số mũ / khoanh: int() của Python lỗi)
            let mut du = 0u32;
            for c in d.chars() {
                let Some(v) = py::gia_tri_so(c) else {
                    return khong_chac("nhãn độ cao có chữ số không đổi được");
                };
                du = (du * 10 + v) % 25;
            }
            if du != 0 {
                chia_25 = false;
                break;
            }
        }
        let diem = ds.iter().all(|d| d == "." || phay.is_match(d)) && ds.iter().any(|d| d != ".");
        if chia_25 || diem {
            ra.insert(lv.to_string());
        }
    }
    Ok(ra)
}

/// `tong_so_thua_ghi`: "Tổng số thửa : 37" → 37
pub fn tong_so_thua_ghi(texts: &[Chu]) -> Kq<Option<i64>> {
    let re = mau(&TONG_SO_THUA)?;
    let nhan: Vec<Nhan> = texts
        .iter()
        .map(|t| Nhan {
            level: Some(t.level.clone()),
            lines: t.lines.clone(),
        })
        .collect();
    for dong in giai_ma_texts(&nhan) {
        if let Some(m) = re.captures(&py::nfc(&dong.join(" "))).and_then(|c| c.get(1)) {
            return match py::so_nguyen(m.as_str()) {
                Some(n) if n <= 1_000_000 => Ok(Some(n)),
                _ => khong_chac("tổng số thửa ghi quá lớn"),
            };
        }
    }
    Ok(None)
}

/// `lech_so_ghi`
#[derive(Clone, Debug, PartialEq)]
pub struct LechSo {
    pub thieu: Vec<i64>,
    pub so_moi: Vec<i64>,
    pub khong_so: usize,
    pub trung: usize,
}

pub fn lech_so_ghi(thua: &[Thua], tong_ghi: Option<i64>) -> Option<LechSo> {
    let tong_ghi = tong_ghi.filter(|&t| t != 0)?;
    let mut dem: HashMap<i64, usize> = HashMap::new();
    for s in thua.iter().filter_map(|t| t.so_thua) {
        *dem.entry(s).or_default() += 1;
    }
    let mut so_moi: Vec<i64> = dem.keys().copied().filter(|s| !(1..=tong_ghi).contains(s)).collect();
    so_moi.sort_unstable();
    Some(LechSo {
        thieu: (1..=tong_ghi).filter(|s| !dem.contains_key(s)).collect(),
        so_moi,
        khong_so: thua.iter().filter(|t| t.so_thua.is_none()).count(),
        trung: dem.values().map(|n| n - 1).sum(),
    })
}

fn la_truc(a: Diem, b: Diem) -> bool {
    (a[0] - b[0]).abs() < 0.01 || (a[1] - b[1]).abs() < 0.01
}

/// `bo_net_khung`: bỏ cạnh đứng / ngang tuyệt đối của level có nhiều cạnh như thế → (đoạn mới, [(level, số cạnh bỏ)] của level còn
/// nét); level không còn nét thêm vào `bo_level`
fn bo_net_khung(doan: Vec<Doan>, bo_level: &mut Vec<(String, String)>) -> (Vec<Doan>, Vec<(String, usize)>) {
    let bo: HashSet<String> = bo_level.iter().map(|x| x.0.clone()).collect();
    let mut dem: HashMap<&str, (usize, usize)> = HashMap::new();
    for s in doan.iter().filter(|s| !bo.contains(&s.level)) {
        let e = dem.entry(s.level.as_str()).or_default();
        for w in s.pts.windows(2) {
            e.0 += usize::from(la_truc(w[0], w[1]));
            e.1 += 1;
        }
    }
    #[allow(clippy::cast_precision_loss)]
    let lan: BTreeSet<String> = dem
        .iter()
        .filter(|(_, (truc, n))| *n >= 20 && *truc as f64 >= TRUC_LAN * *n as f64)
        .map(|(lv, _)| (*lv).to_string())
        .collect();
    let so_truc: HashMap<String, usize> = dem.iter().map(|(lv, (truc, _))| ((*lv).to_string(), *truc)).collect();
    let mut moi = Vec::with_capacity(doan.len());
    for s in doan {
        if !lan.contains(&s.level) {
            moi.push(s);
            continue;
        }
        let mut con = vec![s.pts[0]];
        for w in s.pts.windows(2) {
            if la_truc(w[0], w[1]) {
                if con.len() > 1 {
                    moi.push(Doan {
                        level: s.level.clone(),
                        kind: s.kind.clone(),
                        pts: std::mem::take(&mut con),
                    });
                }
                con = vec![w[1]];
            } else {
                con.push(w[1]);
            }
        }
        if con.len() > 1 {
            moi.push(Doan {
                level: s.level,
                kind: s.kind,
                pts: con,
            });
        }
    }
    let con: HashSet<&str> = moi.iter().map(|s| s.level.as_str()).collect();
    for lv in lan.iter().filter(|lv| !con.contains(lv.as_str())) {
        bo_level.push((lv.clone(), "khung, lưới, bảng".to_string()));
    }
    let net = lan
        .iter()
        .filter(|lv| con.contains(lv.as_str()))
        .map(|lv| (lv.clone(), so_truc.get(lv).copied().unwrap_or(0)))
        .collect();
    (moi, net)
}

fn khop_dt(t: &Thua) -> bool {
    t.dien_tich
        .is_some_and(|d| d != 0.0 && (t.dien_tich_tinh - d).abs() <= 1.0_f64.max(KHOP_DT * d))
}

/// `_thua_khop`: {(số thửa, diện tích tính làm tròn)}
#[allow(clippy::cast_possible_truncation)] // diện tích tờ bản đồ, xa dưới giới hạn i64
fn thua_khop(thua: &[Thua]) -> HashSet<(i64, i64)> {
    thua.iter()
        .filter(|t| khop_dt(t))
        .filter_map(|t| t.so_thua.map(|s| (s, tron(t.dien_tich_tinh) as i64)))
        .collect()
}

fn khong_so(thua: &[Thua]) -> usize {
    thua.iter().filter(|t| t.so_thua.is_none() && t.dien_tich_tinh >= DT_VUN).count()
}

/// Kết quả dựng một tập level: thửa, thống kê hình (đỉnh, cạnh, cạnh cụt), thống kê ghép, số thửa khớp diện tích nhãn
#[derive(Clone)]
struct Dung {
    thua: Vec<Thua>,
    hinh: [usize; 3],
    tk: ThongKe,
    khop: usize,
}

/// Thống kê của tờ: khóa và thứ tự như `thong_ke` bản Python
#[derive(Clone, Debug, PartialEq)]
pub struct ThongKeTo {
    pub dinh: usize,
    pub canh: usize,
    pub canh_cut: usize,
    pub ghep: ThongKe,
    pub bo_manh_vun: usize,
    pub bo_level: Vec<(String, String)>,
    pub bo_canh_khung: Vec<(String, usize)>,
    /// số nét lạc nối về gốc tọa độ đã bỏ (khóa chỉ có khi > 0)
    pub bo_net_goc: usize,
    pub tong_so_thua_ghi: Option<i64>,
    pub bo_ngoai_khung: Option<usize>,
    pub lech_so_ghi: Option<LechSo>,
}

/// JSON một tờ trừ `xuat_luc`, `nguon`, `sha_nguon`, `to_ung_vien`, `khung_vn2000` (do lệnh thêm)
#[derive(Clone, Debug, PartialEq)]
pub struct To {
    pub to: i64,
    pub level_ranh: String,
    pub kinh_tuyen_truc: f64,
    pub thua: Vec<Thua>,
    pub xu_dong: Vec<XuDong>,
    pub thong_ke: ThongKeTo,
    pub loi: String,
}

/// Tham số của `xu_ly`
pub struct ThamSo<'a> {
    pub so_to: i64,
    pub ma_loai_dat: &'a HashSet<String>,
    /// --level "A+B"; None = tự chọn
    pub level: Option<&'a str>,
    pub kinh_tuyen_truc: f64,
    pub khung: [f64; 4],
    /// (khung tờ, mọi khung tờ) VN-2000 — tờ tách từ file tổng
    pub khung_giu: Option<(Khung, &'a [Khung])>,
}

/// m: cạnh khung bao tối đa của một level / của cả tờ; ha: tổng diện tích thửa tối đa của một tờ
const CANH_KHUNG_TOI_DA: f64 = 5000.0;
const DT_TO_TOI_DA: f64 = 1000.0;

/// `khung_bao_level`: khung bao của từng level → (level, rộng m, cao m), thứ tự gặp.
/// Guard chống bbox khổng lồ (#1079, Nghĩa Trung tờ 12 = tờ 2 cấp 167): level quy hoạch
/// HTKT_GT_* + level 0 trải 10–18 km bị lấy làm ranh → tờ phủ cả xã; tờ thật rộng nhất
/// 2,58 km nên ngưỡng 5 km tách rõ hai nhóm.
fn khung_bao_level(doan: &[Doan]) -> Vec<(String, f64, f64)> {
    let mut bao: Vec<(String, [f64; 4])> = Vec::new();
    for s in doan {
        for p in &s.pts {
            match bao.iter_mut().find(|x| x.0 == s.level) {
                Some((_, b)) => {
                    b[0] = b[0].min(p[0]);
                    b[1] = b[1].min(p[1]);
                    b[2] = b[2].max(p[0]);
                    b[3] = b[3].max(p[1]);
                }
                None => bao.push((s.level.clone(), [p[0], p[1], p[0], p[1]])),
            }
        }
    }
    bao.into_iter().map(|(lv, b)| (lv, b[2] - b[0], b[3] - b[1])).collect()
}

/// `loi_khung_khong_lo`: hậu kiểm khung bao / tổng diện tích khổng lồ so với một tờ địa chính
fn loi_khung_khong_lo(thua: &[Thua]) -> String {
    if thua.is_empty() {
        return String::new();
    }
    let (mut x0, mut y0, mut x1, mut y1) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
    for t in thua {
        for p in &t.vn2000 {
            x0 = x0.min(p[0]);
            y0 = y0.min(p[1]);
            x1 = x1.max(p[0]);
            y1 = y1.max(p[1]);
        }
    }
    let (rong, cao) = (x1 - x0, y1 - y0);
    let tong_ha: f64 = thua.iter().map(|t| t.dien_tich_tinh).sum::<f64>() / 10000.0;
    if rong.max(cao) <= CANH_KHUNG_TOI_DA && tong_ha <= DT_TO_TOI_DA {
        return String::new();
    }
    // f'{tong_ha:,.1f}' của Python
    let s = format!("{tong_ha:.1}");
    let (nguyen, le) = s.split_once('.').unwrap_or((s.as_str(), "0"));
    let mut nhom = String::new();
    for (i, c) in nguyen.chars().enumerate() {
        if i > 0 && (nguyen.len() - i) % 3 == 0 {
            nhom.push(',');
        }
        nhom.push(c);
    }
    format!(
        "Khung bao thửa {:.1}×{:.1} km, tổng diện tích {nhom}.{le} ha — khổng lồ so với một tờ địa chính \
         (tờ 167 hỏng: 18,1×16,2 km, 21.911,7 ha do level quy hoạch HTKT_GT_* + level 0 bị lấy làm ranh): \
         kiểm tra level ranh, xuất lại với --level chỉ gồm level ranh thật",
        rong / 1000.0,
        cao / 1000.0
    )
}

/// `loi_trung_so_thua`: một số thửa chiếm đa số tờ (Bích Động tờ 100: 183/194 cùng số 19, 16/12/2026 #1115)
fn loi_trung_so_thua(thua: &[Thua]) -> String {
    let mut dem: Vec<(i64, usize)> = Vec::new();
    for v in thua.iter().filter_map(|t| t.so_thua) {
        match dem.iter_mut().find(|x| x.0 == v) {
            Some(x) => x.1 += 1,
            None => dem.push((v, 1)),
        }
    }
    if dem.is_empty() {
        return String::new();
    }
    // max(dem.items(), key=số lượng): hòa → gặp trước
    let (so, n) = dem.into_iter().fold((0, 0), |tot, x| if x.1 > tot.1 { x } else { tot });
    let tong: usize = thua.iter().filter(|t| t.so_thua.is_some()).count();
    if n < 20 || n * 2 < tong {
        return String::new();
    }
    format!(
        "{n}/{tong} đa giác cùng số thửa {so} — tờ hỏng (nhãn số tờ cũ / level nhãn sai như Bích Động tờ 100: \
         183/194 đa giác cùng số 19): kiểm tra số tờ trong tên file và level nhãn, đọc lại .dgn rồi đẩy lại"
    )
}

/// `xu_ly(raw, so_to, ma_loai_dat, level, …)` (bản Python không ghi log khi chạy trong lệnh: `log` mặc định)
pub fn xu_ly(raw: &Tho, ts: &ThamSo) -> Kq<To> {
    if raw.doan.iter().any(|s| s.pts.is_empty()) {
        return khong_chac("dữ liệu thô có đoạn không có điểm");
    }
    let level = ts.level.filter(|l| !l.is_empty());
    let net_goc = raw.doan.iter().filter(|s| !la_luoi(&s.pts) && la_net_goc(&s.pts)).count();
    let doan: Vec<Doan> = raw
        .doan
        .iter()
        .filter(|s| !la_luoi(&s.pts) && !la_net_goc(&s.pts) && chu_nhat(&s.pts).is_none())
        .cloned()
        .collect();
    let mut bo_level = if level.is_some() { Vec::new() } else { level_khong_ranh(&doan) };
    let (mut doan, net_khung) = if level.is_some() {
        (doan, Vec::new())
    } else {
        bo_net_khung(doan, &mut bo_level)
    };
    if level.is_none() {
        // Guard bbox khổng lồ (#1079): level khung bao > CANH_KHUNG_TOI_DA nghi là level quy hoạch / toàn xã dán kèm
        // (tờ 167), không phải ranh của tờ này → bỏ như level không ranh, ghi lý do vào bo_level. Chỉ bỏ khi còn level
        // ứng viên khác: mọi level đều khổng lồ (file tổng chưa tách khung?) thì giữ nguyên, hậu kiểm
        // loi_khung_khong_lo sẽ báo. --level chỉ định tay là quyết định của người xuất nên không qua guard này.
        let bao = khung_bao_level(&doan);
        let ung_vien: Vec<&(String, f64, f64)> = bao.iter().filter(|x| !bo_level.iter().any(|b| b.0 == x.0)).collect();
        let mut khong_lo: Vec<&(String, f64, f64)> = ung_vien.iter().copied().filter(|x| x.1.max(x.2) > CANH_KHUNG_TOI_DA).collect();
        if !khong_lo.is_empty() && khong_lo.len() != ung_vien.len() {
            khong_lo.sort_by(|a, b| a.0.cmp(&b.0));
            let bo: HashSet<&str> = khong_lo.iter().map(|x| x.0.as_str()).collect();
            for (lv, rong, cao) in &khong_lo {
                bo_level.push((
                    (*lv).clone(),
                    format!(
                        "khung bao {:.1}×{:.1} km — nghi level quy hoạch/toàn xã (tờ 167), --level để ép dùng",
                        rong / 1000.0,
                        cao / 1000.0
                    ),
                ));
            }
            doan.retain(|s| !bo.contains(s.level.as_str()));
        }
    }
    let do_cao = if bo_level.iter().any(|x| x.1 == "đồng mức") {
        level_nhan_do_cao(&raw.texts)?
    } else {
        HashSet::new()
    };
    let texts: Vec<Chu> = raw.texts.iter().filter(|t| !do_cao.contains(&t.level)).cloned().collect();
    let tong_ghi = tong_so_thua_ghi(&raw.texts)?;
    let co_net: BTreeSet<&str> = doan
        .iter()
        .filter(|s| s.kind == "line" || s.pts.len() >= 3)
        .map(|s| s.level.as_str())
        .collect();
    let mut tap: BTreeSet<String> = match level {
        Some(l) => l.split('+').map(str::to_string).collect(),
        None => co_net
            .iter()
            .filter(|lv| !bo_level.iter().any(|x| x.0 == **lv))
            .map(|s| (*s).to_string())
            .collect(),
    };

    let mut nho: HashMap<BTreeSet<String>, Dung> = HashMap::new();
    let mut dung = |tap: &BTreeSet<String>| -> Kq<Dung> {
        if let Some(d) = nho.get(tap) {
            return Ok(d.clone());
        }
        let pts: Vec<Vec<Diem>> = doan.iter().filter(|s| tap.contains(&s.level)).map(|s| s.pts.clone()).collect();
        let dg = dung_da_giac(&pts, true)?;
        let (thua, tk) = ghep(&dg.da_giac, &texts, ts.ma_loai_dat, ts.so_to, tong_ghi)?;
        let khop = thua.iter().filter(|t| t.so_thua.is_some() && khop_dt(t)).count();
        let d = Dung {
            thua,
            hinh: [dg.dinh, dg.canh, dg.canh_cut],
            tk,
            khop,
        };
        nho.insert(tap.clone(), d.clone());
        Ok(d)
    };

    let mut kq = dung(&tap)?;
    let mut them: BTreeSet<String> = BTreeSet::new();
    let chuan: BTreeSet<String> = if level.is_none() {
        tap.iter().filter(|lv| la_so_level(lv, &LEVEL_RANH_CHUAN)).cloned().collect()
    } else {
        BTreeSet::new()
    };
    if !chuan.is_empty() && chuan != tap {
        let k = dung(&chuan)?;
        if 2 * k.khop >= kq.khop {
            them = tap.difference(&chuan).cloned().collect();
            tap = chuan;
            kq = k;
        }
    }
    // level cắt ngang thửa
    let mut thu_lai: Vec<String> = if level.is_none() {
        tap.iter().cloned().collect()
    } else {
        Vec::new()
    };
    while tap.len() > 1 && !thu_lai.is_empty() {
        let mut thu: Vec<(String, Dung)> = Vec::new();
        for lv in &thu_lai {
            let mut bot = tap.clone();
            bot.remove(lv);
            thu.push((lv.clone(), dung(&bot)?));
        }
        let mut tot = 0;
        for (i, x) in thu.iter().enumerate() {
            if x.1.khop > thu[tot].1.khop {
                tot = i;
            }
        }
        let (lv, k) = thu[tot].clone();
        if k.khop < kq.khop + NGUONG_CAT {
            break;
        }
        bo_level.push((lv.clone(), format!("cắt ngang {} thửa khớp diện tích nhãn", k.khop - kq.khop)));
        tap.remove(&lv);
        thu_lai = thu
            .iter()
            .filter(|(l, d)| *l != lv && d.khop >= kq.khop + NGUONG_CAT)
            .map(|x| x.0.clone())
            .collect();
        kq = k;
    }
    // level ngoài phân lớp chuẩn dựng thêm thửa khớp diện tích nhãn
    let mut thu_lai: Vec<String> = them.iter().cloned().collect();
    while !thu_lai.is_empty() {
        let (tot, ks) = (thua_khop(&kq.thua), khong_so(&kq.thua));
        let mut dat: Vec<(usize, String, Dung)> = Vec::new();
        for lv in &thu_lai {
            let mut cong = tap.clone();
            cong.insert(lv.clone());
            let k = dung(&cong)?;
            let moi = thua_khop(&k.thua);
            let (duoc, mat) = (moi.difference(&tot).count(), tot.difference(&moi).count());
            let ks2 = khong_so(&k.thua);
            if duoc > mat && 2 * mat <= duoc && (ks2 <= ks || 2 * (ks2 - ks) <= duoc - mat) {
                dat.push((duoc - mat, lv.clone(), k));
            }
        }
        // min(key=(−hơn, level)): hơn nhiều nhất, tên nhỏ nhất
        let Some(chon) = dat.iter().min_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1))) else {
            break;
        };
        let (lv, k) = (chon.1.clone(), chon.2.clone());
        tap.insert(lv.clone());
        kq = k;
        thu_lai = dat.iter().filter(|x| x.1 != lv).map(|x| x.1.clone()).collect();
    }
    for lv in them.difference(&tap) {
        bo_level.push((
            lv.clone(),
            "ngoài phân lớp ranh chuẩn, không dựng thêm thửa khớp diện tích nhãn".to_string(),
        ));
    }
    let Dung {
        thua,
        hinh,
        tk: mut tk_ghep,
        ..
    } = kq;
    let vun = thua.iter().filter(|t| t.so_thua.is_none() && t.dien_tich_tinh < DT_VUN).count();
    let mut thua: Vec<Thua> = thua
        .into_iter()
        .filter(|t| t.so_thua.is_some() || t.dien_tich_tinh >= DT_VUN)
        .collect();
    tk_ghep.so_da_giac = thua.len();
    let level_ranh = tap.iter().cloned().collect::<Vec<_>>().join("+");
    let mut bo_ngoai_khung = None;
    if let Some((k0, cac)) = ts.khung_giu {
        let truoc = thua.len();
        let mut giu = Vec::with_capacity(truoc);
        for t in thua {
            if thuoc_khung(tam(&t.vn2000)?, k0, cac) {
                giu.push(t);
            }
        }
        thua = giu;
        tk_ghep.so_da_giac = thua.len();
        tk_ghep.co_so_thua = thua.iter().filter(|t| t.so_thua.is_some()).count();
        bo_ngoai_khung = Some(truoc - thua.len());
    }
    let lech = lech_so_ghi(&thua, tong_ghi);
    let bo = BoChuyen::moi(ts.kinh_tuyen_truc)?;
    for t in &mut thua {
        t.wgs84 = t.vn2000.iter().map(|&p| bay_so(bo.wgs84(p)?)).collect::<Kq<_>>()?;
        t.tam = Some(bay_so(bo.wgs84(tam(&t.vn2000)?)?)?);
    }
    // xứ đồng: tên + ranh vùng (không phải thuộc tính thửa) — dùng dữ liệu thô (chưa bỏ lưới / khung) như bản
    // Python; tách từ file tổng thì chỉ giữ xứ đồng có tâm trong khung (cùng luật như thửa)
    let mut xu_dong_ds = xu_dong(&raw.texts, &raw.doan, ts.ma_loai_dat, LEVEL_XU_DONG)?;
    if let Some((k0, cac)) = ts.khung_giu {
        xu_dong_ds.retain(|e| thuoc_khung(e.tam, k0, cac));
    }
    for e in &mut xu_dong_ds {
        e.tam = bay_so(bo.wgs84(e.tam)?)?;
        if let Some(r) = &e.ranh {
            e.ranh = Some(r.iter().map(|&p| bay_so(bo.wgs84(p)?)).collect::<Kq<_>>()?);
        }
    }
    let mut loi = String::new();
    if co_net.is_empty() {
        loi = "Bản vẽ không có đoạn nào làm ranh thửa được (đã bỏ lưới km và khung tờ): file .dgn trống hoặc không phải bản đồ địa chính"
            .to_string();
    } else if !loi_khung_khong_lo(&thua).is_empty() {
        loi = loi_khung_khong_lo(&thua);
    } else if !loi_trung_so_thua(&thua).is_empty() {
        loi = loi_trung_so_thua(&thua);
    } else if let Some([lo, la]) = thua.first().and_then(|t| t.tam)
        && !kiem_tra_khung(lo, la, ts.khung)
    {
        let k = ts.khung.map(py::repr).join(", ");
        loi = format!(
            "Tọa độ WGS84 ({}, {}) nằm ngoài khung ({k}): kiểm tra VN2000_KINH_TUYEN_TRUC (đang {}) trong scripts/config.py",
            py::repr(lo),
            py::repr(la),
            py::repr(ts.kinh_tuyen_truc)
        );
    }
    Ok(To {
        to: ts.so_to,
        level_ranh,
        kinh_tuyen_truc: ts.kinh_tuyen_truc,
        thua,
        xu_dong: xu_dong_ds,
        thong_ke: ThongKeTo {
            dinh: hinh[0],
            canh: hinh[1],
            canh_cut: hinh[2],
            ghep: tk_ghep,
            bo_manh_vun: vun,
            bo_level,
            bo_canh_khung: net_khung,
            bo_net_goc: net_goc,
            tong_so_thua_ghi: tong_ghi,
            bo_ngoai_khung,
            lech_so_ghi: lech,
        },
        loi,
    })
}

/// `(round(lon, 7), round(lat, 7))`; giá trị sát ranh làm tròn (sai số `proj4rs` có thể đổi chữ số cuối) → nhường
fn bay_so(p: Diem) -> Kq<Diem> {
    let mut ra = [0.0; 2];
    for (i, &v) in p.iter().enumerate() {
        let r = py::lam_tron(v, 7);
        if py::lam_tron(v - SAI_SO_DO, 7) != r || py::lam_tron(v + SAI_SO_DO, 7) != r {
            return khong_chac("tọa độ WGS84 sát ranh làm tròn");
        }
        ra[i] = r;
    }
    Ok(ra)
}

fn diem_j(p: Diem) -> J {
    J::Ds(vec![J::Thuc(p[0]), J::Thuc(p[1])])
}

fn so_j(n: usize) -> J {
    J::from(n)
}

fn ds_so_j(ds: &[i64]) -> J {
    J::Ds(ds.iter().map(|&v| J::Nguyen(v)).collect())
}

impl Thua {
    /// dict thửa như bản Python
    pub fn json(&self) -> J {
        let mut t = Tu::default();
        t.dat("so_thua", self.so_thua.map_or(J::Rong, J::Nguyen));
        t.dat("so_khac", ds_so_j(&self.so_khac));
        t.dat("ma_loai_dat", self.ma_loai_dat.as_str());
        t.dat("dien_tich", self.dien_tich.map_or(J::Rong, J::Thuc));
        t.dat("dien_tich_tinh", J::Thuc(self.dien_tich_tinh));
        t.dat("chu", self.chu.as_str());
        t.dat("dia_chi", self.dia_chi.as_str());
        t.dat("ghi_chu", self.ghi_chu.as_str());
        t.dat("vn2000", J::Ds(self.vn2000.iter().map(|&p| diem_j(p)).collect()));
        t.dat("canh_bao", self.canh_bao.as_str());
        t.dat("wgs84", J::Ds(self.wgs84.iter().map(|&p| diem_j(p)).collect()));
        if let Some(p) = self.tam {
            t.dat("tam", diem_j(p));
        }
        J::Tu(t)
    }
}

impl XuDong {
    /// dict xứ đồng như bản Python
    pub fn json(&self) -> J {
        let mut t = Tu::default();
        t.dat("ten", self.ten.as_str());
        t.dat("tam", diem_j(self.tam));
        t.dat(
            "ranh",
            self.ranh
                .as_ref()
                .map_or(J::Rong, |r| J::Ds(r.iter().map(|&p| diem_j(p)).collect())),
        );
        J::Tu(t)
    }
}

impl ThongKeTo {
    pub fn json(&self) -> J {
        let g = &self.ghep;
        let mut t = Tu::default();
        t.dat("dinh", so_j(self.dinh));
        t.dat("canh", so_j(self.canh));
        t.dat("canh_cut", so_j(self.canh_cut));
        t.dat("so_da_giac", so_j(g.so_da_giac));
        t.dat("co_so_thua", so_j(g.co_so_thua));
        t.dat("trung_so_thua", ds_so_j(&g.trung_so_thua));
        t.dat(
            "nhan_ngoai_da_giac",
            J::Tu(Tu(g.nhan_ngoai_da_giac.iter().map(|(k, n)| (k.clone(), so_j(*n))).collect())),
        );
        t.dat("level_so_thua", g.level_so_thua.as_deref().map_or(J::Rong, J::from));
        t.dat("ghep_nhan_dat_nho", so_j(g.ghep_nhan_dat_nho));
        if let Some(v) = g.so_to_cu_trong_node {
            t.dat("so_to_cu_trong_node", J::Nguyen(v));
        }
        t.dat("bo_manh_vun", so_j(self.bo_manh_vun));
        t.dat(
            "bo_level",
            J::Tu(Tu(self.bo_level.iter().map(|(k, v)| (k.clone(), J::from(v.as_str()))).collect())),
        );
        t.dat(
            "bo_canh_khung",
            J::Tu(Tu(self.bo_canh_khung.iter().map(|(k, n)| (k.clone(), so_j(*n))).collect())),
        );
        if self.bo_net_goc > 0 {
            t.dat("bo_net_goc", so_j(self.bo_net_goc));
        }
        t.dat("tong_so_thua_ghi", self.tong_so_thua_ghi.map_or(J::Rong, J::Nguyen));
        if let Some(n) = self.bo_ngoai_khung {
            t.dat("bo_ngoai_khung", so_j(n));
        }
        t.dat(
            "lech_so_ghi",
            self.lech_so_ghi.as_ref().map_or(J::Rong, |l| {
                let mut d = Tu::default();
                d.dat("thieu", ds_so_j(&l.thieu));
                d.dat("so_moi", ds_so_j(&l.so_moi));
                d.dat("khong_so", so_j(l.khong_so));
                d.dat("trung", so_j(l.trung));
                J::Tu(d)
            }),
        );
        J::Tu(t)
    }
}

impl To {
    /// dict tờ: 'to', 'level_ranh', 'xuat_luc', 'kinh_tuyen_truc', 'thua', 'xu_dong', 'thong_ke', 'loi' (lệnh thêm khóa sau)
    pub fn json(&self, xuat_luc: &str) -> Tu {
        let mut t = Tu::default();
        t.dat("to", J::Nguyen(self.to));
        t.dat("level_ranh", self.level_ranh.as_str());
        t.dat("xuat_luc", xuat_luc);
        t.dat("kinh_tuyen_truc", J::Thuc(self.kinh_tuyen_truc));
        t.dat("thua", J::Ds(self.thua.iter().map(Thua::json).collect()));
        t.dat("xu_dong", J::Ds(self.xu_dong.iter().map(XuDong::json).collect()));
        t.dat("thong_ke", self.thong_ke.json());
        t.dat("loi", self.loi.as_str());
        t
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn doan(level: &str, pts: &[Diem]) -> Doan {
        Doan {
            level: level.into(),
            kind: "line".into(),
            pts: pts.to_vec(),
        }
    }

    #[test]
    fn net_goc() {
        assert!(la_net_goc(&[[0.0, 0.0], [1.0, 1.0]]) && la_net_goc(&[[5.0, 5.0], [0.2, -0.3]]));
        assert!(!la_net_goc(&[[5.0, 5.0], [406_503.0, 2_351_807.0]]));
    }

    #[test]
    fn luoi_va_so_level() {
        assert!(la_luoi(&[[432_100.0, 2_344_000.0], [432_100.0, 2_345_000.0]]));
        assert!(!la_luoi(&[[432_150.0, 2_344_000.0], [432_150.0, 2_345_000.0]]));
        assert_eq!(so_level("Level 25").as_deref(), Some("25"));
        assert_eq!(so_level(" level25 ").as_deref(), Some("25"));
        assert_eq!(so_level("KHUNGTEN"), None);
    }

    #[test]
    fn dung_to_hai_thua_va_wgs84() -> Kq<()> {
        let (x, y) = (432_000.0, 2_344_000.0);
        let raw = Tho {
            doan: vec![
                doan("Level 10", &[[x, y], [x + 20.0, y], [x + 20.0, y + 10.0], [x, y + 10.0], [x, y]]),
                doan("Level 10", &[[x + 10.0, y], [x + 10.0, y + 10.0]]),
            ],
            texts: vec![Chu {
                level: "Level 13".into(),
                lines: vec!["5".into(), "100".into()],
                x: x + 5.0,
                y: y + 5.0,
            }],
        };
        let ma = HashSet::new();
        let to = xu_ly(
            &raw,
            &ThamSo {
                so_to: 81,
                ma_loai_dat: &ma,
                level: None,
                kinh_tuyen_truc: 107.0,
                khung: BAN_DO_KHUNG_WGS84,
                khung_giu: None,
            },
        )?;
        assert_eq!(to.thua.len(), 2);
        assert_eq!(to.level_ranh, "Level 10");
        let t = to
            .thua
            .iter()
            .find(|t| t.so_thua == Some(5))
            .ok_or(crate::Loi::KhongChac("thiếu thửa"))?;
        assert_eq!(t.dien_tich, Some(100.0));
        assert!(
            t.tam
                .is_some_and(|[lo, la]| (106.0..107.0).contains(&lo) && (21.0..22.0).contains(&la))
        );
        assert!(to.loi.is_empty());
        Ok(())
    }

    /// #1079 (tờ 167): tự chọn level thì bỏ level quy hoạch khung bao 15×12,5 km khi còn level ranh thật, ghi lý do
    /// vào bo_level; --level ép dùng level khổng lồ thì hậu kiểm vẫn đặt loi. Như test Python
    /// test_xu_ly_guard_khung_bao_khong_lo_to_167.
    #[test]
    fn guard_khung_bao_khong_lo_to_167() -> Kq<()> {
        let (x, y) = (406_503.0, 2_351_807.0);
        let o = |a: f64, b: f64| {
            [
                [[x + a, y + b], [x + a + 100.0, y + b]],
                [[x + a + 100.0, y + b], [x + a + 100.0, y + b + 100.0]],
                [[x + a + 100.0, y + b + 100.0], [x + a, y + b + 100.0]],
                [[x + a, y + b + 100.0], [x + a, y + b]],
            ]
        };
        let mut ds: Vec<Doan> = o(0.0, 0.0)
            .iter()
            .chain(o(100.0, 0.0).iter())
            .map(|p| doan("TRANHCHAP", p))
            .collect();
        ds.push(doan(
            "HTKT_GT_DUONG",
            &[
                [x - 7000.0, y - 6000.0],
                [x + 8000.0, y - 6000.0],
                [x + 8000.0, y + 6000.0],
                [x - 6500.0, y + 6500.0],
                [x - 7000.0, y - 6000.0],
            ],
        ));
        ds.push(doan("HTKT_GT_DUONG", &[[x - 7000.0, y - 6000.0], [x + 8000.0, y + 6000.0]]));
        assert_eq!(
            khung_bao_level(&ds).iter().find(|v| v.0 == "HTKT_GT_DUONG").map(|v| (v.1, v.2)),
            Some((15000.0, 12500.0))
        );
        let raw = Tho {
            doan: ds,
            texts: vec![
                Chu {
                    level: "L1".into(),
                    lines: vec!["5".into(), "10000".into(), "LUC".into()],
                    x: x + 50.0,
                    y: y + 50.0,
                },
                Chu {
                    level: "L1".into(),
                    lines: vec!["6".into(), "10000".into(), "LUC".into()],
                    x: x + 150.0,
                    y: y + 50.0,
                },
            ],
        };
        let ma: HashSet<String> = ["LUC".to_string()].into();
        let ts = |level| ThamSo {
            so_to: 167,
            ma_loai_dat: &ma,
            level,
            kinh_tuyen_truc: 107.0,
            khung: BAN_DO_KHUNG_WGS84,
            khung_giu: None,
        };
        let to = xu_ly(&raw, &ts(None))?;
        assert_eq!(to.level_ranh, "TRANHCHAP");
        assert_eq!(to.thua.len(), 2);
        assert!(to.loi.is_empty(), "{}", to.loi);
        assert!(
            to.thong_ke
                .bo_level
                .iter()
                .any(|(lv, ly)| lv == "HTKT_GT_DUONG" && ly.contains("khung bao 15.0×12.5 km")),
            "{:?}",
            to.thong_ke.bo_level
        );
        let ep = xu_ly(&raw, &ts(Some("HTKT_GT_DUONG")))?;
        assert!(!ep.thua.is_empty() && ep.loi.contains("khổng lồ so với một tờ địa chính") && ep.loi.contains("--level"));
        Ok(())
    }

    /// Ca biên guard khung bao (#1079, rà 20/12/2026; như test Python
    /// test_guard_khung_bao_ca_bien_nguong_5km): đúng 5.000 m không bỏ (ngưỡng >), 5.001 m bỏ khi còn level khác,
    /// chỉ cao > 5 km cũng bỏ (max rộng/cao); mọi level đều khổng lồ thì giữ nguyên, hậu kiểm đặt loi.
    #[test]
    fn guard_khung_bao_ca_bien_nguong_5km() -> Kq<()> {
        let (x, y) = (406_503.0, 2_351_807.0);
        let o = |a: f64, b: f64, canh: f64| {
            [
                [[x + a, y + b], [x + a + canh, y + b]],
                [[x + a + canh, y + b], [x + a + canh, y + b + canh]],
                [[x + a + canh, y + b + canh], [x + a, y + b + canh]],
                [[x + a, y + b + canh], [x + a, y + b]],
            ]
        };
        let ma: HashSet<String> = ["LUC".to_string()].into();
        let ts = ThamSo {
            so_to: 167,
            ma_loai_dat: &ma,
            level: None,
            kinh_tuyen_truc: 107.0,
            khung: BAN_DO_KHUNG_WGS84,
            khung_giu: None,
        };
        let chay = |phu: &[Diem]| -> Kq<To> {
            let mut ds: Vec<Doan> = o(0.0, 0.0, 100.0)
                .iter()
                .chain(o(100.0, 0.0, 100.0).iter())
                .map(|p| doan("TRANHCHAP", p))
                .collect();
            ds.push(doan("PHU", phu));
            let raw = Tho {
                doan: ds,
                texts: vec![
                    Chu {
                        level: "L1".into(),
                        lines: vec!["5".into(), "10000".into(), "LUC".into()],
                        x: x + 50.0,
                        y: y + 50.0,
                    },
                    Chu {
                        level: "L1".into(),
                        lines: vec!["6".into(), "10000".into(), "LUC".into()],
                        x: x + 150.0,
                        y: y + 50.0,
                    },
                ],
            };
            xu_ly(&raw, &ts)
        };
        let dung = chay(&[
            [x - 2500.0, y - 50.0],
            [x + 2500.0, y - 50.0],
            [x + 2500.0, y + 250.0],
            [x - 2400.0, y + 250.0],
            [x - 2500.0, y - 50.0],
        ])?;
        assert!(
            !dung.thong_ke.bo_level.iter().any(|(lv, _)| lv == "PHU") && dung.loi.is_empty(),
            "{:?} {}",
            dung.thong_ke.bo_level,
            dung.loi
        );
        let qua = chay(&[
            [x - 2500.0, y - 50.0],
            [x + 2501.0, y - 50.0],
            [x + 2501.0, y + 250.0],
            [x - 2400.0, y + 250.0],
            [x - 2500.0, y - 50.0],
        ])?;
        assert_eq!(qua.level_ranh, "TRANHCHAP");
        assert_eq!(qua.thua.len(), 2);
        assert!(
            qua.thong_ke
                .bo_level
                .iter()
                .any(|(lv, ly)| lv == "PHU" && ly.contains("khung bao 5.0×0.3 km")),
            "{:?}",
            qua.thong_ke.bo_level
        );
        let cao = chay(&[
            [x - 50.0, y - 3000.0],
            [x + 250.0, y - 3000.0],
            [x + 250.0, y + 3000.0],
            [x + 150.0, y + 3000.0],
            [x - 50.0, y - 3000.0],
        ])?;
        assert_eq!(cao.level_ranh, "TRANHCHAP");
        assert!(
            cao.thong_ke
                .bo_level
                .iter()
                .any(|(lv, ly)| lv == "PHU" && ly.contains("khung bao 0.3×6.0 km")),
            "{:?}",
            cao.thong_ke.bo_level
        );
        // mọi level đều khổng lồ: không bỏ level nào, hậu kiểm báo lỗi
        let raw = Tho {
            doan: o(0.0, 0.0, 3000.0)
                .iter()
                .chain(o(3000.0, 0.0, 3000.0).iter())
                .map(|p| doan("TRANHCHAP", p))
                .collect(),
            texts: vec![
                Chu {
                    level: "L1".into(),
                    lines: vec!["5".into(), "9000000".into(), "LUC".into()],
                    x: x + 1500.0,
                    y: y + 1500.0,
                },
                Chu {
                    level: "L1".into(),
                    lines: vec!["6".into(), "9000000".into(), "LUC".into()],
                    x: x + 4500.0,
                    y: y + 1500.0,
                },
            ],
        };
        let het = xu_ly(&raw, &ts)?;
        assert_eq!(het.level_ranh, "TRANHCHAP");
        assert_eq!(het.thua.len(), 2);
        assert!(
            het.thong_ke.bo_level.is_empty() && het.loi.contains("khổng lồ so với một tờ địa chính"),
            "{:?} {}",
            het.thong_ke.bo_level,
            het.loi
        );
        Ok(())
    }

    /// Kiểm chéo 24/11/2026: hai điểm proj4rs lệch pyproj 5 ULP vĩ độ, vĩ độ cách ranh làm tròn 7 số lẻ ~1,5–1,8·10⁻¹⁴ độ (pyproj
    /// làm tròn 21.1667281 / 21.2671513) — ngưỡng 4 ULP cũ không bắt, tờ ghi vĩ độ khác bản Python.
    #[test]
    fn vi_do_sat_ranh_lam_tron_thi_nhuong() -> Kq<()> {
        let bo = BoChuyen::moi(107.0)?;
        for (p, py_lat) in [
            ([436_542.250_941_772_4, 2_341_534.694_633_191], 21.166_728_1),
            ([444_875.688_075_330_63, 2_352_622.982_229_437], 21.267_151_3),
        ] {
            let [lo, la] = bo.wgs84(p)?;
            assert_ne!(py::lam_tron(la, 7), py_lat);
            assert_eq!(bay_so([lo, la]), Err(crate::Loi::KhongChac("tọa độ WGS84 sát ranh làm tròn")));
        }
        Ok(())
    }
}
