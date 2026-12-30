//! RapidOCR 3.10 (cấu hình mặc định + tham số của `scripts/ocr/toa_do.py`): phát hiện dòng (DB) → cắt dòng → xoay 180° → nhận chữ (CTC).

use std::path::{Path, PathBuf};
use std::time::Instant;

use ort::ep;
use ort::session::Session;
use ort::session::builder::GraphOptimizationLevel;
use ort::value::TensorRef;

use crate::Loi;
use crate::anh::{self, Anh, tron};
use crate::hinh::{self, Diem};

/// Chạy mô hình trên gì.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum May {
    Cpu,
    Cuda,
    Dml,
}

/// Một dòng RapidOCR: hộp 4 góc (điểm ảnh của ảnh đã thu về cạnh `CANH_ANH`), chữ, điểm.
#[derive(Clone, Debug)]
pub struct Dong {
    pub hop: [Diem; 4],
    pub chu: String,
    pub diem: f64,
}

/// Mili giây từng bước của một trang.
#[derive(Default, Clone, Debug)]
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
    /// Cỡ ảnh đã thu về cạnh `CANH_ANH` (hộp tính theo nó).
    pub w: usize,
    pub h: usize,
    pub dong: Vec<Dong>,
    pub thoi_gian: ThoiGian,
}

/// Một dòng của `khung_dong`: (chữ, x0, y0, x1, y1, điểm), tọa độ 0–1 theo ảnh.
pub type DongKhung = (String, f64, f64, f64, f64, f64);

/// Cách nạp: thư viện onnxruntime (đường dẫn tuyệt đối — để `LoadLibrary` tự tìm thì Windows có thể vớ onnxruntime 1.17 của System32),
/// thư mục ba mô hình của gói rapidocr, máy chạy, số luồng onnxruntime, thư mục DLL CUDA / cuDNN của gói pip `nvidia-*`.
#[derive(Clone, Debug)]
pub struct CauHinh {
    pub ort: PathBuf,
    pub mo_hinh: PathBuf,
    pub may: May,
    pub luong: usize,
    pub cuda: Option<PathBuf>,
    pub cudnn: Option<PathBuf>,
}

/// Ba mô hình mặc định của gói rapidocr 3.10 (PP-OCRv6 det small + cls + rec small), nằm sẵn trong wheel.
pub const MO_HINH: [&str; 3] = [
    "PP-OCRv6_det_small.onnx",
    "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
    "PP-OCRv6_rec_small.onnx",
];
/// `toa_do.IMAGE_SIDE`: cạnh dài ảnh đưa vào RapidOCR.
pub const CANH_ANH: usize = 1400;
/// `toa_do.MIN_SCORE` (cũng là `Rec.text_score` mặc định của RapidOCR).
pub const DIEM_TOI_THIEU: f64 = 0.5;

pub struct MayDoc {
    env: ort::environment::Environment,
    det: Session,
    cls: Session,
    rec: Session,
    bang_chu: Vec<String>,
    may: May,
    luong: usize,
}

/// Máy `may` có trong `onnxruntime.get_available_providers()` của thư viện `ort` không (CPU luôn có) — `toa_do.gpu_type` chọn máy theo
/// danh sách này, không theo file DLL: gói onnxruntime CPU cài chồng lên onnxruntime-gpu thay `onnxruntime.dll` mà để lại
/// `onnxruntime_providers_cuda.dll`, bản Python khi đó chạy CPU. Nạp thư viện (một lần mỗi tiến trình), chưa dựng môi trường.
pub fn co_may(ort: &Path, may: May) -> Result<bool, Loi> {
    use ort::ep::ExecutionProvider;
    ort::init_from(ort)?;
    Ok(match may {
        May::Cpu => true,
        May::Cuda => ep::CUDA::is_available()?,
        May::Dml => ep::DirectML::is_available()?,
    })
}

fn phien(env: &ort::environment::Environment, tep: &Path, may: May, luong: usize) -> ort::Result<Session> {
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
            '\n' | '\r' | '\u{b}' | '\u{c}' | '\u{1c}'..='\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}'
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
    /// Nạp onnxruntime (một lần mỗi tiến trình — `ort` chỉ nạp thư viện một lần) và ba mô hình. Lỗi nạp (thiếu DLL CUDA, sai bản
    /// onnxruntime…) trả `Loi`, không lặng lẽ lùi CPU như onnxruntime của Python.
    pub fn nap(ch: &CauHinh) -> Result<Self, Loi> {
        let env = ort::init_from(&ch.ort)?.build()?;
        if ch.may == May::Cuda {
            ep::cuda::preload_dylibs(ch.cuda.as_deref(), ch.cudnn.as_deref())?;
            // ort rc.15 chưa có DLL này trong danh sách nạp trước (onnxruntime.preload_dlls của Python có): thiếu thì Conv đầu tiên báo
            // CUDNN_STATUS_SUBLIBRARY_LOADING_FAILED. Chỉ có ở cuDNN 9 trên Windows.
            if let Some(d) = &ch.cudnn {
                let tep = d.join("cudnn_engines_tensor_ir64_9.dll");
                if tep.is_file() {
                    ort::util::preload_dylib(tep).map_err(|e| Loi(format!("nạp cuDNN: {e}")))?;
                }
            }
        }
        Self::tren_env(env, ch)
    }

    /// Máy đọc thứ hai, ba… cùng tiến trình (onnxruntime chỉ cho một môi trường mỗi tiến trình): phiên mới trên môi trường của máy
    /// này, với máy / số luồng của `ch` — mỗi luồng đọc song song một máy (`banin doi-ten-gcn --song-song`).
    pub fn them(&self, ch: &CauHinh) -> Result<Self, Loi> {
        Self::tren_env(self.env.clone(), ch)
    }

    fn tren_env(env: ort::environment::Environment, ch: &CauHinh) -> Result<Self, Loi> {
        let luong = ch.luong.max(1);
        let [det, cls, rec] = MO_HINH.map(|t| phien(&env, &ch.mo_hinh.join(t), ch.may, luong));
        let (det, cls, rec) = (det?, cls?, rec?);
        let chu = rec
            .metadata()?
            .custom("character")
            .ok_or_else(|| Loi("mô hình nhận chữ không có bảng ký tự".into()))?;
        let mut bang_chu = vec!["blank".to_string()];
        bang_chu.extend(tach_dong(&chu));
        bang_chu.push(" ".to_string());
        Ok(Self {
            env,
            det,
            cls,
            rec,
            bang_chu,
            may: ch.may,
            luong,
        })
    }

    /// `toa_do.reader_machine()`: 'GPU (CUDA)' / 'GPU (DirectML)' / 'CPU N luồng'.
    pub fn may_doc(&self) -> String {
        match self.may {
            May::Cuda => "GPU (CUDA)".into(),
            May::Dml => "GPU (DirectML)".into(),
            May::Cpu => format!("CPU {} luồng", self.luong),
        }
    }

    /// `toa_do.row_frames` trên ảnh RGB đã xoay đúng hướng: [(chữ, x0, y0, x1, y1, điểm)] 0–1 theo ảnh, làm tròn 4 (điểm 3) chữ số như
    /// `round` của Python, xếp theo (y0, x0). Ảnh lớn hơn `CANH_ANH` thu về như `Image.thumbnail`.
    pub fn khung_dong(&mut self, goc: &Anh) -> Result<Vec<DongKhung>, Loi> {
        let kq = self.doc(goc)?;
        Ok(khung_tu_ket_qua(kq))
    }

    /// Như `toa_do.row_frames` + `RapidOCR.__call__`: thu về cạnh `CANH_ANH`, đọc, trả hộp theo ảnh đã thu.
    pub fn doc(&mut self, goc: &Anh) -> Result<KetQua, Loi> {
        let t0 = Instant::now();
        let mut tg = ThoiGian::default();
        let (tw, th) = anh::co_thumbnail(goc.w, goc.h, CANH_ANH);
        let thu;
        let goc = if (tw, th) == (goc.w, goc.h) {
            goc
        } else {
            thu = anh::resize_pil(goc, tw, th);
            &thu
        };
        // Global.max_side_len 2000 không chạm tới (cạnh dài đã ≤ 1400); min_side_len 30 và đệm dọc cho ảnh dẹt
        let (mut img, mut ty) = (goc.clone(), (1.0f64, 1.0f64));
        let ngan = img.w.min(img.h);
        if ngan < 30 {
            let r = 30.0 / ngan as f64;
            let (nw, nh) = (chuan((img.w as f64 * r) as i32, 32, 32), chuan((img.h as f64 * r) as i32, 32, 32));
            if nw == 0 || nh == 0 {
                return Err(Loi("ảnh quá nhỏ".into()));
            }
            ty = (img.w as f64 / nw as f64, img.h as f64 / nh as f64);
            img = anh::resize_cv(&img, nw, nh);
        }
        let mut dem = 0;
        if img.h <= 30 || img.w as f64 / img.h as f64 > 8.0 {
            let moi = ((img.w as f64 / 8.0) as usize).max(30) * 2;
            dem = moi.abs_diff(img.h) / 2;
            img = img.dem_doc(dem);
        }

        let hop = self.phat_hien(&img, &mut tg)?;
        let t = Instant::now();
        let mut dong = Vec::with_capacity(hop.len());
        for h in &hop {
            dong.push(Self::cat_dong(&img, h)?);
        }
        tg.cat = ms(t);
        let t = Instant::now();
        if !dong.is_empty() {
            self.xoay(&mut dong)?;
        }
        tg.cls = ms(t);
        let chu = self.nhan_chu(&dong, &mut tg)?;

        let ra = hop
            .into_iter()
            .zip(chu)
            .filter(|(_, (c, d))| !c.trim().is_empty() && *d >= DIEM_TOI_THIEU)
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
            w: goc.w,
            h: goc.h,
            dong: ra,
            thoi_gian: tg,
        })
    }

    fn phat_hien(&mut self, img: &Anh, tg: &mut ThoiGian) -> Result<Vec<[Diem; 4]>, Loi> {
        let t = Instant::now();
        let ngan = img.w.min(img.h);
        let r = if ngan < 736 { 736.0 / ngan as f64 } else { 1.0 };
        let w = chuan((img.w as f64 * r) as i32, 32, 32);
        let h = chuan((img.h as f64 * r) as i32, 32, 32);
        if w == 0 || h == 0 {
            return Ok(vec![]);
        }
        let nho = anh::resize_cv(img, w, h);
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
        let ra = self
            .det
            .run(ort::inputs![TensorRef::from_array_view(([1usize, 3, h, w], vao.as_slice()))?])?;
        let (cha, xs) = ra[0].try_extract_tensor::<f32>()?;
        if !(cha.len() == 4 && cha[2] as usize == h && cha[3] as usize == w) {
            return Err(Loi(format!("mô hình phát hiện trả cỡ lạ {cha:?}")));
        }
        tg.det_chay = ms(t);
        let t = Instant::now();
        let hop = hop_tu_ban_do(&xs[..mat], w, h, img.w, img.h);
        tg.det_sau = ms(t);
        Ok(hop)
    }

    fn cat_dong(img: &Anh, h: &[Diem; 4]) -> Result<Anh, Loi> {
        let dai = |a: Diem, b: Diem| {
            let (x, y) = (a.0 - b.0, a.1 - b.1);
            (x * x + y * y).sqrt()
        };
        let w = dai(h[0], h[1]).max(dai(h[2], h[3])) as usize;
        let c = dai(h[0], h[3]).max(dai(h[1], h[2])) as usize;
        let (wf, cf) = (w as f32, c as f32);
        let dich = [(0.0, 0.0), (wf, 0.0), (wf, cf), (0.0, cf)];
        let ra = hinh::ma_tran_phoi_canh(h, &dich)
            .and_then(|m| anh::warp_cubic(img, &m, w, c))
            .ok_or_else(|| Loi("hộp suy biến".into()))?;
        Ok(if ra.h as f64 / ra.w as f64 >= 1.5 { ra.xoay_90() } else { ra })
    }

    /// Thứ tự theo tỷ lệ rộng / cao tăng dần, như `np.argsort` trước khi chia mẻ.
    fn thu_tu(dong: &[Anh]) -> Vec<usize> {
        let mut i: Vec<usize> = (0..dong.len()).collect();
        let tl = |a: &Anh| a.w as f64 / a.h as f64;
        i.sort_by(|a, b| tl(&dong[*a]).total_cmp(&tl(&dong[*b])));
        i
    }

    fn xoay(&mut self, dong: &mut [Anh]) -> Result<(), Loi> {
        let (w, h) = (192usize, 48usize);
        for me in Self::thu_tu(dong).chunks(6) {
            let mot = 3 * w * h;
            let mut vao = vec![0f32; me.len() * mot];
            for (o, i) in vao.chunks_exact_mut(mot).zip(me) {
                let a = &dong[*i];
                let rw = ((48.0 * (a.w as f64 / a.h as f64)).ceil() as usize).min(w);
                ghi_chw(&anh::resize_cv(a, rw, h), w, o);
            }
            let ra = self
                .cls
                .run(ort::inputs![TensorRef::from_array_view(([me.len(), 3, h, w], vao.as_slice()))?])?;
            let (_, p) = ra[0].try_extract_tensor::<f32>()?;
            for (p, i) in p.as_chunks::<2>().0.iter().zip(me) {
                if p[1] > p[0] && p[1] > 0.9 {
                    dong[*i] = dong[*i].xoay_180();
                }
            }
        }
        Ok(())
    }

    fn nhan_chu(&mut self, dong: &[Anh], tg: &mut ThoiGian) -> Result<Vec<(String, f64)>, Loi> {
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
                ghi_chw(&anh::resize_cv(a, rw, h), w, o);
            }
            tg.rec_truoc += ms(t);
            let t = Instant::now();
            let ra = self
                .rec
                .run(ort::inputs![TensorRef::from_array_view(([me.len(), 3, h, w], vao.as_slice()))?])?;
            let (cha, p) = ra[0].try_extract_tensor::<f32>()?;
            tg.rec_chay += ms(t);
            let t = Instant::now();
            let (buoc, lop) = (cha[1] as usize, cha[2] as usize);
            if lop != self.bang_chu.len() {
                return Err(Loi(format!("bảng ký tự {} khác số lớp {lop}", self.bang_chu.len())));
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
    let lon = lan.iter().chain(du).fold(f32::NEG_INFINITY, |a, b| if *b > a { *b } else { a });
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
pub fn hop_tu_ban_do(xs: &[f32], w: usize, h: usize, rw: usize, rh: usize) -> Vec<[Diem; 4]> {
    let m: Vec<u8> = xs.iter().map(|v| if *v > 0.3 { 255 } else { 0 }).collect();
    let m = hinh::gian_2x2(&m, w, h);
    let Some(m) = image::GrayImage::from_raw(w as u32, h as u32, m) else {
        return vec![];
    };
    let mut hop = vec![];
    for p in vien(&m).into_iter().take(1000) {
        let Some((g, canh)) = hinh::hop_nho(&p) else {
            continue;
        };
        if canh < 3.0 || hinh::diem_hop(xs, w, h, &g) < 0.5 {
            continue;
        }
        let Some((g, canh)) = hinh::hop_nho(&hinh::noi_hop(&g, 1.6)) else {
            continue;
        };
        if canh < 5.0 {
            continue;
        }
        let doi = |v: f32, n: usize, r: usize| (v / n as f32 * r as f32).round_ties_even().clamp(0.0, r as f32);
        let g = g.map(|p| (doi(p.0, w, rw), doi(p.1, h, rh)));
        if let Some(g) = loc_hop(g, rw, rh) {
            hop.push(g);
        }
    }
    xep_hop(hop)
}

/// `filter_det_res`: xếp góc theo chiều kim đồng hồ, kẹp vào ảnh, bỏ hộp ≤ 3 điểm.
fn loc_hop(g: [Diem; 4], rw: usize, rh: usize) -> Option<[Diem; 4]> {
    let mut p = g;
    p.sort_by(|a, b| a.0.total_cmp(&b.0));
    let cap = |a: Diem, b: Diem| if a.1 <= b.1 { (a, b) } else { (b, a) };
    let ((tl, bl), (tr, br)) = (cap(p[0], p[1]), cap(p[2], p[3]));
    let g = [tl, tr, br, bl].map(|p| (p.0.clamp(0.0, rw as f32 - 1.0), p.1.clamp(0.0, rh as f32 - 1.0)));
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

/// `round(x, n)` của Python (làm tròn số thập phân đúng của x, nửa về chẵn) — như `loi::py::lam_tron`.
pub fn lam_tron(x: f64, n: usize) -> f64 {
    format!("{x:.n$}").parse().unwrap_or(x)
}

/// Phần sau RapidOCR của `toa_do.row_frames`: hộp → 0–1 theo ảnh đã thu, bỏ khoảng trắng hai đầu chữ, làm tròn, xếp theo (y0, x0).
pub fn khung_tu_ket_qua(kq: KetQua) -> Vec<DongKhung> {
    let (w, h) = (kq.w as f64, kq.h as f64);
    let mut ra: Vec<DongKhung> = kq
        .dong
        .into_iter()
        .map(|d| {
            let xs = d.hop.map(|p| f64::from(p.0));
            let ys = d.hop.map(|p| f64::from(p.1));
            let nho = |v: [f64; 4]| v.into_iter().fold(f64::INFINITY, f64::min);
            let lon = |v: [f64; 4]| v.into_iter().fold(f64::NEG_INFINITY, f64::max);
            (
                d.chu.trim().to_string(),
                lam_tron((nho(xs) / w).max(0.0), 4),
                lam_tron((nho(ys) / h).max(0.0), 4),
                lam_tron((lon(xs) / w).min(1.0), 4),
                lam_tron((lon(ys) / h).min(1.0), 4),
                lam_tron(d.diem, 3),
            )
        })
        .collect();
    // sort của Python ổn định, khóa (y0, x0)
    ra.sort_by(|a, b| a.2.total_cmp(&b.2).then(a.1.total_cmp(&b.1)));
    ra
}
