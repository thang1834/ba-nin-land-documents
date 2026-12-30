//! Hình học bản đồ thửa (scripts/ban_do/hinh_hoc.py): diện tích, tâm, khung bao, điểm trong đa giác, dựng thửa từ mạng đoạn ranh.
//!
//! Phép cộng trừ nhân chia giữ đúng thứ tự của bản Python nên trùng từng bit; `atan2` là hàm của hệ (Python cũng gọi nó). `hypot` của
//! Python tự viết, có thể lệch một đơn vị cuối, ở đây chỉ dùng so với dung sai 5 cm.

use std::cmp::Ordering;
use std::collections::{HashMap, HashSet};

use crate::loi::{Kq, khong_chac};
use crate::tap;

pub type Diem = [f64; 2];
type Khoa = (i64, i64);
type Cap = (usize, usize);

const DUNG_SAI: f64 = 0.002; // m: hai đầu mút cách nhau dưới mức này coi là một đỉnh
const DUNG_SAI_NOI: f64 = 0.05; // m: đầu mút cách một đoạn khác dưới mức này coi là giao chữ T chưa nối
const O_LUOI: f64 = 25.0; // m: cạnh ô lưới khi tìm cặp đoạn
const O_TOI_DA: i128 = 10_000; // ô: khung bao cạnh phủ quá số này thì chỉ lấy ô dọc cạnh (= hinh_hoc.MAX_CELLS)
const TOA_DO_MAX: f64 = 1e12; // ngoài mức này khóa số nguyên không còn đúng

/// Tọa độ hữu hạn và đủ nhỏ để làm khóa; không thì để Python báo lỗi như cũ.
fn kiem(doan: &[Vec<Diem>]) -> Kq<()> {
    if doan.iter().flatten().flatten().all(|v| v.abs() < TOA_DO_MAX) {
        Ok(())
    } else {
        khong_chac("tọa độ quá lớn hay không hữu hạn")
    }
}

#[allow(clippy::cast_possible_truncation)] // đã kiểm TOA_DO_MAX
fn khoa(p: Diem) -> Khoa {
    // round() của Python: nửa về số chẵn
    (
        (p[0] / DUNG_SAI).round_ties_even() as i64,
        (p[1] / DUNG_SAI).round_ties_even() as i64,
    )
}

#[allow(clippy::cast_possible_truncation)]
fn o(v: f64) -> i64 {
    (v / O_LUOI).floor() as i64
}

/// `cac_o(a, b, O_LUOI, le)`: ô lưới cạnh ab (nới `le` mét) có thể chạm — mọi ô trong khung bao, trừ khi khung bao phủ quá
/// [`O_TOI_DA`] ô (nét lạc nối về gốc tọa độ, Minh Đức 25/11/2026): khi đó ô của các điểm cách nhau `O_LUOI / 2` dọc cạnh cùng 8 ô quanh.
#[allow(clippy::cast_possible_truncation, clippy::cast_sign_loss, clippy::cast_precision_loss)] // đã kiểm TOA_DO_MAX
fn cac_o(a: Diem, b: Diem, le: f64) -> Vec<Khoa> {
    let (gx0, gx1) = (o(a[0].min(b[0]) - le), o(a[0].max(b[0]) + le));
    let (gy0, gy1) = (o(a[1].min(b[1]) - le), o(a[1].max(b[1]) + le));
    let so_o = i128::from(gx1 - gx0 + 1) * i128::from(gy1 - gy0 + 1);
    if so_o <= O_TOI_DA {
        return (gx0..=gx1).flat_map(|gx| (gy0..=gy1).map(move |gy| (gx, gy))).collect();
    }
    let n = ((b[0] - a[0]).hypot(b[1] - a[1]) / (O_LUOI / 2.0)).ceil() as u64;
    let (mut ra, mut da) = (Vec::new(), HashSet::new());
    for i in 0..=n {
        let gx = o(a[0] + (b[0] - a[0]) * i as f64 / n as f64);
        let gy = o(a[1] + (b[1] - a[1]) * i as f64 / n as f64);
        for dx in -1..=1 {
            for dy in -1..=1 {
                if da.insert((gx + dx, gy + dy)) {
                    ra.push((gx + dx, gy + dy));
                }
            }
        }
    }
    ra
}

/// `<` của Python: số không so được coi như bằng (không có NaN ở đây; -0.0 bằng 0.0).
fn so_sanh(a: f64, b: f64) -> Ordering {
    a.partial_cmp(&b).unwrap_or(Ordering::Equal)
}

fn canh(pts: &[Diem]) -> impl Iterator<Item = (Diem, Diem)> {
    pts.iter().copied().zip(pts.iter().copied().cycle().skip(1))
}

/// Diện tích có dấu: dương nếu ngược chiều kim đồng hồ.
pub fn dien_tich(pts: &[Diem]) -> f64 {
    let mut s = 0.0;
    for ([x1, y1], [x2, y2]) in canh(pts) {
        s += x1 * y2 - x2 * y1;
    }
    s / 2.0
}

/// Tâm hình học; suy biến thì trung bình các đỉnh.
#[allow(clippy::cast_precision_loss)]
pub fn tam(pts: &[Diem]) -> Kq<Diem> {
    if pts.is_empty() {
        return khong_chac("đa giác rỗng");
    }
    let a = dien_tich(pts);
    if a.abs() < 1e-9 {
        // sum() của Python 3.12 cộng số thực có bù (Neumaier)
        let n = pts.len() as f64;
        return Ok([cong_bu(pts.iter().map(|p| p[0])) / n, cong_bu(pts.iter().map(|p| p[1])) / n]);
    }
    let (mut cx, mut cy) = (0.0, 0.0);
    for ([x1, y1], [x2, y2]) in canh(pts) {
        let f = x1 * y2 - x2 * y1;
        cx += (x1 + x2) * f;
        cy += (y1 + y2) * f;
    }
    Ok([cx / (6.0 * a), cy / (6.0 * a)])
}

/// `sum()` số thực của Python ≥ 3.12.
pub(crate) fn cong_bu(ds: impl Iterator<Item = f64>) -> f64 {
    let (mut tong, mut bu) = (0.0_f64, 0.0);
    for x in ds {
        let t = tong + x;
        bu += if tong.abs() >= x.abs() { (tong - t) + x } else { (x - t) + tong };
        tong = t;
    }
    if bu != 0.0 && f64::is_finite(bu) { tong + bu } else { tong }
}

/// (x nhỏ nhất, y nhỏ nhất, x lớn nhất, y lớn nhất)
pub fn khung_bao(pts: &[Diem]) -> Kq<[f64; 4]> {
    let Some(&[x, y]) = pts.first() else {
        return khong_chac("đa giác rỗng");
    };
    let mut k = [x, y, x, y];
    for &[x, y] in pts {
        // min / max của Python giữ phần tử gặp trước khi bằng nhau
        if x < k[0] {
            k[0] = x;
        }
        if y < k[1] {
            k[1] = y;
        }
        if x > k[2] {
            k[2] = x;
        }
        if y > k[3] {
            k[3] = y;
        }
    }
    Ok(k)
}

/// Tia ngang đếm số lần cắt.
pub fn diem_trong_da_giac([x, y]: Diem, pts: &[Diem]) -> bool {
    let mut trong = false;
    for ([x1, y1], [x2, y2]) in canh(pts) {
        if (y1 > y) != (y2 > y) && x < x1 + (y - y1) * (x2 - x1) / (y2 - y1) {
            trong = !trong;
        }
    }
    trong
}

fn sap_theo_t(ds: &mut [(f64, Diem)]) {
    ds.sort_by(|a, b| so_sanh(a.0, b.0).then(so_sanh(a.1[0], b.1[0])).then(so_sanh(a.1[1], b.1[1])));
}

/// Khoảng cách từ p tới đoạn ab và tham số t (0..1) của hình chiếu.
fn khoang_cach_doan(p: Diem, a: Diem, b: Diem) -> (f64, f64) {
    let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
    let l2 = dx * dx + dy * dy;
    let t = if l2 == 0.0 {
        0.0
    } else {
        (((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2).clamp(0.0, 1.0)
    };
    ((p[0] - (a[0] + t * dx)).hypot(p[1] - (a[1] + t * dy)), t)
}

/// `noi_dau_mut`: đầu mút nằm trên (dưới 5 cm) một đoạn khác mà không có đỉnh ở đó → chèn đỉnh.
pub fn noi_dau_mut(doan: &[Vec<Diem>]) -> Kq<Vec<Vec<Diem>>> {
    kiem(doan)?;
    let mut o_dau: HashMap<Khoa, Vec<Diem>> = HashMap::new();
    for d in doan {
        if let [dau, .., cuoi] = d[..] {
            for p in [dau, cuoi] {
                o_dau.entry((o(p[0]), o(p[1]))).or_default().push(p);
            }
        }
    }
    let r = DUNG_SAI_NOI;
    let mot = |d: &Vec<Diem>| {
        let mut moi: Vec<Diem> = d.first().copied().into_iter().collect();
        for w in d.windows(2) {
            let &[a, b] = w else { continue };
            let (x0, x1) = (a[0].min(b[0]), a[0].max(b[0]));
            let (y0, y1) = (a[1].min(b[1]), a[1].max(b[1]));
            let mut chen = Vec::new();
            for k in cac_o(a, b, r) {
                for &p in o_dau.get(&k).map_or(&[][..], Vec::as_slice) {
                    if p[0] < x0 - r || p[0] > x1 + r || p[1] < y0 - r || p[1] > y1 + r {
                        continue;
                    }
                    if khoa(p) == khoa(a) || khoa(p) == khoa(b) {
                        continue;
                    }
                    let (kc, t) = khoang_cach_doan(p, a, b);
                    if kc <= r && 0.0 < t && t < 1.0 {
                        chen.push((t, p));
                    }
                }
            }
            sap_theo_t(&mut chen);
            for p in chen.into_iter().map(|c| c.1).chain([b]) {
                if moi.last().is_none_or(|&q| khoa(p) != khoa(q)) {
                    moi.push(p);
                }
            }
        }
        moi
    };
    Ok(doan.iter().map(mot).collect())
}

/// `tach_giao_cat`: hai đoạn cắt chéo nhau không có đỉnh chung → chèn điểm giao vào cả hai.
pub fn tach_giao_cat(ds: Vec<Vec<Diem>>) -> Kq<Vec<Vec<Diem>>> {
    kiem(&ds)?;
    let mut cac_canh: Vec<(Cap, Diem, Diem)> = Vec::new();
    for (i, d) in ds.iter().enumerate() {
        for (j, w) in d.windows(2).enumerate() {
            if let &[a, b] = w
                && a != b
            {
                cac_canh.push(((i, j), a, b));
            }
        }
    }
    let mut o_cua: HashMap<Khoa, Vec<usize>> = HashMap::new();
    for (c, &(_, a, b)) in cac_canh.iter().enumerate() {
        for k in cac_o(a, b, 0.0) {
            o_cua.entry(k).or_default().push(c);
        }
    }
    let mut chen: HashMap<Cap, Vec<(f64, Diem)>> = HashMap::new();
    let mut da_xet: HashSet<Cap> = HashSet::new();
    for cac in o_cua.values() {
        for (x, &c1) in cac.iter().enumerate() {
            let ((i1, j1), a, b) = cac_canh[c1];
            for &c2 in &cac[x + 1..] {
                let ((i2, j2), c, d) = cac_canh[c2];
                if (i1 == i2 && j1.abs_diff(j2) <= 1) || !da_xet.insert((c1, c2)) {
                    continue; // hai đoạn liền nhau của cùng đường; c1 < c2 vì mỗi ô xếp theo thứ tự cạnh
                }
                if (0..2).any(|k| a[k].max(b[k]) < c[k].min(d[k]) || c[k].max(d[k]) < a[k].min(b[k])) {
                    continue;
                }
                let (rx, ry) = (b[0] - a[0], b[1] - a[1]);
                let (sx, sy) = (d[0] - c[0], d[1] - c[1]);
                let den = rx * sy - ry * sx;
                if den.abs() < 1e-12 {
                    continue; // song song
                }
                let t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den;
                let u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / den;
                if !(0.0 < t && t < 1.0 && 0.0 < u && u < 1.0) {
                    continue;
                }
                let p = [a[0] + t * rx, a[1] + t * ry];
                if [a, b, c, d].iter().any(|&q| khoa(q) == khoa(p)) {
                    continue;
                }
                chen.entry((i1, j1)).or_default().push((t, p));
                chen.entry((i2, j2)).or_default().push((u, p));
            }
        }
    }
    if chen.is_empty() {
        return Ok(ds);
    }
    let mut ra = Vec::with_capacity(ds.len());
    for (i, d) in ds.iter().enumerate() {
        let mut moi: Vec<Diem> = d.first().copied().into_iter().collect();
        for (j, &q) in d.iter().skip(1).enumerate() {
            if let Some(cs) = chen.get_mut(&(i, j)) {
                sap_theo_t(cs);
                moi.extend(cs.iter().map(|c| c.1));
            }
            moi.push(q);
        }
        ra.push(moi);
    }
    Ok(ra)
}

/// Kết quả `dung_da_giac`.
#[derive(Debug, Clone, PartialEq)]
pub struct DaGiac {
    pub da_giac: Vec<Vec<Diem>>,
    pub dinh: usize,
    pub canh: usize,
    pub canh_cut: usize,
}

/// `dung_da_giac` với dung sai mặc định: mặt của đồ thị phẳng, ở mỗi đỉnh rẽ trái nhất.
pub fn dung_da_giac(doan: &[Vec<Diem>], tach_cat: bool) -> Kq<DaGiac> {
    let mut ds = noi_dau_mut(doan)?;
    if tach_cat {
        ds = tach_giao_cat(ds)?;
    }
    let mut diem: HashMap<Khoa, Diem> = HashMap::new();
    let mut so: HashMap<Khoa, usize> = HashMap::new(); // khóa → số thứ tự đỉnh (thứ tự chèn của dict `ke`)
    let mut cac_khoa: Vec<Khoa> = Vec::new();
    let mut ke: Vec<Vec<usize>> = Vec::new();
    for d in &ds {
        let mut truoc: Option<Khoa> = None;
        for &p in d {
            let k = khoa(p);
            diem.entry(k).or_insert(p);
            if let Some(t) = truoc.filter(|&t| t != k) {
                let [a, b] = [t, k].map(|q| {
                    *so.entry(q).or_insert_with(|| {
                        cac_khoa.push(q);
                        ke.push(Vec::new());
                        cac_khoa.len() - 1
                    })
                });
                if !ke[a].contains(&b) {
                    ke[a].push(b);
                    ke[b].push(a);
                }
            }
            truoc = Some(k);
        }
    }
    let toa: Vec<Diem> = cac_khoa.iter().map(|k| diem[k]).collect();
    for hang in &mut ke {
        if hang.len() > 1 {
            let khoa_hang: Vec<Khoa> = hang.iter().map(|&h| cac_khoa[h]).collect();
            *hang = tap::thu_tu_duyet(&khoa_hang).into_iter().map(|i| hang[i]).collect();
        }
    }
    // tỉa cạnh cụt lặp cho đến khi hết đỉnh bậc 1
    let mut canh_cut = 0;
    let mut cut: Vec<usize> = (0..ke.len()).filter(|&v| ke[v].len() == 1).collect();
    while let Some(v) = cut.pop() {
        let [h] = ke[v][..] else { continue };
        ke[h].retain(|&x| x != v);
        ke[v].clear();
        canh_cut += 1;
        if ke[h].len() == 1 {
            cut.push(h);
        }
    }
    for (v, hang) in ke.iter_mut().enumerate() {
        let [x0, y0] = toa[v];
        let goc = |h: usize| (toa[h][1] - y0).atan2(toa[h][0] - x0);
        hang.sort_by(|&a, &b| so_sanh(goc(a), goc(b)));
    }
    let mut da_tham: HashSet<Cap> = HashSet::new();
    let mut da_giac = Vec::new();
    for u in 0..ke.len() {
        for &v in &ke[u] {
            let (mut a, mut b) = (u, v);
            if da_tham.contains(&(a, b)) {
                continue;
            }
            let mut vong = Vec::new();
            while da_tham.insert((a, b)) {
                vong.push(toa[a]);
                let hang = &ke[b];
                let Some(vt) = hang.iter().position(|&x| x == a) else {
                    break;
                };
                // cạnh liền trước cạnh ngược (b→a) theo thứ tự ngược kim đồng hồ
                (a, b) = (b, hang[(vt + hang.len() - 1) % hang.len()]);
            }
            if vong.len() >= 3 && dien_tich(&vong) > 1e-6 {
                da_giac.push(vong);
            }
        }
    }
    Ok(DaGiac {
        da_giac,
        dinh: ke.iter().filter(|h| !h.is_empty()).count(),
        canh: ke.iter().map(Vec::len).sum::<usize>() / 2,
        canh_cut,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Nét lạc nối về gốc tọa độ (Minh Đức 25/11/2026): chỉ lấy ô dọc cạnh, vẫn tách được mặt nó cắt qua
    #[test]
    fn canh_rat_dai_chi_lay_o_doc_canh() {
        let (a, b) = ([0.0, 0.0], [409_141.1, 2_356_687.7]);
        let o = cac_o(a, b, 0.0);
        assert!(9 * 10_000 < o.len() && o.len() < 9 * 200_000);
        assert_eq!(cac_o([0.0, 0.0], [30.0, 30.0], 0.0), vec![(0, 0), (0, 1), (1, 0), (1, 1)]);
        let (x0, y0) = (b[0] * 0.9999 - 5.0, b[1] * 0.9999 - 5.0);
        let vuong = vec![
            vec![[x0, y0], [x0 + 10.0, y0]],
            vec![[x0 + 10.0, y0], [x0 + 10.0, y0 + 10.0]],
            vec![[x0 + 10.0, y0 + 10.0], [x0, y0 + 10.0]],
            vec![[x0, y0 + 10.0], [x0, y0]],
            vec![a, b],
        ];
        assert_eq!(dung_da_giac(&vuong, true).map(|d| d.da_giac.len()), Ok(2));
    }
}
