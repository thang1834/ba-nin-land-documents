//! Trang Nhập đơn — dựng giấy không ghi gì (routers/nhap_don.py): POST …/nhap-don/xem-truoc (HTML), …/nhap-don/word (.docx),
//! …/nhap-don/pdf (PDF in bằng Chromium — `pdf_in.rs`), …/nhap-don/thua (dấu ✓ / ✗ của tờ / thửa trong danh sách Bước 1). POST nên nằm ở
//! bảng tuyến ghi; chỉ hai lệnh ghi của xác thực.
//!
//! Ô form: `loi::ui_core::nhap_don::{chuan_bi, thong_bao}`; điền mẫu / thông báo / HTML: crate `don` (cùng HTML từng byte; file Word của
//! đơn: từng phần giải nén trùng từng byte python-docx khi mẫu ở dạng python-docx lưu — byte nén của gói zip khác; Word của Thông báo và
//! mẫu do công cụ khác lưu chỉ trùng sau chuẩn hóa XML → nhường). Kính gửi / địa
//! danh theo địa bàn như `_noi` (`cau_hinh_cua`). Thân mang `don_id` của một đơn đang mở ở địa bàn: chữ ký / hai mặt thẻ đã xử lý lấy từ
//! phiên KhoDon (`<kho tệp>/../don_web/_don/<id>/`) khi không còn ảnh phải xử lý; còn ảnh phải cắt thẻ / chuẩn hóa chữ ký (OpenCV / Pillow
//! của bản Python), phiên chưa có phien.json → nhường; lỗi của mẫu (422 mau_loi — câu do Python viết) → nhường; du_lieu có `chung_quyen` khác null (đơn kèm
//! trang Mẫu số 15a, 27/11/2026), mẫu nnN (trang Danh sách các thửa đất khổ ngang, 27/11/2026 — crate `don` trả KhongChac) → nhường.

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::ui_core::LoiO;
use loi::ui_core::ban_do::ma_to_thua;
use loi::ui_core::gio::doc_ngay_iso;
use loi::ui_core::nhap_don::{chuan_bi, ket_qua_thua, sach, thong_bao};

use super::nhap_don_phien as ph;
use super::than::{CHU_TU_DO, Chu, Co};
use super::{Ghi, Than, TraLoi, tra_tep, tra_v};
use crate::bang_py::DON_TEP;
use crate::loi_api::{Kq, Loi, api};
use crate::sql_gio_vn;
use crate::tuyen::ban_do::ghi::du_lieu_doc;
use crate::tuyen::cau_hinh_app::cau_hinh_cua;

const KHONG_LUU: &str = "private, no-store";
const MIME_DOCX: &str = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const fn chu(nhieu: usize) -> Chu {
    Chu { it: 0, nhieu, mau: None }
}
/// nhap_don_form.Chu
const CHU: Chu = chu(500);
/// (mã mẫu, tên file trong data/templates/word/) — config.WORD_*
const MAU_WORD: [(&str, &str); 3] = [
    ("dat_o", "Mẫu đất ở.docx"),
    ("nn1", "Mẫu đất nông nghiệp 1 chủ 1 thửa.docx"),
    ("nnN", "Mẫu đất nông nghiệp 1 chủ nhiều thửa.docx"),
];
/// Các trường của DuLieu theo thứ tự khai (trước cac_thua).
const O_DU_LIEU: [&str; 17] = [
    "ho_ten",
    "nam_sinh",
    "cccd",
    "dia_chi",
    "dien_thoai",
    "email",
    "giay_to",
    "thua",
    "to",
    "dia_chi_thua",
    "dien_tich",
    "dt_chung",
    "loai_dat",
    "thoi_diem",
    "thoi_diem_ngay",
    "thoi_han",
    "nguon_goc",
];
const O_THUA: [&str; 7] = ["thua", "to", "dia_chi", "dien_tich", "loai_dat", "thoi_han", "nguon_goc"];

/// Thân DonWeb đã đọc; du_lieu / tb là chữ JSON của model_dump (V có Rc — không giữ qua điểm chờ).
pub(super) struct DonWeb {
    pub(super) mau: String,
    pub(super) du_lieu: String,
    giay: &'static str,
    tb: String,
    pub(super) don_id: String,
}

/// Chữ JSON (dict) → Tu.
pub(super) fn tu_json(s: &str) -> Kq<Tu> {
    match crate::tuyen::ban_do::json::doc(s.as_bytes())?.v() {
        V::Tu(t) => Ok(t),
        _ => Err(Loi::Nhuong("không phải dict")),
    }
}

/// Các trường chữ của một mô hình con (đều có mặc định '') → Tu theo thứ tự khai.
fn cac_chu(c: &mut Than, ten: &[&'static str], rb: &Chu, ra: &mut Tu) {
    for &k in ten {
        let co = c.chu(k, rb);
        let v = c.mac_dinh(k, co, String::new());
        ra.dat(k, v);
    }
}

/// DuLieu.model_dump(); lỗi bên trong (pydantic báo ở loc lồng) → nhường qua `nhan_con`.
fn du_lieu(t: &mut Than, mut c: Than) -> Tu {
    let mut d = Tu::default();
    for &k in &O_DU_LIEU {
        match k {
            "giay_to" => {
                let co = c.ds_chu(k);
                let ds = c.mac_dinh(k, co, vec!["CCCD".to_string(), String::new(), String::new()]);
                if ds.len() > 3 || ds.iter().any(|x| x.chars().count() > 500) {
                    c.sai(k);
                }
                d.dat(k, V::Ds(ds.into_iter().map(V::Chu).collect()));
            }
            "thoi_diem_ngay" => cac_chu(&mut c, &[k], &CHU_TU_DO, &mut d),
            _ => cac_chu(&mut c, &[k], &CHU, &mut d),
        }
    }
    if c.tho_gt("chung_quyen").is_some_and(|v| v.get().trim() != "null") {
        // DuLieu.chung_quyen (27/11/2026): đơn kèm trang Mẫu số 15a — crate don chưa dựng
        c.nhuong_vi("đơn chung quyền: trang Mẫu số 15a do bản Python dựng");
    }
    let co = c.ds_con("cac_thua");
    let ds = c.mac_dinh("cac_thua", co, Vec::new());
    if ds.len() > 300 {
        c.sai("cac_thua");
    }
    let mut thua = Vec::with_capacity(ds.len());
    for mut x in ds {
        let mut r = Tu::default();
        cac_chu(&mut x, &O_THUA, &CHU, &mut r);
        c.nhan_con(x);
        thua.push(V::Tu(r));
    }
    d.dat("cac_thua", V::Ds(thua));
    t.nhan_con(c);
    d
}

/// DonWeb: mau, du_lieu, giay, tb (DonForm) + don_id, don_rev — lỗi theo thứ tự khai của mô hình.
pub(super) fn doc_don_web(t: &mut Than) -> Kq<DonWeb> {
    let co = t.chu("mau", &CHU_TU_DO);
    let mau = t.bat_buoc("mau", co);
    let du_lieu_t = match t.con("du_lieu") {
        Co::Gt(c) => du_lieu(t, c),
        Co::Thieu | Co::Rong => {
            t.sai("du_lieu");
            Tu::default()
        }
        Co::Loi => Tu::default(),
    };
    let co = t.chon("giay", &["don", "tb"]);
    let giay = t.mac_dinh("giay", co, "don");
    let mut tb = Tu::default();
    match t.con("tb") {
        Co::Gt(mut c) => {
            cac_chu(&mut c, &["so"], &CHU, &mut tb);
            cac_chu(&mut c, &["ngay", "ngay_dk"], &chu(10), &mut tb);
            cac_chu(&mut c, &["xac_nhan"], &chu(3000), &mut tb);
            cac_chu(&mut c, &["noi_nhan"], &chu(1000), &mut tb);
            t.nhan_con(c);
        }
        Co::Thieu => {
            for k in ["so", "ngay", "ngay_dk", "xac_nhan", "noi_nhan"] {
                tb.dat(k, "");
            }
        }
        Co::Rong => t.sai("tb"),
        Co::Loi => {}
    }
    let co = t.chu("don_id", &chu(40));
    let don_id = t.mac_dinh("don_id", co, String::new());
    let co = t.so("don_rev", i64::MIN, i64::MAX);
    let _ = t.mac_dinh("don_rev", co, 0);
    Ok(DonWeb {
        mau,
        du_lieu: tra_v::in_ra(&V::Tu(du_lieu_t))?,
        giay,
        tb: tra_v::in_ra(&V::Tu(tb))?,
        don_id,
    })
}

/// LoiApi(422, DU_LIEU_SAI, cau, truong=truong)
fn sai(truong: &str, cau: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

pub(super) fn sai_o(e: &LoiO) -> Loi {
    sai(e.truong, &e.cau)
}

/// Ảnh đã xử lý của phiên đơn: (loại, byte).
pub(super) type AnhPhien = Vec<(&'static str, Vec<u8>)>;

/// `_anh_cua`: {loại: byte ảnh đã xử lý} của đơn đang mở trong thân. Không có / không quyền sửa / không phải đơn còn mở ở địa bàn này →
/// không ảnh; `_xu_ly` còn việc phải làm (ảnh gốc chưa xử lý, ảnh đã gỡ) hay phiên chưa có phien.json → nhường.
pub(super) async fn anh_cua(g: &mut Ghi<'_>, db: i64, don_id: &str) -> Kq<AnhPhien> {
    if don_id.is_empty() {
        return Ok(Vec::new());
    }
    if !don_id.bytes().all(|b| b.is_ascii_digit()) {
        if don_id.chars().any(|c| !c.is_ascii() && c.is_numeric()) {
            return Err(Loi::Nhuong("mã đơn có chữ số Unicode (str.isdigit / int() của Python)"));
        }
        return Err(sai("don_id", "Mã đơn điện thoại không hợp lệ — tải lại trang (F5)."));
    }
    if don_id.len() > 18 {
        return Err(sai("don_id", "Mã đơn điện thoại không hợp lệ — tải lại trang (F5)."));
    }
    let id: i64 = don_id.parse().map_err(|_| Loi::Nhuong("mã đơn lạ"))?;
    if !g.ai.la_admin() {
        let vai: Option<String> = sqlx::query_scalar("SELECT vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2")
            .bind(g.ai.nguoi_id)
            .bind(db)
            .fetch_optional(&mut *g.kn)
            .await?;
        if vai.as_deref() != Some("sua") {
            return Ok(Vec::new());
        }
    }
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM don_mo WHERE id = $1 AND dia_ban_id = $2 AND dong_luc IS NULL")
        .bind(id)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co.is_none() {
        return Ok(Vec::new());
    }
    let tm = ph::thu_muc(g, id)?;
    // _xu_ly: khóa hàng đơn (giữ tới commit), rồi xét ảnh phải xử lý
    let r = sqlx::query("SELECT anh::text AS anh, ket_qua::text AS ket_qua FROM don_mo WHERE id = $1 FOR UPDATE")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let p = ph::doc_phien(&tm)?.ok_or(Loi::Nhuong("phiên chưa có phien.json (KhoDon.dam_bao tạo)"))?;
    let anh_p = ph::anh_phien(&p)?;
    ph::khong_xu_ly(&ph::cot(&r, "anh")?, &ph::cot(&r, "ket_qua")?, anh_p, None)?;
    let mut ra = Vec::new();
    for (loai, _) in anh_p {
        // kd.anh(kid, loai): loại ngoài TEP → ValueError của bản Python; tệp chưa có / rỗng → không ảnh
        let &(l, ten) = DON_TEP
            .iter()
            .find(|x| *x.0 == **loai)
            .ok_or(Loi::Nhuong("loại ảnh lạ trong phiên"))?;
        if let Ok(b) = std::fs::read(tm.join(ten))
            && !b.is_empty()
        {
            ra.push((l, b));
        }
    }
    Ok(ra)
}

/// Phần đọc CSDL của `_giay`: (Kính gửi, địa danh, hôm nay).
pub(super) async fn noi(g: &mut Ghi<'_>, db: i64) -> Kq<(String, String, Ngay)> {
    let ch = cau_hinh_cua(&mut *g.kn, db).await?;
    let xa_moi = match ch.lay("xa_moi") {
        None => String::new(),
        Some(v) => match v.chu() {
            Some(s) => s.to_string(),
            None if !v.co() => String::new(),
            None => return Err(Loi::Nhuong("xa_moi không phải chữ")),
        },
    };
    // don_word.kinh_gui_tu(xa_moi); trống → chữ sẵn trong mẫu đất ở (kinh_gui_trong_mau)
    let kinh_gui = match xa_moi.split_once(' ') {
        Some((cap, ten)) if !ten.is_empty() => format!("Ủy ban nhân dân {} {ten}", cap.to_lowercase()),
        _ => match std::fs::read(duong_mau("dat_o")?) {
            Ok(b) => don::TaiLieu::doc(&b)
                .and_then(|tl| don::don_word::kinh_gui_trong_mau(&tl))
                .map_err(|_| Loi::Nhuong("mẫu đất ở đọc không được"))?,
            Err(_) => String::new(),
        },
    };
    let dia_danh = match ch.lay("xa").and_then(|v| v.chu()) {
        Some(s) => s.to_string(),
        None => return Err(Loi::Nhuong("tên xã lạ")),
    };
    if kinh_gui.is_empty() || dia_danh.is_empty() {
        // tao_don lấy kinh_gui_mac_dinh() / dia_danh_mac_dinh() theo địa bàn đang chọn của config — không theo CSDL
        return Err(Loi::Nhuong("Kính gửi / địa danh trống: bản Python lấy theo config"));
    }
    let hom_nay: String = sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()", "YYYY-MM-DD")))
        .fetch_one(&mut *g.kn)
        .await?;
    let hom_nay = doc_ngay_iso(&hom_nay).ok().flatten().ok_or(Loi::Nhuong("ngày CSDL lạ"))?;
    Ok((kinh_gui, dia_danh, hom_nay))
}

pub(super) fn duong_mau(mau: &str) -> Kq<std::path::PathBuf> {
    let ten = MAU_WORD.iter().find(|x| x.0 == mau).map(|x| x.1).ok_or(Loi::Nhuong("mẫu lạ"))?;
    Ok(std::path::Path::new("data").join("templates").join("word").join(ten))
}

/// Tên file mẫu Word của mẫu đơn (rỗng khi mẫu lạ).
pub(super) fn ten_mau(mau: &str) -> &'static str {
    MAU_WORD.iter().find(|x| x.0 == mau).map_or("", |x| x.1)
}

/// `_giay`: (tài liệu, tên file .docx, là thông báo). Đồng bộ (V có Rc).
fn giay(dw: &DonWeb, kinh_gui: &str, dia_danh: &str, hom_nay: Ngay, anh: &AnhPhien) -> Kq<(don::TaiLieu, String, bool)> {
    let khong_chac = |_| Loi::Nhuong("crate don nhường hay báo lỗi (Python 422 mau_loi)");
    let (mau, mut d) = chuan_bi(&dw.mau, &tu_json(&dw.du_lieu)?, hom_nay)
        .map_err(|_| Loi::Nhuong("chuan_bi nhường"))?
        .map_err(|e| sai_o(&e))?;
    d.dat("kinh_gui", kinh_gui);
    d.dat("dia_danh", dia_danh);
    let md = don::MacDinh {
        kinh_gui: String::new(),
        dia_danh: String::new(),
        hom_nay,
    };
    if dw.giay == "tb" {
        let tb = thong_bao(&tu_json(&dw.tb)?)
            .map_err(|_| Loi::Nhuong("thong_bao nhường"))?
            .map_err(|e| sai_o(&e))?;
        let tl = don::tao_thong_bao(&mau, &d, &tb, &md).map_err(khong_chac)?;
        return Ok((tl, don::chu::ten_file_tb(&mau, &d).map_err(khong_chac)?, true));
    }
    let duong = duong_mau(&mau)?;
    let b = std::fs::read(&duong).map_err(|_| Loi::Nhuong("thiếu mẫu Word (Python 422 mau_loi)"))?;
    let ten_mau = MAU_WORD.iter().find(|x| x.0 == mau).map_or("", |x| x.1);
    // F.gan_anh(d, anh): chữ ký + trang CCCD của phiên
    let lay = |k: &str| anh.iter().find(|x| x.0 == k).map(|x| x.1.as_slice());
    let the: Vec<&[u8]> = ["truoc", "sau"].into_iter().filter_map(lay).collect();
    let tl = don::tao_don(&b, ten_mau, &mau, &d, &md, lay("chu_ky"), &the).map_err(khong_chac)?;
    Ok((tl, don::chu::ten_file(&mau, &d).map_err(khong_chac)?, false))
}

/// Chung của xem trước / Word: đọc thân, 404 / 403, đơn đang mở, đọc Kính gửi.
async fn vao(g: &mut Ghi<'_>) -> Kq<(DonWeb, String, String, Ngay, AnhPhien)> {
    let mut t = g.than()?;
    let dw = doc_don_web(&mut t)?;
    t.xong()?;
    let db = g.id()?;
    g.dia_ban(db, false).await?;
    let anh = anh_cua(g, db, &dw.don_id).await?;
    let (kinh_gui, dia_danh, hom_nay) = noi(g, db).await?;
    Ok((dw, kinh_gui, dia_danh, hom_nay, anh))
}

pub(super) fn json_khong_luu(than: String) -> TraLoi {
    tra_tep(
        vec![
            ("content-type", "application/json".to_string()),
            ("cache-control", KHONG_LUU.to_string()),
        ],
        than.into_bytes(),
    )
}

/// POST /api/v1/dia-ban/{id}/nhap-don/xem-truoc → {html, ten_file}
pub async fn xem_truoc(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (dw, kinh_gui, dia_danh, hom_nay, anh) = vao(g).await?;
    let than = tokio::task::block_in_place(|| -> Kq<String> {
        let (tl, ten, la_tb) = giay(&dw, &kinh_gui, &dia_danh, hom_nay, &anh)?;
        let tieu_de = ten.strip_suffix(".docx").unwrap_or(&ten);
        let html = don::html_don(&tl, tieu_de, false, la_tb.then_some("Times New Roman")).map_err(|_| Loi::Nhuong("html_don nhường"))?;
        let mut ra = Tu::default();
        ra.dat("html", html);
        ra.dat("ten_file", ten);
        tra_v::in_ra(&V::Tu(ra))
    })?;
    Ok(json_khong_luu(than))
}

/// `_tai`: Content-Disposition attachment, tên ASCII + filename* UTF-8. Tên có chữ người dùng gõ: bỏ dấu nháy / gạch chéo
/// ngược / ký tự điều khiển khỏi `filename=` ASCII (#1033; `filename*` đã qua quote nên giữ nguyên tên).
pub(super) fn tai(noi_dung: Vec<u8>, kieu: &str, ten: &str, du_phong: &str) -> TraLoi {
    let ascii: String = ten
        .chars()
        .filter(|c| c.is_ascii() && !matches!(c, '"' | '\\') && !c.is_control())
        .collect();
    let ascii = if ascii.is_empty() { du_phong.to_string() } else { ascii };
    tra_tep(
        vec![
            ("content-type", kieu.to_string()),
            ("cache-control", KHONG_LUU.to_string()),
            (
                "content-disposition",
                format!(
                    "attachment; filename=\"{ascii}\"; filename*=utf-8''{}",
                    crate::tep::quote(ten, b"/")
                ),
            ),
        ],
        noi_dung,
    )
}

/// Mẫu Word mà python-docx đọc rồi viết lại đúng các byte đang có: mọi phần python-docx dựng lại khi lưu (loại nội dung, quan hệ,
/// docProps/core.xml, phần chính của word/) đã ở dạng lxml của nó (khai báo nháy đơn). Crate `don` chép nguyên phần không đụng — mẫu do
/// Word / công cụ khác lưu (khai báo nháy kép, thụt dòng) thì gói ra khác byte bản Python dù cùng nội dung → nhường.
fn mau_nhu_python_docx(b: &[u8]) -> bool {
    const KHAI_BAO: &[u8] = b"<?xml version='1.0' encoding='UTF-8' standalone='yes'?>\n<";
    let Ok(mut z) = zip::ZipArchive::new(std::io::Cursor::new(b)) else {
        return false;
    };
    for i in 0..z.len() {
        let Ok(mut f) = z.by_index(i) else { return false };
        let Ok(ten) = f.name().map(|s| s.to_string()) else { return false };
        let trong_word = ten.strip_prefix("word/").filter(|r| !r.contains('/') && r.ends_with(".xml"));
        let dung_lai = ten == "[Content_Types].xml"
            || ten.ends_with(".rels")
            || ten == "docProps/core.xml"
            || trong_word.is_some_and(|r| {
                ["document", "styles", "numbering", "settings", "comments", "header", "footer"]
                    .iter()
                    .any(|p| r.starts_with(p))
            });
        if !dung_lai {
            continue;
        }
        let mut dau = vec![0u8; KHAI_BAO.len()];
        if std::io::Read::read_exact(&mut f, &mut dau).is_err() || dau != KHAI_BAO {
            return false;
        }
    }
    true
}

/// POST /api/v1/dia-ban/{id}/nhap-don/word → tệp .docx
pub async fn word(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (dw, kinh_gui, dia_danh, hom_nay, anh) = vao(g).await?;
    let (b, ten, la_tb) = tokio::task::block_in_place(|| -> Kq<(Vec<u8>, String, bool)> {
        let (tl, ten, la_tb) = giay(&dw, &kinh_gui, &dia_danh, hom_nay, &anh)?;
        if la_tb {
            // Thông báo: crate `don` dựng từ mac_dinh.docx chép nguyên (thụt dòng, thứ tự phần khác python-docx) — chỉ trùng C14N
            return Err(Loi::Nhuong("Word Thông báo chỉ trùng bản Python sau chuẩn hóa XML"));
        }
        let mau = std::fs::read(duong_mau(&dw.mau)?).map_err(|_| Loi::Nhuong("thiếu mẫu Word"))?;
        if !mau_nhu_python_docx(&mau) {
            return Err(Loi::Nhuong("mẫu Word không ở dạng python-docx lưu: gói ra khác byte bản Python"));
        }
        Ok((tl.ghi().map_err(|_| Loi::Nhuong("không ghi được .docx"))?, ten, la_tb))
    })?;
    let du_phong = if la_tb { "Thong_bao.docx" } else { "Don_dang_ky.docx" };
    Ok(tai(b, MIME_DOCX, &ten, du_phong))
}

/// POST /api/v1/dia-ban/{id}/nhap-don/pdf → một file A4 giống bản in (đơn + trang CCCD khi có), in bằng Chromium như bản Python.
pub async fn pdf(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (dw, kinh_gui, dia_danh, hom_nay, anh) = vao(g).await?;
    let (html, ten_pdf, la_tb) = tokio::task::block_in_place(|| -> Kq<(String, String, bool)> {
        let (tl, ten, la_tb) = giay(&dw, &kinh_gui, &dia_danh, hom_nay, &anh)?;
        let goc = ten.strip_suffix(".docx").unwrap_or(&ten);
        let html = don::html_don(&tl, goc, false, la_tb.then_some("Times New Roman")).map_err(|_| Loi::Nhuong("html_don nhường"))?;
        Ok((html, format!("{goc}.pdf"), la_tb))
    })?;
    // in sau commit (ngoài hạn 15 giây, khóa hàng đơn đang mở đã nhả)
    Ok(super::tra_sau(Box::pin(async move {
        let b = super::pdf_in::pdf_tu_html(&html).await.map_err(super::pdf_in::nhuong_sau)?;
        let du_phong = if la_tb { "Thong_bao.pdf" } else { "Don_dang_ky.pdf" };
        let tl = tai(b, "application/pdf", &ten_pdf, du_phong);
        Ok((tl.status, tl.than))
    })))
}

/// bool(v) của Python với giá trị đọc từ JSONB.
fn dung_py(v: &crate::tuyen::ban_do::json::J) -> bool {
    use crate::tuyen::ban_do::json::J;
    match v {
        J::Rong => false,
        J::Dung(b) => *b,
        J::So(n) => *n != 0,
        J::Thuc(x) => *x != 0.0,
        J::Chu(s) => !s.is_empty(),
        J::Ds(d) => !d.is_empty(),
        J::Tu(t) => !t.is_empty(),
    }
}

/// ANH_DA_LUU: (loại ảnh, cột tệp) theo thứ tự của bản Python.
const ANH_DA_LUU: [(&str, &str); 3] = [("chu_ky", "tep_chu_ky_id"), ("truoc", "tep_truoc_id"), ("sau", "tep_sau_id")];

/// Ảnh đã lưu của đơn trong kho tệp (`kho.mo(sha).read_bytes()` — KhoTep.mo đặt lại giờ sửa tệp cũ quá một giờ): chưa có kho → không ảnh;
/// sha lạ, tệp không còn trên đĩa (bản Python tải từ Drive hay bỏ qua) → nhường.
fn anh_kho(g: &Ghi<'_>, sha: Option<&str>) -> Kq<Option<Vec<u8>>> {
    let (Some(sha), Some(goc)) = (sha, g.app.cau_hinh.kho_tep.as_ref()) else {
        return Ok(None);
    };
    if goc.is_relative() {
        return Err(Loi::Nhuong("kho tệp là đường dẫn tương đối"));
    }
    let mut f = crate::tep::kho::mo(goc, sha)?;
    let mut b = Vec::new();
    std::io::Read::read_to_end(&mut f, &mut b).map_err(|_| Loi::Nhuong("ảnh của đơn đọc không được"))?;
    Ok(Some(b))
}

/// GET /api/v1/dia-ban/{id}/nhap-don/da-luu/{don}/word (`word_da_luu`): .docx của một đơn đã lưu dựng lại từ form.than + chữ ký / hai mặt thẻ đã
/// lưu, ngày in = form.ngay_don (không có → ngày lưu); đơn của người khác → nhật ký `tai_ve`. Nhường như tuyến Word: mẫu không ở dạng
/// python-docx lưu, lỗi của mẫu, đơn chung quyền / nhiều thửa; thêm: ngày đơn viết khác `YYYY-MM-DD`, ảnh không còn trên đĩa.
pub async fn word_da_luu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (db, don_id) = match g.so.as_slice() {
        [a, b] => (*a, *b),
        _ => return Err(Loi::Nhuong("thiếu id")),
    };
    g.dia_ban(db, false).await?;
    let r = sqlx::query(
        "SELECT d.trang_thai, d.form::text AS form, to_char(d.ngay_luu, 'YYYY-MM-DD') AS ngay_luu, d.nguoi_dung_id, d.ma,
                (SELECT sha256 FROM tep WHERE id = d.tep_chu_ky_id) AS chu_ky, (SELECT sha256 FROM tep WHERE id = d.tep_truoc_id) AS truoc,
                (SELECT sha256 FROM tep WHERE id = d.tep_sau_id) AS sau
           FROM don_dkdd d WHERE d.id = $1 AND d.dia_ban_id = $2",
    )
    .bind(don_id)
    .bind(db)
    .fetch_optional(&mut *g.kn)
    .await?;
    use sqlx::Row as _;
    let r = match r {
        Some(r) if r.try_get::<String, _>("trang_thai")? != "huy" => r,
        _ => return Err(crate::loi_api::khong_co("Không có đơn này (có thể đã bị xóa).")),
    };
    let khong_form = |cau: &str| api(StatusCode::UNPROCESSABLE_ENTITY, "khong_co_form", cau, None);
    let form = crate::tuyen::ban_do::json::doc(r.try_get::<String, _>("form")?.as_bytes())?;
    let luu = form.lay("than").filter(|v| matches!(v, crate::tuyen::ban_do::json::J::Tu(_)));
    let co_mau = luu.and_then(|v| v.lay("mau")).is_some_and(dung_py);
    let (Some(luu), true) = (luu, co_mau) else {
        return Err(khong_form(
            "Đơn này lưu không kèm nội dung form (đơn điện thoại gửi) — không dựng được Word; xem PDF đơn, hoặc sửa đơn rồi lưu lại để có nội dung form.",
        ));
    };
    // DonWeb(mau=luu['mau'], du_lieu=luu.get('du_lieu') or {}): ValueError (pydantic) → 422 khong_co_form
    let du = luu.lay("du_lieu").filter(|v| dung_py(v)).cloned();
    let than = crate::tuyen::ban_do::json::J::Tu(vec![
        ("mau".into(), luu.lay("mau").cloned().unwrap_or(crate::tuyen::ban_do::json::J::Rong)),
        ("du_lieu".into(), du.unwrap_or(crate::tuyen::ban_do::json::J::Tu(Vec::new()))),
    ]);
    let mut t = Than::tu_chu(&tra_v::in_ra(&than.v())?).ok_or(Loi::Nhuong("form.than đọc không được"))?;
    let dw = doc_don_web(&mut t)?;
    match t.xong() {
        Ok(()) => {}
        Err(Loi::Api { .. }) => return Err(khong_form("Nội dung form đã lưu của đơn này không đọc được — xem PDF đơn.")),
        Err(e) => return Err(e),
    }
    let ngay = match form.lay("ngay_don") {
        None | Some(crate::tuyen::ban_do::json::J::Rong) => None,
        Some(v) => match v.chu() {
            Some("") => None,
            Some(s) if crate::json_py::ngay_thuong(s).is_some() => doc_ngay_iso(s).ok().flatten(),
            _ => return Err(Loi::Nhuong("ngày đơn viết khác YYYY-MM-DD (date.fromisoformat của Python)")),
        },
    };
    let ngay = match ngay {
        Some(n) => n,
        None => doc_ngay_iso(&r.try_get::<String, _>("ngay_luu")?)
            .ok()
            .flatten()
            .ok_or(Loi::Nhuong("ngày lưu lạ"))?,
    };
    let mut anh: Vec<(&str, Vec<u8>)> = Vec::new();
    for (loai, _) in ANH_DA_LUU {
        if let Some(b) = anh_kho(g, r.try_get::<Option<String>, _>(loai)?.as_deref())? {
            anh.push((loai, b));
        }
    }
    let (kinh_gui, dia_danh, hom_nay) = noi(g, db).await?;
    let (b, ten) = tokio::task::block_in_place(|| -> Kq<(Vec<u8>, String)> {
        let khong_chac = |_| Loi::Nhuong("crate don nhường hay báo lỗi (Python 422 mau_loi)");
        let (mau, mut d) = chuan_bi(&dw.mau, &tu_json(&dw.du_lieu)?, hom_nay)
            .map_err(|_| Loi::Nhuong("chuan_bi nhường"))?
            .map_err(|e| sai_o(&e))?;
        d.dat("kinh_gui", kinh_gui);
        d.dat("dia_danh", dia_danh);
        d.dat("ngay", V::Ngay(ngay));
        let md = don::MacDinh {
            kinh_gui: String::new(),
            dia_danh: String::new(),
            hom_nay,
        };
        let mau_b = std::fs::read(duong_mau(&mau)?).map_err(|_| Loi::Nhuong("thiếu mẫu Word (Python 422 mau_loi)"))?;
        if !mau_nhu_python_docx(&mau_b) {
            return Err(Loi::Nhuong("mẫu Word không ở dạng python-docx lưu: gói ra khác byte bản Python"));
        }
        let ten_mau = MAU_WORD.iter().find(|x| x.0 == mau).map_or("", |x| x.1);
        let lay = |k: &str| anh.iter().find(|x| x.0 == k).map(|x| x.1.as_slice());
        let the: Vec<&[u8]> = ["truoc", "sau"].into_iter().filter_map(lay).collect();
        let tl = don::tao_don(&mau_b, ten_mau, &mau, &d, &md, lay("chu_ky"), &the).map_err(khong_chac)?;
        Ok((
            tl.ghi().map_err(|_| Loi::Nhuong("không ghi được .docx"))?,
            don::chu::ten_file(&mau, &d).map_err(khong_chac)?,
        ))
    })?;
    if r.try_get::<Option<i64>, _>("nguoi_dung_id")? != Some(g.ai.nguoi_id) {
        // đơn của người khác: ai tải, lúc nào (27/11/2026)
        let sau = tra_v::in_ra(&V::Tu({
            let mut s = Tu::default();
            s.dat("ma", r.try_get::<String, _>("ma")?);
            s.dat("tep", "Word");
            s
        }))?;
        g.nhat_ky_v("tai_ve", "don_dkdd", Some(don_id.to_string()), None, Some(sau), Some(db))
            .await?;
    }
    Ok(tai(b, MIME_DOCX, &ten, "Don_dang_ky.docx"))
}

/// POST /api/v1/dia-ban/{id}/nhap-don/thua {thua: [{to, thua}]} → {co_buoc1, loi, thua: [...]}
pub async fn thua(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let mut t = g.than()?;
    let co = t.ds_con("thua");
    let ds = t.mac_dinh("thua", co, Vec::new());
    if ds.len() > 300 {
        t.sai("thua");
    }
    let mut cac: Vec<(String, String)> = Vec::with_capacity(ds.len());
    for mut x in ds {
        let co = x.chu("to", &CHU);
        let to = x.mac_dinh("to", co, String::new());
        let co = x.chu("thua", &CHU);
        let so = x.mac_dinh("thua", co, String::new());
        t.nhan_con(x);
        cac.push((to, so));
    }
    t.xong()?;
    let db = g.id()?;
    g.dia_ban(db, false).await?;
    let dl = du_lieu_doc(&mut *g.kn, db, "").await?;
    let than = tokio::task::block_in_place(|| -> Kq<String> {
        let co_buoc1 = !dl.dot.is_empty();
        let mut ma = Vec::new();
        if co_buoc1 {
            for (to, so) in &cac {
                ma.push(ma_to_thua(&V::Chu(sach(to)), &V::Chu(sach(so))).map_err(|_| Loi::Nhuong("mã tờ-thửa lạ"))?);
            }
        }
        let gd1 = dl.gd1.con(ma.iter().map(String::as_str));
        let ds: Vec<V> = cac
            .into_iter()
            .map(|(to, so)| {
                let mut r = Tu::default();
                r.dat("to", to);
                r.dat("thua", so);
                V::Tu(r)
            })
            .collect();
        let kq = ket_qua_thua(&gd1, co_buoc1, &ds).map_err(|_| Loi::Nhuong("ket_qua_thua nhường"))?;
        let mut ra = Tu::default();
        ra.dat("co_buoc1", co_buoc1);
        ra.dat("loi", "");
        ra.dat("thua", V::Ds(kq));
        tra_v::in_ra(&V::Tu(ra))
    })?;
    Ok(json_khong_luu(than))
}

#[cfg(test)]
mod test {
    use std::io::Write as _;

    use super::*;

    fn goi(cac: &[(&str, &str)]) -> Vec<u8> {
        let mut w = zip::ZipWriter::new(std::io::Cursor::new(Vec::new()));
        for (ten, nd) in cac {
            w.start_file(*ten, zip::write::SimpleFileOptions::default()).unwrap();
            w.write_all(nd.as_bytes()).unwrap();
        }
        w.finish().unwrap().into_inner()
    }

    #[test]
    fn mau_python_docx_moi_nhan() {
        let lx = "<?xml version='1.0' encoding='UTF-8' standalone='yes'?>\n<a/>";
        let word = "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\r\n<a/>";
        // phần python-docx chép nguyên (theme, fontTable) viết kiểu nào cũng được
        assert!(mau_nhu_python_docx(&goi(&[
            ("word/document.xml", lx),
            ("_rels/.rels", lx),
            ("word/theme/theme1.xml", word),
            ("word/fontTable.xml", word)
        ])));
        for ten in [
            "word/document.xml",
            "word/styles.xml",
            "_rels/.rels",
            "[Content_Types].xml",
            "docProps/core.xml",
            "word/footer1.xml",
        ] {
            assert!(!mau_nhu_python_docx(&goi(&[("word/theme/theme1.xml", lx), (ten, word)])), "{ten}");
        }
        assert!(!mau_nhu_python_docx(b"khong phai zip"));
        // ba mẫu của gói mã
        for (_, ten) in MAU_WORD {
            let duong = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("../../../data/templates/word")
                .join(ten);
            assert!(mau_nhu_python_docx(&std::fs::read(&duong).unwrap()), "{ten}");
        }
    }
}
