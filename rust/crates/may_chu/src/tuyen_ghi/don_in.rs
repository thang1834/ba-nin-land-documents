//! GET /api/v1/dia-ban/{id}/don/in?ngay=&nguoi= (routers/don_dkdd.in_ca_ngay — nút In cả ngày của cột Theo ngày): mọi đơn đã lưu trong ngày
//! của địa bàn (mới trước; của mọi người hay của người `nguoi`, 0 = sổ đơn máy quản trị đẩy lên), "<Mã> - GCN.pdf" rồi "<Mã> - GT.pdf" khi
//! có, ghép thành một PDF in hai mặt như `core/don_dang_ky.ghep_in_hai_mat` — tệp lẻ trang thì thêm một trang trắng cùng khổ trang cuối, tệp
//! sau luôn bắt đầu ở mặt trước một tờ mới. Header X-BaNin-Thieu = số đơn chưa có PDF đơn; nhật ký `tai_ve`. GET ở bảng tuyến ghi vì ghi
//! nhật ký.
//!
//! Ghép bằng lopdf (bản Python dùng pypdf) — byte khác nhau nên hai bản so theo cấu trúc: số trang, cỡ trang, chữ, số ảnh. Nhường Python:
//! `ngay` / `nguoi` viết khác dạng thường (pydantic còn nhận dạng khác), kho tệp chưa đặt, tệp của đơn không còn trên đĩa (bản Python
//! đếm vào thiếu hay tải lại), PDF lopdf không đọc / ghép được.

use std::collections::BTreeMap;

use lopdf::{Dictionary, Document, Object, ObjectId};
use sqlx::Row;

use super::{Ghi, Than, TraLoi, tra_tep};
use crate::loi_api::{Kq, Loi, khong_co};

/// Tham số truy vấn (giá trị cuối khi lặp như FastAPI).
fn truy_van(g: &Ghi<'_>, ten: &str) -> Option<String> {
    form_urlencoded::parse(g.dau.uri.query().unwrap_or_default().as_bytes())
        .filter(|(k, _)| k == ten)
        .last()
        .map(|(_, v)| v.into_owned())
}

/// Thuộc tính trang thừa kế từ nút cha (PDF 32000 mục 7.7.3.4) — chép vào trang trước khi đổi cha.
const THUA_KE: [&[u8]; 4] = [b"MediaBox", b"CropBox", b"Resources", b"Rotate"];

/// Cỡ [x0 y0 x1 y1] của MediaBox một trang (đã chép thừa kế).
fn hop(doc: &Document, trang: &Dictionary) -> Option<[f32; 4]> {
    let mb = trang.get(b"MediaBox").ok()?;
    let mb = match mb {
        Object::Reference(r) => doc.get_object(*r).ok()?,
        o => o,
    };
    let ds = mb.as_array().ok()?;
    // lopdf 0.48: as_float trả f64; MediaBox vẫn giữ f32 như cũ
    let so = |o: &Object| o.as_float().ok().map(|x| x as f32).or_else(|| o.as_i64().ok().map(|x| x as f32));
    Some([so(ds.first()?)?, so(ds.get(1)?)?, so(ds.get(2)?)?, so(ds.get(3)?)?])
}

/// `ghep_in_hai_mat(cac_file)`: các PDF nối theo thứ tự; tệp lẻ trang thêm một trang trắng (MediaBox [0 0 rộng cao] của trang cuối, tài
/// nguyên rỗng) như `PdfWriter.add_blank_page`.
fn ghep_in_hai_mat(cac: &[Vec<u8>]) -> Kq<Vec<u8>> {
    let hong = |_| Loi::Nhuong("lopdf không đọc / ghép được PDF của đơn");
    let mut so_id = 1;
    let mut cac_trang: Vec<ObjectId> = Vec::new();
    let mut doi_tuong: BTreeMap<ObjectId, Object> = BTreeMap::new();
    for b in cac {
        let mut d = Document::load_mem(b).map_err(hong)?;
        if d.is_encrypted() {
            return Err(Loi::Nhuong("PDF của đơn có mật khẩu"));
        }
        d.renumber_objects_with(so_id);
        so_id = d.max_id + 1;
        let trang: Vec<ObjectId> = d.get_pages().into_values().collect();
        // lopdf đọc khoan dung hơn pypdf (PDF hỏng nhẹ: get_pages ít trang hơn mà không lỗi) — số trang phải khớp /Count của cây trang gốc
        let dem = d
            .catalog()
            .and_then(|c| c.get(b"Pages"))
            .and_then(Object::as_reference)
            .and_then(|p| d.get_dictionary(p))
            .and_then(|p| p.get(b"Count"))
            .and_then(Object::as_i64)
            .map_err(hong)?;
        if usize::try_from(dem).ok() != Some(trang.len()) {
            return Err(Loi::Nhuong("số trang lopdf đọc được khác /Count của PDF"));
        }
        let mut cuoi = None;
        for &id in &trang {
            // chép thuộc tính thừa kế từ các nút cha vào trang
            let mut them: Vec<(Vec<u8>, Object)> = Vec::new();
            let mut cha = d
                .get_dictionary(id)
                .map_err(hong)?
                .get(b"Parent")
                .and_then(Object::as_reference)
                .ok();
            let mut buoc = 0;
            while let Some(c) = cha {
                buoc += 1;
                if buoc > 64 {
                    return Err(Loi::Nhuong("cây trang PDF quá sâu"));
                }
                let nut = d.get_dictionary(c).map_err(hong)?;
                for k in THUA_KE {
                    if !them.iter().any(|(x, _)| x == k)
                        && let Ok(v) = nut.get(k)
                    {
                        them.push((k.to_vec(), v.clone()));
                    }
                }
                cha = nut.get(b"Parent").and_then(Object::as_reference).ok();
            }
            let tr = d.get_dictionary_mut(id).map_err(hong)?;
            for (k, v) in them {
                if !tr.has(&k) {
                    tr.set(k, v);
                }
            }
            cuoi = Some(id);
        }
        let hop_cuoi = match cuoi {
            Some(id) => hop(&d, d.get_dictionary(id).map_err(hong)?),
            None => return Err(Loi::Nhuong("PDF của đơn không có trang")),
        };
        // bỏ nút Pages / Catalog cũ: cây trang dựng lại một tầng
        for (id, o) in std::mem::take(&mut d.objects) {
            let kieu = o.as_dict().ok().and_then(|x| x.get(b"Type").ok()).and_then(|t| t.as_name().ok());
            if !matches!(kieu, Some(b"Pages" | b"Catalog")) {
                doi_tuong.insert(id, o);
            }
        }
        cac_trang.extend(&trang);
        if trang.len() % 2 == 1 {
            let [x0, y0, x1, y1] = hop_cuoi.ok_or(Loi::Nhuong("trang cuối không đọc được MediaBox"))?;
            let mut trang_trang = Dictionary::new();
            trang_trang.set("Type", Object::Name(b"Page".to_vec()));
            trang_trang.set("Resources", Object::Dictionary(Dictionary::new()));
            let (rong, cao) = (x1 - x0, y1 - y0);
            trang_trang.set("MediaBox", vec![0.into(), 0.into(), Object::Real(f64::from(rong)), Object::Real(f64::from(cao))]);
            let id = (so_id, 0);
            so_id += 1;
            doi_tuong.insert(id, Object::Dictionary(trang_trang));
            cac_trang.push(id);
        }
    }
    let mut ra = Document::with_version("1.5");
    ra.objects = doi_tuong;
    ra.max_id = so_id;
    let pages_id = ra.new_object_id();
    for &id in &cac_trang {
        if let Ok(tr) = ra.get_dictionary_mut(id) {
            tr.set("Parent", Object::Reference(pages_id));
        }
    }
    let mut pages = Dictionary::new();
    pages.set("Type", Object::Name(b"Pages".to_vec()));
    pages.set("Kids", cac_trang.iter().map(|&id| Object::Reference(id)).collect::<Vec<_>>());
    pages.set("Count", cac_trang.len() as i64);
    ra.objects.insert(pages_id, Object::Dictionary(pages));
    let mut catalog = Dictionary::new();
    catalog.set("Type", Object::Name(b"Catalog".to_vec()));
    catalog.set("Pages", Object::Reference(pages_id));
    let catalog_id = ra.add_object(catalog);
    ra.trailer.set("Root", Object::Reference(catalog_id));
    ra.prune_objects();
    ra.compress();
    let mut b = Vec::new();
    ra.save_to(&mut b).map_err(|_| Loi::Nhuong("lopdf không ghi được PDF ghép"))?;
    Ok(b)
}

/// GET /api/v1/dia-ban/{id}/don/in?ngay=YYYY-MM-DD&nguoi=
pub async fn in_ca_ngay(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    // ngay: date (bắt buộc), nguoi: int | None — chỉ dạng thường; pydantic còn nhận số giây, "+5"… → nhường
    let ngay = truy_van(g, "ngay")
        .filter(|s| crate::json_py::ngay_thuong(s).is_some())
        .ok_or(Loi::Nhuong("ngày viết khác YYYY-MM-DD hay thiếu"))?;
    let nguoi = match truy_van(g, "nguoi") {
        None => None,
        Some(s) => {
            let so = s.strip_prefix('-').unwrap_or(&s);
            if so.is_empty() || so.len() > 18 || !so.bytes().all(|b| b.is_ascii_digit()) {
                return Err(Loi::Nhuong("nguoi viết khác số nguyên thường"));
            }
            Some(s.parse::<i64>().map_err(|_| Loi::Nhuong("nguoi lạ"))?)
        }
    };
    Than::rong().xong()?;
    g.dia_ban(db, false).await?;
    let kho = g
        .app
        .cau_hinh
        .kho_tep
        .clone()
        .ok_or(Loi::Nhuong("chưa đặt kho tệp: bản Python trả 503"))?;
    if kho.is_relative() {
        return Err(Loi::Nhuong("kho tệp là đường dẫn tương đối"));
    }
    // loc_nguoi: nguoi = 0 → đơn sổ đơn máy quản trị đẩy lên (thoát `_` của tiền tố như startswith(autoescape=True), #1031)
    let hang = sqlx::query(
        "SELECT (SELECT sha256 FROM tep WHERE id = d.tep_don_id) AS don, (SELECT sha256 FROM tep WHERE id = d.tep_cccd_id) AS cccd,
                d.tep_don_id IS NOT NULL AS co_don, d.tep_cccd_id IS NOT NULL AS co_cccd
           FROM don_dkdd d
          WHERE d.dia_ban_id = $1 AND d.ngay_luu = $2::date AND d.trang_thai <> 'huy'
            AND ($3::bigint IS NULL OR CASE WHEN $3 = 0 THEN d.nguoi_dung_id IS NULL AND d.ma_khach LIKE 'may\\_quan\\_tri:' || '%' ESCAPE '\\'
                                            ELSE d.nguoi_dung_id = $3 END)
          ORDER BY d.id DESC",
    )
    .bind(db)
    .bind(&ngay)
    .bind(nguoi)
    .fetch_all(&mut *g.kn)
    .await?;
    let (mut tep, mut thieu) = (Vec::new(), 0);
    for r in &hang {
        if !r.try_get::<bool, _>("co_don")? {
            thieu += 1;
            continue;
        }
        for (cot, co) in [("don", "co_don"), ("cccd", "co_cccd")] {
            if r.try_get::<bool, _>(co)? {
                let sha: String = r
                    .try_get::<Option<String>, _>(cot)?
                    .ok_or(Loi::Nhuong("tệp của đơn không có bản ghi"))?;
                let mut f = crate::tep::kho::mo(&kho, &sha)?;
                let mut b = Vec::new();
                std::io::Read::read_to_end(&mut f, &mut b).map_err(|_| Loi::Nhuong("tệp của đơn đọc không được"))?;
                tep.push(b);
            }
        }
    }
    if tep.is_empty() {
        return Err(khong_co("Ngày này chưa có đơn nào có file PDF để in."));
    }
    // ghép trước khi ghi nhật ký: PDF lopdf không đọc được → nhường, chưa ghi gì
    let pdf = tokio::task::block_in_place(|| ghep_in_hai_mat(&tep))?;
    let sau = serde_json::json!({ "in_ca_ngay": ngay, "so_tep": tep.len(), "nguoi": nguoi }).to_string();
    g.nhat_ky_v("tai_ve", "don_dkdd", None, None, Some(sau), Some(db)).await?;
    Ok(tra_tep(
        vec![
            ("content-type", "application/pdf".to_string()),
            ("x-banin-thieu", thieu.to_string()),
            ("x-content-type-options", "nosniff".to_string()),
            ("content-security-policy", "sandbox".to_string()),
            ("cache-control", "private, no-store".to_string()),
            ("content-disposition", crate::tep::dau_ten_file(&format!("don_{ngay}.pdf"), "inline")),
        ],
        pdf,
    ))
}
