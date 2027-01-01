//! `cv2.grabCut` (GC_INIT_WITH_MASK): k-means++ chọn 5 màu mỗi phía bằng bộ sinh số của OpenCV, mô hình Gauss hỗn hợp, cắt đồ thị
//! Boykov–Kolmogorov theo đúng trình tự `GCGraph` (thứ tự quyết định các điểm trung lập thuộc phía nào).

use crate::anh::M8;

pub const BGD: u8 = 0;
pub const FGD: u8 = 1;
pub const PR_BGD: u8 = 2;
pub const PR_FGD: u8 = 3;

const K: usize = 5;

/// `cv::RNG`.
struct Rng(u64);

impl Rng {
    fn tiep(&mut self) -> u32 {
        self.0 = u64::from(self.0 as u32) * 4_164_903_690 + (self.0 >> 32);
        self.0 as u32
    }

    fn thuc(&mut self) -> f64 {
        let t = self.tiep();
        let v = (u64::from(t) << 32) | u64::from(self.tiep());
        v as f64 * 5.421_010_862_427_522e-20
    }
}

fn kc2(a: &[f32; 3], b: &[f32; 3]) -> f32 {
    let mut s = 0f32;
    for k in 0..3 {
        let t = a[k] - b[k];
        s += t * t;
    }
    s
}

fn tam_pp(d: &[[f32; 3]], k: usize, rng: &mut Rng) -> Vec<[f32; 3]> {
    let n = d.len();
    let mut tam = vec![(rng.tiep() as usize) % n];
    let mut kc: Vec<f32> = d.iter().map(|v| kc2(v, &d[tam[0]])).collect();
    let mut tong: f64 = kc.iter().map(|v| f64::from(*v)).sum();
    for _ in 1..k {
        let mut tot: Option<(f64, usize, Vec<f32>)> = None;
        for _ in 0..3 {
            let mut p = rng.thuc() * tong;
            let mut ci = 0;
            while ci < n - 1 {
                p -= f64::from(kc[ci]);
                if p <= 0.0 {
                    break;
                }
                ci += 1;
            }
            let moi: Vec<f32> = d.iter().zip(&kc).map(|(v, c)| kc2(v, &d[ci]).min(*c)).collect();
            let s: f64 = moi.iter().map(|v| f64::from(*v)).sum();
            if tot.as_ref().is_none_or(|t| s < t.0) {
                tot = Some((s, ci, moi));
            }
        }
        if let Some((s, ci, moi)) = tot {
            tam.push(ci);
            tong = s;
            kc = moi;
        }
    }
    tam.iter().map(|&i| d[i]).collect()
}

/// `kmeans(..., MAX_ITER 10, KMEANS_PP_CENTERS)` → nhãn.
fn kmeans(d: &[[f32; 3]], rng: &mut Rng) -> Vec<usize> {
    let k = K.min(d.len());
    let gan_nhan = |tam: &[[f32; 3]]| -> Vec<usize> {
        d.iter()
            .map(|v| {
                let (mut tot, mut nho) = (0, f64::MAX);
                for (i, t) in tam.iter().enumerate() {
                    let c = f64::from(kc2(v, t));
                    if c < nho {
                        (nho, tot) = (c, i);
                    }
                }
                tot
            })
            .collect()
    };
    let mut tam = tam_pp(d, k, rng);
    let mut nhan = gan_nhan(&tam);
    for lan in 2..=10 {
        let cu = std::mem::replace(&mut tam, vec![[0f32; 3]; k]);
        let mut dem = vec![0usize; k];
        for (v, &n) in d.iter().zip(&nhan) {
            for j in 0..3 {
                tam[n][j] += v[j];
            }
            dem[n] += 1;
        }
        for i in 0..k {
            if dem[i] > 0 {
                continue;
            }
            // cụm rỗng: lấy điểm xa tâm nhất của cụm đông nhất
            let mut dong = 0;
            for j in 1..k {
                if dem[dong] < dem[j] {
                    dong = j;
                }
            }
            let he = 1.0 / dem[dong] as f32;
            let tb = tam[dong].map(|v| v * he);
            let (mut xa, mut tai) = (0f64, 0);
            for (j, v) in d.iter().enumerate() {
                if nhan[j] == dong {
                    let c = f64::from(kc2(v, &tb));
                    if xa <= c {
                        (xa, tai) = (c, j);
                    }
                }
            }
            dem[dong] -= 1;
            dem[i] += 1;
            nhan[tai] = i;
            for j in 0..3 {
                tam[dong][j] -= d[tai][j];
                tam[i][j] += d[tai][j];
            }
        }
        let mut dich = 0f64;
        for i in 0..k {
            let he = 1.0 / dem[i] as f32;
            let mut s = 0f64;
            for j in 0..3 {
                tam[i][j] *= he;
                let t = f64::from(tam[i][j] - cu[i][j]);
                s += t * t;
            }
            dich = dich.max(s);
        }
        let eps = f64::from(f32::EPSILON);
        if lan == 10 || dich <= eps * eps {
            break;
        }
        nhan = gan_nhan(&tam);
    }
    nhan
}

/// Một thành phần Gauss.
#[derive(Clone, Copy, Default)]
struct Tp {
    he: f64,
    tb: [f64; 3],
    nghich: [[f64; 3]; 3],
    dinh_thuc: f64,
}

impl Tp {
    fn xac_suat(&self, c: &[f64; 3]) -> f64 {
        if self.he <= 0.0 {
            return 0.0;
        }
        let d = [c[0] - self.tb[0], c[1] - self.tb[1], c[2] - self.tb[2]];
        let m = &self.nghich;
        let mut s = 0.0;
        for j in 0..3 {
            s += d[j] * (d[0] * m[0][j] + d[1] * m[1][j] + d[2] * m[2][j]);
        }
        1.0 / self.dinh_thuc.sqrt() * (-0.5 * s).exp()
    }
}

#[derive(Default)]
struct Gmm([Tp; K]);

impl Gmm {
    fn hoc<'a>(mau: impl Iterator<Item = (usize, &'a [f64; 3])>) -> Self {
        let mut tong = [[0f64; 3]; K];
        let mut tich = [[[0f64; 3]; 3]; K];
        let mut dem = [0usize; K];
        for (k, c) in mau {
            for i in 0..3 {
                tong[k][i] += c[i];
                for j in 0..3 {
                    tich[k][i][j] += c[i] * c[j];
                }
            }
            dem[k] += 1;
        }
        let tat_ca: usize = dem.iter().sum();
        let mut g = Self::default();
        for k in 0..K {
            if dem[k] == 0 {
                continue;
            }
            let t = &mut g.0[k];
            let n = 1.0 / dem[k] as f64;
            t.he = dem[k] as f64 / tat_ca as f64;
            t.tb = tong[k].map(|v| v * n);
            let mut c = [0f64; 9];
            for i in 0..3 {
                for j in 0..3 {
                    c[i * 3 + j] = tich[k][i][j] * n - t.tb[i] * t.tb[j];
                }
            }
            let dt =
                |c: &[f64; 9]| c[0] * (c[4] * c[8] - c[5] * c[7]) - c[1] * (c[3] * c[8] - c[5] * c[6]) + c[2] * (c[3] * c[7] - c[4] * c[6]);
            t.dinh_thuc = dt(&c);
            if t.dinh_thuc <= 1e-6 {
                for i in [0, 4, 8] {
                    c[i] += 0.01;
                }
                t.dinh_thuc = dt(&c);
            }
            let v = 1.0 / t.dinh_thuc;
            t.nghich = [
                [
                    (c[4] * c[8] - c[5] * c[7]) * v,
                    -(c[1] * c[8] - c[2] * c[7]) * v,
                    (c[1] * c[5] - c[2] * c[4]) * v,
                ],
                [
                    -(c[3] * c[8] - c[5] * c[6]) * v,
                    (c[0] * c[8] - c[2] * c[6]) * v,
                    -(c[0] * c[5] - c[2] * c[3]) * v,
                ],
                [
                    (c[3] * c[7] - c[4] * c[6]) * v,
                    -(c[0] * c[7] - c[1] * c[6]) * v,
                    (c[0] * c[4] - c[1] * c[3]) * v,
                ],
            ];
        }
        g
    }

    fn xac_suat(&self, c: &[f64; 3]) -> f64 {
        self.0.iter().map(|t| t.he * t.xac_suat(c)).sum()
    }

    fn thanh_phan(&self, c: &[f64; 3]) -> usize {
        let (mut tot, mut lon) = (0, 0.0);
        for (i, t) in self.0.iter().enumerate() {
            let p = t.xac_suat(c);
            if p > lon {
                (tot, lon) = (i, p);
            }
        }
        tot
    }
}

// ---------------------------------------------------------------- cắt đồ thị

const GOC: i32 = -1;
const MO_COI: i32 = -2;
/// Nút canh của hàng đợi; `KHONG` = chưa trong hàng đợi.
const CANH: u32 = u32::MAX - 1;
const KHONG: u32 = u32::MAX;

#[derive(Clone, Copy)]
struct Dinh {
    ke: u32,
    cha: i32,
    dau: u32,
    ts: i32,
    xa: i32,
    nang: f64,
    phia: u8,
}

#[derive(Clone, Copy)]
struct Canh {
    den: u32,
    ke: u32,
    nang: f64,
}

struct DoThi {
    v: Vec<Dinh>,
    e: Vec<Canh>,
}

impl DoThi {
    fn moi(n: usize) -> Self {
        let rong = Canh { den: 0, ke: 0, nang: 0.0 };
        let mut e = Vec::with_capacity(2 + 8 * n);
        e.extend([rong, rong]);
        Self {
            v: Vec::with_capacity(n),
            e,
        }
    }

    fn them_dinh(&mut self, nguon: f64, dich: f64) -> usize {
        self.v.push(Dinh {
            ke: KHONG,
            cha: 0,
            dau: 0,
            ts: 0,
            xa: 0,
            nang: nguon - dich,
            phia: 0,
        });
        self.v.len() - 1
    }

    fn them_canh(&mut self, i: usize, j: usize, w: f64) {
        for (a, b) in [(i, j), (j, i)] {
            let so = self.e.len() as u32;
            self.e.push(Canh {
                den: b as u32,
                ke: self.v[a].dau,
                nang: w,
            });
            self.v[a].dau = so;
        }
    }

    fn luong_lon_nhat(&mut self) {
        let Self { v, e } = self;
        let mut dau = CANH;
        let mut cuoi = CANH;
        let xep = |v: &mut Vec<Dinh>, dau: &mut u32, cuoi: &mut u32, u: usize| {
            v[u].ke = CANH;
            if *dau == CANH {
                *dau = u as u32;
            } else {
                v[*cuoi as usize].ke = u as u32;
            }
            *cuoi = u as u32;
        };
        for i in 0..v.len() {
            if v[i].nang != 0.0 {
                xep(v, &mut dau, &mut cuoi, i);
                v[i].xa = 1;
                v[i].cha = GOC;
                v[i].phia = u8::from(v[i].nang < 0.0);
            }
        }
        let mut ts = 0;
        let mut coi: Vec<usize> = vec![];
        loop {
            let mut e0 = 0usize;
            while dau != CANH {
                let a = dau as usize;
                if v[a].cha != 0 {
                    let phia = v[a].phia;
                    let mut ei = v[a].dau as usize;
                    while ei != 0 {
                        if e[ei ^ phia as usize].nang != 0.0 {
                            let u = e[ei].den as usize;
                            if v[u].cha == 0 {
                                v[u].phia = phia;
                                v[u].cha = (ei ^ 1) as i32;
                                v[u].ts = v[a].ts;
                                v[u].xa = v[a].xa + 1;
                                if v[u].ke == KHONG {
                                    xep(v, &mut dau, &mut cuoi, u);
                                }
                            } else if v[u].phia != phia {
                                e0 = ei ^ phia as usize;
                                break;
                            } else if v[u].xa > v[a].xa + 1 && v[u].ts <= v[a].ts {
                                v[u].cha = (ei ^ 1) as i32;
                                v[u].ts = v[a].ts;
                                v[u].xa = v[a].xa + 1;
                            }
                        }
                        ei = e[ei].ke as usize;
                    }
                    if e0 > 0 {
                        break;
                    }
                }
                dau = v[a].ke;
                v[a].ke = KHONG;
            }
            if e0 == 0 {
                break;
            }
            // trọng số nhỏ nhất dọc đường
            let mut nho = e[e0].nang;
            for k in [1usize, 0] {
                let mut a = e[e0 ^ k].den as usize;
                while v[a].cha >= 0 {
                    let ei = v[a].cha as usize;
                    nho = nho.min(e[ei ^ k].nang);
                    a = e[ei].den as usize;
                }
                nho = nho.min(v[a].nang.abs());
            }
            e[e0].nang -= nho;
            e[e0 ^ 1].nang += nho;
            for k in [1usize, 0] {
                let mut a = e[e0 ^ k].den as usize;
                while v[a].cha >= 0 {
                    let ei = v[a].cha as usize;
                    e[ei ^ (k ^ 1)].nang += nho;
                    e[ei ^ k].nang -= nho;
                    if e[ei ^ k].nang == 0.0 {
                        coi.push(a);
                        v[a].cha = MO_COI;
                    }
                    a = e[ei].den as usize;
                }
                v[a].nang += nho * (1.0 - k as f64 * 2.0);
                if v[a].nang == 0.0 {
                    coi.push(a);
                    v[a].cha = MO_COI;
                }
            }
            ts += 1;
            while let Some(a) = coi.pop() {
                let mut gan = i32::MAX;
                let mut tot = 0usize;
                let phia = v[a].phia;
                let nguoc = (phia ^ 1) as usize;
                let mut ei = v[a].dau as usize;
                while ei != 0 {
                    let ke = e[ei].ke as usize;
                    let mut u = e[ei].den as usize;
                    if e[ei ^ nguoc].nang != 0.0 && v[u].phia == phia && v[u].cha != 0 {
                        let mut d = 0i32;
                        loop {
                            if v[u].ts == ts {
                                d += v[u].xa;
                                break;
                            }
                            let ej = v[u].cha;
                            d += 1;
                            if ej < 0 {
                                if ej == MO_COI {
                                    d = i32::MAX - 1;
                                } else {
                                    v[u].ts = ts;
                                    v[u].xa = 1;
                                }
                                break;
                            }
                            u = e[ej as usize].den as usize;
                        }
                        d += 1;
                        if d < i32::MAX {
                            if d < gan {
                                gan = d;
                                tot = ei;
                            }
                            u = e[ei].den as usize;
                            while v[u].ts != ts {
                                d -= 1;
                                v[u].ts = ts;
                                v[u].xa = d;
                                u = e[v[u].cha as usize].den as usize;
                            }
                        }
                    }
                    ei = ke;
                }
                v[a].cha = tot as i32;
                if tot > 0 {
                    v[a].ts = ts;
                    v[a].xa = gan;
                    continue;
                }
                v[a].ts = 0;
                let mut ei = v[a].dau as usize;
                while ei != 0 {
                    let u = e[ei].den as usize;
                    let ej = v[u].cha;
                    if v[u].phia == phia && ej != 0 {
                        if e[ei ^ nguoc].nang != 0.0 && v[u].ke == KHONG {
                            xep(v, &mut dau, &mut cuoi, u);
                        }
                        if ej > 0 && e[ej as usize].den as usize == a {
                            coi.push(u);
                            v[u].cha = MO_COI;
                        }
                    }
                    ei = e[ei].ke as usize;
                }
            }
        }
    }

    /// Phía của từng đỉnh sau cắt (0: phía nguồn/tiền cảnh, 1: phía đích/hậu cảnh), theo thứ tự đỉnh đã thêm.
    fn phia_cac_dinh(&self) -> impl Iterator<Item = u8> + '_ {
        self.v.iter().map(|dinh| dinh.phia)
    }
}

/// `setRNGSeed(hat)` rồi `grabCut(anh, m, …, lan, GC_INIT_WITH_MASK)`; false khi thiếu hẳn một phía (OpenCV báo lỗi).
pub fn grab_cut(a: &M8, m: &mut [u8], lan: usize, hat: u64) -> bool {
    let (w, h) = (a.w, a.h);
    let mau: Vec<[f64; 3]> = a.d.as_chunks::<3>().0.iter().map(|p| p.map(f64::from)).collect();
    let truoc_canh = |v: u8| v == FGD || v == PR_FGD;
    let mut rng = Rng(hat);
    let mut gmm: Vec<Gmm> = vec![];
    for phia in [false, true] {
        let chon: Vec<usize> = (0..m.len()).filter(|&i| truoc_canh(m[i]) == phia).collect();
        if chon.is_empty() {
            return false;
        }
        let d: Vec<[f32; 3]> = chon.iter().map(|&i| mau[i].map(|v| v as f32)).collect();
        let nhan = kmeans(&d, &mut rng);
        gmm.push(Gmm::hoc(nhan.into_iter().zip(chon.iter().map(|&i| &mau[i]))));
    }
    const GAMMA: f64 = 50.0;
    let cheo = GAMMA / f64::from(2f32.sqrt());
    // láng giềng: trái, trên-trái, trên, trên-phải
    let ke = |x: usize, y: usize| {
        [
            (x > 0).then_some(1usize),
            (x > 0 && y > 0).then_some(w + 1),
            (y > 0).then_some(w),
            (y > 0 && x + 1 < w).then_some(w - 1),
        ]
    };
    let kc2 = |i: usize, j: usize| {
        let d: [f64; 3] = std::array::from_fn(|k| mau[i][k] - mau[j][k]);
        d[0] * d[0] + d[1] * d[1] + d[2] * d[2]
    };
    let mut beta = 0.0;
    for y in 0..h {
        for x in 0..w {
            let i = y * w + x;
            for lech in ke(x, y).into_iter().flatten() {
                beta += kc2(i, i - lech);
            }
        }
    }
    let so = (4 * w * h) as f64 - (3 * w) as f64 - (3 * h) as f64 + 2.0;
    beta = if beta <= f64::EPSILON { 0.0 } else { 1.0 / (2.0 * beta / so) };
    let mut nang = vec![[0f64; 4]; w * h];
    for y in 0..h {
        for x in 0..w {
            let i = y * w + x;
            for (k, lech) in ke(x, y).into_iter().enumerate() {
                if let Some(lech) = lech {
                    let g = if k % 2 == 1 { cheo } else { GAMMA };
                    nang[i][k] = g * (-beta * kc2(i, i - lech)).exp();
                }
            }
        }
    }
    let mut tp = vec![0usize; m.len()];
    for _ in 0..lan {
        for (i, t) in tp.iter_mut().enumerate() {
            *t = gmm[usize::from(truoc_canh(m[i]))].thanh_phan(&mau[i]);
        }
        for (phia, g) in gmm.iter_mut().enumerate() {
            *g = Gmm::hoc(
                (0..m.len())
                    .filter(|&i| usize::from(truoc_canh(m[i])) == phia)
                    .map(|i| (tp[i], &mau[i])),
            );
        }
        let mut g = DoThi::moi(m.len());
        for y in 0..h {
            for x in 0..w {
                let i = y * w + x;
                let (nguon, dich) = match m[i] {
                    BGD => (0.0, 9.0 * GAMMA),
                    FGD => (9.0 * GAMMA, 0.0),
                    _ => (-gmm[0].xac_suat(&mau[i]).ln(), -gmm[1].xac_suat(&mau[i]).ln()),
                };
                g.them_dinh(nguon, dich);
                for (k, lech) in ke(x, y).into_iter().enumerate() {
                    if let Some(lech) = lech {
                        g.them_canh(i, i - lech, nang[i][k]);
                    }
                }
            }
        }
        g.luong_lon_nhat();
        for (phia, o) in g.phia_cac_dinh().zip(m.iter_mut()) {
            if *o == PR_BGD || *o == PR_FGD {
                *o = if phia == 0 { PR_FGD } else { PR_BGD };
            }
        }
    }
    true
}
