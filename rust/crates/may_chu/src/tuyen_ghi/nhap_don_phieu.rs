//! POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua (routers/nhap_don_phieu.phieu): phiếu kê thửa trắng để in → {html, ten_file};
//! …/phieu-ke-thua/pdf: cùng HTML in bằng Chromium (`pdf_in.rs`). Tài liệu
//! dựng như `core/phieu_ke_thua.tao_phieu` (python-docx từ mẫu trắng `Document()`: A4 lề 15 mm, Normal Times New Roman 14, tiêu đề, họ
//! tên, lời dặn, mỗi trang một bảng 5 cột có STT in sẵn) bằng crate `docx`, HTML bằng `don::html_don` — cùng HTML từng byte; chữ và kích
//! thước lấy từ mã Python (`bang_py.rs`).
//!
//! …/phieu-ke-thua/word: cùng tài liệu ghi ra .docx — từ mẫu trắng chép nguyên, nên chỉ trùng bản Python sau chuẩn hóa XML C14N (như Word
//! của Thông báo); hai bản so theo cách đó. Ở lại Python: đọc phiếu đã ghi (`…/doc` — RapidOCR / model OCR). Nhường: so_trang pydantic tự đổi kiểu hay
//! ngoài 1–10.

use docx::bang::{bang, o};
use docx::chu::{Kieu, nua_diem, run};
use docx::xml::The;
use docx::{mm, pt, twip};
use loi::gia::{Tu, V};
use loi::py::noi_tu;

use super::nhap::chu;
use super::nhap_don_giay::json_khong_luu;
use super::tra_v;
use super::{Ghi, TraLoi};
use crate::bang_py::{
    PHIEU_CAO_DONG_MM, PHIEU_CHO_TEN, PHIEU_CO_CHU, PHIEU_COT, PHIEU_LOI_DAN, PHIEU_RONG_MM, PHIEU_SO_DONG_TRANG_DAU,
    PHIEU_SO_DONG_TRANG_SAU, PHIEU_SO_TRANG_MAC_DINH, PHIEU_SO_TRANG_TOI_DA, PHIEU_TIEU_DE,
};
use crate::loi_api::{Kq, Loi};

const PHONG: &str = "Times New Roman";

fn nhuong<E>(_: E) -> Loi {
    Loi::Nhuong("crate docx / don không dựng được phiếu")
}

#[allow(clippy::cast_precision_loss)]
fn f(x: i64) -> f64 {
    x as f64
}

/// `_doan(cho, chu, dam, nghieng, co, canh, truoc, sau, sang_trang)`: một đoạn một run (chữ trống → một dấu cách).
#[allow(clippy::too_many_arguments)] // cùng tham số với _doan của bản Python
fn doan(s: &str, dam: bool, nghieng: bool, co: i64, giua: bool, truoc: i64, sau: i64, sang_trang: bool) -> Kq<The> {
    let mut pr = The::moi("w:pPr");
    if sang_trang {
        pr.them(The::moi("w:pageBreakBefore"));
    }
    let tw = |x: i64| twip(pt(f(x))).to_string();
    pr.them(The::voi(
        "w:spacing",
        &[
            ("w:before", &tw(truoc)),
            ("w:after", &tw(sau)),
            ("w:line", "240"),
            ("w:lineRule", "auto"),
        ],
    ));
    if giua {
        pr.them(The::voi("w:jc", &[("w:val", "center")]));
    }
    let k = Kieu {
        dam,
        nghieng,
        co: Some(f(co)),
        mau: None,
    };
    let r = run(if s.is_empty() { " " } else { s }, k).map_err(nhuong)?;
    Ok(The::gom("w:p", vec![pr, r]))
}

/// `_o`: ô của bảng — một đoạn căn giữa, khoảng trên / dưới `dem` pt, căn giữa theo chiều dọc.
fn o_bang(rong: i64, s: &str, dam: bool, co: i64, dem: i64) -> Kq<The> {
    Ok(o(
        rong,
        vec![The::voi("w:vAlign", &[("w:val", "center")])],
        vec![doan(s, dam, false, co, true, dem, dem, false)?],
    ))
}

/// `_bang(doc, tu, den)`: tiêu đề cột + các dòng STT tu..den.
fn bang_trang(luoi: Option<&str>, tu: i64, den: i64) -> Kq<The> {
    let rong: Vec<i64> = PHIEU_RONG_MM.iter().map(|w| twip(mm(f(*w)))).collect();
    let mut t = bang(luoi, true, &rong);
    let mut hang = vec![];
    for (w, c) in rong.iter().zip(PHIEU_COT) {
        hang.push(o_bang(*w, c, true, 12, 4)?);
    }
    t.them(The::gom("w:tr", hang));
    let cao = twip(mm(f(PHIEU_CAO_DONG_MM))).to_string();
    for i in tu..=den {
        let tr_pr = The::gom(
            "w:trPr",
            vec![
                The::voi("w:trHeight", &[("w:val", &cao), ("w:hRule", "atLeast")]),
                The::moi("w:cantSplit"),
            ],
        );
        let mut hang = vec![tr_pr];
        for (j, w) in rong.iter().enumerate() {
            let (s, co) = if j == 0 {
                (i.to_string(), 12)
            } else {
                (String::new(), PHIEU_CO_CHU)
            };
            hang.push(o_bang(*w, &s, false, co, 8)?);
        }
        t.them(The::gom("w:tr", hang));
    }
    Ok(t)
}

/// `tao_phieu(ho_ten, so_trang)` → (tài liệu đã dựng). Mẫu trắng của python-docx, A4 lề 15 mm, Normal Times New Roman cỡ PHIEU_CO_CHU.
fn tao_phieu(ten: &str, so_trang: i64) -> Kq<don::TaiLieu> {
    let mut tl = don::TaiLieu::doc(don::MAU_TRANG).map_err(nhuong)?;
    let hong = || Loi::Nhuong("mẫu trắng hỏng");
    let s = tl.than_mut().map_err(nhuong)?.con_dau_mut("w:sectPr").ok_or_else(hong)?;
    let tw = |x: f64| twip(mm(x)).to_string();
    if let Some(p) = s.con_dau_mut("w:pgSz") {
        p.dat("w:w", &tw(210.0));
        p.dat("w:h", &tw(297.0));
    }
    if let Some(p) = s.con_dau_mut("w:pgMar") {
        for k in ["w:top", "w:bottom", "w:left", "w:right"] {
            p.dat(k, &tw(15.0));
        }
    }
    let phan = tl.ten_phan_kieu().map_err(nhuong)?;
    let mut st = tl.goi.xml(&phan).map_err(nhuong)?;
    let n = st
        .cac_mut()
        .find(|t| t.ten == "w:style" && t.lay("w:styleId") == Some("Normal"))
        .ok_or_else(hong)?;
    if n.con_dau("w:rPr").is_some() {
        return Err(Loi::Nhuong("kiểu Normal của mẫu trắng đã có rPr"));
    }
    n.them(The::gom(
        "w:rPr",
        vec![
            The::voi("w:rFonts", &[("w:ascii", PHONG), ("w:hAnsi", PHONG), ("w:eastAsia", PHONG)]),
            The::voi("w:sz", &[("w:val", &nua_diem(f(PHIEU_CO_CHU)))]),
        ],
    ));
    tl.goi.dat_xml(&phan, &st);
    let luoi = tl.ma_kieu_bang("Table Grid").map_err(nhuong)?;
    // dấu cách không ngắt sau "tên:" như f-chuỗi của tao_phieu
    let cho_ten = format!("Họ và tên:\u{a0}{}", if ten.is_empty() { PHIEU_CHO_TEN } else { ten });
    tl.them(doan(PHIEU_TIEU_DE, true, false, 18, true, 0, 10, false)?).map_err(nhuong)?;
    tl.them(doan(&cho_ten, !ten.is_empty(), false, PHIEU_CO_CHU, false, 0, 6, false)?)
        .map_err(nhuong)?;
    tl.them(doan(PHIEU_LOI_DAN, false, true, 11, false, 0, 8, false)?).map_err(nhuong)?;
    tl.them(bang_trang(luoi.as_deref(), 1, PHIEU_SO_DONG_TRANG_DAU)?).map_err(nhuong)?;
    let mut tu = PHIEU_SO_DONG_TRANG_DAU + 1;
    for trang in 2..=so_trang {
        let mut tieu_de = format!("{PHIEU_TIEU_DE} (tiếp theo — trang {trang}/{so_trang})");
        if !ten.is_empty() {
            tieu_de.push_str(&format!(" — {ten}"));
        }
        tl.them(doan(&tieu_de, true, false, 12, true, 0, 8, true)?).map_err(nhuong)?;
        tl.them(bang_trang(luoi.as_deref(), tu, tu + PHIEU_SO_DONG_TRANG_SAU - 1)?)
            .map_err(nhuong)?;
        tu += PHIEU_SO_DONG_TRANG_SAU;
    }
    Ok(tl)
}

/// `ten_file(ho_ten)`: Phieu_ke_thua[_<họ tên>].docx (bỏ \ / : * ? " < > |, tối đa 60 ký tự).
fn ten_file(ho_ten: &str) -> String {
    let ten: String = noi_tu(ho_ten)
        .replace(' ', "_")
        .chars()
        .filter(|c| !"\\/:*?\"<>|".contains(*c))
        .take(60)
        .collect();
    if ten.is_empty() {
        "Phieu_ke_thua.docx".to_string()
    } else {
        format!("Phieu_ke_thua_{ten}.docx")
    }
}

/// POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/pdf → PDF A4 in bằng Chromium như PDF đơn. Tiêu đề trang HTML là tên file .pdf (bản Python
/// bỏ đuôi .docx khỏi tên .pdf — không bỏ gì).
pub async fn pdf(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (ho_ten, so_trang) = doc_than(g)?;
    let db = g.id()?;
    g.dia_ban(db, false).await?;
    let ten = noi_tu(&ho_ten).to_uppercase();
    let (html, ten_pdf) = tokio::task::block_in_place(|| -> Kq<(String, String)> {
        let tl = tao_phieu(&ten, so_trang)?;
        let ten_f = ten_file(&ho_ten);
        let ten_pdf = format!("{}.pdf", ten_f.strip_suffix(".docx").unwrap_or(&ten_f));
        Ok((don::html_don(&tl, &ten_pdf, false, Some(PHONG)).map_err(nhuong)?, ten_pdf))
    })?;
    // in sau commit (ngoài hạn 15 giây)
    Ok(super::tra_sau(Box::pin(async move {
        let b = super::pdf_in::pdf_tu_html(&html).await.map_err(super::pdf_in::nhuong_sau)?;
        let tl = super::nhap_don_giay::tai(b, "application/pdf", &ten_pdf, "Phieu_ke_thua.pdf");
        Ok((tl.status, tl.than))
    })))
}

/// POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/word → .docx của phiếu. Crate `docx` dựng từ mẫu trắng như python-docx
/// (`Document()`): từng phần XML trùng bản Python sau chuẩn hóa C14N; byte nén của gói zip khác.
pub async fn word(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (ho_ten, so_trang) = doc_than(g)?;
    let db = g.id()?;
    g.dia_ban(db, false).await?;
    let ten = noi_tu(&ho_ten).to_uppercase();
    let (b, ten_f) = tokio::task::block_in_place(|| -> Kq<(Vec<u8>, String)> {
        let tl = tao_phieu(&ten, so_trang)?;
        Ok((tl.ghi().map_err(nhuong)?, ten_file(&ho_ten)))
    })?;
    Ok(super::nhap_don_giay::tai(b, MIME_DOCX, &ten_f, "Phieu_ke_thua.docx"))
}

/// DD.MIME_DOCX
const MIME_DOCX: &str = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

/// Thân `Phieu` {ho_ten, so_trang}.
fn doc_than(g: &Ghi<'_>) -> Kq<(String, i64)> {
    let mut t = g.than()?;
    let co = t.chu("ho_ten", &chu(0, 200));
    let ho_ten = t.mac_dinh("ho_ten", co, String::new());
    let co = t.so("so_trang", 1, PHIEU_SO_TRANG_TOI_DA);
    let so_trang = super::Than::hay_rong(co).flatten().unwrap_or(PHIEU_SO_TRANG_MAC_DINH);
    t.xong()?;
    Ok((ho_ten, so_trang))
}

pub async fn phieu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let (ho_ten, so_trang) = doc_than(g)?;
    let db = g.id()?;
    g.dia_ban(db, false).await?;
    let ten = noi_tu(&ho_ten).to_uppercase();
    let than = tokio::task::block_in_place(|| -> Kq<String> {
        let tl = tao_phieu(&ten, so_trang)?;
        let ten_f = ten_file(&ho_ten);
        let html = don::html_don(&tl, ten_f.strip_suffix(".docx").unwrap_or(&ten_f), false, Some(PHONG)).map_err(nhuong)?;
        let mut ra = Tu::default();
        ra.dat("html", html);
        ra.dat("ten_file", ten_f);
        tra_v::in_ra(&V::Tu(ra))
    })?;
    Ok(json_khong_luu(than))
}
