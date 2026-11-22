//! RapidOCR 3.10 (cấu hình mặc định + tham số của `scripts/ocr/toa_do.py`): phát hiện dòng (DB) → cắt dòng → xoay 180° → nhận chữ (CTC).

use std::path::Path;
use std::time::Instant;

use anyhow::{Context, Result, bail, ensure};
use ort::ep;
use ort::session::Session;
use ort::session::builder::GraphOptimizationLevel;
use ort::value::TensorRef;
use serde::Serialize;

use crate::anh::{self, Anh, tron};
use crate::hinh::{self, Diem};

#[derive(Clone, Copy, PartialEq)]
pub enum May {
    Cpu,
    Cuda,
    Dml,
}

/// Chọn phép tính: `true` = viết lại theo OpenCV / Pillow, `false` = hàm sẵn của image / imageproc (để đo ảnh hưởng từng chỗ lệch).
#[derive(Clone, Copy)]
pub struct Kieu {
    pub resize_cv: bool,
    pub cat_cv: bool,
    pub hop_cv: bool,
    pub cls: bool,
}

impl Default for Kieu {
    fn default() -> Self {
        Self {
            resize_cv: true,
            cat_cv: true,
            hop_cv: true,
            cls: true,
        }
    }
}

#[derive(Serialize, Clone)]
pub struct Dong {
    pub hop: [Diem; 4],
    pub chu: String,
    pub diem: f64,
}

/// Mili giây từng bước của một trang.
#[derive(Serialize, Default, Clone)]
pub struct ThoiGian {
    pub det_truoc: f64,
    pub det_chay: f64,
    pub det_sau: f64,
    pub cat: f64,
    pub cls: f64,
    pub rec_truoc: f64,
    pub rec_chay: f64,
    pub rec_giai: f64,
    pub tong: f64,
}

pub struct KetQua {
    pub dong: Vec<Dong>,
    pub thoi_gian: ThoiGian,
}

pub struct MayDoc {
    _env: ort::environment::Environment,
    det: Session,
    cls: Session,
    rec: Session,
    bang_chu: Vec<String>,
}

fn phien(
    env: &ort::environment::Environment,
    tep: &Path,
    may: May,
    luong: usize,
) -> ort::Result<Session> {
    let mut eps = vec![];
    match may {
        May::Cuda => eps.push(
            ep::CUDA::default()
                .with_device_id(0)
                .with_arena_extend_strategy(ep::ArenaExtendStrategy::NextPowerOfTwo)
                .with_conv_algorithm_search(ep::cuda::ConvAlgorithmSearch::Heuristic)
                .build()
                .error_on_failure(),
        ),
        May::Dml => eps.push(
            ep::DirectML::default()
                .with_performance_preference(ep::directml::PerformancePreference::HighPerformance)
                .with_device_filter(ep::directml::DeviceFilter::Gpu)
                .build()
                .error_on_failure(),
        ),
        May::Cpu => {}
    }
    eps.push(ep::CPU::default().with_arena_allocator(false).build());
    let mut b = Session::builder(env)?
        .with_optimization_level(GraphOptimizationLevel::All)?
        .with_log_level(ort::logging::LogLevel::Fatal)?
        .with_intra_threads(luong)?;
    if may == May::Dml {
        b = b.with_memory_pattern(false)?;
    }
    b.with_execution_providers(eps)?.commit_from_file(tep)
}

/// `str.splitlines()` của Python (nhiều hơn `lines()` của Rust: \v, \f, \x1c–\x1e, \x85, U+2028, U+2029).
pub fn tach_dong(s: &str) -> Vec<String> {
    let mut ra = vec![];
    let mut dau = 0;
    let mut it = s.char_indices().peekable();
    while let Some((i, c)) = it.next() {
        if !matches!(
            c,
            '\n' | '\r' | '\u{b}' | '\u{c}' | '\u{1c}'
                ..='\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}'
        ) {
            continue;
        }
        ra.push(s[dau..i].to_string());
        dau = i + c.len_utf8();
        if c == '\r' && it.peek().is_some_and(|(_, n)| *n == '\n') {
            it.next();
            dau += 1;
        }
    }
    if dau < s.len() {
        ra.push(s[dau..].to_string());
    }
    ra
}

fn ms(t: Instant) -> f64 {
    t.elapsed().as_secs_f64() * 1000.0
}

fn chuan(a: i32, b: i32, c: i32) -> usize {
    (tron(f64::from(a) / f64::from(b)) as i32 * c).max(0) as usize
}

/// Ghi ảnh vào tensor C×H×W (kênh tách), phần rộng còn thừa để 0.
fn ghi_chw(a: &Anh, rong: usize, ra: &mut [f32]) {
    let mat = rong * a.h;
    for (y, hang) in a.d.chunks_exact(a.w * 3).enumerate() {
        for (x, p) in hang.as_chunks::<3>().0.iter().enumerate() {
            for c in 0..3 {
                ra[c * mat + y * rong + x] = (f32::from(p[c]) / 255.0 - 0.5) / 0.5;
            }
        }
    }
}

impl MayDoc {
    pub fn nap(thu_muc: &Path, may: May, luong: usize) -> Result<Self> {
        let env = ort::init().build()?;
        let det = phien(&env, &thu_muc.join("PP-OCRv6_det_small.onnx"), may, luong)?;
        let cls = phien(
            &env,
            &thu_muc.join("ch_ppocr_mobile_v2.0_cls_mobile.onnx"),
            may,
            luong,
        )?;
        let rec = phien(&env, &thu_muc.join("PP-OCRv6_rec_small.onnx"), may, luong)?;
        let chu = rec
            .metadata()?
            .custom("character")
            .context("mô hình nhận chữ không có bảng ký tự")?;
        let mut bang_chu = vec!["blank".to_string()];
        bang_chu.extend(tach_dong(&chu));
        bang_chu.push(" ".to_string());
        Ok(Self {
            _env: env,
            det,
            cls,
            rec,
            bang_chu,
        })
    }

    fn resize(a: &Anh, w: usize, h: usize, k: Kieu) -> Result<Anh> {
        if k.resize_cv {
            return Ok(anh::resize_cv(a, w, h));
        }
        let im = a.rgb().context("ảnh hỏng")?;
        let r = image::imageops::resize(
            &im,
            w as u32,
            h as u32,
            image::imageops::FilterType::Triangle,
        );
        Anh::moi(w, h, r.into_raw())
    }

    /// Như `toa_do.khung_dong` + `RapidOCR.__call__`: thu về cạnh 1400, đọc, trả hộp theo ảnh đã thu.
    pub fn doc(&mut self, goc: &Anh, k: Kieu) -> Result<KetQua> {
        let t0 = Instant::now();
        let mut tg = ThoiGian::default();
        let (tw, th) = anh::co_thumbnail(goc.w, goc.h, 1400);
        let goc = if (tw, th) == (goc.w, goc.h) {
            goc.clone()
        } else {
            anh::resize_pil(goc, tw, th)
        };
        // Global.max_side_len 2000 không chạm tới (cạnh dài đã ≤ 1400); min_side_len 30 và đệm dọc cho ảnh dẹt
        let (mut img, mut ty) = (goc.clone(), (1.0f64, 1.0f64));
        let ngan = img.w.min(img.h);
        if ngan < 30 {
            let r = 30.0 / ngan as f64;
            let (nw, nh) = (
                chuan((img.w as f64 * r) as i32, 32, 32),
                chuan((img.h as f64 * r) as i32, 32, 32),
            );
            ensure!(nw > 0 && nh > 0, "ảnh quá nhỏ");
            ty = (img.w as f64 / nw as f64, img.h as f64 / nh as f64);
            img = Self::resize(&img, nw, nh, k)?;
        }
        let mut dem = 0;
        if img.h <= 30 || img.w as f64 / img.h as f64 > 8.0 {
            let moi = ((img.w as f64 / 8.0) as usize).max(30) * 2;
            dem = moi.abs_diff(img.h) / 2;
            img = img.dem_doc(dem);
        }

        let hop = self.phat_hien(&img, k, &mut tg)?;
        let t = Instant::now();
        let mut dong = Vec::with_capacity(hop.len());
        for h in &hop {
            dong.push(Self::cat_dong(&img, h, k)?);
        }
        tg.cat = ms(t);
        let t = Instant::now();
        if k.cls && !dong.is_empty() {
            self.xoay(&mut dong)?;
        }
        tg.cls = ms(t);
        let chu = self.nhan_chu(&dong, k, &mut tg)?;

        let ra = hop
            .into_iter()
            .zip(chu)
            .filter(|(_, (c, d))| !c.trim().is_empty() && *d >= 0.5)
            .map(|(mut h, (chu, diem))| {
                for p in &mut h {
                    p.0 = ((f64::from(p.0) * ty.0) as f32).clamp(0.0, goc.w as f32);
                    p.1 = (((f64::from(p.1) - dem as f64) * ty.1) as f32).clamp(0.0, goc.h as f32);
                }
                Dong { hop: h, chu, diem }
            })
            .collect();
        tg.tong = ms(t0);
        Ok(KetQua {
            dong: ra,
            thoi_gian: tg,
        })
    }

    fn phat_hien(&mut self, img: &Anh, k: Kieu, tg: &mut ThoiGian) -> Result<Vec<[Diem; 4]>> {
        let t = Instant::now();
        let ngan = img.w.min(img.h);
        let r = if ngan < 736 { 736.0 / ngan as f64 } else { 1.0 };
        let w = chuan((img.w as f64 * r) as i32, 32, 32);
        let h = chuan((img.h as f64 * r) as i32, 32, 32);
        if w == 0 || h == 0 {
            return Ok(vec![]);
        }
        let nho = Self::resize(img, w, h, k)?;
        let bang: Vec<f32> = (0..256u32)
            .map(|v| ((f64::from(v as f32 * (1.0f64 / 255.0) as f32) - 0.5) / 0.5) as f32)
            .collect();
        let mat = w * h;
        let mut vao = vec![0f32; mat * 3];
        for (i, p) in nho.d.as_chunks::<3>().0.iter().enumerate() {
            for c in 0..3 {
                vao[c * mat + i] = bang[usize::from(p[c])];
            }
        }
        tg.det_truoc = ms(t);
        let t = Instant::now();
        let ra = self.det.run(ort::inputs![TensorRef::from_array_view((
            [1usize, 3, h, w],
            vao.as_slice()
        ))?])?;
        let (cha, xs) = ra[0].try_extract_tensor::<f32>()?;
        ensure!(
            cha.len() == 4 && cha[2] as usize == h && cha[3] as usize == w,
            "mô hình phát hiện trả cỡ lạ {cha:?}"
        );
        tg.det_chay = ms(t);
        let t = Instant::now();
        let hop = hop_tu_ban_do(&xs[..mat], w, h, img.w, img.h, k);
        tg.det_sau = ms(t);
        Ok(hop)
    }

    fn cat_dong(img: &Anh, h: &[Diem; 4], k: Kieu) -> Result<Anh> {
        let dai = |a: Diem, b: Diem| {
            let (x, y) = (a.0 - b.0, a.1 - b.1);
            (x * x + y * y).sqrt()
        };
        let w = dai(h[0], h[1]).max(dai(h[2], h[3])) as usize;
        let c = dai(h[0], h[3]).max(dai(h[1], h[2])) as usize;
        let (wf, cf) = (w as f32, c as f32);
        let dich = [(0.0, 0.0), (wf, 0.0), (wf, cf), (0.0, cf)];
        let ra = if k.cat_cv {
            hinh::ma_tran_phoi_canh(h, &dich)
                .and_then(|m| anh::warp_cubic(img, &m, w, c))
                .context("hộp suy biến")?
        } else {
            let p = imageproc::geometric_transformations::Projection::from_control_points(*h, dich)
                .context("hộp suy biến")?;
            let mut ra = image::RgbImage::new(w as u32, c as u32);
            imageproc::geometric_transformations::warp_into(
                &img.rgb().context("ảnh hỏng")?,
                p,
                imageproc::geometric_transformations::Interpolation::Bicubic,
                imageproc::geometric_transformations::Border::Replicate,
                &mut ra,
            );
            Anh::moi(w, c, ra.into_raw())?
        };
        Ok(if ra.h as f64 / ra.w as f64 >= 1.5 {
            ra.xoay_90()
        } else {
            ra
        })
    }

    /// Thứ tự theo tỷ lệ rộng / cao tăng dần, như `np.argsort` trước khi chia mẻ.
    fn thu_tu(dong: &[Anh]) -> Vec<usize> {
        let mut i: Vec<usize> = (0..dong.len()).collect();
        let tl = |a: &Anh| a.w as f64 / a.h as f64;
        i.sort_by(|a, b| tl(&dong[*a]).total_cmp(&tl(&dong[*b])));
        i
    }

    fn xoay(&mut self, dong: &mut [Anh]) -> Result<()> {
        let (w, h) = (192usize, 48usize);
        for me in Self::thu_tu(dong).chunks(6) {
            let mot = 3 * w * h;
            let mut vao = vec![0f32; me.len() * mot];
            for (o, i) in vao.chunks_exact_mut(mot).zip(me) {
                let a = &dong[*i];
                let rw = ((48.0 * (a.w as f64 / a.h as f64)).ceil() as usize).min(w);
                ghi_chw(&anh::resize_cv(a, rw, h), w, o);
            }
            let ra = self.cls.run(ort::inputs![TensorRef::from_array_view((
                [me.len(), 3, h, w],
                vao.as_slice()
            ))?])?;
            let (_, p) = ra[0].try_extract_tensor::<f32>()?;
            for (p, i) in p.as_chunks::<2>().0.iter().zip(me) {
                if p[1] > p[0] && p[1] > 0.9 {
                    dong[*i] = dong[*i].xoay_180();
                }
            }
        }
        Ok(())
    }

    fn nhan_chu(&mut self, dong: &[Anh], k: Kieu, tg: &mut ThoiGian) -> Result<Vec<(String, f64)>> {
        let mut kq = vec![(String::new(), 0.0); dong.len()];
        let h = 48usize;
        for me in Self::thu_tu(dong).chunks(6) {
            let t = Instant::now();
            let tl = me
                .iter()
                .map(|i| dong[*i].w as f64 / dong[*i].h as f64)
                .fold(320.0 / 48.0, f64::max);
            let w = (48.0 * tl) as usize;
            let mot = 3 * w * h;
            let mut vao = vec![0f32; me.len() * mot];
            for (o, i) in vao.chunks_exact_mut(mot).zip(me) {
                let a = &dong[*i];
                let rw = ((48.0 * (a.w as f64 / a.h as f64)).ceil() as usize).min(w);
                ghi_chw(&Self::resize(a, rw, h, k)?, w, o);
            }
            tg.rec_truoc += ms(t);
            let t = Instant::now();
            let ra = self.rec.run(ort::inputs![TensorRef::from_array_view((
                [me.len(), 3, h, w],
                vao.as_slice()
            ))?])?;
            let (cha, p) = ra[0].try_extract_tensor::<f32>()?;
            tg.rec_chay += ms(t);
            let t = Instant::now();
            let (buoc, lop) = (cha[1] as usize, cha[2] as usize);
            if lop != self.bang_chu.len() {
                bail!("bảng ký tự {} khác số lớp {lop}", self.bang_chu.len());
            }
            for (p, i) in p.chunks_exact(buoc * lop).zip(me) {
                kq[*i] = giai_ma(p, lop, &self.bang_chu);
            }
            tg.rec_giai += ms(t);
        }
        Ok(kq)
    }
}

/// (vị trí đầu tiên, giá trị) lớn nhất. Gom 16 làn để trình biên dịch dùng SIMD: mỗi trang quét cỡ 18.710 lớp × hàng nghìn bước.
fn lon_nhat(hang: &[f32]) -> (usize, f32) {
    let (khoi, du) = hang.as_chunks::<16>();
    let mut lan = [f32::NEG_INFINITY; 16];
    for k in khoi {
        for (l, v) in lan.iter_mut().zip(k) {
            *l = if *v > *l { *v } else { *l };
        }
    }
    let lon = lan
        .iter()
        .chain(du)
        .fold(f32::NEG_INFINITY, |a, b| if *b > a { *b } else { a });
    (hang.iter().position(|v| *v == lon).unwrap_or(0), lon)
}

/// Giải mã CTC: bỏ ô trống và ký tự lặp; điểm = trung bình xác suất các ký tự giữ lại (làm tròn 5 chữ số như bản Python).
fn giai_ma(p: &[f32], lop: usize, bang: &[String]) -> (String, f64) {
    let (mut chu, mut diem, mut dem, mut truoc) = (String::new(), 0.0f64, 0u32, 0usize);
    for hang in p.chunks_exact(lop) {
        let (i, v) = lon_nhat(hang);
        if i != 0 && i != truoc {
            chu.push_str(&bang[i]);
            diem += tron(f64::from(v) * 1e5) / 1e5;
            dem += 1;
        }
        truoc = i;
    }
    let tb = if dem == 0 { 0.0 } else { diem / f64::from(dem) };
    (chu, tron(tb * 1e5) / 1e5)
}

/// `cv2.findContours(RETR_LIST)`: mọi đường viền (cả viền lỗ), tìm thấy sau cùng đứng trước.
pub fn vien(m: &image::GrayImage) -> Vec<Vec<(i32, i32)>> {
    imageproc::contours::find_contours::<i32>(m)
        .iter()
        .rev()
        .map(|v| v.points.iter().map(|q| (q.x, q.y)).collect())
        .collect()
}

/// `DBPostProcess`: bản đồ xác suất → hộp 4 góc trên ảnh `rw`×`rh`, đã xếp theo thứ tự đọc.
pub fn hop_tu_ban_do(
    xs: &[f32],
    w: usize,
    h: usize,
    rw: usize,
    rh: usize,
    k: Kieu,
) -> Vec<[Diem; 4]> {
    let m: Vec<u8> = xs.iter().map(|v| if *v > 0.3 { 255 } else { 0 }).collect();
    let m = hinh::gian_2x2(&m, w, h);
    let Some(m) = image::GrayImage::from_raw(w as u32, h as u32, m) else {
        return vec![];
    };
    let mut hop = vec![];
    for p in vien(&m).into_iter().take(1000) {
        let Some((g, canh)) = hop_nho(&p, k) else {
            continue;
        };
        if canh < 3.0 || hinh::diem_hop(xs, w, h, &g) < 0.5 {
            continue;
        }
        let Some((g, canh)) = hop_nho(&hinh::noi_hop(&g, 1.6), k) else {
            continue;
        };
        if canh < 5.0 {
            continue;
        }
        let doi = |v: f32, n: usize, r: usize| {
            (v / n as f32 * r as f32)
                .round_ties_even()
                .clamp(0.0, r as f32)
        };
        let g = g.map(|p| (doi(p.0, w, rw), doi(p.1, h, rh)));
        if let Some(g) = loc_hop(g, rw, rh) {
            hop.push(g);
        }
    }
    xep_hop(hop)
}

fn hop_nho(p: &[(i32, i32)], k: Kieu) -> Option<([Diem; 4], f32)> {
    if k.hop_cv {
        return hinh::hop_nho(p);
    }
    if p.len() < 3 {
        return None;
    }
    let q: Vec<_> = p
        .iter()
        .map(|v| imageproc::point::Point::new(v.0, v.1))
        .collect();
    let g = imageproc::geometry::min_area_rect(&q).map(|v| (v.x as f32, v.y as f32));
    let d = |a: Diem, b: Diem| (a.0 - b.0).hypot(a.1 - b.1);
    Some(hinh::sap_goc(g, d(g[0], g[1]).min(d(g[1], g[2]))))
}

/// `filter_det_res`: xếp góc theo chiều kim đồng hồ, kẹp vào ảnh, bỏ hộp ≤ 3 điểm.
fn loc_hop(g: [Diem; 4], rw: usize, rh: usize) -> Option<[Diem; 4]> {
    let mut p = g;
    p.sort_by(|a, b| a.0.total_cmp(&b.0));
    let cap = |a: Diem, b: Diem| if a.1 <= b.1 { (a, b) } else { (b, a) };
    let ((tl, bl), (tr, br)) = (cap(p[0], p[1]), cap(p[2], p[3]));
    let g = [tl, tr, br, bl].map(|p| {
        (
            p.0.clamp(0.0, rw as f32 - 1.0),
            p.1.clamp(0.0, rh as f32 - 1.0),
        )
    });
    let d = |a: Diem, b: Diem| {
        let (x, y) = (a.0 - b.0, a.1 - b.1);
        (x * x + y * y).sqrt() as i32
    };
    (d(g[0], g[1]) > 3 && d(g[0], g[3]) > 3).then_some(g)
}

/// `sorted_boxes`: theo y, gộp dòng khi chênh < 10, trong dòng theo x.
fn xep_hop(mut hop: Vec<[Diem; 4]>) -> Vec<[Diem; 4]> {
    hop.sort_by(|a, b| a[0].1.total_cmp(&b[0].1));
    let mut dong = 0usize;
    let mut co_dong: Vec<(usize, [Diem; 4])> = Vec::with_capacity(hop.len());
    let mut truoc: Option<f32> = None;
    for h in hop {
        if truoc.is_some_and(|y| h[0].1 - y >= 10.0) {
            dong += 1;
        }
        truoc = Some(h[0].1);
        co_dong.push((dong, h));
    }
    co_dong.sort_by(|a, b| a.0.cmp(&b.0).then(a.1[0].0.total_cmp(&b.1[0].0)));
    co_dong.into_iter().map(|(_, h)| h).collect()
}
