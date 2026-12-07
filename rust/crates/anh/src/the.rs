//! Dò tấm thẻ CCCD trên ảnh chụp: `tim_the` và các bước của nó, `xoay_the` của `scripts/may_chu/cccd.py`.

use crate::anh::{self, M8, MF, Noi, lay_tuyen_tinh, phan_vi, tron};
use crate::da_giac::{
    D2, Tu, chu_vi, cong, dai, dien_tich, dien_tich_f32, dien_tich_n, giao_duong, giao_loi, loi, nhan, nhan_so, ra_f64, tam, tron_f32, tru,
    xap_xi, xep_vong,
};
use crate::duong::{Doan, dai_doan, doan_thang, gom_duong, huong, huong_cap, lech_huong, ty_le_anh, ty_le_that};
use crate::giay::thu_ve;
use crate::grabcut::{self, grab_cut};
use crate::mat_na::{self, Bit, DiemN, nhan_chu_nhat};
use crate::{hinh, qr};

pub const TY_LE_THE: f64 = 85.6 / 54.0;
const THE_DAI: f64 = 1012.0;
const DIEM_CHAC: f64 = 0.75;
const DIEM_TOI_THIEU: f64 = 0.3;
const NGUONG_NEN: [f32; 6] = [10.0, 15.0, 20.0, 28.0, 38.0, 50.0];
const BU_LECH: (f64, f64) = (0.045, 0.20);
const GRABCUT_PX: f64 = 750.0;
const TIM_PX: f64 = 1000.0;
const BAM_PX: f64 = 1600.0;
const MAU_PX: f64 = 1600.0;
const LECH_TY_LE: f64 = 0.2;
/// Hạt giống k-means của GrabCut (`cv2.setRNGSeed`).
const HAT: u64 = 20_261_111;

// ---------------------------------------------------------------- khung theo màu

/// Ứng viên: điểm, 4 góc.
type UngVien = (f64, Option<Tu>);

fn tu_giac(c: &[DiemN], r: &hinh::ChuNhat) -> Tu {
    let cv = chu_vi(c);
    for e in [0.01, 0.02, 0.03, 0.04, 0.05] {
        let g = ra_f64(&xap_xi(c, e * cv));
        if let Ok(q) = Tu::try_from(g.as_slice())
            && loi(&g)
        {
            return q;
        }
    }
    hinh::bon_goc(r).map(|p| [f64::from(p.0), f64::from(p.1)])
}

fn diem(c: &[DiemN], dt_anh: f64) -> UngVien {
    let a = dien_tich_n(c);
    if a < 0.04 * dt_anh || a > 0.97 * dt_anh {
        return (0.0, None);
    }
    let Some(r) = hinh::min_area_rect(c) else {
        return (0.0, None);
    };
    let goc = tu_giac(c, &r);
    let (cw, ch) = (f64::from(r.w), f64::from(r.h));
    if cw == 0.0 || ch == 0.0 {
        return (0.0, None);
    }
    let ty = cw.max(ch) / cw.min(ch);
    (
        a / (cw * ch) * (-(ty / TY_LE_THE).ln().abs() * 4.0).exp() * (a / (0.15 * dt_anh)).min(1.0),
        Some(goc),
    )
}

fn tot_nhat(m: &M8) -> UngVien {
    let dt = (m.w * m.h) as f64;
    let mut tot: Option<UngVien> = None;
    for c in mat_na::vien_ngoai(m) {
        let d = diem(&c, dt);
        if tot.is_none_or(|t| d.0 > t.0) {
            tot = Some(d);
        }
    }
    tot.unwrap_or((0.0, None))
}

fn trung_vi(mut v: Vec<f32>) -> f32 {
    v.sort_by(f32::total_cmp);
    let n = v.len();
    if n % 2 == 1 { v[n / 2] } else { (v[n / 2 - 1] + v[n / 2]) / 2.0 }
}

/// Điểm ảnh của dải mép 12 px, theo thứ tự ghép của Python (góc lặp hai lần).
fn dai_mep(lab: &MF) -> Vec<[f32; 3]> {
    const B: usize = 12;
    let (w, h) = (lab.w, lab.h);
    let mut v = vec![];
    for y in (0..B.min(h)).chain(h.saturating_sub(B)..h) {
        v.extend((0..w).map(|x| lab.lay3(x, y)));
    }
    for y in 0..h {
        v.extend((0..B.min(w)).chain(w.saturating_sub(B)..w).map(|x| lab.lay3(x, y)));
    }
    v
}

fn kc_mau(a: [f32; 3], b: [f32; 3]) -> f32 {
    let k = |i: usize| a[i] - b[i];
    (k(0) * k(0) + k(1) * k(1) + k(2) * k(2)).sqrt()
}

/// Màu nền (trung vị dải mép), dải mép, khoảng cách màu tới nền của từng điểm.
fn nen(lab: &MF) -> ([f32; 3], Vec<[f32; 3]>, Vec<f32>) {
    let mep = dai_mep(lab);
    let nen = [0, 1, 2].map(|k| trung_vi(mep.iter().map(|p| p[k]).collect()));
    let kc = lab.d.as_chunks::<3>().0.iter().map(|p| kc_mau(*p, nen)).collect();
    (nen, mep, kc)
}

fn va_lo(m: &Bit) -> Bit {
    m.dong(&nhan_chu_nhat(15, 15)).mo(&nhan_chu_nhat(7, 7))
}

fn mat_na_otsu(nho: &M8) -> Bit {
    let lab = anh::lab(&anh::gauss(nho, 7, 0.0));
    let (n, mep, kc) = nen(&lab);
    let lon = kc.iter().copied().fold(0f32, f32::max).max(1.0);
    let kc8: Vec<u8> = kc.iter().map(|v| (v / lon * 255.0).clamp(0.0, 255.0) as u8).collect();
    let lech: Vec<f32> = mep.iter().map(|p| kc_mau(*p, n)).collect();
    let nguong = mat_na::otsu(&kc8).max(phan_vi(&lech, 90.0) / f64::from(lon) * 255.0 * 1.2);
    va_lo(&Bit::tu_ham(nho.w, nho.h, |i| f64::from(kc8[i]) > nguong))
}

fn mat_na_grabcut(nho: &M8, goi_y: &M8) -> M8 {
    let (w0, h0) = (nho.w, nho.h);
    let k = (GRABCUT_PX / w0.max(h0) as f64).min(1.0);
    let (nho, goi_y) = if k < 1.0 {
        let (w, h) = (tron(w0 as f64 * k) as usize, tron(h0 as f64 * k) as usize);
        (&anh::resize_area(nho, w, h, None), &anh::resize_gan(goi_y, w, h))
    } else {
        (nho, goi_y)
    };
    let (w, h) = (nho.w, nho.h);
    let b = tron(8.0 * k).max(4) as usize;
    let mut m = vec![grabcut::PR_BGD; w * h];
    for (i, v) in m.iter_mut().enumerate() {
        let (x, y) = (i % w, i / w);
        if y < b || x < b || y + b >= h || x + b >= w {
            *v = grabcut::BGD;
        }
        if goi_y.d[i] > 0 {
            *v = grabcut::PR_FGD;
        }
    }
    let lo = (tron(25.0 * k) | 1).max(9) as usize;
    let loi = Bit::tu_u8(goi_y).co(&nhan_chu_nhat(lo, lo)).ra_u8();
    m.iter_mut()
        .zip(&loi.d)
        .filter(|(_, l)| **l > 0)
        .for_each(|(v, _)| *v = grabcut::FGD);
    let co_the = m.iter().any(|v| *v == grabcut::FGD || *v == grabcut::PR_FGD);
    if !co_the || !grab_cut(nho, &mut m, 4, HAT) {
        return M8::moi(w0, h0, 1);
    }
    let mut ra = M8 {
        w,
        h,
        c: 1,
        d: m.iter()
            .map(|v| if *v == grabcut::FGD || *v == grabcut::PR_FGD { 255 } else { 0 })
            .collect(),
    };
    if k < 1.0 {
        ra = anh::resize_gan(&ra, w0, h0);
    }
    Bit::tu_u8(&ra).mo(&nhan_chu_nhat(7, 7)).ra_u8()
}

/// `_goc_the`: bốn góc thẻ theo màu (tọa độ ảnh gốc).
pub fn goc_the(img: &M8) -> Option<Tu> {
    let k = (900.0 / img.w.max(img.h) as f64).min(1.0);
    let nho = if k < 1.0 {
        &anh::resize_area(img, (img.w as f64 * k) as usize, (img.h as f64 * k) as usize, None)
    } else {
        img
    };
    let otsu = mat_na_otsu(nho);
    let otsu8 = otsu.ra_u8();
    let canh = mat_na::canny(&anh::gauss(&anh::xam(nho), 5, 0.0), 30, 100);
    let canh = Bit::tu_u8(&canh).gian(&nhan_chu_nhat(5, 5)).ra_u8();
    let mut ung = vec![tot_nhat(&canh), tot_nhat(&otsu8)];
    let kc = nen(&anh::lab(&anh::gauss_sigma(nho, 4.0))).2;
    let mut goi_y: Option<(f64, M8)> = None;
    for nguong in NGUONG_NEN {
        let m = va_lo(&Bit::tu_ham(nho.w, nho.h, |i| kc[i] > nguong)).ra_u8();
        let uv = tot_nhat(&m);
        ung.push(uv);
        if goi_y.as_ref().is_none_or(|g| uv.0 > g.0) {
            goi_y = Some((uv.0, m));
        }
    }
    if ung.iter().all(|u| u.0 < DIEM_CHAC) {
        for m in [Some(&otsu8), goi_y.as_ref().map(|g| &g.1)].into_iter().flatten() {
            if m.d.iter().any(|v| *v > 0) {
                ung.push(tot_nhat(&mat_na_grabcut(nho, m)));
            }
        }
    }
    let mut tot = ung[0];
    for u in &ung[1..] {
        if u.0 > tot.0 {
            tot = *u;
        }
    }
    let goc = tot.1.filter(|_| tot.0 >= DIEM_TOI_THIEU)?;
    Some(goc.map(|p| p.map(|v| f64::from(v as f32 / k as f32))))
}

// ---------------------------------------------------------------- bù tỉ lệ

fn khung_0(w: f64, h: f64, le: f64) -> Tu {
    [[le, le], [w + le, le], [w + le, h + le], [le, h + le]]
}

/// `_chi_tiet_trong` → [trên, dưới, trái, phải].
fn chi_tiet_trong(img: &M8, q: &Tu, rong: f64, cao: f64, day: f64) -> Option<[f64; 4]> {
    const L: usize = 4;
    let (w, h) = (rong as usize, cao as usize);
    let m = hinh::ma_tran(q, &khung_0(w as f64, h as f64, L as f64))?;
    let x = anh::xam(&anh::warp(img, &m, w + 2 * L, h + 2 * L, Noi::TuyenTinhDen)?);
    let lap = anh::laplacian(&x);
    let d = day as usize;
    let tb = |y0: usize, y1: usize, x0: usize, x1: usize| -> f64 {
        let (mut s, mut n) = (0f64, 0usize);
        for y in y0..y1.min(lap.h) {
            for v in &lap.hang(y)[x0.min(lap.w)..x1.clamp(x0, lap.w).min(lap.w)] {
                s += f64::from(v.abs());
                n += 1;
            }
        }
        if n == 0 { 0.0 } else { s / n as f64 }
    };
    let (x0, x1, y0, y1) = (L + w / 10, L + w * 9 / 10, L + h / 10, L + h * 9 / 10);
    Some([
        tb(L + 3, L + d, x0, x1),
        tb((h + L).saturating_sub(d), h + L - 3, x0, x1),
        tb(y0, y1, L + 3, L + d),
        tb(y0, y1, (w + L).saturating_sub(d), w + L - 3),
    ])
}

/// `_mrz_trong`.
fn mrz_trong(img: &M8, q: &Tu, rong: f64, cao: f64) -> Option<f64> {
    let (w, h) = ((rong as usize).max(16), (cao as usize).max(16));
    let m = hinh::ma_tran(q, &khung_0(w as f64, h as f64, 0.0))?;
    let d = dong_mrz(&anh::xam(&anh::warp(img, &m, w, h, Noi::TuyenTinhDen)?));
    (d.len() >= 2).then(|| d.iter().sum::<f64>() / d.len() as f64)
}

/// `_bu_ti_le`.
fn bu_ti_le(img: &M8, goc: &Tu) -> Tu {
    let mut q = tron_f32(&xep_vong(goc));
    let (w, h) = (img.w as f64, img.h as f64);
    let d = |a: D2, b: D2| dai(tru(a, b));
    let doc = d(q[1], q[0]) + d(q[2], q[3]) < d(q[3], q[0]) + d(q[2], q[1]);
    if doc {
        q.rotate_left(1);
    }
    let tra = |mut q: Tu| {
        if doc {
            q.rotate_right(1);
        }
        q
    };
    let [mut tl, mut tr, mut br, mut bl] = q;
    let rong = (d(tr, tl) + d(br, bl)) / 2.0;
    let cao = (d(bl, tl) + d(br, tr)) / 2.0;
    let (lech, bk) = if rong > 0.0 && cao > 0.0 {
        (ty_le_that(&q, w, h).0 / TY_LE_THE, (rong / cao) / TY_LE_THE)
    } else {
        (1.0, 1.0)
    };
    if (lech - 1.0).abs() < BU_LECH.0 || (lech - 1.0).abs() > BU_LECH.1 || (bk - 1.0).abs() < BU_LECH.0 || (lech > 1.0) != (bk > 1.0) {
        return tra(q);
    }
    let day = (rong / TY_LE_THE - cao)
        .abs()
        .min((cao * TY_LE_THE - rong).abs())
        .min(0.08 * cao)
        .max(12.0);
    let Some(ct) = chi_tiet_trong(img, &q, rong, cao, day) else {
        return tra(q);
    };
    let keo = |a: D2, b: D2, k: f64| cong(a, tru(b, a), k);
    if lech > 1.0 {
        let len = mrz_trong(img, &q, rong, cao).map_or(ct[0] >= ct[1], |m| m > 0.5);
        if len {
            (tl, tr) = (keo(bl, tl, lech), keo(br, tr, lech));
        } else {
            (bl, br) = (keo(tl, bl, lech), keo(tr, br, lech));
        }
    } else {
        let k = 1.0 / lech;
        if ct[2] >= ct[3] {
            (tl, bl) = (keo(tr, tl, k), keo(br, bl, k));
        } else {
            (tr, br) = (keo(tl, tr, k), keo(bl, br, k));
        }
    }
    let mut moi = [tl, tr, br, bl];
    if moi
        .iter()
        .any(|p| p[0].min(p[1]) < -0.02 * w.max(h) || p[0] > w * 1.02 || p[1] > h * 1.02)
    {
        moi = q;
    }
    tra(tron_f32(&moi.map(|p| [p[0].clamp(0.0, w - 1.0), p[1].clamp(0.0, h - 1.0)])))
}

// ---------------------------------------------------------------- khung theo đoạn thẳng

/// `_phu`: phần cạnh a→b có đoạn thẳng cùng hướng nằm sát cạnh phủ lên.
fn phu(d: &[Doan], hg: &[D2], a: D2, b: D2) -> f64 {
    let v = tru(b, a);
    let l = dai(v);
    if l < 1.0 || d.is_empty() {
        return 0.0;
    }
    let u = v.map(|x| x / l);
    let n = [-u[1], u[0]];
    let (sin5, gan) = (5f64.to_radians().sin(), (0.012 * l).max(3.0));
    let (lo0, hi0) = (0.06 * l, 0.94 * l);
    let mut doan: Vec<(f64, f64)> = vec![];
    for (s, h) in d.iter().zip(hg) {
        let (p1, p2) = (tru([s[0], s[1]], a), tru([s[2], s[3]], a));
        if nhan(*h, n).abs() <= sin5 && nhan(p1, n).abs().max(nhan(p2, n).abs()) <= gan {
            let (t1, t2) = (nhan(p1, u), nhan(p2, u));
            doan.push((t1.min(t2).clamp(lo0, hi0), t1.max(t2).clamp(lo0, hi0)));
        }
    }
    doan.sort_by(|x, y| x.0.total_cmp(&y.0));
    let (mut tong, mut cuoi) = (0.0, lo0);
    for (lo, hi) in doan {
        if hi > cuoi {
            tong += hi - lo.max(cuoi);
            cuoi = hi;
        }
    }
    tong / (0.88 * l)
}

fn iou(a: &Tu, b: &Tu) -> f64 {
    let (a, b) = (tron_f32(a), tron_f32(b));
    let g = giao_loi(&a, &b);
    let hop = dien_tich(&a) + dien_tich(&b) - g;
    if hop > 0.0 { g / hop } else { 0.0 }
}

/// Bản đồ màu BGR 0–1 (f32) cạnh dài ≤ MAU_PX; thứ tự kênh không ảnh hưởng ngoài độ sáng.
fn ban_do_mau(img: &M8) -> (MF, f64) {
    let (nho, k) = thu_ve(img, MAU_PX);
    let mut d = Vec::with_capacity(nho.d.len());
    for p in nho.d.as_chunks::<3>().0 {
        d.extend([p[2], p[1], p[0]].map(|v| f32::from(v) / 255.0));
    }
    (
        MF {
            w: nho.w,
            h: nho.h,
            c: 3,
            d,
        },
        k,
    )
}

fn luma(c: [f32; 3]) -> f32 {
    0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
}

fn cheb(a: [f32; 3], b: [f32; 3]) -> f32 {
    (a[0] - b[0]).abs().max((a[1] - b[1]).abs()).max((a[2] - b[2]).abs())
}

/// `_mep_mau` cho một điểm: thấy mép thẻ → nền dọc pháp tuyến không.
fn co_mep(m: &MF, p: D2, nv: D2, dai: f64) -> bool {
    const W: usize = 3;
    let reach = dai.ceil() as i64;
    let mut c: Vec<[f32; 3]> = vec![];
    for s in -reach - W as i64..=reach + W as i64 {
        let (x, y) = ((p[0] + nv[0] * s as f64) as f32, (p[1] + nv[1] * s as f64) as f32);
        if !(x >= 0.0 && x <= (m.w - 1) as f32 && y >= 0.0 && y <= (m.h - 1) as f32) {
            return false;
        }
        c.push(lay_tuyen_tinh(m, x, y));
    }
    let n = c.len();
    let mut cs = vec![[0f32; 3]];
    let mut tich = [0f32; 3];
    for v in &c {
        for k in 0..3 {
            tich[k] += v[k];
        }
        cs.push(tich);
    }
    let tb = |a: usize, b: usize| -> [f32; 3] { std::array::from_fn(|k| (cs[b][k] - cs[a][k]) / W as f32) };
    let (sau, xa) = (tb(0, W), tb(n - W, n));
    let lx = luma(xa);
    let sang_trong = luma(sau) >= lx;
    let idx: Vec<usize> = (W..=2 * reach as usize + W).collect();
    let manh: Vec<f32> = idx
        .iter()
        .map(|&i| {
            let (t, ng) = (tb(i - W, i), tb(i + 1, i + W + 1));
            if (luma(t) > luma(ng)) == sang_trong { cheb(t, ng) } else { 0.0 }
        })
        .collect();
    let lon = manh.iter().copied().fold(0f32, f32::max);
    if lon < 0.05 {
        return false;
    }
    let mut cd = vec![0u32];
    for v in &c {
        let lc = luma(*v);
        let ti = if lc > 0.02 { lx / lc.max(1e-6) } else { 0.0 };
        let bong = sang_trong && lc < lx && lc > 0.02 && cheb(v.map(|x| x * ti), xa) <= 0.15;
        let tr = *cd.last().unwrap_or(&0);
        cd.push(tr + u32::from(cheb(*v, xa) <= 0.1 || bong));
    }
    let san = (0.25 * lon).max(0.05);
    for (j, v) in manh.iter().enumerate() {
        if *v < san {
            continue;
        }
        let dau = idx[j] + W + 1;
        let con = n - dau;
        if con < 2 * W {
            return false;
        }
        if cd[dau + 2 * W] - cd[dau] < 2 * W as u32 || f64::from(cd[n] - cd[dau]) < 0.85 * con as f64 {
            continue;
        }
        return true;
    }
    false
}

/// `_xac_nhan`: phần điểm thấy mép trên từng cạnh; None = không đo được.
fn xac_nhan(m: &MF, q: &Tu, ti_le: f64) -> [Option<f64>; 4] {
    const SO: usize = 24;
    let t = tam(q);
    let dc = [0, 1, 2, 3].map(|i| dai(tru(q[(i + 1) % 4], q[i])));
    let dai_do = (ti_le * dc.iter().copied().fold(f64::INFINITY, f64::min)).max(3.0);
    [0, 1, 2, 3].map(|i| {
        let (a, b) = (q[i], q[(i + 1) % 4]);
        let d = tru(b, a).map(|v| v / dc[i].max(1e-9));
        let mut n = [-d[1], d[0]];
        let giua = [(a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0];
        if nhan(tru(giua, t), n) < 0.0 {
            n = [-n[0], -n[1]];
        }
        let diem: Vec<D2> = (0..SO)
            .map(|k| cong(a, d, dc[i] * (0.1 + 0.8 * k as f64 / (SO - 1) as f64)))
            .filter(|p| {
                let x = cong(*p, n, dai_do + 4.0);
                x[0] >= 0.0 && x[1] >= 0.0 && x[0] <= (m.w - 1) as f64 && x[1] <= (m.h - 1) as f64
            })
            .collect();
        if (diem.len() as f64) < 0.3 * SO as f64 {
            return None;
        }
        Some(diem.iter().filter(|p| co_mep(m, **p, n, dai_do)).count() as f64 / diem.len() as f64)
    })
}

#[derive(Clone, Copy, PartialEq)]
enum Nguon {
    Duong,
    Them,
    GoiY,
}

struct Cham {
    c: Tu,
    diem: f64,
    nguon: Nguon,
    xn: f64,
}

/// `_khung_duong` của `cccd`.
fn khung_duong(img: &M8, goi_y: Option<&Tu>, them: Option<&Tu>) -> Option<(Tu, Nguon)> {
    let (nho, k) = thu_ve(img, TIM_PX);
    let (w, h) = (nho.w as f64, nho.h as f64);
    let (lon, be, dt_anh) = (w.max(h), w.min(h), w * h);
    let d = doan_thang(&anh::xam(&nho), 0.015 * lon);
    let dai_hon: Vec<Doan> = d.iter().copied().filter(|x| dai_doan(x) >= 0.02 * lon).collect();
    let ds: Vec<_> = gom_duong(&dai_hon, 3.0, 36).into_iter().filter(|x| x.dai >= 0.04 * be).collect();
    let hg: Vec<f64> = ds.iter().map(|x| huong(x.u)).collect();
    let mut cap = vec![];
    for i in 0..ds.len() {
        for j in i + 1..ds.len() {
            let l = lech_huong(hg[i], hg[j]);
            if l > 25f64.to_radians() {
                continue;
            }
            let tach = nhan(tru(ds[j].o, ds[i].o), ds[i].n).abs();
            if tach >= 0.08 * be {
                cap.push((i, j, tach, huong_cap(&ds[i], &ds[j]), l));
            }
        }
    }
    let giao = |a: usize, b: usize| giao_duong(ds[a].o, ds[a].u, ds[b].o, ds[b].u);
    let mut ung: Vec<(Tu, f64, f64)> = vec![];
    for (x, &(i, j, t1, g1, h1)) in cap.iter().enumerate() {
        for &(p, q, t2, g2, h2) in &cap[x + 1..] {
            let ti = t1.max(t2) / t1.min(t2);
            if i == p || i == q || j == p || j == q || lech_huong(g1, g2) < 60f64.to_radians() || !(ti > 1.25 && ti < 2.0) {
                continue;
            }
            let (Some(a), Some(b), Some(c), Some(e)) = (giao(i, p), giao(p, j), giao(j, q), giao(q, i)) else {
                continue;
            };
            let c = [a, b, c, e];
            if c.iter()
                .any(|v| v[0] < -0.02 * w || v[1] < -0.02 * h || v[0] > 1.02 * w || v[1] > 1.02 * h)
            {
                continue;
            }
            let c = xep_vong(&c);
            let dt = dien_tich_f32(&c);
            if dt < 0.03 * dt_anh || !loi(&c) {
                continue;
            }
            let bk = ty_le_anh(&c);
            let bk = bk.max(1.0 / bk);
            if !(bk > 1.05 && bk < 2.6) {
                continue;
            }
            let (ty, uoc) = ty_le_that(&c, w, h);
            if h1.max(h2) > 12f64.to_radians() && !uoc {
                continue;
            }
            let ty = ty.max(1.0 / ty);
            if (ty / TY_LE_THE).ln().abs() <= LECH_TY_LE {
                ung.push((c, ty, dt));
            }
        }
    }
    let hd: Vec<D2> = d.iter().map(|x| tru([x[2], x[3]], [x[0], x[1]]).map(|v| v / dai_doan(x))).collect();
    let tran = |ty: f64, dt: f64| (-(ty / TY_LE_THE).ln().abs() * 6.0).exp() * (dt / (0.08 * dt_anh)).min(1.0);
    let so_bo = |c: &Tu, ty: f64, dt: f64, la_gy: bool| {
        let ph = [0, 1, 2, 3].map(|e| phu(&d, &hd, c[e], c[(e + 1) % 4]));
        let tb = ph.iter().sum::<f64>() / 4.0;
        let (nho, lon) = (
            ph.iter().copied().fold(f64::INFINITY, f64::min),
            ph.iter().copied().fold(0.0, f64::max),
        );
        let p = if la_gy { 0.15 + tb } else { tb * (0.6 + 0.4 * nho / lon.max(1e-6)) };
        p * tran(ty, dt)
    };
    let tr_ung: Vec<f64> = ung.iter().map(|u| tran(u.1, u.2)).collect();
    let mut thu_tu: Vec<usize> = (0..ung.len()).collect();
    thu_tu.sort_by(|&a, &b| tr_ung[b].total_cmp(&tr_ung[a]));
    const SO_XET: usize = 12;
    let mut tot: Vec<(f64, usize)> = vec![];
    for i in thu_tu {
        if tot.len() >= SO_XET && tr_ung[i] * (1.0 + 1e-9) < -tot[tot.len() - 1].0 {
            break;
        }
        let (c, ty, dt) = &ung[i];
        tot.push((-so_bo(c, *ty, *dt, false), i));
        tot.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        tot.truncate(SO_XET);
    }
    let mut xep: Vec<(f64, Tu, Nguon)> = tot.iter().map(|(am, i)| (-am, ung[*i].0, Nguon::Duong)).collect();
    let (m, km) = ban_do_mau(img);
    let ve_nho = |c: &Tu| xep_vong(&nhan_so(c, k));
    let cham_mau = |c: &Tu, la_gy: bool| {
        let ty = ty_le_that(c, w, h).0;
        so_bo(c, ty.max(1.0 / ty), dien_tich_f32(c), la_gy)
    };
    if let Some(c) = them {
        let c = ve_nho(c);
        xep.push((cham_mau(&c, false), c, Nguon::Them));
    }
    let ra_mau = |c: &Tu| c.map(|p| p.map(|v| v / k * km));
    let gy = goi_y.map(ve_nho);
    let mut tin_gy = false;
    if let Some(gy) = &gy {
        xep.push((cham_mau(gy, true), *gy, Nguon::GoiY));
        let xn: Vec<f64> = xac_nhan(&m, &ra_mau(gy), 0.07).into_iter().flatten().collect();
        let nho = xn.iter().copied().fold(f64::INFINITY, f64::min);
        tin_gy = xn.len() >= 3 && nho >= 0.25 && xn.iter().sum::<f64>() / xn.len() as f64 >= 0.5;
    }
    let mut cham: Vec<Cham> = vec![];
    let (mut tot, mut mau_tot): (Option<usize>, Option<usize>) = (None, None);
    for (diem, c, nguon) in xep {
        let trung = match (&gy, nguon) {
            (_, Nguon::GoiY) => 1.0,
            (Some(g), _) => iou(&c, g),
            _ => 0.0,
        };
        if tin_gy && trung < 0.8 {
            continue;
        }
        let xn = xac_nhan(&m, &ra_mau(&c), 0.035);
        let thay = if xn.iter().filter(|v| v.is_none()).count() == 1 { 0.6 } else { 0.0 };
        let xn = xn.map(|v| v.unwrap_or(thay));
        let tb = xn.iter().sum::<f64>() / 4.0;
        let nho = xn.iter().copied().fold(f64::INFINITY, f64::min);
        let mut diem = diem * ((0.1 + 0.9 * tb) * (0.15 + 0.85 * nho));
        if tin_gy {
            diem *= trung * trung;
        }
        cham.push(Cham { c, diem, nguon, xn: tb });
        let i = cham.len() - 1;
        if diem > tot.map_or(0.0, |t| cham[t].diem) {
            tot = Some(i);
        }
        if nguon != Nguon::Duong && diem > mau_tot.map_or(0.0, |t| cham[t].diem) {
            mau_tot = Some(i);
        }
    }
    let mut t = tot?;
    let trong = tron_f32(&cham[t].c);
    let (dt, diem_t) = (dien_tich(&trong), cham[t].diem);
    let mut bao: Option<usize> = None;
    for (i, x) in cham.iter().enumerate() {
        if x.nguon == Nguon::Them && x.xn >= 0.6 && x.diem >= 0.35 * diem_t {
            let c = tron_f32(&x.c);
            if dien_tich(&c) >= 1.15 * dt && giao_loi(&c, &trong) >= 0.92 * dt && bao.is_none_or(|b| x.diem > cham[b].diem) {
                bao = Some(i);
            }
        }
    }
    t = bao.unwrap_or(t);
    if cham[t].nguon == Nguon::Duong && cham[t].xn < 0.55 {
        t = mau_tot.unwrap_or(t);
    }
    Some((tron_f32(&nhan_so(&cham[t].c, 1.0 / k)), cham[t].nguon))
}

/// `_bam_doan`: bám 4 cạnh vào đoạn thẳng ở độ phân giải cao.
fn bam_doan(img: &M8, q: &Tu, ti_le: f64) -> Option<Tu> {
    let (w, h) = (img.w as i64, img.h as i64);
    let nho = |k: usize| q.iter().map(|p| p[k]).fold(f64::INFINITY, f64::min).floor() as i64;
    let lon = |k: usize| q.iter().map(|p| p[k]).fold(f64::NEG_INFINITY, f64::max).ceil() as i64;
    let (x0, y0, x1, y1) = (nho(0), nho(1), lon(0), lon(1));
    let le = (0.06 * (x1 - x0).max(y1 - y0) as f64) as i64;
    let (x0, y0, x1, y1) = ((x0 - le).max(0), (y0 - le).max(0), (x1 + le).min(w), (y1 + le).min(h));
    if x1 - x0 < 16 || y1 - y0 < 16 {
        return None;
    }
    let cat = img.cat(x0 as usize, y0 as usize, x1 as usize, y1 as usize);
    let (nho, k) = thu_ve(&cat, BAM_PX);
    let (x0, y0) = (x0 as f64, y0 as f64);
    let d: Vec<Doan> = doan_thang(&anh::xam(&nho), 4.0)
        .iter()
        .map(|s| [s[0] / k + x0, s[1] / k + y0, s[2] / k + x0, s[3] / k + y0])
        .collect();
    if d.is_empty() {
        return None;
    }
    let ls: Vec<f64> = d.iter().map(dai_doan).collect();
    let t = tam(q);
    let dc = [0, 1, 2, 3].map(|i| dai(tru(q[(i + 1) % 4], q[i])));
    let dai_do = (6.0 / k).max(ti_le * dc.iter().copied().fold(f64::INFINITY, f64::min));
    let gop = 1.5 / k;
    let mut duong: Vec<(D2, D2)> = vec![];
    for i in 0..4 {
        let (a, b, l) = (q[i], q[(i + 1) % 4], dc[i]);
        let u = tru(b, a).map(|v| v / l);
        let mut n = [-u[1], u[0]];
        let giua = [(a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0];
        if nhan(tru(giua, t), n) < 0.0 {
            n = [-n[0], -n[1]];
        }
        // mỗi đoạn: (s1, s2, t1, t2, dài)
        let sin4 = 4f64.to_radians().sin();
        let mut chon: Vec<[f64; 5]> = vec![];
        for (s, ld) in d.iter().zip(&ls) {
            let (p1, p2) = (tru([s[0], s[1]], a), tru([s[2], s[3]], a));
            let (s1, s2, t1, t2) = (nhan(p1, n), nhan(p2, n), nhan(p1, u), nhan(p2, u));
            let hg = [(s[2] - s[0]) / ld, (s[3] - s[1]) / ld];
            if nhan(hg, n).abs() <= sin4 && s1.abs() <= dai_do && s2.abs() <= dai_do && t1.max(t2) > 0.03 * l && t1.min(t2) < 0.97 * l {
                chon.push([s1, s2, t1, t2, *ld]);
            }
        }
        if chon.is_empty() {
            duong.push((a, u));
            continue;
        }
        let sm = |x: &[f64; 5]| (x[0] + x[1]) / 2.0;
        chon.sort_by(|x, y| sm(x).total_cmp(&sm(y)));
        let mut nhom: Vec<Vec<[f64; 5]>> = vec![];
        let mut truoc = f64::NEG_INFINITY;
        for x in chon {
            let v = sm(&x);
            match nhom.last_mut() {
                Some(g) if v - truoc <= gop => g.push(x),
                _ => nhom.push(vec![x]),
            }
            truoc = v;
        }
        let pu: Vec<f64> = nhom
            .iter()
            .map(|g| g.iter().map(|x| x[2].max(x[3]).clamp(0.0, l) - x[2].min(x[3]).clamp(0.0, l)).sum())
            .collect();
        let lon = pu.iter().copied().fold(f64::NEG_INFINITY, f64::max);
        if lon < 0.08 * l {
            duong.push((a, u));
            continue;
        }
        let dat = |v: &f64| if ti_le <= 0.03 { *v >= 0.6 * lon } else { *v == lon };
        let g = &nhom[pu.iter().position(dat).unwrap_or(0)];
        // bình phương tối thiểu s = c0 + c1·t, trọng số độ dài
        let (mut sw, mut st, mut stt, mut ss, mut sts) = (0.0, 0.0, 0.0, 0.0, 0.0);
        for x in g {
            for (tv, sv) in [(x[2], x[0]), (x[3], x[1])] {
                sw += x[4];
                st += x[4] * tv;
                ss += x[4] * sv;
            }
        }
        let (tb, sb) = (st / sw, ss / sw);
        for x in g {
            for (tv, sv) in [(x[2], x[0]), (x[3], x[1])] {
                stt += x[4] * (tv - tb) * (tv - tb);
                sts += x[4] * (tv - tb) * (sv - sb);
            }
        }
        let c1 = if stt > 0.0 { sts / stt } else { 0.0 };
        let c0 = sb - c1 * tb;
        let hg = cong(u, n, c1);
        let dh = dai(hg);
        duong.push((cong(a, n, c0), hg.map(|v| v / dh)));
    }
    let mut moi = [[0f64; 2]; 4];
    for i in 0..4 {
        let (p, r) = (duong[(i + 3) % 4], duong[i]);
        let x = giao_duong(p.0, p.1, r.0, r.1)?;
        if dai(tru(x, q[i])) > 2.0 * dai_do {
            return None;
        }
        moi[i] = x;
    }
    let (cu, dt) = (dien_tich(q), dien_tich(&moi));
    (0.85 * cu <= dt && dt <= 1.18 * cu).then(|| tron_f32(&moi))
}

/// Kết quả dò thẻ: 4 góc, đã bám mép chưa.
pub struct The {
    pub goc: Tu,
    pub bam: bool,
}

/// `tim_the`.
pub fn tim_the(img: &M8) -> Option<The> {
    let gy = goc_the(img).map(|g| tron_f32(&xep_vong(&g)));
    let mut gy_bam = gy;
    let mut da_bam = false;
    for ti in [0.06, 0.025] {
        if let Some(q2) = gy_bam.and_then(|g| bam_doan(img, &g, ti)) {
            gy_bam = Some(q2);
            da_bam = true;
        }
    }
    let bam_tot = gy_bam.filter(|_| da_bam);
    let (mut q, nguon) = match (khung_duong(img, gy.as_ref(), bam_tot.as_ref()), bam_tot) {
        (None | Some((_, Nguon::GoiY)), Some(b)) => (b, Nguon::Them),
        (Some(k), _) => k,
        (None, None) => (gy?, Nguon::GoiY),
    };
    let mut bam = nguon == Nguon::Them;
    if nguon == Nguon::Duong
        && let Some(q2) = bam_doan(img, &q, 0.025)
    {
        (q, bam) = (q2, true);
    }
    let bu = bu_ti_le(img, &q);
    let v = xep_vong(&q);
    if bu.iter().flatten().zip(v.iter().flatten()).any(|(a, b)| (a - b).abs() > 1.0) {
        return Some(match bam_doan(img, &bu, 0.04) {
            Some(goc) => The { goc, bam: true },
            None => The { goc: bu, bam: false },
        });
    }
    Some(The { goc: bu, bam })
}

// ---------------------------------------------------------------- chiều thẻ

/// `_dong_mrz`: tâm (0–1) các dòng chữ dài kiểu MRZ.
pub fn dong_mrz(xam: &M8) -> Vec<f64> {
    let (w, h) = (xam.w as f64, xam.h as f64);
    let bw = mat_na::nguong_tb(xam, 31, 15, true).dong(&nhan_chu_nhat(((w * 0.03) as usize).max(3), 3));
    mat_na::vung_lien(&bw.ra_u8())
        .into_iter()
        .filter(|v| v.2 as f64 >= 0.6 * w && (0.015 * h..=0.09 * h).contains(&(v.3 as f64)))
        .map(|v| (v.1 as f64 + v.3 as f64 / 2.0) / h)
        .collect()
}

/// `_lon_nguoc`. None khi không chắc trùng bản Python: không có ba dòng MRZ rõ ở một phía mà mã QR không giải được — `_vi_tri_qr` của
/// Python vẫn thấy vị trí mã hỏng (zxing-cpp `return_errors`, bộ dò QR của OpenCV), bản Rust dò vị trí mã hỏng yếu hơn (thử nghiệm
/// `thu-nghiem/anh` mục 2: 4/259 thẻ khác chiều) nên nhường.
fn lon_nguoc(the: &M8) -> Option<bool> {
    let xam = anh::xam(the);
    let dong = dong_mrz(&xam);
    let duoi = dong.iter().filter(|y| **y > 0.55).count();
    let tren = dong.iter().filter(|y| **y < 0.45).count();
    if duoi >= 2 && tren == 0 {
        return Some(false);
    }
    if tren >= 2 && duoi == 0 {
        return Some(true);
    }
    qr::vi_tri_giai_duoc(&xam).map(|q| q[0] < 0.45 && q[1] > 0.55)
}

/// `xoay_the`: số độ xoay theo chiều kim đồng hồ cho thẻ nằm ngang, đúng chiều. None: không chắc (`lon_nguoc`), để bản Python xét.
pub fn xoay_the(the: &M8) -> Option<u32> {
    let k = THE_DAI / the.w.max(the.h) as f64;
    let thu;
    let mut the = the;
    if k < 0.75 {
        let co = |v: usize| tron(v as f64 * k) as usize;
        thu = anh::resize_area(the, co(the.w), co(the.h), Some(k));
        the = &thu;
    }
    if the.h > the.w {
        return lon_nguoc(&the.xoay_90_nguoc()).map(|n| if n { 90 } else { 270 });
    }
    lon_nguoc(the).map(|n| if n { 180 } else { 0 })
}

// ---------------------------------------------------------------- đánh giá ảnh thẻ đã cắt

/// `cccd.NGUONG_NET`: phân vị 90 phương sai Laplacian theo ô dưới mức này → ảnh mờ.
const NGUONG_NET: f64 = 25.0;
/// `cccd.NGUONG_CHOI`: phần mặt thẻ cháy sáng thành mảng quá mức này → lóa đèn.
const NGUONG_CHOI: f64 = 0.012;
/// `cccd.NGUONG_TOI`: độ sáng trung bình mặt thẻ dưới mức này → ảnh tối.
const NGUONG_TOI: f64 = 70.0;

/// Phần của `cccd.danh_gia` tính được trên ẢNH THẺ ĐÃ CẮT (trình duyệt cắt sẵn — không có ảnh chụp gốc lẫn 4 góc): 'ảnh mờ', 'lóa đèn
/// trên thẻ', 'ảnh tối' theo đúng thứ tự và ngưỡng của bản Python. Hai lời cần 4 góc trên ảnh chụp ('thẻ nhỏ quá…', 'thẻ chạm mép ảnh…')
/// không tính. `the`: ảnh thẻ BGR.
pub fn danh_gia_the(the: &M8) -> Vec<&'static str> {
    let mut ra = vec![];
    if the.c != 3 || the.w < 8 || the.h < 6 {
        return ra;
    }
    let xam = anh::xam(the);
    let (w, h) = (xam.w, xam.h);
    let lap = anh::laplacian(&xam);
    let mut o = Vec::with_capacity(24);
    for r in 1..5 {
        for c in 1..7 {
            let (y0, y1, x0, x1) = (r * h / 6, (r + 1) * h / 6, c * w / 8, (c + 1) * w / 8);
            let n = ((y1 - y0) * (x1 - x0)) as f64;
            let (mut s, mut s2) = (0f64, 0f64);
            for y in y0..y1 {
                for &v in &lap.hang(y)[x0..x1] {
                    let v = f64::from(v);
                    s += v;
                    s2 += v * v;
                }
            }
            let tb = s / n;
            o.push((s2 / n - tb * tb).max(0.0) as f32);
        }
    }
    if phan_vi(&o, 90.0) < NGUONG_NET {
        ra.push("ảnh mờ");
    }
    let mut chay = MF::moi(w, h, 1);
    for (o, p) in chay.d.iter_mut().zip(the.d.as_chunks::<3>().0) {
        *o = if p.iter().all(|&x| x >= 252) { 1.0 } else { 0.0 };
    }
    let mo = anh::blur_f32(&chay, 15, anh::Vien::Guong);
    let phan = mo.d.iter().filter(|&&v| v >= 0.9).count() as f64 / mo.d.len() as f64;
    if phan > NGUONG_CHOI {
        ra.push("lóa đèn trên thẻ");
    }
    let sang = xam.d.iter().map(|&v| f64::from(v)).sum::<f64>() / xam.d.len() as f64;
    if sang < NGUONG_TOI {
        ra.push("ảnh tối");
    }
    ra
}

#[cfg(test)]
mod danh_gia {
    use super::danh_gia_the;
    use crate::anh::M8;

    fn phang(v: u8) -> M8 {
        M8 {
            w: 80,
            h: 50,
            c: 3,
            d: vec![v; 80 * 50 * 3],
        }
    }

    #[test]
    fn the_toi_phang_la_mo_va_toi() {
        assert_eq!(danh_gia_the(&phang(30)), vec!["ảnh mờ", "ảnh tối"]);
    }

    #[test]
    fn the_trang_chay_la_loa() {
        assert_eq!(danh_gia_the(&phang(255)), vec!["ảnh mờ", "lóa đèn trên thẻ"]);
    }

    #[test]
    fn the_ro_khong_canh_bao() {
        let mut a = phang(0);
        for (i, p) in a.d.as_chunks_mut::<3>().0.iter_mut().enumerate() {
            p.fill(if (i % 80 + i / 80) % 2 == 0 { 200 } else { 60 });
        }
        assert!(danh_gia_the(&a).is_empty());
    }
}
