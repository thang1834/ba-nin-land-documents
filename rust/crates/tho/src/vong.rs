//! Vòng nhận việc (`tho.vong`): báo thông tin máy thợ, hỏi việc kèm tên máy + 9router, làm, hỏi tiếp; hàng đợi trống thì nghỉ; mã
//! nguồn đổi lúc rảnh → mã thoát 3 để vỏ giu-chay chạy lại bản mới; chạy dưới vỏ từ thư mục cài thì lúc rảnh hỏi máy chủ bộ nhị phân Rust
//! mới và tự thay (cap_nhat.rs), xong cũng thoát mã 3.

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, UNIX_EPOCH};

use cau_hinh::json::{J, Tu};
use cau_hinh::tep;
use reqwest::Method;
use sha2::{Digest, Sha256};

use crate::giu_viec::NGHI_GIA_HAN;
use crate::kho_dem::KhoDem;
use crate::may_chu::{Kq, Loi, MayChu, Viec, tu};
use crate::nhat_ky;
use crate::py;
use crate::viec::{self, MoiTruong};

/// mã nguồn đã đổi lúc rảnh: vỏ chạy lại tiến trình
pub const MA_THOAT_DOI_MA: i32 = 3;
/// kiem_ket_noi gọi tối đa mỗi phút một lần (hỏi việc 10 giây một lần)
const GIAY_DEM_9ROUTER: u64 = 60;

static DEM_9ROUTER: Mutex<Option<(Instant, J)>> = Mutex::new(None);

/// 9router (model OCR) của máy này trả lời không — `llm_ocr.check_connection` (GET /models, không gửi ảnh), đệm 60 giây → {ok, ly_do}.
/// URL bản Rust không chắc gửi như requests qua [`llm_ocr::GuiHttp`] (https://, URL lạ, thân nén…) → gửi lại bằng [`GuiKiem`].
fn kiem_9router() -> J {
    if let Ok(g) = DEM_9ROUTER.lock()
        && let Some((luc, kq)) = g.as_ref()
        && luc.elapsed() < Duration::from_secs(GIAY_DEM_9ROUTER)
    {
        return kq.clone();
    }
    let (ok, cau) = match cau_hinh::CauHinh::nap() {
        Err(_) => (false, "không kiểm được (SystemExit)".to_string()),
        Ok(ch) => {
            let nha = llm_ocr::nha_mac_dinh();
            let ds = llm_ocr::co_khoa(&nha, |b| ch.bien(b));
            llm_ocr::kiem_ket_noi(&ds, &nha, 3.0, &llm_ocr::GuiHttp)
                .or_else(|_| llm_ocr::kiem_ket_noi_moi_url(&ds, &nha, 3.0, &GuiKiem))
                .unwrap_or_else(|_| (false, "không kiểm được (KhongChac)".to_string()))
        }
    };
    let kq = tu([
        ("ok", J::Dung(ok)),
        ("ly_do", J::Chu(if ok { String::new() } else { py::dau(&cau, 300).to_string() })),
    ]);
    if let Ok(mut g) = DEM_9ROUTER.lock() {
        *g = Some((Instant::now(), kq.clone()));
    }
    kq
}

/// `requests.get(url, timeout=3)` của lần kiểm 9router khi [`llm_ocr::GuiHttp`] không chắc (thay `python -m trung_tam.tho_phu llm`
/// tới 29/11/2026): mọi URL (https qua TLS của Windows), theo tới 30 chuyển hướng, proxy theo biến môi trường, đọc hết thân như
/// requests nhưng chỉ lấy mã trả lời. Lỗi gì cũng là lỗi mạng (requests.RequestException → "không kết nối được …").
struct GuiKiem;

fn mang<E>(_: E) -> llm_ocr::LoiGui {
    llm_ocr::LoiGui::Mang("ConnectionError")
}

impl llm_ocr::Gui for GuiKiem {
    fn gui(&self, yc: &llm_ocr::YeuCau) -> Result<llm_ocr::PhanHoi, llm_ocr::LoiGui> {
        let cho = Duration::try_from_secs_f64(yc.cho).map_err(mang)?;
        let rt = tokio::runtime::Builder::new_current_thread().enable_all().build().map_err(mang)?;
        rt.block_on(async {
            let kh = reqwest::Client::builder()
                .connect_timeout(cho)
                .read_timeout(cho)
                .redirect(reqwest::redirect::Policy::limited(30))
                .build()
                .map_err(mang)?;
            let mut rb = match yc.phuong_thuc {
                llm_ocr::PhuongThuc::Get => kh.get(&yc.url),
                llm_ocr::PhuongThuc::Post => kh.post(&yc.url),
            };
            if let Some(b) = &yc.bearer {
                rb = rb.header(reqwest::header::AUTHORIZATION, b);
            }
            let mut r = rb.send().await.map_err(mang)?;
            let ma = r.status().as_u16();
            // #1029: chỉ cần mã trả lời nhưng vẫn đọc hết thân như requests — đếm byte thực, quá 16 MiB thì lỗi mạng,
            // không xét Content-Length và không nạp trọn thân phình vào RAM chỉ để bỏ đi.
            let mut da = 0usize;
            while let Some(khuc) = r.chunk().await.map_err(mang)? {
                da += khuc.len();
                if da > 16 * 1024 * 1024 {
                    return Err(mang(()));
                }
            }
            Ok(llm_ocr::PhanHoi {
                ma,
                loai_noi_dung: None,
                than: Vec::new(),
            })
        })
    }
}

/// `tho.ten_may`: tên máy như app Bá Nin đọc (COMPUTERNAME) và tên DNS (socket.gethostname()).
fn ten_may(mt: &MoiTruong) -> [(&'static str, J); 2] {
    let nb = std::env::var("COMPUTERNAME").unwrap_or_default();
    [
        ("ten_may", J::Chu(py::dau(&mt.ten_may, 100).to_string())),
        ("ten_may_nb", J::Chu(py::dau(&nb, 100).to_string())),
    ]
}

/// `socket.gethostname()` (Windows: tên DNS của máy) — lệnh `hostname`; không chạy được thì COMPUTERNAME.
pub fn hostname() -> String {
    let mut c = std::process::Command::new("hostname");
    c.stdin(std::process::Stdio::null()).stderr(std::process::Stdio::null());
    crate::chay::khong_cua_so(&mut c);
    c.output()
        .ok()
        .filter(|o| o.status.success())
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| std::env::var("COMPUTERNAME").unwrap_or_default())
}

/// `tho.trang_thai_may`: thứ máy thợ báo kèm mỗi lần hỏi việc — tên máy + 9router (chỉ khi máy này nhận việc OCR / đọc mã).
fn trang_thai_may(mt: &MoiTruong, cac_loai: &[String]) -> J {
    let mut t = Tu::default();
    for (k, v) in ten_may(mt) {
        t.dat(k, v);
    }
    if cac_loai.iter().any(|x| x == "ocr" || x == "doi_ten_doc" || x == "doc_phieu") {
        t.dat("llm", kiem_9router());
    }
    J::Tu(t)
}

fn so_pdf(thu_muc: &Path) -> usize {
    tep::con(thu_muc).map_or(0, |ds| {
        ds.iter().filter(|f| f.is_file() && py::duoi_tep(&tep::ten(f)) == ".pdf").count()
    })
}

/// `tho.liet_ke_doi_ten`: thư mục gốc + thư mục con một cấp (bỏ thư mục ẩn / _trung / _goc) kèm số PDF.
pub fn liet_ke_doi_ten(cac_goc: &[(String, PathBuf)]) -> J {
    J::Ds(
        cac_goc
            .iter()
            .map(|(ten, p)| {
                let mut con: Vec<PathBuf> = tep::con(p)
                    .unwrap_or_default()
                    .into_iter()
                    .filter(|x| x.is_dir() && !tep::ten(x).starts_with(['.', '_']))
                    .collect();
                con.sort_by_cached_key(|x| tep::khoa_sap(x));
                let con: Vec<J> = con
                    .iter()
                    .take(2000)
                    .map(|x| tu([("ten", J::Chu(tep::ten(x))), ("so_pdf", J::from(so_pdf(x)))]))
                    .collect();
                tu([("goc", J::Chu(ten.clone())), ("so_pdf", J::from(so_pdf(p))), ("con", J::Ds(con))])
            })
            .collect(),
    )
}

fn bao_thong_tin(mt: &MoiTruong, mc: &MayChu, cac_loai: &[String]) {
    let mut t = Tu::default();
    t.dat("loai", J::Ds(cac_loai.iter().map(|x| J::Chu(x.clone())).collect()));
    t.dat("thu_muc_doi_ten", liet_ke_doi_ten(&mt.thu_muc_doi_ten));
    for (k, v) in ten_may(mt) {
        t.dat(k, v);
    }
    if let Err(e) = mc.goi(Method::PUT, "/api/v1/tho/thong-tin", Some(&J::Tu(t)), None, false) {
        nhat_ky::canh_bao(&format!("báo thông tin máy thợ không được: {e}"));
    }
}

/// Dấu của mã đang chạy: giờ sửa các file .py của trung_tam/ và scripts/ (script của việc) và của chính nhị phân
/// này — đổi sau git pull / chép bản mới.
pub fn dau_ma_nguon(goc: &Path) -> String {
    let mut h = Sha256::new();
    for thu_muc in ["trung_tam", "trung_tam/routers", "scripts", "scripts/ocr", "scripts/ban_do"] {
        let mut ds: Vec<PathBuf> = tep::con(&viec::noi(goc, thu_muc))
            .unwrap_or_default()
            .into_iter()
            .filter(|f| tep::co_duoi(&tep::ten(f), ".py"))
            .collect();
        ds.sort_by_cached_key(|x| tep::khoa_sap(x));
        for f in ds {
            let gio = fs::metadata(&f)
                .and_then(|m| m.modified())
                .ok()
                .and_then(|t| t.duration_since(UNIX_EPOCH).ok());
            h.update(format!("{}{}", tep::ten(&f), gio.map_or(0, |d| d.as_nanos())).as_bytes());
        }
    }
    if let Ok(exe) = std::env::current_exe()
        && let Ok(m) = fs::metadata(&exe)
    {
        let gio = m
            .modified()
            .ok()
            .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
            .map_or(0, |d| d.as_nanos());
        h.update(format!("{}{}{}", tep::chu(&exe), m.len(), gio).as_bytes());
    }
    py::hex(&h.finalize())
}

/// Chờ `giay` giây hoặc tới khi `dung` bật.
fn cho(dung: &AtomicBool, giay: f64) {
    let bat_dau = Instant::now();
    let tong = Duration::try_from_secs_f64(giay).unwrap_or(if giay > 0.0 { Duration::MAX } else { Duration::ZERO });
    while !dung.load(Ordering::SeqCst) {
        let con = tong.saturating_sub(bat_dau.elapsed());
        if con.is_zero() {
            break;
        }
        std::thread::sleep(con.min(Duration::from_millis(200)));
    }
}

/// `tho.vong` → mã thoát (0: hết việc với --mot-lan / dừng; 1: hỏi việc không được với --mot-lan; 3: mã nguồn đã đổi). Err: lỗi làm
/// dừng máy thợ như bản Python (thân trả lời lạ, loại việc lạ).
pub fn vong(mt: &MoiTruong, mc: &Arc<MayChu>, cac_loai: &[String], kho: &KhoDem, mot_lan: bool, nghi: f64, dung: &AtomicBool) -> Kq<i32> {
    let dau = dau_ma_nguon(&mt.goc_du_an);
    // ảnh hồ sơ của việc ảnh sót lại từ lượt trước (máy thợ bị dừng giữa chừng / mất điện): xóa trước khi nhận việc
    let don = crate::anh::don_tam_sot(mt.thu_muc_tam.as_deref());
    if don > 0 {
        nhat_ky::info(&format!("đã dọn {don} thư mục ảnh tạm sót lại (gtdd_anh_tho_*)"));
    }
    let nhan_anh = cac_loai.iter().any(|x| {
        crate::anh::LAM_ANH.contains(&x.as_str())
            || crate::phieu::LAM_PHIEU.contains(&x.as_str())
            || crate::anh_don::LAM_ANH_DON.contains(&x.as_str())
    });
    if let Some(Err(c)) = nhan_anh.then(|| crate::anh::kiem_doc_bia(&mt.goc_du_an)) {
        nhat_ky::canh_bao(&format!(
            "không có RapidOCR bản Rust ({c}) — việc so bìa sẽ bị từ chối, việc ảnh đơn chỉ làm rõ thẻ (không đọc chữ in)"
        ));
    }
    let mut cap_nhat = crate::cap_nhat::CapNhat::moi();
    bao_thong_tin(mt, mc, cac_loai);
    let mut lan_bao = Instant::now();
    while !dung.load(Ordering::SeqCst) {
        if lan_bao.elapsed() > Duration::from_secs(300) {
            // thư mục đổi tên thêm / bớt: app thấy sau tối đa 5 phút
            bao_thong_tin(mt, mc, cac_loai);
            lan_bao = Instant::now();
        }
        let v = match mc.nhan(cac_loai, Some(trang_thai_may(mt, cac_loai))) {
            Ok(v) => v,
            Err(Loi::Khac(c)) => return Err(Loi::Khac(c)),
            Err(e) => {
                nhat_ky::canh_bao(&format!("hỏi việc không được: {e}"));
                if mot_lan {
                    return Ok(1);
                }
                cho(dung, nghi * 3.0);
                continue;
            }
        };
        if v == J::Rong {
            if mot_lan {
                return Ok(0);
            }
            // tự cập nhật nhị phân Rust chỉ lúc rảnh: đang làm việc thì chờ việc xong (cap_nhat.rs)
            if cap_nhat.as_mut().is_some_and(|c| c.luc_ranh(mc)) {
                return Ok(MA_THOAT_DOI_MA);
            }
            if dau_ma_nguon(&mt.goc_du_an) != dau {
                nhat_ky::info("mã nguồn đã đổi — thoát để nạp bản mới");
                return Ok(MA_THOAT_DOI_MA);
            }
            cho(dung, nghi);
            continue;
        }
        viec::lam_mot_viec(mt, mc, Viec::tu(v)?, kho, NGHI_GIA_HAN)?;
    }
    Ok(0)
}
