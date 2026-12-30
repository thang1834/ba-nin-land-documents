//! Tab Chỉ in CCCD (routers/nhap_don.py, 29/12/2026 — #1767): GET …/nhap-don/anh-the/{loai}?don_id= (ảnh mặt thẻ đã cắt/nắn của một
//! đơn đang mở, nhật ký xem giấy tờ), POST …/nhap-don/chi-in-cccd/pdf (mỗi người một trang A4 hai mặt đúng cỡ thật, xoay/cắt theo
//! chỉnh của trang, in bằng Chromium — `pdf_in.rs`), POST …/nhap-don/chi-in-cccd/gan (Lưu kèm người: chép hai mặt thẻ sang đơn
//! đang nhập ở form). Cả ba chỉ bật bằng dòng đích danh (`CHI_DICH_DANH`): `rust ghi *` / `so *` của production không tự bật,
//! production vẫn chạy Python tới khi Walter chốt bật từng tuyến sau khi đo parity.
//!
//! Ảnh mặt thẻ lấy như `_card_side_image` của bản Python: khóa hàng đơn đang mở, xét `_process_images` không phải làm gì (mọi ảnh gốc đã có bản xử
//! lý cùng sha256 hay đã ghi lỗi — `nhap_don_phien::khong_xu_ly`), rồi đọc tệp đã xử lý trong thư mục phiên KhoDon
//! (`<kho tệp>/../don_web/_don/<id>/truoc.jpg|sau.jpg`); chưa có mặt đó (chưa chụp, đã ghi lỗi xử lý, tệp rỗng / mất) → không ảnh.
//! Nhường Python (trước mọi lần ghi, giao dịch bỏ): còn ảnh gốc phải xử lý (KhoDon cắt thẻ / đọc QR bằng OpenCV — không làm trùng
//! được, như tuyến phien), phiên chưa có `phien.json`, `phien.json` hỏng / dạng lạ, mã đơn có chữ số Unicode, thân / chỉnh mặt
//! dạng pydantic tự đổi kiểu (số viết dạng chữ, lỗi lồng trong `trang`), ảnh chỉnh không phải JPEG / PNG hay giải mã / mã hóa
//! lại không được (Pillow của bản Python mở được nhiều dạng hơn).
//!
//! `gan`: bản Python chép ảnh GỐC hai mặt rồi `_process_images` xử lý/đọc lại ngay trong trả lời (kết quả đọc thẻ của đơn đích bỏ đi trước
//! đó) — lượt xử lý đó luôn phải chạy khi có mặt để chép, nên bản Rust chỉ tự trả lời các lỗi (404 phiên đã đóng, 422 chưa có
//! ảnh để lưu kèm, 403 / 404 địa bàn, 503 chưa cấu hình kho tệp) rồi nhường lượt chép thật cho Python, trước mọi lần ghi.
//!
//! PDF: HTML dựng đúng từng chữ như bản Python (kể cả `85.6mm` / `54.0mm`), ảnh không chỉnh giữ nguyên byte; ảnh có chỉnh
//! (xoay bước 90, phóng/kéo cắt — cùng công thức `_clamp_adjustment` / `_crop_box`, làm tròn nửa chẵn như `round` của Python) mã hóa
//! lại JPEG chất lượng 92 bằng crate `image` — byte khác Pillow (libjpeg), như các tuyến in PDF khác byte PDF mỗi lần in một
//! khác nên so theo cấu trúc / cỡ ảnh. In chạy sau commit (`TraLoi::sau`); lỗi in (không thấy trình duyệt, chờ chỗ quá lâu)
//! nhường Python làm lại từ đầu báo đúng câu 503 / 422 của nó — tuyến chưa ghi gì nên làm lại không đổi gì.

use base64::Engine;
use hyper::StatusCode;
use sqlx::types::Json;

use super::nhap_don_phien as ph;
use super::{Ghi, Than, TraLoi, tra_tep};
use crate::bang_py::{CAU_XEM_GIAY_TO, DON_TEP, KHOA_XEM_GIAY_TO};
use crate::loi_api::{Kq, Loi, api, khong_co};

/// routers/nhap_don.MAX_PRINT_PAGES
const TRANG_IN_TOI_DA: usize = 50;
const KHONG_LUU: &str = "private, no-store";
const CAU_PHIEN_DONG: &str = "Phiên chụp này đã đóng — tải lại trang (F5).";

fn sai(truong: &str, cau: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

/// routers/don_mo.IMAGE_LABELS
fn ten_anh(loai: &str) -> &'static str {
    if loai == "truoc" { "Mặt trước CCCD" } else { "Mặt sau CCCD" }
}

/// `_card_side_image(session, request, locality, form_id, kind)`: (id đơn, byte ảnh mặt thẻ đã cắt/nắn) — đơn không còn mở ở địa bàn này → 404,
/// chưa có mặt đó → None. Khóa hàng đơn như `_process_images` (giữ tới commit).
async fn mat_the(g: &mut Ghi<'_>, db: i64, don_id: &str, loai: &str) -> Kq<(i64, Option<Vec<u8>>)> {
    let id = ph::id_don(don_id, "don_id")?;
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM don_mo WHERE id = $1 AND dia_ban_id = $2 AND dong_luc IS NULL")
        .bind(id)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co.is_none() {
        return Err(khong_co(CAU_PHIEN_DONG));
    }
    let tm = ph::thu_muc(g, id)?; // _kho_don: chưa đặt kho tệp → 503
    let r = sqlx::query("SELECT anh::text AS anh, ket_qua::text AS ket_qua FROM don_mo WHERE id = $1 FOR UPDATE")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let p = ph::doc_phien(&tm)?.ok_or(Loi::Nhuong("phiên chưa có phien.json (KhoDon.dam_bao tạo)"))?;
    let anh_p = ph::anh_phien(&p)?;
    ph::khong_xu_ly(&ph::cot(&r, "anh")?, &ph::cot(&r, "ket_qua")?, anh_p, None)?;
    // kd.anh(kid, loai): tệp chưa có / rỗng → None
    let ten = DON_TEP.iter().find(|x| x.0 == loai).map(|x| x.1).unwrap_or_default();
    let b = std::fs::read(tm.join(ten)).ok().filter(|b| !b.is_empty());
    Ok((id, b))
}

/// nhat_ky.ghi_xem (BM-7): một dòng `xem_giay_to` cho mỗi (người, đối tượng, loại giấy, giờ) — đúng hai câu của bản Python
/// (bang_py.rs), như tep/kho.rs.
async fn ghi_xem(g: &mut Ghi<'_>, db: i64, don_id: i64, giay: &str) -> Kq<()> {
    let id = don_id.to_string();
    sqlx::query(KHOA_XEM_GIAY_TO)
        .bind(g.ai.nguoi_id)
        .bind("don_mo")
        .bind(&id)
        .bind(giay)
        .execute(&mut *g.kn)
        .await?;
    sqlx::query(CAU_XEM_GIAY_TO)
        .bind(g.ai.nguoi_id)
        .bind(g.ai.thiet_bi_id)
        .bind(db)
        .bind("don_mo")
        .bind(&id)
        .bind(Json(serde_json::json!({ "giay": giay })))
        .bind(giay)
        .execute(&mut *g.kn)
        .await?;
    Ok(())
}

/// GET /api/v1/dia-ban/{id}/nhap-don/anh-the/{loai}?don_id= (`anh_the`): ảnh một mặt thẻ đã cắt/nắn; mỗi lượt xem ghi nhật ký
/// xem giấy tờ. Chưa có mặt đó → 404 `chua_co_anh`.
pub async fn anh_the(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let loai = g.ma()?;
    // tham số của FastAPI kiểm trước thân hàm: loai Literal['truoc', 'sau'], don_id bắt buộc ≤ 40 ký tự (giá trị cuối khi lặp)
    let don_id = form_urlencoded::parse(g.dau.uri.query().unwrap_or_default().as_bytes())
        .filter(|(k, _)| k == "don_id")
        .last()
        .map(|(_, v)| v.into_owned());
    let loai = match loai {
        "truoc" => "truoc",
        "sau" => "sau",
        _ => "",
    };
    let don_id = match (loai.is_empty(), don_id) {
        (true, Some(v)) if v.chars().count() <= 40 => {
            let mut t = Than::rong();
            t.sai("loai");
            t.xong()?;
            v
        }
        (true, _) => return Err(Loi::Nhuong("loai và don_id cùng sai: thứ tự lỗi 422 của FastAPI")),
        (false, Some(v)) if v.chars().count() <= 40 => v,
        (false, _) => {
            let mut t = Than::rong();
            t.sai("don_id");
            t.xong()?;
            String::new()
        }
    };
    g.dia_ban(db, true).await?;
    let (id, du_lieu) = mat_the(g, db, &don_id, loai).await?;
    let Some(du_lieu) = du_lieu else {
        return Err(api(
            StatusCode::NOT_FOUND,
            "chua_co_anh",
            "Chưa có ảnh mặt thẻ này — chụp trước rồi xem.",
            None,
        ));
    };
    ghi_xem(g, db, id, ten_anh(loai)).await?;
    Ok(tra_tep(
        vec![("content-type", "image/jpeg".to_string()), ("cache-control", KHONG_LUU.to_string())],
        du_lieu,
    ))
}

/// Chỉnh một mặt thẻ (`ChinhMatVao`): xoay độ bước 90, phóng 1..3, kéo lệch tâm hộp cắt -0,5..0,5 (kẹp ở [`chuan_chinh`]).
#[derive(Clone, Copy, Default)]
struct Chinh {
    xoay: i64,
    phong: f64,
    dx: f64,
    dy: f64,
}

/// `_clamp_adjustment`: (xoay, phong, dx, dy) đã kẹp — `round` của Python là làm tròn nửa chẵn, NaN / vô cực về cận dưới.
fn chuan_chinh(c: &Chinh) -> (i64, f64, f64, f64) {
    let xoay = ((c.xoay as f64 / 90.0).round_ties_even() * 90.0).rem_euclid(360.0) as i64;
    let kep = |v: f64, thap: f64, cao: f64| {
        if v.is_nan() || v.is_infinite() { thap } else { v.clamp(thap, cao) }
    };
    (xoay, kep(c.phong, 1.0, 3.0), kep(c.dx, -0.5, 0.5), kep(c.dy, -0.5, 0.5))
}

/// `_crop_box`: hộp cắt (x0, y0, x1, y1) khi phóng/kéo.
fn hop_cat(rong: f64, cao: f64, phong: f64, dx: f64, dy: f64) -> (f64, f64, f64, f64) {
    let (w, h) = (rong / phong, cao / phong);
    let x0 = (rong - w).min((rong / 2.0 + dx * w - w / 2.0).max(0.0));
    let y0 = (cao - h).min((cao / 2.0 + dy * h - h / 2.0).max(0.0));
    (x0, y0, x0 + w, y0 + h)
}

/// `_adjusted_card_image`: cắt theo phóng/kéo rồi xoay bước 90 theo chiều kim đồng hồ, JPEG chất lượng 92; không chỉnh → nguyên byte.
/// Ảnh không phải JPEG / PNG, giải mã / mã hóa lại không được → nhường (Pillow mở được nhiều dạng hơn, ảnh hỏng nó giữ nguyên).
fn anh_da_chinh(du_lieu: &[u8], c: &Chinh) -> Kq<Vec<u8>> {
    let (xoay, phong, dx, dy) = chuan_chinh(c);
    if xoay == 0 && phong == 1.0 && dx == 0.0 && dy == 0.0 {
        return Ok(du_lieu.to_vec());
    }
    if !(du_lieu.starts_with(b"\xff\xd8\xff") || du_lieu.starts_with(b"\x89PNG\r\n\x1a\n")) {
        return Err(Loi::Nhuong("ảnh mặt thẻ không phải JPEG / PNG: Pillow của bản Python mở"));
    }
    let im = image::load_from_memory(du_lieu)
        .map_err(|_| Loi::Nhuong("ảnh mặt thẻ giải mã không được: Pillow của bản Python"))?
        .to_rgb8();
    let im = if phong != 1.0 || dx != 0.0 || dy != 0.0 {
        let (x0, y0, x1, y1) = hop_cat(f64::from(im.width()), f64::from(im.height()), phong, dx, dy);
        // tuple(round(v) for v in …) của Python: làm tròn nửa chẵn từng tọa độ
        let (x0, y0, x1, y1) = (
            x0.round_ties_even() as u32,
            y0.round_ties_even() as u32,
            x1.round_ties_even() as u32,
            y1.round_ties_even() as u32,
        );
        if x1 <= x0 || y1 <= y0 {
            return Err(Loi::Nhuong("hộp cắt rỗng: Pillow của bản Python"));
        }
        image::imageops::crop_imm(&im, x0, y0, x1 - x0, y1 - y0).to_image()
    } else {
        im
    };
    let im = match xoay {
        90 => image::imageops::rotate90(&im),
        180 => image::imageops::rotate180(&im),
        270 => image::imageops::rotate270(&im),
        _ => im,
    };
    let mut ra = Vec::new();
    use image::ImageEncoder as _;
    image::codecs::jpeg::JpegEncoder::new_with_quality(&mut ra, 92)
        .write_image(im.as_raw(), im.width(), im.height(), image::ExtendedColorType::Rgb8)
        .map_err(|_| Loi::Nhuong("ảnh mặt thẻ mã hóa JPEG không được"))?;
    Ok(ra)
}

/// Một mục `trang` của thân PDF (`TrangInVao`) đã đọc; dạng pydantic tự đổi kiểu / lỗi lồng → None (nhường).
struct Trang {
    don_id: String,
    truoc: Chinh,
    sau: Chinh,
}

fn chinh(v: Option<&serde_json::value::RawValue>) -> Option<Chinh> {
    let Some(v) = v else {
        return Some(Chinh {
            phong: 1.0,
            ..Chinh::default()
        });
    };
    let o: serde_json::Map<String, serde_json::Value> = serde_json::from_str(v.get()).ok()?;
    let xoay = match o.get("xoay") {
        None => 0,
        Some(x) => x.as_i64()?,
    };
    let thuc = |ten: &str, mac_dinh: f64| match o.get(ten) {
        None => Some(mac_dinh),
        Some(x) => x.as_f64(),
    };
    Some(Chinh {
        xoay,
        phong: thuc("phong", 1.0)?,
        dx: thuc("dx", 0.0)?,
        dy: thuc("dy", 0.0)?,
    })
}

fn trang(t: &Than) -> Option<Trang> {
    let don_id = match t.tho_gt("don_id") {
        None => String::new(),
        Some(v) => {
            let s: String = serde_json::from_str(v.get()).ok()?;
            if s.chars().count() > 40 || s.contains('\0') {
                return None;
            }
            s
        }
    };
    Some(Trang {
        don_id,
        truoc: chinh(t.tho_gt("truoc"))?,
        sau: chinh(t.tho_gt("sau"))?,
    })
}

/// HTML tờ in đúng từng chữ như bản Python: THE_RONG_MM = 85.6, THE_CAO_MM = 54.0 (f-string của Python in 54.0).
fn html_trang(trang_html: &[String]) -> String {
    format!(
        "<!DOCTYPE html><html lang=\"vi\"><head><meta charset=\"utf-8\"><title>CCCD</title><style>\
         @page {{ size: A4; margin: 0 }} * {{ margin: 0; padding: 0; box-sizing: border-box }}\
         .trang {{ width: 210mm; height: 297mm; display: flex; flex-direction: column; align-items: center; \
         justify-content: center; gap: 12mm; page-break-after: always }} .trang:last-child {{ page-break-after: auto }}\
         .trang img, .trang .trong {{ width: 85.6mm; height: 54.0mm; object-fit: contain }}\
         </style></head><body>{}</body></html>",
        trang_html.concat()
    )
}

/// POST /api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/pdf (`chi_in_cccd_pdf`): mỗi mục `trang` một tờ A4, hai mặt thẻ đúng cỡ thật
/// xếp dọc giữa tờ (mặt thiếu để trống chỗ của nó), người chưa có ảnh nào bị bỏ; không trang nào có ảnh → 422.
pub async fn pdf(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let mut t = g.than()?;
    let co = t.ds_con("trang");
    let ds = t.mac_dinh("trang", co, Vec::new());
    let cac: Vec<Option<Trang>> = ds.iter().map(trang).collect();
    if ds.len() > TRANG_IN_TOI_DA {
        if cac.iter().any(Option::is_none) {
            return Err(Loi::Nhuong("trang quá 50 và có mục sai: thứ tự lỗi 422 của pydantic"));
        }
        t.sai("trang");
    }
    t.xong()?;
    let cac: Vec<Trang> = cac
        .into_iter()
        .collect::<Option<Vec<_>>>()
        .ok_or(Loi::Nhuong("mục trang / chỉnh mặt dạng pydantic tự đổi kiểu hay lỗi lồng"))?;
    let db = g.id()?;
    g.dia_ban(db, true).await?;
    let mut trang_html = Vec::new();
    for tr in &cac {
        let mut mat = Vec::new();
        for (loai, c) in [("truoc", &tr.truoc), ("sau", &tr.sau)] {
            let (_, du_lieu) = mat_the(g, db, &tr.don_id, loai).await?;
            match du_lieu {
                Some(b) => {
                    let b64 = base64::engine::general_purpose::STANDARD.encode(anh_da_chinh(&b, c)?);
                    mat.push(format!("<img src=\"data:image/jpeg;base64,{b64}\" alt=\"\">"));
                }
                None => mat.push("<div class=\"trong\"></div>".to_string()),
            }
        }
        if mat.iter().any(|m| m.contains("img")) {
            trang_html.push(format!("<section class=\"trang\">{}{}</section>", mat[0], mat[1]));
        }
    }
    if trang_html.is_empty() {
        return Err(sai("trang", "Chưa có ảnh CCCD nào để in — chụp mặt trước, mặt sau trước."));
    }
    let html = html_trang(&trang_html);
    // in sau commit (ngoài hạn 15 giây, khóa hàng đơn đang mở đã nhả) như tuyến nhap-don/pdf
    Ok(super::tra_sau(Box::pin(async move {
        let b = super::pdf_in::pdf_tu_html(&html).await.map_err(super::pdf_in::nhuong_sau)?;
        let tl = super::nhap_don_giay::tai(b, "application/pdf", "CCCD.pdf", "CCCD.pdf");
        Ok((tl.status, tl.than))
    })))
}

/// POST /api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/gan (`chi_in_cccd_gan`): Lưu kèm người. Lượt chép thật nhường Python (xem đầu
/// file: chép ảnh gốc rồi `_process_images` xử lý/đọc lại); các lỗi trước đó bản Rust trả đúng như bản Python, đúng thứ tự kiểm.
pub async fn gan(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let mut t = g.than()?;
    let rb = super::nhap::chu(0, 40);
    let co = t.chu("tu_don_id", &rb);
    let tu_don_id = t.mac_dinh("tu_don_id", co, String::new());
    let co = t.chu("den_don_id", &rb);
    let den_don_id = t.mac_dinh("den_don_id", co, String::new());
    t.xong()?;
    let db = g.id()?;
    g.dia_ban(db, true).await?;
    // thứ tự của bản Python: đọc mã + tra đơn nguồn, đọc mã + tra đơn đích (khóa hàng), rồi mới xét đơn nào đã đóng
    let tu = ph::id_don(&tu_don_id, "tu_don_id")?;
    let anh_tu: Option<String> =
        sqlx::query_scalar("SELECT COALESCE(anh::text, 'null') FROM don_mo WHERE id = $1 AND dia_ban_id = $2 AND dong_luc IS NULL")
            .bind(tu)
            .bind(db)
            .fetch_optional(&mut *g.kn)
            .await?;
    let den = ph::id_don(&den_don_id, "den_don_id")?;
    let co_den: Option<i64> = sqlx::query_scalar("SELECT id FROM don_mo WHERE id = $1 AND dia_ban_id = $2 AND dong_luc IS NULL FOR UPDATE")
        .bind(den)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    let (Some(anh_tu), Some(_)) = (anh_tu, co_den) else {
        return Err(khong_co("Phiên chụp hoặc đơn đang nhập đã đóng — tải lại trang (F5)."));
    };
    let anh = crate::tuyen::ban_do::json::doc(anh_tu.as_bytes())?;
    let anh = ph::tu(Some(&anh), "don_mo.anh không phải dict")?;
    let co_mat = ["truoc", "sau"].iter().any(|l| ph::lay(anh, l).is_some_and(ph::dung));
    if !co_mat {
        return Err(sai("tu_don_id", "Người này chưa có ảnh CCCD để lưu kèm — chụp trước."));
    }
    ph::thu_muc(g, den)?; // _kho_don của bản Python (sau lần ghi của nó — giao dịch bỏ khi lỗi nên cùng kết quả): chưa đặt kho → 503
    Err(Loi::Nhuong(
        "Lưu kèm người: bản Python chép ảnh gốc hai mặt rồi xử lý/đọc lại (KhoDon cắt thẻ / đọc QR)",
    ))
}

#[cfg(test)]
mod test {
    use super::*;

    fn anh_png(rong: u32, cao: u32) -> Vec<u8> {
        let im = image::RgbImage::from_fn(rong, cao, |x, y| {
            image::Rgb([(x * 255 / rong.max(1)) as u8, (y * 255 / cao.max(1)) as u8, 128])
        });
        let mut b = Vec::new();
        im.write_to(&mut std::io::Cursor::new(&mut b), image::ImageFormat::Png).unwrap();
        b
    }

    fn co(b: &[u8]) -> (u32, u32) {
        let im = image::load_from_memory(b).unwrap();
        (im.width(), im.height())
    }

    #[test]
    fn chuan_chinh_va_hop_cat_nhu_python() {
        // test_chi_in_cccd_hop_cat_va_chuan_chinh của bản Python
        assert_eq!(hop_cat(1000.0, 600.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1000.0, 600.0));
        assert_eq!(hop_cat(1000.0, 600.0, 2.0, 0.5, -0.5), (500.0, 0.0, 1000.0, 300.0));
        assert_eq!(
            chuan_chinh(&Chinh {
                xoay: -90,
                phong: 9.0,
                dx: 2.0,
                dy: -2.0
            }),
            (270, 3.0, 0.5, -0.5)
        );
        // round nửa chẵn của Python: 45 độ → 0 (0,5 → 0), 135 → 180 (1,5 → 2), 225 → 180 (2,5 → 2)
        for (vao, ra) in [(45, 0), (135, 180), (225, 180), (315, 360 % 360), (-45, 0), (450, 90)] {
            assert_eq!(
                chuan_chinh(&Chinh {
                    xoay: vao,
                    phong: 1.0,
                    dx: 0.0,
                    dy: 0.0
                })
                .0,
                ra,
                "xoay {vao}"
            );
        }
        // NaN / vô cực về cận dưới như kep của bản Python
        assert_eq!(
            chuan_chinh(&Chinh {
                xoay: 0,
                phong: f64::INFINITY,
                dx: f64::NAN,
                dy: f64::NEG_INFINITY
            }),
            (0, 1.0, -0.5, -0.5)
        );
    }

    #[test]
    fn html_trang_dung_tung_chu_nhu_python() {
        assert_eq!(
            html_trang(&["<section class=\"trang\">A</section>".to_string()]),
            "<!DOCTYPE html><html lang=\"vi\"><head><meta charset=\"utf-8\"><title>CCCD</title><style>@page { size: A4; margin: 0 } \
             * { margin: 0; padding: 0; box-sizing: border-box }.trang { width: 210mm; height: 297mm; display: flex; \
             flex-direction: column; align-items: center; justify-content: center; gap: 12mm; page-break-after: always } \
             .trang:last-child { page-break-after: auto }.trang img, .trang .trong { width: 85.6mm; height: 54.0mm; \
             object-fit: contain }</style></head><body><section class=\"trang\">A</section></body></html>"
        );
    }

    #[test]
    fn anh_da_chinh_xoay_cat_va_nguyen_byte() {
        let goc = anh_png(200, 100);
        // không chỉnh (kể cả xoay 360 / phong kẹp về 1): nguyên byte
        assert_eq!(
            anh_da_chinh(
                &goc,
                &Chinh {
                    phong: 1.0,
                    ..Default::default()
                }
            )
            .unwrap(),
            goc
        );
        assert_eq!(
            anh_da_chinh(
                &goc,
                &Chinh {
                    xoay: 360,
                    phong: 0.5,
                    dx: 0.0,
                    dy: 0.0
                }
            )
            .unwrap(),
            goc
        );
        // xoay 90 theo chiều kim đồng hồ như CSS rotate / PIL rotate(-90): 200×100 → 100×200, góc trên-trái cũ về trên-phải
        let xoay = anh_da_chinh(
            &goc,
            &Chinh {
                xoay: 90,
                phong: 1.0,
                dx: 0.0,
                dy: 0.0,
            },
        )
        .unwrap();
        assert_eq!(co(&xoay), (100, 200));
        assert!(xoay.starts_with(b"\xff\xd8\xff"), "JPEG");
        let im = image::load_from_memory(&xoay).unwrap().to_rgb8();
        assert!(
            im.get_pixel(99, 0)[0] < 40,
            "trên-phải là góc trên-trái cũ (đỏ thấp): {:?}",
            im.get_pixel(99, 0)
        );
        // phóng 2 cắt giữa: 200×100 → 100×50; kéo hết phải: hộp sát mép phải
        let cat = anh_da_chinh(
            &goc,
            &Chinh {
                xoay: 0,
                phong: 2.0,
                dx: 0.0,
                dy: 0.0,
            },
        )
        .unwrap();
        assert_eq!(co(&cat), (100, 50));
        // ảnh hỏng / dạng lạ có chỉnh → nhường Python (Pillow giữ nguyên hay mở được)
        assert!(matches!(
            anh_da_chinh(
                b"khong phai anh",
                &Chinh {
                    xoay: 90,
                    phong: 1.0,
                    dx: 0.0,
                    dy: 0.0
                }
            ),
            Err(Loi::Nhuong(_))
        ));
        assert!(matches!(
            anh_da_chinh(
                b"\xff\xd8\xffhong",
                &Chinh {
                    xoay: 90,
                    phong: 1.0,
                    dx: 0.0,
                    dy: 0.0
                }
            ),
            Err(Loi::Nhuong(_))
        ));
        // ảnh hỏng không chỉnh: nguyên byte như bản Python
        assert_eq!(
            anh_da_chinh(
                b"khong phai anh",
                &Chinh {
                    phong: 1.0,
                    ..Default::default()
                }
            )
            .unwrap(),
            b"khong phai anh"
        );
    }
}
