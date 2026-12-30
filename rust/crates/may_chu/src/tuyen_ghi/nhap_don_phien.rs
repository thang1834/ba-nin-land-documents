//! GET /api/v1/dia-ban/{id}/nhap-don/phien?id= (routers/nhap_don.hoi_phien): trạng thái phiên đơn của trang Nhập đơn trên bản web — trang
//! hỏi lại mỗi vài giây khi điện thoại gửi ảnh CCCD / chữ ký vào đơn đang mở. Phiên = thư mục `<kho tệp>/../don_web/_don/<id 16 hex>/` của
//! KhoDon (scripts/may_chu/don.py): `phien.json` giữ ảnh đã xử lý (cắt thẻ, chuẩn hóa chữ ký) và kết quả đọc thẻ.
//!
//! Bản Rust chỉ làm lượt hỏi KHÔNG phải xử lý gì (`_process_images` không đổi gì: mọi ảnh gốc của đơn đã có bản xử lý cùng sha256 hay đã ghi lỗi, ảnh
//! đã gỡ cũng đã gỡ khỏi phiên) — đọc `phien.json` rồi trả `gon` + `trang_thai_phien` như bản Python. Nhường Python: phiên chưa có
//! `phien.json` (KhoDon.dam_bao tạo), có ảnh gốc chưa xử lý (cắt thẻ / chuẩn hóa chữ ký / đọc QR bằng OpenCV — không làm trùng được), ảnh đã
//! gỡ khỏi đơn mà còn trong phiên (xóa tệp), `phien.json` hỏng hay dạng lạ, id đơn có chữ số ngoài ASCII.

use std::path::{Path, PathBuf};

use hyper::StatusCode;
use loi::gia::{Tu, V};
use sqlx::Row;

use super::tra_v;
use super::{Ghi, Than, TraLoi, tra_tep};
use crate::bang_py::{DON_GIU_GIO, DON_LOAI_ANH, DON_THU_MUC, DON_THU_MUC_WEB};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::tuyen::ban_do::json::{self as bj, J};

fn sai(truong: &str, cau: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

/// bool(v) của Python.
pub(super) fn dung(v: &J) -> bool {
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

/// `d.get(k)` của một dict; giá trị không phải dict (Python lỗi khi `.get`) → nhường.
pub(super) fn tu<'a>(v: Option<&'a J>, vi: &'static str) -> Kq<&'a [(Box<str>, J)]> {
    match v {
        None | Some(J::Rong) => Ok(&[]),
        Some(J::Tu(t)) => Ok(t),
        Some(_) => Err(Loi::Nhuong(vi)),
    }
}

pub(super) fn lay<'a>(t: &'a [(Box<str>, J)], k: &str) -> Option<&'a J> {
    t.iter().rev().find(|(x, _)| &**x == k).map(|(_, v)| v)
}

/// `_kho_don`: thư mục phiên của đơn; kho tệp chưa đặt → 503.
pub(super) fn thu_muc(g: &Ghi<'_>, id: i64) -> Kq<PathBuf> {
    let Some(kho) = g.app.cau_hinh.kho_tep.as_ref() else {
        return Err(api(
            StatusCode::SERVICE_UNAVAILABLE,
            "chua_cau_hinh",
            "Máy chủ chưa cấu hình kho tệp — báo quản trị viên.",
            None,
        ));
    };
    if kho.is_relative() {
        return Err(Loi::Nhuong("kho tệp là đường dẫn tương đối"));
    }
    let goc = kho.parent().ok_or(Loi::Nhuong("kho tệp không có thư mục cha"))?;
    Ok(goc.join(DON_THU_MUC_WEB).join(DON_THU_MUC).join(format!("{id:016x}")))
}

/// Tham số truy vấn chữ `ten` (FastAPI lấy giá trị cuối khi lặp); thiếu hay dài hơn `toi_da` → lỗi 422 của trường.
fn truy_van(g: &Ghi<'_>, ten: &'static str, toi_da: usize, than: &mut Than) -> Option<String> {
    let gt = form_urlencoded::parse(g.dau.uri.query().unwrap_or_default().as_bytes())
        .filter(|(k, _)| k == ten)
        .last()
        .map(|(_, v)| v.into_owned());
    match gt {
        Some(v) if v.chars().count() <= toi_da => Some(v),
        _ => {
            than.sai(ten);
            None
        }
    }
}

/// `_id_don(chuoi, truong)`: chỉ chữ số, ≤ 18 ký tự; chữ số Unicode (str.isdigit / int() của Python) → nhường.
pub(super) fn id_don(s: &str, truong: &str) -> Kq<i64> {
    let sai_id = || sai(truong, "Mã đơn điện thoại không hợp lệ — tải lại trang (F5).");
    if s.chars().any(|c| !c.is_ascii() && c.is_numeric()) {
        return Err(Loi::Nhuong("mã đơn có chữ số Unicode"));
    }
    if s.is_empty() || s.len() > 18 || !s.bytes().all(|b| b.is_ascii_digit()) {
        return Err(sai_id());
    }
    s.parse().map_err(|_| sai_id())
}

/// Dict đọc từ JSON (cặp khóa / giá trị theo thứ tự).
pub(super) type Dict = Vec<(Box<str>, J)>;

/// Phiên trên đĩa (`phien.json`): chưa có → None; hỏng / không phải dict / rỗng (Python lỗi hay `gon` trả {'id': None}) → nhường.
pub(super) fn doc_phien(tm: &Path) -> Kq<Option<Dict>> {
    let Ok(b) = std::fs::read(tm.join("phien.json")) else {
        return Ok(None);
    };
    match bj::doc(&b).map_err(|_| Loi::Nhuong("phien.json hỏng"))? {
        J::Tu(p) if !p.is_empty() => Ok(Some(p)),
        _ => Err(Loi::Nhuong("phien.json không phải dict hay rỗng")),
    }
}

/// `p['anh']` của phiên; thiếu / dạng lạ → nhường (Python KeyError / lỗi ở gon).
pub(super) fn anh_phien(p: &[(Box<str>, J)]) -> Kq<&[(Box<str>, J)]> {
    match lay(p, "anh") {
        Some(J::Tu(t)) => Ok(t),
        _ => Err(Loi::Nhuong("phien.json thiếu 'anh' hay 'anh' không phải dict")),
    }
}

/// `_process_images` không phải làm gì: mọi ảnh gốc của đơn đã có bản xử lý cùng sha256 (hay đã ghi lỗi), ảnh đã gỡ cũng đã gỡ khỏi phiên. Còn
/// lại → nhường (KhoDon của bản Python cắt thẻ / chuẩn hóa chữ ký / xóa ảnh rồi ghi ket_qua). `tru`: loại ảnh bỏ qua (POST nhap-don/anh
/// đang xử lý chính loại đó bằng Rust — nhap_don_anh.rs).
pub(super) fn khong_xu_ly(anh_goc: &J, ket_qua: &J, anh_p: &[(Box<str>, J)], tru: Option<&str>) -> Kq<()> {
    let goc = tu(Some(anh_goc), "don_mo.anh không phải dict")?;
    let kq_anh = tu(
        lay(tu(Some(ket_qua), "ket_qua không phải dict")?, "anh"),
        "ket_qua.anh không phải dict",
    )?;
    for &loai in DON_LOAI_ANH.iter().filter(|l| Some(**l) != tru) {
        // KhoDon.LOAI — thứ tự xét ảnh của _process_images
        let trong_phien = lay(anh_p, loai).is_some();
        let Some(gv) = lay(goc, loai).filter(|v| dung(v)) else {
            if trong_phien {
                return Err(Loi::Nhuong("ảnh đã gỡ khỏi đơn còn trong phiên (KhoDon.xoa_anh)"));
            }
            continue;
        };
        let sha = tu(Some(gv), "ảnh gốc không phải dict")?;
        let sha = lay(sha, "sha256").ok_or(Loi::Nhuong("ảnh gốc thiếu sha256 (Python KeyError)"))?;
        // kq = {k: v for k, v in ket_qua.anh if k in d.anh}; x = kq.get(loai) or {}
        let x = tu(lay(kq_anh, loai).filter(|v| dung(v)), "kết quả ảnh không phải dict")?;
        let cung_sha = lay(x, "sha256").is_some_and(|s| super::nhap::bang(s, sha).unwrap_or(false));
        if !(cung_sha && (trong_phien || lay(x, "loi").is_some_and(dung))) {
            return Err(Loi::Nhuong("ảnh gốc chưa xử lý: KhoDon của bản Python cắt thẻ / chuẩn hóa chữ ký"));
        }
    }
    Ok(())
}

/// = may_tho.PHUT_HOAT_DONG: máy thợ không hỏi việc quá chừng này phút coi như chưa chạy.
const PHUT_HOAT_DONG: i32 = 10;
/// Có máy thợ còn hiệu lực, hỏi việc trong PHUT_HOAT_DONG phút, báo nhận loại việc $2 (`thong_tin.loai` của PUT /tho/thong-tin) — cùng
/// câu với `may_tho.co_may_tho_nhan`. PR #975 (doc_phieu, chưa gộp lúc viết) có câu riêng cho `doc_phieu`: gộp hai chỗ khi gộp.
const SQL_CO_MAY_THO: &str = "SELECT EXISTS (SELECT 1 FROM thiet_bi WHERE loai = 'tho' AND thu_hoi_luc IS NULL
  AND dung_cuoi_luc >= clock_timestamp() - make_interval(mins => $1)
  AND jsonb_typeof(thong_tin->'loai') = 'array' AND thong_tin->'loai' ? $2)";

/// Có máy thợ đang chạy nhận việc `loai` không.
pub(super) async fn co_may_tho_nhan(g: &mut Ghi<'_>, loai: &str) -> Kq<bool> {
    Ok(sqlx::query_scalar(SQL_CO_MAY_THO)
        .bind(PHUT_HOAT_DONG)
        .bind(loai)
        .fetch_one(&mut *g.kn)
        .await?)
}

/// Cột JSONB đọc như json.loads (NULL → None).
pub(super) fn cot(r: &sqlx::postgres::PgRow, ten: &str) -> Kq<J> {
    match r.try_get::<Option<String>, _>(ten)? {
        None => Ok(J::Rong),
        Some(s) => bj::doc(s.as_bytes()),
    }
}

/// `_session_status(session, user, form, _process_images(...))` của đơn đang mở `id`: khóa hàng đơn (giữ tới commit — lượt ghi ảnh cùng đơn đi lần lượt), xét
/// `_process_images` không phải làm gì, rồi `gon` + `trang_thai_phien`. V có Rc: bên gọi không qua điểm chờ nào sau khi nhận.
pub(super) async fn trang_thai_v(g: &mut Ghi<'_>, db: i64, id: i64, tm: &Path) -> Kq<V> {
    let r = sqlx::query("SELECT anh::text AS anh, ket_qua::text AS ket_qua, phien_ban, nguoi_dung_id FROM don_mo WHERE id = $1 FOR UPDATE")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let (anh_goc, ket_qua) = (cot(&r, "anh")?, cot(&r, "ket_qua")?);
    let phien_ban: i32 = r.try_get("phien_ban")?;
    let nguoi: Option<i64> = r.try_get("nguoi_dung_id")?;
    // đơn mới nhất của NGƯỜI MỞ đơn (_tt) — đọc trước khi dựng giá trị V (không qua điểm chờ)
    let moi_nhat: Option<i64> = sqlx::query_scalar(
        "SELECT id FROM don_mo WHERE dia_ban_id = $1 AND nguoi_dung_id = $2 AND dong_luc IS NULL
          ORDER BY mo_luc DESC, id DESC LIMIT 1",
    )
    .bind(db)
    .bind(nguoi) // nguoi_dung_id NULL: = NULL không khớp dòng nào, như bản Python
    .fetch_optional(&mut *g.kn)
    .await?;
    // KhoDon.dam_bao + doc: phiên chưa có → bản Python tạo phien.json
    let p = doc_phien(tm)?.ok_or(Loi::Nhuong("phiên chưa có phien.json (KhoDon.dam_bao tạo)"))?;
    let anh_p = anh_phien(&p)?;
    khong_xu_ly(&anh_goc, &ket_qua, anh_p, None)?;
    // mặt thẻ chờ việc anh_don: trang cần biết có máy thợ nào sẽ đọc chữ in không (câu nhắc khác nhau) — chỉ hỏi khi có mặt đang chờ
    let co_cho = anh_p.iter().any(|(_, v)| matches!(v, J::Tu(a) if lay(a, "cho").is_some_and(dung)));
    let may_tho = if co_cho {
        Some(co_may_tho_nhan(g, super::nhap_don_anh::LOAI_VIEC).await?)
    } else {
        None
    };
    // gon(p) — id, rev thay bằng của đơn đang mở (_tt)
    let mut anh = Tu::default();
    if lay(&p, "id").is_none() {
        return Err(Loi::Nhuong("phien.json thiếu 'id' (gon của Python KeyError)"));
    }
    for (k, v) in anh_p {
        // v.get(...) của Python: mục ảnh không phải dict (kể cả null) → lỗi 500
        let J::Tu(v) = v else {
            return Err(Loi::Nhuong("ảnh trong phiên không phải dict"));
        };
        let mut a = Tu::default();
        a.dat("cat", lay(v, "cat").map_or(V::Dung(false), J::v));
        if let Some(cb) = lay(v, "canh_bao").filter(|x| dung(x)) {
            a.dat("canh_bao", cb.v());
        }
        // thẻ trình duyệt cắt sẵn chờ máy thợ làm rõ / đọc chữ in (việc anh_don — nhap_don_anh.rs)
        if lay(v, "cho").is_some_and(dung) {
            a.dat("cho", V::Dung(true));
        }
        anh.0.push((std::borrow::Cow::Owned(k.to_string()), V::Tu(a)));
    }
    let c = match lay(&p, "cccd") {
        Some(v) if dung(v) => tu(Some(v), "cccd của phiên không phải dict")?,
        _ => &[],
    };
    let mut cccd = Tu::default();
    let mut chu_hay_so = false;
    for k in ["so", "ho_ten", "ngay_sinh", "nguon"] {
        let v = lay(c, k).cloned().unwrap_or(J::Chu("".into()));
        if matches!(k, "so" | "ho_ten") && dung(&v) {
            chu_hay_so = true;
        }
        cccd.dat(k, v.v());
    }
    let co = |k: &str| anh_p.iter().any(|(x, _)| &**x == k);
    let mut ra = Tu::default();
    ra.dat("id", id.to_string());
    ra.dat("rev", V::So(i64::from(phien_ban)));
    ra.dat("anh", V::Tu(anh));
    ra.dat("cccd", V::Tu(cccd));
    ra.dat("dang_mo", V::Dung(moi_nhat == Some(id)));
    ra.dat("du", V::Dung(co("chu_ky") && co("truoc") && co("sau")));
    ra.dat("co_cccd", V::Dung(co("truoc") || co("sau")));
    ra.dat("chua_doc", V::Dung(co("truoc") && !chu_hay_so));
    if let Some(m) = may_tho {
        ra.dat("may_tho", V::Dung(m));
    }
    Ok(V::Tu(ra))
}

/// `_trang_thai`: JSON của `_tt`, không lưu đệm.
pub(super) async fn trang_thai(g: &mut Ghi<'_>, db: i64, id: i64, tm: &Path) -> Kq<TraLoi> {
    let v = trang_thai_v(g, db, id, tm).await?;
    let than = tra_v::in_ra(&v)?;
    Ok(tra_tep(
        vec![
            ("content-type", "application/json".to_string()),
            ("cache-control", "private, no-store".to_string()),
        ],
        than.into_bytes(),
    ))
}

/// GET /api/v1/dia-ban/{id}/nhap-don/phien?id= (`hoi_phien`).
pub async fn hoi(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut t = Than::rong();
    let chuoi = truy_van(g, "id", 40, &mut t);
    t.xong()?;
    let chuoi = chuoi.unwrap_or_default();
    g.dia_ban(db, true).await?;
    let id = id_don(&chuoi, "id")?;
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM don_mo WHERE id = $1 AND dia_ban_id = $2 AND dong_luc IS NULL")
        .bind(id)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co.is_none() {
        return Err(khong_co("Đơn điện thoại này đã đóng — tải lại trang (F5)."));
    }
    let tm = thu_muc(g, id)?;
    trang_thai(g, db, id, &tm).await
}

/// `KhoDon._hop_le`: tên thư mục phiên — 16 chữ số hex thường.
fn hop_le(ten: &str) -> bool {
    ten.len() == 16 && ten.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// `KhoDon.don_dep()`: xóa thư mục phiên cũ hơn DON_GIU_GIO giờ (theo giờ sửa), trừ đơn đang mở của `hien_tai.json` (bản web không đặt).
pub(super) fn don_dep(goc: &Path) {
    let Ok(ds) = std::fs::read_dir(goc) else { return };
    let hien_tai = std::fs::read(goc.join("hien_tai.json"))
        .ok()
        .and_then(|b| bj::doc(&b).ok())
        .and_then(|j| j.lay("id").and_then(J::chu).map(str::to_string))
        .filter(|id| hop_le(id) && goc.join(id).join("phien.json").is_file());
    let Some(han) = std::time::SystemTime::now().checked_sub(std::time::Duration::from_secs(DON_GIU_GIO * 3600)) else {
        return;
    };
    for d in ds.flatten() {
        let ten = d.file_name().to_string_lossy().to_string();
        if !d.path().is_dir() || !hop_le(&ten) || hien_tai.as_deref() == Some(ten.as_str()) {
            continue;
        }
        if d.metadata().and_then(|m| m.modified()).is_ok_and(|m| m < han) {
            let _ = std::fs::remove_dir_all(d.path());
        }
    }
}

/// `KhoDon.dam_bao(id)`: phiên chưa có phien.json thì tạo (ghi tạm rồi đổi tên — nguyên tử), giờ tạo theo giờ máy không múi như `_gio()`.
pub(super) fn dam_bao(tm: &Path, kid: &str) -> Kq<()> {
    if tm.join("phien.json").is_file() {
        return Ok(());
    }
    let hong = |_| Loi::Nhuong("không tạo được thư mục phiên");
    std::fs::create_dir_all(tm).map_err(hong)?;
    let luc = chrono::Local::now().format("%Y-%m-%dT%H:%M:%S");
    let noi_dung = format!("{{\n \"id\": \"{kid}\",\n \"tao_luc\": \"{luc}\",\n \"rev\": 0,\n \"anh\": {{}},\n \"cccd\": {{}}\n}}");
    let tam = tm.join(format!(".phien.json.{}.tam", std::process::id()));
    std::fs::write(&tam, noi_dung).map_err(hong)?;
    std::fs::rename(&tam, tm.join("phien.json")).map_err(hong)
}

/// POST /api/v1/dia-ban/{id}/nhap-don/phien {id?} (`mo_phien`): mở phiên đơn — id còn mở (địa bàn này) → lại là đơn đang mở mới nhất; không
/// thì đơn đang mở mới (don_mo.mo — chung `mo_don`), dọn phiên cũ hơn 24 giờ, tạo phien.json. Đơn mở lại còn ảnh phải xử lý → nhường TRƯỚC
/// lần ghi đầu.
pub async fn mo(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut t = g.than()?;
    let co = t.chu("id", &super::nhap::chu(0, 40));
    let chuoi = t.mac_dinh("id", co, String::new());
    t.xong()?;
    g.dia_ban(db, true).await?;
    let cu = if chuoi.is_empty() { None } else { Some(id_don(&chuoi, "id")?) };
    thu_muc(g, 0)?; // _kho_don: chưa đặt kho tệp → 503 (bản Python báo sau don_mo.mo — giao dịch cũng bỏ)
    if let Some(c) = cu {
        // đơn sẽ được mở lại: khóa như don_mo.mo (đóng đơn quá hạn trước, rồi FOR UPDATE hàng đơn — điện thoại gửi ảnh chen giữa phải chờ),
        // ảnh phải xử lý → nhường trước lần ghi có số id (đóng đơn quá hạn bỏ theo giao dịch)
        super::don_mo::dong_het_han(g).await?;
        let r = sqlx::query(
            "SELECT anh::text AS anh, ket_qua::text AS ket_qua FROM don_mo WHERE id = $1 AND dia_ban_id = $2 AND dong_luc IS NULL FOR UPDATE",
        )
        .bind(c)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
        if let Some(r) = r {
            let p = doc_phien(&thu_muc(g, c)?)?.ok_or(Loi::Nhuong("phiên chưa có phien.json (KhoDon.dam_bao tạo)"))?;
            khong_xu_ly(&cot(&r, "anh")?, &cot(&r, "ket_qua")?, anh_phien(&p)?, None)?;
        }
    }
    let d = super::don_mo::mo_don(g, db, cu).await?;
    let tm = thu_muc(g, d)?;
    if cu != Some(d)
        && let Some(goc) = tm.parent()
    {
        don_dep(goc);
    }
    dam_bao(&tm, &format!("{d:016x}"))?;
    trang_thai(g, db, d, &tm).await
}
