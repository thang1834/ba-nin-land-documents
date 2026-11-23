//! Dò 4 góc tờ giấy / cuốn GCN: `tim_gcn`, `_the_kin_khung`, `goc_tu_do` của `scripts/may_chu/cat_giay.py`.

use crate::anh::{self, M8, MF, phan_vi, tron};
use crate::da_giac::{
    D2, Tu, chu_vi, cong, dai, dien_tich_f32, dien_tich_n, giao_duong, loi, nhan, nhan_so, ra_f64, tam, tru, xap_xi, xep_vong,
};
use crate::duong::{Duong, doan_thang, gom_duong, huong, huong_cap, lech_huong, ty_le_that};
use crate::hinh;
use crate::mat_na::{self, Bit, nhan_chu_nhat, nhan_elip};
use crate::the::{TY_LE_THE, tim_the};

const GCN_PX: f64 = 1000.0;
const GCN_TY_LE: f64 = 1.41;
const GCN_CHENH: f32 = 16.0;
const GCN_DIEM_MIN: f64 = 0.55;
const GCN_GAN_TOT: f64 = 0.75;
const GCN_CANH_MIN: f64 = 0.45;
const GCN_DIEN_TICH: f64 = 0.08;
const GCN_BUOC: f64 = 2.0;
const GCN_BO_DAU: f64 = 0.06;
const GCN_BONG_CHENH: f32 = 50.0;
const NOI: f64 = 0.015;
const TU_DO_TOI_DA: f64 = 0.9;

/// Một phép đo điểm trên cạnh: mép thật, đo được, điểm ngoài trong ảnh, sát trong là giấy.
type Do4 = [bool; 4];

/// `_DoMep`.
struct DoMep {
    lab: MF,
    giay: Vec<bool>,
    trong_giay: Vec<bool>,
    d: f64,
}

impl DoMep {
    fn moi(lab: MF) -> Self {
        let kenh_l: Vec<f32> = lab.d.iter().step_by(3).copied().collect();
        let p95 = phan_vi(&kenh_l, 95.0) as f32;
        let (sang, bong) = (0.7f32 * p95, 0.4f32 * p95);
        let mut giay = Vec::with_capacity(kenh_l.len());
        let mut trong_giay = Vec::with_capacity(kenh_l.len());
        for p in lab.d.as_chunks::<3>().0 {
            let (l, a, b) = (p[0], p[1] - 128.0, p[2] - 128.0);
            let sac = a.hypot(b);
            let g = (l >= sang && sac <= 30.0) || (a >= 22.0 && l >= 50.0);
            giay.push(g);
            trong_giay.push(g || (l >= bong && sac <= 45.0));
        }
        let d = (0.012 * lab.w.min(lab.h) as f64).max(5.0);
        Self { lab, giay, trong_giay, d }
    }

    fn vi_tri(&self, p: D2) -> Option<usize> {
        let (x, y) = (tron(p[0]), tron(p[1]));
        (x >= 0 && y >= 0 && x < self.lab.w as i64 && y < self.lab.h as i64).then(|| y as usize * self.lab.w + x as usize)
    }

    fn kep(&self, p: D2) -> usize {
        let x = tron(p[0]).clamp(0, self.lab.w as i64 - 1) as usize;
        let y = tron(p[1]).clamp(0, self.lab.h as i64 - 1) as usize;
        y * self.lab.w + x
    }

    /// `mau` cho một điểm `p`, pháp tuyến `n` hướng vào giấy.
    fn mau(&self, p: D2, n: D2) -> Do4 {
        let (t, ng) = (self.vi_tri(cong(p, n, self.d)), self.vi_tri(cong(p, n, -self.d)));
        let mut ok = false;
        if let (Some(t), Some(ng)) = (t, ng) {
            let x = self.kep(cong(p, n, -(3.0 * self.d)));
            let l = |i: usize| self.lab.d[i * 3];
            let trong_la_giay = self.giay[t] || (self.trong_giay[t] && l(t) - l(ng) >= GCN_BONG_CHENH && l(t) - l(x) >= GCN_BONG_CHENH);
            ok = trong_la_giay && !self.giay[ng] && !self.giay[x] && {
                let k = |i: usize| self.lab.d[t * 3 + i] - self.lab.d[ng * 3 + i];
                (k(0) * k(0) + k(1) * k(1) + k(2) * k(2)).sqrt() >= GCN_CHENH
            };
        }
        [ok, t.is_some() && ng.is_some(), ng.is_some(), self.giay[self.kep(cong(p, n, 2.0))]]
    }
}

/// `_gia_tri_canh`: None = cạnh dọc mép khung ảnh, không tính.
fn gia_tri_canh(so: usize, t: [u32; 4]) -> Option<f64> {
    if so < 3 {
        return Some(0.0);
    }
    let s = so as f64;
    if f64::from(t[2]) < 0.5 * s {
        return if f64::from(t[3]) >= 0.8 * s { None } else { Some(0.0) };
    }
    Some(f64::from(t[0]) / f64::from(t[1]).max(1e-9))
}

/// `_DuongMep`: đường thẳng và tổng dồn phép đo mỗi GCN_BUOC điểm, hai phía.
struct DuongMep {
    o: D2,
    u: D2,
    n: D2,
    t0: f64,
    /// [pháp tuyến dương, âm]
    phia: [Vec<[u32; 4]>; 2],
}

impl DuongMep {
    fn moi(m: &DoMep, o: D2, u: D2) -> Self {
        let (w, h) = (m.lab.w as f64, m.lab.h as f64);
        let n = [-u[1], u[0]];
        let r = w.hypot(h);
        let so = (2.0 * r / GCN_BUOC).ceil() as usize;
        let trong: Vec<(f64, D2)> = (0..so)
            .map(|i| {
                let t = -r + i as f64 * GCN_BUOC;
                (t, cong(o, u, t))
            })
            .filter(|(_, p)| p[0] >= -1.0 && p[0] <= w && p[1] >= -1.0 && p[1] <= h)
            .collect();
        let phia = [1.0, -1.0].map(|s| {
            let mut tong = [0u32; 4];
            let mut v = vec![tong];
            for (_, p) in &trong {
                let k = m.mau(*p, [n[0] * s, n[1] * s]);
                for j in 0..4 {
                    tong[j] += u32::from(k[j]);
                }
                v.push(tong);
            }
            v
        });
        Self {
            o,
            u,
            n,
            t0: trong.first().map_or(0.0, |v| v.0),
            phia,
        }
    }

    fn canh(&self, a: D2, b: D2, tam: D2) -> Option<f64> {
        let (x, y) = (nhan(tru(a, self.o), self.u), nhan(tru(b, self.o), self.u));
        let (ta, tb) = (x.min(y), x.max(y));
        let l = tb - ta;
        let c = &self.phia[usize::from(nhan(tru(tam, self.o), self.n) <= 0.0)];
        let cuoi = c.len() as f64 - 1.0;
        let i0 = ((ta + GCN_BO_DAU * l - self.t0) / GCN_BUOC).ceil().clamp(0.0, cuoi) as usize;
        let i1 = (((tb - GCN_BO_DAU * l - self.t0) / GCN_BUOC).floor() + 1.0).clamp(i0 as f64, cuoi) as usize;
        gia_tri_canh(i1 - i0, std::array::from_fn(|k| c[i1][k] - c[i0][k]))
    }
}

/// `_canh_khung`: điểm 4 cạnh của một tứ giác bất kỳ.
fn canh_khung(m: &DoMep, q: &Tu) -> [Option<f64>; 4] {
    let t = tam(q);
    [0, 1, 2, 3].map(|i| {
        let (a, b) = (q[i], q[(i + 1) % 4]);
        let l = dai(tru(b, a));
        if l < 1.0 {
            return Some(0.0);
        }
        let d = tru(b, a).map(|v| v / l);
        let mut n = [-d[1], d[0]];
        let giua = [(a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0];
        if nhan(tru(t, giua), n) < 0.0 {
            n = [-n[0], -n[1]];
        }
        let (dau, cuoi) = (GCN_BO_DAU * l, (1.0 - GCN_BO_DAU) * l);
        let so = ((cuoi - dau) / GCN_BUOC).ceil() as usize;
        let mut tong = [0u32; 4];
        for k in 0..so {
            let v = m.mau(cong(a, d, dau + k as f64 * GCN_BUOC), n);
            for j in 0..4 {
                tong[j] += u32::from(v[j]);
            }
        }
        gia_tri_canh(so, tong)
    })
}

/// `_diem_khung`.
fn diem_khung(e: &[Option<f64>; 4], q: &Tu, w: f64, h: f64) -> Option<(f64, Tu)> {
    let co: Vec<f64> = e.iter().flatten().copied().collect();
    if co.len() < 2 {
        return None;
    }
    let dt = dien_tich_f32(q);
    if dt < GCN_DIEN_TICH * w * h {
        return None;
    }
    let tb = co.iter().sum::<f64>() / co.len() as f64;
    let nho = co.iter().copied().fold(f64::INFINITY, f64::min);
    let mut s = tb * nho.sqrt() * (dt / (0.2 * w * h)).min(1.0) * 0.92f64.powi(4 - co.len() as i32);
    if s < 0.25 {
        return None;
    }
    let qv = xep_vong(q);
    let ty = ty_le_that(&qv, w, h).0;
    let ty = ty.max(1.0 / ty);
    if co.len() == 4 {
        if !(ty > 1.12 && ty < 1.9) {
            return None;
        }
        s *= (-(ty / GCN_TY_LE).ln().abs() * 2.5).exp();
    } else if !(1.0..2.6).contains(&ty) {
        return None;
    }
    (s > 0.0).then_some((s, qv))
}

/// `_khung_vung`: khung theo vùng sáng / vùng đỏ bìa.
fn khung_vung(nho: &M8, lab: &MF) -> Vec<Tu> {
    let (w, h) = (nho.w, nho.h);
    let xam = anh::gauss(&anh::xam(nho), 7, 0.0);
    let otsu = mat_na::otsu(&xam.d);
    let lon = nhan_elip(((0.04 * w.max(h) as f64) as usize | 1).max(9));
    let (n15, n7) = (nhan_chu_nhat(15, 15), nhan_chu_nhat(7, 7));
    let mut ra = vec![];
    for t in [0.8 * otsu, otsu, 1.15 * otsu] {
        for co_do in [false, true] {
            let m = Bit::tu_ham(w, h, |i| {
                f64::from(xam.d[i]) > t || (co_do && lab.d[i * 3 + 1] - 128.0 > 22.0 && lab.d[i * 3] > 60.0)
            });
            let m = m.dong(&n15).mo(&n7);
            for mm in [m.ra_u8(), m.mo(&lon).ra_u8()] {
                let mut vien: Vec<_> = mat_na::vien_ngoai(&mm).into_iter().map(|c| (dien_tich_n(&c), c)).collect();
                vien.sort_by(|a, b| b.0.total_cmp(&a.0));
                for (dt, c) in vien.into_iter().take(3) {
                    if dt < GCN_DIEN_TICH * h as f64 * w as f64 {
                        break;
                    }
                    let cv = chu_vi(&c);
                    for nguon in [&c, &hinh::bao_loi(&c)] {
                        for e in [0.01, 0.02, 0.03, 0.05, 0.08] {
                            let g = ra_f64(&xap_xi(nguon, e * cv));
                            if let Ok(q) = Tu::try_from(g.as_slice())
                                && loi(&g)
                            {
                                ra.push(q);
                                break;
                            }
                        }
                    }
                    if let Some(r) = hinh::min_area_rect(&c) {
                        ra.push(hinh::bon_goc(&r).map(|p| [f64::from(p.0), f64::from(p.1)]));
                    }
                }
            }
        }
    }
    ra
}

/// `_khung_duong` của `cat_giay`: khung ghép từ đường thẳng và bốn mép khung ảnh.
fn khung_duong(nho: &M8, m: &DoMep) -> Vec<(Tu, [Option<f64>; 4])> {
    let (w, h) = (nho.w as f64, nho.h as f64);
    let (lon, be) = (w.max(h), w.min(h));
    let d = doan_thang(&anh::xam(nho), 0.02 * lon);
    let mut ds: Vec<DuongMep> = gom_duong(&d, 4.0, 30)
        .iter()
        .filter(|x| x.dai >= 0.08 * be)
        .map(|x: &Duong| DuongMep::moi(m, x.o, x.u))
        .collect();
    for (o, u) in [
        ([0.0, 0.0], [1.0, 0.0]),
        ([0.0, h - 1.0], [1.0, 0.0]),
        ([0.0, 0.0], [0.0, 1.0]),
        ([w - 1.0, 0.0], [0.0, 1.0]),
    ] {
        ds.push(DuongMep::moi(m, o, u));
    }
    let duong: Vec<Duong> = ds
        .iter()
        .map(|x| Duong {
            o: x.o,
            u: x.u,
            n: x.n,
            dai: 0.0,
        })
        .collect();
    let mut cap = vec![];
    for i in 0..ds.len() {
        for j in i + 1..ds.len() {
            if lech_huong(huong(ds[i].u), huong(ds[j].u)) <= 20f64.to_radians() && nhan(tru(ds[j].o, ds[i].o), ds[i].n).abs() >= 0.25 * be {
                cap.push((i, j, huong_cap(&duong[i], &duong[j])));
            }
        }
    }
    let giao = |a: usize, b: usize| giao_duong(ds[a].o, ds[a].u, ds[b].o, ds[b].u);
    let mut ra = vec![];
    for (x, &(i, j, g1)) in cap.iter().enumerate() {
        for &(p, q, g2) in &cap[x + 1..] {
            if i == p || i == q || j == p || j == q || lech_huong(g1, g2) < 60f64.to_radians() {
                continue;
            }
            let (Some(a), Some(b), Some(c), Some(d)) = (giao(i, p), giao(p, j), giao(j, q), giao(q, i)) else {
                continue;
            };
            let c = [a, b, c, d];
            let ngoai = |v: &D2| v[0] < -0.02 * w || v[1] < -0.02 * h || v[0] > 1.02 * w || v[1] > 1.02 * h;
            if c.iter().any(ngoai) || !loi(&c) {
                continue;
            }
            let t = tam(&c);
            let mut e = [None; 4];
            let dat = [p, j, q, i].iter().enumerate().all(|(k, &l)| {
                e[k] = ds[l].canh(c[k], c[(k + 1) % 4], t);
                e[k].is_none_or(|v| v >= GCN_CANH_MIN)
            });
            if dat {
                ra.push((c.map(|v| [v[0].clamp(0.0, w - 1.0), v[1].clamp(0.0, h - 1.0)]), e));
            }
        }
    }
    ra
}

/// Thu ảnh về cạnh dài `px` bằng INTER_AREA (cỡ làm tròn), trả kèm hệ số.
pub fn thu_ve(img: &M8, px: f64) -> (M8, f64) {
    let k = (px / img.w.max(img.h) as f64).min(1.0);
    if k < 1.0 {
        let (w, h) = (tron(img.w as f64 * k) as usize, tron(img.h as f64 * k) as usize);
        (anh::resize_area(img, w, h, None), k)
    } else {
        (img.clone(), k)
    }
}

/// `tim_gcn`.
pub fn tim_gcn(img: &M8) -> Option<Tu> {
    let (nho, k) = thu_ve(img, GCN_PX);
    let (w, h) = (nho.w as f64, nho.h as f64);
    let lab = anh::lab(&anh::gauss_sigma(&nho, 2.0));
    let vung = khung_vung(&nho, &lab);
    let m = DoMep::moi(lab);
    let mut ung: Vec<(f64, Tu)> = vung.iter().filter_map(|q| diem_khung(&canh_khung(&m, q), q, w, h)).collect();
    ung.extend(khung_duong(&nho, &m).iter().filter_map(|(q, e)| diem_khung(e, q, w, h)));
    let tot = ung.iter().map(|x| x.0).fold(0.0, f64::max);
    let mut chon: Option<(f64, f64, Tu)> = None;
    for (s, q) in ung {
        let dt = dien_tich_f32(&q);
        if s >= GCN_GAN_TOT * tot && chon.is_none_or(|c| dt > c.1) {
            chon = Some((s, dt, q));
        }
    }
    chon.filter(|c| c.0 >= GCN_DIEM_MIN).map(|c| nhan_so(&c.2, 1.0 / k))
}

/// `_the_kin_khung`: ảnh GT đã cắt theo thẻ còn lề trắng.
pub fn the_kin_khung(img: &M8) -> Option<Tu> {
    let k = (600.0 / img.w.max(img.h) as f64).min(1.0);
    let nho = if k < 1.0 {
        let co = |v: usize| tron(v as f64 * k).max(1) as usize;
        anh::resize_area(img, co(img.w), co(img.h), None)
    } else {
        img.clone()
    };
    let (w, h) = (nho.w, nho.h);
    let trang: Vec<bool> = nho
        .d
        .as_chunks::<3>()
        .0
        .iter()
        .map(|p| {
            let (s, v) = anh::sv(p);
            v >= 215 && s <= 40
        })
        .collect();
    let le = |ti: Vec<f64>| -> Option<(usize, usize)> {
        let a = ti.iter().position(|v| *v < 0.9)?;
        let b = ti.iter().rposition(|v| *v < 0.9)?;
        Some((a, b + 1))
    };
    let y = le((0..h)
        .map(|y| trang[y * w..(y + 1) * w].iter().filter(|v| **v).count() as f64 / w as f64)
        .collect())?;
    let x = le((0..w)
        .map(|x| (y.0..y.1).filter(|yy| trang[yy * w + x]).count() as f64 / (y.1 - y.0) as f64)
        .collect())?;
    let (bw, bh) = ((x.1 - x.0) as f64, (y.1 - y.0) as f64);
    let (wf, hf) = (w as f64, h as f64);
    if (bw.max(bh) / bw.min(bh) / TY_LE_THE - 1.0).abs() >= 0.25
        || (if bw >= bh { bw < 0.9 * wf } else { bh < 0.9 * hf })
        || bw * bh >= 0.985 * wf * hf
    {
        return None;
    }
    let (x0, x1, y0, y1) = (x.0 as f64, x.1 as f64, y.0 as f64, y.1 as f64);
    Some([[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(|p| {
        let f = |v: f64, n: usize| f64::from((v as f32 / k as f32).clamp(0.0, n as f32 - 1.0));
        [f(p[0], img.w), f(p[1], img.h)]
    }))
}

/// `nan.kiem_goc`.
fn kiem_goc(goc: &Tu) -> Option<Tu> {
    if goc.iter().flatten().any(|v| !v.is_finite() || *v < -0.01 || *v > 1.01) {
        return None;
    }
    let d = goc.map(|p| p.map(|v| (v.clamp(0.0, 1.0) * 1e4).round_ties_even() / 1e4));
    for i in 0..4 {
        let (a, b, c) = (d[i], d[(i + 1) % 4], d[(i + 2) % 4]);
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) <= 0.0 {
            return None;
        }
    }
    (crate::da_giac::dien_tich(&d) >= 0.05).then_some(d)
}

/// Ảnh dải hẹp mà bản Python thu về một cạnh 0 điểm ảnh — `cv2.resize` báo lỗi nên `goc_tu_do` của Python ném (GT: `cccd._goc_the`
/// thu về 900 px cắt phần lẻ; GCN: `tim_gcn` thu về `GCN_PX` làm tròn): bản Rust không tự trả lời (ảnh rộng 0 làm vòng lặp không dừng /
/// đọc ngoài mảng).
pub fn goc_tu_do_nhuong(img: &M8, gt: bool) -> bool {
    let (px, w, h) = (if gt { 900.0 } else { GCN_PX }, img.w as f64, img.h as f64);
    let k = (px / w.max(h)).min(1.0);
    let ve_0 = |v: f64| if gt { v < 1.0 } else { tron(v) == 0 };
    k < 1.0 && (ve_0(w * k) || ve_0(h * k))
}

/// `goc_tu_do`: góc 0–1 theo ảnh, None khi không chắc (gồm ảnh `goc_tu_do_nhuong` — cầu Python nhường bản Python trước khi gọi).
pub fn goc_tu_do(img: &M8, gt: bool) -> Option<Tu> {
    if goc_tu_do_nhuong(img, gt) {
        return None;
    }
    let (w, h) = (img.w as f64, img.h as f64);
    let (q, toi_da) = if gt {
        if (w.max(h) / w.min(h) / TY_LE_THE - 1.0).abs() < 0.04 {
            return None;
        }
        match the_kin_khung(img) {
            Some(q) => (q, 1.0),
            None => (tim_the(img)?.goc, TU_DO_TOI_DA),
        }
    } else {
        let q = tim_gcn(img)?;
        let t = tam(&q);
        let noi = q.map(|p| {
            let v = cong(t, tru(p, t), 1.0 + NOI);
            [v[0].clamp(0.0, w - 1.0), v[1].clamp(0.0, h - 1.0)]
        });
        (noi, TU_DO_TOI_DA)
    };
    let goc = kiem_goc(&q.map(|p| [p[0] / (w - 1.0), p[1] / (h - 1.0)]))?;
    (crate::da_giac::dien_tich(&goc) < toi_da).then_some(goc)
}
