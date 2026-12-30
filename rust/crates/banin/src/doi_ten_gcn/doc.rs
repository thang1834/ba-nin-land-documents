//! Đọc mã các PDF chưa đọc (`doi_ten_gcn.doc_thu_muc` không LLM, `doc_ma_pdf`, `_doc_trang`, `_ghep_gcn`, `_anh_ma`, `muc_moi`):
//! dựng từng trang bằng pdfium của gói `pypdfium2_raw` (`buoc_4::pdf`), nhận loại trang + đọc mã bìa bằng RapidOCR Rust
//! (`ocr::ma_bia`, onnxruntime + mô hình của gói Python, mỗi luồng đọc một luồng onnxruntime), ghi bộ nhớ sau TỪNG file, cuối lượt
//! ghi file nhật ký đọc mã. `song_song` > 1: chừng ấy LUỒNG, mỗi luồng một máy đọc (bản Python: tiến trình con), file dài hơn
//! TRANG_MOT_DOAN trang chia đoạn như bản Python.
//!
//! Mọi chỗ nhường bản Python (mã 75) nằm TRƯỚC khi ghi gì ([`chuan_bi`]): không có pdfium / rapidocr, máy đọc không dựng được (CUDA
//! thiếu DLL…), PDF có form, trang quá hẹp (biến thể ảnh nhỏ hơn mức bản Rust cắt như Pillow). RapidOCR bản Rust không chắc / pdfium lỗi
//! GIỮA lượt (hiếm) → dừng, ghi nhật ký phần đã đọc, thoát mã 76 (`nhuong::MA_NHUONG_TIEP`): `tho_doi_ten` chạy bản Python không
//! `--doc-lai` — chỉ đọc nốt phần còn lại (bộ nhớ đã có các file xong). Ghi số đo tốc độ lỗi → cảnh báo, bỏ qua.
//!
//! Khác đã biết: ảnh JPEG cắt dòng mã / trang đầu mã hóa bằng crate `image` (byte khác Pillow, cùng vùng cắt, cùng cỡ), thời gian đo.

use std::collections::VecDeque;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, mpsc};
use std::time::Instant;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use cau_hinh::json::{J, Tu};
use chrono::Local;
use loi::ma_bia::KqMa;
use ocr::{Anh, May, MayDoc};

use super::kho::{self, KIEU_DOC, lay};
use crate::buoc_4::khung::{self, NguonOcr};
use crate::buoc_4::pdf;
use crate::nhuong::{Kq, Ngung, nhuong};

/// `toa_do.IMAGE_SIDE`
const CANH_ANH: f64 = 1400.0;
/// `CANH`
const CANH: f64 = 2800.0;
/// `TRANG_MOT_DOAN`
pub const TRANG_MOT_DOAN: usize = 12;
/// Cạnh ngắn (ảnh dựng cạnh dài CANH_ANH) dưới mức này: biến thể cắt của `doc_ma` có thể nhỏ hơn mức bản Rust làm như Pillow → nhường.
const CANH_NGAN_TOI_THIEU: f64 = 64.0;

/// Một GCN (hay kết quả không ra mã) của `doc_ma_pdf`.
#[derive(Clone)]
struct Gcn {
    ma: Option<String>,
    can_kiem: bool,
    ly_do: String,
    ung_vien: Vec<String>,
    phieu: Vec<(String, usize, f64, bool)>,
    trang: Option<usize>,
    cac_trang: Vec<usize>,
    khung: bool,
    anh: Vec<u8>,
}

/// `_khong_ma(ly_do, anh)`
fn khong_ma(ly_do: &str, anh: Vec<u8>) -> Gcn {
    Gcn {
        ma: None,
        can_kiem: true,
        ly_do: ly_do.to_string(),
        ung_vien: Vec::new(),
        phieu: Vec::new(),
        trang: None,
        cac_trang: Vec::new(),
        khung: false,
        anh,
    }
}

/// Kết quả `doc_ma_pdf`: GCN đầu (khóa đầu của dict), số trang, mọi GCN khi có từ hai.
pub struct KqPdf {
    dau: Gcn,
    so_trang: usize,
    gcn: Vec<Gcn>,
}

/// Kết quả `_doc_trang` của một trang.
struct Trang {
    loai: &'static str,
    tu_khoa: usize,
    bia: Option<Gcn>,
    anh_dau: Option<Vec<u8>>,
}

/// Cỡ `Image.thumbnail((bx, by))` sẽ thu về.
fn co_thumbnail(w: usize, h: usize, bx: usize, by: usize) -> (usize, usize) {
    if bx >= w && by >= h {
        return (w, h);
    }
    let aspect = w as f64 / h as f64;
    let (fx, fy) = (bx as f64, by as f64);
    let chon = |so: f64, khoa: &dyn Fn(f64) -> f64| -> usize {
        let (a, b) = (so.floor(), so.ceil());
        (if khoa(b) < khoa(a) { b } else { a }).max(1.0) as usize
    };
    if fx / fy >= aspect {
        (chon(fy * aspect, &|n| (aspect - n / fy).abs()), by)
    } else {
        let khoa = |n: f64| if n == 0.0 { 0.0 } else { (aspect - fx / n).abs() };
        (bx, chon(fx / aspect, &khoa))
    }
}

/// `img.crop((x0, y0, x1, y1))`, hộp nằm trong ảnh.
fn cat(a: &Anh, x0: usize, y0: usize, x1: usize, y1: usize) -> Kq<Anh> {
    let (x1, y1) = (x1.min(a.w), y1.min(a.h));
    let (x0, y0) = (x0.min(x1), y0.min(y1));
    let (w, h) = (x1 - x0, y1 - y0);
    let mut d = Vec::with_capacity(w * h * 3);
    for y in y0..y1 {
        let dau = (y * a.w + x0) * 3;
        d.extend_from_slice(a.d.get(dau..dau + w * 3).unwrap_or(&[]));
    }
    Anh::moi(w, h, d).or_else(|_| nhuong("vùng cắt ảnh mã rỗng"))
}

/// Thu nhỏ (`thumbnail`) rồi JPEG chất lượng 85.
fn jpeg(a: &Anh, bx: usize, by: usize) -> Kq<Vec<u8>> {
    let (w, h) = co_thumbnail(a.w, a.h, bx, by);
    let nho = if (w, h) == (a.w, a.h) {
        a.clone()
    } else {
        ocr::anh::resize_pil(a, w, h)
    };
    let mut ra = Vec::new();
    let (Ok(rw), Ok(rh)) = (u32::try_from(w), u32::try_from(h)) else {
        return nhuong("ảnh quá lớn");
    };
    image::codecs::jpeg::JpegEncoder::new_with_quality(&mut ra, 85)
        .encode(&nho.d, rw, rh, image::ExtendedColorType::Rgb8)
        .or_else(|_| nhuong("không mã hóa được JPEG"))?;
    Ok(ra)
}

/// `_anh_ma(img, khung, goc_bia)`
fn anh_ma(a: &Anh, khung: Option<[f64; 4]>, goc_bia: bool) -> Kq<Vec<u8>> {
    let (w, h) = (a.w as f64, a.h as f64);
    if let Some([x0, y0, x1, y1]) = khung {
        let (dx, dy) = ((x1 - x0) * 0.25, (y1 - y0) * 0.6);
        let c = cat(
            a,
            ((x0 - dx).max(0.0) * w) as usize,
            ((y0 - dy).max(0.0) * h) as usize,
            ((x1 + dx).min(1.0) * w) as usize,
            ((y1 + dy).min(1.0) * h) as usize,
        )?;
        jpeg(&c, 640, 200)
    } else if goc_bia && a.w > a.h {
        let c = cat(a, a.w / 2, (h * 0.55) as usize, a.w, a.h)?;
        jpeg(&c, 900, 900)
    } else {
        jpeg(a, 900, 900)
    }
}

fn anh_rgb(p: pdf::Anh) -> Kq<Anh> {
    Anh::moi(p.w as usize, p.h as usize, p.rgb).or_else(|_| nhuong("ảnh trang lạ"))
}

/// Lỗi pdfium giữa lượt: không mở được (đã kiểm trước) / dạng lạ → nhường.
fn loi_pdf<T>(_: pdf::Loi) -> Kq<T> {
    nhuong("pdfium lỗi giữa lượt")
}

/// `_doc_trang(doc, i)` cho các trang `cac` (từ 0) của một PDF.
fn doc_trang(may: &mut MayDoc, tep: &Path, cac: &[usize]) -> Kq<Vec<Trang>> {
    let anh = pdf::dung_cac_trang(tep, cac, CANH_ANH).or_else(loi_pdf)?;
    let mut ra = Vec::new();
    for (&i, a) in cac.iter().zip(anh) {
        let a = anh_rgb(a)?;
        let (loai, tu_khoa) = ocr::ma_bia::nhan_trang(&a, |b| may.khung_dong(b))
            .or_else(|_| nhuong::<(&str, usize)>("RapidOCR bản Rust không chắc đọc trang này như bản Python"))?;
        let anh_dau = if i == 0 { Some(anh_ma(&a, None, false)?) } else { None };
        let bia = if loai == "bia" {
            let lon = pdf::dung_cac_trang(tep, &[i], CANH).or_else(loi_pdf)?;
            let Some(lon) = lon.into_iter().next() else {
                return nhuong("pdfium lỗi giữa lượt");
            };
            let lon = anh_rgb(lon)?;
            let kq: KqMa = ocr::ma_bia::doc_ma(&lon, |b| may.khung_dong(b))
                .or_else(|_| nhuong::<KqMa>("RapidOCR bản Rust không chắc đọc bìa này như bản Python"))?;
            let anh = anh_ma(&lon, kq.khung, true)?;
            Some(Gcn {
                ma: kq.ma,
                can_kiem: kq.can_kiem,
                ly_do: kq.ly_do.to_string(),
                ung_vien: kq.ung_vien,
                phieu: kq.phieu,
                trang: None,
                cac_trang: Vec::new(),
                khung: kq.khung.is_some(),
                anh,
            })
        } else {
            None
        };
        ra.push(Trang {
            loai,
            tu_khoa,
            bia,
            anh_dau,
        });
    }
    Ok(ra)
}

/// `_ghep_gcn(cac_trang)`
fn ghep_gcn(cac: Vec<Trang>) -> KqPdf {
    let n = cac.len();
    let mut gcn: Vec<Gcn> = Vec::new();
    let mut anh_dau = Vec::new();
    for (i, t) in cac.into_iter().enumerate() {
        if i == 0 {
            anh_dau = t.anh_dau.clone().unwrap_or_default();
        }
        if t.loai == "bia" {
            if let Some(mut b) = t.bia {
                b.trang = Some(i + 1);
                b.cac_trang = vec![i + 1];
                gcn.push(b);
            }
        } else if let Some(g) = gcn.last_mut()
            && g.cac_trang.last() == Some(&i)
            && (t.loai == "trong" || (t.tu_khoa > 0 && g.cac_trang.len() == 1))
        {
            g.cac_trang.push(i + 1);
        }
    }
    if gcn.is_empty() {
        // bản Rust không có trang "máy đọc lỗi" (lỗi → nhường) nên không ra 'bien_the_loi' ở đây
        return KqPdf {
            dau: khong_ma("khong_thay_bia", anh_dau),
            so_trang: n,
            gcn: Vec::new(),
        };
    }
    if gcn.len() > 1 {
        for g in &mut gcn {
            if g.ma.is_some() && !g.can_kiem && g.cac_trang.len() != 2 {
                g.can_kiem = true;
                g.ly_do = if g.cac_trang.len() == 1 { "mot_trang" } else { "nhieu_trang" }.to_string();
            }
        }
    }
    let dau = gcn[0].clone();
    KqPdf {
        dau,
        so_trang: n,
        gcn: if gcn.len() > 1 { gcn } else { Vec::new() },
    }
}

/// `_phan_nho(g)`
fn phan_nho(g: &Gcn) -> Tu {
    let mut t = Tu::default();
    t.dat("ma", J::from(g.ma.clone()));
    t.dat("can_kiem", g.can_kiem);
    t.dat("ly_do", g.ly_do.as_str());
    t.dat("ung_vien", J::Ds(g.ung_vien.iter().map(|x| J::from(x.as_str())).collect()));
    let mut p = Tu::default();
    for (ma, so, diem, sach) in &g.phieu {
        let mut m = Tu::default();
        m.dat("phieu", *so);
        m.dat("diem", J::Thuc(*diem));
        m.dat("sach", *sach);
        p.dat(ma, J::Tu(m));
    }
    t.dat("phieu", J::Tu(p));
    t.dat("trang", J::from(g.trang));
    let cac = if g.cac_trang.is_empty() {
        g.trang.into_iter().collect()
    } else {
        g.cac_trang.clone()
    };
    t.dat("cac_trang", J::from(cac));
    t.dat("khung", g.khung);
    t.dat("anh", STANDARD.encode(&g.anh));
    t.dat("llm", J::Rong);
    t
}

/// `round(x, 1)`
fn tron_1(x: f64) -> f64 {
    loi::py::lam_tron(x, 1)
}

/// `muc_moi(p, kq, giay)`
fn muc_moi(p: &Path, cu: Option<&J>, kq: &KqPdf, giay: f64) -> Kq<J> {
    let Some(dau) = kho::dau(p) else {
        return nhuong("không đọc được cỡ file");
    };
    let cu = cu.cloned().unwrap_or(J::Tu(Tu::default()));
    let chot = lay(&cu, "chot");
    let mut m = Tu::default();
    m.dat("dau", dau);
    m.dat("kieu", KIEU_DOC);
    m.0.extend(phan_nho(&kq.dau).0);
    m.dat("so_trang", kq.so_trang);
    m.dat("giay", J::Thuc(tron_1(giay)));
    m.dat("luc", Local::now().format("%Y-%m-%d %H:%M:%S").to_string());
    if chot.co() {
        m.dat("chot", chot.clone());
    }
    if !kq.gcn.is_empty() {
        // đọc lại: GCN đã tách ra file riêng vẫn là đã tách (theo trang bìa)
        let da_tach: Vec<&J> = match lay(&cu, "gcn") {
            J::Ds(d) => d.iter().filter(|g| lay(g, "da_tach").co()).collect(),
            _ => Vec::new(),
        };
        let mut ds = Vec::new();
        for g in &kq.gcn {
            let mut t = phan_nho(g);
            let trang = J::from(g.trang);
            // dict {trang: g}: trang trùng thì mục sau thắng
            if let Some(cu_g) = da_tach.iter().rev().find(|x| lay(x, "trang") == &trang) {
                for k in ["da_tach", "chot"] {
                    if let Some(v) = cu_g.lay(k) {
                        t.dat(k, v.clone());
                    }
                }
            }
            ds.push(J::Tu(t));
        }
        m.dat("gcn", J::Ds(ds));
    }
    Ok(J::Tu(m))
}

/// Phần đã chuẩn bị trước khi ghi gì: máy đọc, file phải đọc và số trang của chúng.
pub struct ChuanBi {
    may: Vec<MayDoc>,
    /// giây nạp từng máy đọc
    nap: Vec<f64>,
    /// (file, Some(cỡ từng trang) | None khi pdfium không mở được — 'pdf_loi')
    phai_doc: Vec<(PathBuf, Option<usize>)>,
    pub k: usize,
}

/// Máy đọc như `toa_do.gpu_type()`: '' (CPU) / 'CUDA' / 'DirectML' — không có rapidocr thì ''.
pub fn loai_gpu(goc_du_an: &Path) -> Kq<(&'static str, Option<NguonOcr>)> {
    match khung::tim_nguon(goc_du_an) {
        Ok(Some(n)) => {
            let may = khung::chon_may(&n).or_else(|_| nhuong::<May>("không nạp được onnxruntime bản Rust"))?;
            let ten = match may {
                May::Cuda => "CUDA",
                May::Dml => "DirectML",
                May::Cpu => "",
            };
            Ok((ten, Some(n)))
        }
        // có onnxruntime mà không có rapidocr: bản Python vẫn hỏi get_available_providers — chưa làm
        Ok(None) if khung_co_onnxruntime(goc_du_an) => nhuong("có onnxruntime mà không có rapidocr"),
        Ok(None) => Ok(("", None)),
        Err(_) => nhuong("gói rapidocr / onnxruntime thiếu file"),
    }
}

fn khung_co_onnxruntime(goc_du_an: &Path) -> bool {
    crate::buoc_4::python::site_packages(goc_du_an)
        .iter()
        .any(|d| d.join("onnxruntime").is_dir())
}

/// Kiểm mọi thứ có thể nhường trước khi ghi gì (xem đầu file) và dựng máy đọc.
pub fn chuan_bi(
    goc_du_an: &Path,
    nguon: Option<&NguonOcr>,
    gpu: &str,
    phai_doc: &[PathBuf],
    song_song: i64,
    luong_cpu: usize,
) -> Kq<ChuanBi> {
    if phai_doc.is_empty() {
        return Ok(ChuanBi {
            may: Vec::new(),
            nap: Vec::new(),
            phai_doc: Vec::new(),
            k: 1,
        });
    }
    let Some(nguon) = nguon else {
        return nhuong("máy không có rapidocr");
    };
    let Some(tep) = pdf::tim(goc_du_an) else {
        return nhuong("không thấy pdfium");
    };
    pdf::nap(&tep).or_else(|_| nhuong::<()>("không nạp được pdfium"))?;
    let mut ds = Vec::new();
    for p in phai_doc {
        match pdf::co_trang(p) {
            Ok(co) => {
                for (w, h) in &co {
                    let sc = CANH_ANH / w.max(*h).max(1.0);
                    if (w * sc).ceil().min((h * sc).ceil()) < CANH_NGAN_TOI_THIEU {
                        return nhuong("PDF có trang quá hẹp");
                    }
                }
                ds.push((p.clone(), Some(co.len())));
            }
            Err(pdf::Loi::Pdf(_)) => ds.push((p.clone(), None)),
            Err(pdf::Loi::Nhuong(l)) => return nhuong(l),
        }
    }
    let mut k = 1;
    if song_song > 1 {
        k = usize::try_from(song_song)
            .unwrap_or(1)
            .min(super::may::tien_trinh_toi_da(gpu, luong_cpu))
            .max(1);
        let viec: usize = ds.iter().map(|(_, n)| n.unwrap_or(0).div_ceil(TRANG_MOT_DOAN).max(1)).sum();
        k = k.min(viec).max(1);
    }
    let may_ocr = match gpu {
        "CUDA" => May::Cuda,
        "DirectML" => May::Dml,
        _ => May::Cpu,
    };
    let ch = khung::cau_hinh(nguon, may_ocr, 1).or_else(|_| nhuong::<ocr::CauHinh>("máy đọc GPU thiếu thư viện"))?;
    let t0 = Instant::now();
    let dau = MayDoc::nap(&ch).or_else(|_| nhuong::<MayDoc>("không dựng được RapidOCR bản Rust"))?;
    let mut nap = vec![t0.elapsed().as_secs_f64()];
    let mut may = Vec::new();
    for _ in 1..k {
        let t0 = Instant::now();
        may.push(dau.them(&ch).or_else(|_| nhuong::<MayDoc>("không dựng được RapidOCR bản Rust"))?);
        nap.push(t0.elapsed().as_secs_f64());
    }
    may.insert(0, dau);
    Ok(ChuanBi { may, nap, phai_doc: ds, k })
}

/// `doc_ma_pdf(pdf)` với số trang đã biết (None: pdfium không mở được).
fn doc_ma_pdf(may: &mut MayDoc, tep: &Path, so_trang: Option<usize>) -> Kq<KqPdf> {
    let Some(n) = so_trang else {
        return Ok(KqPdf {
            dau: khong_ma("pdf_loi", Vec::new()),
            so_trang: 0,
            gcn: Vec::new(),
        });
    };
    let mut cac = Vec::new();
    for dau in (0..n).step_by(TRANG_MOT_DOAN) {
        let trang: Vec<usize> = (dau..(dau + TRANG_MOT_DOAN).min(n)).collect();
        cac.extend(doc_trang(may, tep, &trang)?);
    }
    Ok(ghep_gcn(cac))
}

/// Thống kê một lượt đọc.
pub struct ThongKe {
    pub nhat_ky: Option<String>,
    pub so_file: usize,
}

/// Một việc giao cho luồng đọc: cả file, hay đoạn trang [tu, den) của file dài.
enum Viec {
    File(usize),
    Doan(usize, usize, usize),
}

/// File dài đang đọc song song: (số đoạn, các đoạn đã xong theo trang đầu, tổng giây).
type DoanDai = (usize, Vec<(usize, Vec<Trang>)>, f64);

enum Xong {
    File(usize, KqPdf, f64),
    Doan(usize, usize, Vec<Trang>, f64),
}

/// `doc_thu_muc(thu_muc, llm=False, sau=in [i/N], song_song)` → thống kê. `kho`: bộ nhớ đã lọc file còn trong thư mục.
pub fn doc_thu_muc(thu_muc: &Path, f_kho: &Path, kho: &mut Tu, cb: ChuanBi, he_thong: &Path, gpu: &str, bat_dau: Instant) -> Kq<ThongKe> {
    let ChuanBi { mut may, nap, phai_doc, k } = cb;
    let n_can = phai_doc.len();
    let mut moc = bat_dau;
    let mut dem_xong = 0usize;
    let mut vua_doc: Vec<String> = Vec::new();
    let mut ket: Kq<()> = Ok(());
    {
        // một file xong phần RapidOCR: cộng thời gian thực, ghi bộ nhớ, in tiến độ
        let mut xong = |i: usize, kq: KqPdf, giay: f64, kho: &mut Tu| -> Kq<()> {
            let (p, _) = &phai_doc[i];
            let ten = kho::ten_cua(p)?;
            let mut muc = muc_moi(p, kho.lay(&ten), &kq, giay)?;
            let luc = Instant::now();
            if let J::Tu(t) = &mut muc {
                t.dat("giay_thuc", J::Thuc(tron_1(luc.duration_since(moc).as_secs_f64())));
            }
            moc = luc;
            kho.dat(&ten, muc);
            if kho::luu_kho_nho(f_kho, kho).is_err() {
                // bản Python: OSError ghi kho nhớ (đĩa đầy…) ném ra — traceback, mã 1
                return Err(Ngung::Loi(cau_hinh::Loi::Khac("OSError", "không ghi được bộ nhớ đọc mã".into())));
            }
            vua_doc.push(ten.clone());
            println!("   • [{}/{n_can}] {ten}", dem_xong + 1);
            dem_xong += 1;
            Ok(())
        };
        if k > 1 {
            ket = doc_song_song(&mut may, &nap, &phai_doc, kho, &mut xong);
        } else if let Some(may) = may.first_mut() {
            for (i, (p, n)) in phai_doc.iter().enumerate() {
                let t0 = Instant::now();
                let them = if i == 0 { nap.first().copied().unwrap_or(0.0) } else { 0.0 };
                let kq = match doc_ma_pdf(may, p, *n) {
                    Ok(kq) => kq,
                    Err(e) => {
                        ket = Err(e);
                        break;
                    }
                };
                if let Err(e) = xong(i, kq, t0.elapsed().as_secs_f64() + them, kho) {
                    ket = Err(e);
                    break;
                }
            }
        }
    }
    // dừng / lỗi giữa chừng: phần đã đọc vẫn có nhật ký
    let mut nhat_ky = None;
    if !vua_doc.is_empty() {
        let cac_pdf = kho::ds_pdf(thu_muc)?;
        let (_, dong) = super::ke_hoach::nhat_ky_doc(&cac_pdf, kho)?;
        if let Ok(ten) = super::nhat_ky::luu_nhat_ky_doc(thu_muc, &dong, &vua_doc, Local::now())? {
            nhat_ky = Some(ten);
        }
    }
    ket?;
    let giay = bat_dau.elapsed().as_secs_f64();
    if n_can > 0 {
        let so_trang: Vec<i64> = phai_doc
            .iter()
            .map(|(p, _)| {
                let ten = kho::ten_cua(p).unwrap_or_default();
                match kho.lay(&ten).map(|m| lay(m, "so_trang")) {
                    Some(J::Nguyen(n)) => *n,
                    _ => 0,
                }
            })
            .collect();
        let tong = if so_trang.iter().all(|n| *n != 0) {
            so_trang.iter().sum()
        } else {
            0
        };
        // bản Python: lỗi ghi ở đây là traceback sau khi đã đọc xong — bản Rust giữ kết quả, chỉ cảnh báo
        if super::may::ghi_toc_do(he_thong, gpu, k, n_can, giay, tong).is_err() {
            eprintln!("⚠ Không ghi được số đo tốc độ đọc của máy — bỏ qua lần đo này.");
        }
    }
    Ok(ThongKe { nhat_ky, so_file: n_can })
}

/// Đọc song song bằng một luồng mỗi máy đọc (mỗi luồng một máy đọc), giao việc theo thứ tự như `ProcessPoolExecutor.submit`; file dài chia đoạn,
/// đủ đoạn mới ghép. `xong` gọi ở luồng chính theo thứ tự xong.
fn doc_song_song(
    cac_may: &mut [MayDoc],
    nap: &[f64],
    phai_doc: &[(PathBuf, Option<usize>)],
    kho: &mut Tu,
    xong: &mut dyn FnMut(usize, KqPdf, f64, &mut Tu) -> Kq<()>,
) -> Kq<()> {
    let mut hang: VecDeque<Viec> = VecDeque::new();
    // file dài: (số đoạn, các đoạn đã xong theo trang đầu, tổng giây)
    let mut dai: Vec<Option<DoanDai>> = Vec::new();
    for (i, (_, n)) in phai_doc.iter().enumerate() {
        match n {
            Some(n) if *n > TRANG_MOT_DOAN => {
                let so = n.div_ceil(TRANG_MOT_DOAN);
                dai.push(Some((so, Vec::new(), 0.0)));
                for tu in (0..*n).step_by(TRANG_MOT_DOAN) {
                    hang.push_back(Viec::Doan(i, tu, (tu + TRANG_MOT_DOAN).min(*n)));
                }
            }
            _ => {
                dai.push(None);
                hang.push_back(Viec::File(i));
            }
        }
    }
    let hang = Mutex::new(hang);
    let dung = AtomicBool::new(false);
    let (gui, nhan) = mpsc::channel::<Kq<Xong>>();
    let mut ket: Kq<()> = Ok(());
    std::thread::scope(|s| {
        for (may, nap) in cac_may.iter_mut().zip(nap.iter().copied().chain(std::iter::repeat(0.0))) {
            let mut them = nap;
            let gui = gui.clone();
            let (hang, dung) = (&hang, &dung);
            s.spawn(move || {
                while !dung.load(Ordering::Relaxed) {
                    let Some(v) = hang.lock().ok().and_then(|mut h| h.pop_front()) else {
                        break;
                    };
                    let t0 = Instant::now();
                    let nap_them = std::mem::take(&mut them);
                    let giay = |t0: Instant| t0.elapsed().as_secs_f64() + nap_them;
                    let kq = match v {
                        Viec::File(i) => doc_ma_pdf(may, &phai_doc[i].0, phai_doc[i].1).map(|k| Xong::File(i, k, giay(t0))),
                        Viec::Doan(i, tu, den) => {
                            let trang: Vec<usize> = (tu..den).collect();
                            doc_trang(may, &phai_doc[i].0, &trang).map(|t| Xong::Doan(i, tu, t, giay(t0)))
                        }
                    };
                    let loi = kq.is_err();
                    if gui.send(kq).is_err() || loi {
                        break;
                    }
                }
            });
        }
        drop(gui);
        for kq in nhan.iter() {
            if ket.is_err() {
                continue;
            }
            let r = match kq {
                Ok(Xong::File(i, k, giay)) => xong(i, k, giay, kho),
                Ok(Xong::Doan(i, tu, trang, giay)) => match dai.get_mut(i).and_then(Option::as_mut) {
                    Some((so, doan, tong)) => {
                        doan.push((tu, trang));
                        *tong += giay;
                        if doan.len() < *so {
                            Ok(())
                        } else {
                            doan.sort_by_key(|x| x.0);
                            let cac: Vec<Trang> = std::mem::take(doan).into_iter().flat_map(|x| x.1).collect();
                            let g = *tong;
                            xong(i, ghep_gcn(cac), g, kho)
                        }
                    }
                    None => nhuong("đoạn trang lạ"),
                },
                Err(e) => Err(e),
            };
            if r.is_err() {
                dung.store(true, Ordering::Relaxed);
                ket = r;
            }
        }
    });
    ket
}
