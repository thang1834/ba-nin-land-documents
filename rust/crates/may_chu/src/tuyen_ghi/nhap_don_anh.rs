//! POST /api/v1/dia-ban/{id}/nhap-don/anh (routers/nhap_don.nap_anh) — GĐ5 F của docs/ke-hoach-rust.md *Đẩy xử lý ảnh / PDF / OCR sang máy
//! thợ* (02/12/2026): ảnh chọn từ file / chụp trên trang Điện thoại / Ký trên màn hình → ảnh gốc của đơn đang mở (`don_mo.nhan_anh`), rồi
//! xử lý NGAY trên máy chủ phần nhẹ, không cần OpenCV:
//!
//! - **Mặt thẻ** (`truoc` / `sau`) mà trình duyệt đã cắt sẵn (`cat_trang.ts` chế độ GT: JPEG đúng 1012 × 638 — cỡ thẻ ra của bản Python):
//!   ảnh thẻ của phiên = đúng byte đã nhận; đọc QR bằng `anh::doc_qr` — vùng mã QR cắt từ ảnh chụp gốc trình duyệt gửi kèm (`qr`, ≤ 2
//!   JPEG — như `anh_goc` của `doc_cccd`) trước, rồi thẻ 1012 px, rồi mặt kia đã có trong phiên; lời
//!   hướng dẫn chụp lại tính được trên thẻ đã cắt (`anh::the::danh_gia_the`: mờ, lóa, tối). Làm rõ thẻ, xoay thẻ lộn ngược và đọc chữ in
//!   khi không có QR là việc nền `anh_don` của máy thợ (tham_so {don_id, loai, sha_goc, tep, doc_chu}); mục ảnh của phiên mang `cho`
//!   (trang hiện "đang chờ máy thợ") tới khi máy thợ báo xong (POST /tho/viec/{id}/anh-xong — tho_anh.rs). Không có máy thợ nào bật: đơn
//!   dùng thẻ chưa làm rõ, QR vẫn điền; số việc ảnh chờ + ntfy sau 4 giờ (khung GĐ A).
//! - **Chữ ký**: `cccd.chuan_chu_ky` viết lại bằng crate `image` (nét đen nền trong suốt, cắt sát nét + lề 8 px, rộng quá 1.200 px thì thu
//!   như `Image.thumbnail` — `anh::thumbnail` trên kênh alpha; điểm ảnh trùng Pillow, byte PNG khác). Không có nét → mục lỗi trong
//!   `ket_qua` như `_process_images`.
//!
//! Ghi như `_process_images`: tệp + `phien.json` của KhoDon (ghi tạm rồi đổi tên), `ket_qua` của đơn (`sha256` / `cat` / `canh_bao` / `loi`, `cccd`),
//! `don_mo._touch_open_form` lần hai (sự kiện `sua`), rồi trả `_session_status_response`.
//!
//! Nhường Python (trước mọi lần ghi): thân multipart thiếu / lạ (FastAPI báo 422), tệp quá 25 MB, PDF (lấy trang đầu trong tiến trình con
//! giải mã), không phải JPEG / PNG (415), mặt thẻ KHÔNG phải JPEG 1012 × 638 (trình duyệt không cắt được — OpenCV của KhoDon cắt), chữ ký
//! khai quá 60 triệu điểm / không giải mã được / 16 bit (Pillow), đơn còn ảnh KHÁC phải xử lý, phien.json hỏng.
//!
//! CHƯA BẬT trên máy chủ thật (người dùng chốt 02/12/2026): chỉ bật dòng công tắc của tuyến này sau khi đã đo tỉ lệ đọc QR (thẻ + vùng
//! QR gốc) trên điện thoại thật; trạng thái phiên trả `may_tho` khi có mặt thẻ chờ (nhap_don_phien.rs `co_may_tho_nhan`).

use std::io::Cursor;
use std::path::Path;

use axum::body::Bytes;
use cau_hinh::json as cj;
use serde_json::{Map, Value, json};
use sqlx::Row;

use super::nhap_don_phien as ph;
use super::{Ghi, TraLoi, don_mo, nhieu_phan, viec};
use crate::ban_web::bam_hex;
use crate::bang_py::DON_TEP;
use crate::loi_api::{Kq, Loi, khong_co};

/// Cỡ thẻ trình duyệt cắt ra (`cat_trang.ts` CARD_PX = `cccd.THE_PX`): JPEG đúng cỡ này coi là thẻ đã cắt.
pub const THE_PX: (u32, u32) = (1012, 638);
/// config.MAY_CHU_DIEM_ANH_TOI_DA
const DIEM_TOI_DA: u64 = 60_000_000;
/// `chuan_chu_ky(rong_toi_da=1200)`
const CHU_KY_RONG: usize = 1200;
/// routers/don_dkdd.ID_CARD_FIELDS — kết quả đọc thẻ giữ trong ket_qua.cccd.
const O_THE: [&str; 6] = ["so", "ho_ten", "ngay_sinh", "gioi_tinh", "dia_chi", "nguon"];
/// Vùng mã QR gửi kèm thẻ (`qr`): số tệp tối đa, trần byte mỗi tệp (= routers/nhap_don.MAX_QR_REGIONS / QR_TOI_DA).
pub const QR_SO_TOI_DA: usize = 2;
pub const QR_TOI_DA: usize = 8 * 1024 * 1024;
/// Loại việc nền của máy thợ (viec.LOAI_ANH).
pub const LOAI_VIEC: &str = "anh_don";
const CAU_DONG: &str = "Đơn điện thoại này đã đóng — tải lại trang (F5).";
const CAU_CHUA_KY: &str = "Chưa có nét ký — ký vào khung rồi gửi lại";

/// Cỡ JPEG (rộng, cao) đọc từ đầu tệp.
fn co_jpeg(b: &[u8]) -> Option<(u32, u32)> {
    if !b.starts_with(b"\xff\xd8\xff") {
        return None;
    }
    image::ImageReader::with_format(Cursor::new(b), image::ImageFormat::Jpeg)
        .into_dimensions()
        .ok()
}

/// JPEG → ảnh BGR của crate anh (giải mã của crate `image` — không trùng từng điểm libjpeg-turbo, đủ cho QR / đánh giá).
pub fn bgr_jpeg(b: &[u8]) -> Option<anh::M8> {
    let rgb = image::load_from_memory_with_format(b, image::ImageFormat::Jpeg).ok()?.to_rgb8();
    let (w, h) = (rgb.width() as usize, rgb.height() as usize);
    let mut d = rgb.into_raw();
    for p in d.as_chunks_mut::<3>().0 {
        p.swap(0, 2);
    }
    anh::tu_byte(d, w, h, 3).ok()
}

/// `cccd.tach_qr`: chuỗi QR của CCCD → {so, ho_ten, ngay_sinh, gioi_tinh, dia_chi, nguon: 'qr'}.
pub fn tach_qr(chuoi: &str) -> Option<cj::Tu> {
    let p: Vec<&str> = chuoi.split('|').map(str::trim).collect();
    if p.len() < 3 || p[0].len() != 12 || !p[0].bytes().all(|b| b.is_ascii_digit()) || p[2].is_empty() {
        return None;
    }
    let mut ns = p.get(3).copied().unwrap_or_default().to_string();
    if ns.len() == 8 && ns.bytes().all(|b| b.is_ascii_digit()) {
        ns = format!("{}/{}/{}", &ns[..2], &ns[2..4], &ns[4..]);
    }
    let mut t = cj::Tu::default();
    t.dat("so", p[0]);
    t.dat("ho_ten", p[2].split_whitespace().collect::<Vec<_>>().join(" "));
    t.dat("ngay_sinh", ns);
    t.dat("gioi_tinh", p.get(4).copied().unwrap_or_default());
    t.dat("dia_chi", p.get(5).copied().unwrap_or_default());
    t.dat("nguon", "qr");
    Some(t)
}

/// QR CCCD đọc được trên một ảnh thẻ JPEG.
fn qr_cua(b: &[u8]) -> Option<cj::Tu> {
    anh::doc_qr(&bgr_jpeg(b)?).and_then(|s| tach_qr(&s))
}

/// Kết quả chuẩn hóa chữ ký.
pub enum ChuKy {
    /// PNG RGBA nét đen, rộng, cao.
    Xong(Vec<u8>, u32, u32),
    /// Câu lỗi như `_process_images` ghi vào ket_qua (ảnh không dùng được).
    Loi(&'static str),
}

/// `cccd.chuan_chu_ky`: ảnh (PNG / JPEG) → PNG RGBA nét đen, nền trong suốt, cắt sát nét + lề 8 px, rộng quá 1.200 px thì thu như
/// `Image.thumbnail` (kênh alpha — nét đen: RGB nhân trước alpha vẫn 0). Ảnh lạ (khai quá 60 triệu điểm, không giải mã được, 16 bit) →
/// nhường Pillow.
pub fn chuan_chu_ky(b: &[u8]) -> Kq<ChuKy> {
    let doc = image::ImageReader::new(Cursor::new(b))
        .with_guessed_format()
        .map_err(|_| Loi::Nhuong("chữ ký: không đoán được dạng ảnh"))?;
    let (w0, h0) = doc.into_dimensions().map_err(|_| Loi::Nhuong("chữ ký: không đọc được cỡ"))?;
    if u64::from(w0) * u64::from(h0) > DIEM_TOI_DA {
        return Err(Loi::Nhuong("chữ ký quá 60 triệu điểm: AnhQuaLon của bản Python"));
    }
    let im = image::load_from_memory(b).map_err(|_| Loi::Nhuong("chữ ký không giải mã được: câu lỗi của Pillow"))?;
    if !matches!(
        im,
        image::DynamicImage::ImageLuma8(_)
            | image::DynamicImage::ImageLumaA8(_)
            | image::DynamicImage::ImageRgb8(_)
            | image::DynamicImage::ImageRgba8(_)
    ) {
        return Err(Loi::Nhuong("chữ ký 16 bit / số thực: convert('RGBA') của Pillow khác"));
    }
    let rgba = im.to_rgba8();
    let (w, h) = (rgba.width() as usize, rgba.height() as usize);
    let mut alpha: Vec<u8> = rgba.pixels().map(|p| p.0[3]).collect();
    if alpha.iter().all(|&a| a == 255) {
        // ảnh không có nền trong suốt: nét = điểm tối (convert('L') của Pillow: L24 dấu phẩy tĩnh)
        for (a, p) in alpha.iter_mut().zip(rgba.pixels()) {
            let [r, g, b, _] = p.0;
            let l = (u32::from(r) * 19595 + u32::from(g) * 38470 + u32::from(b) * 7471 + 0x8000) >> 16;
            *a = if l < 160 { 255 } else { 0 };
        }
    }
    // getbbox(): hộp các điểm khác 0
    let (mut x0, mut y0, mut x1, mut y1) = (w, h, 0, 0);
    for y in 0..h {
        for x in 0..w {
            if alpha[y * w + x] != 0 {
                x0 = x0.min(x);
                y0 = y0.min(y);
                x1 = x1.max(x + 1);
                y1 = y1.max(y + 1);
            }
        }
    }
    if x1 == 0 {
        return Ok(ChuKy::Loi(CAU_CHUA_KY));
    }
    let (cx0, cy0, cx1, cy1) = (x0.saturating_sub(8), y0.saturating_sub(8), (x1 + 8).min(w), (y1 + 8).min(h));
    let mut a = anh::Mat {
        w: cx1 - cx0,
        h: cy1 - cy0,
        c: 1,
        d: Vec::with_capacity((cx1 - cx0) * (cy1 - cy0)),
    };
    for y in cy0..cy1 {
        a.d.extend_from_slice(&alpha[y * w + cx0..y * w + cx1]);
    }
    if a.w > CHU_KY_RONG {
        a = anh::thumbnail(&a, CHU_KY_RONG);
    }
    let mut ra = Vec::with_capacity(a.w * a.h * 4);
    for &v in &a.d {
        ra.extend_from_slice(&[0, 0, 0, v]);
    }
    let (rw, rh) = (
        u32::try_from(a.w).map_err(|_| Loi::Nhuong("cỡ"))?,
        u32::try_from(a.h).map_err(|_| Loi::Nhuong("cỡ"))?,
    );
    let mut png = Vec::new();
    image::ImageEncoder::write_image(
        image::codecs::png::PngEncoder::new(&mut png),
        &ra,
        rw,
        rh,
        image::ExtendedColorType::Rgba8,
    )
    .map_err(|_| Loi::Nhuong("không ghi được PNG chữ ký"))?;
    Ok(ChuKy::Xong(png, rw, rh))
}

/// Mục ảnh mới của phiên.
pub struct MucAnh<'a> {
    pub byte: &'a [u8],
    pub rong: u32,
    pub cao: u32,
    pub cat: bool,
    pub canh_bao: Vec<String>,
    pub cho: bool,
}

fn ten_tep(loai: &str) -> Kq<&'static str> {
    DON_TEP.iter().find(|x| x.0 == loai).map(|x| x.1).ok_or(Loi::Nhuong("loại ảnh lạ"))
}

/// `KhoDon._ghi_anh` (mục `Some`) / `xoa_anh` (mục `None`: gỡ tệp + mục ảnh; không có mục thì không đổi gì) của một loại ảnh trong
/// phiên `tm`, kết quả đọc thẻ `cccd` (Some → thay), rev + 1 — tệp và phien.json ghi tạm rồi đổi tên. → phien.json mới.
pub fn ghi_phien(tm: &Path, loai: &str, muc: Option<&MucAnh<'_>>, cccd: Option<cj::J>) -> Kq<cj::Tu> {
    let ten = ten_tep(loai)?;
    let hong = |_| Loi::Nhuong("không ghi được phiên đơn");
    let pid = std::process::id();
    let f = tm.join("phien.json");
    let mut p = match cj::doc_byte(&std::fs::read(&f).map_err(hong)?) {
        Ok(cj::J::Tu(p)) => p,
        _ => return Err(Loi::Nhuong("phien.json hỏng")),
    };
    let Some(cj::J::Tu(anh)) = p.lay("anh").cloned() else {
        return Err(Loi::Nhuong("phien.json thiếu 'anh'"));
    };
    let mut anh = anh;
    match muc {
        Some(m) => {
            let tam = tm.join(format!(".{ten}.{pid}.tam"));
            std::fs::write(&tam, m.byte).map_err(hong)?;
            std::fs::rename(&tam, tm.join(ten)).map_err(hong)?;
            let mut a = cj::Tu::default();
            a.dat("tep", ten);
            a.dat("rong", i64::from(m.rong));
            a.dat("cao", i64::from(m.cao));
            a.dat("luc", chrono::Local::now().format("%Y-%m-%dT%H:%M:%S").to_string());
            a.dat("cat", m.cat);
            if !m.canh_bao.is_empty() {
                a.dat("canh_bao", cj::J::Ds(m.canh_bao.iter().map(|c| cj::J::Chu(c.clone())).collect()));
            }
            if m.cho {
                a.dat("cho", true);
            }
            anh.dat(loai, cj::J::Tu(a));
        }
        None => {
            if anh.lay(loai).is_none() {
                return Ok(p);
            }
            let _ = std::fs::remove_file(tm.join(ten));
            anh.bo(loai);
            if loai != "chu_ky" {
                p.dat("cccd", cj::J::Tu(cj::Tu::default()));
            }
        }
    }
    p.dat("anh", cj::J::Tu(anh));
    if let Some(c) = cccd {
        p.dat("cccd", c);
    }
    let rev = match p.lay("rev") {
        None => 0,
        Some(cj::J::Nguyen(n)) => *n,
        Some(_) => return Err(Loi::Nhuong("rev của phiên dạng lạ")),
    };
    p.dat("rev", rev + 1);
    let tam = tm.join(format!(".phien.json.{pid}.tam"));
    std::fs::write(&tam, cj::ghi(&cj::J::Tu(p.clone()), Some(1), false)).map_err(hong)?;
    std::fs::rename(&tam, &f).map_err(hong)?;
    Ok(p)
}

/// `{k: str(c.get(k) or '') for k in O_THE}` của kết quả đọc thẻ trong phiên.
pub fn cccd_ket_qua(p: &cj::Tu) -> Value {
    let c = p.lay("cccd").and_then(cj::J::tu);
    let mut m = Map::new();
    for k in O_THE {
        let v = c.and_then(|c| c.lay(k)).map(|v| if v.co() { v.str() } else { String::new() });
        m.insert(k.to_string(), Value::String(v.unwrap_or_default()));
    }
    Value::Object(m)
}

/// `sha256` của ảnh gốc một loại trong cột `don_mo.anh`.
fn sha_goc(anh: &Value, loai: &str) -> Option<String> {
    anh.get(loai)?.get("sha256")?.as_str().map(str::to_string)
}

/// Ghi `ket_qua` của đơn như `_process_images`: mục ảnh còn khớp ảnh gốc giữ, mục `loai` thay bằng `muc`, `cccd` theo phiên — trên hàng đã khóa.
pub async fn ghi_ket_qua(g: &mut Ghi<'_>, id: i64, loai: &str, muc: Value, p: &cj::Tu) -> Kq<()> {
    let r = sqlx::query("SELECT anh::text AS anh, ket_qua::text AS ket_qua FROM don_mo WHERE id = $1 FOR UPDATE")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let doc = |c: &str| -> Kq<Value> {
        Ok(r.try_get::<Option<String>, _>(c)?
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or(Value::Null))
    };
    let (anh, kq) = (doc("anh")?, doc("ket_qua")?);
    let mut kq = match kq {
        Value::Object(m) => m,
        _ => Map::new(),
    };
    let mut moi = Map::new();
    if let Some(Value::Object(cu)) = kq.get("anh") {
        for (k, v) in cu {
            if k != loai
                && v.get("sha256")
                    .and_then(Value::as_str)
                    .is_some_and(|s| sha_goc(&anh, k).as_deref() == Some(s))
            {
                moi.insert(k.clone(), v.clone());
            }
        }
    }
    if muc
        .get("sha256")
        .and_then(Value::as_str)
        .is_some_and(|s| sha_goc(&anh, loai).as_deref() == Some(s))
    {
        moi.insert(loai.to_string(), muc);
    }
    kq.insert("anh".into(), Value::Object(moi));
    kq.insert("cccd".into(), cccd_ket_qua(p));
    sqlx::query("UPDATE don_mo SET ket_qua = $2::jsonb WHERE id = $1")
        .bind(id)
        .bind(Value::Object(kq).to_string())
        .execute(&mut *g.kn)
        .await?;
    Ok(())
}

/// Phần đã tính xong (ngoài giao dịch) của một ảnh.
enum XuLy {
    The { canh_bao: Vec<&'static str>, qr: Option<cj::Tu> },
    ChuKy(ChuKy),
}

/// POST /api/v1/dia-ban/{id}/nhap-don/anh — multipart don_id, loai, tep → trạng thái phiên.
#[allow(clippy::too_many_lines)]
pub async fn nap(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    // quyền sửa địa bàn kiểm TRƯỚC khi xét tệp (BM-11, như bản Python)
    g.dia_ban(db, true).await?;
    let cac = nhieu_phan::doc(&g.dau.headers, g.than)?;
    let chu = |ten: &str| -> Kq<Option<String>> {
        Ok(nhieu_phan::mot(&cac, ten)?
            .filter(|p| !p.la_tep)
            .and_then(|p| std::str::from_utf8(p.du_lieu).ok())
            .map(str::to_string))
    };
    let don_id = chu("don_id")?
        .filter(|s| s.chars().count() <= 40)
        .ok_or(Loi::Nhuong("don_id thiếu / dài: FastAPI báo 422"))?;
    let loai = chu("loai")?
        .and_then(|s| don_mo::LOAI.iter().copied().find(|l| *l == s))
        .ok_or(Loi::Nhuong("loai lạ: FastAPI báo 422"))?;
    let tep = nhieu_phan::mot(&cac, "tep")?
        .filter(|p| p.la_tep)
        .ok_or(Loi::Nhuong("thiếu tệp: FastAPI báo 422"))?;
    let du_lieu = Bytes::copy_from_slice(tep.du_lieu);
    // vùng mã QR cắt từ ảnh chụp gốc (trình duyệt gửi kèm thẻ — `qr`, tối đa QR_SO_TOI_DA tệp JPEG): đọc trước thẻ 1012 px như
    // `doc_cccd(anh_goc=…)`; tệp lạ thì bỏ qua (như bản Python)
    let vung_qr: Vec<Vec<u8>> = cac
        .iter()
        .filter(|p| p.ten == "qr" && p.la_tep && p.du_lieu.len() <= QR_TOI_DA && p.du_lieu.starts_with(b"\xff\xd8\xff"))
        .take(QR_SO_TOI_DA)
        .map(|p| p.du_lieu.to_vec())
        .collect();
    if du_lieu.len() > don_mo::ANH_TOI_DA {
        return Err(Loi::Nhuong("ảnh quá 25 MB: bản Python trả 413"));
    }
    if !(du_lieu.starts_with(b"\xff\xd8\xff") || du_lieu.starts_with(b"\x89PNG\r\n\x1a\n")) {
        return Err(Loi::Nhuong("PDF / không phải JPEG, PNG: bản Python"));
    }
    if loai != "chu_ky" && co_jpeg(&du_lieu) != Some(THE_PX) {
        return Err(Loi::Nhuong("mặt thẻ chưa cắt sẵn: KhoDon của bản Python cắt bằng OpenCV"));
    }
    let id = ph::id_don(&don_id, "don_id")?;
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM don_mo WHERE id = $1 AND dia_ban_id = $2 AND dong_luc IS NULL FOR UPDATE")
        .bind(id)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co.is_none() {
        return Err(khong_co(CAU_DONG));
    }
    let tm = ph::thu_muc(g, id)?;
    let goc_kho = g.app.cau_hinh.kho_tep.clone().ok_or(Loi::Nhuong("chưa đặt kho tệp"))?;
    // _process_images cũng xử lý mọi ảnh gốc KHÁC chưa xử lý (điện thoại app gửi ảnh thô): còn thì nhường, trước mọi lần ghi
    let r = sqlx::query("SELECT anh::text AS anh, ket_qua::text AS ket_qua FROM don_mo WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let p = ph::doc_phien(&tm)?;
    let rong: Vec<(Box<str>, crate::tuyen::ban_do::json::J)> = Vec::new();
    let anh_p = match &p {
        Some(p) => ph::anh_phien(p)?,
        None => &rong,
    };
    ph::khong_xu_ly(&ph::cot(&r, "anh")?, &ph::cot(&r, "ket_qua")?, anh_p, Some(loai))?;
    let khac = match loai {
        "truoc" => Some("sau"),
        "sau" => Some("truoc"),
        _ => None,
    };
    // ảnh thẻ mặt kia đã có trong phiên (doc_cccd đọc QR cả hai mặt)
    let anh_khac = khac
        .filter(|k| anh_p.iter().any(|(x, _)| &**x == *k))
        .and_then(|k| std::fs::read(tm.join(ten_tep(k).ok()?)).ok());
    let b = du_lieu.clone();
    let xu = tokio::task::spawn_blocking(move || -> Kq<XuLy> {
        if khac.is_none() {
            return Ok(XuLy::ChuKy(chuan_chu_ky(&b)?));
        }
        let bgr = bgr_jpeg(&b).ok_or(Loi::Nhuong("JPEG thẻ không giải mã được"))?;
        let canh_bao = anh::the::danh_gia_the(&bgr);
        let qr = vung_qr
            .iter()
            .find_map(|v| qr_cua(v))
            .or_else(|| anh::doc_qr(&bgr).and_then(|s| tach_qr(&s)))
            .or_else(|| anh_khac.as_deref().and_then(qr_cua));
        Ok(XuLy::The { canh_bao, qr })
    })
    .await
    .map_err(|_| Loi::Nhuong("luồng xử lý ảnh hỏng"))??;
    // ---- ghi: ảnh gốc vào đơn (DM.nhan_anh — rev + 1, sự kiện, nhật ký)
    let d = don_mo::cua(g, id).await?;
    don_mo::nhan_anh(g, &goc_kho, d, loai, du_lieu.clone()).await?;
    let sha = bam_hex(&du_lieu);
    ph::dam_bao(&tm, &format!("{id:016x}"))?;
    let (p, muc) = match xu {
        XuLy::ChuKy(ChuKy::Xong(png, w, h)) => {
            let m = MucAnh {
                byte: &png,
                rong: w,
                cao: h,
                cat: false,
                canh_bao: Vec::new(),
                cho: false,
            };
            (
                ghi_phien(&tm, loai, Some(&m), None)?,
                json!({ "sha256": sha, "cat": false, "canh_bao": [] }),
            )
        }
        XuLy::ChuKy(ChuKy::Loi(cau)) => (
            ghi_phien(&tm, loai, None, None)?,
            json!({ "sha256": sha, "cat": false, "canh_bao": [cau], "loi": true }),
        ),
        XuLy::The { canh_bao, qr } => {
            // doc_cccd: QR; không có thì chữ in (máy thợ đọc sau) — mặt sau không QR giữ kết quả QR đã có (KhoDon.luu_anh)
            let cu = p.as_ref().and_then(|p| ph::lay(p, "cccd")).and_then(|c| match c {
                crate::tuyen::ban_do::json::J::Tu(t) => ph::lay(t, "nguon").map(|n| *n == crate::tuyen::ban_do::json::J::Chu("qr".into())),
                _ => None,
            });
            let doc_lai = match qr {
                Some(t) => Some(cj::J::Tu(t)),
                None if loai == "sau" && cu == Some(true) => None,
                None => Some(cj::J::Tu(cj::Tu::default())),
            };
            let m = MucAnh {
                byte: &du_lieu,
                rong: THE_PX.0,
                cao: THE_PX.1,
                cat: true,
                canh_bao: canh_bao.iter().map(|c| (*c).to_string()).collect(),
                cho: true,
            };
            let p = ghi_phien(&tm, loai, Some(&m), doc_lai)?;
            (p, json!({ "sha256": sha, "cat": true, "canh_bao": canh_bao }))
        }
    };
    ghi_ket_qua(g, id, loai, muc, &p).await?;
    don_mo::sua(g, id, false).await?;
    if khac.is_some() {
        // việc nền anh_don: máy thợ làm rõ / xoay thẻ, đọc chữ in khi chưa có QR (cả hai mặt — MRZ mặt sau cho họ tên mặt trước)
        let r = sqlx::query("SELECT anh::text AS anh FROM don_mo WHERE id = $1")
            .bind(id)
            .fetch_one(&mut *g.kn)
            .await?;
        let anh: Value = r
            .try_get::<Option<String>, _>("anh")?
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or(Value::Null);
        let mut tep = vec![sha.clone()];
        if let Some(s) = khac.and_then(|k| sha_goc(&anh, k)) {
            tep.push(s);
        }
        let doc_chu = p.lay("cccd").and_then(|c| c.lay("nguon")).and_then(cj::J::chu) != Some("qr");
        let ts = json!({ "don_id": id, "loai": loai, "sha_goc": sha, "tep": tep, "doc_chu": doc_chu }).to_string();
        if let Err(tl) = viec::them(g, db, LOAI_VIEC, &ts, None, None).await? {
            return Ok(tl);
        }
    }
    ph::trang_thai(g, db, id, &tm).await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn tach_qr_nhu_python() {
        let t = tach_qr(" 001090000001 |123456789| Nguyễn  Văn   A |01011990|Nam|Thôn Alpha|01012021").unwrap_or_default();
        assert_eq!(
            cj::ghi(&cj::J::Tu(t), None, false),
            r#"{"so": "001090000001", "ho_ten": "Nguyễn Văn A", "ngay_sinh": "01/01/1990", "gioi_tinh": "Nam", "dia_chi": "Thôn Alpha", "nguon": "qr"}"#
        );
        assert!(tach_qr("12345|x|y").is_none());
        assert!(tach_qr("001090000001|x|").is_none());
        let t = tach_qr("001090000001||B|1990").unwrap_or_default();
        assert_eq!(t.lay("ngay_sinh").and_then(cj::J::chu), Some("1990"));
        assert_eq!(t.lay("dia_chi").and_then(cj::J::chu), Some(""));
    }

    fn png(w: u32, h: u32, f: impl Fn(u32, u32) -> [u8; 4]) -> Vec<u8> {
        let im = image::RgbaImage::from_fn(w, h, |x, y| image::Rgba(f(x, y)));
        let mut b = Vec::new();
        im.write_to(&mut Cursor::new(&mut b), image::ImageFormat::Png).unwrap_or_default();
        b
    }

    fn mo(b: &[u8]) -> image::RgbaImage {
        image::load_from_memory(b).map(|i| i.to_rgba8()).unwrap_or_default()
    }

    #[test]
    fn chu_ky_trong_suot_cat_sat_net() {
        let b = png(100, 60, |x, y| {
            if (30..40).contains(&x) && (20..25).contains(&y) {
                [10, 20, 200, 255]
            } else {
                [0, 0, 0, 0]
            }
        });
        let Ok(ChuKy::Xong(ra, w, h)) = chuan_chu_ky(&b) else {
            panic!("phải chuẩn hóa được")
        };
        assert_eq!((w, h), (26, 21));
        let im = mo(&ra);
        assert_eq!(im.get_pixel(8, 8).0, [0, 0, 0, 255]);
        assert_eq!(im.get_pixel(0, 0).0, [0, 0, 0, 0]);
    }

    #[test]
    fn chu_ky_nen_trang_lay_diem_toi() {
        let b = png(50, 50, |x, _| if x == 0 { [0, 0, 0, 255] } else { [255, 255, 255, 255] });
        let Ok(ChuKy::Xong(ra, w, h)) = chuan_chu_ky(&b) else {
            panic!("phải chuẩn hóa được")
        };
        assert_eq!((w, h), (9, 50));
        assert_eq!(mo(&ra).get_pixel(0, 3).0, [0, 0, 0, 255]);
        assert_eq!(mo(&ra).get_pixel(1, 3).0[3], 0);
    }

    #[test]
    fn chu_ky_trong_bao_chua_ky_va_rong_thu_ve_1200() {
        assert!(matches!(
            chuan_chu_ky(&png(20, 20, |_, _| [0, 0, 0, 0])),
            Ok(ChuKy::Loi(CAU_CHUA_KY))
        ));
        let Ok(ChuKy::Xong(_, w, h)) = chuan_chu_ky(&png(2416, 100, |_, y| if y == 50 { [0, 0, 0, 255] } else { [0, 0, 0, 0] })) else {
            panic!("phải chuẩn hóa được")
        };
        assert_eq!((w, h), (1200, 8));
        assert!(matches!(chuan_chu_ky(b"\x89PNG\r\n\x1a\nhong"), Err(Loi::Nhuong(_))));
    }
}
