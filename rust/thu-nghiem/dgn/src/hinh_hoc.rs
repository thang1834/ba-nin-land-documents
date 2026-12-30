//! Dựng đa giác thửa từ mạng đoạn ranh: bản Rust của hinh_hoc.build_polygons (kèm noi_dau_mut, tach_giao_cat), cùng phép làm tròn và thứ tự.

use std::collections::{HashMap, HashSet};

use crate::tho::Diem;

const DUNG_SAI: f64 = 0.002;
const DUNG_SAI_NOI: f64 = 0.05;
const O_LUOI: f64 = 25.0;

type Khoa = (i64, i64);

fn khoa(p: Diem) -> Khoa {
    // round() của Python: nửa về số chẵn
    (
        (p[0] / DUNG_SAI).round_ties_even() as i64,
        (p[1] / DUNG_SAI).round_ties_even() as i64,
    )
}

fn o(v: f64) -> i64 {
    (v / O_LUOI).floor() as i64
}

pub fn dien_tich(pts: &[Diem]) -> f64 {
    let n = pts.len();
    let mut s = 0.0;
    for i in 0..n {
        let ([x1, y1], [x2, y2]) = (pts[i], pts[(i + 1) % n]);
        s += x1 * y2 - x2 * y1;
    }
    s / 2.0
}

fn sap_theo_t(ds: &mut [(f64, Diem)]) {
    ds.sort_by(|a, b| {
        a.0.total_cmp(&b.0)
            .then(a.1[0].total_cmp(&b.1[0]))
            .then(a.1[1].total_cmp(&b.1[1]))
    });
}

fn noi_dau_mut(doan: &[Vec<Diem>]) -> Vec<Vec<Diem>> {
    let mut o_dau: HashMap<Khoa, Vec<Diem>> = HashMap::new();
    for d in doan.iter().filter(|d| d.len() >= 2) {
        for p in [d[0], d[d.len() - 1]] {
            o_dau.entry((o(p[0]), o(p[1]))).or_default().push(p);
        }
    }
    let r = DUNG_SAI_NOI;
    doan.iter()
        .map(|d| {
            let mut moi: Vec<Diem> = d.first().copied().into_iter().collect();
            for w in d.windows(2) {
                let (a, b) = (w[0], w[1]);
                let (x0, x1) = (a[0].min(b[0]), a[0].max(b[0]));
                let (y0, y1) = (a[1].min(b[1]), a[1].max(b[1]));
                let mut chen = Vec::new();
                for gx in o(x0 - r)..=o(x1 + r) {
                    for gy in o(y0 - r)..=o(y1 + r) {
                        for &p in o_dau.get(&(gx, gy)).map_or(&[][..], Vec::as_slice) {
                            if p[0] < x0 - r || p[0] > x1 + r || p[1] < y0 - r || p[1] > y1 + r {
                                continue;
                            }
                            if khoa(p) == khoa(a) || khoa(p) == khoa(b) {
                                continue;
                            }
                            let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
                            let l2 = dx * dx + dy * dy;
                            let t = if l2 == 0.0 {
                                0.0
                            } else {
                                (((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2).clamp(0.0, 1.0)
                            };
                            let kc = (p[0] - (a[0] + t * dx)).hypot(p[1] - (a[1] + t * dy));
                            if kc <= r && 0.0 < t && t < 1.0 {
                                chen.push((t, p));
                            }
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
        })
        .collect()
}

fn tach_giao_cat(ds: Vec<Vec<Diem>>) -> Vec<Vec<Diem>> {
    let mut canh = Vec::new();
    for (i, d) in ds.iter().enumerate() {
        for j in 0..d.len().saturating_sub(1) {
            if d[j] != d[j + 1] {
                canh.push((i, j));
            }
        }
    }
    let mut o_cua: HashMap<Khoa, Vec<usize>> = HashMap::new();
    for (c, &(i, j)) in canh.iter().enumerate() {
        let (a, b) = (ds[i][j], ds[i][j + 1]);
        for gx in o(a[0].min(b[0]))..=o(a[0].max(b[0])) {
            for gy in o(a[1].min(b[1]))..=o(a[1].max(b[1])) {
                o_cua.entry((gx, gy)).or_default().push(c);
            }
        }
    }
    let mut chen: HashMap<(usize, usize), Vec<(f64, Diem)>> = HashMap::new();
    let mut da_xet = HashSet::new();
    for cac in o_cua.values() {
        for (x, &c1) in cac.iter().enumerate() {
            let (i1, j1) = canh[c1];
            let (a, b) = (ds[i1][j1], ds[i1][j1 + 1]);
            for &c2 in &cac[x + 1..] {
                let (i2, j2) = canh[c2];
                if i1 == i2 && j1.abs_diff(j2) <= 1 {
                    continue;
                }
                if !da_xet.insert((c1.min(c2), c1.max(c2))) {
                    continue;
                }
                let (c, d) = (ds[i2][j2], ds[i2][j2 + 1]);
                if (0..2)
                    .any(|k| a[k].max(b[k]) < c[k].min(d[k]) || c[k].max(d[k]) < a[k].min(b[k]))
                {
                    continue;
                }
                let (rx, ry) = (b[0] - a[0], b[1] - a[1]);
                let (sx, sy) = (d[0] - c[0], d[1] - c[1]);
                let den = rx * sy - ry * sx;
                if den.abs() < 1e-12 {
                    continue;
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
        return ds;
    }
    ds.iter()
        .enumerate()
        .map(|(i, d)| {
            let mut moi: Vec<Diem> = d.first().copied().into_iter().collect();
            for j in 0..d.len().saturating_sub(1) {
                if let Some(cs) = chen.get_mut(&(i, j)) {
                    sap_theo_t(cs);
                    moi.extend(cs.iter().map(|c| c.1));
                }
                moi.push(d[j + 1]);
            }
            moi
        })
        .collect()
}

/// → (đa giác, số đỉnh, số cạnh, số cạnh cụt đã tỉa); luôn tách chỗ cắt chéo như xuat_ban_do.
pub fn dung_da_giac(doan: &[Vec<Diem>]) -> (Vec<Vec<Diem>>, [usize; 3]) {
    let ds = tach_giao_cat(noi_dau_mut(doan));
    let mut diem: HashMap<Khoa, Diem> = HashMap::new();
    let mut so: HashMap<Khoa, usize> = HashMap::new(); // khóa → số thứ tự đỉnh (thứ tự chèn của dict `ke`)
    let mut toa: Vec<Khoa> = Vec::new();
    let mut ke: Vec<Vec<usize>> = Vec::new();
    for d in &ds {
        let mut truoc: Option<Khoa> = None;
        for &p in d {
            let k = khoa(p);
            diem.entry(k).or_insert(p);
            if let Some(t) = truoc.filter(|&t| t != k) {
                let [a, b] = [t, k].map(|q| {
                    *so.entry(q).or_insert_with(|| {
                        toa.push(q);
                        ke.push(Vec::new());
                        toa.len() - 1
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
    let toa: Vec<Diem> = toa.iter().map(|k| diem[k]).collect();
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
        hang.sort_by(|&a, &b| {
            let g = |h: usize| (toa[h][1] - y0).atan2(toa[h][0] - x0);
            g(a).total_cmp(&g(b))
        });
    }
    let mut da_tham: HashSet<(usize, usize)> = HashSet::new();
    let mut da_giac = Vec::new();
    for u in 0..ke.len() {
        for i in 0..ke[u].len() {
            let (mut a, mut b) = (u, ke[u][i]);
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
                (a, b) = (b, hang[(vt + hang.len() - 1) % hang.len()]);
            }
            if vong.len() >= 3 && dien_tich(&vong) > 1e-6 {
                da_giac.push(vong);
            }
        }
    }
    let so_canh = ke.iter().map(Vec::len).sum::<usize>() / 2;
    let so_dinh = ke.iter().filter(|h| !h.is_empty()).count();
    (da_giac, [so_dinh, so_canh, canh_cut])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hai_thua_chung_canh_va_canh_cut() {
        let doan = vec![
            vec![
                [0.0, 0.0],
                [20.0, 0.0],
                [20.0, 10.0],
                [0.0, 10.0],
                [0.0, 0.0],
            ],
            vec![[10.0, 0.03], [10.0, 10.0]], // đầu mút cách cạnh 3 cm → nối
            vec![[-5.0, 5.0], [3.0, 5.0]],    // cắt chéo, hai đầu là cạnh cụt
        ];
        let (dg, [_, _, cut]) = dung_da_giac(&doan);
        let mut dt: Vec<f64> = dg.iter().map(|d| dien_tich(d).round()).collect();
        dt.sort_by(f64::total_cmp);
        assert_eq!(dt, [100.0, 100.0]);
        assert_eq!(cut, 2);
    }
}
